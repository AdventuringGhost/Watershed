# Project Watershed — Technical Case Study

**Author:** Skipper | adventuringghost.com  
**Stack:** Python · aiomqtt · Mosquitto · AWS IoT Core · Claude Sonnet · Terraform · SQLite · Grafana

---

## The Problem

Edge IoT deployments face a fundamental tension: sensors generate continuous data streams, but network connectivity is unreliable in field environments — remote sites, mobile deployments, areas with intermittent coverage. Standard cloud-first pipelines drop data the moment connectivity fails. Project Watershed solves this with an edge-first architecture that treats cloud connectivity as optional, not required. Every reading is committed to local storage before any network path is attempted.

A secondary problem: threshold-based alerting misses subtle, multi-signal anomalies. A temperature of 40°C might be fine in a server room and catastrophic in a cold-chain sensor. Static thresholds require a human to anticipate every failure mode. Watershed delegates contextual reasoning to Claude Sonnet, which evaluates batches of readings in context and returns a structured diagnosis with a specific remediation recommendation.

---

## Architecture

```
Edge Device
  ├── Mosquitto MQTT broker (local, port 1883)
  │
  ├── agent/collector.py
  │     aiomqtt subscriber — receives sensor payloads, writes to buffer, puts on anomaly queue
  │
  ├── agent/buffer.py
  │     SQLite CRUD — append-only readings table, synced flag, survives process restarts
  │
  ├── agent/sync.py
  │     TCP connectivity probe (8.8.8.8:53) → pulls unsynced rows → publishes to AWS IoT Core
  │
  ├── agent/anomaly.py
  │     asyncio.Queue consumer — batches readings, calls Claude Sonnet, logs result
  │
  └── agent/main.py
        asyncio.gather — runs collector, sync loop, and anomaly loop concurrently

Cloud (AWS — Terraform provisioned, not yet activated)
  ├── AWS IoT Core     — MQTT/TLS ingestion endpoint
  ├── IoT Topic Rule   → Timestream / S3
  └── Grafana          — time-series dashboards
```

### Collector

`collector.py` uses `aiomqtt.Client` as an async context manager. It subscribes to `watershed/sensors` (configurable) and iterates over `client.messages` with `async for`. On every message it does two things concurrently: writes the reading to the SQLite buffer and puts it on an `asyncio.Queue` for the anomaly loop. On `MqttError`, it waits five seconds and reconnects — the outer `while True` means the collector recovers automatically from broker restarts.

### Buffer

`buffer.py` wraps a SQLite database with an append-only `readings` table. The schema stores `device_id`, `timestamp`, `topic`, `payload` (JSON), and a `synced` flag defaulting to 0. Reads for sync and anomaly analysis both filter on `synced = 0`. The only mutation after insert is flipping `synced` to 1 after a confirmed publish. This makes the buffer extremely easy to test — no network required, no mocks needed.

### Sync Loop

`sync.py` runs every 30 seconds (configurable via `SYNC_INTERVAL`). Before attempting any MQTT connection, it probes connectivity with a raw TCP socket to `8.8.8.8:53`. If offline, it logs the unsynced count and returns immediately. When online, it pulls a batch of unsynced rows, connects to AWS IoT Core over MQTT/TLS using X.509 device certificates, publishes each row, and marks them synced. This design means the device can go offline for hours and drain its backlog cleanly on reconnect without operator intervention.

### Anomaly Detection

`anomaly.py` consumes from the `asyncio.Queue` in `_anomaly_loop`. Readings accumulate in a local `window` list. When `len(window) >= ANOMALY_WINDOW` (default: 10, configurable), the batch is sent to Claude Sonnet for analysis. The system prompt is prompt-cached with `cache_control: ephemeral` to eliminate repeated input token cost on the stable system message. Claude returns structured JSON — no tool-use forcing, the system prompt explicitly constrains output to a JSON object:

```json
{
  "anomaly": true,
  "severity": "high",
  "diagnosis": "Rapid temperature escalation from 28°C to 60°C across 5 readings — consistent with thermal runaway or cooling failure",
  "recommendation": "Immediately inspect cooling system; reduce load on affected device; check for blocked airflow"
}
```

After analysis, the window clears and accumulation restarts.

---

## Key Design Decisions

**asyncio.gather for concurrency.** The three agent loops — collector, sync, and anomaly — run as concurrent coroutines under a single `asyncio.gather`. They communicate via `asyncio.Queue` (collector → anomaly) and shared `Buffer` state (collector → sync). There are no threads, no multiprocessing, no inter-process channels. This keeps the agent simple and single-process while handling I/O-bound operations efficiently.

**Write-first, then act.** Every sensor reading is committed to SQLite before anything else happens. The anomaly check and the cloud sync are both downstream of the write. If the process crashes after writing but before syncing or analyzing, the reading survives in the buffer and will be processed on restart.

**Prompt caching on the anomaly detector.** The `_SYSTEM` prompt is identical on every Claude call. With `cache_control: ephemeral`, Anthropic caches the tokenized system message for five minutes. Repeated calls within that window pay roughly 10% of the normal input token cost. For an agent making continuous batch checks, this compounds quickly.

**JSON output over tool use.** Unlike Warden, Watershed's anomaly detector asks Claude for a JSON object via the system prompt rather than forcing a tool call. For a four-field response with a stable schema, the simpler approach is sufficient — the system prompt explicitly forbids markdown and explanation outside the object. The tradeoff is that a model update or prompt injection could break the JSON contract; tool use would eliminate that risk. For a single-device edge agent where model behavior is stable, the complexity of tool use isn't justified.

**Terraform apply gating.** All AWS infrastructure is defined in Terraform. No automation runs `terraform apply`. Plans are always reviewed before applying — a deliberate rule to prevent accidental infrastructure changes during development.

---

## Challenges

### aiomqtt Async Pattern

`aiomqtt` uses async context managers and `async for` in a way that isn't immediately obvious. The initial implementation put the `async with aiomqtt.Client` outside the reconnect loop, which meant a dropped connection caused the coroutine to exit rather than retry. Moving the client into the `while True` loop — so a new context manager is created on every reconnect attempt — was the fix. The pattern is:

```python
while True:
    try:
        async with aiomqtt.Client(hostname=...) as client:
            async for message in client.messages:
                ...
    except aiomqtt.MqttError:
        await asyncio.sleep(_RECONNECT_DELAY)
```

Once this was correct, the collector recovered cleanly from broker restarts without any manual intervention.

### ANOMALY_WINDOW Triggering

The anomaly loop accumulated readings in a local list and only fired when `len(window) >= ANOMALY_WINDOW`. Early testing used the default `ANOMALY_WINDOW=10` but the simulated sensor session was publishing fewer readings than that, so the anomaly loop never triggered — the window never filled. The fix was to lower `ANOMALY_WINDOW` to 5 in the `.env` file for the test session. The underlying design is correct; the configuration just needs to match the expected reading rate. In a production deployment with sensors publishing every few seconds, a window of 10–20 readings represents a few seconds to a minute of history — appropriate for contextual anomaly analysis.

### API Key in Environment

`pydantic-settings` loads `ANTHROPIC_API_KEY` from the `.env` file. On the first run of the full agent, Claude calls returned `401 AuthenticationError` even though the key was set. The root cause was a trailing newline in the `.env` value — copied from a terminal with `echo` rather than pasted directly. `pydantic-settings` passes the value as-is; the Anthropic client's HTTP headers included a key with `\n` appended, which the API rejected. The fix was to re-set the value in `.env` without trailing whitespace and confirm with `python -c "from agent.config import Config; print(repr(Config().ANTHROPIC_API_KEY))"`.

---

## Results

| Metric | Value |
|---|---|
| End-to-end pipeline validated | Yes (offline buffering + Claude anomaly detection) |
| AWS IoT Core sync validated | Pending (requires Terraform deploy) |
| Readings buffered offline | 10 (confirmed in SQLite, awaiting sync) |
| Anomaly window (test session) | 5 readings |
| Claude model | `claude-sonnet-4-6` |
| Anomaly detected | High severity thermal: 28°C → 60°C escalation |
| Claude diagnosis | Thermal runaway / cooling failure |
| Claude recommendation | Inspect cooling system; reduce load; check airflow |
| Total API spend | ~$0.05 |
| Prompt caching | Enabled (`cache_control: ephemeral` on system prompt) |

The proven path: sensor publishes to Mosquitto → collector receives and writes to SQLite buffer → 5 readings accumulate in anomaly window → Claude Sonnet returns high-severity thermal anomaly diagnosis with specific remediation recommendation. The sync loop confirmed 10 readings pending in the buffer with no AWS IoT Core endpoint configured — correct offline behavior.

The cloud path (sync → AWS IoT Core → Timestream → Grafana) is fully defined in Terraform but requires a `terraform apply` to activate. The offline-to-cloud handoff is the next proof point.

---

## What I'd Do Differently in Production

1. **Fleet Provisioning** instead of static per-device X.509 certs provisioned manually. AWS IoT Fleet Provisioning handles device certificate issuance at registration time and scales to thousands of devices without manual cert management.
2. **Dead-letter queue** for readings that fail to publish after N retries. Currently a sync failure silently leaves rows at `synced=0`. A DLQ would surface persistent failures rather than silently accumulating backlog.
3. **Tool use for structured anomaly output.** Forcing Claude into a `triage_result` tool call — as Warden does — eliminates the JSON parse risk entirely. The API won't return unless the schema is satisfied. Worth the added complexity for a production anomaly detector.
4. **OpenTelemetry tracing** across the collector → buffer → sync path. The structlog events are good for debugging but don't give latency histograms or cross-correlated traces.

---

*Source code: [github.com/Adventuringghost/watershed](https://github.com/Adventuringghost/watershed)*

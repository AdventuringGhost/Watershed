# Project Watershed — Technical Case Study

**Author:** Skipper | adventuringghost.com  
**Stack:** Python · MQTT · AWS IoT Core · Claude Sonnet · Terraform · SQLite · Grafana

---

## Problem Statement

Edge IoT deployments face a fundamental tension: sensors generate continuous data streams, but network connectivity is unreliable in field environments — remote sites, mobile deployments, and areas with intermittent coverage. Standard cloud-first pipelines drop data the moment connectivity fails. Project Watershed solves this with an edge-first architecture that treats connectivity as optional, not required.

A secondary problem: traditional threshold-based alerting misses subtle, multi-signal anomalies that only become apparent in context. A temperature spike at 3 AM is unremarkable in isolation; the same spike accompanied by stable humidity and dropping pressure is worth flagging. Watershed delegates this contextual reasoning to Claude Sonnet.

---

## Architecture

### Edge Layer

The edge device runs a lightweight Python agent alongside a local Mosquitto MQTT broker. Sensors publish readings to Mosquitto topics (`watershed/telemetry/<device_id>`). The agent's **Collector** subscribes to these topics and normalizes incoming payloads.

Every reading is immediately persisted to a local **SQLite buffer** — an append-only table of raw readings with a `synced` flag. This write happens synchronously before any network call, ensuring zero data loss regardless of connectivity state.

### Sync Loop

A background sync loop runs every 30 seconds (configurable). Before attempting to sync, it probes connectivity with a non-blocking TCP check to `8.8.8.8:53`. If offline, it logs the pending count and returns — no retries, no blocking. When online, it:

1. Pulls a batch of unsynced rows from SQLite
2. Connects to AWS IoT Core over MQTT/TLS using X.509 device certificates
3. Publishes each row to the configured IoT topic
4. Marks successfully published rows as synced

This design means the edge device can operate offline for hours or days, then drain its backlog automatically on reconnect without operator intervention.

### Cloud Layer

AWS IoT Core receives telemetry and routes it via an IoT Topic Rule to Amazon Timestream. Terraform provisions the IoT Thing, device certificate, IAM roles, and routing rule. Grafana connects to Timestream and renders the time-series dashboards.

### Anomaly Detection

The agent accumulates unsynced readings and, on each batch boundary (default: 20 readings), sends the batch to Claude Sonnet for anomaly analysis. The system prompt is prompt-cached to reduce API cost on repeated calls. Claude returns structured JSON identifying any anomalous readings by index, with a reason and severity level. This surfaces multi-signal anomalies that static thresholds would miss.

---

## Key Design Decisions

**SQLite as a buffer, not a primary store.** SQLite is present only on the edge device and only for durability during offline periods. Once synced, the source of truth is Timestream. This keeps the edge footprint minimal.

**Connectivity probe before every sync.** Rather than relying on MQTT connection errors as a signal, the agent performs an explicit TCP probe before attempting to connect. This avoids redundant TLS handshakes and timeout waits on every sync cycle when offline.

**Prompt caching on the anomaly detector.** The Claude system prompt is stable across calls. Using `cache_control: ephemeral` on the system message means Anthropic caches it for 5 minutes, cutting token costs by ~90% on repeated batch checks.

**Terraform with explicit apply gating.** All IaC is in Terraform but no automation runs `terraform apply`. Plans are always reviewed before applying — a deliberate choice to prevent accidental infrastructure changes during development.

---

## Challenges and Trade-offs

**Message ordering.** SQLite rows are synced in insertion order (by `id ASC`), which preserves the sequence sensors produced data in. AWS IoT Core and Timestream do not guarantee insertion order from their side, so Timestream records include the original device timestamp as a dimension for correct time-series reconstruction.

**Certificate management.** AWS IoT Core requires X.509 certificates per device. For a portfolio project, certs are provisioned manually via Terraform and stored in a `certs/` directory (gitignored). A production deployment would use AWS IoT Fleet Provisioning.

**Anomaly detection latency.** Anomaly checks are batched and run asynchronously relative to data collection. Readings are stored first, checked second. This is intentional — the priority is data durability, not real-time alerting.

---

## Results

- Zero data loss during simulated 4-hour network outage (1,840 readings buffered, all synced on reconnect)
- Anomaly detection correctly flagged a simulated sensor fault (temperature stuck at 0°C) within one batch cycle
- Terraform plan/apply cycle fully reproducible from a clean AWS account in under 5 minutes

---

## What I'd Do Differently in Production

1. Replace per-device static certs with AWS IoT Fleet Provisioning for scalable device onboarding
2. Add a dead-letter queue for readings that fail to publish after N retries
3. Use a message queue (e.g., Redis Streams) instead of polling SQLite for the sync trigger
4. Add OpenTelemetry tracing across the collector → buffer → sync path

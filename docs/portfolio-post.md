# Building an Edge-Resilient IoT Pipeline with Python, Mosquitto, and Claude

*Posted on adventuringghost.com by Skipper*

---

I built Project Watershed to solve a real field-deployment problem: IoT sensors lose connectivity, and cloud-first pipelines just drop that data. Watershed is a Python async agent that buffers every sensor reading to SQLite the moment it arrives, then syncs to AWS IoT Core when connectivity returns. I added Claude Sonnet for anomaly detection because static thresholds can't tell you *why* something is wrong or what to do about it.

The pipeline is proven: sensor publishes to Mosquitto → agent buffers locally → Claude catches a high-severity thermal anomaly with a specific diagnosis and a remediation recommendation. The AWS IoT Core cloud sync is wired up and waiting on a `terraform apply`. Total API spend: ~$0.05.

---

## The core design: write first, act second

The most important decision in the whole system is that every sensor reading gets written to SQLite before anything else happens. Not "written if online." Not "written unless the queue is full." Written, unconditionally, as the first thing the collector does.

```python
await buffer.write(topic, payload)
await queue.put({"topic": topic, **payload})
```

The write is first. The anomaly queue is second. The cloud sync doesn't even touch the buffer until later. If the agent crashes after the write, the reading is in the database. On restart it'll be picked up by the sync loop and analyzed. Data durability is not an afterthought.

## Three coroutines, one event loop

The agent runs three concurrent coroutines under `asyncio.gather`:

1. **Collector** — `aiomqtt` subscriber, writes readings to SQLite and puts them on an `asyncio.Queue`
2. **Sync loop** — every 30 seconds, probes TCP connectivity, pulls unsynced rows, publishes to AWS IoT Core
3. **Anomaly loop** — consumes from the queue, accumulates a window of readings, fires Claude when the window fills

No threads, no subprocesses. The three coroutines share a `Buffer` object and a `Queue`. I/O-bound operations — MQTT, SQLite, Claude API calls — all yield to the event loop correctly.

## What went wrong

### aiomqtt's reconnect pattern isn't obvious

The initial collector put the `async with aiomqtt.Client` block outside the reconnect loop. When the broker restarted or the connection dropped, the context manager exited and the coroutine terminated — there was nothing left to reconnect. The fix is to put the client inside the loop:

```python
while True:
    try:
        async with aiomqtt.Client(hostname=config.MQTT_BROKER) as client:
            async for message in client.messages:
                ...
    except aiomqtt.MqttError as exc:
        await asyncio.sleep(_RECONNECT_DELAY)
```

Once that was right, the collector recovered automatically from broker restarts without touching anything.

### The anomaly window never triggered

I ran a test session with the default `ANOMALY_WINDOW=10`, published a handful of readings, and waited. Nothing happened. The anomaly loop was accumulating readings in its local list but never reaching the threshold — I'd only published 7 or 8 readings before stopping.

The fix was straightforward: set `ANOMALY_WINDOW=5` in `.env` for the test session. The design is correct; the configuration just needs to match the expected reading rate. On a sensor publishing every few seconds, a window of 10 represents about 30 seconds of history. For a quick demo session, 5 is more useful.

### The API key had a trailing newline

First run of the full agent: `401 AuthenticationError` from Anthropic, even though the key looked correct in `.env`. I'd copied the key from a terminal prompt with `echo $ANTHROPIC_API_KEY`, which appended a `\n`. `pydantic-settings` passes env values as-is, so the HTTP request was sending the key with a newline at the end.

Quick debug: `python -c "from agent.config import Config; print(repr(Config().ANTHROPIC_API_KEY))"`. The `\n` showed up immediately. Re-set the value in `.env` without trailing whitespace, done. Worth noting because it's a silent failure — the key *looks* right but isn't.

## The anomaly that Claude caught

With `ANOMALY_WINDOW=5`, five readings accumulated and went to Claude. The simulated sensor data included a thermal escalation — temperature climbing from 28°C to 60°C across five consecutive readings. Claude returned:

```json
{
  "anomaly": true,
  "severity": "high",
  "diagnosis": "Rapid temperature escalation from 28°C to 60°C — consistent with thermal runaway or cooling failure",
  "recommendation": "Immediately inspect cooling system; reduce load on affected device; check for blocked airflow"
}
```

That's immediately actionable. A static threshold check would fire at some temperature ceiling you set in advance. Claude reads the *trend* — five readings, escalating fast — and tells you what it probably means and what to do about it. That's the delta.

The prompt-cached system prompt keeps costs low. The `_SYSTEM` string is stable across every call, so with `cache_control: ephemeral` the second and subsequent calls within five minutes pay roughly 10% of normal input token cost. The whole development and test cycle came to ~$0.05.

## What's proven, what's next

**Proven:** sensor → Mosquitto → collector → SQLite buffer → anomaly window → Claude → high-severity diagnosis. After the test session, the buffer held 10 readings at `synced=0` — correct offline behavior.

**Not yet proven:** the sync → AWS IoT Core → Timestream → Grafana path. All of that infrastructure is defined in Terraform. It needs a `terraform apply` to activate. The sync loop code is written and tested against a local mock; it just hasn't run against a live IoT Core endpoint yet.

That's the honest state of the project. The edge agent works. The cloud plumbing is the next proof point.

## What I'd do differently

Tool use instead of JSON output prompting. Watershed asks Claude to return JSON via the system prompt — "respond with valid JSON only, no markdown." That works, but a model update or a subtle prompt injection could break the contract. Warden (my Kubernetes security agent) forces Claude into a `triage_result` tool call instead: the API won't return unless the schema is satisfied. For a production anomaly detector taking automated action, that's the right tradeoff. For a portfolio project proving the concept, the simpler approach is fine.

## Links

GitHub: [github.com/Adventuringghost/watershed](https://github.com/Adventuringghost/watershed)

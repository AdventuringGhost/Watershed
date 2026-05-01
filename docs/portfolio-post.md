# Building an Edge-Resilient IoT Pipeline with Python, AWS, and Claude

*Posted on adventuringghost.com by Skipper*

---

I wanted to build something that solved a real operational problem: IoT sensors in the field lose connectivity, and most cloud-first pipelines just drop that data. So I built **Project Watershed** — a Python-based edge agent that buffers telemetry locally and syncs to AWS IoT Core when connectivity returns.

Along the way I added Claude Sonnet for anomaly detection, because threshold-based alerting only gets you so far.

Here's what I learned.

---

## The Core Problem

Most IoT tutorials show you how to publish sensor data to the cloud. They work great on a fast home network. They fall apart when:

- The edge device is in a basement, a vehicle, or a remote field site
- The network drops for 30 seconds, or 3 hours, or 3 days
- You need to audit exactly what happened, not just what made it to the cloud

I needed a design where cloud connectivity was a nice-to-have, not a requirement.

## The Local Buffer

The solution is an append-only SQLite table on the edge device. Every sensor reading is written to SQLite before anything else happens. The schema is simple:

```sql
CREATE TABLE readings (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT    NOT NULL,
    timestamp TEXT    NOT NULL,
    topic     TEXT    NOT NULL,
    payload   TEXT    NOT NULL,
    synced    INTEGER NOT NULL DEFAULT 0
);
```

The `synced` flag is the only state that changes after a row is written. Reads, syncs, and anomaly checks all query against `synced = 0`. This made the buffer logic extremely easy to test in isolation — no network required.

## The Sync Loop

Every 30 seconds, the agent checks connectivity with a raw TCP probe to `8.8.8.8:53`. If that succeeds, it pulls unsynced rows, publishes them to AWS IoT Core over MQTT/TLS, and marks them synced. If it fails, it logs the pending count and moves on.

```python
def is_online(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
        return True
    except OSError:
        return False
```

Simple, fast, no dependencies. I tested this by pulling the ethernet cable and letting the buffer fill for a few hours. On reconnect, everything drained cleanly.

## Claude for Anomaly Detection

Static thresholds are easy to implement and easy to fool. A temperature sensor stuck at 0°C passes a "temperature > -10" check. A value that's 30% above the batch mean doesn't.

I batch readings and send them to Claude Sonnet with a structured system prompt that asks for JSON output:

```python
response = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=1024,
    system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
    messages=[{"role": "user", "content": batch_json}],
)
```

The `cache_control: ephemeral` on the system message is important — the system prompt is identical on every call, so Anthropic caches it for 5 minutes. That cuts input token costs dramatically when the agent is running continuously.

Claude returns something like:

```json
{
  "anomalies": [
    {
      "index": 4,
      "device_id": "dev-03",
      "reason": "Temperature reading of 0.0°C is an outlier; all other devices report 21-23°C",
      "severity": "high"
    }
  ]
}
```

That's immediately actionable and far more useful than "value below threshold."

## Infrastructure as Code

All the AWS resources — IoT Thing, device certificate, IAM role, Timestream database and table, IoT topic rule — are in Terraform. I made a deliberate rule for myself: **never run `terraform apply` without reviewing the plan first.** Even on a personal project. Especially on a personal project, because there's no one else to catch mistakes.

```bash
terraform plan    # always
# terraform apply # only after review
```

## What I'd Build Next

- Fleet Provisioning instead of static certs
- A dead-letter queue for readings that fail to publish
- Alerting webhooks from the anomaly detector to a Slack channel

The full source is at adventuringghost.com/watershed. Feedback welcome.

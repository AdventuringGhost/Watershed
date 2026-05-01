# Project Watershed — CLAUDE.md

## Project Overview

**Project Watershed** is an edge-resilient IoT telemetry pipeline built as a portfolio project by Skipper (adventuringghost.com). The system runs a Python agent on an edge device, buffers sensor telemetry locally in SQLite during connectivity loss, syncs to AWS IoT Core on reconnect, and uses Claude Sonnet to detect anomalies in the telemetry stream.

**Stack:** Python · MQTT (Mosquitto) · AWS IoT Core · Grafana · Claude Sonnet · Terraform · SQLite

---

## Architecture

```
Edge Device
  ├── Mosquitto MQTT broker (local)
  ├── agent/collector.py   — subscribes to MQTT topics, normalizes readings
  ├── agent/buffer.py      — SQLite-backed local buffer (survives offline periods)
  ├── agent/sync.py        — detects connectivity, syncs buffer → AWS IoT Core
  ├── agent/anomaly.py     — calls Claude Sonnet to flag anomalous readings
  └── agent/main.py        — orchestrates the above; runs as a service

Cloud (AWS)
  ├── AWS IoT Core         — ingests telemetry via MQTT over TLS
  ├── IoT Rules → Timestream/S3 for long-term storage
  └── Grafana              — dashboards over Timestream or InfluxDB

IaC
  └── infra/               — Terraform for AWS IoT Core, IAM, rules, storage
```

---

## Critical Rules

### Terraform
- **NEVER run `terraform apply` without explicit user approval.**
- Always run `terraform plan` first and show the diff to the user.
- Confirm destructive changes (resource deletions) explicitly before applying.
- State is remote; treat it as shared infrastructure.

### Claude / Anthropic SDK
- Use **Claude Sonnet** (`claude-sonnet-4-6`) for anomaly detection in `agent/anomaly.py`.
- Enable prompt caching on repeated system prompts to control API costs.
- Batch anomaly checks where possible rather than calling the API per-reading.

### Secrets
- Never hardcode credentials. All secrets live in `.env` (gitignored) or AWS Secrets Manager.
- `.env.example` lists required variables without values.

---

## Key Files

| File | Purpose |
|---|---|
| `agent/main.py` | Entry point; event loop wiring collector → buffer → sync → anomaly |
| `agent/collector.py` | MQTT subscriber; normalizes raw sensor payloads |
| `agent/buffer.py` | SQLite CRUD for offline telemetry buffering |
| `agent/sync.py` | Connectivity probe + AWS IoT Core MQTT sync |
| `agent/anomaly.py` | Claude Sonnet anomaly detection |
| `agent/config.py` | Loads config from env vars / config file |
| `infra/main.tf` | AWS IoT Core Thing, certs, topic rules |
| `infra/variables.tf` | Input variables |
| `infra/outputs.tf` | Output values (endpoint, cert ARNs) |
| `infra/providers.tf` | AWS provider + Terraform backend config |
| `mosquitto/mosquitto.conf` | Local Mosquitto broker configuration |
| `dashboard/grafana-dashboard.json` | Grafana dashboard definition |
| `tests/test_buffer.py` | Unit tests for SQLite buffer |
| `tests/test_anomaly.py` | Unit tests for anomaly detection logic |

---

## Development Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in secrets
mosquitto -c mosquitto/mosquitto.conf &
python -m agent.main
```

## Testing

```bash
pytest tests/ -v
```

## Infrastructure (read-only until approved)

```bash
cd infra
terraform init
terraform plan          # review — DO NOT apply without Skipper's explicit go-ahead
# terraform apply       # only after explicit approval
```

---

## Portfolio Context

This project is written for Skipper's portfolio at adventuringghost.com. Code should be clean, well-structured, and readable as a case study. The `docs/` folder contains the companion case-study and portfolio post.

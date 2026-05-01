# Uses Claude Sonnet to detect anomalies in batched telemetry readings
import json
import logging

import anthropic

from agent.config import Config

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are an IoT telemetry anomaly detector for Project Watershed.
You receive batches of sensor readings (temperature, humidity, pressure) from edge devices.
For each batch, identify any readings that are anomalous — out-of-range, sudden spikes,
sensor faults, or statistically unusual relative to the batch.
Respond with valid JSON only: {"anomalies": [{"index": <int>, "device_id": "<str>",
"reason": "<str>", "severity": "low|medium|high"}]}
If no anomalies are found, return {"anomalies": []}."""


class AnomalyDetector:
    def __init__(self, config: Config):
        self._config = config
        self._client = anthropic.Anthropic(api_key=config.anthropic_api_key)

    def check_batch(self, readings: list[dict]) -> list[dict]:
        if not readings:
            return []

        payload = json.dumps(
            [
                {
                    "index": i,
                    "device_id": r.get("device_id"),
                    "timestamp": r.get("timestamp"),
                    "temperature": r.get("temperature"),
                    "humidity": r.get("humidity"),
                    "pressure": r.get("pressure"),
                }
                for i, r in enumerate(readings)
            ],
            indent=2,
        )

        response = self._client.messages.create(
            model=self._config.claude_model,
            max_tokens=1024,
            system=[
                # Cache the stable system prompt across repeated calls to reduce API cost
                {"type": "text", "text": _SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}},
            ],
            messages=[{"role": "user", "content": payload}],
        )

        try:
            result = json.loads(response.content[0].text)
            anomalies = result.get("anomalies", [])
            if anomalies:
                logger.warning("Claude flagged %d anomalie(s): %s", len(anomalies), anomalies)
            return anomalies
        except (json.JSONDecodeError, IndexError, KeyError) as exc:
            logger.error("Failed to parse Claude response: %s", exc)
            return []

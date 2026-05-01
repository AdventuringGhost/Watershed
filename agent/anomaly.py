import json

import anthropic
import structlog

from agent.config import Config

log = structlog.get_logger()

_SYSTEM = """\
You are an IoT sensor anomaly detector for Project Watershed.
Analyze a batch of sensor readings and identify whether the batch contains anomalies.
Respond with valid JSON only — no markdown, no explanation outside the object:
{
  "anomaly": true|false,
  "severity": "none"|"low"|"medium"|"high",
  "diagnosis": "<concise description of what is wrong, or 'Normal readings'>",
  "recommendation": "<actionable next step, or empty string>"
}"""


class AnomalyDetector:
    def __init__(self, config: Config) -> None:
        self._client = anthropic.AsyncAnthropic(api_key=config.ANTHROPIC_API_KEY)

    async def analyze(self, readings: list[dict]) -> dict:
        if not readings:
            return {"anomaly": False, "severity": "none", "diagnosis": "No readings", "recommendation": ""}

        response = await self._client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=512,
            system=[
                {"type": "text", "text": _SYSTEM, "cache_control": {"type": "ephemeral"}},
            ],
            messages=[{"role": "user", "content": json.dumps(readings, default=str)}],
        )

        try:
            result = json.loads(response.content[0].text)
        except (json.JSONDecodeError, IndexError):
            log.error("anomaly.parse_error")
            return {"anomaly": False, "severity": "none", "diagnosis": "Parse error", "recommendation": ""}

        if result.get("anomaly"):
            log.warning("anomaly.detected", severity=result.get("severity"), diagnosis=result.get("diagnosis"))
        return result

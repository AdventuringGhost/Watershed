# Unit tests for anomaly detection — uses mocked Anthropic client to avoid live API calls
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from agent.anomaly import AnomalyDetector
from agent.config import Config


@pytest.fixture
def config():
    return Config(ANTHROPIC_API_KEY="test-key")


@pytest.fixture
def detector(config):
    return AnomalyDetector(config)


def _mock_response(anomaly: bool = False, severity: str = "none", diagnosis: str = "Normal readings") -> MagicMock:
    content = MagicMock()
    content.text = json.dumps({
        "anomaly": anomaly,
        "severity": severity,
        "diagnosis": diagnosis,
        "recommendation": "",
    })
    response = MagicMock()
    response.content = [content]
    return response


def _reading(device_id="dev-01", temperature=22.0, humidity=55.0):
    return {"device_id": device_id, "timestamp": "2026-05-01T00:00:00Z",
            "temperature": temperature, "humidity": humidity, "pressure": 1013.0}


@pytest.mark.asyncio
async def test_no_anomalies(detector):
    with patch.object(detector._client.messages, "create", new=AsyncMock(return_value=_mock_response())):
        result = await detector.analyze([_reading()])
    assert result["anomaly"] is False
    assert result["severity"] == "none"


@pytest.mark.asyncio
async def test_detects_anomaly(detector):
    response = _mock_response(anomaly=True, severity="high", diagnosis="temperature spike")
    with patch.object(detector._client.messages, "create", new=AsyncMock(return_value=response)):
        result = await detector.analyze([_reading(temperature=999.0)])
    assert result["anomaly"] is True
    assert result["severity"] == "high"


@pytest.mark.asyncio
async def test_empty_batch_skips_api(detector):
    with patch.object(detector._client.messages, "create", new_callable=AsyncMock) as mock_create:
        result = await detector.analyze([])
    mock_create.assert_not_called()
    assert result == {"anomaly": False, "severity": "none", "diagnosis": "No readings", "recommendation": ""}


@pytest.mark.asyncio
async def test_malformed_response_returns_empty(detector):
    bad_response = MagicMock()
    bad_response.content = [MagicMock(text="not valid json {{")]
    with patch.object(detector._client.messages, "create", new=AsyncMock(return_value=bad_response)):
        result = await detector.analyze([_reading()])
    assert result == {"anomaly": False, "severity": "none", "diagnosis": "Parse error", "recommendation": ""}

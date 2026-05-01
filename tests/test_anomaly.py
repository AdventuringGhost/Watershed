# Unit tests for anomaly detection — uses mocked Anthropic client to avoid live API calls
import json
from unittest.mock import MagicMock, patch

import pytest

from agent.anomaly import AnomalyDetector
from agent.config import Config


@pytest.fixture
def config():
    return Config(anthropic_api_key="test-key", claude_model="claude-sonnet-4-6")


@pytest.fixture
def detector(config):
    return AnomalyDetector(config)


def _mock_response(anomalies: list) -> MagicMock:
    content = MagicMock()
    content.text = json.dumps({"anomalies": anomalies})
    response = MagicMock()
    response.content = [content]
    return response


def _reading(device_id="dev-01", temperature=22.0, humidity=55.0):
    return {"device_id": device_id, "timestamp": "2026-05-01T00:00:00Z",
            "temperature": temperature, "humidity": humidity, "pressure": 1013.0}


def test_no_anomalies(detector):
    with patch.object(detector._client.messages, "create", return_value=_mock_response([])):
        result = detector.check_batch([_reading()])
    assert result == []


def test_detects_anomaly(detector):
    anomaly = {"index": 0, "device_id": "dev-01", "reason": "temperature spike", "severity": "high"}
    with patch.object(detector._client.messages, "create", return_value=_mock_response([anomaly])):
        result = detector.check_batch([_reading(temperature=999.0)])
    assert len(result) == 1
    assert result[0]["severity"] == "high"


def test_empty_batch_skips_api(detector):
    with patch.object(detector._client.messages, "create") as mock_create:
        result = detector.check_batch([])
    mock_create.assert_not_called()
    assert result == []


def test_malformed_response_returns_empty(detector):
    bad_response = MagicMock()
    bad_response.content = [MagicMock(text="not valid json {{")]
    with patch.object(detector._client.messages, "create", return_value=bad_response):
        result = detector.check_batch([_reading()])
    assert result == []

# Subscribes to the local Mosquitto broker and normalizes raw sensor payloads
import json
import logging
from datetime import datetime, timezone
from typing import Callable

import paho.mqtt.client as mqtt

from agent.config import Config

logger = logging.getLogger(__name__)


def _normalize(topic: str, raw: bytes) -> dict | None:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        logger.warning("Non-JSON payload on topic %s — skipping", topic)
        return None

    return {
        "topic": topic,
        "device_id": payload.get("device_id", topic.split("/")[-1]),
        "timestamp": payload.get("timestamp", datetime.now(timezone.utc).isoformat()),
        "temperature": payload.get("temperature"),
        "humidity": payload.get("humidity"),
        "pressure": payload.get("pressure"),
        "raw": payload,
    }


class Collector:
    def __init__(self, config: Config, on_reading: Callable[[dict], None]):
        self._config = config
        self._on_reading = on_reading
        self._client = mqtt.Client(client_id="watershed-collector")
        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to Mosquitto at %s:%s", self._config.mqtt_host, self._config.mqtt_port)
            client.subscribe(self._config.mqtt_topic)
        else:
            logger.error("Mosquitto connection refused, rc=%s", rc)

    def _on_message(self, client, userdata, msg):
        reading = _normalize(msg.topic, msg.payload)
        if reading:
            self._on_reading(reading)

    def start(self):
        self._client.connect(self._config.mqtt_host, self._config.mqtt_port, keepalive=60)
        self._client.loop_start()

    def stop(self):
        self._client.loop_stop()
        self._client.disconnect()

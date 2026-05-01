# Probes connectivity, then drains the local buffer to AWS IoT Core over MQTT/TLS
import json
import logging
import socket
import ssl
import time

import paho.mqtt.client as mqtt

from agent.buffer import Buffer
from agent.config import Config

logger = logging.getLogger(__name__)


def is_online(host: str, port: int, timeout: float = 2.0) -> bool:
    try:
        socket.setdefaulttimeout(timeout)
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).connect((host, port))
        return True
    except OSError:
        return False


class Syncer:
    def __init__(self, config: Config, buffer: Buffer):
        self._config = config
        self._buffer = buffer

    def _build_aws_client(self) -> mqtt.Client:
        client = mqtt.Client(client_id=self._config.aws_client_id)
        tls_ctx = ssl.create_default_context()
        tls_ctx.load_verify_locations(self._config.aws_ca_path)
        tls_ctx.load_cert_chain(self._config.aws_cert_path, self._config.aws_key_path)
        client.tls_set_context(tls_ctx)
        return client

    def sync_once(self) -> int:
        if not is_online(self._config.connectivity_check_host, self._config.connectivity_check_port):
            pending = self._buffer.pending_count()
            logger.info("Offline — %d readings buffered locally", pending)
            return 0

        unsynced = self._buffer.get_unsynced(limit=200)
        if not unsynced:
            return 0

        client = self._build_aws_client()
        try:
            client.connect(self._config.aws_iot_endpoint, self._config.aws_iot_port)
            client.loop_start()
            time.sleep(1)  # allow CONNACK

            synced_ids = []
            for row in unsynced:
                result = client.publish(
                    self._config.aws_iot_topic,
                    payload=row["payload"],
                    qos=1,
                )
                result.wait_for_publish(timeout=5)
                synced_ids.append(row["id"])

            self._buffer.mark_synced(synced_ids)
            logger.info("Synced %d readings to AWS IoT Core", len(synced_ids))
            return len(synced_ids)
        finally:
            client.loop_stop()
            client.disconnect()

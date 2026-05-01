import asyncio
import socket
import ssl

import aiomqtt
import structlog

from agent.buffer import Buffer
from agent.config import Config

log = structlog.get_logger()


def _is_reachable(host: str, port: int, timeout: float = 3.0) -> bool:
    if not host:
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


async def run(config: Config, buffer: Buffer) -> None:
    while True:
        await asyncio.sleep(config.SYNC_INTERVAL)

        if not _is_reachable(config.AWS_IOT_ENDPOINT, 8883):
            pending = await buffer.count_unsynced()
            log.info("sync.offline", buffered=pending)
            continue

        rows = await buffer.get_unsynced(limit=100)
        if not rows:
            continue

        tls_ctx = ssl.create_default_context()
        tls_ctx.load_verify_locations(config.AWS_IOT_CA)
        tls_ctx.load_cert_chain(config.AWS_IOT_CERT, config.AWS_IOT_KEY)

        try:
            async with aiomqtt.Client(
                hostname=config.AWS_IOT_ENDPOINT,
                port=8883,
                tls_context=tls_ctx,
            ) as client:
                for row in rows:
                    await client.publish(config.AWS_IOT_TOPIC, payload=row["payload"], qos=1)
            ids = [r["id"] for r in rows]
            await buffer.mark_synced(ids)
            log.info("sync.complete", count=len(ids))
        except aiomqtt.MqttError as exc:
            log.error("sync.failed", error=str(exc))

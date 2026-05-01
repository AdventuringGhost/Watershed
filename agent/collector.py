import asyncio
import json

import aiomqtt
import structlog

from agent.buffer import Buffer
from agent.config import Config

log = structlog.get_logger()

_RECONNECT_DELAY = 5


async def run(config: Config, buffer: Buffer, queue: asyncio.Queue) -> None:
    while True:
        try:
            async with aiomqtt.Client(hostname=config.MQTT_BROKER, port=config.MQTT_PORT) as client:
                await client.subscribe(config.MQTT_TOPIC)
                log.info("collector.connected", broker=config.MQTT_BROKER, topic=config.MQTT_TOPIC)
                async for message in client.messages:
                    topic = str(message.topic)
                    try:
                        payload = json.loads(message.payload)
                    except (json.JSONDecodeError, ValueError):
                        log.warning("collector.invalid_json", topic=topic)
                        continue
                    await buffer.write(topic, payload)
                    await queue.put({"topic": topic, **payload})
                    log.debug("collector.reading", topic=topic)
        except aiomqtt.MqttError as exc:
            log.warning("collector.disconnected", error=str(exc), retry_in=_RECONNECT_DELAY)
            await asyncio.sleep(_RECONNECT_DELAY)

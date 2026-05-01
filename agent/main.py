import asyncio

import structlog
import structlog.dev
import structlog.processors
from dotenv import load_dotenv

from agent.anomaly import AnomalyDetector
from agent.buffer import Buffer
from agent.collector import run as run_collector
from agent.config import Config
from agent.sync import run as run_sync

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.dev.ConsoleRenderer(),
    ]
)
log = structlog.get_logger()


async def _anomaly_loop(config: Config, detector: AnomalyDetector, queue: asyncio.Queue) -> None:
    window: list[dict] = []
    while True:
        reading = await queue.get()
        window.append(reading)
        if len(window) >= config.ANOMALY_WINDOW:
            result = await detector.analyze(window)
            window.clear()
            log.info("anomaly.result", **result)


async def _main() -> None:
    load_dotenv()
    config = Config()
    buffer = Buffer(config)
    await buffer.init()

    detector = AnomalyDetector(config)
    queue: asyncio.Queue = asyncio.Queue()

    log.info("watershed.starting", sync_interval=config.SYNC_INTERVAL, anomaly_window=config.ANOMALY_WINDOW)
    try:
        await asyncio.gather(
            run_collector(config, buffer, queue),
            run_sync(config, buffer),
            _anomaly_loop(config, detector, queue),
        )
    except asyncio.CancelledError:
        log.info("watershed.stopped")


if __name__ == "__main__":
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        pass

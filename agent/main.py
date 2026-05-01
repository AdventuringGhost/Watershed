# Entry point: wires collector → buffer → sync → anomaly detection into a continuous event loop
import logging
import signal
import time

from dotenv import load_dotenv

from agent.anomaly import AnomalyDetector
from agent.buffer import Buffer
from agent.collector import Collector
from agent.config import load_config
from agent.sync import Syncer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")
logger = logging.getLogger(__name__)


def main():
    load_dotenv()
    config = load_config()

    buffer = Buffer(config.db_path)
    anomaly_detector = AnomalyDetector(config)
    syncer = Syncer(config, buffer)

    def on_reading(reading: dict):
        row_id = buffer.write(reading)
        logger.debug("Buffered reading id=%d from %s", row_id, reading["device_id"])

        # Run anomaly check when enough readings accumulate
        if buffer.pending_count() % config.anomaly_batch_size == 0:
            pending = buffer.get_unsynced(limit=config.anomaly_batch_size)
            anomaly_detector.check_batch(pending)

    collector = Collector(config, on_reading=on_reading)

    shutdown = False

    def _handle_signal(sig, frame):
        nonlocal shutdown
        logger.info("Shutdown signal received")
        shutdown = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    collector.start()
    logger.info("Watershed agent running — press Ctrl+C to stop")

    try:
        while not shutdown:
            syncer.sync_once()
            time.sleep(config.sync_interval_seconds)
    finally:
        collector.stop()
        logger.info("Watershed agent stopped")


if __name__ == "__main__":
    main()

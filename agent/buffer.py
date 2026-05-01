# SQLite-backed local buffer that persists telemetry across power loss and connectivity outages
import json
import logging
import sqlite3
from contextlib import contextmanager
from pathlib import Path

logger = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    device_id TEXT    NOT NULL,
    timestamp TEXT    NOT NULL,
    topic     TEXT    NOT NULL,
    payload   TEXT    NOT NULL,
    synced    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_readings_synced ON readings (synced);
"""


class Buffer:
    def __init__(self, db_path: str):
        self._db_path = Path(db_path)
        self._init_db()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self._db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript(SCHEMA)
        logger.info("Buffer DB ready at %s", self._db_path)

    def write(self, reading: dict) -> int:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO readings (device_id, timestamp, topic, payload) VALUES (?, ?, ?, ?)",
                (
                    reading["device_id"],
                    reading["timestamp"],
                    reading["topic"],
                    json.dumps(reading["raw"]),
                ),
            )
            return cur.lastrowid

    def get_unsynced(self, limit: int = 100) -> list[dict]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM readings WHERE synced = 0 ORDER BY id ASC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_synced(self, ids: list[int]):
        if not ids:
            return
        placeholders = ",".join("?" * len(ids))
        with self._conn() as conn:
            conn.execute(f"UPDATE readings SET synced = 1 WHERE id IN ({placeholders})", ids)
        logger.debug("Marked %d readings as synced", len(ids))

    def pending_count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) FROM readings WHERE synced = 0").fetchone()[0]

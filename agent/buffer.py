import json
from datetime import datetime, timezone

import aiosqlite
import structlog

from agent.config import Config

log = structlog.get_logger()

_CREATE = """
CREATE TABLE IF NOT EXISTS readings (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    topic     TEXT    NOT NULL,
    payload   TEXT    NOT NULL,
    timestamp TEXT    NOT NULL,
    synced    INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_synced ON readings (synced);
"""


class Buffer:
    def __init__(self, config: Config) -> None:
        self._path = config.BUFFER_DB

    async def init(self) -> None:
        async with aiosqlite.connect(self._path) as db:
            await db.executescript(_CREATE)
            await db.commit()
        log.info("buffer.ready", path=self._path)

    async def write(self, topic: str, payload: dict) -> int:
        ts = datetime.now(timezone.utc).isoformat()
        async with aiosqlite.connect(self._path) as db:
            cur = await db.execute(
                "INSERT INTO readings (topic, payload, timestamp) VALUES (?, ?, ?)",
                (topic, json.dumps(payload), ts),
            )
            await db.commit()
            return cur.lastrowid

    async def get_unsynced(self, limit: int = 100) -> list[dict]:
        async with aiosqlite.connect(self._path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT * FROM readings WHERE synced = 0 ORDER BY id ASC LIMIT ?", (limit,)
            ) as cur:
                rows = await cur.fetchall()
        return [dict(r) for r in rows]

    async def mark_synced(self, ids: list[int]) -> None:
        if not ids:
            return
        placeholders = ",".join("?" * len(ids))
        async with aiosqlite.connect(self._path) as db:
            await db.execute(f"UPDATE readings SET synced = 1 WHERE id IN ({placeholders})", ids)
            await db.commit()
        log.debug("buffer.synced", count=len(ids))

    async def count_unsynced(self) -> int:
        async with aiosqlite.connect(self._path) as db:
            async with db.execute("SELECT COUNT(*) FROM readings WHERE synced = 0") as cur:
                row = await cur.fetchone()
        return row[0]

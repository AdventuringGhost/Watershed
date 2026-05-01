# Unit tests for the SQLite buffer — runs fully in-memory, no external dependencies
import pytest
import pytest_asyncio

from agent.buffer import Buffer
from agent.config import Config


@pytest_asyncio.fixture
async def buf(tmp_path):
    config = Config(BUFFER_DB=str(tmp_path / "test.db"))
    b = Buffer(config)
    await b.init()
    return b


def _topic(device_id="dev-01"):
    return f"watershed/telemetry/{device_id}"


def _payload(device_id="dev-01", temp=22.5):
    return {"device_id": device_id, "temperature": temp}


@pytest.mark.asyncio
async def test_write_and_read(buf):
    row_id = await buf.write(_topic(), _payload())
    assert row_id == 1

    unsynced = await buf.get_unsynced()
    assert len(unsynced) == 1
    assert unsynced[0]["topic"] == _topic()


@pytest.mark.asyncio
async def test_pending_count(buf):
    await buf.write(_topic("a"), _payload("a"))
    await buf.write(_topic("b"), _payload("b"))
    assert await buf.count_unsynced() == 2


@pytest.mark.asyncio
async def test_mark_synced(buf):
    id1 = await buf.write(_topic("a"), _payload("a"))
    id2 = await buf.write(_topic("b"), _payload("b"))

    await buf.mark_synced([id1])
    assert await buf.count_unsynced() == 1

    await buf.mark_synced([id2])
    assert await buf.count_unsynced() == 0


@pytest.mark.asyncio
async def test_get_unsynced_limit(buf):
    for i in range(10):
        await buf.write(_topic(f"dev-{i:02d}"), _payload(f"dev-{i:02d}"))

    result = await buf.get_unsynced(limit=3)
    assert len(result) == 3


@pytest.mark.asyncio
async def test_mark_synced_empty(buf):
    await buf.mark_synced([])  # should not raise


@pytest.mark.asyncio
async def test_persistence(tmp_path):
    config = Config(BUFFER_DB=str(tmp_path / "persist.db"))
    b1 = Buffer(config)
    await b1.init()
    await b1.write(_topic(), _payload())

    b2 = Buffer(config)
    await b2.init()
    assert await b2.count_unsynced() == 1

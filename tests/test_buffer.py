# Unit tests for the SQLite buffer — runs fully in-memory, no external dependencies
import pytest

from agent.buffer import Buffer


@pytest.fixture
def buf(tmp_path):
    return Buffer(str(tmp_path / "test.db"))


def _reading(device_id="dev-01", temp=22.5):
    return {
        "device_id": device_id,
        "timestamp": "2026-05-01T00:00:00+00:00",
        "topic": f"watershed/telemetry/{device_id}",
        "raw": {"device_id": device_id, "temperature": temp},
    }


def test_write_and_read(buf):
    row_id = buf.write(_reading())
    assert row_id == 1

    unsynced = buf.get_unsynced()
    assert len(unsynced) == 1
    assert unsynced[0]["device_id"] == "dev-01"


def test_pending_count(buf):
    buf.write(_reading("a"))
    buf.write(_reading("b"))
    assert buf.pending_count() == 2


def test_mark_synced(buf):
    id1 = buf.write(_reading("a"))
    id2 = buf.write(_reading("b"))

    buf.mark_synced([id1])
    assert buf.pending_count() == 1

    buf.mark_synced([id2])
    assert buf.pending_count() == 0


def test_get_unsynced_limit(buf):
    for i in range(10):
        buf.write(_reading(f"dev-{i:02d}"))

    result = buf.get_unsynced(limit=3)
    assert len(result) == 3


def test_mark_synced_empty(buf):
    buf.mark_synced([])  # should not raise


def test_persistence(tmp_path):
    path = str(tmp_path / "persist.db")
    b1 = Buffer(path)
    b1.write(_reading())

    b2 = Buffer(path)
    assert b2.pending_count() == 1

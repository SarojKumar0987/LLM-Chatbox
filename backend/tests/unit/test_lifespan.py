"""Application startup/shutdown with the database engine and Redis replaced by fakes."""

import logging
from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest
from fastapi import FastAPI

from app.core import lifespan as lifespan_module
from app.core.config import settings
from app.models.document_chunk import EMBEDDING_DIMENSIONS


class FakeConn:
    def __init__(self, column_type):
        self.column_type = column_type
        self.executed = []

    async def execute(self, statement):
        self.executed.append(str(statement))

    async def scalar(self, statement):
        return self.column_type


class FakeEngine:
    def __init__(self, column_type=None, error: Exception | None = None):
        self.conn = FakeConn(column_type)
        self.error = error
        self.disposed = False

    @asynccontextmanager
    async def connect(self):
        if self.error:
            raise self.error
        yield self.conn

    async def dispose(self):
        self.disposed = True


@pytest.fixture
def startup(monkeypatch):
    state = SimpleNamespace(
        engine=FakeEngine("vector(1536)"),
        redis=SimpleNamespace(ok=True, latency_ms=1.5, error=None),
        calls=[],
    )

    async def check_redis():
        state.calls.append("check_redis")
        return state.redis

    async def close_redis():
        state.calls.append("close_redis")

    monkeypatch.setattr(lifespan_module, "engine", state.engine)
    monkeypatch.setattr(
        lifespan_module, "setup_logging", lambda *a: state.calls.append("logging")
    )
    monkeypatch.setattr(
        lifespan_module, "validate_jwt_keys", lambda: state.calls.append("jwt")
    )
    monkeypatch.setattr(
        lifespan_module, "init_redis", lambda: state.calls.append("init")
    )
    monkeypatch.setattr(lifespan_module, "check_redis", check_redis)
    monkeypatch.setattr(lifespan_module, "close_redis", close_redis)
    monkeypatch.setattr(settings, "PGVECTOR_ENABLED", True)
    return state


async def test_startup_and_shutdown(startup, caplog):
    caplog.set_level(logging.INFO, logger=lifespan_module.logger.name)
    async with lifespan_module.lifespan(FastAPI()):
        assert startup.calls == ["logging", "jwt", "init", "check_redis"]
        assert startup.engine.conn.executed[0] == "SELECT 1"
        assert not startup.engine.disposed
    assert startup.calls[-1] == "close_redis"
    assert startup.engine.disposed
    messages = [r.getMessage() for r in caplog.records]
    assert "redis_connected" in messages and "startup" in messages
    assert "shutdown" in messages
    assert "pgvector_setting_mismatch" not in messages


async def test_startup_continues_when_redis_is_down(startup, caplog):
    startup.redis = SimpleNamespace(ok=False, latency_ms=None, error="refused")
    async with lifespan_module.lifespan(FastAPI()):
        pass
    assert "redis_unreachable_at_startup" in [r.getMessage() for r in caplog.records]
    assert startup.engine.disposed


async def test_engine_is_disposed_even_if_closing_redis_fails(startup, monkeypatch):
    async def broken_close():
        raise ConnectionError("redis gone")

    monkeypatch.setattr(lifespan_module, "close_redis", broken_close)
    with pytest.raises(ConnectionError):
        async with lifespan_module.lifespan(FastAPI()):
            pass
    assert startup.engine.disposed


async def test_embedding_dimension_mismatch_refuses_to_start(startup, monkeypatch):
    monkeypatch.setattr(settings, "EMBEDDING_DIMENSIONS", EMBEDDING_DIMENSIONS + 1)
    with pytest.raises(RuntimeError, match="EMBEDDING_DIMENSIONS"):
        async with lifespan_module.lifespan(FastAPI()):
            pass
    assert "jwt" not in startup.calls


async def test_warm_up_tolerates_an_unreachable_database(startup, caplog):
    startup.engine.error = OSError("connection refused")
    await lifespan_module._warm_up_database()
    assert "database_unreachable_at_startup" in [r.getMessage() for r in caplog.records]


async def test_warm_up_without_the_chunks_table(startup, caplog):
    startup.engine.conn.column_type = None
    await lifespan_module._warm_up_database()
    assert "pgvector_setting_mismatch" not in [r.getMessage() for r in caplog.records]


@pytest.mark.parametrize(
    ("column_type", "pgvector", "mismatch"),
    [
        ("vector(1536)", True, False),
        ("double precision[]", False, False),
        ("double precision[]", True, True),
        ("vector(1536)", False, True),
    ],
)
async def test_warm_up_checks_the_pgvector_setting(
    startup, monkeypatch, caplog, column_type, pgvector, mismatch
):
    monkeypatch.setattr(settings, "PGVECTOR_ENABLED", pgvector)
    startup.engine.conn.column_type = column_type
    await lifespan_module._warm_up_database()
    logged = [r.getMessage() for r in caplog.records]
    assert ("pgvector_setting_mismatch" in logged) is mismatch

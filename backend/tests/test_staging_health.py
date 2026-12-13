from contextlib import contextmanager

import pytest
from fastapi import HTTPException

from app import main


def test_health_performs_database_round_trip_and_reports_cache(monkeypatch):
    calls = []

    class Connection:
        def execute(self, statement):
            calls.append(statement)
            return self

        def fetchone(self):
            return (1,)

    @contextmanager
    def connection():
        yield Connection()

    monkeypatch.setattr(main, "db_connection", connection)
    monkeypatch.setattr(main, "cache_status", lambda: {"enabled": True, "backend": "redis", "status": "ok"})
    monkeypatch.setattr(main.sqlite3, "pool_status", lambda: {"pool_count": 1})
    monkeypatch.setattr(main, "DATABASE_PATH", "postgresql://staging/db")

    result = main.health()

    assert calls == ["SELECT 1"]
    assert result["status"] == "ok"
    assert result["database"] == {"status": "ok", "backend": "postgres"}
    assert result["cache"]["status"] == "ok"


def test_health_returns_503_when_database_round_trip_fails(monkeypatch):
    @contextmanager
    def unavailable():
        raise RuntimeError("database unavailable")
        yield  # pragma: no cover

    monkeypatch.setattr(main, "db_connection", unavailable)

    with pytest.raises(HTTPException) as error:
        main.health()

    assert error.value.status_code == 503

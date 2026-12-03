import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.current_affairs_worker import archive_window, run_archive_poll, run_relevance_refresh


def test_archive_window_clamps_month_end_and_preserves_rolling_range():
    start, end = archive_window(date(2026, 3, 31), 1)
    assert start == date(2026, 2, 28)
    assert end == date(2026, 3, 31)


def test_archive_window_handles_year_boundary():
    start, end = archive_window(date(2026, 1, 15), 2)
    assert start == date(2025, 11, 15)
    assert end == date(2026, 1, 15)


def test_archive_poll_persists_discovery_and_insert_counts():
    calls = []
    def fake_backfill(path, start, end):
        assert path == "db.sqlite"
        assert start == date(2025, 12, 2)
        assert end == date(2026, 12, 2)
        return {"sources": [
            {"source": "pib", "status": "completed", "discovered": 12, "inserted": 8},
            {"source": "rbi", "status": "completed", "discovered": 5, "inserted": 3},
        ]}
    def fake_record(*args):
        calls.append(args)

    result = run_archive_poll(
        "db.sqlite", date(2026, 12, 2), 12,
        backfill_fn=fake_backfill, record_fn=fake_record,
    )
    assert result["status"] == "completed"
    assert result["discovered"] == 17
    assert result["inserted"] == 11
    assert calls[0][1] == "archive_backfill"
    assert calls[0][2] == "completed"
    assert calls[0][5:7] == (17, 11)


def test_archive_poll_reports_partial_failures():
    calls = []
    def fake_backfill(*_args):
        return {"sources": [
            {"source": "pib", "status": "completed", "discovered": 4, "inserted": 2},
            {"source": "rbi", "status": "failed", "error": "timeout", "discovered": 0, "inserted": 0},
        ]}
    result = run_archive_poll(
        "db.sqlite", date(2026, 12, 2), 12,
        backfill_fn=fake_backfill, record_fn=lambda *args: calls.append(args),
    )
    assert result["status"] == "completed_with_warnings"
    assert calls[0][7] == "rbi: timeout"


def test_archive_poll_does_not_hide_unexpected_failure():
    calls = []
    result = run_archive_poll(
        "db.sqlite", date(2026, 12, 2), 12,
        backfill_fn=lambda *_args: (_ for _ in ()).throw(RuntimeError("boom")),
        record_fn=lambda *args: calls.append(args),
    )
    assert result["status"] == "failed"
    assert calls[0][2] == "failed"
    assert "RuntimeError" in calls[0][7]


def test_relevance_refresh_records_batch_results():
    calls = []
    def fake_refresh(path, batch_size):
        assert path == "db.sqlite"
        assert batch_size == 75
        return {"items_refreshed": 60, "mapped": 48, "unmapped": 12, "classifier_version": "syllabus-pyq-v1"}
    result = run_relevance_refresh(
        "db.sqlite", refresh_fn=fake_refresh,
        record_fn=lambda *args: calls.append(args), batch_size=75,
    )
    assert result["status"] == "completed"
    assert result["items_refreshed"] == 60
    assert calls[0][1] == "relevance_refresh"
    assert calls[0][2] == "completed"
    assert calls[0][5:7] == (60, 48)


def test_relevance_refresh_records_failures_without_stopping_worker():
    calls = []
    result = run_relevance_refresh(
        "db.sqlite",
        refresh_fn=lambda *_args: (_ for _ in ()).throw(RuntimeError("refresh failed")),
        record_fn=lambda *args: calls.append(args),
        batch_size=75,
    )
    assert result["status"] == "failed"
    assert result["items_refreshed"] == 0
    assert "RuntimeError" in result["error"]
    assert calls[0][1] == "relevance_refresh"
    assert calls[0][2] == "failed"

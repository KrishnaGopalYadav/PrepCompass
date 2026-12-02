import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.current_affairs import ensure_current_affairs_schema
from app.current_affairs_worker import run_scheduled_editions, scheduled_edition_periods


def _database(path):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO users(id) VALUES(1)")
    ensure_current_affairs_schema(path)
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE candidate_exam_targets(
            user_id INTEGER NOT NULL, exam_id TEXT NOT NULL, priority INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY(user_id,exam_id))""")
        db.execute("INSERT INTO candidate_exam_targets(user_id,exam_id,priority) VALUES(1,'upsc_cse',1)")


def test_scheduled_periods_cover_recent_days_previous_week_and_month():
    periods = scheduled_edition_periods(date(2026, 12, 2))
    assert periods == [
        ("daily", date(2026, 12, 1), date(2026, 12, 1)),
        ("daily", date(2026, 11, 30), date(2026, 11, 30)),
        ("daily", date(2026, 11, 29), date(2026, 11, 29)),
        ("weekly", date(2026, 11, 23), date(2026, 11, 29)),
        ("monthly", date(2026, 11, 1), date(2026, 11, 30)),
    ]


def test_scheduler_generates_for_target_exam_and_skips_existing_periods(tmp_path):
    path = str(tmp_path / "scheduled.db")
    _database(path)
    generated = []

    def fake_generate(user_id, exam_id, edition_type, start, end):
        generated.append((user_id, exam_id, edition_type, start, end))
        with sqlite3.connect(path) as db:
            db.execute("""INSERT INTO current_affairs_editions
                (user_id,edition_type,exam_id,period_start,period_end,version,title,content_json,
                 source_item_ids_json,provider,model,created_at)
                VALUES(?,?,?,?,?,1,'test','{}','[]','test','test','2026-12-02T00:00:00+00:00')""",
                (user_id, edition_type, exam_id, start.isoformat(), end.isoformat()))

    now = datetime(2026, 12, 2, 7, tzinfo=ZoneInfo("Asia/Kolkata"))
    first = run_scheduled_editions(path, now, generate_fn=fake_generate,
                                   approved_items_fn=lambda *_args: [1])
    second = run_scheduled_editions(path, now, generate_fn=fake_generate,
                                    approved_items_fn=lambda *_args: [1])
    assert first["generated"] == 5
    assert len(generated) == 5
    assert second["generated"] == 0
    assert second["skipped"] == 5


def test_scheduler_skips_periods_without_approved_sources(tmp_path):
    path = str(tmp_path / "scheduled.db")
    _database(path)
    called = []
    now = datetime(2026, 12, 2, 7, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = run_scheduled_editions(path, now, generate_fn=lambda *args: called.append(args),
                                    approved_items_fn=lambda *_args: [])
    assert result["generated"] == 0
    assert result["skipped"] == 5
    assert called == []


def test_scheduler_records_provider_failures_and_retries_on_next_run(tmp_path):
    path = str(tmp_path / "scheduled.db")
    _database(path)
    now = datetime(2026, 12, 2, 7, tzinfo=ZoneInfo("Asia/Kolkata"))
    result = run_scheduled_editions(path, now,
        generate_fn=lambda *_args: (_ for _ in ()).throw(RuntimeError("provider offline")),
        approved_items_fn=lambda *_args: [1])
    assert result["status"] == "completed_with_warnings"
    assert result["generated"] == 0
    assert len(result["errors"]) == 5
    with sqlite3.connect(path) as db:
        job = db.execute("SELECT job_type,status FROM current_affairs_jobs ORDER BY id DESC LIMIT 1").fetchone()
    assert job == ("scheduled_editions", "completed_with_warnings")

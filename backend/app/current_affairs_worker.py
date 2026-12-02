"""Periodic current-affairs feed polling and historical archive backfill.

Discovered archive/feed records remain pending editorial review. The worker is
safe to restart: both ingestion paths are idempotent and record job outcomes.
"""
from __future__ import annotations

import os
import signal
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

from app import db as sqlite3
from app.archive_backfill import backfill as run_archive_backfill
from app.current_affairs import (
    ensure_current_affairs_schema,
    ingest_source,
    list_sources,
    record_job,
)

DATABASE = os.getenv("DATABASE_URL") or os.getenv(
    "DATABASE_PATH", str(Path(__file__).resolve().parents[1] / "data" / "prepcompass.db")
)
FEED_INTERVAL = max(900, int(os.getenv("CURRENT_AFFAIRS_POLL_SECONDS", "21600")))
ARCHIVE_INTERVAL = max(3600, int(os.getenv("CURRENT_AFFAIRS_ARCHIVE_POLL_SECONDS", "86400")))
ARCHIVE_MONTHS = max(1, min(36, int(os.getenv("CURRENT_AFFAIRS_ARCHIVE_MONTHS", "12"))))
ARCHIVE_ENABLED = os.getenv("CURRENT_AFFAIRS_ARCHIVE_BACKFILL_ENABLED", "true").lower() in {
    "1", "true", "yes", "on"
}
running = True


def stop(*_args):
    global running
    running = False


def archive_window(today: date, months: int = ARCHIVE_MONTHS) -> tuple[date, date]:
    """Return an inclusive rolling month window, clamping month-end dates."""
    months = max(1, min(36, int(months)))
    month_index = today.year * 12 + today.month - 1 - months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    next_month_index = year * 12 + month_zero + 1
    next_year, next_month_zero = divmod(next_month_index, 12)
    first_next_month = date(next_year, next_month_zero + 1, 1)
    last_day = (first_next_month - __import__("datetime").timedelta(days=1)).day
    start = date(year, month, min(today.day, last_day))
    return start, today


def run_feed_poll(database_path: str = DATABASE) -> dict:
    started = datetime.now(timezone.utc).isoformat()
    discovered = new_items = 0
    errors = []
    for source in list_sources(database_path):
        if not source["enabled"] or not source["has_feed"]:
            continue
        try:
            result = ingest_source(database_path, source["id"])
            discovered += int(result.get("discovered", 0))
            new_items += int(result.get("new_items", 0))
            if result.get("status") != "completed":
                errors.append(source["source_key"] + ": feed failed")
        except Exception as exc:
            errors.append(source["source_key"] + ": " + type(exc).__name__)
    status = "failed" if errors and discovered == 0 else "completed_with_warnings" if errors else "completed"
    record_job(
        database_path, "feed_poll", status, started,
        datetime.now(timezone.utc).isoformat(), discovered, new_items, "; ".join(errors)
    )
    result = {"status": status, "discovered": discovered, "new_items": new_items, "errors": errors}
    print(f"Current affairs feed poll {status}: {discovered} entries, {new_items} new", flush=True)
    return result


def run_archive_poll(
    database_path: str = DATABASE,
    today: date | None = None,
    months: int = ARCHIVE_MONTHS,
    backfill_fn: Callable | None = None,
    record_fn: Callable | None = None,
) -> dict:
    """Backfill official archive indexes and persist a coverage/job report."""
    started = datetime.now(timezone.utc).isoformat()
    end = today or date.today()
    start, end = archive_window(end, months)
    fetch_archive = backfill_fn or run_archive_backfill
    save_job = record_fn or record_job
    try:
        report = fetch_archive(database_path, start, end)
        sources = report.get("sources", [])
        discovered = sum(int(item.get("discovered", 0)) for item in sources)
        inserted = sum(int(item.get("inserted", 0)) for item in sources)
        failures = [item for item in sources if item.get("status") == "failed"]
        status = "failed" if sources and len(failures) == len(sources) else (
            "completed_with_warnings" if failures else "completed"
        )
        errors = "; ".join(
            f'{item.get("source", "unknown")}: {item.get("error", "archive fetch failed")}'
            for item in failures
        )
        save_job(
            database_path, "archive_backfill", status, started,
            datetime.now(timezone.utc).isoformat(), discovered, inserted, errors
        )
        return {
            "status": status, "period_start": start.isoformat(), "period_end": end.isoformat(),
            "discovered": discovered, "inserted": inserted, "sources": sources,
        }
    except Exception as exc:
        save_job(
            database_path, "archive_backfill", "failed", started,
            datetime.now(timezone.utc).isoformat(), 0, 0, type(exc).__name__ + ": " + str(exc)[:300]
        )
        return {"status": "failed", "period_start": start.isoformat(), "period_end": end.isoformat(),
                "discovered": 0, "inserted": 0, "sources": [], "error": type(exc).__name__}


def main():
    global DATABASE
    if not DATABASE.startswith(("postgres://", "postgresql://")):
        Path(DATABASE).parent.mkdir(parents=True, exist_ok=True)
    ensure_current_affairs_schema(DATABASE)
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    run_feed_poll()
    next_archive = 0.0
    next_feed = time.monotonic() + FEED_INTERVAL
    while running:
        now = time.monotonic()
        if ARCHIVE_ENABLED and now >= next_archive:
            result = run_archive_poll()
            print(
                f"Current affairs archive backfill {result['status']}: "
                f"{result['inserted']} new records for {result['period_start']} to {result['period_end']}",
                flush=True,
            )
            next_archive = time.monotonic() + ARCHIVE_INTERVAL
        if now >= next_feed:
            run_feed_poll()
            next_feed = time.monotonic() + FEED_INTERVAL
        time.sleep(5)


if __name__ == "__main__":
    main()

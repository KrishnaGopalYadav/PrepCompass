"""Official syllabus document change monitoring.

Only official-publisher syllabus sources are checked. This records HTTP metadata
changes without downloading or redistributing source documents. A changed source
creates an auditable event; syllabus content is not silently rewritten from headers.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app import db
from app.source_acquisition import _publisher_robots_allows, _safe_source_url


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_syllabus_monitor_schema(database_path: str) -> None:
    with db.connect(database_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(syllabus_sources)")}
        for name, definition in {
            "last_checked_at": "TEXT",
            "last_remote_fingerprint": "TEXT",
        }.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE syllabus_sources ADD COLUMN {name} {definition}")
        connection.execute("""CREATE TABLE IF NOT EXISTS syllabus_source_check_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL REFERENCES syllabus_sources(source_id) ON DELETE CASCADE,
            checked_at TEXT NOT NULL,
            check_status TEXT NOT NULL,
            http_status INTEGER,
            etag TEXT,
            last_modified TEXT,
            content_length TEXT,
            content_type TEXT,
            previous_fingerprint TEXT,
            current_fingerprint TEXT,
            change_detected INTEGER NOT NULL DEFAULT 0,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            error TEXT NOT NULL DEFAULT '',
            UNIQUE(source_id,checked_at)
        )""")
        connection.execute("""CREATE INDEX IF NOT EXISTS idx_syllabus_source_checks
            ON syllabus_source_check_events(source_id,checked_at)""")
        connection.commit()


def _safe_document_host(document_url: str, landing_url: str) -> str:
    document = urlparse(document_url)
    landing = urlparse(landing_url)
    if (document.scheme != "https" or landing.scheme != "https" or
            not document.hostname or not landing.hostname or
            document.hostname.lower() != landing.hostname.lower() or
            document.username or document.password or document.port not in (None, 443)):
        raise ValueError("Official syllabus document and landing page must share one HTTPS publisher host")
    return document.hostname.lower()


def run_syllabus_source_checks(database_path: str, source_ids: list[str] | None = None,
                               limit: int = 100) -> dict:
    """Check official syllabus source headers and persist change events."""
    ensure_syllabus_monitor_schema(database_path)
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        sources = [dict(row) for row in connection.execute("""SELECT source_id,exam_id,cycle_year,
            title,document_url,landing_url,verification_status,last_remote_fingerprint
            FROM syllabus_sources WHERE verification_status IN ('official_publisher','official_gazette')
            ORDER BY exam_id,cycle_year DESC,source_id""").fetchall()]
    if source_ids is not None:
        allowed = set(source_ids)
        sources = [source for source in sources if source["source_id"] in allowed]
    checked = changed = failed = skipped = 0
    errors = []
    for source in sources[:max(1, min(500, limit))]:
        checked += 1
        try:
            host = _safe_document_host(source["document_url"], source["landing_url"])
            url = _safe_source_url(source["document_url"], host)
            if not _publisher_robots_allows(url, host):
                raise ValueError("Publisher robots.txt disallows syllabus document checks")
            with httpx.Client(timeout=15.0, follow_redirects=False,
                              headers={"User-Agent": "PrepCompass-Syllabus-Monitor/1.0"}) as client:
                response = client.head(url)
            status = int(response.status_code)
            if status != 200:
                check_status = "head_not_supported" if status in {405, 501} else "http_unavailable"
                metadata = {"url": url, "http_status": status}
                etag = last_modified = content_length = content_type = None
                fingerprint = None
            else:
                etag = response.headers.get("etag")
                last_modified = response.headers.get("last-modified")
                content_length = response.headers.get("content-length")
                content_type = response.headers.get("content-type")
                metadata = {"url": url, "etag": etag, "last_modified": last_modified,
                            "content_length": content_length, "content_type": content_type}
                fingerprint = hashlib.sha256(json.dumps(metadata, sort_keys=True).encode()).hexdigest()
                check_status = "metadata_available" if any((etag, last_modified, content_length)) else "metadata_unavailable"
            previous = source.get("last_remote_fingerprint")
            change_detected = bool(previous and fingerprint and previous != fingerprint)
            with db.connect(database_path) as connection:
                connection.execute("""INSERT OR IGNORE INTO syllabus_source_check_events(
                    source_id,checked_at,check_status,http_status,etag,last_modified,content_length,
                    content_type,previous_fingerprint,current_fingerprint,change_detected,metadata_json,error)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (source["source_id"], now_iso(), check_status, status, etag, last_modified,
                     content_length, content_type, previous, fingerprint, int(change_detected),
                     json.dumps(metadata, ensure_ascii=False), ""))
                connection.execute("""UPDATE syllabus_sources SET last_checked_at=?,
                    last_remote_fingerprint=COALESCE(?,last_remote_fingerprint) WHERE source_id=?""",
                    (now_iso(), fingerprint, source["source_id"]))
            changed += int(change_detected)
            skipped += int(check_status in {"head_not_supported", "metadata_unavailable"})
        except Exception as exc:
            failed += 1
            error = type(exc).__name__ + ": " + str(exc)[:240]
            errors.append(source["source_id"] + ": " + error)
            with db.connect(database_path) as connection:
                connection.execute("""INSERT INTO syllabus_source_check_events(
                    source_id,checked_at,check_status,error,metadata_json)
                    VALUES(?,?,'failed',?,'{}')""",
                    (source["source_id"], now_iso(), error))
                connection.execute("UPDATE syllabus_sources SET last_checked_at=? WHERE source_id=?",
                                   (now_iso(), source["source_id"]))
    return {"status": "completed_with_warnings" if failed else "completed",
            "sources_checked": checked, "source_changes_detected": changed,
            "checks_without_metadata": skipped, "sources_failed": failed, "errors": errors}


def list_syllabus_source_events(database_path: str, limit: int = 100) -> list[dict]:
    ensure_syllabus_monitor_schema(database_path)
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        rows = connection.execute("""SELECT e.*,s.exam_id,s.cycle_year,s.title AS source_title,
            s.document_url,s.verification_status
            FROM syllabus_source_check_events e JOIN syllabus_sources s ON s.source_id=e.source_id
            ORDER BY e.checked_at DESC,e.id DESC LIMIT ?""", (max(1, min(500, limit)),)).fetchall()
        return [dict(row) for row in rows]

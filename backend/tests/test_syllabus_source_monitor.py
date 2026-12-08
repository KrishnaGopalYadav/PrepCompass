import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
from app.resource_catalog import ensure_resource_schema
from app.syllabus_catalog import ensure_syllabus_schema, seed_syllabus_catalog
from app.syllabus_expansion import seed_syllabus_expansions
import app.syllabus_source_monitor as monitor


def setup(path):
    from app import main
    main.DATABASE_PATH = str(path)
    main.initialise_database()
    ensure_syllabus_schema(str(path))
    seed_syllabus_catalog(str(path))
    ensure_resource_schema(str(path))
    seed_syllabus_expansions(str(path))
    return str(path)


def test_official_syllabus_source_header_changes_are_audited(monkeypatch, tmp_path):
    path = setup(tmp_path / "syllabus-monitor.db")
    monkeypatch.setattr(monitor, "_safe_source_url", lambda url, host: url)
    monkeypatch.setattr(monitor, "_publisher_robots_allows", lambda url, host: True)
    class Response:
        status_code = 200
        def __init__(self, etag):
            self.headers = {"etag": etag, "last-modified": "Tue, 01 Dec 2026 00:00:00 GMT",
                            "content-length": "12000", "content-type": "application/pdf"}
    current = {"etag": '"rev-1"'}
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def head(self, url): return Response(current["etag"])
    monkeypatch.setattr(monitor.httpx, "Client", Client)
    first = monitor.run_syllabus_source_checks(path, ["upsc-cse-2026-notice"])
    second = monitor.run_syllabus_source_checks(path, ["upsc-cse-2026-notice"])
    assert first["sources_checked"] == 1 and first["source_changes_detected"] == 0
    assert second["source_changes_detected"] == 0
    current["etag"] = '"rev-2"'
    third = monitor.run_syllabus_source_checks(path, ["upsc-cse-2026-notice"])
    assert third["source_changes_detected"] == 1
    events = monitor.list_syllabus_source_events(path)
    assert any(row["change_detected"] and row["current_fingerprint"] for row in events)
    assert any(row["check_status"] == "metadata_available" for row in events)


def test_syllabus_monitor_skips_mirrored_non_official_sources(tmp_path):
    path = setup(tmp_path / "syllabus-monitor-mirror.db")
    result = monitor.run_syllabus_source_checks(path, ["uppsc-pcs-2026-notice"])
    assert result["sources_checked"] == 0

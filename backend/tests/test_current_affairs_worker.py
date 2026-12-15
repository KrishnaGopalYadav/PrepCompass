import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.current_affairs_worker import (archive_window, run_archive_poll, run_relevance_refresh,
                                        run_pending_pyq_classification, run_auto_map_pyq_candidates,
                                        run_pyq_classification_cycle, run_feed_poll,
                                        consume_agent_outbox_event)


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


def test_knowledge_refresh_rebuilds_each_user_index(tmp_path):
    from app import db
    from app.current_affairs_worker import run_knowledge_refresh
    path = str(tmp_path / "knowledge-refresh.db")
    with db.connect(path) as connection:
        connection.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        connection.executemany("INSERT INTO users(id) VALUES(?)", [(1,), (2,), (3,)])
    calls, jobs = [], []
    def rebuild(database_path, user_id):
        calls.append((database_path, user_id))
        return {"chunk_count": user_id * 10}
    result = run_knowledge_refresh(
        path, rebuild_fn=rebuild, record_fn=lambda *args: jobs.append(args)
    )
    assert result == {"status": "completed", "users_refreshed": 3, "indexed_chunks": 60, "error": ""}
    assert [item[1] for item in calls] == [1, 2, 3]
    assert jobs[0][1] == "knowledge_refresh"


def test_pyq_source_discovery_only_persists_official_pdf_candidates(tmp_path, monkeypatch):
    import app.current_affairs_worker as worker
    from app.resource_catalog import ensure_resource_schema
    path = str(tmp_path / "pyq-discovery.db")
    ensure_resource_schema(path)
    monkeypatch.setattr(worker, "list_resource_sources", lambda _path: [{
        "source_id": "upsc-pyq-current", "enabled": 1,
        "landing_url": "https://www.upsc.gov.in/exam-documents/question-papers/",
    }])
    saved, jobs = [], []
    def record_links(database_path, source_id, urls):
        saved.append((source_id, urls))
        return [{"review_status": "pending_mapping"} for _ in urls]
    result = worker.run_pyq_source_discovery(
        path,
        fetcher=lambda *_args: "<html>official listing</html>",
        discoverer=lambda *_args: [{"url":"https://www.upsc.gov.in/files/cse-2026.pdf","label":"CSE 2026"}],
        record_links_fn=record_links,
        record_fn=lambda *args: jobs.append(args),
    )
    assert result["status"] == "completed"
    assert result["pdf_links_discovered"] == 1
    assert saved == [("upsc-pyq-current", ["https://www.upsc.gov.in/files/cse-2026.pdf"])]
    assert jobs[0][1] == "pyq_source_discovery"


def test_scheduled_pyq_discovery_infers_paper_metadata_without_approving_candidate(tmp_path, monkeypatch):
    import sqlite3
    import app.current_affairs_worker as worker
    from app import db
    from app.resource_catalog import ensure_resource_schema
    path = str(tmp_path / "pyq-inferred.db")
    ensure_resource_schema(path)
    monkeypatch.setattr(worker, "list_resource_sources", lambda _path: [{
        "source_id": "upsc-pyq-current", "enabled": 1,
        "landing_url": "https://www.upsc.gov.in/exam-documents/question-papers/",
    }])
    result = worker.run_pyq_source_discovery(
        path,
        fetcher=lambda *_args: "<html>official listing</html>",
        discoverer=lambda *_args: [{"url":"https://www.upsc.gov.in/files/2026-cse-prelims-gs1.pdf","label":"Civil Services Preliminary Examination 2026 General Studies Paper I"}],
        inferer=lambda *_args: {
            "exam_ids":["upsc_cse"],"cycle_year":2026,"stage":"preliminary",
            "paper_code":"GS-I","title":"Civil Services Preliminary General Studies Paper I",
            "language":"English","confidence":0.94,
        },
        record_fn=lambda *_args: None,
    )
    assert result["pdf_links_discovered"] == 1
    with db.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute("SELECT * FROM discovered_pdf_links").fetchone()
    assert row["inferred_exam_ids_json"] == '["upsc_cse"]'
    assert row["inferred_cycle_year"] == 2026
    assert row["inferred_paper_code"] == "GS-I"
    assert row["metadata_status"] == "suggested"
    assert row["review_status"] == "pending_mapping"



def test_background_worker_classifies_pending_pyqs_without_candidate_action(tmp_path):
    import asyncio
    import sqlite3

    path = str(tmp_path / "auto-classify.db")
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE users(id INTEGER PRIMARY KEY);
            INSERT INTO users(id) VALUES(1),(2);
            CREATE TABLE resource_documents(
                id INTEGER PRIMARY KEY, created_by_user_id INTEGER
            );
            INSERT INTO resource_documents(id,created_by_user_id) VALUES(10,1),(11,NULL);
            CREATE TABLE pyq_questions(
                id INTEGER PRIMARY KEY, document_id INTEGER, review_source TEXT,
                review_status TEXT, classification_status TEXT
            );
            INSERT INTO pyq_questions VALUES
                (1,10,'pdf_extraction','pending_review','unclassified'),
                (2,11,'pdf_extraction','pending_review','unclassified');
        """)

    calls = []
    async def fake_classifier(database_path, document_id, user_id, limit=100):
        calls.append((document_id, user_id, limit))
        return {"processed": 1, "ai_classified": 1, "provider_failures": []}

    result = run_pending_pyq_classification(path, classifier=fake_classifier)
    assert result["documents_processed"] == 3
    assert result["questions_processed"] == 3
    assert result["questions_classified"] == 3
    assert len(calls) == 3
    assert (10, 1, 100) in calls
    assert (11, 1, 100) in calls and (11, 2, 100) in calls



def test_high_confidence_official_paper_metadata_maps_for_all_users(tmp_path):
    import sqlite3
    from app.resource_catalog import ensure_resource_schema
    from app.stage2_engine import ensure_stage2_schema
    from app.document_pipeline import ensure_document_pipeline_schema

    path = str(tmp_path / "auto-map-papers.db")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO users(id) VALUES(?)", [(1,), (2,)])
    ensure_resource_schema(path)
    ensure_stage2_schema(path)
    ensure_document_pipeline_schema(path)
    with sqlite3.connect(path) as db:
        db.execute("""INSERT INTO discovered_pdf_links(
            source_id,document_url,first_seen_at,last_seen_at,discovery_count,
            inferred_exam_ids_json,inferred_cycle_year,inferred_stage,inferred_paper_code,
            inferred_title,inferred_language,inference_confidence,metadata_status)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("upsc-pyq-current","https://www.upsc.gov.in/files/cse-2024-gs1.pdf",
             "2026-12-04","2026-12-04",1,'["upsc_cse"]',2024,"preliminary","GS-I",
             "Civil Services Preliminary General Studies Paper I","English",0.96,"suggested"))

    result = run_auto_map_pyq_candidates(path)
    assert result["candidates_checked"] == 1
    assert result["papers_created"] == 1
    assert result["user_exam_mappings_created"] == 1
    with sqlite3.connect(path) as db:
        document = db.execute("SELECT rights_status,created_by_user_id FROM resource_documents").fetchone()
        mappings = db.execute("SELECT COUNT(*),MIN(review_status),MIN(rights_status) FROM pyq_link_mappings").fetchone()
        candidate_status = db.execute("SELECT review_status FROM discovered_pdf_links").fetchone()[0]
    assert document == ("link_only", None)
    assert mappings == (1, "auto_classified", "link_only")
    assert candidate_status == "auto_classified"



def test_pyq_classification_refreshes_rag_only_when_questions_were_classified():
    calls = []
    classified = {"questions_classified": 4, "status": "completed"}
    refreshed = {"status": "completed", "users_refreshed": 2, "indexed_chunks": 120}
    result = run_pyq_classification_cycle(
        "db.sqlite",
        classification_fn=lambda path: (calls.append(("classify", path)) or classified),
        refresh_fn=lambda path: (calls.append(("refresh", path)) or refreshed),
    )
    assert result == {"classification": classified, "knowledge_refresh": refreshed}
    assert calls == [("classify", "db.sqlite"), ("refresh", "db.sqlite")]


def test_pyq_classification_does_not_rebuild_rag_when_no_question_mapping_changed():
    calls = []
    classified = {"questions_classified": 0, "status": "completed"}
    result = run_pyq_classification_cycle(
        "db.sqlite",
        classification_fn=lambda path: classified,
        refresh_fn=lambda path: calls.append(("refresh", path)),
    )
    assert result == {"classification": classified, "knowledge_refresh": None}
    assert calls == []



def test_pdf_pipeline_classifies_newly_extracted_pages_before_rag_refresh():
    from app.current_affairs_worker import run_rights_cleared_pdf_pipeline
    calls = []
    def acquire(path):
        calls.append(("acquire",path))
        return {"pdfs_downloaded":2,"rights_policy":{"documents_rights_enabled":2,"documents_rights_revoked":0}}
    async def classify(path):
        calls.append(("classify",path))
        return {"status":"completed","documents_classified":2,"provider_failures":0}
    def refresh(path):
        calls.append(("refresh",path))
        return {"status":"completed","users_refreshed":1,"indexed_chunks":24}
    result = run_rights_cleared_pdf_pipeline(
        "db.sqlite", acquisition_fn=acquire, classifier=classify, refresh_fn=refresh
    )
    assert [item[0] for item in calls] == ["acquire","classify","refresh"]
    assert result["pdf_classification"]["documents_classified"] == 2
    assert result["knowledge_refresh"]["indexed_chunks"] == 24


def test_pdf_pipeline_refreshes_rag_when_reuse_rights_are_revoked():
    from app.current_affairs_worker import run_rights_cleared_pdf_pipeline
    calls = []
    def acquire(path):
        return {"pdfs_downloaded":0,"rights_policy":{"documents_rights_enabled":0,"documents_rights_revoked":1}}
    def classify(path):
        calls.append("classify")
        return {"documents_classified":0}
    def refresh(path):
        calls.append("refresh")
        return {"status":"completed"}
    result = run_rights_cleared_pdf_pipeline(
        "db.sqlite", acquisition_fn=acquire, classifier=classify, refresh_fn=refresh
    )
    assert calls == ["refresh"]
    assert result["pdf_classification"] is None
    assert result["knowledge_refresh"]["status"] == "completed"



def test_pyq_discovery_uses_validated_free_ai_for_ambiguous_official_labels(tmp_path, monkeypatch):
    import app.current_affairs_worker as worker
    from app import db
    from app.resource_catalog import ensure_resource_schema
    path = str(tmp_path / "pyq-ai-inference.db")
    ensure_resource_schema(path)
    monkeypatch.setattr(worker, "list_resource_sources", lambda _path: [{
        "source_id": "upsc-pyq-current", "enabled": 1,
        "landing_url": "https://www.upsc.gov.in/exam-documents/question-papers/",
    }])
    result = worker.run_pyq_source_discovery(
        path,
        fetcher=lambda *_args: "<html>official listing</html>",
        discoverer=lambda *_args: [{
            "url": "https://www.upsc.gov.in/files/2026-csp-preliminary-general-studies-paper-i.pdf",
            "label": "CSP 2026 Preliminary General Studies Paper I",
        }],
        inferer=lambda *_args: None,
        ai_inferer=lambda *_args: {
            "exam_ids": ["upsc_cse"], "cycle_year": 2026, "stage": "preliminary",
            "paper_code": "GS-I", "title": "CSP 2026 Preliminary General Studies Paper I",
            "language": "en", "confidence": 0.91,
        },
        record_fn=lambda *_args: None,
    )
    assert result["pdf_links_discovered"] == 1
    with db.connect(path) as connection:
        row = connection.execute("SELECT metadata_status,inferred_exam_ids_json,inference_confidence FROM discovered_pdf_links").fetchone()
    assert row[0] == "suggested"
    assert row[1] == '["upsc_cse"]'
    assert row[2] == 0.91


def test_feed_poll_preserves_source_error_details(monkeypatch):
    jobs = []
    sources = [{
        "enabled": True,
        "has_feed": True,
        "id": 7,
        "source_key": "pib_features",
    }]

    monkeypatch.setattr("app.current_affairs_worker.list_sources", lambda _path: sources)
    monkeypatch.setattr(
        "app.current_affairs_worker.ingest_source",
        lambda *_args: (_ for _ in ()).throw(
            ValueError("Feed redirects are not followed; verify and update the curated URL.")
        ),
    )
    monkeypatch.setattr(
        "app.current_affairs_worker.record_job",
        lambda *args: jobs.append(args),
    )

    result = run_feed_poll("db.sqlite")

    assert result["status"] == "failed"
    assert result["discovered"] == 0
    assert result["new_items"] == 0
    assert result["errors"] == [
        "pib_features: ValueError: Feed redirects are not followed; verify and update the curated URL."
    ]
    assert jobs[0][2] == "failed"
    assert "Feed redirects are not followed" in jobs[0][7]


def test_agent_outbox_consumer_records_idempotent_inbox_receipts(tmp_path):
    from app.agent_control_plane import ensure_agent_control_plane_schema
    from app import db

    path = str(tmp_path / "agent-outbox-receipts.db")
    ensure_agent_control_plane_schema(path)
    event = {
        "event_id": "event-123",
        "event_type": "agent.task.succeeded",
        "aggregate_id": "task-123",
        "payload": {"task_id": "task-123", "result": {"items": 3}},
    }

    first = consume_agent_outbox_event(event, path)
    second = consume_agent_outbox_event(event, path)

    assert first == {"status": "recorded", "event_type": "agent.task.succeeded"}
    assert second == {"status": "duplicate", "event_type": "agent.task.succeeded"}
    with db.connect(path) as connection:
        rows = connection.execute(
            "SELECT consumer_name,event_id FROM agent_inbox_events"
        ).fetchall()
    assert len(rows) == 1
    assert rows[0]["consumer_name"] == "agent-worker-inbox-receipts-v1"
    assert rows[0]["event_id"] == "event-123"


def test_agent_outbox_dispatch_persists_inbox_receipt_in_same_sqlite_transaction(tmp_path):
    from datetime import datetime, timezone
    import json
    from app.agent_control_plane import ensure_agent_control_plane_schema, dispatch_outbox_events
    from app import db

    path = str(tmp_path / "agent-outbox-dispatch.db")
    ensure_agent_control_plane_schema(path)
    with db.connect(path) as connection:
        connection.execute(
            """INSERT INTO agent_outbox_events(
                event_id,aggregate_id,event_type,payload_json,created_at
            ) VALUES(?,?,?,?,?)""",
            (
                "event-dispatch-1",
                "task-dispatch-1",
                "agent.task.succeeded",
                json.dumps({"task_id": "task-dispatch-1"}),
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    result = dispatch_outbox_events(
        path,
        {"agent.task.succeeded": consume_agent_outbox_event},
    )

    assert result == {"delivered": 1, "unhandled": 0}
    with db.connect(path) as connection:
        receipt = connection.execute(
            "SELECT consumer_name,event_id FROM agent_inbox_events"
        ).fetchone()
        event = connection.execute(
            "SELECT published_at FROM agent_outbox_events WHERE event_id=?",
            ("event-dispatch-1",),
        ).fetchone()
    assert receipt["consumer_name"] == "agent-worker-inbox-receipts-v1"
    assert receipt["event_id"] == "event-dispatch-1"
    assert event["published_at"]

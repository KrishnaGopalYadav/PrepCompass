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
    monitor.ensure_syllabus_monitor_schema(str(path))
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
    result = monitor.run_syllabus_source_checks(path, ["uppsc-combined-2025-notice"])
    assert result["sources_checked"] == 0


def test_rights_cleared_official_syllabus_pdf_versions_create_ai_change_proposals(monkeypatch, tmp_path):
    import asyncio
    from app.source_document_pipeline import ensure_source_pdf_schema
    path = setup(tmp_path / "syllabus-content-versions.db")
    ensure_source_pdf_schema(path)
    with db.connect(path) as connection:
        source = connection.execute("""SELECT source_id,exam_id,document_url FROM syllabus_sources
            WHERE source_id='upsc-cse-2026-notice'""").fetchone()
        document_url = source[2]
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            extraction_status,content_type,document_kind,document_hash,page_count)
            VALUES('upsc-notifications',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (document_url,"UPSC CSE syllabus notice","UPSC","",
             '["upsc_cse"]','["gs.polity_governance.constitution"]',0.99,"auto_classified",
             "licensed","syllabus-meta-hash","2026-12-08","extracted_pdf","application/pdf",
             "pdf_reference","pdf-binary-1",1))
        doc_id = connection.execute("SELECT id FROM source_ingestion_documents WHERE document_url=?",
                                    (document_url,)).fetchone()[0]
        connection.execute("""INSERT INTO source_document_pages(
            document_id,page_number,text_content,text_hash,extraction_method,char_count)
            VALUES(?,1,?,'page-hash-1','text',100)""",
            (doc_id,"The official syllabus includes constitutional framework and fundamental rights."))
    first = monitor.capture_syllabus_document_versions(path)
    assert first["content_versions_created"] == 1
    assert first["change_proposals_created"] == 0
    with db.connect(path) as connection:
        connection.execute("""UPDATE source_document_pages SET text_content=?,text_hash='page-hash-2',
            char_count=? WHERE document_id=?""",
            ("The revised official syllabus adds a new constitutional governance heading and updated provisions.", 95, doc_id))
        connection.execute("UPDATE source_ingestion_documents SET document_hash='pdf-binary-2' WHERE id=?",(doc_id,))
    second = monitor.capture_syllabus_document_versions(path)
    assert second["content_versions_created"] == 1
    assert second["change_proposals_created"] == 1

    async def fake_generate_json(**kwargs):
        node = kwargs["input_data"]["current_nodes"][0]["node_id"]
        return {"data":{"summary":"Official syllabus wording changed.",
            "confidence":0.93,"changes":[{"change_type":"modified","official_heading":"Constitutional governance",
                "matched_node_ids":[node,"invented-node"],"rationale":"The official text differs."}]},
            "provider":"ollama","model":"test-model"}
    monkeypatch.setattr(monitor,"generate_json",fake_generate_json)
    result = asyncio.run(monitor.analyze_syllabus_change_proposals(path))
    assert result["proposals_analyzed"] == 1
    proposal = monitor.list_syllabus_change_proposals(path)[0]
    assert proposal["status"] == "proposed"
    assert proposal["confidence"] == 0.93
    assert "invented-node" not in proposal["proposal"]["changes"][0]["matched_node_ids"]


def test_syllabus_content_versions_require_rights_cleared_pdf_text(tmp_path):
    from app.source_document_pipeline import ensure_source_pdf_schema
    path = setup(tmp_path / "syllabus-content-link-only.db")
    ensure_source_pdf_schema(path)
    with db.connect(path) as connection:
        source = connection.execute("SELECT document_url FROM syllabus_sources WHERE source_id='upsc-cse-2026-notice'").fetchone()
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            extraction_status,content_type,document_kind,document_hash,page_count)
            VALUES('upsc-notifications',?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (source[0],"UPSC syllabus link","UPSC","","[]","[]",0,"metadata_only","link_only",
             "meta","2026-12-08","extracted_pdf","application/pdf","pdf_reference","hash",1))
        doc_id = connection.execute("SELECT id FROM source_ingestion_documents WHERE document_url=?",(source[0],)).fetchone()[0]
        connection.execute("""INSERT INTO source_document_pages(document_id,page_number,text_content,text_hash,
            extraction_method,char_count) VALUES(?,1,'Publisher reference only','hash','text',24)""",(doc_id,))
    result = monitor.capture_syllabus_document_versions(path)
    assert result["content_versions_created"] == 0



def test_low_confidence_syllabus_change_analysis_is_scheduled_for_retry(monkeypatch, tmp_path):
    import asyncio
    path = setup(tmp_path / "syllabus-analysis-retry.db")
    with db.connect(path) as connection:
        source_id = "upsc-cse-2026-notice"
        connection.execute("""INSERT INTO syllabus_document_content_versions(
            source_id,version_number,document_hash,content_hash,page_count,content_text,captured_at)
            VALUES(?,1,'doc-old','text-old',1,'Old official syllabus text','2026-12-01')""",(source_id,))
        previous_id = connection.execute("SELECT id FROM syllabus_document_content_versions WHERE source_id=?",(source_id,)).fetchone()[0]
        connection.execute("""INSERT INTO syllabus_document_content_versions(
            source_id,version_number,document_hash,content_hash,page_count,content_text,captured_at)
            VALUES(?,2,'doc-new','text-new',1,'New official syllabus text','2026-12-02')""",(source_id,))
        current_id = connection.execute("SELECT id FROM syllabus_document_content_versions WHERE source_id=? ORDER BY version_number DESC",(source_id,)).fetchone()[0]
        connection.execute("""INSERT INTO syllabus_change_proposals(
            source_id,exam_id,previous_version_id,current_version_id,previous_content_hash,
            current_content_hash,status,detected_at)
            VALUES(?,?,?,?,?,?,'low_confidence','2026-12-02')""",
            (source_id,"upsc_cse",previous_id,current_id,"text-old","text-new"))
    async def low_confidence(**kwargs):
        return {"data":{"summary":"Unable to confidently compare the source text.",
            "confidence":0.25,"changes":[]},"provider":"ollama","model":"test"}
    monkeypatch.setattr(monitor,"generate_json",low_confidence)
    result = asyncio.run(monitor.analyze_syllabus_change_proposals(path))
    assert result["proposals_analyzed"] == 1
    with db.connect(path) as connection:
        row = connection.execute("""SELECT status,analysis_attempts,analysis_next_attempt_at
            FROM syllabus_change_proposals""").fetchone()
    assert row[0] == "low_confidence"
    assert row[1] == 1
    assert row[2] is not None



def test_uppsc_pcs_2026_syllabus_source_is_official_commission_hosted(tmp_path):
    path = setup(tmp_path / "uppsc-official-source.db")
    with db.connect(path) as connection:
        row = connection.execute("""SELECT document_url,landing_url,verification_status
            FROM syllabus_sources WHERE source_id='uppsc-pcs-2026-notice'""").fetchone()
    assert row[0].startswith("https://uppsc.up.nic.in/OuterPages/View_Enclosure.aspx?")
    assert row[1] == "https://uppsc.up.nic.in/"
    assert row[2] == "official_publisher"

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.resource_catalog import ensure_resource_schema
from app.source_acquisition import (
    ensure_source_acquisition_schema, run_source_acquisition,
)


def test_official_source_pages_are_auto_classified_and_provenance_is_retained(tmp_path):
    path = str(tmp_path / "source-acquisition.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)

    html = """<!doctype html><html><head><title>India Code</title>
      <script>ignore this script</script></head><body>
      <h1>Constitutional and statutory resources</h1>
      <p>Constitution of India, fundamental rights, constitutional amendments,
      central legislation, governance and public administration references.</p>
      <a href="/handle/123456789/1362">Central Acts and Rules PDF reports</a>
      <a href="https://example.com/not-a-publisher-link">External news story</a>
      </body></html>"""

    result = run_source_acquisition(path, fetcher=lambda _url: (html, 200),
                                    source_ids=["indiacode"])
    assert result["sources_checked"] == 1
    assert result["sources_succeeded"] == 1
    assert result["documents_indexable"] >= 1

    from app import db
    with db.connect(path) as connection:
        connection.row_factory = db.Row
        rows = connection.execute(
            "SELECT * FROM source_ingestion_documents WHERE source_id='indiacode'"
        ).fetchall()
        state = connection.execute(
            "SELECT status,failure_count FROM source_ingestion_state WHERE source_id='indiacode'"
        ).fetchone()
    assert rows
    landing = next(row for row in rows if row["document_url"].endswith("indiacode.nic.in/"))
    assert "fundamental rights" in landing["excerpt_text"].lower()
    assert landing["rights_status"] == "link_only"
    assert "upsc_cse" in landing["exam_ids_json"]
    import json
    assert json.loads(landing["topic_ids_json"])
    assert landing["classification_confidence"] > 0
    assert state["status"] == "completed"
    assert state["failure_count"] == 0


def test_source_acquisition_is_idempotent_and_records_retry_backoff(tmp_path):
    path = str(tmp_path / "source-retry.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    html = "<html><body><h1>Annual report</h1><p>Official annual report, forest cover, biodiversity and conservation data.</p></body></html>"

    first = run_source_acquisition(path, fetcher=lambda _url: (html, 200),
                                   source_ids=["fsi-isfr"])
    from app import db
    with db.connect(path) as connection:
        connection.execute("UPDATE source_ingestion_state SET next_attempt_at='2000-01-01T00:00:00+00:00' WHERE source_id='fsi-isfr'")
    second = run_source_acquisition(path, fetcher=lambda _url: (html, 200),
                                    source_ids=["fsi-isfr"])
    assert first["sources_succeeded"] == 1
    # The page and each linked document are keyed by source and URL, not duplicated.
    with db.connect(path) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM source_ingestion_documents WHERE source_id='fsi-isfr'"
        ).fetchone()[0]
    assert count == second["documents_indexable"]

    with db.connect(path) as connection:
        connection.execute("UPDATE source_ingestion_state SET next_attempt_at='2000-01-01T00:00:00+00:00' WHERE source_id='fsi-isfr'")
    failed = run_source_acquisition(
        path, fetcher=lambda _url: (_ for _ in ()).throw(TimeoutError("temporary outage")),
        source_ids=["fsi-isfr"],
    )
    assert failed["sources_failed"] == 1
    with db.connect(path) as connection:
        retry = connection.execute("SELECT status,failure_count,next_attempt_at FROM source_ingestion_state WHERE source_id='fsi-isfr'").fetchone()
    assert retry[0] == "failed" and retry[1] == 1 and retry[2] > "2000"

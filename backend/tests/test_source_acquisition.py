import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.resource_catalog import ensure_resource_schema
from app import source_acquisition
from app.source_acquisition import (
    ensure_source_acquisition_schema, run_source_acquisition, classify_source_documents_with_ai,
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
    assert isinstance(json.loads(landing["topic_ids_json"]), list)
    assert landing["classification_status"] in {"auto_classified","metadata_only"}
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



def test_ambiguous_source_classification_uses_free_ai_and_deterministic_fallback(tmp_path, monkeypatch):
    import asyncio
    import json
    from app import db
    import app.source_acquisition as acquisition

    path = str(tmp_path / "source-ai-classification.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    with db.connect(path) as connection:
        for document_id in (1, 2):
            connection.execute("""INSERT INTO source_ingestion_documents(
                id,source_id,document_url,title,publisher,excerpt_text,exam_ids_json,
                classification_confidence,classification_status,rights_status,content_hash,fetched_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (document_id,"indiacode",f"https://www.indiacode.nic.in/doc/{document_id}",
                 "Constitutional rights","India Code",
                 "The Constitution protects fundamental rights and constitutional remedies. "
                 "This official legal text explains equality, liberty, judicial review and "
                 "the powers of Parliament in the constitutional framework. It describes the relationship "
                 "between the Union and states, the role of courts, the structure of legislatures, "
                 "the protection of minorities, and the constitutional duties of public institutions "
                 "in a democratic republic.",
                 '["upsc_cse"]',0,"metadata_only","link_only",f"hash-{document_id}","2026-12-04"))

    async def fake_generate_json(**kwargs):
        docs = kwargs["input_data"]["documents"]
        return {"data":{"classifications":[
            {"document_id":docs[0]["document_id"],
             "topic_ids":["gs.polity_governance.constitution"],"confidence":0.93,
             "rationale":"The excerpt explicitly discusses constitutional rights."},
            {"document_id":docs[1]["document_id"],
             "topic_ids":["gs.polity_governance.constitution"],"confidence":0.31,
             "rationale":"Evidence is too broad."},
        ]},"provider":"ollama","model":"test-local-model"}

    monkeypatch.setattr(acquisition,"generate_json",fake_generate_json)
    result = asyncio.run(classify_source_documents_with_ai(path))
    assert result["documents_processed"] == 2
    assert result["documents_classified"] == 2
    with db.connect(path) as connection:
        rows = connection.execute("""SELECT id,topic_ids_json,classification_status,
            classification_context_json FROM source_ingestion_documents ORDER BY id""").fetchall()
    assert json.loads(rows[0][1]) == ["gs.polity_governance.constitution"]
    assert rows[0][2] == "auto_classified"
    assert json.loads(rows[0][3])["provider"] == "ollama"
    assert "gs.polity_governance.constitution" in json.loads(rows[1][1])
    assert rows[1][2] == "auto_classified"
    assert json.loads(rows[1][3])["classifier"] == "deterministic_keyword_fallback"


def test_same_publisher_html_publications_are_extracted_with_provenance(tmp_path):
    import json
    from app import db

    path = str(tmp_path / "source-linked-html.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    landing = """<html><body><h1>Official publications</h1>
    <p>Official portal for annual reports, biodiversity, forest management, conservation,
    environmental policy and research publications. Browse current publications below.</p>
    <a href="/reports/forest-policy.html">Forest policy annual report</a>
    </body></html>"""
    publication = """<html><body><h1>Forest policy annual report</h1>
    <p>Forest governance includes conservation planning, biodiversity monitoring, community
    participation, sustainable forest management, ecosystem restoration, climate adaptation,
    forest inventory, wildlife corridors, protected areas, and the role of state forest
    departments. The report describes institutional responsibilities, field implementation,
    monitoring indicators, community forest rights, and landscape-level restoration practices.
    It also discusses forest fire prevention, invasive species management, and ecological
    restoration priorities for degraded forest landscapes.</p></body></html>"""

    def fetch(url):
        if url.endswith("forest-policy.html"):
            return publication, 200
        return landing, 200

    result = run_source_acquisition(path, fetcher=fetch, source_ids=["fsi-isfr"])
    assert result["sources_succeeded"] == 1
    with db.connect(path) as connection:
        connection.row_factory = db.Row
        row = connection.execute("""SELECT excerpt_text,extraction_status,content_type,
            document_kind,ocr_status,content_hash FROM source_ingestion_documents
            WHERE document_url LIKE '%forest-policy.html'""").fetchone()
    assert row is not None
    assert "biodiversity monitoring" in row["excerpt_text"].lower()
    assert row["extraction_status"] == "extracted_html"
    assert row["content_type"] == "text/html"
    assert row["document_kind"] == "linked_publication"
    assert row["ocr_status"] == "not_applicable"
    assert len(row["content_hash"]) == 64


def test_changed_publisher_document_preserves_previous_extracted_version(tmp_path):
    from app import db

    path = str(tmp_path / "source-version-history.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    first_html = """<html><body><h1>Forest report</h1><p>Official forest report covers biodiversity conservation,
    forest inventory, protected areas, sustainable management, climate adaptation and community forestry.</p></body></html>"""
    updated_html = """<html><body><h1>Forest report revised</h1><p>Revised official forest report covers biodiversity conservation,
    forest inventory, protected areas, sustainable management, climate adaptation, community forestry,
    restoration finance, landscape monitoring and forest fire resilience.</p></body></html>"""

    run_source_acquisition(path, fetcher=lambda _url: (first_html, 200), source_ids=["fsi-isfr"])
    with db.connect(path) as connection:
        connection.execute("UPDATE source_ingestion_state SET next_attempt_at='2000-01-01T00:00:00+00:00' WHERE source_id='fsi-isfr'")
    run_source_acquisition(path, fetcher=lambda _url: (updated_html, 200), source_ids=["fsi-isfr"])

    with db.connect(path) as connection:
        current = connection.execute("""SELECT title,excerpt_text,content_hash FROM source_ingestion_documents
            WHERE source_id='fsi-isfr' AND document_url LIKE '%fsi.nic.in%' ORDER BY id LIMIT 1""").fetchone()
        history = connection.execute("""SELECT version_number,title,excerpt_text,content_hash
            FROM source_ingestion_document_versions ORDER BY version_number""").fetchall()
    assert "restoration finance" in current[1].lower()
    assert len(history) == 1
    assert history[0][0] == 1
    assert "biodiversity conservation" in history[0][2].lower()
    assert history[0][3] != current[2]
    from app.source_acquisition import source_acquisition_status
    status = source_acquisition_status(path)
    assert status["documents_total"] >= 1
    assert status["document_versions_preserved"] == 1
    assert status["extracted_html"] >= 1
    assert status["rights_eligible_html"] == 0
    assert status["extracted_link_only_html"] >= 1

 
def test_robots_policy_blocks_disallowed_paths_and_allows_permitted_paths():
    from app.source_acquisition import robots_policy_allows
    policy = "User-agent: *\nDisallow: /private/\nAllow: /private/public/\n"
    assert not robots_policy_allows(policy, "https://example.gov/private/notice.html")
    assert robots_policy_allows(policy, "https://example.gov/private/public/syllabus.html")
    assert robots_policy_allows(policy, "https://example.gov/public/syllabus.html")


def test_source_classification_retry_backoff_is_persisted(tmp_path, monkeypatch):
    import asyncio
    from app import db
    import app.source_acquisition as acquisition
    path = str(tmp_path / "classification-backoff.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            ("indiacode","https://www.indiacode.nic.in/ambiguous","Ambiguous policy",
             "India Code","The document describes public institutions and policy processes. " * 12,
             '["upsc_cse"]',0,"metadata_only","link_only","retry-hash","2026-12-08"))
    async def low_confidence(**kwargs):
        document_id = kwargs["input_data"]["documents"][0]["document_id"]
        return {"data":{"classifications":[{"document_id":document_id,"topic_ids":[],
            "confidence":0.2,"rationale":"No specific topic evidence."}]},"provider":"ollama","model":"test"}
    monkeypatch.setattr(acquisition,"generate_json",low_confidence)
    first = asyncio.run(acquisition.classify_source_documents_with_ai(path))
    assert first["low_confidence_queued"] == 1
    with db.connect(path) as connection:
        row = connection.execute("SELECT classification_attempts,classification_next_attempt_at,classification_status FROM source_ingestion_documents").fetchone()
        assert row[0] == 1 and row[1] and row[2] == "needs_auto_reprocess"
    second = asyncio.run(acquisition.classify_source_documents_with_ai(path))
    assert second["documents_processed"] == 0


def test_sitemap_discovery_is_bounded_same_host_and_robots_aware(monkeypatch):
    import app.source_acquisition as acquisition

    landing = "https://www.fsi.nic.in/reports-publications"
    host = "www.fsi.nic.in"
    robots = """User-agent: *
Allow: /
Sitemap: https://www.fsi.nic.in/sitemap.xml
"""
    monkeypatch.setattr(acquisition, "_safe_source_url", lambda url, expected: url)
    monkeypatch.setattr(acquisition, "_ROBOTS_CACHE", {
        host: (9999999999, robots)
    })
    class Response:
        status_code = 200
        headers = {}
        content = b'''<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
          <url><loc>https://www.fsi.nic.in/reports/annual-forest-report.html</loc></url>
          <url><loc>https://other.example.org/private.pdf</loc></url>
        </urlset>'''
    class Client:
        def __init__(self, **kwargs): pass
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def get(self, url): return Response()
    monkeypatch.setattr(acquisition.httpx, "Client", Client)
    monkeypatch.setattr(acquisition, "_publisher_robots_allows", lambda url, expected: True)
    found = acquisition._publisher_sitemap_urls(landing, host, limit=5)
    assert found == ["https://www.fsi.nic.in/reports/annual-forest-report.html"]


def test_source_reacquisition_clears_obsolete_classification_retry(tmp_path):
    from app import db
    path = str(tmp_path / "clear-retry.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    html = """<html><body><h1>Constitutional annual report</h1>
    <p>Constitutional rights, Parliament, federalism, public administration, statutory
    institutions, judicial review, public accountability and democratic governance.</p></body></html>"""
    run_source_acquisition(path, fetcher=lambda _url: (html, 200), source_ids=["indiacode"])
    with db.connect(path) as connection:
        connection.execute("""UPDATE source_ingestion_documents
            SET classification_next_attempt_at='2099-01-01T00:00:00+00:00',
                classification_status='needs_auto_reprocess' WHERE source_id='indiacode'""")
        connection.execute("UPDATE source_ingestion_state SET next_attempt_at='2000-01-01' WHERE source_id='indiacode'")
    run_source_acquisition(path, fetcher=lambda _url: (html, 200), source_ids=["indiacode"])
    with db.connect(path) as connection:
        row = connection.execute("""SELECT classification_status,classification_next_attempt_at
            FROM source_ingestion_documents WHERE source_id='indiacode' ORDER BY id LIMIT 1""").fetchone()
    assert row[0] in {"auto_classified","metadata_only"}
    if row[0] == "auto_classified":
        assert row[1] is None



def test_sitemap_discovered_extensionless_pages_are_fetched_and_classified(tmp_path):
    import json
    from app import db

    path = str(tmp_path / "sitemap-discovery.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    landing = """<html><body><h1>Official publications portal</h1>
    <p>Official publisher portal for public reports, forest policy, conservation,
    governance, research, annual publications and public data.</p></body></html>"""
    publication = """<html><body><h1>Forest report 2026</h1>
    <p>This report provides forest conservation, biodiversity monitoring, forest
    management, ecological restoration, protected area planning, wildlife habitat
    management, climate resilience and forest governance evidence for public policy.</p>
    <p>It describes national forest inventory, community participation and ecosystem
    restoration programmes with monitoring methods and implementation priorities.</p></body></html>"""
    target = "https://fsi.nic.in/archive/2026/document?id=forest-report"

    def fetch(url):
        return (publication if url == target else landing, 200)

    result = run_source_acquisition(
        path, fetcher=fetch, source_ids=["fsi-isfr"],
        sitemap_discoverer=lambda landing_url, host, limit: [target],
    )
    assert result["sources_succeeded"] == 1
    with db.connect(path) as connection:
        row = connection.execute("""SELECT document_url,excerpt_text,extraction_status,document_kind
            FROM source_ingestion_documents WHERE document_url=?""", (target,)).fetchone()
    assert row is not None
    assert "biodiversity monitoring" in row[1].lower()
    assert row[2] == "extracted_html"
    assert row[3] == "linked_publication"



def test_extracted_rights_cleared_pdf_pages_are_automatically_classified(tmp_path, monkeypatch):
    import asyncio
    import json
    from app import db
    from app.source_document_pipeline import ensure_source_pdf_schema
    import app.source_acquisition as acquisition

    path = str(tmp_path / "pdf-page-classification.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    ensure_source_pdf_schema(path)
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            extraction_status,content_type,document_kind)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("fsi-isfr","https://fsi.nic.in/report.pdf","India State of Forest Report",
             "Forest Survey of India","report.pdf",'["upsc_ifos"]','[]',0,"metadata_only",
             "licensed","pdf-meta-hash","2026-12-08","extracted_pdf","application/pdf","pdf_reference"))
        document_id = connection.execute("SELECT id FROM source_ingestion_documents WHERE document_url LIKE '%report.pdf'").fetchone()[0]
        page_text = ("Forest conservation, silviculture, biodiversity, forest cover, forest management, "
                     "wildlife habitat, ecological restoration and protected area management. ") * 10
        connection.execute("""INSERT INTO source_document_pages(
            document_id,page_number,text_content,text_hash,extraction_method,char_count)
            VALUES(?,1,?,'page-hash','text',?)""",(document_id,page_text,len(page_text)))
    async def fake_generate_json(**kwargs):
        document = kwargs["input_data"]["documents"][0]
        assert document["evidence_basis"] == "rights_cleared_pdf_page_text"
        return {"data":{"classifications":[{"document_id":document["document_id"],
            "topic_ids":["ifos.forestry.silviculture"],"confidence":0.94,
            "rationale":"Extracted page discusses forestry and silviculture."}]},
            "provider":"ollama","model":"test-pdf-classifier"}
    monkeypatch.setattr(acquisition,"generate_json",fake_generate_json)
    result = asyncio.run(acquisition.classify_source_documents_with_ai(path))
    assert result["documents_processed"] == 1
    assert result["documents_classified"] == 1
    with db.connect(path) as connection:
        row = connection.execute("""SELECT topic_ids_json,classification_status,
            classification_context_json FROM source_ingestion_documents WHERE id=?""",(document_id,)).fetchone()
    assert json.loads(row[0]) == ["ifos.forestry.silviculture"]
    assert row[1] == "auto_classified"
    assert json.loads(row[2])["evidence_basis"] == "rights_cleared_pdf_page_text"



def test_unchanged_source_refresh_preserves_ai_topic_mapping_and_retry_state(tmp_path):
    from app import db
    path = str(tmp_path / "source-classification-persist.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    html = """<html><body><h1>Forest policy report</h1><p>Official forest policy report covers biodiversity,
    conservation, sustainable forest management, protected areas, forest cover, ecological restoration,
    climate adaptation and wildlife habitats for public administration.</p></body></html>"""
    run_source_acquisition(path, fetcher=lambda _url: (html,200), source_ids=["fsi-isfr"])
    with db.connect(path) as connection:
        connection.execute("""UPDATE source_ingestion_documents SET topic_ids_json=?,
            classification_status='auto_classified',classification_confidence=0.97,
            classification_context_json=?,classification_attempts=3,
            classification_last_attempt_at='2026-12-07T00:00:00+00:00'
            WHERE source_id='fsi-isfr' AND document_url LIKE '%fsi.nic.in%'""",
            ('["ifos.forestry.forest_management"]','{"classifier":"test-ai"}'))
        connection.execute("UPDATE source_ingestion_state SET next_attempt_at='2000-01-01' WHERE source_id='fsi-isfr'")
    run_source_acquisition(path, fetcher=lambda _url: (html,200), source_ids=["fsi-isfr"])
    with db.connect(path) as connection:
        row = connection.execute("""SELECT topic_ids_json,classification_status,
            classification_confidence,classification_context_json,classification_attempts
            FROM source_ingestion_documents WHERE source_id='fsi-isfr' AND document_url LIKE '%fsi.nic.in%'""").fetchone()
    assert row[0] == '["ifos.forestry.forest_management"]'
    assert row[1] == "auto_classified"
    assert row[2] == 0.97
    assert row[3] == '{"classifier":"test-ai"}'
    assert row[4] == 3


def test_changed_source_content_resets_old_ai_topic_mapping_for_reclassification(tmp_path):
    from app import db
    path = str(tmp_path / "source-classification-reset.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    first = """<html><body><h1>Forest policy report</h1><p>Official forest policy report covers biodiversity,
    conservation, sustainable forest management, protected areas, forest cover, ecological restoration,
    climate adaptation and wildlife habitats for public administration.</p></body></html>"""
    changed = """<html><body><h1>Economic policy report</h1><p>Official economic policy report covers public finance,
    fiscal policy, taxation, banking, inflation, economic growth, public expenditure and monetary policy.</p></body></html>"""
    run_source_acquisition(path, fetcher=lambda _url: (first,200), source_ids=["fsi-isfr"])
    with db.connect(path) as connection:
        connection.execute("""UPDATE source_ingestion_documents SET topic_ids_json=?,
            classification_status='auto_classified',classification_confidence=0.97,
            classification_context_json='{"classifier":"test-ai"}',classification_attempts=3
            WHERE source_id='fsi-isfr' AND document_url LIKE '%fsi.nic.in%'""",
            ('["ifos.forestry.forest_management"]',))
        connection.execute("UPDATE source_ingestion_state SET next_attempt_at='2000-01-01' WHERE source_id='fsi-isfr'")
    run_source_acquisition(path, fetcher=lambda _url: (changed,200), source_ids=["fsi-isfr"])
    with db.connect(path) as connection:
        row = connection.execute("""SELECT topic_ids_json,classification_status,
            classification_context_json,classification_attempts FROM source_ingestion_documents
            WHERE source_id='fsi-isfr' AND document_url LIKE '%fsi.nic.in%'""").fetchone()
    assert row[0] != '["ifos.forestry.forest_management"]'
    assert row[1] in {"metadata_only","auto_classified"}
    assert row[2] == "{}"
    assert row[3] == 0



def test_official_syllabus_documents_are_registered_for_rights_gated_pdf_acquisition(tmp_path):
    from app import db
    from app.syllabus_catalog import ensure_syllabus_schema, seed_syllabus_catalog
    from app.source_acquisition import sync_official_syllabus_document_references
    path = str(tmp_path / "official-syllabus-pdf-refs.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    result = sync_official_syllabus_document_references(path)
    assert result["official_sources_seen"] >= 3
    assert result["references_registered"] >= 3
    with db.connect(path) as connection:
        pcs = connection.execute("""SELECT source_id,document_url,exam_ids_json,
            rights_status,content_type,document_kind FROM source_ingestion_documents
            WHERE document_url LIKE '%FID=928%'""").fetchone()
        mirrored = connection.execute("""SELECT COUNT(*) FROM source_ingestion_documents
            WHERE document_url LIKE '%prepp.in%' OR document_url LIKE '%sdsvm.in%'""").fetchone()[0]
    assert pcs is not None
    assert pcs[0] == "uppsc-notifications"
    assert json.loads(pcs[2]) == ["uppsc_pcs"]
    assert pcs[3] == "link_only"
    assert pcs[4] == "application/pdf" and pcs[5] == "pdf_reference"
    assert mirrored == 0



def test_source_url_accepts_only_registered_host_and_www_alias(monkeypatch):
    monkeypatch.setattr(
        source_acquisition.socket, "getaddrinfo",
        lambda *_args, **_kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ],
    )
    assert source_acquisition._safe_source_url(
        "https://www.example.gov.in/notice.pdf", "example.gov.in"
    ) == "https://www.example.gov.in/notice.pdf"
    assert source_acquisition._safe_source_url(
        "https://example.gov.in/notice.pdf", "www.example.gov.in"
    ) == "https://example.gov.in/notice.pdf"
    import pytest
    with pytest.raises(ValueError, match="outside the registered publisher host"):
        source_acquisition._safe_source_url(
            "https://untrusted.example.gov.in/notice.pdf", "example.gov.in"
        )


def test_registered_canonical_host_is_allowed_but_unregistered_subdomains_are_not(monkeypatch):
    monkeypatch.setattr(
        source_acquisition.socket, "getaddrinfo",
        lambda *_args, **_kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443))
        ],
    )
    allowed = {"www.publisher.gov.in", "publisher-canonical.gov.in"}
    assert source_acquisition._safe_source_url(
        "https://publisher-canonical.gov.in/report", allowed
    ) == "https://publisher-canonical.gov.in/report"
    import pytest
    with pytest.raises(ValueError, match="outside the registered publisher host"):
        source_acquisition._safe_source_url(
            "https://cdn.publisher.gov.in/report", allowed
        )


def test_legacy_publisher_host_failures_are_retried_immediately(tmp_path):
    path = str(tmp_path / "publisher-host-retry.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    html = """<html><body><h1>Constitutional governance report</h1>
    <p>Official report on constitutional rights, Parliament, federalism, judicial review,
    statutory institutions, governance, public administration and democratic accountability.</p>
    </body></html>"""
    run_source_acquisition(path, fetcher=lambda _url: (html, 200), source_ids=["indiacode"])
    from app import db
    with db.connect(path) as connection:
        connection.execute("""UPDATE source_ingestion_state
            SET status='failed',next_attempt_at='2099-01-01T00:00:00+00:00',
                last_error='ValueError: Source URL host is outside the registered publisher host'
            WHERE source_id='indiacode'""")
    fetched = []
    result = run_source_acquisition(
        path, fetcher=lambda url: (fetched.append(url) or html, 200),
        source_ids=["indiacode"],
    )
    with db.connect(path) as connection:
        state = connection.execute(
            "SELECT status,next_attempt_at,last_error FROM source_ingestion_state WHERE source_id='indiacode'"
        ).fetchone()
    assert fetched
    assert result["sources_succeeded"] == 1
    assert state[0] == "completed"
    assert state[1] is not None
    assert state[2] == ""


def test_source_classification_uses_deterministic_fallback_when_free_ai_is_unavailable(tmp_path, monkeypatch):
    path = str(tmp_path / "source-classification-fallback.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    from app import db
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            classification_next_attempt_at,last_error)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("indiacode","https://www.indiacode.nic.in/fallback-test",
             "Constitutional rights and governance", "India Code",
             ("Constitution of India, fundamental rights, Parliament, federalism, judicial review, "
              "constitutional amendments and public administration. ") * 8,
             '["upsc_cse"]','[]',0,"metadata_only","link_only","fallback-content-hash","2026-12-09",
             "2099-01-01T00:00:00+00:00","AIProviderError:All configured free AI providers failed"))
    monkeypatch.setattr(
        source_acquisition, "_classify",
        lambda _title, _excerpt, _scope: (
            ["upsc_cse"], ["gs.polity_governance.constitution"], 0.91
        ),
    )
    async def unavailable(**_kwargs):
        raise source_acquisition.AIProviderError("All configured free AI providers failed")
    monkeypatch.setattr(source_acquisition, "generate_json", unavailable)
    result = asyncio.run(classify_source_documents_with_ai(path, limit=10, batch_size=1))
    with db.connect(path) as connection:
        row = connection.execute("""SELECT topic_ids_json,classification_status,
            classification_confidence,classification_context_json,classification_next_attempt_at
            FROM source_ingestion_documents WHERE document_url LIKE '%fallback-test'""").fetchone()
    assert result["documents_processed"] == 1
    assert result["documents_classified"] == 1
    assert result["provider_failures"] == 1
    assert json.loads(row[0]) == ["gs.polity_governance.constitution"]
    assert row[1] == "auto_classified"
    assert row[2] == 0.91
    assert json.loads(row[3])["classifier"] == "deterministic_keyword_fallback"
    assert row[4] is None


def test_low_confidence_ai_result_uses_syllabus_keyword_fallback(tmp_path, monkeypatch):
    path = str(tmp_path / "source-low-confidence-fallback.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    from app import db
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("indiacode","https://www.indiacode.nic.in/low-confidence-test",
             "Constitutional rights and governance", "India Code",
             ("Constitution of India, fundamental rights, Parliament, federalism, judicial review, "
              "constitutional amendments and public administration. ") * 8,
             '["upsc_cse"]','[]',0,"metadata_only","link_only","low-confidence-content-hash","2026-12-09"))
    monkeypatch.setattr(
        source_acquisition, "_classify",
        lambda _title, _excerpt, _scope: (
            ["upsc_cse"], ["gs.polity_governance.constitution"], 0.88
        ),
    )
    async def weak_ai(**kwargs):
        document_id = kwargs["input_data"]["documents"][0]["document_id"]
        return {"data":{"classifications":[{"document_id":document_id,"topic_ids":[],
            "confidence":0.2,"rationale":"Not enough confidence."}]},"provider":"ollama","model":"test"}
    monkeypatch.setattr(source_acquisition, "generate_json", weak_ai)
    result = asyncio.run(classify_source_documents_with_ai(path, limit=10, batch_size=1))
    with db.connect(path) as connection:
        row = connection.execute("""SELECT topic_ids_json,classification_status,
            classification_context_json FROM source_ingestion_documents
            WHERE document_url LIKE '%low-confidence-test'""").fetchone()
    assert result["documents_processed"] == 1
    assert result["documents_classified"] == 1
    assert json.loads(row[0]) == ["gs.polity_governance.constitution"]
    assert row[1] == "auto_classified"
    assert json.loads(row[2])["classifier"] == "deterministic_keyword_fallback"

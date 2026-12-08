import io
import sys
from pathlib import Path

import fitz

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
from app.resource_catalog import ensure_resource_schema
from app.source_acquisition import ensure_source_acquisition_schema
from app.source_document_pipeline import ensure_source_pdf_schema, run_authorised_pdf_acquisition


def make_pdf(text):
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text)
    raw = document.tobytes()
    document.close()
    return raw


def setup(path):
    ensure_resource_schema(str(path))
    ensure_source_acquisition_schema(str(path))
    ensure_source_pdf_schema(str(path))
    with db.connect(str(path)) as connection:
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_status,rights_status,content_hash,fetched_at,extraction_status,
            content_type,document_kind)
            VALUES('indiacode','https://www.indiacode.nic.in/open/forest-law.pdf',
            'Forest law','India Code','Forest law and conservation', '["upsc_ifos"]',
            '["ifos.forestry.forest_law"]','auto_classified','link_only','meta-hash',
            '2026-12-08','metadata_only','application/pdf','pdf_reference')""")
    return str(path)


def policy():
    return {"indiacode":{"rights_status":"licensed",
        "rights_basis":"Explicit reuse permission verified under the published open licence.",
        "license_url":"https://www.indiacode.nic.in/terms",
        "document_url_prefixes":["https://www.indiacode.nic.in/open/"]}}


def test_rights_gated_pdf_acquisition_extracts_and_versions_document(tmp_path, monkeypatch):
    import app.source_document_pipeline as pipeline
    path = setup(tmp_path / "source-pdf.db")
    monkeypatch.setattr(pipeline, "STORAGE_ROOT", tmp_path / "official-pdfs")
    monkeypatch.setattr(pipeline, "_publisher_robots_allows", lambda url, host: True)
    monkeypatch.setattr(pipeline, "_safe_source_url", lambda url, host: url)
    raw = make_pdf("Forest law establishes conservation duties, protected areas, forest administration, sustainable management, wildlife protection, community participation and institutional responsibilities.")
    first = run_authorised_pdf_acquisition(path, policy(), downloader=lambda url, host: raw)
    assert first["pdfs_downloaded"] == 1
    with db.connect(path) as connection:
        row = connection.execute("""SELECT rights_status,extraction_status,document_hash,page_count,
            storage_path FROM source_ingestion_documents""").fetchone()
        pages = connection.execute("SELECT page_number,text_content,extraction_method FROM source_document_pages").fetchall()
    assert row[0] == "licensed" and row[1] == "extracted_pdf"
    assert row[2] and row[3] == 1 and Path(row[4]).exists()
    assert pages[0][0] == 1 and "Forest law" in pages[0][1]
    second = run_authorised_pdf_acquisition(path, policy(), downloader=lambda url, host: raw)
    assert second["already_extracted_skipped"] == 0
    assert second["pdfs_downloaded"] == 0
    with db.connect(path) as connection:
        connection.execute("UPDATE source_ingestion_documents SET document_last_checked_at='2000-01-01' ")
    changed = make_pdf("Updated forest legislation adds new biodiversity safeguards, restoration duties, conservation finance, forest governance and community rights.")
    third = run_authorised_pdf_acquisition(path, policy(), downloader=lambda url, host: changed)
    assert third["pdfs_downloaded"] == 1
    with db.connect(path) as connection:
        versions = connection.execute("SELECT COUNT(*) FROM source_document_file_versions").fetchone()[0]
    assert versions == 1


def test_pdf_remains_link_only_without_explicit_rights_policy(tmp_path):
    path = setup(tmp_path / "source-pdf-link-only.db")
    called = {"value":False}
    def downloader(*args):
        called["value"] = True
        return make_pdf("Should not be downloaded")
    result = run_authorised_pdf_acquisition(path, {}, downloader=downloader)
    assert result["pdfs_downloaded"] == 0
    assert not called["value"]
    with db.connect(path) as connection:
        row = connection.execute("SELECT rights_status FROM source_ingestion_documents").fetchone()
    assert row[0] == "link_only"


def test_reuse_policy_revocation_reverts_managed_pdf_to_link_only(tmp_path, monkeypatch):
    import app.source_document_pipeline as pipeline
    path = setup(tmp_path / "source-pdf-revoked.db")
    monkeypatch.setattr(pipeline, "STORAGE_ROOT", tmp_path / "revoked-pdfs")
    run_authorised_pdf_acquisition(path, policy(), downloader=lambda url, host: make_pdf("A sufficiently long document about law and conservation."))
    with db.connect(path) as connection:
        stored = connection.execute("SELECT storage_path FROM source_ingestion_documents").fetchone()[0]
    assert stored and Path(stored).exists()
    run_authorised_pdf_acquisition(path, {}, downloader=lambda url, host: b"")
    with db.connect(path) as connection:
        row = connection.execute("SELECT rights_status,rights_policy_managed,extraction_status,storage_path FROM source_ingestion_documents").fetchone()
    assert row[0] == "link_only" and row[1] == 0 and row[2] == "metadata_only"
    assert row[3] is None and not Path(stored).exists()


def test_source_refresh_does_not_demote_an_extracted_rights_cleared_pdf(tmp_path):
    from app.source_acquisition import run_source_acquisition
    path = setup(tmp_path / "source-pdf-refresh.db")
    storage = tmp_path / "existing.pdf"
    storage.write_bytes(make_pdf("An already extracted official legal document with rights-cleared text."))
    with db.connect(path) as connection:
        connection.execute("""UPDATE source_ingestion_documents SET
            rights_status='licensed',rights_basis='Verified licence terms for this publication set.',
            rights_evidence_url='https://www.indiacode.nic.in/terms',rights_verified_at='2026-12-08',
            rights_policy_managed=1,storage_path=?,document_hash='existing-pdf-hash',
            page_count=1,extraction_status='extracted_pdf',ocr_status='not_required'
            WHERE source_id='indiacode'""", (str(storage),))
    landing_html = '<html><body><h1>India Code</h1><a href="/open/forest-law.pdf">Forest law PDF</a></body></html>'
    run_source_acquisition(path, fetcher=lambda url: (landing_html,200), source_ids=["indiacode"])
    with db.connect(path) as connection:
        row = connection.execute("""SELECT rights_status,extraction_status,document_hash,storage_path
            FROM source_ingestion_documents WHERE document_url='https://www.indiacode.nic.in/open/forest-law.pdf'""").fetchone()
    assert row[0] == "licensed" and row[1] == "extracted_pdf"
    assert row[2] == "existing-pdf-hash" and row[3] == str(storage)


def test_reuse_policy_controls_html_indexing_and_revocation_purges_excerpt(tmp_path):
    from app.source_document_pipeline import apply_reuse_policy
    path = setup(tmp_path / "source-html-rights.db")
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            extraction_status,content_type,document_kind)
            VALUES('indiacode','https://www.indiacode.nic.in/open/forest-act.html',
            'Forest Act','India Code','Copyrighted source excerpt for indexing after rights verification.',
            '["upsc_ifos"]','["ifos.forestry.forest_law"]',0.9,'auto_classified','link_only',
            'html-hash','2026-12-08','extracted_html','text/html','publisher_page')""")
    html_policy = {"indiacode":{"rights_status":"licensed",
        "rights_basis":"Explicit reuse permission verified for this HTML document.",
        "license_url":"https://www.indiacode.nic.in/terms",
        "document_url_prefixes":["https://www.indiacode.nic.in/open/forest-act.html"]}}
    result = apply_reuse_policy(path, html_policy)
    assert result["documents_rights_enabled"] == 1
    with db.connect(path) as connection:
        row = connection.execute("""SELECT rights_status,extraction_status,excerpt_text
            FROM source_ingestion_documents WHERE document_kind='publisher_page'""").fetchone()
    assert row[0] == "licensed" and row[1] == "extracted_html" and row[2]
    revoked = apply_reuse_policy(path, {})
    assert revoked["documents_rights_revoked"] == 1
    with db.connect(path) as connection:
        row = connection.execute("""SELECT rights_status,extraction_status,excerpt_text
            FROM source_ingestion_documents WHERE document_kind='publisher_page'""").fetchone()
    assert row[0] == "link_only" and row[1] == "metadata_only" and row[2] == ""



def test_www_and_apex_publisher_hosts_are_accepted_as_same_publisher(tmp_path, monkeypatch):
    import app.source_document_pipeline as pipeline
    path = setup(tmp_path / "source-pdf-www-host.db")
    with db.connect(path) as connection:
        connection.execute("UPDATE resource_sources SET landing_url='https://indiacode.nic.in/' WHERE source_id='indiacode'")
        connection.execute("""UPDATE source_ingestion_documents SET
            document_url='https://www.indiacode.nic.in/open/forest-law.pdf'
            WHERE source_id='indiacode'""")
    monkeypatch.setattr(pipeline, "STORAGE_ROOT", tmp_path / "www-pdfs")
    monkeypatch.setattr(pipeline, "_publisher_robots_allows", lambda url, host: True)
    raw = make_pdf("Forest law protects biodiversity, forest administration and conservation.")
    result = run_authorised_pdf_acquisition(path, policy(), downloader=lambda url, host: raw)
    assert result["pdfs_downloaded"] == 1
    with db.connect(path) as connection:
        row = connection.execute("SELECT rights_status,extraction_status FROM source_ingestion_documents").fetchone()
    assert row[0] == "licensed" and row[1] == "extracted_pdf"

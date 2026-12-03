import io
import sys
from pathlib import Path

from fastapi.testclient import TestClient
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main, document_pipeline
from app.resource_catalog import record_discovered_pdf_links


def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "pyq-complete.db"))
    monkeypatch.setattr(document_pipeline, "STORAGE_ROOT", tmp_path / "documents")
    main.initialise_database()
    main.ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    main.ensure_document_pipeline_schema(main.DATABASE_PATH)
    client = TestClient(main.app)
    assert client.post("/api/auth/register", json={
        "email": "pyq-complete@example.com", "display_name": "PYQ Test",
        "password": "safe-password-123"
    }).status_code == 201
    url = "https://upsc.gov.in/uploads/2024/cse-gs1.pdf"
    record_discovered_pdf_links(main.DATABASE_PATH, "upsc-pyq-current", [url])
    return client, url


def blank_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_mapping_requires_discovered_official_candidate_and_keeps_metadata_pending(tmp_path, monkeypatch):
    client, url = setup(tmp_path, monkeypatch)
    payload = {
        "source_id": "upsc-pyq-current", "document_url": url,
        "exam_id": "upsc_cse", "cycle_year": 2024, "stage": "preliminary",
        "paper_code": "GS-I", "title": "CSE Prelims General Studies Paper I",
        "language": "en", "publisher": "UPSC", "rights_status": "permission_pending"
    }
    response = client.post("/api/resources/discovered-pdfs/map", json=payload)
    assert response.status_code == 201, response.text
    document_id = response.json()["document_id"]
    assert response.json()["mapping_status"] == "pending_review"
    assert client.post(f"/api/resources/documents/{document_id}/acquire-official").status_code == 409
    assert client.patch(f"/api/resources/documents/{document_id}/mapping-review", json={
        "decision": "approve", "reviewer_note": "Paper identity reviewed."
    }).status_code == 200
    assert client.post(f"/api/resources/documents/{document_id}/acquire-official").status_code == 403
    listed = client.get("/api/resources/discovered-pdfs/mappings?review_status=approved")
    assert listed.status_code == 200 and listed.json()["count"] == 1
    assert listed.json()["items"][0]["cycle_year"] == 2024


def test_acquisition_requires_mapping_review_and_explicit_rights_then_extracts_pdf(tmp_path, monkeypatch):
    client, url = setup(tmp_path, monkeypatch)
    payload = {
        "source_id": "upsc-pyq-current", "document_url": url,
        "exam_id": "upsc_cse", "cycle_year": 2024, "stage": "preliminary",
        "paper_code": "GS-I", "title": "CSE Prelims General Studies Paper I",
        "language": "en", "publisher": "UPSC", "rights_status": "licensed"
    }
    mapped = client.post("/api/resources/discovered-pdfs/map", json=payload)
    assert mapped.status_code == 201, mapped.text
    document_id = mapped.json()["document_id"]
    assert client.post(f"/api/resources/documents/{document_id}/acquire-official").status_code == 409
    reviewed = client.patch(f"/api/resources/documents/{document_id}/mapping-review", json={
        "decision": "approve", "reviewer_note": "Exam, year and paper title checked against the official listing."
    })
    assert reviewed.status_code == 200 and reviewed.json()["mapping_status"] == "approved"
    monkeypatch.setattr(main, "download_official_pdf", lambda *args, **kwargs: {
        "bytes": blank_pdf(), "sha256": "a" * 64, "final_url": url,
        "content_type": "application/pdf", "content_length": len(blank_pdf()),
        "verification_status": "downloaded_unreviewed"
    })
    acquired = client.post(f"/api/resources/documents/{document_id}/acquire-official")
    assert acquired.status_code == 200, acquired.text
    assert acquired.json()["page_count"] == 1
    assert acquired.json()["verification_status"] == "downloaded_unreviewed"
    incomplete = client.post(f"/api/resources/documents/{document_id}/verify", json={
        "identity_confirmed": True, "page_count_confirmed": True, "completeness_confirmed": False,
        "source_authority_confirmed": True, "rights_confirmed": True, "reviewer_note": "Not complete yet."
    })
    assert incomplete.status_code == 422
    verified = client.post(f"/api/resources/documents/{document_id}/verify", json={
        "identity_confirmed": True, "page_count_confirmed": True, "completeness_confirmed": True,
        "source_authority_confirmed": True, "rights_confirmed": True,
        "reviewer_note": "Paper identity, all pages, completeness, source and rights checked."
    })
    assert verified.status_code == 200 and verified.json()["verification_status"] == "verified"
    history = client.get(f"/api/resources/documents/{document_id}/verification-history")
    assert history.status_code == 200 and history.json()["items"][0]["checklist"]["completeness_confirmed"] is True
    matrix = client.get("/api/resources/pyq-coverage-matrix")
    assert matrix.status_code == 200
    assert matrix.json()["papers"][0]["exam_id"] == "upsc_cse"
    assert matrix.json()["papers"][0]["verification_status"] == "verified"


def test_mapping_rejects_non_allowlisted_and_non_discovered_urls(tmp_path, monkeypatch):
    client, _ = setup(tmp_path, monkeypatch)
    payload = {
        "source_id": "upsc-pyq-current", "document_url": "https://example.com/fake.pdf",
        "exam_id": "upsc_cse", "cycle_year": 2024, "stage": "preliminary",
        "paper_code": "GS-I", "title": "Forged paper", "language": "en",
        "publisher": "UPSC", "rights_status": "permission_pending"
    }
    assert client.post("/api/resources/discovered-pdfs/map", json=payload).status_code == 422
    payload["document_url"] = "https://upsc.gov.in/uploads/2024/not-discovered.pdf"
    assert client.post("/api/resources/discovered-pdfs/map", json=payload).status_code == 404

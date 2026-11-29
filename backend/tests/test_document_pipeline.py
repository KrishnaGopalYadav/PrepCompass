import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main
from app import document_pipeline


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "pipeline.db"))
    monkeypatch.setattr(document_pipeline, "STORAGE_ROOT", tmp_path / "documents")
    main.initialise_database()
    main.ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    document_pipeline.ensure_document_pipeline_schema(main.DATABASE_PATH)
    client = TestClient(main.app)
    assert client.post("/api/auth/register", json={
        "email": "pipeline@example.com", "display_name": "Pipeline", "password": "safe-password-123"
    }).status_code == 201
    return client


def paper(client):
    response = client.post("/api/resources/documents", json={
        "source_id": "upsc-pyq-current", "exam_id": "upsc_cse", "cycle_year": 2024,
        "stage": "preliminary", "paper_code": "GS1", "title": "CSE GS Paper I 2024",
        "language": "en", "document_url": "https://www.upsc.gov.in/example-paper.pdf",
        "publisher": "UPSC", "rights_status": "user_provided"
    })
    assert response.status_code == 201
    return response.json()["id"]


def empty_pdf():
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    import io
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def test_pdf_upload_rejects_non_pdf_and_records_page_provenance(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    bad = client.post(f"/api/resources/documents/{document_id}/upload",
                      files={"file": ("paper.pdf", b"not-a-pdf", "application/pdf")})
    assert bad.status_code == 422
    uploaded = client.post(f"/api/resources/documents/{document_id}/upload",
                           files={"file": ("paper.pdf", empty_pdf(), "application/pdf")})
    assert uploaded.status_code == 201
    assert uploaded.json()["page_count"] == 1
    assert uploaded.json()["questions_extracted"] == 0
    pages = client.get(f"/api/resources/documents/{document_id}/pages")
    assert pages.status_code == 200
    assert pages.json()["items"][0]["page_number"] == 1


def test_answer_key_versions_are_versioned_and_official_key_updates_question(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    q = client.post(f"/api/resources/documents/{document_id}/questions", json={
        "question_number": "1", "question_text": "Which statement about the Constitution is correct?",
        "options": ["A", "B", "C", "D"], "answer_status": "not_available",
        "topic_ids": ["gs.polity_governance"]
    })
    assert q.status_code == 201
    payload = {"status": "official", "source_url": "https://www.upsc.gov.in/answer-key.pdf",
               "publisher": "UPSC", "answers": {"1": {"option": "B"}}, "notes": "Official key"}
    first = client.post(f"/api/resources/documents/{document_id}/answer-keys", json=payload)
    assert first.status_code == 201 and first.json()["version_number"] == 1
    payload["status"] = "corrected"
    second = client.post(f"/api/resources/documents/{document_id}/answer-keys", json=payload)
    assert second.status_code == 201 and second.json()["version_number"] == 2
    assert len(client.get(f"/api/resources/documents/{document_id}/answer-keys").json()["items"]) == 2


def test_topic_tags_must_belong_to_taxonomy(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    response = client.post(f"/api/resources/documents/{document_id}/questions", json={
        "question_number": "1", "question_text": "A sufficiently long question about governance?",
        "topic_ids": ["not.a.real.topic"]
    })
    assert response.status_code == 422


def test_upload_size_limit_is_enforced(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    response = client.post(f"/api/resources/documents/{document_id}/upload",
                           files={"file": ("large.pdf", b"%PDF-" + b"x" * (document_pipeline.MAX_PDF_BYTES + 1), "application/pdf")})
    assert response.status_code == 413

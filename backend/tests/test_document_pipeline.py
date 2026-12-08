import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main
from app import document_pipeline
from app.syllabus_catalog import ensure_syllabus_schema, seed_syllabus_catalog
from app.syllabus_expansion import seed_syllabus_expansions


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "pipeline.db"))
    monkeypatch.setattr(document_pipeline, "STORAGE_ROOT", tmp_path / "documents")
    monkeypatch.setattr(main, "STORAGE_ROOT", tmp_path / "documents")
    main.initialise_database()
    ensure_syllabus_schema(main.DATABASE_PATH)
    seed_syllabus_catalog(main.DATABASE_PATH)
    seed_syllabus_expansions(main.DATABASE_PATH)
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
    preview = client.get(f"/api/resources/documents/{document_id}/file")
    assert preview.status_code == 200
    assert preview.headers["content-type"] == "application/pdf"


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


def test_question_extractor_keeps_candidates_unverified():
    text = """1. Which of the following statements about the Constitution is correct?
(A) Option one
(B) Option two
(C) Option three
(D) Option four
2. Consider the following statement about governance and public accountability in India.
(A) First choice
(B) Second choice"""
    items = document_pipeline._question_candidates(text)
    assert len(items) == 2
    assert items[0]["question_number"] == "1"
    assert items[0]["question_type"] == "mcq"
    assert len(items[0]["options"]) == 4
    assert items[0]["confidence"] < 1


def test_link_only_document_cannot_accept_pdf(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    response = client.post("/api/resources/documents", json={
        "source_id": "upsc-pyq-current", "exam_id": "upsc_cse", "cycle_year": 2024,
        "stage": "preliminary", "paper_code": "GS1", "title": "Link-only paper",
        "language": "en", "document_url": "https://www.upsc.gov.in/link-only.pdf",
        "publisher": "UPSC", "rights_status": "link_only"
    })
    document_id = response.json()["id"]
    upload = client.post(f"/api/resources/documents/{document_id}/upload",
                         files={"file": ("paper.pdf", empty_pdf(), "application/pdf")})
    assert upload.status_code == 403


def test_private_uploaded_document_is_not_visible_to_other_accounts(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    upload = client.post(f"/api/resources/documents/{document_id}/upload",
                         files={"file": ("paper.pdf", empty_pdf(), "application/pdf")})
    assert upload.status_code == 201
    question = client.post(f"/api/resources/documents/{document_id}/questions", json={
        "question_number": "1", "question_text": "A sufficiently long manually entered private question?",
        "topic_ids": ["gs.polity_governance"]
    })
    assert question.status_code == 201
    other = TestClient(main.app)
    assert other.post("/api/auth/register", json={
        "email": "other@example.com", "display_name": "Other", "password": "safe-password-456"
    }).status_code == 201
    assert other.get("/api/resources/documents").json()["count"] == 0
    assert other.get(f"/api/resources/documents/{document_id}/questions").status_code == 404
    assert other.get("/api/resources/coverage").json()["questions"] == []


def question_pdf():
    import fitz
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), "1. Which of the following statements about the Constitution is correct?")
    page.insert_text((90, 100), "(A) Option one")
    page.insert_text((90, 120), "(B) Option two")
    page.insert_text((90, 140), "(C) Option three")
    page.insert_text((90, 160), "(D) Option four")
    raw = document.tobytes()
    document.close()
    return raw


def test_selectable_pdf_text_creates_pending_review_questions(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    uploaded = client.post(f"/api/resources/documents/{document_id}/upload",
                           files={"file": ("questions.pdf", question_pdf(), "application/pdf")})
    assert uploaded.status_code == 201
    assert uploaded.json()["questions_extracted"] == 1
    questions = client.get(f"/api/resources/documents/{document_id}/questions")
    assert questions.status_code == 200
    item = questions.json()["items"][0]
    assert item["question_number"] == "1"
    assert item["review_status"] == "pending_review"
    assert item["page_number"] == 1
    assert item["extraction_confidence"] < 1
    assert item["subject"] == "Polity and Governance"
    assert "gs.polity_governance.constitution" in item["topic_ids"]
    assert item["classification_status"] == "rule_based_auto_classified"
    assert item["classification_confidence"] > 0
    assert item["classification_context"]["exam_id"] == "upsc_cse"
    assert item["classification_context"]["cycle_year"] == 2024
    assert item["classification_context"]["stage"] == "preliminary"
    assert item["classification_context"]["paper_code"] == "GS-1"
    assert item["classification_context"]["classifier"] == "deterministic_keyword_fallback"
    assert item["classification_context"]["review_required"] is True

def test_topic_classifier_uses_exam_context_for_forestry():
    gs = document_pipeline.suggest_topic_ids("Forest conservation and forest cover in protected areas", exam_id="upsc_cse")
    ifos = document_pipeline.suggest_topic_ids("Forest conservation and forest cover in protected areas", exam_id="upsc_ifos")
    assert "gs.environment.forests" in [item["topic_id"] for item in gs]
    assert "ifos.forestry" not in [item["topic_id"] for item in gs]
    assert "ifos.forestry" in [item["topic_id"] for item in ifos]


def test_ifos_geology_classifier_suggests_specific_topics():
    folds = document_pipeline.suggest_topic_ids(
        "Explain the mechanics of folds and faults and strain markers in deformed rocks",
        exam_id="upsc_ifos",
    )
    fold_ids = [item["topic_id"] for item in folds]
    assert "ifos.geology.folds_faults" in fold_ids
    assert "ifos.geology.stress_strain" in fold_ids

    aquifers = document_pipeline.suggest_topic_ids(
        "Discuss porosity, permeability, transmissivity and storage coefficient in aquifers",
        exam_id="upsc_ifos",
    )
    assert "ifos.geology.groundwater_aquifers" in [item["topic_id"] for item in aquifers]


def test_context_aware_pyq_classifier_uses_exam_and_optional_paper_context():
    from app.document_pipeline import classify_question

    geology = classify_question(
        "Explain the optical properties of feldspar and pyroxene minerals.",
        "upsc_ifos", stage="mains", paper_code="Geology Paper II", cycle_year=2025,
    )
    assert geology["exam_id"] == "upsc_ifos"
    assert geology["paper_code"] == "GEOLOGY-PAPER-II"
    assert geology["subject"] == "Geology"
    assert geology["topic_ids"]
    assert all(topic.startswith("ifos.geology.") for topic in geology["topic_ids"])
    assert geology["mapping_status"] == "auto_mapped_pending_review"
    assert geology["review_required"] is True
    assert {"exam_id", "cycle_year", "stage", "paper_code"} == set(geology["context_dimensions"])


def test_general_studies_paper_context_excludes_optional_specialist_topics():
    from app.document_pipeline import classify_question

    result = classify_question(
        "Discuss the role of forests in biodiversity conservation.",
        "upsc_ifos", stage="preliminary", paper_code="GS-I", cycle_year=2025,
    )
    assert all(not topic.startswith(("ifos.geology.", "ifos.forestry.")) for topic in result["topic_ids"])
    assert result["review_required"] is True


def test_context_aware_classifier_does_not_invent_missing_paper_metadata():
    from app.document_pipeline import classify_question

    result = classify_question("A question with no recognisable syllabus terms.", "uppsc_pcs")
    assert result["cycle_year"] is None
    assert result["stage"] is None
    assert result["paper_code"] is None
    assert result["review_required"] is True


def test_gs_paper_code_normalization_and_preliminary_context():
    result = document_pipeline.classify_question(
        "Explain the role of the Constitution and fundamental rights.",
        "upsc_cse", cycle_year=2024, stage="preliminary", paper_code="GS1",
    )
    assert result["paper_code"] == "GS-1"
    assert result["stage"] == "preliminary"
    assert "gs.polity_governance.constitution" in result["topic_ids"]
    assert all(not topic.startswith(("ifos.geology.", "ifos.forestry.")) for topic in result["topic_ids"])
    assert set(result["context_dimensions"]) == {"exam_id", "cycle_year", "stage", "paper_code"}


def test_syllabus_pyq_coverage_reports_mapped_and_unmapped_questions_and_missing_keys(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    created = client.post(f"/api/resources/documents/{document_id}/questions", json={
        "question_number": "1",
        "question_text": "Explain the constitutional framework and fundamental rights in India.",
        "topic_ids": ["gs.polity_governance.constitution"],
        "answer_status": "not_available",
    })
    assert created.status_code == 201
    report = client.get(
        "/api/syllabus/pyq-coverage?exam_id=upsc_cse&cycle_year=2024&stage=preliminary"
    )
    assert report.status_code == 200
    payload = report.json()
    assert payload["summary"]["documents"] == 1
    assert payload["summary"]["questions"] == 1
    assert payload["summary"]["questions_with_taxonomy_mapping"] == 1
    assert payload["summary"]["unmapped_questions"] == 0
    assert payload["summary"]["documents_missing_answer_keys"] == 1
    assert payload["summary"]["taxonomy_linked_nodes"] > 0
    assert any(item["has_pyq"] for item in payload["topics"])
    assert "does not prove that no official PYQ exists" in payload["notice"]


def test_bulk_reclassification_backfills_paper_context_without_approving_questions(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    uploaded = client.post(f"/api/resources/documents/{document_id}/upload",
                           files={"file": ("questions.pdf", question_pdf(), "application/pdf")})
    assert uploaded.status_code == 201
    with main.db_connection() as connection:
        connection.execute(
            """UPDATE pyq_questions SET topic_ids_json='[]',tagging_status='untagged',
               subject='Unclassified',classification_confidence=0,classification_status='unclassified',
               classification_context_json='{}' WHERE document_id=?""",
            (document_id,),
        )

    refreshed = client.post("/api/resources/questions/reclassify?exam_id=upsc_cse&limit=20")
    assert refreshed.status_code == 200
    assert refreshed.json()["processed"] == 1
    assert refreshed.json()["mapped"] == 1
    questions = client.get(f"/api/resources/documents/{document_id}/questions")
    item = questions.json()["items"][0]
    assert item["review_status"] == "pending_review"
    assert "gs.polity_governance.constitution" in item["topic_ids"]
    assert item["classification_context"]["cycle_year"] == 2024
    assert item["classification_context"]["paper_code"] == "GS-1"
    assert item["classification_context"]["review_required"] is True


def test_bulk_reclassification_skips_approved_and_user_confirmed_questions(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    document_id = paper(client)
    uploaded = client.post(f"/api/resources/documents/{document_id}/upload",
                           files={"file": ("questions.pdf", question_pdf(), "application/pdf")})
    assert uploaded.status_code == 201
    with main.db_connection() as connection:
        connection.execute(
            "UPDATE pyq_questions SET classification_status='user_confirmed' WHERE document_id=?",
            (document_id,),
        )
        connection.execute(
            "UPDATE pyq_questions SET review_status='approved' WHERE document_id=?",
            (document_id,),
        )
    refreshed = client.post("/api/resources/questions/reclassify?exam_id=upsc_cse")
    assert refreshed.status_code == 200
    assert refreshed.json()["processed"] == 0
    assert "user-confirmed" in refreshed.json()["notice"]

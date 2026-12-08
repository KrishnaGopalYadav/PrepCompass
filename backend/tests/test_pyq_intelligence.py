import asyncio

import pytest

from app import pyq_intelligence
from app.pyq_intelligence import infer_paper_metadata


@pytest.mark.parametrize("source,url,label,expected", [
    ("upsc-pyq-current", "https://upsc.gov.in/QP-CSP-25-GENERAL-STUDIES-PAPER-I-26052025.pdf",
     "Civil Services Preliminary Examination 2025 General Studies Paper I", "upsc_cse"),
    ("upsc-pyq-current", "https://upsc.gov.in/2025/ifos-mains-forestry-paper.pdf",
     "Indian Forest Service Main Examination 2025 Forestry Paper I", "upsc_ifos"),
    ("uppsc-pyq", "https://uppsc.up.nic.in/Upload_QuestionPaper/opaque.pdf",
     "Combined State / Upper Subordinate Services PCS Examination 2025 Preliminary General Studies Paper II", "uppsc_pcs"),
    ("uppsc-pyq", "https://uppsc.up.nic.in/Upload_QuestionPaper/opaque.pdf",
     "Assistant Conservator of Forest / Range Forest Officer Examination 2024 Mains Forestry Paper I", "uppsc_acf_rfo"),
])
def test_infers_complete_official_paper_metadata(source, url, label, expected):
    result = infer_paper_metadata(source, url, label)
    assert result is not None
    assert expected in result["exam_ids"]
    assert result["cycle_year"] in {2024, 2025}
    assert result["stage"] in {"preliminary", "mains"}
    assert result["paper_code"]
    assert result["rights_status"] == "permission_pending"


def test_does_not_guess_when_year_or_paper_identity_is_missing():
    assert infer_paper_metadata(
        "uppsc-pyq", "https://uppsc.up.nic.in/Upload_QuestionPaper/opaque.pdf", "Previous Question Paper"
    ) is None



def test_free_ai_metadata_inference_requires_explicit_evidence_and_validates_output(monkeypatch):
    async def fake_generate_json(**kwargs):
        assert kwargs["input_data"]["explicit_cycle_year"] == 2026
        return {"data": {
            "exam_id": "upsc_cse", "cycle_year": 2026, "stage": "preliminary",
            "paper_code": "GS-I", "title": "CSP 2026 Preliminary General Studies Paper I",
            "language": "en", "confidence": 0.91,
        }, "provider": "groq", "model": "openai/gpt-oss-20b"}

    monkeypatch.setattr(pyq_intelligence, "generate_json", fake_generate_json)
    result = asyncio.run(pyq_intelligence.infer_paper_metadata_with_ai(
        "upsc-pyq-current",
        "https://upsc.gov.in/files/2026-csp-preliminary-general-studies-paper-i.pdf",
        "CSP 2026 Preliminary General Studies Paper I",
    ))
    assert result is not None
    assert result["exam_ids"] == ["upsc_cse"]
    assert result["cycle_year"] == 2026
    assert result["paper_code"] == "GS-I"
    assert result["rights_status"] == "permission_pending"
    assert result["inference_method"] == "free_local_ai_evidence_validated"


@pytest.mark.parametrize("model_output", [
    {"exam_id": "upsc_ifos", "cycle_year": 2025, "stage": "preliminary",
     "paper_code": "GS-I", "title": "Wrong year", "language": "en", "confidence": 0.99},
    {"exam_id": "upsc_cse", "cycle_year": 2026, "stage": "mains",
     "paper_code": "GS-II", "title": "Wrong paper", "language": "en", "confidence": 0.99},
    {"exam_id": "uppsc_pcs", "cycle_year": 2026, "stage": "preliminary",
     "paper_code": "GS-I", "title": "Wrong exam", "language": "en", "confidence": 0.99},
])
def test_free_ai_metadata_inference_rejects_hallucinated_or_conflicting_fields(monkeypatch, model_output):
    async def fake_generate_json(**kwargs):
        return {"data": model_output}

    monkeypatch.setattr(pyq_intelligence, "generate_json", fake_generate_json)
    result = asyncio.run(pyq_intelligence.infer_paper_metadata_with_ai(
        "upsc-pyq-current",
        "https://upsc.gov.in/files/2026-csp-preliminary-general-studies-paper-i.pdf",
        "CSP 2026 Preliminary General Studies Paper I",
    ))
    assert result is None


def test_free_ai_metadata_inference_does_not_call_model_without_explicit_year(monkeypatch):
    async def unexpected(**kwargs):
        raise AssertionError("AI must not be called without explicit year evidence")

    monkeypatch.setattr(pyq_intelligence, "generate_json", unexpected)
    result = asyncio.run(pyq_intelligence.infer_paper_metadata_with_ai(
        "upsc-pyq-current", "https://upsc.gov.in/files/previous-paper.pdf", "Previous Question Paper"
    ))
    assert result is None

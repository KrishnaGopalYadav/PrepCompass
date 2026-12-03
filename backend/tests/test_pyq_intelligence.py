import pytest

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

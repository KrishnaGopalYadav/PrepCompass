import pytest

from app.pyq_acquisition import (
    AcquisitionError,
    discover_pdf_links,
    validate_official_url,
)


def test_official_url_requires_https_and_registered_host():
    assert validate_official_url(
        "upsc-pyq-current",
        "https://upsc.gov.in/papers/2025.pdf",
    ).endswith("2025.pdf")
    for url in (
        "http://upsc.gov.in/paper.pdf",
        "https://example.com/paper.pdf",
        "https://user@upsc.gov.in/paper.pdf",
        "https://upsc.gov.in:8443/paper.pdf",
    ):
        with pytest.raises(AcquisitionError):
            validate_official_url("upsc-pyq-current", url)


def test_unknown_source_cannot_use_automated_acquisition():
    with pytest.raises(AcquisitionError):
        validate_official_url("unregistered-source", "https://upsc.gov.in/paper.pdf")


def test_discovery_keeps_only_unique_official_pdf_links():
    html = """
      <a href="/uploads/2025/gs-paper.pdf">paper</a>
      <a href="https://upsc.gov.in/uploads/2025/gs-paper.pdf">duplicate</a>
      <a href="https://example.com/fake.pdf">external</a>
      <a href="/not-a-paper.html">page</a>
    """
    links = discover_pdf_links(
        "upsc-pyq-current",
        "https://upsc.gov.in/exam-documents/question-papers/",
        html,
    )
    assert links == ["https://upsc.gov.in/uploads/2025/gs-paper.pdf"]


def test_discovery_rejects_untrusted_landing_page():
    with pytest.raises(AcquisitionError):
        discover_pdf_links("upsc-pyq-current", "https://example.com/", "<a href='/paper.pdf'>")


def test_pyq_source_catalog_uses_live_official_landing_pages(tmp_path):
    from app.resource_catalog import ensure_resource_schema, list_sources

    database = str(tmp_path / "sources.db")
    ensure_resource_schema(database)
    sources = {item["source_id"]: item for item in list_sources(database)}
    assert sources["upsc-pyq-current"]["landing_url"] == "https://www.upsc.gov.in/exam-documents/question-papers/"
    assert sources["upsc-pyq-archive"]["landing_url"] == "https://www.upsc.gov.in/archived-exam-documents/question-papers/"
    assert sources["uppsc-pyq"]["landing_url"] == "https://uppsc.up.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues"

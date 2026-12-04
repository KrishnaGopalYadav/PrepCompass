import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.exam_intelligence import (
    ensure_exam_intelligence_schema,
    list_exam_notices,
    list_exam_sources,
    run_exam_source_check,
)


def setup_db(tmp_path):
    path = str(tmp_path / "exam-intelligence.db")
    ensure_exam_intelligence_schema(path)
    return path


def html_page():
    return """<html><head><title>Notices</title><script>ignore this fake exam date</script></head>
    <body><h1>UPSC Active Examinations</h1>
    <p>Civil Services Examination 2027 last date 2026-12-22. Examination date 2027-05-23.</p>
    <a href="/exam-notification/">Civil Services Examination notice</a></body></html>"""


def proposal():
    return [{
        "exam_id": "upsc_cse", "event_type": "application_deadline",
        "title": "Civil Services Examination 2027 application deadline",
        "notice_url": "https://upsc.gov.in/exam-notification/",
        "notification_date": None, "application_start_date": None,
        "application_deadline": "2026-12-22", "fee_deadline": None,
        "exam_date": "2027-05-23", "syllabus_change": False,
        "confidence": 0.96,
        "evidence_excerpt": "Civil Services Examination 2027 last date 2026-12-22. Examination date 2027-05-23.",
    }]


def test_official_exam_sources_are_seeded_and_allowlisted(tmp_path):
    path = setup_db(tmp_path)
    sources = list_exam_sources(path)
    assert {x["source_key"] for x in sources} >= {
        "upsc-active-examinations", "upsc-examination-calendar",
        "upsc-examination-notifications", "uppsc-notifications", "uppsc-home-notices",
    }
    assert all(x["source_url"].startswith("https://") for x in sources)


def test_changed_official_page_creates_pending_evidence_backed_notice(tmp_path):
    path = setup_db(tmp_path)
    result = run_exam_source_check(
        path, "upsc-active-examinations",
        fetcher=lambda _url: {"html": html_page(), "status": 200},
        extractor=lambda *_args: proposal(),
    )
    assert result == {"checked": 1, "changed": 1, "proposed_notices": 1, "failed": 0}
    notices = list_exam_notices(path)
    assert len(notices) == 1
    notice = notices[0]
    assert notice["exam_id"] == "upsc_cse"
    assert notice["application_deadline"] == "2026-12-22"
    assert notice["status"] == "pending_review"
    assert notice["evidence_excerpt"] in " ".join(["Civil Services Examination 2027 last date 2026-12-22. Examination date 2027-05-23."])


def test_unchanged_page_is_not_reprocessed_by_ai(tmp_path):
    path = setup_db(tmp_path)
    calls = []
    fetcher = lambda _url: {"html": html_page(), "status": 200}
    extractor = lambda *_args: calls.append(1) or proposal()
    first = run_exam_source_check(path, "upsc-active-examinations", fetcher, extractor)
    second = run_exam_source_check(path, "upsc-active-examinations", fetcher, extractor)
    assert first["changed"] == 1
    assert second["changed"] == 0
    assert len(calls) == 1


def test_failed_ai_extraction_is_retried_on_next_check(tmp_path):
    path = setup_db(tmp_path)
    calls = []
    def extractor(*_args):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("provider unavailable")
        return proposal()
    fetcher = lambda _url: {"html": html_page(), "status": 200}
    run_exam_source_check(path, "upsc-active-examinations", fetcher, extractor)
    result = run_exam_source_check(path, "upsc-active-examinations", fetcher, extractor)
    assert result["changed"] == 0
    assert len(calls) == 2
    assert len(list_exam_notices(path)) == 1


def test_unsubstantiated_dates_and_unsafe_notice_links_are_not_trusted(tmp_path):
    path = setup_db(tmp_path)
    bad = proposal()[0]
    bad["evidence_excerpt"] = "A fabricated date that does not appear in the source"
    bad["notice_url"] = "https://attacker.example/fake.pdf"
    result = run_exam_source_check(
        path, "upsc-active-examinations",
        fetcher=lambda _url: {"html": html_page(), "status": 200},
        extractor=lambda *_args: [bad],
    )
    assert result["proposed_notices"] == 0
    assert list_exam_notices(path) == []

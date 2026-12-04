import sys
import json
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.exam_intelligence import (
    ensure_exam_intelligence_schema,
    list_exam_notices,
    list_exam_sources,
    list_user_deadline_alerts,
    review_exam_notice,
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
    <p>Civil Services Examination 2027 application notice is now available.</p>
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
        "uppsc-exam-calendar", "uppsc-advertisements", "upsc-ifos-rules-gazette",
        "moefcc-forest-recruitment",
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


def test_dates_not_present_in_the_evidence_excerpt_are_not_saved(tmp_path):
    path = setup_db(tmp_path)
    raw = proposal()[0]
    raw["evidence_excerpt"] = "Civil Services Examination 2027 application notice is now available."
    result = run_exam_source_check(
        path, "upsc-active-examinations",
        fetcher=lambda _url: {"html": html_page(), "status": 200},
        extractor=lambda *_args: [raw],
    )
    assert result["proposed_notices"] == 1
    notice = list_exam_notices(path)[0]
    assert notice["application_deadline"] is None
    assert notice["exam_date"] is None


def test_deadline_alerts_only_include_approved_dates_for_selected_exams(tmp_path):
    import sqlite3
    path = setup_db(tmp_path)
    deadline = (date.today() + timedelta(days=5)).isoformat()
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE candidate_exam_targets(user_id INTEGER,exam_id TEXT,attempt_year INTEGER)")
        db.executemany("INSERT INTO candidate_exam_targets VALUES(?,?,?)",
                       [(1,"upsc_cse",date.today().year+1),(2,"uppsc_pcs",date.today().year+1)])
        db.execute("""INSERT INTO exam_intelligence_snapshots
            (id,source_key,fetched_at,http_status,content_hash,change_status)
            VALUES(1,'upsc-active-examinations','2026-12-01',200,'hash','changed')""")
        db.execute("""INSERT INTO exam_intelligence_notices
            (id,source_key,snapshot_id,exam_id,event_type,title,notice_url,application_deadline,
             confidence,evidence_excerpt,status,created_at)
            VALUES(1,'upsc-active-examinations',1,'upsc_cse','application_deadline',
             'UPSC CSE application deadline','https://upsc.gov.in/exam-notification/',?,
             0.95,'Civil Services Examination application last date', 'approved','2026-12-01')""",
             (deadline,))
        db.execute("""INSERT INTO exam_intelligence_notices
            (id,source_key,snapshot_id,exam_id,event_type,title,notice_url,application_deadline,
             confidence,evidence_excerpt,status,created_at)
            VALUES(2,'upsc-active-examinations',1,'uppsc_pcs','application_deadline',
             'UPPSC PCS application deadline','https://uppsc.up.nic.in/',?,
             0.95,'UPPSC PCS last date', 'pending_review','2026-12-01')""",
             (deadline,))
    alerts = list_user_deadline_alerts(path,1)
    assert len(alerts)==1
    assert alerts[0]["exam_id"]=="upsc_cse"
    assert alerts[0]["days_remaining"]==5
    assert alerts[0]["urgency"]=="soon"


def test_approved_syllabus_change_flags_existing_syllabus_source_for_review(tmp_path):
    import sqlite3
    path = setup_db(tmp_path)
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE syllabus_sources(source_id TEXT PRIMARY KEY,verification_status TEXT)")
        db.execute("CREATE TABLE syllabus_nodes(node_id TEXT,exam_id TEXT,source_id TEXT)")
        db.execute("INSERT INTO syllabus_sources VALUES('cse-2026','official')")
        db.execute("INSERT INTO syllabus_nodes VALUES('cse-gs1','upsc_cse','cse-2026')")
        db.execute("""INSERT INTO exam_intelligence_snapshots
            (id,source_key,fetched_at,http_status,content_hash,change_status)
            VALUES(1,'upsc-examination-notifications','2026-12-01',200,'hash','changed')""")
        db.execute("""INSERT INTO exam_intelligence_notices
            (id,source_key,snapshot_id,exam_id,event_type,title,notice_url,syllabus_change,
             confidence,evidence_excerpt,status,created_at)
            VALUES(1,'upsc-examination-notifications',1,'upsc_cse','syllabus_change',
             'UPSC CSE syllabus amendment','https://upsc.gov.in/exam-notification/',1,
             0.92,'Civil Services Examination syllabus revised', 'pending_review','2026-12-01')""")
    approved = review_exam_notice(path,1,"approved","Checked the official corrigendum")
    assert approved["status"]=="approved"
    with sqlite3.connect(path) as db:
        status = db.execute("SELECT verification_status FROM syllabus_sources WHERE source_id='cse-2026'").fetchone()[0]
    assert status=="update_detected_needs_review"


def test_official_notification_pdf_text_is_used_for_deadline_extraction(tmp_path):
    path = setup_db(tmp_path)
    page = """<html><body><h1>UPSC Examination Notifications</h1>
    <p>Official notification document attached.</p>
    <a href="https://upsc.gov.in/files/cse-notification-2027.pdf">Civil Services Examination 2027 Notification PDF</a>
    </body></html>"""
    pdf_text = "Civil Services Examination 2027 application closing date 22/12/2026 and preliminary examination date 23/05/2027."
    event = {
        "exam_id":"upsc_cse","event_type":"application_deadline",
        "title":"Civil Services Examination 2027 application deadline",
        "notice_url":"https://upsc.gov.in/files/cse-notification-2027.pdf",
        "application_deadline":"2026-12-22","exam_date":"2027-05-23",
        "confidence":0.97,
        "evidence_excerpt":pdf_text,
    }
    result = run_exam_source_check(
        path,"upsc-examination-notifications",
        fetcher=lambda *_args:{"html":page,"status":200},
        pdf_fetcher=lambda _url:pdf_text,
        extractor=lambda *_args:[event],
    )
    assert result["proposed_notices"]==1
    notice=list_exam_notices(path)[0]
    assert notice["application_deadline"]=="2026-12-22"
    assert notice["exam_date"]=="2027-05-23"
    assert notice["notice_url"]==event["notice_url"]


def test_syllabus_change_proposals_require_exact_source_quotes(tmp_path):
    path = setup_db(tmp_path)
    quote = "The revised syllabus adds climate adaptation and ecosystem resilience."
    page = f"<html><body><p>Civil Services Examination syllabus amendment. {quote}</p></body></html>"
    event = {
        "exam_id":"upsc_cse","event_type":"syllabus_change",
        "title":"Civil Services Examination syllabus amendment",
        "notice_url":"https://upsc.gov.in/exam-notification/",
        "syllabus_change":True,
        "syllabus_change_summary":"Adds climate adaptation and ecosystem resilience.",
        "proposed_topic_changes":[
            {"action":"add","topic":"Climate adaptation and ecosystem resilience",
             "description":"New environment topic","evidence_excerpt":quote},
            {"action":"add","topic":"Unverified topic","description":"Must be discarded",
             "evidence_excerpt":"This wording does not appear in the official source."},
        ],
        "confidence":0.93,"evidence_excerpt":quote,
    }
    result = run_exam_source_check(
        path,"upsc-examination-notifications",
        fetcher=lambda *_args:{"html":page,"status":200},
        extractor=lambda *_args:[event],
    )
    assert result["proposed_notices"]==1
    notice=list_exam_notices(path)[0]
    changes=json.loads(notice["proposed_topic_changes_json"])
    assert len(changes)==1
    assert changes[0]["topic"]=="Climate adaptation and ecosystem resilience"

import sqlite3

from app.syllabus_catalog import syllabus_coverage_report


def _make_db(path):
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE syllabus_sources (
            source_id TEXT PRIMARY KEY, exam_id TEXT, cycle_year INTEGER,
            title TEXT, issuing_body TEXT, document_url TEXT, landing_url TEXT,
            publication_date TEXT, source_kind TEXT, verification_status TEXT,
            notes TEXT, created_at TEXT
        )""")
        db.execute("""CREATE TABLE syllabus_nodes (
            node_id TEXT PRIMARY KEY, exam_id TEXT, source_id TEXT, stage TEXT,
            paper_code TEXT, title TEXT, node_type TEXT, source_locator TEXT,
            sort_order INTEGER, taxonomy_topic_id TEXT DEFAULT ''
        )""")
        db.execute("""INSERT INTO syllabus_sources VALUES
            ('cse-2026','upsc_cse',2026,'CSE 2026 notice','UPSC',
             'https://upsc.gov.in/notice.pdf','https://upsc.gov.in/','2026-02-04',
             'official_notice','official_publisher','2026 baseline only','now'),
            ('pcs-2025','uppsc_pcs',2025,'PCS 2025 notice copy','UPPSC',
             'https://example.org/mirror.pdf','https://uppsc.up.nic.in/','2025-02-20',
             'official_notification_copy_mirrored','official_document_copy_mirrored',
             'Confirm official copy','now')""")
        db.execute("""INSERT INTO syllabus_nodes
            (node_id,exam_id,source_id,stage,paper_code,title,node_type,source_locator,sort_order)
            VALUES
            ('cse-gs1','upsc_cse','cse-2026','preliminary','GS-I',
             'General Studies I','paper','Appendix I',1),
            ('cse-env','upsc_cse','cse-2026','preliminary','GS-I',
             'Environment','topic','Appendix I',2),
            ('pcs-gs1','uppsc_pcs','pcs-2025','mains','GS-I',
             'General Studies I','paper','Appendix 4',1)""")
    return str(path)


def test_coverage_report_distinguishes_prior_cycle_from_target_cycle(tmp_path):
    report = syllabus_coverage_report(_make_db(tmp_path / "coverage.db"), 2028)
    assert report["overall_status"] == "baseline_incomplete"
    cse = report["exams"]["upsc_cse"]
    assert cse["target_cycle_source_available"] is False
    assert cse["target_cycle_status"] == "not_yet_registered"
    assert cse["node_count"] == 2
    assert cse["topic_node_count"] == 1
    assert cse["subtopic_node_count"] == 0
    assert cse["taxonomy_linked_node_count"] == 0
    assert cse["cycles"][0]["verification_status"] == "official_publisher"
    assert "not syllabus-completion percentages" in cse["limitations"][0]


def test_coverage_report_preserves_mirrored_source_warning(tmp_path):
    report = syllabus_coverage_report(_make_db(tmp_path / "coverage.db"), 2028)
    pcs = report["exams"]["uppsc_pcs"]
    assert pcs["cycles"][0]["source_kind"] == "official_notification_copy_mirrored"
    assert pcs["cycles"][0]["verification_status"] == "official_document_copy_mirrored"
    assert "mirrored outside the Commission domain" in pcs["limitations"][2]


def test_coverage_report_includes_empty_exam_catalogues(tmp_path):
    report = syllabus_coverage_report(_make_db(tmp_path / "coverage.db"), 2028)
    ifos = report["exams"]["upsc_ifos"]
    assert ifos["source_count"] == 0
    assert ifos["node_count"] == 0
    assert ifos["target_cycle_status"] == "not_yet_registered"

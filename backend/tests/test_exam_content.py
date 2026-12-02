import sqlite3
from app.exam_content import ensure_exam_content_schema, exam_reference_report

def test_exam_catalog_seeds_official_references_and_cycle_papers(tmp_path):
    path=tmp_path/"exam-content.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE exam_catalog(exam_id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO exam_catalog(exam_id) VALUES(?)",[(x,) for x in ("upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo")])
    ensure_exam_content_schema(str(path))
    report=exam_reference_report(str(path))
    assert len(report["references"]) >= 8
    assert len(report["paper_records"]) >= 12
    assert any(item["exam_id"]=="upsc_cse" and item["paper_code"]=="GS-I" for item in report["paper_records"])
    assert any(item["exam_id"]=="uppsc_pcs" and item["paper_code"]=="GS-VI" for item in report["paper_records"])
    assert any(item["exam_id"]=="uppsc_acf_rfo" and item["paper_code"]=="Hindi-Essay" for item in report["paper_records"])
    assert report["exam_structure"]

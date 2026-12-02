import sqlite3
import pytest
from app.exam_content import ensure_exam_content_schema, exam_reference_report


def _database(path):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE exam_catalog(exam_id TEXT PRIMARY KEY)")
        db.executemany("INSERT INTO exam_catalog(exam_id) VALUES(?)",
                       [(x,) for x in ("upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo")])
    ensure_exam_content_schema(str(path))


def test_report_distinguishes_unregistered_from_verified_cycles(tmp_path):
    path=tmp_path/"coverage.db"
    _database(path)
    report=exam_reference_report(str(path),2022,2026)
    cse=next(x for x in report["paper_coverage"] if x["exam_id"]=="upsc_cse")
    assert [x["cycle_year"] for x in cse["cycles"]] == [2022,2023,2024,2025,2026]
    assert next(x for x in cse["cycles"] if x["cycle_year"]==2026)["verified_papers"] == 2
    cse_2025 = next(x for x in cse["cycles"] if x["cycle_year"]==2025)
    assert cse_2025["status"] == "verified"
    assert cse_2025["registered_papers"] == 5
    assert cse_2025["verified_papers"] == 5
    assert next(x for x in cse["cycles"] if x["cycle_year"]==2024)["status"] == "not_registered"
    acf=next(x for x in report["paper_coverage"] if x["exam_id"]=="uppsc_acf_rfo")
    assert acf["cycle_expectation"] == "event_driven"
    assert [x["cycle_year"] for x in acf["cycles"]] == [2021]
    assert "does not mean the publisher has no paper" in report["notice"]


def test_report_rejects_unbounded_or_reversed_coverage_window(tmp_path):
    path=tmp_path/"coverage.db"
    _database(path)
    with pytest.raises(ValueError):
        exam_reference_report(str(path),2010,2026)
    with pytest.raises(ValueError):
        exam_reference_report(str(path),2026,2022)

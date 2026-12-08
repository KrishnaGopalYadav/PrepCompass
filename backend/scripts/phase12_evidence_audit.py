"""Generate a reproducible Phase 1–2 content/evidence audit from a live PrepCompass DB.

Run after the API has initialized the schema:
  python backend/scripts/phase12_evidence_audit.py --database backend/data/prepcompass.db --target-year 2028
The report is observational: it never promotes a source, approves an answer key, or
calls a catalogue complete merely because a link exists.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path
from typing import Any
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
from app.archive_backfill import archive_coverage_report
from app.base_materials import base_material_coverage
from app.exam_content import exam_reference_report
from app.source_acquisition import source_acquisition_status
from app.syllabus_catalog import syllabus_coverage_report
from app.syllabus_intelligence import syllabus_content_coverage_report

EXAMS = ("upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo")


def table_exists(connection: Any, name: str) -> bool:
    if getattr(connection, "is_postgres", False):
        row = connection.execute(
            "SELECT 1 FROM information_schema.tables WHERE table_schema=current_schema() AND table_name=?",
            (name,),
        ).fetchone()
    else:
        row = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
    return bool(row)


def table_count(connection: Any, name: str) -> int | None:
    if not table_exists(connection, name):
        return None
    return int(connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0])


def database_snapshot(database_path: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        for table in (
            "resource_sources", "resource_documents", "pyq_questions",
            "answer_key_versions", "source_ingestion_documents",
            "knowledge_chunks", "current_affairs_items",
            "current_affairs_editions", "current_affairs_archive_coverage",
            "topic_study_materials",
        ):
            result[table] = table_count(connection, table)

        if table_exists(connection, "resource_documents"):
            result["documents_by_exam"] = [
                dict(row) for row in connection.execute(
                    """SELECT exam_id, COUNT(*) AS documents,
                              SUM(CASE WHEN created_by_user_id IS NULL THEN 1 ELSE 0 END) AS shared_documents
                       FROM resource_documents GROUP BY exam_id ORDER BY exam_id"""
                ).fetchall()
            ]
        if table_exists(connection, "pyq_questions") and table_exists(connection, "resource_documents"):
            result["questions_by_exam"] = [
                dict(row) for row in connection.execute(
                    """SELECT d.exam_id, COUNT(*) AS questions,
                              SUM(CASE WHEN COALESCE(q.topic_ids_json,'[]') NOT IN ('[]','') THEN 1 ELSE 0 END) AS with_topic_mapping,
                              SUM(CASE WHEN q.review_status='approved' THEN 1 ELSE 0 END) AS approved
                       FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
                       GROUP BY d.exam_id ORDER BY d.exam_id"""
                ).fetchall()
            ]
        if table_exists(connection, "answer_key_versions"):
            result["answer_key_versions_by_status"] = [
                dict(row) for row in connection.execute(
                    "SELECT status, COUNT(*) AS count FROM answer_key_versions GROUP BY status ORDER BY status"
                ).fetchall()
            ]
        if table_exists(connection, "current_affairs_items"):
            columns = {row[1] for row in connection.execute("PRAGMA table_info(current_affairs_items)").fetchall()} if not getattr(connection, "is_postgres", False) else {
                row[0] for row in connection.execute(
                    "SELECT column_name FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='current_affairs_items'"
                ).fetchall()
            }
            date_col = next((x for x in ("published_at", "published_on", "publication_date") if x in columns), None)
            if date_col:
                result["current_affairs_date_range"] = dict(connection.execute(
                    f"SELECT MIN({date_col}) AS oldest, MAX({date_col}) AS newest FROM current_affairs_items"
                ).fetchone())
    return result


def build_report(database_path: str, target_year: int, start: date, end: date) -> dict[str, Any]:
    per_exam = {}
    for exam_id in EXAMS:
        per_exam[exam_id] = syllabus_content_coverage_report(
            database_path, target_year, exam_id, limit=10000
        )
    return {
        "schema_version": 1,
        "generated_at_utc": __import__("datetime").datetime.now(
            __import__("datetime").timezone.utc
        ).isoformat(),
        "target_year": target_year,
        "historical_period": {"start": start.isoformat(), "end": end.isoformat()},
        "exam_references": exam_reference_report(database_path),
        "syllabus_catalogue": syllabus_coverage_report(database_path, target_year),
        "syllabus_evidence_by_exam": per_exam,
        "base_material_catalogue": base_material_coverage(),
        "source_acquisition": source_acquisition_status(database_path),
        "current_affairs_archive": archive_coverage_report(database_path, start, end),
        "database_snapshot": database_snapshot(database_path),
        "acceptance_policy": {
            "catalogue_presence_is_not_content_coverage": True,
            "publisher_link_is_not_acquired_content": True,
            "only_approved_answer_keys_may_score": True,
            "historical_syllabus_is_not_assumed_valid_for_target_year": True,
            "unverified_or_missing_evidence_is_reported_as_a_gap": True,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=os.getenv("DATABASE_URL") or os.getenv("DATABASE_PATH", "data/prepcompass.db"))
    parser.add_argument("--target-year", type=int, default=2028)
    parser.add_argument("--start", type=date.fromisoformat, default=date(2025, 12, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--output", default="artifacts/phase12-evidence-report.json")
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("--end must be on or after --start")
    report = build_report(args.database, args.target_year, args.start, args.end)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(output),
        "target_year": args.target_year,
        "exam_ids": list(EXAMS),
        "content_summaries": {
            exam: value.get("exam_summaries", {}).get(exam, {})
            for exam, value in report["syllabus_evidence_by_exam"].items()
        },
        "note": "This is a live database snapshot, not a PASS assertion. Review gaps and source provenance.",
    }, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

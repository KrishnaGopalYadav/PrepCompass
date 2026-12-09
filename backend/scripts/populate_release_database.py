"""Populate a release-candidate PrepCompass database from registered official sources.

Run from backend/ after the API has initialized the database schema:
  python scripts/populate_release_database.py --target-year 2028
Use DATABASE_URL for PostgreSQL or DATABASE_PATH for SQLite. The script is
idempotent, bounded and provenance-preserving; it does not fabricate PYQs,
approve current-affairs stories, or bypass document reuse rights.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
from app.resource_catalog import ensure_resource_schema
from app.source_acquisition import (
    run_source_acquisition,
    classify_source_documents_with_ai,
    source_acquisition_status,
)
from app.current_affairs import (
    ensure_current_affairs_schema,
    ingest_source,
    refresh_suggested_mappings,
)
from app.archive_backfill import backfill, archive_coverage_report
from scripts.phase12_evidence_audit import build_report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default=os.getenv("DATABASE_URL") or os.getenv("DATABASE_PATH", "data/prepcompass.db"))
    parser.add_argument("--target-year", type=int, default=2028)
    parser.add_argument("--start", type=date.fromisoformat, default=date.today() - timedelta(days=365))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--source-batch", type=int, default=60)
    parser.add_argument("--classify-limit", type=int, default=500)
    parser.add_argument("--skip-archive", action="store_true")
    parser.add_argument("--output", default="artifacts/release-database-population.json")
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("--end must be on or after --start")

    report = {
        "database_target": "postgresql" if args.database.startswith(("postgres://", "postgresql://")) else "sqlite",
        "period": {"start": args.start.isoformat(), "end": args.end.isoformat()},
        "target_year": args.target_year,
        "steps": {},
        "warnings": [],
    }

    # These catalogues are safe to seed repeatedly; all source IDs are stable.
    ensure_resource_schema(args.database)
    ensure_current_affairs_schema(args.database)
    report["steps"]["catalogue_seed"] = {"status": "completed", "official_and_secondary_sources_registered": True}

    # Acquire official publisher pages and linked-document metadata. Rights remain
    # link_only unless an operator has verified and configured a document-specific licence.
    try:
        report["steps"]["official_source_discovery"] = run_source_acquisition(
            args.database, batch_size=args.source_batch
        )
    except Exception as exc:
        report["warnings"].append({"step": "official_source_discovery", "error": f"{type(exc).__name__}: {str(exc)[:300]}"})

    # Process every enabled RSS/Atom source and then automatically classify its records.
    feed_results = []
    with db.connect(args.database) as connection:
        connection.row_factory = db.Row
        feeds = [dict(row) for row in connection.execute(
            "SELECT source_key FROM current_affairs_sources WHERE enabled=1 AND feed_url IS NOT NULL AND feed_url<>'' ORDER BY source_key"
        ).fetchall()]
    for source in feeds:
        try:
            feed_results.append({"source_key": source["source_key"], **ingest_source(args.database, source["source_key"])})
        except Exception as exc:
            feed_results.append({"source_key": source["source_key"], "status": "failed", "error": f"{type(exc).__name__}: {str(exc)[:250]}"})
    report["steps"]["current_affairs_feeds"] = feed_results

    if not args.skip_archive:
        try:
            report["steps"]["historical_current_affairs_backfill"] = backfill(
                args.database, args.start, args.end
            )
        except Exception as exc:
            report["warnings"].append({"step": "historical_current_affairs_backfill", "error": f"{type(exc).__name__}: {str(exc)[:300]}"})

    try:
        report["steps"]["current_affairs_mapping"] = refresh_suggested_mappings(args.database, limit=2000)
    except Exception as exc:
        report["warnings"].append({"step": "current_affairs_mapping", "error": f"{type(exc).__name__}: {str(exc)[:300]}"})

    try:
        report["steps"]["source_classification"] = asyncio.run(
            classify_source_documents_with_ai(args.database, limit=args.classify_limit, batch_size=2)
        )
    except Exception as exc:
        report["warnings"].append({"step": "source_classification", "error": f"{type(exc).__name__}: {str(exc)[:300]}"})

    report["steps"]["source_acquisition_status"] = source_acquisition_status(args.database)
    report["steps"]["current_affairs_archive_coverage"] = archive_coverage_report(args.database, args.start, args.end)
    report["steps"]["phase12_evidence_audit"] = build_report(args.database, args.target_year, args.start, args.end)

    # No green release status is inferred from successful execution. A populated
    # database must still satisfy evidence/coverage thresholds and human adjudication.
    report["release_gate"] = {
        "status": "evidence_required",
        "automatic_pass": False,
        "reason": "Population is an acquisition run, not a release certification. Inspect measured coverage, source rights, missing months and adjudicated classification benchmark.",
    }
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(output),
        "database_target": report["database_target"],
        "source_documents": report["steps"].get("source_acquisition_status", {}).get("documents_total"),
        "current_affairs_feeds_processed": len(feed_results),
        "warnings": report["warnings"],
        "release_gate": report["release_gate"],
    }, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

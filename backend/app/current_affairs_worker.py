"""Periodic current-affairs feed polling and historical archive backfill.

Discovered archive/feed records remain pending editorial review. The worker is
safe to restart: both ingestion paths are idempotent and record job outcomes.
"""
from __future__ import annotations

import asyncio
import httpx
import json
import os
import signal
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo

from app import db as sqlite3
from app.agent_control_plane import (
    ensure_agent_control_plane_schema, register_core_agents, upsert_recurring_schedule,
    enqueue_due_schedules, run_worker_once, dispatch_outbox_events,
)
from app.archive_backfill import backfill as run_archive_backfill
from app.notifications import (ensure_notifications_schema, process_delivery_queue,
                               run_exam_deadline_notifications, run_weekly_progress_notifications,
                               run_daily_and_monthly_progress_notifications)
from app.exam_intelligence import ensure_exam_intelligence_schema, run_exam_source_check
from app.knowledge_rag import ensure_knowledge_schema, rebuild_knowledge_index
from app.resource_catalog import (ensure_resource_schema, list_sources as list_resource_sources,
                                  record_discovered_pdf_links)
from app.pyq_acquisition import SOURCE_HOSTS, discover_pdf_link_details
from app.pyq_intelligence import infer_paper_metadata, infer_paper_metadata_with_ai
from app.source_acquisition import (ensure_source_acquisition_schema, run_source_acquisition,
                                    classify_source_documents_with_ai)
from app.source_document_pipeline import ensure_source_pdf_schema, run_authorised_pdf_acquisition
from app.syllabus_source_monitor import (ensure_syllabus_monitor_schema, run_syllabus_source_checks,
                                         run_syllabus_change_analysis)
from app.ai_question_classifier import classify_document_questions_with_ai
from app.topic_materials import ensure_topic_material_schema, generate_topic_materials
from app.practice_materials import ensure_practice_material_schema, generate_topic_practice_sets
from app.stage2_engine import ensure_stage2_schema, create_document
from app.document_pipeline import ensure_document_pipeline_schema
from app.current_affairs import (
    ensure_current_affairs_schema,
    ingest_source,
    list_sources,
    record_job,
    approved_items_for_period,
    refresh_suggested_mappings,
)

DATABASE = os.getenv("DATABASE_URL") or os.getenv(
    "DATABASE_PATH", str(Path(__file__).resolve().parents[1] / "data" / "prepcompass.db")
)
FEED_INTERVAL = max(900, int(os.getenv("CURRENT_AFFAIRS_POLL_SECONDS", "21600")))
ARCHIVE_INTERVAL = max(3600, int(os.getenv("CURRENT_AFFAIRS_ARCHIVE_POLL_SECONDS", "86400")))
RELEVANCE_REFRESH_INTERVAL = max(3600, int(os.getenv("CURRENT_AFFAIRS_RELEVANCE_REFRESH_SECONDS", "86400")))
RELEVANCE_REFRESH_BATCH_SIZE = max(50, min(2000, int(os.getenv("CURRENT_AFFAIRS_RELEVANCE_REFRESH_BATCH_SIZE", "500"))))
ARCHIVE_MONTHS = max(1, min(36, int(os.getenv("CURRENT_AFFAIRS_ARCHIVE_MONTHS", "12"))))
ARCHIVE_ENABLED = os.getenv("CURRENT_AFFAIRS_ARCHIVE_BACKFILL_ENABLED", "true").lower() in {
    "1", "true", "yes", "on"
}
EDITION_SCHEDULER_ENABLED = os.getenv("CURRENT_AFFAIRS_EDITION_SCHEDULER_ENABLED", "true").lower() in {
    "1", "true", "yes", "on"
}
EDITION_RUN_HOUR = max(0, min(23, int(os.getenv("CURRENT_AFFAIRS_EDITION_RUN_HOUR", "6"))))
EDITION_RETRY_SECONDS = max(900, int(os.getenv("CURRENT_AFFAIRS_EDITION_RETRY_SECONDS", "1800")))
EXAM_MONITOR_INTERVAL = max(3600, int(os.getenv("EXAM_INTELLIGENCE_POLL_SECONDS", "43200")))
KNOWLEDGE_REFRESH_INTERVAL = max(3600, int(os.getenv("KNOWLEDGE_INDEX_REFRESH_SECONDS", "86400")))
PYQ_DISCOVERY_INTERVAL = max(3600, int(os.getenv("PYQ_SOURCE_DISCOVERY_SECONDS", "86400")))
SOURCE_ACQUISITION_INTERVAL = max(3600, int(os.getenv("SOURCE_ACQUISITION_SECONDS", "3600")))
AUTO_CLASSIFICATION_INTERVAL = max(900, int(os.getenv("PYQ_AUTO_CLASSIFICATION_SECONDS", "3600")))
TOPIC_MATERIAL_GENERATION_INTERVAL = max(3600, int(os.getenv("TOPIC_MATERIAL_GENERATION_SECONDS", "21600")))
PRACTICE_MATERIAL_GENERATION_INTERVAL = max(3600, int(os.getenv("PRACTICE_MATERIAL_GENERATION_SECONDS", "21600")))
SYLLABUS_SOURCE_CHECK_INTERVAL = max(3600, int(os.getenv("SYLLABUS_SOURCE_CHECK_SECONDS", "86400")))
SOURCE_PDF_ACQUISITION_INTERVAL = max(3600, int(os.getenv("SOURCE_PDF_ACQUISITION_SECONDS", "21600")))
NOTIFICATION_DELIVERY_INTERVAL = max(30, int(os.getenv("NOTIFICATION_DELIVERY_SECONDS", "60")))
NOTIFICATION_INTELLIGENCE_INTERVAL = max(900, int(os.getenv("NOTIFICATION_INTELLIGENCE_SECONDS", "900")) )
try:
    LOCAL_TIMEZONE = ZoneInfo(os.getenv("CURRENT_AFFAIRS_TIMEZONE", "Asia/Kolkata"))
except Exception:
    # Minimal container images may omit the IANA timezone database.
    LOCAL_TIMEZONE = timezone(timedelta(hours=5, minutes=30))
running = True


def stop(*_args):
    global running
    running = False


def archive_window(today: date, months: int = ARCHIVE_MONTHS) -> tuple[date, date]:
    """Return an inclusive rolling month window, clamping month-end dates."""
    months = max(1, min(36, int(months)))
    month_index = today.year * 12 + today.month - 1 - months
    year, month_zero = divmod(month_index, 12)
    month = month_zero + 1
    next_month_index = year * 12 + month_zero + 1
    next_year, next_month_zero = divmod(next_month_index, 12)
    first_next_month = date(next_year, next_month_zero + 1, 1)
    last_day = (first_next_month - timedelta(days=1)).day
    start = date(year, month, min(today.day, last_day))
    return start, today


def run_feed_poll(database_path: str = DATABASE) -> dict:
    started = datetime.now(timezone.utc).isoformat()
    discovered = new_items = 0
    errors = []
    for source in list_sources(database_path):
        if not source["enabled"] or not source["has_feed"]:
            continue
        try:
            result = ingest_source(database_path, source["id"])
            discovered += int(result.get("discovered", 0))
            new_items += int(result.get("new_items", 0))
            if result.get("status") != "completed":
                detail = str(result.get("error") or "feed failed")[:300]
                errors.append(source["source_key"] + ": " + detail)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {str(exc)[:300]}"
            errors.append(source["source_key"] + ": " + detail)
    status = "failed" if errors and discovered == 0 else "completed_with_warnings" if errors else "completed"
    record_job(
        database_path, "feed_poll", status, started,
        datetime.now(timezone.utc).isoformat(), discovered, new_items, "; ".join(errors)
    )
    result = {"status": status, "discovered": discovered, "new_items": new_items, "errors": errors}
    print(f"Current affairs feed poll {status}: {discovered} entries, {new_items} new; errors={errors}", flush=True)
    return result


def run_archive_poll(
    database_path: str = DATABASE,
    today: date | None = None,
    months: int = ARCHIVE_MONTHS,
    backfill_fn: Callable | None = None,
    record_fn: Callable | None = None,
) -> dict:
    """Backfill official archive indexes and persist a coverage/job report."""
    started = datetime.now(timezone.utc).isoformat()
    end = today or date.today()
    start, end = archive_window(end, months)
    fetch_archive = backfill_fn or run_archive_backfill
    save_job = record_fn or record_job
    try:
        report = fetch_archive(database_path, start, end)
        sources = report.get("sources", [])
        discovered = sum(int(item.get("discovered", 0)) for item in sources)
        inserted = sum(int(item.get("inserted", 0)) for item in sources)
        failures = [item for item in sources if item.get("status") == "failed"]
        status = "failed" if sources and len(failures) == len(sources) else (
            "completed_with_warnings" if failures else "completed"
        )
        errors = "; ".join(
            f'{item.get("source", "unknown")}: {item.get("error", "archive fetch failed")}'
            for item in failures
        )
        save_job(
            database_path, "archive_backfill", status, started,
            datetime.now(timezone.utc).isoformat(), discovered, inserted, errors
        )
        return {
            "status": status, "period_start": start.isoformat(), "period_end": end.isoformat(),
            "discovered": discovered, "inserted": inserted, "sources": sources,
        }
    except Exception as exc:
        save_job(
            database_path, "archive_backfill", "failed", started,
            datetime.now(timezone.utc).isoformat(), 0, 0, type(exc).__name__ + ": " + str(exc)[:300]
        )
        return {"status": "failed", "period_start": start.isoformat(), "period_end": end.isoformat(),
                "discovered": 0, "inserted": 0, "sources": [], "error": type(exc).__name__}


def run_relevance_refresh(
    database_path: str = DATABASE,
    refresh_fn: Callable | None = None,
    record_fn: Callable | None = None,
    batch_size: int = RELEVANCE_REFRESH_BATCH_SIZE,
) -> dict:
    """Re-score auto-mapped stories after the approved PYQ corpus or syllabus changes."""
    started = datetime.now(timezone.utc).isoformat()
    refresh = refresh_fn or refresh_suggested_mappings
    save_job = record_fn or record_job
    try:
        result = refresh(database_path, batch_size)
        status = "completed"
        error = ""
    except Exception as exc:
        result = {"items_refreshed": 0, "mapped": 0, "unmapped": 0}
        status = "failed"
        error = type(exc).__name__ + ": " + str(exc)[:300]
    save_job(
        database_path, "relevance_refresh", status, started,
        datetime.now(timezone.utc).isoformat(),
        int(result.get("items_refreshed", 0)), int(result.get("mapped", 0)), error,
    )
    print(
        f"Current affairs relevance refresh {status}: "
        f"{result.get('items_refreshed', 0)} items re-scored against approved PYQs",
        flush=True,
    )
    return {"status": status, **result, "error": error}



def run_knowledge_refresh(database_path: str = DATABASE, rebuild_fn: Callable | None = None,
                          record_fn: Callable | None = None) -> dict:
    """Refresh every user's grounded RAG index from currently approved content."""
    started = datetime.now(timezone.utc).isoformat()
    rebuild = rebuild_fn or rebuild_knowledge_index
    save_job = record_fn or record_job
    try:
        with sqlite3.connect(database_path) as db:
            users = [row[0] for row in db.execute("SELECT id FROM users ORDER BY id").fetchall()]
        chunks = 0
        refreshed = 0
        for user_id in users:
            result = rebuild(database_path, int(user_id))
            chunks += int(result.get("chunk_count", 0))
            refreshed += 1
        status, error = "completed", ""
    except Exception as exc:
        status, error, refreshed, chunks = "failed", type(exc).__name__ + ": " + str(exc)[:300], 0, 0
    save_job(database_path, "knowledge_refresh", status, started,
              datetime.now(timezone.utc).isoformat(), refreshed, chunks, error)
    return {"status": status, "users_refreshed": refreshed, "indexed_chunks": chunks, "error": error}


def run_pyq_source_discovery(database_path: str = DATABASE, fetcher=None,
                             discoverer=None, record_links_fn=None, inferer=None,
                             record_fn: Callable | None = None, ai_inferer=None) -> dict:
    """Discover official PDF candidates only; never download or approve their rights."""
    started = datetime.now(timezone.utc).isoformat()
    fetch = fetcher or _fetch_official_landing_page
    discover = discoverer or discover_pdf_link_details
    save_links = record_links_fn or record_discovered_pdf_links
    infer = inferer or infer_paper_metadata
    infer_ai = ai_inferer or infer_paper_metadata_with_ai
    save_job = record_fn or record_job
    discovered = inserted = checked = failed = 0
    errors = []
    try:
        for source in list_resource_sources(database_path):
            source_id = source.get("source_id")
            if not source.get("enabled") or source_id not in SOURCE_HOSTS:
                continue
            checked += 1
            try:
                page = fetch(source_id, source["landing_url"])
                details = discover(source_id, source["landing_url"], page)
                urls = [item["url"] for item in details]
                rows = save_links(database_path, source_id, urls)
                discovered += len(urls)
                inserted += sum(1 for row in rows if row.get("review_status") == "pending_mapping" and row.get("discovery_count") == 1)
                for candidate in details:
                    metadata = infer(source_id, candidate["url"], candidate.get("label", ""))
                    if not metadata or float(metadata.get("confidence", 0) or 0) < 0.78:
                        try:
                            ai_result = infer_ai(source_id, candidate["url"], candidate.get("label", ""))
                            metadata = asyncio.run(ai_result) if hasattr(ai_result, "__await__") else ai_result
                        except Exception:
                            metadata = metadata if metadata and float(metadata.get("confidence", 0) or 0) >= 0.78 else None
                    if not metadata:
                        continue
                    try:
                        confidence = max(0.0, min(1.0, float(metadata.get("confidence", 0))))
                    except (TypeError, ValueError):
                        confidence = 0.0
                    exam_ids = metadata.get("exam_ids", [])
                    if not isinstance(exam_ids, list):
                        exam_ids = []
                    metadata_status = "suggested" if confidence >= 0.78 and exam_ids else "needs_review"
                    with sqlite3.connect(database_path) as db:
                        db.execute("""UPDATE discovered_pdf_links SET inferred_exam_ids_json=?,
                            inferred_cycle_year=?,inferred_stage=?,inferred_paper_code=?,inferred_title=?,
                            inferred_language=?,inference_confidence=?,metadata_status=?,last_inferred_at=?
                            WHERE source_id=? AND document_url=?""",
                            (json.dumps(exam_ids), metadata.get("cycle_year"), metadata.get("stage"),
                             metadata.get("paper_code"), metadata.get("title"), metadata.get("language"),
                             confidence, metadata_status, datetime.now(timezone.utc).isoformat(),
                             source_id, candidate["url"]))
                        db.commit()
            except Exception as exc:
                failed += 1
                errors.append(source_id + ": " + type(exc).__name__)
        status = "failed" if failed and not discovered else "completed_with_warnings" if failed else "completed"
    except Exception as exc:
        status = "failed"
        errors.append(type(exc).__name__ + ": " + str(exc)[:200])
    error = "; ".join(errors)
    save_job(database_path, "pyq_source_discovery", status, started,
             datetime.now(timezone.utc).isoformat(), discovered, inserted, error)
    return {"status": status, "sources_checked": checked, "pdf_links_discovered": discovered,
            "pending_candidates": inserted, "failed_sources": failed, "errors": errors}


def run_official_source_acquisition(database_path: str = DATABASE,
                                    acquisition_fn: Callable | None = None,
                                    record_fn: Callable | None = None) -> dict:
    """Refresh the allowlisted source registry and persist bounded, classified excerpts."""
    started = datetime.now(timezone.utc).isoformat()
    acquire = acquisition_fn or run_source_acquisition
    save_job = record_fn or record_job
    try:
        result = acquire(database_path)
        status = result.get("status", "completed")
        discovered = int(result.get("documents_indexable", 0))
        inserted = int(result.get("sources_succeeded", 0))
        error = "; ".join(result.get("errors", []))[:1500]
    except Exception as exc:
        result = {"status": "failed", "sources_checked": 0, "sources_succeeded": 0,
                  "sources_failed": 0, "documents_indexable": 0, "errors": [str(exc)[:300]]}
        status, discovered, inserted = "failed", 0, 0
        error = type(exc).__name__ + ": " + str(exc)[:300]
    save_job(database_path, "official_source_acquisition", status, started,
             datetime.now(timezone.utc).isoformat(), discovered, inserted, error)
    return result


def run_topic_material_generation(database_path: str = DATABASE,
                                  generator: Callable | None = None,
                                  batch_size: int = 20) -> dict:
    """Generate source-cited topic notes for exams selected by active candidates."""
    generate = generator or generate_topic_materials
    try:
        with sqlite3.connect(database_path) as connection:
            targets = connection.execute("""SELECT user_id,exam_id FROM candidate_exam_targets
                ORDER BY user_id,priority,exam_id""").fetchall()
        by_user: dict[int,list[str]] = {}
        for row in targets:
            by_user.setdefault(int(row[0]),[])
            if row[1] not in by_user[int(row[0])]:
                by_user[int(row[0])].append(str(row[1]))
        totals = {"topics_processed":0,"notes_generated":0,"insufficient_evidence":0,
                  "unchanged_topics_skipped":0,"provider_failures":0,"errors":[]}
        for user_id, exams in by_user.items():
            result = asyncio.run(generate(database_path,user_id,exam_ids=exams,batch_size=batch_size))
            for key in ("topics_processed","notes_generated","insufficient_evidence",
                        "unchanged_topics_skipped","provider_failures"):
                totals[key] += int(result.get(key,0))
            totals["errors"].extend(result.get("errors",[]))
        totals["status"] = "completed_with_warnings" if totals["provider_failures"] else "completed"
        totals["candidate_accounts"] = len(by_user)
        return totals
    except Exception as exc:
        return {"status":"failed","topics_processed":0,"notes_generated":0,
                "provider_failures":1,"errors":[type(exc).__name__ + ": " + str(exc)[:240]]}


def run_topic_practice_generation(database_path: str = DATABASE,
                                  generator: Callable | None = None,
                                  batch_size: int = 4) -> dict:
    """Generate evidence-cited original practice sets for each user's selected exams."""
    generate = generator or generate_topic_practice_sets
    try:
        ensure_practice_material_schema(database_path)
        with sqlite3.connect(database_path) as connection:
            targets = connection.execute("SELECT user_id,exam_id FROM candidate_exam_targets ORDER BY user_id,priority,exam_id").fetchall()
        by_user: dict[int,list[str]] = {}
        for row in targets:
            by_user.setdefault(int(row[0]), [])
            if row[1] not in by_user[int(row[0])]:
                by_user[int(row[0])].append(str(row[1]))
        totals = {"topics_processed":0,"practice_sets_generated":0,"insufficient_evidence":0,"unchanged_topics_skipped":0,"provider_failures":0,"errors":[]}
        for user_id, exams in by_user.items():
            result = asyncio.run(generate(database_path,user_id,exam_ids=exams,batch_size=batch_size))
            for key in ("topics_processed","practice_sets_generated","insufficient_evidence","unchanged_topics_skipped","provider_failures"):
                totals[key] += int(result.get(key,0))
            totals["errors"].extend(result.get("errors",[]))
        totals["status"] = "completed_with_warnings" if totals["provider_failures"] or totals["insufficient_evidence"] else "completed"
        totals["candidate_accounts"] = len(by_user)
        return totals
    except Exception as exc:
        return {"status":"failed","topics_processed":0,"practice_sets_generated":0,"provider_failures":1,"errors":[type(exc).__name__ + ": " + str(exc)[:240]]}

def run_source_ai_classification(database_path: str = DATABASE,
                                  classifier: Callable | None = None) -> dict:
    """Run the free/local AI fallback for source excerpts without a confident taxonomy match."""
    classify = classifier or classify_source_documents_with_ai
    try:
        result = asyncio.run(classify(database_path))
        return result
    except Exception as exc:
        return {"status":"failed","documents_processed":0,"documents_classified":0,
                "provider_failures":1,"error":type(exc).__name__ + ": " + str(exc)[:240]}


def run_rights_cleared_pdf_pipeline(database_path: str = DATABASE,
                                      acquisition_fn: Callable | None = None,
                                      classifier: Callable | None = None,
                                      refresh_fn: Callable | None = None) -> dict:
    """Acquire permitted PDFs, classify their extracted pages, then refresh grounded RAG."""
    acquire = acquisition_fn or run_authorised_pdf_acquisition
    pdf_result = acquire(database_path)
    classification = None
    if int(pdf_result.get("pdfs_downloaded", 0)) > 0:
        classification = run_source_ai_classification(database_path, classifier)
    rights = pdf_result.get("rights_policy", {})
    needs_refresh = bool(
        int(pdf_result.get("pdfs_downloaded", 0)) > 0
        or int(rights.get("documents_rights_enabled", 0)) > 0
        or int(rights.get("documents_rights_revoked", 0)) > 0
        or (classification and int(classification.get("documents_classified", 0)) > 0)
    )
    refresh_result = (refresh_fn or run_knowledge_refresh)(database_path) if needs_refresh else None
    return {"pdf_acquisition": pdf_result, "pdf_classification": classification,
            "knowledge_refresh": refresh_result}


def run_pending_pyq_classification(database_path: str = DATABASE,
                                   classifier: Callable | None = None,
                                   document_limit: int = 100) -> dict:
    """Automatically classify extracted PYQs for each eligible account in the background."""
    classify = classifier or classify_document_questions_with_ai
    processed_documents = processed_questions = classified_questions = failures = 0
    errors = []
    try:
        with sqlite3.connect(database_path) as connection:
            users = [int(row[0]) for row in connection.execute("SELECT id FROM users ORDER BY id").fetchall()]
        for user_id in users:
            with sqlite3.connect(database_path) as connection:
                documents = [int(row[0]) for row in connection.execute("""SELECT DISTINCT d.id
                    FROM resource_documents d JOIN pyq_questions q ON q.document_id=d.id
                    WHERE (d.created_by_user_id IS NULL OR d.created_by_user_id=?)
                      AND q.review_source='pdf_extraction' AND q.review_status='pending_review'
                      AND COALESCE(q.classification_status,'') NOT IN
                          ('user_confirmed','ai_auto_classified','rule_based_auto_classified','auto_unmapped')
                    ORDER BY d.id LIMIT ?""", (user_id, document_limit)).fetchall()]
            for document_id in documents:
                try:
                    result = asyncio.run(classify(database_path, document_id, user_id, limit=100))
                    processed_documents += 1
                    processed_questions += int(result.get("processed", 0))
                    classified_questions += int(result.get("ai_classified", 0)) + int(result.get("fallback_classified", 0))
                    failures += len(result.get("provider_failures", []))
                except Exception as exc:
                    failures += 1
                    errors.append(f"document={document_id}: {type(exc).__name__}")
    except Exception as exc:
        errors.append(type(exc).__name__ + ": " + str(exc)[:250])
    return {"status": "completed_with_warnings" if errors or failures else "completed",
            "documents_processed": processed_documents, "questions_processed": processed_questions,
            "questions_classified": classified_questions, "provider_failures": failures,
            "errors": errors[:30]}



def run_pyq_classification_cycle(database_path: str = DATABASE,
                                 classification_fn: Callable | None = None,
                                 refresh_fn: Callable | None = None) -> dict:
    """Classify pending PYQs and immediately refresh every user's RAG index when mappings change."""
    classify = classification_fn or run_pending_pyq_classification
    refresh = refresh_fn or run_knowledge_refresh
    result = classify(database_path)
    refreshed = None
    if int(result.get("questions_classified", 0)) > 0:
        refreshed = refresh(database_path)
    return {"classification": result, "knowledge_refresh": refreshed}

def run_auto_map_pyq_candidates(database_path: str = DATABASE,
                              confidence_threshold: float = 0.90) -> dict:
    """Create shared link-only PYQ records from high-confidence official link evidence."""
    ensure_stage2_schema(database_path)
    ensure_document_pipeline_schema(database_path)
    created = mapped = skipped = 0
    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        users = [int(row[0]) for row in connection.execute("SELECT id FROM users ORDER BY id").fetchall()]
        candidates = connection.execute("""SELECT d.source_id,d.document_url,d.inferred_exam_ids_json,
            d.inferred_cycle_year,d.inferred_stage,d.inferred_paper_code,d.inferred_title,
            d.inferred_language,d.inference_confidence,s.title AS publisher
            FROM discovered_pdf_links d JOIN resource_sources s ON s.source_id=d.source_id
            WHERE d.metadata_status='suggested' AND d.inference_confidence>=?
              AND d.inferred_cycle_year IS NOT NULL AND d.inferred_stage IS NOT NULL
              AND d.inferred_paper_code IS NOT NULL AND d.inferred_title IS NOT NULL
            ORDER BY d.inference_confidence DESC,d.source_id,d.document_url""",
            (confidence_threshold,)).fetchall()
    for candidate in candidates:
        try:
            exams = json.loads(candidate["inferred_exam_ids_json"] or "[]")
        except (TypeError, ValueError):
            exams = []
        exams = [exam for exam in exams if exam in {"upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"}]
        if not exams or candidate["inferred_stage"] not in {"preliminary","mains","interview","preliminary_and_mains"}:
            skipped += 1
            continue
        for exam_id in exams:
            values = {
                "source_id": candidate["source_id"], "exam_id": exam_id,
                "cycle_year": int(candidate["inferred_cycle_year"]),
                "stage": candidate["inferred_stage"], "paper_code": candidate["inferred_paper_code"],
                "title": candidate["inferred_title"], "language": candidate["inferred_language"] or "en",
                "document_url": candidate["document_url"], "publisher": candidate["publisher"],
                "rights_status": "link_only",
            }
            with sqlite3.connect(database_path) as connection:
                existing = connection.execute("""SELECT id FROM resource_documents
                    WHERE source_id=? AND exam_id=? AND cycle_year=? AND stage=?
                      AND paper_code=? AND document_url=?""",
                    (values["source_id"],exam_id,values["cycle_year"],values["stage"],
                     values["paper_code"],values["document_url"])).fetchone()
            if existing:
                document_id = int(existing[0])
            else:
                try:
                    document_id = int(create_document(database_path, values))
                    created += 1
                except sqlite3.IntegrityError:
                    with sqlite3.connect(database_path) as connection:
                        row = connection.execute("""SELECT id FROM resource_documents
                            WHERE source_id=? AND exam_id=? AND cycle_year=? AND stage=?
                              AND paper_code=? AND document_url=?""",
                            (values["source_id"],exam_id,values["cycle_year"],values["stage"],
                             values["paper_code"],values["document_url"])).fetchone()
                    if not row:
                        skipped += 1
                        continue
                    document_id = int(row[0])
            # pyq_link_mappings has one shared mapping row per document_id; the document itself is global.
            # The API exposes this global row to every account without duplicating candidate metadata.
            for user_id in users[:1]:
                with sqlite3.connect(database_path) as connection:
                    cursor = connection.execute("""INSERT OR IGNORE INTO pyq_link_mappings(
                        source_id,document_url,document_id,user_id,exam_id,cycle_year,stage,
                        paper_code,title,language,rights_status,review_status,reviewer_note,created_at)
                        VALUES(?,?,?,?,?,?,?,?,?,?,'link_only','auto_classified',?,?)""",
                        (values["source_id"],values["document_url"],document_id,user_id,exam_id,
                         values["cycle_year"],values["stage"],values["paper_code"],values["title"],
                         values["language"],
                         "Automatically mapped from high-confidence official source URL and link label; publisher-hosted file remains link-only.",
                         datetime.now(timezone.utc).isoformat()))
                    mapped += max(0, cursor.rowcount)
        with sqlite3.connect(database_path) as connection:
            connection.execute("UPDATE discovered_pdf_links SET review_status='auto_classified' WHERE source_id=? AND document_url=?",
                               (candidate["source_id"],candidate["document_url"]))
    return {"candidates_checked": len(candidates), "papers_created": created,
            "user_exam_mappings_created": mapped, "candidates_skipped": skipped,
            "rights_policy": "link_only_until_reuse_is_authorised"}


def _fetch_official_landing_page(source_id: str, landing_url: str) -> str:
    from app.pyq_acquisition import validate_official_url
    url = validate_official_url(source_id, landing_url)
    with httpx.Client(timeout=20.0, follow_redirects=False, headers={
        "User-Agent": "PrepCompass-Official-Paper-Discovery/1.0"
    }) as client:
        response = client.get(url)
        if response.status_code in {301, 302, 303, 307, 308}:
            raise ValueError("Official portal redirected; candidate discovery stopped")
        response.raise_for_status()
        if response.headers.get("content-type", "").split(";", 1)[0].lower() not in {
            "text/html", "application/xhtml+xml"
        }:
            raise ValueError("Official source did not return HTML")
        if len(response.content) > 2_000_000:
            raise ValueError("Official landing page exceeds 2 MB")
        return response.text


def scheduled_edition_periods(today: date) -> list[tuple[str, date, date]]:
    """Return recent daily catch-up days plus the latest completed week/month."""
    periods = []
    for offset in range(1, 4):
        day = today - timedelta(days=offset)
        periods.append(("daily", day, day))
    this_monday = today - timedelta(days=today.weekday())
    last_sunday = this_monday - timedelta(days=1)
    last_monday = last_sunday - timedelta(days=6)
    periods.append(("weekly", last_monday, last_sunday))
    first_this_month = today.replace(day=1)
    last_month_end = first_this_month - timedelta(days=1)
    periods.append(("monthly", last_month_end.replace(day=1), last_month_end))
    return periods


def _default_generate_edition(user_id: int, exam_id: str, edition_type: str,
                              period_start: date, period_end: date):
    async def _generate():
        # Reuse the same citation validation and persistence path as user-triggered editions.
        from app.main import CurrentAffairsEditionInput, current_affairs_generate_edition
        payload = CurrentAffairsEditionInput(
            edition_type=edition_type, exam_id=exam_id,
            period_start=period_start, period_end=period_end,
        )
        return await current_affairs_generate_edition(payload, {"id": user_id})
    return asyncio.run(_generate())


def run_scheduled_editions(
    database_path: str = DATABASE,
    now: datetime | None = None,
    generate_fn: Callable | None = None,
    approved_items_fn: Callable | None = None,
    record_fn: Callable | None = None,
) -> dict:
    """Generate source-grounded daily/weekly/monthly editions for each user's target exams.

    Repeated runs are safe: existing user/exam/type/period editions are skipped. Missing
    approved sources are skipped; provider or validation failures are recorded and retried
    on the next scheduler interval.
    """
    local_now = now or datetime.now(LOCAL_TIMEZONE)
    if local_now.tzinfo is None:
        local_now = local_now.replace(tzinfo=LOCAL_TIMEZONE)
    started = datetime.now(timezone.utc).isoformat()
    generate = generate_fn or _default_generate_edition
    has_items = approved_items_fn or approved_items_for_period
    save_job = record_fn or record_job
    try:
        with sqlite3.connect(database_path) as db:
            targets = db.execute(
                "SELECT user_id,exam_id FROM candidate_exam_targets ORDER BY user_id,priority,exam_id"
            ).fetchall()
    except Exception as exc:
        save_job(database_path, "scheduled_editions", "failed", started,
                 datetime.now(timezone.utc).isoformat(), 0, 0, type(exc).__name__ + ": " + str(exc)[:250])
        return {"status": "failed", "attempted": 0, "generated": 0, "skipped": 0, "errors": [type(exc).__name__]}

    attempted = generated = skipped = 0
    errors = []
    periods = scheduled_edition_periods(local_now.date())
    for target in targets:
        user_id, exam_id = int(target[0]), str(target[1])
        for edition_type, period_start, period_end in periods:
            with sqlite3.connect(database_path) as db:
                existing = db.execute("""SELECT 1 FROM current_affairs_editions
                    WHERE user_id=? AND exam_id=? AND edition_type=? AND period_start=? AND period_end=? LIMIT 1""",
                    (user_id, exam_id, edition_type, period_start.isoformat(), period_end.isoformat())).fetchone()
            if existing:
                skipped += 1
                continue
            try:
                sources = has_items(database_path, period_start.isoformat(), period_end.isoformat(), exam_id)
                if not sources:
                    skipped += 1
                    continue
                attempted += 1
                generate(user_id, exam_id, edition_type, period_start, period_end)
                from app.notifications import enqueue_notification
                enqueue_notification(
                    database_path, user_id, "current_affairs",
                    f"Your {edition_type} current-affairs brief is ready",
                    f"PrepCompass generated the {edition_type} current-affairs edition for {exam_id} covering {period_start.isoformat()} to {period_end.isoformat()}. Open Current Affairs to review it.",
                    f"current-affairs-edition:{exam_id}:{edition_type}:{period_start.isoformat()}:{period_end.isoformat()}",
                    "normal",
                )
                generated += 1
            except Exception as exc:
                errors.append(f"user={user_id} exam={exam_id} type={edition_type} {type(exc).__name__}: {str(exc)[:180]}")
    status = "completed_with_warnings" if errors else "completed"
    # Avoid filling the job history with repeated no-source checks; actual attempts
    # and provider/validation failures are persisted.
    if attempted or errors:
        save_job(database_path, "scheduled_editions", status, started,
                 datetime.now(timezone.utc).isoformat(), attempted, generated, "; ".join(errors)[:1500])
    result = {"status": status, "attempted": attempted, "generated": generated,
              "skipped": skipped, "errors": errors}
    print(f"Scheduled exam-specific editions {status}: {generated} generated, {skipped} skipped, {len(errors)} errors", flush=True)
    return result



def durable_task_handlers() -> dict:
    """Map durable task contracts to existing, source-grounded academic workflows."""
    return {
        "current_affairs.feed_poll": lambda payload: run_feed_poll(DATABASE),
        "current_affairs.relevance_refresh": lambda payload: run_relevance_refresh(DATABASE),
        "current_affairs.archive_backfill": lambda payload: (
            run_archive_poll(DATABASE) if ARCHIVE_ENABLED else {"status": "disabled"}
        ),
        "current_affairs.editions": lambda payload: (
            run_scheduled_editions(DATABASE, datetime.now(LOCAL_TIMEZONE))
            if datetime.now(LOCAL_TIMEZONE).hour >= EDITION_RUN_HOUR
            else {"status": "deferred_until_configured_local_hour"}
        ),
        "exam.official_source_check": lambda payload: run_exam_source_check(DATABASE),
        "syllabus.official_source_check": lambda payload: run_syllabus_source_checks(DATABASE),
        "syllabus.change_analysis": lambda payload: run_syllabus_change_analysis(DATABASE),
        "knowledge.refresh": lambda payload: run_knowledge_refresh(DATABASE),
        "pyq.source_discovery": lambda payload: run_pyq_source_discovery(DATABASE),
        "pyq.auto_mapping": lambda payload: run_auto_map_pyq_candidates(DATABASE),
        "pyq.classification_cycle": lambda payload: run_pyq_classification_cycle(DATABASE),
        "source.official_acquisition": lambda payload: run_official_source_acquisition(DATABASE),
        "source.ai_classification": lambda payload: run_source_ai_classification(DATABASE),
        "source.pdf_pipeline": lambda payload: run_rights_cleared_pdf_pipeline(DATABASE),
        "materials.topic_generation": lambda payload: run_topic_material_generation(DATABASE),
        "assessment.practice_generation": lambda payload: run_topic_practice_generation(DATABASE),
        "notification.delivery": lambda payload: process_delivery_queue(DATABASE),
        "notification.intelligence": lambda payload: {
            "exam_deadlines": run_exam_deadline_notifications(DATABASE),
            "weekly_progress": run_weekly_progress_notifications(DATABASE),
            "daily_monthly_progress": run_daily_and_monthly_progress_notifications(DATABASE),
        },
    }


def configure_durable_schedules() -> int:
    """Register recurring academic workflows in the durable PostgreSQL scheduler."""
    definitions = [
        ("feed-poll", "current-affairs", "current_affairs.feed_poll", FEED_INTERVAL, {}),
        ("relevance-refresh", "current-affairs", "current_affairs.relevance_refresh", RELEVANCE_REFRESH_INTERVAL, {}),
        ("archive-backfill", "current-affairs", "current_affairs.archive_backfill", ARCHIVE_INTERVAL, {"months": ARCHIVE_MONTHS}),
        ("exam-specific-editions", "current-affairs", "current_affairs.editions", EDITION_RETRY_SECONDS, {}),
        ("exam-source-check", "exam-intelligence", "exam.official_source_check", EXAM_MONITOR_INTERVAL, {}),
        ("syllabus-source-check", "syllabus-intelligence", "syllabus.official_source_check", SYLLABUS_SOURCE_CHECK_INTERVAL, {}),
        ("syllabus-change-analysis", "syllabus-intelligence", "syllabus.change_analysis", SOURCE_PDF_ACQUISITION_INTERVAL, {}),
        ("knowledge-refresh", "knowledge-index", "knowledge.refresh", KNOWLEDGE_REFRESH_INTERVAL, {}),
        ("pyq-source-discovery", "pyq-intelligence", "pyq.source_discovery", PYQ_DISCOVERY_INTERVAL, {}),
        ("pyq-auto-mapping", "pyq-intelligence", "pyq.auto_mapping", PYQ_DISCOVERY_INTERVAL, {}),
        ("pyq-classification", "pyq-intelligence", "pyq.classification_cycle", AUTO_CLASSIFICATION_INTERVAL, {}),
        ("official-source-acquisition", "source-acquisition", "source.official_acquisition", SOURCE_ACQUISITION_INTERVAL, {}),
        ("source-ai-classification", "source-acquisition", "source.ai_classification", SOURCE_ACQUISITION_INTERVAL, {}),
        ("source-pdf-pipeline", "source-acquisition", "source.pdf_pipeline", SOURCE_PDF_ACQUISITION_INTERVAL, {}),
        ("topic-material-generation", "study-material", "materials.topic_generation", TOPIC_MATERIAL_GENERATION_INTERVAL, {}),
        ("practice-generation", "assessment", "assessment.practice_generation", PRACTICE_MATERIAL_GENERATION_INTERVAL, {}),
        ("notification-delivery", "notification", "notification.delivery", NOTIFICATION_DELIVERY_INTERVAL, {}),
        ("notification-intelligence", "notification", "notification.intelligence", NOTIFICATION_INTELLIGENCE_INTERVAL, {}),
    ]
    now = datetime.now(timezone.utc)
    for schedule_id, agent_id, task_type, interval, payload in definitions:
        upsert_recurring_schedule(
            DATABASE, schedule_id=schedule_id, agent_id=agent_id,
            agent_version="1.0.0", task_type=task_type,
            interval_seconds=interval, payload=payload, first_run_at=now,
        )
    return len(definitions)


def run_durable_scheduler() -> None:
    """Single logical scheduler; PostgreSQL row locks make concurrent instances safe."""
    count = configure_durable_schedules()
    print(f"Durable agent scheduler registered {count} recurring workflows", flush=True)
    while running:
        result = enqueue_due_schedules(DATABASE, limit=100)
        if result["enqueued"] or result["deduplicated"]:
            print(f"Durable schedule tick: {result}", flush=True)
        time.sleep(5)


def consume_agent_outbox_event(
    event: dict,
    database_path: str | None = None,
    connection=None,
) -> dict:
    """Persist an idempotent inbox receipt in the dispatch transaction.

    This is an audit/receipt consumer, not a claim that downstream business
    fan-out or cross-service event orchestration is implemented.
    """
    event_id = str(event.get("event_id") or "").strip()
    event_type = str(event.get("event_type") or "").strip()
    if not event_id or event_type not in {"agent.task.enqueued", "agent.task.succeeded"}:
        raise ValueError("Unsupported or incomplete agent outbox event")

    def record_receipt(conn):
        cursor = conn.execute(
            """INSERT INTO agent_inbox_events(consumer_name,event_id,received_at)
               VALUES(?,?,?) ON CONFLICT(consumer_name,event_id) DO NOTHING""",
            (
                "agent-worker-inbox-receipts-v1",
                event_id,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        return cursor.rowcount

    if connection is not None:
        rowcount = record_receipt(connection)
    else:
        with sqlite3.connect(database_path or DATABASE) as conn:
            rowcount = record_receipt(conn)
    return {
        "status": "recorded" if rowcount else "duplicate",
        "event_type": event_type,
    }


def run_durable_worker() -> None:
    """Horizontal worker process; multiple replicas safely claim distinct PostgreSQL tasks."""
    worker_id = os.getenv("AGENT_WORKER_ID") or f"agent-worker-{os.getpid()}"
    queue_class = os.getenv("AGENT_QUEUE_CLASS", "default")
    batch_size = max(1, min(20, int(os.getenv("AGENT_WORKER_BATCH_SIZE", "2"))))
    lease_seconds = max(30, min(3600, int(os.getenv("AGENT_TASK_LEASE_SECONDS", "1800"))))
    handlers = durable_task_handlers()
    print(f"Durable agent worker online: {worker_id}; batch_size={batch_size}", flush=True)
    while running:
        result = run_worker_once(
            DATABASE, worker_id, handlers, queue_class=queue_class,
            limit=batch_size, lease_seconds=lease_seconds,
        )
        events = dispatch_outbox_events(DATABASE, {
            "agent.task.enqueued": consume_agent_outbox_event,
            "agent.task.succeeded": consume_agent_outbox_event,
        })
        if result["claimed"] or events["delivered"] or result["recovery"]["recovered"] or result["recovery"]["dead_lettered"]:
            print(f"Durable agent worker cycle: {result}; outbox={events}", flush=True)
        if result["claimed"] == 0:
            time.sleep(2)


def main():
    global DATABASE
    if not DATABASE.startswith(("postgres://", "postgresql://")):
        Path(DATABASE).parent.mkdir(parents=True, exist_ok=True)
    worker_mode = os.getenv("AGENT_WORKER_MODE", "legacy").strip().lower()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    # The API is started and health-checked before either agent process by the
    # staging supervisor. The scheduler only needs the durable control-plane
    # tables; running every schema migration/seed from both scheduler and worker
    # caused concurrent DDL and current-affairs seed writes in PostgreSQL.
    if worker_mode == "scheduler":
        # staging_supervisor starts this process only after the API has completed
        # all schema initialization and passed its database-backed health check.
        run_durable_scheduler()
        return

    ensure_agent_control_plane_schema(DATABASE)
    register_core_agents(DATABASE)
    ensure_current_affairs_schema(DATABASE)
    ensure_exam_intelligence_schema(DATABASE)
    ensure_notifications_schema(DATABASE)
    ensure_resource_schema(DATABASE)
    ensure_stage2_schema(DATABASE)
    ensure_document_pipeline_schema(DATABASE)
    ensure_source_acquisition_schema(DATABASE)
    ensure_source_pdf_schema(DATABASE)
    ensure_syllabus_monitor_schema(DATABASE)
    ensure_knowledge_schema(DATABASE)
    ensure_topic_material_schema(DATABASE)
    ensure_practice_material_schema(DATABASE)

    if worker_mode == "worker":
        run_durable_worker()
        return

    delivery_result = process_delivery_queue(DATABASE)
    print(f"Notification delivery queue: {delivery_result}", flush=True)
    run_feed_poll()
    run_relevance_refresh()
    exam_result = run_exam_source_check(DATABASE)
    print(f"Official exam-source monitor: {exam_result}", flush=True)
    syllabus_source_result = run_syllabus_source_checks(DATABASE)
    print(f"Official syllabus-source change monitor: {syllabus_source_result}", flush=True)
    knowledge_result = run_knowledge_refresh(DATABASE)
    print(f"Grounded RAG index refresh: {knowledge_result}", flush=True)
    pyq_result = run_pyq_source_discovery(DATABASE)
    print(f"Official PYQ PDF discovery: {pyq_result}", flush=True)
    pyq_mapping_result = run_auto_map_pyq_candidates(DATABASE)
    print(f"Automatic PYQ paper mapping: {pyq_mapping_result}", flush=True)
    source_result = run_official_source_acquisition(DATABASE)
    print(f"Official study-source acquisition: {source_result}", flush=True)
    source_ai_result = run_source_ai_classification(DATABASE)
    print(f"Automatic AI source classification: {source_ai_result}", flush=True)
    pdf_cycle = run_rights_cleared_pdf_pipeline(DATABASE)
    print(f"Rights-cleared official PDF acquisition and extraction: {pdf_cycle['pdf_acquisition']}", flush=True)
    if pdf_cycle["pdf_classification"] is not None:
        print(f"Automatic classification of extracted PDF pages: {pdf_cycle['pdf_classification']}", flush=True)
    syllabus_delta_result = run_syllabus_change_analysis(DATABASE)
    print(f"Official syllabus content versioning and change proposals: {syllabus_delta_result}", flush=True)
    if pdf_cycle["knowledge_refresh"] is not None:
        print(f"Grounded RAG index after PDF acquisition/classification: {pdf_cycle['knowledge_refresh']}", flush=True)
    topic_material_result = run_topic_material_generation(DATABASE)
    print(f"Automatic source-grounded topic notes: {topic_material_result}", flush=True)
    practice_material_result = run_topic_practice_generation(DATABASE)
    print(f"Automatic evidence-grounded practice question generation: {practice_material_result}", flush=True)
    classification_cycle = run_pyq_classification_cycle(DATABASE)
    classification_result = classification_cycle["classification"]
    print(f"Automatic PYQ classification: {classification_result}", flush=True)
    if classification_cycle["knowledge_refresh"] is not None:
        print(f"Grounded RAG refresh after PYQ classification: {classification_cycle['knowledge_refresh']}", flush=True)
    next_exam_monitor = time.monotonic() + EXAM_MONITOR_INTERVAL
    next_syllabus_source_check = time.monotonic() + SYLLABUS_SOURCE_CHECK_INTERVAL
    next_source_pdf_acquisition = time.monotonic() + SOURCE_PDF_ACQUISITION_INTERVAL
    next_knowledge_refresh = time.monotonic() + KNOWLEDGE_REFRESH_INTERVAL
    next_pyq_discovery = time.monotonic() + PYQ_DISCOVERY_INTERVAL
    next_source_acquisition = time.monotonic() + SOURCE_ACQUISITION_INTERVAL
    next_auto_classification = time.monotonic() + AUTO_CLASSIFICATION_INTERVAL
    next_topic_material_generation = time.monotonic() + TOPIC_MATERIAL_GENERATION_INTERVAL
    next_practice_material_generation = time.monotonic() + PRACTICE_MATERIAL_GENERATION_INTERVAL
    next_notification_delivery = time.monotonic() + NOTIFICATION_DELIVERY_INTERVAL
    next_notification_intelligence = 0.0
    next_archive = 0.0
    next_feed = time.monotonic() + FEED_INTERVAL
    next_relevance = time.monotonic() + RELEVANCE_REFRESH_INTERVAL
    next_editions = 0.0
    while running:
        now = time.monotonic()
        if ARCHIVE_ENABLED and now >= next_archive:
            result = run_archive_poll()
            print(
                f"Current affairs archive backfill {result['status']}: "
                f"{result['inserted']} new records for {result['period_start']} to {result['period_end']}",
                flush=True,
            )
            next_archive = time.monotonic() + ARCHIVE_INTERVAL
        if now >= next_notification_intelligence:
            print(f"Exam deadline reminders: {run_exam_deadline_notifications(DATABASE)}", flush=True)
            print(f"Weekly progress reports: {run_weekly_progress_notifications(DATABASE)}", flush=True)
            print(f"Daily/monthly progress reports: {run_daily_and_monthly_progress_notifications(DATABASE)}", flush=True)
            next_notification_intelligence = time.monotonic() + NOTIFICATION_INTELLIGENCE_INTERVAL
        if now >= next_notification_delivery:
            delivery_result = process_delivery_queue(DATABASE)
            print(f"Notification delivery queue: {delivery_result}", flush=True)
            next_notification_delivery = time.monotonic() + NOTIFICATION_DELIVERY_INTERVAL
        if now >= next_feed:
            run_feed_poll()
            next_feed = time.monotonic() + FEED_INTERVAL
        if now >= next_relevance:
            run_relevance_refresh()
            next_relevance = time.monotonic() + RELEVANCE_REFRESH_INTERVAL
        if now >= next_exam_monitor:
            exam_result = run_exam_source_check(DATABASE)
            print(f"Official exam-source monitor: {exam_result}", flush=True)
            next_exam_monitor = time.monotonic() + EXAM_MONITOR_INTERVAL
        if now >= next_syllabus_source_check:
            syllabus_source_result = run_syllabus_source_checks(DATABASE)
            print(f"Official syllabus-source change monitor: {syllabus_source_result}", flush=True)
            next_syllabus_source_check = time.monotonic() + SYLLABUS_SOURCE_CHECK_INTERVAL
        if now >= next_source_pdf_acquisition:
            pdf_cycle = run_rights_cleared_pdf_pipeline(DATABASE)
            print(f"Rights-cleared official PDF acquisition and extraction: {pdf_cycle['pdf_acquisition']}", flush=True)
            if pdf_cycle["pdf_classification"] is not None:
                print(f"Automatic classification of extracted PDF pages: {pdf_cycle['pdf_classification']}", flush=True)
            syllabus_delta_result = run_syllabus_change_analysis(DATABASE)
            print(f"Official syllabus content versioning and change proposals: {syllabus_delta_result}", flush=True)
            if pdf_cycle["knowledge_refresh"] is not None:
                print(f"Grounded RAG refresh after official PDF extraction/classification: {pdf_cycle['knowledge_refresh']}", flush=True)
            next_source_pdf_acquisition = time.monotonic() + SOURCE_PDF_ACQUISITION_INTERVAL
        if now >= next_knowledge_refresh:
            knowledge_result = run_knowledge_refresh(DATABASE)
            print(f"Grounded RAG index refresh: {knowledge_result}", flush=True)
            next_knowledge_refresh = time.monotonic() + KNOWLEDGE_REFRESH_INTERVAL
        if now >= next_pyq_discovery:
            pyq_result = run_pyq_source_discovery(DATABASE)
            print(f"Official PYQ PDF discovery: {pyq_result}", flush=True)
            pyq_mapping_result = run_auto_map_pyq_candidates(DATABASE)
            print(f"Automatic PYQ paper mapping: {pyq_mapping_result}", flush=True)
            next_pyq_discovery = time.monotonic() + PYQ_DISCOVERY_INTERVAL
        if now >= next_source_acquisition:
            source_result = run_official_source_acquisition(DATABASE)
            print(f"Official study-source acquisition: {source_result}", flush=True)
            source_ai_result = run_source_ai_classification(DATABASE)
            print(f"Automatic AI source classification: {source_ai_result}", flush=True)
            if source_result.get("documents_indexable", 0) or source_ai_result.get("documents_classified", 0):
                knowledge_result = run_knowledge_refresh(DATABASE)
                print(f"Grounded RAG index after source acquisition: {knowledge_result}", flush=True)
            next_source_acquisition = time.monotonic() + SOURCE_ACQUISITION_INTERVAL
        if now >= next_auto_classification:
            classification_cycle = run_pyq_classification_cycle(DATABASE)
            classification_result = classification_cycle["classification"]
            print(f"Automatic PYQ classification: {classification_result}", flush=True)
            if classification_cycle["knowledge_refresh"] is not None:
                print(f"Grounded RAG refresh after PYQ classification: {classification_cycle['knowledge_refresh']}", flush=True)
            next_auto_classification = time.monotonic() + AUTO_CLASSIFICATION_INTERVAL
        if now >= next_topic_material_generation:
            topic_material_result = run_topic_material_generation(DATABASE)
            print(f"Automatic source-grounded topic notes: {topic_material_result}", flush=True)
            next_topic_material_generation = time.monotonic() + TOPIC_MATERIAL_GENERATION_INTERVAL
        if now >= next_practice_material_generation:
            practice_material_result = run_topic_practice_generation(DATABASE)
            print(f"Automatic evidence-grounded practice question generation: {practice_material_result}", flush=True)
            next_practice_material_generation = time.monotonic() + PRACTICE_MATERIAL_GENERATION_INTERVAL
        local_now = datetime.now(LOCAL_TIMEZONE)
        if EDITION_SCHEDULER_ENABLED and local_now.hour >= EDITION_RUN_HOUR and now >= next_editions:
            run_scheduled_editions(DATABASE, local_now)
            next_editions = time.monotonic() + EDITION_RETRY_SECONDS
        time.sleep(5)


if __name__ == "__main__":
    main()

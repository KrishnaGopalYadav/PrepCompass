"""Free/local-AI classification for extracted PYQ questions.

Classification is automatic and evidence constrained. It never approves OCR quality,
paper completeness, answer keys, or copying rights.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app import db as sqlite3
from app.document_pipeline import validate_topic_ids, subject_for_topic, suggest_topic_ids
from app.ai_provider import AIProviderError, AIProviderNotConfigured, generate_json

TAXONOMY_PATH = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"


def _topic_catalog(exam_id: str) -> list[dict[str, str]]:
    payload = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    allowed = []
    for domain in payload.get("domains", []):
        domain_id = domain["id"]
        if domain_id.startswith("ifos.") and exam_id not in {"upsc_ifos", "uppsc_acf_rfo"}:
            continue
        if domain_id == "up.state_specific" and exam_id not in {"uppsc_pcs", "uppsc_acf_rfo"}:
            continue
        allowed.append({"domain_id": domain_id, "domain": domain["name"],
                        "topic_id": domain_id, "title": domain["name"]})
        for subtopic in domain.get("subtopics", []):
            allowed.append({"domain_id": domain_id, "domain": domain["name"],
                            "topic_id": f"{domain_id}.{subtopic[0]}", "title": subtopic[1]})
    return allowed


def _apply_deterministic_fallback(connection, row, document, allowed_topic_ids: set[str],
                                  reason: str = "ai_unavailable_or_low_confidence") -> bool:
    """Persist a transparent automatic keyword mapping when free AI cannot classify.

    This removes candidate-side tagging work while keeping weak/no-match questions
    explicitly unmapped. It does not approve OCR quality or paper identity.
    """
    suggestions = suggest_topic_ids(
        row["question_text"], limit=3, exam_id=document["exam_id"]
    )
    selected = [item for item in suggestions
                if item.get("topic_id") in allowed_topic_ids][:3]
    topic_ids = [item["topic_id"] for item in selected]
    confidence = max((float(item.get("confidence", 0) or 0) for item in selected), default=0.0)
    if confidence < 0.55:
        topic_ids = []
        confidence = 0.0
    validate_topic_ids(topic_ids)
    subject = subject_for_topic(topic_ids[0]) if topic_ids else "Unmapped — automatic classification"
    paper_code = str(document.get("paper_code") or "").upper().strip()
    paper_code = re.sub(r"[^A-Z0-9]+", "-", paper_code).strip("-")
    paper_code = re.sub(r"^GS-?(\\d+)$", r"GS-\\1", paper_code)
    context = {
        "classifier": "deterministic_keyword_fallback",
        "classifier_version": "pyq-keyword-crosswalk-v1",
        "confidence": confidence,
        "matched_terms": list(dict.fromkeys(
            term for item in selected for term in item.get("matched_terms", [])
        ))[:20],
        "rationale": "Mapped from explicit syllabus keyword matches; no candidate tagging required."
                     if topic_ids else "No sufficiently strong taxonomy match; retained as automatically unmapped.",
        "fallback_reason": reason,
        "exam_id": document["exam_id"], "cycle_year": document["cycle_year"],
        "stage": document["stage"], "paper_code": paper_code or None,
        "review_required": True,
    }
    connection.execute(
        """UPDATE pyq_questions SET topic_ids_json=?,tagging_status=?,subject=?,
           classification_confidence=?,classification_status=?,classification_context_json=?
           WHERE id=? AND document_id=? AND review_source='pdf_extraction'
             AND review_status='pending_review'""",
        (json.dumps(topic_ids), "auto_classified" if topic_ids else "unmapped",
         subject, confidence, "rule_based_auto_classified" if topic_ids else "auto_unmapped",
         json.dumps(context), row["id"], document["id"]),
    )
    return bool(topic_ids)


async def classify_document_questions_with_ai(database_path: str, document_id: int,
                                               user_id: int, limit: int = 100) -> dict[str, Any]:
    """Classify pending extracted questions using only configured free/local providers."""
    with sqlite3.connect(database_path) as connection:
        connection.row_factory = sqlite3.Row
        document = connection.execute(
            "SELECT id,exam_id,cycle_year,stage,paper_code,created_by_user_id FROM resource_documents WHERE id=?",
            (document_id,),
        ).fetchone()
        if not document or document["created_by_user_id"] not in (None, user_id):
            raise LookupError("Paper record not found")
        rows = connection.execute(
            """SELECT id,question_number,question_text,extraction_confidence
               FROM pyq_questions
               WHERE document_id=? AND review_source='pdf_extraction'
                 AND review_status='pending_review'
                 AND COALESCE(classification_status,'') NOT IN
                   ('user_confirmed','ai_auto_classified','rule_based_auto_classified','auto_unmapped')
               ORDER BY question_number LIMIT ?""",
            (document_id, limit),
        ).fetchall()
    if not rows:
        return {"document_id": document_id, "processed": 0, "ai_classified": 0,
                "fallback_kept": 0, "status": "nothing_to_classify"}

    topics = _topic_catalog(document["exam_id"])
    by_id = {item["topic_id"]: item for item in topics}
    ai_classified = fallback_classified = fallback = processed = 0
    failures: list[str] = []
    instructions = (
        "You are the PrepCompass PYQ syllabus classifier. Classify each question using only "
        "the supplied exam context and topic catalogue. Choose up to 3 most specific topic IDs. "
        "Never invent a topic ID. If the evidence is insufficient, return an empty topic_ids list "
        "and confidence below 0.55. Distinguish question subject from paper code. Difficulty must "
        "be easy, moderate, difficult, or unknown. Return JSON: "
        "{\"classifications\":[{\"question_id\":integer,\"topic_ids\":[string],"
        "\"confidence\":number,\"difficulty\":string,\"rationale\":string}]}. "
        "Do not rewrite the question or answer it."
    )
    for start in range(0, len(rows), 12):
        batch = rows[start:start + 12]
        input_data = {
            "exam_id": document["exam_id"], "cycle_year": document["cycle_year"],
            "stage": document["stage"], "paper_code": document["paper_code"],
            "topic_catalogue": topics,
            "questions": [{"question_id": row["id"], "question_number": row["question_number"],
                           "text": row["question_text"][:2400]} for row in batch],
        }
        try:
            response = await generate_json(instructions=instructions, input_data=input_data, max_output_tokens=3000)
            data = response.get("data", {})
            candidates = data.get("classifications", [])
            if not isinstance(candidates, list):
                raise ValueError("AI classifier returned an invalid classifications list")
            candidate_by_id = {int(item["question_id"]): item for item in candidates
                               if isinstance(item, dict) and str(item.get("question_id", "")).isdigit()}
            with sqlite3.connect(database_path) as connection:
                for row in batch:
                    candidate = candidate_by_id.get(row["id"])
                    if not candidate:
                        fallback += 1
                        fallback_mapped = _apply_deterministic_fallback(
                            connection, row, document, set(by_id),
                            reason="ai_response_omitted_question"
                        )
                        processed += 1
                        fallback_classified += bool(fallback_mapped)
                        continue
                    raw_ids = candidate.get("topic_ids", [])
                    if not isinstance(raw_ids, list):
                        raw_ids = []
                    topic_ids = []
                    for topic_id in raw_ids[:3]:
                        if isinstance(topic_id, str) and topic_id in by_id and topic_id not in topic_ids:
                            topic_ids.append(topic_id)
                    confidence = candidate.get("confidence", 0)
                    try:
                        confidence = max(0.0, min(1.0, float(confidence)))
                    except (TypeError, ValueError):
                        confidence = 0.0
                    if confidence < 0.55 or not topic_ids:
                        fallback += 1
                        fallback_mapped = _apply_deterministic_fallback(
                            connection, row, document, set(by_id),
                            reason="ai_low_confidence_or_no_topic"
                        )
                        processed += 1
                        fallback_classified += bool(fallback_mapped)
                        continue
                    validate_topic_ids(topic_ids)
                    subject = subject_for_topic(topic_ids[0]) if topic_ids else "Needs classification"
                    difficulty = str(candidate.get("difficulty", "unknown")).lower()
                    if difficulty not in {"easy", "moderate", "difficult"}:
                        difficulty = "unclassified"
                    context = {
                        "classifier": "free_local_ai", "provider": response.get("provider"),
                        "model": response.get("model"), "confidence": confidence,
                        "rationale": str(candidate.get("rationale", ""))[:500],
                        "exam_id": document["exam_id"], "cycle_year": document["cycle_year"],
                        "stage": document["stage"], "paper_code": document["paper_code"],
                        "review_required": False,
                    }
                    connection.execute(
                        """UPDATE pyq_questions SET topic_ids_json=?,tagging_status=?,
                           subject=?,classification_confidence=?,classification_status=?,
                           classification_context_json=?,difficulty_level=CASE WHEN ?='unclassified'
                           THEN difficulty_level ELSE ? END
                           WHERE id=? AND document_id=? AND review_status='pending_review'""",
                        (json.dumps(topic_ids), "auto_classified" if topic_ids else "unmapped",
                         subject, confidence, "ai_auto_classified" if topic_ids else "ai_needs_review",
                         json.dumps(context), difficulty, difficulty, row["id"], document_id),
                    )
                    processed += 1
                    ai_classified += bool(topic_ids)
                    if not topic_ids:
                        fallback += 1
        except (AIProviderNotConfigured, AIProviderError, ValueError, KeyError, TypeError) as exc:
            failures.append(type(exc).__name__)
            with sqlite3.connect(database_path) as connection:
                for row in batch:
                    fallback += 1
                    fallback_mapped = _apply_deterministic_fallback(
                        connection, row, document, set(by_id),
                        reason=type(exc).__name__
                    )
                    processed += 1
                    fallback_classified += bool(fallback_mapped)
    return {
        "document_id": document_id, "processed": processed,
        "ai_classified": ai_classified, "fallback_classified": fallback_classified,
        "automatically_classified": ai_classified + fallback_classified,
        "fallback_kept": fallback, "provider_failures": failures,
        "status": "completed" if ai_classified + fallback_classified else "deterministic_fallback",
        "notice": "Topic classification is automatic. Low-confidence records remain flagged for quality review; paper identity, extracted text, answer keys and storage rights are separate checks.",
    }

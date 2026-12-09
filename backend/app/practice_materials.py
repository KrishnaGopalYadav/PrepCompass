"""Evidence-grounded original practice questions, kept separate from PYQs.

A question set is generated only from independent, citable knowledge-index evidence.
Question sets are user-scoped because the knowledge index is user-scoped.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from app import db
from app.ai_provider import AIProviderError, AIProviderNotConfigured, generate_json
from app.knowledge_rag import retrieve_knowledge

ALLOWED_SHARED_SOURCES = {
    "official_source_material", "syllabus", "current_affairs", "official_exam_notice",
}
SUPPORTED_EXAMS = {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}


def ensure_practice_material_schema(database_path: str) -> None:
    with db.connect(database_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS generated_practice_sets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            title TEXT NOT NULL,
            questions_json TEXT NOT NULL,
            citations_json TEXT NOT NULL,
            source_fingerprint TEXT NOT NULL,
            confidence REAL NOT NULL,
            provider TEXT,
            model TEXT,
            generated_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(user_id, exam_id, topic_id)
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS practice_generation_state (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            status TEXT NOT NULL,
            source_fingerprint TEXT NOT NULL DEFAULT '',
            last_attempt_at TEXT NOT NULL,
            last_error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(user_id, exam_id, topic_id)
        )""")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_practice_sets_user_exam ON generated_practice_sets(user_id,exam_id,topic_id)"
        )
        connection.execute("""CREATE TABLE IF NOT EXISTS generated_practice_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            practice_set_id INTEGER NOT NULL REFERENCES generated_practice_sets(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            percentage REAL NOT NULL,
            answers_json TEXT NOT NULL,
            results_json TEXT NOT NULL,
            submitted_at TEXT NOT NULL
        )""")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_practice_attempts_user ON generated_practice_attempts(user_id,submitted_at)"
        )
        connection.commit()


def _fingerprint(evidence: list[dict[str, Any]]) -> str:
    value = "\n".join(
        f"{item.get('id')}|{item.get('source_url')}|{item.get('text_content', '')}"
        for item in evidence
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _citation_records(evidence: list[dict[str, Any]], selected_ids: set[int]) -> list[dict[str, Any]]:
    return [{
        "chunk_id": int(item["id"]),
        "source_type": item.get("source_type"),
        "title": item.get("title"),
        "publisher": item.get("source_label"),
        "url": item.get("source_url"),
        "page_number": item.get("page_number"),
        "locator": item.get("section_locator"),
        "excerpt": str(item.get("text_content", ""))[:600],
    } for item in evidence if int(item["id"]) in selected_ids]


def list_generated_practice_sets(database_path: str, user_id: int,
                                 exam_id: str | None = None,
                                 topic_id: str | None = None,
                                 limit: int = 100) -> dict[str, Any]:
    ensure_practice_material_schema(database_path)
    query = "SELECT * FROM generated_practice_sets WHERE user_id=?"
    params: list[Any] = [user_id]
    if exam_id:
        query += " AND exam_id=?"
        params.append(exam_id)
    if topic_id:
        query += " AND topic_id=?"
        params.append(topic_id)
    query += " ORDER BY exam_id,topic_id LIMIT ?"
    params.append(max(1, min(200, int(limit))))
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        items = []
        for row in connection.execute(query, params).fetchall():
            item = dict(row)
            item["questions"] = json.loads(item.pop("questions_json") or "[]")
            for question in item["questions"]:
                question.pop("correct_option", None)
            item["citations"] = json.loads(item.pop("citations_json") or "[]")
            items.append(item)
    return {"items": items, "count": len(items),
            "notice": "Original AI-generated practice questions, not official PYQs. Every question carries evidence citations; verify the active exam-cycle pattern."}


async def generate_topic_practice_sets(database_path: str, user_id: int,
                                       exam_ids: list[str] | None = None,
                                       batch_size: int = 4) -> dict[str, Any]:
    """Generate five-question topic sets from independent, citable evidence."""
    ensure_practice_material_schema(database_path)
    from app.base_materials import list_base_materials

    allowed = set(exam_ids or SUPPORTED_EXAMS) & SUPPORTED_EXAMS
    catalogue = list_base_materials(limit=200)
    candidates = [
        (exam_id, pack) for pack in catalogue.get("items", [])
        for exam_id in pack.get("exam_ids", []) if exam_id in allowed
    ]
    processed = generated = insufficient = skipped = provider_failures = 0
    errors: list[str] = []
    for exam_id, pack in candidates:
        if processed >= max(1, min(12, int(batch_size))):
            break
        topic_id = str(pack.get("topic_id", ""))
        if not topic_id:
            continue
        query = " ".join([
            str(pack.get("title", "")), str(pack.get("domain", "")),
            " ".join(pack.get("learning_objectives", [])[:8]),
            " ".join(step.get("title", "") for step in pack.get("study_sequence", [])[:5]),
        ])
        evidence = retrieve_knowledge(
            database_path, user_id, query, exam_id=exam_id,
            topic_ids=[topic_id], limit=12,
        )
        evidence = [
            item for item in evidence
            if item.get("source_type") in ALLOWED_SHARED_SOURCES
            and item.get("source_url") and item.get("text_content")
        ]
        urls = {item.get("source_url") for item in evidence}
        total_chars = sum(len(str(item.get("text_content", ""))) for item in evidence)
        fingerprint = _fingerprint(evidence)
        with db.connect(database_path) as connection:
            previous = connection.execute("""SELECT status,source_fingerprint
                FROM practice_generation_state
                WHERE user_id=? AND exam_id=? AND topic_id=?""",
                (user_id, exam_id, topic_id)).fetchone()
        if previous and previous[0] in {"generated", "insufficient_evidence"} and previous[1] == fingerprint:
            skipped += 1
            continue
        attempted_at = datetime.now(timezone.utc).isoformat()
        if previous and previous[1] != fingerprint:
            with db.connect(database_path) as connection:
                connection.execute(
                    "DELETE FROM generated_practice_sets WHERE user_id=? AND exam_id=? AND topic_id=?",
                    (user_id, exam_id, topic_id),
                )
        if len(urls) < 2 or total_chars < 900:
            with db.connect(database_path) as connection:
                connection.execute("""INSERT INTO practice_generation_state(
                    user_id,exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                    VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(user_id,exam_id,topic_id) DO UPDATE SET
                    status=excluded.status,source_fingerprint=excluded.source_fingerprint,
                    last_attempt_at=excluded.last_attempt_at,last_error=excluded.last_error""",
                    (user_id, exam_id, topic_id, "insufficient_evidence", fingerprint,
                     attempted_at, "Fewer than two independent sources or less than 900 evidence characters"))
            insufficient += 1
            processed += 1
            continue
        source_payload = [{
            "chunk_id": int(item["id"]), "title": item.get("title"),
            "publisher": item.get("source_label"), "url": item.get("source_url"),
            "page_number": item.get("page_number"),
            "locator": item.get("section_locator"),
            "excerpt": str(item.get("text_content", ""))[:1600],
        } for item in evidence]
        instructions = (
            "Create five rigorous original civil-services MCQs using ONLY the supplied source excerpts. "
            "Do not add facts from memory or infer unsupported dates, statistics, legal provisions or examples. "
            "Questions must test different learning objectives and avoid ambiguous wording. "
            "Each must have exactly four plausible options, one defensible correct_option (zero-based integer), "
            "a concise evidence-based explanation, difficulty (easy/moderate/difficult), and citation_chunk_ids "
            "containing one or more supplied chunk IDs that directly support the answer. "
            "Do not reproduce past-year questions. Return JSON with questions (array of exactly 5), confidence "
            "(0 to 1), and insufficient_evidence (boolean). If five defensible questions cannot be written, "
            "set insufficient_evidence=true. No answer may rely on uncited knowledge."
        )
        input_data = {
            "exam_id": exam_id, "topic_id": topic_id, "topic_title": pack.get("title"),
            "domain": pack.get("domain"),
            "learning_objectives": pack.get("learning_objectives", []),
            "exam_context": "Practice only; active exam notification controls official pattern.",
            "sources": source_payload,
        }
        try:
            response = await generate_json(
                instructions=instructions, input_data=input_data, max_output_tokens=2600
            )
            data = response.get("data", {})
            raw_questions = data.get("questions", [])
            available = {int(item["id"]) for item in evidence}
            validated: list[dict[str, Any]] = []
            used_citations: set[int] = set()
            if isinstance(raw_questions, list):
                for index, question in enumerate(raw_questions[:5]):
                    if not isinstance(question, dict):
                        continue
                    prompt = str(question.get("prompt", "")).strip()
                    options = question.get("options")
                    correct = question.get("correct_option")
                    explanation = str(question.get("explanation", "")).strip()
                    raw_ids = question.get("citation_chunk_ids", [])
                    citation_ids = list(dict.fromkeys(
                        int(value) for value in raw_ids
                        if str(value).isdigit() and int(value) in available
                    )) if isinstance(raw_ids, list) else []
                    if (len(prompt) < 35 or not isinstance(options, list) or len(options) != 4
                            or any(not isinstance(option, str) or len(option.strip()) < 2 for option in options)
                            or len({option.strip().lower() for option in options}) != 4
                            or not isinstance(correct, int) or isinstance(correct, bool) or not 0 <= correct <= 3
                            or len(explanation) < 25 or not citation_ids):
                        continue
                    validated.append({
                        "id": f"{exam_id}:{topic_id}:{index + 1}",
                        "prompt": prompt, "options": [option.strip() for option in options],
                        "correct_option": correct, "explanation": explanation,
                        "difficulty": question.get("difficulty", "moderate")
                        if question.get("difficulty") in {"easy", "moderate", "difficult"} else "moderate",
                        "question_origin": "PrepCompass original AI practice; not PYQ",
                        "citation_chunk_ids": citation_ids,
                    })
                    used_citations.update(citation_ids)
            citations = _citation_records(evidence, used_citations)
            cited_urls = {item.get("url") for item in citations if item.get("url")}
            try:
                confidence = max(0.0, min(1.0, float(data.get("confidence", 0))))
            except (TypeError, ValueError):
                confidence = 0.0
            if (data.get("insufficient_evidence") or len(validated) != 5
                    or confidence < 0.65 or len(cited_urls) < 2):
                with db.connect(database_path) as connection:
                    connection.execute("""INSERT INTO practice_generation_state(
                        user_id,exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                        VALUES(?,?,?,?,?,?,?)
                        ON CONFLICT(user_id,exam_id,topic_id) DO UPDATE SET
                        status=excluded.status,source_fingerprint=excluded.source_fingerprint,
                        last_attempt_at=excluded.last_attempt_at,last_error=excluded.last_error""",
                        (user_id, exam_id, topic_id, "insufficient_evidence", fingerprint,
                         attempted_at, "AI output did not meet five-question citation and quality gates"))
                insufficient += 1
                processed += 1
                continue
            with db.connect(database_path) as connection:
                connection.execute("""INSERT INTO generated_practice_sets(
                    user_id,exam_id,topic_id,title,questions_json,citations_json,source_fingerprint,
                    confidence,provider,model,generated_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(user_id,exam_id,topic_id) DO UPDATE SET
                    title=excluded.title,questions_json=excluded.questions_json,
                    citations_json=excluded.citations_json,source_fingerprint=excluded.source_fingerprint,
                    confidence=excluded.confidence,provider=excluded.provider,model=excluded.model,
                    generated_at=excluded.generated_at,updated_at=excluded.updated_at""",
                    (user_id, exam_id, topic_id, pack.get("title", topic_id),
                     json.dumps(validated), json.dumps(citations), fingerprint, confidence,
                     response.get("provider"), response.get("model"), attempted_at, attempted_at))
                connection.execute("""INSERT INTO practice_generation_state(
                    user_id,exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                    VALUES(?,?,?,?,?,?, '')
                    ON CONFLICT(user_id,exam_id,topic_id) DO UPDATE SET
                    status=excluded.status,source_fingerprint=excluded.source_fingerprint,
                    last_attempt_at=excluded.last_attempt_at,last_error=''""",
                    (user_id, exam_id, topic_id, "generated", fingerprint, attempted_at))
            generated += 1
            processed += 1
        except (AIProviderNotConfigured, AIProviderError, ValueError, KeyError, TypeError) as exc:
            provider_failures += 1
            processed += 1
            errors.append(f"{type(exc).__name__}:{str(exc)[:180]}")
            with db.connect(database_path) as connection:
                connection.execute("""INSERT INTO practice_generation_state(
                    user_id,exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                    VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(user_id,exam_id,topic_id) DO UPDATE SET
                    status=excluded.status,source_fingerprint=excluded.source_fingerprint,
                    last_attempt_at=excluded.last_attempt_at,last_error=excluded.last_error""",
                    (user_id, exam_id, topic_id, "provider_failed", fingerprint,
                     attempted_at, f"{type(exc).__name__}:{str(exc)[:180]}"))
    return {
        "status": "completed_with_warnings" if provider_failures or insufficient else "completed",
        "topics_processed": processed, "practice_sets_generated": generated,
        "insufficient_evidence": insufficient, "unchanged_topics_skipped": skipped,
        "provider_failures": provider_failures, "errors": errors,
    }


def score_generated_practice_set(database_path: str, user_id: int, practice_set_id: int,
                                 answers: dict[str, int]) -> dict[str, Any]:
    """Score submitted answers without exposing the answer key in the GET route."""
    if not isinstance(answers, dict):
        raise ValueError("Answers must be an object keyed by question id.")
    ensure_practice_material_schema(database_path)
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        row = connection.execute(
            "SELECT id,questions_json FROM generated_practice_sets WHERE id=? AND user_id=?",
            (practice_set_id, user_id),
        ).fetchone()
        if not row:
            raise LookupError("Practice set not found")
        questions = json.loads(row["questions_json"] or "[]")
        known_ids = {question["id"] for question in questions}
        if set(answers) - known_ids:
            raise ValueError("Answer contains an unknown question id")
        correct = 0
        results = []
        for question in questions:
            selected = answers.get(question["id"])
            is_correct = (
                isinstance(selected, int) and not isinstance(selected, bool)
                and selected == question["correct_option"]
            )
            correct += int(is_correct)
            results.append({
                "question_id": question["id"], "correct": is_correct,
                "correct_option": question["correct_option"],
                "explanation": question["explanation"],
                "citation_chunk_ids": question["citation_chunk_ids"],
            })
        total = len(questions)
        percentage = round(correct / total * 100, 1) if total else 0.0
        submitted_at = datetime.now(timezone.utc).isoformat()
        cursor = connection.execute("""INSERT INTO generated_practice_attempts(
            practice_set_id,user_id,score,total,percentage,answers_json,results_json,submitted_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (practice_set_id, user_id, correct, total, percentage,
             json.dumps(answers), json.dumps(results), submitted_at))
        connection.commit()
        return {"attempt_id": cursor.lastrowid, "score": correct, "total": total,
                "percentage": percentage, "results": results}

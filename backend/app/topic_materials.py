"""Source-grounded, automatically generated topic notes.

Notes are generated only when the shared knowledge index contains enough independent,
citable evidence. The generator may decline to write notes rather than fill gaps from
model memory. Only configured free-tier or local AI providers are used.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

from app import db
from app.ai_provider import AIProviderError, AIProviderNotConfigured, generate_json
from app.base_materials import list_base_materials
from app.knowledge_rag import retrieve_knowledge

ALLOWED_SHARED_SOURCES = {
    "official_source_material", "syllabus", "current_affairs", "official_exam_notice",
}


def ensure_topic_material_schema(database_path: str) -> None:
    with db.connect(database_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS topic_study_materials (
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            title TEXT NOT NULL,
            notes_markdown TEXT NOT NULL,
            citations_json TEXT NOT NULL,
            source_fingerprint TEXT NOT NULL,
            confidence REAL NOT NULL,
            provider TEXT,
            model TEXT,
            generated_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(exam_id,topic_id)
        )""")
        connection.execute("""CREATE TABLE IF NOT EXISTS topic_material_generation_state (
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            status TEXT NOT NULL,
            source_fingerprint TEXT NOT NULL DEFAULT '',
            last_attempt_at TEXT NOT NULL,
            last_error TEXT NOT NULL DEFAULT '',
            PRIMARY KEY(exam_id,topic_id)
        )""")
        connection.execute("CREATE INDEX IF NOT EXISTS idx_topic_material_status ON topic_material_generation_state(status,last_attempt_at)")
        connection.commit()


def list_generated_topic_materials(database_path: str, exam_id: str | None = None,
                                   topic_id: str | None = None, limit: int = 200) -> dict[str, Any]:
    ensure_topic_material_schema(database_path)
    query = "SELECT * FROM topic_study_materials WHERE 1=1"
    params: list[Any] = []
    if exam_id:
        query += " AND exam_id=?"
        params.append(exam_id)
    if topic_id:
        query += " AND topic_id=?"
        params.append(topic_id)
    query += " ORDER BY exam_id,topic_id LIMIT ?"
    params.append(max(1,min(500,limit)))
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        items = []
        for row in connection.execute(query,params).fetchall():
            item = dict(row)
            item["citations"] = json.loads(item.pop("citations_json") or "[]")
            items.append(item)
        return {"items":items,"count":len(items)}


def _evidence_fingerprint(evidence: list[dict]) -> str:
    material = "\n".join(
        f"{item.get('id')}|{item.get('source_url')}|{item.get('text_content','')}"
        for item in evidence
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _citation_records(evidence: list[dict], selected_ids: list[int]) -> list[dict]:
    selected = set(selected_ids)
    return [{
        "chunk_id":int(item["id"]),
        "source_type":item.get("source_type"),
        "title":item.get("title"),
        "publisher":item.get("source_label"),
        "url":item.get("source_url"),
        "exam_id":item.get("exam_id"),
        "stage":item.get("stage"),
        "paper_code":item.get("paper_code"),
        "cycle_year":item.get("cycle_year"),
        "page_number":item.get("page_number"),
        "locator":item.get("section_locator"),
        "excerpt":str(item.get("text_content",""))[:700],
    } for item in evidence if int(item["id"]) in selected]


async def generate_topic_materials(database_path: str, user_id: int,
                                   exam_ids: list[str] | None = None,
                                   batch_size: int = 20) -> dict[str, Any]:
    """Generate exam-specific topic notes from independent shared source evidence."""
    ensure_topic_material_schema(database_path)
    catalogue = list_base_materials(limit=200)
    allowed_exams = set(exam_ids or ["upsc_cse","upsc_ifos","uppsc_pcs","uppsc_acf_rfo"])
    candidates = []
    for pack in catalogue.get("items",[]):
        for exam_id in pack.get("exam_ids",[]):
            if exam_id in allowed_exams:
                candidates.append((exam_id,pack))
    processed = generated = insufficient = skipped = provider_failures = 0
    errors = []
    for exam_id,pack in candidates:
        if processed >= max(1,min(100,int(batch_size))):
            break
        topic_id = str(pack.get("topic_id",""))
        if not topic_id:
            continue
        objectives = "; ".join(pack.get("learning_objectives",[])[:8])
        query = " ".join([
            pack.get("title",""),pack.get("domain",""),objectives,
            " ".join(step.get("title","") for step in pack.get("study_sequence",[])[:6]),
        ])
        evidence = retrieve_knowledge(
            database_path,user_id,query,exam_id=exam_id,topic_ids=[topic_id],limit=10
        )
        evidence = [item for item in evidence if item.get("source_type") in ALLOWED_SHARED_SOURCES
                    and item.get("source_url") and item.get("text_content")]
        distinct_urls = {item.get("source_url") for item in evidence}
        total_chars = sum(len(str(item.get("text_content",""))) for item in evidence)
        fingerprint = _evidence_fingerprint(evidence)
        with db.connect(database_path) as connection:
            previous = connection.execute("""SELECT status,source_fingerprint
                FROM topic_material_generation_state WHERE exam_id=? AND topic_id=?""",
                (exam_id,topic_id)).fetchone()
        if previous and previous[0] in {"generated","insufficient_evidence"} and previous[1] == fingerprint:
            skipped += 1
            continue
        # Never keep displaying notes generated from a different evidence snapshot.
        # Remove stale material before attempting regeneration, including provider failures.
        if previous and previous[1] != fingerprint:
            with db.connect(database_path) as connection:
                connection.execute(
                    "DELETE FROM topic_study_materials WHERE exam_id=? AND topic_id=?",
                    (exam_id, topic_id),
                )
        attempted_at = datetime.now(timezone.utc).isoformat()
        if len(distinct_urls) < 2 or total_chars < 900:
            with db.connect(database_path) as connection:
                connection.execute(
                    "DELETE FROM topic_study_materials WHERE exam_id=? AND topic_id=?",
                    (exam_id, topic_id),
                )
                connection.execute("""INSERT INTO topic_material_generation_state(
                    exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                    VALUES(?,?,?,?,?,'Not enough independent source evidence yet')
                    ON CONFLICT(exam_id,topic_id) DO UPDATE SET status=excluded.status,
                    source_fingerprint=excluded.source_fingerprint,last_attempt_at=excluded.last_attempt_at,
                    last_error=excluded.last_error""",
                    (exam_id,topic_id,"insufficient_evidence",fingerprint,attempted_at))
            insufficient += 1
            processed += 1
            continue
        sources = [{
            "chunk_id":int(item["id"]),"source_type":item["source_type"],
            "title":item.get("title"),"publisher":item.get("source_label"),
            "url":item.get("source_url"),"locator":item.get("section_locator"),
            "page_number":item.get("page_number"),
            "excerpt":str(item.get("text_content",""))[:1800],
        } for item in evidence]
        instructions = (
            "You are preparing rigorous civil-services study notes. Use only the supplied evidence; "
            "do not use prior knowledge to add facts, dates, statistics, cases, laws or examples. "
            "Write detailed, clear Markdown with: topic overview, key concepts and mechanisms, "
            "important institutions/laws where evidenced, exam-oriented prelims facts, mains analytical "
            "dimensions, relevant examples, revision summary and evidence gaps. Tailor only to the "
            "specified examination. Put [source: CHUNK_ID] markers beside factual claims. If the "
            "evidence is inadequate for useful notes, set insufficient_evidence=true. Return JSON: "
            "Return a JSON object with keys notes_markdown, citation_chunk_ids, confidence, insufficient_evidence and evidence_gaps."
        )
        input_data = {
            "exam_id":exam_id,"exam_name":exam_id,"topic_id":topic_id,
            "topic_title":pack.get("title"),"domain":pack.get("domain"),
            "learning_objectives":pack.get("learning_objectives",[]),
            "study_sequence":pack.get("study_sequence",[]),
            "sources":sources,
        }
        try:
            response = await generate_json(instructions=instructions,input_data=input_data,max_output_tokens=6500)
            data = response.get("data",{})
            notes = str(data.get("notes_markdown","")).strip()
            raw_ids = data.get("citation_chunk_ids",[])
            available_ids = {int(item["id"]) for item in evidence}
            selected_ids = list(dict.fromkeys(
                int(value) for value in raw_ids
                if str(value).isdigit() and int(value) in available_ids
            ))
            try:
                confidence = max(0.0,min(1.0,float(data.get("confidence",0))))
            except (TypeError,ValueError):
                confidence = 0.0
            insufficient_flag = bool(data.get("insufficient_evidence",False))
            citations = _citation_records(evidence,selected_ids)
            cited_urls = {item["url"] for item in citations if item.get("url")}
            if insufficient_flag or len(notes) < 500 or confidence < 0.60 or len(cited_urls) < 2:
                with db.connect(database_path) as connection:
                    connection.execute(
                        "DELETE FROM topic_study_materials WHERE exam_id=? AND topic_id=?",
                        (exam_id, topic_id),
                    )
                    connection.execute("""INSERT INTO topic_material_generation_state(
                        exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                        VALUES(?,?,?,?,?,'AI output did not meet evidence and quality thresholds')
                        ON CONFLICT(exam_id,topic_id) DO UPDATE SET status=excluded.status,
                        source_fingerprint=excluded.source_fingerprint,last_attempt_at=excluded.last_attempt_at,
                        last_error=excluded.last_error""",
                        (exam_id,topic_id,"insufficient_evidence",fingerprint,attempted_at))
                insufficient += 1
                processed += 1
                continue
            notes = re.sub(r"\[source:\s*(\d+)\]",
                           lambda match: match.group(0) if int(match.group(1)) in set(selected_ids) else "",
                           notes)
            with db.connect(database_path) as connection:
                connection.execute("""INSERT INTO topic_study_materials(
                    exam_id,topic_id,title,notes_markdown,citations_json,source_fingerprint,
                    confidence,provider,model,generated_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(exam_id,topic_id) DO UPDATE SET
                    title=excluded.title,notes_markdown=excluded.notes_markdown,
                    citations_json=excluded.citations_json,source_fingerprint=excluded.source_fingerprint,
                    confidence=excluded.confidence,provider=excluded.provider,model=excluded.model,
                    generated_at=excluded.generated_at,updated_at=excluded.updated_at""",
                    (exam_id,topic_id,pack.get("title",topic_id),notes,json.dumps(citations),
                     fingerprint,confidence,response.get("provider"),response.get("model"),
                     attempted_at,attempted_at))
                connection.execute("""INSERT INTO topic_material_generation_state(
                    exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
                    VALUES(?,?,?,?,?,'')
                    ON CONFLICT(exam_id,topic_id) DO UPDATE SET status=excluded.status,
                    source_fingerprint=excluded.source_fingerprint,last_attempt_at=excluded.last_attempt_at,
                    last_error=''""",
                    (exam_id,topic_id,"generated",fingerprint,attempted_at))
            generated += 1
            processed += 1
        except (AIProviderNotConfigured,AIProviderError,ValueError,KeyError,TypeError) as exc:
            provider_failures += 1
            processed += 1
            errors.append(type(exc).__name__)
    return {"status":"completed_with_warnings" if provider_failures else "completed",
            "topics_processed":processed,"notes_generated":generated,
            "insufficient_evidence":insufficient,"unchanged_topics_skipped":skipped,
            "provider_failures":provider_failures,"errors":errors}

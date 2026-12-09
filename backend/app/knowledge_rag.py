"""Local-first, citation-preserving hybrid knowledge indexing and retrieval.

Only curated syllabus records, approved PYQs and permitted PDF page text are indexed.
Private uploads are indexed only for their owner. Lexical search works independently;
optional semantic vectors are generated locally with Ollama.
"""
import hashlib
import json
import re
from app import db as sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from app.semantic_rag import ensure_semantic_schema, semantic_retrieve

WORD_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._'-]{1,}")
STOP_WORDS = {
    "about", "above", "after", "again", "against", "also", "among", "and", "are",
    "because", "been", "before", "being", "between", "both", "could", "does",
    "during", "each", "from", "have", "into", "its", "more", "most", "other",
    "over", "same", "should", "some", "such", "than", "that", "their", "them",
    "then", "there", "these", "they", "this", "those", "through", "under",
    "very", "was", "were", "what", "when", "where", "which", "while", "with",
    "would", "your", "explain", "discuss", "describe", "analyse", "analyze",
}
CHUNK_SIZE = 1200
CHUNK_OVERLAP = 180
MAX_QUERY_CHARS = 3000


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_knowledge_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge_chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
            source_type TEXT NOT NULL,
            source_key TEXT NOT NULL,
            title TEXT NOT NULL,
            source_label TEXT NOT NULL,
            source_url TEXT NOT NULL DEFAULT '',
            exam_id TEXT,
            stage TEXT,
            paper_code TEXT,
            cycle_year INTEGER,
            topic_ids_json TEXT NOT NULL DEFAULT '[]',
            page_number INTEGER,
            section_locator TEXT NOT NULL DEFAULT '',
            text_content TEXT NOT NULL,
            content_hash TEXT NOT NULL,
            indexed_at TEXT NOT NULL,
            UNIQUE(owner_user_id, source_type, source_key, content_hash)
        )""")
        db.execute("""CREATE INDEX IF NOT EXISTS idx_knowledge_scope
            ON knowledge_chunks(owner_user_id, exam_id, stage, source_type)""")
        db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_knowledge_global_source
            ON knowledge_chunks(source_type,source_key,content_hash)
            WHERE owner_user_id IS NULL""")
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge_index_state (
            owner_user_id INTEGER PRIMARY KEY,
            indexed_at TEXT NOT NULL,
            chunk_count INTEGER NOT NULL,
            source_counts_json TEXT NOT NULL DEFAULT '{}'
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS rag_query_audit (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            query_hash TEXT NOT NULL,
            retrieved_chunk_ids_json TEXT NOT NULL,
            provider TEXT,
            model TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        if not getattr(db, "is_postgres", False):
            db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_chunks_fts USING fts5(
                title, text_content, tokenize='unicode61 remove_diacritics 2'
            )""")
        else:
            db.execute("""CREATE INDEX IF NOT EXISTS idx_knowledge_search_gin ON knowledge_chunks
                USING GIN (to_tsvector('simple', coalesce(title,' ') || ' ' || coalesce(text_content,' ')))""")
        db.commit()
    ensure_semantic_schema(database_path)


def _split_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    normal = re.sub(r"\s+", " ", (text or "")).strip()
    if not normal:
        return []
    if len(normal) <= size:
        return [normal]
    chunks = []
    start = 0
    while start < len(normal):
        end = min(len(normal), start + size)
        if end < len(normal):
            boundary = normal.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        part = normal[start:end].strip()
        if part:
            chunks.append(part)
        if end >= len(normal):
            break
        start = max(start + 1, end - overlap)
    return chunks


def _add_chunks(db: sqlite3.Connection, *, owner_user_id: int | None, source_type: str,
                source_key: str, title: str, source_label: str, source_url: str = "",
                exam_id: str | None = None, stage: str | None = None,
                paper_code: str | None = None, cycle_year: int | None = None,
                topic_ids: list[str] | None = None, page_number: int | None = None,
                section_locator: str = "", text_content: str) -> int:
    added = 0
    for index, part in enumerate(_split_text(text_content)):
        digest = hashlib.sha256(part.encode("utf-8")).hexdigest()
        cur = db.execute("""INSERT OR IGNORE INTO knowledge_chunks(
            owner_user_id,source_type,source_key,title,source_label,source_url,exam_id,stage,
            paper_code,cycle_year,topic_ids_json,page_number,section_locator,text_content,
            content_hash,indexed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (owner_user_id, source_type, f"{source_key}:{index}", title, source_label,
             source_url, exam_id, stage, paper_code, cycle_year,
             json.dumps(topic_ids or []), page_number, section_locator, part, digest, utc_now()))
        if cur.rowcount and not getattr(db, "is_postgres", False):
            chunk_id = cur.lastrowid
            db.execute("INSERT INTO knowledge_chunks_fts(rowid,title,text_content) VALUES(?,?,?)",
                       (chunk_id, title, part))
        # Count the source chunk even when a shared global row already exists.
        added += 1
    return added


def rebuild_knowledge_index(database_path: str, user_id: int) -> dict[str, Any]:
    """Rebuild global curated content plus the requesting user's permitted/private records."""
    with sqlite3.connect(database_path, timeout=30) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        old_ids = [row[0] for row in db.execute(
            "SELECT id FROM knowledge_chunks WHERE owner_user_id=?",
            (user_id,)).fetchall()]
        if old_ids and not getattr(db, "is_postgres", False):
            db.executemany("DELETE FROM knowledge_chunks_fts WHERE rowid=?", [(i,) for i in old_ids])
        db.execute("DELETE FROM knowledge_chunks WHERE owner_user_id=?", (user_id,))
        # Replace generated shared catalog chunks on every rebuild so revised learning paths
        # and source mappings cannot leave stale material in retrieval.
        stale_base = [row[0] for row in db.execute(
            "SELECT id FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='base_material'"
        ).fetchall()]
        if stale_base and not getattr(db, "is_postgres", False):
            db.executemany("DELETE FROM knowledge_chunks_fts WHERE rowid=?", [(item_id,) for item_id in stale_base])
        if stale_base:
            db.execute("DELETE FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='base_material'")

        stale_original = [row[0] for row in db.execute(
            "SELECT id FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='prepcompass_original_material'"
        ).fetchall()]
        if stale_original and not getattr(db, "is_postgres", False):
            db.executemany("DELETE FROM knowledge_chunks_fts WHERE rowid=?", [(item_id,) for item_id in stale_original])
        if stale_original:
            db.execute("DELETE FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='prepcompass_original_material'")

        stale_sources = [row[0] for row in db.execute(
            "SELECT id FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type IN ('official_source_material','official_source_reference','official_pdf_page')"
        ).fetchall()]
        if stale_sources and not getattr(db, "is_postgres", False):
            db.executemany("DELETE FROM knowledge_chunks_fts WHERE rowid=?", [(item_id,) for item_id in stale_sources])
        if stale_sources:
            db.execute("DELETE FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type IN ('official_source_material','official_source_reference','official_pdf_page')")

        stale_papers = [row[0] for row in db.execute(
            "SELECT id FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='pyq_paper_catalog'"
        ).fetchall()]
        if stale_papers and not getattr(db, "is_postgres", False):
            db.executemany("DELETE FROM knowledge_chunks_fts WHERE rowid=?", [(item_id,) for item_id in stale_papers])
        if stale_papers:
            db.execute("DELETE FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='pyq_paper_catalog'")

        # Remove prior global current-affairs chunks so changed mappings never leave stale exam/topic copies.
        stale_ca = [row[0] for row in db.execute("SELECT id FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='current_affairs'").fetchall()]
        if stale_ca:
            if not getattr(db, "is_postgres", False):
                db.executemany("DELETE FROM knowledge_chunks_fts WHERE rowid=?", [(item_id,) for item_id in stale_ca])
            # The shared table must be cleared on both database engines. Previously the
            # PostgreSQL delete was accidentally nested inside the SQLite-only FTS branch,
            # leaving stale current-affairs copies after every index rebuild.
            db.execute("DELETE FROM knowledge_chunks WHERE owner_user_id IS NULL AND source_type='current_affairs'")
        counts: dict[str, int] = {"original_materials": 0, "base_materials": 0, "official_source_materials": 0, "official_source_references": 0, "official_pdf_pages": 0, "pyq_paper_catalog": 0, "syllabus": 0, "study_resources": 0, "approved_pyq": 0, "document_pages": 0, "current_affairs": 0, "exam_notices": 0}

        # The curated base-material catalogue is shared knowledge, not merely UI navigation.
        # Index objectives, study sequence, revision checklist and publisher links so the
        # tutor can retrieve topic-specific guidance before users upload their own documents.
        catalogue_path = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "base_material_catalog.json"
        if catalogue_path.exists():
            try:
                catalogue = json.loads(catalogue_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                catalogue = {}
            source_catalogue = {item.get("id"): item for item in catalogue.get("sources", [])}
            for pack in catalogue.get("topic_packs", []):
                topic_id = str(pack.get("topic_id", "")).strip()
                if not topic_id:
                    continue
                source_ids = list(dict.fromkeys(
                    [*pack.get("resource_ids", []),
                     *(source_id for step in pack.get("study_sequence", [])
                       for source_id in step.get("source_ids", []))]
                ))
                linked_sources = [source_catalogue[source_id] for source_id in source_ids
                                  if source_id in source_catalogue]
                source_lines = [
                    f"{source.get('title', source.get('id', 'Publisher source'))}: "
                    f"{source.get('url', '')} ({source.get('authority', 'authority not specified')})"
                    for source in linked_sources
                ]
                sequence_lines = [
                    f"Step {step.get('step', index + 1)} — {step.get('title', 'Study')}: "
                    f"{step.get('guidance', '')}"
                    for index, step in enumerate(pack.get('study_sequence', []))
                ]
                body_parts = [
                    f"Topic: {pack.get('title', topic_id)}",
                    f"Domain: {pack.get('domain', pack.get('domain_id', ''))}",
                    f"Scope: {pack.get('scope_note', '')}",
                    "Learning objectives: " + "; ".join(pack.get("learning_objectives", [])),
                    "Study sequence: " + " ".join(sequence_lines),
                    "Revision checklist: " + "; ".join(pack.get("checklist", [])),
                    "Practice plan: " + json.dumps(pack.get("practice_plan", {}), ensure_ascii=False),
                    "Recommended source links: " + " | ".join(source_lines),
                ]
                body = "\n".join(part for part in body_parts if part.strip())
                primary_source = linked_sources[0] if linked_sources else {}
                for exam in pack.get("exam_ids", []):
                    counts["base_materials"] += _add_chunks(
                        db, owner_user_id=None, source_type="base_material",
                        source_key=f"base-material:{exam}:{topic_id}",
                        title=f"{pack.get('title', topic_id)} · {pack.get('domain', 'Study material')}",
                        source_label="PrepCompass curated topic learning path · publisher links are authoritative",
                        source_url=primary_source.get("url", ""),
                        exam_id=exam, stage=None, paper_code=None, cycle_year=None,
                        topic_ids=[topic_id], section_locator="Objectives, study sequence and revision plan",
                        text_content=body,
                    )

        # First-party PrepCompass notes are indexed as a separate, provenance-labelled corpus.
        # Their linked publishers are references only; no third-party course content is mirrored.
        original_manifest = Path(__file__).resolve().parents[2] / "data" / "study_materials" / "manifest.json"
        if original_manifest.exists():
            try:
                from app.original_materials import load_original_materials
                original_items = load_original_materials()
            except (OSError, ValueError, json.JSONDecodeError):
                original_items = []
            for material in original_items:
                linked_sources = [source_catalogue[source_id]
                                  for source_id in material.get("source_ids", [])
                                  if source_id in source_catalogue]
                primary_source = linked_sources[0] if linked_sources else {}
                for exam in material.get("exam_ids", []):
                    for stage in material.get("stage", [None]):
                        counts["original_materials"] += _add_chunks(
                            db, owner_user_id=None, source_type="prepcompass_original_material",
                            source_key=f"original-material:{material['id']}:{exam}:{stage or 'all'}",
                            title=material.get("title", material["id"]),
                            source_label="PrepCompass first-party original study note",
                            source_url=primary_source.get("url", ""),
                            exam_id=exam, stage=stage,
                            paper_code=", ".join(material.get("paper_codes", [])),
                            cycle_year=None, topic_ids=material.get("topic_ids", []),
                            section_locator=f"Original file: {material.get('content_path', '')}",
                            text_content=material["content"],
                        )

        # Official-source acquisition stores bounded excerpts and link metadata only.
        # The source URL, publisher, rights basis and automatic topic/exam mappings stay attached.
        try:
            source_rows = db.execute("""SELECT id,source_id,document_url,title,publisher,
                excerpt_text,exam_ids_json,topic_ids_json,classification_confidence,
                classification_status,rights_status,fetched_at,extraction_status,
                content_type,document_kind,content_hash,source_modified_at
                FROM source_ingestion_documents ORDER BY source_id,title""").fetchall()
        except sqlite3.OperationalError:
            source_rows = []
        for row in source_rows:
            exams = json.loads(row["exam_ids_json"] or "[]")
            topics = json.loads(row["topic_ids_json"] or "[]")
            if not exams:
                continue
            # Extracted PDFs are represented by page-level chunks below; do not also
            # emit a misleading link-only reference chunk for the same document.
            if row["extraction_status"] == "extracted_pdf" and row["rights_status"] in {"licensed", "public_domain"}:
                continue
            # Extraction permission and reuse permission are separate. A fetched
            # publisher page marked link_only may be retained as provenance metadata,
            # but its text must not become shared study evidence in the RAG corpus.
            extracted_text = (
                row["extraction_status"] == "extracted_html"
                and bool(row["excerpt_text"].strip())
                and row["rights_status"] in {"licensed", "public_domain"}
            )
            source_type = "official_source_material" if extracted_text else "official_source_reference"
            if extracted_text:
                body = (f"{row['title']}\\nPublisher: {row['publisher']}\\n"
                        f"Source ID: {row['source_id']}\\nExtracted as: {row['document_kind']} "
                        f"({row['content_type']})\\n"
                        f"Classification: {row['classification_status']} "
                        f"(confidence {row['classification_confidence']})\\n"
                        f"Rights: {row['rights_status']}\\nFetched: {row['fetched_at']}\\n"
                        f"Publisher excerpt: {row['excerpt_text']}")
                locator = f"Extracted HTML · {row['document_kind']}"
                label = f"{row['publisher']} · extracted HTML · {row['classification_status']}"
            else:
                body = (f"{row['title']}\\nPublisher: {row['publisher']}\\n"
                        f"Source ID: {row['source_id']}\\nDocument kind: {row['document_kind']}\\n"
                        f"Content type: {row['content_type']}\\nRights: {row['rights_status']}\\n"
                        f"Extraction status: {row['extraction_status']}\\n"
                        "No document text has been extracted; this is a publisher-hosted reference only.")
                locator = f"Publisher reference · {row['document_kind']}"
                label = f"{row['publisher']} · publisher link · no extracted text"
            for exam in exams:
                counts["official_source_materials" if extracted_text else "official_source_references"] += _add_chunks(
                    db, owner_user_id=None, source_type=source_type,
                    source_key=f"source-document:{row['source_id']}:{row['id']}:{exam}",
                    title=row["title"], source_label=label,
                    source_url=row["document_url"], exam_id=exam, stage=None, paper_code=None,
                    cycle_year=None, topic_ids=topics, section_locator=locator,
                    text_content=body)

        # Rights-cleared official PDFs are indexed page by page with source and page provenance.
        try:
            pdf_pages = db.execute("""SELECT p.document_id,p.page_number,p.text_content,p.text_hash,
                d.source_id,d.document_url,d.title,d.publisher,d.exam_ids_json,d.topic_ids_json,
                d.rights_status,d.extraction_status
                FROM source_document_pages p
                JOIN source_ingestion_documents d ON d.id=p.document_id
                WHERE length(trim(p.text_content))>0
                  AND d.extraction_status='extracted_pdf'
                  AND d.rights_status IN ('licensed','public_domain')
                ORDER BY d.source_id,d.id,p.page_number""").fetchall()
        except sqlite3.OperationalError:
            pdf_pages = []
        for row in pdf_pages:
            try:
                exams = json.loads(row["exam_ids_json"] or "[]")
                topics = json.loads(row["topic_ids_json"] or "[]")
            except (TypeError,ValueError):
                exams,topics = [],[]
            for exam in exams:
                counts["official_pdf_pages"] += _add_chunks(
                    db,owner_user_id=None,source_type="official_pdf_page",
                    source_key=f"official-pdf:{row['document_id']}:{row['page_number']}:{exam}:{row['text_hash']}",
                    title=row["title"],source_label=f"{row['publisher']} · rights-cleared PDF · {row['rights_status']}",
                    source_url=row["document_url"],exam_id=exam,stage=None,paper_code=None,
                    cycle_year=None,topic_ids=topics,page_number=row["page_number"],
                    section_locator=f"Page {row['page_number']}",text_content=row["text_content"])

        for row in db.execute("""SELECT n.node_id,n.exam_id,n.stage,n.paper_code,n.title,n.description,
                    n.source_locator,s.title AS source_title,s.issuing_body,s.document_url,
                    s.cycle_year,s.verification_status
                FROM syllabus_nodes n JOIN syllabus_sources s ON s.source_id=n.source_id
                ORDER BY n.exam_id,n.stage,n.sort_order""").fetchall():
            text = f"{row['title']}\n{row['description']}"
            if row["source_locator"]:
                text += f"\nSource locator: {row['source_locator']}"
            counts["syllabus"] += _add_chunks(
                db, owner_user_id=None, source_type="syllabus",
                source_key=f"syllabus:{row['node_id']}:{row['cycle_year']}",
                title=row["title"], source_label=f"{row['source_title']} · {row['issuing_body']} · {row['verification_status']}",
                source_url=row["document_url"], exam_id=row["exam_id"], stage=row["stage"],
                paper_code=row["paper_code"], cycle_year=row["cycle_year"],
                section_locator=row["source_locator"] or row["paper_code"], text_content=text)


        # Curated resource links are indexed as navigation guidance, not as the full linked publication.
        try:
            resource_rows = db.execute("""SELECT l.node_id,l.topic_id,l.relevance,l.rationale,
                n.exam_id,n.stage,n.paper_code,n.title node_title,
                s.title source_title,s.source_type,s.canonical_url,s.authority_level
                FROM syllabus_node_resource_links l
                JOIN syllabus_nodes n ON n.node_id=l.node_id
                JOIN resource_sources s ON s.source_id=l.source_id AND s.enabled=1
                ORDER BY n.exam_id,n.node_id,s.title""").fetchall()
        except sqlite3.OperationalError:
            resource_rows = []
        for row in resource_rows:
            body = (f"{row['source_title']}\nRecommended for: {row['node_title']}\n"
                    f"Rationale: {row['rationale']}\nRelevance: {row['relevance']}\n"
                    f"Authority: {row['authority_level']}")
            counts["study_resources"] += _add_chunks(
                db, owner_user_id=None, source_type="study_resource",
                source_key=f"study-resource:{row['node_id']}:{row['topic_id']}:{row['source_title']}",
                title=row["source_title"], source_label=f"Curated study resource link · {row['authority_level']}",
                source_url=row["canonical_url"], exam_id=row["exam_id"], stage=row["stage"],
                paper_code=row["paper_code"], cycle_year=None, topic_ids=[row["topic_id"]],
                section_locator=row["node_title"], text_content=body)

        # Official PYQ paper metadata is useful knowledge even when reuse terms require link-only access.
        try:
            paper_rows = db.execute("""SELECT id,title,document_url,publisher,exam_id,stage,
                paper_code,cycle_year,created_by_user_id,rights_status
                FROM resource_documents
                WHERE created_by_user_id IS NULL OR created_by_user_id=?
                ORDER BY exam_id,cycle_year DESC,stage,paper_code""", (user_id,)).fetchall()
        except sqlite3.OperationalError:
            paper_rows = []
        for row in paper_rows:
            owner = row["created_by_user_id"]
            body = (f"{row['title']}\nExam: {row['exam_id']}\nYear: {row['cycle_year']}\n"
                    f"Stage: {row['stage']}\nPaper: {row['paper_code']}\n"
                    f"Publisher: {row['publisher']}\nRights status: {row['rights_status']}\n"
                    "The original paper remains hosted by its publisher; this record stores metadata and a link only.")
            counts["pyq_paper_catalog"] += _add_chunks(
                db, owner_user_id=owner, source_type="pyq_paper_catalog",
                source_key=f"pyq-paper:{row['id']}", title=row["title"],
                source_label=f"{row['publisher']} · official paper metadata · {row['rights_status']}",
                source_url=row["document_url"], exam_id=row["exam_id"], stage=row["stage"],
                paper_code=row["paper_code"], cycle_year=row["cycle_year"],
                section_locator="Publisher-hosted question paper", text_content=body)

        for row in db.execute("""SELECT q.id,q.question_number,q.question_text,q.options_json,
                    q.topic_ids_json,q.page_number,d.id AS document_id,d.title,d.document_url,
                    d.publisher,d.exam_id,d.stage,d.paper_code,d.cycle_year,d.created_by_user_id
                FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
                WHERE q.review_status='approved'
                  AND (d.created_by_user_id=? OR
                       (d.created_by_user_id IS NULL AND d.rights_status IN ('licensed','public_domain')))
                ORDER BY d.exam_id,d.cycle_year DESC,q.id""", (user_id,)).fetchall():
            owner = row["created_by_user_id"]
            text = f"Question {row['question_number']}: {row['question_text']}"
            try:
                options = json.loads(row["options_json"] or "[]")
            except ValueError:
                options = []
            if options:
                text += "\nOptions: " + " | ".join(str(x) for x in options)
            counts["approved_pyq"] += _add_chunks(
                db, owner_user_id=owner, source_type="approved_pyq",
                source_key=f"pyq:{row['id']}", title=f"{row['title']} · Q{row['question_number']}",
                source_label=f"{row['publisher']} · {row['cycle_year']} · {row['paper_code']} · human-approved PYQ",
                source_url=row["document_url"], exam_id=row["exam_id"], stage=row["stage"],
                paper_code=row["paper_code"], cycle_year=row["cycle_year"],
                topic_ids=json.loads(row["topic_ids_json"] or "[]"),
                page_number=row["page_number"], section_locator=f"Question {row['question_number']}",
                text_content=text)

        for row in db.execute("""SELECT p.document_id,p.page_number,p.text_content,p.text_hash,
                    d.title,d.document_url,d.publisher,d.exam_id,d.stage,d.paper_code,d.cycle_year,
                    d.created_by_user_id,d.rights_status
                FROM document_pages p JOIN resource_documents d ON d.id=p.document_id
                WHERE length(trim(p.text_content))>0
                  AND (d.created_by_user_id=? OR
                       (d.created_by_user_id IS NULL AND d.rights_status IN ('licensed','public_domain')))
                ORDER BY d.id,p.page_number""", (user_id,)).fetchall():
            counts["document_pages"] += _add_chunks(
                db, owner_user_id=row["created_by_user_id"], source_type="document_page",
                source_key=f"page:{row['document_id']}:{row['page_number']}:{row['text_hash']}",
                title=row["title"],
                source_label=f"{row['publisher']} · {row['cycle_year']} · {row['paper_code']} · uploaded PDF",
                source_url=row["document_url"], exam_id=row["exam_id"], stage=row["stage"],
                paper_code=row["paper_code"], cycle_year=row["cycle_year"],
                page_number=row["page_number"], section_locator=f"Page {row['page_number']}",
                text_content=row["text_content"])


        # Approved current-affairs source summaries become citable knowledge chunks.
        try:
            ca_rows=db.execute("""SELECT i.id,i.title,i.summary,i.canonical_url,i.published_at,i.exam_ids_json,i.topic_ids_json,s.name source_name,s.publisher,s.trust_tier FROM current_affairs_items i JOIN current_affairs_sources s ON s.id=i.source_id WHERE i.review_status='approved'""").fetchall()
        except sqlite3.OperationalError:
            ca_rows=[]
        for row in ca_rows:
            exams=json.loads(row["exam_ids_json"] or "[]"); topics=json.loads(row["topic_ids_json"] or "[]")
            for exam in exams:
                body=f"{row['title']}\n{row['summary']}\nPublisher: {row['publisher']}\nPublished: {row['published_at'] or 'date unavailable'}"
                counts["current_affairs"] += _add_chunks(db,owner_user_id=None,source_type="current_affairs",
                    source_key=f"current-affairs:{row['id']}:{exam}",title=row["title"],
                    source_label=f"{row['source_name']} · {row['trust_tier']} · approved current affairs",
                    source_url=row["canonical_url"],exam_id=exam,stage=None,paper_code=None,cycle_year=None,
                    topic_ids=topics,section_locator=f"Published {row['published_at'] or 'date unavailable'}",text_content=body)


        # Only human-approved official exam notices enter shared retrieval.
        try:
            notices = db.execute("""SELECT id,exam_id,event_type,title,notice_url,
                notification_date,application_start_date,application_deadline,fee_deadline,
                exam_date,syllabus_change,syllabus_change_summary,proposed_topic_changes_json,
                evidence_excerpt,confidence
                FROM exam_intelligence_notices WHERE status='approved' ORDER BY created_at DESC""").fetchall()
        except sqlite3.OperationalError:
            notices = []
        for row in notices:
            facts = [f"{field.replace('_', ' ')}: {row[field]}" for field in
                     ("notification_date","application_start_date","application_deadline","fee_deadline","exam_date")
                     if row[field]]
            try:
                proposed_topics = json.loads(row["proposed_topic_changes_json"] or "[]")
            except (TypeError, ValueError):
                proposed_topics = []
            body = (f"{row['title']}\nExam: {row['exam_id']}\nEvent: {row['event_type']}\n" +
                    "\n".join(facts) + f"\nSyllabus change: {row['syllabus_change_summary']}\n" +
                    f"Proposed topic changes: {json.dumps(proposed_topics, ensure_ascii=False)}\n" +
                    f"Evidence: {row['evidence_excerpt']}")
            counts["exam_notices"] += _add_chunks(
                db, owner_user_id=None, source_type="official_exam_notice",
                source_key=f"exam-notice:{row['id']}", title=row["title"],
                source_label=f"Official exam notice · human approved · confidence {row['confidence']}",
                source_url=row["notice_url"], exam_id=row["exam_id"], stage=None,
                paper_code=None, cycle_year=None, section_locator=row["event_type"],
                text_content=body)

        total = sum(counts.values())
        db.execute("""INSERT INTO knowledge_index_state(owner_user_id,indexed_at,chunk_count,source_counts_json)
            VALUES(?,?,?,?) ON CONFLICT(owner_user_id) DO UPDATE SET
            indexed_at=excluded.indexed_at,chunk_count=excluded.chunk_count,source_counts_json=excluded.source_counts_json""",
            (user_id, utc_now(), total, json.dumps(counts)))
        db.commit()
        return {"indexed_at": utc_now(), "chunk_count": total, "source_counts": counts}


def index_status(database_path: str, user_id: int) -> dict[str, Any]:
    with sqlite3.connect(database_path) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM knowledge_index_state WHERE owner_user_id=?", (user_id,)).fetchone()
        if not row:
            return {"indexed": False, "indexed_at": None, "chunk_count": 0, "source_counts": {}}
        return {"indexed": True, "indexed_at": row["indexed_at"], "chunk_count": row["chunk_count"],
                "source_counts": json.loads(row["source_counts_json"] or "{}")}


def _postgres_retrieval_params(user_id: int, exam_id: str | None, stage: str | None, query: str) -> list[Any]:
    """Return parameters in the same order as placeholders in the PostgreSQL SQL."""
    params: list[Any] = [query, user_id]
    if exam_id:
        params.append(exam_id)
    if stage:
        params.append(stage)
    params.append(query)
    return params


def _query_terms(query: str) -> list[str]:
    terms = [word.lower() for word in WORD_RE.findall(query)]
    return list(dict.fromkeys(word for word in terms if word not in STOP_WORDS and len(word) > 2))[:24]


def retrieve_knowledge(database_path: str, user_id: int, query: str, *, exam_id: str | None = None,
                       stage: str | None = None, topic_ids: list[str] | None = None,
                       limit: int = 6, embedder=None) -> list[dict[str, Any]]:
    terms = _query_terms(query)
    if not terms:
        return []
    match = " OR ".join('"' + term.replace('"', '""') + '"*' for term in terms)
    clauses = ["(k.owner_user_id IS NULL OR k.owner_user_id=?)"]
    params: list[Any] = [match, user_id]
    if exam_id:
        clauses.append("k.exam_id=?"); params.append(exam_id)
    if stage:
        clauses.append("k.stage=?"); params.append(stage)
    where = " AND ".join(clauses)
    with sqlite3.connect(database_path) as db:
        db.row_factory = sqlite3.Row
        try:
            if getattr(db, "is_postgres", False):
                pg_where = " AND ".join(clauses)
                pg_params = _postgres_retrieval_params(user_id, exam_id, stage, query)
                rows = db.execute(f"""SELECT k.*,ts_rank(to_tsvector('simple',coalesce(k.title,' ')||' '||coalesce(k.text_content,' ')),plainto_tsquery('simple',?)) AS rank
                    FROM knowledge_chunks k WHERE {pg_where}
                    AND to_tsvector('simple',coalesce(k.title,' ')||' '||coalesce(k.text_content,' ')) @@ plainto_tsquery('simple',?)
                    ORDER BY rank DESC LIMIT 60""", pg_params).fetchall()
            else:
                rows = db.execute(f"""SELECT k.*,bm25(knowledge_chunks_fts,2.0,1.0) AS rank
                    FROM knowledge_chunks_fts f JOIN knowledge_chunks k ON k.id=f.rowid
                    WHERE knowledge_chunks_fts MATCH ? AND {where}
                    ORDER BY rank LIMIT 60""", params).fetchall()
        except sqlite3.OperationalError:
            return []
    query_set = set(terms)
    results = []
    for row in rows:
        try:
            text_terms = set(_query_terms(row["text_content"]))
            title_terms = set(_query_terms(row["title"]))
            topic_list = json.loads(row["topic_ids_json"] or "[]")
        except (TypeError, ValueError):
            text_terms, title_terms, topic_list = set(), set(), []
        overlap = len(query_set & (text_terms | title_terms))
        if overlap == 0:
            continue
        score = overlap / max(1, len(query_set))
        if topic_ids and set(topic_ids) & set(topic_list):
            score = min(1.0, score + 0.2)
        item = dict(row)
        item.pop("rank", None)
        item["topic_ids"] = topic_list
        item["relevance"] = round(score, 3)
        results.append(item)
    # Merge optional local semantic results with lexical FTS results. If Ollama is
    # unavailable, preserve the lexical result rather than failing the assistant.
    try:
        semantic = semantic_retrieve(database_path, user_id, query, exam_id, stage, limit=20, embedder=embedder)
    except Exception:
        semantic = []
    by_id = {int(item["id"]): item for item in results}
    for item in semantic:
        chunk_id = int(item["id"])
        if chunk_id in by_id:
            lexical = by_id[chunk_id]
            lexical["relevance"] = round(0.55 * lexical["relevance"] + 0.45 * item["relevance"], 3)
            lexical["retrieval_method"] = "hybrid"
        else:
            by_id[chunk_id] = item
    results = list(by_id.values())
    results.sort(key=lambda item: (item["relevance"], item["indexed_at"]), reverse=True)
    return results[:max(1, min(limit, 10))]


def citation_payload(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{
        "chunk_id": item["id"], "source_type": item["source_type"], "title": item["title"],
        "source": item["source_label"], "url": item["source_url"],
        "exam_id": item["exam_id"], "stage": item["stage"], "paper_code": item["paper_code"],
        "cycle_year": item["cycle_year"], "page_number": item["page_number"],
        "locator": item["section_locator"], "excerpt": item["text_content"][:700],
        "relevance": item["relevance"],
        "retrieval_method": item.get("retrieval_method", "lexical"),
    } for item in chunks]

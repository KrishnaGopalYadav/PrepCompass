import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.semantic_rag import ensure_semantic_schema, index_semantic_embeddings, semantic_retrieve, semantic_status


def _db(path):
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        db.execute("""CREATE TABLE knowledge_chunks(
            id INTEGER PRIMARY KEY, owner_user_id INTEGER, source_type TEXT, source_key TEXT,
            title TEXT, source_label TEXT, source_url TEXT, exam_id TEXT, stage TEXT,
            paper_code TEXT, cycle_year INTEGER, topic_ids_json TEXT, page_number INTEGER,
            section_locator TEXT, text_content TEXT, content_hash TEXT, indexed_at TEXT)""")
        db.execute("""INSERT INTO knowledge_chunks VALUES
            (1,NULL,'syllabus','s1','Fundamental Rights','UPSC official','https://upsc.gov.in',
             'upsc_cse','preliminary','GS-I',2026,'[]',NULL,'GS-I','Fundamental Rights protect civil liberties.',
             'hash1','2026-12-02'),
            (2,2,'document_page','p2','Private notes','Private','', 'upsc_cse','mains','GS-II',
             2026,'[]',1,'page 1','Private material about civil liberties','hash2','2026-12-02')""")
        db.execute("CREATE VIRTUAL TABLE knowledge_chunks_fts USING fts5(title,text_content)")
        db.execute("""INSERT INTO knowledge_chunks_fts(rowid,title,text_content)
            SELECT id,title,text_content FROM knowledge_chunks""")
    ensure_semantic_schema(path)


def test_semantic_index_and_retrieval_are_account_scoped(tmp_path):
    path = str(tmp_path / "semantic.db")
    _db(path)

    def fake_embedder(texts):
        return [[1.0, 0.0] if ("rights" in text.lower() or "liberties" in text.lower() or "freedoms" in text.lower()) else [0.0, 1.0]
                for text in texts]

    indexed = index_semantic_embeddings(path, 1, embedder=fake_embedder)
    assert indexed["embedded_now"] == 1
    assert indexed["remaining"] == 0

    owner_one = semantic_retrieve(path, 1, "civil liberties", exam_id="upsc_cse",
                                  stage="preliminary", embedder=fake_embedder)
    owner_two = semantic_retrieve(path, 2, "civil liberties", exam_id="upsc_cse",
                                  stage="preliminary", embedder=fake_embedder)
    assert [row["id"] for row in owner_one] == [1]
    assert [row["id"] for row in owner_two] == [1]
    assert owner_one[0]["retrieval_method"] == "semantic"
    assert semantic_status(path, 1)["coverage_percent"] == 100.0

    from app.knowledge_rag import retrieve_knowledge
    hybrid = retrieve_knowledge(path, 1, "personal freedoms", exam_id="upsc_cse",
                                stage="preliminary", embedder=fake_embedder)
    assert [row["id"] for row in hybrid] == [1]
    assert hybrid[0]["retrieval_method"] == "semantic"


def test_semantic_index_is_idempotent(tmp_path):
    path = str(tmp_path / "semantic.db")
    _db(path)
    calls = []
    def fake_embedder(texts):
        calls.append(len(texts))
        return [[1.0, 0.0] for _ in texts]
    first = index_semantic_embeddings(path, 1, embedder=fake_embedder)
    second = index_semantic_embeddings(path, 1, embedder=fake_embedder)
    assert first["embedded_now"] == 1
    assert second["embedded_now"] == 0
    assert calls == [1]

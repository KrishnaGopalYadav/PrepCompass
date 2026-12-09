import sqlite3
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main
from app.knowledge_rag import ensure_knowledge_schema, rebuild_knowledge_index, retrieve_knowledge
from app.source_acquisition import ensure_source_acquisition_schema
from app.source_document_pipeline import ensure_source_pdf_schema


def test_index_is_idempotent_and_private_pages_are_isolated(tmp_path):
    path = str(tmp_path / "knowledge.db")
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE users(id INTEGER PRIMARY KEY);
            INSERT INTO users(id) VALUES(1),(2);
            CREATE TABLE syllabus_sources(
                source_id TEXT PRIMARY KEY, title TEXT, issuing_body TEXT,
                document_url TEXT, cycle_year INTEGER, verification_status TEXT
            );
            CREATE TABLE syllabus_nodes(
                node_id TEXT PRIMARY KEY, exam_id TEXT, stage TEXT, paper_code TEXT,
                title TEXT, description TEXT, source_locator TEXT, source_id TEXT,
                sort_order INTEGER
            );
            CREATE TABLE resource_documents(
                id INTEGER PRIMARY KEY, title TEXT, document_url TEXT, publisher TEXT,
                exam_id TEXT, stage TEXT, paper_code TEXT, cycle_year INTEGER,
                created_by_user_id INTEGER, rights_status TEXT
            );
            CREATE TABLE pyq_questions(
                id INTEGER PRIMARY KEY, question_number TEXT, question_text TEXT,
                options_json TEXT, topic_ids_json TEXT, page_number INTEGER,
                document_id INTEGER, review_status TEXT
            );
            CREATE TABLE document_pages(
                document_id INTEGER, page_number INTEGER, text_content TEXT, text_hash TEXT
            );
            CREATE TABLE resource_sources(
                source_id TEXT PRIMARY KEY,title TEXT,source_type TEXT,canonical_url TEXT,
                authority_level TEXT,enabled INTEGER DEFAULT 1
            );
            CREATE TABLE syllabus_node_resource_links(
                node_id TEXT,topic_id TEXT,relevance TEXT,rationale TEXT,source_id TEXT,updated_at TEXT
            );
            CREATE TABLE exam_intelligence_notices(
                id INTEGER, exam_id TEXT, event_type TEXT, title TEXT, notice_url TEXT,
                notification_date TEXT, application_start_date TEXT, application_deadline TEXT,
                fee_deadline TEXT, exam_date TEXT, syllabus_change INTEGER, syllabus_change_summary TEXT,
                proposed_topic_changes_json TEXT,evidence_excerpt TEXT, confidence REAL, status TEXT, created_at TEXT
            );
            INSERT INTO exam_intelligence_notices VALUES(
                1,'upsc_cse','application_deadline','UPSC CSE 2027 application deadline',
                'https://upsc.gov.in/exam-notification/',NULL,NULL,'2026-12-22',NULL,'2027-05-23',
                0,'','[]','Civil Services Examination 2027 last date 2026-12-22.',0.95,'approved','2026-12-01'
            );
            INSERT INTO syllabus_sources VALUES(
                'official','UPSC CSE syllabus','UPSC','https://upsc.gov.in/syllabus',2026,'official'
            );
            INSERT INTO syllabus_nodes VALUES(
                'polity','upsc_cse','preliminary','GS-I','Fundamental Rights',
                'Fundamental Rights and constitutional provisions of India.',
                'GS-I syllabus section','official',1
            );
            INSERT INTO resource_sources VALUES(
                'indiacode','India Code','government_legal','https://www.indiacode.nic.in/','official',1
            );
            INSERT INTO syllabus_node_resource_links VALUES(
                'polity','gs.polity_governance.constitution','high',
                'Primary statutory and constitutional reference material.','indiacode','2026-12-01'
            );
            INSERT INTO resource_documents VALUES(
                10,'Private notes','https://example.invalid/notes','User upload',
                'upsc_cse','mains','GS-II',2026,1,'user_provided'
            );
            INSERT INTO document_pages VALUES(
                10,1,'The Constitution protects equality before law and fundamental rights.',
                'private-page-hash'
            );
            INSERT INTO resource_documents VALUES(
                11,'Link-only paper','https://upsc.gov.in/paper','UPSC',
                'upsc_cse','preliminary','GS-I',2024,NULL,'link_only'
            );
            INSERT INTO pyq_questions VALUES(
                1,'1','Unlicensed link-only question about parliament.', '[]','[]',NULL,11,'approved'
            );
            INSERT INTO resource_documents VALUES(
                12,'Licensed paper','https://upsc.gov.in/licensed','UPSC',
                'upsc_cse','preliminary','GS-I',2023,NULL,'licensed'
            );
            INSERT INTO pyq_questions VALUES(
                2,'2','Licensed question about constitutional parliament.', '[]','[]',NULL,12,'approved'
            );
        """)
    ensure_knowledge_schema(path)
    ensure_source_acquisition_schema(path)
    ensure_source_pdf_schema(path)
    with sqlite3.connect(path) as db:
        db.execute(
            """INSERT INTO source_ingestion_documents(
                source_id,document_url,title,publisher,page_title,excerpt_text,links_json,
                exam_ids_json,topic_ids_json,classification_confidence,classification_status,
                rights_status,content_hash,fetched_at,http_status,extraction_status,content_type,document_kind)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("indiacode", "https://www.indiacode.nic.in/constitution",
             "Constitution of India", "India Code", "Constitution of India",
             "The Constitution of India guarantees equality before law, fundamental rights, "
             "constitutional remedies and parliamentary government.", "[]",
             '["upsc_cse"]', '["gs.polity_governance.constitution"]', 0.92,
             "auto_classified", "link_only", "source-hash",
             "2026-12-04T00:00:00+00:00", 200, "extracted_html", "text/html", "publisher_page"),
        )
        db.execute(
            """INSERT INTO source_ingestion_documents(
                source_id,document_url,title,publisher,page_title,excerpt_text,links_json,
                exam_ids_json,topic_ids_json,classification_confidence,classification_status,
                rights_status,content_hash,fetched_at,http_status,extraction_status,content_type,document_kind)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("indiacode", "https://www.indiacode.nic.in/constitution-open",
             "Constitution of India — licensed edition", "India Code", "Constitution of India",
             "Licensed source text: equality before law and constitutional remedies.",
             "[]", '["upsc_cse"]', '["gs.polity_governance.constitution"]', 0.96,
             "auto_classified", "licensed", "licensed-source-hash",
             "2026-12-04T00:00:00+00:00", 200, "extracted_html", "text/html", "publisher_page"),
        )
    with sqlite3.connect(path) as db:
        pdf_cursor = db.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            extraction_status,content_type,document_kind,document_hash,page_count)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("indiacode","https://www.indiacode.nic.in/open/constitution.pdf","Open Constitution",
             "India Code","", '["upsc_cse"]','["gs.polity_governance.constitution"]',0.98,
             "auto_classified","licensed","pdf-meta-hash","2026-12-08","extracted_pdf",
             "application/pdf","pdf_reference","pdf-binary-hash",1))
        pdf_id = pdf_cursor.lastrowid
        db.execute("""INSERT INTO source_document_pages(
            document_id,page_number,text_content,text_hash,extraction_method,char_count)
            VALUES(?,?,?,?,?,?)""",
            (pdf_id,1,"Licensed official PDF page: The Constitution establishes fundamental rights, equality before law, constitutional remedies, Parliament and the federal structure.",
             "pdf-page-hash","text",150))
    first = rebuild_knowledge_index(path, 1)
    second = rebuild_knowledge_index(path, 1)
    assert first["chunk_count"] == second["chunk_count"]
    assert second["source_counts"]["base_materials"] > 0
    assert second["source_counts"]["original_materials"] > 0
    original_notes = retrieve_knowledge(
        path, 1, "constitutionalism basic structure doctrine",
        exam_id="upsc_cse", topic_ids=["gs.polity_governance.constitution"],
    )
    assert any(item["source_type"] == "prepcompass_original_material" for item in original_notes)
    assert second["source_counts"]["official_source_materials"] == 1
    assert second["source_counts"]["official_source_references"] == 1
    assert second["source_counts"]["pyq_paper_catalog"] > 0
    assert second["source_counts"]["syllabus"] == 1
    assert second["source_counts"]["study_resources"] == 1
    geology_material = retrieve_knowledge(
        path, 1, "plate tectonics continental drift geodynamics",
        exam_id="upsc_ifos", topic_ids=["ifos.geology.plate_tectonics"],
    )
    assert any(
        item["source_type"] == "base_material"
        and "ifos.geology.plate_tectonics" in item["topic_ids"]
        for item in geology_material
    )
    paper_results = retrieve_knowledge(path, 1, "Link-only paper UPSC CSE preliminary 2024 GS-I")
    assert any(item["source_type"] == "pyq_paper_catalog" for item in paper_results)
    source_results = retrieve_knowledge(path, 1, "India Code publisher reference no extracted text", limit=10)
    link_only_reference = next(
        item for item in source_results if item["source_type"] == "official_source_reference"
    )
    assert link_only_reference["source_url"] == "https://www.indiacode.nic.in/constitution"
    assert "No document text has been extracted" in link_only_reference["text_content"]
    licensed_material = next(
        item for item in source_results
        if item["source_type"] == "official_source_material"
        and item["source_url"] == "https://www.indiacode.nic.in/constitution-open"
    )
    assert "Licensed source text" in licensed_material["text_content"]
    resource_results = retrieve_knowledge(path, 1, "India Code statutory constitutional reference")
    assert any(item["source_type"] == "study_resource" for item in resource_results)
    assert second["source_counts"]["document_pages"] == 1
    assert second["source_counts"]["official_pdf_pages"] >= 1
    pdf_results = retrieve_knowledge(path, 1, "licensed official PDF fundamental rights equality before law")
    assert any(item["source_type"] == "official_pdf_page" and item["page_number"] == 1 for item in pdf_results)
    assert second["source_counts"]["approved_pyq"] == 1
    assert second["source_counts"]["exam_notices"] == 1
    official_notice = retrieve_knowledge(path, 1, "UPSC CSE application deadline 2026")
    assert any(item["source_type"] == "official_exam_notice" for item in official_notice)
    owner_one = retrieve_knowledge(path, 1, "Fundamental Rights Constitution")
    owner_two = retrieve_knowledge(path, 2, "Fundamental Rights Constitution")
    assert any(item["source_type"] == "document_page" for item in owner_one)
    assert not any(item["source_type"] == "document_page" for item in owner_two)
    with sqlite3.connect(path) as db:
        global_count = db.execute(
            "SELECT COUNT(*) FROM knowledge_chunks WHERE owner_user_id IS NULL"
        ).fetchone()[0]
    rebuild_knowledge_index(path, 2)
    with sqlite3.connect(path) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM knowledge_chunks WHERE owner_user_id IS NULL"
        ).fetchone()[0] == global_count


def test_knowledge_api_requires_auth_and_returns_source_extracts(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "api-knowledge.db"))
    main.initialise_database()
    main.ensure_planning_schema(main.DATABASE_PATH)
    main.ensure_syllabus_schema(main.DATABASE_PATH)
    main.seed_syllabus_catalog(main.DATABASE_PATH)
    main.ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    main.ensure_document_pipeline_schema(main.DATABASE_PATH)
    ensure_knowledge_schema(main.DATABASE_PATH)
    client = TestClient(main.app)
    assert client.post("/api/knowledge/index").status_code == 401
    assert client.get("/api/materials/original").status_code == 401
    assert client.post("/api/knowledge/semantic-index", json={}).status_code == 401
    registered = client.post("/api/auth/register", json={
        "email":"rag@example.com","display_name":"RAG Test","password":"safe-password-123"
    })
    assert registered.status_code == 201
    original_materials = client.get("/api/materials/original?exam_id=upsc_cse")
    assert original_materials.status_code == 200
    assert original_materials.json()["count"] > 0
    assert all(item["ownership"] == "first_party_original" for item in original_materials.json()["items"])
    indexed = client.post("/api/knowledge/index")
    assert indexed.status_code == 200
    assert indexed.json()["chunk_count"] > 0

    monkeypatch.setattr(main, "index_semantic_embeddings", lambda path, user_id, batch_size=32: {
        "embedded_now": 1, "semantic_embedded_chunks": 1, "accessible_chunks": 1,
        "remaining": 0, "model": "test-embedding"
    })
    semantic = client.post("/api/knowledge/semantic-index", json={"batch_size": 8})
    assert semantic.status_code == 200
    assert semantic.json()["model"] == "test-embedding"
    assert client.get("/api/knowledge/semantic-status").status_code == 200
    search = client.post("/api/knowledge/search", json={
        "question":"Fundamental Rights Constitution India",
        "exam_id":"upsc_cse","stage":"preliminary"
    })
    assert search.status_code == 200
    assert search.json()["count"] > 0
    assert all(item["chunk_id"] and item["url"] for item in search.json()["items"])

    async def valid_grounded_answer(**kwargs):
        chunk_id = kwargs["input_data"]["sources"][0]["chunk_id"]
        return {"data":{"answer":"The indexed syllabus identifies Fundamental Rights as a constitutional topic.",
                        "citation_chunk_ids":[chunk_id],"insufficient_evidence":False},
                "provider":"groq","model":"openai/gpt-oss-20b","response_id":"test"}
    monkeypatch.setattr(main, "generate_json", valid_grounded_answer)
    grounded = client.post("/api/knowledge/ask", json={
        "question":"Explain Fundamental Rights in the Indian Constitution.",
        "exam_id":"upsc_cse","stage":"preliminary"
    })
    assert grounded.status_code == 200
    assert grounded.json()["answer_mode"] == "grounded_generation"
    assert grounded.json()["provider"] == "groq"
    assert grounded.json()["citations"]

    async def no_provider(**kwargs):
        raise main.AIProviderNotConfigured("No free provider configured")

    monkeypatch.setattr(main, "generate_json", no_provider)
    asked = client.post("/api/knowledge/ask", json={
        "question":"Explain Fundamental Rights in the Indian Constitution.",
        "exam_id":"upsc_cse","stage":"preliminary"
    })
    assert asked.status_code == 200
    payload = asked.json()
    assert payload["status"] == "retrieval_only"
    assert payload["answer_mode"] == "source_extracts"
    assert payload["citations"]
    assert "no unsupported answer" in payload["answer"]

    async def invented_citation(**kwargs):
        return {"data":{"answer":"Unsupported answer","citation_chunk_ids":[999999],"insufficient_evidence":False},
                "provider":"ollama","model":"test-model","response_id":"test"}
    monkeypatch.setattr(main, "generate_json", invented_citation)
    rejected = client.post("/api/knowledge/ask", json={
        "question":"Explain Fundamental Rights in the Indian Constitution.",
        "exam_id":"upsc_cse","stage":"preliminary"
    })
    assert rejected.status_code == 200
    assert rejected.json()["answer_mode"] == "source_extracts"
    assert rejected.json()["answer"] != "Unsupported answer"
    assert all(item["chunk_id"] != 999999 for item in rejected.json()["citations"])


def test_link_only_pdf_reference_is_searchable_but_not_treated_as_study_evidence(tmp_path):
    import sqlite3
    from app.resource_catalog import ensure_resource_schema
    from app.source_acquisition import ensure_source_acquisition_schema
    from app.knowledge_rag import ensure_knowledge_schema, rebuild_knowledge_index, retrieve_knowledge

    path = str(tmp_path / "reference-only-rag.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    from app.syllabus_catalog import ensure_syllabus_schema
    ensure_syllabus_schema(path)
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO users(id) VALUES(1)")
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_confidence,classification_status,rights_status,content_hash,fetched_at,
            extraction_status,content_type,document_kind)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            ("fsi-isfr","https://fsi.nic.in/forest-report.pdf","India State of Forest Report PDF",
             "Forest Survey of India","Annual report PDF", '["upsc_ifos"]', '["ifos.forestry"]',
             0.0,"metadata_only","link_only","pdf-ref-hash","2026-12-08",
             "metadata_only","application/pdf","pdf_reference"))
    from app.stage2_engine import ensure_stage2_schema
    from app.document_pipeline import ensure_document_pipeline_schema
    ensure_stage2_schema(path)
    ensure_document_pipeline_schema(path)
    ensure_knowledge_schema(path)
    indexed = rebuild_knowledge_index(path,1)
    assert indexed["source_counts"]["official_source_references"] == 1
    assert indexed["source_counts"]["official_source_materials"] == 0
    results = retrieve_knowledge(path,1,"India State of Forest Report PDF",exam_id="upsc_ifos")
    reference = next(item for item in results if item["source_type"]=="official_source_reference")
    assert "No document text has been extracted" in reference["text_content"]
    assert reference["source_url"] == "https://fsi.nic.in/forest-report.pdf"


def test_current_affairs_chunks_are_replaced_on_postgres_rebuild(tmp_path, monkeypatch):
    """PostgreSQL has no SQLite FTS table, but stale shared CA chunks must still be removed."""
    from app import db as database
    import app.knowledge_rag as rag_module

    path = str(tmp_path / "postgres-ca-refresh.db")
    with database.connect(path) as connection:
        connection.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO users(id) VALUES(1)")
    from app.resource_catalog import ensure_resource_schema
    from app.stage2_engine import ensure_stage2_schema
    from app.document_pipeline import ensure_document_pipeline_schema
    from app.syllabus_catalog import ensure_syllabus_schema

    # Recreate the shared application schema expected by a full index rebuild.
    ensure_resource_schema(path)
    with database.connect(path) as connection:
        connection.execute("""CREATE TABLE exam_catalog (
            exam_id TEXT PRIMARY KEY, name TEXT NOT NULL, short_name TEXT NOT NULL,
            conducting_body TEXT NOT NULL, description TEXT NOT NULL,
            syllabus_status TEXT NOT NULL DEFAULT 'pending_verification'
        )""")
    ensure_stage2_schema(path)
    ensure_document_pipeline_schema(path)
    ensure_syllabus_schema(path)
    ensure_knowledge_schema(path)
    with database.connect(path) as connection:
        connection.execute(
            """INSERT INTO knowledge_chunks(
                owner_user_id,source_type,source_key,title,source_label,source_url,
                exam_id,topic_ids_json,text_content,content_hash,indexed_at
            ) VALUES(NULL,'current_affairs','current-affairs:old:upsc_cse',
                'Old climate policy update','Official source','https://example.gov.in/old',
                'upsc_cse','[]','Superseded climate policy information',
                'old-current-affairs-hash','2026-12-01T00:00:00+00:00')"""
        )

    real_connect = database.connect

    class PostgreSQLFlaggedConnection:
        """Use SQLite storage while exercising the PostgreSQL-specific rebuild branch."""
        is_postgres = True

        def __init__(self, connection):
            self.connection = connection

        def __getattr__(self, name):
            return getattr(self.connection, name)

        def __enter__(self):
            self.connection.__enter__()
            return self

        def __exit__(self, exc_type, exc, traceback):
            return self.connection.__exit__(exc_type, exc, traceback)

    monkeypatch.setattr(
        rag_module.sqlite3, "connect",
        lambda *args, **kwargs: PostgreSQLFlaggedConnection(real_connect(*args, **kwargs)),
    )
    rebuild_knowledge_index(path, 1)
    with real_connect(path) as connection:
        stale = connection.execute(
            "SELECT COUNT(*) FROM knowledge_chunks WHERE source_type='current_affairs'"
        ).fetchone()[0]
    assert stale == 0

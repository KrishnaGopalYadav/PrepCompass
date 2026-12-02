"""Provenance-aware acquisition, PYQ review and mock assessment services."""
from app import db as sqlite3
from datetime import datetime, timezone


def now_utc():
    return datetime.now(timezone.utc).isoformat()


def ensure_stage2_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS source_checks (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL REFERENCES resource_sources(source_id),
            checked_at TEXT NOT NULL, http_status INTEGER, final_url TEXT, content_type TEXT,
            content_length INTEGER, content_hash TEXT, outcome TEXT NOT NULL, detail TEXT NOT NULL DEFAULT ''
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS resource_documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL REFERENCES resource_sources(source_id),
            exam_id TEXT NOT NULL, cycle_year INTEGER NOT NULL, stage TEXT NOT NULL, paper_code TEXT NOT NULL,
            title TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'en', document_url TEXT NOT NULL,
            publisher TEXT NOT NULL, rights_status TEXT NOT NULL DEFAULT 'link_only',
            verification_status TEXT NOT NULL DEFAULT 'discovered', content_hash TEXT,
            mime_type TEXT, file_size INTEGER, retrieved_at TEXT, created_at TEXT NOT NULL,
            UNIQUE(source_id, exam_id, cycle_year, stage, paper_code, document_url)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS pyq_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER NOT NULL REFERENCES resource_documents(id) ON DELETE CASCADE,
            question_number TEXT NOT NULL, question_text TEXT NOT NULL, options_json TEXT NOT NULL DEFAULT '[]',
            question_type TEXT NOT NULL DEFAULT 'mcq', marks REAL, negative_marks REAL,
            answer_json TEXT, answer_status TEXT NOT NULL DEFAULT 'not_available',
            topic_ids_json TEXT NOT NULL DEFAULT '[]', tagging_status TEXT NOT NULL DEFAULT 'untagged',
            review_status TEXT NOT NULL DEFAULT 'pending_review', record_origin TEXT NOT NULL DEFAULT 'official_paper',
            reviewer_note TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL, reviewed_at TEXT,
            UNIQUE(document_id, question_number)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS mock_tests (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            title TEXT NOT NULL, exam_id TEXT NOT NULL, stage TEXT NOT NULL, mode TEXT NOT NULL DEFAULT 'pyq',
            status TEXT NOT NULL DEFAULT 'draft', duration_minutes INTEGER NOT NULL,
            question_count INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS mock_test_questions (
            test_id INTEGER NOT NULL REFERENCES mock_tests(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES pyq_questions(id), position INTEGER NOT NULL,
            PRIMARY KEY(test_id, question_id), UNIQUE(test_id, position)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS mock_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT, test_id INTEGER NOT NULL REFERENCES mock_tests(id),
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, status TEXT NOT NULL DEFAULT 'in_progress',
            started_at TEXT NOT NULL, submitted_at TEXT, score REAL, correct_count INTEGER, incorrect_count INTEGER,
            unanswered_count INTEGER
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS mock_responses (
            attempt_id INTEGER NOT NULL REFERENCES mock_attempts(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES pyq_questions(id), response_json TEXT NOT NULL DEFAULT 'null',
            is_correct INTEGER, marks_awarded REAL, updated_at TEXT NOT NULL,
            PRIMARY KEY(attempt_id, question_id)
        )""")
        attempt_columns = {row[1] for row in db.execute("PRAGMA table_info(mock_attempts)")}
        if "deadline_at" not in attempt_columns:
            db.execute("ALTER TABLE mock_attempts ADD COLUMN deadline_at TEXT")
        test_columns = {row[1] for row in db.execute("PRAGMA table_info(mock_tests)")}
        if "paper_code" not in test_columns:
            db.execute("ALTER TABLE mock_tests ADD COLUMN paper_code TEXT")
        test_question_columns = {row[1] for row in db.execute("PRAGMA table_info(mock_test_questions)")}
        for name, declaration in {
            "answer_json_snapshot": "TEXT NOT NULL DEFAULT 'null'",
            "answer_status_snapshot": "TEXT NOT NULL DEFAULT 'not_available'",
            "marks_snapshot": "REAL",
            "negative_marks_snapshot": "REAL",
        }.items():
            if name not in test_question_columns:
                db.execute(f"ALTER TABLE mock_test_questions ADD COLUMN {name} {declaration}")
        db.execute("CREATE INDEX IF NOT EXISTS idx_docs_exam_cycle ON resource_documents(exam_id, cycle_year, stage)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_questions_review ON pyq_questions(review_status, document_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_attempt_user ON mock_attempts(user_id, started_at)")
        db.commit()
    # Stage 6 analytics migrations are part of the assessment schema lifecycle.
    from app.assessment_intelligence import ensure_assessment_intelligence_schema
    ensure_assessment_intelligence_schema(database_path)


def coverage_report(database_path: str, user_id: int):
    with sqlite3.connect(database_path) as db:
        db.row_factory = sqlite3.Row
        exams = db.execute("SELECT exam_id, name FROM exam_catalog ORDER BY name").fetchall()
        docs = db.execute("""SELECT exam_id, stage, cycle_year, verification_status, COUNT(*) AS papers
            FROM resource_documents WHERE created_by_user_id IS NULL OR created_by_user_id=?
            GROUP BY exam_id, stage, cycle_year, verification_status
            ORDER BY exam_id, cycle_year DESC, stage""", (user_id,)).fetchall()
        questions = db.execute("""SELECT d.exam_id, d.stage, q.review_status, COUNT(*) AS count
            FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
            WHERE d.created_by_user_id IS NULL OR d.created_by_user_id=?
            GROUP BY d.exam_id, d.stage, q.review_status""", (user_id,)).fetchall()
        tests = db.execute("SELECT COUNT(*) FROM mock_tests WHERE user_id=?", (user_id,)).fetchone()[0]
        attempts = db.execute("SELECT COUNT(*) FROM mock_attempts WHERE user_id=?", (user_id,)).fetchone()[0]
    return {"exams": [dict(x) for x in exams], "papers": [dict(x) for x in docs],
            "questions": [dict(x) for x in questions], "user_mock_tests": tests,
            "user_attempts": attempts,
            "notice": "Coverage counts reflect records entered into PrepCompass, not proof that an authority's full archive has been acquired."}


def source_check_record(database_path, source_id, http_status, final_url, content_type,
                        content_length, content_hash, outcome, detail=""):
    with sqlite3.connect(database_path) as db:
        db.execute("""INSERT INTO source_checks(source_id,checked_at,http_status,final_url,content_type,
            content_length,content_hash,outcome,detail) VALUES(?,?,?,?,?,?,?,?,?)""",
            (source_id, now_utc(), http_status, final_url, content_type, content_length,
             content_hash, outcome, detail[:500]))
        db.commit()


def create_document(database_path, values):
    with sqlite3.connect(database_path) as db:
        cur = db.execute("""INSERT INTO resource_documents(source_id,exam_id,cycle_year,stage,paper_code,
            title,language,document_url,publisher,rights_status,verification_status,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (values["source_id"], values["exam_id"], values["cycle_year"], values["stage"],
             values["paper_code"], values["title"], values["language"], values["document_url"],
             values["publisher"], values["rights_status"], "discovered", now_utc()))
        db.commit()
        return cur.lastrowid


def add_question(database_path, document_id, values):
    with sqlite3.connect(database_path) as db:
        cur = db.execute("""INSERT INTO pyq_questions(document_id,question_number,question_text,options_json,
            question_type,marks,negative_marks,answer_json,answer_status,topic_ids_json,record_origin,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (document_id, values["question_number"], values["question_text"], values["options_json"],
             values["question_type"], values["marks"], values["negative_marks"], values["answer_json"],
             values["answer_status"], values["topic_ids_json"], values["record_origin"], now_utc()))
        db.commit()
        return cur.lastrowid


def create_mock(database_path, user_id, values):
    with sqlite3.connect(database_path) as db:
        questions = db.execute("""SELECT q.id,q.answer_json,q.answer_status,q.marks,q.negative_marks FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
            WHERE q.review_status='approved' AND d.exam_id=? AND d.stage=?
              AND (d.created_by_user_id IS NULL OR d.created_by_user_id=?)
              AND (CAST(? AS TEXT) IS NULL OR d.paper_code=?)
            ORDER BY d.cycle_year DESC, q.id LIMIT ?""",
            (values["exam_id"], values["stage"], user_id, values.get("paper_code"), values.get("paper_code"), values["question_limit"])).fetchall()
        if len(questions) < values["minimum_questions"]:
            raise ValueError("Not enough reviewed questions for the requested test")
        cur = db.execute("""INSERT INTO mock_tests(user_id,title,exam_id,stage,mode,status,duration_minutes,
            question_count,created_at,paper_code) VALUES(?,?,?,?,?,'published',?,?,?,?)""",
            (user_id, values["title"], values["exam_id"], values["stage"], "pyq",
             values["duration_minutes"], len(questions), now_utc(), values.get("paper_code")))
        test_id = cur.lastrowid
        db.executemany("""INSERT INTO mock_test_questions(test_id,question_id,position,answer_json_snapshot,
            answer_status_snapshot,marks_snapshot,negative_marks_snapshot) VALUES(?,?,?,?,?,?,?)""",
                       [(test_id,q[0],i+1,q[1] or "null",q[2],q[3],q[4]) for i,q in enumerate(questions)])
        db.commit()
        return test_id

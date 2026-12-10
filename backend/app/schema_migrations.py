"""Version ledger for idempotent application-schema migrations."""
from datetime import datetime, timezone
from app import db

MIGRATIONS = [
    ("0001_exam_catalog", "Create exam and account catalogue tables"),
    ("0002_content_pipeline", "Create syllabus, source, PYQ and document tables"),
    ("0003_knowledge_and_current_affairs", "Create citation index and current-affairs workflow"),
    ("0004_adaptive_learning", "Create revision, diagnostics and adaptive learning tables"),
    ("0005_assessment_intelligence", "Create PYQ trend and Mains evaluation tables"),
    ("0006_exam_references_and_normalised_tags", "Create official exam references and normalised current-affairs tags"),
    ("0007_postgresql_runtime_and_exam_structure", "Enable PostgreSQL runtime, exam paper structure and source-backed archive ingestion"),
    ("0008_syllabus_pyq_current_affairs_relevance", "Persist explainable current-affairs relevance evidence from versioned syllabi and approved PYQs"),
    ("0009_daily_current_affairs_relevance_refresh", "Track classification timestamps and refresh suggested mappings as approved PYQ evidence grows"),
    ("0010_official_exam_intelligence_and_automation", "Track official examination notices, application deadlines, review status and recurring source refresh"),
    ("0011_automated_pyq_candidate_metadata", "Persist AI-inferred exam, year, stage and paper metadata for scheduled official PDF discovery candidates"),
    ("0012_syllabus_change_proposals", "Persist evidence-backed proposed syllabus topic changes from official examination notices"),
    ("0013_exam_source_registry_identity", "Add an insert-returning compatible identifier to the official exam source registry"),
    ("0014_durable_agent_control_plane", "Add durable agent registry, task ledger, attempts, outbox and inbox"),
]

def apply_schema_migrations(database_path):
    with db.connect(database_path) as connection:
        connection.execute("""CREATE TABLE IF NOT EXISTS schema_migrations(
            version TEXT PRIMARY KEY, applied_at TEXT NOT NULL, description TEXT NOT NULL)""")
        for version, description in MIGRATIONS:
            connection.execute("INSERT OR IGNORE INTO schema_migrations(version,applied_at,description) VALUES(?,?,?)",
                (version, datetime.now(timezone.utc).isoformat(), description))
        rows=connection.execute("SELECT version,applied_at,description FROM schema_migrations ORDER BY version").fetchall()
    return [{"version":r[0],"applied_at":r[1],"description":r[2]} for r in rows]

from app import db


def test_source_ingestion_state_insert_does_not_return_nonexistent_id():
    sql = """
        INSERT INTO source_ingestion_state(source_id, status)
        VALUES (?, ?)
        ON CONFLICT(source_id) DO UPDATE SET status=excluded.status
    """

    translated = db.PgConnection._sql(None, sql)

    assert "RETURNING ID" not in translated.upper()
    assert "ON CONFLICT(source_id)" in translated


def test_id_backed_insert_still_returns_generated_id():
    sql = "INSERT INTO source_ingestion_documents(source_id, document_url) VALUES (?, ?)"

    translated = db.PgConnection._sql(None, sql)

    assert translated.upper().endswith("RETURNING ID")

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


def test_topic_material_generation_state_insert_does_not_return_nonexistent_id():
    sql = """
        INSERT INTO topic_material_generation_state(
            exam_id, topic_id, status, source_fingerprint, last_attempt_at, last_error
        )
        VALUES (?, ?, ?, ?, ?, '')
        ON CONFLICT(exam_id, topic_id) DO UPDATE SET
            status=excluded.status,
            source_fingerprint=excluded.source_fingerprint,
            last_attempt_at=excluded.last_attempt_at,
            last_error=excluded.last_error
    """

    translated = db.PgConnection._sql(None, sql)

    assert "RETURNING ID" not in translated.upper()
    assert "ON CONFLICT(exam_id, topic_id)" in translated

def test_postgres_translates_sqlite_json_array_length_for_text_json_columns():
    sql = "SELECT json_array_length(source_item_ids_json) AS source_count FROM current_affairs_editions"
    translated = db.PgConnection._sql(None, sql)
    assert "jsonb_array_length((source_item_ids_json)::jsonb)" in translated


def test_postgres_compares_text_date_columns_as_dates():
    sql = "SELECT id FROM plan_tasks WHERE date(task_date)<=date('now')"
    translated = db.PgConnection._sql(None, sql)
    assert "CAST((task_date) AS DATE)<=CURRENT_DATE" in translated

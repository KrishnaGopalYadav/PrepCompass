from app import db

def test_database_adapter_preserves_sqlite_test_fallback(tmp_path):
    path=tmp_path/"adapter.db"
    with db.connect(str(path)) as connection:
        connection.execute("CREATE TABLE sample(id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL)")
        cursor=connection.execute("INSERT INTO sample(label) VALUES(?)",("alpha",))
        assert cursor.lastrowid == 1
        connection.row_factory=db.Row
        row=connection.execute("SELECT id,label FROM sample").fetchone()
        assert row["label"] == "alpha"
        assert row[0] == 1

def test_postgres_sql_translation_covers_legacy_sqlite_patterns():
    from app.db import PgConnection
    connection=object.__new__(PgConnection)
    insert=connection._sql("INSERT OR IGNORE INTO users(email) VALUES(?)")
    assert "VALUES(%s)" in insert
    assert "ON CONFLICT DO NOTHING" in insert
    assert insert.endswith("RETURNING id")
    dated=connection._sql("SELECT date(COALESCE(published_at, discovered_at)) FROM current_affairs_items")
    assert "CAST((COALESCE(published_at, discovered_at)) AS DATE)" in dated
    pragma=connection._sql("PRAGMA table_info(users)")
    assert isinstance(pragma,tuple)

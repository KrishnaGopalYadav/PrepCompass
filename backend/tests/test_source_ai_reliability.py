import asyncio
from datetime import datetime, timedelta, timezone

from app import db
from app.resource_catalog import ensure_resource_schema
from app.source_acquisition import ensure_source_acquisition_schema


def test_provider_failures_are_visible_and_retry_quickly(tmp_path, monkeypatch):
    import app.source_acquisition as acquisition
    from app.ai_provider import AIProviderError

    path = str(tmp_path / "provider-retry.db")
    ensure_resource_schema(path)
    ensure_source_acquisition_schema(path)
    excerpt = (
        "The document explains constitutional institutions, public administration, "
        "federal relations, accountability, judicial review and statutory governance. "
    ) * 8
    with db.connect(path) as connection:
        connection.execute(
            """INSERT INTO source_ingestion_documents(
                source_id,document_url,title,publisher,excerpt_text,exam_ids_json,
                classification_confidence,classification_status,rights_status,
                content_hash,fetched_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (
                "indiacode",
                "https://www.indiacode.nic.in/diagnostic-provider-failure",
                "Constitutional governance report",
                "India Code",
                excerpt,
                '["upsc_cse"]',
                0,
                "metadata_only",
                "link_only",
                "provider-failure-test",
                datetime.now(timezone.utc).isoformat(),
            ),
        )

    async def failing_provider(**_kwargs):
        raise AIProviderError(
            "All configured free AI providers failed "
            "(groq:HTTPStatusError, ollama:ReadTimeout). "
            "Check provider availability and free-tier quotas."
        )

    monkeypatch.setattr(acquisition, "generate_json", failing_provider)
    result = asyncio.run(
        acquisition.classify_source_documents_with_ai(path, batch_size=8)
    )

    assert result["provider_failures"] == 1
    assert result["batch_size"] == 4
    assert result["failure_examples"][0]["error"].startswith("AIProviderError:")
    assert "groq:HTTPStatusError" in result["failure_examples"][0]["error"]
    assert "ollama:ReadTimeout" in result["failure_examples"][0]["error"]

    with db.connect(path) as connection:
        row = connection.execute(
            """SELECT classification_attempts,classification_next_attempt_at,last_error
               FROM source_ingestion_documents
               WHERE content_hash='provider-failure-test'"""
        ).fetchone()

    assert row[0] == 1
    assert "groq:HTTPStatusError" in row[2]
    retry_at = datetime.fromisoformat(row[1])
    now = datetime.now(timezone.utc)
    assert now + timedelta(minutes=14) <= retry_at <= now + timedelta(minutes=16)

import asyncio
import json
import sqlite3

import pytest

from app import ai_question_classifier as classifier


def test_free_ai_classifier_persists_validated_topic_ids(tmp_path, monkeypatch):
    path = tmp_path / "questions.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE resource_documents(id INTEGER PRIMARY KEY,exam_id TEXT,cycle_year INTEGER,stage TEXT,paper_code TEXT,created_by_user_id INTEGER)")
        db.execute("""CREATE TABLE pyq_questions(
            id INTEGER PRIMARY KEY,document_id INTEGER,question_number TEXT,question_text TEXT,
            extraction_confidence REAL,review_source TEXT,review_status TEXT,
            classification_status TEXT,topic_ids_json TEXT,tagging_status TEXT,subject TEXT,
            classification_confidence REAL,classification_context_json TEXT,difficulty_level TEXT
        )""")
        db.execute("INSERT INTO resource_documents VALUES(1,'upsc_cse',2026,'preliminary','GS-I',7)")
        db.execute("""INSERT INTO pyq_questions VALUES(
            10,1,'1','Which constitutional provision protects fundamental rights?',0.98,
            'pdf_extraction','pending_review','auto_suggested','[]','untagged','Unclassified',0,'{}','unclassified'
        )""")

    async def fake_generate_json(**kwargs):
        question_id = kwargs["input_data"]["questions"][0]["question_id"]
        return {
            "data": {"classifications": [{
                "question_id": question_id,
                "topic_ids": ["gs.polity_governance.constitution"],
                "confidence": 0.94,
                "difficulty": "moderate",
                "rationale": "The question explicitly concerns constitutional rights."
            }]},
            "provider": "ollama", "model": "qwen2.5:3b"
        }

    monkeypatch.setattr(classifier, "generate_json", fake_generate_json)
    result = asyncio.run(classifier.classify_document_questions_with_ai(str(path), 1, 7))
    assert result["ai_classified"] == 1
    with sqlite3.connect(path) as db:
        row = db.execute("SELECT topic_ids_json,classification_status,subject,difficulty_level FROM pyq_questions WHERE id=10").fetchone()
    assert json.loads(row[0]) == ["gs.polity_governance.constitution"]
    assert row[1] == "ai_auto_classified"
    assert row[3] == "moderate"


def test_ai_classifier_does_not_cross_account_document_scope(tmp_path):
    path = tmp_path / "questions-private.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE resource_documents(id INTEGER PRIMARY KEY,exam_id TEXT,cycle_year INTEGER,stage TEXT,paper_code TEXT,created_by_user_id INTEGER)")
        db.execute("CREATE TABLE pyq_questions(id INTEGER PRIMARY KEY,document_id INTEGER,question_number TEXT,question_text TEXT,extraction_confidence REAL,review_source TEXT,review_status TEXT,classification_status TEXT,topic_ids_json TEXT,tagging_status TEXT,subject TEXT,classification_confidence REAL,classification_context_json TEXT,difficulty_level TEXT)")
        db.execute("INSERT INTO resource_documents VALUES(1,'upsc_cse',2026,'preliminary','GS-I',8)")
    with pytest.raises(LookupError):
        asyncio.run(classifier.classify_document_questions_with_ai(str(path), 1, 7))



def test_ai_provider_failure_uses_automatic_keyword_fallback_without_candidate_tagging(tmp_path, monkeypatch):
    path = tmp_path / "questions-fallback.db"
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE resource_documents(id INTEGER PRIMARY KEY,exam_id TEXT,cycle_year INTEGER,stage TEXT,paper_code TEXT,created_by_user_id INTEGER)")
        db.execute("""CREATE TABLE pyq_questions(
            id INTEGER PRIMARY KEY,document_id INTEGER,question_number TEXT,question_text TEXT,
            extraction_confidence REAL,review_source TEXT,review_status TEXT,
            classification_status TEXT,topic_ids_json TEXT,tagging_status TEXT,subject TEXT,
            classification_confidence REAL,classification_context_json TEXT,difficulty_level TEXT
        )""")
        db.execute("INSERT INTO resource_documents VALUES(1,'upsc_cse',2026,'preliminary','GS-I',7)")
        db.execute("""INSERT INTO pyq_questions VALUES(
            11,1,'2','Which constitutional provision protects fundamental rights?',0.98,
            'pdf_extraction','pending_review','auto_suggested','[]','untagged','Unclassified',0,'{}','unclassified'
        )""")

    async def unavailable(**kwargs):
        raise classifier.AIProviderNotConfigured("No free/local provider configured")

    monkeypatch.setattr(classifier, "generate_json", unavailable)
    result = asyncio.run(classifier.classify_document_questions_with_ai(str(path), 1, 7))
    assert result["processed"] == 1
    assert result["ai_classified"] == 0
    assert result["fallback_classified"] == 1
    with sqlite3.connect(path) as db:
        row = db.execute("""SELECT topic_ids_json,classification_status,classification_context_json
            FROM pyq_questions WHERE id=11""").fetchone()
    assert json.loads(row[0]) == ["gs.polity_governance.constitution"]
    assert row[1] == "rule_based_auto_classified"
    assert json.loads(row[2])["classifier"] == "deterministic_keyword_fallback"

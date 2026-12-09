import asyncio
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
import app.practice_materials as practice


def _setup(path):
    with db.connect(path) as connection:
        connection.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        connection.execute("INSERT INTO users(id) VALUES(1)")
        connection.execute("INSERT INTO users(id) VALUES(2)")
    practice.ensure_practice_material_schema(path)


def _evidence():
    return [
        {"id": 101, "source_type": "official_source_material", "title": "Official report",
         "source_label": "Publisher A", "source_url": "https://a.gov.in/report",
         "text_content": "Authoritative facts and definitions for the selected topic. " * 22,
         "page_number": 4, "section_locator": "Chapter 2"},
        {"id": 102, "source_type": "syllabus", "title": "Official syllabus",
         "source_label": "Exam authority", "source_url": "https://exam.gov.in/syllabus",
         "text_content": "The examination syllabus defines the scope and learning objectives. " * 22,
         "page_number": 2, "section_locator": "Paper I"},
    ]


def _pack(**kwargs):
    return {"items": [{
        "topic_id": "polity.federalism", "exam_ids": ["upsc_cse"],
        "title": "Federalism", "domain": "Polity",
        "learning_objectives": ["Explain legislative and administrative relations"],
        "study_sequence": [],
    }]}


def _questions():
    return [{
        "id": f"test-question-{i}",
        "prompt": f"Which statement about the documented federalism principle is supported by source evidence number {i}?",
        "options": [f"Supported option {i}", f"Alternative A {i}", f"Alternative B {i}", f"Alternative C {i}"],
        "correct_option": 0,
        "explanation": f"The cited evidence directly supports this interpretation for question {i}.",
        "difficulty": "moderate",
        "citation_chunk_ids": [101 if i % 2 else 102],
    } for i in range(1, 6)]


def test_practice_set_requires_independent_sources_and_is_persisted_per_user(tmp_path, monkeypatch):
    path = str(tmp_path / "practice.db")
    _setup(path)
    monkeypatch.setattr(practice, "retrieve_knowledge", lambda *a, **k: _evidence())
    monkeypatch.setattr(practice, "list_base_materials", _pack)

    async def fake_generate_json(**kwargs):
        return {"data": {"questions": _questions(), "confidence": 0.91,
                         "insufficient_evidence": False},
                "provider": "ollama", "model": "test-local"}

    monkeypatch.setattr(practice, "generate_json", fake_generate_json)
    result = asyncio.run(practice.generate_topic_practice_sets(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert result["practice_sets_generated"] == 1
    sets = practice.list_generated_practice_sets(path, 1, exam_id="upsc_cse")
    assert sets["count"] == 1
    assert len(sets["items"][0]["questions"]) == 5
    assert len(sets["items"][0]["citations"]) == 2
    assert sets["items"][0]["provider"] == "ollama"
    assert practice.list_generated_practice_sets(path, 2)["count"] == 0

    unchanged = asyncio.run(practice.generate_topic_practice_sets(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert unchanged["unchanged_topics_skipped"] == 1


def test_practice_set_rejects_unknown_citations_and_incomplete_questions(tmp_path, monkeypatch):
    path = str(tmp_path / "practice-reject.db")
    _setup(path)
    monkeypatch.setattr(practice, "retrieve_knowledge", lambda *a, **k: _evidence())
    monkeypatch.setattr(practice, "list_base_materials", _pack)

    async def invalid_generate(**kwargs):
        questions = _questions()
        questions[0]["citation_chunk_ids"] = [999999]
        questions[1]["options"] = ["duplicate", "duplicate", "third", "fourth"]
        return {"data": {"questions": questions, "confidence": 0.99,
                         "insufficient_evidence": False}}

    monkeypatch.setattr(practice, "generate_json", invalid_generate)
    result = asyncio.run(practice.generate_topic_practice_sets(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert result["practice_sets_generated"] == 0
    assert result["insufficient_evidence"] == 1
    assert practice.list_generated_practice_sets(path, 1)["count"] == 0


def test_practice_generation_does_not_call_ai_with_single_source(tmp_path, monkeypatch):
    path = str(tmp_path / "practice-evidence-gate.db")
    _setup(path)
    monkeypatch.setattr(practice, "retrieve_knowledge", lambda *a, **k: [_evidence()[0]])
    monkeypatch.setattr(practice, "list_base_materials", _pack)

    async def should_not_generate(**kwargs):
        raise AssertionError("AI must not run without independent source evidence")

    monkeypatch.setattr(practice, "generate_json", should_not_generate)
    result = asyncio.run(practice.generate_topic_practice_sets(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert result["practice_sets_generated"] == 0
    assert result["insufficient_evidence"] == 1
    with db.connect(path) as connection:
        state = connection.execute("SELECT status FROM practice_generation_state").fetchone()[0]
    assert state == "insufficient_evidence"


def test_practice_answer_key_is_hidden_until_submission_and_attempt_is_saved(tmp_path):
    path = str(tmp_path / "practice-scoring.db")
    _setup(path)
    questions = _questions()
    with db.connect(path) as connection:
        cursor = connection.execute("""INSERT INTO generated_practice_sets(
            user_id,exam_id,topic_id,title,questions_json,citations_json,source_fingerprint,
            confidence,provider,model,generated_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (1, "upsc_cse", "polity.federalism", "Federalism",
             json.dumps(questions), json.dumps([]), "fingerprint", 0.9,
             "ollama", "test", "2026-12-09", "2026-12-09"))
        set_id = cursor.lastrowid

    public_set = practice.list_generated_practice_sets(path, 1)["items"][0]
    assert all("correct_option" not in question for question in public_set["questions"])

    answers = {question["id"]: question["correct_option"] for question in questions}
    result = practice.score_generated_practice_set(path, 1, set_id, answers)
    assert result["score"] == 5
    assert result["total"] == 5
    assert result["percentage"] == 100.0

    try:
        practice.score_generated_practice_set(path, 2, set_id, answers)
        assert False, "another user's practice set must not be accessible"
    except LookupError:
        pass

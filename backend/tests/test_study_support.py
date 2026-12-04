import json
import sqlite3
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.study_support import build_study_pack, score_practice_test, ensure_study_support_schema, save_test_attempt


def test_every_starter_subject_has_free_resources_and_original_test():
    subjects = ["General Studies", "History", "Geography", "Economy", "Environment",
                "Forestry", "Geology", "Science and Technology", "Ethics", "CSAT", "Current Affairs"]
    for subject in subjects:
        pack = build_study_pack(subject, "Sample topic", ["upsc_cse"], "learn")
        assert pack["study_resources"]
        assert all(item["url"].startswith("https://") for item in pack["study_resources"])
        assert len(pack["practice_test"]["questions"]) >= 3
        assert pack["practice_test"]["question_origin"].startswith("PrepCompass original")


def test_topic_study_pack_is_exam_contextual_and_questions_are_scored():
    pack = build_study_pack("History", "Modern India", ["upsc_cse", "uppsc_pcs"], "practice")
    assert pack["exam_context"] == ["UPSC CSE", "UPPSC PCS"]
    questions = pack["practice_test"]["questions"]
    answers = {q["id"]: q["correct_option"] for q in questions}
    score = score_practice_test(questions, answers)
    assert score["correct"] == len(questions)
    assert score["percentage"] == 100.0
    assert "review every explanation" in pack["study_guidance"]


def test_practice_attempt_is_persisted_per_user_and_task(tmp_path):
    path = str(tmp_path / "study-pack.db")
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE users(id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO users VALUES(1)")
        db.execute("CREATE TABLE plan_tasks(id INTEGER PRIMARY KEY,user_id INTEGER)")
        db.execute("INSERT INTO plan_tasks VALUES(7,1)")
    ensure_study_support_schema(path)
    questions = build_study_pack("Economy", "Inflation", ["upsc_cse"])["practice_test"]["questions"]
    score = score_practice_test(questions, {})
    result = save_test_attempt(path, 1, 7, score, {})
    assert result["attempt_id"] > 0
    with sqlite3.connect(path) as db:
        row = db.execute("SELECT score,total,percentage FROM study_pack_attempts WHERE user_id=1 AND task_id=7").fetchone()
    assert row == (0, 3, 0.0)


def test_invalid_answers_are_not_accepted_by_scorer():
    questions = build_study_pack("CSAT", "Arithmetic", ["upsc_cse"])["practice_test"]["questions"]
    try:
        score_practice_test(questions, None)
        assert False, "expected validation error"
    except ValueError:
        pass

import json
from datetime import date
import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main
from app.planner_engine import ensure_planning_schema
from app.study_support import ensure_study_support_schema


def client_for(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "plan-engine.db"))
    main.initialise_database()
    ensure_planning_schema(main.DATABASE_PATH)
    ensure_study_support_schema(main.DATABASE_PATH)
    return TestClient(main.app)


def register(client, email):
    response = client.post("/api/auth/register", json={
        "email": email, "display_name": "Plan Tester", "password": "secure-password-123"
    })
    assert response.status_code == 201


def configure(client, exam_id="upsc_cse"):
    return client.post("/api/planner/setup", json={
        "preparation_start_date": "2026-12-07", "medium": "English",
        "daily_hours": 2.5, "current_level": "beginner",
        "selected_days": [0, 1, 2, 3, 4, 5], "rest_day": "Sunday",
        "exam_targets": [{"exam_id": exam_id, "attempt_year": 2028, "priority": 1}],
    })


def test_generate_plan_respects_days_capacity_and_labels_provisional(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    register(client, "plan@example.com")
    assert configure(client).status_code == 200

    response = client.post("/api/planner/generate", json={"horizon_days": 14})
    assert response.status_code == 200
    generated = response.json()
    assert generated["scheduled_days"] == 12
    assert generated["planned_minutes"] <= 12 * int(2.5 * 60 * 0.85)
    assert generated["assumptions"]["syllabus_status"] == "provisional"

    plan = client.get("/api/planner/plan").json()
    assert plan["configured"] is True
    assert len(plan["tasks"]) > 0
    assert all(task["syllabus_status"] == "provisional" for task in plan["tasks"])
    assert all(task["task_date"][:10] for task in plan["tasks"])
    assert all(task["estimated_minutes"] <= 127 for task in plan["tasks"])
    first_day = plan["tasks"][0]["task_date"]
    first_day_tasks = [task for task in plan["tasks"] if task["task_date"] == first_day]
    assert len({task["topic_id"] for task in first_day_tasks}) == 1
    assert all(not task["topic_id"].startswith(("forestry-", "geology-")) for task in plan["tasks"])


def test_task_progress_update_and_account_isolation(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    register(client, "first@example.com")
    assert configure(client).status_code == 200
    assert client.post("/api/planner/generate", json={"horizon_days": 7}).status_code == 200
    task = client.get("/api/planner/plan").json()["tasks"][0]

    updated = client.patch(f"/api/planner/tasks/{task['id']}", json={
        "status": "completed", "actual_minutes": 50, "notes": "Reviewed notes and solved PYQs"
    })
    assert updated.status_code == 200
    assert updated.json()["status"] == "completed"

    assert client.post("/api/auth/logout").status_code == 200
    register(client, "second@example.com")
    assert client.get("/api/planner/plan").json() == {
        "configured": False, "has_setup": False, "plan": None, "tasks": []
    }
    forbidden = client.patch(f"/api/planner/tasks/{task['id']}", json={
        "status": "completed", "actual_minutes": 50, "notes": ""
    })
    assert forbidden.status_code == 404


def test_generate_requires_setup_and_valid_horizon(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    register(client, "empty@example.com")
    assert client.post("/api/planner/generate", json={"horizon_days": 28}).status_code == 422
    assert client.post("/api/planner/generate", json={"horizon_days": 100}).status_code == 422


def test_regeneration_versions_plan_without_deleting_old_tasks(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    register(client, "versions@example.com")
    assert configure(client).status_code == 200

    first = client.post("/api/planner/generate", json={"horizon_days": 7}).json()
    first_tasks = client.get("/api/planner/plan").json()["tasks"]
    second = client.post("/api/planner/generate", json={"horizon_days": 14}).json()

    assert second["version"] == first["version"] + 1
    assert second["plan_id"] != first["plan_id"]
    with main.db_connection() as connection:
        old_plan = connection.execute(
            "SELECT status FROM study_plans WHERE id=? AND user_id=?",
            (first["plan_id"], 1),
        ).fetchone()
        old_count = connection.execute(
            "SELECT COUNT(*) FROM plan_tasks WHERE plan_id=?",
            (first["plan_id"],),
        ).fetchone()[0]
    assert old_plan["status"] == "superseded"
    assert old_count == len(first_tasks)
    assert client.get("/api/planner/plan").json()["plan"]["version"] == second["version"]


def test_attempt_target_supports_five_year_lookahead_and_rejects_six(tmp_path, monkeypatch):
    client = client_for(tmp_path, monkeypatch)
    register(client, "five-year@example.com")
    payload = {
        "preparation_start_date": "2026-12-07", "medium": "English",
        "daily_hours": 2.5, "current_level": "beginner",
        "selected_days": [0, 1, 2, 3, 4, 5], "rest_day": "Sunday",
        "exam_targets": [{"exam_id": "upsc_cse", "attempt_year": date.today().year + 5, "priority": 1}],
    }
    accepted = client.post("/api/planner/setup", json=payload)
    assert accepted.status_code == 200
    saved = client.get("/api/planner/setup").json()
    assert saved["exam_targets"][0]["attempt_year"] == date.today().year + 5
    roadmap = client.get("/api/planner/roadmap")
    assert roadmap.status_code == 200
    assert roadmap.json()["configured"] is True
    assert len(roadmap.json()["roadmaps"][0]["years"]) == 6
    assert roadmap.json()["roadmaps"][0]["target_attempt_year"] == date.today().year + 5

    payload["exam_targets"][0]["attempt_year"] = date.today().year + 6
    rejected = client.post("/api/planner/setup", json=payload)
    assert rejected.status_code == 422


def test_multiple_attempts_and_monthly_roadmap_milestones(tmp_path, monkeypatch):
    client=client_for(tmp_path,monkeypatch)
    register(client,"attempts@example.com")
    assert configure(client).status_code==200
    response=client.post("/api/planner/attempts",json={
        "exam_id":"upsc_cse","attempt_year":date.today().year+3,"priority":1,"label":"second attempt"
    })
    assert response.status_code==201
    assert response.json()["attempt_year"]==date.today().year+3
    attempts=client.get("/api/planner/attempts").json()["items"]
    assert len(attempts)==1
    roadmap=client.get("/api/planner/roadmap").json()
    assert roadmap["additional_attempts"][0]["label"]=="second attempt"
    year=roadmap["roadmaps"][0]["years"][0]
    assert len(year["monthly_milestones"])==12
    assert year["annual_milestone"]["preserve_history"] is True
    updated=client.patch(f"/api/planner/attempts/{response.json()['id']}",json={"status":"completed"})
    assert updated.status_code==200
    assert updated.json()["status"]=="completed"


def test_planner_task_study_pack_and_scored_practice_test_are_private(tmp_path,monkeypatch):
    client=client_for(tmp_path,monkeypatch)
    register(client,"study-pack@example.com")
    assert configure(client).status_code==200
    assert client.post("/api/planner/generate",json={"horizon_days":7}).status_code==200
    task=client.get("/api/planner/plan").json()["tasks"][0]
    pack=client.get(f"/api/planner/tasks/{task['id']}/study-pack")
    assert pack.status_code==200
    data=pack.json()
    assert data["study_resources"]
    questions=data["practice_test"]["questions"]
    assert len(questions)>=3
    assert all("correct_option" not in question for question in questions)
    answers={question["id"]:0 for question in questions}
    submitted=client.post(f"/api/planner/tasks/{task['id']}/practice-test",json={"answers":answers})
    assert submitted.status_code==200
    assert submitted.json()["total"]==len(questions)
    history=client.get(f"/api/planner/tasks/{task['id']}/practice-history")
    assert history.status_code==200 and len(history.json()["items"])==1
    assert client.post("/api/auth/logout").status_code==200
    register(client,"another-study-pack@example.com")
    assert client.get(f"/api/planner/tasks/{task['id']}/study-pack").status_code==404
    assert client.post(f"/api/planner/tasks/{task['id']}/practice-test",json={"answers":{}}).status_code==404

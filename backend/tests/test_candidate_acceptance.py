from datetime import date

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main


def make_client(tmp_path, monkeypatch):
    database = tmp_path / "candidate-acceptance.db"
    monkeypatch.setattr(main, "DATABASE_PATH", str(database))
    main.initialise_database()
    main.ensure_planning_schema(str(database))
    return TestClient(main.app)


def register(client, email="candidate@example.com", name="Candidate"):
    response = client.post(
        "/api/auth/register",
        json={
            "email": email,
            "display_name": name,
            "password": "candidate-password-123",
        },
    )
    assert response.status_code == 201, response.text
    return response


def planner_setup():
    current_year = date.today().year
    return {
        "preparation_start_date": date.today().isoformat(),
        "medium": "English",
        "daily_hours": 2.5,
        "current_level": "beginner",
        "selected_days": [0, 1, 2, 3, 4, 5, 6],
        "rest_day": "Sunday",
        "exam_targets": [
            {"exam_id": "upsc_cse", "attempt_year": current_year + 2, "priority": 1},
            {"exam_id": "upsc_ifos", "attempt_year": current_year + 2, "priority": 2},
            {"exam_id": "uppsc_pcs", "attempt_year": current_year + 2, "priority": 3},
            {"exam_id": "uppsc_acf_rfo", "attempt_year": current_year + 2, "priority": 4},
        ],
    }


def test_candidate_can_complete_core_journey_and_data_survives_relogin(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)

    created = register(client)
    cookie = created.cookies.get(main.COOKIE_NAME)
    assert cookie
    assert "httponly" in created.headers.get("set-cookie", "").lower()
    assert client.get("/api/auth/me").status_code == 200

    catalog = client.get("/api/planner/catalog")
    assert catalog.status_code == 200
    assert {item["exam_id"] for item in catalog.json()} == {
        "upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"
    }

    saved = client.post("/api/planner/setup", json=planner_setup())
    assert saved.status_code == 200, saved.text
    overview = client.get("/api/planner/overview").json()
    assert overview["configured"] is True
    assert len(overview["exam_targets"]) == 4

    generated = client.post("/api/planner/generate", json={"horizon_days": 14})
    assert generated.status_code == 200, generated.text
    assert generated.json()["task_count"] > 0

    plan = client.get("/api/planner/plan")
    assert plan.status_code == 200
    assert plan.json()["configured"] is True
    assert plan.json()["tasks"]

    task = plan.json()["tasks"][0]
    updated = client.patch(
        f"/api/planner/tasks/{task['id']}",
        json={
            "status": "completed",
            "actual_minutes": task["estimated_minutes"],
            "notes": "Acceptance test completed this study block",
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["status"] == "completed"

    logged = client.post(
        "/api/study-sessions",
        json={
            "subject": "General Studies",
            "topic": "Fundamental Rights",
            "duration_minutes": 60,
            "studied_on": date.today().isoformat(),
            "notes": "Candidate journey acceptance test",
        },
    )
    assert logged.status_code == 201, logged.text
    assert client.get("/api/study-sessions").json()[0]["topic"] == "Fundamental Rights"
    dashboard = client.get("/api/dashboard").json()
    assert dashboard["total_sessions"] == 1
    assert dashboard["today"]["studied_minutes"] == 60

    assert client.post("/api/auth/logout").status_code == 200
    assert client.get("/api/dashboard").status_code == 401
    relogin = client.post(
        "/api/auth/login",
        json={
            "email": "candidate@example.com",
            "password": "candidate-password-123",
        },
    )
    assert relogin.status_code == 200
    assert client.get("/api/planner/plan").json()["tasks"][0]["status"] == "completed"
    assert client.get("/api/study-sessions").json()[0]["topic"] == "Fundamental Rights"
    assert client.get("/api/dashboard").json()["total_sessions"] == 1


def test_expired_session_is_rejected_even_when_cookie_is_present(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    register(client)
    token = client.cookies.get(main.COOKIE_NAME)
    assert token

    with main.db_connection() as connection:
        connection.execute(
            "UPDATE sessions SET expires_at=? WHERE token_hash=?",
            ("2000-01-01T00:00:00+00:00", main.hash_token(token)),
        )

    response = client.get("/api/auth/me")
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


def test_planner_and_study_records_do_not_cross_candidate_accounts(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    register(client, "first@example.com", "First Candidate")
    assert client.post("/api/planner/setup", json=planner_setup()).status_code == 200
    assert client.post(
        "/api/study-sessions",
        json={
            "subject": "Geography",
            "topic": "Indian Monsoon",
            "duration_minutes": 45,
            "studied_on": date.today().isoformat(),
            "notes": "",
        },
    ).status_code == 201

    assert client.post("/api/auth/logout").status_code == 200
    register(client, "second@example.com", "Second Candidate")
    assert client.get("/api/planner/overview").json() == {
        "configured": False,
        "profile": None,
        "exam_targets": [],
    }
    assert client.get("/api/planner/plan").json()["tasks"] == []
    assert client.get("/api/study-sessions").json() == []
    assert client.get("/api/dashboard").json()["total_sessions"] == 0



def test_candidate_content_catalog_is_prepopulated_and_exam_scoped(tmp_path, monkeypatch):
    database = tmp_path / "candidate-content.db"
    monkeypatch.setattr(main, "DATABASE_PATH", str(database))
    main.initialise_database()
    main.ensure_syllabus_schema(str(database))
    main.seed_syllabus_catalog(str(database))
    main.seed_syllabus_expansions(str(database))
    main.auto_map_syllabus_nodes(str(database))
    main.ensure_resource_schema(str(database))
    main.ensure_syllabus_resource_schema(str(database))
    main.ensure_exam_content_schema(str(database))
    client = TestClient(main.app)
    register(client, "content-candidate@example.com", "Content Candidate")

    syllabus = client.get("/api/syllabus/catalog")
    assert syllabus.status_code == 200, syllabus.text
    items = syllabus.json()["items"]
    assert items, "The candidate syllabus catalogue must not be empty"
    exam_ids = {item["exam_id"] for item in items}
    assert exam_ids == {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}
    assert all(item.get("source_id") and item.get("source_locator") for item in items)

    materials = client.get("/api/materials/coverage")
    assert materials.status_code == 200, materials.text
    material_report = materials.json()
    assert material_report["topic_count"] > 0
    assert all(material_report["exams"][exam_id]["topic_count"] > 0 for exam_id in exam_ids)

    references = client.get("/api/exams/references", params={"start_year": 2025, "end_year": 2026})
    assert references.status_code == 200, references.text
    report = references.json()
    assert {row["exam_id"] for row in report["paper_coverage"]} == exam_ids
    assert all(any(ref["exam_id"] == exam_id for ref in report["references"]) for exam_id in exam_ids)
    # Unregistered years remain explicit gaps; the UI must not imply that a missing
    # record means the commission did not publish a paper.
    assert "does not mean the publisher has no paper" in report["notice"]

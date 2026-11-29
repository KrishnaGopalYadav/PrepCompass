import sys
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main


def setup_client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "stage2.db"))
    main.initialise_database()
    main.ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    main.ensure_document_pipeline_schema(main.DATABASE_PATH)
    client = TestClient(main.app)
    assert client.post("/api/auth/register", json={"email":"stage2@example.com","display_name":"Stage Two","password":"safe-password-123"}).status_code == 201
    return client


def add_paper_and_questions(client):
    source = "upsc-pyq-current"
    paper = client.post("/api/resources/documents", json={
        "source_id":source,"exam_id":"upsc_cse","cycle_year":2024,"stage":"preliminary",
        "paper_code":"GS1","title":"CSE Prelims GS Paper I 2024","language":"en",
        "document_url":"https://www.upsc.gov.in/example-paper.pdf","publisher":"UPSC",
        "rights_status":"link_only"
    })
    assert paper.status_code == 201
    pid = paper.json()["id"]
    for n in range(1, 4):
        q = client.post("/api/resources/documents/%s/questions" % pid, json={
            "question_number":str(n),"question_text":"Sample reviewed question %s?" % n,
            "options":["A","B","C","D"],"question_type":"mcq","marks":2,
            "negative_marks":0.66,"answer":{"option":"A"},"answer_status":"official",
            "topic_ids":["gs.polity_governance"],"record_origin":"official_paper"
        })
        assert q.status_code == 201
        assert client.patch("/api/resources/questions/%s/review" % q.json()["id"], json={
            "decision":"approve","reviewer_note":"Checked against source paper and key."
        }).status_code == 200
    return pid


def test_stage2_endpoints_require_authentication(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "unauth.db"))
    main.initialise_database()
    client = TestClient(main.app)
    assert client.get("/api/resources/coverage").status_code == 401
    assert client.get("/api/assessments").status_code == 401


def test_document_question_review_mock_attempt_and_coverage(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    paper_id = add_paper_and_questions(client)
    questions = client.get("/api/resources/documents/%s/questions" % paper_id)
    assert questions.status_code == 200 and len(questions.json()["items"]) == 3
    test = client.post("/api/assessments", json={
        "title":"CSE GS1 mini mock","exam_id":"upsc_cse","stage":"preliminary",
        "duration_minutes":30,"question_limit":3,"minimum_questions":3
    })
    assert test.status_code == 201
    test_id = test.json()["id"]
    corrected = client.post(f"/api/resources/documents/{paper_id}/answer-keys", json={
        "status":"corrected","source_url":"https://www.upsc.gov.in/corrected-key.pdf","publisher":"UPSC",
        "answers":{"1":{"option":"B"},"2":{"option":"B"},"3":{"option":"B"}}
    })
    assert corrected.status_code == 201
    start = client.post("/api/assessments/%s/attempts" % test_id)
    assert start.status_code == 201
    attempt_id = start.json()["id"]
    detail = client.get("/api/assessments/%s/attempts/%s" % (test_id, attempt_id))
    assert detail.status_code == 200
    question_id = detail.json()["questions"][0]["id"]
    assert client.put("/api/assessments/attempts/%s/responses/%s" % (attempt_id, question_id),
                      json={"response":{"option":"A"}}).status_code == 200
    submitted = client.post("/api/assessments/attempts/%s/submit" % attempt_id)
    assert submitted.status_code == 200
    assert submitted.json()["unanswered_count"] == 2
    assert submitted.json()["correct_count"] == 1
    assert submitted.json()["incorrect_count"] == 0
    result = client.get(f"/api/assessments/attempts/{attempt_id}/result")
    assert result.status_code == 200
    assert result.json()["questions"][0]["answer"] == {"option":"A"}
    assert client.get("/api/resources/coverage").json()["papers"][0]["papers"] == 1


def test_assessment_deadline_is_enforced_server_side(tmp_path, monkeypatch):
    client = setup_client(tmp_path, monkeypatch)
    add_paper_and_questions(client)
    created = client.post("/api/assessments", json={
        "title": "Timed test", "exam_id": "upsc_cse", "stage": "preliminary",
        "duration_minutes": 30, "question_limit": 1, "minimum_questions": 1, "paper_code": "GS1"
    })
    assert created.status_code == 201
    test_id = created.json()["id"]
    attempt = client.post(f"/api/assessments/{test_id}/attempts")
    assert attempt.status_code == 201
    attempt_id = attempt.json()["id"]
    with main.db_connection() as connection:
        connection.execute("UPDATE mock_attempts SET deadline_at=? WHERE id=?",
                           ("2000-01-01T00:00:00+00:00", attempt_id))
    detail = client.get(f"/api/assessments/{test_id}/attempts/{attempt_id}").json()
    question_id = detail["questions"][0]["id"]
    saved = client.put(f"/api/assessments/attempts/{attempt_id}/responses/{question_id}",
                       json={"response": {"option": "A"}})
    assert saved.status_code == 409
    assert "expired" in saved.json()["detail"].lower()

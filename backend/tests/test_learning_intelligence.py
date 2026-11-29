import sys
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import main
from app.learning_intelligence import record_revision, refresh_learning_state


def setup_client(tmp_path,monkeypatch,email="learning@example.com"):
    monkeypatch.setattr(main,"DATABASE_PATH",str(tmp_path/"learning.db"))
    main.initialise_database()
    main.ensure_planning_schema(main.DATABASE_PATH)
    main.ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    main.ensure_document_pipeline_schema(main.DATABASE_PATH)
    main.ensure_current_affairs_schema(main.DATABASE_PATH)
    main.ensure_learning_schema(main.DATABASE_PATH)
    client=TestClient(main.app)
    assert client.post("/api/auth/register",json={
        "email":email,"display_name":"Learning Tester","password":"safe-password-123"
    }).status_code==201
    return client


def create_scored_attempt(client,answers):
    paper=client.post("/api/resources/documents",json={
        "source_id":"upsc-pyq-current","exam_id":"upsc_cse","cycle_year":2024,
        "stage":"preliminary","paper_code":"GS1","title":"Reviewed polity paper",
        "document_url":"https://www.upsc.gov.in/example-learning-paper.pdf",
        "publisher":"UPSC","rights_status":"link_only"
    })
    assert paper.status_code==201,paper.text
    paper_id=paper.json()["id"]
    question_ids=[]
    for i,answer in enumerate(answers,1):
        question=client.post(f"/api/resources/documents/{paper_id}/questions",json={
            "question_number":str(i),"question_text":f"Constitution question {i}?",
            "options":["A","B","C","D"],"question_type":"mcq","marks":2,
            "negative_marks":0.66,"answer":{"option":"A"},"answer_status":"official",
            "topic_ids":["gs.polity_governance.constitution"],"record_origin":"official_paper"
        })
        assert question.status_code==201,question.text
        qid=question.json()["id"]
        review=client.patch(f"/api/resources/questions/{qid}/review",json={
            "decision":"approve","reviewer_note":"Checked against official key."
        })
        assert review.status_code==200,review.text
        question_ids.append(qid)
    test=client.post("/api/assessments",json={
        "title":"Topic mastery evidence","exam_id":"upsc_cse","stage":"preliminary",
        "duration_minutes":60,"question_limit":len(answers),"minimum_questions":len(answers),
        "paper_code":"GS1"
    })
    assert test.status_code==201,test.text
    test_id=test.json()["id"]
    attempt=client.post(f"/api/assessments/{test_id}/attempts")
    assert attempt.status_code==201,attempt.text
    attempt_id=attempt.json()["id"]
    for qid,correct in zip(question_ids,answers):
        response=client.put(f"/api/assessments/attempts/{attempt_id}/responses/{qid}",json={
            "response":{"option":"A" if correct else "B"}
        })
        assert response.status_code==200,response.text
    submitted=client.post(f"/api/assessments/attempts/{attempt_id}/submit")
    assert submitted.status_code==200,submitted.text
    return attempt_id


def test_mastery_is_built_only_from_scored_approved_tagged_responses(tmp_path,monkeypatch):
    client=setup_client(tmp_path,monkeypatch)
    create_scored_attempt(client,[True,True,False,False,False])
    overview=client.get("/api/learning/overview")
    assert overview.status_code==200,overview.text
    data=overview.json()
    topic=next(x for x in data["mastery"] if x["topic_id"]=="gs.polity_governance.constitution")
    assert topic["exam_id"]=="upsc_cse"
    assert topic["attempts"]==5
    assert topic["correct_count"]==2
    assert topic["incorrect_count"]==3
    assert topic["mastery_level"]=="needs_work"
    assert topic["mastery_score"]<60
    assert data["evidence"]["scored_responses"]==5


def test_revision_schedule_quality_and_history(tmp_path,monkeypatch):
    client=setup_client(tmp_path,monkeypatch)
    create_scored_attempt(client,[True,True,True,True,True])
    response=client.post("/api/learning/revisions",json={
        "exam_id":"upsc_cse","topic_id":"gs.polity_governance.constitution","quality":2
    })
    assert response.status_code==200,response.text
    assert response.json()["interval_days"]==1
    assert response.json()["repetitions"]==0
    # Reading the overview must not overwrite a just-recorded revision interval.
    with main.db_connection() as connection:
        before=connection.execute("SELECT due_date FROM learning_revision_schedule WHERE user_id=1").fetchone()[0]
    assert client.get("/api/learning/overview").status_code==200
    with main.db_connection() as connection:
        after=connection.execute("SELECT due_date FROM learning_revision_schedule WHERE user_id=1").fetchone()[0]
    assert before==after
    assert client.post("/api/learning/revisions",json={
        "exam_id":"upsc_cse","topic_id":"not.a.real.topic","quality":5
    }).status_code==422
    assert client.post("/api/learning/revisions",json={
        "exam_id":"upsc_cse","topic_id":"gs.polity_governance.constitution","quality":9
    }).status_code==422


def test_weekly_proposal_acceptance_and_focus_task_progress(tmp_path,monkeypatch):
    client=setup_client(tmp_path,monkeypatch)
    create_scored_attempt(client,[True,False,False,False,False])
    proposal=client.post("/api/learning/weekly-proposals")
    assert proposal.status_code==201,proposal.text
    data=proposal.json()
    assert data["status"]=="pending"
    assert data["items"][0]["topic_id"]=="gs.polity_governance.constitution"
    accepted=client.post(f"/api/learning/weekly-proposals/{data['id']}/decision",json={"decision":"accept"})
    assert accepted.status_code==200,accepted.text
    assert accepted.json()["created_tasks"]>=1
    overview=client.get("/api/learning/overview").json()
    task=overview["focus_tasks"][0]
    updated=client.patch(f"/api/learning/focus-tasks/{task['id']}",json={"status":"completed"})
    assert updated.status_code==200,updated.text
    assert updated.json()["status"]=="completed"
    assert task["task_date"]
    assert data["week_start"]<=task["task_date"]<=data["week_end"]
    assert client.post(f"/api/learning/weekly-proposals/{data['id']}/decision",json={"decision":"accept"}).status_code==409


def test_learning_records_are_private_and_endpoints_require_auth(tmp_path,monkeypatch):
    client=setup_client(tmp_path,monkeypatch)
    assert client.get("/api/learning/overview").status_code==200
    second=TestClient(main.app)
    assert second.get("/api/learning/overview").status_code==401
    assert second.post("/api/learning/weekly-proposals").status_code==401

def test_unread_approved_current_affairs_enters_adaptive_weekly_focus(tmp_path,monkeypatch):
    client=setup_client(tmp_path,monkeypatch)
    with main.db_connection() as connection:
        source=connection.execute("SELECT id FROM current_affairs_sources WHERE source_key='pib_press_releases'").fetchone()
        assert source
        connection.execute("""INSERT INTO current_affairs_items
            (source_id,external_id,canonical_url,title,summary,published_at,discovered_at,content_hash,review_status,exam_ids_json,topic_ids_json,mapping_status)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (source[0],'stage5-test','https://pib.gov.in/test','Test policy update','Short approved summary',
             '2026-11-29T08:00:00+00:00','2026-11-29T08:00:00+00:00','stage5-hash','approved',
             '[\"upsc_cse\"]','[\"gs.polity_governance.constitution\"]','confirmed'))
    overview=client.get('/api/learning/overview')
    assert overview.status_code==200,overview.text
    coverage=overview.json()['current_affairs_coverage']
    assert coverage[0]['unread_items']==1
    proposal=client.post('/api/learning/weekly-proposals')
    assert proposal.status_code==201,proposal.text
    assert any(x['task_type']=='current_affairs_review' for x in proposal.json()['items'])

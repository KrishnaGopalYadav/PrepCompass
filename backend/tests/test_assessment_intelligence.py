import sys
from pathlib import Path
from fastapi.testclient import TestClient

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import main


def client_for(tmp_path,monkeypatch):
    monkeypatch.setattr(main,"DATABASE_PATH",str(tmp_path/"stage6.db"))
    main.initialise_database()
    main.ensure_planning_schema(main.DATABASE_PATH)
    main.ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    main.ensure_document_pipeline_schema(main.DATABASE_PATH)
    main.ensure_knowledge_schema(main.DATABASE_PATH)
    main.ensure_learning_schema(main.DATABASE_PATH)
    main.ensure_assessment_intelligence_schema(main.DATABASE_PATH)
    client=TestClient(main.app)
    assert client.post("/api/auth/register",json={"email":"stage6@example.com","display_name":"Stage Six","password":"safe-password-123"}).status_code==201
    return client


def add_paper(client,stage="preliminary",year=2024):
    r=client.post("/api/resources/documents",json={
        "source_id":"upsc-pyq-current","exam_id":"upsc_cse","cycle_year":year,"stage":stage,
        "paper_code":"GS1","title":f"UPSC {stage} paper {year}",
        "document_url":f"https://www.upsc.gov.in/stage6-{stage}-{year}.pdf","publisher":"UPSC",
        "rights_status":"link_only"
    })
    assert r.status_code==201,r.text
    return r.json()["id"]


def add_question(client,paper_id,n=1,kind="mcq",difficulty="moderate"):
    r=client.post(f"/api/resources/documents/{paper_id}/questions",json={
        "question_number":str(n),"question_text":f"Explain the constitutional significance of institution {n} and its governance implications.",
        "options":["A","B","C","D"] if kind=="mcq" else [],
        "question_type":kind,"marks":15 if kind=="written" else 2,
        "negative_marks":0.66 if kind=="mcq" else None,
        "answer":{"option":"A"} if kind=="mcq" else None,
        "answer_status":"official" if kind=="mcq" else "not_available",
        "topic_ids":["gs.polity_governance.constitution"],"difficulty_level":difficulty
    })
    assert r.status_code==201,r.text
    qid=r.json()["id"]
    approved=client.patch(f"/api/resources/questions/{qid}/review",json={"decision":"approve","reviewer_note":"Checked against the paper."})
    assert approved.status_code==200,approved.text
    return qid


def test_pyq_trends_only_include_approved_and_preserve_years(tmp_path,monkeypatch):
    client=client_for(tmp_path,monkeypatch)
    paper24=add_paper(client,year=2024)
    paper23=add_paper(client,year=2023)
    add_question(client,paper24,1)
    add_question(client,paper24,2)
    add_question(client,paper23,1)
    result=client.get("/api/intelligence/pyq-trends?exam_id=upsc_cse&stage=preliminary")
    assert result.status_code==200,result.text
    data=result.json()
    assert data["approved_question_count"]==3
    topic=next(x for x in data["topics"] if x["topic_id"]=="gs.polity_governance.constitution")
    assert topic["question_count"]==3
    assert topic["years"]==[{"year":2023,"count":1},{"year":2024,"count":2}]
    assert client.get("/api/intelligence/pyq-trends?exam_id=invalid").status_code==422


def test_timed_performance_uses_explicit_elapsed_seconds_and_difficulty(tmp_path,monkeypatch):
    client=client_for(tmp_path,monkeypatch)
    paper=add_paper(client)
    qid=add_question(client,paper,difficulty="difficult")
    created=client.post("/api/assessments",json={"title":"Timed stage six","exam_id":"upsc_cse","stage":"preliminary",
        "duration_minutes":30,"question_limit":1,"minimum_questions":1,"paper_code":"GS1"})
    assert created.status_code==201,created.text
    attempt=client.post(f"/api/assessments/{created.json()['id']}/attempts")
    assert attempt.status_code==201,attempt.text
    aid=attempt.json()["id"]
    saved=client.put(f"/api/assessments/attempts/{aid}/responses/{qid}",json={
        "response":{"option":"A"},"time_spent_seconds":125
    })
    assert saved.status_code==200,saved.text
    assert client.post(f"/api/assessments/attempts/{aid}/submit").status_code==200
    result=client.get("/api/intelligence/performance?exam_id=upsc_cse")
    assert result.status_code==200,result.text
    data=result.json()
    assert data["submitted_attempts"]==1
    assert data["scored_responses"]==1
    assert data["topics"][0]["exam_id"]=="upsc_cse"
    assert data["topics"][0]["average_seconds"]==125
    assert data["difficulty"][0]["key"]=="difficult"
    assert data["difficulty"][0]["accuracy_percent"]==100


def test_mains_evaluation_requires_approved_written_question_and_saves_fallback(tmp_path,monkeypatch):
    client=client_for(tmp_path,monkeypatch)
    paper=add_paper(client,stage="mains",year=2024)
    qid=add_question(client,paper,kind="written")
    evaluated=client.post("/api/intelligence/mains-evaluations",json={
        "question_id":qid,"answer_text":"This answer discusses the constitutional context, institutional design, accountability and governance outcomes with a brief conclusion."
    })
    assert evaluated.status_code==201,evaluated.text
    data=evaluated.json()
    assert data["status"] in {"ai_formative","needs_manual_review"}
    assert data["word_count"]>10
    assert "not an official score" in data["notice"].lower()
    history=client.get("/api/intelligence/mains-evaluations")
    assert history.status_code==200
    assert len(history.json()["items"])==1
    assert client.post("/api/intelligence/mains-evaluations",json={
        "question_id":99999,"answer_text":"This is a sufficiently long answer text to pass request validation."
    }).status_code==404


def test_stage6_intelligence_requires_authentication(tmp_path,monkeypatch):
    monkeypatch.setattr(main,"DATABASE_PATH",str(tmp_path/"anonymous.db"))
    main.initialise_database()
    client=TestClient(main.app)
    assert client.get("/api/intelligence/pyq-trends").status_code==401
    assert client.get("/api/intelligence/performance").status_code==401
    assert client.get("/api/intelligence/mains-questions").status_code==401

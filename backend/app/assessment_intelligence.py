"""Stage 6: PYQ trends, timed performance and formative Mains feedback."""
from __future__ import annotations
import json
from app import db as sqlite3
from collections import defaultdict
from datetime import datetime

def ensure_assessment_intelligence_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as db:
        qcols={r[1] for r in db.execute("PRAGMA table_info(pyq_questions)")}
        if "difficulty_level" not in qcols:
            db.execute("ALTER TABLE pyq_questions ADD COLUMN difficulty_level TEXT NOT NULL DEFAULT 'unclassified'")
        rcols={r[1] for r in db.execute("PRAGMA table_info(mock_responses)")}
        if "time_spent_seconds" not in rcols:
            db.execute("ALTER TABLE mock_responses ADD COLUMN time_spent_seconds INTEGER")
        db.execute("""CREATE TABLE IF NOT EXISTS mains_answer_evaluations(
            id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES pyq_questions(id),exam_id TEXT NOT NULL,answer_text TEXT NOT NULL,
            word_count INTEGER NOT NULL,status TEXT NOT NULL,overall_score REAL,max_score REAL NOT NULL,
            rubric_json TEXT NOT NULL,feedback_json TEXT NOT NULL,citation_ids_json TEXT NOT NULL DEFAULT '[]',
            provider TEXT,model TEXT,created_at TEXT NOT NULL)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_mains_eval_user ON mains_answer_evaluations(user_id,exam_id,created_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_pyq_difficulty ON pyq_questions(difficulty_level,review_status)")

def _labels():
    from pathlib import Path
    labels={}
    try:
        path=Path(__file__).resolve().parents[2]/"data"/"catalogs"/"gs_topic_taxonomy.json"
        data=json.loads(path.read_text(encoding="utf-8"))
        for d in data.get("domains",[]):
            labels[d.get("id")]=d.get("name",d.get("id"))
            for item in d.get("subtopics",[]):
                if isinstance(item,list) and len(item)==2: labels[f"{d['id']}.{item[0]}"]=item[1]
    except (OSError,ValueError,KeyError): pass
    return labels

def pyq_trends(database_path: str, exam_id: str|None=None, stage: str|None=None) -> dict:
    clauses=["q.review_status='approved'"]; params=[]
    if exam_id: clauses.append("d.exam_id=?"); params.append(exam_id)
    if stage: clauses.append("d.stage=?"); params.append(stage)
    with sqlite3.connect(database_path) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute("""SELECT d.exam_id,d.stage,d.cycle_year,q.id,q.topic_ids_json,q.question_type,q.difficulty_level
            FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id WHERE """+" AND ".join(clauses),params).fetchall()
    topics=defaultdict(lambda:defaultdict(int)); years=defaultdict(int); types=defaultdict(int); levels=defaultdict(int)
    for r in rows:
        years[r["cycle_year"]]+=1; types[r["question_type"]]+=1; levels[r["difficulty_level"] or "unclassified"]+=1
        try: ids=set(json.loads(r["topic_ids_json"] or "[]"))
        except (TypeError,ValueError): ids=set()
        for tid in ids: topics[(r["exam_id"],tid)][r["cycle_year"]]+=1
    labels=_labels(); output=[]
    for (eid,tid),counts in topics.items():
        total=sum(counts.values())
        output.append({"exam_id":eid,"topic_id":tid,"topic_label":labels.get(tid,tid),"question_count":total,
                       "years":[{"year":y,"count":counts[y]} for y in sorted(counts)]})
    output.sort(key=lambda x:(x["exam_id"],-x["question_count"],x["topic_id"]))
    return {"filters":{"exam_id":exam_id,"stage":stage},"approved_question_count":len(rows),
        "years":[{"year":y,"question_count":years[y]} for y in sorted(years)],"topics":output,
        "question_types":dict(types),"difficulty_distribution":dict(levels),
        "notice":"Only human-approved PYQ records with stored exam/year metadata are counted. Missing papers and untagged questions are not represented; frequency is descriptive, not a prediction."}

def performance_analytics(database_path: str,user_id: int,exam_id: str|None=None) -> dict:
    where="a.user_id=? AND a.status='submitted'"; params=[user_id]
    if exam_id: where+=" AND t.exam_id=?"; params.append(exam_id)
    with sqlite3.connect(database_path) as db:
        db.row_factory=sqlite3.Row
        attempts=db.execute(f"""SELECT a.id,a.score,a.correct_count,a.incorrect_count,a.unanswered_count,a.started_at,a.submitted_at,
            t.exam_id,t.stage,t.duration_minutes,t.question_count FROM mock_attempts a JOIN mock_tests t ON t.id=a.test_id
            WHERE {where} ORDER BY a.submitted_at""",params).fetchall()
        rows=db.execute(f"""SELECT t.exam_id,q.topic_ids_json,q.question_type,q.difficulty_level,r.is_correct,r.time_spent_seconds
            FROM mock_responses r JOIN mock_attempts a ON a.id=r.attempt_id JOIN mock_tests t ON t.id=a.test_id
            JOIN pyq_questions q ON q.id=r.question_id WHERE {where} AND r.is_correct IS NOT NULL""",params).fetchall()
    topics=defaultdict(lambda:{"attempts":0,"correct":0,"seconds":[]})
    difficulty=defaultdict(lambda:{"attempts":0,"correct":0,"seconds":[]})
    qtypes=defaultdict(lambda:{"attempts":0,"correct":0,"seconds":[]})
    for r in rows:
        try: ids=set(json.loads(r["topic_ids_json"] or "[]"))
        except (TypeError,ValueError): ids=set()
        for tid in ids:
            x=topics[(r["exam_id"],tid)]; x["attempts"]+=1; x["correct"]+=int(r["is_correct"]==1)
            if r["time_spent_seconds"] is not None: x["seconds"].append(r["time_spent_seconds"])
        x=difficulty[r["difficulty_level"] or "unclassified"]; x["attempts"]+=1; x["correct"]+=int(r["is_correct"]==1)
        if r["time_spent_seconds"] is not None: x["seconds"].append(r["time_spent_seconds"])
        x=qtypes[r["question_type"]]; x["attempts"]+=1; x["correct"]+=int(r["is_correct"]==1)
    def pack(groups,with_exam=False):
        out=[]
        for key,x in groups.items():
            accuracy=round(100*x["correct"]/x["attempts"],1)
            item={"attempts":x["attempts"],"correct":x["correct"],"accuracy_percent":accuracy,
                  "average_seconds":round(sum(x["seconds"])/len(x["seconds"]),1) if x["seconds"] else None,
                  "timed_responses":len(x["seconds"])}
            if with_exam: item.update({"exam_id":key[0],"topic_id":key[1],"topic_label":_labels().get(key[1],key[1])})
            else: item["key"]=key
            out.append(item)
        return sorted(out,key=lambda x:(x["accuracy_percent"],-x["attempts"],str(x.get("topic_id",x.get("key")))))
    history=[]
    for row in attempts:
        item=dict(row); item["completion_seconds"]=None
        try:
            if item["submitted_at"] and item["started_at"]:
                item["completion_seconds"]=max(0,int((datetime.fromisoformat(item["submitted_at"])-datetime.fromisoformat(item["started_at"])).total_seconds()))
        except (TypeError,ValueError): pass
        history.append(item)
    return {"exam_id":exam_id,"submitted_attempts":len(attempts),"scored_responses":len(rows),
        "topics":pack(topics,True),"difficulty":pack(difficulty),"question_types":pack(qtypes),
        "attempt_history":history[-30:],
        "notice":"Accuracy uses only scored responses from official/corrected answer-key snapshots. Time averages include only explicitly recorded elapsed seconds; save timestamps are never treated as time spent."}

def list_mains_questions(database_path: str,exam_id: str,limit: int=100) -> list[dict]:
    with sqlite3.connect(database_path) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute("""SELECT q.id,q.question_number,q.question_text,q.marks,q.topic_ids_json,d.cycle_year,d.paper_code,d.exam_id
            FROM pyq_questions q JOIN resource_documents d ON d.id=q.document_id
            WHERE q.review_status='approved' AND q.question_type='written' AND d.exam_id=? AND d.stage='mains'
            ORDER BY d.cycle_year DESC,q.id DESC LIMIT ?""",(exam_id,max(1,min(limit,200)))).fetchall()
    result=[]
    for row in rows:
        item=dict(row)
        try:item["topic_ids"]=json.loads(item.pop("topic_ids_json") or "[]")
        except (TypeError,ValueError):item["topic_ids"]=[]
        result.append(item)
    return result

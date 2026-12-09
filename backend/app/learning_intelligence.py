"""Evidence-based topic mastery, spaced revision and adaptive weekly focus.

Only submitted, scored responses to approved, tagged questions contribute to
mastery. Study time and planner completion are reported separately.
"""
from __future__ import annotations

import json
from app import db as sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def _now():
    return datetime.now(timezone.utc).isoformat()


def _topic_labels():
    path = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"
    labels = {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        for domain in data.get("domains", []):
            domain_id = domain.get("id")
            labels[domain_id] = domain.get("name", domain_id)
            for item in domain.get("subtopics", []):
                if isinstance(item, list) and len(item) == 2:
                    labels[f"{domain_id}.{item[0]}"] = item[1]
    except (OSError, ValueError, TypeError):
        pass
    return labels


def ensure_learning_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("""CREATE TABLE IF NOT EXISTS learning_topic_mastery (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            topic_label TEXT NOT NULL,
            attempts INTEGER NOT NULL,
            correct_count INTEGER NOT NULL,
            incorrect_count INTEGER NOT NULL,
            accuracy_percent REAL NOT NULL,
            confidence REAL NOT NULL,
            mastery_score REAL NOT NULL,
            mastery_level TEXT NOT NULL,
            last_attempt_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(user_id,exam_id,topic_id)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS learning_revision_schedule (
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            interval_days INTEGER NOT NULL DEFAULT 1,
            ease_factor REAL NOT NULL DEFAULT 2.5,
            repetitions INTEGER NOT NULL DEFAULT 0,
            due_date TEXT NOT NULL,
            last_reviewed_at TEXT,
            last_attempt_at TEXT,
            last_quality INTEGER,
            updated_at TEXT NOT NULL,
            PRIMARY KEY(user_id,exam_id,topic_id)
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS learning_review_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            quality INTEGER NOT NULL,
            interval_days INTEGER NOT NULL,
            due_date TEXT NOT NULL,
            created_at TEXT NOT NULL
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS learning_weekly_proposals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            week_start TEXT NOT NULL,
            week_end TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            summary TEXT NOT NULL,
            items_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            decided_at TEXT
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS learning_focus_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            proposal_id INTEGER NOT NULL REFERENCES learning_weekly_proposals(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            topic_label TEXT NOT NULL,
            task_type TEXT NOT NULL,
            task_date TEXT,
            instruction TEXT NOT NULL,
            estimated_minutes INTEGER NOT NULL,
            rationale TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'planned',
            completed_at TEXT,
            created_at TEXT NOT NULL
        )""")
        focus_columns={row[1] for row in db.execute("PRAGMA table_info(learning_focus_tasks)")}
        if "task_date" not in focus_columns:
            db.execute("ALTER TABLE learning_focus_tasks ADD COLUMN task_date TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_learning_due ON learning_revision_schedule(user_id,due_date)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_learning_focus ON learning_focus_tasks(user_id,status,created_at)")
        db.commit()


def refresh_learning_state(database_path: str, user_id: int, today: date | None = None) -> dict:
    today = today or date.today()
    labels = _topic_labels()
    with sqlite3.connect(database_path) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("""SELECT q.topic_ids_json,r.is_correct,a.submitted_at,t.exam_id
            FROM mock_responses r
            JOIN mock_attempts a ON a.id=r.attempt_id
            JOIN mock_tests t ON t.id=a.test_id
            JOIN mock_test_questions tq ON tq.test_id=a.test_id AND tq.question_id=r.question_id
            JOIN pyq_questions q ON q.id=r.question_id
            WHERE a.user_id=? AND a.status='submitted' AND r.is_correct IN (0,1)
              AND q.review_status='approved'
              AND tq.answer_status_snapshot IN ('official','corrected')
            ORDER BY a.submitted_at""", (user_id,)).fetchall()
        grouped = {}
        for row in rows:
            try:
                topic_ids = json.loads(row["topic_ids_json"] or "[]")
            except (TypeError, ValueError):
                continue
            for topic_id in set(x for x in topic_ids if isinstance(x, str) and x):
                key=(row["exam_id"],topic_id)
                item = grouped.setdefault(key, {"attempts": 0, "correct": 0, "last": ""})
                item["attempts"] += 1
                item["correct"] += int(row["is_correct"] == 1)
                item["last"] = max(item["last"], row["submitted_at"] or "")
        now = _now()
        for (exam_id,topic_id), item in grouped.items():
            attempts = item["attempts"]
            accuracy = item["correct"] / attempts * 100
            confidence = attempts / (attempts + 5)
            score = accuracy * confidence + 60 * (1 - confidence)
            level = "insufficient_data" if attempts < 5 else (
                "needs_work" if score < 60 else "developing" if score < 75 else "strong"
            )
            label = labels.get(topic_id, topic_id.replace(".", " · ").replace("_", " ").title())
            db.execute("""INSERT INTO learning_topic_mastery
                (user_id,exam_id,topic_id,topic_label,attempts,correct_count,incorrect_count,accuracy_percent,
                 confidence,mastery_score,mastery_level,last_attempt_at,updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(user_id,exam_id,topic_id) DO UPDATE SET topic_label=excluded.topic_label,
                attempts=excluded.attempts,correct_count=excluded.correct_count,
                incorrect_count=excluded.incorrect_count,accuracy_percent=excluded.accuracy_percent,
                confidence=excluded.confidence,mastery_score=excluded.mastery_score,
                mastery_level=excluded.mastery_level,last_attempt_at=excluded.last_attempt_at,
                updated_at=excluded.updated_at""",
                (user_id,exam_id,topic_id,label,attempts,item["correct"],attempts-item["correct"],
                 round(accuracy,1),round(confidence,3),round(score,1),level,item["last"],now))
            schedule = db.execute("""SELECT last_attempt_at,last_reviewed_at FROM learning_revision_schedule
                WHERE user_id=? AND exam_id=? AND topic_id=?""", (user_id,exam_id,topic_id)).fetchone()
            if not schedule:
                interval = 1 if score < 60 else 3 if score < 75 else 7
                db.execute("""INSERT INTO learning_revision_schedule
                    (user_id,exam_id,topic_id,interval_days,due_date,last_attempt_at,updated_at)
                    VALUES(?,?,?,?,?,?,?)""",
                    (user_id,exam_id,topic_id,interval,(today+timedelta(days=interval)).isoformat(),item["last"],now))
            elif item["last"] > (schedule["last_attempt_at"] or "") and item["last"] > (schedule["last_reviewed_at"] or ""):
                interval = 1 if score < 60 else 3 if score < 75 else 7
                db.execute("""UPDATE learning_revision_schedule SET interval_days=?,due_date=?,
                    last_attempt_at=?,updated_at=? WHERE user_id=? AND exam_id=? AND topic_id=?""",
                    (interval,(today+timedelta(days=interval)).isoformat(),item["last"],now,user_id,exam_id,topic_id))
        db.commit()
        mastery = [dict(x) for x in db.execute("""SELECT * FROM learning_topic_mastery
            WHERE user_id=? ORDER BY mastery_score ASC,attempts DESC,topic_label""",(user_id,)).fetchall()]
        schedule_rows = [dict(x) for x in db.execute("""SELECT s.*,m.topic_label,m.mastery_score,m.mastery_level,m.attempts
            FROM learning_revision_schedule s LEFT JOIN learning_topic_mastery m
              ON m.user_id=s.user_id AND m.exam_id=s.exam_id AND m.topic_id=s.topic_id
            WHERE s.user_id=? ORDER BY s.due_date,s.topic_id""",(user_id,)).fetchall()]
    due = [x for x in schedule_rows if x["due_date"] <= today.isoformat()]
    current_affairs_coverage=_current_affairs_coverage(database_path,user_id,today)
    return {"mastery":mastery,"revision_schedule":schedule_rows,"due_revisions":due,
            "current_affairs_coverage":current_affairs_coverage,
            "evidence":{"scored_topic_count":len(mastery),"scored_responses":sum(x["attempts"] for x in mastery),
                        "notice":"Mastery is an evidence-weighted estimate from submitted mocks with approved questions and official/corrected answer keys. It is not a measure of full syllabus mastery."}}


def record_revision(database_path: str, user_id: int, exam_id: str, topic_id: str, quality: int, today: date | None = None) -> dict:
    if not 0 <= quality <= 5:
        raise ValueError("Revision quality must be between 0 and 5.")
    today = today or date.today()
    # Ensure a newly submitted mock has produced its revision schedule before rating it.
    refresh_learning_state(database_path,user_id,today)
    with sqlite3.connect(database_path) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("""SELECT * FROM learning_revision_schedule WHERE user_id=? AND exam_id=? AND topic_id=?""",
                         (user_id,exam_id,topic_id)).fetchone()
        if not row:
            raise LookupError("This topic has no recorded assessment evidence yet. Complete a scored mock first.")
        repetitions = int(row["repetitions"])
        interval = int(row["interval_days"])
        ease = float(row["ease_factor"])
        if quality < 3:
            repetitions = 0
            interval = 1
        else:
            repetitions += 1
            interval = 1 if repetitions == 1 else 6 if repetitions == 2 else max(1,round(interval*ease))
            ease = max(1.3,ease+(0.1-(5-quality)*(0.08+(5-quality)*0.02)))
        due = (today+timedelta(days=interval)).isoformat()
        now = _now()
        db.execute("""UPDATE learning_revision_schedule SET interval_days=?,ease_factor=?,repetitions=?,
            due_date=?,last_reviewed_at=?,last_quality=?,updated_at=? WHERE user_id=? AND exam_id=? AND topic_id=?""",
            (interval,round(ease,3),repetitions,due,now,quality,now,user_id,exam_id,topic_id))
        db.execute("""INSERT INTO learning_review_events(user_id,exam_id,topic_id,quality,interval_days,due_date,created_at)
            VALUES(?,?,?,?,?,?,?)""",(user_id,exam_id,topic_id,quality,interval,due,now))
        db.commit()
    return {"exam_id":exam_id,"topic_id":topic_id,"quality":quality,"interval_days":interval,"repetitions":repetitions,
            "ease_factor":round(ease,3),"due_date":due}


def _current_affairs_coverage(database_path: str, user_id: int, today: date) -> list[dict]:
    start=(today-timedelta(days=30)).isoformat()
    with sqlite3.connect(database_path) as db:
        db.row_factory=sqlite3.Row
        rows=db.execute("""SELECT i.id,i.exam_ids_json,i.topic_ids_json,
            CASE WHEN COALESCE(st.is_read,0)=1 THEN 1 ELSE 0 END AS is_read
            FROM current_affairs_items i
            LEFT JOIN current_affairs_user_item_state st ON st.item_id=i.id AND st.user_id=?
            WHERE i.review_status='approved'
              AND date(COALESCE(i.published_at,i.discovered_at))>=date(?)
              AND date(COALESCE(i.published_at,i.discovered_at))<=date(?)""",
            (user_id,start,today.isoformat())).fetchall()
    totals={}
    for row in rows:
        try:
            exams=json.loads(row['exam_ids_json'] or '[]')
            topics=json.loads(row['topic_ids_json'] or '[]')
        except (TypeError,ValueError):
            continue
        for exam_id in exams:
            for topic_id in set(topics):
                key=(exam_id,topic_id)
                item=totals.setdefault(key,{'exam_id':exam_id,'topic_id':topic_id,'approved_items':0,'read_items':0})
                item['approved_items']+=1
                item['read_items']+=row['is_read']
    labels=_topic_labels()
    for item in totals.values():
        item['topic_label']=labels.get(item['topic_id'],item['topic_id'])
        item['unread_items']=item['approved_items']-item['read_items']
    return sorted(totals.values(),key=lambda x:(x['read_items']/x['approved_items'],x['exam_id'],x['topic_id']))


def create_weekly_proposal(database_path: str, user_id: int, today: date | None = None) -> dict:
    today = today or date.today()
    state = refresh_learning_state(database_path,user_id,today)
    candidates = {}
    for topic in state["mastery"]:
        if topic["attempts"] >= 3 and topic["mastery_score"] < 75:
            candidates[(topic["exam_id"],topic["topic_id"])] = {
                "exam_id":topic["exam_id"],"topic_id":topic["topic_id"],"topic_label":topic["topic_label"],
                "task_type":"targeted_practice" if topic["mastery_score"] < 60 else "revision_and_practice",
                "estimated_minutes":45 if topic["mastery_score"] < 60 else 35,
                "rationale":f"{topic['correct_count']} correct out of {topic['attempts']} scored attempts ({topic['accuracy_percent']}% raw accuracy; confidence {topic['confidence']}).",
                "instruction":"Revisit the core concept, write a closed-book recall summary, then practise tagged questions and review explanations."
            }
    for topic in state["due_revisions"]:
        candidates.setdefault((topic["exam_id"],topic["topic_id"]),{
            "exam_id":topic["exam_id"],"topic_id":topic["topic_id"],"topic_label":topic.get("topic_label") or topic["topic_id"],
            "task_type":"spaced_revision","estimated_minutes":25,
            "rationale":f"Scheduled revision is due (interval {topic['interval_days']} days).",
            "instruction":"Revise from memory, check gaps against your notes, and record a 0–5 recall-quality rating."
        })
    for topic in _current_affairs_coverage(database_path,user_id,today):
        if topic['unread_items']>0:
            candidates.setdefault((topic['exam_id'],topic['topic_id']),{
                'exam_id':topic['exam_id'],'topic_id':topic['topic_id'],'topic_label':topic['topic_label'],
                'task_type':'current_affairs_review','estimated_minutes':20,
                'rationale':str(topic['unread_items'])+' of '+str(topic['approved_items'])+' approved current-affairs items in the last 30 days are not marked read.',
                'instruction':'Read the approved source-linked items, connect each issue to the mapped syllabus topic, and write one Prelims fact plus one Mains dimension.'
            })
    # Timed-response analytics add pacing work only when real elapsed-time evidence exists.
    try:
        from app.assessment_intelligence import performance_analytics
        timing=performance_analytics(database_path,user_id)
        for topic in timing["topics"]:
            if topic["attempts"]>=3 and topic["timed_responses"]>=3 and topic["average_seconds"] is not None and topic["average_seconds"]>=150 and topic["accuracy_percent"]<80:
                key=(topic["exam_id"],topic["topic_id"])
                candidates.setdefault(key,{
                    "exam_id":topic["exam_id"],"topic_id":topic["topic_id"],"topic_label":topic["topic_label"],
                    "task_type":"timed_practice","estimated_minutes":30,
                    "rationale":f"Across {topic['timed_responses']} timed responses, average time was {topic['average_seconds']} seconds and accuracy was {topic['accuracy_percent']}%.",
                    "instruction":"Practise a short timed set on this topic. First identify the question demand, set a time budget, answer, then review accuracy and pacing together."
                })
    except (ImportError,KeyError,sqlite3.Error):
        pass
    priorities={'targeted_practice':0,'revision_and_practice':1,'timed_practice':2,'spaced_revision':3,'current_affairs_review':4}
    items = sorted(candidates.values(),key=lambda x:(priorities.get(x['task_type'],4),x['topic_label']))[:7]
    if not items:
        with sqlite3.connect(database_path) as db:
            target=db.execute("SELECT exam_id FROM candidate_exam_targets WHERE user_id=? ORDER BY priority,id LIMIT 1",(user_id,)).fetchone()
        items = [{
            "exam_id":target[0] if target else "general","topic_id":"general.study_method","topic_label":"Evidence-building practice",
            "task_type":"diagnostic_practice","estimated_minutes":30,
            "rationale":"There is not enough scored, topic-tagged mock evidence to identify a reliable weak area.",
            "instruction":"Complete a short mock built from approved, answer-key-verified questions with syllabus topic tags."
        }]
    week_start=today.isoformat()
    week_end=(today+timedelta(days=6)).isoformat()
    summary=(f"{len(items)} focused actions proposed from topic performance and revision dates."
             if state["mastery"] or state["due_revisions"] else
             "A starter evidence-building plan is proposed; topic mastery is not yet estimable.")
    now=_now()
    with sqlite3.connect(database_path) as db:
        cur=db.execute("""INSERT INTO learning_weekly_proposals
            (user_id,week_start,week_end,status,summary,items_json,created_at)
            VALUES(?,?,?,'pending',?,?,?)""",
            (user_id,week_start,week_end,summary,json.dumps(items,ensure_ascii=False),now))
        proposal_id=cur.lastrowid
        db.commit()
    return {"id":proposal_id,"week_start":week_start,"week_end":week_end,"status":"pending",
            "summary":summary,"items":items,"created_at":now}


def get_learning_overview(database_path: str, user_id: int) -> dict:
    state=refresh_learning_state(database_path,user_id)
    with sqlite3.connect(database_path) as db:
        db.row_factory=sqlite3.Row
        proposal=db.execute("""SELECT * FROM learning_weekly_proposals WHERE user_id=?
            ORDER BY id DESC LIMIT 1""",(user_id,)).fetchone()
        tasks=db.execute("""SELECT * FROM learning_focus_tasks WHERE user_id=?
            ORDER BY CASE status WHEN 'planned' THEN 0 WHEN 'in_progress' THEN 1 ELSE 2 END, id DESC
            LIMIT 100""",(user_id,)).fetchall()
        summary=db.execute("""SELECT COUNT(*) total, SUM(CASE WHEN status='completed' THEN 1 ELSE 0 END) completed
            FROM plan_tasks WHERE user_id=? AND date(task_date)<=date('now')""",(user_id,)).fetchone()
    proposal_data=None
    if proposal:
        proposal_data=dict(proposal);proposal_data["items"]=json.loads(proposal_data.pop("items_json"))
    return {**state,"proposal":proposal_data,"focus_tasks":[dict(x) for x in tasks],
            "planner_execution":{"tasks_due":summary["total"] or 0,"completed":summary["completed"] or 0,
             "completion_percent":round((summary["completed"] or 0)/(summary["total"] or 1)*100,1) if summary["total"] else None}}


def decide_weekly_proposal(database_path: str, user_id: int, proposal_id: int, decision: str) -> dict:
    if decision not in {"accept","reject"}:
        raise ValueError("Decision must be accept or reject.")
    with sqlite3.connect(database_path) as db:
        db.row_factory=sqlite3.Row
        proposal=db.execute("SELECT * FROM learning_weekly_proposals WHERE id=? AND user_id=?",
                            (proposal_id,user_id)).fetchone()
        if not proposal:
            raise LookupError("Weekly proposal not found.")
        if proposal["status"] != "pending":
            raise ValueError("This proposal has already been decided.")
        now=_now()
        status="accepted" if decision=="accept" else "rejected"
        db.execute("UPDATE learning_weekly_proposals SET status=?,decided_at=? WHERE id=? AND user_id=?",
                   (status,now,proposal_id,user_id))
        created=0
        if decision=="accept":
            items=json.loads(proposal["items_json"])
            profile=db.execute("SELECT selected_days FROM planner_profiles WHERE user_id=?",(user_id,)).fetchone()
            try:
                selected_days=sorted(set(json.loads(profile["selected_days"]))) if profile else [0,1,2,3,4,5]
            except (TypeError,ValueError):
                selected_days=[0,1,2,3,4,5]
            if not selected_days:
                selected_days=[0,1,2,3,4,5]
            start=date.fromisoformat(proposal["week_start"])
            study_dates=[start+timedelta(days=offset) for offset in range(7)
                         if (start+timedelta(days=offset)).weekday() in selected_days]
            if not study_dates:
                study_dates=[start]
            for index,item in enumerate(items):
                task_date=study_dates[index % len(study_dates)].isoformat()
                db.execute("""INSERT INTO learning_focus_tasks
                    (proposal_id,user_id,exam_id,topic_id,topic_label,task_type,task_date,instruction,estimated_minutes,rationale,created_at)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                    (proposal_id,user_id,item["exam_id"],item["topic_id"],item["topic_label"],item["task_type"],task_date,
                     item["instruction"],item["estimated_minutes"],item["rationale"],now))
                created+=1
        db.commit()
    return {"id":proposal_id,"status":status,"created_tasks":created}


def update_focus_task(database_path: str, user_id: int, task_id: int, status: str) -> dict:
    if status not in {"planned","in_progress","completed","skipped"}:
        raise ValueError("Invalid focus-task status.")
    with sqlite3.connect(database_path) as db:
        cur=db.execute("""UPDATE learning_focus_tasks SET status=?,completed_at=?
            WHERE id=? AND user_id=?""",
            (status,_now() if status=="completed" else None,task_id,user_id))
        if cur.rowcount!=1:
            raise LookupError("Focus task not found.")
        db.row_factory=sqlite3.Row
        row=db.execute("SELECT * FROM learning_focus_tasks WHERE id=? AND user_id=?",(task_id,user_id)).fetchone()
        db.commit()
    return dict(row)

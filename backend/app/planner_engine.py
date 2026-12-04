"""Transparent, deterministic rolling planner.

The starter topic list is deliberately labelled provisional. It is a planning scaffold,
not a claim that it is a complete or notification-verified syllabus for any exam.
"""
import json
from app import db as sqlite3
from datetime import date, timedelta

STARTER_TOPICS = [
    ("polity-constitution", "General Studies", "Constitution: historical background and making", 90),
    ("polity-features", "General Studies", "Constitution: salient features and preamble", 90),
    ("rights", "General Studies", "Fundamental Rights, Duties and Directive Principles", 120),
    ("union-government", "General Studies", "Union executive and Parliament", 120),
    ("federalism", "General Studies", "Federalism, Centre–State relations and local government", 120),
    ("modern-history", "History", "Modern India: 18th-century transition and early resistance", 120),
    ("freedom-movement", "History", "Indian national movement: major phases and organisations", 120),
    ("ancient-culture", "History", "Ancient India: society, polity and cultural developments", 120),
    ("physical-geography", "Geography", "Physical geography: geomorphology and climatology", 120),
    ("indian-geography", "Geography", "India: resources, agriculture and regional geography", 120),
    ("economy-basics", "Economy", "National income, inflation, monetary and fiscal policy", 120),
    ("environment-ecology", "Environment", "Ecology, ecosystems, biodiversity and conservation", 120),
    ("environment-law", "Environment", "Environmental governance, institutions and conventions", 90),
    ("science-tech", "Science and Technology", "Science and technology: concepts and applications", 90),
    ("ethics-intro", "Ethics", "Ethics, values, attitude and aptitude: foundational concepts", 90),
    ("csat-reasoning", "CSAT", "CSAT: comprehension and analytical reasoning practice", 60),
    ("current-affairs", "Current Affairs", "Current affairs: issue-based reading and short notes", 45),
    ("forestry-ecology", "Forestry", "Forest ecology: structure, functions and succession", 120),
    ("forestry-silviculture", "Forestry", "Silviculture: regeneration, tending and forest management", 120),
    ("geology-basics", "Geology", "Geology: minerals, rocks and the rock cycle", 90),
]

TASK_TYPES = [
    ("learn", "Study the core concepts and make concise notes", 0.60),
    ("recall", "Close the material and write a short active-recall summary", 0.20),
    ("practice", "Attempt topic-linked questions and review every explanation", 0.20),
]


def ensure_planning_schema(database_path: str) -> None:
    with sqlite3.connect(database_path) as conn:
        conn.execute("""CREATE TABLE IF NOT EXISTS study_plans (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            version INTEGER NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            assumptions_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(user_id, version)
        )""")
        conn.execute("""CREATE TABLE IF NOT EXISTS plan_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_id INTEGER NOT NULL REFERENCES study_plans(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            task_date TEXT NOT NULL,
            sequence INTEGER NOT NULL,
            subject TEXT NOT NULL,
            topic_id TEXT NOT NULL,
            topic TEXT NOT NULL,
            task_type TEXT NOT NULL,
            instruction TEXT NOT NULL,
            estimated_minutes INTEGER NOT NULL CHECK(estimated_minutes > 0),
            exam_ids_json TEXT NOT NULL,
            syllabus_status TEXT NOT NULL DEFAULT 'provisional',
            status TEXT NOT NULL DEFAULT 'planned',
            actual_minutes INTEGER NOT NULL DEFAULT 0,
            notes TEXT NOT NULL DEFAULT '',
            completed_at TEXT,
            created_at TEXT NOT NULL,
            UNIQUE(plan_id, task_date, sequence)
        )""")

        conn.execute("""CREATE TABLE IF NOT EXISTS candidate_exam_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            exam_id TEXT NOT NULL REFERENCES exam_catalog(exam_id),
            attempt_year INTEGER NOT NULL,
            priority INTEGER NOT NULL DEFAULT 1,
            status TEXT NOT NULL DEFAULT 'planned',
            label TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE(user_id,exam_id,attempt_year)
        )""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_candidate_attempts_user_year ON candidate_exam_attempts(user_id,attempt_year)")

        conn.execute("CREATE INDEX IF NOT EXISTS idx_plan_tasks_user_date ON plan_tasks(user_id, task_date)")
        conn.commit()


def generate_rolling_plan(database_path: str, user_id: int, horizon_days: int = 28) -> dict:
    if horizon_days < 7 or horizon_days > 56:
        raise ValueError("Planning horizon must be between 7 and 56 days")
    with sqlite3.connect(database_path) as conn:
        conn.row_factory = sqlite3.Row
        profile = conn.execute(
            "SELECT preparation_start_date, daily_hours, selected_days, current_level, medium FROM planner_profiles WHERE user_id=?",
            (user_id,),
        ).fetchone()
        targets = conn.execute(
            "SELECT exam_id, priority FROM candidate_exam_targets WHERE user_id=? ORDER BY priority, exam_id",
            (user_id,),
        ).fetchall()
        if not profile or not targets:
            raise ValueError("Complete your exam planner setup before generating a schedule")
        selected_days = set(json.loads(profile["selected_days"]))
        if not selected_days:
            raise ValueError("Your profile has no available study days")
        start = max(date.fromisoformat(profile["preparation_start_date"]), date.today())
        forest_targets = any(t["exam_id"] in {"upsc_ifos", "uppsc_acf_rfo"} for t in targets)
        topics = [
            x for x in STARTER_TOPICS
            if forest_targets or not x[0].startswith(("forestry-", "geology-"))
        ]
        daily_capacity = int(float(profile["daily_hours"]) * 60 * 0.85)
        if daily_capacity < 25:
            raise ValueError("Available daily time is too low to create useful study blocks")
        exam_ids = [row["exam_id"] for row in targets]
        created = date.today().isoformat()
        latest = conn.execute("SELECT COALESCE(MAX(version),0) AS v FROM study_plans WHERE user_id=?", (user_id,)).fetchone()["v"]
        version = latest + 1
        end = start + timedelta(days=horizon_days - 1)
        assumptions = {
            "engine": "deterministic-v2",
            "horizon_days": horizon_days,
            "target_attempt_years": {t["exam_id"]: t["attempt_year"] for t in conn.execute("SELECT exam_id,attempt_year FROM candidate_exam_targets WHERE user_id=?", (user_id,)).fetchall()},
            "daily_hours": float(profile["daily_hours"]),
            "capacity_buffer_percent": 15,
            "selected_days": sorted(selected_days),
            "exam_ids": exam_ids,
            "exam_ids_meaning": "Selected exam context only; not a claim that every provisional topic satisfies each exam syllabus.",
            "syllabus_status": "provisional",
            "notice": "This is a rolling near-term schedule inside a long-range attempt roadmap. Starter topics are illustrative planning scaffolds, not a complete or notification-verified syllabus. Officially verified syllabus, dates and application deadlines take precedence when available.",
        }
        cursor = conn.execute(
            "INSERT INTO study_plans(user_id,version,start_date,end_date,status,assumptions_json,created_at) VALUES(?,?,?,?,?,?,?)",
            (user_id, version, start.isoformat(), end.isoformat(), "active", json.dumps(assumptions), created),
        )
        plan_id = cursor.lastrowid
        conn.execute("UPDATE study_plans SET status='superseded' WHERE user_id=? AND id<>? AND status='active'", (user_id, plan_id))
        day = start
        topic_index = 0
        scheduled_days = 0
        total_minutes = 0
        while day <= end:
            if day.weekday() in selected_days:
                remaining = daily_capacity
                sequence = 0
                topic = topics[topic_index % len(topics)]
                # Learning, recall and practice blocks reinforce the same topic.
                while remaining >= 25 and sequence < 3:
                    task_type, instruction, share = TASK_TYPES[sequence]
                    estimate = min(remaining, max(25, int(round(min(75, daily_capacity * share) / 5) * 5)))
                    if estimate < 25:
                        break
                    conn.execute(
                        """INSERT INTO plan_tasks(plan_id,user_id,task_date,sequence,subject,topic_id,topic,task_type,instruction,
                           estimated_minutes,exam_ids_json,syllabus_status,created_at)
                           VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (plan_id,user_id,day.isoformat(),sequence+1,topic[1],topic[0],topic[2],task_type,
                         instruction,estimate,json.dumps(exam_ids),"provisional",created),
                    )
                    remaining -= estimate
                    total_minutes += estimate
                    sequence += 1
                topic_index += 1
                scheduled_days += 1
            day += timedelta(days=1)
        conn.commit()
    with sqlite3.connect(database_path) as conn:
        task_count = conn.execute("SELECT COUNT(*) FROM plan_tasks WHERE plan_id=?", (plan_id,)).fetchone()[0]
    return {
        "plan_id": plan_id, "version": version, "start_date": start.isoformat(),
        "end_date": end.isoformat(), "scheduled_days": scheduled_days,
        "task_count": task_count,
        "planned_minutes": total_minutes, "assumptions": assumptions,
    }



def build_long_range_roadmap(database_path: str, user_id: int, today: date | None = None) -> dict:
    """Build a transparent year-by-year roadmap; official dates override estimates."""
    current = today or date.today()
    with sqlite3.connect(database_path) as conn:
        conn.row_factory = sqlite3.Row
        profile = conn.execute(
            "SELECT preparation_start_date FROM planner_profiles WHERE user_id=?", (user_id,)
        ).fetchone()
        targets = [dict(row) for row in conn.execute("""SELECT t.exam_id,t.attempt_year,t.priority,e.short_name,e.name
            FROM candidate_exam_targets t JOIN exam_catalog e ON e.exam_id=t.exam_id
            WHERE t.user_id=? ORDER BY t.priority,t.exam_id""", (user_id,)).fetchall()]
        try:
            additional = conn.execute("""SELECT a.exam_id,a.attempt_year,a.priority,e.short_name,e.name
                FROM candidate_exam_attempts a JOIN exam_catalog e ON e.exam_id=a.exam_id
                WHERE a.user_id=? AND a.status!='withdrawn' ORDER BY a.attempt_year,a.priority,a.exam_id""",
                (user_id,)).fetchall()
            known_attempts = {(t["exam_id"],int(t["attempt_year"])) for t in targets}
            targets.extend(dict(row) for row in additional
                           if (row["exam_id"],int(row["attempt_year"])) not in known_attempts)
        except Exception:
            pass
        if not profile or not targets:
            return {"configured": False, "roadmaps": []}
        try:
            notices = conn.execute("""SELECT exam_id,event_type,title,notice_url,notification_date,
                application_start_date,application_deadline,fee_deadline,exam_date,created_at
                FROM exam_intelligence_notices WHERE status='approved'
                ORDER BY COALESCE(exam_date,application_deadline,notification_date)""").fetchall()
        except Exception:
            notices = []
    start_year = max(current.year, date.fromisoformat(profile["preparation_start_date"]).year)
    roadmaps = []
    for target in targets:
        target_year = int(target["attempt_year"])
        years = []
        for year in range(start_year, target_year + 1):
            if year == target_year:
                phase = "target_cycle"
                label = "Target examination cycle"
                objectives = [
                    "Track the official annual calendar, examination notice and corrigenda",
                    "Verify eligibility, attempt rules, age cut-off and subject requirements from the cycle notice",
                    "Complete the application checklist and submit only after personal verification",
                    "Follow the official stage dates for revision, mocks, admit card and examination",
                ]
            elif year == target_year - 1:
                phase = "consolidation"
                label = "Consolidation and examination practice"
                objectives = [
                    "Complete the second syllabus pass and close topic-level coverage gaps",
                    "Build consistent Prelims and Mains practice with reviewed PYQs",
                    "Complete sectional tests, full-length mocks and answer-writing cycles",
                    "Maintain exam-specific current-affairs notes and revision schedules",
                ]
            elif year == target_year - 2:
                phase = "syllabus_completion"
                label = "Syllabus completion and integrated practice"
                objectives = [
                    "Complete the first full syllabus pass, including optional or technical papers",
                    "Map available PYQs to every syllabus topic and identify low-coverage areas",
                    "Start structured answer writing and topic-wise timed tests",
                    "Integrate monthly current affairs with static syllabus topics",
                ]
            else:
                phase = "foundation"
                label = "Foundation and first-pass learning"
                objectives = [
                    "Build fundamentals and complete a baseline diagnostic",
                    "Study core GS and exam-specific technical subjects in a sequenced order",
                    "Create concise notes and a topic-wise PYQ map",
                    "Review progress quarterly and adjust the next year's study priorities",
                ]
            quarter_goals = [
                {"quarter": "Q1", "goal": objectives[0]},
                {"quarter": "Q2", "goal": objectives[1]},
                {"quarter": "Q3", "goal": objectives[2]},
                {"quarter": "Q4", "goal": objectives[3]},
            ]
            monthly_milestones = []
            for month in range(1, 13):
                quarter_index = (month - 1) // 3
                monthly_milestones.append({
                    "month": month,
                    "quarter": f"Q{quarter_index + 1}",
                    "milestone": objectives[quarter_index],
                    "checkpoint": (
                        "Review topic completion, PYQ accuracy, revision backlog and available study hours; "
                        "resequence the next month without deleting completed history."
                    ),
                    "suggested_assessment": "One timed sectional practice test plus a written error-log review.",
                })
            annual_milestone = {
                "outcome": label,
                "completion_gate": "Review verified syllabus coverage, topic mastery, PYQ coverage and mock-test trend.",
                "preserve_history": True,
            }
            years.append({"year": year, "phase": phase, "label": label, "quarter_goals": quarter_goals,
                          "monthly_milestones": monthly_milestones, "annual_milestone": annual_milestone,
                          "date_confidence": "official_dates_pending" if year == target_year else "roadmap_estimate"})
        official_events = []
        relevant_cycle_years = {target_year - 1, target_year}
        for notice in notices:
            if notice["exam_id"] != target["exam_id"]:
                continue
            date_values = [notice[field] for field in
                           ("notification_date","application_start_date","application_deadline","fee_deadline","exam_date")
                           if notice[field]]
            event_years = set()
            for value in date_values:
                try:
                    event_years.add(date.fromisoformat(value).year)
                except (TypeError, ValueError):
                    pass
            if event_years & relevant_cycle_years:
                official_events.append(dict(notice))
        roadmaps.append({
            "exam_id": target["exam_id"], "exam_name": target["name"],
            "short_name": target["short_name"], "target_attempt_year": target_year,
            "start_year": start_year, "years": years, "official_events": official_events,
            "notice": "Year and quarter objectives are planning estimates. Official notification, eligibility rules, application windows and exam dates take precedence; dates remain unknown until verified from the Commission.",
        })
    return {"configured": True, "current_year": current.year, "roadmaps": roadmaps}


def list_additional_attempts(database_path: str, user_id: int) -> list[dict]:
    with sqlite3.connect(database_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("""SELECT a.id,a.exam_id,e.short_name,e.name,a.attempt_year,a.priority,
            a.status,a.label,a.created_at,a.updated_at
            FROM candidate_exam_attempts a JOIN exam_catalog e ON e.exam_id=a.exam_id
            WHERE a.user_id=? ORDER BY a.attempt_year,a.priority,a.exam_id""",(user_id,)).fetchall()
    return [dict(row) for row in rows]


def save_additional_attempt(database_path: str, user_id: int, exam_id: str, attempt_year: int,
                            priority: int = 1, label: str = "") -> dict:
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(database_path) as conn:
        known = conn.execute("SELECT 1 FROM exam_catalog WHERE exam_id=?",(exam_id,)).fetchone()
        if not known:
            raise ValueError("Unknown examination target")
        conn.execute("""INSERT INTO candidate_exam_attempts
            (user_id,exam_id,attempt_year,priority,status,label,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?)
            ON CONFLICT(user_id,exam_id,attempt_year) DO UPDATE SET
            priority=excluded.priority,label=excluded.label,updated_at=excluded.updated_at""",
            (user_id,exam_id,attempt_year,priority,"planned",label.strip(),now,now))
        row=conn.execute("""SELECT id,exam_id,attempt_year,priority,status,label,created_at,updated_at
            FROM candidate_exam_attempts WHERE user_id=? AND exam_id=? AND attempt_year=?""",
            (user_id,exam_id,attempt_year)).fetchone()
        conn.commit()
    return dict(row)


def update_additional_attempt_status(database_path: str,user_id: int,attempt_id: int,status: str) -> dict:
    from datetime import datetime, timezone
    with sqlite3.connect(database_path) as conn:
        result=conn.execute("UPDATE candidate_exam_attempts SET status=?,updated_at=? WHERE id=? AND user_id=?",
            (status,datetime.now(timezone.utc).isoformat(),attempt_id,user_id))
        if result.rowcount!=1:
            raise LookupError("Attempt not found")
        row=conn.execute("SELECT id,exam_id,attempt_year,priority,status,label,created_at,updated_at FROM candidate_exam_attempts WHERE id=? AND user_id=?",
            (attempt_id,user_id)).fetchone()
        conn.commit()
    return dict(row)

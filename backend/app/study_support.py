"""Study packs attached to planner tasks: trusted learning links and formative practice.

The questions here are original practice items, not past-year questions. Resource links point
to official or stable educational publishers; syllabus-specific applicability is still cycle-aware.
"""
from __future__ import annotations

from urllib.parse import quote

RESOURCE_CATALOG = {
    "General Studies": [
        {"title": "NCERT textbooks (Classes VI–XII)", "url": "https://ncert.nic.in/textbook.php", "kind": "textbooks", "free": True},
        {"title": "Constitution of India — Legislative Department", "url": "https://legislative.gov.in/constitution-of-india/", "kind": "primary_source", "free": True},
    ],
    "History": [
        {"title": "NCERT textbooks — History", "url": "https://ncert.nic.in/textbook.php", "kind": "textbooks", "free": True},
        {"title": "National Archives of India", "url": "https://nationalarchives.nic.in/", "kind": "primary_source", "free": True},
    ],
    "Geography": [
        {"title": "NCERT textbooks — Geography", "url": "https://ncert.nic.in/textbook.php", "kind": "textbooks", "free": True},
        {"title": "India-WRIS water resources information system", "url": "https://indiawris.gov.in/wris/", "kind": "government_data", "free": True},
    ],
    "Economy": [
        {"title": "Economic Survey — Department of Economic Affairs", "url": "https://www.indiabudget.gov.in/economicsurvey/", "kind": "government_publication", "free": True},
        {"title": "Reserve Bank of India publications", "url": "https://www.rbi.org.in/Scripts/Publications.aspx", "kind": "government_publication", "free": True},
    ],
    "Environment": [
        {"title": "MoEFCC publications and reports", "url": "https://moef.gov.in/", "kind": "government_publication", "free": True},
        {"title": "India State of Forest Report — Forest Survey of India", "url": "https://fsi.nic.in/forest-report", "kind": "government_publication", "free": True},
    ],
    "Forestry": [
        {"title": "Forest Survey of India reports", "url": "https://fsi.nic.in/forest-report", "kind": "government_publication", "free": True},
        {"title": "ICFRE research and publications", "url": "https://icfre.gov.in/", "kind": "government_research", "free": True},
    ],
    "Geology": [
        {"title": "Geological Survey of India", "url": "https://www.gsi.gov.in/", "kind": "government_research", "free": True},
        {"title": "NCERT textbooks — Geography and related sciences", "url": "https://ncert.nic.in/textbook.php", "kind": "textbooks", "free": True},
    ],
    "Science and Technology": [
        {"title": "Department of Science and Technology", "url": "https://dst.gov.in/", "kind": "government_publication", "free": True},
        {"title": "NCERT textbooks — Science", "url": "https://ncert.nic.in/textbook.php", "kind": "textbooks", "free": True},
    ],
    "Ethics": [
        {"title": "Second Administrative Reforms Commission reports", "url": "https://darpg.gov.in/arc-reports", "kind": "government_report", "free": True},
        {"title": "Constitution of India — Legislative Department", "url": "https://legislative.gov.in/constitution-of-india/", "kind": "primary_source", "free": True},
    ],
    "CSAT": [
        {"title": "NCERT mathematics textbooks", "url": "https://ncert.nic.in/textbook.php", "kind": "textbooks", "free": True},
        {"title": "Official UPSC previous question papers", "url": "https://upsc.gov.in/examinations/previous-question-papers", "kind": "official_pyq_archive", "free": True},
    ],
    "Current Affairs": [
        {"title": "Press Information Bureau", "url": "https://pib.gov.in/", "kind": "official_current_affairs", "free": True},
        {"title": "PRS Legislative Research", "url": "https://prsindia.org/", "kind": "policy_explainer", "free": True},
    ],
}

QUESTION_BANK = {
    "General Studies": [
        {"prompt": "Which part of the Constitution contains the Directive Principles of State Policy?", "options": ["Part III", "Part IV", "Part IVA", "Part V"], "answer": 1, "explanation": "The Directive Principles are contained in Part IV (Articles 36–51)."},
        {"prompt": "The idea of the parliamentary system in India was primarily borrowed from which country?", "options": ["United States", "United Kingdom", "Canada", "Ireland"], "answer": 1, "explanation": "India adopted the parliamentary form of government primarily from the British constitutional system."},
        {"prompt": "Which constitutional body recommends the distribution of certain tax revenues between the Union and States?", "options": ["Election Commission", "Finance Commission", "NITI Aayog", "UPSC"], "answer": 1, "explanation": "Article 280 provides for the Finance Commission."},
    ],
    "History": [
        {"prompt": "The Permanent Settlement of Bengal was introduced in 1793 under which Governor-General?", "options": ["Warren Hastings", "Lord Cornwallis", "Lord Wellesley", "Lord Dalhousie"], "answer": 1, "explanation": "Lord Cornwallis introduced the Permanent Settlement in 1793."},
        {"prompt": "The Indian National Congress was founded in which year?", "options": ["1885", "1905", "1919", "1929"], "answer": 0, "explanation": "The Indian National Congress was founded in 1885."},
        {"prompt": "The Dandi March of 1930 was associated with which movement?", "options": ["Quit India", "Non-Cooperation", "Civil Disobedience", "Swadeshi"], "answer": 2, "explanation": "The salt march initiated the Civil Disobedience Movement."},
    ],
    "Geography": [
        {"prompt": "The Coriolis force is caused by which phenomenon?", "options": ["Earth's revolution", "Earth's rotation", "Gravitation of the Moon", "Ocean salinity"], "answer": 1, "explanation": "Earth's rotation causes the apparent deflection known as the Coriolis effect."},
        {"prompt": "Black cotton soil in India is commonly associated with which parent material?", "options": ["Basaltic lava", "Alluvial deposits", "Wind-blown loess", "Granite only"], "answer": 0, "explanation": "Regur soil is strongly associated with the weathering of Deccan Trap basalt."},
        {"prompt": "Which layer of the atmosphere contains most weather phenomena?", "options": ["Stratosphere", "Mesosphere", "Troposphere", "Thermosphere"], "answer": 2, "explanation": "Most clouds and weather processes occur in the troposphere."},
    ],
    "Economy": [
        {"prompt": "Repo rate is the rate at which:", "options": ["RBI lends short-term funds to banks against eligible securities", "Banks lend to RBI", "Government taxes imports", "Banks lend to households"], "answer": 0, "explanation": "The repo rate is the policy rate for RBI's lending to banks against eligible collateral."},
        {"prompt": "GDP at market prices measures:", "options": ["Only government output", "Value of final goods and services produced domestically, at market prices", "Only exports", "Household savings"], "answer": 1, "explanation": "GDP measures domestic production of final goods and services during a period."},
        {"prompt": "A sustained increase in the general price level is called:", "options": ["Deflation", "Disinflation", "Inflation", "Recession"], "answer": 2, "explanation": "Inflation is a sustained rise in the general price level."},
    ],
    "Environment": [
        {"prompt": "A biodiversity hotspot is identified using high endemism and what other key criterion?", "options": ["High rainfall only", "Substantial habitat loss", "High population density", "Low elevation"], "answer": 1, "explanation": "Hotspots combine high plant endemism with severe habitat loss."},
        {"prompt": "Which of these is an example of in-situ conservation?", "options": ["Seed bank", "Botanical garden", "National park", "Cryopreservation"], "answer": 2, "explanation": "In-situ conservation protects species in their natural habitats."},
        {"prompt": "The Ramsar Convention is primarily concerned with:", "options": ["Wetlands", "Ozone depletion", "Desertification", "Hazardous waste"], "answer": 0, "explanation": "The Ramsar Convention provides a framework for wetland conservation and wise use."},
    ],
    "Forestry": [
        {"prompt": "Silviculture is primarily concerned with:", "options": ["Cultivation and tending of forest crops", "Mining of forest minerals", "Wildlife disease treatment", "Urban road planning"], "answer": 0, "explanation": "Silviculture covers establishment, composition, growth and tending of forest stands."},
        {"prompt": "Which regeneration method generally relies on seed from retained parent trees?", "options": ["Clear felling without seed trees", "Shelterwood system", "Pollarding", "Coppicing only"], "answer": 1, "explanation": "Shelterwood systems retain mature trees to provide seed and shelter for regeneration."},
        {"prompt": "The principal objective of a working plan in forest management is to:", "options": ["Guide sustainable management over a defined period", "Maximise annual felling without limits", "Replace biodiversity surveys", "Set urban property taxes"], "answer": 0, "explanation": "A working plan guides regulated, sustainable management of a forest division."},
    ],
    "Geology": [
        {"prompt": "Which mineral defines hardness 10 on the Mohs scale?", "options": ["Quartz", "Corundum", "Diamond", "Topaz"], "answer": 2, "explanation": "Diamond is the hardest reference mineral on the Mohs scale."},
        {"prompt": "The rock cycle describes:", "options": ["Only volcanic activity", "Transformation among igneous, sedimentary and metamorphic rocks", "Only soil erosion", "Movement of ocean currents"], "answer": 1, "explanation": "The rock cycle describes processes that transform rocks among the three major groups."},
        {"prompt": "Which process turns loose sediments into sedimentary rock?", "options": ["Compaction and cementation", "Melting", "Sublimation", "Nuclear fusion"], "answer": 0, "explanation": "Lithification commonly occurs through compaction and cementation."},
    ],
    "Science and Technology": [
        {"prompt": "CRISPR-Cas systems are widely used for:", "options": ["Gene editing", "Satellite navigation", "Nuclear fission", "Desalination"], "answer": 0, "explanation": "CRISPR-Cas tools enable targeted genome editing."},
        {"prompt": "A semiconductor's electrical conductivity is generally between that of:", "options": ["A conductor and an insulator", "Two conductors", "Two insulators", "A superconductor and a vacuum"], "answer": 0, "explanation": "Semiconductors have conductivity between conductors and insulators, and it can be controlled."},
        {"prompt": "The main purpose of a vaccine is to:", "options": ["Provide immune-system training against a pathogen", "Kill all bacteria in the body", "Replace red blood cells", "Increase blood pressure"], "answer": 0, "explanation": "Vaccines train the immune system to recognise and respond to specific pathogens."},
    ],
    "Ethics": [
        {"prompt": "In public administration, probity most closely refers to:", "options": ["Integrity and upright conduct", "Speed alone", "Popularity", "Secrecy in all decisions"], "answer": 0, "explanation": "Probity means integrity, honesty and strong ethical standards in public life."},
        {"prompt": "A conflict of interest arises when:", "options": ["Private interests could improperly influence official duties", "A department has two meetings", "A policy has critics", "An officer follows a lawful order"], "answer": 0, "explanation": "A conflict exists where private interests may compromise impartial official judgement."},
        {"prompt": "Which is the strongest first step when an ethical dilemma has competing public interests?", "options": ["Identify stakeholders, facts and applicable duties", "Choose the fastest option", "Avoid documenting the decision", "Follow public opinion alone"], "answer": 0, "explanation": "Ethical analysis begins by clarifying facts, stakeholders, values and duties."},
    ],
    "CSAT": [
        {"prompt": "If 20% of a number is 48, what is the number?", "options": ["180", "200", "220", "240"], "answer": 3, "explanation": "48 ÷ 0.20 = 240."},
        {"prompt": "A train covers 150 km in 2.5 hours. Its average speed is:", "options": ["50 km/h", "55 km/h", "60 km/h", "65 km/h"], "answer": 2, "explanation": "Average speed = distance ÷ time = 150 ÷ 2.5 = 60 km/h."},
        {"prompt": "If all roses are flowers and some flowers fade quickly, which conclusion must follow?", "options": ["All roses fade quickly", "Some roses fade quickly", "All roses are flowers", "No roses fade quickly"], "answer": 2, "explanation": "Only the statement that all roses are flowers is logically guaranteed."},
    ],
    "Current Affairs": [
        {"prompt": "Which institution publishes the Economic Survey of India?", "options": ["Ministry of Finance", "Election Commission", "Supreme Court", "NITI Aayog alone"], "answer": 0, "explanation": "The Economic Survey is prepared by the Department of Economic Affairs, Ministry of Finance."},
        {"prompt": "A useful way to link a current-affairs issue to the static syllabus is to:", "options": ["Memorise headlines only", "Identify the institution, constitutional/legal basis and policy impact", "Ignore background concepts", "Use unverified social posts"], "answer": 1, "explanation": "Connecting current events with institutions, law, policy and outcomes improves analytical understanding."},
        {"prompt": "For a government scheme, which combination is most useful for exam notes?", "options": ["Launch year, nodal ministry, objectives, beneficiaries and implementation", "Only the slogan", "Only the logo", "Unverified estimates"], "answer": 0, "explanation": "These fields capture design, governance and implementation dimensions."},
    ],
}


def build_study_pack(subject: str, topic: str, exam_ids: list[str], task_type: str = "learn") -> dict:
    resources = RESOURCE_CATALOG.get(subject, RESOURCE_CATALOG["General Studies"])
    questions = QUESTION_BANK.get(subject, QUESTION_BANK["General Studies"])
    # Questions are deterministically shuffled by topic, without changing answer keys.
    offset = sum(ord(ch) for ch in topic) % len(questions)
    ordered = questions[offset:] + questions[:offset]
    exam_labels = {
        "upsc_cse": "UPSC CSE", "upsc_ifos": "UPSC IFoS",
        "uppsc_pcs": "UPPSC PCS", "uppsc_acf_rfo": "UPPSC ACF/RFO",
    }
    return {
        "topic": topic,
        "subject": subject,
        "exam_context": [exam_labels[x] for x in exam_ids if x in exam_labels],
        "study_resources": resources,
        "practice_test": {
            "title": f"{subject}: {topic} — quick practice",
            "question_count": len(ordered),
            "time_limit_minutes": 8,
            "question_origin": "PrepCompass original practice questions; not PYQs",
            "questions": [
                {"id": f"{subject.lower().replace(' ','-')}-{i+1}", "prompt": q["prompt"],
                 "options": q["options"], "correct_option": q["answer"],
                 "explanation": q["explanation"]}
                for i, q in enumerate(ordered)
            ],
        },
        "study_guidance": (
            "Read one core source, make a one-page note, then close the source and recall the main ideas."
            if task_type == "learn" else
            "Attempt the questions without notes, review every explanation, and record one weak subtopic."
        ),
        "resource_notice": "Links are free to access where the publisher makes them available. Check the applicable exam-cycle syllabus before treating a resource as compulsory.",
    }


def score_practice_test(questions: list[dict], answers: dict[str, int]) -> dict:
    if not isinstance(answers, dict):
        raise ValueError("Answers must be an object keyed by question id.")
    if not questions or len(questions) > 20:
        raise ValueError("Practice test must contain 1 to 20 questions.")
    correct = 0
    results = []
    for question in questions:
        question_id = question["id"]
        answer = answers.get(question_id)
        is_correct = isinstance(answer, int) and not isinstance(answer, bool) and answer == question["correct_option"]
        correct += int(is_correct)
        results.append({"question_id": question_id, "correct": is_correct,
                        "correct_option": question["correct_option"],
                        "explanation": question["explanation"]})
    return {"total": len(questions), "correct": correct, "incorrect": len(questions)-correct,
            "percentage": round(correct/len(questions)*100, 1), "results": results}


def ensure_study_support_schema(database_path: str) -> None:
    from app import db as sqlite3
    with sqlite3.connect(database_path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS study_pack_attempts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            task_id INTEGER NOT NULL REFERENCES plan_tasks(id) ON DELETE CASCADE,
            score INTEGER NOT NULL,
            total INTEGER NOT NULL,
            percentage REAL NOT NULL,
            answers_json TEXT NOT NULL,
            results_json TEXT NOT NULL,
            submitted_at TEXT NOT NULL
        )""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_study_pack_attempts_user_task ON study_pack_attempts(user_id,task_id,submitted_at)")
        db.commit()


def save_test_attempt(database_path: str, user_id: int, task_id: int, score: dict,
                      answers: dict[str, int]) -> dict:
    import json
    from datetime import datetime, timezone
    from app import db as sqlite3
    with sqlite3.connect(database_path) as db:
        cursor = db.execute("""INSERT INTO study_pack_attempts
            (user_id,task_id,score,total,percentage,answers_json,results_json,submitted_at)
            VALUES(?,?,?,?,?,?,?,?)""",
            (user_id, task_id, score["correct"], score["total"], score["percentage"],
             json.dumps(answers), json.dumps(score["results"]),
             datetime.now(timezone.utc).isoformat()))
        attempt_id = cursor.lastrowid
        db.commit()
    return {"attempt_id": attempt_id, **score}

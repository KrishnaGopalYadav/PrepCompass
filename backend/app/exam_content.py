"""Official exam-reference catalogue with explicit provenance and verification state."""
from __future__ import annotations
import json
from datetime import datetime, timezone
from app import db as sqlite3

EXAM_REFERENCES = [
 {"exam_id":"upsc_cse","kind":"question_paper_archive","title":"UPSC official question-paper archive","url":"https://www.upsc.gov.in/exam-documents/question-papers/","status":"official_index","notes":"Official archive index; each paper/cycle must be registered and checked individually."},
 {"exam_id":"upsc_cse","kind":"previous_exam_details","title":"UPSC previous examination details","url":"https://www.upsc.gov.in/previous-exam-details/","status":"official_index","notes":"Notifications, results, cut-offs and exam-document references."},
 {"exam_id":"upsc_ifos","kind":"question_paper_archive","title":"UPSC official question-paper archive","url":"https://www.upsc.gov.in/exam-documents/question-papers/","status":"official_index","notes":"Common Civil Services preliminary stage; IFoS-specific papers must retain their own stage and paper codes."},
 {"exam_id":"upsc_ifos","kind":"previous_exam_details","title":"UPSC previous examination details","url":"https://www.upsc.gov.in/previous-exam-details/","status":"official_index","notes":"Use the applicable IFoS notification for cycle-specific eligibility and scheme."},
 {"exam_id":"upsc_cse","kind":"answer_key_index","title":"UPSC previous exam details — question papers and answer keys","url":"https://www.upsc.gov.in/previous-exam-details/","status":"official_index","notes":"Official index; a key is not treated as available until its exact cycle-specific file is registered."},
 {"exam_id":"upsc_ifos","kind":"answer_key_index","title":"UPSC previous exam details — question papers and answer keys","url":"https://www.upsc.gov.in/previous-exam-details/","status":"official_index","notes":"Official index; verify IFoS and common preliminary stage separately."},
 {"exam_id":"uppsc_pcs","kind":"question_paper_archive","title":"UPPSC previous question papers","url":"https://uppsc.pariksha.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues","status":"official_index","notes":"Official UPPSC previous-paper portal; verify year, stage and paper before tagging."},
 {"exam_id":"uppsc_pcs","kind":"notification_index","title":"UPPSC official portal","url":"https://uppsc.up.nic.in/","status":"official_index","notes":"Use the cycle-specific notification as the authority for scheme and eligibility."},
 {"exam_id":"uppsc_pcs","kind":"answer_key_index","title":"UPPSC previous question papers and answer-key portal","url":"https://uppsc.pariksha.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues","status":"official_index","notes":"Register exact key files by exam cycle when the commission publishes them."},
 {"exam_id":"uppsc_acf_rfo","kind":"question_paper_archive","title":"UPPSC previous question papers","url":"https://uppsc.pariksha.nic.in/OuterPages/PreQuesPapers.aspx?ID=PrevQues","status":"official_index","notes":"Includes historical ACF/RFO papers; preserve the recruitment cycle and optional-subject distinction."},
 {"exam_id":"uppsc_acf_rfo","kind":"notification_index","title":"UPPSC official portal","url":"https://uppsc.up.nic.in/","status":"official_index","notes":"Subject eligibility and paper scheme vary by notification; do not infer from another cycle."},
]

def ensure_exam_content_schema(path):
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS exam_official_references(
            id INTEGER PRIMARY KEY AUTOINCREMENT, exam_id TEXT NOT NULL REFERENCES exam_catalog(exam_id),
            reference_type TEXT NOT NULL,title TEXT NOT NULL,source_url TEXT NOT NULL,
            verification_status TEXT NOT NULL,notes TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL, UNIQUE(exam_id,reference_type,source_url))""")
        db.execute("""CREATE TABLE IF NOT EXISTS exam_paper_references(
            id INTEGER PRIMARY KEY AUTOINCREMENT,exam_id TEXT NOT NULL REFERENCES exam_catalog(exam_id),
            cycle_year INTEGER NOT NULL,stage TEXT NOT NULL,paper_code TEXT NOT NULL,title TEXT NOT NULL,
            document_url TEXT NOT NULL,answer_key_url TEXT,answer_key_status TEXT NOT NULL DEFAULT 'not_available',
            source_reference_id INTEGER REFERENCES exam_official_references(id),
            verification_status TEXT NOT NULL DEFAULT 'pending_review',notes TEXT NOT NULL DEFAULT '',
            UNIQUE(exam_id,cycle_year,stage,paper_code))""")
        db.execute("""CREATE TABLE IF NOT EXISTS exam_structure_catalog(
            id INTEGER PRIMARY KEY AUTOINCREMENT,exam_id TEXT NOT NULL REFERENCES exam_catalog(exam_id),
            cycle_year INTEGER NOT NULL,stage TEXT NOT NULL,paper_code TEXT NOT NULL,title TEXT NOT NULL,
            marks INTEGER,duration_minutes INTEGER,qualifying BOOLEAN,negative_marking TEXT,
            source_url TEXT NOT NULL,verification_status TEXT NOT NULL DEFAULT 'pending_review',
            notes TEXT NOT NULL DEFAULT '',UNIQUE(exam_id,cycle_year,stage,paper_code))""")
        db.execute("""CREATE TABLE IF NOT EXISTS exam_topic_mappings(
            id INTEGER PRIMARY KEY AUTOINCREMENT,exam_id TEXT NOT NULL REFERENCES exam_catalog(exam_id),
            topic_id TEXT NOT NULL,stage TEXT NOT NULL,subject TEXT NOT NULL DEFAULT '',
            mapping_source_url TEXT NOT NULL,confidence REAL NOT NULL DEFAULT 0.5,
            verification_status TEXT NOT NULL DEFAULT 'pending_review',
            UNIQUE(exam_id,topic_id,stage,subject))""")
        now=datetime.now(timezone.utc).isoformat()
        for item in EXAM_REFERENCES:
            db.execute("""INSERT OR IGNORE INTO exam_official_references
                (exam_id,reference_type,title,source_url,verification_status,notes,created_at)
                VALUES(?,?,?,?,?,?,?)""",(item["exam_id"],item["kind"],item["title"],item["url"],item["status"],item["notes"],now))
        # Verified direct UPSC PDF links (2026 common CSE/IFoS preliminary papers).
        paper_rows=[]
        for exam_id in ("upsc_cse","upsc_ifos"):
            paper_rows.extend([
             (exam_id,2026,"prelims","GS-I","Civil Services (Preliminary) Examination 2026 — General Studies Paper I","https://upsc.gov.in/uploads/2026/07/QP_CSP_2026_GENERAL_STUDIES_PAPER-I_25052026.pdf","official_archive_link","Official UPSC PDF; the IFoS preliminary stage is common with CSE."),
             (exam_id,2026,"prelims","GS-II","Civil Services (Preliminary) Examination 2026 — General Studies Paper II","https://upsc.gov.in/uploads/2026/07/QP_CSP_2026_GENERAL_STUDIES_PAPER-II_25052026.pdf","official_archive_link","Official UPSC PDF; common preliminary paper for CSE and IFoS.")
            ])
        # Direct UPSC PDFs for the 2025 CSE Mains GS and Essay papers.
        cse_2025_mains=[
         ("GS-I","Civil Services (Main) Examination 2025 — General Studies Paper I","https://www.upsc.gov.in/uploads/2026/07/general-studies-paper-i-1-1.pdf"),
         ("GS-II","Civil Services (Main) Examination 2025 — General Studies Paper II","https://www.upsc.gov.in/uploads/2026/07/general-studies-paper-ii-1-1.pdf"),
         ("GS-III","Civil Services (Main) Examination 2025 — General Studies Paper III","https://upsc.gov.in/uploads/2026/07/general-studies-paper-iii-9.pdf"),
         ("GS-IV","Civil Services (Main) Examination 2025 — General Studies Paper IV","https://www.upsc.gov.in/uploads/2026/07/general-studies-paper-iv-9.pdf"),
         ("Essay","Civil Services (Main) Examination 2025 — Essay","https://www.upsc.gov.in/uploads/2026/07/essay-9.pdf"),
        ]
        for code,title,url in cse_2025_mains:
            paper_rows.append(("upsc_cse",2025,"mains",code,title,url,"official_archive_link",
                               "Direct official UPSC PDF; paper title and document code checked against the published paper."))
        # UPSC 2025 official Preliminary GS-I PDF; common screening paper for CSE and IFoS.
        upsc_2025_prelims = [
            ("upsc_cse", 2025, "prelims", "GS-I",
             "Civil Services (Preliminary) Examination 2025 — General Studies Paper I",
             "https://upsc.gov.in/uploads/2026/07/QP-CSP-25-GENERAL-STUDIES-PAPER-I-26052025.pdf",
             "official_archive_link", "Direct official UPSC PDF; 100 MCQs, 200 marks, two hours."),
            ("upsc_ifos", 2025, "prelims", "GS-I",
             "Civil Services (Preliminary) Examination 2025 — General Studies Paper I",
             "https://upsc.gov.in/uploads/2026/07/QP-CSP-25-GENERAL-STUDIES-PAPER-I-26052025.pdf",
             "official_archive_link", "Common Civil Services preliminary screening paper for IFoS."),
        ]
        paper_rows.extend(upsc_2025_prelims)
        # UPPSC 2025 PCS papers are exact View/Download targets from its official archive.
        uppsc_links=[
         ("GS-I","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMeEOcXX5fXRQ="),
         ("GS-II","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMcrWBm1xc0qu="),
         ("GS-III","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMY8XR2QQwkL%2F="),
         ("GS-IV","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMUB5jOIIY042="),
         ("GS-V","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMdFQTZHshuCb="),
         ("GS-VI","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagkMf7I19LrklZnGHtZ8ECK4="),
         ("Hindi","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMSLS9fgLrCrG="),
         ("Essay","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagl6lUEN3gefMaf5AyAhknxO="),
         ("Prelims-GS-I","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagkkSr8SRVPayUNByQmkPMq%2F="),
         ("Prelims-GS-II","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBagkkSr8SRVPayYMs65%2FTZiCj="),
        ]
        for code,url in uppsc_links:
            stage="prelims" if code.startswith("Prelims-") else "mains"
            title=("Combined State / Upper Subordinate Services PCS Mains Examination 2025 — "+code) if stage=="mains" else ("Combined State / Upper Subordinate Services PCS Preliminary Examination 2025 — "+code)
            paper_rows.append(("uppsc_pcs",2025,stage,code,title,url,"pending_review","Official UPPSC View/Download target; confirm the file resolves before marking verified."))
        acf_links=[
         ("GS-I","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBaglVcmYgnS5bya106YnFmCH5="),
         ("GS-II","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBaglVcmYgnS5byd9w42AD7oiX="),
         ("Hindi-Essay","https://uppsc.pariksha.nic.in/Open_PDF.aspx?I4PnQ0tBaglToDUqS46zDiw3cVGdOEGs="),
        ]
        for code,url in acf_links:
            title="UPPSC Assistant Conservator of Forest / Range Forest Officer 2021 — "+code
            paper_rows.append(("uppsc_acf_rfo",2021,"mains",code,title,url,"pending_review","Official UPPSC archive target; the endpoint redirects or is blocked by automated retrieval, so confirm the PDF manually."))
        for exam_id,year,stage,code,title,url,status,note in paper_rows:
            db.execute("""INSERT OR IGNORE INTO exam_paper_references
                (exam_id,cycle_year,stage,paper_code,title,document_url,answer_key_status,verification_status,notes)
                VALUES(?,?,?,?,?,?,?,?,?)""",(exam_id,year,stage,code,title,url,"not_available",status,note))
        # Explicit, cycle-scoped paper structure. Only source-backed values are populated.
        for exam_id in ("upsc_cse","upsc_ifos"):
            for code,title,url in [
             ("GS-I","Civil Services (Preliminary) 2026 — General Studies Paper I","https://upsc.gov.in/uploads/2026/07/QP_CSP_2026_GENERAL_STUDIES_PAPER-I_25052026.pdf"),
             ("GS-II","Civil Services (Preliminary) 2026 — General Studies Paper II","https://upsc.gov.in/uploads/2026/07/QP_CSP_2026_GENERAL_STUDIES_PAPER-II_25052026.pdf")]:
                db.execute("""INSERT OR IGNORE INTO exam_structure_catalog
                    (exam_id,cycle_year,stage,paper_code,title,marks,duration_minutes,qualifying,negative_marking,source_url,verification_status,notes)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(exam_id,2026,"prelims",code,title,200,120,code=="GS-II","one-third of marks assigned to the question",url,"official_paper_verified","IFoS uses the common Civil Services Preliminary screening examination."))
        for code,title,url in cse_2025_mains:
            db.execute("""INSERT OR IGNORE INTO exam_structure_catalog
                (exam_id,cycle_year,stage,paper_code,title,marks,duration_minutes,qualifying,source_url,verification_status,notes)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)""",("upsc_cse",2025,"mains",code,title,250,180,False,url,
                "official_paper_verified","Official UPSC 2025 Civil Services Main paper; three-hour, 250-mark paper."))
        upsc_2025_prelims_structure = [
            ("upsc_cse", "Civil Services (Preliminary) 2025 — General Studies Paper I"),
            ("upsc_ifos", "Civil Services (Preliminary) 2025 — General Studies Paper I"),
        ]
        for exam_id, title in upsc_2025_prelims_structure:
            db.execute("""INSERT OR IGNORE INTO exam_structure_catalog
                (exam_id,cycle_year,stage,paper_code,title,marks,duration_minutes,qualifying,negative_marking,source_url,verification_status,notes)
                VALUES(?,2025,'prelims','GS-I',?,200,120,FALSE,'one-third of marks assigned to the question',?,'official_paper_verified',?)""",
                (exam_id,title,"https://upsc.gov.in/uploads/2026/07/QP-CSP-25-GENERAL-STUDIES-PAPER-I-26052025.pdf",
                 "Official UPSC question paper; common CSE/IFoS preliminary screening paper."))
        for code,url in uppsc_links:
            stage="mains" if code.startswith("GS-") else "prelims"
            db.execute("""INSERT OR IGNORE INTO exam_structure_catalog
                (exam_id,cycle_year,stage,paper_code,title,source_url,verification_status,notes)
                VALUES(?,?,?,?,?,?,?,?)""",("uppsc_pcs",2025,stage,code,code,url,"pending_review","UPPSC official archive target; cycle-specific marks and duration require notification-level verification."))
        for code,url in acf_links:
            db.execute("""INSERT OR IGNORE INTO exam_structure_catalog
                (exam_id,cycle_year,stage,paper_code,title,source_url,verification_status,notes)
                VALUES(?,?,?,?,?,?,?,?)""",("uppsc_acf_rfo",2021,"mains",code,code,url,"pending_review","UPPSC official archive target; optional-subject paper coverage must be checked against the 2021 notification."))
        # Mirror the existing syllabus tree into explicit, reviewable exam/topic crosswalks.
        try:
            nodes=db.execute("""SELECT n.exam_id,n.node_id,n.stage,n.title,s.document_url,s.verification_status
                FROM syllabus_nodes n JOIN syllabus_sources s ON s.source_id=n.source_id""").fetchall()
            for node in nodes:
                status="verified" if str(node[5]).lower() in ("verified","official_verified") else "pending_review"
                db.execute("""INSERT OR IGNORE INTO exam_topic_mappings
                    (exam_id,topic_id,stage,subject,mapping_source_url,confidence,verification_status)
                    VALUES(?,?,?,?,?,?,?)""",(node[0],node[1],node[2],node[3],node[4] or "",0.75,status))
        except sqlite3.Error:
            pass

def exam_reference_report(path, start_year=None, end_year=None):
    """Return provenance records plus explicit per-cycle paper/answer-key coverage."""
    from datetime import date
    end_year = int(end_year or date.today().year)
    start_year = int(start_year or end_year - 4)
    if start_year > end_year or end_year - start_year > 10:
        raise ValueError("Coverage window must be ordered and no longer than 11 years.")
    with sqlite3.connect(path) as db:
        db.row_factory=sqlite3.Row
        refs=[dict(r) for r in db.execute("SELECT * FROM exam_official_references ORDER BY exam_id,reference_type")]
        papers=[dict(r) for r in db.execute("SELECT exam_id,cycle_year,stage,paper_code,title,document_url,answer_key_url,answer_key_status,verification_status FROM exam_paper_references ORDER BY cycle_year DESC,exam_id,stage,paper_code")]
        maps=[dict(r) for r in db.execute("SELECT exam_id,stage,COUNT(*) mapping_count FROM exam_topic_mappings GROUP BY exam_id,stage")]
        structures=[dict(r) for r in db.execute("SELECT exam_id,cycle_year,stage,paper_code,title,marks,duration_minutes,qualifying,negative_marking,source_url,verification_status FROM exam_structure_catalog ORDER BY cycle_year DESC,exam_id,stage,paper_code")]
    exam_labels={
        "upsc_cse":"UPSC Civil Services Examination",
        "upsc_ifos":"UPSC Indian Forest Service",
        "uppsc_pcs":"UPPSC Combined State / Upper Subordinate Services",
        "uppsc_acf_rfo":"UPPSC Assistant Conservator of Forest / Range Forest Officer",
    }
    coverage=[]
    for exam_id,label in exam_labels.items():
        exam_papers=[p for p in papers if p["exam_id"]==exam_id]
        years=list(range(start_year,end_year+1)) if exam_id!="uppsc_acf_rfo" else sorted({p["cycle_year"] for p in exam_papers})
        cycles=[]
        for year in years:
            rows=[p for p in exam_papers if p["cycle_year"]==year]
            verified=[p for p in rows if p["verification_status"] in {"official_archive_link","official_publisher","verified","official_document"}]
            keys=[p for p in rows if p.get("answer_key_url") and p.get("answer_key_status") not in {"not_available","pending",""}]
            if not rows: status="not_registered"
            elif len(verified)==len(rows): status="verified"
            else: status="pending_review"
            cycles.append({
                "cycle_year":year,"expected_cycle":exam_id!="uppsc_acf_rfo",
                "registered_papers":len(rows),"verified_papers":len(verified),
                "answer_keys_available":len(keys),"status":status,
                "papers":[{"stage":p["stage"],"paper_code":p["paper_code"],"title":p["title"],
                           "verification_status":p["verification_status"],
                           "answer_key_status":p["answer_key_status"],
                           "answer_key_available":bool(p.get("answer_key_url"))} for p in rows],
            })
        coverage.append({
            "exam_id":exam_id,"exam_name":label,"cycle_expectation":"annual_window" if exam_id!="uppsc_acf_rfo" else "event_driven",
            "start_year":start_year,"end_year":end_year,"cycles":cycles,
            "registered_cycles":sum(1 for c in cycles if c["registered_papers"]),
            "registered_papers":sum(c["registered_papers"] for c in cycles),
            "verified_papers":sum(c["verified_papers"] for c in cycles),
            "answer_keys_available":sum(c["answer_keys_available"] for c in cycles),
            "not_registered_cycles":sum(1 for c in cycles if c["status"]=="not_registered"),
        })
    return {"references":refs,"paper_records":papers,"exam_structure":structures,
            "topic_mapping_coverage":maps,"paper_coverage":coverage,
            "notice":"A not_registered cycle means no paper record is currently in PrepCompass; it does not mean the publisher has no paper. A paper is verified only after its cycle-specific document is checked. ACF/RFO coverage is event-driven; annual cycles are not assumed."}

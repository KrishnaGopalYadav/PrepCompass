import json
import sqlite3

from app.current_affairs_relevance import (
    CLASSIFIER_VERSION,
    classify_current_affairs,
    relevance_engine_status,
)


def _db(path):
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE syllabus_sources(source_id TEXT PRIMARY KEY,title TEXT,document_url TEXT,verification_status TEXT,cycle_year INTEGER)""")
        db.execute("INSERT INTO syllabus_sources VALUES('cse-pre','CSE official syllabus','https://upsc.gov.in/cse.pdf','official_publisher',2026)")
        db.execute("INSERT INTO syllabus_sources VALUES('cse-gs3','CSE official syllabus','https://upsc.gov.in/cse.pdf','official_publisher',2026)")
        db.execute("INSERT INTO syllabus_sources VALUES('ifos-pre','IFoS official rules','https://egazette.gov.in/ifos.pdf','official_publisher',2026)")
        db.execute("INSERT INTO syllabus_sources VALUES('ifos-forest','IFoS official rules','https://egazette.gov.in/ifos.pdf','official_publisher',2026)")
        db.execute("INSERT INTO syllabus_sources VALUES('pcs-pre','UPPSC notice copy','https://uppsc.up.nic.in/notice.pdf','official_document_copy_mirrored',2025)")
        db.execute("INSERT INTO syllabus_sources VALUES('pcs-gs3','UPPSC notice copy','https://uppsc.up.nic.in/notice.pdf','official_document_copy_mirrored',2025)")
        db.execute("INSERT INTO syllabus_sources VALUES('pcs-gs6','UPPSC notice copy','https://uppsc.up.nic.in/notice.pdf','official_document_copy_mirrored',2025)")
        db.execute("INSERT INTO syllabus_sources VALUES('pcs26-pre','UPPSC PCS 2026 mirrored notice','https://sdsvm.in/pcs-2026.pdf','official_document_copy_mirrored',2026)")
        db.execute("INSERT INTO syllabus_sources VALUES('acf-pre','UPPSC notice copy','https://uppsc.up.nic.in/notice.pdf','official_document_copy_mirrored',2025)")
        db.execute("INSERT INTO syllabus_sources VALUES('acf-opt','UPPSC notice copy','https://uppsc.up.nic.in/notice.pdf','official_document_copy_mirrored',2025)")
        db.execute("""CREATE TABLE syllabus_nodes(
            node_id TEXT PRIMARY KEY,exam_id TEXT,source_id TEXT,stage TEXT,paper_code TEXT,
            title TEXT,description TEXT,source_locator TEXT,sort_order INTEGER DEFAULT 0,
            taxonomy_topic_id TEXT DEFAULT '')""")
        db.execute("""CREATE TABLE resource_documents(
            id INTEGER PRIMARY KEY,exam_id TEXT,cycle_year INTEGER,stage TEXT,paper_code TEXT)""")
        db.execute("""CREATE TABLE pyq_questions(
            id INTEGER PRIMARY KEY,document_id INTEGER,question_text TEXT,topic_ids_json TEXT,review_status TEXT)""")
        nodes = [
            ("cse-pre-environment","upsc_cse","cse-pre","preliminary","GS-I","Environment, Biodiversity and Climate Change"),
            ("cse-mains-gs3","upsc_cse","cse-gs3","mains","GS-III","Biodiversity, Environment and Climate"),
            ("ifos-pre-gs1","upsc_ifos","ifos-pre","preliminary","CSE Prelims GS-I","Civil Services Preliminary General Studies"),
            ("ifos-forestry","upsc_ifos","ifos-forest","mains","Optional: Forestry","Forestry"),
            ("ifos-forestry-protect","upsc_ifos","ifos-forest","mains","Forestry Paper II","Forest protection and wildlife biology"),
            ("pcs-pre-gs1","uppsc_pcs","pcs-pre","preliminary","GS-I","General Studies"),
            ("pcs26-pre-environment","uppsc_pcs","pcs26-pre","preliminary","GS-I","Environmental Ecology, Biodiversity and Climate Change"),
            ("pcs-mains-gs3","uppsc_pcs","pcs-gs3","mains","GS-III","Economy, agriculture, science and environment"),
            ("pcs-mains-gs6","uppsc_pcs","pcs-gs6","mains","GS-VI","Uttar Pradesh economy, forestry and environment"),
            ("acf-pre-gs1","uppsc_acf_rfo","acf-pre","preliminary","GS-I","Common preliminary General Studies"),
            ("acf-main-optional-subject-1","uppsc_acf_rfo","acf-opt","mains","Papers IV and V","Optional Subject 1"),
        ]
        for node_id,exam,source,stage,paper,title in nodes:
            db.execute("""INSERT INTO syllabus_nodes
                (node_id,exam_id,source_id,stage,paper_code,title,description,source_locator)
                VALUES(?,?,?,?,?,?,?,?)""",
                (node_id,exam,source,stage,paper,title,title+" official syllabus description","Official notice appendix"))
        db.execute("""INSERT INTO syllabus_nodes
            (node_id,exam_id,source_id,stage,paper_code,title,description,source_locator,taxonomy_topic_id)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            ("ifos-geology-groundwater","upsc_ifos","ifos-forest","mains","Geology Paper I",
             "Groundwater, aquifers and hydraulic properties","Groundwater aquifers and recharge",
             "IFoS 2026 official syllabus editorial study subdivision","ifos.geology.groundwater_aquifers"))
        db.execute("""INSERT INTO syllabus_nodes
            (node_id,exam_id,source_id,stage,paper_code,title,description,source_locator,taxonomy_topic_id)
            VALUES(?,?,?,?,?,?,?,?,?)""",
            ("ifos-geology-plate","upsc_ifos","ifos-forest","mains","Geology Paper I",
             "Plate tectonics and global geodynamics","Plate tectonics and subduction",
             "IFoS 2026 official syllabus editorial study subdivision","ifos.geology.plate_tectonics"))
        db.execute("INSERT INTO resource_documents VALUES(1,'upsc_cse',2024,'preliminary','GS-I')")
        db.execute("INSERT INTO resource_documents VALUES(2,'upsc_cse',2025,'mains','GS-III')")
        db.execute("INSERT INTO pyq_questions VALUES(1,1,?,?, 'approved')",
                   ("Which factors influence wildlife habitat and biodiversity conservation?",json.dumps(["gs.environment.biodiversity"])))
        db.execute("INSERT INTO pyq_questions VALUES(2,2,?,?, 'approved')",
                   ("Discuss ecosystem protection, species conservation and habitat corridors.",json.dumps(["gs.environment.biodiversity"])))
        db.execute("INSERT INTO pyq_questions VALUES(3,2,?,?, 'pending_review')",
                   ("Unreviewed protected area and wildlife corridor question.",json.dumps(["gs.environment.biodiversity"])))
    return str(path)


def test_classifier_uses_official_syllabus_nodes_and_approved_pyq_evidence(tmp_path):
    path = _db(tmp_path / "relevance.db")
    result = classify_current_affairs(
        path,
        "Uttar Pradesh expands tiger reserve and forest habitat conservation",
        "The wildlife programme supports biodiversity, habitat protection and forest management.",
        ["upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"],
    )

    assert result["classifier_version"] == CLASSIFIER_VERSION
    assert {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"} <= set(result["exam_ids"])
    ifos = result["exam_contexts"]["upsc_ifos"]
    cse = result["exam_contexts"]["upsc_cse"]
    biodiversity = next(x for x in cse["evidence"]["topics"] if x["topic_id"] == "gs.environment.biodiversity")
    assert biodiversity["pyq_support_count"] == 2
    assert biodiversity["pyq_year_counts"] == {2024: 1, 2025: 1}
    assert "ifos-pre-gs1" in ifos["syllabus_node_ids"]
    assert any(x["source_locator"] == "Official notice appendix" and x["source_document_url"].startswith("https://")
               for x in ifos["evidence"]["syllabus_nodes"])
    assert ifos["stage_relevance"]
    assert "not a prediction" in ifos["exam_note"]


def test_classifier_respects_source_exam_scope_and_maps_rbi_to_gs_papers(tmp_path):
    path = _db(tmp_path / "economy.db")
    result = classify_current_affairs(
        path,
        "RBI changes repo rate under monetary policy framework",
        "The central bank decision addresses inflation, banking liquidity and credit conditions.",
        ["upsc_cse", "uppsc_pcs"],
    )
    assert set(result["exam_ids"]) == {"upsc_cse", "uppsc_pcs"}
    assert any(x.startswith("gs.economy.") for x in result["exam_contexts"]["upsc_cse"]["topic_ids"])
    assert "cse-mains-gs3" in result["exam_contexts"]["upsc_cse"]["syllabus_node_ids"]
    assert "pcs-mains-gs3" in result["exam_contexts"]["uppsc_pcs"]["syllabus_node_ids"]


def test_unapproved_pyqs_do_not_influence_classifier_profiles(tmp_path):
    path = _db(tmp_path / "review.db")
    result = classify_current_affairs(
        path,
        "Wildlife corridor and protected habitat conservation",
        "Biodiversity protection supports species recovery.",
        ["upsc_cse"],
    )
    biodiversity = next(x for x in result["exam_contexts"]["upsc_cse"]["evidence"]["topics"]
                        if x["topic_id"] == "gs.environment.biodiversity")
    assert biodiversity["pyq_support_count"] == 2


def test_relevance_status_reports_per_exam_evidence_coverage(tmp_path):
    path = _db(tmp_path / "status.db")
    result = relevance_engine_status(path)
    assert result["classifier_version"] == CLASSIFIER_VERSION
    assert result["exams"]["upsc_cse"]["syllabus_node_count"] == 2
    assert result["exams"]["upsc_cse"]["approved_pyq_question_count"] == 2
    assert result["exams"]["upsc_cse"]["approved_topic_tagged_pyq_question_count"] == 2
    assert result["exams"]["upsc_cse"]["registered_pyq_paper_count"] == 2
    assert result["exams"]["upsc_ifos"]["approved_pyq_question_count"] == 0


def test_ifos_geology_current_affairs_uses_granular_topic_and_syllabus_node_evidence(tmp_path):
    path = _db(tmp_path / "ifos-geology-relevance.db")
    result = classify_current_affairs(
        path,
        "Groundwater aquifer recharge programme expands monitoring of regional aquifers",
        "The initiative improves groundwater exploration, aquifer mapping and sustainable groundwater management.",
        ["upsc_ifos"],
    )
    context = result["exam_contexts"]["upsc_ifos"]
    assert "ifos.geology.groundwater_aquifers" in context["topic_ids"]
    assert "ifos-geology-groundwater" in context["syllabus_node_ids"]
    topic = next(item for item in context["evidence"]["topics"]
                 if item["topic_id"] == "ifos.geology.groundwater_aquifers")
    assert topic["syllabus_nodes"][0]["source_locator"].startswith("IFoS 2026")
    assert {node["node_id"] for node in topic["syllabus_nodes"]} == {"ifos-geology-groundwater"}


def test_pcs_2026_syllabus_nodes_are_used_for_current_affairs_evidence(tmp_path):
    path = _db(tmp_path / "pcs-2026-relevance.db")
    result = classify_current_affairs(
        path,
        "Uttar Pradesh expands biodiversity conservation and ecosystem restoration",
        "The state programme focuses on climate resilience, ecological restoration and protected habitats.",
        ["uppsc_pcs"],
    )
    context = result["exam_contexts"]["uppsc_pcs"]
    assert "pcs26-pre-environment" in context["syllabus_node_ids"]
    assert any(item["source_cycle_year"] == 2026 for item in context["evidence"]["syllabus_nodes"])

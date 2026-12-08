from app.base_materials import (
    auto_map_syllabus_nodes, base_material_coverage, get_base_material_topic,
    list_base_materials, suggest_syllabus_topic_ids,

)


def test_base_material_catalog_is_populated_and_exam_aware():
    coverage = base_material_coverage()
    assert coverage["topic_count"] >= 140
    assert coverage["domain_count"] >= 13
    assert coverage["source_count"] >= 70
    for exam_id in ("upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"):
        assert coverage["exams"][exam_id]["topic_count"] > 0
        assert coverage["exams"][exam_id]["topics_with_resources"] > 0
        assert coverage["exams"][exam_id]["assessment_blueprints"] == 1


def test_base_material_topic_returns_study_sequence_and_sources():
    result = get_base_material_topic("ifos.geology.plate_tectonics")
    assert result is not None
    assert result["study_sequence"]
    assert result["resources"]
    assert any(source["id"] == "gsi-geoscience" for source in result["resources"])


def test_base_material_filters_by_exam_and_query():
    result = list_base_materials(exam_id="upsc_ifos", query="silviculture")
    assert result["count"] > 0
    assert all("upsc_ifos" in item["exam_ids"] for item in result["items"])
    assert all("silviculture" in (item["title"] + " " + item["domain"]).lower()
               for item in result["items"])


def test_syllabus_classifier_maps_text_to_taxonomy_without_user_input():
    results = suggest_syllabus_topic_ids(
        "Constitutional framework and fundamental rights",
        "Constitutional amendments, directive principles and fundamental duties.",
        "upsc_cse", "GS-II"
    )
    assert results
    assert results[0]["topic_id"] == "gs.polity_governance.constitution"


def test_syllabus_nodes_are_automatically_crosswalked(tmp_path):
    path = tmp_path / "syllabus.db"
    import sqlite3
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE syllabus_nodes(
            node_id TEXT PRIMARY KEY, exam_id TEXT, stage TEXT, paper_code TEXT,
            title TEXT, description TEXT, node_type TEXT, taxonomy_topic_id TEXT DEFAULT ''
        )""")
        db.execute("""INSERT INTO syllabus_nodes VALUES(
            'test-polity','upsc_cse','mains','GS-II',
            'Constitutional framework','Fundamental rights and constitutional amendments.',
            'subtopic',''
        )""")
    result = auto_map_syllabus_nodes(str(path))
    assert result["mapped_nodes"] == 1
    with sqlite3.connect(path) as db:
        mapped = db.execute("SELECT taxonomy_topic_id FROM syllabus_nodes WHERE node_id='test-polity'").fetchone()[0]
        count = db.execute("SELECT COUNT(*) FROM syllabus_node_auto_mappings").fetchone()[0]
    assert mapped == "gs.polity_governance.constitution"
    assert count >= 1


def test_domain_specific_sources_are_attached_to_each_topic():
    geology = get_base_material_topic("ifos.geology.plate_tectonics")
    assert geology is not None
    source_ids = {source["id"] for source in geology["resources"]}
    assert "gsi-geoscience" in source_ids
    assert "isro" in source_ids
    assert any("Geological Survey of India" in source["title"] for source in geology["resources"])

    forests = get_base_material_topic("gs.environment.forests")
    forest_sources = {source["id"] for source in forests["resources"]}
    assert {"moefcc", "fsi-isfr", "icfre-nirantar"} <= forest_sources


def test_base_material_search_includes_learning_guidance_and_source_names():
    result = list_base_materials(query="Geological Survey of India")
    assert result["count"] > 0
    assert any(item["domain_id"] == "ifos.geology" for item in result["items"])


def test_runtime_source_registry_includes_base_material_sources(tmp_path):
    from app.resource_catalog import ensure_resource_schema, list_sources
    path = str(tmp_path / "sources.db")
    ensure_resource_schema(path)
    sources = list_sources(path)
    assert len(sources) >= 58
    source_ids = {source["source_id"] for source in sources}
    assert {"ignou-egyankosh", "gsi-geoscience", "up-forest", "cgwb"} <= source_ids



def test_exam_assessment_blueprints_are_returned_with_cycle_safety():
    expected = {
        "upsc_cse": {"cse-prelims-gs", "cse-csat", "cse-mains-gs", "cse-full-mock"},
        "upsc_ifos": {"ifos-common-prelims", "ifos-forestry-optional", "ifos-geology-optional"},
        "uppsc_pcs": {"pcs-prelims-gs", "pcs-mains-gs", "pcs-hindi-essay"},
        "uppsc_acf_rfo": {"acf-rfo-screening", "acf-rfo-forestry", "acf-rfo-up-cases"},
    }
    for exam_id, expected_ids in expected.items():
        result = list_base_materials(exam_id=exam_id, limit=1)
        assert result["assessment_blueprint_count"] == 1
        blueprint = result["assessment_blueprints"][0]
        assert blueprint["exam_id"] == exam_id
        actual = {item["id"] for item in blueprint["test_blueprints"]}
        assert expected_ids <= actual
        policy = blueprint["pattern_policy"].lower()
        assert any(term in policy for term in ("notification", "advertisement"))
        assert any(term in policy for term in ("syllabus", "optional subjects", "optional papers", "paper structure"))


def test_new_specialist_and_state_sources_are_attached_to_learning_domains():
    forests = get_base_material_topic("gs.environment.forests")
    forest_ids = {source["id"] for source in forests["resources"]}
    assert {"dfe-training-material", "icfre-publications", "up-ecotourism"} <= forest_ids

    state_topics = list_base_materials(exam_id="uppsc_pcs", domain_id="up.state_specific")
    assert state_topics["items"]
    state_ids = {source["id"] for item in state_topics["items"] for source in item["resources"]}
    assert {"upsdma", "invest-up", "up-ecotourism"} <= state_ids

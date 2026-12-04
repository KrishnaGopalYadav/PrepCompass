from app.base_materials import (
    auto_map_syllabus_nodes, base_material_coverage, get_base_material_topic,
    list_base_materials, suggest_syllabus_topic_ids,

)


def test_base_material_catalog_is_populated_and_exam_aware():
    coverage = base_material_coverage()
    assert coverage["topic_count"] >= 140
    assert coverage["domain_count"] >= 13
    assert coverage["source_count"] >= 50
    for exam_id in ("upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"):
        assert coverage["exams"][exam_id]["topic_count"] > 0
        assert coverage["exams"][exam_id]["topics_with_resources"] > 0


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

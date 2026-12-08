import sqlite3

from app.syllabus_catalog import ensure_syllabus_schema, seed_syllabus_catalog
from app.syllabus_expansion import EXPANSIONS, seed_syllabus_expansions
from app.base_materials import auto_map_syllabus_nodes


def test_official_cycle_expansions_are_hierarchical_and_taxonomy_linked(tmp_path):
    path = str(tmp_path / "syllabus.db")
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)
    with sqlite3.connect(path) as db:
        rows = db.execute(
            """SELECT child.node_id, child.parent_node_id, child.exam_id,
                      child.source_id, child.node_type, child.taxonomy_topic_id,
                      parent.node_id
               FROM syllabus_nodes child
               JOIN syllabus_nodes parent ON parent.node_id=child.parent_node_id
               WHERE child.node_type='subtopic'"""
        ).fetchall()
    assert len(rows) == len(EXPANSIONS)
    assert all(row[1] == row[6] for row in rows)
    assert all(row[4] == "subtopic" and row[5] for row in rows)
    assert {row[2] for row in rows} == {"upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"}
    assert all(row[3] for row in rows)


def test_syllabus_expansion_seeding_is_idempotent(tmp_path):
    path = str(tmp_path / "syllabus.db")
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)
    seed_syllabus_expansions(path)
    with sqlite3.connect(path) as db:
        count = db.execute("SELECT COUNT(*) FROM syllabus_nodes WHERE node_type='subtopic'").fetchone()[0]
    assert count == len(EXPANSIONS)


def test_syllabus_expansion_does_not_promote_source_cycle(tmp_path):
    path = str(tmp_path / "syllabus.db")
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)
    with sqlite3.connect(path) as db:
        cycles = db.execute(
            """SELECT DISTINCT s.cycle_year FROM syllabus_nodes n
               JOIN syllabus_sources s ON s.source_id=n.source_id
               WHERE n.node_type='subtopic'"""
        ).fetchall()
    assert {row[0] for row in cycles} == {2025, 2026}


def test_csat_science_and_forestry_detail_is_present_and_taxonomy_linked():
    ids = {row[0] for row in EXPANSIONS}
    expected = {
        "cse-csat-comprehension", "cse-csat-reasoning", "cse-csat-numeracy",
        "cse-pre-science-physics", "cse-pre-science-chemistry",
        "cse-pre-science-biology", "cse-pre-science-health",
        "ifos-forestry-silvi-seed", "ifos-forestry-tree-improvement",
        "ifos-forestry-management-remote", "ifos-forestry-wildlife-habitat",
        "ifos-forestry-legislation",
    }
    assert expected <= ids
    assert all(row[2] for row in EXPANSIONS)
    assert len(EXPANSIONS) >= 70


def test_new_taxonomy_domains_are_crosswalked_to_shared_screening_exams():
    import json
    from pathlib import Path

    taxonomy_path = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    domains = {domain["id"]: domain for domain in taxonomy["domains"]}
    assert len(domains["gs.csat"]["subtopics"]) == 6
    assert len(domains["gs.general_science"]["subtopics"]) == 7
    for exam_id, stage in (
        ("upsc_cse", "prelims"),
        ("upsc_ifos", "prelims"),
        ("uppsc_pcs", "prelims"),
        ("uppsc_acf_rfo", "common_prelims"),
    ):
        assert "gs.csat" in taxonomy["exam_crosswalks"][exam_id][stage]
        assert "gs.general_science" in taxonomy["exam_crosswalks"][exam_id][stage]


def test_ifos_geology_expansion_has_both_papers_and_taxonomy_coverage():
    ids = {row[0] for row in EXPANSIONS}
    expected = {
        "ifos-geology-earth-origin", "ifos-geology-plate-tectonics",
        "ifos-geology-remote-sensing", "ifos-geology-folds-faults",
        "ifos-geology-fossil-groups", "ifos-geology-indian-tectonics",
        "ifos-geology-aquifers", "ifos-geology-mineralogy-crystals",
        "ifos-geology-petrology-magma", "ifos-geology-sediment-facies",
        "ifos-geology-economic-ore", "ifos-geology-mining-prospecting",
        "ifos-geology-geochem-crystal", "ifos-geology-geochem-pollution",
    }
    assert expected <= ids
    assert sum(1 for row in EXPANSIONS if row[0].startswith("ifos-geology-")) >= 40


def test_ifos_geology_paper_two_parent_nodes_exist(tmp_path):
    path = str(tmp_path / "syllabus.db")
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)
    with sqlite3.connect(path) as db:
        rows = db.execute(
            "SELECT node_id, paper_code FROM syllabus_nodes WHERE node_id LIKE 'ifos-geology-%' AND node_type='topic'"
        ).fetchall()
    by_id = dict(rows)
    for node_id in (
        "ifos-geology-mineralogy", "ifos-geology-petrology",
        "ifos-geology-sedimentology", "ifos-geology-economic",
        "ifos-geology-mining", "ifos-geology-geochemistry",
    ):
        assert by_id[node_id] == "Geology Paper II"


def test_ifos_geology_expansion_topic_ids_exist_in_taxonomy():
    import json
    from pathlib import Path

    taxonomy_path = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    domain = next(item for item in taxonomy["domains"] if item["id"] == "ifos.geology")
    known = {f"ifos.geology.{item[0]}" for item in domain["subtopics"]}
    geology_rows = [row for row in EXPANSIONS if row[0].startswith("ifos-geology-")]
    assert len(geology_rows) == 48
    assert {row[2] for row in geology_rows} <= known


def test_syllabus_taxonomy_crosswalk_runs_automatically_and_is_repeatable(tmp_path):
    path = str(tmp_path / "syllabus-auto-map.db")
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)

    first = auto_map_syllabus_nodes(path)
    second = auto_map_syllabus_nodes(path)

    assert first["syllabus_nodes"] > 0
    assert first["mapped_nodes"] > 0
    assert first["topic_mappings"] >= first["mapped_nodes"]
    assert second["syllabus_nodes"] == first["syllabus_nodes"]
    with sqlite3.connect(path) as db:
        mapped = db.execute(
            "SELECT COUNT(*) FROM syllabus_nodes WHERE taxonomy_topic_id <> ''"
        ).fetchone()[0]
        crosswalks = db.execute(
            "SELECT COUNT(*) FROM syllabus_node_auto_mappings"
        ).fetchone()[0]
    assert mapped > 0
    assert crosswalks >= first["topic_mappings"]


def test_shared_taxonomy_nodes_generate_scoped_cross_exam_crosswalks(tmp_path):
    path = str(tmp_path / "shared-taxonomy-crosswalks.db")
    ensure_syllabus_schema(path)
    seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)
    with sqlite3.connect(path) as connection:
        row = connection.execute("""SELECT relation,rationale FROM syllabus_crosswalks
            WHERE relation='shared_taxonomy_topic'
              AND source_node_id='cse-pre-history-ancient'
              AND target_node_id='pcs25-m1-ancient'""").fetchone()
        assert row and row[0] == "shared_taxonomy_topic"
        assert "not a claim" in row[1]
        assert connection.execute("""SELECT COUNT(*) FROM syllabus_crosswalks
            WHERE relation='shared_taxonomy_topic'""").fetchone()[0] > 0

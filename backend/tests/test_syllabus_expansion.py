import sqlite3

from app.syllabus_catalog import ensure_syllabus_schema, seed_syllabus_catalog
from app.syllabus_expansion import EXPANSIONS, seed_syllabus_expansions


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
    assert {row[2] for row in rows} == {"upsc_cse", "upsc_ifos"}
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
    assert {row[0] for row in cycles} == {2026}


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

import json
from app import db
from app.resource_catalog import ensure_resource_schema
from app.source_acquisition import ensure_source_acquisition_schema
from app.stage2_engine import ensure_stage2_schema
from app.syllabus_catalog import ensure_syllabus_schema, seed_syllabus_catalog
from app.syllabus_expansion import seed_syllabus_expansions
from app.syllabus_resources import ensure_syllabus_resource_schema
from app.topic_materials import ensure_topic_material_schema
from app.knowledge_rag import ensure_knowledge_schema
from app.syllabus_intelligence import syllabus_content_coverage_report


def setup(path):
    from app import main
    main.DATABASE_PATH = str(path)
    main.initialise_database()
    ensure_syllabus_schema(str(path))
    seed_syllabus_catalog(str(path))
    seed_syllabus_expansions(str(path))
    ensure_resource_schema(str(path))
    ensure_source_acquisition_schema(str(path))
    ensure_syllabus_resource_schema(str(path))
    ensure_stage2_schema(str(path))
    ensure_topic_material_schema(str(path))
    ensure_knowledge_schema(str(path))
    return str(path)


def test_content_coverage_distinguishes_links_references_index_and_notes(tmp_path):
    path = setup(tmp_path / "coverage.db")
    with db.connect(path) as connection:
        node = connection.execute(
            "SELECT node_id,taxonomy_topic_id,source_id FROM syllabus_nodes "
            "WHERE node_id='cse-pre-polity-constitution'"
        ).fetchone()
        assert node
        topic = node[1]
        connection.execute("""INSERT INTO syllabus_node_resource_links(
            node_id,topic_id,source_id,relevance,rationale,updated_at)
            VALUES(?,?,?,?,?,?)""",
            ("cse-pre-polity-constitution",topic,"indiacode","high","Official legal source","2026-12-08"))
        connection.execute("""INSERT INTO source_ingestion_documents(
            source_id,document_url,title,publisher,excerpt_text,exam_ids_json,topic_ids_json,
            classification_status,rights_status,content_hash,fetched_at,extraction_status)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
            (node[2],"https://indiacode.nic.in/constitution","Constitution","India Code",
             "Constitutional rights and judicial review " * 30,'["upsc_cse"]',
             json.dumps([topic]),"auto_classified","link_only","hash-1","2026-12-08","extracted_html"))
    report = syllabus_content_coverage_report(path, 2028, "upsc_cse")
    item = next(x for x in report["items"] if x["node_id"] == "cse-pre-polity-constitution")
    assert item["coverage_status"] == "publisher_reference_only"
    assert item["discovered_source_documents"] == 1
    assert item["extracted_source_documents"] == 1
    assert item["rights_eligible_documents"] == 0
    assert item["mapped_source_count"] > 0
    assert report["semantics"]["link_is_not_content"] is True


def test_content_coverage_counts_only_exam_scoped_indexed_evidence_and_notes(tmp_path):
    path = setup(tmp_path / "coverage-material.db")
    with db.connect(path) as connection:
        node = connection.execute(
            "SELECT taxonomy_topic_id FROM syllabus_nodes WHERE node_id='cse-pre-polity-constitution'"
        ).fetchone()
        topic = node[0]
        connection.execute("""INSERT INTO knowledge_chunks(
            owner_user_id,source_type,source_key,title,source_label,source_url,exam_id,
            topic_ids_json,text_content,content_hash,indexed_at)
            VALUES(NULL,'official_source_material','constitution-1','Constitution','India Code',
                   'https://indiacode.nic.in','upsc_cse',?,'Rights and remedies','hash-1','2026-12-08')""",
            (json.dumps([topic]),))
        connection.execute("""INSERT INTO topic_study_materials(
            exam_id,topic_id,title,notes_markdown,citations_json,source_fingerprint,
            confidence,generated_at,updated_at)
            VALUES('upsc_cse',?,'Constitution','Grounded notes','[]','fingerprint',0.9,'now','now')""",
            (topic,))
    report = syllabus_content_coverage_report(path, 2028, "upsc_cse")
    item = next(x for x in report["items"] if x["node_id"] == "cse-pre-polity-constitution")
    assert item["indexed_evidence_chunks"] == 1
    assert item["generated_learning_material"] is True
    assert item["coverage_status"] == "learning_material_available"


def test_content_coverage_reports_missing_taxonomy_and_source_mapping(tmp_path):
    path = setup(tmp_path / "coverage-gaps.db")
    report = syllabus_content_coverage_report(path, 2031)
    rows = report["items"]
    assert any(x["coverage_status"] == "taxonomy_mapping_missing" for x in rows)
    assert any(x["coverage_status"] == "no_source_mapping" for x in rows)
    assert report["exam_summaries"]["upsc_ifos"]["learning_units"] > 0
    assert report["semantics"]["historical_cycle_is_not_promoted_to_target_year"] is True


def test_reference_and_catalogue_chunks_do_not_count_as_study_evidence(tmp_path):
    path = setup(tmp_path / "coverage-reference-only.db")
    with db.connect(path) as connection:
        topic = connection.execute(
            "SELECT taxonomy_topic_id FROM syllabus_nodes WHERE node_id='cse-pre-polity-constitution'"
        ).fetchone()[0]
        for kind in ("official_source_reference", "study_resource", "syllabus", "base_material"):
            connection.execute("""INSERT INTO knowledge_chunks(
                owner_user_id,source_type,source_key,title,source_label,source_url,exam_id,
                topic_ids_json,text_content,content_hash,indexed_at)
                VALUES(NULL,?,?,?,?,?,'upsc_cse',?,'Publisher reference only','hash-'||?,'2026-12-08')""",
                (kind,kind,kind,"Publisher","https://example.gov",json.dumps([topic]),kind))
    report = syllabus_content_coverage_report(path, 2028, "upsc_cse")
    item = next(x for x in report["items"] if x["node_id"] == "cse-pre-polity-constitution")
    assert item["indexed_evidence_chunks"] == 0
    assert item["coverage_status"] == "no_source_mapping"


def test_syllabus_source_catalogue_snapshots_are_versioned_and_idempotent(tmp_path, monkeypatch):
    from app import syllabus_catalog
    path = setup(tmp_path / "syllabus-versions.db")
    with db.connect(path) as connection:
        first = connection.execute("""SELECT version_number,content_hash
            FROM syllabus_source_versions WHERE source_id='upsc-cse-2026-notice'""").fetchall()
        assert len(first) == 1 and first[0][0] == 1
    syllabus_catalog.seed_syllabus_catalog(path)
    from app.syllabus_expansion import seed_syllabus_expansions
    seed_syllabus_expansions(path)
    with db.connect(path) as connection:
        count = connection.execute("""SELECT COUNT(*) FROM syllabus_source_versions
            WHERE source_id='upsc-cse-2026-notice'""").fetchone()[0]
    assert count == 1
    original = syllabus_catalog.SOURCES[0]["notes"]
    monkeypatch.setitem(syllabus_catalog.SOURCES[0], "notes", original + " Versioned test change.")
    syllabus_catalog.seed_syllabus_catalog(path)
    seed_syllabus_expansions(path)
    with db.connect(path) as connection:
        versions = connection.execute("""SELECT version_number,content_hash
            FROM syllabus_source_versions WHERE source_id='upsc-cse-2026-notice'
            ORDER BY version_number""").fetchall()
    assert [row[0] for row in versions] == [1, 2]
    assert versions[0][1] != versions[1][1]


def test_uppsc_mains_and_acf_common_prelims_have_granular_editorial_nodes(tmp_path):
    path = setup(tmp_path / "uppsc-hierarchy.db")
    with db.connect(path) as connection:
        for parent in ("pcs-mains-gs1","pcs-mains-gs2","pcs-mains-gs3","pcs-mains-gs4",
                       "pcs-mains-gs5","pcs-mains-gs6","pcs-pre-gs1","pcs-pre-csat",
                       "acf-pre-gs1","acf-pre-gs2"):
            count = connection.execute(
                "SELECT COUNT(*) FROM syllabus_nodes WHERE parent_node_id=?", (parent,)
            ).fetchone()[0]
            assert count > 0, parent
        editorial = connection.execute("""SELECT source_locator FROM syllabus_nodes
            WHERE node_id='pcs25-m6-economy'""").fetchone()[0]
        assert "editorial study subdivision" in editorial.lower()

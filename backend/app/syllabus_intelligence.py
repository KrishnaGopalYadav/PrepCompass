"""Evidence-based syllabus coverage and content-gap intelligence.

This report deliberately separates curated links, acquired publisher metadata,
indexed source evidence, generated study notes and mapped PYQs. A link alone is
never counted as acquired learning material.
"""
from __future__ import annotations

import json
from collections import defaultdict
from app import db


EXAMS = {
    "upsc_cse": "UPSC Civil Services Examination",
    "upsc_ifos": "UPSC Indian Forest Service",
    "uppsc_pcs": "UPPSC Combined State / Upper Subordinate Services",
    "uppsc_acf_rfo": "UPPSC Assistant Conservator of Forest / Range Forest Officer",
}


def _json_ids(value) -> set[str]:
    try:
        parsed = json.loads(value or "[]")
    except (TypeError, ValueError):
        return set()
    return {item for item in parsed if isinstance(item, str)} if isinstance(parsed, list) else set()


def _table_exists(connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema=current_schema() AND table_name=?"
        if getattr(connection, "is_postgres", False)
        else "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return bool(row)


def syllabus_content_coverage_report(database_path: str, target_year: int = 2028,
                                     exam_id: str | None = None, limit: int = 500) -> dict:
    """Return node-level, evidence-backed coverage and actionable acquisition gaps."""
    allowed = {exam_id} if exam_id else set(EXAMS)
    with db.connect(database_path) as connection:
        connection.row_factory = db.Row
        nodes = [dict(row) for row in connection.execute(
            """SELECT n.node_id,n.exam_id,n.source_id,n.parent_node_id,n.stage,n.paper_code,
                      n.title,n.description,n.node_type,n.source_locator,n.taxonomy_topic_id,
                      s.cycle_year,s.title AS source_title,s.document_url,s.landing_url,
                      s.verification_status
               FROM syllabus_nodes n JOIN syllabus_sources s ON s.source_id=n.source_id
               ORDER BY n.exam_id,s.cycle_year DESC,n.stage,n.paper_code,n.sort_order,n.node_id"""
        ).fetchall() if row["exam_id"] in allowed]
        resource_links = defaultdict(list)
        if _table_exists(connection, "syllabus_node_resource_links"):
            for row in connection.execute(
                """SELECT l.node_id,l.topic_id,l.source_id,l.relevance,s.title,s.authority_level
                   FROM syllabus_node_resource_links l JOIN resource_sources s
                     ON s.source_id=l.source_id AND s.enabled=1"""
            ).fetchall():
                resource_links[row["node_id"]].append(dict(row))
        source_docs = []
        if _table_exists(connection, "source_ingestion_documents"):
            source_docs = [dict(row) for row in connection.execute(
                """SELECT id,source_id,topic_ids_json,exam_ids_json,extraction_status,
                          classification_status,rights_status,content_hash
                   FROM source_ingestion_documents"""
            ).fetchall()]
        chunks = []
        if _table_exists(connection, "knowledge_chunks"):
            chunks = [dict(row) for row in connection.execute(
                """SELECT id,source_type,source_key,exam_id,topic_ids_json
                   FROM knowledge_chunks WHERE owner_user_id IS NULL"""
            ).fetchall()]
        notes = set()
        if _table_exists(connection, "topic_study_materials"):
            notes = {(row[0], row[1]) for row in connection.execute(
                "SELECT exam_id,topic_id FROM topic_study_materials"
            ).fetchall()}
        questions = []
        if _table_exists(connection, "pyq_questions") and _table_exists(connection, "resource_documents"):
            questions = [dict(row) for row in connection.execute(
                """SELECT d.exam_id,q.topic_ids_json FROM pyq_questions q
                   JOIN resource_documents d ON d.id=q.document_id"""
            ).fetchall() if row["exam_id"] in allowed]
        crosswalks = 0
        if _table_exists(connection, "syllabus_crosswalks"):
            crosswalks = int(connection.execute("SELECT COUNT(*) FROM syllabus_crosswalks").fetchone()[0])

    source_docs_by_topic = defaultdict(list)
    for doc in source_docs:
        for topic in _json_ids(doc.get("topic_ids_json")):
            source_docs_by_topic[topic].append(doc)
    chunks_by_topic = defaultdict(list)
    for chunk in chunks:
        # Exclude catalogue descriptions, syllabus headings, navigation links and
        # publisher-reference placeholders from actual study-evidence coverage.
        if chunk.get("source_type") not in {"official_source_material", "official_pdf_page", "document_page", "document_pages", "approved_pyq", "current_affairs"}:
            continue
        for topic in _json_ids(chunk.get("topic_ids_json")):
            chunks_by_topic[topic].append(chunk)
    pyqs_by_topic = defaultdict(int)
    for question in questions:
        for topic in _json_ids(question.get("topic_ids_json")):
            pyqs_by_topic[(question["exam_id"], topic)] += 1

    items = []
    for node in nodes:
        topic = node.get("taxonomy_topic_id") or ""
        links = resource_links.get(node["node_id"], [])
        docs = source_docs_by_topic.get(topic, []) if topic else []
        docs = [doc for doc in docs if node["exam_id"] in _json_ids(doc.get("exam_ids_json"))]
        indexed = chunks_by_topic.get(topic, []) if topic else []
        indexed = [chunk for chunk in indexed if not chunk.get("exam_id") or chunk.get("exam_id") == node["exam_id"]]
        note_exists = bool(topic and (node["exam_id"], topic) in notes)
        pyq_count = pyqs_by_topic[(node["exam_id"], topic)] if topic else 0
        extracted_docs = [doc for doc in docs if doc.get("extraction_status") in {"extracted_html","extracted_pdf"}]
        eligible_docs = [doc for doc in extracted_docs if doc.get("rights_status") in {"licensed", "public_domain"}]
        if not topic:
            state = "taxonomy_mapping_missing"
        elif note_exists:
            state = "learning_material_available"
        elif indexed:
            state = "indexed_evidence_material_not_generated"
        elif eligible_docs:
            state = "acquired_evidence_not_indexed"
        elif docs:
            state = "publisher_reference_only"
        elif links:
            state = "sources_mapped_not_yet_acquired"
        else:
            state = "no_source_mapping"
        priority = (
            10 if note_exists else
            100 if not topic else
            95 if not links else
            90 if not docs else
            85 if not eligible_docs else
            75 if not indexed else 65
        )
        if pyq_count:
            priority = min(100, priority + min(10, pyq_count))
        items.append({
            **node,
            "taxonomy_mapped": bool(topic),
            "mapped_sources": links,
            "mapped_source_count": len(links),
            "discovered_source_documents": len(docs),
            "extracted_source_documents": len(extracted_docs),
            "rights_eligible_documents": len(eligible_docs),
            "indexed_evidence_chunks": len(indexed),
            "generated_learning_material": note_exists,
            "mapped_pyq_question_count": pyq_count,
            "coverage_status": state,
            "acquisition_priority": priority,
        })
    items.sort(key=lambda item: (-item["acquisition_priority"], item["exam_id"], item["stage"], item["title"]))
    truncated = len(items) > limit
    visible = items[:limit]
    summaries = {}
    for key, label in EXAMS.items():
        if key not in allowed:
            continue
        rows = [item for item in items if item["exam_id"] == key]
        leaf_rows = [item for item in rows if item["node_type"] in {"topic", "subtopic", "optional"}]
        summaries[key] = {
            "exam_name": label,
            "syllabus_nodes": len(rows),
            "learning_units": len(leaf_rows),
            "taxonomy_mapped_units": sum(bool(item["taxonomy_mapped"]) for item in leaf_rows),
            "units_with_source_mappings": sum(bool(item["mapped_source_count"]) for item in leaf_rows),
            "units_with_discovered_documents": sum(bool(item["discovered_source_documents"]) for item in leaf_rows),
            "units_with_extracted_documents": sum(bool(item["extracted_source_documents"]) for item in leaf_rows),
            "units_with_indexed_evidence": sum(bool(item["indexed_evidence_chunks"]) for item in leaf_rows),
            "units_with_generated_material": sum(bool(item["generated_learning_material"]) for item in leaf_rows),
            "units_with_mapped_pyqs": sum(bool(item["mapped_pyq_question_count"]) for item in leaf_rows),
            "gaps": {
                status: sum(item["coverage_status"] == status for item in leaf_rows)
                for status in (
                    "taxonomy_mapping_missing", "no_source_mapping", "sources_mapped_not_yet_acquired",
                    "publisher_reference_only", "acquired_evidence_not_indexed",
                    "indexed_evidence_material_not_generated",
                )
            },
        }
    return {
        "target_year": target_year,
        "exam_summaries": summaries,
        "items": visible,
        "total_nodes": len(items),
        "returned_nodes": len(visible),
        "truncated": truncated,
        "cross_exam_crosswalk_count": crosswalks,
        "classification_queue": {
            "unmapped_or_low_confidence_source_documents": sum(
                doc.get("classification_status") in {"metadata_only", "needs_auto_reprocess", "pending"}
                for doc in source_docs
            )
        },
        "semantics": {
            "link_is_not_content": True,
            "rights_restricted_text_counts_as_reference_only": True,
            "historical_cycle_is_not_promoted_to_target_year": True,
            "coverage_percentages_are_not_claimed": True,
        },
        "notice": (
            "This is an evidence and gap audit of records currently present in PrepCompass. "
            "A syllabus node or source link is not proof of a complete official syllabus or a complete study chapter. "
            "Only licensed/public-domain acquired evidence is counted as rights-eligible; publisher references remain references. "
            "Past-cycle syllabus records are not automatically treated as valid for the target year."
        ),
    }

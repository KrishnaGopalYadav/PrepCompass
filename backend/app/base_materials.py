"""Curated, exam-aware base study material catalogue.

The catalogue is a structured navigation and study-path layer over authoritative
publisher resources. It does not copy or redistribute copyrighted publications.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app import db as sqlite3

CATALOG_PATH = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "base_material_catalog.json"
TAXONOMY_PATH = Path(__file__).resolve().parents[2] / "data" / "catalogs" / "gs_topic_taxonomy.json"


def load_base_material_catalog() -> dict[str, Any]:
    if not CATALOG_PATH.exists():
        raise FileNotFoundError(f"Base material catalogue not found: {CATALOG_PATH}")
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

def load_resource_learning_map() -> dict[str, Any]:
    path = CATALOG_PATH.parent / "resource_learning_map.json"
    if not path.exists():
        return {"mappings": []}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"mappings": []}


def effective_resource_ids(pack: dict[str, Any], learning_map: dict[str, Any]) -> list[str]:
    rule = next((item for item in learning_map.get("mappings", [])
                 if item.get("topic_domain_id") == pack.get("domain_id")), {})
    return list(dict.fromkeys([*rule.get("priority_sources", []), *pack.get("resource_ids", [])]))


def list_base_materials(*, exam_id: str | None = None, domain_id: str | None = None,
                        query: str | None = None, limit: int = 200) -> dict[str, Any]:
    catalog = load_base_material_catalog()
    sources = {item["id"]: item for item in catalog.get("sources", [])}
    terms = (query or "").strip().lower()
    learning_map = load_resource_learning_map()
    packs = []
    for pack in catalog.get("topic_packs", []):
        if exam_id and exam_id not in pack.get("exam_ids", []):
            continue
        if domain_id and pack.get("domain_id") != domain_id:
            continue
        domain_rule = next((rule for rule in learning_map.get("mappings", [])
                            if rule.get("topic_domain_id") == pack.get("domain_id")), {})
        priority_ids = domain_rule.get("priority_sources", [])
        effective_ids = list(dict.fromkeys([*priority_ids, *pack.get("resource_ids", [])]))
        guidance = domain_rule.get("use", [])
        haystack_parts = [
            pack.get("title", ""), pack.get("domain", ""), pack.get("topic_id", ""),
            pack.get("scope_note", ""), " ".join(pack.get("learning_objectives", [])),
            " ".join(pack.get("checklist", [])), " ".join(guidance),
            " ".join(step.get("title", "") + " " + step.get("guidance", "")
                     for step in pack.get("study_sequence", [])),
            " ".join(sources[source_id].get("title", "") for source_id in effective_ids if source_id in sources),
        ]
        haystack = " ".join(haystack_parts).lower()
        if terms and terms not in haystack:
            continue
        item = dict(pack)
        item["resource_guidance"] = guidance
        item["resources"] = [
            {**sources[source_id], "domain_priority": source_id in priority_ids,
             "recommended_use": guidance}
            for source_id in effective_ids if source_id in sources
        ]
        for step in item.get("study_sequence", []):
            step_ids = list(dict.fromkeys([*priority_ids, *step.get("source_ids", [])]))
            step["resources"] = [
                {**sources[source_id], "domain_priority": source_id in priority_ids,
                 "recommended_use": guidance}
                for source_id in step_ids if source_id in sources
            ]
        packs.append(item)
        if len(packs) >= limit:
            break
    assessment_blueprints = [
        item for item in catalog.get("assessment_blueprints", [])
        if not exam_id or item.get("exam_id") == exam_id
    ]
    return {
        "status": catalog.get("status", "curated_linked_learning_catalogue"),
        "counts": catalog.get("counts", {}),
        "domains": [d for d in catalog.get("domains", [])
                    if not exam_id or exam_id in d.get("exam_ids", [])],
        "items": packs,
        "count": len(packs),
        "assessment_blueprints": assessment_blueprints,
        "assessment_blueprint_count": len(assessment_blueprints),
        "notice": "These are curated, source-linked learning paths, not a claim that every linked publication is copied into PrepCompass. Open the publisher source for the complete text and verify the syllabus version for your attempt year. Assessment blueprints are practice-design guidance; the active attempt-year notification controls the official pattern.",
    }


def get_base_material_topic(topic_id: str) -> dict[str, Any] | None:
    result = list_base_materials(limit=200)
    return next((item for item in result["items"] if item["topic_id"] == topic_id), None)


def base_material_coverage() -> dict[str, Any]:
    catalog = load_base_material_catalog()
    packs = catalog.get("topic_packs", [])
    learning_map = load_resource_learning_map()
    exams = {}
    for exam_id in catalog.get("exam_ids", []):
        relevant = [p for p in packs if exam_id in p.get("exam_ids", [])]
        exams[exam_id] = {
            "topic_count": len(relevant),
            "topics_with_resources": sum(bool(effective_resource_ids(p, learning_map)) for p in relevant),
            "resource_links": sum(len(effective_resource_ids(p, learning_map)) for p in relevant),
            "domains": len({p.get("domain_id") for p in relevant}),
            "assessment_blueprints": sum(
                1 for blueprint in catalog.get("assessment_blueprints", [])
                if blueprint.get("exam_id") == exam_id
            ),
        }
    return {
        "catalogue_version": catalog.get("schema_version"),
        "status": catalog.get("status"),
        "source_count": len(catalog.get("sources", [])),
        "domain_count": len(catalog.get("domains", [])),
        "topic_count": len(packs),
        "exams": exams,
        "rights_policy": catalog.get("rights_policy"),
    }


def _tokens(value: str) -> set[str]:
    ignored = {"and", "or", "the", "of", "in", "for", "to", "with", "from", "by", "on", "a", "an", "as", "its", "their"}
    return {token for token in re.findall(r"[a-z0-9]+", (value or "").lower())
            if len(token) > 2 and token not in ignored}


def suggest_syllabus_topic_ids(title: str, description: str, exam_id: str,
                               paper_code: str = "", limit: int = 5) -> list[dict[str, Any]]:
    """Map syllabus text to stable taxonomy IDs using explainable phrase/token evidence."""
    taxonomy = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    text = f"{title} {description} {paper_code}".lower()
    normalized_text = re.sub(r"[^a-z0-9]+", " ", text)
    text_tokens = _tokens(text)
    results = []
    for domain in taxonomy.get("domains", []):
        domain_id = domain["id"]
        if domain_id.startswith("ifos.") and exam_id not in {"upsc_ifos", "uppsc_acf_rfo"}:
            continue
        if domain_id == "up.state_specific" and exam_id not in {"uppsc_pcs", "uppsc_acf_rfo"}:
            continue
        specialist = (paper_code or "").lower()
        if domain_id.startswith("ifos.forestry") and specialist and "forestry" not in specialist and "acf" not in specialist and "rfo" not in specialist:
            continue
        if domain_id.startswith("ifos.geology") and specialist and "geology" not in specialist:
            continue
        for subtopic in domain.get("subtopics", []):
            topic_id = f"{domain_id}.{subtopic[0]}"
            label = subtopic[1]
            label_norm = re.sub(r"[^a-z0-9]+", " ", label.lower()).strip()
            label_tokens = _tokens(label)
            phrase = bool(label_norm and label_norm in normalized_text)
            overlap = len(label_tokens & text_tokens)
            token_score = overlap / max(1, len(label_tokens))
            confidence = min(0.96, (0.78 if phrase else 0.0) + min(0.45, token_score * 0.55))
            if confidence >= 0.32:
                results.append({"topic_id": topic_id, "label": label,
                                "confidence": round(confidence, 3),
                                "matched_terms": sorted(label_tokens & text_tokens),
                                "method": "syllabus_phrase_token_crosswalk"})
    results.sort(key=lambda item: (item["confidence"], len(item["matched_terms"])), reverse=True)
    return results[:limit]


def auto_map_syllabus_nodes(database_path: str) -> dict[str, int]:
    """Automatically backfill taxonomy links for every seeded syllabus node."""
    taxonomy = json.loads(TAXONOMY_PATH.read_text(encoding="utf-8"))
    valid = {f'{domain["id"]}.{sub[0]}' for domain in taxonomy.get("domains", [])
             for sub in domain.get("subtopics", [])}
    with sqlite3.connect(database_path) as connection:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(syllabus_nodes)")}
        if "taxonomy_topic_id" not in columns:
            connection.execute("ALTER TABLE syllabus_nodes ADD COLUMN taxonomy_topic_id TEXT NOT NULL DEFAULT ''")
        connection.execute("""CREATE TABLE IF NOT EXISTS syllabus_node_auto_mappings(
            node_id TEXT NOT NULL REFERENCES syllabus_nodes(node_id) ON DELETE CASCADE,
            topic_id TEXT NOT NULL, confidence REAL NOT NULL, matched_terms_json TEXT NOT NULL,
            classifier_version TEXT NOT NULL, updated_at TEXT NOT NULL,
            PRIMARY KEY(node_id,topic_id))""")
        connection.row_factory = sqlite3.Row
        rows = connection.execute("""SELECT node_id,exam_id,stage,paper_code,title,description,node_type,
            COALESCE(taxonomy_topic_id,'') AS taxonomy_topic_id FROM syllabus_nodes""").fetchall()
        mapped_nodes = 0
        mapping_count = 0
        for row in rows:
            existing = row["taxonomy_topic_id"]
            suggestions = []
            if existing in valid:
                suggestions = [{"topic_id": existing, "confidence": 1.0,
                                 "matched_terms": ["explicit_syllabus_expansion"]}]
            elif row["node_type"] != "paper":
                suggestions = suggest_syllabus_topic_ids(
                    row["title"], row["description"], row["exam_id"], row["paper_code"], limit=5
                )
            if suggestions:
                mapped_nodes += 1
                mapping_count += len(suggestions)
                if not existing:
                    connection.execute("UPDATE syllabus_nodes SET taxonomy_topic_id=? WHERE node_id=?",
                                       (suggestions[0]["topic_id"], row["node_id"]))
                for suggestion in suggestions:
                    connection.execute("""INSERT INTO syllabus_node_auto_mappings
                        (node_id,topic_id,confidence,matched_terms_json,classifier_version,updated_at)
                        VALUES(?,?,?,?,?,CURRENT_TIMESTAMP)
                        ON CONFLICT(node_id,topic_id) DO UPDATE SET
                          confidence=excluded.confidence,matched_terms_json=excluded.matched_terms_json,
                          classifier_version=excluded.classifier_version,updated_at=excluded.updated_at""",
                        (row["node_id"], suggestion["topic_id"], suggestion["confidence"],
                         json.dumps(suggestion["matched_terms"]), "taxonomy-crosswalk-v1"))
        return {"syllabus_nodes": len(rows), "mapped_nodes": mapped_nodes,
                "topic_mappings": mapping_count, "unmapped_nodes": len(rows) - mapped_nodes}

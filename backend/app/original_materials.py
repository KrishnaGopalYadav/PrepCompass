"""Loader for first-party, independently authored PrepCompass study notes."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
MATERIAL_ROOT = REPOSITORY_ROOT / "data" / "study_materials"
MANIFEST_PATH = MATERIAL_ROOT / "manifest.json"


def load_original_materials() -> list[dict[str, Any]]:
    """Load validated original notes and attach source-reference metadata."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("ownership") != "first_party_original":
        raise ValueError("Study material manifest must identify first-party original content")
    taxonomy_path = REPOSITORY_ROOT / "data" / "catalogs" / "gs_topic_taxonomy.json"
    taxonomy = json.loads(taxonomy_path.read_text(encoding="utf-8"))
    valid_topic_ids = {
        f"{domain['id']}.{subtopic[0]}"
        for domain in taxonomy.get("domains", [])
        for subtopic in domain.get("subtopics", [])
    }
    catalogue_path = REPOSITORY_ROOT / "data" / "catalogs" / "base_material_catalog.json"
    catalogue = json.loads(catalogue_path.read_text(encoding="utf-8"))
    valid_source_ids = {item.get("id") for item in catalogue.get("sources", [])}
    items: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for entry in manifest.get("materials", []):
        material_id = str(entry.get("id", "")).strip()
        relative_path = Path(str(entry.get("path", "")))
        if not material_id or material_id in seen_ids or relative_path.is_absolute() or ".." in relative_path.parts:
            raise ValueError(f"Invalid or duplicate original material entry: {material_id!r}")
        seen_ids.add(material_id)
        unknown_topics = set(entry.get("topic_ids", [])) - valid_topic_ids
        unknown_sources = set(entry.get("source_ids", [])) - valid_source_ids
        if unknown_topics or unknown_sources:
            raise ValueError(
                f"Invalid mappings for {material_id}: topics={sorted(unknown_topics)}, "
                f"sources={sorted(unknown_sources)}"
            )
        path = (MATERIAL_ROOT / relative_path).resolve()
        if MATERIAL_ROOT.resolve() not in path.parents or not path.is_file():
            raise ValueError(f"Original study material file is missing or outside its root: {relative_path}")
        text = path.read_text(encoding="utf-8").strip()
        if len(text) < 500:
            raise ValueError(f"Original study material is unexpectedly short: {material_id}")
        items.append({
            **entry,
            "content": text,
            "content_path": str(relative_path.as_posix()),
            "ownership": "first_party_original",
            "rights_policy": manifest.get("rights_policy", ""),
        })
    return items


def original_material_coverage() -> dict[str, Any]:
    items = load_original_materials()
    return {
        "ownership": "first_party_original",
        "material_count": len(items),
        "exam_coverage": {
            exam_id: sum(exam_id in item.get("exam_ids", []) for item in items)
            for exam_id in ("upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo")
        },
        "domains": sorted({item.get("domain", "Unclassified") for item in items}),
        "topic_mappings": sum(len(item.get("topic_ids", [])) for item in items),
        "rights_policy": "Original PrepCompass-authored notes; cited publisher material remains linked and is not copied.",
    }

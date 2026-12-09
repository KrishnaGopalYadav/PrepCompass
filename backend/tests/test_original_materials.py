from app.original_materials import load_original_materials, original_material_coverage


def test_original_material_library_is_populated_and_exam_mapped():
    items = load_original_materials()
    coverage = original_material_coverage()
    assert coverage["material_count"] >= 16
    assert coverage["topic_mappings"] >= 10
    for exam_id in ("upsc_cse", "upsc_ifos", "uppsc_pcs", "uppsc_acf_rfo"):
        assert coverage["exam_coverage"][exam_id] > 0
    assert all(item["ownership"] == "first_party_original" for item in items)
    assert all(len(item["content"]) >= 500 for item in items)


def test_original_material_paths_cannot_escape_library_root():
    import json
    from pathlib import Path
    import app.original_materials as library

    original = library.MANIFEST_PATH.read_text(encoding="utf-8")
    try:
        manifest = json.loads(original)
        manifest["materials"][0]["path"] = "../../README.md"
        library.MANIFEST_PATH.write_text(json.dumps(manifest), encoding="utf-8")
        try:
            load_original_materials()
            assert False, "Path traversal must be rejected"
        except ValueError:
            pass
    finally:
        library.MANIFEST_PATH.write_text(original, encoding="utf-8")

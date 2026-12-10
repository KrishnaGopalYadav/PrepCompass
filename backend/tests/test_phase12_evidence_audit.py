from scripts.phase12_evidence_audit import EXAMS, original_material_evidence


def test_evidence_audit_reports_first_party_material_per_exam_and_module_provenance():
    evidence = original_material_evidence()

    assert evidence["ownership"] == "first_party_original"
    assert evidence["material_count"] >= 16
    assert evidence["topic_mappings"] > 0
    assert set(evidence["exam_coverage"]) == set(EXAMS)
    assert all(evidence["exam_coverage"][exam_id] > 0 for exam_id in EXAMS)

    modules = evidence["modules"]
    assert len(modules) == evidence["material_count"]
    assert all(module["word_count"] > 0 for module in modules)
    assert all(module["content_path"].startswith(("gs/", "ifos/")) for module in modules)
    assert all(module["topic_ids"] for module in modules)
    assert all(module["source_ids"] for module in modules)


def test_evidence_audit_does_not_misrepresent_seed_material_as_complete_syllabus():
    quality = original_material_evidence()["quality_summary"]

    assert quality["is_comprehensive_syllabus_coverage"] is False
    assert quality["modules_with_topic_mapping"] > 0
    assert quality["modules_with_source_provenance"] > 0

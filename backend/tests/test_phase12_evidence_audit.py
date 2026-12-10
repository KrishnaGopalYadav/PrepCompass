from datetime import datetime, timedelta, timezone

from app.agent_control_plane import (
    ensure_agent_control_plane_schema, register_agent, upsert_recurring_schedule,
    enqueue_due_schedules,
)
from scripts.phase12_evidence_audit import EXAMS, agent_runtime_snapshot, original_material_evidence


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
    assert all(module["content_path"].startswith(("gs/", "ifos/", "state/")) for module in modules)
    assert all(module["topic_ids"] for module in modules)
    assert all(module["source_ids"] for module in modules)


def test_evidence_audit_does_not_misrepresent_seed_material_as_complete_syllabus():
    quality = original_material_evidence()["quality_summary"]

    assert quality["is_comprehensive_syllabus_coverage"] is False
    assert quality["modules_with_topic_mapping"] > 0
    assert quality["modules_with_source_provenance"] > 0


def test_forest_soils_module_covers_ifos_and_acf_rfo_with_valid_provenance():
    evidence = original_material_evidence()
    module = next(
        item for item in evidence["modules"]
        if item["id"] == "forestry.forest-soils-watershed"
    )

    assert module["content_path"] == "ifos/forestry/forest-soils-and-watershed-management.md"
    assert {"upsc_ifos", "uppsc_acf_rfo"}.issubset(set(module["exam_ids"]))
    assert "ifos.forestry.forest_soils" in module["topic_ids"]
    assert "dfe-training-material" in module["source_ids"]
    assert module["word_count"] >= 1000



def test_evidence_audit_reports_durable_agent_and_schedule_state(tmp_path):
    database_path = str(tmp_path / "agent-audit.db")
    ensure_agent_control_plane_schema(database_path)
    register_agent(database_path, "exam-monitor", "1.0.0", "Official exam monitoring")
    now = datetime.now(timezone.utc)
    upsert_recurring_schedule(
        database_path,
        schedule_id="exam-source-check",
        agent_id="exam-monitor",
        agent_version="1.0.0",
        task_type="exam.source.check",
        interval_seconds=3600,
        first_run_at=now - timedelta(seconds=30),
    )

    before_enqueue = agent_runtime_snapshot(database_path)
    assert before_enqueue["registered_agent_count"] == 1
    assert before_enqueue["schedule_count"] == 1
    assert before_enqueue["enabled_schedule_count"] == 1
    assert before_enqueue["due_schedule_count"] == 1
    assert before_enqueue["task_counts"] == {}
    assert before_enqueue["pending_outbox"] == 0

    queued = enqueue_due_schedules(database_path, now=now)
    assert queued["enqueued"] == 1
    after_enqueue = agent_runtime_snapshot(database_path)
    assert after_enqueue["due_schedule_count"] == 0
    assert after_enqueue["task_counts"]["queued"] == 1
    assert after_enqueue["pending_outbox"] == 1

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import db
import app.topic_materials as materials


def test_topic_notes_are_generated_only_from_independent_cited_sources(tmp_path, monkeypatch):
    path = str(tmp_path / "topic-materials.db")
    materials.ensure_topic_material_schema(path)
    evidence = [
        {"id":1,"source_type":"official_source_material","title":"Official constitutional reference",
         "source_label":"India Code","source_url":"https://www.indiacode.nic.in/constitution",
         "exam_id":"upsc_cse","stage":None,"paper_code":None,"cycle_year":None,
         "page_number":None,"section_locator":"Constitution","text_content":"Constitutional provisions and rights. " * 20},
        {"id":2,"source_type":"syllabus","title":"UPSC syllabus","source_label":"UPSC official syllabus",
         "source_url":"https://upsc.gov.in/syllabus","exam_id":"upsc_cse","stage":"mains",
         "paper_code":"GS-II","cycle_year":2026,"page_number":1,"section_locator":"Constitution",
         "text_content":"Constitutional framework, federalism, rights and governance. " * 20},
    ]
    monkeypatch.setattr(materials,"retrieve_knowledge",lambda *args,**kwargs:evidence)
    notes = "# Topic overview\n\n" + ("Evidence-based explanation of constitutional institutions and rights. " * 12)
    async def fake_generate_json(**kwargs):
        return {"data":{"notes_markdown":notes,"citation_chunk_ids":[1,2],
                        "confidence":0.91,"insufficient_evidence":False},
                "provider":"ollama","model":"test-local"}
    monkeypatch.setattr(materials,"generate_json",fake_generate_json)

    result = asyncio.run(materials.generate_topic_materials(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert result["notes_generated"] == 1
    with db.connect(path) as connection:
        row = connection.execute("SELECT exam_id,topic_id,notes_markdown,citations_json,provider FROM topic_study_materials").fetchone()
    assert row[0] == "upsc_cse"
    assert len(row[2]) >= 500
    assert len(__import__("json").loads(row[3])) == 2
    assert row[4] == "ollama"

    unchanged = asyncio.run(materials.generate_topic_materials(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert unchanged["unchanged_topics_skipped"] == 1


def test_topic_note_generation_waits_for_independent_evidence(tmp_path, monkeypatch):
    path = str(tmp_path / "topic-evidence-gate.db")
    materials.ensure_topic_material_schema(path)
    monkeypatch.setattr(materials,"retrieve_knowledge",lambda *args,**kwargs:[{
        "id":1,"source_type":"official_source_material","title":"One source",
        "source_label":"One publisher","source_url":"https://example.gov.in/source",
        "text_content":"A single short source excerpt."
    }])
    async def should_not_generate(**kwargs):
        raise AssertionError("AI generation must not run without enough evidence")
    monkeypatch.setattr(materials,"generate_json",should_not_generate)

    result = asyncio.run(materials.generate_topic_materials(
        path, user_id=1, exam_ids=["upsc_cse"], batch_size=1
    ))
    assert result["notes_generated"] == 0
    assert result["insufficient_evidence"] == 1
    with db.connect(path) as connection:
        state = connection.execute("SELECT status FROM topic_material_generation_state").fetchone()[0]
    assert state == "insufficient_evidence"

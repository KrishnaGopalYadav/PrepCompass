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
    monkeypatch.setattr(materials,"list_base_materials",lambda **kwargs:{"items":[{
        "topic_id":"polity-constitution","exam_ids":["upsc_cse"],"title":"Constitution",
        "domain":"Polity","learning_objectives":["Constitutional rights"],
        "study_sequence":[],"checklist":[],"practice_plan":{}
    }]})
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



def test_stale_topic_notes_are_removed_when_evidence_becomes_insufficient(tmp_path, monkeypatch):
    import json
    path = str(tmp_path / "stale-topic-notes.db")
    materials.ensure_topic_material_schema(path)
    monkeypatch.setattr(materials, "list_base_materials", lambda **kwargs: {"items":[{
        "topic_id":"polity-constitution","exam_ids":["upsc_cse"],"title":"Constitution",
        "domain":"Polity","learning_objectives":[],"study_sequence":[]
    }]})
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO topic_study_materials(
            exam_id,topic_id,title,notes_markdown,citations_json,source_fingerprint,
            confidence,provider,model,generated_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            ("upsc_cse","polity-constitution","Constitution","Old notes",
             json.dumps([{"url":"https://old.gov.in/reference"}]),"old-fingerprint",
             0.9,"ollama","test","2026-01-01","2026-01-01"))
        connection.execute("""INSERT INTO topic_material_generation_state(
            exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
            VALUES(?,?,?,?,?,?)""",
            ("upsc_cse","polity-constitution","generated","old-fingerprint","2026-01-01",""))
    monkeypatch.setattr(materials,"retrieve_knowledge",lambda *args,**kwargs:[{
        "id":2,"source_type":"official_source_material","title":"One source",
        "source_label":"One publisher","source_url":"https://example.gov.in/new",
        "text_content":"Only one source is available."
    }])
    async def should_not_generate(**kwargs):
        raise AssertionError("AI generation must not run without enough evidence")
    monkeypatch.setattr(materials,"generate_json",should_not_generate)
    result=asyncio.run(materials.generate_topic_materials(
        path,user_id=1,exam_ids=["upsc_cse"],batch_size=1
    ))
    assert result["insufficient_evidence"] == 1
    with db.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM topic_study_materials").fetchone()[0] == 0
        state=connection.execute("SELECT status,source_fingerprint FROM topic_material_generation_state").fetchone()
    assert state[0] == "insufficient_evidence"
    assert state[1] != "old-fingerprint"


def test_stale_topic_notes_are_removed_before_regeneration_attempt(tmp_path, monkeypatch):
    import json
    path = str(tmp_path / "stale-before-regeneration.db")
    materials.ensure_topic_material_schema(path)
    with db.connect(path) as connection:
        connection.execute("""INSERT INTO topic_study_materials(
            exam_id,topic_id,title,notes_markdown,citations_json,source_fingerprint,
            confidence,provider,model,generated_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            ("upsc_cse","polity-constitution","Constitution","Old notes",
             json.dumps([{"url":"https://old.gov.in/reference"}]),"old-fingerprint",
             0.9,"ollama","test","2026-01-01","2026-01-01"))
        connection.execute("""INSERT INTO topic_material_generation_state(
            exam_id,topic_id,status,source_fingerprint,last_attempt_at,last_error)
            VALUES(?,?,?,?,?,?)""",
            ("upsc_cse","polity-constitution","generated","old-fingerprint","2026-01-01",""))
    evidence = [
        {"id":11,"source_type":"official_source_material","title":"Official reference",
         "source_label":"Publisher A","source_url":"https://a.gov.in/ref",
         "text_content":"Evidence about this topic. " * 25},
        {"id":12,"source_type":"syllabus","title":"Official syllabus",
         "source_label":"Publisher B","source_url":"https://b.gov.in/syllabus",
         "text_content":"Syllabus evidence about this topic. " * 25},
    ]
    monkeypatch.setattr(materials,"list_base_materials",lambda **kwargs:{"items":[{
        "topic_id":"polity-constitution","exam_ids":["upsc_cse"],"title":"Constitution",
        "domain":"Polity","learning_objectives":["Constitutional rights"],
        "study_sequence":[],"checklist":[],"practice_plan":{}
    }]})
    monkeypatch.setattr(materials,"retrieve_knowledge",lambda *args,**kwargs:evidence)
    async def fail_generation(**kwargs):
        raise materials.AIProviderNotConfigured("No provider configured")
    monkeypatch.setattr(materials,"generate_json",fail_generation)
    result=asyncio.run(materials.generate_topic_materials(
        path,user_id=1,exam_ids=["upsc_cse"],batch_size=1
    ))
    assert result["provider_failures"] == 1
    with db.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM topic_study_materials").fetchone()[0] == 0

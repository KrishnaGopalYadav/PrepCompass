import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main
from app.resource_catalog import ensure_resource_schema, list_discovered_pdf_links, record_discovered_pdf_links


def make_client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "discovery.db"))
    main.initialise_database()
    ensure_resource_schema(main.DATABASE_PATH)
    main.ensure_stage2_schema(main.DATABASE_PATH)
    main.ensure_document_pipeline_schema(main.DATABASE_PATH)
    return TestClient(main.app)


def register(client):
    response = client.post("/api/auth/register", json={
        "email": "discovery@example.com",
        "display_name": "Discovery User",
        "password": "safe-password-123",
    })
    assert response.status_code == 201


class FakeResponse:
    status_code = 200
    headers = {"content-type": "text/html; charset=utf-8"}

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def aiter_bytes(self):
        yield b"""
          <a href="/uploads/2025/gs1.pdf">GS I</a>
          <a href="/uploads/2025/gs1.pdf">duplicate</a>
          <a href="https://example.com/forged.pdf">external</a>
          <a href="/uploads/2025/essay.pdf">Essay</a>
        """


class FakeAsyncClient:
    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    def stream(self, *args, **kwargs):
        return FakeResponse()


def test_discovery_endpoints_require_authentication(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    assert client.post("/api/resources/sources/upsc-pyq-current/discover-pdfs").status_code == 401
    assert client.get("/api/resources/discovered-pdfs").status_code == 401


def test_discovery_persists_only_unique_official_pdf_candidates(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    register(client)
    monkeypatch.setattr(main.httpx, "AsyncClient", FakeAsyncClient)

    first = client.post("/api/resources/sources/upsc-pyq-current/discover-pdfs")
    assert first.status_code == 200
    payload = first.json()
    assert payload["discovered_this_check"] == 2
    assert payload["total_candidates"] == 2
    assert all(item["review_status"] == "pending_mapping" for item in payload["items"])
    assert all(item["discovery_count"] == 1 for item in payload["items"])

    second = client.post("/api/resources/sources/upsc-pyq-current/discover-pdfs")
    assert second.status_code == 200
    assert second.json()["total_candidates"] == 2
    assert all(item["discovery_count"] == 2 for item in second.json()["items"])

    listed = client.get("/api/resources/discovered-pdfs?source_id=upsc-pyq-current")
    assert listed.status_code == 200
    assert listed.json()["count"] == 2
    assert all("upsc.gov.in" in item["document_url"] for item in listed.json()["items"])


def test_discovery_rejects_sources_outside_automation_allowlist(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    register(client)
    response = client.post("/api/resources/sources/pib/discover-pdfs")
    assert response.status_code == 422


def test_discovery_candidate_registry_is_idempotent(tmp_path):
    database = str(tmp_path / "registry.db")
    from app.resource_catalog import ensure_resource_schema
    ensure_resource_schema(database)
    # Seed the curated sources before recording candidate links.
    from app.resource_catalog import list_sources
    list_sources(database)
    url = "https://upsc.gov.in/uploads/2025/paper.pdf"
    first = record_discovered_pdf_links(database, "upsc-pyq-current", [url])
    second = record_discovered_pdf_links(database, "upsc-pyq-current", [url])
    assert len(first) == len(second) == 1
    assert second[0]["discovery_count"] == 2
    assert list_discovered_pdf_links(database, "upsc-pyq-current")[0]["review_status"] == "pending_mapping"

class AutoMappingResponse(FakeResponse):
    async def aiter_bytes(self):
        yield b"""
          <a href="/uploads/2025/QP-CSP-25-GENERAL-STUDIES-PAPER-I.pdf">
            Civil Services Preliminary Examination 2025 General Studies Paper I
          </a>
        """


class AutoMappingClient(FakeAsyncClient):
    def stream(self, *args, **kwargs):
        return AutoMappingResponse()


def test_discovery_automatically_maps_clear_exam_year_stage_and_paper_metadata(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    register(client)
    monkeypatch.setattr(main.httpx, "AsyncClient", AutoMappingClient)

    response = client.post("/api/resources/sources/upsc-pyq-current/discover-pdfs")
    assert response.status_code == 200
    payload = response.json()
    assert payload["auto_mapped"] == 1  # One canonical CSE record; the same paper screens IFoS
    mappings = client.get("/api/resources/discovered-pdfs/mappings").json()["items"]
    assert {item["exam_id"] for item in mappings} == {"upsc_cse"}
    assert all(item["cycle_year"] == 2025 for item in mappings)
    assert all(item["stage"] == "preliminary" for item in mappings)
    assert all(item["paper_code"] == "GS-I" for item in mappings)
    assert all(item["review_status"] == "pending_review" for item in mappings)
    assert all(item["rights_status"] == "permission_pending" for item in mappings)

    document_id = mappings[0]["document_id"]
    approved = client.patch(f"/api/resources/documents/{document_id}/mapping-review",
                            json={"decision":"approve","reviewer_note":"Checked official paper label."})
    assert approved.status_code == 200
    rights = client.patch(f"/api/resources/documents/{document_id}/rights", json={
        "rights_status":"user_provided","rights_confirmed":True,
        "reviewer_note":"I will upload a copy I am permitted to use."
    })
    assert rights.status_code == 200
    assert rights.json()["rights_status"] == "user_provided"
    assert client.get("/api/resources/documents").status_code == 200


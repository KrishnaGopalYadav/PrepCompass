import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import main


def test_original_materials_endpoint_serves_manifest_backed_content(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "DATABASE_PATH", str(tmp_path / "original-materials.db"))
    main.initialise_database()
    main.ensure_planning_schema(main.DATABASE_PATH)
    client = TestClient(main.app)

    registration = client.post("/api/auth/register", json={
        "email": "original-materials@example.com",
        "display_name": "Original Materials Acceptance",
        "password": "original-materials-password-123",
    })
    assert registration.status_code == 201, registration.text

    response = client.get("/api/materials/original?limit=200")
    assert response.status_code == 200, response.text

    payload = response.json()
    assert payload["count"] > 0
    assert payload["count"] == payload["coverage"]["material_count"]
    assert payload["coverage"]["ownership"] == "first_party_original"
    assert payload["items"][0]["ownership"] == "first_party_original"
    assert len(payload["items"][0]["content"]) >= 500
    assert payload["items"][0]["content_path"]

from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_railway_root_dockerfile_uses_repository_root_build_context():
    dockerfile = (REPOSITORY_ROOT / "Dockerfile").read_text(encoding="utf-8")

    for source in (
        "backend/requirements.txt",
        "backend/app",
        "backend/tests",
        "backend/scripts",
        "data/catalogs",
    ):
        assert (REPOSITORY_ROOT / source).exists()
        assert f"COPY {source} " in dockerfile

    assert 'CMD ["python", "-m", "app.staging_supervisor"]' in dockerfile
    assert "EXPOSE 8000" in dockerfile


def test_local_compose_backend_dockerfile_remains_separate():
    # Local Compose uses backend/Dockerfile with its existing API-only CMD;
    # Railway uses the repository-root Dockerfile with the staging supervisor.
    assert (REPOSITORY_ROOT / "backend" / "Dockerfile").is_file()

from app.security_config import resolve_allowed_origins


def test_development_keeps_local_browser_origins():
    origins = resolve_allowed_origins(
        "https://dev.example.test/",
        "http://localhost:3011/",
        "development",
    )
    assert "https://dev.example.test" in origins
    assert "http://localhost:3011" in origins
    assert "http://127.0.0.1:3011" in origins


def test_staging_rejects_loopback_origins_even_if_configured():
    origins = resolve_allowed_origins(
        "https://staging.example.test/,http://localhost:3011,http://127.0.0.1:3011",
        "https://staging.example.test/",
        "staging",
    )
    assert origins == {"https://staging.example.test"}


def test_production_does_not_add_default_local_origins():
    origins = resolve_allowed_origins("", "http://localhost:3011", "production")
    assert origins == set()


def test_non_development_preserves_explicit_public_origins():
    origins = resolve_allowed_origins(
        "https://web.example.test/,https://admin.example.test",
        "https://web.example.test/",
        "staging",
    )
    assert origins == {"https://web.example.test", "https://admin.example.test"}



def test_local_release_candidate_keeps_only_explicit_loopback_preview_origins():
    origins = resolve_allowed_origins(
        "http://localhost:3012,http://127.0.0.1:3012",
        "http://localhost:3012",
        "release-candidate",
    )
    assert origins == {"http://localhost:3012", "http://127.0.0.1:3012"}

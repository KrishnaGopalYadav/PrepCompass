from app.platform_release import release_metadata


def test_release_metadata_has_compatible_defaults(monkeypatch):
    monkeypatch.delenv("APP_VERSION", raising=False)
    monkeypatch.delenv("MINIMUM_SUPPORTED_APP_VERSION", raising=False)
    monkeypatch.delenv("RELEASE_CHANNEL", raising=False)
    monkeypatch.delenv("RELEASE_NOTES_URL", raising=False)

    result = release_metadata()

    assert result["app_version"] == "0.3.0"
    assert result["minimum_supported_version"] == "0.1.0"
    assert result["release_channel"] == "stable"
    assert result["release_notes_url"] is None
    assert result["delivery"]["android"] == "google_play"
    assert result["delivery"]["ios_ipados"] == "apple_app_store"


def test_release_metadata_reads_deployment_configuration(monkeypatch):
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    monkeypatch.setenv("MINIMUM_SUPPORTED_APP_VERSION", "1.1.0")
    monkeypatch.setenv("RELEASE_CHANNEL", "beta")
    monkeypatch.setenv("RELEASE_NOTES_URL", "https://example.test/releases/1.2.3")

    result = release_metadata()

    assert result["app_version"] == "1.2.3"
    assert result["minimum_supported_version"] == "1.1.0"
    assert result["release_channel"] == "beta"
    assert result["release_notes_url"] == "https://example.test/releases/1.2.3"

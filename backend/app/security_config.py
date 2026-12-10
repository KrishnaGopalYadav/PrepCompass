"""Environment-aware browser origin policy for PrepCompass."""
from __future__ import annotations

from urllib.parse import urlsplit


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
LOCAL_DEV_ORIGINS = {"http://localhost:3011", "http://127.0.0.1:3011"}


def _normalise(origin: str) -> str:
    return (origin or "").strip().rstrip("/")


def _is_loopback(origin: str) -> bool:
    try:
        return (urlsplit(origin).hostname or "").lower() in LOCAL_HOSTS
    except ValueError:
        return False


def resolve_allowed_origins(configured: str, frontend_url: str, environment: str) -> set[str]:
    """Allow local origins only in local development/test, never by staging defaults."""
    mode = (environment or "development").strip().lower()
    origins = {_normalise(value) for value in (configured or "").split(",") if _normalise(value)}
    frontend = _normalise(frontend_url)
    if frontend:
        origins.add(frontend)
    if mode in {"development", "dev", "local", "test"}:
        origins.update(LOCAL_DEV_ORIGINS)
    elif mode in {"release-candidate", "release_candidate", "preview"}:
        # Local release-candidate Compose uses explicit loopback origins on a separate port.
        pass
    else:
        origins = {origin for origin in origins if not _is_loopback(origin)}
    return origins

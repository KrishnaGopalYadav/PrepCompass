"""Shared Redis cache with safe fail-open behaviour.

Only explicitly selected read endpoints should use this cache. Never cache session,
account, planner, study-log, assessment, notification, or other user-private responses
without a user-scoped key and explicit invalidation.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from typing import Any, Callable

logger = logging.getLogger(__name__)
_PREFIX = os.getenv("CACHE_KEY_PREFIX", "prepcompass:v1")
_client = None
_client_checked = False
_retry_after = 0.0


def _redis():
    global _client, _client_checked, _retry_after
    if _client_checked and (_client is not None or time.monotonic() < _retry_after):
        return _client
    _client_checked = True
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        return None
    try:
        from redis import Redis
        client = Redis.from_url(
            url,
            socket_connect_timeout=float(os.getenv("REDIS_CONNECT_TIMEOUT", "0.5")),
            socket_timeout=float(os.getenv("REDIS_SOCKET_TIMEOUT", "0.5")),
            health_check_interval=30,
            decode_responses=True,
        )
        client.ping()
        _client = client
    except Exception as exc:
        logger.warning("Redis cache unavailable; continuing without cache (%s)", type(exc).__name__)
        _client = None
        _retry_after = time.monotonic() + 10.0
    return _client


def cache_key(namespace: str, params: Any = None) -> str:
    encoded = json.dumps(params or {}, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return f"{_PREFIX}:{namespace}:{digest}"


def cached_json(namespace: str, params: Any, loader: Callable[[], Any], ttl: int = 60) -> Any:
    """Return cached JSON or execute loader; Redis failures never fail the request."""
    client = _redis()
    key = cache_key(namespace, params)
    if client is not None:
        try:
            value = client.get(key)
            if value is not None:
                return json.loads(value)
        except Exception as exc:
            logger.warning("Redis cache read failed (%s)", type(exc).__name__)
    result = loader()
    if client is not None:
        try:
            client.setex(key, max(1, int(ttl)), json.dumps(result, separators=(",", ":"), default=str))
        except Exception as exc:
            logger.warning("Redis cache write failed (%s)", type(exc).__name__)
    return result


def invalidate_cache(*namespaces: str) -> None:
    """Invalidate namespace keys after writes; SCAN avoids blocking Redis with KEYS."""
    client = _redis()
    if client is None:
        return
    try:
        for namespace in namespaces:
            pattern = f"{_PREFIX}:{namespace}:*"
            batch = []
            for key in client.scan_iter(match=pattern, count=200):
                batch.append(key)
                if len(batch) >= 200:
                    client.delete(*batch)
                    batch.clear()
            if batch:
                client.delete(*batch)
    except Exception as exc:
        logger.warning("Redis cache invalidation failed (%s)", type(exc).__name__)


def cache_status() -> dict[str, Any]:
    client = _redis()
    if client is None:
        return {"enabled": False, "backend": "none", "status": "degraded"}
    try:
        client.ping()
        return {"enabled": True, "backend": "redis", "status": "ok"}
    except Exception:
        return {"enabled": False, "backend": "redis", "status": "unavailable"}

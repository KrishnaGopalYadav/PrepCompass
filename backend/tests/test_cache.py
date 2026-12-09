import json

from app import cache


class FakeRedis:
    def __init__(self):
        self.values = {}
    def ping(self):
        return True
    def get(self, key):
        return self.values.get(key)
    def setex(self, key, ttl, value):
        self.values[key] = value
    def scan_iter(self, match, count):
        prefix = match[:-1]
        return [key for key in self.values if key.startswith(prefix)]
    def delete(self, *keys):
        for key in keys:
            self.values.pop(key, None)


def test_cache_key_is_stable_for_equivalent_parameter_order():
    assert cache.cache_key("catalog", {"exam": "cse", "year": 2028}) == cache.cache_key(
        "catalog", {"year": 2028, "exam": "cse"}
    )


def test_cached_json_uses_shared_redis_value(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(cache, "_client", fake)
    monkeypatch.setattr(cache, "_client_checked", True)
    calls = []
    loader = lambda: calls.append("load") or {"items": [1, 2]}
    first = cache.cached_json("catalog_test", {"exam": "cse"}, loader, ttl=30)
    second = cache.cached_json("catalog_test", {"exam": "cse"}, loader, ttl=30)
    assert first == second == {"items": [1, 2]}
    assert calls == ["load"]


def test_cache_invalidation_removes_only_requested_namespace(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(cache, "_client", fake)
    monkeypatch.setattr(cache, "_client_checked", True)
    fake.setex(cache.cache_key("catalog_a", {}), 60, json.dumps({"a": 1}))
    fake.setex(cache.cache_key("catalog_b", {}), 60, json.dumps({"b": 1}))
    cache.invalidate_cache("catalog_a")
    assert cache.cache_key("catalog_a", {}) not in fake.values
    assert cache.cache_key("catalog_b", {}) in fake.values

def test_cache_fails_open_when_redis_is_not_configured(monkeypatch):
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setattr(cache, "_client", None)
    monkeypatch.setattr(cache, "_client_checked", False)
    result = cache.cached_json("uncached_test", {}, lambda: {"available": True}, ttl=5)
    assert result == {"available": True}

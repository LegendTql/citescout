from citescout.cache import Cache


def test_cache_roundtrip_and_expiry(tmp_path):
    cache = Cache(tmp_path / "c.db")
    cache.set("k", {"a": 1})
    assert cache.get("k") == {"a": 1}
    cache.set("old", {"a": 1}, ttl_seconds=-1)
    assert cache.get("old") is None
    assert cache.get("missing") is None

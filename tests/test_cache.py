import struct

from dnsproxy.cache import TTLCache
from dnsproxy.dns import record_ttls
from tests.helpers import FakeClock, build_query, build_response

KEY = ("example.com", 1, 1, False)


def test_hit_rewrites_id_and_decrements_ttl():
    clock = FakeClock()
    cache = TTLCache(clock=clock)
    cache.put(KEY, build_response(build_query("example.com"), ttl=60))
    clock.t += 20
    out = cache.get(KEY, 0xBEEF)
    assert struct.unpack("!H", out[:2])[0] == 0xBEEF
    assert [t for _, t in record_ttls(out)] == [40]


def test_expires_after_ttl():
    clock = FakeClock()
    cache = TTLCache(clock=clock)
    cache.put(KEY, build_response(build_query("example.com"), ttl=10))
    clock.t += 10
    assert cache.get(KEY, 1) is None
    assert len(cache) == 0


def test_ttl_zero_not_cached_and_lru_eviction():
    cache = TTLCache(max_entries=2)
    cache.put(KEY, build_response(build_query("example.com"), ttl=0))
    assert cache.get(KEY, 1) is None
    for n in ("a.com", "b.com", "c.com"):
        cache.put((n, 1, 1, False), build_response(build_query(n), ttl=60))
    assert len(cache) == 2 and cache.get(("a.com", 1, 1, False), 1) is None


def test_max_ttl_cap():
    clock = FakeClock()
    cache = TTLCache(max_ttl=100, clock=clock)
    cache.put(KEY, build_response(build_query("example.com"), ttl=86400))
    clock.t += 101
    assert cache.get(KEY, 1) is None

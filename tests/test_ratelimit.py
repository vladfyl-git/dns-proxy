from dnsproxy.ratelimit import RateLimiter
from tests.helpers import FakeClock


def test_burst_then_refill():
    clock = FakeClock()
    rl = RateLimiter(rate=1, burst=3, clock=clock)
    assert [rl.allow("1.1.1.1") for _ in range(4)] == [True, True, True, False]
    assert rl.allow("2.2.2.2")  # alt client, alta galeata
    clock.t += 2
    assert rl.allow("1.1.1.1")


def test_disabled_when_rate_zero():
    rl = RateLimiter(rate=0, burst=1)
    assert all(rl.allow("x") for _ in range(100))


def test_memory_is_bounded():
    rl = RateLimiter(rate=1, burst=1, max_clients=5)
    for i in range(50):
        rl.allow(f"10.0.0.{i}")
    assert len(rl._buckets) <= 5

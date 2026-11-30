"""Rate limiting per client: token bucket."""
import threading
import time
from collections import OrderedDict


class RateLimiter:
    """Fiecare IP primeste `rate` token-uri/secunda, cu maxim `burst` acumulate."""

    def __init__(self, rate: float, burst: int, max_clients=10_000, clock=time.monotonic):
        self.rate = rate
        self.burst = burst
        self.max_clients = max_clients  # limiteaza memoria folosita
        self._clock = clock
        self._lock = threading.Lock()
        self._buckets = OrderedDict()  # ip -> (tokens, last_time)

    def allow(self, ip: str) -> bool:
        if self.rate <= 0:
            return True  # dezactivat
        now = self._clock()
        with self._lock:
            tokens, last = self._buckets.pop(ip, (self.burst, now))
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            allowed = tokens >= 1
            if allowed:
                tokens -= 1
            self._buckets[ip] = (tokens, now)  # reintrodus la sfarsit (LRU)
            if len(self._buckets) > self.max_clients:
                self._buckets.popitem(last=False)
        return allowed

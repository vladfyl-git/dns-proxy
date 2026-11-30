"""Statistici thread-safe, cu memorie limitata."""
import threading
import time
from collections import Counter

MAX_TRACKED = 10_000  # un atacator poate cere milioane de subdomenii unice
QUERY_OUTCOMES = ("blocked", "cached", "forwarded", "error")


def _bump(counter: Counter, key: str) -> None:
    if key in counter or len(counter) < MAX_TRACKED:
        counter[key] += 1


class Stats:
    def __init__(self):
        self._lock = threading.Lock()
        self._counters = Counter()
        self._blocked = Counter()
        self._top = Counter()
        self.started = time.time()

    def record(self, outcome: str, domain: str | None = None) -> None:
        with self._lock:
            self._counters[outcome] += 1
            if outcome in QUERY_OUTCOMES:
                self._counters["total"] += 1
            if domain:
                _bump(self._top, domain)
                if outcome == "blocked":
                    _bump(self._blocked, domain)

    def snapshot(self, top_n=20) -> dict:
        with self._lock:
            keys = ("total", *QUERY_OUTCOMES, "rate_limited", "overloaded")
            return {
                "uptime_seconds": int(time.time() - self.started),
                "counters": {k: self._counters[k] for k in keys},
                "blocked_domains": self._blocked.most_common(top_n),
                "top_domains": self._top.most_common(top_n),
            }

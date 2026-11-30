"""Cache LRU care respecta TTL-ul din raspunsurile DNS."""
import struct
import threading
import time
from collections import OrderedDict

from .dns import DNSError, record_ttls


class TTLCache:
    def __init__(self, max_entries=10_000, max_ttl=3600, clock=time.monotonic):
        self.max_entries = max_entries
        self.max_ttl = max_ttl
        self._clock = clock
        self._lock = threading.Lock()
        self._items = OrderedDict()  # key -> (expires, stored_at, raw, [(offset, ttl)])

    def put(self, key, response: bytes) -> None:
        if len(response) < 12:
            return
        rcode = response[3] & 0x0F
        truncated = response[2] & 0x02
        if truncated or rcode not in (0, 3):  # cache doar NOERROR si NXDOMAIN
            return
        try:
            ttls = record_ttls(response)
        except DNSError:
            return
        if not ttls:
            return
        ttl = min(min(t for _, t in ttls), self.max_ttl)
        if ttl <= 0:
            return
        now = self._clock()
        with self._lock:
            self._items[key] = (now + ttl, now, response, ttls)
            self._items.move_to_end(key)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)  # scoate cel mai vechi

    def get(self, key, query_id: int):
        now = self._clock()
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            expires, stored_at, raw, ttls = item
            if now >= expires:
                del self._items[key]
                return None
            self._items.move_to_end(key)
        elapsed = int(now - stored_at)
        out = bytearray(raw)
        out[0:2] = struct.pack("!H", query_id)  # ID-ul cererii curente
        for offset, ttl in ttls:  # TTL-urile scad cu timpul scurs in cache
            remaining = max(min(ttl, self.max_ttl) - elapsed, 0)
            out[offset:offset + 4] = struct.pack("!I", remaining)
        return bytes(out)

    def __len__(self) -> int:
        return len(self._items)

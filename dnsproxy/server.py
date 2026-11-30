"""Nucleul proxy-ului + serverele UDP si TCP."""
import logging
import socket
import socketserver
import struct
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from .blocklist import Blocklist
from .cache import TTLCache
from .dns import (
    RCODE_NOTIMP,
    RCODE_NXDOMAIN,
    RCODE_SERVFAIL,
    DNSError,
    build_formerr,
    build_reply,
    parse_query,
)
from .ratelimit import RateLimiter
from .stats import Stats

log = logging.getLogger("dnsproxy")

MAX_TCP_MSG = 65535
MAX_QUERIES_PER_CONN = 20


# ---------- comunicarea cu resolver-ul real (upstream) ----------

def recv_exact(sock: socket.socket, n: int) -> bytes | None:
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def forward_udp(upstream, data: bytes, timeout: float) -> bytes:
    deadline = time.monotonic() + timeout
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, upstream)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout("upstream timeout")
            s.settimeout(remaining)
            resp, addr = s.recvfrom(4096)
            # acceptam doar raspunsuri de la upstream, cu acelasi ID
            if addr[0] == upstream[0] and addr[1] == upstream[1] and resp[:2] == data[:2]:
                return resp


def forward_tcp(upstream, data: bytes, timeout: float) -> bytes:
    with socket.create_connection(upstream, timeout=timeout) as s:
        s.settimeout(timeout)
        s.sendall(struct.pack("!H", len(data)) + data)
        hdr = recv_exact(s, 2)
        if hdr is None:
            raise OSError("upstream a inchis conexiunea")
        body = recv_exact(s, struct.unpack("!H", hdr)[0])
        if body is None:
            raise OSError("raspuns TCP incomplet")
        return body


def make_forwarder(upstream, timeout=3.0):
    def forward(data: bytes, use_tcp: bool) -> bytes:
        if use_tcp:
            return forward_tcp(upstream, data, timeout)
        resp = forward_udp(upstream, data, timeout)
        if len(resp) >= 3 and resp[2] & 0x02:  # bit TC: raspuns trunchiat -> reincercam pe TCP
            resp = forward_tcp(upstream, data, timeout)
        return resp
    return forward


# ---------- logica proxy ----------

class DNSProxy:
    def __init__(self, blocklist: Blocklist, cache: TTLCache, limiter: RateLimiter,
                 stats: Stats, forward, workers=32):
        self.blocklist = blocklist
        self.cache = cache
        self.limiter = limiter
        self.stats = stats
        self.forward = forward
        self.workers = workers
        self.slots = threading.BoundedSemaphore(workers)  # limiteaza cererile simultane

    def admit(self, client_ip: str) -> bool:
        """Rate limiting; se apeleaza INAINTE de orice munca costisitoare."""
        if not self.limiter.allow(client_ip):
            self.stats.record("rate_limited")
            return False
        return True

    def handle_query(self, data: bytes, use_tcp: bool = False) -> bytes | None:
        """Primeste o cerere DNS (bytes), intoarce raspunsul (bytes) sau None = ignora."""
        if len(data) >= 3 and data[2] & 0x80:
            return None  # e un RASPUNS, nu o cerere: ignoram (evita bucle/reflexie)
        try:
            q = parse_query(data)
        except DNSError:
            self.stats.record("error")
            return build_formerr(data)
        if (q.flags >> 11) & 0xF != 0:  # opcode != QUERY
            return build_reply(data, q, RCODE_NOTIMP)

        if self.blocklist.is_blocked(q.qname):
            self.stats.record("blocked", q.qname)
            log.info("%r type=%d -> BLOCKED", q.qname, q.qtype)
            return build_reply(data, q, RCODE_NXDOMAIN)

        # Excludem doar ID-ul; cookie-urile, flag-urile si optiunile EDNS trebuie izolate.
        key = (data[2:], use_tcp)
        cached = self.cache.get(key, q.id)
        if cached is not None:
            self.stats.record("cached", q.qname)
            log.info("%r type=%d -> CACHE", q.qname, q.qtype)
            return cached

        try:
            resp = self.forward(data, use_tcp)
            if len(resp) < 12 or resp[:2] != data[:2]:
                raise ValueError("raspuns upstream invalid")
        except (OSError, ValueError):
            self.stats.record("error", q.qname)
            log.warning("%r type=%d -> upstream esuat", q.qname, q.qtype)
            return build_reply(data, q, RCODE_SERVFAIL)

        self.cache.put(key, resp)
        self.stats.record("forwarded", q.qname)
        log.info("%r type=%d -> FORWARDED", q.qname, q.qtype)
        return resp


# ---------- UDP ----------

def serve_udp(proxy: DNSProxy, sock: socket.socket, stop: threading.Event) -> None:
    sock.settimeout(1.0)  # ca sa putem verifica `stop`
    with ThreadPoolExecutor(max_workers=proxy.workers) as pool:
        while not stop.is_set():
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not proxy.admit(addr[0]):
                continue  # UDP: nu raspundem (adresa sursa poate fi falsificata)
            if not proxy.slots.acquire(blocking=False):
                proxy.stats.record("overloaded")
                continue
            pool.submit(_udp_task, proxy, sock, data, addr)


def _udp_task(proxy, sock, data, addr):
    try:
        resp = proxy.handle_query(data, use_tcp=False)
        if resp is not None:
            sock.sendto(resp, addr)
    except Exception:  # un thread nu trebuie sa omoare serverul
        log.exception("eroare la procesarea cererii UDP")
    finally:
        proxy.slots.release()


# ---------- TCP ----------

class _TCPHandler(socketserver.BaseRequestHandler):
    def handle(self):
        proxy: DNSProxy = self.server.proxy
        conn = self.request
        conn.settimeout(5.0)  # clientii lenti nu tin conexiunea la infinit
        ip = self.client_address[0]
        if not proxy.slots.acquire(blocking=False):
            proxy.stats.record("overloaded")
            return
        try:
            for _ in range(MAX_QUERIES_PER_CONN):
                hdr = recv_exact(conn, 2)
                if hdr is None:
                    return
                (length,) = struct.unpack("!H", hdr)
                if length == 0 or length > MAX_TCP_MSG:
                    return
                data = recv_exact(conn, length)
                if data is None or not proxy.admit(ip):
                    return
                resp = proxy.handle_query(data, use_tcp=True)
                if resp is None:
                    return
                conn.sendall(struct.pack("!H", len(resp)) + resp)
        except OSError:
            pass
        finally:
            proxy.slots.release()


class ThreadingTCP(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, addr, proxy: DNSProxy):
        self.proxy = proxy
        super().__init__(addr, _TCPHandler)

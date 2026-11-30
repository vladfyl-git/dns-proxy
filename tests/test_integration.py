"""Test cap-coada: client real -> proxy (UDP si TCP) -> upstream fals local."""
import socket
import struct
import threading

from dnsproxy.blocklist import Blocklist
from dnsproxy.cache import TTLCache
from dnsproxy.ratelimit import RateLimiter
from dnsproxy.server import DNSProxy, ThreadingTCP, make_forwarder, recv_exact, serve_udp
from dnsproxy.stats import Stats
from tests.helpers import build_query, build_response


def start_fake_upstream():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 0))
    sock.settimeout(0.2)
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                data, addr = sock.recvfrom(4096)
            except socket.timeout:
                continue
            sock.sendto(build_response(data), addr)

    threading.Thread(target=loop, daemon=True).start()

    # acelasi port si pe TCP (cererile venite pe TCP sunt trimise upstream tot pe TCP)
    tsock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    tsock.bind(sock.getsockname())
    tsock.listen()
    tsock.settimeout(0.2)

    def tcp_loop():
        while not stop.is_set():
            try:
                conn, _ = tsock.accept()
            except socket.timeout:
                continue
            with conn:
                n = struct.unpack("!H", recv_exact(conn, 2))[0]
                resp = build_response(recv_exact(conn, n))
                conn.sendall(struct.pack("!H", len(resp)) + resp)

    threading.Thread(target=tcp_loop, daemon=True).start()
    return sock.getsockname(), stop


def test_udp_and_tcp_end_to_end():
    upstream, up_stop = start_fake_upstream()
    proxy = DNSProxy(Blocklist(["blocked.com"]), TTLCache(), RateLimiter(0, 1), Stats(),
                     make_forwarder(upstream, timeout=1.0))
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind(("127.0.0.1", 0))
    stop = threading.Event()
    threading.Thread(target=serve_udp, args=(proxy, udp, stop), daemon=True).start()
    tcp = ThreadingTCP(("127.0.0.1", 0), proxy)
    threading.Thread(target=tcp.serve_forever, daemon=True).start()

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as c:
            c.settimeout(2)
            c.sendto(build_query("ok.com", qid=5), udp.getsockname())
            resp, _ = c.recvfrom(4096)
            assert resp[3] & 0x0F == 0 and resp[-4:] == bytes((1, 2, 3, 4))
            c.sendto(build_query("x.blocked.com", qid=6), udp.getsockname())
            resp, _ = c.recvfrom(4096)
            assert resp[3] & 0x0F == 3

        with socket.create_connection(tcp.server_address, timeout=2) as c:
            for name, expected in (("ok2.com", 0), ("blocked.com", 3)):
                q = build_query(name)
                c.sendall(struct.pack("!H", len(q)) + q)
                n = struct.unpack("!H", recv_exact(c, 2))[0]
                assert recv_exact(c, n)[3] & 0x0F == expected
    finally:
        stop.set()
        up_stop.set()
        tcp.shutdown()
        tcp.server_close()

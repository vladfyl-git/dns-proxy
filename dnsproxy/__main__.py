import argparse
import logging
import os
import signal
import socket
import threading

from .blocklist import Blocklist
from .cache import TTLCache
from .ratelimit import RateLimiter
from .server import DNSProxy, ThreadingTCP, make_forwarder, serve_udp
from .stats import Stats
from .webui import make_web_server


def parse_hostport(value: str):
    host, _, port = value.rpartition(":")
    return host, int(port)


def parse_args():
    env = os.environ.get
    p = argparse.ArgumentParser(description="Proxy DNS cu blocklist")
    p.add_argument("--listen-host", default=env("LISTEN_HOST", "127.0.0.1"))
    p.add_argument("--port", type=int, default=int(env("PORT", "5353")))
    p.add_argument("--upstream", default=env("UPSTREAM", "1.1.1.1:53"), help="host:port")
    p.add_argument("--blocklist", default=env("BLOCKLIST", "blocklists/blocklist.txt"))
    p.add_argument("--rate", type=float, default=float(env("RATE", "20")),
                   help="cereri/secunda per client (0 = fara limita)")
    p.add_argument("--burst", type=int, default=int(env("BURST", "40")))
    p.add_argument("--web-host", default=env("WEB_HOST", "127.0.0.1"))
    p.add_argument("--web-port", type=int, default=int(env("WEB_PORT", "8080")))
    p.add_argument("--verbose", action="store_true")
    return p.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    blocklist = Blocklist.from_file(args.blocklist) if args.blocklist else Blocklist()
    stats = Stats()
    proxy = DNSProxy(blocklist, TTLCache(), RateLimiter(args.rate, args.burst), stats,
                     make_forwarder(parse_hostport(args.upstream)))

    stop = threading.Event()
    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.bind((args.listen_host, args.port))
    tcp = ThreadingTCP((args.listen_host, args.port), proxy)
    web = make_web_server((args.web_host, args.web_port), stats, len(blocklist))

    threading.Thread(target=serve_udp, args=(proxy, udp, stop), daemon=True).start()
    threading.Thread(target=tcp.serve_forever, daemon=True).start()
    threading.Thread(target=web.serve_forever, daemon=True).start()
    print(f"DNS pe {args.listen_host}:{args.port} (UDP+TCP), upstream {args.upstream}, "
          f"{len(blocklist)} domenii blocate, web pe http://{args.web_host}:{args.web_port}")

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    stop.wait()
    tcp.shutdown()
    web.shutdown()
    udp.close()


if __name__ == "__main__":
    main()

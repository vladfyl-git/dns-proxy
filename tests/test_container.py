"""Smoke test pentru imaginea Docker, activat prin DNSPROXY_TEST_IMAGE."""
import json
import os
import socket
import struct
import subprocess
import time
from urllib.error import URLError
from urllib.request import urlopen

import pytest

from dnsproxy.server import recv_exact
from tests.helpers import build_query

IMAGE = os.environ.get("DNSPROXY_TEST_IMAGE")
pytestmark = pytest.mark.skipif(
    not IMAGE, reason="Seteaza DNSPROXY_TEST_IMAGE pentru testul Docker",
)


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def test_container_serves_dns_and_dashboard():
    container = docker(
        "run", "--detach", "--read-only", "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        "--publish", "127.0.0.1::5353/udp",
        "--publish", "127.0.0.1::5353/tcp",
        "--publish", "127.0.0.1::8080/tcp",
        "--env", "UPSTREAM=127.0.0.1:9",
        "--env", "BLOCKLIST=blocklists/blocklist.txt",
        IMAGE,
    )
    try:
        info = json.loads(docker("inspect", container))[0]
        assert info["Config"]["User"] not in ("", "0", "root")
        ports = info["NetworkSettings"]["Ports"]

        def address(port):
            binding = ports[port][0]
            return binding["HostIp"], int(binding["HostPort"])

        host, port = address("8080/tcp")
        base = f"http://{host}:{port}"
        deadline = time.monotonic() + 15
        while True:
            try:
                with urlopen(base + "/api/stats", timeout=1) as response:
                    json.load(response)
                break
            except (URLError, TimeoutError, ConnectionError) as error:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Container indisponibil dupa 15 secunde") from error
                time.sleep(0.2)

        query = build_query("sub.ads.example.com", qid=42)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
            client.settimeout(3)
            client.sendto(query, address("5353/udp"))
            udp_response, _ = client.recvfrom(4096)
        with socket.create_connection(address("5353/tcp"), timeout=3) as client:
            client.sendall(struct.pack("!H", len(query)) + query)
            header = recv_exact(client, 2)
            assert header is not None
            tcp_response = recv_exact(client, struct.unpack("!H", header)[0])
            assert tcp_response is not None
        for reply in (udp_response, tcp_response):
            assert reply[:2] == query[:2]
            assert reply[3] & 0x0F == 3

        with urlopen(base + "/api/stats", timeout=3) as response:
            counters = json.load(response)["counters"]
        assert counters["blocked"] == counters["total"] == 2
        for path, expected in (
            ("/", b"/dashboard.js"),
            ("/dashboard.js", b"/api/stats"),
            ("/dashboard.css", b"--panel"),
        ):
            with urlopen(base + path, timeout=3) as response:
                assert expected in response.read()
    finally:
        try:
            print(docker("logs", container))
        finally:
            docker("rm", "--force", container)

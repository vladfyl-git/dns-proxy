import struct

import pytest

from dnsproxy.blocklist import Blocklist
from dnsproxy.cache import TTLCache
from dnsproxy.dns import parse_query
from dnsproxy.ratelimit import RateLimiter
from dnsproxy.server import DNSProxy
from dnsproxy.stats import Stats
from tests.helpers import build_query, build_response


def make_proxy(forward=None, rate=0):
    calls = []

    def default_forward(data, use_tcp):
        calls.append(data)
        return build_response(data)

    proxy = DNSProxy(Blocklist(["blocked.com"]), TTLCache(), RateLimiter(rate, 5),
                     Stats(), forward or default_forward)
    return proxy, calls


def rcode(resp):
    return resp[3] & 0x0F


def test_blocked_gets_nxdomain_without_upstream():
    proxy, calls = make_proxy()
    resp = proxy.handle_query(build_query("sub.blocked.com", qid=9))
    assert rcode(resp) == 3 and struct.unpack("!H", resp[:2])[0] == 9
    assert calls == []
    assert proxy.stats.snapshot()["counters"]["blocked"] == 1


def test_forward_then_cache():
    proxy, calls = make_proxy()
    r1 = proxy.handle_query(build_query("ok.com", qid=1))
    r2 = proxy.handle_query(build_query("ok.com", qid=2))
    assert rcode(r1) == 0 and len(calls) == 1
    assert struct.unpack("!H", r2[:2])[0] == 2
    c = proxy.stats.snapshot()["counters"]
    assert (c["forwarded"], c["cached"], c["total"]) == (1, 1, 2)


def test_cache_does_not_replay_another_clients_dns_cookie():
    calls = []

    def forward(data, use_tcp):
        calls.append(data)
        question = parse_query(data)
        response = build_response(data)
        return response[:10] + b"\x00\x01" + response[12:] + data[question.question_end:]

    def query_with_cookie(cookie, qid):
        query = build_query("ok.com", qid=qid, edns=True)
        option = struct.pack("!HH", 10, len(cookie)) + cookie
        return query[:-2] + struct.pack("!H", len(option)) + option

    proxy, _ = make_proxy(forward)
    first_cookie, second_cookie = b"client01", b"client02"
    proxy.handle_query(query_with_cookie(first_cookie, 1))
    second = proxy.handle_query(query_with_cookie(second_cookie, 2))
    cached = proxy.handle_query(query_with_cookie(second_cookie, 3))

    assert second.endswith(second_cookie) and first_cookie not in second
    assert len(calls) == 2
    assert cached == b"\x00\x03" + second[2:]
    counters = proxy.stats.snapshot()["counters"]
    assert (counters["forwarded"], counters["cached"]) == (2, 1)


@pytest.mark.parametrize("difference", ["dnssec", "udp_size", "recursion"])
def test_cache_separates_query_flags_and_edns_settings(difference):
    proxy, calls = make_proxy()
    query = build_query("ok.com", edns=True)
    if difference == "dnssec":
        changed = query[:-6] + struct.pack("!I", 0x8000) + query[-2:]
    elif difference == "udp_size":
        changed = query[:-8] + struct.pack("!H", 512) + query[-6:]
    else:
        changed = query[:2] + b"\x00\x00" + query[4:]
    proxy.handle_query(query)
    proxy.handle_query(changed)
    assert len(calls) == 2


def test_upstream_failure_gives_servfail():
    def broken(data, use_tcp):
        raise OSError("down")
    proxy, _ = make_proxy(broken)
    assert rcode(proxy.handle_query(build_query("ok.com"))) == 2


def test_garbage_and_responses():
    proxy, _ = make_proxy()
    assert rcode(proxy.handle_query(b"\x12\x34garbage")) == 1  # FORMERR
    assert proxy.handle_query(b"x") is None
    resp = build_response(build_query("ok.com"))
    assert proxy.handle_query(resp) is None  # nu raspundem la raspunsuri


def test_rate_limit_admit():
    proxy, _ = make_proxy(rate=0.001)
    results = [proxy.admit("9.9.9.9") for _ in range(8)]
    assert results[:5] == [True] * 5 and not any(results[5:])
    assert proxy.stats.snapshot()["counters"]["rate_limited"] == 3

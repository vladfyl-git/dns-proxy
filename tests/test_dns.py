import pytest

from dnsproxy.dns import DNSError, parse_query, read_name, record_ttls
from tests.helpers import build_query, build_response


def test_parse_query():
    q = parse_query(build_query("WWW.Example.com", qtype=28, qid=7))
    assert (q.id, q.qname, q.qtype, q.qclass) == (7, "www.example.com", 28, 1)


def test_truncated_packets_are_rejected():
    data = build_query("example.com")
    for n in range(0, len(data)):
        with pytest.raises(DNSError):
            parse_query(data[:n])


def test_compression_loop_does_not_hang():
    data = b"\x00" * 12 + b"\xc0\x0c" + b"\x00\x01\x00\x01"  # pointer catre el insusi
    with pytest.raises(DNSError):
        read_name(data, 12)


def test_record_ttls():
    resp = build_response(build_query("example.com"), ttl=300)
    assert [t for _, t in record_ttls(resp)] == [300]

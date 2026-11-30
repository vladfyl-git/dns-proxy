import struct

from dnsproxy.dns import encode_name


def build_query(name, qtype=1, qid=0x1234, edns=False):
    header = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 1 if edns else 0)
    q = header + encode_name(name) + struct.pack("!HH", qtype, 1)
    if edns:  # record OPT minimal
        q += b"\x00" + struct.pack("!HHIH", 41, 4096, 0, 0)
    return q


def build_response(query: bytes, ttl=60, ip=(1, 2, 3, 4)):
    """Raspuns cu un singur record A, copiaza intrebarea din cerere."""
    qid = query[:2]
    # sfarsitul sectiunii Question: header(12) + nume + 4
    pos = 12
    while query[pos] != 0:
        pos += query[pos] + 1
    question = query[12:pos + 1 + 4]
    header = qid + struct.pack("!HHHHH", 0x8180, 1, 1, 0, 0)
    answer = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, ttl, 4) + bytes(ip)
    return header + question + answer


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

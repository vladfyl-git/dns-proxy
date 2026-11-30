"""Parsarea minimala a pachetelor DNS (RFC 1035), scrisa de la zero.

Format mesaj:  Header (12 octeti) | Question | Answer | Authority | Additional
Header: ID(2) FLAGS(2) QDCOUNT(2) ANCOUNT(2) NSCOUNT(2) ARCOUNT(2)
"""
import struct
from dataclasses import dataclass

RCODE_NOERROR = 0
RCODE_FORMERR = 1
RCODE_SERVFAIL = 2
RCODE_NXDOMAIN = 3
RCODE_NOTIMP = 4

TYPE_OPT = 41  # pseudo-record EDNS; campul "TTL" nu e TTL real
MAX_NAME_LEN = 255
MAX_POINTER_JUMPS = 16  # protectie impotriva buclelor de compresie


class DNSError(Exception):
    """Pachet DNS invalid sau trunchiat."""


@dataclass(frozen=True)
class Query:
    id: int
    flags: int
    qname: str
    qtype: int
    qclass: int
    arcount: int
    question_end: int  # offset-ul de dupa sectiunea Question


def encode_name(name: str) -> bytes:
    """'www.example.com' -> b'\\x03www\\x07example\\x03com\\x00'"""
    out = b""
    name = name.strip(".")
    if name:
        for label in name.split("."):
            raw = label.encode("latin-1")
            if not 0 < len(raw) <= 63:
                raise DNSError("eticheta invalida")
            out += bytes([len(raw)]) + raw
    return out + b"\x00"


def read_name(data: bytes, pos: int) -> tuple[str, int]:
    """Citeste un nume (cu suport pentru pointeri de compresie).

    Returneaza (nume_lowercase, pozitia_de_dupa_nume_in_fluxul_original).
    """
    labels = []
    end = None  # unde continua pachetul dupa nume (setat la primul pointer)
    jumps = 0
    total = 0
    while True:
        if pos >= len(data):
            raise DNSError("nume trunchiat")
        length = data[pos]
        if length == 0:
            pos += 1
            if end is None:
                end = pos
            break
        if length & 0xC0 == 0xC0:  # pointer: 2 octeti, primii 2 biti = 11
            if pos + 1 >= len(data):
                raise DNSError("pointer trunchiat")
            if end is None:
                end = pos + 2
            jumps += 1
            if jumps > MAX_POINTER_JUMPS:
                raise DNSError("prea multe salturi de compresie")
            pos = ((length & 0x3F) << 8) | data[pos + 1]
            continue
        if length & 0xC0:
            raise DNSError("tip de eticheta nesuportat")
        pos += 1
        if pos + length > len(data):
            raise DNSError("eticheta trunchiata")
        total += length + 1
        if total > MAX_NAME_LEN:
            raise DNSError("nume prea lung")
        labels.append(data[pos:pos + length].decode("latin-1").lower())
        pos += length
    return ".".join(labels), end


def parse_query(data: bytes) -> Query:
    if len(data) < 12:
        raise DNSError("header trunchiat")
    qid, flags, qd, _an, _ns, ar = struct.unpack("!HHHHHH", data[:12])
    if qd != 1:
        raise DNSError("se asteapta exact o intrebare")
    qname, pos = read_name(data, 12)
    if pos + 4 > len(data):
        raise DNSError("intrebare trunchiata")
    qtype, qclass = struct.unpack("!HH", data[pos:pos + 4])
    return Query(qid, flags, qname, qtype, qclass, ar, pos + 4)


def build_reply(data: bytes, q: Query, rcode: int) -> bytes:
    """Raspuns fara answers (folosit pentru NXDOMAIN, SERVFAIL, NOTIMP)."""
    flags = 0x8000  # QR = raspuns
    flags |= q.flags & 0x7800  # opcode
    flags |= q.flags & 0x0100  # RD copiat din cerere
    flags |= 0x0080  # RA = recursion available
    flags |= rcode
    header = struct.pack("!HHHHHH", q.id, flags, 1, 0, 0, 0)
    return header + data[12:q.question_end]


def build_formerr(data: bytes) -> bytes | None:
    if len(data) < 2:
        return None
    return data[:2] + struct.pack("!HHHHH", 0x8000 | RCODE_FORMERR, 0, 0, 0, 0)


def record_ttls(data: bytes) -> list[tuple[int, int]]:
    """Lista de (offset, ttl) pentru fiecare resource record (fara OPT)."""
    if len(data) < 12:
        raise DNSError("header trunchiat")
    qd, an, ns, ar = struct.unpack("!HHHH", data[4:12])
    pos = 12
    for _ in range(qd):
        _, pos = read_name(data, pos)
        pos += 4
    result = []
    for _ in range(an + ns + ar):
        _, pos = read_name(data, pos)
        if pos + 10 > len(data):
            raise DNSError("record trunchiat")
        rtype, _cls, ttl, rdlen = struct.unpack("!HHIH", data[pos:pos + 10])
        if rtype != TYPE_OPT:
            result.append((pos + 4, ttl))
        pos += 10 + rdlen
        if pos > len(data):
            raise DNSError("rdata trunchiat")
    return result

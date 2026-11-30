"""Blocklist: set de domenii; blocheaza si toate subdomeniile."""


def _normalize(name: str) -> str:
    return name.strip().strip(".").lower()


class Blocklist:
    def __init__(self, domains=()):
        self._domains = {_normalize(d) for d in domains if _normalize(d)}

    @classmethod
    def from_file(cls, path: str) -> "Blocklist":
        """Accepta un domeniu pe linie sau format hosts ('0.0.0.0 domeniu')."""
        domains = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.split("#", 1)[0].split()
                if len(parts) == 1:
                    domains.append(parts[0])
                elif len(parts) == 2 and parts[0] in ("0.0.0.0", "127.0.0.1"):
                    domains.append(parts[1])
        return cls(d for d in domains if _normalize(d) != "localhost")

    def is_blocked(self, name: str) -> bool:
        labels = _normalize(name).split(".")
        # a.b.example.com -> verificam a.b.example.com, b.example.com, example.com, com
        return any(".".join(labels[i:]) in self._domains for i in range(len(labels)))

    def __len__(self) -> int:
        return len(self._domains)

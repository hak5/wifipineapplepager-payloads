"""MAC address helpers and vendor lookup."""
import re

_HEX12 = re.compile(r"[0-9A-F]{12}")


def normalize(value):
    """Accept text with or without separators, or raw bytes. Returns None if invalid."""
    if isinstance(value, (bytes, bytearray)):
        value = value.hex() if len(value) == 6 else bytes(value).decode("ascii", "replace")
    if not isinstance(value, str):
        return None
    digits = re.sub(r"[:\-.\s]", "", value).upper()
    if not _HEX12.fullmatch(digits):
        return None
    return ":".join(digits[i:i + 2] for i in range(0, 12, 2))


def is_unicast(mac):
    first = int(mac[:2], 16)
    return not first & 1 and mac != "00:00:00:00:00:00"


def is_local(mac):
    """Locally administered bit: set on randomized Wi-Fi addresses."""
    return bool(int(mac[:2], 16) & 2)


class Vendors:
    """Lazy lookup in the OUI list shipped with the Pager."""

    def __init__(self, paths):
        self.paths = paths
        self.table = None

    def __call__(self, mac):
        if self.table is None:
            self.table = self._load()
        return self.table.get(mac[:8].replace(":", ""), "")

    def _load(self):
        for path in self.paths:
            try:
                with open(path, encoding="utf-8", errors="replace") as handle:
                    table = {}
                    for line in handle:
                        fields = line.rstrip("\n").split("\t")
                        key = re.sub(r"[:\-]", "", fields[0].strip()).upper()
                        if len(fields) > 1 and len(key) == 6:
                            table[key] = fields[-1].strip()
                    return table
            except OSError:
                continue
        return {}

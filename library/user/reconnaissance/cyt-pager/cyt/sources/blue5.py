"""Reads the database of blue5, the Pager's own Bluetooth service. Opened read-only.

blue5 hears Bluetooth LE and Classic and saves what it heard about every 30 s.
Classic devices are found by the inquiries that blue5 sends; CYT sends nothing.
The schema is not officially documented, so the columns are checked before every use.
"""
import logging
import os
import sqlite3
import time
from contextlib import closing
from urllib.parse import quote

from ..mac import normalize
from . import Observation
from .ble import identify

log = logging.getLogger(__name__)
COLUMNS = {"scan", "mac", "last_seen", "transports", "le_random", "rssi", "name", "svc16", "mfr",
           "svcd"}
OPTIONAL = ("packets", "rssi_avg")
SLACK = 120         # seconds by which a row may be written late
SILENT_AFTER = 300  # seconds without new data before the status says so


def advert(mfr, service_data, services):
    """The parts of an advertisement that blue5 keeps, as advertising data for identify().
    It keeps service data with its length and type, manufacturer data without them."""
    data = service_data if isinstance(service_data, bytes) else b""
    if isinstance(mfr, bytes) and 0 < len(mfr) < 255:
        data = bytes([len(mfr) + 1, 0xFF]) + mfr + data
    for text in (services or b"").split(b","):
        try:
            data = b"\x03\x03" + int(text, 16).to_bytes(2, "little") + data
        except (ValueError, OverflowError):
            continue
    return data


class Unusable(Exception):
    pass


class Blue5Source:
    def __init__(self, path):
        self.path = path
        self.times = None       # {(scan, address): last seen}; None before the first poll
        self.active = None      # when something new was heard, on the monotonic clock
        self.status = "starting"

    def start(self):
        """Nothing runs in the background; see BleSource."""

    def stop(self):
        pass

    def drain(self):
        """Devices heard since the previous call. The first call only establishes a
        baseline: what is already in the database says nothing about what is nearby."""
        try:
            found = self._poll()
        except (Unusable, sqlite3.Error) as error:
            if "locked" not in str(error):
                text = str(error) if isinstance(error, Unusable) else f"cannot read blue5.db: {error}"
                if self.status != text:
                    log.error("Bluetooth: %s", text)
                self.status = text
                return []
            found = []          # blue5 is writing; the rows are still there next time
        now = time.monotonic()
        if found:
            self.active = now
        if self.active is None:
            self.status = "waiting for new data"
        elif now - self.active > SILENT_AFTER:
            self.status = "no new data for over 5 min"
        else:
            self.status = "running"
        return found

    def _poll(self):
        if not os.path.exists(self.path):
            raise Unusable("database not found: turn on blue5 or use btmon")
        with closing(sqlite3.connect(f"file:{quote(self.path)}?mode=ro", uri=True,
                                     timeout=0.5)) as db:
            db.text_factory = bytes     # names may hold arbitrary bytes
            columns = {row[1].decode() for row in db.execute("PRAGMA table_info(bt_device)")}
            missing = COLUMNS - columns
            if missing:
                raise Unusable("unknown blue5.db schema, missing: "
                               + ", ".join(sorted(missing)))
            if self.times is None:
                self.times = {(scan, mac): seen for scan, mac, seen in db.execute(
                    "SELECT scan, mac, last_seen FROM bt_device")}
                return []
            # The wall clock matters after the Pager's clock has been set back.
            newest = max((seen for seen in self.times.values() if seen is not None), default=0)
            extra = ", ".join(name if name in columns else "NULL" for name in OPTIONAL)
            rows = db.execute(
                "SELECT scan, mac, last_seen, transports, le_random, rssi, name, svc16, mfr, svcd,"
                f" {extra} FROM bt_device WHERE last_seen>? ORDER BY last_seen",
                (min(newest, time.time()) - SLACK,)).fetchall()
        found = {}
        for (scan, raw_mac, seen, transports, le_random, rssi, name, svc16, mfr, svcd,
             packets, average) in rows:
            if self.times.get((scan, raw_mac)) == seen:
                continue
            self.times[scan, raw_mac] = seen
            mac = normalize(raw_mac)
            if not mac:
                continue
            transports = transports & 3 if isinstance(transports, int) else 0
            name = name.decode("utf-8", "replace").strip("\0") if isinstance(name, bytes) else ""
            tracker = identify(advert(mfr, svcd, svc16))[0]
            rssi, average = (value if isinstance(value, int) and value < 0 else None
                             for value in (rssi, average))
            old = found.get(mac)        # one address may have a row per scan
            if old:
                transports |= old.transports
                name, tracker = name or old.name, tracker or old.tracker
                rssi = old.rssi if rssi is None else rssi
            # Only LE has random addresses.
            found[mac] = Observation(mac, "ble", "ble", rssi, name, tracker,
                                     bool(le_random) and not transports & 2,
                                     transports=transports, packets=packets, rssi_avg=average)
        return list(found.values())

"""Reads the Pager's Recon database. Opened read-only, never written.

The schema is not officially documented. It was confirmed on a real Pager, but
firmware may change it, so the columns are checked before every use.

pineapd can keep the database locked for as long as it runs. Waiting does not
help then, so the files are read without taking part in locking. Such a read may
catch a write halfway; SQLite usually reports that and it is simply repeated.
"""
import os
import shutil
import sqlite3
import tempfile
import time
from collections import ChainMap
from urllib.parse import quote

from ..mac import is_local, is_unicast, normalize
from ..store import chunks
from . import Observation

BEACON = 8
ATTEMPTS = 3
SLACK = 120         # seconds by which a row may be written late


def band(freq):
    """The band bit (see Observation.bands) of a frequency in MHz, 0 if unknown.
    Channel numbers would not do: 6 GHz reuses those of the other bands."""
    if isinstance(freq, (int, float)):
        for low, high, bit in ((2400, 2500, 1), (4900, 5895, 2), (5925, 7125, 4)):
            if low <= freq <= high:
                return bit
    return 0


def channel(freq):
    """The channel of a frequency in MHz, None if unknown."""
    if not isinstance(freq, int) or not band(freq):
        return None
    if freq in (2484, 5935):        # the two that are off the grid of their band
        return {2484: 14, 5935: 2}[freq]
    return (freq - {1: 2407, 2: 5000, 4: 5950}[band(freq)]) // 5


def security(encryption):
    """Open or the generations of WPA (see Observation.security); None if unknown."""
    if not isinstance(encryption, int):
        return None
    return encryption & 30 or (None if encryption else 0)


def positive(value):
    return value if isinstance(value, int) and value > 0 else None


class ReconError(RuntimeError):
    pass


class ReconSource:
    def __init__(self, path):
        self.path = path
        self.packets = None     # {device hash: packet count}; None before the first poll
        self.aps = {}           # {device hash: network name} for access points
        self.bands = {}         # {device hash: band} of their beacons
        self.radio = {}         # {device hash: (channel, security)} they announce
        self.version = None     # file state at the last successful poll
        self.times = {}         # {table: {device hash: newest time}}

    def _connect(self):
        if not os.path.exists(self.path):
            raise ReconError(f"database not found: {self.path}")
        return self._open(f"file:{quote(self.path)}?mode=ro")

    @staticmethod
    def _open(uri):
        db = sqlite3.connect(uri, uri=True, timeout=0.5)
        db.text_factory = bytes     # SSIDs may hold arbitrary bytes
        return db

    @staticmethod
    def _columns(db, table):
        return {row[1].decode() for row in db.execute(f"PRAGMA table_info({table})")}

    def poll(self):
        """Devices whose activity changed since the previous poll.

        The first poll only establishes a baseline: everything already in the
        database is history and says nothing about what is nearby now.
        """
        version = self._version()       # taken first, so a later write is not missed
        if version and version == self.version:
            return []
        found = self._poll_file()
        self.version = version
        return found

    def _version(self):
        """Identifies the file contents; None if unknown."""
        state = []
        for path in (self.path, self.path + "-wal"):
            try:
                info = os.stat(path)
                state.append((info.st_ino, info.st_size, info.st_mtime_ns))
            except OSError:
                state.append(None)
        return state if state[0] else None

    def _poll_file(self):
        try:
            try:
                return self._read(self._connect())
            except sqlite3.OperationalError as error:
                if "locked" not in str(error):
                    raise
            for attempt in range(ATTEMPTS):
                try:
                    return self._read_locked()
                except (sqlite3.Error, OSError):
                    if attempt == ATTEMPTS - 1:
                        raise
        except (sqlite3.Error, OSError) as error:
            raise ReconError(f"cannot read recon.db: {error}") from error

    def _read(self, db):
        try:
            return self._poll(db)
        finally:
            db.close()

    def _read_locked(self):
        wal = self.path + "-wal"
        if not os.path.exists(wal):
            return self._read(self._open(f"file:{quote(self.path)}?immutable=1"))
        # Recent changes are only in the WAL, which an immutable read ignores.
        with tempfile.TemporaryDirectory(prefix="cyt-recon-") as folder:
            copy = os.path.join(folder, "recon.db")
            # WAL first: replaying it over a newer main file is harmless.
            shutil.copyfile(wal, copy + "-wal")
            shutil.copyfile(self.path, copy)
            return self._read(self._open(f"file:{quote(copy)}"))

    def _poll(self, db):
        device = self._columns(db, "wifi_device")
        ssid = self._columns(db, "ssid")
        missing = ({"hash", "mac"} - device) | ({"wifi_device", "type"} - ssid)
        if missing or not ("packets" in device or "time" in device | ssid):
            raise ReconError("unknown recon.db schema, missing: "
                             + (", ".join(sorted(missing)) or "packets/time"))

        # The tables hold the whole history (tens of thousands of rows), so only
        # recent rows are fetched. Measured on a Pager: every packet count change
        # comes with a new time. Counts are the fallback for a schema without it.
        first = self.packets is None
        packets = {}
        if "time" not in device and "packets" in device:
            packets = dict(db.execute("SELECT hash, packets FROM wifi_device"))
        previous = self.packets or {}
        changed = {key for key, count in packets.items() if previous.get(key) != count}
        times, aps, levels = {}, {}, {}
        if "time" in device:
            since = self._since("wifi_device")
            times["wifi_device"] = dict(db.execute(
                "SELECT hash, time FROM wifi_device WHERE time>?", (since,)))

        wanted = ", ".join(name if name in ssid else "NULL" for name in
                           ("time", "ssid", "signal", "freq", "channel", "encryption"))
        recent = " WHERE time>? ORDER BY time" if "time" in ssid else ""
        newest = {}
        for key, kind, moment, name, rssi, freq, number, encryption in db.execute(
                f"SELECT wifi_device, type, {wanted} FROM ssid{recent}",
                (self._since("ssid"),) if recent else ()):
            newest[key] = moment
            if isinstance(rssi, int) and rssi < 0:
                levels[key] = rssi
            # Networks probed by clients are deliberately not kept: they reveal
            # where a person has been and detection does not need them.
            if kind == BEACON:
                name = name.strip(b"\0") if isinstance(name, bytes) else b""
                aps[key] = name.decode("utf-8", "replace") or aps.get(key) or self.aps.get(key, "")
                if band(freq):
                    self.bands[key] = band(freq)
                self.radio[key] = positive(number) or channel(freq), security(encryption)
        if recent:
            times["ssid"] = newest
        for table, values in times.items():
            old = self.times.get(table, {})
            changed.update(key for key, moment in values.items() if old.get(key) != moment)

        found = [] if first else self._details(db, changed, device, ChainMap(aps, self.aps), levels,
                                               self.bands, self.radio)
        # Saved only after a complete read, and without dropping absent rows: a
        # row missed by one unlocked read must not look like new activity later.
        previous.update(packets)
        self.packets = previous
        self.aps.update(aps)
        for table, values in times.items():
            self.times.setdefault(table, {}).update(values)
        return found

    def _since(self, table):
        """Rows up to this time were already seen. The first poll reads everything."""
        old = self.times.get(table)
        # The wall clock matters after the Pager's clock has been set back.
        return min(max(old.values()), time.time()) - SLACK if old else -1

    @staticmethod
    def _details(db, keys, device_columns, aps, levels, bands, radio):
        signal = "signal" if "signal" in device_columns else "NULL"
        freq = "freq" if "freq" in device_columns else "NULL"
        count = "packets" if "packets" in device_columns else "NULL"
        order = " ORDER BY time" if "time" in device_columns else ""
        found = {}
        for part in chunks(keys):
            marks = ",".join("?" * len(part))
            for key, raw_mac, rssi, mhz, packets in db.execute(
                    f"SELECT hash, mac, {signal}, {freq}, {count} FROM wifi_device"
                    f" WHERE hash IN ({marks}){order}", part):
                mac = normalize(raw_mac)
                if not mac or not is_unicast(mac):
                    continue
                # Also covers clients that never sent an SSID.
                if not (isinstance(rssi, int) and rssi < 0):
                    rssi = levels.get(key)
                old = found.get(mac)        # one address may have a row per scan
                ap = key in aps or bool(old and old.role == "ap")
                number, protection = radio.get(key, (None, None))
                if ap and old:
                    number = number or old.channel
                    protection = old.security if protection is None else protection
                found[mac] = Observation(
                    mac, "wifi", "ap" if ap else "client",
                    rssi if rssi is not None else old and old.rssi,
                    aps.get(key) or (old.name if old else ""),
                    randomized=not ap and is_local(mac),
                    bands=(bands.get(key) or band(mhz)) | (old.bands if old else 0) if ap else 0,
                    # A client announces no channel: the one it was heard on.
                    channel=number or channel(mhz), security=protection if ap else None,
                    packets=positive(packets) or (old.packets if old else None))
        return list(found.values())

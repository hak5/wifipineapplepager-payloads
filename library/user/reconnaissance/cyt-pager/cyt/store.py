"""CYT's own SQLite database."""
import fcntl
import json
import os
import secrets
import sqlite3
import time

BUCKET = 300          # sightings are merged into 5-minute rows to spare the eMMC
UNKNOWN_PLACE = 0     # heard while the location was unclear; never counted as a place

SCHEMA = """
CREATE TABLE IF NOT EXISTS device (
    id INTEGER PRIMARY KEY,
    mac TEXT NOT NULL, kind TEXT NOT NULL, role TEXT NOT NULL,
    vendor TEXT NOT NULL DEFAULT '', name TEXT NOT NULL DEFAULT '',
    tracker TEXT NOT NULL DEFAULT '', randomized INTEGER NOT NULL DEFAULT 0,
    first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    level TEXT NOT NULL DEFAULT 'observed', reason TEXT NOT NULL DEFAULT '',
    bands INTEGER NOT NULL DEFAULT 0,       -- see Observation.bands
    transports INTEGER NOT NULL DEFAULT 0,  -- see Observation.transports
    -- of the last time it was heard, for display only; NULL = unknown
    channel INTEGER, security INTEGER, packets INTEGER, rssi_avg INTEGER,
    clients INTEGER, clients_seen INTEGER,
    UNIQUE (mac, kind)
);
CREATE INDEX IF NOT EXISTS device_last ON device (last_seen);
CREATE TABLE IF NOT EXISTS place (
    id INTEGER PRIMARY KEY, lat REAL, lon REAL,
    aps TEXT NOT NULL DEFAULT '', created INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    -- set by the user; pin_lat/pin_lon are for reference and never used for detection
    name TEXT NOT NULL DEFAULT '', address TEXT NOT NULL DEFAULT '', pin_lat REAL, pin_lon REAL
);
CREATE TABLE IF NOT EXISTS sighting (
    device_id INTEGER NOT NULL, place_id INTEGER NOT NULL, bucket INTEGER NOT NULL,
    first_ts INTEGER NOT NULL, last_ts INTEGER NOT NULL,
    hits INTEGER NOT NULL DEFAULT 1, rssi INTEGER,
    bins INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (device_id, place_id, bucket)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS sighting_ts ON sighting (last_ts);
CREATE TABLE IF NOT EXISTS alert (
    id INTEGER PRIMARY KEY, ts INTEGER NOT NULL, device_id INTEGER NOT NULL,
    level TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS alert_device ON alert (device_id, ts);
CREATE TABLE IF NOT EXISTS known (
    mac TEXT PRIMARY KEY, note TEXT NOT NULL DEFAULT '', added INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS dismissed (mac TEXT PRIMARY KEY, until INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


# Columns added since the first version.
ADDED = [
    # which minutes of the 5-minute row the device was heard in, one bit each
    ("sighting", "bins", "INTEGER NOT NULL DEFAULT 0"),     # 0.2.0
    ("place", "name", "TEXT NOT NULL DEFAULT ''"),          # 0.3.1
    ("place", "address", "TEXT NOT NULL DEFAULT ''"),       # 0.3.2
    ("place", "pin_lat", "REAL"), ("place", "pin_lon", "REAL"),
    ("device", "bands", "INTEGER NOT NULL DEFAULT 0"),      # 0.4.8
    ("device", "transports", "INTEGER NOT NULL DEFAULT 0"), # 0.4.24
    *(("device", name, "INTEGER") for name in ("channel", "security", "packets", "rssi_avg")),    # 0.4.25
    ("device", "clients", "INTEGER"), ("device", "clients_seen", "INTEGER"),    # 0.4.31
]
OLD_LEVELS = "level IN ('high', 'suspicious')"

CHANGES = {
    "devices": ("SELECT * FROM device WHERE ({key}) > ({marks}) AND last_seen <= ?"
                " ORDER BY {key} LIMIT ?", "last_seen, id"),
    "places": ("SELECT id, lat, lon, created, last_seen, length(aps) - length(replace(aps, ' ', ''))"
               " + (aps <> '') AS ap_count, aps FROM place WHERE ({key}) > ({marks}) ORDER BY {key}"
               " LIMIT ?", "last_seen, id"),
    "sightings": ("SELECT * FROM sighting WHERE ({key}) > ({marks}) ORDER BY {key} LIMIT ?",
                  "last_ts, device_id, place_id, bucket"),
    "alerts": ("SELECT * FROM alert WHERE ({key}) > ({marks}) ORDER BY {key} LIMIT ?", "id"),
}


def chunks(items, size=400):
    items = list(items)
    for start in range(0, len(items), size):
        yield items[start:start + size]


class StoreBusy(Exception):
    """The database is being replaced, or someone uses it while it should be."""


class Guard:
    """Shared by everyone who has the database open; exclusive while repair.py replaces
    the file, so that nobody goes on using the old one."""

    def __init__(self, path, exclusive=False, wait=5):
        # A file of its own. Closing any handle of the database would drop the locks
        # SQLite holds on it in this process (sqlite.org/howtocorrupt.html, 2.2).
        self.handle = os.open(path + ".lock", os.O_CREAT | os.O_RDWR, 0o600)
        kind = fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH
        until = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(self.handle, kind | fcntl.LOCK_NB)
                return
            except BlockingIOError:
                if time.monotonic() >= until:
                    self.close()
                    raise StoreBusy("the database is in use" if exclusive else
                                    "the database is being replaced") from None
            time.sleep(0.05)

    def close(self):
        if self.handle is not None:
            os.close(self.handle)
            self.handle = None


def sync_file(path):
    handle = os.open(path, os.O_RDONLY)
    try:
        os.fsync(handle)
    finally:
        os.close(handle)


def finish_replacement(path):
    """Put a finished new database (see repair.py) in place of the damaged one. Its -wal
    file goes first, because it would spoil the new one. Needs the exclusive Guard.
    After a power loss in here, whoever opens the database next does this again."""
    for suffix in ("-wal", "-shm"):
        try:
            os.unlink(path + suffix)
        except FileNotFoundError:
            pass
    folder = os.path.dirname(os.path.abspath(path))
    sync_file(folder)
    os.replace(path + ".ready", path)
    sync_file(folder)


class Store:
    def __init__(self, path, readonly=False, guarded=True):
        self.path, self.db = path, None
        if not readonly:
            os.makedirs(os.path.dirname(os.path.abspath(path)), mode=0o700, exist_ok=True)
        if guarded and os.path.exists(path + ".ready"):
            exclusive = Guard(path, exclusive=True)
            try:
                if os.path.exists(path + ".ready"):     # unless done while waiting
                    finish_replacement(path)
            finally:
                exclusive.close()
        self.guard = Guard(path) if guarded else None
        try:
            self._open(path, readonly)
        except BaseException:
            self.close()
            raise

    def _open(self, path, readonly):
        if readonly:
            self.db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
        else:
            try:
                os.mknod(path, 0o600)       # unlike open(), leaves no handle to close (see Guard)
            except FileExistsError:
                pass
            self.db = sqlite3.connect(path, timeout=5)
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=NORMAL")
            self.db.executescript(SCHEMA)
            self._upgrade()
        self.db.row_factory = sqlite3.Row

    def _columns(self, table):
        return {row[1] for row in self.db.execute(f"PRAGMA table_info({table})")}

    def _missing(self):
        return [(table, name, kind) for table, name, kind in ADDED if name not in self._columns(table)]

    def _outdated(self):
        return bool(self._missing()) \
            or not self.db.execute("SELECT 1 FROM meta WHERE key='db_id'").fetchone() \
            or any(self.db.execute(f"SELECT 1 FROM {table} WHERE {OLD_LEVELS} LIMIT 1").fetchone()
                   for table in ("device", "alert"))

    def _upgrade(self):
        """Bring an older database up to date, keeping its history. The API opens the
        database for every request, so one that is up to date is only read: a write
        would have to wait for detection, and fail if that takes long."""
        if not self._outdated():
            return
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            # Looked up again: another process may have done it in the meantime.
            for table, name, kind in self._missing():
                self.db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            # Levels of the first prototype. Checked on every open, because rows with
            # them were also written after the bins column existed.
            for table in ("device", "alert"):
                self.db.execute(f"UPDATE {table} SET level=CASE level WHEN 'high'"
                                " THEN 'recurring_across_locations' ELSE 'recurring' END"
                                f" WHERE {OLD_LEVELS}")
            # Lets the laptop tell this database from one created after a reset.
            self.db.execute("INSERT OR IGNORE INTO meta (key, value) VALUES ('db_id', ?)",
                            (secrets.token_hex(16),))

    def close(self):
        if self.db is not None:
            self.db.close()
        if self.guard is not None:
            self.guard.close()

    def rows(self, sql, args=()):
        return self.db.execute(sql, args).fetchall()

    # -- observations -------------------------------------------------------

    def record(self, observations, place_id, now, vendor=lambda mac: ""):
        """Store one tick in a single transaction; returns {device_id: observation}."""
        now = int(now)
        bucket = now // BUCKET
        seen = {}
        with self.db:
            for obs in observations:
                shown = (obs.channel, obs.security, obs.packets, obs.rssi_avg, obs.clients,
                         obs.clients_seen)
                row = self.db.execute("SELECT id FROM device WHERE mac=? AND kind=?",
                                      (obs.mac, obs.kind)).fetchone()
                if row:
                    device_id = row["id"]
                    self.db.execute(
                        "UPDATE device SET last_seen=max(last_seen, ?),"
                        " role=CASE WHEN role='ap' THEN role ELSE ? END,"
                        " name=CASE WHEN ?='' THEN name ELSE ? END,"
                        " tracker=CASE WHEN ?='' THEN tracker ELSE ? END, bands=bands | ?,"
                        " transports=transports | ?, channel=coalesce(?, channel),"
                        " security=coalesce(?, security), packets=coalesce(?, packets),"
                        " rssi_avg=coalesce(?, rssi_avg), clients=coalesce(?, clients),"
                        " clients_seen=coalesce(?, clients_seen)"
                        " WHERE id=?",
                        (now, obs.role, obs.name, obs.name, obs.tracker, obs.tracker, obs.bands,
                         obs.transports, *shown, device_id))
                else:
                    device_id = self.db.execute(
                        "INSERT INTO device (mac, kind, role, vendor, name, tracker, randomized,"
                        " first_seen, last_seen, bands, transports, channel, security,"
                        " packets, rssi_avg, clients, clients_seen)"
                        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (obs.mac, obs.kind, obs.role,
                         "" if obs.randomized else vendor(obs.mac),
                         obs.name, obs.tracker, int(obs.randomized), now, now,
                         obs.bands, obs.transports, *shown)).lastrowid
                self.db.execute(
                    "INSERT INTO sighting (device_id, place_id, bucket, first_ts, last_ts, rssi,"
                    " bins) VALUES (?,?,?,?,?,?,?) ON CONFLICT (device_id, place_id, bucket) DO UPDATE SET"
                    " last_ts=max(last_ts, excluded.last_ts), hits=hits+1,"
                    " bins=bins | excluded.bins,"
                    " rssi=max(coalesce(rssi, -999), coalesce(excluded.rssi, -999))",
                    (device_id, place_id or UNKNOWN_PLACE, bucket, now, now, obs.rssi,
                     1 << now % BUCKET // 60))
                seen[device_id] = obs
        return seen

    def history(self, device_ids, since, until):
        """Sightings per device, joined with place coordinates."""
        result = {device_id: [] for device_id in device_ids}
        for part in chunks(result):
            marks = ",".join("?" * len(part))
            for row in self.db.execute(
                    "SELECT s.*, p.lat, p.lon FROM sighting s LEFT JOIN place p ON p.id=s.place_id"
                    f" WHERE s.device_id IN ({marks}) AND s.last_ts>=? AND s.last_ts<=?"
                    " ORDER BY s.first_ts", (*part, int(since), int(until))):
                result[row["device_id"]].append(row)
        return result

    def mobile_aps(self, since, places=3):
        """Access points that travel with the user, e.g. a hotspot in the car."""
        return {row["mac"] for row in self.db.execute(
            "SELECT d.mac FROM device d JOIN sighting s ON s.device_id=d.id"
            " WHERE d.role='ap' AND s.place_id<>0 AND s.last_ts>=?"
            " GROUP BY d.id HAVING count(DISTINCT s.place_id)>=?", (int(since), places))}

    def set_levels(self, verdicts):
        with self.db:
            self.db.executemany("UPDATE device SET level=?, reason=? WHERE id=?",
                                [(v.level, v.reason, device_id) for device_id, v in verdicts.items()])

    # -- places -------------------------------------------------------------

    def add_place(self, now, lat=None, lon=None, aps=()):
        with self.db:
            return self.db.execute(
                "INSERT INTO place (lat, lon, aps, created, last_seen) VALUES (?,?,?,?,?)",
                (lat, lon, " ".join(sorted(aps)), int(now), int(now))).lastrowid

    def update_place(self, place):
        with self.db:
            self.db.execute("UPDATE place SET lat=?, lon=?, aps=?, last_seen=? WHERE id=?",
                            (place.lat, place.lon, " ".join(sorted(place.aps)),
                             int(place.last_seen), place.id))

    def label_place(self, place_id, name, address="", pin=None):
        """The user's name (empty shows the number), address and map pin of a place."""
        lat, lon = pin if pin else (None, None)
        with self.db:
            return self.db.execute("UPDATE place SET name=?, address=?, pin_lat=?, pin_lon=?"
                                   " WHERE id=?", (name, address, lat, lon, place_id)).rowcount > 0

    def place_names(self):
        return {row["id"]: row["name"] for row in self.place_labels()}

    def place_labels(self):
        columns = self._columns("place")             # a read-only old database may lack some
        wanted = [name for name in ("name", "address", "pin_lat", "pin_lon") if name in columns]
        if not wanted:
            return []
        return [dict(row) for row in self.db.execute(
            f"SELECT id, {', '.join(wanted)} FROM place ORDER BY id")]

    # -- alerts and known devices -------------------------------------------

    def last_alert(self, device_id):
        return self.db.execute("SELECT * FROM alert WHERE device_id=? ORDER BY ts DESC, id DESC"
                               " LIMIT 1", (device_id,)).fetchone()

    def add_alert(self, device_id, level, reason, now):
        with self.db:
            self.db.execute("INSERT INTO alert (ts, device_id, level, reason) VALUES (?,?,?,?)",
                            (int(now), device_id, level, reason))

    def known(self):
        return {row["mac"] for row in self.db.execute("SELECT mac FROM known")}

    def add_known(self, macs, note, now):
        with self.db:
            self.db.executemany("INSERT INTO known (mac, note, added) VALUES (?,?,?)"
                                " ON CONFLICT (mac) DO UPDATE SET note=excluded.note",
                                [(mac, note, int(now)) for mac in macs])

    def remove_known(self, mac):
        with self.db:
            return self.db.execute("DELETE FROM known WHERE mac=?", (mac,)).rowcount > 0

    def dismissed(self, now):
        return {row["mac"] for row in
                self.db.execute("SELECT mac FROM dismissed WHERE until>?", (int(now),))}

    def dismiss(self, mac, until):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO dismissed (mac, until) VALUES (?,?)",
                            (mac, int(until)))

    def to_review(self, since, now, limit):
        """Devices with a recent alert the user has not dealt with yet, newest first."""
        return self.rows(
            "SELECT d.* FROM device d JOIN alert a ON a.device_id=d.id WHERE a.ts>=?"
            " AND d.mac NOT IN (SELECT mac FROM known)"
            " AND d.mac NOT IN (SELECT mac FROM dismissed WHERE until>?)"
            " GROUP BY d.id ORDER BY max(a.ts) DESC LIMIT ?", (int(since), int(now), limit))

    def undismiss(self, mac):
        with self.db:
            return self.db.execute("DELETE FROM dismissed WHERE mac=?", (mac,)).rowcount > 0

    def db_id(self):
        row = self.db.execute("SELECT value FROM meta WHERE key='db_id'").fetchone()
        return row["value"] if row else None

    def repaired(self):
        """What repair.py kept when it made this database, or None."""
        row = self.db.execute("SELECT value FROM meta WHERE key='repaired'").fetchone()
        try:
            return json.loads(row["value"]) if row else None
        except ValueError:
            return None

    def known_rows(self):
        return [dict(row) for row in self.rows("SELECT mac, note, added FROM known ORDER BY mac")]

    def dismissed_rows(self, now):
        return [dict(row) for row in self.rows("SELECT mac, until FROM dismissed WHERE until>?"
                                               " ORDER BY mac", (int(now),))]

    def changes(self, table, after, limit, settled=None):
        """Rows changed since a cursor, oldest change first, for incremental copies.

        Rows are ordered by their change time plus key, so a row updated while
        a copy is in progress moves behind the cursor and is returned later.
        A cycle stores a device's last_seen first and its level just after, with
        the same time, so devices are returned only up to `settled`: the time of
        the last finished cycle. Assumes the clock does not go backwards.
        """
        sql, key = CHANGES[table]
        marks = ",".join("?" * len(after))
        bound = (2 ** 62 if settled is None else int(settled),) if table == "devices" else ()
        rows = []
        for row in self.db.execute(sql.format(key=key, marks=marks), (*after, *bound, limit)):
            item = dict(row)
            item["cursor"] = [item[name] for name in key.split(", ")]
            rows.append(item)
        return rows

    def learnable(self, since):
        """Recently heard fixed addresses. Random ones would be useless to remember."""
        return [row["mac"] for row in self.db.execute(
            "SELECT DISTINCT mac FROM device WHERE last_seen>=? AND randomized=0 AND tracker=''",
            (int(since),))]

    def prune(self, now, days, max_sightings):
        cutoff = int(now - days * 86400)
        with self.db:
            self.db.execute("DELETE FROM sighting WHERE last_ts<?", (cutoff,))
            extra = self.db.execute("SELECT count(*) FROM sighting").fetchone()[0] - max_sightings
            if extra > 0:
                edge = self.db.execute("SELECT last_ts FROM sighting ORDER BY last_ts"
                                       " LIMIT 1 OFFSET ?", (extra - 1,)).fetchone()[0]
                self.db.execute("DELETE FROM sighting WHERE last_ts<=?", (edge,))
            self.db.execute("DELETE FROM alert WHERE ts<?", (cutoff,))
            self.db.execute("DELETE FROM dismissed WHERE until<?", (int(now),))
            self.db.execute("DELETE FROM place WHERE last_seen<?", (cutoff,))
            self.db.execute("DELETE FROM device WHERE last_seen<? AND id NOT IN"
                            " (SELECT device_id FROM alert)", (cutoff,))

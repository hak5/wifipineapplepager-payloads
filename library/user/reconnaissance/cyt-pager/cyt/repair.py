"""Replaces a damaged database and keeps what the user has put into it.

Only detection does this. Everyone else who finds damage leaves a note for it (report).
The history is not copied: the laptop has its own copy, and rows from a damaged file
could raise false alerts.
"""
import glob
import json
import logging
import math
import os
import sqlite3
import time

from . import mac as macs
from .store import Guard, Store, StoreBusy, finish_replacement, sync_file

log = logging.getLogger(__name__)
CORRUPT, NOTADB = 11, 26            # SQLite's result codes
ONCE_IN = 3600                      # seconds between two replacements
KEEP_COPIES = 3
STAMP = "%Y%m%d-%H%M%S"
NOTE = "damage-reported"


class NotReplaced(Exception):
    """The database is damaged and stays so for now; the text says why."""


class InUse(NotReplaced):
    """Someone has the database open, which does not last."""


def is_damage(error):
    """Whether SQLite says that the file itself is broken. A locked database, a full
    disk or a read error is not damage: replacing the file would only lose data."""
    return isinstance(error, sqlite3.Error) \
        and (getattr(error, "sqlite_errorcode", None) or 0) & 0xFF in (CORRUPT, NOTADB)


# -- a note from the API or a command to detection ------------------------------

def report(runtime_dir):
    try:
        with open(os.path.join(runtime_dir, NOTE), "w", encoding="ascii"):
            pass
    except OSError as error:
        log.error("Cannot report the damaged database: %s", error)


def reported(runtime_dir):
    """True once after each report."""
    try:
        os.unlink(os.path.join(runtime_dir, NOTE))
        return True
    except OSError:
        return False


# -- damaged copies ---------------------------------------------------------------

def _copies(path):
    """(time, path) of the damaged databases that were put aside, oldest first."""
    found = []
    for name in glob.glob(glob.escape(path) + ".damaged-*"):
        try:
            found.append((time.mktime(time.strptime(name.rsplit(".damaged-", 1)[1], STAMP)), name))
        except ValueError:
            continue        # its -wal file
    return sorted(found)


def _delete_copy(name):
    for suffix in ("-wal", "-shm", ""):
        try:
            os.unlink(name + suffix)
        except FileNotFoundError:
            pass


def remove_old(path, now, days):
    """The copies hold a movement history too, so they are not kept longer than it."""
    copies = _copies(path)
    for index, (made, name) in enumerate(copies):
        if made < now - days * 86400 or index < len(copies) - KEEP_COPIES:
            _delete_copy(name)


def _replaced_at(path):
    """When the database was last replaced. A copy that is still the database itself
    is from a replacement that a power loss interrupted, which does not count."""
    done = [made for made, name in _copies(path) if not os.path.samefile(name, path)]
    return done[-1] if done else None


# -- reading what is left -----------------------------------------------------------

def _is_int(value):
    return isinstance(value, int) and 0 <= value < 2 ** 62


def _is_text(value, longest=1000):
    return isinstance(value, str) and len(value) <= longest


def _is_mac(value):
    return isinstance(value, str) and macs.normalize(value) == value


def _is_position(lat, lon):
    if lat is None and lon is None:
        return True
    return all(isinstance(part, (int, float)) and math.isfinite(part) and abs(part) <= most
               for part, most in ((lat, 90), (lon, 180)))


def _good_place(row):
    return (_is_int(row["id"]) and row["id"] > 0 and _is_position(row["lat"], row["lon"])
            and _is_text(row["aps"], 100000) and all(map(_is_mac, row["aps"].split()))
            and _is_int(row["created"]) and _is_int(row["last_seen"])
            and _is_text(row["name"]) and _is_text(row["address"])
            and _is_position(row["pin_lat"], row["pin_lon"]))


# table: (key, columns with what an older database without them means, check of a row)
KEPT = {
    "known": ("mac", {"mac": None, "note": "", "added": None},
              lambda row: _is_mac(row["mac"]) and _is_text(row["note"]) and _is_int(row["added"])),
    "dismissed": ("mac", {"mac": None, "until": None},
                  lambda row: _is_mac(row["mac"]) and _is_int(row["until"])),
    "place": ("id", {"id": None, "lat": None, "lon": None, "aps": "", "created": None,
                     "last_seen": None, "name": "", "address": "", "pin_lat": None,
                     "pin_lon": None}, _good_place),
}


def _read(db, table, now):
    """({key: row}, whether that is all of them). Reads from both ends, so one broken
    page costs only the rows on it."""
    key, columns, good = KEPT[table]
    rows, complete = {}, True
    try:
        present = {row[1] for row in db.execute(f"PRAGMA table_info({table})")}
    except sqlite3.Error:
        present = set()
    names = [name for name in columns if name in present]
    if key not in names:
        return rows, False
    for order in ("ASC", "DESC"):
        try:
            for values in db.execute(f"SELECT {', '.join(names)} FROM {table} NOT INDEXED"
                                     f" ORDER BY rowid {order}"):
                row = {**columns, **dict(zip(names, values))}
                if good(row):
                    rows.setdefault(row[key], row)
                else:
                    complete = False
            break
        except sqlite3.Error:
            complete = False
    if table == "known" and not complete:
        # The index holds the addresses once more. Without the notes, but silent.
        try:
            for value, in db.execute("SELECT mac FROM known INDEXED BY sqlite_autoindex_known_1"
                                     " ORDER BY mac"):
                if _is_mac(value):
                    rows.setdefault(value, {"mac": value, "note": "", "added": int(now)})
        except sqlite3.Error:
            pass
    return rows, complete


def _salvage(path, now):
    try:
        db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    except sqlite3.Error:
        return {table: ({}, False) for table in KEPT}
    try:
        db.text_factory = lambda raw: raw.decode("utf-8", "replace")
        return {table: _read(db, table, now) for table in KEPT}
    finally:
        db.close()


# -- replacing ----------------------------------------------------------------------

def _healthy(path):
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    try:
        return db.execute("PRAGMA integrity_check(1)").fetchone()[0] == "ok"
    except sqlite3.Error as error:
        if is_damage(error):
            return False
        raise
    finally:
        db.close()


def _build(path, kept, now):
    """A new database at path with the rows that were kept; what the user is told."""
    result = {"time": int(now), "known": len(kept["known"][0]), "places": len(kept["place"][0]),
              "complete": all(complete for _, complete in kept.values())}
    store = Store(path, guarded=False)
    try:
        with store.db:
            for table, (rows, _) in kept.items():
                names = list(KEPT[table][1])
                store.db.executemany(
                    f"INSERT INTO {table} ({', '.join(names)}) VALUES ({','.join('?' * len(names))})",
                    [[row[name] for name in names] for row in rows.values()])
            store.db.execute("INSERT INTO meta (key, value) VALUES ('repaired', ?)",
                             (json.dumps(result),))
    finally:
        store.close()           # the last connection: moves everything out of the -wal file
    if os.path.exists(path + "-wal"):
        raise NotReplaced("the new database could not be finished")
    sync_file(path)
    return result


def _switch(path, new, now):
    """Safe to interrupt after every step. Until the new database is called .ready,
    the damaged one is as it was; from then on, the next one to open it finishes this."""
    for _, name in _copies(path):
        if os.path.samefile(name, path):        # from an interrupted replacement
            _delete_copy(name)
    aside = f"{path}.damaged-{time.strftime(STAMP, time.localtime(now))}"
    _delete_copy(aside)
    os.link(path, aside)
    if os.path.exists(path + "-wal"):
        os.link(path + "-wal", aside + "-wal")
    os.replace(new, path + ".ready")
    finish_replacement(path)


def replace(path, now, wait=30):
    """Replace the database if it is damaged. Returns what was kept, or None if the
    database is fine. The caller must have closed its own Store."""
    try:
        guard = Guard(path, exclusive=True, wait=wait)
    except StoreBusy:
        raise InUse("the database is in use") from None
    new = path + ".new"
    try:
        if os.path.exists(path + ".ready"):
            finish_replacement(path)
        if _healthy(path):
            return None
        last = _replaced_at(path)
        if last is not None and abs(now - last) < ONCE_IN:
            raise NotReplaced("it was already replaced less than an hour ago")
        _delete_copy(new)       # from an interrupted replacement
        result = _build(new, _salvage(path, now), now)
        _switch(path, new, now)
        log.error("The database was damaged and was replaced. Kept: %d known devices, %d places%s",
                  result["known"], result["places"],
                  "" if result["complete"] else "; not everything could be read")
        return result
    except (OSError, sqlite3.Error) as error:
        raise NotReplaced(str(error)) from error
    finally:
        try:
            _delete_copy(new)
        except OSError:
            pass
        guard.close()

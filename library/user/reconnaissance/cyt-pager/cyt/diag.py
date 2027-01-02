"""Figures for troubleshooting. Prints no addresses, names or coordinates."""
import os
import time

from .gps_source import gps_source
from .location import overlap
from .sources.recon import BEACON, ReconError, ReconSource, band
from .store import Store


def _cpu(pid):
    """Average CPU share of a process since it started."""
    with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as handle:
        fields = handle.read().rsplit(")", 1)[1].split()
    with open("/proc/uptime", encoding="ascii") as handle:
        uptime = float(handle.read().split()[0])
    tick = os.sysconf("SC_CLK_TCK")
    used = (int(fields[11]) + int(fields[12])) / tick
    age = uptime - int(fields[19]) / tick
    return f"{used:.0f} s CPU in {age:.0f} s ({100 * used / max(age, 1):.0f} %)"


class _Snapshot(ReconSource):
    """Reads the tables that show how Recon updates its rows."""

    def _poll(self, db):
        return {table: {row[0]: row[1:] for row in db.execute(f"SELECT {columns} FROM {table}")}
                for table, columns in (("wifi_device", "hash, time, packets"),
                                       ("ssid", "hash, time"))}


def recon_updates(path, seconds):
    source = _Snapshot(path)
    before, started = source._poll_file(), time.time()
    time.sleep(seconds)
    after, now = source._poll_file(), time.time()
    for table in before:
        old, new = before[table], after[table]
        times = [row[0] for row in new.values() if isinstance(row[0], int)]
        both = [(old[key], new[key]) for key in new if key in old]
        print(f"{table}: rows {len(new)}, new {len(new.keys() - old.keys())},"
              f" gone {len(old.keys() - new.keys())},"
              f" new time {sum(a[0] != b[0] for a, b in both)}")
        if table == "wifi_device":
            moved = [(a, b) for a, b in both if a[1] != b[1]]
            print(f"  new packets {len(moved)},"
                  f" of those without a new time {sum(a[0] == b[0] for a, b in moved)}")
        if times:
            print(f"  newest time {now - max(times):.0f} s ago")
    print(f"  interval {now - started:.0f} s")


class _Bands(ReconSource):
    """Frequencies of the access points, as Recon stores them."""

    def _poll(self, db):
        own = "s.freq" if "freq" in self._columns(db, "ssid") else "NULL"
        joined = "d.freq" if "freq" in self._columns(db, "wifi_device") else "NULL"
        return db.execute(f"SELECT {own}, {joined} FROM ssid s LEFT JOIN wifi_device d"
                          " ON d.hash=s.wifi_device WHERE s.type=?", (BEACON,)).fetchall()


def ap_bands(path):
    counts, unknown = {0: 0, 1: 0, 2: 0, 4: 0}, []
    for own, joined in _Bands(path)._poll_file():
        found = band(own) or band(joined)
        counts[found] += 1
        if not found:
            unknown += [value for value in (own, joined) if isinstance(value, (int, float))]
    print(f"access point bands: 2.4 GHz {counts[1]}, 5 GHz {counts[2]}, 6 GHz {counts[4]},"
          f" unknown {counts[0]}")
    if unknown:
        print(f"  unknown frequencies from {min(unknown)} to {max(unknown)}")


def gps():
    try:
        source = gps_source()
    except Exception as error:
        source = None
        print(f"GPS source check failed: {type(error).__name__}")
    if not source:
        print("GPS source: unknown")
    elif source["kind"] == "device":
        print("GPS source: receiver on a serial port")
    elif "link" not in source:
        print(f"GPS source: {source['name']}")
    else:
        link = {"wired": "phone on the USB-C cable", "wireless": "phone on Wi-Fi"}
        print(f"GPS source: {source['name']}, " + link.get(source["link"], "phone connection unknown"))


def places(store):
    rows = store.rows("SELECT * FROM place ORDER BY id")
    now = time.time()
    sets = {row["id"]: set(row["aps"].split()) for row in rows}
    for row in rows:
        latest = store.rows("SELECT DISTINCT d.mac FROM sighting s JOIN device d ON d.id=s.device_id"
                            " WHERE s.place_id=? AND d.role='ap' AND s.last_ts>=?",
                            (row["id"], row["last_seen"] - 300))
        shares = " ".join(f"{other}:{overlap(sets[row['id']], aps):.2f}"
                          for other, aps in sets.items() if other != row["id"])
        print(f"place {row['id']}: APs {len(sets[row['id']])}, last 5 min {len(latest)},"
              f" created {(now - row['created']) / 60:.0f} min ago,"
              f" last seen {(now - row['last_seen']) / 60:.0f} min ago, overlap [{shares}]")
    print("devices by level: " + ", ".join(
        f"{row['level']} {row['n']}" for row in store.rows(
            "SELECT level, count(*) AS n FROM device GROUP BY level")))
    print(f"alerts: {store.rows('SELECT count(*) AS n FROM alert')[0]['n']}")


def report(cfg, pid, seconds=60):
    paths = cfg["paths"]
    if pid:
        print("detection: " + _cpu(pid))
    if os.path.exists(paths["database"]):
        store = Store(paths["database"], readonly=True)
        places(store)
        store.close()
    gps()
    from .netif import Interfaces
    if cfg["api"]["direct"]:
        print("direct API: on in config")
    else:
        print('direct API: off; turn on with "api": {"direct": true} in /root/cyt/config.json')
    for line in Interfaces().report(cfg["api"]["direct_interfaces"]):
        print(line)
    try:
        ap_bands(paths["recon_db"])
        recon_updates(paths["recon_db"], seconds)
    except ReconError as error:
        print(error)
        return 1
    return 0

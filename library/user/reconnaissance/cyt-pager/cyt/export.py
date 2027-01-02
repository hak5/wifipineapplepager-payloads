"""CSV and JSON export, written by the CLI to the loot folder."""
import csv
import datetime
import io
import json
import os

KINDS = ("alerts", "devices", "sightings")
QUERIES = {
    "alerts": "SELECT a.ts AS time, a.level, a.reason, d.mac, d.kind, d.role, d.vendor, d.name,"
              " d.tracker FROM alert a JOIN device d ON d.id=a.device_id WHERE a.ts>=?"
              " ORDER BY a.ts DESC",
    "devices": "SELECT mac, kind, role, vendor, name, tracker, randomized, transports,"
               " channel, security, packets, rssi_avg, clients, clients_seen,"
               " level, reason, first_seen, last_seen FROM device WHERE last_seen>=? ORDER BY last_seen DESC",
    "sightings": "SELECT s.first_ts, s.last_ts, d.mac, d.kind, s.place_id, s.hits, s.rssi,"
                 " p.lat, p.lon FROM sighting s JOIN device d ON d.id=s.device_id"
                 " LEFT JOIN place p ON p.id=s.place_id WHERE s.last_ts>=? ORDER BY s.last_ts DESC",
}
TIMES = ("time", "first_seen", "last_seen", "first_ts", "last_ts")


def stamp(ts):
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat(timespec="seconds")


def fetch(store, kind, since, coordinates=False):
    result = []
    for row in store.rows(QUERIES[kind], (int(since),)):
        item = dict(row)
        if not coordinates:
            item.pop("lat", None)
            item.pop("lon", None)
        for key in TIMES:
            if key in item:
                item[key] = stamp(item[key])
        result.append(item)
    return result


def _cell(value):
    """Names come from the air; stop spreadsheets from running them as formulas."""
    if isinstance(value, str) and value.lstrip()[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def to_csv(rows):
    out = io.StringIO()
    if rows:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows({key: _cell(value) for key, value in row.items()} for row in rows)
    return out.getvalue()


def to_json(rows):
    return json.dumps(rows, ensure_ascii=False, indent=1)


def render(store, kind, fmt, since, coordinates=False):
    rows = fetch(store, kind, since, coordinates)
    return to_csv(rows) if fmt == "csv" else to_json(rows)


def filename(kind, fmt, now):
    return f"cyt_{kind}_{datetime.datetime.fromtimestamp(now):%Y%m%d_%H%M%S}.{fmt}"


def write_all(store, folder, since, now, coordinates=False):
    os.makedirs(folder, mode=0o700, exist_ok=True)
    paths = []
    for kind in KINDS:
        for fmt in ("csv", "json"):
            path = os.path.join(folder, filename(kind, fmt, now))
            with open(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w",
                      encoding="utf-8", newline="") as handle:
                handle.write(render(store, kind, fmt, since, coordinates))
            paths.append(path)
    return paths

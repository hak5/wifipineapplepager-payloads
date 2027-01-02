"""Decides which place the user is at: by GPS, otherwise by surrounding APs.

Returning "unknown" is deliberate. Crediting devices to the wrong place would
make everything nearby look as if it had followed the user.
"""
import json
import logging
import math
import os
import subprocess
import threading
import time

from .gps_source import gps_source

log = logging.getLogger(__name__)

READ_SECONDS = 3        # between GPS reads while there is a fix
SLOW_READ_SECONDS = 30  # and once there has been none for SLOW_AFTER seconds
SLOW_AFTER = 60
FIX_MAX_AGE = 15        # a fix is held this long over gaps in the reads
SOURCE_SECONDS = 30     # between checks of where the position comes from
STALE_SECONDS = 600     # a live receiver jitters; identical reads mean a dead fix
# These withdraw an old position themselves. A phone that lies still may send the
# same coordinates for hours, so identical reads say nothing about them.
SELF_EXPIRING = {"georelay"}
CONFIRM_TICKS = 2       # consecutive ticks needed before declaring a new place
LEARN_TICKS = 10        # how long a new place keeps collecting access points


def distance_m(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
    return 12742000 * math.asin(min(1.0, math.sqrt(a)))


def overlap(a, b):
    """Shared share of the smaller set; robust when channel hopping misses APs."""
    shared = len(a & b)
    return shared / min(len(a), len(b)) if shared >= 2 else 0.0


def parse_fix(text):
    try:
        lat, lon = (float(value) for value in text.split()[:2])
    except ValueError:
        return None
    if not (math.isfinite(lat) and math.isfinite(lon)):
        return None
    if abs(lat) > 90 or abs(lon) > 180 or (abs(lat) < 1e-4 and abs(lon) < 1e-4):
        return None
    return lat, lon


class Gps:
    """Reads GPS_GET in the background and holds the last fix over short gaps.

    A source such as Mobile2GPS drops its fix after 3 s without data, so one
    read per detection cycle would often hit a gap. While nothing arrives, the
    reads slow down to the pace of the detection cycle.
    """

    def __init__(self, enabled=True, path=None, clock=time.monotonic):
        self.enabled = enabled
        self.path = path            # gps.json for the laptop API
        self.clock = clock
        self.lock = threading.Lock()
        self.stopping = threading.Event()
        self.thread = None
        self.started = clock()
        self.last = None            # last position, kept after the fix is lost
        self.fix_at = None          # when it was last confirmed
        self.changed_at = None      # since when the reads have been identical
        self.result = "no fix" if enabled else "off"    # of the latest read
        self.problem = None
        self.source = None          # see gps_source
        self.source_at = None       # when it was last checked

    def start(self):
        self.started = self.clock()
        self._cycle()               # the first detection cycle already needs it
        if self.enabled:
            self.thread = threading.Thread(target=self._run, name="gps", daemon=True)
            self.thread.start()

    def stop(self):
        self.stopping.set()
        if self.thread:
            self.thread.join(timeout=10)
        if self.path:
            try:
                os.unlink(self.path)
            except FileNotFoundError:
                pass

    def _run(self):
        while not self.stopping.wait(self.interval()):
            self._cycle()

    def _cycle(self):
        try:
            if self.enabled:
                self.sample()
                self._check_source()
            self._publish()
            self.problem = None
        except Exception as error:      # keep reading after a transient failure
            if self.problem != str(error):
                log.exception("GPS read failed")
            self.problem = str(error)

    def _check_source(self):
        now = self.clock()
        if self.source_at is not None and now - self.source_at < SOURCE_SECONDS:
            return
        self.source_at = now
        try:
            self.source = gps_source()
        except Exception:       # only for display: never in the way of the position
            log.debug("GPS source unknown", exc_info=True)
            self.source = None

    def interval(self):
        with self.lock:
            active = self.started if self.fix_at is None else self.fix_at
            return READ_SECONDS if self.clock() - active < SLOW_AFTER else SLOW_READ_SECONDS

    def sample(self):
        try:
            out = subprocess.run(["GPS_GET"], capture_output=True, text=True, timeout=5).stdout
        except FileNotFoundError:
            self.accept(None, "unavailable")
        except (OSError, subprocess.SubprocessError):
            self.accept(None, "not responding")
        else:
            self.accept(parse_fix(out))

    def accept(self, fix, problem="no fix"):
        now = self.clock()
        with self.lock:
            if fix is None:
                self.result = problem
                self.changed_at = None      # not stuck: the next fix is a new one
                return
            expires = self.source is not None and self.source["kind"] in SELF_EXPIRING
            if fix != self.last or self.changed_at is None or expires:
                self.last, self.changed_at = fix, now
            if now - self.changed_at >= STALE_SECONDS:
                self.result = "stale position"
            else:
                self.result, self.fix_at = "has a fix", now

    def _held(self):
        return (self.fix_at is not None and self.result != "stale position"
                and self.clock() - self.fix_at <= FIX_MAX_AGE)

    @property
    def status(self):
        with self.lock:
            if self._held():
                return "has a fix"
            return "no fix" if self.result == "has a fix" else self.result

    def read(self):
        """The current (lat, lon), or None."""
        with self.lock:
            return self.last if self._held() else None

    def _publish(self):
        if not self.path:
            return
        status = self.status
        with self.lock:
            lat, lon = self.last or (None, None)
            data = {"status": status, "lat": lat, "lon": lon, "fix_at": self.fix_at,
                    "source": self.source}
        temporary = self.path + ".tmp"
        with open(os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w",
                  encoding="ascii") as handle:
            json.dump(data, handle)
        os.replace(temporary, self.path)


def published(path):
    """What a running Gps last wrote, for another process: status, lat, lon, age
    in seconds and source. The monotonic clock is shared by all processes. None if
    there is nothing usable."""
    try:
        with open(path, encoding="ascii") as handle:
            data = json.load(handle)
        status, lat, lon, fix_at = (data[key] for key in ("status", "lat", "lon", "fix_at"))
        source = data.get("source")
        if fix_at is None:
            return {"status": str(status), "lat": None, "lon": None, "age": None,
                    "source": source}
        age = max(0.0, time.monotonic() - fix_at)
        lat, lon = float(lat), float(lon)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if status == "has a fix" and age > FIX_MAX_AGE:
        status = "no fix"
    return {"status": str(status), "lat": lat, "lon": lon, "age": round(age, 1),
            "source": source}


class Place:
    def __init__(self, id, lat, lon, aps, last_seen, learned=LEARN_TICKS):
        self.id, self.lat, self.lon = id, lat, lon
        self.aps, self.last_seen, self.learned = set(aps), last_seen, learned


class Locator:
    def __init__(self, store, cfg):
        self.store, self.cfg = store, cfg
        self.places = {row["id"]: Place(row["id"], row["lat"], row["lon"], row["aps"].split(),
                                        row["last_seen"])
                       for row in store.rows("SELECT * FROM place")}
        self.current = None
        self.candidate, self.candidate_ticks = set(), 0

    def update(self, fix, aps, now, mobile=frozenset()):
        """Returns the place id, or None while the location is unclear."""
        aps = set(aps) - mobile
        place = self._by_gps(fix, aps, now) if fix else self._by_aps(aps, now)
        self.current = place.id if place else None
        if place:
            self._touch(place, aps, now)
        return self.current

    def forget_before(self, cutoff):
        self.places = {k: p for k, p in self.places.items() if p.last_seen >= cutoff}

    def _new(self, now, lat=None, lon=None, aps=()):
        place = Place(self.store.add_place(now, lat, lon, aps), lat, lon, aps, now, learned=0)
        self.places[place.id] = place
        return place

    def _touch(self, place, aps, now):
        changed = now - place.last_seen >= 300
        if place.learned < LEARN_TICKS:
            place.learned += 1
            if aps - place.aps and (not place.aps or place.lat is not None
                                    or overlap(aps, place.aps) >= 0.5):
                place.aps |= aps
                changed = True
        if changed:
            place.last_seen = now
            self.store.update_place(place)

    def _by_gps(self, fix, aps, now):
        self.candidate, self.candidate_ticks = set(), 0
        near = [(distance_m(*fix, p.lat, p.lon), p) for p in self.places.values()
                if p.lat is not None]
        if near:
            metres, place = min(near, key=lambda item: item[0])
            if metres <= self.cfg["radius_m"]:
                return place
        # The same spot may already be on record from before GPS had a signal.
        place = self._match(aps, lambda p: p.lat is None)
        if place:
            place.lat, place.lon = fix
            self.store.update_place(place)
            return place
        return self._new(now, *fix, aps)

    def _match(self, aps, wanted=lambda p: True):
        if len(aps) < 3:
            return None
        here = self.places.get(self.current)
        if here and wanted(here) and overlap(aps, here.aps) >= self.cfg["match_overlap"]:
            return here
        scored = [(overlap(aps, p.aps), p) for p in self.places.values() if wanted(p)]
        score, place = max(scored, key=lambda item: item[0], default=(0, None))
        return place if score >= self.cfg["match_overlap"] else None

    def _by_aps(self, aps, now):
        place = self._match(aps)
        if place:
            self.candidate, self.candidate_ticks = set(), 0
            return place
        best = max((overlap(aps, p.aps) for p in self.places.values()), default=0)
        if len(aps) < self.cfg["min_aps"] or best >= self.cfg["new_overlap"]:
            return None
        if self.candidate and overlap(aps, self.candidate) >= self.cfg["match_overlap"]:
            self.candidate |= aps
            self.candidate_ticks += 1
        else:
            self.candidate, self.candidate_ticks = set(aps), 1
        if self.candidate_ticks < CONFIRM_TICKS:
            return None
        found, self.candidate, self.candidate_ticks = self.candidate, set(), 0
        return self._new(now, aps=found)

"""Recurrence rules. Pure functions: sightings in, verdict out.

The states follow cyt_core from Chasing-Your-Tail-NG. They describe what was
heard, not a threat: the same address in several places can also belong to a
companion or a fixed transmitter.
"""
from typing import NamedTuple

from .location import distance_m
from .store import UNKNOWN_PLACE

OBSERVED = "observed"
RECURRING = "recurring"
ACROSS = "recurring_across_locations"


class Verdict(NamedTuple):
    level: str
    reason: str
    places: int = 0


def count_places(sightings, min_hits, min_separation):
    """Distinct places, ignoring single hits and places within radio range of each other."""
    hits, where = {}, {}
    for s in sightings:
        if s["place_id"] != UNKNOWN_PLACE:
            hits[s["place_id"]] = hits.get(s["place_id"], 0) + s["hits"]
            where[s["place_id"]] = (s["lat"], s["lon"])
    kept = []
    for place_id, total in hits.items():
        lat, lon = where[place_id]
        if total < min_hits:
            continue
        if lat is not None and any(
                other is not None and distance_m(lat, lon, *other) < min_separation
                for other in kept):
            continue
        kept.append(None if lat is None else (lat, lon))
    return len(kept)


def count_minutes(sightings):
    """Distinct clock minutes, so a burst of packets counts once."""
    bins = {}
    for s in sightings:
        # Rows written before the column existed have no minutes: count one.
        bins[s["bucket"]] = bins.get(s["bucket"], 0) | (s["bins"] or 1)
    return sum(bin(mask).count("1") for mask in bins.values())


def _span(sightings):
    """Seconds from the first to the last sighting; not continuous presence."""
    return (max(s["last_ts"] for s in sightings) - min(s["first_ts"] for s in sightings)
            if sightings else 0)


def evaluate(sightings, cfg, tracker="", randomized=False):
    minutes, span = count_minutes(sightings), _span(sightings)
    if minutes < cfg["recurring_minutes"] or span < cfg["recurring_span_seconds"]:
        return Verdict(OBSERVED, "")
    places = count_places(sightings, cfg["min_hits_per_place"], cfg["min_separation_m"])
    route = _span([s for s in sightings if s["place_id"] != UNKNOWN_PLACE]) // 60
    needed = cfg["tracker_min_places"] if tracker else cfg["min_places"]
    if places < needed or route < cfg["min_span_minutes"]:
        seen = f", {places} places" if places > 1 else ""
        return Verdict(RECURRING, f"heard in {minutes} separate minutes{seen}", places)
    reason = f"{places} {'place' if places == 1 else 'places'} over {route} min"
    if tracker:
        reason += f", {tracker}"
    elif randomized:
        reason += ", randomized address"
    return Verdict(ACROSS, reason, places)


def should_alert(verdict, previous, sightings, now, cfg):
    """Alert once, then only after the device turns up at yet another place.

    previous is the device's last alert row, or None. sightings cover the same
    lookback period, so an alert older than that no longer counts.
    """
    if verdict.level != ACROSS:
        return False
    if previous is None or not now - cfg["lookback_hours"] * 3600 <= previous["ts"] <= now:
        return True
    if now - previous["ts"] < cfg["cooldown_minutes"] * 60:
        return False
    before = count_places([s for s in sightings if s["first_ts"] <= previous["ts"]],
                          cfg["min_hits_per_place"], cfg["min_separation_m"])
    return verdict.places > before

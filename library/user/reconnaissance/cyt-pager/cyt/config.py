"""Defaults plus an optional JSON file, validated up front."""
import copy
import ipaddress
import json
import os
import shutil

DEFAULTS = {
    "paths": {
        "recon_db": "/root/recon/recon.db",
        "blue5_db": "/root/recon/blue5.db",
        "database": "/root/cyt/cyt.db",
        "log": "/root/cyt/cyt.log",
        "export_dir": "/root/loot/cyt",
        "runtime_dir": "/tmp/cyt",
        "georelay": "/root/payloads/user/general/GeoRelay/payload.sh",
        "mobile2gps": ["/root/payloads/user/general/Mobile2GPS/Mobile2GPS",
                       "/root/payloads/user/general/mobile2gps/Mobile2GPS"],
        "oui": ["/lib/hak5/oui.txt", "/rom/lib/hak5/oui.txt"],
    },
    "poll_seconds": 30,
    # source: "blue5" reads the database of the Pager's own Bluetooth service, "btmon"
    # records LE only. adapter and scan_seconds are for btmon.
    "ble": {"enabled": True, "source": "blue5", "adapter": 0, "scan_seconds": 20},
    "location": {
        "gps": True,
        "radius_m": 200,
        "match_overlap": 0.3,
        "new_overlap": 0.2,
        "min_aps": 5,
    },
    "detection": {
        "lookback_hours": 6,
        "recurring_minutes": 3,
        "recurring_span_seconds": 120,
        "min_places": 3,
        "tracker_min_places": 2,
        "min_span_minutes": 10,
        "min_hits_per_place": 2,
        "min_separation_m": 400,
        "cooldown_minutes": 30,
        "alert_randomized": True,
    },
    "alerts": {"screen": True, "vibrate": True, "pattern": "alert"},
    # port: loopback only, reached through an SSH tunnel. direct: a second
    # listener for a laptop on the USB-C cable, closed to every other interface.
    "api": {"port": 8765, "idle_minutes": 15, "direct": False, "direct_port": 8766,
            "direct_address": "172.16.52.1", "direct_interfaces": []},
    "retention": {"days": 7, "max_sightings": 200000},
}

BLE_SOURCES = ("blue5", "btmon")


class ConfigError(ValueError):
    pass


def _merge(base, extra, where=""):
    for key, value in extra.items():
        name = where + key
        if key not in base:
            raise ConfigError(f"unknown setting: {name}")
        current = base[key]
        if isinstance(current, dict):
            if not isinstance(value, dict):
                raise ConfigError(f"{name} must be an object")
            _merge(current, value, name + ".")
            continue
        if isinstance(current, bool):
            valid = isinstance(value, bool)
        elif isinstance(current, (int, float)):
            valid = isinstance(value, (int, float)) and not isinstance(value, bool)
            if valid and isinstance(current, int) and value != int(value):
                valid = False
        elif isinstance(current, list):
            valid = isinstance(value, list) and all(isinstance(v, str) for v in value)
        else:
            valid = isinstance(value, str)
        if not valid:
            raise ConfigError(f"{name}: invalid value {value!r}")
        base[key] = value


def _check(cfg):
    def positive(section, *keys):
        for key in keys:
            if cfg[section][key] <= 0:
                raise ConfigError(f"{section}.{key} must be greater than 0")

    if not 5 <= cfg["poll_seconds"] <= 300:
        raise ConfigError("poll_seconds must be between 5 and 300")
    if not 0 < cfg["ble"]["scan_seconds"] <= cfg["poll_seconds"]:
        raise ConfigError("ble.scan_seconds must be between 1 and poll_seconds")
    if cfg["ble"]["source"] not in BLE_SOURCES:
        raise ConfigError(f"ble.source must be one of: {', '.join(BLE_SOURCES)}")
    if cfg["ble"]["adapter"] < 0:
        raise ConfigError("ble.adapter must not be negative")
    positive("location", "radius_m", "min_aps")
    positive("detection", "lookback_hours", "recurring_minutes", "recurring_span_seconds",
             "min_places", "tracker_min_places", "min_span_minutes", "min_hits_per_place",
             "cooldown_minutes")
    positive("api", "idle_minutes")
    positive("retention", "days", "max_sightings")
    loc = cfg["location"]
    if not 0 < loc["new_overlap"] <= loc["match_overlap"] <= 1:
        raise ConfigError("location: must satisfy 0 < new_overlap <= match_overlap <= 1")
    if cfg["detection"]["min_span_minutes"] >= cfg["detection"]["lookback_hours"] * 60:
        raise ConfigError("detection.min_span_minutes must be shorter than lookback_hours")
    for key in ("port", "direct_port"):
        if not 0 <= cfg["api"][key] <= 65535:
            raise ConfigError(f"api.{key} is not valid")
    try:
        if ipaddress.ip_address(cfg["api"]["direct_address"]).version != 4:
            raise ValueError
    except ValueError:
        raise ConfigError("api.direct_address must be an IPv4 address") from None


def load(path=None):
    return _build(_read(path))


def _read(path):
    if not path or not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        raise ConfigError(f"cannot read {path}: {error}") from error
    if not isinstance(data, dict):
        raise ConfigError("config must be a JSON object")
    return data


def _build(data):
    cfg = copy.deepcopy(DEFAULTS)
    _merge(cfg, data)
    _check(cfg)
    return cfg


def save_ble_source(path, source):
    """Change ble.source in the file and nothing else; returns whether it was different.
    A file that is not valid is left alone."""
    data = _read(path)
    if _build(data)["ble"]["source"] == source:
        return False
    data.setdefault("ble", {})["source"] = source
    _build(data)
    path = os.path.realpath(path)
    temporary = path + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if os.path.exists(path):
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
    except OSError as error:
        raise ConfigError(f"cannot write {path}: {error}") from error
    return True

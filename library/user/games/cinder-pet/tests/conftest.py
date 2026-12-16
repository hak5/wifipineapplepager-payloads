"""Shared pytest paths and helpers for the Cinder Pet Pager payload."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for entry in (str(ROOT), str(ROOT / "tools")):
    if entry not in sys.path:
        sys.path.insert(0, entry)


class FakeClock:
    def __init__(self, value: float = 1000.0):
        self.value = float(value)

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> float:
        self.value += float(seconds)
        return self.value

class FakeHunt:
    """In-memory hunt engine stand-in for UI tests."""

    def __init__(self, start_ok: bool = True):
        self.start_ok = bool(start_ok)
        self.running = False
        self.error = ""
        self.started = 0
        self.stopped = 0
        self.events: list[dict] = []
        self.aps = 0
        self.clients = 0
        self.handshakes = 0
        self.handshakes_total = 0
        self.partials = 0
        self.epoch = 0
        self.deauths = 0
        self.associations = 0
        self.channel = 0
        self.band = "*"
        self.state = "stopped"
        self.last_action = ""
        self.uptime = 0
        self.last_capture = None
        self.handshake_dir = "/root/loot/handshakes"
        self.target_mac = ""
        self.target_ssid = ""
        self.target_mode = ""
        self.aps_data: list[dict] = []
        self.handshake_files: list[dict] = []
        self.deauth_calls: list[tuple] = []
        self.target_calls: list[tuple] = []
        self.cleared_targets = 0
        self.pending_handshakes: list[dict] = []
        self.checked_handshakes = 0

    def start(self):
        self.started += 1
        if not self.start_ok:
            self.error = "wlan1mon not found"
            self.state = "error"
            return False
        self.running = True
        self.error = ""
        self.state = "recon"
        self.last_action = "starting hunt"
        return True

    def stop(self):
        self.stopped += 1
        self.running = False
        self.state = "stopped"
        self.last_action = "hunt stopped"
        self.target_mac = ""
        self.target_ssid = ""
        self.target_mode = ""

    def status(self):
        return {
            "running": self.running, "iface": "wlan1mon",
            "channel": self.channel, "band": self.band, "aps": self.aps,
            "clients": self.clients, "handshakes": self.handshakes,
            "handshakes_total": self.handshakes_total,
            "partials": self.partials, "epoch": self.epoch,
            "deauths": self.deauths, "associations": self.associations,
            "uptime": self.uptime, "last_capture": self.last_capture,
            "captures": [], "error": self.error, "state": self.state,
            "last_action": self.last_action,
            "handshake_dir": self.handshake_dir,
            "target_mac": self.target_mac,
            "target_ssid": self.target_ssid,
            "target_mode": self.target_mode,
        }

    def drain_events(self):
        events = list(self.events)
        self.events = []
        return events

    def snapshot_aps(self):
        rows = []
        for row in self.aps_data:
            item = dict(row)
            item["clients"] = [dict(c) for c in row.get("clients", [])]
            item["client_count"] = len(item["clients"])
            item["target"] = (
                str(item.get("mac", "")).lower() == self.target_mac.lower()
                and bool(self.target_mac))
            rows.append(item)
        return rows

    def snapshot_clients(self, ap_mac):
        for row in self.aps_data:
            if str(row.get("mac", "")).lower() == str(ap_mac).lower():
                return [dict(c) for c in row.get("clients", [])]
        return []

    def set_target(self, ap, deauth=True):
        mac = str(ap.get("mac", "") if isinstance(ap, dict) else ap)
        if not mac:
            return False
        self.target_mac = mac
        self.target_ssid = (
            str(ap.get("ssid", "")) if isinstance(ap, dict) else "")
        self.target_mode = "hunt" if deauth else "watch"
        self.target_calls.append((mac, bool(deauth)))
        return True

    def clear_target(self):
        self.cleared_targets += 1
        had = bool(self.target_mac)
        self.target_mac = self.target_ssid = self.target_mode = ""
        return had

    def targeted_deauth(self, ap_mac, client_mac="", count=5, interval=0.25):
        self.deauth_calls.append((ap_mac, client_mac, count))
        self.deauths += int(count)
        return int(count)

    def handshake_info(self, ap_mac):
        key = str(ap_mac).lower()
        rows = [dict(row) for row in self.handshake_files
                if str(row.get("ap", "")).lower() == key]
        return rows

    def check_handshakes(self):
        self.checked_handshakes += 1
        pending = list(self.pending_handshakes)
        self.pending_handshakes = []
        for row in pending:
            event = {"type": "handshake"}
            event.update(row)
            self.events.append(event)
        return len(pending)


class FakeTools:
    """In-memory ToolEngine stand-in for UI tests."""

    def __init__(self, ready: bool = True):
        self.ready_map = {"pmkid": bool(ready), "wps": bool(ready)}
        self.missing = ["hcxdumptool", "hcxtools", "reaver", "pixiewps"]
        self.running = False
        self.stopping = False
        self.kind = ""
        self.phase = ""
        self.state = "idle"
        self.target = ""
        self.target_ap: dict = {}
        self.packages: list[str] = []
        self.elapsed = 0
        self.duration = 0
        self.progress = 0.0
        self.total_elapsed = 0
        self.log_tail: list[str] = []
        self.last_line = ""
        self.pin = ""
        self.psk = ""
        self.error = ""
        self.result = None
        self.install_calls: list[list[str]] = []
        self.pmkid_calls: list[dict] = []
        self.wps_calls: list[dict] = []
        self.stop_calls = 0
        self.events: list[dict] = []

    def ready(self, kind):
        return bool(self.ready_map.get(kind))

    def missing_packages(self):
        if self.ready_map.get("pmkid") and self.ready_map.get("wps"):
            return []
        return list(self.missing)

    def status(self):
        return {
            "running": self.running, "stopping": self.stopping,
            "kind": self.kind, "phase": self.phase, "state": self.state,
            "target": self.target, "target_ap": dict(self.target_ap),
            "packages": list(self.packages), "elapsed": self.elapsed,
            "phase_elapsed": float(self.elapsed),
            "duration": self.duration, "phase_duration": float(self.duration),
            "total_elapsed": self.total_elapsed, "progress": self.progress,
            "log_tail": list(self.log_tail), "last_line": self.last_line,
            "pin": self.pin, "psk": self.psk, "error": self.error,
            "result": self.result,
        }

    def is_running(self):
        return self.running

    def drain_events(self):
        events = list(self.events)
        self.events = []
        return events

    def start_install(self, packages=None):
        packages = list(packages if packages is not None
                        else self.missing_packages())
        self.install_calls.append(packages)
        self.packages = packages
        self.running = True
        self.stopping = False
        self.kind = "install"
        self.phase = "install"
        self.state = "installing"
        self.target = ", ".join(packages)
        self.target_ap = {}
        self.log_tail = ["updating package lists..."]
        self.last_line = "installing tools"
        self.elapsed = 1
        self.duration = 0
        self.progress = 0.0
        return True

    def start_pmkid(self, ap, seconds=None):
        self.pmkid_calls.append(dict(ap))
        self.running = True
        self.stopping = False
        self.kind = "pmkid"
        self.phase = "capture"
        self.state = "running"
        self.target_ap = dict(ap)
        self.target = "%s %s" % (ap.get("ssid", ""), ap.get("mac", ""))
        self.elapsed = 12
        self.duration = 45
        self.progress = 26.0
        self.total_elapsed = 12
        self.log_tail = ["hcxdumptool started"]
        self.last_line = "capturing PMKID"
        self.pin = ""
        self.psk = ""
        self.error = ""
        return True

    def start_wps(self, ap, scan_seconds=None, attack_seconds=None):
        self.wps_calls.append(dict(ap))
        self.running = True
        self.stopping = False
        self.kind = "wps"
        self.phase = "scan"
        self.state = "running"
        self.target_ap = dict(ap)
        self.target = "%s %s" % (ap.get("ssid", ""), ap.get("mac", ""))
        self.elapsed = 3
        self.duration = 10
        self.progress = 30.0
        self.total_elapsed = 3
        self.log_tail = ["scanning WPS"]
        self.last_line = "wash scanning"
        self.pin = ""
        self.psk = ""
        self.error = ""
        return True

    def stop(self, wait=False):
        self.stop_calls += 1
        if self.running:
            self.stopping = True
            self.state = "stopping"

    def complete_install(self, ok=True, error="download failed",
                         log_tail=None):
        packages = list(self.packages or
                        (self.install_calls[-1] if self.install_calls else []))
        if ok:
            self.ready_map = {"pmkid": True, "wps": True}
            self.missing = []
        self.running = False
        self.stopping = False
        self.state = "done" if ok else "error"
        self.error = "" if ok else error
        tail = list(log_tail or ([] if ok else ["opkg: wget failed"]))
        self.log_tail = tail
        event = {
            "type": "install_done", "kind": "install", "ok": bool(ok),
            "packages": packages, "installed": list(packages) if ok else [],
            "error": "" if ok else error, "log_tail": tail,
            "message": "ok" if ok else error,
        }
        self.events.append(event)
        return event

    def complete_pmkid(self, ok=True, pmkid_count=1, eapol_count=1,
                       error="No PMKID or EAPOL captured",
                       hash_file="/root/loot/handshakes/pmkid_lab.22000",
                       pcap_file="/root/loot/handshakes/pmkid_lab.pcapng",
                       stopped=False):
        ap = dict(self.target_ap)
        self.running = False
        self.stopping = False
        self.state = "done" if ok else "error"
        self.error = "" if ok else error
        event = {
            "type": "tool_done", "kind": "pmkid", "ok": bool(ok),
            "ap": ap.get("mac", ""), "ssid": ap.get("ssid", ""),
            "channel": ap.get("channel", 0),
            "hash_file": hash_file if ok else "",
            "pcap_file": pcap_file,
            "pmkid_count": pmkid_count if ok else 0,
            "eapol_count": eapol_count if ok else 0,
            "total": (pmkid_count + eapol_count) if ok else 0,
            "error": "" if ok else error,
            "message": "PMKID strike" if ok else error,
            "log_tail": ["hcxdumptool stopped", "hcxpcapngtool done"],
            "stopped": bool(stopped), "elapsed": 45,
        }
        self.events.append(event)
        return event

    def complete_wps(self, ok=True, pin="", psk="",
                     error="No WPS PIN recovered", locked=False,
                     stopped=False, wps_version="2.0", vendor="Broadcom",
                     loot_file="/tmp/state/wps_cracked.txt"):
        ap = dict(self.target_ap)
        self.running = False
        self.stopping = False
        self.state = "done" if ok else "error"
        self.pin = pin if ok else ""
        self.psk = psk if ok else ""
        self.error = "" if ok else error
        event = {
            "type": "tool_done", "kind": "wps", "ok": bool(ok),
            "ap": ap.get("mac", ""), "ssid": ap.get("ssid", ""),
            "channel": ap.get("channel", 0),
            "pin": pin if ok else "", "psk": psk if ok else "",
            "loot_file": loot_file if ok else "",
            "wps_version": wps_version, "vendor": vendor,
            "wps_rssi": ap.get("rssi", 0),
            "error": "" if ok else error,
            "message": "WPS result",
            "log_tail": ["reaver output line"],
            "locked": bool(locked), "stopped": bool(stopped),
            "elapsed": 20,
        }
        self.events.append(event)
        return event


def make_ui(tmp_path, launchers=None, payload_dir=None, start: float = 1000.0,
            hunt=None, tools=None):
    from pager_sim import PagerSim
    from pet_ui import CinderPetUI

    clock = FakeClock(start)
    pager = PagerSim()
    pager.init()
    if hunt is None:
        hunt = FakeHunt()
    ui = CinderPetUI(
        pager, tmp_path / "state", clock=clock, wall_clock=clock,
        launchers=[] if launchers is None else launchers,
        payload_dir=payload_dir or tmp_path, hunt=hunt, tools=tools)
    return ui, pager, clock

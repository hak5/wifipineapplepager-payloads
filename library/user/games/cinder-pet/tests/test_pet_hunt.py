"""Pwnagotchi-style autonomous hunt engine tests (no hardware/process use)."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import FakeClock

from pet_hunt import (
    HuntEngine,
    normalize_mac,
    parse_handshake_file,
    parse_recon_aps,
    parse_recon_clients,
)

ROOT = Path(__file__).resolve().parent.parent


class FakeProc:
    def __init__(self, argv):
        self.argv = list(argv)
        self.poll_code = None
        self.terminated = False
        self.killed = False

    def poll(self):
        return self.poll_code

    def terminate(self):
        self.terminated = True
        self.poll_code = 0

    def wait(self, timeout=None):
        if self.poll_code is None:
            self.poll_code = 0
        return self.poll_code

    def kill(self):
        self.killed = True
        self.poll_code = -9


class FakeSystem:
    def __init__(self):
        self.commands: list[list[str]] = []
        self.procs: list[FakeProc] = []
        self.pgrep_lines: list[str] = []
        self.aps: list[dict] = []
        self.clients: list[dict] = []
        self.deauth_rc = 0

    def run(self, argv, timeout=10):
        argv = list(argv)
        self.commands.append(argv)
        if argv[0] == "pgrep":
            return (0 if self.pgrep_lines else 1), "\n".join(self.pgrep_lines), ""
        if argv[0] == "_pineap":
            if argv[1:3] == ["RECON", "APS"]:
                return 0, json.dumps(self.aps), ""
            if argv[1:3] == ["RECON", "CLIENTS"]:
                return 0, json.dumps(self.clients), ""
            if argv[1] == "DEAUTH":
                return self.deauth_rc, "", ""
            return 0, "", ""
        return 0, "", ""

    def popen(self, argv, **kwargs):
        proc = FakeProc(argv)
        self.procs.append(proc)
        return proc

    def commands_matching(self, *prefix):
        return [cmd for cmd in self.commands
                if cmd[:len(prefix)] == list(prefix)]


def make_engine(tmp_path, system=None, **overrides):
    system = system or FakeSystem()
    clock = overrides.pop("clock", FakeClock(1000.0))
    kwargs = dict(
        handshake_dir=str(tmp_path / "handshakes"),
        iface="wlan1mon",
        run=system.run,
        popen=system.popen,
        iface_exists=lambda name: True,
        clock=clock,
        delay=lambda seconds: None,
        init_script="/etc/init.d/pineapd",
        channel_settle=0.0,
        recon_time=0.0,
        throttle_a=0.0,
        throttle_d=0.0,
        hop_time=0.0,
        idle_time=0.0,
    )
    kwargs.update(overrides)
    engine = HuntEngine(**kwargs)
    return engine, system, clock


def write_22000(path: Path, ap="AA:BB:CC:DD:EE:01",
                client="11:22:33:44:55:66", ssid="LabNet"):
    ap_hex = ap.replace(":", "").upper()
    client_hex = client.replace(":", "").upper()
    line = "WPA*02*%s*%s*%s*%s*%s*%s*%s" % (
        "a" * 64, ap_hex, client_hex, ssid.encode().hex(),
        "00" * 32, "00" * 32, "00" * 32)
    path.write_text(line + "\n", encoding="utf-8")
    return path


def test_parse_helpers():
    assert normalize_mac("AA-BB-CC-DD-EE-FF") == "aa:bb:cc:dd:ee:ff"
    assert normalize_mac("aabbccddeeff") == "aa:bb:cc:dd:ee:ff"
    assert normalize_mac("nope") == ""

    aps = parse_recon_aps([
        {"mac": "AA:BB:CC:DD:EE:01", "signal": -42,
         "beacon": {"h1": {"ssid": "Lab", "channel": 6}}},
        {"mac": "aabbccddee02", "freq": 5180, "ssid": "Five"},
    ])
    assert aps[0]["mac"] == "AA:BB:CC:DD:EE:01"
    assert aps[0]["ssid"] == "Lab" and aps[0]["channel"] == 6
    assert aps[0]["rssi"] == -42
    assert aps[1]["channel"] == 36 and aps[1]["ssid"] == "Five"

    clients = parse_recon_clients([
        {"mac": "11:22:33:44:55:66", "ap_mac": "aabbccddee01",
         "channel": 6, "signal": -50},
    ])
    assert clients[0]["mac"] == "11:22:33:44:55:66"
    assert clients[0]["ap"] == "AA:BB:CC:DD:EE:01"
    assert clients[0]["channel"] == 6


def test_parse_handshake_file(tmp_path):
    path = write_22000(tmp_path / "capture.22000", ssid="Cafe WiFi")
    info = parse_handshake_file(str(path))
    assert info["ap"] == "aa:bb:cc:dd:ee:01"
    assert info["client"] == "11:22:33:44:55:66"
    assert info["ssid"] == "Cafe WiFi"
    assert info["name"] == "capture.22000"


def test_start_starts_own_pineapd_and_stop_cleans_up(tmp_path):
    engine, system, clock = make_engine(tmp_path)
    assert engine.start(start_threads=False) is True
    status = engine.status()
    assert status["running"] is True
    assert status["iface"] == "wlan1mon"
    assert status["state"] == "recon"
    assert len(system.procs) == 1
    argv = system.procs[0].argv
    assert argv[0] == "/usr/sbin/pineapd"
    assert "--handshakes=true" in argv
    assert "--partialhandshakes=true" in argv
    assert "wlan1mon:2,5,6" in argv
    assert "--interface" in argv
    assert system.commands_matching("/etc/init.d/pineapd", "stop")
    assert system.commands_matching("ubus", "call", "service", "delete")
    assert system.commands_matching("killall", "pineapd")
    assert system.commands_matching("_pineap", "EXAMINE", "CANCEL")

    clock.advance(65.0)
    assert engine.status()["uptime"] == 65
    engine.stop()
    assert system.procs[0].terminated is True
    assert engine.status()["running"] is False
    assert engine.status()["state"] == "stopped"
    assert any(cmd == ["_pineap", "EXAMINE", "CANCEL"]
               for cmd in system.commands[-4:])


def test_start_uses_existing_handshake_pineapd_without_killing_it(tmp_path):
    system = FakeSystem()
    system.pgrep_lines = [
        "222 /usr/sbin/pineapd --recon=true --handshakes=true --interface wlan1mon"]
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    assert system.procs == []
    assert not system.commands_matching("killall", "pineapd")
    engine.stop()
    assert system.procs == []
    assert engine.status()["running"] is False


def test_start_replaces_default_pineapd_without_handshake_capture(tmp_path):
    system = FakeSystem()
    system.pgrep_lines = [
        "222 /usr/sbin/pineapd --recon=true --handshakes=false --interface wlan1mon"]
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    assert system.commands_matching("/etc/init.d/pineapd", "stop")
    assert system.commands_matching("ubus", "call", "service", "delete")
    assert system.commands_matching("killall", "pineapd")
    assert len(system.procs) == 1
    engine.stop()
    assert system.procs[0].terminated is True


def test_start_fails_cleanly_without_interface(tmp_path):
    engine, system, _clock = make_engine(
        tmp_path, iface_exists=lambda name: False)
    assert engine.start(start_threads=False) is False
    status = engine.status()
    assert status["running"] is False
    assert "wlan1mon not found" in status["error"]
    assert status["state"] == "error"
    assert system.procs == []


def test_start_with_threads_and_stop_joins(tmp_path):
    engine, system, _clock = make_engine(
        tmp_path, recon_interval=0.01, handshake_interval=0.01,
        recon_time=0.01, idle_time=0.01)
    assert engine.start() is True
    engine.stop()
    assert engine.status()["running"] is False
    assert system.procs and system.procs[0].terminated


def _populate_sample(system):
    system.aps = [
        {"mac": "AA:BB:CC:DD:EE:01", "signal": -40,
         "beacon": {"h1": {"ssid": "Lab", "channel": 6}}},
        {"mac": "AA:BB:CC:DD:EE:02", "signal": -55,
         "beacon": {"h2": {"ssid": "NoClients", "channel": 11}}},
    ]
    system.clients = [
        {"mac": "11:22:33:44:55:66", "ap_mac": "AA:BB:CC:DD:EE:01",
         "signal": -50},
    ]


def test_recon_refresh_and_epoch_deauths_targeted_and_broadcast(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    assert engine.refresh_aps() == 2
    assert engine.refresh_clients() == 1
    status = engine.status()
    assert status["aps"] == 2
    assert status["clients"] == 1
    system.commands.clear()
    assoc, deauth = engine.run_epoch()
    assert assoc == 2
    assert deauth == 2
    deauth_cmds = system.commands_matching("_pineap", "DEAUTH")
    assert ["_pineap", "DEAUTH", "AA:BB:CC:DD:EE:01",
            "11:22:33:44:55:66", "6"] in deauth_cmds
    assert ["_pineap", "DEAUTH", "AA:BB:CC:DD:EE:02",
            "FF:FF:FF:FF:FF:FF", "11"] in deauth_cmds
    assert system.commands_matching("_pineap", "EXAMINE", "CHANNEL", "6", "300")
    assert system.commands_matching(
        "_pineap", "EXAMINE", "BSSID", "AA:BB:CC:DD:EE:01", "300")
    events = engine.drain_events()
    kinds = [event["type"] for event in events]
    assert "deauth" in kinds and "assoc" in kinds
    assert any(event.get("broadcast") for event in events
               if event["type"] == "deauth")
    status = engine.status()
    assert status["deauths"] >= 2 and status["associations"] >= 2
    assert status["channel"] == 0  # focus cleared after epoch
    engine.stop()


def test_max_interactions_caps_repeated_attacks(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system,
                                         max_interactions=2)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    engine.refresh_aps()
    engine.refresh_clients()
    engine.run_epoch()
    engine.run_epoch()
    system.commands.clear()
    events_before = engine.status()["deauths"]
    assoc, deauth = engine.run_epoch()
    assert assoc == 0 and deauth == 0
    assert not system.commands_matching("_pineap", "DEAUTH")
    assert engine.status()["deauths"] == events_before
    engine.stop()


def test_handshake_detection_marks_ap_partial_ignored_and_events(tmp_path):
    system = FakeSystem()
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    hdir = tmp_path / "handshakes"
    hdir.mkdir(exist_ok=True)
    full = write_22000(hdir / "capture.22000", ssid="Cafe")
    assert engine.check_handshakes() == 1
    status = engine.status()
    assert status["handshakes"] == 1
    assert status["handshakes_total"] == 1
    assert engine._has_handshake("AA:BB:CC:DD:EE:01")
    events = engine.drain_events()
    handshake_events = [e for e in events if e["type"] == "handshake"]
    assert len(handshake_events) == 1
    assert handshake_events[0]["ssid"] == "Cafe"
    assert handshake_events[0]["ap"].lower() == "aa:bb:cc:dd:ee:01"
    # Duplicate scan does not double-count.
    assert engine.check_handshakes() == 0
    assert engine.status()["handshakes"] == 1
    # A partial capture is counted separately and does not mark the AP done.
    partial = write_22000(
        hdir / "another_partial.22000", ap="AA:BB:CC:DD:EE:02",
        ssid="Partial")
    assert engine.check_handshakes() == 0
    status = engine.status()
    assert status["handshakes"] == 1
    assert status["partials"] == 1
    assert not engine._has_handshake("AA:BB:CC:DD:EE:02")
    # A later full file for the partial AP is still counted.
    write_22000(hdir / "another_handshake.22000", ap="AA:BB:CC:DD:EE:02",
                ssid="Partial")
    assert engine.check_handshakes() == 1
    assert engine._has_handshake("AA:BB:CC:DD:EE:02")
    assert engine.status()["handshakes"] == 2
    assert engine.status()["handshakes_total"] == 2
    assert full.is_file() and partial.is_file()
    engine.stop()


def test_captured_ap_is_skipped_in_epoch(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    hdir = tmp_path / "handshakes"
    hdir.mkdir(exist_ok=True)
    write_22000(hdir / "first.22000", ap="AA:BB:CC:DD:EE:01",
                ssid="Lab")
    engine.check_handshakes()
    engine.refresh_aps()
    engine.refresh_clients()
    system.commands.clear()
    assoc, deauth = engine.run_epoch()
    assert assoc == 1 and deauth == 1
    assert not any(cmd[:3] == ["_pineap", "DEAUTH", "AA:BB:CC:DD:EE:01"]
                   for cmd in system.commands)
    assert any(cmd[:3] == ["_pineap", "DEAUTH", "AA:BB:CC:DD:EE:02"]
               for cmd in system.commands)
    engine.stop()


def test_existing_handshakes_are_counted_at_start(tmp_path):
    hdir = tmp_path / "handshakes"
    hdir.mkdir(parents=True)
    write_22000(hdir / "old.22000", ssid="Old")
    write_22000(hdir / "other_partial.22000", ap="AA:BB:CC:DD:EE:09",
                ssid="Part")
    engine, system, _clock = make_engine(tmp_path)
    status = engine.status()
    assert status["handshakes"] == 0
    assert status["handshakes_total"] == 1
    assert status["partials"] == 1
    assert engine._has_handshake("AA:BB:CC:DD:EE:01")
    assert engine._learned_essids.get("aa:bb:cc:dd:ee:09") == "Part"


def test_status_fields_and_event_queue_bound(tmp_path):
    engine, system, clock = make_engine(tmp_path)
    status = engine.status()
    for key in ("running", "iface", "channel", "band", "aps", "clients",
                "handshakes", "handshakes_total", "partials", "epoch",
                "deauths", "associations", "uptime", "last_capture",
                "captures", "error", "state", "last_action", "handshake_dir"):
        assert key in status, key
    assert engine.drain_events() == []
    for index in range(250):
        engine._emit("noise", n=index)
    events = engine.drain_events()
    assert len(events) == 200
    assert engine.drain_events() == []


def test_interaction_history_ttl_resets(tmp_path):
    system = FakeSystem()
    engine, system, clock = make_engine(tmp_path, system,
                                         max_interactions=1,
                                         history_ttl=120.0)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    engine.refresh_aps()
    engine.refresh_clients()
    engine.run_epoch()
    system.commands.clear()
    engine.run_epoch()
    assert not system.commands_matching("_pineap", "DEAUTH")
    clock.advance(121.0)
    system.commands.clear()
    assoc, deauth = engine.run_epoch()
    assert deauth >= 1
    assert system.commands_matching("_pineap", "DEAUTH")
    engine.stop()


def test_snapshot_aps_clients_flags_and_sorting(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    engine.refresh_aps()
    engine.refresh_clients()
    hdir = tmp_path / "handshakes"
    hdir.mkdir(exist_ok=True)
    write_22000(hdir / "lab_handshake.22000", ap="AA:BB:CC:DD:EE:01",
                ssid="Lab")
    write_22000(hdir / "other_partial.22000", ap="AA:BB:CC:DD:EE:02",
                ssid="Part")
    engine.check_handshakes()
    snaps = engine.snapshot_aps()
    assert len(snaps) == 2
    assert snaps[0]["mac"] == "AA:BB:CC:DD:EE:01"  # -40 before -55
    assert snaps[0]["handshake"] is True
    assert snaps[0]["partial"] is False
    assert snaps[0]["client_count"] == 1
    assert snaps[0]["clients"][0]["mac"] == "11:22:33:44:55:66"
    assert snaps[1]["handshake"] is False
    assert snaps[1]["partial"] is True
    engine.set_target(snaps[0]["mac"], deauth=True)
    target_snap = engine.snapshot_aps()[0]
    assert target_snap["target"] is True
    assert engine.snapshot_clients("AA:BB:CC:DD:EE:01")[0]["mac"] == \
        "11:22:33:44:55:66"
    engine.stop()


def test_set_target_limits_epoch_and_capture_clears_it(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    engine.refresh_aps()
    engine.refresh_clients()
    assert engine.set_target("AA:BB:CC:DD:EE:01", deauth=True) is True
    status = engine.status()
    assert status["target_mac"] == "AA:BB:CC:DD:EE:01"
    assert status["target_mode"] == "hunt"
    system.commands.clear()
    engine.run_epoch()
    assert any(cmd[:4] == ["_pineap", "EXAMINE", "BSSID",
                           "AA:BB:CC:DD:EE:01"] for cmd in system.commands)
    assert not any("AA:BB:CC:DD:EE:02" in cmd for cmd in system.commands)
    assert any(cmd[:3] == ["_pineap", "DEAUTH", "AA:BB:CC:DD:EE:01"]
               for cmd in system.commands)
    hdir = tmp_path / "handshakes"
    hdir.mkdir(exist_ok=True)
    write_22000(hdir / "target.22000", ap="AA:BB:CC:DD:EE:01", ssid="Lab")
    engine.check_handshakes()
    status = engine.status()
    assert status["target_mac"] == ""
    assert status["target_ssid"] == ""
    events = engine.drain_events()
    assert any(event["type"] == "target_cleared" for event in events)
    engine.stop()


def test_watch_target_skips_deauth(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    engine.refresh_aps()
    engine.refresh_clients()
    assert engine.set_target("AA:BB:CC:DD:EE:01", deauth=False) is True
    status = engine.status()
    assert status["target_mode"] == "watch"
    system.commands.clear()
    assoc, deauth = engine.run_epoch()
    assert assoc == 1 and deauth == 0
    assert any(cmd[:4] == ["_pineap", "EXAMINE", "BSSID",
                           "AA:BB:CC:DD:EE:01"] for cmd in system.commands)
    assert not any(cmd[:2] == ["_pineap", "DEAUTH"]
                   for cmd in system.commands)
    engine.stop()


def test_targeted_deauth_burst_handshake_info_and_clear_target(tmp_path):
    system = FakeSystem()
    engine, system, _clock = make_engine(tmp_path, system)
    assert engine.start(start_threads=False) is True
    _populate_sample(system)
    engine.refresh_aps()
    engine.refresh_clients()
    system.commands.clear()
    sent = engine.targeted_deauth("AA:BB:CC:DD:EE:01", "", count=5,
                                  interval=0)
    assert sent == 5
    assert len(system.commands_matching("_pineap", "DEAUTH")) == 5
    assert all(cmd[2] == "AA:BB:CC:DD:EE:01" and
               cmd[3] == "FF:FF:FF:FF:FF:FF" and cmd[4] == "6"
               for cmd in system.commands_matching("_pineap", "DEAUTH"))
    system.commands.clear()
    sent = engine.targeted_deauth("AA:BB:CC:DD:EE:01",
                                  "11:22:33:44:55:66", count=2, interval=0)
    assert sent == 2
    cmds = system.commands_matching("_pineap", "DEAUTH")
    assert all(cmd[3] == "11:22:33:44:55:66" for cmd in cmds)
    hdir = tmp_path / "handshakes"
    hdir.mkdir(exist_ok=True)
    write_22000(hdir / "a_full.22000", ap="AA:BB:CC:DD:EE:01",
                ssid="Lab")
    write_22000(hdir / "a_partial.22000", ap="AA:BB:CC:DD:EE:01",
                ssid="Lab")
    write_22000(hdir / "b.22000", ap="AA:BB:CC:DD:EE:02", ssid="Other")
    rows = engine.handshake_info("AA:BB:CC:DD:EE:01")
    assert len(rows) == 2
    assert {row["name"] for row in rows} == {"a_full.22000",
                                             "a_partial.22000"}
    assert any(row["partial"] for row in rows)
    assert all(row["path"].startswith(str(hdir)) for row in rows)
    assert engine.set_target("AA:BB:CC:DD:EE:02") is True
    assert engine.status()["target_mac"] == "AA:BB:CC:DD:EE:02"
    assert engine.clear_target() is True
    assert engine.status()["target_mac"] == ""
    assert engine.clear_target() is False
    engine.stop()

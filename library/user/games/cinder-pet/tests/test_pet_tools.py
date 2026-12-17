"""ToolEngine tests (PMKID, WPS pixie dust, one-time installs) with fakes."""

from __future__ import annotations

import json
import os
import signal

from conftest import FakeClock

from pet_tools import (
    ToolEngine,
    count_22000,
    normalize_mac,
    parse_wash_output,
    parse_wps_output,
)


class FakeProc:
    def __init__(self, argv, hang=False):
        self.argv = list(argv)
        self.hang = bool(hang)
        self.rc = None
        self.signals: list[int] = []
        self.terminated = False
        self.killed = False

    def poll(self):
        if self.rc is not None:
            return self.rc
        if self.hang:
            return None
        self.rc = 0
        return self.rc

    def send_signal(self, sig):
        self.signals.append(int(sig))
        self.rc = 0

    def terminate(self):
        self.terminated = True
        self.rc = 0

    def kill(self):
        self.killed = True
        self.rc = -9

    def wait(self, timeout=None):
        if self.rc is None:
            self.rc = 0
        return self.rc


class FakeToolSystem:
    def __init__(self, bins=()):
        self.bins = set(bins)
        self.run_calls: list[list[str]] = []
        self.popen_calls: list[list[str]] = []
        self.procs: list[FakeProc] = []
        self.hash_lines: list[str] = []
        self.create_pcap = True
        self.install_succeeds_on = 1
        self.install_attempts = 0
        self.wash_text = ""
        self.reaver_scripts: list[str] = []
        self.reaver_index = 0
        self.hang_pmkid = False
        self.popen_hang_bins: set[str] = set()

    @staticmethod
    def _name(argv):
        return os.path.basename(str(argv[0]))

    def which(self, name):
        return ("/usr/bin/" + name) if name in self.bins else ""

    def run(self, argv, timeout=10):
        argv = list(argv)
        self.run_calls.append(argv)
        name = self._name(argv)
        if name == "hcxdumptool" and any(a.startswith("--bpfc=")
                                         for a in argv):
            return 0, "1 2 3 4\n", ""
        if name == "hcxpcapngtool":
            if "-o" in argv:
                out = argv[argv.index("-o") + 1]
            else:
                out = ""
            if self.hash_lines and out:
                try:
                    os.makedirs(os.path.dirname(out), exist_ok=True)
                except OSError:
                    pass
                try:
                    with open(out, "w", encoding="utf-8") as handle:
                        handle.write("\n".join(self.hash_lines) + "\n")
                except OSError:
                    pass
            return 0, "", ""
        return 0, "", ""

    def popen(self, argv, log_path):
        argv = list(argv)
        self.popen_calls.append(argv)
        name = self._name(argv)
        hang = False
        if "install_pkg.py" in " ".join(argv):
            self.install_attempts += 1
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write("[*] installing packages\n")
            if self.install_succeeds_on == self.install_attempts:
                self.bins.update(
                    ["hcxdumptool", "hcxpcapngtool", "wash", "reaver",
                     "pixiewps"])
            else:
                with open(log_path, "a", encoding="utf-8") as handle:
                    handle.write("opkg: wget failed\n")
        elif name == "hcxdumptool":
            hang = self.hang_pmkid or name in self.popen_hang_bins
            if "-w" in argv:
                cap = argv[argv.index("-w") + 1]
                if self.create_pcap:
                    os.makedirs(os.path.dirname(cap), exist_ok=True)
                    with open(cap, "wb") as handle:
                        handle.write(b"pcapng")
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write("starting capture\n")
        elif name == "wash":
            hang = name in self.popen_hang_bins
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write(self.wash_text)
        elif name == "reaver":
            hang = name in self.popen_hang_bins
            text = ""
            if self.reaver_index < len(self.reaver_scripts):
                text = self.reaver_scripts[self.reaver_index]
            self.reaver_index += 1
            with open(log_path, "w", encoding="utf-8") as handle:
                handle.write(text)
        proc = FakeProc(argv, hang=hang)
        self.procs.append(proc)
        return proc


def make_engine(tmp_path, system=None, **overrides):
    system = system or FakeToolSystem()
    tmp_path.mkdir(parents=True, exist_ok=True)
    (tmp_path / "install_pkg.py").write_text("# fake installer\n",
                                             encoding="utf-8")
    clock = FakeClock(1000.0)
    kwargs = dict(
        state_dir=str(tmp_path / "state"),
        handshake_dir=str(tmp_path / "handshakes"),
        loot_dir=str(tmp_path / "state"),
        iface="wlan1mon",
        payload_dir=str(tmp_path),
        python_bin="python3",
        run=system.run,
        popen=system.popen,
        which=system.which,
        iface_exists=lambda name: True,
        clock=clock,
        delay=lambda seconds: clock.advance(seconds),
    )
    kwargs.update(overrides)
    return ToolEngine(**kwargs), system, clock


def wait_done(engine, timeout=5.0):
    thread = getattr(engine, "_thread", None)
    if thread is not None:
        thread.join(timeout)
    return engine.drain_events()


def test_parsers():
    assert normalize_mac("aa-bb-cc-dd-ee-ff") == "AA:BB:CC:DD:EE:FF"
    assert normalize_mac("nope") == ""
    rows = parse_wash_output(
        "BSSID               Ch  dBm  WPS  Lck  Vendor    ESSID\n"
        "--------------------------------------------------------------------------------\n"
        "aa:bb:cc:dd:ee:01    6  -42  2.0  No   Broadcom  Lab AP\n"
        "aa:bb:cc:dd:ee:02   36  -55  1.0  Yes  Ralink    Locked Net\n")
    assert len(rows) == 2
    assert rows[0]["bssid"] == "AA:BB:CC:DD:EE:01"
    assert rows[0]["channel"] == 6 and rows[0]["rssi"] == -42
    assert rows[0]["wps"] == "2.0" and rows[0]["locked"] is False
    assert rows[0]["vendor"] == "Broadcom" and rows[0]["ssid"] == "Lab AP"
    assert rows[1]["channel"] == 36 and rows[1]["locked"] is True

    info = parse_wps_output(
        "[+] WPS PIN: '12345670'\n"
        "[+] WPA PSK: 'super secret pass'\n"
        "[+] AP SSID: 'Lab AP'\n")
    assert info["pin"] == "12345670"
    assert info["psk"] == "super secret pass"
    assert info["ssid"] == "Lab AP"


def test_count_22000(tmp_path):
    path = tmp_path / "capture.22000"
    path.write_text("WPA*01*aa*bb*cc*dd\nWPA*02*ee*ff*gg\n", encoding="utf-8")
    assert count_22000(path) == (1, 1)
    assert count_22000(tmp_path / "missing.22000") == (0, 0)


def test_missing_packages_and_ready(tmp_path):
    system = FakeToolSystem(bins=())
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.ready("pmkid") is False
    assert engine.ready("wps") is False
    assert engine.missing_packages() == [
        "hcxdumptool", "hcxtools", "reaver", "pixiewps"]
    system.bins = {"hcxdumptool", "hcxpcapngtool"}
    assert engine.ready("pmkid") is True
    assert engine.ready("wps") is False
    assert engine.missing_packages() == ["reaver", "pixiewps"]
    system.bins.update({"wash", "reaver", "pixiewps"})
    assert engine.missing_packages() == []
    assert engine.find_binary("reaver") == "/usr/bin/reaver"


def test_install_once_writes_marker_and_never_asks_again(tmp_path):
    system = FakeToolSystem(bins=())
    engine, system, clock = make_engine(tmp_path, system)
    packages = engine.missing_packages()
    assert packages == ["hcxdumptool", "hcxtools", "reaver", "pixiewps"]
    assert engine.start_install(packages) is True
    events = wait_done(engine)
    assert len(events) == 1
    event = events[0]
    assert event["type"] == "install_done" and event["ok"] is True
    assert event["packages"] == packages
    assert system.install_attempts == 1
    assert system.popen_calls[0][1].endswith("install_pkg.py")
    assert "hcxdumptool" in system.popen_calls[0]
    assert engine.ready("pmkid") is True
    assert engine.ready("wps") is True
    assert engine.missing_packages() == []
    marker = json.loads(open(engine.marker_path, encoding="utf-8").read())
    assert marker["packages"] == packages
    assert marker["binaries"]["hcxpcapngtool"] == "/usr/bin/hcxpcapngtool"
    # Already ready: start_install() has nothing to do and never re-prompts.
    assert engine.start_install() is False
    assert system.install_attempts == 1


def test_install_falls_back_to_mmc_dest(tmp_path):
    system = FakeToolSystem(bins=())
    system.install_succeeds_on = 2
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start_install(["hcxdumptool", "hcxtools"]) is True
    events = wait_done(engine)
    assert events[0]["ok"] is True
    assert system.install_attempts == 2
    assert "--dest" in system.popen_calls[1]
    assert "/mmc" in system.popen_calls[1]
    # Only the requested PMKID binaries were installed in this fake.
    assert engine.ready("pmkid") is True


def test_install_failure_reports_log_and_keeps_marker_absent(tmp_path):
    system = FakeToolSystem(bins=())
    system.install_succeeds_on = None
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start_install(["hcxdumptool"]) is True
    events = wait_done(engine)
    event = events[0]
    assert event["type"] == "install_done" and event["ok"] is False
    assert "Installer did not provide" in event["error"]
    assert any("wget failed" in line for line in event["log_tail"])
    assert engine.ready("pmkid") is False
    assert not os.path.exists(engine.marker_path)
    assert system.install_attempts == 2


def test_pmkid_strike_captures_hashes_and_saves_22000(tmp_path):
    system = FakeToolSystem(bins={"hcxdumptool", "hcxpcapngtool"})
    system.hash_lines = [
        "WPA*01*" + "a" * 32 + "*AABBCCDDEE01*000000000000*4c61624150***",
        "WPA*02*" + "b" * 64 + "*AABBCCDDEE01*112233445566*4c61624150***",
    ]
    engine, system, clock = make_engine(tmp_path, system)
    engine.pmkid_seconds = 45.0
    ap = {"mac": "AA:BB:CC:DD:EE:01", "ssid": "LabAP", "channel": 6,
          "band": "2G"}
    assert engine.start_pmkid(ap) is True
    events = wait_done(engine)
    assert len(events) == 1
    event = events[0]
    assert event["type"] == "tool_done" and event["kind"] == "pmkid"
    assert event["ok"] is True
    assert event["pmkid_count"] == 1 and event["eapol_count"] == 1
    assert event["total"] == 2
    hash_file = event["hash_file"]
    assert hash_file.endswith(".22000")
    assert os.path.isfile(hash_file)
    assert os.path.dirname(hash_file) == str(tmp_path / "handshakes")
    assert "pmkid_aabbccddee01_" in os.path.basename(hash_file)
    assert os.path.isfile(event["pcap_file"])
    assert any(cmd[:2] == ["killall", "pineapd"]
               for cmd in system.run_calls)
    hcx_cmd = next(cmd for cmd in system.popen_calls
                   if os.path.basename(cmd[0]) == "hcxdumptool")
    assert hcx_cmd[:5] == ["/usr/bin/hcxdumptool", "-i", "wlan1mon",
                           "-w", event["pcap_file"]]
    assert "--rds=1" in hcx_cmd
    assert any(arg.startswith("--bpf=") for arg in hcx_cmd)
    assert hcx_cmd[-2:] == ["-c", "6a"]
    conv_cmd = next(cmd for cmd in system.run_calls
                    if os.path.basename(cmd[0]) == "hcxpcapngtool")
    assert conv_cmd[1:3] == ["-o", hash_file]
    assert conv_cmd[-1] == event["pcap_file"]


def test_pmkid_strike_no_capture_removes_empty_22000(tmp_path):
    system = FakeToolSystem(bins={"hcxdumptool", "hcxpcapngtool"})
    system.hash_lines = []
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start_pmkid({"mac": "AA:BB:CC:DD:EE:02",
                               "ssid": "Cafe", "channel": 36}) is True
    events = wait_done(engine)
    event = events[0]
    assert event["ok"] is False
    assert "No PMKID or EAPOL captured" in event["error"]
    assert event["hash_file"] == ""
    assert os.path.isfile(event["pcap_file"])
    assert not list((tmp_path / "handshakes").glob("*.22000"))
    hcx_cmd = next(cmd for cmd in system.popen_calls
                   if os.path.basename(cmd[0]) == "hcxdumptool")
    assert hcx_cmd[-2:] == ["-c", "36b"]


def test_pmkid_stop_cancels_and_reports(tmp_path):
    system = FakeToolSystem(bins={"hcxdumptool", "hcxpcapngtool"})
    system.create_pcap = False
    system.hang_pmkid = True
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start_pmkid({"mac": "AA:BB:CC:DD:EE:03",
                               "ssid": "Stop", "channel": 0}) is True
    engine.stop(wait=True)
    events = engine.drain_events()
    assert engine.is_running() is False
    assert len(events) == 1
    event = events[0]
    assert event["kind"] == "pmkid" and event["ok"] is False
    assert event["stopped"] is True
    assert "Stopped" in event["error"]


def test_wps_pixie_dust_recovers_pin_and_psk_and_saves_loot(tmp_path):
    system = FakeToolSystem(bins={"wash", "reaver", "pixiewps"})
    system.wash_text = (
        "BSSID               Ch  dBm  WPS  Lck  Vendor    ESSID\n"
        "aa:bb:cc:dd:ee:01    6  -42  2.0  No   Broadcom  LabAP\n")
    system.reaver_scripts = [
        "[+] WPS PIN: '12345670'\n[+] WPA PSK: 'supersecret'\n"
        "[+] AP SSID: 'LabAP'\n"]
    engine, system, clock = make_engine(tmp_path, system)
    engine.wps_scan_seconds = 10.0
    engine.wps_attack_seconds = 30.0
    ap = {"mac": "AA:BB:CC:DD:EE:01", "ssid": "LabAP", "channel": 6,
          "band": "2G"}
    assert engine.start_wps(ap) is True
    events = wait_done(engine)
    assert len(events) == 1
    event = events[0]
    assert event["type"] == "tool_done" and event["kind"] == "wps"
    assert event["ok"] is True
    assert event["pin"] == "12345670"
    assert event["psk"] == "supersecret"
    assert event["wps_version"] == "2.0"
    assert event["vendor"] == "Broadcom"
    loot = event["loot_file"]
    assert loot == str(tmp_path / "state" / "wps_cracked.txt")
    assert os.path.isfile(loot)
    assert os.stat(loot).st_mode & 0o777 == 0o600
    text = open(loot, encoding="utf-8").read()
    assert "AA:BB:CC:DD:EE:01" in text
    assert "PIN=12345670" in text and "PSK=supersecret" in text
    wash_cmd = next(cmd for cmd in system.popen_calls
                    if os.path.basename(cmd[0]) == "wash")
    assert wash_cmd[:3] == ["/usr/bin/wash", "-i", "wlan1mon"]
    assert wash_cmd[-2:] == ["-c", "6"]
    reaver_cmd = next(cmd for cmd in system.popen_calls
                      if os.path.basename(cmd[0]) == "reaver")
    assert reaver_cmd[:7] == ["/usr/bin/reaver", "-i", "wlan1mon",
                              "-b", "AA:BB:CC:DD:EE:01", "-c", "6"]
    assert "-K" in reaver_cmd
    assert "-5" not in reaver_cmd


def test_wps_5ghz_uses_band_flag_and_finishes_psk_with_pin(tmp_path):
    system = FakeToolSystem(bins={"wash", "reaver", "pixiewps"})
    system.wash_text = (
        "BSSID               Ch  dBm  WPS  Lck  Vendor    ESSID\n"
        "aa:bb:cc:dd:ee:05   36  -50  1.0  No   Ralink    FiveG\n")
    system.reaver_scripts = [
        "[+] WPS PIN: '87654321'\n",
        "[+] WPA PSK: 'five g secret'\n",
    ]
    engine, system, clock = make_engine(tmp_path, system)
    engine.wps_scan_seconds = 5.0
    engine.wps_attack_seconds = 60.0
    ap = {"mac": "AA:BB:CC:DD:EE:05", "ssid": "FiveG", "channel": 36,
          "band": "5G"}
    assert engine.start_wps(ap) is True
    events = wait_done(engine)
    event = events[0]
    assert event["ok"] is True
    assert event["pin"] == "87654321"
    assert event["psk"] == "five g secret"
    wash_cmd = next(cmd for cmd in system.popen_calls
                    if os.path.basename(cmd[0]) == "wash")
    assert "-5" in wash_cmd and wash_cmd[-2:] == ["-c", "36"]
    reaver_cmds = [cmd for cmd in system.popen_calls
                   if os.path.basename(cmd[0]) == "reaver"]
    assert len(reaver_cmds) == 2
    assert "-5" in reaver_cmds[0] and "-K" in reaver_cmds[0]
    assert "-p" in reaver_cmds[1]
    assert reaver_cmds[1][reaver_cmds[1].index("-p") + 1] == "87654321"


def test_wps_locked_or_missing_target_does_not_run_reaver(tmp_path):
    system = FakeToolSystem(bins={"wash", "reaver", "pixiewps"})
    system.wash_text = (
        "BSSID               Ch  dBm  WPS  Lck  Vendor    ESSID\n"
        "aa:bb:cc:dd:ee:01    6  -42  1.0  Yes  Broadcom  LabAP\n")
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start_wps({"mac": "AA:BB:CC:DD:EE:01",
                             "ssid": "LabAP", "channel": 6}) is True
    event = wait_done(engine)[0]
    assert event["ok"] is False and event["locked"] is True
    assert "locked" in event["error"].lower()
    assert not any(os.path.basename(cmd[0]) == "reaver"
                   for cmd in system.popen_calls)

    system2 = FakeToolSystem(bins={"wash", "reaver", "pixiewps"})
    system2.wash_text = (
        "BSSID               Ch  dBm  WPS  Lck  Vendor    ESSID\n"
        "aa:bb:cc:dd:ee:09    6  -70  1.0  No   Broadcom  Other\n")
    engine2, system2, clock2 = make_engine(tmp_path / "b", system2)
    assert engine2.start_wps({"mac": "AA:BB:CC:DD:EE:01",
                              "ssid": "LabAP", "channel": 6}) is True
    event2 = wait_done(engine2)[0]
    assert event2["ok"] is False
    assert "No WPS response" in event2["error"]
    assert not any(os.path.basename(cmd[0]) == "reaver"
                   for cmd in system2.popen_calls)


def test_wps_missing_tools_fails_without_spawning(tmp_path):
    system = FakeToolSystem(bins={"wash"})
    engine, system, clock = make_engine(tmp_path, system)
    assert engine.start_wps({"mac": "AA:BB:CC:DD:EE:01",
                             "ssid": "LabAP", "channel": 6}) is True
    event = wait_done(engine)[0]
    assert event["ok"] is False
    assert "missing tools" in event["error"]
    assert system.popen_calls == []


def test_worker_stop_is_idempotent_and_cleanup_joins(tmp_path):
    system = FakeToolSystem(bins={"hcxdumptool", "hcxpcapngtool"})
    engine, system, clock = make_engine(tmp_path, system)
    engine.stop()
    engine.stop(wait=True)
    assert engine.is_running() is False
    assert engine.drain_events() == []
    assert engine.status()["kind"] == ""
    assert signal.SIGINT > 0

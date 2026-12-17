#!/usr/bin/env python3
"""Render host previews of Cinder Pet screens at 480x222 using PagerSim."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for entry in (str(ROOT), str(ROOT / "tools")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from pager_sim import PagerSim  # noqa: E402
from pet_ui import CinderPetUI  # noqa: E402


class PreviewHunt:
    def __init__(self):
        self.running = True
        self.error = ""

    def start(self):
        self.running = True
        return True

    def stop(self):
        self.running = False

    def status(self):
        return {
            "running": self.running, "iface": "wlan1mon", "channel": 6,
            "band": "2G", "aps": 12, "clients": 3, "handshakes": 1,
            "handshakes_total": 4, "partials": 2, "epoch": 3,
            "deauths": 14, "associations": 6, "uptime": 187,
            "last_capture": {"ssid": "LAB-AP", "ap": "aa:bb:cc:dd:ee:ff",
                             "name": "capture.22000"},
            "captures": [], "error": "", "state": "attack",
            "last_action": "deauth LAB-AP",
            "handshake_dir": "/root/loot/handshakes",
        }

    def drain_events(self):
        return []

    def snapshot_aps(self):
        return [
            {"mac": "aa:bb:cc:dd:ee:01", "ssid": "LAB-AP", "channel": 6,
             "band": "2G", "rssi": -42, "encryption": "WPA2",
             "handshake": True, "partial": False, "target": False,
             "clients": [{"mac": "11:22:33:44:55:66", "rssi": -51,
                          "channel": 6}],
             "client_count": 1},
            {"mac": "aa:bb:cc:dd:ee:02", "ssid": "CoffeeShop",
             "channel": 11, "band": "2G", "rssi": -55,
             "encryption": "WPA2", "handshake": False, "partial": True,
             "target": False, "clients": [], "client_count": 0},
            {"mac": "aa:bb:cc:dd:ee:03", "ssid": "NETGEAR-5G",
             "channel": 36, "band": "5G", "rssi": -61,
             "encryption": "WPA3", "handshake": False, "partial": False,
             "target": False, "clients": [
                 {"mac": "22:33:44:55:66:77", "rssi": -64, "channel": 36}],
             "client_count": 1},
        ]

    def snapshot_clients(self, ap_mac):
        return self.snapshot_aps()[0]["clients"]

    def set_target(self, ap, deauth=True):
        return True

    def clear_target(self):
        return True

    def targeted_deauth(self, ap_mac, client_mac="", count=5, interval=0.25):
        return int(count)

    def handshake_info(self, ap_mac):
        return [{"name": "aa_bb_cc_dd_ee_01_handshake.22000",
                 "ap": ap_mac, "partial": False,
                 "path": "/root/loot/handshakes/aa_bb_cc_dd_ee_01_handshake.22000"}]


class PreviewTools:
    def __init__(self):
        self.running = False
        self.kind = ""
        self.phase = ""
        self.state = "idle"
        self.target_ap = {}
        self.packages = []
        self.elapsed = 0
        self.duration = 0
        self.progress = 0.0
        self.total_elapsed = 0
        self.log_tail = []
        self.last_line = ""
        self.pin = ""
        self.psk = ""
        self.error = ""
        self.target = ""

    def ready(self, kind):
        return True

    def missing_packages(self):
        return []

    def drain_events(self):
        return []

    def stop(self, wait=False):
        pass

    def status(self):
        return {
            "running": self.running, "stopping": False,
            "kind": self.kind, "phase": self.phase, "state": self.state,
            "target": self.target, "target_ap": dict(self.target_ap),
            "packages": list(self.packages), "elapsed": self.elapsed,
            "phase_elapsed": float(self.elapsed),
            "duration": self.duration, "phase_duration": float(self.duration),
            "total_elapsed": self.total_elapsed, "progress": self.progress,
            "log_tail": list(self.log_tail), "last_line": self.last_line,
            "pin": self.pin, "psk": self.psk, "error": self.error,
            "result": None,
        }

    def set_pmkid_running(self, ap):
        self.running = True
        self.kind = "pmkid"
        self.phase = "capture"
        self.state = "running"
        self.target_ap = dict(ap)
        self.elapsed = 18
        self.duration = 45
        self.progress = 40.0
        self.total_elapsed = 18
        self.last_line = "PMKID listening on channel 6 (AA:BB:CC:DD:EE:02)"
        self.log_tail = [
            "hcxdumptool 6.3.4 starting on wlan1mon",
            "BPF filter compiled for target BSSID",
            "channel locked: 6a, PMKID capture active",
            "PMKID frame received from AA:BB:CC:DD:EE:02",
        ]
        self.pin = ""
        self.psk = ""


class FakeClock:
    def __init__(self, value: float = 1000.0):
        self.value = float(value)

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> float:
        self.value += float(seconds)
        return self.value


def render(out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    with tempfile.TemporaryDirectory(prefix="cinder-pet-preview-") as tmp:
        clock = FakeClock()
        pager = PagerSim()
        pager.init()
        preview_tools = PreviewTools()
        ui = CinderPetUI(pager, Path(tmp) / "state", clock=clock,
                         wall_clock=clock, launchers=[], payload_dir=ROOT,
                         hunt=PreviewHunt(), tools=preview_tools)
        ui.service.pet.mood = "idle"
        ui.service.message = "Cinder is awake. Feed, train or just say hi."

        def shot(name: str) -> None:
            ui.render_now(clock())
            path = out_dir / name
            pager.save(path)
            written.append(path)

        ui.screen = "main"
        shot("01-main.png")

        # Happy after feeding
        ui.service.pet.hunger = 90
        ui.service.pet.bond = 78
        ui.service.pet.mood = "happy"
        ui.service.message = "Cinder enjoyed the treat. +2 energy."
        ui._force_draw = True
        shot("02-main-happy.png")

        # Training strike cue
        ui.service.pet.energy = 80
        ui.service.pet.hunger = 80
        ui.service.pet.mood = "curious"
        ui.service.start_training()
        ui.service._cue_at = clock() - 0.01
        clock.advance(0.05)
        ui.service.tick(clock())
        ui.screen = "main"
        shot("03-training-strike.png")
        ui.service.stop_training()

        # Menu
        ui.service.message = "Cinder is awake. Feed, train or just say hi."
        ui.screen = "menu"
        ui.menu_index = 0
        ui.menu_top = 0
        shot("04-menu.png")

        # Food
        ui.screen = "food"
        ui.food_index = 0
        ui.food_top = 0
        shot("05-food.png")

        # Unlock looks for the looks screen
        ui.service.pet.unlocked_cosmetics = ["scarf", "goggles", "crown",
                                            "headset"]
        ui.service.pet.unlocked_drone_skins = ["ember", "verdant", "frost",
                                               "nova"]
        ui.service.pet.equipped_cosmetic = "scarf"
        ui.screen = "looks"
        ui.looks_index = 1
        ui.looks_top = 0
        shot("06-looks.png")

        # Gallery
        ui.screen = "gallery"
        ui.gallery_index = 0
        ui.gallery_top = 0
        shot("07-gallery.png")

        # Goals text
        ui._open_text("CINDER GOALS", ui.service.goal_lines())
        shot("08-goals.png")

        # Settings
        ui.screen = "settings"
        ui.settings_index = 0
        ui.settings_top = 0
        shot("09-settings.png")

        # Help
        ui._open_text("HOW TO PLAY", ui._help_lines())
        shot("10-help.png")

        # Auto hunt screen
        ui.hunt.running = True
        ui._refresh_hunt_snapshot()
        ui.screen = "hunt"
        shot("12-hunt.png")

        # WiFi AP list, AP actions and client list
        ui._refresh_hunt_snapshot()
        ui.screen = "wifi"
        ui.wifi_index = 0
        ui.wifi_top = 0
        shot("13-wifi.png")
        ui.selected_ap = dict(ui._wifi_aps[1])
        ui.ap_index = 4
        ui.ap_top = 0
        ui.screen = "ap"
        shot("14-ap-actions.png")
        ui.selected_ap = dict(ui._wifi_aps[0])
        ui.client_index = 0
        ui.client_top = 0
        ui.screen = "clients"
        shot("15-clients.png")

        # Prey Radar (live RSSI tracker on the strongest AP).
        radar_ap = dict(ui._wifi_aps[2])
        ui.selected_ap = radar_ap
        ui._enter_radar(radar_ap)
        ui.radar_chirp = True
        ui.radar_rssi = -42
        ui.radar_peak = -38
        ui.radar_found = True
        clock.advance(0.7)
        shot("16-radar.png")

        # One-time install prompt shown before PMKID/WPS tools are installed.
        ui._tool_pending_kind = "pmkid"
        ui._tool_pending_ap = dict(ui._wifi_aps[1])
        ui._open_confirm(
            "INSTALL TOOLS ONCE",
            "PMKID strike needs external tools that are not on the stock "
            "Pager:\n\nhcxdumptool, hcxtools, reaver, pixiewps\n\n"
            "Install them once now? The Pager needs internet once; Cinder "
            "downloads and unpacks them from its opkg feed. After this, "
            "PMKID and WPS tools will not ask again.\n\n"
            "Authorized networks only.",
            lambda: None, return_screen="ap", danger=False)
        shot("17-install-prompt.png")
        ui._close_confirm(False)

        # Live PMKID strike progress screen.
        preview_tools.set_pmkid_running(ui._wifi_aps[1])
        ui.screen = "tool"
        shot("18-pmkid-live.png")
        preview_tools.running = False

        # WPS result screen.
        ui._open_text(
            "WPS RESULT",
            ["# WPS pixie dust",
             "Target: CoffeeShop (AA:BB:CC:DD:EE:02)",
             "Channel: 11",
             "WPS version: 1.0  Vendor: Broadcom",
             "Result: PSK RECOVERED",
             "PIN: 12345670",
             "PSK: cinder-lab-pass",
             "Loot saved: /mmc/root/loot/cinder-pet/wps_cracked.txt",
             "",
             "Authorized networks only."],
            return_screen="ap")
        shot("19-wps-result.png")

        # Ember companion main screen (evolved form).
        ui.service.select_companion("ember")
        ui._apply_companion_actions(reset=True)
        ember = ui.service.pet
        ember.level = 6
        ember.xp = 40
        ember.stage = "ember"
        ember.hunger = 82
        ember.energy = 75
        ember.bond = 68
        ember.curiosity = 46
        ember.mood = "curious"
        ember.unlocked_badges = ["first_round", "scarf"]
        ui.service.message = "Ember is awake. Feed, train or just say hi."
        ui._force_draw = True
        ui.screen = "main"
        shot("20-ember-main.png")

        # Companion roster.
        ui.screen = "companions"
        ui.companions_index = 1
        ui._force_draw = True
        shot("21-companions.png")

        # Evolution Codex (Ember form unlocked, Solflare silhouette).
        ui.screen = "codex"
        ui.codex_index = 1
        ui._force_draw = True
        shot("22-ember-codex.png")

        # Evolution ceremony (Kindling -> Ember) at ~33% progress.
        ember.stage = "kindling"
        ember.level = 5
        ember.pending_evolution = "ember"
        ui.service._evolution_ready_after = 0.0
        ui.evolution_return = "main"
        ui.service.start_evolution(clock())
        ui.screen = "evolution"
        clock.advance(0.55)
        shot("23-evolution.png")
        ui.service.finish_evolution(clock())
        ember.stage = "ember"
        ember.unlocked_badges = ["first_round", "scarf"]

        # Ember Looks: relic badges + Evolution Codex entry.
        ui.screen = "looks"
        ui.looks_index = 0
        ui.looks_top = 0
        ui._force_draw = True
        shot("24-ember-looks.png")

        # Flicker companion previews (fire jumping spider).
        ui.service.select_companion("flicker")
        ui._apply_companion_actions(reset=True)
        flicker = ui.service.pet
        flicker.level = 6
        flicker.xp = 40
        flicker.stage = "firejumper"
        flicker.hunger = 82
        flicker.energy = 75
        flicker.bond = 68
        flicker.curiosity = 46
        flicker.mood = "curious"
        flicker.unlocked_badges = ["first_round", "silk_scarf"]
        ui.service.message = "Flicker is awake. Feed, train or just say hi."
        ui.action_index = ui.actions.index("pounce")
        ui._force_draw = True
        ui.screen = "main"
        shot("25-flicker-main.png")

        ui.screen = "codex"
        ui.codex_companion = "flicker"
        ui.codex_index = 1
        ui._force_draw = True
        shot("26-flicker-codex.png")

        ui.screen = "looks"
        ui.looks_index = 0
        ui.looks_top = 0
        ui._force_draw = True
        shot("27-flicker-looks.png")

        # Back to Cinder for the high-contrast preview.
        ui.service.select_companion("cinder")
        ui._apply_companion_actions(reset=True)
        ui.codex_companion = "ember"
        ui._apply_companion_actions(reset=True)
        ui.service.pet.equipped_cosmetic = "none"
        ui.service.pet.settings["high_contrast"] = True
        ui.service.pet.mood = "curious"
        ui.service.message = "Cinder is awake. Feed, train or just say hi."
        ui._force_draw = True
        ui.screen = "main"
        shot("11-main-high-contrast.png")

        pager.cleanup()
    return written


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path,
                        default=ROOT / "screenshots")
    args = parser.parse_args()
    for path in render(args.out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

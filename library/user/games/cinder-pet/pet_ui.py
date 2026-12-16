"""Pager UI for Cinder Pet (480x222 RGB565, libpagerctl).

Rendering is intentionally lightweight for the 580 MHz MIPS Pager:
bitmap text, primitives, pre-rendered 480x222 backgrounds and PNG character
frames blitted in C by libpagerctl.  The UI is also usable with a fake Pager
in host tests and preview screenshots.
"""

from __future__ import annotations

import math
import os
import time
from collections import OrderedDict

from pet_assets import (
    ACTION_NAMES,
    COSMETIC_NAMES,
    DRONE_SKINS,
    MOOD_NAMES,
    PAYLOAD_ROOT,
)
from pet_hunt import HuntEngine
from pet_tools import ToolEngine
from pet_service import (
    AUTO_DIM_CHOICES,
    BRIGHTNESS_CHOICES,
    DIM_BRIGHTNESS,
    PetService,
)

WIDTH = 480
HEIGHT = 222
HEADER_H = 22
FOOTER_Y = 200
LOOP_MS = 20

SPRITE_X = 14
SPRITE_Y = 31
DRONE_X = 198
DRONE_Y = 42


def rgb565(r: int, g: int, b: int) -> int:
    return ((int(r) >> 3) << 11) | ((int(g) >> 2) << 5) | (int(b) >> 3)


class Palette:
    """RGB565 colour set; a plain class avoids extra stdlib dependencies."""

    __slots__ = ("bg", "panel", "panel_hi", "line", "line_soft", "text",
                 "dim", "faint", "accent", "amber", "acid", "red", "blue",
                 "selected_bg", "selected_fg")

    def __init__(self, **values):
        for name in self.__slots__:
            setattr(self, name, int(values[name]))


NORMAL = Palette(
    bg=rgb565(13, 15, 18),
    panel=rgb565(21, 25, 29),
    panel_hi=rgb565(33, 39, 45),
    line=rgb565(58, 68, 75),
    line_soft=rgb565(37, 44, 50),
    text=rgb565(238, 242, 238),
    dim=rgb565(170, 181, 173),
    faint=rgb565(122, 134, 126),
    accent=rgb565(62, 224, 194),
    amber=rgb565(232, 178, 84),
    acid=rgb565(176, 226, 92),
    red=rgb565(232, 100, 90),
    blue=rgb565(108, 172, 224),
    selected_bg=rgb565(33, 39, 45),
    selected_fg=rgb565(238, 242, 238),
)

HIGH_CONTRAST = Palette(
    bg=rgb565(0, 0, 0),
    panel=rgb565(0, 0, 0),
    panel_hi=rgb565(42, 42, 42),
    line=rgb565(210, 210, 210),
    line_soft=rgb565(130, 130, 130),
    text=rgb565(255, 255, 255),
    dim=rgb565(230, 230, 230),
    faint=rgb565(200, 200, 200),
    accent=rgb565(120, 255, 230),
    amber=rgb565(255, 210, 90),
    acid=rgb565(210, 255, 130),
    red=rgb565(255, 110, 110),
    blue=rgb565(160, 220, 255),
    selected_bg=rgb565(255, 255, 255),
    selected_fg=rgb565(0, 0, 0),
)

MELODIES = {
    "feed": "feed:d=16,o=5,b=210:c,e,g",
    "level_up": "levelup:d=16,o=5,b=200:c,e,g,c6,8p,g,c6,e6,8g6",
    "train": "train:d=16,o=5,b=230:e6,g6",
    "nap": "nap:d=8,o=4,b=120:c",
    "alert": "alert:d=16,o=6,b=240:g6,p,g6",
    "evolve": ("evolve:d=16,o=5,b=205:c6,e6,g6,c7,a6,c7,e7,"
               "8g7,4e7,4g7"),
}

MOOD_LEDS = {
    "idle": 0x7A451C,
    "happy": 0xB46A24,
    "curious": 0x9A6A22,
    "affectionate": 0xB46A24,
    "alert": 0xD83A2A,
    "hungry": 0xA8401C,
    "sleepy": 0x2A345A,
    "lonely": 0x4A2A6A,
}

_TRANSLATE = {
    "\u00b7": "-",
    "\u00d7": "x",
    "\u2713": "[x]",
    "\u2014": "-",
    "\u2013": "-",
    "\u2019": "'",
    "\u2018": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2026": "...",
}


def ascii_text(text) -> str:
    value = str(text)
    for old, new in _TRANSLATE.items():
        value = value.replace(old, new)
    return value.encode("ascii", "replace").decode("ascii")


def fit_text(text, max_chars: int, ellipsis: str = "...") -> str:
    value = ascii_text(text)
    max_chars = max(1, int(max_chars))
    if len(value) <= max_chars:
        return value
    if max_chars <= len(ellipsis):
        return value[:max_chars]
    return value[:max_chars - len(ellipsis)] + ellipsis


def wrap_text(text, max_chars: int, max_lines: int | None = None) -> list[str]:
    value = ascii_text(text)
    max_chars = max(1, int(max_chars))
    lines: list[str] = []
    for paragraph in value.split("\n"):
        words = paragraph.split(" ")
        line = ""
        for word in words:
            while len(word) > max_chars:
                if line:
                    lines.append(line)
                    line = ""
                lines.append(word[:max_chars])
                word = word[max_chars:]
            trial = word if not line else line + " " + word
            if len(trial) <= max_chars:
                line = trial
            else:
                if line:
                    lines.append(line)
                line = word
        if line or not words:
            lines.append(line)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = fit_text(lines[-1], max_chars)
    return lines


def max_chars_for_px(width: int, size: int = 1) -> int:
    if width <= 0:
        return 1
    return max(1, int((width / max(1, size) + 1) // 6))


def discover_launchers(payload_dir=None) -> list[dict]:
    root = os.fspath(payload_dir) if payload_dir is not None else PAYLOAD_ROOT
    found: list[dict] = []
    try:
        names = sorted(name for name in os.listdir(root)
                       if name.startswith("launch_") and name.endswith(".sh"))
    except OSError:
        names = []
    for name in names:
        if name == "launch_cinder_pet.sh":
            continue
        path = os.path.join(root, name)
        title = requires = ""
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as handle:
                for index, line in enumerate(handle):
                    if index > 30:
                        break
                    stripped = line.strip()
                    if stripped.startswith("# Title:"):
                        title = stripped.split(":", 1)[1].strip()
                    elif stripped.startswith("# Requires:"):
                        requires = stripped.split(":", 1)[1].strip()
                    if title and requires:
                        break
        except OSError:
            continue
        if not title:
            continue
        if requires and not os.path.exists(requires):
            continue
        found.append({"title": title, "path": path, "requires": requires})
    return found


class ImageCache:
    """LRU cache of libpagerctl image handles."""

    def __init__(self, pager, limit: int = 24):
        self.pager = pager
        self.limit = max(4, int(limit))
        self._handles: OrderedDict[str, object] = OrderedDict()
        self._failed: set[str] = set()

    def get(self, path):
        if not path:
            return None
        key = str(path)
        if key in self._handles:
            self._handles.move_to_end(key)
            return self._handles[key]
        if key in self._failed:
            return None
        try:
            handle = self.pager.load_image(key)
        except Exception:
            handle = None
        if not handle:
            self._failed.add(key)
            return None
        self._handles[key] = handle
        while len(self._handles) > self.limit:
            _old_key, old = self._handles.popitem(last=False)
            try:
                self.pager.free_image(old)
            except Exception:
                pass
        return handle

    def draw(self, path, x: int, y: int) -> bool:
        handle = self.get(path)
        if handle is None:
            return False
        try:
            self.pager.draw_image(int(x), int(y), handle)
            return True
        except Exception:
            return False

    def clear(self) -> None:
        for handle in list(self._handles.values()):
            try:
                self.pager.free_image(handle)
            except Exception:
                pass
        self._handles.clear()
        self._failed.clear()


class IdleController:
    """Backlight auto-dim; the first press only wakes the screen."""

    def __init__(self, pager, clock, timeout: int = 60, brightness: int = 70,
                 dim_level: int = DIM_BRIGHTNESS):
        self.pager = pager
        self.clock = clock
        self.timeout = max(0, int(timeout))
        self.brightness = max(20, min(100, int(brightness)))
        self.dim_level = max(0, min(self.brightness, int(dim_level)))
        self.asleep = False
        self.last_activity = clock()

    def configure(self, timeout: int | None = None,
                  brightness: int | None = None) -> None:
        if timeout is not None:
            self.timeout = max(0, int(timeout))
            if self.timeout == 0 and self.asleep:
                self.wake_consume(self.clock())
        if brightness is not None:
            self.brightness = max(20, min(100, int(brightness)))
            self.dim_level = min(self.dim_level, self.brightness)
            if not self.asleep:
                try:
                    self.pager.set_brightness(self.brightness)
                except Exception:
                    pass

    def apply(self) -> None:
        try:
            self.pager.set_brightness(self.brightness)
        except Exception:
            pass

    def mark_active(self, now: float | None = None) -> None:
        self.last_activity = self.clock() if now is None else now

    def tick(self, now: float | None = None) -> bool:
        now = self.clock() if now is None else now
        if not self.asleep and self.timeout > 0 and \
                now - self.last_activity >= self.timeout:
            self._sleep()
        return self.asleep

    def _sleep(self) -> None:
        self.asleep = True
        try:
            self.pager.set_brightness(self.dim_level)
        except Exception:
            pass
        try:
            self.pager.led_all_off()
        except Exception:
            pass

    def wake_consume(self, now: float | None = None) -> bool:
        if not self.asleep:
            return False
        self.asleep = False
        self.last_activity = self.clock() if now is None else now
        try:
            self.pager.set_brightness(self.brightness)
        except Exception:
            pass
        return True


class CinderPetUI:
    """Controller and renderer for all Cinder Pet screens."""

    def __init__(self, pager, data_dir, asset_root=None, clock=None,
                 wall_clock=None, launchers=None, payload_dir=None,
                 hunt=None, tools=None):
        self.p = pager
        self.clock = clock or time.monotonic
        self.wall_clock = wall_clock or time.time
        self.payload_dir = (os.fspath(payload_dir) if payload_dir
                            else PAYLOAD_ROOT)
        self.service = PetService(
            data_dir, asset_root=asset_root, feedback=self._feedback,
            clock=self.clock, wall_clock=self.wall_clock)
        self.assets = self.service.assets
        self.hunt = hunt if hunt is not None else HuntEngine()
        if tools is None:
            tools = ToolEngine(
                data_dir,
                handshake_dir=getattr(self.hunt, "handshake_dir", None),
                loot_dir=data_dir,
                iface=getattr(self.hunt, "iface", None),
                payload_dir=self.payload_dir,
            )
        self.tools = tools
        self._hunt_snapshot = {}
        self._wifi_aps: list[dict] = []
        self.selected_ap: dict | None = None
        self._tool_resume_hunt = False
        self._tool_prev_target: dict | None = None
        self._tool_pending_kind = ""
        self._tool_pending_ap: dict | None = None
        self.radar_mac = ""
        self.radar_ssid = ""
        self.radar_rssi: int | None = None
        self.radar_peak: int | None = None
        self.radar_found = False
        self.radar_last_seen = 0.0
        self.radar_chirp = False
        self.radar_next_chirp = 0.0
        self.radar_chirp_count = 0
        self.cache = ImageCache(pager)
        settings = self.service.pet.settings
        self.idle = IdleController(
            pager, self.clock,
            timeout=int(settings.get("auto_dim_seconds", 60) or 0),
            brightness=int(settings.get("brightness", 70) or 70),
        )
        self.launchers = (list(launchers) if launchers is not None
                          else discover_launchers(self.payload_dir))
        self.actions = ("hunt", "feed", "train", "pet", "play", "nap")
        self.action_index = 0
        self.screen = "main"
        self.menu_index = 0
        self.menu_top = 0
        self.food_index = 0
        self.food_top = 0
        self.looks_index = 0
        self.looks_top = 0
        self.gallery_index = 0
        self.gallery_top = 0
        self.companions_index = 0
        self.companions_top = 0
        self.codex_index = 0
        self.codex_companion = "ember"
        self.evolution_return = "main"
        self.settings_index = 0
        self.settings_top = 0
        self.jump_index = 0
        self.jump_top = 0
        self.wifi_index = 0
        self.wifi_top = 0
        self.ap_index = 0
        self.ap_top = 0
        self.client_index = 0
        self.client_top = 0
        self._confirm_title = ""
        self._confirm_message = ""
        self._confirm_callback = None
        self._confirm_return = "ap"
        self._confirm_danger = True
        self.text_title = ""
        self.text_lines: list[str] = []
        self.text_scroll = 0
        self.text_return = "menu"
        self.running = True
        self.exit_code = 0
        self.handoff_target = ""
        self._last_sig = None
        self._last_draw = -999.0
        self._force_draw = True
        self._led_color = None
        self._wrapped_text_cache: tuple[tuple[str, ...], list[str]] | None = None
        self._apply_companion_actions(reset=False)

    # -- companion / evolution glue --------------------------------------
    @staticmethod
    def _actions_for(companion: str):
        if companion == "ember":
            return ("hunt", "feed", "train", "pet", "play", "roam", "nap")
        if companion == "flicker":
            return ("hunt", "feed", "train", "pet", "play", "pounce", "nap")
        return ("hunt", "feed", "train", "pet", "play", "nap")

    def _apply_companion_actions(self, reset: bool = True) -> None:
        self.actions = self._actions_for(self.service.active_companion)
        if reset or self.action_index >= len(self.actions):
            self.action_index = 0

    def _evolution_safe(self) -> bool:
        if self.screen in ("tool", "confirm", "radar", "evolution", "text"):
            return False
        if self.service._training_active:
            return False
        if self.idle.asleep:
            return False
        return True

    def _tick_evolution(self, now: float) -> None:
        if self.screen == "evolution":
            state = self.service.evolution_state()
            if not state.get("active"):
                target = self.evolution_return or "main"
                self.evolution_return = "main"
                self._set_screen(target if target != "evolution" else "main")
                return
        if self._evolution_safe() and self.service.evolution_ready():
            info = self.service.start_evolution(now)
            if info:
                self.evolution_return = self.screen
                self._set_screen("evolution")
        elif self.screen == "evolution":
            # Evolution may have started in this same step; keep rendering it.
            pass

    def _evolution_state(self) -> dict:
        fn = getattr(self.service, "evolution_state", None)
        if not callable(fn):
            return {}
        try:
            row = fn()
            return row if isinstance(row, dict) else {}
        except Exception:
            return {}

    def _companion_reached_stage(self, companion_id: str) -> str:
        cid = str(companion_id or "")
        stages = self.assets.stages_for(cid)
        if len(stages) <= 1:
            return ""
        valid = [str(row.get("id") or "") for row in stages]
        if self.service.active_companion == cid:
            stage = str(self.service.pet.stage or "")
            if stage in valid:
                return stage
        roster_fn = getattr(self.service, "companion_roster", None)
        if callable(roster_fn):
            try:
                rows = roster_fn() or []
            except Exception:
                rows = []
            for row in rows:
                if row.get("id") == cid:
                    stage = str(row.get("stage") or "")
                    if stage in valid:
                        return stage
        return valid[0] if valid else ""

    def _ember_reached_stage(self) -> str:
        return self._companion_reached_stage("ember")

    def _companion_rows(self) -> list[dict]:
        fn = getattr(self.service, "companion_roster", None)
        if not callable(fn):
            return []
        try:
            rows = fn() or []
        except Exception:
            return []
        return [dict(row) for row in rows if isinstance(row, dict)]

    # -- hunt engine glue ------------------------------------------------
    @staticmethod
    def _blank_hunt_status() -> dict:
        return {
            "running": False, "iface": "wlan1mon", "channel": 0,
            "band": "*", "aps": 0, "clients": 0, "handshakes": 0,
            "handshakes_total": 0, "partials": 0, "epoch": 0,
            "deauths": 0, "associations": 0, "uptime": 0,
            "last_capture": None, "captures": [], "error": "",
            "state": "stopped", "last_action": "", "handshake_dir": "",
            "target_mac": "", "target_ssid": "", "target_mode": "",
        }

    def _safe_hunt_status(self) -> dict:
        data = self._blank_hunt_status()
        status = getattr(self.hunt, "status", None)
        if not callable(status):
            return data
        try:
            row = status()
        except Exception as exc:
            data["error"] = str(exc)
            return data
        if isinstance(row, dict):
            data.update(row)
        return data

    def _safe_hunt_aps(self) -> list[dict]:
        fn = getattr(self.hunt, "snapshot_aps", None)
        if not callable(fn):
            return []
        try:
            rows = fn() or []
        except Exception:
            return []
        return [dict(row) for row in rows if isinstance(row, dict)]

    def _refresh_hunt_snapshot(self) -> dict:
        self._hunt_snapshot = self._safe_hunt_status()
        self._wifi_aps = self._safe_hunt_aps()
        if self.selected_ap:
            mac = str(self.selected_ap.get("mac", "")).lower()
            for row in self._wifi_aps:
                if str(row.get("mac", "")).lower() == mac:
                    self.selected_ap = dict(row)
                    break
        return self._hunt_snapshot

    def _process_hunt_events(self) -> bool:
        drain = getattr(self.hunt, "drain_events", None)
        if not callable(drain):
            return False
        try:
            events = drain() or []
        except Exception:
            return False
        changed = False
        for event in events:
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "handshake":
                self.service.record_hunt_capture(
                    event.get("ssid", ""), event.get("ap", ""),
                    event.get("file", ""))
                changed = True
            elif kind == "deauth":
                self.service.hunt_alert(2.5)
                changed = True
            elif kind == "assoc":
                self.service.hunt_alert(1.2)
                changed = True
            elif kind in ("target", "target_cleared"):
                changed = True
            elif kind == "error":
                message = str(event.get("message") or "hunt error")
                self.service.message = "Hunt: " + message[:90]
                changed = True
        if changed:
            self._force_draw = True
        return changed

    def _start_hunt(self) -> bool:
        if not bool(self.service.pet.settings.get("hunt_enabled", True)):
            self.service.set_flag("hunt_enabled", True)
        self._refresh_hunt_snapshot()
        if self._hunt_snapshot.get("running"):
            return True
        start = getattr(self.hunt, "start", None)
        ok = False
        if callable(start):
            try:
                ok = bool(start())
            except Exception as exc:
                ok = False
                self._hunt_snapshot["error"] = str(exc)
        self._refresh_hunt_snapshot()
        if ok:
            self.service.message = "Cinder is hunting WiFi handshakes..."
            self.service.hunt_alert(4.0)
        else:
            err = str(self._hunt_snapshot.get("error") or "unavailable")
            self.service.message = ("Hunt unavailable: " + err)[:100]
        self._force_draw = True
        return ok

    def _stop_hunt(self) -> None:
        stop = getattr(self.hunt, "stop", None)
        if callable(stop):
            try:
                stop()
            except Exception:
                pass
        self._process_hunt_events()
        self._refresh_hunt_snapshot()
        self.service.message = "Hunt stopped."
        self._force_draw = True

    def _set_hunt_enabled(self, enabled: bool) -> None:
        self.service.set_flag("hunt_enabled", bool(enabled))
        if enabled:
            self._start_hunt()
        else:
            self._stop_hunt()
        self._refresh_hunt_snapshot()

    def _hunt_menu_detail(self) -> str:
        hunt = self._hunt_snapshot or self._safe_hunt_status()
        if hunt.get("running"):
            return "ON · %dAP · %dHS" % (
                int(hunt.get("aps", 0) or 0),
                int(hunt.get("handshakes", 0) or 0))
        if hunt.get("error"):
            return "ERROR"
        if not bool(self.service.pet.settings.get("hunt_enabled", True)):
            return "OFF"
        return "IDLE"

    def _safe_tool_status(self) -> dict:
        data = {
            "running": False, "stopping": False, "kind": "", "phase": "",
            "state": "idle", "target": "", "target_ap": {}, "packages": [],
            "elapsed": 0, "duration": 0, "progress": 0.0, "total_elapsed": 0,
            "log_tail": [], "last_line": "", "pin": "", "psk": "",
            "error": "", "result": None,
        }
        fn = getattr(self.tools, "status", None)
        if not callable(fn):
            return data
        try:
            row = fn() or {}
        except Exception:
            return data
        if isinstance(row, dict):
            data.update(row)
        return data

    def _tools_ready(self, kind: str) -> bool:
        fn = getattr(self.tools, "ready", None)
        if not callable(fn):
            return False
        try:
            return bool(fn(kind))
        except Exception:
            return False

    def _tool_missing_packages(self, kind: str) -> list[str]:
        fn = getattr(self.tools, "missing_packages", None)
        if callable(fn):
            try:
                rows = list(fn() or [])
                if rows:
                    return [str(row) for row in rows]
            except Exception:
                pass
        if kind == "pmkid":
            return ["hcxdumptool", "hcxtools"]
        if kind == "wps":
            return ["reaver", "pixiewps"]
        return ["hcxdumptool", "hcxtools", "reaver", "pixiewps"]

    def _process_tool_events(self) -> bool:
        drain = getattr(self.tools, "drain_events", None)
        if not callable(drain):
            return False
        try:
            events = drain() or []
        except Exception:
            return False
        changed = False
        for event in events:
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "install_done":
                self._handle_install_done(event)
                changed = True
            elif kind == "tool_done":
                self._handle_tool_done(event)
                changed = True
            elif kind == "error":
                message = str(event.get("message") or "tool error")
                self.service.message = "Tool: " + message[:90]
                changed = True
        if changed:
            self._force_draw = True
        return changed

    def _handle_install_done(self, event: dict) -> None:
        ok = bool(event.get("ok"))
        if ok:
            packages = ", ".join(str(p) for p in (event.get("packages") or []))
            if self._tool_pending_kind and self._tool_pending_ap:
                kind = self._tool_pending_kind
                ap = dict(self._tool_pending_ap)
                self._tool_pending_kind = ""
                self._tool_pending_ap = None
                self.service.message = "Tools installed once: " + (packages or "OK")
                self._launch_tool(kind, ap)
                return
            self.service.message = "Tools installed once."
            self._open_text(
                "TOOLS INSTALLED",
                ["# One-time tool setup complete",
                 "Installed: " + (packages or "OK"),
                 "", "PMKID strike and WPS Pixie Dust are ready.",
                 "Cinder will not ask to install again.",
                 "", "Authorized networks only."],
                return_screen="ap")
            return
        error = str(event.get("error") or "install failed")
        self.service.message = ("Install failed: " + error)[:100]
        self._tool_pending_kind = ""
        self._tool_pending_ap = None
        installer = os.path.join(self.payload_dir, "install_pkg.py")
        lines = [
            "# Tool install failed",
            "The Pager needs internet once for its opkg feed.",
            "Error: " + error,
            "",
            "# Installer output",
        ]
        tail = event.get("log_tail") or []
        if tail:
            for row in tail[-8:]:
                lines.append(str(row))
        else:
            lines.append("(no installer output captured)")
        lines += [
            "",
            "Manual retry over SSH:",
            "opkg update",
            "python3 %s hcxdumptool hcxtools reaver pixiewps" % installer,
        ]
        self._open_text("INSTALL FAILED", lines, return_screen="ap")

    def _handle_tool_done(self, event: dict) -> None:
        kind = str(event.get("kind") or "")
        ok = bool(event.get("ok"))
        if kind == "pmkid" and ok and event.get("hash_file"):
            checker = getattr(self.hunt, "check_handshakes", None)
            if callable(checker):
                try:
                    checker()
                except Exception:
                    pass
            self._process_hunt_events()
        self._maybe_resume_hunt_after_tool()
        if kind == "pmkid":
            if ok:
                self.service.hunt_alert(3.0)
                if not str(self.service.message or "").startswith(
                        "Handshake caught"):
                    self.service.message = (
                        "PMKID strike: %d hashes caught" %
                        int(event.get("total", 0) or 0))[:100]
            else:
                self.service.message = (
                    "PMKID: " + str(event.get("error") or "no capture"))[:100]
            self._open_text("PMKID RESULT", self._tool_result_lines(event),
                            return_screen="ap")
        elif kind == "wps":
            if ok:
                self.service.hunt_alert(4.0)
                psk = str(event.get("psk") or "")
                pin = str(event.get("pin") or "")
                if psk:
                    self.service.message = ("WPS PSK recovered: " + psk)[:100]
                elif pin:
                    self.service.message = "WPS PIN found: " + pin
            else:
                self.service.message = (
                    "WPS: " + str(event.get("error") or "no PIN"))[:100]
            self._open_text("WPS RESULT", self._tool_result_lines(event),
                            return_screen="ap")

    def _tool_result_lines(self, event: dict) -> list[str]:
        kind = str(event.get("kind") or "")
        ok = bool(event.get("ok"))
        ssid = str(event.get("ssid") or "")
        mac = str(event.get("ap") or "")
        channel = event.get("channel") or "-"
        tail = [str(row) for row in (event.get("log_tail") or [])]
        if kind == "pmkid":
            lines = ["# PMKID strike", "Target: %s (%s)" % (ssid or "-", mac or "-"),
                     "Channel: %s" % channel]
            if ok:
                lines += [
                    "Result: CAPTURED",
                    "PMKID hashes: %d" % int(event.get("pmkid_count", 0) or 0),
                    "EAPOL hashes: %d" % int(event.get("eapol_count", 0) or 0),
                    "Hash file: " + str(event.get("hash_file") or "-"),
                    "PCAP file: " + str(event.get("pcap_file") or "-"),
                    "",
                    "Crack offline with:",
                    "hashcat -m 22000 %s wordlist.txt" %
                    str(event.get("hash_file") or "capture.22000"),
                    "",
                    "Saved in the handshake loot folder.",
                    "Authorized networks only.",
                ]
            else:
                lines.append("Result: " + (
                    "STOPPED" if event.get("stopped") else "NO CAPTURE"))
                lines.append("Reason: " + str(
                    event.get("error") or "No PMKID or EAPOL captured"))
                pcap = str(event.get("pcap_file") or "")
                if pcap:
                    lines.append("PCAP kept: " + pcap)
                lines.append("Try closer range, a longer strike, or another AP.")
                if tail:
                    lines += ["", "# Output"] + tail[-6:]
            return lines
        lines = ["# WPS pixie dust", "Target: %s (%s)" % (ssid or "-", mac or "-"),
                 "Channel: %s" % channel]
        version = str(event.get("wps_version") or "")
        if version:
            lines.append("WPS version: %s  Vendor: %s" % (
                version, str(event.get("vendor") or "-")))
        if ok:
            pin = str(event.get("pin") or "")
            psk = str(event.get("psk") or "")
            lines += [
                "Result: " + ("PSK RECOVERED" if psk else "PIN FOUND"),
                "PIN: " + (pin or "-"),
                "PSK: " + (psk or "(not recovered)"),
                "Loot saved: " + str(event.get("loot_file") or "-"),
                "",
                "Authorized networks only.",
            ]
        else:
            lines.append("Result: " + (
                "STOPPED" if event.get("stopped") else
                ("WPS LOCKED" if event.get("locked") else
                 "NO KEY RECOVERED")))
            lines.append("Reason: " + str(
                event.get("error") or "WPS attack failed"))
            if tail:
                lines += ["", "# Output"] + tail[-6:]
        return lines

    def _maybe_resume_hunt_after_tool(self) -> None:
        resume = bool(self._tool_resume_hunt)
        prev_target = self._tool_prev_target
        self._tool_resume_hunt = False
        self._tool_prev_target = None
        if not resume:
            return
        start = getattr(self.hunt, "start", None)
        started = False
        if callable(start):
            try:
                started = bool(start())
            except Exception:
                started = False
        if started and prev_target:
            setter = getattr(self.hunt, "set_target", None)
            if callable(setter):
                try:
                    setter({"mac": prev_target.get("mac", ""),
                            "ssid": prev_target.get("ssid", ""),
                            "channel": prev_target.get("channel", 0)},
                           deauth=(prev_target.get("mode") != "watch"))
                except Exception:
                    pass
        self._refresh_hunt_snapshot()

    def _prompt_install(self, kind: str, ap: dict) -> None:
        packages = self._tool_missing_packages(kind)
        package_text = ", ".join(packages)
        self._tool_pending_kind = kind
        self._tool_pending_ap = dict(ap)
        action = "PMKID strike" if kind == "pmkid" else "WPS Pixie Dust"
        message = (
            "%s needs external tools that are not on the stock Pager:\n\n"
            "%s\n\nInstall them once now? The Pager needs internet once; "
            "Cinder downloads and unpacks them from its opkg feed. After "
            "this, PMKID and WPS tools will not ask again.\n\n"
            "Authorized networks only." % (action, package_text))
        self._open_confirm("INSTALL TOOLS ONCE", message,
                           lambda: self._start_tool_install(),
                           return_screen="ap", danger=False)

    def _start_tool_install(self) -> None:
        packages = self._tool_missing_packages(self._tool_pending_kind or "pmkid")
        starter = getattr(self.tools, "start_install", None)
        ok = False
        err = ""
        if callable(starter):
            try:
                ok = bool(starter(packages))
            except Exception as exc:
                err = str(exc)
        if not ok:
            self.service.message = (
                "Install could not start" + (": " + err if err else "."))[:100]
            self._force_draw = True
            return
        self.service.message = "Installing tools once..."
        self._set_screen("tool")

    def _request_pmkid(self, ap: dict) -> None:
        if not self._tools_ready("pmkid"):
            self._prompt_install("pmkid", ap)
            return
        self._launch_tool("pmkid", ap)

    def _request_wps(self, ap: dict) -> None:
        if not self._tools_ready("wps"):
            self._prompt_install("wps", ap)
            return
        self._launch_tool("wps", ap)

    def _launch_tool(self, kind: str, ap: dict) -> None:
        status = self._safe_tool_status()
        if status.get("running"):
            self.service.message = "A tool is already running."
            self._force_draw = True
            return
        hunt = self._hunt_snapshot or self._safe_hunt_status()
        was_running = bool(hunt.get("running"))
        target_mac = str(hunt.get("target_mac") or "")
        self._tool_resume_hunt = was_running
        target_ap = (next((dict(row) for row in self._wifi_aps
                           if str(row.get("mac", "")).lower() ==
                           target_mac.lower()), {}) if target_mac else {})
        self._tool_prev_target = (
            {"mac": target_mac, "ssid": str(hunt.get("target_ssid") or ""),
             "channel": int(target_ap.get("channel") or 0),
             "mode": str(hunt.get("target_mode") or "hunt")}
            if was_running and target_mac else None)
        if was_running:
            stopper = getattr(self.hunt, "stop", None)
            if callable(stopper):
                try:
                    stopper()
                except Exception:
                    pass
            self._process_hunt_events()
            self._refresh_hunt_snapshot()
        ap = dict(ap or {})
        if kind == "pmkid":
            starter = getattr(self.tools, "start_pmkid", None)
        else:
            starter = getattr(self.tools, "start_wps", None)
        ok = False
        err = ""
        if callable(starter):
            try:
                ok = bool(starter(ap))
            except Exception as exc:
                err = str(exc)
        if not ok:
            self.service.message = (
                ("PMKID: " if kind == "pmkid" else "WPS: ") +
                (err or "tool unavailable"))[:100]
            self._maybe_resume_hunt_after_tool()
            self._force_draw = True
            return
        name = ap.get("ssid") or ap.get("mac") or "AP"
        if kind == "pmkid":
            self.service.message = ("PMKID strike: " + str(name))[:100]
        else:
            self.service.message = ("WPS pixie dust: " + str(name))[:100]
        self._set_screen("tool")

    @staticmethod
    def _rssi_proximity(rssi) -> int:
        try:
            value = int(rssi)
        except (TypeError, ValueError):
            return 0
        pct = (value + 95.0) * 100.0 / 65.0
        return int(max(0, min(100, round(pct))))

    @staticmethod
    def _radar_zone(pct: int) -> str:
        pct = int(pct)
        if pct >= 85:
            return "BURNING HOT"
        if pct >= 65:
            return "HOT"
        if pct >= 45:
            return "WARM"
        if pct >= 25:
            return "COOL"
        return "COLD"

    def _find_live_radar_ap(self) -> dict | None:
        key = str(self.radar_mac or "").lower()
        if not key:
            return None
        for row in self._wifi_aps:
            if str(row.get("mac", "")).lower() == key:
                return row
        return None

    def _enter_radar(self, ap: dict) -> None:
        now = self.clock()
        self.selected_ap = dict(ap or {})
        self.radar_mac = str(ap.get("mac") or "")
        self.radar_ssid = str(ap.get("ssid") or "")
        try:
            rssi = int(ap.get("rssi"))
        except (TypeError, ValueError):
            rssi = None
        self.radar_rssi = rssi
        self.radar_peak = rssi
        self.radar_found = rssi is not None
        self.radar_last_seen = now
        settings = self.service.pet.settings
        self.radar_chirp = bool(settings.get("sound_enabled", False) or
                                settings.get("haptics_enabled", False))
        self.radar_next_chirp = now
        self.radar_chirp_count = 0
        self._set_screen("radar")

    def _tick_radar(self, now: float) -> None:
        row = self._find_live_radar_ap()
        running = bool((self._hunt_snapshot or self._safe_hunt_status())
                       .get("running"))
        if row is not None and running:
            try:
                raw = int(row.get("rssi"))
            except (TypeError, ValueError):
                raw = None
            if raw is not None:
                self.radar_found = True
                self.radar_last_seen = now
                if self.radar_rssi is None:
                    self.radar_rssi = raw
                else:
                    self.radar_rssi = int(round(
                        self.radar_rssi * 0.6 + raw * 0.4))
                if self.radar_peak is None or raw > self.radar_peak:
                    self.radar_peak = raw
        elif now - self.radar_last_seen > 9.0 or not running:
            self.radar_found = False
        if (self.radar_found and self.radar_chirp and
                self.radar_rssi is not None and now >= self.radar_next_chirp):
            pct = self._rssi_proximity(self.radar_rssi)
            interval = 1.45 - 1.2 * (pct / 100.0)
            if pct >= 85:
                note = "g6"
            elif pct >= 65:
                note = "e6"
            elif pct >= 45:
                note = "c6"
            elif pct >= 25:
                note = "a5"
            else:
                note = "e5"
            settings = self.service.pet.settings
            if settings.get("sound_enabled", False):
                mode = 0
            elif settings.get("haptics_enabled", False):
                mode = 2
            else:
                mode = 0
            try:
                self.p.play_rtttl("radar:d=32,o=6,b=260:%s" % note, mode)
            except Exception:
                pass
            self.radar_chirp_count += 1
            self.radar_next_chirp = now + interval

    def _wifi_menu_detail(self) -> str:
        hunt = self._hunt_snapshot or self._blank_hunt_status()
        count = len(self._wifi_aps)
        target = hunt.get("target_ssid") or hunt.get("target_mac") or ""
        if count:
            text = f"{count} APs"
            if target:
                text += " · TGT " + str(target)
            return text[:32]
        if not hunt.get("running"):
            return "start HUNT to scan"
        return "scanning..."

    def _find_ap(self, mac: str) -> dict | None:
        key = str(mac or "").lower()
        for row in self._wifi_aps:
            if str(row.get("mac", "")).lower() == key:
                return dict(row)
        return None

    @staticmethod
    def _wifi_detail(ap: dict) -> str:
        ch = ap.get("channel") or 0
        band = ap.get("band") or "?"
        rssi = ap.get("rssi", -100)
        clients = int(ap.get("client_count", 0) or 0)
        status = ""
        if ap.get("handshake"):
            status = " HS"
        elif ap.get("partial"):
            status = " PART"
        if ap.get("target"):
            status += " TGT"
        enc = str(ap.get("encryption") or "").strip()
        if enc:
            status = " " + enc[:6] + status
        return f"ch{ch} {band} {rssi}dBm {clients}c{status}"

    def _ensure_hunt_started(self) -> bool:
        self._refresh_hunt_snapshot()
        if self._hunt_snapshot.get("running"):
            return True
        return self._start_hunt()

    def _do_target_hunt(self, ap: dict, deauth: bool) -> None:
        if not self._ensure_hunt_started():
            self._force_draw = True
            return
        setter = getattr(self.hunt, "set_target", None)
        ok = False
        if callable(setter):
            try:
                ok = bool(setter(dict(ap), deauth=bool(deauth)))
            except TypeError:
                try:
                    ok = bool(setter(dict(ap)))
                except Exception as exc:
                    self.service.message = ("Target lock failed: " + str(exc))[:100]
                    ok = False
            except Exception as exc:
                self.service.message = ("Target lock failed: " + str(exc))[:100]
                ok = False
        self._refresh_hunt_snapshot()
        name = ap.get("ssid") or ap.get("mac") or "AP"
        if ok:
            self.service.message = ((f"Target locked: {name}" if deauth
                                     else f"Watching: {name} (no deauth)"))
            if deauth:
                self.service.hunt_alert(3.0)
        else:
            self.service.message = "Could not lock target."
        self._force_draw = True

    def _do_deauth(self, ap: dict, client_mac: str = "",
                   count: int = 5) -> None:
        if not self._ensure_hunt_started():
            self._force_draw = True
            return
        fn = getattr(self.hunt, "targeted_deauth", None)
        sent = 0
        if callable(fn):
            try:
                sent = int(fn(ap.get("mac", ""), client_mac, count=count) or 0)
            except TypeError:
                try:
                    sent = int(fn(ap.get("mac", ""), client_mac, count) or 0)
                except Exception as exc:
                    self.service.message = ("Deauth failed: " + str(exc))[:100]
                    sent = 0
            except Exception as exc:
                self.service.message = ("Deauth failed: " + str(exc))[:100]
                sent = 0
        self._refresh_hunt_snapshot()
        name = ap.get("ssid") or ap.get("mac") or "AP"
        target = f"client {client_mac}" if client_mac else "AP"
        if sent:
            self.service.hunt_alert(3.0)
            self.service.message = f"Deauth {target} ({sent}x): {name}"[:100]
        elif not self.service.message.startswith("Deauth failed"):
            self.service.message = "Deauth command unavailable."
        self._force_draw = True

    def _ap_handshake_lines(self, ap: dict) -> list[str]:
        mac = ap.get("mac", "")
        ssid = ap.get("ssid") or "[hidden]"
        ch = ap.get("channel") or "-"
        band = ap.get("band") or "?"
        lines = [
            "# Handshake",
            f"SSID {ssid}",
            f"BSSID {mac}",
            f"Channel {ch} {band}",
            f"Status {'CAPTURED' if ap.get('handshake') else ('PARTIAL' if ap.get('partial') else 'NONE')}",
            "",
        ]
        fn = getattr(self.hunt, "handshake_info", None)
        rows = []
        if callable(fn):
            try:
                rows = fn(mac) or []
            except Exception:
                rows = []
        if rows:
            for row in rows[:10]:
                tag = "[partial]" if row.get("partial") else "[full]"
                lines.append(f"{tag} {row.get('name', '?')}")
                if row.get("path"):
                    lines.append("  " + str(row.get("path")))
        else:
            lines.append("No .22000 handshake files for this AP yet.")
        loot = self._hunt_snapshot.get("handshake_dir") or "/root/loot/handshakes"
        lines += ["", "Loot dir:", str(loot)]
        return lines

    def _open_confirm(self, title: str, message: str, callback,
                      return_screen: str | None = None,
                      danger: bool = True) -> None:
        self._confirm_title = title
        self._confirm_message = message
        self._confirm_callback = callback
        self._confirm_return = return_screen or self.screen
        self._confirm_danger = bool(danger)
        self._set_screen("confirm")

    def _close_confirm(self, confirmed: bool) -> None:
        callback = self._confirm_callback
        self._confirm_callback = None
        self.screen = self._confirm_return or "ap"
        self._force_draw = True
        if not confirmed:
            self._tool_pending_kind = ""
            self._tool_pending_ap = None
        if confirmed and callback is not None:
            callback()

    # -- feedback --------------------------------------------------------
    def _feedback(self, kind: str) -> None:
        service = getattr(self, "service", None)
        if service is None:
            return
        settings = service.pet.settings
        sound = bool(settings.get("sound_enabled", False))
        haptics = bool(settings.get("haptics_enabled", False))
        if not (sound or haptics):
            return
        melody = MELODIES.get(kind, MELODIES["train"])
        mode = 1 if (sound and haptics) else (0 if sound else 2)
        try:
            self.p.play_rtttl(melody, mode)
        except Exception:
            pass

    def _apply_pager_settings(self) -> None:
        settings = self.service.pet.settings
        self.idle.configure(
            timeout=int(settings.get("auto_dim_seconds", 60) or 0),
            brightness=int(settings.get("brightness", 70) or 70))
        self.idle.apply()

    # -- rendering helpers ----------------------------------------------
    def _palette(self, snap: dict) -> Palette:
        return HIGH_CONTRAST if snap.get("high_contrast") else NORMAL

    def _text(self, x: int, y: int, text, color: int, size: int = 1) -> None:
        value = ascii_text(text)
        if not value:
            return
        try:
            self.p.draw_text(int(x), int(y), value, color, int(size))
        except Exception:
            pass

    def _width(self, text, size: int = 1) -> int:
        value = ascii_text(text)
        if not value:
            return 0
        try:
            return int(self.p.text_width(value, int(size)))
        except Exception:
            return max(0, (6 * len(value) - 1) * int(size))

    def _text_right(self, x_right: int, y: int, text, color: int,
                    size: int = 1) -> None:
        value = ascii_text(text)
        if not value:
            return
        self._text(int(x_right) - self._width(value, size), y, value, color, size)

    def _text_center(self, cx: int, y: int, text, color: int,
                     size: int = 1) -> None:
        value = ascii_text(text)
        if not value:
            return
        self._text(int(cx) - self._width(value, size) // 2, y, value, color, size)

    def _fit_px(self, text, width: int, size: int = 1) -> str:
        return fit_text(text, max_chars_for_px(width, size))

    def _bar(self, x: int, y: int, w: int, h: int, value: float,
             color: int, pal: Palette) -> None:
        value = max(0.0, min(100.0, float(value)))
        track = pal.panel_hi if pal is not HIGH_CONTRAST else pal.line_soft
        self.p.fill_rect(x, y, w, h, track)
        fill = int(round(w * value / 100.0))
        if fill > 0:
            self.p.fill_rect(x, y, max(1, min(w, fill)), h, color)
        self.p.rect(x, y, w, h, pal.line_soft if pal is not HIGH_CONTRAST
                    else pal.line)

    def _draw_background(self, pal: Palette, snap: dict) -> None:
        path = self.assets.background(snap.get("glow", "standard"),
                                      bool(snap.get("high_contrast")),
                                      companion=snap.get("companion"),
                                      stage=snap.get("stage"))
        self.p.clear(pal.bg)
        if not self.cache.draw(path, 0, 0):
            self.p.fill_rect(0, 0, WIDTH, HEADER_H, pal.panel)
            self.p.hline(0, HEADER_H - 1, WIDTH, pal.line)
            self.p.fill_rect(8, 26, 464, 170, pal.panel)
            self.p.rect(8, 26, 464, 170, pal.line_soft)
            self.p.fill_rect(0, FOOTER_Y, WIDTH, HEIGHT - FOOTER_Y, pal.panel)
            self.p.hline(0, FOOTER_Y, WIDTH, pal.line)

    def _begin_list(self, pal: Palette, snap: dict) -> None:
        self._draw_background(pal, snap)
        self.p.fill_rect(8, 26, 464, 170, pal.panel)
        self.p.rect(8, 26, 464, 170,
                    pal.line if pal is HIGH_CONTRAST else pal.line_soft)

    def _draw_header(self, title: str, right: str, pal: Palette) -> None:
        self._text(8, 4, self._fit_px(title, 300, 2), pal.amber, 2)
        self._text_right(472, 8, self._fit_px(right, 160, 1), pal.dim, 1)

    def _draw_footer(self, left: str, hints: str, pal: Palette,
                     highlight: int | None = None) -> None:
        highlight = highlight if highlight is not None else pal.amber
        hx = 10
        if left:
            label = ascii_text(left)
            box_w = min(230, self._width(label, 1) + 12)
            self.p.fill_rect(8, 203, box_w, 15, pal.panel_hi)
            self.p.rect(8, 203, box_w, 15, highlight)
            self._text(14, 207, fit_text(label, max_chars_for_px(box_w - 10, 1)),
                       highlight, 1)
            hx = 8 + box_w + 10
        remaining = WIDTH - hx - 8
        if hints and remaining > 12:
            self._text(hx, 207, self._fit_px(hints, remaining, 1), pal.dim, 1)

    def _draw_scrollbar(self, pal: Palette, index: int, top: int,
                        count: int, visible: int) -> None:
        if count <= visible:
            return
        x = 467
        y0 = 34
        track_h = 156
        self.p.fill_rect(x, y0, 2, track_h, pal.line_soft)
        thumb_h = max(12, int(track_h * visible / max(1, count)))
        max_top = max(1, count - visible)
        thumb_y = y0 + int((track_h - thumb_h) * max(0, min(top, max_top))
                           / max_top)
        self.p.fill_rect(x, thumb_y, 2, thumb_h, pal.accent)

    @staticmethod
    def _scroll(index: int, top: int, count: int, visible: int):
        if count <= 0:
            return 0, 0
        index = max(0, min(int(index), count - 1))
        if index < top:
            top = index
        elif index >= top + visible:
            top = index - visible + 1
        top = max(0, min(top, max(0, count - visible)))
        return index, top

    # -- screens ---------------------------------------------------------
    def _draw_solar_flare(self, snap: dict, now: float, pal: Palette) -> None:
        if snap.get("stage") not in ("solflare", "sunweaver"):
            return
        if snap.get("high_contrast"):
            return
        cx, cy = 94, 111
        if snap.get("reduce_motion"):
            self.p.circle(cx, cy, 68, pal.amber)
            self.p.circle(cx, cy, 72, pal.amber)
            return
        for index in range(3):
            phase = (now * 0.65 + index / 3.0) % 1.0
            radius = 62 + int(phase * 16)
            self.p.circle(cx, cy, radius,
                          pal.acid if index == 0 else pal.amber)
        for index in range(8):
            angle = now * 0.8 + index * (math.pi / 4.0)
            r0 = 58
            r1 = 66 + int(4 * math.sin(now * 3.0 + index))
            self.p.line(cx + int(math.cos(angle) * r0),
                        cy + int(math.sin(angle) * r0),
                        cx + int(math.cos(angle) * r1),
                        cy + int(math.sin(angle) * r1), pal.amber)

    def _draw_main(self, snap: dict, now: float, pal: Palette) -> None:
        self._draw_background(pal, snap)
        self._draw_solar_flare(snap, now, pal)
        name = str(snap.get("companion_name") or "Cinder")
        path = self.service.visual_path(now)
        if path is None or not self.cache.draw(path, SPRITE_X, SPRITE_Y):
            self._text_center(94, 100, name.upper(), pal.amber, 2)
        x = 198
        self._text(x, 32, name.upper(), pal.text, 2)
        right_tag = str(snap.get("personality", "curious")).upper()
        if snap.get("is_stage_companion"):
            right_tag = (f"{snap.get('stage_label', '').upper()}  " +
                         right_tag)
        self._text_right(464, 36, self._fit_px(right_tag, 190, 1),
                         pal.faint, 1)
        mood = snap.get("mood", "idle").upper()
        self._text(x, 49, "MOOD", pal.faint, 1)
        self._text(x + 38, 49, mood, pal.amber, 1)
        rows = (
            ("HUNGER", snap["hunger"], pal.amber),
            ("ENERGY", snap["energy"], pal.acid),
            ("BOND", snap["bond"], pal.red),
            ("CURIO", snap["curiosity"], pal.blue),
        )
        y = 64
        for label, value, colour in rows:
            self._text(x, y + 1, label, pal.dim, 1)
            self._bar(258, y, 176, 8, value, colour, pal)
            self._text_right(464, y + 1, str(int(value)),
                             pal.text if pal is HIGH_CONTRAST else pal.dim, 1)
            y += 18
        xp_to_next = max(1, int(snap["xp_to_next"]))
        xp_pct = 100.0 * float(snap["xp"]) / xp_to_next
        self._text(x, 141, f"LV {snap['level']}", pal.acid, 1)
        self._bar(238, 140, 142, 8, xp_pct, pal.acid, pal)
        self._text_right(464, 141,
                         f"{snap['xp']}/{xp_to_next}  {snap['ember_bits']}e",
                         pal.dim, 1)
        message = wrap_text(snap.get("message", ""),
                            max_chars_for_px(266, 1), max_lines=2)
        for line_no, line in enumerate(message):
            self._text(x, 155 + line_no * 10, line, pal.dim, 1)
        total_food = sum(int(v) for v in snap.get("food_inventory", {}).values())
        goals = snap.get("goals") or []
        done = len(snap.get("completed_goals") or [])
        hunt = self._hunt_snapshot or self._blank_hunt_status()
        if hunt.get("running"):
            target = hunt.get("target_ssid") or ""
            if target:
                hunt_text = "HUNT TGT %s  %dHS" % (
                    target, int(hunt.get("handshakes", 0) or 0))
            else:
                hunt_text = "HUNTING ch%s  %dAP  %dSTA  %dHS" % (
                    hunt.get("channel") or "*", int(hunt.get("aps", 0) or 0),
                    int(hunt.get("clients", 0) or 0),
                    int(hunt.get("handshakes", 0) or 0))
            hunt_colour = pal.acid
        elif hunt.get("error"):
            hunt_text = "HUNT ERR: " + str(hunt.get("error", ""))
            hunt_colour = pal.red
        elif bool(snap.get("hunt_enabled", True)):
            hunt_text = "HUNT IDLE - B MENU > HUNT"
            hunt_colour = pal.faint
        else:
            hunt_text = "HUNT OFF - B MENU > HUNT"
            hunt_colour = pal.faint
        self._text(x, 177, self._fit_px(hunt_text, 266, 1), hunt_colour, 1)
        self._text(x, 188,
                   f"FOOD {total_food}  GOALS {done}/{len(goals) or 3}  "
                   f"WINS {snap['training_wins']}", pal.faint, 1)
        if snap.get("is_stage_companion"):
            header_title = "CINDER PET"
            header_right = (f"{snap.get('stage_label', '').upper()}  "
                            f"LV {snap['level']}  FOOD {total_food}")
        else:
            header_title = "CINDER PET"
            header_right = (f"LV {snap['level']}  {snap['ember_bits']}e  "
                            f"FOOD {total_food}")
        self._draw_header(header_title, header_right, pal)
        action = self.actions[self.action_index]
        if action == "hunt":
            label = ("STOP HUNT" if self._hunt_snapshot.get("running")
                     else "START HUNT")
        elif action == "roam":
            label = "ROAM"
        else:
            label = ("WAKE" if action == "nap" and snap.get("napping")
                     else action.upper())
        self._draw_footer(f"ACTION {label}",
                          "L/R SWITCH  A DO  B MENU", pal, highlight=pal.amber)

    def _draw_training(self, snap: dict, now: float, pal: Palette) -> None:
        self._draw_background(pal, snap)
        path = self.service.visual_path(now)
        if path is not None:
            self.cache.draw(path, SPRITE_X, SPRITE_Y)
        drone = self.service.drone_visual_path(now)
        if drone is not None:
            self.cache.draw(drone, DRONE_X, DRONE_Y)
        cue = snap.get("cue", "")
        if cue == "strike" and not snap.get("is_stage_companion"):
            self.p.circle(DRONE_X + 40, DRONE_Y + 40, 44, pal.acid)
            self.p.circle(DRONE_X + 40, DRONE_Y + 40, 43, pal.amber)
        self._text(292, 34, "TRAINING", pal.acid, 2)
        self._text_right(464, 38, f"LV {snap['level']}", pal.dim, 1)
        if cue == "result":
            last = self.service._last_result
            cue_text = {"hit": "HIT", "miss": "MISS",
                        "dodge": "DODGE"}.get(last, "MISS")
            cue_color = {"hit": pal.acid, "miss": pal.red,
                         "dodge": pal.blue}.get(last, pal.dim)
        elif cue == "waiting":
            cue_text, cue_color = "WAIT", pal.amber
        elif cue == "strike":
            cue_text, cue_color = "STRIKE!", pal.acid
        elif cue == "done":
            cue_text, cue_color = "ROUND", pal.dim
        else:
            cue_text, cue_color = "READY", pal.dim
        self._text(292, 58, cue_text, cue_color, 3)
        hits = int(snap.get("hits", 0))
        need = max(1, int(snap.get("hits_required", 3)))
        self._bar(292, 90, 160, 8, 100.0 * hits / need, pal.acid, pal)
        self._text(292, 102, f"HITS {hits}/{need}", pal.dim, 1)
        self._text(292, 113, f"WINS {snap.get('training_wins', 0)}",
                   pal.faint, 1)
        lines = wrap_text(snap.get("message", ""),
                          max_chars_for_px(266, 1), max_lines=3)
        for line_no, line in enumerate(lines):
            self._text(198, 136 + line_no * 10, line, pal.dim, 1)
        train_title = ((str(snap.get("companion_name") or "EMBER").upper() +
                        " DRILL") if snap.get("is_stage_companion")
                       else "CINDER PET")
        self._draw_header(train_title,
                          f"TRAINING  {hits}/{need}", pal)
        self._draw_footer("A STRIKE", "L/R DODGE   B STOP", pal,
                          highlight=pal.acid)

    def _menu_items(self, snap: dict) -> list[dict]:
        total_food = sum(int(v) for v in snap.get("food_inventory", {}).values())
        goals = snap.get("goals") or []
        done = len(snap.get("completed_goals") or [])
        napping = bool(snap.get("napping"))
        items = [
            {"label": "Feed", "detail": f"{total_food} items", "key": "feed"},
            {"label": "Train", "detail": "timed strike drill", "key": "train"},
            {"label": "Pet", "detail": "build bond", "key": "pet"},
            {"label": "Play", "detail": "burn energy, gain bond", "key": "play"},
            {"label": "Wake" if napping else "Nap",
             "detail": "wake up" if napping else "restore energy",
             "key": "nap"},
            {"label": "Goals", "detail": f"{done}/{len(goals) or 3} done",
             "key": "goals"},
            {"label": "Journal",
             "detail": f"{len(snap.get('journal') or [])} local entries",
             "key": "journal"},
            {"label": "Looks",
             "detail": (f"{snap.get('stage_label', 'Kindling').lower()} form"
                        if snap.get("is_ember") else
                        f"{snap.get('equipped_cosmetic', 'none')} / "
                        f"{snap.get('equipped_drone', 'ember')}"),
             "key": "looks"},
            {"label": "Companions",
             "detail": f"{snap.get('companion_name', 'Cinder')} active",
             "key": "companions"},
            {"label": "Gallery", "detail": "moods + actions", "key": "gallery"},
            {"label": "Hunt", "detail": self._hunt_menu_detail(),
             "key": "hunt"},
            {"label": "WiFi APs", "detail": self._wifi_menu_detail(),
             "key": "wifi"},
            {"label": "Settings", "detail": "sound, glow, auto-dim",
             "key": "settings"},
            {"label": "Help", "detail": "controls + training", "key": "help"},
            {"label": "Save now", "detail": "atomic local save", "key": "save"},
        ]
        if self.launchers:
            items.append({"label": "Jump to...",
                          "detail": f"{len(self.launchers)} apps",
                          "key": "jump"})
        items.append({"label": "Exit to Pager", "detail": "save + close",
                      "key": "exit"})
        return items

    def _draw_generic_list(self, title: str, items: list[dict], index: int,
                           top: int, pal: Palette, visible: int = 8,
                           footer_left: str = "", hints: str = "",
                           highlight: int | None = None) -> None:
        self._draw_header(title, f"{index + 1}/{max(1, len(items))}" if items
                          else "0/0", pal)
        if not items:
            self._text_center(WIDTH // 2, 100, "No entries.", pal.faint, 2)
            self._draw_footer(footer_left, hints, pal, highlight)
            return
        for slot, item in enumerate(items[top:top + visible]):
            row = top + slot
            y = 32 + slot * 20
            selected = row == index
            if selected:
                self.p.fill_rect(12, y, 450, 19, pal.selected_bg)
                self.p.fill_rect(12, y, 3, 19, pal.amber)
            label_color = pal.selected_fg if selected else pal.text
            detail_color = pal.selected_fg if selected else pal.dim
            detail = ascii_text(item.get("detail", ""))
            detail_w = min(196, len(detail) * 6)
            label_width = 430 - detail_w - 12
            label = fit_text(item.get("label", ""),
                             max_chars_for_px(label_width, 2))
            self._text(22, y + 3, label, label_color, 2)
            if detail:
                self._text_right(456, y + 7,
                                 fit_text(detail, max_chars_for_px(detail_w, 1)),
                                 detail_color, 1)
        self._draw_scrollbar(pal, index, top, len(items), visible)
        self._draw_footer(footer_left, hints, pal, highlight)

    def _food_rows(self) -> list[dict]:
        return self.service.food_items()

    def _draw_food(self, snap: dict, pal: Palette) -> None:
        rows = self._food_rows()
        self._begin_list(pal, snap)
        self._draw_header(
            "FEED " + str(snap.get("companion_name") or "Cinder").upper(),
            f"{self.food_index + 1}/{max(1, len(rows))}"
            if rows else "0/0", pal)
        if not rows:
            self._text_center(WIDTH // 2, 84, "NO FOOD LEFT", pal.amber, 2)
            self._text_center(WIDTH // 2, 112,
                              "Nap, then train to earn a snack.", pal.dim, 1)
            self._draw_footer("", "B BACK", pal)
            return
        visible = 5
        for slot, row in enumerate(rows[self.food_top:self.food_top + visible]):
            index = self.food_top + slot
            y = 30 + slot * 32
            selected = index == self.food_index
            if selected:
                self.p.fill_rect(12, y, 450, 31, pal.selected_bg)
                self.p.fill_rect(12, y, 3, 31, pal.amber)
            label_color = pal.selected_fg if selected else pal.text
            detail_color = pal.selected_fg if selected else pal.dim
            icon = self.assets.food_icon(row["id"])
            if icon is not None:
                self.cache.draw(icon, 18, y)
            self._text(58, y + 4, fit_text(row["name"], 24), label_color, 2)
            effects = [f"+{row['hunger']} HUNGER"]
            if row.get("energy"):
                effects.append(f"+{row['energy']} ENERGY")
            if row.get("bond"):
                effects.append(f"+{row['bond']} BOND")
            detail = "  ".join(effects)
            self._text(58, y + 20, fit_text(detail, max_chars_for_px(340, 1)),
                       detail_color, 1)
            self._text_right(456, y + 9, f"x{row['count']}",
                             pal.acid if not selected else pal.selected_fg, 2)
        self._draw_scrollbar(pal, self.food_index, self.food_top, len(rows),
                             visible)
        self._draw_footer("A FEED", "U/D MOVE   B BACK", pal)

    def _looks_items(self, snap: dict) -> list[dict]:
        if snap.get("is_stage_companion"):
            cid = str(snap.get("companion") or "ember")
            items: list[dict] = []
            unlocked = set(snap.get("unlocked_badges") or [])
            for relic_id, meta in (self.assets.relics_for(cid) or {}).items():
                earned = relic_id in unlocked
                items.append({
                    "label": str(meta.get("name") or relic_id.title()),
                    "detail": "EARNED" if earned else "EVOLVE",
                    "kind": "relic", "id": relic_id, "earned": earned,
                })
            items.append({
                "label": "Evolution Codex",
                "detail": f"{snap.get('stage_label', '')} form",
                "kind": "codex", "id": "codex", "companion": cid,
            })
            return items
        items = [{
            "label": "No cosmetic", "detail": "EQUIPPED"
            if snap.get("equipped_cosmetic") == "none" else "plain ember fox",
            "kind": "cosmetic", "id": "none",
        }]
        for name in COSMETIC_NAMES:
            if name in (snap.get("unlocked_cosmetics") or []):
                items.append({
                    "label": name.title(),
                    "detail": "EQUIPPED"
                    if snap.get("equipped_cosmetic") == name else "unlocked look",
                    "kind": "cosmetic", "id": name,
                })
        for name in DRONE_SKINS:
            if name in (snap.get("unlocked_drone_skins") or []):
                items.append({
                    "label": f"Drone: {name}",
                    "detail": "EQUIPPED"
                    if snap.get("equipped_drone") == name else "practice drone",
                    "kind": "drone", "id": name,
                })
        items.append({
            "label": "Evolution Codex", "detail": "Ember stages",
            "kind": "codex", "id": "codex", "companion": "ember",
        })
        return items

    def _draw_looks(self, snap: dict, pal: Palette) -> None:
        items = self._looks_items(snap)
        self._begin_list(pal, snap)
        name = str(snap.get("companion_name") or "Cinder").upper()
        footer = "A OPEN" if snap.get("is_stage_companion") else "A EQUIP"
        self._draw_generic_list(f"{name} LOOKS", items, self.looks_index,
                                self.looks_top, pal, footer_left=footer,
                                hints="U/D MOVE   B BACK")

    def _gallery_items(self, snap: dict | None = None) -> list[dict]:
        if snap is None:
            snap = self.service.status()
        if snap.get("is_stage_companion"):
            cid = str(snap.get("companion") or "ember")
            stage = str(snap.get("stage_label") or "")
            loops = self.assets.stage_loops(cid) or ("idle",)
            items = [{
                "label": f"{stage}: {name.title()}", "detail": "LOOP",
                "kind": "mood", "id": name,
            } for name in loops]
            items.extend([
                {"label": "Shared: Feed", "detail": "LOOP",
                 "kind": "action", "id": "feeding"},
                {"label": "Shared: Sleep", "detail": "LOOP",
                 "kind": "action", "id": "nap"},
                {"label": "Shared: Train", "detail": "LOOP",
                 "kind": "action", "id": "training"},
                {"label": "Shared: Evolve", "detail": "ONE-SHOT",
                 "kind": "action", "id": "evolve"},
            ])
            return items
        items = [{
            "label": f"Mood: {name.title()}", "detail": "LOOP",
            "kind": "mood", "id": name,
        } for name in MOOD_NAMES]
        items.extend({
            "label": f"Action: {name.replace('_', ' ').title()}",
            "detail": "ONE-SHOT", "kind": "action", "id": name,
        } for name in ACTION_NAMES)
        return items

    def _draw_gallery(self, snap: dict, pal: Palette) -> None:
        items = self._gallery_items(snap)
        self._begin_list(pal, snap)
        self._draw_generic_list("ANIMATION GALLERY", items,
                                self.gallery_index, self.gallery_top, pal,
                                footer_left="A PREVIEW",
                                hints="U/D MOVE   B BACK")

    def _draw_companions(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        rows = self._companion_rows()
        if not rows:
            self._text_center(WIDTH // 2, 96, "NO COMPANIONS", pal.faint, 2)
            self._draw_footer("", "B BACK", pal)
            return
        self.companions_index = max(0, min(self.companions_index,
                                           len(rows) - 1))
        self._draw_header("COMPANIONS",
                          f"{self.companions_index + 1}/{len(rows)}", pal)
        gap = 6
        count = max(1, len(rows))
        card_w = max(120, (WIDTH - 28 - gap * (count - 1)) // count)
        x0 = 14
        y = 30
        h = 156
        for idx, row in enumerate(rows):
            x = x0 + idx * (card_w + gap)
            selected = idx == self.companions_index
            active = bool(row.get("active"))
            self.p.fill_rect(x, y, card_w, h,
                             pal.panel_hi if selected else pal.panel)
            self.p.rect(x, y, card_w, h,
                        pal.amber if selected else pal.line_soft)
            if active:
                self.p.fill_rect(x, y, 3, h, pal.acid)
            active_w = 46 if active else 0
            name = str(row.get("name") or "").upper()
            self._text(x + 8, y + 6,
                       self._fit_px(name, card_w - 16 - active_w, 2),
                       pal.text, 2)
            if active:
                self._text_right(x + card_w - 8, y + 11, "ACTIVE",
                                 pal.acid, 1)
            species = str(row.get("species") or "")
            self._text(x + 8, y + 21,
                       self._fit_px(species, card_w - 16, 1), pal.dim, 1)
            cid = str(row.get("id") or "")
            if cid == "cinder":
                icon = self.assets.icon("cinder")
                icon_xy = (x + (card_w - 32) // 2, y + 48)
            else:
                stage = str(row.get("stage") or "")
                icon = self.assets.codex_preview(cid, stage)
                icon_xy = (x + (card_w - 64) // 2, y + 32)
            if icon is not None:
                self.cache.draw(icon, icon_xy[0], icon_xy[1])
            self._text(x + 8, y + 98, f"LV {row.get('level', 1)}",
                       pal.amber, 2)
            stage_label = str(row.get("stage_label") or
                              ("Fox" if cid == "cinder" else ""))
            self._text_right(x + card_w - 8, y + 103,
                             self._fit_px(stage_label.upper(),
                                          card_w - 64, 1),
                             pal.dim, 1)
            if row.get("is_stage_companion"):
                nxt = str(row.get("next_stage") or "")
                need = int(row.get("next_stage_level", 0) or 0)
                if nxt:
                    next_line = f"NEXT {nxt.upper()} LV{need}"
                else:
                    next_line = "FINAL FORM REACHED"
            else:
                next_line = "FOX FORM"
            self._text_center(x + card_w // 2, y + 115,
                              self._fit_px(next_line, card_w - 12, 1),
                              pal.acid if row.get("next_stage") else pal.faint,
                              1)
            comp = None
            try:
                comp = self.service.companions.get(cid)
            except Exception:
                comp = None
            status = "CURRENT" if active else "RESTING"
            self._text(x + 8, y + 131, status,
                       pal.acid if active else pal.faint, 1)
            if active and comp is not None:
                detail = (f"H{round(comp.hunger)} E{round(comp.energy)} "
                          f"B{round(comp.bond)}")
            else:
                detail = "no decay while away"
            self._text_center(x + card_w // 2, y + 143,
                              self._fit_px(detail, card_w - 12, 1),
                              pal.dim if active else pal.faint, 1)
        self._draw_footer("A SWITCH", "L/R MOVE   B BACK", pal,
                          highlight=pal.amber)

    def _draw_codex(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        companion = str(self.codex_companion or "ember")
        stages = self.assets.stages_for(companion)
        if not stages:
            self._text_center(WIDTH // 2, 96, "NO CODEX DATA", pal.faint, 2)
            self._draw_footer("", "B BACK", pal)
            return
        self.codex_index = max(0, min(self.codex_index, len(stages) - 1))
        reached_stage = self._companion_reached_stage(companion)
        reached = (self.assets.stage_index(companion, reached_stage)
                   if reached_stage else 0)
        self._draw_header("EVOLUTION CODEX",
                          f"{self.codex_index + 1}/{len(stages)}", pal)
        card_w = 144
        gap = 8
        x0 = 16
        y = 30
        h = 102
        for idx, stage in enumerate(stages):
            x = x0 + idx * (card_w + gap)
            selected = idx == self.codex_index
            locked = idx > reached
            self.p.fill_rect(x, y, card_w, h,
                             pal.panel_hi if selected else pal.panel)
            self.p.rect(x, y, card_w, h,
                        pal.amber if selected else pal.line_soft)
            stage_id = str(stage.get("id") or "")
            thumb = self.assets.codex_preview(companion, stage_id,
                                              locked=locked)
            if thumb is not None:
                self.cache.draw(thumb, x + (card_w - 64) // 2, y + 5)
            label = str(stage.get("label") or stage_id).upper()
            colour = (pal.faint if locked else
                      (pal.amber if selected else pal.dim))
            self._text_center(x + card_w // 2, y + 72,
                              self._fit_px(label, card_w - 8, 1), colour, 1)
            self._text_center(x + card_w // 2, y + 82,
                              f"LV {stage.get('min_level', 1)}", pal.dim, 1)
            self._text_center(
                x + card_w // 2, y + 92,
                "LOCKED" if locked else "UNLOCKED",
                pal.red if locked else pal.acid, 1)
        info = stages[self.codex_index]
        locked = self.codex_index > reached
        title = str(info.get("label") or "").upper()
        status = "LOCKED" if locked else "UNLOCKED"
        self._text(18, 136, f"{title} - {status}",
                   pal.red if locked else pal.acid, 1)
        lore = wrap_text(str(info.get("lore") or ""),
                         max_chars_for_px(444, 1), max_lines=3)
        y_line = 147
        for line in lore:
            self._text(18, y_line, line, pal.dim, 1)
            y_line += 10
        perk = str(info.get("perk_label") or "")
        if perk:
            self._text(18, 176, self._fit_px("PERK: " + perk, 444, 1),
                       pal.amber, 1)
        name = str(self.assets.companion_def(companion).get("name") or
                   companion.title())
        reached_label = self.assets.stage_label(companion, reached_stage)
        hit = f"Current {name} form: {reached_label}"
        self._text(18, 186, self._fit_px(hit, 444, 1), pal.faint, 1)
        self._draw_footer("", "L/R STAGE   B BACK", pal)

    def _draw_evolution(self, snap: dict, pal: Palette, now: float) -> None:
        evo = self._evolution_state()
        from_label = str(evo.get("from_label") or "Kindling").upper()
        to_label = str(evo.get("to_label") or "Ember").upper()
        progress = float(evo.get("progress", 0.0) or 0.0)
        reduce_motion = bool(snap.get("reduce_motion"))
        self.p.fill_rect(0, 0, WIDTH, HEIGHT, rgb565(6, 7, 11))
        self.p.fill_rect(0, 0, WIDTH, HEADER_H, pal.panel)
        self.p.hline(0, HEADER_H - 1, WIDTH, pal.line)
        if reduce_motion:
            banner = f"{from_label} -> {to_label}!"
        else:
            banner = f"EVOLUTION! {from_label} -> {to_label}!"
        self._text_center(WIDTH // 2, 2,
                          self._fit_px(banner, 440, 2),
                          pal.acid if not reduce_motion else pal.amber, 2)
        cx, cy = 240, 108
        if reduce_motion:
            self.p.fill_circle(cx, cy, 86, rgb565(36, 28, 34))
            self.p.circle(cx, cy, 86, pal.amber)
            self.p.rect(160, 28, 160, 160, pal.amber)
        else:
            pulse = 0.5 + 0.5 * math.sin(now * 9.0)
            self.p.fill_circle(cx, cy, 92, rgb565(38, 20, 12))
            self.p.circle(cx, cy, 90, pal.amber)
            self.p.circle(cx, cy, 80 + int(4 * pulse), pal.red)
            self.p.circle(cx, cy, 68 + int(3 * pulse), pal.acid)
            for index in range(12):
                angle = now * 1.8 + index * (math.pi / 6.0)
                r0 = 84
                r1 = 100 + int(6 * pulse)
                self.p.line(cx + int(math.cos(angle) * r0),
                            cy + int(math.sin(angle) * r0),
                            cx + int(math.cos(angle) * r1),
                            cy + int(math.sin(angle) * r1),
                            pal.amber if index % 2 == 0 else pal.red)
            if 0.45 <= progress <= 0.72:
                flash = int(10 + 8 * pulse)
                self.p.fill_circle(cx, cy, 58, rgb565(110 + flash,
                                                      58 + flash, 22))
        if reduce_motion:
            self._text_center(
                WIDTH // 2, 17,
                self._fit_px("STATIC EVOLUTION CARD - REDUCE MOTION",
                             436, 1), pal.amber, 1)
        active_cid = snap.get("companion")
        icon = self.assets.companion_icon(active_cid, "evolve")
        if icon is not None:
            self.cache.draw(icon, 16, 30)
        xp_icon = self.assets.companion_icon(active_cid, "xp_crystal")
        if xp_icon is not None:
            self.cache.draw(xp_icon, 432, 30)
        path = self.service.visual_path(now)
        if path is not None:
            self.cache.draw(path, 160, 30)
        else:
            self._text_center(cx, cy - 8, "EVOLVING...", pal.amber, 2)
        self._bar(120, 192, 240, 4, progress * 100.0, pal.acid, pal)
        self._draw_footer("A/B SKIP", "EVOLVING", pal,
                          highlight=pal.amber)

    def _settings_items(self, snap: dict) -> list[dict]:
        def flag(value) -> str:
            return "ON" if value else "OFF"

        auto_dim = int(snap.get("auto_dim_seconds", 60) or 0)
        return [
            {"label": "Personality",
             "detail": str(snap.get("personality", "curious")).upper(),
             "key": "personality"},
            {"label": "Ember glow",
             "detail": str(snap.get("glow", "standard")).upper(),
             "key": "glow"},
            {"label": "Sound", "detail": flag(snap.get("sound_enabled")),
             "key": "sound_enabled"},
            {"label": "Haptics", "detail": flag(snap.get("haptics_enabled")),
             "key": "haptics_enabled"},
            {"label": "Reduce motion", "detail": flag(snap.get("reduce_motion")),
             "key": "reduce_motion"},
            {"label": "High contrast", "detail": flag(snap.get("high_contrast")),
             "key": "high_contrast"},
            {"label": "Care reminders",
             "detail": flag(snap.get("care_reminders_enabled")),
             "key": "care_reminders_enabled"},
            {"label": "Offline progress",
             "detail": flag(snap.get("offline_progress_enabled")),
             "key": "offline_progress_enabled"},
            {"label": "Auto Hunt",
             "detail": flag(snap.get("hunt_enabled", True)),
             "key": "hunt_enabled"},
            {"label": "Auto-dim",
             "detail": "OFF" if auto_dim == 0 else f"{auto_dim}S",
             "key": "auto_dim_seconds"},
            {"label": "Brightness",
             "detail": f"{snap.get('brightness', 70)}%", "key": "brightness"},
            {"label": "Save now", "detail": "atomic local save", "key": "save"},
            {"label": "Back", "detail": "", "key": "back"},
        ]

    def _draw_settings(self, snap: dict, pal: Palette) -> None:
        items = self._settings_items(snap)
        self._begin_list(pal, snap)
        self._draw_generic_list("CINDER PET SETUP", items, self.settings_index,
                                self.settings_top, pal, footer_left="A CHANGE",
                                hints="U/D MOVE   B BACK")

    def _jump_items(self) -> list[dict]:
        items = [{"label": launcher["title"], "detail": "app",
                  "path": launcher["path"]} for launcher in self.launchers]
        items.append({"label": "Back", "detail": "", "path": ""})
        return items

    def _draw_jump(self, snap: dict, pal: Palette) -> None:
        items = self._jump_items()
        self._begin_list(pal, snap)
        self._draw_generic_list("JUMP TO", items, self.jump_index,
                                self.jump_top, pal, footer_left="A OPEN",
                                hints="U/D MOVE   B BACK")

    def _draw_hunt(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        hunt = self._hunt_snapshot or self._blank_hunt_status()
        running = bool(hunt.get("running"))
        error = str(hunt.get("error") or "")
        if running:
            title, colour = "HUNTING", pal.acid
        elif error:
            title, colour = "ERROR", pal.red
        else:
            title, colour = "STOPPED", pal.faint
        self._draw_header("AUTO HUNT",
                          "ON" if running else ("ERROR" if error else "OFF"),
                          pal)
        self._text(20, 34, title, colour, 3)
        uptime = int(hunt.get("uptime", 0) or 0)
        uptime_text = "%02d:%02d" % (uptime // 60, uptime % 60)
        channel = hunt.get("channel") or "-"
        band = hunt.get("band") or ""
        lines = [
            f"IFACE {hunt.get('iface', 'wlan1mon')}   CH {channel} {band}   UP {uptime_text}",
            f"APS {int(hunt.get('aps', 0) or 0)}   CLIENTS {int(hunt.get('clients', 0) or 0)}   PARTIALS {int(hunt.get('partials', 0) or 0)}",
            f"HANDSHAKES {int(hunt.get('handshakes', 0) or 0)} THIS RUN / {int(hunt.get('handshakes_total', 0) or 0)} TOTAL",
            f"DEAUTHS {int(hunt.get('deauths', 0) or 0)}   ASSOC {int(hunt.get('associations', 0) or 0)}   EPOCH {int(hunt.get('epoch', 0) or 0)}",
            f"STATE {hunt.get('state', 'stopped')}   {hunt.get('last_action', '')}",
        ]
        if hunt.get("target_mac"):
            lines.append("TARGET %s  %s  %s" % (
                hunt.get("target_ssid") or "-", hunt.get("target_mac"),
                hunt.get("target_mode") or "hunt"))
        last = hunt.get("last_capture")
        if isinstance(last, dict):
            lines.append("LAST %s  %s  %s" % (
                last.get("ssid") or "-", last.get("ap") or "-",
                last.get("name") or ""))
        else:
            lines.append("LAST no capture this run")
        lines.append("LOOT " + str(hunt.get("handshake_dir") or ""))
        if error:
            lines.append("ERROR " + error)
        y = 62
        for line in lines:
            self._text(20, y, self._fit_px(line, 436, 1),
                       pal.red if line.startswith("ERROR") else pal.dim, 1)
            y += 11
        self._draw_footer(
            "A STOP HUNT" if running else "A START HUNT",
            "B BACK", pal,
            highlight=pal.red if running else pal.acid)

    def _ap_actions(self, ap: dict) -> list[dict]:
        clients = ap.get("clients") or []
        captured = bool(ap.get("handshake"))
        partial = bool(ap.get("partial"))
        can_attack = not captured
        status = "CAPTURED" if captured else ("PARTIAL" if partial else "NO HS")
        hunt = self._hunt_snapshot or self._blank_hunt_status()
        target_mac = str(hunt.get("target_mac") or "")
        target_name = str(hunt.get("target_ssid") or target_mac)
        pmkid_detail = ("CLIENTLESS" if self._tools_ready("pmkid")
                        else "INSTALL ONCE")
        wps_detail = ("WASH+REAVER" if self._tools_ready("wps")
                      else "INSTALL ONCE")
        return [
            {"label": "Target hunt", "detail": "LOCK + DEAUTH",
             "enabled": can_attack,
             "reason": "handshake already captured", "key": "target_hunt"},
            {"label": "Watch AP", "detail": "LOCK  NO DEAUTH",
             "enabled": can_attack,
             "reason": "handshake already captured", "key": "target_watch"},
            {"label": "Deauth AP burst", "detail": "5x BROADCAST",
             "enabled": can_attack,
             "reason": "handshake already captured", "key": "deauth_ap"},
            {"label": "Deauth client",
             "detail": f"{len(clients)} clients" if clients else "no clients",
             "enabled": bool(clients) and can_attack,
             "reason": ("handshake already captured" if not can_attack
                        else "no clients seen"),
             "key": "clients"},
            {"label": "PMKID strike", "detail": pmkid_detail,
             "enabled": True, "reason": "", "key": "pmkid"},
            {"label": "WPS Pixie Dust", "detail": wps_detail,
             "enabled": True, "reason": "", "key": "wps"},
            {"label": "Prey Radar", "detail": "RSSI TRACK",
             "enabled": True, "reason": "", "key": "radar"},
            {"label": "Handshake info", "detail": status,
             "enabled": True, "reason": "", "key": "hs_info"},
            {"label": "Clear target",
             "detail": (target_name[:10] if target_name else "none"),
             "enabled": bool(target_mac), "reason": "no target lock",
             "key": "clear_target"},
        ]

    def _draw_wifi(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        aps = self._wifi_aps
        if not aps:
            self._draw_header("WIFI APs", "0 APs", pal)
            self._text_center(WIDTH // 2, 82, "NO APs FOUND", pal.amber, 2)
            running = bool((self._hunt_snapshot or {}).get("running"))
            if not running:
                self._text_center(WIDTH // 2, 112,
                                  "Start HUNT to scan with PineAP.",
                                  pal.dim, 1)
                left = "A START HUNT"
            else:
                self._text_center(WIDTH // 2, 112,
                                  "Scanning via PineAP recon...",
                                  pal.dim, 1)
                left = ""
            self._draw_footer(left, "B BACK", pal)
            return
        items = [{"label": ap.get("ssid") or "[hidden]",
                  "detail": self._wifi_detail(ap), "ap": ap}
                 for ap in aps]
        self.wifi_index, self.wifi_top = self._scroll(
            self.wifi_index, self.wifi_top, len(items), 8)
        self._draw_generic_list(
            "WIFI APs", items, self.wifi_index, self.wifi_top, pal,
            visible=8, footer_left="A OPEN",
            hints="U/D MOVE   B BACK")

    def _draw_ap(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        ap = self.selected_ap or {}
        if not ap:
            self._text_center(WIDTH // 2, 100, "No AP selected.",
                              pal.faint, 1)
            self._draw_footer("", "B BACK", pal)
            return
        ssid = ap.get("ssid") or "[hidden]"
        captured = bool(ap.get("handshake"))
        partial = bool(ap.get("partial"))
        status = "CAPTURED" if captured else ("PARTIAL" if partial else "NO HS")
        is_target = bool(ap.get("target"))
        self._draw_header("AP ACTIONS", "TARGET" if is_target else status, pal)
        self._text(20, 30, self._fit_px(ssid, 310, 2), pal.text, 2)
        self._text_right(
            456, 35, status,
            pal.acid if captured else (pal.amber if partial else pal.faint), 1)
        mac = ap.get("mac", "-")
        channel = ap.get("channel") or "-"
        band = ap.get("band") or "?"
        rssi = ap.get("rssi", -100)
        enc = ap.get("encryption") or "ENC ?"
        line1 = f"{mac}  CH {channel} {band}  {rssi} dBm  {enc}"
        self._text(20, 46, self._fit_px(line1, 436, 1), pal.dim, 1)
        clients = ap.get("clients") or []
        line2 = (f"CLIENTS {len(clients)}  " +
                 ("TARGET LOCKED" if is_target else "NOT TARGETED"))
        if (self._hunt_snapshot or {}).get("target_mac") and not is_target:
            line2 += "  (TGT ACTIVE)"
        self._text(20, 57, self._fit_px(line2, 436, 1),
                   pal.acid if is_target else pal.faint, 1)
        items = self._ap_actions(ap)
        visible = 7
        self.ap_index, self.ap_top = self._scroll(
            self.ap_index, self.ap_top, len(items), visible)
        for slot in range(visible):
            slot_index = self.ap_top + slot
            if slot_index >= len(items):
                break
            item = items[slot_index]
            y = 70 + slot * 17
            selected = slot_index == self.ap_index
            enabled = bool(item.get("enabled"))
            if selected:
                self.p.fill_rect(12, y, 450, 16, pal.selected_bg)
                self.p.fill_rect(12, y, 3, 16,
                                 pal.amber if enabled else pal.line)
            label_color = (pal.selected_fg if selected else
                           (pal.text if enabled else pal.faint))
            detail_color = (pal.selected_fg if selected else
                            (pal.dim if enabled else pal.red))
            detail = (item.get("detail", "") if enabled
                      else item.get("reason", "unavailable"))
            detail_text = ascii_text(detail)
            detail_w = min(196, len(detail_text) * 6)
            label = fit_text(item.get("label", ""),
                             max_chars_for_px(430 - detail_w - 12, 2))
            self._text(22, y + 1, label, label_color, 2)
            self._text_right(456, y + 5,
                             fit_text(detail_text,
                                      max_chars_for_px(detail_w, 1)),
                             detail_color, 1)
        if len(items) > visible:
            x = 467
            y0 = 70
            track_h = visible * 17 - 2
            self.p.fill_rect(x, y0, 2, track_h, pal.line_soft)
            thumb_h = max(10, int(track_h * visible / max(1, len(items))))
            max_top = max(1, len(items) - visible)
            thumb_y = y0 + int((track_h - thumb_h) *
                               max(0, min(self.ap_top, max_top)) / max_top)
            self.p.fill_rect(x, thumb_y, 2, thumb_h, pal.accent)
        self._draw_footer("A SELECT", "U/D MOVE   B BACK", pal)

    def _draw_clients(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        ap = self.selected_ap or {}
        clients = [dict(row) for row in (ap.get("clients") or [])]
        ssid = ap.get("ssid") or ap.get("mac") or "AP"
        if not clients:
            self._draw_header("CLIENTS", "0", pal)
            self._text_center(WIDTH // 2, 82, "NO CLIENTS SEEN",
                              pal.amber, 2)
            self._text_center(WIDTH // 2, 112,
                              self._fit_px("For " + ssid, 436, 1),
                              pal.dim, 1)
            self._draw_footer("", "B BACK", pal)
            return
        items = []
        for row in clients:
            detail = f"{row.get('rssi', -100)} dBm"
            if row.get("channel"):
                detail += f" ch{row.get('channel')}"
            items.append({"label": row.get("mac", "?"), "detail": detail,
                          "client": row})
        self.client_index, self.client_top = self._scroll(
            self.client_index, self.client_top, len(items), 8)
        self._draw_generic_list("CLIENTS", items, self.client_index,
                                self.client_top, pal, visible=8,
                                footer_left="A DEAUTH",
                                hints="U/D MOVE   B BACK")

    def _draw_confirm(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        self._draw_header("CONFIRM", "ACTIVE", pal)
        colour = pal.red if self._confirm_danger else pal.amber
        self._text(20, 34, self._fit_px(self._confirm_title, 436, 2),
                   colour, 2)
        lines = wrap_text(self._confirm_message,
                          max_chars_for_px(436, 1), max_lines=11)
        y = 62
        for line in lines:
            self._text(20, y, line, pal.dim, 1)
            y += 11
        self._draw_footer("A YES", "B NO", pal, highlight=colour)

    def _draw_tool(self, snap: dict, pal: Palette, now: float) -> None:
        self._begin_list(pal, snap)
        st = self._safe_tool_status()
        kind = str(st.get("kind") or "install")
        phase = str(st.get("phase") or "")
        state = str(st.get("state") or "")
        running = bool(st.get("running"))
        stopping = bool(st.get("stopping"))
        target = st.get("target_ap") or {}
        mac = str(target.get("mac") or target.get("bssid") or "")
        ssid = str(target.get("ssid") or target.get("hostname") or "")
        channel = target.get("channel") or "-"
        band = str(target.get("band") or "")
        if not band or band == "?":
            try:
                ch = int(channel)
                band = "2G" if ch <= 14 else ("5G" if ch <= 177 else "6G")
            except (TypeError, ValueError):
                band = "?"
        if kind == "install":
            title = "INSTALL TOOLS"
            right = ("CANCELLED" if stopping else
                     ("INSTALLING" if running else
                      ("DONE" if state == "done" else "ERROR")))
            target_line = "One-time tool setup"
            detail = "Packages: " + ", ".join(st.get("packages") or [])
        elif kind == "pmkid":
            title = "PMKID STRIKE"
            right = ("STOPPING" if stopping else
                     ("CAPTURING" if phase == "capture" else
                      ("CONVERTING" if phase == "converting" else
                       ("DONE" if state == "done" else "ERROR"))))
            target_line = "%s  %s" % (ssid or "[hidden]", mac or "-")
            detail = "CH %s %s  clientless PMKID capture" % (channel, band)
        else:
            title = "WPS PIXIE DUST"
            phase_label = {"scan": "WPS SCAN", "attack": "PIXIE DUST",
                           "pin": "PIN TO PSK"}.get(phase, "WPS")
            right = ("STOPPING" if stopping else
                     (phase_label if running else
                      ("DONE" if state == "done" else "ERROR")))
            target_line = "%s  %s" % (ssid or "[hidden]", mac or "-")
            detail = "CH %s %s  wash scan + reaver pixie dust" % (
                channel, band)
        self._draw_header(title, right, pal)
        self._text(20, 32, self._fit_px(target_line, 436, 2), pal.text, 2)
        self._text(20, 50, self._fit_px(detail, 436, 1), pal.dim, 1)
        elapsed = int(st.get("elapsed", 0) or 0)
        duration = int(st.get("duration", 0) or 0)
        progress = float(st.get("progress", 0) or 0.0)
        colour = pal.acid if (running or state == "done") else pal.red
        if kind == "install" or duration <= 0:
            x, y, w, h = 20, 64, 436, 12
            self.p.fill_rect(x, y, w, h, pal.panel_hi)
            if running:
                block = 90
                span = max(1, w - block)
                bx = x + int((now * 90.0) % span)
                self.p.fill_rect(bx, y, block, h, colour)
            elif state == "done":
                self.p.fill_rect(x, y, w, h, colour)
            self.p.rect(x, y, w, h, pal.line_soft)
        else:
            self._bar(20, 64, 436, 12, progress, colour, pal)
        if running and duration > 0:
            timer = "ELAPSED %02d:%02d / %02d:%02d   %d%%" % (
                elapsed // 60, elapsed % 60, duration // 60, duration % 60,
                int(progress))
        elif running:
            total = int(st.get("total_elapsed", 0) or 0)
            timer = "ELAPSED %02d:%02d   please wait..." % (
                total // 60, total % 60)
        else:
            timer = "FINISHED"
        self._text(20, 82, self._fit_px(timer, 436, 1), pal.dim, 1)
        pin = str(st.get("pin") or "")
        psk = str(st.get("psk") or "")
        y = 98
        if kind == "wps" and (pin or psk):
            line = "PIN %s  PSK %s" % (pin or "-", psk or "-")
            self._text(20, y, self._fit_px(line, 436, 1), pal.acid, 1)
            y += 12
        note = str(st.get("last_line") or "")
        if stopping:
            note = "Stopping tool and cleaning up radio..."
        if not note:
            note = ("Installing packages from the Pager feed..."
                    if kind == "install" else "Waiting for output...")
        self._text(20, y, self._fit_px("> " + note, 436, 1), pal.amber, 1)
        y += 13
        tail = [str(row) for row in (st.get("log_tail") or [])][-4:]
        for row in tail:
            self._text(20, y, self._fit_px("  " + row, 436, 1), pal.dim, 1)
            y += 10
        if not tail and kind != "install":
            hint = {
                "pmkid": "hcxdumptool captures PMKIDs without any connected client.",
                "wps": "wash checks WPS, then reaver pixie-dusts for PIN and PSK.",
            }.get(kind, "")
            if hint:
                self._text(20, y + 4, self._fit_px(hint, 436, 1),
                           pal.faint, 1)
        if running:
            self._draw_footer("A / B STOP", "STOP CLEANS UP THE RADIO", pal,
                              highlight=pal.red)
        else:
            self._draw_footer("B BACK", "", pal)

    def _draw_radar(self, snap: dict, pal: Palette, now: float) -> None:
        self._begin_list(pal, snap)
        row = self._find_live_radar_ap()
        ap = row or self.selected_ap or {}
        ssid = ap.get("ssid") or self.radar_ssid or "[hidden]"
        mac = str(self.radar_mac or ap.get("mac") or "-")
        channel = ap.get("channel") or "-"
        band = ap.get("band") or "?"
        running = bool((self._hunt_snapshot or {}).get("running"))
        found = bool(self.radar_found and row is not None and running)
        rssi = self.radar_rssi if found else None
        pct = self._rssi_proximity(rssi) if found and rssi is not None else 0
        if found:
            zone = self._radar_zone(pct)
        else:
            zone = "NO SIGNAL" if running else "HUNT OFF"
        if not found:
            colour = pal.faint
        elif pct >= 85:
            colour = pal.acid
        elif pct >= 45:
            colour = pal.amber
        else:
            colour = pal.blue
        self._draw_header("PREY RADAR", self._fit_px(zone, 190, 1), pal)
        cx, cy, radius = 96, 118, 64
        self.p.fill_circle(
            cx, cy, radius,
            pal.panel_hi if pal is not HIGH_CONTRAST else pal.panel)
        for ring in (radius, radius * 2 // 3, radius // 3):
            self.p.circle(cx, cy, ring, pal.line)
        self.p.hline(cx - radius + 5, cy, 2 * radius - 10, pal.line_soft)
        self.p.vline(cx, cy - radius + 5, 2 * radius - 10, pal.line_soft)
        angle = (float(now) * 2.2) % (2.0 * math.pi)
        x1 = cx + int(math.cos(angle) * radius)
        y1 = cy + int(math.sin(angle) * radius)
        self.p.line(cx, cy, x1, y1, colour if found else pal.line_soft)
        trail = angle - 0.32
        self.p.line(cx, cy, cx + int(math.cos(trail) * radius * 0.8),
                    cy + int(math.sin(trail) * radius * 0.8), pal.line)
        if found and rssi is not None:
            dist = 8 + int((radius - 16) * (1.0 - pct / 100.0))
            bx = cx + int(math.cos(angle) * dist)
            by = cy + int(math.sin(angle) * dist)
            self.p.circle(bx, by, 8 if pct >= 65 else 6, colour)
            self.p.fill_circle(bx, by, 4 if pct < 65 else 5, colour)
        else:
            self._text_center(cx, cy - 3, "NO SIGNAL", pal.faint, 1)
        self.p.fill_circle(cx, cy, 2, pal.text)
        self._text(182, 32, self._fit_px(ssid, 278, 2), pal.text, 2)
        self._text(182, 50, self._fit_px(
            "%s  CH %s %s" % (mac, channel, band), 278, 1), pal.dim, 1)
        rssi_text = ("%d dBm" % rssi) if (found and rssi is not None) else "-- dBm"
        self._text(182, 64, rssi_text, colour, 3)
        self._text_right(458, 72, zone, colour, 2)
        peak_text = ("PEAK %d dBm" % self.radar_peak
                     if self.radar_peak is not None else "PEAK --")
        pct_text = "%d%%" % pct if found else "--%"
        self._text(182, 94, pct_text + "   " + peak_text, colour, 2)
        heights = (12, 20, 28, 36, 44)
        lit = 0 if not found else max(1, min(5, int(math.ceil(pct / 20.0))))
        bx = 184
        bw = 30
        gap = 7
        base = 152
        for idx, height in enumerate(heights):
            x = bx + idx * (bw + gap)
            y0 = base - height
            self.p.fill_rect(x, y0, bw, height, pal.panel_hi)
            if idx < lit:
                self.p.fill_rect(x, y0, bw, height, colour)
            self.p.rect(x, y0, bw, height, pal.line_soft)
        if not running:
            self._text(182, 162, "Start HUNT for live RSSI samples.",
                       pal.faint, 1)
        else:
            self._text(182, 162, "Move slowly - closer is stronger.",
                       pal.faint, 1)
        self._draw_footer("A CHIRP ON" if self.radar_chirp else "A CHIRP OFF",
                          "B BACK", pal,
                          highlight=pal.acid if self.radar_chirp else pal.faint)

    def _wrapped_text(self) -> list[str]:
        key = tuple(self.text_lines)
        if (self._wrapped_text_cache is not None
                and self._wrapped_text_cache[0] == key):
            return self._wrapped_text_cache[1]
        wrapped: list[str] = []
        width_chars = max_chars_for_px(448, 1)
        for raw in self.text_lines:
            if not raw:
                wrapped.append("")
                continue
            for line in wrap_text(raw, width_chars):
                wrapped.append(line)
        self._wrapped_text_cache = (key, wrapped)
        return wrapped

    def _draw_text_screen(self, snap: dict, pal: Palette) -> None:
        self._begin_list(pal, snap)
        lines = self._wrapped_text()
        visible = 16
        max_scroll = max(0, len(lines) - visible)
        self.text_scroll = max(0, min(self.text_scroll, max_scroll))
        self._draw_header(self.text_title,
                          f"{self.text_scroll + 1}/{max(1, len(lines))}", pal)
        if not lines:
            self._text_center(WIDTH // 2, 100, "Nothing to show.", pal.faint, 1)
        for slot, line in enumerate(lines[self.text_scroll:self.text_scroll + visible]):
            if line.startswith("#"):
                colour = pal.amber
            elif line.startswith("["):
                colour = pal.acid
            else:
                colour = pal.text if pal is HIGH_CONTRAST else pal.dim
            self._text(18, 32 + slot * 10, line, colour, 1)
        if max_scroll > 0:
            x = 467
            self.p.fill_rect(x, 34, 2, 156, pal.line_soft)
            thumb_h = max(12, int(156 * visible / max(1, len(lines))))
            thumb_y = 34 + int((156 - thumb_h) * self.text_scroll / max_scroll)
            self.p.fill_rect(x, thumb_y, 2, thumb_h, pal.accent)
        self._draw_footer("", "U/D SCROLL  L/R PAGE  B BACK", pal)

    # -- top level render ------------------------------------------------
    def _draw_current(self, now: float) -> None:
        self._refresh_hunt_snapshot()
        snap = self.service.status()
        pal = self._palette(snap)
        if self.screen == "main":
            if snap.get("training"):
                self._draw_training(snap, now, pal)
            else:
                self._draw_main(snap, now, pal)
        elif self.screen == "menu":
            items = self._menu_items(snap)
            self._begin_list(pal, snap)
            self._draw_generic_list("MENU", items, self.menu_index,
                                    self.menu_top, pal,
                                    footer_left="A SELECT",
                                    hints="U/D MOVE   B BACK")
        elif self.screen == "food":
            self._draw_food(snap, pal)
        elif self.screen == "looks":
            self._draw_looks(snap, pal)
        elif self.screen == "companions":
            self._draw_companions(snap, pal)
        elif self.screen == "codex":
            self._draw_codex(snap, pal)
        elif self.screen == "evolution":
            self._draw_evolution(snap, pal, now)
        elif self.screen == "gallery":
            self._draw_gallery(snap, pal)
        elif self.screen == "settings":
            self._draw_settings(snap, pal)
        elif self.screen == "hunt":
            self._draw_hunt(snap, pal)
        elif self.screen == "wifi":
            self._draw_wifi(snap, pal)
        elif self.screen == "ap":
            self._draw_ap(snap, pal)
        elif self.screen == "clients":
            self._draw_clients(snap, pal)
        elif self.screen == "tool":
            self._draw_tool(snap, pal, now)
        elif self.screen == "radar":
            self._draw_radar(snap, pal, now)
        elif self.screen == "confirm":
            self._draw_confirm(snap, pal)
        elif self.screen == "text":
            self._draw_text_screen(snap, pal)
        elif self.screen == "jump":
            self._draw_jump(snap, pal)
        self._update_leds(snap, now)

    def _signature(self, now: float) -> tuple:
        snap = self.service.status()
        visual = str(self.service.visual_path(now))
        hunt = self._hunt_snapshot or self._blank_hunt_status()
        base = (
            self.screen, self.idle.asleep, visual,
            bool(hunt.get("running")), str(hunt.get("error") or ""),
            int(hunt.get("aps", 0) or 0), int(hunt.get("clients", 0) or 0),
            int(hunt.get("handshakes", 0) or 0),
            int(hunt.get("handshakes_total", 0) or 0),
            int(hunt.get("epoch", 0) or 0), int(hunt.get("channel", 0) or 0),
            str(hunt.get("band") or ""), int(hunt.get("uptime", 0) or 0),
            str(hunt.get("state") or ""), str(hunt.get("last_action") or ""),
            str(hunt.get("target_mac") or ""),
            str(hunt.get("target_ssid") or ""),
            str(hunt.get("target_mode") or ""),
            snap.get("mood"), snap.get("napping"), snap.get("message"),
            snap.get("hunger"), snap.get("energy"), snap.get("bond"),
            snap.get("curiosity"), snap.get("level"), snap.get("xp"),
            snap.get("xp_to_next"), snap.get("ember_bits"),
            snap.get("training_wins"), snap.get("training"),
            snap.get("cue"), self.service._last_result,
            snap.get("hits"), snap.get("hits_required"),
            snap.get("glow"), snap.get("high_contrast"),
            snap.get("companion"), snap.get("companion_name"),
            snap.get("stage"), snap.get("stage_label"),
            snap.get("pending_evolution"), snap.get("evolution_active"),
            tuple(snap.get("unlocked_badges") or []),
            snap.get("equipped_cosmetic"), snap.get("equipped_drone"),
            tuple(sorted((str(k), str(v)) for k, v in
                         self.service.pet.settings.items())),
            tuple(sorted(snap.get("food_inventory", {}).items())),
            len(snap.get("completed_goals") or []),
            len(snap.get("journal") or []),
        )
        if self.screen == "main":
            extra = (self.action_index,
                     str(self.service.drone_visual_path(now))
                     if snap.get("training") else "")
        elif self.screen == "menu":
            extra = (self.menu_index, self.menu_top,
                     tuple((i["label"], i["detail"])
                           for i in self._menu_items(snap)))
        elif self.screen == "food":
            extra = (self.food_index, self.food_top,
                     tuple((r["id"], r["count"]) for r in self._food_rows()))
        elif self.screen == "looks":
            extra = (self.looks_index, self.looks_top,
                     tuple((i["label"], i["detail"])
                           for i in self._looks_items(snap)))
        elif self.screen == "companions":
            extra = (self.companions_index,
                     tuple((r.get("id"), r.get("level"), r.get("stage"),
                            bool(r.get("active")))
                           for r in self._companion_rows()))
        elif self.screen == "codex":
            extra = (self.codex_index, self.codex_companion,
                     self._companion_reached_stage(self.codex_companion))
        elif self.screen == "evolution":
            evo = self._evolution_state()
            extra = (evo.get("from_stage"), evo.get("to_stage"),
                     int(float(evo.get("progress", 0) or 0) * 100),
                     bool(snap.get("reduce_motion")),
                     int(now * 10) % 1000)
        elif self.screen == "gallery":
            extra = (self.gallery_index, self.gallery_top,
                     tuple((i["label"], i["detail"])
                           for i in self._gallery_items(snap)))
        elif self.screen == "settings":
            extra = (self.settings_index, self.settings_top,
                     tuple((i["label"], i["detail"])
                           for i in self._settings_items(snap)))
        elif self.screen == "text":
            extra = (self.text_title, self.text_scroll,
                     len(self._wrapped_text()))
        elif self.screen == "hunt":
            extra = (self.hunt_index if hasattr(self, "hunt_index") else 0,)
        elif self.screen in ("wifi", "ap", "clients"):
            wifi_key = tuple(
                (str(ap.get("mac", "")), str(ap.get("ssid", "")),
                 int(ap.get("channel", 0) or 0),
                 int(ap.get("rssi", -100) or -100),
                 int(ap.get("client_count", 0) or 0),
                 bool(ap.get("handshake")), bool(ap.get("partial")),
                 bool(ap.get("target")))
                for ap in self._wifi_aps)
            if self.screen == "wifi":
                extra = (self.wifi_index, self.wifi_top, wifi_key)
            else:
                selected_mac = str((self.selected_ap or {}).get("mac", ""))
                client_key = tuple(
                    (str(row.get("mac", "")), row.get("rssi", -100),
                     row.get("channel", 0))
                    for row in ((self.selected_ap or {}).get("clients") or []))
                extra = (self.ap_index, self.ap_top, self.client_index,
                         self.client_top, selected_mac, wifi_key, client_key)
        elif self.screen == "tool":
            tool = self._safe_tool_status()
            extra = (tool.get("kind"), tool.get("phase"), tool.get("state"),
                     bool(tool.get("running")), bool(tool.get("stopping")),
                     int(tool.get("elapsed", 0) or 0),
                     int(tool.get("total_elapsed", 0) or 0),
                     int(float(tool.get("progress", 0) or 0)),
                     str(tool.get("last_line") or ""),
                     tuple(str(x) for x in (tool.get("log_tail") or [])),
                     str(tool.get("pin") or ""), str(tool.get("psk") or ""),
                     int(now * 8) % 1000)
        elif self.screen == "radar":
            extra = (self.radar_mac, self.radar_rssi, self.radar_peak,
                     bool(self.radar_found), bool(self.radar_chirp),
                     int(now * 10) % 1000)
        elif self.screen == "confirm":
            extra = (self._confirm_title, self._confirm_message,
                     self._confirm_return, self._confirm_danger)
        elif self.screen == "jump":
            extra = (self.jump_index, self.jump_top)
        else:
            extra = ()
        return base + (extra,)

    def _maybe_render(self, now: float) -> None:
        sig = self._signature(now)
        if (self._force_draw or sig != self._last_sig
                or now - self._last_draw >= 1.0):
            self._draw_current(now)
            try:
                self.p.flip()
            except Exception:
                pass
            self._last_sig = sig
            self._last_draw = now
            self._force_draw = False

    def render_now(self, now: float | None = None) -> None:
        now = self.clock() if now is None else now
        self._refresh_hunt_snapshot()
        self._draw_current(now)
        try:
            self.p.flip()
        except Exception:
            pass
        self._last_sig = self._signature(now)
        self._last_draw = now
        self._force_draw = False

    # -- LEDs ------------------------------------------------------------
    def _update_leds(self, snap: dict, now: float) -> None:
        if self.idle.asleep:
            return
        if self.screen == "evolution":
            directions = ("up", "down", "left", "right")
            try:
                if snap.get("reduce_motion"):
                    for direction in directions:
                        self.p.led_dpad(direction, 0x5A3416)
                else:
                    pos = int(now * 8.0) % len(directions)
                    for idx, direction in enumerate(directions):
                        if idx == pos:
                            colour = 0xFFE08A
                        elif idx == (pos - 1) % len(directions):
                            colour = 0xC86A1E
                        else:
                            colour = 0x1E1008
                        self.p.led_dpad(direction, colour)
                self._led_color = None
            except Exception:
                pass
            return
        if self.screen == "radar":
            row = self._find_live_radar_ap()
            running = bool((self._hunt_snapshot or {}).get("running"))
            found = bool(self.radar_found and row is not None and running)
            pct = (self._rssi_proximity(self.radar_rssi)
                   if found and self.radar_rssi is not None else 0)
            if not found:
                colour = 0x162030
            else:
                if pct >= 85:
                    base = (0xFF, 0x3A, 0x2A)
                elif pct >= 65:
                    base = (0xFF, 0x7A, 0x1F)
                elif pct >= 45:
                    base = (0xFF, 0xB0, 0x20)
                elif pct >= 25:
                    base = (0x00, 0xCF, 0xFF)
                else:
                    base = (0x2A, 0x6C, 0xFF)
                speed = 2.0 + 8.0 * (pct / 100.0)
                pulse = 0.35 + 0.65 * (0.5 + 0.5 * math.sin(now * speed))
                colour = ((int(base[0] * pulse) << 16) |
                          (int(base[1] * pulse) << 8) |
                          int(base[2] * pulse))
            if colour != self._led_color:
                try:
                    for direction in ("up", "down", "left", "right"):
                        self.p.led_dpad(direction, colour)
                    self._led_color = colour
                except Exception:
                    pass
            return
        if snap.get("training"):
            cue = snap.get("cue")
            if cue == "strike":
                colour = 0x9CFF3A
            elif cue == "result":
                colour = {"hit": 0x39FF14, "miss": 0xFF2A2A,
                          "dodge": 0x00CFFF}.get(
                              self.service._last_result, 0xB46A24)
            else:
                colour = 0x9A6A22
        elif snap.get("is_stage_companion"):
            stage = snap.get("stage", "")
            cid = snap.get("companion", "")
            if stage in ("solflare", "sunweaver"):
                base = ((0xFF, 0xC8, 0x3A) if stage == "solflare"
                        else (0xFF, 0xD2, 0x5A))
                pulse = (0.62 + 0.38 * (0.5 + 0.5 * math.sin(now * 3.0))
                         if not snap.get("reduce_motion") else 0.86)
                colour = ((int(base[0] * pulse) << 16) |
                          (int(base[1] * pulse) << 8) |
                          int(base[2] * pulse))
            elif cid == "flicker":
                colour = (0xC86A28 if stage == "sparklet" else 0xF06A22)
            elif stage == "ember":
                colour = 0xE8661E
            else:
                colour = 0xC8641E
        else:
            colour = MOOD_LEDS.get(snap.get("mood", "idle"), 0x7A451C)
        if colour != self._led_color:
            try:
                for direction in ("up", "down", "left", "right"):
                    self.p.led_dpad(direction, colour)
                self._led_color = colour
            except Exception:
                pass

    # -- navigation ------------------------------------------------------
    def _set_screen(self, screen: str) -> None:
        self.screen = screen
        self._force_draw = True

    def _run_main_action(self) -> None:
        action = self.actions[self.action_index]
        if action == "hunt":
            running = bool((self._hunt_snapshot or {}).get("running"))
            self._set_hunt_enabled(not running)
        elif action == "feed":
            self.service.feed_favourite()
        elif action == "train":
            self.service.start_training()
        elif action == "pet":
            self.service.petting()
        elif action == "play":
            self.service.play()
        elif action == "roam":
            self.service.roam()
        elif action == "pounce":
            self.service.pounce()
        elif action == "nap":
            self.service.nap()
        self._force_draw = True

    def _open_text(self, title: str, lines: list[str],
                   return_screen: str = "menu") -> None:
        self.text_title = title
        self.text_lines = list(lines)
        self.text_scroll = 0
        self.text_return = return_screen
        self._wrapped_text_cache = None
        self._set_screen("text")

    def _activate_menu_key(self, key: str) -> None:
        service = self.service
        if key == "feed":
            self.food_index = 0
            self.food_top = 0
            self._set_screen("food")
        elif key == "train":
            service.start_training()
            self._set_screen("main")
        elif key == "pet":
            service.petting()
            self._set_screen("main")
        elif key == "play":
            service.play()
            self._set_screen("main")
        elif key == "nap":
            service.nap()
            self._set_screen("main")
        elif key == "goals":
            self._open_text(
                f"{service.display_name().upper()} GOALS", service.goal_lines())
        elif key == "journal":
            self._open_text("MILESTONE JOURNAL", service.journal_lines())
        elif key == "looks":
            self.looks_index = 0
            self.looks_top = 0
            self._set_screen("looks")
        elif key == "companions":
            rows = self._companion_rows()
            self.companions_index = next(
                (idx for idx, row in enumerate(rows) if row.get("active")), 0)
            self.companions_top = 0
            self._set_screen("companions")
        elif key == "gallery":
            self.gallery_index = 0
            self.gallery_top = 0
            self._set_screen("gallery")
        elif key == "hunt":
            self._refresh_hunt_snapshot()
            self._set_screen("hunt")
        elif key == "wifi":
            self.wifi_index = 0
            self.wifi_top = 0
            self._refresh_hunt_snapshot()
            self._set_screen("wifi")
        elif key == "settings":
            self.settings_index = 0
            self.settings_top = 0
            self._set_screen("settings")
        elif key == "help":
            self._open_text("HOW TO PLAY", self._help_lines())
        elif key == "save":
            service.save()
            service.message = f"{service.display_name()} saved."
            self._set_screen("main")
        elif key == "jump":
            self.jump_index = 0
            self.jump_top = 0
            self._set_screen("jump")
        elif key == "exit":
            service.save()
            self.exit_code = 0
            self.running = False

    def _change_setting(self, key: str) -> None:
        service = self.service
        settings = service.pet.settings
        snap = service.status()
        if key == "personality":
            order = ("curious", "bold", "mellow")
            current = snap.get("personality", "curious")
            nxt = order[(order.index(current) + 1) % len(order)] \
                if current in order else order[0]
            service.set_personality(nxt)
        elif key == "glow":
            order = ("low", "standard", "high")
            current = snap.get("glow", "standard")
            nxt = order[(order.index(current) + 1) % len(order)] \
                if current in order else "standard"
            service.set_glow(nxt)
        elif key in ("sound_enabled", "reduce_motion", "high_contrast",
                     "care_reminders_enabled", "offline_progress_enabled"):
            new_value = not bool(settings.get(key))
            service.set_flag(key, new_value)
            if key == "sound_enabled" and not new_value:
                try:
                    self.p.stop_audio()
                except Exception:
                    pass
        elif key == "haptics_enabled":
            service.set_pager_setting("haptics_enabled",
                                      not bool(settings.get(key)))
        elif key == "hunt_enabled":
            self._set_hunt_enabled(
                not bool(settings.get("hunt_enabled", True)))
            return
        elif key == "auto_dim_seconds":
            current = int(settings.get("auto_dim_seconds", 60) or 0)
            idx = (AUTO_DIM_CHOICES.index(current)
                   if current in AUTO_DIM_CHOICES else 2)
            nxt = AUTO_DIM_CHOICES[(idx + 1) % len(AUTO_DIM_CHOICES)]
            service.set_pager_setting("auto_dim_seconds", nxt)
            self.idle.configure(timeout=nxt)
        elif key == "brightness":
            current = int(settings.get("brightness", 70) or 70)
            idx = (BRIGHTNESS_CHOICES.index(current)
                   if current in BRIGHTNESS_CHOICES else 2)
            nxt = BRIGHTNESS_CHOICES[(idx + 1) % len(BRIGHTNESS_CHOICES)]
            service.set_pager_setting("brightness", nxt)
            self.idle.configure(brightness=nxt)
        elif key == "save":
            service.save()
            service.message = f"{service.display_name()} saved."
            self._set_screen("main")
        elif key == "back":
            self._set_screen("menu")
        self._force_draw = True

    def _scroll_screen(self, pressed: int, step: int = 1) -> bool:
        delta = 0
        if pressed & self.p.BTN_UP:
            delta = -step
        elif pressed & self.p.BTN_DOWN:
            delta = step
        return delta != 0

    def handle_button(self, pressed: int, now: float | None = None) -> None:
        if not pressed:
            return
        service = self.service
        snap = service.status()
        if snap.get("training"):
            if pressed & (self.p.BTN_B | self.p.BTN_POWER):
                service.stop_training()
            elif pressed & self.p.BTN_A:
                service.strike()
            elif pressed & (self.p.BTN_LEFT | self.p.BTN_RIGHT |
                            self.p.BTN_UP | self.p.BTN_DOWN):
                service.dodge()
            self._force_draw = True
            return
        if self.screen == "evolution":
            if pressed & (self.p.BTN_A | self.p.BTN_B | self.p.BTN_POWER):
                service.finish_evolution()
                target = self.evolution_return or "main"
                self.evolution_return = "main"
                self._set_screen(target if target != "evolution" else "main")
            return
        if self.screen == "main":
            if pressed & (self.p.BTN_B | self.p.BTN_POWER):
                self._set_screen("menu")
            elif pressed & self.p.BTN_A:
                self._run_main_action()
            elif pressed & self.p.BTN_LEFT:
                self.action_index = (self.action_index - 1) % len(self.actions)
                self._force_draw = True
            elif pressed & self.p.BTN_RIGHT:
                self.action_index = (self.action_index + 1) % len(self.actions)
                self._force_draw = True
            elif pressed & self.p.BTN_UP:
                self.action_index = (self.action_index - 1) % len(self.actions)
                self._force_draw = True
            elif pressed & self.p.BTN_DOWN:
                self.action_index = (self.action_index + 1) % len(self.actions)
                self._force_draw = True
            return
        back = bool(pressed & (self.p.BTN_B | self.p.BTN_POWER))
        if self.screen == "companions":
            if back:
                self._set_screen("menu")
                return
            rows = self._companion_rows()
            if not rows:
                return
            if pressed & (self.p.BTN_LEFT | self.p.BTN_UP |
                          self.p.BTN_RIGHT | self.p.BTN_DOWN):
                delta = (-1 if pressed & (self.p.BTN_LEFT | self.p.BTN_UP)
                         else 1)
                self.companions_index = ((self.companions_index + delta) %
                                         len(rows))
                self._force_draw = True
                return
            if pressed & self.p.BTN_A:
                row = rows[max(0, min(self.companions_index, len(rows) - 1))]
                if row.get("active"):
                    service.message = f"{row.get('name', 'Companion')} is already active."
                    self._force_draw = True
                    return
                if service.select_companion(str(row.get("id") or "")):
                    self._apply_companion_actions(reset=True)
                    self.looks_index = 0
                    self.looks_top = 0
                    self.gallery_index = 0
                    self.gallery_top = 0
                    self.food_index = 0
                    self.food_top = 0
                    self.codex_index = 0
                    self.codex_companion = (
                        self.service.active_companion
                        if self.service.is_stage_companion() else "ember")
                    self._led_color = None
                    self._force_draw = True
                    self._set_screen("main")
                return
            return
        if self.screen == "codex":
            if back:
                self._set_screen("looks")
                return
            stages = self.assets.ember_stages_list
            if stages and pressed & (self.p.BTN_LEFT | self.p.BTN_UP |
                                     self.p.BTN_RIGHT | self.p.BTN_DOWN):
                delta = (-1 if pressed & (self.p.BTN_LEFT | self.p.BTN_UP)
                         else 1)
                self.codex_index = ((self.codex_index + delta) % len(stages))
                self._force_draw = True
            return
        if self.screen == "confirm":
            if pressed & self.p.BTN_A:
                self._close_confirm(True)
            elif back:
                self._close_confirm(False)
            return
        if self.screen == "tool":
            st = self._safe_tool_status()
            if pressed & (self.p.BTN_A | self.p.BTN_B | self.p.BTN_POWER):
                if bool(st.get("running")):
                    stopper = getattr(self.tools, "stop", None)
                    if callable(stopper):
                        try:
                            stopper()
                        except Exception:
                            pass
                    self.service.message = "Stopping tool..."
                    self._force_draw = True
                else:
                    self._set_screen("ap")
            return
        if self.screen == "radar":
            if back:
                self._set_screen("ap")
                return
            if pressed & self.p.BTN_A:
                self.radar_chirp = not self.radar_chirp
                self.radar_next_chirp = self.clock()
                self._force_draw = True
            return
        if self.screen == "hunt":
            if back:
                self._set_screen("menu")
                return
            if pressed & self.p.BTN_A:
                running = bool((self._hunt_snapshot or {}).get("running"))
                self._set_hunt_enabled(not running)
            return
        if self.screen == "wifi":
            aps = self._wifi_aps
            if back:
                self._set_screen("menu")
                return
            if not aps:
                if (pressed & self.p.BTN_A and
                        not bool((self._hunt_snapshot or {}).get("running"))):
                    self._start_hunt()
                return
            if self._scroll_screen(pressed, 1):
                delta = -1 if pressed & self.p.BTN_UP else 1
                self.wifi_index, self.wifi_top = self._scroll(
                    self.wifi_index + delta, self.wifi_top, len(aps), 8)
                self._force_draw = True
                return
            if pressed & self.p.BTN_A:
                self.wifi_index, self.wifi_top = self._scroll(
                    self.wifi_index, self.wifi_top, len(aps), 8)
                self.selected_ap = dict(aps[self.wifi_index])
                self.ap_index = 0
                self.ap_top = 0
                self._set_screen("ap")
            return
        if self.screen == "ap":
            if back:
                self._set_screen("wifi")
                return
            ap = self.selected_ap or {}
            items = self._ap_actions(ap)
            if self._scroll_screen(pressed, 1):
                delta = -1 if pressed & self.p.BTN_UP else 1
                self.ap_index = max(0, min(len(items) - 1,
                                          self.ap_index + delta))
                self._force_draw = True
                return
            if pressed & self.p.BTN_A:
                if not items:
                    return
                item = items[max(0, min(self.ap_index, len(items) - 1))]
                if not item.get("enabled"):
                    self.service.message = (item.get("reason") or
                                            "Unavailable")[:100]
                    self._force_draw = True
                    return
                key = item.get("key")
                ssid = ap.get("ssid") or ap.get("mac") or "AP"
                mac = ap.get("mac", "")
                channel = ap.get("channel") or "-"
                if key == "target_hunt":
                    self._open_confirm(
                        "Target hunt",
                        f"Lock Auto Hunt on {ssid} ({mac}) channel {channel} "
                        "and send targeted deauth bursts until a handshake is "
                        "captured?\n\nActive WiFi disruption - authorized "
                        "networks only.",
                        lambda: self._do_target_hunt(ap, True),
                        return_screen="ap", danger=True)
                elif key == "target_watch":
                    self._open_confirm(
                        "Watch AP",
                        f"Focus channel/BSSID on {ssid} ({mac}) and watch for "
                        "handshakes without sending deauth frames?",
                        lambda: self._do_target_hunt(ap, False),
                        return_screen="ap", danger=False)
                elif key == "deauth_ap":
                    self._open_confirm(
                        "Deauth AP burst",
                        f"Send 5 broadcast deauth frames to {ssid} ({mac}) on "
                        f"channel {channel}?\n\nActive WiFi disruption - "
                        "authorized networks only.",
                        lambda: self._do_deauth(ap, "", 5),
                        return_screen="ap", danger=True)
                elif key == "clients":
                    self.client_index = 0
                    self.client_top = 0
                    self._set_screen("clients")
                elif key == "pmkid":
                    self._open_confirm(
                        "PMKID strike",
                        f"Run a clientless PMKID capture on {ssid} ({mac}) "
                        f"channel {channel}? Auto Hunt pauses while "
                        "hcxdumptool owns wlan1mon; captures save to the "
                        "handshake loot folder.\n\nActive WiFi capture - "
                        "authorized networks only.",
                        lambda: self._request_pmkid(ap),
                        return_screen="ap", danger=True)
                elif key == "wps":
                    self._open_confirm(
                        "WPS Pixie Dust",
                        f"Scan {ssid} ({mac}) channel {channel} for WPS, then "
                        "run reaver pixie-dust PIN/PSK recovery? Auto Hunt "
                        "pauses while wash/reaver own wlan1mon.\n\nActive "
                        "WiFi testing - authorized networks only.",
                        lambda: self._request_wps(ap),
                        return_screen="ap", danger=True)
                elif key == "radar":
                    self._enter_radar(ap)
                    return
                elif key == "hs_info":
                    self._open_text("HANDSHAKE INFO",
                                    self._ap_handshake_lines(ap),
                                    return_screen="ap")
                elif key == "clear_target":
                    clearer = getattr(self.hunt, "clear_target", None)
                    if callable(clearer):
                        try:
                            clearer()
                        except Exception as exc:
                            self.service.message = ("Clear target failed: "
                                                    + str(exc))[:100]
                    self._refresh_hunt_snapshot()
                    self.service.message = "Target cleared."
                    self._force_draw = True
            return
        if self.screen == "clients":
            if back:
                self._set_screen("ap")
                return
            ap = self.selected_ap or {}
            clients = [dict(row) for row in (ap.get("clients") or [])]
            if not clients:
                return
            if self._scroll_screen(pressed, 1):
                delta = -1 if pressed & self.p.BTN_UP else 1
                self.client_index, self.client_top = self._scroll(
                    self.client_index + delta, self.client_top,
                    len(clients), 8)
                self._force_draw = True
                return
            if pressed & self.p.BTN_A:
                self.client_index, self.client_top = self._scroll(
                    self.client_index, self.client_top, len(clients), 8)
                row = clients[self.client_index]
                mac = row.get("mac", "")
                ssid = ap.get("ssid") or ap.get("mac") or "AP"
                if mac:
                    self._open_confirm(
                        "Deauth client",
                        f"Send 5 targeted deauth frames to {mac} on {ssid} "
                        f"(channel {ap.get('channel') or '-'})?\n\nActive "
                        "WiFi disruption - authorized networks only.",
                        lambda: self._do_deauth(ap, mac, 5),
                        return_screen="clients", danger=True)
            return
        if self.screen in ("menu", "looks", "gallery", "settings", "jump"):
            if self.screen == "menu":
                items = self._menu_items(snap)
            elif self.screen == "looks":
                items = self._looks_items(snap)
            elif self.screen == "gallery":
                items = self._gallery_items(snap)
            elif self.screen == "settings":
                items = self._settings_items(snap)
            else:
                items = self._jump_items()
            visible = 8
            state = {
                "menu": "menu", "looks": "looks", "gallery": "gallery",
                "settings": "settings", "jump": "jump",
            }[self.screen]
            index = getattr(self, f"{state}_index")
            top = getattr(self, f"{state}_top")
            if back:
                if self.screen == "menu":
                    self._set_screen("main")
                elif self.screen == "jump":
                    self._set_screen("menu")
                elif self.screen == "settings":
                    self._set_screen("menu")
                else:
                    self._set_screen("menu")
                return
            if self._scroll_screen(pressed, 1):
                delta = -1 if pressed & self.p.BTN_UP else 1
                index, top = self._scroll(index + delta, top, len(items),
                                          visible)
                setattr(self, f"{state}_index", index)
                setattr(self, f"{state}_top", top)
                self._force_draw = True
                return
            if pressed & self.p.BTN_A and items:
                item = items[index]
                if self.screen == "menu":
                    self._activate_menu_key(item["key"])
                elif self.screen == "looks":
                    kind = item.get("kind")
                    if kind == "cosmetic":
                        service.equip_cosmetic(item["id"])
                    elif kind == "drone":
                        service.equip_drone(item["id"])
                    elif kind == "codex":
                        self.codex_index = 0
                        self.codex_companion = str(
                            item.get("companion") or
                            (service.active_companion
                             if service.is_stage_companion() else "ember"))
                        self._set_screen("codex")
                    elif kind == "relic":
                        cid = service.pet.companion_id
                        relics = self.assets.relics_for(cid)
                        meta = relics.get(item["id"]) or {}
                        earned = bool(item.get("earned"))
                        relic_title = ("EMBER RELIC" if cid == "ember"
                                       else "FLICKER RELIC")
                        self._open_text(
                            relic_title,
                            [f"# {meta.get('name', item['id'])}",
                             str(meta.get("lore") or ""),
                             "",
                             "Status: " + ("EARNED" if earned else
                                           "LOCKED - evolve to unlock"),
                             "Relics are badges, not overlay cosmetics."],
                            return_screen="looks")
                    self._force_draw = True
                elif self.screen == "gallery":
                    service.play_preview(item["kind"], item["id"])
                    self._set_screen("main")
                elif self.screen == "settings":
                    self._change_setting(item["key"])
                elif self.screen == "jump":
                    path = item.get("path") or ""
                    if path:
                        self._request_handoff(path)
                    else:
                        self._set_screen("menu")
                return
            return
        if self.screen == "food":
            if back:
                self._set_screen("menu")
                return
            rows = self._food_rows()
            visible = 5
            if self._scroll_screen(pressed, 1):
                delta = -1 if pressed & self.p.BTN_UP else 1
                self.food_index, self.food_top = self._scroll(
                    self.food_index + delta, self.food_top, len(rows), visible)
                self._force_draw = True
                return
            if pressed & self.p.BTN_A and rows:
                row = rows[self.food_index]
                service.feed(row["id"])
                self._set_screen("main")
            return
        if self.screen == "text":
            if back:
                self._set_screen(self.text_return)
                return
            lines = self._wrapped_text()
            max_scroll = max(0, len(lines) - 16)
            if pressed & self.p.BTN_UP:
                self.text_scroll = max(0, self.text_scroll - 1)
                self._force_draw = True
            elif pressed & self.p.BTN_DOWN:
                self.text_scroll = min(max_scroll, self.text_scroll + 1)
                self._force_draw = True
            elif pressed & self.p.BTN_LEFT:
                self.text_scroll = max(0, self.text_scroll - 8)
                self._force_draw = True
            elif pressed & self.p.BTN_RIGHT:
                self.text_scroll = min(max_scroll, self.text_scroll + 8)
                self._force_draw = True
            return

    def _request_handoff(self, launcher_path: str) -> None:
        self.handoff_target = launcher_path
        try:
            data = os.path.join(self.payload_dir, "data")
            os.makedirs(data, exist_ok=True)
            with open(os.path.join(data, ".next_payload"), "w",
                      encoding="utf-8") as handle:
                handle.write(launcher_path)
        except OSError:
            self.handoff_target = ""
            self._set_screen("menu")
            return
        self.exit_code = 42
        self.running = False

    def _help_lines(self) -> list[str]:
        path = str(self.service.save_path)
        return [
            "# Cinder Pet",
            "A  do the selected action",
            "L/R or U/D  pick an action",
            "B  open menu / back",
            "",
            "# Main actions",
            "HUNT  toggle Pwnagotchi-style handshake capture",
            "FEED  quick-feed favourite food",
            "TRAIN  timed strike drill",
            "PET  build bond",
            "PLAY  burn energy, gain bond",
            "NAP  nap or wake",
            "",
            "# Training",
            "Wait for STRIKE!, then press A.",
            "Press L/R (or U/D) to dodge.",
            "A miss spends a little energy but",
            "never removes XP. Two misses pause",
            "the drill until you start it again.",
            "",
            "# Companions and evolutions",
            "Menu -> Companions switches between Cinder,",
            "Ember and Flicker. Each keeps its own level,",
            "XP, needs, bond, food and journal. Only the",
            "active companion ages; the others rest.",
            "Flicker evolves Sparklet -> Fire Jumper at",
            "LV 5 -> Sunweaver at LV 15; Flicker keeps the",
            "name Flicker and has a POUNCE action using",
            "the jump loop (3 min cooldown, cricket snack).",
            "Ember evolves Kindling -> Ember at LV 5 and",
            "Ember -> Solflare at LV 15. Evolution plays",
            "automatically when it is safe (not during",
            "training, PMKID/WPS or confirmations).",
            "Ember has a ROAM action (walk loop, 3 min",
            "cooldown, tiny snack + XP) and four treats:",
            "Ember Berry, Char Fish, Fireleaf, Warm Water.",
            "Ember Looks has relic badges + Evolution Codex;",
            "Cinder keeps her cosmetics and drone skins.",
            "Perks: Kindling +2 bond on feed; Ember +10%",
            "training XP; Solflare golden glow + flare berry.",
            "",
            "# Progress",
            "Hunger and energy fall gently while awake.",
            "A nap refills energy in about five minutes.",
            "Training earns XP and levels; levels unlock",
            "foods, pet cosmetics and four drone skins.",
            "Every won round drops a snack: kibble each",
            "round, berries every 2nd, fish every 5th.",
            "Offline progress is capped at eight hours and",
            "leaves a small care floor. There is no death.",
            "",
            "# Auto Hunt (authorized WiFi testing only)",
            "B -> Hunt shows APs, clients, handshakes,",
            "epochs, deauths, channel and uptime.",
            "A on the Hunt screen or the main HUNT action",
            "toggles handshake capture on/off.",
            "Hunting uses the Pager PineAP radio: recon,"
            "targeted deauth, and handshake capture into",
            "/root/loot/handshakes. Captures reward Cinder",
            "with XP, bond, ember bits and a journal entry.",
            "Every handshake also drops food: kibble each,",
            "berries every 2nd, fish every 5th, cookie every 10th.",
            "",
            "# WiFi APs (Menu -> WiFi APs)",
            "Shows all PineAP recon APs with channel,",
            "RSSI, clients, encryption and handshake status.",
            "Open an AP to:",
            "- Target hunt: lock AP and deauth + capture",
            "- Watch AP: lock channel/BSSID, no deauth",
            "- Deauth AP burst: 5x broadcast deauth",
            "- Deauth client: pick a seen client and kick it",
            "- PMKID strike: clientless PMKID capture",
            "- WPS Pixie Dust: wash scan + reaver PIN/PSK",
            "- Prey Radar: live RSSI tracker with chirps",
            "- Handshake info: show captured .22000 files",
            "- Clear target: resume all-AP Auto Hunt",
            "All active actions need confirmation.",
            "",
            "# PMKID and WPS tools",
            "These need external packages that are not",
            "on the stock Pager. Cinder asks once before",
            "installing them from the Pager opkg feed",
            "(internet needed once), remembers the tools",
            "and will not ask again. Auto Hunt pauses",
            "while a tool owns wlan1mon and resumes after.",
            "PMKID saves .22000 hashes into the handshake",
            "loot folder; WPS saves PIN/PSK to",
            "wps_cracked.txt in Cinder Pet's loot folder.",
            "",
            "# Prey Radar",
            "Open an AP -> Prey Radar for a live RSSI",
            "tracker: radar sweep, signal bars, D-pad LED",
            "pulse and optional Geiger-style chirps.",
            "A toggles chirp, B returns to AP actions.",
            "No extra radio traffic is sent by the radar.",
            "",
            "# Privacy",
            "Pet state stays local at:",
            path,
            "The journal stores category-only milestones,",
            "never task contents. Nothing is uploaded.",
        ]

    # -- main loop -------------------------------------------------------
    def _poll_pressed(self) -> int:
        try:
            result = self.p.poll_input()
        except Exception:
            return 0
        if isinstance(result, (tuple, list)) and len(result) >= 2:
            return int(result[1] or 0)
        return int(getattr(result, "pressed", 0) or 0)

    def step(self, now: float | None = None,
             pressed: int | None = None) -> None:
        now = self.clock() if now is None else now
        self.service.tick(now)
        self._process_tool_events()
        self._process_hunt_events()
        self._refresh_hunt_snapshot()
        self._tick_evolution(now)
        if self.screen == "radar":
            self._tick_radar(now)
        if pressed is None:
            pressed = self._poll_pressed()
        pressed = int(pressed or 0)
        self.idle.tick(now)
        if self.idle.asleep:
            if not pressed:
                self._led_color = None
                return
            self.idle.wake_consume(now)
            self._force_draw = True
            pressed = 0
        elif pressed:
            self.idle.mark_active(now)
            self.handle_button(pressed, now)
        if not self.running:
            return
        self._maybe_render(now)

    def cleanup(self) -> None:
        try:
            stopper = getattr(self.tools, "stop", None)
            if callable(stopper):
                try:
                    stopper(wait=True)
                except TypeError:
                    stopper()
        except Exception:
            pass
        try:
            self._process_hunt_events()
        except Exception:
            pass
        try:
            stop = getattr(self.hunt, "stop", None)
            if callable(stop):
                stop()
        except Exception:
            pass
        try:
            self._process_hunt_events()
        except Exception:
            pass
        self._refresh_hunt_snapshot()
        try:
            self.service.close()
        except Exception:
            pass
        self.cache.clear()
        try:
            self.p.stop_audio()
        except Exception:
            pass
        try:
            self.p.led_all_off()
        except Exception:
            pass
        try:
            self.p.set_brightness(self.idle.brightness)
        except Exception:
            pass
        self._led_color = None

    def run(self) -> int:
        try:
            self.p.set_rotation(getattr(self.p, "ROTATION_270", 270))
        except Exception:
            pass
        self._apply_pager_settings()
        self._refresh_hunt_snapshot()
        if bool(self.service.pet.settings.get("hunt_enabled", True)):
            self._start_hunt()
        self._force_draw = True
        self._last_draw = -999.0
        try:
            while self.running:
                self.step()
                if not self.running:
                    break
                try:
                    self.p.delay(LOOP_MS)
                except Exception:
                    time.sleep(LOOP_MS / 1000.0)
        except KeyboardInterrupt:
            self.exit_code = 0
        finally:
            self.cleanup()
        return self.exit_code

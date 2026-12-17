"""Asset metadata and path lookup for the standalone Cinder Pet Pager payload.

The artwork is the same companion pack used by Cinder: 160x160 mood, action
and cosmetic frames, 80x80 practice-drone frames, and 32x32 food/UI icons.
On the Pager the frames are rendered directly by libpagerctl (PNG + alpha in
C), so this module only resolves paths and animation metadata.
"""

from __future__ import annotations

import json
import os

PAYLOAD_ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ASSET_ROOT = os.path.join(PAYLOAD_ROOT, "assets")

MOOD_NAMES = ("idle", "happy", "curious", "alert", "hungry", "sleepy",
              "lonely", "affectionate")
COSMETIC_NAMES = ("scarf", "goggles", "crown", "headset")
DRONE_SKINS = ("ember", "verdant", "frost", "nova")
DRONE_ACTIONS = ("idle", "hit", "spar", "reboot")
ACTION_NAMES = (
    "feeding", "training", "training_target", "level_up", "miss",
    "exhausted", "victory", "recovery", "dodge", "task_complete",
    "task_failed", "alert_reaction", "discovery", "rare_tail",
    "rare_sneeze", "rare_play",
)
ICON_NAMES = (
    "sleep", "feed", "train", "cinder", "inventory", "bond", "xp",
    "level_up", "food_kibble", "food_fish", "food_berries", "food_water",
    "training_dummy", "training_glove", "medal", "settings",
)
COMPANION_NAMES = ("cinder", "ember", "flicker")
COMPANION_ORDER = ("cinder", "ember", "flicker")
EMBER_STAGE_ANIMS = ("idle", "walk", "play", "curious")
EMBER_SHARED_ANIMS = ("feed", "sleep", "train", "evolve")
EMBER_ACTION_MAP = {
    "feeding": ("shared", "feed"), "feed": ("shared", "feed"),
    "nap": ("shared", "sleep"), "sleep": ("shared", "sleep"),
    "sleepy": ("shared", "sleep"), "exhausted": ("shared", "sleep"),
    "train": ("shared", "train"), "training": ("shared", "train"),
    "training_target": ("shared", "train"),
    # The evolve strip is reserved for real evolution ceremonies; ordinary
    # level-ups celebrate with the current stage's play loop.
    "evolve": ("shared", "evolve"), "level_up": ("stage", "play"),
    "roam": ("stage", "walk"), "walk": ("stage", "walk"),
    "dodge": ("stage", "walk"),
    "happy": ("stage", "play"), "play": ("stage", "play"),
    "affectionate": ("stage", "play"), "pet": ("stage", "play"),
    "victory": ("stage", "play"), "rare_play": ("stage", "play"),
    "task_complete": ("stage", "play"), "rare_tail": ("stage", "play"),
    "drone_spar": ("stage", "play"), "drone_hit": ("stage", "play"),
    "curious": ("stage", "curious"), "wake": ("stage", "curious"),
    "alert": ("stage", "curious"), "alert_reaction": ("stage", "curious"),
    "discovery": ("stage", "curious"), "rare_sneeze": ("stage", "curious"),
    "miss": ("stage", "curious"),
    "idle": ("stage", "idle"), "recovery": ("stage", "idle"),
    "task_failed": ("stage", "idle"), "hungry": ("stage", "idle"),
    "lonely": ("stage", "idle"), "drone_reboot": ("stage", "idle"),
}
FLICKER_STAGE_ANIMS = ("idle", "crawl", "jump", "curious")
FLICKER_ACTION_MAP = {
    "feeding": ("shared", "feed"), "feed": ("shared", "feed"),
    "nap": ("shared", "sleep"), "sleep": ("shared", "sleep"),
    "sleepy": ("shared", "sleep"), "exhausted": ("shared", "sleep"),
    "train": ("shared", "train"), "training": ("shared", "train"),
    "training_target": ("shared", "train"),
    # Evolve strip is reserved for real evolution ceremonies.
    "evolve": ("shared", "evolve"), "level_up": ("stage", "jump"),
    "pounce": ("stage", "jump"), "jump": ("stage", "jump"),
    "happy": ("stage", "jump"), "play": ("stage", "jump"),
    "affectionate": ("stage", "jump"), "pet": ("stage", "jump"),
    "victory": ("stage", "jump"), "rare_play": ("stage", "jump"),
    "task_complete": ("stage", "jump"), "rare_tail": ("stage", "jump"),
    "drone_spar": ("stage", "jump"), "drone_hit": ("stage", "jump"),
    "dodge": ("stage", "crawl"), "crawl": ("stage", "crawl"),
    "walk": ("stage", "crawl"), "roam": ("stage", "crawl"),
    "curious": ("stage", "curious"), "wake": ("stage", "curious"),
    "alert": ("stage", "curious"), "alert_reaction": ("stage", "curious"),
    "discovery": ("stage", "curious"), "rare_sneeze": ("stage", "curious"),
    "miss": ("stage", "curious"),
    "idle": ("stage", "idle"), "recovery": ("stage", "idle"),
    "task_failed": ("stage", "idle"), "hungry": ("stage", "idle"),
    "lonely": ("stage", "idle"), "drone_reboot": ("stage", "idle"),
}


def _clamp_index(index) -> int:
    try:
        value = int(index)
    except (TypeError, ValueError):
        value = 0
    return max(0, min(3, value))


class PetAssets:
    """Paths and JSON metadata for the bundled Cinder Pet assets."""

    def __init__(self, root=None):
        self.root = (os.fspath(root) if root is not None
                     else DEFAULT_ASSET_ROOT)
        self.data_dir = os.path.join(self.root, "data")
        self._json: dict[str, dict] = {}
        self.manifest = self.json("manifest.json") or {}
        self.food_catalog = self.json("food_catalog.json") or {"items": []}
        self.features = self.json("companion_features.json") or {}
        self.progression = self.json("progression.json") or {}
        self.unlocks = self.json("unlocks.json") or {"rewards": []}
        self.companions = self.json("companions.json") or {
            "companions": {}}
        self.companion_defs = self.companions.get("companions") or {}
        self.ember_def = self.companion_defs.get("ember") or {}
        self.ember_stages_list = list(self.ember_def.get("stages") or [
            {"id": "kindling", "label": "Kindling", "min_level": 1},
            {"id": "ember", "label": "Ember", "min_level": 5},
            {"id": "solflare", "label": "Solflare", "min_level": 15},
        ])
        self.flicker_def = self.companion_defs.get("flicker") or {}
        self.flicker_stages_list = list(self.flicker_def.get("stages") or [
            {"id": "sparklet", "label": "Sparklet", "min_level": 1},
            {"id": "firejumper", "label": "Fire Jumper",
             "min_level": 5},
            {"id": "sunweaver", "label": "Sunweaver", "min_level": 15},
        ])
        self._meta: dict[str, dict] = {}
        for key in ("animations", "action_animations", "training_outcomes",
                    "rare_idle_moments"):
            for name, value in (self.manifest.get(key) or {}).items():
                if isinstance(value, dict):
                    self._meta[name] = value
        self._meta.setdefault("drone_idle",
                              {"frames": 4, "frame_ms": 340, "loop": True})
        self._meta.setdefault("drone_spar",
                              {"frames": 4, "frame_ms": 260, "loop": True})
        self._meta.setdefault("drone_hit",
                              {"frames": 4, "frame_ms": 180, "loop": False})
        self._meta.setdefault("drone_reboot",
                              {"frames": 4, "frame_ms": 240, "loop": False})
        self._meta.setdefault("evolve",
                              {"frames": 4, "frame_ms": 420, "loop": False})
        self._meta.setdefault("roam",
                              {"frames": 4, "frame_ms": 420, "loop": False})
        self.food_items = {
            str(item.get("id")): item
            for item in self.food_catalog.get("items", [])
            if item.get("id")
        }
        self.goals = list(self.features.get("goals") or [])
        self.cosmetic_names = list(COSMETIC_NAMES)
        self.drone_skins = list(DRONE_SKINS)

    def json(self, name: str) -> dict:
        if name in self._json:
            return self._json[name]
        try:
            with open(os.path.join(self.data_dir, name), "r",
                      encoding="utf-8") as handle:
                value = json.load(handle)
        except (OSError, ValueError):
            value = {}
        self._json[name] = value if isinstance(value, dict) else {}
        return self._json[name]

    def _image(self, relative: str) -> str | None:
        path = os.path.join(self.root, relative)
        return path if os.path.isfile(path) else None

    # -- character frames ------------------------------------------------
    def mood(self, name: str, index: int = 0) -> str | None:
        name = str(name)
        idx = _clamp_index(index)
        return self._image(f"moods/{name}_{idx:02d}.png")

    def action(self, name: str, index: int = 0) -> str | None:
        name = str(name)
        idx = _clamp_index(index)
        return self._image(f"actions/{name}/{name}_{idx:02d}.png")

    def cosmetic(self, name: str, index: int = 0) -> str | None:
        name = str(name)
        idx = _clamp_index(index)
        return self._image(f"cosmetics/{name}_{idx:02d}.png")

    def drone(self, skin: str, action: str, index: int = 0) -> str | None:
        skin = str(skin)
        action = str(action)
        idx = _clamp_index(index)
        return self._image(f"training/{skin}/{action}_{idx:02d}.png")

    # -- generic companion/stage helpers ---------------------------------
    def stages_for(self, companion_id: str) -> list[dict]:
        cid = str(companion_id or "")
        if cid == "ember":
            return list(self.ember_stages_list)
        if cid == "flicker":
            return list(self.flicker_stages_list)
        stages = self.companion_def(cid).get("stages")
        return [dict(row) for row in stages
                if isinstance(row, dict)] if isinstance(stages, list) else []

    def is_stage_companion(self, companion_id: str) -> bool:
        return len(self.stages_for(companion_id)) > 1

    def stage_info(self, companion_id: str, stage: str) -> dict:
        rows = self.stages_for(companion_id)
        for row in rows:
            if str(row.get("id")) == str(stage):
                return dict(row)
        return dict(rows[0]) if rows else {
            "id": "kindling", "label": "Kindling", "min_level": 1}

    def stage_index(self, companion_id: str, stage: str) -> int:
        order = [str(row.get("id") or "")
                 for row in self.stages_for(companion_id)]
        try:
            return order.index(str(stage or ""))
        except ValueError:
            return 0

    def stage_label(self, companion_id: str, stage: str) -> str:
        return str(self.stage_info(companion_id, stage).get("label") or "")

    def stage_for_level(self, companion_id: str, level) -> str:
        rows = self.stages_for(companion_id)
        if not rows:
            return ""
        try:
            value = int(level)
        except (TypeError, ValueError):
            value = 1
        chosen = str(rows[0].get("id") or "")
        for row in rows:
            try:
                minimum = int(row.get("min_level", 1) or 1)
            except (TypeError, ValueError):
                minimum = 1
            if value >= minimum:
                chosen = str(row.get("id") or chosen)
        return chosen

    def next_stage(self, companion_id: str, stage: str) -> str:
        rows = self.stages_for(companion_id)
        index = self.stage_index(companion_id, stage)
        if rows and index + 1 < len(rows):
            return str(rows[index + 1].get("id") or "")
        return ""

    def stage_loops(self, companion_id: str) -> tuple:
        cid = str(companion_id or "")
        if cid == "ember":
            return EMBER_STAGE_ANIMS
        if cid == "flicker":
            return FLICKER_STAGE_ANIMS
        return ()

    def action_map(self, companion_id: str, name: str):
        cid = str(companion_id or "")
        if cid == "ember":
            return EMBER_ACTION_MAP.get(str(name or ""))
        if cid == "flicker":
            return FLICKER_ACTION_MAP.get(str(name or ""))
        return None

    def stage_anim(self, companion_id: str, stage: str, anim: str,
                   index: int = 0) -> str | None:
        cid = str(companion_id or "")
        stage = str(stage or "")
        anim = str(anim or "idle")
        idx = _clamp_index(index)
        return self._image(
            f"{cid}/stages/{stage}/{anim}_{idx:02d}.png")

    def shared_anim(self, companion_id: str, anim: str,
                    index: int = 0) -> str | None:
        cid = str(companion_id or "")
        anim = str(anim or "feed")
        idx = _clamp_index(index)
        return self._image(f"{cid}/shared/{anim}_{idx:02d}.png")

    def codex_preview(self, companion_id: str, stage: str,
                      locked: bool = False) -> str | None:
        cid = str(companion_id or "")
        stage = str(stage or "")
        suffix = "_locked" if locked else ""
        return self._image(f"{cid}/codex/{stage}{suffix}.png")

    def companion_icon(self, companion_id: str, name: str) -> str | None:
        cid = str(companion_id or "")
        name = str(name or "")
        path = self._image(f"{cid}/icons/{name}.png")
        if path is not None:
            return path
        return self._image(f"icons/{name}.png")

    def relics_for(self, companion_id: str) -> dict:
        value = self.companion_def(companion_id).get("relics")
        return value if isinstance(value, dict) else {}

    def frame_ms_for(self, companion_id: str, name: str,
                     default: int = 170) -> int:
        cid = str(companion_id or "")
        key = str(name or "")
        if cid == "ember":
            if key in ("evolve", "roam"):
                return 420
            if key in ("feed", "train"):
                return 125
            if key == "sleep":
                return 200
            if key in EMBER_STAGE_ANIMS:
                return 170
            return default
        if cid == "flicker":
            if key == "evolve":
                return 420
            if key == "pounce":
                return 280
            if key in ("feed", "train"):
                return 143
            if key == "sleep":
                return 200
            if key in ("crawl", "jump"):
                return 125
            if key in ("idle", "curious"):
                return 200
            return 180
        return default

    # -- Ember companion assets ------------------------------------------
    def companion_def(self, companion_id: str) -> dict:
        value = self.companion_defs.get(str(companion_id))
        return value if isinstance(value, dict) else {}

    def ember_stage_index(self, stage: str) -> int:
        order = [str(row.get("id") or "") for row in self.ember_stages_list]
        try:
            return order.index(str(stage or ""))
        except ValueError:
            return 0

    def ember_stage_info(self, stage: str) -> dict:
        for row in self.ember_stages_list:
            if str(row.get("id")) == str(stage):
                return dict(row)
        return dict(self.ember_stages_list[0]) if self.ember_stages_list else {
            "id": "kindling", "label": "Kindling", "min_level": 1}

    def ember_stage_label(self, stage: str) -> str:
        return str(self.ember_stage_info(stage).get("label") or "Kindling")

    def ember_stage_for_level(self, level) -> str:
        try:
            value = int(level)
        except (TypeError, ValueError):
            value = 1
        chosen = str(self.ember_stages_list[0].get("id") or "kindling") \
            if self.ember_stages_list else "kindling"
        for row in self.ember_stages_list:
            try:
                minimum = int(row.get("min_level", 1) or 1)
            except (TypeError, ValueError):
                minimum = 1
            if value >= minimum:
                chosen = str(row.get("id") or chosen)
        return chosen

    def ember_next_stage(self, stage: str) -> str:
        index = self.ember_stage_index(stage)
        rows = self.ember_stages_list
        if rows and index + 1 < len(rows):
            return str(rows[index + 1].get("id") or "")
        return ""

    @staticmethod
    def ember_action_mapping(name: str):
        return EMBER_ACTION_MAP.get(str(name or ""))

    def ember_stage_anim(self, stage: str, anim: str,
                         index: int = 0) -> str | None:
        stage = str(stage or "kindling")
        anim = str(anim or "idle")
        idx = _clamp_index(index)
        return self._image(f"ember/stages/{stage}/{anim}_{idx:02d}.png")

    def ember_shared(self, anim: str, index: int = 0) -> str | None:
        anim = str(anim or "feed")
        idx = _clamp_index(index)
        return self._image(f"ember/shared/{anim}_{idx:02d}.png")

    @staticmethod
    def ember_frame_ms(name: str, default: int = 170) -> int:
        key = str(name or "")
        if key in ("evolve", "roam"):
            return 420
        if key in ("feed", "train"):
            return 125
        if key == "sleep":
            return 200
        if key in EMBER_STAGE_ANIMS:
            return 170
        return default

    def ember_codex(self, stage: str, locked: bool = False) -> str | None:
        stage = str(stage or "kindling")
        suffix = "_locked" if locked else ""
        return self._image(f"ember/codex/{stage}{suffix}.png")

    def ember_icon(self, name: str) -> str | None:
        return self._image(f"ember/icons/{name}.png")

    def ember_relics(self) -> dict:
        value = self.ember_def.get("relics")
        return value if isinstance(value, dict) else {}

    # -- icons, food, backgrounds ---------------------------------------
    def icon(self, name: str) -> str | None:
        return self._image(f"icons/{name}.png")

    def food_icon(self, item_id: str) -> str | None:
        return self._image(f"food/{item_id}.png")

    def background(self, glow: str = "standard",
                   high_contrast: bool = False,
                   companion: str | None = None,
                   stage: str | None = None) -> str | None:
        if high_contrast:
            return self._image("backgrounds/bg-hc.png")
        glow = glow if glow in ("low", "standard", "high") else "standard"
        if companion:
            stage_key = str(stage or "")
            if stage_key in ("kindling", "ember", "solflare",
                             "sparklet", "firejumper", "sunweaver"):
                path = self._image(f"backgrounds/bg-{stage_key}-{glow}.png")
                if path is not None:
                    return path
        return self._image(f"backgrounds/bg-{glow}.png")

    # -- metadata --------------------------------------------------------
    def meta(self, name: str) -> dict:
        return self._meta.get(name, {})

    def drone_meta_name(self, action: str) -> str:
        action = str(action or "idle")
        return action if action.startswith("drone_") else f"drone_{action}"

    def frame_ms(self, name: str, default: int = 240) -> int:
        try:
            return max(40, int(self.meta(name).get("frame_ms", default)))
        except (TypeError, ValueError):
            return default

    def loops(self, name: str) -> bool:
        return bool(self.meta(name).get(
            "loop", name in ("idle", "happy", "curious", "alert", "hungry",
                             "sleepy", "lonely", "affectionate", "training",
                             "drone_idle", "drone_spar")))

    def drone_frame_ms(self, action: str, default: int = 240) -> int:
        return self.frame_ms(self.drone_meta_name(action), default)

    def drone_loops(self, action: str) -> bool:
        return self.loops(self.drone_meta_name(action))

    def has_action(self, name: str) -> bool:
        return os.path.isdir(os.path.join(self.root, "actions", str(name)))

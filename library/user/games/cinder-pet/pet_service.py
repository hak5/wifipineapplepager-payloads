"""Runtime service for Cinder Pet on the WiFi Pineapple Pager.

The behavior core in :mod:`pet_core` is kept identical to Cinder's companion
model.  This service owns timing, animation selection, the timed strike/dodge
training loop, rare idle moments, goals/journal and local persistence.  It
does not depend on Cinder or on Pillow; the Pager UI supplies a callable for
audio/haptic feedback and renders the selected PNG paths with pagerctl.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time

from pet_assets import COMPANION_ORDER, PetAssets
from pet_core import EMBER_STARTING_FOOD, FLICKER_STARTING_FOOD, FOOD, Pet

PAGER_SETTINGS = {
    "haptics_enabled": False,
    "auto_dim_seconds": 60,
    "brightness": 70,
    "hunt_enabled": True,
}
AUTO_DIM_CHOICES = (0, 30, 60, 120)
BRIGHTNESS_CHOICES = (30, 50, 70, 90)
DIM_BRIGHTNESS = 10
HUNT_FOOD_NAMES = {
    "charcoal_kibble": "kibble",
    "heat_berries": "berries",
    "ember_fish_strip": "fish",
    "moon_cookie": "cookie",
    "fireleaf": "fireleaf",
    "ember_berry": "ember berry",
    "char_fish": "char fish",
    "warm_water": "warm water",
    "warm_cricket": "warm cricket",
    "water_drop": "water drop",
}
EMBER_STAGE_IDS = ("kindling", "ember", "solflare")
FLICKER_STAGE_IDS = ("sparklet", "firejumper", "sunweaver")
ROAM_COOLDOWN_SECONDS = 180.0
ROAM_SNACKS = ("ember_berry", "fireleaf", "char_fish")
POUNCE_SNACKS = ("warm_cricket", "ember_berry", "fireleaf")


def _serialized(fn):
    def wrapper(self, *args, **kwargs):
        with self._lock:
            return fn(self, *args, **kwargs)
    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


class PetService:
    """Running companion: core Pet + animation clock + training + save file."""

    def __init__(self, data_dir, asset_root=None, feedback=None, clock=None,
                 wall_clock=None):
        self.data_dir = os.fspath(data_dir)
        self.assets = PetAssets(asset_root)
        self.save_path = os.path.join(self.data_dir, "pet.json")
        self._lock = threading.RLock()
        self._feedback = feedback
        self._clock = clock or time.monotonic
        self._wall_clock = wall_clock or time.time
        self.companions = {
            cid: self._new_companion(cid) for cid in COMPANION_ORDER
        }
        self.active_companion = "cinder"
        self.pet = self.companions["cinder"]
        self._share_settings(self.pet.settings)
        self._share_journal(self.pet.journal)
        self.message = "Cinder is ready."
        self._evolution_active = False
        self._evolution_from = ""
        self._evolution_to = ""
        self._evolution_started = 0.0
        self._evolution_until = 0.0
        self._evolution_ready_after = 0.0
        self._anim_name = ""
        self._anim_started = 0.0
        self._anim_until = 0.0
        self._anim_loop = False
        self._drone_name = "idle"
        self._drone_started = 0.0
        self._drone_until = 0.0
        self._drone_loop = True
        self._last_tick = self._clock()
        self._last_save = self._wall_clock()
        self._last_saved_wall = self._last_save
        self._rare_next = self._clock() + random.uniform(28, 50)
        self._reminder_next = 0.0
        self._training_active = False
        self._cue_state = ""
        self._cue_at = 0.0
        self._cue_until = 0.0
        self._cue_window = 1.15
        self._next_cue = 0.0
        self._last_result = ""
        self._training_misses = 0
        self._load()

    # -- companions / persistence ---------------------------------------
    @staticmethod
    def _default_name(companion_id: str) -> str:
        return {"cinder": "Cinder", "ember": "Ember",
                "flicker": "Flicker"}.get(str(companion_id or ""),
                                           str(companion_id or "Cinder").title())

    def _new_companion(self, companion_id: str) -> Pet:
        cid = str(companion_id or "cinder")
        pet = Pet()
        pet.companion_id = cid
        pet.display_name = self._default_name(cid)
        stages = self.assets.stages_for(cid)
        if len(stages) > 1:
            pet.stage = str(stages[0].get("id") or "")
        else:
            pet.stage = ""
        defn = self.assets.companion_def(cid)
        starting = defn.get("starting_food")
        if isinstance(starting, dict) and starting:
            pet.food_inventory = {
                item_id: int(count) for item_id, count in starting.items()
                if item_id in FOOD and int(count or 0) > 0}
        elif cid == "ember":
            pet.food_inventory = dict(EMBER_STARTING_FOOD)
        elif cid == "flicker":
            pet.food_inventory = dict(FLICKER_STARTING_FOOD)
        if cid != "cinder":
            pet.unlocked_cosmetics = []
            pet.equipped_cosmetic = "none"
            pet.unlocked_drone_skins = ["ember"]
            pet.drone_skin = "ember"
        return pet

    def _share_settings(self, shared=None) -> dict:
        if not isinstance(shared, dict):
            shared = self.pet.settings
        for key, value in PAGER_SETTINGS.items():
            shared.setdefault(key, value)
        shared["companion"] = self.active_companion
        for comp in self.companions.values():
            comp.settings = shared
        return shared

    def _share_journal(self, shared=None) -> list:
        if not isinstance(shared, list):
            shared = self.pet.journal
        if len(shared) > 10:
            del shared[:-10]
        for comp in self.companions.values():
            comp.journal = shared
        return shared

    def _ensure_dir(self) -> None:
        try:
            os.makedirs(self.data_dir, exist_ok=True, mode=0o700)
            os.chmod(self.data_dir, 0o700)
        except OSError:
            pass

    def display_name(self) -> str:
        return str(self.pet.display_name or self.pet.companion_id.title())

    def is_ember(self) -> bool:
        return self.pet.companion_id == "ember"

    def is_flicker(self) -> bool:
        return self.pet.companion_id == "flicker"

    def is_stage_companion(self) -> bool:
        return self.assets.is_stage_companion(self.pet.companion_id)

    def stage_label(self, stage: str | None = None) -> str:
        cid = self.pet.companion_id
        if not self.assets.is_stage_companion(cid):
            return ""
        return self.assets.stage_label(
            cid, self.pet.stage if stage is None else stage)

    def companion_roster(self) -> list[dict]:
        rows = []
        for cid in COMPANION_ORDER:
            comp = self.companions[cid]
            stages = self.assets.stages_for(cid)
            if len(stages) > 1:
                valid = [str(row.get("id") or "") for row in stages]
                stage = (comp.stage if comp.stage in valid else valid[0])
                stage_label = self.assets.stage_label(cid, stage)
                stage_index = self.assets.stage_index(cid, stage)
                next_stage = self.assets.next_stage(cid, stage)
                next_info = (self.assets.stage_info(cid, next_stage)
                             if next_stage else {})
            else:
                stage = ""
                stage_label = ""
                stage_index = 0
                next_stage = ""
                next_info = {}
            species = str(self.assets.companion_def(cid).get("species") or "")
            rows.append({
                "id": cid, "name": str(comp.display_name or
                                       self._default_name(cid)),
                "species": species, "level": int(comp.level),
                "stage": stage, "stage_label": stage_label,
                "stage_index": stage_index,
                "next_stage": next_stage,
                "next_stage_level": int(next_info.get("min_level", 0) or 0),
                "active": cid == self.active_companion,
                "napping": bool(comp._napping),
                "is_stage_companion": len(stages) > 1,
            })
        return rows

    def _update_pending_evolution(self, comp=None) -> str:
        comp = comp or self.pet
        cid = comp.companion_id
        if not self.assets.is_stage_companion(cid):
            comp.pending_evolution = ""
            return ""
        stages = self.assets.stages_for(cid)
        valid = [str(row.get("id") or "") for row in stages]
        if comp.stage not in valid:
            comp.stage = valid[0] if valid else ""
        next_id = self.assets.next_stage(cid, comp.stage)
        pending = ""
        if next_id:
            info = self.assets.stage_info(cid, next_id)
            try:
                need = int(info.get("min_level", 1) or 1)
            except (TypeError, ValueError):
                need = 1
            if int(comp.level) >= need:
                pending = next_id
        if comp.pending_evolution and not pending:
            if (self.assets.stage_index(cid, comp.pending_evolution) >
                    self.assets.stage_index(cid, comp.stage)):
                pending = comp.pending_evolution
        comp.pending_evolution = pending
        return pending

    def _ensure_defaults(self) -> None:
        for key, value in PAGER_SETTINGS.items():
            self.pet.settings.setdefault(key, value)
        for cid, comp in self.companions.items():
            comp.companion_id = cid
            comp.display_name = self._default_name(cid)
            stages = self.assets.stages_for(cid)
            if len(stages) > 1:
                valid = [str(row.get("id") or "") for row in stages]
                if comp.stage not in valid:
                    comp.stage = valid[0] if valid else ""
            else:
                comp.stage = ""
        self._share_settings(self.pet.settings)
        self._share_journal(self.pet.journal)

    def _load(self) -> None:
        self._ensure_dir()
        result = {"offline_seconds": 0, "cap_seconds": 28800}
        now = self._wall_clock()
        loaded = False
        if os.path.isfile(self.save_path):
            try:
                with open(self.save_path, "r", encoding="utf-8") as stream:
                    data = json.load(stream)
                if not isinstance(data, dict):
                    raise ValueError("save is not an object")
                self.companions = {
                    cid: self._new_companion(cid) for cid in COMPANION_ORDER
                }
                if (int(data.get("schema_version", 0) or 0) >= 3 and
                        isinstance(data.get("companions"), dict)):
                    comps_state = data.get("companions") or {}
                    active = str(data.get("active_companion") or "cinder")
                    if active not in self.companions:
                        active = "cinder"
                    self.active_companion = active
                    for cid in COMPANION_ORDER:
                        comp = self.companions[cid]
                        state = comps_state.get(cid)
                        if not isinstance(state, dict):
                            comp._last_saved_at = now
                            continue
                        comp.companion_id = cid
                        comp.display_name = self._default_name(cid)
                        stages = self.assets.stages_for(cid)
                        if len(stages) > 1:
                            valid = [str(row.get("id") or "")
                                     for row in stages]
                            comp.stage = str(state.get("stage") or valid[0])
                            if comp.stage not in valid:
                                comp.stage = valid[0] if valid else ""
                        else:
                            comp.stage = ""
                        saved_at = state.get("saved_at", now)
                        try:
                            saved_at = float(saved_at)
                        except (TypeError, ValueError):
                            saved_at = now
                        # Only the active companion ages while away; the
                        # inactive companion rests without offline decay.
                        restore_now = now if cid == active else saved_at
                        res = comp.restore_state(state, now=restore_now)
                        if cid == active:
                            result = res
                        else:
                            comp._last_saved_at = now
                    self.pet = self.companions[active]
                    shared_settings = (dict(data.get("settings"))
                                       if isinstance(data.get("settings"), dict)
                                       else self.pet.settings)
                    self._share_settings(shared_settings)
                    journal = (data.get("journal")
                               if isinstance(data.get("journal"), list)
                               else self.pet.journal)
                    self._share_journal(list(journal[-10:]))
                    loaded = True
                else:
                    # Schema v2 (Cinder-only) save: migrate Cinder as-is and
                    # create fresh Ember and Flicker companions beside her.
                    cinder = self.companions["cinder"]
                    result = cinder.restore_state(data, now=now)
                    cinder.companion_id = "cinder"
                    cinder.display_name = "Cinder"
                    cinder.stage = ""
                    cinder.pending_evolution = ""
                    for cid in ("ember", "flicker"):
                        comp = self._new_companion(cid)
                        comp._last_saved_at = now
                        self.companions[cid] = comp
                    self.active_companion = "cinder"
                    self.pet = cinder
                    shared = cinder.settings
                    self._share_settings(shared)
                    self._share_journal(cinder.journal)
                    loaded = True
            except (OSError, ValueError, KeyError, TypeError):
                # Preserve a corrupt file instead of silently destroying it.
                try:
                    corrupt = os.path.join(self.data_dir, "pet.json.corrupt")
                    os.replace(self.save_path, corrupt)
                except OSError:
                    pass
                loaded = False
        if not loaded:
            self.companions = {
                cid: self._new_companion(cid) for cid in COMPANION_ORDER
            }
            self.active_companion = "cinder"
            self.pet = self.companions["cinder"]
            for cid in ("ember", "flicker"):
                self.companions[cid]._last_saved_at = now
            self._share_settings(self.pet.settings)
            self._share_journal(self.pet.journal)
        self._ensure_defaults()
        for cid in COMPANION_ORDER:
            self._update_pending_evolution(self.companions[cid])
        self._last_tick = self._clock()
        self._last_saved_wall = self._wall_clock()
        self._rare_next = self._last_tick + random.uniform(28, 50)
        offline = int(result.get("offline_seconds", 0) or 0)
        name = self.display_name()
        if offline >= 60:
            minutes = max(1, offline // 60)
            self.message = f"Welcome back after {minutes} min. {name} missed you."
            self._set_animation("recovery", now=self._last_tick)
        else:
            self.message = f"{name} is awake. Feed, train or just say hi."
        self._last_save = self._wall_clock()

    def _atomic_save_payload(self, payload) -> None:
        self._ensure_dir()
        folder = self.data_dir
        temp_path = os.path.join(
            folder, ".cinder_pet_%d_%d.tmp" % (os.getpid(), time.time_ns()))
        fd = None
        try:
            fd = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                         0o600)
            stream = os.fdopen(fd, "w", encoding="utf-8")
            fd = None
            with stream:
                json.dump(payload, stream, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, self.save_path)
            try:
                os.chmod(self.save_path, 0o600)
            except OSError:
                pass
        finally:
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    @_serialized
    def save(self) -> None:
        self._ensure_dir()
        try:
            now = self._wall_clock()
            self._share_settings(self.pet.settings)
            self._share_journal(self.pet.journal)
            payload = {
                "schema_version": 3,
                "saved_at": now,
                "active_companion": self.active_companion,
                "settings": dict(self.pet.settings),
                "journal": [dict(row) for row in self.pet.journal[-10:]],
                "companions": {
                    cid: comp.save_state(now)
                    for cid, comp in self.companions.items()
                },
            }
            self._atomic_save_payload(payload)
            self._last_save = self._wall_clock()
            self._last_saved_wall = self._last_save
        except OSError:
            pass

    def close(self) -> None:
        self.save()

    @_serialized
    def resume(self) -> None:
        self.save()
        self._load()

    # -- the pet loop ----------------------------------------------------
    @_serialized
    def tick(self, now: float | None = None) -> None:
        now = self._clock() if now is None else now
        delta = max(0.0, now - self._last_tick)
        self._last_tick = now
        if delta > 0:
            self.pet.tick(delta)
        self._tick_training(now)
        if self._evolution_active and now >= self._evolution_until:
            self.finish_evolution(now)
        self._update_pending_evolution(self.pet)
        self._tick_rare(now)
        self._tick_reminder(now)
        if self._wall_clock() - self._last_save >= 20.0:
            self.save()

    def _set_animation(self, name: str, now: float | None = None,
                       loop: bool | None = None) -> None:
        if not name:
            return
        now = self._clock() if now is None else now
        self._anim_name = name
        self._anim_started = now
        self._anim_loop = self.assets.loops(name) if loop is None else loop
        frames = max(1, int(self.assets.meta(name).get("frames", 4)))
        cid = self.pet.companion_id
        if self.assets.is_stage_companion(cid):
            mapping = self.assets.action_map(cid, name)
            key = name if name in ("roam", "pounce") else (
                mapping[1] if mapping else "idle")
            frame_ms = self.assets.frame_ms_for(cid, key)
        else:
            frame_ms = self.assets.frame_ms(name)
        duration = frames * frame_ms / 1000.0
        self._anim_until = now + duration
        self.pet.last_animation = name

    def _set_drone(self, name: str, now: float | None = None,
                   loop: bool | None = None) -> None:
        now = self._clock() if now is None else now
        self._drone_name = name or "idle"
        self._drone_loop = (self.assets.drone_loops(self._drone_name)
                            if loop is None else loop)
        frames = max(1, int(self.assets.meta(
            self.assets.drone_meta_name(self._drone_name)).get("frames", 4)))
        self._drone_until = now + frames * self.assets.drone_frame_ms(
            self._drone_name, 220) / 1000.0

    @staticmethod
    def _frame_index(now: float, started: float, frame_ms: int,
                     frames: int = 4, loop: bool = True) -> int:
        if frame_ms <= 0:
            return 0
        index = int(max(0.0, now - started) * 1000 / frame_ms)
        if loop:
            return index % max(1, frames)
        return min(frames - 1, index)

    @_serialized
    def visual_path(self, now: float | None = None) -> str | None:
        now = self._clock() if now is None else now
        still = bool(self.pet.settings.get("reduce_motion", False))
        if self.assets.is_stage_companion(self.pet.companion_id):
            return self._stage_companion_visual_path(now, still)
        mood_override = ""
        if self._anim_name and (self._anim_loop or now < self._anim_until):
            name = self._anim_name
            if name in self.assets.manifest.get("moods", []):
                # Mood previews and stop_training use the mood library, but
                # still respect an equipped cosmetic overlay below.
                mood_override = name
            else:
                index = 0 if still else self._frame_index(
                    now, self._anim_started, self.assets.frame_ms(name),
                    4, self._anim_loop)
                path = self.assets.action(name, index)
                if path is not None:
                    return path
        mood = mood_override or self.pet.mood or "idle"
        if mood not in self.assets.manifest.get("moods", []):
            mood = "idle"
        frame_ms = self.assets.frame_ms(mood, 360)
        cycle = max(1, frame_ms * 4)
        index = 0 if still else int((now * 1000) % cycle // frame_ms)
        if self.pet.equipped_cosmetic != "none":
            path = self.assets.cosmetic(self.pet.equipped_cosmetic, index)
            if path is not None:
                return path
        return self.assets.mood(mood, index)

    def _stage_companion_visual_path(self, now: float, still: bool) -> str | None:
        cid = self.pet.companion_id
        stages = self.assets.stages_for(cid)
        valid = [str(row.get("id") or "") for row in stages]
        starter = valid[0] if valid else "idle"
        stage = self.pet.stage if self.pet.stage in valid else starter
        if self._evolution_active:
            frame_ms = self.assets.frame_ms_for(cid, "evolve")
            idx = 0 if still else self._frame_index(
                now, self._evolution_started, frame_ms, 4, False)
            return self.assets.shared_anim(cid, "evolve", idx)
        if self._anim_name and (self._anim_loop or now < self._anim_until):
            name = self._anim_name
            mapping = self.assets.action_map(cid, name)
            if mapping:
                scope, anim = mapping
                special = name in ("roam", "pounce")
                frame_ms = self.assets.frame_ms_for(
                    cid, name if special else anim)
                idx = 0 if still else self._frame_index(
                    now, self._anim_started, frame_ms, 4, self._anim_loop)
                if scope == "shared":
                    path = self.assets.shared_anim(cid, anim, idx)
                else:
                    path = self.assets.stage_anim(cid, stage, anim, idx)
                if path is not None:
                    return path
        mood = self.pet.mood or "idle"
        mapping = self.assets.action_map(cid, mood) or ("stage", "idle")
        scope, anim = mapping
        frame_ms = self.assets.frame_ms_for(cid, anim)
        cycle = max(1, frame_ms * 4)
        idx = 0 if still else int((now * 1000) % cycle // frame_ms)
        if scope == "shared":
            path = self.assets.shared_anim(cid, anim, idx)
        else:
            path = self.assets.stage_anim(cid, stage, anim, idx)
        if path is not None:
            return path
        return self.assets.stage_anim(cid, starter, "idle", idx)

    @_serialized
    def drone_visual_path(self, now: float | None = None) -> str | None:
        if self.assets.is_stage_companion(self.pet.companion_id):
            return None
        now = self._clock() if now is None else now
        name = self._drone_name
        if not self._drone_loop and now >= self._drone_until:
            name = "idle"
        still = bool(self.pet.settings.get("reduce_motion", False))
        index = 0 if still else self._frame_index(
            now, self._drone_started, self.assets.drone_frame_ms(name, 240),
            4, self.assets.drone_loops(name))
        return self.assets.drone(self.pet.drone_skin, name, index)

    # -- actions ---------------------------------------------------------
    @_serialized
    def action(self, action: str, item_id: str = "paw_treat"):
        if self._training_active and action != "dismiss":
            self.stop_training()
        try:
            result = self.pet.interact(action, item_id)
        except ValueError as exc:
            self.message = str(exc)
            return {"message": self.message, "ignored": True}
        self.message = result.get("message") or ""
        if action == "feed" and not result.get("animation"):
            result["ignored"] = True
        name = result.get("animation")
        if name:
            self._set_animation(name)
        if name in ("feeding", "level_up", "happy", "affectionate"):
            self._notify("feed" if name == "feeding" else
                         ("level_up" if name == "level_up" else "train"))
        if name in ("exhausted", "sleepy"):
            self._notify("nap")
        if result.get("leveled_up"):
            self.pet.record_milestone("level_up")
        self._update_pending_evolution(self.pet)
        self._check_goals()
        self.save()
        return result

    def feed(self, item_id: str):
        return self.action("feed", item_id)

    def petting(self):
        return self.action("pet")

    def play(self):
        return self.action("play")

    def nap(self):
        if self.pet._napping:
            return self.action("wake")
        return self.action("nap")

    def set_personality(self, personality: str) -> None:
        try:
            self.pet.set_personality(personality)
        except ValueError:
            return
        self.message = f"Personality set to {personality}."
        self.save()

    def set_glow(self, glow: str) -> None:
        if glow not in ("low", "standard", "high"):
            return
        self.pet.settings["glow"] = glow
        self.message = f"Ember glow: {glow}."
        self.save()

    def set_flag(self, key: str, value) -> None:
        allowed = {
            "sound_enabled", "reduce_motion", "high_contrast",
            "event_reactions_enabled", "care_reminders_enabled",
            "offline_progress_enabled", "haptics_enabled",
            "hunt_enabled",
        }
        if key not in allowed:
            return
        self.pet.settings[key] = bool(value)
        self.message = f"{key.replace('_', ' ')}: {'on' if value else 'off'}."
        self.save()

    def set_pager_setting(self, key: str, value) -> None:
        if key == "auto_dim_seconds":
            try:
                value = int(value)
            except (TypeError, ValueError):
                return
            value = value if value in AUTO_DIM_CHOICES else 60
        elif key == "brightness":
            try:
                value = int(value)
            except (TypeError, ValueError):
                return
            value = max(20, min(100, value))
        elif key == "haptics_enabled":
            value = bool(value)
        else:
            return
        self.pet.settings[key] = value
        label = key.replace("_", " ")
        if isinstance(value, bool):
            self.message = f"{label}: {'on' if value else 'off'}."
        elif key == "auto_dim_seconds":
            self.message = (f"Auto-dim: {'off' if value == 0 else str(value) + 's'}.")
        else:
            self.message = f"{label}: {value}%."
        self.save()

    @_serialized
    def hunt_alert(self, seconds: float = 2.5) -> None:
        """Brief alert mood when the hunt touches/deauths a target."""
        if self._training_active:
            return
        self.pet._alert = True
        self.pet._alert_remaining = max(self.pet._alert_remaining,
                                       float(seconds))
        if not self.pet._napping and self.pet.mood not in (
                "sleepy", "hungry", "lonely"):
            self.pet.mood = "alert"

    def _award_hunt_food(self) -> tuple[list[tuple[str, int]], list[str]]:
        """Every handshake drops snacks; better drops on capture streaks."""
        total = max(0, int(self.pet.settings.get(
            "hunt_captures_total", 0) or 0)) + 1
        self.pet.settings["hunt_captures_total"] = total
        cid = self.pet.companion_id
        if cid == "ember":
            drops = [("fireleaf", 1)]
            if total % 2 == 0:
                drops.append(("ember_berry", 1))
            if total % 5 == 0:
                drops.append(("char_fish", 1))
            if total % 10 == 0:
                drops.append(("warm_water", 2))
        elif cid == "flicker":
            drops = [("fireleaf", 1)]
            if total % 2 == 0:
                drops.append(("ember_berry", 1))
            if total % 5 == 0:
                drops.append(("warm_cricket", 1))
            if total % 10 == 0:
                drops.append(("water_drop", 2))
        else:
            drops = [("charcoal_kibble", 1)]
            if total % 2 == 0:
                drops.append(("heat_berries", 1))
            if total % 5 == 0:
                drops.append(("ember_fish_strip", 1))
            if total % 10 == 0:
                drops.append(("moon_cookie", 1))
        labels: list[str] = []
        for item_id, count in drops:
            self.pet.add_food(item_id, count)
            name = HUNT_FOOD_NAMES.get(item_id, item_id.replace("_", " "))
            labels.append(name if count == 1 else "%dx %s" % (count, name))
        if cid == "ember" and self.pet.stage == "solflare":
            # Solflare flourish: every hunt capture also drops a flare berry.
            self.pet.add_food("ember_berry", 1)
            drops.append(("ember_berry", 1))
            labels.append("flare berry")
        elif cid == "flicker" and self.pet.stage == "sunweaver":
            # Sunweaver flourish: every hunt capture also drops a silk cricket.
            self.pet.add_food("warm_cricket", 1)
            drops.append(("warm_cricket", 1))
            labels.append("silk cricket")
        return drops, labels

    @_serialized
    def record_hunt_capture(self, ssid: str = "", ap: str = "",
                            file: str = "") -> dict:
        """Reward Cinder Pet for a captured full handshake."""
        label = str(ssid or ap or "unknown").strip() or "unknown"
        gained = self.pet._award_xp(25)
        self.pet.bond = self.pet._clamp(self.pet.bond + 5)
        self.pet.curiosity = self.pet._clamp(self.pet.curiosity + 6)
        self.pet.ember_bits += 2
        self.pet.mood = "happy"
        self.pet._mood_lock = 6
        self.pet.record_milestone("discovery")
        leveled = self.pet._last_levels_gained > 0
        animation = "level_up" if leveled else "victory"
        if leveled:
            self.pet.record_milestone("level_up")
        drops, drop_labels = self._award_hunt_food()
        self.message = f"Handshake caught: {label}! +" + " +".join(drop_labels)
        if leveled:
            self.message += " Level up!"
        self._set_animation(animation)
        self._notify("level_up")
        self._update_pending_evolution(self.pet)
        self._check_goals()
        self.save()
        return {
            "message": self.message,
            "name": label,
            "ap": str(ap or ""),
            "file": str(file or ""),
            "xp_gained": gained,
            "leveled_up": leveled,
            "animation": animation,
            "drops": drops,
            "drop_labels": drop_labels,
        }

    def equip_cosmetic(self, name: str) -> None:
        if self.assets.is_stage_companion(self.pet.companion_id):
            if name == "none":
                self.pet.equipped_cosmetic = "none"
                self.message = "Cosmetic slot empty."
                self.save()
                return
            self.message = (f"{self.display_name()} shows evolution forms and "
                            "relic badges instead of cosmetics.")
            return
        if name == "none":
            self.pet.equipped_cosmetic = "none"
            self.message = "Cosmetic removed."
            self.save()
            return
        if name not in self.pet.unlocked_cosmetics:
            self.message = "That look is still locked."
            return
        self.pet.equipped_cosmetic = name
        self.message = f"{name.title()} equipped."
        self.save()

    def play_preview(self, kind: str, name: str) -> None:
        if self.assets.is_stage_companion(self.pet.companion_id):
            loop = str(name) in ("idle", "walk", "play", "curious",
                                 "crawl", "jump", "feeding", "nap", "sleep",
                                 "sleepy", "training", "train", "feed")
            self._set_animation(name, loop=loop)
        elif kind == "mood":
            self._set_animation(name, loop=True)
        else:
            self._set_animation(name)
        self.message = f"Preview: {name.replace('_', ' ')}"
        self.save()

    def favourite_food(self) -> str:
        cid = self.pet.companion_id
        if cid == "ember":
            preferred = ("ember_berry", "char_fish", "fireleaf", "warm_water")
        elif cid == "flicker":
            preferred = ("warm_cricket", "ember_berry", "fireleaf",
                         "water_drop")
        else:
            preferred = ("paw_treat", "ember_fish_strip", "heat_berries",
                         "water_flask")
        for item_id in preferred:
            if self.pet.food_inventory.get(item_id, 0) > 0:
                return item_id
        for item_id, count in self.pet.food_inventory.items():
            if count > 0:
                return item_id
        return ""

    def feed_favourite(self):
        item_id = self.favourite_food()
        if not item_id:
            self.message = "No food left. Nap, then train to earn a snack."
            return {"ignored": True, "message": self.message}
        return self.feed(item_id)

    def equip_drone(self, name: str) -> None:
        if self.assets.is_stage_companion(self.pet.companion_id):
            self.message = (f"{self.display_name()}'s shared drill animation "
                            "has its own floating target.")
            return
        if name not in self.pet.unlocked_drone_skins:
            self.message = "That drone is still locked."
            return
        self.pet.drone_skin = name
        self.message = f"{name.title()} practice drone equipped."
        self.save()

    # -- companions, evolution and roam ----------------------------------
    @_serialized
    def select_companion(self, companion_id: str) -> bool:
        companion_id = str(companion_id or "")
        if companion_id not in self.companions:
            return False
        if companion_id == self.active_companion:
            return True
        if self._training_active:
            self.stop_training()
        self.active_companion = companion_id
        self.pet = self.companions[companion_id]
        shared = self.pet.settings
        shared["companion"] = companion_id
        self._share_settings(shared)
        self._share_journal(self.pet.journal)
        self._training_active = False
        self._cue_state = ""
        self._anim_name = ""
        self._anim_loop = False
        self._drone_name = "idle"
        self._drone_loop = True
        now = self._clock()
        self._last_tick = now
        self._rare_next = now + random.uniform(28, 50)
        self._evolution_active = False
        self._evolution_from = ""
        self._evolution_to = ""
        self._evolution_started = 0.0
        self._evolution_until = 0.0
        self._evolution_ready_after = 0.0
        self._update_pending_evolution(self.pet)
        wall_now = self._wall_clock()
        for cid, comp in self.companions.items():
            if cid != companion_id:
                comp._last_saved_at = wall_now
        name = self.display_name()
        self.message = f"{name} is awake. Feed, train or just say hi."
        self.save()
        return True

    def evolution_ready(self) -> bool:
        if (not self.assets.is_stage_companion(self.pet.companion_id) or
                self._evolution_active):
            return False
        if self._training_active:
            return False
        if self._clock() < self._evolution_ready_after:
            return False
        self._update_pending_evolution(self.pet)
        return bool(self.pet.pending_evolution)

    def evolution_state(self) -> dict:
        comp = self.pet
        cid = comp.companion_id
        is_stage = self.assets.is_stage_companion(cid)
        stages = self.assets.stages_for(cid)
        valid = [str(row.get("id") or "") for row in stages]
        starter = valid[0] if valid else ""
        stage = comp.stage if comp.stage in valid else (
            starter if is_stage else "")
        nxt = comp.pending_evolution if is_stage else ""
        now = self._clock()
        progress = 0.0
        remaining = 0.0
        if self._evolution_active and self._evolution_until > 0:
            total = max(0.001, self._evolution_until - self._evolution_started)
            progress = max(0.0, min(1.0, (now - self._evolution_started) / total))
            remaining = max(0.0, self._evolution_until - now)
        from_stage = self._evolution_from if self._evolution_active else stage
        to_stage = self._evolution_to if self._evolution_active else nxt
        return {
            "active": self._evolution_active,
            "ready": bool(is_stage and nxt and not self._evolution_active and
                          not self._training_active and
                          now >= self._evolution_ready_after),
            "companion": cid,
            "from_stage": from_stage,
            "to_stage": to_stage,
            "from_label": self.assets.stage_label(cid, from_stage)
            if is_stage else "",
            "to_label": self.assets.stage_label(cid, to_stage)
            if is_stage else "",
            "progress": progress,
            "remaining": remaining,
            "duration": max(0.0, self._evolution_until -
                            self._evolution_started)
            if self._evolution_active else 0.0,
            "pending": nxt,
        }

    @_serialized
    def start_evolution(self, now: float | None = None) -> dict | None:
        cid = self.pet.companion_id
        if (not self.assets.is_stage_companion(cid) or
                self._evolution_active):
            return None
        if self._training_active:
            return None
        now = self._clock() if now is None else now
        if now < self._evolution_ready_after:
            return None
        self._update_pending_evolution(self.pet)
        to_stage = self.pet.pending_evolution
        if not to_stage:
            return None
        valid = [str(row.get("id") or "")
                 for row in self.assets.stages_for(cid)]
        from_stage = (self.pet.stage if self.pet.stage in valid else
                      (valid[0] if valid else ""))
        self._evolution_active = True
        self._evolution_from = from_stage
        self._evolution_to = to_stage
        self._evolution_started = now
        duration = self.assets.frame_ms_for(cid, "evolve") * 4 / 1000.0
        self._evolution_until = now + max(0.8, duration)
        self._set_animation("evolve", now=now, loop=False)
        from_label = self.assets.stage_label(cid, from_stage)
        to_label = self.assets.stage_label(cid, to_stage)
        self.message = (
            f"{self.display_name()}: {from_label} is evolving into {to_label}!")
        self._notify("evolve")
        return self.evolution_state()

    @_serialized
    def finish_evolution(self, now: float | None = None) -> dict | None:
        if not self._evolution_active:
            return None
        now = self._clock() if now is None else now
        comp = self.pet
        cid = comp.companion_id
        valid = [str(row.get("id") or "")
                 for row in self.assets.stages_for(cid)]
        starter = valid[0] if valid else ""
        from_stage = self._evolution_from or starter
        to_stage = self._evolution_to or (valid[1] if len(valid) > 1
                                          else starter)
        self._evolution_active = False
        self._evolution_from = ""
        self._evolution_to = ""
        comp.stage = to_stage
        comp.pending_evolution = ""
        info = self.assets.stage_info(cid, to_stage)
        badge = str(info.get("badge") or "")
        if badge and badge not in comp.unlocked_badges:
            comp.unlocked_badges.append(badge)
        treats = (self.assets.companion_def(cid).get("evolution_treats")
                  or {}).get(f"{from_stage}->{to_stage}", {})
        labels: list[str] = []
        for item_id, count in (treats.items() if isinstance(treats, dict)
                               else ()):
            if item_id in FOOD:
                comp.add_food(item_id, int(count or 0))
                name = HUNT_FOOD_NAMES.get(item_id, item_id.replace("_", " "))
                count = int(count or 0)
                labels.append(name if count == 1 else f"{count}x {name}")
        gid = str(info.get("goal_id") or {
            "ember": "evolve_ember", "solflare": "evolve_solflare",
            "firejumper": "evolve_firejumper",
            "sunweaver": "evolve_sunweaver",
        }.get(to_stage, ""))
        if gid:
            comp.goal_progress[gid] = int(comp.goal_progress.get(gid, 0)) + 1
        comp.bond = comp._clamp(comp.bond + 8)
        comp.curiosity = comp._clamp(comp.curiosity + 10)
        comp.mood = "happy"
        comp._mood_lock = 8
        from_label = self.assets.stage_label(cid, from_stage)
        to_label = self.assets.stage_label(cid, to_stage)
        self._update_pending_evolution(comp)
        self._evolution_ready_after = now + 4.0
        self._check_goals()
        comp.record_milestone("evolution")
        message = f"Evolution! {from_label} -> {to_label}!"
        if labels:
            message += " +" + " +".join(labels)
        self.message = message
        self._set_animation("victory", now=now)
        self._notify("level_up")
        self.save()
        return {
            "from_stage": from_stage, "to_stage": to_stage,
            "from_label": from_label, "to_label": to_label,
            "treats": labels, "message": message,
            "pending": comp.pending_evolution,
        }

    @_serialized
    def roam(self) -> dict:
        if self.pet.companion_id != "ember":
            self.message = "Roam is Ember's signature trail action."
            return {"ignored": True, "message": self.message}
        if self._training_active:
            self.stop_training()
        now_wall = self._wall_clock()
        ready_at = float(self.pet.roam_ready_at or 0.0)
        if now_wall < ready_at:
            remain = max(1, int(ready_at - now_wall + 0.999))
            self.message = f"Ember is resting from the last roam ({remain}s)."
            return {"ignored": True, "message": self.message}
        if self.pet.energy < 5:
            self.message = "Ember is too tired to roam. Let Ember nap first."
            return {"ignored": True, "message": self.message}
        if self.pet._napping:
            self.pet.interact("wake")
        self.pet.roam_ready_at = now_wall + ROAM_COOLDOWN_SECONDS
        self.pet.energy = self.pet._clamp(self.pet.energy - 4)
        self.pet.bond = self.pet._clamp(self.pet.bond + 3)
        self.pet.curiosity = self.pet._clamp(self.pet.curiosity + 6)
        index = int(self.pet.goal_progress.get("roams", 0) or 0)
        self.pet.goal_progress["roams"] = index + 1
        snack = ROAM_SNACKS[index % len(ROAM_SNACKS)]
        self.pet.add_food(snack, 1)
        snack_label = HUNT_FOOD_NAMES.get(snack, snack.replace("_", " "))
        gained = self.pet._award_xp(8)
        self.pet.mood = "happy"
        self.pet._mood_lock = 6
        self._set_animation("roam", loop=False)
        snack_name = str(
            (self.assets.food_items.get(snack) or {}).get("name") or
            snack_label)
        self.message = (f"Ember roams the trail and finds {snack_name}! "
                        f"+{gained} XP")
        self._update_pending_evolution(self.pet)
        self._check_goals()
        self.save()
        return {"animation": "roam", "snack": snack, "xp_gained": gained,
                "message": self.message, "cooldown": ROAM_COOLDOWN_SECONDS}

    @_serialized
    def pounce(self) -> dict:
        if self.pet.companion_id != "flicker":
            self.message = "Pounce is Flicker's signature spider action."
            return {"ignored": True, "message": self.message}
        if self._training_active:
            self.stop_training()
        now_wall = self._wall_clock()
        ready_at = float(self.pet.roam_ready_at or 0.0)
        if now_wall < ready_at:
            remain = max(1, int(ready_at - now_wall + 0.999))
            self.message = f"Flicker is resting after the last pounce ({remain}s)."
            return {"ignored": True, "message": self.message}
        if self.pet.energy < 5:
            self.message = "Flicker is too tired to pounce. Let Flicker nap first."
            return {"ignored": True, "message": self.message}
        if self.pet._napping:
            self.pet.interact("wake")
        self.pet.roam_ready_at = now_wall + ROAM_COOLDOWN_SECONDS
        self.pet.energy = self.pet._clamp(self.pet.energy - 4)
        self.pet.bond = self.pet._clamp(self.pet.bond + 3)
        self.pet.curiosity = self.pet._clamp(self.pet.curiosity + 6)
        index = int(self.pet.goal_progress.get("pounces", 0) or 0)
        self.pet.goal_progress["pounces"] = index + 1
        snack = POUNCE_SNACKS[index % len(POUNCE_SNACKS)]
        self.pet.add_food(snack, 1)
        snack_label = HUNT_FOOD_NAMES.get(snack, snack.replace("_", " "))
        gained = self.pet._award_xp(8)
        self.pet.mood = "happy"
        self.pet._mood_lock = 6
        self._set_animation("pounce", loop=False)
        snack_name = str(
            (self.assets.food_items.get(snack) or {}).get("name") or
            snack_label)
        self.message = (f"Flicker pounces and catches {snack_name}! "
                        f"+{gained} XP")
        self._update_pending_evolution(self.pet)
        self._check_goals()
        self.save()
        return {"animation": "pounce", "snack": snack, "xp_gained": gained,
                "message": self.message, "cooldown": ROAM_COOLDOWN_SECONDS}

    # -- training --------------------------------------------------------
    @_serialized
    def start_training(self) -> None:
        if self._training_active or self._evolution_active:
            return
        if self.pet._napping:
            self.pet.interact("wake")
        result = self.pet.interact("train")
        self.message = result.get("message", "Training.")
        if not result.get("training_started"):
            if result.get("animation"):
                self._set_animation(result["animation"])
            return
        now = self._clock()
        self._training_active = True
        self._cue_state = "waiting"
        self._cue_at = now + random.uniform(1.0, 2.2)
        self._cue_window = 1.15 + (0.20 if self.pet.personality == "bold" else 0)
        self._last_result = ""
        self._training_misses = 0
        self._set_animation("training", now=now, loop=True)
        self._set_drone("idle", now=now, loop=True)

    @_serialized
    def stop_training(self) -> None:
        if not self._training_active:
            return
        self._training_active = False
        self._cue_state = ""
        self._training_misses = 0
        self.message = "Training stopped."
        self._set_animation(self.pet.mood or "idle", loop=True)
        self._set_drone("idle", loop=True)

    @_serialized
    def strike(self) -> None:
        if not self._training_active:
            return
        now = self._clock()
        if self._cue_state == "strike":
            self._resolve_training(True, now)
        elif self._cue_state == "waiting":
            self._resolve_training(False, now, "Too early. Wait for the spark.")

    @_serialized
    def dodge(self) -> None:
        if not self._training_active or self._cue_state not in ("waiting", "strike"):
            return
        now = self._clock()
        result = self.pet.interact("train_miss")
        self._set_animation("dodge", now=now)
        self._set_drone("spar", now=now, loop=False)
        self._cue_state = "result"
        self._last_result = "dodge"
        self._next_cue = now + 0.9
        self.message = "Dodged the drone. No XP lost."
        self._notify("train")
        self._check_goals()
        self.save()
        if result.get("animation") == "victory":
            self._training_active = False

    @_serialized
    def _resolve_training(self, hit: bool, now: float,
                          message: str | None = None) -> None:
        result = self.pet.interact("train_hit" if hit else "train_miss")
        animation = result.get("animation") or ("training" if hit else "miss")
        if result.get("leveled_up"):
            animation = "level_up"
            self._notify("level_up")
        elif hit and result.get("opponent_animation") == "drone_reboot":
            self._notify("level_up")
        else:
            self._notify("train")
        self._set_animation(animation, now=now)
        self._set_drone(result.get("opponent_animation") or
                        ("hit" if hit else "spar"), now=now, loop=False)
        self._last_result = "hit" if hit else "miss"
        if hit:
            self._training_misses = 0
        else:
            self._training_misses += 1
        self.message = message or result.get("message") or ""
        self._update_pending_evolution(self.pet)
        self._check_goals()
        self.save()
        if result.get("animation") == "victory" or (
                hit and animation == "level_up"
                and self.pet.drone_hits == 0):
            self._training_active = False
            self._cue_state = "done"
            self._set_drone("reboot", now=now, loop=False)
            return
        if not hit and self._training_misses >= 2:
            self._training_active = False
            self._cue_state = "done"
            self.message = "Two misses. Training paused; try again when ready."
            self._set_animation("exhausted", now=now)
            return
        self._cue_state = "result"
        self._next_cue = now + 0.9

    @_serialized
    def _tick_training(self, now: float) -> None:
        if not self._training_active:
            return
        if self._cue_state == "waiting" and now >= self._cue_at:
            self._cue_state = "strike"
            self._cue_until = now + self._cue_window
            self.message = "STRIKE NOW!"
            self._set_animation("training", now=now, loop=True)
            self._set_drone("spar", now=now, loop=True)
            self._notify("train")
            return
        if self._cue_state == "strike" and now >= self._cue_until:
            self._resolve_training(False, now, "Too slow. No XP lost.")
            return
        if self._cue_state == "result" and now >= self._next_cue:
            self._cue_state = "waiting"
            self._last_result = ""
            self._cue_at = now + random.uniform(0.9, 1.9)
            self.message = "Watch the drone..."
            self._set_animation("training", now=now, loop=True)
            self._set_drone("idle", now=now, loop=True)

    # -- goals, journal, events and rare moments -------------------------
    @_serialized
    def _check_goals(self) -> None:
        completed = set(self.pet.completed_goals)
        for goal in self.assets.goals:
            gid = str(goal.get("id") or "")
            target = int(goal.get("target", 0) or 0)
            if not gid or gid in completed or target <= 0:
                continue
            if int(self.pet.goal_progress.get(gid, 0)) < target:
                continue
            completed.add(gid)
            self.pet.completed_goals.append(gid)
            reward = goal.get("reward") or {}
            ember = int(reward.get("ember", 0) or 0)
            if ember:
                self.pet.ember_bits += ember
            for item_id, count in (reward.items() if isinstance(reward, dict) else []):
                if item_id == "ember":
                    continue
                if item_id in FOOD:
                    self.pet.add_food(item_id, int(count or 0))
            self.pet.record_milestone("goal_complete")
            self.message = f"Goal complete: {goal.get('name', gid)}"
            self._set_animation("task_complete")

    def journal_lines(self) -> list[str]:
        lines = ["# Shared milestone journal",
                 "Categories only; never task content.", ""]
        if not self.pet.journal:
            lines.append("(empty)")
        for entry in reversed(self.pet.journal[-10:]):
            try:
                stamp = time.strftime("%m-%d %H:%M",
                                      time.localtime(entry.get("at", 0)))
            except (OSError, ValueError):
                stamp = "?"
            lines.append(f"{stamp}  {entry.get('category', '?')}")
        return lines

    def goal_lines(self) -> list[str]:
        lines = [f"# {self.display_name()} goals",
                 "No deadlines. Progress is local.", ""]
        completed = set(self.pet.completed_goals)
        for goal in self.assets.goals:
            gid = str(goal.get("id") or "")
            target = int(goal.get("target", 0) or 0)
            done = gid in completed
            progress = int(self.pet.goal_progress.get(gid, 0))
            mark = "✓" if done else "·"
            lines.append(
                f"{mark} {goal.get('name', gid)}  {min(progress, target)}/{target}")
            if done:
                lines.append("   reward claimed")
        return lines

    def food_items(self) -> list[dict]:
        rows = []
        for item_id, count in self.pet.food_inventory.items():
            if count <= 0:
                continue
            meta = self.assets.food_items.get(item_id, {})
            rows.append({
                "id": item_id,
                "name": meta.get("name", item_id.replace("_", " ").title()),
                "count": count,
                "hunger": meta.get("hunger_restore",
                                   FOOD.get(item_id, {}).get("hunger", 0)),
                "energy": meta.get("energy_restore",
                                   FOOD.get(item_id, {}).get("energy", 0)),
                "bond": meta.get("bond_restore",
                                 FOOD.get(item_id, {}).get("bond", 0)),
            })
        return rows

    @_serialized
    def route_event(self, event_name: str) -> dict:
        if self._training_active:
            return {"ignored": True}
        result = self.pet.handle_event(event_name)
        if result.get("ignored"):
            return result
        self.message = result.get("message", "")
        self._set_animation(result.get("animation") or "alert")
        if event_name == "new_alert":
            self._notify("alert")
        self.save()
        return result

    @_serialized
    def _tick_rare(self, now: float) -> None:
        if (self._training_active or self._evolution_active or
                self.pet._napping or now < self._rare_next):
            return
        if self._anim_name and not self._anim_loop and now < self._anim_until:
            return
        if self.pet.mood not in ("idle", "curious", "happy", "affectionate"):
            self._rare_next = now + 6.0
            return
        name = random.choice(("rare_tail", "rare_sneeze", "rare_play"))
        self._set_animation(name, now=now)
        self.pet.rare_moments += 1
        self.pet.record_milestone("rare_moment")
        self.message = f"{self.display_name()} has a rare ember moment."
        low, high = ((24, 44) if self.pet.personality == "curious" else (60, 120))
        self._rare_next = now + random.uniform(low, high)
        self.save()

    @_serialized
    def _tick_reminder(self, now: float) -> None:
        if not self.pet.settings.get("care_reminders_enabled", False):
            return
        if self._evolution_active:
            return
        if now < self._reminder_next or self._training_active:
            return
        if self.pet.hunger >= 25 and self.pet.energy >= 20:
            return
        name = self.display_name()
        self.message = (f"{name} is hungry." if self.pet.hunger < 25
                        else f"{name} is tired. A nap would help.")
        self._set_animation("alert", now=now)
        cooldown = float(self.pet.settings.get(
            "care_reminder_cooldown_seconds", 1800) or 1800)
        self._reminder_next = now + cooldown
        self._notify("alert")

    def _notify(self, kind: str) -> None:
        callback = self._feedback
        if callback is None:
            return
        try:
            callback(kind)
        except Exception:
            pass

    # -- status ----------------------------------------------------------
    @_serialized
    def status(self) -> dict:
        data = self.pet.status()
        cid = self.pet.companion_id
        is_ember = cid == "ember"
        is_flicker = cid == "flicker"
        is_stage = self.assets.is_stage_companion(cid)
        stages = self.assets.stages_for(cid)
        valid = [str(row.get("id") or "") for row in stages]
        starter = valid[0] if valid else ""
        stage = (self.pet.stage if self.pet.stage in valid else
                 (starter if is_stage else ""))
        stage_info = self.assets.stage_info(cid, stage) if is_stage else {}
        next_stage = self.assets.next_stage(cid, stage) if is_stage else ""
        next_info = (self.assets.stage_info(cid, next_stage)
                     if next_stage else {})
        now_wall = self._wall_clock()
        roam_ready_at = float(self.pet.roam_ready_at or 0.0)
        roam_ready_in = max(0, int(roam_ready_at - now_wall + 0.999)) \
            if roam_ready_at > now_wall else 0
        data.update({
            "companion": self.active_companion,
            "companion_name": self.display_name(),
            "species": str((self.assets.companion_def(self.active_companion)
                            or {}).get("species") or ""),
            "is_ember": is_ember,
            "is_flicker": is_flicker,
            "is_stage_companion": is_stage,
            "stage": stage,
            "stage_label": self.assets.stage_label(cid, stage)
            if is_stage else "",
            "stage_index": self.assets.stage_index(cid, stage)
            if is_stage else 0,
            "next_stage": next_stage,
            "next_stage_level": int(next_info.get("min_level", 0) or 0),
            "pending_evolution": self.pet.pending_evolution if is_stage else "",
            "evolution_active": self._evolution_active,
            "perk": str(stage_info.get("perk") or ""),
            "perk_label": str(stage_info.get("perk_label") or ""),
            "roam_ready_in": roam_ready_in if is_stage else 0,
            "special_action": ("roam" if is_ember else
                               ("pounce" if is_flicker else "")),
            "message": self.message,
            "training": self._training_active,
            "cue": self._cue_state,
            "hits": self.pet.drone_hits,
            "hits_required": self.pet.hits_required,
            "glow": self.pet.settings.get("glow", "standard"),
            "goals": list(self.assets.goals),
            "journal": list(self.pet.journal[-10:]),
            "reduce_motion": bool(self.pet.settings.get("reduce_motion", False)),
            "high_contrast": bool(self.pet.settings.get("high_contrast", False)),
            "sound_enabled": bool(self.pet.settings.get("sound_enabled", False)),
            "haptics_enabled": bool(self.pet.settings.get(
                "haptics_enabled", False)),
            "auto_dim_seconds": int(self.pet.settings.get(
                "auto_dim_seconds", 60) or 0),
            "brightness": int(self.pet.settings.get("brightness", 70) or 70),
            "care_reminders_enabled": bool(self.pet.settings.get(
                "care_reminders_enabled", False)),
            "offline_progress_enabled": bool(self.pet.settings.get(
                "offline_progress_enabled", True)),
            "hunt_enabled": bool(self.pet.settings.get("hunt_enabled", True)),
            "hunt_captures_total": int(self.pet.settings.get(
                "hunt_captures_total", 0) or 0),
            "equipped_drone": self.pet.drone_skin,
        })
        return data

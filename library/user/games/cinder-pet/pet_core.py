"""Portable Cinder Pet behavior core.

This is the standalone Pager copy of the companion model from Cinder:
needs/decay, 16 foods, timed training, personalities, XP/levels and unlocks,
goals, journal, rare moments, schema-v2 atomic save/load and capped offline
progress.  Uses only the Python standard library.
"""

from __future__ import annotations

import json
import os
import time


FOOD = {
    "paw_treat": {"hunger": 18, "energy": 2},
    "ember_fish_strip": {"hunger": 24, "energy": 3},
    "heat_berries": {"hunger": 16, "energy": 2},
    "ember_bowl": {"hunger": 34, "energy": 6},
    "moon_cookie": {"hunger": 22, "energy": 4},
    "honeycomb": {"hunger": 26, "energy": 4},
    "glow_mushroom": {"hunger": 20, "energy": 3},
    "firefruit": {"hunger": 28, "energy": 4},
    "ember_elixir": {"hunger": 12, "energy": 18},
    "water_flask": {"hunger": 4, "energy": 8},
    "snack_sack": {"hunger": 30, "energy": 5},
    "fish_treat": {"hunger": 24, "energy": 3},
    "golden_paw_cookie": {"hunger": 40, "energy": 8, "bond": 5},
    "comet_berries": {"hunger": 26, "energy": 8},
    "charcoal_kibble": {"hunger": 20, "energy": 2},
    "levelup_feast": {"hunger": 50, "energy": 10, "bond": 8},
    # Ember companion treats (Ember_Companion_Asset_Pack items)
    "ember_berry": {"hunger": 18, "energy": 3},
    "char_fish": {"hunger": 24, "energy": 3},
    "fireleaf": {"hunger": 14, "energy": 4},
    "warm_water": {"hunger": 4, "energy": 10},
    # Flicker companion treats (Fire_Jumping_Spider_Companion_Pack items)
    "warm_cricket": {"hunger": 22, "energy": 3},
    "water_drop": {"hunger": 4, "energy": 9},
}
#: Needs are tuned so a healthy pet lasts roughly 3.5 hours awake, and a nap
#: refills energy in about five minutes.  Training is the repeatable food loop:
#: every completed round finds a snack, with better food on streaks.
HUNGER_DECAY = 0.008
BOND_DECAY = 0.008
CURIOSITY_DECAY = 0.01
ENERGY_DECAY = 0.008
NAP_RESTORE = 0.35
OFFLINE_RATE_CAP = 0.08
OFFLINE_FLOORS = {"hunger": 20.0, "energy": 15.0, "bond": 20.0}
BALANCE_REV = 1
CARE_PACKAGE = {"charcoal_kibble": 2, "heat_berries": 1,
                "water_flask": 1}
TRAINING_FOOD_NAMES = {"charcoal_kibble": "kibble",
                       "heat_berries": "berries",
                       "ember_fish_strip": "fish",
                       "fireleaf": "fireleaf",
                       "ember_berry": "ember berry",
                       "char_fish": "char fish",
                       "warm_cricket": "warm cricket",
                       "water_drop": "water drop"}
STARTING_FOOD = {"paw_treat": 3, "ember_fish_strip": 1,
                 "heat_berries": 2, "water_flask": 1}
EMBER_STARTING_FOOD = {"ember_berry": 3, "char_fish": 1,
                       "fireleaf": 2, "warm_water": 1}
FLICKER_STARTING_FOOD = {"ember_berry": 2, "warm_cricket": 2,
                         "fireleaf": 2, "water_drop": 1}
DEFAULT_SETTINGS = {
    "sound_enabled": False, "reduce_motion": False,
    "high_contrast": False, "event_reactions_enabled": True,
    "care_reminders_enabled": False, "offline_progress_enabled": True,
    "offline_time_cap_seconds": 28800, "offline_rate_multiplier": 0.08,
    "care_reminder_cooldown_seconds": 1800,
    "personality": "curious", "glow": "standard", "key_preset": "ftz",
    "companion": "cinder",
}
LEVEL_REWARDS = {
    2: ("pet_cosmetic", "scarf", 0),
    3: ("food", "ember_bowl", 1),
    4: ("drone_skin", "verdant", 0),
    5: ("pet_cosmetic", "goggles", 0),
    6: ("food", "moon_cookie", 2),
    8: ("pet_cosmetic", "crown", 0),
    10: ("drone_skin", "frost", 0),
    12: ("food", "ember_elixir", 1),
    15: ("pet_cosmetic", "headset", 0),
    18: ("drone_skin", "nova", 0),
    20: ("badge", "ember_master", 0),
    25: ("food", "levelup_feast", 1),
}
EMBER_LEVEL_REWARDS = {
    3: ("food", "ember_berry", 2),
    6: ("food", "char_fish", 2),
    8: ("food", "fireleaf", 3),
    12: ("food", "warm_water", 2),
    20: ("food", "levelup_feast", 1),
}
FLICKER_LEVEL_REWARDS = {
    3: ("food", "warm_cricket", 2),
    6: ("food", "water_drop", 2),
    8: ("food", "ember_berry", 3),
    12: ("food", "fireleaf", 2),
    20: ("food", "levelup_feast", 1),
}
EVENTS = {
    "task_complete": ("task_complete", "Cinder task complete."),
    "new_alert": ("alert_reaction", "A new Cinder alert arrived."),
    "task_failed": ("task_failed", "That task did not complete. Try again when ready."),
    "discovery": ("discovery", "New activity discovered."),
}


class Pet:
    MAX_LEVEL = 50

    def __init__(self):
        self.hunger = 72.0
        self.energy = 76.0
        self.bond = 64.0
        self.curiosity = 35.0
        self.level = 1
        self.xp = 0
        self.ember_bits = 0
        self.training_wins = 0
        self.drone_hits = 0
        self.food_inventory = dict(STARTING_FOOD)
        self.unlocked_cosmetics = []
        self.equipped_cosmetic = "none"
        self.unlocked_drone_skins = ["ember"]
        self.drone_skin = "ember"
        self.unlocked_badges = []
        self.settings = dict(DEFAULT_SETTINGS)
        self.mood = "idle"
        self.last_animation = None
        self.last_unlocks = []
        self._last_levels_gained = 0
        self._mood_lock = 0.0
        self._napping = False
        self._alert = False
        self._alert_remaining = 0.0
        self._last_saved_at = time.time()
        self.companion_id = "cinder"
        self.display_name = "Cinder"
        self.stage = ""
        self.pending_evolution = ""
        self.roam_ready_at = 0.0
        self.personality = "curious"
        self.training_attempts = 0
        self.training_successes = 0
        self.goal_progress = {"hits": 0, "feeds": 0, "wins": 0}
        self.completed_goals = []
        self.journal = []
        self.rare_moments = 0

    @staticmethod
    def xp_to_next(level):
        return 50 + 25 * max(1, int(level))

    @property
    def hits_required(self):
        return min(6, 3 + max(0, self.level - 1) // 8)

    @staticmethod
    def _clamp(value):
        return max(0.0, min(100.0, float(value)))

    def tick(self, elapsed_seconds):
        """Advance needs; a caller can pass a capped offline interval too."""
        dt = max(0.0, min(float(elapsed_seconds), 28800.0))
        mellow = 0.75 if self.personality == "mellow" else 1.0
        curious = 0.65 if self.personality == "curious" else 1.0
        self.hunger = self._clamp(self.hunger - HUNGER_DECAY * mellow * dt)
        self.bond = self._clamp(self.bond - BOND_DECAY * mellow * dt)
        self.curiosity = self._clamp(self.curiosity - CURIOSITY_DECAY * curious * dt)
        self._mood_lock = max(0.0, self._mood_lock - dt)
        self._alert_remaining = max(0.0, self._alert_remaining - dt)
        if self._alert_remaining == 0:
            self._alert = False
        if self._napping:
            self.energy = self._clamp(self.energy + NAP_RESTORE * dt)
        else:
            self.energy = self._clamp(self.energy - ENERGY_DECAY * dt)
        self.mood = self._choose_mood()
        return self.mood

    def set_personality(self, personality):
        """Select Curious, Bold, or Mellow behavior for future ticks and drills."""
        if personality not in ("curious", "bold", "mellow"):
            raise ValueError("personality must be curious, bold, or mellow")
        self.personality = personality
        self.settings["personality"] = personality

    def record_milestone(self, category):
        """Keep a short local category-only journal; never pass task content here."""
        allowed = {"task_complete", "new_alert", "task_failed", "discovery",
                   "level_up", "rare_moment", "goal_complete", "evolution"}
        if category not in allowed:
            raise ValueError("unknown milestone category")
        self.journal.append({"category": category, "at": time.time()})
        if len(self.journal) > 10:
            del self.journal[:-10]

    def _choose_mood(self):
        if self.energy < 18 or self._napping:
            return "sleepy"
        if self.hunger < 22:
            return "hungry"
        if self.bond < 20:
            return "lonely"
        if self._alert:
            return "alert"
        if self._mood_lock > 0:
            return self.mood
        if self.curiosity > 68:
            return "curious"
        if self.hunger > 62 and self.energy > 42 and self.bond > 55:
            return "happy"
        return "idle"

    def interact(self, action, item_id="paw_treat"):
        """Apply feed/play/pet/train/nap actions and return UI event data."""
        action = action.lower().strip()
        self.last_animation = None
        self.last_unlocks = []
        result = {"action": action, "animation": None, "xp_gained": 0,
                  "opponent_animation": None, "leveled_up": False,
                  "levels_gained": 0, "unlocks": [],
                  "message": ""}

        if action == "feed":
            if item_id not in FOOD:
                raise ValueError("unknown food item: " + item_id)
            if self.food_inventory.get(item_id, 0) <= 0:
                result["message"] = "No " + item_id.replace("_", " ") + " left."
                result["mood"] = self.mood
                return result
            item = FOOD[item_id]
            self.food_inventory[item_id] -= 1
            self.hunger = self._clamp(self.hunger + item.get("hunger", 0))
            self.energy = self._clamp(self.energy + item.get("energy", 0))
            self.bond = self._clamp(self.bond + item.get("bond", 0))
            self._napping = False
            self._mood_lock = 8
            if self.companion_id == "ember" and self.stage == "kindling":
                # Kindling passive: Warm Start (+2 bond from feeding).
                self.bond = self._clamp(self.bond + 2)
            self.mood = "happy"
            self.goal_progress["feeds"] = self.goal_progress.get("feeds", 0) + 1
            message = f"{self.display_name} enjoyed the treat."
            if item.get("energy"):
                message += f" +{item['energy']} energy."
            result.update(animation="feeding", message=message)

        elif action == "train":
            if self.energy < 10:
                self.mood = "sleepy"
                result.update(animation="exhausted", message=f"Too tired. Let {self.display_name} rest.", mood=self.mood)
                self.last_animation = result["animation"]
                return result
            if self.hunger < 8:
                result.update(animation="hungry", message=f"Too hungry to train. Feed {self.display_name} first.", mood="hungry")
                self.last_animation = result["animation"]
                return result
            # Begin the timed drill. Call resolve_training(hit=True/False) when
            # the user's strike lands inside/outside the telegraph window.
            result.update(animation="drone_spar", message="Watch for the spark, then strike.", training_started=True)
            self.last_animation = result["animation"]
            return result

        elif action in ("train_hit", "train_miss"):
            hit = action == "train_hit"
            self.training_attempts += 1
            if not hit:
                self.energy = self._clamp(self.energy - 1)
                self.hunger = self._clamp(self.hunger - 1)
                result.update(animation="miss", opponent_animation="drone_spar", message="Missed the cue. No XP lost.")
                self.last_animation = result["animation"]
                return result
            self.training_successes += 1
            self.energy = self._clamp(self.energy - 3)
            self.hunger = self._clamp(self.hunger - 2)
            self.bond = self._clamp(self.bond + 2)
            self.curiosity = self._clamp(self.curiosity + 7)
            self.drone_hits += 1
            self.goal_progress["hits"] = self.goal_progress.get("hits", 0) + 1
            xp = 18 + (2 if self.personality == "bold" else 0)
            animation = "training_target"
            result["opponent_animation"] = "drone_hit"
            round_done = self.drone_hits >= self.hits_required
            drops: list[str] = []
            if round_done:
                self.drone_hits = 0
                self.training_wins += 1
                self.goal_progress["wins"] = self.goal_progress.get("wins", 0) + 1
                xp += 12
                self.energy = self._clamp(self.energy + 3)
                animation = "victory"
                result["opponent_animation"] = "drone_reboot"
                drops = self._award_training_food()
                if self.training_wins == 1 and "first_round" not in self.unlocked_badges:
                    self.unlocked_badges.append("first_round")
                    self.last_unlocks.append({"type": "badge", "id": "first_round"})
            if ((self.companion_id == "ember" and self.stage == "ember") or
                    (self.companion_id == "flicker" and
                     self.stage == "firejumper")):
                # Ember Stoked / Flicker Pounce: +10% training XP.
                xp = int(round(xp * 1.10))
            if round_done:
                message = f"+{xp} XP"
                if drops:
                    message += " · " + " + ".join(drops)
                else:
                    message += " · round complete"
            else:
                message = f"+{xp} XP. Practice hit landed."
            result["xp_gained"] = self._award_xp(xp)
            result["leveled_up"] = self._last_levels_gained > 0
            result["levels_gained"] = self._last_levels_gained
            result["unlocks"] = list(self.last_unlocks)
            if result["leveled_up"]:
                animation = "level_up"
                message = "Level up! New reward unlocked."
            self.mood = "happy"
            self._mood_lock = 5
            result.update(animation=animation, message=message)

        elif action == "play":
            self.energy = self._clamp(self.energy - 10)
            self.bond = self._clamp(self.bond + 9)
            if self.companion_id == "flicker" and self.stage == "sparklet":
                # Sparklet passive: Skitter (+2 bond from playing).
                self.bond = self._clamp(self.bond + 2)
            self.curiosity = self._clamp(self.curiosity + 18)
            self._napping = False
            self._mood_lock = 7
            self.mood = "happy"
            result.update(animation="happy", message="Play session logged.")

        elif action == "pet":
            self.bond = self._clamp(self.bond + 15)
            self.energy = self._clamp(self.energy + 3)
            self._napping = False
            self._mood_lock = 6
            self.mood = "affectionate"
            result.update(animation="affectionate", message=f"{self.display_name} leans into your hand.")

        elif action in ("nap", "sleep"):
            self._napping = True
            self._alert = False
            self.mood = "sleepy"
            result.update(animation="sleepy", message="Napping; energy restores over time.")

        elif action == "wake":
            self._napping = False
            self.mood = "curious"
            self._mood_lock = 3
            result.update(animation="curious", message="Awake again. Ears up.")

        elif action == "equip_cosmetic":
            if item_id not in self.unlocked_cosmetics:
                raise ValueError("cosmetic is not unlocked: " + item_id)
            self.equipped_cosmetic = item_id
            result.update(animation=item_id, message="Cosmetic equipped.")

        elif action == "equip_drone_skin":
            if item_id not in self.unlocked_drone_skins:
                raise ValueError("drone skin is not unlocked: " + item_id)
            self.drone_skin = item_id
            result["message"] = "Practice target skin equipped."

        elif action == "alert":
            self._alert = True
            self.mood = "alert"
            self._mood_lock = 4
            result.update(animation="alert", message=f"New activity caught {self.display_name}'s attention.")

        elif action == "dismiss":
            self._alert = False
            self._alert_remaining = 0.0
            result["message"] = "Alert dismissed."

        else:
            raise ValueError("unknown pet action: " + action)

        self.last_animation = result["animation"]
        result["mood"] = self.mood
        result["unlocks"] = list(self.last_unlocks)
        return result

    def handle_event(self, event_name):
        """Route a local Cinder UI event to an optional pet reaction."""
        if not self.settings.get("event_reactions_enabled", True):
            return {"ignored": True, "message": f"{self.display_name} event reactions are disabled."}
        if event_name not in EVENTS:
            return {"ignored": True, "message": "No pet reaction is mapped to this event."}
        animation, message = EVENTS[event_name]
        self.last_animation = animation
        self.mood = "alert" if event_name == "new_alert" else "happy"
        self._alert = event_name == "new_alert"
        self._alert_remaining = 8.0 if self._alert else 0.0
        self.record_milestone(event_name)
        return {"ignored": False, "event": event_name,
                "animation": animation, "mood": self.mood, "message": message}

    def _award_xp(self, amount):
        self.xp += int(amount)
        gained = int(amount)
        self._last_levels_gained = 0
        while self.level < self.MAX_LEVEL and self.xp >= self.xp_to_next(self.level):
            self.xp -= self.xp_to_next(self.level)
            self.level += 1
            self._last_levels_gained += 1
            self.energy = self._clamp(self.energy + 2)
            self.bond = self._clamp(self.bond + 1)
            self.ember_bits += 5
            if self.companion_id == "ember":
                table = EMBER_LEVEL_REWARDS
            elif self.companion_id == "flicker":
                table = FLICKER_LEVEL_REWARDS
            else:
                table = LEVEL_REWARDS
            reward = table.get(self.level)
            if not reward:
                continue
            kind, item_id, count = reward
            if kind == "food":
                self.add_food(item_id, count)
            elif kind == "pet_cosmetic" and item_id not in self.unlocked_cosmetics:
                self.unlocked_cosmetics.append(item_id)
            elif kind == "drone_skin" and item_id not in self.unlocked_drone_skins:
                self.unlocked_drone_skins.append(item_id)
            elif kind == "badge" and item_id not in self.unlocked_badges:
                self.unlocked_badges.append(item_id)
            self.last_unlocks.append({"type": kind, "id": item_id, "count": count})
        return gained

    def _award_training_food(self) -> list[str]:
        """Give every won round a snack, with better drops on longer streaks."""
        if self.companion_id == "ember":
            drops = [("fireleaf", 1)]
            if self.training_wins % 2 == 0:
                drops.append(("ember_berry", 1))
            if self.training_wins % 5 == 0:
                drops.append(("char_fish", 1))
        elif self.companion_id == "flicker":
            drops = [("fireleaf", 1)]
            if self.training_wins % 2 == 0:
                drops.append(("ember_berry", 1))
            if self.training_wins % 5 == 0:
                drops.append(("warm_cricket", 1))
        else:
            drops = [("charcoal_kibble", 1)]
            if self.training_wins % 2 == 0:
                drops.append(("heat_berries", 1))
            if self.training_wins % 5 == 0:
                drops.append(("ember_fish_strip", 1))
        labels = []
        for item_id, count in drops:
            self.add_food(item_id, count)
            name = TRAINING_FOOD_NAMES.get(item_id,
                                           item_id.replace("_", " "))
            labels.append(name if count == 1 else f"{count}× {name}")
        return labels

    def add_food(self, item_id, count=1):
        if item_id not in FOOD:
            raise ValueError("unknown food item: " + item_id)
        self.food_inventory[item_id] = max(0, self.food_inventory.get(item_id, 0) + int(count))

    def save_state(self, now=None):
        now = float(time.time() if now is None else now)
        self._last_saved_at = now
        return {
            "schema_version": 2, "saved_at": now,
            "hunger": self.hunger, "energy": self.energy,
            "bond": self.bond, "curiosity": self.curiosity,
            "level": self.level, "xp": self.xp, "ember_bits": self.ember_bits,
            "training_wins": self.training_wins, "drone_hits": self.drone_hits,
            "food_inventory": dict(self.food_inventory),
            "unlocked_cosmetics": list(self.unlocked_cosmetics),
            "equipped_cosmetic": self.equipped_cosmetic,
            "unlocked_drone_skins": list(self.unlocked_drone_skins),
            "drone_skin": self.drone_skin,
            "unlocked_badges": list(self.unlocked_badges),
            "settings": dict(self.settings), "napping": self._napping,
            "display_name": self.display_name, "personality": self.personality,
            "companion_id": self.companion_id, "stage": self.stage,
            "pending_evolution": self.pending_evolution,
            "roam_ready_at": self.roam_ready_at,
            "training_attempts": self.training_attempts,
            "training_successes": self.training_successes,
            "goal_progress": dict(self.goal_progress),
            "completed_goals": list(self.completed_goals),
            "journal": list(self.journal[-10:]),
            "rare_moments": self.rare_moments,
        }

    def restore_state(self, state, now=None):
        """Restore saved data and apply a capped, gentle offline decay."""
        now = float(time.time() if now is None else now)
        for key in ("hunger", "energy", "bond", "curiosity"):
            setattr(self, key, self._clamp(state.get(key, getattr(self, key))))
        for key in ("level", "xp", "ember_bits", "training_wins", "drone_hits"):
            setattr(self, key, max(0, int(state.get(key, getattr(self, key)))))
        self.level = min(self.MAX_LEVEL, max(1, self.level))
        self.food_inventory = {k: max(0, int(v)) for k, v in state.get("food_inventory", STARTING_FOOD).items() if k in FOOD}
        self.unlocked_cosmetics = list(state.get("unlocked_cosmetics", []))
        self.equipped_cosmetic = state.get("equipped_cosmetic", "none")
        self.unlocked_drone_skins = list(state.get("unlocked_drone_skins", ["ember"]))
        self.drone_skin = state.get("drone_skin", "ember")
        self.unlocked_badges = list(state.get("unlocked_badges", []))
        self.settings.update(state.get("settings", {}))
        if float(self.settings.get("offline_rate_multiplier", OFFLINE_RATE_CAP)
                 or 0) > OFFLINE_RATE_CAP:
            self.settings["offline_rate_multiplier"] = OFFLINE_RATE_CAP
        if int(self.settings.get("balance_rev", 0) or 0) < BALANCE_REV:
            if sum(self.food_inventory.values()) == 0:
                for item_id, count in CARE_PACKAGE.items():
                    self.add_food(item_id, count)
            self.settings["balance_rev"] = BALANCE_REV
        self.personality = state.get("personality", self.settings.get("personality", "curious"))
        if self.personality not in ("curious", "bold", "mellow"):
            self.personality = "curious"
        self.settings["personality"] = self.personality
        self.training_attempts = max(0, int(state.get("training_attempts", 0)))
        self.training_successes = max(0, int(state.get("training_successes", 0)))
        self.goal_progress.update(state.get("goal_progress", {}))
        self.completed_goals = list(state.get("completed_goals", []))
        self.journal = list(state.get("journal", []))[-10:]
        self.rare_moments = max(0, int(state.get("rare_moments", 0)))
        self.companion_id = str(state.get("companion_id", self.companion_id)
                                or self.companion_id)
        self.display_name = str(state.get("display_name", self.display_name)
                                or self.display_name)
        self.stage = str(state.get("stage", self.stage) or self.stage)
        self.pending_evolution = str(state.get("pending_evolution",
                                                self.pending_evolution) or "")
        try:
            self.roam_ready_at = float(state.get("roam_ready_at",
                                                 self.roam_ready_at) or 0.0)
        except (TypeError, ValueError):
            self.roam_ready_at = 0.0
        self._napping = bool(state.get("napping", False))
        self._alert = False
        self._alert_remaining = 0.0
        self._last_saved_at = float(state.get("saved_at", now))
        offline = max(0.0, now - self._last_saved_at)
        if self.settings.get("offline_progress_enabled", True):
            cap = max(0.0, float(self.settings.get("offline_time_cap_seconds", 28800)))
            rate = max(0.0, min(1.0, float(self.settings.get(
                "offline_rate_multiplier", OFFLINE_RATE_CAP))))
            applied = min(offline, cap) * rate
            before = {key: getattr(self, key) for key in OFFLINE_FLOORS}
            self.tick(applied)
            # Never return to a zeroed pet after a long absence.  The floor
            # cannot raise a pet that was already below it before the break.
            for key, floor in OFFLINE_FLOORS.items():
                setattr(self, key, max(getattr(self, key),
                                       min(floor, before[key])))
        self._last_saved_at = now
        return {"offline_seconds": int(offline), "cap_seconds": int(self.settings.get("offline_time_cap_seconds", 28800))}

    def save_to_file(self, path, now=None):
        """Atomically save state as JSON so interrupted writes don't corrupt it."""
        payload = self.save_state(now)
        folder = os.path.dirname(os.path.abspath(path)) or "."
        os.makedirs(folder, exist_ok=True)
        temp_path = os.path.join(
            folder, ".pwnagachi_%d_%d.tmp" % (os.getpid(), time.time_ns()))
        fd = None
        try:
            fd = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            stream = os.fdopen(fd, "w", encoding="utf-8")
            fd = None
            with stream:
                json.dump(payload, stream, separators=(",", ":"))
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_path, path)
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

    def load_from_file(self, path, now=None):
        if not os.path.exists(path):
            return {"offline_seconds": 0, "cap_seconds": self.settings["offline_time_cap_seconds"]}
        with open(path, "r", encoding="utf-8") as stream:
            state = json.load(stream)
        return self.restore_state(state, now)

    def status(self):
        return {
            "display_name": self.display_name, "personality": self.personality,
            "companion_id": self.companion_id, "stage": self.stage,
            "pending_evolution": self.pending_evolution,
            "roam_ready_at": self.roam_ready_at,
            "mood": self.mood, "hunger": round(self.hunger),
            "energy": round(self.energy), "bond": round(self.bond),
            "curiosity": round(self.curiosity), "level": self.level,
            "xp": self.xp, "xp_to_next": self.xp_to_next(self.level),
            "ember_bits": self.ember_bits, "training_wins": self.training_wins,
            "drone_hits": self.drone_hits, "hits_required": self.hits_required,
            "training_accuracy": (self.training_successes / self.training_attempts
                                   if self.training_attempts else None),
            "goal_progress": dict(self.goal_progress),
            "completed_goals": list(self.completed_goals),
            "journal_entries": len(self.journal),
            "food_inventory": dict(self.food_inventory),
            "unlocked_cosmetics": list(self.unlocked_cosmetics),
            "equipped_cosmetic": self.equipped_cosmetic,
            "unlocked_drone_skins": list(self.unlocked_drone_skins),
            "drone_skin": self.drone_skin,
            "unlocked_badges": list(self.unlocked_badges), "napping": self._napping,
        }

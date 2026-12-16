"""PetService animation, training, feedback and persistence tests."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from conftest import FakeClock

from pet_service import PetService

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def _service(tmp_path, clock=None, feedback=None):
    clock = clock or FakeClock()
    return PetService(tmp_path / "pet-state", asset_root=ASSETS,
                      feedback=feedback, clock=clock, wall_clock=clock), clock


def test_feed_saves_and_reloads(tmp_path):
    service, _clock = _service(tmp_path)
    before = service.pet.hunger
    count = service.pet.food_inventory["paw_treat"]
    result = service.feed("paw_treat")
    assert result["animation"] == "feeding"
    assert service.pet.food_inventory["paw_treat"] == count - 1
    assert service.pet.hunger >= before
    assert os.path.isfile(service.save_path)
    assert stat.S_IMODE(os.stat(service.save_path).st_mode) == 0o600

    reloaded, _ = _service(tmp_path)
    assert reloaded.pet.food_inventory["paw_treat"] == count - 1
    assert reloaded.pet.hunger >= before


def test_atomic_save_leaves_no_temp_files(tmp_path):
    service, _clock = _service(tmp_path)
    service.feed("paw_treat")
    assert os.listdir(service.data_dir) == ["pet.json"]
    with open(service.save_path, "r", encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["schema_version"] == 3
    assert payload["active_companion"] == "cinder"
    assert set(payload["companions"]) == {"cinder", "ember", "flicker"}
    assert payload["companions"]["ember"]["stage"] == "kindling"
    assert payload["companions"]["flicker"]["stage"] == "sparklet"
    assert "pager" not in payload  # pager settings live in the settings map


def test_corrupt_save_is_preserved_and_service_starts_fresh(tmp_path):
    state = tmp_path / "pet-state"
    state.mkdir(parents=True)
    (state / "pet.json").write_text("{not json", encoding="utf-8")
    service, _clock = _service(tmp_path)
    assert service.pet.level == 1
    assert os.path.isfile(os.path.join(str(state), "pet.json.corrupt"))
    assert "awake" in service.message
    service.feed("paw_treat")
    assert os.path.isfile(os.path.join(str(state), "pet.json"))


def test_training_cue_strike_hit_and_food_round(tmp_path):
    feedback: list[str] = []
    service, clock = _service(tmp_path, feedback=feedback.append)
    service.pet.hunger = 100
    service.pet.energy = 100
    service.start_training()
    assert service._training_active
    assert service._cue_state == "waiting"
    clock.advance(3.0)
    service.tick(clock())
    assert service._cue_state == "strike"
    service.strike()
    assert service.pet.xp > 0
    assert service.pet.training_attempts == 1
    assert service._training_active
    assert "train" in feedback
    # Complete the round: reset result -> waiting, then strike three hits.
    while service._training_active and service.pet.training_wins == 0:
        service.pet.hunger = 100
        service.pet.energy = 100
        now = clock.value
        service.tick(now + 1.0)
        if service._cue_state != "strike":
            service._cue_at = clock() - 0.01
            service.tick(clock())
        service.strike()
    assert service.pet.training_wins == 1
    assert service.pet.food_inventory["charcoal_kibble"] >= 1


def test_training_two_misses_pause_and_stop(tmp_path):
    service, clock = _service(tmp_path)
    service.pet.hunger = 100
    service.pet.energy = 100
    service.start_training()
    # Strike while waiting is an early miss.
    service.strike()
    assert service._last_result == "miss"
    assert service._training_misses == 1
    clock.advance(1.0)
    service.tick(clock())
    assert service._cue_state == "waiting"
    clock.advance(2.5)
    service.tick(clock())
    assert service._cue_state == "strike"
    clock.advance(2.0)  # too slow
    service.tick(clock())
    assert not service._training_active
    assert service._cue_state == "done"
    assert "Two misses" in service.message
    assert service._anim_name == "exhausted"

    service.start_training()
    assert service._training_active
    service.stop_training()
    assert not service._training_active
    assert service.message == "Training stopped."


def test_training_dodge(tmp_path):
    service, clock = _service(tmp_path)
    service.pet.hunger = 100
    service.pet.energy = 100
    service.start_training()
    clock.advance(3.0)
    service.tick(clock())
    service.dodge()
    assert service._last_result == "dodge"
    assert service._anim_name == "dodge"
    assert service._drone_name == "spar"
    assert "L/R" not in service.message
    assert "Dodged" in service.message


def test_training_blocked_when_tired_or_hungry(tmp_path):
    service, _clock = _service(tmp_path)
    service.pet.energy = 5
    service.start_training()
    assert not service._training_active
    assert service._anim_name == "exhausted"
    assert "Too tired" in service.message
    service.pet.energy = 50
    service.pet.hunger = 2
    service.start_training()
    assert not service._training_active
    assert service._anim_name == "hungry"


def test_level_up_feedback_and_animation(tmp_path):
    feedback: list[str] = []
    service, clock = _service(tmp_path, feedback=feedback.append)
    service.pet.hunger = 100
    service.pet.energy = 100
    service.pet.xp = service.pet.xp_to_next(1) - 1
    service.start_training()
    clock.advance(3.0)
    service.tick(clock())
    service.strike()
    assert service.pet.level == 2
    assert "scarf" in service.pet.unlocked_cosmetics
    assert service._anim_name == "level_up"
    assert "level_up" in feedback
    assert os.path.basename(service.visual_path(clock())).startswith("level_up_")


def test_goals_award_once(tmp_path):
    service, _clock = _service(tmp_path)
    service.pet.food_inventory["paw_treat"] = 5
    for _ in range(3):
        service.feed("paw_treat")
    assert "feeds" in service.pet.completed_goals
    assert service.pet.goal_progress["feeds"] >= 3
    assert service.pet.ember_bits >= 10
    bits = service.pet.ember_bits
    service.feed("paw_treat")
    assert service.pet.ember_bits == bits


def test_pager_defaults_and_settings(tmp_path):
    service, _clock = _service(tmp_path)
    assert service.pet.settings["sound_enabled"] is False
    assert service.pet.settings["haptics_enabled"] is False
    assert service.pet.settings["hunt_enabled"] is True
    assert service.pet.settings["auto_dim_seconds"] == 60
    assert service.pet.settings["brightness"] == 70
    service.set_flag("sound_enabled", True)
    assert service.pet.settings["sound_enabled"] is True
    service.set_flag("haptics_enabled", True)
    assert service.pet.settings["haptics_enabled"] is True
    service.set_pager_setting("auto_dim_seconds", 30)
    service.set_pager_setting("brightness", 90)
    assert service.pet.settings["auto_dim_seconds"] == 30
    assert service.pet.settings["brightness"] == 90
    service.set_pager_setting("auto_dim_seconds", 999)  # invalid -> default
    assert service.pet.settings["auto_dim_seconds"] == 60
    reloaded, _ = _service(tmp_path)
    assert reloaded.pet.settings["auto_dim_seconds"] == 60
    assert reloaded.pet.settings["brightness"] == 90


def test_quick_feed_favourite_and_looks(tmp_path):
    service, _clock = _service(tmp_path)
    service.pet.food_inventory = {"heat_berries": 2}
    result = service.feed_favourite()
    assert result["animation"] == "feeding"
    assert service.pet.food_inventory["heat_berries"] == 1
    service.pet.food_inventory.clear()
    empty = service.feed_favourite()
    assert empty.get("ignored") is True
    assert "No food left" in service.message

    service.pet.unlocked_cosmetics = ["scarf"]
    service.equip_cosmetic("scarf")
    assert service.pet.equipped_cosmetic == "scarf"
    _clock.advance(2.0)
    assert os.path.basename(service.visual_path()).startswith("scarf_")
    service.equip_cosmetic("none")
    assert service.pet.equipped_cosmetic == "none"

    service.pet.unlocked_drone_skins = ["ember", "verdant"]
    service.equip_drone("verdant")
    assert service.pet.drone_skin == "verdant"
    assert os.path.basename(os.path.dirname(service.drone_visual_path())) == "verdant"
    assert os.path.basename(service.drone_visual_path()).startswith("idle_")


def test_animation_paths_and_reduce_motion(tmp_path):
    service, clock = _service(tmp_path)
    service.pet.mood = "happy"
    path_a = service.visual_path(clock())
    assert os.path.basename(path_a).startswith("happy_")
    assert service.visual_path(clock()) == path_a
    service.pet.settings["reduce_motion"] = True
    assert os.path.basename(service.visual_path(clock())) == "happy_00.png"
    service.play_preview("mood", "sleepy")
    assert os.path.basename(service.visual_path(clock())).startswith("sleepy_")
    service.play_preview("action", "rare_tail")
    assert os.path.basename(service.visual_path(clock())).startswith("rare_tail_")


def test_rare_moment_triggers(tmp_path):
    service, clock = _service(tmp_path)
    service.pet.mood = "idle"
    service._rare_next = clock() - 1.0
    service.tick(clock())
    assert service.pet.rare_moments == 1
    assert service.pet.journal[-1]["category"] == "rare_moment"
    assert service._anim_name in ("rare_tail", "rare_sneeze", "rare_play")
    assert "rare ember moment" in service.message


def test_offline_welcome_and_cap(tmp_path):
    clock = FakeClock(1000.0)
    service = PetService(tmp_path / "state", asset_root=ASSETS,
                         clock=clock, wall_clock=clock)
    service.pet.hunger = 90
    service.pet.energy = 90
    service.pet.bond = 90
    service.save()
    clock.advance(3600 * 12)
    reloaded = PetService(tmp_path / "state", asset_root=ASSETS,
                          clock=clock, wall_clock=clock)
    assert "Welcome back" in reloaded.message
    assert reloaded._anim_name == "recovery"
    assert reloaded.pet.hunger > 50
    assert reloaded.pet.hunger < 90


def test_status_contains_pager_fields(tmp_path):
    service, _clock = _service(tmp_path)
    snap = service.status()
    for key in ("message", "training", "cue", "hits", "hits_required",
                "glow", "goals", "journal", "reduce_motion", "high_contrast",
                "sound_enabled", "haptics_enabled", "auto_dim_seconds",
                "brightness", "care_reminders_enabled",
                "offline_progress_enabled", "hunt_enabled", "hunt_captures_total",
                "equipped_drone"):
        assert key in snap, key
    assert isinstance(snap["goals"], list)
    assert any("Cinder goals" in line for line in service.goal_lines())
    assert any("milestone journal" in line for line in service.journal_lines())
    assert service.food_items()


def test_feedback_only_fires_on_events(tmp_path):
    events: list[str] = []
    service, _clock = _service(tmp_path, feedback=events.append)
    service.feed("paw_treat")
    assert "feed" in events
    service.petting()
    assert "train" in events
    events.clear()
    service.set_personality("bold")
    assert events == []



def test_hunt_capture_rewards_pet_and_saves(tmp_path):
    service, _clock = _service(tmp_path)
    xp = service.pet.xp
    bond = service.pet.bond
    bits = service.pet.ember_bits
    result = service.record_hunt_capture("LabAP", "AA:BB:CC:DD:EE:01",
                                         "/root/loot/handshakes/x.22000")
    assert result["name"] == "LabAP"
    assert result["xp_gained"] == 25
    assert service.pet.xp > xp or service.pet.level > 1
    assert service.pet.bond > bond
    assert service.pet.ember_bits >= bits + 2
    assert service.pet.journal[-1]["category"] in (
        "discovery", "level_up")
    assert service.message.startswith("Handshake caught: LabAP!")
    assert "+kibble" in service.message
    assert result["drop_labels"] == ["kibble"]
    assert service.pet.food_inventory["charcoal_kibble"] >= 1
    assert service._anim_name in ("victory", "level_up")
    assert os.path.isfile(service.save_path)
    reloaded, _ = _service(tmp_path)
    assert reloaded.pet.journal[-1]["category"] == service.pet.journal[-1]["category"]
    assert reloaded.pet.settings["hunt_captures_total"] == 1


def test_hunt_alert_sets_alert_mood(tmp_path):
    service, clock = _service(tmp_path)
    service.pet._alert = False
    service.pet._alert_remaining = 0.0
    service.hunt_alert(2.5)
    assert service.pet._alert is True
    assert service.pet._alert_remaining >= 2.5
    assert service.pet.mood == "alert"
    service.set_flag("hunt_enabled", False)
    assert service.pet.settings["hunt_enabled"] is False
    assert service.status()["hunt_enabled"] is False


def test_hunt_captures_drop_food_streaks_and_persist(tmp_path):
    service, _clock = _service(tmp_path)
    service.pet.food_inventory = {}
    for index in range(10):
        result = service.record_hunt_capture("AP%d" % index, "", "")
        assert "drops" in result and "drop_labels" in result
        if index == 0:
            assert result["drop_labels"] == ["kibble"]
        elif index == 1:
            assert result["drop_labels"] == ["kibble", "berries"]
        elif index == 4:
            assert result["drop_labels"] == ["kibble", "fish"]
        elif index == 9:
            assert result["drop_labels"] == ["kibble", "berries", "fish", "cookie"]
    assert service.pet.food_inventory["charcoal_kibble"] == 10
    assert service.pet.food_inventory["heat_berries"] == 5
    assert service.pet.food_inventory["ember_fish_strip"] == 2
    assert service.pet.food_inventory["moon_cookie"] == 1
    assert service.pet.settings["hunt_captures_total"] == 10
    reloaded, _ = _service(tmp_path)
    assert reloaded.pet.food_inventory["charcoal_kibble"] == 10
    assert reloaded.pet.settings["hunt_captures_total"] == 10
    foods = {row["id"]: row["count"] for row in reloaded.food_items()}
    assert foods["moon_cookie"] == 1

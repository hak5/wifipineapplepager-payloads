"""Flicker companion (fire jumping spider), evolutions, perks and pounce tests."""

from __future__ import annotations

import json
import os

from conftest import FakeClock

from pet_assets import PetAssets
from pet_core import FLICKER_STARTING_FOOD, FOOD, Pet
from pet_service import PetService

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")


def _service(tmp_path, clock=None, feedback=None):
    clock = clock or FakeClock()
    return PetService(tmp_path / "state", asset_root=ASSETS,
                      feedback=feedback, clock=clock,
                      wall_clock=clock), clock


def test_flicker_asset_metadata_mapping_and_backgrounds():
    assets = PetAssets(ASSETS)
    flicker = assets.companion_def("flicker")
    assert flicker["name"] == "Flicker"
    assert flicker["species"] == "fire jumping spider"
    assert [row["id"] for row in assets.stages_for("flicker")] == [
        "sparklet", "firejumper", "sunweaver"]
    assert [row["label"] for row in assets.stages_for("flicker")] == [
        "Sparklet", "Fire Jumper", "Sunweaver"]
    assert [row["min_level"] for row in assets.stages_for("flicker")] == [
        1, 5, 15]
    assert assets.is_stage_companion("flicker") is True
    assert assets.is_stage_companion("cinder") is False
    assert assets.stage_for_level("flicker", 1) == "sparklet"
    assert assets.stage_for_level("flicker", 5) == "firejumper"
    assert assets.stage_for_level("flicker", 15) == "sunweaver"
    assert assets.next_stage("flicker", "sparklet") == "firejumper"
    assert assets.next_stage("flicker", "firejumper") == "sunweaver"
    assert assets.next_stage("flicker", "sunweaver") == ""
    assert assets.stage_loops("flicker") == ("idle", "crawl", "jump", "curious")
    assert assets.stage_anim("flicker", "sunweaver", "jump", 2) is not None
    assert assets.shared_anim("flicker", "evolve", 1) is not None
    assert assets.codex_preview("flicker", "firejumper") is not None
    assert assets.codex_preview("flicker", "firejumper", locked=True) is not None
    assert assets.companion_icon("flicker", "practice_orb") is not None
    assert assets.companion_icon("flicker", "silk_scarf") is not None
    assert assets.relics_for("flicker")["ember_crown"]["name"] == "Ember Crown"
    assert assets.frame_ms_for("flicker", "evolve") == 420
    assert assets.frame_ms_for("flicker", "pounce") == 280
    assert assets.frame_ms_for("flicker", "crawl") == 125
    assert assets.frame_ms_for("flicker", "train") == 143
    # Mapping: jump is celebration, crawl is travel; evolve only for ceremony.
    assert assets.action_map("flicker", "feeding") == ("shared", "feed")
    assert assets.action_map("flicker", "training") == ("shared", "train")
    assert assets.action_map("flicker", "sleepy") == ("shared", "sleep")
    assert assets.action_map("flicker", "evolve") == ("shared", "evolve")
    assert assets.action_map("flicker", "level_up") == ("stage", "jump")
    assert assets.action_map("flicker", "play") == ("stage", "jump")
    assert assets.action_map("flicker", "pounce") == ("stage", "jump")
    assert assets.action_map("flicker", "dodge") == ("stage", "crawl")
    assert assets.action_map("flicker", "victory") == ("stage", "jump")
    assert assets.action_map("flicker", "miss") == ("stage", "curious")
    assert assets.action_map("cinder", "feeding") is None
    for stage in ("sparklet", "firejumper", "sunweaver"):
        path = assets.background("high", False, companion="flicker",
                                 stage=stage)
        assert path and path.endswith("bg-%s-high.png" % stage)
        assert os.path.isfile(path)


def test_flicker_foods_core_perks_and_training_drops():
    assert "warm_cricket" in FOOD and "water_drop" in FOOD
    sparklet = Pet()
    sparklet.companion_id = "flicker"
    sparklet.display_name = "Flicker"
    sparklet.stage = "sparklet"
    sparklet.hunger = 80
    sparklet.energy = 80
    sparklet.bond = 50
    sparklet.interact("play")
    assert round(sparklet.bond) == 61  # 9 base + 3? see below
    # Wait: play base is +9 and Sparklet Skitter adds +2 => 50 + 11 = 61.
    cinder = Pet()
    cinder.hunger = 80
    cinder.energy = 80
    cinder.bond = 50
    cinder.interact("play")
    assert round(cinder.bond) == 59

    jumper = Pet()
    jumper.companion_id = "flicker"
    jumper.display_name = "Flicker"
    jumper.stage = "firejumper"
    jumper.food_inventory = dict(FLICKER_STARTING_FOOD)
    jumper.hunger = 100
    jumper.energy = 100
    hit = jumper.interact("train_hit")
    assert hit["xp_gained"] == 20  # +10% Pounce
    assert hit["message"].startswith("+20 XP")
    jumper.drone_hits = jumper.hits_required - 1
    jumper.hunger = 100
    jumper.energy = 100
    win = jumper.interact("train_hit")
    assert win["animation"] == "victory"
    assert win["message"].startswith("+33 XP")
    assert jumper.food_inventory.get("fireleaf", 0) == 3  # 2 start + 1 drop
    assert "charcoal_kibble" not in jumper.food_inventory
    # Level 3 Flicker reward is Warm Cricket, not Cinder cosmetics.
    jumper.level = 2
    jumper.xp = jumper.xp_to_next(2) - 1
    jumper._award_xp(jumper.xp_to_next(2))
    assert jumper.level == 3
    assert jumper.food_inventory.get("warm_cricket", 0) >= 2
    assert jumper.unlocked_cosmetics == []
    assert jumper.food_inventory["water_drop"] == 1
    assert "ember_berry" in jumper.food_inventory


def test_flicker_save_migration_adds_fresh_sparklet(tmp_path):
    # A version-3 save written before Flicker existed still loads cleanly.
    old_service, clock = _service(tmp_path)
    old_service.select_companion("ember")
    old_service.set_flag("sound_enabled", True)
    old_service.pet.level = 6
    old_service.save()
    path = old_service.save_path
    raw = json.loads(open(path, encoding="utf-8").read())
    raw["companions"].pop("flicker", None)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(raw, handle)
    reloaded = PetService(tmp_path / "state", asset_root=ASSETS, clock=clock,
                          wall_clock=clock)
    assert reloaded.active_companion == "ember"
    assert reloaded.pet.level == 6
    flicker = reloaded.companions["flicker"]
    assert flicker.companion_id == "flicker"
    assert flicker.display_name == "Flicker"
    assert flicker.stage == "sparklet"
    assert flicker.level == 1
    assert flicker.food_inventory == FLICKER_STARTING_FOOD
    assert flicker.settings is reloaded.pet.settings
    assert flicker.settings["sound_enabled"] is True
    assert flicker.journal is reloaded.pet.journal
    assert reloaded.companions["cinder"].display_name == "Cinder"
    assert reloaded.companions["ember"].display_name == "Ember"


def test_flicker_switch_stage_evolution_ceremony_and_chain(tmp_path):
    feedback: list[str] = []
    service, clock = _service(tmp_path, feedback=feedback.append)
    assert service.select_companion("flicker") is True
    flicker = service.pet
    assert flicker.display_name == "Flicker"
    assert flicker.stage == "sparklet"
    assert flicker.food_inventory == FLICKER_STARTING_FOOD
    assert "Flicker is awake" in service.message
    assert service.status()["companion"] == "flicker"
    assert service.status()["is_flicker"] is True
    assert service.status()["is_stage_companion"] is True
    assert service.status()["stage_label"] == "Sparklet"
    assert service.status()["special_action"] == "pounce"

    # Crossing LV 5 queues Fire Jumper; level-up itself is not evolution.
    flicker.level = 4
    flicker.xp = flicker.xp_to_next(4) - 1
    flicker.hunger = 100
    flicker.energy = 100
    result = service.action("train_hit")
    assert result["leveled_up"] is True
    assert flicker.level == 5
    assert flicker.pending_evolution == "firejumper"
    assert service.evolution_ready() is True
    assert os.path.basename(service.visual_path(clock())).startswith("jump_")
    started = service.start_evolution(clock())
    assert started["active"] is True
    assert started["from_label"] == "Sparklet"
    assert started["to_label"] == "Fire Jumper"
    assert os.path.basename(service.visual_path(clock())).startswith(
        "evolve_")
    assert "Sparklet is evolving into Fire Jumper" in service.message
    assert "evolve" in feedback
    clock.advance(2.0)
    service.tick(clock())
    assert flicker.stage == "firejumper"
    assert flicker.display_name == "Flicker"  # name stays Flicker
    assert flicker.pending_evolution == ""
    assert "silk_scarf" in flicker.unlocked_badges
    assert "evolve_firejumper" in flicker.completed_goals
    assert flicker.journal[-1]["category"] == "evolution"
    assert flicker.food_inventory.get("warm_cricket", 0) >= 5
    assert flicker.food_inventory.get("ember_berry", 0) >= 4
    assert service.message.startswith("Evolution! Sparklet -> Fire Jumper!")
    assert "3x warm cricket" in service.message
    assert service.status()["stage_label"] == "Fire Jumper"

    # Next threshold evolves to Sunweaver after the cooldown.
    clock.advance(4.1)
    flicker.level = 15
    flicker.pending_evolution = ""
    assert service._update_pending_evolution(flicker) == "sunweaver"
    assert service.evolution_ready() is True
    assert service.start_evolution(clock())["to_label"] == "Sunweaver"
    clock.advance(2.0)
    service.tick(clock())
    assert flicker.stage == "sunweaver"
    assert flicker.display_name == "Flicker"
    assert "ember_crown" in flicker.unlocked_badges
    assert "evolve_sunweaver" in flicker.completed_goals
    assert flicker.food_inventory.get("water_drop", 0) >= 4
    assert flicker.food_inventory.get("moon_cookie", 0) >= 2
    assert service.message.startswith("Evolution! Fire Jumper -> Sunweaver!")
    assert service.status()["stage_label"] == "Sunweaver"
    raw = json.loads(open(service.save_path, encoding="utf-8").read())
    assert raw["companions"]["flicker"]["stage"] == "sunweaver"
    assert raw["companions"]["flicker"]["display_name"] == "Flicker"


def test_flicker_visual_mapping_and_backgrounds(tmp_path):
    service, clock = _service(tmp_path)
    service.select_companion("flicker")
    flicker = service.pet

    def is_under(path, *parts, prefix):
        return (os.path.dirname(path).endswith(os.path.join(*parts)) and
                os.path.basename(path).startswith(prefix + "_"))

    flicker.mood = "idle"
    assert is_under(service.visual_path(clock()), "flicker", "stages",
                    "sparklet", prefix="idle")
    flicker.mood = "curious"
    assert is_under(service.visual_path(clock()), "flicker", "stages",
                    "sparklet", prefix="curious")
    flicker.mood = "happy"
    assert is_under(service.visual_path(clock()), "flicker", "stages",
                    "sparklet", prefix="jump")
    flicker.mood = "sleepy"
    assert is_under(service.visual_path(clock()), "flicker", "shared",
                    prefix="sleep")
    assert service.drone_visual_path(clock()) is None
    flicker.hunger = 80
    service.feed("warm_cricket")
    assert is_under(service.visual_path(clock()), "flicker", "shared",
                    prefix="feed")
    service.start_training()
    assert is_under(service.visual_path(clock()), "flicker", "shared",
                    prefix="train")
    service.stop_training()
    service.play_preview("action", "evolve")
    assert is_under(service.visual_path(clock()), "flicker", "shared",
                    prefix="evolve")
    service.play_preview("mood", "crawl")
    assert is_under(service.visual_path(clock()), "flicker", "stages",
                    "sparklet", prefix="crawl")
    flicker.stage = "sunweaver"
    flicker.mood = "idle"
    service._anim_name = ""
    assert is_under(service.visual_path(clock()), "flicker", "stages",
                    "sunweaver", prefix="idle")
    assert service.status()["stage"] == "sunweaver"


def test_flicker_pounce_action_cooldown_and_rewards(tmp_path):
    service, clock = _service(tmp_path)
    assert service.pounce().get("ignored") is True
    service.select_companion("flicker")
    flicker = service.pet
    flicker.energy = 80
    flicker.bond = 50
    first = service.pounce()
    assert first["snack"] == "warm_cricket"
    assert first["animation"] == "pounce"
    assert first["xp_gained"] == 8
    assert "Flicker pounces and catches Warm Cricket!" in service.message
    assert flicker.food_inventory["warm_cricket"] == 3
    assert flicker.energy == 76
    assert round(flicker.bond) == 53
    assert os.path.basename(service.visual_path(clock())).startswith("jump_")
    blocked = service.pounce()
    assert blocked.get("ignored") is True
    assert "resting" in service.message
    assert service.status()["roam_ready_in"] > 0
    clock.advance(181.0)
    second = service.pounce()
    assert second["snack"] == "ember_berry"
    assert flicker.food_inventory["ember_berry"] == 3
    assert flicker.goal_progress["pounces"] == 2
    # Ember and Cinder still reject pounce.
    service.select_companion("ember")
    assert service.pounce().get("ignored") is True
    service.select_companion("cinder")
    assert service.pounce().get("ignored") is True


def test_flicker_hunt_drops_and_sunweaver_silk_flourish(tmp_path):
    service, clock = _service(tmp_path)
    service.select_companion("flicker")
    flicker = service.pet
    flicker.level = 50
    flicker.food_inventory = {}
    results = [service.record_hunt_capture("AP%d" % index, "", "")
               for index in range(10)]
    assert results[0]["drop_labels"] == ["fireleaf"]
    assert results[1]["drop_labels"] == ["fireleaf", "ember berry"]
    assert results[4]["drop_labels"] == ["fireleaf", "warm cricket"]
    assert results[9]["drop_labels"] == [
        "fireleaf", "ember berry", "warm cricket", "2x water drop"]
    assert flicker.food_inventory["fireleaf"] == 10
    assert flicker.food_inventory["ember_berry"] == 5
    assert flicker.food_inventory["warm_cricket"] == 2
    assert flicker.food_inventory["water_drop"] == 2
    assert "charcoal_kibble" not in flicker.food_inventory
    assert "warm_water" not in flicker.food_inventory

    service2, clock2 = _service(tmp_path / "sun")
    service2.select_companion("flicker")
    f2 = service2.pet
    f2.stage = "sunweaver"
    f2.level = 50
    f2.food_inventory = {}
    res = service2.record_hunt_capture("SunAP", "", "")
    assert res["drop_labels"] == ["fireleaf", "silk cricket"]
    assert f2.food_inventory["fireleaf"] == 1
    assert f2.food_inventory["warm_cricket"] == 1
    assert "silk cricket" in res["message"]


def test_flicker_cosmetics_blocked_and_foods(tmp_path):
    service, _clock = _service(tmp_path)
    service.select_companion("flicker")
    service.equip_cosmetic("goggles")
    assert service.pet.equipped_cosmetic == "none"
    assert "relic" in service.message and "evolution" in service.message
    service.equip_drone("verdant")
    assert "shared drill" in service.message
    items = {row["id"]: row for row in service.food_items()}
    assert set(items) == {"ember_berry", "warm_cricket", "fireleaf",
                          "water_drop"}
    assert items["warm_cricket"]["name"] == "Warm Cricket"
    assert items["water_drop"]["energy"] == 9
    assert service.favourite_food() == "warm_cricket"

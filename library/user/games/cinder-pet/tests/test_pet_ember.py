"""Ember companion, evolutions, perks, foods, backgrounds and roaming tests."""

from __future__ import annotations

import json
import os

from conftest import FakeClock

from pet_assets import PetAssets
from pet_core import EMBER_STARTING_FOOD, FOOD, Pet
from pet_service import PetService

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")


def _service(tmp_path, clock=None, feedback=None):
    clock = clock or FakeClock()
    return PetService(tmp_path / "state", asset_root=ASSETS,
                      feedback=feedback, clock=clock,
                      wall_clock=clock), clock


def test_ember_asset_metadata_mapping_and_backgrounds():
    assets = PetAssets(ASSETS)
    assert assets.companion_def("cinder")["name"] == "Cinder"
    ember = assets.companion_def("ember")
    assert ember["name"] == "Ember"
    assert [row["id"] for row in assets.ember_stages_list] == [
        "kindling", "ember", "solflare"]
    assert [row["min_level"] for row in assets.ember_stages_list] == [1, 5, 15]
    assert assets.ember_stage_for_level(1) == "kindling"
    assert assets.ember_stage_for_level(5) == "ember"
    assert assets.ember_stage_for_level(14) == "ember"
    assert assets.ember_stage_for_level(15) == "solflare"
    assert assets.ember_next_stage("kindling") == "ember"
    assert assets.ember_next_stage("ember") == "solflare"
    assert assets.ember_next_stage("solflare") == ""
    assert assets.ember_stage_anim("solflare", "idle", 3) is not None
    assert assets.ember_shared("evolve", 2) is not None
    assert assets.ember_frame_ms("evolve") == 420
    assert assets.ember_frame_ms("roam") == 420
    assert assets.ember_frame_ms("feed") == 125
    assert assets.ember_frame_ms("sleep") == 200
    assert assets.ember_frame_ms("idle") == 170
    assert assets.ember_icon("evolve") is not None
    assert assets.ember_icon("xp_crystal") is not None
    assert assets.ember_codex("ember") is not None
    assert assets.ember_codex("ember", locked=True) is not None
    assert assets.ember_relics()["scarf"]["icon"] == "ember/icons/scarf.png"
    # Mapping / fallbacks never reference Cinder actions for Ember.
    assert assets.ember_action_mapping("feeding") == ("shared", "feed")
    assert assets.ember_action_mapping("training") == ("shared", "train")
    assert assets.ember_action_mapping("training_target") == ("shared", "train")
    assert assets.ember_action_mapping("evolve") == ("shared", "evolve")
    assert assets.ember_action_mapping("victory") == ("stage", "play")
    assert assets.ember_action_mapping("dodge") == ("stage", "walk")
    assert assets.ember_action_mapping("exhausted") == ("shared", "sleep")
    assert assets.ember_action_mapping("miss") == ("stage", "curious")
    assert assets.ember_action_mapping("rare_play") == ("stage", "play")
    # Stage-specific backgrounds and Cinder's existing backgrounds coexist.
    for stage in ("kindling", "ember", "solflare"):
        path = assets.background("high", False, companion="ember",
                                 stage=stage)
        assert path and path.endswith("bg-%s-high.png" % stage)
        assert os.path.isfile(path)
    assert assets.background("high", False).endswith("bg-high.png")
    assert assets.background("standard", True,
                             companion="ember").endswith("bg-hc.png")


def test_ember_foods_kindling_perk_and_training_xp_bonus():
    for item_id in ("ember_berry", "char_fish", "fireleaf", "warm_water"):
        assert item_id in FOOD
    cinder = Pet()
    assert cinder.companion_id == "cinder"
    assert "ember_berry" not in cinder.food_inventory

    kindling = Pet()
    kindling.companion_id = "ember"
    kindling.display_name = "Ember"
    kindling.stage = "kindling"
    kindling.food_inventory = dict(EMBER_STARTING_FOOD)
    kindling.hunger = 40
    kindling.bond = 50
    result = kindling.interact("feed", "ember_berry")
    assert result["animation"] == "feeding"
    assert result["message"].startswith("Ember enjoyed")
    assert round(kindling.bond) == 52  # Warm Start +2 bond
    assert kindling.food_inventory["ember_berry"] == 2

    cinder2 = Pet()
    cinder2.hunger = 100
    cinder2.energy = 100
    hit = cinder2.interact("train_hit")
    assert hit["xp_gained"] == 18

    ember_stage = Pet()
    ember_stage.companion_id = "ember"
    ember_stage.display_name = "Ember"
    ember_stage.stage = "ember"
    ember_stage.hunger = 100
    ember_stage.energy = 100
    boosted = ember_stage.interact("train_hit")
    assert boosted["xp_gained"] == 20  # +10% Stoked XP
    assert boosted["message"].startswith("+20 XP")

    # A full Ember round also uses the +10% XP and drops Ember treats.
    ember_stage.drone_hits = ember_stage.hits_required - 1
    ember_stage.hunger = 100
    ember_stage.energy = 100
    win = ember_stage.interact("train_hit")
    assert win["animation"] == "victory"
    assert ember_stage.training_wins == 1
    assert ember_stage.food_inventory.get("fireleaf", 0) == 1
    assert ember_stage.food_inventory.get("charcoal_kibble", 0) == 0
    assert "fireleaf" in win["message"]
    assert win["message"].startswith("+33 XP")
    for _ in range(3):
        ember_stage.hunger = 100
        ember_stage.energy = 100
        ember_stage.interact("train_hit")  # second round complete
    assert ember_stage.training_wins == 2
    assert ember_stage.food_inventory.get("ember_berry", 0) == 1
    assert ember_stage.food_inventory.get("fireleaf", 0) == 2
    # Ember's level rewards do not unlock Cinder cosmetics/drone skins.
    ember_stage.level = 2
    ember_stage.xp = ember_stage.xp_to_next(2) - 1
    ember_stage.interact("play")  # no XP; direct award tests reward table
    ember_stage._award_xp(ember_stage.xp_to_next(2))
    assert ember_stage.level == 3
    assert ember_stage.unlocked_cosmetics == []
    assert ember_stage.food_inventory.get("ember_berry", 0) >= 3

    ember_stage.record_milestone("evolution")
    assert ember_stage.journal[-1]["category"] == "evolution"


def test_v2_migration_switching_shared_state_and_rest(tmp_path):
    state = tmp_path / "state"
    state.mkdir(parents=True)
    old = Pet()
    old.level = 4
    old.equipped_cosmetic = "scarf"
    old.unlocked_cosmetics = ["scarf"]
    old.food_inventory = {"paw_treat": 4}
    old.record_milestone("discovery")
    old.save_to_file(str(state / "pet.json"), now=1000.0)
    raw_old = json.loads((state / "pet.json").read_text(encoding="utf-8"))
    assert raw_old["schema_version"] == 2

    clock = FakeClock(1000.0)
    service = PetService(state, asset_root=ASSETS, clock=clock,
                         wall_clock=clock)
    assert service.active_companion == "cinder"
    assert service.pet is service.companions["cinder"]
    assert service.pet.level == 4
    assert service.pet.equipped_cosmetic == "scarf"
    assert service.pet.food_inventory["paw_treat"] == 4
    assert service.pet.journal[-1]["category"] == "discovery"
    ember = service.companions["ember"]
    assert ember.level == 1 and ember.stage == "kindling"
    assert ember.food_inventory == EMBER_STARTING_FOOD

    # Shared settings and journal list objects.
    assert ember.settings is service.pet.settings
    assert ember.journal is service.pet.journal
    service.set_flag("sound_enabled", True)
    assert ember.settings["sound_enabled"] is True
    service.select_companion("ember")
    assert service.active_companion == "ember"
    assert service.pet is ember
    assert service.pet.display_name == "Ember"
    assert "Ember is awake" in service.message
    ember.record_milestone("discovery")
    assert service.companions["cinder"].journal is ember.journal
    assert service.pet.journal[-1]["category"] == "discovery"
    service.save()
    raw = json.loads((state / "pet.json").read_text(encoding="utf-8"))
    assert raw["schema_version"] == 3
    assert raw["active_companion"] == "ember"
    assert set(raw["companions"]) == {"cinder", "ember", "flicker"}
    assert raw["companions"]["cinder"]["level"] == 4
    assert raw["companions"]["ember"]["stage"] == "kindling"
    assert raw["settings"]["sound_enabled"] is True

    # Inactive companion rests: no decay while the active one ticks.
    service.companions["cinder"].hunger = 80.0
    ember.hunger = 90.0
    clock.advance(600.0)
    service.tick(clock())
    assert service.pet is ember
    assert round(service.companions["cinder"].hunger) == 80
    assert ember.hunger < 90.0
    service.select_companion("cinder")
    assert round(service.pet.hunger) == 80
    assert service.pet.display_name == "Cinder"
    service.select_companion("ember")
    service.save()

    # Reload after 12h offline: only active Ember ages; resting Cinder doesn't.
    later = FakeClock(clock() + 12 * 3600.0)
    reloaded = PetService(state, asset_root=ASSETS, clock=later,
                          wall_clock=later)
    assert reloaded.active_companion == "ember"
    assert reloaded.pet is reloaded.companions["ember"]
    assert round(reloaded.pet.hunger) < 90
    assert round(reloaded.companions["cinder"].hunger) == 80
    assert reloaded.pet.food_inventory["ember_berry"] >= 3
    assert reloaded.pet.settings["sound_enabled"] is True


def test_evolution_queue_cinematic_bonuses_goals_and_chain(tmp_path):
    feedback: list[str] = []
    service, clock = _service(tmp_path, feedback=feedback.append)
    service.select_companion("ember")
    ember = service.pet
    ember.hunger = 100
    ember.energy = 100
    ember.bond = 60
    # Cross level 5 with a practice hit (not training mode in the service).
    ember.level = 4
    ember.xp = ember.xp_to_next(4) - 1
    result = service.action("train_hit")
    assert ember.level == 5
    assert result["leveled_up"] is True
    assert ember.stage == "kindling"
    assert ember.pending_evolution == "ember"
    assert service.evolution_ready() is True

    # Training blocks auto-evolution until the drill is over.
    service.start_training()
    assert service.evolution_ready() is False
    assert service.start_evolution() is None
    service.stop_training()
    assert service.evolution_ready() is True

    state = service.evolution_state()
    assert state["ready"] is True and state["to_stage"] == "ember"
    started = service.start_evolution(clock())
    assert started["active"] is True
    assert started["from_stage"] == "kindling"
    assert started["to_stage"] == "ember"
    assert service.status()["evolution_active"] is True
    assert any("evolving into Ember" in service.message for _ in [0])
    assert "evolve" in feedback
    path0 = service.visual_path(clock())
    assert path0.endswith(os.path.join("ember", "shared", "evolve_00.png"))
    clock.advance(0.45)
    path1 = service.visual_path(clock())
    assert path1.endswith(os.path.join("ember", "shared", "evolve_01.png"))
    assert 0.2 < service.evolution_state()["progress"] < 0.4
    assert service.visual_path(clock() + 10.0) == service.visual_path(
        clock() + 10.0)

    clock.advance(2.0)
    service.tick(clock())
    assert ember.stage == "ember"
    assert ember.pending_evolution == ""
    assert "scarf" in ember.unlocked_badges
    assert ember.food_inventory.get("ember_berry", 0) >= 3
    assert ember.food_inventory.get("fireleaf", 0) >= 2
    assert "evolve_ember" in ember.completed_goals
    assert ember.journal[-1]["category"] == "evolution"
    assert service.message.startswith("Evolution! Kindling -> Ember!")
    assert "3x ember berry" in service.message
    assert service.evolution_state()["active"] is False
    assert "level_up" in feedback
    raw = json.loads(open(service.save_path, encoding="utf-8").read())
    assert raw["companions"]["ember"]["stage"] == "ember"

    # A high-level pet queues the second evolution after the short cooldown.
    clock.advance(4.1)
    ember.level = 16
    ember.pending_evolution = ""
    assert service._update_pending_evolution(ember) == "solflare"
    assert service.evolution_ready() is True
    assert service.start_evolution(clock())["to_stage"] == "solflare"
    clock.advance(2.0)
    service.tick(clock())
    assert ember.stage == "solflare"
    assert "flame_crown" in ember.unlocked_badges
    assert "evolve_solflare" in ember.completed_goals
    assert ember.pending_evolution == ""
    assert ember.food_inventory.get("char_fish", 0) >= 2
    assert ember.food_inventory.get("warm_water", 0) >= 2
    assert ember.food_inventory.get("moon_cookie", 0) >= 1
    assert service.message.startswith("Evolution! Ember -> Solflare!")

    # Chain: if level jumps across both thresholds, the next form queues but
    # waits for the 4 second cooldown before auto-playing.
    clock.advance(4.1)
    ember.stage = "kindling"
    ember.pending_evolution = ""
    ember.level = 16
    service._update_pending_evolution(ember)
    assert ember.pending_evolution == "ember"
    now = clock()
    service.start_evolution(now)
    clock.advance(2.0)
    service.finish_evolution(clock())
    assert ember.stage == "ember"
    assert ember.pending_evolution == "solflare"
    assert service.evolution_ready() is False
    clock.advance(4.1)
    assert service.evolution_ready() is True


def test_ember_visual_mapping_and_background_selection(tmp_path):
    service, clock = _service(tmp_path)
    service.select_companion("ember")
    ember = service.pet
    def _is_under(path, *parts, prefix):
        return (os.path.dirname(path).endswith(os.path.join(*parts)) and
                os.path.basename(path).startswith(prefix + "_"))
    ember.mood = "idle"
    assert _is_under(service.visual_path(clock()), "ember", "stages",
                     "kindling", prefix="idle")
    ember.mood = "curious"
    assert _is_under(service.visual_path(clock()), "ember", "stages",
                     "kindling", prefix="curious")
    ember.mood = "happy"
    assert _is_under(service.visual_path(clock()), "ember", "stages",
                     "kindling", prefix="play")
    ember.mood = "sleepy"
    assert _is_under(service.visual_path(clock()), "ember", "shared",
                     prefix="sleep")

    ember.hunger = 80
    service.feed("ember_berry")
    assert service.visual_path(clock()).endswith(
        os.path.join("ember", "shared", "feed_00.png"))
    assert service.drone_visual_path(clock()) is None
    service.start_training()
    assert service.visual_path(clock()).endswith(
        os.path.join("ember", "shared", "train_00.png"))
    service.stop_training()
    service.play_preview("action", "evolve")
    assert service.visual_path(clock()).endswith(
        os.path.join("ember", "shared", "evolve_00.png"))
    service.play_preview("mood", "walk")
    assert service.visual_path(clock()).endswith(
        os.path.join("ember", "stages", "kindling", "walk_00.png"))

    ember.stage = "solflare"
    ember.mood = "idle"
    service._anim_name = ""
    assert _is_under(service.visual_path(clock()), "ember", "stages",
                     "solflare", prefix="idle")
    # Cinder's paths still work when switched back.
    service.select_companion("cinder")
    service.pet.mood = "happy"
    assert _is_under(service.visual_path(clock()), "moods",
                     prefix="happy")
    assert service.drone_visual_path(clock()) is not None


def test_ember_roam_cooldown_snacks_and_cinder_rejection(tmp_path):
    service, clock = _service(tmp_path)
    assert service.roam().get("ignored") is True
    service.select_companion("ember")
    ember = service.pet
    ember.energy = 80
    ember.bond = 50
    first = service.roam()
    assert first["snack"] == "ember_berry"
    assert first["xp_gained"] == 8
    assert first["animation"] == "roam"
    assert "Ember roams" in service.message
    assert "Ember Berry" in service.message
    assert ember.food_inventory["ember_berry"] == 4  # 3 start + 1
    assert ember.energy == 76
    assert round(ember.bond) == 53
    assert service.visual_path(clock()).endswith(
        os.path.join("ember", "stages", "kindling", "walk_00.png"))
    clock.advance(1.0)
    service.visual_path(clock())
    blocked = service.roam()
    assert blocked.get("ignored") is True
    assert "resting" in service.message
    assert service.status()["roam_ready_in"] > 0
    clock.advance(181.0)
    assert service.status()["roam_ready_in"] == 0 or \
        service.status()["roam_ready_in"] == 1
    second = service.roam()
    assert second["snack"] == "fireleaf"
    assert ember.food_inventory["fireleaf"] == 3
    assert service.status()["roam_ready_in"] == 180


def test_ember_hunt_food_mapping_and_solflare_flourish(tmp_path):
    service, clock = _service(tmp_path)
    service.select_companion("ember")
    ember = service.pet
    ember.level = 50
    ember.food_inventory = {}
    results = []
    for index in range(10):
        results.append(service.record_hunt_capture("AP%d" % index, "", ""))
    assert results[0]["drop_labels"] == ["fireleaf"]
    assert results[1]["drop_labels"] == ["fireleaf", "ember berry"]
    assert results[4]["drop_labels"] == ["fireleaf", "char fish"]
    assert results[9]["drop_labels"] == [
        "fireleaf", "ember berry", "char fish", "2x warm water"]
    assert ember.food_inventory["fireleaf"] == 10
    assert ember.food_inventory["ember_berry"] == 5
    assert ember.food_inventory["char_fish"] == 2
    assert ember.food_inventory["warm_water"] == 2
    assert "charcoal_kibble" not in ember.food_inventory
    assert "moon_cookie" not in ember.food_inventory
    assert service.pet.settings["hunt_captures_total"] == 10

    # Solflare flourish adds a flare berry on top of the Ember drops.
    service2, _clock2 = _service(tmp_path / "solflare")
    service2.select_companion("ember")
    e2 = service2.pet
    e2.stage = "solflare"
    e2.food_inventory = {}
    res = service2.record_hunt_capture("FlareAP", "", "")
    assert res["drop_labels"] == ["fireleaf", "flare berry"]
    assert e2.food_inventory["fireleaf"] == 1
    assert e2.food_inventory["ember_berry"] == 1
    assert "flare berry" in res["message"]


def test_ember_cosmetics_blocked_and_food_items_catalog(tmp_path):
    service, _clock = _service(tmp_path)
    service.select_companion("ember")
    service.equip_cosmetic("goggles")
    assert service.pet.equipped_cosmetic == "none"
    assert "relic" in service.message or "evolution" in service.message
    service.equip_drone("verdant")
    assert "Cinder-only" in service.message or "shared drill" in service.message
    items = {row["id"]: row for row in service.food_items()}
    assert set(items) == {
        "ember_berry", "char_fish", "fireleaf", "warm_water"}
    assert items["ember_berry"]["name"] == "Ember Berry"
    assert items["char_fish"]["hunger"] == 24
    assert service.favourite_food() == "ember_berry"


def test_ember_level_up_does_not_play_evolution_strip(tmp_path):
    service, clock = _service(tmp_path)
    service.select_companion("ember")
    ember = service.pet
    ember.level = 1
    ember.xp = ember.xp_to_next(1) - 1
    ember.hunger = 100
    ember.energy = 100
    result = service.action("train_hit")
    assert result["leveled_up"] is True
    assert ember.level == 2
    assert service._anim_name == "level_up"
    assert ember.pending_evolution == ""
    assert service.evolution_ready() is False
    assert service.evolution_state()["active"] is False
    path = service.visual_path(clock())
    assert os.path.dirname(path).endswith(os.path.join(
        "ember", "stages", "kindling"))
    assert os.path.basename(path).startswith("play_")
    assert "evolve" not in path
    assert "Level up" in service.message

    # Reaching the real threshold still queues the ceremony and uses evolve
    # frames only after start_evolution().
    ember.level = 4
    ember.xp = ember.xp_to_next(4) - 1
    ember.hunger = 100
    ember.energy = 100
    service.action("train_hit")
    assert ember.level == 5
    assert ember.pending_evolution == "ember"
    # The level-up celebration itself is not the evolve strip.
    assert os.path.basename(service.visual_path(clock())).startswith("play_")
    service.start_evolution(clock())
    assert os.path.basename(service.visual_path(clock())).startswith("evolve_")

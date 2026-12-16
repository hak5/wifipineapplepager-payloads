"""Cinder Pet behavior-core parity and persistence tests."""

from __future__ import annotations

from pathlib import Path

from pet_assets import (
    ACTION_NAMES,
    COSMETIC_NAMES,
    DRONE_SKINS,
    ICON_NAMES,
    MOOD_NAMES,
    PetAssets,
)
from pet_core import Pet

ROOT = Path(__file__).resolve().parent.parent


def test_pet_assets_are_present():
    assets = PetAssets(ROOT / "assets")
    assert assets.manifest["name"] == "Cinder"
    assert assets.mood("idle", 0) is not None
    assert assets.action("feeding", 0) is not None
    assert assets.cosmetic("scarf", 0) is not None
    assert assets.drone("ember", "idle", 0) is not None
    assert assets.food_icon("paw_treat") is not None
    assert assets.icon("feed") is not None
    for name in MOOD_NAMES:
        for index in range(4):
            assert assets.mood(name, index) is not None, (name, index)
    for name in ACTION_NAMES:
        for index in range(4):
            assert assets.action(name, index) is not None, (name, index)
    for name in COSMETIC_NAMES:
        for index in range(4):
            assert assets.cosmetic(name, index) is not None, (name, index)
    for skin in DRONE_SKINS:
        for action in ("idle", "hit", "spar", "reboot"):
            for index in range(4):
                assert assets.drone(skin, action, index) is not None, (
                    skin, action, index)
    for name in ICON_NAMES:
        assert assets.icon(name) is not None, name


def test_need_decay_is_gentle():
    pet = Pet()
    pet.hunger = 100
    pet.energy = 100
    pet.tick(60)
    assert 99.4 <= pet.hunger <= 99.7
    assert 99.4 <= pet.energy <= 99.7


def test_nap_refills_energy_in_minutes():
    pet = Pet()
    pet.energy = 0
    pet._napping = True
    pet.tick(60)
    assert 20.5 <= pet.energy <= 21.5


def test_training_starts_with_a_little_energy():
    pet = Pet()
    pet.hunger = 60
    pet.energy = 11
    result = pet.interact("train")
    assert result.get("training_started") is True


def test_training_rounds_drop_food():
    pet = Pet()
    pet.hunger = 100
    pet.energy = 100
    result = None
    for _round_no in (1, 2):
        pet.interact("train")
        for _ in range(pet.hits_required):
            result = pet.interact("train_hit")
    assert pet.training_wins == 2
    assert pet.food_inventory["charcoal_kibble"] >= 2
    assert pet.food_inventory["heat_berries"] >= 1
    assert "kibble" in result["message"]


def test_feed_and_inventory_rules():
    pet = Pet()
    pet.hunger = 50
    pet.food_inventory["water_flask"] = 1
    pet.energy = 20
    result = pet.interact("feed", "water_flask")
    assert result["animation"] == "feeding"
    assert "energy" in result["message"]
    assert pet.food_inventory["water_flask"] == 0
    empty = pet.interact("feed", "water_flask")
    assert empty["animation"] is None
    assert "No water flask left" in empty["message"]


def test_goals_award_once():
    pet = Pet()
    pet.food_inventory["paw_treat"] = 5
    for _ in range(3):
        pet.interact("feed", "paw_treat")
    assert pet.goal_progress["feeds"] >= 3


def test_offline_cap_and_floor():
    pet = Pet()
    pet.hunger = 80
    pet.energy = 80
    pet.bond = 80
    state = pet.save_state(now=1000)
    pet.restore_state(state, now=1000 + 100000)
    # 8h at 8% is 2304 effective seconds, so needs decay only a little.
    assert 60 <= pet.hunger < 80
    assert 60 <= pet.energy < 80
    assert 60 <= pet.bond < 80

    floor_pet = Pet()
    floor_pet.hunger = 21
    floor_pet.energy = 16
    floor_pet.bond = 21
    state = floor_pet.save_state(now=1000)
    floor_pet.restore_state(state, now=1000 + 100000)
    assert floor_pet.hunger == 20.0
    assert floor_pet.energy == 15.0
    assert floor_pet.bond == 20.0


def test_empty_save_gets_one_care_package():
    pet = Pet()
    pet.food_inventory = {}
    pet.settings.pop("balance_rev", None)
    state = pet.save_state(now=1000)
    pet.restore_state(state, now=1000)
    assert pet.food_inventory["charcoal_kibble"] == 2
    assert pet.food_inventory["heat_berries"] == 1
    assert pet.food_inventory["water_flask"] == 1
    pet.food_inventory = {}
    saved = pet.save_state(now=1000)
    pet.restore_state(saved, now=1000)
    assert pet.food_inventory == {}


def test_offline_rate_migrates_to_gentler_cap():
    pet = Pet()
    pet.hunger = 100
    pet.energy = 100
    pet.bond = 100
    state = pet.save_state(now=1000)
    state["settings"]["offline_rate_multiplier"] = 0.2
    pet.restore_state(state, now=1000 + 28800)
    assert pet.settings["offline_rate_multiplier"] == 0.08
    assert pet.hunger > 80
    assert pet.energy > 80


def test_schema_v2_round_trip_and_level_rewards(tmp_path):
    path = tmp_path / "pet.json"
    pet = Pet()
    pet.level = 1
    pet.xp = pet.xp_to_next(1) - 1
    pet.food_inventory["paw_treat"] = 1
    result = pet.interact("train_hit")
    assert result["leveled_up"] is True
    assert pet.level == 2
    assert "scarf" in pet.unlocked_cosmetics
    pet.interact("equip_cosmetic", "scarf")
    assert pet.equipped_cosmetic == "scarf"
    pet.record_milestone("level_up")
    pet.save_to_file(str(path), now=2000)
    data = path.read_text(encoding="utf-8")
    assert '"schema_version":2' in data
    loaded = Pet()
    loaded.load_from_file(str(path), now=2000)
    assert loaded.level == 2
    assert loaded.equipped_cosmetic == "scarf"
    assert loaded.food_inventory["paw_treat"] == 1
    assert loaded.journal[-1]["category"] == "level_up"


def test_personalities_validate():
    pet = Pet()
    pet.set_personality("bold")
    assert pet.personality == "bold"
    try:
        pet.set_personality("grumpy")
    except ValueError as exc:
        assert "curious, bold, or mellow" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("invalid personality accepted")


def test_journal_is_category_only_and_bounded():
    pet = Pet()
    for index in range(15):
        pet.record_milestone("discovery")
    assert len(pet.journal) == 10
    assert set(pet.journal[0]) == {"category", "at"}
    try:
        pet.record_milestone("target password hunter2")
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("arbitrary journal content accepted")

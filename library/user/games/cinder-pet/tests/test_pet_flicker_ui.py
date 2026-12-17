"""Flicker companion UI, codex, looks, gallery, pounce and evolution tests."""

from __future__ import annotations

import os

from conftest import make_ui


def _menu_key(ui, key):
    items = ui._menu_items(ui.service.status())
    return next(i for i, item in enumerate(items) if item["key"] == key)


def _open_menu_item(ui, pager, key):
    ui._set_screen("menu")
    index = _menu_key(ui, key)
    ui.menu_index = index
    ui.menu_top = max(0, index - 7)
    ui._force_draw = True
    ui.step(pressed=pager.BTN_A)


def _switch_to_flicker(ui, pager, clock):
    ui.step(clock())
    _open_menu_item(ui, pager, "companions")
    assert ui.screen == "companions"
    ui.companions_index = 2
    ui._force_draw = True
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service.active_companion == "flicker"
    ui.step(clock())


def _queue_flicker_evolution(ui, level=5):
    flicker = ui.service.companions["flicker"]
    flicker.level = level - 1
    flicker.xp = flicker.xp_to_next(flicker.level) - 1
    flicker.hunger = 100
    flicker.energy = 100
    result = ui.service.action("train_hit")
    assert flicker.level == level
    assert result["leveled_up"] is True
    assert flicker.pending_evolution == "firejumper"


def test_companions_screen_three_cards_and_flicker_pounce(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _open_menu_item(ui, pager, "companions")
    assert ui.screen == "companions"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "COMPANIONS" in joined
    for label in ("CINDER", "EMBER", "FLICKER"):
        assert label in joined
    assert "1/3" in joined
    assert "ACTIVE" in joined and "RESTING" in joined
    assert "no decay while away" in joined
    assert "SPARKLET" in joined and "NEXT FIREJUMPER LV5" in joined
    assert "NEXT EMBER LV5" in joined
    # Navigate Cinder -> Ember -> Flicker.
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.companions_index == 1
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.companions_index == 2
    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert ui.service.active_companion == "flicker"
    assert ui.service.pet.display_name == "Flicker"
    assert ui.actions == ("hunt", "feed", "train", "pet", "play", "pounce",
                          "nap")
    assert ui.screen == "main"
    ui.step(clock())
    joined = "\n".join(pager.texts)
    assert "FLICKER" in joined and "SPARKLET" in joined
    # Pounce action.
    ui.action_index = ui.actions.index("pounce")
    pager.texts.clear()
    ui.step(clock())
    assert "ACTION POUNCE" in "\n".join(pager.texts)
    before = ui.service.pet.food_inventory["warm_cricket"]
    ui.step(pressed=pager.BTN_A)
    assert "Flicker pounces" in ui.service.message
    assert ui.service.pet.food_inventory["warm_cricket"] == before + 1
    path = ui.service.visual_path(clock())
    assert os.path.dirname(path).endswith(os.path.join(
        "flicker", "stages", "sparklet"))
    assert os.path.basename(path).startswith("jump_")
    # Reload persists active Flicker and actions.
    ui.service.save()
    ui2, pager2, clock2 = make_ui(tmp_path)
    assert ui2.service.active_companion == "flicker"
    assert ui2.actions == ("hunt", "feed", "train", "pet", "play", "pounce",
                           "nap")
    ui2.step(clock2())
    assert "FLICKER" in "\n".join(pager2.texts)


def test_flicker_food_looks_relics_codex_and_gallery(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_flicker(ui, pager, clock)
    _open_menu_item(ui, pager, "feed")
    assert ui.screen == "food"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "FEED FLICKER" in joined
    for label in ("Warm Cricket", "Ember Berry", "Fireleaf", "Water Drop"):
        assert label in joined
    ui.step(pressed=pager.BTN_A)  # feeds favourite Warm Cricket
    assert ui.screen == "main"

    _open_menu_item(ui, pager, "looks")
    assert ui.screen == "looks"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "FLICKER LOOKS" in joined
    assert "Silk Scarf" in joined and "Ember Crown" in joined
    assert "Evolution Codex" in joined
    ui.looks_index = 0
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "text" and ui.text_title == "FLICKER RELIC"
    assert any("Silk Scarf" in line for line in ui.text_lines)
    assert any("LOCKED - evolve to unlock" in line for line in ui.text_lines)
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "looks"
    codex_index = next(i for i, item in enumerate(ui._looks_items(
        ui.service.status())) if item["kind"] == "codex")
    ui.looks_index = codex_index
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "codex"
    assert ui.codex_companion == "flicker"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EVOLUTION CODEX" in joined
    for label in ("SPARKLET", "FIRE JUMPER", "SUNWEAVER"):
        assert label in joined
    assert "LV 1" in joined and "LV 5" in joined and "LV 15" in joined
    assert "SPARKLET - UNLOCKED" in joined
    assert "LOCKED" in joined
    assert "Skitter: +2 bond from playing" in joined
    assert "Current Flicker form: Sparklet" in joined
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.codex_index == 1
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "FIRE JUMPER - LOCKED" in joined
    assert "Pounce: +10% training XP" in joined
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.codex_index == 2
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "SUNWEAVER - LOCKED" in joined
    assert "Sun Silk" in joined
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "looks"

    # Gallery lists Flicker stage loops and shared clips.
    _open_menu_item(ui, pager, "gallery")
    assert ui.screen == "gallery"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "Sparklet: Idle" in joined
    assert "Sparklet: Jump" in joined
    assert "Shared: Evolve" in joined
    ui.gallery_index = 2  # jump
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service._anim_name == "jump"
    path = ui.service.visual_path(clock())
    assert os.path.dirname(path).endswith(os.path.join(
        "flicker", "stages", "sparklet"))
    assert os.path.basename(path).startswith("jump_")
    assert ui.service.evolution_state()["active"] is False

    # Stage unlock updates codex and relic badges.
    flicker = ui.service.pet
    flicker.stage = "firejumper"
    flicker.unlocked_badges.append("silk_scarf")
    _open_menu_item(ui, pager, "looks")
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EARNED" in joined
    ui.looks_index = codex_index
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "codex"
    assert ui.codex_companion == "flicker"
    ui.codex_index = 1
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "FIRE JUMPER - UNLOCKED" in joined
    assert "Current Flicker form: Fire Jumper" in joined


def test_flicker_evolution_auto_plays_and_keeps_name(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_flicker(ui, pager, clock)
    ui.service.set_flag("sound_enabled", True)
    ui.service.set_pager_setting("haptics_enabled", True)
    pager.rtttl.clear()
    _queue_flicker_evolution(ui, level=5)
    clock.advance(0.1)
    ui.step(clock())
    assert ui.screen == "evolution"
    assert ui.service.status()["evolution_active"] is True
    flicker = ui.service.pet
    assert flicker.display_name == "Flicker"
    assert flicker.stage == "sparklet"
    joined = "\n".join(pager.texts)
    assert "EVOLUTION!" in joined
    assert "SPARKLET -> FIRE JUMPER!" in joined
    assert "A/B SKIP" in joined
    assert any("evolve:" in melody for melody, _mode in pager.rtttl)
    assert pager.rtttl[-1][1] == 1
    path = ui.service.visual_path(clock())
    assert path.endswith(os.path.join("flicker", "shared", "evolve_00.png"))
    clock.advance(2.0)
    ui.step(clock())
    assert ui.screen == "main"
    assert flicker.display_name == "Flicker"
    assert flicker.stage == "firejumper"
    assert flicker.pending_evolution == ""
    assert "silk_scarf" in flicker.unlocked_badges
    assert "evolve_firejumper" in flicker.completed_goals
    assert flicker.journal[-1]["category"] == "evolution"
    assert ui.service.message.startswith("Evolution! Sparklet -> Fire Jumper!")
    assert flicker.food_inventory.get("warm_cricket", 0) >= 5
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "FLICKER" in joined and "FIRE JUMPER" in joined


def test_flicker_training_level_up_does_not_show_evolution(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_flicker(ui, pager, clock)
    flicker = ui.service.pet
    flicker.level = 1
    flicker.xp = flicker.xp_to_next(1) - 1
    flicker.hunger = 100
    flicker.energy = 100
    ui.screen = "main"
    ui._anim_name = ""
    ui.service.start_training()
    clock.advance(3.0)
    ui.step(clock())
    if ui.service._cue_state != "strike":
        ui.service._cue_at = clock() - 0.01
        ui.service.tick(clock())
    assert ui.service._cue_state == "strike"
    ui.step(pressed=pager.BTN_A)
    assert flicker.level == 2
    assert flicker.pending_evolution == ""
    assert ui.screen == "main"
    assert ui.service._anim_name == "level_up"
    path = ui.service.visual_path(clock())
    assert os.path.dirname(path).endswith(os.path.join(
        "flicker", "stages", "sparklet"))
    assert os.path.basename(path).startswith("jump_")
    assert "evolve" not in path
    assert "EVOLUTION!" not in "\n".join(pager.texts)
    assert ui.service.evolution_state()["active"] is False


def test_flicker_sunweaver_all_screens_render(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_flicker(ui, pager, clock)
    flicker = ui.service.pet
    flicker.level = 16
    flicker.stage = "sunweaver"
    flicker.pending_evolution = ""
    ui.service._evolution_ready_after = 0.0
    ui.service.set_glow("high")
    ui._force_draw = True
    pager.texts.clear()
    ui.step(clock())
    joined = "\n".join(pager.texts)
    assert "FLICKER" in joined and "SUNWEAVER" in joined
    path = ui.assets.background("high", False, companion="flicker",
                                stage="sunweaver")
    assert path.endswith("bg-sunweaver-high.png")
    for screen in ("main", "menu", "food", "looks", "companions", "codex",
                   "gallery", "settings", "hunt", "wifi", "clients",
                   "confirm", "text", "tool", "radar", "evolution"):
        ui.screen = screen
        if screen == "confirm":
            ui._confirm_title = "TEST"
            ui._confirm_message = "Confirm body"
            ui._confirm_return = "main"
        if screen == "text":
            ui._open_text("CODEX", ["# Lore", "Sample line"],
                          return_screen="main")
            ui.screen = "text"
        pager.texts.clear()
        ui.render_now(clock())
        assert pager.image.size == (480, 222)
        assert pager.image.getbbox() is not None

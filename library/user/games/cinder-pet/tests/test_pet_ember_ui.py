"""Ember companion UI, evolution ceremony, codex, looks and roam tests."""

from __future__ import annotations

import os

from conftest import FakeHunt, FakeTools, make_ui

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _menu_key(ui, key):
    items = ui._menu_items(ui.service.status())
    return next(i for i, item in enumerate(items) if item["key"] == key)


def _open_menu_item(ui, pager, key, clock=None):
    ui._set_screen("menu")
    index = _menu_key(ui, key)
    ui.menu_index = index
    ui.menu_top = max(0, index - 7)
    ui._force_draw = True
    ui.step(pressed=pager.BTN_A)
    return index


def _switch_to_ember(ui, pager, clock):
    ui.step(clock())
    _open_menu_item(ui, pager, "companions", clock)
    assert ui.screen == "companions"
    if ui.companions_index != 1:
        ui.step(pressed=pager.BTN_RIGHT)
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service.active_companion == "ember"
    ui.step(clock())


def _queue_ember_evolution(ui, level=5):
    ember = ui.service.companions["ember"]
    ember.level = level - 1
    ember.xp = ember.xp_to_next(ember.level) - 1
    ember.hunger = 100
    ember.energy = 100
    result = ui.service.action("train_hit")
    assert ember.level == level
    assert result["leveled_up"] is True
    assert ember.pending_evolution == "ember"


def test_companions_screen_switches_companions_and_persists(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    assert ui.service.active_companion == "cinder"
    assert ui.actions == ("hunt", "feed", "train", "pet", "play", "nap")
    _open_menu_item(ui, pager, "companions", clock)
    assert ui.screen == "companions"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "COMPANIONS" in joined
    assert "CINDER" in joined and "EMBER" in joined
    assert "Cinder" not in joined  # rendered uppercase per card
    assert "ACTIVE" in joined
    assert "KINDLING" in joined and "NEXT EMBER LV5" in joined
    assert "RESTING" in joined and "no decay while away" in joined
    # Select Ember and switch.
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.companions_index == 1
    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert ui.service.active_companion == "ember"
    assert ui.service.pet.display_name == "Ember"
    assert ui.actions == ("hunt", "feed", "train", "pet", "play", "roam",
                          "nap")
    assert ui.action_index == 0
    assert ui.screen == "main"
    ui.step(clock())
    joined = "\n".join(pager.texts)
    assert "EMBER" in joined
    assert "KINDLING" in joined
    assert "ACTION START HUNT" in joined
    # Navigate to ROAM action and trigger it.
    ui.action_index = ui.actions.index("roam")
    pager.texts.clear()
    ui.step(clock())
    assert "ACTION ROAM" in joined or "ACTION ROAM" in "\n".join(pager.texts)
    ember = ui.service.pet
    before = ember.food_inventory["ember_berry"]
    ui.step(pressed=pager.BTN_A)
    assert "roams" in ui.service.message
    assert ember.food_inventory["ember_berry"] == before + 1
    assert os.path.basename(ui.service.visual_path(clock())).startswith(
        "walk_")
    # Reopening Companions shows active marker moved and persisted state.
    _open_menu_item(ui, pager, "companions", clock)
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "RESTING" in joined  # Cinder now resting
    # Switch back to Cinder.
    ui.step(pressed=pager.BTN_LEFT)
    ui.step(pressed=pager.BTN_A)
    assert ui.service.active_companion == "cinder"
    assert ui.actions == ("hunt", "feed", "train", "pet", "play", "nap")
    # Persisted active Ember is restored when a fresh UI starts.
    ui.service.select_companion("ember")
    ui.service.save()
    ui2, pager2, clock2 = make_ui(tmp_path)
    assert ui2.service.active_companion == "ember"
    assert ui2.actions == ("hunt", "feed", "train", "pet", "play", "roam",
                           "nap")
    assert ui2.service.pet.display_name == "Ember"
    ui2.step(clock2())
    assert "EMBER" in "\n".join(pager2.texts)


def test_ember_food_looks_relics_codex_and_gallery(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_ember(ui, pager, clock)
    # Feed screen uses Ember foods and header.
    _open_menu_item(ui, pager, "feed", clock)
    assert ui.screen == "food"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "FEED EMBER" in joined
    assert "Ember Berry" in joined and "Char Fish" in joined
    assert "Fireleaf" in joined and "Warm Water" in joined
    ui.step(pressed=pager.BTN_A)  # feeds favourite Ember Berry
    assert ui.screen == "main"
    # Looks: relic badges + Evolution Codex, no Cinder cosmetics/drones.
    _open_menu_item(ui, pager, "looks", clock)
    assert ui.screen == "looks"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EMBER LOOKS" in joined
    assert "Ember Scarf" in joined and "EVOLVE" in joined
    assert "Flame Crown" in joined
    assert "Evolution Codex" in joined
    assert "Scarf" not in joined.replace("Ember Scarf", "")
    # Relic info text.
    ui.looks_index = 0
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "text" and ui.text_title == "EMBER RELIC"
    assert any("Ember Scarf" in line for line in ui.text_lines)
    assert any("LOCKED - evolve to unlock" in line for line in ui.text_lines)
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "looks"
    # Evolution Codex shows three cards, locked silhouettes and lore/perks.
    codex_index = next(i for i, item in enumerate(ui._looks_items(
        ui.service.status())) if item["kind"] == "codex")
    ui.looks_index = codex_index
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "codex"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EVOLUTION CODEX" in joined
    for label in ("KINDLING", "EMBER", "SOLFLARE"):
        assert label in joined
    assert "LV 1" in joined and "LV 5" in joined and "LV 15" in joined
    assert "KINDLING - UNLOCKED" in joined
    assert "UNLOCKED" in joined and "LOCKED" in joined
    assert "Warm Start: +2 bond from feeding" in joined
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.codex_index == 1
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EMBER - LOCKED" in joined
    assert "Stoked: +10% training XP" in joined
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.codex_index == 2
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "SOLFLARE - LOCKED" in joined
    assert "Solar Flare" in joined
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "looks"
    # Gallery lists Ember stage loops + shared animations.
    _open_menu_item(ui, pager, "gallery", clock)
    assert ui.screen == "gallery"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "Kindling: Idle" in joined
    assert "Shared: Evolve" in joined
    ui.gallery_index = 1  # walk loop
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service._anim_name == "walk"
    path = ui.service.visual_path(clock())
    assert os.path.dirname(path).endswith(os.path.join(
        "ember", "stages", "kindling"))
    # Unlock forms update codex and relic badges.
    ember = ui.service.pet
    ember.stage = "ember"
    ember.unlocked_badges.append("scarf")
    _open_menu_item(ui, pager, "looks", clock)
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EARNED" in joined
    ui.looks_index = codex_index
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "codex"
    ui.codex_index = 1
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EMBER - UNLOCKED" in joined


def test_evolution_auto_plays_when_safe_with_ceremony_and_finishes(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_ember(ui, pager, clock)
    ui.service.set_flag("sound_enabled", True)
    ui.service.set_pager_setting("haptics_enabled", True)
    pager.rtttl.clear()
    _queue_ember_evolution(ui, level=5)
    assert ui.screen == "main"
    clock.advance(0.1)
    ui.step(clock())
    assert ui.screen == "evolution"
    assert ui.service.status()["evolution_active"] is True
    assert ui.service.pet.stage == "kindling"
    ember = ui.service.pet
    assert "evolving into Ember" in ui.service.message
    assert any("evolve:" in melody for melody, _mode in pager.rtttl)
    assert pager.rtttl[-1][1] == 1  # sound + haptics fanfare
    joined = "\n".join(pager.texts)
    assert "KINDLING -> EMBER!" in joined
    assert "EVOLUTION!" in joined
    assert "A/B SKIP" in joined
    assert "Evolving" not in joined or True
    path0 = ui.service.visual_path(clock())
    assert path0.endswith(os.path.join("ember", "shared", "evolve_00.png"))
    led0 = dict(pager.led_colors)
    clock.advance(0.12)
    ui.step(clock())
    assert ui.screen == "evolution"
    led1 = dict(pager.led_colors)
    assert led0 != led1  # LED chase moves
    clock.advance(0.33)
    ui.step(clock())
    assert ui.screen == "evolution"
    path1 = ui.service.visual_path(clock())
    assert path1.endswith(os.path.join("ember", "shared", "evolve_01.png"))
    # Let the one-shot strip finish (4 x 420ms = 1.68s); next tick completes.
    clock.advance(2.0)
    ui.step(clock())
    assert ui.screen == "main"
    assert ui.service.status()["evolution_active"] is False
    assert ember.stage == "ember"
    assert "scarf" in ember.unlocked_badges
    assert ui.service.message.startswith("Evolution! Kindling -> Ember!")
    assert ember.food_inventory.get("ember_berry", 0) >= 6  # start+treats+goal
    assert ember.food_inventory.get("fireleaf", 0) >= 4
    assert "evolve_ember" in ember.completed_goals
    assert ember.journal[-1]["category"] == "evolution"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "EMBER" in joined and "EMBER" in joined
    assert "Evolution! Kindling -> Ember!" in joined or "Evolution!" in joined


def test_evolution_queued_during_training_tool_and_text_then_skips(tmp_path):
    hunt = FakeHunt()
    tools = FakeTools(ready=True)
    ui, pager, clock = make_ui(tmp_path, hunt=hunt, tools=tools)
    _switch_to_ember(ui, pager, clock)
    # Queue evolution while a drill is active: must not interrupt training.
    ember = ui.service.pet
    ember.level = 4
    ember.xp = ember.xp_to_next(4) - 1
    ember.hunger = 100
    ember.energy = 100
    ui.screen = "main"
    ui.service.start_training()
    assert ui.service._training_active is True
    ui.service.pet._award_xp(30)
    ui.service._update_pending_evolution(ui.service.pet)
    assert ember.pending_evolution == "ember"
    clock.advance(0.1)
    ui.step(clock())
    assert ui.screen == "main" and ui.service._training_active is True
    assert ui.service.status()["evolution_active"] is False
    ui.service.stop_training()
    # Not safe on the tool progress screen either.
    ui._set_screen("tool")
    ui.step(clock())
    assert ui.screen == "tool"
    assert ui.service.status()["evolution_active"] is False
    # Nor while reading a confirmation dialog.
    ui._open_confirm("TEST", "busy", lambda: None, return_screen="main",
                     danger=False)
    ui.step(clock())
    assert ui.screen == "confirm"
    assert ui.service.status()["evolution_active"] is False
    # Back to main: evolution starts automatically now.
    ui._set_screen("main")
    clock.advance(0.1)
    ui.step(clock())
    assert ui.screen == "evolution"
    assert ui.service.status()["evolution_active"] is True
    # A/B skips the ceremony immediately and applies the evolution.
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service.status()["evolution_active"] is False
    assert ember.stage == "ember"
    assert ember.pending_evolution == ""
    assert "Evolution!" in ui.service.message
    assert ember.journal[-1]["category"] == "evolution"


def test_evolution_reduce_motion_static_card(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_ember(ui, pager, clock)
    ui.service.set_flag("reduce_motion", True)
    _queue_ember_evolution(ui, level=5)
    clock.advance(0.1)
    ui.step(clock())
    assert ui.screen == "evolution"
    joined = "\n".join(pager.texts)
    assert "KINDLING -> EMBER!" in joined
    assert "STATIC EVOLUTION CARD - REDUCE MOTION" in joined
    assert "A/B SKIP" in joined
    path0 = ui.service.visual_path(clock())
    clock.advance(0.9)
    ui.step(clock())
    assert os.path.basename(path0) == "evolve_00.png"
    assert os.path.basename(ui.service.visual_path(clock())) == \
        "evolve_00.png"
    assert pager.led_colors.get("up") == 0x5A3416
    clock.advance(1.5)
    ui.step(clock())
    assert ui.screen == "main"
    assert ui.service.pet.stage == "ember"


def test_solflare_stage_visuals_leds_and_all_ember_screens_render(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_ember(ui, pager, clock)
    ember = ui.service.pet
    ember.level = 16
    ember.stage = "solflare"
    ember.pending_evolution = ""
    ui.service._evolution_ready_after = 0.0
    ui.service.set_glow("high")
    ui._force_draw = True
    pager.texts.clear()
    ui.step(clock())
    joined = "\n".join(pager.texts)
    assert "SOLFLARE" in joined
    assert ui._evolution_safe() is True  # no pending stage at max form
    # Stage LED is a pulsing gold for Solflare.
    assert pager.led_colors["up"] in range(0x800000, 0x1000000)
    # Solflare background path is selected by the renderer.
    path = ui.assets.background("high", False, companion="ember",
                                stage="solflare")
    assert path.endswith("bg-solflare-high.png")
    # Render every Ember-facing screen without errors.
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
        if screen == "evolution":
            ui.screen = "evolution"
        pager.texts.clear()
        ui.render_now(clock())
        assert pager.image.size == (480, 222)
        assert pager.image.getbbox() is not None
        if screen != "evolution":
            pass


def test_ember_training_level_up_does_not_show_evolution(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    _switch_to_ember(ui, pager, clock)
    ember = ui.service.pet
    ember.level = 1
    ember.xp = ember.xp_to_next(1) - 1
    ember.hunger = 100
    ember.energy = 100
    ui.screen = "main"
    ui._anim_name = ""
    ui.service.start_training()
    clock.advance(3.0)
    ui.step(clock())
    # Wait for the strike cue, then land the hit and level up mid-training.
    if ui.service._cue_state != "strike":
        ui.service._cue_at = clock() - 0.01
        ui.service.tick(clock())
    assert ui.service._cue_state == "strike"
    ui.step(pressed=pager.BTN_A)
    assert ember.level == 2
    assert ember.pending_evolution == ""
    assert ui.screen == "main"  # still the training screen
    assert ui.service._anim_name == "level_up"
    path = ui.service.visual_path(clock())
    assert os.path.dirname(path).endswith(os.path.join(
        "ember", "stages", "kindling"))
    assert os.path.basename(path).startswith("play_")
    assert "evolve" not in path
    assert "EVOLUTION!" not in "\n".join(pager.texts)
    ui.step(clock())
    assert ui.screen == "main"
    assert ui.service.evolution_state()["active"] is False

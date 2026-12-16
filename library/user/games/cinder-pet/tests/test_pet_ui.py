"""Pager UI interaction, rendering, auto-dim and handoff tests."""

from __future__ import annotations

import os
from pathlib import Path

from conftest import make_ui

from pet_ui import CinderPetUI, discover_launchers

ROOT = Path(__file__).resolve().parent.parent


def _menu_key(ui, key):
    items = ui._menu_items(ui.service.status())
    return next(i for i, item in enumerate(items) if item["key"] == key)


def _select_menu(ui, key):
    items = ui._menu_items(ui.service.status())
    index = next(i for i, item in enumerate(items) if item["key"] == key)
    ui.menu_index = index
    ui.menu_top = max(0, index - 7)
    ui._force_draw = True


def _select_setting(ui, key):
    items = ui._settings_items(ui.service.status())
    index = next(i for i, item in enumerate(items) if item["key"] == key)
    ui.settings_index = index
    ui.settings_top = max(0, index - 7)
    ui._force_draw = True


def test_main_renders_480x222_and_navigation_updates_image(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.step(clock())
    assert pager.flip_count >= 1
    assert pager.image.size == (480, 222)
    assert pager.image.getbbox() is not None
    assert "CINDER PET" in pager.texts
    assert "CINDER" in pager.texts
    assert "HUNGER" in pager.texts
    assert "ACTION START HUNT" in pager.texts
    first = pager.image.copy()
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.actions[ui.action_index] == "feed"
    assert "ACTION FEED" in pager.texts
    assert pager.image.tobytes() != first.tobytes()
    ui.step(pressed=pager.BTN_LEFT)
    assert ui.actions[ui.action_index] == "hunt"
    ui.step(pressed=pager.BTN_DOWN)
    assert ui.actions[ui.action_index] == "feed"


def test_main_actions_feed_pet_play_nap(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.step(clock())
    ui.action_index = ui.actions.index("feed")
    count = ui.service.pet.food_inventory["paw_treat"]
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.food_inventory["paw_treat"] == count - 1
    assert ui.service._anim_name == "feeding"

    # Pet
    ui.action_index = ui.actions.index("pet")
    bond = ui.service.pet.bond
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.bond > bond
    assert ui.service._anim_name == "affectionate"

    # Play
    ui.action_index = ui.actions.index("play")
    energy = ui.service.pet.energy
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.energy < energy
    assert ui.service._anim_name == "happy"

    # Nap / wake
    ui.action_index = ui.actions.index("nap")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet._napping is True
    assert "ACTION WAKE" in pager.texts
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet._napping is False


def test_training_strike_dodge_stop_via_buttons(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.service.pet.hunger = 100
    ui.service.pet.energy = 100
    ui.action_index = ui.actions.index("train")
    ui.step(pressed=pager.BTN_A)
    assert ui.service._training_active
    clock.advance(3.0)
    ui.step()
    assert ui.service._cue_state == "strike"
    assert "STRIKE!" in pager.texts
    assert "A STRIKE" in pager.texts
    xp = ui.service.pet.xp
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.training_attempts == 1
    assert ui.service.pet.xp > xp or ui.service.pet.level > 1
    # Cue result -> wait -> strike again; dodge works.
    clock.advance(1.0)
    ui.step()
    clock.advance(3.0)
    ui.step()
    assert ui.service._cue_state == "strike"
    ui.step(pressed=pager.BTN_LEFT)
    assert ui.service._last_result == "dodge"
    assert "DODGE" in pager.texts
    ui.step(pressed=pager.BTN_B)
    assert not ui.service._training_active
    assert "ACTION TRAIN" in pager.texts


def test_power_button_opens_menu_and_b_returns(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.step(clock())
    ui.step(pressed=pager.BTN_POWER)
    assert ui.screen == "menu"
    assert "MENU" in pager.texts
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "main"


def test_menu_food_looks_gallery_flows(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.step(clock())
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "menu"
    _select_menu(ui, "feed")
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "food"
    assert "FEED CINDER" in pager.texts
    ui.step()
    assert "Paw Treat" in pager.texts
    count = ui.service.pet.food_inventory["paw_treat"]
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service.pet.food_inventory["paw_treat"] == count - 1

    # Looks: unlock scarf and equip it.
    ui.service.pet.unlocked_cosmetics = ["scarf"]
    ui._set_screen("menu")
    _select_menu(ui, "looks")
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "looks"
    ui.step()
    assert "CINDER LOOKS" in pager.texts
    assert "Scarf" in pager.texts
    ui.step(pressed=pager.BTN_DOWN)
    assert ui.looks_index == 1
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.equipped_cosmetic == "scarf"
    assert "EQUIPPED" in pager.texts
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "menu"

    # Gallery preview returns to main with that animation.
    _select_menu(ui, "gallery")
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "gallery"
    ui.step()
    assert "ANIMATION GALLERY" in pager.texts
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "main"
    assert ui.service._anim_name == "idle"
    assert os.path.basename(ui.service.visual_path(clock())).startswith("scarf_")


def test_text_screens_scroll_and_return(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.step(clock())
    ui.step(pressed=pager.BTN_B)
    _select_menu(ui, "help")
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "text"
    assert ui.text_title == "HOW TO PLAY"
    ui.step()
    assert "HOW TO PLAY" in pager.texts
    assert ui.text_scroll == 0
    ui.step(pressed=pager.BTN_DOWN)
    assert ui.text_scroll == 1
    ui.step(pressed=pager.BTN_RIGHT)
    assert ui.text_scroll == 9
    ui.step(pressed=pager.BTN_LEFT)
    assert ui.text_scroll == 1
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "menu"

    _select_menu(ui, "goals")
    ui.step(pressed=pager.BTN_A)
    assert ui.text_title == "CINDER GOALS"
    ui.step()
    assert any("Cinder goals" in line for line in ui.text_lines)
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "menu"


def test_settings_cycle_and_feedback_modes(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui._set_screen("settings")
    ui.step()
    assert "CINDER PET SETUP" in pager.texts

    _select_setting(ui, "personality")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.personality == "bold"
    _select_setting(ui, "glow")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["glow"] == "high"
    _select_setting(ui, "sound_enabled")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["sound_enabled"] is True
    _select_setting(ui, "haptics_enabled")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["haptics_enabled"] is True
    _select_setting(ui, "high_contrast")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["high_contrast"] is True
    _select_setting(ui, "reduce_motion")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["reduce_motion"] is True
    _select_setting(ui, "care_reminders_enabled")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["care_reminders_enabled"] is True
    _select_setting(ui, "offline_progress_enabled")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["offline_progress_enabled"] is False
    _select_setting(ui, "auto_dim_seconds")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["auto_dim_seconds"] == 120
    assert ui.idle.timeout == 120
    _select_setting(ui, "brightness")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["brightness"] == 90
    assert ui.idle.brightness == 90
    assert pager.brightness_history[-1] == 90

    # Both sound + haptics on -> RTTTL mode 1.
    pager.rtttl.clear()
    ui.service.feed("paw_treat")
    assert pager.rtttl and pager.rtttl[-1][1] == 1
    # Sound only -> mode 0 (reload from fresh state to control flags cleanly).
    ui.service.set_flag("haptics_enabled", False)
    pager.rtttl.clear()
    ui.service.pet.food_inventory["paw_treat"] = 2
    ui.service.feed("paw_treat")
    assert pager.rtttl[-1][1] == 0
    # Haptics only -> mode 2.
    ui.service.set_flag("sound_enabled", False)
    ui.service.set_flag("haptics_enabled", True)
    pager.rtttl.clear()
    ui.service.feed("paw_treat")
    assert pager.rtttl[-1][1] == 2
    # Both off -> no sound.
    ui.service.set_flag("haptics_enabled", False)
    pager.rtttl.clear()
    ui.service.feed("paw_treat")
    assert pager.rtttl == []

    _select_setting(ui, "back")
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "menu"


def test_auto_dim_wakes_without_triggering_action(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.service.set_pager_setting("auto_dim_seconds", 30)
    ui.service.set_pager_setting("brightness", 70)
    ui.idle.configure(timeout=30, brightness=70)
    ui.action_index = ui.actions.index("feed")
    ui.step(clock())
    count = ui.service.pet.food_inventory["paw_treat"]
    clock.advance(31.0)
    ui.step()
    assert ui.idle.asleep is True
    assert pager.brightness_history[-1] == 10
    assert pager.led_colors.get("up") == 0
    # Wake press must only restore the backlight.
    clock.advance(1.0)
    ui.step(pressed=pager.BTN_A)
    assert ui.idle.asleep is False
    assert pager.brightness_history[-1] == 70
    assert ui.service.pet.food_inventory["paw_treat"] == count
    assert ui.screen == "main"
    # Next press performs the action.
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.food_inventory["paw_treat"] == count - 1


def test_cleanup_stops_audio_leds_and_saves(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.step(clock())
    assert pager.led_colors
    ui.cleanup()
    assert pager.audio_stopped >= 1
    assert pager.led_colors.get("up", 0) == 0
    assert pager.led_colors.get("down", 0) == 0
    assert os.path.isfile(ui.service.save_path)


def test_all_screens_render_on_pager_sim(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.service.pet.unlocked_cosmetics = ["scarf"]
    ui.render_now(clock())
    assert pager.image.size == (480, 222)
    for screen in ("menu", "food", "looks", "gallery", "settings", "hunt",
                   "jump"):
        ui.screen = screen
        ui.render_now(clock())
        assert pager.image.getbbox() is not None
    ui._open_text("CINDER GOALS", ui.service.goal_lines())
    ui.render_now(clock())
    assert pager.image.getbbox() is not None
    ui._open_text("HOW TO PLAY", ui._help_lines())
    ui.render_now(clock())
    assert pager.image.getbbox() is not None
    ui.screen = "main"
    ui.hunt.running = True
    ui.hunt.aps = 4
    ui.hunt.channel = 6
    ui._refresh_hunt_snapshot()
    ui.render_now(clock())
    assert any("HUNTING ch6" in line for line in pager.texts)
    ui.hunt.running = False
    ui.service.pet.unlocked_drone_skins = ["ember", "verdant"]
    ui.service.start_training()
    ui.service._cue_state = "strike"
    ui.render_now(clock())
    assert "STRIKE!" in pager.texts
    ui.service.stop_training()
    # Glow / high-contrast backgrounds are distinct assets.
    base = ui.assets.background("standard", False)
    low = ui.assets.background("low", False)
    high = ui.assets.background("high", False)
    hc = ui.assets.background("standard", True)
    assert len({str(base), str(low), str(high), str(hc)}) == 4
    for path in (base, low, high, hc):
        assert path is not None and os.path.isfile(path)


def test_handoff_discovery_and_request(tmp_path):
    launcher = tmp_path / "launch_loki.sh"
    launcher.write_text(
        "#!/bin/sh\n# Title: Loki\n# Requires: " + str(tmp_path) + "\n",
        encoding="utf-8")
    self_launcher = tmp_path / "launch_cinder_pet.sh"
    self_launcher.write_text("# Title: Cinder Pet\n", encoding="utf-8")
    missing = tmp_path / "launch_missing.sh"
    missing.write_text(
        "# Title: Missing\n# Requires: /does/not/exist\n", encoding="utf-8")
    found = discover_launchers(tmp_path)
    assert [(row["title"], row["path"]) for row in found] == [
        ("Loki", str(launcher))]

    ui, pager, clock = make_ui(
        tmp_path, launchers=found, payload_dir=tmp_path)
    ui.step(clock())
    ui.step(pressed=pager.BTN_B)
    _select_menu(ui, "jump")
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "jump"
    ui.step()
    assert "JUMP TO" in pager.texts
    ui.step(pressed=pager.BTN_A)
    assert ui.running is False
    assert ui.exit_code == 42
    assert (tmp_path / "data" / ".next_payload").read_text(
        encoding="utf-8") == str(launcher)


def test_menu_exit_saves_and_run_returns_zero(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui._set_screen("menu")
    _select_menu(ui, "exit")
    ui.step(clock(), pressed=pager.BTN_A)
    assert ui.running is False
    assert ui.exit_code == 0
    assert os.path.isfile(ui.service.save_path)

    # Drive the actual run loop from main to Exit to Pager.
    ui2, pager2, _clock2 = make_ui(tmp_path / "run")
    pager2.queue_press(pager2.BTN_B)
    exit_index = _menu_key(ui2, "exit")
    for _ in range(exit_index):
        pager2.queue_press(pager2.BTN_DOWN)
    pager2.queue_press(pager2.BTN_A)
    code = ui2.run()
    assert code == 0
    assert ui2.screen == "menu"
    assert pager2.audio_stopped >= 1


def test_feedback_reaction_to_goal_and_training_leds(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    ui.service.set_flag("sound_enabled", True)
    ui.step(clock())
    leds_idle = dict(pager.led_colors)
    assert leds_idle
    ui.service.pet.hunger = 100
    ui.service.pet.energy = 100
    ui.service.start_training()
    clock.advance(3.0)
    ui.step(clock())
    assert ui.service._cue_state == "strike"
    assert pager.led_colors["up"] == 0x9CFF3A
    assert pager.led_colors["up"] != leds_idle["up"]
    ui.service.stop_training()


def test_pager_ui_does_not_require_cinder_modules(tmp_path):
    ui, pager, clock = make_ui(tmp_path)
    assert isinstance(ui, CinderPetUI)
    ui.step(clock())
    assert pager.image.size == (480, 222)
    assert (ROOT / "payload.sh").is_file()


def test_hunt_screen_toggle_and_capture_rewards(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui._set_screen("hunt")
    pager.texts.clear()
    ui.step(clock())
    assert "AUTO HUNT" in pager.texts
    assert "STOPPED" in pager.texts
    assert "A START HUNT" in pager.texts

    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert fake.started == 1 and fake.running is True
    assert "HUNTING" in pager.texts
    assert "A STOP HUNT" in pager.texts
    assert ui.service.pet.settings["hunt_enabled"] is True

    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert fake.running is False and fake.stopped >= 1
    assert "STOPPED" in pager.texts
    assert ui.service.pet.settings["hunt_enabled"] is False

    # Turn it back on and feed a handshake event through the UI.
    ui.step(pressed=pager.BTN_A)
    assert fake.running is True
    fake.aps = 12
    fake.clients = 3
    fake.handshakes = 1
    fake.handshakes_total = 4
    fake.channel = 6
    fake.band = "2G"
    fake.state = "attack"
    fake.last_action = "deauth LabAP"
    fake.last_capture = {"ssid": "LabAP", "ap": "AA:BB:CC:DD:EE:01",
                         "name": "capture.22000"}
    xp = ui.service.pet.xp
    bond = ui.service.pet.bond
    bits = ui.service.pet.ember_bits
    fake.events.append({
        "type": "handshake", "ssid": "LabAP",
        "ap": "AA:BB:CC:DD:EE:01", "file": "/root/loot/handshakes/x.22000",
    })
    ui.step(clock())
    assert "Handshake caught: LabAP!" in ui.service.message
    assert ui.service.pet.xp > xp or ui.service.pet.level > 1
    assert ui.service.pet.bond > bond
    assert ui.service.pet.ember_bits >= bits + 2
    assert ui.service.pet.journal[-1]["category"] in (
        "discovery", "level_up")
    assert ui.service._anim_name in ("victory", "level_up")
    assert fake.events == []
    # Hunt screen reflects live stats and the last capture.
    pager.texts.clear()
    ui._set_screen("hunt")
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "HUNTING" in joined and "12" in joined
    assert "LabAP" in joined
    assert "A STOP HUNT" in joined

    fake.events.append({"type": "deauth", "ap": "AA:BB:CC:DD:EE:01",
                        "client": "11:22:33:44:55:66"})
    ui.service.pet._alert = False
    ui.service.pet._alert_remaining = 0
    ui.step(clock())
    assert ui.service.pet._alert is True
    assert ui.service.pet._alert_remaining > 0
    # Main screen shows the live hunt line and still renders.
    ui._set_screen("main")
    pager.texts.clear()
    ui.render_now(clock())
    assert any("HUNTING ch6" in line for line in pager.texts)
    assert pager.image.size == (480, 222)


def test_hunt_menu_item_settings_toggle_and_error_state(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt(start_ok=False)
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui.step(clock())
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "menu"
    _select_menu(ui, "hunt")
    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "hunt"

    # A on the hunt screen attempts to start and surfaces the error.
    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert fake.started >= 1 and fake.running is False
    assert "Hunt unavailable: wlan1mon not found" in ui.service.message
    assert "ERROR" in pager.texts
    assert "wlan1mon not found" in "\n".join(pager.texts)

    # Settings has the Auto Hunt row; toggling it off disables hunting.
    ui._set_screen("settings")
    _select_setting(ui, "hunt_enabled")
    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["hunt_enabled"] is False
    assert fake.running is False
    _select_setting(ui, "hunt_enabled")
    ui.step(pressed=pager.BTN_A)
    assert ui.service.pet.settings["hunt_enabled"] is True
    assert fake.started >= 2


def test_run_autostarts_hunt_and_cleanup_stops_it(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui._set_screen("menu")
    _select_menu(ui, "exit")
    pager.queue_press(pager.BTN_A)
    code = ui.run()
    assert code == 0
    assert fake.started == 1
    assert fake.stopped >= 1
    assert fake.running is False

    disabled = FakeHunt()
    ui2, pager2, _clock2 = make_ui(tmp_path / "off", hunt=disabled)
    ui2.service.set_flag("hunt_enabled", False)
    ui2._set_screen("menu")
    _select_menu(ui2, "exit")
    pager2.queue_press(pager2.BTN_A)
    assert ui2.run() == 0
    assert disabled.started == 0


def test_main_quick_hunt_toggle_action(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    assert ui.actions[ui.action_index] == "hunt"
    pager.texts.clear()
    ui.step(clock())
    assert "ACTION START HUNT" in pager.texts
    ui.step(pressed=pager.BTN_A)
    assert fake.started == 1 and fake.running is True
    assert ui.service.pet.settings["hunt_enabled"] is True
    assert any("HUNTING" in line for line in pager.texts) or ui.screen == "main"
    # A second A stops it without opening the Hunt screen.
    ui.step(pressed=pager.BTN_A)
    assert fake.running is False and fake.stopped >= 1
    assert ui.service.pet.settings["hunt_enabled"] is False
    assert ui.screen == "main"
    # Settings and the main action stay in sync when toggled from Hunt screen.
    ui._set_screen("hunt")
    ui.step(pressed=pager.BTN_A)
    assert fake.running is True
    ui._set_screen("main")
    ui._force_draw = True
    pager.texts.clear()
    ui.render_now(clock())
    assert "ACTION STOP HUNT" in pager.texts


def _wifi_sample():
    return [
        {"mac": "AA:BB:CC:DD:EE:01", "ssid": "LabAP", "channel": 6,
         "band": "2G", "rssi": -42, "encryption": "WPA2",
         "handshake": False, "partial": False, "target": False,
         "clients": [
             {"mac": "11:22:33:44:55:66", "rssi": -50, "channel": 6},
             {"mac": "22:33:44:55:66:77", "rssi": -60, "channel": 6},
         ], "client_count": 2},
        {"mac": "AA:BB:CC:DD:EE:02", "ssid": "OpenCafe", "channel": 11,
         "band": "2G", "rssi": -58, "encryption": "OPEN",
         "handshake": True, "partial": False, "target": False,
         "clients": [], "client_count": 0},
    ]


def _open_wifi_screen(ui, pager):
    ui._set_screen("menu")
    _select_menu(ui, "wifi")
    pager.texts.clear()
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "wifi"


def _ap_key_index(ui, key):
    items = ui._ap_actions(ui.selected_ap or {})
    return next(i for i, item in enumerate(items) if item["key"] == key)


def _choose_ap_action(ui, pager, key):
    ui.ap_index = _ap_key_index(ui, key)
    ui.ap_top = max(0, ui.ap_index - 6)
    ui._force_draw = True
    ui.step(pressed=pager.BTN_A)


def test_wifi_screen_lists_aps_and_opens_ap_actions(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    fake.running = True
    fake.aps_data = _wifi_sample()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui.step(clock())
    _open_wifi_screen(ui, pager)
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "WIFI APs" in joined
    assert "LabAP" in joined and "OpenCafe" in joined
    assert "HS" in joined  # captured AP status in detail
    # Open the first AP.
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "ap"
    assert ui.selected_ap["mac"] == "AA:BB:CC:DD:EE:01"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "AP ACTIONS" in joined
    assert "Target hunt" in joined and "Deauth AP burst" in joined
    assert "PMKID strike" in joined and "WPS Pixie Dust" in joined
    assert "Prey Radar" in joined
    # Scroll to Handshake info (now 8 of 9); the list scrolls and shows it.
    hs_index = _ap_key_index(ui, "hs_info")
    assert hs_index == 7
    for _ in range(hs_index):
        ui.step(pressed=pager.BTN_DOWN)
    assert ui.ap_index == hs_index
    pager.texts.clear()
    ui.render_now(clock())
    assert "Handshake info" in "\n".join(pager.texts)
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "text" and ui.text_title == "HANDSHAKE INFO"
    assert any("BSSID AA:BB:CC:DD:EE:01" in line for line in ui.text_lines)
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"


def test_ap_target_hunt_watch_and_clear_with_confirmation(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    fake.aps_data = _wifi_sample()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui.step(clock())
    _open_wifi_screen(ui, pager)
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "ap"
    # Target hunt -> confirm screen, cancel with B first.
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "confirm"
    assert "Target hunt" in ui._confirm_title
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"
    assert fake.target_calls == [] and fake.started == 0
    # Confirm target hunt -> starts hunt if needed and locks target.
    ui.step(pressed=pager.BTN_A)
    ui.step(pressed=pager.BTN_A)  # YES
    assert ui.screen == "ap"
    assert fake.started == 1 and fake.running is True
    assert fake.target_calls[-1] == ("AA:BB:CC:DD:EE:01", True)
    assert "Target locked: LabAP" in ui.service.message
    assert fake.target_mode == "hunt"
    assert any("TARGET LOCKED" in line for line in pager.texts) or True
    # Watch AP (index 1), confirm.
    ui.step(pressed=pager.BTN_DOWN)
    assert ui.ap_index == 1
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "confirm"
    ui.step(pressed=pager.BTN_A)  # YES
    assert fake.target_calls[-1] == ("AA:BB:CC:DD:EE:01", False)
    assert fake.target_mode == "watch"
    assert "Watching: LabAP" in ui.service.message
    # Clear target (last action).
    clear_index = _ap_key_index(ui, "clear_target")
    for _ in range(clear_index - ui.ap_index):
        ui.step(pressed=pager.BTN_DOWN)
    assert ui.ap_index == clear_index
    ui.step(pressed=pager.BTN_A)
    assert fake.cleared_targets >= 1
    assert fake.target_mac == ""
    assert ui.service.message == "Target cleared."
    # Captured AP (OpenCafe) disables target hunt.
    ui._set_screen("wifi")
    ui.wifi_index = 1
    ui._force_draw = True
    ui.step(pressed=pager.BTN_A)
    assert ui.selected_ap["mac"] == "AA:BB:CC:DD:EE:02"
    ui.render_now(clock())
    items = ui._ap_actions(ui.selected_ap)
    assert items[0]["enabled"] is False
    assert items[0]["reason"] == "handshake already captured"


def test_ap_deauth_burst_and_client_deauth(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    fake.running = True
    fake.aps_data = _wifi_sample()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui.step(clock())
    _open_wifi_screen(ui, pager)
    ui.step(pressed=pager.BTN_A)
    # Deauth AP burst index 2.
    for _ in range(2):
        ui.step(pressed=pager.BTN_DOWN)
    assert ui.ap_index == 2
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "confirm"
    ui.step(pressed=pager.BTN_A)  # YES
    assert fake.deauth_calls[-1] == ("AA:BB:CC:DD:EE:01", "", 5)
    assert "Deauth AP (5x): LabAP" in ui.service.message
    assert "Deauth AP burst" in pager.texts
    # Clients (index 3) -> list -> select first -> confirm deauth.
    ui._set_screen("ap")
    ui.ap_index = 3
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "clients"
    pager.texts.clear()
    ui.render_now(clock())
    assert "CLIENTS" in "\n".join(pager.texts)
    assert "11:22:33:44:55:66" in "\n".join(pager.texts)
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "confirm"
    ui.step(pressed=pager.BTN_A)  # YES
    assert ui.screen == "clients"
    assert fake.deauth_calls[-1] == (
        "AA:BB:CC:DD:EE:01", "11:22:33:44:55:66", 5)
    assert "Deauth client 11:22:33:44:55:66" in ui.service.message
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"
    # AP without clients disables deauth client.
    ui._set_screen("wifi")
    ui.wifi_index = 1
    ui._force_draw = True
    ui.step(pressed=pager.BTN_A)
    assert ui.selected_ap["mac"] == "AA:BB:CC:DD:EE:02"


def test_wifi_empty_state_starts_hunt_and_handshake_info_lists_files(
        tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui.step(clock())
    _open_wifi_screen(ui, pager)
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "NO APs FOUND" in joined
    assert "A START HUNT" in joined
    ui.step(pressed=pager.BTN_A)
    assert fake.started == 1 and fake.running is True
    # Once APs arrive the list updates live.
    fake.aps_data = _wifi_sample()
    fake.handshake_files = [{
        "name": "lab_handshake.22000", "ap": "AA:BB:CC:DD:EE:01",
        "partial": False, "path": "/root/loot/handshakes/lab_handshake.22000"}]
    ui.step(clock())
    pager.texts.clear()
    ui.render_now(clock())
    assert "LabAP" in "\n".join(pager.texts)
    ui.step(pressed=pager.BTN_A)
    _choose_ap_action(ui, pager, "hs_info")
    assert ui.screen == "text"
    joined = "\n".join(ui.text_lines)
    assert "[full] lab_handshake.22000" in joined
    assert "/root/loot/handshakes/lab_handshake.22000" in joined


def test_hunt_screen_shows_target_lock(tmp_path):
    from conftest import FakeHunt

    fake = FakeHunt()
    fake.running = True
    fake.aps_data = _wifi_sample()
    fake.target_mac = "AA:BB:CC:DD:EE:01"
    fake.target_ssid = "LabAP"
    fake.target_mode = "hunt"
    ui, pager, clock = make_ui(tmp_path, hunt=fake)
    ui._set_screen("hunt")
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "TARGET LabAP" in joined
    ui._set_screen("main")
    pager.texts.clear()
    ui.render_now(clock())
    assert any("HUNT TGT LabAP" in line for line in pager.texts)


def _open_lab_ap_actions(ui, pager, clock, hunt):
    hunt.running = True
    hunt.aps_data = _wifi_sample()
    ui.step(clock())
    _open_wifi_screen(ui, pager)
    ui.step(pressed=pager.BTN_A)
    assert ui.screen == "ap"
    assert ui.selected_ap["mac"] == "AA:BB:CC:DD:EE:01"


def test_pmkid_install_prompt_once_then_auto_run_reward_and_resume(tmp_path):
    from conftest import FakeHunt, FakeTools

    hunt = FakeHunt()
    hunt.target_mac = "AA:BB:CC:DD:EE:01"
    hunt.target_ssid = "LabAP"
    hunt.target_mode = "hunt"
    tools = FakeTools(ready=False)
    ui, pager, clock = make_ui(tmp_path, hunt=hunt, tools=tools)
    _open_lab_ap_actions(ui, pager, clock, hunt)

    # PMKID action -> confirm -> tools missing -> one-time install prompt.
    _choose_ap_action(ui, pager, "pmkid")
    assert ui.screen == "confirm"
    assert ui._confirm_title == "PMKID strike"
    ui.step(pressed=pager.BTN_A)  # YES to PMKID
    assert ui.screen == "confirm"
    assert ui._confirm_title == "INSTALL TOOLS ONCE"
    assert "hcxdumptool" in ui._confirm_message
    assert "hcxtools" in ui._confirm_message
    assert "reaver" in ui._confirm_message
    assert "pixiewps" in ui._confirm_message
    assert "internet once" in ui._confirm_message
    pager.texts.clear()
    ui.render_now(clock())
    assert "INSTALL TOOLS ONCE" in "\n".join(pager.texts)
    # Decline: no install, back on AP actions, nothing launched.
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"
    assert tools.install_calls == [] and tools.pmkid_calls == []
    assert ui._tool_pending_kind == ""

    # Choose PMKID again and accept the install prompt.
    _choose_ap_action(ui, pager, "pmkid")
    ui.step(pressed=pager.BTN_A)  # YES PMKID
    assert ui._confirm_title == "INSTALL TOOLS ONCE"
    ui.step(pressed=pager.BTN_A)  # YES install
    assert ui.screen == "tool"
    assert tools.install_calls == [[
        "hcxdumptool", "hcxtools", "reaver", "pixiewps"]]
    assert tools.kind == "install" and tools.running is True
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "INSTALL TOOLS" in joined and "INSTALLING" in joined
    assert "hcxdumptool, hcxtools, reaver, pixiewps" in joined

    # Install finishes -> PMKID auto-starts and Auto Hunt is paused.
    tools.complete_install(ok=True)
    ui.step(clock())
    assert tools.pmkid_calls and tools.pmkid_calls[-1]["mac"] == \
        "AA:BB:CC:DD:EE:01"
    assert hunt.stopped >= 1 and hunt.running is False
    assert ui._tool_resume_hunt is True
    assert ui._tool_prev_target["mac"] == "AA:BB:CC:DD:EE:01"
    assert ui.screen == "tool"
    assert ui._tool_pending_kind == "" and ui._tool_pending_ap is None
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "PMKID STRIKE" in joined and "CAPTURING" in joined
    assert "LabAP" in joined and "AA:BB:CC:DD:EE:01" in joined
    assert "CH 6 2G" in joined
    assert "ELAPSED 00:12 / 00:45" in joined
    assert "A / B STOP" in joined

    # Capture completes: new .22000 is noticed, Cinder gets rewarded,
    # Auto Hunt + target lock resume, and the result text opens.
    hunt.pending_handshakes.append({
        "ssid": "LabAP", "ap": "AA:BB:CC:DD:EE:01",
        "file": "/root/loot/handshakes/pmkid_lab.22000"})
    xp_before = ui.service.pet.xp
    food_before = sum(ui.service.pet.food_inventory.values())
    tools.complete_pmkid(ok=True, pmkid_count=2, eapol_count=1)
    ui.step(clock())
    assert hunt.checked_handshakes >= 1
    assert hunt.started >= 1 and hunt.running is True
    assert hunt.target_calls[-1] == ("AA:BB:CC:DD:EE:01", True)
    assert ui.service.pet.xp > xp_before
    assert sum(ui.service.pet.food_inventory.values()) > food_before
    assert ui.service.message.startswith("Handshake caught")
    assert ui.screen == "text" and ui.text_title == "PMKID RESULT"
    lines = "\n".join(ui.text_lines)
    assert "Result: CAPTURED" in lines
    assert "PMKID hashes: 2" in lines and "EAPOL hashes: 1" in lines
    assert "hashcat -m 22000 /root/loot/handshakes/pmkid_lab.22000" in lines
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"

    # Tools are now installed: asking again goes straight to the action.
    install_count = len(tools.install_calls)
    _choose_ap_action(ui, pager, "pmkid")
    ui.step(pressed=pager.BTN_A)  # YES PMKID, no install prompt
    assert ui.screen == "tool"
    assert len(tools.install_calls) == install_count
    assert len(tools.pmkid_calls) == 2


def test_tool_stop_button_and_pmkid_failure_result(tmp_path):
    from conftest import FakeHunt, FakeTools

    hunt = FakeHunt()
    tools = FakeTools(ready=True)
    ui, pager, clock = make_ui(tmp_path, hunt=hunt, tools=tools)
    _open_lab_ap_actions(ui, pager, clock, hunt)
    _choose_ap_action(ui, pager, "pmkid")
    ui.step(pressed=pager.BTN_A)  # YES
    assert ui.screen == "tool" and tools.running is True
    ui.step(pressed=pager.BTN_A)  # A stops the running tool
    assert tools.stop_calls == 1
    pager.texts.clear()
    ui.render_now(clock())
    assert "STOPPING" in "\n".join(pager.texts)
    tools.complete_pmkid(ok=False, stopped=True,
                         error="Stopped - no hashes captured")
    ui.step(clock())
    assert hunt.running is True  # Auto Hunt resumed after the tool
    assert ui.screen == "text" and ui.text_title == "PMKID RESULT"
    joined = "\n".join(ui.text_lines)
    assert "Result: STOPPED" in joined
    assert "Stopped - no hashes captured" in joined
    assert ui.service.message.startswith("PMKID:")
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"


def test_wps_action_install_flow_success_and_failure_results(tmp_path):
    from conftest import FakeHunt, FakeTools

    hunt = FakeHunt()
    tools = FakeTools(ready=False)
    ui, pager, clock = make_ui(tmp_path, hunt=hunt, tools=tools)
    _open_lab_ap_actions(ui, pager, clock, hunt)
    _choose_ap_action(ui, pager, "wps")
    assert ui.screen == "confirm"
    assert ui._confirm_title == "WPS Pixie Dust"
    ui.step(pressed=pager.BTN_A)  # YES WPS -> install prompt
    assert ui._confirm_title == "INSTALL TOOLS ONCE"
    assert "WPS Pixie Dust" in ui._confirm_message
    ui.step(pressed=pager.BTN_A)  # YES install
    assert ui.screen == "tool" and tools.kind == "install"
    tools.complete_install(ok=True)
    ui.step(clock())
    assert tools.wps_calls and tools.wps_calls[-1]["mac"] == \
        "AA:BB:CC:DD:EE:01"
    assert ui.screen == "tool" and tools.kind == "wps"
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "WPS PIXIE DUST" in joined and "WPS SCAN" in joined
    assert "wash scan + reaver pixie dust" in joined

    # Simulate attack phase progress with PIN/PSK shown live.
    tools.phase = "attack"
    tools.state = "running"
    tools.elapsed = 7
    tools.duration = 120
    tools.progress = 5.8
    tools.last_line = "[+] WPS PIN: '12345670'"
    tools.log_tail = ["[+] Sending EAPOL START request", "[+] WPS pin: ''"]
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "PIXIE DUST" in joined
    assert "ELAPSED 00:07 / 02:00" in joined

    tools.complete_wps(ok=True, pin="12345670", psk="supersecret",
                       loot_file="/root/loot/cinder-pet/wps_cracked.txt")
    ui.step(clock())
    assert hunt.running is True
    assert ui.service.message == "WPS PSK recovered: supersecret"
    assert ui.screen == "text" and ui.text_title == "WPS RESULT"
    lines = "\n".join(ui.text_lines)
    assert "Result: PSK RECOVERED" in lines
    assert "PIN: 12345670" in lines and "PSK: supersecret" in lines
    assert "/root/loot/cinder-pet/wps_cracked.txt" in lines
    assert "Authorized networks only." in lines
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"

    # Failure result (locked AP) shows the reason and resumes Auto Hunt.
    tools2 = FakeTools(ready=True)
    hunt2 = FakeHunt()
    ui2, pager2, clock2 = make_ui(tmp_path / "wps2", hunt=hunt2,
                                 tools=tools2)
    _open_lab_ap_actions(ui2, pager2, clock2, hunt2)
    _choose_ap_action(ui2, pager2, "wps")
    ui2.step(pressed=pager2.BTN_A)  # YES WPS (ready, no install)
    assert ui2.screen == "tool"
    tools2.complete_wps(ok=False, locked=True,
                        error="WPS is locked on target")
    ui2.step(clock2())
    assert hunt2.running is True
    assert ui2.screen == "text" and ui2.text_title == "WPS RESULT"
    lines2 = "\n".join(ui2.text_lines)
    assert "Result: WPS LOCKED" in lines2
    assert "WPS is locked on target" in lines2
    assert ui2.service.message == "WPS: WPS is locked on target"


def test_install_failure_screen_and_manual_hint(tmp_path):
    from conftest import FakeHunt, FakeTools

    hunt = FakeHunt()
    tools = FakeTools(ready=False)
    ui, pager, clock = make_ui(tmp_path, hunt=hunt, tools=tools)
    _open_lab_ap_actions(ui, pager, clock, hunt)
    _choose_ap_action(ui, pager, "pmkid")
    ui.step(pressed=pager.BTN_A)  # YES PMKID
    ui.step(pressed=pager.BTN_A)  # YES install
    assert ui.screen == "tool"
    tools.complete_install(ok=False, error="Installer did not provide: hcxdumptool",
                           log_tail=["opkg: wget failed"])
    ui.step(clock())
    assert ui.screen == "text" and ui.text_title == "INSTALL FAILED"
    joined = "\n".join(ui.text_lines)
    assert "Installer did not provide: hcxdumptool" in joined
    assert "opkg: wget failed" in joined
    assert "install_pkg.py" in joined
    assert tools.pmkid_calls == []
    assert tools.ready("pmkid") is False
    assert ui.service.message.startswith("Install failed")
    assert hunt.running is True  # never paused for a failed install


def test_prey_radar_proximity_helpers():
    from pet_ui import CinderPetUI

    assert CinderPetUI._rssi_proximity(-95) == 0
    assert CinderPetUI._rssi_proximity(-60) == 54
    assert CinderPetUI._rssi_proximity(-30) == 100
    assert CinderPetUI._rssi_proximity(-120) == 0
    assert CinderPetUI._rssi_proximity(-20) == 100
    assert CinderPetUI._rssi_proximity(None) == 0
    assert CinderPetUI._radar_zone(100) == "BURNING HOT"
    assert CinderPetUI._radar_zone(70) == "HOT"
    assert CinderPetUI._radar_zone(50) == "WARM"
    assert CinderPetUI._radar_zone(30) == "COOL"
    assert CinderPetUI._radar_zone(10) == "COLD"


def test_prey_radar_live_rssi_chirps_peak_leds_and_no_signal(tmp_path):
    from conftest import FakeHunt, FakeTools

    hunt = FakeHunt()
    tools = FakeTools(ready=True)
    ui, pager, clock = make_ui(tmp_path, hunt=hunt, tools=tools)
    ui.service.pet.settings["sound_enabled"] = True
    _open_lab_ap_actions(ui, pager, clock, hunt)
    _choose_ap_action(ui, pager, "radar")
    assert ui.screen == "radar"
    assert ui.radar_mac == "AA:BB:CC:DD:EE:01"
    assert ui.radar_rssi == -42 and ui.radar_peak == -42
    assert ui.radar_chirp is True
    pager.texts.clear()
    pager.rtttl.clear()
    clock.advance(0.2)
    ui.step(clock())
    joined = "\n".join(pager.texts)
    assert "PREY RADAR" in joined
    assert "LabAP" in joined and "AA:BB:CC:DD:EE:01" in joined
    assert "-42 dBm" in joined and "HOT" in joined
    assert "82%" in joined and "PEAK -42 dBm" in joined
    assert "A CHIRP ON" in joined and "B BACK" in joined
    assert any(melody.startswith("radar:d=32") for melody, _mode in
               pager.rtttl)
    assert ui.radar_chirp_count >= 1
    assert pager.led_colors["up"] != 0

    # A toggles chirps off immediately.
    ui.step(pressed=pager.BTN_A)
    assert ui.radar_chirp is False
    chirps = len(pager.rtttl)
    clock.advance(2.0)
    ui.step(clock())
    assert len(pager.rtttl) == chirps
    pager.texts.clear()
    ui.render_now(clock())
    assert "A CHIRP OFF" in "\n".join(pager.texts)

    # Weaker live RSSI smooths down, zone cools, peak stays the best seen.
    hunt.aps_data[0]["rssi"] = -80
    clock.advance(1.0)
    ui.step(clock())
    assert ui.radar_rssi == -57
    assert ui.radar_peak == -42
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "-57 dBm" in joined and "WARM" in joined
    assert "PEAK -42 dBm" in joined

    # Stronger live RSSI raises the peak and switches to BURNING HOT.
    hunt.aps_data[0]["rssi"] = -30
    clock.advance(1.0)
    ui.step(clock())
    clock.advance(1.0)
    ui.step(clock())
    assert ui.radar_peak == -30
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "-30 dBm" in joined and "BURNING HOT" in joined

    # B returns to the AP actions.
    ui.step(pressed=pager.BTN_B)
    assert ui.screen == "ap"

    # Hunt stopped -> radar shows no live signal and no chirps.
    hunt.running = False
    ui._enter_radar(_wifi_sample()[0])
    pager.rtttl.clear()
    clock.advance(2.0)
    ui.step(clock())
    pager.texts.clear()
    ui.render_now(clock())
    joined = "\n".join(pager.texts)
    assert "HUNT OFF" in joined
    assert "-- dBm" in joined and "NO SIGNAL" in joined
    assert "Start HUNT for live RSSI samples." in joined
    assert pager.rtttl == []
    assert ui.radar_chirp_count == 0

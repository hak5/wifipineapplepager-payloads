"""Payload packaging, shell syntax, asset dimensions and self-test checks."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"


def _png_size(path: Path):
    with Image.open(path) as image:
        image.load()
        return image.size, image.mode


def test_payload_shell_syntax_and_executable():
    script = ROOT / "payload.sh"
    assert script.is_file()
    assert script.stat().st_mode & 0o111
    result = subprocess.run(["bash", "-n", str(script)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    text = script.read_text(encoding="utf-8")
    for marker in ("# Title: Cinder Pet", "# Category:", "# Version:",
                   "python3", "pagerctl", "cinder-pet", "pet.py"):
        assert marker in text, marker
    for forbidden in ("cinder.hardware", "netpoison", "subghz", "nightrider"):
        assert forbidden not in text
    assert "killall pineapd" in text
    assert "killall hcxdumptool" in text
    assert "Version: 1.6.0" in text


def test_required_runtime_files_exist():
    for relative in (
        "pet.py", "pet_core.py", "pet_assets.py", "pet_service.py",
        "pet_ui.py", "pet_hunt.py", "pet_tools.py", "install_pkg.py",
        "lib/pagerctl.py", "lib/libpagerctl.so",
        "assets/data/manifest.json",
        "assets/data/food_catalog.json", "assets/data/companion_features.json",
        "assets/data/progression.json", "assets/data/unlocks.json",
        "assets/data/companions.json",
    ):
        path = ROOT / relative
        assert path.is_file(), relative
        assert path.stat().st_size > 0, relative
    deps = ROOT / "deps" / "ctypes" / "usr" / "lib" / "python3.11"
    assert (deps / "ctypes" / "__init__.pyc").is_file()
    assert (deps / "lib-dynload").is_dir()
    assert (ROOT / "deps" / "libffi" / "usr" / "lib" /
            "libffi.so.8").exists()


def test_asset_dimensions_and_counts():
    assert len(list((ASSETS / "moods").glob("*.png"))) == 32
    assert len(list((ASSETS / "actions").glob("*/*.png"))) == 64
    assert len(list((ASSETS / "cosmetics").glob("*.png"))) == 16
    assert len(list((ASSETS / "training").glob("*/*.png"))) == 64
    assert len(list((ASSETS / "food").glob("*.png"))) == 22
    assert len(list((ASSETS / "icons").glob("*.png"))) == 16
    # Ember companion: 3 stages x 4 loops x 4 frames at Pager 160px size.
    for stage in ("kindling", "ember", "solflare"):
        for anim in ("idle", "walk", "play", "curious"):
            for index in range(4):
                path = (ASSETS / "ember" / "stages" / stage /
                        ("%s_%02d.png" % (anim, index)))
                assert _png_size(path) == ((160, 160), "RGBA"), path
        assert _png_size(ASSETS / "ember" / "codex" /
                         ("%s.png" % stage)) == ((64, 64), "RGBA")
        assert _png_size(ASSETS / "ember" / "codex" /
                         ("%s_locked.png" % stage)) == ((64, 64), "RGBA")
        for glow in ("low", "standard", "high"):
            path = ASSETS / "backgrounds" / (
                "bg-%s-%s.png" % (stage, glow))
            assert _png_size(path) == ((480, 222), "RGB"), path
    for anim in ("feed", "sleep", "train", "evolve"):
        for index in range(4):
            path = (ASSETS / "ember" / "shared" /
                    ("%s_%02d.png" % (anim, index)))
            assert _png_size(path) == ((160, 160), "RGBA"), path
    assert len(list((ASSETS / "ember" / "icons").glob("*.png"))) == 12
    for icon in ("evolve", "journal", "xp_crystal", "training_drone",
                 "save", "medal", "scarf", "flame_crown"):
        assert (ASSETS / "ember" / "icons" / (icon + ".png")).is_file()
    for item in ("ember_berry", "char_fish", "fireleaf", "warm_water",
                 "warm_cricket", "water_drop"):
        assert _png_size(ASSETS / "food" / (item + ".png")) == (
            (32, 32), "RGBA")
    # Flicker companion assets (Fire Jumping Spider pack).
    for stage in ("sparklet", "firejumper", "sunweaver"):
        for anim in ("idle", "crawl", "jump", "curious"):
            for index in range(4):
                path = (ASSETS / "flicker" / "stages" / stage /
                        ("%s_%02d.png" % (anim, index)))
                assert _png_size(path) == ((160, 160), "RGBA"), path
        assert _png_size(ASSETS / "flicker" / "codex" /
                         ("%s.png" % stage)) == ((64, 64), "RGBA")
        assert _png_size(ASSETS / "flicker" / "codex" /
                         ("%s_locked.png" % stage)) == ((64, 64), "RGBA")
        for glow in ("low", "standard", "high"):
            path = ASSETS / "backgrounds" / (
                "bg-%s-%s.png" % (stage, glow))
            assert _png_size(path) == ((480, 222), "RGB"), path
    for anim in ("feed", "sleep", "train", "evolve"):
        for index in range(4):
            path = (ASSETS / "flicker" / "shared" /
                    ("%s_%02d.png" % (anim, index)))
            assert _png_size(path) == ((160, 160), "RGBA"), path
    assert len(list((ASSETS / "flicker" / "icons").glob("*.png"))) == 12
    for icon in ("evolve", "practice_orb", "silk_scarf", "ember_crown",
                 "xp_crystal", "journal", "save", "medal"):
        assert (ASSETS / "flicker" / "icons" / (icon + ".png")).is_file()
    for path in (ASSETS / "moods").glob("*.png"):
        assert _png_size(path) == ((160, 160), "RGBA"), path
    for path in (ASSETS / "actions").glob("*/*.png"):
        assert _png_size(path) == ((160, 160), "RGBA"), path
    for path in (ASSETS / "cosmetics").glob("*.png"):
        assert _png_size(path) == ((160, 160), "RGBA"), path
    for path in (ASSETS / "training").glob("*/*.png"):
        assert _png_size(path) == ((80, 80), "RGBA"), path
    for path in (ASSETS / "food").glob("*.png"):
        assert _png_size(path) == ((32, 32), "RGBA"), path
    for path in (ASSETS / "icons").glob("*.png"):
        assert _png_size(path) == ((32, 32), "RGBA"), path
    for path in (ASSETS / "backgrounds").glob("*.png"):
        assert _png_size(path) == ((480, 222), "RGB"), path


def test_standalone_modules_have_no_cinder_imports():
    for name in ("pet.py", "pet_core.py", "pet_assets.py", "pet_service.py",
                 "pet_ui.py", "pet_hunt.py", "pet_tools.py"):
        path = ROOT / name
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=name)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("cinder"), (name, alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                assert not module.startswith("cinder"), (name, module)
                assert module not in ("PIL", "pathlib", "urllib", "dataclasses",
                                      "tempfile"), name


def test_self_test_cli_passes_without_pager_hardware(tmp_path):
    result = subprocess.run(
        [sys.executable, str(ROOT / "pet.py"), "--loot", str(tmp_path),
         "--self-test"],
        capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    assert "self-test OK" in result.stdout


def test_preview_screenshots_exist_and_are_pager_sized():
    shots = sorted((ROOT / "screenshots").glob("*.png"))
    assert len(shots) >= 10
    for path in shots:
        assert _png_size(path) == ((480, 222), "RGB"), path
    for name in ("13-wifi.png", "14-ap-actions.png", "15-clients.png",
                 "16-radar.png", "17-install-prompt.png",
                 "18-pmkid-live.png", "19-wps-result.png",
                 "20-ember-main.png", "21-companions.png",
                 "22-ember-codex.png", "23-evolution.png",
                 "24-ember-looks.png", "25-flicker-main.png",
                 "26-flicker-codex.png", "27-flicker-looks.png"):
        assert (ROOT / "screenshots" / name).is_file(), name


def test_readme_and_changelog_cover_install_and_scope():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Cinder Pet" in readme
    assert "/root/payloads/user/games/cinder-pet" in readme
    assert "no upload" in readme.lower() or "nothing is uploaded" in readme.lower()
    assert "Pwnagotchi" in readme
    assert "Auto Hunt" in readme
    for term in ("PMKID", "WPS", "Prey Radar", "hcxdumptool", "pixiewps",
                 "Ember", "Companions", "Kindling", "Solflare",
                 "Evolution Codex", "ROAM", "schema v3"):
        assert term in readme, term
    assert (ROOT / "CHANGELOG.md").is_file()

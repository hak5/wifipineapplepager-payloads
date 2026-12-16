#!/usr/bin/env python3
"""Cinder Pet entry point for the WiFi Pineapple Pager.

Usage:
    python3 pet.py [--loot DIR]
    python3 pet.py --self-test
"""

from __future__ import annotations

import argparse
import os
import signal
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "lib")
for _path in (HERE, LIB):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from pet_service import PetService  # noqa: E402
from pet_ui import CinderPetUI  # noqa: E402

VERSION = "1.6.0"


def resolve_loot_dir(explicit: str | None = None) -> str:
    if explicit:
        return explicit
    env = os.environ.get("CINDER_PET_LOOT")
    if env:
        return env
    for candidate in ("/mmc/root/loot/cinder-pet",
                      "/root/loot/cinder-pet"):
        parent = os.path.dirname(candidate)
        try:
            if os.path.isdir(parent) and os.access(parent, os.W_OK):
                return candidate
        except OSError:
            continue
    return os.path.join(os.environ.get("TMPDIR", "/tmp"), "cinder-pet")


def _cleanup_tmp_dir(path: str) -> None:
    try:
        for name in os.listdir(path):
            try:
                os.unlink(os.path.join(path, name))
            except OSError:
                pass
        os.rmdir(path)
    except OSError:
        pass


def self_test() -> int:
    tmp_path = os.path.join(
        os.environ.get("TMPDIR", "/tmp"),
        "cinder-pet-selftest-%d" % os.getpid())
    os.makedirs(tmp_path, mode=0o700, exist_ok=True)
    try:
        assets = os.path.join(HERE, "assets")
        if not os.path.isfile(os.path.join(assets, "data",
                                           "manifest.json")):
            print("Cinder Pet self-test failed: assets missing", file=sys.stderr)
            return 1
        feedback: list[str] = []
        service = PetService(tmp_path, asset_root=assets,
                             feedback=feedback.append)
        before = service.pet.hunger
        result = service.feed("paw_treat")
        if result.get("animation") != "feeding":
            print("Cinder Pet self-test failed: feed", file=sys.stderr)
            return 1
        if service.pet.hunger < before:
            print("Cinder Pet self-test failed: hunger", file=sys.stderr)
            return 1
        service.start_training()
        if not service._training_active or service._cue_state != "waiting":
            print("Cinder Pet self-test failed: training start", file=sys.stderr)
            return 1
        service._tick_training(service._clock() + 10.0)
        if service._cue_state != "strike":
            print("Cinder Pet self-test failed: training cue", file=sys.stderr)
            return 1
        service.strike()
        if service.pet.training_attempts < 1 or service.pet.xp <= 0:
            print("Cinder Pet self-test failed: strike", file=sys.stderr)
            return 1
        service.stop_training()
        service.save()
        if not os.path.isfile(service.save_path):
            print("Cinder Pet self-test failed: save", file=sys.stderr)
            return 1
        reloaded = PetService(tmp_path, asset_root=assets)
        if reloaded.pet.xp != service.pet.xp:
            print("Cinder Pet self-test failed: reload", file=sys.stderr)
            return 1
        paths = [
            service.visual_path(), service.drone_visual_path(),
            service.assets.background("standard", False),
            service.assets.background("standard", True),
            service.assets.food_icon("paw_treat"),
        ]
        if any(path is None for path in paths):
            print("Cinder Pet self-test failed: asset paths", file=sys.stderr)
            return 1
    finally:
        _cleanup_tmp_dir(tmp_path)
    print(f"Cinder Pet {VERSION} self-test OK")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cinder-pet")
    parser.add_argument("--loot", default=None,
                        help="state directory (default: MMC loot)")
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--version", action="version",
                        version=f"Cinder Pet {VERSION}")
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()

    try:
        from pagerctl import Pager
    except Exception as exc:
        print(f"Cinder Pet: pagerctl import failed: {exc}", file=sys.stderr)
        return 2

    loot_dir = resolve_loot_dir(args.loot)
    pager = Pager()
    if pager.init() != 0:
        print("Cinder Pet: pager init failed", file=sys.stderr)
        return 1

    def _terminate(_signum, _frame):
        raise KeyboardInterrupt

    try:
        signal.signal(signal.SIGTERM, _terminate)
        signal.signal(signal.SIGINT, _terminate)
    except (OSError, ValueError):
        pass

    try:
        ui = CinderPetUI(pager, loot_dir)
        return ui.run()
    except KeyboardInterrupt:
        return 0
    except Exception as exc:
        print(f"Cinder Pet: {exc.__class__.__name__}: {exc}", file=sys.stderr)
        return 1
    finally:
        try:
            pager.cleanup()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())

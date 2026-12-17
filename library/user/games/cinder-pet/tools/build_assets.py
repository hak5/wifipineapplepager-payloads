#!/usr/bin/env python3
"""Prepare the Cinder Pet assets for the WiFi Pineapple Pager payload.

Host-side helper (requires Pillow).  Copies the companion PNG frames and JSON
metadata from the Cinder asset pack and renders the 480x222 Pager backgrounds
(three ember-glow levels plus high contrast).

Usage:
    python3 tools/build_assets.py \
        --source /home/blight/Desktop/zero/cinder/assets/pet \
        --out assets
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ASSET_DIRS = ("moods", "actions", "cosmetics", "training", "food", "icons",
              "data")
GLOW = {
    "low": (58, 0.16),
    "standard": (72, 0.28),
    "high": (86, 0.42),
}


def _mix(a, b, t: float):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(x + (y - x) * t)) for x, y in zip(a, b))


def _base_canvas() -> Image.Image:
    width, height = 480, 222
    image = Image.new("RGB", (width, height), (8, 10, 14))
    pixels = image.load()
    for y in range(height):
        t = y / max(1, height - 1)
        base = _mix((6, 8, 12), (14, 17, 22), t)
        for x in range(width):
            # Subtle edge vignette to frame the two panels.
            edge = abs(x - width / 2) / (width / 2)
            shade = 1.0 - 0.16 * (edge ** 2)
            pixels[x, y] = tuple(int(c * shade) for c in base)
    return image


def _stage_glow(image: Image.Image, radius: int, strength: float) -> None:
    pixels = image.load()
    cx, cy = 94, 111
    base = (9, 12, 16)
    glow = (214, 112, 44)
    for y in range(27, 196):
        for x in range(9, 180):
            dx = (x - cx) / radius
            dy = (y - cy) / radius
            dist = (dx * dx + dy * dy) ** 0.5
            if dist >= 1.0:
                continue
            factor = ((1.0 - dist) ** 2) * strength
            pixels[x, y] = _mix(pixels[x, y], _mix(base, glow, 0.85), factor)


def _corner_ticks(draw: ImageDraw.ImageDraw, box, colour) -> None:
    x0, y0, x1, y1 = box
    size = 7
    width = 2
    draw.line((x0, y0, x0 + size, y0), fill=colour, width=width)
    draw.line((x0, y0, x0, y0 + size), fill=colour, width=width)
    draw.line((x1, y0, x1 - size, y0), fill=colour, width=width)
    draw.line((x1, y0, x1, y0 + size), fill=colour, width=width)
    draw.line((x0, y1, x0 + size, y1), fill=colour, width=width)
    draw.line((x0, y1, x0, y1 - size), fill=colour, width=width)
    draw.line((x1, y1, x1 - size, y1), fill=colour, width=width)
    draw.line((x1, y1, x1, y1 - size), fill=colour, width=width)


def build_background(glow_name: str, high_contrast: bool = False) -> Image.Image:
    if high_contrast:
        image = Image.new("RGB", (480, 222), (0, 0, 0))
        draw = ImageDraw.Draw(image)
        line = (190, 190, 190)
        soft = (110, 110, 110)
        draw.rectangle((0, 0, 479, HEADER_H - 1), fill=(0, 0, 0))
        draw.line((0, HEADER_H - 1, 479, HEADER_H - 1), fill=line, width=1)
        draw.rectangle((8, 26, 179, 195), fill=(0, 0, 0), outline=line, width=1)
        draw.rectangle((188, 26, 471, 195), fill=(0, 0, 0), outline=line,
                       width=1)
        draw.line((8, FOOTER_Y, 479, FOOTER_Y), fill=line, width=1)
        draw.rectangle((8, 20, 35, 21), fill=line)
        _corner_ticks(draw, (8, 26, 179, 195), soft)
        return image

    image = _base_canvas()
    radius, strength = GLOW[glow_name]
    # Stage base and glow.
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 26, 179, 195), fill=(8, 11, 15))
    _stage_glow(image, radius, strength)
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 26, 179, 195), outline=(38, 50, 58), width=1)
    _corner_ticks(draw, (8, 26, 179, 195), (72, 58, 38))
    # Right panel.
    draw.rectangle((188, 26, 471, 195), fill=(11, 15, 20),
                   outline=(38, 50, 58), width=1)
    draw.line((189, 27, 470, 27), fill=(20, 27, 33), width=1)
    draw.line((188, 29, 188, 192), fill=(61, 48, 31), width=1)
    # Header and footer.
    draw.rectangle((0, 0, 479, HEADER_H - 1), fill=(9, 12, 16))
    draw.line((0, HEADER_H - 1, 479, HEADER_H - 1), fill=(38, 50, 58),
              width=1)
    draw.rectangle((8, 20, 35, 21), fill=(232, 178, 84))
    draw.line((80, 10, 472, 10), fill=(20, 27, 33), width=1)
    draw.rectangle((0, FOOTER_Y, 479, 221), fill=(8, 11, 15))
    draw.line((0, FOOTER_Y, 479, FOOTER_Y), fill=(38, 50, 58), width=1)
    draw.rectangle((466, 201, 472, 202), fill=(72, 58, 38))
    return image


HEADER_H = 22
FOOTER_Y = 200


def copy_assets(source: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name in ASSET_DIRS:
        src = source / name
        dst = out / name
        if not src.is_dir():
            raise SystemExit(f"missing source asset dir: {src}")
        shutil.copytree(src, dst, dirs_exist_ok=True)
    notice = source / "NOTICE.md"
    if notice.is_file():
        shutil.copy2(notice, out / "NOTICE.md")


def build_backgrounds(out: Path) -> None:
    target = out / "backgrounds"
    target.mkdir(parents=True, exist_ok=True)
    for glow_name in GLOW:
        path = target / f"bg-{glow_name}.png"
        build_background(glow_name).save(path, optimize=True)
        print("wrote", path)
    hc = target / "bg-hc.png"
    build_background("standard", high_contrast=True).save(hc, optimize=True)
    print("wrote", hc)


EMBER_STAGE_ANIMS = ("idle", "walk", "play", "curious")
EMBER_SHARED_ANIMS = ("feed", "sleep", "train", "evolve")
EMBER_SIZES = {"sprite": (160, 160), "codex": (64, 64), "icon": (32, 32)}
EMBER_GLOW = {
    "kindling": {"colour": (196, 96, 38), "radius": 72,
                 "strength": {"low": 0.14, "standard": 0.26, "high": 0.38}},
    "ember": {"colour": (238, 120, 42), "radius": 76,
              "strength": {"low": 0.18, "standard": 0.32, "high": 0.46}},
    "solflare": {"colour": (255, 190, 78), "radius": 82,
                 "strength": {"low": 0.24, "standard": 0.42, "high": 0.58}},
}
EMBER_ICONS = ("evolve", "feed", "flame_crown", "journal", "level_up",
               "medal", "save", "scarf", "sleep", "train",
               "training_drone", "xp_crystal")
EMBER_ITEMS = ("ember_berry", "char_fish", "fireleaf", "warm_water")


def _resize_rgba(src: Path, dst: Path, size) -> None:
    """Resize a transparent source frame onto a square canvas (no Pillow
    runtime dependency; this runs on the host only)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as image:
        frame = image.convert("RGBA").resize(tuple(size), Image.LANCZOS)
        # Normalize the bounding box softly so every frame keeps the same
        # canvas / ground line while trimming only stray empty edge pixels.
        frame.save(dst, optimize=True)


def _locked_silhouette(src: Path, dst: Path, size=(64, 64)) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as image:
        frame = image.convert("RGBA").resize(tuple(size), Image.LANCZOS)
        alpha = frame.getchannel("A")
        shade = Image.new("RGBA", frame.size, (22, 20, 24, 0))
        shade.putalpha(alpha.point(lambda value: int(value * 0.72)))
        edge = frame.filter(ImageFilter.FIND_EDGES).convert("RGBA")
        edge.putalpha(edge.getchannel("A").point(
            lambda value: int(value * 0.35)))
        shade.alpha_composite(edge)
        shade.save(dst, optimize=True)


def build_ember_background(stage: str, glow_name: str) -> Image.Image:
    spec = EMBER_GLOW[stage]
    image = _base_canvas()
    radius = spec["radius"]
    strength = spec["strength"][glow_name]
    glow = tuple(spec["colour"])
    pixels = image.load()
    cx, cy = 94, 111
    base = (9, 12, 16)
    for y in range(27, 196):
        for x in range(9, 180):
            dx = (x - cx) / radius
            dy = (y - cy) / radius
            dist = (dx * dx + dy * dy) ** 0.5
            if dist >= 1.0:
                continue
            factor = ((1.0 - dist) ** 2) * strength
            pixels[x, y] = _mix(pixels[x, y], _mix(base, glow, 0.88), factor)
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 26, 179, 195), outline=(38, 50, 58), width=1)
    _corner_ticks(draw, (8, 26, 179, 195), (110, 70, 38))
    draw.rectangle((188, 26, 471, 195), fill=(11, 15, 20),
                   outline=(38, 50, 58), width=1)
    draw.line((189, 27, 470, 27), fill=(20, 27, 33), width=1)
    draw.line((188, 29, 188, 192), fill=(92, 60, 34), width=1)
    draw.rectangle((0, 0, 479, HEADER_H - 1), fill=(9, 12, 16))
    draw.line((0, HEADER_H - 1, 479, HEADER_H - 1), fill=(38, 50, 58),
              width=1)
    draw.rectangle((8, 20, 35, 21), fill=spec["colour"])
    draw.line((80, 10, 472, 10), fill=(20, 27, 33), width=1)
    draw.rectangle((0, FOOTER_Y, 479, 221), fill=(8, 11, 15))
    draw.line((0, FOOTER_Y, 479, FOOTER_Y), fill=(38, 50, 58), width=1)
    draw.rectangle((466, 201, 472, 202), fill=(110, 70, 38))
    return image


def build_ember_assets(source: Path, out: Path) -> None:
    """Convert the Ember Companion Asset Pack into Pager-sized assets.

    Uses the 256px source frames resized to 160x160 (not the 64px exports) so
    the Pager renders the same crisp sprite scale as Cinder; the 64px frames
    become Evolution Codex previews, and 32px icons/food are copied as-is.
    """
    ember_root = out / "ember"
    if ember_root.exists():
        shutil.rmtree(ember_root)
    for stage in ("kindling", "ember", "solflare"):
        for anim in EMBER_STAGE_ANIMS:
            for index in range(4):
                src = source / stage / anim / f"{anim}_{index:02d}.png"
                if not src.is_file():
                    raise SystemExit(f"missing Ember source frame: {src}")
                _resize_rgba(src, ember_root / "stages" / stage /
                             f"{anim}_{index:02d}.png", EMBER_SIZES["sprite"])
        preview = source / stage / "idle" / "idle_00.png"
        thumb_src = source.parent / "64px" / stage / "idle" / "idle_00.png"
        if thumb_src.is_file():
            ember_root.joinpath("codex").mkdir(parents=True, exist_ok=True)
            shutil.copy2(thumb_src, ember_root / "codex" / f"{stage}.png")
        else:
            _resize_rgba(preview, ember_root / "codex" / f"{stage}.png",
                         EMBER_SIZES["codex"])
        _locked_silhouette(ember_root / "codex" / f"{stage}.png",
                           ember_root / "codex" / f"{stage}_locked.png")
    for anim in EMBER_SHARED_ANIMS:
        for index in range(4):
            src = source / "shared" / anim / f"{anim}_{index:02d}.png"
            if not src.is_file():
                raise SystemExit(f"missing Ember shared frame: {src}")
            _resize_rgba(src, ember_root / "shared" /
                         f"{anim}_{index:02d}.png", EMBER_SIZES["sprite"])
    icons_dst = ember_root / "icons"
    icons_dst.mkdir(parents=True, exist_ok=True)
    small_icons = source / "ui" / "32px" / "icons"
    for name in EMBER_ICONS:
        src = small_icons / f"{name}.png"
        if not src.is_file():
            src = source / "ui" / "icons" / f"{name}.png"
        if src.is_file():
            with Image.open(src) as image:
                image.convert("RGBA").resize(EMBER_SIZES["icon"],
                                             Image.LANCZOS).save(
                    icons_dst / f"{name}.png", optimize=True)
    food_dst = out / "food"
    food_dst.mkdir(parents=True, exist_ok=True)
    small_items = source / "ui" / "32px" / "items"
    for name in EMBER_ITEMS:
        src = small_items / f"{name}.png"
        if not src.is_file():
            src = source / "ui" / "items" / f"{name}.png"
        if not src.is_file():
            raise SystemExit(f"missing Ember item icon: {name}")
        with Image.open(src) as image:
            image.convert("RGBA").resize(EMBER_SIZES["icon"],
                                         Image.LANCZOS).save(
                food_dst / f"{name}.png", optimize=True)
    bg_target = out / "backgrounds"
    bg_target.mkdir(parents=True, exist_ok=True)
    for stage in ("kindling", "ember", "solflare"):
        for glow_name in ("low", "standard", "high"):
            path = bg_target / f"bg-{stage}-{glow_name}.png"
            build_ember_background(stage, glow_name).save(path, optimize=True)


FLICKER_STAGE_ANIMS = ("idle", "crawl", "jump", "curious")
FLICKER_SHARED_ANIMS = ("feed", "sleep", "train", "evolve")
FLICKER_STAGES = ("sparklet", "firejumper", "sunweaver")
FLICKER_GLOW = {
    "sparklet": {"colour": (204, 104, 44), "radius": 72,
                 "strength": {"low": 0.14, "standard": 0.26, "high": 0.38}},
    "firejumper": {"colour": (242, 112, 42), "radius": 78,
                   "strength": {"low": 0.18, "standard": 0.32, "high": 0.46}},
    "sunweaver": {"colour": (255, 198, 86), "radius": 82,
                  "strength": {"low": 0.24, "standard": 0.42, "high": 0.58}},
}
FLICKER_ICONS = ("evolve", "feed", "journal", "level_up", "medal",
                 "practice_orb", "save", "sleep", "train", "xp_crystal",
                 "silk_scarf", "ember_crown")
FLICKER_ITEMS = ("warm_cricket", "water_drop")


def build_flicker_background(stage: str, glow_name: str) -> Image.Image:
    spec = FLICKER_GLOW[stage]
    image = _base_canvas()
    radius = spec["radius"]
    strength = spec["strength"][glow_name]
    glow = tuple(spec["colour"])
    pixels = image.load()
    cx, cy = 94, 111
    base = (9, 12, 16)
    for y in range(27, 196):
        for x in range(9, 180):
            dx = (x - cx) / radius
            dy = (y - cy) / radius
            dist = (dx * dx + dy * dy) ** 0.5
            if dist >= 1.0:
                continue
            factor = ((1.0 - dist) ** 2) * strength
            pixels[x, y] = _mix(pixels[x, y], _mix(base, glow, 0.88), factor)
    draw = ImageDraw.Draw(image)
    draw.rectangle((8, 26, 179, 195), outline=(38, 50, 58), width=1)
    _corner_ticks(draw, (8, 26, 179, 195), (116, 72, 40))
    draw.rectangle((188, 26, 471, 195), fill=(11, 15, 20),
                   outline=(38, 50, 58), width=1)
    draw.line((189, 27, 470, 27), fill=(20, 27, 33), width=1)
    draw.line((188, 29, 188, 192), fill=(96, 62, 36), width=1)
    draw.rectangle((0, 0, 479, HEADER_H - 1), fill=(9, 12, 16))
    draw.line((0, HEADER_H - 1, 479, HEADER_H - 1), fill=(38, 50, 58),
              width=1)
    draw.rectangle((8, 20, 35, 21), fill=spec["colour"])
    draw.line((80, 10, 472, 10), fill=(20, 27, 33), width=1)
    draw.rectangle((0, FOOTER_Y, 479, 221), fill=(8, 11, 15))
    draw.line((0, FOOTER_Y, 479, FOOTER_Y), fill=(38, 50, 58), width=1)
    draw.rectangle((466, 201, 472, 202), fill=(116, 72, 40))
    return image


def build_flicker_assets(source: Path, out: Path) -> None:
    """Convert the Fire Jumping Spider (Flicker) pack into Pager assets."""
    flicker_root = out / "flicker"
    if flicker_root.exists():
        shutil.rmtree(flicker_root)
    for stage in FLICKER_STAGES:
        for anim in FLICKER_STAGE_ANIMS:
            for index in range(4):
                src = source / stage / anim / f"{anim}_{index:02d}.png"
                if not src.is_file():
                    raise SystemExit(f"missing Flicker source frame: {src}")
                _resize_rgba(src, flicker_root / "stages" / stage /
                             f"{anim}_{index:02d}.png", EMBER_SIZES["sprite"])
        thumb_src = (source.parent / "64px" / stage / "idle" / "idle_00.png")
        if thumb_src.is_file():
            (flicker_root / "codex").mkdir(parents=True, exist_ok=True)
            shutil.copy2(thumb_src, flicker_root / "codex" / f"{stage}.png")
        else:
            _resize_rgba(source / stage / "idle" / "idle_00.png",
                         flicker_root / "codex" / f"{stage}.png",
                         EMBER_SIZES["codex"])
        _locked_silhouette(flicker_root / "codex" / f"{stage}.png",
                           flicker_root / "codex" / f"{stage}_locked.png")
    for anim in FLICKER_SHARED_ANIMS:
        for index in range(4):
            src = source / "shared" / anim / f"{anim}_{index:02d}.png"
            if not src.is_file():
                raise SystemExit(f"missing Flicker shared frame: {src}")
            _resize_rgba(src, flicker_root / "shared" /
                         f"{anim}_{index:02d}.png", EMBER_SIZES["sprite"])
    icons_dst = flicker_root / "icons"
    icons_dst.mkdir(parents=True, exist_ok=True)
    small_icons = source / "ui" / "32px" / "icons"
    for name in FLICKER_ICONS:
        src = small_icons / f"{name}.png"
        if not src.is_file():
            src = source / "ui" / "icons" / f"{name}.png"
        if src.is_file():
            with Image.open(src) as image:
                image.convert("RGBA").resize(EMBER_SIZES["icon"],
                                             Image.LANCZOS).save(
                    icons_dst / f"{name}.png", optimize=True)
    food_dst = out / "food"
    food_dst.mkdir(parents=True, exist_ok=True)
    small_items = source / "ui" / "32px" / "items"
    for name in FLICKER_ITEMS:
        src = small_items / f"{name}.png"
        if not src.is_file():
            src = source / "ui" / "items" / f"{name}.png"
        if not src.is_file():
            raise SystemExit(f"missing Flicker item icon: {name}")
        with Image.open(src) as image:
            image.convert("RGBA").resize(EMBER_SIZES["icon"],
                                         Image.LANCZOS).save(
                food_dst / f"{name}.png", optimize=True)
    bg_target = out / "backgrounds"
    bg_target.mkdir(parents=True, exist_ok=True)
    for stage in FLICKER_STAGES:
        for glow_name in ("low", "standard", "high"):
            path = bg_target / f"bg-{stage}-{glow_name}.png"
            build_flicker_background(stage, glow_name).save(path,
                                                            optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path,
                        help="Cinder Pet asset pack source (moods/actions/...)")
    parser.add_argument("--ember-source", type=Path,
                        help="Ember_Companion_Asset_Pack/assets source")
    parser.add_argument("--flicker-source", type=Path,
                        help="Fire_Jumping_Spider_Companion_Pack/assets source")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--skip-copy", action="store_true")
    args = parser.parse_args()
    if args.source is not None:
        if not args.skip_copy:
            copy_assets(args.source, args.out)
        build_backgrounds(args.out)
    if args.ember_source is not None:
        build_ember_assets(args.ember_source, args.out)
    if args.flicker_source is not None:
        build_flicker_assets(args.flicker_source, args.out)
    if (args.source is None and args.ember_source is None and
            args.flicker_source is None):
        parser.error("provide --source (Cinder), --ember-source (Ember), "
                     "--flicker-source (Flicker), or a combination")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

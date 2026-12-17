# Flicker companion assets

Converted from `Fire_Jumping_Spider_Companion_Pack` by
`tools/build_assets.py --flicker-source <pack>/assets --out assets`.

- `stages/<sparklet|firejumper|sunweaver>/<idle|crawl|jump|curious>_00..03.png`
  - 160x160 RGBA frames resized from the pack's 256px source frames.
- `shared/<feed|sleep|train|evolve>_00..03.png` - 160x160 RGBA shared clips.
- `codex/<stage>.png` - 64x64 pack previews for the Evolution Codex.
- `codex/<stage>_locked.png` - generated dark silhouettes for locked stages.
- `icons/*.png` - 32x32 pack UI icons (evolve, practice_orb, silk_scarf,
  ember_crown, xp_crystal, journal, save, medal, ...).

Flicker keeps the display name Flicker through Sparklet, Fire Jumper and
Sunweaver. Stage thresholds are LV 5 and LV 15; the evolve strip is one-shot
and stretched to ~1.7s for the ceremony, while ordinary level-ups use the
stage jump loop. Backgrounds live in `assets/backgrounds/bg-<stage>-<glow>.png`.

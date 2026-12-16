# Ember companion assets

Converted from `Ember_Companion_Asset_Pack` by
`tools/build_assets.py --ember-source <pack>/assets --out assets`.

- `stages/<kindling|ember|solflare>/<idle|walk|play|curious>_00..03.png`
  - 160x160 RGBA frames resized from the pack's 256px source frames.
- `shared/<feed|sleep|train|evolve>_00..03.png` - 160x160 RGBA shared clips.
- `codex/<stage>.png` - 64x64 pack previews for the Evolution Codex.
- `codex/<stage>_locked.png` - generated dark silhouettes for locked stages.
- `icons/*.png` - 32x32 pack UI icons (evolve, journal, xp_crystal,
  training_drone, save, medal, scarf, flame_crown, ...).

The pack's 64px frames are too small for the 480x222 Pager main stage, so the
main sprite uses the 256px originals downscaled to the same 160x160 scale as
Cinder. The source pack notes that its atlases are AI-generated with slight
grid-cell variation; each frame was normalized on the same canvas without
upscaling. Staged backgrounds live in `assets/backgrounds/bg-<stage>-<glow>.png`.

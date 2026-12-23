# Ashbound: The Hollow Crown — Neon Depths 1.1.0

Original dark fantasy action dungeon crawler for the **WiFi Pineapple Pager**
(480×222 framebuffer). Ten neon depths, three hero classes, horde waves, bosses,
loot, shops, equipment and local save checkpoints.

**Author:** sinXne0

## Install

Copy or merge the **complete** `Ashbound` folder into
`/mmc/root/payloads/user/games/` (or `/root/payloads/user/games/`) and keep the
whole folder together — including `assets/`, `lib/` and `deps/`. If an older
copy exists, replacing the whole folder is safest; `save.json` is preserved on
the Pager and is not included in the zip.

```sh
scp -r Ashbound root@172.16.52.1:/mmc/root/payloads/user/games/
```

Or upload/extract `Ashbound_FileZilla_Payload.zip` into the `games` payload
folder. The launcher does not require execute bits because `payload.sh` invokes
`pagerctl.sh` through `sh`.

## Controls

| Input | Action |
|---|---|
| D-pad | Move / navigate menus |
| A | Hold to attack / confirm |
| B | Hold to cast skill / back |
| A+B | Pause, potions, equipment, skill toggle |
| Left + A (Equipment) | Sell selected spare weapon |

## What's in 1.1.0 (Neon Depths)

- Ten native 480×222 neon-lit level backgrounds with glowing engravings,
  architecture and obstacle artwork.
- Three new hero designs and portraits, six enemies, ten boss designs with
  three motion frames each.
- Animated portal and torch sprites, brighter spells, UI and loot icons.
- Original campaign, combat, bosses, classes, gear, shop, loot and checkpoint
  behavior retained.

## Troubleshooting

- **"Missing bundled PAGERCTL library"**: re-copy the complete `Ashbound`
  folder including `lib/pagerctl.py` and `lib/libpagerctl.so`. The launcher
  also falls back to a PAGERCTL folder under
  `/mmc/root/payloads/user/utilities/PAGERCTL` or
  `/root/payloads/user/utilities/PAGERCTL`.
- **Python runtime**: the payload bundles the OpenWrt 24.10 / Python 3.11
  ctypes and libffi runtime in `deps/`; if your Pager uses a different Python
  ABI, install `python3-ctypes` to MMC (or let `install_pkg.py` try).
- Run logs are written to `Ashbound/ashbound.log` (or `/tmp/ashbound.log` if
  the payload folder is read-only).
- If the game exits with an error, the Pager screen pauses on the red log tail
  and waits for a button before returning to the Pager UI.

## Credits

- Game, art and code: sinXne0.
- `lib/pagerctl.py` and `lib/libpagerctl.so`: PAGERCTL by brAinphreAk /
  `pineapple-pager-projects` (MIT); see `lib/NOTICE.txt` and
  `lib/UPSTREAM_README.md`.
- Bundled offline `ctypes`/`libffi` runtime in `deps/`: see `deps/README.md`.

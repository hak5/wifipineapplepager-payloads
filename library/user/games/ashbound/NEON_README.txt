ASHBOUND: THE HOLLOW CROWN  |  NEON DEPTHS 1.1.0
sinXne0 • WiFi Pineapple Pager

This is a full replacement payload folder (not just a theme).
Exit Ashbound before uploading. In FileZilla, merge Ashbound into:
  /mmc/root/payloads/user/games/
Overwrite matching game files and assets. Preserve save.json on the Pager;
this archive contains no saved game. Keep a backup of the old folder.
Ensure payload.sh and pagerctl.sh are executable (permissions 755).
The original python3/python3-ctypes and bundled PAGERCTL requirements apply.

Revision highlights:
- Ten new native 480x222 level backgrounds with distinct lighting, material,
  glowing engravings, architecture and obstacle artwork.
- Three new hero designs and portraits, six enemies, ten boss designs.
- Three subtle motion frames per actor with bright silhouettes.
- Animated portal and torch sprites, brighter spells, UI and loot icons.
- All of the original campaign, combat, bosses, classes, gear, shop, loot
  and checkpoint behavior retained.

Lighting is baked into backgrounds; small effects use pre-rendered sprites.
The original 25 FPS target remains unchanged. Full host game regressions
passed for all classes and ten floors. Physical Pager performance is not
yet verified. The source and assets are original to this game.

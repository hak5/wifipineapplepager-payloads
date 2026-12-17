# DOOM for the WiFi Pineapple Pager

The classic 1993 FPS at the Pager's own 480×222, with sound, music, online deathmatch and support for your own WADs. The shareware episode is included.

Pager firmware **2.1.0 or later** is recommended. Older versions have no sound and a lower frame rate.

## Play

Open **Payloads → Games → DOOM** and pick a game from the list.

| Button | Action |
|--------|--------|
| D-pad | Move and turn |
| Red | Fire |
| Power | Next weapon |
| Green | Select (in menus) |
| Green + Up | Open doors and use switches |
| Green + Down | Show or hide the map |
| Green + Left/Right | Strafe |
| Green + Power | Quicksave |
| Red + Power | Quickload |
| Red + Green | Open or close the menu |

To quit, open the menu and choose **Quit Game**. To continue later, choose the autosave, the last entry in **Load Game**. The settings for auto use, autosave, crosshair, vibration, lights and music are under **Options → Pager extras**.

## Add your WADs

Copy your own, legally obtained WAD files into the `wads/` folder:

```bash
scp doom.wad sigil.wad root@172.16.52.1:/root/payloads/user/games/doom/wads/
```

They appear in the list the next time you start DOOM.

## Deathmatch

**Deathmatch (online)** connects to my public Chocolate Doom servers (UDP ports 2342 and up) and sends them the player name you enter. Choose **Direct connect** to use your own server. Nothing goes online unless you pick deathmatch.

## Source code and license

`doomgeneric` is built from source that anyone can check:

- Build script, tests and this payload: [lmacken/doom-pager](https://github.com/lmacken/doom-pager), tag `v7.0`
- Engine: [lmacken/doomgeneric-pager](https://github.com/lmacken/doomgeneric-pager), at the commit named in the first repository's `engine.rev`

The build is reproducible, so your own build should match the checksum in `SHA256SUMS`.

The engine is licensed under the [GPL-2.0](LICENSE). It is built on [id Software's DOOM](https://github.com/id-Software/DOOM), [Chocolate Doom](https://github.com/chocolate-doom/chocolate-doom), [doomgeneric](https://github.com/ozkl/doomgeneric), [Crispy Doom](https://github.com/fabiangreffrath/crispy-doom), [Woof](https://github.com/fabiangreffrath/woof), [Doom Retro](https://github.com/bradharding/doomretro) and [DOSBox](https://www.dosbox.com/)'s OPL emulator. The full [credits](https://github.com/lmacken/doom-pager/blob/v7.0/CHANGELOG.md#credits) say what came from where.

`doom1.wad` is the unmodified shareware version 1.9 of DOOM by id Software. No commercial game data is included.

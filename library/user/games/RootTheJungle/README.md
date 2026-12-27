# Root the Jungle

An original side-view jungle game for the Pager. Help **Tac-Pine** find five treasures in
14 screens, then go through the temple gate before four minutes are up. Free **NUTZ** on the
way, and he helps you from then on. Three levels. The game never touches a radio.

- **Author:** SECT0101
- **Version:** 1.0.0 (all 3 levels)
- **Category:** Games
- **License:** [GPL-3.0](LICENSE)

## Requirements

- Pager firmware 2.0.0 or newer.
- `python3-light`. If it's missing, the payload offers to install it to `/mmc`
  (about 5 MB, needs internet once).

## Install

Copy the whole `RootTheJungle` folder, with its `game` folder, to
`/root/payloads/user/games/`:

```
/root/payloads/user/games/RootTheJungle/payload.sh
/root/payloads/user/games/RootTheJungle/game/play_pager.py
```

## Controls

| Button | What it does |
|---|---|
| Left / right | Run. On the title screen: choose a level |
| A | Jump. A short tap is a short hop. On a vine: let go |
| Up / down | Climb a ladder, or move up and down a vine |
| Down at a shut door | Send NUTZ through the gap |
| B | Pause and show the map. Hold 2 seconds to exit from anywhere |
| Down on the pause screen | Leave to the title screen |

You can start with any level. Finishing one leads straight to the next. The game remembers
your best score and your fastest finish for each level.

## How to play

- You have three lives. Each level hides one extra life, a small skull patch.
- The gate only opens once you have all five treasures. The map on the pause screen shows
  where the missing ones are.
- **Tunnels:** press down on a wooden hatch. A tunnel leads straight to the next hatch and
  skips two screens, so you may have to come back for what's above it.
- **Logs:** the rolling ones cost 5 seconds. Every other danger costs a life.
- **Vines:** jump at one to grab it, and press A to let go.
- **Gators:** you can stand on them until they shake. Then they bite.
- **Score:** treasures and coins count, and at the gate you get 20 points for every second
  left and 1000 for every life.

### Level 1: The Jungle

Vines, tar pits, gators, snakes, fire and rolling logs. Three treasures are in the jungle
and two are in the tunnels, on screens 5 and 11.

### Level 2: River and Ruins

- **Lily pads and cracked stones** carry you only for a moment.
- **Piranhas:** bubbles show where one is about to jump.
- **NUTZ** is locked up on screen 7. Touch the cage to free him. He runs ahead, waits in
  front of the next danger and warns you.
- **Stone faces:** their eyes glow before they shoot. Jump over the dart.
- **The big gator** guards the last treasure on screen 13. Jump over it when it charges. When
  it is dizzy, jump on its back. Three hits beat it.

Two treasures are in the tunnels, on screens 5 and 11.

### Level 3: Volcano and Temple

- **Lava stones** shake before they sink, and come up again.
- **Glowing cracks** throw sparks first, then fire. **Shadows** show where a rock falls.
- **The shut door:** stand close to it and press down. NUTZ runs through the gap and opens it.
- **The dark room:** touch the torches to light them.
- **The stone guardian** guards the last treasure on screen 10. It stops close to you and
  pounds the floor. Jump the shock waves, and stand so that it pounds the cracked stones.
  NUTZ shows you where. Three falls beat it.
- **The escape:** the fifth treasure wakes the volcano. From the guardian's room you have
  46 seconds to reach the gate.

Two treasures are in the tunnels, on screens 5 and 8.

## Speed report

The pause screen shows pictures per second. After you exit, the full report shows the
milliseconds spent on the game's rules, on drawing, and on sending the picture to the screen.

## LED

| LED | Meaning |
|---|---|
| Magenta solid | Loading or installing |
| Green solid | Game starting |
| Red (FAIL) | Game files not found, or the game stopped with an error |

## Options

At the top of `payload.sh`:

| Option | What it does |
|---|---|
| `SOUND` | Set to 0 to turn the buzzer off |
| `VIBRATE` | Set to 0 to turn vibration off |

## Files it writes

- `/root/loot/RootTheJungle/progress.txt`: best scores and fastest finishes
- `/root/loot/RootTheJungle/speed.txt`: the speed report
- `/tmp/rootthejungle.log`: errors, and a copy of the speed report

## Credits

The 5x7 bitmap font is from pagerctl by brAinphreAk ([MIT License](THIRD-PARTY-LICENSES.txt)).

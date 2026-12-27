# Pwn the Bunker

An original first-person 3D game for the Pager. Evil Twin has locked up the team in his
bunker. Play **Tac-Pine**: free **Sharky** from the cell block, the **Turtle** from the
server halls and **NUTZ** from the antenna tunnels, then beat **Evil Twin** in his command
room. Everyone you free helps you from then on. Story only: the game never touches a radio.

- **Author:** SECT0101
- **Version:** 1.0.0 (all 4 levels)
- **Category:** Games
- **License:** [GPL-3.0](LICENSE)

## Requirements

- Pager firmware 2.0.0 or newer.
- `python3-light`. If it's missing, the payload offers to install it to `/mmc`
  (about 5 MB, needs internet once).

## Install

Copy the whole `PwnTheBunker` folder, with its `game` folder, to
`/root/payloads/user/games/`:

```
/root/payloads/user/games/PwnTheBunker/payload.sh
/root/payloads/user/games/PwnTheBunker/game/play_pager.py
```

## Controls

| Button | What it does |
|---|---|
| Up / down | Walk |
| Left / right | Turn. A short tap turns a little |
| A | Fire, open a door, press the exit switch |
| Down + A | Call Sharky, once he is free |
| B | Pause and show the map. Hold 2 seconds to exit from anywhere |
| Left / right on the title screen | Choose a level |
| Up / down in the difficulty menu | Choose Easy, Normal or Hard |
| Left / right on the pause screen | Change the detail (50, 80, 100 or 200 rays) |
| Down on the pause screen | Leave to the title screen |
| Down on the title screen | Run the speed test (16 seconds) |

More rays give a sharper picture and take longer to draw.

Clearing a level opens the next one. The game remembers the levels you reached, your
difficulty and your best times.

## How to play

Each door's stripes show what opens it:

| Door | Opens with |
|---|---|
| Yellow | A |
| Green | A, once you have the green card |
| Purple | A, once you have the purple card |
| Red | Only Sharky can break it |

- **Robots** stop and take aim before they fire. Three hits beat one. The first hit
  spoils its aim, but it shrugs off the next ones, so get behind a wall when it aims.
- **Drones** fly right up to you and sting. One hit beats them.
- **Guards** are slow and tough: eight hits, and nothing spoils their aim. Sharky beats
  one in a single charge.
- An enemy that spots you calls the others it can see nearby.
- **White cases** give back 25 health. **Batteries** add 15 charge to your zapper.
  An empty zapper slowly refills to 10.
- **Sharky** charges the way you're facing and knocks over everyone in his path.
  He needs 25 seconds before the next charge.
- **Jammer antennas** stop your zapper from refilling and Sharky from hearing you. The side
  panel turns red while you're in range. Three hits shut one down, or walk up to it and press
  A, which works even with an empty zapper. Batteries always work.
- **The Turtle's** shell blocks three hits. It is whole again when you start over.
- **NUTZ** drops a health case next to you when you're down to 60 health or less, then rests for
  40 seconds. He also marks secret walls near you in yellow on the map.
- **Difficulty:** pick Easy, Normal or Hard after pressing A on the title screen. Your last
  choice is remembered. On Easy, enemies do 40% less damage and take 30% longer to aim. On
  Hard, they do 25% more damage and take 15% less time to aim, and guards and Evil Twin take
  more hits. Levels you reach open for every difficulty.
- If you're beaten, you start again from the last card you found, or from where you
  freed your friend. Beaten enemies stay down.

### Level 1: The Cell Block

1. Go through the yellow door into the corridor. The second cell on the left leads
   to the guard room, where the **green card** is.
2. Open the green door at the far end of the corridor. The **purple card** is at the
   far side of the storage room.
3. The purple door is in the second cell on the right, as you come from the start.
   Walk up to the cage to free Sharky.
4. Face the red door, hold down and press A. Follow Sharky down the hall and press
   the green switch under the EXIT sign.

There is one secret room. Look for a cracked wall in the storage room and press A.

### Level 2: The Server Halls

Sharky is with you from the start.

1. Go through the yellow door into the first hall. A second yellow door in its south wall
   leads to the cold room, where a guard watches the **green card**.
2. Back in the hall, open the green door in the east wall. At the south end of the next
   hall, face the red door and call Sharky. The **purple card** is in the vault behind it.
3. The purple door is in the cold room, opposite the cracked panel. Walk up to the cage
   to free the Turtle.
4. Take the yellow door south into the last hall. The exit switch is at its east end.

There are two secret rooms, both behind panels that have come loose: one in the room where
you start and one in the cold room.

### Level 3: The Antenna Tunnels

Sharky and the Turtle's shell are with you from the start.

1. Follow the tunnel south and east, then take the passage north to the first big room.
   The **green card** is on its west side.
2. Open the green door in the east wall. Shut down the antenna in the next room, then face
   the red door in the south wall and call Sharky. The **purple card** is in the vault behind it.
3. Go back into the tunnels and take the long one south. The purple door is at its east end,
   with NUTZ behind it.
4. The yellow door south of his cage leads to the last hall. Shut down its antenna so Sharky
   can help with the guard. The exit switch is at the east end.

There are two secret rooms: one off the long tunnel south, and one in the last hall, which
NUTZ marks on your map.

### Level 4: The Command Room

Your whole crew is with you from the start.

1. Go east into the robot room, then through its south door into the guard room. The secret
   room off the robot room has supplies, and NUTZ marks it on your map.
2. The door in the south wall leads to the supply room with the **green card**.
3. Stock up, then open the green door in the east wall. It falls shut behind you once the
   fight begins. If you're beaten, you start again from outside the door, in the part of the
   fight you had reached.

**The fight with Evil Twin** has three parts, shown as three bars at the top. A bar is blue
while his shield is up.

1. **The shield.** Your zapper can't get through it. Send Sharky at him, then shoot until the
   shield comes back, 7 seconds later. Sharky only rests 12 seconds here.
2. **The copies.** Two of the three are fakes that vanish in one hit. After a moment NUTZ
   gives the real one a yellow glow.
3. **The antenna.** He jams the room and his shield is back. Shut down the antenna in the
   middle, call Sharky, and finish him.

When he winds up his big shot, get behind a pillar. The Turtle's shell stops it too, and it
is patched up at the start of every part.

The ending shows your best time for each level on the difficulty you played, and the total
once you've cleared all four on it.

## Speed report

The bottom of the side panel shows pictures per second (P/S) and rays (R). After you
exit, the full report shows, for each detail level, pictures per second and the milliseconds
spent on the game's rules, on drawing, and on sending the picture to the screen.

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
| `OPEN_LEVELS` | Levels you can choose without reaching them first. Set to 4 to open them all |

## Files it writes

- `/root/loot/PwnTheBunker/progress.txt`: levels reached, difficulty and best times
- `/root/loot/PwnTheBunker/speed.txt`: the speed report
- `/tmp/pwnthebunker.log`: errors, and a copy of the speed report

## Credits

The 5x7 bitmap font is from pagerctl by brAinphreAk ([MIT License](THIRD-PARTY-LICENSES.txt)).

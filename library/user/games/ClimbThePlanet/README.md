# Climb the Planet

An original arcade climber for the Pager. Evil Twin has jammed the comms tower
and locked up the team. Help **Tac-Pine** climb three stages, beat Evil Twin and
free **Sharky**, the **Turtle** and **NUTZ**. Story only: the game never touches a radio.

- **Author:** SECT0101
- **Version:** 1.0.0 (all 3 stages)
- **Category:** Games
- **License:** [GPL-3.0](LICENSE)

## Requirements

- Pager firmware 2.0.0 or newer.
- `python3-light`. If it's missing, the payload offers to install it to `/mmc`
  (about 5 MB, needs internet once).

## Install

Copy the whole `ClimbThePlanet` folder, with its `game` folder, to
`/root/payloads/user/games/`:

```
/root/payloads/user/games/ClimbThePlanet/payload.sh
/root/payloads/user/games/ClimbThePlanet/game/play_pager.py
```

## Controls

| Button | What it does |
|---|---|
| D-pad | Move and climb |
| A | Jump, select |
| Down + A | Call Sharky (Stages 2 and 3, once per life) |
| Left / right on the title screen | Choose a stage |
| B | Pause. Hold 2 seconds to exit from anywhere |

## The stages

1. **Recon:** swinging cable bridges, three keys, and Sharky in the cage at the top.
2. **Channel Hop:** pads marked 1, 6 and 11 are only solid while that channel is
   tuned. The display at the top shows the channel. A pad gets an outline just
   before it appears and blinks before it drops out. Free the Turtle.
3. **Showdown:** Evil Twin throws packets at wherever you're standing, so keep
   moving. Cut the three uplinks, then beat him on the roof to free NUTZ.

Finish all three and the climb starts again, faster. Clearing a stage gives back one life.

**Sharky** helps on Stages 2 and 3. Hold down and press A, and he races along the catwalk,
biting through everything in his way. **The Turtle's shell** takes one hit for you on
Stage 3, and on Stage 1 once you've finished the game.

## How to beat each stage

Press left or right on the title screen to choose a stage.

### Stage 1: Recon

All three keys are at the far left end of a catwalk.

1. Go right, jump the surge and climb the ladder. Ride the bridge left to **key 1**.
2. Take the next ladder, go right to the end and climb again.
3. Go left, grab the shield and jump the gap to **key 2**. Come back to the middle ladder and climb.
4. Jump left to **key 3**, then go right over the bridge to the ladder at the far right.
5. Go left, grab the battery and climb the ladder at the far left. Ride the last bridge right to Sharky.

### Stage 2: Channel Hop

Channels always change in the order 1, 6, 11, and so do the pads on your way. Jump
to the next pad when it appears. Both pads stay solid together for about a second.

1. Go right and climb pads 1 and 6, then go left across pads 1 and 6 to **key 1** at the far left.
2. Climb the ladder, wait out the striped floor (channel 11) and cross pads 1, 6 and 11 to **key 2** at the far right.
3. Take the ladder by that key, go left past the drone and over the bridge, and grab the shield.
4. Climb pads 1 and 6, then go right across pads 1 and 6 to **key 3** at the far right.
5. Climb the ladder, go left past the battery, and climb pads 1, 6 and 11.
6. Go right past the drone, climb the ladder, then go left across pads 1 and 6 to the Turtle.

### Stage 3: Showdown

Move as soon as the red line appears. That goes for ladders too.

1. Go right against the moving floor, jump the surge and climb the ladder.
2. Go left over the bridge to **uplink 1** at the far left. Wait out the striped floor (channel 6).
3. Climb the ladder, go right across pads 1, 6 and 11, and climb the ladder there.
4. Go left past the drone and over the bridge to **uplink 2** at the far left.
5. Climb pads 1 and 6. Go right, wait out the striped floor (channel 11) and cross pad 1 to **uplink 3** at the far right.
6. Climb the nearby ladder, go left past the battery and climb the ladder at the far left.
7. Go right over the bridge, grab the shield, cross pad 6 and climb to the roof.

### Beating Evil Twin

1. Stand about three character widths away. His purple guard hurts.
2. Jump the shock wave. It comes the moment his guard drops.
3. Run into him while **HIT!** flashes. You have 2.7 seconds for the first hit, 2.3 for
   the second and 2 for the third.
4. Three hits beat him. He moves from the middle to the right to the left, even if you miss.
5. If you leave the roof, he starts his attack over when you come back. Your hits still count.
6. Run to the cage at the far left to free NUTZ.

Save Sharky for the roof: he bites straight through the purple guard for a free hit.
If you lose a life there, you restart on the roof and your hits still count.

## What you'll meet

| You see | What it is |
|---|---|
| Red flashing jammer | A corrupted packet is about to drop there |
| Blue sparks | A surge on the catwalk. Jump it for 100 points |
| Purple drone | A deauther that bobs up and down. Duck under or jump over |
| Striped floor | Noise. Live while its color matches the channel |
| Blue moving floor | A data stream that carries you along |
| Red line and bar | Where Evil Twin's next packet will land |
| Green shield | 7 seconds of encryption. Smash hazards for 200 points |
| Battery | Near the top. Adds 40 seconds |
| Yellow key | Find all three to open the cage |

The top of each ladder you climb is a checkpoint. The battery is your clock, and
what's left becomes bonus points. After losing a life you restart with at least 30 seconds.
The bar at the top shows which helpers you still have: SHARKY, SHELL or both.

## LED

| LED | Meaning |
|---|---|
| Magenta solid | Loading or installing |
| Green solid | Game starting |
| D-pad: left, up, right | Your three lives |
| D-pad: down | The channel (blue 1, orange 6, pink 11). In the boss fight, gold means hit him now. Flashes red when the battery is low |
| D-pad: all blue | Encrypted |
| D-pad: all flashing red | You were hit |
| Red (FAIL) | Game files not found, or the game stopped with an error |

## Options

At the top of `payload.sh`:

| Option | Set to 0 to |
|---|---|
| `SOUND` | Turn the buzzer off |
| `VIBRATE` | Turn vibration off |
| `LIGHTS` | Leave the d-pad LEDs alone |

## Files it writes

- `/root/loot/ClimbThePlanet/best.txt`: best score
- `/tmp/climbtheplanet.log`: errors, and a speed line for tuning

## Credits

The 5x7 bitmap font is from pagerctl by brAinphreAk ([MIT License](THIRD-PARTY-LICENSES.txt)).

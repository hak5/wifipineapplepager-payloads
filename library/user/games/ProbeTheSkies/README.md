# Probe the Skies

An original biplane game for the Pager, seen from the cockpit. Play **Tac-Pine** and take on
Evil Twin's scouts, balloons, supply train and airship, and finally Evil Twin himself, over
three missions. It never touches a radio.

- **Author:** SECT0101
- **Version:** 1.0.0
- **Category:** Games
- **License:** [GPL-3.0](LICENSE)

## Requirements

- Pager firmware 2.0.0 or newer.
- `python3-light`. If it's missing, the payload offers to install it to `/mmc`
  (about 5 MB, needs internet once).

## Install

Copy the whole `ProbeTheSkies` folder, with its `game` folder, to `/root/payloads/user/games/`.

## Controls

| Button | What it does |
|---|---|
| Left / right | Bank and turn |
| Up / down | Climb and dive |
| A | Fire. Keep it held for a burst |
| B | Pause. Hold 2 seconds to exit from anywhere |
| Left / right on the title screen | Choose the mission |
| Left / right on the pause screen | Change the detail (240 or 480 columns) |
| Down on the pause screen | Leave to the title screen |
| Down on the title screen | Run the speed test (16 seconds) |

Let go of the buttons and the plane levels out.

## Mission 1: The Front

Bring down 6 scouts and 3 observation balloons, then land at your airfield.

- **Aiming:** the gun sight turns yellow when a shot would hit. Four hits bring down a scout,
  five a balloon. Don't fly into them.
- **Radar:** red is a scout, yellow a balloon, green your airfield. The top is straight ahead.
  A yellow arrow shows which way to turn when there is nothing in sight.
- **Scouts in front** fire at you as they come straight at you. Shoot first or get out of the way.
- **Scouts behind you** are the real danger. Turn hard and keep turning: that spoils their aim.
  They then rush past, and you can get behind them.
- **Your plane** can take 8 hits and starts to smoke at 3. You have 3 planes. What you brought
  down stays down when you get a new one.
- **The ground:** a gentle touch costs one hit, a dive costs the plane.
- **Landing:** when everything is down, follow the arrow home and fly through the yellow gates.
  The plane helps you line up and come down, unless you steer.

## Mission 2: The Convoy

Evening in a river valley. Stop 6 trucks on the road and a supply train, bring down 3 scouts, then
land between the lamps.

- **Trucks:** come in from above, fire in the dive and pull up in time. Three hits each.
- **The train:** shoot its 4 wagons first, three hits each. Only then can you stop the engine, with
  five hits. You have just under 4 minutes before it crosses the bridge. If it gets away, its
  points are lost but the mission goes on.
- **Guns on the ground:** two trucks and one wagon fire at you. The longer you fly straight, the
  closer their bursts get. Turn when you see the warning, or take out the guns first.
- **Nutz** sits behind you and fires at a scout on your tail. He then needs 30 seconds to reload:
  the bar next to his face shows how far he is.
- **Radar:** yellow is a truck, white the train.

## Mission 3: The Airship

Sunrise over a lake. A huge airship is on its way to your airfield.

- **The airship:** shoot out its 4 engines, three hits each. Then its gas bag burns and it goes
  down. You have about 6 minutes before it reaches your airfield, and if it does, the mission is
  lost. The top bar shows how far it still has to go.
- **Its gunners** hang below it and fire to the sides and downwards. Attack from straight ahead,
  from behind or from above.
- **The gas bag:** flying into it costs two hits and throws you off.
- **Escort:** 2 scouts guard it, one at a time. Nutz is your rear gunner again.
- **Evil Twin:** when the airship is down, he comes in his purple triplane. He takes 10 hits and
  turns tighter than his scouts. Beat him and he bails out.
- **Land** at sunrise.

Fly all three missions in a row, starting with Mission 1, and the game adds up a total score
on the last screen. The best total is saved too.

## Points

| What | Points |
|---|---|
| Scout | 500 |
| Balloon | 300 |
| Truck or wagon | 250 |
| Engine of the train | 1000 |
| Engine of the airship | 300 |
| Airship | 2000 |
| Evil Twin | 2500 |
| Landing | 1000 |
| Every plane left | 500 |
| Every hit your plane could still take | 100 |

## Options

At the top of `payload.sh`: `SOUND` and `VIBRATE`, 1 for on and 0 for off.

## Files it writes

- `/root/loot/ProbeTheSkies/progress.txt`: best score of each mission, and the best total
- `/root/loot/ProbeTheSkies/speed.txt`: the speed report, also shown after you exit
- `/tmp/probetheskies.log`: errors, and a copy of the speed report

## Credits

The 5x7 bitmap font is from pagerctl by brAinphreAk ([MIT License](THIRD-PARTY-LICENSES.txt)).

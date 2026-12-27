"""The rules, shared by every stage, with no drawing in here. Layouts are in levels.py.

Every hazard's position depends only on the hazard clock, so a run is fully
repeatable. tools/test_stages.py in the source repository relies on that to prove each stage can be finished.
"""
import math

from levels import FPS, LEVELS

UP, DOWN, LEFT, RIGHT, A, B = 1, 2, 4, 8, 16, 32
W, H = 480, 490                             # world size in pixels
SPEED, JUMP, GRAVITY = 2.0, 4.1, 0.38
CHARGE = 40 * FPS                           # what the battery pickup adds
RESERVE = 30 * FPS                          # least battery you restart with after losing a life
WARN = 26                                   # frames a jammer flashes before it drops
CHANNELS = (1, 6, 11)
BOSS_HITS = 3
APPEAR, AIM, OPEN = 34, 30, 80               # frames of each part of the boss's attack
OVERLAP = 30                                # frames two channels' pads are solid together


def patrol(left, right, speed, clock):
    span = right - left
    d = clock * speed % (2 * span)
    return (left + d, 1) if d < span else (right - (d - span), -1)


class Stage:
    def __init__(self, loop=0, score=0, lives=3, number=0):
        self.loop, self.score, self.lives, self.number = loop, score, lives, number
        self.level = LEVELS[number]
        self.frame = 0
        self.clock = 40.0                   # hazard clock, runs faster on later loops
        self.battery = self.level.battery
        self.keys = ()
        self.shield = 0                     # frames of shield left
        self.got_shield = self.got_patch = self.got_charge = False
        self.broken = {}                    # hazard id -> frame it comes back
        self.spawn = (40, 470)
        self.state = "play"                 # play, dead, over, clear
        self.timer = 0
        # the Turtle's thanks for being freed: his shell takes one hit
        self.shell = "shell" in self.level.allies or (number == 0 and loop > 0)
        self.strike = None                  # Evil Twin's aimed packet: [x, start y, end y, frames so far]
        self.calm = 150                     # frames until the next strike
        self.hits = 0                       # times Evil Twin has been hit
        self.boss = None                    # [x, frames into this attack] once the fight is on
        self.spot = 0
        self.waves = ()                     # shock waves on the roof: (id, x, direction)
        self.note = ("%s 3 %sS. FREE %s." % ("CUT" if self.level.boss else "FIND", self.level.item, self.level.rescue),
                     100)
        self.events = []                    # sounds and sparks for the front end
        self.place()

    def place(self):
        self.x, self.y = map(float, self.spawn)
        self.vx = self.vy = 0.0
        self.face = 1
        self.ladder = None
        self.ground = True
        self.ride = None                    # index of the bridge we stand on
        self.safe = 50                      # frames of blinking after a respawn
        self.cleared = ()                   # hazards already scored in this jump
        self.walk = 0
        self.shark = "shark" in self.level.allies     # one call per life
        self.bite = None                    # Sharky on the move: [x, y, direction, frames left]

    def copy(self):
        s = Stage.__new__(Stage)
        s.__dict__.update(self.__dict__)
        s.broken = dict(self.broken)
        s.bite = self.bite and list(self.bite)
        s.strike = self.strike and list(self.strike)
        s.boss = self.boss and list(self.boss)
        s.events = []
        return s

    # ---- channel hopping
    def channel(self):
        return int(self.clock // self.level.hop) % 3

    def tuned(self, ch):
        """Frames until this channel's pads appear (0 = solid now), and frames they stay solid."""
        hop = self.level.hop
        t = (self.clock - ch * hop) % (3 * hop)
        return (0, hop + OVERLAP - t) if t < hop + OVERLAP else (3 * hop - t, 0)

    # ---- moving things
    def bridge(self, i, clock=None):
        """(left, right, surface y) of a bridge; it hangs level at both ends of its swing."""
        cx, amp, width, y, period = self.level.bridges[i]
        s = math.sin(2 * math.pi * (self.clock if clock is None else clock) / period)
        x = cx + amp * s
        return x - width / 2, x + width / 2, y + 6 * (1 - s * s)

    def packet(self, i):
        """None, ("warn", x, y) or ("fall", x, y)."""
        x, y, period, offset = self.level.jammers[i]
        t = (self.clock + offset) % period
        if t < WARN:
            return "warn", x, y
        t -= WARN
        py = y + 6 + 1.2 * t + 0.06 * t * t
        return ("fall", x, py) if py < self.level.jam_floor[i] - 4 else None

    def hazards(self):
        """[(id, center x, center y, half width, half height)] that can hurt now."""
        out, level = [], self.level
        for i, (l, r, y, ch) in enumerate(level.noise):
            if ch == self.channel():
                out.append((("noise", i), (l + r) / 2, y - 4, (r - l) / 2 - 5, 4))
        for i, (l, r, y, v) in enumerate(level.surges):
            out.append((("surge", i), patrol(l, r, v, self.clock)[0], y - 5, 3, 4))
        for i, (l, r, y, v) in enumerate(level.drones):
            x = patrol(l, r, v, self.clock)[0]
            out.append((("drone", i), x, y - 22 + 15 * math.sin(self.clock * 0.05), 7, 3))
        for i in range(len(level.jammers)):
            p = self.packet(i)
            if p and p[0] == "fall":
                out.append((("packet", i), p[1], p[2], 3, 4))
        if self.strike and self.strike[3] >= WARN:
            out.append((("strike", 0), self.strike[0], self.strike_y(), 4, 5))
        for n, x, _ in self.waves:
            out.append((("wave", n), x, self.level.cage[1] - 5, 4, 5))
        return [h for h in out if self.broken.get(h[0], 0) <= self.frame]

    def strike_y(self):
        t = self.strike[3] - WARN
        return self.strike[1] + 2 * t + 0.08 * t * t

    def boss_open(self):
        """True while Evil Twin's guard is down."""
        return bool(self.boss) and self.boss[1] >= APPEAR + AIM

    def attack(self, speed):
        """Evil Twin: aimed packets while you climb, then the fight on the roof."""
        roof = self.level.cage[1]
        if self.hits >= BOSS_HITS:
            self.boss, self.strike = None, None
        elif self.boss and self.y > roof:       # you left the roof: he starts over when you return
            self.boss[1], self.waves = 0, ()
        elif self.boss:
            b = self.boss
            before, b[1] = b[1], b[1] + speed
            if before < APPEAR + AIM <= b[1]:
                self.waves += ((self.frame, b[0] - 14, -1), (self.frame + 0.5, b[0] + 14, 1))
                self.events.append("pulse")
            elif b[1] >= APPEAR + AIM + OPEN - 10 * self.hits:
                self.move_boss()
        elif len(self.keys) == 3 and self.ground and self.y == roof:
            self.boss, self.strike = [self.level.boss[self.spot], 0], None
            self.note = ("HIT HIM WHEN HIS GUARD DROPS!", 110)
        elif self.strike:
            self.strike[3] += speed
            if self.strike[3] >= WARN and self.strike_y() >= self.strike[2] - 4:
                self.strike, self.calm = None, 130 - 20 * len(self.keys)
        elif self.y > roof:                 # aims at where you are now, so keep moving
            self.calm -= speed
            if self.calm <= 0 and self.ground and not self.safe:
                self.strike = [self.x, max(roof + 10, self.y - 110), self.y, 0]
                self.events.append("aim")
        self.waves = tuple((n, x + 2.3 * speed * d, d) for n, x, d in self.waves if 0 < x < W)

    def move_boss(self):
        self.spot = (self.spot + 1) % len(self.level.boss)
        self.boss = [self.level.boss[self.spot], 0]

    def hit_boss(self):
        self.hits += 1
        self.score += 500
        self.events.append(("hit", self.boss[0], self.level.cage[1] - 24))
        if self.hits >= BOSS_HITS:
            self.boss, self.waves = None, ()
            self.note = ("EVIL TWIN IS DOWN! FREE " + self.level.rescue, 110)
            self.events.append("win")
        else:
            left = BOSS_HITS - self.hits
            self.note = ("%d MORE HIT%s" % (left, "" if left == 1 else "S"), 60)
            self.move_boss()

    def surface(self, x, lo, hi):
        """Highest walkable surface under x between lo and hi: (y, bridge index or None)."""
        best = None
        for l, r, s in self.level.floors:
            if l - 4 <= x <= r + 4 and lo <= s <= hi and (best is None or s < best[0]):
                best = (s, None)
        for l, r, s, ch in self.level.pads:
            if l - 4 <= x <= r + 4 and lo <= s <= hi and (best is None or s < best[0]) and self.tuned(ch)[1]:
                best = (s, None)
        for i in range(len(self.level.bridges)):
            l, r, s = self.bridge(i)
            if l - 4 <= x <= r + 4 and lo <= s <= hi and (best is None or s < best[0]):
                best = (s, i)
        return best

    # ---- one frame
    def step(self, held, pressed):
        self.events = []
        self.frame += 1
        if self.note and self.note[1] > 0:
            self.note = (self.note[0], self.note[1] - 1)
        if self.state == "dead":
            self.timer -= 1
            if self.timer <= 0:
                if self.lives <= 0:
                    self.state = "over"
                else:
                    self.state = "play"
                    self.battery = max(self.battery, RESERVE)
                    self.place()
            return
        if self.state != "play":
            self.timer += 1
            return
        old = self.clock
        self.clock += 1 + 0.15 * min(self.loop, 6)
        self.battery -= 1
        self.safe = max(0, self.safe - 1)
        self.shield = max(0, self.shield - 1)
        if self.battery <= 0:
            self.battery = self.level.battery // 2
            self.die()
            return
        if self.frame == 130 and self.shark and self.number == 1 and self.loop == 0:
            self.note = ("NEED SHARKY? HOLD DOWN, PRESS A", 110)
        if self.battery == 20 * FPS:
            self.note = ("BATTERY LOW", 60)
            self.events.append("low")

        move = (1 if held & RIGHT else 0) - (1 if held & LEFT else 0)
        if self.ladder is not None:
            self.climb(held, move)
        else:
            self.run_and_jump(held, pressed, move, old)
        if self.level.boss:
            self.attack(self.clock - old)
        if self.bite:
            self.run_shark()
        self.touch()

    def run_shark(self):
        """Sharky races along the catwalk and bites through every hazard on it."""
        b = self.bite
        b[0] += 4.5 * b[2]
        b[3] -= 1
        for hid, hx, hy, hw, hh in self.hazards():
            if abs(hx - b[0]) < hw + 12 and b[1] - 34 < hy < b[1] + 2:
                self.broken[hid] = self.frame + 6 * FPS
                self.score += 200
                self.events.append(("bite", hx, hy))
        if self.boss and self.boss[1] >= APPEAR and abs(self.boss[0] - b[0]) < 22 and b[1] == self.level.cage[1]:
            self.hit_boss()                 # Sharky bites straight through his guard
            b[3] = 0
        if b[3] <= 0 or not any(l - 4 <= b[0] <= r + 4 and s == b[1] for l, r, s in self.level.floors):
            self.bite = None

    def climb(self, held, move):
        lx, top, bottom = self.level.ladders[self.ladder]
        self.x = float(lx)
        dy = (1.5 if held & DOWN else 0) - (1.5 if held & UP else 0)
        self.y += dy
        if dy:
            self.walk += 1
            if self.walk % 8 == 0:
                self.events.append("rung")
        if self.y <= top:
            self.y, self.ladder, self.ground, self.ride = float(top), None, True, None
            self.checkpoint(lx, top)
        elif self.y >= bottom:
            self.y, self.ladder, self.ground, self.ride = float(bottom), None, True, None

    def checkpoint(self, x, y):
        if y < self.spawn[1]:               # never move back down the tower
            self.spawn = (x, y)

    def run_and_jump(self, held, pressed, move, old):
        if move:
            self.face = move
        if self.ground:
            for i, (lx, top, bottom) in enumerate(self.level.ladders):
                if abs(self.x - lx) <= 7 and not pressed & A:
                    up = held & UP and abs(self.y - bottom) < 2
                    if up or (held & DOWN and abs(self.y - top) < 2):
                        self.ladder, self.x = i, float(lx)
                        self.y += -2 if up else 2
                        return
            if self.ride is not None:       # carried along by the bridge
                a, b = self.bridge(self.ride, old), self.bridge(self.ride)
                self.x += b[0] - a[0]
            for l, r, s, v in self.level.belts:
                if s == self.y and l <= self.x <= r:
                    self.x += v
            self.vx = move * SPEED
            self.walk = self.walk + 1 if move else 0
            if self.walk % 9 == 4:
                self.events.append("step")
            if pressed & A and held & DOWN and self.shark and any(
                    l <= self.x <= r and s == self.y for l, r, s in self.level.floors):
                self.shark, self.bite = False, [self.x, self.y, self.face, 110]
                self.events.append("shark")
            elif pressed & A:
                self.ground, self.ride, self.vy, self.cleared = False, None, -JUMP, ()
                self.events.append("jump")
        else:
            self.vx += max(-0.25, min(0.25, move * SPEED - self.vx))     # a little air control
        self.x = max(7.0, min(W - 7.0, self.x + self.vx))
        if self.ground:
            s = self.surface(self.x, self.y - 8, self.y + 8)
            if s:
                self.y, self.ride = float(s[0]), s[1]
            else:
                self.ground, self.ride, self.vy = False, None, 0.0
        else:
            before = self.y
            self.vy = min(5.0, self.vy + GRAVITY)
            self.y += self.vy
            if self.vy > 0:
                s = self.surface(self.x, before - 2, self.y)
                if s:
                    self.y, self.ride, self.ground, self.vy = float(s[0]), s[1], True, 0.0
                    self.events.append("land")

    def touch(self):
        x, y = self.x, self.y
        for hid, hx, hy, hw, hh in self.hazards():
            if abs(hx - x) < hw + 5 and y - 20 < hy + hh and y > hy - hh:
                if self.shield:
                    self.broken[hid] = self.frame + 4 * FPS
                    self.score += 200
                    self.events.append(("smash", hx, hy))
                elif not self.safe:
                    if self.hurt():
                        return
                    self.broken[hid] = self.frame + 4 * FPS
            elif (not self.ground and self.ladder is None and hid[0] in ("surge", "drone", "wave") and abs(hx - x) < 6
                  and 0 < hy - y < 34 and hid not in self.cleared):
                self.cleared += (hid,)
                self.score += 100
                self.events.append(("points", 100))
        if self.boss and abs(self.boss[0] - x) < 17 and -46 < y - self.level.cage[1] <= 0:     # only up on the roof
            if self.boss_open():
                self.hit_boss()
            elif self.boss[1] >= APPEAR and not self.safe and not self.shield and self.hurt():
                return
        for cx, cy in self.level.checks:
            if self.ground and y == cy and abs(cx - x) < 30:
                self.checkpoint(cx, cy)
        for i, (kx, ky) in enumerate(self.level.keys):
            if i not in self.keys and abs(kx - x) < 12 and abs(ky - y) < 24:
                self.keys += (i,)
                self.score += 300
                self.events.append("key")
                left = 3 - len(self.keys)
                self.note = ("%d %s%s TO GO" % (left, self.level.item, "" if left == 1 else "S") if left else
                             "UPLINKS CUT! GET TO THE ROOF" if self.level.boss else "CAGE UNLOCKED! GET TO " + self.level.rescue,
                             80)
        if not self.got_shield and abs(self.level.shield[0] - x) < 12 and abs(self.level.shield[1] - y) < 24:
            self.got_shield, self.shield = True, 7 * FPS
            self.note = ("ENCRYPTED! SMASH THROUGH", 60)
            self.events.append("shield")
        if not self.got_patch and abs(self.level.patch[0] - x) < 12 and abs(self.level.patch[1] - y) < 24:
            self.got_patch = True
            self.score += 1337
            self.note = ("1337 PATCH!", 60)
            self.events.append("key")
        if not self.got_charge and abs(self.level.charger[0] - x) < 12 and abs(self.level.charger[1] - y) < 24:
            self.got_charge = True
            self.battery = min(self.level.battery, self.battery + CHARGE)
            self.note = ("BATTERY RECHARGED", 60)
            self.events.append("charge")
        if abs(self.level.cage[0] - x) < 24 and abs(self.level.cage[1] - y) < 4:
            if len(self.keys) == 3 and (not self.level.boss or self.hits >= BOSS_HITS):
                self.state, self.timer = "clear", 0
                self.score += self.battery // FPS * 10
                self.events.append("clear")
            elif not self.note or self.note[1] <= 0:
                left = 3 - len(self.keys)
                self.note = ("LOCKED: FIND %d MORE %s%s" % (left, self.level.item, "" if left == 1 else "S") if left else
                             "BEAT EVIL TWIN FIRST", 50)

    def hurt(self):
        """Takes a hit. The Turtle's shell absorbs the first one; returns True if it cost a life."""
        if self.shell:
            self.shell, self.safe = False, 60
            self.note = ("SHELL TOOK THE HIT", 50)
            self.events.append("shell")
            return False
        self.die()
        return True

    def die(self):
        self.strike, self.waves, self.calm = None, (), 150
        if self.boss:
            self.boss[1] = 0
        self.lives -= 1
        self.shield = 0
        self.state, self.timer, self.ladder = "dead", 42, None
        self.events.append("die")

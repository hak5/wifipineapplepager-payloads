"""The rules of the jungle: running, jumping, vines, hazards and loot. No drawing here."""
import math

from level import LEVELS, QUAKE, SLAB, STONE, TIMES, VALUES

UP, DOWN, LEFT, RIGHT, A, B = 1, 2, 4, 8, 16, 32
FPS = 30
WIDE = 480
GROUND, CEIL, FLOOR = 152, 168, 212     # where feet stand, the tunnel's roof and its floor
TALL = 24                               # the hero
RUN, JUMP, FALL = 3.2, -6.6, 0.55
LOW_JUMP, LOW_FALL = -3.1, 0.25         # under the tunnel's roof: just as long, but lower
VINE_TOP, VINE_LONG, VINE_ANGLE, VINE_TIME = 24, 94, 0.92, 96       # pixels, pixels, radians, steps per swing
GATOR_TIME, GATOR_WARN, GATOR_OPEN = 120, 75, 87                    # steps: jaws shake at WARN and open at OPEN
SINK_TIME = 140
PAD_TIME, PAD_GONE = 28, 45             # how long a lily pad carries the hero and how long it stays under
STONE_TIME, STONE_GONE = 13, 110        # when a stone falls after a step on it and when it is back
FISH_TIME, FISH_AIR, FISH_HIGH, FISH_WARN = 100, 40, 64, 20
DART_SPEED, DART_WARN = 4.5, 24
BOSS_LONG, BOSS_TALL, BOSS_LIVES = 36, 22, 3
BOSS_REST, BOSS_WARN, BOSS_DAZE = 34, 26, 90
STEP_TIME, STEP_SHAKE, STEP_DOWN = 135, 84, 102
VENT_WARN, VENT_ON, VENT_HIGH = 26, 34, 74
ROCK_WARN, ROCK_FALL, ROCK_BREAK = 30, 16, 10
BLADE_TOP, BLADE_LONG, BLADE_ANGLE = 22, 106, 1.0
GUARD_NEAR, GUARD_WIDE, GUARD_RAISE, GUARD_DROP = 64, 22, 32, 34
WAVE_SPEED = 4.4
WET = ("pool", "tar", "sink", "river", "lava")
LIVES = 3
COIN, LOG_COST, LOG_STUN = 50, 5, 16
LAST = len(LEVELS[0]) - 1


class World:
    def __init__(self, level=0):
        self.level, self.rooms, self.value = level, LEVELS[level], VALUES[level]
        self.score, self.lives, self.left = 0, LIVES, TIMES[level] * FPS
        self.boss_left = BOSS_LIVES     # hits the big gator can still take
        self.nutz, self.nutz_x = level == 2, 0.0                 # freed, and where Nutz is
        self.broken = []                # slabs the guardian fell through
        self.open, self.lit = set(), set()                  # screens with an open door, torches that burn
        self.quake = False              # the volcano erupts
        self.loot = []                  # what was found, in order
        self.taken = set()              # (screen, what) already picked up
        self.sounds = []
        self.warned = self.left         # the time left when the clock was last checked
        self.deaths = {}                # what caused them, for tuning
        self.state, self.over = "ground", ""
        self.x, self.y, self.face, self.walk = 30.0, float(GROUND), 1, 0
        self.vx = self.vy = 0.0
        self.tunnel = False
        self.enter(0)

    # ---- screens -----------------------------------------------------------------------------------------------
    def enter(self, number):
        self.screen, self.room = number, self.rooms[number]
        self.nutz_x = self.x
        self.popups = []                # they belong to the screen just left
        self.back_here()
        self.start = (self.x, self.tunnel, self.face)

    def back_here(self):
        """Puts the screen's hazards where they begin."""
        room = self.room
        self.t = 0
        self.safe = 20                  # steps in which nothing can hurt
        count, speed = room.get("logs", (0, 0))
        self.logs = [float(room.get("log_at", 300)) + i * WIDE / 2 for i in range(count)]
        if speed and self.x > WIDE / 2:
            self.logs = [x - 100 for x in self.logs]
        self.spiders = [[(a + b) / 2, 1] for a, b in room.get("spiders", ())]
        self.hold, self.let_go, self.fling = 0, 0, False
        self.stun = self.gone = 0
        self.bounced = False
        self.pads = [0] * len(room.get("pads", ()))         # above 0: going down, below 0: under water
        pit = room.get("pit")
        self.stones = [0] * ((pit[2] - pit[1]) // STONE if "stones" in room else 0)        # steps since it was stepped on
        self.boss_do, self.boss_t = "rest" if self.boss_left else "gone", 0
        self.boss_way = -1 if self.x < WIDE / 2 else 1      # waits on the far side
        self.boss_x = 420.0 if self.boss_way < 0 else 60.0
        if "guard" in room and self.boss_left:
            self.boss_do = "walk"
        self.missed = 0                                     # times the guardian pounded solid floor
        self.waves = []                                     # [x, direction] of the shock waves
        self.sent = False                                   # Nutz is on the way to a plate

    def pit(self):
        """(kind, left, right) of the open pit, or None."""
        pit = self.room.get("pit")
        if self.broken and "slabs" in self.room:
            x = min(self.broken, key=lambda at: abs(at - self.x))
            return "spikes", x - SLAB, x + SLAB
        if pit and pit[0] == "sink":
            t = self.t % SINK_TIME
            open_ = 0 if t < 55 else (t - 55) / 20 if t < 75 else 1 if t < 120 else (140 - t) / 20
            half = (pit[2] - pit[1]) / 2 * open_
            mid = (pit[1] + pit[2]) / 2
            return (pit[0], mid - half, mid + half) if half > 6 else None
        return pit

    def vine(self):
        """(x, y) of the top and of the end of the vine, and its angle and turning speed."""
        turn = 2 * math.pi / VINE_TIME
        a = -VINE_ANGLE * math.cos(self.t * turn)
        x = self.room["vine"]
        return x, VINE_TOP, x + VINE_LONG * math.sin(a), VINE_TOP + VINE_LONG * math.cos(a), a, VINE_ANGLE * turn * math.sin(self.t * turn)

    def jaws(self):
        """0 closed, 1 about to open, 2 open."""
        t = self.t % GATOR_TIME
        return 0 if t < GATOR_WARN else 1 if t < GATOR_OPEN else 2

    def raft(self, i, t=None):
        middle, reach, long, start = self.room["rafts"][i]
        return middle - reach * math.cos(((self.t if t is None else t) / long + start) * 2 * math.pi)

    def fish(self, i):
        """(height above the water, direction) while it is in the air, 0 when bubbles show, else None."""
        t = (self.t + self.room["fish"][i][1]) % FISH_TIME - FISH_WARN
        if not 0 <= t < FISH_AIR:
            return 0 if t < 0 else None
        half = FISH_AIR / 2
        return FISH_HIGH * (1 - ((t - half) / half) ** 2), 1 if t < half else -1

    def dart(self, i):
        """Where its dart is, 0 when it is about to shoot, else None."""
        x, way, _, every, first = self.room["darts"][i]
        if self.t < first - DART_WARN:
            return None
        t = (self.t - first) % every
        if t >= every - DART_WARN:
            return 0
        x += way * (8 + t * DART_SPEED)
        return x if 0 < x < WIDE else None

    def stone(self, i):
        """How a stone in the lava is: 0 up, 1 shaking, 2 under."""
        t = (self.t + self.room["steps"][i][1]) % STEP_TIME
        return 0 if t < STEP_SHAKE else 1 if t < STEP_DOWN else 2

    def vent(self, i):
        """The height of its fire, 0 when it rumbles, else None."""
        _, every, first = self.room["vents"][i]
        t = self.t - first
        if t < -VENT_WARN:
            return None
        t %= every
        if t >= every - VENT_WARN:
            return 0
        return min(VENT_HIGH, 14 + t * 12, 6 + (VENT_ON - t) * 12) if t < VENT_ON else None

    def rocks(self):
        return self.room.get("rocks", ()) + (QUAKE if self.quake and "guard" not in self.room else ())

    def rock(self, at):
        """(what, how far): "shadow", "fall" with its height above the ground, "break", or None."""
        _, every, first = at
        t = self.t - first
        if t < -ROCK_WARN:
            return None
        t %= every
        if t >= every - ROCK_WARN:
            return "shadow", t - every + ROCK_WARN
        if t < ROCK_FALL:
            return "fall", 126 * (1 - (t / ROCK_FALL) ** 2)
        return ("break", t - ROCK_FALL) if t < ROCK_FALL + ROCK_BREAK else None

    def blade(self, i):
        x, long, start = self.room["blades"][i]
        a = BLADE_ANGLE * math.cos((self.t / long + start) * 2 * math.pi)
        return x + BLADE_LONG * math.sin(a), BLADE_TOP + BLADE_LONG * math.cos(a)

    def door_shut(self):
        return "door" in self.room and self.screen not in self.open

    def loot_here(self):
        """The screen's treasure, if it's there to be picked up."""
        loot = self.room.get("loot")
        return loot if loot and loot[0] not in self.loot and not (("boss" in self.room or "guard" in self.room) and self.boss_left) else None

    def gate_open(self):
        return len(self.loot) >= len(self.value)

    # ---- one step ----------------------------------------------------------------------------------------------
    def step(self, held, pressed):
        self.sounds = []
        self.t += 1
        self.popups = [(x, y - 1, text, n - 1) for x, y, text, n in self.popups if n > 1]
        if self.over:
            return
        if self.state == "dead":
            self.gone += 1
            if self.gone > 36:
                self.lives -= 1
                if self.lives < 1:
                    self.over = "lost"
                    return
                (self.x, self.tunnel, self.face), self.state = self.start, "ground"
                self.y, self.vx, self.vy = float(FLOOR if self.tunnel else GROUND), 0.0, 0.0
                self.back_here()
                self.safe = 45
            return
        self.left -= 1
        if self.left <= 0:
            self.left, self.over = 0, "time"
            self.sounds.append("over")
            return
        if any(self.warned > mark * FPS >= self.left for mark in (30, 10)):
            self.sounds.append("low")
        self.warned = self.left
        self.safe = max(0, self.safe - 1)
        self.let_go = max(0, self.let_go - 1)
        self.move_hazards()
        if self.stun:
            self.stun -= 1
            held = pressed = 0
        before = self.x
        getattr(self, "on_" + self.state)(held, pressed)
        if self.state == "dead" or self.over:
            return
        if "door" in self.room and not self.tunnel:
            self.at_door(before, held)
        self.leave()
        self.touch()
        if self.nutz:
            self.nutz_runs()

    def on_ground(self, held, pressed):
        way = bool(held & RIGHT) - bool(held & LEFT)
        if way:
            self.face = way
            self.walk += 1
            if self.walk % 9 == 0:
                self.sounds.append("step")
        else:
            self.walk = 0
        self.vx = way * RUN
        if self.stun:
            self.vx = -1.6 if self.stun > 8 else 0
        self.x += self.vx
        ladder = self.room.get("ladder")
        if ladder and abs(self.x - ladder) < 10 and held & (UP if self.tunnel else DOWN):
            self.state, self.x, self.vx = "ladder", float(ladder), 0.0
            return
        if pressed & A:
            self.state, self.vy, self.fling = "air", LOW_JUMP if self.tunnel else JUMP, False
            self.sounds.append("jump")
        elif not self.tunnel and self.over_pit():
            under = self.under()
            if under is None:
                self.state, self.vy, self.fling = "air", 0.0, False
            elif under[0] == "gator":
                if self.jaws() == 2 and not self.safe:
                    self.die("gator")
            elif under[0] == "raft":
                self.x += self.raft(under[1]) - self.raft(under[1], self.t - 1)
            elif under[0] == "pad":
                self.pads[under[1]] += 2                    # one of them is taken off again below
                if self.pads[under[1]] >= PAD_TIME:
                    self.pads[under[1]] = -PAD_GONE
            elif under[0] == "stone" and not self.stones[under[1]]:
                self.stones[under[1]] = 1
                self.sounds.append("crack")

    def over_pit(self):
        pit = self.pit()
        return bool(pit) and pit[1] + 4 < self.x < pit[2] - 4

    def under(self):
        """(what, which) carries the hero over a pit, or None."""
        room, x = self.room, self.x
        for i, at in enumerate(room.get("gators", ())):
            if abs(x - at) < 19:
                return "gator", i
        for i in range(len(room.get("rafts", ()))):
            if abs(x - self.raft(i)) < 25:
                return "raft", i
        for i, at in enumerate(room.get("pads", ())):
            if abs(x - at) < 18 and self.pads[i] >= 0:
                return "pad", i
        for i, (at, _) in enumerate(room.get("steps", ())):
            if abs(x - at) < 19 and self.stone(i) < 2:
                return "step", i
        if self.stones:
            i = max(0, min(len(self.stones) - 1, int((x - room["pit"][1]) // STONE)))
            if self.stones[i] < STONE_TIME:
                return "stone", i
        return None

    def on_air(self, held, pressed):
        if self.bounced:
            held = 0                                        # thrown off the big gator: no steering
        way = bool(held & RIGHT) - bool(held & LEFT)
        if way:
            self.face = way
            if abs(self.vx) < RUN or self.vx * way < 0:
                self.vx = max(-RUN, min(RUN, self.vx + way * 0.8))
        elif not self.fling:
            self.vx -= max(-0.5, min(0.5, self.vx))
        if self.vy < -2.5 and not held & A and not self.fling:
            self.vy = -2.5                                  # a short tap is a short hop
        self.vy = min(8, self.vy + (LOW_FALL if self.tunnel else FALL))
        self.x += self.vx
        before, self.y = self.y, self.y + self.vy
        if self.tunnel:
            if self.y - TALL < CEIL + 1 and self.vy < 0:
                self.y, self.vy = float(CEIL + 1 + TALL), 0.0
            if self.y >= FLOOR:
                self.land(FLOOR)
            return
        if not self.let_go and "vine" in self.room and self.grab():
            return
        if self.y < GROUND:
            return
        if before <= GROUND + 1:                            # at ground height just now
            if not self.over_pit():
                self.land(GROUND)
                return
            under = self.under()
            if under:
                if under[0] == "gator" and self.jaws() == 2 and not self.safe:
                    self.die("gator")
                else:
                    self.land(GROUND)
                return
        pit = self.pit() if self.broken and "slabs" in self.room else self.room.get("pit", ("tar", 0, WIDE))
        self.x = max(pit[1] + 8, min(pit[2] - 8, self.x))   # the walls of the pit
        if pit[0] == "hole":
            if self.y > CEIL + TALL:
                self.tunnel = True
                self.sounds.append("drop")
                self.start = (self.x, True, self.face)
        elif self.y > GROUND + (44 if pit[0] == "spikes" else 10):
            self.die(pit[0])

    def land(self, y):
        self.y, self.vy, self.state, self.bounced = float(y), 0.0, "ground", False
        self.sounds.append("land")

    def grab(self):
        x0, y0, x1, y1, a, _ = self.vine()
        hx, hy = self.x + self.face * 4, self.y - TALL + 4
        along = (hx - x0) * math.sin(a) + (hy - y0) * math.cos(a)
        aside = abs((hx - x0) * math.cos(a) - (hy - y0) * math.sin(a))
        if aside > 10 or not 40 < along < VINE_LONG + 6:
            return False
        self.state, self.hold = "vine", min(along, VINE_LONG - 4)
        self.sounds.append("grab")
        self.on_vine(0, 0)
        return True

    def on_vine(self, held, pressed):
        x0, y0, _, _, a, turn = self.vine()
        self.hold = max(44, min(VINE_LONG - 4, self.hold + bool(held & DOWN) - bool(held & UP)))
        self.x = x0 + self.hold * math.sin(a)
        self.y = y0 + self.hold * math.cos(a) + TALL - 4
        if held & (LEFT | RIGHT):
            self.face = 1 if held & RIGHT else -1
        if pressed & A:
            self.state, self.fling, self.let_go = "air", True, 18
            self.vx = max(-4.5, min(4.5, turn * self.hold * 1.1 + self.face * 0.8))
            self.vy = -3.8
            self.sounds.append("jump")

    def on_ladder(self, held, _):
        way = bool(held & DOWN) - bool(held & UP)
        self.y += way * 2
        self.walk += abs(way)
        if way and self.walk % 7 == 0:
            self.sounds.append("rung")
        if self.y >= FLOOR or self.y <= GROUND:
            self.tunnel = self.y >= FLOOR
            self.y, self.state = float(FLOOR if self.tunnel else GROUND), "ground"
            self.start = (self.x, self.tunnel, self.face)
            self.safe = max(self.safe, 24)                  # time to look around
        else:
            self.tunnel = self.y > CEIL + TALL

    def leave(self):
        """Walking off the side of the screen."""
        if 3 < self.x < WIDE - 3:
            return
        way = 1 if self.x > 3 else -1
        to = self.screen + way * (3 if self.tunnel else 1)
        if not 0 <= to <= LAST:
            self.x = max(4.0, min(WIDE - 4.0, self.x))
            return
        self.x = 8.0 if way > 0 else WIDE - 8.0
        self.enter(to)

    def move_hazards(self):
        speed = self.room.get("logs", (0, 0))[1]
        self.logs = [x - speed if x > -12 else WIDE + 12.0 for x in self.logs]
        for spider, (a, b) in zip(self.spiders, self.room.get("spiders", ())):
            spider[0] += spider[1] * 0.8
            if not a < spider[0] < b:
                spider[0], spider[1] = max(a, min(b, spider[0])), -spider[1]
        self.pads = [n - 1 if n > 0 else n + 1 if n else 0 for n in self.pads]
        self.stones = [(n + 1) % STONE_GONE if n else 0 for n in self.stones]
        for i in range(len(self.room.get("darts", ()))):
            if not self.tunnel and (self.t - self.room["darts"][i][4]) % self.room["darts"][i][3] == 0 and self.t > 1:
                self.sounds.append("dart")
        if "boss" in self.room:
            self.move_boss()
        if "guard" in self.room:
            self.move_guard()
        if self.tunnel:
            return
        for i in range(len(self.room.get("vents", ()))):
            if self.vent(i) == 14:
                self.sounds.append("fire")
        for at in self.rocks():
            if self.rock(at) == ("break", 0):
                self.sounds.append("rock")

    def at_door(self, before, held):
        """The door is a wall until somebody is on the plate behind it."""
        door, plate = self.room["door"]
        if not self.door_shut():
            return
        if abs(self.x - door) < 16:
            self.x = door - 16.0 if before < door else door + 16.0
        if self.nutz and 0 < door - self.x < 70 and held & DOWN and not self.sent:
            self.sent = True
            self.sounds.append("nutz")
        if abs(self.x - plate) < 10 and self.state == "ground" or self.sent and abs(self.nutz_x - plate) < 4:
            self.open.add(self.screen)
            self.sent = False
            self.sounds.append("door")

    # ---- the stone guardian ------------------------------------------------------------------------------------
    def over_slab(self, slabs, wide):
        for at in slabs:
            if abs(self.boss_x - at) < wide:
                return at
        return None

    def bait(self):
        """Where the hero should stand, so that the guardian stops on the next cracked slab."""
        side = 1 if self.boss_x > self.x else -1
        ahead = [x for x in self.room["slabs"] if x not in self.broken and (self.boss_x - x) * side > -SLAB / 2]
        return min(ahead, key=lambda x: abs(x - self.boss_x)) - side * GUARD_NEAR if ahead else None

    def move_guard(self):
        """It walks up to the hero and pounds the floor. On a cracked slab it falls through."""
        self.waves = [[x + way * WAVE_SPEED, way] for x, way in self.waves if -10 < x < WIDE + 10]
        self.boss_t += 1
        do, t, hurt = self.boss_do, self.boss_t, BOSS_LIVES - self.boss_left
        if do == "walk":
            way = 1 if self.x > self.boss_x else -1
            self.boss_way = way
            hole = self.over_slab(self.broken, SLAB + 14)
            bait = self.bait()
            if hole is not None and ((hole - self.boss_x) * way < SLAB or (self.x - hole) * way > SLAB + 14 + GUARD_NEAR):
                self.boss_x += way * 4                      # leaps across without stopping
            elif hole is not None:                          # it would land on the hero: pounds on this side
                self.boss_next("raise")
            elif self.boss_left == 1 and bait is not None and (bait - self.x) * -way > 60:
                pass                                        # the last slab: waits until the hero can get there in time
            elif abs(self.x - self.boss_x) > GUARD_NEAR:
                self.boss_x += way * (1.7 + hurt * 0.3)
                if t % 16 == 0:
                    self.sounds.append("land")
            else:
                self.boss_next("raise")
        elif do == "raise" and t > GUARD_RAISE - hurt * 3:
            self.waves += [[self.boss_x - 18, -1], [self.boss_x + 18, 1]]
            self.sounds.append("pound")
            slab = self.over_slab([x for x in self.room["slabs"] if x not in self.broken], SLAB)
            if slab is None:
                self.missed += 1
                self.boss_next("stand")
            else:
                self.missed = 0
                self.broken.append(slab)
                self.boss_left -= 1
                self.boss_x = float(slab)
                self.score += 500
                self.popups.append((self.boss_x, GROUND - 70, "+500", 40))
                self.boss_next("fall")
                self.sounds.append("stomp" if self.boss_left else "gate")
        elif do == "stand" and t > 30:
            self.boss_next("leap" if self.missed > 1 else "walk")
        elif do == "leap" and t > 40:                       # tries again from the far side
            self.missed = 0
            self.far_side()
        elif do == "fall" and t > 70:
            self.far_side()
            if not self.boss_left:
                self.boss_next("gone")
        elif do == "drop" and t > GUARD_DROP:
            self.waves += [[self.boss_x - 18, -1], [self.boss_x + 18, 1]]
            self.sounds.append("pound")
            self.boss_next("stand")

    def far_side(self):
        self.boss_next("drop")
        self.boss_x = 430.0 if self.x < WIDE / 2 else 50.0
        self.boss_way = -1 if self.x < WIDE / 2 else 1

    def meet_guard(self, up):
        do = self.boss_do
        near = abs(self.x - self.boss_x) < GUARD_WIDE + 4
        if near and up < 44 and (do in ("walk", "raise", "stand") or do == "drop" and self.boss_t > GUARD_DROP - 6):
            return "guard"
        if up < 9 and any(abs(x - self.x) < 9 for x, _ in self.waves):
            return "wave"
        return None

    def move_boss(self):
        """It waits, shakes, runs to the other side and is dizzy there for a while."""
        self.boss_t += 1
        do, t, hurt = self.boss_do, self.boss_t, BOSS_LIVES - self.boss_left
        if do == "run":
            self.boss_x += self.boss_way * (3.6 + hurt * 0.5)
            if not 44 < self.boss_x < WIDE - 44:
                self.boss_x = max(44.0, min(WIDE - 44.0, self.boss_x))
                self.boss_next("daze")
                self.sounds.append("bump")
        elif do == "rest" and t > BOSS_REST:
            self.boss_next("warn")
            self.sounds.append("roar")
        elif do == "warn" and t > BOSS_WARN:
            self.boss_next("run")
        elif do == "daze" and t > BOSS_DAZE - hurt * 8:
            self.boss_way = -self.boss_way
            self.boss_next("rest")
        elif do == "beaten" and t > 50:
            self.boss_next("gone")

    def boss_next(self, do):
        self.boss_do, self.boss_t = do, 0

    def meet_boss(self, up):
        """True when it got the hero."""
        do = self.boss_do
        if do in ("beaten", "gone") or abs(self.x - self.boss_x) > BOSS_LONG + 5 or up > BOSS_TALL:
            return False
        if do in ("warn", "run"):
            if self.safe or up > BOSS_TALL - 5 or abs(self.x - self.boss_x) > BOSS_LONG:
                return False
            self.die("boss")
            return True
        side = 1 if self.boss_x < WIDE / 2 else -1          # towards the middle of the screen
        if do == "daze" and self.state == "air" and self.vy > 0 and up > 6:
            self.boss_left -= 1
            self.score += 500
            self.vx, self.vy, self.fling, self.safe = side * RUN, -6.0, True, 30
            self.bounced = True
            self.popups.append((self.x, self.y - 34, "+500", 40))
            if self.boss_left:
                self.boss_way = side
                self.boss_next("rest")
                self.sounds.append("stomp")
            else:
                self.boss_next("beaten")
                self.sounds.append("gate")
            return False
        self.x = self.boss_x + side * (BOSS_LONG + 6)       # as solid as a wall
        return False

    # ---- Nutz --------------------------------------------------------------------------------------------------
    def dangers(self):
        """(left, right) of what's in the way on the hero's floor."""
        if self.tunnel:
            return [(x - 12, x + 12) for x, _ in self.spiders]
        room = self.room
        out = [(room[k] - 12, room[k] + 12) for k in ("snake", "fire") if k in room]
        pit = self.pit() if "slabs" in room else room.get("pit")
        out += [(v[0] - 14, v[0] + 14) for v in room.get("vents", ())] + [(v[0] - 30, v[0] + 30) for v in room.get("blades", ()) if not pit]
        return sorted(out + ([(pit[1], pit[2])] if pit else []))

    def nutz_runs(self):
        """Nutz waits in front of the next danger, then crosses it first."""
        way, aim = self.face, self.x + self.face * 70
        for left, right in self.dangers()[::way]:
            near, far = (left, right) if way > 0 else (right, left)
            if (far - self.x) * way < 0:
                continue
            if (near - self.x) * way > 34:
                if (aim - near) * way > -16:
                    aim = near - way * 16
            else:
                aim = far + way * 22
            break
        if "boss" in self.room and self.boss_left:
            aim = self.x + (30 if self.x > self.boss_x else -30)     # behind the hero
        if "guard" in self.room and self.boss_left and self.boss_do != "gone":
            aim = self.bait() or self.x
        if self.door_shut() and not self.tunnel:
            door, plate = self.room["door"]
            aim = plate if self.sent or self.x > door else min(aim, door - 22)
        aim = max(12, min(WIDE - 12, aim))
        self.nutz_x += max(-5, min(5, aim - self.nutz_x))

    def nutz_says(self):
        """"!" when something is about to happen, "NOW" when the big gator is dizzy."""
        room = self.room
        if self.tunnel:
            return ""
        if "boss" in room:
            return {"warn": "!", "run": "!", "daze": "NOW!"}.get(self.boss_do, "")
        if "guard" in room:
            return {"raise": "!", "drop": "!", "walk": "HERE" if self.bait() else ""}.get(self.boss_do, "")
        if self.door_shut() and self.x < room["door"][0]:
            return "" if self.sent else "PRESS DOWN" if room["door"][0] - self.x < 70 else ""
        for i, (x, _, _) in enumerate(room.get("vents", ())):
            if self.vent(i) is not None and abs(x - self.x) < 110:
                return "!"
        for at in self.rocks():
            if abs(at[0] - self.x) < 45 and (self.rock(at) or " ")[0] in ("shadow", "fall"):
                return "!"
        for i, (x, _) in enumerate(room.get("fish", ())):
            if self.fish(i) is not None and abs(x - self.x) < 130:
                return "!"
        for i in range(len(room.get("darts", ()))):
            x = self.dart(i)
            if x == 0 or x and (self.x - x) * room["darts"][i][1] > 0:
                return "!"
        return ""

    def touch(self):
        room, up = self.room, GROUND - self.y
        if not self.tunnel and self.state != "ladder":
            for i, (x, high) in enumerate(room.get("coins", ())):
                if abs(x - self.x) < 13 and -6 < high - up < TALL + 4 and (self.screen, i) not in self.taken:
                    self.taken.add((self.screen, i))
                    self.score += COIN
                    self.sounds.append("coin")
            if room.get("life") and abs(room["life"] - self.x) < 14 and up < 14 and (self.screen, "life") not in self.taken:
                self.taken.add((self.screen, "life"))
                self.lives += 1
                self.sounds.append("life")
                self.popups.append((self.x, self.y - 34, "+1 LIFE", 40))
        loot = self.loot_here()
        if loot:
            what, x, where = loot
            here = up < 16 if where == "top" else self.tunnel and self.y > FLOOR - 16
            if (where == "tunnel") == self.tunnel and here and abs(x - self.x) < 15:
                self.loot.append(what)
                self.score += self.value[what]
                self.sounds.append("gate" if self.gate_open() else "loot")
                if self.level == 2 and self.gate_open():    # now run
                    self.quake = True
                    self.left = min(self.left, (18 + 7 * (LAST - self.screen)) * FPS)
                    self.sounds = ["quake"]
                self.popups.append((self.x, self.y - 34, "+%d" % self.value[what], 40))
        if "gate" in room and self.gate_open() and not self.tunnel and abs(room["gate"] - self.x) < 8 and self.state == "ground":
            self.score += self.left // FPS * 20 + self.lives * 1000
            self.over = "won"
            self.sounds.append("win")
            return
        if "cage" in room and not self.nutz and abs(room["cage"] - self.x) < 18 and up < 30:
            self.nutz, self.nutz_x = True, float(room["cage"])
            self.score += 1000
            self.sounds.append("nutz")
            self.popups.append((self.x, self.y - 44, "NUTZ IS FREE!", 60))
        if "boss" in room and self.meet_boss(up):
            return
        for x in room.get("torches", ()):
            if not self.tunnel and abs(x - self.x) < 14 and (self.screen, x) not in self.lit:
                self.lit.add((self.screen, x))
                self.sounds.append("fire")
        if self.safe or self.state == "ladder":
            return
        if "guard" in room:
            why = self.meet_guard(up)
            if why:
                self.die(why)
                return
        if self.tunnel:
            for x, _ in self.spiders:
                if abs(x - self.x) < 11 and self.y > FLOOR - 8:
                    self.die("spider")
                    return
            return
        for kind, wide, high in (("snake", 11, 12), ("fire", 11, 13)):
            if kind in room and abs(room[kind] - self.x) < wide and up < high:
                self.die(kind)
                return
        for i, (x, _, _) in enumerate(room.get("vents", ())):
            if abs(x - self.x) < 12 and up < (self.vent(i) or 0):
                self.die("vent")
                return
        for at in self.rocks():
            rock = self.rock(at)
            if rock and rock[0] == "fall" and abs(at[0] - self.x) < 14 and up - 8 < rock[1] < up + TALL:
                self.die("rock")
                return
        for i in range(len(room.get("blades", ()))):
            x, y = self.blade(i)
            if abs(x - self.x) < 14 and self.y - TALL - 9 < y < self.y + 6:
                self.die("blade")
                return
        for i, (x, _) in enumerate(room.get("fish", ())):
            fish = self.fish(i)
            if fish and abs(x - self.x) < 11 and up - 5 < fish[0] < up + TALL + 3:
                self.die("fish")
                return
        for i, (_, _, high, _, _) in enumerate(room.get("darts", ())):
            x = self.dart(i)
            if x and abs(x - self.x) < 10 and up - 2 < high < up + TALL:
                self.die("dart")
                return
        for x in self.logs:
            if abs(x - self.x) < 12 and up < 11 and self.state != "vine":
                self.state, self.y, self.vy, self.face = "ground", float(GROUND), 0.0, 1 if x >= self.x else -1
                self.stun, self.safe = LOG_STUN, 50
                self.vx = 0.0
                self.left = max(1, self.left - LOG_COST * FPS)
                self.sounds.append("log")
                self.popups.append((self.x, self.y - 34, "-%d SEC" % LOG_COST, 40))
                return

    def die(self, why):
        self.deaths[why] = self.deaths.get(why, 0) + 1
        self.state, self.gone, self.why = "dead", 0, why
        self.sounds.append("splash" if why in WET else "die")

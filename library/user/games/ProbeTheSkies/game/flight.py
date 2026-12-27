"""The rules of a mission, without any drawing. Meters and radians, 30 steps a second.

x is east, z is north, y is up. A heading of 0 looks north and grows to the right.
Your airfield is at 0, 0 and its strip runs from south to north.
"""
import math
import random

UP, DOWN, LEFT, RIGHT, A, B = 1, 2, 4, 8, 16, 32
FPS = 30
TAU = 2 * math.pi
TURN = 0.022                                # most heading change per step
BANK, CLIMB = 0.72, 0.42                    # most roll and pitch
HIGH = 420.0                                # the plane climbs no further
FAST, SLOW = 1.6, 1.35                      # meters per step: your plane, a scout
RANGE = 200.0                               # how far the guns reach
AIM = 0.16                                  # how near the sight the aiming help begins
HULL, LIVES = 8, 3                          # hits your plane can take, and planes you have
SCOUT, BALLOON = 4, 5                       # hits they can take
STRIP, SIDE = 260.0, 17.0                   # half the length and half the width of the landing strip
START = (0.0, 110.0, -330.0)

ROAD_X, RAIL_X, BRIDGE = -150.0, 330.0, 745.0      # mission 2: the road and the rails run from north to south, the river crosses at BRIDGE
TRAIN, TRUCK = 0.25, 0.06                   # meters per step
SHIP = (1400.0, 190.0, 2200.0)              # mission 3: where the airship starts. It flies straight at your airfield
DRIFT, REACHED = 0.17, 400.0                # its meters per step, and how near it may come
LONG, ROUND = 65.0, 13.0                    # half its length, and the radius of its gas bag
PODS = ((-24, -6, 18), (24, -6, 18), (-24, -6, -28), (24, -6, -28))      # its engines: right, up, ahead of its middle
POD, TWIN = 3, 10                           # hits an engine and Evil Twin can take

# balloons as (x, height, z); how the scouts arrive, how many fly at once and how long until the next one;
# convoy as (kind, x, z, has a gun). The engine has armor as long as it pulls a wagon.
MISSIONS = (
    dict(balloons=((-380, 95, 900), (260, 120, 1350), (620, 90, 800)),
         scouts=("ahead", "ahead", "meet", "ahead", "meet", "meet"), together=2, pause=330, convoy=(), nutz=False),
    dict(balloons=(), scouts=("ahead", "meet", "ahead"), together=1, pause=600, nutz=True,
         convoy=tuple(("truck", ROAD_X, 800 + i * 130, i in (1, 4)) for i in range(6))
         + (("engine", RAIL_X, 2500, False),) + tuple(("wagon", RAIL_X, 2519 + i * 18, i == 3) for i in range(4))),
    dict(balloons=(), scouts=("ahead", "meet"), together=1, pause=900, first=900, nutz=True, convoy=(), ship=True),
)
POINTS = {"scout": 500, "balloon": 300, "truck": 250, "wagon": 250, "engine": 1000, "pod": 300, "airship": 2000, "twin": 2500, "land": 1000, "life": 500, "hull": 100}
TOUGH = {"truck": 3, "wagon": 3, "engine": 5}       # hits they can take
FLAK = 430.0                                # how far the guns on the ground reach
RELOAD = 900                                # steps Nutz needs before he can help again


def turn_to(a, b):
    """The shortest way from heading a to heading b."""
    return (b - a + math.pi) % TAU - math.pi


def glide(far):
    """How high to fly when the strip's touchdown point is this far away."""
    return 3 + far * 0.11 if far > 0 else -4.0


class Plane:
    agile = 1.0                             # how fast it turns, against your plane

    def __init__(self, x, y, z, heading, speed):
        self.x, self.y, self.z = float(x), float(y), float(z)
        self.heading, self.pitch, self.roll, self.speed = heading, 0.0, 0.0, speed

    def fly(self, bank, climb, cruise):
        """bank and climb from -1 to 1: where the stick is."""
        self.roll += (bank * BANK - self.roll) * 0.09
        self.pitch += (climb * CLIMB - self.pitch) * 0.07
        self.heading = (self.heading + self.roll / BANK * TURN * self.agile) % TAU
        self.speed += (cruise - math.sin(self.pitch) * 0.9 - self.speed) * 0.03     # slower uphill, faster in a dive
        flat = math.cos(self.pitch) * self.speed
        self.x += math.sin(self.heading) * flat
        self.z += math.cos(self.heading) * flat
        self.y += math.sin(self.pitch) * self.speed

    def seen(self, p):
        """Where something is from this plane's seat: (right, up, ahead) in meters."""
        dx, dy, dz = p.x - self.x, p.y - self.y, p.z - self.z
        s, c = math.sin(self.heading), math.cos(self.heading)
        x, z = dx * c - dz * s, dx * s + dz * c
        s, c = math.sin(self.pitch), math.cos(self.pitch)
        y, z = dy * c - z * s, z * c + dy * s
        s, c = math.sin(self.roll), math.cos(self.roll)
        return x * c - y * s, y * c + x * s, z

    def place(self, ahead, right=0.0, up=0.0):
        """A point beside this plane, on the level."""
        s, c = math.sin(self.heading), math.cos(self.heading)
        return self.x + s * ahead + c * right, self.y + up, self.z + c * ahead - s * right

    def far(self, p):
        return math.sqrt((p.x - self.x) ** 2 + (p.y - self.y) ** 2 + (p.z - self.z) ** 2)


class Scout(Plane):
    """Evil Twin's pilots.

    weave   flies in front of you and swerves
    meet    comes straight at you and fires on the way in
    hunt    tries to get behind you
    burst   is behind you and fires
    pass    rushes past you after the attack, back to weaving
    fall    is going down
    """
    kind, wide, tall, cruise = "scout", 6.0, 4.0, SLOW

    def __init__(self, *where):
        Plane.__init__(self, *where)
        self.left, self.do, self.t = SCOUT, "weave", 0
        self.bank = self.climb = 0.0
        self.plan = 60                      # steps until the next idea
        self.patience = 260                 # steps until it attacks
        self.sure = 0                       # steps it has had you in its sights
        self.fired = 0                      # steps the flash of a shot stays visible

    def go(self, do):
        self.do, self.t, self.sure = do, 0, 0

    def steer(self, x, y, z, cruise):
        way = turn_to(self.heading, math.atan2(x - self.x, z - self.z))
        up = math.atan2(y - self.y, max(1.0, math.hypot(x - self.x, z - self.z)))
        self.fly(max(-0.95, min(0.95, way * 3)), max(-1, min(1, up * 3)), cruise)


class Twin(Scout):
    """Evil Twin himself, in a triplane: faster, turns tighter and takes more hits."""
    kind, wide, tall, cruise, agile = "twin", 7.0, 5.0, SLOW * 1.12, 1.3


class Pod:
    """One engine of the airship."""
    kind, wide, tall = "pod", 5.5, 5.0

    def __init__(self, right, up, ahead):
        self.at, self.left, self.x, self.y, self.z = (right, up, ahead), POD, 0.0, 0.0, 0.0


class Airship:
    kind = "airship"

    def __init__(self):
        self.x, self.y, self.z = SHIP
        self.heading = math.atan2(-self.x, -self.z)
        self.pods = [Pod(*p) for p in PODS]
        self.state, self.t, self.fired = "fly", 0, 0       # fly or burn
        self.place()

    def place(self):
        for p in self.pods:
            p.x, p.y, p.z = self.point(*p.at)

    def point(self, right, up, ahead):
        s, c = math.sin(self.heading), math.cos(self.heading)
        return self.x + c * right + s * ahead, self.y + up, self.z - s * right + c * ahead

    def local(self, p):
        """Where p is from the airship: (right, up, ahead)."""
        dx, dy, dz = p.x - self.x, p.y - self.y, p.z - self.z
        s, c = math.sin(self.heading), math.cos(self.heading)
        return dx * c - dz * s, dy, dx * s + dz * c

    def home(self):
        return math.hypot(self.x, self.z)


class Balloon:
    kind, wide, tall = "balloon", 9.0, 9.0

    def __init__(self, x, y, z):
        self.x, self.y, self.z, self.left = float(x), float(y), float(z), BALLOON


class Ground:
    """Something of the convoy: a truck, the engine of the train or one of its wagons."""

    def __init__(self, kind, x, z, gun):
        self.kind, self.x, self.y, self.z, self.gun = kind, float(x), 3.0, float(z), gun
        self.left = TOUGH[kind]
        self.wide, self.tall = 7.0, 6.0


class Flight:
    def __init__(self, seed=None, mission=0):
        self.mission, self.plan = mission, MISSIONS[mission]
        self.rnd = random.Random(seed)
        self.t = self.score = self.shots = self.hits = self.downed = 0
        self.lives, self.over = LIVES, ""   # over: "won" or "lost"
        self.balloons = [Balloon(*b) for b in self.plan["balloons"]]
        self.coming = list(self.plan["scouts"])                   # scouts that are still to come
        self.convoy = [Ground(*c) for c in self.plan["convoy"]]
        self.driven = 0.0                   # how far the trucks have come
        self.away = False                   # the train crossed the bridge
        self.passed = []                    # the part of the train that got away
        self.wrecks = []                    # (x, z) of what burned out on the ground
        self.nutz, self.reload, self.nutz_aim = self.plan["nutz"], 0, 0
        self.ship = Airship() if self.plan.get("ship") else None
        self.twin_sent, self.twin_left = False, TWIN
        self.chutes = []                    # [x, y, z]: Evil Twin on his way down
        self.why = ""                       # why a mission was lost, if not by losing every plane
        self.puffs = []                     # [x, y, z, age, kind]: smoke and fire
        self.sounds = []
        self.note, self.note_for = "", 0    # a short message, and how many steps it stays
        self.deaths = {}                    # what caused them, for tuning
        self.new_plane()

    def new_plane(self):
        self.me = Plane(*START, 0.0, FAST)
        self.hull, self.state, self.since = HULL, "fly", 0      # fly, fall, down, landed
        self.gun = self.flash = self.hurt = 0
        self.safe = 90                      # steps in which nothing can hurt
        self.scouts = []
        self.wait = self.plan.get("first", 150)     # steps until the next scout
        self.lock = 0                       # how well the guns on the ground have your course
        self.low = self.turn_in = False

    def say(self, text):
        self.note, self.note_for = text, 70

    def all_clear(self):
        return not (self.coming or self.scouts or self.balloons or self.convoy or self.ship or self.plan.get("ship") and not self.twin_sent)

    def armored(self, p):
        return p.kind == "engine" and any(c.kind == "wagon" for c in self.convoy)

    def targets(self):
        """Everything that can be shot at."""
        return [s for s in self.scouts if s.do != "fall"] + self.balloons + [c for c in self.convoy if not self.armored(c)] + self.pods()

    def pods(self):
        """The engines of the airship that still run."""
        ship = self.ship
        return [p for p in ship.pods if p.left > 0] if ship and ship.state == "fly" else []

    def convoy_left(self):
        """How many trucks, and how many pieces of the train."""
        trucks = sum(c.kind == "truck" for c in self.convoy)
        return trucks, len(self.convoy) - trucks

    def scouts_left(self):
        return len(self.coming) + sum(s.do != "fall" for s in self.scouts)

    # ---- one step ------------------------------------------------------------------------------------------
    def step(self, held):
        self.sounds = []
        self.t += 1
        self.since += 1
        for name in ("gun", "flash", "hurt", "safe", "note_for"):
            setattr(self, name, max(0, getattr(self, name) - 1))
        if self.state == "fly":
            self.fly_me(held)
        elif self.state == "fall":
            self.fall_me()
        elif self.state == "landed":
            me = self.me
            me.roll *= 0.8
            me.pitch *= 0.8
            me.y = max(2.0, me.y - 0.1)
            me.speed *= 0.965
            me.x += math.sin(me.heading) * me.speed
            me.z += math.cos(me.heading) * me.speed
            if self.since == 100:
                self.score += POINTS["land"] + self.lives * POINTS["life"] + self.hull * POINTS["hull"]
                self.over = "won"
        elif self.since > 60:                               # the wreck has burned long enough
            if self.lives:
                for s in self.scouts:                       # the ones that were still flying come again
                    if s.do != "fall":
                        self.coming.insert(0, "twin" if s.kind == "twin" else "ahead")
                        if s.kind == "twin":
                            self.twin_left = s.left
                self.new_plane()
            else:
                self.over = "lost"
        self.arrive()
        for s in self.scouts:
            self.move_scout(s)
        if self.convoy or self.passed:
            self.move_convoy()
        if self.ship:
            self.move_ship()
        if self.plan.get("ship"):
            self.chutes = [[x + 0.1, y - 0.3, z] for x, y, z in self.chutes if y > 1]
            if not (self.ship or self.twin_sent or self.coming or self.scouts) and self.state == "fly":
                self.twin_sent, self.wait = True, 150
                self.coming.append("twin")
        if self.nutz:
            self.guard()
        self.scouts = [s for s in self.scouts if s.y > 0]
        if self.state == "fly" and self.all_clear() and self.note != "ALL CLEAR" and not self.puffs:
            self.say("ALL CLEAR")
            self.sounds.append("clear")
        self.puffs = [[x, y + 0.12, z, age + 1, kind] for x, y, z, age, kind in self.puffs if age < 45]
        return self.sounds

    # ---- your plane ----------------------------------------------------------------------------------------
    def fly_me(self, held):
        me = self.me
        bank = bool(held & RIGHT) - bool(held & LEFT)
        climb = bool(held & UP) - bool(held & DOWN)
        if me.y > HIGH:
            climb = min(climb, -0.3)
        cruise = FAST
        if self.convoy and me.y < 26 and not held & DOWN:   # low over the convoy: it levels out sooner
            climb = max(climb, 0.5)
        for p in self.targets():
            x, y, z = me.seen(p)
            if p.kind in ("scout", "twin") and p.do != "meet" and z > abs(x) + abs(y):      # close behind a scout: don't rush past it
                cruise = min(cruise, max(1.2, SLOW + (z - 70) / 300))
            if (75 if p.kind in TOUGH else 20) < z < RANGE * 1.4 and abs(x) < z * AIM and abs(y) < z * AIM:
                me.heading = (me.heading + x / z * 0.07) % TAU      # a little help with aiming
                me.pitch += y / z * 0.07
                break
        side, far = self.approach()
        if side:                                            # on the way in to the strip: the plane helps
            cruise = 1.15
            if not bank:
                want = math.atan2(-me.x, -side * 160.0)
                bank = max(-0.8, min(0.8, turn_to(me.heading, want) * 2.5))
            if not climb:
                climb = max(-0.95 if far > 120 else -0.45, min(0.7, math.atan2(glide(far - 50) - me.y, 50.0) / CLIMB))
        me.fly(bank, climb, cruise)
        self.low = me.y < 42 and me.pitch < -0.03 and not side
        if self.low and self.t % 24 == 0:
            self.sounds.append("low")
        if held & A and not self.gun:
            self.shoot()
        if self.hull <= 3 and self.t % 5 == 0:
            self.puffs.append([*me.place(14, self.rnd.uniform(-4, 4), -3), 12, "smoke"])
        for p in self.scouts + self.balloons:
            if not self.safe and me.far(p) < (5 if p.kind == "scout" else 10) and getattr(p, "do", "") != "fall":
                self.strike(p, 99)
                self.harm(3, "ram")
        ship = self.ship
        if ship and not self.safe:
            right, up, ahead = ship.local(me)
            side = math.hypot(right, up)
            if (ahead / LONG) ** 2 + side * side / ROUND ** 2 < 1:          # into the gas bag: it hurts, and throws you off
                self.harm(2, "ram")
                out = (ROUND * math.sqrt(max(0.0, 1 - (ahead / LONG) ** 2)) + 10) / max(1.0, side)
                me.x, me.y, me.z = ship.point(right * out, up * out, ahead)
                me.y = max(5.0, me.y)
                self.safe = 30                              # one bump counts once
            for p in self.pods():
                if me.far(p) < 5:
                    self.strike(p, 99)
                    self.harm(3, "ram")
        if me.y < 2.5 and self.state == "fly":
            self.touch()

    def approach(self):
        """(1 or -1 for the side you come from, meters to go) when lined up with the strip, else (0, 0)."""
        me = self.me
        if self.state != "fly" or not self.all_clear():
            return 0, 0
        side = 1 if math.cos(me.heading) < 0 else -1        # flying south means coming from the north
        far = me.z * side - STRIP + 60
        if -STRIP < far < 1000 and abs(me.x) < 40 + max(0, far) * 0.35 and me.y < glide(far) + 100 and abs(math.sin(me.heading)) < 0.75:
            return side, far
        return 0, 0

    def touch(self):
        """The wheels, or worse, meet the ground."""
        me = self.me
        gentle = me.pitch > -0.22 and abs(me.roll) < 0.4
        strip = abs(me.x) < SIDE + 6 and abs(me.z) < STRIP
        if gentle and strip and self.all_clear():
            self.state, self.since = "landed", 0
            self.sounds.append("land")
            self.say("WELCOME HOME")
        elif gentle:                                        # a bounce: the plane doesn't like it, but flies on
            me.y, me.pitch = 3.0, 0.25
            self.harm(1, "ground")
        else:
            self.harm(99, "ground")

    def harm(self, hits, why):
        if self.safe and why != "ground" or self.state != "fly":
            return
        self.hull = max(0, self.hull - hits)
        self.hurt = 8
        self.sounds.append("hurt")
        if not self.hull:
            self.deaths[why] = self.deaths.get(why, 0) + 1
            self.lives -= 1
            self.state, self.since = "fall", 0
            self.sounds.append("down")

    def fall_me(self):
        me = self.me
        me.roll += (0.6 * math.sin(self.since / 9) - me.roll) * 0.2
        me.pitch += (-0.42 - me.pitch) * 0.06
        me.heading = (me.heading + 0.03) % TAU
        me.x += math.sin(me.heading) * 1.2
        me.z += math.cos(me.heading) * 1.2
        me.y -= min(2.6, 0.5 + self.since * 0.03)
        if self.t % 2:
            self.puffs.append([*me.place(8, self.rnd.uniform(-4, 4), -1), 10, "smoke"])
        if me.y < 3:
            me.y, me.pitch, me.roll = 3.0, 0.0, 0.2
            self.state, self.since = "down", 0
            self.sounds.append("boom")
            for i in range(8):
                self.puffs.append([*me.place(22 + i % 3 * 6, i * 4 - 14, i % 4 * 3), i, "fire"])

    def target(self):
        """What a shot would hit right now."""
        for p in self.targets():
            x, y, z = self.me.seen(p)
            if 5 < z < RANGE and abs(x) < p.wide + z * 0.025 and abs(y) < p.tall + z * 0.025:
                return p
        return None

    def shoot(self):
        self.gun, self.flash = 5, 2
        self.shots += 1
        self.sounds.append("gun")
        p = self.target()
        if p:
            self.hits += 1
            self.sounds.append("hit")
            self.strike(p, 1)

    def strike(self, p, hits):
        p.left -= hits
        self.puffs.append([p.x, p.y, p.z, 24, "fire"])
        if p.kind in ("scout", "twin"):
            p.plan = min(p.plan, 8)                         # it turns away when it's hit
        if p.left > 0:
            return
        self.score += POINTS[p.kind]
        if p.kind == "twin":
            p.go("fall")
            self.chutes.append([p.x, p.y + 4, p.z])
            self.say("EVIL TWIN BAILS OUT!")
            self.sounds.append("down")
        elif p.kind == "pod":
            self.sounds.append("pop")
            for i in range(4):
                self.puffs.append([p.x, p.y + i * 2, p.z, i * 3, "fire"])
            if self.pods():
                self.say("ENGINE DOWN")
            else:
                self.ship.state, self.ship.t = "burn", 0
                self.score += POINTS["airship"]
                self.say("THE AIRSHIP IS BURNING!")
                self.sounds.append("boom")
        elif p.kind == "scout":
            p.go("fall")
            self.downed += 1
            self.say("SCOUT DOWN")
            self.sounds.append("down")
        elif p.kind != "balloon":
            self.convoy.remove(p)
            self.wrecks.append((p.x, p.z))
            self.say({"truck": "TRUCK DESTROYED", "wagon": "WAGON DESTROYED", "engine": "TRAIN STOPPED!"}[p.kind])
            self.sounds.append("pop" if p.kind != "engine" else "boom")
            for i in range(12 if p.kind == "engine" else 6):
                self.puffs.append([p.x + i % 3 * 5 - 5, 3 + i // 3 * 4, p.z + i % 2 * 5, i * 2, "fire"])
        else:
            self.balloons.remove(p)
            self.say("BALLOON DOWN")
            self.sounds.append("pop")
            for i in range(9):
                self.puffs.append([p.x + i % 3 * 7 - 7, p.y + i // 3 * 6 - 6, p.z, i * 2, "fire"])

    # ---- the scouts ----------------------------------------------------------------------------------------
    def arrive(self):
        self.wait = max(0, self.wait - 1)
        if self.wait or self.state != "fly" or not self.coming or len(self.scouts) >= self.plan["together"]:
            return
        me, how = self.me, self.coming.pop(0)
        x, y, z = me.place(650 if how != "ahead" else 420, self.rnd.uniform(-130, 130), 10)
        s = (Twin if how == "twin" else Scout)(x, max(80.0, min(240.0, y)), z, me.heading + (0.0 if how == "ahead" else math.pi), SLOW)
        if how != "ahead":
            s.go("meet")
        if how == "twin":
            s.left = self.twin_left
            self.say("EVIL TWIN IS HERE!")
            self.sounds.append("twin")
        s.patience = self.rnd.randint(240, 380) if how != "twin" else self.rnd.randint(150, 230)
        self.scouts.append(s)
        self.wait = self.plan["pause"]

    def behind(self):
        """The scout that is behind you and dangerous."""
        for s in self.scouts:
            if s.do in ("hunt", "burst") and self.me.seen(s)[2] < 0 and self.me.far(s) < 190:
                return s
        return None

    def move_scout(self, s):
        me = self.me
        s.t += 1
        s.fired = max(0, s.fired - 1)
        far = s.far(me)
        if s.do == "fall":
            s.roll += 0.16
            s.pitch = max(-1.1, s.pitch - 0.03)
            s.x += math.sin(s.heading)
            s.z += math.cos(s.heading)
            s.y -= min(3.0, 0.4 + s.t * 0.03)
            if self.t % 3 == 0:
                self.puffs.append([s.x, s.y, s.z, 0, "smoke"])
            if s.y <= 0:
                self.sounds.append("boom")
                for i in range(6):
                    self.puffs.append([s.x + i * 3 - 8, 3 + i % 3 * 4, s.z, i * 2, "fire"])
            return
        if s.left <= 2 and self.t % 7 == 0:
            self.puffs.append([s.x, s.y, s.z, 0, "smoke"])
        if self.state != "fly" and s.do != "weave":
            s.go("weave")
        if s.do == "weave":
            self.weave(s, far)
        elif s.do == "meet":                                # nose to nose
            s.steer(me.x, me.y + (26 if far < 220 else 0), me.z, s.cruise)      # passes over your head
            if far < 260 and s.t % 8 == 0 and s.seen(me)[2] > 60:
                self.enemy_shot(s, 0.18)
            if s.seen(me)[2] < 0 or s.t > 600:
                s.go("pass")
        elif s.do == "pass":
            x, y, z = me.place(190, 26 if s.seen(me)[0] < 0 else -26, 12)
            s.steer(x, max(60.0, y), z, 2.25)
            if me.seen(s)[2] > 125 or s.t > 420:
                s.go("weave")
                s.patience = self.rnd.randint(240, 380) if s.kind == "scout" else self.rnd.randint(150, 230)
        else:                                               # hunt and burst
            x, y, z = me.place(-85)
            s.steer(x if far > 130 else me.x, max(30.0, me.y + (6 if far > 130 else 0)), z if far > 130 else me.z,
                    2.3 if far > 200 else max(1.3, min(2.1, FAST + (far - 85) / 120)))
            x, y, z = s.seen(me)
            on = 0 < z < 170 and abs(x) < 8 + z * 0.22 and abs(y) < 10 + z * 0.22
            if s.do == "hunt":
                s.sure = s.sure + 1 if on else max(0, s.sure - 1)
                if s.sure > 20:
                    s.go("burst")
                    self.sounds.append("whizz")
            else:
                if on and s.t % 9 == 0:
                    self.enemy_shot(s, 0.5 if abs(me.roll) < BANK * 0.6 else 0.12)      # a hard turn throws off its aim
                if s.t > 100:
                    s.go("pass")
            if s.do == "hunt" and s.t > 360:                # you shook it off
                s.go("pass")
        if far < 16 and s.do != "meet":                     # too close: it dips out of the way
            s.y -= 1.2
        s.y = max(12.0, s.y)

    def weave(self, s, far):
        me = self.me
        s.plan -= 1
        s.patience -= 1
        if s.plan < 1:                                      # a new idea: straight on, or a turn and a climb
            s.plan = self.rnd.randint(50, 110)
            s.bank = self.rnd.choice((0, 0, -0.4, 0.4, -0.75, 0.75))
            s.climb = self.rnd.uniform(-0.45, 0.45)
        if far > 420:                                       # too far away: comes back in front of you
            x, y, z = me.place(200)
            s.steer(x, max(70.0, min(260.0, y)), z, 1.7)
        else:
            s.fly(s.bank, 0.5 if s.y < 65 else -0.4 if s.y > 280 else s.climb, s.cruise)
        busy = any(o.do in ("hunt", "burst", "meet") for o in self.scouts)
        if s.patience < 1 and not busy and not self.safe and self.state == "fly":       # only one attacks at a time
            s.go("hunt")

    def enemy_shot(self, s, chance):
        s.fired = 4
        self.sounds.append("shot")
        if self.rnd.random() < chance:
            self.harm(1, s.do)

    # ---- the convoy and Nutz -------------------------------------------------------------------------------
    def move_convoy(self):
        me, train = self.me, [c for c in self.convoy if c.kind != "truck"]
        for c in train + self.passed:
            c.z -= TRAIN
        if train and train[0].kind == "engine" and train[0].z < BRIDGE + 20:
            self.passed, self.convoy = train, [c for c in self.convoy if c.kind == "truck"]
            self.away = True
            self.say("THE TRAIN GOT AWAY")
            self.sounds.append("over")
        self.passed = [c for c in self.passed if c.z > -1200]
        if train and train[0].kind == "engine" and BRIDGE + 320 - TRAIN <= train[0].z < BRIDGE + 320:
            self.say("TRAIN NEAR THE BRIDGE!")
        if self.driven < 450:
            self.driven += TRUCK
            for c in self.convoy:
                if c.kind == "truck":
                    c.z -= TRUCK
        for c in train + self.passed:
            if c.kind == "engine" and self.t % 12 == 0 and not self.all_clear():
                self.puffs.append([c.x, 9, c.z - 4, 4, "smoke"])
        near = any(c.gun and me.far(c) < FLAK for c in self.convoy)
        if not near or self.state != "fly" or self.safe:
            self.lock = max(0, self.lock - 2)
            return
        self.lock = max(0, self.lock + (1 if abs(me.roll) < 0.3 else -3))      # flying straight helps them
        hit = self.lock > 85
        if hit or self.lock > 12 and self.t % 20 == 0:      # every burst is closer than the last one
            off = 4 if hit else 12 + (85 - self.lock) * 0.4
            a = self.rnd.uniform(0, TAU)
            self.puffs.append([*me.place(62, math.cos(a) * off, math.sin(a) * off * 0.6), 0, "flak"])
            self.sounds.append("flak")
        if hit:
            self.lock = 10
            self.harm(1, "flak")

    # ---- the airship --------------------------------------------------------------------------------------
    def move_ship(self):
        ship, me = self.ship, self.me
        ship.t += 1
        ship.fired = max(0, ship.fired - 1)
        if ship.state == "burn":                            # it sinks, burning, and breaks up on the ground
            ship.y -= 0.12 + ship.t * 0.003
            if self.t % 3 == 0:
                self.puffs.append([*ship.point(self.rnd.uniform(-8, 8), 10, self.rnd.uniform(-LONG, LONG) * 0.8), 0, "fire"])
            if ship.y < 14:
                self.sounds.append("boom")
                self.wrecks += [ship.point(0, 0, a)[::2] for a in (-40, 0, 40)]
                self.ship = None
            ship.place()
            return
        s, c = math.sin(ship.heading), math.cos(ship.heading)
        ship.x += s * DRIFT
        ship.z += c * DRIFT
        ship.place()
        for p in ship.pods:
            if p.left <= 0 and self.t % 8 == 0:
                self.puffs.append([p.x, p.y, p.z, 2, "smoke"])
        home = ship.home()
        if REACHED + 600 - DRIFT < home <= REACHED + 600:
            self.say("THE AIRSHIP IS NEAR YOUR AIRFIELD!")
        if home < REACHED and self.state == "fly" and not self.over:
            self.over, self.why = "lost", "ship"
            return
        right, up, ahead = ship.local(me)                   # its gunners hang below and fire to the sides
        side = math.hypot(right, up)
        if self.state == "fly" and side < 200 and abs(ahead) < side * 0.8 and up < 18 and self.t % 12 == 0:
            ship.fired = 4
            self.sounds.append("shot")
            if self.rnd.random() < 0.1 and not self.safe:
                self.harm(1, "gunners")

    def lead(self, pod):
        """A point behind an engine, from where its gunners can't reach you."""
        right, up, ahead = self.ship.local(self.me)
        far = -150 if ahead < 0 else 150
        return Plane(*self.ship.point(pod.at[0], pod.at[1] + 4, pod.at[2] + far), 0, 0)

    def guard(self):
        """Nutz sits behind you and fires at whoever is on your tail, then has to reload."""
        self.reload = max(0, self.reload - 1)
        hunter = self.behind()
        self.nutz_aim = self.nutz_aim + 1 if hunter and not self.reload and self.state == "fly" else 0
        if self.nutz_aim > 30:
            self.nutz_aim, self.reload = 0, RELOAD
            self.sounds.append("nutz")
            self.strike(hunter, 1)
            if hunter.do != "fall":
                hunter.go("pass")
                self.say("NUTZ HIT HIM!")

    # ---- where to go ---------------------------------------------------------------------------------------
    def goal(self):
        """The most useful thing to fly to: a scout, a balloon, or the way in to the strip."""
        me = self.me
        near = [s for s in self.scouts if s.do != "fall" and me.far(s) < 450]
        ground = [c for c in self.convoy if not self.armored(c)]
        if ground and not near:
            train = [c for c in ground if c.kind != "truck"]
            return min(train if train and train[0].z < 1900 else ground, key=me.far)      # the train can't wait for ever
        if self.pods() and not near:
            pod = min(self.pods(), key=me.far)
            right, up, ahead = self.ship.local(me)
            return pod if abs(ahead) > math.hypot(right, up) * 1.2 or me.far(pod) < 120 else self.lead(pod)
        if near or self.balloons or self.scouts:
            return min(near or self.balloons or self.scouts, key=me.far)
        if self.all_clear():
            side = 1 if me.z > 0 else -1
            far = abs(me.z) - STRIP + 60
            if far < 260 and not self.approach()[0]:        # too close to line up: first fly out a little
                self.turn_in = False
            elif far > 560 and abs(me.x) < 40 + far * 0.35:
                self.turn_in = True
            if self.turn_in or self.approach()[0]:
                return Plane(0, 3, side * (STRIP - 60), 0, 0)
            return Plane(0, glide(700), side * (STRIP + 640), 0, 0)
        return None


def pilot(f, ahead=10):
    """Keys of a player who thinks this many steps ahead: for the title screen, the speed test and the checks."""
    me, held = f.me, 0
    hunter = f.behind()
    if hunter:                                              # turn hard, away from its side, and stay in the turn
        return RIGHT if int(f.t / 200) % 2 else LEFT
    p = f.goal()
    if not p:
        return UP if me.y < 100 else 0
    lined, _ = f.approach()
    if lined:
        return 0
    if f.ship and f.ship.state == "fly":                    # keep clear of the airship
        right, up, along = f.ship.local(me)
        if abs(along) < LONG + 30 and math.hypot(right, up) < ROUND + 30:
            x, y, z = me.seen(f.ship)
            return (LEFT if x > 0 else RIGHT) | (DOWN if y > 0 and me.y > 50 else UP)
        for pod in f.pods():
            if me.far(pod) < 45 and me.seen(pod)[2] < 25:
                return (RIGHT if right > 0 else LEFT) | UP
    way = turn_to(me.heading + me.roll / BANK * TURN * ahead, math.atan2(p.x - me.x, p.z - me.z))
    up = math.atan2(p.y - me.y, max(1.0, math.hypot(p.x - me.x, p.z - me.z))) - me.pitch
    ground = getattr(p, "kind", "") in TOUGH
    if (ground or getattr(p, "kind", "") in ("balloon", "pod")) and me.far(p) < (260 if ground else 170) and abs(way) > 0.7:
        way = 0                                             # too close to turn onto it: fly on and come back
    if way > 0.05:
        held |= RIGHT
    elif way < -0.05:
        held |= LEFT
    if ground:                                              # stay up until it's near, then dive
        flat = math.hypot(p.x - me.x, p.z - me.z)
        if flat > 240 or abs(way) > 0.4:
            up = (75 - me.y) / 120 - me.pitch
    if up > 0.04 or me.y < (24 if ground else 40):
        held |= UP
    elif up < -0.04:
        held |= DOWN
    if hasattr(p, "kind"):
        if p.kind == "balloon" and me.far(p) < 55:          # don't fly into it
            held = RIGHT | UP
        x, y, z = me.seen(p)
        if 0 < z < RANGE * 1.1 and abs(x) < z * 0.1 + 8 and abs(y) < z * 0.1 + 8:
            held |= A
    return held

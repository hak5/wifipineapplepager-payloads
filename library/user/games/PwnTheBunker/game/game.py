"""Pwn the Bunker: rules, screens and the speed test. Runs at 30 steps a second; knows nothing about the hardware."""
import math

from art import (BIG, BLAST, CAGED, CARD_ICONS, DRONES, EXIT, GREEN_DOOR, GUARD, ICONS, ITEMS, JAMMERS, LOOSE_WALLS,
                 PORTRAIT, PORTRAIT_HURT, PURPLE_DOOR, ROBOT, SECRET, SHARK, SQUIRREL, TWINS, ZAP, ZAP_FLASH, make_walls)
from engine import DETAILS, DOOR, H, W, render, repaint
from gfx import Surface, rgb
from level import LEVELS

UP, DOWN, LEFT, RIGHT, A, B = 1, 2, 4, 8, 16, 32
FPS = 30
PANEL_W = 480 - W
WALK, TURN = 2.6, 2.5                   # cells and radians per second
BODY = 0.25                             # how close anyone gets to a wall
SWEEP = 4.0                             # seconds per detail level in the speed test
SHARK_REST = 25.0                       # seconds before Sharky can charge again
SHELL = 3                               # hits the Turtle's shell blocks
JAM_REACH = 10                          # how many cells away a jammer is felt
NUTZ_REST, NUTZ_AT = 40.0, 60           # seconds between NUTZ's health cases, and the health that brings him
SHARK_REST_BOSS = 12.0                  # Sharky hurries in the fight with Evil Twin
SHIELD_OFF = 7.0                        # seconds his shield stays down after Sharky's charge
CHARGE_FULL, CHARGE_SLOW = 99, 10       # zapper charge: the most it holds, and how far it refills by itself
CARDS = {GREEN_DOOR: ("k", "GREEN"), PURPLE_DOOR: ("q", "PURPLE")}
NAMES = {"sharky": "SHARKY", "turtle": "THE TURTLE", "nutz": "NUTZ"}
# difficulty: name, how hard enemies hit, how long they aim, how many hits they take, and what the menu says
SKILLS = (("EASY", 0.6, 1.3, 1.0, "ENEMIES HIT SOFTER AND TAKE LONGER TO AIM."),
          ("NORMAL", 1.0, 1.0, 1.0, "A FAIR FIGHT."),
          ("HARD", 1.25, 0.85, 1.15, "ENEMIES HIT HARDER AND AIM FASTER. THE BIG ONES ARE TOUGHER."))
NORMAL = 1
BLUE = rgb(90, 220, 255)
GREEN, WHITE, GRAY, YELLOW, RED, DARK = (rgb(64, 255, 140), rgb(240, 244, 240), rgb(130, 146, 156), rgb(255, 204, 50),
                                         rgb(255, 64, 80), rgb(16, 18, 26))


class Robot:
    """Walks up to you, stops, takes aim and fires."""
    pictures, life, pace, sound, aim_time = ROBOT, 3, 1.9, "alert", 0.5
    shot, reach, hurts, misses = "shot", 6, (10, 8), 0.07       # hurts: least damage and how much more it can be
    near, cool_time, leaves = 1.4, 0.5, True                    # how close it comes, rest between shots, goes through doors

    def __init__(self, x, y, tough=1.0):
        self.home = (x, y)
        self.full = round(self.life * tough)            # hits it takes
        self.age = (x * 7 + y * 3) % 1                  # so they don't all look around in the same step
        self.rest()

    def rest(self):
        self.x, self.y = self.home
        self.flinch = 0.0                               # shows a hit that didn't stop it
        self.life, self.steady = self.full, 0.0   # steady: seconds during which a hit doesn't stop it
        self.state, self.clock, self.cool, self.sees, self.goal = "wait", 0.0, 0.0, False, None

    def picture(self):
        if self.flinch > 0:
            return self.pictures["hurt"]
        if self.state == "chase":
            return self.pictures["walk1" if int(self.age * 5) % 2 else "walk2"]
        return self.pictures[self.state]


class Drone(Robot):
    """Weak and quick: flies right up to you and stings."""
    pictures, life, pace, sound = DRONES, 1, 2.7, "buzz"
    near, cool_time = 0.8, 0.8


class Guard(Robot):
    """Slow and tough. Hits don't stop him, but Sharky does."""
    pictures, life, pace, sound, aim_time = GUARD, 8, 1.2, "growl", 0.75
    shot, reach, hurts, misses = "heavy", 7, (14, 7), 0.09


class Copy(Robot):
    """One of Evil Twin's fakes. One hit and it's gone."""
    life, pace, sound, aim_time = 1, 1.5, "laugh", 0.8
    reach, hurts, near, cool_time, leaves = 8, (3, 4), 2.5, 1.0, False

    def picture(self):
        if self.state == "down":
            return TWINS["puff"]
        return TWINS["plain", "wait" if self.state == "hurt" else ("walk1", "walk2")[int(self.age * 5) % 2] if self.state == "chase" else self.state]


class Twin(Robot):
    """Evil Twin. The fight has three parts: his shield, his copies and his antenna."""
    life, pace, sound, aim_time = 9, 1.5, "laugh", 0.6
    reach, hurts, near, cool_time, leaves = 8, (9, 6), 3.0, 0.7, False
    part = 1

    def rest(self):
        super().rest()
        self.shield, self.open_for = self.part != 2, 0.0
        self.marked, self.mark_in, self.copied = False, 0.0, False
        self.big_in, self.drone_in = 7.0, 10.0          # seconds to his next big shot and the next drone

    def picture(self):
        if self.state == "down":
            return TWINS["down"]
        look = "shield" if self.shield else "mark" if self.marked else "plain"
        if self.flinch > 0 and not self.shield:
            return TWINS[look, "hurt"]
        beat = int(self.age * (10 if self.state == "charge" else 5)) % 2
        return TWINS[look, {"hurt": "dizzy", "chase": ("walk1", "walk2")[beat], "charge": ("charge1", "charge2")[beat]}.get(self.state, self.state)]


class Jammer:
    """An antenna that stops the zapper from refilling and Sharky from hearing you."""
    life, steady = 3, 0.0

    def __init__(self, x, y):
        self.x, self.y, self.state, self.flinch, self.age = x, y, "wait", 0.0, 0.0

    def picture(self):
        if self.state == "down":
            return JAMMERS["down"]
        return JAMMERS["hurt" if self.flinch > 0 else "walk1" if int(self.age * 4) % 2 else "walk2"]


class Shark:
    """Sharky on one of his charges."""

    def __init__(self, x, y, angle):
        self.x, self.y, self.dx, self.dy, self.left = x, y, math.cos(angle), math.sin(angle), 2.0


class Game:
    def __init__(self, progress=1, open_levels=1, kept=()):
        """progress: the saved level number. open_levels: how many can be chosen without reaching them.
        kept: the other saved numbers, see keep()."""
        n = len(LEVELS)
        kept = list(kept) + [0] * n if len(kept) <= n else list(kept)
        kept = (kept[:n] + (kept[n:] if len(kept) > 2 * n else [NORMAL]) + [0] * 2 * n)[:3 * n + 1]
        self.skill = min(kept[n], len(SKILLS) - 1)
        self.best = [kept[n + 1:2 * n + 1], kept[:n], kept[2 * n + 1:]]     # per difficulty: the best time for each level
        self.plain_walls = make_walls()
        self.progress = max(1, min(progress, len(LEVELS)))
        self.reached = max(self.progress, min(open_levels, len(LEVELS)))
        self.chosen, self.number = self.reached - 1, None
        self.wide = 5                                   # screen columns per ray, one of DETAILS
        self.quit = self.leaving = False
        self.full = Surface(480, H)
        self.panel = Surface(PANEL_W, H)
        self.view = Surface(W, H)                       # its pixels are swapped for each new picture
        self.seed = 1337
        self.stats = {}                                 # (mode, columns per ray) -> [pictures, rules, draw, send, worst]
        self.recent, self.rate_text = [], "--"
        self.reset(0)
        self.go("title")

    @property
    def times(self):
        """The best time for each level in seconds, on this difficulty. 0 if it was never cleared."""
        return self.best[self.skill]

    def keep(self):
        """The numbers to save: level reached, times on Normal, difficulty, times on Easy and on Hard."""
        return [self.progress] + self.best[NORMAL] + [self.skill] + self.best[0] + self.best[2]

    def reset(self, number):
        """Starts a level from the beginning."""
        self.level = LEVELS[number]
        _, self.hard_hits, self.slow_aim, tough, _ = SKILLS[self.skill]
        if number != self.number:
            self.number = number
            self.walls = repaint(self.plain_walls, self.level.ceiling, self.level.floor)
        self.grid, self.across, things = self.level.load()
        self.doors = {i: 0.0 for i, kind in enumerate(self.grid) if kind >= DOOR}
        self.opening = {}                               # door -> seconds left before it slides shut
        self.locked = {i for i in self.doors if self.grid[i] != DOOR}
        self.foes, self.jammers, self.items, self.cage = [], [], [], None
        self.boss, self.spots, self.won = None, [], 0.0
        for kind, x, y in things:
            if kind == "S":
                self.spawn = (x, y, 0.0)
            elif kind in "ndN":
                self.foes.append({"n": Robot, "d": Drone, "N": Guard}[kind](x, y, tough))
            elif kind == "A":
                self.jammers.append(Jammer(x, y))
            elif kind == "t":
                self.spots.append((x, y))
            elif kind == "E":
                self.boss = Twin(x, y, tough)
                self.foes.append(self.boss)
            elif kind == "*":
                self.cage = (x, y)
            else:
                self.items.append((x, y, kind))
        if self.boss:                                   # both wait for him
            self.antenna, self.jammers = self.jammers[0], []
            self.drone = Drone(*self.spots[0])
            self.drone.state = "down"
            self.room, self.entry, self.shut = self.find_room()
        self.cards, self.friends, self.shark, self.shark_rest = set(), set(self.level.friends), None, 0.0
        self.charge, self.time, self.downs, self.secrets = 30.0, 0.0, 0, 0
        self.total_secrets = sum(self.grid.count(kind) for kind in LOOSE_WALLS)
        self.known, self.marked = set(), set()          # cells shown on the map, and secrets NUTZ found
        self.jammed, self.told, self.nutz_rest, self.nutz = False, False, 0.0, None
        self.field, self.field_at, self.field_age = {}, None, 0.0
        self.note, self.note_for = "", 0.0
        self.place()

    def find_room(self):
        """The cells of Evil Twin's room, its door, and whether the fight keeps that door shut (not yet)."""
        line = [self.cell(self.boss)]
        room, entry = set(line), None
        for cell in line:
            for to in (cell + 1, cell - 1, cell + self.across, cell - self.across):
                if self.grid[to] >= DOOR:
                    entry = to
                elif not self.grid[to] and to not in room:
                    room.add(to)
                    line.append(to)
        return room, entry, False

    def inside(self):
        """True if the player is all the way in Evil Twin's room."""
        return all(int(self.y + oy) * self.across + int(self.x + ox) in self.room for ox in (-BODY, BODY) for oy in (-BODY, BODY))

    def shut_in(self):
        """The door falls shut behind the player, so the fight can't be had from the corridor."""
        self.shut, self.doors[self.entry] = True, 0.0
        self.locked.add(self.entry)
        self.opening.pop(self.entry, None)
        for foe in self.foes:                           # nobody is left standing in the door
            if abs(foe.x - self.entry % self.across - 0.5) < 0.5 + BODY and int(foe.y) == self.entry // self.across:
                foe.x = self.entry % self.across + (1.5 if self.entry + 1 in self.room else -0.5)
                foe.goal = None

    def place(self):
        """Puts the player at the last safe spot with full health."""
        self.x, self.y, self.angle = self.spawn
        self.life, self.gun, self.flash, self.hurt, self.spin = 100, 0.4, 0.0, 0.0, 0.0
        self.charge = max(self.charge, 30.0)
        self.shark, self.shell = None, SHELL if "turtle" in self.friends else 0
        if self.boss:
            self.shark_rest, self.drone.state = 0.0, "down"
            if self.shut:
                self.shut = False
                self.locked.discard(self.entry)
            self.foes = [f for f in self.foes if f is not self.drone and not isinstance(f, Copy)]
        self.look_around()

    def look_around(self):
        """Adds the cells near the player to the map."""
        self.at = self.cell(self)
        x, y = int(self.x), int(self.y)
        for cy in range(max(0, y - 2), min(len(self.grid) // self.across, y + 3)):
            for cx in range(max(0, x - 2), min(self.across, x + 3)):
                self.known.add(cy * self.across + cx)
        self.jammed = self.is_jammed(self.at)
        if self.jammed and not self.told:
            self.told = True
            self.say("JAMMED: AN ANTENNA IS NEARBY", 4)
        if "nutz" in self.friends:
            for cy in range(max(0, y - 6), min(len(self.grid) // self.across, y + 7)):
                for cx in range(max(0, x - 6), min(self.across, x + 7)):
                    cell = cy * self.across + cx
                    if self.grid[cell] in LOOSE_WALLS and cell not in self.marked:
                        self.marked.add(cell)
                        self.known.add(cell)
                        self.say("NUTZ PUT A SECRET ON YOUR MAP", 4)

    def is_jammed(self, cell):
        x, y = cell % self.across, cell // self.across
        return any(j.state != "down" and math.hypot(int(j.x) - x, int(j.y) - y) <= JAM_REACH for j in self.jammers)

    def go(self, mode):
        self.mode, self.dirty, self.panel_shown, self.clock = mode, True, None, 0.0
        self.recent, self.rate_text = [], "--"
        self.leaving = False

    def say(self, text, seconds=2.0):
        self.note, self.note_for = text, seconds

    def chance(self):
        self.seed = (self.seed * 1103515245 + 12345) & 0x7FFFFFFF
        return (self.seed >> 12 & 0xFFFF) / 65536

    # ---- rules -------------------------------------------------------------------------------------------------
    def update(self, held, pressed):
        """One step of 1/30 second. Returns the sounds to play."""
        self.clock += 1 / FPS
        return getattr(self, "do_" + self.mode)(held, pressed) or []

    def do_title(self, held, pressed):
        if pressed & (LEFT | RIGHT):
            self.chosen = max(0, min(self.reached - 1, self.chosen + (1 if pressed & RIGHT else -1)))
            self.dirty = True
        elif pressed & A:
            self.go("skill")
        elif pressed & DOWN:
            self.start_bench()
            return ["start"]
        elif pressed & B:
            self.leaving = True
        if self.leaving and not held & B:               # wait for the release, so the Pager's menu doesn't see B
            self.quit = True

    def do_skill(self, held, pressed):
        if pressed & (UP | DOWN):
            self.skill = max(0, min(len(SKILLS) - 1, self.skill + (1 if pressed & DOWN else -1)))
            self.dirty = True
        elif pressed & A:
            return self.start_level(self.chosen)
        elif pressed & B:
            self.go("title")

    def start_level(self, number):
        self.chosen = number
        self.reset(number)
        self.say(self.level.intro, 3)
        self.go("play")
        return ["start"]

    def change_detail(self, by):
        i = DETAILS.index(self.wide) + by
        if 0 <= i < len(DETAILS):
            self.wide = DETAILS[i]
            self.dirty = True

    def do_pause(self, held, pressed):
        if pressed & (LEFT | RIGHT):
            self.change_detail(1 if pressed & RIGHT else -1)
        elif pressed & (A | B):
            self.gun = 0.4                              # the same press shouldn't fire
            self.go("play")
        elif pressed & DOWN:
            self.go("title")

    def do_over(self, held, pressed):
        if self.clock > 0.7 and pressed & A:
            self.downs += 1
            for foe in self.foes:
                if foe.state != "down":
                    foe.rest()
            self.place()
            self.say("BACK TO THE LAST SAFE SPOT", 2)
            self.go("play")
            return ["start"]
        return self.do_results(held, pressed & B)

    def do_clear(self, held, pressed):
        if self.boss and self.clock < 2:                # the player may still be firing
            return None
        if self.clock > 0.7 and pressed & A and self.number + 1 < len(LEVELS):
            return self.start_level(self.number + 1)
        return self.do_results(held, pressed)

    def do_results(self, held, pressed):
        if pressed & (A | B) and self.clock > 0.7:
            self.go("title")

    def open_cell(self, cell):
        kind = self.grid[cell]
        return not kind or (kind >= DOOR and self.doors[cell] > 0.8)

    def free(self, x, y, body=BODY):
        for cx in (int(x - body), int(x + body)):
            for cy in (int(y - body), int(y + body)):
                if not self.open_cell(cy * self.across + cx):
                    return False
        return True

    def slide(self, who, dx, dy, body=BODY):
        """Moves along walls instead of sticking to them."""
        if dx and self.free(who.x + dx, who.y, body):
            who.x += dx
        if dy and self.free(who.x, who.y + dy, body):
            who.y += dy

    def cell(self, who):
        return int(who.y) * self.across + int(who.x)

    def clear_line(self, a, b):
        """True if nothing solid stands between two people."""
        dx, dy = b.x - a.x, b.y - a.y
        n = int(max(abs(dx), abs(dy)) * 5) + 1
        for i in range(1, n):
            if not self.open_cell(int(a.y + dy * i / n) * self.across + int(a.x + dx * i / n)):
                return False
        return True

    def use(self):
        """Tries the jammer, door, loose wall or switch right in front. Returns sounds, or None if there is nothing to use."""
        c, s = math.cos(self.angle), math.sin(self.angle)
        for j in self.jammers:                          # up close it can be switched off, even with an empty zapper
            dx, dy = j.x - self.x, j.y - self.y
            if j.state != "down" and 0 < dx * c + dy * s < 1.3 and abs(dy * c - dx * s) < 0.4:
                return self.stop_jammer(j)
        for far in (0.5, 0.9):
            cell = int(self.y + math.sin(self.angle) * far) * self.across + int(self.x + math.cos(self.angle) * far)
            kind = self.grid[cell]
            if not kind:
                continue
            if kind == EXIT:
                if not self.cage:
                    return ["win"]
                self.say("FREE %s FIRST" % NAMES[self.level.captive])
                return ["nope"]
            if kind in LOOSE_WALLS:
                self.grid[cell], self.walls[SECRET] = SECRET, self.walls[kind]
                self.doors[cell], self.opening[cell] = 0.0, math.inf
                self.secrets += 1
                self.marked.discard(cell)
                self.say("A SECRET ROOM!")
                return ["secret"]
            if kind < DOOR or cell in self.opening:
                return None
            if cell in self.locked:
                if self.boss and self.shut and cell == self.entry:
                    self.say("SHUT UNTIL EVIL TWIN IS BEATEN")
                    return ["nope"]
                if kind == BLAST:
                    if "sharky" in self.friends and self.jammed:
                        return self.no_call()
                    self.say("CALL SHARKY: HOLD DOWN, PRESS A" if "sharky" in self.friends else "ONLY SHARKY COULD BREAK THIS", 3)
                    return ["nope"]
                card, name = CARDS[kind]
                if card not in self.cards:
                    self.say("NEEDS THE %s CARD" % name)
                    return ["nope"]
                self.locked.discard(cell)
                if self.boss:                           # the fight can be tried again from here
                    self.spawn = (self.x, self.y, self.angle)
            self.opening[cell] = 4.0
            return ["door"]
        return None

    def move_doors(self):
        if not self.opening and not any(self.doors.values()):
            return
        near = set()                                    # nobody gets shut in a door
        for who in [self] + self.foes:
            for ox in (-BODY, BODY):
                for oy in (-BODY, BODY):
                    near.add(int(who.y + oy) * self.across + int(who.x + ox))
        for cell in self.doors:
            if cell in self.opening:
                if self.doors[cell] < 1:
                    self.doors[cell] = min(1.0, self.doors[cell] + 1.6 / FPS)
                elif cell not in near:
                    self.opening[cell] -= 1 / FPS
                    if self.opening[cell] <= 0:
                        del self.opening[cell]
            elif self.doors[cell] > 0:
                if cell in near:
                    self.opening[cell] = 2.0
                else:
                    self.doors[cell] = max(0.0, self.doors[cell] - 1.6 / FPS)

    def do_play(self, held, pressed):
        if pressed & B:
            self.go("pause")
            return []
        held |= pressed                                 # a tap shorter than one picture still counts
        step = 1 / FPS
        self.time += step
        self.gun, self.flash = max(0.0, self.gun - step), max(0.0, self.flash - step)
        self.hurt, self.note_for = max(0.0, self.hurt - step), max(0.0, self.note_for - step)
        turn = (1 if held & RIGHT else 0) - (1 if held & LEFT else 0)
        self.spin = min(1.0, self.spin + step * 4) if turn else 0.25        # a tap turns a little, holding turns fast
        self.angle = (self.angle + turn * TURN * self.spin * step) % math.tau
        go = (1 if held & UP else 0) - (0.7 if held & DOWN else 0)
        if go:
            self.slide(self, math.cos(self.angle) * go * WALK * step, math.sin(self.angle) * go * WALK * step)
        if self.cell(self) != self.at:
            self.look_around()
        for j in self.jammers:
            j.age = self.time
            j.flinch -= step
        if self.charge < CHARGE_SLOW and not self.jammed:
            self.charge = min(CHARGE_SLOW, self.charge + step)
        self.shark_rest = max(0.0, self.shark_rest - step)
        sounds = self.pick_up()
        if "nutz" in self.friends:
            sounds += self.nutz_helps(step)
        if pressed & A and held & DOWN and "sharky" in self.friends:
            sounds += self.call_shark()
        elif held & A and not (held & DOWN and "sharky" in self.friends):
            found = self.use() if pressed & A else None     # also right after a shot
            if found == ["win"]:
                self.finish()
                return found
            if found:
                self.gun = 0.4
                sounds += found
            elif self.gun <= 0:
                sounds += self.fire()
        self.move_doors()
        if self.shark:
            sounds += self.run_shark(step)
        self.map_paths(step)
        if self.won:
            self.won -= step
            if self.won <= 0:
                self.finish()
                return ["victory"]
            return sounds
        if self.boss and self.boss.state not in ("wait", "down"):
            sounds += self.run_fight(step)
        for foe in self.foes:
            if foe.state != "down":
                sounds += self.think(foe, step)
        if self.life <= 0:
            self.go("over")
            return ["die"]
        return sounds

    def finish(self):
        """The level is cleared: opens the next one and keeps the best time."""
        self.progress = max(self.progress, min(self.number + 2, len(LEVELS)))
        self.reached = max(self.reached, self.progress)
        self.chosen = min(self.number + 1, len(LEVELS) - 1)
        took, best = max(1, int(self.time)), self.times[self.number]
        self.times[self.number] = min(took, best) if best else took
        self.go("clear")

    # ---- the fight with Evil Twin --------------------------------------------------------------------------------
    def start_part(self):
        """Begins the part of the fight he is in, also when it's tried again."""
        b = self.boss
        if "turtle" in self.friends:
            self.shell = SHELL                          # the Turtle patches it up for every part
        if b.part == 1:
            self.say("HIS SHIELD IS UP! CALL SHARKY", 4)
        elif b.part == 2:
            self.split()
        else:
            if self.antenna not in self.jammers:
                self.jammers.append(self.antenna)
                self.told = True
            if self.antenna.state != "down":
                self.say("HE'S JAMMING! SHOOT THE ANTENNA", 4)
            else:
                self.say("HIS SHIELD IS UP! CALL SHARKY", 4)
            self.jammed = self.is_jammed(self.at)

    def far_spots(self):
        """The places he can appear, farthest from the player first."""
        return sorted(self.spots, key=lambda s: -math.hypot(s[0] - self.x, s[1] - self.y))

    def blink(self, who, spot):
        who.x, who.y = spot
        who.goal, who.state, who.sees, who.cool = None, "chase", False, 1.0

    def split(self):
        """He and two copies appear in three places. NUTZ needs a moment to tell which one is real."""
        b = self.boss
        self.foes = [f for f in self.foes if not isinstance(f, Copy)]
        spots = self.far_spots()[:3]
        real = int(self.chance() * 3)
        for i, spot in enumerate(spots):
            who = b if i == real else Copy(*spot)
            self.blink(who, spot)
            if who is not b:
                who.cool = 1.4 + i * 0.4
                self.foes.append(who)
        b.marked, b.mark_in = False, 2.5
        self.say("HE MADE COPIES! NUTZ IS CHECKING", 2.5)

    def run_fight(self, step):
        b, sounds = self.boss, []
        b.big_in -= step
        for foe in self.foes:
            if isinstance(foe, Copy) and foe.state == "down":
                foe.clock -= step
        self.foes = [f for f in self.foes if not (isinstance(f, Copy) and f.state == "down" and f.clock < -0.4)]
        if b.open_for > 0:
            b.open_for -= step
            if b.open_for <= 0:
                b.shield = True
                self.say("HIS SHIELD IS BACK. CALL SHARKY", 2)
                sounds.append("shield")
        if b.mark_in > 0:
            b.mark_in -= step
            if b.mark_in <= 0:
                b.marked = True
                self.say("NUTZ MARKED THE REAL ONE", 2.5)
                sounds.append("nutz")
        if self.drone.state == "down":                  # never more than one at a time
            b.drone_in -= step
            if b.drone_in <= 0:
                b.drone_in = 14.0
                self.drone.rest()
                self.blink(self.drone, self.far_spots()[0])
                if self.drone not in self.foes:
                    self.foes.append(self.drone)
                sounds.append("buzz")
        return sounds

    def surprise(self):
        """A hit while he is still waiting does nothing. From inside his room it starts the fight."""
        if not self.inside():
            self.say("GO INTO HIS ROOM TO FIGHT HIM", 2)
            return ["shield"]
        self.wake(self.boss)
        return [self.boss.sound]

    def hit_boss(self, n):
        b = self.boss
        if b.state == "wait":
            return self.surprise()
        if b.shield:
            self.say("SHIELD UP! SHOOT THE ANTENNA" if self.jammed else "SHIELD UP! SHARKY CAN BREAK IT", 2)
            return ["shield"]
        b.life -= n
        b.flinch = 0.12
        if b.life > 0:
            if b.part == 2 and not b.copied and b.life <= b.full // 2:
                b.copied = True
                self.split()
                return ["copies"]
            return ["zing"]
        self.foes = [f for f in self.foes if not isinstance(f, Copy)]
        if b.part == 3:
            b.state, self.won = "down", 3.0
            self.drone.state = "down"
            self.say("EVIL TWIN IS DOWN!", 4)
            return ["crack"]
        b.part += 1
        spot = self.far_spots()[0]
        b.rest()
        self.blink(b, spot)
        self.start_part()
        return ["laugh"]

    def shark_hits_boss(self):
        b = self.boss
        if not b.shield or b.state == "wait":
            return self.hit_boss(3)
        b.shield, b.open_for = False, SHIELD_OFF
        b.state, b.clock = "hurt", 1.5
        self.say("SHIELD BROKEN! SHOOT HIM!", 2.5)
        return ["crack"]

    def pick_up(self):
        sounds = []
        for item in self.items:
            x, y, kind = item
            if abs(x - self.x) > 0.55 or abs(y - self.y) > 0.55:
                continue
            if kind == "+" and self.life < 100:
                self.life = min(100, self.life + 25)
            elif kind == "b" and self.charge < CHARGE_FULL:
                self.charge = min(CHARGE_FULL, self.charge + 15)
            elif kind in "kq":
                self.cards.add(kind)
                self.spawn = (self.x, self.y, self.angle)
                self.say("GOT THE %s CARD" % ("GREEN" if kind == "k" else "PURPLE"), 3)
                sounds.append("card")
            else:
                continue                                # full already: leave it for later
            sounds.append("item")
            self.items.remove(item)
            break
        if self.cage and abs(self.cage[0] - self.x) < 0.9 and abs(self.cage[1] - self.y) < 0.9:
            self.cage = None
            self.friends.add(self.level.captive)
            self.shell = SHELL if "turtle" in self.friends else 0
            self.spawn = (self.x, self.y, self.angle)
            self.look_around()
            self.say({"sharky": "SHARKY IS FREE! CALL: DOWN + A", "turtle": "HIS SHELL NOW BLOCKS %d HITS" % SHELL,
                      "nutz": "NUTZ BRINGS HELP WHEN YOU'RE HURT"}[self.level.captive], 5)
            sounds.append("free")
        return sounds

    def nutz_helps(self, step):
        """When you're hurt, NUTZ drops a health case on a free spot next to you."""
        self.nutz_rest = max(0.0, self.nutz_rest - step)
        if self.nutz:
            self.nutz = self.nutz[:2] + (self.nutz[2] - step,) if self.nutz[2] > step else None
        if self.life > NUTZ_AT or self.nutz_rest > 0 or any(
                kind == "+" and math.hypot(x - self.x, y - self.y) < 2 for x, y, kind in self.items):
            return []
        taken = {int(y) * self.across + int(x) for x, y, _ in self.items}
        for turn in (0, 0.8, -0.8, 1.6, -1.6, math.pi):
            x, y = self.x + math.cos(self.angle + turn), self.y + math.sin(self.angle + turn)
            cell = int(y) * self.across + int(x)
            if not self.grid[cell] and cell != self.cell(self) and cell not in taken:
                x, y = cell % self.across + 0.5, cell // self.across + 0.5
                self.items.append((x, y, "+"))
                self.nutz, self.nutz_rest = (x, y, 1.2), NUTZ_REST
                self.say("NUTZ BROUGHT YOU A HEALTH CASE")
                return ["nutz"]
        return []

    def stop_jammer(self, j):
        j.state = "down"
        self.jammed = self.is_jammed(self.at)
        self.say("STILL JAMMED: ONE MORE IS NEAR" if self.jammed else "JAMMER DOWN. SHARKY CAN HEAR YOU", 3)
        return ["down"]

    def no_call(self):
        self.say("JAMMED! SHOOT THE ANTENNA FIRST", 3)
        return ["static"]

    def call_shark(self):
        if self.jammed:
            return self.no_call()
        if self.shark or self.shark_rest > 0:
            self.say("SHARKY NEEDS %d MORE SECONDS" % math.ceil(self.shark_rest))
            return ["nope"]
        self.shark, self.shark_rest = Shark(self.x, self.y, self.angle), SHARK_REST_BOSS if self.boss else SHARK_REST
        for far in (0.9, 0.6, 0.3):                     # start in front, where you can see him
            x, y = self.x + self.shark.dx * far, self.y + self.shark.dy * far
            if self.free(x, y):
                self.shark.x, self.shark.y = x, y
                break
        return ["shark"]

    def run_shark(self, step):
        """Sharky races ahead, breaks doors open and bowls over whoever is in his way."""
        s, sounds = self.shark, []
        s.left -= step
        cell = int(s.y + s.dy * 0.6) * self.across + int(s.x + s.dx * 0.6)
        if self.grid[cell] >= DOOR and self.doors[cell] < 1 and (cell not in self.locked or self.grid[cell] == BLAST):
            self.locked.discard(cell)
            self.doors[cell] = 1.0
            self.opening[cell] = math.inf if self.grid[cell] == BLAST else 4.0
            sounds.append("bite")
        if self.boss and self.boss.state not in ("wait", "down"):
            dx, dy = self.boss.x - s.x, self.boss.y - s.y       # he goes for Evil Twin if that's roughly the way he was sent
            far = math.hypot(dx, dy)
            if far > 0.1 and (dx * s.dx + dy * s.dy) / far > 0.85 and self.clear_line(s, self.boss):
                s.dx, s.dy = dx / far, dy / far
        x, y = s.x, s.y
        self.slide(s, s.dx * 8 * step, s.dy * 8 * step, 0.1)    # slim, so he doesn't catch on corners
        for foe in self.foes:
            if foe.state != "down" and abs(foe.x - s.x) < 0.8 and abs(foe.y - s.y) < 0.8:
                sounds.append("bite")
                if foe is self.boss:
                    sounds += self.shark_hits_boss()
                    s.left = 0
                    break
                foe.state = "down"
        if s.left <= 0 or abs(s.x - x) + abs(s.y - y) < 2 * step:      # stopped by a wall
            self.shark = None
        return sounds

    def fire(self):
        if self.charge < 1:
            self.gun = 0.4
            self.say("EMPTY! SWITCH THE ANTENNA OFF: A" if self.jammed else "ZAPPER EMPTY. IT REFILLS SLOWLY", 1.5)
            return ["bump"]
        self.gun, self.flash = 0.42, 0.14
        self.charge -= 1
        c, s = math.cos(self.angle), math.sin(self.angle)
        hit, nearest = None, 14
        for foe in self.foes + self.jammers:
            dx, dy = foe.x - self.x, foe.y - self.y
            away = dx * c + dy * s
            if foe.state != "down" and 0 < away < nearest and abs(dy * c - dx * s) < 0.36 + away * 0.03 and self.clear_line(self, foe):
                hit, nearest = foe, away
        if not hit:
            return ["zap"]
        if hit is self.boss:
            return ["zap"] + self.hit_boss(1)
        hit.life -= 1
        if hit.life <= 0 and isinstance(hit, Jammer):
            return ["zap"] + self.stop_jammer(hit)
        if hit.life <= 0:
            hit.state = "down"
            return ["zap", "down"]
        hit.flinch = 0.12
        if hit.state == "wait" and hit in self.foes:    # shot from farther away than it can see
            self.wake(hit)
        if hit.steady <= 0 and not isinstance(hit, (Guard, Jammer)):
            hit.state, hit.clock, hit.steady = "hurt", 0.25, 1.6
        return ["zap", "zing"]

    def map_paths(self, step):
        """Steps to the player for every cell nearby. One search serves all enemies, at most twice a second."""
        self.field_age += step
        here = self.cell(self)
        if here == self.field_at or self.field_age < 0.5 or all(f.state in ("wait", "down") for f in self.foes):
            return
        self.field_at, self.field_age = here, 0.0
        self.field = self.steps_from(here, 24)

    def steps_from(self, goal, far=999):
        """{cell: steps to goal} for every cell that can be reached without opening a lock."""
        field, line, grid, locked = {goal: 0}, [goal], self.grid, self.locked
        around = (1, -1, self.across, -self.across)
        for cell in line:
            n = field[cell] + 1
            if n > far:
                break
            for by in around:
                to = cell + by
                if to not in field and (not grid[to] or (grid[to] >= DOOR and to not in locked)):
                    field[to] = n
                    line.append(to)
        return field

    def think(self, foe, step):
        sounds = []
        before = int(foe.age * 6)
        foe.age += step
        if int(foe.age * 6) != before:                  # looking is slow work, so only 6 times a second
            foe.sees = abs(foe.x - self.x) < 9 and abs(foe.y - self.y) < 9 and self.clear_line(foe, self)
        if foe.state == "wait":
            if foe.sees and (foe is not self.boss or self.inside()):
                self.wake(foe)
                for other in self.foes:                 # and calls the others in the room
                    if other.state == "wait" and other is not self.boss and math.hypot(other.x - foe.x, other.y - foe.y) < 7 and self.clear_line(foe, other):
                        self.wake(other)
                sounds.append(foe.sound)
            return sounds
        far = math.hypot(self.x - foe.x, self.y - foe.y)
        foe.clock -= step
        foe.cool -= step
        foe.steady -= step
        foe.flinch -= step
        flies, boss = isinstance(foe, Drone), foe is self.boss
        if foe.state == "hurt":
            if foe.clock <= 0:
                foe.state = "chase"
        elif foe.state == "aim":
            if foe.clock <= 0:
                foe.state, foe.clock = "shoot", 0.2
                sounds.append(foe.shot)
                if foe.sees and self.chance() < 0.95 - far * foe.misses:
                    sounds += self.harm(foe.hurts[0] + int(self.chance() * foe.hurts[1]))
        elif foe.state == "charge":                     # his big shot: only a pillar or the Turtle's shell stops it
            if foe.clock <= 0:
                foe.state, foe.clock = "shoot", 0.3
                sounds.append("boom")
                if self.clear_line(foe, self):
                    sounds += self.harm(35)
        elif foe.state == "shoot":
            if foe.clock <= 0:
                foe.state, foe.cool = "chase", foe.cool_time + self.chance() * 0.7
                if not foe.leaves and foe.goal is None:     # Evil Twin and his copies don't stay where they fired from
                    to = self.cell(foe) + (1, -1, self.across, -self.across)[int(self.chance() * 4)]
                    if not self.grid[to] and to != self.cell(self):
                        foe.goal = to
        elif boss and foe.sees and foe.big_in <= 0:
            foe.state, foe.clock, foe.big_in = "charge", 1.6 * self.slow_aim, 11.0
            self.say("BIG SHOT! GET BEHIND A PILLAR", 1.6)
            sounds.append("charge")
        elif flies and far < 1.1 and foe.cool <= 0:
            foe.state, foe.clock = "shoot", 0.25
            sounds.append("buzz")
            sounds += self.harm(7 + int(self.chance() * 5))
        elif not flies and foe.sees and far < foe.reach and foe.cool <= 0:
            foe.state, foe.clock = "aim", foe.aim_time * self.slow_aim
        elif far > foe.near or not foe.sees or (foe.goal is not None and not foe.leaves):
            self.chase(foe, step)
        return sounds

    def wake(self, foe):
        foe.state, foe.cool = "chase", 0.3 + self.chance() * 0.4
        self.field_at = None                            # plan the way right now
        if foe is self.boss:
            self.shut_in()
            self.start_part()

    def harm(self, amount):
        if self.shell:
            self.shell -= 1
            return ["shell"]
        self.life = max(0, self.life - round(amount * self.hard_hits))
        self.hurt = 0.3
        return ["ouch"]

    def chase(self, foe, step):
        """Walks from cell to cell toward the player, opening doors, never two to a cell."""
        here = self.cell(foe)
        if foe.goal is None:
            best, steps = None, self.field.get(here, 99)
            for by in (1, -1, self.across, -self.across):
                if self.field.get(here + by, 99) < steps:
                    best, steps = here + by, self.field[here + by]
            if best is None or (not foe.leaves and self.grid[best] >= DOOR) or any(f is not foe and f.state != "down" and best in (f.goal, self.cell(f)) for f in self.foes):
                return
            foe.goal = best
        if foe.goal in self.locked:                     # it fell shut in the meantime
            foe.goal = None
            return
        if self.grid[foe.goal] >= DOOR and self.doors[foe.goal] <= 0.8:
            self.opening.setdefault(foe.goal, 4.0)
            return
        dx, dy = foe.goal % self.across + 0.5 - foe.x, foe.goal // self.across + 0.5 - foe.y
        far = math.hypot(dx, dy)
        if far < 0.08:
            foe.goal = None
            return
        pace = min(far, foe.pace * step) / far
        self.slide(foe, dx * pace, dy * pace)

    # ---- speed test --------------------------------------------------------------------------------------------
    def start_bench(self):
        self.reset(0)
        self.kept_wide, self.round, self.wide = self.wide, 0, DETAILS[0]
        for d in DETAILS:
            self.stats.pop(("bench", d), None)
        self.go("bench")
        self.place_bench(0)

    def place_bench(self, part):
        """One full turn in the guard room with two enemies, with the same views for every detail level."""
        self.x, self.y = 11.9 + 0.3 * math.cos(part * math.tau), 4.4
        self.angle = part * math.tau
        for foe in self.foes[:2]:
            foe.age, foe.state = part * SWEEP, "chase"

    def do_bench(self, held, pressed):
        if pressed & B:
            self.wide = self.kept_wide
            self.go("title")
            return None
        if self.clock >= SWEEP:
            self.round += 1
            if self.round == len(DETAILS):
                self.wide = self.kept_wide
                self.go("results")
                return ["win"]
            self.wide = DETAILS[self.round]
            self.go("bench")
        self.place_bench(self.clock / SWEEP)
        return None

    def measured(self, mode, rules, draw, send):
        """The driver reports each picture: seconds spent on the rules, on drawing and on sending it."""
        if mode not in ("play", "bench"):
            return
        s = self.stats.setdefault((mode, self.wide), [0, 0.0, 0.0, 0.0, 0.0])
        total = rules + draw + send
        for i, v in enumerate((1, rules, draw, send)):
            s[i] += v
        s[4] = max(s[4], total)
        self.recent.append(max(total, 1 / FPS))
        if sum(self.recent) > 1:
            self.rate_text = "%.0f" % (len(self.recent) / sum(self.recent))
            self.recent = []

    def report(self):
        """Lines for the log, one per mode and detail level that was used."""
        out = []
        for (mode, wide), (n, rules, draw, send, worst) in sorted(self.stats.items(), key=lambda kv: (kv[0][0], -kv[0][1])):
            total = rules + draw + send
            out.append("%s, %3d rays: %4.1f pictures/s, %5.1f ms per picture (rules %.1f, draw %.1f, send %.1f), worst %.0f, %d drawn" % (
                "speed test" if mode == "bench" else "playing", W // wide, n / max(total, n / FPS), total / n * 1000,
                rules / n * 1000, draw / n * 1000, send / n * 1000, worst * 1000, n))
        return out

    # ---- screens -----------------------------------------------------------------------------------------------
    def draw(self):
        """Returns [(first column, pixels), ...]: only the parts of the screen that changed."""
        if self.mode not in ("play", "bench"):
            if not self.dirty:
                return []
            self.dirty = False
            getattr(self, "show_" + self.mode)(self.full)
            return [(0, self.full.buf)]
        view = self.view
        things = [(x, y, ITEMS[kind]) for x, y, kind in self.items]
        things += [(foe.x, foe.y, foe.picture()) for foe in self.foes + self.jammers]
        if self.nutz:
            things.append(self.nutz[:2] + (SQUIRREL,))
        if self.cage:
            things.append(self.cage + (CAGED[self.level.captive],))
        if self.shark:
            things.append((self.shark.x, self.shark.y, SHARK))
        view.buf = render(self.grid, self.across, self.doors, self.walls, self.x, self.y, self.angle, things, self.wide)
        if self.flash > 0:
            view.draw(ZAP_FLASH, W // 2 - 50, 122)
        view.draw(ZAP, W // 2 - 50, 152 if self.flash > 0 else 146)
        if self.mode == "bench":
            view.center(8, "SPEED TEST %d OF %d" % (self.round + 1, len(DETAILS)), YELLOW, 2)
        elif self.note_for > 0:
            view.caption(6, self.note, YELLOW, DARK)
        if self.boss and self.boss.state != "wait":
            view.rect(W // 2 - 104, 28, 204, 8, DARK)
            for part in range(1, 4):                    # his health: one bar for every part of the fight
                left = 0 if part < self.boss.part or self.won else self.boss.life if part == self.boss.part else self.boss.full
                view.rect(W // 2 - 170 + part * 68, 30, max(0, left) * 64 // self.boss.full, 4, BLUE if self.boss.shield else RED)
        if self.hurt > 0:
            view.rect(0, 0, W, 6, RED)
            view.rect(0, H - 6, W, 6, RED)
        out = [(0, view.buf)]
        state = (self.life, self.hurt > 0, int(self.charge), len(self.cards), len(self.friends), self.shark_rest > 0, self.shell, self.jammed,
                 self.nutz_rest > 0, self.wide, self.rate_text)
        if state != self.panel_shown:
            self.panel_shown = state
            self.show_panel(self.panel)
            out.append((W, self.panel.buf))
        return out

    def show_panel(self, p):
        p.fill(DARK)
        p.rect(0, 0, 2, H, GREEN)
        p.draw(PORTRAIT_HURT if self.hurt > 0 else PORTRAIT, 10, 6)
        p.center(74, "HEALTH", GRAY, 1, 41)
        p.center(84, "%d" % self.life, RED if self.life < 35 else GREEN, 3, 41)
        p.center(112, "JAMMED" if self.jammed else "CHARGE", RED if self.jammed else GRAY, 1, 41)
        p.center(122, "%d" % self.charge, RED if self.charge < 5 else YELLOW, 3, 41)
        for x, card in ((12, "k"), (46, "q")):
            if card in self.cards:
                p.draw(CARD_ICONS[card], x, 150)
            else:
                p.rect(x, 163, 24, 1, GRAY)
        if "sharky" in self.friends:
            p.draw(ICONS["sharky"], 6, 169)
            text, color = ("JAM", RED) if self.jammed else ("WAIT", GRAY) if self.shark_rest > 0 else ("READY", GREEN)
            p.center(196, text, color, 1, 17)
        if "turtle" in self.friends:
            p.draw(ICONS["turtle"], 33, 169)
            for i in range(SHELL):
                p.rect(35 + i * 7, 196, 5, 6, GREEN if i < self.shell else GRAY)
        if "nutz" in self.friends:
            p.draw(ICONS["nutz"], 58, 169)
            p.rect(62, 196, 12, 6, GRAY if self.nutz_rest > 0 else GREEN)
        p.center(210, "%s P/S %dR" % (self.rate_text, W // self.wide), GRAY, 1, 41)

    def show_title(self, s):
        s.fill(DARK)
        s.draw(PORTRAIT, 22, 14)
        s.text(104, 22, "PWN THE BUNKER", GREEN, 4)
        s.text(104, 60, "EVIL TWIN LOCKED UP YOUR CREW", GRAY, 2)
        s.center(98, "%s LEVEL %d: %s %s" % ("<" if self.chosen else " ", self.chosen + 1, LEVELS[self.chosen].name,
                                             ">" if self.chosen + 1 < self.reached else " "), YELLOW, 2)
        s.center(124, "A: PLAY", WHITE, 2)
        s.center(148, "DOWN: SPEED TEST (%d SECONDS)" % (SWEEP * len(DETAILS)), WHITE, 2)
        s.center(184, "D-PAD MOVES. A FIRES AND OPENS DOORS. DOWN + A CALLS SHARKY.", GRAY)
        s.center(200, "B PAUSES AND SHOWS THE MAP. HERE IT EXITS.", GRAY)

    def show_skill(self, s):
        s.fill(DARK)
        s.center(14, "CHOOSE YOUR DIFFICULTY", GREEN, 3)
        for i, (name, *_) in enumerate(SKILLS):
            if i == self.skill:
                s.rect(140, 56 + i * 32, 200, 28, rgb(44, 52, 66))
            s.center(60 + i * 32, name, YELLOW if i == self.skill else GRAY, 3)
        s.center(162, SKILLS[self.skill][4], WHITE)
        s.center(182, "A: PLAY   B: BACK", WHITE, 2)
        s.center(206, "UP AND DOWN CHOOSE", GRAY)

    def goal(self):
        """The first thing on the level's list that isn't done yet."""
        if self.boss and self.boss.state != "wait":
            if self.boss.part == 2:
                return ["SHOOT THE ONE WITH", "THE YELLOW GLOW"]
            return ["SHOOT THE ANTENNA,", "THEN CALL SHARKY"] if self.jammed else ["SHARKY BREAKS HIS SHIELD,", "THEN SHOOT HIM"]
        done = set(self.cards)
        if not self.cage:
            done.add("cage")
        if not any(self.grid[i] == BLAST for i in self.locked):
            done.update(("blast", "jam"))
        elif not any(self.grid[i] == BLAST and self.is_jammed(i) for i in self.locked):
            done.add("jam")
        return next(lines for need, *lines in self.level.goals if need not in done)

    def show_pause(self, s):
        s.fill(DARK)
        tile = 9
        colors = {0: rgb(60, 64, 86), DOOR: rgb(90, 200, 255), GREEN_DOOR: rgb(70, 220, 100), PURPLE_DOOR: rgb(190, 90, 255),
                  BLAST: RED, SECRET: rgb(60, 64, 86), EXIT: GREEN}
        for cell in self.known:
            s.rect(8 + cell % self.across * tile, 16 + cell // self.across * tile, tile - 1, tile - 1,
                   YELLOW if cell in self.marked else colors.get(self.grid[cell], rgb(130, 124, 150)))
        for j in self.jammers:
            if self.cell(j) in self.known and j.state != "down":
                s.rect(10 + int(j.x) * tile, 18 + int(j.y) * tile, 4, 4, RED)
        x, y = 8 + int(self.x * tile), 16 + int(self.y * tile)
        s.rect(x - 2, y - 2, 5, 5, YELLOW)
        s.line(x, y, x + math.cos(self.angle) * 9, y + math.sin(self.angle) * 9, YELLOW)
        s.center(12, "PAUSED", GREEN, 3, 380)
        s.center(38, "LEVEL %d, %s" % (self.number + 1, SKILLS[self.skill][0]), GRAY, 1, 380)
        for i, text in enumerate(self.goal()):
            s.center(54 + i * 12, text, WHITE, 1, 380)
        s.center(84, "A: CONTINUE", WHITE, 2, 380)
        s.center(108, "DOWN: QUIT", WHITE, 2, 380)
        s.center(142, "< %d RAYS >" % (W // self.wide), YELLOW, 2, 380)
        s.center(172, "DOWN + A CALLS SHARKY" if "sharky" in self.friends else "FEWER RAYS ARE FASTER", GRAY, 1, 380)
        s.center(194, "HOLD B 2 SECONDS TO EXIT", GRAY, 1, 380)

    def show_over(self, s):
        s.fill(DARK)
        s.center(40, "EVIL TWIN'S CREW GOT YOU", RED, 3)
        s.center(110, "A: TRY AGAIN", WHITE, 2)
        s.center(134, "B: BACK TO TITLE", WHITE, 2)
        s.center(180, "YOU KEEP YOUR CARDS, AND BEATEN ENEMIES STAY DOWN.", GRAY)

    def show_ending(self, s):
        s.fill(DARK)
        s.center(10, "EVIL TWIN IS BEATEN", GREEN, 3)
        s.center(40, "YOUR WHOLE CREW IS FREE", WHITE, 2)
        for i, who in enumerate(("sharky", "turtle", "nutz")):      # each above the level where you freed him
            s.draw(BIG[who], 76 + i * 96, 76)
        s.draw(PORTRAIT, 352, 60)
        clock = ["%d:%02d" % (t // 60, t % 60) if t else "--" for t in self.times]
        for i, text in enumerate(clock):
            s.center(132, "LEVEL %d" % (i + 1), GRAY, 1, 96 + i * 96)
            s.center(143, text, YELLOW, 2, 96 + i * 96)
        if all(self.times):
            total = sum(self.times)
            s.center(167, "BEST TIMES TOGETHER ON %s: %d:%02d" % (SKILLS[self.skill][0], total // 60, total % 60), WHITE, 2)
        else:
            s.center(170, "CLEAR ALL %d LEVELS ON %s TO SEE YOUR TOTAL TIME" % (len(LEVELS), SKILLS[self.skill][0]), GRAY)
        s.center(196, "A: BACK TO TITLE", WHITE, 2)

    def show_clear(self, s):
        if self.boss:
            return self.show_ending(s)
        s.fill(DARK)
        s.draw(PORTRAIT, 18, 20)
        s.draw(BIG[self.level.captive], 34, 100)
        s.text(120, 26, "LEVEL %d CLEARED" % (self.number + 1), GREEN, 3)
        s.text(120, 56, "%s IS ON YOUR TEAM" % NAMES[self.level.captive], WHITE, 2)
        beaten = sum(f.state == "down" for f in self.foes)
        for i, (name, value) in enumerate((("TIME", "%d:%02d" % (self.time // 60, self.time % 60)),
                                           ("ENEMIES BEATEN", "%d OF %d" % (beaten, len(self.foes))),
                                           ("SECRETS", "%d OF %d" % (self.secrets, self.total_secrets)),
                                           ("TIMES DOWN", "%d" % self.downs))):
            s.text(90, 96 + i * 20, name, GRAY, 2)
            s.text(310, 96 + i * 20, value, YELLOW, 2)
        s.center(194, "A: NEXT LEVEL   B: TITLE" if self.number + 1 < len(LEVELS) else "A: BACK TO TITLE", WHITE, 2)

    def show_results(self, s):
        s.fill(DARK)
        s.center(10, "SPEED TEST RESULTS", GREEN, 3)
        s.text(24, 46, "RAYS  PICTURES/S  DRAW  SEND  WORST", GRAY, 2)
        for i, d in enumerate(DETAILS):
            n, rules, draw, send, worst = self.stats.get(("bench", d)) or (1, 0, 0, 0, 0)
            total = rules + draw + send
            s.text(24, 70 + i * 24, "%4d  %10.1f  %4.0f  %4.0f  %5.0f" % (
                W // d, n / max(total, n / FPS), draw / n * 1000, send / n * 1000, worst * 1000), WHITE, 2)
        s.center(174, "DRAW, SEND AND WORST ARE MILLISECONDS PER PICTURE.", GRAY)
        s.center(194, "A: BACK TO TITLE", WHITE, 2)

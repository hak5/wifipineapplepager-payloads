"""The screens of the game: title, guide, flight, pause, the end of a mission and the speed test."""
import math
import time

from flight import A, B, DOWN, FPS, REACHED, HULL, LEFT, MISSIONS, POINTS, RELOAD, RIGHT, TAU, Flight, glide, pilot
from gfx import Surface, rgb, sprite_from_grid, sprite_from_text
from view import EYE_X, EYE_Y, FLASH, H, TRACER, W, View, run

WHITE, YELLOW, GREEN, RED, GREY, INK = (rgb(*c) for c in (
    (244, 248, 244), (255, 206, 60), (64, 255, 140), (255, 84, 70), (150, 168, 176), (10, 20, 26)))
TEST = 8                                    # seconds for each half of the speed test
NAMES = {1: "480", 2: "240"}                # columns drawn across the screen
DISH, REACH = 23, 900.0                     # the radar: its radius in pixels, and how far it sees
WARN = run((255, 84, 70))
COLORS = {"k": rgb(12, 14, 16), "G": rgb(70, 210, 90), "g": rgb(24, 120, 54), "N": rgb(120, 255, 170), "O": rgb(134, 146, 88),
          "o": rgb(82, 92, 52), "Y": rgb(255, 204, 50), "y": rgb(200, 136, 26), "W": rgb(240, 244, 240), "S": rgb(150, 164, 174),
          "s": rgb(74, 86, 94), "P": rgb(190, 90, 255), "R": rgb(222, 54, 62), "T": rgb(214, 186, 112), "t": rgb(170, 138, 78)}
FACE = sprite_from_text([                                   # Tac-Pine
    "......G..G....", "...G.gG.GG.G..", "...gGgGGGgGg..", "....gGgGgGg...", "....oOOOOOo...", "...oOOOOOOOsN.", "..oOOOOOOOOsN.",
    "..oOOOOOOOOOo.", "..ookkkkkkkko.", "..sYyYkYYYky..", "..sYYyWkYkWy..", "..oyYYWkYWky..", "..oYyYYyYYyY..", "...ssssssssk..",
    "...sSkSkSkSs..", "....ssssssss.."], COLORS)
NUTZ = sprite_from_text([                                   # your gunner in mission 2
    "..F.......F..", ".FFF.TTT.FFF.", ".FfTTTTTTTfF.", "..TTtTTTtTT..", "..TttttttttT.", "..FFFFFFFFF..", ".FFkkFFFkkFF.",
    ".FkWWkFkWWkF.", ".FkWkkkkWkkF.", ".FFkkFFFkkFF.", ".wwwwkkkwwww.", "..wwwwkwwww..", "...wwYYYww...", "....wYYYw...."],
    dict(COLORS, F=rgb(196, 116, 52), f=rgb(140, 76, 36), T=rgb(134, 146, 88), t=rgb(82, 92, 52), w=rgb(244, 224, 188)))
TRUCKS = sprite_from_text(["....TTTTTT", "OO.TTTTTTT", "OOOTTTTTTT", "OOOTTTTTTT", "ooottttttt", ".kk...kk.."], COLORS)
TRAINS = sprite_from_text(["S......SSS", "S.....SSSS", "SSSSSSSsSS", "SSSSSSSSSS", "ssssssssss", ".kk.kk.kk."], COLORS)
TITLES = ("THE FRONT", "THE CONVOY", "THE AIRSHIP")
SHIPS = sprite_from_text(["...SSSSSSS..P", ".SSSSSSSSSSPP", "SSSSSSSSSSSSP", ".sssssssssssP", "...ssskss...."], COLORS)
TWINS = sprite_from_text(["PPPPPPPPPPP", "..k.PPP.k..", "PPPPPPPPPPP", "..k.PPP.k..", "PPPPPPPPPPP", "....k.k...."], COLORS)
SCOUTS = sprite_from_text(["RRRRRRRRRRR", "..s.PPP.s..", "..s.PPP.s..", "RRRRPPPRRRR", "....k.k...."], COLORS)
BALLOONS = sprite_from_text([".TTTT.", "TTTTTT", "TTPPTT", "tttttt", ".tttt.", "..kk..", "..RR.."], COLORS)


def dish():
    """The round face of the radar."""
    size = DISH * 2 + 1
    grid = [[None] * size for _ in range(size)]
    for y in range(size):
        for x in range(size):
            far = math.hypot(x - DISH, y - DISH)
            if far <= DISH + 0.3:
                ring = far > DISH - 1 or abs(far - DISH / 2) < 0.5
                grid[y][x] = rgb(70, 130, 90) if ring else rgb(24, 64, 46) if abs(x - DISH) < DISH - y else rgb(14, 40, 30)
    return sprite_from_grid(grid)


def nose():
    """The front of your own plane, seen from the seat: engine cover and two guns."""
    wide, tall = 220, 46
    grid = [[None] * wide for _ in range(tall)]
    for x in range(wide):
        dx = (x + 0.5 - wide / 2) / (wide / 2)
        top = tall * (1 - math.sqrt(1 - dx * dx) * 0.82)
        shine = max(0.0, 1 - abs(dx + 0.28) * 1.1)
        for y in range(math.ceil(top), tall):
            light = 50 * shine * (1 - (y - top) / tall * 0.6)
            base = (58, 84, 48) if y - top < 2 else (74 + light, 104 + light, 58 + light * 0.7)
            seam = 0.7 if abs(abs(dx) - 0.52) < 0.008 or y == tall - 12 and abs(dx) < 0.9 else 1
            grid[y][x] = rgb(*(int(c * seam) for c in base))
    for side in (-1, 1):                                    # the guns get narrower towards the front
        for y in range(tall):
            half = 3 + y * 5 // tall
            mid = wide // 2 + side * (21 + y * 14 // tall)
            for x in range(mid - half, mid + half + 1):
                level = 46 + 70 * max(0, 1 - abs((x - mid + half) / (half * 2) - 0.35) * 2.2)
                if y % 9 == 4 and y > 8:
                    level *= 0.6
                grid[y][x] = rgb(int(level), int(level), int(level * 1.08))
    return sprite_from_grid(grid)


def sight(color):
    """The ring and cross of the gun sight."""
    grid = [[None] * 37 for _ in range(37)]
    for i in range(96):
        a = i * TAU / 96
        grid[int(18.5 + 17 * math.sin(a))][int(18.5 + 17 * math.cos(a))] = color
    for i in list(range(1, 11)) + list(range(26, 36)):
        grid[18][i] = grid[i][18] = color
    return sprite_from_grid(grid)


class Plate:
    """A part of the screen that is painted only when what it shows has changed."""

    def __init__(self, w, h):
        self.face, self.key, self.cols = Surface(w, h), None, []

    def show(self, target, x, y, key, paint):
        face, n = self.face, self.face.h * 2
        if key != self.key:
            self.key = key
            face.fill(INK)
            paint(face, *key)
            if face.w > face.h * 3:                         # wide and flat: kept as rows, else as columns
                self.cols = [bytes(face.buf[i::n]) for i in range(n)]
            else:
                self.cols = [bytes(face.buf[i:i + n]) for i in range(0, len(face.buf), n)]
        o, across, buf = (x * H + H - y - face.h) * 2, H * 2, target.buf
        if face.w > face.h * 3:
            for i, row in enumerate(self.cols):
                buf[o + i:o + i + face.w * across - across + 1:across] = row
        else:
            for col in self.cols:
                buf[o:o + n] = col
                o += across


class Game:
    def __init__(self, kept=()):
        self.view = View()
        self.nose, self.sights, self.dish = nose(), (sight(WHITE), sight(YELLOW)), dish()
        self.bar, self.plate = Plate(W, 13), Plate(88, 40)
        self.parts = [0.0, 0.0, 0.0, 0.0]                   # seconds spent on sky, ground, planes and the rest
        self.best = (list(kept) + [0] * 4)[:4]              # best score of each mission, and of all three in a row
        self.run = None                                     # the scores of a run through all missions, from mission 1
        self.new_total = False                              # the run just finished set a new best total
        self.mission = 0                                    # the one chosen on the title screen
        self.new_best = False
        self.flight = Flight(3)
        self.mode, self.quit, self.since = "title", False, 0
        self.numbers = {1: [0, 0.0, 0.0, 0.0, 0.0], 2: [0, 0.0, 0.0, 0.0, 0.0]}     # pictures, rules, drawing, sending, worst
        self.real = {}                                      # pictures a second in the speed test, by detail
        self.detail = 2

    def keep(self):
        """The numbers that are saved between games."""
        return list(self.best)

    def bank(self):
        """Keeps the score, also when a mission is left early. True if it's a new best."""
        f = self.flight
        if self.mode in ("play", "pause") and f.score > self.best[f.mission]:
            self.best[f.mission] = f.score
            return True
        return False

    def go(self, mode):
        self.mode, self.since = mode, 0

    def demo(self, keys):
        """Flies by itself, and nothing can go wrong: behind the menus and in the speed test."""
        f = self.flight
        if f.state != "fly" or f.over or f.t > 5000 or f.mission != self.mission and self.mode != "test":
            f = self.flight = Flight(3, 0 if self.mode == "test" else self.mission)
        f.safe = 9
        f.step(pilot(f) & keys)

    # ---- one step ------------------------------------------------------------------------------------------
    def update(self, held, pressed):
        self.since += 1
        f = self.flight
        if self.mode == "title":
            self.demo(~A)
            if self.since < 8:
                return []
            if pressed & A:
                self.go("guide")
                return ["click"]
            if pressed & (LEFT | RIGHT):
                self.mission = (self.mission + (1 if pressed & RIGHT else -1)) % len(MISSIONS)
                return ["click"]
            if pressed & DOWN:
                self.flight, self.detail = Flight(3), self.view.wide
                self.real, self.view.wide = {}, 2
                self.test_from, self.test_count = time.monotonic(), 0
                self.go("test")
                return ["click"]
            if pressed & B:
                self.quit = True
        elif self.mode == "guide":
            if self.since > 8 and pressed & A:
                if self.mission == 0 or self.run is None or len(self.run) != self.mission:
                    self.run = [] if self.mission == 0 else None
                self.flight = Flight(None, self.mission)
                self.new_total = False                      # only the run that ends with this flight can set it
                self.flight.gun = 10                        # the same press must not fire
                self.go("play")
                return ["start"]
            if self.since > 8 and pressed & B:
                self.go("title")
        elif self.mode == "play":
            if pressed & B:
                self.go("pause")
                return ["click"]
            sounds = f.step(held)
            if f.over:
                self.new_best = self.bank()
                if f.over == "won" and self.run is not None and len(self.run) == f.mission:
                    self.run.append(f.score)
                    self.new_total = len(self.run) == len(MISSIONS) and sum(self.run) > self.best[3]
                    if self.new_total:                      # saved right away, whatever is pressed next
                        self.best[3] = sum(self.run)
                self.go(f.over)
                return ["win" if f.over == "won" else "over"]
            return sounds
        elif self.mode == "pause":
            if pressed & (LEFT | RIGHT):
                self.view.wide = 3 - self.view.wide
                return ["click"]
            if pressed & (A | B):
                self.go("play")
                f.gun = 8
            elif pressed & DOWN:
                self.bank()
                self.go("title")
        elif self.mode == "test":
            if pressed & B:
                self.view.wide = self.detail
                self.go("title")
                return []
            self.demo(-1)
        elif self.mode == "won" and f.mission + 1 == len(MISSIONS) and self.since > 20 and pressed & (A | B):
            self.go("end")
            return ["end"]
        elif self.since > 20 and pressed & ((A | B) if self.mode in ("won", "lost") else -1):
            # won and lost: only A and B, so a player still steering doesn't skip them; the end and the speed test: any key
            on = pressed & A and (self.mode == "lost" or self.mode == "won" and f.mission + 1 < len(MISSIONS))
            if on and self.mode == "won":
                self.mission = f.mission + 1
            self.go("guide" if on else "title")
        return []

    def measured(self, mode, rules, drawing, sending):
        """Called after every picture with the seconds each part took."""
        if mode not in ("play", "test"):
            return
        n = self.numbers[self.view.wide]
        for i, part in enumerate((1, rules, drawing, sending)):
            n[i] += part
        n[4] = max(n[4], rules + drawing + sending)
        if mode == "test":
            self.test_count += 1
            gone = time.monotonic() - self.test_from
            if gone > TEST:
                self.real[self.view.wide] = self.test_count / gone
                if self.view.wide == 2:
                    self.view.wide, self.flight = 1, Flight(3)          # the same flight again, sharper
                    self.test_from, self.test_count = time.monotonic(), 0
                else:
                    self.view.wide = self.detail
                    self.go("results")

    def report(self):
        out = []
        for wide in (2, 1):
            n, rules, drawing, sending, worst = self.numbers[wide]
            if n:
                each = [v * 1000 / n for v in (rules, drawing, sending)]
                out.append("%s columns: %.1f pictures/s, %.0f ms per picture (rules %.1f, draw %.1f, send %.1f), worst %.0f, %d drawn" % (
                    NAMES[wide], min(FPS, 1000 / max(0.1, sum(each))), sum(each), *each, worst * 1000, n))
        drawn = self.numbers[1][0] + self.numbers[2][0]
        if drawn:
            out.append("drawing: sky %.1f, ground %.1f, planes %.1f, the rest %.1f ms" % tuple(v * 1000 / drawn for v in self.parts))
        return out

    # ---- drawing -------------------------------------------------------------------------------------------
    def draw(self):
        v = self.view
        if self.mode == "results":
            v.fill(INK)
            v.center(20, "SPEED TEST", YELLOW, 3)
            for i, wide in enumerate((2, 1)):
                v.center(72 + i * 34, "%s COLUMNS  %.1f PICTURES A SECOND" % (NAMES[wide], self.real.get(wide, 0)), WHITE, 2)
            v.center(150, "THE FULL REPORT IS SHOWN AFTER YOU EXIT", GREY)
            v.center(190, "PRESS A", GREEN, 2)
        elif self.mode == "guide":
            self.guide(v)
        elif self.mode in ("won", "lost"):
            self.ending(v, self.flight)
        elif self.mode == "end":
            self.the_end(v)
        else:
            self.scene()
        return v.buf

    def guide(self, v):
        v.fill(INK)
        v.center(8, "MISSION %d: %s" % (self.mission + 1, TITLES[self.mission]), YELLOW, 2)
        for i, (name, text) in enumerate(((
                ("6 SCOUTS", "GET BEHIND THEM AND FIRE"), ("3 BALLOONS", "SHOOT THEM, DON'T HIT THEM"),
                ("THEN", "LAND AT YOUR AIRFIELD"), ("", ""),
                ("UP DOWN", "CLIMB AND DIVE"), ("LEFT RIGHT", "BANK AND TURN"), ("A", "FIRE. HOLD IT FOR A BURST"),
                ("BEHIND YOU", "TURN HARD TO SPOIL THEIR AIM"), ("YELLOW GATES", "SHOW THE WAY DOWN TO THE STRIP")), (
                ("3 SCOUTS", "ONE AT A TIME"), ("6 TRUCKS", "DIVE, FIRE, PULL UP"),
                ("1 TRAIN", "STOP IT BEFORE THE BRIDGE"), ("", ""),
                ("WAGONS", "SHOOT ALL 4 FIRST, THEN THE ENGINE"), ("GUNS", "DON'T FLY STRAIGHT, THEY TAKE AIM"),
                ("NUTZ", "FIRES AT SCOUTS BEHIND YOU"), ("RELOADING", "TAKES NUTZ HALF A MINUTE"),
                ("THEN", "LAND BETWEEN THE LAMPS")), (
                ("1 AIRSHIP", "STOP IT BEFORE IT REACHES HOME"), ("4 ENGINES", "SHOOT THEM, THE GAS BAG BURNS"),
                ("1 TRIPLANE", "EVIL TWIN HIMSELF, 10 HITS"), ("", ""),
                ("ITS GUNNERS", "FIRE TO THE SIDES AND BELOW"), ("SAFE", "FROM AHEAD, BEHIND OR ABOVE"),
                ("2 SCOUTS", "GUARD IT, ONE AT A TIME"), ("NUTZ", "IS YOUR REAR GUNNER AGAIN"),
                ("THEN", "LAND AT SUNRISE")))[self.mission]):
            y = 36 + i * 16 - (i > 3) * 8
            v.text(186 - len(name) * 6, y, name, GREEN)
            v.text(200, y, text, WHITE)
        if self.mission < 2:
            v.draw(SCOUTS, 90, 37)
        if self.mission == 2:
            v.draw(SHIPS, 89, 37)
            v.draw(TWINS, 90, 69)
            v.draw(SCOUTS, 90, 125)
            v.draw(NUTZ, 128, 137)
        elif self.mission:
            v.draw(TRUCKS, 90, 53)
            v.draw(TRAINS, 90, 69)
            v.draw(NUTZ, 128, 121)
        else:
            v.draw(BALLOONS, 92, 52)
        v.center(196, "A START    B BACK", GREY, 2)

    def ending(self, v, f):
        v.fill(INK)
        won, valley, last = f.over == "won", f.mission == 1, f.mission + 1 == len(MISSIONS)
        v.center(14, "MISSION COMPLETE!" if won else "MISSION FAILED" if f.why else "SHOT DOWN", GREEN if won else RED, 3)
        trains = [c for c in f.convoy if c.kind != "truck"]
        if won:
            lines = ["LANDED +%d" % POINTS["land"], "LIVES %d  +%d" % (f.lives, f.lives * POINTS["life"]),
                     "PLANE %d OF %d  +%d" % (f.hull, HULL, f.hull * POINTS["hull"])]
            if valley:
                lines.insert(0, "THE TRAIN GOT AWAY" if f.away else "TRAIN STOPPED")
            if f.mission == 2:
                lines.insert(0, "EVIL TWIN BAILED OUT")
        elif f.why == "ship":
            lines = ["THE AIRSHIP", "REACHED YOUR AIRFIELD"]
        elif f.mission == 2:
            lines = ["ENGINES LEFT %d" % len(f.pods()) if f.ship and f.ship.state == "fly" else "AIRSHIP DOWN",
                     "EVIL TWIN BAILED OUT" if self.twin_beaten(f) else "EVIL TWIN GOT AWAY"]
        elif valley:
            lines = ["SCOUTS LEFT %d" % f.scouts_left(), "TRUCKS LEFT %d" % (len(f.convoy) - len(trains)),
                     "THE TRAIN GOT AWAY" if f.away else "WAGONS LEFT %d" % max(0, len(trains) - 1) if trains else "TRAIN STOPPED"]
        else:
            lines = ["SCOUTS LEFT %d" % f.scouts_left(), "BALLOONS LEFT %d" % len(f.balloons)]
        for i, line in enumerate(lines):
            v.center(88 - len(lines) * 10 + i * 20, line, WHITE, 2)
        v.center(138, "SCORE %06d" % f.score, YELLOW, 2)
        v.center(160, "NEW BEST!" if self.new_best else "BEST %06d" % self.best[f.mission], GREEN if self.new_best else GREY, 2)
        v.center(196, "A: TRY AGAIN    B: TITLE" if not won else "PRESS A" if last else "A: NEXT MISSION    B: TITLE", GREY, 2)

    @staticmethod
    def twin_beaten(f):
        """Evil Twin came and bailed out: he isn't still to come, and isn't flying."""
        return f.twin_sent and "twin" not in f.coming and not any(s.kind == "twin" and s.do != "fall" for s in f.scouts)

    def the_end(self, v):
        v.fill(INK)
        v.center(12, "ALL MISSIONS FLOWN!", YELLOW, 3)
        run = self.run if self.run and len(self.run) == len(MISSIONS) else None
        if run:
            for i, score in enumerate(run):
                v.text(96, 54 + i * 18, "%d %s" % (i + 1, TITLES[i]), WHITE, 2)
                v.text(310, 54 + i * 18, "%06d" % score, WHITE, 2)
            v.center(116, "TOTAL %06d" % sum(run), YELLOW, 2)
        else:
            v.center(64, "FLY ALL THREE IN A ROW,", WHITE, 2)
            v.center(86, "FROM MISSION 1, FOR A TOTAL", WHITE, 2)
        v.center(140, "NEW BEST TOTAL!" if self.new_total else "BEST TOTAL %06d" % self.best[3], GREEN if self.new_total else GREY, 2)
        v.draw(TWINS, 150, 170)
        v.text(170, 170, "EVIL TWIN WILL BE BACK...", GREY)
        v.center(196, "PRESS A", GREY, 2)

    def scene(self):
        v, f, clock = self.view, self.flight, time.monotonic
        begin = clock()
        v.go_to(f.mission)
        v.look(f.me)
        v.backdrop()
        v.sky()
        sky = clock()
        v.ground()
        ground = clock()
        side, far = f.approach()
        if f.all_clear() and f.state == "fly":
            v.gates(side or (1 if f.me.z > 0 else -1))
        for x, z in f.wrecks:
            v.wreck(x, z)
        for x, y, z in f.chutes:
            v.chute(x, y, z)
        for p in sorted(f.scouts + f.balloons + f.convoy + f.passed + ([f.ship] if f.ship else []), key=f.me.far, reverse=True):
            at = (v.balloon(p) if p.kind == "balloon" else v.plane(p) if p.kind in ("scout", "twin") else
                  v.airship(p) if p.kind == "airship" else v.vehicle(p))
            if at and p.kind != "airship" and getattr(p, "fired", 0) and getattr(p, "do", "") == "meet":         # its shots fly past you
                for way in (-1, 1):
                    v.post(at, (at[0] + way * 190, H + 20), 1, TRACER)
        v.puffs(f.puffs)
        planes = clock()
        self.overlay(v, f, side, far)
        if self.mode in ("play", "test"):
            for i, part in enumerate((sky - begin, ground - sky, planes - ground, clock() - planes)):
                self.parts[i] += part

    def title(self, y, text, color, size):
        """Text that can be read on any background."""
        self.view.center(y + size // 2, text, INK, size, EYE_X + size // 2)
        self.view.center(y, text, color, size)

    def overlay(self, v, f, side, far):
        """Everything in front of the scene: menu, cockpit and messages."""
        if self.mode == "title":
            self.title(30, "PROBE THE SKIES", YELLOW, 5)
            v.rect(0, 162, W, 60, INK)
            v.center(167, "< MISSION %d: %s >" % (self.mission + 1, TITLES[self.mission]), GREEN, 2)
            v.center(188, "BEST %06d" % self.best[self.mission] + ("    BEST TOTAL %06d" % self.best[3] if self.best[3] else ""), YELLOW)
            v.center(204, "LEFT RIGHT: CHOOSE    A: GO    DOWN: SPEED TEST    B: EXIT", WHITE)
            return
        me = f.me
        self.cockpit(f)
        heading = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")[int(me.heading / TAU * 8 + 0.5) % 8]
        self.bar.show(v, 0, 0, (int(me.y) // 5 * 5, f.low and f.t % 12 < 8, f.score, heading, f.scouts_left(), len(f.balloons),
                                 f.mission, *self.counts(f)), self.paint_bar)
        if self.mode == "test":
            v.center(24, "SPEED TEST, %s COLUMNS" % NAMES[v.wide], INK)
            return
        self.plate.show(v, 4, 178, (f.lives, f.hull, f.nutz, 1 + (RELOAD - f.reload) * 13 // RELOAD), self.paint_plate)
        self.radar(f)
        if f.hurt:
            for box in ((0, 13, W, 5), (0, H - 5, W, 5), (0, 13, 5, H), (W - 5, 13, 5, H)):
                v.rect(*box, RED)
        if self.mode == "pause":
            v.rect(90, 60, 300, 100, INK)
            v.center(68, "PAUSED", YELLOW, 2)
            v.center(92, "A: FLY ON", GREEN, 2)
            v.center(116, "LEFT RIGHT: DETAIL, %s COLUMNS" % NAMES[v.wide], WHITE)
            v.center(130, "DOWN: LEAVE TO THE TITLE", WHITE)
            v.center(144, "HOLD B: EXIT", GREY)
            return
        if f.state != "fly":
            if f.state == "landed":
                self.title(40, "WELCOME HOME", GREEN, 2)
            else:
                self.title(40, "YOU'RE HIT!" if f.state == "fall" else "%d LEFT" % f.lives if f.lives else "", RED, 2)
            return
        behind = f.behind()
        if f.low:
            self.title(40, "PULL UP", RED, 2)
        elif behind:
            self.title(40, "BEHIND YOU! TURN HARD", RED, 2)
        elif f.lock > 50:
            self.title(40, "GUNS TAKE AIM! TURN", RED, 2)
        elif f.note_for:
            self.title(40, f.note, YELLOW if f.note in ("TRAIN NEAR THE BRIDGE!", "THE TRAIN GOT AWAY", "THE AIRSHIP IS NEAR YOUR AIRFIELD!", "EVIL TWIN IS HERE!") else GREEN, 2)
        elif f.all_clear():
            high = abs(me.x) < 300 and me.y > glide(abs(me.z) - 200) + 95
            self.title(40, "ON THE WAY IN" if side else "GO LOWER" if high else "FLY HOME AND LAND", GREEN if side else YELLOW, 2)
        if behind:
            x = EYE_X + (1 if me.seen(behind)[0] > 0 else -1) * 90
            v.shape(((x - 14, 148), (x + 14, 148), (x, 170)), WARN)
            if behind.fired:                                # its shots overtake you
                for way in (-1, 1):
                    v.post((EYE_X + way * 225, H), (EYE_X + way * (60 + behind.fired * 12), EYE_Y + 12), 1.5, TRACER)
        goal = f.goal()
        if goal and not behind:
            self.pointer(f, goal)

    def counts(self, f):
        if f.mission == 2:
            return len(f.pods()), max(0, int(f.ship.home() - REACHED) // 100 * 100) if f.ship and f.ship.state == "fly" else -1
        return f.convoy_left()

    def paint_bar(self, s, height, low, score, heading, scouts, balloons, mission, trucks, train):
        s.text(6, 3, "HEIGHT %d" % height, RED if low else WHITE)
        s.text(90, 3, "SCORE %06d" % score, YELLOW)
        s.center(3, heading, WHITE)
        if mission == 2:
            s.draw(SCOUTS, 292, 4)
            s.text(307, 3, "x%d" % scouts, WHITE)
            s.draw(SHIPS, 336, 4)
            if train >= 0:
                s.text(352, 3, "x%d  HOME IN %dM" % (trucks, train), RED if train < 600 else WHITE)
            else:
                s.text(352, 3, "DOWN", GREEN)
            return
        valley = mission
        if valley:
            for i, (pic, count) in enumerate(((SCOUTS, scouts), (TRUCKS, trucks), (TRAINS, train))):
                s.draw(pic, 334 + i * 48, 4)
                s.text(349 + i * 48, 3, "x%d" % count, WHITE)
            return
        s.draw(SCOUTS, 384, 4)
        s.text(399, 3, "x%d" % scouts, WHITE)
        s.draw(BALLOONS, 434, 3)
        s.text(444, 3, "x%d" % balloons, WHITE)

    def paint_plate(self, s, lives, hull, nutz, ready):
        s.draw(FACE, 4, 3)
        s.text(22, 6, "x%d" % lives, WHITE, 2)
        if nutz:                                            # the bar fills while Nutz reloads
            s.draw(NUTZ, 54, 5)
            s.rect(70, 5, 5, 14, rgb(40, 52, 58))
            s.rect(70, 19 - ready, 5, ready, GREEN if ready == 14 else YELLOW)
        for i in range(HULL):
            s.rect(5 + i * 10, 26, 8, 9, (RED if hull < 4 else YELLOW if hull < 6 else GREEN) if i < hull else rgb(40, 52, 58))

    def radar(self, f):
        v, me = self.view, f.me
        cx, cy = W - DISH - 6, H - DISH - 4
        v.draw(self.dish, cx - DISH, cy - DISH)
        s, c = math.sin(me.heading), math.cos(me.heading)
        dots = [(0, 0, GREEN, 3)] + [(b.x, b.z, YELLOW, 3) for b in f.balloons] + [(p.x, p.z, RED, 3) for p in f.scouts if p.do != "fall"]
        dots[1:1] = [(c.x, c.z, YELLOW if c.kind == "truck" else WHITE, 3) for c in f.convoy]
        if f.ship:
            dots.insert(1, (f.ship.x, f.ship.z, WHITE, 5))
        for x, z, color, size in dots:
            x, z = x - me.x, z - me.z
            right, ahead = (x * c - z * s) / REACH * DISH, (x * s + z * c) / REACH * DISH
            far = math.hypot(right, ahead)
            if far > DISH - 2:                              # out of reach: on the edge
                right, ahead = right * (DISH - 2) / far, ahead * (DISH - 2) / far
            v.rect(cx + int(right) - 1, cy - int(ahead) - 1, size, size, color)
        v.rect(cx, cy - 1, 1, 3, WHITE)

    def pointer(self, f, goal):
        """An arrow at the edge of the screen when there is nothing to aim at in sight."""
        for p in [goal] + [s for s in f.scouts if s.do != "fall" and f.me.far(s) < 400]:
            x, y, z = f.me.seen(p)
            if z > 0 and abs(x) < z * 0.78 and abs(y) < z * 0.36:
                return
        x, y, z = f.me.seen(goal)
        if z <= 0 or abs(x) > abs(y):
            way = 1 if x > 0 else -1
            edge = EYE_X + way * (W // 2 - 10)
            self.view.shape(((edge, EYE_Y), (edge - way * 18, EYE_Y - 14), (edge - way * 18, EYE_Y + 14)), FLASH)
        else:
            way, edge = (1, 20) if y > 0 else (-1, 168)
            self.view.shape(((EYE_X, edge), (EYE_X - 14, edge + way * 14), (EYE_X + 14, edge + way * 14)), FLASH)

    def cockpit(self, f):
        v = self.view
        lean = int(f.me.roll * 6)
        top = H - self.nose.h + 2 + (f.t % 2 if f.flash or f.hurt else 0)
        if f.flash:
            for side in (-1, 1):
                x = EYE_X + side * 21 + lean
                v.shape(((x - 1, top), (EYE_X + side * 2 - 1, EYE_Y), (EYE_X + side * 2 + 1, EYE_Y), (x + 1, top)), TRACER)
                v.shape(((x - 8, top), (x, top - 14), (x + 8, top), (x, top + 5)), FLASH)
        v.draw(self.nose, EYE_X - self.nose.w // 2 + lean, top)
        if f.state == "fly":
            v.draw(self.sights[f.target() is not None], EYE_X - 18, EYE_Y - 18)      # yellow when a shot would hit

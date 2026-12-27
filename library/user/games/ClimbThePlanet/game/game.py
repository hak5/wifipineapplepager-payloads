"""Climb the Planet: screens, drawing and scoring around stage.Stage.

Front ends call update(held, pressed) at 30 frames a second, show game.screen,
and play the names returned by update() as sounds.
"""
import math

import sprites as art
import stage as st
from gfx import Surface, art_path, load_art, rgb

HUD = 12
VIEW = 222 - HUD
INK, SKY = rgb(8, 12, 14), rgb(10, 16, 24)
GREEN, DGREEN = rgb(64, 255, 140), rgb(0, 96, 56)
GOLD, RED, GRAY = rgb(255, 200, 40), rgb(255, 64, 80), rgb(120, 138, 150)
WHITE, DARK, TAN = rgb(225, 240, 245), rgb(52, 60, 66), rgb(205, 180, 130)
OLIVE, DOLIVE = rgb(134, 146, 88), rgb(62, 72, 40)
CYAN, PURPLE, PINK = rgb(90, 220, 255), rgb(190, 90, 255), rgb(255, 120, 190)
TUNED = ((CYAN, rgb(20, 70, 90)), (GOLD, rgb(84, 64, 14)), (PINK, rgb(90, 34, 66)))     # channel colors: lit, dim


def scatter(seed=1337):
    """Repeatable pseudo-random picks, so the Pager's small Python needs no extra module."""
    def pick(n):
        nonlocal seed
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        return (seed >> 12) % n
    return pick


def build_background(level):
    s = Surface(st.W, st.H)
    hop, boss = level.pads, level.boss
    night = ((0, 4, 16), (0, 8, 24), (8, 12, 24), (8, 16, 32), (8, 20, 40), (8, 28, 48))
    storm = ((16, 4, 24), (16, 8, 32), (20, 12, 36), (20, 16, 40), (24, 20, 48), (28, 24, 56))
    fire = ((16, 0, 8), (24, 4, 12), (32, 8, 12), (44, 12, 14), (58, 18, 14), (74, 26, 16))
    for i, c in enumerate(fire if boss else storm if hop else night):      # sky, lighter near the ground
        s.rect(0, i * 82, st.W, 82, rgb(*c))
    pick = scatter()
    for _ in range(130):
        s.rect(pick(st.W), pick(330), 1, 1, (GRAY, DARK, WHITE)[pick(3)])
    x = 0
    while x < st.W:                                     # far treeline and hills
        h = int(34 + 14 * math.sin(x * 0.021) + 8 * math.sin(x * 0.11)) + pick(5)
        s.rect(x, 470 - h, 3, h, rgb(30, 10, 14) if boss else rgb(24, 20, 40) if hop else rgb(14, 30, 30))
        x += 3
    if boss:
        draw_city(s, pick)
    elif hop:
        draw_antennas(s, pick)
    else:
        draw_lattice(s)
    for lx, top, bottom in level.ladders:
        for y in range(top + 4, bottom, 6):
            s.rect(lx - 6, y, 12, 1, GOLD)
        s.rect(lx - 7, top, 2, bottom - top, rgb(170, 120, 24))
        s.rect(lx + 5, top, 2, bottom - top, rgb(170, 120, 24))
    for l, r, y in level.floors:
        s.rect(l, y, r - l, 2, OLIVE)
        if y == 470:
            s.rect(l, y + 2, r - l, st.H - y, DOLIVE)
            continue
        s.rect(l, y + 2, r - l, 3, DOLIVE)
        for x in range(l + 2, r - 4, 8):
            s.rect(x, y + 2, 4, 2, INK)
        s.rect(l, y + 5, r - l, 1, INK)
    for l, r, y, ch in level.pads:                      # where each pad will be, with its channel number
        for x in range(l, r, 6):
            s.rect(x, y, 2, 1, TUNED[ch][1])
        s.center(y + 3, str(st.CHANNELS[ch]), TUNED[ch][1], 1, (l + r) // 2)
    for l, r, y, ch in level.noise:                     # hazard stripes in the channel's color
        for x in range(l, r, 8):
            s.rect(x, y, 4, 3, TUNED[ch][0])
            s.rect(x + 4, y, 4, 3, INK)
    for x, y, _, _ in level.jammers:                    # jammer dishes
        s.rect(x - 6, y, 12, 3, GRAY)
        s.rect(x - 3, y + 3, 6, 2, PURPLE)
    cx, cy = level.cage
    s.rect(cx - 18, cy - 34, 38, 34, rgb(20, 24, 30))
    return s


def draw_lattice(s):
    steel, dim = rgb(40, 50, 60), rgb(28, 36, 46)
    for y in range(78, 470, 56):                        # tower lattice
        for x0, x1 in ((20, 160), (160, 320), (320, 460)):
            s.line(x0, y, x1, y + 56, dim)
            s.line(x1, y, x0, y + 56, dim)
    for x in (20, 160, 320, 460):
        s.rect(x - 2, 78, 4, 392, steel)
    s.rect(388, 18, 4, 60, steel)                       # mast with its warning light
    s.rect(384, 34, 12, 2, steel)
    s.rect(386, 14, 8, 5, RED)
    s.rect(176, 432, 92, 38, rgb(44, 54, 50))           # equipment shelter
    s.rect(172, 429, 100, 4, rgb(70, 82, 74))
    s.rect(250, 444, 12, 26, rgb(26, 32, 30))
    s.text(182, 438, "TAK THE", GREEN)
    s.text(185, 449, "PLANET!", GREEN)
    s.rect(188, 457, 1, 5, GREEN)
    s.rect(212, 457, 1, 8, GREEN)


def draw_city(s, pick):
    x = 0
    while x < st.W:                                     # dark skyline with a few lit windows
        w, h = 22 + pick(5) * 6, 60 + pick(120)
        s.rect(x, 470 - h, w, h, rgb(24, 8, 14))
        for y in range(476 - h, 462, 9):
            for wx in range(x + 4, x + w - 4, 7):
                if pick(5) == 0:
                    s.rect(wx, y, 3, 4, rgb(120, 76, 24))
        x += w + 3
    steel, dim = rgb(64, 36, 44), rgb(46, 22, 30)
    for x0, x1 in ((20, 200), (280, 460)):              # the last tower, twice as broad
        for y in range(78, 470, 56):
            s.line(x0, y, x1, y + 56, dim)
            s.line(x1, y, x0, y + 56, dim)
        for x in (x0, x1):
            s.rect(x - 2, 78, 5, 392, steel)
    s.rect(238, 10, 4, 68, steel)                       # the jamming mast
    for k in range(4):
        s.rect(226 + k * 3, 60 - k * 14, 28 - k * 6, 2, steel)
    s.rect(236, 6, 8, 5, RED)


def draw_antennas(s, pick):
    steel, dim = rgb(44, 40, 62), rgb(32, 28, 48)
    for x in (70, 230, 390):                            # three masts with panel antennas
        s.rect(x - 2, 30, 4, 440, steel)
        for y in range(40, 460, 14):
            s.line(x - 10, y, x + 10, y + 14, dim)
            s.line(x + 10, y, x - 10, y + 14, dim)
        s.rect(x - 10, 34, 1, 436, steel)
        s.rect(x + 10, 34, 1, 436, steel)
        for y in range(100, 440, 112):
            for side in (-24, 16):
                s.rect(x + side, y + 8, 8, 30, rgb(52, 48, 72))
                s.rect(x + side + 2, y + 11, 4, 24, rgb(38, 34, 56))
        s.rect(x - 1, 18, 2, 14, GRAY)
    for x in (140, 164, 300, 324):                      # server racks on the ground
        s.rect(x, 434, 20, 36, rgb(30, 30, 40))
        for y in range(437, 466, 5):
            s.rect(x + 2, y, 16, 3, rgb(44, 46, 58))
            s.rect(x + 3 + pick(5) * 2, y + 1, 1, 1, (GREEN, CYAN, GOLD)[pick(3)])


class Game:
    def __init__(self, best=0):
        self.screen = Surface(480, 222)
        self.bgs = [build_background(level) for level in st.LEVELS]
        self.big_pine = load_art(art_path("tacpine.txt"))
        self.faces = [load_art(art_path(name)) for name in ("sharky.txt", "turtle.txt", "nutz.txt")]
        self.pick = 0                                   # stage chosen on the title screen
        self.best = best
        self.mode, self.t = "title", 0
        self.stage, self.cam, self.hud, self.sparks = None, 0.0, None, []
        self.quit = False

    def start(self, loop=0, score=0, lives=3, number=0):
        self.stage = st.Stage(loop, score, lives, number)
        self.mode, self.t, self.hud, self.sparks = "play", 0, None, []
        self.cam = float(st.H - VIEW)

    def update(self, held, pressed, draw=True):
        self.t += 1
        s, sounds = self.stage, []
        if self.mode == "title":
            if pressed & st.A:
                self.start(number=self.pick)
                sounds = ["start"]
            elif pressed & (st.LEFT | st.RIGHT):
                self.pick = (self.pick + (1 if pressed & st.RIGHT else -1)) % len(st.LEVELS)
                sounds = ["points"]
            elif pressed & st.B:
                self.quit = True
        elif self.mode == "pause":
            if pressed & st.A:
                self.mode, self.hud = "play", None
            elif pressed & st.B:
                self.mode = "title"
        elif self.mode == "play":
            if pressed & st.B and s.state == "play":
                self.mode = "pause"
            else:
                was = s.channel()
                s.step(held, pressed)
                if s.level.pads and s.channel() != was:
                    sounds.append("hop")
                for e in s.events:
                    if isinstance(e, tuple):
                        if e[0] in ("smash", "bite"):
                            self.burst(e[1], e[2], CYAN)
                        elif e[0] == "hit":
                            self.burst(e[1], e[2], PURPLE)
                            self.burst(e[1], e[2] + 8, WHITE)
                        elif e[0] == "points":
                            self.sparks.append([s.x - 8, s.y - 34, 0, -0.7, 22, "100"])
                        sounds.append(e[0])
                    else:
                        sounds.append(e)
                        if e in ("die", "shell"):
                            self.burst(s.x, s.y - 12, RED if e == "die" else GREEN)
                if s.state == "over":
                    self.mode, self.t = "over", 0
                elif s.state == "clear" and s.timer > 75:
                    self.mode, self.t = "clear", 0
                self.best = max(self.best, s.score)
                goal = max(0, min(st.H - VIEW, s.y - 135))
                self.cam += max(-5, min(5, (goal - self.cam) * 0.16))
                self.move_sparks()
        elif self.mode == "clear" and self.t > 20 and pressed & st.A:
            if s.number == len(st.LEVELS) - 1:
                self.mode, self.t = "ending", 0
                sounds = ["ending"]
            else:
                self.start(s.loop, s.score, min(3, s.lives + 1), s.number + 1)
                sounds = ["start"]
        elif self.mode == "ending" and self.t > 60 and pressed & st.A:
            self.start(s.loop + 1, s.score, min(3, s.lives + 1))
            sounds = ["start"]
        elif self.mode == "over" and self.t > 20 and pressed & st.A:
            self.mode, self.t = "title", 0
        if draw:
            self.draw()
        return sounds

    def move_sparks(self):
        for p in self.sparks:
            p[0] += p[2]
            p[1] += p[3]
            p[4] -= 1
        self.sparks = [p for p in self.sparks if p[4] > 0]

    def burst(self, x, y, color):
        for i in range(10):
            a = i * 0.628
            self.sparks.append([x, y, 2.2 * math.cos(a), 2.2 * math.sin(a), 14, color])

    def lights(self):
        """Colors for the d-pad's LEDs: ((red, green, blue) for up, down, left, right)."""
        off, green, red = (0, 0, 0), (0, 255, 0), (255, 0, 0)
        s, beat = self.stage, self.t // 8 % 4
        chase = (0, 3, 1, 2)                            # up, right, down, left
        if self.mode == "title":
            return tuple((0, 90, 0) if i == chase[beat] else off for i in range(4))
        if self.mode == "pause":
            return ((60, 40, 0),) * 4
        if self.mode == "over":
            return ((90, 0, 0),) * 4
        if self.mode in ("clear", "ending") or s.state == "clear":
            party = (green, (255, 160, 0), (0, 160, 255), (255, 0, 160))
            return tuple(party[(chase.index(i) + self.t // 5) % 4] for i in range(4))
        if s.state != "play":
            return (red if s.frame // 4 % 2 else off,) * 4
        if s.shield:
            return ((0, 160, 255),) * 4
        if s.boss:                                      # gold when Evil Twin's guard is down
            down = (255, 140, 0) if s.boss_open() else (120, 0, 255)
        elif s.level.pads:                              # down shows the channel
            down = ((0, 160, 255), (255, 140, 0), (255, 0, 110))[s.channel()]
        else:
            down = off
        if s.battery < 20 * st.FPS and s.frame // 10 % 2:
            down = red
        lives = [green if s.lives > i else off for i in range(3)]       # left, up, right
        return lives[1], down, lives[0], lives[2]

    # ---- drawing
    def draw(self):
        c = self.screen
        c.clip = 0
        if self.mode == "title":
            self.draw_title()
        elif self.mode == "clear":
            self.draw_clear()
        elif self.mode == "ending":
            self.draw_ending()
        elif self.mode == "over":
            c.fill(INK)
            c.center(50, "SIGNAL LOST", RED, 4)
            c.center(104, "SCORE %06d" % self.stage.score, WHITE, 2)
            c.center(128, "BEST  %06d" % self.best, GOLD, 2)
            self.prompt(180, "PRESS A")
        else:
            self.draw_play()
            if self.mode == "pause":
                c.rect(130, 76, 220, 78, GREEN)
                c.rect(132, 78, 216, 74, INK)
                c.center(88, "PAUSED", GREEN, 3)
                c.center(122, "A: RESUME", WHITE)
                c.center(136, "B: QUIT TO TITLE", GRAY)

    def prompt(self, y, text, cx=None):
        if self.t // 14 % 2 == 0:
            self.screen.center(y, text, WHITE, 2, cx)

    def draw_title(self):
        c = self.screen
        c.fill(SKY)
        for i in range(4):                              # radio waves behind the title
            r = (self.t * 2 + i * 60) % 240
            c.rect(100 + r, 0, 2, 222, rgb(0, max(16, 60 - r // 5), 36))
        c.draw(self.big_pine, 4, 14)
        c.center(22, "CLIMB THE", GOLD, 4, 325)
        c.center(60, "PLANET", GREEN, 6, 325)
        c.center(112, "< STAGE %d: %s >" % (self.pick + 1, st.LEVELS[self.pick].title), TAN, 1, 325)
        self.prompt(136, "PRESS A", 325)
        c.center(168, "D-PAD MOVE  A JUMP  B PAUSE", GRAY, 1, 325)
        c.center(184, "BEST %06d" % self.best, GOLD, 1, 325)

    def draw_clear(self):
        c, s = self.screen, self.stage
        c.fill(INK)
        c.draw(self.faces[s.number], 8, (222 - self.faces[s.number].h) // 2)
        c.center(28, s.level.friend + " FREED!", GREEN, 3, 320)
        c.center(66, ('"NICE CLIMB, PINE."', '"SLOW AND STEADY? NOT TODAY."', '"TOOK YOU LONG ENOUGH. NUTS?"')[s.number], TAN, 1, 320)
        c.center(86, "BATTERY BONUS %d" % (s.battery // st.FPS * 10), CYAN, 1, 320)
        c.center(106, "SCORE %06d" % s.score, WHITE, 2, 320)
        c.center(130, "BEST  %06d" % self.best, GOLD, 2, 320)
        self.prompt(160, "PRESS A", 320)
        after, hint = (("NEXT: CHANNEL HOP", "SHARKY HELPS: HOLD DOWN, PRESS A"),
                       ("NEXT: SHOWDOWN", "SHARKY AND TURTLE'S SHELL GO WITH YOU"),
                       ("EVIL TWIN IS BEATEN", "THE CREW IS BACK TOGETHER"))[s.number]
        c.center(184, after, CYAN, 1, 325)
        c.center(198, hint, GRAY, 1, 325)

    def draw_ending(self):
        c, s, t = self.screen, self.stage, self.t
        c.fill(SKY)
        for i in range(5):                              # the signal spreads out again
            w = (t * 3 + i * 96) % 480
            c.rect(240 - w // 2, 0, 2, 176, rgb(0, max(16, 88 - w // 6), 44))
            c.rect(240 + w // 2, 0, 2, 176, rgb(0, max(16, 88 - w // 6), 44))
        c.center(10, "SIGNAL RESTORED", GREEN, 4)
        c.center(46, "THE WHOLE CREW IS FREE. THE AIR IS YOURS.", TAN)
        c.rect(0, 160, 480, 2, OLIVE)
        c.rect(0, 162, 480, 60, DOLIVE)
        for i, crew in enumerate(art.CREW):
            x = 66 + i * 94
            hop = abs(14 * math.sin(t * 0.14 + i * 0.8)) if t > 15 else 0
            c.draw(crew, x, 160 - crew.h - hop)
            c.center(167, ("TURTLE", "TAC-PINE", "SHARKY", "NUTZ")[i], WHITE, 1, x + 28)
        c.center(182, "SCORE %06d   BEST %06d" % (s.score, self.best), GOLD)
        c.center(194, "A SECT0101 GAME", GRAY)
        if t > 60 and t // 14 % 2 == 0:
            c.center(208, "PRESS A TO CLIMB AGAIN, FASTER", WHITE)

    def draw_hud(self, s):
        pct = max(0, s.battery * 100 // s.level.battery)
        key = (s.score, s.lives, s.keys, pct, s.shield // 30, s.shark, s.shell)
        if key == self.hud:
            return
        self.hud = key
        c = self.screen
        c.rect(0, 0, 480, HUD, INK)
        c.rect(0, HUD - 1, 480, 1, DGREEN)
        for i in range(3):                              # lives are signal bars
            c.rect(6 + i * 6, 7 - i * 2, 4, 3 + i * 2, GREEN if i < s.lives else DARK)
        c.text(34, 2, "SCORE %06d" % s.score, WHITE)
        c.text(130, 2, "BEST %06d" % self.best, GRAY)
        c.text(206, 2, "LINK" if s.level.boss else "KEYS", GRAY)
        for i in range(3):
            c.rect(234 + i * 10, 3, 7, 5, GOLD if i < len(s.keys) else DARK)
        c.text(270, 2, "STAGE %d-%d" % (s.number + 1, s.loop + 1), TAN)
        if s.shield:
            c.text(332, 2, "ENC %d" % (s.shield // 30 + 1), CYAN)
        elif s.shark or s.shell:
            c.text(332, 2, " ".join(["SHARKY"] * s.shark + ["SHELL"] * s.shell), GREEN)
        c.rect(412, 2, 60, 7, GRAY)
        c.rect(413, 3, 58, 5, INK)
        c.rect(472, 4, 2, 3, GRAY)
        c.rect(413, 3, 58 * pct // 100, 5, GREEN if pct > 40 else GOLD if pct > 17 else RED)

    def draw_play(self):
        c, s = self.screen, self.stage
        level = s.level
        cam = int(self.cam)
        self.draw_hud(s)
        c.clip = HUD
        c.blit_window(self.bgs[s.number], cam, VIEW)
        oy, f = HUD - cam, s.frame
        seen = lambda y: -30 < y + oy < 260

        if f // 20 % 2 and seen(16):
            for x in (70, 230, 390):
                if x == 390 or level.pads:
                    c.rect(x - 6, 12 + oy, 12, 9, RED)
        ex, ey = level.evil or (0, -999)
        if seen(ey):                                    # Evil Twin, a flickering projection
            jitter = (f * 7 % 13 == 0) * 3
            if f % 41 > 3:
                c.draw(art.EVIL[1 if s.x < ex - 18 else 0], ex - 8 + jitter, ey - 24 + oy)
            c.rect(ex - 13, ey - 24 + f * 2 % 24 + oy, 26, 1, PURPLE)
        if level.pads:
            self.draw_pads(c, s, oy, f, seen)
        for l, r, y, v in level.belts:                  # data streams, flowing the way they carry you
            if seen(y):
                c.rect(l, y + oy, r - l, 4, rgb(20, 70, 90))
                for x in range(l + int(f * v) % 12, r - 5, 12):
                    c.rect(x, y + oy, 5, 2, CYAN)
                    c.rect(x + (3 if v > 0 else 0), y + 2 + oy, 2, 2, CYAN)

        for i in range(len(level.bridges)):
            l, r, y = s.bridge(i)
            if seen(y):
                cx, _, _, hung, _ = level.bridges[i]
                for ax, bx in ((cx - 12, l + 3), (cx + 12, r - 4)):
                    c.line(ax, hung - 50 + oy, bx, y + oy, GRAY, 2)
                c.rect(l, y + oy, int(r - l), 2, TAN)
                c.rect(l, y + 2 + oy, int(r - l), 3, rgb(96, 74, 46))

        bob = 2 * math.sin(f * 0.15)
        for i, (x, y) in enumerate(level.keys):
            if i not in s.keys and seen(y):
                c.draw(art.UPLINKS if level.boss else art.KEYS, x - 6, y - 16 + bob + oy)
        if not s.got_shield and seen(level.shield[1]):
            c.draw(art.SHIELDS, level.shield[0] - 5, level.shield[1] - 18 + bob + oy)
        if not s.got_charge and seen(level.charger[1]):
            c.draw(art.CHARGERS, level.charger[0] - 4, level.charger[1] - 17 + bob + oy)
        if not s.got_patch and seen(level.patch[1]):
            c.draw(art.PATCHES, level.patch[0] - 5, level.patch[1] - 14 + oy)
        self.draw_cage(c, s, oy, f)

        for i in range(len(level.jammers)):
            p = s.packet(i)
            if p and p[0] == "warn" and seen(p[2]) and f // 3 % 2:
                c.rect(p[1] - 3, p[2] + 3 + oy, 6, 4, RED)
                for y in range(p[2] + 10, level.jam_floor[i], 8):
                    c.rect(p[1], y + oy, 1, 3, RED)
        for (kind, i), x, y, _, _ in s.hazards():
            if not seen(y):
                continue
            if kind == "surge":
                c.draw(art.SURGES[f // 4 % 2], x - 6, y - 5 + oy)
            elif kind == "drone":
                c.draw(art.DRONES[f // 2 % 2], x - 10, y - 5 + oy)
            elif kind == "wave":
                for k in range(3):
                    c.rect(x - 5 + k * 3, y + 5 - (4, 12, 7)[(k + f // 2) % 3] + oy, 3, (4, 12, 7)[(k + f // 2) % 3], PURPLE)
                c.rect(x - 1, y - 2 + oy, 2, 6, WHITE)
            elif kind == "strike":
                c.draw(art.PACKETS, x - 5, y - 5 + oy)
                c.rect(x - 1, y - 18 + oy, 2, 12, PURPLE)
            elif kind == "noise":
                l, r, level_y, ch = level.noise[i]
                for k, bx in enumerate(range(l, r - 5, 6)):
                    up = 4 + (f * 5 + k * 7) % 9
                    c.line(bx, level_y - 1 + oy, bx + 3, level_y - up + oy, TUNED[ch][0])
                    c.line(bx + 3, level_y - up + oy, bx + 6, level_y - 1 + oy, WHITE)
            else:
                c.draw(art.PACKETS, x - 5, y - 5 + oy)

        if s.strike and s.strike[3] < st.WARN and f // 3 % 2:
            x, top, y = int(s.strike[0]), int(s.strike[1]), int(s.strike[2])
            for k in range(top, y - 8, 8):
                c.rect(x, k + oy, 1, 3, RED)
            c.rect(x - 8, y - 1 + oy, 17, 2, RED)       # where it will land
        if level.boss and seen(level.cage[1]):
            self.draw_boss(c, s, oy, f)

        if s.state != "dead" and not (s.safe and f // 3 % 2):
            c.draw(self.hero_sprite(s), s.x - 8, s.y - 24 + oy)
            if s.shield and (s.shield > 45 or f // 3 % 2):
                r = 15
                for k in range(10):
                    a = k * 0.628 + f * 0.12
                    c.rect(s.x + r * math.cos(a), s.y - 12 + r * math.sin(a) + oy, 2, 2, CYAN)

        if s.bite:
            c.draw(art.SHARK[1 if s.bite[2] > 0 else 0], s.bite[0] - 10, s.bite[1] - 24 - f // 2 % 2 * 2 + oy)
            for k in range(3):                          # dust kicked up behind him
                c.rect(s.bite[0] - s.bite[2] * (14 + k * 7), s.bite[1] - 3 - (f + k * 3) % 6 + oy, 3, 2, TAN)
        for p in self.sparks:
            if isinstance(p[5], str):
                c.text(p[0], p[1] + oy, p[5], GOLD)
            else:
                c.rect(p[0], p[1] + oy, 2, 2, p[5])
        if s.note and s.note[1] > 0:
            w = len(s.note[0]) * 6 + 11
            y = 196 if s.boss or s.hits else 32         # keep clear of the boss
            c.rect(240 - w // 2, y, w, 13, DGREEN)
            c.rect(241 - w // 2, y + 1, w - 2, 11, INK)
            c.center(y + 3, s.note[0], GREEN)
        c.clip = 0

    def draw_boss(self, c, s, oy, f):
        roof = s.level.cage[1]
        if s.hits >= st.BOSS_HITS:
            return
        if not s.boss:                                  # watching from the roof until the uplinks are cut
            if f % 41 > 3:
                c.draw(art.BOSS[1 if s.x < 356 else 0], 340, roof - 48 + oy)
            return
        x, t = s.boss
        side = 1 if s.x < x else 0
        if t < st.APPEAR:                               # arriving: harmless flicker
            if f // 2 % 2:
                c.draw(art.BOSS[side], x - 16, roof - 48 + oy)
            return
        c.draw(art.BOSS[side], x - 16 + (f // 2 % 2 * 2 if t < st.APPEAR + st.AIM else 0), roof - 48 + oy)
        if s.boss_open():
            if f // 4 % 2:                              # guard down
                c.center(roof - 62 + oy, "HIT!", GOLD, 1, x)
            for k in range(3):
                a = f * 0.2 + k * 2.1
                c.rect(x + 14 * math.cos(a), roof - 50 + 3 * math.sin(a) + oy, 3, 3, GOLD)
        else:
            for k in range(16):                         # guard up
                a = k * 0.393 + f * 0.1
                c.rect(x + 22 * math.cos(a), roof - 24 + 27 * math.sin(a) + oy, 3, 3, PURPLE)

    def draw_pads(self, c, s, oy, f, seen):
        for l, r, y, ch in s.level.pads:
            if not seen(y):
                continue
            soon, left = s.tuned(ch)
            lit, dim = TUNED[ch]
            if left and (left > 26 or f // 3 % 2):      # blinks before it drops out
                c.rect(l, y + oy, r - l, 11, dim)
                c.rect(l, y + oy, r - l, 2, lit)
                c.center(y + 3 + oy, str(st.CHANNELS[ch]), WHITE, 1, (l + r) // 2)
            elif not left and soon < 24:                # outline before it arrives
                c.rect(l, y + oy, r - l, 1, lit)
                c.rect(l, y + oy, 1, 11, lit)
                c.rect(r - 1, y + oy, 1, 11, lit)
        for l, r, y, ch in s.level.noise:               # sparks before a noise strip goes live
            soon = (ch * s.level.hop - s.clock) % (3 * s.level.hop)
            if soon < 24 and f // 3 % 2 and seen(y):
                c.rect(l, y - 4 + oy, r - l, 2, TUNED[ch][0])
        if s.boss or s.hits:                            # his strength replaces the channel display
            c.rect(184, HUD + 2, 112, 15, INK)
            c.text(188, HUD + 6, "EVIL TWIN", PURPLE)
            for i in range(st.BOSS_HITS):
                c.rect(248 + i * 15, HUD + 5, 12, 9, PURPLE if i < st.BOSS_HITS - s.hits else DARK)
            return
        now = s.channel()                               # channel display
        c.rect(196, HUD + 2, 88, 15, INK)
        for i, number in enumerate(st.CHANNELS):
            x = 199 + i * 28
            if i == now:
                c.rect(x, HUD + 4, 26, 11, TUNED[i][0])
                c.center(HUD + 6, str(number), INK, 1, x + 13)
            else:
                c.center(HUD + 6, str(number), TUNED[i][0], 1, x + 13)

    def hero_sprite(self, s):
        if s.ladder is not None:
            name, side = ("climb1", "climb2")[s.walk // 5 % 2], 0
        else:
            name = ("jump" if not s.ground else
                    ("walk1", "stand", "walk2", "stand")[s.walk // 3 % 4] if s.walk else "stand")
            side = 0 if s.face > 0 else 1
        return art.HERO[name][side]

    def draw_cage(self, c, s, oy, f):
        cx, cy = s.level.cage
        if not -60 < cy + oy < 260:
            return
        hop = abs(8 * math.sin(s.timer * 0.25)) if s.state == "clear" else 0
        c.draw(art.FRIENDS[s.level.friend][0], cx - 9, cy - 24 - hop + oy)
        top = cy - 34 + oy
        bars = GREEN if len(s.keys) == 3 and (not s.level.boss or s.hits >= st.BOSS_HITS) else GRAY
        c.rect(cx - 18, top, 38, 2, bars)
        if s.state != "clear":
            for x in range(cx - 18, cx + 20, 9):
                c.rect(x, top, 2, 34, bars)



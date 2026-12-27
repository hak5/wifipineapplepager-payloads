"""Root the Jungle: screens, menus and drawing. The rules are in world.py."""
import math

import art
from gfx import Surface, merged, rgb
from level import LEVELS, SLAB, STONE, VALUES
from world import A, B, BLADE_TOP, BOSS_LIVES, CEIL, DOWN, FLOOR, FPS, GROUND, GUARD_DROP, LAST, LEFT, PAD_TIME, RIGHT, STONE_TIME, WET, World

W, H = 480, 222
WHITE, GREY, DIM = rgb(240, 244, 240), rgb(150, 164, 160), rgb(92, 104, 100)
GOLD, GREEN, RED, BLACK = rgb(255, 204, 50), rgb(90, 230, 120), rgb(255, 84, 84), rgb(6, 12, 12)
WATER = [rgb(*c) for c in ((14, 44, 48), (120, 210, 210), (44, 132, 150), (34, 108, 130), (24, 82, 106), (16, 58, 82), (12, 44, 66))]
TAR = [rgb(*c) for c in ((30, 34, 26), (104, 98, 92), (36, 32, 36), (26, 23, 27), (20, 18, 22), (15, 13, 17), (11, 10, 13))]
HUD = 15
WATERS = ("pool", "river")
LAVA = [rgb(*c) for c in ((70, 20, 14), (255, 220, 110), (255, 150, 40), (236, 92, 28), (190, 52, 22), (140, 32, 18), (96, 20, 16))]
NIGHT = rgb(7, 6, 10)
LIGHT, TORCH = 50, 92                                       # how far the hero and a torch light up a dark room
USED = ((0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 2, 2, 2, 2), (3,) * 6 + (4,) * 8, (5,) * 5 + (6,) * 5 + (7,) * 4)      # the picture behind each screen of a level
MAP = (rgb(36, 84, 50), rgb(92, 80, 34), rgb(74, 48, 88), rgb(28, 56, 98), rgb(96, 88, 74), rgb(104, 44, 36), rgb(128, 92, 56), rgb(150, 56, 24))
NAMES = ("THE JUNGLE", "RIVER AND RUINS", "VOLCANO AND TEMPLE")


def clock(steps):
    return "%d:%02d" % (steps // FPS // 60, steps // FPS % 60)


class Game:
    def __init__(self, saved=()):
        n = len(LEVELS) * 2
        saved = (list(saved) + [0] * n)[:n]
        self.best = saved[::2]                                  # highest score of each level
        self.best_left = saved[1::2]                            # most time left at the gate
        self.level = 0
        self.back, self.full = Surface(W, H), Surface(W, H)     # the screen without what moves, and what is shown
        self.scenes = {}                                        # picture: (as it is, mirrored)
        self.paint(0)                                           # the others are painted when their level starts
        self.stone = art.tunnel()
        self.vine_color, self.vine_edge = rgb(206, 226, 104), rgb(40, 62, 22)
        self.world, self.quit, self.t = None, False, 0
        self.still = None
        self.redrawn = False                                    # the last picture was a whole new screen
        self.stats, self.recent, self.rate = [0, 0.0, 0.0, 0.0, 0.0], [], 0
        self.go("title")

    def keep(self):
        return [n for pair in zip(self.best, self.best_left) for n in pair]

    def paint(self, number):
        scene, n = art.scene(number), H * 2
        self.scenes[number] = scene.buf, b"".join(scene.buf[x * n:x * n + n] for x in range(W - 1, -1, -1))

    def go(self, mode):
        self.mode, self.since, self.fresh = mode, 0, True
        self.page_number = 0

    # ---- one step ----------------------------------------------------------------------------------------------
    def update(self, held, pressed):
        self.t += 1
        self.since += 1
        return getattr(self, "in_" + self.mode)(held, pressed) or []

    def in_title(self, held, pressed):
        if pressed & A:
            self.go("guide")
            return ["grab"]
        if pressed & (LEFT | RIGHT):
            self.level = (self.level + (1 if pressed & RIGHT else -1)) % len(LEVELS)
            self.fresh = True
            return ["rung"]
        if pressed & B:
            self.quit = True

    def in_guide(self, held, pressed):
        if pressed & A:
            self.go("loading")
        if pressed & B:
            self.go("title")

    def in_loading(self, held, pressed):
        """Paints one picture per step, after the waiting screen has been shown."""
        if self.fresh:
            return []
        missing = sorted(set(USED[self.level]) - set(self.scenes))
        if missing:
            self.paint(missing[0])
            return []
        self.world = World(self.level)
        self.shown = None
        self.go("play")
        return ["start"]

    def in_play(self, held, pressed):
        if pressed & B:
            self.go("pause")
            return []
        w = self.world
        w.step(held, pressed)
        if w.over:
            n = self.level
            self.new_best = self.bank()
            if w.over == "won":
                self.best_left[n] = max(self.best_left[n], w.left // FPS)
            self.go("over" if w.over != "won" else "ending" if n == len(LEVELS) - 1 else "won")
            return w.sounds or ["over"]
        return w.sounds

    def bank(self):
        """Keeps the score, also when a game is left early. True if it's a new best."""
        w = self.world
        if not w or w.score <= self.best[w.level]:
            return False
        self.best[w.level] = w.score
        return True

    def in_pause(self, held, pressed):
        if pressed & (A | B):
            self.shown = None
            self.go("play")
        elif pressed & DOWN:
            self.bank()
            self.go("title")

    def in_over(self, held, pressed):
        if self.since > 20 and pressed & (A | B):
            self.go("title")

    def in_ending(self, held, pressed):
        """The last pictures. They go on by themselves or with A."""
        if self.page_number < 3 and (self.since % 110 == 0 or self.since > 20 and pressed & A):
            self.page_number += 1
            self.since, self.fresh = 1, True
        elif self.page_number == 3 and self.since > 20 and pressed & (A | B):
            self.go("won")
            return ["start"]

    def in_won(self, held, pressed):
        if self.since > 20 and pressed & (A | B):
            if pressed & A and self.level + 1 < len(LEVELS):
                self.level += 1
                self.go("guide")
            else:
                self.go("title")

    # ---- drawing -----------------------------------------------------------------------------------------------
    def draw(self):
        """Returns [(first column, pixels), ...]: only the parts of the screen that changed."""
        full, back = self.full, self.back
        self.redrawn = False
        if self.mode not in ("play", "title"):
            if not self.fresh:
                return []
            self.fresh = False
            getattr(self, "show_" + self.mode)(full)
            full.touched = []
            return [(0, full.buf)]
        whole = self.fresh
        if self.mode == "play":                                     # what still stands there has changed
            w = self.world
            now = w.quake, len(w.broken), len(w.open), len(w.lit)
            if now != self.still:
                self.still, self.shown = now, None
        if self.mode == "title":
            if whole:
                self.title_back(back)
        else:
            w = self.world
            if self.shown != w.screen:
                whole, self.shown = True, w.screen
                self.room(back)
            self.hud(back, whole)
        self.fresh, self.redrawn = False, whole
        old = [(0, W)] if whole else merged(full.touched + back.touched)
        if self.mode == "play" and self.world.room.get("dark"):     # what the light reaches now was black before
            x = int(self.world.x)
            old = merged(old + [(max(0, x - LIGHT), min(W, x + LIGHT + 1))])
        full.copy(back, old)
        back.touched, full.touched = [], []
        (self.title_front if self.mode == "title" else self.things)(full)
        if self.mode == "play" and self.world.room.get("dark"):
            full.touched.append((max(0, x - LIGHT), min(W, x + LIGHT + 1)))     # and it goes black again when the light moves on
            self.darkness(full, merged(old + full.touched))
        out, n = [], H * 2
        view = memoryview(full.buf)
        for x0, x1 in merged(old + full.touched):
            out.append((x0, view[x0 * n:x1 * n]))
        return out

    def scene(self, s, theme, shift, mirror):
        """One of the jungle pictures, shifted or mirrored so that neighbors don't look alike."""
        data, at = memoryview(self.scenes[theme][mirror]), shift * H * 2
        s.buf[:len(data) - at] = data[at:]
        s.buf[len(data) - at:] = data[:at]

    def darkness(self, s, spans):
        """Blackens everything in these columns that no light reaches."""
        w, n, buf = self.world, H * 2, s.buf
        night = NIGHT.to_bytes(2, "little") * H
        lights = [(int(w.x), int(w.y) - 12, LIGHT)]
        lights += [(x, GROUND - 14, TORCH) for x in w.room.get("torches", ()) if (w.screen, x) in w.lit]
        for x0, x1 in spans:
            for x in range(x0, x1):
                at, low = x * n, 0                              # low: up to here, from the bottom, it's done
                parts = []
                for cx, cy, far in lights:
                    d = far * far - (x - cx) * (x - cx)
                    if d > 0:
                        half = int(math.sqrt(d))
                        parts.append((max(0, H - cy - half), min(H - HUD - 1, H - cy + half)))
                for a, b in sorted(parts):
                    if a > low:
                        buf[at + low * 2:at + a * 2] = night[:(a - low) * 2]
                    low = max(low, b)
                end = H - HUD - 1
                if end > low:
                    buf[at + low * 2:at + end * 2] = night[:(end - low) * 2]

    def room(self, s):
        """Everything on a screen that stays still."""
        number, room = self.world.screen, self.world.room
        self.scene(s, USED[self.world.level][number], number * 133 % W, number % 2)
        if "ladder" in room:
            n, high = H * 2, (H - CEIL) * 2
            for x in range(W):
                s.buf[x * n:x * n + high] = self.stone.buf[x * high:x * high + high]
            if number < 3:
                self.wall(s, 0)
            if number > LAST - 3:
                self.wall(s, W - 14)
            self.ladder(s, room["ladder"])
        pit = room.get("pit")
        if pit and pit[0] == "hole":
            wide = pit[2] - pit[1]
            s.rect(pit[1], GROUND - 3, wide, CEIL - GROUND + 6, rgb(16, 14, 22))
            for x in (pit[1], pit[2] - 3):
                s.rect(x, GROUND - 1, 3, CEIL - GROUND + 4, rgb(96, 64, 38))
        elif pit and pit[0] == "spikes":
            self.shaft(s, *pit[1:])
        elif pit and pit[0] == "river":
            self.river(s, *pit[1:])
        elif pit and pit[0] == "lava":
            self.lava(s, *pit[1:])
        elif pit and pit[0] != "sink":
            self.liquid(s, *pit)
        if "vine" in room:                                          # the branch it hangs from
            s.rect(room["vine"] - 30, 20, 60, 5, rgb(70, 48, 32))
            s.rect(room["vine"] - 30, 20, 60, 1, rgb(128, 92, 58))
        if "gate" in room:
            self.gate(s, room["gate"])
        if number == 0:
            self.sign(s, 100 if self.world.level else 130)
        for x, _, _ in room.get("vents", ()):                       # a glowing crack
            s.rect(x - 11, GROUND - 1, 22, 4, rgb(40, 24, 24))
            s.rect(x - 8, GROUND, 16, 2, rgb(255, 120, 40))
        for x in room.get("slabs", ()):
            if x in self.world.broken:
                self.shaft(s, x - SLAB, x + SLAB)
            else:
                for i in (0, 1):
                    s.draw(art.TILES[1], x - SLAB + i * 28, GROUND - 1)
        for x, _, _ in room.get("blades", ()):
            s.rect(x - 16, 16, 32, 7, rgb(92, 70, 50))
            s.rect(x - 16, 16, 32, 1, rgb(214, 164, 108))
        if "door" in room:
            self.door(s, *room["door"])
        for x, _, _, _, _ in room.get("darts", ()):
            s.draw(art.FACES[0], x - 10, GROUND - 23)

    def shaft(self, s, left, right):
        """A deep hole with spikes at the bottom."""
        for i in range(14):
            s.rect(left, GROUND - 3 + i * 5, right - left, 5, rgb(44 - i * 3, 40 - i * 3, 50 - i * 3))
        for x in (left, right - 3):
            s.rect(x, GROUND, 3, H - GROUND, rgb(86, 78, 72))
        for x in range(left + 5, right - 8, 10):
            for i in range(5):
                s.rect(x + i, 218 - i * 4, 9 - i * 2, 4, rgb(120 + i * 24, 126 + i * 24, 138 + i * 22))

    def lava(self, s, left, right):
        wide = right - left
        s.rect(left, GROUND - 3, wide, 3, rgb(52, 22, 18))
        for i in range(15):
            s.rect(left, GROUND + i * 5, wide, 5, rgb(250 - i * 11, 118 - i * 7, 34 - i))
        s.rect(left, GROUND, wide, 2, LAVA[1])
        for i in range(wide // 8):                                  # brighter streaks
            s.rect(left + 4 + (i * i * 31 + i * 47) % (wide - 22), GROUND + 6 + i * 13 % 52, 14, 1, LAVA[2])
        for x in (left - 3, right):
            s.rect(x, GROUND, 3, H - GROUND, rgb(48, 34, 36))

    def door(self, s, x, plate):
        """A stone door with a gap that only Nutz fits through, and the plate that opens it."""
        light, stone, dark = rgb(214, 164, 108), rgb(120, 88, 62), rgb(52, 38, 38)
        shut = self.world.door_shut()
        s.rect(x - 12, 16, 24, 60, stone)
        s.rect(x - 12, 74, 24, 3, light)
        s.rect(x + 9, 16, 3, 60, dark)
        if shut:
            s.rect(x - 8, 77, 16, GROUND - 77, rgb(158, 152, 136))
            for y in range(84, GROUND - 24, 12):
                s.rect(x - 8, y, 16, 1, dark)
            s.rect(x - 8, 77, 2, GROUND - 77, rgb(206, 200, 180))
            s.rect(x - 8, GROUND - 16, 16, 16, rgb(16, 12, 16))
        else:
            s.rect(x - 8, 77, 16, 8, rgb(158, 152, 136))
        s.rect(plate - 13, GROUND - (3 if shut else 1), 26, 4, rgb(255, 180, 60) if shut else rgb(90, 230, 120))
        s.rect(plate - 13, GROUND + 1, 26, 1, dark)

    def river(self, s, left, right):
        wide = right - left
        s.rect(left, GROUND - 3, wide, 3, rgb(10, 30, 46))
        for i in range(15):
            s.rect(left, GROUND + i * 5, wide, 5, rgb(30 - i, 104 - i * 6, 148 - i * 7))
        s.rect(left, GROUND, wide, 1, rgb(150, 220, 236))
        for i in range(wide // 9):                                  # glints
            s.rect(left + 6 + (i * i * 31 + i * 47) % (wide - 22), GROUND + 6 + i * 13 % 50, 14, 1, rgb(62, 140, 176))
        for x in (left - 3, right):
            s.rect(x, GROUND, 3, H - GROUND, rgb(58, 42, 34))

    def liquid(self, s, kind, left, right):
        colors, wide = WATER if kind == "pool" else TAR, int(right) - int(left)
        rows = ((0, 3, 0), (0, 1, 1), (1, 3, 2), (2, 4, 3), (4, 4, 4), (7, 4, 5), (11, 3, 6))
        y, squeeze = GROUND - 3, wide / 60 if wide < 60 else 1
        for inset, high, color in rows:
            inset = int(inset * squeeze)
            if wide > 2 * inset:
                s.rect(int(left) + inset, y, wide - 2 * inset, high, colors[color])
            y += high
        for i in range(wide // 24):                                  # glints
            s.rect(int(left) + 10 + i * 24, GROUND + 3 + i % 3 * 3, 8, 1, colors[1 if kind == "pool" else 2])

    def wall(self, s, x):
        for i, y in enumerate(range(CEIL, FLOOR + 2, 8)):
            s.rect(x, y, 14, 7, rgb(104 - i * 4, 88 - i * 4, 78 - i * 4))
            s.rect(x, y + 7, 14, 1, rgb(38, 30, 30))

    def ladder(self, s, x):
        s.rect(x - 11, GROUND + 3, 22, CEIL - GROUND, rgb(16, 14, 22))
        light, dark = rgb(206, 156, 84), rgb(116, 76, 38)
        for side in (-9, 7):
            s.rect(x + side, GROUND + 2, 3, FLOOR - GROUND - 2, light)
            s.rect(x + side + 2, GROUND + 2, 1, FLOOR - GROUND - 2, dark)
        for y in range(GROUND + 7, FLOOR, 7):
            s.rect(x - 7, y, 14, 2, light)
            s.rect(x - 7, y + 2, 14, 1, dark)
        s.rect(x - 14, GROUND - 1, 28, 4, light)                    # the hatch
        s.rect(x - 14, GROUND + 2, 28, 1, dark)
        for i in (-5, 4):
            s.rect(x + i, GROUND - 1, 1, 4, dark)

    def sign(self, s, x):
        s.rect(x - 2, GROUND - 22, 4, 22, rgb(110, 72, 40))
        s.rect(x - 35, GROUND - 46, 70, 26, rgb(60, 38, 22))
        s.rect(x - 34, GROUND - 45, 68, 24, rgb(176, 126, 72))
        s.center(GROUND - 42, "FIND 5", rgb(60, 34, 16), cx=x)
        s.center(GROUND - 31, "TREASURES", rgb(60, 34, 16), cx=x)

    def gate(self, s, x):
        """The temple gate, with a socket for each treasure."""
        light, stone, dark = rgb(166, 158, 136), rgb(118, 112, 100), rgb(70, 66, 62)
        for half, y, high in ((46, 72, 8), (40, 80, 14), (36, 94, GROUND - 94)):
            s.rect(x - half, y, half * 2, high, stone)
            s.rect(x - half, y, half * 2, 2, light)
            s.rect(x + half - 3, y + 2, 3, high - 2, dark)
        for y in range(104, GROUND, 12):
            s.rect(x - 36, y, 16, 1, dark)
            s.rect(x + 20, y, 13, 1, dark)
        if self.world.gate_open():
            for i in range(6):
                s.rect(x - 18 + i * 3, 100 + i * 3, 36 - i * 6, GROUND - 100 - i * 3, rgb(20 + i * 34, 60 + i * 34, 40 + i * 14))
        else:
            s.rect(x - 18, 100, 36, GROUND - 100, dark)
            s.rect(x - 17, 101, 34, GROUND - 101, rgb(92, 78, 60))
            s.rect(x - 1, 101, 2, GROUND - 101, rgb(44, 36, 30))
        for i, what in enumerate(self.world.value):
            found = what in self.world.loot
            s.rect(x - 35 + i * 14, 82, 14, 11, rgb(30, 30, 30))
            s.draw((art.SMALL if found else art.SHADOW)[what], x - 35 + i * 14, 81)

    def hud(self, s, whole):
        """The bar at the top. Only redraws the numbers that changed."""
        w = self.world
        if whole:
            s.rect(0, 0, W, HUD, BLACK)
            s.rect(0, HUD, W, 1, rgb(60, 110, 60))
            s.draw(art.FACE, 188, 0)
            self.hud_had = [None] * 4
        for i, (now, x, wide) in enumerate(((w.score, 6, 78), (tuple(w.loot), 92, 88), (w.lives, 206, 30), (w.left // FPS, 418, 58))):
            if self.hud_had[i] == now:
                continue
            self.hud_had[i] = now
            s.rect(x, 0, wide, HUD, BLACK)
            if i == 0:
                s.text(x, 1, "%06d" % now, GOLD, 2)
            elif i == 1:
                for k, what in enumerate(self.world.value):
                    s.draw((art.SMALL if what in w.loot else art.SHADOW)[what], x + k * 17, 1)
            elif i == 2:
                s.text(x, 1, "x%d" % now, WHITE, 2)
            else:
                s.text(x, 1, clock(w.left), RED if now <= 30 else WHITE, 2)
        if whole:
            s.text(268, 4, "RUN TO THE GATE!" if w.quake else "LEVEL %d  SCREEN %d/%d" % (w.level + 1, w.screen + 1, LAST + 1), RED if w.quake else GREY)

    def things(self, s):
        """Everything that moves."""
        w, room = self.world, self.world.room
        tick, pit = w.t, w.pit()
        sinking = w.state == "dead" and w.why in WET
        if pit and pit[0] == "sink":
            self.liquid(s, *pit)
        self.floats(s, pit)
        if "ladder" in room:
            for x, _ in w.spiders:
                s.draw(art.SPIDERS[tick // 5 % 2], x - 10, FLOOR - 11)
        for i, (x, high) in enumerate(room.get("coins", ())):
            if (w.screen, i) not in w.taken:
                s.draw(art.COINS[(tick // 4 + i) % 4], x - 3, GROUND - high - 6)
        if "life" in room and (w.screen, "life") not in w.taken:
            s.draw(art.LIFE, room["life"] - 5, GROUND - 13 - tick // 12 % 2)
        if "cage" in room:
            self.cage(s, room["cage"])
        loot = w.loot_here()
        if loot:
            what, x, where = loot
            pic = art.LOOTS[what]
            s.draw(pic, x - pic.w // 2, (GROUND if where == "top" else FLOOR) - pic.h - (2, 3, 4, 3)[tick // 6 % 4])
        jaws = w.jaws()
        for x in room.get("gators", ()):
            shake = tick % 2 if jaws == 1 else 0
            pic = art.GATORS[jaws == 2]
            s.draw(pic, x - 18 + shake, GROUND + 5 - pic.h)
        for kind, pics in (("snake", art.SNAKES), ("fire", art.FIRES)):
            if kind in room:
                s.draw(pics[tick // (16 if kind == "snake" else 4) % 2], room[kind] - 9, GROUND - 14)
        rolling = room.get("logs", (0, 0))[1]
        for x in w.logs:
            s.draw(art.LOGS[int(x / 6) % 4 if rolling else 0], x - 8, GROUND - 16 - (tick // 3 % 3 == 0 and rolling > 0))
        if "vine" in room:
            x0, y0, x1, y1, _, _ = w.vine()
            s.rope(x0, y0, x1, y1, self.vine_color, self.vine_edge)
            s.draw(art.VINE_END, x1 - 4, y1 - 3)
        if "boss" in room:
            self.boss(s)
        if "guard" in room:
            self.guard(s)
        if w.nutz:
            self.nutz(s)
        self.hero(s)
        self.flying(s)
        if sinking:                                                 # over him, so that he goes under
            self.cover(s, pit or room["pit"])
        for x, y, text, left in w.popups:
            if y > HUD + 2 and (left > 10 or left % 2):
                s.center(y, text, RED if text[0] == "-" else GOLD, 2, cx=max(40, min(W - 40, int(x))))

    def floats(self, s, pit):
        """What carries the hero: logs, lily pads and stones."""
        w, room = self.world, self.world.room
        for i in range(len(room.get("rafts", ()))):
            s.draw(art.SLAB if w.level == 2 else art.RAFT, w.raft(i) - 25, GROUND - 1 + (w.t // 20 + i) % 2)
        for x, n in zip(room.get("pads", ()), w.pads):
            if n >= 0:
                s.draw(art.PAD_PIC, x - 16 + (w.t % 2 if n > PAD_TIME * 0.6 else 0), GROUND - 1 + n // 7)
            else:
                s.rect(x - 8 + n % 8, GROUND + 3, 4, 1, WATER[1])           # bubbles where it went down
                s.rect(x + 6 - n % 6, GROUND + 6, 3, 1, WATER[1])
        for i, (x, _) in enumerate(room.get("steps", ())):
            how = w.stone(i)
            if how < 2:
                s.draw(art.STEP, x - 19 + (w.t % 2 if how else 0), GROUND - 1 + how)
            else:
                s.rect(x - 9 + w.t // 4 % 5, GROUND + 4, 12, 2, LAVA[1])
        for i, n in enumerate(w.stones):
            x = pit[1] + i * STONE
            if n < STONE_TIME:
                s.draw(art.TILES[n > 0], x + (w.t % 2 if n else 0), GROUND - 1)
            elif n < STONE_TIME + 12:
                s.draw(art.TILES[1], x, GROUND + (n - STONE_TIME) ** 2 // 2)
        for i, (x, _) in enumerate(room.get("fish", ())):
            fish = w.fish(i)
            if fish == 0:
                for k in range(3):
                    s.rect(x - 8 + k * 6, GROUND + 8 - (w.t + k * 5) % 10, 3, 2, WATER[1])
            elif fish:
                s.draw(art.FISHES[fish[1] < 0], x - 6, GROUND - fish[0] - 8)

    def flying(self, s):
        w, room = self.world, self.world.room
        for i, (x, way, high, _, _) in enumerate(room.get("darts", ())):
            at = w.dart(i)
            if at == 0:
                s.draw(art.FACES[1], x - 10, GROUND - 23)
            elif at:
                s.draw(art.DARTS[way < 0], at - 8, GROUND - high - 3)
        for i, (x, _, _) in enumerate(room.get("vents", ())):
            high = w.vent(i)
            if high == 0:                                           # sparks before the fire
                for k in range(3):
                    s.rect(x - 7 + k * 6 + w.t % 2, GROUND - 4 - (w.t * 2 + k * 7) % 15, 2, 3, LAVA[1 + k % 2])
            elif high:
                pic = art.FLAMES[max(0, min(5, (high - 14) // 12))][w.t // 2 % 2]
                s.draw(pic, x - 9, GROUND + 1 - pic.h)
        for at in () if w.tunnel and not w.quake else w.rocks():
            rock = w.rock(at)
            if rock and rock[0] == "shadow":
                half = 3 + rock[1] // 3
                s.rect(at[0] - half - 1, GROUND - 2, half * 2 + 2, 5, rgb(214, 190, 170))
                s.rect(at[0] - half, GROUND - 1, half * 2, 3, BLACK)
            elif rock and rock[0] == "fall":
                s.draw(art.ROCK, at[0] - 8, GROUND - rock[1] - 15)
            elif rock:
                for dx, dy in ((-1, 2), (1, 2), (-2, 1), (2, 1)):
                    s.rect(at[0] + dx * (3 + rock[1]) - 2, GROUND - 4 - dy * rock[1] + rock[1] ** 2 // 6, 4, 4, rgb(132, 96, 82))
        for i, (x, _, _) in enumerate(room.get("blades", ())):
            bx, by = w.blade(i)
            for k in range(1, 12):                                  # the chain
                s.rect(x + (bx - x) * k / 12 - 1, BLADE_TOP + (by - BLADE_TOP) * k / 12 - 2, 3, 5, rgb(176, 170, 160) if k % 2 else rgb(96, 92, 92))
            s.draw(art.AXE, bx - 15, by - 8)
        for x in room.get("torches", ()):
            s.draw(art.TORCHES[(w.screen, x) not in w.lit], x - 6, GROUND - 21)

    def cage(self, s, x):
        free, wood, dark = self.world.nutz, rgb(176, 126, 72), rgb(84, 54, 30)
        if not free:
            s.draw(art.SQUIRREL[0], x - 11, GROUND - 27)
        for dx in (-18, 15) if free else (-18, -10, -2, 6, 15):
            s.rect(x + dx, GROUND - 34, 3, 34, dark)
            s.rect(x + dx, GROUND - 34, 2, 34, wood)
        for y in (GROUND - 37, GROUND - 3):
            s.rect(x - 20, y, 40, 4, wood)
            s.rect(x - 20, y + 3, 40, 1, dark)
        if not free and self.world.t // 12 % 3:
            s.center(GROUND - 49, "HELP!", WHITE, cx=x)

    def nutz(self, s):
        w = self.world
        x, y = w.nutz_x, (FLOOR if w.tunnel else GROUND)
        pit = w.pit()
        moving = abs(x - w.x) > 3 and w.t // 3 % 2
        if not w.tunnel and pit and pit[1] - 8 < x < pit[2] + 8:        # leaps across
            y -= 8 + 30 * math.sin(math.pi * (x - pit[1] + 8) / (pit[2] - pit[1] + 16))
        elif moving and w.walk:
            y -= 3
        s.draw(art.SQUIRREL[w.face < 0], x - 11, y - 25)
        says = w.nutz_says()
        if says:
            half = len(says) * 6 + 2
            cx = max(half, min(W - half, int(x)))
            s.rect(cx - half, int(y) - 45, half * 2, 19, BLACK)
            s.center(int(y) - 43, says, RED if says == "!" else GREEN, 2, cx=cx)

    def guard(self, s):
        w = self.world
        do, t, x = w.boss_do, w.boss_t, w.boss_x
        pic, y = art.GUARDS[do == "raise"], 0
        for at, way in w.waves:                                     # the shock waves
            for k in range(3):
                s.rect(at - way * k * 5 - 2, GROUND - 9 + k * 3, 5, 9 - k * 3, LAVA[1 + k])
        if do != "gone":
            if do == "walk":
                hole = w.over_slab(w.broken, SLAB + 14)
                y = -w.t // 8 % 2 if hole is None else -26 * math.cos((x - hole) / (SLAB + 14) * math.pi / 2)
            elif do == "raise":
                x += w.t % 2
            elif do == "fall":
                pic, y = art.GUARDS[2], t * t // 5
            elif do == "leap":
                y = -t * t // 4
            elif do == "drop":
                part = t / GUARD_DROP
                s.rect(x - int(22 * part), GROUND - 1, int(22 * part) * 2, 3, BLACK)
                y = -170 * (1 - max(0, part - 0.6) / 0.4)
            top = GROUND + 1 - pic.h + y
            if do in ("drop", "leap"):
                if top + pic.h > HUD + 2:
                    self.below_hud(s, pic, x - pic.w // 2, top)
            elif top < H:
                s.draw(pic, x - pic.w // 2, top)
        for i in range(BOSS_LIVES):
            s.rect(W // 2 - 24 + i * 17, HUD + 6, 14, 5, RED if i < w.boss_left else rgb(60, 40, 40))

    def below_hud(self, s, pic, x, y):
        """Draws a picture that comes down from behind the bar at the top."""
        s.draw(pic, x, y)
        a, b, n = max(0, int(x)), min(W, int(x) + pic.w), H * 2
        for X in range(a, b):
            at = X * n + (H - HUD - 1) * 2
            s.buf[at:X * n + n] = self.back.buf[at:X * n + n]

    def boss(self, s):
        w = self.world
        do, t, x, y = w.boss_do, w.boss_t, w.boss_x, 0
        if do == "gone":
            return
        wide = do == "run" or do == "warn" and t > 8
        if do == "beaten":
            if t > 30 and t % 4 > 1:
                return
            y = -12 * math.sin(min(1, t / 14) * math.pi)
        pic = art.BOSS[wide][w.boss_way > 0]
        if do == "warn":
            x += w.t % 2 * 2
        if do == "run" and w.t // 2 % 2:
            y -= 1
        s.draw(pic, x - pic.w // 2, GROUND + 1 - pic.h + y)
        if do in ("daze", "beaten"):                                    # stars around its head
            head = x + w.boss_way * 14
            for i in range(3):
                a = w.t * 0.25 + i * 2.1
                s.draw(art.COINS[2], head + 16 * math.cos(a) - 3, GROUND - 36 + 5 * math.sin(a))
        for i in range(BOSS_LIVES):                                     # hits left
            s.rect(W // 2 - 24 + i * 17, HUD + 6, 14, 5, RED if i < w.boss_left else rgb(60, 40, 40))

    def cover(self, s, pit):
        x, color = int(self.world.x), (LAVA if pit[0] == "lava" else WATER if pit[0] in WATERS else TAR)
        s.rect(x - 16, GROUND + 4, 32, 12, color[3])
        if self.world.gone < 24:
            s.rect(x - 12 - self.world.gone // 4, GROUND + 3, 24 + self.world.gone // 2, 1, color[1])

    def hero(self, s):
        w = self.world
        side, pose, x, y = w.face < 0, "stand", w.x - 9, w.y - 25
        if w.state == "dead":
            if w.why in WET:
                y += w.gone * 0.8
                if w.gone > 26:
                    return
                pose = "jump"
            elif w.why == "spikes":
                if w.gone % 6 > 3:
                    return
                pose = "jump"
            elif w.why == "gator":
                if w.gone > 8:
                    return
            else:
                if w.gone % 6 > 3:
                    return
                pose, x, y = "flat", w.x - 17, w.y - 8
        elif w.safe % 4 > 1 and w.t > 30:
            return                                                  # blinks while nothing can hurt him
        elif w.stun > 6:
            pose, x, y = "flat", w.x - 17, w.y - 8
        elif w.state == "air":
            pose = "jump"
        elif w.state == "vine":
            pose = "hang"
        elif w.state == "ladder":
            pose = "climb1" if int(w.y) // 6 % 2 else "climb2"
        elif w.walk:
            pose = ("walk1", "stand", "walk2", "stand")[w.walk // 3 % 4]
        s.draw(art.HERO[pose][side], x, y)

    # ---- the other screens -------------------------------------------------------------------------------------
    def title_back(self, s):
        self.scene(s, 0, 0, False)
        for size, y, text, color in ((4, 36, "ROOT THE", GREEN), (6, 74, "JUNGLE", GOLD)):
            for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (3, 4)):
                s.center(y + dy, text, BLACK, size, cx=330 + dx)
            s.center(y, text, color, size, cx=330)
        s.rect(0, GROUND + 6, W, H - GROUND - 6, BLACK)
        s.rect(0, GROUND + 6, W, 1, rgb(60, 110, 60))
        n = self.level
        s.center(165, "<  LEVEL %d: %s  >" % (n + 1, NAMES[n]), WHITE, 2)
        s.center(188, "LEFT RIGHT: LEVEL    A: PLAY    B: EXIT", GREY)
        if self.best[n]:
            s.center(205, "BEST %06d%s" % (self.best[n], "   FASTEST FINISH %s LEFT" % clock(self.best_left[n] * FPS) if self.best_left[n] else ""), GOLD)

    def title_front(self, s):
        a = 0.42 * math.sin(self.t * 2 * math.pi / 110)
        x, y = 110 + 78 * math.sin(a), -4 + 78 * math.cos(a)
        s.rope(110, -4, x, y, self.vine_color, self.vine_edge, 3)
        s.draw(art.BIG_HERO, x - 44, y - 24)

    def page(self, s, title, color):
        s.fill(BLACK)
        s.rect(0, 0, W, 30, rgb(18, 44, 30))
        s.rect(0, 30, W, 1, rgb(60, 110, 60))
        s.center(8, title, color, 2)

    def show_loading(self, s):
        s.fill(BLACK)
        s.center(82, "LEVEL %d" % (self.level + 1), GREEN, 2)
        s.center(106, NAMES[self.level], GOLD, 3)
        s.center(146, "LOADING...", GREY)

    def show_guide(self, s):
        self.page(s, "LEVEL %d: %s" % (self.level + 1, NAMES[self.level]), GOLD)
        for i, what in enumerate(VALUES[self.level]):
            s.draw(art.LOOTS[what], 138 + i * 44, 38)
        lines = ((("LEFT RIGHT", "RUN"), ("A", "JUMP. TAP FOR A SHORT HOP"), ("JUMP AT A VINE", "GRAB IT. A LETS GO"),
                  ("DOWN ON A HATCH", "CLIMB TO THE TUNNEL"), ("TUNNELS", "SKIP TWO SCREENS"),
                  ("GATORS", "SAFE TO STAND ON UNTIL THEY SHAKE"), ("LOGS", "COST 5 SECONDS"), ("B", "PAUSE AND MAP")),
                 (("FLOATING LOGS", "RIDE THEM ACROSS THE RIVER"), ("LILY PADS", "SINK IF YOU STAND STILL"),
                  ("BUBBLES", "A PIRANHA JUMPS OUT NEXT"), ("CRACKED STONES", "FALL RIGHT AFTER YOU STEP ON THEM"),
                  ("STONE FACES", "EYES GLOW, THEN A DART. JUMP IT"), ("NUTZ", "IS LOCKED UP IN THE RUINS"),
                  ("BIG GATOR", "JUMP OVER IT. WHEN DIZZY, JUMP ON IT"), ("B", "PAUSE AND MAP")),
                 (("LAVA STONES", "LEAVE BEFORE THEY SHAKE AND SINK"), ("GLOWING CRACKS", "SPARKS FIRST, THEN FIRE"),
                  ("SHADOWS", "A ROCK FALLS THERE"), ("SHUT DOOR", "PRESS DOWN TO SEND NUTZ THROUGH"),
                  ("DARK ROOM", "TOUCH THE TORCHES"), ("STONE GUARDIAN", "JUMP ITS SHOCK WAVES"),
                  ("CRACKED FLOOR", "MAKE THE GUARDIAN POUND IT"), ("LAST TREASURE", "THE VOLCANO ERUPTS. RUN!")))[self.level]
        for i, (what, does) in enumerate(lines):
            y = 64 + i * 16
            s.text(206 - len(what) * 6 - 10, y, what, GREEN)
            s.text(206, y, does, WHITE)
        s.center(200, "A START   B BACK", GREY, 2)

    def show_pause(self, s):
        w = self.world
        self.page(s, "PAUSED", GOLD)
        left, wide = 16, 32
        for i, room in enumerate(w.rooms):
            x = left + i * wide
            here = i == w.screen
            s.rect(x, 58, wide - 2, 26, MAP[USED[w.level][i]])
            if "ladder" in room:
                s.rect(x, 92, wide - 2, 18, rgb(56, 54, 70))
                s.rect(x + 14, 84, 2, 8, GOLD)
                if i + 3 <= LAST:
                    s.rect(x + wide - 2, 100, wide * 3 - wide + 2, 2, rgb(56, 54, 70))
            if "loot" in room and room["loot"][0] not in w.loot:
                s.draw(art.SMALL[room["loot"][0]], x + 8, 64 if room["loot"][2] == "top" else 95)
            if "gate" in room:
                s.center(67, "GATE", WHITE, cx=x + 15)
            if here:
                y = 92 if w.tunnel else 58
                s.draw(art.FACE, x + 7, y - 16 if not w.tunnel else y + 20)
                for dx, dy, dw, dh in ((0, 0, 30, 2), (0, 24 if not w.tunnel else 16, 30, 2), (0, 0, 2, 26 if not w.tunnel else 18), (28, 0, 2, 26 if not w.tunnel else 18)):
                    s.rect(x + dx, y + dy, dw, dh, WHITE)
        s.center(136, "TREASURES %d OF %d   TIME %s" % (len(w.loot), len(w.value), clock(w.left)), WHITE, 2)
        s.center(164, "A GO ON", GREEN, 2)
        s.center(188, "DOWN: LEAVE TO THE TITLE    HOLD B: EXIT", GREY)
        if self.rate:
            s.center(206, "%d PICTURES A SECOND" % self.rate, DIM)

    def result(self, s, lines):
        w = self.world
        for i, what in enumerate(self.world.value):
            s.draw((art.LOOTS if what in w.loot else art.SHADOW)[what], 138 + i * 44, 46)
        for i, (text, color) in enumerate(lines):
            s.center(76 + i * 22, text, color, 2)
        s.center(194, "A: GO ON TO LEVEL %d" % (self.level + 2) if w.over == "won" and self.level + 1 < len(LEVELS) else "PRESS A", GREY, 2)

    def show_over(self, s):
        w = self.world
        self.page(s, "OUT OF TIME" if w.over == "time" else "OUT OF LIVES", RED)
        self.result(s, (("SCORE %06d" % w.score, WHITE), ("BEST %06d" % self.best[self.level], GOLD),
                        ("YOU REACHED SCREEN %d OF %d" % (w.screen + 1, LAST + 1), GREY)))

    def show_ending(self, s):
        """Out of the volcano: four pictures."""
        n = self.page_number
        self.scene(s, 7 if n < 2 else 0, 0, False)
        s.rect(0, 0, W, HUD + 1, BLACK)
        s.rect(0, 186, W, H - 186, BLACK)
        hero, nutz = (("walk1", "jump", "stand", "stand")[n], (90, 330, 214, 214)[n]), (40, 280, 250, 250)[n]
        if n == 0:
            for x, y in ((150, 60), (210, 104), (330, 50), (400, 96)):
                s.draw(art.ROCK, x, y)
        s.draw(art.HERO[hero[0]][0], hero[1], GROUND - 25 - (12 if n == 1 else 0))
        s.draw(art.SQUIRREL[n > 1], nutz, GROUND - 25 - (6 if n == 1 else 0))
        if n > 1:
            for level, value in enumerate(VALUES):                  # everything they brought home
                for i, what in enumerate(value):
                    s.draw(art.LOOTS[what], (60 + i * 26) if level == 0 else (296 + i * 26) if level == 1 else (178 + i * 26), GROUND - (14 if level < 2 else 48))
            s.rect(170, GROUND - 34, 140, 3, rgb(176, 126, 72))
            s.rect(170, GROUND - 31, 140, 1, rgb(84, 54, 30))
        text = ("THE VOLCANO WAKES UP!", "TAC-PINE AND NUTZ RUN FOR IT...", "SAFE AT HOME, WITH THE TREASURES.", "THE END")[n]
        s.center(196, text, GOLD if n == 3 else WHITE, 2)

    def show_won(self, s):
        w = self.world
        self.page(s, "THROUGH THE GATE!", GREEN)
        self.result(s, (("TIME LEFT %s  +%d" % (clock(w.left), w.left // FPS * 20), WHITE),
                        ("LIVES %d  +%d" % (w.lives, w.lives * 1000), WHITE), ("SCORE %06d" % w.score, GOLD),
                        ("NEW BEST!" if self.new_best else "BEST %06d" % self.best[self.level], GREEN)))

    # ---- speed -------------------------------------------------------------------------------------------------
    def measured(self, mode, rules, draw, send):
        """The driver reports each picture: seconds spent on the rules, on drawing and on sending it."""
        if mode != "play":
            return
        s, total = self.stats, rules + draw + send
        for i, v in enumerate((1, rules, draw, send)):
            s[i] += v
        s[4] = max(s[4], total)
        self.recent.append(max(total, 1 / FPS))
        if sum(self.recent) > 1:
            self.rate = round(len(self.recent) / sum(self.recent))
            self.recent = []

    def report(self):
        n, rules, draw, send, worst = self.stats
        if not n:
            return []
        total = rules + draw + send
        return ["playing: %.1f pictures/s, %.1f ms per picture (rules %.1f, draw %.1f, send %.1f), worst %.0f, %d drawn" % (
            n / max(total, n / FPS), total / n * 1000, rules / n * 1000, draw / n * 1000, send / n * 1000, worst * 1000, n)]

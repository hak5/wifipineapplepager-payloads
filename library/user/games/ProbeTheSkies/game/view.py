"""The view from the cockpit: sky, hills, ground, planes and smoke.

Every screen column is one slice of a ready-made strip that holds ground, hills and sky.
Sliding the slice up or down moves the horizon, so a tilted horizon costs no more than a flat one.
Everything else is filled shapes with straight edges, drawn column by column.
"""
import math
import random
import struct

from flight import BRIDGE, LONG, RAIL_X, ROAD_X, ROUND, SIDE, STRIP, glide
from gfx import Surface, rgb, sprite_from_text

W, H = 480, 222
EYE_X, EYE_Y = 240, 104                     # where straight ahead is on the screen
LENS = 300.0                                # pixels: bigger is a longer lens
HALF = 620                                  # pixels of strip above and below the horizon
AROUND = 1024                               # hill steps around the whole circle
TAU = 2 * math.pi
FAR = 820                                   # meters: fields further away are not drawn
CELL = 300                                  # the ground is laid out in squares of this many meters
NEAR = 4.0


def mix(a, b, part):
    return tuple(a[i] + (b[i] - a[i]) * part for i in range(3))


def shade(stops, at):
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        if at <= p1:
            return mix(c0, c1, (at - p0) / (p1 - p0))
    return stops[-1][1]


SKY = ((0, (250, 226, 190)), (40, (206, 216, 222)), (150, (110, 168, 220)), (HALF, (38, 88, 168)))
DUSK = ((0, (255, 186, 104)), (26, (250, 150, 96)), (70, (204, 112, 118)), (170, (122, 84, 138)), (HALF, (44, 48, 104)))
DAWN = ((0, (255, 222, 160)), (22, (252, 206, 172)), (80, (196, 204, 222)), (200, (128, 176, 228)), (HALF, (52, 104, 186)))
LAKE = tuple((-700 + 300 * math.cos(a * TAU / 10), 700 + 220 * math.sin(a * TAU / 10)) for a in range(10))     # mission 3
LAND = ((0, (168, 184, 150)), (14, (132, 164, 104)), (70, (96, 142, 70)), (HALF, (66, 112, 52)))
HAZE = (186, 196, 178)


def color_of(c):
    return rgb(int(c[0]), int(c[1]), int(c[2]))


def evening(c):
    """A color in the last light of the day."""
    return c[0] * 0.80 + 14, c[1] * 0.66 + 4, c[2] * 0.62 + 16


def morning(c):
    """A color in the first light of the day."""
    return c[0] * 0.92 + 14, c[1] * 0.86 + 8, c[2] * 0.9 + 14


def strips(sky, light, low, high):
    """One strip for each height of the hills, bottom pixel first: ground, hill, sky."""
    sky = [color_of(shade(sky, i)) for i in range(HALF)]
    land = [color_of(light(shade(LAND, i))) for i in range(HALF)]
    for row, tint in ((2, (160, 178, 134)), (5, (174, 180, 128)), (8, (130, 160, 102)), (12, (152, 164, 106)), (13, (152, 164, 106))):
        land[row] = color_of(light(tint))                      # fields too far away to draw one by one
    land = struct.pack("<%dH" % HALF, *land[::-1])
    out = []
    for tall in range(40):
        hill = [color_of(mix(low, high, i / 39)) for i in range(tall)]
        snow = (tall - 24) // 2
        if snow > 0:                                    # on the highest ones
            hill[-snow:] = [color_of(light((232, 238, 244)))] * snow
        out.append(land + struct.pack("<%dH" % HALF, *(hill + sky[tall:])))
    return out


def hills(seed):
    rnd = random.Random(seed)
    waves = [(n, rnd.uniform(0, TAU), rnd.uniform(0.5, 1)) for n in (3, 5, 7, 13, 17, 29, 41)]
    raw = [sum(math.sin(i * TAU / AROUND * n + p) * a / n ** 0.4 for n, p, a in waves) for i in range(AROUND)]
    low, high = min(raw), max(raw)
    return [int(((v - low) / (high - low)) ** 1.6 * 36) + 2 for v in raw]


def run(color):
    """A column's worth of one color, to cut pieces from."""
    return struct.pack("<H", color_of(color)) * H


def tree(size, light):
    """A round tree, size pixels high."""
    rows = []
    wide = max(1, int(size * 0.8))
    for y in range(size):
        line = ""
        for x in range(wide):
            dx, dy = (x + 0.5) / wide * 2 - 1, (y + 0.5) / size * 2.5
            if dx * dx + (dy - 1) ** 2 < 1:
                line += "l" if dx + dy < 0.9 else "d"
            else:
                line += "t" if dy > 1.75 and abs(dx) < max(0.16, 1 / wide) else "."
        rows.append(line)
    return sprite_from_text(rows, {"l": color_of(light((74, 130, 58))), "d": color_of(light((40, 88, 44))), "t": color_of(light((84, 62, 40)))})


def ball(size, colors, seed):
    """A ragged puff of smoke or fire. colors go from the middle to the rim."""
    rnd = random.Random(seed)
    bumps = [rnd.uniform(0.72, 1.0) for _ in range(9)]
    rows = []
    for y in range(size):
        line = ""
        for x in range(size):
            dx, dy = x + 0.5 - size / 2, y + 0.5 - size / 2
            around = (math.atan2(dy, dx) / TAU + 0.5) * 9
            k, part = int(around) % 9, around % 1
            rim = size / 2 * (bumps[k] + (bumps[(k + 1) % 9] - bumps[k]) * part) if size > 5 else size / 2 + 0.2
            far = math.hypot(dx, dy) / rim
            deep = far * 0.75 + (dy / size + 0.5) * 0.35                   # lighter on top
            line += "." if far > 1 else "a" if deep < 0.5 else "b" if deep < 0.78 else "c"
        rows.append(line)
    return sprite_from_text(rows, {k: rgb(*c) for k, c in zip("abc", colors)})


def cloud(seed, wide):
    """The same cloud by day and in the evening."""
    rnd = random.Random(seed)
    tall = wide // 3
    blobs = [(rnd.uniform(0.2, 0.8) * wide, tall * rnd.uniform(0.45, 0.7), tall * rnd.uniform(0.28, 0.45)) for _ in range(7)]
    rows = []
    for y in range(tall):
        line = ""
        for x in range(wide):
            inside = [(y - by) / r for bx, by, r in blobs if ((x - bx) * 0.6) ** 2 + (y - by) ** 2 < r * r]
            line += "." if not inside or y > tall * 0.85 else "w" if min(inside) < 0.1 else "g"
        rows.append(line)
    return [sprite_from_text(rows, colors) for colors in (
        {"w": rgb(250, 250, 248), "g": rgb(212, 222, 232)}, {"w": rgb(255, 196, 150), "g": rgb(186, 112, 128)},
        {"w": rgb(255, 240, 222), "g": rgb(232, 192, 188)})]


# the other plane, in meters: x right, y up, z ahead. Purple and red, as Evil Twin likes it
PURPLE, PLUM, CRIMSON, RUST = (148, 70, 190), (112, 48, 152), (222, 54, 62), (170, 34, 44)
POINTS = (
    (-0.9, -0.9, 3.6), (0.9, -0.9, 3.6), (0.9, 0.8, 3.6), (-0.9, 0.8, 3.6),                # 0-3 nose
    (-0.2, -0.1, -6), (0.2, -0.1, -6), (0.2, 0.5, -6), (-0.2, 0.5, -6),                    # 4-7 tail
    (-7, 2.1, 0.8), (7, 2.1, 0.8), (7, 2.1, 3.1), (-7, 2.1, 3.1),                          # 8-11 upper wing
    (-6.2, -0.7, 0.2), (6.2, -0.7, 0.2), (6.2, -0.7, 2.4), (-6.2, -0.7, 2.4),              # 12-15 lower wing
    (-2.6, 0.4, -6), (2.6, 0.4, -6), (2, 0.4, -4.4), (-2, 0.4, -4.4),                      # 16-19 tail wing
    (0, 0.3, -6.2), (0, 2.2, -6.2), (0, 2, -5.2), (0, 0.4, -4),                            # 20-23 fin
    (-4.6, 2.1, 1.8), (-4.6, -0.7, 1.4), (4.6, 2.1, 1.8), (4.6, -0.7, 1.4),                # 24-27 struts
    (-1.3, -0.9, 2), (-1.3, -2, 2.2), (1.3, -2, 2.2), (1.3, -0.9, 2),                      # 28-31 wheels
    (0, 0.8, -0.6), (0, 1.6, -0.6),                                                        # 32-33 pilot
)
PANELS = tuple((corners, run(color), thin) for corners, color, thin in (
    ((0, 1, 2, 3), (90, 94, 102), False), ((3, 2, 6, 7), PURPLE, False), ((0, 1, 5, 4), PLUM, False),
    ((1, 2, 6, 5), PLUM, False), ((0, 3, 7, 4), PLUM, False), ((4, 5, 6, 7), PURPLE, False),
    ((8, 9, 10, 11), CRIMSON, True), ((12, 13, 14, 15), RUST, True),
    ((16, 17, 18, 19), CRIMSON, True), ((20, 21, 22, 23), PURPLE, False)))
TOP = 1                                                     # the panel the pilot sits on
TRI = tuple((x, 2.9 if n in (8, 9, 10, 11) else y, z) for n, (x, y, z) in enumerate(POINTS)) + (
    (-6.6, 1.1, 0.5), (6.6, 1.1, 0.5), (6.6, 1.1, 2.7), (-6.6, 1.1, 2.7))                    # 34-37 the middle wing
TRI_PANELS = tuple((corners, run(color), thin) for corners, color, thin in (
    ((0, 1, 2, 3), (70, 60, 78), False), ((3, 2, 6, 7), (62, 44, 74), False), ((0, 1, 5, 4), (44, 32, 54), False),
    ((1, 2, 6, 5), (44, 32, 54), False), ((0, 3, 7, 4), (44, 32, 54), False), ((4, 5, 6, 7), (62, 44, 74), False),
    ((8, 9, 10, 11), PURPLE, True), ((34, 35, 36, 37), (130, 60, 170), True), ((12, 13, 14, 15), PLUM, True),
    ((16, 17, 18, 19), PURPLE, True), ((20, 21, 22, 23), CRIMSON, False)))
MODELS = {"scout": (POINTS, PANELS), "twin": (TRI, TRI_PANELS)}
STRUT, DARK, SKIN = run((196, 170, 130)), run((40, 34, 44)), run((190, 140, 220))
FADE = (0, 0.3, 0.6)                                        # how much haze, near to far
BAG, BAG_LOW, BAG_MARK, ROPE = run((214, 186, 112)), run((170, 138, 78)), run((148, 70, 190)), run((90, 80, 66))
BAG_TOP, BAG_MID, BAG_LOW2 = run((214, 216, 222)), run((170, 172, 186)), run((128, 128, 148))       # the airship
CABIN, CHUTE = run((64, 58, 74)), run((246, 244, 240))
ROOF, FLASH, TRACER, GATE = run((170, 70, 54)), run((255, 236, 140)), run((255, 200, 70)), run((255, 222, 80))
CANVAS = run((176, 160, 112)), run((138, 122, 84)), run((112, 98, 68))         # top, side and end of the boxes
CAB = run((104, 112, 84)), run((80, 88, 66)), run((62, 68, 52))
CRATE = run((134, 74, 150)), run((104, 54, 120)), run((82, 42, 96))
IRON = run((92, 94, 106)), run((62, 64, 76)), run((44, 46, 58))
SOOT, LAMP = run((40, 32, 34)), rgb(255, 224, 130)


class Light:
    """The colors of one mission: by day, or in the evening."""

    def __init__(self, sky, light, low, high, seed):
        def tones(c):                                       # near, further away and far
            return [run(light(mix(c, HAZE, part))) for part in FADE]
        self.strips, self.hills = strips(sky, light, low, high), hills(seed)
        self.trees = [tree(n, light) for n in range(2, 42)]
        self.ground = {"river": tones((72, 126, 170)), "road": tones((186, 172, 140)), "mud": tones((126, 104, 78)),
                       "trench": tones((70, 56, 42)), "rail": tones((116, 104, 96)), "bridge": tones((150, 112, 76))}
        for i, c in enumerate(((176, 168, 82), (118, 156, 66), (146, 118, 74), (86, 128, 62), (196, 184, 112))):
            self.ground[i] = tones(c)
        self.grass, self.chalk, self.tin, self.wall = (run(light(c)) for c in (
            (120, 160, 84), (226, 226, 208), (130, 144, 150), (224, 212, 186)))


class View(Surface):
    def __init__(self):
        Surface.__init__(self, W, H)
        self.wide = 2                                       # screen columns drawn at once: 1 is sharper, 2 is faster
        self.lights = (Light(SKY, tuple, (136, 158, 150), (108, 128, 158), 5),
                       Light(DUSK, evening, (126, 92, 104), (92, 72, 122), 8),
                       Light(DAWN, morning, (150, 150, 170), (118, 128, 168), 11))
        self.mission, self.light = 0, self.lights[0]
        self.smoke = [ball(n, ((136, 130, 138), (112, 106, 116), (88, 82, 94)), n) for n in range(1, 30)]
        self.fire = [ball(n, ((255, 240, 170), (255, 184, 60), (230, 92, 30)), n) for n in range(1, 30)]
        self.soot = [ball(n, ((88, 80, 86), (62, 56, 64), (44, 40, 50)), n + 3) for n in range(1, 30)]
        self.clouds = [(cloud(i, 70 + i % 3 * 34), i * TAU / 9 + i % 2 * 0.3, 0.16 + i % 4 * 0.07) for i in range(9)]
        self.angles = [int(math.atan((x - EYE_X) / LENS) / TAU * AROUND) for x in range(W)]
        self.cells = {}

    def go_to(self, mission):
        """Changes the place and the time of day."""
        if mission != self.mission:
            self.mission, self.light = mission, self.lights[mission]
            self.cells.clear()

    # ---- filled shapes -------------------------------------------------------------------------------------
    def shape(self, points, color, least=1):
        """Fills a convex shape. points are screen positions, least is how thin it may get in pixels."""
        wide = self.wide
        n = len(points)
        first = min(range(n), key=lambda i: points[i][0])
        chains, end = ([], []), (W + wide - 1) // wide
        for chain, way in zip(chains, (1, -1)):
            x0, y0 = points[first]
            for k in range(1, n + 1):
                x1, y1 = points[(first + k * way) % n]
                if x1 < x0:                                 # past the far end: the other chain does the rest
                    break
                a, b = max(0, math.ceil(x0 / wide)), min(end, math.ceil(x1 / wide))
                if b > a:
                    slope = (y1 - y0) / (x1 - x0) * wide
                    fixed, add = int((y0 + (a - x0 / wide) * slope) * 256), int(slope * 256)
                    chain.extend([(fixed + add * i) >> 8 for i in range(b - a)] if add else [fixed >> 8] * (b - a))
                x0, y0 = x1, y1
        buf = self.buf
        left = points[first][0]
        if not chains[0] or not chains[1]:                  # thinner than a column, or off the screen
            x = int(left) // wide * wide
            ys = [p[1] for p in points]
            top, low = max(0, int(min(ys))), min(H, int(max(ys)) + 1)
            if 0 <= x <= W - wide and low > top:
                seg = color[:(low - top) * 2]
                for c in range(x, x + wide):
                    o = (c * H + H - low) * 2
                    buf[o:o + len(seg)] = seg
            return
        start = (max(0, math.ceil(left / wide)) * wide * H + H) * 2
        ahead, across = wide * H * 2, H * 2
        one, two = chains
        if sum(one) > sum(two):                             # one is the upper edge
            one, two = two, one
        for a, b in zip(one, two):
            if b < a + least:
                b = a + least
            if a < 0:
                a = 0
            if b > H:
                b = H
            if b > a:
                o, size = start - b * 2, (b - a) * 2
                seg = color[:size]
                buf[o:o + size] = seg
                if wide > 1:
                    o += across
                    buf[o:o + size] = seg
            start += ahead

    def post(self, p, q, half, color):
        """A thick line."""
        (x0, y0), (x1, y1) = p, q
        long = math.hypot(x1 - x0, y1 - y0) or 1
        dx, dy = (y1 - y0) / long * half, (x0 - x1) / long * half
        self.shape(((x0 - dx, y0 - dy), (x0 + dx, y0 + dy), (x1 + dx, y1 + dy), (x1 - dx, y1 - dy)), color)

    # ---- the camera ----------------------------------------------------------------------------------------
    def look(self, me):
        """Points the camera. Keeps the numbers every point needs."""
        sh, ch = math.sin(me.heading), math.cos(me.heading)
        sp, cp = math.sin(me.pitch), math.cos(me.pitch)
        sr, cr = math.sin(me.roll), math.cos(me.roll)
        self.me, self.eye = me, (me.x, me.y, me.z)
        # rows of the turned axes: screen right, screen up, ahead
        self.turn = (ch * cr + sh * sp * sr, -cp * sr, -sh * cr + ch * sp * sr,
                     ch * sr - sh * sp * cr, cp * cr, -sh * sr - ch * sp * cr,
                     sh * cp, sp, ch * cp)

    def seen(self, x, y, z):
        """A place in the world as the camera has it: right, up, ahead."""
        ex, ey, ez = self.eye
        x -= ex
        y -= ey
        z -= ez
        a, b, c, d, e, f, g, h, i = self.turn
        return a * x + b * y + c * z, d * x + e * y + f * z, g * x + h * y + i * z

    # ---- the scene -----------------------------------------------------------------------------------------
    def backdrop(self):
        me, wide = self.me, self.wide
        slope = math.tan(me.roll)
        middle = EYE_Y + LENS * math.tan(me.pitch) / math.cos(me.roll) + EYE_X * slope      # the horizon at x = 0
        at, add = int((HALF - H + middle) * 1024), -int(slope * 1024) * wide                # 1/1024 pixels
        hill, strip = self.light.hills, self.light.strips
        turn = int(me.heading / TAU * AROUND)
        size = H * 2
        angles = self.angles[::wide]
        parts = [strip[hill[(turn + angle) & 1023]][(o >> 10) * 2:(o >> 10) * 2 + size]
                 for angle, o in zip(angles, range(at, at + add * len(angles), add) if add else [at] * len(angles))]
        if wide > 1:
            parts = [part for part in parts for _ in (0, 1)]
        picture = b"".join(parts)
        if len(picture) != len(self.buf):                   # the horizon far off the screen: keep every column whole
            top = min(len(s) for s in strip) // 2 - H
            parts = [strip[hill[(turn + angle) & 1023]][min(top, max(0, o >> 10)) * 2:min(top, max(0, o >> 10)) * 2 + size]
                     for angle, o in zip(angles, range(at, at + add * len(angles), add) if add else [at] * len(angles))]
            picture = b"".join(part for part in parts for _ in range(wide))
        self.buf[:] = picture

    def sky(self):
        a, b, c, d, e, f, g, h, i = self.turn
        for pics, around, up in self.clouds:                # so far away that only the direction counts
            y, flat = math.sin(up), math.cos(up)
            x, z = math.sin(around) * flat, math.cos(around) * flat
            ahead = g * x + h * y + i * z
            if ahead > 0.3:
                pic = pics[self.mission]
                self.draw(pic, EYE_X + LENS * (a * x + b * y + c * z) / ahead - pic.w // 2,
                          EYE_Y - LENS * (d * x + e * y + f * z) / ahead - pic.h // 2)

    def flat(self, corners, color):
        """A flat piece of ground. Corners are (x, z)."""
        points = [self.seen(x, 0, z) for x, z in corners]
        if min(p[2] for p in points) < NEAR:                # cut off what is behind the pilot
            cut = []
            for i, p in enumerate(points):
                q = points[i - 1]
                if (p[2] < NEAR) != (q[2] < NEAR):
                    part = (NEAR - q[2]) / (p[2] - q[2])
                    cut.append((q[0] + (p[0] - q[0]) * part, q[1] + (p[1] - q[1]) * part, NEAR))
                if p[2] >= NEAR:
                    cut.append(p)
            points = cut
            if len(points) < 3:
                return
        screen = [(EYE_X + LENS * x / z, EYE_Y - LENS * y / z) for x, y, z in points]
        xs = [p[0] for p in screen]
        ys = [p[1] for p in screen]
        if max(xs) > 0 and min(xs) < W and max(ys) > 0 and min(ys) < H:
            self.shape(screen, color)

    def cell(self, i, j):
        """What is on one square of ground. Always the same for the same square."""
        found = self.cells.get((i, j))
        if found is None:
            if len(self.cells) > 400:
                self.cells.clear()
            rnd = random.Random(i * 7919 + j * 104729)
            x, z = i * CELL, j * CELL
            fields, things = [], []
            river, road, front = i % 6 == 2 and self.mission != 1, j % 5 == 2 and self.mission != 1, j in (3, 4) and not self.mission
            if i in (-1, 0) and j in (-1, 0):               # the airfield
                pass
            elif self.mission == 1:
                self.valley(i, j, x, z, rnd, fields, things)
                river = road = False
            elif front and not river:                       # the front: mud and a trench in zigzag
                fields.append((((x, z), (x + CELL, z), (x + CELL, z + 190), (x, z + 190)), "mud"))
                for k in range(2):
                    a, b = x + k * 150, (z + 70, z + 110)
                    b = b if k else b[::-1]
                    fields.append((((a, b[0]), (a + 150, b[1]), (a + 150, b[1] + 14), (a, b[0] + 14)), "trench"))
            elif river or road:
                for _ in range(2):
                    things.append(("tree", x + rnd.randint(0, 90), z + rnd.randint(0, 90)))
            else:
                w, d = rnd.randint(120, 220), rnd.randint(120, 220)
                fx, fz = x + rnd.randint(10, CELL - w), z + rnd.randint(10, CELL - d)
                fields.append((((fx, fz), (fx + w, fz), (fx + w, fz + d), (fx, fz + d)), rnd.randrange(5)))
                for _ in range(rnd.randint(1, 2)):
                    things.append(("tree", fx + rnd.choice((-8, w + 8)), fz + rnd.randint(0, d)))
                if rnd.random() < 0.3:
                    things.append(("house", fx + w / 2, fz + d / 2))
                if self.mission == 2:                       # nothing stands in the lake
                    things[:] = [t for t in things if ((t[1] + 700) / 300) ** 2 + ((t[2] - 700) / 220) ** 2 > 1.1]
            if river:
                fields.append((((x + 130, z), (x + 175, z), (x + 175, z + CELL), (x + 130, z + CELL)), "river"))
            if road:
                fields.append((((x, z + 140), (x + CELL, z + 140), (x + CELL, z + 154), (x, z + 154)), "road"))
            found = self.cells[(i, j)] = fields, things
        return found

    def valley(self, i, j, x, z, rnd, fields, things):
        """One square of the river valley: a road, rails beside the river, and the bridge where they cross."""
        def piece(x0, x1, z0, z1, kind):
            fields.append((((x0, z0), (x1, z0), (x1, z1), (x0, z1)), kind))
        end = z + CELL
        if i == -1:
            piece(ROAD_X - 7, ROAD_X + 7, z, end, "road")
            things.append(("tree", ROAD_X + rnd.choice((-30, 30)), z + rnd.randint(20, 280)))
        elif i == 1:
            if j == 2:                                      # the river comes in from the right and goes under the rails
                piece(430, 475, BRIDGE - 20, end, "river")
                piece(x, 430, BRIDGE - 20, BRIDGE + 20, "river")
                piece(RAIL_X - 4, RAIL_X + 4, z, BRIDGE - 24, "rail")
                piece(RAIL_X - 7, RAIL_X + 7, BRIDGE - 24, BRIDGE + 24, "bridge")
                piece(RAIL_X - 4, RAIL_X + 4, BRIDGE + 24, end, "rail")
            else:
                if j > 2:
                    piece(430, 475, z, end, "river")
                piece(RAIL_X - 4, RAIL_X + 4, z, end, "rail")
            things.append(("tree", 500 + rnd.randint(0, 80), z + rnd.randint(0, 280)))
        elif i == 0 and j <= 2:
            if j == 2:
                piece(200, x + CELL, BRIDGE - 20, BRIDGE + 20, "river")
            piece(200, 245, z, min(end, BRIDGE + 20), "river")
            things.append(("tree", 150 + rnd.randint(0, 30), z + rnd.randint(0, 280)))
        else:
            w, d = rnd.randint(130, 220), rnd.randint(130, 220)
            fx, fz = x + rnd.randint(10, CELL - w), z + rnd.randint(10, CELL - d)
            piece(fx, fx + w, fz, fz + d, rnd.randrange(5))
            things.append(("tree", fx + rnd.choice((-8, w + 8)), fz + rnd.randint(0, d)))
            if rnd.random() < 0.3:
                things.append(("house", fx + w / 2, fz + d / 2))

    def ground(self):
        me = self.me
        s, c = math.sin(me.heading), math.cos(me.heading)
        ci, cj = int(me.x // CELL), int(me.z // CELL)
        things, tones = [], self.light.ground
        for i in range(ci - 3, ci + 4):
            for j in range(cj - 3, cj + 4):
                dx, dz = (i + 0.5) * CELL - me.x, (j + 0.5) * CELL - me.z
                ahead = dx * s + dz * c
                if ahead < -120 or ahead > FAR or abs(dx * c - dz * s) > ahead * 0.8 + 190:
                    continue
                far = 0 if ahead < 350 else 1 if ahead < 600 else 2
                fields, there = self.cell(i, j)
                for corners, kind in fields:
                    self.flat(corners, tones[kind][far])
                if far < 2:
                    for kind, x, z in there:
                        x, y, z = self.seen(x, 0, z)
                        if 10 < z < 600:
                            things.append((z, x, y, kind))
        if self.mission == 2 and me.x < 400 and me.z > -300:
            self.flat(LAKE, tones["river"][0 if abs(me.x + 700) + abs(me.z - 700) < 700 else 1])
        if abs(me.z) < 1300 and abs(me.x) < 1300:
            self.airfield(things)
        things.sort(reverse=True)                           # the nearest last
        for z, x, y, kind in things:
            size = LENS / z
            x, y = EYE_X + x * size, EYE_Y - y * size
            if not -60 < x < W + 60 or not -10 < y < H + 90:
                continue
            if kind == "hangar":
                w, t = size * 13, size * 8
                self.shape(((x - w, y - t * 0.6), (x - w * 0.5, y - t), (x + w * 0.5, y - t), (x + w, y - t * 0.6), (x + w, y), (x - w, y)), self.light.tin)
                self.shape(((x - w * 0.6, y - t * 0.55), (x + w * 0.6, y - t * 0.55), (x + w * 0.6, y), (x - w * 0.6, y)), DARK)
            elif kind == "tree":
                pic = self.light.trees[min(39, int(size * 13))]
                self.draw(pic, x - pic.w // 2, y - pic.h + 1)
            else:
                w, t = size * 9, size * 6
                self.shape(((x - w, y - t), (x + w, y - t), (x + w, y), (x - w, y)), self.light.wall)
                self.shape(((x - w * 1.15, y - t), (x - w * 0.6, y - t * 1.9), (x + w * 0.6, y - t * 1.9), (x + w * 1.15, y - t)), ROOF)

    def airfield(self, things):
        self.flat(((-SIDE, -STRIP), (SIDE, -STRIP), (SIDE, STRIP), (-SIDE, STRIP)), self.light.grass)
        for z in range(-int(STRIP) + 30, int(STRIP) - 20, 70):                  # the line down the middle
            self.flat(((-1.2, z), (1.2, z), (1.2, z + 24), (-1.2, z + 24)), self.light.chalk)
        for end in (-STRIP, STRIP - 5):
            self.flat(((-SIDE, end), (SIDE, end), (SIDE, end + 5), (-SIDE, end + 5)), self.light.chalk)
        if self.mission:                                    # lamps along the strip
            for z in range(-int(STRIP), int(STRIP) + 1, 52):
                for x in (-SIDE - 2, SIDE + 2):
                    a, b, c = self.seen(x, 1, z)
                    if c > 8:
                        size = 1 + int(160 / c)
                        self.rect(int(EYE_X + LENS * a / c), int(EYE_Y - LENS * b / c), size, size, LAMP)
        for x, z in ((46, -70), (46, -20), (46, 30)):
            x, y, z = self.seen(x, 0, z)
            if 10 < z < 900:
                things.append((z, x, y, "hangar"))

    def gates(self, side):
        """Yellow frames in the air that show the way down to the strip."""
        for far in (720, 560, 400, 240):
            z, high = side * (far + STRIP - 60), glide(far) + 1
            corners = [self.seen(x, y, z) for x, y in ((-16, high - 11), (16, high - 11), (16, high + 11), (-16, high + 11))]
            if min(c[2] for c in corners) < 12:
                continue
            at = [(EYE_X + LENS * x / d, EYE_Y - LENS * y / d) for x, y, d in corners]
            half = max(0.6, LENS / corners[0][2] * 0.5)
            for k in range(4):
                self.post(at[k - 1], at[k], half, GATE)

    def box(self, x, z, w, l, low, high, colors):
        """A box that stands along the road. colors are its top, side and end."""
        ex, ey, ez = self.eye
        corners = [self.seen(x + a * w, y, z + b * l) for y in (low, high) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        if min(c[2] for c in corners) < NEAR:
            return
        at = [(EYE_X + LENS * a / c, EYE_Y - LENS * b / c) for a, b, c in corners]
        if abs(ex - x) > w:
            self.shape([at[k] for k in ((1, 2, 6, 5) if ex > x else (0, 3, 7, 4))], colors[1])
        if abs(ez - z) > l:
            self.shape([at[k] for k in ((2, 3, 7, 6) if ez > z else (0, 1, 5, 4))], colors[2])
        if ey > high:
            self.shape(at[4:], colors[0])

    def vehicle(self, p):
        """A truck, the engine or a wagon. Returns its screen position, or None if it can't be seen."""
        x, y, z = self.seen(p.x, p.y, p.z)
        if not 9 < z < 1300:
            return None
        size = LENS / z
        sx, sy = EYE_X + x * size, EYE_Y - y * size
        if not -14 * size < sx < W + 14 * size or not -14 * size < sy < H + 14 * size:
            return None
        if p.kind == "truck":
            parts = [(0, 1.6, 2.4, 3.4, 0.8, 4.6 if not p.gun else 2.4, CANVAS), (0, -3.4, 2.2, 1.5, 0.8, 3.6, CAB)]
        elif p.kind == "engine":
            parts = [(0, 5, 2.8, 3, 1, 7, IRON), (0, -2.5, 1.9, 4.5, 1, 4.8, IRON), (0, -5, 0.7, 0.7, 4.8, 7.4, IRON)]
        else:
            parts = [(0, 0, 2.7, 7.6, 1, 2.6 if p.gun else 5.6, CRATE)]
        if size < 0.5:
            parts = parts[:1]
        ez = self.eye[2]
        parts.sort(key=lambda part: -abs(p.z + part[1] - ez))
        for dx, dz, w, l, low, high, colors in parts:
            self.box(p.x + dx, p.z + dz, w, l, low, high, colors)
        if p.gun:                                           # the gun points at you
            away = max(1.0, math.dist(self.eye, (p.x, 3, p.z)))
            a, b = ((self.eye[k] - v) / away * 5 for k, v in ((0, p.x), (1, 3)))
            tip = self.seen(p.x + a, 3 + b, p.z + (ez - p.z) / away * 5)
            if tip[2] > NEAR:
                self.post((sx, sy), (EYE_X + LENS * tip[0] / tip[2], EYE_Y - LENS * tip[1] / tip[2]), max(0.7, size * 0.3), SOOT)
        return sx, sy

    def wreck(self, x, z):
        """What is left of it: a black spot with smoke above."""
        a, b, c = self.seen(x, 0, z)
        if 20 < c < 700 and abs(a) < c:
            self.flat(((x - 4, z - 5), (x + 4, z - 5), (x + 4, z + 5), (x - 4, z + 5)), SOOT)
            for k, kind in ((0, self.fire), (1, self.soot), (2, self.soot)):
                a, b, c = self.seen(x + k * 1.5, 2 + k * 4.5, z)
                pic = kind[min(28, int(LENS / c * (4 + k)))]
                self.draw(pic, EYE_X + a * LENS / c - pic.w // 2, EYE_Y - b * LENS / c - pic.h // 2)

    def balloon(self, p):
        """An observation balloon on its rope. Returns its screen position, or None if it's behind."""
        x, y, z = self.seen(p.x, p.y, p.z)
        if z < 9:
            return None
        size = LENS / z
        sx, sy = EYE_X + x * size, EYE_Y - y * size
        if z < 1500 and -12 * size < sx < W + 12 * size and -12 * size < sy < H + 60 * size:
            sr, cr = math.sin(self.me.roll), math.cos(self.me.roll)

            def at(dx, dy):                                 # it stands upright in the world, so it leans on the screen
                return sx + (dx * cr - dy * sr) * size, sy - (dy * cr + dx * sr) * size
            foot = self.seen(p.x, 0, p.z)
            if foot[2] > 5 and size > 0.4:
                self.post(at(0, -9), (EYE_X + LENS * foot[0] / foot[2], EYE_Y - LENS * foot[1] / foot[2]), max(0.5, size * 0.12), ROPE)
            ring = [at(9 * math.cos(a * TAU / 10), 8 * math.sin(a * TAU / 10)) for a in range(10)]
            self.shape(ring, BAG)
            self.shape(ring[5:] + ring[:1], BAG_LOW)
            if size > 0.6:
                self.shape([at(dx, dy) for dx, dy in ((-3, 0), (0, 3.4), (3, 0), (0, -3.4))], BAG_MARK)
                self.shape([at(dx, dy) for dx, dy in ((-1.6, -11), (1.6, -11), (1.4, -13.4), (-1.4, -13.4))], ROOF)
                self.post(at(-5, -6), at(-1.5, -11), max(0.5, size * 0.1), ROPE)
                self.post(at(5, -6), at(1.5, -11), max(0.5, size * 0.1), ROPE)
        return sx, sy

    def plane(self, p):
        """The other plane. Returns its screen position, or None if it's behind."""
        x, y, z = self.seen(p.x, p.y, p.z)
        if z < 9:
            return None
        size = LENS / z
        sx, sy = EYE_X + x * size, EYE_Y - y * size
        if not -8 * size < sx < W + 8 * size or not -8 * size < sy < H + 8 * size:
            return sx, sy
        sh, ch = math.sin(p.heading), math.cos(p.heading)
        sp, cp = math.sin(p.pitch), math.cos(p.pitch)
        sr, cr = math.sin(p.roll), math.cos(p.roll)
        a, b, c, d, e, f, g, h, i = self.turn
        rows = []
        for mx, my, mz in ((ch * cr + sh * sp * sr, -cp * sr, -sh * cr + ch * sp * sr),         # its right, up and ahead
                           (ch * sr - sh * sp * cr, cp * cr, -sh * sr - ch * sp * cr), (sh * cp, sp, ch * cp)):
            rows.append((a * mx + b * my + c * mz, d * mx + e * my + f * mz, g * mx + h * my + i * mz))
        (ax, ay, az), (bx, by, bz), (cx, cy, cz) = rows
        points, deep = [], []
        shape, panels = MODELS[p.kind]
        for px, py, pz in shape:
            far = max(2, z + px * az + py * bz + pz * cz)
            points.append((EYE_X + LENS * (x + px * ax + py * bx + pz * cx) / far,
                           EYE_Y - LENS * (y + px * ay + py * by + pz * cy) / far))
            deep.append(far)
        edge = max(1, int(size * 0.3))                      # wings seen from the side are still this thick
        order = sorted(((sum([deep[v] for v in panel[0]]), n) for n, panel in enumerate(panels)), reverse=True)
        for _, n in order:
            corners, color, thin = panels[n]
            self.shape([points[v] for v in corners], color, edge if thin else 1)
            if n == TOP and size > 1.2:
                self.post(points[32], points[33], size * 0.5, SKIN)
        if size > 1.5:
            for q, r, half, color in ((24, 25, 0.12, STRUT), (26, 27, 0.12, STRUT), (29, 28, 0.25, DARK), (30, 31, 0.25, DARK)):
                self.post(points[q], points[r], size * half, color)
        if getattr(p, "fired", False):                      # flashes at its guns
            x, y = points[32][0] + (points[0][0] - points[4][0]) * 0.5, points[32][1]
            d = max(2, size * 1.6)
            self.shape(((x - d, y), (x, y - d), (x + d, y), (x, y + d)), FLASH)
        return sx, sy

    def outline(self, points, color):
        """Fills the outline around points: (x, y, ahead) as the camera has them."""
        pts = sorted({(int(EYE_X + LENS * x / z), int(EYE_Y - LENS * y / z)) for x, y, z in points if z > NEAR})
        if len(pts) < 3:
            return

        def side(o, a, b):
            return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
        lower, upper = [], []
        for p in pts:
            while len(lower) > 1 and side(lower[-2], lower[-1], p) <= 0:
                lower.pop()
            lower.append(p)
        for p in reversed(pts):
            while len(upper) > 1 and side(upper[-2], upper[-1], p) <= 0:
                upper.pop()
            upper.append(p)
        ring = lower[:-1] + upper[:-1]
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        if len(ring) > 2 and max(xs) > 0 and min(xs) < W and max(ys) > 0 and min(ys) < H:
            self.shape(ring, color)

    def airship(self, ship):
        """The airship. Returns its screen position, or None if it can't be seen."""
        x, y, z = self.seen(ship.x, ship.y, ship.z)
        if z < -LONG or math.dist(self.eye, (ship.x, ship.y, ship.z)) > 2600:
            return None
        seen, point = self.seen, ship.point
        rings = []
        for t in (-0.97, -0.8, -0.5, 0.0, 0.45, 0.8, 0.97):
            r = ROUND * (1 - abs(t) ** 2.4) ** 0.5
            rings.append([seen(*point(r * math.cos(a * TAU / 8), r * math.sin(a * TAU / 8), t * LONG)) for a in range(8)])
        every = [p for ring in rings for p in ring]
        above = self.eye[1] > ship.y
        burn = ship.state == "burn"
        tail = []
        for fin in ((0, 1), (0, -1), (1, 0), (-1, 0)):                  # four fins at the back
            corners = [seen(*point(fin[0] * a, fin[1] * a, b)) for a, b in ((6, -0.66 * LONG), (15, -0.9 * LONG), (15, -1.04 * LONG), (5, -1.0 * LONG))]
            tail.append((sum(c[2] for c in corners), corners))
        cabin = [seen(*point(a, b, c)) for a in (-3, 3) for b in (-ROUND - 1, -ROUND - 6) for c in (-6, 16)]
        pods = []
        for p in ship.pods:
            corners = [seen(*point(p.at[0] + a, p.at[1] + b, p.at[2] + c)) for a in (-2.2, 2.2) for b in (-2.2, 2.2) for c in (-4, 4)]
            pods.append((sum(c[2] for c in corners) / 8, corners, p.left > 0))
        middle = z
        for depth, corners in tail:
            if depth / 4 > middle:
                self.outline(corners, run(PLUM))
        for depth, corners, alive in pods:
            if depth > middle:
                self.outline(corners, IRON[1] if alive else SOOT)
        if not above:
            self.outline(cabin, CABIN)
        self.outline(every, BAG_LOW2 if burn else BAG_MID)
        half = [p for ring in rings for p in (ring[:5] if above else ring[4:] + ring[:1])]
        self.outline(half, BAG_MID if burn else BAG_TOP if above else BAG_LOW2)
        if above:
            self.outline(cabin, CABIN)
        for depth, corners in tail:
            if depth / 4 <= middle:
                self.outline(corners, run(PURPLE))
        for depth, corners, alive in pods:
            if depth <= middle:
                self.outline(corners, IRON[0] if alive else SOOT)
        if ship.fired:                                      # its gunners
            a, b, c = seen(*point(-4 if self.eye[0] < ship.x else 4, -ROUND - 4, 6))
            if c > NEAR:
                d = max(2, LENS / c * 1.6)
                fx, fy = EYE_X + LENS * a / c, EYE_Y - LENS * b / c
                self.shape(((fx - d, fy), (fx, fy - d), (fx + d, fy), (fx, fy + d)), FLASH)
        return (EYE_X + LENS * x / z, EYE_Y - LENS * y / z) if z > 9 else None

    def chute(self, x, y, z):
        """Evil Twin under his parachute."""
        x, y, z = self.seen(x, y, z)
        if z < 12:
            return
        size = LENS / z
        sx, sy = EYE_X + x * size, EYE_Y - y * size
        if not -10 * size < sx < W + 10 * size or not -10 * size < sy < H + 14 * size:
            return
        sr, cr = math.sin(self.me.roll), math.cos(self.me.roll)

        def at(dx, dy):
            return sx + (dx * cr - dy * sr) * size, sy - (dy * cr + dx * sr) * size
        dome = [at(5 * math.cos(a * math.pi / 8), 3.5 * math.sin(a * math.pi / 8)) for a in range(9)]
        self.shape(dome, CHUTE)
        for k in (1, 5):
            self.shape([at(0, 0), dome[k], dome[k + 2]], run(PURPLE))
        for k in (0, 8):
            self.post(dome[k], at(0, -6), max(0.4, size * 0.08), ROPE)
        self.shape([at(-0.7, -5.5), at(0.7, -5.5), at(0.7, -8), at(-0.7, -8)], run(PURPLE))

    def puffs(self, puffs):
        for x, y, z, age, kind in puffs:
            x, y, z = self.seen(x, y, z)
            if z < 6:
                continue
            size = LENS / z
            wide = int(size * (1.5 + age * 0.1 if kind == "smoke" else 7 - age * 0.12 if kind == "flak" else 6 - age * 0.12))
            if wide > 0:
                pic = (self.smoke if kind == "smoke" else self.soot if kind == "flak" and age > 4 else self.fire)[min(28, wide)]
                self.draw(pic, EYE_X + x * size - pic.w // 2, EYE_Y - y * size - pic.h // 2)

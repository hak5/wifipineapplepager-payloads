"""The 3D view: textured walls, sliding doors and sprites. Standard library only.

One ray is cast for every strip of `wide` screen columns. A strip is built with a
single bytes.translate() call: ROWS[height] says which texture row (and shade of
darkness, or ceiling/floor band) each pixel shows, and the texture column's table
turns those row numbers into RGB565 colors. Nothing is cached per strip, so the
memory used stays the same however long the game runs.
"""
import math

from gfx import rgb

W, H = 400, 222                 # the 3D view; the status panel beside it is drawn separately
SIDE = 0.8                      # half the view's width at distance 1 (about 77 degrees)
FOCAL = W / 2 / SIDE            # height of a wall, in pixels, at distance 1
SIZE = 32                       # textures and sprites are 32 rows high
DOOR = 20                       # grid values from here up are doors, below are walls
DETAILS = (8, 5, 4, 2)          # screen columns per ray: 50, 80, 100 or 200 rays
TALLEST = 800                   # half the height of the tallest wall drawn
SHADES = (1.0, 0.8, 0.62)      # near, middle, far

_PAIR = [bytes((i * 2, i * 2 + 1)) for i in range(128)]


def _row_map(h):
    """Table positions for one screen column, bottom pixel first, with a wall h pixels high."""
    top = (H - h) // 2
    first = 0 if h >= 100 else 32 if h >= 50 else 64
    out = []
    for y in range(H - 1, -1, -1):
        if y < top:
            out.append(_PAIR[96 + y * 32 // H])                 # ceiling, 16 bands
        elif y >= top + h:
            out.append(_PAIR[96 + y * 32 // H])                 # floor, 16 bands
        else:
            out.append(_PAIR[first + (y - top) * SIZE // h])
    return b"".join(out)


def _all_heights():
    """Every even height up to 240, then about 3% apart. Returned by half height."""
    rows, heights, h = [], [], 2
    while len(rows) <= TALLEST:
        after = h + 2 if h < 240 else h + max(2, h // 32 * 2 // 2 * 2)
        m = _row_map(h)
        for _ in range(after // 2 - len(rows)):
            rows.append(m)
            heights.append(h)
        h = after
    return rows, heights


ROWS, HEIGHTS = _all_heights()


def _bands(ceiling, floor):
    out = bytearray()
    for i in range(32):
        near = abs(i - 15.5) / 15.5             # 0 at the horizon, 1 at the top and bottom edge
        k = 0.25 + 0.75 * near
        r, g, b = ceiling if i < 16 else floor
        out += rgb(int(r * k), int(g * k), int(b * k)).to_bytes(2, "little")
    return bytes(out)


BANDS = _bands((34, 32, 52), (62, 58, 60))


_mixed = {None: (b"\0\0",) * 6}


def _mix(c):
    """A color as pixels: near, middle and far, then the same for walls facing north/south."""
    if c not in _mixed:
        _mixed[c] = tuple([rgb(int(c[0] * k), int(c[1] * k), int(c[2] * k)).to_bytes(2, "little")
                           for light in (1.0, 0.78) for k in (SHADES[0] * light, SHADES[1] * light, SHADES[2] * light)])
    return _mixed[c]


def make_tables(colors):
    """Two 256-byte tables for one texture column, normal and darker. colors: 32 (r, g, b) from the top, or None."""
    near, middle, far, near2, middle2, far2 = zip(*[_mix(c) for c in colors])
    return b"".join(near + middle + far) + BANDS, b"".join(near2 + middle2 + far2) + BANDS


def make_wall(color_at):
    """color_at(x, y) -> (r, g, b). Gives tables for walls facing east/west and the darker north/south."""
    return list(zip(*[make_tables([color_at(x, y) for y in range(SIZE)]) for x in range(SIZE)]))


def repaint(walls, ceiling, floor):
    """The same walls with another ceiling and floor color."""
    bands = _bands(ceiling, floor)
    return [w and [[table[:192] + bands for table in side] for side in w] for w in walls]


class Picture:
    """A sprite for the 3D view: per column, a color table and the opaque (first, last + 1) rows."""

    def __init__(self, rows, palette, lift=0):
        blank = ["." * len(rows[0])]
        rows = blank * (SIZE - len(rows) - lift) + rows + blank * lift      # stands on the floor, or floats above it
        self.w = len(rows[0])
        self.cols = []
        for x in range(self.w):
            col = [palette.get(r[x]) for r in rows]
            runs, y = [], 0
            while y < SIZE:
                first = y
                while y < SIZE and col[y]:
                    y += 1
                if y > first:
                    runs.append((first, y))
                y += 1
            self.cols.append((make_tables(col)[0], runs))


_cams = {}


def rays(wide):
    if wide not in _cams:
        n = W // wide
        _cams[wide] = [SIDE * (2 * (i + 0.5) / n - 1) for i in range(n)]
    return _cams[wide]


def render(grid, across, doors, walls, px, py, angle, things, wide):
    """Draws the view from (px, py) and returns W x H pixels in the Pager's column order.

    grid: flat list, `across` cells per row: 0 = open, or a number in walls.
    doors: {cell: how far open, 0 to 1}. things: [(x, y, Picture), ...].
    """
    c, s = math.cos(angle), math.sin(angle)
    start = int(py) * across + int(px)
    fx, fy = px - int(px), py - int(py)
    table_rows, tallest = ROWS, TALLEST
    cols, depth = [], []
    for cam in rays(wide):
        dx = c - s * cam
        dy = s + c * cam
        if dx < 0:
            ax = -1 / dx
            sx, tx = -1, fx * ax
        else:
            ax = 1 / dx if dx else 1e9
            sx, tx = 1, (1 - fx) * ax
        if dy < 0:
            ay = -1 / dy
            sy, ty = -across, fy * ay
        else:
            ay = 1 / dy if dy else 1e9
            sy, ty = across, (1 - fy) * ay
        m = start
        while True:
            if tx < ty:
                m += sx
                t = grid[m]
                if t:
                    if t < DOOR:
                        d = tx
                        u = int((py + d * dy) * 32) & 31
                        if dx < 0:
                            u = 31 - u
                        table = walls[t][0][u]
                        break
                    d = tx + ax * 0.5                   # doors stand in the middle of their cell
                    if d < ty:
                        u = (py + d * dy) % 1 - doors[m]
                        if u >= 0:
                            table = walls[t][0][int(u * 32)]
                            break
                tx += ax
            else:
                m += sy
                t = grid[m]
                if t:
                    if t < DOOR:
                        d = ty
                        u = int((px + d * dx) * 32) & 31
                        if dy > 0:
                            u = 31 - u
                        table = walls[t][1][u]
                        break
                    d = ty + ay * 0.5
                    if d < tx:
                        u = (px + d * dx) % 1 - doors[m]
                        if u >= 0:
                            table = walls[t][1][int(u * 32)]
                            break
                ty += ay
        h = int(FOCAL / 2 / d) if d > 0.16 else tallest
        cols.append(table_rows[h if h < tallest else tallest].translate(table))
        depth.append(d)
    if things:
        _draw_things(cols, depth, px, py, c, s, things, wide)
    return bytearray().join([col * wide for col in cols])


def _draw_things(cols, depth, px, py, c, s, things, wide):
    seen = []
    for x, y, pic in things:
        away = (x - px) * c + (y - py) * s
        if 0.3 < away < 14:
            right = (y - py) * c - (x - px) * s
            if abs(right) < away * SIDE + 0.5:
                seen.append((away, right, pic))
    seen.sort(key=lambda t: -t[0])                      # far ones first
    n = len(cols)
    for away, right, pic in seen:
        half = min(TALLEST, int(FOCAL / 2 / away))
        h, rows = HEIGHTS[half], ROWS[half]
        top = (H - h) // 2
        wide_px = h * pic.w / SIZE
        left = W / 2 + right / away * FOCAL - wide_px / 2
        step = pic.w / wide_px * wide                   # picture columns per ray
        i = max(0, math.ceil(left / wide - 0.5))
        if away >= max(depth[i:int((left + wide_px) / wide) + 1] or (0,)):
            continue                                    # completely behind a wall
        u = ((i + 0.5) * wide - left) * pic.w / wide_px
        while i < n and u < pic.w:
            if away < depth[i]:
                table, runs = pic.cols[int(u)]
                for a, b in runs:
                    y0 = max(0, top - (-a * h // SIZE))
                    y1 = min(H, top - (-b * h // SIZE))
                    if y0 < y1:
                        o, e = (H - y1) * 2, (H - y0) * 2
                        col = cols[i]
                        cols[i] = col[:o] + rows[o:e].translate(table) + col[e:]
            i += 1
            u += step

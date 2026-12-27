"""Drawing for Climb the Planet. Standard library only.

A Surface keeps pixels the way the Pager's screen does: RGB565, one slice per
screen column, bottom pixel first. A 480x222 Surface is therefore byte for byte
what the Pager's framebuffer expects, and columns can be copied as whole slices.
"""
import os
import struct

from font import FONT

CLEAR = 0xF81F          # "transparent" marker in art files


def rgb(r, g, b):
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


class Sprite:
    """Columns of opaque runs: cols[x] = [(top, bottom, pixels bottom-first), ...]"""

    def __init__(self, w, h, cols):
        self.w, self.h, self.cols = w, h, cols


def sprite_from_grid(grid):
    """grid[y][x] = RGB565 value or None."""
    h, w = len(grid), max(len(r) for r in grid)
    cols = []
    for x in range(w):
        runs, y = [], 0
        while y < h:
            if x < len(grid[y]) and grid[y][x] is not None:
                top = y
                px = []
                while y < h and x < len(grid[y]) and grid[y][x] is not None:
                    px.append(grid[y][x])
                    y += 1
                px.reverse()
                runs.append((top, y, struct.pack("<%dH" % len(px), *px)))
            else:
                y += 1
        cols.append(runs)
    return Sprite(w, h, cols)


def sprite_from_text(rows, palette, flip=False):
    w = max(len(r) for r in rows)
    grid = []
    for r in rows:
        line = [palette.get(c) for c in r.ljust(w, ".")]
        grid.append(line[::-1] if flip else line)
    return sprite_from_grid(grid)


def load_art(path):
    with open(path) as f:                   # hex text: survives any upload mode
        data = bytes.fromhex(f.read())
    w, h = struct.unpack_from("<HH", data)
    px = struct.unpack_from("<%dH" % (w * h), data, 4)
    grid = [[None] * w for _ in range(h)]
    for x in range(w):
        for k in range(h):
            v = px[x * h + k]
            if v != CLEAR:
                grid[h - 1 - k][x] = v
    return sprite_from_grid(grid)


_text = {}


def text_sprite(text, color, size=1):
    key = (text, color, size)
    s = _text.get(key)
    if s is None:
        cols = []
        for ch in text:
            o = ord(ch) if 32 <= ord(ch) <= 126 else 63
            for c in range(6):
                bits = FONT[(o - 32) * 5 + c] if c < 5 else 0
                runs, y = [], 0
                while y < 7:
                    if bits >> y & 1:
                        top = y
                        while y < 7 and bits >> y & 1:
                            y += 1
                        runs.append((top * size, y * size, struct.pack("<H", color) * ((y - top) * size)))
                    else:
                        y += 1
                cols.extend([runs] * size)
        if len(_text) > 200:
            _text.clear()
        s = _text[key] = Sprite(len(cols), 7 * size, cols)
    return s


class Surface:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 2)
        self.clip = 0                       # rows above this are never drawn on
        self.shown = None                   # background position of the last blit_window
        self.drawn = []                     # (first, last + 1) columns drawn on since then

    def fill(self, color):
        self.buf[:] = struct.pack("<H", color) * (self.w * self.h)
        self.shown, self.drawn = None, []

    def rect(self, x, y, w, h, color):
        x0, x1 = max(0, int(x)), min(self.w, int(x) + w)
        y0, y1 = max(self.clip, int(y)), min(self.h, int(y) + h)
        if x0 >= x1 or y0 >= y1:
            return
        self.drawn.append((x0, x1))
        seg = struct.pack("<H", color) * (y1 - y0)
        n, H, buf = len(seg), self.h, self.buf
        for X in range(x0, x1):
            o = (X * H + H - y1) * 2
            buf[o:o + n] = seg

    def line(self, x0, y0, x1, y1, color, step=1):
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        c = struct.pack("<H", color)
        H, buf = self.h, self.buf
        self.drawn.append((max(0, min(x0, x1)), min(self.w, max(x0, x1) + 1)))
        for i in range(0, n + 1, step):
            x, y = x0 + (x1 - x0) * i // n, y0 + (y1 - y0) * i // n
            if 0 <= x < self.w and self.clip <= y < H:
                o = (x * H + H - 1 - y) * 2
                buf[o:o + 2] = c

    def draw(self, s, x, y):
        x, y = int(x), int(y)
        H, W, buf, clip = self.h, self.w, self.buf, self.clip
        if y >= H or y + s.h <= clip or x >= W or x + s.w <= 0:
            return
        self.drawn.append((max(0, x), min(W, x + s.w)))
        inside = y >= clip and y + s.h <= H
        for i, runs in enumerate(s.cols):
            X = x + i
            if not runs or X < 0 or X >= W:
                continue
            base = (X * H + H - y) * 2
            for top, bot, px in runs:
                if inside:
                    o = base - bot * 2
                    buf[o:o + len(px)] = px
                else:
                    t, b = max(top, clip - y), min(bot, H - y)
                    if t < b:
                        o = base - b * 2
                        buf[o:o + (b - t) * 2] = px[(bot - b) * 2:(bot - t) * 2]

    def text(self, x, y, text, color, size=1):
        self.draw(text_sprite(text, color, size), x, y)

    def center(self, y, text, color, size=1, cx=None):
        cx = self.w // 2 if cx is None else cx
        self.text(cx - (len(text) * 6 - 1) * size // 2, y, text, color, size)

    def blit_window(self, bg, top, rows):
        """Copies `rows` rows of an equally wide, taller Surface into our bottom rows."""
        n, src = rows * 2, (bg.h - top - rows) * 2
        a, b, dst, data = self.h * 2, bg.h * 2, self.buf, bg.buf
        if self.shown == top:               # same view: only clean up what was drawn on
            columns = set()
            for x0, x1 in self.drawn:
                columns.update(range(x0, x1))
        else:
            columns = range(self.w)
        for x in columns:
            o, s = x * a, x * b + src
            dst[o:o + n] = data[s:s + n]
        self.shown, self.drawn = top, []

    def save_png(self, path, scale=1):
        import zlib
        px = struct.unpack("<%dH" % (self.w * self.h), self.buf)
        raw = bytearray()
        for y in range(self.h):
            row = bytearray()
            for x in range(self.w):
                v = px[x * self.h + self.h - 1 - y]
                row += bytes(((v >> 8) & 0xF8, (v >> 3) & 0xFC, (v << 3) & 0xF8)) * scale
            raw += (b"\0" + row) * scale

        def chunk(k, d):
            return struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d))
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n"
                    + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w * scale, self.h * scale, 8, 2, 0, 0, 0))
                    + chunk(b"IDAT", zlib.compress(bytes(raw))) + chunk(b"IEND", b""))


def art_path(name):
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, "art", name)
    return path if os.path.exists(path) else os.path.join(here, name)

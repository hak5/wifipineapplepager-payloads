"""Flat drawing: text, sprites and PNG screenshots. Standard library only.

A Surface keeps pixels the way the Pager's screen does: RGB565, one slice per
screen column, bottom pixel first. A 480x222 Surface is therefore byte for byte
what the Pager's framebuffer expects, and columns can be copied as whole slices.
"""
import struct

from font import FONT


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


def merged(spans):
    """Overlapping or nearly touching (first, last + 1) pairs joined together."""
    out = []
    for a, b in sorted(spans):
        if out and a <= out[-1][1] + 8:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [tuple(span) for span in out]


class Surface:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.buf = bytearray(w * h * 2)
        self.touched = []                   # (first, last + 1) columns drawn on since this was last emptied

    def fill(self, color):
        self.buf[:] = struct.pack("<H", color) * (self.w * self.h)

    def rect(self, x, y, w, h, color):
        x0, x1 = max(0, int(x)), min(self.w, int(x) + w)
        y0, y1 = max(0, int(y)), min(self.h, int(y) + h)
        if x0 >= x1 or y0 >= y1:
            return
        self.touched.append((x0, x1))
        H, buf = self.h, self.buf
        if x1 - x0 > 2 * (y1 - y0):                     # wide and flat: fill row by row, which takes fewer steps
            end, across = x1 * H * 2, H * 2
            low, high = bytes((color & 255,)) * (x1 - x0), bytes((color >> 8,)) * (x1 - x0)
            for y in range(y0, y1):
                o = (x0 * H + H - 1 - y) * 2
                buf[o:end:across] = low
                buf[o + 1:end:across] = high
            return
        seg = struct.pack("<H", color) * (y1 - y0)
        n = len(seg)
        for X in range(x0, x1):
            o = (X * H + H - y1) * 2
            buf[o:o + n] = seg

    def line(self, x0, y0, x1, y1, color, step=1):
        x0, y0, x1, y1 = int(x0), int(y0), int(x1), int(y1)
        n = max(abs(x1 - x0), abs(y1 - y0), 1)
        c = struct.pack("<H", color)
        H, buf = self.h, self.buf
        self.touched.append((max(0, min(x0, x1)), min(self.w, max(x0, x1) + 1)))
        for i in range(0, n + 1, step):
            x, y = x0 + (x1 - x0) * i // n, y0 + (y1 - y0) * i // n
            if 0 <= x < self.w and 0 <= y < H:
                o = (x * H + H - 1 - y) * 2
                buf[o:o + 2] = c

    def rope(self, x0, y0, x1, y1, color, edge, wide=2):
        """A thick line that is taller than it is wide, drawn column by column."""
        if x1 < x0:
            x0, y0, x1, y1 = x1, y1, x0, y0
        low, high = int(min(y0, y1)), int(max(y0, y1))
        if x1 - x0 < 3:                                     # straight down
            x = int((x0 + x1) / 2)
            self.rect(x - wide, low, wide * 2 + 1, high - low, edge)
            self.rect(x - wide + 1, low, wide * 2 - 1, high - low, color)
            return
        slope = (y1 - y0) / (x1 - x0)
        for part, shade in ((wide, edge), (wide - 1, color)):
            half = part * max(1, abs(slope)) + 0.5
            for x in range(int(x0) - part, int(x1) + part + 1):
                y = y0 + (x - x0) * slope
                top, end = max(low, int(y - half)), min(high, int(y + half) + 1)
                if end > top:
                    self.rect(x, top, 1, end - top, shade)

    def draw(self, s, x, y):
        x, y = int(x), int(y)
        H, W, buf = self.h, self.w, self.buf
        if y >= H or y + s.h <= 0 or x >= W or x + s.w <= 0:
            return
        self.touched.append((max(0, x), min(W, x + s.w)))
        inside = y >= 0 and y + s.h <= H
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
                    t, b = max(top, -y), min(bot, H - y)
                    if t < b:
                        o = base - b * 2
                        buf[o:o + (b - t) * 2] = px[(bot - b) * 2:(bot - t) * 2]

    def text(self, x, y, text, color, size=1):
        self.draw(text_sprite(text, color, size), x, y)

    def center(self, y, text, color, size=1, cx=None):
        cx = self.w // 2 if cx is None else cx
        self.text(cx - (len(text) * 6 - 1) * size // 2, y, text, color, size)

    def copy(self, other, spans):
        """Copies whole columns from a Surface of the same size."""
        n, buf, data = self.h * 2, self.buf, other.buf
        for x0, x1 in spans:
            buf[x0 * n:x1 * n] = data[x0 * n:x1 * n]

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

#!/usr/bin/env python3
"""skit — Shard art kit (Pillow).

Bold, sharp-edged and colourful: angled panels, slanted highlight bars, glass
"shards" in seven accent colours on a deep indigo base, and an angular stroke
font with square joints. Everything is drawn at SS x and downsampled.
Coordinates are OUTPUT pixels. Art primitives adapted from the Imperial kit.
"""
import math, os, random
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops

SS = 4
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))           # theme root
STOCK = os.path.join(ROOT, '..', '..', 'base', 'wargames')

# ---------------------------------------------------------------- palette
BG     = (12, 10, 31)       # deep indigo screen
BG2    = (20, 16, 48)       # raised panel
BG3    = (32, 26, 72)       # panel highlight / key face
LINE   = (64, 56, 128)      # quiet rules
MUTED  = (138, 132, 190)    # secondary text / lavender gray
WHITE  = (240, 238, 255)    # normal text
CYAN   = (0, 224, 255)
PINK   = (255, 46, 147)
LIME   = (170, 255, 20)
ORANGE = (255, 140, 26)
VIOLET = (152, 96, 255)
YELLOW = (255, 228, 54)
RED    = (255, 62, 82)
ACCENTS = [CYAN, PINK, LIME, ORANGE, VIOLET, YELLOW]
def rgba(c, a=255):
    return (c[0], c[1], c[2], a)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Art:
    def __init__(self, w, h, bg=(0, 0, 0, 0)):
        self.w, self.h = w, h
        bg = bg if len(bg) == 4 else rgba(bg)
        self.im = Image.new('RGBA', (w * SS, h * SS), bg)
        self.d = ImageDraw.Draw(self.im)

    # -- coordinate helpers
    @staticmethod
    def S(v):
        return v * SS

    def pts(self, pts):
        return [(x * SS, y * SS) for x, y in pts]

    # -- primitives (all coords in output px). Colours with alpha < 255 are
    #    BLENDED (drawn on a scratch tile and alpha-composited), never punched.
    def _blend(self, pts, pad, fn, colors):
        if all(c is None or len(c) < 4 or c[3] == 255 for c in colors):
            fn(self.d, 0, 0)
            return
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        x0 = int(max(0, min(xs) - pad)); y0 = int(max(0, min(ys) - pad))
        x1 = int(min(self.im.width, max(xs) + pad + 2)); y1 = int(min(self.im.height, max(ys) + pad + 2))
        if x1 <= x0 or y1 <= y0:
            return
        tmp = Image.new('RGBA', (x1 - x0, y1 - y0), (0, 0, 0, 0))
        fn(ImageDraw.Draw(tmp), -x0, -y0)
        self.im.alpha_composite(tmp, (x0, y0))

    def rect(self, x, y, w, h, fill=None, outline=None, width=1):
        f, o = _c(fill), _c(outline)
        box = [x * SS, y * SS, (x + w) * SS - 1, (y + h) * SS - 1]
        wd = int(width * SS) if outline else 0
        self._blend([(box[0], box[1]), (box[2], box[3])], 2,
                    lambda d, dx, dy: d.rectangle([box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy], fill=f, outline=o, width=wd), [f, o])

    def poly(self, pts, fill=None, outline=None, width=1):
        p = self.pts(pts)
        f, o = _c(fill), _c(outline)
        wd = max(1, int(width * SS))
        def fn(d, dx, dy):
            q = [(x + dx, y + dy) for x, y in p]
            if f is not None:
                d.polygon(q, fill=f)
            if o is not None:
                d.line(q + [q[0]], fill=o, width=wd, joint='curve')
        self._blend(p, wd + 2, fn, [f, o])

    def line(self, pts, c, width=1):
        p = self.pts(pts)
        col = _c(c); wd = max(1, int(round(width * SS)))
        self._blend(p, wd + 2, lambda d, dx, dy: d.line([(x + dx, y + dy) for x, y in p], fill=col, width=wd, joint='curve'), [col])

    def ellipse(self, cx, cy, rx, ry=None, fill=None, outline=None, width=1):
        ry = rx if ry is None else ry
        box = [(cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS]
        f, o = _c(fill), _c(outline); wd = int(width * SS) if outline else 0
        self._blend([(box[0], box[1]), (box[2], box[3])], 2,
                    lambda d, dx, dy: d.ellipse([box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy], fill=f, outline=o, width=wd), [f, o])

    def arc(self, cx, cy, r, a0, a1, c, width=1):
        box = [(cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS]
        col = _c(c); wd = max(1, int(width * SS))
        self._blend([(box[0], box[1]), (box[2], box[3])], 2,
                    lambda d, dx, dy: d.arc([box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy], a0, a1, fill=col, width=wd), [col])

    def vgrad(self, x, y, w, h, top, bot, alpha=255):
        if alpha < 255:
            l = self.layer(); l.vgrad(x, y, w, h, top, bot); l.im.putalpha(l.im.getchannel('A').point(lambda v: v * alpha // 255)); self.add(l); return
        for j in range(int(h * SS)):
            t = j / max(1, h * SS - 1)
            c = mix(top, bot, t)
            self.d.line([(x * SS, y * SS + j), ((x + w) * SS - 1, y * SS + j)], fill=rgba(c, alpha))

    def hgrad(self, x, y, w, h, left, right, alpha=255):
        for i in range(int(w * SS)):
            t = i / max(1, w * SS - 1)
            self.d.line([(x * SS + i, y * SS), (x * SS + i, (y + h) * SS - 1)], fill=rgba(mix(left, right, t), alpha))

    def paste(self, img, x, y):
        """Paste an output-scale RGBA image (upsampled)."""
        big = img.resize((img.width * SS, img.height * SS), Image.NEAREST)
        self.im.alpha_composite(big, (int(x * SS), int(y * SS)))

    # -- layering / glow
    def layer(self):
        return Art(self.w, self.h)

    def add(self, other, blur=0, strength=1.0):
        im = other.im
        if blur:
            im = im.filter(ImageFilter.GaussianBlur(blur * SS))
        if strength != 1.0:
            a = im.getchannel('A').point(lambda v: min(255, int(v * strength)))
            im = im.copy(); im.putalpha(a)
        self.im.alpha_composite(im)

    def glow(self, other, blur=3, strength=1.6):
        """Composite other's blurred glow, then other itself on top."""
        self.add(other, blur=blur, strength=strength)
        self.add(other)

    def mask_to(self, x, y, w, h):
        """Clear everything outside a rect."""
        m = Image.new('L', self.im.size, 0)
        ImageDraw.Draw(m).rectangle([x * SS, y * SS, (x + w) * SS - 1, (y + h) * SS - 1], fill=255)
        a = ImageChops.multiply(self.im.getchannel('A'), m)
        self.im.putalpha(a)

    def mask_poly(self, pts):
        m = Image.new('L', self.im.size, 0)
        ImageDraw.Draw(m).polygon(self.pts(pts), fill=255)
        self.im.putalpha(ImageChops.multiply(self.im.getchannel('A'), m))

    def out(self):
        return self.im.resize((self.w, self.h), Image.LANCZOS)

    def save(self, rel, quantize=False):
        path = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        save_png(self.out(), path)
        return path


def _c(c):
    if c is None:
        return None
    return c if len(c) == 4 else rgba(c)


def save_png(img, path):
    img.save(path, optimize=True)


def load(rel):
    return Image.open(os.path.join(ROOT, rel)).convert('RGBA')


def png_size(rel):
    with Image.open(os.path.join(ROOT, rel)) as im:
        return im.size


# ---------------------------------------------------------------- fonts
# Angular "Imperial display" stroke font on a 4x6 grid.
_O = [(1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6), (0, 5), (0, 1), (1, 0)]
_P = [(0, 6), (0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)]
GLYPHS = {
    'A': [[(0, 6), (0, 1), (1, 0), (3, 0), (4, 1), (4, 6)], [(0, 3.5), (4, 3.5)]],
    'B': [[(0, 0), (3, 0), (4, 1), (4, 2), (3, 3), (0, 3)], [(3, 3), (4, 4), (4, 5), (3, 6), (0, 6), (0, 0)]],
    'C': [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5)]],
    'D': [[(0, 0), (3, 0), (4, 1), (4, 5), (3, 6), (0, 6), (0, 0)]],
    'E': [[(4, 0), (0, 0), (0, 6), (4, 6)], [(0, 3), (3, 3)]],
    'F': [[(4, 0), (0, 0), (0, 6)], [(0, 3), (3, 3)]],
    'G': [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 3.5), (2, 3.5)]],
    'H': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 3), (4, 3)]],
    'I': [[(1, 0), (3, 0)], [(2, 0), (2, 6)], [(1, 6), (3, 6)]],
    'J': [[(4, 0), (4, 5), (3, 6), (1, 6), (0, 5)]],
    'K': [[(0, 0), (0, 6)], [(4, 0), (1, 3), (0, 3)], [(1, 3), (4, 6)]],
    'L': [[(0, 0), (0, 6), (4, 6)]],
    'M': [[(0, 6), (0, 0), (2, 3), (4, 0), (4, 6)]],
    'N': [[(0, 6), (0, 0), (4, 6), (4, 0)]],
    'O': [_O],
    'P': [_P],
    'Q': [_O, [(2.5, 4.5), (4, 6)]],
    'R': [_P, [(2, 3), (4, 6)]],
    'S': [[(4, 1), (3, 0), (1, 0), (0, 1), (0, 2), (1, 3), (3, 3), (4, 4), (4, 5), (3, 6), (1, 6), (0, 5)]],
    'T': [[(0, 0), (4, 0)], [(2, 0), (2, 6)]],
    'U': [[(0, 0), (0, 5), (1, 6), (3, 6), (4, 5), (4, 0)]],
    'V': [[(0, 0), (0, 3), (2, 6), (4, 3), (4, 0)]],
    'W': [[(0, 0), (0, 6), (2, 4), (4, 6), (4, 0)]],
    'X': [[(0, 0), (4, 6)], [(4, 0), (0, 6)]],
    'Y': [[(0, 0), (2, 3), (4, 0)], [(2, 3), (2, 6)]],
    'Z': [[(0, 0), (4, 0), (0, 6), (4, 6)]],
    '0': [_O, [(4, 1), (0, 5)]],
    '1': [[(1, 1), (2, 0), (2, 6)], [(1, 6), (3, 6)]],
    '2': [[(0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (0, 6), (4, 6)]],
    '3': [[(0, 0), (4, 0), (2, 2.5), (3, 2.5), (4, 3.5), (4, 5), (3, 6), (1, 6), (0, 5)]],
    '4': [[(3, 6), (3, 0), (0, 4), (4, 4)]],
    '5': [[(4, 0), (0, 0), (0, 3), (3, 3), (4, 4), (4, 5), (3, 6), (0, 6)]],
    '6': [[(3, 0), (1, 0), (0, 1), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3), (0, 3)]],
    '7': [[(0, 0), (4, 0), (4, 1), (1.5, 6)]],
    '8': [[(1, 0), (3, 0), (4, 1), (4, 2), (3, 3), (1, 3), (0, 2), (0, 1), (1, 0)],
          [(1, 3), (0, 4), (0, 5), (1, 6), (3, 6), (4, 5), (4, 4), (3, 3)]],
    '9': [[(4, 3), (1, 3), (0, 2), (0, 1), (1, 0), (3, 0), (4, 1), (4, 5), (3, 6), (1, 6)]],
    '-': [[(1, 3), (3, 3)]],
    '/': [[(4, 0), (0, 6)]],
    '>': [[(1, 1), (3, 3), (1, 5)]],
    '<': [[(3, 1), (1, 3), (3, 5)]],
    '+': [[(2, 1.5), (2, 4.5)], [(0.5, 3), (3.5, 3)]],
    '=': [[(0.5, 2), (3.5, 2)], [(0.5, 4), (3.5, 4)]],
    '!': [[(2, 0), (2, 4)]],
    '?': [[(0, 1), (1, 0), (3, 0), (4, 1), (4, 2), (2, 3.3), (2, 4.2)]],
    '%': [[(4, 0), (0, 6)]],
    "'": [[(2, 0), (2, 1.5)]],
    '(': [[(3, 0), (2, 1), (2, 5), (3, 6)]],
    ')': [[(1, 0), (2, 1), (2, 5), (1, 6)]],
    '_': [[(0, 6), (4, 6)]],
    '[': [[(3, 0), (1.5, 0), (1.5, 6), (3, 6)]],
    ']': [[(1, 0), (2.5, 0), (2.5, 6), (1, 6)]],
    ' ': [],
    ',': [[(2, 6), (1.3, 7.2)]],
    '^': [[(1, 3), (2, 1.5), (3, 3)]],
    '.': [], ':': [],
}
DOTS = {'.': [(2, 6)], ',': [(2, 6)], ':': [(2, 1.5), (2, 5)], '!': [(2, 6)], '?': [(2, 6)],
        '%': [(0.6, 0.8), (3.4, 5.2)]}
NARROW = {'.': 2, ',': 2, ':': 2, '!': 2, "'": 2, ' ': 2.6, 'I': 4, '1': 4}

GLYPHS['.'] = []; GLYPHS[':'] = []
GLYPHS['&'] = [[(4, 6), (1, 2), (1, 1), (2, 0), (3, 1), (3, 2), (0, 4.5), (0, 5), (1, 6), (2.5, 6), (4, 4)]]


def stext_width(s, h, spacing=1.4):
    u = h / 6.0
    return sum((NARROW.get(ch, 4) + spacing) * u for ch in s.upper()) - (spacing * u if s else 0)


def stext(art, s, x, y, h, color, weight=None, spacing=1.4, align='left', italic=0.0, colors=None):
    """Angular display text with square joints. h = cap height. italic = shear (x per y)."""
    u = h / 6.0
    weight = weight or max(1.4, h / 6.0)
    tw = stext_width(s, h, spacing)
    if align == 'center':
        x -= tw / 2
    elif align == 'right':
        x -= tw
    cx = x
    for i, ch in enumerate(s.upper()):
        col = colors[i % len(colors)] if colors else color
        cw = NARROW.get(ch, 4)
        off = (cw - 4) / 2.0
        def P(gx, gy):
            yy = y + gy * u
            return (cx + (gx + off) * u + (h - gy * u) * italic, yy)
        for stroke in GLYPHS.get(ch, GLYPHS['?']):
            p = [P(gx, gy) for gx, gy in stroke]
            if len(p) == 1:
                p = p * 2
            art.line(p, col, weight)
            hw = weight / 2
            for px, py in p:
                art.rect(px - hw, py - hw, weight, weight, fill=col)
        for gx, gy in DOTS.get(ch, []):
            px, py = P(gx, gy)
            art.rect(px - weight * 0.6, py - weight * 0.6, weight * 1.2, weight * 1.2, fill=col)
        cx += (cw + spacing) * u
    return tw


_FONTS = {}


def font(size):
    if size not in _FONTS:
        _FONTS[size] = ImageFont.load_default(size=size * SS)
    return _FONTS[size]


def ftext(art, s, x, y, size, color, align='left'):
    """Mixed-case UI text (Pillow built-in font), y = top of glyph box."""
    f = font(size)
    bbox = art.d.textbbox((0, 0), s, font=f)
    w = (bbox[2] - bbox[0]) / SS
    if align == 'center':
        x -= w / 2
    elif align == 'right':
        x -= w
    art.d.text((x * SS - bbox[0], y * SS - bbox[1]), s, font=f, fill=_c(color))
    return w


def ftext_width(s, size):
    b = font(size).getbbox(s)
    return (b[2] - b[0]) / SS


# ---------------------------------------------------------------- shapes
def para(x, y, w, h, s):
    """Parallelogram leaning right: bottom-left at x, top-left at x+s."""
    return [(x + s, y), (x + w, y), (x + w - s, y + h), (x, y + h)]


def cut(x, y, w, h, c):
    """Rectangle with the top-left and bottom-right corners cut (sharp 'shard' panel)."""
    if isinstance(c, (int, float)):
        c = (c, c)
    a, b = c
    return [(x + a, y), (x + w, y), (x + w, y + h - b), (x + w - b, y + h), (x, y + h), (x, y + a)]


def panel(art, x, y, w, h, accent, c=10, fill=BG2, width=2, inner=True):
    art.poly(cut(x, y, w, h, c), fill=fill)
    art.poly(cut(x, y, w, h, c), outline=accent, width=width)
    if inner:   # accent corner ticks
        art.poly([(x, y + c + 4), (x + c + 4, y), (x + c + 12, y), (x, y + c + 12)], fill=accent)
        art.poly([(x + w, y + h - c - 4), (x + w - c - 4, y + h), (x + w - c - 12, y + h), (x + w, y + h - c - 12)], fill=accent)


def shards(art, x, y, w, h, seed=1, n=7, alpha=34, colors=None, big=1.0):
    """Translucent glass shards (triangles) scattered in a box."""
    rnd = random.Random(seed)
    colors = colors or ACCENTS
    for i in range(n):
        c = colors[i % len(colors)]
        cx, cy = x + rnd.random() * w, y + rnd.random() * h
        r = (20 + rnd.random() * 60) * big
        a0 = rnd.random() * math.tau
        pts = [(cx + r * math.cos(a0 + k * 2.2 + rnd.random() * 0.5), cy + r * 0.8 * math.sin(a0 + k * 2.2 + rnd.random() * 0.5)) for k in range(3)]
        art.poly(pts, fill=c + (alpha,))
        art.line([pts[0], pts[1]], c + (min(255, alpha * 4),), 1)


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def tint(accent, t=0.26):
    return mix(BG, accent, t)


def bar(w, h, accent, slant=None):
    """Selected-row highlight: dark accent tint, solid accent blade on the left,
    accent baseline, sharp slanted right end. Returns an RGBA image (w x h)."""
    s = slant if slant is not None else min(10, h // 3)
    a = Art(w, h)
    a.poly(para(0, 0, w, h, s), fill=mix((44, 30, 104), accent, 0.12))
    a.poly([(0, h), (s, 0), (s + 6, 0), (6, h)], fill=accent)                 # blade
    a.poly([(6, h - 2), (w - 2, h - 2), (w - 2 - 2 * s / h, h), (6, h)], fill=accent)   # baseline
    a.poly([(w - 1.5, 0), (w, 0), (w - s, h), (w - s - 1.5, h)], fill=accent)  # right cut
    return a.out()


def put(img, rel):
    p = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    img.save(p, optimize=True)
    return p


def stock(rel):
    return Image.open(os.path.join(STOCK, rel)).convert('RGBA')


def stock_size(rel):
    with Image.open(os.path.join(STOCK, rel)) as im:
        return im.size


def screen(color=BG):
    return Art(480, 222, color + (255,))


def flat(img, color):
    """Keep alpha, paint a flat colour (what the firmware's recolor does)."""
    out = Image.new('RGBA', img.size, color + (255,))
    out.putalpha(img.getchannel('A'))
    return out


def alpha_of(img, thresh=None):
    """Alpha mask scaled by luminance of stock glyphs that draw dark-on-transparent detail."""
    return img.getchannel('A')

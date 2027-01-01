#!/usr/bin/env python3
"""
gen_ui.py - Shard-themed Pager Jukebox "now playing" UI with DEVICE-SIDE dynamic
text + live progress.

The Pager has no Python and /dev/fb0 is a rotated 222x480 RGB565 panel, so the
device can only `cat`/`dd` bytes. This script pre-renders, already rotated into
fb0 orientation:

  frames/base.raw         static UI (indigo panels, EQ shards, empty progress track)
  frames/glyphs/{B,S}_XX.raw   per-character tiles (B_=big title, S_=small)
  frames/paused.raw       a PAUSED badge tile
  frames/fill.raw         one progress-fill row segment (pink)
  frames/layout.sh        exact landscape coords + cell sizes for payload.sh

The payload composes the live screen by stamping glyph tiles (title, counter,
MM:SS times) into a copy of base.raw and extending the progress fill, then
`cat`s it to /dev/fb0. All offsets come from the SAME formula used here.

Verification path (no physical screen needed):
  gen_ui.py build
  gen_ui.py preview --title "..." --counter "..." --elapsed 72 --total 220
      -> writes frames/_preview.png AND frames/_expected.raw (byte-exact ref)
  ...device composes the same state; pull it back; diff vs _expected.raw.

Shard palette + angular stroke font come from the bundled skit.py (Pillow).
"""
import os, sys, argparse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import skit as S

W, H = 480, 222
FB_W, FB_H = 222, 480
STRIDE = FB_W * 2  # 444

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.normpath(os.path.join(HERE, "..", "frames"))
GLYPHDIR = os.path.join(FRAMES, "glyphs")

# ---- Shard colours (from skit) ----
BG, BG2, BG3 = S.BG, S.BG2, S.BG3
PINK, CYAN, LIME, ORANGE, VIOLET, YELLOW = S.PINK, S.CYAN, S.LIME, S.ORANGE, S.VIOLET, S.YELLOW
WHITE, MUTED, LINE, RED = S.WHITE, S.MUTED, S.LINE, S.RED
TBG = BG2                       # flat colour behind all dynamic text
ACCENT = PINK                   # Payloads colour in Shard

# ---- glyph cells (landscape px) ----
BIG = dict(h=16, CW=13, CH=21, top=2)    # title
SML = dict(h=10, CW=9,  CH=14, top=2)    # counter + times

# ---- dynamic-field layout (landscape origin = top-left of first cell) ----
LAYOUT = dict(
    # right info panel interior starts ~x150
    T_LX=152, T_LY=50, T_MAX=23,         # title (BIG)
    C_LX=152, C_LY=33, C_MAX=16,         # "TRACK i / n" (SML)
    TE_LX=152, TE_LY=176, TE_MAX=5,      # elapsed MM:SS (SML)
    TT_LX=398, TT_LY=176, TT_MAX=5,      # total MM:SS (SML, right side)
    # progress bar fillable rect (landscape)
    P_LX=152, P_LY=164, P_W=294, P_TH=8,
)

CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -.:/()'&+,!?"


# ----------------------------------------------------------------- rotation
def canvas_to_raw(rgba_bytes, w, h):
    """RGBA bytes (w*h*4, row-major) -> fb-oriented RGB565 raw, cw rotation.
    Output layout: w rows x h cols (each row h*2 bytes)."""
    out = bytearray(w * h * 2)
    for sy in range(h):
        base = sy * w * 4
        for sx in range(w):
            o = base + sx * 4
            r, g, b = rgba_bytes[o], rgba_bytes[o + 1], rgba_bytes[o + 2]
            dx = h - 1 - sy      # fb x (0..h-1)
            dy = sx              # fb y (0..w-1)
            d = (dy * h + dx) * 2
            v = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            out[d] = v & 0xFF
            out[d + 1] = (v >> 8) & 0xFF
    return bytes(out)


def art_to_rgba(art):
    return art.out().convert("RGBA").tobytes()


def fb_offset(lx, ly, CH):
    """Byte offset in base.raw of the top-left of a cell/rect at landscape
    (lx, ly) whose landscape height is CH. Row r (0..CW-1) adds r*STRIDE."""
    return lx * STRIDE + (FB_W - ly - CH) * 2


# ----------------------------------------------------------------- base frame
def draw_base():
    a = S.screen(BG)
    S.shards(a, 0, 0, W, H, seed=7, n=9, alpha=22)

    # top bar
    S.stext(a, "JUKEBOX", 12, 5, 17, PINK, weight=2.4)
    a.poly(S.para(116, 4, 82, 19, 5), outline=LINE, width=1)
    S.ftext(a, "PLAYING", 127, 7, 11, LIME)
    S.ftext(a, "94%", 454, 6, 11, MUTED, align="right")
    a.line([(10, 25), (470, 25)], ACCENT, 1)

    # left art panel (static): a shard "disc" + EQ shards
    S.panel(a, 10, 30, 128, 162, CYAN, c=12)
    cx, cy = 74, 86
    for i, (rr, col) in enumerate([(42, VIOLET), (34, CYAN), (24, PINK)]):
        a.ellipse(cx, cy, rr, rr, outline=col, width=2)
    a.ellipse(cx, cy, 10, 10, fill=PINK)
    a.ellipse(cx, cy, 3, 3, fill=BG)
    # power glyph
    a.line([(cx, cy - 12), (cx, cy - 4)], BG, 2)
    # static EQ shard bars along the bottom of the art panel
    eqcols = [CYAN, PINK, LIME, ORANGE, VIOLET, YELLOW, CYAN, PINK, LIME, ORANGE]
    ex, ey, ew, eh = 20, 134, 108, 46
    n = len(eqcols)
    step = ew / n
    hs = [0.45, 0.8, 0.6, 1.0, 0.72, 0.5, 0.9, 0.66, 0.84, 0.55]
    for i in range(n):
        bh = max(4, int(eh * hs[i]))
        bx = ex + int(i * step)
        by = ey + (eh - bh)
        a.poly(S.para(bx, by, int(step) - 2, bh, 3), fill=eqcols[i])

    # right info panel (dynamic text lives here, on flat TBG)
    S.panel(a, 144, 30, 324, 162, ACCENT, c=12, fill=TBG)

    # static subtitle under the (dynamic) title
    S.ftext(a, "SHARD  //  NOW PLAYING", 152, 73, 11, MUTED)
    a.line([(152, 92), (446, 92)], LINE, 1)

    # empty progress track (cut-corner), fill drawn by device on top
    L = LAYOUT
    a.poly(S.cut(L["P_LX"] - 2, L["P_LY"] - 2, L["P_W"] + 4, L["P_TH"] + 4, 3), fill=BG3)

    # bottom control hints (bigger = readable)
    a.line([(10, 194), (470, 194)], LINE, 1)
    def btn(x, w, label, col, tcol):
        a.poly(S.cut(x, 197, w, 23, 4), fill=col)
        S.ftext(a, label, x + w // 2, 202, 12, tcol, align="center")
    # A/B buttons are grouped on the left; the d-pad hints are on the right
    btn(12, 56, "B  EXIT", RED, WHITE)
    btn(74, 108, "A  PLAY/PAUSE", LIME, BG)
    # d-pad: left/right = track, up/down = source folder
    S.ftext(a, "< > TRACK   ^v SOURCE", 468, 202, 12, MUTED, align="right")
    return a


# ----------------------------------------------------------------- glyph tiles
def render_glyph(ch, spec):
    """One monospace cell (CW x CH landscape) on flat TBG with the Shard glyph,
    returned as rotated fb bytes (CW rows x CH cols)."""
    CW, CHt, h, top = spec["CW"], spec["CH"], spec["h"], spec["top"]
    a = S.Art(CW, CHt, bg=TBG + (255,))
    if ch != " ":
        # centre the 4-wide glyph grid in the cell
        gx = (CW - h * 4 / 6.0) / 2.0
        S.stext(a, ch, gx, top, h, WHITE, weight=max(1.6, h / 6.0 + 0.3))
    return canvas_to_raw(art_to_rgba(a), CW, CHt)


def build_glyphs():
    os.makedirs(GLYPHDIR, exist_ok=True)
    for prefix, spec in (("B", BIG), ("S", SML)):
        for ch in CHARSET:
            raw = render_glyph(ch, spec)
            open(os.path.join(GLYPHDIR, "%s_%02X.raw" % (prefix, ord(ch))), "wb").write(raw)
    # progress fill: one landscape row (1px tall x P_W wide) of pink -> tile
    L = LAYOUT
    a = S.Art(L["P_W"], L["P_TH"], bg=PINK + (255,))
    open(os.path.join(FRAMES, "fill.raw"), "wb").write(
        canvas_to_raw(art_to_rgba(a), L["P_W"], L["P_TH"]))
    # paused badge tile (landscape ~ 70x20) on the EQ/left area
    pb_w, pb_h = 80, 22
    a = S.Art(pb_w, pb_h, bg=(0, 0, 0, 0))
    a.poly(S.cut(0, 0, pb_w, pb_h, 5), fill=YELLOW)
    S.ftext(a, "PAUSED", pb_w // 2, 5, 11, BG, align="center")
    open(os.path.join(FRAMES, "paused.raw"), "wb").write(
        canvas_to_raw(art_to_rgba(a), pb_w, pb_h))
    global PAUSED_WH
    PAUSED_WH = (pb_w, pb_h)


# ----------------------------------------------------------------- layout.sh
def write_layout():
    L = LAYOUT
    lines = [
        "# Auto-generated by gen_ui.py - landscape coords + cell sizes for payload.sh",
        "STRIDE=%d" % STRIDE,
        "FB_W=%d" % FB_W,
        "# big (title) / small (counter,times) cell dims",
        "B_CW=%d; B_CH=%d" % (BIG["CW"], BIG["CH"]),
        "S_CW=%d; S_CH=%d" % (SML["CW"], SML["CH"]),
        "# dynamic field origins (landscape top-left of first cell) + max chars",
        "T_LX=%d; T_LY=%d; T_MAX=%d" % (L["T_LX"], L["T_LY"], L["T_MAX"]),
        "C_LX=%d; C_LY=%d; C_MAX=%d" % (L["C_LX"], L["C_LY"], L["C_MAX"]),
        "TE_LX=%d; TE_LY=%d; TE_MAX=%d" % (L["TE_LX"], L["TE_LY"], L["TE_MAX"]),
        "TT_LX=%d; TT_LY=%d; TT_MAX=%d" % (L["TT_LX"], L["TT_LY"], L["TT_MAX"]),
        "# progress fill rect (landscape)",
        "P_LX=%d; P_LY=%d; P_W=%d; P_TH=%d" % (L["P_LX"], L["P_LY"], L["P_W"], L["P_TH"]),
        "# paused badge tile placement (landscape top-left) + dims",
        "PB_LX=28; PB_LY=150; PB_W=%d; PB_CH=%d" % PAUSED_WH,
    ]
    lines.insert(2, "FB_H=%d" % FB_H)
    open(os.path.join(FRAMES, "layout.sh"), "w").write("\n".join(lines) + "\n")
    write_layout_lua()


def write_layout_lua():
    L = LAYOUT
    t = {
        "STRIDE": STRIDE, "FB_W": FB_W, "FB_H": FB_H,
        "B": {"CW": BIG["CW"], "CH": BIG["CH"]},
        "S": {"CW": SML["CW"], "CH": SML["CH"]},
        "T": {"LX": L["T_LX"], "LY": L["T_LY"], "MAX": L["T_MAX"]},
        "C": {"LX": L["C_LX"], "LY": L["C_LY"], "MAX": L["C_MAX"]},
        "TE": {"LX": L["TE_LX"], "LY": L["TE_LY"], "MAX": L["TE_MAX"]},
        "TT": {"LX": L["TT_LX"], "LY": L["TT_LY"], "MAX": L["TT_MAX"]},
        "P": {"LX": L["P_LX"], "LY": L["P_LY"], "W": L["P_W"], "TH": L["P_TH"]},
        "PB": {"LX": 28, "LY": 150, "W": PAUSED_WH[0], "CH": PAUSED_WH[1]},
    }

    def lua(v):
        if isinstance(v, dict):
            return "{" + ", ".join("%s=%s" % (k, lua(x)) for k, x in v.items()) + "}"
        return str(v)

    open(os.path.join(FRAMES, "layout.lua"), "w").write("return " + lua(t) + "\n")


# ----------------------------------------------------------------- compositor
def _load(path):
    return bytearray(open(path, "rb").read())


def stamp(buf, tile, CW, CH, lx0, ly0):
    """Replicate the device dd loop: copy CW rows of CH*2 bytes."""
    rowlen = CH * 2
    for r in range(CW):
        off = (lx0 + r) * STRIDE + (FB_W - ly0 - CH) * 2
        buf[off:off + rowlen] = tile[r * rowlen:(r + 1) * rowlen]


def disp_text(s, maxlen):
    s = s.upper()
    out = "".join(ch if ch in CHARSET else " " for ch in s)
    if len(out) > maxlen:
        out = out[:maxlen]
    return out


def stamp_string(buf, s, prefix, spec, lx0, ly0, maxlen, right=False):
    s = disp_text(s, maxlen)
    if right:
        lx0 = lx0 + (maxlen - len(s)) * spec["CW"]
    for i, ch in enumerate(s):
        tile = _load(os.path.join(GLYPHDIR, "%s_%02X.raw" % (prefix, ord(ch))))
        stamp(buf, tile, spec["CW"], spec["CH"], lx0 + i * spec["CW"], ly0)


def fill_progress(buf, rows):
    L = LAYOUT
    rows = max(0, min(L["P_W"], rows))
    fill = _load(os.path.join(FRAMES, "fill.raw"))   # P_W rows x P_TH cols
    rowlen = L["P_TH"] * 2
    for r in range(rows):
        off = (L["P_LX"] + r) * STRIDE + (FB_W - L["P_LY"] - L["P_TH"]) * 2
        buf[off:off + rowlen] = fill[r * rowlen:(r + 1) * rowlen]


def mmss(sec):
    if sec is None or sec < 0:
        return "--:--"
    sec = int(sec)
    return "%02d:%02d" % (sec // 60, sec % 60)


def compose(title, counter, elapsed, total):
    buf = _load(os.path.join(FRAMES, "base.raw"))
    L = LAYOUT
    stamp_string(buf, counter, "S", SML, L["C_LX"], L["C_LY"], L["C_MAX"])
    stamp_string(buf, title, "B", BIG, L["T_LX"], L["T_LY"], L["T_MAX"])
    stamp_string(buf, mmss(elapsed), "S", SML, L["TE_LX"], L["TE_LY"], L["TE_MAX"])
    stamp_string(buf, mmss(total), "S", SML, L["TT_LX"], L["TT_LY"], L["TT_MAX"], right=True)
    if total and total > 0:
        fill_progress(buf, LAYOUT["P_W"] * elapsed // total)   # integer floor, matches device
    return bytes(buf)


def raw_to_png(raw, path):
    """Decode fb raw back to the landscape view a human sees. Inverse of the cw
    rotation: landscape (sx,sy) came from fb (dx,dy)=(H-1-sy, sx)."""
    from PIL import Image
    im = Image.new("RGB", (W, H))
    px = im.load()
    for sx in range(W):
        for sy in range(H):
            dx = H - 1 - sy
            d = (sx * FB_W + dx) * 2
            v = raw[d] | (raw[d + 1] << 8)
            r = (v >> 11) & 0x1F; g = (v >> 5) & 0x3F; b = v & 0x1F
            px[sx, sy] = (r << 3, g << 2, b << 3)
    im.save(path)


# ----------------------------------------------------------------- CLI
def cmd_build():
    os.makedirs(FRAMES, exist_ok=True)
    a = draw_base()
    a.out().save(os.path.join(FRAMES, "base.png"))
    open(os.path.join(FRAMES, "base.raw"), "wb").write(canvas_to_raw(art_to_rgba(a), W, H))
    build_glyphs()
    write_layout()
    print("built base.raw + %d glyph tiles (x2) + fill/paused + layout.sh -> %s"
          % (len(CHARSET), FRAMES))


def cmd_preview(args):
    raw = compose(args.title, args.counter, args.elapsed, args.total)
    open(os.path.join(FRAMES, "_expected.raw"), "wb").write(raw)
    raw_to_png(raw, os.path.join(FRAMES, "_preview.png"))
    print("wrote frames/_expected.raw (%d bytes) + frames/_preview.png" % len(raw))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("build")
    p = sub.add_parser("preview")
    p.add_argument("--title", default="ODE TO JOY (CHIPTUNE)")
    p.add_argument("--counter", default="TRACK 2 / 4")
    p.add_argument("--elapsed", type=int, default=72)
    p.add_argument("--total", type=int, default=220)
    a = ap.parse_args()
    if a.cmd == "build":
        cmd_build()
    else:
        cmd_preview(a)


PAUSED_WH = (80, 22)
if __name__ == "__main__":
    main()

"""Wall textures and pixel art. Textures are made by small functions, sprites are letters in a palette."""
from engine import DOOR, Picture, make_wall
from font import FONT
from gfx import rgb, sprite_from_text

# grid values of the wall types
(BLOCK, RACK, SIGN, EXIT, CRATE, BARS, LOOSE, PANEL, CABLES, LOOSE_PANEL, TUNNEL, PIPES, LOOSE_TUNNEL, COMMAND, SCREEN,
 LOOSE_COMMAND) = range(1, 17)
LOOSE_WALLS = (LOOSE, LOOSE_PANEL, LOOSE_TUNNEL, LOOSE_COMMAND)
GREEN_DOOR, PURPLE_DOOR, BLAST, SECRET = range(DOOR + 1, DOOR + 5)


def _noise(x, y):
    n = x * 1103 + y * 2917
    return (n * n >> 5) % 13 - 6


def _tint(c, k):
    return tuple(max(0, min(255, v + k)) for v in c)


def _lit(text, x, y):
    """True where 5x7 text has a pixel."""
    if not (0 <= y < 7 and 0 <= x < len(text) * 6) or x % 6 == 5:
        return False
    return FONT[(ord(text[x // 6]) - 32) * 5 + x % 6] >> y & 1


def block(x, y):
    row = y // 8
    if y % 8 == 7 or (x + row % 2 * 8) % 16 == 15:
        return 46, 42, 60
    edge = 16 if y % 8 == 0 else 0
    return _tint((104, 98, 126), _noise(x, y) + edge)


def rack(x, y):
    if x < 2 or x > 29 or y < 2 or y > 29:
        return _tint((92, 104, 112), _noise(x, y))
    if y % 7 == 1:
        return 12, 14, 18
    if y % 7 == 4 and x % 3 == 0:
        return ((70, 255, 110), (255, 190, 50), (60, 190, 255), (40, 60, 50))[(x * 7 + y * 3) % 4]
    return _tint((40, 46, 54), _noise(x, y) // 2)


def sign(x, y):
    if _lit("1337", x - 4, y - 8):
        return 110, 255, 150
    if y == 18 and 4 <= x < 27:
        return 190, 90, 255
    return block(x, y)


def way_out(x, y):
    if 3 <= y < 14 and 2 <= x < 30:
        return (255, 255, 255) if _lit("EXIT", x - 4, y - 5) else (20, 130, 60)
    if 18 <= y < 28 and 11 <= x < 21:
        return (90, 255, 130) if 20 <= y < 26 and 13 <= x < 19 else (200, 210, 214)
    return _tint((70, 78, 84), _noise(x, y))


def crate(x, y):
    if x in (0, 1, 30, 31) or y in (0, 1, 30, 31) or abs(x - y) < 2:
        return _tint((134, 146, 88), _noise(x, y))
    return _tint((82, 92, 52) if y % 6 else (56, 64, 36), _noise(x, y))


def bars(x, y):
    if y < 3 or y > 28 or y in (15, 16):
        return _tint((120, 130, 138), _noise(x, y))
    if x % 6 in (2, 3):
        return (176, 186, 194) if x % 6 == 2 else (96, 104, 112)
    return _tint((20, 18, 28), _noise(x, y) // 3)


def loose(x, y):
    """A block wall with a crack: something is behind it."""
    if y < 27 and 0 <= x - 13 - (0, 1, 2, 3, 2, 1, 2, 3, 4)[y // 3] < 2:
        return 22, 18, 30
    return block(x, y)


def panel(x, y):
    """The server halls' wall: pale steel panels with a light strip."""
    if y in (0, 31) or x in (0, 31):
        return 52, 66, 78
    if y in (9, 10) and 3 <= x < 29:
        return (70, 200, 230) if y == 9 else (40, 130, 160)
    if (x, y) in ((3, 3), (28, 3), (3, 28), (28, 28)):
        return 170, 186, 196
    return _tint((96, 116, 130) if y > 10 else (112, 132, 146), _noise(x, y) // 2)


def loose_panel(x, y):
    """A panel that has come off its frame, with a dead light strip."""
    if y in (9, 10) and 3 <= x < 29:
        return (46, 60, 70) if x % 7 else (70, 200, 230)
    if 2 <= x - y // 10 < 4:
        return 18, 24, 30
    return panel(x, y)


def cables(x, y):
    if x < 2 or x > 29 or y < 2 or y > 29:
        return _tint((92, 104, 112), _noise(x, y))
    hang = y - 3 - (x - 4) * (27 - x) // 12
    if hang in (0, 1, 6, 7, 13, 14):
        return {0: (220, 80, 70), 6: (240, 190, 60), 13: (70, 150, 240)}.get(hang, (30, 30, 40))
    return _tint((34, 40, 50) if x % 8 else (58, 66, 76), _noise(x, y) // 2)


def tunnel(x, y):
    """Rough concrete with a cable along the top and a damp foot."""
    if y in (5, 6):
        return (200, 130, 50) if y == 5 else (120, 72, 28)
    if x in (0, 16) and y > 6:
        return 46, 52, 42
    if y > 26:
        return _tint((50, 66, 46), _noise(x, y))
    return _tint((98, 106, 84), _noise(x, y) + (6 if y < 5 else 0))


def loose_tunnel(x, y):
    if y > 6 and 0 <= x - 12 - (y * 3 // 5) % 5 < 2:
        return 20, 24, 18
    if y in (5, 6) and 11 <= x < 19:
        return 40, 44, 36                               # the cable is cut here
    return tunnel(x, y)


def pipes(x, y):
    for top, color in ((4, (70, 150, 160)), (13, (176, 110, 60)), (22, (130, 140, 90))):
        if top <= y < top + 6:
            k = (30, 14, 0, -14, -34, -54)[y - top] + (18 if x % 16 in (7, 8) else 0)
            return _tint(color, k)
    return _tint((44, 50, 40), _noise(x, y))


def command(x, y):
    """Evil Twin's own rooms: dark red and purple plates with a glowing strip."""
    if y in (0, 31) or x % 16 == 0:
        return 38, 14, 30
    if y in (23, 24):
        return (230, 60, 120) if y == 23 else (130, 28, 78)
    return _tint((122, 50, 72) if x < 16 else (100, 50, 104), _noise(x, y) + (14 if y == 1 else 0))


def loose_command(x, y):
    if y in (23, 24) and 8 <= x < 22:
        return 50, 20, 36                               # the strip is dead here
    if 0 <= x - 13 - (y * 2 // 5) % 4 < 2:
        return 16, 8, 16
    return command(x, y)


def screen(x, y):
    """A big screen with a signal running across it."""
    if x < 2 or x > 29 or y < 3 or y > 26:
        return _tint((66, 58, 78), _noise(x, y) // 2)
    wave = (14, 13, 12, 13, 14, 14, 8, 5, 10, 20, 23, 17, 14, 14)[(x - 2) % 14]
    if abs(y - wave) < 2:
        return (255, 90, 120) if y == wave else (170, 40, 80)
    return (52, 22, 60) if x % 7 == 2 or y % 6 == 2 else (24, 10, 32)


def _door(stripe, light):
    def color_at(x, y):
        if y < 4 or y > 27:
            return stripe if (x + y) // 4 % 2 else (24, 24, 26)
        if 12 <= y < 19 and 3 <= x < 10:
            return light if 13 <= y < 18 and 4 <= x < 9 else (30, 34, 38)
        if x % 16 == 15 or y in (10, 21):
            return 70, 82, 92
        return _tint((138, 152, 164), _noise(x, y) // 2)
    return color_at


def blast(x, y):
    if abs(x - y) < 3 or abs(31 - x - y) < 3:
        return _tint((196, 70, 60), _noise(x, y))
    if x < 2 or x > 29 or y < 2 or y > 29:
        return 60, 24, 24
    return _tint((112, 44, 44), _noise(x, y))


def make_walls():
    walls = [None] * (SECRET + 1)
    for number, color_at in (
            (BLOCK, block), (RACK, rack), (SIGN, sign), (EXIT, way_out), (CRATE, crate), (BARS, bars), (LOOSE, loose),
            (PANEL, panel), (CABLES, cables), (LOOSE_PANEL, loose_panel),
            (TUNNEL, tunnel), (PIPES, pipes), (LOOSE_TUNNEL, loose_tunnel),
            (COMMAND, command), (SCREEN, screen), (LOOSE_COMMAND, loose_command),
            (DOOR, _door((240, 196, 40), (90, 200, 255))), (GREEN_DOOR, _door((70, 220, 100), (70, 255, 110))),
            (PURPLE_DOOR, _door((190, 90, 255), (200, 110, 255))), (BLAST, blast), (SECRET, block)):
        walls[number] = make_wall(color_at)
    return walls


BOT = {"k": (14, 12, 20), "P": (190, 90, 255), "p": (112, 48, 170), "d": (64, 26, 104), "R": (255, 64, 80),
       "S": (170, 180, 190), "s": (86, 96, 106), "Y": (255, 204, 50), "W": (250, 250, 250), "C": (90, 220, 255)}
PAIN = dict(BOT, P=(255, 190, 200), p=(255, 120, 130), d=(190, 60, 70), R=(255, 255, 255))

BOT_TOP = [
    "..S..................S..",
    "..S..................S..",
    "..S..................S..",
    "..s..................s..",
    "..s..................s..",
    "..s.pPPPPPPPPPPPPPPp.s..",
    "..spPPPPPPPPPPPPPPPPps..",
    "...pPPkkkkkkkkkkkkPPp...",
    "...pPkRRRkkkkkkRRRkPp...",
    "...pPkRRRRkkkkRRRRkPp...",
    "...pPkkRRRkkkkRRRkkPp...",
    "...pPkkkkkkkkkkkkkkPp...",
    "...pPPkWkWkWkWkWkkPPp...",
    "...ppPPPPPPPPPPPPPPpp...",
    "....dppppppppppppppd....",
]
BOT_IDLE = [
    "..ss.dpPCPPYPPCPpd.ss...",
    ".sSs.dpPPPPPPPPPpd.sSs..",
    ".sSs.dppppppppppp..sSs..",
    ".kkk..dddddddddd...kkk..",
]
BOT_AIM = [
    ".....dpPCPPYPPCPpd.ss...",
    "...ssssssSPPPPPPpd.sSs..",
    "..sYYYkkSSppppppp..sSs..",
    "...sssssdddddddd...kkk..",
]
BOT_SHOT = [
    ".Y.Y.dpPCPPYPPCPpd.ss...",
    "YWWsssssSPPPPPPPpd.sSs..",
    "WWWWYkkSSppppppp...sSs..",
    "YWWssssdddddddd....kkk..",
]
STAND = [
    "......sSs....sSs........",
    "......sSs....sSs........",
    "......sSs....sSs........",
    ".....kkkkk..kkkkk.......",
]
STEP1 = [
    "......sSs.....sSs.......",
    ".....sSs......sSs.......",
    "....sSs......kkkkk......",
    "...kkkkk................",
]
STEP2 = [
    ".....sSs.....sSs........",
    ".....sSs......sSs.......",
    "....kkkkk......sSs......",
    "..............kkkkk.....",
]
FALLEN = [
    "........................",
    "....S......s............",
    ".....s..C.....Y.........",
    "...pPPPPPPpp..s.........",
    "..pPkkkkkkkPPp..ss......",
    ".dpPkRkkkRkPPpd.sSSs....",
    "ddppppkkkppppppdskkkks..",
]

DRONE = [
    "SSSSSSS......SSSSSSS",
    "...s............s...",
    "...sppppppppppppps..",
    "..pPPPPPPPPPPPPPPp..",
    "..pPPkkkkkkkkkkPPp..",
    "..pPPkkRRkkRRkkPPp..",
    "..pPPkkkkkkkkkkPPp..",
    "...pppppppppppppp...",
    ".....s........s.....",
    "....ss........ss....",
]
DRONE_STING = DRONE[:8] + [
    ".....C...YY...C.....",
    "......C.YWWY.C......",
    ".......CWWWWC.......",
    ".........CC.........",
]
DRONE_DOWN = [
    "....................",
    "...S.....s..........",
    "..pPPp..pPPkkk...SS.",
    ".pPkkkk.kkRkPPp.ss..",
]
COLORS = {
    "k": (12, 14, 16), "W": (240, 244, 240), "R": (255, 64, 80), "r": (130, 20, 34), "G": (70, 210, 90), "g": (24, 120, 54),
    "N": (120, 255, 170), "O": (134, 146, 88), "o": (82, 92, 52), "Y": (255, 204, 50), "y": (200, 136, 26),
    "S": (150, 164, 174), "s": (74, 86, 94), "C": (90, 220, 255), "T": (205, 180, 130), "t": (120, 92, 58),
    "B": (112, 146, 172), "b": (62, 88, 112), "P": (190, 90, 255), "p": (96, 36, 150),
}
INK = {name: rgb(*c) for name, c in COLORS.items()}
SHARKY = [
    "..........Bb........",
    ".........BBb........",
    "........BBBb........",
    "....oOOOOOOOo.......",
    "...oOOOOOOOOOo......",
    "..NsOOOOOOOOOo......",
    "..NsOOOOOOOOOoo.....",
    "...kkkkkkkkkkoo.....",
    "...BkkBBBkkBBoo.....",
    "..BBRkBBBRkBBBo.....",
    ".BBBBBBBBBBBBBb.....",
    ".BBBBBBBBBBBBbb.....",
    ".WkWkWkWkWBBBb......",
    "..rrrrrrrrBBb.......",
    "..WkWkWkWWWb........",
    "...WWWWWWWb.........",
    "....tTTTTTTt........",
    "...BtTsssTTtB.......",
    "...BtTsNsTTtB.......",
    "...btTTTTTTtb.......",
    "....oOOOOOOo........",
    "....oOo..oOo........",
    "....oOo..oOo........",
    "....kkk..kkk........",
]
GUARD_TOP = [
    "........mMMMMMMMMm........",
    ".......mMMMMMMMMMMm.......",
    ".......MkkkkkkkkkkM.......",
    ".......MkRRRRRRRRkM.......",
    ".......MkkkkkkkkkkM.......",
    ".......mMMSsSsSsMMm.......",
    "........mmmmmmmmmm........",
    "...sSSs.MMMMMMMMMM.sSSs...",
    "..sSSSSsMMMMMMMMMMsSSSSs..",
    ".sSSSSSsMMYMMMMYMMsSSSSSs.",
    ".sSSSSSsMMMMMMMMMMsSSSSSs.",
    ".sssssssMMMkkkkMMMsssssss.",
]
GUARD_ARMS = [
    "..mMMm.mMMkCCCCkMMm.mMMm..",
    "..mMMm.mMMkCkkCkMMm.mMMm..",
    "..mMMm.mMMkCCCCkMMm.mMMm..",
    "..mMMm.mMMMkkkkMMMm.mMMm..",
    "..sSSs.mMMMMMMMMMMm.sSSs..",
    "..skks.mmmmmmmmmmmm.skks..",
    "..skks.sSSSSSSSSSSs.skks..",
    "..kkkk..MMMM..MMMM..kkkk..",
]
GUARD_AIM = [
    "..SSSSSmMMkCCCCkMMm.mMMm..",
    ".SkkkkkSMMkCkkCkMMm.mMMm..",
    ".SkYYYkSMMkCCCCkMMm.mMMm..",
    ".SkYkYkSMMMkkkkMMMm.mMMm..",
    ".SkYYYkSMMMMMMMMMMm.sSSs..",
    ".SkkkkkSmmmmmmmmmmm.skks..",
    "..SSSSSsSSSSSSSSSSs.skks..",
    "........MMMM..MMMM..kkkk..",
]
GUARD_SHOT = [
    "Y.SYSYSmMMkCCCCkMMm.mMMm..",
    ".YYWWWYYMMkCkkCkMMm.mMMm..",
    "YYWWWWWYYMkCCCCkMMm.mMMm..",
    ".WWWWWWWMMMkkkkMMMm.mMMm..",
    "YYWWWWWYYMMMMMMMMMm.sSSs..",
    ".YYWWWYYmmmmmmmmmmm.skks..",
    "Y.SYSYSsSSSSSSSSSSs.skks..",
    "........MMMM..MMMM..kkkk..",
]
GUARD_STAND = [
    "........MMMM..MMMM........",
    "........mMMm..mMMm........",
    "........mMMm..mMMm........",
    "........sSSs..sSSs........",
    ".......sSSSs..sSSSs.......",
    ".......kkkkk..kkkkk.......",
]
GUARD_STEP = [
    "........MMMM..MMMM........",
    ".......mMMm...mMMm........",
    "......mMMm....mMMm........",
    "......sSSs....sSSs........",
    ".....sSSSs...kkkkkk.......",
    ".....kkkkk................",
]
GUARD_DOWN = [
    "..........................",
    "......S.......s...........",
    "....mMMMMm..sSSs...Y......",
    "...mMkkkkMMMMMMMMm..sSs...",
    "..mMkRkkRkMMCkCMMMmsSSSs..",
    ".mmMkkkkkkMMMkMMMMmmkkkks.",
]
TURTLE = [
    "......kkkkk.........",
    "......kNkNk.........",
    "......kkkkk.........",
    "....oOOOOOOo........",
    "...oOOOOOOWWo.......",
    "...oOOOOOOWWo.......",
    "..kkkOOOOOOOo.......",
    "..kskkkkgGGGg.......",
    "..kkkkYkGRRGg..t....",
    "...gkkkkGGGGg.tTt...",
    "...gGGkGTTTTY.tTTt..",
    "...gGGGTTTTTYtTyTTt.",
    "....gGGBBBBkYTTyTTyt",
    "....ggGTTTTttTyTTyTt",
    ".....gGGGGgttTyTTyTt",
    "....oOOOOOotTTyTTyt.",
    "...GoOkOkOottTyTyTt.",
    "...GoOOOOOotTTyTTt..",
    "...goOkOkOottTTtt...",
    "....oOOOOOottttt....",
    "....oooooooo........",
    "....gGg..gGg........",
    "....gGg..gGg........",
    "...gGGg.gGGg........",
]

NUTZ = [
    "..........kkkk......",
    "..FFf.....kNNk......",
    ".FFFFf..TTTTTTTT....",
    ".FFFFF.TTTtTTtTTT...",
    "FFFfFF.TtTTTTTTtT...",
    "FFFFFFfttttttttttf..",
    "FFfFF.FfFFFFFFFFfF..",
    "FFFF...kFffFFffFk...",
    "FFfF...kWkkFWkkFk...",
    "FFFF...kFkkFFkkFk...",
    "FFfF....WWWkkWWWkk..",
    "FFFF....WWWYYWWW....",
    "FFfFF....FWYYWF.....",
    ".FFFF...OTTSSTTO....",
    ".FFfFF.FOoTTToOOF...",
    "..FFFFFFOTkkkkTOF...",
    "..FFfFFFOokNNkoOF...",
    "...FFFFFfOkkkkOfF...",
    "....FFFFkkSSSSkk....",
    "......FFkkRkkBkk....",
    "......FFFFWWFFFF....",
    ".....FFFFFWWFFFFF...",
    ".....FFFf....fFFF...",
    ".....fff......fff...",
]
JAMMER = [
    "........RR........",
    "...R....SS....R...",
    "..R..R..SS..R..R..",
    "..R..R..SS..R..R..",
    "...R....SS....R...",
    "........SS........",
    "....sSSSSSSSSs....",
    "........SS........",
    "........SS........",
    "......sSSSSs......",
    "........SS........",
    "........SS........",
    ".......sSSs.......",
    "......s.SS.s......",
    ".....s..SS..s.....",
    "...PPPPPPPPPPPP...",
    "..PpkkkkkkkkkkpP..",
    "..PpkRkYkRkYkkpP..",
    "..PpkkkkkkkkkkpP..",
    "..PPPPPPPPPPPPPP..",
    "..pkWkWkWkWkWkkp..",
    "..pppppppppppppp..",
    ".kkkkkkkkkkkkkkkk.",
]
JAMMER_OFF = [
    "..................",
    "..S...............",
    "...SS.....s.......",
    ".....SSs.s........",
    ".......SS.........",
    "...ppppSSpppppp...",
    "..pdkkkkkkkkkkdp..",
    "..pdkskkkskkkkdp..",
    "..pdkkkkkkkkkkdp..",
    "..pppppppppppppp..",
    "..pkkkkkkkkkkkkp..",
    "..dddddddddddddd..",
    ".kkkkkkkkkkkkkkkk.",
]

TWIN = [
    "......G....G...G......",
    "...G..gG..GG..Gg..G...",
    "....G.gGg.GG.gGg.G....",
    "....gGgGGgGGgGGgGg....",
    ".....gGgGGGGGGgGg.....",
    "....oOOOOOOOOOOOOo....",
    "...oOOOOOOOOOOOOOOo...",
    "..NoOOOOOOOOOOOOOOoN..",
    "..NookkkkkkkkkkkkooN..",
    "...sYkkkkYYYYkkkkYs...",
    "...sYkRRkkYYkkRRkYs...",
    "...sYkRWRkYYkRWRkYs...",
    "...sYYkkkYyyYkkkYYs...",
    "...oYyYYyYYYYyYYyYo...",
    "....ssssssssssssss....",
    "....sSkSkSkSkSkSks....",
    ".....ssssssssssss.....",
    "...oOOooOOOOOOooOOo...",
    "..oOOOoOsCCCCsOoOOOo..",
    "..oOOo.OsCWWCsO.oOOo..",
    "..oOOo.OsCCCCsO.oOOo..",
    "..kkkk.OOOOOOOO.kkkk..",
    "..kRRk.kkkkkkkk.kkkk..",
    "..kkkk.oOOooOOo.......",
]
TWIN_STAND = [
    ".......oOOooOOo.......",
    ".......oOo..oOo.......",
    "......ooOo..oOoo......",
    "......kkkk..kkkk......",
]
TWIN_STEP = [
    ".......oOOooOOo.......",
    "......oOo....oOo......",
    ".....ooOo...kkkk......",
    ".....kkkk.............",
]
TWIN_AIM = ["..kkkkk", ".kRRRRk", ".kRkkRk", ".kRRRRk", "..kkkkk", "...oOo.", "......."]
TWIN_SHOT = ["Y.YWY.Y", ".YWWWY.", "YWWWWWY", ".YWWWY.", "Y.YWY.Y", "...oOo.", "......."]
TWIN_CHARGE = ["..CCCC.", ".CWWWWC", ".CWWWWC", ".CWWWWC", "..CCCC.", "...oOo.", "......."]
TWIN_CHARGE2 = [".CCWWCC", "CCWWWWW", "CWWWWWW", "CWWWWWW", "CCWWWWW", ".CCWWCC", "..CCCC."]
TWIN_DOWN = [
    "............................",
    ".......s..........G.........",
    "...ooo....oOOOo..gG.G.......",
    "..oOOOkkoOOOOOOOoGgGg.G.....",
    ".kkoOOCkOkkYYkkOOgGGgGg.....",
    ".kkkOOkkOkkYYkkOOGGgGgG.....",
    "ssssooossssssssssssgggggs...",
]
PUFF = [
    "......P.........C.....",
    "..C.......P...........",
    "........C......P......",
    "....P........C........",
    "...........P.......C..",
    "..C...P...............",
    ".........C....P.......",
    "....P..............P..",
    "...........C..........",
    ".....C..........P.....",
    "..P.......P...........",
    "..............C.......",
]


def arm(rows, left):
    """Evil Twin with another left arm."""
    return rows[:17] + [new + row[7:] for new, row in zip(left, rows[17:])]


def glow(rows, light="C"):
    """Every empty pixel that touches the figure lights up."""
    rows = ["." * 24] + ["." + r + "." for r in rows]
    return ["".join(light if ch == "." and any(
        rows[b][a] != "." for a, b in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)) if 0 <= a < 24 and 0 <= b < len(rows)) else ch
        for x, ch in enumerate(row)) for y, row in enumerate(rows)]


def cage(rows):
    return ["S" * 24] + ["s" * 24] + [
        "".join("S" if x % 4 == 0 else row[x - 2] if 2 <= x < 22 else "." for x in range(24)) for row in ["." * 20] * 2 + rows
    ] + ["s" * 24] + ["S" * 24]


MEDKIT = [
    "....ssss....",
    "...s....s...",
    ".WWWWWWWWWW.",
    ".WWWWRRWWWW.",
    ".WWRRRRRRWW.",
    ".WWRRRRRRWW.",
    ".WWWWRRWWWW.",
    ".SSSSSSSSSS.",
]
BATTERY = [
    "...WWWW...",
    ".SSSSSSSS.",
    ".SkkkkkkS.",
    ".SkkkYkkS.",
    ".SkkYYkkS.",
    ".SkYYYYkS.",
    ".SkkYYkkS.",
    ".SkkYkkkS.",
    ".SNNNNNNS.",
    ".SNNNNNNS.",
    ".SSSSSSSS.",
]
CARD = [
    "cccccccccccc",
    "cWWWWWWWWWWc",
    "cWkkkWkkkkWc",
    "cWkYkWWWWWWc",
    "cWkkkWkkkWWc",
    "cWWWWWWWWWWc",
    "cccccccccccc",
]

ROBOT = {
    "walk1": Picture(BOT_TOP + BOT_IDLE + STEP1, BOT), "walk2": Picture(BOT_TOP + BOT_IDLE + STEP2, BOT),
    "wait": Picture(BOT_TOP + BOT_IDLE + STAND, BOT), "aim": Picture(BOT_TOP + BOT_AIM + STAND, BOT),
    "shoot": Picture(BOT_TOP + BOT_SHOT + STAND, BOT), "hurt": Picture(BOT_TOP + BOT_IDLE + STAND, PAIN),
    "down": Picture(FALLEN, BOT),
}
DRONES = {
    "walk1": Picture(DRONE, BOT, 13), "walk2": Picture(["..SSS..........SSS.."] + DRONE[1:], BOT, 12),
    "wait": Picture(DRONE, BOT, 12), "shoot": Picture(DRONE_STING, BOT, 11), "hurt": Picture(DRONE, PAIN, 12),
    "down": Picture(DRONE_DOWN, BOT),
}
STEEL = dict(BOT, M=(176, 50, 64), m=(96, 24, 38))
STEEL_PAIN = dict(STEEL, M=(255, 170, 160), m=(220, 90, 90), S=(255, 230, 230), R=(255, 255, 255))
GUARD = {
    "walk1": Picture(GUARD_TOP + GUARD_ARMS + GUARD_STEP, STEEL),
    "walk2": Picture(GUARD_TOP + GUARD_ARMS + [r[::-1] for r in GUARD_STEP], STEEL),
    "wait": Picture(GUARD_TOP + GUARD_ARMS + GUARD_STAND, STEEL), "aim": Picture(GUARD_TOP + GUARD_AIM + GUARD_STAND, STEEL),
    "shoot": Picture(GUARD_TOP + GUARD_SHOT + GUARD_STAND, STEEL), "hurt": Picture(GUARD_TOP + GUARD_ARMS + GUARD_STAND, STEEL_PAIN),
    "down": Picture(GUARD_DOWN, STEEL),
}
JAMMERS = {
    "walk1": Picture(JAMMER, BOT), "walk2": Picture(["." * 18] + [r.replace("R", "C") for r in JAMMER[1:5]] + JAMMER[5:], BOT),
    "hurt": Picture(JAMMER, PAIN), "down": Picture(JAMMER_OFF, BOT),
}
EVIL = dict(BOT, G=(226, 120, 255), g=(150, 60, 210), O=(226, 66, 84), o=(140, 34, 58), Y=(214, 150, 250), y=(150, 84, 200),
            N=(255, 64, 80), S=(190, 180, 200))
EVIL_PAIN = dict(EVIL, O=(255, 160, 160), o=(220, 90, 100), Y=(255, 220, 255), y=(230, 160, 230))


def twins():
    """{(look, picture): Picture}. Looks: plain, behind his shield, or marked by NUTZ with a yellow glow."""
    poses = {
        "walk1": TWIN + TWIN_STEP, "walk2": TWIN + [r[::-1] for r in TWIN_STEP], "wait": TWIN + TWIN_STAND,
        "aim": arm(TWIN, TWIN_AIM) + TWIN_STAND, "shoot": arm(TWIN, TWIN_SHOT) + TWIN_STAND,
        "charge1": arm(TWIN, TWIN_CHARGE) + TWIN_STAND, "charge2": arm(TWIN, TWIN_CHARGE2) + TWIN_STAND,
        "dizzy": [r.replace("R", "Y").replace("W", "k") if 9 <= y < 13 else r for y, r in enumerate(TWIN)] + TWIN_STAND,
    }
    out = {}
    for name, rows in poses.items():
        out["plain", name] = Picture(rows, EVIL)
        out["mark", name] = Picture(glow(rows, "!"), dict(EVIL, **{"!": (255, 236, 70)}))
        if name != "dizzy":
            out["shield", name] = Picture(glow(rows), EVIL)
    out["plain", "hurt"] = out["mark", "hurt"] = Picture(TWIN + TWIN_STAND, EVIL_PAIN)
    out["down"], out["puff"] = Picture(TWIN_DOWN, EVIL), Picture(PUFF, BOT, 8)
    return out


TWINS = twins()
COLORS.update(F=(196, 112, 56), f=(122, 62, 28))
INK.update(F=rgb(196, 112, 56), f=rgb(122, 62, 28))
SHARK, SQUIRREL = Picture(SHARKY, COLORS), Picture(NUTZ, COLORS)
CAGED = {"sharky": Picture(cage(SHARKY), COLORS), "turtle": Picture(cage(TURTLE), COLORS), "nutz": Picture(cage(NUTZ), COLORS)}
ITEMS = {"+": Picture(MEDKIT, COLORS), "b": Picture(BATTERY, COLORS),
         "k": Picture(CARD, dict(COLORS, c=(70, 255, 110)), 6), "q": Picture(CARD, dict(COLORS, c=(200, 110, 255)), 6)}


def enlarge(rows, n):
    return ["".join(ch * n for ch in row) for row in rows for _ in range(n)]


ZAPPER = [
    ".........SS.........",
    ".........Ss.........",
    ".........Ss.........",
    ".......skSskk.......",
    "......kkkkkkkk......",
    "......kNNNNNNk......",
    "......kNkNNkNk......",
    "......kNNkkNNk......",
    ".....okkkkkkkkoo....",
    "....ToksGkkRskoTT...",
    "...TTokkkkkkkkoTTt..",
    "...TTokssssssskTTt..",
    "...tTTkkkkkkkkTTtt..",
    "....tTTooooooTTtoo..",
    "...oottooooootoooo..",
    "..oooooooooooooooo..",
]
FLASH = [
    "....C....W....C.....",
    ".....C..WWW..C......",
    "......CWWWWWC.......",
    "...CCWWWWWWWWWCC....",
    "......CWWWWWC.......",
    ".....C..WWW..C......",
    "....C....W....C.....",
]
ZAP = sprite_from_text(enlarge(ZAPPER, 5), INK)
ZAP_FLASH = sprite_from_text(enlarge(FLASH, 5), INK)

FACE = [                                                # Tac-Pine
    "......G..G......",
    "...G.gG.GG.G....",
    "...gGgGGGgGg....",
    "....gGgGgGg.....",
    "....oOOOOOo.....",
    "...oOOOOOOOsN...",
    "..oOOOOOOOOsN...",
    "..oOOOOOOOOOo...",
    "..ookkkkkkkko...",
    "..sYyYkYYYky....",
    "..sYYyWkYkWy....",
    "..oyYYWkYWky....",
    "..oYyYYyYYyY....",
    "...ssssssssk....",
    "...sSkSkSkSs....",
    "....ssssssss....",
]
PORTRAIT = sprite_from_text(enlarge(FACE, 4), INK)
PORTRAIT_HURT = sprite_from_text(enlarge(FACE, 4), dict(INK, Y=rgb(255, 120, 90), y=rgb(200, 60, 50), W=INK["R"]))
ICONS = {"sharky": sprite_from_text(SHARKY, INK), "turtle": sprite_from_text(TURTLE, INK),
         "nutz": sprite_from_text(NUTZ, INK)}
BIG = {"sharky": sprite_from_text(enlarge(SHARKY, 2), INK), "turtle": sprite_from_text(enlarge(TURTLE, 2), INK),
       "nutz": sprite_from_text(enlarge(NUTZ, 2), INK)}
CARD_ICONS = {"k": sprite_from_text(enlarge(CARD, 2), dict(INK, c=rgb(70, 255, 110))),
              "q": sprite_from_text(enlarge(CARD, 2), dict(INK, c=rgb(200, 110, 255)))}

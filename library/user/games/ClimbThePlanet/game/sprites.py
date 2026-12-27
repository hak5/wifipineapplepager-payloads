"""Pixel art for Climb the Planet. Each letter is a color in PAL; '.' is see-through."""
from gfx import rgb, sprite_from_text

PAL = {
    "k": rgb(12, 14, 16), "W": rgb(240, 244, 240), "R": rgb(255, 64, 80), "r": rgb(130, 20, 34),
    "G": rgb(70, 210, 90), "g": rgb(24, 120, 54), "N": rgb(120, 255, 170),
    "O": rgb(134, 146, 88), "o": rgb(82, 92, 52),
    "Y": rgb(255, 204, 50), "y": rgb(200, 136, 26),
    "S": rgb(150, 164, 174), "s": rgb(74, 86, 94),
    "T": rgb(205, 180, 130), "t": rgb(120, 92, 58),
    "B": rgb(112, 146, 172), "b": rgb(62, 88, 112),
    "F": rgb(196, 112, 56), "f": rgb(122, 62, 28),
    "P": rgb(190, 90, 255), "p": rgb(96, 36, 150), "C": rgb(90, 220, 255),
}
# Evil Twin: the hero's shape in jammer colors
TWIN = dict(PAL, G=PAL["P"], g=PAL["p"], O=rgb(110, 70, 150), o=rgb(62, 34, 92), Y=PAL["P"],
            y=rgb(130, 50, 190), W=PAL["R"], N=PAL["R"], T=PAL["p"], t=rgb(50, 20, 80))

HEAD = [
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
BODY = [
    "...oOOOOOOo.....",
    "..tOoOsNsOoT....",
    "..tOOOsssOOT....",
    "..kooooooook....",
]
LEGS = {
    "stand": ["....oOo.oOo.....", "....oOo.oOo.....", "....ooo.ooo.....", "....kkkk.kkkk..."],
    "walk1": ["....oOooOo......", "...oOo..oOo.....", "..ooo....ooo....", "..kkk.....kkkk.."],
    "walk2": [".....oOOo.......", ".....oOOo.......", ".....ooOo.......", ".....kkkkk......"],
    "jump": ["....oOo.oOOo....", "...oOo...oOkk...", "..koo......k....", "..kk............"],
}
BACK_HEAD = HEAD[:5] + [
    "...oOOOOOOOo....",
    "..oOOOOOOOOOo...",
    "..oOOoooooOOo...",
    "..okkkkkkkkko...",
    "...YyYyYyYyY....",
    "...yYyYyYyYy....",
    "...YyYyYyYyY....",
    "...yYyYyYyYy....",
    "....sssssss.....",
]
CLIMB1 = BACK_HEAD + [
    ".tT.oOOOOOo.....",
    ".tToOssssOo.....",
    "..toOsNNsOot....",
    "...oOssssOoTt...",
    "...ooooooooTt...",
    "....oOo.oOo.....",
    "....oOo.oOo.....",
    "....ooo.kkk.....",
    "....ooo.........",
    "....kkk.........",
]
CLIMB2 = BACK_HEAD + [
    "....oOOOOOo.Tt..",
    "....oOssssOoTt..",
    "...toOsNNsOot...",
    "..tToOssssOo....",
    "..tToooooooo....",
    "....oOo.oOo.....",
    "....oOo.oOo.....",
    "....kkk.ooo.....",
    "........ooo.....",
    "........kkk.....",
]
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
UPLINK = [
    ".....R.....",
    ".....S.....",
    ".C...W...C.",
    "C..C.W.C..C",
    "C..C.W.C..C",
    ".C...W...C.",
    ".....W.....",
    "..SSSSSSS..",
    "..SRSSSRS..",
    "..SSSSSSS..",
    ".WWWWWWWWW.",
]
DRONE1 = [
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
DRONE2 = ["..SSS..........SSS.."] + DRONE1[1:]
PACKET = [
    "..RRRRRR..",
    ".RkkkkkkR.",
    "RkRkkkkRkR",
    "RkkRkkRkkR",
    "RkkkRRkkkR",
    "RkkkRRkkkR",
    "RkkRkkRkkR",
    "RkRkkkkRkR",
    ".RkkkkkkR.",
    "..RRRRRR..",
]
SURGE1 = [
    ".....C......",
    "..C..W...C..",
    "...C.WC.C...",
    "....CWWC....",
    "..CCWWWWCC..",
    "CWWWWWWWWWWC",
    "..CCWWWWCC..",
    "....CWWC....",
    "...C.WC.C...",
    "..C..W...C..",
]
SURGE2 = [
    "..C......C..",
    "...W....W...",
    "....C..C....",
    ".C..WWWW..C.",
    "..CWWWWWWC..",
    "...WWWWWW...",
    "..CWWWWWWC..",
    ".C..WWWW..C.",
    "....C..C....",
    "...W....W...",
]
KEY = [
    "..YYYY......",
    ".YyyyyY.....",
    "YyY..YyY....",
    "YyY..YyYYYYY",
    "YyY..YyyyyyY",
    "YyY..YyYYyYy",
    ".YyyyyY.Yy.Y",
    "..YYYY..Y...",
]
SHIELD = [
    ".NN.NNN.NN.",
    "NGGNGGGNGGN",
    "NGGGGGGGGGN",
    "NGGGWWWGGGN",
    "NGGGWkWGGGN",
    "NGGWWWWWGGN",
    "NGGWWkWWGGN",
    ".NGWWWWWGN.",
    ".NGGGGGGGN.",
    "..NGGGGGN..",
    "...NNGNN...",
    ".....N.....",
]
CHARGER = [
    "...WWW...",
    "..SSSSS..",
    ".SkkkkkS.",
    ".SkkkYkS.",
    ".SkkYkkS.",
    ".SkYYYkS.",
    ".SNNYNNS.",
    ".SNYNNNS.",
    ".SNNNNNS.",
    ".SNNNNNS.",
    ".SNNNNNS.",
    "..SSSSS..",
]
PATCH = [
    "SSSSSSSSSSS",
    "SkkWWWWWkkS",
    "SkWWWWWWWkS",
    "SkWkkWkkWkS",
    "SkWkkWkkWkS",
    "SkWWWkWWWkS",
    "SkkWWWWWkkS",
    "SkkWkWkWkkS",
    "SkkkkkkkkkS",
    "SRRRRRRRRRS",
    "SSSSSSSSSSS",
]


def enlarge(rows, n):
    return ["".join(ch * n for ch in row) for row in rows for _ in range(n)]


def _pair(rows, pal=PAL):
    """(facing right, facing left)"""
    return sprite_from_text(rows, pal), sprite_from_text(rows, pal, True)


HERO = {name: _pair(HEAD + BODY + legs) for name, legs in LEGS.items()}
HERO["climb1"] = _pair(CLIMB1)
HERO["climb2"] = _pair(CLIMB2)
EVIL = _pair(HEAD + BODY + LEGS["stand"], TWIN)
SHARK = _pair(SHARKY)
TURTLES = _pair(TURTLE)
SQUIRREL = _pair(NUTZ)
FRIENDS = {"SHARKY": SHARK, "TURTLE": TURTLES, "NUTZ": SQUIRREL}
BOSS = _pair(enlarge(HEAD + BODY + LEGS["stand"], 2), TWIN)
CREW = [sprite_from_text(enlarge(rows, 3), PAL) for rows in (TURTLE, HEAD + BODY + LEGS["stand"], SHARKY, NUTZ)]
UPLINKS = sprite_from_text(UPLINK, PAL)
DRONES = [sprite_from_text(DRONE1, PAL), sprite_from_text(DRONE2, PAL)]
PACKETS = sprite_from_text(PACKET, PAL)
SURGES = [sprite_from_text(SURGE1, PAL), sprite_from_text(SURGE2, PAL)]
KEYS = sprite_from_text(KEY, PAL)
SHIELDS = sprite_from_text(SHIELD, PAL)
CHARGERS = sprite_from_text(CHARGER, PAL)
PATCHES = sprite_from_text(PATCH, PAL)

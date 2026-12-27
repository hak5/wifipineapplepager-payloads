"""Pixel art for the jungle. Each letter is a color in PAL; '.' is see-through."""
import math
import random

from gfx import Surface, rgb, sprite_from_grid, sprite_from_text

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


HANG = HEAD + [
    ".tTooOOOOOo.....",
    "..tOoOsNsOo.....",
    "...oOOsssOo.....",
    "...oooooooo.....",
    "....oOOoOOo.....",
    ".....oOo.oOo....",
    "......oOo.oOo...",
    "......kkk.kkkk..",
]
HANG[6:10] = [row[:13] + "tT." if i else row[:13] + "TT." for i, row in enumerate(HANG[6:10])]
DOWN_FLAT = [
    "..G.............................",
    "g.gG.oooooooo...................",
    ".GgGoOOOOOOkss..oOOo............",
    "GgGGOOOOOOOkYWssOsNsOo.oOOOokk..",
    ".gGgOOOOOOOkYksSOOssOOoOOOOOkkk.",
    "G.gGoOOOOOOkYYsstTTtooooooookkk.",
]
SNAKE1 = [
    ".......RRR......",
    "......RrrRR.....",
    ".....RRYkRRR....",
    "..CC..RRRRRR....",
    "....CCRRrRR.....",
    ".......YYRR.....",
    "........YRR.....",
    ".......YRRr.....",
    "...RRRRYRRrRRR..",
    "..RRrRRRRRrRRrR.",
    ".RRrrrRRRrrrrrRR",
    ".RrYYYYYYYYYYrrR",
    "..rrrrrrrrrrrrr.",
]
SNAKE2 = [row.replace("C", ".") for row in SNAKE1]
FIRE1 = [
    "......Y.........",
    ".....YY...Y.....",
    "..Y..YYY..Y.....",
    "....YYWYY.YY....",
    "....YWWYYYYY....",
    "...YYWWWYWYY....",
    "...RYWWWWWYYR...",
    "..RRYYWWWWYRR...",
    "...RRYYWWYYRR...",
    ".fF.RRYYYYRR.Ff.",
    ".fFFFFffFFFFFFf.",
    "..ffFFFFFFffff..",
    ".fFFFff.fFFFFFf.",
]
FIRE2 = [
    ".........Y......",
    "....Y...YY......",
    "....Y..YYY..Y...",
    "....YY.YWYY.....",
    "....YYYYWWYY....",
    "....YYWYWWWYY...",
    "...RYYWWWWWYR...",
    "...RRYWWWWYYRR..",
    "...RRYYWWYYRR...",
] + FIRE1[9:]
SPIDER1 = [
    "....k........k....",
    "...k.k......k.k...",
    "..k...kkkkkk...k..",
    ".k..kkPPppPPkk..k.",
    "k..kPPPppppPPPk..k",
    "...kRRkPPPPkRRk...",
    "..kkRRkPPPPkRRkk..",
    ".k..kkkWkkWkkk..k.",
    ".k...k......k...k.",
    ".k..k........k..k.",
]
SPIDER2 = [
    "..................",
    "...kk........kk...",
    "..k..kkkkkkkk..k..",
    ".k..kkPPppPPkk..k.",
    ".k.kPPPppppPPPk.k.",
    "k..kRRkPPPPkRRk..k",
    "k.kkRRkPPPPkRRkk.k",
    "k...kkkWkkWkkk...k",
    "...k..k....k..k...",
    "..k..k......k..k..",
]
GATOR1 = [
    "........................gggg........",
    ".......................gGWkGg.......",
    ".gg.....gg...gg...gg..gGGkkGGg......",
    "gGGggggGGGgggGGgggGGggGGGGGGGGg..g..",
    "gGGGGGGGGGGGGGGGGGGGGGGGGGGGGGGggGg.",
    ".kWkWkWkWkWkWkWkWkGGGGGGGGGGGGGGGGGg",
    ".gggggggggggggggggggGGGGGGGGGGGGGGGg",
    "..oooooooooooooooooooooooggggggggg..",
]
GATOR2 = [
    ".gg.................................",
    "gGGGg...............................",
    "gGWGGgg.............................",
    ".W.kGGGgg...............gggg........",
    "....WkGGGgg............gGWkGg.......",
    "....W.RkGGGGgg........gGGkkGGg......",
    "......RRWkGGGGggg.....gGGGGGGg......",
    "......RRWRkGGGGGGgggggGGGGGGGGg.....",
    "......rRRRRRWkGGGGGGGGGGGGGGGGg..g..",
    ".W..W.rrRRRRRRkkGGGGGGGGGGGGGGGggGg.",
    ".W..W..WrrRRRRRRkGGGGGGGGGGGGGGGGGGg",
    "gGggGggGggGggGggGGGGGGGGGGGGGGGGGGGg",
    ".gggggggggggggggggggGGGGGGGGGGGGGGGg",
    "..oooooooooooooooooooooooggggggggg..",
]
LOOT = {
    "pine": [
        "....g..G..g....",
        ".g..G.gG.G..g..",
        "..GgGgGgGgGG...",
        "...gGGgGGGg....",
        "....yYYYYy.....",
        "...yYyWYyYy....",
        "..yYyYWyYyYy...",
        "..YyYyYyYyYy...",
        "..yYyYyYyYyy...",
        "..YyYyYyYyYy...",
        "..yYyYyYyYyy...",
        "...yYyYyYyy....",
        "....yyyyyy.....",
    ],
    "ruby": [
        "...rrrrrrr...",
        "..rRRWWRRRr..",
        ".rRRWWRRRRRr.",
        "rrrrrrrrrrrrr",
        "rRRrRRRRRrRRr",
        ".rRRrRRRrRRr.",
        "..rRRrRrRRr..",
        "...rRRrRRr...",
        "....rRrRr....",
        ".....rRr.....",
        "......r......",
    ],
    "key": [
        "..yyyy.......",
        ".yYWYYy......",
        "yYy..yYy.....",
        "yYy..yYyyyyyy",
        "yYy..yYYYYYYy",
        "yYy..yYyyYyYy",
        ".yYYYYy.yYyYy",
        "..yyyy...y.y.",
    ],
    "dish": [
        "..........RR.",
        ".sss.....sSR.",
        "sSWSs...sSs..",
        "sSWWSs.sSs...",
        ".sSWWSsSs....",
        ".sSSWWSs.....",
        "..sSSWWSs....",
        "...sSSSWSs...",
        "....ssSSSSs..",
        "....sS.ssss..",
        "...sSSs......",
        "..sSSSSs.....",
    ],
    "chest": [
        "...yy.YY.yy....",
        "..yYWYYWYYYy...",
        ".ffyYYyYYyYff..",
        "fFFFFFyyFFFFFf.",
        "fyyyyyyyyyyyyf.",
        "fFFFFyYYyFFFFf.",
        "fFFfFyWkyFfFFf.",
        "fFFFFFyyFFFFFf.",
        "fFfFFFFFFFFfFf.",
        "fyyyyyyyyyyyyf.",
        ".ffffffffffff..",
    ],
}
LOOT2 = {
    "cup": [
        "..yyyyyyyyy..",
        "yyyYWWYYYyyyy",
        "y.yYWYYYYy..y",
        "y.yYWYRYYy..y",
        "yy.YWRRRYy.yy",
        ".yyYWYRYYyyy.",
        "...yYWYYy....",
        "....yYYy.....",
        ".....yy......",
        ".....yy......",
        "...yyYYyy....",
        "..yYYYYYYy...",
    ],
    "mask": [
        "g..G..G..G..g",
        ".gGgGGGGGgGg.",
        "..GbBBBBBbG..",
        ".bBBBBBBBBBb.",
        ".bYYYBBBYYYb.",
        ".bYkkYBYkkYb.",
        ".bBYYBbBYYBb.",
        ".bBBBBbBBBBb.",
        ".bBRRRRRRRBb.",
        "..bRWkWkWRb..",
        "..bBRRRRRBb..",
        "...bbbbbbb...",
    ],
    "crown": [
        "..R...C...R..",
        "..y...Y...y..",
        "y.Yy.yYy.yY.y",
        "yyYYyYWYyYYyy",
        ".yYYYYWYYYYy.",
        ".yYWYYYYYWYy.",
        ".yYYRYCYRYYy.",
        ".yYYYYYYYYYy.",
        ".yyyyyyyyyyy.",
    ],
    "relic": [
        "....CCC....",
        "...CWCCp...",
        "..CWCCPPp..",
        "..CCCPPPp..",
        "...CPPPp...",
        "....ppp....",
        "..sSSSSSs..",
        "...sSSSs...",
        "...sSWSs...",
        "..sSSWSSs..",
        ".sSSSSSSSs.",
        ".sssssssss.",
    ],
    "egg": [
        "....yyyy....",
        "...yYWWYy...",
        "..yYWWYYYy..",
        "..yYWYYGYy..",
        ".yYYYYGGYYy.",
        ".yYGYYYYYYy.",
        ".yYGGYYYYGy.",
        ".yYYYYYYGGy.",
        "..yYYGYYYy..",
        "..yyYYYYyy..",
        "...yyyyyy...",
    ],
}
LOOT3 = {
    "gem": [
        "....YYYY....",
        "..YYWWYYFF..",
        ".YYWWYYYFFR.",
        "YYWYYYYFFFRR",
        "yyyyyyyFFFRR",
        ".YYYFFFRRRr.",
        "..YFFFRRRr..",
        "...FFRRRr...",
        "....FRRr....",
        ".....Rr.....",
    ],
    "jar": [
        "...tttttt...",
        "..tTTTTTTt..",
        "...tTTTTt...",
        "..FFTTTTFF..",
        ".F.FFFFFF.F.",
        ".F.RrRrRr.F.",
        "..FFFFFFFF..",
        ".fFTkTTkTFf.",
        ".fFkTkkTkFf.",
        ".fFFFFFFFFf.",
        "..fRrRrRrf..",
        "...ffffff...",
    ],
    "sun": [
        ".....Y.....",
        ".Y..YYY..Y.",
        "..YyYYYyY..",
        "..yYWWYYy..",
        ".YYWkYkYYY.",
        "YYYYYYYYYYY",
        ".YYRYYYRYY.",
        "..yYRRRYy..",
        "..YyYYYyY..",
        ".Y..YYY..Y.",
        ".....Y.....",
    ],
    "horn": [
        "..........YY",
        ".........YYy",
        "........TTY.",
        ".......TTTt.",
        "......TWTt..",
        ".YY..TWTTt..",
        "YkkYTWTTt...",
        "YkkYyTTt....",
        "YkkYyTt.....",
        ".YYyyt......",
    ],
    "heart": [
        "..ss....ss..",
        ".sSSs..sSSs.",
        "sSWSSssSSSSs",
        "sSSRRSSRRSSs",
        "sSRRRRRRRRSs",
        "sSRRYRRYRRSs",
        ".sSRRRRRRSs.",
        "..sSRRRRSs..",
        "...sSRRSs...",
        "....sSSs....",
        ".....ss.....",
    ],
}
LOOT.update(LOOT2)
LOOT.update(LOOT3)
GUARD = [
    ".......ssssssssss.......",
    "......sSWSSSSSSSSs......",
    "......sSsssSSsssSs......",
    "......sSeeeSSeeeSs......",
    "......sSSSSssSSSSs......",
    "......sSkkkkkkkkSs......",
    "...ss.sSkWkWkWkWSs.ss...",
    "..sSSsssSSSSSSSSsssSSs..",
    ".sSWSSSsssssssssssSSSSs.",
    ".sSSSSsSWSSSSSSSSSsSSSs.",
    ".sSSSSsSSSYYYYSSSSsSSSs.",
    "..sssssSSYRRRRYSSSsssss.",
    ".sSWSs.sSYRYYRYSSs.sSSSs",
    ".sSSSs.sSYRRRRYSSs.sSSSs",
    ".sSSSs.sSSYYYYSSSs.sSSSs",
    ".sSSSs.sSSSSSSSSSs.sSSSs",
    "sssssss.ssssssssss.sssss",
    "sSWSSSs.sSSSssSSSs.sSWSs",
    "sSSSSSs.sSSSssSSSs.sSSSs",
    "sSSSSSs.sSSs..sSSs.sSSSs",
    ".sssss..sSSs..sSSs..sss.",
    ".......sSSSs..sSSSs.....",
    ".......sssss..sssss.....",
]
GUARD_UP = [
    ".sssss............sssss.",
    "sSWSSSs.ssssssssssSWSSSs",
    "sSSSSSssSWSSSSSSSsSSSSSs",
    "sSSSSSssSsssSSsssSSSSSSs",
    ".sssss.sSeeeSSeeeSsssss.",
    ".sSSSs.sSSSSssSSSs.sSSSs",
    ".sSSSs.sSkkkkkkkkSsSSSSs",
    ".sSSSs.sSkWkWkWkWSsSSSs.",
    ".sSSSsssSSSSSSSSSssSSSs.",
    "..sSSSSsssssssssssSSSs..",
    "..sSSSsSWSSSSSSSSSsSSs..",
    "...sssssSSYYYYSSSSsss...",
    ".......sSYRRRRYSSs......",
    ".......sSYRYYRYSSs......",
    ".......sSYRRRRYSSs......",
    ".......sSSYYYYSSSs......",
    "........ssssssssss......",
    "........sSSSssSSSs......",
    "........sSSSssSSSs......",
    "........sSSs..sSSs......",
    "........sSSs..sSSs......",
    ".......sSSSs..sSSSs.....",
    ".......sssss..sssss.....",
]
FISH = [
    "....rR....",
    "...rRRR...",
    "..rRRRRW..",
    ".rRRRWkkW.",
    ".rRRRWkkW.",
    "rRRRRRWWRR",
    "r.rRRRRRRr",
    "...rBBBBR.",
    "..rrBBBBr.",
    "...rBBBB..",
    "....rBBB..",
    "....rrB...",
    ".....rr...",
    "...rrRRrr.",
    "..rR.rr.Rr",
]
PAD = [
    "...gggggggggggggggggggggg.......",
    ".ggGGGGGGGGGGGNGGGGGGGGGGgg..gg.",
    "gGGGNGGGGGGGGNGGGGGGGNGGGGGggGGg",
    "gggGGGNNGGGGNGGGGGNNGGGGGGGGGggg",
    "..kggggggggggggggggggggggggggk..",
    "....kkkkkkkkkkkkkkkkkkkkkkkk....",
]
FACE_STONE = [
    "...ssssssssssss...",
    "..sSSSSSSSSSSSSs..",
    ".sSSsSSSSSSSSsSSs.",
    ".sSsssSSSSSSsssSs.",
    ".sSSSSSSSSSSSSSSs.",
    ".sSeeeSSSSSSeeeSs.",
    ".sSeeesSSSSseeeSs.",
    ".sSSSSSsSSsSSSSSs.",
    ".sSSSSSsSSsSSSSSs.",
    ".sSSSSsSSSSsSSSSs.",
    ".sSSSSssssssSSSSs.",
    ".sSSSSSSSSSSSSSSs.",
    ".sSSsssssssssSSSs.",
    ".sSskkkkkkkkksSSs.",
    ".sSkkkkkkkkkkksSs.",
    ".sSkkkkkkkkkkksSs.",
    ".sSskkkkkkkkksSSs.",
    ".sSSsssssssssSSSs.",
    "..sSSSSSSSSSSSSs..",
    "ssssssssssssssssss",
    "sSSSSSSSSSSSSSSSSs",
    "ssssssssssssssssss",
]
DART = [
    "....k.........kk",
    "..kkSk......kkRk",
    "kkSWSSttttttRRRk",
    "..kkSk......kkRk",
    "....k.........kk",
]
BIG_LEGS = [
    "..oooooooooooooooooooooooogggggggg..",
    "........gGGg.....gGg..gGGg..gGg.....",
    ".......kGGk......kGk.kGGk...kGk.....",
]
COIN = (
    ["..yyy..", ".yYYYy.", "yYWYYYy", "yYWYYYy", "yYWYYYy", "yYYYYYy", ".yYYYy.", "..yyy.."],
    ["..yy...", ".yYYy..", ".yWYy..", ".yWYy..", ".yWYy..", ".yYYy..", ".yYYy..", "..yy..."],
    ["...y...", "...Y...", "...W...", "...W...", "...W...", "...Y...", "...Y...", "...y..."],
)
LEAF = [
    "..dd.........",
    ".dmmdd.......",
    ".dmlmmdd.....",
    "..dmllmmd....",
    "..ddmmllmd...",
    "....ddmmlmd..",
    "......ddmmld.",
    "........dddd.",
    "...........d.",
]
DROP = [
    "..dd...",
    ".dmmd..",
    "dmlmmd.",
    "dmlmmd.",
    "dmmlmd.",
    ".dmlmd.",
    ".dmmld.",
    "..dmld.",
    "...dd..",
    "...d...",
]
FERN = [
    "......d.....d....",
    "..d...dl...dl..d.",
    "...ml.dl..dl..lm.",
    ".d..ml.ml.ml.lm..",
    "..mm.ml.mlm.lm.d.",
    "d..mmlm.mlmlm.mm.",
    ".mm..mlmmlmlmmm..",
    "..mmm.mmmlmmm..md",
    "dm..mmmmmmmmmmm..",
    "..mmmmmmmmmmmmmm.",
]
GRASS = ["..l....l...", "l.ll..ll.l.", "ml.ml.ml.lm", "mmmmmmmmmmm"]


def enlarge(rows, n):
    return ["".join(ch * n for ch in row) for row in rows for _ in range(n)]


def outlined(rows, n=1):
    """The picture with a dark edge around it, so it stands out from the leaves."""
    rows = [r.ljust(max(len(q) for q in rows), ".") for r in rows]
    wide = len(rows[0])
    rows = ["." * (wide + 2)] + ["." + r + "." for r in rows] + ["." * (wide + 2)]
    out = []
    for y, row in enumerate(rows):
        line = ""
        for x, ch in enumerate(row):
            if ch == "." and any(0 <= j < len(rows) and 0 <= i < wide + 2 and rows[j][i] != "."
                                 for i, j in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1))):
                ch = "k"
            line += ch
        out.append(line)
    return enlarge(out, n)


def doubled(rows):
    """Twice the size, with the corners of the steps rounded off."""
    wide, out = max(len(r) for r in rows), []
    rows = [r.ljust(wide, ".") for r in rows]
    for y, row in enumerate(rows):
        top, low = "", ""
        for x, ch in enumerate(row):
            a = rows[y - 1][x] if y else "."
            d = rows[y + 1][x] if y + 1 < len(rows) else "."
            c, b = row[x - 1] if x else ".", row[x + 1] if x + 1 < wide else "."
            top += (a if c == a != d and a != b else ch) + (b if a == b != c and b != d else ch)
            low += (c if d == c != b and c != a else ch) + (d if b == d != a and d != c else ch)
        out += [top, low]
    return out


def _one(rows):
    return sprite_from_text(outlined(rows), PAL)


def _pair(rows):
    """(facing right, facing left)"""
    rows = outlined(rows)
    return sprite_from_text(rows, PAL), sprite_from_text(rows, PAL, True)


def _log(turn):
    """The cut end of a log, with a mark that shows it rolling."""
    bark, wood, ring, mark = rgb(84, 48, 24), rgb(214, 164, 96), rgb(166, 112, 58), rgb(110, 66, 32)
    grid = []
    for y in range(17):
        row = []
        for x in range(17):
            dx, dy = x - 8, y - 8
            d = math.sqrt(dx * dx + dy * dy)
            along = (math.atan2(dy, dx) - turn) % math.pi
            row.append(None if d > 8.4 else PAL["k"] if d > 7.6 else bark if d > 5.8 else
                       mark if min(along, math.pi - along) * d < 0.8 else ring if 3 < d < 4.1 or d < 1.2 else wood)
        grid.append(row)
    return sprite_from_grid(grid)


HERO = {name: _pair(HEAD + BODY + legs) for name, legs in LEGS.items()}
HERO["hang"], HERO["flat"] = _pair(HANG), _pair(DOWN_FLAT)
HERO["climb1"], HERO["climb2"] = _pair(CLIMB1), _pair(CLIMB2)
FACE = sprite_from_text(HEAD[:14], PAL)
BIG_HERO = sprite_from_text(outlined(HANG, 4), PAL)
SQUIRREL = _pair(NUTZ)
LIFE = sprite_from_text(PATCH, PAL)
LOGS = [_log(-i * math.pi / 4) for i in range(4)]
SNAKES, FIRES, SPIDERS = [_one(SNAKE1), _one(SNAKE2)], [_one(FIRE1), _one(FIRE2)], [_one(SPIDER1), _one(SPIDER2)]
GATORS = [sprite_from_text(GATOR1, PAL), sprite_from_text(GATOR2, PAL)]
LOOTS = {name: _one(rows) for name, rows in LOOT.items()}
SMALL = {name: sprite_from_text(rows, PAL) for name, rows in LOOT.items()}
SHADOW = {name: sprite_from_text(rows, dict.fromkeys(PAL, rgb(52, 60, 56))) for name, rows in LOOT.items()}
def _boss(rows, pal=PAL):
    rows = outlined(doubled([row.replace("W", "Y") if 0 < row.find("gGW") else row for row in rows[:-1]] + BIG_LEGS))
    return sprite_from_text(rows, pal), sprite_from_text(rows, pal, True)          # (facing left, facing right)


_DARKER = dict(PAL, G=rgb(96, 150, 50), g=rgb(44, 78, 34), o=rgb(150, 140, 80))
BOSS = [_boss(GATOR1, _DARKER), _boss(GATOR2, _DARKER)]
FISHES = [sprite_from_text(rows, PAL) for rows in (outlined(FISH), outlined(FISH[::-1]))]
PAD_PIC = sprite_from_text(PAD, PAL)
DARTS = _pair(DART)[::-1]                                           # (flying right, flying left)
FACES = [sprite_from_text(outlined(FACE_STONE), dict(PAL, e=rgb(*eye))) for eye in ((40, 44, 50), (255, 80, 40))]


def _raft():
    """A floating log seen from the side."""
    grid = []
    for y in range(13):
        row = []
        for x in range(50):
            end = (x - 5) ** 2 / 22 + (y - 6) ** 2 / 36
            inside = end <= 1 or 5 <= x <= 44 + (6 - abs(y - 6)) * 0.7
            tone = (206, 150, 84) if y < 2 else (150, 98, 52) if y < 5 else (116, 72, 38) if y < 9 else (78, 48, 28)
            if (x * 7 + y * 13) % 17 == 0 and x > 10:
                tone = (70, 42, 24)
            if end <= 1:
                tone = (214, 164, 96) if end < 0.2 or 0.4 < end < 0.65 else (166, 112, 58)
            row.append(rgb(*tone) if inside else None)
        grid.append(row)
    return sprite_from_grid(grid)


def _tile(cracked):
    """One stone of the crumbling floor."""
    grid = []
    for y in range(14):
        row = []
        for x in range(28):
            tone = 188 if y < 2 else 150 - y * 4
            if x in (0, 27) or y == 13:
                tone = 54
            crack = abs(x - 13 - (y * 5 % 4) + y // 2) < 1 or (y > 5 and abs(x - 6 - y // 2) < 1)
            if crack and (cracked or y < 4):
                tone = 40
            row.append(rgb(tone, tone - tone // 12, tone - tone // 5) if not (y > 9 and (x < y - 8 or x > 35 - y)) else None)
        grid.append(row)
    return sprite_from_grid(grid)


def _slab():
    """A floating slab of temple stone."""
    s = [[None] * 50 for _ in range(12)]
    for y in range(12):
        for x in range(y // 4, 50 - y // 4):
            tone = 196 if y < 2 else 140 - y * 5
            if y in (5, 11) or (x + (y > 5) * 7) % 14 == 0 and y > 1:
                tone = 60
            s[y][x] = rgb(tone, tone - tone // 9, tone - tone // 4)
    return sprite_from_grid(s)


def _rock(r, seed):
    rnd, grid = random.Random(seed), []
    bumps = [r - rnd.random() * 2.2 for _ in range(12)]
    for y in range(2 * r + 1):
        row = []
        for x in range(2 * r + 1):
            dx, dy = x - r, y - r
            edge = bumps[int((math.atan2(dy, dx) + math.pi) / (2 * math.pi) * 12) % 12]
            d = math.sqrt(dx * dx + dy * dy)
            tone = 126 - (dx + dy) * 6
            row.append(None if d > edge else rgb(40, 20, 16) if d > edge - 1.2 else rgb(255, 120, 40) if rnd.random() < 0.07 else
                       rgb(max(30, tone), max(24, tone - 22), max(22, tone - 34)))
        grid.append(row)
    return sprite_from_grid(grid)


def _lava_stone():
    """A flat black stone that carries the hero over the lava."""
    grid = []
    for y in range(11):
        row = []
        for x in range(38):
            inside = abs(x - 18.5) < 18.5 - max(0, y - 3) * 1.3 - (y == 0) * 2
            tone = (150, 130, 124) if y < 2 else (92, 76, 76) if y < 5 else (56, 42, 46)
            if y > 1 and (x * 5 + y * 3) % 19 == 0:
                tone = (255, 130, 40)
            row.append(rgb(*tone) if inside else None)
        grid.append(row)
    return sprite_from_grid(grid)


def _axe():
    """The crescent at the end of a swinging chain."""
    grid = []
    for y in range(24):
        row = []
        for x in range(31):
            dx, dy = x - 15, y - 6
            d, inner = math.sqrt(dx * dx + dy * dy), math.sqrt(dx * dx + (dy + 7) ** 2)
            blade = d < 15.4 and inner > 13 and dy > -3
            hub = abs(dx) < 3 and y < 13
            row.append(rgb(250, 252, 255) if blade and d > 14 else rgb(160, 172, 184) if blade and d > 11 else rgb(104, 116, 130) if blade else
                       rgb(130, 92, 50) if hub else None)
        grid.append(row)
    return sprite_from_grid(grid)


def _flames(high):
    """A jet of fire, hot in the middle."""
    rnd, out = random.Random(high), []
    for _ in range(2):
        grid = []
        for y in range(high):
            part = y / high
            half = 2.5 + 5 * math.sin(math.pi * min(1, part * 0.8 + 0.12)) + rnd.random() * 2.5
            row = []
            for x in range(19):
                d = abs(x - 9) / half
                row.append(None if d > 1 else rgb(255, 250, 200) if d < 0.3 else rgb(255, 204, 50) if d < 0.6 else rgb(255, 110, 30))
            grid.append(row)
        out.append(sprite_from_grid(grid))
    return out


def _guard(rows, eye):
    pal = dict(PAL, S=rgb(146, 138, 124), s=rgb(74, 66, 64), W=rgb(206, 198, 176), e=rgb(*eye), Y=rgb(255, 170, 50), R=rgb(230, 60, 30))
    return sprite_from_text(outlined(doubled(rows)), pal)


GUARDS = [_guard(GUARD, (255, 190, 60)), _guard(GUARD_UP, (255, 60, 40)), _guard(GUARD, (50, 40, 44))]    # walking, raised, stuck
SLAB, ROCK, STEP, AXE = _slab(), _rock(8, 5), _lava_stone(), _axe()
FLAMES = [_flames(high) for high in (14, 26, 38, 50, 62, 74)]
TORCHES = [_one(doubled(["..T..", "..Y..", ".YWY.", "FYWYF", "tFFFt", ".ttt.", "..t..", "..t..", "..t..", "..t.."])),
           _one(doubled([".....", ".....", ".....", "s...s", "tssst", ".ttt.", "..t..", "..t..", "..t..", "..t.."]))]
RAFT, TILES = _raft(), [_tile(False), _tile(True)]
VINE_END = sprite_from_text([".kkkkkk.", "kYGGGGgk", "kGGGGggk", ".kGggkk.", "..kGk...", "...k...."], PAL)
COINS = [sprite_from_text(rows, PAL) for rows in (COIN[0], COIN[1], COIN[2], COIN[1])]


# ---- the jungle itself -----------------------------------------------------------------------------------------
def mix(a, b, part):
    return tuple(int(x + (y - x) * part) for x, y in zip(a, b))


# sky at the top, light near the ground, leaves in the light
MORNING = ((20, 74, 70), (186, 226, 180), (96, 190, 70))
GOLD = ((70, 78, 34), (250, 216, 128), (150, 180, 52))
DUSK = ((44, 30, 78), (246, 138, 104), (86, 140, 96))
NIGHT = ((8, 14, 44), (96, 140, 190), (52, 128, 118))
RUINS = ((58, 84, 120), (244, 214, 178), (110, 160, 84))
THEMES = (MORNING, GOLD, DUSK, NIGHT, RUINS)
DARK = (8, 22, 20)
GROUND, CEIL = 152, 168


def leaves(light, part):
    """A set of leaves in one shade: part 0 is far back in the dark, 1 is right in front."""
    top = mix(DARK, light, 0.25 + 0.75 * part)
    pal = {"l": rgb(*top), "m": rgb(*mix(DARK, top, 0.66)), "d": rgb(*mix(DARK, top, 0.36))}
    return [sprite_from_text(LEAF, pal), sprite_from_text(LEAF, pal, True), sprite_from_text(DROP, pal),
            sprite_from_text(DROP, pal, True)], sprite_from_text(FERN, pal), sprite_from_text(GRASS, pal)


def trunk(s, x, wide, color, bottom, rnd):
    """Light from the left, a dark right side and roots."""
    for i in range(wide):
        s.rect(x + i, 16, 1, bottom - 16, rgb(*mix(mix(color, (255, 255, 220), 0.22), DARK, (i / wide) ** 0.8 * 0.8)))
    for _ in range(wide):
        y = rnd.randrange(50, bottom - 12)
        s.rect(x + rnd.randrange(1, wide - 1), y, 1, rnd.randrange(4, 12), rgb(*mix(color, DARK, 0.7)))
    for i in range(1, 5):
        s.rect(x - i, bottom - 10 + i * 2, 1, 10 - i * 2, rgb(*mix(color, (255, 255, 220), 0.1)))
        s.rect(x + wide - 1 + i, bottom - 10 + i * 2, 1, 10 - i * 2, rgb(*mix(color, DARK, 0.8)))


def pillar(s, x, top, rnd):
    """An old stone column, broken off at the top unless it goes up into the leaves."""
    light, stone, dark = (206, 196, 172), (150, 142, 128), (76, 72, 74)
    for i in range(22):
        s.rect(x + i, top + (rnd.randrange(7) if top > 20 else 0), 1, GROUND - top,
               rgb(*mix(light if i % 6 < 4 else stone, dark, (i / 22) ** 0.9 * 0.85 + (0.12 if i % 6 > 3 else 0))))
    for y in range(top + 18, GROUND - 14, 26):
        s.rect(x, y, 22, 1, rgb(*dark))
    for wide, y, high in ((30, GROUND - 12, 5), (36, GROUND - 7, 7)):
        s.rect(x + 11 - wide // 2, y, wide, high, rgb(*stone))
        s.rect(x + 11 - wide // 2, y, wide, 1, rgb(*light))
        s.rect(x + 8 + wide // 2, y + 1, 3, high - 1, rgb(*dark))


def temple(s, x, color, edge):
    """A step pyramid far away."""
    for i in range(6):
        half, y = 22 + i * 13, 74 + i * 13
        s.rect(x - half, y, half * 2, GROUND - y, rgb(*color))
        s.rect(x - half, y, half * 2, 1, rgb(*edge))
    s.rect(x - 7, 80, 14, GROUND - 80, rgb(*edge))
    for y in range(82, GROUND, 4):
        s.rect(x - 7, y, 14, 1, rgb(*color))


def backdrop(theme, seed):
    """A whole jungle screen without its hazards."""
    sky, glow, light = THEMES[theme]
    rnd = random.Random(seed)
    s = Surface(480, 222)

    def draw(leaf, x, y):                   # what sticks out on one side comes back in on the other
        s.draw(leaf, x, y)
        if x < 0 or x > 480 - leaf.w:
            s.draw(leaf, x + 480 if x < 0 else x - 480, y)
    shades = [mix(mix(sky, DARK, 0.35), glow, (y / (GROUND - 1)) ** 1.5) for y in range(GROUND)]
    soil = []
    for y in range(GROUND, 222):
        soil.append(mix((122, 78, 44), (40, 26, 22), min(1, (y - GROUND) / 34)))
    strip = b"".join(rgb(*c).to_bytes(2, "little") for c in reversed(shades + soil))
    s.buf[:] = strip * 480
    ruins = THEMES[theme] is RUINS
    if THEMES[theme] is NIGHT:
        for _ in range(70):
            s.rect(rnd.randrange(480), rnd.randrange(50, 120), 1, 1, rgb(150, 170, 210))
        for i in range(-15, 16):                                            # the moon
            half = int(math.sqrt(240 - i * i))
            s.rect(330 - half, 88 + i, half * 2, 1, rgb(232, 238, 226))
    if ruins:
        temple(s, 250, mix(glow, (96, 104, 120), 0.5), mix(glow, (96, 104, 120), 0.75))
    for part, count, wide in ((0.22, 10, 3), (0.45, 5, 5)) if ruins else ((0.22, 26, 3), (0.45, 15, 6)):                # misty trees far away
        color = rgb(*mix(glow, mix(DARK, light, 0.3), part))
        for _ in range(count):
            x = rnd.randrange(480)
            s.rect(x, 16, wide + rnd.randrange(3), GROUND - 16, color)
        for x in range(0, 480, 10):
            high = 8 + part * 34 + rnd.randrange(12)
            s.rect(x, GROUND - int(high * 0.6), 10, int(high * 0.6), color)
    x = rnd.randrange(10, 40)
    while x < 450:
        wide = rnd.randrange(12, 22)
        if ruins:
            pillar(s, x, rnd.choice((16, 16, 92, 112)), rnd)
        else:
            trunk(s, x, wide, mix((104, 76, 52), glow, 0.12), GROUND, rnd)
        x += rnd.randrange(90, 150)
    for part, low, step in ((0.0, 66, 5), (0.3, 50, 5), (0.65, 34, 6)):     # the roof of leaves, front ones last
        kinds, fern, _ = leaves(light, part)
        if ruins:
            low -= 14
        for x in range(0, 480, step):
            deep = low + 9 * math.sin(x * math.pi / 120 + seed + part * 5) + 5 * math.sin(x * math.pi / 34.3 + seed * 2)
            for y in range(14, int(deep), 9):
                draw(rnd.choice(kinds), x + rnd.randrange(-3, 4), y + rnd.randrange(-4, 5))
        if part < 0.6:
            for x in range(0, 480, 12):
                draw(fern, x + rnd.randrange(-3, 4), GROUND - 13 + part * 14)
    _, _, grass = leaves(light, 1)
    s.rect(0, GROUND, 480, 2, rgb(*mix(DARK, light, 0.75)))
    s.rect(0, GROUND + 2, 480, 1, rgb(*mix(DARK, light, 0.4)))
    if ruins:                                                               # old stone blocks for a floor
        for row, y in enumerate(range(GROUND, 222, 12)):
            for x in range(-(row % 2) * 16, 480, 32):
                tone = mix((166, 154, 134), (40, 36, 40), min(1, row / 5 + rnd.random() * 0.12))
                s.rect(x, y, 31, 11, rgb(*tone))
                s.rect(x, y, 31, 1 + (row == 0), rgb(*mix(tone, (255, 250, 220), 0.3)))
                s.rect(x, y + 11, 32, 1, rgb(28, 26, 30))
                s.rect(x + 31, y, 1, 11, rgb(28, 26, 30))
    for x in range(0, 480, 46 if ruins else 10):
        draw(grass, x + rnd.randrange(-2, 3), GROUND - 3)
    for _ in range(0 if ruins else 90):                                                     # stones in the soil
        x, y, w = rnd.randrange(480), rnd.randrange(GROUND + 7, 219), rnd.randrange(3, 9)
        color = mix((150, 116, 80), (52, 38, 34), min(1, (y - GROUND) / 50))
        s.rect(x, y, w, 2, rgb(*color))
        s.rect(x + 1, y + 2, w - 1, 1, rgb(*mix(color, DARK, 0.6)))
    return s


def tunnel():
    """The stone tunnel, drawn once and copied into the screens that have one."""
    rnd = random.Random(7)
    s = Surface(480, 222 - CEIL)
    s.fill(rgb(20, 20, 30))
    for y in range(0, 54, 9):
        for x in range(-(y // 9 % 2) * 11, 480, 22):
            tone = rnd.randrange(4)
            s.rect(x, y, 21, 8, rgb(30 + tone * 3, 30 + tone * 3, 42 + tone * 4))
            s.rect(x, y, 21, 1, rgb(44 + tone * 3, 44 + tone * 3, 58 + tone * 3))
    s.rect(0, 0, 480, 3, rgb(64, 48, 40))
    s.rect(0, 44, 480, 10, rgb(74, 62, 58))
    s.rect(0, 44, 480, 2, rgb(138, 122, 104))
    for x in range(0, 480, 30):
        s.rect(x, 46, 1, 8, rgb(44, 36, 36))
    return s


def volcano(seed, erupting):
    """Black rock, a burning mountain and clouds of ash."""
    rnd = random.Random(seed)
    s = Surface(480, 222)
    sky, glow = ((46, 14, 26), (236, 96, 40)) if erupting else ((34, 18, 40), (198, 84, 52))
    rows = [mix(sky, glow, (y / (GROUND - 1)) ** 1.8) for y in range(GROUND)]
    rows += [mix((84, 62, 58), (22, 14, 18), min(1, (y - GROUND) / 30)) for y in range(GROUND, 222)]
    s.buf[:] = b"".join(rgb(*c).to_bytes(2, "little") for c in reversed(rows)) * 480
    for x in range(480):                                                    # the mountain
        away = abs(x - 240)
        top = 62 if away < 24 else 62 + int((away - 24) ** 0.86 * 0.95)
        top += int(3 * math.sin(x * 0.4) + 2 * math.sin(x * 0.17))
        if top < GROUND:
            s.rect(x, top, 1, GROUND - top, rgb(*mix((70, 40, 48), (30, 18, 28), (x - 100) / 280 if 100 < x < 380 else x // 380)))
    for start, lean in ((226, -0.5), (242, 0.12), (252, 0.6)):              # lava running down
        x = start
        for y in range(62, GROUND):
            x += lean + rnd.choice((-0.6, 0, 0.6))
            wide = 2 + (y - 62) // 24
            s.rect(x - 1, y, wide + 2, 1, rgb(170, 44, 24))
            s.rect(x, y, wide, 1, rgb(255, 170 - (y - 62), 50))
    s.rect(218, 60, 44, 3, rgb(255, 210, 90))
    if erupting:
        for _ in range(260):                                                # sparks over the crater
            a, far = rnd.uniform(-0.8, 0.8), rnd.random() ** 0.6 * 60
            size = 1 + (far < 34)
            s.rect(240 + math.sin(a) * far * 1.4, 60 - math.cos(a) * far + far * far / 120, size, size + 1, rgb(255, 230 - int(far * 2.6), 60))
    for part, count in ((0.4, 9), (0.8, 6)):                                # black rocks in front of it
        for _ in range(count):
            x, wide, high = rnd.randrange(480), rnd.randrange(14, 40), rnd.randrange(14, 46)
            if 150 < x < 330:
                high //= 2
            for i in range(wide):
                h = int(high * (1 - abs(i - wide * 0.4) / wide * 1.5)) + rnd.randrange(3)
                X = (x + i) % 480
                if h > 0:
                    s.rect(X, GROUND - h, 1, h, rgb(*mix((120, 60, 50), (26, 16, 24), part + 0.2 * (i / wide))))
    for part, low in ((0.35, 48), (0.15, 38), (0.0, 29)):                   # clouds of ash
        color = mix((20, 12, 18), glow, part)
        for x in range(0, 480, 2):
            deep = low + 8 * math.sin(x * math.pi / 60 + seed + part * 9) + 4 * math.sin(x * math.pi / 24 + part * 30)
            if erupting and abs(x - 240) < 46:
                deep -= 16 * (1 - abs(x - 240) / 46)
            s.rect(x, 16, 2, int(deep) - 16, rgb(*color))
            s.rect(x, max(16, int(deep) - 2), 2, 2, rgb(*mix(color, glow, 0.35)))
    s.rect(0, GROUND, 480, 2, rgb(164, 120, 104))
    s.rect(0, GROUND + 2, 480, 1, rgb(60, 40, 40))
    for _ in range(26):                                                     # glowing cracks in the ground
        x, y = rnd.randrange(480), rnd.randrange(GROUND + 8, 214)
        for _ in range(rnd.randrange(5, 15)):
            s.rect(x % 480, y, 2, 1, rgb(*mix((255, 140, 40), (90, 24, 20), (y - GROUND) / 70)))
            x, y = x + 2, max(GROUND + 5, min(219, y + rnd.choice((-1, 0, 0, 1))))
    for _ in range(60):
        x, y = rnd.randrange(480), rnd.randrange(GROUND + 6, 219)
        s.rect(x, y, rnd.randrange(3, 10), 2, rgb(*mix((104, 80, 76), (40, 28, 32), (y - GROUND) / 70)))
    return s


def hall(seed):
    """Inside the lost temple: big blocks, columns, carved suns and fire bowls."""
    rnd = random.Random(seed)
    s = Surface(480, 222)
    s.fill(rgb(24, 20, 26))
    for row, y in enumerate(range(16, GROUND, 17)):
        for x in range(-(row % 2) * 20, 480, 40):
            light = 0.25 + 0.5 * max(0, 1 - min(abs((x + 20) % 240 - 120), 120) / 90) * (1 - abs(y - 84) / 110)
            tone = mix((34, 28, 38), (150, 100, 64), light + rnd.random() * 0.07)
            s.rect(x, y, 39, min(16, GROUND - y), rgb(*tone))
            s.rect(x, y, 39, 1, rgb(*mix(tone, (255, 210, 150), 0.18)))
    for x in (0, 240):                                                      # a carved sun
        for r, color in ((19, (66, 46, 44)), (16, (172, 120, 66)), (12, (96, 66, 52)), (9, (196, 142, 74))):
            for i in range(-r, r + 1):
                half = int(math.sqrt(r * r - i * i))
                s.rect(240 - half if x else -half, 72 + i, half * 2 + 1, 1, rgb(*color))
                if not x:
                    s.rect(480 - half, 72 + i, half, 1, rgb(*color))
    for x in (110, 350):                                                    # fire bowls on the wall
        s.rect(x - 9, 92, 22, 4, rgb(196, 142, 74))
        s.rect(x - 6, 96, 16, 3, rgb(120, 82, 48))
        s.rect(x - 2, 99, 8, 8, rgb(84, 58, 42))
        for i in range(16):
            high = int(13 * math.sin((i + 0.5) / 16 * math.pi) + rnd.randrange(5))
            s.rect(x - 6 + i, 92 - high, 1, high, rgb(255, 120, 34))
            s.rect(x - 6 + i, 92 - high // 2, 1, high // 2, rgb(255, 216, 90))
    for x in (40, 168, 288, 416):                                           # columns
        for i in range(24):
            s.rect(x + i, 16, 1, GROUND - 16, rgb(*mix((176, 128, 84), (40, 30, 38), (i / 24) ** 0.8 * 0.9 + (0.1 if i % 6 > 3 else 0))))
        for y, high, wide in ((16, 8, 34), (24, 5, 30), (GROUND - 11, 5, 30), (GROUND - 6, 6, 36)):
            s.rect(x + 12 - wide // 2, y, wide, high, rgb(140, 100, 68))
            s.rect(x + 12 - wide // 2, y, wide, 1, rgb(214, 164, 108))
        for y in (54, 104):
            s.rect(x, y, 24, 2, rgb(62, 44, 42))
    for row, y in enumerate(range(GROUND, 222, 12)):                        # the floor
        for x in range(-(row % 2) * 20, 480, 40):
            tone = mix((176, 136, 98), (36, 26, 32), min(1, row / 5 + rnd.random() * 0.1))
            s.rect(x, y, 39, 11, rgb(*tone))
            s.rect(x, y, 39, 1 + (row == 0), rgb(*mix(tone, (255, 230, 180), 0.35)))
    return s


def scene(number):
    """Each of the pictures behind the screens: three for the jungle, two for level 2, three for level 3."""
    if number < 5:
        return backdrop(number, number + 3)
    return volcano(9, False) if number == 5 else hall(4) if number == 6 else volcano(11, True)

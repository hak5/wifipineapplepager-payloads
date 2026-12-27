"""The levels.

Walls: # the level's plain wall, R server rack, V cable rack, I pipes, T screen, W 1337 sign, B cell bars, C crate, X exit switch,
       H loose wall (hides a secret)
Doors: D plain, G needs the green card, P needs the purple card, J blast door only Sharky can break
Things: S start, n robot, d drone, N guard, A jammer antenna, + health, b battery, k green card, q purple card, * the cage,
        E Evil Twin, t places where he, his copies and his drone appear. A stays hidden on his level until he switches it on
"""
from art import (BARS, BLAST, BLOCK, CABLES, COMMAND, CRATE, EXIT, GREEN_DOOR, LOOSE, LOOSE_COMMAND, LOOSE_PANEL,
                 LOOSE_TUNNEL, PANEL, PIPES, PURPLE_DOOR, RACK, SCREEN, SIGN, TUNNEL)
from engine import DOOR


class Level:
    # goals: what to do next, as (what must be done first to tick it off, two lines for the pause screen)
    def __init__(self, name, rows, wall, loose, friends, captive, ceiling, floor, intro, goals):
        self.name, self.rows, self.friends, self.captive, self.intro = name, rows.split(), friends, captive, intro
        self.ceiling, self.floor, self.goals = ceiling, floor, goals
        self.kinds = {"#": wall, "R": RACK, "V": CABLES, "I": PIPES, "T": SCREEN, "W": SIGN, "B": BARS, "C": CRATE, "H": loose, "X": EXIT,
                      "D": DOOR, "G": GREEN_DOOR, "P": PURPLE_DOOR, "J": BLAST}

    def load(self):
        """(flat grid, cells per row, [(letter, x, y), ...] for everything that isn't a wall or door)"""
        across = len(self.rows[0])
        assert all(len(r) == across for r in self.rows), [len(r) for r in self.rows]
        text = "".join(self.rows)
        grid = [self.kinds.get(ch, 0) for ch in text]
        for i, kind in enumerate(grid):                 # the border must be closed or rays would leave the map
            if i < across or i >= len(grid) - across or i % across in (0, across - 1):
                assert 0 < kind < DOOR
        return grid, across, [(ch, i % across + 0.5, i // across + 0.5) for i, ch in enumerate(text) if ch in "SndNA+bkq*Et"]


CELL_BLOCK = """
########RRRRRRRR##############
#######..........#############
#######..C....C..#############
#######....n..n..#########W###
#######d......k..########+.b##
#######..........########b.+##
###########D##############.###
#######+.BB..BB.dBB+.#####H###
#######..BB..BB..BB..###.....#
#....##.###.###.###.####.C.C.#
#S...D............n....G...n.#
#....#.................#....q#
#....###.###.###.###.###.C.C.#
#######..BB..BB..BB..###d...b#
#######b.BB..BB.dBB.+#########
############P#################
#########b......+#############
#########...n.*..J......d...X#
#########........#..d...n..+##
#########........#############
##############################
"""
SERVER_HALLS = """
##############################
#....#......d.......#........#
#....#..............#......n.#
#S...D..RRRR..VVRR..#.RR..RR.#
#....#..n.....b.....G.RV..VR.#
##H###..............#.RR..RR.#
#b.+##..RRVV..RRRR..#....d...#
#....#..........n..b#.RR..RR.#
######+.............#.VR..RV.#
#########D###########.......b#
######........#.....#...+....#
######........#.....####J#####
##...H..C.....P..*..##.....n##
##+.W#......k.#.....##q.....##
######..N.....#.....##...b..##
#################D############
######......................##
######..RRR..VRV..RRR..VRR..##
######+.n..d.....N....d....X##
######..RRV..RRR..VRR..RRR..##
######b.....................##
##############################
"""
ANTENNA_TUNNELS = """
##############################
#.....#II........II#........b#
#S....I##..d...b.##I....n....#
#.....I##....n....G..........I
###.#####k....n..##I....A....I
###.###II###.##II###.d.......#
###.....####.#########J#######
##I####.I###d###I#####.#######
####+...d.....#####.......n###
####.##I#.#########.....q..I##
####.I###.H+.b#####b......dI##
####.####.#.W.################
#.......#.###III##############
#...n...I.......P....*..######
#..A....I####.###.......#+b..#
#+.....b#####.###b......#..W.#
#############.#####D######H###
##########......bI......C....#
##########...N...I....A.....X#
##########+......#..C.....N..#
##########.......#.d......b..#
##############################
"""
COMMAND_ROOM = """
##############################
#....#.......#TTT##TTTT##TTT##
#....#...n...#..............##
#S...D.......#..t........t..##
#....#..CC...#..............##
#....#.......#....T.E..T....##
######.......#..............##
#+b.H......n.#..............##
######.......#.t....A.....t.##
#######D######..............##
#..........b.#..............##
#......d.....#....T....T....##
#..CC........#..............##
#..CC....N...G..............##
#............#......t.......##
#..+.........#..+...bb...+..##
####D#########################
#.......b#####################
#.+..k..b#####################
#.......+#####################
##############################
"""
LEVELS = [
    Level("THE CELL BLOCK", CELL_BLOCK, BLOCK, LOOSE, (), "sharky", (34, 32, 52), (62, 58, 60), "FIND SHARKY'S CELL", (
        ("k", "FIND THE", "GREEN CARD"), ("q", "OPEN THE GREEN DOOR,", "FIND THE PURPLE CARD"),
        ("cage", "OPEN THE PURPLE", "DOOR, FREE SHARKY"), ("blast", "CALL SHARKY TO", "BREAK THE RED DOOR"),
        ("exit", "FIND THE", "EXIT SWITCH"))),
    Level("THE SERVER HALLS", SERVER_HALLS, PANEL, LOOSE_PANEL, ("sharky",), "turtle", (26, 44, 58), (44, 62, 74), "FIND THE TURTLE", (
        ("k", "FIND THE", "GREEN CARD"), ("blast", "OPEN THE GREEN DOOR.", "SHARKY BREAKS RED ONES"),
        ("q", "FIND THE", "PURPLE CARD"), ("cage", "OPEN THE PURPLE", "DOOR, FREE THE TURTLE"),
        ("exit", "FIND THE", "EXIT SWITCH"))),
    Level("THE ANTENNA TUNNELS", ANTENNA_TUNNELS, TUNNEL, LOOSE_TUNNEL, ("sharky", "turtle"), "nutz", (28, 40, 26), (64, 58, 40), "FIND NUTZ", (
        ("k", "FIND THE", "GREEN CARD"), ("jam", "OPEN THE GREEN DOOR,", "SHUT DOWN THE JAMMER"),
        ("blast", "CALL SHARKY TO", "BREAK THE RED DOOR"), ("q", "FIND THE", "PURPLE CARD"),
        ("cage", "OPEN THE PURPLE", "DOOR, FREE NUTZ"), ("exit", "FIND THE", "EXIT SWITCH"))),
    Level("THE COMMAND ROOM", COMMAND_ROOM, COMMAND, LOOSE_COMMAND, ("sharky", "turtle", "nutz"), None, (44, 20, 44), (78, 54, 66), "FIND EVIL TWIN", (
        ("k", "FIND THE", "GREEN CARD"), ("boss", "OPEN THE GREEN DOOR,", "BEAT EVIL TWIN"))),
]

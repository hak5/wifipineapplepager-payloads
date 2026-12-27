"""The layouts. Add a class here (and to LEVELS) to add a stage.

Every list is plain numbers in world pixels, so a stage can be changed without
touching the rules in stage.py. Run tools/test_stages.py from the source repository
afterwards: it proves each stage can still be finished.
"""
FPS = 30


class Level:
    battery = 120 * FPS
    bridges, ladders, surges, jammers, drones = [], [], [], [], []
    pads, noise, checks = [], [], []        # used by channel hopping stages
    hop = 80                                # frames the Pager stays on each channel
    shield = patch = charger = None
    evil = None                             # where Evil Twin's projection stands
    allies = ()                             # "shark": Sharky can be called. "shell": the Turtle's shell takes a hit
    belts = []                              # data streams that carry you along: (left, right, surface y, speed)
    boss = ()                               # where Evil Twin appears in the boss fight (x positions on the cage's level)
    item = "KEY"                            # what the three pickups are called


class Recon(Level):
    title, friend, rescue = "RECON", "SHARKY", "SHARKY"
    # catwalks: (left, right, surface y), listed bottom to top
    floors = [
        (0, 480, 470),
        (0, 150, 414), (330, 480, 414),
        (0, 200, 358), (240, 480, 358),
        (0, 180, 302), (220, 320, 302), (360, 480, 302),
        (0, 130, 246), (170, 310, 246), (420, 480, 246),
        (0, 480, 190),
        (0, 90, 134), (250, 480, 134),
        (270, 480, 78),
    ]
    # cable bridges: (center x, swing distance, width, level y, period in frames)
    bridges = [(240, 60, 56, 414, 170), (365, 33, 40, 246, 130), (170, 53, 50, 134, 160)]
    # ladders: (center x, top y, bottom y)
    ladders = [(430, 414, 470), (110, 358, 414), (450, 302, 358), (240, 246, 302), (455, 190, 246), (30, 134, 190)]
    # surges run along a catwalk: (left, right, surface y, speed)
    surges = [(130, 390, 470, 1.3), (260, 410, 358, 1.2), (70, 240, 190, 1.4), (260, 420, 190, 1.4)]
    # jammers drop corrupted packets: (x, y, period, offset)
    jammers = [(360, 420, 110, 0), (160, 308, 100, 30), (290, 308, 120, 70), (150, 196, 100, 0),
               (250, 140, 105, 50), (300, 84, 110, 0), (350, 84, 110, 55)]
    # deauther drones: (left, right, surface y, speed)
    drones = [(60, 165, 302, 0.9), (270, 390, 134, 1.0)]
    keys = [(18, 414), (18, 302), (18, 246)]
    shield = (300, 302)
    patch = (468, 190)
    charger = (250, 190)                    # under a jammer
    cage = (440, 134)
    evil = (418, 78)


class ChannelHop(Level):
    title, friend, rescue = "CHANNEL HOP", "TURTLE", "THE TURTLE"
    battery = 150 * FPS
    allies = ("shark",)
    floors = [
        (0, 480, 470),
        (0, 60, 414), (250, 400, 414),
        (0, 150, 358), (374, 480, 358),
        (0, 130, 302), (290, 480, 302),
        (122, 250, 246), (404, 480, 246),
        (0, 480, 190),
        (270, 480, 134),
        (0, 110, 78), (250, 480, 78),
    ]
    bridges = [(210, 48, 46, 302, 160)]
    ladders = [(30, 358, 414), (410, 302, 358), (425, 190, 246), (400, 78, 134)]
    # the pads are the challenge here, so no more than one moving hazard per catwalk
    surges = [(110, 330, 470, 1.1), (150, 290, 190, 1.1)]
    jammers = [(294, 364, 140, 20), (230, 196, 140, 40)]
    drones = [(305, 385, 302, 0.7), (325, 385, 134, 0.7)]   # clear of where you restart
    # channel pads: (left, right, surface y, channel 0-2). Solid only while that channel is tuned
    pads = [
        (360, 404, 451, 0), (410, 454, 433, 1),
        (176, 216, 414, 0), (98, 140, 414, 1),
        (176, 214, 358, 0), (242, 280, 358, 1), (308, 346, 358, 2),
        (20, 60, 283, 0), (70, 110, 265, 1),
        (276, 312, 246, 0), (340, 376, 246, 1),
        (84, 124, 171, 0), (146, 186, 152, 1), (208, 246, 134, 2),
        (200, 226, 78, 0), (138, 174, 78, 1),
    ]
    # noise: part of a catwalk that is live on one channel: (left, right, surface y, channel 0-2)
    noise = [(72, 104, 358, 2), (20, 60, 190, 2)]
    # checkpoints where there is no ladder: (x, y)
    checks = [(385, 414), (150, 246), (300, 134)]
    keys = [(14, 414), (466, 358), (466, 246)]
    shield = (14, 302)
    patch = (12, 190)
    charger = (350, 190)
    cage = (44, 78)
    evil = (445, 78)


class Showdown(Level):
    title, friend, rescue = "SHOWDOWN", "NUTZ", "NUTZ"
    item = "UPLINK"
    battery = 200 * FPS
    allies = ("shark", "shell")
    hop = 75
    floors = [
        (0, 480, 470),
        (0, 180, 414), (330, 480, 414),
        (0, 140, 358), (366, 480, 358),
        (0, 90, 302), (220, 480, 302),
        (136, 300, 246), (388, 480, 246),
        (0, 480, 190),
        (0, 120, 134), (230, 320, 134), (404, 480, 134),
        (0, 480, 78),
    ]
    bridges = [(255, 50, 50, 414, 160), (155, 42, 48, 302, 150), (175, 32, 46, 134, 140)]
    ladders = [(450, 414, 470), (100, 358, 414), (440, 302, 358), (420, 190, 246), (30, 134, 190), (455, 78, 134)]
    belts = [(140, 300, 470, -0.8), (345, 425, 414, 0.8), (260, 400, 302, 0.9), (200, 330, 190, 0.9)]
    surges = [(310, 420, 470, 1.3), (60, 180, 190, 1.3)]
    drones = [(250, 400, 302, 1.0), (245, 310, 134, 0.7)]
    pads = [
        (168, 206, 358, 0), (234, 272, 358, 1), (300, 338, 358, 2),
        (30, 70, 283, 0), (84, 124, 265, 1),
        (326, 364, 246, 0),
        (344, 382, 134, 1),
    ]
    noise = [(40, 76, 414, 1), (190, 232, 246, 2)]
    checks = [(150, 246), (60, 302)]
    keys = [(14, 414), (14, 302), (466, 246)]
    shield = (290, 134)
    patch = (10, 190)
    charger = (265, 190)
    cage = (34, 78)
    boss = (240, 360, 130)


LEVELS = [Recon, ChannelHop, Showdown]
for _level in LEVELS:                       # the catwalk each jammer's packets land on
    _level.jam_floor = [min(s for l, r, s in _level.floors if l <= x < r and s > y) for x, y, _, _ in _level.jammers]

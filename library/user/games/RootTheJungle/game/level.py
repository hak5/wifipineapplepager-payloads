"""The levels, one entry per screen from left to right.

A screen can have:
  pit     (kind, left, right): "pool" water, "tar" a tar pit, "sink" tar that opens and closes, "hole" drops into the tunnel
  gators  where the gators float in a pool
  vine    where a vine hangs
  logs    (how many, speed): logs rolling in from the right. Speed 0 is one log that lies still
  snake, fire   where they are
  ladder  where the hatch down to the tunnel is
  spiders (left, right) the part of the tunnel each spider walks
  loot    (what, x, "top" or "tunnel")
  coins   (x, height above the ground)
  life    where an extra life lies
Only in level 2:
  pit     "river" deep water, "spikes" a shaft with spikes at the bottom
  rafts   (middle, how far it drifts to each side, steps per round, where it starts 0-1): logs to ride on
  pads    where the lily pads are. They sink under the hero
  fish    (x, steps it is ahead): piranhas that jump out of the water
  stones  True: the shaft is covered with stones that crumble, each STONE wide
  darts   (x, direction, height, steps between shots, first shot): stone faces that shoot
  cage    where Nutz is locked up
  boss    True: the big gator. The screen's loot appears when it is beaten
Only in level 3:
  pit     "lava"
  steps   (x, steps it is ahead): stones in the lava that sink and come up again
  vents   (x, steps between bursts, first burst): cracks that shoot fire
  rocks   (x, steps between rocks, first rock): falling rocks, a shadow shows where
  blades  (x, steps per swing, where it starts 0-1)
  door    (door, plate): a closed door that opens when Nutz or the hero is on the plate
  dark    True: only a circle around the hero is lit. torches: where torches can be lit
  guard   True: the stone guardian. slabs: the cracked floor it can fall through, each SLAB to both sides
Only every third screen (1, 4, 7...) has a tunnel. One tunnel leads straight to the next, so it skips two screens.
"""
ARC = ((-36, 34), (-18, 46), (0, 50), (18, 46), (36, 34))          # coins along a jump


def over(x):
    return tuple((x + dx, up) for dx, up in ARC)


LEVEL1 = (
    dict(logs=(1, 0), log_at=250, coins=over(250) + ((380, 10), (410, 10), (440, 10))),
    dict(ladder=120, logs=(1, 2.2), coins=((300, 10), (330, 10), (360, 10)), spiders=((280, 420),)),
    dict(pit=("pool", 212, 268), coins=over(240)),
    dict(pit=("tar", 166, 314), vine=240, loot=("ruby", 400, "top")),
    dict(ladder=100, snake=300, coins=over(300), spiders=((220, 330),), loot=("key", 400, "tunnel")),
    dict(pit=("pool", 160, 320), gators=(190, 240, 290), coins=((240, 44), (190, 44), (290, 44))),
    dict(logs=(2, 2.4), fire=250, loot=("dish", 420, "top")),
    dict(ladder=90, pit=("hole", 250, 300), life=420, coins=over(275), spiders=((330, 440),)),
    dict(pit=("pool", 160, 320), vine=240, gators=(200, 280), coins=((400, 10), (425, 10), (450, 10))),
    dict(pit=("sink", 175, 305), coins=((215, 12), (240, 12), (265, 12)), snake=390),
    dict(ladder=380, logs=(2, 2.8), spiders=((90, 200), (230, 340)), loot=("chest", 60, "tunnel")),
    dict(pit=("pool", 160, 320), gators=(190, 240, 290), fire=400),
    dict(pit=("tar", 166, 314), vine=240, snake=90, loot=("pine", 440, "top")),
    dict(ladder=90, logs=(1, 2.8), gate=400, coins=((200, 10), (230, 10), (260, 10))),
)
STONE = 28
LEVEL2 = (
    dict(pit=("river", 166, 314), rafts=((240, 26, 190, 0),), coins=((390, 10), (415, 10), (440, 10))),
    dict(ladder=120, snake=300, coins=over(300), spiders=((250, 400),)),
    dict(pit=("river", 140, 340), pads=(178, 240, 302), coins=((178, 12), (240, 12), (302, 12))),
    dict(pit=("river", 110, 370), rafts=((172, 22, 180, 0), (300, 26, 180, 0.5)), fish=((238, 0),), loot=("cup", 430, "top")),
    dict(ladder=240, fire=360, coins=over(360), spiders=((290, 390),), loot=("mask", 440, "tunnel")),
    dict(pit=("river", 120, 360), pads=(155, 325), rafts=((240, 20, 180, 0.25),), fish=((196, 0), (284, 45))),
    dict(pit=("spikes", 130, 242), stones=True, cage=360),
    dict(ladder=90, darts=((440, -1, 8, 120, 30),), life=400, coins=((200, 10), (230, 10), (260, 10)), spiders=((180, 280), (320, 420))),
    dict(pit=("spikes", 114, 366), stones=True, coins=((156, 12), (240, 12), (324, 12)), loot=("crown", 430, "top")),
    dict(pit=("spikes", 166, 314), vine=240, darts=((440, -1, 8, 120, 60),)),
    dict(ladder=90, darts=((440, -1, 8, 120, 30),), fire=270, spiders=((150, 240), (290, 380)), loot=("relic", 430, "tunnel")),
    dict(pit=("spikes", 142, 338), stones=True, darts=((440, -1, 8, 130, 40),)),
    dict(boss=True, loot=("egg", 240, "top")),
    dict(ladder=90, fire=250, gate=400, coins=over(250)),
)
SLAB = 28
LEVEL3 = (
    dict(pit=("lava", 166, 314), steps=((212, 0), (268, 100)), coins=((380, 10), (410, 10), (440, 10))),
    dict(ladder=120, vents=((290, 110, 50),), coins=over(290), spiders=((250, 400),)),
    dict(rocks=((170, 100, 34), (250, 100, 67), (330, 100, 100)), coins=((210, 10), (290, 10), (370, 10))),
    dict(pit=("lava", 140, 340), steps=((178, 0), (240, 105), (302, 75)), loot=("gem", 430, "top")),
    dict(ladder=240, vents=((340, 100, 40),), spiders=((290, 390),), loot=("jar", 440, "tunnel"), life=420),
    dict(blades=((150, 110, 0), (345, 110, 0.3)), coins=((150, 10), (248, 10), (345, 10))),
    dict(door=(340, 410), rocks=((270, 90, 50),), coins=((225, 10), (200, 10))),
    dict(ladder=90, dark=True, torches=(190, 360), snake=275, spiders=((200, 300),), loot=("sun", 430, "tunnel")),
    dict(pit=("spikes", 120, 360), rafts=((168, 14, 180, 0), (312, 14, 180, 0.5)), blades=((240, 120, 0),), loot=("horn", 430, "top")),
    dict(guard=True, slabs=(130, 240, 350), loot=("heart", 435, "top")),
    dict(ladder=90, vents=((230, 110, 40), (350, 110, 95)), spiders=((200, 320),)),
    dict(pit=("lava", 160, 320), steps=((198, 0), (282, 95)), rafts=((240, 8, 160, 0),)),
    dict(pit=("spikes", 142, 338), stones=True, vents=((400, 110, 60),)),
    dict(ladder=90, vents=((250, 110, 30),), gate=400),
)
QUAKE = ((100, 100, 50), (385, 100, 95))                            # rocks on every screen once the volcano erupts
LEVELS = (LEVEL1, LEVEL2, LEVEL3)
TIMES = (240, 240, 240)                      # seconds
VALUES = ({"ruby": 2000, "key": 2000, "dish": 2000, "chest": 3000, "pine": 5000},
          {"cup": 2000, "mask": 2000, "crown": 2000, "relic": 3000, "egg": 5000},
          {"gem": 2000, "jar": 2000, "sun": 2000, "horn": 3000, "heart": 5000})

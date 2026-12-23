"""Content and geometry shared by game, asset builder, and tests."""
W,H=480,222
TOP,BOTTOM=24,178
CLASSES=[
 ("IRON WARDEN","Armored blade fighter","Cleave","Sunder",138,46,20,71, (192,163,104)),
 ("EMBER SEER","Fire and storm caster","Ember bolt","Firestorm",83,112,25,76,(219,89,57)),
 ("VEIL RANGER","Swift shadow archer","Arrow","Shadow volley",102,68,18,96,(81,174,143)),
]
FLOORS=[
 ("The Ossuary","Gravewarden","The dead have broken their oath. Find the first crown shard.",(84,90,92),(191,144,79),0),
 ("Bloodroot Vault","Rootmaw","The buried roots drink the blood of the living.",(78,56,50),(166,80,54),1),
 ("The Drowned Chapel","Tide Apostle","A drowned choir sings the names of the missing.",(42,80,89),(69,186,197),2),
 ("Cinder Forge","Furnace Tyrant","The smiths forged a crown that should never exist.",(96,66,46),(235,115,44),3),
 ("The Glass Catacomb","Mirror Wraith","Every reflection hides a fragment of the curse.",(79,69,100),(166,127,225),4),
 ("Fungal Depths","Spore Queen","The queen remembers the world before the plague.",(64,83,51),(153,191,70),5),
 ("The Broken Keep","Iron Revenant","The king's knights defend an empty throne.",(79,84,93),(160,180,203),6),
 ("Void Reliquary","Null Shepherd","The relic begins whispering your own name.",(59,53,87),(135,112,236),7),
 ("The Crimson Gate","Blood Seraph","Nine seals open the road to the Hollow King.",(95,46,55),(231,76,91),8),
 ("The Hollow Throne","Hollow King","Break the crown or become its next vessel.",(75,61,53),(237,193,103),9),
]
# Pillars and sarcophagi: (x, y, width, height). All layouts have open paths.
OBSTACLES=[
 [(102,57,24,27),(348,57,24,27),(102,127,24,27),(348,127,24,27)],
 [(117,42,18,44),(344,42,18,44),(216,117,48,18)],
 [(86,100,40,20),(175,55,35,18),(354,100,40,20)],
 [(111,52,28,30),(211,130,58,21),(341,52,28,30)],
 [(110,105,25,25),(340,105,25,25),(270,55,36,21)],
 [(80,55,24,26),(375,55,24,26),(152,130,33,18),(295,130,33,18)],
 [(120,45,24,44),(336,45,24,44),(120,125,24,28),(336,125,24,28)],
 [(86,94,35,28),(359,94,35,28),(178,61,34,18)],
 [(124,62,26,28),(330,62,26,28),(212,131,56,20)],
 [(98,52,24,25),(358,52,24,25),(98,129,24,25),(358,129,24,25),(265,55,35,18)],
]
MOBS=[
 ("Bone guard",32,7,24,(184,175,145)),
 ("Carrion hound",22,5,44,(151,100,69)),
 ("Cultist",35,8,22,(145,64,106)),
 ("Brute",62,13,17,(128,139,88)),
 ("Wraith",30,9,31,(87,163,189)),
 ("Imp",24,8,49,(203,86,56)),
]
RARES=["Oathcleaver","Graveglass","Tidepiercer","Sunken Star","Black Prism","Sporefang","Kingbreaker","Void Needle","Scarlet Vow","Crown Eater"]
RARITY_COLORS=[(186,185,170),(98,201,145),(112,163,251),(229,177,78)]

ADV_SKILLS=['Aegis quake','Frost chain','Nightfall']
CHAPTERS=[
 'The village of Veyr vanished beneath a chapel. A broken crown binds its dead.\nTake the first shard from the keeper of the graves.',
 'Thorn roots have carried the curse into the earth. A stolen shard feeds them.\nBurn out the roots and follow the ancient river.',
 'The chapel sank when the king refused the river its dead. Its choir still sings.\nSilence the apostle and recover the drowned shard.',
 'A royal smith confesses: he forged the crown from ten cursed fragments.\nThe tyrant of the furnace keeps the fourth.',
 'The catacomb mirrors reveal the king as he was: afraid of his own mortality.\nBreak the wraith that guards his reflection.',
 'The plague below Veyr is no accident. The crown poisoned the fungal heart.\nFree the queen from the fragment embedded in her.',
 'Once defenders of Veyr, the royal guard became prisoners of the crown.\nRelease the revenant from his final command.',
 'The relic remembers the bargain: immortality in exchange for every living soul.\nDestroy its shepherd before the void consumes you.',
 'The crown has opened the final gate. Its seraph refuses to let the king die.\nTake the ninth shard. There is no turning back.',
 'The Hollow King offers you eternal life in place of your own.\nDefeat him. Unite the fragments and destroy the Hollow Crown.',
]

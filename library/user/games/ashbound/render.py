"""Pixel-exact screen layout. Game art and all UI are shared with both backends."""
import math
from game import *
# Per-chapter emissive trim; all costly glow is baked into native-size images.
ACCENTS=[(22,224,250),(249,35,98),(16,235,219),(255,100,12),(197,64,255),
         (139,249,33),(82,143,255),(137,75,255),(255,35,62),(255,194,48)]
HERO_LIGHT=[(55,181,255),(255,126,36),(72,230,152)]
def half(c):return tuple(v//3 for v in c)
def shine(c):return tuple(min(255,int(v*.5+127)) for v in c)

def bar(d,x,y,w,h,ratio,c):
 d.rect(x,y,w,h,(26,28,38));d.rect(x+1,y+1,int((w-2)*clamp(ratio,0,1)),h-2,c);d.outline(x,y,w,h,(68,78,92))
def center(d,y,s,c=WHITE,scale=1):d.text(max(0,(480-len(s)*6*scale)//2),y,s,c,scale)
def box(d,x,y,w,h,c=PANEL):d.rect(x,y,w,h,c);d.outline(x,y,w,h,LINE)
def row(d,x,y,w,s,selected=False,color=WHITE):
 d.rect(x,y,w,17,(29,46,57) if selected else (17,23,35));d.outline(x,y,w,17,(59,207,236) if selected else (41,52,70))
 d.text(x+6,y+5,('> ' if selected else '  ')+s,GOLD if selected else color)
def panel(d,title,subtitle=''):
 d.image('title',0,0);d.rect(0,0,480,30,INK);d.rect(0,29,480,1,LINE)
 center(d,3,title,GOLD,2)
 if subtitle:center(d,20,subtitle,DIM)
def render(g,d):
 s=g.state
 if s=='play':
  d.image('floor%02d'%g.floor,0,0)
  h=g.hero;hero=CLASSES[g.classid];boss=g.boss
  accent=ACCENTS[g.floor];flicker=int(g.time*6)%4
  d.image('gate%02d_%d'%(g.floor,flicker),217,30)
  for lx,ly,phase in ((24,46,0),(456,46,1),(24,155,2),(456,155,3)):
   d.image('flame%02d_%d'%(g.floor,(flicker+phase)%4),lx-8,ly-15)
  if g.secret and not g.secret['found']:
   a=g.secret;d.image('rune',int(a['x'])-7,int(a['y'])-7)
  for item in g.drops:d.image(item['kind'],int(item['x'])-7,int(item['y'])-7)
  if g.cleared:
   d.circle(240,43,15,GOLD);d.circle(240,43,12,PURPLE);d.text(220,59,'DESCEND',GOLD)
  # Render enemy/player sorted by feet so overlaps read naturally.
  actors=[(e['y'],e,False) for e in g.enemies]+[(h['y'],h,True)]
  for _,e,ishero in sorted(actors,key=lambda a:a[0]):
   x,y=int(e['x']),int(e['y']);frame=int(g.time*8)%3
   if ishero:
    d.circle(x,y+8,9,half(HERO_LIGHT[g.classid]))
    d.line(x-7,y+11,x+7,y+11,HERO_LIGHT[g.classid])
    d.image('hero%d_%d'%(g.classid,frame if h['move'] else 0),x-16,y-19)
    if h['hurt']>0:d.circle(x,y,12,WHITE)
   else:
    size=48 if e['boss'] else 28;kind='boss' if e['boss'] else 'mob'
    if e['boss'] and e['wind']>0:
     mode=g.floor
     if mode in (2,4,5):cx,cy=e['target'];d.circle(int(cx),int(cy),34,RED)
     elif mode in (0,6):d.circle(x,y,75 if mode==6 else 60,RED)
     else:d.circle(x,y,26,RED)
    d.image('%s%d_%d'%(kind,e['kind'],frame),x-size//2,y-size//2-3)
    if e['boss'] or e['hp']<e['maxhp']:
     bar(d,x-size//2,y-size//2-8,size,4,e['hp']/e['maxhp'],RED)
    if e['flash']>0:d.circle(x,y,8,WHITE)
  for p in g.shots:
   x,y=int(p['x']),int(p['y']);c=p['color']
   d.line(x-int(p['vx']*.065),y-int(p['vy']*.065),x,y,half(c))
   d.line(x-int(p['vx']*.035),y-int(p['vy']*.035),x,y,c)
   d.rect(x-1,y-1,3,3,c);d.rect(x,y,1,1,shine(c))
  for f in g.fx:
   x,y=int(f['x']),int(f['y'])
   if f['kind']=='ring':
    radius=max(2,int(f['r']*(1-f['life']*.55)));c=f['color']
    d.circle(x,y,radius+2,half(c));d.circle(x,y,radius,c)
    d.circle(x,y,max(1,radius-1),shine(c))
   else:d.text(x-5,y-int((.45-f['life'])*22),f['text'],f['color'])
  d.rect(0,0,480,24,INK);d.rect(0,22,480,1,half(accent));d.rect(0,23,480,1,accent)
  d.text(7,5,'%02d / 10  %s'%(g.floor+1,FLOORS[g.floor][0]),shine(accent))
  status='BOSS' if boss else 'EXIT OPEN' if g.cleared else 'WAVE %d/3   %d LEFT'%(g.wave,len(g.enemies)+g.wave_left)
  d.text(473-len(status)*6,5,status,RED if boss else WHITE)
  if boss:
   bar(d,124,14,232,7,boss['hp']/boss['maxhp'],RED)
   d.text(362,13,FLOORS[g.floor][1],DIM)
  else:
   d.text(7,14,'Crown shards: %d/10'%h['relics'],DIM)
  # Keep HUD over any large boss sprite/spell effects
  d.rect(0,178,480,44,INK);d.rect(0,178,480,1,accent)
  d.text(7,184,'HP %d/%d'%(h['hp'],h['maxhp']),WHITE);bar(d,7,195,110,9,h['hp']/h['maxhp'],RED)
  d.text(129,184,'MP %d/%d'%(h['mp'],h['maxmp']),WHITE);bar(d,129,195,100,9,h['mp']/h['maxmp'],BLUE)
  d.text(241,184,'LV %d  XP'%h['level'],GOLD);bar(d,241,195,85,9,h['xp']/g.xp_need(),GOLD)
  d.image('gold',337,181);d.text(353,184,str(h['gold']),GOLD)
  d.image('health',337,198);d.text(353,201,str(h['health']),WHITE)
  d.image('mana',385,198);d.text(401,201,str(h['mana']),WHITE)
  d.text(430,184,'ATK',DIM);d.text(430,195,str(hero[6]+(h['level']-1)*3+g.bag[g.equipped]['power']),GOLD)
  d.text(7,211,'A Attack   B '+g.skill_name()+'   A+B Menu',DIM)
  if g.msg_t>0:
   text=g.message[:56];w=min(460,len(text)*6+16);x=(480-w)//2
   d.rect(x,145,w,15,(22,20,25));d.outline(x,145,w,15,LINE);d.text(x+8,149,text,GOLD)
 elif s=='title':
  d.image('title',0,0);center(d,65,'ASHBOUND',GOLD,3);center(d,92,'THE HOLLOW CROWN',WHITE,1)
  for i,option in enumerate(g.options()):row(d,141,112+i*20,198,option,g.sel==i)
  center(d,209,'S I N X N E 0   /   P A G E R',DIM)
 elif s=='classes':
  panel(d,'CHOOSE YOUR HERO','Three paths into the Hollow')
  for i,c in enumerate(CLASSES):
   x=12+i*155;box(d,x,38,146,156,(24,36,49) if i==g.sel else PANEL)
   d.outline(x,38,146,156,HERO_LIGHT[i] if i==g.sel else LINE)
   d.image('portrait%d'%i,x+45,41);d.text(x+8,99,c[0],HERO_LIGHT[i])
   for j,txt in enumerate([c[1],c[2]+' / '+c[3],'HP %d   MP %d'%(c[4],c[5]),'Attack %d   Speed %d'%(c[6],c[7])]):
    d.text(x+8,115+j*13,txt,DIM if j==0 else WHITE)
   d.text(x+8,176,'SELECTED' if i==g.sel else ' ',GOLD)
  center(d,209,'D-PAD Select   A Begin   B Back',DIM)
 elif s=='story':
  panel(d,'CHAPTER %02d'% (g.floor+1),FLOORS[g.floor][0].upper())
  d.image('boss%d_0'%g.floor,216,40)
  center(d,91,FLOORS[g.floor][1],GOLD,2)
  words=CHAPTERS[g.floor].split();ls=['']
  for word in words:
   if len(ls[-1])+len(word)>73:ls.append('')
   ls[-1]+=(' ' if ls[-1] else '')+word
  for i,t in enumerate(ls):center(d,116+i*12,t,WHITE)
  center(d,157,'Three hordes guard this shard. Seek the hidden rune.',DIM)
  center(d,170,'Collect the crown fragments. End the waking curse.',DIM)
  row(d,159,184,162,'ENTER THE DEPTHS',True);center(d,209,'A Descend   B Title',DIM)
 elif s=='help':
  panel(d,'FIELD GUIDE','Survive. Scavenge. Descend.')
  for i,t in enumerate(['D-PAD  Move / navigate menus','A      Hold to auto-aim basic attacks','B      Hold to cast your mana-powered skill','A+B    Pause / potions / equipment','Rune   Search each floor for a hidden rare weapon','Portal Defeat 3 horde waves + boss, then approach north gate','Shop   Buy potions, armor, weapon upgrades and rest','Save   Checkpoints at each chapter and shop; death restarts chapter']):
   d.text(18,44+i*19,t,WHITE)
  center(d,209,'A or B to return',GOLD)
 elif s=='pause':
  panel(d,'PAUSED','The Hollow waits')
  for i,t in enumerate(g.options()):row(d,96,37+i*21,288,t,g.sel==i)
  center(d,170,'HP %d/%d   MP %d/%d   Gold %d'%(g.hero['hp'],g.hero['maxhp'],g.hero['mp'],g.hero['maxmp'],g.hero['gold']),WHITE)
  center(d,207,'A Select   B Resume',DIM)
 elif s=='shop':
  panel(d,'THE WAYFARER','A brief sanctuary between depths')
  for i,t in enumerate(g.options()):row(d,15,38+i*22,265,t,g.sel==i)
  box(d,291,38,174,151);d.image('hero%d_0'%g.classid,360,43)
  for i,t in enumerate(['GOLD %d'%g.hero['gold'],'HP %d/%d'%(g.hero['hp'],g.hero['maxhp']),'MP %d/%d'%(g.hero['mp'],g.hero['maxmp']),'Potions H:%d M:%d'%(g.hero['health'],g.hero['mana']),'Armor %d'%g.hero['armor'],'Weapon +%d'%g.bag[g.equipped]['power']]):
   d.text(304,78+i*16,t,GOLD if i==0 else WHITE)
  center(d,209,'D-PAD Select   A Buy / continue',DIM)
 elif s=='gear':
  panel(d,'EQUIPMENT','Equip a weapon or sell a spare')
  for i,w in enumerate(g.bag):
   t=('* ' if i==g.equipped else '  ')+w['name'][:27]+'  +%d'%w['power']
   row(d,20,35+i*20,440,t,g.sel==i,RARITY_COLORS[w['rarity']])
  center(d,199,'A Equip   LEFT+A Sell   B Back',DIM)
  center(d,211,'* Equipped   Gold: %d'%g.hero['gold'],GOLD)
 elif s in ('dead','ending'):
  panel(d,'YOU FELL' if s=='dead' else 'THE CROWN SHATTERS','The curse endures' if s=='dead' else 'The first light returns')
  center(d,51,'Your last checkpoint awaits.' if s=='dead' else 'Ten shards. Ten conquered depths.',WHITE,1)
  center(d,72,'The Hollow King is no more.' if s=='ending' else 'Regroup. Return. Try another path.',DIM)
  center(d,95,'LV %d    MONSTERS %d    GOLD %d'%(g.hero['level'],g.hero['kills'],g.hero['gold']),GOLD)
  for i,t in enumerate(g.options()):row(d,142,122+i*24,196,t,g.sel==i)
  center(d,209,'A Select',DIM)
 if s!='play' and g.msg_t>0 and s in ('gear','shop','pause'):
  d.rect(0,191,480,16,INK);center(d,195,g.message[:70],GOLD)
 d.flip()

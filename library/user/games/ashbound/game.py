#!/usr/bin/env python3
"""Ashbound: The Hollow Crown. Shared game logic for Pager and desktop."""
import os, sys, math, random, time, json
from collections import deque
from world import *
HERE=os.path.dirname(os.path.abspath(__file__))
U,D,L,R,A,B=1,2,4,8,16,32
INK=(8,12,18); PANEL=(16,23,34); LINE=(49,73,98); GOLD=(255,199,86); WHITE=(237,241,249)
DIM=(167,184,200); RED=(246,62,94); BLUE=(37,186,250); GREEN=(81,226,151); PURPLE=(202,104,255)
def _clone(obj):return json.loads(json.dumps(obj))
def clamp(n,a,b):return max(a,min(b,n))
def distance(a,b):return math.hypot(a['x']-b['x'],a['y']-b['y'])
def unit(dx,dy):
 z=math.hypot(dx,dy)
 return (dx/z,dy/z) if z else (1,0)
def weapon(name,power,rarity):return {'name':name,'power':power,'rarity':rarity}
class Game:
 def __init__(self,save=None,seed=None):
  self.save_path=str(save) if save else None;self.rng=random.Random(seed);self.state='title';self.sel=0;self.combo=False
  self.classid=0;self.floor=0;self.hero={};self.bag=[];self.current=None;self.checkpoint=None
  self.message='';self.msg_t=0;self.quit=False;self.sound=True;self.events=[];self.time=0
  self.enemies=[];self.shots=[];self.drops=[];self.fx=[];self.secret=None;self.boss=None;self.wave=0
  self.wave_left=0;self.spawn_cd=0;self.cleared=False; self.read_save()
 def read_save(self):
  if not self.save_path:return
  try:
   with open(self.save_path,'r',encoding='utf-8') as fh:obj=json.loads(fh.read())
   assert obj['version']==1 and 0<=obj['floor']<10 and 0<=obj['classid']<3 and obj['state'] in ('story','shop','ending')
   assert all(k in obj['hero'] for k in ('hp','mp','maxhp','maxmp','level','xp','gold','health','mana','armor','kills','relics'))
   assert 1<=len(obj['bag'])<=8 and 0<=obj['equipped']<len(obj['bag'])
   self.checkpoint=obj
  except (OSError,ValueError,KeyError,TypeError,AssertionError):self.checkpoint=None
 def snapshot(self,state):
  h={k:v for k,v in self.hero.items() if k not in ('x','y','attack','spell','hurt','face','move')}
  return {'version':1,'state':state,'classid':self.classid,'floor':self.floor,'hero':h,'bag':_clone(self.bag),'equipped':self.equipped}
 def save(self,state):
  self.checkpoint=self.snapshot(state)
  if self.save_path:
   try:
    parent=os.path.dirname(os.path.abspath(self.save_path))
    if parent:os.makedirs(parent,exist_ok=True)
    tmp=self.save_path+'.tmp'
    with open(tmp,'w',encoding='utf-8') as fh:fh.write(json.dumps(self.checkpoint,separators=(',',':')))
    os.replace(tmp,self.save_path)
   except OSError:self.note('Save failed - check storage')
 def restore(self):
  if not self.checkpoint:return
  obj=_clone(self.checkpoint);self.classid=obj['classid'];self.floor=obj['floor'];self.hero=obj['hero'];self.hero.setdefault('skill',0);self.bag=obj['bag'];self.equipped=obj['equipped'];self.state=obj['state'];self.sel=0
 def new(self,cid):
  self.classid=cid;self.floor=0;_,_,_,_,hp,mp,_,_,_=CLASSES[cid]
  self.hero={'maxhp':hp,'maxmp':mp,'hp':hp,'mp':mp,'level':1,'xp':0,'gold':25,'health':3,'mana':2,'armor':0,'kills':0,'relics':0,'skill':0}
  self.bag=[weapon(('Rustbound Blade','Coalwood Staff','Ashwood Bow')[cid],0,0)];self.equipped=0
  self.state='story';self.sel=0;self.save('story')
 def note(self,s,seconds=2.4):self.message=s;self.msg_t=seconds
 def event(self,name):self.events.append(name)
 def valid(self,x,y,r=7):
  if not (15+r<=x<=465-r and 36+r<=y<=165-r):return False
  return not any(x+r>a and x-r<a+w and y+r>b and y-r<b+h for a,b,w,h in OBSTACLES[self.floor])
 def clear_line(self,x,y,tx,ty,r=1):
  # Segment vs inflated pillar AABBs: prevents firing through walls.
  dx=tx-x;dy=ty-y
  for a,b,w,h in OBSTACLES[self.floor]:
   t0,t1=0.,1.
   for start,delta,lo,hi in ((x,dx,a-r,a+w+r),(y,dy,b-r,b+h+r)):
    if abs(delta)<.0001:
     if not lo<=start<=hi:t0,t1=1.,0.;break
    else:
     v0=(lo-start)/delta;v1=(hi-start)/delta
     t0=max(t0,min(v0,v1));t1=min(t1,max(v0,v1))
     if t0>t1:break
   if t0<=t1:return False
  return True
 def update_flow(self,dt):
  # Shared 8px navigation grid refreshed twice a second, not per enemy.
  self.flow_cd-=dt
  if self.flow_cd>0:return
  self.flow_cd=.45
  h=self.hero;cells={(x,y) for x in range(24,457,8) for y in range(44,157,8) if self.valid(x,y,6)}
  if not cells:self.flow={};return
  start=min(cells,key=lambda c:(c[0]-h['x'])**2+(c[1]-h['y'])**2)
  flow={start:start};q=deque([start])
  while q:
   a=q.popleft()
   for dx,dy in ((8,0),(-8,0),(0,8),(0,-8)):
    b=(a[0]+dx,a[1]+dy)
    if b in cells and b not in flow:flow[b]=a;q.append(b)
  self.flow=flow
 def chase(self,e,ux,uy,rad):
  h=self.hero
  if self.clear_line(e['x'],e['y'],h['x'],h['y'],rad):return ux,uy
  if rad>6:return ux,uy
  # Choose a reachable nearby grid node, then follow its next waypoint.
  x=round((e['x']-24)/8)*8+24;y=round((e['y']-44)/8)*8+44
  nodes=[]
  for dx in (-8,0,8):
   for dy in (-8,0,8):
    node=(x+dx,y+dy)
    if node in self.flow and self.clear_line(e['x'],e['y'],node[0],node[1],rad):
     nodes.append(node)
  if not nodes:return ux,uy
  node=min(nodes,key=lambda n:(n[0]-e['x'])**2+(n[1]-e['y'])**2)
  target=self.flow[node]
  if not self.clear_line(e['x'],e['y'],target[0],target[1],rad):target=node
  return unit(target[0]-e['x'],target[1]-e['y'])
 def move(self,e,dx,dy,r=7):
  if self.valid(e['x']+dx,e['y'],r):e['x']+=dx
  if self.valid(e['x'],e['y']+dy,r):e['y']+=dy
 def point(self,away=0,r=8):
  for tries in range(150):
   x=self.rng.randint(26,454);y=self.rng.randint(47,153)
   if self.valid(x,y,r) and math.hypot(x-self.hero.get('x',240),y-self.hero.get('y',103))>=away:return x,y
  return 40,100
 def enter_floor(self):
  self.hero.update(x=240.,y=104.,attack=0.,spell=0.,hurt=0.,face=1.,move=False)
  self.enemies=[];self.shots=[];self.drops=[];self.fx=[];self.boss=None;self.wave=1;self.wave_left=10+self.floor*2;self.spawn_cd=.1;self.cleared=False;self.boss_wait=0;self.flow={};self.flow_cd=0
  x,y=self.point(74)
  # Each floor contains a randomly selected rare and randomly placed hidden rune.
  self.secret={'x':x,'y':y,'name':self.rng.choice(RARES),'power':6+self.floor*3+self.rng.randrange(2,7),'found':False}
  self.state='play';self.sel=0;self.note('Wave 1 - survive the horde',2.8)
 def xp_need(self):return 45+self.hero['level']*30
 def gain_xp(self,n):
  h=self.hero;h['xp']+=n
  while h['xp']>=self.xp_need():
   h['xp']-=self.xp_need();h['level']+=1;h['maxhp']+=9;h['maxmp']+=5
   h['hp']=min(h['maxhp'],h['hp']+24);h['mp']=min(h['maxmp'],h['mp']+18)
   self.note('NEW SKILL! Equip in pause menu' if h['level']==5 else 'LEVEL UP!  Lv %d'%h['level']);self.event('level')
 def add_weapon(self,w):
  # Retain equipped weapon; when full sell lowest spare automatically.
  if len(self.bag)>=8:
   j=min((i for i in range(len(self.bag)) if i!=self.equipped),key=lambda i:self.bag[i]['power'])
   self.hero['gold']+=max(7,self.bag[j]['power']*2);self.bag.pop(j)
   if j<self.equipped:self.equipped-=1
  self.bag.append(w)
  if w['power']>self.bag[self.equipped]['power']:self.equipped=len(self.bag)-1;self.note('Equipped '+w['name'])
  else:self.note('Loot: '+w['name'])
  self.event('loot')
 def spawn(self,kind=None,boss=False):
  if boss:
   x,y=240,79
   if not self.valid(x,y,16):x,y=self.point(80,15)
   e={'kind':self.floor,'boss':True,'x':float(x),'y':float(y),'hp':190+60*self.floor,'maxhp':190+60*self.floor,'dmg':10+self.floor*2,'speed':16+self.floor*1.4,'cd':1.5,'flash':0.,'cast':2.0,'wind':0.,'age':0.,'target':(240,104)}
   self.enemies.append(e);self.boss=e;self.note('BOSS: '+FLOORS[self.floor][1],3);self.event('boss');return
  if kind is None:kind=self.rng.randrange(min(6,2+self.floor//2))
  x,y=self.point(80,12);_,hp,dmg,spd,_=MOBS[kind];hp+=self.floor*7
  self.enemies.append({'kind':kind,'boss':False,'x':float(x),'y':float(y),'hp':hp,'maxhp':hp,'dmg':dmg+self.floor,'speed':spd+self.floor*1.5,'cd':self.rng.random()+.4,'flash':0.,'age':0.})
 def harm(self,e,damage):
  if e['hp']<=0:return
  e['hp']-=damage;e['flash']=.13
  if len(self.fx)<30:self.fx.append({'x':e['x'],'y':e['y']-8,'life':.45,'kind':'number','text':str(damage),'color':GOLD if e['boss'] else WHITE})
  if e['hp']<=0:
   self.hero['kills']+=1;self.gain_xp(45+self.floor*8 if e['boss'] else 9+self.floor*2)
   self.hero['gold']+=75+15*self.floor if e['boss'] else 1+self.floor//3
   if e['boss']:
    self.add_weapon(weapon(FLOORS[self.floor][1]+"'s Relic",5+self.floor*3,2))
    self.hero['relics']+=1;self.hero['hp']=min(self.hero['maxhp'],self.hero['hp']+25);self.hero['mp']=self.hero['maxmp']
    self.boss=None;self.cleared=True;self.shots=[];self.note('Crown shard recovered!  Collect loot.',3);self.event('boss_down')
   else:
    k=self.rng.random()
    typ='gold' if k<.64 else 'health' if k<.74 else 'mana' if k<.83 else 'loot' if k<.9 else None
    if typ and len(self.drops)<32:self.drops.append({'kind':typ,'x':e['x'],'y':e['y'],'life':16.,'amount':self.rng.randint(3,7)+self.floor})
    self.event('kill')
 def hurt(self,dmg):
  h=self.hero
  if h['hurt']>0:return
  h['hp']=max(0,h['hp']-max(1,dmg-h['armor']));h['hurt']=.55;self.event('hurt')
 def potion(self,typ):
  h=self.hero;stat='hp' if typ=='health' else 'mp';maxstat='max'+stat
  if h[typ]<=0:self.note('No '+typ+' potions');return False
  if h[stat]>=h[maxstat]:self.note('Already full');return False
  h[typ]-=1;h[stat]=min(h[maxstat],h[stat]+int(h[maxstat]*.65));self.note(typ.title()+' restored');self.event('potion');return True
 def projectile(self,x,y,dx,dy,dmg,enemy=False,color=None,speed=144,life=1.4):
  if len(self.shots)>=64:return
  self.shots.append({'x':x,'y':y,'vx':dx*speed,'vy':dy*speed,'damage':dmg,'enemy':enemy,'life':life,'color':color or (RED if enemy else GOLD)})
 def skill_name(self):
  return ADV_SKILLS[self.classid] if self.hero.get('skill',0) else CLASSES[self.classid][3]
 def attack(self,spell=False):
  h=self.hero;cid=self.classid;role=CLASSES[cid];key='spell' if spell else 'attack'
  if h[key]>0:return
  living=[e for e in self.enemies if e['hp']>0]
  targets=living
  if cid!=0 and not spell:
   targets=[e for e in living if self.clear_line(h['x'],h['y'],e['x'],e['y'])]
  target=min(targets,key=lambda e:distance(h,e)) if targets else None
  dx,dy=unit(target['x']-h['x'],target['y']-h['y']) if target else (h['face'],0)
  dmg=role[6]+(h['level']-1)*3+self.bag[self.equipped]['power']
  c=role[-1]
  if spell:
   advanced=bool(h.get('skill',0) and h['level']>=5)
   cost=(18+cid*2) if advanced else 12 if cid==0 else 17 if cid==1 else 14
   if h['mp']<cost:self.note('Not enough mana');h[key]=.45;return
   h['mp']-=cost;h[key]=1.7
   if advanced:
    if cid==0:
     h['hurt']=max(h['hurt'],2.5);h['hp']=min(h['maxhp'],h['hp']+8+h['level']*2)
     self.fx.append({'x':h['x'],'y':h['y'],'life':.55,'kind':'ring','r':62,'color':BLUE})
     for e in living:
      if distance(h,e)<62:self.harm(e,dmg+24)
    elif cid==1:
     for e in sorted(living,key=lambda e:distance(h,e))[:6]:
      if distance(h,e)<150:self.harm(e,dmg*2+20);self.fx.append({'x':e['x'],'y':e['y'],'life':.4,'kind':'ring','r':22,'color':BLUE})
    else:
     for k in range(12):
      theta=k*math.pi/6;self.projectile(h['x'],h['y'],math.cos(theta),math.sin(theta),dmg+26,color=PURPLE,speed=215)
     h['hurt']=max(h['hurt'],.8)
   elif cid==0 or cid==1:
    radius=56 if cid==0 else 77;self.fx.append({'x':h['x'],'y':h['y'],'life':.35,'kind':'ring','r':radius,'color':GOLD if cid==0 else (247,113,42)})
    for e in living:
     if distance(h,e)<=radius:self.harm(e,dmg*2+12)
    if cid==0:h['hurt']=max(h['hurt'],.85)
   else:
    for a in (-.46,-.23,0,.23,.46):
     co,si=math.cos(a),math.sin(a);self.projectile(h['x'],h['y'],dx*co-dy*si,dx*si+dy*co,dmg+17,color=GREEN,speed=180)
    h['hurt']=max(h['hurt'],.35)
   self.event('spell')
  elif cid==0:
   h[key]=.34;self.fx.append({'x':h['x']+dx*13,'y':h['y']+dy*13,'life':.17,'kind':'ring','r':17,'color':GOLD})
   for e in living:
    if distance(h,e)<(43 if e['boss'] else 36):self.harm(e,dmg)
  else:
   h[key]=.32 if cid==1 else .25;self.projectile(h['x'],h['y'],dx,dy,dmg,color=(238,107,46) if cid==1 else GREEN,speed=155 if cid==1 else 215)
 def update_play(self,dt,held,pressed):
  h=self.hero
  if (held&(A|B))==(A|B):
   if not self.combo:self.state='pause';self.sel=0;self.combo=True
   return
  h['attack']=max(0,h['attack']-dt);h['spell']=max(0,h['spell']-dt);h['hurt']=max(0,h['hurt']-dt)
  h['mp']=min(h['maxmp'],h['mp']+dt*(3.5+self.hero['level']*.25))
  vx=bool(held&R)-bool(held&L);vy=bool(held&D)-bool(held&U);h['move']=bool(vx or vy)
  if vx or vy:
   ux,uy=unit(vx,vy);speed=CLASSES[self.classid][7];self.move(h,ux*speed*dt,uy*speed*dt)
   if vx:h['face']=vx
  if held&A:self.attack()
  if held&B:self.attack(True)
  if self.secret and not self.secret['found'] and distance(h,self.secret)<13:
   self.secret['found']=True;self.add_weapon(weapon(self.secret['name'],self.secret['power'],3));self.note('LEGENDARY! '+self.secret['name'],3);self.event('level')
  # Spawn waves over time, cap live enemies for constrained hardware.
  if not self.cleared and self.boss is None:
   self.spawn_cd-=dt
   if self.wave_left>0 and self.spawn_cd<=0 and len(self.enemies)<18:
    self.spawn();self.wave_left-=1;self.spawn_cd=max(.20,.68-self.floor*.035)
   elif self.wave_left==0 and not self.enemies:
    self.boss_wait+=dt
    if self.boss_wait>1.15:
     self.boss_wait=0
     if self.wave<3:
      self.wave+=1;self.wave_left=10+self.floor*2+self.wave*3;self.note('Wave %d - incoming!'%self.wave)
     else:self.spawn(boss=True)
  # Enemies: steer around obstacles, ranged casts, and distinct boss actions.
  if self.enemies:self.update_flow(dt)
  for e in self.enemies:
   if e['hp']<=0:continue
   e['age']+=dt;e['cd']-=dt;e['flash']=max(0,e['flash']-dt)
   ux,uy=unit(h['x']-e['x'],h['y']-e['y']);dist=distance(h,e)
   rad=14 if e['boss'] else 6
   ranged=(not e['boss'] and e['kind'] in (2,4))
   if not e['boss']:
    # Gentle separation avoids drawing overlapping hordes as one monster.
    for other in self.enemies:
     if other is e or other['boss'] or other['hp']<=0:continue
     dx=e['x']-other['x'];dy=e['y']-other['y'];sq=dx*dx+dy*dy
     if 0.1<sq<100:
      z=math.sqrt(sq);self.move(e,dx/z*dt*8,dy/z*dt*8,6)
   desire=25 if ranged else 19 if e['boss'] else 11
   if dist>desire or not self.clear_line(e['x'],e['y'],h['x'],h['y']):
    old=(e['x'],e['y'])
    mx,my=self.chase(e,ux,uy,rad)
    self.move(e,mx*e['speed']*dt,my*e['speed']*dt,rad)
    if math.hypot(e['x']-old[0],e['y']-old[1])<.2:
     # Persist a steering side to avoid oscillating on pillar corners.
     side=e.get('side',1 if int(e['x']+e['y'])%2 else -1)
     e['side']=side
     self.move(e,-uy*e['speed']*dt*side,ux*e['speed']*dt*side,rad)
     if math.hypot(e['x']-old[0],e['y']-old[1])<.1:
      e['side']=-side
      self.move(e,uy*e['speed']*dt*side,-ux*e['speed']*dt*side,rad)
   if e['cd']<=0:
    if dist<desire+8 and not ranged:self.hurt(e['dmg']);e['cd']=.9
    elif ranged and dist<145 and self.clear_line(e['x'],e['y'],h['x'],h['y']):self.projectile(e['x'],e['y'],ux,uy,e['dmg'],True,speed=78);e['cd']=2.1
   if e['boss']:
    e['cast']-=dt
    if e['wind']>0:
     e['wind']-=dt
     if e['wind']<=0:
      mode=self.floor
      if mode in (0,6):
       if distance(h,e)<(75 if mode==6 else 60):self.hurt(e['dmg']+7)
       self.fx.append({'x':e['x'],'y':e['y'],'life':.35,'kind':'ring','r':60,'color':RED})
      elif mode in (1,7):
       count=12 if mode==7 else 8
       for k in range(count):
        a=k*2*math.pi/count+e['age']*.21;self.projectile(e['x'],e['y'],math.cos(a),math.sin(a),e['dmg'],True,speed=85)
      elif mode in (2,4,5):
       x,y=e['target']
       if math.hypot(h['x']-x,h['y']-y)<34:self.hurt(e['dmg']+10)
       if mode==4:
        for a in range(4):self.projectile(x,y,math.cos(a*math.pi/2),math.sin(a*math.pi/2),e['dmg'],True,speed=95)
       if mode==5 and len(self.enemies)<7:self.spawn(4)
       self.fx.append({'x':x,'y':y,'life':.45,'kind':'ring','r':34,'color':PURPLE})
      else:
       for a in ((-.75,-.375,0,.375,.75) if mode in (8,9) else (-.4,0,.4)):
        co,si=math.cos(a),math.sin(a);self.projectile(e['x'],e['y'],ux*co-uy*si,ux*si+uy*co,e['dmg'],True,speed=112)
       if mode in (3,9) and len(self.enemies)<7:self.spawn((self.floor+1)%6)
       if mode==9:
        for k in range(8):
         a=k*math.pi/4;self.projectile(e['x'],e['y'],math.cos(a),math.sin(a),e['dmg'],True,speed=78)
      e['cast']=max(1.3,3.6-self.floor*.12-(.7 if e['hp']<e['maxhp']/2 else 0))
    elif e['cast']<=0:e['wind']=.75;e['target']=(h['x'],h['y'])
  self.enemies=[e for e in self.enemies if e['hp']>0]
  for s in self.shots:
   dx=s['vx']*dt;dy=s['vy']*dt;s['life']-=dt
   # 2 substeps prevent fast shots tunnelling through small sprites
   for _ in range(2):
    s['x']+=dx*.5;s['y']+=dy*.5
    if not self.valid(s['x'],s['y'],1):s['life']=0;break
    if s['enemy']:
     if distance(h,s)<10:self.hurt(s['damage']);s['life']=0;break
    else:
     hit=next((e for e in self.enemies if e['hp']>0 and distance(e,s)<(19 if e['boss'] else 10)),None)
     if hit:self.harm(hit,s['damage']);s['life']=0;break
  self.shots=[s for s in self.shots if s['life']>0];self.enemies=[e for e in self.enemies if e['hp']>0]
  for d in self.drops:
   d['life']-=dt
   if distance(h,d)<14:
    d['life']=0;k=d['kind']
    if k=='gold':h['gold']+=d['amount'];self.event('loot')
    elif k in ('health','mana'):h[k]=min(99,h[k]+1);self.event('loot')
    else:
     rare=self.rng.choices([0,1,2],[45,45,10])[0];name=['Iron','Runed','Astral'][rare]+' '+('Blade','Staff','Bow')[self.classid]
     self.add_weapon(weapon(name,2+self.floor*3+rare*3+self.rng.randrange(4),rare))
  self.drops=[d for d in self.drops if d['life']>0]
  for f in self.fx:f['life']-=dt
  self.fx=[f for f in self.fx if f['life']>0][-30:]
  if h['hp']<=0:self.state='dead';self.sel=0;self.event('dead')
  elif self.cleared and not self.enemies and math.hypot(h['x']-240,h['y']-43)<20:
   self.state='ending' if self.floor==9 else 'shop';self.sel=0;self.save(self.state)
 def options(self):
  if self.state=='title':return ['Continue','New adventure','How to play','Exit'] if self.checkpoint else ['New adventure','How to play','Exit']
  if self.state=='pause':return ['Resume','Health potion (%d)'%self.hero['health'],'Mana potion (%d)'%self.hero['mana'],'Equipment','Skill: '+self.skill_name(),'Quit to title (checkpoint)']
  if self.state=='shop':
   return ['Health potion   15g','Mana potion      12g','Upgrade weapon   %dg'%self.upgrade_cost(),'Armor +1         %dg'%self.armor_cost(),'Rest / heal      20g','Equipment / sell','Descend']
  if self.state=='dead':return ['Retry checkpoint','Title']
  if self.state=='ending':return ['New journey','Title']
  return []
 def upgrade_cost(self):return 35+12*self.floor
 def armor_cost(self):return 30+10*self.hero['armor']
 def buy(self,index):
  h=self.hero
  if index==5:self.prev='shop';self.state='gear';self.sel=self.equipped;return
  if index==6:
   self.floor+=1;h['hp']=min(h['maxhp'],h['hp']+20);h['mp']=h['maxmp'];self.state='story';self.sel=0;self.save('story');return
  cost=[15,12,self.upgrade_cost(),self.armor_cost(),20][index]
  if h['gold']<cost:self.note('Not enough gold');return
  if index==0:h['health']+=1
  elif index==1:h['mana']+=1
  elif index==2:self.bag[self.equipped]['power']+=4
  elif index==3:h['armor']+=1
  else:h['hp']=h['maxhp'];h['mp']=h['maxmp']
  h['gold']-=cost;self.note('Purchased');self.event('loot');self.save('shop')
 def update(self,dt,held=0,pressed=0):
  dt=clamp(dt,0,.075);self.time+=dt;self.msg_t=max(0,self.msg_t-dt)
  if (held&(A|B))!=(A|B):self.combo=False
  elif self.combo and self.state!='play':return
  if self.state=='play':self.update_play(dt,held,pressed);return
  if self.state=='classes':
   if pressed&(L|U):self.sel=(self.sel-1)%3
   if pressed&(R|D):self.sel=(self.sel+1)%3
   if pressed&A:self.new(self.sel)
   elif pressed&B:self.state='title';self.sel=0
   return
  if self.state=='story':
   if pressed&A:self.enter_floor()
   elif pressed&B:self.state='title';self.sel=0
   return
  if self.state=='help':
   if pressed&(A|B):self.state='title';self.sel=0
   return
  if self.state=='gear':
   if pressed&U:self.sel=(self.sel-1)%len(self.bag)
   if pressed&D:self.sel=(self.sel+1)%len(self.bag)
   if pressed&A:
    if held&L and len(self.bag)>1 and self.sel!=self.equipped:
     self.hero['gold']+=max(5,self.bag[self.sel]['power']*2);self.bag.pop(self.sel)
     if self.sel<self.equipped:self.equipped-=1
     self.sel=min(self.sel,len(self.bag)-1);self.note('Sold item')
    else:self.equipped=self.sel;self.note('Equipped '+self.bag[self.sel]['name'])
    if self.prev=='shop':self.save('shop')
   if pressed&B:self.state=self.prev;self.sel=0
   return
  opts=self.options()
  if opts:
   if pressed&U:self.sel=(self.sel-1)%len(opts)
   if pressed&D:self.sel=(self.sel+1)%len(opts)
   if pressed&A:
    choice=opts[self.sel]
    if self.state=='title':
     if choice=='Continue':self.restore()
     elif choice=='New adventure':self.state='classes';self.sel=0
     elif choice=='How to play':self.state='help'
     else:self.quit=True
    elif self.state=='pause':
     if self.sel==0:self.state='play'
     elif self.sel in (1,2):self.potion('health' if self.sel==1 else 'mana')
     elif self.sel==3:self.prev='pause';self.state='gear';self.sel=self.equipped
     elif self.sel==4:
      if self.hero['level']<5:self.note('Advanced skill unlocks at LV 5')
      else:self.hero['skill']=1-self.hero.get('skill',0);self.note('Skill: '+self.skill_name())
     else:self.state='title';self.sel=0
    elif self.state=='shop':self.buy(self.sel)
    elif self.state=='dead':
     if self.sel==0:self.restore()
     else:self.state='title';self.sel=0
    elif self.state=='ending':
     self.state='classes' if self.sel==0 else 'title';self.sel=0
   elif pressed&B:
    if self.state=='pause':self.state='play'
    elif self.state=='title':self.quit=True

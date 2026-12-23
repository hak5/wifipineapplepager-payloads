"""Hardware renderer using pagerctl; a matching Pillow renderer for host previews."""
import sys,os,time
from game import U,D,L,R,A,B
ASSETS=os.path.join(os.path.dirname(os.path.abspath(__file__)),'assets')
def asset_paths():
 return [os.path.join(ASSETS,name) for name in sorted(os.listdir(ASSETS)) if name.lower().endswith('.png')]
class PagerDisplay:
 def __init__(self):
  from pagerctl import Pager
  self.p=Pager();self.active=False;self.cache={}
  if self.p.init()!=0:raise RuntimeError("PAGERCTL failed to initialize display/input")
  self.active=True
  try:
   self.p.set_rotation(270)
   self.mapping=[(self.p.BTN_UP,U),(self.p.BTN_DOWN,D),(self.p.BTN_LEFT,L),(self.p.BTN_RIGHT,R),(self.p.BTN_A,A),(self.p.BTN_B,B)]
   for path in asset_paths():
    handle=self.p.load_image(path)
    if not handle:raise RuntimeError('Could not load '+path)
    self.cache[os.path.splitext(os.path.basename(path))[0]]=handle
  except BaseException:
   self.close();raise
 def c(self,c):return self.p.rgb(*c)
 def rect(self,x,y,w,h,c):
  if w<=0 or h<=0:return
  x2=min(480,x+w);y2=min(222,y+h);x=max(0,x);y=max(0,y)
  if x2>x and y2>y:self.p.fill_rect(x,y,x2-x,y2-y,self.c(c))
 def outline(self,x,y,w,h,c):
  if w>0 and h>0:self.p.rect(x,y,w,h,self.c(c))
 def image(self,name,x,y):self.p.draw_image(x,y,self.cache[name])
 def text(self,x,y,s,c,scale=1):
  if y<0 or y>215:return
  s=str(s)
  if x<0:s=s[min(len(s),(-x+6*scale-1)//(6*scale)):];x=0
  self.p.draw_text(x,y,s[:max(0,(480-x)//(6*scale))],self.c(c),scale)
 def circle(self,x,y,r,c):self.p.circle(x,y,r,self.c(c))
 def line(self,x,y,x2,y2,c):self.p.line(x,y,x2,y2,self.c(c))
 def flip(self):self.p.flip()
 def input(self):
  current,pressed,released=self.p.poll_input()
  def conv(mask):return sum(b for a,b in self.mapping if mask&a)
  return conv(current),conv(pressed)
 def audio(self,events):
  # Optional short feedback; avoid blocking render for routine kills.
  tones={'boss':(220,20),'boss_down':(740,25),'level':(880,25),'spell':(510,10),'dead':(140,25),'potion':(660,15)}
  for k in ('dead','boss_down','boss','level','potion','spell'):
   if k in events:
    try:self.p.beep(*tones[k])
    except Exception:pass
    break
 def close(self):
  if not self.active:return
  self.active=False
  for handle in self.cache.values():
   try:self.p.free_image(handle)
   except Exception:pass
  self.p.cleanup()

class PillowDisplay:
 def __init__(self):
  from PIL import Image,ImageDraw,ImageFont
  self.Image=Image;self.ImageDraw=ImageDraw
  self.cache={os.path.splitext(os.path.basename(p))[0]:Image.open(p).convert('RGBA') for p in asset_paths()}
  self.im=Image.new('RGBA',(480,222));self.draw=ImageDraw.Draw(self.im)
  self.fonts={}
  for size in (1,2,3):
   try:self.fonts[size]=ImageFont.truetype('DejaVuSansMono.ttf',size*10)
   except OSError:self.fonts[size]=ImageFont.load_default()
 def rect(self,x,y,w,h,c):
  if w>0 and h>0:self.draw.rectangle((x,y,x+w-1,y+h-1),fill=c)
 def outline(self,x,y,w,h,c):
  if w>0 and h>0:self.draw.rectangle((x,y,x+w-1,y+h-1),outline=c)
 def image(self,name,x,y):
  im=self.cache[name];self.im.paste(im,(x,y),im)
 def text(self,x,y,s,c,scale=1):
  self.draw.text((x,y),str(s),fill=c,font=self.fonts[scale],anchor='lt')
 def circle(self,x,y,r,c):self.draw.ellipse((x-r,y-r,x+r,y+r),outline=c)
 def line(self,x,y,x2,y2,c):self.draw.line((x,y,x2,y2),fill=c)
 def flip(self):pass
 def save(self,path,scale=1):
  im=self.im.convert('RGB')
  if scale!=1:im=im.resize((480*scale,222*scale),self.Image.Resampling.NEAREST)
  im.save(path)

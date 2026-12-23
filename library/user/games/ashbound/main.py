#!/usr/bin/env python3
"""Entry point: Pager by default; --desktop provides a playable local simulator."""
import os,sys,time,signal
from game import *
from render import render
from backend import PagerDisplay,PillowDisplay
def pager(save):
 # SIGTERM hands framebuffer ownership back through the launcher.
 def stop(*args):raise KeyboardInterrupt
 signal.signal(signal.SIGTERM,stop)
 g=Game(save);d=PagerDisplay();last=time.monotonic()
 try:
  while not g.quit:
   t=time.monotonic();held,pressed=d.input();g.update(t-last,held,pressed);last=t
   render(g,d);d.audio(g.events);g.events.clear()
   time.sleep(max(0,.040-(time.monotonic()-t)))
 except KeyboardInterrupt:pass
 finally:d.close()
def desktop_run(save,scale):
 import tkinter as tk
 from PIL import ImageTk
 root=tk.Tk();root.title('Ashbound — Pager simulator');root.resizable(False,False)
 d=PillowDisplay();g=Game(save);label=tk.Label(root);label.pack()
 keys={'Up':U,'Down':D,'Left':L,'Right':R,'w':U,'s':D,'a':L,'d':R,'z':A,'x':B,'Return':A,'BackSpace':B}
 held=0;pressed=0;last=time.monotonic()
 def down(e):
  nonlocal held,pressed
  k=keys.get(e.keysym,0)
  if not (held&k):pressed|=k
  held|=k
 def up(e):
  nonlocal held
  held&=~keys.get(e.keysym,0)
 def blur(e):
  nonlocal held
  held=0
 root.bind('<KeyPress>',down);root.bind('<KeyRelease>',up);root.bind('<FocusOut>',blur)
 def frame():
  nonlocal last,pressed
  t=time.monotonic();g.update(t-last,held,pressed);last=t;pressed=0
  render(g,d);g.events.clear()
  im=d.im.resize((480*scale,222*scale),d.Image.Resampling.NEAREST)
  label.photo=ImageTk.PhotoImage(im);label.configure(image=label.photo)
  if g.quit:root.destroy()
  else:root.after(40,frame)
 frame();root.mainloop()
def _parse_args(argv):
 desktop=False;scale=2;save=None;i=0
 while i<len(argv):
  a=argv[i]
  if a=='--desktop':desktop=True
  elif a=='--scale' and i+1<len(argv):
   i+=1
   if argv[i] in ('3','2','1'):scale=int(argv[i])
  elif a=='--save' and i+1<len(argv):
   i+=1;save=argv[i]
  i+=1
 return desktop,scale,save
if __name__=='__main__':
 desktop,scale,save=_parse_args(sys.argv[1:])
 save=save or (os.path.join(os.path.expanduser('~'),'.ashbound-save.json') if desktop else os.path.join(os.path.dirname(os.path.abspath(__file__)),'save.json'))
 if desktop:
  desktop_run(save,scale)
 else:
  try:
   pager(save)
  except SystemExit:raise
  except BaseException:
   try:
    import traceback;traceback.print_exc()
   except Exception:
    print('Ashbound error:',sys.exc_info()[1],file=sys.stderr)
   sys.exit(1)

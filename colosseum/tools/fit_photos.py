"""Where the interior photos were taken from, and the bay numbers drawn on them: tools/fit_photos.py <output folder>
needs numpy, scipy and pillow. Reading errors of a few metres are normal: the points are picked by eye."""
import math
import os
import sys

import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'blender'))
import grid as G
from scipy.optimize import least_squares
from PIL import Image, ImageDraw
R=os.path.join(ROOT, 'reference', 'images')+'/'; S=sys.argv[1].rstrip('/')+'/'
def ft(b):
    lo=G.span(int(math.floor(b+.5))%80); k=b+.5-math.floor(b+.5); return lo[0]+(lo[1]-lo[0])*k
def O(b,v,z): return (*G.at(ft(b%80),v)[:2],z)
def I(b,d,z): return (*G.cavea(ft(b%80),d)[:2],z)
def proj(p,c,W,H):
    ex,ey,ez,yaw,pit,hf=p
    e=np.array([ex,ey,ez]); fw=np.array([math.cos(yaw)*math.cos(pit),math.sin(yaw)*math.cos(pit),math.sin(pit)])
    r=np.array([math.sin(yaw),-math.cos(yaw),0]); u=np.cross(r,fw)
    d=np.atleast_2d(np.array(c,float))-e; z=d@fw; z=np.where(z<.1,np.nan,z); f=W/2/math.tan(hf/2)
    return np.stack([W/2+f*(d@r)/z,H/2-f*(d@u)/z],1)
k=1920/1288
P={'c':('04_2022_Roma_Colosseo_Sostruzioni_voltate_a_botte_delle_grad.jpg',(-60,0,15,0,0,1.2),
  [(O(0,15.8,18.4),(622,157))]+[(O(i,15.8,18.4),(x,157)) for i,x in ((1,582),(2,551),(3,518),(4,484),(5,450),(6,417))]+
  [(O(65.5,15.8,30),(1175,83)),(O(0,15.8,24.2),(632,124)),(O(3.5,2.4,47.6),(495,13)),((18,21.6,0),(432,358)),((18,-21.6,0),(850,368))]),
 'i2':('0_Colosseum_Rome_111001_2a.jpg',(25,-40,13.5,2.5,0,1.1),
  [(O(40.5,15.8,30),(281,350)),(O(35.5,2.4,48),(452,207)),(O(37.5,15.8,30),(470,363)),(I(40,22.1,0),(357,685)),(I(40,22.1,6.6),(357,600)),(I(40,22.1,12.9),(357,540))]+
  [(I(b,24.5,13.3),(x,505)) for b,x in ((38,430),(37,477),(36,522),(34,621),(32,718),(30,828),(28,944),(26,1068),(24,1198))]),
 'i7':('0_Colosseum_Rome_111001_7a.jpg',(20,40,14,3.9,0,1.1),
  [(O(59.5,15.8,30),(196,205)),(O(53.5,15.8,30),(588,202)),(I(40,22.1,6.6),(1197,488)),(I(40,22.1,12.9),(1200,400)),((-41.5,0,0),(1010,640))])}
for n,(file,x0,pts) in P.items():
    im=Image.open(R+file).convert('RGB'); W,H=im.size
    c=[a for a,_ in pts]; m=np.array([b for _,b in pts],float)*k
    def res(p):
        q=np.nan_to_num(proj(p,c,W,H)-m,nan=5000); return np.concatenate([q.ravel(),[(p[2]-14.5)*8]])
    best=None
    for dx in (-25,0,25):
      for dy in (-20,0,20):
        for hf in (.9,1.2,1.5):
          for dyaw in (-.4,0,.4):
            r=least_squares(res,np.array([x0[0]+dx,x0[1]+dy,x0[2],x0[3]+dyaw,0,hf]),loss='soft_l1',f_scale=20,x_scale=[10,10,1,.2,.1,.2],max_nfev=200)
            if .5<r.x[5]<2.2 and (best is None or r.cost<best.cost): best=r
    p=best.x; e=p[:3]; t=e+50*np.array([math.cos(p[3])*math.cos(p[4]),math.sin(p[3])*math.cos(p[4]),math.sin(p[4])])
    print(n,'cost %.0f'%best.cost,res(p)[:-1].reshape(-1,2).round(0).tolist()); print('VIEW r_%s ruin 0 %.1f %.1f %.1f %.1f %.1f %.1f %.0f'%(n,*e,*t,math.degrees(p[5])))
    d=ImageDraw.Draw(im)
    for b in range(80):
        for fn,v,z,col in ((O,15.8,28,'yellow'),(I,22.1,12.5,'lime')):
            q=proj(p,[fn(b,v,z)],W,H)[0]
            if not np.isnan(q).any() and -50<q[0]<W and -50<q[1]<H: d.text((q[0]-10,q[1]-10),str(b),fill=col,stroke_width=3,stroke_fill='black',font_size=22)
    im.save(S+'lac_%s.jpg'%n,quality=88)

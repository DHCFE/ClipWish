"""Run with python3.11 gold.py. FFmpeg, NumPy and Pillow required."""
from pathlib import Path
import argparse, os, subprocess as sp, numpy as np
from PIL import Image,ImageDraw,ImageFilter
os.chdir(Path(__file__).parent)
BEATS=[9,22,36,44,58] # 帧号，从零开始
args=argparse.ArgumentParser(description='重绘《五音》，保留原声')
args.add_argument('--stars',type=int,default=19,help='末音星芒数，0 到 80')
args.add_argument('--out',default='我的试拍.mp4',help='新文件名，默认写入脚本所在目录')
opt=args.parse_args()
if not 0<=opt.stars<=80: args.error('请输入 0 到 80 的整数')
if not opt.out.lower().endswith('.mp4') or Path(opt.out).exists(): args.error('请使用新的 MP4 文件名')
STARS=opt.stars
GOLD=np.array([255,153,43],np.float32)
IVORY=np.array([255,232,177],np.float32)
rng=np.random.default_rng(101)
Y,X=np.mgrid[:540,:960].astype('f')
def g(d): return np.exp(-d*d)
def col(d,c):return d[...,None]*c
base=col(g((X-480)/440)*g((Y-240)/240),np.array([32,19,15],'f'))+[11,7,13]
base=base.astype('f')+rng.normal(0,1,(540,960,1)).astype('f')
dust=rng.random((300,4))
particles=rng.random((STARS,3))
pipe=sp.Popen(['ffmpeg','-n','-loglevel','error','-f','rawvideo','-pix_fmt','rgb24','-s','960x540','-r','30','-i','-','-i','五音.mp4','-map','0:v','-map','1:a:0','-c:v','libx264','-crf','14','-pix_fmt','yuv420p','-c:a','copy','-movflags','+faststart',opt.out],stdin=sp.PIPE)
for n in range(90):
 f=base.copy()
 zoom=np.sin(n*.023)
 for i,b in enumerate(BEATS):
  age=max(n-b,0); energy=(n>=b)*(.33+1.06*np.exp(-age/9))
  cx=480+(i-2)*(156+12.6*zoom)
  cy=244-59*np.exp(-age*.105)*np.sin(age*.37)
  r=55.5+4.7*zoom
  box=np.s_[:,max(0,int(cx)-194):min(960,int(cx)+195)]
  x=X[box]-cx; y=Y[box]-cy; L=f[box]
  d=np.sqrt(x*x+y*y)
  # 背光，地面倒影与扩散声波
  L+=col((.04+energy*.43)*g(d/95)+(.04+.48*energy)*g(x/64)*g((Y[box]-375)/7)+energy*.18*g(x/90)*g((Y[box]-375)/21),GOLD)
  if n>=b:L+=col(g((d-r-4-age*2.9)/.95)*np.exp(-age*.119)*.73,IVORY)
  sel=y<-r
  L+=col(sel*(.49*g(x/.82)+.09*g(x/2.2)),IVORY)
  cap=(abs(x)<8)&(y<-r+1)&(y>-r-9)
  L[cap]=col(.23+.51*g((x[cap]+3)/2)+.19*np.cos(2.3*x[cap])+.3*g((y[cap]+r+7)),IVORY)
  # 玻璃球，内壁反射和偏心弧光
  inside=d<r+2
  u=x[inside]/r; v=y[inside]/r; q=d[inside]/r
  glass=L[inside]*.37+col(.12+.2*g((q-.81)/.11)+energy*(.51*g(q/.87)+.43*g((q-.74)/.19)),GOLD)
  shine=.66*g((u+.68-.49*v*v)/.065)*g((v+.19)/.43)+.38*g((u-.78+.55*v*v)/.036)*g((v-.08)/.45)
  shine+=.91*g((v+.58+.38*u*u+.12*u)/.035)*g((u+.28)/.48)
  shine+=.53*g((v-.78+.53*u*u+.06*u)/.035)*g((u-.16)/.39)
  shine+=g((q-1)/.021)*(.64+.18*np.sin(u*5+v*4)+energy*.35)
  glass+=col(shine+energy*(.94*g(q/.39)+.31*g(q/.15)),IVORY)
  blend=np.clip(r+1.4-d[inside],0,1)[:,None]
  L[inside]=L[inside]*(1-blend)+glass*blend
 # 飘尘，末音从灯边绽开
 im=Image.fromarray(f.clip(0,255).astype('uint8'))
 dr=ImageDraw.Draw(im,'RGBA')
 for a,b,c,e in dust:
  px=a*960+3*np.sin(c*6+n*.04); py=(b*540-n*.18*e)%540
  dr.ellipse((px,py,px+c*1.6,py+c*1.6),fill=(253,194,117,int(98*c*(.65+.35*np.sin(e*12+n*.09)))))
 if 0<=n-BEATS[-1]<28:
  t=n-BEATS[-1]
  stars=Image.new('RGB',(960,540)); pen=ImageDraw.Draw(stars)
  for j,(a,b,c) in enumerate(particles):
   ang=np.pi*2*(j+a*.58)/STARS+.009*t
   radius=r+(51+45*b)*(1-np.exp(-t*.14))
   sx=cx+(r+.4*(radius-r))*np.cos(ang); sy=cy+radius*np.sin(ang)+.045*t*t
   scale=np.sin(np.pi*t/28)**.75
   w=(2+7*c)*scale*(.76+.24*np.cos(.48*t+a*8)); h=w*1.44
   if w<.65:continue
   pen.polygon([(sx,sy-h),(sx+w*.2,sy-h*.22),(sx+w,sy),(sx+w*.2,sy+h*.22),(sx,sy+h),(sx-w*.2,sy+h*.22),(sx-w,sy),(sx-w*.2,sy-h*.22)],fill=tuple((IVORY*scale).astype(int)))
  im=Image.fromarray(np.clip(np.asarray(im,dtype='f')+np.asarray(stars)+np.asarray(stars.filter(ImageFilter.GaussianBlur(3)))*2.5,0,255).astype('uint8'))
 pipe.stdin.write(im.tobytes())
pipe.stdin.close();assert pipe.wait()==0

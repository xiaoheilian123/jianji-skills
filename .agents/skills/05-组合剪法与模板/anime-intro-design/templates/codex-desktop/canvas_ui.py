"""Codex-style vector components. All dimensions in desktop UI points."""
from functools import lru_cache
from PIL import Image,ImageDraw,ImageFont,ImageFilter,ImageColor
from math import sin, cos, pi
from pathlib import Path
import sys
import numpy as np
import cv2 as cv
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from jianji_config import CONFIG
sys.path.pop(0)
cv.setNumThreads(5)
ink='#161719'; grey='#696B6E'; dim='#888B8D'; border='#E4E5E6'
violet='#8138D4'; blue='#2771CE'; black='#111213'
white='#FFFFFF'
@lru_cache(maxsize=250)
def face(px,bold=False,latin=False):
    font=('seguisb.ttf' if bold else 'segoeui.ttf') if latin else ('msyhbd.ttc' if bold else 'msyh.ttc')
    return ImageFont.truetype(str(CONFIG["tools"]["font_dir"] / font),px,index=0)
def mix(a,b,t):
    return tuple(round(x*(1-t)+y*t) for x,y in zip(ImageColor.getrgb(a) if isinstance(a,str) else a,ImageColor.getrgb(b) if isinstance(b,str) else b))
def sat(t):return max(0,min(t,1))
def e(f,a,b):
    t=sat((f-a)/(b-a))
    return t*t*t*(10+t*(6*t-15))
def ramp(f,a,b):
    t=sat((f-a)/(b-a))
    return 1-(1-t)**3
def quad(f,l):
    for (t,x,y),(t1,x1,y1) in zip(l,l[1:]):
        if f<=t1:
            a=e(f,t,t1)
            return x+(x1-x)*a,y+(y1-y)*a
    return l[-1][1:]
class Canvas:
    def xy(self,x,y):
        return (round(self.x+x*self.s),round(self.y+y*self.s))
    def box(self,x,y,w,h):
        return self.xy(x,y)+self.xy(x+w,y+h)
    def pt(self,a):return max(1,round(a*self.s))
    def rect(self,x,y,w,h,col,r=0,outline=None,lw=.9):
        if w<=0 or h<=0:return
        b=self.box(x,y,w,h)
        if b[0]>self.w or b[2]<0 or b[1]>self.h or b[3]<0:return
        if r:self.d.rounded_rectangle(b,self.pt(r),fill=col,outline=outline,width=self.pt(lw))
        else:self.d.rectangle(b,fill=col,outline=outline,width=self.pt(lw))
    def shadow(self,x,y,w,h,r=18,blur=10,op=.1,dy=2):
        a,b,c,d=self.box(x,y+dy,w,h)
        border=max(6,round(blur*self.s*3));s=min(self.s,1.4)/self.s
        l=max(0,a-border); t=max(0,b-border);right=min(self.w,c+border);bot=min(self.h,d+border)
        if l>=right or t>=bot:return
        im=Image.new('L',(max(1,round((right-l)*s)),max(1,round((bot-t)*s))),0)
        ImageDraw.Draw(im).rounded_rectangle(((a-l)*s,(b-t)*s,(c-l)*s,(d-t)*s),radius=r*s*self.s,fill=round(255*op))
        im=im.filter(ImageFilter.GaussianBlur(blur*s*self.s)).resize((right-l,bot-t),Image.Resampling.BILINEAR)
        self.im.paste((12,20,26),(l,t,right,bot),im)
    def dot(self,x,y,r,col=ink,st=None,lw=1.3):
        self.d.ellipse(self.box(x-r,y-r,2*r,2*r),fill=col,outline=st,width=self.pt(lw))
    def stroke(self,arr,c=ink,lw=1.6,cap=True):
        p=[self.xy(x,y) for x,y in arr]
        l=self.pt(lw)
        self.d.line(p,c,width=l,joint='curve')
        if cap and l>2:
            for x,y in [p[0],p[-1]]:
                k=(l-1)/2
                self.d.ellipse([round(x-k),round(y-k),round(x+k),round(y+k)],fill=c)
    def arc(self,x,y,r,start,end,c,lw=1.5):
        self.d.arc(self.box(x-r,y-r,2*r,2*r),start,end,fill=c,width=self.pt(lw))
    def poly(self,p,c):self.d.polygon([self.xy(x,y) for x,y in p],c)
    def img(self,im,x,y,w,h,r=0):
        l,t,b,d=self.box(x,y,w,h)
        if l>=self.w or b<=0 or t>=self.h or d<=0:return
        z=(b-l,d-t)
        if z!=im.size:
            im=Image.fromarray(cv.resize(np.asarray(im),z,interpolation=cv.INTER_AREA if im.width>z[0] else cv.INTER_CUBIC))
        if r>0:
            mask=Image.new('L',z,0)
            ImageDraw.Draw(mask).rounded_rectangle((0,0,z[0]-1,z[1]-1),self.pt(r),fill=255)
            self.im.paste(im,(l,t),mask)
        else:self.im.paste(im,(l,t))
    def veil(self,col,amount,box=None):
        if amount<=0:return
        if box is None:box=(0,0,self.w,self.h)
        ImageDraw.Draw(self.im,'RGBA').rectangle(box,(*ImageColor.getrgb(col),min(255,round(amount*255))))
    def icon(self,name,x,y,size=20,col=grey,lw=1.6):
        k=size/24
        def p(points):return [(x+k*(a-12),y+k*(b-12)) for a,b in points]
        def line(points):self.stroke(p(points),col,lw*k)
        def rec(a,b,w,h,r=2,fill=None):self.rect(*p([(a,b)])[0],w*k,h*k,fill,r*k,col,lw*k)
        def circle(a,b,r):self.dot(*p([(a,b)])[0],r*k,None,col,lw*k)
        if name=='folder':
            line([(2,9),(2,6),(3,4),(9,4),(12,7),(19,7),(21,8),(21,10)])
            line([(2,10),(21,10),(22,11),(20,19),(19,20),(4,20),(2,19),(2,10)])
        elif name=='local':
            rec(2,3.5,20,13,1.6,col);line([(12,16),(12,20)]);line([(8.5,20),(15.5,20)])
        elif name=='down':line([(6,9),(12,15),(18,9)])
        elif name=='right':line([(9,6),(15,12),(9,18)])
        elif name=='plus':
            line([(4,12),(20,12)]);line([(12,4),(12,20)])
        elif name=='close':
            line([(7,7),(17,17)]);line([(7,17),(17,7)])
        elif name=='mic':
            rec(8,2,8,13,4);self.arc(x,y,7*k,0,180,col,lw*k)
            line([(12,18),(12,22)]);line([(9,22),(15,22)])
        elif name=='up':
            line([(5,10.5),(12,3.5),(19,10.5)]);line([(12,4),(12,21)])
        elif name=='download':
            line([(12,2),(12,17)]);line([(6,11),(12,17),(18,11)]);line([(4,21),(20,21)])
        elif name=='music':
            line([(8,17.5),(8,6),(20,3),(20,15)]);line([(8,9),(20,6)])
            for a,b in [(5.5,18),(17.5,15.5)]:self.dot(*p([(a,b)])[0],3.35*k,col)
        elif name=='file':
            line([(6,2),(14,2),(20,8),(20,20),(18,22),(6,22),(4,20),(4,4),(6,2)])
            line([(13,2),(13,9),(19,9)])
        elif name=='bolt':line([(14,2),(5,14),(12,14),(10,22),(19,10),(12,10),(14,2)])
        elif name=='reset':
            self.arc(x,y+1.2*k,8*k,-83,185,col,lw*k)
            line([(14,1),(10,5),(14,9)])
        elif name=='search':
            circle(10.5,10.5,7.5);line([(16,16),(21,21)])
        elif name=='filter':
            line([(3,6),(21,6)]);line([(6,12),(18,12)]);line([(10,18),(14,18)])
        elif name=='new':
            line([(19,13),(19,18),(17,21),(5,21),(2,19),(2,7),(5,4),(11,4)])
            line([(8,15),(9,11),(18,2),(21,5),(12,14),(8,15)])
        elif name=='pin':
            line([(3,21),(9,15)]);line([(6,12),(12,18),(13,13),(19,9),(21,9),(15,3),(15,5),(11,11),(6,12)])
        elif name=='archive':
            rec(4,7,16,13);rec(3,3.5,18,4);line([(9,12),(15,12)])
        elif name=='code':
            line([(7,7),(2,12),(7,17)]);line([(17,7),(22,12),(17,17)]);line([(14,4),(10,20)])
        elif name=='terminal':
            rec(2,4,20,16);line([(6,9),(9,12),(6,15)]);line([(12,15),(16,15)])
        elif name=='check':line([(4,12),(10,18),(20,6)])
        elif name=='panel':
            rec(2,4,20,16,3);line([(9,4),(9,20)])
        else:raise ValueError(name)
    def cloud(self,x,y,size,col=ink,ticks=True):
        # Scalloped terminal mark, rebuilt as an outline without raster scaling.
        q=np.arange(251)*np.pi/125
        a=1+.059*np.cos(6*q+1.38)+.022*np.cos(3*q-1.15)
        pts=list(zip(x+size*.458*a*np.cos(q),y+size*.42*a*np.sin(q)))
        self.stroke(pts,col,size*.082)
        if ticks:
            self.stroke([(x+u*size,y+v*size) for u,v in [(-.17,-.10),(-.08,.00),(-.17,.10)]],col,size*.077)
            self.stroke([(x+.028*size,y+.103*size),(x+.169*size,y+.103*size)],col,size*.077)
    def cursor(self,x,y,size=27,alpha=1):
        k=size/30
        p=[(x+u*k,y+v*k) for u,v in [(0,0),(0,23),(5.8,17.7),(10.7,28.4),(15.4,26.3),(10.8,16.0),(18.7,16.0),(0,0)]]
        l,t=self.xy(x-6*k,y-5*k);r,b=self.xy(x+26*k,y+36*k)
        if l>self.w or t>self.h or r<0 or b<0:return
        z=Image.new('RGBA',(r-l,b-t))
        path=[(px-l,py-t) for px,py in (self.xy(*pt) for pt in p)]
        draw=ImageDraw.Draw(z);draw.polygon([(a,b+self.pt(1.9*k)) for a,b in path],(5,8,10,90))
        z=z.filter(ImageFilter.GaussianBlur(self.pt(1.45*k)));draw=ImageDraw.Draw(z)
        draw.line(path,'white',width=self.pt(3.5*k),joint='curve')
        draw.polygon(path,'#101113')
        if alpha<1:z.putalpha(z.getchannel('A').point(lambda v:round(v*alpha)))
        self.im.paste(z,(l,t),z)

def music(c,x,y,k=1,remove=True):
    w=122 if remove else 100
    c.rect(x,y,w*k,44*k,white,15*k,'#DEDFE1',1*k)
    c.icon('music',x+22*k,y+22*k,20*k,grey,1.9)
    c.txt(x+39*k,y+21.5*k,'bgm',18*k,'#27282B',True,en=True)
    if remove:c.icon('close',x+102*k,y+22*k,18*k,dim)
def drag(f):
    t=sat((f-36)/30)
    a=.22
    if t<a:return t*t/(2*a*(1-a))
    if t>1-a:return 1-(1-t)**2/(2*a*(1-a))
    return (t-a/2)/(1-a)
def high(f):
    return f<56
def picker(c,f):
    end_frame=86
    if not 15<=f<end_frame:return
    appear=ramp(f,15,23)*(1-e(f,end_frame-7,end_frame))
    x=270;y=493+12*(1-appear);w=245;h=104
    # Feedback follows the pointer during the drag, with the highlight engaging at the detent.
    area=c.box(x-26,y-28,w+58,h+55)
    if appear!=1:base=c.im.crop(area)
    u=drag(f);hi=e(f,50,64)
    c.shadow(x,y,w,h,17,4.2,.17,1)
    c.rect(x,y,w,h,white,17,'#ECEDEE')
    c.icon('bolt',x+19,y+22,16,dim);c.icon('reset',x+w-19,y+22,16,dim)
    c.txt(x+w/2,y+20,'High' if high(f) else 'Ultra',19,mix(black,violet,hi),True,'m',True)
    c.txt(x+w/2,y+43,'高推理强度' if high(f) else '使用额度消耗更快',13,'#606163',False,'m')
    hpos=x+25;end=hpos+195*(.595+u*.405)
    c.rect(x+12,y+66,w-24,25,'#EEEFF0',13)
    size=c.box(x+12,y+66,end-x-12,25)
    ww=size[2]-size[0]+1;hh=size[3]-size[1]+1
    pal=[(0,mix('#4179EA','#313FCD',hi)),(.46,mix('#4179EA','#8568FF',hi)),(.71,mix('#4179EA','#B358F5',hi)),(1,mix('#4179EA','#6645D5',hi))]
    a=np.array([np.interp(np.linspace(0,1,ww),[t for t,_ in pal],[rgb[j] for t,rgb in pal]) for j in range(3)],np.uint8).T
    tex=Image.fromarray(np.repeat(a[None],hh,axis=0))
    mask=Image.new('L',(ww,hh))
    ImageDraw.Draw(mask).rounded_rectangle((0,0,ww+hh,hh),hh//2,255)
    c.im.paste(tex,size[0:2],mask)
    if hi:
        tick=f-24
        for j in range(37):
            px=x+23+((j*151.82+(tick-40)*.4)%189)
            py=y+70+(j*57.21)%16.5
            val=hi*(1+sin((tick-36)*.22+j*3.67))*.48
            if px>end-4 or val<.06:continue
            r=(.3+(j%4)*.27)*val
            c.dot(px,py,r,'#FFEFFF')
            if j%5==0:
                c.stroke([(px-2*r,py),(px+2*r,py)],white,.6)
                c.stroke([(px,py-2*r),(px,py+2*r)],white,.6)
    c.shadow(end-13,y+66,26,26,13,2.8,.22,.2)
    c.dot(end,y+78.5,13.1,'#FDFDFD','#EAEBEB',.7)
    if f<66:c.dot(end,y+78.5,9.4,'#E6E7E9')
    if appear!=1:c.im.paste(Image.blend(base,c.im.crop(area),appear),area[:2])

def badge(c,x,y,w,h,alpha,stamp):
    if alpha<=0:return
    # Anti-aliased transparent controls float over the actual opening frame.
    l,t,r,b=c.box(x-w/2,y-h/2,w,h)
    mask=Image.new('L',(r-l,b-t),0)
    draw=ImageDraw.Draw(mask)
    draw.rounded_rectangle((0,0,r-l-1,b-t-1),c.pt(min(h/2,8)),fill=round(184*alpha))
    c.im.paste((8,13,24),(l,t,r,b),mask)
    c.txt(x,y,stamp,17,white,True,'m',True)

"""Time-continuous, depth-sorted falling petals. Composite small RGBA sprites only."""
import math
from random import Random
from PIL import Image, ImageDraw, ImageFilter
from effects import number


class Petals:
    def __init__(self, size, *, count=46, seed=27, wind=-.083, fall=.155, scale=1.,
                 color=(255,218,227)):
        self.w,self.h=size
        number(self.w,'width',2,16384,True)
        number(self.h,'height',2,16384,True)
        self.wind=number(wind,'wind',-2,2)
        self.fall=number(fall,'fall',.001,2)
        self.scale=number(scale,'scale',.05,6)
        if len(color)!=3:raise ValueError('RGB 需要三个颜色分量')
        self.color=tuple(number(c,'color',0,255,True) for c in color)
        rng=Random(seed)
        self.shapes=sorted((rng.random(),rng.random(),rng.random(),rng.uniform(0,math.tau),
                            rng.uniform(2.4,5.),rng.uniform(.78,1.14))
                           for _ in range(number(count,'count',1,1000,True)))

    def sprites(self, t, opacity=1.):
        """Yield (x, y, RGBA image), far to near. t in seconds. Clip at canvas edges."""
        number(t,'t',0,1.e7)
        number(opacity,'opacity',0,1)
        for d,x,y,phase,rate,stretch in self.shapes:
            z=.47+.87*d
            phi=phase+t*rate
            x+=self.wind*z*t+.015*math.sin(.67*phi)
            y+=self.fall*z*stretch*t+.012*math.sin(phi)
            cx,cy=[((v+.1)%1.2-.1)*n for v,n in [(x,self.w),(y,self.h)]]
            size=max(1.25,self.h*self.scale*(.0028+.009*d*d))
            if not (-2*size<cx<self.w+2*size and -2*size<cy<self.h+2*size):continue
            side=math.cos(phi)
            tilt=phase+.48*math.sin(.7*phi)+.45*t
            a,b=math.cos(tilt),math.sin(tilt)
            n=int(math.ceil(1.45*size))
            def point(u,v):
                v*=.105+.50*abs(side)
                return (2*(n+size*(a*u-b*v)),2*(n+size*(b*u+a*v)))
            img=Image.new('RGBA',(4*n,4*n))
            draw=ImageDraw.Draw(img)
            rgb=tuple(round(c*(.89+.11*side)) for c in self.color)
            alpha=round(240*(.56+.43*d)*opacity)
            # Rounded tip with a shallow notch. The fold changes sides on each half turn.
            draw.polygon([point(u,v) for u,v in [(-1,0),(-.59,-.72),(.05,-1),(.63,-.84),
                         (1,-.27),(.78,.02),(.97,.46),(.44,.96),(-.25,.83)]],(*rgb,alpha))
            draw.polygon([point(-.93,0),point(.48,-.75*side),point(.78,0)],
                         (255,246,237,alpha))
            if d>.89:img=img.filter(ImageFilter.GaussianBlur(.23*size))
            img=img.resize((2*n,2*n),Image.Resampling.LANCZOS)
            yield round(cx)-n,round(cy)-n,img

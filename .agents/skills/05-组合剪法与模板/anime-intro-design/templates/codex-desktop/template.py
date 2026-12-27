"""Codex desktop. All timing is expressed on the approved 48 Hz design clock."""
from fractions import Fraction
import copy
import re
from canvas_ui import (Canvas, Image, ImageDraw, ImageFilter, black, white, grey, dim, ink,
                       violet, face, mix, e, ramp, quad, sat, music, drag, picker, badge,
                       high, pi, sin, cos, np, cv, lru_cache)
from sound import write_sound

BOX_W, PAD = 844, 27

def interp(a,b,t):
    return a+(b-a)*t

def clean(text):
    if not isinstance(text,str) or not text.strip():
        raise ValueError("请填写非空的显示文字")
    if re.search(r'[@＠]|[A-Za-z]:[\\/]|[/\\]|(?:https?:|www\.)|[\x00-\x08]|抖音号',text):
        raise ValueError('显示文字中有账号、路径或网址，请替换成公开文案')
    return ' '.join(text.split())

def width(text, size, bold=False, latin=False):
    return face(round(size*8),bold,latin).getlength(text)/8

def fit_size(text, maximum, minimum, room, bold=False):
    for size in range(maximum,minimum-1,-1):
        if width(text,size,bold)<=room:
            return size
    raise ValueError(f'显示文字太长，请精简到 {room//minimum} 个汉字左右')

def wrap_prompt(text):
    # Use actual 8x glyph advances. Bind English words and Chinese punctuation.
    tokens=[]
    for item in re.findall(r"[a-zA-Z0-9]+|.",text):
        if tokens and (item in ' ，。、！？：；）》」”' or tokens[-1][-1] in '（《「“'):
            tokens[-1]+=item
        else:
            tokens.append(item)
    for size in range(27,18,-1):
        rows=['']
        for token in tokens:
            if width(rows[-1]+token,size)>BOX_W-2*PAD-3:
                rows.append('')
            rows[-1]+=token
        if len(rows)<=3 and all(line and width(line,size)<=BOX_W-2*PAD-3 for line in rows):
            return rows,size
    raise ValueError('指令放不下，请合并成一条简短指令，避免过长的英文单词')

def cover(path, ratio, anchor, thumb=False):
    if not isinstance(anchor,list) or len(anchor)!=2 or not all(type(a) in (int,float) and 0<=a<=1 for a in anchor):
        raise ValueError("取景位置应为 [横向比例, 纵向比例]，分量在 0 到 1 之间")
    with Image.open(path) as image:
        w,h=image.size
        dw,dh=min(w,round(h*ratio)),min(h,round(w/ratio))
        x,y=round((w-dw)*anchor[0]),round((h-dh)*anchor[1])
        im=image.crop((x,y,x+dw,y+dh)).convert('RGB')
        if thumb:
            im=im.resize((1152,648),Image.Resampling.LANCZOS)
        return im,[x,y,x+dw,y+dh]

@lru_cache(maxsize=212)
def lettering(t,size,b,en):
    font=face(size,b,en)
    pad=size//3
    edge=font.getlength(t)
    img=Image.new('L',(round(edge)+pad*2,2*size))
    ImageDraw.Draw(img).text((pad,size),t,255,font=font,anchor='ls')
    return img,edge,pad
class Screen(Canvas):
    def __init__(self,w,h,x,y,span):
        self.w=w;self.h=h
        self.s=w/span;self.x=w*.5-x*self.s;self.y=self.h*.5-y*self.s
        self.im=Image.new('RGB',(self.w,self.h),white)
        self.d=ImageDraw.Draw(self.im)
    def local(self,x,y,s=1):
        part=copy.copy(self)
        part.x+=x*self.s;part.y+=y*self.s;part.s*=s
        return part
    def txt(self,x,y,t,size=18,c=ink,b=False,a='l',en=False):
        if not t:return 0
        # Keep Chinese glyphs stable through changes in scale. Snap only the mask edges.
        src,advance,pad=lettering(t,round(size*8),b,en)
        width=advance/8
        if y*self.s+self.y<-2*size*self.s or y*self.s+self.y>self.h+2*size*self.s:return width
        left=x-pad/8-width*{'l':0,'r':1,'m':.5}[a]
        top=y+size*(.35 if en else .346)-src.height/16
        l,t,r,bt=self.box(left,top,src.width/8,src.height/8)
        if r>0 and l<self.w:
            mask=cv.resize(np.asarray(src),(r-l,bt-t),interpolation=cv.INTER_AREA if self.s<8 else cv.INTER_CUBIC)
            self.im.paste(c,(l,t,r,bt),Image.fromarray(mask))
        return width


class Scene:
    def __init__(self,cfg,info,media,size):
        allowed={'work','title','conversation','model','prompt','reply','clips','shots','techniques',
                 'thumb_frames','thumb_anchors','poster_anchor'}
        if cfg.keys()-allowed:
            raise ValueError(f'未知模板字段 {sorted(cfg.keys()-allowed)}')
        self.w,self.h=size
        self.ratio=self.w/self.h
        self.tall=sat((16/9-self.ratio)/.93)
        self.wide=max(1,self.ratio/(16/9))
        self.info=info
        work=clean(cfg.get('work'))
        self.title=clean(cfg.get('title',work))
        self.conversation=clean(cfg.get('conversation',f'用这个bgm剪《{work}》'))
        self.side_size=15.1 if width(self.conversation,15.1)<=240 else fit_size(self.conversation,15,13,240)
        self.heading_size=fit_size(self.title,23,16,445,True)
        self.model=clean(cfg.get('model','GPT-6.3 Astra'))
        if not self.model.isascii() or width(self.model,19,True,True)>166:
            raise ValueError("请使用短英文模型显示名")
        self.reply=clean(cfg.get('reply','按音乐节奏编排镜头，检查转场和画面衔接。'))
        self.reply_size=fit_size(self.reply,25,19,926)
        raw=cfg.get('prompt',f'用这个 bgm 剪《{work}》。开头要抓人，画面要连贯，节奏要贴合音乐。开干！')
        self.text=''.join(map(clean,raw)) if isinstance(raw,list) else clean(raw)
        if len(self.text)<4:
            raise ValueError('指令至少需要四个字以对应四组键声')
        self.lines,self.type_size=wrap_prompt(self.text)
        self.bubble_size=round(self.type_size*8/9)
        self.bubble_w=max(360,2*PAD+10+max(width(line,self.bubble_size) for line in self.lines))
        self.bubble_w=min(BOX_W,max(self.bubble_w,756 if len(self.lines)==3 else 0))
        self.less=3-len(self.lines)
        for key in ('clips','shots','techniques'):
            if key in cfg and (type(cfg[key])!=int or cfg[key]<=0):
                raise ValueError(f'{key} 必须是已核实的正整数。未知时省略此字段')
        self.assets=f"已选取  {cfg['clips']} 段素材" if 'clips' in cfg else '已选取素材'
        self.cuts=f"已编排  {cfg['shots']} 个镜头" if 'shots' in cfg else '已编排镜头'
        if 'techniques' in cfg:
            self.cuts+=f" · {cfg['techniques']} 种剪法"
        if max(width(v,21) for v in (self.assets,self.cuts))>846:
            raise ValueError('请核对统计数字')
        secs=round(info['duration'])
        self.stamp=f'{secs//60:02d}:{secs%60:02d}'
        self.details=f"{float(Fraction(info['fps'])):.5g} fps · {info['duration']:.5g} 秒"
        self.poster,crop=cover(media['first'],self.ratio,cfg.get('poster_anchor',[.5,.5]))
        anchors=cfg.get('thumb_anchors',[[.5,.5]]*4)
        if not isinstance(anchors,list) or len(anchors)!=4:
            raise ValueError("需要四个缩图取景位置")
        self.thumbs,boxes=zip(*(cover(path,16/9,a,True) for path,a in zip(media['thumbs'],anchors,strict=True)))
        self.key_span=max(36,round(124*len(self.text)/76))
        self.shift=self.key_span-124
        self.seconds=Fraction(444+self.shift,48)
        # Four phrases share their onset and hold times with the sound cue.
        ends=[round(len(self.text)*n/76) for n in (0,26,45,59,76)]
        self.groups=[(a,b,ends[i+1]-ends[i]) for i,(a,b) in enumerate([(102,135),(140,174),(179,200),(205,226)])]
        self.breaks=[next(f for f in range(102,227) if self.typing(f)>sum(map(len,self.lines[:i])))
                     for i in range(1,len(self.lines))]
        self.plan=dict(simulated=True,version=2,sidebar={'剪辑':[self.conversation]},model=self.model,
                       attachment='bgm',text=self.text,rows=self.lines,reply=self.reply,
                       statistics=[self.assets,self.cuts],poster_crop=crop,thumb_crops=boxes,
                       seconds={key:self.actual(t) for key,t in [
                           ('model',39),('grip',60),('release',90),('input',120),('first_key',126),
                           ('last_key',250),('send',266),('play',396),('full',429)]},
                       breaks=[self.actual(t+24) for t in self.breaks],
                       thumbnails=[self.actual(f) for f in (306,318,330,342)])
        self.sw=round(self.w*4/3)
        self.sh=round(self.h*4/3)
        self.wall=self.wallpaper() if self.tall or self.wide>1 else None
        self.review_times=[self.actual(t) for t in (10,89,251,348,385,443)]

    def actual(self,t):
        return (t+self.shift*sat((t-126)/124))/48

    def write_audio(self,path,samples):
        return write_sound(path,self.key_span,samples)

    def typing(self,f):
        return sum(min(n,1+int((n-1)*sat((f-a)/(b-a)))) for a,b,n in self.groups if f>=a)

    def wallpaper(self):
        # The desktop stays landscape inside the frame. Extend the theatre around it
        # with a quiet gradient, without blurring a duplicate of the film or UI.
        xx,yy=np.meshgrid(np.linspace(0,1,96),np.linspace(0,1,128))
        a=np.array([233,240,250])+yy[...,None]*np.array([-13,-12,-5])
        a=a+np.exp(-((xx-.15)**2+(yy-.94)**2)/.35)[...,None]*np.array([23,3,-13])
        a=a+np.exp(-((xx-.89)**2+(yy-.13)**2)/.27)[...,None]*np.array([-28,-5,5])
        return Image.fromarray(a.astype('uint8')).resize((self.sw,self.sh),Image.Resampling.BICUBIC)

    def window(self,c,x,y,w,h):
        if self.wall is None:
            return c.im
        box=c.box(x,y,w,h)
        if box[0]<-60 and box[1]<-60 and box[2]>self.sw+60 and box[3]>self.sh+60:
            return c.im
        # Keep the edges of the 16:9 workspace visible in tall compositions.
        mask=Image.new('L',c.im.size,0)
        ImageDraw.Draw(mask).rounded_rectangle(box,c.pt(20*self.tall),255)
        plate=self.wall.copy()
        quarter=mask.resize((max(1,c.w//5),max(1,c.h//5)),Image.Resampling.BOX)
        shade=quarter.filter(ImageFilter.GaussianBlur(6)).point(lambda v:v*0.18)
        plate.paste((40,55,85),(0,0,c.w,c.h),shade.resize(c.im.size,Image.Resampling.BILINEAR))
        plate.paste(c.im,(0,0),mask)
        return plate

    def desktop(self,c):
        # Draw only the project and thread on screen. No other workspace data.
        side=c.local(0,0,.98)
        col='#444549'
        side.rect(0,0,310,830,'#F9F9F9')
        side.txt(21,36,'Codex',26,'#414246',True,en=True)
        side.icon('down',103,38,18,dim)
        side.icon('filter',252,37,21,grey)
        side.icon('search',287,37,19,grey)
        side.icon('new',29,99,19,col)
        side.txt(53,99,'新聊天',17,col)
        side.txt(20,165,'项目',17,dim)
        side.icon('down',70,166,15,dim)
        side.icon('folder',29,210,18,col,1.4)
        side.txt(52,210,'剪辑',16.4,col)
        side.rect(10,232,290,38,'#ECECEC',12)
        side.txt(50,251,self.conversation,self.side_size,'#292A2D')
        c.rect(303,0,1139,820,white)
        c.rect(303,0,1,811,'#EDEDEF')
        c.rect(304,0,1136,51,'#FAFAFA')
        c.rect(304,40,1136,26,white,12)
        inset=23*self.tall
        c.icon('panel',328+inset,21,19,'#55575A')
        for j in range(2):
            left=362+inset+j*32;k=1-2*j
            col='#707275' if j==0 else '#C8C9CA'
            c.stroke([(left+7*k,21),(left-6*k,21)],col,1.4)
            c.stroke([(left-k,16),(left-6*k,21),(left-k,26)],col,1.4)
        c.stroke([(1317-inset,21),(1330-inset,21)],grey,1.25)
        c.rect(1363-inset,15.5,11,11,None,1,grey,1.2)
        c.icon('close',1414-inset,21,25,'#58595A',1.4)
        dx=c.txt(325+inset,68,self.conversation,16,'#393A3D',True)
        c.icon('down',337+inset+dx,68,15,dim)
        c.icon('folder',1374-inset,68,19,'#65666A')
        for i in range(3):c.dot(1406-inset+5.5*i,68,1.38,'#65666A')

    def camera(self,f):
        z=e(f,15,34)
        r=e(f,77,100)
        cx=interp(interp(720,1092+14*self.tall,z),872,r)
        cy=interp(interp(405,553,z),445,r)
        first=1440+90*self.tall
        popup=444-72*self.tall
        span=first*(popup/first)**z*(1088/popup)**r
        return Screen(self.sw,self.sh,cx,cy,span*self.wide)

    def pointer(self,c,f):
        if f<15:
            t=e(f,-23,15)
            x=791+315*t;y=498+122*t-19*sin(pi*t)
        elif f<67:
            t=e(f,16,29)
            x=1106+t*(972+.595*195-1106)+195*.405*drag(f)
            y=620+(563.5-620)*t
        elif f<78:
            t=e(f,66,78)
            x=1167+47*t;y=563.5+30*t
        elif f<102:
            t=e(f,78,96)
            x=1214-670*t;y=593.5-32*t+30*sin(pi*t)
        else:
            x,y=quad(f,[(102,544,562),(125,642,691),(193,700,691),(211,919,695),(239,1250,620)])
        if 94<=f<102:
            c.stroke([(x,y-12),(x,y+12)],black,1.6)
            for d in [-12,12]:c.stroke([(x-4,y+d),(x+4,y+d)],black,1.6)
        else:
            k=1-.17*max(1-sat(abs(f-t)/3) for t in [15,36,66,96,242])
            c.cursor(x,y,23*k,1-e(f,109,125)+e(f,191,205))

    def bar(self,c,f):
        c.icon('plus',487,620,26,'#313235')
        if 8<=f<78:c.rect(942,600,206,40,'#F2F2F3',21)
        is_high=high(f)
        c.txt(1078,619,self.model,19,ink,True,'r',True)
        c.txt(1085,619,'High' if is_high else 'Ultra',19,grey if is_high else violet,False,'l',True)
        c.icon('mic',1178,620,22,'#343638')
        c.dot(1250,620,24-3.7*e(f,239,242),black)
        c.icon('up',1250,620,25,white,1.9)
        picker(c.local(677,-8),f)
    def home(self,f):
        c=self.camera(f)
        if f<34 or self.wall is not None:self.desktop(c)
        shade=e(f,15,26)*(1-e(f,88,100)) if self.tall else 0
        c.cloud(872,230,57,mix(black,white,shade))
        c.txt(872,302,'我们来构建些什么？',35,mix(black,white,shade),True,'m')
        n=self.typing(f)
        y=464-39*sum(e(f,j-2,j+2) for j in self.breaks)
        c.shadow(450,y-42,BOX_W,702-y,24,15,.064,3)
        c.rect(450,y-42,BOX_W,92,'#F2F3F3',23)
        c.icon('folder',477,y-21,19,grey)
        c.txt(495,y-22,'剪辑',16,'#38393B')
        c.icon('down',541,y-21,15,dim)
        c.icon('local',578,y-21,16,grey)
        c.txt(596,y-22,'本地',16,'#46474A')
        c.icon('down',642,y-21,15,dim)
        c.rect(450,y,BOX_W,660-y,white,24,'#E0E1E2',1.08)
        if f>242:
            self.bar(c,242)
            self.pointer(c,242)
            return self.window(c,0,0,1440,810)
        music(c,475,y+21)
        if not n and f<96:c.txt(477,y+99,'让 Codex 开始工作',23,dim)
        for j,line in enumerate(self.lines):
            row=y+99+39*j
            length=c.txt(450+PAD,row,line[:n],self.type_size,'#141516')
            if n<=len(line):
                if 96<=f<242:c.rect(451+PAD+length,row-15,1.8,31,'#347CF3',.8)
                break
            n-=len(line)
        self.bar(c,f)
        self.pointer(c,f)
        return self.window(c,0,0,1440,810)
    def request(self,c,f):
        # Move the same rows up and right into the message bubble.
        t=e(f,242,260)
        width=interp(BOX_W,self.bubble_w,t);height=interp(274-39*self.less,141-36*self.less,t)
        x=interp(966,1002,t)-width;y=interp(247+39*self.less,67+36*self.less,t)
        c.rect(x,y,width,height,mix(white,'#E6F2FE',t),24,mix('#E0E1E2','#E6F2FE',t),1.08)
        u=e(f,242,258)
        music(c,interp(147,902,u),interp(268+39*self.less,12+36*self.less,t)-13*sin(t*pi),1,f<254)
        for j,line in enumerate(self.lines):
            c.txt(x+PAD,y+99-65*t+(39-3*t)*j,line,interp(self.type_size,self.bubble_size,t),mix('#141516','#18385B',t))

    def draw_reply(self,c,f):
        s=self.reply
        n=round(len(s)*ramp(f,259,284))
        c.txt(80,248,s[:n],self.reply_size,ink)
        total=self.info['frames']
        if total:
            qty=round(total*sat((f-276)/44))
            state=f'已渲染  {total} 帧，已合成视频' if f>=320 else f'正在渲染  {qty} / {total} 帧'
        else:
            state='已合成视频' if f>=320 else '正在渲染'
        rows=[('file',self.assets),('code',self.cuts),('terminal',state)]
        for j,(ico,txt) in enumerate(rows):
            a=ramp(f,265+6*j,274+6*j)
            if not a:continue
            y=300+45*j+12*(1-a);col=mix(white,'#696A6D',a)
            c.icon(ico,91,y,22,col)
            dx=c.txt(119,y,txt,21,col)
            c.icon('right',133+dx,y,17,mix(white,dim,a))
        for i in range(4):
            a=ramp(f,281+i*12,290+i*12)
            if not a:continue
            width=220*(.91+.09*a)
            x=80+236*i+(220-width)/2;y=434+20*(1-a)
            c.img(self.thumbs[i],x,y,width,width*9/16,11)
            if a<1:c.veil(white,1-a,c.box(x,y,width,width*9/16))

    def exported(self,c,f,push):
        x=212;y=678;w=664;h=w/self.ratio
        c.txt(x,621,'已完成',17,grey)
        c.icon('right',x+69,621,15,grey)
        c.rect(x+90,621,w-90,1,'#E0E0E0')
        c.txt(x-9,649,f'《{self.title}》已导出。',self.heading_size,black,True)
        c.txt(x+w,650,self.details,18,grey,False,'r')
        c.txt(x,y+h+32,self.title+'.mp4',20,ink,True)
        c.icon('download',x+w-15,y+h+32,23,'#555657',1.55)
        if push:c.veil('#090D18',.72*push)
        c.img(self.poster,x,y,w,h,14*(1-push))
        if f<384:
            cx=x+w/2;cy=y+h/2
            p=e(f,373,384)
            if p:
                b=c.box(x,y,w,h);base=c.im.crop(b)
            badge(c,x+w-51,y+h-30,74,32,1,self.stamp)
            r=39*(1+.09*e(f,353,364)-.14*e(f,368,372))
            l,t,rgt,bt=c.box(cx-r-2,cy-r-2,2*r+4,2*r+4)
            mask=Image.new('L',(rgt-l,bt-t))
            gap=c.pt(2)
            ImageDraw.Draw(mask).ellipse((gap,gap,rgt-l-gap,bt-t-gap),round(151+30*e(f,351,364)))
            c.im.paste((5,9,16),(l,t,rgt,bt),mask)
            c.poly([(cx-9,cy-16),(cx-9,cy+16),(cx+16,cy)],white)
            if p:c.im.paste(Image.blend(c.im.crop(b),base,p),b[:2])
            if 337<=f<383:
                u=e(f,339,368)
                c.cursor(cx+355-357*u,cy+168-169*u-35*sin(u*pi),26-4*e(f,368,372),e(f,337,346)*(1-e(f,373,383)))

    def thread(self,f):
        pan=.5-.5*cos(pi*sat((f-327)/23))
        push=e(f,377,405)
        span=interp(interp(1088,980,pan)*self.wide,664,push)
        middle=678+332/self.ratio
        c=Screen(self.sw,self.sh,544,interp(306,middle,pan),span)
        if f<251:
            c.im=Image.blend(self.home(243),c.im,e(f,242,251))
            c.d=ImageDraw.Draw(c.im)
        # Progressively uncover the taller card, keeping its true aspect ratio.
        if f<350 or (self.tall and f<377):
            self.request(c,f)
            if f>=259:self.draw_reply(c,f)
        if f>327:self.exported(c,f,push)
        top=interp(interp(-139,-96,e(f,242,260)),middle-max(810,664/self.ratio+195)/2,pan)
        bottom=interp(interp(671,606,e(f,242,260)),middle+max(810,664/self.ratio+195)/2,pan)
        return self.window(c,-328,top,1440,bottom-top)

    def render(self,seconds):
        # Map output timestamps to the original design clock. Only typing changes length.
        tick=seconds*48
        f=tick-self.shift*sat((tick-126)/self.key_span)-24
        f=round(f,6)
        if f>=405:
            return np.asarray(self.poster.resize((self.w,self.h),Image.Resampling.LANCZOS))
        raw=self.home(f) if f<=242 else self.thread(f)
        a=cv.resize(np.asarray(raw),(self.w,self.h),interpolation=cv.INTER_AREA)
        if 327<f<350:
            radius=round(5*(self.w/3840)*sin(pi*(f-327)/23))
            if radius:
                a=cv.GaussianBlur(a,(1,2*radius+1),0,sigmaY=radius*.54)
        elif 15<f<34 or 77<f<100 or 242<f<260:
            if f<242:
                pre=self.camera(f-.03)
                post=self.camera(f+.03)
                z=post.s/pre.s
                dx=(post.x-z*pre.x)*self.w/self.sw
                dy=(post.y-z*pre.y)*self.h/self.sh
            else:
                speed=sin(pi*(f-242)/18)**2
                z=1
                dx=.06*(self.w/1088)*(1002-self.bubble_w-122)*speed/10
                dy=-.06*(self.w/1088)*245*speed/10
            for k,t in [(-1,.19),(1,.16),(-.5,.18),(.5,.15)]:
                mat=np.float32([[1+(z-1)*k,0,dx*k],[0,1+(z-1)*k,dy*k]])
                a=cv.addWeighted(a,1-t,cv.warpAffine(a,mat,(self.w,self.h),borderMode=cv.BORDER_REPLICATE),t,0)
        strength=.06*e(f,16,32)*(1-e(f,364,382))
        if strength:
            m=round(self.h*.135)
            value=1.-strength*np.square(np.linspace(1.,0.,m,dtype=np.float32))
            fade=np.broadcast_to(value[:,None,None],(m,self.w,3)).copy()
            cv.multiply(a[:m],fade,dst=a[:m],dtype=cv.CV_8U)
            cv.multiply(a[-m:],fade[::-1].copy(),dst=a[-m:],dtype=cv.CV_8U)
        return a

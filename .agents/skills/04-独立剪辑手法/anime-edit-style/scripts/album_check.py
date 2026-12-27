"""Deterministic, synthetic frame checks for the album techniques. No media export."""
import argparse
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path[:0] = [str(skill_dir(name) / "scripts") for name in (
    "anime-parallax-scene", "anime-visual-effects", "anime-storyboard-edit",
    "anime-beat-motion", "anime-lyric-design", "anime-motion-design")]
from album_fx import CloudWipe, Drift, EdgeDrops, ShapeDust, rainbow
from album_type import FanLabels, StickerPath, bind, paper
from center_stack import CenterStack
from light_close import Starburst
from motion import Motion
from photo_inset import PhotoInset
from photo_scene import Camera, Photo, bend_wall, camera_at, project_photos, spiral_photos

SIZE = W, H = 480, 320
DARK = "#11243a"


def over(base, *layers):
    result = base.convert("RGBA")
    for layer in layers:
        result.alpha_composite(layer)
    return result.convert("RGB")


def scenes(font):
    # Use contrasting, asymmetric test patterns to expose reflections and edge leaks.
    night = Image.new("RGB", SIZE, DARK)
    page = Image.new("RGB", SIZE, "#fbf1dc")
    for y in range(12, H, 22):
        ImageDraw.Draw(page).line((0,y,W,y), "#c9d5dc")
    photos = []
    palettes = [("#ffa178","#cf5e44"), ("#9adde0","#286a86"),
                ("#b6b7ef","#585087"), ("#ffce72","#dc7044")]
    for j, (sky, hill) in enumerate(palettes):
        pic = Image.new("RGB", SIZE, sky)
        d = ImageDraw.Draw(pic)
        cx = 100 + 90*j
        d.ellipse((cx-50, 42, cx+50, 142), "#fff5bd")
        d.polygon([(0,190),(146,90+22*j),(W,222),(W,H),(0,H)], hill)
        d.polygon([(0,248),(355,172-16*j),(W,222),(W,H),(0,H)], DARK)
        photos.append(pic)

    small = [p.resize((220,146),Image.Resampling.LANCZOS) for p in photos]
    prints = [paper("photo", name, font, 20, photo=im)
              for im, name in zip(small, ("日出", "海风", "山谷", "晚霞"))]
    cards = [Photo(im, (1.14*j-1.71, .13*(-1)**j, 3+.11*j), 1.04, (-1)**j*7)
             for j,im in enumerate(prints)]
    stops = [(0, (-1.46,0,.91), (0,0,3)), (10,(-.5,0,1.22),(0,0,-4)),
             (20,(.48,0,1.36),(0,0,4)), (30,(1.51,0,.86),(0,0,-3))]

    def hanging(i):
        cam, n = camera_at(stops, SIZE, 30, i, focal=405)
        return over(night, project_photos(cam,n,cards,rope=True,border=0))

    noise = np.random.default_rng(9).integers(0, 220, (16,24), dtype=np.uint8)
    cloud = ImageOps.colorize(Image.fromarray(noise).resize(SIZE,Image.Resampling.BICUBIC),
                              "#96aac7", "white")
    wipe = CloudWipe(cloud, 17)
    arc = rainbow(SIZE, center=(.48,1.25), radius=1.14, width=.15)
    def flying(i):
        cam,n = camera_at(stops, SIZE, 30, max(0,i-8), focal=340)
        sky = over(cloud, arc, project_photos(cam,n,cards,border=0))
        return wipe.render(hanging(30), sky, i) if i <= 16 else sky

    wall = Image.new("RGB", SIZE, "white")
    for j,pic in enumerate((small[0],ImageOps.mirror(small[0]),small[1],small[2])):
        wall.paste(pic, (10+240*(j%2),7+160*(j//2)))
    cam = Camera(dict(start=[0,0,0], focal=372), SIZE, 30, 30)
    light = Starburst(dict(peak=5,pairs=0,color="#47c4ff",radius=.6), SIZE,30,10)
    glyph = Image.new("L", SIZE)
    ImageDraw.Draw(glyph).text((240,160), "爱", font=ImageFont.truetype(font,72),
                               anchor="mm", fill=255)
    dust = ShapeDust(glyph,18,count=1650,seed=2,color="#ff5138")
    def spiral(i):
        if i < 9:
            return over(night, bend_wall(wall,.78*i/8), light.render(i/30))
        if i < 12:
            return Image.new("RGB",SIZE,"#fffdf7")
        orbit = spiral_photos([wall]+small*2, (i-12)/17, radius=1.48)
        return over(night,project_photos(cam,i,orbit,trace=True),dust.render(i-12))

    # Split foreground and title layers so that only the labels lose focus.
    plane = Image.new("RGBA", SIZE)
    d = ImageDraw.Draw(plane)
    d.polygon([(140,123),(349,88),(213,237),(211,165)],"#fff4ce")
    d.polygon([(211,165),(349,88),(188,197)],"#eb694d")
    d.polygon([(188,197),(211,165),(213,237)],"#a7352a")
    labels = FanLabels(SIZE, font, ["清晨","午后","黄昏","海风","暮色","星空"],
                       [0,2,4,8,10,12], pixels=18, travel=5, defocus=(18,26))
    def fan(i):
        return over(night,labels.render(i),plane)

    a = PhotoInset(SIZE,10,center=(.31,.35),scale=.47,angle=-11,foot=.08)
    b = PhotoInset(SIZE,10,center=(.66,.46),scale=.59,angle=7,tilt=-13)
    first = a.bind(fan, lambda j: photos[1], at=26)
    second = b.bind(first, lambda j: page, at=38)
    entry = Motion(dict(easing="ease_out",keyframes=[
        dict(time=0,x=-.84,y=.26,scale=1.45),dict(time=8,x=-.22,y=.14,scale=.97)]),8)
    def nested(i):
        return over(second(26+i), entry.apply(plane,max(0,i-20)))

    route = StickerPath(SIZE,[(.12,.40),(.30,.36),(.54,.57),(.83,.71)],
                        plane.crop(plane.getbbox()).resize((55,39)))
    tag = paper("tag","沿途",font,23)
    bubble = paper("bubble","出发吧",font,22)
    move = Motion(dict(perspective=.56,keyframes=[
        dict(time=0,x=-.30,y=.25,rotation=-12,rotation_y=28),
        dict(time=25,x=.04,y=.26,rotation=8,rotation_y=-15)]),25)
    def path(i):
        base = page.copy()
        base.paste(prints[2],(233,12))
        base.paste(bubble,(50,20),bubble)
        return over(base, bind(SIZE,tag,move,i), route.render(i/25))

    stack = CenterStack([0,3,5,8,11,13,16,19,24],travel=3,blur=.18)
    drift = Drift(SIZE,30,count=125,seed=7)
    protection = Image.new("L", SIZE)
    ImageDraw.Draw(protection).rectangle((275,0,W,H),255)
    drops = EdgeDrops(plane,30,protect=protection,seed=5,reach=.14,radius=.021,cycles=1)
    def close(i):
        return over(night, drift.render(i), drops.render(i))

    def burst(i):
        if i >= 24:
            j = i-24
            return over(Image.blend(night,close(j),min(1,j/12)), dust.render(j))
        frame = stack.render(page, lambda k: photos[k%4], i)
        ImageDraw.Draw(frame).text((240,267),"山 海 之 间",font=ImageFont.truetype(font,22),
                                   anchor="mm",fill="white",stroke_width=1,stroke_fill=DARK)
        return frame

    return [
        ("绳夹挂照与题字随镜头移动", hanging, (0,10,20,30)),
        ("旋云遮住接点，彩虹下继续巡游", flying, (0,8,16,30)),
        ("镜像接边、弧形照片墙、三帧闪白与螺旋收束", spiral, (5,10,12,29)),
        ("标签分两侧展开，只让文字失焦", fan, (4,11,18,26)),
        ("前一幕连续缩入两层相片，主体回到前景", nested, (0,10,21,28)),
        ("气泡、透视吊牌与沿虚线转向的贴纸", path, (0,9,17,25)),
        ("中心套图、独立字轨与字形粒子", burst, (0,7,13,24)),
        ("字形散开后，轮廓液滴与环境飘粒继续运动", burst, (26,31,36,41)),
    ]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("font", help="本地中文字体文件")
    parser.add_argument("output", type=Path, help="新建的输出目录")
    args = parser.parse_args()
    rows = scenes(args.font)
    header = ImageFont.truetype(args.font,27)
    label = ImageFont.truetype(args.font,20)
    args.output.mkdir()
    for j, title in enumerate(("照片与空间","图文与节奏")):
        sheet = Image.new("RGB", (2020,1824), "#0f1a2a")
        draw = ImageDraw.Draw(sheet)
        draw.text((32,22), f"动态相册   /   {title}      ·      合成测试     480 × 320     30 fps     各行独立计帧",
                  font=header,fill="#8bdfd4")
        for row,(name,render,select) in enumerate(rows[4*j:4*j+4]):
            top = 80+432*row
            draw.text((32,top),name,font=header,fill="#ffce85")
            for i in range(select[-1]+1):
                frame = render(i)
                if frame.size != SIZE or frame.mode != "RGB":
                    raise ValueError(f"{name} 第 {i} 帧画幅或模式错误")
                if i in select:
                    x = 32+492*select.index(i)
                    sheet.paste(frame,(x,top+46))
                    draw.text((x,top+375),f"F{i:02d}    {i/30:.3f} s",font=label,fill="#c7d4e8")
            print(name,select[-1]+1)
        sheet.save(args.output/(title+".jpg"),quality=92,subsampling=0)


if __name__ == "__main__":
    main()

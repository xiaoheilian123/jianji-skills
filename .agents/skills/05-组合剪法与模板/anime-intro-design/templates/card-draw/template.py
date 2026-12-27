"""A fan of celestial cards leading into a locked first frame."""
import math
from fractions import Fraction
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

GOLD = '#f4ce89'
CREAM = '#fff3c7'
JADE = '#79e3d7'


def ease(t):
    t = min(1., max(0., t))
    return t*t*(3-2*t)


def polar(x, y, r, angle):
    return x + r*math.sin(angle), y - r*math.cos(angle)


def star(draw, x, y, r, fill):
    draw.polygon([polar(x, y, r*(.26 if i % 2 else 1), i*math.pi/4)
                  for i in range(8)], fill=fill)


def card_back():
    # Work on a large, fixed copperplate. Resize once per scene before spinning.
    img = Image.new('RGBA', (360, 640))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, 357, 637), 24, '#071827', GOLD, 6)
    d.rounded_rectangle((16, 16, 343, 623), 15, '#0a3041', CREAM, 2)
    d.polygon([(26, 24), (332, 24), (26, 615)], fill='#0d3b4b')
    for x, sx in [(28, 1), (332, -1)]:
        for y, sy in [(28, 1), (612, -1)]:
            d.line([(x, y+sy*164), (x, y+sy*76), (x+sx*76, y), (x+sx*118, y)], GOLD, 4)
            d.line([(x, y+sy*190), (x+sx*110, y)], GOLD, 2)
            star(d, x+sx*22, y+sy*22, 20, CREAM)
    for sign in [-1, 1]:
        d.line([(28, 320), (180, 320+sign*273), (332, 320)], GOLD, 4)
        d.line([(28, 320), (180, 320+sign*246), (332, 320)], JADE, 2)
        star(d, 180, 320+sign*197, 25, CREAM)
    for radius, ink, width in [(140, GOLD, 5), (122, JADE, 2), (80, GOLD, 2)]:
        d.ellipse((180-radius, 320-radius, 180+radius, 320+radius), outline=ink, width=width)
    for i in range(32):
        a = math.tau*i/32
        d.line([polar(180, 320, 88 if i % 2 else 100, a),
                polar(180, 320, 117, a)], GOLD, 3)
    d.polygon([polar(180, 320, (39 if i%2 else 115), i*math.pi/8) for i in range(16)], fill=GOLD)
    star(d, 180, 320, 146, CREAM)
    d.ellipse((146, 286, 214, 354), fill='#113a45', outline=GOLD, width=4)
    star(d, 180, 320, 27, JADE)
    return img


def night_sky(size):
    w, h = size
    side = min(size)
    rng = np.random.default_rng(143)
    y, x = np.ogrid[:h, :w]
    radius = ((x.astype('f')-w/2)**2 + (y.astype('f')-h/2)**2)/side**2
    glow = np.exp(-radius*7)
    grain = rng.standard_normal((h, w), dtype='f')*1.3
    arr = np.empty((h, w, 3), dtype='uint8')
    for i, (base, add) in enumerate([(4, 9), (11, 50), (26, 55)]):
        arr[:, :, i] = (base + glow*add + grain).clip(0, 255)
    img = Image.fromarray(arr).convert('RGBA')
    d = ImageDraw.Draw(img)
    for _ in range(340):
        sx, sy = rng.random(2)
        star(d, sx*w, sy*h, side*.004*rng.random()**4, rng.choice(['#758d97', '#325465', '#9f9272']))
    for k in (.19, .422, .442):
        r = k*side
        d.ellipse((w/2-r, h/2-r, w/2+r, h/2+r), outline='#376070', width=max(1, round(side/800)))
    for i in range(96):
        a = math.tau*i/96
        d.line([polar(w/2, h/2, side*.425, a),
                polar(w/2, h/2, side*(.438 if i % 4 == 0 else .43), a)], '#988566')
        if i % 8 == 0:
            star(d, *polar(w/2, h/2, side*.442, a), side*.008, GOLD)
    star(d, w/2, h/2, side*.059, GOLD)
    star(d, w/2, h/2, side*.035, CREAM)
    return img


def number(cfg, key, default, low, high):
    x = cfg.get(key, default)
    if type(x) not in (int, float) or not low <= x <= high:
        raise ValueError(f'{key} 需要 {low} 到 {high} 的数值')
    return x


class Scene:
    def __init__(self, cfg, info, media, size):
        unknown = cfg.keys() - {'seconds', 'count', 'turns', 'ending', 'volume'}
        if unknown:
            raise ValueError(f'抽卡未知参数 {sorted(unknown)}')
        self.seconds = Fraction(str(number(cfg, 'seconds', 3.8, 2, 12)))
        self.count = number(cfg, 'count', 10, 5, 16)
        self.turns = number(cfg, 'turns', 1, -3, 3)
        self.ending = cfg.get('ending', 'first')
        self.volume = number(cfg, 'volume', .65, 0, 1)
        if type(self.count) is not int or type(self.turns) is not int or self.turns == 0:
            raise ValueError('count 和 turns 均须为整数，turns 不能为零')
        if self.ending not in ('first', 'back'):
            raise ValueError('ending 选 first 或 back')
        self.size = size
        self.side = min(size)
        self.bg = night_sky(size)
        self.card = card_back()
        self.small = self.card.resize((round(self.side*.153), round(self.side*.272)), Image.Resampling.LANCZOS)
        self.pick = .6 if self.ending == 'first' else .7
        self.land = self.pick + (.17 if self.ending == 'first' else .24)
        self.plan = dict(count=self.count, turns=self.turns, ending=self.ending,
                         pick_seconds=self.pick*float(self.seconds), land_seconds=self.land*float(self.seconds))
        self.review_times = [float(self.seconds)*x for x in
                             (0, .16, .35, self.pick, self.pick+.085, self.land, .885, 1)]
        with Image.open(media['first']) as still:
            self.first = still.convert('RGB').resize(size, Image.Resampling.LANCZOS)

    def render(self, seconds):
        t = seconds/float(self.seconds)
        if self.ending == 'first' and t >= .92:
            return np.asarray(self.first)
        w, h = self.size
        cx, cy, s = w/2, h/2, self.side
        result = self.bg.copy()
        spin = ease((t-.18)/(self.pick-.18))
        travel = ease((t-self.pick)/(self.land-self.pick))
        direction = math.copysign(1, self.turns)
        for i in reversed(range(self.count)):
            # Keep the designated card on top throughout the fan and at the dial stop.
            opened = ease((t-.1*i/self.count)/.19)
            angle = math.tau*(direction*i*opened/self.count + spin*self.turns)
            x, y = polar(cx, cy, .263*s*opened, angle)
            card = self.small
            if i:
                if travel >= 1:
                    continue
                x += (x-cx)*travel*1.5
                y += travel**2*(h/2+s*.65)
                angle += direction*travel*(.6 + i*.15)
            elif travel:
                x, y = cx, cy-(1-travel)*s*.263
                ch = round(s*(.272+.286*travel))
                card = self.card.resize((round(ch*9/16), ch), Image.Resampling.LANCZOS)
            if t >= self.pick and i == 0:
                halo = Image.new('RGBA', result.size)
                box = (round(x-card.width/2), round(y-card.height/2))
                halo.paste(GOLD, (*box, box[0]+card.width, box[1]+card.height), card.getchannel('A'))
                result.alpha_composite(halo.filter(ImageFilter.GaussianBlur(max(1, s*.027))))
            if angle and not (i == 0 and travel):
                card = card.rotate(-math.degrees(angle), resample=Image.Resampling.BICUBIC, expand=True)
            result.alpha_composite(card, (round(x-card.width/2), round(y-card.height/2)))
        if .07 < t < self.pick+.065:
            d = ImageDraw.Draw(result)
            tip = (cy-.363*s)*ease((t-.07)/.12)*(1-ease((t-self.pick)/.065))
            d.polygon([(cx-.047*s, tip-.081*s), (cx+.047*s, tip-.081*s), (cx, tip)], fill=CREAM)
            d.polygon([(cx-.032*s, tip-.072*s), (cx+.032*s, tip-.072*s), (cx, tip-.016*s)], fill='#bb7838')
            star(d, cx, tip-.055*s, s*.015, CREAM)
        if self.ending == 'first' and t >= self.land:
            # Uncover a crop of the immutable first frame, never stretch the subject.
            reveal = ease((t-self.land)/(.92-self.land))
            rw = round((w/2-1)*reveal)
            rh = round((h/2-1)*reveal + .275*s*(1-reveal))
            box = (int(cx-rw), int(cy-rh), int(cx+rw+1), int(cy+rh+1))
            result.paste(self.first.crop(box), box)
            ImageDraw.Draw(result).rectangle(box, outline=GOLD, width=max(1, round(s*.003)))
        return np.asarray(result.convert('RGB'))

    def write_audio(self, path, samples):
        rate = 48000
        audio = np.zeros((samples, 2))
        events = []

        def note(at, frequency, decay, gain, pan):
            start = round(at*samples)
            dt = np.arange(min(samples-start, round(6*decay*rate)))/rate
            env = np.exp(-dt/decay) * (1 - np.exp(-dt*1400))
            signal = np.sin(math.tau*frequency*dt)*env*gain*self.volume
            audio[start:start+len(dt)] += signal[:, None]*[1-pan, 1+pan]
            events.append(dict(sample=start, hz=frequency))

        if self.volume:
            for i in range(self.count):
                f = i/self.count
                note(.04+.22*f, 680+f*300, .012, .16, f-.5)
            for i, frequency in enumerate((659, 988, 1318)):
                note(self.pick+.022*i, frequency, .09, .21, .2*(i-1))
            note(self.land, 440, .065, .2, 0)
            audio[-960:] *= np.linspace(1, 0, 960)[:, None]
        with wave.open(str(path), 'wb') as dst:
            dst.setparams((2, 2, rate, samples, 'NONE', 'not compressed'))
            dst.writeframes((np.clip(audio, -1, 1)*32767).astype('<i2').tobytes())
        return events

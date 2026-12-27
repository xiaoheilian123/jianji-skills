"""First-frame reveal. The source clock starts only when the body takes over."""
from fractions import Fraction
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / 'scripts') for name in
                ('anime-mask-beat', 'anime-visual-effects', 'anime-sound-design')]
from effects import number
from optics import Optical
from spin_blur import SpinBlur
from x_reveal import XReveal
from x_sound import write_x_sound


def ramp(t, start, end):
    a = min(1., max(0., (t-start)/(end-start)))
    return a*a*(3-2*a)


class Scene:
    def __init__(self, cfg, info, media, size):
        allowed = {'duration', 'center', 'angle', 'protect', 'highlights', 'flash', 'gain',
                   'thumb_frames'}
        if extra := cfg.keys() - allowed:
            raise ValueError(f'X 型开场不支持 {sorted(extra)}')
        self.seconds = Fraction(str(number(cfg.get('duration', 2.6), 'duration', 1.5, 6)))
        self.gain = number(cfg.get('gain', 1.), 'gain', 0, 1)
        self.flash = number(cfg.get('flash', .9), 'flash', 0, 1)
        center = cfg.get('center', [.5, .5])
        self.reveal = XReveal(center)
        self.pivot = tuple(s*c for s, c in zip(size, center))
        self.radial = Optical('radial_blur', dict(center=center, distance=.17, samples=9))
        angle = number(cfg.get('angle', 32), 'angle', -180, 180)
        protect = number(cfg.get('protect', .12), 'protect', 0, 1)
        highlights = number(cfg.get('highlights', .7), 'highlights', 0, 1)
        self.spin = SpinBlur(dict(center=center, angle=angle, protect=protect,
                                  highlights=highlights)) if angle else None
        self.plan = dict(source_frame=0, center=center, angle=angle, protect=protect,
                         highlights=highlights, flash=self.flash, gain=self.gain,
                         cues={name: t*float(self.seconds)/2.6 for name, t in
                               [('enter', .16), ('impact', .53), ('peak', .756),
                                ('full', .79), ('clear', 1.85), ('settle', 2.3)]})
        self.review_times = [t*float(self.seconds)/2.6 for t in
                             (0, .25, .36, .52, .62, .69, .756, .79, 1., 1.45, 1.85, 2.6)]
        with Image.open(media['first']) as im:
            self.base = im.convert('RGB').resize(size, Image.Resampling.LANCZOS)
        self.black = Image.new('RGB', size)

    def render(self, seconds):
        t = seconds*2.6/float(self.seconds)
        if t <= .16:
            return np.asarray(self.black)
        if t >= 2.3:
            return np.asarray(self.base)
        # Settle on the exact composition of frame zero with no rotation or crop jump.
        scale = 1 + .085*(1-ramp(t, .58, 2.3))
        x, y = self.pivot
        w, h = self.base.size
        box = (x-x/scale, y-y/scale, x+(w-x)/scale, y+(h-y)/scale)
        frame = self.base.resize((w, h), Image.Resampling.BICUBIC, box).convert('RGBA')
        if t >= .48:
            zoom = ramp(t, .48, .68)*(1-ramp(t, .68, .95))
            frame = self.radial.apply(frame, zoom)
            if self.spin:
                strength = ramp(t, .61, .84)*(1-ramp(t, .84, 1.85))
                frame = self.spin.apply(frame, strength)
            peak = self.flash*ramp(t, .51, .756)*(1-ramp(t, .756, 1.48))**2
            if peak:
                # The brief white core leads the slower exposure recovery.
                core = ramp(t, .54, .738)*(1-ramp(t, .738, .89))
                lut = [min(255, round(i*(1+1.25*peak)+(55+48*core)*peak)) for i in range(256)]
                frame = frame.point(lut*3 + list(range(256)))
        if t < .79:
            cut = self.reveal.apply(frame, (t-.16)/.63)
            return np.asarray(Image.composite(cut.convert('RGB'), self.black, cut.getchannel('A')))
        return np.asarray(frame.convert('RGB'))

    def write_audio(self, path, samples):
        return write_x_sound(path, samples, gain=self.gain)

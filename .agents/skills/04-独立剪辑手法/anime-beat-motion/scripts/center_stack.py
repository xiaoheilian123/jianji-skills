"""A fast sequence of expanding photographs with a stable, separate title track."""
from bisect import bisect_right
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir
sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-motion-design", "anime-visual-effects")]
from effects import number
from motion import Motion
from optics import Optical


class CenterStack:
    """The previous photograph covers the frame until the next one fills it."""

    def __init__(self, cuts, *, center=(.5, .5), initial=.32, travel=3, blur=.13):
        self.cuts = tuple(cuts)
        if (len(self.cuts) < 2 or self.cuts[0] != 0
                or any(type(n) is not int for n in self.cuts)
                or any(b-a < 2 for a, b in zip(self.cuts, self.cuts[1:]))):
            raise ValueError("cuts 须从 0 开始，每张至少 2 帧，含最后出点")
        self.travel = number(travel, "travel", 2, 2**31-1, True)
        center = list(center)
        self.motion = Motion(dict(anchor=center, easing="ease_out", keyframes=[
            dict(time=0, scale=number(initial, "initial", .01, .99)),
            dict(time=1, scale=1)
        ]), 1)
        self.optics = (Optical("radial_blur", dict(center=center, distance=blur))
                       if number(blur, "blur", 0, .5) else None)

    def render(self, base, get_photo, i):
        """get_photo(k) supplies the k-th RGB frame, allowing repeat or lazy loading."""
        number(i, "i", 0, self.cuts[-1]-1, True)
        k = bisect_right(self.cuts, i)-1
        start, stop = self.cuts[k:k+2]
        t = min(1, (i-start)/(min(stop-start, self.travel)-1))
        photo = get_photo(k)
        if base.mode != "RGB" or photo.mode != "RGB" or photo.size != base.size:
            raise ValueError("照片和底图需要同尺寸 RGB")
        if t == 1:
            return photo.copy()
        under = get_photo(k-1) if k else base
        if under.mode != "RGB" or under.size != base.size:
            raise ValueError("上一张照片与底图尺寸、模式须一致")
        layer = self.motion.apply(photo.convert("RGBA"), t)
        if self.optics:
            layer = self.optics.apply(layer, 1-t)
        return Image.composite(layer.convert("RGB"), under, layer.getchannel("A"))

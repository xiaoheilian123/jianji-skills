"""Build an overscanned whole-shot entry using normal storyboard tracks."""
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
from roughcut import number
from visual_edit import Motion, fields
from effects import number as bounded


DIRECTIONS = ("up", "down", "left", "right", "up_left", "up_right", "down_left", "down_right")


def build(spec, frames, fps, width, height):
    """Return one unmutated source layer with a segment-local start at zero."""
    fields(spec, {"source", "start", "entry_frames", "direction", "distance",
                  "easing", "blur", "exposure", "accents"})
    rate = number(fps)
    if type(frames) is not int or frames < 2 or not 1 <= rate <= 240:
        raise ValueError("整镜闪入至少 2 帧，帧率须在 1–240 之间")
    if any(type(n) is not int or n < 2 or n % 2 for n in (width, height)):
        raise ValueError("整镜闪入需要正偶数宽高")
    source = spec.get("source")
    if not isinstance(source, str) or not source.strip() or "\0" in source:
        raise ValueError("整镜闪入需要本地素材路径 source")
    start = number(spec.get("start", 0))
    end = float(start + frames / rate)
    if end <= float(start) or (source.lower().endswith(".png") and start):
        raise ValueError("素材秒数无效，PNG 须从 0 开始")
    entry = spec.get("entry_frames", min(frames, max(2, round(.4 * fps))))
    bounded(entry, "entry_frames", 2, frames, integer=True)
    direction = spec.get("direction", "up")
    if direction not in DIRECTIONS:
        raise ValueError(f"整镜闪入 direction 选 {DIRECTIONS} 之一")
    distance = bounded(spec.get("distance", .08), "distance", 0, 1)
    blur = bounded(spec.get("blur", min(512, .06 * min(width, height))), "blur", 0, 512)
    exposure = bounded(spec.get("exposure", 1), "exposure", -4, 4)

    # Direction denotes travel. Start on the opposite side, then settle exactly
    # on an output frame. The shared easing keeps scale >= 1+2*max(|x|, |y|).
    x = int("left" in direction) - int("right" in direction)
    y = int("up" in direction) - int("down" in direction)
    settle = float((entry - 1) / rate)
    motion = dict(easing=spec.get("easing", "ease_out"), keyframes=[
        dict(time=0, x=x*distance, y=y*distance, scale=1+2*distance),
        dict(time=settle, x=0, y=0, scale=1),
    ])
    Motion(motion, float(frames / rate))
    layer = dict(source=source, at=0, start=float(start), end=end, motion=motion)
    effects = {}
    if blur:
        angle = math.degrees(math.atan2(-y*height, -x*width))
        effects["motion_blur"] = dict(distance=blur, angle=angle, samples=15,
                                      end=settle, fade_out=settle)
    if exposure:
        effects["grade"] = dict(exposure=exposure, end=settle, fade_out=settle)
    # Each optional accent peaks on the new background, never on the old face.
    accents = spec.get("accents", {})
    fields(accents, {"warp", "shake", "radial_blur", "radial_split", "bokeh"})
    for name, params in accents.items():
        if not isinstance(params, dict) or params.keys() & {"start", "end", "fade_in", "fade_out"}:
            raise ValueError("accents 只接收效果参数，统一在 entry_frames 归位")
        effects[name] = dict(params, end=settle, fade_out=settle)
    if effects:
        layer["effects"] = effects
    return [layer]

"""Plan two independent half-screen tracks for the shared storyboard renderer."""
from copy import deepcopy
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-storyboard-edit") / "scripts"))
from roughcut import number
from visual_edit import Motion, fields


def _motion(spec, duration, axis, offset):
    # The editor moves a full frame before masking. Shift each sparse position
    # key exactly once, keeping the editor's hold before the first keyed value.
    Motion(spec, duration)
    motion = deepcopy(spec)
    keys = motion.setdefault("keyframes", [{"time": 0}])
    if any(axis in key for key in keys):
        for key in keys:
            if axis in key:
                key[axis] += offset
    else:
        keys[0][axis] = offset
    return motion


def _flash(spec, count, fps):
    fields(spec, {"frames", "brightness"})
    length = spec.get("frames")
    if type(length) is not int or not 3 <= length <= count:
        raise ValueError("闪白 frames 须为 3 到本镜帧数之间的整数")
    brightness = spec.get("brightness", .4)
    if not 0 < number(brightness) <= 1:
        raise ValueError("闪白 brightness 须大于 0 且不超过 1")
    # Both boundary frames are clean. The peak is on a real output frame.
    end = (length - 1) / fps
    rise = ((length - 1) // 2) / fps
    return {"grade": dict(brightness=brightness, end=end, fade_in=rise, fade_out=end-rise)}


def build(spec, frames, fps, width, height):
    """Return visual_edit layers with segment-local seconds and unresolved sources."""
    fields(spec, {"layout", "tracks"})
    if type(frames) is not int or frames <= 0 or not 1 <= number(fps) <= 240:
        raise ValueError("双屏需要正整数 frames 和 1–240 fps")
    if any(type(n) is not int or n < 2 or n % 2 for n in (width, height)):
        raise ValueError("双屏画幅宽高须为正偶数")
    layout = spec.get("layout")
    if layout not in ("columns", "rows"):
        raise ValueError("双屏 layout 选 columns 或 rows")
    tracks = spec.get("tracks")
    if not isinstance(tracks, list) or len(tracks) != 2:
        raise ValueError("双屏 tracks 需要两组镜头")
    axis, directions = ("x", ("right", "left")) if layout == "columns" else ("y", ("down", "up"))
    layers = []
    for side, track in enumerate(tracks):
        if not isinstance(track, list) or not track:
            raise ValueError(f"第 {side+1} 窗需要非空镜头数组")
        points = []
        for shot in track:
            fields(shot, {"source", "first", "start", "motion", "flash", "note"})
            first = shot.get("first", 0)
            if type(first) is not int or not 0 <= first < frames or (points and first <= points[-1]):
                raise ValueError(f"第 {side+1} 窗 first 须为段内严格递增的整数帧")
            points.append(first)
        points.append(frames)
        for shot, first, stop in zip(track, points[:-1], points[1:]):
            source = shot.get("source")
            if not isinstance(source, str) or not source.strip() or "\0" in source:
                raise ValueError("双屏 source 需要本地素材路径")
            start = shot.get("start", 0)
            duration = (stop-first) / fps
            end = float(number(start)) + duration
            if end <= start or (source.lower().endswith(".png") and start):
                raise ValueError("素材秒数无效，PNG 须从 0 开始")
            motion = _motion(shot.get("motion", {}), duration, axis, side*.5-.25)
            mask = dict(type="linear", direction=directions[side])
            layer = dict(source=source, start=start, end=end, at=first/fps, motion=motion, mask=mask)
            if "flash" in shot:
                layer["effects"] = _flash(shot["flash"], stop-first, fps)
            if "note" in shot:
                if not isinstance(shot["note"], str):
                    raise ValueError("双屏 note 需要文字")
                layer["note"] = shot["note"]
            layers.append(layer)
    return layers

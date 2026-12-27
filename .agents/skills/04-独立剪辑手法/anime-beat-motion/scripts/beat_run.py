"""Compile reviewed beat boundaries to ordinary layers. No retiming or audio edits."""
from numbers import Integral
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-beat-motion", "anime-storyboard-edit", "anime-sound-design")]
import beat_marks
import flash_in
from roughcut import number
from visual_edit import fields


def check_landings(events, start, end, *, source_frames=None):
    """Compare absolute beats to observed frames or one shot's exact source map."""
    def integer(n):
        return isinstance(n, Integral) and not isinstance(n, bool)

    if not integer(start) or not integer(end) or not 0 <= start < end:
        raise ValueError("要求成片整数帧区间 [start, end)")
    start, end = int(start), int(end)
    if not isinstance(events, (list, tuple)) or not events:
        raise ValueError("至少给一个要复核的落点")
    if source_frames is not None:
        if (len(source_frames) != end-start or any(
                n is not None and (not integer(n) or n < 0) for n in source_frames)):
            raise ValueError("source_frames 每个显示帧一项，源帧从 0 计，未知填 None")

    checks = []
    for event in events:
        fields(event, {"kind", "target", "offset", "tolerance", "source_frame", "actual"})
        kind, target = event.get("kind"), event.get("target")
        if kind not in ("cut", "action", "light", "focus", "speed", "color", "scale"):
            raise ValueError("kind 应为 cut/action/light/focus/speed/color/scale")
        offset, tolerance = event.get("offset", 0), event.get("tolerance", 0)
        if not all(integer(v) for v in (target, offset, tolerance)) or target < 0 or tolerance < 0:
            raise ValueError("target、offset、tolerance 须为整数，只有 offset 可为负")
        target, offset, tolerance = int(target), int(offset), int(tolerance)
        expected = target + offset
        if not start <= expected < end:
            raise ValueError("目标帧加刻意偏移后超出本镜")
        if ("actual" in event) == ("source_frame" in event):
            raise ValueError("actual 与 source_frame 只填一项，待核填 actual=None")

        source = event.get("source_frame")
        if "source_frame" in event:
            if not integer(source) or source < 0 or source_frames is None:
                raise ValueError("需要清楚的 source_frame 和本镜对应的 source_frames")
            source = int(source)
            # A repeated hold has one onset. A later return needs manual review.
            hits = [start+i for i, n in enumerate(source_frames)
                    if n == source and (i == 0 or source_frames[i-1] != source)]
            actual = hits[0] if len(hits) == 1 else None
            evidence = "source_map" if actual is not None else ("ambiguous" if hits else "unsampled")
        else:
            actual = event["actual"]
            if actual is not None:
                if not integer(actual) or not start <= actual < end:
                    raise ValueError("actual 应为本镜内的成片绝对帧")
                actual = int(actual)
            evidence = "reported" if actual is not None else "unverified"
        delta = None if actual is None else actual-expected
        checks.append(dict(kind=kind, target=target, offset=offset, tolerance=tolerance,
                           expected=expected, source_frame=source, actual=actual,
                           delta=delta, ok=None if delta is None else abs(delta) <= tolerance,
                           evidence=evidence))
    return checks


def _leave(layer, length, travel, incoming, rate):
    """Mirror the incoming overscan, keeping the direction across the cut."""
    if type(travel) is not int or not 2 <= travel <= length or "motion" in layer:
        raise ValueError("exit_frames 需要前一条直切镜有至少两帧，且不得超过该镜长度")
    peak = incoming["motion"]["keyframes"][0]
    if not (peak["x"] or peak["y"]):
        raise ValueError("连续甩镜需要非零 distance")
    start = (length-travel) / rate
    last = (length-1) / rate
    layer["motion"] = dict(easing="ease_in", keyframes=[
        dict(time=start, x=0, y=0, scale=1),
        dict(time=last, x=-peak["x"], y=-peak["y"], scale=peak["scale"])])
    blur = incoming.get("effects", {}).get("motion_blur")
    if blur:
        layer.setdefault("effects", {})["motion_blur"] = dict(
            distance=blur["distance"], angle=blur["angle"], samples=blur["samples"],
            start=start, fade_in=last-start)


def _check_roles(shots, first):
    if type(first) is not int or not 0 <= first < len(shots)-1:
        raise ValueError("alternate_from 应从至少有两镜的位置开始，镜号从 0 起")
    roles = [s.get("role") for s in shots[first:]]
    if (any(not r for r in roles) or roles[0] == roles[1] or
            any(r != roles[i % 2] for i, r in enumerate(roles))):
        raise ValueError("从 alternate_from 起需要两个不同的 role 逐镜交替")


def build(spec, frames, fps, width, height):
    fields(spec, {"cuts", "shots", "group_size", "entries", "alternate_from", "bokeh"})
    shots, cuts = spec["shots"], spec["cuts"]
    if (not isinstance(shots, list) or not shots or not isinstance(cuts, list)
            or len(cuts) != len(shots)+1 or cuts[0] != 0 or cuts[-1] != frames):
        raise ValueError("cuts 从 0 开始，逐镜一个入点，最后另加段长 frames")
    beat_marks.validate(cuts)
    groups = beat_marks.groups(cuts[:-1], spec.get("group_size", 4))
    entries = spec.get("entries", [None]*len(groups))
    if not isinstance(entries, list) or len(entries) != len(groups):
        raise ValueError("entries 每组一项，直切组用 null")
    heads = {g["at"]: e for g, e in zip(groups, entries)}
    for shot in shots:
        fields(shot, {"source", "start", "role", "note", "bokeh", "exposure_curve"})
        for key in ("role", "note"):
            if key in shot and (not isinstance(shot[key], str) or not shot[key].strip()):
                raise ValueError(f"{key} 须为非空文字")
    if "alternate_from" in spec:
        _check_roles(shots, spec["alternate_from"])

    layers = []
    for i, shot in enumerate(shots):
        begin = cuts[i]
        count = cuts[i+1]-begin
        src = shot["source"]
        start = number(shot.get("start", 0))
        if (not isinstance(src, str) or not src.strip() or "\0" in src
                or (src.lower().endswith(".png") and start)):
            raise ValueError("source 需要本地素材，PNG 从 0 开始")
        entry = heads.get(begin)
        if entry is None:
            layer = dict(source=src, start=float(start), end=float(start+count/number(fps)))
        else:
            fields(entry, {"direction", "entry_frames", "distance", "easing",
                           "blur", "exposure", "accents", "exit_frames"})
            options = dict(entry, source=src, start=float(start))
            options.setdefault("entry_frames", min(5, count))
            if "exit_frames" in options:
                if not layers:
                    raise ValueError("首组没有段内前镜，不能指定 exit_frames")
                travel = options.pop("exit_frames")
            layer, = flash_in.build(options, count, fps, width, height)
            if "exit_frames" in entry:
                _leave(layers[-1], begin-cuts[i-1], travel, layer, fps)
        # Leave timing and optical validation to the ordinary layer preflight.
        bokeh = shot.get("bokeh", spec.get("bokeh"))
        if bokeh is not None:
            effects = layer.setdefault("effects", {})
            if "bokeh" in effects:
                raise ValueError("同一镜不能同时使用 accents.bokeh 和按镜散景")
            effects["bokeh"] = bokeh
        if "exposure_curve" in shot:
            layer.setdefault("effects", {})["exposure_curve"] = shot["exposure_curve"]
        layer["at"] = begin/fps
        if "role" in shot or "note" in shot:
            layer["note"] = " · ".join(shot[k] for k in ("role", "note") if k in shot)
        layers.append(layer)
    return layers

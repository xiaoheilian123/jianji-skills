"""Arrange local-time layer groups on one existing edit or locked CFR base."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-mask-beat") / "scripts"),
                str(skill_dir("anime-beat-motion") / "scripts")]
import band_flash as flash
from roughcut import local_file, number, tool
from visual_edit import GRAPHICS, fields

COMMON = {"id", "kind", "frames", "at", "with", "after", "offset", "note", "window"}
GENERATED = GRAPHICS | {"reveal", "slide", "split", "sweep", "collage", "flash_in",
                        "side_memory", "card_flip", "photo_move", "windows", "slices", "impact", "beat_run"}


def layout(segments, frames):
    """Resolve relative placements in author order, which also defines stacking."""
    if not isinstance(segments, list) or not segments:
        raise ValueError("segments 需要非空数组")
    spans = {}
    cursor = 0
    for seg in segments:
        fields(seg, COMMON | GENERATED | {"images", "cuts", "band", "scale", "layers"})
        name = seg["id"]
        if not isinstance(name, str) or not name.strip() or name in spans:
            raise ValueError("id 需要不重复的非空段名")
        length = seg["frames"]
        offset = seg.get("offset", 0)
        if type(length) is not int or length < 1 or type(offset) is not int:
            raise ValueError(f"{name} 需要正整数 frames 和整数 offset")
        if len(seg.keys() & {"at", "with", "after"}) > 1 or ("at" in seg and "offset" in seg):
            raise ValueError(f"{name} 的绝对与相对定位冲突")
        if "after" in seg or "with" in seg:
            ref = seg.get("after", seg.get("with"))
            if not isinstance(ref, str) or ref not in spans:
                raise ValueError(f"{name} 只能引用前面已声明的段")
            cursor = spans[ref][1 if "after" in seg else 0]
        start = seg.get("at", cursor + offset)
        if type(start) is not int or not 0 <= start <= frames - length:
            raise ValueError(f"{name} 超出主时间线或入点不是整数帧")
        cursor = start + length
        spans[name] = [start, cursor]
    return spans


def sequence(seg, fps):
    """A cut uses one interval. A memory spans entry, peak and takeover."""
    memory = seg["kind"] == "memory"
    fields(seg, COMMON | {"images", "cuts", "band"} | ({"scale"} if memory else set()))
    images = seg["images"]
    span = 2 if memory else 1
    if not isinstance(images, list) or len(images) < span:
        raise ValueError(f"{seg['id']} 至少需要 {span} 张图片")
    n, length = len(images) + span - 1, seg["frames"]
    points = seg.get("cuts")
    if "cuts" not in seg:
        points = [round(Fraction(i * length, n)) for i in range(n + 1)]
    points = flash.cuts({"cuts": points}, n, length)
    if points[0] or points[-1] != length:
        raise ValueError("cuts 须覆盖整个局部区间 0 到 frames")
    masks = flash.masks(seg.get("band"), points, fps, span=span)
    scale = seg.get("scale", 1.12)
    if number(scale) < 1:
        raise ValueError("回忆入场 scale 至少为 1，以免露出底片")
    for i, mask in enumerate(masks):
        a, b = points[i], points[i+span]
        layer = dict(start=0, end=(b-a)/fps, note=f"{seg['id']} · {i+1}")
        if mask is not None:
            layer["mask"] = mask
        if memory:
            peak = points[i+1]
            if not a < peak < b-1:
                raise ValueError(f"{seg['id']} 第 {i+1} 张需要独立入场、峰值和退出帧")
            keys = [dict(time=0, opacity=0, scale=scale),
                    dict(time=(peak-a)/fps, opacity=1, scale=1)]
            # Keeping the previous image solid avoids leaking the base at mid-dissolve.
            if i == len(images)-1:
                keys.append(dict(time=(b-1-a)/fps, opacity=0))
            layer["motion"] = {"keyframes": keys}
        yield a, b, layer


def resolve_sources(item, folder):
    if "graphic" in item:
        graphic = item["graphic"]
        if not isinstance(graphic, dict) or "source" in item:
            raise ValueError("图形层须用 graphic 对象且不能同时指定 source")
        for key in ("font", "audio"):
            if key in graphic:
                graphic[key] = local_file(graphic[key], folder).as_posix()
        if graphic.get("type") == "tunnel" and isinstance(graphic.get("camera"), dict):
            camera = graphic["camera"]
            if "track" in camera:
                camera["track"] = local_file(camera["track"], folder).as_posix()
    else:
        item["source"] = local_file(item["source"], folder).as_posix()
    effects = item.get("effects", {})
    grade = effects.get("grade", {}) if isinstance(effects, dict) else {}
    if isinstance(grade, dict) and "lut" in grade:
        grade["lut"] = local_file(grade["lut"], folder).as_posix()


def read(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"需要 JSON 对象 {path}")
    return data


def save(path, data):
    with path.open("x", encoding="utf8") as target:
        json.dump(data, target, ensure_ascii=False, indent=2, allow_nan=False)
        target.write("\n")


def generated(seg, folder, out, fps, w, h, index=0):
    """Builders use local frames. Only the compiler resolves placement and files."""
    kind, frames = seg["kind"], seg["frames"]
    fields(seg, COMMON | {kind})
    options = seg[kind]
    if not isinstance(options, dict):
        raise ValueError(f"{kind} 需要对象")
    if kind in GRAPHICS:
        if "type" in options:
            raise ValueError("图形段由 kind 决定类型")
        return [dict(graphic=dict(options, type=kind), at=0, start=0, end=frames/fps)]
    if kind in ("card_flip", "photo_move"):
        import card_flip
        return card_flip.build(kind, options, frames, fps, (w, h), folder, out, index)
    if kind == "sweep":
        import light_sweep
        solid = flash.picture({"solid": options.get("color", "white")}, folder, out, (w,h), 0)
        return light_sweep.build(options, frames, fps, solid.as_posix())
    if kind == "slide":
        import beat_motion as builder
        options = dict(options, source=local_file(options["source"], folder).as_posix())
    elif kind == "windows":
        import dynamic_windows as builder
    elif kind == "slices":
        import slice_motion as builder
    elif kind == "impact":
        import impact
        return impact.build(options, frames, fps, w, h, folder)
    elif kind == "split":
        import split_screen as builder
    elif kind == "side_memory":
        import side_memory as builder
    elif kind == "collage":
        import collage as builder
    elif kind == "flash_in":
        import flash_in as builder
    elif kind == "beat_run":
        import beat_run as builder
    else:
        import reveal as builder
    return builder.build(options, frames, fps, w, h)


def compile_plan(request, output, bin_dir=None, render=False):
    path = local_file(str(request), Path.cwd())
    spec = read(path)
    fields(spec, {"base", "plan", "segments", "foreground", "before_layer"})
    if ("base" in spec) == ("plan" in spec):
        raise ValueError("底片 base 与已有分镜 plan 只能指定一项")
    out = Path(output).absolute()
    if (not out.parent.is_dir() or out.is_reserved() or out.as_posix().startswith("//")
            or ":" in out.as_posix()[len(out.drive):] or out.exists() or out.is_symlink()):
        raise ValueError("输出请用本地未占用的新目录，父目录须存在")
    out = out.parent.resolve(strict=True) / out.name
    if bin_dir is None and not all(shutil.which(n) for n in ("ffmpeg", "ffprobe")):
        bin_dir = flash.workflow.LOCAL_BIN
    probe = tool("ffprobe", bin_dir)

    def edit(plan_path, action):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", flash.workflow.__file__,
               "edit", plan_path, action]
        if bin_dir:
            cmd.extend(["--bin-dir", bin_dir])
        return json.loads(subprocess.check_output(cmd, encoding="utf8"))

    existing = []
    if "base" in spec:
        if "before_layer" in spec:
            raise ValueError("before_layer 仅用于已有分镜 plan")
        base = local_file(spec["base"], path.parent)
        w, h, rate, frames = flash.inspect_video(probe, base)
        plan = dict(width=w, height=h, fps=float(rate),
                    clips=[dict(source=base.as_posix(), start=0, end=float(frames/rate))])
    else:
        old = local_file(spec["plan"], path.parent)
        checked = edit(old, "--check")
        existing = checked.get("layer_frames", [])
        w, h, rate, frames = (checked["width"], checked["height"],
                              number(checked["fps"]), checked["frames"])
        plan = read(old)
        for item in plan["clips"] + plan.get("layers", []):
            resolve_sources(item, old.parent)
        if "audio" in plan:
            plan["audio"] = local_file(plan["audio"], old.parent).as_posix()
    if w % 2 or h % 2 or not 1 <= rate <= 240:
        raise ValueError("需要偶数宽高、1–240 fps 的底片或分镜")
    fps = float(rate)
    spans = layout(spec["segments"], frames)
    layers = plan.setdefault("layers", [])
    previous = spec.get("before_layer", len(layers))
    if type(previous) is not int or not 0 <= previous <= len(layers):
        raise ValueError("before_layer 应为从零起的原分镜图层位置")
    if previous and layers[previous-1].get("dissolve_next"):
        raise ValueError("before_layer 不能拆开相邻叠化层，请插在整组之前或之后")
    # Keep old foregrounds above the additions without duplicating their media.
    tail = layers[previous:]
    plan["layers"] = layers = layers[:previous]
    checks, groups = [], []
    out.mkdir()
    for seg in spec["segments"]:
        name, kind = seg["id"], seg["kind"]
        start, stop = spans[name]
        first = len(layers)
        if kind in ("flash", "memory"):
            for i, (a, b, layer) in enumerate(sequence(seg, fps)):
                image = flash.picture(seg["images"][i], path.parent, out, (w, h), len(layers)+1)
                layers.append(dict(layer, source=image.as_posix(), at=(start+a)/fps))
                checks.append((name, [start+a, start+b]))
        elif kind == "layers" or kind in GENERATED:
            if kind == "layers":
                fields(seg, COMMON | {"layers"})
                additions = seg["layers"]
            else:
                additions = generated(seg, path.parent, out, fps, w, h, first)
            if not isinstance(additions, list) or not additions:
                raise ValueError(f"{name} 需要非空 layers 数组")
            for index, layer in enumerate(additions):
                fields(layer, {"source", "graphic", "start", "end", "at", "motion", "effects", "blend",
                               "mask", "speed_curve", "note", "dissolve_next"})
                if layer.get("dissolve_next") and index + 1 == len(additions):
                    raise ValueError(f"{name} 末层不能跨段叠化")
                resolve_sources(layer, path.parent)
                layer["at"] = float(start/rate + number(layer["at"]))
                layers.append(layer)
                checks.append((name, None))
        else:
            raise ValueError(f"{name} 未知段落类型 {kind}")
        if "window" in seg:
            window = seg["window"]
            # A segment window remains fixed across media changes and full takeover.
            flash.Mask({"type": "rectangle", "window": window}, (stop-start)/fps)
            for layer in layers[first:]:
                if "mask" not in layer:
                    layer["mask"] = window
                elif "window" in layer["mask"]:
                    raise ValueError(f"{name} 已有图层窗口，不能重复套窗")
                else:
                    layer["mask"] = dict(layer["mask"], window=window)
        groups.append(dict(id=name, kind=kind, frames=[start, stop], layers=[first, len(layers)],
                           note=seg.get("note", "")))

    foreground = spec.get("foreground")
    if foreground is not None:
        bounds = [min(a for a, _ in spans.values()), max(b for _, b in spans.values())]
        role = flash.subject(foreground, None, path.parent, out, (w,h,rate,frames), bounds, probe)
        layers.append(role)
        params = foreground if isinstance(foreground, dict) else {}
        checks.append(("共享前景", [params.get("first", bounds[0]), params.get("stop", bounds[1])]))

    last = len(layers)
    layers.extend(tail)
    target = out / "plan.json"
    save(target, plan)
    report = edit(target, "--check")
    if report["frames"] != frames:
        raise ValueError("主时间线长度发生变化")
    intervals = report["layer_frames"]
    if intervals[:previous] + intervals[last:] != existing:
        raise ValueError("旧分镜图层时序发生变化")
    for (name, expected), actual in zip(checks, intervals[previous:last], strict=True):
        a, b = actual
        if expected is None:
            if not spans[name][0] <= a < b <= spans[name][1]:
                raise ValueError(f"{name} 的图层 {actual} 超出本段 {spans[name]}")
        elif actual != expected:
            raise ValueError(f"{name} 预检 {actual} 与目标帧区间 {expected} 不符")
    report.update(segments=groups, plan=target.as_posix())
    if render:
        result = edit(target, out / "picture.mp4")
        if result["layer_frames"] != report["layer_frames"] or result["frames"] != frames:
            raise ValueError("渲染与预检不一致")
        report["preview"] = result["output"]
    save(out / "timing.json", report)
    return report


def main():
    parser = argparse.ArgumentParser(description="组合按拍分组与连续甩镜、动态窗、切片、人物冲入、收屏、星芒、方块隧道、光门、翻卡、同源运镜、环字、电光框、波形、拼贴、整镜闪入、图序、回忆、单侧动态回忆、分块、双屏、人物、扫光或已有图层，统一预检并任选渲染")
    parser.add_argument("request")
    parser.add_argument("output", type=Path)
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--render", action="store_true")
    args = parser.parse_args()
    try:
        report = compile_plan(args.request, args.output, args.bin_dir, args.render)
        print(json.dumps(report, ensure_ascii=False))
    except (ValueError, TypeError, KeyError, OverflowError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()

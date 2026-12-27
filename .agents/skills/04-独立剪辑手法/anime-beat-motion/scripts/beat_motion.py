"""Bake a short silent round trip or an alpha still for the shared storyboard."""
import argparse
from fractions import Fraction
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path[:0] = [str(skill_dir(name) / "scripts") for name in
                ("anime-edit-director", "anime-storyboard-edit", "anime-motion-design")]
from workflow import LOCAL_BIN
from roughcut import local_file, tool
from motion import SpeedCurve
from frame_cache import ordered_frames
from visual_edit import pipe


def frame_order(peak, frames, ratio):
    """Land on the selected peak, then return. Only even totals double the apex."""
    if peak < 1 or frames < 3 or not math.isfinite(ratio) or ratio < 1:
        raise ValueError("往返至少 3 帧，顶点须晚于起点至少一帧，起止速度比须为不小于 1 的有限数")
    half = (frames - 1) // 2
    unit = 2 * peak / (half * (ratio + 1))
    curve = SpeedCurve([dict(time=0, speed=unit * ratio), dict(time=half, speed=unit)], peak)
    forward = [round(curve.source_time(i)) for i in range(half + 1)]
    return forward + forward[:frames // 2][::-1]


SIDES = ("left", "right", "top", "bottom", "top_left", "top_right", "bottom_left", "bottom_right")


def _origin(alpha, side):
    """Move the nearest visible contour just outside the requested edge or corner."""
    box = alpha.getbbox()
    if not box or alpha.getextrema()[0] != 0:
        raise ValueError("需要含全透明背景和可见主体的全幅 PNG")
    if side not in SIDES:
        raise ValueError(f"入场方向 side 须为 {SIDES} 之一")
    left, top, right, bottom = box
    w, h = alpha.size
    dx = -right if "left" in side else w-left if "right" in side else 0
    dy = -bottom if "top" in side else h-top if "bottom" in side else 0
    if dx and dy:
        # A silhouette may leave its bounding-box corner empty. Find the first
        # whole-pixel shift on this ray with no alpha still inside the canvas.
        length = max(abs(dx), abs(dy))

        def shift(step):
            return round(dx*step/length), round(dy*step/length)

        lo, hi = 0, length
        while hi - lo > 1:
            mid = (lo + hi) // 2
            x, y = shift(mid)
            overlap = (max(0, -x), max(0, -y), min(w, w-x), min(h, h-y))
            if alpha.crop(overlap).getbbox():
                lo = mid
            else:
                hi = mid
        dx, dy = shift(hi)
    return {k: v for k, v in (("x", dx/w), ("y", dy/h)) if v}


def entrance(image, fps, cut, visible, side, *, defocus=0, exposure=0):
    if visible < 1 or cut <= visible:
        raise ValueError("至少一帧可见，且切点前还须留一帧在画外")
    if type(defocus) not in (float, int) or not 0 <= defocus <= .5:
        raise ValueError("defocus 需要 0 至 0.5 的短边比例")
    if type(exposure) not in (float, int) or not -4 <= exposure <= 4:
        raise ValueError("exposure 需要 -4 至 4 的曝光值")
    if (defocus or exposure) and visible < 2:
        raise ValueError("启用入场效果时，画外起点与归位帧之间至少需要一帧")
    origin = _origin(image.getchannel("A"), side)
    # Match the editor's decimal fps clock exactly, including the last clear
    # frame: even a sub-pixel transform re-quantizes translucent edge colors.
    fps = Fraction(str(fps))
    settle = float(visible / fps)
    keys = [dict(time=0, **origin), dict(time=settle, **dict.fromkeys(origin, 0))]
    item = dict(at=float((cut - visible - 1) / fps), motion=dict(keyframes=keys))
    if defocus or exposure:
        effects = item["effects"] = {}
        if defocus:
            effects["defocus"] = dict(radius=defocus, end=settle, fade_out=settle)
        if exposure:
            effects["grade"] = dict(exposure=exposure, end=settle, fade_out=settle)
    return item


def build(spec, frames, fps, width, height):
    """Return an ordinary local-time PNG layer. Its last frame matches the next shot."""
    if (not isinstance(spec, dict) or not {"source", "side"} <= spec.keys()
            or spec.keys() - {"source", "side", "defocus", "exposure", "easing", "blur"}):
        raise ValueError("slide 必填 source 和 side，可选 defocus、exposure、easing 和 blur")
    if type(frames) is not int or frames < 2:
        raise ValueError("slide 需要至少 2 帧，含画外起点和归位帧")
    if type(fps) not in (float, int, Fraction) or not 1 <= fps <= 240:
        raise ValueError("slide 需要 1 至 240 fps")
    name = spec["source"]
    if not isinstance(name, str) or not Path(name).is_absolute() or not name.lower().endswith(".png"):
        raise ValueError("slide 需要全幅透明 PNG 的本地绝对路径")
    path = local_file(name, Path.cwd())
    with Image.open(path, formats=["PNG"]) as png:
        if png.is_animated or png.size != (width, height):
            raise ValueError("slide 需要与成片同尺寸的单帧 PNG")
        layer = entrance(png.convert("RGBA"), fps, frames, frames-1, spec["side"],
                         defocus=spec.get("defocus", 0), exposure=spec.get("exposure", 0))
    if "easing" in spec:
        from motion import Motion
        layer["motion"]["easing"] = spec["easing"]
        Motion(layer["motion"], float(frames / fps))
    blur = spec.get("blur", 0)
    if type(blur) not in (int, float) or not 0 <= blur <= 512 or (blur and frames < 3):
        raise ValueError("slide.blur 为 0–512 像素，启用时至少 3 帧")
    if blur:
        origin, last = layer["motion"]["keyframes"]
        angle = math.degrees(math.atan2(-height*origin.get("y", 0), -width*origin.get("x", 0)))
        layer.setdefault("effects", {})["motion_blur"] = dict(
            distance=blur, angle=angle, samples=13, end=last["time"], fade_out=last["time"])
    return [dict(source=path.as_posix(), start=0, end=float(frames/fps), **layer)]


def prepare(args):
    fps = Fraction(str(args.fps))
    if fps <= 0:
        raise ValueError("fps 须为正数")
    source = local_file(args.source, Path.cwd())
    target = Path(args.output).absolute()
    if (target.suffix.lower() != ".mov" or not target.parent.is_dir() or target.exists()
            or target.is_symlink() or target.is_reserved() or target.as_posix().startswith("//")
            or ":" in str(target)[len(target.drive):]):
        raise ValueError("输出须为已有本地目录内未占用的 .mov 文件")
    folder = args.bin_dir
    if folder is None and not all(shutil.which(t) for t in ("ffmpeg", "ffprobe")):
        folder = LOCAL_BIN
    ff = [tool("ffmpeg", folder), "-nostdin", "-n", "-v", "error", "-xerror"]

    def probe(path):
        raw = subprocess.check_output([tool("ffprobe", folder), "-v", "error",
            "-protocol_whitelist", "file", "-select_streams", "v:0", "-show_entries",
            "stream=width,height,avg_frame_rate,nb_frames,pix_fmt:stream_side_data=rotation",
            "-of", "json", str(path)])
        streams = json.loads(raw)["streams"]
        if not streams:
            raise ValueError(f"找不到视频流 {path}")
        return streams[0]

    item = dict(source=target.as_posix(), start=0)
    if args.mode == "slide":
        with Image.open(source, formats=["PNG"]) as png:
            image = png.convert("RGBA")
        item.update(entrance(image, fps, args.cut, args.visible, args.side,
                             defocus=args.defocus, exposure=args.exposure))
        count = args.visible + 1
        pixels = "argb"
        inputs = ["-f", "rawvideo", "-pixel_format", "rgba", "-video_size",
                  f"{image.width}x{image.height}", "-framerate", str(fps), "-i", "pipe:0",
                  "-vf", f"loop=loop={count-1}:size=1:start=0,setpts=N", "-r", str(fps)]
        data = image.tobytes()
    else:
        if not (0 <= args.start < args.peak < math.inf):
            raise ValueError("起点和动作顶点须为递增的非负有限秒数")
        count = args.frames
        peak = round((args.peak - args.start) * float(fps))
        order = frame_order(peak, count, args.ratio)
        info = probe(source)
        if any(s.get("rotation") for s in info.get("side_data_list", [])):
            raise ValueError("先将带旋转信息的素材转为正向画面")
        width, height = info["width"], info["height"]

        def open_batch(indices):
            select = "+".join(f"eq(n\\,{i})" for i in indices)
            filters = f"fps={fps}:start_time=0,trim=end_frame={indices[-1]+1},select={select}"
            return pipe([*ff, "-protocol_whitelist", "file", "-ss", str(args.start),
                         "-i", str(source), "-map", "0:v:0", "-an", "-vf", filters,
                         "-fps_mode", "passthrough", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"])

        frames = ordered_frames(order, width * height * 3, open_batch)
        pixels = "rgb24"
        inputs = ["-f", "rawvideo", "-pixel_format", pixels, "-video_size",
                  f"{width}x{height}", "-framerate", str(fps), "-i", "pipe:0"]
        item["note"] = f"往返 {source.name} {args.start}→{args.peak} 秒，局部采样帧 {order}"

    cmd = [*ff, *inputs, "-an", "-frames:v", str(count), "-c:v", "qtrle",
           "-pix_fmt", pixels, str(target)]
    if args.mode == "slide":
        subprocess.run(cmd, input=data, check=True)
    else:
        # Validate the first batch before creating the output file.
        first = next(frames)
        with pipe(cmd, writing=True) as output:
            output.write(first)
            del first
            for frame in frames:
                output.write(frame)
                del frame
    check = probe(target)
    if (int(check.get("nb_frames", 0)) != count or Fraction(check["avg_frame_rate"]) != fps
            or check["pix_fmt"] != pixels):
        raise ValueError(f"帧数、帧率或像素格式不符，请检查 {target}")
    item["end"] = float(count / fps)
    return item


def main():
    cli = argparse.ArgumentParser(description="准备往返主镜或提前入场的透明层，输出一个分镜 JSON 条目")
    sub = cli.add_subparsers(dest="mode", required=True)
    bounce = sub.add_parser("bounce", help="正放到动作顶点再倒放")
    slide = sub.add_parser("slide", help="人物定格从画外滑到下一镜首帧位置")
    for parser in (bounce, slide):
        parser.add_argument("source", help="本地视频或已抠好且保留全画幅的透明 PNG")
        parser.add_argument("output", help="未占用的 MOV 路径")
        parser.add_argument("--fps", type=float, required=True, help="成片帧率")
        parser.add_argument("--bin-dir", type=Path)
    bounce.add_argument("--start", type=float, required=True, help="素材起点秒")
    bounce.add_argument("--peak", type=float, required=True, help="素材动作顶点秒，包含该帧")
    bounce.add_argument("--frames", type=int, required=True, help="往返总输出帧数")
    bounce.add_argument("--ratio", type=float, default=3, help="前半段起止速度比，1 为匀速")
    slide.add_argument("--cut", type=int, required=True, help="下一主镜首帧号，从零起")
    slide.add_argument("--visible", type=int, required=True, help="提前可见帧数，不含画外起点")
    slide.add_argument("--side", required=True, choices=SIDES, help="起始边缘或角落")
    slide.add_argument("--defocus", type=float, default=0, help="入场失焦半径占短边比例，0 至 0.5")
    slide.add_argument("--exposure", type=float, default=0, help="入场曝光补偿，-4 至 4 EV")
    args = cli.parse_args()
    try:
        print(json.dumps(prepare(args), ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, OverflowError, subprocess.CalledProcessError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()

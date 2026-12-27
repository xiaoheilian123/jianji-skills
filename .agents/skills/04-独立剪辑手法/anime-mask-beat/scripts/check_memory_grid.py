"""Compare a clean storyboard render against the last four-corner sequence."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import sys

from PIL import Image, ImageChops, ImageStat

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-edit-director") / "scripts")]
from memory_grid import boundaries
from roughcut import local_file, number, run, tool
from visual_edit import Effects, Motion, pipe
from workflow import LOCAL_BIN


def check(plan, movie, folder, expected=None):
    spec = json.loads(plan.read_text(encoding="utf-8-sig"))
    fps = number(spec.get("fps", 24))
    size = w, h = spec.get("width", 1920), spec.get("height", 1080)
    layers = spec["layers"]
    tiles, person = layers[-17:-1], layers[-1]
    if (len(tiles) != 16 or person.get("note") != "四分屏回忆卡点，原位人物"
            or any(not item.get("note", "").startswith("四分屏回忆卡点，") for item in tiles)):
        raise ValueError("请提供刚生成的四分屏计划，人物须在顶层")
    bg = layers[-18] if len(layers) > 17 and layers[-18].get("note") == "四分屏回忆卡点，主画面定格" else None

    def span(item):
        a = number(item["at"])
        return round(a*fps), round((a+number(item["end"])) * fps)

    first, stop = span(person)
    cuts = boundaries(fps, frames=[span(tile)[0] for tile in tiles] + [stop])
    if (expected is not None and cuts != expected) or first != cuts[0] or (bg and span(bg) != span(person)):
        raise ValueError("分屏入点、人物、定格底图或目标拍点不一致")
    for i, tile in enumerate(tiles):
        if span(tile)[1] != (stop if i % 4 == 3 else cuts[i+1]):
            raise ValueError(f"图 {i+1} 结束帧错误")

    def still(item):
        with Image.open(local_file(item["source"], plan.parent), formats=["PNG"]) as im:
            if im.size != size or im.is_animated:
                raise ValueError("图层尺寸或帧数不符")
            image = im.convert("RGBA")
        dur = item["end"]
        motion = Motion(item.get("motion", {}), dur)
        fx = Effects(item.get("effects", {}), dur, fps, span(item)[1]-span(item)[0],
                     lambda name: local_file(name, plan.parent))
        return fx.renderer(lambda t: motion.apply(image, t))(0)

    probe = json.loads(run([tool("ffprobe", folder), "-v", "error", "-protocol_whitelist", "file",
                            "-select_streams", "v:0", "-show_streams", "-of", "json", str(movie)]))
    stream = probe["streams"][0]
    if (size != (stream["width"], stream["height"])
            or abs(Fraction(stream["avg_frame_rate"]) - fps) > .001):
        raise ValueError("预览尺寸或帧率与计划不符")
    cmd = [tool("ffmpeg", folder), "-nostdin", "-v", "error", "-xerror", "-protocol_whitelist",
           "file", "-i", str(movie), "-map", "0:v:0", "-vf", f"trim=start_frame={first}:end_frame={stop}",
           "-vsync", "0", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]
    base = still(bg) if bg else Image.new("RGBA", size)
    front = still(person)
    x, y = w//2, h//2
    regions = {"tl": (0,0,x,y), "tr": (x,0,w,y), "bl": (0,y,x,h), "br": (x,y,w,h),
               "vertical": (x-1,0,x+1,h), "horizontal": (0,y-1,w,y+1)}
    worst = {}
    with pipe(cmd) as frames:
        for i, tile in enumerate(tiles):
            base.alpha_composite(still(tile))
            ref = Image.alpha_composite(base, front)
            visible = ref.getchannel("A").point(lambda a: 255 if a == 255 else 0)
            rgb = ref.convert("RGB")
            for n in range(cuts[i], cuts[i+1]):
                buf = frames.read(w*h*3)
                if len(buf) != w*h*3:
                    raise ValueError(f"预览缺少第 {n} 帧")
                delta = ImageChops.difference(rgb, Image.frombytes("RGB", size, buf))
                for key, rect in [*regions.items(), ("foreground", None)]:
                    mask = visible.crop(rect) if rect else front.getchannel("A").point(lambda a: 255 if a >= 250 else 0)
                    if not mask.getbbox():
                        continue
                    error = max(ImageStat.Stat(delta.crop(rect) if rect else delta, mask).mean)
                    if key not in worst or error > worst[key]["mae"]:
                        worst[key] = dict(mae=round(error, 3), frame=n)
    return dict(frames=cuts, checked=stop-first, worst=worst,
                review=[k for k, v in worst.items() if v["mae"] > (24 if k in ("vertical", "horizontal") else 12)])


def main():
    cli = argparse.ArgumentParser(description="逐帧比对四分屏计划与未包装预览，报告最大区域偏差及帧号")
    cli.add_argument("plan")
    cli.add_argument("preview")
    cli.add_argument("--frames", nargs=17, type=int, metavar="N", help="选填，核对已确认的 17 个成片帧")
    cli.add_argument("--bin-dir", type=Path)
    args = cli.parse_args()
    try:
        folder = args.bin_dir or (None if all(shutil.which(x) for x in ("ffprobe", "ffmpeg")) else LOCAL_BIN)
        result = check(local_file(args.plan, Path.cwd()), local_file(args.preview, Path.cwd()), folder, args.frames)
        print(json.dumps(result))
        if result["review"]:
            cli.exit(1, "预览与计划差异偏大，请复查报告中的区域和帧号\n")
    except (ValueError, OverflowError, OSError, TypeError, KeyError, IndexError, AttributeError, ZeroDivisionError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()

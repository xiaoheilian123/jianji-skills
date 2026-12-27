"""Compare the original (left) and decorated version (right) over a locked base."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_layer import bin_env, digest, probe


def video_info(ffprobe, path):
    raw = subprocess.check_output([ffprobe, "-v", "error", "-protocol_whitelist", "file",
                                   "-select_streams", "V:0", "-show_streams", "-of", "json", path])
    info = json.loads(raw)["streams"][0]
    rate = Fraction(info["avg_frame_rate"])
    if float(info["start_time"]) != 0 or Fraction(info["r_frame_rate"]) != rate:
        raise ValueError("Use a locked CFR base starting at zero")
    return info["width"], info["height"], rate, int(info["nb_frames"])


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path, help="Clean CFR video, optionally with the locked mix")
    ap.add_argument("version", type=Path, help="Verified output from render_layer.py")
    ap.add_argument("--lyrics", type=Path, help="Full-length silent QTRLE/ARGB lyrics")
    ap.add_argument("--mix", type=Path, help="Use this full mix instead of base audio")
    ap.add_argument("--bin-dir", type=Path)
    args = ap.parse_args()
    env = bin_env(args.bin_dir)
    ff, fp = (shutil.which(n, path=env["PATH"]) for n in ("ffmpeg", "ffprobe"))
    folder = args.version.resolve(strict=True)
    target = folder / "compare.mp4"
    if target.exists() or target.is_symlink():
        raise ValueError("Preview already exists")
    clip = folder / "effect.mov"
    report = json.loads((folder/"verification.json").read_text(encoding="utf-8"))
    if digest(clip) != report["mov_sha256"]:
        raise ValueError("Effect changed since verification")
    w, h, fps, total = video_info(fp, args.base.resolve(strict=True))
    start, end = report["start"], report["end"]
    if not 0 <= start < end <= total or probe(fp,clip) != (w,h,fps,end-start):
        raise ValueError("Effect timing or geometry differs from the locked base")
    if args.lyrics and probe(fp,args.lyrics) != (w,h,fps,total):
        raise ValueError("Lyrics differ from the locked base")
    a, b = max(0,start-round(fps)), min(total,end+round(fps))
    cmd = [ff, "-v", "error", "-nostdin", "-n", "-xerror"]
    sources = [args.base, clip]
    if args.lyrics:
        sources.append(args.lyrics)
    if args.mix:
        sources.append(args.mix)
    for index, path in enumerate(sources):
        if index != 1:
            cmd += ["-ss", str(float(a/fps)), "-t", str(float((b-a)/fps))]
        cmd += ["-protocol_whitelist", "file", "-i", path.resolve(strict=True)]
    fx = f"[1:v]format=rgba,tpad=start={start-a}:stop={b-end}:color=black@0"
    overlay = "overlay=alpha=straight:format=auto:shortest=1"
    graph = "[0:v]split[l][r];"
    if args.lyrics:
        graph += (f"{fx}[fx];[2:v]format=rgba,split[o][n];[fx][n]{overlay}[ink];"
                  f"[l][o]{overlay}[old];[r][ink]{overlay}[new];")
    else:
        graph += f"{fx}[ink];[l]null[old];[r][ink]{overlay}[new];"
    half = "scale=trunc(iw/4)*2:trunc(ih/4)*2:flags=lanczos,format=yuv420p"
    graph += f"[old]{half}[one];[new]{half}[two];[one][two]hstack=shortest=1[v]"
    codecs = subprocess.check_output([ff, "-hide_banner", "-encoders"]).decode().split()
    codec = next((c for c in ("libx264", "libbytevc0") if c in codecs), None)
    enc = ["-c:v",codec,"-crf","16"] if codec else ["-c:v","h264_nvenc","-cq","16","-b:v","0"]
    subprocess.run([*cmd, "-filter_complex", graph, "-map", "[v]", "-map",
                    f"{len(sources)-1}:a:0" if args.mix else "0:a:0?", *enc, "-c:a", "aac",
                    "-b:a","256k", "-movflags","+faststart", target], check=True)
    if video_info(fp, target) != (w//4*4,h//4*2,fps,b-a):
        raise ValueError("Unexpected output size or frame count")
    print(json.dumps(dict(preview=str(target), start=a, end=b, frames=b-a), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"preview_layer: {exc}")

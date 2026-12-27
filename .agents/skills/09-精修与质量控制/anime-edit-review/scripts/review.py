"""Read-only media checks including full-frame software vs. hardware decoding."""
import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-edit-polish") / "scripts"))
import check_decode

DEFAULT_BACKENDS = tuple(check_decode.HW) if sys.platform == "win32" else ("cuvid",)


def executable(bin_dir, name):
    exe = shutil.which(str(bin_dir.resolve() / name) if bin_dir else name)
    if not exe:
        raise FileNotFoundError(f"Cannot find {name}. Set --bin-dir.")
    return exe


def run(bin_dir, name, *args):
    exe = executable(bin_dir, name)
    p = subprocess.run([exe, *args], capture_output=True, encoding="utf-8", errors="replace")
    if p.returncode:
        raise ValueError(f"{name} exited {p.returncode}: {p.stderr[-1200:]}")
    return p


STAMP = r"(\d{2,}):([0-5]\d):([0-5]\d)[,.](\d{3})"


def millis(h, m, s, ms):
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def check_srt(text, duration, allow_overlap=False):
    errors, warnings, count, last_start, last_end = [], [], 0, -1, 0
    for i, block in enumerate(re.split(r"\n[ \t]*\n+", text.strip()), 1):
        lines = block.strip().splitlines()
        if lines and lines[0].strip().isdigit():
            lines.pop(0)
        match = lines and re.fullmatch(STAMP + r"\s*-->\s*" + STAMP, lines[0].strip())
        if not match or len(lines) < 2 or any("-->" in line for line in lines[1:]):
            errors.append(f"cue {i}: invalid block or missing text")
            continue
        start, end = millis(*match.groups()[:4]), millis(*match.groups()[4:])
        if not start < end <= round(duration * 1000):
            errors.append(f"cue {i}: invalid range {start}..{end} ms")
        if start < last_start:
            errors.append(f"cue {i}: not in chronological order")
        elif start < last_end:
            (warnings if allow_overlap else errors).append(f"cue {i}: overlap")
        last_start, last_end = start, max(last_end, end)
        count += 1
    return count, errors, warnings


def review(args, result):
    errors, warnings = result["errors"], result["warnings"]
    source = args.film.resolve(strict=True)
    if not source.is_file():
        raise ValueError("Expected a local file")
    before = source.stat()
    probe = run(args.bin_dir, "ffprobe", "-v", "error", "-protocol_whitelist", "file",
                "-show_format", "-show_streams", "-of", "json", source)
    data = json.loads(probe.stdout)
    streams = [s for s in data["streams"] if not s.get("disposition", {}).get("attached_pic")]
    videos = [s for s in streams if s["codec_type"] == "video"]
    audios = [s for s in streams if s["codec_type"] == "audio"]
    if not videos:
        raise ValueError("No video stream")
    if len(videos) > 1 or len(audios) > 1:
        warnings.append("Only the first video and first audio are checked")
    video = videos[0]
    fps = float(Fraction(video["avg_frame_rate"]))
    duration = float(video.get("duration", data["format"].get("duration", 0)))
    if fps <= 0 or not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid frame rate or duration")
    if "duration" not in video:
        warnings.append("Using container duration in place of video duration")
    size = f"{video['width']}x{video['height']}"
    result.update(duration=duration, fps=fps, size=size, video=video["codec_name"],
                  audio=audios[0]["codec_name"] if audios else None)
    if args.size and args.size.lower() != size:
        errors.append(f"Expected size {args.size}")
    if args.fps and abs(float(Fraction(args.fps)) - fps) > 0.001:
        errors.append(f"Expected fps {args.fps}")
    if args.duration is not None:
        if not math.isfinite(args.duration) or args.duration <= 0 or abs(duration - args.duration) > 1 / fps + .001:
            errors.append(f"Expected duration {args.duration} s (one frame tolerance)")

    maps = ["-map", f"0:{video['index']}"]
    if audios:
        audio = audios[0]
        maps += ["-map", f"0:{audio['index']}", "-af", "volumedetect"]
        if all("start_time" in s and "duration" in s for s in (video, audio)):
            offset = float(audio["start_time"]) - float(video["start_time"])
            drift = offset + float(audio["duration"]) - duration
            result.update(audio_start_delta=round(offset, 6), audio_end_delta=round(drift, 6))
            if max(abs(offset), abs(drift)) > max(.05, 1 / fps):
                errors.append("Audio and video boundaries differ by more than 50 ms or one frame")
        else:
            warnings.append("Cannot compare stream boundaries from metadata")
    elif not args.allow_silent:
        errors.append("Missing audio stream")

    for path in args.srt:
        count, issues, notes = check_srt(path.read_text(encoding="utf-8-sig"), duration, args.allow_overlap)
        result.setdefault("srt_cues", {})[str(path)] = count
        errors.extend(f"{path.name}: {msg}" for msg in issues)
        warnings.extend(f"{path.name}: {msg}" for msg in notes)

    decoded = run(args.bin_dir, "ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-xerror",
                  "-abort_on", "empty_output_stream", "-protocol_whitelist", "file",
                  "-i", source, *maps, "-fps_mode", "passthrough", "-f", "null", "-")
    result["decoded"] = True
    if audios:
        match = re.search(r"Parsed_volumedetect[^\n]*max_volume:\s*(-?[\d.]+) dB", decoded.stderr)
        if match:
            result["peak_dbfs"] = float(match[1])
            if result["peak_dbfs"] <= -90 and not args.allow_silent:
                warnings.append("Audio appears silent or nearly silent")
        else:
            warnings.append("Peak level unavailable")

    # Existing project scripts also call review() with their own Namespace.
    ffmpeg = getattr(args, "decode_ffmpeg", None) or executable(args.bin_dir, "ffmpeg")
    backends = getattr(args, "backend", None) or DEFAULT_BACKENDS
    report, code = check_decode.check_file(source, ffmpeg, backends)
    result["decode_check"] = report
    with source.open("rb") as stream:
        result["film_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    after = source.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        errors.append("Video changed during review")
    if code:
        if not report["checks"]:
            errors.append("Software reference unavailable. See decode_check.software")
        for name, check in report["checks"].items():
            if check["status"] != "match":
                errors.append(f"{name}: {check['status']}. See decode_check.checks.{name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("film", type=Path)
    parser.add_argument("--bin-dir", type=Path)
    parser.add_argument("--decode-ffmpeg", type=Path, help="Separate FFmpeg executable for frame comparisons")
    parser.add_argument("--backend", choices=check_decode.HW, action="append",
                        help=f"Repeat per hardware path. Default: {', '.join(DEFAULT_BACKENDS)}")
    parser.add_argument("--duration", type=float, help="Expected seconds")
    parser.add_argument("--fps", help="Expected average fps, e.g. 60 or 24000/1001")
    parser.add_argument("--size", help="Expected encoded size, e.g. 1920x1080")
    parser.add_argument("--srt", type=Path, action="append", default=[], help="Repeat per subtitle track")
    parser.add_argument("--allow-silent", action="store_true", help="Permit missing or silent audio")
    parser.add_argument("--allow-overlap", action="store_true", help="Warn on overlapping cues instead of failing")
    args = parser.parse_args()
    result = {"file": str(args.film), "scope": "technical", "decoded": False, "errors": [], "warnings": []}
    try:
        review(args, result)
    except (OSError, ValueError, KeyError, ZeroDivisionError, OverflowError) as exc:
        result["errors"].append(str(exc))
    result["ok"] = not result["errors"]
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

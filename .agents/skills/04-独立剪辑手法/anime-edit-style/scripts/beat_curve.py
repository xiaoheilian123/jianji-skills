"""Fit one- or two-beat speed profiles to measured output boundaries."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-motion-design") / "scripts"))
from motion import SpeedCurve


def fit_curve(mode, source, beats):
    """Return relative output times and absolute speeds for the given source interval."""
    if mode not in ("push", "turn") or len(beats) not in ((3,) if mode == "push" else (2, 3)):
        raise ValueError("push 用两拍的三个边界，turn 用一或两拍的两个或三个边界")
    if (len(source) != 2 or source[0] >= source[1]
            or any(not math.isfinite(x) or x < 0 for x in (*source, *beats))
            or any(b <= a for a, b in zip(beats, beats[1:]))):
        raise ValueError("素材入出点与拍点必须分别为严格递增的非负有限秒数")

    # Relative weights for a first preview. Preserve the measured middle beat even with swing.
    points = [(0.0, 4)]
    for i, (a, b) in enumerate(zip(beats, beats[1:])):
        if mode == "turn":
            shape = [(0.4, 1), (0.6, 1), (1, 4)]
        elif i == 0:
            shape = [(0.18, 4), (0.58, 1), (0.76, 1), (1, 4)]
        else:
            shape = [(0.18, 4), (0.60, 1), (1, 1)]
        for fraction, weight in shape:
            t = b - beats[0] if fraction == 1 else (a - beats[0]) + fraction * (b - a)
            points.append((round(t, 9), weight))

    area = sum((b - a) * (v + w) / 2 for (a, v), (b, w) in zip(points, points[1:]))
    if not math.isfinite(area) or area <= 0:
        raise ValueError("拍点间隔超出可计算范围")
    length = source[1] - source[0]
    curve = [{"time": t, "speed": weight * (length / area)} for t, weight in points]
    SpeedCurve(curve, length)
    return curve


def main():
    parser = argparse.ArgumentParser(description="从已核对的成片拍点生成分镜 speed_curve")
    parser.add_argument("mode", choices=("push", "turn"), help="push 推进，turn 旋转")
    parser.add_argument("--source", type=float, nargs=2, required=True, metavar=("IN", "OUT"),
                        help="素材本身的入点和出点秒数")
    parser.add_argument("--beats", type=float, nargs="+", required=True, help="成片拍点秒数，含末边界")
    args = parser.parse_args()
    try:
        points = fit_curve(args.mode, args.source, args.beats)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps({"speed_curve": points}, allow_nan=False))


if __name__ == "__main__":
    main()

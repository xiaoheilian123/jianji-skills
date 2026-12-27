"""Calibrated ground-plane tracking, in OpenCV right/down/forward coordinates."""
import argparse
import json
import math
from pathlib import Path
import shutil
import sys
import subprocess

import cv2 as cv
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

sys.path.insert(0, str(skill_dir("anime-visual-effects") / "scripts"))
from track_matte import LOCAL_BIN, inspect_video, local_file, pipe, tool


def points(data, columns, least):
    if (not isinstance(data, list) or len(data) < least or
            any(not isinstance(row, list) or len(row) != columns or
                any(type(v) not in (float, int) or not math.isfinite(v) for v in row)
                for row in data)):
        raise ValueError(f"需要至少 {least} 组、每组 {columns} 个有限数")
    return np.asarray(data, np.float64)


def residual(world, pixels, K, rotation, translation):
    R = cv.Rodrigues(rotation)[0]
    camera = world @ R.T + translation.ravel()
    if np.any(camera[:, 2] <= 0) or (-R.T @ translation)[1, 0] >= 0:
        raise ValueError("地面越过相机或相机落至地下，检查坐标、标定及跟踪区域")
    uv = camera @ K.T
    return np.linalg.norm(uv[:, :2] / uv[:, 2:] - pixels, axis=1)


def support(pixels, size):
    if cv.contourArea(cv.convexHull(pixels.astype(np.float32))) < .01 * math.prod(size):
        raise ValueError("跟踪点覆盖范围过窄，需分散在不同深度与左右两侧")


def solve_images(images, size, plan):
    """Initial metric calibration fixes the scale ambiguity of monocular video."""
    w, h = size
    if (not isinstance(plan, dict) or plan.keys() - {"source", "focal", "principal", "roi",
                                                      "camera_height", "anchors"} or
            ("camera_height" in plan) == ("anchors" in plan)):
        raise ValueError("指定 focal、roi 和 camera_height 或 anchors 二选一")
    f = plan.get("focal")
    if type(f) not in (int, float) or not 0 < f <= 100 * w:
        raise ValueError("focal 应为正数像素")
    extent = np.array([w, h])
    cx, cy = points([plan.get("principal", [w/2, h/2])], 2, 1)[0]
    if not 0 <= cx < w or not 0 <= cy < h:
        raise ValueError("主点须在画幅内")
    K = np.array([[f, 0., cx], [0., f, cy], [0., 0., 1.]])
    roi = points(plan.get("roi"), 2, 3)
    if (roi < 0).any() or (roi >= extent).any():
        raise ValueError("首帧地面 roi 需要画幅内的像素坐标")
    mask = cv.fillPoly(np.zeros((h, w), np.uint8), [roi.astype(np.int32)], 255)

    if "anchors" in plan:
        data = points(plan["anchors"], 4, 4)
        uv = data[:, :2].copy()
        if (uv < 0).any() or (uv >= extent).any():
            raise ValueError("anchors 须在画幅内")
        support(uv, size)
        xyz = np.column_stack((data[:, 2], np.zeros(len(data)), data[:, 3]))
        if np.linalg.matrix_rank(xyz - xyz.mean(axis=0)) < 2:
            raise ValueError("地面标定点共线")
        ok, r, t = cv.solvePnP(xyz, uv, K, None)
        if not ok or residual(xyz, uv, K, r, t).max() > 2.0:
            raise ValueError("地面标定点误差超过 2 像素，请检查焦距和对应点")
    else:
        height = plan["camera_height"]
        if type(height) not in (int, float) or not 0 < height <= 1e5:
            raise ValueError("水平首帧需要正数 camera_height")
        r, t = np.zeros((3, 1)), np.array([[0.], [height], [0.]])

    def ground_projection():
        R = cv.Rodrigues(r)[0]
        return K @ np.column_stack((R[:, 0], R[:, 2], t))

    poses, quality = [], []
    for n, current in enumerate(images):
        if n == 0:
            features = cv.goodFeaturesToTrack(current, 750, .01, max(6, w/120), mask=mask)
            if features is None or len(features) < 12:
                raise ValueError("第 0 帧没有足够的地面角点，请改选纹理清晰的地面")
            pixels = features.reshape(-1, 2)
            support(pixels, size)
            R = cv.Rodrigues(r)[0]
            center = (-R.T @ t).ravel()
            rays = np.column_stack((pixels, np.ones(len(pixels)))) @ np.linalg.inv(K).T @ R
            if np.min(rays[:, 1]) < .01:
                raise ValueError("跟踪点触及地平线，请重新指定 roi")
            world = center - rays * (center[1] / rays[:, 1:2])
            reference, landmarks = current, world
            to_ground = np.linalg.inv(ground_projection())
        else:
            # Reproject the first frame with the previous pose. Matching back to that
            # fixed texture avoids accumulating subpixel drift over long forward moves.
            plane = ground_projection()
            previous = cv.warpPerspective(reference, plane @ to_ground, size)
            uvz = (landmarks @ cv.Rodrigues(r)[0].T + t.ravel()) @ K.T
            front = uvz[:, 2] > 1.e-6
            uv = uvz[front, :2] / uvz[front, 2:]
            visible = (uv > 12).all(axis=1) & (uv < extent-12).all(axis=1)
            pixels = uv[visible].astype(np.float32)
            world = landmarks[front][visible]
            if len(pixels) < 12:
                raise ValueError(f"第 {n} 帧首帧参照区域已离开画面，请分段标定")
            nxt, valid, error = cv.calcOpticalFlowPyrLK(previous, current, pixels, None)
            back, rev, _ = cv.calcOpticalFlowPyrLK(current, previous, nxt, None)
            keep = ((valid & rev).ravel().astype(bool) & (error.ravel() < 30) &
                    (np.linalg.norm(back - pixels, axis=1) <= 1.) &
                    (nxt >= 0).all(axis=1) & (nxt < extent).all(axis=1))
            tracked = len(pixels)
            if keep.sum() < max(12, .5 * tracked):
                raise ValueError(f"第 {n} 帧跟踪丢失，检查跳切、遮挡或镜头过长")
            world, pixels = world[keep], nxt[keep]
            _, inliers = cv.findHomography(world[:, [0, 2]], pixels, cv.RANSAC, 2.)
            if inliers is None or inliers.sum() < max(12, .65 * len(pixels)):
                raise ValueError(f"第 {n} 帧地面特征不一致")
            good = inliers.ravel().astype(bool)
            world, pixels = world[good], pixels[good]
            support(pixels, size)
            ok, r, t = cv.solvePnP(world, pixels, K, None, r, t, True)
            if not ok:
                raise ValueError(f"第 {n} 帧相机位姿求解失败")

        errors = residual(world, pixels, K, r, t)
        rms = float(np.sqrt(np.mean(errors**2)))
        if not math.isfinite(rms) or rms > 1.5 or errors.max() > 5:
            raise ValueError(f"第 {n} 帧地面反投影误差过大，请检查标定与遮挡")
        poses.append(dict(R=cv.Rodrigues(r)[0].tolist(), t=t.ravel().tolist()))
        quality.append(dict(points=len(pixels), rms_px=rms))
    if len(poses) < 2:
        raise ValueError("至少需要两个连续视频帧")
    return dict(width=w, height=h, focal=f, principal=[cx, cy], poses=poses, quality=quality)


def solve(path, output, bin_dir=None):
    path = local_file(str(path), Path.cwd())
    plan = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict) or "source" not in plan:
        raise ValueError("需要 source 视频")
    src = local_file(plan["source"], path.parent)
    target = Path(output).absolute()
    if (target.suffix.lower() != ".json" or not target.parent.is_dir() or target.exists()
            or target.is_symlink() or target.is_reserved() or target.as_posix().startswith("//")
            or ":" in str(target)[len(target.drive):]):
        raise ValueError("输出须为已有本地目录中的新 JSON 文件")
    if not bin_dir and not all(shutil.which(n) for n in ("ffprobe", "ffmpeg")):
        bin_dir = LOCAL_BIN
    w, h, rate, count = inspect_video(tool("ffprobe", bin_dir), src)

    def images(stream):
        for n in range(count):
            raw = stream.read(w*h)
            if len(raw) != w*h:
                raise ValueError(f"第 {n} 帧不完整")
            yield np.frombuffer(raw, np.uint8).reshape(h, w)
        if stream.read(1):
            raise ValueError("解码帧数与探测不符")

    cmd = [tool("ffmpeg", bin_dir), "-nostdin", "-v", "error", "-xerror",
           "-protocol_whitelist", "file", "-i", str(src), "-map", "0:v:0", "-an",
           "-fps_mode", "passthrough", "-pix_fmt", "gray", "-f", "rawvideo", "pipe:1"]
    with pipe(cmd) as stream:
        result = solve_images(images(stream), (w, h), plan)
    result["fps"] = float(rate)
    data = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2)
    with target.open("x", encoding="utf-8") as file:
        file.write(data + "\n")
    return dict(camera=target.as_posix(), frames=count, fps=float(rate),
                min_points=min(q["points"] for q in result["quality"]),
                max_rms_px=max(q["rms_px"] for q in result["quality"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="标定地面，跟踪静态特征并输出三维相机轨迹")
    parser.add_argument("plan")
    parser.add_argument("output")
    parser.add_argument("--bin-dir", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(solve(args.plan, args.output, args.bin_dir), ensure_ascii=False))
    except (OSError, ValueError, cv.error, subprocess.SubprocessError) as exc:
        parser.error(str(exc))

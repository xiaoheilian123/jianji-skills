"""Optional RGB frame operators for a reviewed, single-shot timeline. No media I/O."""
from hashlib import sha256
from pathlib import Path
import re

import cv2 as cv
import numpy as np


WEIGHTS = (
    ("Anime4K_Restore_CNN_M.glsl", "67ea3ed26539e8de3b7d307688535d2ff17e8d147e11dda0247da7770dbecf41"),
    ("Anime4K_Upscale_CNN_x2_L.glsl", "db1fedf7be82f6fd9034e6bf39b64daf2b7576988bb584ec38f24f5236b1cd97"),
)


def _check(rgb):
    if (not isinstance(rgb, np.ndarray) or rgb.dtype != np.uint8 or rgb.ndim != 3
            or rgb.shape[2] != 3 or min(rgb.shape[:2]) < 1):
        raise ValueError("需要 H×W×3 的 uint8 RGB 原帧")


def _layers(folder, index):
    """Read only the numeric tensors from the two known bloc97 shaders."""
    filename, digest = WEIGHTS[index]
    raw = (Path(folder) / filename).read_bytes()
    if sha256(raw).hexdigest() != digest:
        raise ValueError(f"Anime4K 权重校验失败：{filename}")
    layers = []
    for block in raw.decode().split("//!DESC ")[1:]:
        if "Depth-to-Space" in block:
            continue
        size, channels = map(int, block.splitlines()[0].split("x")[-2:])
        kernel = np.zeros((4, channels, size, size), np.float32)
        matrices = re.findall(r"mat4\(([^)]+)\) \* go?_(\d+)(?:\(([-.0-9]+), ([-.0-9]+)\))?;", block)
        if len(matrices) != size * size * ((channels + 3) // 4):
            raise ValueError(f"Anime4K 卷积参数不完整：{filename}")
        for values, group, dx, dy in matrices:
            weights = np.fromstring(values, sep=",", dtype=np.float32).reshape(4, 4).T
            offset = 4 * int(group)
            x, y = (int(float(v or 0)) + size // 2 for v in (dx, dy))
            kernel[:, offset:offset+4, y, x] = weights[:, :channels-offset]
        bias = re.search(r"result \+= vec4\(([^)]+)\);", block)[1]
        layers.append((kernel, np.fromstring(bias, sep=",", dtype=np.float32)))
    return layers


def _conv(image, layers):
    kernel, bias = map(np.concatenate, zip(*layers))
    size = kernel.shape[-1]
    h, w = image.shape[:2]
    if size > 1:
        padded = np.pad(image, ((1, 1), (1, 1), (0, 0)), mode="edge")
        image = np.lib.stride_tricks.sliding_window_view(padded, (size, size), axis=(0, 1))
    values = cv.gemm(image.reshape(h*w, -1), kernel.reshape(len(bias), -1),
                     1, None, 0, flags=cv.GEMM_2_T)
    return values.reshape(h, w, -1) + bias


def _relu(values):
    return np.maximum(0, np.concatenate((values, -values), axis=2))


class Anime4K:
    """Restore M + Upscale x2 L, float32 CPU. Reuse the loaded weights across frames."""

    def __init__(self, folder, strength):
        if type(strength) not in (int, float) or not 0 <= strength <= 1:
            raise ValueError("恢复强度应在 0 至 1 之间")
        self.strength = strength
        self.restore = _layers(folder, 0)
        self.upscale = _layers(folder, 1)

    def _tile(self, rgb):
        h, w = rgb.shape[:2]
        base = state = rgb.astype(np.float32) / 255
        if self.strength:
            features = []
            for layer in self.restore[:-1]:
                state = _relu(_conv(state, [layer]))
                features.append(state)
            detail = _conv(np.concatenate(features, axis=2), self.restore[-1:])
            base += self.strength * detail[:, :, :3]
        state = base
        for start in (0, 2, 4):
            state = _relu(_conv(state, self.upscale[start:start+2]))
        detail = _conv(state, self.upscale[6:])
        detail = detail.reshape(h, w, 3, 2, 2).transpose(0, 3, 1, 4, 2)
        high = cv.resize(base, (2*w, 2*h), interpolation=cv.INTER_LINEAR)
        high += detail.reshape(2*h, 2*w, 3)
        return np.rint(np.clip(high, 0, 1) * 255).astype(np.uint8)

    def __call__(self, rgb):
        _check(rgb)
        h, w = rgb.shape[:2]
        big = np.empty((h*2, w*2, 3), np.uint8)
        # 7 restore + 4 upscale convolutions and one spare pixel for the base resize.
        for y in range(0, h, 192):
            for x in range(0, w, 192):
                bottom, right = min(y+192, h), min(x+192, w)
                top, left = max(y-12, 0), max(x-12, 0)
                block = self._tile(rgb[top:bottom+12, left:right+12])
                big[y*2:bottom*2, x*2:right*2] = block[(y-top)*2:(bottom-top)*2,
                                                       (x-left)*2:(right-left)*2]
        return big


def _confidence(a, b, flow, reverse, grid):
    sample = grid + flow
    target = cv.remap(b, sample, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
    back = cv.remap(reverse, sample, None, cv.INTER_LINEAR, borderMode=cv.BORDER_REPLICATE)
    error = cv.absdiff(a, target)
    drift = np.linalg.norm(flow + back, axis=2)
    speed = np.linalg.norm(flow, axis=2)
    confidence = np.minimum((2.2 + .045*speed - drift) * .68,
                            (29 - cv.blur(error.astype(np.float32), (3, 3))) * .058)
    mask = np.clip(np.minimum(confidence, (39-speed) * .16), 0, 1)
    return error.mean(), cv.GaussianBlur(mask, (0, 0), 1.8), speed


def _grid(w, h):
    return np.dstack(np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32)))


def intermediate(left, right, phase, *, eligible):
    """A rejected candidate returns None. Keep the original scheduled frame in that case."""
    _check(left)
    _check(right)
    if left.shape != right.shape or type(eligible) is not bool:
        raise ValueError("要求两帧尺寸相同且明确指定是否允许插值")
    if type(phase) not in (float, int) or not 0 <= phase <= 1:
        raise ValueError("相位应在 0 至 1 之间")
    if not eligible or min(phase, 1-phase) < .085:
        return None, {"reason": "protected"}
    height, width = left.shape[:2]
    scale = min(1, 960 / max(width, height))
    w, h = round(width*scale), round(height*scale)
    if min(w, h) < 32:
        return None, {"reason": "too_small"}
    a, b = [cv.resize(cv.cvtColor(im, cv.COLOR_RGB2GRAY), (w, h), interpolation=cv.INTER_AREA)
            for im in (left, right)]
    difference = cv.absdiff(a, b)
    moving = difference > 9
    mae = float(difference.mean())
    if not .42 <= mae <= 39 or moving.mean() < .004:
        return None, {"reason": "static_or_jump", "mae": mae}
    dis = cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM)
    dis.setFinestScale(1)
    dis.setGradientDescentIterations(16)
    dis.setVariationalRefinementIterations(3)
    forward, reverse = dis.calc(a, b, None), dis.calc(b, a, None)
    grid = _grid(w, h)
    ea, ma, sa = _confidence(a, b, forward, reverse, grid)
    eb, mb, sb = _confidence(b, a, reverse, forward, grid)
    error = float(max(ea, eb))
    conf = float(min(ma[moving].mean(), mb[moving].mean()))
    speed = float(max(sa[moving].mean(), sb[moving].mean()))
    stats = dict(mae=mae, confidence=conf, speed=speed, residual=error/mae)
    if (not np.isfinite(list(stats.values())).all() or conf < .715 or not .56 <= speed <= 30
            or error > 7.7 or error / mae > .69 or (conf < .83 and error / mae > .51)):
        return None, dict(stats, reason="unstable")
    # Warp a single pose, never cross-dissolve outlines or interpolate the overlay.
    source, flow, mask = (left, forward, ma) if phase <= .5 else (right, reverse, mb)
    offsets = cv.GaussianBlur(flow * mask[:, :, None], (0, 0), min(13, min(w, h)/24))
    offsets *= -min(phase, 1-phase)
    dy, dx = np.gradient(offsets, axis=(0, 1))
    strain = float(np.sqrt((dy*dy + dx*dx).sum(axis=2)).max())
    offsets *= min(1, .085 / max(.001, strain))
    offsets *= np.array([width/w, height/h], np.float32)
    coords = _grid(width, height) + cv.resize(offsets, (width, height), interpolation=cv.INTER_LINEAR)
    frame = cv.remap(source, coords, None, cv.INTER_CUBIC, borderMode=cv.BORDER_REPLICATE)
    return frame, dict(stats, reason="candidate", strain=strain)


def _edges(rgb):
    # Use one set of luma coefficients on all versions. Measurements are for
    # same-size comparisons only; high-frequency energy is not a quality score.
    y = cv.transform(rgb, np.array([[.2126, .7152, .0722]], np.float32))
    return float(cv.absdiff(y, cv.GaussianBlur(y, (5, 5), 1.)).mean())


def detail_check(original, baseline, candidate, *, protected=False):
    """Screen a same-frame RGB enhancement trial before human review.

    Use a common clean crop. Compare the two versions at output size, and
    separately check preservation of the original at its own resolution.
    """
    for frame in (original, baseline, candidate):
        _check(frame)
    h, w = original.shape[:2]
    bh, bw = baseline.shape[:2]
    if (baseline.shape != candidate.shape or bh < h or bw < w or bh*w != bw*h
            or type(protected) is not bool):
        raise ValueError("对照图与试样须同尺寸，和源画同构图、不缩小，并明确保护状态")

    def measure(frame):
        back = cv.resize(frame, (w, h), interpolation=cv.INTER_AREA)
        return dict(edge=_edges(frame), clipped=float(((frame < 2) | (frame > 253)).mean()),
                    mae=float(cv.absdiff(original, back).mean()))

    base, test = measure(baseline), measure(candidate)
    if protected:
        reason = "protected"
    elif test["mae"] > base["mae"] + 3 or test["mae"] > 12:
        reason = "drift"
    elif test["clipped"] > base["clipped"] + .015:
        reason = "clipping"
    elif test["edge"] > base["edge"] * 1.8 + .25:
        reason = "overshoot"
    elif test["edge"] < base["edge"] * .9:
        reason = "softer"
    elif test["edge"] <= base["edge"] + .01:
        reason = "no_gain"
    else:
        reason = "candidate"
    return dict(reason=reason, source_size=[w, h], output_size=[bw, bh],
                baseline=base, candidate=test)


def interpolation_check(left, known, right, phase, *, eligible):
    """Hold out a real frame to compare DIS with nearest-pose sampling.

    Only an in-shot trial. The actual render must retain the known original.
    """
    _check(known)
    _check(left)
    if known.shape != left.shape:
        raise ValueError("实帧和两侧原画尺寸须完全相同")
    frame, report = intermediate(left, right, phase, eligible=eligible)
    report = dict(report, phase=phase)
    if frame is None:
        return report
    nearest = left if phase <= .5 else right
    baseline = float(cv.absdiff(nearest, known).mean())
    candidate = float(cv.absdiff(frame, known).mean())
    if candidate >= baseline:
        report["reason"] = "no_gain"
    elif _edges(frame) < .9 * _edges(known):
        report["reason"] = "softer"
    return dict(report, nearest_mae=baseline, trial_mae=candidate)

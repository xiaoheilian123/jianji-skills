"""Fit one conservative SDR BT.709 video-range look to a shot, never to each frame."""
import cv2 as cv
import numpy as np
from scipy.interpolate import PchipInterpolator


def _planes(y, uv):
    if not isinstance(y, (np.ndarray, list, tuple)):
        raise ValueError("输入一张 Y 平面或同一镜内的平面列表")
    frames = [y] if isinstance(y, np.ndarray) else list(y)
    if not frames:
        raise ValueError("每镜至少选一张清晰帧")
    for frame in frames:
        if (not isinstance(frame, np.ndarray) or frame.ndim != 2 or
                frame.dtype != np.uint8 or min(frame.shape) < 16):
            raise ValueError("需要宽高至少 16 像素的 uint8 Y 平面")
    if uv is None:
        return [(frame, None, None) for frame in frames]
    if not isinstance(uv, (tuple, list)):
        raise ValueError("色度使用 (U, V) 或各帧的色度对列表")
    pairs = [uv] if len(uv) == 2 and isinstance(uv[0], np.ndarray) else uv
    rows = []
    for frame, (u, v) in zip(frames, pairs, strict=True):
        h, w = frame.shape
        if (not all(isinstance(p, np.ndarray) and p.dtype == np.uint8 for p in (u, v))
                or u.shape != v.shape or u.shape not in ((h, w), ((h+1)//2, (w+1)//2))):
            raise ValueError("色度平面须为同帧 uint8 4:4:4 或 4:2:0")
        rows.append((frame, u, v))
    return rows


def _profile(rows, size):
    # Exclude the logos and lower thirds on both versions before measuring.
    def sample(plane):
        w, h = size
        low = cv.resize(plane, size, interpolation=cv.INTER_AREA)
        return low[round(.14*h):round(.78*h), round(.06*w):round(.94*w)]

    luma, chroma = [], []
    for y, u, v in rows:
        luma.append(np.percentile(sample(y), (5, 50, 95)))
        if u is not None:
            a, b = (sample(x).astype(np.float32) - 128 for x in (u, v))
            chroma.append([np.percentile(np.hypot(a, b), 75),
                           np.percentile(np.maximum(abs(a), abs(b)), 99.9)])
    note = dict(frames=len(rows), y=np.clip(np.median(luma, axis=0), 16, 235).tolist())
    if chroma:
        note.update(chroma75=float(np.median(chroma, axis=0)[0]),
                    channel999=float(np.max(chroma, axis=0)[1]))
    return note


def shot_grade(y, reference=None, *, strength=.8, portrait=False, mist=False,
               uv=None, reference_uv=None):
    """Return (256-entry uint8 Y LUT, absolute chroma multiplier, JSON record).

    Each side accepts a Y plane or several from a single lighting setup, with
    optional matching (U, V) pairs. Use the same crop and aspect on both sides.
    """
    if (type(strength) not in (int, float) or not 0 <= strength <= 1
            or type(portrait) is not bool or type(mist) is not bool):
        raise ValueError("强度为 0 至 1，人物和雾景保护须为布尔值")
    if reference is None and reference_uv is not None:
        raise ValueError("参考色度缺少对应的亮度")
    src = _planes(y, uv)
    ref = [] if reference is None else _planes(reference, reference_uv)
    ratio = src[0][0].shape[1] / src[0][0].shape[0]
    if any(abs(frame.shape[1] / frame.shape[0] / ratio - 1) > .015
           for frame, *_ in src + ref):
        raise ValueError("请先统一两组画面的裁框和宽高比")
    dimensions = [p.shape for row in src + ref for p in row if p is not None]
    h, w = np.min(dimensions, axis=0)
    scale = min(1, 480 / max(h, w))
    size = (max(1, round(w*scale)), max(1, round(h*scale)))
    if min(size) < 8:
        raise ValueError("取样范围太窄")
    source = _profile(src, size)
    target = _profile(ref, size) if ref else None
    note = dict(source=source, reference=target, sample=size, strength=strength,
                portrait=portrait, mist=mist)
    x = np.clip(np.arange(256), 16, 235)
    a = np.asarray(source["y"])
    b = np.asarray(target["y"]) if target else None
    if not strength or a[2]-a[0] < 18 or (b is not None and b[2]-b[0] < 18):
        return x.astype(np.uint8), 1., dict(note, reason="disabled" if not strength else "flat",
                                           result=source["y"], saturation=1.)
    # Retain the endpoints. Avoid steep slopes at near-coincident percentiles.
    anchors = np.clip(a, [20, 32, 44], [207, 219, 231])
    anchors[1] = np.clip(anchors[1], anchors[0]+4, anchors[2]-4)
    limits = np.asarray([23., 16., 14.])
    if b is None:
        shift = np.asarray([-12., -4., 8.])
    else:
        shift = np.clip(b-a, -limits, limits)
    factor = strength * (.32 if mist else 1.)
    if portrait:
        shift *= [.60, .32, .46]
    knots = np.r_[16., anchors, 235.]
    shift = np.r_[0., shift, 0.]
    for i in range(1, 4):
        limit = .45 * (knots[i] - knots[i-1])
        shift[i] = np.clip(shift[i], shift[i-1]-limit, shift[i-1]+limit)
    for i in range(3, 0, -1):
        limit = .45 * (knots[i+1] - knots[i])
        shift[i] = np.clip(shift[i], shift[i+1]-limit, shift[i+1]+limit)
    curve = PchipInterpolator(knots, knots+shift)(x)
    # Monotone output can still overshoot the *offset* between two knots.
    lut = np.rint(x + factor * np.clip(curve-x, -limits.max(), limits.max())).astype(np.uint8)

    gain = .16
    if source.get("chroma75", 0) >= 4 and target and "chroma75" in target:
        gain = np.clip(target["chroma75"] / source["chroma75"] - 1, -.10, .27)
    elif b is not None:
        # Luminance alone cannot determine a chroma match.
        gain = .12 * min(1., float(np.max(np.abs(b-a))) / 12.)
    sat = 1 + float(gain) * factor * (.4 if portrait else 1)
    if "channel999" in source:
        sat = min(sat, max(1., 108 / max(source["channel999"], 1)))
    note.update(reason="match" if ref else "contrast", saturation=sat,
                result=lut[np.rint(a).astype(int)].tolist())
    return lut, sat, note


def chroma_lut(sat):
    """Softly compress high chroma while keeping neutral and legal UV levels."""
    if type(sat) not in (int, float) or not 0 <= sat <= 1.5:
        raise ValueError("色度倍率须在 0 到 1.5 之间")
    d = np.clip(np.arange(256)-128, -112, 112)
    gain = sat if sat <= 1 else 1 + (sat-1) * np.clip((112-abs(d))/64, 0, 1)
    return np.rint(128 + gain*d).astype(np.uint8)

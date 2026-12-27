"""Expandable, frame-indexed reveals for the segment compiler. No media I/O."""

from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from skill_paths import skill_dir

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(skill_dir("anime-storyboard-edit") / "scripts")]
from mask_beat import masks
from roughcut import number
from visual_edit import Mask, fields


def unit(x):
    if number(x) > 1:
        raise ValueError("比例须在 0 到 1 之间")
    return x


def pair(x):
    if not isinstance(x, list) or len(x) != 2:
        raise ValueError("需要两个归一化坐标")
    return [unit(i) for i in x]


def polygon(*points):
    return dict(type="polygon", points=list(points))


def diamond(x, y, w, h):
    return polygon([x, y - h / 2], [x + w / 2, y], [x, y + h / 2], [x - w / 2, y])


def bands(spec, n, shape):
    """Keep the seams in screen space, including asymmetric divisions."""
    w, h = pair(spec.get("inset", [1, 1]))
    gap = unit(spec.get("gap", 0))
    if shape == "grid":
        if n != 4:
            raise ValueError("grid 需要四个分块")
        x, y = pair(spec.get("limits", [0.5, 0.5]))
        xs, ys = [0, x, 1], [0, y, 1]
    else:
        edges = spec.get("limits", [i / n for i in range(n + 1)])
        if (
            not isinstance(edges, list)
            or len(edges) != n + 1
            or edges[0] != 0
            or edges[-1] != 1
            or any(unit(a) >= unit(b) for a, b in zip(edges, edges[1:]))
        ):
            raise ValueError("limits 应从 0 到 1 严格递增，条数加一个边界")
        xs, ys = (edges, [0, 1]) if shape == "columns" else ([0, 1], edges)

    def spans(edges, length):
        for a, b in zip(edges, edges[1:]):
            lo = (1 - length) / 2 + length * a + (gap / 2 if a else 0)
            hi = (1 - length) / 2 + length * b - (gap / 2 if b < 1 else 0)
            if hi <= lo:
                raise ValueError("留缝超过分块宽度或高度")
            yield (lo + hi) / 2, hi - lo

    return [
        dict(type="rectangle", center=[x, y], size=[dx, dy])
        for y, dy in spans(ys, h)
        for x, dx in spans(xs, w)
    ]


def rings(spec, n, shape, width, height):
    center = pair(spec.get("center", [0.5, 0.5]))
    sizes = spec.get("sizes", [(i + 1) / (n + 1) for i in range(n)])
    direction = spec.get("direction", "out")
    if not isinstance(sizes, list) or len(sizes) != n or direction not in ("out", "in"):
        raise ValueError("sizes 数量应与几何级数一致，direction 取 out 或 in")
    result = []
    prev = [0, 0]
    for item in sizes:
        if shape == "circle":
            d = unit(item) * min(width, height)
            size = [d / width, d / height]
        else:
            size = pair(item) if isinstance(item, list) else [unit(item)] * 2
        if any(a >= b for a, b in zip(prev, size)):
            raise ValueError("sizes 按两个方向均由小到大填写，收缩时同样如此")
        prev = size
        if shape == "diamond":
            m = diamond(*center, *size)
        else:
            m = dict(type="ellipse" if shape == "circle" else "rectangle", center=center, size=size)
        result.append(m)
    if direction == "in":
        return [dict(m, invert=True) for m in reversed(result)]
    return result


def pieces(spec, n, shape, width, height):
    if shape in ("columns", "rows", "grid"):
        return bands(spec, n, shape)
    if shape == "triangles" and n == 4:
        return masks(shape, width, height, [1, 1])
    if shape == "tiles" and n == 4:
        x, y = pair(spec.get("center", [0.5, 0.5]))
        d = unit(spec.get("diameter", 0.45)) * min(width, height)
        w, h = d / width, d / height
        return [
            diamond(x + dx * w / 2, y + dy * h / 2, w, h) for dx, dy in ((0, -1), (-1, 0), (0, 1), (1, 0))
        ]
    if shape == "fan":
        pivot = [unit(spec.get("pivot", 0.5)), 0]
        return [
            polygon(
                pivot,
                *([[0, 0]] if i == 0 else []),
                [i / n, 1],
                [(i + 1) / n, 1],
                *([[1, 0]] if i == n - 1 else []),
            )
            for i in range(n)
        ]
    if shape == "slant":
        slope = spec.get("slope", 0.25)
        if type(slope) not in (int, float) or not -1 < slope < 1:
            raise ValueError("slope 应在 -1 与 1 之间")
        top = [0] + [i / n * (1 - abs(slope)) + max(0, -slope) for i in range(1, n)] + [1]
        bottom = [0] + [v + slope for v in top[1:-1]] + [1]
        return [
            polygon([top[i], 0], [top[i + 1], 0], [bottom[i + 1], 1], [bottom[i], 1]) for i in range(n)
        ]
    if shape == "custom":
        regions = spec.get("regions")
        if not isinstance(regions, list) or len(regions) != n:
            raise ValueError("每一步提供一个静态 regions 蒙版")
        for m in regions:
            fields(m, {"type", "points", "center", "size", "invert"})
            if m.get("type") not in ("rectangle", "ellipse", "polygon"):
                raise ValueError("自定义区域仅限矩形、椭圆、多边形")
        return regions
    raise ValueError("不支持的形状或步数，tiles 和 triangles 各需四块")


def arrange(regions, order, shape):
    ids = list(range(len(regions)))
    if order == "forward":
        return regions
    if order == "reverse":
        return regions[::-1]
    if shape == "grid" and order in ("cw", "ccw"):
        order = [0, 1, 3, 2] if order == "cw" else [0, 2, 3, 1]
    if not isinstance(order, list) or any(type(x) is not int for x in order) or sorted(order) != ids:
        raise ValueError("order 需完整排列各块编号，cw/ccw 仅适用于 grid")
    return [regions[i] for i in order]


def pulse(strength, count, peak, available, fps, duration):
    """A brightness envelope bounded by a card lifetime or a reveal step."""
    if type(count) is not int or count < 1 or type(peak) is not int or peak < 0:
        raise ValueError("flash_frames 需为正整数，peak 为非负整数")
    if not unit(strength):
        return None
    if not peak < count <= available:
        raise ValueError("闪白需满足 peak < flash_frames ≤ 可用帧数")
    # Match the editor's decimal time base even at nonzero source offsets.
    length = min(count / fps, duration)
    return dict(brightness=strength, end=length, fade_in=peak/fps, fade_out=length-peak/fps)


def build(spec, frames, fps, width, height):
    """cuts[-1] transfers control to the unmasked source until the segment ends."""
    if not isinstance(spec, dict):
        raise ValueError("reveal 需要对象")
    shape = spec["shape"]
    nested = shape in ("rect", "diamond", "circle")
    extra = {"center", "direction", "sizes"} if nested else {"order"}
    if shape in ("columns", "rows", "grid"):
        extra.update(("limits", "gap", "inset"))
    extra.update(
        {
            "custom": {"regions"},
            "tiles": {"center", "diameter"},
            "slant": {"slope"},
            "fan": {"pivot"},
        }.get(shape, set())
    )
    fields(spec, {"source", "start", "shape", "cuts", "flash", "flash_frames", "peak", "stroke", "fill"} | extra)
    cuts = spec["cuts"]
    fill = spec.get("fill", False)
    if (
        type(fill) is not bool
        or not isinstance(cuts, list)
        or len(cuts) < 2 + int(fill)
        or any(type(i) is not int or not 0 <= i <= frames for i in cuts)
        or cuts[0] != 0
        or any(a >= b for a, b in zip(cuts, cuts[1:]))
    ):
        raise ValueError("cuts 从段首 0 严格递增至接管帧，fill 另占一步")
    n = len(cuts) - 1 - int(fill)
    if nested:
        regions = rings(spec, n, shape, width, height)
    else:
        regions = arrange(pieces(spec, n, shape, width, height), spec.get("order", "forward"), shape)
    if fill:
        regions.append(dict(type="rectangle", size=[1, 1]))
    strength = spec.get("flash", 0)
    values = strength if isinstance(strength, list) else [strength] * len(regions)
    peak = spec.get("peak", 0)
    if len(values) != len(regions) or type(peak) is not int or peak < 0:
        raise ValueError("flash 每步一个强度，peak 需要非负整数帧")
    source = spec["source"]
    if not isinstance(source, str) or not source.strip():
        raise ValueError("source 需要文件路径")
    start = float(number(spec.get("start", 0)))
    png = source.lower().endswith(".png")
    if png and start:
        raise ValueError("静图从 0 开始")

    def layer(first, stop):
        return dict(
            source=source,
            at=first / fps,
            start=0 if png else start + first / fps,
            end=(stop - first) / fps if png else start + stop / fps,
        )

    result = []
    canvas = Image.new("RGBA", (width, height), "white")
    for i, (a, b) in enumerate(zip(cuts, cuts[1:])):
        m = dict(regions[i])
        # Nested shapes contain every preceding region. One cut-out suffices.
        if i and nested:
            m["exclude"] = [regions[i - 1]]
        elif i and (i == n or shape not in ("columns", "rows", "grid")):
            m["exclude"] = regions[:i]
        item = layer(a, cuts[-1])
        if "stroke" in spec:
            m["inner_stroke"] = spec["stroke"]
        # Match the editor's decimal time base even at nonzero source offsets.
        duration = float(number(item["end"]) - number(item["start"]))
        if not Mask(m, duration).apply(canvas, 0).getbbox():
            raise ValueError(f"第 {i+1} 步没有新像素，检查重复区域、画幅和 fill")
        item["mask"] = m
        grade = pulse(values[i], spec.get("flash_frames", b-a), peak, b-a, fps, duration)
        if grade:
            item["effects"] = {"grade": grade}
        result.append(item)
    if cuts[-1] < frames:
        result.append(layer(cuts[-1], frames))
    return result

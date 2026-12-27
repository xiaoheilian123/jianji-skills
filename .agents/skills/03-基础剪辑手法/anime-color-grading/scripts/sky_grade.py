"""按光线与人物选择逐镜试色起点。常规分镜导出标准 RGB LUT，完整模式处理 BGR 原画。"""

import argparse
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator


@dataclass(frozen=True)
class Look:
    name: str
    skin: float | None = None
    saturation: float | None = None
    cold: float | None = None
    gold: float | None = None

    def __post_init__(self):
        if self.name not in profiles:
            raise ValueError(f"未知参考组 {self.name}")
        for field, upper in (("skin", 1), ("saturation", 3), ("cold", 2), ("gold", 2)):
            x = getattr(self, field)
            if x is not None and (type(x) not in (int, float) or not 0 <= x <= upper):
                raise ValueError(f"{field} 须在 0 至 {upper} 之间")


def write_cube(look, path):
    """Write a 33³ red-fastest RGB cube. Spatial correction cannot be baked into a LUT."""
    path = Path(path)
    if path.suffix.lower() != ".cube":
        raise ValueError("调色表使用 .cube 扩展名")
    # Internal axes R,G,B with BGR+gate values. Output B,G,R axes with RGB values.
    data = cube(look, standard=True)[..., 2::-1].transpose(2, 1, 0, 3)
    with path.open("x", encoding="utf-8") as stream:
        stream.write("LUT_3D_SIZE 33\n")
        np.savetxt(stream, np.clip(data.reshape(-1, 3) / 255, 0, 1), fmt="%.8f")


def main():
    parser = argparse.ArgumentParser(description="将一个镜头的参考色彩映射导出给 effects.grade.lut。")
    parser.add_argument("name", choices=profiles)
    parser.add_argument("output", type=Path)
    parser.add_argument("--skin", type=float, help="暖肤色保护 0–1")
    parser.add_argument("--saturation", type=float, help="色度系数 0–3")
    parser.add_argument("--cold", type=float, help="冷色分离 0–2")
    parser.add_argument("--gold", type=float, help="暖亮部 0–2")
    args = parser.parse_args()
    look = Look(args.name, args.skin, args.saturation, args.cold, args.gold)
    write_cube(look, args.output)
    print(args.output)


# 每个参数行依次是亮度映射、色度、冷色分离、亮部暖调、肤色保护、细节/纹理/空气透视。
axis = [0, 16, 40, 72, 112, 150, 188, 219, 240, 255]
profiles = {
    "雨幕": ([1, 10, 23, 50, 99, 154, 200, 232, 247, 255], 1.40, 1.10, 0.46, 0.97, 0.32, 0.30, 0.23),
    "初晴": ([1, 11, 26, 52, 94, 142, 202, 235, 248, 255], 1.48, 0.95, 0.72, 0.98, 0.34, 0.38, 0.33),
    "霞光": ([1, 12, 28, 52, 89, 142, 204, 235, 248, 255], 1.58, 0.95, 0.92, 0.10, 0.36, 0.44, 0.32),
    "对视": ([1, 11, 25, 54, 102, 153, 201, 232, 246, 255], 1.38, 0.74, 0.47, 1.0, 0.30, 0.25, 0.21),
    "落日": ([1, 12, 29, 58, 100, 156, 205, 232, 246, 255], 1.44, 0.74, 1.10, 0, 0.39, 0.38, 0.28),
    "日轮": ([1, 10, 28, 56, 101, 158, 200, 228, 243, 255], 1.32, 0.56, 0.88, 0, 0.33, 0.32, 0.23),
    "烟火": ([1, 15, 35, 70, 122, 166, 205, 230, 244, 255], 1.40, 0.74, 0.34, 0, 0.32, 0.30, 0.17),
    "雪灯": ([1, 11, 26, 50, 103, 159, 206, 233, 247, 255], 1.51, 1.13, 0.47, 0, 0.38, 0.32, 0.24),
    "呵气": ([1, 11, 26, 56, 110, 161, 205, 232, 247, 255], 1.39, 0.96, 0.40, 0.94, 0.33, 0.32, 0.23),
    "指环": ([1, 11, 24, 53, 105, 164, 209, 234, 247, 255], 1.43, 0.53, 0.88, 0.53, 0.29, 0.25, 0.17),
    "眼泪": ([1, 12, 28, 65, 121, 166, 205, 231, 246, 255], 1.48, 0.54, 0.80, 0.88, 0.33, 0.26, 0.14),
    "涟漪": ([1, 12, 28, 58, 101, 149, 201, 230, 246, 255], 1.28, 0.67, 0.22, 0.40, 0.26, 0.21, 0.12),
    "追赶": ([1, 11, 26, 56, 112, 160, 199, 226, 241, 255], 1.37, 0.80, 0.53, 0.99, 0.32, 0.29, 0.19),
    "晴空": ([1, 11, 26, 53, 94, 146, 197, 227, 243, 255], 1.31, 0.82, 0.25, 0.92, 0.34, 0.29, 0.21),
    "天台": ([1, 10, 24, 49, 90, 138, 200, 232, 246, 255], 1.43, 0.83, 0.52, 0.91, 0.34, 0.34, 0.28),
    "云柱": ([1, 11, 30, 67, 108, 151, 202, 232, 247, 255], 1.30, 0.79, 0.36, 0.05, 0.33, 0.34, 0.26),
    "深蓝": ([1, 11, 26, 59, 112, 157, 201, 232, 246, 255], 1.25, 0.76, 0.41, 0.96, 0.32, 0.27, 0.15),
    "草海": ([1, 11, 24, 54, 98, 141, 182, 221, 242, 255], 1.20, 0.43, 0.24, 0.98, 0.34, 0.33, 0.23),
    "相望": ([1, 12, 30, 63, 114, 160, 202, 231, 245, 255], 1.29, 0.49, 0.48, 1.0, 0.29, 0.25, 0.16),
    "云海": ([1, 11, 27, 58, 97, 142, 189, 222, 242, 255], 1.42, 0.79, 0.46, 0.87, 0.35, 0.35, 0.25),
    "地球": ([1, 12, 26, 55, 103, 159, 202, 231, 246, 255], 1.31, 0.83, 0.32, 0, 0.35, 0.38, 0.28),
    "降落": ([1, 10, 24, 49, 83, 131, 190, 228, 246, 255], 1.53, 0.95, 0.59, 0.55, 0.33, 0.36, 0.30),
    "雨光": ([1, 10, 22, 44, 84, 143, 205, 236, 248, 255], 1.46, 1.18, 0.97, 0.03, 0.34, 0.39, 0.33),
    "樱花": ([1, 11, 26, 54, 103, 160, 210, 235, 248, 255], 1.49, 0.72, 0.65, 0.10, 0.37, 0.39, 0.28),
    "重逢": ([1, 12, 27, 62, 119, 162, 204, 230, 246, 255], 1.44, 0.72, 0.62, 1.0, 0.29, 0.26, 0.17),
    "河岸": ([1, 12, 25, 52, 98, 156, 208, 233, 246, 255], 1.50, 0.65, 0.74, 0.62, 0.35, 0.37, 0.28),
}


def smooth(x, l, h):
    t = np.clip((x - l) / (h - l), 0, 1)
    return t * t * (3 - 2 * t)


def ease(x, lo, hi):
    return np.where(
        x < lo,
        lo * np.exp(np.minimum(0, (x - lo) / lo)),
        np.where(x > hi, 255 - (255 - hi) * np.exp(np.minimum(0, (hi - x) / (255 - hi))), x),
    )


@lru_cache(maxsize=32)
def cube(look, standard=False):
    name = look.name
    curve, sat, cold, gold, protect, *fine = profiles[name]
    if look.skin is not None:
        protect = look.skin
    if look.saturation is not None:
        sat = look.saturation
    if look.cold is not None:
        cold = look.cold
    if look.gold is not None:
        gold = look.gold
    # The original native kernel uses 8-code-value grid steps. .cube spans exactly 0–255.
    grid = np.linspace(0, 255 if standard else 256, 33, dtype=np.float32)
    r, g, b = np.meshgrid(grid, grid, grid, indexing="ij")
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    col = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    # 暖色只在人物镜按色相和亮度渐入保护。深阴影保留青蓝，靠近纸白时还原中性。
    warm = smooth(r - b, 0, 25) * smooth(r - g, -6, 10) * smooth(g - b, -25, 4)
    skin = protect * warm * smooth(y, 38, 112) * (1 - smooth(col, 80, 157))
    blue = smooth(b - r, 1, 47) * smooth(b - g, -6, 24)
    green = smooth(g - r, 0, 28) * smooth(g - b, 0, 26)
    clean = 1 - smooth(col, 42, 160)
    shadow = np.exp(-(((y - 94) / 77) ** 2)) * smooth(y, 3, 47) * (1 - skin)
    light = smooth(y, 116, 200) * (1 - smooth(y, 207, 254))
    mid = smooth(y, 15, 69) * (1 - smooth(y, 157, 234))
    lum = PchipInterpolator(axis, curve)(np.minimum(y, 255))
    skin_curve = np.interp(y, axis, [1, 12, 33, 71, 119, 159, 198, 227, 244, 254])
    lum += skin * (skin_curve - lum) * 0.90
    vibrance = 1 + (sat - 1) * (0.24 + 0.76 * clean)
    vibrance += 0.09 * blue * clean
    vibrance += (1 - smooth(col, 7, 46)) * 0.16
    vibrance += skin * (1.16 - vibrance) * 0.93
    # 收住靛蓝衣物和深色发梢的紫偏，让接近黑色的线稿保有纹理。
    vibrance = 1 + (vibrance - 1) * (0.34 + 0.66 * smooth(y, 35, 110))
    vibrance -= green * (0.32 if name == "草海" else 0.14)
    if name == "草海":
        lum -= green * 14
    if name in ("河岸", "重逢", "樱花", "雨光", "降落"):
        # 去除雨景偏黄绿的灰雾，浅色重心转向青蓝和淡粉。
        b = b + clean * mid * 6 * (1 - skin)
        g = g - clean * mid * 4 * (1 - skin)
    if name in ("初晴", "霞光", "雨幕", "落日", "日轮"):
        # 保留暖色反光和冷云间的色温差。
        r = r + light * warm * gold * 7 * (1 - skin)
        g = g - 3.7 * clean * (1 - skin) * mid
    if name == "雪灯":
        b += mid * 6 * clean
    if name == "眼泪":
        r += 3 * mid * clean
    if name == "草海":
        b += green * 14
    neutral = clean * (1 - 0.88 * skin)
    cool = shadow * cold * (0.18 + 0.82 * clean)
    hot = gold * light * (0.10 + 0.90 * warm) * (1 - 0.76 * skin)
    # 低饱和暖白轻收黄气，蓝色天空保持青蓝过渡。
    R = lum + (r - y) * vibrance - 7.5 * cool + 9 * hot + 2 * skin
    G = lum + (g - y) * vibrance + 0.4 * cool + 0.3 * hot + 3.8 * blue * mid - 3.2 * green * mid + 1.4 * skin
    B = lum + (b - y) * vibrance + 10.8 * cool - 6 * hot + 4 * blue * mid + 4 * light * neutral
    if name in ("霞光", "落日", "日轮"):
        R += 5 * warm * mid
        B -= 4 * warm * mid
    if name in ("晴空", "深蓝", "相望", "云柱", "云海", "地球", "天台", "涟漪"):
        B += 8 * blue * mid
        G += 4 * blue * mid
    if name in ("河岸", "重逢", "樱花", "雨光", "降落", "初晴", "雨幕", "落日", "霞光"):
        muted = (1 - smooth(y, 50, 142)) * clean
        G += muted * 4
        B -= muted * 3
    if name == "重逢":
        fill = smooth(r - b, 2, 21) * smooth(r - g, 0, 14) * np.exp(-(((y - 96) / 32) ** 2))
        R += 13 * fill
        G += 10 * fill
        B += 8 * fill
    if name == "眼泪":
        R += 3.5 * mid * clean
        G += 1.9 * mid * clean
    if name in ("初晴", "雨幕", "霞光", "落日"):
        # 受阳光照亮的云边和头发，保留暖金。人物眼白保留中性。
        rim = light * warm * (1 - 0.9 * skin)
        G += 2.2 * rim
        B -= 3 * rim
    gate = (0.18 + 0.82 * smooth(lum, 10, 51)) * (1 - 0.84 * smooth(lum, 196, 253)) * (1 - 0.38 * skin)
    return np.ascontiguousarray(
        np.stack([ease(B, 12, 240), ease(G, 12, 240), ease(R, 12, 240), gate], axis=-1), dtype="float32"
    )


if __name__ == "__main__":
    main()

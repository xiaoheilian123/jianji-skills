"""完整的同帧局部反差处理。使用随附的 grade.cpp 编译件，接受任意有效画幅。"""

import ctypes as ct
from pathlib import Path

import cv2 as cv
import numpy as np
from sky_grade import cube, profiles


def _weight(value):
    if type(value) not in (int, float) or not 0 <= value <= 1:
        raise ValueError("权重须在 0 到 1 之间")


class SkyGrade:
    """Process one clean BGR frame. Caller owns shot boundaries and masks."""

    def __init__(self, library):
        self._kernel = ct.CDLL(str(Path(library).resolve(strict=True))).grade
        self._kernel.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_int] + [ct.c_void_p] * 4 + [ct.c_float] * 3
        self._kernel.restype = None

    def apply(self, frame, look, *, strength=1.0, mask=None, towards=None, t=0.0):
        """Return a fresh frame. t is the incoming shot weight for an existing dissolve."""
        if (
            not isinstance(frame, np.ndarray)
            or frame.dtype != np.uint8
            or frame.ndim != 3
            or frame.shape[2] != 3
            or not 0 < frame.size // 3 <= 2147483647
        ):
            raise ValueError("需要非空 uint8 BGR 画面")
        if mask is not None and (
            not isinstance(mask, np.ndarray) or mask.dtype != np.uint8 or mask.shape != frame.shape[:2]
        ):
            raise ValueError("蒙版须为与画面同尺寸的单通道 uint8")
        _weight(strength)
        _weight(t)
        if towards is None and t:
            raise ValueError("叠化必须指定目标组")
        lut, amounts = cube(look), profiles[look.name][-3:]
        if towards is not None:
            lut = lut * (1 - t) + cube(towards) * t
            amounts = tuple(a * (1 - t) + b * t for a, b in zip(amounts, profiles[towards.name][-3:]))
        out = frame.copy(order="C")
        if not strength:
            return out
        h, w = frame.shape[:2]
        y = cv.cvtColor(out, cv.COLOR_BGR2GRAY)
        near = cv.GaussianBlur(y, (9, 9), 1.65)
        small = cv.resize(y, (max(1, w // 4), max(1, h // 4)), interpolation=cv.INTER_AREA)
        middle = cv.resize(cv.GaussianBlur(small, (13, 13), 2.22), (w, h))
        tiny = cv.resize(small, (max(1, w // 16), max(1, h // 16)), interpolation=cv.INTER_AREA)
        far = cv.resize(cv.GaussianBlur(tiny, (17, 17), 2.82), (w, h))
        if lut.dtype != np.float32 or lut.shape != (33, 33, 33, 4) or not lut.flags.c_contiguous:
            raise ValueError("需要连续的 33³ BGR 加细节权重表")
        self._kernel(
            out.ctypes.data,
            lut.ctypes.data,
            y.size,
            y.ctypes.data,
            near.ctypes.data,
            middle.ctypes.data,
            far.ctypes.data,
            *amounts
        )
        if mask is None:
            return out if strength == 1 else cv.addWeighted(frame, 1 - strength, out, strength, 0)
        weight = mask.astype(np.float32)[:, :, None] * (strength / 255)
        return np.rint(frame * (1 - weight) + out * weight).astype(np.uint8)

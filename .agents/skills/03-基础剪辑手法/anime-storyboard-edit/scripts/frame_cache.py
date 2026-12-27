"""Bound the raw pixels retained for repeated or out-of-order frame requests."""
import sys

GIB = 1 << 30
DEFAULT_BYTES = GIB
MAX_BYTES = 4 * GIB


def _available_bytes():
    if sys.platform != "win32":
        return None
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32),
                    ("total", ctypes.c_uint64), ("available", ctypes.c_uint64),
                    ("remaining_fields", ctypes.c_uint64 * 5)]

    status = MemoryStatus()
    status.length = ctypes.sizeof(status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise ctypes.WinError()
    return status.available


def ordered_frames(order, frame_bytes, open_batch, *, budget_bytes=DEFAULT_BYTES):
    """Yield fixed-size bytes in output order. Assign concurrent readers shares of one budget.

    open_batch(sorted_indices) must open a buffered stream of just those frames,
    in ascending order, with the same source and time origin for every batch.
    """
    if type(budget_bytes) is not int or not 0 < budget_bytes <= MAX_BYTES:
        raise ValueError("帧缓存预算须为正整数字节，最高 4 GiB")
    if type(frame_bytes) is not int or not 0 < frame_bytes <= budget_bytes:
        raise ValueError("单帧字节数须为正整数且不能超过本路缓存预算")

    start = 0
    while start < len(order):
        limit = budget_bytes
        available = _available_bytes()
        if available is not None and available < 6 * GIB:
            limit = max(frame_bytes, min(limit // 2, available // 8))
        capacity = limit // frame_bytes
        stop = start
        indices = set()
        while stop < len(order):
            index = order[stop]
            if len(indices) == capacity and index not in indices:
                break
            indices.add(index)
            stop += 1

        selected = sorted(indices)
        cache = {}
        with open_batch(selected) as stream:
            for index in selected:
                cache[index] = stream.read(frame_bytes)
                if len(cache[index]) != frame_bytes:
                    raise ValueError(f"第 {index} 帧解码不完整，请检查源区间和素材末帧")
            if stream.read(1):
                raise ValueError("解码数据超过请求帧数")
        for pos in range(start, stop):
            yield cache[order[pos]]
        cache.clear()
        start = stop

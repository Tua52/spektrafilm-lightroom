"""RAM estimation so large renders are tiled (see tiled.py) instead of being killed by the OS.

spektrafilm works in float64 on the whole image; with the enlarger/scanner LUTs enabled the
measured peak is about 0.6 GB per processed megapixel (6 MP: 4.3 GB, 24 MP: 15.6 GB).
Without the LUTs a single spectral array needs 81 values per pixel (12 MP: 7.2 GB).
"""
from __future__ import annotations

import math
import os
import re
import subprocess
import sys

GB = 1024 ** 3
BASE_GB = 0.8              # interpreter, numba, profiles
PER_PROCESSED_MP_GB = 0.6  # simulation working set (LUT mode)
PER_INPUT_MP_GB = 0.05     # the full-size float64 input kept alive during simulate()
PER_TILED_IMAGE_MP_GB = 0.04  # tiled render: two full-size float32 buffers + slack
SAFETY = 1.1
MIN_FACTOR = 0.1
BUDGET_SHARE = 0.7
ENV_LIMIT = "SPEKTRAFILM_LR_MAX_MEMORY_GB"


def available_gb() -> float | None:
    """Memory that can be used without swapping heavily; None if unknown."""
    try:
        import psutil  # optional
        return psutil.virtual_memory().available / GB
    except Exception:  # noqa: BLE001
        pass
    try:
        if sys.platform == "win32":
            import ctypes

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            stat = MEMORYSTATUSEX()
            stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):
                return stat.ullAvailPhys / GB
        elif sys.platform == "darwin":
            out = subprocess.run(["vm_stat"], capture_output=True, text=True, timeout=5).stdout
            page = int(re.search(r"page size of (\d+)", out).group(1))
            pages = 0
            for key in ("Pages free", "Pages inactive", "Pages speculative", "Pages purgeable"):
                m = re.search(rf"{key}:\s+(\d+)", out)
                if m:
                    pages += int(m.group(1))
            return pages * page / GB
        else:
            with open("/proc/meminfo", encoding="ascii") as fh:
                m = re.search(r"MemAvailable:\s+(\d+) kB", fh.read())
            if m:
                return int(m.group(1)) / 1024 ** 2
    except Exception:  # noqa: BLE001
        pass
    return None


def budget_gb() -> float | None:
    env = os.environ.get(ENV_LIMIT)
    if env:
        try:
            return float(env)
        except ValueError:
            pass
    avail = available_gb()
    # Lightroom keeps allocating while we render, so leave it a generous share.
    return None if avail is None else BUDGET_SHARE * avail


def estimate_gb(width: int, height: int, factor: float) -> float:
    mp = width * height / 1e6
    return SAFETY * (BASE_GB + PER_INPUT_MP_GB * mp + PER_PROCESSED_MP_GB * mp * factor * factor)


def fit_factor(width: int, height: int, factor: float, budget: float | None) -> float:
    """Largest linear scale factor (<= ``factor``) whose estimated peak fits ``budget``.

    Raises MemoryError if even MIN_FACTOR does not fit.
    """
    if budget is None or estimate_gb(width, height, factor) <= budget:
        return factor
    mp = width * height / 1e6
    room = budget / SAFETY - BASE_GB - PER_INPUT_MP_GB * mp
    fitted = math.sqrt(room / (PER_PROCESSED_MP_GB * mp)) if room > 0 else 0.0
    fitted = math.floor(min(fitted, factor) * 100) / 100
    if fitted < MIN_FACTOR:
        raise MemoryError(f"not enough free memory: {budget:.1f} GB usable, "
                          f"{estimate_gb(width, height, MIN_FACTOR):.1f} GB needed even at "
                          f"{int(MIN_FACTOR * 100)}% size")
    return fitted

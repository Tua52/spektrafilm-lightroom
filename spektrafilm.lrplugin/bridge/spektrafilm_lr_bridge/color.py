"""Adobe rendering helpers: gamma 1.8 (ROMM) encoding and the ACR3 default tone curve.

The ACR3 tone-curve table is part of the Adobe DNG SDK and is not
redistributed here; it is downloaded on first use (or read from a
user-supplied ``dng_render.cpp``) and cached as JSON.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request
from pathlib import Path

import numpy as np

DNG_RENDER_URL = (
    "https://raw.githubusercontent.com/hfiguiere/dng_sdk/master/dng_sdk/source/dng_render.cpp"
)

# dng_function_GammaEncode_1_8 (DNG SDK): Hermite toe below X1, pure power above.
_G18_X1 = 8.2118790552e-4
_G18_Y1 = 0.019310851
_G18_S0 = 32.0
_G18_S1 = 13.064306598


def _hermite(x, x0, y0, s0, x1, y1, s1):
    a = x1 - x0
    t = (x - x0) / a
    t2 = t * t
    t3 = t2 * t
    return (y0 * (2 * t3 - 3 * t2 + 1) + a * s0 * (t3 - 2 * t2 + t)
            + y1 * (-2 * t3 + 3 * t2) + a * s1 * (t3 - t2))


def gamma18_encode(x: np.ndarray) -> np.ndarray:
    x = np.clip(np.asarray(x, dtype=np.float64), 0.0, None)
    toe = _hermite(x, 0.0, 0.0, _G18_S0, _G18_X1, _G18_Y1, _G18_S1)
    return np.where(x < _G18_X1, toe, np.power(x, 1.0 / 1.8))


_TOE_X = np.linspace(0.0, _G18_X1, 4097)
_TOE_Y = _hermite(_TOE_X, 0.0, 0.0, _G18_S0, _G18_X1, _G18_Y1, _G18_S1)


def gamma18_decode(y: np.ndarray) -> np.ndarray:
    y = np.clip(np.asarray(y, dtype=np.float64), 0.0, None)
    return np.where(y < _G18_Y1, np.interp(y, _TOE_Y, _TOE_X), np.power(y, 1.8))


def parse_acr3_table(cpp_source: str) -> list[float]:
    m = re.search(r"dng_tone_curve_acr3_default::Evaluate\s*\(.*?kTable\s*\[\]\s*=\s*\{(.*?)\}",
                  cpp_source, re.S)
    if not m:
        raise ValueError("ACR3 tone curve table not found in dng_render.cpp")
    values = [float(v) for v in re.findall(r"[-+]?\d*\.\d+(?:[eE][-+]?\d+)?", m.group(1))]
    if len(values) != 1025:
        raise ValueError(f"unexpected ACR3 table length {len(values)}")
    return values


def default_cache_dir() -> Path:
    env = os.environ.get("SPEKTRAFILM_LR_DATA")
    if env:
        return Path(env)
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", Path.home())) / "spektrafilm-lr"
    return Path.home() / "Library" / "Application Support" / "spektrafilm-lr"


def load_acr3_table(source: str | None = None, cache_dir: Path | None = None) -> np.ndarray:
    """Return the 1025-entry ACR3 table. ``source`` may be a local dng_render.cpp path."""
    cache = (cache_dir or default_cache_dir()) / "acr3_tone_curve.json"
    if source:
        values = parse_acr3_table(Path(source).read_text(encoding="utf-8", errors="replace"))
    elif cache.exists():
        values = json.loads(cache.read_text(encoding="utf-8"))
    else:
        with urllib.request.urlopen(DNG_RENDER_URL, timeout=60) as resp:
            values = parse_acr3_table(resp.read().decode("utf-8", errors="replace"))
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(values), encoding="utf-8")
    return np.asarray(values, dtype=np.float64)


class ToneCurve:
    def __init__(self, table: np.ndarray):
        self.x = np.linspace(0.0, 1.0, len(table))
        self.y = np.asarray(table, dtype=np.float64)

    def forward(self, v):
        return np.interp(np.clip(v, 0.0, 1.0), self.x, self.y)

    def inverse(self, v):
        return np.interp(np.clip(v, 0.0, 1.0), self.y, self.x)

    def apply_rgb_tone(self, rgb: np.ndarray, inverse: bool = False) -> np.ndarray:
        """Adobe "RGBTone": curve on max/min channel, middle keeps its relative position."""
        f = self.inverse if inverse else self.forward
        rgb = np.asarray(rgb, dtype=np.float64)
        hi = rgb.max(axis=-1, keepdims=True)
        lo = rgb.min(axis=-1, keepdims=True)
        hi2, lo2 = f(hi), f(lo)
        span = hi - lo
        ratio = np.where(span > 0, (rgb - lo) / np.where(span > 0, span, 1.0), 0.0)
        return lo2 + ratio * (hi2 - lo2)


# CIE L* 50 relative luminance.
MID_GRAY_Y = 0.18418652995433197


def adobe_mid_gray_gain(curve: ToneCurve, target: float = 0.184) -> float:
    """Gain mapping the scene value Adobe renders at L*50 onto spektrafilm's 18.4 % gray."""
    return float(target / curve.inverse(MID_GRAY_Y))


def adobe_rendered_to_scene(img: np.ndarray, curve: ToneCurve | None, gain: float | None = None) -> np.ndarray:
    """ProPhoto gamma-1.8 rendered pixels -> approximately scene-linear ProPhoto."""
    lin = gamma18_decode(img)
    if curve is None:
        return lin
    lin = curve.apply_rgb_tone(np.clip(lin, 0.0, 1.0), inverse=True)
    return lin * (adobe_mid_gray_gain(curve) if gain is None else gain)

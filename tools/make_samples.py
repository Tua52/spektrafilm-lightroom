"""Render the README sample images (docs/img/samples/*.jpg) with the same parameter mapping as the plugin.

    python tools/make_samples.py [--image <linear ProPhoto TIFF>] [--size 480]

Default input: the upstream test image ``img/test/portrait_leaves_32bit_linear_prophoto_rgb.tif``
from a spektrafilm checkout next to this repository (``../spektrafilm``).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "spektrafilm.lrplugin" / "bridge"))

from spektrafilm_lr_bridge.params_map import build_params  # noqa: E402

OUT = ROOT / "docs" / "img" / "samples"
DEFAULT_IMAGE = ROOT.parent / "spektrafilm" / "img" / "test" / "portrait_leaves_32bit_linear_prophoto_rgb.tif"

SAMPLES = {
    "kodak_portra_400": {"film": "kodak_portra_400"},
    "kodak_ektar_100": {"film": "kodak_ektar_100"},
    "kodak_gold_200": {"film": "kodak_gold_200"},
    "fujifilm_pro_400h": {"film": "fujifilm_pro_400h"},
    "kodak_vision3_500t": {"film": "kodak_vision3_500t"},
    "fujifilm_velvia_100": {"film": "fujifilm_velvia_100"},
    "kodak_kodachrome_64": {"film": "kodak_kodachrome_64"},
    "portra_400_negative_scan": {"film": "kodak_portra_400", "overrides": {"io.scan_film": True}},
    "portra_400_warm_print": {"film": "kodak_portra_400",
                              "overrides": {"enlarger.y_filter_shift": -6, "enlarger.m_filter_shift": -2}},
    "portra_400_overexposed": {"film": "kodak_portra_400", "overrides": {"camera.exposure_compensation_ev": 2.0}},
    "vision3_500t_pro_mist": {"film": "kodak_vision3_500t",
                              "overrides": {"camera.diffusion_filter.active": True,
                                            "camera.diffusion_filter.strength": 0.5}},
}


def resize(img: np.ndarray, size: int) -> np.ndarray:
    """Box-downscale (linear data, so plain averaging is correct)."""
    step = max(1, int(np.floor(max(img.shape[:2]) / size)))
    h, w = (img.shape[0] // step) * step, (img.shape[1] // step) * step
    return img[:h, :w].reshape(h // step, step, w // step, step, 3).mean(axis=(1, 3))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--image", type=Path, default=DEFAULT_IMAGE)
    ap.add_argument("--size", type=int, default=480)
    ap.add_argument("--only", nargs="*")
    args = ap.parse_args()

    from PIL import Image
    from spektrafilm import simulate
    from spektrafilm.utils.io import load_image_oiio

    src = resize(load_image_oiio(str(args.image))[..., :3].astype(np.float64), args.size)
    OUT.mkdir(parents=True, exist_ok=True)

    import colour  # reference: plain sRGB conversion of the input (geometric-mean exposure), no film
    lin = colour.RGB_to_RGB(src, "ProPhoto RGB", "sRGB")
    lum = lin @ np.array([0.2126, 0.7152, 0.0722])
    ref = colour.cctf_encoding(np.clip(lin * 0.09 / np.exp(np.log(np.clip(lum, 1e-4, None)).mean()), 0, 1))
    Image.fromarray((np.clip(ref, 0, 1) * 255 + 0.5).astype(np.uint8)).save(OUT / "original.jpg", quality=88)

    for name, spec in SAMPLES.items():
        if args.only and name not in args.only:
            continue
        t = time.time()
        params = build_params(spec)
        out = np.clip(simulate(src, params), 0, 1)
        Image.fromarray((out * 255 + 0.5).astype(np.uint8)).save(OUT / f"{name}.jpg", quality=88)
        print(f"{name}: {time.time() - t:.1f}s")


if __name__ == "__main__":
    main()


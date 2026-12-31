"""Small, fast previews for the plugin dialogs.

One ``preview-serve`` process runs while a dialog is open, so Python start-up and the
numba JIT are paid once. The plugin drops ``request-<seq>.json`` files into the folder;
only the newest one is rendered, the result is written as ``preview-<seq>.jpg`` and
announced in ``status.json``. The process exits when ``stop`` appears or after an idle
timeout.

request::

    {
      "seq": 3,
      "mode": "render" | "profile",
      "input": "thumb.jpg",               # sRGB JPEG from Lightroom, or the original file when
                                          # Lightroom gives no thumbnail (raw -> embedded JPEG)
      "input_mode": "tiff" | "raw",        # raw: "input" is the original raw file
      "input_transform": "adobe_inverse" | "linear" | "none",
      "raw": {...},
      "size": 480,
      "params": {"film": ..., "print": ..., "overrides": {...}, "advanced": "..."},
      "match_mid_gray": true, "identity": false   # profile mode
    }
"""
from __future__ import annotations

import gc
import json
import math
import os
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np

from . import color, params_map
from .protocol import write_json_atomic

DEFAULT_SIZE = 480
IDLE_TIMEOUT_S = 15 * 60
POLL_S = 0.15
KEEP_OUTPUTS = 3


def box_downscale(img: np.ndarray, size: int) -> np.ndarray:
    """Downscale so the long edge is exactly ``size`` pixels (never upscales)."""
    h, w = img.shape[:2]
    if max(h, w) <= size:
        return img
    k = max(h, w) // size
    if k > 1:  # cheap area average first, keeps memory low for big raw files
        h2, w2 = h // k, w // k
        img = img[:h2 * k, :w2 * k].reshape(h2, k, w2, k, -1).mean(axis=(1, 3))
        h, w = h2, w2
    if max(h, w) > size:
        import OpenImageIO as oiio

        s = size / max(h, w)
        tw, th = max(1, round(w * s)), max(1, round(h * s))
        buf = oiio.ImageBufAlgo.resize(oiio.ImageBuf(np.ascontiguousarray(img, dtype=np.float32)),
                                       roi=oiio.ROI(0, tw, 0, th, 0, 1, 0, img.shape[2]))
        img = buf.get_pixels(oiio.FLOAT).reshape(th, tw, -1).astype(np.float64)
    return img


def srgb_to_prophoto_rendered(img: np.ndarray) -> np.ndarray:
    """Display-referred sRGB (encoded) -> ProPhoto gamma-1.8, the encoding of the LR export."""
    import colour

    lin = colour.RGB_to_RGB(np.clip(img, 0.0, 1.0), "sRGB", "ProPhoto RGB", apply_cctf_decoding=True)
    return color.gamma18_encode(np.clip(lin, 0.0, 1.0))


def prophoto_linear_to_srgb(img: np.ndarray) -> np.ndarray:
    import colour

    return np.clip(colour.RGB_to_RGB(np.clip(img, 0.0, None), "ProPhoto RGB", "sRGB",
                                     apply_cctf_encoding=True), 0.0, 1.0)


def _load_raw_small(path: str, raw: dict[str, Any]) -> np.ndarray:
    """Scene-linear ProPhoto from a raw file, demosaiced at half size to keep memory low."""
    from spektrafilm.utils import raw_file_processor as rfp

    original = getattr(rfp, "_postprocess_params", None)

    def half_size(*args, **kwargs):
        params, *rest = original(*args, **kwargs)
        return ({**params, "half_size": True}, *rest)

    if callable(original):
        rfp._postprocess_params = half_size
    try:
        img = rfp.load_and_process_raw_file(
            path, white_balance=raw.get("white_balance", "as_shot"), temperature=raw.get("temperature"),
            tint=raw.get("tint"), lens_correction=bool(raw.get("lens_correction", False)),
            output_colorspace="ProPhoto RGB", output_cctf_encoding=False)
    finally:
        if callable(original):
            rfp._postprocess_params = original
    return np.asarray(img, dtype=np.float32)


RAW_EXTENSIONS = {
    ".3fr", ".arw", ".cr2", ".cr3", ".crw", ".dcr", ".dng", ".erf", ".fff", ".iiq", ".k25", ".kdc",
    ".mef", ".mos", ".mrw", ".nef", ".nrw", ".orf", ".pef", ".raf", ".raw", ".rw2", ".rwl", ".sr2",
    ".srf", ".srw", ".x3f",
}
_RAW_FLIP_ROT90 = {3: 2, 5: 1, 6: 3}  # libraw "flip" -> np.rot90 k


def _load_display_small(path: str, size: int, scratch: Path) -> np.ndarray:
    """Display-referred sRGB pixels (long edge <= size) from any supported file.

    Raw files use the embedded camera JPEG (fast) or a half-size demosaic as fallback.
    """
    from spektrafilm.utils.io import load_image_oiio

    if Path(path).suffix.lower() not in RAW_EXTENSIONS:
        return box_downscale(load_image_oiio(path)[..., :3], size)
    import rawpy

    with rawpy.imread(path) as raw:
        flip = int(getattr(raw.sizes, "flip", 0) or 0)
        img = None
        try:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                tmp = scratch / "embedded.jpg"
                tmp.write_bytes(thumb.data)
                try:
                    img = load_image_oiio(str(tmp))[..., :3]
                finally:
                    tmp.unlink(missing_ok=True)
            elif thumb.format == rawpy.ThumbFormat.BITMAP:
                img = np.asarray(thumb.data, dtype=np.float32)[..., :3] / 255.0
        except (rawpy.LibRawError, OSError, ValueError):
            img = None
        if img is None:
            rgb = raw.postprocess(half_size=True, output_bps=16, use_camera_wb=True, no_auto_bright=False)
            return box_downscale(rgb.astype(np.float32) / 65535.0, size)
    img = box_downscale(img, size)
    if flip in _RAW_FLIP_ROT90:
        img = np.rot90(img, _RAW_FLIP_ROT90[flip])
    return np.ascontiguousarray(img)


class PreviewEngine:
    def __init__(self, curve_source: str | None = None):
        self._curve_source = curve_source
        self._curve = None
        self._inputs: dict[str, np.ndarray] = {}
        self.scratch = Path(".")
        self.source_display: np.ndarray | None = None  # set when a new source was loaded
        self._calibration: dict[str, tuple[float, float]] = {}

    @property
    def curve(self) -> color.ToneCurve:
        if self._curve is None:
            self._curve = color.ToneCurve(color.load_acr3_table(self._curve_source))
        return self._curve

    def _source(self, req: dict[str, Any]) -> np.ndarray:
        """ProPhoto gamma-1.8 'LR rendered' pixels (tiff) or scene-linear ProPhoto (raw), small."""
        size = int(req.get("size") or DEFAULT_SIZE)
        mode = req.get("input_mode", "tiff")
        path = str(req["input"])
        key = json.dumps([path, mode, req.get("raw"), size, os.path.getmtime(path)], sort_keys=True)
        if key not in self._inputs:
            if mode == "raw":
                img = box_downscale(_load_raw_small(path, req.get("raw") or {}), size)
                self.source_display = prophoto_linear_to_srgb(img)
            else:
                display = _load_display_small(path, size, self.scratch)
                self.source_display = np.clip(display, 0.0, 1.0)
                img = srgb_to_prophoto_rendered(display)
            self._inputs = {key: np.ascontiguousarray(img, dtype=np.float64)}
        return self._inputs[key]

    def _scene(self, req: dict[str, Any]) -> np.ndarray:
        img = self._source(req)
        if req.get("input_mode", "tiff") == "raw":
            return img
        transform = req.get("input_transform", "adobe_inverse")
        if transform == "adobe_inverse":
            return color.adobe_rendered_to_scene(img, self.curve)
        if transform == "linear":
            return color.gamma18_decode(img)
        return img

    def render(self, req: dict[str, Any]) -> np.ndarray:
        """Display-ready sRGB (encoded) image."""
        if req.get("mode") == "profile":
            return self._profile(req)
        from spektrafilm import simulate

        from .render import RENDER_DEFAULTS

        params = params_map.build_params(req.get("params") or {}, RENDER_DEFAULTS)
        params.io.upscale_factor = 1.0
        params.io.input_color_space = "ProPhoto RGB"
        params.io.input_cctf_decoding = False
        params.io.output_color_space = "sRGB"
        params.io.output_cctf_encoding = True
        return np.clip(simulate(self._scene(req), params), 0.0, 1.0)

    def _profile(self, req: dict[str, Any]) -> np.ndarray:
        """What the baked creative profile does to Adobe-rendered pixels (without table sampling)."""
        from .adobe_profile import _lut_params, _simulate_flat, calibrate

        rendered = self._source({**req, "input_mode": "tiff"})
        if req.get("identity"):
            return prophoto_linear_to_srgb(color.gamma18_decode(rendered))
        spec = req.get("params") or {}
        match = bool(req.get("match_mid_gray", True))
        params = _lut_params(spec)
        key = json.dumps([spec, match], sort_keys=True)
        if key not in self._calibration:
            white_scale, gain_ev, _ = calibrate(params, match)
            self._calibration = {key: (white_scale, gain_ev)}
        white_scale, gain_ev = self._calibration[key]
        scene = color.adobe_rendered_to_scene(rendered, self.curve) * 2.0 ** gain_ev
        return prophoto_linear_to_srgb(_simulate_flat(scene, params) * white_scale)


def _latest_request(folder: Path) -> dict[str, Any] | None:
    files = sorted(folder.glob("request-*.json"), key=lambda p: int(p.stem.split("-")[1]))
    if not files:
        return None
    req = None
    try:
        req = json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None  # still being written; try again next poll
    for f in files:
        try:
            f.unlink()
        except OSError:
            pass
    return req


def serve(folder: str, curve_source: str | None = None, idle_timeout: float = IDLE_TIMEOUT_S) -> int:
    from spektrafilm.utils.io import save_image_oiio

    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    status_file = str(root / "status.json")
    engine = PreviewEngine(curve_source)
    engine.scratch = root
    before: str | None = None
    write_json_atomic(status_file, {"state": "ready", "seq": 0, "pid": os.getpid()})
    last = time.time()
    outputs: list[Path] = []
    while not (root / "stop").exists():
        req = _latest_request(root)
        if req is None:
            if time.time() - last > idle_timeout:
                break
            time.sleep(POLL_S)
            continue
        last = time.time()
        seq = int(req.get("seq") or 0)
        write_json_atomic(status_file, {"state": "rendering", "seq": seq})
        try:
            img = engine.render(req)
            if engine.source_display is not None:
                src = root / f"source-{seq}.jpg"
                save_image_oiio(str(src), engine.source_display, 8, color_space="sRGB", cctf_encoding=True)
                engine.source_display = None
                if before:
                    Path(before).unlink(missing_ok=True)
                before = str(src)
            out = root / f"preview-{seq}.jpg"
            save_image_oiio(str(out), img, 8, color_space="sRGB", cctf_encoding=True)
            outputs.append(out)
            for old in outputs[:-KEEP_OUTPUTS]:
                old.unlink(missing_ok=True)
            outputs = outputs[-KEEP_OUTPUTS:]
            write_json_atomic(status_file, {"state": "done", "seq": seq, "ok": True, "output": str(out), "before": before,
                                            "seconds": round(time.time() - last, 2)})
        except Exception as exc:  # noqa: BLE001 - shown in the dialog
            write_json_atomic(status_file, {"state": "done", "seq": seq, "ok": False,
                                            "error": f"{type(exc).__name__}: {exc}",
                                            "trace": traceback.format_exc()})
        gc.collect()
    write_json_atomic(status_file, {"state": "stopped"})
    return 0

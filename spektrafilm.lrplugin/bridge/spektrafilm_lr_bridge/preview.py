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
      "size": 480,                        # 480 = fast, 1440 = detailed quality
      "params": {"film": ..., "print": ..., "overrides": {...}, "advanced": "..."},
      "match_mid_gray": true, "identity": false,  # profile mode
      "zoom": 1.0, "pan_x": 0.5, "pan_y": 0.5,    # view-only crop of the finished preview
      "before_zoom": 1.0, "before_pan_x": 0.5, "before_pan_y": 0.5,
                                                   # optional independent Original view;
                                                   # defaults to the Result view
      "lr_orientation": "AB"|"BC"|"CD"|"DA",        # Lightroom catalog orientation
      "input_from_lr": true,                       # "input" is a Lightroom-rendered thumbnail
      "force": true                               # ignore the full-frame cache and render again
    }

``zoom``/``pan_*`` only crop the already rendered preview, so changing them does not run
the simulation again. ``pan_x``/``pan_y`` are the crop centre as a 0..1 fraction.
``before_zoom``/``before_pan_*`` do the same for the Original panel; when omitted it
shares the Result view, which keeps synchronized navigation the default.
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
MAX_ZOOM = 16.0  # 4x actual pixels for the 1440 px detailed preview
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


def zoom_view(img: np.ndarray, zoom: float | None = 1.0, pan_x: float | None = 0.5,
              pan_y: float | None = 0.5) -> np.ndarray:
    """Crop a detail view from a finished preview (no re-render, no upscaling)."""
    try:
        z = float(zoom or 1.0)
    except (TypeError, ValueError):
        z = 1.0
    if not math.isfinite(z) or z <= 1.0001:
        return img
    z = min(z, MAX_ZOOM)
    h, w = img.shape[:2]
    cw = max(1, min(w, int(round(w / z))))
    ch = max(1, min(h, int(round(h / z))))

    def centre(value, limit, size):
        try:
            value = float(value)
        except (TypeError, ValueError):
            value = 0.5
        if not math.isfinite(value):
            value = 0.5
        value = min(max(value, 0.0), 1.0)
        if size >= limit:
            return 0.5
        half = size / (2 * limit)
        return min(max(value, half), 1 - half)

    cx = centre(pan_x, w, cw)
    cy = centre(pan_y, h, ch)
    x0 = int(round(cx * w - cw / 2))
    y0 = int(round(cy * h - ch / 2))
    x0 = min(max(x0, 0), w - cw)
    y0 = min(max(y0, 0), h - ch)
    return np.ascontiguousarray(img[y0:y0 + ch, x0:x0 + cw])


def read_exif_orientation(path: str | os.PathLike[str]) -> int:
    """EXIF orientation (1..8) of an image file; 1 when absent or unreadable."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            value = im.getexif().get(0x0112)
            if value in (None, 1):
                try:
                    value = im.tag_v2.get(274)
                except Exception:  # noqa: BLE001 - not every format exposes tag_v2
                    pass
            value = int(value or 1)
            return value if 1 <= value <= 8 else 1
    except Exception:  # noqa: BLE001 - a missing EXIF block is normal
        return 1


def apply_exif_orientation(img: np.ndarray, orientation: int | None) -> np.ndarray:
    """Apply an EXIF orientation tag to a numpy image (same result as exif_transpose)."""
    o = int(orientation or 1)
    if o == 2:
        return np.ascontiguousarray(np.fliplr(img))
    if o == 3:
        return np.ascontiguousarray(np.rot90(img, 2))
    if o == 4:
        return np.ascontiguousarray(np.flipud(img))
    if o == 5:
        return np.ascontiguousarray(np.transpose(img, (1, 0, 2)))
    if o == 6:
        return np.ascontiguousarray(np.rot90(img, -1))
    if o == 7:
        return np.ascontiguousarray(np.rot90(np.transpose(img, (1, 0, 2)), 2))
    if o == 8:
        return np.ascontiguousarray(np.rot90(img, 1))
    return img


_LR_ORIENTATION_EXIF = {"AB": 1, "BC": 6, "CD": 3, "DA": 8}
_EXIF_ROTATION_CW = {1: 0, 3: 180, 6: 90, 8: 270}
_RAW_FLIP_ROTATION_CW = {3: 180, 5: 270, 6: 90}


def lr_orientation_exif(code: str | None) -> int | None:
    """Lightroom's two-letter catalog orientation -> EXIF orientation (1/3/6/8)."""
    if not code:
        return None
    return _LR_ORIENTATION_EXIF.get(str(code).upper())


def exif_rotation_degrees(orientation: int | None) -> int:
    """Clockwise rotation (0/90/180/270) of an EXIF orientation."""
    return _EXIF_ROTATION_CW.get(int(orientation or 1), 0)


def rotate_cw(img: np.ndarray, degrees: int) -> np.ndarray:
    d = int(degrees) % 360
    if d == 90:
        return np.ascontiguousarray(np.rot90(img, -1))
    if d == 180:
        return np.ascontiguousarray(np.rot90(img, 2))
    if d == 270:
        return np.ascontiguousarray(np.rot90(img, 1))
    return img


def _raw_file_flip(path: str) -> int:
    """LibRaw camera flip value for a raw file (0 when it cannot be read)."""
    try:
        import rawpy

        with rawpy.imread(path) as raw:
            return int(getattr(raw.sizes, "flip", 0) or 0)
    except Exception:  # noqa: BLE001 - orientation correction is best effort
        return 0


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


def _load_display_small(path: str, size: int, scratch: Path, target_orientation: int | None = None,
                        assume_unoriented: bool = False) -> np.ndarray:
    """Display-referred sRGB pixels (long edge <= size) from any supported file.

    Raw files use the embedded camera JPEG (fast) or a half-size demosaic as fallback.
    """
    from spektrafilm.utils.io import load_image_oiio

    if Path(path).suffix.lower() not in RAW_EXTENSIONS:
        img = box_downscale(load_image_oiio(path)[..., :3], size)
        # OIIO reads pixels as stored. Lightroom's JPEG thumbnails and camera JPEGs can
        # carry the rotation in EXIF instead, so apply it explicitly.
        source = 1 if assume_unoriented else read_exif_orientation(path)
        img = apply_exif_orientation(img, source)
        if target_orientation is not None:
            img = rotate_cw(img, (exif_rotation_degrees(target_orientation)
                                  - exif_rotation_degrees(source)) % 360)
        return img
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
            img = box_downscale(rgb.astype(np.float32) / 65535.0, size)
            if target_orientation is not None:
                img = rotate_cw(img, (exif_rotation_degrees(target_orientation)
                                      - _RAW_FLIP_ROTATION_CW.get(flip, 0)) % 360)
            return img
    img = box_downscale(img, size)
    if flip in _RAW_FLIP_ROT90:
        img = np.rot90(img, _RAW_FLIP_ROT90[flip])
    if target_orientation is not None:
        img = rotate_cw(img, (exif_rotation_degrees(target_orientation)
                              - _RAW_FLIP_ROTATION_CW.get(flip, 0)) % 360)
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
        target = lr_orientation_exif(req.get("lr_orientation"))
        from_lr = bool(req.get("input_from_lr"))
        key = json.dumps([path, mode, req.get("raw"), size, os.path.getmtime(path), target, from_lr],
                         sort_keys=True)
        if key not in self._inputs:
            if mode == "raw":
                img = box_downscale(_load_raw_small(path, req.get("raw") or {}), size)
                if target is not None:
                    # rawpy already applies the camera orientation; only rotate the
                    # difference to Lightroom's catalog orientation (manual rotations).
                    img = rotate_cw(img, (exif_rotation_degrees(target)
                                          - _RAW_FLIP_ROTATION_CW.get(_raw_file_flip(path), 0)) % 360)
                self.source_display = prophoto_linear_to_srgb(img)
            else:
                display = _load_display_small(path, size, self.scratch, target_orientation=target,
                                              assume_unoriented=from_lr and target is not None)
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
    cached_key: str | None = None
    cached_img = None
    cached_before = None
    cached_before_key: str | None = None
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
            view_fields = {"seq", "zoom", "pan_x", "pan_y", "before_zoom", "before_pan_x",
                           "before_pan_y", "force", "before_input"}
            render_key = json.dumps({k: v for k, v in req.items() if k not in view_fields},
                                    sort_keys=True, default=str)
            render_changed = bool(req.get("force")) or cached_img is None or render_key != cached_key
            if render_changed:
                cached_img = engine.render(req)
                cached_key = render_key
            size = int(req.get("size") or DEFAULT_SIZE)
            before_input = req.get("before_input")
            before_mtime = None
            if before_input:
                try:
                    before_mtime = os.path.getmtime(before_input)
                except OSError:
                    before_input = None
            before_key = json.dumps([before_input, before_mtime, size], default=str)
            if render_changed or cached_before is None or before_key != cached_before_key:
                loaded = None
                if before_input:
                    try:
                        target = lr_orientation_exif(req.get("lr_orientation"))
                        if target is not None:
                            loaded = _load_display_small(before_input, size, root,
                                                         target_orientation=target, assume_unoriented=True)
                        else:
                            loaded = _load_display_small(before_input, size, root)
                    except Exception:  # noqa: BLE001 - fall back to the engine's source view
                        loaded = None
                cached_before = loaded if loaded is not None else engine.source_display
                cached_before_key = before_key
            zoom = req.get("zoom") or 1.0
            pan_x, pan_y = req.get("pan_x"), req.get("pan_y")
            before_zoom = req.get("before_zoom", zoom)
            before_pan_x = req.get("before_pan_x", pan_x)
            before_pan_y = req.get("before_pan_y", pan_y)
            view = zoom_view(cached_img, zoom, pan_x, pan_y)
            if cached_before is not None:
                src = root / f"source-{seq}.jpg"
                before_view = zoom_view(cached_before, before_zoom, before_pan_x, before_pan_y)
                save_image_oiio(str(src), before_view, 8, color_space="sRGB", cctf_encoding=True)
                if before:
                    Path(before).unlink(missing_ok=True)
                before = str(src)
            out = root / f"preview-{seq}.jpg"
            save_image_oiio(str(out), view, 8, color_space="sRGB", cctf_encoding=True)
            outputs.append(out)
            for old in outputs[:-KEEP_OUTPUTS]:
                old.unlink(missing_ok=True)
            outputs = outputs[-KEEP_OUTPUTS:]
            write_json_atomic(status_file, {"state": "done", "seq": seq, "ok": True, "output": str(out), "before": before,
                                            "seconds": round(time.time() - last, 2),
                                            "lr_orientation": req.get("lr_orientation"),
                                            "input_from_lr": bool(req.get("input_from_lr"))})
        except Exception as exc:  # noqa: BLE001 - shown in the dialog
            write_json_atomic(status_file, {"state": "done", "seq": seq, "ok": False,
                                            "error": f"{type(exc).__name__}: {exc}",
                                            "trace": traceback.format_exc()})
        gc.collect()
    write_json_atomic(status_file, {"state": "stopped"})
    return 0

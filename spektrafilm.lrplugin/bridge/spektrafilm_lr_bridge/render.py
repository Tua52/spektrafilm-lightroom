"""Batch rendering of Lightroom photos through spektrafilm.

jobs.json::

    {
      "progress_file": "...", "cancel_file": "...", "result_file": "...",
      "defaults": { ...job keys... },
      "jobs": [
        {
          "input": "C:/tmp/IMG_0001.tif",       # LR export or original RAW
          "input_mode": "tiff" | "raw",
          "input_transform": "adobe_inverse" | "linear" | "none",   # tiff only
          "input_gain_ev": 0.0,
          "raw": {"white_balance": "as_shot", "temperature": null, "tint": null,
                  "lens_correction": false},
          "metadata_source": "C:/photos/IMG_0001.CR3",
          "output": "C:/photos/IMG_0001_sf_kodak_portra_400.tif",
          "output_color_space": "ProPhoto RGB" | "Adobe RGB (1998)" | "sRGB" | ...,
          "bit_depth": 16,
          "params": {"film": "...", "print": "...", "overrides": {...}, "advanced": "..."}
        }
      ]
    }
"""
from __future__ import annotations

import gc
import os
import time
import traceback
from pathlib import Path
from typing import Any, Callable

import numpy as np

from . import __version__, color, memory, params_map, tiled
from .engine import engine_info
from .protocol import Progress, read_json, write_json_atomic

OUTPUT_COLOR_SPACES = [
    "ProPhoto RGB", "Adobe RGB (1998)", "sRGB", "Display P3", "ITU-R BT.2020",
]


class Cancelled(Exception):
    pass


def load_input(job: dict[str, Any], curve_source: str | None = None) -> np.ndarray:
    mode = job.get("input_mode", "tiff")
    path = job["input"]
    if mode == "raw":
        from spektrafilm.utils.raw_file_processor import load_and_process_raw_file

        raw = job.get("raw") or {}
        img = load_and_process_raw_file(
            path,
            white_balance=raw.get("white_balance", "as_shot"),
            temperature=raw.get("temperature"),
            tint=raw.get("tint"),
            lens_correction=bool(raw.get("lens_correction", False)),
            output_colorspace="ProPhoto RGB",
            output_cctf_encoding=False,
        )
    elif mode == "tiff":
        from spektrafilm.utils.io import load_image_oiio

        img = load_image_oiio(path)[..., :3]
        transform = job.get("input_transform", "adobe_inverse")
        if transform == "adobe_inverse":
            img = color.adobe_rendered_to_scene(img, color.ToneCurve(color.load_acr3_table(curve_source)))
        elif transform == "linear":
            img = color.gamma18_decode(img)
        elif transform != "none":
            raise ValueError(f"unknown input_transform {transform!r}")
    else:
        raise ValueError(f"unknown input_mode {mode!r}")
    gain_ev = float(job.get("input_gain_ev") or 0.0)
    img = np.asarray(img, dtype=np.float64)
    return img * 2.0 ** gain_ev if gain_ev else img


def _strip_develop_settings(meta) -> None:
    """Drop Camera Raw develop settings so LR doesn't re-apply them to the rendered TIFF."""
    try:
        xmp = meta.xmp
        keys = [d.key() for d in xmp if d.key().startswith("Xmp.crs.")]
        for key in keys:
            del xmp[key]
    except Exception:  # noqa: BLE001 - metadata copy is best effort
        pass


def save_output(img: np.ndarray, job: dict[str, Any], color_space: str) -> None:
    from spektrafilm.utils.io import read_image_metadata, save_image_oiio, write_image_metadata

    final = Path(job["output"])
    final.parent.mkdir(parents=True, exist_ok=True)
    # Keep the extension: OpenImageIO picks the format from it. The final file is only
    # replaced after the image and its metadata were written completely.
    tmp = final.with_name(f"{final.stem}.sftmp{final.suffix}")
    try:
        save_image_oiio(str(tmp), img, int(job.get("bit_depth", 16)), color_space=color_space,
                        cctf_encoding=True)
        meta = None
        src = job.get("metadata_source") or job["input"]
        try:
            meta = read_image_metadata(str(src))
            if meta is not None:
                _strip_develop_settings(meta)
        except Exception:  # noqa: BLE001
            meta = None
        try:
            write_image_metadata(str(tmp), meta, saving_color_space=color_space,
                                 saving_cctf_encoding=True)
        except Exception:  # noqa: BLE001
            write_image_metadata(str(tmp), None, saving_color_space=color_space,
                                 saving_cctf_encoding=True)
        os.replace(tmp, final)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


# Enlarger/scanner spectral steps through spektrafilm's own 3D LUTs: ~2x faster and about half
# the memory of the per-pixel spectral path (mean difference 0.0005 on a 0..1 scale).
RENDER_DEFAULTS = {"settings.use_enlarger_lut": True, "settings.use_scanner_lut": True}


def render_job(job: dict[str, Any], curve_source: str | None = None,
               progress: Callable[[float, str], None] | None = None) -> dict[str, Any]:
    """Render one photo. If the full image does not fit into memory it is rendered in tiles
    at full size (slower); only if tiling is unavailable is it downscaled."""
    from spektrafilm import simulate

    t0 = time.time()
    params = params_map.build_params(job.get("params") or {}, RENDER_DEFAULTS)
    color_space = job.get("output_color_space", "ProPhoto RGB")
    params.io.input_color_space = "ProPhoto RGB"
    params.io.input_cctf_decoding = False
    params.io.output_color_space = color_space
    params.io.output_cctf_encoding = True

    img = load_input(job, curve_source)
    height, width = img.shape[:2]
    requested = float(params.io.upscale_factor or 1.0)
    budget = memory.budget_gb()
    factor = requested
    tiles_info = None
    if budget is None or memory.estimate_gb(width, height, requested) <= budget:
        out = simulate(img, params)
        del img
    else:
        holder = [img]
        del img
        try:
            plan = tiled.plan(int(width * requested), int(height * requested), budget)
            out = tiled.simulate_tiled(holder, params, budget, progress)
            tiles_info = {"tile_px": plan["side"], "available_gb": round(budget, 1), "tight": not plan["fits"]}
        except tiled.TilingUnavailable:
            img = holder.pop() if holder else load_input(job, curve_source)
            factor = memory.fit_factor(width, height, requested, budget)
            params.io.upscale_factor = factor
            out = simulate(img, params)
            del img
        del holder
    out = np.clip(out, 0.0, 1.0, out=out)
    save_output(out, job, color_space)
    result = {"output": str(job["output"]), "seconds": round(time.time() - t0, 2),
              "width": int(out.shape[1]), "height": int(out.shape[0])}
    if factor < requested:
        result["downscaled"] = {"percent": int(round(factor * 100)),
                                "requested_percent": int(round(requested * 100)),
                                "available_gb": round(budget, 1)}
    if tiles_info:
        result["tiled"] = tiles_info
    return result


def run_jobs(jobs_file: str, curve_source: str | None = None) -> int:
    spec = read_json(jobs_file)
    defaults = spec.get("defaults") or {}
    jobs = [{**defaults, **j} for j in spec.get("jobs", [])]
    progress = Progress(spec.get("progress_file"), spec.get("cancel_file"), len(jobs))
    engine = engine_info()
    results: list[dict[str, Any]] = []
    status = "ok"

    for i, job in enumerate(jobs):
        if progress.cancelled():
            status = "cancelled"
            break
        name = Path(job.get("input", "?")).name
        progress.update(i, f"Rendering {name} ({i + 1}/{len(jobs)})")
        entry: dict[str, Any] = {"index": i, "input": job.get("input"), "id": job.get("id")}
        try:
            def tile_progress(fraction: float, text: str, i=i, name=name) -> None:
                if progress.cancelled():
                    raise Cancelled()
                progress.update(i + fraction, f"Rendering {name} ({i + 1}/{len(jobs)}), {text}")

            entry.update(render_job(job, curve_source, tile_progress), ok=True)
        except Cancelled:
            status = "cancelled"
            break
        except Exception as exc:  # noqa: BLE001 - report per-photo failures
            entry.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc())
            status = "partial"
        results.append(entry)
        gc.collect()
        if spec.get("result_file"):
            write_json_atomic(spec["result_file"], {"status": "running", "results": results,
                                                    "engine": engine, "bridge": __version__})

    if status != "cancelled":
        progress.update(len(jobs), "Done")
    if status == "partial" and not any(r.get("ok") for r in results):
        status = "failed"
    if spec.get("result_file"):
        write_json_atomic(spec["result_file"], {"status": status, "results": results,
                                                "engine": engine, "bridge": __version__})
    return 0 if status in ("ok", "cancelled") else (2 if status == "partial" else 1)

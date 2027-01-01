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
      "render_profile": "quality" | "balanced" | "speed",   # optional, default balanced
      "params": {"film": "...", "print": "...", "overrides": {...}, "advanced": "..."}
        }
      ]
    }
"""
from __future__ import annotations

import copy
import gc
import json
import multiprocessing as mp
import os
import time
import traceback
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path
from queue import Empty
from typing import Any, Callable

import numpy as np

from . import __version__, color, compute, memory, params_map, threadsafe, tiled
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

# Above this output size the threaded tiled path is faster than the whole-image pipeline
# whenever a few tile workers fit into memory, so it is preferred even when the image would
# fit. Smaller renders (previews, tiny test images) keep the cheaper whole-image path.
TILE_PREFERENCE_PIXELS = 250_000
# Default "auto": a very large spatial effect (e.g. a diffusion filter whose PSF needs a
# thousand-pixel margin) is rendered via the whole-image path at the largest size that fits
# instead of tiling for tens of minutes. Set to "tile" to keep full resolution and accept the
# slow tiled render.
LARGE_EFFECT_POLICY_ENV = "SPEKTRAFILM_LR_LARGE_EFFECT_POLICY"
# "balanced" only accepts a whole-image fallback that keeps at least this share of the
# requested size; below it the job keeps full resolution and tiles.
BALANCED_MIN_SCALE = 0.5
# Set in batch workers: they render whole images (the processes provide the parallelism), so
# do not prefer the tiled path there unless the per-worker memory share requires it.
BATCH_SHARE_ENV = "SPEKTRAFILM_LR_BATCH_SHARE"

# Renders in one batch usually share the same look. Reusing the digested params and the
# SimulationPipeline keeps spektrafilm's LUT/profile caches alive between jobs, so the next
# image does not rebuild the filming/enlarger/scanner LUTs.
_PIPELINE_CACHE: dict[str, tuple[Any, Any]] = {}
_PIPELINE_CACHE_ORDER: list[str] = []
_PIPELINE_CACHE_MAX = 2


def _pipeline_key(job: dict[str, Any], color_space: str) -> str:
    return json.dumps({"params": job.get("params") or {}, "output_color_space": color_space,
                       "compute": os.environ.get(compute.GPU_ENV, "")},
                      sort_keys=True, ensure_ascii=False, default=str)


def _get_pipeline(job: dict[str, Any], color_space: str):
    """Return ``(digested params, pipeline)``, reusing a recent one for the same settings."""
    key = _pipeline_key(job, color_space)
    cached = _PIPELINE_CACHE.get(key)
    if cached is not None:
        return cached

    params = params_map.build_params(job.get("params") or {}, RENDER_DEFAULTS)
    params.io.input_color_space = "ProPhoto RGB"
    params.io.input_cctf_decoding = False
    params.io.output_color_space = color_space
    params.io.output_cctf_encoding = True
    from spektrafilm.runtime.params_builder import digest_params
    from spektrafilm.runtime.pipeline import SimulationPipeline

    params = digest_params(params)
    pipeline = SimulationPipeline(params)
    _PIPELINE_CACHE[key] = (params, pipeline)
    _PIPELINE_CACHE_ORDER.append(key)
    while len(_PIPELINE_CACHE_ORDER) > _PIPELINE_CACHE_MAX:
        old = _PIPELINE_CACHE_ORDER.pop(0)
        _PIPELINE_CACHE.pop(old, None)
    return params, pipeline


def _clear_pipeline_cache() -> None:
    _PIPELINE_CACHE.clear()
    _PIPELINE_CACHE_ORDER.clear()


def _normalise_profile(value, *, strict: bool) -> str | None:
    if not isinstance(value, str):
        if strict:
            raise ValueError("render profile must be 'quality', 'balanced' or 'speed'")
        return None
    profile = value.strip().lower()
    profile = {"auto": "speed", "tile": "quality"}.get(profile, profile)
    if profile not in ("quality", "balanced", "speed"):
        if strict:
            raise ValueError("render profile must be 'quality', 'balanced' or 'speed'")
        return None
    return profile


def _job_render_profile(job: dict[str, Any]) -> str:
    """Resolve the per-render profile: Advanced override > job field > env > balanced."""
    options = params_map.bridge_options(job.get("params") or {})
    value = options.get("render_profile")
    if value is None:
        value = options.get("large_effect_policy")
    if value is not None:
        return _normalise_profile(value, strict=True)
    value = job.get("render_profile")
    if value is not None:
        return _normalise_profile(value, strict=True)
    value = os.environ.get(LARGE_EFFECT_POLICY_ENV)
    if value is not None:
        profile = _normalise_profile(value, strict=False)
        if profile is not None:
            return profile
    return "balanced"


def _large_effect_downscale(profile: str, requested: float, fitted: float | None) -> float | None:
    """Whole-image fallback factor for a large-margin job, or None to keep tiling."""
    if fitted is None or fitted >= requested or profile == "quality":
        return None
    if profile == "balanced" and fitted < requested * BALANCED_MIN_SCALE:
        return None
    return fitted


def render_job(job: dict[str, Any], curve_source: str | None = None,
               progress: Callable[[float, str], None] | None = None,
               budget_gb: float | None = None) -> dict[str, Any]:
    """Render one photo. If the full image does not fit into memory it is rendered in tiles
    at full size; only if tiling is unavailable is it downscaled.

    ``budget_gb`` overrides the memory budget (batch workers get a share of the total).
    ``render_profile`` is ``quality`` (never downscale for speed), ``balanced`` (downscale
    only if at least half the requested size remains) or ``speed`` (downscale as needed).
    """
    from spektrafilm import simulate

    t0 = time.time()
    color_space = job.get("output_color_space", "ProPhoto RGB")
    params, pipeline = _get_pipeline(job, color_space)
    # GPU renders keep the whole image on the device and use the engine's own row
    # tiling for large frames. The bridge's CPU tile path (float64, numba threads)
    # must stay out of the way: MLX serialises around its device anyway.
    gpu = compute.active(params)
    render_profile = _job_render_profile(job)

    img = load_input(job, curve_source)
    height, width = img.shape[:2]
    requested = float(params.io.upscale_factor or 1.0)
    budget = memory.budget_gb() if budget_gb is None else float(budget_gb)
    factor = requested
    tiles_info = None
    fits = budget is not None and memory.estimate_gb(width, height, requested) <= budget
    use_tiles = budget is not None and not fits and not gpu
    out_w, out_h = int(width * requested), int(height * requested)
    margins = None
    if not gpu and budget is not None and not os.environ.get(BATCH_SHARE_ENV):
        pixel_size = float(params.camera.film_format_mm) * 1000.0 / (max(height, width) * requested)
        margins = tiled.node_margins(params, pixel_size, max(out_h, out_w))
    tile_friendly = margins is None or tiled.tile_margins_ok(margins)
    if not gpu and fits and margins is not None and tile_friendly:
        if out_w * out_h >= TILE_PREFERENCE_PIXELS and tiled.thread_limit() > 1:
            if tiled.plan(out_w, out_h, budget)["workers"] > 1:
                try:
                    threadsafe.install()
                except threadsafe.ThreadSafetyUnavailable:
                    pass
                if threadsafe.is_installed():
                    use_tiles = True

    # Huge spatial effects are not tile-friendly. Rendering such a full-resolution image in
    # tiles can take tens of minutes, so when the whole image does not fit, prefer the
    # whole-image path at the largest size that does. The result reports the downscale.
    auto_downscaled = False
    if (not gpu and budget is not None and not fits and margins is not None and not tile_friendly
            and render_profile != "quality"):
        try:
            fitted = memory.fit_factor(width, height, requested, budget)
        except MemoryError:
            fitted = None
        downscale = _large_effect_downscale(render_profile, requested, fitted)
        if downscale is not None:
            factor = downscale
            use_tiles = False
            auto_downscaled = True

    if auto_downscaled:
        fallback = copy.deepcopy(params)
        fallback.io.upscale_factor = factor
        out = simulate(img, fallback)
        del img
    elif not use_tiles:
        out = pipeline.process(img)
        del img
    else:
        holder = [img]
        del img
        try:
            plan = tiled.plan(int(width * requested), int(height * requested), budget)
            info: dict[str, Any] = {}
            out = tiled.simulate_tiled(holder, params, budget, progress, pipeline=pipeline, info=info)
            tiles_info = {"tile_px": info.get("tile_px", plan["side"]),
                          "available_gb": round(budget, 1),
                          "tight": not plan["fits"],
                          "threads": info.get("workers", plan.get("workers", 1)),
                          "tiles": info.get("tiles")}
        except tiled.TilingUnavailable:
            img = holder.pop() if holder else load_input(job, curve_source)
            factor = memory.fit_factor(width, height, requested, budget)
            # Don't mutate the cached params: a later job with the same look would inherit
            # this job's downscale factor.
            fallback = copy.deepcopy(params)
            fallback.io.upscale_factor = factor
            out = simulate(img, fallback)
            del img
        del holder
    out = np.clip(out, 0.0, 1.0, out=out)
    save_output(out, job, color_space)
    result = {"output": str(job["output"]), "seconds": round(time.time() - t0, 2),
              "width": int(out.shape[1]), "height": int(out.shape[0]),
              "compute": compute.backend_name(params)}
    if factor < requested:
        result["downscaled"] = {"percent": int(round(factor * 100)),
                                "requested_percent": int(round(requested * 100)),
                                "available_gb": round(budget, 1)}
    if tiles_info:
        result["tiled"] = tiles_info
    return result


# --------------------------------------------------------------------------- batch workers
#
# Photos are independent, so a batch can be split over worker processes. Each worker gets an
# equal share of the memory budget and renders its jobs exactly like the single-process path
# (including tiling when that share is not enough); numba's threads are divided between the
# workers so the machine is not oversubscribed. The pool is only worth its interpreter startup
# for a batch with enough pixels, which `_batch_worker_count` estimates from input headers.

BATCH_WORKERS_ENV = "SPEKTRAFILM_LR_BATCH_WORKERS"
MIN_WORKER_GB = 1.5
WORKER_STARTUP_S = 3.0
THROUGHPUT_MP_PER_S = 0.4

_WORKER: dict[str, Any] = {}


def _probe_input_size(job: dict[str, Any]) -> tuple[int, int] | None:
    """Pixel size from the file header without decoding the image (None when unknown)."""
    mode = job.get("input_mode", "tiff")
    path = str(job.get("input", ""))
    try:
        if mode == "raw":
            import rawpy

            with rawpy.imread(path) as raw:
                sizes = raw.sizes
                return int(sizes.width), int(sizes.height)
        if mode != "tiff":
            return None
        from OpenImageIO import ImageInput

        inp = ImageInput.open(path)
        if inp is None:
            return None
        try:
            spec = inp.spec()
            return int(spec.width), int(spec.height)
        finally:
            inp.close()
    except Exception:  # noqa: BLE001 - missing/unreadable input: the job itself will report it
        return None


def _job_megapixels(job: dict[str, Any], size: tuple[int, int] | None = None) -> float:
    if size is None:
        size = _probe_input_size(job)
    if size:
        return size[0] * size[1] / 1e6
    if job.get("input_mode", "tiff") == "raw":
        return 12.0  # typical RAW size; only used for the startup-cost heuristic
    try:
        return max(0.0, os.path.getsize(str(job["input"])) / 6e6)  # rough 16-bit RGB TIFF
    except OSError:
        return 0.0


def _job_upscale_factor(job: dict[str, Any]) -> float:
    params = job.get("params") or {}
    overrides = dict(params.get("overrides") or {})
    try:
        overrides.update(params_map.parse_override_text(params.get("advanced", "")))
    except Exception:  # noqa: BLE001 - let render_job report invalid advanced text
        pass
    try:
        return float(overrides.get("io.upscale_factor") or 1.0)
    except (TypeError, ValueError):
        return 1.0


def _job_estimate_gb(job: dict[str, Any], size: tuple[int, int] | None) -> float | None:
    if not size:
        return None
    return memory.estimate_gb(size[0], size[1], _job_upscale_factor(job))


def _job_uses_gpu(job: dict[str, Any]) -> bool:
    """Would this job render on a GPU backend (preference or Advanced override)?"""
    params = job.get("params") or {}
    overrides = dict(params.get("overrides") or {})
    try:
        overrides.update(params_map.parse_override_text(params.get("advanced", "")))
    except Exception:  # noqa: BLE001 - let render_job report invalid Advanced text
        pass
    explicit = overrides.get("settings.compute_backend")
    if explicit is not None:
        name = str(explicit).strip().lower()
        if name in ("", "cpu", "numpy", "none", "off"):
            return False
        if name == "auto":
            return compute.detected_backend() is not None
        return True
    return compute.available_backend() is not None


def _job_uses_tile_threads(job: dict[str, Any], budget: float | None,
                           size: tuple[int, int] | None = None) -> bool:
    """Would this job be rendered through the threaded tiled path in a single process?"""
    if _job_uses_gpu(job):
        return False
    if budget is None or tiled.thread_limit() <= 1:
        return False
    if size is None:
        size = _probe_input_size(job)
    if not size:
        return False
    factor = _job_upscale_factor(job)
    out_w, out_h = int(size[0] * factor), int(size[1] * factor)
    if out_w * out_h < TILE_PREFERENCE_PIXELS:
        return False
    if tiled.plan(out_w, out_h, budget)["workers"] <= 1:
        return False
    try:
        threadsafe.install()
    except threadsafe.ThreadSafetyUnavailable:
        return False
    return threadsafe.is_installed()


def _batch_worker_count(jobs: list[dict[str, Any]], budget: float | None) -> int:
    cpu = tiled._cpu_count()
    if budget is None or cpu < 2 or len(jobs) < 2:
        return 1
    raw = os.environ.get(BATCH_WORKERS_ENV)
    requested = 0
    if raw:
        try:
            requested = int(str(raw).strip())
        except ValueError:
            requested = 0
        if requested > 0:
            # Explicit override: trust the caller even if a job has to tile in its share.
            return max(1, min(requested, cpu, len(jobs), max(1, int(budget / MIN_WORKER_GB))))
    # A GPU render already uses the device and keeps its model/LUT caches there;
    # several worker processes would only duplicate them. One process handles the
    # whole batch and reuses its SimulationPipeline between photos.
    if any(_job_uses_gpu(job) for job in jobs):
        return 1

    sizes = [_probe_input_size(job) for job in jobs]
    estimates = [_job_estimate_gb(job, size) for job, size in zip(jobs, sizes)]
    if any(estimate is None for estimate in estimates):
        return 1
    largest = max(estimates)
    if largest <= 0:
        return 1
    # Tiled renders already use all cores through their tile workers, so sharing the memory
    # budget between processes would only shrink tiles and slow them down. A worker only gets
    # a job when that whole job fits into its share as a normal (non-tiled) render.
    by_memory = min(cpu, len(jobs), max(1, int(budget / MIN_WORKER_GB)), int(budget / largest))
    workers = by_memory
    if workers <= 1:
        return 1
    # A single threaded tiled render already keeps every core busy; splitting the budget
    # between processes would only shrink the tiles and slow the batch down (measured).
    # Pooling pays off for batches whose jobs would otherwise take the whole-image path.
    if any(_job_uses_tile_threads(job, budget, size) for job, size in zip(jobs, sizes)):
        return 1
    total_mp = sum(_job_megapixels(job, size) for job, size in zip(jobs, sizes))
    work_s = total_mp / THROUGHPUT_MP_PER_S
    while workers > 1 and work_s * (1.0 - 1.0 / workers) < WORKER_STARTUP_S:
        workers -= 1
    return workers


def _worker_init(queue, cancel_event, budget: float, curve_source: str | None,
                 numba_threads: int, tile_threads: int, total: int) -> None:
    os.environ.setdefault(tiled.TILE_THREADS_ENV, str(max(1, int(tile_threads))))
    os.environ.setdefault(BATCH_SHARE_ENV, "1")
    try:
        import numba

        numba.set_num_threads(max(1, int(numba_threads)))
    except Exception:  # noqa: BLE001
        pass
    try:
        import spektrafilm  # noqa: F401 - load the engine while the pool starts
    except Exception:  # noqa: BLE001 - reported by the job itself if it stays broken
        pass
    _WORKER.clear()
    _WORKER.update(queue=queue, cancel=cancel_event, budget=budget, curve=curve_source, total=total)


def _worker_render(index: int, job: dict[str, Any]) -> dict[str, Any]:
    queue = _WORKER.get("queue")
    cancel = _WORKER.get("cancel")
    total = int(_WORKER.get("total") or 1)
    name = Path(job.get("input", "?")).name

    def tile_progress(fraction: float, text: str) -> None:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        if queue is not None:
            try:
                queue.put(("progress", index, float(fraction),
                           f"Rendering {name} ({index + 1}/{total}), {text}"))
            except Exception:  # noqa: BLE001 - parent gone during shutdown
                pass

    if cancel is not None and cancel.is_set():
        return {"index": index, "ok": False, "cancelled": True}
    entry: dict[str, Any] = {"index": index, "input": job.get("input"), "id": job.get("id")}
    try:
        if queue is not None:
            queue.put(("progress", index, 0.0, f"Rendering {name} ({index + 1}/{total})"))
        entry.update(render_job(job, _WORKER.get("curve"), tile_progress,
                                budget_gb=_WORKER.get("budget")), ok=True)
    except Cancelled:
        return {"index": index, "ok": False, "cancelled": True}
    except Exception as exc:  # noqa: BLE001 - report per-photo failures
        entry.update(ok=False, error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc())
    gc.collect()
    return entry


def _write_result_file(spec: dict[str, Any], status: str, results: list[dict[str, Any]],
                       engine: dict[str, Any]) -> None:
    if spec.get("result_file"):
        write_json_atomic(spec["result_file"], {"status": status, "results": results,
                                                "engine": engine, "bridge": __version__})


def _run_jobs_parallel(jobs: list[dict[str, Any]], spec: dict[str, Any],
                       curve_source: str | None, progress: Progress,
                       engine: dict[str, Any], workers: int,
                       budget: float) -> tuple[str, list[dict[str, Any]]]:
    ctx = mp.get_context("spawn")
    queue = ctx.Queue()
    cancel_event = ctx.Event()
    total = len(jobs)
    share = budget / workers
    cpu = tiled._cpu_count()
    per_worker_threads = max(1, cpu // workers)
    results: dict[int, dict[str, Any]] = {}
    fractions = [0.0] * total
    status = "ok"
    futures: dict[Any, int] = {}

    with ProcessPoolExecutor(
        max_workers=workers,
        mp_context=ctx,
        initializer=_worker_init,
        initargs=(queue, cancel_event, share, curve_source, per_worker_threads,
                  per_worker_threads, total),
    ) as executor:
        for i, job in enumerate(jobs):
            futures[executor.submit(_worker_render, i, job)] = i
        pending = set(futures)
        try:
            while pending:
                if status != "cancelled" and progress.cancelled():
                    status = "cancelled"
                    cancel_event.set()
                    for future in pending:
                        future.cancel()

                try:
                    while True:
                        msg = queue.get_nowait()
                        if msg and msg[0] == "progress":
                            _, idx, fraction, text = msg
                            if 0 <= idx < total:
                                fractions[idx] = max(fractions[idx],
                                                     min(max(float(fraction), 0.0), 1.0))
                                progress.update(sum(fractions), text)
                except Empty:
                    pass

                done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
                for future in done:
                    idx = futures.get(future)
                    if future.cancelled():
                        continue
                    try:
                        result = future.result()
                    except Exception as exc:  # noqa: BLE001 - worker died or pickling failed
                        result = {"index": idx, "ok": False,
                                  "error": f"{type(exc).__name__}: {exc}",
                                  "trace": traceback.format_exc()}
                        if idx is not None:
                            result.setdefault("input", jobs[idx].get("input"))
                            result.setdefault("id", jobs[idx].get("id"))
                    if result.get("cancelled"):
                        status = "cancelled"
                        cancel_event.set()
                        continue
                    if not result.get("ok") and status == "ok":
                        status = "partial"
                    i = int(result.get("index", idx))
                    fractions[i] = 1.0
                    results[i] = result
                    progress.update(sum(fractions), f"Rendered {len(results)}/{total}")
                    _write_result_file(spec, "running", [results[k] for k in sorted(results)], engine)
        finally:
            try:
                while True:
                    queue.get_nowait()
            except (Empty, OSError, ValueError):
                pass

    ordered = [results[k] for k in sorted(results)]
    if status != "cancelled":
        progress.update(total, "Done")
    if status == "partial" and not any(r.get("ok") for r in ordered):
        status = "failed"
    return status, ordered


def run_jobs(jobs_file: str, curve_source: str | None = None) -> int:
    spec = read_json(jobs_file)
    defaults = spec.get("defaults") or {}
    jobs = [{**defaults, **j} for j in spec.get("jobs", [])]
    progress = Progress(spec.get("progress_file"), spec.get("cancel_file"), len(jobs))
    engine = engine_info()
    budget = memory.budget_gb()
    workers = _batch_worker_count(jobs, budget)
    if workers > 1:
        status, results = _run_jobs_parallel(jobs, spec, curve_source, progress, engine,
                                             workers, budget)
        _write_result_file(spec, status, results, engine)
        return 0 if status in ("ok", "cancelled") else (2 if status == "partial" else 1)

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

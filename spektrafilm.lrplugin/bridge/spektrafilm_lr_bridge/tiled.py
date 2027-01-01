"""Full-resolution rendering in tiles, for images that do not fit into memory at once.

spektrafilm's pipeline is a chain of nodes (filming.expose -> filming.develop ->
printing.expose -> printing.develop -> scanning.scan_*) that exchange 3-channel images.
Most of the memory goes into per-pixel spectral work; the spatial effects (halation, DIR
coupler diffusion, grain, diffusion filters, blur) only need a limited neighbourhood.

So every node is run separately over overlapping tiles: each tile gets a margin as wide as
that node's largest spatial reach, and only the inner part is written back. Between nodes
the whole image is kept as float32 (12 bytes per pixel). Global steps (auto exposure,
pixel size) are done once on the whole image, so tiles match the normal render apart from
the random grain/glare pattern, which is re-seeded per tile to avoid repeating patterns.

Tiles of a node are independent, so they can be rendered concurrently. ``threadsafe``
serialises the few process-global states of the upstream engine (numba's workqueue layer,
grain's numpy RNG, colour's domain-range scale) and each worker gets its own memory share;
the number of workers is bounded by the CPU count and by the room left for tile worksets.
"""
from __future__ import annotations

import contextlib
import math
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable

import numpy as np

from . import memory, threadsafe

TILE_ALIGN = 16
MIN_CORE = 256
EXTRA_MARGIN = 8
# Above this spatial margin a tile core of MIN_CORE would be dominated by its halo, so
# tiling becomes extremely redundant. Images that fit in memory then take the whole-image
# path instead; tiles are never multiplied across workers beyond what their real size allows.
TILE_PREFERENCE_MAX_MARGIN_PX = 2 * MIN_CORE
WARMUP_PX = 16
# Explicit tile-thread override; unset or <= 0 means one worker per CPU.
TILE_THREADS_ENV = "SPEKTRAFILM_LR_TILE_THREADS"
# Measured working set per processed megapixel of every node (float64, LUT mode),
# with some headroom. Unknown nodes use the whole-pipeline figure.
NODE_GB_PER_MP = {
    "filming.expose": 0.22, "filming.develop": 0.25, "printing.expose": 0.12,
    "printing.develop": 0.04, "scanning.scan_film": 0.6, "scanning.scan_print": 0.6,
}


class TilingUnavailable(RuntimeError):
    """The installed spektrafilm version does not expose what tiling needs."""


def _pipeline_api():
    try:
        from spektrafilm.runtime.params_builder import digest_params
        from spektrafilm.runtime.pipeline import SimulationPipeline
        from spektrafilm.runtime.topology import Tap
        from spektrafilm.utils.autoexposure import measure_autoexposure_ev
    except ImportError as exc:  # pragma: no cover - depends on the spektrafilm version
        raise TilingUnavailable(str(exc)) from exc
    return digest_params, SimulationPipeline, Tap, measure_autoexposure_ev


def _diffusion_radius_px(diffusion_filter, pixel_size_um: float, long_edge: int) -> float:
    if diffusion_filter is None or not getattr(diffusion_filter, "active", False):
        return 0.0
    if getattr(diffusion_filter, "strength", 0) <= 0 or getattr(diffusion_filter, "spatial_scale", 0) <= 0:
        return 0.0
    try:
        from spektrafilm.model import diffusion as d

        lam = d._bloom_max_lambda_um(diffusion_filter.filter_family, d._overrides_from_params(diffusion_filter))
        return max(8.0 * lam * diffusion_filter.spatial_scale / pixel_size_um, 5.0)
    except Exception:  # noqa: BLE001 - unknown version: be generous
        return long_edge / 4


def _arr(v) -> float:
    return float(np.max(np.asarray(v, dtype=np.float64))) if v is not None else 0.0


def node_margins(params, pixel_size_um: float, long_edge: int) -> dict[str, int]:
    """Spatial reach (pixels) of every pipeline node; cascaded effects inside a node add up."""
    px = pixel_size_um
    cam = params.camera
    fr = params.film_render
    hal = fr.halation
    expose = _diffusion_radius_px(cam.diffusion_filter, px, long_edge)
    expose += 4 * _arr(cam.lens_blur_um) / px
    if getattr(hal, "active", False):
        s = float(hal.scatter_spatial_scale)
        if float(hal.scatter_amount) > 0:
            expose += 4 * _arr(hal.scatter_core_um) * s / px + 8 * _arr(hal.scatter_tail_um) * s / px
        if float(hal.halation_amount) > 0 and int(hal.halation_n_bounces) >= 1:
            expose += (4 * _arr(hal.halation_first_sigma_um) * float(hal.halation_spatial_scale)
                       * math.sqrt(int(hal.halation_n_bounces)) / px)

    develop = 0.0
    dc = fr.dir_couplers
    if getattr(dc, "active", True) and float(getattr(dc, "diffusion_size_um", 0)) > 0:
        develop += 4 * float(dc.diffusion_size_um) / px + 8 * float(getattr(dc, "diffusion_tail_um", 0)) / px
    g = fr.grain
    if getattr(g, "active", False):
        develop += 4 * float(getattr(g, "blur", 0)) + 4 * float(getattr(g, "blur_dye_clouds_um", 0))
        ms = getattr(g, "micro_structure", (0, 0))
        develop += 4 * float(ms[0]) / px

    enl = params.enlarger
    print_expose = _diffusion_radius_px(getattr(enl, "diffusion_filter", None), px, long_edge)
    print_expose += 4 * float(getattr(enl, "lens_blur", 0) or 0)

    sc = params.scanner
    scan = 4 * float(getattr(sc, "lens_blur", 0) or 0)
    sigma, amount = (tuple(getattr(sc, "unsharp_mask", (0, 0))) + (0, 0))[:2]
    if float(sigma) > 0 and float(amount) > 0:
        scan += 4 * float(sigma)
    glare = getattr(params.print_render, "glare", None)
    if glare is not None and getattr(glare, "active", False):
        scan += 4 * float(getattr(glare, "blur", 0) or 0)

    out = {"filming.expose": expose, "filming.develop": develop, "printing.expose": print_expose,
           "printing.develop": 0.0, "scanning.scan_film": scan, "scanning.scan_print": scan}
    return {k: int(math.ceil(v)) + EXTRA_MARGIN if v > 0 else 0 for k, v in out.items()}


def room_gb(width: int, height: int, budget_gb: float | None) -> float:
    """Memory left for tiles next to the interpreter and the two full-size float32 buffers."""
    mp = width * height / 1e6
    return (budget_gb or 0) / memory.SAFETY - memory.BASE_GB - memory.PER_TILED_IMAGE_MP_GB * mp


def node_side(room: float, label: str) -> int:
    """Largest square tile (incl. margins) for ``label`` that fits into ``room`` GB."""
    per_mp = NODE_GB_PER_MP.get(label, memory.PER_PROCESSED_MP_GB)
    area_mp = room / per_mp if room > 0 else 0.0
    return max(int(math.sqrt(area_mp * 1e6)) // TILE_ALIGN * TILE_ALIGN, 2 * MIN_CORE)


def _cpu_count() -> int:
    try:
        return max(1, len(os.sched_getaffinity(0)))
    except (AttributeError, OSError):
        return max(1, os.cpu_count() or 1)


def thread_limit() -> int:
    """Maximum tile workers: env override (clamped to the CPU count) or one per CPU."""
    raw = os.environ.get(TILE_THREADS_ENV)
    cpu = _cpu_count()
    if raw:
        try:
            value = int(str(raw).strip())
        except ValueError:
            value = 0
        if value > 0:
            return max(1, min(value, cpu))
    return cpu


def tile_workers(room: float, label: str, limit: int) -> int:
    """How many tiles of ``label`` may run at once within ``room`` GB.

    Every worker needs its own tile workspace. The smallest useful tile is ``2*MIN_CORE``
    pixels on a side; if the label's per-megapixel figure is known, that bounds the worker
    count so the combined worksets stay inside the memory budget. The node side is then
    recomputed for the smaller per-worker room.
    """
    limit = max(1, int(limit))
    if limit <= 1 or room <= 0:
        return 1
    per_mp = NODE_GB_PER_MP.get(label, memory.PER_PROCESSED_MP_GB)
    minimum = (2 * MIN_CORE) ** 2 / 1e6 * per_mp
    if minimum <= 0:
        return 1
    return max(1, min(limit, int(room / minimum)))


def tile_worker_count(room: float, labels, limit: int) -> int:
    """Worker count for a whole render: bounded by the most memory-heavy node in it.

    A per-node count would give the cheap ``filming.develop`` node many more workers than the
    scanning node at a tight budget; measurements show that overhead (smaller tiles, fewer
    numba threads per call) makes that slower overall. One uniform count keeps the workers
    balanced and the combined tile worksets inside the budget.
    """
    per_mp = max((NODE_GB_PER_MP.get(label, memory.PER_PROCESSED_MP_GB) for label in labels),
                 default=memory.PER_PROCESSED_MP_GB)
    minimum = (2 * MIN_CORE) ** 2 / 1e6 * per_mp
    limit = max(1, int(limit))
    if limit <= 1 or room <= 0 or minimum <= 0:
        return 1
    return max(1, min(limit, int(room / minimum)))


def node_worker_limit(room: float, label: str, margin: int, limit: int) -> int:
    """Workers for one node, using the smallest tile that is actually valid for its margin.

    ``node_side`` is the *full* tile side including the margin. A core of MIN_CORE needs
    ``2 * margin + MIN_CORE`` pixels, which can be far larger than the memory-only estimate
    for effects with a huge spatial reach. Counting workers with the real minimum tile keeps
    the combined worksets bounded; if even one such tile does not fit, the node runs with one
    worker (as the serial tiler always did) instead of starting several oversized tiles.
    """
    limit = max(1, int(limit))
    if limit <= 1:
        return 1
    per_mp = NODE_GB_PER_MP.get(label, memory.PER_PROCESSED_MP_GB)
    full_min = 2 * int(margin) + MIN_CORE
    tile_gb = per_mp * full_min * full_min / 1e6
    if tile_gb <= 0:
        return limit
    return max(1, min(limit, int(room / tile_gb)))


def tile_margins_ok(margins) -> bool:
    """True when spatial margins are small enough for tiling to be worth preferring."""
    return max(margins.values(), default=0) <= TILE_PREFERENCE_MAX_MARGIN_PX


def balanced_side(h: int, w: int, margin: int, side: int, workers: int) -> int:
    """Shrink an oversized tile so enough tiles exist to keep the workers busy.

    A plentiful memory budget alone would pick huge tiles (for a 6 MP image at 50 GB:
    two tiles per node), leaving most of the tile workers idle. When the memory-derived
    side yields fewer than half as many tiles as there are workers, cap it to roughly
    one tile per worker. Memory-tight layouts already have many tiles and are left alone
    (smaller tiles there only add margin overhead).
    """
    if workers <= 1:
        return side
    core = max(MIN_CORE, side - 2 * margin)
    n_tiles = len(_tiles(h, core)) * len(_tiles(w, core))
    if n_tiles >= max(2, workers // 2):
        return side
    target_core = int(math.sqrt(h * w / max(1, workers)))
    target_side = max(2 * MIN_CORE, target_core + 2 * margin)
    target_side = target_side // TILE_ALIGN * TILE_ALIGN
    return min(side, max(2 * MIN_CORE, target_side))


def _tiles(length: int, core: int):
    n = max(1, math.ceil(length / core))
    step = math.ceil(length / n)
    return [(i * step, min(length, (i + 1) * step)) for i in range(n)]


@contextlib.contextmanager
def _offset_random_seed(offset: int):
    """Grain uses fixed seeds; without an offset every tile would get the same grain."""
    original = np.random.seed

    def seeded(seed=None):
        return original(None if seed is None else (int(seed) + offset) % (2 ** 32))

    np.random.seed = seeded
    try:
        yield
    finally:
        np.random.seed = original


def _run_node(node, src: np.ndarray, margin: int, side: int, seed_base: int,
              on_tile: Callable[[], None]) -> np.ndarray:
    h, w = src.shape[:2]
    core = max(MIN_CORE, side - 2 * margin)
    dst = None
    for ty, (y0, y1) in enumerate(_tiles(h, core)):
        for tx, (x0, x1) in enumerate(_tiles(w, core)):
            a0, a1 = max(0, y0 - margin), min(h, y1 + margin)
            b0, b1 = max(0, x0 - margin), min(w, x1 + margin)
            tile = np.array(src[a0:a1, b0:b1], dtype=np.float64)
            with _offset_random_seed(seed_base + 7919 * (ty * 1000 + tx)):
                res = node.run(tile)
            del tile
            if dst is None:
                dst = np.empty((h, w, res.shape[2]), dtype=np.float32)
            dst[y0:y1, x0:x1] = res[y0 - a0:y0 - a0 + (y1 - y0), x0 - b0:x0 - b0 + (x1 - x0)]
            del res
            on_tile()
    return dst


def _run_node_threaded(node, src: np.ndarray, margin: int, side: int, seed_base: int,
                       workers: int, executor: ThreadPoolExecutor | None,
                       on_tile: Callable[[], None], stop: threading.Event) -> np.ndarray:
    """``_run_node`` for the thread-safe engine shims: per-thread grain seeds and a pool."""
    h, w = src.shape[:2]
    core = max(MIN_CORE, side - 2 * margin)
    work = []
    for ty, (y0, y1) in enumerate(_tiles(h, core)):
        for tx, (x0, x1) in enumerate(_tiles(w, core)):
            work.append((ty, tx, y0, y1, x0, x1))
    dst = np.empty((h, w, 3), dtype=np.float32)
    semaphore = threading.Semaphore(workers) if workers > 1 and executor is not None else None

    def one(item):
        if stop.is_set():
            return
        if semaphore is not None:
            semaphore.acquire()
        try:
            if stop.is_set():
                return
            ty, tx, y0, y1, x0, x1 = item
            a0, a1 = max(0, y0 - margin), min(h, y1 + margin)
            b0, b1 = max(0, x0 - margin), min(w, x1 + margin)
            tile = np.array(src[a0:a1, b0:b1], dtype=np.float64)
            threadsafe.set_tile_seed(seed_base + 7919 * (ty * 1000 + tx))
            try:
                res = node.run(tile)
            finally:
                threadsafe.clear_tile_seed()
            del tile
            if stop.is_set():
                return
            dst[y0:y1, x0:x1] = res[y0 - a0:y0 - a0 + (y1 - y0), x0 - b0:x0 - b0 + (x1 - x0)]
            del res
            on_tile()
        finally:
            if semaphore is not None:
                semaphore.release()

    if workers <= 1 or executor is None:
        for item in work:
            one(item)
    else:
        futures = [executor.submit(one, item) for item in work]
        try:
            for future in as_completed(futures):
                future.result()
        except BaseException:
            stop.set()
            for future in futures:
                future.cancel()
            raise
    return dst


def _warm_pipeline(pipeline, pixel_size_um: float) -> bool:
    """Populate the per-pipeline LUT caches (and colour's own caches) before tiles start.

    The engine builds its filming/enlarger/scanner LUTs lazily on the first call, and the
    colour-science CAM16 tables are cached similarly. Doing that from several tile threads
    races on the cache state. Running one tiny image through the very same pipeline object
    fills them deterministically. ``pixel_size_um`` is restored because the dummy image has
    different dimensions from the real render.
    """
    tiny = np.full((WARMUP_PX, WARMUP_PX, 3), 0.18, dtype=np.float64)
    try:
        pipeline.process(tiny)
        return True
    except Exception:  # noqa: BLE001 - a failed warmup just means "run tiles serially"
        return False
    finally:
        try:
            pipeline._resize_service.pixel_size_um = pixel_size_um
        except Exception:  # noqa: BLE001 - unknown engine layout; the caller falls back
            pass


def plan(width: int, height: int, budget_gb: float | None, threads: int | None = None) -> dict[str, Any]:
    room = room_gb(width, height, budget_gb)
    limit = thread_limit() if threads is None else max(1, int(threads))
    workers = tile_workers(room, "scanning.scan_print", limit)
    side = node_side(room / workers, "scanning.scan_print")
    needed = side * side * NODE_GB_PER_MP["scanning.scan_print"] / 1e6 * workers
    return {"room_gb": room, "side": side, "workers": workers,
            "fits": room > 0 and needed <= room}


def simulate_tiled(holder: list, params, budget_gb: float | None,
                   progress: Callable[[float, str], None] | None = None,
                   pipeline=None, info: dict | None = None) -> np.ndarray:
    """Same result as ``spektrafilm.simulate`` but with a bounded memory peak.

    ``holder`` is a one-element list with the input image; it is emptied so the full-size
    float64 input can be freed as soon as the float32 working copy exists. ``pipeline`` may
    be a pre-built :class:`SimulationPipeline` (with digested params) so repeated renders
    with the same settings reuse the engine's LUT caches; when omitted one is built here.
    ``info`` (a dict, filled when given) receives the actual worker count and tile sizes.
    """
    image = holder.pop()
    digest_params, SimulationPipeline, Tap, measure_autoexposure_ev = _pipeline_api()
    if pipeline is None:
        params = digest_params(params)
        pipeline = SimulationPipeline(params)
    else:
        params = getattr(pipeline, "_params", params)
    io, cam = params.io, params.camera

    if io.crop or float(io.upscale_factor or 1.0) != 1.0:
        img = np.asarray(pipeline._preprocess(image), dtype=np.float32)
    else:
        img = np.asarray(image[..., :3], dtype=np.float32)
        if cam.auto_exposure:
            step = max(1, max(img.shape[:2]) // 1024)
            small = pipeline._resize_service.small_preview(np.asarray(img[::step, ::step], dtype=np.float64))
            ev = measure_autoexposure_ev(small, io.input_color_space, io.input_cctf_decoding,
                                         method=cam.auto_exposure_method)
            img *= np.float32(2.0 ** ev)
        pipeline._resize_service.pixel_size_um = cam.film_format_mm * 1000 / max(img.shape[:2])
    del image

    h, w = img.shape[:2]
    pixel_size = pipeline._resize_service.pixel_size_um
    margins = node_margins(params, pixel_size, max(h, w))
    room = room_gb(w, h, budget_gb)
    nodes = [n for n in pipeline._topology if n.reads != (Tap.RGB_IN,)]
    if (not nodes or nodes[0].reads != (Tap.RGB_PRE,) or nodes[-1].writes != (Tap.RGB_OUT,)
            or any(len(n.reads) != 1 or len(n.writes) != 1 for n in nodes)
            or any(a.writes != b.reads for a, b in zip(nodes, nodes[1:]))):
        raise TilingUnavailable("unexpected pipeline topology")

    use_runner = threadsafe.is_installed()
    limit = thread_limit()
    if not use_runner and limit > 1 and room > 0:
        try:
            threadsafe.install()
            use_runner = True
        except threadsafe.ThreadSafetyUnavailable:
            use_runner = False
    labels = (node.label for node in nodes)
    max_workers = tile_worker_count(room, labels, limit) if use_runner else 1
    node_workers = {}
    if use_runner:
        # A node's real minimum tile includes its spatial margin (see node_worker_limit).
        # Warm the lazy LUT/colour caches whenever any node would run concurrently; if
        # that fails, fall back to one tile at a time.
        for node in nodes:
            margin = margins.get(node.label, max(h, w) // 8)
            node_workers[node.label] = node_worker_limit(room, node.label, margin, max_workers)
        max_workers = max(node_workers.values(), default=1)
        if max_workers > 1 and not _warm_pipeline(pipeline, pixel_size):
            for label in node_workers:
                node_workers[label] = 1
            max_workers = 1
    else:
        for node in nodes:
            node_workers[node.label] = 1

    layout = []
    for node in nodes:
        margin = margins.get(node.label, max(h, w) // 8)
        workers = node_workers[node.label]
        side = node_side(room / workers, node.label)
        # node_side is the full side including margins; never plan a core below MIN_CORE.
        side = max(side, 2 * margin + MIN_CORE)
        side = balanced_side(h, w, margin, side, workers)
        layout.append((margin, side, workers))
    counts = [len(_tiles(h, max(MIN_CORE, s - 2 * m))) * len(_tiles(w, max(MIN_CORE, s - 2 * m)))
              for m, s, _ in layout]
    total, done = sum(counts), 0
    if info is not None:
        scan_side = layout[-1][1] if layout else 0
        for node, (_, side, _) in zip(nodes, layout):
            if node.label.startswith("scanning."):
                scan_side = side
                break
        info.update({"workers": max_workers, "tiles": total, "tile_px": scan_side})
    tick_lock = threading.Lock()

    def tick():
        nonlocal done
        with tick_lock:
            done += 1
            if progress:
                progress(done / total, f"tile {done}/{total}")

    numba_previous = None
    if use_runner and max_workers > 1:
        import numba

        numba_previous = numba.get_num_threads()
        # Numba's internal threads are for the (serialised) parallel kernels; the tile pool
        # provides the outer parallelism and most of the wall-time win.
        numba.set_num_threads(max(1, numba_previous // max_workers))
    try:
        if use_runner:
            executor = (ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="sf-tile")
                        if max_workers > 1 else None)
            stop = threading.Event()
            try:
                for i, (node, (margin, side, workers)) in enumerate(zip(nodes, layout)):
                    img = _run_node_threaded(node, img, margin, side, 1000003 * i,
                                             workers if executor is not None else 1,
                                             executor if workers > 1 else None, tick, stop)
            finally:
                if executor is not None:
                    executor.shutdown(wait=True)
        else:
            for i, (node, (margin, side, _)) in enumerate(zip(nodes, layout)):
                img = _run_node(node, img, margin, side, 1000003 * i, tick)
    finally:
        if numba_previous is not None:
            numba.set_num_threads(numba_previous)
    return img

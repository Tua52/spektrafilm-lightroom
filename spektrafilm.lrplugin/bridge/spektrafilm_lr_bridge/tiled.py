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
"""
from __future__ import annotations

import contextlib
import math
from typing import Any, Callable

import numpy as np

from . import memory

TILE_ALIGN = 16
MIN_CORE = 256
EXTRA_MARGIN = 8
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
    """Memory left for one tile next to the interpreter and the two full-size float32 buffers."""
    mp = width * height / 1e6
    return (budget_gb or 0) / memory.SAFETY - memory.BASE_GB - memory.PER_TILED_IMAGE_MP_GB * mp


def node_side(room: float, label: str) -> int:
    """Largest square tile (incl. margins) for ``label`` that fits into ``room`` GB."""
    per_mp = NODE_GB_PER_MP.get(label, memory.PER_PROCESSED_MP_GB)
    area_mp = room / per_mp if room > 0 else 0.0
    return max(int(math.sqrt(area_mp * 1e6)) // TILE_ALIGN * TILE_ALIGN, 2 * MIN_CORE)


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


def plan(width: int, height: int, budget_gb: float | None) -> dict[str, Any]:
    room = room_gb(width, height, budget_gb)
    side = node_side(room, "scanning.scan_print")
    return {"room_gb": room, "side": side,
            "fits": room > 0 and side * side * NODE_GB_PER_MP["scanning.scan_print"] / 1e6 <= room}


def simulate_tiled(holder: list, params, budget_gb: float | None,
                   progress: Callable[[float, str], None] | None = None) -> np.ndarray:
    """Same result as ``spektrafilm.simulate`` but with a bounded memory peak.

    ``holder`` is a one-element list with the input image; it is emptied so the full-size
    float64 input can be freed as soon as the float32 working copy exists.
    """
    image = holder.pop()
    digest_params, SimulationPipeline, Tap, measure_autoexposure_ev = _pipeline_api()
    params = digest_params(params)
    pipeline = SimulationPipeline(params)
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
    room = plan(w, h, budget_gb)["room_gb"]
    nodes = [n for n in pipeline._topology if n.reads != (Tap.RGB_IN,)]
    if (not nodes or nodes[0].reads != (Tap.RGB_PRE,) or nodes[-1].writes != (Tap.RGB_OUT,)
            or any(len(n.reads) != 1 or len(n.writes) != 1 for n in nodes)
            or any(a.writes != b.reads for a, b in zip(nodes, nodes[1:]))):
        raise TilingUnavailable("unexpected pipeline topology")

    layout = []
    for n in nodes:
        margin = margins.get(n.label, max(h, w) // 8)
        side = node_side(room, n.label)
        layout.append((margin, side))
    counts = [len(_tiles(h, max(MIN_CORE, s - 2 * m))) * len(_tiles(w, max(MIN_CORE, s - 2 * m)))
              for m, s in layout]
    total, done = sum(counts), 0

    def tick():
        nonlocal done
        done += 1
        if progress:
            progress(done / total, f"tile {done}/{total}")

    for i, (node, (margin, side)) in enumerate(zip(nodes, layout)):
        img = _run_node(node, img, margin, side, 1000003 * i, tick)
    return img

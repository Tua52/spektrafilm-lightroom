"""Contact sheet of film simulations for one photo.

The plugin exports a small Lightroom-rendered ProPhoto TIFF (mirroring the normal
"Lightroom render" input path), then this module renders the selected films at that
size with their default parameters and recommended paper, and composes one JPEG
grid with a label under every tile.

Spec (JSON)::

    {
      "input": "/tmp/.../IMG_0001.tif",   # Lightroom-rendered 16-bit ProPhoto TIFF
      "films": ["kodak_portra_400", ...],  # film ids from list-profiles
      "include_original": true,            # reference tile without a film
      "size": 600,                         # tile long edge in pixels
      "columns": 0,                        # 0 -> automatic (ceil(sqrt(n)))
      "output": "/photos/IMG_0001_samples.jpg",
      "title": "IMG_0001.jpg",             # header text, default: input file name
      "original_label": "Original (no film)",
      "progress_file": "...", "cancel_file": "...", "result_file": "..."
    }
"""
from __future__ import annotations

import gc
import math
import os
import time
import traceback
from pathlib import Path
from typing import Any

import numpy as np

from . import color, params_map
from .protocol import Progress, write_json_atomic

DEFAULT_SIZE = 600
MIN_SIZE = 160
MAX_SIZE = 2000
BACKGROUND = "#141414"
TEXT_COLOR = "#f0f0f0"
MUTED_COLOR = "#9a9a9a"


def sheet_columns(count: int, requested: int | None = 0) -> int:
    """Number of grid columns: explicit when positive, otherwise about a square."""
    if count <= 0:
        return 1
    if requested and int(requested) > 0:
        return max(1, min(int(requested), count))
    return max(1, math.ceil(math.sqrt(count)))


def _font(size: int):
    from PIL import ImageFont

    try:
        return ImageFont.load_default(size=max(9, int(size)))
    except TypeError:  # Pillow < 10.1 has no scalable default font
        return ImageFont.load_default()


def _fit_text(draw, text: str, width: float, size: int):
    """Largest default font (down to 9 px) that fits; truncates as a last resort."""
    text = str(text)
    current = max(9, int(size))
    while current > 9:
        font = _font(current)
        if draw.textlength(text, font=font) <= width:
            return text, font
        current -= 1
    font = _font(9)
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return (text + "…") if text else text, font


def compose_sheet(tiles: list[dict[str, Any]], columns: int | None = 0,
                  title: str | None = None):
    """Compose the tiles into one display-referred sRGB Pillow image.

    tiles: [{id, label, img}] where img is a [H, W, 3] float array (sRGB encoded).
    """
    from PIL import Image, ImageDraw

    if not tiles:
        raise ValueError("no tiles to compose")
    arrays = []
    for tile in tiles:
        arr = np.asarray(tile["img"])
        if arr.ndim != 3 or arr.shape[2] < 3:
            raise ValueError(f"bad tile image shape {arr.shape}")
        arrays.append((np.clip(arr[..., :3], 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8))
    tile_h, tile_w = arrays[0].shape[:2]
    for arr in arrays[1:]:
        if arr.shape[:2] != (tile_h, tile_w):
            raise ValueError("all tiles on a sample sheet must have the same size")

    count = len(arrays)
    cols = sheet_columns(count, columns)
    rows = max(1, math.ceil(count / cols))
    margin = max(14, round(tile_w * 0.04))
    gap = max(10, round(tile_w * 0.03))
    label_size = max(13, min(22, round(min(tile_w, tile_h) * 0.055)))
    label_h = round(label_size * 1.9)
    title_size = min(28, label_size + 6)
    header_h = round(title_size * 2.2) if title else 0

    width = margin * 2 + cols * tile_w + (cols - 1) * gap
    height = margin * 2 + header_h + rows * (tile_h + label_h) + (rows - 1) * gap
    sheet = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(sheet)

    y0 = margin
    if title:
        text, font = _fit_text(draw, title, width - 2 * margin - 110, title_size)
        draw.text((margin, y0), text, font=font, fill=TEXT_COLOR)
        brand_font = _font(max(10, title_size - 8))
        brand = "spektrafilm"
        brand_w = draw.textlength(brand, font=brand_font)
        draw.text((width - margin - brand_w, y0 + 8), brand,
                  font=brand_font, fill=MUTED_COLOR)
        y0 += header_h

    for i, (tile, arr) in enumerate(zip(tiles, arrays)):
        row, col = divmod(i, cols)
        x = margin + col * (tile_w + gap)
        y = y0 + row * (tile_h + label_h + gap)
        sheet.paste(Image.fromarray(arr, "RGB"), (x, y))
        label, font = _fit_text(draw, tile.get("label") or tile.get("id") or "", tile_w - 8, label_size)
        draw.text((x + tile_w / 2, y + tile_h + 2), label, font=font, fill=TEXT_COLOR, anchor="ma")
    return sheet


def save_sheet(image, output: str | os.PathLike[str], quality: int = 90) -> None:
    """Write the JPEG atomically (a temporary sibling is replaced only when complete)."""
    final = Path(output)
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name(f"{final.stem}.sftmp{final.suffix or '.jpg'}")
    try:
        image.save(tmp, format="JPEG", quality=quality, subsampling=0, optimize=True)
        os.replace(tmp, final)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def generate(spec: dict[str, Any], curve_source: str | None = None,
             progress: Progress | None = None) -> dict[str, Any]:
    """Render the requested films of one photo and write the combined sample sheet."""
    from spektrafilm import simulate
    from spektrafilm.utils.io import load_image_oiio
    from .preview import box_downscale, prophoto_linear_to_srgb
    from .render import RENDER_DEFAULTS

    t0 = time.time()
    films = [str(f) for f in (spec.get("films") or [])]
    include_original = bool(spec.get("include_original", True))
    if not films and not include_original:
        raise ValueError("select at least one film or the original")
    output = spec.get("output")
    if not output:
        raise ValueError("output path is required")
    size = max(MIN_SIZE, min(MAX_SIZE, int(spec.get("size") or DEFAULT_SIZE)))
    names = {p["id"]: p["name"] for p in params_map.list_profile_infos()}
    total = len(films) + (1 if include_original else 0) + 1
    progress = progress or Progress(spec.get("progress_file"), spec.get("cancel_file"), total)
    result: dict[str, Any] = {"status": "ok", "output": str(output), "size": size,
                              "tiles": [], "failed": []}
    try:
        progress.update(0, "Loading the Lightroom render")
        rendered = load_image_oiio(str(spec["input"]))[..., :3].astype(np.float64)
        rendered = np.clip(box_downscale(rendered, size), 0.0, 1.0)
        curve = color.ToneCurve(color.load_acr3_table(curve_source))
        scene = color.adobe_rendered_to_scene(rendered, curve)
        # The reference is the Lightroom-rendered photo without a film, display-referred.
        reference = prophoto_linear_to_srgb(color.gamma18_decode(rendered))

        tiles: list[dict[str, Any]] = []
        steps = 0
        if include_original:
            tiles.append({"id": "original", "label": spec.get("original_label") or "Original (no film)",
                          "img": reference})
            steps += 1
            progress.update(steps, "Original")
        for i, film in enumerate(films):
            if progress.cancelled():
                result["status"] = "cancelled"
                break
            name = names.get(film, film)
            progress.update(steps, f"Rendering {name} ({i + 1}/{len(films)})")
            try:
                params = params_map.build_params({"film": film}, RENDER_DEFAULTS)
                params.io.upscale_factor = 1.0
                params.io.input_color_space = "ProPhoto RGB"
                params.io.input_cctf_decoding = False
                params.io.output_color_space = "sRGB"
                params.io.output_cctf_encoding = True
                out = np.clip(simulate(scene, params), 0.0, 1.0)
                tiles.append({"id": film, "label": name, "img": out})
                del out
            except Exception as exc:  # noqa: BLE001 - one bad film must not lose the others
                result["failed"].append({"id": film, "name": name,
                                         "error": f"{type(exc).__name__}: {exc}"})
            steps += 1
            gc.collect()

        if result["status"] != "cancelled":
            if not tiles:
                raise RuntimeError("no samples were rendered")
            progress.update(steps, "Composing the sample sheet")
            columns = spec.get("columns", 0)
            title = spec.get("title")
            if title is None:
                title = Path(str(spec["input"])).name
            sheet = compose_sheet(tiles, columns, title or None)
            save_sheet(sheet, output)
            result["width"], result["height"] = sheet.size
            result["tiles"] = [{"id": t["id"], "label": t["label"]} for t in tiles]
            if result["failed"]:
                result["status"] = "partial"
            progress.update(total, "Done")
    except Exception as exc:  # noqa: BLE001 - reported through result_file
        result["status"] = "failed"
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["trace"] = traceback.format_exc()
    result["seconds"] = round(time.time() - t0, 2)
    if spec.get("result_file"):
        write_json_atomic(spec["result_file"], result)
    return result

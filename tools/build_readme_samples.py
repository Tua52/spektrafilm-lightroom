#!/usr/bin/env python3
"""Render the README showcase images and composites with the bundled engine.

The source photographs are Pexels photos already credited in
``tools/film_sample_sources.json`` (the same catalogue used by the in-plugin
Film Explorer). This script crops them, converts them to scene-linear ProPhoto,
runs them through the Lightroom plug-in's own parameter mapping, and writes:

* ``docs/img/samples/`` — the portrait, landscape, night and technique renders
  used by the README, plus a ``CREDITS.md`` file;
* ``docs/img/readme-banner.jpg`` — a three-panel banner built from three of the
  renders;
* ``docs/img/film-library.jpg`` — a wall of all 35 Film Explorer samples.

Run it with the managed plug-in runtime or another environment that has Pillow,
numpy, colour-science and the bundled spektrafilm engine installed:

    <plugin-runtime>/bin/python tools/build_readme_samples.py

The renders use the default look of each stock unless a variant lists
overrides. They are Spektrafilm simulations, not scans of physical film.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "spektrafilm.lrplugin"
BRIDGE = PLUGIN / "bridge"
CATALOG = PLUGIN / "film-catalog.json"
SOURCES = ROOT / "tools" / "film_sample_sources.json"
OUT = ROOT / "docs" / "img" / "samples"
IMG = ROOT / "docs" / "img"
WIDTH = 1600
JPEG_QUALITY = 88

# A variant is (file key, film profile or None for the neutral reference,
# parameter overrides). The keys are also the file names without ".jpg".
GROUPS = {
    "portrait": {
        "source": "kodak_gold_200",
        "size": (720, 1080),
        "ratio": 2 / 3,
        "crop_top": 0,
        "variants": [
            ("reference", None, {}),
            ("portra-400", "kodak_portra_400", {}),
            ("ektar-100", "kodak_ektar_100", {}),
            ("gold-200", "kodak_gold_200", {}),
            ("pro-400h", "fujifilm_pro_400h", {}),
            ("velvia-100", "fujifilm_velvia_100", {}),
            ("kodachrome-64", "kodak_kodachrome_64", {}),
            ("tri-x-400", "kodak_tri_x_400", {}),
        ],
    },
    "alpine": {
        "source": "kodak_kodachrome_64",
        "size": (1080, 810),
        "ratio": 4 / 3,
        "crop_top": 700,
        "variants": [
            ("reference", None, {}),
            ("ektar-100", "kodak_ektar_100", {}),
            ("velvia-100", "fujifilm_velvia_100", {}),
            ("tri-x-400", "kodak_tri_x_400", {}),
        ],
    },
    "night": {
        "source": "kodak_vision3_500t",
        "size": (1080, 720),
        "ratio": 3 / 2,
        "crop_top": 0,
        "variants": [
            ("reference", None, {}),
            ("vision3-500t", "kodak_vision3_500t", {}),
            ("vision3-500t-halation", "kodak_vision3_500t", {
                "film_render.halation.halation_amount": 1.8,
                "film_render.halation.boost_ev": 2.5,
            }),
            ("vision3-500t-pro-mist", "kodak_vision3_500t", {
                "camera.diffusion_filter.active": True,
                "camera.diffusion_filter.strength": 0.5,
            }),
            ("c200", "fujifilm_c200", {}),
            ("tri-x-400", "kodak_tri_x_400", {}),
        ],
    },
    "technique": {
        "source": "kodak_gold_200",
        "size": (720, 1080),
        "ratio": 2 / 3,
        "crop_top": 0,
        "variants": [
            ("negative-scan", "kodak_portra_400", {"io.scan_film": True}),
            ("warm-print", "kodak_portra_400", {
                "enlarger.y_filter_shift": -6,
                "enlarger.m_filter_shift": -2,
            }),
            ("overexposed", "kodak_portra_400", {
                "camera.exposure_compensation_ev": 2.0,
            }),
        ],
    },
    # The camera portrait is the left panel of the README banner.
    "hero": {
        "source": "kodak_portra_400",
        "size": (720, 1080),
        "ratio": 2 / 3,
        "crop_top": 0,
        "variants": [
            ("portra-400", "kodak_portra_400", {}),
        ],
    },
}

BANNER = (
    "hero-portra-400.jpg",
    "alpine-velvia-100.jpg",
    "night-vision3-500t-halation.jpg",
)
BANNER_LABELS = (
    "Kodak Portra 400",
    "Fujifilm Velvia 100",
    "Kodak Vision3 500T · halation boost",
)
def _configure_imports() -> None:
    """Keep cache directories writable, enable the B&W pack and prefer the GPU."""
    for key, default in {
        "NUMBA_CACHE_DIR": "/tmp/spektrafilm-readme-numba",
        "MPLCONFIGDIR": "/tmp/spektrafilm-readme-matplotlib",
        "XDG_CACHE_HOME": "/tmp/spektrafilm-readme-cache",
    }.items():
        os.environ.setdefault(key, default)
        Path(os.environ[key]).mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("SPEKTRAFILM_LR_PROFILE_PACKS", "flx-bw")
    os.environ.setdefault("SPEKTRAFILM_LR_GPU", "1")
    sys.path.insert(0, str(BRIDGE))


def _source_path(source_id: str, source: dict, source_dir: Path) -> Path:
    path = source_dir / f"{source_id}.jpg"
    if path.exists():
        return path
    source_dir.mkdir(parents=True, exist_ok=True)
    url = source["image_url"] + f"?auto=compress&cs=tinysrgb&w={WIDTH}"
    print(f"Downloading {source_id}: {source['page_url']}")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        path.write_bytes(response.read())
    return path


def _crop_and_resize(image, size: tuple[int, int], ratio: float, crop_top: int):
    from PIL import Image

    width, height = image.size
    if width / height > ratio:
        crop_width = min(width, round(height * ratio))
        left = (width - crop_width) // 2
        image = image.crop((left, 0, left + crop_width, height))
    else:
        crop_height = min(height, round(width / ratio))
        top = max(0, min(crop_top, height - crop_height))
        image = image.crop((0, top, width, top + crop_height))
    return image.resize(size, Image.Resampling.LANCZOS)


def _scene(image):
    """sRGB display pixels → scene-linear ProPhoto RGB."""
    import colour
    import numpy as np

    display = np.asarray(image, dtype=np.float64) / 255.0
    linear_srgb = colour.cctf_decoding(display)
    return colour.RGB_to_RGB(linear_srgb, "sRGB", "ProPhoto RGB")


def _reference(scene):
    """A neutral sRGB conversion of the scene, without any film simulation."""
    import colour
    import numpy as np

    linear = colour.RGB_to_RGB(scene, "ProPhoto RGB", "sRGB")
    luminance = linear @ np.array([0.2126, 0.7152, 0.0722])
    gain = 0.09 / np.exp(np.log(np.clip(luminance, 1e-4, None)).mean())
    return colour.cctf_encoding(np.clip(linear * gain, 0, 1))


def _save(array, destination: Path) -> None:
    import numpy as np
    from PIL import Image

    rgb = np.clip(array, 0, 1)
    pixels = (rgb * 255 + 0.5).astype(np.uint8)
    temporary = destination.with_name(destination.stem + ".sftmp.jpg")
    Image.fromarray(pixels).save(
        temporary, quality=JPEG_QUALITY, optimize=True, subsampling=0)
    os.replace(temporary, destination)


def _manifest() -> dict:
    return json.loads(CATALOG.read_text(encoding="utf-8"))


def _film_names() -> dict[str, str]:
    return {film["id"]: film["name"] for film in _manifest()["films"]}


def _credits(groups: dict, sources: dict, license_info: dict) -> str:
    uses: dict[str, list[str]] = {}
    file_sources: dict[str, str] = {}
    for group_name, group in GROUPS.items():
        if group_name not in groups:
            continue
        source_id = group["source"]
        for key, film, _overrides in group["variants"]:
            label = "reference" if film is None else film
            uses.setdefault(source_id, []).append(f"{group_name}/{key} ({label})")
            file_sources[f"{group_name}-{key}.jpg"] = source_id
    for filename in BANNER:
        source_id = file_sources.get(filename)
        if source_id is not None and "README banner" not in uses.setdefault(source_id, []):
            uses[source_id].append("README banner")
    lines = [
        "# README sample credits",
        "",
        "The sample images and the README banner are Spektrafilm simulations, not scans",
        "of physical film. They were rendered with the plug-in bridge's own parameter",
        f"mapping from Pexels source photographs used under the [{license_info['name']}]({license_info['url']}).",
        "Each source was cropped and resized by `tools/build_readme_samples.py`; the",
        "default look of each stock is used unless the README or the script lists an",
        "override. The 35-image Film Explorer mosaic uses the samples credited in",
        "[`spektrafilm.lrplugin/catalog-images/CREDITS.md`](../../spektrafilm.lrplugin/catalog-images/CREDITS.md).",
        "",
    ]
    for source_id in sorted(uses):
        source = sources[source_id]
        lines += [
            f"## {source_id}",
            "",
            f"- Photographer: {source['photographer']}",
            f"- Source: [{source['source']}]({source['page_url']})",
            f"- License: [{license_info['name']}]({license_info['url']})",
            f"- Description: {source['alt']}",
            f"- Used for: {', '.join(uses[source_id])}",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"


def _font(size: int):
    from PIL import ImageFont

    candidates = (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for candidate in candidates:
        if Path(candidate).is_file():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    return ImageFont.load_default(size=size)


def build_banner(out_dir: Path) -> Path:
    """Three-panel README banner made from three real renders."""
    from PIL import Image, ImageDraw, ImageOps

    width, height, gap = 1600, 520, 6
    panel = (width - gap * 2) // 3
    canvas = Image.new("RGB", (width, height), (8, 10, 13))
    draw = ImageDraw.Draw(canvas)
    font = _font(26)
    for index, (filename, label) in enumerate(zip(BANNER, BANNER_LABELS)):
        image = ImageOps.fit(
            Image.open(out_dir / filename).convert("RGB"), (panel, height),
            method=Image.Resampling.LANCZOS, centering=(0.5, 0.45))
        x = index * (panel + gap)
        canvas.paste(image, (x, 0))
        shade = Image.new("RGBA", (panel, height), (0, 0, 0, 0))
        shade_draw = ImageDraw.Draw(shade)
        for y in range(height - 130, height):
            alpha = int(170 * (y - (height - 130)) / 130)
            shade_draw.line([(0, y), (panel, y)], fill=(0, 0, 0, alpha))
        shaded = Image.alpha_composite(image.convert("RGBA"), shade).convert("RGB")
        canvas.paste(shaded, (x, 0))
        draw.text((x + 24, height - 52), label, fill=(255, 255, 255),
                  font=font, stroke_width=1, stroke_fill=(0, 0, 0))
    destination = IMG / "readme-banner.jpg"
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, quality=JPEG_QUALITY, optimize=True)
    return destination


def build_film_library_image(out_dir: Path) -> Path:
    """A 35-tile wall of the Film Explorer samples, grouped by film type."""
    from PIL import Image

    films = _manifest()["films"]
    order = (
        [film for film in films if film["type"] == "color_negative"]
        + [film for film in films if film["type"] == "slide"]
        + [film for film in films if film["type"] == "bw"]
    )
    width, margin, gap, columns = 1600, 24, 8, 5
    tile_width = (width - 2 * margin - (columns - 1) * gap) // columns
    tile_height = round(tile_width * 2 / 3)
    rows = (len(order) + columns - 1) // columns
    height = 2 * margin + rows * tile_height + (rows - 1) * gap
    canvas = Image.new("RGB", (width, height), (10, 12, 15))
    for index, film in enumerate(order):
        image = Image.open(PLUGIN / film["image"]["file"]).convert("RGB")
        source_width, source_height = image.size
        ratio = 3 / 2
        if source_width / source_height > ratio:
            crop_width = round(source_height * ratio)
            left = (source_width - crop_width) // 2
            image = image.crop((left, 0, left + crop_width, source_height))
        else:
            crop_height = round(source_width / ratio)
            top = (source_height - crop_height) // 2
            image = image.crop((0, top, source_width, top + crop_height))
        image = image.resize((tile_width, tile_height), Image.Resampling.LANCZOS)
        x = margin + (index % columns) * (tile_width + gap)
        y = margin + (index // columns) * (tile_height + gap)
        canvas.paste(image, (x, y))
    destination = IMG / "film-library.jpg"
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, quality=JPEG_QUALITY, optimize=True)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--source-dir", type=Path, default=Path("/tmp/spektrafilm-readme-sources"),
        help="cache for the downloaded Pexels source photos")
    parser.add_argument(
        "--only", nargs="*", choices=sorted(GROUPS),
        help="render only these groups (composites are still rebuilt from existing files)")
    parser.add_argument(
        "--out", type=Path, default=OUT, help="output folder for the sample renders")
    args = parser.parse_args(argv)

    _configure_imports()
    import colour  # noqa: F401 - imported early to surface a missing dependency
    import numpy as np  # noqa: F401
    from PIL import Image, ImageOps
    from spektrafilm import simulate
    from spektrafilm_lr_bridge.params_map import build_params
    from spektrafilm_lr_bridge.render import RENDER_DEFAULTS

    manifest = json.loads(SOURCES.read_text(encoding="utf-8"))
    selected = set(args.only or GROUPS)
    args.out.mkdir(parents=True, exist_ok=True)
    for group_name, group in GROUPS.items():
        if group_name not in selected:
            continue
        source_id = group["source"]
        source = manifest["sources"][source_id]
        path = _source_path(source_id, source, args.source_dir)
        image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
        image = _crop_and_resize(image, tuple(group["size"]), group["ratio"], group["crop_top"])
        scene = _scene(image)
        for key, film, overrides in group["variants"]:
            destination = args.out / f"{group_name}-{key}.jpg"
            started = time.monotonic()
            if film is None:
                _save(_reference(scene), destination)
                label = "reference"
            else:
                params = build_params(
                    {"film": film, "overrides": overrides or {}}, RENDER_DEFAULTS)
                _save(simulate(scene, params), destination)
                label = film
            print(f"{group_name}/{key} <- {label} ({time.monotonic() - started:.1f}s)")

    (args.out / "CREDITS.md").write_text(
        _credits(selected, manifest["sources"], manifest["license"]), encoding="utf-8")

    for builder in (build_banner, build_film_library_image):
        try:
            print(builder(args.out))
        except FileNotFoundError as exc:
            print(f"skipped {builder.__name__}: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

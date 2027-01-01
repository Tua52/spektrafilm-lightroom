#!/usr/bin/env python3
"""Render the Film Explorer catalog samples with the bundled Spektrafilm engine.

Run this with the managed Lightroom plugin runtime (or another environment that
has Pillow, numpy, colour-science and spektrafilm installed):

    <plugin-runtime>/bin/python tools/build_film_samples.py

The source photographs are licensed Pexels photographs (see
``film_sample_sources.json``). They are cropped to 3:2, resized to 960x640 and
rendered with each stock's default Spektrafilm profile. The results are
simulated samples, not scans of physical film, and retain no source metadata.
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
OUT = PLUGIN / "catalog-images"
WIDTH = 1600
OUTPUT_SIZE = (960, 640)
THUMBNAIL_SIZE = (384, 256)
TARGET_RATIO = 3 / 2


def _configure_imports() -> None:
    """Keep numba/matplotlib caches writable and enable the bundled B&W pack."""
    for key, default in {
        "NUMBA_CACHE_DIR": "/tmp/spektrafilm-catalog-numba",
        "MPLCONFIGDIR": "/tmp/spektrafilm-catalog-matplotlib",
        "XDG_CACHE_HOME": "/tmp/spektrafilm-catalog-cache",
    }.items():
        os.environ.setdefault(key, default)
        Path(os.environ[key]).mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("SPEKTRAFILM_LR_PROFILE_PACKS", "flx-bw")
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


def _prepare_image(path: Path, crop_top: int):
    from PIL import Image, ImageOps
    import colour
    import numpy as np

    image = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    width, height = image.size
    if width / height > TARGET_RATIO:
        crop_width = min(width, round(height * TARGET_RATIO))
        left = (width - crop_width) // 2
        image = image.crop((left, 0, left + crop_width, height))
    else:
        crop_height = min(height, round(width / TARGET_RATIO))
        top = max(0, min(int(crop_top), height - crop_height))
        image = image.crop((0, top, width, top + crop_height))
    image = image.resize(OUTPUT_SIZE, Image.Resampling.LANCZOS)
    display = np.asarray(image, dtype=np.float64) / 255.0
    lin_srgb = colour.cctf_decoding(display)
    return colour.RGB_to_RGB(lin_srgb, "sRGB", "ProPhoto RGB")


def _credits(sources: dict, films: dict, license_info: dict) -> str:
    lines = [
        "# Film Explorer sample credits",
        "",
        "The sample images are Spektrafilm simulations, not scans of physical film.",
        "Each stock uses its own distinct source photograph and was rendered with its",
        f"default profile and settings. Source photographs are used under the [{license_info['name']}]({license_info['url']}).",
        "Each source was cropped to 3:2, resized to 960x640, and rendered through the engine.",
        "",
    ]
    by_source: dict[str, list[str]] = {}
    for film_id, source_id in films.items():
        by_source.setdefault(source_id, []).append(film_id)
    for source_id, source in sources.items():
        lines += [
            f"## {source_id}",
            "",
            f"- Photographer: {source['photographer']}",
            f"- Source: [{source['source']}]({source['page_url']})",
            f"- License: [{license_info['name']}]({license_info['url']})",
            f"- Description: {source['alt']}",
            f"- Used for: {', '.join(sorted(by_source.get(source_id, [])))}",
            "",
        ]
    return "\n".join(lines).rstrip() + "\n"


def _write_thumbnail(image, destination: Path) -> None:
    from PIL import Image

    thumbnail = image.copy()
    thumbnail.thumbnail(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)
    thumbnail.save(destination, quality=82, optimize=True, subsampling=1)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-dir", type=Path, default=Path("/tmp/spektrafilm-content-sources"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--only", nargs="*", help="render only these film stock ids")
    parser.add_argument("--force", action="store_true", help="re-render existing samples")
    args = parser.parse_args(argv)

    _configure_imports()
    from PIL import Image
    import numpy as np
    from spektrafilm import simulate
    from spektrafilm_lr_bridge.params_map import build_params

    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    manifest = json.loads(SOURCES.read_text(encoding="utf-8"))
    films = {film["id"]: film for film in catalog["films"]}
    mapping = manifest["films"]
    missing = sorted(set(films) - set(mapping))
    extra = sorted(set(mapping) - set(films))
    if missing or extra:
        raise SystemExit(f"sample mapping mismatch: missing={missing} extra={extra}")
    if len(set(mapping.values())) != len(mapping):
        raise SystemExit("each film must use a distinct sample source")
    used = [manifest["sources"][mapping[film_id]] for film_id in films]
    if len({source["page_url"] for source in used}) != len(used):
        raise SystemExit("sample source pages must be unique")
    if len({source["image_url"] for source in used}) != len(used):
        raise SystemExit("sample source images must be unique")
    args.out.mkdir(parents=True, exist_ok=True)
    thumbnails = args.out / "thumbs"
    thumbnails.mkdir(parents=True, exist_ok=True)

    selected = set(args.only or films)
    for index, (film_id, film) in enumerate(films.items(), 1):
        if film_id not in selected:
            continue
        destination = args.out / f"{film_id}.jpg"
        if destination.exists() and not args.force:
            if not (thumbnails / destination.name).exists():
                _write_thumbnail(Image.open(destination), thumbnails / destination.name)
            print(f"[{index}/{len(films)}] skip existing {film_id}")
            continue
        source_id = mapping[film_id]
        source = manifest["sources"][source_id]
        source_path = _source_path(source_id, source, args.source_dir)
        scene = _prepare_image(source_path, source["crop_top"])
        profile = next((p["id"] for p in film["profiles"] if p.get("variant") == "base"),
                       film["profiles"][0]["id"])
        started = time.monotonic()
        params = build_params({"film": profile})
        result = simulate(scene, params)
        rgb = np.clip(result, 0, 1)
        tmp = destination.with_name(destination.stem + ".sftmp.jpg")
        image = Image.fromarray((rgb * 255 + 0.5).astype(np.uint8))
        image.save(
            tmp, quality=88, optimize=True, subsampling=0)
        os.replace(tmp, destination)
        _write_thumbnail(image, thumbnails / destination.name)
        print(f"[{index}/{len(films)}] {film_id} <- {source_id} / {profile} "
              f"({time.monotonic() - started:.1f}s)")

    (args.out / "CREDITS.md").write_text(
        _credits(manifest["sources"], mapping, manifest["license"]), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

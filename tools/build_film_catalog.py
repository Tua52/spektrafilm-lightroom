#!/usr/bin/env python3
"""Build the provisional Film Explorer catalog from bundled film profiles.

The prototype only needs the stock and profile metadata that already ships with
the plug-in. Descriptions, ISO values, images, tags and editorial fields are
deliberately absent: those will come from the separate catalog-content phase.

Usage:
    python tools/build_film_catalog.py
    python tools/build_film_catalog.py --check
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "spektrafilm.lrplugin"
WHEEL = PLUGIN / "vendor" / "spektrafilm-0.3.4-py3-none-any.whl"
PACK_DIR = PLUGIN / "profile-packs" / "flx-bw"
OUT = PLUGIN / "film-catalog.json"
CONTENT = ROOT / "tools" / "film_content.json"
SAMPLES = ROOT / "tools" / "film_sample_sources.json"

FORMAT = "spektrafilm-lr-film-catalog"
FORMAT_VERSION = 1
CONTENT_FORMAT = "spektrafilm-lr-film-content"
SAMPLES_FORMAT = "spektrafilm-lr-film-sample-sources"

CATEGORIES = (
    {
        "id": "all",
        "kind": "all",
        "labels": {"en": "All Films"},
    },
    {
        "id": "color_negative",
        "kind": "tags",
        "tags": ["color_negative"],
        "labels": {"en": "Color Negative"},
    },
    {
        "id": "slide",
        "kind": "tags",
        "tags": ["slide"],
        "labels": {"en": "Color Reversal / Slide"},
    },
    {
        "id": "bw",
        "kind": "tags",
        "tags": ["bw"],
        "labels": {"en": "Black & White"},
    },
    {
        "id": "cinema",
        "kind": "tags",
        "tags": ["cinema"],
        "labels": {"en": "Cinema"},
    },
    {
        "id": "favorites",
        "kind": "favorites",
        "labels": {"en": "Favorites"},
    },
)

MANUFACTURERS = {
    "agfa": "Agfa",
    "fujifilm": "Fujifilm",
    "ilford": "Ilford",
    "kodak": "Kodak",
    "leica": "Leica",
}

# The render engine represents exposure variants as separate film profiles.
# The Explorer groups those profiles under one physical film stock; this map is
# the explicit relationship the engine metadata itself does not provide.
VARIANTS = {
    "kodak_portra_800": ("kodak_portra_800", "base", 0),
    "kodak_portra_800_push1": ("kodak_portra_800", "push1", 1),
    "kodak_portra_800_push2": ("kodak_portra_800", "push2", 2),
    "kodak_tri_x_400_push2": ("kodak_tri_x_400", "push2", 2),
}


def _film_wheel_profiles(wheel: Path) -> dict[str, dict]:
    profiles = {}
    pattern = re.compile(r"spektrafilm/data/profiles/([^/]+)\.json")
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            match = pattern.fullmatch(name)
            if not match or "__" in match.group(1):
                continue
            info = json.loads(archive.read(name)).get("info", {})
            if info.get("stage") == "filming" and info.get("support") == "film":
                profiles[match.group(1)] = info
    return profiles


def _pack_profiles(pack_dir: Path) -> dict[str, dict]:
    manifest = json.loads((pack_dir / "manifest.json").read_text(encoding="utf-8"))
    profiles = {}
    for entry in manifest.get("profiles", []):
        if entry.get("kind") != "filming":
            continue
        info = json.loads((pack_dir / entry["file"]).read_text(encoding="utf-8")).get("info", {})
        profiles[entry["id"]] = info
    return profiles


def _manufacturer(profile_id: str) -> str:
    prefix = profile_id.split("_", 1)[0]
    if prefix not in MANUFACTURERS:
        raise ValueError(f"no manufacturer mapping for profile {profile_id!r}")
    return MANUFACTURERS[prefix]


def _film_type(info: dict) -> str:
    if info.get("channel_model") == "bw":
        return "bw"
    if info.get("type") == "positive":
        return "slide"
    return "color_negative"


def _tags(info: dict, film_type: str) -> list[str]:
    tags = [film_type]
    if film_type == "slide":
        tags.append("reversal")
    if info.get("use") == "cine":
        tags.append("cinema")
    return tags


def _content_records(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != CONTENT_FORMAT or data.get("format_version") != 1:
        raise ValueError(f"{path} is not a version-1 Film Explorer content file")
    records = data.get("films")
    if not isinstance(records, dict):
        raise ValueError(f"{path} has no films object")
    return records


def _sample_manifest(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != SAMPLES_FORMAT or data.get("format_version") != 1:
        raise ValueError(f"{path} is not a version-1 sample-source manifest")
    return data


def _require_text(record: dict, key: str, film_id: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{film_id}: content field {key!r} must be non-empty text")
    return value.strip()


def _merge_content(film: dict, record: dict) -> None:
    film_id = film["id"]
    film["description"] = _require_text(record, "description", film_id)
    film["characteristics"] = _require_text(record, "characteristics", film_id)
    film["recommended_use"] = _require_text(record, "recommended_use", film_id)
    iso = record.get("iso")
    if not isinstance(iso, (int, float)) or isinstance(iso, bool) or iso <= 0:
        raise ValueError(f"{film_id}: iso must be a positive number")
    film["iso"] = int(iso) if float(iso).is_integer() else iso
    film["process"] = _require_text(record, "process", film_id)
    if isinstance(record.get("notes"), str) and record["notes"].strip():
        film["notes"] = record["notes"].strip()
    if isinstance(record.get("speed_label"), str) and record["speed_label"].strip():
        film["speed_label"] = record["speed_label"].strip()


def _merge_examples(film: dict, record: dict) -> None:
    """Attach the editorial link to real photographs taken with this stock."""
    film_id = film["id"]
    examples = record.get("examples")
    if not isinstance(examples, dict):
        raise ValueError(f"{film_id}: content field 'examples' must be an object")
    source = _require_text(examples, "source", film_id)
    url = _require_text(examples, "url", film_id)
    if not re.fullmatch(r"https?://[^\s]+", url):
        raise ValueError(f"{film_id}: examples url {url!r} must be an http(s) URL")
    film["examples"] = {"source": source, "url": url}


def _merge_sample(film: dict, source_id: str, samples: dict) -> None:
    film_id = film["id"]
    source = samples["sources"].get(source_id)
    if not isinstance(source, dict):
        raise ValueError(f"{film_id}: unknown sample source {source_id!r}")
    image = f"catalog-images/{film_id}.jpg"
    thumbnail = f"catalog-images/thumbs/{film_id}.jpg"
    for required in (image, thumbnail):
        if not (PLUGIN / required).is_file():
            raise ValueError(f"{film_id}: sample image {required!r} is missing")
    base = next((profile["id"] for profile in film["profiles"]
                 if profile.get("variant") == "base"), film["profiles"][0]["id"])
    film["thumbnail"] = thumbnail
    film["image"] = {
        "kind": "simulation",
        "profile": base,
        "file": image,
        "photographer": _require_text(source, "photographer", film_id),
        "source": _require_text(source, "source", film_id),
        "license": samples["license"]["name"],
        "license_url": samples["license"]["url"],
        "source_page": _require_text(source, "page_url", film_id),
        "source_image": _require_text(source, "image_url", film_id),
        "crop_top": source.get("crop_top"),
        "alt": _require_text(source, "alt", film_id),
    }


def build_catalog(wheel: Path = WHEEL, pack_dir: Path = PACK_DIR,
                  content_path: Path = CONTENT, samples_path: Path = SAMPLES) -> dict:
    engine = _film_wheel_profiles(wheel)
    pack = _pack_profiles(pack_dir)
    content = _content_records(content_path)
    samples = _sample_manifest(samples_path)
    # Engine profiles win when a pack tries to shadow the same id, matching
    # params_map.list_profile_infos().
    profiles = dict(pack)
    profiles.update(engine)

    groups: dict[str, list[dict]] = {}
    for profile_id, info in profiles.items():
        parent, variant, stops = VARIANTS.get(profile_id, (profile_id, "base", 0))
        if parent not in profiles:
            raise ValueError(f"variant {profile_id!r} has no parent profile {parent!r}")
        if variant != "base":
            expected_name = profiles[parent]["name"] + " (" + variant.replace("push", "Push ") + ")"
            if info.get("name") != expected_name:
                raise ValueError(
                    f"variant {profile_id!r} is named {info.get('name')!r}, expected {expected_name!r}"
                )
        groups.setdefault(parent, []).append(
            {"id": profile_id, "variant": variant, "push_stops": stops}
        )

    films = []
    for parent, entries in groups.items():
        info = profiles[parent]
        entries.sort(key=lambda entry: (entry["push_stops"], entry["id"]))
        films.append(
            {
                "id": parent,
                "name": info["name"],
                "manufacturer": _manufacturer(parent),
                "type": _film_type(info),
                "tags": _tags(info, _film_type(info)),
                "profiles": entries,
            }
        )
    films.sort(key=lambda film: (film["name"].casefold(), film["id"]))

    mapping = samples["films"]
    if set(mapping) != {film["id"] for film in films}:
        raise ValueError("sample mapping must cover exactly the catalog films")
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("each film must use a distinct sample source")
    used_sources = [samples["sources"][mapping[film["id"]]] for film in films]
    if len({source["page_url"] for source in used_sources}) != len(used_sources):
        raise ValueError("sample source pages must be unique")
    if len({source["image_url"] for source in used_sources}) != len(used_sources):
        raise ValueError("sample source images must be unique")
    for film in films:
        film_id = film["id"]
        if film_id not in content:
            raise ValueError(f"{film_id}: missing editorial content record")
        _merge_content(film, content[film_id])
        _merge_examples(film, content[film_id])
        _merge_sample(film, mapping[film_id], samples)

    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "content_status": "curated",
        "note": (
            "Curated Film Explorer catalog. Sample images are Spektrafilm simulations from "
            "the credited Pexels source photographs. Real-life example links point to "
            "Lomography film pages with photographs taken by its community."
        ),
        "categories": list(CATEGORIES),
        "films": films,
    }


def serialise(catalog: dict) -> str:
    return json.dumps(catalog, ensure_ascii=False, indent=2) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--wheel", type=Path, default=WHEEL)
    parser.add_argument("--pack-dir", type=Path, default=PACK_DIR)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="fail if the output differs")
    args = parser.parse_args(argv)

    text = serialise(build_catalog(args.wheel, args.pack_dir))
    if args.check:
        if not args.out.exists() or args.out.read_text(encoding="utf-8") != text:
            print(f"{args.out} is out of date; run this script to regenerate it.", file=sys.stderr)
            return 1
        return 0
    args.out.write_text(text, encoding="utf-8")
    print(f"Wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

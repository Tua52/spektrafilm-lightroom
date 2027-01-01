#!/usr/bin/env python3
"""Build the offline HTML Film Explorer from the Lightroom catalog.

    python tools/build_film_explorer.py
    python tools/build_film_explorer.py --check

The generated page (``help/film-explorer_en.html``) embeds
``film-catalog.json`` verbatim, so the web page and the Film Explorer inside
Lightroom Classic always show the same films, descriptions, categories and
sample images. Run this tool after the catalog changes; ``--check`` fails when
the bundled page is out of date.

The page is static and works from ``file://``: it needs no server, network or
extra files beyond the logo, the hero image and the ``catalog-images`` folder
next to the ``help`` directory. When the plug-in opens the page it passes the
current search, filters, sort, favorites and selected film in the URL fragment.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "spektrafilm.lrplugin"
CATALOG = PLUGIN / "film-catalog.json"
OUT = PLUGIN / "help"
ASSETS = Path(__file__).resolve().parent / "film_explorer"
TEMPLATE = ASSETS / "template.html"
STYLE = ASSETS / "explorer.css"
SCRIPT = ASSETS / "explorer.js"
PAGE = "film-explorer_en.html"
HERO = "film-explorer-hero.jpg"
HERO_SRC = ASSETS / HERO
HERO_TAIL = "Realistic film simulations for Lightroom Classic"
HERO_TYPES = (
    ("color_negative", "Color negative"),
    ("bw", "Black & white"),
    ("slide", "Slide"),
)

UI = {
    "skip": "Skip to the catalog",
    "subtitle": "Lightroom Classic documentation",
    "nav": "Documentation",
    "guide_user": "User guide",
    "guide_settings": "Settings",
    "guide_expert": "Expert guide",
    "guide_explorer": "Film Explorer",
    "hero_title": "Film Explorer",
    "hero_subtitle": "Browse the included films, read short descriptions and see example results.",
    "collection": "Collection",
    "search_placeholder": "Search films or manufacturers...",
    "search_label": "Search films or manufacturers",
    "manufacturer": "Manufacturer",
    "type": "Type",
    "iso": "ISO",
    "any_manufacturer": "All manufacturers",
    "any_type": "All types",
    "any_iso": "All ISO",
    "clear_filters": "Clear Filters",
    "sort": "Sort:",
    "sort_name_asc": "Name A–Z",
    "sort_name_desc": "Name Z–A",
    "sort_manufacturer": "Manufacturer A–Z",
    "sort_iso_asc": "ISO low to high",
    "sort_iso_desc": "ISO high to low",
    "view_toggle": "View",
    "view_grid": "Grid view",
    "view_list": "List view",
    "details": "Details",
    "details_tip": "Open details for {0}",
    "type_color_negative": "Color negative",
    "type_slide": "Color reversal / slide",
    "type_bw": "Black & white",
    "tag_cinema": "Cinema",
    "results_all": "{0} films",
    "results_filtered": "{0} of {1} films",
    "results_query": "{0} of {1} films for \"{2}\"",
    "no_results": "No films match this search.",
    "empty_catalog": "The catalog contains no films.",
    "no_filter_results": "No films match the current filters.",
    "no_category_results": "No films in this category.",
    "clear_search": "Clear search",
    "show_all": "Show All Films",
    "field_description": "Film description",
    "field_characteristics": "Film characteristics",
    "field_recommended_use": "Recommended use",
    "field_notes": "Notes",
    "sample_credit": "Sample: cropped source photo by {photographer}, {source} ({license}), "
                     "rendered with Spektrafilm using the default profile.",
    "profile_section": "Available Spektrafilm profiles",
    "profile_hint": "Push variants are separate profiles of the same film stock.",
    "profile_none": "No Spektrafilm profile is available for this film.",
    "variant_base": "Standard",
    "variant_push": "Push {0}",
    "examples_section": "Real-life examples",
    "examples_hint": "Real photographs taken with this film by the {0} community. "
                     "Opens in a new tab.",
    "examples_link": "See real-life photos on {0}",
    "profile_footer": "To apply a film to a photo, use the Film Explorer in Lightroom Classic.",
    "close": "Close",
    "noscript": "The Film Explorer needs JavaScript. Enable it and reload this page.",
    "footer_note": "Sample images are Spektrafilm simulations, not scans of physical film. "
                   "This page is generated from "
                   "the same catalog as the Film Explorer in Lightroom Classic; when opened from there it "
                   "carries over your favorites, search, filters and selected film. Favorites are read-only "
                   "here and are changed in Lightroom.",
}


def hero_meta(catalog: dict) -> str:
    """The one-line summary under the hero title, computed from the catalog."""
    films = catalog.get("films") or []
    count = len(films)
    label = "film" if count == 1 else "films"
    present = {film.get("type") for film in films}
    kinds = ", ".join(label_text for kind, label_text in HERO_TYPES if kind in present)
    parts = [f"{count} {label}"]
    if kinds:
        parts.append(kinds)
    parts.append(HERO_TAIL)
    return " · ".join(parts)


def validate_catalog(catalog: dict) -> None:
    if catalog.get("format") != "spektrafilm-lr-film-catalog":
        raise ValueError("the catalog is not a spektrafilm-lr-film-catalog file")
    films = catalog.get("films")
    if not isinstance(films, list) or not films:
        raise ValueError("the catalog contains no films")
    categories = catalog.get("categories")
    if not isinstance(categories, list) or not any(c.get("kind") == "all" for c in categories):
        raise ValueError("the catalog has no categories")
    for film in films:
        film_id = film.get("id") or "?"
        for key in ("thumbnail",):
            relative = film.get(key)
            if not isinstance(relative, str) or not (PLUGIN / relative).is_file():
                raise ValueError(f"{film_id}: sample image {relative!r} is missing")
        image = film.get("image") or {}
        relative = image.get("file")
        if not isinstance(relative, str) or not (PLUGIN / relative).is_file():
            raise ValueError(f"{film_id}: sample image {relative!r} is missing")
    if not (OUT / "spektrafilm_lr_logo.png").is_file():
        raise ValueError("help/spektrafilm_lr_logo.png is missing; run tools/build_help.py first")


def load_catalog(path: Path = CATALOG) -> dict:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    validate_catalog(catalog)
    return catalog


def build_page(catalog: dict | None = None, *,
               template: str | None = None, css: str | None = None,
               js: str | None = None) -> str:
    """Return one complete, self-contained HTML page."""
    catalog = load_catalog() if catalog is None else catalog
    template = TEMPLATE.read_text(encoding="utf-8") if template is None else template
    css = STYLE.read_text(encoding="utf-8") if css is None else css
    js = SCRIPT.read_text(encoding="utf-8") if js is None else js

    ui = dict(UI)
    ui["hero_meta"] = hero_meta(catalog)

    def safe_json(value: object) -> str:
        # A catalog string must never be able to close the JSON script block.
        return (json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                .replace("<", "\\u003c"))

    def ui_text(match: re.Match) -> str:
        key = match.group(1)
        if key not in ui:
            raise KeyError(f"missing UI string {key!r}")
        return html.escape(str(ui[key]), quote=True)

    doc = template.replace("{{CSS}}", css).replace("{{JS}}", js)
    doc = doc.replace("{{CATALOG_JSON}}", safe_json(catalog))
    doc = doc.replace("{{UI_JSON}}", safe_json(ui))
    doc = re.sub(r"\{\{UI:([a-z0-9_]+)\}\}", ui_text, doc)
    missing = re.findall(r"\{\{[^}]+\}\}", doc)
    if missing:
        raise ValueError(f"unfilled template placeholders: {sorted(set(missing))}")
    return doc


def build(out_dir: Path = OUT) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERO_SRC, out_dir / HERO)
    out = out_dir / PAGE
    out.write_text(build_page(), encoding="utf-8")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="fail if a bundled page differs from the generated one")
    parser.add_argument("--out", type=Path, default=OUT, help="output directory")
    args = parser.parse_args(argv)
    text = build_page(load_catalog())
    if args.check:
        path = args.out / PAGE
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            print(f"{path} is out of date; run tools/build_film_explorer.py to regenerate it.",
                  file=sys.stderr)
            return 1
        hero = args.out / HERO
        if not hero.is_file() or hero.read_bytes() != HERO_SRC.read_bytes():
            print(f"{hero} is out of date; run tools/build_film_explorer.py to regenerate it.",
                  file=sys.stderr)
            return 1
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(HERO_SRC, args.out / HERO)
    path = args.out / PAGE
    path.write_text(text, encoding="utf-8")
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

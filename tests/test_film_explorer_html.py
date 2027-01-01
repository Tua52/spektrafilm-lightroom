"""The HTML Film Explorer and its synchronization with the Lightroom catalog."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "spektrafilm.lrplugin"
HELP = PLUGIN / "help"
GUIDES = ("help", "settings", "expert")
PAGE = "film-explorer_en.html"
CATALOG_SCRIPT = re.compile(
    r'<script id="film-explorer-catalog" type="application/json">(.*?)</script>', re.S)
UI_SCRIPT = re.compile(
    r'<script id="film-explorer-ui" type="application/json">(.*?)</script>', re.S)


def _builder():
    spec = importlib.util.spec_from_file_location(
        "build_film_explorer", ROOT / "tools" / "build_film_explorer.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.language = ""
        self.hrefs: list[str] = []
        self.srcs: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "html":
            self.language = attributes.get("lang", "")
        if "src" in attributes:
            self.srcs.append(attributes["src"])
        if tag == "a" and "href" in attributes:
            self.hrefs.append(attributes["href"])


def parse(path: Path) -> Page:
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    return page


def page_text() -> str:
    return (HELP / PAGE).read_text(encoding="utf-8")


def embedded_catalog() -> dict:
    match = CATALOG_SCRIPT.search(page_text())
    assert match, PAGE
    return json.loads(match.group(1))


def embedded_ui() -> dict:
    match = UI_SCRIPT.search(page_text())
    assert match, PAGE
    return json.loads(match.group(1))


def test_generated_pages_are_current():
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools" / "build_film_explorer.py"), "--check"],
        cwd=ROOT, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr


def test_pages_embed_the_same_catalog_that_lightroom_loads():
    catalog = json.loads((PLUGIN / "film-catalog.json").read_text(encoding="utf-8"))
    assert embedded_catalog() == catalog
    # Every film's sample image exists next to the page's sibling asset folder.
    for film in catalog["films"]:
        assert (PLUGIN / film["thumbnail"]).is_file(), film["id"]
        assert (PLUGIN / film["image"]["file"]).is_file(), film["id"]


def test_page_is_english_only_and_uses_the_shared_ui_strings():
    builder = _builder()
    template = builder.TEMPLATE.read_text(encoding="utf-8")
    tokens = set(re.findall(r"\{\{UI:([a-z0-9_]+)\}\}", template))
    # hero_meta is computed from the catalog.
    assert tokens - {"hero_meta"} <= set(builder.UI), sorted(
        tokens - {"hero_meta"} - set(builder.UI))
    for key in ("skip", "collection", "clear_filters", "view_list", "footer_note"):
        assert key in builder.UI

    text = page_text()
    assert '<html lang="en">' in text
    assert 'id="film-explorer-catalog"' in text
    ui = embedded_ui()
    assert ui["guide_explorer"] == "Film Explorer"
    assert "switch_label" not in ui and "switch_title" not in ui
    assert ui["hero_meta"] == builder.hero_meta(embedded_catalog())
    assert not re.search(r"\{\{[^}]+\}\}", text)
    assert 'class="lang"' not in text and 'id="lang-switch"' not in text
    assert "_hu.html" not in text


def test_generated_page_inlines_the_layout_script_and_style_that_are_tested():
    builder = _builder()
    script = builder.SCRIPT.read_text(encoding="utf-8")
    style = builder.STYLE.read_text(encoding="utf-8")
    text = page_text()
    assert script in text
    assert style in text


def test_pages_link_to_the_guides_and_their_assets_exist():
    page = parse(HELP / PAGE)
    assert page.language == "en"
    for guide in GUIDES:
        assert f"{guide}_en.html" in page.hrefs, guide
    assert "spektrafilm_lr_logo.png" in page.srcs
    for target in list(page.hrefs) + list(page.srcs):
        if target.startswith(("http://", "https://", "#", "mailto:")):
            continue
        path = target.split("#", 1)[0]
        assert (HELP / path).is_file(), target


def test_page_hero_uses_the_bundled_film_explorer_photo():
    builder = _builder()
    text = page_text()
    assert 'url("film-explorer-hero.jpg")' in text
    assert "hero-art" not in text
    hero = HELP / "film-explorer-hero.jpg"
    assert hero.is_file()
    assert hero.read_bytes() == (builder.ASSETS / "film-explorer-hero.jpg").read_bytes()


def test_every_guide_links_to_the_film_explorer():
    for guide in GUIDES:
        page = parse(HELP / f"{guide}_en.html")
        assert PAGE in page.hrefs, guide


def test_html_has_no_favorite_star_controls_only_the_favorites_filter():
    """Favorites are set in Lightroom; the web page only filters by them."""
    builder = _builder()
    text = page_text()
    for removed in ("fav-btn", "category-star", "favorite_managed", "toast"):
        assert removed not in text, removed
    ui = embedded_ui()
    assert not any("favorit" in key for key in ui), sorted(ui)
    catalog = embedded_catalog()
    assert any(category["kind"] == "favorites" for category in catalog["categories"])
    assert "inCategory" in builder.SCRIPT.read_text(encoding="utf-8")


def test_card_images_open_details_and_return_focus_to_the_trigger():
    builder = _builder()
    script = builder.SCRIPT.read_text(encoding="utf-8")
    match = re.search(
        r"function buildCard\(film, index\) \{.*?\n  \}\n\n  function renderResults",
        script, re.S)
    assert match
    build_card = match.group(0)
    # The artwork is a real button, so a pointer click and Enter/Space both work.
    assert "var media = el('button', 'card-media');" in build_card
    assert "media.type = 'button';" in build_card
    assert "media.setAttribute('aria-label', format(UI.details_tip, [film.name]));" in build_card
    assert "media.setAttribute('aria-haspopup', 'dialog');" in build_card
    assert "media.addEventListener('click', function () { openDetail(film.id, media); });" in build_card
    assert "details.addEventListener('click', function () { openDetail(film.id, details); });" in build_card
    assert "if (opener && opener.isConnected) opener.focus();" in script
    style = builder.STYLE.read_text(encoding="utf-8")
    assert ".card-media:focus-visible { outline: 2px solid var(--accent);" in style
    assert "cursor: pointer;" in style


def test_detail_view_links_to_real_life_examples_after_the_film_details():
    builder = _builder()
    script = builder.SCRIPT.read_text(encoding="utf-8")
    ui = embedded_ui()
    assert ui["examples_section"] == "Real-life examples"
    assert ui["examples_hint"].startswith("Real photographs taken with this film")
    assert ui["examples_link"] == "See real-life photos on {0}"

    profile_at = script.index("content.appendChild(profileSection);")
    examples_at = script.index("var examples = film.examples;")
    note_at = script.index("content.appendChild(el('p', 'detail-note', UI.profile_footer));")
    assert profile_at < examples_at < note_at
    block = script[examples_at:note_at]
    assert "var examplesUrl = examples ? safeUrl(examples.url) : null;" in block
    assert "el('section', 'detail-section detail-examples')" in block
    assert "el('a', 'btn-examples', format(UI.examples_link, [examplesSource]))" in block
    assert "examplesLink.href = examplesUrl;" in block
    assert "examplesLink.target = '_blank';" in block
    assert "examplesLink.rel = 'noopener noreferrer';" in block

    for film in embedded_catalog()["films"]:
        assert film["examples"]["source"] == "Lomography", film["id"]
        assert re.fullmatch(
            r"https://www\.lomography\.com/films/[0-9]+-[a-z0-9-]+",
            film["examples"]["url"]), (film["id"], film["examples"]["url"])
    style = builder.STYLE.read_text(encoding="utf-8")
    assert ".btn-examples {" in style
    assert ".btn-examples:hover" in style
    assert ".detail-section .examples-hint" in style


def test_build_check_detects_a_stale_page(tmp_path):
    tool = str(ROOT / "tools" / "build_film_explorer.py")
    subprocess.run([sys.executable, tool, "--out", str(tmp_path)],
                   cwd=ROOT, check=True, capture_output=True)
    assert (tmp_path / "film-explorer-hero.jpg").is_file()
    ok = subprocess.run([sys.executable, tool, "--check", "--out", str(tmp_path)],
                        cwd=ROOT, check=False, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stderr
    page = tmp_path / PAGE
    page.write_text(page.read_text(encoding="utf-8") + " ", encoding="utf-8")
    stale = subprocess.run([sys.executable, tool, "--check", "--out", str(tmp_path)],
                           cwd=ROOT, check=False, capture_output=True, text=True)
    assert stale.returncode == 1
    assert PAGE in stale.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_web_core_matches_lightroom_search_filter_counts_and_sort():
    lua51 = pytest.importorskip("lupa.lua51")
    cases = [{"query": query} for query in (
        "", "portra", "Portra 800", "Cinema",
        "ISO 400", "c-41", "fine grain", "night", "push", "agfa apx", "slide",
        "no such film", "e",
    )]
    cases += [
        {"category": "cinema", "manufacturer": "Kodak", "sort": "iso_desc"},
        {"manufacturer": "Ilford", "type": "bw", "sort": "manufacturer"},
        {"category": "favorites", "favorites": ["kodak_portra_400", "ilford_hp5_plus", "future_film"]},
        {"query": "portra", "category": "favorites",
         "favorites": ["kodak_portra_400", "agfa_apx_100"], "sort": "name_desc"},
        {"category": "slide", "iso": "100", "sort": "iso_asc"},
        {"category": "bw", "type": "bw", "query": "e", "sort": "name_asc"},
        {"manufacturer": "Kodak", "type": "color_negative", "iso": "400", "sort": "iso_desc"},
        {"category": "favorites", "favorites": []},
    ]

    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"package.path = {json.dumps(str(PLUGIN / '?.lua'))} .. ';' .. package.path")
    lua.globals().cases_json = json.dumps(cases)
    lua.globals().catalog_path = str(PLUGIN / "film-catalog.json")
    expected = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local J = require 'JSON'
        local catalog = C.load(catalog_path)
        local cases = J.decode(cases_json)
        local results = {}
        for i, case in ipairs(cases) do
            local opts = {
                query = case.query, category = case.category,
                manufacturer = case.manufacturer, type = case.type, iso = case.iso,
                sort = case.sort, favorites = {},
            }
            for _, id in ipairs(case.favorites or {}) do opts.favorites[id] = true end
            local r = C.results(catalog, opts)
            local ids = {}
            for _, film in ipairs(r.films) do ids[#ids + 1] = film.id end
            results[i] = {
                ids = ids, counts = r.counts, total = r.total,
                category = r.category and r.category.id or nil,
            }
        end
        return J.encode({ results = results, facets = C.facets(catalog) })
    """))

    script = """
        const core = require(process.argv[1]);
        const fs = require('fs');
        const catalog = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
        core.indexCatalog(catalog);
        const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
        const results = cases.map((item) => {
          const options = Object.assign({}, item);
          if (Array.isArray(item.favorites)) options.favorites = new Set(item.favorites);
          const r = core.results(catalog, options);
          return {
            ids: r.films.map((film) => film.id), counts: r.counts, total: r.total,
            category: r.category ? r.category.id : null,
          };
        });
        process.stdout.write(JSON.stringify({ results, facets: core.facets(catalog) }));
    """
    actual = subprocess.run(
        ["node", "-e", script, str(ROOT / "tools" / "film_explorer" / "explorer.js"),
         str(PLUGIN / "film-catalog.json")],
        input=json.dumps(cases), text=True, capture_output=True, check=False,
    )
    assert actual.returncode == 0, actual.stderr
    assert json.loads(actual.stdout) == expected

"""Checks for the bundled offline HTML guides and their navigation."""
from __future__ import annotations

import importlib.util
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote

import pytest
from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parents[1]
HELP = ROOT / "spektrafilm.lrplugin" / "help"


def _build_help():
    spec = importlib.util.spec_from_file_location("build_help", ROOT / "tools" / "build_help.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids: set[str] = set()
        self.hrefs: list[str] = []
        self.language = ""

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "html":
            self.language = attributes.get("lang", "")
        if "id" in attributes:
            self.ids.add(attributes["id"])
        if tag == "a" and "href" in attributes:
            self.hrefs.append(attributes["href"])


def parse(path: Path) -> Page:
    page = Page()
    page.feed(path.read_text(encoding="utf-8"))
    return page


def test_guide_registry_has_english_sources():
    build_help = _build_help()
    assert set(build_help.GUIDES) == {"help", "settings", "expert"}
    for guide, source in build_help.GUIDES.items():
        assert source.endswith(".md"), guide
        assert (ROOT / "docs" / source).is_file(), source


def test_bundled_pages_exist_for_every_guide(tmp_path, monkeypatch):
    build_help = _build_help()
    monkeypatch.setattr(build_help, "OUT", tmp_path)

    for guide in build_help.GUIDE_ORDER:
        out = build_help.build(guide, None)
        assert out.is_file()

    outputs = {path.name for path in tmp_path.glob("*.html")}
    assert outputs == {f"{guide}_en.html" for guide in build_help.GUIDE_ORDER}
    assert (tmp_path / build_help.LOGO).is_file()


def test_navigation_and_local_links(tmp_path, monkeypatch):
    build_help = _build_help()
    monkeypatch.setattr(build_help, "OUT", tmp_path)
    for guide in build_help.GUIDE_ORDER:
        build_help.build(guide, None)

    pages = {path: parse(path) for path in tmp_path.glob("*.html")}
    for path, page in pages.items():
        assert page.language == "en"
        text = path.read_text(encoding="utf-8")
        assert 'class="brand-logo"' in text
        assert f'src="{build_help.LOGO}"' in text
        assert 'class="lang"' not in text
        assert not any("_hu.html" in href for href in page.hrefs)

        for guide in build_help.GUIDE_ORDER:
            assert f"{guide}_en.html" in page.hrefs
        # Every guide links to the HTML Film Explorer, which is built separately.
        assert build_help.EXPLORER_PAGE in page.hrefs
        assert (HELP / build_help.EXPLORER_PAGE).is_file()

        for href in page.hrefs:
            if href.endswith(".md"):
                pytest.fail(f"{path.name} still links to Markdown: {href}")
            if href.startswith("#"):
                assert unquote(href[1:]) in page.ids, (path.name, href)
                continue
            if not href.endswith(".html") and ".html#" not in href:
                continue
            target, _, fragment = href.partition("#")
            if target == build_help.EXPLORER_PAGE:
                assert (HELP / target).is_file(), (path.name, href)
                continue
            target_path = (path.parent / target).resolve()
            assert target_path in pages, (path.name, href)
            if fragment:
                assert unquote(fragment) in pages[target_path].ids, (path.name, href)


def test_headings_get_github_style_ids():
    build_help = _build_help()
    parser = MarkdownIt("commonmark", {"html": True}).enable("table")
    tokens = parser.parse("## 4. Expert settings\n")
    build_help.add_heading_ids(parser, tokens)
    assert tokens[0].attrGet("id") == "4-expert-settings"

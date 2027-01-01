"""Build the bundled HTML guides under spektrafilm.lrplugin/help/ from docs/*.md.

    python tools/build_help.py [--repo https://github.com/<user>/<repo>]

Each guide becomes a standalone HTML page with shared navigation and a language switch.
The spektrafilm logo is copied next to the pages so the offline guides keep their branding.
Links between bundled guides point to the generated HTML pages. Links to other Markdown
files point to the GitHub repository (taken from --repo or the ``origin`` git remote);
without a repository they are rendered as plain text.
"""
from __future__ import annotations

import argparse
import html
import posixpath
import re
import shutil
import subprocess
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = ROOT / "spektrafilm.lrplugin" / "help"
LOGO = "spektrafilm_lr_logo.png"
LOGO_SRC = ROOT / "spektrafilm.lrplugin" / "resources" / LOGO
GUIDES = {
    "help": {"en": "User_guide.md", "hu": "Felhasznaloi_utmutato.md"},
    "settings": {"en": "Settings_guide.md", "hu": "Settings_utmutato.md"},
    "expert": {"en": "Expert_guide.md", "hu": "Expert_utmutato.md"},
}
GUIDE_ORDER = ("help", "settings", "expert")
GUIDE_LABELS = {
    "en": {"help": "User guide", "settings": "Settings", "expert": "Expert guide"},
    "hu": {"help": "Felhasználói útmutató", "settings": "Beállítások", "expert": "Expert útmutató"},
}
UI_TEXT = {
    "en": {
        "subtitle": "Lightroom Classic documentation",
        "nav": "Documentation",
        "switch_title": "Switch to Hungarian",
    },
    "hu": {
        "subtitle": "Lightroom Classic dokumentáció",
        "nav": "Dokumentáció",
        "switch_title": "Váltás angolra",
    },
}
PAGES = {
    (guide, lang): f"{guide}_{lang}.html"
    for guide, languages in GUIDES.items()
    for lang in languages
}
PAGE_BY_SOURCE = {
    f"docs/{source}": PAGES[(guide, lang)]
    for guide, languages in GUIDES.items()
    for lang, source in languages.items()
}

CSS = """
:root {
  color-scheme: light dark;
  --bg: #f3f1ed; --surface: #ffffff; --text: #202327; --muted: #606a73;
  --line: #ded9d0; --line-soft: #ece8e1; --accent: #b30f2b;
  --accent-soft: #fbe9ec; --link: #095fa8; --code-bg: #f3f1ec;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0; color: var(--text); background: var(--bg);
  font: 16px/1.65 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
}
.topbar { background: var(--surface); border-bottom: 1px solid var(--line); }
.topbar-inner {
  max-width: 1080px; margin: 0 auto; padding: 12px 24px;
  display: flex; flex-wrap: wrap; align-items: center; gap: 10px 22px;
}
.brand {
  display: inline-flex; align-items: center; gap: 10px;
  color: var(--text); text-decoration: none; font-weight: 750; letter-spacing: -.015em;
}
.brand-logo {
  display: block; height: 42px; width: auto; background: #fff;
  border-radius: 8px; padding: 3px 6px;
}
.brand span { color: var(--muted); font-size: 12px; font-weight: 500; letter-spacing: .02em; }
.tabs { display: flex; flex-wrap: wrap; gap: 4px; }
.tabs a, .lang {
  color: var(--muted); text-decoration: none; font-size: 14px;
  padding: 5px 10px; border-radius: 999px;
}
.tabs a:hover, .lang:hover { color: var(--text); background: var(--code-bg); }
.tabs a[aria-current="page"] { color: var(--accent); background: var(--accent-soft); font-weight: 650; }
.lang { margin-left: auto; border: 1px solid var(--line); font-weight: 600; }
main { max-width: 960px; margin: 0 auto; padding: 28px 24px 64px; }
.page {
  background: var(--surface); border: 1px solid var(--line); border-radius: 16px;
  padding: 34px 42px 46px; box-shadow: 0 12px 34px rgba(28, 24, 18, .055);
}
h1 { margin: 0 0 22px; font-size: clamp(27px, 4vw, 36px); line-height: 1.18; letter-spacing: -.025em; }
h2 {
  margin: 40px 0 14px; padding-bottom: 7px; border-bottom: 1px solid var(--line-soft);
  font-size: 23px; line-height: 1.3; letter-spacing: -.01em;
}
h3 { margin: 28px 0 10px; font-size: 18px; line-height: 1.35; }
p { margin: 10px 0; }
ul, ol { padding-left: 1.7em; margin: 10px 0; }
li { margin: 5px 0; }
li > p { margin: 5px 0; }
a { color: var(--link); text-underline-offset: 2px; }
a:hover { text-decoration-thickness: 2px; }
code {
  background: var(--code-bg); border-radius: 5px; padding: 1px 5px;
  font: 90% ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
}
pre {
  margin: 16px 0; padding: 16px 18px; overflow-x: auto; background: var(--code-bg);
  border: 1px solid var(--line-soft); border-radius: 10px; line-height: 1.5;
}
pre code { padding: 0; background: transparent; font-size: 88%; }
blockquote { margin: 16px 0; padding: 2px 18px; border-left: 4px solid var(--accent); color: var(--muted); }
hr { margin: 34px 0; border: 0; border-top: 1px solid var(--line-soft); }
table { width: 100%; margin: 16px 0; border-collapse: collapse; font-size: 15px; }
th, td { padding: 9px 12px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--line-soft); }
th { background: var(--code-bg); font-weight: 700; }
tbody tr:nth-child(even) { background: color-mix(in srgb, var(--code-bg) 48%, transparent); }
img { max-width: 100%; height: auto; }
h1, h2, h3 { scroll-margin-top: 20px; }
@media (max-width: 640px) {
  .topbar-inner { padding: 10px 16px; gap: 6px 12px; }
  .brand span { display: none; }
  .lang { margin-left: 0; }
  main { padding: 16px 12px 40px; }
  .page { padding: 24px 20px 34px; border-radius: 12px; }
  table { display: block; overflow-x: auto; white-space: normal; }
  th, td { min-width: 150px; }
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #15171a; --surface: #1d2024; --text: #e4e7ea; --muted: #a2adb7;
    --line: #343a40; --line-soft: #2b3035; --accent: #ff778d;
    --accent-soft: #3a252b; --link: #81bfff; --code-bg: #252a2f;
  }
  .page { box-shadow: 0 14px 40px rgba(0, 0, 0, .22); }
}
@media print {
  body { background: white; color: black; }
  .topbar { display: none; }
  main { max-width: none; padding: 0; }
  .page { border: 0; box-shadow: none; padding: 0; }
  pre, table { break-inside: avoid; }
}
"""


def repo_url(arg: str | None) -> str | None:
    if arg:
        return arg.rstrip("/")
    try:
        url = subprocess.check_output(["git", "-C", str(ROOT), "remote", "get-url", "origin"],
                                      text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    url = re.sub(r"^git@github\.com:", "https://github.com/", url)
    return re.sub(r"\.git$", "", url) or None


def fix_links(md: str, repo: str | None) -> str:
    """Point guide links at bundled HTML and remaining Markdown links at GitHub."""
    def repl(m: re.Match) -> str:
        text, target = m.group(1), m.group(2)
        if re.match(r"^[a-z]+://|^#", target) or not target.split("#")[0].endswith(".md"):
            return m.group(0)
        path_part, _, anchor_part = target.partition("#")
        anchor = "#" + anchor_part if anchor_part else ""
        source = posixpath.normpath((Path("docs") / path_part).as_posix())
        local = PAGE_BY_SOURCE.get(source)
        if local:
            return f"[{text}]({local}{anchor})"
        if not repo:
            return text
        return f"[{text}]({repo}/blob/main/{source}{anchor})"

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl, md)


def slugify(text: str) -> str:
    """GitHub-style heading anchor, so the guides' Markdown contents links work offline."""
    text = re.sub(r"<[^>]+>", "", html.unescape(text)).strip().lower()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"\s+", "-", text)
    return text.strip("-") or "section"


def add_heading_ids(md: MarkdownIt, tokens) -> None:
    """Give headings stable anchors that match the links in the Markdown sources."""
    seen: dict[str, int] = {}
    for i, token in enumerate(tokens):
        if token.type != "heading_open" or token.attrGet("id"):
            continue
        inline = tokens[i + 1]
        text = "".join(
            child.content for child in (inline.children or [])
            if child.type in {"text", "code_inline", "html_inline"}
        ) or inline.content
        base = slugify(text)
        count = seen.get(base, 0)
        seen[base] = count + 1
        token.attrSet("id", base if count == 0 else f"{base}-{count}")


def navigation(lang: str, guide: str) -> str:
    other = "hu" if lang == "en" else "en"
    tabs = []
    for item in GUIDE_ORDER:
        href = PAGES[(item, lang)]
        current = ' aria-current="page"' if item == guide else ""
        tabs.append(f'<a href="{href}"{current}>{html.escape(GUIDE_LABELS[lang][item])}</a>')
    switch_label = "Magyar" if lang == "en" else "English"
    ui = UI_TEXT[lang]
    return (
        '<header class="topbar"><div class="topbar-inner">'
        f'<a class="brand" href="{PAGES[("help", lang)]}">'
        f'<img class="brand-logo" src="{LOGO}" alt="spektrafilm" width="200" height="81">'
        f'<span>{ui["subtitle"]}</span></a>'
        f'<nav class="tabs" aria-label="{ui["nav"]}">' + "".join(tabs) + "</nav>"
        f'<a class="lang" href="{PAGES[(guide, other)]}" lang="{other}" title="{ui["switch_title"]}">'
        f"{switch_label}</a>"
        "</div></header>"
    )


def build(guide: str, lang: str, repo: str | None) -> Path:
    md = fix_links((DOCS / GUIDES[guide][lang]).read_text(encoding="utf-8"), repo)
    parser = MarkdownIt("commonmark", {"html": True}).enable("table")
    tokens = parser.parse(md)
    add_heading_ids(parser, tokens)
    body = parser.renderer.render(tokens, parser.options, {})
    title = html.escape(md.splitlines()[0].lstrip("# ").strip())
    doc = (f'<!DOCTYPE html>\n<html lang="{lang}"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width, initial-scale=1">'
           f"<title>{title}</title><style>{CSS}</style></head><body>"
           f"{navigation(lang, guide)}\n<main><article class=\"page\">\n{body}"
           "</article></main></body></html>\n")
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(LOGO_SRC, OUT / LOGO)
    out = OUT / PAGES[(guide, lang)]
    out.write_text(doc, encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", help="GitHub repository URL used for links to other documents")
    args = ap.parse_args()
    repo = repo_url(args.repo)
    for guide in GUIDE_ORDER:
        for lang in GUIDES[guide]:
            print(build(guide, lang, repo))


if __name__ == "__main__":
    main()

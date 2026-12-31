"""Build the bundled HTML help (spektrafilm.lrplugin/help/help_<lang>.html) from the user guides.

    python tools/build_help.py [--repo https://github.com/<user>/<repo>]

Links to other Markdown files point to the GitHub repository (taken from --repo or the
``origin`` git remote); without a repository they are rendered as plain text.
"""
from __future__ import annotations

import argparse
import html
import re
import subprocess
from pathlib import Path

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = ROOT / "spektrafilm.lrplugin" / "help"
GUIDES = {"en": "User_guide.md", "hu": "Felhasznaloi_utmutato.md"}

CSS = """
body { font: 15px/1.55 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
       max-width: 860px; margin: 0 auto; padding: 24px 28px 60px; color: #222; background: #fafafa; }
h1 { font-size: 26px; border-bottom: 2px solid #c8102e; padding-bottom: 6px; }
h2 { font-size: 20px; margin-top: 34px; border-bottom: 1px solid #ddd; padding-bottom: 4px; }
h3 { font-size: 17px; margin-top: 24px; }
table { border-collapse: collapse; margin: 12px 0; width: 100%; }
th, td { border: 1px solid #ccc; padding: 6px 9px; text-align: left; vertical-align: top; }
th { background: #eee; }
code { background: #eee; padding: 1px 4px; border-radius: 3px; font-size: 90%; }
a { color: #0a5fb4; }
.nav { font-size: 13px; color: #666; margin-bottom: 18px; }
@media (prefers-color-scheme: dark) {
  body { background: #1e1e1e; color: #ddd; } th { background: #333; } code { background: #333; }
  th, td { border-color: #555; } h2 { border-color: #444; } a { color: #6cb0ff; } }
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
    """Point links to other Markdown files at GitHub (the HTML help has no copy of them)."""
    def repl(m: re.Match) -> str:
        text, target = m.group(1), m.group(2)
        if re.match(r"^[a-z]+://|^#", target) or not target.split("#")[0].endswith(".md"):
            return m.group(0)
        if not repo:
            return text
        path = re.sub(r"^docs/\.\./", "", (Path("docs") / target.split("#")[0]).as_posix())
        anchor = "#" + target.split("#", 1)[1] if "#" in target else ""
        return f"[{text}]({repo}/blob/main/{path}{anchor})"

    return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", repl, md)


def build(lang: str, repo: str | None) -> Path:
    md = fix_links((DOCS / GUIDES[lang]).read_text(encoding="utf-8"), repo)
    body = MarkdownIt("commonmark", {"html": True}).enable("table").render(md)
    title = html.escape(md.splitlines()[0].lstrip("# ").strip())
    other = "hu" if lang == "en" else "en"
    nav_label = {"en": "Magyar változat", "hu": "English version"}[lang]
    doc = (f'<!DOCTYPE html>\n<html lang="{lang}"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width, initial-scale=1">'
           f"<title>{title}</title><style>{CSS}</style></head><body>"
           f'<div class="nav"><a href="help_{other}.html">{nav_label}</a></div>\n{body}</body></html>\n')
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"help_{lang}.html"
    out.write_text(doc, encoding="utf-8")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", help="GitHub repository URL used for links to other documents")
    args = ap.parse_args()
    repo = repo_url(args.repo)
    for lang in GUIDES:
        print(build(lang, repo))


if __name__ == "__main__":
    main()

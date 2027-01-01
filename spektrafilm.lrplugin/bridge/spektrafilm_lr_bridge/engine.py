"""Identify the spektrafilm engine that is actually imported by this bridge.

The plugin pins a tested engine commit, but the user may install another source or a
local checkout. Recipes and support bundles should record what is really in use, not
the pin.
"""
from __future__ import annotations

import importlib.metadata
import json
import os
import re
import subprocess
from typing import Any
from urllib.parse import unquote, urlparse
from urllib.request import url2pathname


def _git_commit(directory: str) -> str | None:
    try:
        top = subprocess.run(["git", "-C", directory, "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, timeout=3)
        # An editable checkout inside another repository (for example a venv under a
        # project) must not be attributed to that parent repository's HEAD.
        if top.returncode != 0 or os.path.realpath(top.stdout.strip()) != os.path.realpath(directory):
            return None
        out = subprocess.run(["git", "-C", directory, "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return None
    commit = out.stdout.strip()
    if out.returncode == 0 and re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        return commit.lower()
    return None


def _archive_commit(url: str) -> str | None:
    """Commit from a GitHub/GitLab archive URL such as .../archive/<sha>.zip."""
    path = unquote(urlparse(url).path)
    m = re.search(r"/archive/(?:refs/(?:tags|heads)/)?([^/]+?)(?:\.zip|\.tar\.gz)$", path)
    if m and re.fullmatch(r"[0-9a-fA-F]{7,40}", m.group(1)):
        return m.group(1).lower()
    return None


def _build_info(package_dir: str, version: str | None = None) -> dict[str, Any] | None:
    """Return the build stamp inside a prebuilt engine wheel, if valid.

    Release wheels embed ``data/engine_build.json`` so an installation from a
    local wheel still records the upstream commit. An installed upstream wheel
    without that file simply has no build info.
    """
    try:
        with open(os.path.join(package_dir, "data", "engine_build.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("format") != "spektrafilm-lr-engine-build":
        return None
    commit = data.get("commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        return None
    if version and data.get("version") not in (None, version):
        return None
    source = data.get("source")
    return {
        "commit": commit.lower(),
        "source": source if isinstance(source, str) and source else None,
        "version": data.get("version"),
    }


def _apply_build_info(info: dict[str, Any], package_dir: str) -> None:
    """Fill commit/source from a wheel build stamp when direct_url lacks them."""
    if info.get("commit"):
        return
    build = _build_info(package_dir, info.get("version"))
    if not build:
        return
    info["commit"] = build["commit"]
    if build.get("source"):
        info["source"] = build["source"]


def engine_info() -> dict[str, Any]:
    """Version, install source and commit of the loaded spektrafilm package."""
    info: dict[str, Any] = {"version": None, "path": None, "source": None, "commit": None}
    try:
        import spektrafilm

        info["path"] = os.path.dirname(os.path.abspath(spektrafilm.__file__))
        try:
            info["version"] = importlib.metadata.version("spektrafilm")
        except importlib.metadata.PackageNotFoundError:
            info["version"] = getattr(spektrafilm, "__version__", None)
    except Exception as exc:  # noqa: BLE001 - reported by doctor / recipe
        info["error"] = f"{type(exc).__name__}: {exc}"
        return info

    try:
        raw = importlib.metadata.distribution("spektrafilm").read_text("direct_url.json")
        if raw:
            data = json.loads(raw)
            url = data.get("url")
            if url:
                info["source"] = url
                vcs = data.get("vcs_info") or {}
                if vcs.get("commit_id"):
                    info["commit"] = vcs["commit_id"]
                elif data.get("dir_info"):
                    info["commit"] = _git_commit(url2pathname(urlparse(url).path))
                else:
                    info["commit"] = _archive_commit(url)
    except Exception as exc:  # noqa: BLE001 - source metadata is best effort
        info["source_error"] = f"{type(exc).__name__}: {exc}"
    if info.get("path"):
        _apply_build_info(info, info["path"])
    try:
        from . import compute

        info["compute"] = compute.info()
    except Exception as exc:  # noqa: BLE001 - diagnostics must not break engine detection
        info["compute_error"] = f"{type(exc).__name__}: {exc}"
    return info

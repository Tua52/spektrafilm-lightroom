#!/usr/bin/env python3
"""Build the pinned spektrafilm engine wheel with an embedded build stamp.

The Lightroom plugin pins the spektrafilm engine (currently a GPU-capable fork) to one
commit in Runtime.lua and ships the resulting wheel in `spektrafilm.lrplugin/vendor`.
This tool rebuilds that wheel from the pinned source.
A small ``spektrafilm/data/engine_build.json`` file is added to the wheel so the
bridge can still report the upstream commit after installing from a local wheel
(where pip's ``direct_url.json`` has no GitHub archive commit).

    python tools/build_engine_wheel.py [--output-dir dist]

For local testing, pass ``--source-dir`` (a checkout of the pinned commit) or
``--archive`` (a previously downloaded GitHub archive) to avoid a download.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_LUA = ROOT / "spektrafilm.lrplugin" / "Runtime.lua"
BUILD_INFO_NAME = "engine_build.json"
BUILD_INFO_FORMAT = "spektrafilm-lr-engine-build"
MANIFEST_FORMAT = "spektrafilm-lr-engine-wheel"


def read_runtime_pin(runtime_lua: Path = RUNTIME_LUA) -> tuple[str, str]:
    """Return the engine commit and archive URL pinned in Runtime.lua."""
    text = runtime_lua.read_text(encoding="utf-8")
    commit_match = re.search(
        r"Runtime\.SPEKTRAFILM_COMMIT\s*=\s*'([0-9a-fA-F]{40})'", text)
    url_match = re.search(
        r"Runtime\.SPEKTRAFILM_URL\s*=\s*'([^']+)'\s*\.\.\s*"
        r"Runtime\.SPEKTRAFILM_COMMIT\s*\.\.\s*'([^']+)'", text, re.S)
    if not commit_match or not url_match:
        raise RuntimeError("could not read the engine pin from Runtime.lua")
    commit = commit_match.group(1).lower()
    return commit, url_match.group(1) + commit + url_match.group(2)


def _extract_archive(archive: Path, dest: Path) -> Path:
    dest = dest.resolve()
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            target = (dest / member.filename).resolve()
            if target != dest and dest not in target.parents:
                raise RuntimeError(f"unsafe path in archive: {member.filename}")
        zf.extractall(dest)
    roots = sorted({p.parent for p in dest.glob("*/pyproject.toml")})
    if len(roots) != 1:
        raise RuntimeError("the archive does not contain exactly one source tree")
    return roots[0]


def _copy_source(source_dir: Path, dest: Path) -> Path:
    target = dest / "source"
    shutil.copytree(
        source_dir, target,
        ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc", ".pytest_cache"))
    return target


def _download(url: str, dest: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "spektrafilm-lr-build"})
    with urllib.request.urlopen(request, timeout=120) as response, dest.open("wb") as out:
        shutil.copyfileobj(response, out)


def _version_and_package_root(source: Path) -> tuple[str, Path]:
    with (source / "pyproject.toml").open("rb") as f:
        version = str(tomllib.load(f)["project"]["version"])
    package_root = source / "src" / "spektrafilm"
    if not (package_root / "__init__.py").is_file():
        raise RuntimeError("source tree has no src/spektrafilm/__init__.py")
    return version, package_root


def inject_build_info(package_root: Path, commit: str, version: str, url: str) -> Path:
    """Write the build stamp into the package data directory."""
    data_dir = package_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    stamp = {
        "format": BUILD_INFO_FORMAT,
        "version": version,
        "commit": commit,
        "source": url,
    }
    path = data_dir / BUILD_INFO_NAME
    path.write_text(json.dumps(stamp, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _build_wheel(source: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
         "--wheel-dir", str(output_dir), str(source)],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("building the engine wheel failed:\n" + result.stdout + result.stderr)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _verify_wheel(wheel: Path, commit: str) -> None:
    with zipfile.ZipFile(wheel) as zf:
        try:
            raw = zf.read(f"spektrafilm/data/{BUILD_INFO_NAME}")
        except KeyError as exc:
            raise RuntimeError("built wheel has no engine build stamp") from exc
    stamp = json.loads(raw.decode("utf-8"))
    if stamp.get("format") != BUILD_INFO_FORMAT or stamp.get("commit") != commit:
        raise RuntimeError("built wheel carries an unexpected engine build stamp")


def build_engine_wheel(
        output_dir: Path,
        *,
        source_dir: Path | None = None,
        archive: Path | None = None,
        commit: str | None = None,
        url: str | None = None,
) -> dict:
    """Build the engine wheel and its manifest. Returns the manifest contents."""
    pinned_commit, pinned_url = read_runtime_pin()
    commit = (commit or pinned_commit).lower()
    url = url or pinned_url
    if source_dir and archive:
        raise ValueError("use either source_dir or archive, not both")
    output_dir = output_dir.resolve()
    with tempfile.TemporaryDirectory(prefix="sf-engine-") as tmp:
        work = Path(tmp)
        if source_dir:
            source = _copy_source(Path(source_dir).resolve(), work)
        else:
            if archive:
                archive_path = Path(archive).resolve()
            else:
                archive_path = work / "spektrafilm.zip"
                _download(url, archive_path)
            source = _extract_archive(archive_path, work / "extracted")
            if not source.name.endswith(commit):
                raise RuntimeError("archive does not match the pinned engine commit")
        version, package_root = _version_and_package_root(source)
        inject_build_info(package_root, commit, version, url)
        _build_wheel(source, output_dir)
        wheels = sorted(output_dir.glob(f"spektrafilm-{version}-*.whl"))
        if len(wheels) != 1:
            raise RuntimeError("expected exactly one built spektrafilm wheel")
        wheel = wheels[0]
        _verify_wheel(wheel, commit)
        manifest = {
            "format": MANIFEST_FORMAT,
            "engine": {"version": version, "commit": commit, "source": url},
            "wheel": {
                "filename": wheel.name,
                "sha256": _sha256(wheel),
                "size": wheel.stat().st_size,
            },
        }
        output_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = output_dir / "engine-wheel.json"
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8")
        return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist",
                        help="directory for the wheel and engine-wheel.json (default: dist/)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--archive", type=Path, help="use an already downloaded GitHub archive")
    group.add_argument("--source-dir", type=Path, help="build from a local checkout (testing only)")
    args = parser.parse_args(argv)
    try:
        manifest = build_engine_wheel(args.output_dir, archive=args.archive, source_dir=args.source_dir)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    engine = manifest["engine"]
    wheel = manifest["wheel"]
    print(f"engine {engine['version']} @ {engine['commit']}")
    print(f"wheel: {args.output_dir.resolve() / wheel['filename']}")
    print(f"sha256: {wheel['sha256']}")
    print(f"manifest: {args.output_dir.resolve() / 'engine-wheel.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Build a self-contained offline bundle for the Lightroom plug-in.

One bundle is produced per platform. It contains everything Setup needs except
the plug-in itself (whose engine wheel is already bundled in ``vendor/``):

* ``wheels/``   every wheel required by the core lock and, where applicable,
                the GPU extra lock (MLX on macOS arm64, CUDA/CuPy on Windows
                x64);
* ``python/``   a standalone CPython 3.13 (python-build-standalone,
                ``install_only``);
* ``uv/``       the pinned uv binary;
* ``manifest.json`` versions, lock digests and the SHA256 of every file.

The lock files are the source of truth: every downloaded wheel is checked
against the hashes in the lock and the script fails if a pinned package is not
present as a wheel for the target platform.

Examples::

    python tools/build_offline_bundle.py --platform macos-arm64 \\
        --output-dir dist/offline --archive
    python tools/build_offline_bundle.py --platform all --output-dir dist/offline

The resulting directory (or archive) can be extracted into
``spektrafilm.lrplugin/offline/<platform>/`` or selected in the Plug-in
Manager's **Offline bundle folder** field.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "spektrafilm.lrplugin"
VENDOR = PLUGIN / "vendor"

FORMAT = "spektrafilm-lr-offline-bundle"
FORMAT_VERSION = 1

UV_VERSION = "0.14.0"
UV_ASSETS = {
    "aarch64-apple-darwin": (
        "uv-aarch64-apple-darwin.tar.gz",
        "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1",
    ),
    "x86_64-apple-darwin": (
        "uv-x86_64-apple-darwin.tar.gz",
        "07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45",
    ),
    "x86_64-pc-windows-msvc": (
        "uv-x86_64-pc-windows-msvc.zip",
        "4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f",
    ),
}

PYTHON_RELEASE = "20261215"
PYTHON_VERSION = "3.13.18"
PYTHON_ASSETS = {
    "aarch64-apple-darwin": (
        "cpython-3.13.18+20261215-aarch64-apple-darwin-install_only.tar.gz",
        "181427362c2020b901e316118aecf7f1c8960a5cba34981c597e2dde35b01793",
    ),
    "x86_64-apple-darwin": (
        "cpython-3.13.18+20261215-x86_64-apple-darwin-install_only.tar.gz",
        "7acd7e68e2acfc14a3ef90b9b542083a098cd2a34372827cc3169482b7516391",
    ),
    "x86_64-pc-windows-msvc": (
        "cpython-3.13.18+20261215-x86_64-pc-windows-msvc-install_only.tar.gz",
        "92289fa6f7d1a60d0f2d16518af4e18061a6a2f9408876ff8b74a7c7e87c212b",
    ),
}

PLATFORMS = {
    "macos-arm64": {
        "pip_platforms": ["macosx_15_0_arm64"],
        "locks": ["requirements-core.lock", "requirements-gpu.lock"],
        "uv_target": "aarch64-apple-darwin",
        "python_target": "aarch64-apple-darwin",
        "archive": "tar.gz",
    },
    "windows-x64": {
        "pip_platforms": ["win_amd64"],
        "locks": ["requirements-core.lock", "requirements-cuda12.lock"],
        "uv_target": "x86_64-pc-windows-msvc",
        "python_target": "x86_64-pc-windows-msvc",
        "archive": "zip",
    },
}

_UV_URL = "https://github.com/astral-sh/uv/releases/download/{version}/{asset}"
_PYTHON_URL = (
    "https://github.com/astral-sh/python-build-standalone/releases/download/"
    "{release}/{asset}"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def parse_lock(path: Path) -> tuple[dict[str, str], dict[str, set[str]]]:
    """Pins and allowed SHA256 hashes from a hashed requirements lock."""
    pins: dict[str, str] = {}
    hashes: dict[str, set[str]] = {}
    current: str | None = None
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)", line)
        if match:
            current = canonical(match.group(1))
            pins[current] = match.group(2)
            hashes.setdefault(current, set())
            continue
        match = re.search(r"--hash=sha256:([0-9a-f]{64})", line)
        if match and current is not None:
            hashes[current].add(match.group(1))
    return pins, hashes


def _download(url: str, dest: Path, expected: str) -> None:
    if dest.is_file() and sha256_file(dest) == expected:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "spektrafilm-lr-offline-bundle"})
    with urllib.request.urlopen(request, timeout=180) as response:
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
            shutil.copyfileobj(response, tmp)
            temp_name = tmp.name
    temp = Path(temp_name)
    try:
        actual = sha256_file(temp)
        if actual != expected:
            raise RuntimeError(
                f"SHA256 mismatch for {url}\n  expected {expected}\n  got      {actual}"
            )
        temp.replace(dest)
    finally:
        if temp.exists():
            temp.unlink()


def _extract_archive(archive: Path, dest: Path) -> None:
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(dest)
        return
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(dest, filter="tar")


def _find_file(root: Path, names: set[str]) -> Path | None:
    for path in root.rglob("*"):
        if path.is_file() and path.name.lower() in names:
            return path
    return None


def install_uv(platform_id: str, bundle_dir: Path) -> dict:
    spec = PLATFORMS[platform_id]
    target = spec["uv_target"]
    asset_name, expected = UV_ASSETS[target]
    url = _UV_URL.format(version=UV_VERSION, asset=asset_name)
    cache = bundle_dir.parent / ".download-cache"
    archive = cache / asset_name
    _download(url, archive, expected)

    uv_dir = bundle_dir / "uv"
    uv_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="sf-uv-") as temp:
        temp_dir = Path(temp)
        _extract_archive(archive, temp_dir)
        exe_name = "uv.exe" if platform_id == "windows-x64" else "uv"
        found = _find_file(temp_dir, {exe_name})
        if found is None:
            raise RuntimeError(f"uv binary not found in {asset_name}")
        target_exe = uv_dir / exe_name
        shutil.copy2(found, target_exe)
        if exe_name != "uv.exe":
            target_exe.chmod(0o755)
    return {
        "version": UV_VERSION,
        "target": target,
        "asset": asset_name,
        "archive_sha256": expected,
        "binary": f"uv/{target_exe.name}",
        "binary_sha256": sha256_file(target_exe),
    }


def install_python(platform_id: str, bundle_dir: Path) -> dict:
    spec = PLATFORMS[platform_id]
    target = spec["python_target"]
    asset_name, expected = PYTHON_ASSETS[target]
    url = _PYTHON_URL.format(
        release=PYTHON_RELEASE, asset=asset_name.replace("+", "%2B"))
    cache = bundle_dir.parent / ".download-cache"
    archive = cache / asset_name
    _download(url, archive, expected)

    python_dir = bundle_dir / "python"
    if python_dir.exists():
        shutil.rmtree(python_dir)
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(bundle_dir, filter="tar")
    exe = python_dir / ("python.exe" if platform_id == "windows-x64" else "bin/python3")
    if not exe.is_file():
        raise RuntimeError(f"Python interpreter not found at {exe}")
    return {
        "version": PYTHON_VERSION,
        "release": PYTHON_RELEASE,
        "target": target,
        "archive": asset_name,
        "archive_sha256": expected,
        "executable": str(exe.relative_to(bundle_dir)).replace("\\", "/"),
    }


def download_wheels(platform_id: str, bundle_dir: Path) -> list[dict]:
    spec = PLATFORMS[platform_id]
    wheels_dir = bundle_dir / "wheels"
    if wheels_dir.exists():
        shutil.rmtree(wheels_dir)
    wheels_dir.mkdir(parents=True)

    pins: dict[str, str] = {}
    hashes: dict[str, set[str]] = {}
    lock_digests: dict[str, str] = {}
    for lock_name in spec["locks"]:
        lock = PLUGIN / lock_name
        lock_pins, lock_hashes = parse_lock(lock)
        for name, version in lock_pins.items():
            if name in pins and pins[name] != version:
                raise RuntimeError(
                    f"{lock_name} pins {name}=={version}, conflicting with {pins[name]}")
            pins[name] = version
            hashes.setdefault(name, set()).update(lock_hashes[name])
        lock_digests[lock_name] = sha256_file(lock)

    command = [
        sys.executable, "-m", "pip", "download",
        "--no-deps", "--only-binary=:all:",
        "--python-version", "3.13", "--implementation", "cp", "--abi", "cp313",
        "--dest", str(wheels_dir),
    ]
    for tag in spec["pip_platforms"]:
        command += ["--platform", tag]
    for lock_name in spec["locks"]:
        command += ["-r", str(PLUGIN / lock_name)]
    print("  " + " ".join(command[:6]) + f" ... ({', '.join(spec['locks'])})", flush=True)
    subprocess.run(command, check=True)

    manifest_wheels = []
    seen: set[str] = set()
    for wheel in sorted(wheels_dir.glob("*.whl")):
        parts = wheel.name.split("-")
        if len(parts) < 5:
            raise RuntimeError(f"unexpected wheel filename: {wheel.name}")
        name = canonical(parts[0])
        version = parts[1]
        digest = sha256_file(wheel)
        if name not in pins:
            raise RuntimeError(f"{wheel.name} is not pinned by {spec['locks']}")
        if version != pins[name]:
            raise RuntimeError(
                f"{wheel.name} has version {version}, expected {pins[name]}")
        if digest not in hashes[name]:
            raise RuntimeError(f"{wheel.name} SHA256 {digest} is not in the lock")
        seen.add(name)
        manifest_wheels.append({
            "filename": wheel.name,
            "sha256": digest,
            "size": wheel.stat().st_size,
        })
    missing = sorted(set(pins) - seen)
    if missing:
        raise RuntimeError(
            f"no wheel downloaded for pinned packages on {platform_id}: "
            + ", ".join(f"{name}=={pins[name]}" for name in missing))
    return manifest_wheels, lock_digests


def engine_info() -> dict:
    manifest = json.loads((VENDOR / "engine-wheel.json").read_text(encoding="utf-8"))
    wheel = VENDOR / manifest["wheel"]["filename"]
    digest = sha256_file(wheel)
    if digest != manifest["wheel"]["sha256"]:
        raise RuntimeError("bundled engine wheel does not match vendor/engine-wheel.json")
    return {
        "filename": manifest["wheel"]["filename"],
        "sha256": digest,
        "version": manifest["engine"]["version"],
        "commit": manifest["engine"]["commit"],
    }


def build(platform_id: str, output_dir: Path, *, archive: bool = False) -> Path:
    if platform_id not in PLATFORMS:
        raise ValueError(f"unknown platform {platform_id!r}")
    bundle_dir = output_dir / platform_id
    if bundle_dir.exists():
        shutil.rmtree(bundle_dir)
    bundle_dir.mkdir(parents=True)

    print(f"[{platform_id}] bundled engine: {engine_info()['filename']}")
    print(f"[{platform_id}] wheels...", flush=True)
    wheels, lock_digests = download_wheels(platform_id, bundle_dir)
    print(f"[{platform_id}] uv {UV_VERSION}...", flush=True)
    uv = install_uv(platform_id, bundle_dir)
    print(f"[{platform_id}] Python {PYTHON_VERSION} ({PYTHON_RELEASE})...", flush=True)
    python = install_python(platform_id, bundle_dir)

    manifest = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "created": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "platform": platform_id,
        "python": python,
        "uv": uv,
        "engine": engine_info(),
        "locks": lock_digests,
        "wheels": wheels,
    }
    (bundle_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    verify_bundle(bundle_dir)
    if archive:
        archive_path = create_archive(bundle_dir, platform_id, output_dir)
        print(f"[{platform_id}] archive: {archive_path}")
    size = sum(p.stat().st_size for p in bundle_dir.rglob("*") if p.is_file())
    print(f"[{platform_id}] ready: {bundle_dir} ({size / 1e6:.0f} MB, {len(wheels)} wheels)")
    return bundle_dir


def verify_bundle(bundle_dir: Path) -> dict:
    manifest_path = bundle_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT or manifest.get("format_version") != FORMAT_VERSION:
        raise RuntimeError(f"unexpected bundle format in {manifest_path}")
    if manifest.get("platform") != bundle_dir.name:
        raise RuntimeError(
            f"bundle platform {manifest.get('platform')!r} does not match folder {bundle_dir.name!r}")
    engine = manifest["engine"]
    vendor_wheel = VENDOR / engine["filename"]
    if not vendor_wheel.is_file() or sha256_file(vendor_wheel) != engine["sha256"]:
        raise RuntimeError("bundle engine and vendor/engine-wheel.json differ")
    for lock_name, expected_digest in manifest.get("locks", {}).items():
        lock_path = PLUGIN / lock_name
        if not lock_path.is_file() or sha256_file(lock_path) != expected_digest:
            raise RuntimeError(
                f"bundle was built for an older {lock_name}; rebuild the bundle")
    uv = manifest["uv"]
    uv_exe = bundle_dir / uv["binary"]
    if not uv_exe.is_file() or sha256_file(uv_exe) != uv["binary_sha256"]:
        raise RuntimeError(f"uv binary missing or changed: {uv_exe}")
    python = manifest["python"]
    python_exe = bundle_dir / python["executable"]
    if not python_exe.is_file():
        raise RuntimeError(f"Python interpreter missing: {python_exe}")
    for entry in manifest["wheels"]:
        wheel = bundle_dir / "wheels" / entry["filename"]
        if not wheel.is_file() or wheel.stat().st_size != entry["size"]:
            raise RuntimeError(f"missing or resized wheel: {wheel}")
        if sha256_file(wheel) != entry["sha256"]:
            raise RuntimeError(f"wheel SHA256 mismatch: {wheel}")
    return manifest


def create_archive(bundle_dir: Path, platform_id: str, output_dir: Path) -> Path:
    suffix = PLATFORMS[platform_id]["archive"]
    target = output_dir / f"spektrafilm-offline-{platform_id}.{suffix}"
    if suffix == "zip":
        with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for path in sorted(bundle_dir.rglob("*")):
                if path.is_file():
                    archive.write(path, Path(platform_id) / path.relative_to(bundle_dir))
    else:
        with tarfile.open(target, "w:gz") as archive:
            archive.add(bundle_dir, arcname=platform_id)
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--platform", choices=[*PLATFORMS, "all"], default="all",
                        help="target platform (default: all)")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist" / "offline")
    parser.add_argument("--archive", action="store_true",
                        help="also create a .tar.gz (macOS) or .zip (Windows) archive")
    parser.add_argument("--verify-only", action="store_true",
                        help="verify existing bundles instead of building")
    args = parser.parse_args(argv)
    platforms = list(PLATFORMS) if args.platform == "all" else [args.platform]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.verify_only:
        for platform_id in platforms:
            manifest = verify_bundle(args.output_dir / platform_id)
            print(f"[{platform_id}] OK: {len(manifest['wheels'])} wheels, "
                  f"uv {manifest['uv']['version']}, Python {manifest['python']['version']}")
        return 0
    for platform_id in platforms:
        build(platform_id, args.output_dir, archive=args.archive)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

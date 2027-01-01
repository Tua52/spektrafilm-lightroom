"""Checks that the shipped core lock matches the pinned upstream dependency set."""
from __future__ import annotations

import re
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

import pytest
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "spektrafilm.lrplugin"
CORE_IN = PLUGIN / "requirements-core.in"
CORE_LOCK = PLUGIN / "requirements-core.lock"
GPU_IN = PLUGIN / "requirements-gpu.in"
GPU_LOCK = PLUGIN / "requirements-gpu.lock"
CUDA_IN = PLUGIN / "requirements-cuda12.in"
CUDA_LOCK = PLUGIN / "requirements-cuda12.lock"

# Upstream installs these by default, but only its GUI/LUT entry points use them.
# Pillow is also used transitively by the core stack, so the lock pins it.
UPSTREAM_GUI = {"qtpy", "pyside6", "napari", "pillow", "pyconify", "markdown"}


def _requirements(path: Path) -> dict[str, Requirement]:
    result = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        req = Requirement(line)
        result[canonicalize_name(req.name)] = req
    return result


def _upstream_core() -> dict[str, Requirement]:
    reqs = [Requirement(raw) for raw in (distribution("spektrafilm").requires or [])]
    return {
        canonicalize_name(req.name): req
        for req in reqs
        if req.marker is None and canonicalize_name(req.name) not in UPSTREAM_GUI
    }


def _lock_pins() -> dict[str, str]:
    pins = {}
    for raw in CORE_LOCK.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)", raw)
        if match:
            pins[canonicalize_name(match.group(1))] = match.group(2)
    return pins


def test_core_input_matches_the_pinned_upstream_core_dependencies():
    upstream = _upstream_core()
    declared = _requirements(CORE_IN)
    assert set(declared) - set(upstream) == {"pillow"}
    assert set(declared) & set(upstream) == set(upstream)
    assert {name: str(req.specifier) for name, req in declared.items() if name in upstream} == {
        name: str(req.specifier) for name, req in upstream.items()}


def test_lock_pins_and_hashes_cover_the_declared_core():
    pins = _lock_pins()
    declared = _requirements(CORE_IN)
    for name, req in declared.items():
        assert name in pins, name
        assert req.specifier.contains(pins[name], prereleases=True), (name, pins[name])
    text = CORE_LOCK.read_text(encoding="utf-8")
    assert text.count("--hash=sha256:") >= len(pins)


def test_lock_covers_the_full_core_dependency_closure():
    pins = _lock_pins()
    seen: set[str] = set()
    stack = list(_requirements(CORE_IN))
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        try:
            dist = distribution(name)
        except PackageNotFoundError:
            pytest.fail(f"core dependency {name} is not installed in the test environment")
        seen.add(name)
        for raw in dist.requires or []:
            req = Requirement(raw)
            if req.marker is not None:
                if req.marker.evaluate():
                    stack.append(canonicalize_name(req.name))
            else:
                stack.append(canonicalize_name(req.name))
    assert set(pins) == seen


def test_gpu_extra_has_its_own_hashed_lock():
    """MLX is optional and platform-specific, so it must not widen the CPU lock."""
    declared = _requirements(GPU_IN)
    assert set(declared) == {"mlx"}
    text = GPU_LOCK.read_text(encoding="utf-8")
    pins = _lock_pins_from(GPU_LOCK)
    assert set(pins) == {"mlx", "mlx-metal"}
    assert pins["mlx"] == pins["mlx-metal"]
    assert declared["mlx"].specifier.contains(pins["mlx"], prereleases=True)
    assert text.count("--hash=sha256:") >= 6


def _lock_pins_from(path: Path) -> dict[str, str]:
    pins = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)==([^\s\\]+)", raw)
        if match:
            pins[canonicalize_name(match.group(1))] = match.group(2)
    return pins


def test_cuda_extra_has_its_own_windows_hashed_lock():
    declared = _requirements(CUDA_IN)
    assert set(declared) == {"cupy-cuda12x"}
    pins = _lock_pins_from(CUDA_LOCK)
    assert pins == {"cupy-cuda12x": "13.6.0", "fastrlock": "0.8.4"}
    assert declared["cupy-cuda12x"].specifier.contains(pins["cupy-cuda12x"], prereleases=True)
    text = CUDA_LOCK.read_text(encoding="utf-8")
    assert text.count("--hash=sha256:") >= 2
    # The CuPy wheel requires numpy < 2.6; the core lock's numpy must satisfy it.
    assert _lock_pins()["numpy"].startswith("2.5.")

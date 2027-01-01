"""Checks for the offline bundle builder and the shipped pins."""
from __future__ import annotations

import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "build_offline_bundle.py"


def _load_tool():
    spec = importlib.util.spec_from_file_location("build_offline_bundle", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_offline_bundle_platforms_and_locks_exist():
    tool = _load_tool()
    assert set(tool.PLATFORMS) == {"macos-arm64", "windows-x64"}
    for spec in tool.PLATFORMS.values():
        for lock in spec["locks"]:
            assert (ROOT / "spektrafilm.lrplugin" / lock).is_file(), lock
    assert tool.PLATFORMS["macos-arm64"]["locks"] == [
        "requirements-core.lock", "requirements-gpu.lock"]
    assert tool.PLATFORMS["windows-x64"]["locks"] == [
        "requirements-core.lock", "requirements-cuda12.lock"]


def test_uv_hashes_match_runtime_lua():
    tool = _load_tool()
    runtime = (ROOT / "spektrafilm.lrplugin" / "Runtime.lua").read_text(encoding="utf-8")
    block = re.search(r"Runtime\.UV_SHA256\s*=\s*\{(.*?)\n\}", runtime, re.S)
    assert block, "Runtime.UV_SHA256 not found"
    runtime_hashes = dict(re.findall(r"\['([^']+)'\]\s*=\s*'([0-9a-f]{64})'", block.group(1)))
    tool_hashes = {target: digest for target, (_name, digest) in tool.UV_ASSETS.items()}
    assert runtime_hashes == tool_hashes
    assert tool.UV_VERSION == "0.14.0"
    assert "Runtime.UV_VERSION = '0.14.0'" in runtime


def test_parse_lock_reads_pins_and_all_hashes(tmp_path):
    tool = _load_tool()
    lock = tmp_path / "test.lock"
    lock.write_text(
        "Some-Package==1.2.3 \\\n"
        "    --hash=sha256:" + "a" * 64 + " \\\n"
        "    --hash=sha256:" + "b" * 64 + "\n"
        "    # via -r requirements.in\n"
        "other_pkg==4.5.6 \\\n"
        "    --hash=sha256:" + "c" * 64 + "\n",
        encoding="utf-8")
    pins, hashes = tool.parse_lock(lock)
    assert pins == {"some-package": "1.2.3", "other-pkg": "4.5.6"}
    assert hashes["some-package"] == {"a" * 64, "b" * 64}
    assert hashes["other-pkg"] == {"c" * 64}


def test_built_offline_bundles_verify_when_present():
    """The generated bundles live under dist/ (not committed); verify them locally."""
    import pytest

    tool = _load_tool()
    checked = 0
    for platform_id in tool.PLATFORMS:
        bundle = ROOT / "dist" / "offline" / platform_id
        if not bundle.is_dir():
            continue
        checked += 1
        manifest = tool.verify_bundle(bundle)
        assert manifest["engine"]["commit"] == "5d14af4e3b16b1fe282126943f03ac1d74d81c19"
        assert len(manifest["wheels"]) >= 24
    if not checked:
        pytest.skip("no offline bundle built under dist/offline")

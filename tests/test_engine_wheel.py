from __future__ import annotations

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMMIT = "5d14af4e3b16b1fe282126943f03ac1d74d81c19"
URL = f"https://github.com/21Z121Z1/spektrafilm/archive/{COMMIT}.zip"


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "build_engine_wheel", ROOT / "tools" / "build_engine_wheel.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _fake_source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    package = source / "src" / "spektrafilm"
    (package / "data").mkdir(parents=True)
    (package / "__init__.py").write_text('__version__ = "0.3.4"\n', encoding="utf-8")
    (source / "pyproject.toml").write_text(
        "[build-system]\n"
        "requires = ['setuptools>=68', 'wheel']\n"
        "build-backend = 'setuptools.build_meta'\n\n"
        "[project]\n"
        "name = 'spektrafilm'\n"
        "version = '0.3.4'\n"
        "description = 'test fixture'\n"
        "requires-python = '>=3.9'\n\n"
        "[tool.setuptools.packages.find]\n"
        "where = ['src']\n"
        "include = ['spektrafilm*']\n\n"
        "[tool.setuptools.package-data]\n"
        "spektrafilm = ['data/**/*']\n",
        encoding="utf-8")
    return source


def test_engine_pin_matches_runtime_lua():
    tool = _load_tool()
    commit, url = tool.read_runtime_pin()
    assert commit == COMMIT
    assert url == URL


def test_vendored_engine_wheel_matches_pin_and_manifest():
    vendor = ROOT / "spektrafilm.lrplugin" / "vendor"
    manifest = json.loads((vendor / "engine-wheel.json").read_text(encoding="utf-8"))
    wheel = vendor / manifest["wheel"]["filename"]
    assert wheel.is_file()
    data = wheel.read_bytes()
    assert len(data) == manifest["wheel"]["size"]
    assert hashlib.sha256(data).hexdigest() == manifest["wheel"]["sha256"]
    assert manifest["engine"] == {"version": "0.3.4", "commit": COMMIT, "source": URL}
    with zipfile.ZipFile(wheel) as zf:
        stamp = json.loads(zf.read("spektrafilm/data/engine_build.json"))
        names = set(zf.namelist())
    assert stamp["commit"] == COMMIT
    assert "spektrafilm/gpu/backend.py" in names
    assert "spektrafilm/gpu/mlx_backend.py" in names
    notice = (vendor / "NOTICE.md").read_text(encoding="utf-8")
    assert COMMIT in notice
    assert manifest["wheel"]["sha256"] in notice


def test_engine_wheel_contains_build_stamp_and_manifest(tmp_path):
    tool = _load_tool()
    source = _fake_source(tmp_path)
    output = tmp_path / "out"
    manifest = tool.build_engine_wheel(
        output, source_dir=source, commit=COMMIT, url=URL)
    wheel = output / manifest["wheel"]["filename"]
    assert wheel.is_file()
    assert manifest["engine"] == {"version": "0.3.4", "commit": COMMIT, "source": URL}
    assert manifest["wheel"]["size"] == wheel.stat().st_size
    assert manifest["wheel"]["sha256"] == hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert json.loads((output / "engine-wheel.json").read_text(encoding="utf-8")) == manifest
    with zipfile.ZipFile(wheel) as zf:
        stamp = json.loads(zf.read("spektrafilm/data/engine_build.json"))
    assert stamp == {
        "format": "spektrafilm-lr-engine-build",
        "version": "0.3.4",
        "commit": COMMIT,
        "source": URL,
    }
    # The source template must not be modified by building.
    assert not (source / "src" / "spektrafilm" / "data" / "engine_build.json").exists()

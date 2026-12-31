"""Lua-side tests: run the plugin modules in Lua 5.1 (lupa) against a mocked Lightroom SDK.

LrTasks.execute is emulated with a real shell call so the generated scripts,
quoting and the Python bridge are exercised end to end.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

lua51 = pytest.importorskip("lupa.lua51")

PLUGIN = Path(__file__).resolve().parents[1] / "spektrafilm.lrplugin"
LUA_FILES = sorted(PLUGIN.glob("*.lua"))


def make_runtime(tmp_path: Path):
    lua = lua51.LuaRuntime(unpack_returned_tuples=True)
    g = lua.globals()
    std = tmp_path / "std dir"  # space on purpose
    for name in ("appData", "temp", "home"):
        (std / name).mkdir(parents=True, exist_ok=True)

    def execute(cmd):
        if os.name == "nt":
            return subprocess.call(f"cmd.exe /c {cmd}")
        return subprocess.call(["/bin/sh", "-c", cmd])

    def exists(p):
        p = str(p)
        if os.path.isfile(p):
            return "file"
        if os.path.isdir(p):
            return "directory"
        return False

    def delete(p):
        p = str(p)
        if os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)
        elif os.path.exists(p):
            os.remove(p)
        return True

    mocks = {
        "LrPathUtils": {
            "child": lambda a, b: os.path.join(str(a), str(b)),
            "parent": lambda p: os.path.dirname(str(p)),
            "leafName": lambda p: os.path.basename(str(p)),
            "removeExtension": lambda p: os.path.splitext(str(p))[0],
            "getStandardFilePath": lambda name: str(std / name),
        },
        "LrFileUtils": {
            "exists": exists,
            "createAllDirectories": lambda p: os.makedirs(str(p), exist_ok=True) or True,
            "delete": delete,
        },
        "LrTasks": {
            "execute": execute,
            "startAsyncTask": lambda fn, *a: fn(),
            "sleep": lambda s: None,
        },
        "LrDate": {
            "currentTime": lambda: 0,
            "timeToUserFormat": lambda t, fmt: "20250101-000000",
        },
    }
    prefs = lua.table()
    lua_mocks = {k: lua.table_from(v) for k, v in mocks.items()}
    lua_mocks["LrPrefs"] = lua.table_from({"prefsForPlugin": lambda: prefs})
    g.import_ = lambda name: lua_mocks[name]
    lua.execute("import = import_")
    g._PLUGIN = lua.table_from({"path": str(PLUGIN)})
    g.WIN_ENV = os.name == "nt"
    g.MAC_ENV = sys.platform == "darwin"
    lua.execute(f"package.path = {json.dumps(str(PLUGIN / '?.lua'))} .. ';' .. package.path")
    return lua, prefs


@pytest.mark.parametrize("path", LUA_FILES, ids=lambda p: p.name)
def test_lua_files_compile(path):
    lua = lua51.LuaRuntime()
    load = lua.eval("function(src, name) local fn, err = loadstring(src, name); return err end")
    err = load(path.read_text(encoding="utf-8"), "@" + path.name)
    assert err is None, err


def test_json_roundtrip(tmp_path):
    lua, _ = make_runtime(tmp_path)
    # Lua cannot keep a trailing nil in an array; the plugin never relies on JSON nulls in arrays.
    data = {"a": [1, 2.5, -3e-7, True, False], "s": "é\"\\\n\tő 𝄞", "o": {}, "n": {"x": {"y": []}}, "z": None}
    encoded = lua.eval("function(s) local J = require 'JSON'; return J.encode(J.decode(s), true) end")(
        json.dumps(data, ensure_ascii=True))
    back = json.loads(encoded)
    assert back["a"] == data["a"]
    assert back["s"] == data["s"]
    assert back["n"] == {"x": {"y": []}}
    assert back["o"] in ({}, [])
    assert lua.eval("require('JSON').encode(require('JSON').object({}))") == "{}"


def test_params_spec_only_changed_values(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local Params = require 'Params'
        local J = require 'JSON'
        local props = {}
        Params.toProps(props, { film = 'kodak_gold_200', values = {} })
        props[Params.key({ path = 'enlarger.y_filter_shift' })] = 5
        props[Params.key({ path = 'film_render.grain.active' })] = false
        props[Params.key({ path = 'film_render.grain.n_sub_layers' })] = 2.4
        local s = Params.fromProps(props)
        return J.encode({ full = Params.spec(s, false), lut = Params.spec(s, true) })
    """)
    data = json.loads(out)
    assert data["full"]["film"] == "kodak_gold_200"
    assert data["full"]["print"] is None
    assert data["full"]["overrides"] == {"enlarger.y_filter_shift": 5, "film_render.grain.active": False,
                                         "film_render.grain.n_sub_layers": 2}
    assert data["lut"]["overrides"] == {"enlarger.y_filter_shift": 5}


def test_param_defs_match_spektrafilm_defaults(tmp_path):
    from spektrafilm import init_params

    lua, _ = make_runtime(tmp_path)
    defs = json.loads(lua.execute(
        "local J = require 'JSON'; local P = require 'Params'; return J.encode(P.defs)"))
    params = init_params()
    for d in defs:
        obj = params
        for part in d["path"].split("."):
            obj = getattr(obj, part)
        assert obj == pytest.approx(d["default"]), d["path"]


def test_bridge_call_through_generated_script(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    prefs.pythonPath = sys.executable
    out = lua.execute("""
        local R = require 'Runtime'
        local J = require 'JSON'
        local data, err = R.callBridge({ 'list-profiles' })
        return J.encode({ data = data or J.null, err = err or J.null })
    """)
    result = json.loads(out)
    assert result["err"] is None
    assert len(result["data"]["films"]) >= 10
    assert any(p["id"] == "kodak_portra_endura" for p in result["data"]["prints"])

UPSTREAM = Path(__file__).resolve().parents[2] / "spektrafilm"


def _strings(lua):
    out = lua.execute("local J = require 'JSON'; return J.encode(require('I18n').strings)")
    return json.loads(out)


def _placeholders(s: str) -> list[str]:
    import re
    return re.findall(r"%[-+#0]*\d*(?:\.\d+)?[sdifgxq]", s.replace("%%", ""))


def test_i18n_languages_have_same_keys_and_placeholders(tmp_path):
    lua, _ = make_runtime(tmp_path)
    s = _strings(lua)
    assert set(s["en"]) == set(s["hu"])
    for key, en in s["en"].items():
        assert _placeholders(en) == _placeholders(s["hu"][key]), key


def test_i18n_keys_used_in_code_exist(tmp_path):
    import re

    lua, _ = make_runtime(tmp_path)
    keys = set(_strings(lua)["en"])
    pattern = re.compile(r"""\b(?:T|I18n\.t|tIn\(\s*\w+\s*,)\s*\(?\s*'([a-z][\w.]*)'""")
    used = {m.group(1) for p in LUA_FILES for m in pattern.finditer(p.read_text(encoding="utf-8"))}
    assert used, "regex found no keys"
    assert sorted(k for k in used - keys if not k.endswith(".")) == []
    defs = json.loads(lua.execute("local J = require 'JSON'; return J.encode(require('Params').defs)"))
    for d in defs:
        assert f"p.{d['path']}" in keys and f"p.{d['path']}.tip" in keys, d["path"]


def test_i18n_default_language_is_english(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    t = lua.eval("function(k) return require('I18n').t(k) end")
    assert t("btn.cancel") == "Cancel"
    prefs.uiLanguage = "hu"
    assert t("btn.cancel") == "Mégse"
    prefs.uiLanguage = "xx"
    assert t("btn.cancel") == "Cancel"


def test_local_source_folder(tmp_path):
    lua, _ = make_runtime(tmp_path)
    local_dir = lua.eval("function(s) return require('Runtime').localSourceDir(s) end")
    validate = lua.eval("function(d) local ok, err = require('Runtime').validateSourceDir(d); return ok, err end")
    assert local_dir("-e C:/my folder/spektrafilm") == "C:/my folder/spektrafilm"
    assert local_dir('-e "C:/x y"') == "C:/x y"
    assert local_dir("spektrafilm @ https://example/archive.zip") is None

    bad = tmp_path / "not spektra"
    bad.mkdir()
    ok, err = validate(str(bad))
    assert not ok and "pyproject.toml" in err
    ok, err = validate(str(tmp_path / "missing"))
    assert not ok and err

    fake = tmp_path / "fake repo"
    (fake / "src" / "spektrafilm").mkdir(parents=True)
    (fake / "pyproject.toml").write_text("[project]\nname='spektrafilm'\n")
    (fake / "src" / "spektrafilm" / "__init__.py").write_text("")
    assert validate(str(fake))[0] is True
    if UPSTREAM.exists():
        assert validate(str(UPSTREAM))[0] is True


def test_doctor_reports_spektrafilm_path(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    prefs.pythonPath = sys.executable
    out = lua.execute("""
        local J = require 'JSON'
        local data, err = require('Runtime').callBridge({ 'doctor' })
        return J.encode({ data = data or J.null, err = err or J.null })
    """)
    result = json.loads(out)
    assert result["err"] is None
    assert Path(result["data"]["spektrafilm_path"]).name == "spektrafilm"


def test_catalog_calls_use_yield_safe_pcall():
    """Plain pcall cannot yield in Lightroom ("yieldToScheduler called when yielding is not allowed")."""
    bad = re.compile(r"(?<![.\w])pcall\((catalog|photo|t\.photo|function)")
    hits = [f"{p.name}:{i}" for p in LUA_FILES
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if bad.search(line)]
    assert not hits, hits

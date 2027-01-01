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

    def move(a, b):
        a, b = str(a), str(b)
        if os.path.exists(b):
            return False, "destination exists"
        os.replace(a, b)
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
            "move": move,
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
        # Only needed so the UI modules can be required by the tests below.
        "LrBinding": {},
        "LrDialogs": {},
        "LrApplication": {},
        "LrExportSession": {},
        "LrFunctionContext": {},
        "LrHttp": {},
        "LrProgressScope": {},
        "LrShell": {},
        "LrView": {},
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


def test_help_paths_cover_user_settings_and_expert_guides(tmp_path):
    lua, _ = make_runtime(tmp_path)
    paths = json.loads(lua.execute("""
        local J = require 'JSON'
        local H = require 'Help'
        return J.encode({
            H.path('en'), H.path('hu'),
            H.path('en', 'settings'), H.path('en', 'expert'),
        })
    """))
    assert [Path(p).name for p in paths] == [
        "help_en.html", "help_hu.html", "settings_en.html", "expert_en.html",
    ]
    assert all(Path(p).is_file() for p in paths)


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


def test_plugin_info_shows_actual_version_and_loaded_folder(tmp_path):
    lua, _ = make_runtime(tmp_path)
    result = json.loads(lua.execute("""
        local J = require 'JSON'
        local P = require 'PluginInfoProvider'
        local R = require 'Runtime'
        R.callBridge = function(args)
            assert(args[1] == 'doctor')
            return { spektrafilm = '9.8.7', spektrafilm_path = '/opt/spektrafilm loaded' }
        end
        local props = {}
        P.startDialog(props)
        return J.encode({ text = props.spektrafilmInstalledText, path = props.spektrafilmLoadedPath })
    """))
    assert result == {
        "text": "In use: spektrafilm 9.8.7",
        "path": "/opt/spektrafilm loaded",
    }


def test_plugin_info_reports_unavailable_version(tmp_path):
    lua, _ = make_runtime(tmp_path)
    result = json.loads(lua.execute("""
        local J = require 'JSON'
        local P = require 'PluginInfoProvider'
        local R = require 'Runtime'
        R.callBridge = function() return nil, 'no Python runtime' end
        local props = {}
        P.startDialog(props)
        return J.encode({ text = props.spektrafilmInstalledText, path = props.spektrafilmLoadedPath })
    """))
    assert result == {
        "text": "In use: spektrafilm version not available (run Setup / check runtime).",
        "path": "",
    }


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


def test_params_sanitize_and_preset_excludes_output_options(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local Params = require 'Params'
        local J = require 'JSON'
        local good = {
            film = 'kodak_gold_200', print = '', autoExposure = 'auto', advanced = 'x=1',
            outputMode = 'custom', outputCustomFolder = '/tmp/out', exportJpeg = true,
            values = { ['enlarger.y_filter_shift'] = 5, ['camera.auto_exposure_method'] = 'matrix',
                       ['film_render.grain.active'] = false },
        }
        local s, err = Params.sanitizeSettings(good)
        local p = Params.presetSettings(s)
        local badType, e1 = Params.sanitizeSettings({ film = 'x', values = { ['film_render.grain.active'] = 'yes' } })
        local outRange, e2 = Params.sanitizeSettings({ film = 'x', values = { ['enlarger.y_filter_shift'] = 999 } })
        local noFilm, e3 = Params.sanitizeSettings({ values = {} })
        return J.encode({
            ok = s ~= nil, err = err or J.null,
            preset = p,
            leakedOutputMode = p.outputMode ~= nil,
            leakedExportJpeg = p.exportJpeg ~= nil,
            badType = badType == nil, e1 = e1 or '',
            outRange = outRange == nil, e2 = e2 or '',
            noFilm = noFilm == nil, e3 = e3 or '',
        })
    """)
    data = json.loads(out)
    assert data["ok"], data["err"]
    assert data["preset"]["film"] == "kodak_gold_200"
    assert data["preset"]["values"] == {
        "enlarger.y_filter_shift": 5,
        "camera.auto_exposure_method": "matrix",
        "film_render.grain.active": False,
    }
    assert not data["leakedOutputMode"] and not data["leakedExportJpeg"]
    assert data["badType"] and "film_render.grain.active" in data["e1"]
    assert data["outRange"] and "enlarger.y_filter_shift" in data["e2"]
    assert data["noFilm"] and "film" in data["e3"]


def test_preset_file_roundtrip_and_rejects_bad_files(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local PIO = require 'PresetIO'
        local J = require 'JSON'
        local text = PIO.encode('My look', { film = 'kodak_gold_200', print = '', advanced = '',
            outputMode = 'custom', outputCustomFolder = '/tmp/out', exportJpeg = true,
            values = { ['enlarger.y_filter_shift'] = 5 } })
        local data = PIO.decode(text)
        local bad = PIO.decode('{"format":"something-else","version":1,"settings":{}}')
        local broken = PIO.decode('not json')
        local future = PIO.decode('{"format":"spektrafilm-lr-preset","version":99,"name":"x","settings":{"film":"x"}}')
        return J.encode({ text = text, name = data and data.name, film = data and data.settings.film,
            y = data and data.settings.values['enlarger.y_filter_shift'],
            hasOutput = data and (data.settings.outputMode ~= nil or data.settings.exportJpeg ~= nil) or false,
            bad = bad == nil, broken = broken == nil, future = future == nil })
    """)
    data = json.loads(out)
    assert data["name"] == "My look"
    assert data["film"] == "kodak_gold_200"
    assert data["y"] == 5
    assert not data["hasOutput"]
    assert data["bad"] and data["broken"] and data["future"]
    raw = json.loads(data["text"])
    assert raw["format"] == "spektrafilm-lr-preset"
    assert raw["version"] == 1
    assert raw["name"] == "My look"
    assert "outputMode" not in raw["settings"]
    assert raw["settings"]["values"]["enlarger.y_filter_shift"] == 5


def test_preset_search_matches_every_term_case_insensitively(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local D = require 'Dialogs'
        local names = { 'Kodak Portra 400', 'Kodak Ektachrome 100', 'Fuji 400H' }
        local function result(query) return D.filterPresetNames(names, query) end
        local map = { ['Kodak Gold 200'] = true, ['Fuji 400H'] = true }
        return J.encode({
            all = result(''),
            multi = result('  KODAK   100 '),
            none = #result('does not exist'),
            mapResult = D.filterPresetNames(map, 'fuji'),
        })
    """))
    assert data["all"] == ["Fuji 400H", "Kodak Ektachrome 100", "Kodak Portra 400"]
    assert data["multi"] == ["Kodak Ektachrome 100"]
    assert data["none"] == 0
    assert data["mapResult"] == ["Fuji 400H"]


def test_preview_zoom_levels_and_synchronized_navigation(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local P = require 'Preview'
        local levels = {}
        for i, level in ipairs(P.ZOOM_LEVELS) do levels[i] = level.value end
        local shared = P.viewRequest(P.ZOOM_2, 0.9, 0.1)
        local synced = P.viewRequest(P.ZOOM_2, 0.9, 0.1, true)
        local independent = P.viewRequest(P.ZOOM_2, 0.9, 0.1, false)
        return J.encode({
            fit = P.ZOOM_FIT, actual = P.ZOOM_1_1, two = P.ZOOM_2, three = P.ZOOM_3,
            four = P.ZOOM_4, levels = levels, panel = P.PANEL, size = P.SIZE,
            stepUp = P.stepZoom(P.ZOOM_1_1, 1), stepDown = P.stepZoom(P.ZOOM_1_1, -1),
            clampLow = P.stepZoom(P.ZOOM_FIT, -1), clampHigh = P.stepZoom(P.ZOOM_4, 1),
            shared = shared, synced = synced, independent = independent,
            centered = P.viewRequest(P.ZOOM_FIT, 0.1, 0.9, true),
        })
    """))
    assert data["panel"] == 360 and data["size"] == 480
    assert data["fit"] == 1
    assert data["actual"] == pytest.approx(data["size"] / data["panel"])
    assert data["two"] == pytest.approx(2 * data["actual"])
    assert data["three"] == pytest.approx(3 * data["actual"])
    assert data["four"] == pytest.approx(4 * data["actual"])
    assert data["levels"] == pytest.approx([data["fit"], data["actual"], data["two"],
                                           data["three"], data["four"]])
    assert data["stepUp"] == pytest.approx(data["two"])
    assert data["stepDown"] == pytest.approx(data["fit"])
    assert data["clampLow"] == pytest.approx(data["fit"])
    assert data["clampHigh"] == pytest.approx(data["four"])
    # Both panels use the same clamped crop centre by default.
    assert data["shared"] == data["synced"]
    assert data["synced"]["zoom"] == pytest.approx(data["two"])
    half = 0.5 / data["two"]
    assert data["synced"]["pan_x"] == pytest.approx(1 - half)
    assert data["synced"]["pan_y"] == pytest.approx(half)
    assert data["synced"]["before_zoom"] == pytest.approx(data["two"])
    assert data["synced"]["before_pan_x"] == pytest.approx(1 - half)
    # Unchecking Sync navigation leaves the Original at Fit.
    assert data["independent"]["zoom"] == pytest.approx(data["two"])
    assert data["independent"]["before_zoom"] == pytest.approx(data["fit"])
    assert data["independent"]["before_pan_x"] == pytest.approx(0.5)
    assert data["independent"]["before_pan_y"] == pytest.approx(0.5)
    # Fit always resets the crop centre.
    assert data["centered"]["pan_x"] == pytest.approx(0.5)
    assert data["centered"]["pan_y"] == pytest.approx(0.5)


def test_preview_view_builds_the_zoom_toolbar_and_sync_controls(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        local LrTasks = import 'LrTasks'
        LrTasks.startAsyncTask = noop
        LrView = import 'LrView'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'row', 'column', 'static_text', 'push_button', 'checkbox', 'picture',
                'separator', 'spacer' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        f.label_spacing = function() return 4 end
        local Runtime = require 'Runtime'
        Runtime.newWorkDir = function() return '/tmp/spektrafilm-preview-test' end
        local Preview = require 'Preview'
        local props = {}
        local context = { addCleanupHandler = noop }
        local preview = Preview.attach(context, props, { request = function() return nil end })
        local view = preview:view(f)
        local buttons, pictures, labels, syncKey = {}, {}, {}, nil
        local function walk(n)
            if type(n) ~= 'table' then return end
            local a = n.args or {}
            if n.kind == 'push_button' and a.title then buttons[a.title] = a end
            if n.kind == 'picture' then pictures[#pictures + 1] = a end
            if n.kind == 'static_text' and type(a.title) == 'string' then labels[a.title] = true end
            if n.kind == 'checkbox' and a.title == 'Sync navigation' then
                syncKey = type(a.value) == 'table' and a.value.key or a.value
            end
            for _, child in ipairs(a) do walk(child) end
        end
        walk(view)
        local function click(title) buttons[title].action() end
        click('2×')
        local zoom2 = props.pvZoom
        click('→')
        local pannedX = props.pvPanX
        click('Center')
        local centeredX = props.pvPanX
        props.pvZoom = Preview.ZOOM_1_1
        click('+')
        local plus = props.pvZoom
        click('−')
        local minus = props.pvZoom
        click('Fit')
        local fitted, fittedX = props.pvZoom, props.pvPanX
        local toolbar = {}
        for i, title in ipairs({ 'Fit', '1:1', '2×', '3×', '4×', '−', '+', '←', '↑', '↓', '→', 'Center' }) do
            toolbar[i] = buttons[title] ~= nil
        end
        return J.encode({
            toolbar = toolbar, labels = labels, pictureWidths = { pictures[1].width, pictures[2].width },
            pictureHeights = { pictures[1].height, pictures[2].height }, syncKey = syncKey,
            zoom2 = zoom2, pannedX = pannedX, centeredX = centeredX, plus = plus, minus = minus,
            fitted = fitted, fittedX = fittedX,
        })
    """))
    assert data["toolbar"] == [True] * 12
    assert data["labels"].get("Original") and data["labels"].get("Result")
    assert data["labels"].get("Zoom:")
    assert data["pictureWidths"] == [360, 360]
    assert data["pictureHeights"] == [360, 360]
    assert data["syncKey"] == "pvSync"
    assert data["zoom2"] == pytest.approx((480 / 360) * 2)
    assert data["pannedX"] == pytest.approx(0.6)
    assert data["centeredX"] == pytest.approx(0.5)
    assert data["plus"] == pytest.approx((480 / 360) * 2)
    assert data["minus"] == pytest.approx(480 / 360)
    assert data["fitted"] == pytest.approx(1)
    assert data["fittedX"] == pytest.approx(0.5)


def test_recipe_sidecar_roundtrip_and_path(tmp_path):
    lua, _ = make_runtime(tmp_path)
    output = tmp_path / "IMG_0001_sf_kodak_gold_200.tif"
    script = """
        local J = require 'JSON'
        local Recipe = require 'Recipe'
        local output = __OUTPUT__
        local path = Recipe.pathFor(output)
        local settings = { film = 'kodak_gold_200', print = '', advanced = '', outputMode = 'custom',
                           outputCustomFolder = '/tmp/out', exportJpeg = true,
                           values = { ['enlarger.y_filter_shift'] = 5 } }
        local written, werr = Recipe.write(output, settings,
            { sourceUuid = 'uuid-1', sourcePath = '/photos/IMG_0001.CR3' })
        local data = Recipe.read(output)
        local missing, merr = Recipe.read('/photos/nope.tif')
        return J.encode({ path = path, written = written or J.null, werr = werr or J.null,
            film = data and data.settings.film, y = data and data.settings.values['enlarger.y_filter_shift'],
            sourceUuid = data and data.source.uuid, sourcePath = data and data.source.path,
            hasOutput = data and (data.settings.outputMode ~= nil or data.settings.exportJpeg ~= nil) or false,
            missing = missing == nil, merr = merr or '' })
    """.replace("__OUTPUT__", json.dumps(str(output)))
    data = json.loads(lua.execute(script))
    expected = str(tmp_path / "IMG_0001_sf_kodak_gold_200.sfrecipe.json")
    assert data["path"] == expected
    assert data["written"] == expected
    assert data["werr"] is None
    assert data["film"] == "kodak_gold_200"
    assert data["y"] == 5
    assert data["sourceUuid"] == "uuid-1"
    assert data["sourcePath"] == "/photos/IMG_0001.CR3"
    assert not data["hasOutput"]
    assert data["missing"] and data["merr"]


def test_render_output_dir_modes(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local J = require 'JSON'
        local R = require 'RenderTask'
        local original = '/photos/2026/IMG_0001.CR3'
        local function dir(s) return R.outputDir(original, s) end
        return J.encode({
            original = dir({}),
            originalExplicit = dir({ outputMode = 'original' }),
            subDefault = dir({ outputMode = 'subfolder', outputSubfolder = '' }),
            sub = dir({ outputMode = 'subfolder', outputSubfolder = 'my/renders' }),
            subTraversal = dir({ outputMode = 'subfolder', outputSubfolder = '../..' }),
            custom = dir({ outputMode = 'custom', outputCustomFolder = '/out/custom' }),
            customEmpty = dir({ outputMode = 'custom', outputCustomFolder = '   ' }),
        })
    """)
    data = json.loads(out)
    assert data["original"] == "/photos/2026"
    assert data["originalExplicit"] == "/photos/2026"
    assert data["subDefault"] == "/photos/2026/spektrafilm"
    assert data["sub"] == "/photos/2026/my/renders"
    assert data["subTraversal"] == "/photos/2026/spektrafilm"
    assert data["custom"] == "/out/custom"
    assert data["customEmpty"] == "/photos/2026"


def test_render_preflight_estimates_and_detects_free_space(tmp_path):
    lua, _ = make_runtime(tmp_path)
    photos_dir = tmp_path / "photos"
    photos_dir.mkdir()
    original = photos_dir / "IMG_0001.CR3"
    script = """
        local J = require 'JSON'
        local R = require 'RenderTask'
        local FileUtils = import 'LrFileUtils'
        FileUtils.volumeAttributes = function(path) return { fileSystemFreeSize = 500000000 } end
        local original = __ORIGINAL__
        local function photo(w, h)
            return { getRawMetadata = function(self, key)
                if key == 'dimensions' then return { width = w, height = h } end
                if key == 'path' then return original end
                return nil
            end }
        end
        local items = { { photo = photo(6000, 4000) }, { photo = photo(3000, 2000) } }
        local pf = R.preflight(items, { scale = 0.5, exportJpeg = false })
        local pf2 = R.preflight({ { photo = photo(0, 0) } }, { scale = 1 })
        return J.encode({ pixels = pf.pixels, bytes = pf.bytes, free = pf.free, low = pf.lowSeconds,
            high = pf.highSeconds, unknown = pf.unknown, unknown2 = pf2.unknown, bytes2 = pf2.bytes })
    """.replace("__ORIGINAL__", json.dumps(str(original)))
    data = json.loads(lua.execute(script))
    expected_px = (6000 * 4000 + 3000 * 2000) * 0.25
    assert data["pixels"] == pytest.approx(expected_px)
    assert data["bytes"] > expected_px * 6
    assert data["free"] == 500000000
    assert 0 < data["low"] < data["high"]
    assert data["unknown"] == 0
    assert data["unknown2"] == 1


def test_plugin_bridge_and_readme_versions_match(tmp_path):
    from spektrafilm_lr_bridge import __version__ as bridge_version

    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local Info = require 'Info'
        local V = require 'Version'
        return J.encode({ number = V.number(), title = V.title(), version = Info.VERSION })
    """))
    v = data["version"]
    expected = f"{v['major']}.{v['minor']}.{v['revision']}"
    assert data["number"] == expected
    assert data["title"] == "spektrafilm for Lightroom v" + expected
    assert bridge_version == expected
    root = PLUGIN.parent
    for name in ("README.md", "README.hu.md"):
        head = (root / name).read_text(encoding="utf-8").splitlines()[:15]
        assert any(f"**{expected}," in line for line in head), name


def test_runtime_stamp_tracks_engine_python_source_rev_and_legacy_rev(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    venv_python = (tmp_path / "std dir" / "appData" / "spektrafilm-lr" / "venv" /
                   ("Scripts" if os.name == "nt" else "bin") /
                   ("python.exe" if os.name == "nt" else "python"))
    venv_python.parent.mkdir(parents=True, exist_ok=True)
    venv_python.write_text("", encoding="utf-8")
    out = lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local P = import('LrPrefs').prefsForPlugin()
        local commit0, py0, rev0 = R.SPEKTRAFILM_COMMIT, R.PYTHON_VERSION, R.RUNTIME_REV
        local stamp = R.runtimeStamp()
        P.runtimeStamp = stamp
        local same = R.needsUpdate()
        R.SPEKTRAFILM_COMMIT = '1111111111111111111111111111111111111111'
        local changedCommit = R.needsUpdate()
        P.runtimeStamp = R.runtimeStamp()
        R.PYTHON_VERSION = '3.14'
        local changedPython = R.needsUpdate()
        P.runtimeStamp = R.runtimeStamp()
        P.spektrafilmSource = '-e /tmp/local clone'
        local changedSource = R.needsUpdate()
        P.runtimeStamp = R.runtimeStamp()
        R.RUNTIME_REV = 999
        local changedRev = R.needsUpdate()
        -- Legacy environment (created before runtimeStamp): the old RUNTIME_REV contract.
        R.SPEKTRAFILM_COMMIT, R.PYTHON_VERSION, R.RUNTIME_REV = commit0, py0, rev0
        P.spektrafilmSource = nil
        P.runtimeStamp = nil
        P.runtimeRev = rev0
        local legacySame = R.needsUpdate()
        local legacyAdopted = P.runtimeStamp ~= nil
        P.runtimeStamp = nil
        P.runtimeRev = rev0 - 1
        local legacyOld = R.needsUpdate()
        return J.encode({ stamp = stamp, same = same, changedCommit = changedCommit,
            changedPython = changedPython, changedSource = changedSource, changedRev = changedRev,
            legacySame = legacySame, legacyAdopted = legacyAdopted, legacyOld = legacyOld })
    """)
    data = json.loads(out)
    assert "3bb2c2d2801ff68b92019cf1dbcbb133d60832bc|3.13|2|" in data["stamp"]
    assert data["same"] is False
    assert data["changedCommit"] is True
    assert data["changedPython"] is True
    assert data["changedSource"] is True
    assert data["changedRev"] is True
    assert data["legacySame"] is False
    assert data["legacyAdopted"] is True
    assert data["legacyOld"] is True


def test_profile_cache_is_cleared_after_setup(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local calls = 0
        R.callBridge = function()
            calls = calls + 1
            return { films = { { id = 'film_' .. calls } }, prints = {} }
        end
        local first = R.profiles()
        local again = R.profiles()
        R.clearProfileCache()
        local refreshed = R.profiles()
        return J.encode({ calls = calls, first = first.films[1].id, again = again.films[1].id,
            refreshed = refreshed.films[1].id })
    """))
    assert data == {"calls": 2, "first": "film_1", "again": "film_1", "refreshed": "film_2"}


def test_setup_builds_in_staging_and_keeps_the_working_environment_on_failure(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local P = import('LrPrefs').prefsForPlugin()
        local FU = import 'LrFileUtils'
        local PU = import 'LrPathUtils'
        local target = R.venvDir()
        local staging = target .. '.new'
        local backup = target .. '.old'

        FU.createAllDirectories(PU.parent(R.venvPython()))
        local f = io.open(R.venvPython(), 'wb'); f:write('old'); f:close()
        local m = io.open(target .. '/old-marker', 'wb'); m:write('old'); m:close()

        R.findUv = function() return 'uv' end
        local doctorPython
        R.callBridge = function(args, python)
            doctorPython = python
            return { spektrafilm = '0.3.4', python = '3.13.18', spektrafilm_path = '/x/spektrafilm' }
        end
        local mode = 'ok'
        R.runArgv = function(argv)
            local isVenv = false
            for _, a in ipairs(argv) do if a == 'venv' then isVenv = true end end
            if isVenv then
                local stage = argv[#argv]
                local py = R.venvPython(stage)
                FU.createAllDirectories(PU.parent(py))
                local nf = io.open(py, 'wb'); nf:write('new'); nf:close()
                local nm = io.open(stage .. '/new-marker', 'wb'); nm:write('new'); nm:close()
                return 0
            end
            for _, a in ipairs(argv) do
                if a == 'pip' and mode == 'pip-fail' then return 1 end
            end
            return 0
        end

        local ok = R.setup(nil)
        local afterOk = {
            ok = ok,
            newMarker = FU.exists(target .. '/new-marker') == 'file',
            oldMarkerGone = FU.exists(target .. '/old-marker') == false,
            stamp = P.runtimeStamp == R.runtimeStamp(),
            rev = P.runtimeRev == R.RUNTIME_REV,
            pythonPathCleared = P.pythonPath == nil,
            stagingGone = FU.exists(staging) == false,
            backupGone = FU.exists(backup) == false,
            doctorPython = doctorPython,
        }
        local nf = io.open(R.venvPython(), 'rb'); afterOk.newPython = nf:read('*a'); nf:close()

        mode = 'pip-fail'
        local ok2 = R.setup(nil)
        local afterFail = {
            ok = ok2,
            newMarker = FU.exists(target .. '/new-marker') == 'file',
            stagingGone = FU.exists(staging) == false,
            backupGone = FU.exists(backup) == false,
            stampSame = P.runtimeStamp == R.runtimeStamp(),
        }

        mode = 'ok'
        R.callBridge = function() return nil, 'doctor boom' end
        local ok3 = R.setup(nil)
        local afterDoctorFail = {
            ok = ok3,
            newMarker = FU.exists(target .. '/new-marker') == 'file',
            stagingGone = FU.exists(staging) == false,
        }
        return J.encode({ afterOk = afterOk, afterFail = afterFail,
            afterDoctorFail = afterDoctorFail })
    """)
    data = json.loads(out)
    ok = data["afterOk"]
    assert ok["ok"] is True and ok["newMarker"] and ok["oldMarkerGone"]
    assert ok["stamp"] and ok["rev"] and ok["pythonPathCleared"]
    assert ok["stagingGone"] and ok["backupGone"]
    assert ok["newPython"] == "new"
    expected = tmp_path / "std dir" / "appData" / "spektrafilm-lr" / "venv.new"
    expected = expected / ("Scripts" if os.name == "nt" else "bin") / (
        "python.exe" if os.name == "nt" else "python")
    assert ok["doctorPython"] == str(expected)
    fail = data["afterFail"]
    assert fail["ok"] is False and fail["newMarker"]
    assert fail["stagingGone"] and fail["backupGone"] and fail["stampSame"]
    doctor_fail = data["afterDoctorFail"]
    assert doctor_fail["ok"] is False and doctor_fail["newMarker"] and doctor_fail["stagingGone"]


def test_recipe_records_actual_engine_and_replaces_existing_sidecar(tmp_path):
    lua, _ = make_runtime(tmp_path)
    output = tmp_path / "IMG_0001_sf_kodak_gold_200.tif"
    script = """
        local J = require 'JSON'
        local Recipe = require 'Recipe'
        local output = __OUTPUT__
        local settings = { film = 'kodak_gold_200', print = '', advanced = '', values = {} }
        local first, err = Recipe.write(output, settings, {
            sourceUuid = 'u', sourcePath = '/p/IMG.CR3',
            engine = { version = '0.3.9', commit = 'abcdef1234567',
                       source = 'https://example/archive/abcdef1234567.zip' },
            bridge = '0.2.0',
        })
        local read1 = Recipe.read(output)
        local second, err2 = Recipe.write(output, settings, {
            sourceUuid = 'u', sourcePath = '/p/IMG.CR3',
            engine = { version = '0.4.0', commit = '9999999999999', source = 'file:///local' },
            bridge = '0.2.1',
        })
        local read2 = Recipe.read(output)
        local fallback = Recipe.build(settings, {})
        return J.encode({
            first = first or J.null, second = second or J.null, err = err or J.null, err2 = err2 or J.null,
            e1 = read1.engine, v1 = read1.engine_info and read1.engine_info.version,
            s1 = read1.engine_info and read1.engine_info.source, b1 = read1.bridge,
            e2 = read2.engine, v2 = read2.engine_info and read2.engine_info.version,
            s2 = read2.engine_info and read2.engine_info.source, b2 = read2.bridge,
            fallbackEngine = fallback.engine,
            fallbackInfo = fallback.engine_info,
        })
    """.replace("__OUTPUT__", json.dumps(str(output)))
    data = json.loads(lua.execute(script))
    assert data["err"] is None and data["err2"] is None
    assert data["e1"] == "abcdef1234567" and data["v1"] == "0.3.9"
    assert data["s1"] == "https://example/archive/abcdef1234567.zip" and data["b1"] == "0.2.0"
    assert data["e2"] == "9999999999999" and data["v2"] == "0.4.0"
    assert data["s2"] == "file:///local" and data["b2"] == "0.2.1"
    assert data["fallbackEngine"] == "3bb2c2d2801ff68b92019cf1dbcbb133d60832bc"
    assert data["fallbackInfo"] in ({}, [])
    raw = json.loads((tmp_path / "IMG_0001_sf_kodak_gold_200.sfrecipe.json").read_text(encoding="utf-8"))
    assert raw["engine"] == "9999999999999"
    assert raw["engine_info"] == {"version": "0.4.0", "commit": "9999999999999", "source": "file:///local"}
    assert raw["bridge"] == "0.2.1"
    assert raw["plugin"] == "0.2.0"
    assert sorted(p.name for p in tmp_path.glob("IMG_0001_sf_kodak_gold_200.sfrecipe.json*")) == [
        "IMG_0001_sf_kodak_gold_200.sfrecipe.json"]

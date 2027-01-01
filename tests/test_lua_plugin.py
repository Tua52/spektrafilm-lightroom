"""Lua-side tests: run the plugin modules in Lua 5.1 (lupa) against a mocked Lightroom SDK.

LrTasks.execute is emulated with a real shell call so the generated scripts,
quoting and the Python bridge are exercised end to end.
"""
from __future__ import annotations

import json
import hashlib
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


def test_i18n_is_english_only(tmp_path):
    lua, _ = make_runtime(tmp_path)
    s = _strings(lua)
    assert set(s) == {"en"}
    assert "lang.label" not in s["en"]
    api = json.loads(lua.execute("""
        local I = require 'I18n'
        local J = require 'JSON'
        return J.encode({
            languages = I.LANGUAGES == nil,
            lang = I.lang == nil,
            setLang = I.setLang == nil,
            tIn = I.tIn == nil,
        })
    """))
    assert api == {"languages": True, "lang": True, "setLang": True, "tIn": True}


def test_i18n_keys_used_in_code_exist(tmp_path):
    import re

    lua, _ = make_runtime(tmp_path)
    keys = set(_strings(lua)["en"])
    pattern = re.compile(r"""\b(?:T|I18n\.t)\s*\(?\s*'([a-z][\w.]*)'""")
    used = {m.group(1) for p in LUA_FILES for m in pattern.finditer(p.read_text(encoding="utf-8"))}
    assert used, "regex found no keys"
    assert sorted(k for k in used - keys if not k.endswith(".")) == []
    defs = json.loads(lua.execute("local J = require 'JSON'; return J.encode(require('Params').defs)"))
    for d in defs:
        assert f"p.{d['path']}" in keys and f"p.{d['path']}.tip" in keys, d["path"]


def test_i18n_is_always_english_even_with_a_legacy_preference(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    t = lua.eval("function(k) return require('I18n').t(k) end")
    assert t("btn.cancel") == "Cancel"
    prefs.uiLanguage = "hu"
    assert t("btn.cancel") == "Cancel"
    prefs.uiLanguage = "xx"
    assert t("btn.cancel") == "Cancel"


def test_help_paths_cover_user_settings_and_expert_guides(tmp_path):
    lua, _ = make_runtime(tmp_path)
    paths = json.loads(lua.execute("""
        local J = require 'JSON'
        local H = require 'Help'
        return J.encode({
            H.path(), H.path('settings'), H.path('expert'), H.path('explorer'),
        })
    """))
    assert [Path(p).name for p in paths] == [
        "help_en.html", "settings_en.html", "expert_en.html",
        "film-explorer_en.html",
    ]
    assert all(Path(p).is_file() for p in paths)


def test_plugin_logo_is_bundled_and_used_by_help_header(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        LrView = import 'LrView'
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'column', 'row', 'static_text', 'push_button', 'popup_menu', 'picture' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        LrView.bind = function(x) return { key = x } end
        local H = require 'Help'
        local path = H.logoPath()
        local logo = H.logo(f)
        return J.encode({ path = path, exists = import('LrFileUtils').exists(path) == 'file',
            width = logo.args.width, height = logo.args.height, value = logo.args.value })
    """))
    assert Path(data["path"]).name == "spektrafilm_lr_logo.png"
    assert data["exists"] and Path(data["path"]).is_file()
    assert (data["width"], data["height"]) == (200, 81)
    assert data["value"] == data["path"]
    from PIL import Image
    with Image.open(data["path"]) as logo:
        assert logo.size == (200, 81)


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
        "text": "In use: spektrafilm version not available (run Set up / repair film engine).",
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


def test_render_profile_defaults_and_is_an_output_option(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local Params = require 'Params'
        local J = require 'JSON'
        local s, err = Params.sanitizeSettings({ film = 'kodak_portra_400', renderProfile = 'speed' })
        local preset = s and Params.presetSettings(s) or nil
        local bad, badErr = Params.sanitizeSettings({ film = 'kodak_portra_400', renderProfile = 'turbo' })
        local props = {}
        Params.toProps(props, { renderProfile = 'balanced' })
        local roundtrip = Params.fromProps(props)
        return J.encode({
            ok = s ~= nil, err = err or J.null,
            defaultProfile = Params.defaultSettings.renderProfile,
            excludedFromPreset = (preset and preset.renderProfile == nil) or false,
            outputKey = Params.OUTPUT_KEYS.renderProfile == true,
            roundtrip = roundtrip.renderProfile,
            bad = bad == nil, badErr = badErr or '',
        })
    """)
    data = json.loads(out)
    assert data["ok"], data["err"]
    assert data["defaultProfile"] == "balanced"
    assert data["excludedFromPreset"] and data["outputKey"]
    assert data["roundtrip"] == "balanced"
    assert data["bad"] and "renderProfile" in data["badErr"]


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


def test_preset_bar_is_native_popup_save_and_more_menu(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        LrView = import 'LrView'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'row', 'column', 'static_text', 'push_button', 'checkbox', 'separator',
                'spacer', 'popup_menu', 'picture' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        f.label_spacing = function() return 4 end
        LrView.osFactory = function() return f end
        local Params = require 'Params'
        Params.savePresets({
            Alpha = { film = 'kodak_gold_200', values = {} },
            Zebra = { film = 'kodak_portra_400', values = {} },
        })
        local function observable()
            local t = { observers = {} }
            function t:addObserver(k, fn) self.observers[k] = fn end
            return t
        end
        local props = observable()
        props.presetSelected = ''
        props.presetAction = 'more'
        local D = require 'Dialogs'
        local requested = {}
        local view = D.presetControls(f, props, { request = function(a) requested[#requested + 1] = a end })
        local buttons, popups = {}, {}
        for _, n in ipairs(view.args) do
            for _, c in ipairs(n.args) do
                if c.kind == 'push_button' then buttons[#buttons + 1] = c.args.title end
                if c.kind == 'popup_menu' then
                    local items = c.args.items
                    if type(items) == 'table' and items.key then items = props[items.key] end
                    local titles = {}
                    for _, it in ipairs(items) do
                        titles[#titles + 1] = { title = it.title, value = it.value, separator = it.separator }
                    end
                    popups[#popups + 1] = { key = c.args.value.key, titles = titles }
                end
            end
        end
        for _, n in ipairs(view.args) do
            for _, c in ipairs(n.args) do
                if c.kind == 'push_button' and c.args.action then c.args.action() end
            end
        end
        props.observers.presetAction(nil, nil, 'rename')
        props.presetSelected = 'Alpha'
        props.observers.presetSelected(nil, nil, 'Alpha')
        return J.encode({ buttons = buttons, popups = popups, requested = requested,
            film = props.film, action = props.presetAction })
    """))
    assert data["buttons"] == ["Save..."]
    preset_popup, more_popup = data["popups"]
    assert preset_popup["key"] == "presetSelected"
    assert [t.get("title") for t in preset_popup["titles"]] == [
        "Choose a preset...", "Alpha", "Zebra"]
    assert more_popup["key"] == "presetAction"
    more = more_popup["titles"]
    assert more[0]["title"] == "More..."
    assert any(t.get("separator") for t in more)
    assert [t["value"] for t in more if t.get("value") and t["value"] != "more"] == [
        "rename", "duplicate", "delete", "import", "export"]
    assert data["requested"] == ["save", "rename"]
    assert data["action"] == "more"
    # Choosing a preset applies it immediately; there is no Load button.
    assert data["film"] == "kodak_gold_200"


def test_preset_actions_use_native_dialogs_and_keep_output_options(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        LrView = import 'LrView'
        LrBinding = import 'LrBinding'
        LrFunctionContext = import 'LrFunctionContext'
        LrDialogs = import 'LrDialogs'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'row', 'column', 'static_text', 'edit_field', 'push_button',
                'popup_menu', 'separator', 'spacer', 'picture', 'checkbox' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        LrView.osFactory = function() return f end
        local dialogProps
        LrBinding.makePropertyTable = function()
            dialogProps = {}
            return dialogProps
        end
        LrFunctionContext.callWithContext = function(name, fn) return fn({}) end
        local nextName, seenDefault = '', nil
        LrDialogs.presentModalDialog = function()
            seenDefault = dialogProps.presetName
            dialogProps.presetName = nextName
            return 'ok'
        end
        LrDialogs.confirm = function() return 'ok' end
        LrDialogs.showBezel = noop
        LrDialogs.message = noop
        local opened, savedPath = {}, '/tmp/exported.json'
        LrDialogs.runOpenPanel = function() return opened end
        LrDialogs.runSavePanel = function() return savedPath end
        local Runtime = require 'Runtime'
        local readText = ''
        Runtime.readFile = function() return readText end
        local written = {}
        Runtime.writeFile = function(path, text) written = { path = path, text = text }; return true end
        local Params = require 'Params'
        local PIO = require 'PresetIO'
        Params.savePresets({
            Alpha = { film = 'kodak_gold_200', values = {} },
            Beta = { film = 'kodak_portra_400', values = {} },
        })
        local D = require 'Dialogs'
        local state = { presetSelected = 'Alpha' }
        local settings = { film = 'kodak_gold_200', values = {},
            outputMode = 'custom', outputCustomFolder = '/tmp/out', scale = 0.75 }
        nextName = 'Gamma'
        D.presetAction('save', settings, state)
        local afterSave = state.presetSelected

        state.presetSelected = 'Alpha'
        nextName = 'Delta'
        D.presetAction('rename', settings, state)
        local stateAfterRename = state.presetSelected
        local all = Params.presets()
        local renamed = all.Delta ~= nil and all.Alpha == nil

        state.presetSelected = 'Delta'
        nextName = 'Delta copy'
        D.presetAction('duplicate', settings, state)
        local copyDefault = seenDefault
        all = Params.presets()
        local duplicated = all['Delta copy'] ~= nil and state.presetSelected == 'Delta copy'

        state.presetSelected = 'Beta'
        D.presetAction('delete', settings, state)
        all = Params.presets()
        local deleted = all.Beta == nil and state.presetSelected == ''

        readText = PIO.encode('Imported look', {
            film = 'fujifilm_velvia_100', values = {},
        })
        opened = { '/tmp/imported.json' }
        state.presetSelected = 'Delta'
        local imported, importedState = D.presetAction('import', settings, state)
        all = Params.presets()
        local importedName = importedState.presetSelected

        savedPath = '/tmp/exported.json'
        local exported, exportState = D.presetAction('export', settings, importedState)
        return J.encode({
            afterSave = afterSave, saved = Params.presets().Gamma ~= nil,
            renamed = renamed, stateAfterRename = stateAfterRename,
            copyDefault = copyDefault, duplicated = duplicated,
            deleted = deleted, importedName = importedName, imported = all[importedName] ~= nil,
            film = imported.film, outputMode = imported.outputMode, custom = imported.outputCustomFolder,
            scale = imported.scale, exported = written.path, exportHasFormat = written.text:find('spektrafilm-lr-preset', 1, true) ~= nil,
            exportState = exportState.presetSelected, exportOK = exported ~= nil,
        })
    """))
    assert data["saved"] and data["afterSave"] == "Gamma"
    assert data["renamed"] and data["stateAfterRename"] == "Delta"
    assert data["copyDefault"] == "Delta copy"
    assert data["duplicated"]
    assert data["deleted"]
    assert data["importedName"] == "Imported look"
    assert data["imported"]
    assert data["film"] == "fujifilm_velvia_100"
    assert data["outputMode"] == "custom"
    assert data["custom"] == "/tmp/out"
    assert data["scale"] == 1
    assert data["exported"] == "/tmp/exported.json"
    assert data["exportHasFormat"]
    assert data["exportState"] == "Imported look"
    assert data["exportOK"]


def test_render_dialog_closes_before_name_dialog_and_reopens(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        LrView = import 'LrView'
        LrBinding = import 'LrBinding'
        LrFunctionContext = import 'LrFunctionContext'
        LrDialogs = import 'LrDialogs'
        LrView.bind = function(x)
            if type(x) == 'table' then return x end
            return { key = x }
        end
        LrView.share = function() return {} end
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'row', 'column', 'static_text', 'push_button', 'checkbox', 'separator',
                'spacer', 'popup_menu', 'picture', 'edit_field', 'slider', 'radio_button',
                'tab_view', 'tab_view_item' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        f.label_spacing = function() return 4 end
        LrView.osFactory = function() return f end
        local propsList = {}
        LrBinding.makePropertyTable = function()
            local p = { observers = {} }
            function p:addObserver(k, fn) self.observers[k] = fn end
            propsList[#propsList + 1] = p
            return p
        end
        LrFunctionContext.callWithContext = function(name, fn)
            return fn({ addCleanupHandler = noop })
        end
        local showCount, stopped = 0, nil
        LrDialogs.stopModalWithResult = function(view, result) stopped = result end
        local function find(n, kind, title)
            if type(n) ~= 'table' then return nil end
            local a = n.args
            if type(a) == 'table' then
                if n.kind == kind and a.title == title then return a end
                for _, child in ipairs(a) do
                    local hit = find(child, kind, title)
                    if hit then return hit end
                end
            end
        end
        LrDialogs.presentModalDialog = function(args)
            showCount = showCount + 1
            if showCount == 1 then
                local save = find(args.contents, 'push_button', 'Save...')
                assert(save, 'Save button missing')
                save.action()
                return stopped
            elseif showCount == 2 then
                local last = propsList[#propsList]
                last.presetName = 'Saved preset'
                return 'ok'
            end
            return 'cancel'
        end
        LrDialogs.showBezel = noop
        LrDialogs.message = noop
        LrDialogs.confirm = function() return 'cancel' end
        local Runtime = require 'Runtime'
        Runtime.profiles = function()
            return {
                films = { { id = 'kodak_portra_400', name = 'Kodak Portra 400', type = 'negative',
                    support = 'film', stage = 'filming' } },
                prints = {},
            }
        end
        local Preview = require 'Preview'
        Preview.attach = function()
            return { view = function() return node('row') end }
        end
        local Params = require 'Params'
        local D = require 'Dialogs'
        local result = D.render(Params.load(), { count = 1, rawCount = 0 })
        local saved = Params.presets()['Saved preset']
        return J.encode({ cancelled = result == nil, shows = showCount, stopped = stopped or J.null,
            saved = saved ~= nil, film = saved and saved.film or J.null })
    """))
    assert data == {
        "cancelled": True, "shows": 3, "stopped": "other",
        "saved": True, "film": "kodak_portra_400",
    }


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


def test_preview_quality_controls_render_size_and_zoom_levels(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local P = require 'Preview'
        local qualities = {}
        for i, item in ipairs(P.QUALITIES) do
            qualities[i] = { value = item.value, titleKey = item.titleKey, size = item.size }
        end
        local detailed = P.zoomLevels(P.DETAILED_SIZE)
        local fast = P.zoomLevels(P.SIZE)
        return J.encode({
            defaultQuality = P.normalizeQuality(nil),
            invalidQuality = P.normalizeQuality('ultra'),
            fastSize = P.qualitySize(P.QUALITY_FAST),
            detailedSize = P.qualitySize(P.QUALITY_DETAILED),
            qualities = qualities, fast = fast, detailed = detailed,
            detailStepFit = P.stepZoom(P.ZOOM_FIT, 1, P.DETAILED_SIZE),
            detailStepOne = P.stepZoom(detailed[2].value, 1, P.DETAILED_SIZE),
            detailStepMax = P.stepZoom(detailed[#detailed].value, 1, P.DETAILED_SIZE),
            detailStepDown = P.stepZoom(detailed[2].value, -1, P.DETAILED_SIZE),
            fastClamp = P.viewRequest(99, 0.5, 0.5, true, P.SIZE).zoom,
            detailedClamp = P.viewRequest(99, 0.5, 0.5, true, P.DETAILED_SIZE).zoom,
            detailView = P.viewRequest(detailed[#detailed].value, 0.01, 0.99, true, P.DETAILED_SIZE),
            detailMax = P.maxZoom(P.DETAILED_SIZE),
        })
    """))
    assert data["defaultQuality"] == data["invalidQuality"] == "fast"
    assert data["fastSize"] == 480
    assert data["detailedSize"] == 1440
    assert data["qualities"] == [
        {"value": "fast", "titleKey": "pv.quality.fast", "size": 480},
        {"value": "detailed", "titleKey": "pv.quality.detailed", "size": 1440},
    ]
    fast = [item["value"] for item in data["fast"]]
    detailed = [item["value"] for item in data["detailed"]]
    assert fast == pytest.approx([1, 480 / 360, 2 * 480 / 360, 3 * 480 / 360, 4 * 480 / 360])
    assert detailed == pytest.approx([1, 4, 8, 12, 16])
    assert data["detailMax"] == pytest.approx(16)
    assert data["detailStepFit"] == pytest.approx(4)
    assert data["detailStepOne"] == pytest.approx(8)
    assert data["detailStepMax"] == pytest.approx(16)
    assert data["detailStepDown"] == pytest.approx(1)
    assert data["fastClamp"] == pytest.approx(4 * 480 / 360)
    assert data["detailedClamp"] == pytest.approx(16)
    half = 0.5 / 16
    assert data["detailView"]["zoom"] == pytest.approx(16)
    assert data["detailView"]["pan_x"] == pytest.approx(half)
    assert data["detailView"]["pan_y"] == pytest.approx(1 - half)


def test_preview_view_builds_the_zoom_toolbar_and_sync_controls(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        local LrTasks = import 'LrTasks'
        LrTasks.startAsyncTask = noop
        LrView = import 'LrView'
        LrView.bind = function(x)
            if type(x) == 'table' then return x end
            return { key = x }
        end
        LrView.share = function() return {} end
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'row', 'column', 'static_text', 'push_button', 'checkbox', 'picture',
                'separator', 'spacer', 'popup_menu' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        f.label_spacing = function() return 4 end
        local Runtime = require 'Runtime'
        Runtime.newWorkDir = function() return '/tmp/spektrafilm-preview-test' end
        local Preview = require 'Preview'
        local P = Preview
        local props = {}
        local context = { addCleanupHandler = noop }
        local preview = Preview.attach(context, props, { request = function() return nil end })
        local initialQuality = props.pvQuality
        local view = preview:view(f)
        local buttons, pictures, labels, syncKey, menus = {}, {}, {}, nil, {}
        local function walk(n)
            if type(n) ~= 'table' then return end
            local a = n.args or {}
            if n.kind == 'push_button' and a.title then buttons[a.title] = a end
            if n.kind == 'picture' then pictures[#pictures + 1] = a end
            if n.kind == 'static_text' and type(a.title) == 'string' then labels[a.title] = true end
            if n.kind == 'popup_menu' and type(a.value) == 'table' then
                menus[a.value.key or ''] = a
            end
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
        props.pvQuality = 'detailed'
        click('1:1')
        local detailedOne = props.pvZoom
        click('+')
        local detailedPlus = props.pvZoom
        click('2×')
        local detailedTwo = props.pvZoom
        click('−')
        local detailedMinus = props.pvZoom
        click('Fit')
        local detailedFit = props.pvZoom
        local canZoomIn = buttons['+'].enabled.transform
        local quality = menus.pvQuality
        local qualityValues = {}
        for i, item in ipairs(quality.items) do qualityValues[i] = item.value end
        local toolbar = {}
        for i, title in ipairs({ 'Fit', '1:1', '2×', '3×', '4×', '−', '+', '←', '↑', '↓', '→', 'Center' }) do
            toolbar[i] = buttons[title] ~= nil
        end
        return J.encode({
            toolbar = toolbar, labels = labels, pictureWidths = { pictures[1].width, pictures[2].width },
            pictureHeights = { pictures[1].height, pictures[2].height }, syncKey = syncKey,
            zoom2 = zoom2, pannedX = pannedX, centeredX = centeredX, plus = plus, minus = minus,
            fitted = fitted, fittedX = fittedX,
            initialQuality = initialQuality, qualityKey = quality.value.key,
            qualityValues = qualityValues, qualityWidth = quality.width,
            detailedOne = detailedOne, detailedPlus = detailedPlus, detailedTwo = detailedTwo,
            detailedMinus = detailedMinus, detailedFit = detailedFit,
            fastPlusAtMax = canZoomIn({ pvZoom = P.ZOOM_MAX, pvQuality = 'fast' }),
            detailedPlusAtFastMax = canZoomIn({ pvZoom = P.ZOOM_MAX, pvQuality = 'detailed' }),
            detailedPlusAtDetailMax = canZoomIn({ pvZoom = P.maxZoom(1440), pvQuality = 'detailed' }),
        })
    """))
    assert data["toolbar"] == [True] * 12
    assert data["labels"].get("Original") and data["labels"].get("Result")
    assert data["labels"].get("Zoom:")
    assert data["labels"].get("Preview quality:")
    assert data["pictureWidths"] == [360, 360]
    assert data["pictureHeights"] == [360, 360]
    assert data["syncKey"] == "pvSync"
    assert data["initialQuality"] == "fast"
    assert data["qualityKey"] == "pvQuality"
    assert data["qualityValues"] == ["fast", "detailed"]
    assert data["qualityWidth"] == 210
    assert data["fastPlusAtMax"] is False
    assert data["detailedPlusAtFastMax"] is True
    assert data["detailedPlusAtDetailMax"] is False
    assert data["zoom2"] == pytest.approx((480 / 360) * 2)
    assert data["pannedX"] == pytest.approx(0.6)
    assert data["centeredX"] == pytest.approx(0.5)
    assert data["plus"] == pytest.approx((480 / 360) * 2)
    assert data["minus"] == pytest.approx(480 / 360)
    assert data["fitted"] == pytest.approx(1)
    assert data["fittedX"] == pytest.approx(0.5)
    assert data["detailedOne"] == pytest.approx(4)
    assert data["detailedPlus"] == pytest.approx(8)
    assert data["detailedTwo"] == pytest.approx(8)
    assert data["detailedMinus"] == pytest.approx(4)
    assert data["detailedFit"] == pytest.approx(1)


def test_preview_quality_preference_defaults_to_fast_and_is_remembered(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        local LrTasks = import 'LrTasks'
        LrTasks.startAsyncTask = noop
        local Preview = require 'Preview'
        local cleanup
        local props = {}
        Preview.attach({ addCleanupHandler = function(_, fn) cleanup = fn end }, props, {
            request = function() return nil end,
        })
        local initial = props.pvQuality
        props.pvQuality = 'detailed'
        cleanup()
        local prefs = import('LrPrefs').prefsForPlugin()
        local saved = prefs.previewQuality
        local nextProps = {}
        Preview.attach({ addCleanupHandler = noop }, nextProps, {
            request = function() return nil end,
        })
        return J.encode({ initial = initial, saved = saved, next = nextProps.pvQuality })
    """))
    assert data == {"initial": "fast", "saved": "detailed", "next": "detailed"}


def test_preview_waits_for_the_detailed_source_before_rerendering(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.globals().PREVIEW_TEST_DIR = str(tmp_path / "preview-ui")
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        local LrTasks = import 'LrTasks'
        local LrFileUtils = import 'LrFileUtils'
        local LrDate = import 'LrDate'
        local dir = PREVIEW_TEST_DIR
        local clock = 0
        LrDate.currentTime = function() return clock end
        LrFileUtils.createAllDirectories(dir)
        local tasks = {}
        LrTasks.startAsyncTask = function(fn) tasks[#tasks + 1] = fn end
        LrTasks.pcall = pcall
        local Runtime = require 'Runtime'
        Runtime.newWorkDir = function() return dir end
        local Preview = require 'Preview'
        local pending, sleepCount, premature, detailed = nil, 0, nil, nil
        local photo = {
            getDevelopSettings = function() return { orientation = 'AB' } end,
            getRawMetadata = function() return dir .. '/original.raw' end,
            requestJpegThumbnail = function(self, width, height, cb)
                if width >= 1000 then
                    pending = { width = width, height = height, callback = cb }
                else
                    cb('fast-thumbnail')
                end
                return {}
            end,
        }
        local props = {}
        Preview.attach({ addCleanupHandler = noop }, props, {
            photo = photo,
            request = function()
                return { mode = 'render', params = { film = 'kodak_portra_400' } }
            end,
        })
        local tick = tasks[1]
        LrTasks.sleep = function()
            sleepCount = sleepCount + 1
            clock = sleepCount * 0.6
            if sleepCount == 3 then
                props.pvQuality = 'detailed'
            elseif sleepCount == 4 then
                premature = LrFileUtils.exists(dir .. '/request-2.json') == 'file'
                pending.callback('detailed-thumbnail')
            elseif sleepCount == 6 then
                local f = assert(io.open(dir .. '/request-2.json', 'r'))
                detailed = J.decode(f:read('*a'))
                f:close()
                error('stop')
            end
        end
        pcall(tick)
        local fast
        local f = io.open(dir .. '/request-1.json', 'r')
        if f then fast = J.decode(f:read('*a')); f:close() end
        return J.encode({
            premature = premature, fast = fast, detailed = detailed,
            requestedWidth = pending and pending.width or J.null,
            requestedHeight = pending and pending.height or J.null,
        })
    """))
    assert data["premature"] is False
    assert data["fast"]["size"] == 480
    assert data["fast"]["input"].endswith("before-1.jpg")
    assert data["fast"]["input_from_lr"] is True
    assert data["requestedWidth"] == data["requestedHeight"] == 1440
    assert data["detailed"]["size"] == 1440
    assert data["detailed"]["input"].endswith("before-2.jpg")
    assert data["detailed"]["before_input"].endswith("before-2.jpg")
    assert data["detailed"]["input_from_lr"] is True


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


def test_render_import_records_the_job_compute_backend(tmp_path):
    """Adding a rendered TIFF to the catalog must read the backend from its job result.

    Regression: the import path referenced the loop-local ``r`` from an earlier
    pass, so the import task died with "attempt to index global 'r' (a nil value)"
    after the simulation had already finished, and no photo reached the catalog.
    """
    lua, prefs = make_runtime(tmp_path)
    photos = tmp_path / "photos"
    photos.mkdir()
    original = photos / "IMG_0001.CR3"
    original.write_bytes(b"fake raw")
    prefs.lastSettings = json.dumps({
        "values": {}, "film": "kodak_portra_400", "inputMode": "raw", "exportJpeg": False,
    })

    script = """
        local J = require 'JSON'
        local baseImport = import
        local LrTasks = baseImport 'LrTasks'
        LrTasks.pcall = pcall

        local Runtime = require 'Runtime'
        local Welcome = require 'Welcome'

        local addedPhotos = {}
        local function catalogPhoto()
            local photo = { props = {}, keywords = {} }
            function photo:setPropertyForPlugin(plugin, key, value) self.props[key] = value end
            function photo:addKeyword(keyword) self.keywords[#self.keywords + 1] = keyword.name end
            return photo
        end

        local source = {}
        function source:getRawMetadata(key)
            if key == 'fileFormat' then return 'RAW' end
            if key == 'path' then return __ORIGINAL__ end
            if key == 'uuid' then return 'uuid-source-1' end
            return nil
        end

        local catalog = { getTargetPhotos = function() return { source } end }
        function catalog:addPhoto(path)
            local photo = catalogPhoto()
            addedPhotos[#addedPhotos + 1] = photo
            return photo
        end
        function catalog:withWriteAccessDo(name, fn, opts) fn(); return 'ok' end
        function catalog:createKeyword(name) return { name = name } end
        function catalog:setSelectedPhotos() end

        local log = { messages = {}, bezels = 0 }
        local dialogs = {
            message = function(title, body, style) log.messages[#log.messages + 1] = tostring(body) end,
            confirm = function() return 'cancel' end,
            attachErrorDialogToFunctionContext = function() end,
            showBezel = function(msg) log.bezels = log.bezels + 1 end,
        }
        local progress = { setCaption = function() end, setPortionComplete = function() end,
            done = function() end, isCanceled = function() return false end }
        local overrides = {
            LrDialogs = dialogs,
            LrApplication = { activeCatalog = function() return catalog end },
            LrFunctionContext = { callWithContext = function(name, fn)
                return fn({ addCleanupHandler = function() end }) end },
            LrProgressScope = setmetatable({}, { __call = function() return progress end }),
        }
        import = function(name)
            if overrides[name] ~= nil then return overrides[name] end
            return baseImport(name)
        end

        Welcome.maybeShow = function() return true end
        Runtime.isReady = function() return true end
        Runtime.profiles = function()
            return { films = { { id = 'kodak_portra_400', name = 'Kodak Portra 400' } }, prints = {} }
        end
        Runtime.runBridgeWithProgress = function(args, files)
            local jobs = Runtime.readJson(args[3])
            for _, job in ipairs(jobs.jobs) do Runtime.writeFile(job.output, 'fake tiff') end
            Runtime.writeJson(files.result, {
                status = 'done',
                engine = { version = '0.3.4', commit = 'engine-commit', compute = { backend = 'cpu' } },
                bridge = '0.4.0',
                results = { { id = '1', ok = true, compute = 'cpu' } },
            })
            return 0, ''
        end

        require('RenderTask').renderLast()
        return J.encode({ added = #addedPhotos,
            props = addedPhotos[1] and addedPhotos[1].props or J.object({}),
            keywords = addedPhotos[1] and addedPhotos[1].keywords or {},
            messages = log.messages, bezels = log.bezels })
    """.replace("__ORIGINAL__", json.dumps(str(original)))
    data = json.loads(lua.execute(script))

    assert data["added"] == 1
    assert data["messages"] == [], data["messages"]
    assert data["bezels"] == 1
    assert data["props"]["sfFilm"] == "kodak_portra_400"
    assert data["props"]["sfSource"] == "uuid-source-1"
    assert data["keywords"] == ["Kodak Portra 400"]
    output = photos / "IMG_0001_sf_kodak_portra_400.tif"
    assert output.read_text(encoding="utf-8") == "fake tiff"
    recipe = json.loads((photos / "IMG_0001_sf_kodak_portra_400.sfrecipe.json").read_text(encoding="utf-8"))
    assert recipe["engine_info"]["compute"]["backend"] == "cpu"
    assert recipe["engine_info"]["compute"]["available"] is False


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
    head = (root / "README.md").read_text(encoding="utf-8").splitlines()[:15]
    assert any(f"**{expected}," in line for line in head), "README.md"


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
    assert "5d14af4e3b16b1fe282126943f03ac1d74d81c19|3.13|6|" in data["stamp"]
    assert data["same"] is False
    assert data["changedCommit"] is True
    assert data["changedPython"] is True
    assert data["changedSource"] is True
    assert data["changedRev"] is True
    assert data["legacySame"] is False
    assert data["legacyAdopted"] is True
    assert data["legacyOld"] is True


def test_runtime_stamp_tracks_the_core_dependency_lock(tmp_path):
    lua, _ = make_runtime(tmp_path)
    venv_python = (tmp_path / "std dir" / "appData" / "spektrafilm-lr" / "venv" /
                   ("Scripts" if os.name == "nt" else "bin") /
                   ("python.exe" if os.name == "nt" else "python"))
    venv_python.parent.mkdir(parents=True, exist_ok=True)
    venv_python.write_text("", encoding="utf-8")
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local P = import('LrPrefs').prefsForPlugin()
        local digest = R.coreLockDigest()
        P.runtimeStamp = R.runtimeStamp()
        local same = R.needsUpdate()
        local realDigest = R.coreLockDigest
        R.coreLockDigest = function() return 'deadbeef' end
        local changed = R.needsUpdate()
        R.coreLockDigest = realDigest
        return J.encode({ digest = digest, same = same, changed = changed })
    """))
    assert re.fullmatch(r"[0-9a-f]{8}", data["digest"])
    assert data["digest"] != "missing"
    assert data["same"] is False
    assert data["changed"] is True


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


def test_pinned_source_is_the_bundled_engine_wheel(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local F = import 'LrFileUtils'
        return J.encode({ source = R.spektrafilmSource(), wheel = R.bundledEngineWheel(),
            commit = R.SPEKTRAFILM_COMMIT, exists = F.exists(R.bundledEngineWheel()) })
    """))
    assert data["source"] == data["wheel"]
    wheel = Path(data["wheel"])
    assert wheel.is_file() and wheel.suffix == ".whl"
    assert wheel.parent.name == "vendor" and wheel.parent.parent.name == "spektrafilm.lrplugin"
    assert data["exists"] == "file"
    assert data["commit"] == "5d14af4e3b16b1fe282126943f03ac1d74d81c19"


def test_setup_fails_cleanly_when_the_bundled_engine_wheel_is_missing(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        R.bundledEngineWheel = function() return '/definitely/not/spektrafilm.whl' end
        local ok, err = R.setup(nil)
        return J.encode({ ok = ok, err = err })
    """))
    assert data["ok"] is False
    assert "bundled engine wheel" in data["err"]


def test_install_uv_downloads_the_pinned_verifiable_release(tmp_path):
    if os.name == "nt":
        pytest.skip("the generated shell script is inspected directly")
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        R.arch = function() return 'arm64' end
        local script
        R.runArgv = function(argv)
            if argv[1] == '/bin/sh' then
                script = R.readFile(argv[2])
                local rel = R.uvRelease()
                local f = io.open(rel.exe, 'wb'); f:write('uv'); f:close()
            end
            return 0
        end
        local uv = R.installUv(R.join(R.dataDir(), 'uv.log'))
        return J.encode({ uv = uv or J.null, script = script or J.null,
            version = R.UV_VERSION, sha = R.UV_SHA256['aarch64-apple-darwin'],
            expected = R.uvRelease().exe })
    """))
    assert data["uv"] == data["expected"]
    assert data["version"] == "0.14.0"
    assert data["sha"] == "9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1"
    script = data["script"]
    assert f"/releases/download/0.14.0/uv-aarch64-apple-darwin.tar.gz" in script
    assert data["sha"] in script
    assert "shasum -a 256 -c" in script
    assert "tar -xzf" in script


def test_setup_installs_engine_without_deps_then_the_locked_core(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local FU = import 'LrFileUtils'
        local PU = import 'LrPathUtils'
        local target = R.venvDir()
        FU.createAllDirectories(PU.parent(R.venvPython()))
        local f = io.open(R.venvPython(), 'wb'); f:write('old'); f:close()
        R.findUv = function() return 'uv' end
        R.callBridge = function()
            return { spektrafilm = '0.3.4', python = '3.13.18' }
        end
        local cmds = {}
        R.runArgv = function(argv)
            local isVenv = false
            for _, a in ipairs(argv) do if a == 'venv' then isVenv = true end end
            if isVenv then
                local stage = argv[#argv]
                local py = R.venvPython(stage)
                FU.createAllDirectories(PU.parent(py))
                local nf = io.open(py, 'wb'); nf:write('new'); nf:close()
                return 0
            end
            local copy = {}
            for i, a in ipairs(argv) do copy[i] = a end
            cmds[#cmds + 1] = copy
            return 0
        end
        local ok = R.setup(nil)
        return J.encode({ ok = ok, cmds = cmds, lock = R.coreLockPath(),
            source = R.spektrafilmSource() })
    """)
    data = json.loads(out)
    assert data["ok"] is True
    pip_cmds = [cmd for cmd in data["cmds"] if "pip" in cmd and "install" in cmd]
    assert len(pip_cmds) == 2
    engine, deps = pip_cmds
    assert "--no-deps" in engine and "--require-hashes" not in engine
    assert data["source"] in engine
    assert data["lock"] in deps
    assert "--no-deps" in deps and "--require-hashes" in deps
    assert deps[deps.index("-r") + 1] == data["lock"]


def test_setup_fails_cleanly_when_the_core_lock_is_missing(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        R.coreLockPath = function() return '/definitely/not/requirements-core.lock' end
        local ok, err = R.setup(nil)
        return J.encode({ ok = ok, err = err })
    """))
    assert data["ok"] is False
    assert "requirements-core.lock" in data["err"]


def test_setup_keeps_upstream_dependencies_for_a_custom_source(tmp_path):
    source = tmp_path / "local clone"
    (source / "src" / "spektrafilm").mkdir(parents=True)
    (source / "pyproject.toml").write_text("[project]\nname='spektrafilm'\n", encoding="utf-8")
    (source / "src" / "spektrafilm" / "__init__.py").write_text("", encoding="utf-8")
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local P = import('LrPrefs').prefsForPlugin()
        local FU = import 'LrFileUtils'
        local PU = import 'LrPathUtils'
        P.spektrafilmSource = '-e ' .. __SOURCE__
        local target = R.venvDir()
        FU.createAllDirectories(PU.parent(R.venvPython()))
        local f = io.open(R.venvPython(), 'wb'); f:write('old'); f:close()
        R.findUv = function() return 'uv' end
        R.callBridge = function()
            return { spektrafilm = '0.3.4', python = '3.13.18' }
        end
        local cmds = {}
        R.runArgv = function(argv)
            local isVenv = false
            for _, a in ipairs(argv) do if a == 'venv' then isVenv = true end end
            if isVenv then
                local stage = argv[#argv]
                local py = R.venvPython(stage)
                FU.createAllDirectories(PU.parent(py))
                local nf = io.open(py, 'wb'); nf:write('new'); nf:close()
                return 0
            end
            local copy = {}
            for i, a in ipairs(argv) do copy[i] = a end
            cmds[#cmds + 1] = copy
            return 0
        end
        local ok = R.setup(nil)
        return J.encode({ ok = ok, cmds = cmds })
    """.replace("__SOURCE__", json.dumps(str(source)))))
    assert data["ok"] is True
    pip_cmds = [cmd for cmd in data["cmds"] if "pip" in cmd and "install" in cmd]
    assert len(pip_cmds) == 1
    install = pip_cmds[0]
    assert "--no-deps" not in install and "--require-hashes" not in install
    assert "-e" in install and str(source) in install


def test_runtime_passes_gpu_preference_to_bridge_scripts(tmp_path):
    if os.name == "nt":
        pytest.skip("the generated shell script is inspected directly")
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local LrTasks = import 'LrTasks'
        local P = import('LrPrefs').prefsForPlugin()
        local seen = {}
        local original = LrTasks.execute
        LrTasks.execute = function(cmd)
            local path = cmd:match("/bin/sh '(.*)'")
            if path then seen[#seen + 1] = R.readFile(path) end
            return 0
        end
        local defaultOn = R.gpuAccelerationEnabled()
        P.gpuAcceleration = true
        R.runArgv({ R.pythonPath(), R.bridgeScript(), 'doctor' }, R.join(R.dataDir(), 'on.log'))
        P.gpuAcceleration = false
        R.runArgv({ R.pythonPath(), R.bridgeScript(), 'doctor' }, R.join(R.dataDir(), 'off.log'))
        LrTasks.execute = original
        return J.encode({ defaultOn = defaultOn, seen = seen })
    """))
    assert data["defaultOn"] is True
    assert len(data["seen"]) == 2
    assert "export SPEKTRAFILM_LR_GPU=1" in data["seen"][0]
    assert "export SPEKTRAFILM_LR_GPU=0" in data["seen"][1]


def test_setup_installs_the_locked_gpu_extra_when_supported(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local FU = import 'LrFileUtils'
        local PU = import 'LrPathUtils'
        local target = R.venvDir()
        FU.createAllDirectories(PU.parent(R.venvPython()))
        local f = io.open(R.venvPython(), 'wb'); f:write('old'); f:close()
        R.findUv = function() return 'uv' end
        local probes = 0
        R.callBridge = function(args)
            if args[1] == 'doctor' and args[2] ~= '--full' then probes = probes + 1 end
            return { spektrafilm = '0.3.4', python = '3.13.18', gpu_supported = true }
        end
        local cmds = {}
        R.runArgv = function(argv)
            local isVenv = false
            for _, a in ipairs(argv) do if a == 'venv' then isVenv = true end end
            if isVenv then
                local stage = argv[#argv]
                local py = R.venvPython(stage)
                FU.createAllDirectories(PU.parent(py))
                local nf = io.open(py, 'wb'); nf:write('new'); nf:close()
                return 0
            end
            local copy = {}
            for i, a in ipairs(argv) do copy[i] = a end
            cmds[#cmds + 1] = copy
            return 0
        end
        local ok = R.setup(nil)
        return J.encode({ ok = ok, cmds = cmds, gpuLock = R.gpuLockPath(), probes = probes })
    """))
    assert data["ok"] is True
    pip_cmds = [cmd for cmd in data["cmds"] if "pip" in cmd and "install" in cmd]
    assert len(pip_cmds) == 3
    gpu = pip_cmds[2]
    assert data["gpuLock"] in gpu
    assert "--require-hashes" in gpu and "--no-deps" in gpu
    assert data["probes"] == 1


def test_setup_installs_the_locked_cuda_extra_for_nvidia_windows(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local FU = import 'LrFileUtils'
        local PU = import 'LrPathUtils'
        local target = R.venvDir()
        FU.createAllDirectories(PU.parent(R.venvPython()))
        local f = io.open(R.venvPython(), 'wb'); f:write('old'); f:close()
        R.findUv = function() return 'uv' end
        R.callBridge = function()
            return { spektrafilm = '0.3.4', python = '3.13.18',
                gpu_supported = true, gpu_extra = 'cuda12' }
        end
        local cmds = {}
        R.runArgv = function(argv)
            local isVenv = false
            for _, a in ipairs(argv) do if a == 'venv' then isVenv = true end end
            if isVenv then
                local stage = argv[#argv]
                local py = R.venvPython(stage)
                FU.createAllDirectories(PU.parent(py))
                local nf = io.open(py, 'wb'); nf:write('new'); nf:close()
                return 0
            end
            local copy = {}
            for i, a in ipairs(argv) do copy[i] = a end
            cmds[#cmds + 1] = copy
            return 0
        end
        local ok = R.setup(nil)
        return J.encode({ ok = ok, cmds = cmds, cudaLock = R.cudaLockPath(),
            mlxLock = R.gpuLockPath() })
    """))
    assert data["ok"] is True
    pip_cmds = [cmd for cmd in data["cmds"] if "pip" in cmd and "install" in cmd]
    assert len(pip_cmds) == 3
    gpu = pip_cmds[2]
    assert data["cudaLock"] in gpu and data["mlxLock"] not in gpu
    assert "--require-hashes" in gpu and "--no-deps" in gpu


def test_setup_keeps_the_cpu_runtime_when_the_optional_gpu_extra_fails(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local R = require 'Runtime'
        local FU = import 'LrFileUtils'
        local PU = import 'LrPathUtils'
        local target = R.venvDir()
        FU.createAllDirectories(PU.parent(R.venvPython()))
        local f = io.open(R.venvPython(), 'wb'); f:write('old'); f:close()
        R.findUv = function() return 'uv' end
        R.callBridge = function()
            return { spektrafilm = '0.3.4', python = '3.13.18', gpu_supported = true }
        end
        R.runArgv = function(argv)
            local isVenv = false
            for _, a in ipairs(argv) do if a == 'venv' then isVenv = true end end
            if isVenv then
                local stage = argv[#argv]
                local py = R.venvPython(stage)
                FU.createAllDirectories(PU.parent(py))
                local nf = io.open(py, 'wb'); nf:write('new'); nf:close()
                return 0
            end
            for _, a in ipairs(argv) do
                if a == 'pip' and argv[#argv] == R.gpuLockPath() then return 1 end
            end
            return 0
        end
        local ok, msg = R.setup(nil)
        return J.encode({ ok = ok, msg = msg })
    """))
    assert data["ok"] is True
    assert "GPU acceleration could not be installed" in data["msg"]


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
            return { spektrafilm = '0.3.4', python = '3.13.18',
                spektrafilm_path = target .. '.new/lib/python3.13/site-packages/spektrafilm' }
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

        local ok, msg = R.setup(nil)
        local afterOk = {
            ok = ok,
            msg = msg,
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
    expected_loaded = tmp_path / "std dir" / "appData" / "spektrafilm-lr" / "venv" / \
        "lib" / "python3.13" / "site-packages" / "spektrafilm"
    assert str(expected_loaded) in ok["msg"]
    assert "venv.new" not in ok["msg"]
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
            engine = { version = '0.4.0', commit = '9999999999999', source = 'file:///local',
                       compute = { backend = 'mlx', requested = true, available = true } },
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
    assert data["fallbackEngine"] == "5d14af4e3b16b1fe282126943f03ac1d74d81c19"
    assert data["fallbackInfo"] in ({}, [])
    raw = json.loads((tmp_path / "IMG_0001_sf_kodak_gold_200.sfrecipe.json").read_text(encoding="utf-8"))
    assert raw["engine"] == "9999999999999"
    assert raw["engine_info"] == {
        "version": "0.4.0", "commit": "9999999999999", "source": "file:///local",
        "compute": {"backend": "mlx", "requested": True, "available": True},
    }
    assert raw["bridge"] == "0.2.1"
    assert raw["plugin"] == "0.5.0"
    assert sorted(p.name for p in tmp_path.glob("IMG_0001_sf_kodak_gold_200.sfrecipe.json*")) == [
        "IMG_0001_sf_kodak_gold_200.sfrecipe.json"]


def test_generate_samples_dialog_lists_films_and_returns_selection(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local function noop() end
        LrView = import 'LrView'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        local function node(kind, args) return { kind = kind, args = args or {} } end
        local f = {}
        for _, kind in ipairs({ 'row', 'column', 'static_text', 'push_button', 'checkbox', 'separator',
                'spacer', 'popup_menu', 'picture' }) do
            f[kind] = function(self, args) return node(kind, args) end
        end
        f.control_spacing = function() return 6 end
        f.label_spacing = function() return 4 end
        LrView.osFactory = function() return f end
        LrBinding = import 'LrBinding'
        LrBinding.makePropertyTable = function() return { addObserver = noop } end
        LrFunctionContext = import 'LrFunctionContext'
        LrFunctionContext.callWithContext = function(name, fn) return fn({ addCleanupHandler = noop }) end
        LrDialogs = import 'LrDialogs'
        LrDialogs.message = noop
        local Runtime = require 'Runtime'
        Runtime.profiles = function()
            return { films = {
                { id = 'kodak_portra_400', name = 'Kodak Portra 400', type = 'negative',
                  support = 'film', stage = 'filming' },
                { id = 'fujifilm_velvia_100', name = 'Fujifilm Velvia 100', type = 'positive',
                  support = 'film', stage = 'filming' },
                { id = 'kodak_vision3_500t', name = 'Kodak Vision3 500T', type = 'negative',
                  support = 'film', stage = 'filming' },
            } }
        end
        local D = require 'Dialogs'
        local items = D.sampleFilmItems(Runtime.profiles())
        local probes = {}
        LrDialogs.presentModalDialog = function(args)
            local function find(n, kind, title)
                if type(n) ~= 'table' then return nil end
                local a = n.args or {}
                if n.kind == kind and a.title == title then return a end
                for _, child in ipairs(a) do
                    local hit = find(child, kind, title)
                    if hit then return hit end
                end
            end
            local function walk(n)
                if type(n) ~= 'table' then return end
                local a = n.args or {}
                if n.kind == 'checkbox' then probes[#probes + 1] = { title = a.title, key = a.value and a.value.key } end
                for _, child in ipairs(a) do walk(child) end
            end
            walk(args.contents)
            local props = D._props
            local clear = find(args.contents, 'push_button', 'Clear')
            if clear and clear.action then clear.action() end
            props['sfm_kodak_portra_400'] = true
            return 'ok'
        end
        local settings = D.samples({ name = 'IMG_0001.CR3', count = 1 })
        return J.encode({ items = items, checkboxes = probes, settings = settings })
    """))
    assert [i["id"] for i in data["items"]] == [
        "kodak_portra_400", "fujifilm_velvia_100", "kodak_vision3_500t"]
    assert "[slide]" in data["items"][1]["title"]
    assert "[slide]" not in data["items"][0]["title"]
    checkboxes = {c["key"]: c["title"] for c in data["checkboxes"]}
    assert checkboxes["sfm_kodak_portra_400"] == "Kodak Portra 400"
    assert "sfm_fujifilm_velvia_100" in checkboxes
    # Clear then re-tick one film: only that film is returned, plus the original reference.
    assert data["settings"] == {"films": ["kodak_portra_400"], "includeOriginal": True, "size": 600}


def test_selecting_film_selects_its_recommended_paper(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        LrView = import 'LrView'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        LrView.osFactory = function() return {} end
        local D = require 'Dialogs'
        local films = {
            { id = 'portra', target_print = 'endura' },
            { id = 'vision', target_print = '2383' },
            { id = 'slide' },
        }
        local function props(initial)
            local p = { observers = {} }
            for k, v in pairs(initial) do p[k] = v end
            p.addObserver = function(self, key, fn) self.observers[key] = fn end
            p.set = function(self, key, value)
                self[key] = value
                if self.observers[key] then self.observers[key](self, key, value) end
            end
            return p
        end

        local render = props({ film = 'portra', print = '' })
        D.followFilmPaper(render, films)
        local openedAuto = render.print
        render:set('film', 'vision')
        local changedFilm = render.print
        render:set('film', 'slide')
        local slide = render.print
        render:set('film', 'portra')
        local backToNegative = render.print
        render:set('print', 'manual')
        render:set('film', 'vision')
        local filmChangeAfterManual = render.print

        local saved = props({ film = 'vision', print = 'manual' })
        D.followFilmPaper(saved, films)
        local explicitOnOpen = saved.print
        local bulk = props({ film = 'portra', print = '' })
        local sync = D.followFilmPaper(bulk, films)
        sync.pause()
        bulk:set('film', 'vision')
        bulk:set('print', 'manual')
        sync.resume()
        sync.afterBulkChange()
        local bulkManual = bulk.print
        local bulkAuto = props({ film = 'portra', print = '' })
        local sync2 = D.followFilmPaper(bulkAuto, films)
        sync2.pause()
        bulkAuto:set('film', 'vision')
        bulkAuto:set('print', '')
        sync2.resume()
        sync2.afterBulkChange()
        local bulkAutoPaper = bulkAuto.print

        local profile = props({ film = 'portra', print = '', allFilms = false })
        D.followFilmPaper(profile, films, 'allFilms')
        local profileOpen = profile.print
        profile:set('allFilms', true)
        local allFilmsAuto = profile.print
        profile:set('film', 'vision')
        local allFilmsFilmChange = profile.print
        profile:set('allFilms', false)
        local singleAgain = profile.print

        return J.encode({
            recommended = D.recommendedPrint(films, 'portra') or J.null,
            slideRecommended = D.recommendedPrint(films, 'slide') or J.null,
            unknownRecommended = D.recommendedPrint(films, 'unknown') or J.null,
            openedAuto = openedAuto, changedFilm = changedFilm, slide = slide,
            backToNegative = backToNegative, filmChangeAfterManual = filmChangeAfterManual,
            explicitOnOpen = explicitOnOpen, bulkManual = bulkManual, bulkAutoPaper = bulkAutoPaper,
            profileOpen = profileOpen, allFilmsAuto = allFilmsAuto,
            allFilmsFilmChange = allFilmsFilmChange, singleAgain = singleAgain,
        })
    """))
    assert data == {
        "recommended": "endura",
        "slideRecommended": None,
        "unknownRecommended": None,
        "openedAuto": "endura",
        "changedFilm": "2383",
        "slide": "",
        "backToNegative": "endura",
        "filmChangeAfterManual": "2383",
        "explicitOnOpen": "manual",
        "bulkManual": "manual",
        "bulkAutoPaper": "2383",
        "profileOpen": "endura",
        "allFilmsAuto": "",
        "allFilmsFilmChange": "",
        "singleAgain": "2383",
    }


def test_sample_task_output_paths_and_small_export_settings(tmp_path):
    lua, _ = make_runtime(tmp_path)
    photos = tmp_path / "photos"
    photos.mkdir()
    original = photos / "IMG_0001.CR3"
    lua.execute("""
        LrView = import 'LrView'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        function sfSamplePath(p) return require('SampleTask').outputPath(p, {}) end
        function sfSampleExport(dir, size)
            local J = require 'JSON'
            return J.encode(require('SampleTask').exportSettings(dir, size))
        end
    """)
    path = lua.globals().sfSamplePath(str(original))
    assert Path(path) == photos / "IMG_0001_samples.jpg"
    (photos / "IMG_0001_samples.jpg").write_text("x")
    path2 = lua.globals().sfSamplePath(str(original))
    assert Path(path2) == photos / "IMG_0001_samples-1.jpg"
    (photos / "IMG_0001_samples-1.jpg").write_text("x")
    assert Path(lua.globals().sfSamplePath(str(original))) == photos / "IMG_0001_samples-2.jpg"

    settings = json.loads(lua.globals().sfSampleExport(str(tmp_path / "work"), 600))
    assert settings["LR_export_destinationPathPrefix"] == str(tmp_path / "work")
    assert settings["LR_format"] == "TIFF" and settings["LR_export_colorSpace"] == "ProPhotoRGB"
    assert settings["LR_size_doConstrain"] is True
    assert settings["LR_size_maxWidth"] == 600 and settings["LR_size_maxHeight"] == 600
    assert settings["LR_size_doNotEnlarge"] is True
    assert settings["LR_renamingTokensOn"] is False and settings["LR_useWatermark"] is False


def test_plugin_info_lists_generate_samples_in_both_menus(tmp_path):
    lua, _ = make_runtime(tmp_path)
    info = json.loads(lua.execute("""
        local J = require 'JSON'
        local plugin = loadfile(__INFO__)()
        local function has(items)
            for _, item in ipairs(items or {}) do
                if item.title == 'spektrafilm: Generate samples...' and item.file == 'MenuSamples.lua' then
                    return true
                end
            end
            return false
        end
        return J.encode({ library = has(plugin.LrLibraryMenuItems), export = has(plugin.LrExportMenuItems) })
    """.replace("__INFO__", json.dumps(str(PLUGIN / "Info.lua")))))
    assert info == {"library": True, "export": True}
    assert (PLUGIN / "MenuSamples.lua").read_text(encoding="utf-8").strip() == "require('SampleTask').run()"


def test_sample_sheet_dialog_strings_are_english(tmp_path):
    lua, _ = make_runtime(tmp_path)
    title = lua.eval("function() return require('I18n').t('samples.title') end")()
    assert "Generate samples" in title


def test_sample_task_end_to_end_with_real_bridge(tmp_path):
    """Mock the Lightroom shell (catalog, export session, dialogs) and run the real bridge."""
    import numpy as np

    from spektrafilm.utils.io import save_image_oiio

    lua, prefs = make_runtime(tmp_path)
    prefs.pythonPath = sys.executable
    prefs.welcomeShown = 2
    photos = tmp_path / "photos"
    photos.mkdir()
    original = photos / "IMG_0001.CR3"
    original.write_bytes(b"not read: the fake export supplies the render")
    y, x = np.mgrid[0:60, 0:90].astype(float)
    prepared = tmp_path / "prepared.tif"
    save_image_oiio(str(prepared), np.dstack([0.15 + 0.5 * x / 90, 0.1 + 0.4 * y / 60,
                                               np.full((60, 90), 0.3)]),
                    16, color_space="ProPhoto RGB", cctf_encoding=True)

    script = """
        local J = require 'JSON'
        local baseImport = import
        LrView = baseImport 'LrView'
        LrView.bind = function(x) return { key = x } end
        LrView.share = function() return {} end
        local dialogLog = {}
        local function progress()
            return { setCaption = function() end, setPortionComplete = function() end,
                     done = function() end, isCanceled = function() return false end }
        end
        local function fakeDialogs()
            return {
                message = function(title, body, style) dialogLog[#dialogLog + 1] = { kind = 'message',
                    title = title, body = body, style = style } end,
                confirm = function(title, body, ok, cancel) dialogLog[#dialogLog + 1] = { kind = 'confirm',
                    title = title, body = body } return 'cancel' end,
                attachErrorDialogToFunctionContext = function() end,
                showBezel = function() end,
            }
        end
        local dialogs = fakeDialogs()
        local function copyFile(src, dst)
            local i = assert(io.open(src, 'rb')); local data = i:read('*a'); i:close()
            local o = assert(io.open(dst, 'wb')); o:write(data); o:close()
        end
        local exportSession = setmetatable({}, { __call = function(_, spec)
            local dir = spec.exportSettings.LR_export_destinationPathPrefix
            local dst = dir .. '/IMG_0001.tif'
            copyFile(__PREPARED__, dst)
            return { renditions = function()
                local done = false
                return function()
                    if done then return nil end
                    done = true
                    return 1, { photo = spec.photosToExport[1],
                                waitForRender = function() return true, dst end }
                end
            end }
        end })
        local photo = {}
        function photo:getRawMetadata(key)
            if key == 'fileFormat' then return 'TIFF' end
            if key == 'path' then return __ORIGINAL__ end
            return nil
        end
        local catalog = { getTargetPhotos = function() return { photo } end }
        local overrides = {
            LrDialogs = dialogs,
            LrFunctionContext = { callWithContext = function(name, fn) return fn({ addCleanupHandler = function() end }) end },
            LrExportSession = exportSession,
            LrApplication = { activeCatalog = function() return catalog end },
            LrProgressScope = setmetatable({}, { __call = function() return progress() end }),
        }
        import = function(name)
            if overrides[name] ~= nil then return overrides[name] end
            return baseImport(name)
        end
        require('Dialogs').samples = function()
            return { films = { 'kodak_portra_400' }, includeOriginal = true, size = 160 }
        end
        require('SampleTask').run()
        return J.encode({ log = dialogLog, output = __OUTPUT__ })
    """.replace("__PREPARED__", json.dumps(str(prepared))) \
       .replace("__ORIGINAL__", json.dumps(str(original))) \
       .replace("__OUTPUT__", json.dumps(str(photos / "IMG_0001_samples.jpg")))
    data = json.loads(lua.execute(script))
    assert Path(data["output"]).is_file()
    assert any(entry["kind"] == "confirm" and entry["title"] == "Sample sheet ready"
               for entry in data["log"]), data["log"]
    assert not any(entry["kind"] == "message" for entry in data["log"]), data["log"]


# ---------------------------------------------------------------- profile packs

def test_profile_pack_is_enabled_by_default_and_forwarded_to_the_bridge(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    prefs.pythonPath = sys.executable

    def counts():
        return json.loads(lua.execute("""
            local R = require 'Runtime'
            local J = require 'JSON'
            local d = R.profiles()
            return J.encode({ films = #d.films, prints = #d.prints })
        """))

    # With no saved preference the pack is enabled and its profiles are listed.
    assert counts() == {"films": 38, "prints": 11}
    assert lua.execute("local R = require 'Runtime'; return R.enabledProfilePacks()") == "flx-bw"

    # An explicit opt-out disables it and the cached list refreshes.
    prefs.bwProfilePack = False
    assert lua.execute("local R = require 'Runtime'; return R.enabledProfilePacks()") == ""
    lua.execute("require('Runtime').clearProfileCache()")
    assert counts() == {"films": 20, "prints": 8}

    # Explicitly enabling again restores the pack.
    prefs.bwProfilePack = True
    assert lua.execute("local R = require 'Runtime'; return R.enabledProfilePacks()") == "flx-bw"
    lua.execute("require('Runtime').clearProfileCache()")
    assert counts() == {"films": 38, "prints": 11}


def test_plugin_info_enables_profile_pack_by_default_and_persists_the_choice(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local P = require 'PluginInfoProvider'
        local R = require 'Runtime'
        R.callBridge = function() return { spektrafilm = '9.8.7', spektrafilm_path = '/tmp/sf' } end
        local cleared = 0
        local clearCache = R.clearProfileCache
        R.clearProfileCache = function()
            cleared = cleared + 1
            clearCache()
        end
        local first = {}
        P.startDialog(first)
        local initial = first.bwProfilePack
        first.bwProfilePack = false
        P.endDialog(first)
        local savedOff = import('LrPrefs').prefsForPlugin().bwProfilePack
        local second = {}
        P.startDialog(second)
        local reopened = second.bwProfilePack
        second.bwProfilePack = true
        P.endDialog(second)
        local savedOn = import('LrPrefs').prefsForPlugin().bwProfilePack
        local third = {}
        P.startDialog(third)
        return J.encode({ initial = initial, savedOff = savedOff, reopened = reopened,
            savedOn = savedOn, third = third.bwProfilePack, cleared = cleared })
    """))
    assert data == {
        "initial": True,
        "savedOff": False,
        "reopened": False,
        "savedOn": True,
        "third": True,
        "cleared": 2,
    }
    assert prefs.bwProfilePack is True


def test_bw_profiles_are_tagged_in_the_film_lists(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local D = require 'Dialogs'
        local items = D.sampleFilmItems({ films = {
            { id = 'ilford_hp5_plus', name = 'Ilford HP5 Plus', type = 'negative',
              support = 'film', stage = 'filming', channel_model = 'bw' },
            { id = 'kodak_2302', name = 'Kodak 2302', type = 'negative',
              support = 'film', stage = 'printing', channel_model = 'bw' },
            { id = 'kodak_portra_400', name = 'Kodak Portra 400', type = 'negative',
              support = 'film', stage = 'filming', channel_model = 'color' },
        } })
        return J.encode(items)
    """))
    assert data[0]["title"] == "Ilford HP5 Plus  [B&W]"
    assert data[1]["title"] == "Kodak 2302  [print film] [B&W]"
    assert data[2]["title"] == "Kodak Portra 400"


def _plugin_info_ui(tmp_path, *, ready=True):
    """Build the Plug-in Manager view with a real section tree and a fake LrView."""
    lua, _ = make_runtime(tmp_path)
    return json.loads(lua.execute("""
        local J = require 'JSON'
        LrView = import 'LrView'
        LrView.bind = function(x) return x end
        LrView.share = function() return {} end
        local R = require 'Runtime'
        R.callBridge = function()
            return { spektrafilm = '9.8.7', spektrafilm_path = '/tmp/sf' }
        end
        R.isReady = function() return __READY__ end
        local P = require 'PluginInfoProvider'
        local f = setmetatable({}, { __index = function(_, key)
            return function(self, args)
                if key == 'control_spacing' then return 4 end
                return { kind = key, args = args or {} }
            end
        end })
        local props = { addObserver = function() end }
        P.startDialog(props)
        local sections = P.sectionsForTopOfDialog(f, props)
        local out = {
            sections = {}, buttons = {}, fields = {}, checkboxes = {},
            statics = {}, pictures = {}, popups = {}, groupBoxes = 0,
        }
        local function walk(node)
            if type(node) ~= 'table' then return end
            local kind = node.kind
            if kind == 'push_button' then
                local title = node.args.title
                if type(title) == 'table' and title.key then
                    title = props[title.key] or title.key
                end
                out.buttons[#out.buttons + 1] = title
            elseif kind == 'checkbox' then
                local value = node.args.value
                out.checkboxes[#out.checkboxes + 1] = {
                    title = node.args.title,
                    bound = type(value) == 'table' and value.key == 'bwProfilePack' or false,
                    bindToProps = type(value) == 'table' and value.bind_to_object == props or false,
                    boundKey = type(value) == 'table' and (value.key or J.null) or J.null,
                }
            elseif kind == 'edit_field' then
                out.fields[#out.fields + 1] = {
                    fill = node.args.fill_horizontal == 1,
                    chars = node.args.width_in_chars or 0,
                }
            elseif kind == 'popup_menu' then
                local value = node.args.value
                local items = {}
                for _, item in ipairs(node.args.items or {}) do
                    items[#items + 1] = { title = item.title, value = item.value }
                end
                out.popups[#out.popups + 1] = {
                    boundKey = type(value) == 'table' and value.key or J.null,
                    bindToProps = type(value) == 'table' and value.bind_to_object == props or false,
                    items = items,
                }
            elseif kind == 'static_text' then
                local title = node.args.title
                local transformed = J.null
                if type(title) == 'table' and title.transform then
                    local ok, result = pcall(title.transform, '/a/very/long/path')
                    if ok and type(result) == 'string' then transformed = result end
                end
                local entry = {
                    text = type(title) == 'string' and title or J.null,
                    boundKey = type(title) == 'table' and (title.key or J.null) or J.null,
                    boundValue = type(title) == 'table' and title.bind_to_object == props
                        and (props[title.key or ''] or J.null) or J.null,
                    boundTransform = type(title) == 'table' and title.transform ~= nil or false,
                    transformed = transformed,
                    font = node.args.font or J.null,
                    fill = node.args.fill_horizontal == 1,
                    chars = node.args.width_in_chars or 0,
                    lines = node.args.height_in_lines or 0,
                }
                out.statics[#out.statics + 1] = entry
            elseif kind == 'picture' then
                out.pictures[#out.pictures + 1] = {
                    width = node.args.width or 0, height = node.args.height or 0,
                }
            elseif kind == 'group_box' then
                out.groupBoxes = out.groupBoxes + 1
            end
            for _, child in ipairs(node.args or {}) do walk(child) end
            for key, child in pairs(node) do
                if key ~= 'args' and type(child) == 'table' then walk(child) end
            end
        end
        for i, section in ipairs(sections) do
            local synopsis = section.synopsis
            if type(synopsis) == 'table' and synopsis.key then
                synopsis = props[synopsis.key] or synopsis.key
            end
            out.sections[i] = { title = section.title, synopsis = synopsis }
            walk(section)
        end
        return J.encode(out)
    """.replace("__READY__", "true" if ready else "false")))


def test_plugin_info_uses_native_sections_with_a_compact_header(tmp_path):
    data = _plugin_info_ui(tmp_path)
    assert data["sections"] == [
        {"title": "spektrafilm", "synopsis": "Version 0.5.0"},
        {"title": "Profile Packs", "synopsis": "18 profiles"},
        {"title": "Spektrafilm Engine", "synopsis": "Ready"},
        {"title": "GPU Acceleration", "synopsis": "Apple MLX · NVIDIA CUDA"},
        {"title": "Advanced Configuration", "synopsis": "Optional overrides"},
        {"title": "Plugin Information", "synopsis": "Version 0.5.0"},
    ]
    assert data["groupBoxes"] == 0
    assert data["pictures"] == [{"width": 120, "height": 49}]
    assert sorted(data["buttons"]) == sorted([
        "Help", "?", "Show in Finder", "Repair film engine",
        "Browse spektrafilm folder...", "Use tested version",
        "Show in Finder", "Show in Finder", "Show welcome window", "Open logs",
    ])
    assert data["checkboxes"] == [
        {"title": "Enable this profile pack", "bound": True, "bindToProps": True,
         "boundKey": "bwProfilePack"},
        {"title": "Use the GPU when available (Apple MLX / NVIDIA CUDA)", "bound": False, "bindToProps": True,
         "boundKey": "gpuAcceleration"},
    ]
    welcome = next(p for p in data["popups"] if p["boundKey"] == "welcomeMode")
    assert welcome["bindToProps"]
    assert [item["value"] for item in welcome["items"]] == ["on", "always", "off"]
    assert [item["title"] for item in welcome["items"]] == [
        "On (first run and after updates)", "Always on", "Off",
    ]
    assert len(data["fields"]) == 3

    statics = data["statics"]
    assert any(s["text"] == "spektrafilm for Lightroom v0.5.0"
               and s["font"] == "<system/bold>" for s in statics)
    assert any(s["text"] == "Film simulation for Adobe Lightroom Classic" for s in statics)
    assert any(s["boundKey"] == "bwProfilePack" and s["boundTransform"] for s in statics)
    assert any(s["boundKey"] == "spektrafilmInstalledText" for s in statics)
    assert any(s["boundKey"] == "engineStatusText" and s["boundValue"] == "Ready" for s in statics)
    zwsp = "\u200b"
    assert any(s["text"] and s["text"].replace(zwsp, "") == str(PLUGIN) for s in statics)
    transformed = [s["transformed"] for s in statics if s["transformed"] is not None]
    visible = [t.replace(zwsp, "") for t in transformed]
    assert any(t.startswith("spektrafilm loaded from: /a/very/long/path") for t in visible)
    assert any(t.startswith("Selected source:") and "/a/very/long/path" in t for t in visible)


def test_plugin_info_long_text_and_fields_stay_within_the_panel(tmp_path):
    data = _plugin_info_ui(tmp_path)

    long_text = [s for s in data["statics"] if s["text"] and len(s["text"]) >= 28]
    assert long_text, "expected responsive descriptions"
    for text in long_text:
        assert text["fill"], text
        assert 0 < text["chars"] <= 44, text
        assert text["lines"] == -1, text

    small_text = [s for s in data["statics"]
                  if s["font"] == "<system/small>" and s["chars"]]
    assert len(small_text) >= 6
    for text in small_text:
        assert text["fill"] and text["lines"] == -1, text

    assert all(field["fill"] and 0 < field["chars"] <= 40 for field in data["fields"])


def test_plugin_info_engine_action_offers_setup_or_repair_by_runtime_state(tmp_path):
    ready = _plugin_info_ui(tmp_path, ready=True)
    missing = _plugin_info_ui(tmp_path, ready=False)

    assert "Repair film engine" in ready["buttons"]
    assert "Setup film engine" not in ready["buttons"]
    assert "Setup film engine" in missing["buttons"]
    assert "Repair film engine" not in missing["buttons"]

    def status(ui):
        return next(s["boundValue"] for s in ui["statics"] if s["boundKey"] == "engineStatusText")

    def engine_synopsis(ui):
        return next(s["synopsis"] for s in ui["sections"] if s["title"] == "Spektrafilm Engine")

    assert status(ready) == "Ready"
    assert status(missing) == "Setup required"
    assert engine_synopsis(ready) == "Ready"
    assert engine_synopsis(missing) == "Setup required"

    for ui in (ready, missing):
        assert any(s["boundKey"] == "setupStatusText" and s["chars"] == 44 and s["lines"] == -1
                   for s in ui["statics"])
        assert any(s["boundKey"] == "setupProgressText" and s["font"] == "<system/small>"
                   for s in ui["statics"])


def test_plugin_info_setup_reports_progress_in_the_panel(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local baseImport = import
        local events, scopeCalls, dialogs = {}, {}, {}
        local ready = false
        local setupCalls = 0
        local props

        local LrView = baseImport 'LrView'
        LrView.bind = function(x) return x end
        baseImport('LrTasks').pcall = pcall
        local function progressScope()
            local s = {}
            function s:setCaption(text)
                scopeCalls[#scopeCalls + 1] = { kind = 'caption', text = text }
            end
            function s:setPortionComplete(done, total)
                scopeCalls[#scopeCalls + 1] = { kind = 'portion', done = done, total = total }
            end
            function s:done()
                scopeCalls[#scopeCalls + 1] = { kind = 'done' }
            end
            return s
        end
        local overrides = {
            LrProgressScope = setmetatable({}, { __call = function() return progressScope() end }),
            LrFunctionContext = { callWithContext = function(name, fn)
                return fn({ addCleanupHandler = function() end })
            end },
            LrDialogs = {
                message = function(title, body, style)
                    dialogs[#dialogs + 1] = { title = title, body = body, style = style }
                end,
                confirm = function() return 'cancel' end,
            },
        }
        import = function(name)
            if overrides[name] ~= nil then return overrides[name] end
            return baseImport(name)
        end
        local R = require 'Runtime'
        R.isReady = function() return ready end
        R.callBridge = function()
            return { spektrafilm = '9.8.7', spektrafilm_path = '/tmp/sf' }
        end
        R.setup = function(progress)
            setupCalls = setupCalls + 1
            progress:setCaption('Installing spektrafilm...')
            events[#events + 1] = { caption = props.setupStatusText,
                bar = props.setupProgressText, running = props.setupRunning }
            progress:setPortionComplete(0.5, 1)
            events[#events + 1] = { caption = props.setupStatusText,
                bar = props.setupProgressText, running = props.setupRunning }
            ready = true
            return true, 'installed'
        end
        local P = require 'PluginInfoProvider'
        props = { addObserver = function() end }
        P.startDialog(props)
        local f = setmetatable({}, { __index = function(_, key)
            return function(_, args)
                if key == 'control_spacing' then return 4 end
                return { kind = key, args = args or {} }
            end
        end })
        local sections = P.sectionsForTopOfDialog(f, props)
        local action, enabledWhileRunning
        local function walk(node)
            if type(node) ~= 'table' then return end
            if node.kind == 'push_button' and type(node.args.title) == 'table'
                and node.args.title.key == 'setupActionLabel' then
                action = node.args.action
                local enabled = node.args.enabled
                if type(enabled) == 'table' and enabled.transform then
                    enabledWhileRunning = enabled.transform(true)
                end
            end
            for _, child in ipairs(node.args or {}) do walk(child) end
            for key, child in pairs(node) do
                if key ~= 'args' and type(child) == 'table' then walk(child) end
            end
        end
        for _, section in ipairs(sections) do walk(section) end
        local engineSynopsis
        for _, section in ipairs(sections) do
            if section.title == 'Spektrafilm Engine' then engineSynopsis = section end
        end
        local function readSynopsis()
            local synopsis = engineSynopsis.synopsis
            if type(synopsis) == 'table' and synopsis.key then return props[synopsis.key] end
            return synopsis
        end
        local before = props.setupActionLabel
        local synopsisBefore = readSynopsis()
        action()
        local synopsisAfter = readSynopsis()
        return J.encode({
            before = before, after = props.setupActionLabel, setupCalls = setupCalls,
            synopsisBefore = synopsisBefore, synopsisAfter = synopsisAfter,
            installed = props.spektrafilmInstalledText,
            events = events, scopeCalls = scopeCalls, dialogs = dialogs,
            running = props.setupRunning, status = props.setupStatusText,
            progress = props.setupProgressText,
            enabledWhileRunning = enabledWhileRunning,
            actionFound = action ~= nil,
        })
    """))
    assert data["actionFound"] is True
    assert data["before"] == "Setup film engine"
    assert data["after"] == "Repair film engine"
    assert data["synopsisBefore"] == "Setup required"
    assert data["synopsisAfter"] == "Ready"
    assert data["installed"] == "In use: spektrafilm 9.8.7"
    assert data["setupCalls"] == 1
    assert data["enabledWhileRunning"] is False
    assert data["events"] == [
        {"caption": "Installing spektrafilm...", "bar": "[" + "░" * 24 + "] 0%", "running": True},
        {"caption": "Installing spektrafilm...", "bar": "[" + "█" * 12 + "░" * 12 + "] 50%",
         "running": True},
    ]
    assert data["scopeCalls"] == [
        {"kind": "caption", "text": "Installing spektrafilm..."},
        {"kind": "portion", "done": 0.5, "total": 1},
        {"kind": "done"},
    ]
    assert data["dialogs"] == [
        {"title": "spektrafilm is ready", "body": "installed", "style": "info"},
    ]
    assert data["running"] is False
    assert data["status"] == ""
    assert data["progress"] == ""


# ---------------------------------------------------------------- welcome window

def test_welcome_mode_defaults_and_normalizes_the_stored_value(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local W = require 'Welcome'
        local prefs = import('LrPrefs').prefsForPlugin()
        local out = { initial = W.mode(), defaultValue = W.DEFAULT_MODE }
        out.saved = W.setMode('always')
        out.always = W.mode()
        out.stored = prefs.welcomeMode
        W.setMode('nonsense')
        out.fallback = W.mode()
        return J.encode(out)
    """))
    assert data == {
        "initial": "on", "defaultValue": "on", "saved": "always",
        "always": "always", "stored": "always", "fallback": "on",
    }


def test_welcome_automatic_modes_and_manual_open(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local W = require 'Welcome'
        local prefs = import('LrPrefs').prefsForPlugin()
        local showCalls, setupCalls = 0, 0
        local nextResult = 'ok'
        W.show = function() showCalls = showCalls + 1 return nextResult end
        W.runSetup = function() setupCalls = setupCalls + 1 end

        prefs.welcomeShown = W.VERSION
        prefs.welcomeMode = 'on'
        local seenOn = W.maybeShow()

        prefs.welcomeShown = 0
        local unseenOn = W.maybeShow()

        prefs.welcomeMode = 'always'
        prefs.welcomeShown = W.VERSION
        local alwaysOn = W.maybeShow()

        nextResult = 'setup'
        local setupOn = W.maybeShow()

        prefs.welcomeMode = 'off'
        local off = W.maybeShow()

        nextResult = 'setup'
        W.open()

        return J.encode({ seenOn = seenOn, unseenOn = unseenOn, alwaysOn = alwaysOn,
            setupOn = setupOn, off = off, showCalls = showCalls, setupCalls = setupCalls,
            mode = prefs.welcomeMode })
    """))
    assert data == {
        "seenOn": True, "unseenOn": True, "alwaysOn": True, "setupOn": False, "off": True,
        "showCalls": 4, "setupCalls": 2, "mode": "off",
    }


def _welcome_ui(tmp_path, *, ready=False, mode="on"):
    """Build the welcome view with a fake LrView and trigger its controls."""
    lua, prefs = make_runtime(tmp_path)
    prefs.welcomeMode = mode
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrView = import 'LrView'
        local LrBinding = import 'LrBinding'
        local LrDialogs = import 'LrDialogs'
        local LrFunctionContext = import 'LrFunctionContext'
        LrView.bind = function(x) return x end
        local f = setmetatable({}, { __index = function(_, key)
            return function(_, args)
                if key == 'control_spacing' then return 4 end
                return { kind = key, args = args or {} }
            end
        end })
        LrView.osFactory = function() return f end
        local props
        LrBinding.makePropertyTable = function()
            local observers = {}
            props = {}
            props.addObserver = function(self, key, fn) observers[key] = fn end
            props.fire = function(self, key, value)
                self[key] = value
                if observers[key] then observers[key](self, key, value) end
            end
            return props
        end
        local captured, stopped
        LrDialogs.presentModalDialog = function(args) captured = args return 'ok' end
        LrDialogs.stopModalWithResult = function(_, result) stopped = result end
        LrDialogs.message = function() end
        LrFunctionContext.callWithContext = function(_, fn)
            return fn({ addCleanupHandler = function() end })
        end
        local W = require 'Welcome'
        local R = require 'Runtime'
        R.isReady = function() return __READY__ end
        local result = W.show()
        local out = { result = result, title = captured.title,
            actionVerb = captured.actionVerb, cancelVerb = captured.cancelVerb,
            popups = {}, buttons = {}, statics = {}, checkboxes = 0,
            initialProfile = props.renderProfile }
        local function label(value)
            if type(value) == 'table' and value.transform then
                return value.transform(value.key)
            end
            return value
        end
        local setupAction
        local function walk(node)
            if type(node) ~= 'table' then return end
            local kind = node.kind
            if kind == 'push_button' then
                local title = label(node.args.title)
                out.buttons[#out.buttons + 1] = title
                if title and title:find('Set up') then setupAction = node.args.action end
            elseif kind == 'checkbox' then
                out.checkboxes = out.checkboxes + 1
            elseif kind == 'popup_menu' then
                local value = node.args.value
                local items = {}
                for _, item in ipairs(node.args.items or {}) do
                    items[#items + 1] = { title = item.title, value = item.value }
                end
                out.popups[#out.popups + 1] = {
                    key = type(value) == 'table' and value.key or
                        (type(value) == 'string' and value) or J.null,
                    items = items,
                }
            elseif kind == 'static_text' then
                local title = label(node.args.title)
                if type(title) == 'string' then out.statics[#out.statics + 1] = title end
            end
            for _, child in ipairs(node.args or {}) do walk(child) end
            for k, child in pairs(node) do
                if k ~= 'args' and type(child) == 'table' then walk(child) end
            end
        end
        walk(captured.contents)
        if setupAction then setupAction() end
        out.stopped = stopped
        props.fire(props, 'renderProfile', 'speed')
        local saved = import('LrPrefs').prefsForPlugin()
        return J.encode({
            ui = out,
            profile = require('Params').load().renderProfile,
            mode = saved.welcomeMode,
            seen = saved.welcomeShown or 0,
        })
    """.replace("__READY__", "true" if ready else "false")))
    return data


def test_welcome_window_has_render_profile_and_setup_controls(tmp_path):
    data = _welcome_ui(tmp_path, ready=False, mode="on")
    ui = data["ui"]
    assert ui["result"] == "setup"
    assert ui["title"] == "spektrafilm for Lightroom v0.5.0"
    assert ui["actionVerb"] == "Get started with setup"
    assert ui["cancelVerb"] == "Close"
    assert ui["checkboxes"] == 0
    assert "Set up film engine now" in ui["buttons"]
    assert "Open help" in ui["buttons"]
    assert ui["stopped"] == "setup"
    assert ui["initialProfile"] == "balanced"
    assert "Film engine: setup required" in ui["statics"]
    popups = {popup["key"]: popup for popup in ui["popups"]}
    assert "lang" not in popups
    assert [item["value"] for item in popups["renderProfile"]["items"]] == [
        "quality", "balanced", "speed",
    ]
    assert data["profile"] == "speed"
    assert data["mode"] == "on"
    assert data["seen"] == 2


def test_welcome_window_keeps_mode_and_offers_repair_when_ready(tmp_path):
    data = _welcome_ui(tmp_path, ready=True, mode="always")
    ui = data["ui"]
    assert ui["actionVerb"] == "Get started"
    assert "Set up / repair film engine" in ui["buttons"]
    assert "Film engine: ready" in ui["statics"]
    assert data["mode"] == "always"
    assert data["seen"] == 2


# Film Explorer prototype -------------------------------------------------------

FILM_EXPLORER_UI_PRELUDE = r"""
local LrView = import 'LrView'
local LrBinding = import 'LrBinding'
local LrFunctionContext = import 'LrFunctionContext'

LrView.bind = function(x) return { key = x } end
local function node(kind, args) return { kind = kind, args = args or {} } end
factory = setmetatable({}, { __index = function(_, key)
    if key == 'control_spacing' then return function() return 6 end end
    if key == 'dialog_spacing' then return function() return 8 end end
    return function(_, args) return node(key, args) end
end })
LrView.osFactory = function() return factory end
latestProps = nil
LrBinding.makePropertyTable = function()
    local observers = {}
    latestProps = {}
    latestProps.addObserver = function(_, key, fn) observers[key] = fn end
    latestProps.fire = function(_, key, value)
        latestProps[key] = value
        if observers[key] then observers[key](latestProps, key, value) end
    end
    return latestProps
end
LrFunctionContext.callWithContext = function(_, fn)
    return fn({ addCleanupHandler = function() end })
end

function walkNodes(view, fn)
    if type(view) ~= 'table' then return end
    fn(view)
    if type(view.args) == 'table' then
        for _, child in ipairs(view.args) do walkNodes(child, fn) end
    end
end

function findNode(view, kind)
    local found
    walkNodes(view, function(n)
        if not found and n.kind == kind then found = n end
    end)
    return found
end

function findButton(view, title)
    local found
    walkNodes(view, function(n)
        if not found and n.kind == 'push_button' and n.args.title == title then found = n end
    end)
    return found
end

function countNodes(view, kind)
    local n = 0
    walkNodes(view, function(item) if item.kind == kind then n = n + 1 end end)
    return n
end

function staticTexts(view)
    local out = {}
    walkNodes(view, function(n)
        if n.kind == 'static_text' and type(n.args.title) == 'string' then
            out[#out + 1] = n.args.title
        end
    end)
    return out
end

function hasStatic(view, text)
    for _, title in ipairs(staticTexts(view)) do
        if title == text then return true end
    end
    return false
end
"""


def test_film_explorer_catalog_matches_bundled_profiles():
    root = PLUGIN.parent
    result = subprocess.run(
        [sys.executable, str(root / "tools" / "build_film_catalog.py"), "--check"],
        cwd=root, text=True, capture_output=True, check=False,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads((PLUGIN / "film-catalog.json").read_text(encoding="utf-8"))
    assert data["format"] == "spektrafilm-lr-film-catalog"
    assert data["format_version"] == 1
    assert data["content_status"] == "curated"
    assert len(data["films"]) == 35
    profiles = [profile["id"] for film in data["films"] for profile in film["profiles"]]
    assert len(profiles) == 38
    assert len(profiles) == len(set(profiles))
    assert len({film["id"] for film in data["films"]}) == 35
    for film in data["films"]:
        for field in ("description", "characteristics", "recommended_use", "process", "thumbnail"):
            assert isinstance(film[field], str) and film[field].strip(), (film["id"], field)
        assert isinstance(film["iso"], (int, float)) and film["iso"] > 0
        assert len(film["description"]) >= 80
        assert "sources" not in film
        assert film["image"]["kind"] == "simulation"
        assert film["image"]["profile"] in {profile["id"] for profile in film["profiles"]}
        assert film["image"]["license"] == "Pexels License"
        assert film["image"]["license_url"] == "https://www.pexels.com/license/"
        assert film["image"]["photographer"] and film["image"]["source_page"]
        examples = film["examples"]
        assert set(examples) == {"source", "url"}
        assert examples["source"] == "Lomography"
        assert re.fullmatch(
            r"https://www\.lomography\.com/films/[0-9]+-[a-z0-9-]+", examples["url"]), examples["url"]
        image_path = PLUGIN / film["image"]["file"]
        assert image_path.is_file() and image_path.stat().st_size > 20000
        thumbnail_path = PLUGIN / film["thumbnail"]
        assert thumbnail_path.is_file() and thumbnail_path.stat().st_size > 5000
        for path in (image_path, thumbnail_path):
            with path.open("rb") as handle:
                assert handle.read(2) == b"\xff\xd8"
    files = {path.name for path in (PLUGIN / "catalog-images").glob("*.jpg")}
    assert files == {f"{film['id']}.jpg" for film in data["films"]}
    thumbnails = {path.name for path in (PLUGIN / "catalog-images" / "thumbs").glob("*.jpg")}
    assert thumbnails == files
    assert (PLUGIN / "catalog-images" / "CREDITS.md").is_file()
    from PIL import Image

    digests = set()
    for film in data["films"]:
        with Image.open(PLUGIN / film["image"]["file"]) as image:
            assert image.size == (960, 640) and image.format == "JPEG"
        with Image.open(PLUGIN / film["thumbnail"]) as image:
            assert image.size == (384, 256) and image.format == "JPEG"
        digest = hashlib.sha256((PLUGIN / film["image"]["file"]).read_bytes()).hexdigest()
        assert digest not in digests
        digests.add(digest)
    assert len({film["image"]["source_page"] for film in data["films"]}) == 35
    assert len({film["image"]["source_image"] for film in data["films"]}) == 35
    assert len({film["examples"]["url"] for film in data["films"]}) == 35
    credits = (PLUGIN / "catalog-images" / "CREDITS.md").read_text(encoding="utf-8")
    assert "not scans of physical film" in credits
    assert "https://www.pexels.com/license/" in credits
    for source in {film["image"]["photographer"] for film in data["films"]}:
        assert source in credits
    groups = {film["id"]: film for film in data["films"]}
    assert [profile["id"] for profile in groups["kodak_portra_800"]["profiles"]] == [
        "kodak_portra_800", "kodak_portra_800_push1", "kodak_portra_800_push2"]
    assert [profile["id"] for profile in groups["kodak_tri_x_400"]["profiles"]] == [
        "kodak_tri_x_400", "kodak_tri_x_400_push2"]
    assert sum(film["type"] == "bw" for film in data["films"]) == 17
    assert sum("cinema" in film["tags"] for film in data["films"]) == 6
    assert all("cinema" not in film["tags"] or film["type"] in ("color_negative", "bw")
               for film in data["films"])
    assert [(category["id"], category["kind"]) for category in data["categories"]] == [
        ("all", "all"),
        ("color_negative", "tags"),
        ("slide", "tags"),
        ("bw", "tags"),
        ("cinema", "tags"),
        ("favorites", "favorites"),
    ]
    for category in data["categories"]:
        assert set(category["labels"]) == {"en"}
        if category["kind"] == "tags":
            assert category["tags"]
            assert all(name not in category["tags"] for name in (
                "kodak_portra_400", "kodak_portra_800", "kodak_tri_x_400"))


def test_film_catalog_searches_and_keeps_profile_identity(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local J = require 'JSON'
        local catalog, err = C.load(_PLUGIN.path .. '/film-catalog.json')
        local function ids(query)
            local out = {}
            for _, film in ipairs(C.search(catalog, query)) do out[#out + 1] = film.id end
            return out
        end
        local mini = C.decode(J.encode({
            format = C.FORMAT, format_version = 1,
            films = {
                { id = 'feny', name = 'Fény Próba', manufacturer = 'Teszt', type = 'bw',
                  tags = { 'portrait' } },
                { id = 'iso', name = 'ISO Film', type = 'color_negative', iso = 400, process = 'C-41',
                  description = 'Soft skin tones, fine grain', tags = { 'portrait' } },
            },
        }))
        local missing = C.decode('{"format":"spektrafilm-lr-film-catalog","format_version":1,'
            .. '"films":[{"id":"x","name":"X"}]}')
        local dup = C.decode(J.encode({
            format = C.FORMAT, format_version = 1,
            films = {
                { id = 'same', name = 'Same', profiles = { { id = 'p' }, { id = 'p' } } },
                { id = 'same', name = 'Duplicate' },
            },
        }))
        local bad, badErr = C.decode('{')
        local wrong, wrongErr = C.decode(J.encode({
            format = C.FORMAT, format_version = 999, films = {},
        }))
        local portra = C.find(catalog, 'kodak_portra_800')
        return J.encode({
            error = err or J.null,
            all = #catalog.films,
            kodakPortra = ids('KODAK PORTRA'),
            vision = ids('vision'),
            reversal = ids('color reversal'),
            bw = ids('black white'),
            portra800Push = ids('800 push'),
            ekt = ids('ekt'),
                missingQuery = #ids('sony'),
                blankQuery = #ids('   '),
                textSearch = #ids('vivid'),
            legacyTypeSearch = #ids('színes negatív'),
            accented = #C.search(mini, 'FENY'),
            metadata = #C.search(mini, 'skin c-41'),
            iso = #C.search(mini, '400'),
            missingSafe = #C.search(missing, 'x'),
            dupFilms = #dup.films,
            dupProfiles = #dup.films[1].profiles,
            dupWarnings = #dup.warnings,
            badJson = bad == nil and #badErr > 0,
            wrongVersion = wrong == nil and #wrongErr > 0,
            defaultProfile = C.defaultProfile(portra).id,
            findProfile = C.findProfile(portra, 'kodak_portra_800_push2').variant,
            unknownProfile = C.findProfile(portra, 'not-a-profile') == nil,
        })
    """))
    assert data["error"] is None
    assert data["all"] == 35
    assert data["kodakPortra"] == ["kodak_portra_160", "kodak_portra_400", "kodak_portra_800"]
    assert data["vision"] == [
        "kodak_vision3_200t", "kodak_vision3_250d", "kodak_vision3_500t", "kodak_vision3_50d"]
    assert data["reversal"] == ["fujifilm_provia_100f", "fujifilm_velvia_100",
                                "kodak_ektachrome_100", "kodak_kodachrome_64"]
    assert len(data["bw"]) == 17
    assert data["portra800Push"] == ["kodak_portra_800", "kodak_t_max_p3200"]
    assert data["ekt"] == ["kodak_ektachrome_100", "kodak_ektar_100"]
    assert data["missingQuery"] == 0
    assert data["blankQuery"] == 35
    assert data["textSearch"] > 0
    assert data["legacyTypeSearch"] == 0
    assert data["accented"] == 1
    assert data["metadata"] == 1
    assert data["iso"] == 1
    assert data["missingSafe"] == 1
    assert (data["dupFilms"], data["dupProfiles"], data["dupWarnings"]) == (1, 1, 2)
    assert data["badJson"] and data["wrongVersion"]
    assert data["defaultProfile"] == "kodak_portra_800"
    assert data["findProfile"] == "push2"
    assert data["unknownProfile"] is True


def test_film_explorer_catalog_grid_search_and_empty_state(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local E = require 'FilmExplorer'
        local J = require 'JSON'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local props = { search = '' }
        local actions = {}
        local view = E.catalogView(factory, props, {
            films = catalog.films, total = #catalog.films, query = '',
            onAction = function(action) actions[#actions + 1] = action end,
        })
        local scroller = findNode(view, 'scrolled_view')
        local grid = scroller.args[1]
        local lastRow = grid.args[#grid.args]
        local edit = findNode(view, 'edit_field')
        local out = {
            bindToProps = view.args.bind_to_object == props,
            cards = countNodes(view, 'group_box'),
            pictures = countNodes(view, 'picture'),
            rows = #grid.args,
            lastRowSize = #lastRow.args,
            lastCellKind = lastRow.args[3].kind,
            fields = countNodes(view, 'edit_field'),
            immediate = edit.args.immediate,
            placeholder = edit.args.placeholder_string,
            hasSearch = findButton(view, 'Search') ~= nil,
            hasClear = findButton(view, 'Clear') ~= nil,
            allCounts = hasStatic(view, '35 films'),
            hasDescription = hasStatic(view, 'Film description'),
            firstCardName = grid.args[1].args[1].args[2].args.title,
        }
        out.detailsButtons = 0
        walkNodes(view, function(n)
            if n.kind == 'push_button' and n.args.title == 'Details' then
                out.detailsButtons = out.detailsButtons + 1
            end
        end)
        findButton(view, 'Details').args.action()
        props.search = 'portra 800'
        findButton(view, 'Search').args.action()
        findButton(view, 'Clear').args.action()
        local empty = E.catalogView(factory, props, {
            films = {}, total = #catalog.films, query = 'no such film',
            onAction = function(action) actions[#actions + 1] = action end,
        })
        out.emptyCards = countNodes(empty, 'group_box')
        out.emptyScroller = findNode(empty, 'scrolled_view') ~= nil
        out.emptyMessage = hasStatic(empty, 'No films match this search.')
        out.emptyClear = findButton(empty, 'Clear search') ~= nil
        out.actions = actions
        return J.encode(out)
    """))
    assert data["cards"] == 35
    assert data["bindToProps"] is True
    assert data["pictures"] == 36  # 35 card images plus the brand logo
    assert data["rows"] == 12
    assert data["lastRowSize"] == 3
    assert data["lastCellKind"] == "spacer"
    assert data["fields"] == 1
    assert data["immediate"] is True
    assert data["placeholder"] == "Search films or manufacturers..."
    assert data["hasSearch"] and data["hasClear"]
    assert data["allCounts"] is True
    assert data["hasDescription"] is False
    assert data["detailsButtons"] == 35
    assert data["firstCardName"] == "Agfa APX 100"
    assert data["actions"] == [
        {"type": "details", "id": "agfa_apx_100"},
        {"type": "search", "query": "portra 800"},
        {"type": "clear"},
    ]
    assert data["emptyCards"] == 0
    assert data["emptyScroller"] is False
    assert data["emptyMessage"] and data["emptyClear"]


def test_film_explorer_detail_view_omits_missing_content_and_lists_variants(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local E = require 'FilmExplorer'
        local J = require 'JSON'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local film = C.find(catalog, 'kodak_portra_800')
        local props = { profile = 'kodak_portra_800' }
        local view = E.detailView(factory, props, { film = film })
        local popup = findNode(view, 'popup_menu')
        local items = {}
        for _, item in ipairs(popup.args.items) do
            items[#items + 1] = { title = item.title, value = item.value }
        end
        local out = {
            bindToProps = view.args.bind_to_object == props,
            items = items,
            popupValue = popup.args.value.key,
        }
        local bare = {
            id = 'bare', name = 'Bare Film', type = 'color_negative',
            profiles = { { id = 'bare', variant = 'base' } },
        }
        local bareView = E.detailView(factory, { profile = 'bare' }, { film = bare })
        out.emptyDescription = hasStatic(bareView, 'Film description')
        out.emptyCharacteristics = hasStatic(bareView, 'Film characteristics')
        out.emptyUse = hasStatic(bareView, 'Recommended use')
        local noIso = false
        for _, title in ipairs(staticTexts(bareView)) do
            if title:find('ISO', 1, true) then noIso = true end
        end
        out.showsMissingIso = noIso
        local rich = {
            id = 'rich', name = 'Rich Film', manufacturer = 'Example', type = 'color_negative',
            profiles = { { id = 'rich', variant = 'base' } }, iso = 400, process = 'C-41',
            description = 'A soft film.', characteristics = { 'Fine grain', 'Low contrast' },
            recommended_use = 'Portraits.',
        }
        local richView = E.detailView(factory, props, { film = rich })
        out.rich = {
            description = hasStatic(richView, 'Film description'),
            characteristics = hasStatic(richView, 'Film characteristics'),
            use = hasStatic(richView, 'Recommended use'),
            descriptionText = hasStatic(richView, 'A soft film.'),
            useText = hasStatic(richView, 'Portraits.'),
            metadata = hasStatic(richView, 'Example · Color negative · ISO 400 · C-41'),
            standard = hasStatic(richView, 'Standard'),
        }
        return J.encode(out)
    """))
    assert data["items"] == [
        {"title": "Standard", "value": "kodak_portra_800"},
        {"title": "Push 1", "value": "kodak_portra_800_push1"},
        {"title": "Push 2", "value": "kodak_portra_800_push2"},
    ]
    assert data["popupValue"] == "profile"
    assert data["bindToProps"] is True
    assert not data["emptyDescription"]
    assert not data["emptyCharacteristics"]
    assert not data["emptyUse"]
    assert not data["showsMissingIso"]
    assert data["rich"]["description"]
    assert data["rich"]["characteristics"]
    assert data["rich"]["use"]
    assert data["rich"]["descriptionText"] and data["rich"]["useText"]
    assert data["rich"]["metadata"]
    assert data["rich"]["standard"]


def test_film_explorer_applies_search_opens_details_and_preserves_query(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local E = require 'FilmExplorer'
        local calls = {}
        local pendingResult
        LrDialogs.stopModalWithResult = function(_, result) pendingResult = result end
        LrDialogs.message = function() end
        LrDialogs.presentModalDialog = function(args)
            pendingResult = nil
            local index = #calls + 1
            local popup
            walkNodes(args.contents, function(n)
                if n.kind == 'popup_menu' and n.args.value and n.args.value.key == 'profile' then
                    popup = n
                end
            end)
            local rec = {
                kind = popup and 'detail' or 'catalog',
                title = args.title,
                actionVerb = args.actionVerb,
                cancelVerb = args.cancelVerb,
                cards = countNodes(args.contents, 'group_box'),
                countQuery = hasStatic(args.contents, '1 of 35 films for "portra 800"'),
                searchValue = latestProps and latestProps.search,
                buttons = {},
            }
            walkNodes(args.contents, function(n)
                if n.kind == 'push_button' then rec.buttons[#rec.buttons + 1] = n.args.title end
            end)
            if popup then
                rec.variants = {}
                for _, item in ipairs(popup.args.items) do
                    rec.variants[#rec.variants + 1] = item.value
                end
            end
            calls[index] = rec
            if index == 1 then
                latestProps.search = 'portra 800'
                findButton(args.contents, 'Search').args.action()
            elseif index == 2 then
                findButton(args.contents, 'Details').args.action()
            elseif index == 3 or index == 4 then
                pendingResult = 'ok'
            end
            rec.result = pendingResult
            return pendingResult
        end
        E.run()
        return J.encode({ calls = calls })
    """))
    calls = data["calls"]
    assert len(calls) == 4
    first, results, detail, back = calls
    assert first["kind"] == "catalog" and first["cards"] == 35
    assert first["buttons"].count("Details") == 35
    assert first["buttons"].count("Search") == 1 and first["buttons"].count("Clear") == 1
    assert first["actionVerb"] == "Close"
    assert first["result"] == "other"
    assert results["kind"] == "catalog" and results["cards"] == 1
    assert results["searchValue"] == "portra 800"
    assert results["countQuery"] is True
    assert results["result"] == "other"
    assert detail["kind"] == "detail"
    assert detail["actionVerb"] == "Back"
    assert detail["cancelVerb"] == "Close"
    assert detail["variants"] == [
        "kodak_portra_800", "kodak_portra_800_push1", "kodak_portra_800_push2"]
    assert detail["result"] == "ok"
    assert back["kind"] == "catalog" and back["cards"] == 1
    assert back["searchValue"] == "portra 800"
    assert back["countQuery"] is True
    assert back["result"] == "ok"


def test_film_explorer_menu_is_library_only(tmp_path):
    lua, _ = make_runtime(tmp_path)
    info = json.loads(lua.execute("""
        local J = require 'JSON'
        local plugin = loadfile(__INFO__)()
        local function has(items)
            for _, item in ipairs(items or {}) do
                if item.title == 'spektrafilm: Film Explorer'
                        and item.file == 'MenuFilmExplorer.lua' then return true end
            end
            return false
        end
        return J.encode({
            library = has(plugin.LrLibraryMenuItems),
            export = has(plugin.LrExportMenuItems),
        })
    """.replace("__INFO__", json.dumps(str(PLUGIN / "Info.lua")))))
    assert info == {"library": True, "export": False}
    wired = json.loads(lua.execute("""
        local J = require 'JSON'
        local captured, called
        package.loaded['FilmExplorer'] = {
            run = function(opts) captured = opts end,
        }
        package.loaded['RenderTask'] = {
            tryFilm = function(profileId) called = profileId end,
        }
        local chunk = assert(loadfile(__MENU__))
        chunk()
        captured.onTry('kodak_portra_800_push2')
        return J.encode({ hasTry = type(captured.onTry) == 'function', called = called })
    """.replace("__MENU__", json.dumps(str(PLUGIN / "MenuFilmExplorer.lua")))))
    assert wired == {"hasTry": True, "called": "kodak_portra_800_push2"}


# Rendered photos manager -------------------------------------------------------


def test_render_history_engine_status_and_recipe_fallback(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local H = require 'RenderHistory'
        local J = require 'JSON'
        local cur = { commit = '5D14AF4E3B16B1FE282126943F03AC1D74D81C19', version = '0.3.4' }
        local function st(recipe, err, engine)
            return H.status(recipe, err, engine or cur)
        end
        local function base()
            return { version = 1,
                engine_info = { commit = '5d14af4e3b16b1fe282126943f03ac1d74d81c19',
                                version = '0.3.4' },
                created = '2025-01-01 10:00:00',
                settings = { film = 'kodak_portra_400' } }
        end
        local current = base()
        local older = base()
        older.engine_info = { commit = 'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa', version = '0.3.0' }
        local prefix = base()
        prefix.engine_info = { commit = '5d14af4', version = '0.3.4' }
        local legacy = base()
        legacy.engine_info = nil
        legacy.engine = '5d14af4e3b16b1fe282126943f03ac1d74d81c19'
        local byVersion = base()
        byVersion.engine_info = { version = '0.3.4' }
        local oldVersion = base()
        oldVersion.engine_info = { version = '0.3.0' }
        local oldRecipe = base()
        oldRecipe.version = 0
        local names = { kodak_portra_400 = 'Kodak Portra 400' }
        local entry = H.describe { id = 'p1', path = '/photos/a.tif', recipe = older,
            currentEngine = cur, filmNames = names }
        local fallback = H.describe { id = 'p2', path = '/photos/b.tif', film = 'kodak_portra_400',
            recipeErr = 'no recipe file',
            fallbackSettings = { film = 'kodak_portra_400', values = { ['print.exposure'] = 1.1 } },
            currentEngine = cur, filmNames = names }
        local blocked = H.describe { id = 'p3',
            recipeErr = 'recipe was created by a newer plugin version',
            fallbackSettings = { film = 'x' }, currentEngine = cur }
        return J.encode({
            current = st(current),
            older = st(older),
            prefix = st(prefix),
            legacy = st(legacy),
            byVersion = st(byVersion),
            oldVersion = st(oldVersion),
            oldRecipe = st(oldRecipe),
            missing = st(nil, 'no recipe file'),
            invalid = st(nil, 'invalid recipe JSON: boom'),
            newer = st(nil, 'recipe was created by a newer plugin version'),
            unknown = H.status(current, nil, nil),
            label = H.engineLabel({ commit = '5d14af4e3b16', version = '0.3.4' }),
            labelUnknown = H.engineLabel(nil),
            sameCase = H.sameEngine({ commit = '5D14AF4E3B16B1FE' }, { commit = '5d14af4e3b16b1fe' }),
            entry = { status = entry.status, film = entry.film, name = entry.filmName,
                      engine = entry.engineLabel, can = entry.canRerender },
            fallback = { status = fallback.status, can = fallback.canRerender,
                         exposure = fallback.settings and fallback.settings.values['print.exposure'] },
            blocked = { status = blocked.status, can = blocked.canRerender },
        })
    """))
    assert data["current"] == "current"
    assert data["older"] == "outdated"
    assert data["prefix"] == "current"
    assert data["legacy"] == "current"
    assert data["byVersion"] == "current"
    assert data["oldVersion"] == "outdated"
    assert data["oldRecipe"] == "outdated"
    assert data["missing"] == "missing"
    assert data["invalid"] == "invalid"
    assert data["newer"] == "newer"
    assert data["unknown"] == "unknown"
    assert data["label"] == "0.3.4 · 5d14af4"
    assert data["labelUnknown"] == "unknown"
    assert data["sameCase"] is True
    assert data["entry"] == {
        "status": "outdated", "film": "kodak_portra_400", "name": "Kodak Portra 400",
        "engine": "0.3.0 · aaaaaaa", "can": True,
    }
    assert data["fallback"] == {"status": "missing", "can": True, "exposure": 1.1}
    assert data["blocked"] == {"status": "newer", "can": False}


def test_render_history_sorts_filters_and_counts(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local H = require 'RenderHistory'
        local J = require 'JSON'
        local function make(id, status, created, can)
            return { id = id, status = status, created = created,
                     canRerender = can ~= false, filmName = 'Film ' .. id,
                     photo = {}, settings = { film = 'f' } }
        end
        local entries = {
            make('current-old', 'current', '2025-01-01 10:00:00'),
            make('current-new', 'current', '2025-03-01 10:00:00'),
            make('outdated-new', 'outdated', '2025-04-01 10:00:00'),
            make('outdated-old', 'outdated', '2025-02-01 10:00:00'),
            make('missing', 'missing', '2025-05-01 10:00:00', false),
            make('unknown', 'unknown', '2025-06-01 10:00:00'),
            make('newer', 'newer', '2025-07-01 10:00:00', false),
        }
        local function ids(list)
            local out = {}
            for i, entry in ipairs(list) do out[i] = entry.id end
            return out
        end
        return J.encode({
            all = ids(H.filter(entries, 'all')),
            attention = ids(H.filter(entries, 'attention')),
            current = ids(H.filter(entries, 'current')),
            counts = H.counts(entries),
        })
    """))
    assert data["all"] == [
        "outdated-new", "outdated-old", "missing", "newer", "unknown",
        "current-new", "current-old"]
    assert data["attention"] == [
        "outdated-new", "outdated-old", "missing", "newer", "unknown"]
    assert data["current"] == ["current-new", "current-old"]
    assert data["counts"] == {
        "total": 7, "current": 2, "outdated": 2, "unusable": 2, "unknown": 1}


def test_render_history_view_selects_outdated_and_requests_rerender(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local H = require 'RenderHistory'
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local notices = {}
        LrDialogs.message = function(title, body) notices[#notices + 1] = tostring(body) end
        local function entry(id, status, created, can, film)
            return { id = id, status = status, created = created,
                     film = film or ('film_' .. id), filmName = film or ('Film ' .. id),
                     path = '/out/' .. id .. '.tif', canRerender = can,
                     engineLabel = status == 'current' and '0.3.4 · 5d14af4' or '0.3.0 · aaaaaaa' }
        end
        local entries = {
            entry('current-1', 'current', '2025-01-01 10:00:00', true, 'Kodak Portra 400'),
            entry('outdated-1', 'outdated', '2025-02-01 10:00:00', true, 'Kodak Gold 200'),
            entry('missing-1', 'missing', '2025-03-01 10:00:00', true, 'Fujifilm C200'),
            entry('newer-1', 'newer', '2025-04-01 10:00:00', false, 'Future Film'),
        }
        local all = H.sort(entries)
        local props = { filter = 'all' }
        local actions = {}
        local view = H.view(factory, props, {
            entries = all, all = all, currentEngineLabel = '0.3.4 · 5d14af4',
            onAction = function(action) actions[#actions + 1] = action end,
        })
        local out = {
            checkboxes = countNodes(view, 'checkbox'),
            hasTitle = hasStatic(view, 'Rendered photos'),
            hasEngine = hasStatic(view, 'Current engine: 0.3.4 · 5d14af4'),
            hasSummary = hasStatic(view,
                '4 rendered photos · 1 outdated · 2 without a usable recipe'),
            hasPopup = findNode(view, 'popup_menu') ~= nil,
            boundToProps = view.args.bind_to_object == props,
            defaultFilter = props.filter,
            buttons = {},
        }
        walkNodes(view, function(node)
            if node.kind == 'push_button' then out.buttons[#out.buttons + 1] = node.args.title end
        end)
        local popup = findNode(view, 'popup_menu')
        out.filterValues = {}
        for i, item in ipairs(popup.args.items) do out.filterValues[i] = item.value end
        findButton(view, 'Re-render selected...').args.action()
        out.emptySelectionNotice = #notices
        out.emptySelectionText = notices[1] or ''
        out.afterEmptyRerender = #actions
        findButton(view, 'Select outdated').args.action()
        out.afterSelectOutdated = {
            outdated = props['sel_outdated-1'] == true,
            missing = props['sel_missing-1'] == true,
            current = props['sel_current-1'] == true,
            newer = props['sel_newer-1'] == true,
        }
        props['sel_current-1'] = true
        findButton(view, 'Re-render selected...').args.action()
        findButton(view, 'Clear selection').args.action()
        out.afterClear = {
            outdated = props['sel_outdated-1'] == true,
            current = props['sel_current-1'] == true,
        }
        props.filter = 'attention'
        findButton(view, 'Apply filter').args.action()
        local empty = H.view(factory, { filter = 'attention' }, {
            entries = {}, all = all, currentEngineLabel = '0.3.4 · 5d14af4',
            onAction = function(action) actions[#actions + 1] = action end,
        })
        out.noFilterMessage = hasStatic(empty, 'No rendered photos match this filter.')
        out.showAll = findButton(empty, 'Show all') ~= nil
        findButton(empty, 'Show all').args.action()
        local noRenders = H.view(factory, { filter = 'all' }, {
            entries = {}, all = {}, currentEngineLabel = '0.3.4 · 5d14af4',
            onAction = function() end,
        })
        out.emptyMessage = hasStatic(noRenders, 'No rendered photos were found in this catalog.')
        out.emptyShowAll = findButton(noRenders, 'Show all') ~= nil
        out.actions = actions
        return J.encode(out)
    """))
    assert data["checkboxes"] == 3  # the newer-plugin row has no checkbox
    assert data["hasTitle"] and data["hasEngine"] and data["hasSummary"]
    assert data["hasPopup"] and data["filterValues"] == ["all", "attention", "current"]
    assert data["boundToProps"] is True
    assert data["defaultFilter"] == "all"
    for title in ("Apply filter", "Select outdated", "Clear selection", "Re-render selected..."):
        assert title in data["buttons"], title
    assert data["afterSelectOutdated"] == {
        "outdated": True, "missing": True, "current": False, "newer": False}
    assert data["afterClear"] == {"outdated": False, "current": False}
    assert data["emptySelectionNotice"] == 1
    assert data["emptySelectionText"] == "Select at least one photo to re-render."
    assert data["afterEmptyRerender"] == 0
    assert data["noFilterMessage"] and data["showAll"]
    assert data["emptyMessage"] and not data["emptyShowAll"]
    assert data["actions"] == [
        {"type": "rerender", "selected": ["outdated-1", "missing-1", "current-1"]},
        {"type": "filter", "mode": "attention", "selected": []},
        {"type": "filter", "mode": "all", "selected": []},
    ]


def test_render_history_keeps_selection_across_filter_and_dispatches(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        import('LrTasks').pcall = pcall
        local J = require 'JSON'
        local H = require 'RenderHistory'
        local LrDialogs = import 'LrDialogs'
        local LrApplication = import 'LrApplication'
        local entries = {
            { id = 'old', status = 'outdated', created = '2025-01-01 10:00:00',
              film = 'film_old', filmName = 'Old Film', path = '/out/old.tif',
              canRerender = true, settings = { film = 'film_old' }, engineLabel = '0.3.0 · aaaaaaa' },
            { id = 'cur', status = 'current', created = '2025-02-01 10:00:00',
              film = 'film_cur', filmName = 'Current Film', path = '/out/cur.tif',
              canRerender = true, settings = { film = 'film_cur' }, engineLabel = '0.3.4 · 5d14af4' },
        }
        H.currentEngine = function() return { commit = '5d14af4e3b16', version = '0.3.4' } end
        H.scan = function() return entries end
        LrApplication.activeCatalog = function()
            return { getAllPhotos = function() return {} end }
        end
        local rerendered
        package.loaded['RenderTask'] = {
            rerenderFromRecipes = function(list) rerendered = list end,
        }
        local calls = {}
        local pendingResult
        LrDialogs.stopModalWithResult = function(_, result) pendingResult = result end
        LrDialogs.message = function() end
        LrDialogs.presentModalDialog = function(args)
            pendingResult = nil
            local rec = {
                title = args.title,
                actionVerb = args.actionVerb,
                checkboxes = countNodes(args.contents, 'checkbox'),
                preselected = latestProps['sel_old'] == true,
            }
            local index = #calls + 1
            calls[index] = rec
            if index == 1 then
                findButton(args.contents, 'Select outdated').args.action()
                latestProps.filter = 'attention'
                findButton(args.contents, 'Apply filter').args.action()
            else
                findButton(args.contents, 'Re-render selected...').args.action()
            end
            rec.result = pendingResult
            return pendingResult
        end
        H.run()
        local ids = {}
        for i, entry in ipairs(rerendered or {}) do ids[i] = entry.id end
        return J.encode({ calls = calls, rerendered = ids })
    """))
    assert len(data["calls"]) == 2
    first, second = data["calls"]
    assert first["title"] == "spektrafilm – Rendered photos"
    assert first["actionVerb"] == "Close"
    assert first["checkboxes"] == 2 and first["preselected"] is False
    assert first["result"] == "other"
    assert second["checkboxes"] == 1 and second["preselected"] is True
    assert second["result"] == "other"
    assert data["rerendered"] == ["old"]


def test_render_task_rerender_plan_groups_by_look_and_finds_sources(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        import('LrTasks').pcall = pcall
        local J = require 'JSON'
        local T = require 'RenderTask'
        local source1 = { name = 'src1' }
        local source2 = { name = 'src2' }
        local catalog = {}
        function catalog:findPhotoByUuid(uuid)
            if uuid == 'u1' then return source1 end
            if uuid == 'u2' then return source2 end
            return nil
        end
        function catalog:findPhotoByPath(path)
            if path == '/src/raw3.CR3' then return source2 end
            return nil
        end
        local function rendered(id, path)
            return { id = id, path = path, getRawMetadata = function(self, key)
                if key == 'path' then return self.path end
                return nil
            end }
        end
        local function entry(id, film, recipe, settings)
            return { photo = rendered(id, '/out/' .. id .. '.tif'), path = '/out/' .. id .. '.tif',
                     film = film, filmName = film, recipe = recipe, settings = settings }
        end
        local a = entry('a', 'portra', { source = { uuid = 'u1' } },
            { film = 'portra', values = { x = 1 }, inputMode = 'raw' })
        local b = entry('b', 'portra', { source = { uuid = 'u2' } },
            { film = 'portra', values = { x = 1 }, inputMode = 'raw' })
        local c = entry('c', 'gold', { source = { path = '/src/raw3.CR3' } },
            { film = 'gold', values = {}, inputMode = 'raw' })
        local missing = entry('d', 'lost', { source = { uuid = 'nope' } },
            { film = 'lost', values = {} })
        local nosettings = entry('e', 'x', { source = { uuid = 'u1' } }, nil)
        local base = { outputMode = 'original', exportJpeg = false, inputMode = 'tiff',
                       film = 'decoy', rerenderReplace = false, renderProfile = 'speed' }
        local groups, skipped = T.rerenderPlan({ a, b, c, missing, nosettings }, catalog, base)
        local out = { groups = {} }
        for _, group in ipairs(groups) do
            local rec = { settings = {}, items = {} }
            local s = group.settings
            rec.settings = { film = s.film, inputMode = s.inputMode, x = s.values.x,
                             replace = s.rerenderReplace, output = s.outputMode,
                             folder = s.outputCustomFolder, export = s.exportJpeg,
                             profile = s.renderProfile }
            for _, item in ipairs(group.items) do
                rec.items[#rec.items + 1] = { source = item.photo.name, stack = item.stackWith.name,
                    previous = item.previous.id, path = item.previousPath,
                    film = item.previousFilm }
            end
            out.groups[#out.groups + 1] = rec
        end
        out.skipped = {}
        for _, s in ipairs(skipped) do
            out.skipped[#out.skipped + 1] = { id = s.entry.photo.id, reason = s.reason }
        end
        return J.encode(out)
    """))
    assert len(data["groups"]) == 2
    portra, gold = data["groups"]
    assert portra["settings"] == {
        "film": "portra", "inputMode": "raw", "x": 1, "replace": True,
        "output": "custom", "folder": "/out", "export": False, "profile": "speed"}
    assert portra["items"] == [
        {"source": "src1", "stack": "src1", "previous": "a", "path": "/out/a.tif", "film": "portra"},
        {"source": "src2", "stack": "src2", "previous": "b", "path": "/out/b.tif", "film": "portra"},
    ]
    assert gold["settings"] == {
        "film": "gold", "inputMode": "raw", "replace": True,
        "output": "custom", "folder": "/out", "export": False, "profile": "speed"}
    assert gold["items"] == [
        {"source": "src2", "stack": "src2", "previous": "c", "path": "/out/c.tif", "film": "gold"}]
    assert data["skipped"] == [
        {"id": "d", "reason": "source missing"}, {"id": "e", "reason": "no settings"}]


def test_render_history_scans_recipes_and_uses_catalog_metadata_fallback(tmp_path):
    lua, _ = make_runtime(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "a_sf_kodak_portra_400.tif").write_text("fake tiff", encoding="utf-8")
    (out / "b.tif").write_text("fake tiff", encoding="utf-8")
    commit = "5d14af4e3b16b1fe282126943f03ac1d74d81c19"
    recipe = {
        "format": "spektrafilm-lr-recipe", "version": 1,
        "created": "2025-05-01 12:00:00", "plugin": "0.4.0",
        "engine": commit, "engine_info": {"version": "0.3.4", "commit": commit},
        "bridge": "0.4.0",
        "source": {"uuid": "uuid-source", "path": "/photos/source.CR3"},
        "settings": {"film": "kodak_portra_400", "print": "", "advanced": "", "values": {}},
    }
    (out / "a_sf_kodak_portra_400.sfrecipe.json").write_text(
        json.dumps(recipe), encoding="utf-8")
    data = json.loads(lua.execute("""
        import('LrTasks').pcall = pcall
        local H = require 'RenderHistory'
        local J = require 'JSON'
        local function photo(id, path, film, params, virtual)
            local p = { localIdentifier = id, props = { sfFilm = film, sfParams = params } }
            function p:getRawMetadata(key)
                if key == 'path' then return path end
                if key == 'isVirtualCopy' then return virtual == true end
                return nil
            end
            function p:getPropertyForPlugin(plugin, key) return self.props[key] end
            return p
        end
        local out = __OUT__
        local current = photo('current', out .. '/a_sf_kodak_portra_400.tif', 'kodak_portra_400')
        local fallback = photo('fallback', out .. '/b.tif', 'kodak_tri_x_400',
            J.encode({ film = 'kodak_tri_x_400', values = {} }))
        local copy = photo('copy', out .. '/a_sf_kodak_portra_400.tif', 'kodak_portra_400',
            nil, true)
        local unrelated = photo('other', '/photos/other.jpg', nil, nil)
        local entries = H.scan({ current, fallback, copy, unrelated }, {
            currentEngine = { commit = __COMMIT__ },
            filmNames = { kodak_portra_400 = 'Kodak Portra 400' },
        })
        local result = {}
        for i, entry in ipairs(entries) do
            result[i] = { id = entry.id, status = entry.status, film = entry.film,
                name = entry.filmName, path = entry.path, created = entry.created,
                can = entry.canRerender, engine = entry.engineLabel }
        end
        return J.encode(result)
    """.replace("__OUT__", json.dumps(str(out))).replace("__COMMIT__", json.dumps(commit))))
    assert len(data) == 2
    current, fallback = data
    assert current == {
        "id": "current", "status": "current", "film": "kodak_portra_400",
        "name": "Kodak Portra 400", "path": str(out / "a_sf_kodak_portra_400.tif"),
        "created": "2025-05-01 12:00:00", "can": True, "engine": "0.3.4 · 5d14af4",
    }
    assert fallback["id"] == "fallback"
    assert fallback["status"] == "missing"
    assert fallback["film"] == "kodak_tri_x_400" and fallback["can"] is True
    assert fallback["engine"] == ""


def test_render_history_menu_is_library_only(tmp_path):
    lua, _ = make_runtime(tmp_path)
    info = json.loads(lua.execute("""
        local J = require 'JSON'
        local plugin = loadfile(__INFO__)()
        local function has(items)
            for _, item in ipairs(items or {}) do
                if item.title == 'spektrafilm: Rendered photos...'
                        and item.file == 'MenuRenderHistory.lua' then return true end
            end
            return false
        end
        return J.encode({
            library = has(plugin.LrLibraryMenuItems),
            export = has(plugin.LrExportMenuItems),
        })
    """.replace("__INFO__", json.dumps(str(PLUGIN / "Info.lua")))))
    assert info == {"library": True, "export": False}
    assert (PLUGIN / "MenuRenderHistory.lua").read_text(encoding="utf-8").strip() == \
        "require('RenderHistory').run()"


def test_render_history_rerenders_a_render_in_place_from_its_recipe(tmp_path):
    """The manager replaces the selected TIFF without adding a new catalog photo."""
    lua, prefs = make_runtime(tmp_path)
    photos = tmp_path / "photos"
    out = tmp_path / "out"
    photos.mkdir()
    out.mkdir()
    source = photos / "IMG_0001.CR3"
    source.write_bytes(b"fake raw")
    output = out / "IMG_0001_sf_kodak_portra_400.tif"
    output.write_text("old render", encoding="utf-8")
    recipe = {
        "format": "spektrafilm-lr-recipe", "version": 1,
        "created": "2025-01-01 10:00:00", "plugin": "0.4.0",
        "engine": "old-engine-commit",
        "engine_info": {"version": "0.3.0", "commit": "old-engine-commit"},
        "bridge": "0.4.0",
        "source": {"uuid": "uuid-source-1", "path": str(source)},
        "settings": {
            "film": "kodak_portra_400", "print": "", "inputMode": "raw",
            "inputTransform": "adobe_inverse", "autoExposure": "auto",
            "outputColorSpace": "ProPhoto RGB", "scale": 1, "stack": True,
            "rawWhiteBalance": "as_shot", "rawLensCorrection": False,
            "advanced": "", "values": {},
        },
    }
    (out / "IMG_0001_sf_kodak_portra_400.sfrecipe.json").write_text(
        json.dumps(recipe), encoding="utf-8")
    prefs.lastSettings = json.dumps({
        "values": {}, "film": "kodak_gold_200", "inputMode": "tiff",
        "outputMode": "original", "outputSubfolder": "spektrafilm",
        "outputCustomFolder": "", "exportJpeg": False, "renderProfile": "speed",
        "rerenderReplace": False, "stack": True,
    })
    script = """
        local J = require 'JSON'
        local baseImport = import
        local LrTasks = baseImport 'LrTasks'
        LrTasks.pcall = pcall
        local Runtime = require 'Runtime'
        local Welcome = require 'Welcome'
        local Recipe = require 'Recipe'

        local addedPhotos = {}
        local function photo(fields, props)
            local p = { props = props or {}, keywords = {} }
            function p:getRawMetadata(key) return fields[key] end
            function p:getPropertyForPlugin(plugin, key) return self.props[key] end
            function p:setPropertyForPlugin(plugin, key, value) self.props[key] = value end
            function p:addKeyword(keyword) self.keywords[#self.keywords + 1] = keyword.name end
            return p
        end
        local source = photo({ fileFormat = 'RAW', path = __SOURCE__, uuid = 'uuid-source-1' })
        local previous = photo({ fileFormat = 'TIFF', path = __OUTPUT__ })
        local catalog = {}
        function catalog:findPhotoByUuid(uuid)
            if uuid == 'uuid-source-1' then return source end
        end
        function catalog:findPhotoByPath(path)
            if path == __SOURCE__ then return source end
        end
        function catalog:addPhoto(path)
            addedPhotos[#addedPhotos + 1] = path
            return photo({ fileFormat = 'TIFF', path = path })
        end
        function catalog:withWriteAccessDo(name, fn) fn(); return 'ok' end
        function catalog:createKeyword(name) return { name = name } end
        function catalog:setSelectedPhotos() end

        local log = { confirms = 0, messages = {}, bezels = 0 }
        local dialogs = {
            confirm = function(title, body)
                log.confirms = log.confirms + 1
                log.confirmBody = tostring(body)
                return 'ok'
            end,
            message = function(title, body) log.messages[#log.messages + 1] = tostring(body) end,
            attachErrorDialogToFunctionContext = function() end,
            showBezel = function() log.bezels = log.bezels + 1 end,
        }
        local progress = { setCaption = function() end, setPortionComplete = function() end,
            done = function() end, isCanceled = function() return false end }
        local overrides = {
            LrDialogs = dialogs,
            LrApplication = { activeCatalog = function() return catalog end },
            LrFunctionContext = { callWithContext = function(name, fn)
                return fn({ addCleanupHandler = function() end }) end },
            LrProgressScope = setmetatable({}, { __call = function() return progress end }),
        }
        import = function(name)
            if overrides[name] ~= nil then return overrides[name] end
            return baseImport(name)
        end
        Welcome.maybeShow = function() return true end
        Runtime.isReady = function() return true end
        Runtime.profiles = function()
            return { films = { { id = 'kodak_portra_400', name = 'Kodak Portra 400' } }, prints = {} }
        end
        Runtime.runBridgeWithProgress = function(args, files)
            local jobs = Runtime.readJson(args[3])
            for _, job in ipairs(jobs.jobs) do Runtime.writeFile(job.output, 'new render') end
            Runtime.writeJson(files.result, {
                status = 'done',
                engine = { version = '0.3.4', commit = 'new-engine-commit',
                           compute = { backend = 'cpu' } },
                bridge = '0.4.0',
                results = { { id = '1', ok = true, compute = 'cpu' } },
            })
            return 0, ''
        end

        local recipe = Recipe.read(__OUTPUT__)
        require('RenderTask').rerenderFromRecipes({
            { photo = previous, path = __OUTPUT__, film = 'kodak_portra_400',
              filmName = 'Kodak Portra 400', settings = recipe.settings, recipe = recipe },
        })
        local updated = Recipe.read(__OUTPUT__)
        return J.encode({
            added = #addedPhotos,
            confirms = log.confirms,
            confirmBody = log.confirmBody or '',
            messages = log.messages,
            bezels = log.bezels,
            film = previous.props.sfFilm,
            sourceUuid = previous.props.sfSource,
            params = previous.props.sfParams or '',
            keywords = previous.keywords,
            engine = updated and updated.engine,
            version = updated and updated.engine_info and updated.engine_info.version,
            recipeSource = updated and updated.source.uuid,
            recipeVersion = updated and updated.version,
        })
    """.replace("__OUTPUT__", json.dumps(str(output))).replace(
        "__SOURCE__", json.dumps(str(source)))
    data = json.loads(lua.execute(script))
    assert data["added"] == 0
    assert data["confirms"] == 1
    assert "replaced in place" in data["confirmBody"]
    assert data["messages"] == [] and data["bezels"] == 1
    assert data["film"] == "kodak_portra_400"
    assert data["sourceUuid"] == "uuid-source-1"
    assert json.loads(data["params"])["film"] == "kodak_portra_400"
    assert data["keywords"] == ["Kodak Portra 400"]
    assert data["engine"] == "new-engine-commit"
    assert data["version"] == "0.3.4"
    assert data["recipeSource"] == "uuid-source-1"
    assert data["recipeVersion"] == 1
    assert output.read_text(encoding="utf-8") == "new render"
    assert sorted(p.name for p in out.iterdir()) == [
        "IMG_0001_sf_kodak_portra_400.sfrecipe.json",
        "IMG_0001_sf_kodak_portra_400.tif",
    ]


# Film Explorer categories, filters, favorites and Try -------------------------


def test_film_catalog_categories_filters_and_combined_results(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local J = require 'JSON'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local favorites = {
            kodak_portra_400 = true,
            ilford_hp5_plus = true,
            future_film = true,
        }
        local function ids(films)
            local out = {}
            for _, film in ipairs(films) do out[#out + 1] = film.id end
            return out
        end
        local all = C.results(catalog, { favorites = favorites })
        local cinema = C.results(catalog, { category = 'cinema', favorites = favorites })
        local filtered = C.results(catalog, {
            manufacturer = 'Kodak', type = 'color_negative', favorites = favorites,
        })
        local searched = C.results(catalog, { query = 'portra', favorites = favorites })
        local combined = C.results(catalog, {
            query = 'portra', category = 'color_negative',
            manufacturer = 'Kodak', favorites = favorites,
        })
        local favoriteResults = C.results(catalog, {
            category = 'favorites', favorites = favorites,
        })
        local favoriteFiltered = C.results(catalog, {
            manufacturer = 'Kodak', favorites = favorites,
        })
        local cinemaBw = C.results(catalog, {
            category = 'cinema', type = 'bw', favorites = favorites,
        })
        local labels = {}
        for _, category in ipairs(catalog.categories) do labels[category.id] = category.labels.en end
        return J.encode({
            total = all.total,
            counts = all.counts,
            cinemaCount = #cinema.films,
            cinemaIds = ids(cinema.films),
            cinemaBw = ids(cinemaBw.films),
            filteredCount = #filtered.films,
            filteredFavorites = filtered.counts.favorites,
            searchedCount = #searched.films,
            combinedIds = ids(combined.films),
            favoriteIds = ids(favoriteResults.films),
            favoriteCount = #favoriteResults.films,
            favoriteFiltered = favoriteFiltered.counts.favorites,
            fallback = C.results(catalog, { category = 'missing-category' }).category.id,
            labels = labels,
        })
    """))
    assert data["total"] == 35
    assert data["counts"] == {
        "all": 35, "color_negative": 14, "slide": 4, "bw": 17, "cinema": 6, "favorites": 2,
    }
    assert data["cinemaCount"] == 6
    assert data["cinemaIds"] == [
        "kodak_double_x_5222", "kodak_verita_200d", "kodak_vision3_200t",
        "kodak_vision3_250d", "kodak_vision3_500t", "kodak_vision3_50d",
    ]
    assert data["cinemaBw"] == ["kodak_double_x_5222"]
    assert data["filteredCount"] == 11
    assert data["filteredFavorites"] == 1
    assert data["searchedCount"] == 3
    assert data["combinedIds"] == ["kodak_portra_160", "kodak_portra_400", "kodak_portra_800"]
    assert data["favoriteIds"] == ["ilford_hp5_plus", "kodak_portra_400"]
    assert data["favoriteCount"] == 2
    assert data["favoriteFiltered"] == 1
    assert data["fallback"] == "all"
    assert data["labels"]["all"] == "All Films"
    assert data["labels"]["cinema"] == "Cinema"
    assert data["labels"]["favorites"] == "Favorites"


def test_film_catalog_sorts_numeric_iso_and_missing_values_last(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local J = require 'JSON'
        local function film(id, name, manufacturer, kind, iso, tags)
            local item = { id = id, name = name, type = kind, tags = tags,
                profiles = { { id = id, variant = 'base' } } }
            if manufacturer then item.manufacturer = manufacturer end
            if iso then item.iso = iso end
            return item
        end
        local catalog = C.decode(J.encode({
            format = C.FORMAT, format_version = 1,
            films = {
                film('alpha', 'Alpha', 'Acme', 'bw', 100, { 'bw' }),
                film('bravo', 'Bravo', 'Zed', 'color_negative', 400, { 'color_negative' }),
                film('charlie', 'Charlie', 'Mid', 'color_negative', nil, { 'color_negative' }),
                film('delta', 'Delta', 'Beta', 'slide', 100, { 'slide' }),
                film('echo', 'Echo', nil, 'bw', '~200', { 'bw' }),
            },
        }))
        local function ids(films)
            local out = {}
            for _, item in ipairs(films) do out[#out + 1] = item.id end
            return out
        end
        local facets = C.facets(catalog)
        local categoryIds = {}
        for _, category in ipairs(catalog.categories) do categoryIds[#categoryIds + 1] = category.id end
        return J.encode({
            isoAsc = ids(C.sortFilms(catalog.films, 'iso_asc')),
            isoDesc = ids(C.sortFilms(catalog.films, 'iso_desc')),
            manufacturer = ids(C.sortFilms(catalog.films, 'manufacturer')),
            nameDesc = ids(C.sortFilms(catalog.films, 'name_desc')),
            unknownSort = ids(C.sortFilms(catalog.films, 'unexpected')),
            makers = facets.manufacturers,
            types = facets.types,
            isos = facets.isos,
            makerAndType = ids(C.results(catalog, { manufacturer = 'Acme', type = 'bw' }).films),
            iso100 = ids(C.results(catalog, { iso = '100' }).films),
            iso100Bw = ids(C.results(catalog, { iso = '100', type = 'bw' }).films),
            categoryIds = categoryIds,
        })
    """))
    assert data["isoAsc"] == ["alpha", "delta", "bravo", "charlie", "echo"]
    assert data["isoDesc"] == ["bravo", "alpha", "delta", "charlie", "echo"]
    assert data["manufacturer"] == ["alpha", "delta", "charlie", "bravo", "echo"]
    assert data["nameDesc"] == ["echo", "delta", "charlie", "bravo", "alpha"]
    assert data["unknownSort"] == ["alpha", "bravo", "charlie", "delta", "echo"]
    assert data["makers"] == ["Acme", "Beta", "Mid", "Zed"]
    assert data["types"] == ["bw", "color_negative", "slide"]
    assert data["isos"] == ["100", "400", "~200"]
    assert data["makerAndType"] == ["alpha"]
    assert data["iso100"] == ["alpha", "delta"]
    assert data["iso100Bw"] == ["alpha"]
    # A catalog without category data still gets the two system categories.
    assert data["categoryIds"] == ["all", "favorites"]


def test_film_favorites_are_separate_atomic_and_keep_unknown_ids(tmp_path):
    lua, _ = make_runtime(tmp_path)
    first = json.loads(lua.execute("""
        local F = require 'FilmFavorites'
        local J = require 'JSON'
        local Runtime = require 'Runtime'
        local before, beforeErr = F.load()
        local favorites, loadErr = F.load()
        local added1 = F.toggle(favorites, 'kodak_portra_400')
        local added2 = F.toggle(favorites, 'future_film')
        local saved, saveErr = F.save(favorites)
        local text = Runtime.readFile(F.path())
        local reloaded, reloadErr = F.load()
        return J.encode({
            path = F.path(),
            before = #(before.ids),
            beforeErr = beforeErr or J.null,
            loadErr = loadErr or J.null,
            added1 = added1,
            added2 = added2,
            saved = saved == true,
            saveErr = saveErr or J.null,
            reloadErr = reloadErr or J.null,
            stored = reloaded.ids,
            text = text,
        })
    """))
    assert first["path"].endswith("/appData/spektrafilm-lr/film-explorer-favorites.json")
    assert "spektrafilm.lrplugin" not in first["path"]
    assert first["before"] == 0
    assert first["beforeErr"] is None and first["loadErr"] is None
    assert first["added1"] is True and first["added2"] is True
    assert first["saved"] is True and first["saveErr"] is None and first["reloadErr"] is None
    assert first["stored"] == {"kodak_portra_400": True, "future_film": True}
    stored = json.loads(first["text"])
    assert stored == {
        "format": "spektrafilm-lr-film-favorites",
        "format_version": 1,
        "film_ids": ["future_film", "kodak_portra_400"],
    }

    # A fresh Lua runtime represents a Lightroom restart. The file is shared.
    second_lua, _ = make_runtime(tmp_path)
    reloaded = json.loads(second_lua.execute("""
        local F = require 'FilmFavorites'
        local J = require 'JSON'
        local favorites, err = F.load()
        local removed = F.toggle(favorites, 'kodak_portra_400')
        local saved = F.save(favorites)
        return J.encode({
            ids = favorites.ids, err = err or J.null,
            removed = removed, known = F.isFavorite(favorites, 'future_film'),
            unknownStillThere = F.isFavorite(favorites, 'future_film'),
            saved = saved == true,
        })
    """))
    assert reloaded == {
        "ids": {"future_film": True}, "err": None, "removed": False,
        "known": True, "unknownStillThere": True, "saved": True,
    }
    third_lua, _ = make_runtime(tmp_path)
    final = json.loads(third_lua.execute("""
        local F = require 'FilmFavorites'
        local J = require 'JSON'
        local favorites, err = F.load()
        return J.encode({ ids = favorites.ids, err = err or J.null })
    """))
    assert final == {"ids": {"future_film": True}, "err": None}

    # An invalid file is reported and left untouched; it is not silently treated
    # as a valid empty list and then overwritten by the load.
    path = Path(first["path"])
    path.write_text('{"format": "wrong"}', encoding="utf-8")
    lua3, _ = make_runtime(tmp_path)
    invalid = json.loads(lua3.execute("""
        local F = require 'FilmFavorites'
        local J = require 'JSON'
        local favorites, err = F.load()
        local badJson = select(2, F.decode('{'))
        return J.encode({
            count = 0,
            error = type(err) == 'string' and err ~= '',
            badJson = type(badJson) == 'string' and badJson ~= '',
            ids = favorites.ids,
        })
    """))
    assert invalid["count"] == 0 and invalid["error"] and invalid["badJson"]
    assert invalid["ids"] in ({}, [])
    assert path.read_text(encoding="utf-8") == '{"format": "wrong"}'


def test_film_explorer_catalog_exposes_data_driven_categories_filters_and_stars(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local E = require 'FilmExplorer'
        local J = require 'JSON'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local favorites = {
            kodak_portra_400 = true, ilford_hp5_plus = true, future_film = true,
        }
        local facets = C.facets(catalog)
        local results = C.results(catalog, { favorites = favorites })
        local props = {}
        local actions = {}
        local view = E.catalogView(factory, props, {
            films = results.films, total = results.total, query = '',
            categories = catalog.categories, counts = results.counts,
            category = results.category, facets = facets, hasFilters = false,
            favoriteIds = favorites, onAction = function(action) actions[#actions + 1] = action end,
        })
        local radios, popups = {}, {}
        local details, filled, empty, thumbnails = 0, 0, 0, 0
        walkNodes(view, function(n)
            if n.kind == 'radio_button' then
                radios[#radios + 1] = {
                    title = n.args.title, checked = n.args.checked_value,
                    value = n.args.value.key, width = n.args.width,
                }
            elseif n.kind == 'popup_menu' then
                local items = {}
                for _, item in ipairs(n.args.items or {}) do
                    items[#items + 1] = { title = item.title, value = item.value }
                end
                local value = n.args.value
                popups[#popups + 1] = {
                    key = type(value) == 'table' and value.key or nil,
                    items = items, enabled = n.args.enabled,
                }
            elseif n.kind == 'push_button' then
                if n.args.title == 'Details' then details = details + 1 end
                if n.args.title == '★' then filled = filled + 1 end
                if n.args.title == '☆' then empty = empty + 1 end
            elseif n.kind == 'picture' and type(n.args.value) == 'string'
                    and n.args.value:find('/catalog-images/thumbs/', 1, true) then
                thumbnails = thumbnails + 1
            end
        end)
        local clear = findButton(view, 'Clear Filters')
        local withoutFilters = clear.args.enabled
        local viewWithFilters = E.catalogView(factory, props, {
            films = results.films, total = results.total, query = '',
            categories = catalog.categories, counts = results.counts,
            category = results.category, facets = facets, hasFilters = true,
            favoriteIds = favorites, onAction = function(action) actions[#actions + 1] = action end,
        })
        local clearWithFilters = findButton(viewWithFilters, 'Clear Filters')
        local withFilters = clearWithFilters.args.enabled
        clearWithFilters.args.action()
        local byKey = {}
        for _, popup in ipairs(popups) do byKey[popup.key] = popup end
        return J.encode({
            bindToProps = view.args.bind_to_object == props,
            cards = countNodes(view, 'group_box'),
            thumbnails = thumbnails,
            radios = radios,
            popups = byKey,
            details = details,
            filled = filled,
            empty = empty,
            withoutFilters = withoutFilters,
            withFilters = withFilters,
            actions = actions,
        })
    """))
    assert data["bindToProps"] is True
    assert data["cards"] == 35
    assert data["thumbnails"] == 35
    assert [r["title"] for r in data["radios"]] == [
        "All Films (35)", "Color Negative (14)", "Color Reversal / Slide (4)",
        "Black & White (17)", "Cinema (6)", "Favorites (2)",
    ]
    assert [r["checked"] for r in data["radios"]] == [
        "all", "color_negative", "slide", "bw", "cinema", "favorites",
    ]
    assert all(r["value"] == "category" for r in data["radios"])
    assert [p["key"] for p in [data["popups"][k] for k in (
        "manufacturer", "typeFilter", "isoFilter", "sort")]] == [
        "manufacturer", "typeFilter", "isoFilter", "sort",
    ]
    assert len(data["popups"]["manufacturer"]["items"]) == 6
    assert len(data["popups"]["typeFilter"]["items"]) == 4
    assert data["popups"]["typeFilter"]["items"][1] == {
        "title": "Black & white", "value": "bw"}
    assert len(data["popups"]["isoFilter"]["items"]) == 15
    assert data["popups"]["isoFilter"]["items"][0] == {"title": "All ISO", "value": ""}
    assert [item["title"] for item in data["popups"]["isoFilter"]["items"][1:]] == [
        "ISO 25", "ISO 50", "ISO 64", "ISO 80", "ISO 100", "ISO 125", "ISO 160",
        "ISO 200", "ISO 250", "ISO 400", "ISO 500", "ISO 800", "ISO 1600", "ISO 3200",
    ]
    assert data["popups"]["isoFilter"]["enabled"] is True
    assert [item["title"] for item in data["popups"]["sort"]["items"]] == [
        "Name A–Z", "Name Z–A", "Manufacturer A–Z", "ISO low to high", "ISO high to low",
    ]
    assert data["details"] == 35
    assert (data["filled"], data["empty"]) == (2, 33)
    assert data["withoutFilters"] is False
    assert data["withFilters"] is True
    assert data["actions"] == [{"type": "clearFilters"}]


def test_film_explorer_detail_has_favorite_and_try_actions(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local E = require 'FilmExplorer'
        local J = require 'JSON'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local film = C.find(catalog, 'kodak_portra_800')
        local props = { profile = 'kodak_portra_800_push2' }
        local actions = {}
        local view = E.detailView(factory, props, {
            film = film, isFavorite = true,
            onAction = function(action) actions[#actions + 1] = action end,
        })
        local tryButton = findButton(view, 'Try on Current Photo')
        local favoriteButton = findButton(view, 'Remove from favorites')
        tryButton.args.action()
        favoriteButton.args.action()
        local noProfile = {
            id = 'no_profile', name = 'No Profile Film', type = 'bw', tags = { 'bw' },
            profiles = {},
        }
        local emptyProps = { profile = '' }
        local noProfileView = E.detailView(factory, emptyProps, {
            film = noProfile, isFavorite = false,
            onAction = function() end,
        })
        return J.encode({
            tryEnabled = tryButton.args.enabled,
            favoriteEnabled = favoriteButton.args.enabled ~= false,
            disabledTry = findButton(noProfileView, 'Try on Current Photo').args.enabled,
            addFavorite = findButton(noProfileView, 'Add to favorites') ~= nil,
            actions = actions,
            scroller = findNode(view, 'scrolled_view') ~= nil,
        })
    """))
    assert data["tryEnabled"] is True
    assert data["favoriteEnabled"] is True
    assert data["disabledTry"] is False
    assert data["addFavorite"] is True
    assert data["scroller"] is True
    assert data["actions"] == [
        {"type": "try", "profileId": "kodak_portra_800_push2"},
        {"type": "favorite", "id": "kodak_portra_800", "value": False,
         "profileId": "kodak_portra_800_push2"},
    ]


def test_film_explorer_detail_shows_credited_samples_and_speed_notes(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local C = require 'FilmCatalog'
        local E = require 'FilmExplorer'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local portra = C.find(catalog, 'kodak_portra_400')
        local view = E.detailView(factory, { profile = 'kodak_portra_400' }, { film = portra })
        local samplePath
        walkNodes(view, function(n)
            if n.kind == 'picture' and type(n.args.value) == 'string'
                    and n.args.value:find('/catalog-images/', 1, true) then
                samplePath = n.args.value
            end
        end)
        local p3200 = C.find(catalog, 'kodak_t_max_p3200')
        local p3200View = E.detailView(factory, { profile = 'kodak_t_max_p3200' }, { film = p3200 })
        return J.encode({
            description = hasStatic(view, 'Film description'),
            characteristics = hasStatic(view, 'Film characteristics'),
            recommendedUse = hasStatic(view, 'Recommended use'),
            credit = hasStatic(view, 'Sample: cropped source photo by Adrinil Dennis, Pexels '
                .. '(Pexels License), rendered with Spektrafilm using the default profile.'),
            metadata = hasStatic(view, 'Kodak · Color negative · ISO 400 · C-41'),
            samplePath = samplePath or J.null,
            noSources = hasStatic(view, 'Sources'),
            noteHeading = hasStatic(p3200View, 'Notes'),
            noteText = hasStatic(p3200View,
                "The P in P3200 denotes push processing. Kodak's nominal speed is ISO 800, not ISO 3200; "
                .. 'the film must be developed for the exposure index used.'),
            p3200Metadata = hasStatic(p3200View,
                'Kodak · Black & white · ISO 800 · EI 3200 push · B&W negative'),
            p3200Credit = hasStatic(p3200View,
                'Sample: cropped source photo by Jonathan Cooper, Pexels (Pexels License), '
                .. 'rendered with Spektrafilm using the default profile.'),
        })
    """))
    assert data["description"] and data["characteristics"] and data["recommendedUse"]
    assert data["credit"]
    assert data["metadata"] is True
    assert data["samplePath"].endswith("/catalog-images/kodak_portra_400.jpg")
    assert data["noSources"] is False
    assert data["noteHeading"] and data["noteText"]
    assert data["p3200Metadata"] is True
    assert data["p3200Credit"]


def test_film_explorer_category_filters_and_sort_update_together(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local E = require 'FilmExplorer'
        local calls = {}
        local pendingResult
        LrDialogs.stopModalWithResult = function(_, result) pendingResult = result end
        LrDialogs.message = function() end
        LrDialogs.presentModalDialog = function(args)
            pendingResult = nil
            local index = #calls + 1
            local rec = {
                kind = 'catalog',
                cards = countNodes(args.contents, 'group_box'),
                category = latestProps.category,
                search = latestProps.search,
                manufacturer = latestProps.manufacturer,
                typeFilter = latestProps.typeFilter,
                isoFilter = latestProps.isoFilter,
                sort = latestProps.sort,
            }
            calls[index] = rec
            if index == 1 then
                latestProps:fire('category', 'cinema')
            elseif index == 2 then
                latestProps:fire('manufacturer', 'Kodak')
            elseif index == 3 then
                latestProps:fire('typeFilter', 'color_negative')
            elseif index == 4 then
                latestProps:fire('sort', 'name_desc')
            elseif index == 5 then
                findButton(args.contents, 'Clear Filters').args.action()
            else
                pendingResult = 'ok'
            end
            rec.result = pendingResult
            return pendingResult
        end
        E.run()
        return J.encode({ calls = calls })
    """))
    calls = data["calls"]
    assert len(calls) == 6
    assert (calls[0]["cards"], calls[0]["category"], calls[0]["sort"]) == (35, "all", "name_asc")
    assert (calls[1]["cards"], calls[1]["category"], calls[1]["manufacturer"]) == (6, "cinema", "")
    assert calls[2]["cards"] == 6 and calls[2]["manufacturer"] == "Kodak"
    assert calls[3]["cards"] == 5
    assert (calls[3]["category"], calls[3]["manufacturer"], calls[3]["typeFilter"]) == (
        "cinema", "Kodak", "color_negative")
    assert calls[4]["cards"] == 5 and calls[4]["sort"] == "name_desc"
    assert calls[5]["category"] == "cinema"
    assert calls[5]["search"] == ""
    assert calls[5]["manufacturer"] == "" and calls[5]["typeFilter"] == ""
    assert calls[5]["isoFilter"] == ""
    assert calls[5]["sort"] == "name_desc"
    assert calls[5]["cards"] == 6
    assert calls[5]["result"] == "ok"


def test_film_explorer_cards_toggle_and_persist_favorites(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local F = require 'FilmFavorites'
        local E = require 'FilmExplorer'
        local seeded = F.new()
        F.toggle(seeded, 'kodak_portra_400')
        F.toggle(seeded, 'future_film')
        assert(F.save(seeded) == true)
        local calls, messages = {}, 0
        local pendingResult
        LrDialogs.stopModalWithResult = function(_, result) pendingResult = result end
        LrDialogs.message = function() messages = messages + 1 end
        LrDialogs.presentModalDialog = function(args)
            pendingResult = nil
            local index = #calls + 1
            local rec = {
                cards = countNodes(args.contents, 'group_box'),
                filled = 0, empty = 0, category = latestProps.category,
            }
            walkNodes(args.contents, function(n)
                if n.kind == 'push_button' then
                    if n.args.title == '★' then rec.filled = rec.filled + 1 end
                    if n.args.title == '☆' then rec.empty = rec.empty + 1 end
                end
            end)
            calls[index] = rec
            if index == 1 then
                findButton(args.contents, '☆').args.action()
            elseif index == 2 then
                latestProps:fire('category', 'favorites')
            elseif index == 3 then
                findButton(args.contents, '★').args.action()
            else
                pendingResult = 'ok'
            end
            rec.result = pendingResult
            return pendingResult
        end
        E.run()
        local final, err = F.load()
        local ids = {}
        for id in pairs(final.ids) do ids[#ids + 1] = id end
        table.sort(ids)
        return J.encode({ calls = calls, ids = ids, loadError = err or J.null,
            messages = messages })
    """))
    calls = data["calls"]
    assert len(calls) == 4
    assert calls[0]["result"] == "other"
    assert (calls[0]["filled"], calls[0]["empty"], calls[0]["cards"]) == (1, 34, 35)
    assert (calls[1]["filled"], calls[1]["empty"], calls[1]["cards"]) == (2, 33, 35)
    assert calls[2]["category"] == "favorites" and calls[2]["cards"] == 2
    assert (calls[2]["filled"], calls[2]["empty"]) == (2, 0)
    assert calls[3]["category"] == "favorites" and calls[3]["cards"] == 1
    assert (calls[3]["filled"], calls[3]["empty"]) == (1, 0)
    assert calls[3]["result"] == "ok"
    assert data["ids"] == ["future_film", "kodak_portra_400"]
    assert data["loadError"] is None
    assert data["messages"] == 0


def test_film_explorer_try_closes_and_hands_the_selected_variant_to_the_callback(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local E = require 'FilmExplorer'
        local calls = {}
        local pendingResult
        LrDialogs.stopModalWithResult = function(_, result) pendingResult = result end
        LrDialogs.message = function() end
        LrDialogs.presentModalDialog = function(args)
            pendingResult = nil
            local index = #calls + 1
            local profilePopup
            walkNodes(args.contents, function(n)
                if n.kind == 'popup_menu' and n.args.value and n.args.value.key == 'profile' then
                    profilePopup = n
                end
            end)
            local rec = {
                kind = profilePopup and 'detail' or 'catalog',
                cards = countNodes(args.contents, 'group_box'),
                actionVerb = args.actionVerb,
                variants = {},
            }
            if profilePopup then
                for _, item in ipairs(profilePopup.args.items) do
                    rec.variants[#rec.variants + 1] = item.value
                end
            end
            calls[index] = rec
            if index == 1 then
                latestProps.search = 'portra 800'
                findButton(args.contents, 'Search').args.action()
            elseif index == 2 then
                findButton(args.contents, 'Details').args.action()
            elseif index == 3 then
                latestProps.profile = 'kodak_portra_800_push2'
                findButton(args.contents, 'Try on Current Photo').args.action()
            end
            rec.result = pendingResult
            return pendingResult
        end
        local tried
        E.run({ onTry = function(profileId) tried = profileId end })
        return J.encode({ calls = calls, tried = tried or J.null })
    """))
    calls = data["calls"]
    assert len(calls) == 3
    assert calls[0]["kind"] == "catalog" and calls[0]["cards"] == 35
    assert calls[1]["kind"] == "catalog" and calls[1]["cards"] == 1
    assert calls[2]["kind"] == "detail"
    assert calls[2]["actionVerb"] == "Back"
    assert calls[2]["variants"] == [
        "kodak_portra_800", "kodak_portra_800_push1", "kodak_portra_800_push2"]
    assert calls[2]["result"] == "other"
    assert data["tried"] == "kodak_portra_800_push2"


def test_film_explorer_web_link_carries_state_favorites_and_film(tmp_path):
    lua, _ = make_runtime(tmp_path)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local W = require 'FilmExplorerWeb'
        local favorites = {
            ids = { kodak_portra_400 = true, agfa_apx_100 = true, future_film = true },
        }
        local state = {
            query = '  portra 800 ', category = 'favorites',
            filters = { manufacturer = 'Kodak', type = 'color_negative', iso = '400' },
            sort = 'iso_desc',
        }
        local saved = W.path
        W.path = function() return '/definitely/missing/film-explorer_en.html' end
        local missingUrl, missingErr = W.open(state, favorites, nil)
        W.path = saved
        return J.encode({
            url = W.url(state, favorites, nil),
            fragment = W.fragment(state, favorites, 'kodak_portra_400'),
            plain = W.url({ query = '', category = 'all', filters = {}, sort = 'name_asc' },
                {}, nil),
            encoded = W.encode('Kodak C-41 & more'),
            missingUrl = missingUrl or J.null,
            missingErr = missingErr,
        })
    """))
    from urllib.parse import parse_qs, urlsplit

    parts = urlsplit(data["url"])
    assert parts.scheme == "file"
    assert parts.path.endswith("/help/film-explorer_en.html")
    assert parse_qs(parts.fragment, strict_parsing=True) == {
        "fav": ["agfa_apx_100,future_film,kodak_portra_400"],
        "q": ["portra 800"],
        "category": ["favorites"],
        "manufacturer": ["Kodak"],
        "type": ["color_negative"],
        "iso": ["400"],
        "sort": ["iso_desc"],
    }
    assert data["fragment"].endswith(
        "&sort=iso_desc&film=kodak_portra_400")
    assert data["plain"].endswith("/help/film-explorer_en.html")
    assert "#" not in data["plain"]
    assert data["encoded"] == "Kodak%20C-41%20%26%20more"
    assert data["missingUrl"] is None
    assert data["missingErr"] == "missing"


def test_film_explorer_exposes_the_html_link_in_catalog_and_detail(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local C = require 'FilmCatalog'
        local E = require 'FilmExplorer'
        local J = require 'JSON'
        local catalog = C.load(_PLUGIN.path .. '/film-catalog.json')
        local opened = {}
        local view = E.catalogView(factory, {}, {
            films = catalog.films, total = #catalog.films, query = '',
            onOpenHtml = function() opened[#opened + 1] = 'catalog' end,
        })
        local catalogButton = findButton(view, 'Open HTML version')
        catalogButton.args.action()
        local film = C.find(catalog, 'kodak_portra_400')
        local detail = E.detailView(factory, { profile = 'kodak_portra_400' }, {
            film = film,
            onOpenHtml = function() opened[#opened + 1] = 'detail' end,
        })
        local detailButton = findButton(detail, 'Open HTML version')
        detailButton.args.action()
        return J.encode({ opened = opened, catalog = catalogButton ~= nil,
            detail = detailButton ~= nil })
    """))
    assert data == {"opened": ["catalog", "detail"], "catalog": True, "detail": True}


def test_film_explorer_open_html_uses_the_current_query_and_favorites(tmp_path):
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local LrHttp = import 'LrHttp'
        local E = require 'FilmExplorer'
        local opened, messages, calls = {}, 0, {}
        LrHttp.openUrlInBrowser = function(url)
            opened[#opened + 1] = url
            return true
        end
        LrDialogs.message = function() messages = messages + 1 end
        local pendingResult
        LrDialogs.stopModalWithResult = function(_, result) pendingResult = result end
        LrDialogs.presentModalDialog = function(args)
            pendingResult = nil
            local index = #calls + 1
            calls[index] = { index = index }
            if index == 1 then
                latestProps.search = 'portra 800'
                findButton(args.contents, 'Search').args.action()
            elseif index == 2 then
                local card
                walkNodes(args.contents, function(n)
                    if not card and n.kind == 'group_box' then
                        for _, child in ipairs(n.args) do
                            if type(child) == 'table' and child.kind == 'static_text'
                                    and child.args.title == 'Kodak Portra 800' then card = n end
                        end
                    end
                end)
                findButton(card, '☆').args.action()
            elseif index == 3 then
                findButton(args.contents, 'Open HTML version').args.action()
                pendingResult = 'cancel'
            end
            calls[index].result = pendingResult
            return pendingResult
        end
        E.run()
        return J.encode({ opened = opened, messages = messages, calls = #calls })
    """))
    from urllib.parse import parse_qs, urlsplit

    assert data["calls"] == 3
    assert data["messages"] == 0
    parts = urlsplit(data["opened"][0])
    assert parts.scheme == "file"
    assert parts.path.endswith("/help/film-explorer_en.html")
    assert parse_qs(parts.fragment, strict_parsing=True) == {
        "fav": ["kodak_portra_800"], "q": ["portra 800"],
    }


def test_try_on_current_photo_preflights_then_opens_existing_render_dialog(tmp_path):
    lua, _ = make_runtime(tmp_path)
    original = tmp_path / "IMG_0001.CR3"
    original.write_bytes(b"fake raw")
    data = json.loads(lua.execute("""
        local J = require 'JSON'
        local LrDialogs = import 'LrDialogs'
        local LrApplication = import 'LrApplication'
        local messages = {}
        LrDialogs.message = function(title, body, style)
            messages[#messages + 1] = { title = title, body = body, style = style }
        end
        local renderCalls = {}
        package.loaded['Dialogs'] = {
            render = function(initial, info)
                renderCalls[#renderCalls + 1] = {
                    film = initial.film, print = initial.print, inputMode = initial.inputMode,
                    outputMode = initial.outputMode, scale = initial.scale, values = initial.values,
                    count = info.count, rawCount = info.rawCount,
                    hasPhoto = info.photo ~= nil, rawPath = info.rawPath,
                }
                -- Simulate the user cancelling the render dialog.
                return nil
            end,
        }
        local RT = require 'RenderTask'
        local Params = require 'Params'
        local Runtime = require 'Runtime'
        local prefs = import('LrPrefs').prefsForPlugin()
        Params.save({
            film = 'kodak_portra_400', print = 'kodak_endura_premier',
            inputMode = 'raw', outputMode = 'subfolder', scale = 0.75,
            values = { ['film_render.grain.active'] = false },
        })
        local ensureCalls = 0
        RT.ensureRuntime = function() ensureCalls = ensureCalls + 1; return true end
        local profiles = { { id = 'kodak_portra_800_push2', name = 'Kodak Portra 800 (Push 2)' } }
        Runtime.profiles = function() return { films = profiles, prints = {} } end
        local photos = {}
        local function photo(format)
            return { getRawMetadata = function(self, key)
                if key == 'fileFormat' then return format end
                if key == 'path' then return __ORIGINAL__ end
                return nil
            end }
        end
        local function setPhotos(list)
            photos = list
            LrApplication.activeCatalog = function()
                return { getTargetPhotos = function() return photos end }
            end
        end

        setPhotos({})
        RT.tryFilm('kodak_portra_800_push2')
        setPhotos({ photo('RAW'), photo('RAW') })
        RT.tryFilm('kodak_portra_800_push2')
        setPhotos({ photo('VIDEO') })
        RT.tryFilm('kodak_portra_800_push2')
        local ensureAfterGating = ensureCalls

        setPhotos({ photo('RAW') })
        profiles = {}
        RT.tryFilm('kodak_portra_800_push2')

        Runtime.profiles = function() return nil, 'profile failure' end
        RT.tryFilm('kodak_portra_800_push2')

        profiles = { { id = 'kodak_portra_800_push2', name = 'Kodak Portra 800 (Push 2)' } }
        Runtime.profiles = function() return { films = profiles, prints = {} } end
        RT.tryFilm('kodak_portra_800_push2')

        local saved = Params.load()
        return J.encode({
            messages = messages,
            ensureAfterGating = ensureAfterGating,
            ensureCalls = ensureCalls,
            renderCalls = renderCalls,
            stillSavedFilm = saved.film,
            dialogMessages = #messages,
        })
    """.replace("__ORIGINAL__", json.dumps(str(original)))))
    messages = data["messages"]
    assert [message["style"] for message in messages] == [
        "info", "info", "warning", "warning", "critical",
    ]
    assert messages[0]["body"] == "Select exactly one photo before using Try on Current Photo."
    assert messages[1]["body"] == messages[0]["body"]
    assert messages[2]["body"] == "Videos cannot be rendered. Select a photo instead."
    assert messages[3]["body"].startswith("The selected film variant has no available Spektrafilm profile.")
    assert messages[4]["body"] == "Could not load the film profiles.\n\nprofile failure"
    assert data["ensureAfterGating"] == 0
    assert data["ensureCalls"] == 3
    # Selection and profile checks gate the handoff; there is no file write
    # before the existing render dialog is confirmed.
    assert len(data["renderCalls"]) == 1
    call = data["renderCalls"][0]
    assert call["film"] == "kodak_portra_800_push2"
    assert call["print"] == "kodak_endura_premier"
    assert call["inputMode"] == "raw" and call["outputMode"] == "subfolder"
    assert call["scale"] == 0.75
    assert call["values"] == {"film_render.grain.active": False}
    assert call["count"] == 1 and call["rawCount"] == 1
    assert call["hasPhoto"] is True
    assert call["rawPath"] == str(original)
    assert data["stillSavedFilm"] == "kodak_portra_400"
    assert data["dialogMessages"] == 5


def test_render_history_scans_the_catalog_inside_an_async_task(tmp_path):
    """LrCatalog:getAllPhotos may only wait for the catalog inside a task."""
    lua, _ = make_runtime(tmp_path)
    lua.execute(FILM_EXPLORER_UI_PRELUDE)
    data = json.loads(lua.execute("""
        local LrTasks = import 'LrTasks'
        LrTasks.pcall = pcall
        local J = require 'JSON'
        local H = require 'RenderHistory'
        local LrDialogs = import 'LrDialogs'
        local LrApplication = import 'LrApplication'
        local inTask = false
        LrTasks.startAsyncTask = function(fn, ...)
            local was = inTask
            inTask = true
            local ok, err = pcall(fn, ...)
            inTask = was
            if not ok then error(err) end
        end
        local photo = { localIdentifier = 'p1', props = { sfFilm = 'kodak_portra_400' } }
        function photo:getRawMetadata(key)
            if key == 'path' then return '/out/IMG_0001_sf_kodak_portra_400.tif' end
            if key == 'isVirtualCopy' then return false end
            return nil
        end
        function photo:getPropertyForPlugin(plugin, key) return self.props[key] end
        local catalog = {}
        function catalog:getAllPhotos()
            if not inTask then error('We can only wait from within a task') end
            return { photo }
        end
        LrApplication.activeCatalog = function() return catalog end
        H.currentEngine = function() return { commit = '5d14af4e3b16', version = '0.3.4' } end
        local calls = {}
        LrDialogs.stopModalWithResult = function() end
        LrDialogs.message = function(title, body) calls.message = tostring(body) end
        LrDialogs.presentModalDialog = function(args)
            calls.rows = countNodes(args.contents, 'scrolled_view')
            calls.hasTitle = hasStatic(args.contents, 'Rendered photos')
            calls.hasFilm = hasStatic(args.contents, 'kodak_portra_400')
            calls.hasNoRecipe = hasStatic(args.contents, 'No recipe')
            return 'ok'
        end
        H.run()
        return J.encode(calls)
    """))
    assert data["rows"] == 1
    assert data["hasTitle"] and data["hasFilm"]
    assert data["hasNoRecipe"]
    assert "message" not in data

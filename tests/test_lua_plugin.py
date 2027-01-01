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
    assert raw["plugin"] == "0.4.0"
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


def test_sample_sheet_dialog_strings_exist_in_hungarian(tmp_path):
    lua, prefs = make_runtime(tmp_path)
    prefs.uiLanguage = "hu"
    title = lua.eval("function() return require('I18n').t('samples.title') end")()
    assert "Mintaképek" in title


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
        {"title": "spektrafilm", "synopsis": "Version 0.4.0"},
        {"title": "Profile Packs", "synopsis": "18 profiles"},
        {"title": "Spektrafilm Engine", "synopsis": "Ready"},
        {"title": "GPU Acceleration", "synopsis": "Apple MLX · NVIDIA CUDA"},
        {"title": "Advanced Configuration", "synopsis": "Optional overrides"},
        {"title": "Plugin Information", "synopsis": "Version 0.4.0"},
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
    assert any(s["text"] == "spektrafilm for Lightroom v0.4.0"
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
            initialProfile = props.renderProfile, initialLang = props.lang }
        local function label(value)
            if type(value) == 'table' and value.transform then
                return value.transform(value.key == 'lang' and 'en' or value.key)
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


def test_welcome_window_has_language_render_profile_and_setup_controls(tmp_path):
    data = _welcome_ui(tmp_path, ready=False, mode="on")
    ui = data["ui"]
    assert ui["result"] == "setup"
    assert ui["title"] == "spektrafilm for Lightroom v0.4.0"
    assert ui["actionVerb"] == "Get started with setup"
    assert ui["cancelVerb"] == "Close"
    assert ui["checkboxes"] == 0
    assert "Set up film engine now" in ui["buttons"]
    assert "Open help" in ui["buttons"]
    assert ui["stopped"] == "setup"
    assert ui["initialProfile"] == "balanced"
    assert ui["initialLang"] == "en"
    assert "Film engine: setup required" in ui["statics"]
    popups = {popup["key"]: popup for popup in ui["popups"]}
    assert [item["value"] for item in popups["lang"]["items"]] == ["en", "hu"]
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

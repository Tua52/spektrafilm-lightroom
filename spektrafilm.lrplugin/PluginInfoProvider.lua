--[[ Plug-in Manager section: language, help, runtime status and expert settings. ]]

local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrPrefs = import 'LrPrefs'
local LrProgressScope = import 'LrProgressScope'
local LrShell = import 'LrShell'
local LrTasks = import 'LrTasks'
local LrView = import 'LrView'

local Help = require 'Help'
local I18n = require 'I18n'
local Runtime = require 'Runtime'
local Welcome = require 'Welcome'

local T = I18n.t
local bind = LrView.bind
local share = LrView.share

local PREF_KEYS = { 'pythonPath', 'uvPath', 'spektrafilmSource' }

-- Asks the installed Python bridge which spektrafilm is actually in use.
-- This can take a moment, so it runs asynchronously and updates the bound props.
local function refreshInstalled(props)
    LrTasks.startAsyncTask(function()
        local data = Runtime.callBridge({ 'doctor' })
        local version = data and data.spektrafilm
        if version ~= nil and tostring(version) ~= '' then
            props.spektrafilmInstalledText = T('src.actual', tostring(version))
            props.spektrafilmLoadedPath = type(data.spektrafilm_path) == 'string' and data.spektrafilm_path or ''
        else
            props.spektrafilmInstalledText = T('src.unknown')
            props.spektrafilmLoadedPath = ''
        end
    end)
end

local function startDialog(props)
    local prefs = LrPrefs.prefsForPlugin()
    for _, k in ipairs(PREF_KEYS) do props[k] = prefs[k] or '' end
    -- Default to English and normalize a missing/invalid stored language.
    prefs.uiLanguage = I18n.lang()
    props.spektrafilmInstalledText = T('src.checking')
    props.spektrafilmLoadedPath = ''
    refreshInstalled(props)
end

local function endDialog(props)
    local prefs = LrPrefs.prefsForPlugin()
    for _, k in ipairs(PREF_KEYS) do
        local v = props[k]
        prefs[k] = (v and v ~= '') and v or nil
    end
end

local function runSetup()
    LrTasks.startAsyncTask(function()
        LrFunctionContext.callWithContext('spektrafilm setup', function(context)
            local progress = LrProgressScope { title = T('setup.progress'), functionContext = context }
            local ok, msg = Runtime.setup(progress)
            progress:done()
            LrDialogs.message(ok and T('setup.ready.title') or T('setup.failed'), msg, ok and 'info' or 'critical')
        end)
    end)
end

local function describeSource(value)
    value = value or ''
    if value == '' then return T('src.pinned', Runtime.SPEKTRAFILM_COMMIT:sub(1, 7)) end
    local dir = Runtime.localSourceDir(value)
    if dir then return T('src.local', dir) end
    return T('src.custom', value)
end

local function revealButtonTitle()
    if Runtime.isWindows() then return T('src.revealExplorer') end
    return T('src.revealFinder')
end

-- Saves the source immediately (setup reads the pref) and offers to reinstall.
local function applySource(props, value)
    props.spektrafilmSource = value
    LrPrefs.prefsForPlugin().spektrafilmSource = (value ~= '') and value or nil
    if LrDialogs.confirm(T('src.applyTitle'), T('src.applyMsg'), T('src.applyOk'), T('src.applyLater')) == 'ok' then
        runSetup()
    end
end

local function browseSource(props)
    LrTasks.startAsyncTask(function()
        local start = Runtime.localSourceDir(props.spektrafilmSource or '')
        local chosen = LrDialogs.runOpenPanel {
            title = T('src.browseTitle'),
            canChooseFiles = false,
            canChooseDirectories = true,
            allowsMultipleSelection = false,
            initialDirectory = start,
        }
        if not chosen or not chosen[1] then return end
        local dir = chosen[1]
        local ok, err = Runtime.validateSourceDir(dir)
        if not ok then
            LrDialogs.message('spektrafilm', err, 'warning')
            return
        end
        applySource(props, '-e ' .. dir)
    end)
end

local function sectionsForTopOfDialog(f, props)
    local function row(key, prop)
        return f:row {
            bind_to_object = props,
            f:static_text { title = T(key), width = share('sf_pm_label'), alignment = 'right' },
            f:edit_field {
                value = bind(prop), width_in_chars = 50,
                placeholder_string = T(key .. '.ph'), tooltip = T(key .. '.tip'),
            },
        }
    end
    return {
        {
            title = 'spektrafilm',
            synopsis = Runtime.isReady() and T('pm.ready') or T('pm.missing'),
            Help.headerRow(f, props, nil, { settingsHelp = true }),
            f:static_text { title = T('pm.about'), fill_horizontal = 1 },
            f:static_text { title = T('pm.folder', Runtime.dataDir()), fill_horizontal = 1 },
            f:row {
                f:push_button { title = T('pm.welcome'), tooltip = T('pm.welcome.tip'), action = function()
                    LrTasks.startAsyncTask(function() Welcome.show() end)
                end },
                f:push_button { title = T('pm.setup'), tooltip = T('pm.setup.tip'), action = runSetup },
                f:push_button { title = T('pm.openRuntime'), tooltip = T('pm.openRuntime.tip'),
                    action = function() LrShell.revealInShell(Runtime.dataDir()) end },
                f:push_button { title = T('pm.openLogs'), tooltip = T('pm.openLogs.tip'),
                    action = function() LrShell.revealInShell(Runtime.logDir()) end },
            },
            f:separator { fill_horizontal = 1 },
            f:static_text { title = T('src.heading'), font = '<system/bold>' },
            f:static_text {
                title = bind {
                    key = 'spektrafilmInstalledText',
                    bind_to_object = props,
                },
                fill_horizontal = 1,
            },
            f:row {
                f:static_text {
                    title = bind {
                        key = 'spektrafilmLoadedPath',
                        bind_to_object = props,
                        transform = function(v)
                            if v and v ~= '' then return T('src.loadedFrom', v) end
                            return ''
                        end,
                    },
                    fill_horizontal = 1,
                },
                f:push_button {
                    title = revealButtonTitle(),
                    tooltip = T('src.reveal.tip'),
                    enabled = bind {
                        key = 'spektrafilmLoadedPath',
                        bind_to_object = props,
                        transform = function(v) return v ~= nil and v ~= '' end,
                    },
                    action = function()
                        local dir = props.spektrafilmLoadedPath
                        if dir and dir ~= '' then LrShell.revealInShell(dir) end
                    end,
                },
            },
            f:static_text {
                title = bind {
                    key = 'spektrafilmSource',
                    bind_to_object = props,
                    transform = function(v) return T('src.selected', describeSource(v)) end,
                },
                fill_horizontal = 1,
            },
            f:static_text { title = T('src.explain'), fill_horizontal = 1, height_in_lines = 3 },
            f:row {
                f:push_button { title = T('src.browse'), tooltip = T('src.browse.tip'),
                    action = function() browseSource(props) end },
                f:push_button { title = T('src.usePinned'), tooltip = T('src.usePinned.tip'),
                    action = function() LrTasks.startAsyncTask(function() applySource(props, '') end) end },
            },
            f:separator { fill_horizontal = 1 },
            f:static_text { title = T('pm.expert') },
            row('pm.python', 'pythonPath'),
            row('pm.uv', 'uvPath'),
            row('pm.source', 'spektrafilmSource'),
        },
    }
end

return {
    startDialog = startDialog,
    endDialog = endDialog,
    sectionsForTopOfDialog = sectionsForTopOfDialog,
}

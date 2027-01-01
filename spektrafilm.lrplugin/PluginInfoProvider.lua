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
local Version = require 'Version'
local Welcome = require 'Welcome'

local T = I18n.t
local bind = LrView.bind

local PREF_KEYS = { 'pythonPath', 'uvPath', 'spektrafilmSource', 'offlineBundle' }
local ZERO_WIDTH_SPACE = '\226\128\139'
local PROGRESS_BAR_WIDTH = 24
local setupInProgress = false

--[[ File-system paths are often one unbroken token. Insert invisible break
     opportunities after separators for display only; tooltips and actions keep
     the original path. ]]
local function softWrapPath(value)
    if not value or value == '' then return '' end
    return (tostring(value):gsub('([/\\_%.:%-])', '%1' .. ZERO_WIDTH_SPACE))
end

--[[ The engine button follows the runtime state. Before a usable managed
     environment exists it offers a first-time Setup; afterwards it offers a
     Repair. Both run the same complete installation in Runtime.setup. ]]
local function refreshSetupAction(props)
    local ready = Runtime.isReady()
    props.setupActionLabel = ready and T('pm.setup.repair') or T('pm.setup.install')
    props.setupActionTip = ready and T('pm.setup.repair.tip') or T('pm.setup.install.tip')
    props.engineStatusText = ready and T('src.status.ready') or T('src.status.missing')
end

-- Text progress bar for the Plug-in Manager. The native LrProgressScope sits in
-- the main window and can be hidden behind the open manager dialog, so the same
-- steps are also shown inside the engine section.
local function progressBar(fraction)
    fraction = tonumber(fraction) or 0
    if fraction < 0 then fraction = 0 end
    if fraction > 1 then fraction = 1 end
    local filled = math.floor(fraction * PROGRESS_BAR_WIDTH + 0.5)
    return '[' .. string.rep('█', filled) .. string.rep('░', PROGRESS_BAR_WIDTH - filled)
        .. '] ' .. string.format('%d%%', math.floor(fraction * 100 + 0.5))
end

--[[ Accepts the same calls as LrProgressScope, forwards them to the native
     indicator and mirrors them into the dialog's bound properties. ]]
local function setupReporter(progress, props)
    local reporter = {}
    function reporter:setCaption(text)
        if progress then progress:setCaption(text) end
        props.setupStatusText = text or ''
    end
    function reporter:setPortionComplete(done, total)
        if progress then progress:setPortionComplete(done, total) end
        if total and total > 0 then props.setupProgressText = progressBar(done / total) end
    end
    return reporter
end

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
        local gpu = nil
        if type(data) == 'table' then
            gpu = type(data.compute) == 'table' and data.compute
                or (type(data.gpu) == 'table' and data.gpu or nil)
        end
        if not gpu then
            props.gpuStatusText = ''
        elseif gpu.available and gpu.backend then
            local backend = tostring(gpu.backend):lower()
            local label = backend == 'cupy' and 'CUDA' or backend:upper()
            props.gpuStatusText = T('pm.gpu.ready', label)
        elseif not data.gpu_supported then
            props.gpuStatusText = T('pm.gpu.unsupported')
        elseif gpu.requested then
            props.gpuStatusText = T('pm.gpu.missing')
        else
            props.gpuStatusText = T('pm.gpu.off')
        end
    end)
end

local function startDialog(props)
    local prefs = LrPrefs.prefsForPlugin()
    for _, k in ipairs(PREF_KEYS) do props[k] = prefs[k] or '' end
    -- The black & white profile pack is on by default; only a stored false turns it off.
    props.bwProfilePack = prefs.bwProfilePack ~= false
    props.gpuAcceleration = prefs.gpuAcceleration ~= false
    props.gpuStatusText = ''
    props.welcomeMode = Welcome.mode()
    -- Default to English and normalize a missing/invalid stored language.
    prefs.uiLanguage = I18n.lang()
    props.spektrafilmInstalledText = T('src.checking')
    props.spektrafilmLoadedPath = ''
    props.setupRunning = false
    props.setupStatusText = ''
    props.setupProgressText = ''
    refreshSetupAction(props)
    refreshInstalled(props)
end

local function endDialog(props)
    local prefs = LrPrefs.prefsForPlugin()
    local bwProfilePack = props.bwProfilePack ~= false
    if (prefs.bwProfilePack ~= false) ~= bwProfilePack then
        Runtime.clearProfileCache()
    end
    prefs.bwProfilePack = bwProfilePack
    prefs.gpuAcceleration = props.gpuAcceleration ~= false
    Welcome.setMode(props.welcomeMode)
    for _, k in ipairs(PREF_KEYS) do
        local v = props[k]
        prefs[k] = (v and v ~= '') and v or nil
    end
end

local function runSetup(props)
    if setupInProgress then return end
    setupInProgress = true
    props.setupRunning = true
    props.setupStatusText = T('setup.starting')
    props.setupProgressText = progressBar(0)
    LrTasks.startAsyncTask(function()
        -- LrTasks.pcall is yield-safe; plain pcall would break in Lightroom when
        -- the setup task yields while a command or dialog is open.
        local ran, err = LrTasks.pcall(function()
            LrFunctionContext.callWithContext('spektrafilm setup', function(context)
                local progress = LrProgressScope { title = T('setup.progress'), functionContext = context }
                local ok, msg = Runtime.setup(setupReporter(progress, props))
                progress:done()
                props.setupRunning = false
                props.setupStatusText = ''
                props.setupProgressText = ''
                refreshSetupAction(props)
                LrDialogs.message(ok and T('setup.ready.title') or T('setup.failed'), msg,
                    ok and 'info' or 'critical')
                if ok then refreshInstalled(props) end
            end)
        end)
        setupInProgress = false
        if not ran then
            props.setupRunning = false
            props.setupStatusText = ''
            props.setupProgressText = ''
            LrDialogs.message(T('setup.failed'), tostring(err), 'critical')
        end
    end)
end

local function describeSource(value)
    value = value or ''
    if value == '' then return T('src.pinned', Runtime.SPEKTRAFILM_COMMIT:sub(1, 7)) end
    local dir = Runtime.localSourceDir(value)
    if dir then return T('src.local', softWrapPath(dir)) end
    return T('src.custom', softWrapPath(value))
end

local function revealButtonTitle()
    if Runtime.isWindows() then return T('src.revealExplorer') end
    return T('src.revealFinder')
end

-- Saves the source immediately (setup reads the pref) and offers to reinstall.
local function applySource(props, value)
    props.spektrafilmSource = value
    LrPrefs.prefsForPlugin().spektrafilmSource = (value ~= '') and value or nil
    refreshSetupAction(props)
    if LrDialogs.confirm(T('src.applyTitle'), T('src.applyMsg'), T('src.applyOk'), T('src.applyLater')) == 'ok' then
        runSetup(props)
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

--[[ Stacked label and full-width input. Unlike a fixed label/field row this keeps
     long labels and fields inside the section when the Plug-in Manager is narrow. ]]
local function settingField(f, props, key, prop)
    return f:column {
        bind_to_object = props,
        fill_horizontal = 1,
        spacing = 2,
        f:static_text {
            title = T(key),
            tooltip = T(key .. '.tip'),
            fill_horizontal = 1,
            width_in_chars = 36,
            height_in_lines = -1,
        },
        f:edit_field {
            value = bind { key = prop, bind_to_object = props },
            fill_horizontal = 1,
            width_in_chars = 36,
            placeholder_string = T(key .. '.ph'),
            tooltip = T(key .. '.tip'),
        },
    }
end

--[[ A folder label above a wrapping path, with its reveal action kept on the same
     row. The path is free to wrap while the button retains its intrinsic width. ]]
local function folderBlock(f, labelKey, path, tooltipKey, reveal)
    return f:column {
        fill_horizontal = 1,
        spacing = 2,
        f:static_text {
            title = T(labelKey),
            font = '<system/bold>',
            fill_horizontal = 1,
            width_in_chars = 36,
            height_in_lines = -1,
        },
        f:row {
            fill_horizontal = 1,
            spacing = f:control_spacing(),
            f:static_text {
                title = softWrapPath(path),
                font = '<system/small>',
                tooltip = path,
                fill_horizontal = 1,
                width_in_chars = 22,
                height_in_lines = -1,
            },
            f:push_button {
                title = revealButtonTitle(),
                tooltip = T(tooltipKey),
                action = reveal,
            },
        },
    }
end

local function sectionsForTopOfDialog(f, props)
    if props.setupActionLabel == nil then refreshSetupAction(props) end

    return {
        {
            title = 'spektrafilm',
            synopsis = T('pm.header.synopsis', Version.number()),
            Help.settingsHeader(f, props),
        },
        {
            title = T('pm.section.packs'),
            synopsis = T('pm.packs.count'),
            f:column {
                bind_to_object = props,
                fill_horizontal = 1,
                spacing = f:control_spacing() + 2,
                f:row {
                    fill_horizontal = 1,
                    spacing = f:control_spacing(),
                    f:static_text {
                        title = T('pm.packs.bw'),
                        font = '<system/bold>',
                        fill_horizontal = 1,
                        width_in_chars = 30,
                        height_in_lines = -1,
                    },
                    f:static_text {
                        title = bind {
                            key = 'bwProfilePack',
                            bind_to_object = props,
                            transform = function(v)
                                return v and T('pm.packs.enabled') or T('pm.packs.disabled')
                            end,
                        },
                        font = '<system/bold>',
                    },
                },
                f:static_text {
                    title = T('pm.packs.summary'),
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:checkbox {
                    title = T('pm.packs.enable'),
                    value = bind { key = 'bwProfilePack', bind_to_object = props },
                    tooltip = T('pm.packs.bw.tip'),
                },
                f:static_text {
                    title = T('pm.packs.bw.detail'),
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
            },
        },
        {
            title = T('pm.section.engine'),
            -- A section synopsis is not part of the view hierarchy, so its bound
            -- table must be named explicitly for the header to follow readiness.
            synopsis = bind { key = 'engineStatusText', bind_to_object = props },
            f:column {
                bind_to_object = props,
                fill_horizontal = 1,
                spacing = f:control_spacing() + 2,
                f:row {
                    fill_horizontal = 1,
                    spacing = f:control_spacing(),
                    f:static_text {
                        title = bind { key = 'spektrafilmInstalledText', bind_to_object = props },
                        font = '<system/bold>',
                        fill_horizontal = 1,
                        width_in_chars = 30,
                        height_in_lines = -1,
                    },
                    f:static_text {
                        title = bind { key = 'engineStatusText', bind_to_object = props },
                        font = '<system/bold>',
                    },
                },
                f:row {
                    fill_horizontal = 1,
                    spacing = f:control_spacing(),
                    f:static_text {
                        title = bind {
                            key = 'spektrafilmLoadedPath',
                            bind_to_object = props,
                            transform = function(v)
                                if v and v ~= '' then return T('src.loadedFrom', softWrapPath(v)) end
                                return ''
                            end,
                        },
                        font = '<system/small>',
                        fill_horizontal = 1,
                        width_in_chars = 22,
                        height_in_lines = -1,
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
                f:row {
                    f:push_button {
                        title = bind { key = 'setupActionLabel', bind_to_object = props },
                        tooltip = bind { key = 'setupActionTip', bind_to_object = props },
                        enabled = bind {
                            key = 'setupRunning',
                            bind_to_object = props,
                            transform = function(running) return not running end,
                        },
                        action = function() runSetup(props) end,
                    },
                },
                f:column {
                    bind_to_object = props,
                    fill_horizontal = 1,
                    spacing = 2,
                    visible = bind { key = 'setupRunning', bind_to_object = props },
                    f:static_text {
                        title = bind { key = 'setupStatusText', bind_to_object = props },
                        fill_horizontal = 1,
                        width_in_chars = 44,
                        height_in_lines = -1,
                    },
                    f:static_text {
                        title = bind { key = 'setupProgressText', bind_to_object = props },
                        font = '<system/small>',
                        fill_horizontal = 1,
                        width_in_chars = 44,
                        height_in_lines = -1,
                    },
                },
                f:separator { fill_horizontal = 1 },
                f:static_text {
                    title = T('pm.source.heading'),
                    font = '<system/bold>',
                    fill_horizontal = 1,
                    width_in_chars = 36,
                    height_in_lines = -1,
                },
                f:static_text {
                    title = bind {
                        key = 'spektrafilmSource',
                        bind_to_object = props,
                        transform = function(v) return T('src.selected', describeSource(v)) end,
                    },
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:static_text {
                    title = T('src.explain'),
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:row {
                    spacing = f:control_spacing(),
                    f:push_button { title = T('src.browse'), tooltip = T('src.browse.tip'),
                        action = function() browseSource(props) end },
                    f:push_button { title = T('src.usePinned'), tooltip = T('src.usePinned.tip'),
                        action = function() LrTasks.startAsyncTask(function() applySource(props, '') end) end },
                },
            },
        },
        {
            title = T('pm.section.gpu'),
            synopsis = T('pm.gpu.synopsis'),
            f:column {
                bind_to_object = props,
                fill_horizontal = 1,
                spacing = f:control_spacing() + 2,
                f:checkbox {
                    title = T('pm.gpu.enable'),
                    value = bind { key = 'gpuAcceleration', bind_to_object = props },
                    tooltip = T('pm.gpu.enable.tip'),
                },
                f:static_text {
                    title = bind { key = 'gpuStatusText', bind_to_object = props },
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:static_text {
                    title = T('pm.gpu.detail'),
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
            },
        },
        {
            title = T('pm.section.advanced'),
            synopsis = T('pm.advanced.synopsis'),
            f:column {
                bind_to_object = props,
                fill_horizontal = 1,
                spacing = f:control_spacing() + 2,
                f:static_text {
                    title = T('pm.expert'),
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                settingField(f, props, 'pm.python', 'pythonPath'),
                settingField(f, props, 'pm.uv', 'uvPath'),
                settingField(f, props, 'pm.source', 'spektrafilmSource'),
                settingField(f, props, 'pm.offline', 'offlineBundle'),
            },
        },
        {
            title = T('pm.section.info'),
            synopsis = T('pm.info.synopsis', Version.number()),
            f:column {
                bind_to_object = props,
                fill_horizontal = 1,
                spacing = f:control_spacing() + 2,
                f:static_text {
                    title = T('pm.about'),
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:static_text {
                    title = T('pm.info.version', Version.number()),
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:separator { fill_horizontal = 1 },
                folderBlock(f, 'pm.info.pluginFolder', _PLUGIN.path, 'pm.info.pluginReveal.tip',
                    function() LrShell.revealInShell(_PLUGIN.path) end),
                folderBlock(f, 'pm.info.runtimeFolder', Runtime.dataDir(), 'pm.info.runtimeReveal.tip',
                    function() LrShell.revealInShell(Runtime.dataDir()) end),
                f:separator { fill_horizontal = 1 },
                f:static_text {
                    title = T('pm.welcome.heading'),
                    font = '<system/bold>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:row {
                    fill_horizontal = 1,
                    spacing = f:control_spacing(),
                    f:static_text {
                        title = T('pm.welcome.mode'),
                        tooltip = T('pm.welcome.mode.tip'),
                    },
                    f:popup_menu {
                        value = bind { key = 'welcomeMode', bind_to_object = props },
                        items = Welcome.modeItems(),
                        tooltip = T('pm.welcome.mode.tip'),
                    },
                },
                f:static_text {
                    title = T('pm.welcome.mode.detail'),
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 44,
                    height_in_lines = -1,
                },
                f:row {
                    spacing = f:control_spacing(),
                    f:push_button {
                        title = T('pm.welcome'),
                        tooltip = T('pm.welcome.tip'),
                        action = function()
                            LrTasks.startAsyncTask(function()
                                local result = Welcome.open()
                                if result == 'setup' then
                                    refreshSetupAction(props)
                                    refreshInstalled(props)
                                end
                            end)
                        end,
                    },
                    f:push_button {
                        title = T('pm.openLogs'),
                        tooltip = T('pm.openLogs.tip'),
                        action = function() LrShell.revealInShell(Runtime.logDir()) end,
                    },
                },
            },
        },
    }
end

return {
    startDialog = startDialog,
    endDialog = endDialog,
    sectionsForTopOfDialog = sectionsForTopOfDialog,
}

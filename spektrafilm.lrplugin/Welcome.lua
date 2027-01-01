--[[ Welcome window: introduction, quick start, language, render profile and
     film-engine setup. Its automatic-show mode is a persistent preference. ]]

local LrBinding = import 'LrBinding'
local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrPrefs = import 'LrPrefs'
local LrProgressScope = import 'LrProgressScope'
local LrView = import 'LrView'

local Help = require 'Help'
local I18n = require 'I18n'
local Params = require 'Params'
local Runtime = require 'Runtime'
local Version = require 'Version'

local Welcome = {}

-- Bump to show the redesigned window once for users who saw an older version.
Welcome.VERSION = 2

-- welcomeMode: 'on' shows the window on first run and after a version bump,
-- 'always' shows it at the start of every spektrafilm workflow, and 'off'
-- only opens it from the Plug-in Manager button.
Welcome.MODES = {
    { key = 'pm.welcome.mode.on', value = 'on' },
    { key = 'pm.welcome.mode.always', value = 'always' },
    { key = 'pm.welcome.mode.off', value = 'off' },
}
Welcome.DEFAULT_MODE = 'on'

local MODE_VALUES = { on = true, always = true, off = true }
local PROFILE_VALUES = { quality = true, balanced = true, speed = true }

local function text(key)
    return LrView.bind { key = 'lang', transform = function(lang) return I18n.tIn(lang, key) end }
end

function Welcome.mode()
    local value = LrPrefs.prefsForPlugin().welcomeMode
    if MODE_VALUES[value] then return value end
    return Welcome.DEFAULT_MODE
end

function Welcome.setMode(value)
    if not MODE_VALUES[value] then value = Welcome.DEFAULT_MODE end
    LrPrefs.prefsForPlugin().welcomeMode = value
    return value
end

-- Popup items in the current language.
function Welcome.modeItems()
    local out = {}
    for i, item in ipairs(Welcome.MODES) do
        out[i] = { title = I18n.t(item.key), value = item.value }
    end
    return out
end

-- The output render profile is saved with the last render settings, so the
-- welcome window and the render dialog share the same preference.
function Welcome.renderProfile()
    local value = Params.load().renderProfile
    if PROFILE_VALUES[value] then return value end
    return Params.defaultSettings.renderProfile
end

function Welcome.setRenderProfile(value)
    if not PROFILE_VALUES[value] then return end
    local settings = Params.load()
    if settings.renderProfile == value then return end
    settings.renderProfile = value
    Params.save(settings)
end

local function profileItems()
    return {
        { title = I18n.t('g.renderProfile.quality'), value = 'quality' },
        { title = I18n.t('g.renderProfile.balanced'), value = 'balanced' },
        { title = I18n.t('g.renderProfile.speed'), value = 'speed' },
    }
end

function Welcome.runSetup()
    LrFunctionContext.callWithContext('spektrafilm setup', function(context)
        local progress = LrProgressScope { title = I18n.t('setup.progress'), functionContext = context }
        local ok, msg = Runtime.setup(progress)
        progress:done()
        LrDialogs.message(ok and I18n.t('setup.ready.title') or I18n.t('setup.failed'), msg,
            ok and 'info' or 'critical')
    end)
end

--[[ Shows the window. Returns 'setup' when the user asked to run the setup now. ]]
function Welcome.show()
    return LrFunctionContext.callWithContext('spektrafilm welcome', function(context)
        local prefs = LrPrefs.prefsForPlugin()
        local mode = Welcome.mode()
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        props.lang = I18n.lang()
        props.renderProfile = Welcome.renderProfile()
        props:addObserver('lang', function(_, _, value) I18n.setLang(value) end)
        props:addObserver('renderProfile', function(_, _, value) Welcome.setRenderProfile(value) end)
        local ready = Runtime.isReady()

        local bodyWidth = 72
        local function paragraph(key, options)
            local args = {
                title = text(key),
                fill_horizontal = 1,
                width_in_chars = bodyWidth,
                height_in_lines = -1,
            }
            for k, v in pairs(options or {}) do args[k] = v end
            return f:static_text(args)
        end
        local function heading(key)
            return paragraph(key, { font = '<system/bold>' })
        end

        local contents
        contents = f:column {
            bind_to_object = props,
            spacing = f:control_spacing() + 2,
            width_in_chars = bodyWidth,
            f:row {
                spacing = 12,
                fill_horizontal = 1,
                Help.logo(f),
                f:column {
                    spacing = 2,
                    fill_horizontal = 1,
                    f:static_text {
                        title = Version.title(),
                        font = '<system/bold>',
                        fill_horizontal = 1,
                        width_in_chars = 44,
                        height_in_lines = -1,
                    },
                    paragraph('w.tagline', { font = '<system/small>' }),
                },
            },
            f:separator { fill_horizontal = 1 },
            heading('w.about.heading'),
            paragraph('w.intro'),
            paragraph('w.modes'),
            paragraph('w.steps'),
            f:separator { fill_horizontal = 1 },
            heading('w.settings.heading'),
            f:row {
                fill_horizontal = 1,
                spacing = f:control_spacing(),
                f:static_text { title = text('lang.label'), tooltip = text('lang.tip') },
                f:popup_menu {
                    value = LrView.bind('lang'),
                    items = I18n.LANGUAGES,
                    tooltip = text('lang.tip'),
                },
                f:push_button {
                    title = text('w.help'),
                    tooltip = text('w.help.tip'),
                    action = function() Help.open(nil, props.lang) end,
                },
                f:spacer { fill_horizontal = 1 },
            },
            f:row {
                fill_horizontal = 1,
                spacing = f:control_spacing(),
                f:static_text {
                    title = text('g.renderProfile'),
                    tooltip = text('g.renderProfile.tip'),
                },
                f:popup_menu {
                    value = LrView.bind('renderProfile'),
                    items = profileItems(),
                    tooltip = text('g.renderProfile.tip'),
                },
                f:spacer { fill_horizontal = 1 },
            },
            paragraph('w.renderProfile.note', { font = '<system/small>' }),
            f:separator { fill_horizontal = 1 },
            heading('w.setup.heading'),
            paragraph(ready and 'w.status.ready' or 'w.status.missing',
                { font = '<system/bold>' }),
            paragraph('w.setup.explain'),
            f:row {
                spacing = f:control_spacing(),
                f:push_button {
                    title = text(ready and 'pm.setup' or 'w.setup'),
                    tooltip = text('w.setup.tip'),
                    action = function()
                        LrDialogs.stopModalWithResult(contents, 'setup')
                    end,
                },
            },
            f:separator { fill_horizontal = 1 },
            paragraph('w.settings.note', { font = '<system/small>' }),
        }
        -- Button captions are fixed when the dialog opens; the body text follows
        -- the language live, except for the modal's footer buttons.
        local result = LrDialogs.presentModalDialog {
            title = Version.title(),
            contents = contents,
            actionVerb = I18n.t(ready and 'w.start' or 'w.startSetup'),
            cancelVerb = I18n.t('w.close'),
        }
        -- 'off' leaves the seen counter alone, so switching back to 'on' still
        -- offers the window once. The manual button never changes the mode.
        if mode ~= 'off' then prefs.welcomeShown = Welcome.VERSION end
        -- When the engine is missing, the primary "Get started with setup"
        -- action starts the same setup as the explicit button, so there is no
        -- dead end here. After setup the primary action is "Get started".
        if result == 'setup' or (result == 'ok' and not ready) then return 'setup' end
        return result
    end)
end

--[[ Manual open from the Plug-in Manager. It never changes welcomeMode and
     runs the setup when the setup button was used. ]]
function Welcome.open()
    local result = Welcome.show()
    if result == 'setup' then Welcome.runSetup() end
    return result
end

-- Call at the start of every workflow (inside an async task).
-- Returns false when the caller should stop (the setup was just run from the window).
function Welcome.maybeShow()
    local prefs = LrPrefs.prefsForPlugin()
    local mode = Welcome.mode()
    if mode == 'off' then return true end
    if mode ~= 'always' and (prefs.welcomeShown or 0) >= Welcome.VERSION then return true end
    local result = Welcome.show()
    if result == 'setup' then
        Welcome.runSetup()
        return false
    end
    return true
end

return Welcome

--[[ First-run welcome window with a live language switch. ]]

local LrBinding = import 'LrBinding'
local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrPrefs = import 'LrPrefs'
local LrView = import 'LrView'

local Help = require 'Help'
local I18n = require 'I18n'
local Runtime = require 'Runtime'
local Version = require 'Version'

local Welcome = {}

-- Bump to show the window again after major changes.
Welcome.VERSION = 1

local function text(key)
    return LrView.bind { key = 'lang', transform = function(lang) return I18n.tIn(lang, key) end }
end

--[[ Shows the window. Returns 'setup' when the user asked to run the setup now. ]]
function Welcome.show()
    return LrFunctionContext.callWithContext('spektrafilm welcome', function(context)
        local prefs = LrPrefs.prefsForPlugin()
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        props.lang = I18n.lang()
        props.dontShow = true
        props:addObserver('lang', function(_, _, value) I18n.setLang(value) end)
        local ready = Runtime.isReady()

        local contents = f:column {
            bind_to_object = props,
            spacing = f:control_spacing(),
            width_in_chars = 80,
            f:static_text { title = Version.title(), font = '<system/bold>' },
            f:row {
                f:static_text { title = 'Language / Nyelv:' },
                f:popup_menu { value = LrView.bind('lang'), items = I18n.LANGUAGES },
                f:spacer { fill_horizontal = 1 },
                f:push_button { title = text('w.help'), action = function() Help.open(nil, props.lang) end },
            },
            f:separator { fill_horizontal = 1 },
            f:static_text { title = text('w.intro'), width_in_chars = 80, height_in_lines = 2 },
            f:static_text { title = text('w.modes'), width_in_chars = 80, height_in_lines = 5 },
            f:static_text { title = text('w.steps'), width_in_chars = 80, height_in_lines = 4 },
            f:separator { fill_horizontal = 1 },
            f:checkbox { title = text('w.dontShow'), value = LrView.bind('dontShow') },
        }
        -- Button captions are fixed when the dialog opens; the body follows the language live.
        local result = LrDialogs.presentModalDialog {
            title = Version.title(),
            contents = contents,
            actionVerb = ready and I18n.t('w.start') or I18n.t('w.setup'),
            cancelVerb = I18n.t('w.close'),
        }
        if props.dontShow then prefs.welcomeShown = Welcome.VERSION end
        if result == 'ok' and not ready then return 'setup' end
        return result
    end)
end

-- Call at the start of every menu action (inside an async task).
-- Returns false when the caller should stop (the setup was just run from the window).
function Welcome.maybeShow()
    local prefs = LrPrefs.prefsForPlugin()
    if (prefs.welcomeShown or 0) >= Welcome.VERSION then return true end
    local result = Welcome.show()
    if result == 'setup' then
        LrFunctionContext.callWithContext('spektrafilm setup', function(context)
            local LrProgressScope = import 'LrProgressScope'
            local progress = LrProgressScope { title = I18n.t('setup.progress'), functionContext = context }
            local ok, msg = Runtime.setup(progress)
            progress:done()
            LrDialogs.message(ok and I18n.t('setup.ready.title') or I18n.t('setup.failed'), msg,
                ok and 'info' or 'critical')
        end)
        return false
    end
    return true
end

return Welcome

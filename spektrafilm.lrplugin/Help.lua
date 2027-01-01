--[[ Help button, language selector and the bundled HTML guides. ]]

local LrDialogs = import 'LrDialogs'
local LrFileUtils = import 'LrFileUtils'
local LrHttp = import 'LrHttp'
local LrPathUtils = import 'LrPathUtils'
local LrShell = import 'LrShell'
local LrView = import 'LrView'

local I18n = require 'I18n'
local Version = require 'Version'

local Help = {}
local T = I18n.t

local GUIDE_FILES = { help = 'help', settings = 'settings', expert = 'expert' }

function Help.path(lang, guide)
    local dir = LrPathUtils.child(_PLUGIN.path, 'help')
    local prefix = GUIDE_FILES[guide or 'help'] or GUIDE_FILES.help
    local p = LrPathUtils.child(dir, prefix .. '_' .. (lang or I18n.lang()) .. '.html')
    if LrFileUtils.exists(p) then return p end
    return LrPathUtils.child(dir, prefix .. '_en.html')
end

function Help.fileUrl(path)
    local p = path:gsub('\\', '/')
    p = p:gsub('[^%w%-%._~/:]', function(c) return string.format('%%%02X', c:byte()) end)
    if p:sub(1, 1) ~= '/' then p = '/' .. p end
    return 'file://' .. p
end

-- anchor: optional section id inside the guide (e.g. 'render', 'profile').
-- guide: optional 'help' (default), 'settings', or 'expert'.
function Help.open(anchor, lang, guide)
    local path = Help.path(lang, guide)
    local url = Help.fileUrl(path) .. (anchor and ('#' .. anchor) or '')
    local ok = pcall(LrHttp.openUrlInBrowser, url)
    if not ok then
        local opened = pcall(LrShell.openFilesInApp, { path }, '')
        if not opened then LrShell.revealInShell(path) end
    end
end

--[[ Row with a language popup and a Help button. props.uiLang is bound and saved on change.
     options.settingsHelp adds a "?" button opening the Plug-in Manager settings guide. ]]
function Help.headerRow(f, props, anchor, options)
    options = options or {}
    props.uiLang = I18n.lang()
    props:addObserver('uiLang', function(_, _, value)
        if value ~= I18n.lang() then
            I18n.setLang(value)
            LrDialogs.showBezel(I18n.t('lang.changed'))
        end
    end)
    local buttons = {
        f:push_button { title = T('btn.help'), tooltip = T('help.tip'),
            action = function() Help.open(anchor) end },
    }
    if options.settingsHelp then
        buttons[#buttons + 1] = f:push_button {
            title = '?',
            tooltip = T('help.settings.tip'),
            action = function() Help.open(options.settingsAnchor, nil, 'settings') end,
        }
    end
    local row = {
        f:static_text { title = T('lang.label'), tooltip = T('lang.tip') },
        f:popup_menu { value = LrView.bind('uiLang'), items = I18n.LANGUAGES, tooltip = T('lang.tip') },
    }
    for _, button in ipairs(buttons) do row[#row + 1] = button end
    row[#row + 1] = f:spacer { fill_horizontal = 1 }
    row.fill_horizontal = 1
    return f:column {
        bind_to_object = props,
        fill_horizontal = 1,
        spacing = f:control_spacing(),
        f:static_text { title = Version.title(), font = '<system/bold>' },
        f:row(row),
    }
end

return Help

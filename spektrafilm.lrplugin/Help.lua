--[[ Help button, language selector and the bundled HTML user guide. ]]

local LrDialogs = import 'LrDialogs'
local LrFileUtils = import 'LrFileUtils'
local LrHttp = import 'LrHttp'
local LrPathUtils = import 'LrPathUtils'
local LrShell = import 'LrShell'
local LrView = import 'LrView'

local I18n = require 'I18n'

local Help = {}
local T = I18n.t

function Help.path(lang)
    local dir = LrPathUtils.child(_PLUGIN.path, 'help')
    local p = LrPathUtils.child(dir, 'help_' .. (lang or I18n.lang()) .. '.html')
    if LrFileUtils.exists(p) then return p end
    return LrPathUtils.child(dir, 'help_en.html')
end

function Help.fileUrl(path)
    local p = path:gsub('\\', '/')
    p = p:gsub('[^%w%-%._~/:]', function(c) return string.format('%%%02X', c:byte()) end)
    if p:sub(1, 1) ~= '/' then p = '/' .. p end
    return 'file://' .. p
end

-- anchor: optional section id inside the guide (e.g. 'render', 'profile').
function Help.open(anchor, lang)
    local path = Help.path(lang)
    local url = Help.fileUrl(path) .. (anchor and ('#' .. anchor) or '')
    local ok = pcall(LrHttp.openUrlInBrowser, url)
    if not ok then
        local opened = pcall(LrShell.openFilesInApp, { path }, '')
        if not opened then LrShell.revealInShell(path) end
    end
end

--[[ Row with a language popup and a Help button. props.uiLang is bound and saved on change. ]]
function Help.headerRow(f, props, anchor)
    props.uiLang = I18n.lang()
    props:addObserver('uiLang', function(_, _, value)
        if value ~= I18n.lang() then
            I18n.setLang(value)
            LrDialogs.showBezel(I18n.t('lang.changed'))
        end
    end)
    return f:row {
        f:static_text { title = T('lang.label'), tooltip = T('lang.tip') },
        f:popup_menu { value = LrView.bind('uiLang'), items = I18n.LANGUAGES, tooltip = T('lang.tip') },
        f:spacer { fill_horizontal = 1 },
        f:push_button { title = T('btn.help'), tooltip = T('help.tip'), action = function() Help.open(anchor) end },
    }
end

return Help

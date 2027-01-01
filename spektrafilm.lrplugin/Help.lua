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
local LOGO_FILE = 'spektrafilm_lr_logo.png'
local LOGO_WIDTH = 200
local LOGO_HEIGHT = 81

-- Path of the bundled spektrafilm logo (used by the dialog headers and copied
-- next to the HTML guides by tools/build_help.py).
function Help.logoPath()
    return LrPathUtils.child(LrPathUtils.child(_PLUGIN.path, 'resources'), LOGO_FILE)
end

-- The LrView picture control displays an image file by path.
function Help.logo(f, width)
    width = width or LOGO_WIDTH
    local height = math.floor(width * LOGO_HEIGHT / LOGO_WIDTH + 0.5)
    return f:picture { value = Help.logoPath(), width = width, height = height }
end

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

--[[ Language popup, Help button and optional settings "?" button.
     props.uiLang is bound and saved on change; the calling dialog owns the surrounding row. ]]
local function languageControls(f, props, anchor, options)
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
    return row
end

--[[ Row with a language popup and a Help button. options.settingsHelp adds a "?"
     button opening the Plug-in Manager settings guide. ]]
function Help.headerRow(f, props, anchor, options)
    local row = languageControls(f, props, anchor, options)
    row[#row + 1] = f:spacer { fill_horizontal = 1 }
    row.fill_horizontal = 1
    return f:column {
        bind_to_object = props,
        fill_horizontal = 1,
        spacing = f:control_spacing(),
        Help.logo(f),
        f:static_text { title = Version.title(), font = '<system/bold>' },
        f:row(row),
    }
end

--[[ Compact brand header for the Plug-in Manager. The smaller logo and two-line
     product block leave room for settings and wrap cleanly in a narrow panel. ]]
function Help.settingsHeader(f, props)
    local row = languageControls(f, props, nil, { settingsHelp = true })
    row[#row + 1] = f:spacer { fill_horizontal = 1 }
    row.fill_horizontal = 1
    return f:column {
        bind_to_object = props,
        fill_horizontal = 1,
        spacing = f:control_spacing() + 2,
        f:row {
            spacing = 12,
            fill_horizontal = 1,
            Help.logo(f, 120),
            f:column {
                spacing = 2,
                fill_horizontal = 1,
                f:static_text {
                    title = Version.title(),
                    font = '<system/bold>',
                    fill_horizontal = 1,
                    width_in_chars = 28,
                    height_in_lines = -1,
                },
                f:static_text {
                    title = T('pm.tagline'),
                    font = '<system/small>',
                    fill_horizontal = 1,
                    width_in_chars = 28,
                    height_in_lines = -1,
                },
            },
        },
        f:row(row),
    }
end

return Help

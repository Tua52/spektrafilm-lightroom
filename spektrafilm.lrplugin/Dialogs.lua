--[[ Dialogs: film simulation render settings and creative profile builder. ]]

local LrBinding = import 'LrBinding'
local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrView = import 'LrView'

local Help = require 'Help'
local I18n = require 'I18n'
local Params = require 'Params'
local Preview = require 'Preview'
local Runtime = require 'Runtime'

local Dialogs = {}

local T = I18n.t
local bind = LrView.bind
local share = LrView.share

local function outputSpaces()
    return {
        { title = T('g.space.prophoto'), value = 'ProPhoto RGB' },
        { title = 'Adobe RGB (1998)', value = 'Adobe RGB (1998)' },
        { title = 'Display P3', value = 'Display P3' },
        { title = 'sRGB', value = 'sRGB' },
        { title = 'Rec. 2020', value = 'ITU-R BT.2020' },
    }
end

local function profileItems()
    local data, err = Runtime.profiles()
    if not data then return nil, nil, err end
    local films, prints = {}, { { title = T('g.print.auto'), value = '' } }
    local function label(p)
        local extra = ''
        if p.type == 'positive' then extra = '  ' .. T('tag.slide') end
        if p.support == 'film' and p.stage == 'printing' then extra = '  ' .. T('tag.printfilm') end
        return (p.name or p.id) .. extra
    end
    for _, p in ipairs(data.films or {}) do films[#films + 1] = { title = label(p), value = p.id } end
    for _, p in ipairs(data.prints or {}) do prints[#prints + 1] = { title = label(p), value = p.id } end
    return films, prints
end

local function labelText(f, key)
    return f:static_text { title = T(key), width = share('sf_label'), alignment = 'right', tooltip = T(key .. '.tip') }
end

local function blank(f) return f:static_text { title = '', width = share('sf_label') } end

local function paramRow(f, d)
    local key = Params.key(d)
    local tip = Params.tooltip(d)
    if d.kind == 'bool' then
        return f:row { blank(f), f:checkbox { title = Params.label(d), value = bind(key), tooltip = tip } }
    end
    local label = f:static_text { title = Params.label(d) .. ':', width = share('sf_label'), alignment = 'right',
        tooltip = tip }
    if d.kind == 'choice' then
        return f:row { label, f:popup_menu { value = bind(key), items = Params.items(d), tooltip = tip } }
    end
    return f:row {
        label,
        f:slider { value = bind(key), min = d.min, max = d.max, width = 220, integral = d.integer or false,
            tooltip = tip },
        f:edit_field { value = bind(key), width_in_digits = 7, precision = d.digits or 2, min = d.min, max = d.max,
            tooltip = tip },
        f:push_button { title = T('btn.reset'), size = 'mini', tooltip = tostring(d.default), action = function()
            Dialogs._props[key] = d.default
        end },
    }
end

local function paramTab(f, tabId, lutOnly)
    local rows = { spacing = f:label_spacing() }
    for _, d in ipairs(Params.defs) do
        if d.tab == tabId and (not lutOnly or d.lut) then rows[#rows + 1] = paramRow(f, d) end
    end
    return f:column(rows)
end

local function presetControls(f, props)
    local function refresh()
        local items = {}
        for name in pairs(Params.presets()) do items[#items + 1] = { title = name, value = name } end
        table.sort(items, function(a, b) return a.title:lower() < b.title:lower() end)
        if #items == 0 then items = { { title = T('preset.none'), value = '' } } end
        props.presetItems = items
    end
    refresh()
    props.presetName = props.presetName or ''
    return f:row {
        f:static_text { title = T('preset.label'), tooltip = T('preset.tip') },
        f:popup_menu { value = bind('presetSelected'), items = bind('presetItems'), width_in_chars = 18,
            tooltip = T('preset.tip') },
        f:push_button { title = T('preset.load'), tooltip = T('preset.load.tip'), action = function()
            local p = Params.presets()[props.presetSelected or '']
            if p then Params.toProps(props, p) end
        end },
        f:push_button { title = T('preset.delete'), tooltip = T('preset.delete.tip'), action = function()
            local all = Params.presets()
            all[props.presetSelected or ''] = nil
            Params.savePresets(all)
            refresh()
        end },
        f:spacer { width = 12 },
        f:edit_field { value = bind('presetName'), width_in_chars = 14, placeholder_string = T('preset.name'),
            tooltip = T('preset.name.tip') },
        f:push_button { title = T('preset.save'), tooltip = T('preset.save.tip'), action = function()
            local name = (props.presetName or ''):gsub('^%s+', ''):gsub('%s+$', '')
            if name == '' then return end
            local all = Params.presets()
            all[name] = Params.fromProps(props)
            Params.savePresets(all)
            refresh()
            props.presetSelected = name
        end },
        f:push_button { title = T('preset.resetAll'), tooltip = T('preset.resetAll.tip'), action = function()
            Params.toProps(props, { values = {} })
        end },
    }
end

local function profilesError(err)
    LrDialogs.message('spektrafilm', T('err.profiles', tostring(err)), 'critical')
end

--[[ Render dialog. initial: settings table.
     info: { count, rawCount, rerender, photo = LrPhoto for the preview, rawPath = its raw file or nil }.
     Returns settings or nil when cancelled. ]]
function Dialogs.render(initial, info)
    return LrFunctionContext.callWithContext('spektrafilm render dialog', function(context)
        local films, prints, err = profileItems()
        if not films then
            profilesError(err)
            return nil
        end
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        Dialogs._props = props
        Params.toProps(props, initial or {})

        local isRaw = bind { key = 'inputMode', transform = function(v) return v == 'raw' end }
        local isTiff = bind { key = 'inputMode', transform = function(v) return v ~= 'raw' end }

        local general = f:column {
            spacing = f:control_spacing(),
            f:row { labelText(f, 'g.film'),
                f:popup_menu { value = bind('film'), items = films, width_in_chars = 30, tooltip = T('g.film.tip') } },
            f:row { labelText(f, 'g.print'),
                f:popup_menu { value = bind('print'), items = prints, width_in_chars = 30, tooltip = T('g.print.tip') } },
            f:row { labelText(f, 'g.ae'),
                f:popup_menu { value = bind('autoExposure'), tooltip = T('g.ae.tip'), items = {
                    { title = T('g.ae.auto'), value = 'auto' },
                    { title = T('g.ae.on'), value = 'on' }, { title = T('g.ae.off'), value = 'off' } } } },
            f:separator { fill_horizontal = 1 },
            f:row { f:static_text { title = T('g.input'), width = share('sf_label'), alignment = 'right' },
                f:radio_button { title = T('g.input.tiff'), value = bind('inputMode'), checked_value = 'tiff',
                    tooltip = T('g.input.tiff.tip') } },
            f:row { blank(f),
                f:radio_button { title = T('g.input.raw'), value = bind('inputMode'), checked_value = 'raw',
                    tooltip = T('g.input.raw.tip') } },
            f:row { labelText(f, 'g.transform'),
                f:popup_menu { value = bind('inputTransform'), enabled = isTiff, tooltip = T('g.transform.tip'), items = {
                    { title = T('g.transform.adobe'), value = 'adobe_inverse' },
                    { title = T('g.transform.linear'), value = 'linear' },
                    { title = T('g.transform.none'), value = 'none' } } } },
            f:row { labelText(f, 'g.wb'),
                f:popup_menu { value = bind('rawWhiteBalance'), enabled = isRaw, tooltip = T('g.wb.tip'), items = {
                    { title = T('g.wb.asShot'), value = 'as_shot' }, { title = T('g.wb.daylight'), value = 'daylight' },
                    { title = T('g.wb.tungsten'), value = 'tungsten' } } },
                f:checkbox { title = T('g.lens'), value = bind('rawLensCorrection'), enabled = isRaw,
                    tooltip = T('g.lens.tip') } },
            f:separator { fill_horizontal = 1 },
            f:row { labelText(f, 'g.space'),
                f:popup_menu { value = bind('outputColorSpace'), items = outputSpaces(), tooltip = T('g.space.tip') } },
            f:row { labelText(f, 'g.size'),
                f:popup_menu { value = bind('scale'), tooltip = T('g.size.tip'), items = {
                    { title = T('g.size.100'), value = 1 }, { title = T('g.size.75'), value = 0.75 },
                    { title = T('g.size.50'), value = 0.5 }, { title = T('g.size.25'), value = 0.25 } } } },
            f:row { blank(f),
                f:checkbox { title = T('g.stack'), value = bind('stack'), tooltip = T('g.stack.tip') } },
        }

        local tabs = { f:tab_view_item { title = T('tab.general'), identifier = 'general', general } }
        for _, t in ipairs(Params.tabs) do
            tabs[#tabs + 1] = f:tab_view_item { title = T(t.titleKey), identifier = t.id, paramTab(f, t.id) }
        end
        tabs[#tabs + 1] = f:tab_view_item { title = T('tab.advanced'), identifier = 'advanced', f:column {
            spacing = f:control_spacing(),
            f:static_text { title = T('adv.text'), height_in_lines = 3, width_in_chars = 70 },
            f:edit_field { value = bind('advanced'), height_in_lines = 10, width_in_chars = 70, tooltip = T('adv.tip') },
            f:static_text { title = T('adv.list') },
        } }
        tabs.value = bind('tab')
        props.tab = 'general'

        local header = ''
        if info and info.count then header = T('render.header', info.count, info.rawCount or 0) end

        local rawPath = info and info.rawPath
        local preview = Preview.attach(context, props, {
            photo = info and info.photo,
            request = function(p)
                local s = Params.fromProps(p)
                local useRaw = s.inputMode == 'raw' and rawPath ~= nil
                local spec = Params.jobSpec(s, useRaw)
                spec.overrides['io.upscale_factor'] = nil
                return {
                    mode = 'render', params = spec,
                    input_mode = useRaw and 'raw' or 'tiff', input = useRaw and rawPath or nil,
                    input_transform = s.inputTransform,
                    raw = { white_balance = s.rawWhiteBalance, lens_correction = s.rawLensCorrection },
                }
            end,
        })

        local contents = f:row {
            bind_to_object = props,
            spacing = f:control_spacing(),
            f:column {
                spacing = f:control_spacing(),
                Help.headerRow(f, props, 'render'),
                f:static_text { title = header },
                presetControls(f, props),
                f:tab_view(tabs),
            },
            preview:view(f),
        }
        local result = LrDialogs.presentModalDialog {
            title = info and info.rerender and T('render.titleRe') or T('render.title'),
            contents = contents,
            actionVerb = T('render.verb'),
            cancelVerb = T('btn.cancel'),
        }
        Dialogs._props = nil
        if result ~= 'ok' then return nil end
        return Params.fromProps(props)
    end)
end

--[[ Creative profile dialog. photo: LrPhoto for the preview (optional).
     Returns settings + profile options, or nil. ]]
function Dialogs.profile(initial, photo)
    return LrFunctionContext.callWithContext('spektrafilm profile dialog', function(context)
        local films, prints, err = profileItems()
        if not films then
            profilesError(err)
            return nil
        end
        local f = LrView.osFactory()
        initial = initial or {}
        local props = LrBinding.makePropertyTable(context)
        Dialogs._props = props
        Params.toProps(props, initial)
        props.profileName = initial.profileName or ''
        props.profileGroup = initial.profileGroup or 'spektrafilm'
        props.allFilms = initial.allFilms or false
        props.matchMidGray = initial.matchMidGray ~= false
        props.identity = false

        local single = bind { key = 'allFilms', transform = function(v) return not v end }
        local preview = Preview.attach(context, props, {
            photo = photo,
            request = function(p)
                return { mode = 'profile', params = Params.spec(Params.fromProps(p), true),
                    match_mid_gray = p.matchMidGray, identity = p.identity }
            end,
        })
        local settingsColumn = f:column {
            spacing = f:control_spacing(),
            Help.headerRow(f, props, 'profile'),
            f:static_text { title = T('prof.intro'), height_in_lines = 3 },
            f:row { labelText(f, 'g.film'),
                f:popup_menu { value = bind('film'), items = films, enabled = single, width_in_chars = 30,
                    tooltip = T('g.film.tip') } },
            f:row { labelText(f, 'g.print'),
                f:popup_menu { value = bind('print'), items = prints, width_in_chars = 30, tooltip = T('g.print.tip') } },
            f:row { blank(f),
                f:checkbox { title = T('prof.all'), value = bind('allFilms'), tooltip = T('prof.all.tip') } },
            f:row { labelText(f, 'prof.name'),
                f:edit_field { value = bind('profileName'), enabled = single, width_in_chars = 30,
                    placeholder_string = T('prof.name.auto'), tooltip = T('prof.name.tip') } },
            f:row { labelText(f, 'prof.group'),
                f:edit_field { value = bind('profileGroup'), width_in_chars = 30, tooltip = T('prof.group.tip') } },
            f:row { blank(f),
                f:checkbox { title = T('prof.midgray'), value = bind('matchMidGray'), tooltip = T('prof.midgray.tip') } },
            f:group_box { title = T('prof.look'), fill_horizontal = 1, paramTab(f, 'exposure', true),
                paramTab(f, 'optics', true) },
            f:row { blank(f),
                f:checkbox { title = T('prof.identity'), value = bind('identity'), tooltip = T('prof.identity.tip') } },
        }
        local contents = f:row {
            bind_to_object = props,
            spacing = f:control_spacing(),
            settingsColumn,
            f:column { spacing = f:control_spacing(), f:static_text { title = T('pv.profileNote'), width = Preview.SIZE,
                height_in_lines = 2 }, preview:view(f) },
        }
        local result = LrDialogs.presentModalDialog {
            title = T('prof.title'),
            contents = contents,
            actionVerb = T('prof.verb'),
            cancelVerb = T('btn.cancel'),
        }
        Dialogs._props = nil
        if result ~= 'ok' then return nil end
        local s = Params.fromProps(props)
        s.profileName = props.profileName
        s.profileGroup = props.profileGroup
        s.allFilms = props.allFilms
        s.matchMidGray = props.matchMidGray
        s.identity = props.identity
        return s
    end)
end

return Dialogs

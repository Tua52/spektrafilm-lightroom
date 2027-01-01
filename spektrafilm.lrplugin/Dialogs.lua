--[[ Dialogs: film simulation render settings and creative profile builder. ]]

local LrBinding = import 'LrBinding'
local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrTasks = import 'LrTasks'
local LrView = import 'LrView'

local Help = require 'Help'
local I18n = require 'I18n'
local Params = require 'Params'
local PresetIO = require 'PresetIO'
local Preview = require 'Preview'
local Runtime = require 'Runtime'

local Dialogs = {}

local T = I18n.t
local bind = LrView.bind
local share = LrView.share
local LEFT_WIDTH = 854

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

--[[ Case-insensitive preset search. Every whitespace-separated term must occur in
     the name, so "kodak 100" finds "Kodak Ektachrome 100". Exposed for tests. ]]
function Dialogs.filterPresetNames(names, query)
    local list = {}
    if type(names) == 'table' then
        if #names > 0 then
            for _, name in ipairs(names) do if type(name) == 'string' then list[#list + 1] = name end end
        else
            for name in pairs(names) do
                if type(name) == 'string' then list[#list + 1] = name end
            end
        end
    end
    local terms = {}
    for term in trim(query):lower():gmatch('%S+') do terms[#terms + 1] = term end
    local out = {}
    for _, name in ipairs(list) do
        local haystack = name:lower()
        local matches = true
        for _, term in ipairs(terms) do
            if not haystack:find(term, 1, true) then matches = false; break end
        end
        if matches then out[#out + 1] = name end
    end
    table.sort(out, function(a, b)
        local al, bl = a:lower(), b:lower()
        if al == bl then return a < b end
        return al < bl
    end)
    return out
end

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
    local function presetNames()
        local names = {}
        for name in pairs(Params.presets()) do names[#names + 1] = name end
        return names
    end

    local function refresh()
        local matches = Dialogs.filterPresetNames(presetNames(), props.presetSearch or '')
        local items = {}
        for _, name in ipairs(matches) do items[#items + 1] = { title = name, value = name } end
        if #items == 0 then
            local key = trim(props.presetSearch or '') ~= '' and 'preset.noMatches' or 'preset.none'
            items = { { title = T(key), value = '' } }
        end
        props.presetItems = items
        local selected, found = props.presetSelected or '', false
        for _, item in ipairs(items) do
            if item.value ~= '' and item.value == selected then found = true; break end
        end
        if not found then props.presetSelected = items[1].value or '' end
    end

    props.presetSearch = props.presetSearch or ''
    props.presetName = props.presetName or ''
    props.presetSaveOpen = false
    refresh()
    -- The search edits the property table immediately (immediate = true), so the
    -- popup contents follow every keystroke instead of only on Enter.
    if props.addObserver then
        props:addObserver('presetSearch', function() refresh() end)
    end

    local hasSelected = bind {
        key = 'presetSelected', transform = function(v) return type(v) == 'string' and v ~= '' end,
    }
    local saveOpen = bind {
        key = 'presetSaveOpen', transform = function(v) return v == true end,
    }

    local function importPreset()
        LrTasks.startAsyncTask(function()
            local chosen = LrDialogs.runOpenPanel {
                title = T('preset.import.title'),
                canChooseFiles = true, canChooseDirectories = false, allowsMultipleSelection = false,
                fileTypes = { 'json' },
            }
            if not chosen or not chosen[1] then return end
            local text = Runtime.readFile(chosen[1])
            if not text then
                LrDialogs.message('spektrafilm', T('preset.err.read', chosen[1]), 'warning')
                return
            end
            local data, err = PresetIO.decode(text)
            if not data then
                LrDialogs.message('spektrafilm', T('preset.err.bad', tostring(err)), 'warning')
                return
            end
            local all = Params.presets()
            local name, n = data.name, 2
            while all[name] do
                name = data.name .. ' (' .. n .. ')'
                n = n + 1
            end
            all[name] = data.settings
            Params.savePresets(all)
            props.presetSearch = ''
            props.presetSelected = name
            refresh()
            props.presetName = name
            LrDialogs.showBezel(T('preset.imported', name))
        end)
    end

    local function exportPreset()
        local all = Params.presets()
        local selected = props.presetSelected
        local p = selected and all[selected]
        if not p then
            LrDialogs.message('spektrafilm', T('preset.err.noSelection'), 'info')
            return
        end
        LrTasks.startAsyncTask(function()
            local path = LrDialogs.runSavePanel {
                title = T('preset.export.title'),
                prompt = T('preset.export'),
                requiredFileType = 'json',
                canCreateDirectories = true,
            }
            if not path then return end
            if path:lower():sub(-5) ~= '.json' then path = path .. '.json' end
            local ok, err = pcall(Runtime.writeFile, path, PresetIO.encode(selected, p))
            if not ok then
                LrDialogs.message('spektrafilm', T('preset.err.write', tostring(err)), 'warning')
                return
            end
            LrDialogs.message('spektrafilm', T('preset.exported', path), 'info')
        end)
    end

    -- Loading a preset must not reset the local output destination options.
    local function loadPreset(p)
        local keep = {}
        for k in pairs(Params.OUTPUT_KEYS) do keep[k] = props[k] end
        Params.toProps(props, p)
        for k, v in pairs(keep) do props[k] = v end
    end

    local function savePreset()
        local name = trim(props.presetName)
        if name == '' then
            LrDialogs.showBezel(T('preset.nameRequired'))
            return
        end
        local all = Params.presets()
        all[name] = Params.presetFromProps(props)
        Params.savePresets(all)
        props.presetSaveOpen = false
        props.presetSearch = ''
        props.presetSelected = name
        refresh()
        LrDialogs.showBezel(T('preset.saved', name))
    end

    return f:column {
        fill_horizontal = 1,
        spacing = f:control_spacing(),
        f:row {
            spacing = f:control_spacing(),
            fill_horizontal = 1,
            f:static_text { title = T('preset.label'), tooltip = T('preset.tip') },
            f:popup_menu { value = bind('presetSelected'), items = bind('presetItems'), width = 328,
                tooltip = T('preset.tip') },
            f:push_button { title = T('preset.load'), enabled = hasSelected, tooltip = T('preset.load.tip'),
                action = function()
                    local p = Params.presets()[props.presetSelected or '']
                    if p then loadPreset(p) end
                end },
            f:push_button { title = T('preset.save'), tooltip = T('preset.save.tip'), action = function()
                if not props.presetSaveOpen then props.presetName = props.presetSelected or '' end
                props.presetSaveOpen = true
            end },
            f:push_button { title = T('preset.delete'), enabled = hasSelected, tooltip = T('preset.delete.tip'),
                action = function()
                    local all = Params.presets()
                    all[props.presetSelected or ''] = nil
                    Params.savePresets(all)
                    refresh()
                end },
            f:spacer { fill_horizontal = 1 },
            f:push_button { title = T('preset.resetAll'), tooltip = T('preset.resetAll.tip'), action = function()
                local keep = {}
                for k in pairs(Params.OUTPUT_KEYS) do keep[k] = props[k] end
                Params.toProps(props, { values = {} })
                for k, v in pairs(keep) do props[k] = v end
            end },
        },
        f:row {
            spacing = f:control_spacing(),
            fill_horizontal = 1,
            f:push_button { title = T('preset.import'), tooltip = T('preset.import.tip'),
                action = importPreset },
            f:push_button { title = T('preset.export'), enabled = hasSelected, tooltip = T('preset.export.tip'),
                action = exportPreset },
            f:spacer { fill_horizontal = 1 },
            f:edit_field { value = bind('presetSearch'), width = 420, immediate = true,
                placeholder_string = T('preset.search.placeholder'), tooltip = T('preset.search.tip') },
        },
        f:row {
            visible = saveOpen,
            spacing = f:control_spacing(),
            fill_horizontal = 1,
            f:static_text { title = T('preset.name'), width = share('sf_label'), alignment = 'right',
                tooltip = T('preset.name.tip') },
            f:edit_field { value = bind('presetName'), width = 330, immediate = true,
                placeholder_string = T('preset.name.ph'), tooltip = T('preset.name.tip') },
            f:push_button { title = T('preset.save.confirm'), tooltip = T('preset.save.tip'),
                action = savePreset },
            f:push_button { title = T('btn.cancel'), action = function() props.presetSaveOpen = false end },
        },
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
                f:popup_menu { value = bind('film'), items = films, width = 500, tooltip = T('g.film.tip') } },
            f:row { labelText(f, 'g.print'),
                f:popup_menu { value = bind('print'), items = prints, width = 500, tooltip = T('g.print.tip') } },
            f:row { labelText(f, 'g.ae'),
                f:popup_menu { value = bind('autoExposure'), width = 500, tooltip = T('g.ae.tip'), items = {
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
                f:popup_menu { value = bind('inputTransform'), enabled = isTiff, width = 500,
                    tooltip = T('g.transform.tip'), items = {
                    { title = T('g.transform.adobe'), value = 'adobe_inverse' },
                    { title = T('g.transform.linear'), value = 'linear' },
                    { title = T('g.transform.none'), value = 'none' } } } },
            f:row { labelText(f, 'g.wb'),
                f:popup_menu { value = bind('rawWhiteBalance'), enabled = isRaw, width = 170,
                    tooltip = T('g.wb.tip'), items = {
                    { title = T('g.wb.asShot'), value = 'as_shot' }, { title = T('g.wb.daylight'), value = 'daylight' },
                    { title = T('g.wb.tungsten'), value = 'tungsten' } } },
                f:checkbox { title = T('g.lens'), value = bind('rawLensCorrection'), enabled = isRaw,
                    tooltip = T('g.lens.tip') } },
        }

        local isSubfolder = bind { key = 'outputMode', transform = function(v) return v == 'subfolder' end }
        local isCustom = bind { key = 'outputMode', transform = function(v) return v == 'custom' end }
        local output = f:column {
            spacing = f:control_spacing(),
            f:separator { fill_horizontal = 1 },
            f:row { labelText(f, 'g.space'),
                f:popup_menu { value = bind('outputColorSpace'), items = outputSpaces(), tooltip = T('g.space.tip') } },
            f:row { labelText(f, 'g.size'),
                f:popup_menu { value = bind('scale'), tooltip = T('g.size.tip'), items = {
                    { title = T('g.size.100'), value = 1 }, { title = T('g.size.75'), value = 0.75 },
                    { title = T('g.size.50'), value = 0.5 }, { title = T('g.size.25'), value = 0.25 } } } },
            f:row { blank(f),
                f:checkbox { title = T('g.stack'), value = bind('stack'), tooltip = T('g.stack.tip') } },
            f:separator { fill_horizontal = 1 },
            f:row { labelText(f, 'g.outputMode'),
                f:popup_menu { value = bind('outputMode'), tooltip = T('g.outputMode.tip'), items = {
                    { title = T('g.output.original'), value = 'original' },
                    { title = T('g.output.subfolder'), value = 'subfolder' },
                    { title = T('g.output.custom'), value = 'custom' } } } },
            f:row { labelText(f, 'g.outputSubfolder'),
                f:edit_field { value = bind('outputSubfolder'), width_in_chars = 30, enabled = isSubfolder,
                    tooltip = T('g.outputSubfolder.tip') } },
            f:row { labelText(f, 'g.outputCustom'),
                f:edit_field { value = bind('outputCustomFolder'), width_in_chars = 30, enabled = isCustom,
                    tooltip = T('g.outputCustom.tip') },
                f:push_button { title = T('g.outputBrowse'), tooltip = T('g.outputBrowse.tip'),
                    action = function()
                        LrTasks.startAsyncTask(function()
                            local chosen = LrDialogs.runOpenPanel {
                                title = T('g.outputBrowse.title'),
                                canChooseFiles = false, canChooseDirectories = true, allowsMultipleSelection = false,
                                initialDirectory = (props.outputCustomFolder ~= '' and props.outputCustomFolder) or nil,
                            }
                            if chosen and chosen[1] then
                                props.outputCustomFolder = chosen[1]
                                props.outputMode = 'custom'
                            end
                        end)
                    end } },
            f:row { blank(f),
                f:checkbox { title = T('g.exportJpeg'), value = bind('exportJpeg'),
                    tooltip = T('g.exportJpeg.tip') } },
            info and info.rerender and f:row { blank(f),
                f:checkbox { title = T('g.replacePrev'), value = bind('rerenderReplace'),
                    tooltip = T('g.replacePrev.tip') } } or nil,
            f:static_text { title = T('g.recipeNote'), width_in_chars = 70, height_in_lines = 2 },
        }

        local tabs = {
            f:tab_view_item { title = T('tab.general'), identifier = 'general', general },
            f:tab_view_item { title = T('tab.output'), identifier = 'output', output },
        }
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
        tabs.fill_horizontal = 1
        tabs.fill_vertical = 1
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
            spacing = Preview.GUTTER,
            f:column {
                width = LEFT_WIDTH,
                fill_vertical = 1,
                spacing = f:control_spacing(),
                Help.headerRow(f, props, 'render'),
                f:static_text { title = header },
                presetControls(f, props),
                f:spacer { height = 12 },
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
            spacing = Preview.GUTTER,
            settingsColumn,
            f:column { spacing = f:control_spacing(), f:static_text { title = T('pv.profileNote'),
                width = Preview.COMPARE_WIDTH, height_in_lines = 2 }, preview:view(f) },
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

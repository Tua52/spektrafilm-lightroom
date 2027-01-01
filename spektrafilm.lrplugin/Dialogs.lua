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

local function profileLabel(p)
    local tags = {}
    if p.type == 'positive' then tags[#tags + 1] = T('tag.slide') end
    if p.support == 'film' and p.stage == 'printing' then tags[#tags + 1] = T('tag.printfilm') end
    if p.channel_model == 'bw' then tags[#tags + 1] = T('tag.bw') end
    local extra = (#tags > 0) and ('  ' .. table.concat(tags, ' ')) or ''
    return (p.name or p.id) .. extra
end

local function profileItems()
    local data, err = Runtime.profiles()
    if not data then return nil, nil, err end
    local films, prints = {}, { { title = T('g.print.auto'), value = '' } }
    for _, p in ipairs(data.films or {}) do films[#films + 1] = { title = profileLabel(p), value = p.id } end
    for _, p in ipairs(data.prints or {}) do prints[#prints + 1] = { title = profileLabel(p), value = p.id } end
    return films, prints, nil, data
end

--[[ The paper recommended for a film is stored in its upstream profile metadata
     (info.target_print). Slide films have no recommended paper because it is ignored. ]]
function Dialogs.recommendedPrint(films, filmId)
    for _, p in ipairs(films or {}) do
        if p.id == filmId then
            if type(p.target_print) == 'string' and p.target_print ~= '' then return p.target_print end
            return nil
        end
    end
    return nil
end

--[[ Keep the paper popup in step with the selected film: changing the film selects
     its recommended paper (or Auto for a slide film, whose paper is ignored).
     A paper chosen explicitly in saved settings is kept when the dialog opens; it
     is only replaced after an actual film change. In the profile dialog's All films
     mode the paper is reset to Auto so every film gets its own recommendation. ]]
function Dialogs.followFilmPaper(props, films, allFilmsKey)
    local paused = false
    local function recommended()
        return Dialogs.recommendedPrint(films, props.film) or ''
    end
    local function applyFilm()
        props.print = recommended()
    end
    local function applyIfAuto()
        if (props.print or '') == '' then
            local paper = recommended()
            if paper ~= '' then props.print = paper end
        end
    end
    local function onFilm()
        if paused or (allFilmsKey and props[allFilmsKey]) then return end
        applyFilm()
    end
    if props.addObserver then
        props:addObserver('film', onFilm)
        if allFilmsKey then
            props:addObserver(allFilmsKey, function(_, _, value)
                if paused then return end
                if value then
                    props.print = ''
                else applyIfAuto() end
            end)
        end
    end
    local controller = {
        pause = function() paused = true end,
        resume = function() paused = false end,
        -- Re-resolve Auto after a bulk assignment (preset load).
        afterBulkChange = function()
            if not allFilmsKey or not props[allFilmsKey] then applyIfAuto() end
        end,
    }
    props._filmPaper = controller
    controller.afterBulkChange()
    return controller
end

--[[ One entry per film for the Generate samples dialog, with the same labels as the
     Film stock popup. Exposed for tests. ]]
function Dialogs.sampleFilmItems(data)
    local out = {}
    for _, p in ipairs((data or {}).films or {}) do
        out[#out + 1] = { id = p.id, title = profileLabel(p), type = p.type }
    end
    return out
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

--[[ Ask for a preset name in a small native dialog. Returns the entered text
     or nil when the user cancels. ]]
local function askPresetName(opts)
    return LrFunctionContext.callWithContext('spektrafilm preset name', function(context)
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        props.presetName = opts.value or ''
        local contents = f:column {
            bind_to_object = props,
            spacing = f:control_spacing(),
            f:static_text { title = opts.prompt, width_in_chars = 44 },
            f:edit_field { value = bind('presetName'), width_in_chars = 44, immediate = true,
                placeholder_string = T('preset.name.ph') },
        }
        local result = LrDialogs.presentModalDialog {
            title = opts.title,
            contents = contents,
            actionVerb = opts.verb or T('preset.save.confirm'),
            cancelVerb = T('btn.cancel'),
        }
        if result ~= 'ok' then return nil end
        return props.presetName
    end)
end

--[[ Name for a new preset that does not overwrite an existing one. ]]
local function uniquePresetName(all, base)
    base = trim(base)
    if base == '' then base = 'preset' end
    if not all[base] then return base end
    local n = 2
    while all[base .. ' (' .. n .. ')'] do n = n + 1 end
    return base .. ' (' .. n .. ')'
end
Dialogs.uniquePresetName = uniquePresetName

--[[ Apply a saved preset's look while keeping the current output options. ]]
local function withPreset(settings, preset)
    local look = Params.presetSettings(preset)
    local out = { values = {} }
    for k, default in pairs(Params.defaultSettings) do
        if Params.OUTPUT_KEYS[k] then
            local v = settings and settings[k]
            out[k] = v ~= nil and v or default
        elseif look[k] ~= nil then
            out[k] = look[k]
        else
            out[k] = default
        end
    end
    for k, v in pairs(look.values or {}) do out.values[k] = v end
    return out
end

--[[ Run a preset action in its own native dialog. The render dialog is closed
     before this runs and reopened afterwards, so Lightroom never has to nest
     modal dialogs. Returns the settings and the small UI state to restore. ]]
function Dialogs.presetAction(action, settings, state)
    settings = settings or { values = {} }
    state = state or {}
    local function keep() return settings, state end
    local selected = state.presetSelected

    if action == 'save' then
        local value = askPresetName {
            title = T('preset.save.title'),
            prompt = T('preset.save.prompt'),
            value = (type(selected) == 'string' and selected ~= '') and selected or '',
            verb = T('preset.save.confirm'),
        }
        if value == nil then return keep() end
        local name = trim(value)
        if name == '' then
            LrDialogs.showBezel(T('preset.nameRequired'))
            return keep()
        end
        local all = Params.presets()
        all[name] = Params.presetSettings(settings)
        Params.savePresets(all)
        state.presetSelected = name
        LrDialogs.showBezel(T('preset.saved', name))
        return keep()
    elseif action == 'rename' then
        local all = Params.presets()
        local old = selected
        local p = old and old ~= '' and all[old]
        if not p then
            LrDialogs.message('spektrafilm', T('preset.err.noSelection'), 'info')
            return keep()
        end
        local value = askPresetName {
            title = T('preset.rename.title'),
            prompt = T('preset.rename.prompt'),
            value = old,
            verb = T('preset.rename.verb'),
        }
        if value == nil then return keep() end
        local name = trim(value)
        if name == '' then
            LrDialogs.showBezel(T('preset.nameRequired'))
            return keep()
        end
        if name == old then return keep() end
        if all[name] then
            local choice = LrDialogs.confirm(T('preset.rename.title'), T('preset.rename.exists', name),
                T('preset.rename.overwrite'), T('btn.cancel'))
            if choice ~= 'ok' then return keep() end
        end
        all[name] = p
        all[old] = nil
        Params.savePresets(all)
        state.presetSelected = name
        LrDialogs.showBezel(T('preset.renamed', name))
        return keep()
    elseif action == 'duplicate' then
        local all = Params.presets()
        local old = selected
        local p = old and old ~= '' and all[old]
        if not p then
            LrDialogs.message('spektrafilm', T('preset.err.noSelection'), 'info')
            return keep()
        end
        local value = askPresetName {
            title = T('preset.duplicate.title'),
            prompt = T('preset.duplicate.prompt'),
            value = uniquePresetName(all, T('preset.duplicate.copy', old)),
            verb = T('preset.duplicate.verb'),
        }
        if value == nil then return keep() end
        local name = trim(value)
        if name == '' then
            LrDialogs.showBezel(T('preset.nameRequired'))
            return keep()
        end
        all = Params.presets()
        if all[name] then
            local choice = LrDialogs.confirm(T('preset.duplicate.title'), T('preset.rename.exists', name),
                T('preset.rename.overwrite'), T('btn.cancel'))
            if choice ~= 'ok' then return keep() end
        end
        all[name] = p
        Params.savePresets(all)
        state.presetSelected = name
        LrDialogs.showBezel(T('preset.duplicated', name))
        return keep()
    elseif action == 'delete' then
        local all = Params.presets()
        local name = selected
        local p = name and name ~= '' and all[name]
        if not p then
            LrDialogs.message('spektrafilm', T('preset.err.noSelection'), 'info')
            return keep()
        end
        local choice = LrDialogs.confirm(T('preset.delete.confirmTitle'),
            T('preset.delete.confirm', name), T('preset.delete.verb'), T('btn.cancel'))
        if choice ~= 'ok' then return keep() end
        all[name] = nil
        Params.savePresets(all)
        state.presetSelected = ''
        LrDialogs.showBezel(T('preset.deleted', name))
        return keep()
    elseif action == 'import' then
        local chosen = LrDialogs.runOpenPanel {
            title = T('preset.import.title'),
            canChooseFiles = true, canChooseDirectories = false, allowsMultipleSelection = false,
            fileTypes = { 'json' },
        }
        if not chosen or not chosen[1] then return keep() end
        local text = Runtime.readFile(chosen[1])
        if not text then
            LrDialogs.message('spektrafilm', T('preset.err.read', chosen[1]), 'warning')
            return keep()
        end
        local data, err = PresetIO.decode(text)
        if not data then
            LrDialogs.message('spektrafilm', T('preset.err.bad', tostring(err)), 'warning')
            return keep()
        end
        local all = Params.presets()
        local name = uniquePresetName(all, data.name)
        all[name] = data.settings
        Params.savePresets(all)
        state.presetSelected = name
        LrDialogs.showBezel(T('preset.imported', name))
        return withPreset(settings, data.settings), state
    elseif action == 'export' then
        local all = Params.presets()
        local p = selected and selected ~= '' and all[selected]
        if not p then
            LrDialogs.message('spektrafilm', T('preset.err.noSelection'), 'info')
            return keep()
        end
        local path = LrDialogs.runSavePanel {
            title = T('preset.export.title'),
            prompt = T('preset.export'),
            requiredFileType = 'json',
            canCreateDirectories = true,
        }
        if not path then return keep() end
        if path:lower():sub(-5) ~= '.json' then path = path .. '.json' end
        local ok, err = pcall(Runtime.writeFile, path, PresetIO.encode(selected, p))
        if not ok then
            LrDialogs.message('spektrafilm', T('preset.err.write', tostring(err)), 'warning')
            return keep()
        end
        LrDialogs.message('spektrafilm', T('preset.exported', path), 'info')
        return keep()
    end
    return keep()
end

local function presetControls(f, props, opts)
    opts = opts or {}
    local function presetNames()
        local names = {}
        for name in pairs(Params.presets()) do names[#names + 1] = name end
        return names
    end

    local function refresh()
        local matches = Dialogs.filterPresetNames(presetNames(), '')
        local items = {}
        if #matches == 0 then
            items = { { title = T('preset.none'), value = '' } }
        else
            items[#items + 1] = { title = T('preset.choose'), value = '' }
            for _, name in ipairs(matches) do items[#items + 1] = { title = name, value = name } end
        end
        props.presetItems = items
        local selected = props.presetSelected or ''
        if selected ~= '' and not Params.presets()[selected] then props.presetSelected = '' end
    end

    props.presetSelected = props.presetSelected or ''
    props.presetAction = 'more'
    refresh()

    -- Loading a preset must not reset the local output destination options. Pause the
    -- film/paper observer while both values are assigned so an explicit preset paper
    -- is not replaced by the film's recommendation, whatever the assignment order.
    local function applySettings(settings)
        local keep = {}
        for k in pairs(Params.OUTPUT_KEYS) do keep[k] = props[k] end
        local sync = props._filmPaper
        if sync then sync.pause() end
        Params.toProps(props, settings)
        for k, v in pairs(keep) do props[k] = v end
        if sync then
            sync.resume()
            sync.afterBulkChange()
        end
    end

    if props.addObserver then
        -- Picking a preset applies it immediately; there is no separate Load button.
        props:addObserver('presetSelected', function(_, _, value)
            if type(value) ~= 'string' or value == '' then return end
            local p = Params.presets()[value]
            if p then applySettings(p) end
        end)
        -- The More... popup is a native action menu. Reset it to its caption
        -- and let the caller close the dialog before showing the action's dialog.
        props:addObserver('presetAction', function(_, _, value)
            if value == nil or value == 'more' then return end
            props.presetAction = 'more'
            if opts.request then opts.request(value) end
        end)
    end

    local moreItems = {
        { title = T('preset.more'), value = 'more' },
        { separator = true },
        { title = T('preset.rename'), value = 'rename' },
        { title = T('preset.duplicate'), value = 'duplicate' },
        { title = T('preset.delete'), value = 'delete' },
        { separator = true },
        { title = T('preset.import'), value = 'import' },
        { title = T('preset.export'), value = 'export' },
    }

    return f:column {
        fill_horizontal = 1,
        spacing = f:control_spacing(),
        f:row {
            spacing = f:control_spacing(),
            fill_horizontal = 1,
            f:static_text { title = T('preset.label'), tooltip = T('preset.tip') },
            f:popup_menu { value = bind('presetSelected'), items = bind('presetItems'), width = 328,
                tooltip = T('preset.tip') },
            f:push_button { title = T('preset.save'), tooltip = T('preset.save.tip'), action = function()
                if opts.request then opts.request('save') end
            end },
            f:popup_menu { value = bind('presetAction'), items = moreItems, tooltip = T('preset.more.tip') },
        },
    }
end

Dialogs.presetControls = presetControls

local function profilesError(err)
    LrDialogs.message('spektrafilm', T('err.profiles', tostring(err)), 'critical')
end

--[[ Render dialog. initial: settings table.
     info: { count, rawCount, rerender, photo = LrPhoto for the preview, rawPath = its raw file or nil }.
     Returns settings or nil when cancelled. ]]
function Dialogs.render(initial, info)
    local current = initial or { values = {} }
    local state = { presetSelected = '', tab = 'general' }
    while true do
        local outcome = LrFunctionContext.callWithContext('spektrafilm render dialog', function(context)
            local films, prints, err, data = profileItems()
            if not films then
                profilesError(err)
                return nil
            end
            local f = LrView.osFactory()
            local props = LrBinding.makePropertyTable(context)
            Dialogs._props = props
            Params.toProps(props, current)
            props.presetSelected = state.presetSelected or ''
            Dialogs.followFilmPaper(props, data.films)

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
                f:row { labelText(f, 'g.renderProfile'),
                    f:popup_menu { value = bind('renderProfile'), tooltip = T('g.renderProfile.tip'), items = {
                        { title = T('g.renderProfile.quality'), value = 'quality' },
                        { title = T('g.renderProfile.balanced'), value = 'balanced' },
                        { title = T('g.renderProfile.speed'), value = 'speed' } } } },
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
                f:static_text { title = T('adv.text'), height_in_lines = 5, width_in_chars = 70 },
                f:edit_field { value = bind('advanced'), height_in_lines = 10, width_in_chars = 70, tooltip = T('adv.tip') },
                f:static_text { title = T('adv.list') },
            } }
            tabs.value = bind('tab')
            tabs.fill_horizontal = 1
            tabs.fill_vertical = 1
            props.tab = state.tab or 'general'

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

            local contents
            local requested
            local function requestPresetAction(action)
                requested = action
                if contents then LrDialogs.stopModalWithResult(contents, 'other') end
            end

            contents = f:row {
                bind_to_object = props,
                spacing = Preview.GUTTER,
                f:column {
                    width = LEFT_WIDTH,
                    fill_vertical = 1,
                    spacing = f:control_spacing(),
                    Help.headerRow(f, props, 'render'),
                    f:static_text { title = header },
                    presetControls(f, props, { request = requestPresetAction }),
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
            if result == 'other' and requested then
                state.tab = props.tab
                return { action = requested, settings = Params.fromProps(props) }
            end
            if result ~= 'ok' then return nil end
            return { settings = Params.fromProps(props) }
        end)
        if not outcome then return nil end
        if not outcome.action then return outcome.settings end
        current = outcome.settings or current
        local updated, nextState = Dialogs.presetAction(outcome.action, current, state)
        if updated then current = updated end
        if nextState then state = nextState end
    end
end

--[[ Creative profile dialog. photo: LrPhoto for the preview (optional).
     Returns settings + profile options, or nil. ]]
function Dialogs.profile(initial, photo)
    return LrFunctionContext.callWithContext('spektrafilm profile dialog', function(context)
        local films, prints, err, data = profileItems()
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
        Dialogs.followFilmPaper(props, data.films, 'allFilms')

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

--[[ Generate samples dialog. info: { name = selected photo's file name, count = number of
     selected photos }. Returns { films = {filmId, ...}, includeOriginal = bool, size = px }
     or nil when cancelled. ]]
function Dialogs.samples(info)
    return LrFunctionContext.callWithContext('spektrafilm samples dialog', function(context)
        local data, err = Runtime.profiles()
        if not data then
            profilesError(err)
            return nil
        end
        local items = Dialogs.sampleFilmItems(data)
        if #items == 0 then
            LrDialogs.message('spektrafilm', T('samples.noFilms'), 'warning')
            return nil
        end
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        Dialogs._props = props
        props.sampleSize = 600
        props.sampleOriginal = true
        local function key(id) return 'sfm_' .. id end
        for _, it in ipairs(items) do props[key(it.id)] = true end

        local leftCount = math.ceil(#items / 2)
        local left, right = {}, {}
        for i, it in ipairs(items) do
            local box = f:checkbox { title = it.title, value = bind(key(it.id)),
                tooltip = T('samples.film.tip') }
            if i <= leftCount then left[#left + 1] = box else right[#right + 1] = box end
        end
        local function filmColumn(boxes)
            local args = { spacing = f:label_spacing() }
            for _, box in ipairs(boxes) do args[#args + 1] = box end
            return f:column(args)
        end
        local function setAll(value)
            for _, it in ipairs(items) do props[key(it.id)] = value end
        end

        local contents = f:column {
            bind_to_object = props,
            spacing = f:control_spacing(),
            Help.headerRow(f, props, 'samples'),
            f:static_text { title = T('samples.intro', info and info.name or ''), width_in_chars = 82,
                height_in_lines = 2 },
            f:separator { fill_horizontal = 1 },
            f:row {
                spacing = f:control_spacing(),
                f:push_button { title = T('samples.all'), tooltip = T('samples.all.tip'),
                    action = function() setAll(true) end },
                f:push_button { title = T('samples.none'), tooltip = T('samples.none.tip'),
                    action = function() setAll(false) end },
            },
            f:row {
                spacing = 40,
                filmColumn(left),
                filmColumn(right),
            },
            f:separator { fill_horizontal = 1 },
            f:row {
                spacing = f:control_spacing(),
                f:checkbox { title = T('samples.original'), value = bind('sampleOriginal'),
                    tooltip = T('samples.original.tip') },
                f:spacer { width = 24 },
                f:static_text { title = T('samples.size'), tooltip = T('samples.size.tip') },
                f:popup_menu { value = bind('sampleSize'), tooltip = T('samples.size.tip'), items = {
                    { title = '400 px', value = 400 }, { title = '600 px', value = 600 },
                    { title = '800 px', value = 800 } } },
            },
            f:static_text { title = T('samples.note'), width_in_chars = 82, height_in_lines = 2 },
            (info and info.count and info.count > 1)
                and f:static_text { title = T('samples.firstOnly'), width_in_chars = 82 } or nil,
        }
        local result = LrDialogs.presentModalDialog {
            title = T('samples.title'),
            contents = contents,
            actionVerb = T('samples.verb'),
            cancelVerb = T('btn.cancel'),
        }
        Dialogs._props = nil
        if result ~= 'ok' then return nil end
        local films = {}
        for _, it in ipairs(items) do
            if props[key(it.id)] then films[#films + 1] = it.id end
        end
        return {
            films = films,
            includeOriginal = props.sampleOriginal == true,
            size = tonumber(props.sampleSize) or 600,
        }
    end)
end

return Dialogs

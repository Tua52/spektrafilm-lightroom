--[[ Rendered photos manager.

Lists the photos in the current catalog that carry a spektrafilm render, shows
the engine and date recorded by their recipe sidecar, and can re-render the
selected photos from their own saved look. The helpers (status, filter, sort,
view) take plain tables so they can be tested without Lightroom. ]]

local LrApplication = import 'LrApplication'
local LrBinding = import 'LrBinding'
local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrPathUtils = import 'LrPathUtils'
local LrPrefs = import 'LrPrefs'
local LrTasks = import 'LrTasks'
local LrView = import 'LrView'

local Help = require 'Help'
local I18n = require 'I18n'
local JSON = require 'JSON'
local Params = require 'Params'
local Recipe = require 'Recipe'
local Runtime = require 'Runtime'

local RenderHistory = {}

local T = I18n.t
local bind = LrView.bind
local unpack = unpack

local WIDTH = 800
local COL_CHECK = 22
local COL_FILE = 170
local COL_FILM = 190
local COL_ENGINE = 110
local COL_DATE = 120
local COL_STATUS = 120
local COL_GAP = 8
local SCROLL_HEIGHT = 360

local STATUS_LABEL = {
    current = 'history.status.current',
    outdated = 'history.status.outdated',
    missing = 'history.status.missing',
    invalid = 'history.status.invalid',
    newer = 'history.status.newer',
    unknown = 'history.status.unknown',
}

local FILTERS = {
    { value = 'all', key = 'history.filter.all' },
    { value = 'attention', key = 'history.filter.attention' },
    { value = 'current', key = 'history.filter.current' },
}

-- Outdated and unreadable recipes are offered by "Select outdated"; a recipe
-- that needs a newer plugin must not be overwritten by an older version.
local SELECTABLE = { outdated = true, missing = true, invalid = true }

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

local function selKey(entry)
    return 'sel_' .. tostring(entry.id or ''):gsub('[^%w_%-]', '_')
end

local function normalizeRef(s)
    return tostring(s or ''):lower()
end

--[[ Engine descriptor of a recipe. Older recipes may only have the engine
     string: a commit when it is hexadecimal, otherwise a version. ]]
function RenderHistory.engineOf(recipe)
    local info = (recipe and recipe.engine_info) or {}
    local commit, version = info.commit, info.version
    local ref = recipe and recipe.engine
    if type(ref) == 'string' and ref ~= '' then
        local isCommit = ref:match('^[0-9a-fA-F]+$') ~= nil and #ref >= 7
        if commit == nil and isCommit then commit = ref end
        if version == nil and not isCommit then version = ref end
    end
    return {
        commit = (type(commit) == 'string' and commit ~= '') and commit or nil,
        version = (version ~= nil and tostring(version) ~= '') and tostring(version) or nil,
        source = info.source,
        compute = info.compute,
    }
end

local function commitMatches(a, b)
    if a == '' or b == '' then return nil end
    if a == b then return true end
    local n = math.min(#a, #b)
    if n >= 7 and a:sub(1, n) == b:sub(1, n) then return true end
    return false
end

--[[ Compare two engine descriptors. True/false when they can be compared, nil
     when neither a commit nor a version is available on both sides. ]]
function RenderHistory.sameEngine(recorded, current)
    if type(recorded) ~= 'table' or type(current) ~= 'table' then return nil end
    local same = commitMatches(normalizeRef(recorded.commit), normalizeRef(current.commit))
    if same ~= nil then return same end
    local rv, cv = trim(recorded.version), trim(current.version)
    if rv ~= '' and cv ~= '' then return rv == cv end
    return nil
end

--[[ State of one rendered photo: current, outdated, missing, invalid, newer or
     unknown. recipeErr is the reason from Recipe.read when no recipe was read. ]]
function RenderHistory.status(recipe, recipeErr, currentEngine)
    if not recipe then
        local err = tostring(recipeErr or '')
        if err:find('newer plugin version', 1, true) then return 'newer' end
        if err == '' or err:find('no recipe file', 1, true) then return 'missing' end
        return 'invalid'
    end
    if tonumber(recipe.version) and Recipe.VERSION
            and tonumber(recipe.version) < Recipe.VERSION then
        return 'outdated'
    end
    local same = RenderHistory.sameEngine(RenderHistory.engineOf(recipe), currentEngine)
    if same == true then return 'current' end
    if same == false then return 'outdated' end
    return 'unknown'
end

function RenderHistory.engineLabel(engine)
    if type(engine) ~= 'table' then return T('history.engine.unknown') end
    local parts = {}
    if engine.version and engine.version ~= '' then parts[#parts + 1] = tostring(engine.version) end
    if engine.commit and engine.commit ~= '' then
        parts[#parts + 1] = tostring(engine.commit):sub(1, 7)
    end
    if #parts == 0 then return T('history.engine.unknown') end
    return table.concat(parts, ' · ')
end

--[[ Normalised entry from the recipe (preferred) or from the sfParams metadata
     stored in the catalog when the recipe sidecar is missing or unreadable. ]]
function RenderHistory.describe(opts)
    opts = opts or {}
    local recipe = opts.recipe
    local status = RenderHistory.status(recipe, opts.recipeErr, opts.currentEngine)
    local settings = (recipe and recipe.settings) or opts.fallbackSettings
    if type(settings) ~= 'table' then settings = nil end
    local film = (settings and settings.film) or opts.film or ''
    local id = opts.id
    if (id == nil or id == '') and opts.photo then id = opts.photo.localIdentifier end
    if id == nil or id == '' then id = opts.path end
    local engine = recipe and RenderHistory.engineOf(recipe) or nil
    return {
        id = id,
        photo = opts.photo,
        path = opts.path,
        film = film,
        filmName = (opts.filmNames and opts.filmNames[film]) or film,
        engine = engine,
        engineLabel = engine and RenderHistory.engineLabel(engine) or '',
        created = recipe and recipe.created or '',
        status = status,
        recipe = recipe,
        settings = settings,
        recipeErr = opts.recipeErr,
        canRerender = settings ~= nil and status ~= 'newer',
    }
end

--[[ Collect rendered photos from a list of LrPhoto objects. A photo qualifies
     when it carries the plugin's sfFilm or sfParams metadata; virtual copies
     are skipped so one rendered file is listed once. ]]
function RenderHistory.scan(photos, opts)
    opts = opts or {}
    local entries, seen = {}, {}
    for _, photo in ipairs(photos or {}) do
        local okVirtual, isVirtual = LrTasks.pcall(photo.getRawMetadata, photo, 'isVirtualCopy')
        if not (okVirtual and isVirtual == true) then
            local okFilm, film = LrTasks.pcall(photo.getPropertyForPlugin, photo, _PLUGIN, 'sfFilm')
            local okParams, paramsJson = LrTasks.pcall(photo.getPropertyForPlugin, photo, _PLUGIN, 'sfParams')
            local isRender = okFilm and type(film) == 'string' and trim(film) ~= ''
            local hasParams = okParams and type(paramsJson) == 'string' and paramsJson ~= ''
            if isRender or hasParams then
                local okPath, path = LrTasks.pcall(photo.getRawMetadata, photo, 'path')
                if not okPath then path = nil end
                local recipe, recipeErr
                if path and path ~= '' then recipe, recipeErr = Recipe.read(path) end
                local fallback
                if hasParams then
                    local okDecode, decoded = pcall(JSON.decode, paramsJson)
                    if okDecode and type(decoded) == 'table' then
                        fallback = Params.presetSettings(decoded)
                    end
                end
                local id = photo.localIdentifier or path
                if id and not seen[id] then
                    seen[id] = true
                    entries[#entries + 1] = RenderHistory.describe {
                        id = id,
                        photo = photo,
                        path = path,
                        film = isRender and film or nil,
                        recipe = recipe,
                        recipeErr = recipeErr,
                        fallbackSettings = fallback,
                        currentEngine = opts.currentEngine,
                        filmNames = opts.filmNames,
                    }
                end
            end
        end
    end
    return entries
end

function RenderHistory.counts(entries)
    local counts = { total = #(entries or {}), current = 0, outdated = 0,
                     unusable = 0, unknown = 0 }
    for _, entry in ipairs(entries or {}) do
        if entry.status == 'current' then
            counts.current = counts.current + 1
        elseif entry.status == 'outdated' then
            counts.outdated = counts.outdated + 1
        elseif entry.status == 'unknown' then
            counts.unknown = counts.unknown + 1
        else
            -- missing, invalid and recipes from a newer plugin: not usable here.
            counts.unusable = counts.unusable + 1
        end
    end
    return counts
end

local RANK = { outdated = 1, missing = 2, invalid = 2, newer = 3, unknown = 4, current = 5 }

--[[ Sorted copy: photos that need attention first, then newest first, then by
     film name and id so the order is stable. ]]
function RenderHistory.sort(entries)
    local out = {}
    for i, entry in ipairs(entries or {}) do out[i] = entry end
    table.sort(out, function(a, b)
        local ra, rb = RANK[a.status] or 6, RANK[b.status] or 6
        if ra ~= rb then return ra < rb end
        local da, db = tostring(a.created or ''), tostring(b.created or '')
        if da ~= db then return da > db end
        local fa, fb = tostring(a.filmName or a.id or ''), tostring(b.filmName or b.id or '')
        if fa ~= fb then return fa < fb end
        return tostring(a.id or '') < tostring(b.id or '')
    end)
    return out
end

-- mode: 'all' (default), 'attention' (anything not up to date) or 'current'.
function RenderHistory.filter(entries, mode)
    local out = {}
    for _, entry in ipairs(entries or {}) do
        local keep = true
        if mode == 'attention' then
            keep = entry.status ~= 'current'
        elseif mode == 'current' then
            keep = entry.status == 'current'
        end
        if keep then out[#out + 1] = entry end
    end
    return RenderHistory.sort(out)
end

function RenderHistory.statusText(status)
    local key = STATUS_LABEL[status]
    if key then return T(key) end
    return tostring(status or '')
end

local function statusTip(entry, currentLabel)
    local status = entry.status
    if status == 'outdated' then
        return T('history.status.outdated.tip',
            entry.engineLabel ~= '' and entry.engineLabel or T('history.engine.unknown'), currentLabel)
    end
    if status == 'missing' then return T('history.status.missing.tip') end
    if status == 'invalid' then return T('history.status.invalid.tip', tostring(entry.recipeErr or '')) end
    if status == 'newer' then return T('history.status.newer.tip') end
    if status == 'unknown' then return T('history.status.unknown.tip') end
    if status == 'current' then return T('history.status.current.tip') end
    return nil
end

local function header(f, countText)
    return f:row {
        spacing = 14,
        fill_horizontal = 1,
        Help.logo(f, 110),
        f:column {
            spacing = 2,
            fill_horizontal = 1,
            f:static_text { title = T('history.title'), font = '<system/bold>' },
            f:static_text { title = T('history.subtitle'), font = '<system/small>' },
        },
        f:static_text { title = countText, font = '<system/bold>', alignment = 'right' },
    }
end

local function selectedIds(props, entries)
    local ids = {}
    for _, entry in ipairs(entries) do
        if entry.canRerender and props[selKey(entry)] then ids[#ids + 1] = entry.id end
    end
    return ids
end

local function controls(f, props, all, request)
    local items = {}
    for i, item in ipairs(FILTERS) do
        items[i] = { title = T(item.key), value = item.value }
    end
    local function setSelected(predicate, value)
        for _, entry in ipairs(all) do
            if entry.canRerender and (not predicate or predicate(entry)) then
                props[selKey(entry)] = value
            end
        end
    end
    return f:column {
        spacing = f:control_spacing(),
        f:row {
            spacing = 8,
            fill_horizontal = 1,
            f:static_text { title = T('history.show'), tooltip = T('history.show.tip') },
            f:popup_menu { value = bind('filter'), items = items, tooltip = T('history.show.tip') },
            f:push_button {
                title = T('history.applyFilter'),
                tooltip = T('history.applyFilter.tip'),
                action = function() request { type = 'filter', mode = props.filter or 'all' } end,
            },
            f:spacer { fill_horizontal = 1 },
        },
        f:row {
            spacing = 8,
            fill_horizontal = 1,
            f:push_button {
                title = T('history.selectOutdated'),
                tooltip = T('history.selectOutdated.tip'),
                action = function()
                    setSelected(function(entry) return SELECTABLE[entry.status] == true end, true)
                end,
            },
            f:push_button {
                title = T('history.clearSelection'),
                tooltip = T('history.clearSelection.tip'),
                action = function() setSelected(nil, false) end,
            },
            f:spacer { fill_horizontal = 1 },
            f:push_button {
                title = T('history.rerender'),
                tooltip = T('history.rerender.tip'),
                action = function()
                    if #selectedIds(props, all) == 0 then
                        LrDialogs.message('spektrafilm', T('history.selectNone'), 'info')
                        return
                    end
                    request { type = 'rerender' }
                end,
            },
        },
    }
end

local function columnHeader(f)
    local function label(text, width)
        return f:static_text {
            title = text,
            font = '<system/small>',
            width = width,
            truncation = 'tail',
        }
    end
    return f:row {
        spacing = COL_GAP,
        f:spacer { width = COL_CHECK },
        label(T('history.col.file'), COL_FILE),
        label(T('history.col.film'), COL_FILM),
        label(T('history.col.engine'), COL_ENGINE),
        label(T('history.col.date'), COL_DATE),
        label(T('history.col.status'), COL_STATUS),
    }
end

local function entryRow(f, entry, currentLabel)
    local checkbox
    if entry.canRerender then
        checkbox = f:checkbox {
            title = '',
            value = bind(selKey(entry)),
            tooltip = T('history.select.tip', entry.filmName ~= '' and entry.filmName or entry.id),
        }
    else
        checkbox = f:spacer { width = COL_CHECK }
    end
    local name = entry.filmName or entry.film or ''
    local fileName = entry.path and LrPathUtils.leafName(entry.path) or ''
    if fileName == '' then fileName = entry.id and tostring(entry.id) or '' end
    local date = entry.created ~= '' and entry.created or T('history.noDate')
    local engineText = entry.engineLabel ~= '' and entry.engineLabel or T('history.engine.unknown')
    local attention = entry.status ~= 'current' and entry.status ~= 'unknown'
    return f:row {
        spacing = COL_GAP,
        checkbox,
        f:static_text {
            title = fileName,
            width = COL_FILE,
            truncation = 'tail',
            tooltip = entry.path or fileName,
        },
        f:static_text {
            title = name,
            width = COL_FILM,
            truncation = 'tail',
            tooltip = entry.film ~= '' and (name .. ' (' .. entry.film .. ')') or name,
        },
        f:static_text {
            title = engineText,
            width = COL_ENGINE,
            truncation = 'tail',
            tooltip = entry.engine and entry.engine.commit or engineText,
        },
        f:static_text {
            title = date,
            width = COL_DATE,
            truncation = 'tail',
            tooltip = date,
        },
        f:static_text {
            title = RenderHistory.statusText(entry.status),
            width = COL_STATUS,
            truncation = 'tail',
            font = attention and '<system/bold>' or '<system/small>',
            tooltip = statusTip(entry, currentLabel),
        },
    }
end

--[[ View tree of the manager. Exposed so it can be tested without Lightroom.
     opts: entries (shown), all (all entries), filter, currentEngineLabel,
     onAction(action). Checkbox values are stored in props. ]]
function RenderHistory.view(f, props, opts)
    opts = opts or {}
    if props.filter == nil then props.filter = opts.filter or 'all' end
    local entries = opts.entries or {}
    local all = opts.all or entries
    local onAction = opts.onAction or function() end
    local currentLabel = opts.currentEngineLabel or T('history.engine.unknown')
    local counts = RenderHistory.counts(all)
    local function request(action)
        action.selected = selectedIds(props, all)
        onAction(action)
    end
    local countText = (#entries == counts.total)
        and T('history.results', counts.total)
        or T('history.resultsFiltered', #entries, counts.total)
    local summary = T('history.summary', counts.total, counts.outdated, counts.unusable)
    if counts.unknown > 0 then
        summary = summary .. '\n' .. T('history.summary.unknown', counts.unknown)
    end

    local children = {
        header(f, countText),
        f:static_text {
            title = T('history.currentEngine', currentLabel),
            font = '<system/small>',
            width = WIDTH - 40,
            height_in_lines = 2,
            truncation = 'tail',
        },
        f:static_text {
            title = summary,
            font = '<system/small>',
            width = WIDTH - 40,
            height_in_lines = 3,
        },
        f:separator { fill_horizontal = 1 },
        controls(f, props, all, request),
        f:separator { fill_horizontal = 1 },
    }

    if #entries == 0 then
        local empty = {
            spacing = f:control_spacing() + 4,
            f:spacer { height = 24 },
            f:static_text {
                title = counts.total == 0 and T('history.empty') or T('history.noFilterResults'),
                width_in_chars = 70,
                alignment = 'center',
            },
        }
        if counts.total > 0 then
            empty[#empty + 1] = f:row {
                f:spacer { fill_horizontal = 1 },
                f:push_button {
                    title = T('history.showAll'),
                    action = function() request { type = 'filter', mode = 'all' } end,
                },
                f:spacer { fill_horizontal = 1 },
            }
        end
        children[#children + 1] = f:column(empty)
    else
        local rows = { columnHeader(f) }
        for _, entry in ipairs(entries) do
            rows[#rows + 1] = entryRow(f, entry, currentLabel)
        end
        children[#children + 1] = f:scrolled_view {
            width = WIDTH,
            height = SCROLL_HEIGHT,
            horizontal_scroller = false,
            vertical_scroller = true,
            f:column { spacing = 6, unpack(rows) },
        }
    end

    children[#children + 1] = f:separator { fill_horizontal = 1 }
    children[#children + 1] = f:static_text {
        title = T('history.footer'),
        font = '<system/small>',
        width_in_chars = 88,
        height_in_lines = 3,
    }
    return f:column {
        width = WIDTH,
        spacing = f:control_spacing() + 2,
        -- Bind the view to the property table; without this the popup and the
        -- checkboxes would not read or update props (they would show empty).
        bind_to_object = props,
        unpack(children),
    }
end

local function present(entries, shown, state, currentLabel)
    return LrFunctionContext.callWithContext('spektrafilm rendered photos', function(context)
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        props.filter = state.filter or 'all'
        for _, entry in ipairs(entries) do
            props[selKey(entry)] = state.selected[entry.id] == true
        end
        local contents
        local requested
        local function request(action)
            requested = action
            LrDialogs.stopModalWithResult(contents, 'other')
        end
        contents = RenderHistory.view(f, props, {
            entries = shown,
            all = entries,
            filter = state.filter,
            currentEngineLabel = currentLabel,
            onAction = request,
        })
        local result = LrDialogs.presentModalDialog {
            title = T('history.windowTitle'),
            contents = contents,
            actionVerb = T('history.close'),
            cancelVerb = '< exclude >',
        }
        if result == 'other' and requested then return requested end
        return { type = 'close', selected = {} }
    end)
end

--[[ Engine identity used for comparisons. For the bundled engine the pinned
     commit is known without starting Python; a custom source is asked from the
     bridge, because its commit may differ from the bundled pin. ]]
function RenderHistory.currentEngine()
    local prefs = LrPrefs.prefsForPlugin()
    if not (prefs.spektrafilmSource and prefs.spektrafilmSource ~= '') then
        return { commit = Runtime.SPEKTRAFILM_COMMIT }
    end
    if not Runtime.isReady() then return nil end
    local ok, data = LrTasks.pcall(Runtime.callBridge, { 'doctor' })
    if not ok or type(data) ~= 'table' then return nil end
    return {
        commit = data.commit or data.spektrafilm_commit,
        version = data.version or data.spektrafilm,
    }
end

local function filmNames()
    local names = {}
    if not Runtime.isReady() then return names end
    local ok, data = LrTasks.pcall(Runtime.profiles)
    if ok and type(data) == 'table' then
        for _, profile in ipairs(data.films or {}) do
            if profile.id and profile.name then names[profile.id] = profile.name end
        end
    end
    return names
end

--[[ Opens the manager and keeps the filter and selection while the view is
     rebuilt. Re-rendering is confirmed by RenderTask and runs asynchronously. ]]
function RenderHistory.run()
    -- catalog:getAllPhotos() waits for the catalog and Lightroom only allows
    -- that inside a task ("We can only wait from within a task"), so the whole
    -- scan and the modal loop must run asynchronously.
    LrTasks.startAsyncTask(function()
        local ok, err = LrTasks.pcall(function()
            local photos = {}
            local okCatalog, catalog = LrTasks.pcall(LrApplication.activeCatalog)
            if okCatalog and catalog then
                local okPhotos, all = LrTasks.pcall(catalog.getAllPhotos, catalog)
                if okPhotos and type(all) == 'table' then photos = all end
            end
            local current = RenderHistory.currentEngine()
            local currentLabel = RenderHistory.engineLabel(current)
            local entries = RenderHistory.scan(photos, {
                currentEngine = current,
                filmNames = filmNames(),
            })
            local state = { filter = 'all', selected = {} }
            while true do
                local shown = RenderHistory.filter(entries, state.filter)
                local action = present(entries, shown, state, currentLabel)
                local selected = {}
                for _, id in ipairs(action.selected or {}) do selected[id] = true end
                state.selected = selected
                if action.type == 'close' then
                    return nil
                elseif action.type == 'filter' then
                    state.filter = action.mode or 'all'
                elseif action.type == 'rerender' then
                    local chosen = {}
                    for _, entry in ipairs(entries) do
                        if state.selected[entry.id] and entry.canRerender then
                            chosen[#chosen + 1] = entry
                        end
                    end
                    if #chosen > 0 then
                        require('RenderTask').rerenderFromRecipes(chosen)
                        return nil
                    end
                end
            end
        end)
        if not ok then
            LrDialogs.message('spektrafilm', T('history.catalogError', tostring(err)), 'critical')
        end
    end)
end

return RenderHistory

--[[ Film Explorer: native film library window.

The catalog grid, search, category navigation, filters, sorting, favorites and
detail view are all LrView controls. A view change closes the current modal and
reopens it with the new state; LrView does not support replacing the contents
of a displayed scrolled_view. Try closes the Explorer and hands the selected
profile id to the existing RenderTask workflow. ]]

local LrBinding = import 'LrBinding'
local LrDialogs = import 'LrDialogs'
local LrFileUtils = import 'LrFileUtils'
local LrFunctionContext = import 'LrFunctionContext'
local LrPathUtils = import 'LrPathUtils'
local LrTasks = import 'LrTasks'
local LrView = import 'LrView'

local FilmCatalog = require 'FilmCatalog'
local FilmFavorites = require 'FilmFavorites'
local FilmExplorerWeb = require 'FilmExplorerWeb'
local Help = require 'Help'
local I18n = require 'I18n'

local FilmExplorer = {}

local T = I18n.t
local bind = LrView.bind
local unpack = unpack

local COLUMNS = 3
local CARD_WIDTH = 224
local CARD_GAP = 10
local GRID_WIDTH = COLUMNS * CARD_WIDTH + (COLUMNS - 1) * CARD_GAP
local SCROLLER_WIDTH = GRID_WIDTH + 18
local SCROLLER_HEIGHT = 430
local CARD_IMAGE_WIDTH = CARD_WIDTH - 32
local CARD_IMAGE_HEIGHT = 128
local DETAIL_IMAGE_WIDTH = 480
local DETAIL_IMAGE_HEIGHT = 320
local DETAIL_WIDTH = 684
local CATEGORY_COLUMNS = 3

local SORT_OPTIONS = {
    { titleKey = 'explorer.sort.name_asc', value = 'name_asc' },
    { titleKey = 'explorer.sort.name_desc', value = 'name_desc' },
    { titleKey = 'explorer.sort.manufacturer', value = 'manufacturer' },
    { titleKey = 'explorer.sort.iso_asc', value = 'iso_asc' },
    { titleKey = 'explorer.sort.iso_desc', value = 'iso_desc' },
}

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

local function typeLabelFromId(kind)
    if type(kind) ~= 'string' or kind == '' then return '' end
    local key = 'explorer.type.' .. kind
    local label = T(key)
    if label == key then return kind end
    return label
end

local function typeLabel(film)
    return typeLabelFromId(film and film.type)
end

local function categoryLabel(category)
    local labels = type(category.labels) == 'table' and category.labels or {}
    local value = labels.en
    if type(value) == 'string' and value ~= '' then return value end
    return tostring(category.id or '')
end

local function variantLabel(profile)
    if not profile then return '' end
    if profile.variant == 'base' then return T('explorer.variant.base') end
    if profile.variant == 'push1' or profile.variant == 'push2' then
        return T('explorer.variant.push', tonumber(profile.push_stops) or
            (profile.variant == 'push1' and 1 or 2))
    end
    return profile.label or tostring(profile.variant or profile.id)
end

local function metadataText(film)
    local parts = {}
    if type(film.manufacturer) == 'string' and film.manufacturer ~= '' then
        parts[#parts + 1] = film.manufacturer
    end
    local kind = typeLabel(film)
    if kind ~= '' then parts[#parts + 1] = kind end
    if type(film.speed_label) == 'string' and film.speed_label ~= '' then
        parts[#parts + 1] = film.speed_label
    elseif film.iso ~= nil then
        parts[#parts + 1] = 'ISO ' .. tostring(film.iso)
    end
    if type(film.process) == 'string' and film.process ~= '' then parts[#parts + 1] = film.process end
    return table.concat(parts, ' · ')
end

local function isCinema(film)
    for _, tag in ipairs(type(film.tags) == 'table' and film.tags or {}) do
        if tag == 'cinema' then return true end
    end
    return false
end

local function imagePath(film, full)
    local relative = film.thumbnail
    if full and type(film.image) == 'table' and type(film.image.file) == 'string' then
        relative = film.image.file
    end
    if type(relative) == 'string' and relative ~= '' then
        local path = relative
        if path:sub(1, 1) ~= '/' and not path:match('^%a:[/\\]') then
            path = LrPathUtils.child(_PLUGIN.path, path)
        end
        if LrFileUtils.exists(path) == 'file' then return path end
    end
    return LrPathUtils.child(LrPathUtils.child(_PLUGIN.path, 'resources'), 'preview_placeholder.png')
end

-- Keep optional editorial blocks out of the view entirely when they are empty.
local function fieldText(value)
    if type(value) == 'string' then return trim(value) end
    if type(value) == 'number' then return tostring(value) end
    if type(value) == 'table' then
        local parts = {}
        for _, child in pairs(value) do
            local s = fieldText(child)
            if s ~= '' then parts[#parts + 1] = s end
        end
        return table.concat(parts, '\n')
    end
    return ''
end

local function imageCreditText(film)
    local image = type(film.image) == 'table' and film.image or nil
    if not image or image.kind ~= 'simulation' or type(image.photographer) ~= 'string' then
        return nil
    end
    return T('explorer.sample.credit', image.photographer, image.source or '',
        image.license or '')
end

local function imageCreditTooltip(film)
    local image = type(film.image) == 'table' and film.image or nil
    if not image then return nil end
    local parts = {}
    if type(image.alt) == 'string' and image.alt ~= '' then parts[#parts + 1] = image.alt end
    if type(image.source_page) == 'string' and image.source_page ~= '' then
        parts[#parts + 1] = image.source_page
    end
    return table.concat(parts, '\n')
end

local function header(f, countText, onOpenHtml)
    return f:row {
        spacing = 14,
        fill_horizontal = 1,
        Help.logo(f, 128),
        f:column {
            spacing = 2,
            fill_horizontal = 1,
            f:static_text { title = T('explorer.title'), font = '<system/bold>' },
            f:static_text { title = T('explorer.subtitle'), font = '<system/small>' },
        },
        f:static_text {
            title = countText,
            font = '<system/bold>',
            alignment = 'right',
        },
        -- The HTML companion is generated from the same catalog and receives
        -- the current state in its URL fragment; the native window stays open.
        f:push_button {
            title = T('explorer.web.open'),
            tooltip = T('explorer.web.tip'),
            action = function() if onOpenHtml then onOpenHtml() end end,
        },
    }
end

local function searchRow(f, props, onAction)
    return f:row {
        spacing = 8,
        fill_horizontal = 1,
        f:edit_field {
            value = bind('search'),
            immediate = true,
            width = 508,
            placeholder_string = T('explorer.search.placeholder'),
            tooltip = T('explorer.search.tip'),
        },
        f:push_button {
            title = T('explorer.search'),
            tooltip = T('explorer.search.tip'),
            action = function() onAction { type = 'search', query = props.search } end,
        },
        f:push_button {
            title = T('explorer.clear'),
            tooltip = T('explorer.clear.tip'),
            action = function() onAction { type = 'clear' } end,
        },
    }
end

local function categoryNavigation(f, props, opts)
    local categories = opts.categories or {}
    local counts = opts.counts or {}
    local rows = {}
    for first = 1, #categories, CATEGORY_COLUMNS do
        local row = { spacing = 8 }
        for i = first, math.min(first + CATEGORY_COLUMNS - 1, #categories) do
            local category = categories[i]
            local title = categoryLabel(category) .. ' (' .. tostring(counts[category.id] or 0) .. ')'
            row[#row + 1] = f:radio_button {
                title = title,
                value = bind('category'),
                checked_value = category.id,
                width = 220,
                tooltip = title,
            }
        end
        rows[#rows + 1] = f:row(row)
    end
    return f:column { spacing = 8, unpack(rows) }
end

local function filterRow(f, props, opts, onAction)
    local facets = opts.facets or {}
    local manufacturers = { { title = T('explorer.filter.anyManufacturer'), value = '' } }
    for _, maker in ipairs(facets.manufacturers or {}) do
        manufacturers[#manufacturers + 1] = { title = maker, value = maker }
    end
    local types = { { title = T('explorer.filter.anyType'), value = '' } }
    for _, kind in ipairs(facets.types or {}) do
        types[#types + 1] = { title = typeLabelFromId(kind), value = kind }
    end
    local isos = { { title = T('explorer.filter.anyIso'), value = '' } }
    for _, iso in ipairs(facets.isos or {}) do
        isos[#isos + 1] = { title = 'ISO ' .. tostring(iso), value = iso }
    end
    local sortItems = {}
    for i, option in ipairs(SORT_OPTIONS) do
        sortItems[i] = { title = T(option.titleKey), value = option.value }
    end
    return f:column {
        spacing = 8,
        f:row {
            spacing = 8,
            fill_horizontal = 1,
            f:static_text { title = T('explorer.filter.manufacturer') },
            f:popup_menu { value = bind('manufacturer'), items = manufacturers, width = 172 },
            f:static_text { title = T('explorer.filter.type') },
            f:popup_menu { value = bind('typeFilter'), items = types, width = 172 },
        },
        f:row {
            spacing = 8,
            fill_horizontal = 1,
            f:static_text { title = T('explorer.filter.iso') },
            f:popup_menu {
                value = bind('isoFilter'),
                items = isos,
                width = 112,
                enabled = #isos > 1,
            },
            f:static_text { title = T('explorer.sort.label') },
            f:popup_menu { value = bind('sort'), items = sortItems, width = 186 },
            f:spacer { fill_horizontal = 1 },
            f:push_button {
                title = T('explorer.filter.clear'),
                tooltip = T('explorer.filter.clear.tip'),
                enabled = opts.hasFilters == true,
                action = function() onAction { type = 'clearFilters' } end,
            },
        },
    }
end

local function filmCard(f, film, isFavorite, onAction)
    local meta = metadataText(film)
    if isCinema(film) then meta = meta .. ' · ' .. T('explorer.tag.cinema') end
    return f:group_box {
        show_title = false,
        width = CARD_WIDTH,
        spacing = 6,
        f:picture {
            value = imagePath(film, false),
            width = CARD_IMAGE_WIDTH,
            height = CARD_IMAGE_HEIGHT,
        },
        f:static_text {
            title = film.name,
            font = '<system/bold>',
            width = CARD_IMAGE_WIDTH,
            height_in_lines = 2,
            truncation = 'tail',
            tooltip = film.name,
        },
        f:static_text {
            title = meta,
            font = '<system/small>',
            width = CARD_IMAGE_WIDTH,
            height_in_lines = 2,
            truncation = 'tail',
            tooltip = meta,
        },
        f:row {
            spacing = 4,
            f:push_button {
                title = T('explorer.details'),
                tooltip = T('explorer.details.tip', film.name),
                action = function() onAction { type = 'details', id = film.id } end,
            },
            f:spacer { fill_horizontal = 1 },
            f:push_button {
                title = isFavorite and '★' or '☆',
                width = 30,
                tooltip = T(isFavorite and 'explorer.favorite.remove' or 'explorer.favorite.add'),
                action = function()
                    onAction { type = 'favorite', id = film.id, value = not isFavorite }
                end,
            },
        },
    }
end

local function cardGrid(f, films, favoriteIds, onAction)
    local rows = {}
    for first = 1, #films, COLUMNS do
        local cells = {}
        for column = 0, COLUMNS - 1 do
            local film = films[first + column]
            if film then
                cells[#cells + 1] = filmCard(f, film,
                    favoriteIds ~= nil and favoriteIds[film.id] == true, onAction)
            else
                cells[#cells + 1] = f:spacer { width = CARD_WIDTH }
            end
        end
        rows[#rows + 1] = f:row { spacing = CARD_GAP, fill_horizontal = 1, unpack(cells) }
    end
    return f:column(rows)
end

local function resultsText(matches, total, query)
    if trim(query or '') ~= '' then
        return T('explorer.results.query', #matches, total, trim(query))
    end
    if #matches ~= total then return T('explorer.results.filtered', #matches, total) end
    return T('explorer.results.all', total)
end

local function emptyState(f, opts, onAction)
    local total = opts.total or 0
    local titleKey, buttonKey, action
    if total == 0 then
        titleKey = 'explorer.emptyCatalog'
    elseif trim(opts.query or '') ~= '' then
        titleKey, buttonKey = 'explorer.noResults', 'explorer.clearSearch'
        action = { type = 'clear' }
    elseif opts.hasFilters then
        titleKey, buttonKey = 'explorer.noFilterResults', 'explorer.filter.clear'
        action = { type = 'clearFilters' }
    elseif opts.category and opts.category.kind ~= 'all' then
        titleKey, buttonKey = 'explorer.noCategoryResults', 'explorer.showAll'
        action = { type = 'allFilms' }
    else
        titleKey = 'explorer.noResults'
    end
    local empty = {
        spacing = f:control_spacing() + 4,
        f:spacer { height = 24 },
        f:static_text {
            title = T(titleKey),
            width_in_chars = 60,
            alignment = 'center',
        },
    }
    if buttonKey then
        empty[#empty + 1] = f:row {
            f:spacer { fill_horizontal = 1 },
            f:push_button { title = T(buttonKey), action = function() onAction(action) end },
            f:spacer { fill_horizontal = 1 },
        }
    end
    return f:column(empty)
end

--[[ Catalog view. Exposed so the view tree can be exercised without opening a
     real Lightroom modal. opts: films, total, query, categories, counts,
     category, facets, hasFilters, favoriteIds, onAction. ]]
function FilmExplorer.catalogView(f, props, opts)
    local films = opts.films or {}
    local total = opts.total or #films
    local onAction = opts.onAction or function() end
    local children = {
        header(f, T('explorer.results.all', total), opts.onOpenHtml),
        f:static_text {
            title = T('explorer.content.note'),
            font = '<system/small>',
            width_in_chars = 88,
            height_in_lines = 3,
        },
        f:separator { fill_horizontal = 1 },
        searchRow(f, props, onAction),
        categoryNavigation(f, props, opts),
        filterRow(f, props, opts, onAction),
        f:separator { fill_horizontal = 1 },
        f:static_text {
            title = resultsText(films, total, opts.query),
            font = '<system/bold>',
        },
    }

    if #films == 0 then
        children[#children + 1] = emptyState(f, opts, onAction)
    else
        children[#children + 1] = f:scrolled_view {
            width = SCROLLER_WIDTH,
            height = SCROLLER_HEIGHT,
            horizontal_scroller = false,
            vertical_scroller = true,
            cardGrid(f, films, opts.favoriteIds, onAction),
        }
    end
    return f:column {
        bind_to_object = props,
        width = SCROLLER_WIDTH,
        spacing = f:control_spacing() + 2,
        unpack(children),
    }
end

local function editorialSection(f, headingKey, value)
    local text = fieldText(value)
    if text == '' then return nil end
    return {
        spacing = 4,
        f:static_text { title = T(headingKey), font = '<system/bold>' },
        f:static_text { title = text, width = DETAIL_WIDTH - 28, height_in_lines = -1 },
    }
end

--[[ Detail view for one catalog film. opts: film, isFavorite, onAction.
     The action row is outside the scrolling editorial area so Try remains
     visible for long descriptions on small screens. ]]
function FilmExplorer.detailView(f, props, opts)
    local film = opts.film
    local onAction = opts.onAction or function() end
    local isFavorite = opts.isFavorite == true
    local children = {
        f:row {
            spacing = 14,
            fill_horizontal = 1,
            Help.logo(f, 100),
            f:column {
                spacing = 2,
                fill_horizontal = 1,
                f:static_text {
                    title = film.name,
                    font = '<system/bold>',
                    width = DETAIL_WIDTH - 140,
                    height_in_lines = 2,
                    truncation = 'tail',
                    tooltip = film.name,
                },
                f:static_text { title = metadataText(film), font = '<system/small>' },
            },
        },
        f:picture {
            value = imagePath(film, true),
            width = DETAIL_IMAGE_WIDTH,
            height = DETAIL_IMAGE_HEIGHT,
        },
    }
    local credit = imageCreditText(film)
    if credit then
        children[#children + 1] = f:static_text {
            title = credit,
            font = '<system/small>',
            width = DETAIL_WIDTH - 28,
            height_in_lines = -1,
            tooltip = imageCreditTooltip(film),
        }
    end

    local description = editorialSection(f, 'explorer.field.description', film.description)
    if description then children[#children + 1] = f:column(description) end
    local characteristics = editorialSection(f, 'explorer.field.characteristics', film.characteristics)
    if characteristics then children[#children + 1] = f:column(characteristics) end
    local use = editorialSection(f, 'explorer.field.recommendedUse', film.recommended_use)
    if use then children[#children + 1] = f:column(use) end
    local notes = editorialSection(f, 'explorer.field.notes', film.notes)
    if notes then children[#children + 1] = f:column(notes) end

    children[#children + 1] = f:separator { fill_horizontal = 1 }
    children[#children + 1] = f:static_text {
        title = T('explorer.profile.section'),
        font = '<system/bold>',
    }
    local profiles = type(film.profiles) == 'table' and film.profiles or {}
    if #profiles > 1 then
        local items = {}
        for i, profile in ipairs(profiles) do
            items[i] = { title = variantLabel(profile), value = profile.id }
        end
        children[#children + 1] = f:popup_menu {
            value = bind('profile'),
            items = items,
            width = 360,
            tooltip = T('explorer.profile.tip'),
        }
        children[#children + 1] = f:static_text {
            title = T('explorer.profile.hint'),
            font = '<system/small>',
            width_in_chars = 70,
            height_in_lines = 2,
        }
    elseif #profiles == 1 then
        children[#children + 1] = f:static_text { title = variantLabel(profiles[1]) }
    else
        children[#children + 1] = f:static_text {
            title = T('explorer.profile.none'),
            font = '<system/small>',
        }
    end

    local actions = f:row {
        spacing = 10,
        fill_horizontal = 1,
        f:push_button {
            title = T('explorer.try'),
            tooltip = T('explorer.try.tip'),
            enabled = #profiles > 0,
            action = function() onAction { type = 'try', profileId = props.profile } end,
        },
        f:push_button {
            title = T('explorer.web.open'),
            tooltip = T('explorer.web.tip'),
            action = function() if opts.onOpenHtml then opts.onOpenHtml() end end,
        },
        f:spacer { fill_horizontal = 1 },
        f:push_button {
            title = T(isFavorite and 'explorer.favorite.remove' or 'explorer.favorite.add'),
            tooltip = T(isFavorite and 'explorer.favorite.remove' or 'explorer.favorite.add'),
            action = function()
                onAction {
                    type = 'favorite', id = film.id, value = not isFavorite,
                    profileId = props.profile,
                }
            end,
        },
    }

    return f:column {
        bind_to_object = props,
        width = DETAIL_WIDTH,
        spacing = f:control_spacing() + 2,
        f:scrolled_view {
            width = DETAIL_WIDTH,
            height = 510,
            horizontal_scroller = false,
            vertical_scroller = true,
            f:column {
                width = DETAIL_WIDTH - 20,
                spacing = f:control_spacing() + 4,
                unpack(children),
            },
        },
        f:separator { fill_horizontal = 1 },
        actions,
    }
end

local function catalogPath()
    return LrPathUtils.child(_PLUGIN.path, 'film-catalog.json')
end

local function validSort(value)
    for _, option in ipairs(SORT_OPTIONS) do
        if option.value == value then return value end
    end
    return 'name_asc'
end

local function hasActiveFilters(filters)
    return trim(filters.manufacturer) ~= '' or trim(filters.type) ~= ''
        or trim(filters.iso) ~= ''
end

-- Open the HTML companion. It receives the applied search, category, filters,
-- sort, favorites and, from a detail view, the selected film. Missing pages or
-- a browser that cannot be started produce a message instead of doing nothing.
local function openWeb(state, favorites, filmId)
    local _, err = FilmExplorerWeb.open(state, favorites, filmId)
    if err then
        LrDialogs.message(T('explorer.web.error.title'), T('explorer.web.error'), 'warning')
    end
end

local function presentCatalog(catalog, state, favorites)
    return LrFunctionContext.callWithContext('spektrafilm film explorer', function(context)
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        local facets = FilmCatalog.facets(catalog)
        local selection = FilmCatalog.results(catalog, {
            query = state.query,
            category = state.category,
            manufacturer = state.filters.manufacturer,
            type = state.filters.type,
            iso = state.filters.iso,
            sort = state.sort,
            favorites = favorites.ids,
        })
        local filterActive = hasActiveFilters(state.filters)
        props.search = state.query or ''
        props.category = selection.category and selection.category.id or 'all'
        props.manufacturer = state.filters.manufacturer or ''
        props.typeFilter = state.filters.type or ''
        props.isoFilter = state.filters.iso or ''
        props.sort = validSort(state.sort)
        local contents
        local requested
        local function request(action)
            if requested then return end
            requested = action
            if contents then LrDialogs.stopModalWithResult(contents, 'other') end
        end
        -- LrView radio buttons and popup menus change through bindings, not
        -- action callbacks. Observers commit the selection by rebuilding the
        -- modal, in the same way the existing plugin dialogs do.
        props:addObserver('category', function(_, _, value)
            if requested or value == nil then return end
            request { type = 'category', value = value }
        end)
        local function observeField(key, eventType, field)
            props:addObserver(key, function(_, _, value)
                if requested then return end
                request { type = eventType, field = field, value = value or '' }
            end)
        end
        observeField('manufacturer', 'setFilter', 'manufacturer')
        observeField('typeFilter', 'setFilter', 'type')
        observeField('isoFilter', 'setFilter', 'iso')
        observeField('sort', 'sort', nil)

        contents = FilmExplorer.catalogView(f, props, {
            films = selection.films,
            total = selection.total,
            query = state.query,
            categories = catalog.categories,
            counts = selection.counts,
            category = selection.category,
            facets = facets,
            hasFilters = filterActive,
            favoriteIds = favorites.ids,
            onAction = request,
            onOpenHtml = function() openWeb(state, favorites) end,
        })
        local result = LrDialogs.presentModalDialog {
            title = T('explorer.windowTitle'),
            contents = contents,
            actionVerb = T('explorer.close'),
            cancelVerb = '< exclude >',
        }
        if result == 'other' and requested then return requested end
        return { type = 'close' }
    end)
end

local function presentDetail(film, favorites, state)
    return LrFunctionContext.callWithContext('spektrafilm film details', function(context)
        local f = LrView.osFactory()
        local props = LrBinding.makePropertyTable(context)
        local selected = state.detailProfile and FilmCatalog.findProfile(film, state.detailProfile) or nil
        local profile = selected or FilmCatalog.defaultProfile(film)
        props.profile = profile and profile.id or ''
        local contents
        local requested
        local function request(action)
            if requested then return end
            requested = action
            if contents then LrDialogs.stopModalWithResult(contents, 'other') end
        end
        contents = FilmExplorer.detailView(f, props, {
            film = film,
            isFavorite = FilmFavorites.isFavorite(favorites, film.id),
            onAction = request,
            onOpenHtml = function() openWeb(state, favorites, film.id) end,
        })
        local result = LrDialogs.presentModalDialog {
            title = T('explorer.windowTitle'),
            contents = contents,
            actionVerb = T('explorer.back'),
            cancelVerb = T('explorer.close'),
        }
        if result == 'other' and requested then return requested end
        if result == 'ok' then return { type = 'back' } end
        return { type = 'close' }
    end)
end

local function newFilters()
    return { manufacturer = '', type = '', iso = '' }
end

--[[ Opens the Explorer and preserves the applied search, category, filters,
     sort and the selected variant while moving between catalog and detail.
     opts.onTry(profileId) is called after the Explorer closes; the menu entry
     passes RenderTask.tryFilm so the normal render workflow owns the handoff. ]]
function FilmExplorer.run(opts)
    opts = opts or {}
    LrTasks.startAsyncTask(function()
        local catalog, err = FilmCatalog.load(catalogPath())
        if not catalog then
            LrDialogs.message(T('explorer.catalogError.title'), tostring(err), 'critical')
            return
        end
        local favorites, favoritesErr = FilmFavorites.load()
        if favoritesErr then
            LrDialogs.message(T('explorer.favorites.loadError.title'),
                T('explorer.favorites.loadError', tostring(favoritesErr)), 'warning')
        end
        local state = {
            query = '', detail = nil, detailProfile = nil, category = 'all',
            filters = newFilters(), sort = 'name_asc',
        }
        local tryProfile
        while true do
            local action
            local film = state.detail and FilmCatalog.find(catalog, state.detail) or nil
            if film then
                action = presentDetail(film, favorites, state)
            else
                state.detail = nil
                state.detailProfile = nil
                action = presentCatalog(catalog, state, favorites)
            end
            if action.type == 'close' then break end
            if action.type == 'search' then
                state.query = trim(action.query)
            elseif action.type == 'clear' then
                state.query = ''
            elseif action.type == 'details' then
                state.detail = action.id
                state.detailProfile = nil
            elseif action.type == 'back' then
                state.detail = nil
                state.detailProfile = nil
            elseif action.type == 'category' then
                state.category = action.value
            elseif action.type == 'setFilter' then
                if action.field == 'manufacturer' or action.field == 'type' or action.field == 'iso' then
                    state.filters[action.field] = action.value or ''
                end
            elseif action.type == 'clearFilters' then
                state.filters = newFilters()
            elseif action.type == 'sort' then
                state.sort = validSort(action.value)
            elseif action.type == 'allFilms' then
                state.query, state.category, state.filters, state.detail = '', 'all', newFilters(), nil
            elseif action.type == 'favorite' then
                local was = favorites.ids[action.id] == true
                local want = action.value == nil and (not was) or action.value
                if want ~= was then
                    favorites.ids[action.id] = want or nil
                    local ok, saveErr = FilmFavorites.save(favorites)
                    if not ok then
                        favorites.ids[action.id] = was or nil
                        LrDialogs.message(T('explorer.favorites.saveError.title'),
                            T('explorer.favorites.saveError', tostring(saveErr)), 'warning')
                    end
                end
                if action.profileId then state.detailProfile = action.profileId end
            elseif action.type == 'try' then
                tryProfile = action.profileId
                break
            end
        end
        if tryProfile and opts.onTry then opts.onTry(tryProfile) end
    end)
end

return FilmExplorer

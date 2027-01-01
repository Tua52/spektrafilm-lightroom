--[[ Film Explorer catalog: validation, search index and lookup.

The catalog is content, separate from both the render engine profiles and the
user's favorites. This module has no LrView/LrDialogs dependencies so the
search and lookup rules can be tested without Lightroom. ]]

local JSON = require 'JSON'

local FilmCatalog = {}

FilmCatalog.FORMAT = 'spektrafilm-lr-film-catalog'
FilmCatalog.FORMAT_VERSION = 1

-- Human-readable English type terms for type searches.
local TYPE_TERMS = {
    color_negative = 'color negative color negativ',
    slide = 'color reversal slide reversal',
    bw = 'black white bw',
}

-- Fold common Latin diacritics so a search works with or without accents.
-- Lightroom 5.1 has no UTF-8 case-folding library; the replacements are byte
-- sequences, and only accented letters (never pattern magic characters) occur.
local FOLD = {
    ['á'] = 'a', ['à'] = 'a', ['â'] = 'a', ['ã'] = 'a', ['ä'] = 'a', ['å'] = 'a', ['ā'] = 'a',
    ['ă'] = 'a', ['ą'] = 'a', ['Á'] = 'A', ['À'] = 'A', ['Â'] = 'A', ['Ã'] = 'A', ['Ä'] = 'A',
    ['Å'] = 'A', ['Ā'] = 'A', ['Ă'] = 'A', ['Ą'] = 'A',
    ['ç'] = 'c', ['ć'] = 'c', ['č'] = 'c', ['Ç'] = 'C', ['Ć'] = 'C', ['Č'] = 'C',
    ['ď'] = 'd', ['đ'] = 'd', ['Ď'] = 'D', ['Đ'] = 'D',
    ['é'] = 'e', ['è'] = 'e', ['ê'] = 'e', ['ë'] = 'e', ['ē'] = 'e', ['ė'] = 'e', ['ę'] = 'e',
    ['ě'] = 'e', ['É'] = 'E', ['È'] = 'E', ['Ê'] = 'E', ['Ë'] = 'E', ['Ē'] = 'E', ['Ė'] = 'E',
    ['Ę'] = 'E', ['Ě'] = 'E',
    ['í'] = 'i', ['ì'] = 'i', ['î'] = 'i', ['ï'] = 'i', ['ĩ'] = 'i', ['ī'] = 'i', ['į'] = 'i',
    ['Í'] = 'I', ['Ì'] = 'I', ['Î'] = 'I', ['Ï'] = 'I', ['Ĩ'] = 'I', ['Ī'] = 'I', ['Į'] = 'I',
    ['ł'] = 'l', ['Ł'] = 'L',
    ['ñ'] = 'n', ['ń'] = 'n', ['ň'] = 'n', ['Ñ'] = 'N', ['Ń'] = 'N', ['Ň'] = 'N',
    ['ó'] = 'o', ['ò'] = 'o', ['ô'] = 'o', ['õ'] = 'o', ['ö'] = 'o', ['ø'] = 'o', ['ō'] = 'o',
    ['ő'] = 'o', ['Ő'] = 'O', ['Ó'] = 'O', ['Ò'] = 'O', ['Ô'] = 'O', ['Õ'] = 'O', ['Ö'] = 'O',
    ['Ø'] = 'O', ['Ō'] = 'O',
    ['ß'] = 'ss',
    ['ś'] = 's', ['š'] = 's', ['Ş'] = 's', ['Ś'] = 'S', ['Š'] = 'S',
    ['ú'] = 'u', ['ù'] = 'u', ['û'] = 'u', ['ü'] = 'u', ['ũ'] = 'u', ['ū'] = 'u', ['ů'] = 'u',
    ['ų'] = 'u', ['ű'] = 'u', ['Ú'] = 'U', ['Ù'] = 'U', ['Û'] = 'U', ['Ü'] = 'U', ['Ũ'] = 'U',
    ['Ū'] = 'U', ['Ů'] = 'U', ['Ų'] = 'U', ['Ű'] = 'U',
    ['ý'] = 'y', ['ÿ'] = 'y', ['Ý'] = 'Y', ['Ÿ'] = 'Y',
    ['ź'] = 'z', ['ż'] = 'z', ['ž'] = 'z', ['Ź'] = 'Z', ['Ż'] = 'Z', ['Ž'] = 'Z',
    ['æ'] = 'ae', ['Æ'] = 'AE', ['œ'] = 'oe', ['Œ'] = 'OE',
}

local function trim(s)
    s = tostring(s or '')
    return (s:gsub('^%s+', ''):gsub('%s+$', ''))
end

function FilmCatalog.fold(s)
    s = tostring(s or '')
    for from, to in pairs(FOLD) do
        s = s:gsub(from, to)
    end
    return s:lower()
end

local function scalarParts(value, out)
    if type(value) == 'string' or type(value) == 'number' then
        out[#out + 1] = tostring(value)
    elseif type(value) == 'table' then
        for _, child in pairs(value) do scalarParts(child, out) end
    end
end

-- Field names mirror the future editorial catalog where possible. Missing
-- fields simply contribute nothing; no copy is invented here.
function FilmCatalog.searchText(film)
    local parts = {}
    local function add(value)
        if value ~= nil and tostring(value) ~= '' then parts[#parts + 1] = tostring(value) end
    end
    add(film.id)
    add(film.name)
    add(film.manufacturer)
    if type(film.type) == 'string' then
        add(film.type)
        add((film.type:gsub('_', ' ')))
        add(TYPE_TERMS[film.type])
    end
    if type(film.category) == 'string' then add((film.category:gsub('_', ' '))) end
    for _, tag in ipairs(type(film.tags) == 'table' and film.tags or {}) do
        add((tostring(tag):gsub('_', ' ')))
    end
    for _, profile in ipairs(film.profiles or {}) do
        add(profile.variant)
    end
    for _, key in ipairs({ 'iso', 'speed_label', 'process', 'description', 'characteristics',
            'recommended_use' }) do
        scalarParts(film[key], parts)
    end
    for _, alias in ipairs(type(film.aliases) == 'table' and film.aliases or {}) do add(alias) end
    return FilmCatalog.fold(table.concat(parts, ' '))
end

-- The primary index contains what identifies a film (name, maker, type, tags,
-- ISO and process). Editorial fields are searched only when no film matches all
-- query terms here, so "portra" does not also return every film described as
-- suitable for portraits.
function FilmCatalog.primarySearchText(film)
    local parts = {}
    local function add(value)
        if value ~= nil and tostring(value) ~= '' then parts[#parts + 1] = tostring(value) end
    end
    add(film.id)
    add(film.name)
    add(film.manufacturer)
    if type(film.type) == 'string' then
        add(film.type)
        add((film.type:gsub('_', ' ')))
        add(TYPE_TERMS[film.type])
    end
    if type(film.category) == 'string' then add((film.category:gsub('_', ' '))) end
    for _, tag in ipairs(type(film.tags) == 'table' and film.tags or {}) do
        add((tostring(tag):gsub('_', ' ')))
    end
    for _, profile in ipairs(film.profiles or {}) do add(profile.variant) end
    for _, key in ipairs({ 'iso', 'speed_label', 'process' }) do scalarParts(film[key], parts) end
    for _, alias in ipairs(type(film.aliases) == 'table' and film.aliases or {}) do add(alias) end
    return FilmCatalog.fold(table.concat(parts, ' '))
end

local function copyScalarFields(raw)
    local out = {}
    for key, value in pairs(raw) do
        if type(value) ~= 'function' and not (type(key) == 'string' and key:sub(1, 1) == '_') then
            out[key] = value
        end
    end
    return out
end

local function normalizeCategories(raw)
    local categories, seen = {}, {}
    for _, category in ipairs(type(raw) == 'table' and raw or {}) do
        if type(category) == 'table' and type(category.id) == 'string' and trim(category.id) ~= ''
                and not seen[trim(category.id)] then
            local id = trim(category.id)
            local kind = type(category.kind) == 'string' and category.kind or 'tags'
            if kind == 'all' or kind == 'favorites' or kind == 'tags' then
                local normalized = copyScalarFields(category)
                normalized.id = id
                normalized.kind = kind
                normalized.labels = {}
                local label = type(category.labels) == 'table' and category.labels.en or nil
                if type(label) == 'string' and label ~= '' then
                    normalized.labels.en = label
                end
                normalized.tags = {}
                if kind == 'tags' then
                    for _, tag in ipairs(type(category.tags) == 'table' and category.tags or {}) do
                        if type(tag) == 'string' and tag ~= '' then
                            normalized.tags[#normalized.tags + 1] = tag
                        end
                    end
                end
                if kind ~= 'tags' or #normalized.tags > 0 then
                    seen[id] = true
                    categories[#categories + 1] = normalized
                end
            end
        end
    end
    local hasAll, hasFavorites = false, false
    for _, category in ipairs(categories) do
        if category.kind == 'all' then hasAll = true end
        if category.kind == 'favorites' then hasFavorites = true end
    end
    if not hasAll then
        table.insert(categories, 1, {
            id = 'all', kind = 'all', tags = {},
            labels = { en = 'All Films' },
        })
    end
    if not hasFavorites then
        categories[#categories + 1] = {
            id = 'favorites', kind = 'favorites', tags = {},
            labels = { en = 'Favorites' },
        }
    end
    return categories
end

--[[ Validate a decoded catalog. Invalid individual films/profiles are skipped
     so one bad record cannot break the whole window. Returns the normalized
     catalog or nil plus a fatal format/JSON error. ]]
function FilmCatalog.normalize(raw)
    if type(raw) ~= 'table' then return nil, 'the catalog is not an object' end
    if raw.format ~= FilmCatalog.FORMAT then return nil, 'unexpected catalog format' end
    if tonumber(raw.format_version) ~= FilmCatalog.FORMAT_VERSION then
        return nil, 'unsupported catalog format version'
    end
    if type(raw.films) ~= 'table' then return nil, 'the catalog has no films list' end

    local catalog = {
        format = raw.format,
        format_version = FilmCatalog.FORMAT_VERSION,
        content_status = raw.content_status,
        note = raw.note,
        categories = normalizeCategories(raw.categories),
        films = {},
        warnings = {},
    }
    local seenFilms, seenProfiles = {}, {}

    for _, film in ipairs(raw.films) do
        if type(film) ~= 'table' or type(film.id) ~= 'string' or trim(film.id) == ''
                or type(film.name) ~= 'string' or trim(film.name) == '' then
            catalog.warnings[#catalog.warnings + 1] = 'skipped a film without an id or name'
        elseif seenFilms[film.id] then
            catalog.warnings[#catalog.warnings + 1] = 'skipped duplicate film ' .. film.id
        else
            seenFilms[film.id] = true
            local normalized = copyScalarFields(film)
            normalized.id = trim(film.id)
            normalized.name = trim(film.name)
            normalized.profiles = {}
            for _, profile in ipairs(type(film.profiles) == 'table' and film.profiles or {}) do
                if type(profile) ~= 'table' or type(profile.id) ~= 'string' or trim(profile.id) == '' then
                    catalog.warnings[#catalog.warnings + 1] =
                        'skipped a profile without an id on film ' .. film.id
                elseif seenProfiles[profile.id] then
                    catalog.warnings[#catalog.warnings + 1] = 'skipped duplicate profile ' .. profile.id
                else
                    seenProfiles[profile.id] = true
                    normalized.profiles[#normalized.profiles + 1] = profile
                end
            end
            normalized._nameFold = FilmCatalog.fold(normalized.name)
            normalized._search = FilmCatalog.searchText(normalized)
            normalized._primarySearch = FilmCatalog.primarySearchText(normalized)
            catalog.films[#catalog.films + 1] = normalized
        end
    end
    table.sort(catalog.films, function(a, b)
        if a._nameFold == b._nameFold then return a.id < b.id end
        return a._nameFold < b._nameFold
    end)
    return catalog
end

function FilmCatalog.decode(text)
    if type(text) ~= 'string' or text == '' then return nil, 'the catalog is empty' end
    local ok, raw = pcall(JSON.decode, text)
    if not ok then return nil, 'invalid catalog JSON: ' .. tostring(raw) end
    return FilmCatalog.normalize(raw)
end

function FilmCatalog.load(path)
    local file = path and io.open(path, 'rb')
    if not file then return nil, 'the catalog file cannot be read' end
    local text = file:read('*a')
    file:close()
    return FilmCatalog.decode(text)
end

function FilmCatalog.find(catalog, id)
    for _, film in ipairs((catalog or {}).films or {}) do
        if film.id == id then return film end
    end
    return nil
end

function FilmCatalog.findCategory(catalog, id)
    for _, category in ipairs((catalog or {}).categories or {}) do
        if category.id == id then return category end
    end
    return nil
end

local function termsOf(query)
    local terms = {}
    for term in FilmCatalog.fold(trim(query)):gmatch('%S+') do terms[#terms + 1] = term end
    return terms
end

--[[ Search name, manufacturer, type, tags, ISO, process, description and the
     optional structured fields. All whitespace-separated terms must match
     somewhere. Partial words are matched, order is independent, and the result
     is sorted like the catalog (name, then id). ]]
function FilmCatalog.search(catalog, query)
    local terms = termsOf(query)
    if #terms == 0 then return (catalog or {}).films or {} end
    local primary, secondary = {}, {}
    for _, film in ipairs((catalog or {}).films or {}) do
        local inPrimary, inFull = true, true
        for _, term in ipairs(terms) do
            if not film._primarySearch:find(term, 1, true) then inPrimary = false end
            if not film._search:find(term, 1, true) then inFull = false end
        end
        if inPrimary then primary[#primary + 1] = film end
        if inFull then secondary[#secondary + 1] = film end
    end
    if #primary > 0 then return primary end
    return secondary
end

function FilmCatalog.findProfile(film, profileId)
    for _, profile in ipairs((film or {}).profiles or {}) do
        if profile.id == profileId then return profile end
    end
    return nil
end

function FilmCatalog.defaultProfile(film)
    local profiles = (film or {}).profiles or {}
    for _, profile in ipairs(profiles) do
        if profile.variant == 'base' then return profile end
    end
    return profiles[1]
end

local function hasTag(film, wanted)
    for _, tag in ipairs(type(film.tags) == 'table' and film.tags or {}) do
        if tag == wanted then return true end
    end
    return false
end

-- Categories are data: 'all' and 'favorites' are system kinds, while any
-- number of tag-based categories can be added to the catalog without UI code.
function FilmCatalog.inCategory(film, category, favoriteIds)
    if not category then return false end
    if category.kind == 'all' then return true end
    if category.kind == 'favorites' then
        return favoriteIds ~= nil and favoriteIds[film.id] == true
    end
    if category.kind == 'tags' then
        if #(category.tags or {}) == 0 then return false end
        if category.match == 'all' then
            for _, tag in ipairs(category.tags) do
                if not hasTag(film, tag) then return false end
            end
            return true
        end
        for _, tag in ipairs(category.tags) do
            if hasTag(film, tag) then return true end
        end
    end
    return false
end

-- The optional filters are combined with the search and the selected category.
function FilmCatalog.matchesFilters(film, filters)
    filters = filters or {}
    if filters.manufacturer ~= nil and filters.manufacturer ~= ''
            and tostring(film.manufacturer or '') ~= tostring(filters.manufacturer) then
        return false
    end
    if filters.type ~= nil and filters.type ~= ''
            and tostring(film.type or '') ~= tostring(filters.type) then
        return false
    end
    if filters.iso ~= nil and filters.iso ~= ''
            and tostring(film.iso or '') ~= tostring(filters.iso) then
        return false
    end
    return true
end

local function compareNames(a, b)
    if a._nameFold ~= b._nameFold then return a._nameFold < b._nameFold end
    return a.id < b.id
end

local function compareValues(a, b, direction)
    if a == b then return false end
    if direction == 'desc' then return a > b end
    return a < b
end

-- Sort a copy; unknown or missing ISO values always sort after known values,
-- in both directions. Ties fall back to the film name and then the stable id.
function FilmCatalog.sortFilms(films, sort)
    local out = {}
    for i, film in ipairs(films or {}) do out[i] = film end
    sort = sort or 'name_asc'
    local function isoValue(film)
        local value = tonumber(film.iso)
        if value ~= nil and value == value then return value end
        return nil
    end
    table.sort(out, function(a, b)
        if sort == 'name_asc' then return compareNames(a, b) end
        if sort == 'name_desc' then
            if a._nameFold ~= b._nameFold then return a._nameFold > b._nameFold end
            return a.id < b.id
        end
        if sort == 'manufacturer' then
            local am, bm = FilmCatalog.fold(a.manufacturer), FilmCatalog.fold(b.manufacturer)
            if am ~= bm then
                if am == '' then return false end
                if bm == '' then return true end
                return am < bm
            end
            return compareNames(a, b)
        end
        if sort == 'iso_asc' or sort == 'iso_desc' then
            local ai, bi = isoValue(a), isoValue(b)
            if ai ~= nil or bi ~= nil then
                if ai == nil then return false end
                if bi == nil then return true end
                if ai ~= bi then return compareValues(ai, bi, sort == 'iso_desc' and 'desc' or 'asc') end
            end
            return compareNames(a, b)
        end
        return compareNames(a, b)
    end)
    return out
end

--[[ Compute one result set for the catalog view.
     options: query, category, manufacturer, type, iso, sort, favorites.
     Category counts use the search plus the non-category filters, so every
     category keeps showing how many matches it would contain. ]]
function FilmCatalog.results(catalog, options)
    options = options or {}
    local base = {}
    for _, film in ipairs(FilmCatalog.search(catalog, options.query)) do
        if FilmCatalog.matchesFilters(film, options) then base[#base + 1] = film end
    end
    local categories = (catalog or {}).categories or {}
    local counts = {}
    for _, category in ipairs(categories) do
        local count = 0
        for _, film in ipairs(base) do
            if FilmCatalog.inCategory(film, category, options.favorites) then count = count + 1 end
        end
        counts[category.id] = count
    end
    local selected = FilmCatalog.findCategory(catalog, options.category)
    if not selected then selected = FilmCatalog.findCategory(catalog, 'all') or categories[1] end
    local matches = {}
    for _, film in ipairs(base) do
        if FilmCatalog.inCategory(film, selected, options.favorites) then matches[#matches + 1] = film end
    end
    return {
        films = FilmCatalog.sortFilms(matches, options.sort),
        counts = counts,
        category = selected,
        total = #((catalog or {}).films or {}),
    }
end

-- Values for the filter popups. ISO values are compared as strings in the
-- filter, but sorted numerically; unknown values sort last.
function FilmCatalog.facets(catalog)
    local makers, makerSeen = {}, {}
    local types, typeSeen = {}, {}
    local isos, isoSeen, isoNumeric = {}, {}, {}
    local function addUnique(list, seen, value)
        if type(value) == 'string' and value ~= '' and not seen[value] then
            seen[value] = true
            list[#list + 1] = value
        end
    end
    for _, film in ipairs((catalog or {}).films or {}) do
        addUnique(makers, makerSeen, film.manufacturer)
        addUnique(types, typeSeen, film.type)
        if film.iso ~= nil then
            local value = tostring(film.iso)
            if not isoSeen[value] then
                isoSeen[value] = true
                isos[#isos + 1] = value
                isoNumeric[value] = tonumber(value)
            end
        end
    end
    table.sort(makers, function(a, b) return FilmCatalog.fold(a) < FilmCatalog.fold(b) end)
    table.sort(types, function(a, b) return FilmCatalog.fold(a) < FilmCatalog.fold(b) end)
    table.sort(isos, function(a, b)
        local an, bn = isoNumeric[a], isoNumeric[b]
        if an == nil and bn == nil then return a < b end
        if an == nil then return false end
        if bn == nil then return true end
        if an == bn then return a < b end
        return an < bn
    end)
    return { manufacturers = makers, types = types, isos = isos }
end

return FilmCatalog

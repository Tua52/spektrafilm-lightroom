--[[ HTML companion of the Film Explorer.

The HTML page is generated from the same film-catalog.json as the native
Lightroom window. This module only builds the link: it puts the applied search,
category, filters, sort order, favorites and (in a detail view) the selected
film into the URL fragment, so the browser opens on the same view. The page
reads these values on load; favorites stay read-only there and are edited in
Lightroom.

The HTML is opened with LrHttp when possible, then with LrShell. Missing pages
are reported to the caller instead of silently opening an empty window.
]]

local LrFileUtils = import 'LrFileUtils'
local LrHttp = import 'LrHttp'
local LrShell = import 'LrShell'

local Help = require 'Help'

local FilmExplorerWeb = {}

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

-- RFC 3986 percent-encoding for one URL fragment value. Commas in the favorite
-- list are encoded too, so the whole list stays one unambiguous value.
function FilmExplorerWeb.encode(value)
    return (tostring(value):gsub('[^%w%-%._~]', function(character)
        return string.format('%%%02X', character:byte())
    end))
end

--[[ URL fragment for a Film Explorer state (the same shape as the native
     window state: query, category, filters, sort) plus favorites and an
     optional film id. Favorite ids are sorted, so equal states give equal
     links. Returns '' when there is nothing to carry over. ]]
function FilmExplorerWeb.fragment(state, favorites, filmId)
    state = state or {}
    local parts = {}
    local function add(key, value)
        if value == nil then return end
        value = tostring(value)
        if value == '' then return end
        parts[#parts + 1] = key .. '=' .. FilmExplorerWeb.encode(value)
    end

    local ids = {}
    for id in pairs((favorites or {}).ids or {}) do
        if type(id) == 'string' and id ~= '' then ids[#ids + 1] = id end
    end
    table.sort(ids)
    add('fav', table.concat(ids, ','))

    add('q', trim(state.query))
    if state.category ~= nil and state.category ~= 'all' then add('category', state.category) end
    local filters = state.filters or {}
    add('manufacturer', filters.manufacturer)
    add('type', filters.type)
    add('iso', filters.iso)
    if state.sort ~= nil and state.sort ~= 'name_asc' then add('sort', state.sort) end
    add('film', filmId)
    return table.concat(parts, '&')
end

function FilmExplorerWeb.path()
    return Help.path('explorer')
end

function FilmExplorerWeb.url(state, favorites, filmId)
    local base = Help.fileUrl(FilmExplorerWeb.path())
    local fragment = FilmExplorerWeb.fragment(state, favorites, filmId)
    if fragment == '' then return base end
    return base .. '#' .. fragment
end

--[[ Open the generated page. Returns the URL on success, otherwise nil plus
     'missing' (no bundled page) or 'open' (the browser could not be started). ]]
function FilmExplorerWeb.open(state, favorites, filmId)
    local path = FilmExplorerWeb.path()
    if LrFileUtils.exists(path) ~= 'file' then return nil, 'missing' end
    local url = FilmExplorerWeb.url(state, favorites, filmId)
    local ok = pcall(LrHttp.openUrlInBrowser, url)
    if not ok then
        ok = pcall(LrShell.openFilesInApp, { path }, '')
    end
    if not ok then
        pcall(LrShell.revealInShell, path)
        return nil, 'open'
    end
    return url
end

return FilmExplorerWeb

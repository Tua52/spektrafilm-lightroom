--[[ Persistent Film Explorer favorites.

The store contains film-stock ids only. It is deliberately separate from the
catalog and from the plugin preferences, so a catalog update can never erase a
favorite and the user never has to edit catalog JSON. Unknown ids are kept:
they may refer to a temporarily disabled profile pack or a film removed from a
later catalog. ]]

local JSON = require 'JSON'
local Runtime = require 'Runtime'

local FilmFavorites = {}

FilmFavorites.FORMAT = 'spektrafilm-lr-film-favorites'
FilmFavorites.FORMAT_VERSION = 1
FilmFavorites.FILENAME = 'film-explorer-favorites.json'

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

function FilmFavorites.path()
    return Runtime.join(Runtime.dataDir(), FilmFavorites.FILENAME)
end

function FilmFavorites.new()
    return { ids = {} }
end

function FilmFavorites.normalize(raw)
    if type(raw) ~= 'table' then return nil, 'the favorites file is not an object' end
    if raw.format ~= FilmFavorites.FORMAT then return nil, 'unexpected favorites format' end
    if tonumber(raw.format_version) ~= FilmFavorites.FORMAT_VERSION then
        return nil, 'unsupported favorites format version'
    end
    local ids = {}
    if type(raw.film_ids) == 'table' then
        for _, id in ipairs(raw.film_ids) do
            if type(id) == 'string' and trim(id) ~= '' then ids[trim(id)] = true end
        end
    end
    return { ids = ids }
end

function FilmFavorites.decode(text)
    if type(text) ~= 'string' or trim(text) == '' then return nil, 'the favorites file is empty' end
    local ok, raw = pcall(JSON.decode, text)
    if not ok then return nil, 'invalid favorites JSON: ' .. tostring(raw) end
    return FilmFavorites.normalize(raw)
end

function FilmFavorites.load(path)
    path = path or FilmFavorites.path()
    local text = Runtime.readFile(path)
    if text == nil then return FilmFavorites.new(), nil end
    local favorites, err = FilmFavorites.decode(text)
    if not favorites then return FilmFavorites.new(), err end
    return favorites
end

function FilmFavorites.serialize(favorites)
    local ids = {}
    for id in pairs((favorites or {}).ids or {}) do
        if type(id) == 'string' then ids[#ids + 1] = id end
    end
    table.sort(ids)
    return JSON.encode({
        format = FilmFavorites.FORMAT,
        format_version = FilmFavorites.FORMAT_VERSION,
        film_ids = ids,
    }, true)
end

function FilmFavorites.save(favorites, path)
    path = path or FilmFavorites.path()
    local ok, err = Runtime.writeFileAtomic(path, FilmFavorites.serialize(favorites))
    if not ok then return nil, tostring(err) end
    return true
end

function FilmFavorites.isFavorite(favorites, id)
    return favorites ~= nil and favorites.ids ~= nil and favorites.ids[id] == true
end

-- Toggle in memory only; the caller saves explicitly so a failed write can be
-- rolled back after the modal has closed.
function FilmFavorites.toggle(favorites, id)
    if type(id) ~= 'string' or id == '' then return false end
    local was = favorites.ids[id]
    favorites.ids[id] = (not was) or nil
    return favorites.ids[id] == true
end

return FilmFavorites

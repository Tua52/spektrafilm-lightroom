--[[ Shareable preset files.

     Format (plain JSON, UTF-8):
       { "format": "spektrafilm-lr-preset", "version": 1,
         "name": "My look", "settings": { ... Params settings ... } }

     Only the look-related settings are stored; output paths and the JPEG copy
     option stay local to the machine. ]]

local JSON = require 'JSON'
local Params = require 'Params'

local PresetIO = {}

PresetIO.FORMAT = 'spektrafilm-lr-preset'
PresetIO.VERSION = 1

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

function PresetIO.encode(name, settings)
    name = trim(name)
    if name == '' then name = 'preset' end
    local data = {
        format = PresetIO.FORMAT,
        version = PresetIO.VERSION,
        name = name,
        settings = Params.presetSettings(settings or {}),
    }
    return JSON.encode(JSON.object(data), true)
end

--[[ Returns { name = ..., settings = ... } or nil, reason. ]]
function PresetIO.decode(text)
    local ok, data = pcall(JSON.decode, tostring(text or ''))
    if not ok or type(data) ~= 'table' then
        return nil, 'not a valid JSON preset file'
    end
    if data.format ~= PresetIO.FORMAT then
        return nil, 'this is not a spektrafilm preset file'
    end
    if type(data.version) ~= 'number' or data.version > PresetIO.VERSION then
        return nil, 'the preset file was created by a newer plugin version'
    end
    local settings, err = Params.sanitizeSettings(data.settings)
    if not settings then
        return nil, 'invalid preset settings: ' .. tostring(err)
    end
    local name = type(data.name) == 'string' and trim(data.name) or ''
    if name == '' then name = 'Imported preset' end
    return { name = name, settings = Params.presetSettings(settings) }
end

return PresetIO

--[[ Recipe sidecar written next to every rendered TIFF.

     The sidecar makes a render reproducible even if the Lightroom catalog loses
     the plugin's photo metadata, or the TIFF is used in another catalog/machine.
     It contains the look settings, the source photo identity and the engine
     commit, but no image data. ]]

local LrDate = import 'LrDate'
local LrFileUtils = import 'LrFileUtils'
local LrPathUtils = import 'LrPathUtils'

local JSON = require 'JSON'
local Params = require 'Params'
local Runtime = require 'Runtime'
local Version = require 'Version'

local Recipe = {}

Recipe.FORMAT = 'spektrafilm-lr-recipe'
Recipe.VERSION = 1

function Recipe.pathFor(outputPath)
    return LrPathUtils.removeExtension(outputPath) .. '.sfrecipe.json'
end

function Recipe.build(settings, info)
    info = info or {}
    local engine = info.engine
    local engineDetails = type(engine) == 'table' and engine or {}
    local engineCommit = engineDetails.commit
    local engineVersion = engineDetails.version
    local engineSource = engineDetails.source
    if type(engine) == 'string' then engineCommit = engine end
    -- Legacy "engine" string: the commit when known, otherwise the actual version.
    -- The pinned commit is only a fallback for callers that do not provide engine info.
    local engineRef = engineCommit
    if engineRef == nil or engineRef == '' then engineRef = engineVersion end
    if engineRef == nil or engineRef == '' then engineRef = Runtime.SPEKTRAFILM_COMMIT end
    return {
        format = Recipe.FORMAT,
        version = Recipe.VERSION,
        created = LrDate.timeToUserFormat(LrDate.currentTime(), '%Y-%m-%d %H:%M:%S'),
        plugin = Version.number(),
        engine = engineRef,
        engine_info = JSON.object({
            version = engineVersion,
            commit = engineCommit,
            source = engineSource,
            -- Which compute path rendered the photo (cpu / mlx / cupy), so a
            -- recipe records when the GPU float32 path was used.
            compute = type(engineDetails.compute) == 'table' and engineDetails.compute or nil,
        }),
        bridge = info.bridge or Version.number(),
        source = {
            uuid = info.sourceUuid,
            path = info.sourcePath,
        },
        settings = Params.presetSettings(settings or {}),
    }
end

-- Writes <output without extension>.sfrecipe.json. Returns path or nil, error.
function Recipe.write(outputPath, settings, info)
    local path = Recipe.pathFor(outputPath)
    local ok, err = Runtime.writeFileAtomic(path, JSON.encode(Recipe.build(settings, info), true))
    if not ok then return nil, tostring(err) end
    return path
end

--[[ Reads and validates the sidecar of an output file.
     Returns { settings=..., source={...}, engine=..., plugin=... } or nil, reason. ]]
function Recipe.read(outputPath)
    local path = Recipe.pathFor(outputPath)
    if LrFileUtils.exists(path) ~= 'file' then return nil, 'no recipe file' end
    local text = Runtime.readFile(path)
    if not text or text == '' then return nil, 'empty recipe file' end
    local ok, data = pcall(JSON.decode, text)
    if not ok or type(data) ~= 'table' then return nil, 'invalid recipe file' end
    if data.format ~= Recipe.FORMAT then return nil, 'not a spektrafilm recipe' end
    if type(data.version) ~= 'number' or data.version > Recipe.VERSION then
        return nil, 'recipe was created by a newer plugin version'
    end
    local settings, err = Params.sanitizeSettings(data.settings)
    if not settings then return nil, 'invalid recipe settings: ' .. tostring(err) end
    return {
        settings = Params.presetSettings(settings),
        version = data.version,
        source = type(data.source) == 'table' and data.source or {},
        engine = data.engine,
        engine_info = type(data.engine_info) == 'table' and data.engine_info or nil,
        bridge = data.bridge,
        plugin = data.plugin,
        created = data.created,
    }
end

return Recipe

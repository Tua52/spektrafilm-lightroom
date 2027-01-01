--[[ Plugin version shown in the UI, derived from Info.lua's VERSION. ]]

local Info = require 'Info'

local Version = {}

function Version.number()
    local v = Info.VERSION or {}
    return string.format('%d.%d.%d', v.major or 0, v.minor or 0, v.revision or 0)
end

function Version.title()
    return 'spektrafilm for Lightroom v' .. Version.number()
end

return Version

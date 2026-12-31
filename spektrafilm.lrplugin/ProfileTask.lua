--[[ Build Adobe creative profiles (live Develop preview) from spektrafilm looks. ]]

local LrApplication = import 'LrApplication'
local LrDialogs = import 'LrDialogs'
local LrFileUtils = import 'LrFileUtils'
local LrFunctionContext = import 'LrFunctionContext'
local LrPathUtils = import 'LrPathUtils'
local LrProgressScope = import 'LrProgressScope'
local LrTasks = import 'LrTasks'

local Dialogs = require 'Dialogs'
local I18n = require 'I18n'
local Params = require 'Params'
local RenderTask = require 'RenderTask'
local Runtime = require 'Runtime'

local ProfileTask = {}

local T = I18n.t

local function names()
    local data = Runtime.profiles() or {}
    local map = {}
    for _, p in ipairs(data.films or {}) do map[p.id] = p.name end
    for _, p in ipairs(data.prints or {}) do map[p.id] = p.name end
    return map, data.films or {}
end

local function autoName(settings, map)
    local name = map[settings.film] or settings.film
    if settings.print and settings.print ~= '' then name = name .. ' / ' .. (map[settings.print] or settings.print) end
    if next(settings.values or {}) or (settings.advanced or '') ~= '' then name = name .. ' ' .. T('prof.custom') end
    return name
end

function ProfileTask.run()
    LrTasks.startAsyncTask(function()
        if not RenderTask.ensureRuntime() then return end
        local initial = Params.load('lastProfileSettings')
        local catalog = LrApplication.activeCatalog()
        local settings = Dialogs.profile(initial, catalog:getTargetPhoto())
        if not settings then return end
        Params.save(settings, 'lastProfileSettings')

        local map, films = names()
        local profiles = {}
        local filmIds = {}
        if settings.allFilms then
            for _, p in ipairs(films) do filmIds[#filmIds + 1] = p.id end
        else
            filmIds[1] = settings.film
        end
        for _, id in ipairs(filmIds) do
            local s = {}
            for k, v in pairs(settings) do s[k] = v end
            s.film = id
            local name = (not settings.allFilms and settings.profileName ~= '' and settings.profileName)
                or autoName(s, map)
            if settings.identity then name = 'spektrafilm identity test' end
            profiles[#profiles + 1] = { name = name, params = Params.spec(s, true) }
            if settings.identity then break end
        end

        LrFunctionContext.callWithContext('spektrafilm profiles', function(context)
            local progress = LrProgressScope { title = T('prof.progress'), functionContext = context }
            local workDir = Runtime.newWorkDir('profile')
            local files = {
                progress = Runtime.join(workDir, 'progress.json'),
                cancel = Runtime.join(workDir, 'cancel.flag'),
                result = Runtime.join(workDir, 'result.json'),
            }
            local specPath = Runtime.join(workDir, 'spec.json')
            Runtime.writeJson(specPath, {
                group = settings.profileGroup ~= '' and settings.profileGroup or 'spektrafilm',
                match_mid_gray = settings.matchMidGray,
                identity = settings.identity,
                divisions = 32,
                profiles = profiles,
                progress_file = files.progress, cancel_file = files.cancel, result_file = files.result,
            })
            local code, log = Runtime.runBridgeWithProgress({ 'build-profile', '--spec', specPath }, files, progress,
                'profile.log')
            local result = Runtime.readJson(files.result)
            progress:done()
            if not result then
                LrDialogs.message(T('prof.failed'), T('r.exitCode', tostring(code), Runtime.tail(log)), 'critical')
                return
            end
            local ok, bad, folder = 0, {}, nil
            for _, r in ipairs(result.results or {}) do
                if r.ok then
                    ok = ok + 1
                    folder = LrPathUtils.parent(r.path)
                else
                    bad[#bad + 1] = tostring(r.name) .. ': ' .. tostring(r.error)
                end
            end
            local msg = T('prof.done', ok, folder and T('prof.doneFolder', folder) or '', settings.profileGroup)
            if #bad > 0 then msg = T('prof.failedList', msg, table.concat(bad, '\n')) end
            LrDialogs.message('spektrafilm', msg, #bad > 0 and 'warning' or 'info')
            LrFileUtils.delete(workDir)
        end)
    end)
end

return ProfileTask

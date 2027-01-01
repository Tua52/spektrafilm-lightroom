--[[ One-click support bundle: plugin/runtime info, doctor output and logs.
     No photos or recipe sidecars are included. ]]

local LrDate = import 'LrDate'
local LrDialogs = import 'LrDialogs'
local LrFileUtils = import 'LrFileUtils'
local LrFunctionContext = import 'LrFunctionContext'
local LrPathUtils = import 'LrPathUtils'
local LrProgressScope = import 'LrProgressScope'
local LrShell = import 'LrShell'
local LrTasks = import 'LrTasks'

local I18n = require 'I18n'
local JSON = require 'JSON'
local Runtime = require 'Runtime'
local Version = require 'Version'

local Support = {}
local T = I18n.t

function Support.bundleScript()
    return Runtime.join(_PLUGIN.path, 'bridge', 'sfbundle.py')
end

--[[ Builds the bundle without user interaction. Returns a table:
     { zip = path|nil, folder = stagingPath, error = reason|nil }. ]]
function Support.build()
    local name = 'spektrafilm-support-' .. LrDate.timeToUserFormat(LrDate.currentTime(), '%Y%m%d-%H%M%S')
    local base = Runtime.join(Runtime.dataDir(), 'support')
    local staging = Runtime.join(base, name)
    local logsDir = Runtime.join(staging, 'logs')
    LrFileUtils.createAllDirectories(logsDir)

    local info = {
        'spektrafilm for Lightroom - support bundle',
        'plugin: ' .. Version.title(),
        'engine commit: ' .. tostring(Runtime.SPEKTRAFILM_COMMIT),
        'platform: ' .. (WIN_ENV and 'Windows' or (MAC_ENV and 'macOS' or 'other')),
        'data dir: ' .. tostring(Runtime.dataDir()),
        'logs dir: ' .. tostring(Runtime.logDir()),
        'python: ' .. tostring(Runtime.pythonPath()),
        'uv: ' .. tostring(Runtime.findUv()),
        'generated: ' .. LrDate.timeToUserFormat(LrDate.currentTime(), '%Y-%m-%d %H:%M:%S'),
        '',
        'This bundle contains diagnostic information and log files only.',
        'It does not contain photos, presets or recipe sidecars.',
        '',
    }
    local doctor, derr = Runtime.callBridge({ 'doctor' })
    if doctor then
        info[#info + 1] = 'doctor: OK'
        Runtime.writeFile(Runtime.join(staging, 'doctor.json'), JSON.encode(doctor, true))
    else
        info[#info + 1] = 'doctor: FAILED'
        Runtime.writeFile(Runtime.join(staging, 'doctor-error.txt'), tostring(derr))
    end
    Runtime.writeFile(Runtime.join(staging, 'info.txt'), table.concat(info, '\n') .. '\n')

    local sourceLogs = Runtime.logDir()
    if LrFileUtils.exists(sourceLogs) == 'directory' and LrFileUtils.files then
        local okIter, errIter = LrTasks.pcall(function()
            for filePath in LrFileUtils.files(sourceLogs) do
                local leaf = LrPathUtils.leafName(filePath)
                LrFileUtils.copy(filePath, Runtime.join(logsDir, leaf))
            end
        end)
        if not okIter then
            Runtime.writeFile(Runtime.join(staging, 'logs-copy-error.txt'), tostring(errIter))
        end
    end

    local zipPath = Runtime.join(base, name .. '.zip')
    local python = Runtime.pythonPath()
    if LrFileUtils.exists(python) == 'file' then
        local logPath = Runtime.join(staging, 'zip.log')
        local code = Runtime.runArgv({ python, Support.bundleScript(), '--dir', staging, '--out', zipPath }, logPath)
        if code == 0 and LrFileUtils.exists(zipPath) == 'file' then
            LrFileUtils.delete(staging)
            return { zip = zipPath, folder = base }
        end
        return { folder = staging, error = 'zip failed (exit ' .. tostring(code) .. ')' }
    end
    return { folder = staging, error = 'Python runtime not available for zipping' }
end

function Support.create()
    LrTasks.startAsyncTask(function()
        LrFunctionContext.callWithContext('spektrafilm support bundle', function(context)
            local progress = LrProgressScope { title = T('support.title'), functionContext = context }
            local ok, res = LrTasks.pcall(Support.build)
            progress:done()
            if not ok then
                LrDialogs.message('spektrafilm', T('support.failed', tostring(res)), 'warning')
                return
            end
            if res.zip then
                LrShell.revealInShell(res.zip)
                LrDialogs.message('spektrafilm', T('support.done', res.zip), 'info')
            else
                LrShell.revealInShell(res.folder)
                LrDialogs.message('spektrafilm', T('support.folderOnly', tostring(res.error), res.folder), 'warning')
            end
        end)
    end)
end

return Support

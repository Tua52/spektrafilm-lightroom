local LrDialogs = import 'LrDialogs'
local LrFunctionContext = import 'LrFunctionContext'
local LrProgressScope = import 'LrProgressScope'
local LrTasks = import 'LrTasks'

local I18n = require 'I18n'
local Runtime = require 'Runtime'
local Welcome = require 'Welcome'

local T = I18n.t

LrTasks.startAsyncTask(function()
    if not Welcome.maybeShow() then return end
    if Runtime.isReady() then
        local data, err = Runtime.callBridge({ 'doctor' })
        if data then
            local answer = LrDialogs.confirm(T('setup.ready.title'),
                T('setup.ready.msg', tostring(data.spektrafilm), tostring(data.python), tostring(data.executable),
                    data.profiles or 0) .. (data.spektrafilm_path and ('\n' .. T('src.loadedFrom', data.spektrafilm_path)) or ''),
                'OK', T('setup.reinstall'))
            if answer == 'ok' then return end
        else
            LrDialogs.message('spektrafilm', T('setup.broken', tostring(err)), 'warning')
        end
    end
    LrFunctionContext.callWithContext('spektrafilm setup', function(context)
        local progress = LrProgressScope { title = T('setup.progress'), functionContext = context }
        local ok, msg = Runtime.setup(progress)
        progress:done()
        LrDialogs.message(ok and T('setup.ready.title') or T('setup.failed'), msg, ok and 'info' or 'critical')
    end)
end)

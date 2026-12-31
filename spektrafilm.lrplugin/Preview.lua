--[[ Live preview panel for the dialogs.

A background bridge process ("preview-serve") renders a small version of the selected
photo whenever the settings change (debounced). Communication goes through files in a
temporary folder: request-<seq>.json -> preview-<seq>.jpg + status.json. The process is
stopped when the dialog closes. ]]

local LrDate = import 'LrDate'
local LrFileUtils = import 'LrFileUtils'
local LrPrefs = import 'LrPrefs'
local LrTasks = import 'LrTasks'
local LrView = import 'LrView'

local I18n = require 'I18n'
local JSON = require 'JSON'
local Runtime = require 'Runtime'

local Preview = {}

local T = I18n.t
local bind = LrView.bind

Preview.SIZE = 480
local DEBOUNCE_S = 0.5
local POLL_S = 0.2
local MAX_RESTARTS = 2
local THUMB_RETRY_S = 2
local THUMB_FALLBACK_S = 4

function Preview.placeholder()
    return Runtime.join(_PLUGIN.path, 'resources', 'preview_placeholder.png')
end

local function firstLine(s)
    s = tostring(s or '')
    return (s:match('^[^\n]*') or s):sub(1, 160)
end

--[[ opts:
  photo   : LrPhoto used for the preview (nil -> "select a photo")
  request : function(props) -> request table (mode, params, ...) or nil; "input" defaults
            to the Lightroom thumbnail of the photo.
  Returns an object with :view(f). ]]
function Preview.attach(context, props, opts)
    local prefs = LrPrefs.prefsForPlugin()
    local dir = Runtime.newWorkDir('preview')
    local state = { seq = 0, closed = false, running = false, restarts = 0, ready = false }

    props.pvLive = prefs.previewLive ~= false
    props.pvOriginal = false
    props.pvImage = Preview.placeholder()
    props.pvStatus = opts.photo and T('pv.loading') or T('pv.noPhoto')

    context:addCleanupHandler(function()
        state.closed = true
        prefs.previewLive = props.pvLive
        pcall(Runtime.writeFile, Runtime.join(dir, 'stop'), 'stop')
        LrTasks.startAsyncTask(function()
            for _ = 1, 60 do
                if not state.running then break end
                LrTasks.sleep(0.25)
            end
            LrFileUtils.delete(dir)
        end, 'spektrafilm preview cleanup')
    end)

    -- Lightroom's thumbnail callback sometimes never fires (seen on macOS when no preview is
    -- cached yet), so it is retried and, after a few seconds, the original file is used instead.
    local function requestThumb()
        state.thumbAsked = LrDate.currentTime()
        -- Keep the request object referenced, otherwise Lightroom may cancel it.
        state.thumbRequest = opts.photo:requestJpegThumbnail(Preview.SIZE, Preview.SIZE, function(data)
            if state.closed or type(data) ~= 'string' or #data == 0 then return end
            state.thumbN = (state.thumbN or 0) + 1
            local path = Runtime.join(dir, 'before-' .. state.thumbN .. '.jpg')
            Runtime.writeFile(path, data)
            state.thumb = path
        end)
    end

    local function updateThumb()
        if not opts.photo or state.thumb then return end
        local now = LrDate.currentTime()
        state.started = state.started or now
        if not state.thumbAsked or now - state.thumbAsked >= THUMB_RETRY_S then requestThumb() end
        if not state.fileInput and now - state.started >= THUMB_FALLBACK_S then
            local path = opts.photo:getRawMetadata('path')
            if path and LrFileUtils.exists(path) == 'file' then state.fileInput = path end
        end
    end

    local function startServer()
        if state.running or state.closed or state.restarts > MAX_RESTARTS then return end
        state.running = true
        state.restarts = state.restarts + 1
        LrTasks.startAsyncTask(function()
            Runtime.runArgv(Runtime.bridgeArgv({ 'preview-serve', '--dir', dir }),
                Runtime.join(Runtime.logDir(), 'preview.log'))
            state.running = false
        end, 'spektrafilm preview server')
    end

    local function send(req)
        startServer()
        state.seq = state.seq + 1
        req.seq = state.seq
        local tmp = Runtime.join(dir, 'request-' .. state.seq .. '.tmp')
        Runtime.writeJson(tmp, req)
        LrFileUtils.move(tmp, Runtime.join(dir, 'request-' .. state.seq .. '.json'))
        props.pvStatus = state.ready and T('pv.rendering') or T('pv.starting')
    end

    LrTasks.startAsyncTask(function()
        local lastSig, pendingSig, pendingSince, shownSeq, after = nil, nil, 0, 0, nil
        local before
        local function tick()
            updateThumb()
            local ok, req = pcall(opts.request, props)
            if ok and type(req) == 'table' then
                req.input = req.input or state.thumb or state.fileInput
                req.size = Preview.SIZE
                if req.input then
                    local sig = JSON.encode(req)
                    local now = LrDate.currentTime()
                    if sig ~= pendingSig then pendingSig, pendingSince = sig, now end
                    if state.force or (props.pvLive and sig ~= lastSig and now - pendingSince >= DEBOUNCE_S) then
                        state.force = false
                        lastSig = sig
                        send(req)
                    elseif sig ~= lastSig and not props.pvLive and state.seq > 0 then
                        props.pvStatus = T('pv.outdated')
                    end
                end
            end

            local st = Runtime.readJson(Runtime.join(dir, 'status.json'))
            if st then
                if st.state == 'ready' or st.state == 'rendering' or st.state == 'done' then state.ready = true end
                if st.state == 'done' and (tonumber(st.seq) or 0) > shownSeq then
                    shownSeq = tonumber(st.seq)
                    if st.ok then
                        after = st.output
                        before = st.before
                        props.pvStatus = T('pv.done', tonumber(st.seconds) or 0)
                    else
                        props.pvStatus = T('pv.error', firstLine(st.error))
                    end
                elseif st.state == 'rendering' and shownSeq < state.seq then
                    props.pvStatus = T('pv.rendering')
                end
            elseif state.seq > 0 and not state.running and state.restarts > MAX_RESTARTS then
                props.pvStatus = T('pv.failed')
            end

            local original = state.thumb or before
            local want = (props.pvOriginal and original) or after or original or Preview.placeholder()
            if props.pvImage ~= want then props.pvImage = want end
        end

        while not state.closed do
            LrTasks.sleep(POLL_S)
            if state.closed then break end
            local ok, err = LrTasks.pcall(tick)
            if not ok then
                props.pvStatus = T('pv.error', firstLine(err))
                LrTasks.sleep(1)
            end
        end
    end, 'spektrafilm preview')

    local obj = {}
    function obj.view(_, f)
        return f:column {
            spacing = f:control_spacing(),
            f:picture { value = bind('pvImage'), width = Preview.SIZE, height = Preview.SIZE },
            f:static_text { title = bind('pvStatus'), width = Preview.SIZE, height_in_lines = 2 },
            f:row {
                f:checkbox { title = T('pv.live'), value = bind('pvLive'), tooltip = T('pv.live.tip') },
                f:checkbox { title = T('pv.original'), value = bind('pvOriginal'), tooltip = T('pv.original.tip') },
                f:push_button { title = T('pv.update'), tooltip = T('pv.update.tip'),
                    enabled = opts.photo ~= nil, action = function() state.force = true end },
            },
        }
    end
    return obj
end

return Preview

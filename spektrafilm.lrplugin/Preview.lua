--[[ Live preview panel for the dialogs.

The bridge process ("preview-serve") renders the selected photo whenever the settings
change (debounced), at 480 px by default or 1440 px in detailed quality. Communication
goes through files in a temporary folder: request-<seq>.json -> preview-<seq>.jpg +
status.json. The process is stopped when the dialog closes. ]]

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

-- The bridge renders 480 px by default and 1440 px in detailed quality. The compare
-- panels show the result at 360 px, so "1:1" always means one rendered preview pixel
-- per screen pixel and the numeric zooms are multiples of actual pixels. Fit always
-- shows the whole frame.
Preview.SIZE = 480
Preview.DETAILED_SIZE = 1440
Preview.QUALITY_FAST = 'fast'
Preview.QUALITY_DETAILED = 'detailed'
Preview.QUALITIES = {
    { value = Preview.QUALITY_FAST, titleKey = 'pv.quality.fast', size = Preview.SIZE },
    { value = Preview.QUALITY_DETAILED, titleKey = 'pv.quality.detailed', size = Preview.DETAILED_SIZE },
}
Preview.PANEL = 360
Preview.GUTTER = 16
Preview.COMPARE_WIDTH = Preview.PANEL * 2 + Preview.GUTTER
Preview.ZOOM_FIT = 1
Preview.PAN_STEP = 0.1
local ZOOM_EPS = 1e-6
local DEBOUNCE_S = 0.5
local POLL_S = 0.2
local MAX_RESTARTS = 2
local THUMB_RETRY_S = 2
local THUMB_FALLBACK_S = 4

function Preview.normalizeQuality(value)
    for _, item in ipairs(Preview.QUALITIES) do
        if item.value == value then return value end
    end
    return Preview.QUALITY_FAST
end

function Preview.qualitySize(value)
    value = Preview.normalizeQuality(value)
    for _, item in ipairs(Preview.QUALITIES) do
        if item.value == value then return item.size end
    end
    return Preview.SIZE
end

-- Zoom presets depend on the rendered resolution: "1:1" is one preview pixel per panel
-- pixel, and the larger sizes consequently support larger numeric zooms.
function Preview.zoomLevels(size)
    size = tonumber(size) or Preview.SIZE
    if size <= 0 then size = Preview.SIZE end
    local actual = size / Preview.PANEL
    return {
        { titleKey = 'pv.zoom.fit', value = Preview.ZOOM_FIT },
        { titleKey = 'pv.zoom.one', value = actual },
        { titleKey = 'pv.zoom.2', value = actual * 2 },
        { titleKey = 'pv.zoom.3', value = actual * 3 },
        { titleKey = 'pv.zoom.4', value = actual * 4 },
    }
end

Preview.ZOOM_LEVELS = Preview.zoomLevels(Preview.SIZE)
Preview.ZOOM_ACTUAL = Preview.ZOOM_LEVELS[2].value
Preview.ZOOM_1_1 = Preview.ZOOM_ACTUAL
Preview.ZOOM_2 = Preview.ZOOM_LEVELS[3].value
Preview.ZOOM_3 = Preview.ZOOM_LEVELS[4].value
Preview.ZOOM_4 = Preview.ZOOM_LEVELS[5].value
Preview.ZOOM_MAX = Preview.ZOOM_LEVELS[#Preview.ZOOM_LEVELS].value

function Preview.maxZoom(size)
    local levels = Preview.zoomLevels(size)
    return levels[#levels].value
end

-- Clamp the crop centre so the zoomed view stays inside the image.
function Preview.clampPan(v, zoom)
    zoom = tonumber(zoom) or Preview.ZOOM_FIT
    if zoom <= Preview.ZOOM_FIT then return 0.5 end
    local half = 0.5 / zoom
    v = tonumber(v) or 0.5
    if v < half then return half end
    if v > 1 - half then return 1 - half end
    return v
end

local function normalZoom(v, size)
    v = tonumber(v) or Preview.ZOOM_FIT
    local maxZoom = Preview.maxZoom(size)
    if v < Preview.ZOOM_FIT then return Preview.ZOOM_FIT end
    if v > maxZoom then return maxZoom end
    return v
end

--[[ The view sent to the bridge.  Navigation is shared by default.  With sync
     disabled the Result panel can be inspected while Original stays at Fit. ]]
function Preview.viewRequest(zoom, panX, panY, sync, size)
    local z = normalZoom(zoom, size)
    local x = Preview.clampPan(panX, z)
    local y = Preview.clampPan(panY, z)
    local beforeZoom, beforeX, beforeY = Preview.ZOOM_FIT, 0.5, 0.5
    if sync ~= false then
        beforeZoom, beforeX, beforeY = z, x, y
    end
    return {
        zoom = z, pan_x = x, pan_y = y,
        before_zoom = beforeZoom, before_pan_x = beforeX, before_pan_y = beforeY,
    }
end

function Preview.isZoomed(zoom)
    return (tonumber(zoom) or Preview.ZOOM_FIT) > Preview.ZOOM_FIT + ZOOM_EPS
end

local function nearestZoomIndex(levels, zoom)
    zoom = tonumber(zoom) or Preview.ZOOM_FIT
    local best, bestDistance = 1, math.huge
    for i, item in ipairs(levels) do
        local distance = math.abs(item.value - zoom)
        if distance < bestDistance then best, bestDistance = i, distance end
    end
    return best
end

-- Next/previous preset zoom for the minus and plus buttons.
function Preview.stepZoom(zoom, direction, size)
    local levels = Preview.zoomLevels(size)
    local index = nearestZoomIndex(levels, zoom) + direction
    if index < 1 then index = 1 end
    if index > #levels then index = #levels end
    return levels[index].value
end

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
    local initialQuality = Preview.normalizeQuality(prefs.previewQuality)
    local state = {
        seq = 0, closed = false, running = false, restarts = 0, ready = false,
        quality = initialQuality, sourceSince = LrDate.currentTime(), sentQualities = {},
    }
    if opts.photo and opts.photo.getDevelopSettings then
        local ok, develop = pcall(opts.photo.getDevelopSettings, opts.photo)
        if ok and type(develop) == 'table' and type(develop.orientation) == 'string' then
            state.lrOrientation = develop.orientation
        end
    end

    props.pvLive = prefs.previewLive ~= false
    props.pvQuality = initialQuality
    props.pvSync = true
    props.pvBefore = Preview.placeholder()
    props.pvAfter = Preview.placeholder()
    props.pvZoom = Preview.ZOOM_FIT
    props.pvPanX = 0.5
    props.pvPanY = 0.5
    props.pvStatus = opts.photo and T('pv.loading') or T('pv.noPhoto')

    context:addCleanupHandler(function()
        state.closed = true
        prefs.previewLive = props.pvLive
        prefs.previewQuality = Preview.normalizeQuality(props.pvQuality)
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
    local function requestThumb(size)
        state.thumbAsked = LrDate.currentTime()
        state.thumbGen = (state.thumbGen or 0) + 1
        local generation = state.thumbGen
        -- Keep the request object referenced, otherwise Lightroom may cancel it.
        -- A callback for an older quality is ignored when the user switches size.
        state.thumbRequest = opts.photo:requestJpegThumbnail(size, size, function(data)
            if state.closed or generation ~= state.thumbGen then return end
            if type(data) ~= 'string' or #data == 0 then return end
            state.thumbN = (state.thumbN or 0) + 1
            local path = Runtime.join(dir, 'before-' .. state.thumbN .. '.jpg')
            Runtime.writeFile(path, data)
            state.thumb = path
            state.thumbSize = size
        end)
    end

    local function updateThumb()
        if not opts.photo then return end
        local now = LrDate.currentTime()
        local target = Preview.qualitySize(props.pvQuality)
        if state.thumbTarget ~= target then
            state.thumbTarget = target
            state.thumbAsked = nil
            state.thumbGen = (state.thumbGen or 0) + 1
            state.sourceSince = now
        end
        local haveThumb = state.thumb and (state.thumbSize or 0) >= target
        if not haveThumb and (not state.thumbAsked or now - state.thumbAsked >= THUMB_RETRY_S) then
            requestThumb(target)
        end
        if not state.fileInput and now - (state.sourceSince or now) >= THUMB_FALLBACK_S then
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
        state.sentQualities[state.seq] = Preview.normalizeQuality(props.pvQuality)
        req.seq = state.seq
        local tmp = Runtime.join(dir, 'request-' .. state.seq .. '.tmp')
        Runtime.writeJson(tmp, req)
        LrFileUtils.move(tmp, Runtime.join(dir, 'request-' .. state.seq .. '.json'))
        props.pvStatus = state.ready and T('pv.rendering') or T('pv.starting')
    end

    LrTasks.startAsyncTask(function()
        local lastSig, lastBaseSig, pendingSig, pendingSince, shownSeq, after = nil, nil, nil, 0, 0, nil
        local before
        local function tick()
            updateThumb()
            local now = LrDate.currentTime()
            local quality = Preview.normalizeQuality(props.pvQuality)
            if props.pvQuality ~= quality then props.pvQuality = quality end
            if state.quality ~= quality then
                state.quality = quality
                local maxZoom = Preview.maxZoom(Preview.qualitySize(quality))
                local z = tonumber(props.pvZoom) or Preview.ZOOM_FIT
                if z > maxZoom + ZOOM_EPS then
                    props.pvZoom = maxZoom
                    props.pvPanX = Preview.clampPan(props.pvPanX, maxZoom)
                    props.pvPanY = Preview.clampPan(props.pvPanY, maxZoom)
                end
            end
            local waitingForSource = false
            local ok, req = pcall(opts.request, props)
            if ok and type(req) == 'table' then
                local size = Preview.qualitySize(quality)
                local haveThumb = state.thumb and (state.thumbSize or 0) >= size
                if not req.input then
                    if haveThumb then
                        req.input = state.thumb
                    elseif state.fileInput and now - (state.sourceSince or now) >= THUMB_FALLBACK_S then
                        req.input = state.fileInput
                    elseif opts.photo then
                        -- Never render detailed quality from the old, smaller thumbnail:
                        -- wait for the larger Lightroom source (or the original fallback).
                        waitingForSource = true
                    end
                end
                req.input_from_lr = (state.thumb ~= nil and req.input == state.thumb)
                req.before_input = haveThumb and state.thumb or nil
                if state.lrOrientation then req.lr_orientation = state.lrOrientation end
                req.size = size
                local view = Preview.viewRequest(props.pvZoom, props.pvPanX, props.pvPanY,
                    props.pvSync ~= false, size)
                for k, v in pairs(view) do req[k] = v end
                if req.input then
                    local sig = JSON.encode(req)
                    -- A view change only crops the finished preview. Keep it separate from
                    -- the settings signature so it is applied immediately, even while Live
                    -- is off, and never invalidates the cached full-frame render.
                    local base = {}
                    for k, v in pairs(req) do
                        if k ~= 'zoom' and k ~= 'pan_x' and k ~= 'pan_y' and k ~= 'force'
                                and k ~= 'before_zoom' and k ~= 'before_pan_x'
                                and k ~= 'before_pan_y' and k ~= 'before_input' then
                            base[k] = v
                        end
                    end
                    local baseSig = JSON.encode(base)
                    local now = LrDate.currentTime()
                    if sig ~= pendingSig then pendingSig, pendingSince = sig, now end
                    local viewOnly = lastBaseSig ~= nil and baseSig == lastBaseSig
                    local liveReady = props.pvLive and now - pendingSince >= DEBOUNCE_S
                    if state.force or (sig ~= lastSig and (viewOnly or liveReady)) then
                        local forced = state.force
                        state.force = false
                        lastSig = sig
                        lastBaseSig = baseSig
                        if forced then req.force = true end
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
                        if state.sentQualities[shownSeq] == Preview.QUALITY_DETAILED then
                            props.pvStatus = T('pv.doneDetailed', tonumber(st.seconds) or 0)
                        else
                            props.pvStatus = T('pv.done', tonumber(st.seconds) or 0)
                        end
                    else
                        props.pvStatus = T('pv.error', firstLine(st.error))
                    end
                elseif st.state == 'rendering' and shownSeq < state.seq then
                    props.pvStatus = T('pv.rendering')
                end
            elseif state.seq > 0 and not state.running and state.restarts > MAX_RESTARTS then
                props.pvStatus = T('pv.failed')
            end
            if waitingForSource then
                if props.pvLive or state.force then
                    if state.seq > 0 then
                        props.pvStatus = T('pv.preparing')
                    else
                        props.pvStatus = T('pv.loading')
                    end
                elseif state.seq > 0 then
                    props.pvStatus = T('pv.outdated')
                end
            end

            local original = before or state.thumb
            local wantBefore = original or Preview.placeholder()
            local wantAfter = after or original or Preview.placeholder()
            if props.pvBefore ~= wantBefore then props.pvBefore = wantBefore end
            if props.pvAfter ~= wantAfter then props.pvAfter = wantAfter end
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
        local function zoomTo(z)
            props.pvZoom = z
            props.pvPanX = 0.5
            props.pvPanY = 0.5
        end

        local function pan(dx, dy)
            local z = tonumber(props.pvZoom) or Preview.ZOOM_FIT
            if not Preview.isZoomed(z) then return end
            props.pvPanX = Preview.clampPan((tonumber(props.pvPanX) or 0.5) + dx, z)
            props.pvPanY = Preview.clampPan((tonumber(props.pvPanY) or 0.5) + dy, z)
        end

        local function zoomStep(direction)
            zoomTo(Preview.stepZoom(props.pvZoom, direction,
                Preview.qualitySize(props.pvQuality)))
        end

        local zoomed = bind {
            key = 'pvZoom', transform = function(v) return Preview.isZoomed(v) end,
        }
        local canZoomOut = bind {
            key = 'pvZoom',
            transform = function(v) return (tonumber(v) or Preview.ZOOM_FIT) > Preview.ZOOM_FIT + ZOOM_EPS end,
        }
        local canZoomIn = bind {
            keys = { 'pvZoom', 'pvQuality' },
            transform = function(values)
                local z = tonumber(values.pvZoom) or Preview.ZOOM_FIT
                local maxZoom = Preview.maxZoom(Preview.qualitySize(values.pvQuality))
                return z < maxZoom - ZOOM_EPS
            end,
        }

        local zoomRow = {
            f:static_text { title = T('pv.zoom'), tooltip = T('pv.zoom.tip') },
        }
        for index, level in ipairs(Preview.ZOOM_LEVELS) do
            zoomRow[#zoomRow + 1] = f:push_button {
                title = T(level.titleKey), width = 54, tooltip = T('pv.zoom.tip'),
                action = function()
                    local levels = Preview.zoomLevels(Preview.qualitySize(props.pvQuality))
                    zoomTo(levels[index].value)
                end,
            }
        end
        zoomRow[#zoomRow + 1] = f:spacer { fill_horizontal = 1 }
        zoomRow[#zoomRow + 1] = f:push_button {
            title = '−', width = 40, enabled = canZoomOut, tooltip = T('pv.zoom.minus.tip'),
            action = function() zoomStep(-1) end,
        }
        zoomRow[#zoomRow + 1] = f:push_button {
            title = '+', width = 40, enabled = canZoomIn, tooltip = T('pv.zoom.plus.tip'),
            action = function() zoomStep(1) end,
        }
        zoomRow.fill_horizontal = 1

        local qualityItems = {}
        for i, item in ipairs(Preview.QUALITIES) do
            qualityItems[i] = { title = T(item.titleKey), value = item.value }
        end

        local panRow = {
            f:push_button { title = '←', width = 54, enabled = zoomed,
                tooltip = T('pv.pan.left.tip'), action = function() pan(-Preview.PAN_STEP, 0) end },
            f:push_button { title = '↑', width = 54, enabled = zoomed,
                tooltip = T('pv.pan.up.tip'), action = function() pan(0, -Preview.PAN_STEP) end },
            f:push_button { title = '↓', width = 54, enabled = zoomed,
                tooltip = T('pv.pan.down.tip'), action = function() pan(0, Preview.PAN_STEP) end },
            f:push_button { title = '→', width = 54, enabled = zoomed,
                tooltip = T('pv.pan.right.tip'), action = function() pan(Preview.PAN_STEP, 0) end },
            f:push_button { title = T('pv.center'), width = 96, enabled = zoomed,
                tooltip = T('pv.center.tip'), action = function()
                    props.pvPanX = 0.5
                    props.pvPanY = 0.5
                end },
            f:spacer { fill_horizontal = 1 },
            f:checkbox { title = T('pv.sync'), value = bind('pvSync'), tooltip = T('pv.sync.tip') },
        }
        panRow.fill_horizontal = 1

        return f:column {
            spacing = f:control_spacing(),
            f:row {
                spacing = Preview.GUTTER,
                f:column {
                    spacing = f:label_spacing(),
                    f:static_text { title = T('pv.before'), width = Preview.PANEL, alignment = 'center',
                        font = '<system/bold>' },
                    f:picture { value = bind('pvBefore'), width = Preview.PANEL, height = Preview.PANEL },
                },
                f:column {
                    spacing = f:label_spacing(),
                    f:static_text { title = T('pv.after'), width = Preview.PANEL, alignment = 'center',
                        font = '<system/bold>' },
                    f:picture { value = bind('pvAfter'), width = Preview.PANEL, height = Preview.PANEL },
                },
            },
            f:spacer { height = 24 },
            f:row(zoomRow),
            f:spacer { height = 12 },
            f:row(panRow),
            f:spacer { height = 20 },
            f:separator { fill_horizontal = 1 },
            f:static_text { title = bind('pvStatus'), width = Preview.COMPARE_WIDTH, height_in_lines = 2 },
            f:spacer { height = 18 },
            f:row {
                f:static_text { title = T('pv.quality'), tooltip = T('pv.quality.tip') },
                f:popup_menu { value = bind('pvQuality'), items = qualityItems, width = 210,
                    tooltip = T('pv.quality.tip') },
                f:spacer { fill_horizontal = 1 },
                f:checkbox { title = T('pv.live'), value = bind('pvLive'), tooltip = T('pv.live.tip') },
                f:push_button { title = T('pv.update'), tooltip = T('pv.update.tip'),
                    enabled = opts.photo ~= nil, action = function() state.force = true end },
            },
        }
    end
    return obj
end

return Preview

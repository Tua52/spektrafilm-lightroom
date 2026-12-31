--[[ Render workflow: Lightroom render or original RAW -> spektrafilm -> 16-bit TIFF -> catalog. ]]

local LrApplication = import 'LrApplication'
local LrDialogs = import 'LrDialogs'
local LrExportSession = import 'LrExportSession'
local LrFileUtils = import 'LrFileUtils'
local LrFunctionContext = import 'LrFunctionContext'
local LrPathUtils = import 'LrPathUtils'
local LrProgressScope = import 'LrProgressScope'
local LrTasks = import 'LrTasks'

local Dialogs = require 'Dialogs'
local I18n = require 'I18n'
local JSON = require 'JSON'
local Params = require 'Params'
local Runtime = require 'Runtime'
local Welcome = require 'Welcome'

local RenderTask = {}

local T = I18n.t
local RAW_FORMATS = { RAW = true, DNG = true }

local function safeName(s)
    return (tostring(s or ''):gsub('[^%w%-_]', '_'))
end

function RenderTask.ensureRuntime()
    if not Welcome.maybeShow() then return false end
    if Runtime.isReady() then return true end
    local update = Runtime.needsUpdate()
    local answer = LrDialogs.confirm(T(update and 'setup.update.title' or 'setup.ask.title'),
        T(update and 'setup.update.msg' or 'setup.ask.msg'), T('setup.ask.ok'), T('btn.cancel'))
    if answer ~= 'ok' then return false end
    local ok, msg
    LrFunctionContext.callWithContext('spektrafilm setup', function(context)
        local progress = LrProgressScope { title = T('setup.progress'), functionContext = context }
        ok, msg = Runtime.setup(progress)
        progress:done()
    end)
    if not ok then
        LrDialogs.message(T('setup.failed'), msg, 'critical')
        return false
    end
    return true
end

local function exportSettings(workDir)
    return {
        LR_export_destinationType = 'specificFolder',
        LR_export_destinationPathPrefix = workDir,
        LR_export_useSubfolder = false,
        LR_format = 'TIFF',
        LR_export_bitDepth = 16,
        LR_export_colorSpace = 'ProPhotoRGB',
        LR_tiff_compressionMethod = 'compressionMethod_None',
        LR_collisionHandling = 'rename',
        LR_renamingTokensOn = false,
        LR_size_doConstrain = false,
        LR_outputSharpeningOn = false,
        LR_minimizeEmbeddedMetadata = false,
        LR_embeddedMetadataOption = 'all',
        LR_removeLocationMetadata = false,
        LR_reimportExportedPhoto = false,
        LR_useWatermark = false,
        LR_export_postProcessing = 'doNothing',
        LR_includeVideoFiles = false,
    }
end

-- Unique output path next to the original, also unique within this batch.
local function outputPath(original, film, reserved)
    local dir = LrPathUtils.parent(original)
    local base = LrPathUtils.removeExtension(LrPathUtils.leafName(original)) .. '_sf_' .. safeName(film)
    local n = 0
    while true do
        local name = base .. (n > 0 and ('-' .. n) or '') .. '.tif'
        local p = LrPathUtils.child(dir, name)
        if not reserved[p] and not LrFileUtils.exists(p) then
            reserved[p] = true
            return p
        end
        n = n + 1
    end
end

local function jobParams(settings, useRaw)
    local spec = Params.spec(settings, false)
    local ov = JSON.object({})
    for k, v in pairs(spec.overrides) do ov[k] = v end
    local ae = settings.autoExposure or 'auto'
    if ae == 'auto' then ov['camera.auto_exposure'] = useRaw else ov['camera.auto_exposure'] = (ae == 'on') end
    if settings.scale and settings.scale < 1 then ov['io.upscale_factor'] = settings.scale end
    spec.overrides = ov
    return spec
end

--[[ items: list of { photo = LrPhoto (source to render), stackWith = LrPhoto|nil } ]]
local function run(context, items, settings)
    local catalog = LrApplication.activeCatalog()
    local progress = LrProgressScope { title = 'spektrafilm', functionContext = context }
    local workDir = Runtime.newWorkDir('render')
    context:addCleanupHandler(function() LrFileUtils.delete(workDir) end)

    -- 1. Inputs -------------------------------------------------------------
    local jobs, tiffItems, skipped = {}, {}, {}
    local reserved = {}
    for _, it in ipairs(items) do
        local photo = it.photo
        local path = photo:getRawMetadata('path')
        local fmt = photo:getRawMetadata('fileFormat')
        if fmt == 'VIDEO' then
            skipped[#skipped + 1] = T('r.video', LrPathUtils.leafName(path))
        elseif settings.inputMode == 'raw' and RAW_FORMATS[fmt] and LrFileUtils.exists(path) then
            it.useRaw = true
            it.input = path
        else
            tiffItems[#tiffItems + 1] = it
        end
    end

    if #tiffItems > 0 then
        progress:setCaption(T('r.lrRender', #tiffItems))
        local photos, byPhoto = {}, {}
        for i, it in ipairs(tiffItems) do
            photos[i] = it.photo
            byPhoto[it.photo.localIdentifier] = it
        end
        local session = LrExportSession { photosToExport = photos, exportSettings = exportSettings(workDir) }
        local done = 0
        for _, rendition in session:renditions() do
            local ok, pathOrMsg = rendition:waitForRender()
            local it = byPhoto[rendition.photo.localIdentifier]
            if ok then
                it.input = pathOrMsg
            elseif it then
                skipped[#skipped + 1] = tostring(it.photo:getFormattedMetadata('fileName')) .. ': ' .. tostring(pathOrMsg)
            end
            done = done + 1
            progress:setPortionComplete(done, #tiffItems)
            if progress:isCanceled() then return end
        end
    end

    for i, it in ipairs(items) do
        if it.input then
            local original = it.photo:getRawMetadata('path')
            it.output = outputPath(original, settings.film, reserved)
            jobs[#jobs + 1] = {
                id = tostring(i),
                input = it.input,
                input_mode = it.useRaw and 'raw' or 'tiff',
                input_transform = settings.inputTransform,
                raw = { white_balance = settings.rawWhiteBalance, lens_correction = settings.rawLensCorrection },
                metadata_source = it.useRaw and original or it.input,
                output = it.output,
                output_color_space = settings.outputColorSpace,
                bit_depth = 16,
                params = jobParams(settings, it.useRaw == true),
            }
            it.jobId = tostring(i)
        end
    end
    if #jobs == 0 then
        LrDialogs.message('spektrafilm', T('r.nothing', table.concat(skipped, '\n')), 'warning')
        return
    end

    -- 2. Simulation -----------------------------------------------------------
    local files = {
        progress = Runtime.join(workDir, 'progress.json'),
        cancel = Runtime.join(workDir, 'cancel.flag'),
        result = Runtime.join(workDir, 'result.json'),
    }
    local jobsPath = Runtime.join(workDir, 'jobs.json')
    Runtime.writeJson(jobsPath, {
        progress_file = files.progress, cancel_file = files.cancel, result_file = files.result, jobs = jobs,
    })
    progress:setPortionComplete(0, 1)
    progress:setCaption(T('r.simulating', #jobs))
    local code, log = Runtime.runBridgeWithProgress({ 'render', '--jobs', jobsPath }, files, progress, 'render.log')
    local result = Runtime.readJson(files.result)
    -- 137 = 128 + SIGKILL (macOS/Linux out-of-memory kill); 9 / -9 depending on how the shell reports it.
    local killed = code == 137 or code == 9 or code == -9
    if not result then
        local key = killed and 'r.killed' or 'r.exitCode'
        LrDialogs.message(T('r.failed'), T(key, tostring(code), Runtime.tail(log)), 'critical')
        return
    end

    -- 3. Import ----------------------------------------------------------------
    progress:setCaption(T('r.importing'))
    local byId = {}
    for _, it in ipairs(items) do if it.jobId then byId[it.jobId] = it end end
    local added, failures = {}, {}
    for _, r in ipairs(result.results or {}) do
        local name = LrPathUtils.leafName(tostring(r.input))
        if not r.ok then
            failures[#failures + 1] = name .. ': ' .. tostring(r.error)
        elseif type(r.downscaled) == 'table' then
            local d = r.downscaled
            failures[#failures + 1] = T('r.downscaled', name, tonumber(d.percent) or 0,
                tonumber(d.requested_percent) or 100, tonumber(d.available_gb) or 0)
        end
    end
    -- The bridge died before finishing the batch (e.g. killed by the OS while rendering).
    if result.status == 'running' then
        failures[#failures + 1] = T(killed and 'r.killed' or 'r.exitCode', tostring(code), '')
    end
    local settingsJson = JSON.encode(settings)
    -- Add the photos first, metadata in a second transaction: an error while writing plugin
    -- metadata must not roll back (or silently skip) the import itself.
    local toTag = {}
    local function addAll()
        for _, r in ipairs(result.results or {}) do
            local it = byId[tostring(r.id)]
            if r.ok and it then
                if LrFileUtils.exists(r.output) ~= 'file' then
                    failures[#failures + 1] = T('r.addFailed', LrPathUtils.leafName(tostring(r.output)), 'file not found')
                else
                    local stack = settings.stack and (it.stackWith or it.photo) or nil
                    local ok, photo = false, nil
                    if stack then ok, photo = pcall(catalog.addPhoto, catalog, r.output, stack, 'above') end
                    if not ok or not photo then ok, photo = pcall(catalog.addPhoto, catalog, r.output) end
                    if ok and photo then
                        added[#added + 1] = photo
                        toTag[#toTag + 1] = { photo = photo, source = it.photo }
                    else
                        failures[#failures + 1] = T('r.addFailed', LrPathUtils.leafName(r.output), tostring(photo))
                    end
                end
            end
        end
    end
    local wok, status = LrTasks.pcall(catalog.withWriteAccessDo, catalog, T('r.undo'), addAll, { timeout = 300 })
    if not wok or status == 'aborted' then
        failures[#failures + 1] = T('r.importFailed', wok and 'catalog busy (timeout)' or tostring(status))
    end
    if #toTag > 0 then
        LrTasks.pcall(catalog.withWriteAccessDo, catalog, T('r.undo'), function()
            for _, t in ipairs(toTag) do
                pcall(function()
                    t.photo:setPropertyForPlugin(_PLUGIN, 'sfFilm', tostring(settings.film))
                    t.photo:setPropertyForPlugin(_PLUGIN, 'sfSource', t.source:getRawMetadata('uuid'))
                    t.photo:setPropertyForPlugin(_PLUGIN, 'sfParams', settingsJson)
                end)
            end
        end, { timeout = 60 })
    end
    progress:done()

    if #added > 0 then pcall(catalog.setSelectedPhotos, catalog, added[1], added) end
    local msg = T('r.done', #added)
    if result.status == 'cancelled' then msg = msg .. '\n' .. T('r.cancelled') end
    for _, s in ipairs(skipped) do failures[#failures + 1] = s end
    if #failures > 0 then
        LrDialogs.message('spektrafilm', T('r.problems', msg, table.concat(failures, '\n'), log), 'warning')
    else
        LrDialogs.showBezel(msg)
    end
end

function RenderTask.render()
    LrTasks.startAsyncTask(function()
        if not RenderTask.ensureRuntime() then return end
        local catalog = LrApplication.activeCatalog()
        local photos = catalog:getTargetPhotos()
        if #photos == 0 then
            LrDialogs.message('spektrafilm', T('r.selectFirst'), 'info')
            return
        end
        local rawCount = 0
        for _, p in ipairs(photos) do
            if RAW_FORMATS[p:getRawMetadata('fileFormat')] then rawCount = rawCount + 1 end
        end
        local settings = Dialogs.render(Params.load(), { count = #photos, rawCount = rawCount })
        if not settings then return end
        Params.save(settings)
        local items = {}
        for i, p in ipairs(photos) do items[i] = { photo = p } end
        LrFunctionContext.callWithContext('spektrafilm render', function(context)
            LrDialogs.attachErrorDialogToFunctionContext(context)
            run(context, items, settings)
        end)
    end)
end

function RenderTask.rerender()
    LrTasks.startAsyncTask(function()
        if not RenderTask.ensureRuntime() then return end
        local catalog = LrApplication.activeCatalog()
        local photos = catalog:getTargetPhotos()
        local items, initial = {}, nil
        for _, p in ipairs(photos) do
            local srcId = p:getPropertyForPlugin(_PLUGIN, 'sfSource')
            local src = srcId and catalog:findPhotoByUuid(srcId)
            if src then
                items[#items + 1] = { photo = src, stackWith = src }
                if not initial then
                    local ok, s = pcall(JSON.decode, p:getPropertyForPlugin(_PLUGIN, 'sfParams') or '')
                    if ok and type(s) == 'table' then initial = s end
                end
            end
        end
        if #items == 0 then
            LrDialogs.message('spektrafilm', T('r.selectRendered'), 'info')
            return
        end
        local settings = Dialogs.render(initial or Params.load(), { count = #items, rerender = true })
        if not settings then return end
        Params.save(settings)
        LrFunctionContext.callWithContext('spektrafilm re-render', function(context)
            LrDialogs.attachErrorDialogToFunctionContext(context)
            run(context, items, settings)
        end)
    end)
end

return RenderTask

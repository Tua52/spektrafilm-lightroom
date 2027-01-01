--[[ Generate samples: one photo rendered with several films, composed into a grid JPEG. ]]

local LrApplication = import 'LrApplication'
local LrDialogs = import 'LrDialogs'
local LrExportSession = import 'LrExportSession'
local LrFileUtils = import 'LrFileUtils'
local LrFunctionContext = import 'LrFunctionContext'
local LrPathUtils = import 'LrPathUtils'
local LrProgressScope = import 'LrProgressScope'
local LrShell = import 'LrShell'
local LrTasks = import 'LrTasks'

local Dialogs = require 'Dialogs'
local I18n = require 'I18n'
local RenderTask = require 'RenderTask'
local Runtime = require 'Runtime'

local SampleTask = {}

local T = I18n.t

-- Unique sample-sheet path next to the original (<name>_samples.jpg, then -1, -2...).
function SampleTask.outputPath(original, reserved)
    reserved = reserved or {}
    local dir = LrPathUtils.parent(original)
    local base = LrPathUtils.removeExtension(LrPathUtils.leafName(original)) .. '_samples'
    local n = 0
    while true do
        local name = base .. (n > 0 and ('-' .. n) or '') .. '.jpg'
        local path = LrPathUtils.child(dir, name)
        if not reserved[path] and not LrFileUtils.exists(path) then
            reserved[path] = true
            return path
        end
        n = n + 1
    end
end

--[[ The Lightroom render for the sheet: same settings as the normal "Lightroom render"
     input, but constrained to the tile size. Exposed for tests. ]]
function SampleTask.exportSettings(workDir, size)
    return {
        LR_export_destinationType = 'specificFolder',
        LR_export_destinationPathPrefix = workDir,
        LR_export_useSubfolder = false,
        LR_format = 'TIFF',
        LR_export_bitDepth = 16,
        LR_export_colorSpace = 'ProPhotoRGB',
        LR_tiff_compressionMethod = 'compressionMethod_None',
        LR_size_doConstrain = true,
        LR_size_resizeType = 'wh',
        LR_size_maxWidth = size,
        LR_size_maxHeight = size,
        LR_size_doNotEnlarge = true,
        LR_size_units = 'pixels',
        LR_size_resolution = 72,
        LR_size_resolutionUnits = 'inch',
        LR_collisionHandling = 'rename',
        LR_renamingTokensOn = false,
        LR_outputSharpeningOn = false,
        LR_minimizeEmbeddedMetadata = true,
        LR_embeddedMetadataOption = 'all',
        LR_removeLocationMetadata = false,
        LR_reimportExportedPhoto = false,
        LR_useWatermark = false,
        LR_export_postProcessing = 'doNothing',
        LR_includeVideoFiles = false,
    }
end

local function exportInput(photo, workDir, size)
    local session = LrExportSession { photosToExport = { photo },
        exportSettings = SampleTask.exportSettings(workDir, size) }
    for _, rendition in session:renditions() do
        local ok, pathOrMsg = rendition:waitForRender()
        if ok then return pathOrMsg end
        return nil, tostring(pathOrMsg)
    end
    return nil, 'no rendition'
end

local function failureList(result)
    local lines = {}
    for _, f in ipairs((result and result.failed) or {}) do
        lines[#lines + 1] = tostring(f.name or f.id or '?') .. ': ' .. tostring(f.error)
    end
    return table.concat(lines, '\n')
end

local function run(context, photo, settings)
    local progress = LrProgressScope { title = T('samples.progress'), functionContext = context }
    local workDir = Runtime.newWorkDir('samples')
    context:addCleanupHandler(function() LrFileUtils.delete(workDir) end)

    progress:setCaption(T('samples.exporting'))
    local input, exportErr = exportInput(photo, workDir, settings.size)
    if not input then
        progress:done()
        LrDialogs.message('spektrafilm', T('samples.exportFailed', tostring(exportErr)), 'critical')
        return
    end

    local original = photo:getRawMetadata('path')
    local output = SampleTask.outputPath(original)
    local files = {
        progress = Runtime.join(workDir, 'progress.json'),
        cancel = Runtime.join(workDir, 'cancel.flag'),
        result = Runtime.join(workDir, 'result.json'),
    }
    local specPath = Runtime.join(workDir, 'sample-sheet.json')
    Runtime.writeJson(specPath, {
        input = input,
        films = settings.films,
        include_original = settings.includeOriginal == true,
        size = settings.size,
        columns = 0,
        output = output,
        title = LrPathUtils.leafName(original),
        original_label = T('samples.originalLabel'),
        progress_file = files.progress,
        cancel_file = files.cancel,
        result_file = files.result,
    })

    progress:setPortionComplete(0, 1)
    progress:setCaption(T('samples.running', #settings.films + (settings.includeOriginal and 1 or 0)))
    local code, log = Runtime.runBridgeWithProgress({ 'sample-sheet', '--spec', specPath }, files, progress,
        'samples.log')
    local result = Runtime.readJson(files.result)
    progress:done()

    if not result then
        LrDialogs.message(T('samples.failed'), T('samples.exitCode', tostring(code), Runtime.tail(log)), 'critical')
        return
    end
    if result.status == 'cancelled' then
        LrDialogs.message('spektrafilm', T('samples.cancelled'), 'info')
        return
    end
    if result.status == 'failed' or not result.output then
        local failures = failureList(result)
        LrDialogs.message(T('samples.failed'),
            failures ~= '' and failures or tostring(result.error or T('samples.failedGeneric')), 'critical')
        return
    end

    local msg = T('samples.done', tostring(result.output), tonumber(result.width or 0) or 0,
        tonumber(result.height or 0) or 0)
    local failures = failureList(result)
    if failures ~= '' then
        LrDialogs.message(T('samples.partial'), msg .. '\n\n' .. failures, 'warning')
        return
    end
    local answer = LrDialogs.confirm(T('samples.doneTitle'), msg, T('samples.show'), T('samples.close'))
    if answer == 'ok' then
        local ok, err = pcall(LrShell.revealInShell, tostring(result.output))
        if not ok then
            LrDialogs.message('spektrafilm', tostring(result.output) .. '\n\n' .. tostring(err), 'info')
        end
    end
end

function SampleTask.run()
    LrTasks.startAsyncTask(function()
        if not RenderTask.ensureRuntime() then return end
        local catalog = LrApplication.activeCatalog()
        local photos = catalog:getTargetPhotos()
        if #photos == 0 then
            LrDialogs.message('spektrafilm', T('r.selectFirst'), 'info')
            return
        end
        local photo = photos[1]
        if photo:getRawMetadata('fileFormat') == 'VIDEO' then
            LrDialogs.message('spektrafilm', T('samples.video'), 'info')
            return
        end
        local photoPath = photo:getRawMetadata('path')
        local settings = Dialogs.samples { name = LrPathUtils.leafName(photoPath or ''), count = #photos }
        if not settings then return end
        if #settings.films == 0 and not settings.includeOriginal then
            LrDialogs.message('spektrafilm', T('samples.selectAtLeast'), 'info')
            return
        end
        LrFunctionContext.callWithContext('spektrafilm samples', function(context)
            LrDialogs.attachErrorDialogToFunctionContext(context)
            run(context, photo, settings)
        end)
    end)
end

return SampleTask

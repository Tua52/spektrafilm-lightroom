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
local Recipe = require 'Recipe'
local Runtime = require 'Runtime'
local Welcome = require 'Welcome'

local RenderTask = {}

local T = I18n.t
local RAW_FORMATS = { RAW = true, DNG = true }

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

local function safeName(s)
    return (tostring(s or ''):gsub('[^%w%-_]', '_'))
end

local function rawPathOf(photo)
    if not photo or not RAW_FORMATS[photo:getRawMetadata('fileFormat')] then return nil end
    local path = photo:getRawMetadata('path')
    if LrFileUtils.exists(path) == 'file' then return path end
    return nil
end

local function fileExists(path)
    return path and LrFileUtils.exists(path) == 'file'
end

--[[ Output directory for a photo. outputMode: original | subfolder | custom.
     Exported so the preview/preflight and tests can share the same logic. ]]
function RenderTask.outputDir(original, settings)
    local parent = LrPathUtils.parent(original)
    local mode = (settings and settings.outputMode) or 'original'
    if mode == 'subfolder' then
        local parts = {}
        local sub = tostring(settings.outputSubfolder or ''):gsub('^%s+', ''):gsub('%s+$', '')
        sub = sub:gsub('^[\\/]+', '')
        for part in sub:gmatch('[^\\/]+') do
            if part ~= '.' and part ~= '..' then parts[#parts + 1] = part end
        end
        if #parts == 0 then parts[1] = 'spektrafilm' end
        local dir = parent
        for _, part in ipairs(parts) do dir = LrPathUtils.child(dir, part) end
        return dir
    elseif mode == 'custom' then
        local c = trim(settings.outputCustomFolder)
        if c ~= '' then return c end
        return parent
    end
    return parent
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

local function jpegExportSettings(dir)
    return {
        LR_export_destinationType = 'specificFolder',
        LR_export_destinationPathPrefix = dir,
        LR_export_useSubfolder = false,
        LR_format = 'JPEG',
        LR_jpeg_quality = 0.85,
        LR_export_colorSpace = 'sRGB',
        LR_size_doConstrain = false,
        LR_outputSharpeningOn = false,
        LR_renamingTokensOn = false,
        LR_collisionHandling = 'rename',
        LR_useWatermark = false,
        LR_reimportExportedPhoto = false,
        LR_minimizeEmbeddedMetadata = false,
        LR_embeddedMetadataOption = 'all',
        LR_removeLocationMetadata = false,
        LR_export_postProcessing = 'doNothing',
        LR_includeVideoFiles = false,
    }
end

-- Unique render path in destDir, also unique within this batch.
local function uniqueOutputPath(destDir, original, film, reserved)
    local base = LrPathUtils.removeExtension(LrPathUtils.leafName(original)) .. '_sf_' .. safeName(film)
    local n = 0
    while true do
        local name = base .. (n > 0 and ('-' .. n) or '') .. '.tif'
        local p = LrPathUtils.child(destDir, name)
        if not reserved[p] and not LrFileUtils.exists(p) then
            reserved[p] = true
            return p
        end
        n = n + 1
    end
end

-- Moves a freshly rendered file over an existing render without losing the old one on failure.
local function replaceFile(tmp, final)
    local bak = final .. '.sfbak'
    if LrFileUtils.exists(bak) then LrFileUtils.delete(bak) end
    local hadOld = LrFileUtils.exists(final) == 'file'
    if hadOld then
        local moved, merr = LrFileUtils.move(final, bak)
        if not moved then return false, tostring(merr) end
    end
    local ok, err = LrFileUtils.move(tmp, final)
    if not ok then
        if hadOld then LrFileUtils.move(bak, final) end
        return false, tostring(err)
    end
    if hadOld then LrFileUtils.delete(bak) end
    return true
end

local function formatSize(bytes)
    if not bytes then return T('preflight.unknown') end
    if bytes >= 1e9 then return string.format('%.1f GB', bytes / 1e9) end
    return string.format('%.0f MB', bytes / 1e6)
end

local function minutesRange(lo, hi)
    local a = math.max(1, math.floor(lo / 60 + 0.5))
    local b = math.max(a, math.ceil(hi / 60))
    return a, b
end

--[[ Rough resource estimate for a batch: output size, time range and free space.
     Time is deliberately a wide range; it only needs to set expectations. ]]
function RenderTask.preflight(items, settings)
    local scale = tonumber(settings.scale) or 1
    local pixels, unknown = 0, 0
    for _, it in ipairs(items) do
        local dims = it.photo:getRawMetadata('dimensions')
        local w, h = 0, 0
        if type(dims) == 'table' then
            w, h = tonumber(dims.width) or 0, tonumber(dims.height) or 0
        elseif type(dims) == 'string' then
            w, h = dims:match('(%d+)%s*x%s*(%d+)')
            w, h = tonumber(w) or 0, tonumber(h) or 0
        end
        if w > 0 and h > 0 then
            pixels = pixels + w * h * scale * scale
        else
            unknown = unknown + 1
        end
    end
    local bytes = pixels * 6 * 1.02 + (#items * 2e6)
    if settings.exportJpeg then bytes = bytes + pixels * 0.35 end
    local mp = pixels / 1e6
    local lowSeconds = 1.5 * mp + 1.0 * #items
    local highSeconds = 10 * mp + 4.0 * #items
    local free
    local first = items[1]
    if first then
        local p = first.photo:getRawMetadata('path')
        local dir = p and RenderTask.outputDir(p, settings) or nil
        while dir and LrFileUtils.exists(dir) ~= 'directory' do
            local par = LrPathUtils.parent(dir)
            if not par or par == dir then dir = nil else dir = par end
        end
        if dir and LrFileUtils.volumeAttributes then
            local ok, attrs = pcall(LrFileUtils.volumeAttributes, dir)
            if ok and type(attrs) == 'table' and tonumber(attrs.fileSystemFreeSize) then
                free = tonumber(attrs.fileSystemFreeSize)
            end
        end
    end
    return {
        pixels = pixels, unknown = unknown, bytes = bytes, free = free,
        lowSeconds = lowSeconds, highSeconds = highSeconds,
    }
end

local function profileNames()
    local data = Runtime.profiles()
    local films, prints = {}, {}
    if data then
        for _, p in ipairs(data.films or {}) do films[p.id] = p.name end
        for _, p in ipairs(data.prints or {}) do prints[p.id] = p.name end
    end
    return films, prints
end

-- Exports JPEG copies with Lightroom's renderer (no second Python run).
local function exportJpegs(finished, failures, progress)
    local groups, order = {}, {}
    for _, fin in ipairs(finished) do
        local path = fin.item.finalOutput
        local dir = LrPathUtils.parent(path)
        if fin.item.replace then
            -- A deterministic JPEG name replaces the old copy. It is removed first so
            -- Lightroom does not add "-2", "-3"... copies on every re-render.
            local old = LrPathUtils.removeExtension(path) .. '.jpg'
            if LrFileUtils.exists(old) == 'file' then LrFileUtils.delete(old) end
        end
        if not groups[dir] then groups[dir] = {}; order[#order + 1] = dir end
        local photos = groups[dir]
        photos[#photos + 1] = fin.photo
    end
    local count = 0
    for _, dir in ipairs(order) do
        if progress then progress:setCaption(T('r.jpegExporting')) end
        local ok, err = LrTasks.pcall(function()
            local session = LrExportSession { photosToExport = groups[dir], exportSettings = jpegExportSettings(dir) }
            for _, rendition in session:renditions() do
                local rok, pathOrMsg = rendition:waitForRender()
                if rok then
                    count = count + 1
                else
                    failures[#failures + 1] = T('r.jpegFailed', tostring(rendition.photo:getFormattedMetadata('fileName')),
                        tostring(pathOrMsg))
                end
            end
        end)
        if not ok then failures[#failures + 1] = T('r.jpegFailed', dir, tostring(err)) end
    end
    return count
end

local function findSourceFromRecipe(catalog, recipe)
    local source = recipe and recipe.source or {}
    local uuid = source.uuid
    if uuid then
        local ok, photo = LrTasks.pcall(catalog.findPhotoByUuid, catalog, uuid)
        if ok and photo then return photo end
    end
    local path = source.path
    if path then
        local ok, photo = LrTasks.pcall(catalog.findPhotoByPath, catalog, path)
        if ok and photo then return photo end
    end
    return nil
end

--[[ items: list of { photo = LrPhoto (source to render), stackWith = LrPhoto|nil,
                      previous = LrPhoto|nil, previousPath = string|nil, previousFilm = string|nil } ]]
local function run(context, items, settings, opts)
    opts = opts or {}
    local catalog = LrApplication.activeCatalog()
    local progress = LrProgressScope { title = 'spektrafilm', functionContext = context }
    local workDir = Runtime.newWorkDir('render')
    context:addCleanupHandler(function() LrFileUtils.delete(workDir) end)

    -- Preflight only for batches and only on the first attempt of a batch.
    -- Re-render from the rendered-photos manager confirms once itself.
    if not opts.isRetry and not opts.skipPreflight and #items > 1 then
        local pf = RenderTask.preflight(items, settings)
        local a, b = minutesRange(pf.lowSeconds, pf.highSeconds)
        local freeText = pf.free and formatSize(pf.free) or T('preflight.unknown')
        local body = T('preflight.body', formatSize(pf.bytes), T('preflight.timeRange', a, b), freeText)
        if pf.unknown > 0 then body = body .. '\n' .. T('preflight.unknownCount', pf.unknown) end
        if pf.free and pf.bytes > pf.free then body = body .. '\n\n' .. T('preflight.lowSpace') end
        local answer = LrDialogs.confirm(T('preflight.title', #items), body, T('preflight.go'), T('btn.cancel'))
        if answer ~= 'ok' then progress:done(); return end
    end

    -- 1. Inputs -------------------------------------------------------------
    local jobs, tiffItems, skipped = {}, {}, {}
    local reserved = {}
    for _, it in ipairs(items) do
        local photo = it.photo
        local path = photo:getRawMetadata('path')
        local fmt = photo:getRawMetadata('fileFormat')
        if fmt == 'VIDEO' then
            skipped[#skipped + 1] = T('r.video', LrPathUtils.leafName(path))
        elseif settings.inputMode == 'raw' and RAW_FORMATS[fmt] and LrFileUtils.exists(path) == 'file' then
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
            local destDir = RenderTask.outputDir(original, settings)
            if LrFileUtils.exists(destDir) ~= 'directory' then
                LrFileUtils.createAllDirectories(destDir)
            end
            if LrFileUtils.exists(destDir) ~= 'directory' then
                skipped[#skipped + 1] = T('r.outputDirFailed', destDir)
            else
                local replace, final, jobOutput = false, nil, nil
                if it.previous and settings.rerenderReplace ~= false and it.previousPath
                        and LrPathUtils.parent(it.previousPath) == destDir
                        and (it.previousFilm == nil or it.previousFilm == settings.film) then
                    -- Overwrite the selected render in place: same path, same catalog entry, no -1 copy.
                    replace = true
                    final = it.previousPath
                    reserved[final] = true
                    jobOutput = uniqueOutputPath(LrPathUtils.parent(final), original, settings.film, reserved)
                else
                    final = uniqueOutputPath(destDir, original, settings.film, reserved)
                    jobOutput = final
                end
                it.replace = replace
                it.finalOutput = final
                it.jobOutput = jobOutput
                it.output = final
                jobs[#jobs + 1] = {
                    id = tostring(i),
                    input = it.input,
                    input_mode = it.useRaw and 'raw' or 'tiff',
                    input_transform = settings.inputTransform,
                    raw = { white_balance = settings.rawWhiteBalance, lens_correction = settings.rawLensCorrection },
                    metadata_source = it.useRaw and original or it.input,
                    output = jobOutput,
                    output_color_space = settings.outputColorSpace,
                    bit_depth = 16,
                    render_profile = settings.renderProfile or 'balanced',
                    params = Params.jobSpec(settings, it.useRaw == true),
                }
                it.jobId = tostring(i)
            end
        end
    end
    if #jobs == 0 then
        LrDialogs.message('spektrafilm', T('r.nothing', table.concat(skipped, '\n')), 'warning')
        progress:done()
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
        progress:done()
        return
    end

    -- 3. Collect results and import -------------------------------------------------
    local failures, retry, retrySeen = {}, {}, {}
    local function addRetry(it)
        if it and not retrySeen[it] then retrySeen[it] = true; retry[#retry + 1] = it end
    end
    if result.status == 'running' then
        failures[#failures + 1] = T(killed and 'r.killed' or 'r.exitCode', tostring(code), '')
    end
    local resById = {}
    for _, r in ipairs(result.results or {}) do resById[tostring(r.id)] = r end
    local toAdd, replacedItems = {}, {}
    for _, it in ipairs(items) do
        if it.jobId then
            local r = resById[it.jobId]
            local fileName = LrPathUtils.leafName(tostring(it.photo:getRawMetadata('path') or '?'))
            if not r then
                failures[#failures + 1] = T('r.notFinished', fileName)
                addRetry(it)
            elseif not r.ok then
                failures[#failures + 1] = fileName .. ': ' .. tostring(r.error)
                addRetry(it)
            else
                if type(r.downscaled) == 'table' then
                    local d = r.downscaled
                    failures[#failures + 1] = T('r.downscaled', fileName, tonumber(d.percent) or 0,
                        tonumber(d.requested_percent) or 100, tonumber(d.available_gb) or 0)
                end
                if it.replace then
                    local ok, err = replaceFile(it.jobOutput, it.finalOutput)
                    if ok then
                        replacedItems[#replacedItems + 1] = it
                    else
                        failures[#failures + 1] = T('r.replaceFailed', LrPathUtils.leafName(it.finalOutput), tostring(err))
                        LrFileUtils.delete(it.jobOutput)
                        addRetry(it)
                    end
                elseif fileExists(it.finalOutput) then
                    toAdd[#toAdd + 1] = it
                else
                    failures[#failures + 1] = T('r.addFailed', LrPathUtils.leafName(it.finalOutput), 'file not found')
                    addRetry(it)
                end
            end
        end
    end

    progress:setCaption(T('r.importing'))
    local added, toTag = {}, {}
    local function addAll()
        for _, it in ipairs(toAdd) do
            local stack = settings.stack and (it.stackWith or it.photo) or nil
            local ok, photo = false, nil
            if stack then ok, photo = LrTasks.pcall(catalog.addPhoto, catalog, it.finalOutput, stack, 'above') end
            if not ok or not photo then ok, photo = LrTasks.pcall(catalog.addPhoto, catalog, it.finalOutput) end
            if ok and photo then
                added[#added + 1] = photo
                local rr = resById[it.jobId]
                toTag[#toTag + 1] = { photo = photo, source = it.photo, item = it,
                    compute = rr and rr.compute or nil }
            else
                failures[#failures + 1] = T('r.addFailed', LrPathUtils.leafName(it.finalOutput), tostring(photo))
                addRetry(it)
            end
        end
        -- Replaced renders keep their existing catalog photo; only the file changed.
        for _, it in ipairs(replacedItems) do
            if it.previous then
                local rr = resById[it.jobId]
                toTag[#toTag + 1] = { photo = it.previous, source = it.photo, item = it,
                    compute = rr and rr.compute or nil }
            end
        end
    end
    local wok, status = LrTasks.pcall(catalog.withWriteAccessDo, catalog, T('r.undo'), addAll, { timeout = 300 })
    local gateOk = wok and status ~= 'aborted'
    if not gateOk then
        failures[#failures + 1] = T('r.importFailed', wok and 'catalog busy (timeout)' or tostring(status))
        added = {}
        local kept = {}
        for _, t in ipairs(toTag) do if t.item.replace then kept[#kept + 1] = t end end
        toTag = kept
        for _, it in ipairs(toAdd) do addRetry(it) end
    end

    -- Metadata, keywords and sidecar recipes for every finished render.
    local finished={}
    if #toTag > 0 then
        local settingsJson = JSON.encode(settings)
        local films, prints = profileNames()
        local filmKwName = films[settings.film] or settings.film
        local printKwName = (settings.print ~= '' and (prints[settings.print] or settings.print)) or nil
        LrTasks.pcall(catalog.withWriteAccessDo, catalog, T('r.undo'), function()
            local okParent, parentKw = LrTasks.pcall(catalog.createKeyword, catalog, 'spektrafilm', nil, true, nil, true)
            local filmKw, printKw
            if okParent and parentKw then
                local okFilm, kw = LrTasks.pcall(catalog.createKeyword, catalog, filmKwName, nil, true, parentKw, true)
                if okFilm then filmKw = kw end
                if printKwName then
                    local okPrint, kwp = LrTasks.pcall(catalog.createKeyword, catalog, printKwName, nil, true, parentKw, true)
                    if okPrint then printKw = kwp end
                end
            end
            for _, t in ipairs(toTag) do
                local src = t.source
                LrTasks.pcall(function()
                    t.photo:setPropertyForPlugin(_PLUGIN, 'sfFilm', tostring(settings.film))
                    t.photo:setPropertyForPlugin(_PLUGIN, 'sfSource', src:getRawMetadata('uuid'))
                    t.photo:setPropertyForPlugin(_PLUGIN, 'sfParams', settingsJson)
                end)
                if filmKw then LrTasks.pcall(t.photo.addKeyword, t.photo, filmKw) end
                if printKw then LrTasks.pcall(t.photo.addKeyword, t.photo, printKw) end
            end
        end, { timeout = 60 })
    end
    for _, t in ipairs(toTag) do
        local it = t.item
        local src = t.source
        -- Record the compute path this photo actually used (a per-render
        -- Advanced override can differ from the global GPU preference).
        local engineInfo = result.engine
        if type(engineInfo) == 'table' and t.compute then
            local copy = {}
            for k, v in pairs(engineInfo) do copy[k] = v end
            local computeInfo = {}
            if type(engineInfo.compute) == 'table' then
                for k, v in pairs(engineInfo.compute) do computeInfo[k] = v end
            end
            computeInfo.backend = t.compute
            computeInfo.available = t.compute ~= 'cpu'
            copy.compute = computeInfo
            engineInfo = copy
        end
        local _, rerr = Recipe.write(it.finalOutput, settings, {
            sourceUuid = src:getRawMetadata('uuid'),
            sourcePath = src:getRawMetadata('path'),
            engine = engineInfo,
            bridge = result.bridge,
        })
        if rerr then failures[#failures + 1] = T('r.recipeFailed', tostring(LrPathUtils.leafName(it.finalOutput)), tostring(rerr)) end
        finished[#finished + 1] = { photo = t.photo, item = it, replace = it.replace }
    end

    local jpegCount = 0
    if settings.exportJpeg and #finished > 0 then
        jpegCount = exportJpegs(finished, failures, progress)
    end
    progress:done()

    local selected = {}
    for _, f in ipairs(finished) do selected[#selected + 1] = f.photo end
    if #selected > 0 then LrTasks.pcall(catalog.setSelectedPhotos, catalog, selected[1], selected) end
    local msg = T('r.done', #finished)
    if jpegCount > 0 then msg = msg .. '\n' .. T('r.jpegDone', jpegCount) end
    if result.status == 'cancelled' then msg = msg .. '\n' .. T('r.cancelled') end
    for _, s in ipairs(skipped) do failures[#failures + 1] = s end
    if #failures > 0 then
        LrDialogs.message('spektrafilm', T('r.problems', msg, table.concat(failures, '\n'), log), 'warning')
    else
        LrDialogs.showBezel(msg, 2.5)
    end

    -- Offer to retry the photos that did not make it (the successful ones are kept).
    if #retry > 0 then
        local answer = LrDialogs.confirm(T('r.retry.title'), T('r.retry.msg', #retry), T('r.retry.ok'), T('r.close'))
        if answer == 'ok' then
            for _, it in ipairs(retry) do
                it.jobId, it.input, it.useRaw, it.replace = nil, nil, nil, nil
                it.finalOutput, it.jobOutput, it.output = nil, nil, nil
            end
            run(context, retry, settings, { isRetry = true })
        end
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
        local settings = Dialogs.render(Params.load(), { count = #photos, rawCount = rawCount,
            photo = photos[1], rawPath = rawPathOf(photos[1]) })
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

--[[ Film Explorer handoff: open the normal render dialog with one film
     profile preselected and all other current settings untouched. The dialog
     is still the confirmation point; this function never renders directly and
     never writes a file before the user presses the render action there. ]]
function RenderTask.tryFilm(profileId)
    LrTasks.startAsyncTask(function()
        if type(profileId) ~= 'string' or trim(profileId) == '' then
            LrDialogs.message('spektrafilm', T('explorer.try.noProfile'), 'warning')
            return
        end
        local catalog = LrApplication.activeCatalog()
        local photos = catalog:getTargetPhotos()
        if #photos ~= 1 then
            LrDialogs.message('spektrafilm', T('explorer.try.onePhoto'), 'info')
            return
        end
        local photo = photos[1]
        local format = photo:getRawMetadata('fileFormat')
        if format == 'VIDEO' then
            LrDialogs.message('spektrafilm', T('explorer.try.video'), 'warning')
            return
        end
        if not RenderTask.ensureRuntime() then return end

        local data, err = Runtime.profiles()
        if not data then
            LrDialogs.message('spektrafilm', T('explorer.try.noProfiles', tostring(err)), 'critical')
            return
        end
        local available
        for _, profile in ipairs(data.films or {}) do
            if profile.id == profileId then available = profile; break end
        end
        if not available then
            LrDialogs.message('spektrafilm', T('explorer.try.noProfile'), 'warning')
            return
        end

        local initial = Params.load()
        initial.film = profileId
        local rawCount = RAW_FORMATS[format] and 1 or 0
        local settings = Dialogs.render(initial, {
            count = 1,
            rawCount = rawCount,
            photo = photo,
            rawPath = rawPathOf(photo),
        })
        if not settings then return end
        Params.save(settings)
        local items = { { photo = photo } }
        LrFunctionContext.callWithContext('spektrafilm try film', function(context)
            LrDialogs.attachErrorDialogToFunctionContext(context)
            run(context, items, settings)
        end)
    end)
end

-- Renders the selection with the last used settings, without opening a dialog.
function RenderTask.renderLast()
    LrTasks.startAsyncTask(function()
        if not RenderTask.ensureRuntime() then return end
        local catalog = LrApplication.activeCatalog()
        local photos = catalog:getTargetPhotos()
        if #photos == 0 then
            LrDialogs.message('spektrafilm', T('r.selectFirst'), 'info')
            return
        end
        local settings = Params.load()
        local items = {}
        for i, p in ipairs(photos) do items[i] = { photo = p } end
        LrFunctionContext.callWithContext('spektrafilm render last', function(context)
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
            local path = p:getRawMetadata('path')
            local recipe = path and Recipe.read(path) or nil
            local srcId = p:getPropertyForPlugin(_PLUGIN, 'sfSource')
            if not srcId and recipe and recipe.source then srcId = recipe.source.uuid end
            local src = srcId and catalog:findPhotoByUuid(srcId) or nil
            if not src and recipe then src = findSourceFromRecipe(catalog, recipe) end
            if src then
                local stored
                local ok, s = pcall(JSON.decode, p:getPropertyForPlugin(_PLUGIN, 'sfParams') or '')
                if ok and type(s) == 'table' then stored = s end
                if not stored and recipe then stored = recipe.settings end
                local film = p:getPropertyForPlugin(_PLUGIN, 'sfFilm')
                if (not film or film == '') and recipe and recipe.settings then film = recipe.settings.film end
                items[#items + 1] = {
                    photo = src, stackWith = src,
                    previous = p, previousPath = path, previousFilm = (film ~= '' and film) or nil,
                }
                if not initial and stored then initial = stored end
            end
        end
        if #items == 0 then
            LrDialogs.message('spektrafilm', T('r.selectRendered'), 'info')
            return
        end
        local start = Params.load()
        if initial then
            for k, v in pairs(initial) do start[k] = v end
        end
        local settings = Dialogs.render(start, { count = #items, rerender = true,
            photo = items[1].photo, rawPath = rawPathOf(items[1].photo) })
        if not settings then return end
        Params.save(settings)
        LrFunctionContext.callWithContext('spektrafilm re-render', function(context)
            LrDialogs.attachErrorDialogToFunctionContext(context)
            run(context, items, settings)
        end)
    end)
end

--[[ Plan a re-render from the rendered-photos manager.

     entries: { { photo = the rendered LrPhoto, settings = its saved look,
                  path = the rendered file, film = film id, filmName = display
                  name, recipe = the recipe returned by Recipe.read }, ... }

     The source photo of each render is looked up from its recipe. Entries are
     grouped by their merged settings (saved look over the current workflow
     preferences) so a batch with the same look stays in one bridge process.
     Every group reports rerenderReplace = true and writes into the folder of
     its previous render, so the selected render is updated in place even if
     the output-folder preference has changed since then. Entries without
     settings, without an output path or without a source photo are returned
     in skipped. Exposed for tests. ]]
function RenderTask.rerenderPlan(entries, catalog, baseSettings)
    local base = baseSettings or Params.load()
    local groups, order, skipped = {}, {}, {}
    for _, entry in ipairs(entries or {}) do
        local settings = entry.settings
        local source
        if type(settings) == 'table' then
            source = findSourceFromRecipe(catalog, entry.recipe or {})
        end
        local previousPath = entry.path
        if not previousPath and entry.photo then
            previousPath = entry.photo:getRawMetadata('path')
        end
        if type(settings) ~= 'table' then
            skipped[#skipped + 1] = { entry = entry, reason = 'no settings' }
        elseif not previousPath then
            skipped[#skipped + 1] = { entry = entry, reason = 'output path missing' }
        elseif not source then
            skipped[#skipped + 1] = { entry = entry, reason = 'source missing' }
        else
            local merged = {}
            for k, v in pairs(base) do merged[k] = v end
            for k, v in pairs(settings) do merged[k] = v end
            merged.rerenderReplace = true
            merged.outputMode = 'custom'
            merged.outputCustomFolder = LrPathUtils.parent(previousPath)
            local key = JSON.encode(merged)
            local group = groups[key]
            if not group then
                group = { settings = merged, items = {}, key = key }
                groups[key] = group
                order[#order + 1] = group
            end
            group.items[#group.items + 1] = {
                photo = source,
                stackWith = source,
                previous = entry.photo,
                previousPath = previousPath,
                previousFilm = entry.film,
            }
        end
    end
    return order, skipped
end

--[[ Re-render photos from their own saved look without opening the render
     dialog. The call is asynchronous; the user confirms once before anything
     is written, then every distinct look is rendered in one bridge batch. ]]
function RenderTask.rerenderFromRecipes(entries)
    LrTasks.startAsyncTask(function()
        if not RenderTask.ensureRuntime() then return end
        local catalog = LrApplication.activeCatalog()
        local groups, skipped = RenderTask.rerenderPlan(entries, catalog, Params.load())
        if #skipped > 0 then
            local names = {}
            for _, s in ipairs(skipped) do
                local e = s.entry or {}
                local label = e.filmName
                if label == nil or label == '' then label = e.film end
                if (label == nil or label == '') and e.photo then
                    local path = e.photo:getRawMetadata('path')
                    if path then label = LrPathUtils.leafName(path) end
                end
                names[#names + 1] = label and label ~= '' and label or '?'
            end
            LrDialogs.message(T('history.skipped.title'),
                T('history.skipped.msg', table.concat(names, '\n')), 'warning')
        end
        if #groups == 0 then return end
        local count = 0
        for _, group in ipairs(groups) do count = count + #group.items end
        local answer = LrDialogs.confirm(T('history.confirm.title'),
            T('history.confirm.msg', count), T('history.confirm.ok'), T('btn.cancel'))
        if answer ~= 'ok' then return end
        for _, group in ipairs(groups) do
            LrFunctionContext.callWithContext('spektrafilm recipe re-render', function(context)
                LrDialogs.attachErrorDialogToFunctionContext(context)
                run(context, group.items, group.settings, { skipPreflight = true })
            end)
        end
    end)
end

return RenderTask

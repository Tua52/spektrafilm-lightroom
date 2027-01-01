--[[ Python runtime management and bridge invocation.

All external commands are written to a script file (.cmd on Windows, .sh on
macOS) and executed with LrTasks.execute; this sidesteps the shell quoting
problems of passing paths with spaces or accents on the command line.
LrTasks.execute only returns an exit code, so commands communicate through
JSON files and log files.
]]

local LrFileUtils = import 'LrFileUtils'
local LrPathUtils = import 'LrPathUtils'
local LrPrefs = import 'LrPrefs'
local LrTasks = import 'LrTasks'
local LrDate = import 'LrDate'

local I18n = require 'I18n'
local JSON = require 'JSON'

local Runtime = {}

-- The pinned engine is the Apple-Silicon-capable fork: upstream has no GPU
-- backend yet, and this fork keeps the CPU path as its reference while adding
-- the optional MLX/Metal backend the bridge can enable.
Runtime.SPEKTRAFILM_COMMIT = '5d14af4e3b16b1fe282126943f03ac1d74d81c19'
-- Provenance only: Setup installs the bundled wheel in vendor/. The build tool
-- uses this URL when rebuilding that wheel from the pinned source.
Runtime.SPEKTRAFILM_URL = 'https://github.com/21Z121Z1/spektrafilm/archive/'
    .. Runtime.SPEKTRAFILM_COMMIT .. '.zip'
Runtime.PYTHON_VERSION = '3.13'
-- Bump when the managed environment must be rebuilt for reasons other than the
-- engine pin, the Python version or the selected source (those are part of
-- runtimeStamp below).
Runtime.RUNTIME_REV = 5
Runtime.CORE_LOCK_NAME = 'requirements-core.lock'
Runtime.GPU_LOCK_NAME = 'requirements-gpu.lock'
Runtime.CUDA_LOCK_NAME = 'requirements-cuda12.lock'
-- Prebuilt engine wheel bundled with the plug-in. Setup installs it locally;
-- the GitHub URL above is only provenance for the wheel build tool.
Runtime.ENGINE_WHEEL = 'spektrafilm-0.3.4-py3-none-any.whl'
-- Pinned uv downloaded and SHA256-verified by installUv. Offline bundles ship
-- this same binary (see tools/build_offline_bundle.py).
Runtime.UV_VERSION = '0.14.0'
Runtime.UV_SHA256 = {
    ['aarch64-apple-darwin'] = '9f29a3f22aff771cb5695eb5e3f77e359177e6d09ea0278b0aa3928ec6b63fb1',
    ['x86_64-apple-darwin'] = '07fdb9ee2c47f75a690aa112499a47795d16f4d4c6003e1fb039d129a7f75f45',
    ['x86_64-pc-windows-msvc'] = '4599e5fcab7f4eb1c1524c2ead0a95f825971b5d32015cdc22477193b4b7e27f',
}
Runtime.OFFLINE_FORMAT = 'spektrafilm-lr-offline-bundle'
Runtime.OFFLINE_FORMAT_VERSION = 1
-- Set by runArgv for every bridge call from the plug-in preference.
Runtime.GPU_ENV = 'SPEKTRAFILM_LR_GPU'

local isWin = WIN_ENV == true

function Runtime.isWindows() return isWin end

local function join(...)
    local p = select(1, ...)
    for i = 2, select('#', ...) do p = LrPathUtils.child(p, (select(i, ...))) end
    return p
end
Runtime.join = join

function Runtime.dataDir()
    local d = join(LrPathUtils.getStandardFilePath('appData'), 'spektrafilm-lr')
    LrFileUtils.createAllDirectories(d)
    return d
end

function Runtime.logDir()
    local d = join(Runtime.dataDir(), 'logs')
    LrFileUtils.createAllDirectories(d)
    return d
end

function Runtime.newWorkDir(tag)
    local name = string.format('%s-%s-%04d', tag or 'job',
        LrDate.timeToUserFormat(LrDate.currentTime(), '%Y%m%d-%H%M%S'), math.random(0, 9999))
    local d = join(LrPathUtils.getStandardFilePath('temp'), 'spektrafilm-lr', name)
    LrFileUtils.createAllDirectories(d)
    return d
end

function Runtime.bridgeScript()
    return join(_PLUGIN.path, 'bridge', 'sfbridge.py')
end

function Runtime.venvDir()
    return join(Runtime.dataDir(), 'venv')
end

function Runtime.venvPython(dir)
    dir = dir or Runtime.venvDir()
    if isWin then return join(dir, 'Scripts', 'python.exe') end
    return join(dir, 'bin', 'python')
end

-- The Python dependency set of the bridge. It is installed separately from the
-- engine, so the GUI/LUT stack of upstream spektrafilm is never downloaded.
function Runtime.coreLockPath()
    return join(_PLUGIN.path, Runtime.CORE_LOCK_NAME)
end

-- Optional GPU extras: MLX on Apple Silicon, CuPy/CUDA 12 on Windows + NVIDIA.
-- Kept separate from the CPU core lock so other platforms stay unchanged.
function Runtime.gpuLockPath()
    return join(_PLUGIN.path, Runtime.GPU_LOCK_NAME)
end

function Runtime.cudaLockPath()
    return join(_PLUGIN.path, Runtime.CUDA_LOCK_NAME)
end

function Runtime.bundledEngineWheel()
    return join(join(_PLUGIN.path, 'vendor'), Runtime.ENGINE_WHEEL)
end

local detectedArch
function Runtime.arch()
    if detectedArch then return detectedArch end
    if isWin then
        local value = (os.getenv('PROCESSOR_ARCHITEW6432') or os.getenv('PROCESSOR_ARCHITECTURE') or ''):upper()
        detectedArch = (value == 'ARM64') and 'arm64' or 'x64'
        return detectedArch
    end
    local log = join(Runtime.logDir(), 'arch-probe.log')
    Runtime.runArgv({ '/usr/bin/uname', '-m' }, log)
    local value = (Runtime.readFile(log) or ''):match('(%S+)') or ''
    detectedArch = (value == 'arm64' or value == 'aarch64') and 'arm64' or 'x64'
    return detectedArch
end

function Runtime.platformId()
    if isWin then return 'windows-x64' end
    return 'macos-' .. Runtime.arch()
end

function Runtime.uvTarget()
    if isWin then return 'x86_64-pc-windows-msvc' end
    return Runtime.arch() == 'arm64' and 'aarch64-apple-darwin' or 'x86_64-apple-darwin'
end

function Runtime.uvRelease()
    local target = Runtime.uvTarget()
    local expected = Runtime.UV_SHA256[target]
    if not expected then return nil end
    local asset = isWin and ('uv-' .. target .. '.zip') or ('uv-' .. target .. '.tar.gz')
    local dir = join(join(Runtime.dataDir(), 'uv'), Runtime.UV_VERSION)
    return {
        target = target,
        asset = asset,
        sha256 = expected,
        url = 'https://github.com/astral-sh/uv/releases/download/' .. Runtime.UV_VERSION .. '/' .. asset,
        dir = dir,
        exe = join(dir, isWin and 'uv.exe' or 'uv'),
    }
end

--[[ Offline bundle lookup. An explicit sfOfflineBundle preference wins;
     otherwise <plugin>/offline/<platform> or <runtime-data>/offline/<platform>
     is used when it contains a manifest with the expected format. ]]
function Runtime.offlineBundleDir()
    local prefs = LrPrefs.prefsForPlugin()
    local function manifestFor(dir)
        local data = Runtime.readJson(join(dir, 'manifest.json'))
        if type(data) == 'table' and data.format == Runtime.OFFLINE_FORMAT
                and data.format_version == Runtime.OFFLINE_FORMAT_VERSION then
            return data
        end
        return nil
    end
    if prefs.offlineBundle and prefs.offlineBundle ~= '' then
        local dir = prefs.offlineBundle
        local data = manifestFor(dir)
        if not data then
            return nil, nil, I18n.t('rt.offlineInvalid', tostring(dir))
        end
        return dir, data
    end
    local platformId = isWin and 'windows-x64' or 'macos-arm64'
    for _, base in ipairs({ join(_PLUGIN.path, 'offline'), join(Runtime.dataDir(), 'offline') }) do
        local dir = join(base, platformId)
        local data = manifestFor(dir)
        if data then return dir, data end
    end
    return nil
end

function Runtime.offlineUv(dir)
    return join(join(dir, 'uv'), isWin and 'uv.exe' or 'uv')
end

function Runtime.offlinePython(dir, manifest)
    local rel = manifest and manifest.python and manifest.python.executable
    if type(rel) == 'string' and rel ~= '' then return join(dir, rel) end
    return join(join(dir, 'python'), isWin and 'python.exe' or 'bin/python3')
end

--[[ Copy the bundle's standalone Python into the plug-in's data folder and
     return the copied interpreter. The venv then points at a stable location,
     so deleting or moving the offline bundle later does not break it. ]]
function Runtime.installOfflinePython(offline, manifest)
    local version = Runtime.PYTHON_VERSION
    if type(manifest) == 'table' and type(manifest.python) == 'table'
            and manifest.python.version then
        version = tostring(manifest.python.version)
    end
    local target = join(join(Runtime.dataDir(), 'python'), version)
    local exe = join(target, isWin and 'python.exe' or 'bin/python3')
    if LrFileUtils.exists(exe) == 'file' then return exe end
    local source = join(offline, 'python')
    if LrFileUtils.exists(source) ~= 'directory' then
        return nil, 'offline python folder missing: ' .. source
    end
    LrFileUtils.createAllDirectories(join(Runtime.dataDir(), 'python'))
    if LrFileUtils.exists(target) then LrFileUtils.delete(target) end
    local log = join(Runtime.logDir(), 'setup-python-copy.log')
    local code
    if isWin then
        code = Runtime.runArgv({ 'xcopy', source, target, '/E', '/I', '/Y', '/Q' }, log)
    else
        code = Runtime.runArgv({ '/bin/cp', '-R', source, target }, log)
    end
    if code ~= 0 or LrFileUtils.exists(exe) ~= 'file' then
        return nil, Runtime.tail(log)
    end
    return exe
end

-- Non-cryptographic rolling fingerprint used only to rebuild the managed
-- environment when the dependency lock changes.
local function contentDigest(text)
    local h = 0
    for i = 1, #text do h = (h * 31 + string.byte(text, i)) % 2147483647 end
    return string.format('%08x', h)
end

function Runtime.coreLockDigest()
    local text = Runtime.readFile(Runtime.coreLockPath())
    if not text or text == '' then return 'missing' end
    return contentDigest(text)
end

function Runtime.gpuLockDigest()
    local text = Runtime.readFile(Runtime.gpuLockPath())
    if not text or text == '' then return 'missing' end
    return contentDigest(text)
end

function Runtime.cudaLockDigest()
    local text = Runtime.readFile(Runtime.cudaLockPath())
    if not text or text == '' then return 'missing' end
    return contentDigest(text)
end

function Runtime.pythonPath()
    local prefs = LrPrefs.prefsForPlugin()
    if prefs.pythonPath and prefs.pythonPath ~= '' then return prefs.pythonPath end
    return Runtime.venvPython()
end

-- Files ---------------------------------------------------------------------

function Runtime.readFile(path)
    if not path or not LrFileUtils.exists(path) then return nil end
    local f = io.open(path, 'rb')
    if not f then return nil end
    local s = f:read('*a')
    f:close()
    return s
end

function Runtime.writeFile(path, text)
    local f = assert(io.open(path, 'wb'))
    f:write(text)
    f:close()
end

--[[ Writes text to a temporary sibling and moves it over path, so a crash or a full
     disk never leaves a truncated file in place. LrFileUtils.move refuses to overwrite,
     so an existing destination is first moved aside and restored if the swap fails. ]]
function Runtime.writeFileAtomic(path, text)
    local tmp = path .. '.tmp'
    local bak = path .. '.bak'
    local ok, err = pcall(Runtime.writeFile, tmp, text)
    if not ok then
        if LrFileUtils.exists(tmp) then LrFileUtils.delete(tmp) end
        return nil, tostring(err)
    end
    -- Recover from an interrupted earlier swap: the old file is in .bak and the
    -- destination is missing. Otherwise a leftover backup is stale.
    if LrFileUtils.exists(path) ~= 'file' and LrFileUtils.exists(bak) == 'file' then
        LrFileUtils.move(bak, path)
    elseif LrFileUtils.exists(bak) then
        LrFileUtils.delete(bak)
    end
    local hadOld = LrFileUtils.exists(path) == 'file'
    if hadOld then
        local moved, merr = LrFileUtils.move(path, bak)
        if not moved then
            LrFileUtils.delete(tmp)
            return nil, tostring(merr)
        end
    end
    local moved, merr = LrFileUtils.move(tmp, path)
    if not moved then
        if hadOld then LrFileUtils.move(bak, path) end
        LrFileUtils.delete(tmp)
        return nil, tostring(merr)
    end
    if hadOld then LrFileUtils.delete(bak) end
    return true
end

function Runtime.readJson(path)
    local s = Runtime.readFile(path)
    if not s or s == '' then return nil end
    local ok, v = pcall(JSON.decode, s)
    if ok then return v end
    return nil
end

function Runtime.writeJson(path, value)
    Runtime.writeFile(path, JSON.encode(value, true))
end

function Runtime.tail(path, maxChars)
    local s = Runtime.readFile(path) or ''
    maxChars = maxChars or 1500
    if #s > maxChars then s = '...' .. s:sub(-maxChars) end
    return s
end

-- Script execution -----------------------------------------------------------

local function q(s)
    if isWin then return '"' .. s .. '"' end
    return "'" .. s:gsub("'", "'\\''") .. "'"
end
Runtime.quote = q

-- Profile packs are read directly from the plug-in folder by the Python bridge.
-- Only the enabled pack ids are handed over, for every bridge invocation.
function Runtime.enabledProfilePacks()
    local prefs = LrPrefs.prefsForPlugin()
    -- Enabled by default; the Plug-in Manager stores false only when switched off.
    if prefs.bwProfilePack ~= false then return 'flx-bw' end
    return ''
end

-- GPU acceleration is on by default. The bridge falls back to the CPU when the
-- installed engine has no backend, MLX is missing, or no Metal device is usable.
function Runtime.gpuAccelerationEnabled()
    local prefs = LrPrefs.prefsForPlugin()
    return prefs.gpuAcceleration ~= false
end

-- argv: list of strings (first = executable). Returns exit code.
function Runtime.runArgv(argv, logPath, extraLines)
    local workDir = Runtime.newWorkDir('cmd')
    local parts = {}
    for i, a in ipairs(argv) do parts[i] = q(a) end
    local cmdline = table.concat(parts, ' ')
    local script
    if isWin then
        script = join(workDir, 'run.cmd')
        local lines = { '@echo off', 'chcp 65001 >nul', 'set PYTHONUTF8=1', 'set PYTHONIOENCODING=utf-8' }
        local packs = Runtime.enabledProfilePacks()
        if packs ~= '' then
            lines[#lines + 1] = 'set "SPEKTRAFILM_LR_PROFILE_PACKS=' .. packs .. '"'
        else
            lines[#lines + 1] = 'set "SPEKTRAFILM_LR_PROFILE_PACKS="'
        end
        lines[#lines + 1] = 'set "' .. Runtime.GPU_ENV .. '='
            .. (Runtime.gpuAccelerationEnabled() and '1' or '0') .. '"'
        for _, l in ipairs(extraLines or {}) do lines[#lines + 1] = l end
        lines[#lines + 1] = cmdline .. ' > ' .. q(logPath) .. ' 2>&1'
        lines[#lines + 1] = 'exit /b %ERRORLEVEL%'
        Runtime.writeFile(script, table.concat(lines, '\r\n') .. '\r\n')
        local code = LrTasks.execute('"' .. q(script) .. '"')
        LrFileUtils.delete(workDir)
        return code
    end
    script = join(workDir, 'run.sh')
    local lines = { '#!/bin/sh', 'export PYTHONUTF8=1', 'export PYTHONIOENCODING=utf-8',
        'export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"' }
    local packs = Runtime.enabledProfilePacks()
    if packs ~= '' then
        lines[#lines + 1] = 'export SPEKTRAFILM_LR_PROFILE_PACKS=' .. q(packs)
    else
        lines[#lines + 1] = 'unset SPEKTRAFILM_LR_PROFILE_PACKS'
    end
    lines[#lines + 1] = 'export ' .. Runtime.GPU_ENV .. '='
        .. (Runtime.gpuAccelerationEnabled() and '1' or '0')
    for _, l in ipairs(extraLines or {}) do lines[#lines + 1] = l end
    lines[#lines + 1] = cmdline .. ' > ' .. q(logPath) .. ' 2>&1'
    Runtime.writeFile(script, table.concat(lines, '\n') .. '\n')
    local code = LrTasks.execute('/bin/sh ' .. q(script))
    LrFileUtils.delete(workDir)
    -- On macOS LrTasks.execute returns the raw wait status.
    if code and code > 255 then code = math.floor(code / 256) end
    return code
end

-- Bridge -----------------------------------------------------------------------

function Runtime.bridgeArgv(args, python)
    local argv = { python or Runtime.pythonPath(), Runtime.bridgeScript() }
    for _, a in ipairs(args) do argv[#argv + 1] = a end
    return argv
end

-- Runs a quick bridge command that writes JSON via --out. Returns (data, errorText).
function Runtime.callBridge(args, python)
    local workDir = Runtime.newWorkDir('bridge')
    local out = join(workDir, 'out.json')
    local log = join(Runtime.logDir(), 'bridge-' .. args[1] .. '.log')
    local argv = {}
    for _, a in ipairs(args) do argv[#argv + 1] = a end
    argv[#argv + 1] = '--out'
    argv[#argv + 1] = out
    local code = Runtime.runArgv(Runtime.bridgeArgv(argv, python), log)
    local data = Runtime.readJson(out)
    LrFileUtils.delete(workDir)
    if data and data.ok ~= false and code == 0 then return data end
    local err = (data and data.error) or ('exit code ' .. tostring(code))
    return nil, err .. '\n\n' .. Runtime.tail(log)
end

--[[ Runs a long bridge command while polling a progress JSON file.
  args       : bridge arguments
  files      : { progress = path, cancel = path }
  progress   : LrProgressScope (optional)
  Returns exit code and log path. ]]
function Runtime.runBridgeWithProgress(args, files, progress, logName)
    local log = join(Runtime.logDir(), logName or 'bridge-run.log')
    local done, code = false, nil
    LrTasks.startAsyncTask(function()
        code = Runtime.runArgv(Runtime.bridgeArgv(args), log)
        done = true
    end, 'spektrafilm bridge')
    local cancelled = false
    while not done do
        LrTasks.sleep(0.5)
        if progress then
            local p = Runtime.readJson(files.progress)
            if p then
                if p.fraction then progress:setPortionComplete(p.fraction, 1) end
                if p.message then progress:setCaption(p.message) end
            end
            if not cancelled and progress:isCanceled() then
                cancelled = true
                Runtime.writeFile(files.cancel, 'cancel')
                progress:setCaption(I18n.t('rt.cancelling'))
            end
        end
    end
    return code, log, cancelled
end

-- Setup --------------------------------------------------------------------------

function Runtime.findUv()
    local prefs = LrPrefs.prefsForPlugin()
    if prefs.uvPath and prefs.uvPath ~= '' and LrFileUtils.exists(prefs.uvPath) then return prefs.uvPath end
    local home = LrPathUtils.getStandardFilePath('home')
    local exe = isWin and 'uv.exe' or 'uv'
    local candidates = {}
    local release = Runtime.uvRelease()
    if release then candidates[#candidates + 1] = release.exe end
    candidates[#candidates + 1] = join(Runtime.dataDir(), 'uv', exe)
    candidates[#candidates + 1] = join(home, '.local', 'bin', exe)
    candidates[#candidates + 1] = join(home, '.cargo', 'bin', exe)
    if not isWin then
        candidates[#candidates + 1] = '/opt/homebrew/bin/uv'
        candidates[#candidates + 1] = '/usr/local/bin/uv'
    end
    for _, c in ipairs(candidates) do
        if LrFileUtils.exists(c) then return c end
    end
    local log = join(Runtime.logDir(), 'uv-probe.log')
    if Runtime.runArgv({ 'uv', '--version' }, log) == 0 then return 'uv' end
    return nil
end

function Runtime.installUv(log)
    local release = Runtime.uvRelease()
    if not release then
        return nil, 'unsupported platform for the pinned uv download: ' .. Runtime.uvTarget()
    end
    LrFileUtils.createAllDirectories(release.dir)
    local workDir = Runtime.newWorkDir('uvinstall')
    local archive = join(workDir, release.asset)
    local extract = join(workDir, 'extract')
    LrFileUtils.createAllDirectories(extract)
    local function psQuote(s) return "'" .. tostring(s):gsub("'", "''") .. "'" end
    local code
    if isWin then
        local ps = join(workDir, 'install-uv.ps1')
        -- BOM: Windows PowerShell 5 reads BOM-less scripts in the ANSI code page.
        local script = table.concat({
            '$ErrorActionPreference = "Stop"',
            '$ProgressPreference = "SilentlyContinue"',
            'Invoke-WebRequest -UseBasicParsing -Uri ' .. psQuote(release.url)
                .. ' -OutFile ' .. psQuote(archive),
            '$hash = (Get-FileHash -Algorithm SHA256 -Path ' .. psQuote(archive) .. ').Hash.ToLower()',
            'if ($hash -ne ' .. psQuote(release.sha256) .. ') { throw "uv archive SHA256 mismatch" }',
            'Expand-Archive -Path ' .. psQuote(archive) .. ' -DestinationPath ' .. psQuote(extract) .. ' -Force',
            'Copy-Item -Path (Join-Path ' .. psQuote(extract) .. ' "uv.exe") -Destination '
                .. psQuote(release.exe) .. ' -Force',
        }, "\r\n") .. "\r\n"
        Runtime.writeFile(ps, '\239\187\191' .. script)
        code = Runtime.runArgv({ 'powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ps }, log)
    else
        local sh = join(workDir, 'install-uv.sh')
        local script = table.concat({
            '#!/bin/sh',
            'set -eu',
            'curl -LsSf ' .. q(release.url) .. ' -o ' .. q(archive),
            'echo ' .. q(release.sha256 .. '  ' .. archive) .. ' | shasum -a 256 -c -',
            'tar -xzf ' .. q(archive) .. ' -C ' .. q(extract),
            'cp ' .. q(join(extract, 'uv-' .. release.target .. '/uv')) .. ' ' .. q(release.exe),
            'chmod 755 ' .. q(release.exe),
        }, "\n") .. "\n"
        Runtime.writeFile(sh, script)
        code = Runtime.runArgv({ '/bin/sh', sh }, log)
    end
    LrFileUtils.delete(workDir)
    if code == 0 and LrFileUtils.exists(release.exe) then return release.exe end
    return nil, 'uv installation failed (exit ' .. tostring(code) .. ')\n\n' .. Runtime.tail(log)
end

function Runtime.spektrafilmSource()
    local prefs = LrPrefs.prefsForPlugin()
    if prefs.spektrafilmSource and prefs.spektrafilmSource ~= '' then return prefs.spektrafilmSource end
    return Runtime.bundledEngineWheel()
end

--[[ Identity of the managed runtime. When any component changes, Setup must rebuild
     the environment; deriving it means the engine pin, Python version or selected
     source cannot change without the installed environment following. ]]
function Runtime.runtimeStamp()
    return table.concat({
        Runtime.SPEKTRAFILM_COMMIT,
        Runtime.PYTHON_VERSION,
        tostring(Runtime.RUNTIME_REV),
        Runtime.spektrafilmSource(),
        Runtime.coreLockDigest(),
        Runtime.gpuLockDigest(),
        Runtime.cudaLockDigest(),
    }, '|')
end

-- Local folder of an editable ('-e <dir>') source, or nil.
function Runtime.localSourceDir(source)
    source = source or Runtime.spektrafilmSource()
    local dir = source:match('^%-e%s+(.+)$')
    if dir then dir = dir:gsub('^"(.*)"$', '%1') end
    return dir
end

-- A spektrafilm checkout must contain pyproject.toml and the package (src/ or flat layout).
function Runtime.validateSourceDir(dir)
    if not dir or LrFileUtils.exists(dir) ~= 'directory' then
        return false, I18n.t('src.notFound', tostring(dir))
    end
    local hasProject = LrFileUtils.exists(join(dir, 'pyproject.toml')) == 'file'
    local hasPackage = LrFileUtils.exists(join(join(join(dir, 'src'), 'spektrafilm'), '__init__.py')) == 'file'
        or LrFileUtils.exists(join(join(dir, 'spektrafilm'), '__init__.py')) == 'file'
    if not (hasProject and hasPackage) then return false, I18n.t('src.invalid', dir) end
    return true
end

-- Creates/updates the managed venv. progress is optional. Returns ok, message.
function Runtime.setup(progress)
    local function step(text, frac)
        if progress then
            progress:setCaption(text)
            progress:setPortionComplete(frac, 1)
        end
    end
    local log = join(Runtime.logDir(), 'setup.log')
    step(I18n.t('rt.findUv'), 0.02)
    local prefs = LrPrefs.prefsForPlugin()
    -- The core lock belongs to the pinned engine. A user-selected local or pip
    -- source keeps the old behaviour: its own declared dependencies are installed.
    local pinned = not (prefs.spektrafilmSource and prefs.spektrafilmSource ~= '')
    local lock = Runtime.coreLockPath()
    if pinned and LrFileUtils.exists(lock) ~= 'file' then
        return false, I18n.t('rt.coreLockMissing')
    end
    if pinned and LrFileUtils.exists(Runtime.bundledEngineWheel()) ~= 'file' then
        return false, I18n.t('rt.engineWheelMissing')
    end
    local offline, offlineManifest, offlineErr = nil, nil, nil
    if pinned then
        offline, offlineManifest, offlineErr = Runtime.offlineBundleDir()
        if offlineErr then return false, offlineErr end
        if offline then
            local engine = offlineManifest and offlineManifest.engine
            if type(engine) == 'table' and engine.commit and engine.commit ~= Runtime.SPEKTRAFILM_COMMIT then
                return false, I18n.t('rt.offlineMismatch',
                    tostring(engine.commit), tostring(Runtime.SPEKTRAFILM_COMMIT))
            end
            step(I18n.t('rt.offline'), 0.05)
        end
    end
    local uv, err
    if offline then
        uv = Runtime.offlineUv(offline)
        if LrFileUtils.exists(uv) ~= 'file' then
            return false, I18n.t('rt.offlineInvalid', tostring(offline))
        end
    else
        uv, err = Runtime.findUv()
        if not uv then
            step(I18n.t('rt.installUv'), 0.05)
            uv, err = Runtime.installUv(log)
            if not uv then return false, err end
        end
    end
    prefs.uvPath = uv

    step(I18n.t('rt.venv', Runtime.PYTHON_VERSION), 0.15)
    if not offline then
        -- Always use the newest uv-managed patch release instead of an older system/previous interpreter.
        -- (The pinned spektrafilm requires Python ~=3.13.)
        local pyLog = join(Runtime.logDir(), 'setup-python.log')
        if Runtime.runArgv({ uv, 'python', 'install', '--upgrade', Runtime.PYTHON_VERSION }, pyLog) ~= 0 then
            Runtime.runArgv({ uv, 'python', 'install', Runtime.PYTHON_VERSION }, pyLog) -- older uv without --upgrade
        end
    end

    -- Build the new environment next to the current one. The working environment is
    -- only replaced after the new one passed the self-test, so a failed download or
    -- install leaves the user with a usable runtime.
    local target = Runtime.venvDir()
    local staging = target .. '.new'
    local backup = target .. '.old'
    local function removeDir(path)
        if LrFileUtils.exists(path) then LrFileUtils.delete(path) end
    end
    removeDir(staging)
    removeDir(backup)

    local venvLog = join(Runtime.logDir(), 'setup-venv.log')
    local code
    if offline then
        local python, perr = Runtime.installOfflinePython(offline, offlineManifest)
        if not python then
            removeDir(staging)
            return false, I18n.t('rt.offlineInvalid', tostring(offline) .. '\n' .. tostring(perr))
        end
        code = Runtime.runArgv({ uv, '--offline', 'venv', '--python', python, staging }, venvLog)
    else
        code = Runtime.runArgv({ uv, 'venv', '--managed-python', '--python', Runtime.PYTHON_VERSION,
            staging }, venvLog)
        if code ~= 0 then
            code = Runtime.runArgv({ uv, 'venv', '--allow-existing', '--python', Runtime.PYTHON_VERSION,
                staging }, venvLog)
        end
    end
    if code ~= 0 then
        removeDir(staging)
        return false, 'uv venv failed\n\n' .. Runtime.tail(venvLog)
    end

    step(I18n.t('rt.install'), 0.35)
    -- For the pinned engine, install it without its declared dependencies and
    -- then install the locked core set explicitly. Upstream declares the GUI/LUT
    -- stack as regular dependencies even though the bridge never imports them.
    local pipLog = join(Runtime.logDir(), 'setup-pip.log')
    local pipArgs = { uv, 'pip', 'install', '--python', Runtime.venvPython(staging), '--upgrade' }
    if offline then pipArgs[#pipArgs + 1] = '--offline' end
    if pinned then pipArgs[#pipArgs + 1] = '--no-deps' end
    local source = Runtime.spektrafilmSource()
    local editable = Runtime.localSourceDir(source)
    if editable then
        local valid, verr = Runtime.validateSourceDir(editable)
        if not valid then
            removeDir(staging)
            return false, verr
        end
        pipArgs[#pipArgs + 1] = '-e'
        pipArgs[#pipArgs + 1] = editable
    else
        pipArgs[#pipArgs + 1] = source
    end
    code = Runtime.runArgv(pipArgs, pipLog)
    if code ~= 0 then
        removeDir(staging)
        return false, I18n.t('rt.installFailed', Runtime.tail(pipLog))
    end

    if pinned then
        local depsLog = join(Runtime.logDir(), 'setup-deps.log')
        local depsArgs = { uv, 'pip', 'install', '--python', Runtime.venvPython(staging),
            '--no-deps', '--require-hashes' }
        if offline then
            depsArgs[#depsArgs + 1] = '--offline'
            depsArgs[#depsArgs + 1] = '--no-index'
            depsArgs[#depsArgs + 1] = '--find-links'
            depsArgs[#depsArgs + 1] = join(offline, 'wheels')
        end
        depsArgs[#depsArgs + 1] = '-r'
        depsArgs[#depsArgs + 1] = lock
        code = Runtime.runArgv(depsArgs, depsLog)
        if code ~= 0 then
            removeDir(staging)
            return false, I18n.t('rt.installFailed', Runtime.tail(depsLog))
        end
    end

    -- Optional GPU extra (MLX or CUDA/CuPy, chosen by the doctor's gpu_extra).
    -- A failed optional install must not break the CPU runtime: the bridge then
    -- simply stays on the CPU path.
    local gpuWarning = nil
    step(I18n.t('rt.gpu'), 0.65)
    local probe = Runtime.callBridge({ 'doctor' }, Runtime.venvPython(staging))
    if probe and probe.gpu_supported then
        local extra = probe.gpu_extra or 'mlx'
        local gpuLock = extra == 'cuda12' and Runtime.cudaLockPath() or Runtime.gpuLockPath()
        if LrFileUtils.exists(gpuLock) == 'file' then
            local gpuLog = join(Runtime.logDir(), 'setup-gpu-' .. tostring(extra) .. '.log')
            local gpuArgs = { uv, 'pip', 'install', '--python', Runtime.venvPython(staging),
                '--no-deps', '--require-hashes' }
            if offline then
                gpuArgs[#gpuArgs + 1] = '--offline'
                gpuArgs[#gpuArgs + 1] = '--no-index'
                gpuArgs[#gpuArgs + 1] = '--find-links'
                gpuArgs[#gpuArgs + 1] = join(offline, 'wheels')
            end
            gpuArgs[#gpuArgs + 1] = '-r'
            gpuArgs[#gpuArgs + 1] = gpuLock
            code = Runtime.runArgv(gpuArgs, gpuLog)
            if code ~= 0 then
                gpuWarning = I18n.t('rt.gpuInstallFailed', Runtime.tail(gpuLog))
            end
        else
            gpuWarning = I18n.t('rt.gpuLockMissing')
        end
    end

    step(I18n.t('rt.warmup'), 0.75)
    local data, derr = Runtime.callBridge({ 'doctor', '--full' }, Runtime.venvPython(staging))
    if not data then
        removeDir(staging)
        return false, I18n.t('rt.selftestFailed', tostring(derr))
    end

    -- Swap. Keep the old environment until the new one is in place.
    local hadTarget = LrFileUtils.exists(target) ~= false
    if hadTarget then
        local moved, merr = LrFileUtils.move(target, backup)
        if not moved then
            removeDir(staging)
            return false, 'could not move the old environment:\n\n' .. tostring(merr)
        end
    end
    local moved, merr = LrFileUtils.move(staging, target)
    if not moved then
        if hadTarget then LrFileUtils.move(backup, target) end
        removeDir(staging)
        return false, 'could not install the new environment:\n\n' .. tostring(merr)
    end
    if hadTarget then LrFileUtils.delete(backup) end

    prefs.pythonPath = nil
    prefs.runtimeRev = Runtime.RUNTIME_REV
    prefs.runtimeStamp = Runtime.runtimeStamp()
    Runtime.clearProfileCache()
    step(I18n.t('rt.ready'), 1)
    local msg = I18n.t('rt.readyMsg', tostring(data.spektrafilm), tostring(data.python))
    -- The doctor ran in the staging environment, before the swap. Report the
    -- final path so the message does not point at the removed venv.new folder.
    local loadedFrom = data.spektrafilm_path
    if loadedFrom and loadedFrom:sub(1, #staging) == staging then
        loadedFrom = target .. loadedFrom:sub(#staging + 1)
    end
    if loadedFrom then msg = msg .. '\n' .. I18n.t('src.loadedFrom', loadedFrom) end
    if gpuWarning then msg = msg .. '\n' .. gpuWarning end
    return true, msg
end

function Runtime.isReady()
    return LrFileUtils.exists(Runtime.pythonPath()) == 'file' and not Runtime.needsUpdate()
end

-- True if the managed environment was built for a different engine pin, source, Python
-- version, runtime revision or dependency lock.
function Runtime.needsUpdate()
    local prefs = LrPrefs.prefsForPlugin()
    if prefs.pythonPath and prefs.pythonPath ~= '' then return false end
    if LrFileUtils.exists(Runtime.venvPython()) ~= 'file' then return false end
    if not prefs.runtimeStamp then
        -- Environments created before runtimeStamp existed: the old RUNTIME_REV was
        -- the compatibility contract. Adopt them when it matches so the first update
        -- after this does not force a needless rebuild.
        if prefs.runtimeRev == Runtime.RUNTIME_REV then
            prefs.runtimeStamp = Runtime.runtimeStamp()
            return false
        end
        return true
    end
    return prefs.runtimeStamp ~= Runtime.runtimeStamp()
end

-- Cached profile list ----------------------------------------------------------

local profileCache
function Runtime.clearProfileCache()
    profileCache = nil
end

function Runtime.profiles()
    if profileCache then return profileCache end
    local data, err = Runtime.callBridge({ 'list-profiles' })
    if not data then return nil, err end
    profileCache = data
    return data
end

return Runtime

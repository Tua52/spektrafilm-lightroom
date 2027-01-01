--[[ UI strings in English and Hungarian.

Lightroom Classic has no Hungarian UI, so LOC/TranslatedStrings cannot be used;
the language is a plugin preference (`uiLanguage`, default English).
I18n.t(key, ...) formats with string.format only when arguments are given,
so a literal '%' needs '%%' only in strings that take arguments.
]]

local LrPrefs = import 'LrPrefs'

local I18n = {}

I18n.LANGUAGES = {
    { title = 'English', value = 'en' },
    { title = 'Magyar', value = 'hu' },
}

local S = {}
S.en = {
    -- common
    ['btn.help'] = 'Help',
    ['btn.reset'] = 'Reset',
    ['btn.cancel'] = 'Cancel',
    ['lang.label'] = 'Language:',
    ['lang.tip'] = 'Interface language of the plugin dialogs and messages.',
    ['lang.changed'] = 'Language changed. It applies the next time a dialog opens.',
    ['err.profiles'] = 'Could not load the film profiles. Run "Set up / repair film engine..." first.\n\n%s',
    ['help.tip'] = 'Open the user guide in your web browser.',
    ['help.settings.tip'] = 'Open the Plug-in Manager settings guide in your web browser.',

    -- presets
    ['preset.label'] = 'Preset:',
    ['preset.none'] = '(no presets yet)',
    ['preset.choose'] = 'Choose a preset...',
    ['preset.tip'] = 'Your saved settings. Choosing one applies it.',
    ['preset.more'] = 'More...',
    ['preset.more.tip'] = 'Rename, duplicate, delete, import or export presets.',
    ['preset.rename'] = 'Rename...',
    ['preset.rename.title'] = 'Rename preset',
    ['preset.rename.prompt'] = 'New name:',
    ['preset.rename.verb'] = 'Rename',
    ['preset.rename.exists'] = 'A preset named "%s" already exists. Replace it?',
    ['preset.rename.overwrite'] = 'Replace',
    ['preset.renamed'] = 'Preset renamed: %s',
    ['preset.duplicate'] = 'Duplicate...',
    ['preset.duplicate.title'] = 'Duplicate preset',
    ['preset.duplicate.prompt'] = 'Name of the copy:',
    ['preset.duplicate.verb'] = 'Duplicate',
    ['preset.duplicate.copy'] = '%s copy',
    ['preset.duplicated'] = 'Preset duplicated: %s',
    ['preset.delete'] = 'Delete...',
    ['preset.delete.confirmTitle'] = 'Delete preset',
    ['preset.delete.confirm'] = 'Delete the preset "%s"?',
    ['preset.delete.verb'] = 'Delete',
    ['preset.deleted'] = 'Preset deleted: %s',
    ['preset.name.ph'] = 'new preset name',
    ['preset.save'] = 'Save...',
    ['preset.save.title'] = 'Save preset',
    ['preset.save.prompt'] = 'Preset name:',
    ['preset.save.confirm'] = 'Save preset',
    ['preset.save.tip'] = 'Store the current settings of every tab under a preset name.',
    ['preset.saved'] = 'Preset saved: %s',
    ['preset.nameRequired'] = 'Type a preset name first.',

    -- general tab
    ['tab.general'] = 'General',
    ['tab.exposure'] = 'Exposure & Print',
    ['tab.grain'] = 'Grain',
    ['tab.halation'] = 'Halation & Glare',
    ['tab.optics'] = 'Optics & Chemistry',
    ['tab.advanced'] = 'Advanced',
    ['tag.slide'] = '[slide]',
    ['tag.printfilm'] = '[print film]',
    ['tag.bw'] = '[B&W]',
    ['g.film'] = 'Film stock:',
    ['g.film.tip'] = 'The film that is simulated. Colour negatives are printed on the paper below; '
        .. 'slide films ([slide]) are scanned directly, the paper is ignored.',
    ['g.print'] = 'Print paper:',
    ['g.print.auto'] = "Auto (film's recommended paper)",
    ['g.print.tip'] = 'Photographic paper (or cinema print film) the negative is enlarged onto. '
        .. 'It strongly affects contrast and colour. Choosing a film selects its recommended paper; '
        .. 'you can override it. Auto resolves the recommended pairing again.',
    ['g.ae'] = 'Auto exposure:',
    ['g.ae.auto'] = 'Automatic (on for RAW input, off for Lightroom render)',
    ['g.ae.on'] = 'On',
    ['g.ae.off'] = 'Off',
    ['g.ae.tip'] = 'Lets the virtual camera meter the scene. Off keeps the exposure you set in Lightroom; '
        .. 'On is useful for RAW input, which has no Lightroom exposure.',
    ['g.input'] = 'Input:',
    ['g.input.tiff'] = 'Lightroom render (keeps your Develop edits)',
    ['g.input.tiff.tip'] = 'Lightroom exports a 16-bit ProPhoto TIFF with all your Develop edits (crop, exposure, '
        .. 'local adjustments, retouching) and spektrafilm continues from it. Works for every file type.',
    ['g.input.raw'] = 'Original RAW (scene-linear, ignores Develop edits)',
    ['g.input.raw.tip'] = 'spektrafilm decodes the original RAW file itself: physically the cleanest input, but '
        .. 'Develop edits and crop are NOT applied. Non-RAW photos still use the Lightroom render.',
    ['g.transform'] = 'LR render is:',
    ['g.transform.adobe'] = 'Adobe tone-mapped: undo Adobe curve (default)',
    ['g.transform.linear'] = 'Flat/linear profile: only remove gamma',
    ['g.transform.none'] = 'Pass through unchanged',
    ['g.transform.tip'] = 'How to turn the Lightroom render back into scene light. Keep the default unless you '
        .. 'edited with a flat/linear profile in Develop.',
    ['g.wb'] = 'RAW white balance:',
    ['g.wb.asShot'] = 'As shot',
    ['g.wb.daylight'] = 'Daylight',
    ['g.wb.tungsten'] = 'Tungsten',
    ['g.wb.tip'] = 'White balance used when decoding the original RAW (RAW input only).',
    ['g.lens'] = 'Lens correction',
    ['g.lens.tip'] = 'Automatic lens profile correction while decoding the RAW (RAW input only).',
    ['g.space'] = 'Output color space:',
    ['g.space.prophoto'] = 'ProPhoto RGB (recommended)',
    ['g.space.tip'] = 'Colour space of the new TIFF. ProPhoto keeps every colour for further editing in Lightroom.',
    ['g.size'] = 'Output size:',
    ['g.size.100'] = 'Full resolution',
    ['g.size.75'] = '75 %',
    ['g.size.50'] = '50 % (fast preview)',
    ['g.size.25'] = '25 % (very fast)',
    ['g.size.tip'] = 'Smaller sizes render much faster: ideal for trying out films and settings.',
    ['g.renderProfile'] = 'Render profile:',
    ['g.renderProfile.quality'] = 'Quality (full resolution, even if slower)',
    ['g.renderProfile.balanced'] = 'Balanced (full resolution, or at least 50 % of requested size)',
    ['g.renderProfile.speed'] = 'Speed (largest size that fits memory, down to 10 %)',
    ['g.renderProfile.tip'] = 'Only affects very large-radius effects such as a camera diffusion filter. Quality never reduces resolution for speed. Balanced allows a whole-image fallback only if at least 50 % of the requested size remains. Speed uses the largest size that fits in memory (down to 10 %); if that is not possible it still tiles at full resolution. The chosen film, paper and effects are always kept; only resolution may be reduced. The render summary reports any downscale.',
    ['g.stack'] = 'Stack the result above the original',
    ['g.stack.tip'] = 'Put the new TIFF into a stack with the original photo so they stay together.',

    -- advanced tab
    ['adv.text'] = 'Any spektrafilm parameter as "path = value" (one per line or separated by ";").\n'
        .. 'Values are JSON: 0.5, true, [1, 2], "text". These win over the other tabs.\n'
        .. 'Engine example: film_render.halation.halation_strength = [0.08, 0.02, 0.0]\n'
        .. 'Bridge override: bridge.render_profile = quality | balanced | speed',
    ['adv.tip'] = 'Expert overrides. Lines starting with # are comments. See the expert guide for the engine list and bridge options.',
    ['adv.list'] = 'Render profile is on the Output tab. Engine list: python sfbridge.py list-params. Bridge override: bridge.render_profile = quality | balanced | speed.',

    -- render dialog / task
    ['render.header'] = '%d photo(s) selected, %d of them RAW/DNG.',
    ['render.title'] = 'spektrafilm - Film simulation',
    ['render.titleRe'] = 'spektrafilm - Re-render',
    ['render.verb'] = 'Render',
    ['setup.ask.title'] = 'spektrafilm is not set up yet',
    ['setup.ask.msg'] = 'The plugin needs its own Python environment with spektrafilm (about 200 MB download, set up once).\n'
        .. 'Set it up now? This can take several minutes.',
    ['setup.ask.ok'] = 'Set up',
    ['pv.loading'] = 'Preview: loading the photo...',
    ['pv.noPhoto'] = 'Preview: select a photo in the Library to see a preview.',
    ['pv.starting'] = 'Preview: starting the engine (the first time can take up to a minute)...',
    ['pv.rendering'] = 'Preview: rendering...',
    ['pv.preparing'] = 'Preview: loading a higher-resolution source image...',
    ['pv.done'] = 'Preview updated (%.1f s). Small size: grain looks finer than at 100%%.',
    ['pv.doneDetailed'] = 'Preview updated (%.1f s). Detailed quality: check grain and sharpness at 1:1.',
    ['pv.error'] = 'Preview failed: %s',
    ['pv.failed'] = 'The preview engine stopped. See preview.log in the log folder.',
    ['pv.outdated'] = 'Settings changed - click Update preview.',
    ['pv.live'] = 'Live preview',
    ['pv.live.tip'] = 'Update the preview automatically when a setting changes.',
    ['pv.original'] = 'Show original',
    ['pv.original.tip'] = 'Show the photo as Lightroom renders it, without spektrafilm.',
    ['pv.update'] = 'Update preview',
    ['pv.update.tip'] = 'Render the preview now with the current settings.',
    ['pv.profileNote'] = 'Approximate preview of the profile (colour and tone only, no grain or halation), applied to the current Lightroom rendering.',
    ['setup.update.title'] = 'spektrafilm runtime update',
    ['setup.update.msg'] = 'This plugin version needs a refreshed Python environment (different engine pin, engine source, Python or packages).\nIt is rebuilt from the download cache, usually in a few minutes.',
    ['r.importFailed'] = 'Adding the rendered files to the catalog failed: %s\nThe TIFF files are next to the originals; you can import them manually.',
    ['setup.progress'] = 'spektrafilm setup',
    ['setup.starting'] = 'Starting setup...',
    ['setup.failed'] = 'spektrafilm setup failed',
    ['setup.ready.title'] = 'spektrafilm is ready',
    ['setup.ready.msg'] = 'spektrafilm %s, Python %s\n%s\n\n%d film/paper profiles available.',
    ['setup.reinstall'] = 'Reinstall / update',
    ['setup.broken'] = 'The Python environment exists but does not work:\n\n%s\n\nIt will be repaired now.',
    ['r.video'] = '%s: video',
    ['r.lrRender'] = 'Rendering %d photo(s) in Lightroom...',
    ['r.nothing'] = 'Nothing to render.\n\n%s',
    ['r.simulating'] = 'Simulating film on %d photo(s)... (first run compiles kernels)',
    ['r.failed'] = 'spektrafilm render failed',
    ['r.exitCode'] = 'Exit code %s\n\n%s',
    ['r.killed'] = 'The Python process was stopped by the operating system (exit code %s), most likely '
        .. 'because it ran out of memory.\n\nTry a smaller Size (50%% or 25%%), render fewer photos at once, '
        .. 'or close other applications.\n\n%s',
    ['r.downscaled'] = '%s: rendered at %d%% size instead of %d%% to fit into the free memory (%.1f GB).',
    ['r.importing'] = 'Adding results to the catalog...',
    ['r.undo'] = 'spektrafilm: add rendered photos',
    ['r.addFailed'] = '%s: could not add to catalog (%s)',
    ['r.done'] = '%d photo(s) rendered and added to the catalog.',
    ['r.cancelled'] = 'Cancelled by user.',
    ['r.problems'] = '%s\n\nProblems:\n%s\n\nLog: %s',
    ['r.selectFirst'] = 'Select one or more photos first.',
    ['r.selectRendered'] = 'Select one or more photos created by spektrafilm (their originals must still be in the '
        .. 'catalog).',

    -- profile dialog / task
    ['prof.title'] = 'spektrafilm - Build creative profile',
    ['prof.verb'] = 'Build profile',
    ['prof.intro'] = 'Bakes the colour and tone of a film + paper combination into an Adobe creative profile\n'
        .. 'for live preview in Develop (Profile browser). Grain, halation, glare and other spatial effects\n'
        .. 'cannot be part of a profile: use "Render film simulation" for those.',
    ['prof.all'] = 'Build one profile for every film stock (uses the settings below)',
    ['prof.all.tip'] = 'Creates one profile for every available film in one go (roughly 15 seconds each).',
    ['prof.name'] = 'Profile name:',
    ['prof.name.auto'] = 'automatic',
    ['prof.name.tip'] = 'Name shown in the Profile Browser. Empty = film / paper name. An existing profile with '
        .. 'the same name is replaced.',
    ['prof.group'] = 'Profile group:',
    ['prof.group.tip'] = 'Group (folder) in the Profile Browser where the profiles appear.',
    ['prof.midgray'] = 'Match mid-gray to Adobe Standard (recommended)',
    ['prof.midgray.tip'] = 'Keeps the overall brightness similar to Adobe Standard, so switching profiles does not '
        .. 'make the photo much darker or brighter.',
    ['prof.look'] = 'Look parameters (per-pixel only)',
    ['prof.identity'] = 'Diagnostic: identity profile (should look exactly like Adobe Standard)',
    ['prof.identity.tip'] = 'Test only: builds a profile that changes nothing. If it does not look identical to '
        .. 'Adobe Standard, the profile installation is broken.',
    ['prof.custom'] = '(custom)',
    ['prof.progress'] = 'spektrafilm: building profiles',
    ['prof.failed'] = 'spektrafilm profile build failed',
    ['prof.done'] = '%d creative profile(s) installed%s.\n\nRestart Lightroom Classic, then open a RAW photo in '
        .. 'Develop > Profile Browser and look for the group "%s". Use the Amount slider to blend. '
        .. 'Profiles have no grain/halation: render for those.',
    ['prof.doneFolder'] = ' to\n%s',
    ['prof.failedList'] = '%s\n\nFailed:\n%s',

    -- runtime
    ['rt.cancelling'] = 'Cancelling after the current photo...',
    ['rt.findUv'] = 'Looking for uv...',
    ['rt.installUv'] = 'Installing uv (Python package manager)...',
    ['rt.venv'] = 'Creating Python %s environment (downloads Python if needed)...',
    ['rt.install'] = 'Installing spektrafilm and its core dependencies (a few minutes on first run)...',
    ['rt.installFailed'] = 'Installing spektrafilm failed\n\n%s',
    ['rt.coreLockMissing'] = 'The plugin is missing requirements-core.lock. Reinstall the plugin.',
    ['rt.engineWheelMissing'] = 'The plugin is missing its bundled engine wheel (vendor/spektrafilm-*.whl). Reinstall the plugin.',
    ['rt.offline'] = 'Installing from the offline bundle (no network)...',
    ['rt.offlineInvalid'] = 'The offline bundle folder is invalid or incomplete:\n%s',
    ['rt.offlineMismatch'] = 'The offline bundle was built for engine commit %s, but this plugin needs %s. Rebuild or choose the matching offline bundle.',
    ['rt.gpu'] = 'Installing the optional GPU acceleration (MLX / CUDA)...',
    ['rt.gpuLockMissing'] = 'GPU acceleration was skipped: the required GPU lock file is missing. The CPU path stays active.',
    ['rt.gpuInstallFailed'] = 'The optional GPU acceleration could not be installed; rendering stays on the CPU.\n\n%s',
    ['rt.warmup'] = 'Warming up (compiling numerical kernels, about a minute)...',
    ['rt.selftestFailed'] = 'Environment installed, but the self test failed:\n%s',
    ['rt.ready'] = 'Ready',
    ['rt.readyMsg'] = 'spektrafilm %s ready (Python %s).',

    -- plug-in manager
    ['pm.tagline'] = 'Film simulation for Adobe Lightroom Classic',
    ['pm.header.synopsis'] = 'Version %s',
    ['pm.section.packs'] = 'Profile Packs',
    ['pm.section.engine'] = 'Spektrafilm Engine',
    ['pm.section.gpu'] = 'GPU Acceleration',
    ['pm.gpu.synopsis'] = 'Apple MLX · NVIDIA CUDA',
    ['pm.gpu.enable'] = 'Use the GPU when available (Apple MLX / NVIDIA CUDA)',
    ['pm.gpu.enable.tip'] = 'Renders previews, photos and profiles on the GPU: MLX on Apple Silicon, '
        .. 'CuPy/CUDA 12 on Windows with an NVIDIA GPU. '
        .. 'The CPU path is used automatically when the backend is unavailable or this is off. '
        .. 'GPU rendering uses float32 precision.',
    ['pm.gpu.detail'] = 'GPU rendering is much faster but uses float32: grain and glare follow a different '
        .. 'random pattern, and very bright noise can differ slightly from the CPU reference. The CUDA/CuPy '
        .. 'path is less validated than MLX; if no usable GPU is found, the CPU path stays active. To force '
        .. 'one render to the CPU, put settings.compute_backend = cpu in its Advanced field.',
    ['pm.gpu.ready'] = 'Status: %s GPU available',
    ['pm.gpu.missing'] = 'Status: the GPU backend is not installed. Run "Repair film engine" to install the package for this machine.',
    ['pm.gpu.unsupported'] = 'Status: no GPU backend for this engine or platform; rendering uses the CPU.',
    ['pm.gpu.off'] = 'Status: off; rendering uses the CPU.',
    ['pm.section.advanced'] = 'Advanced Configuration',
    ['pm.section.info'] = 'Plugin Information',
    ['pm.ready'] = 'Python runtime installed',
    ['pm.missing'] = 'Python runtime not installed',
    ['pm.about'] = 'Powered by spektrafilm (Andrea Volpato) · GPLv3',
    ['pm.folder'] = 'Runtime folder: %s',
    ['pm.openRuntime'] = 'Open runtime folder',
    ['pm.openLogs'] = 'Open logs',
    ['pm.setup.install'] = 'Setup film engine',
    ['pm.setup.repair'] = 'Repair film engine',
    ['pm.setup'] = 'Set up / repair film engine',
    ['pm.setupMsg'] = 'Use Library > Plug-in Extras > spektrafilm: Set up / repair film engine...',
    ['pm.welcome'] = 'Show welcome window',
    ['pm.welcome.tip'] = 'Open the welcome window now. This does not change the automatic-show setting.',
    ['pm.welcome.heading'] = 'Welcome window',
    ['pm.welcome.mode'] = 'Show automatically:',
    ['pm.welcome.mode.on'] = 'On (first run and after updates)',
    ['pm.welcome.mode.always'] = 'Always on',
    ['pm.welcome.mode.off'] = 'Off',
    ['pm.welcome.mode.tip'] = 'On shows the welcome window once on first use and again after a major update. '
        .. 'Always on shows it at the start of every spektrafilm workflow. Off disables automatic opening. '
        .. 'The button below still opens the window manually.',
    ['pm.welcome.mode.detail'] = 'The button below always opens the window manually without changing this setting.',
    ['pm.setup.install.tip'] = 'Install the managed Python film engine (may take several minutes on first run).',
    ['pm.setup.repair.tip'] = 'Reinstall or rebuild the managed Python film engine (may take several minutes). Clears a custom Python executable.',
    ['pm.openRuntime.tip'] = 'Show the managed venv, uv, and logs folder in Finder/Explorer.',
    ['pm.openLogs.tip'] = 'Show setup, bridge, render, and profile logs.',
    ['pm.packs.heading'] = 'Profile packs',
    ['pm.packs.count'] = '18 profiles',
    ['pm.packs.bw'] = 'Black & white films – FLX Film Lab',
    ['pm.packs.enable'] = 'Enable this profile pack',
    ['pm.packs.summary'] = '18 film profiles · 3 printing papers · CC BY-SA 4.0',
    ['pm.packs.enabled'] = 'Enabled',
    ['pm.packs.disabled'] = 'Off',
    ['pm.packs.bw.tip'] = 'Adds 18 black-and-white film profiles and their three silver printing media to the '
        .. 'film and paper lists. On by default. Profiles by Felix Jablonka (FLX Film Lab), CC BY-SA 4.0. '
        .. 'Takes effect the next time a dialog opens; no runtime reinstall is needed.',
    ['pm.packs.bw.detail'] = 'Bundled with the plug-in. Changes apply the next time you open a render or '
        .. 'profile dialog.',
    ['pm.expert'] = 'Optional overrides for custom Python environments and development. Leave these empty '
        .. 'to use the managed environment.',
    ['pm.python'] = 'Python executable:',
    ['pm.python.ph'] = 'managed venv',
    ['pm.python.tip'] = 'Custom Python interpreter. Leave empty to use the managed venv; Setup clears this override.',
    ['pm.uv'] = 'uv executable:',
    ['pm.uv.ph'] = 'auto-detect / auto-install',
    ['pm.uv.tip'] = 'uv used by Setup to manage Python and packages. Leave empty to auto-detect/install.',
    ['pm.source'] = 'spektrafilm source:',
    ['pm.source.ph'] = 'bundled engine wheel (empty); e.g. -e C:/git/spektrafilm',
    ['pm.source.tip'] = 'Installation source used by Setup: empty = bundled, tested engine wheel; use Browse for a local checkout.',
    ['pm.offline'] = 'Offline bundle folder:',
    ['pm.offline.ph'] = 'auto-detect (optional); e.g. D:/spektrafilm-offline',
    ['pm.offline.tip'] = 'A folder built by tools/build_offline_bundle.py (contains manifest.json, wheels/, python/, uv/). When set, Setup installs the engine, dependencies and GPU extra without network access. Empty = auto-detect <plugin>/offline/<platform>.',
    ['pm.source.heading'] = 'Source for next setup',
    ['pm.advanced.synopsis'] = 'Optional overrides',
    ['pm.info.synopsis'] = 'Version %s',
    ['pm.info.version'] = 'Plug-in version %s',
    ['pm.info.pluginFolder'] = 'Plug-in folder',
    ['pm.info.runtimeFolder'] = 'Runtime folder',
    ['pm.info.pluginReveal.tip'] = 'Show the installed plug-in folder in Finder or Explorer.',
    ['pm.info.runtimeReveal.tip'] = 'Show the runtime folder (venv, uv, and logs) in Finder or Explorer.',
    ['src.status.ready'] = 'Ready',
    ['src.status.missing'] = 'Setup required',
    ['src.heading'] = 'spektrafilm version',
    ['src.actual'] = 'In use: spektrafilm %s',
    ['src.checking'] = 'Checking the installed spektrafilm version...',
    ['src.unknown'] = 'In use: spektrafilm version not available (run Set up / repair film engine).',
    ['src.selected'] = 'Selected source: %s',
    ['src.pinned'] = 'tested version (commit %s, bundled in the plug-in)',
    ['src.local'] = 'your local folder\n%s',
    ['src.custom'] = 'custom source %s',
    ['src.loadedFrom'] = 'spektrafilm loaded from: %s',
    ['src.revealFinder'] = 'Show in Finder',
    ['src.revealExplorer'] = 'Show in Explorer',
    ['src.reveal.tip'] = 'Show the folder that the installed spektrafilm is actually loaded from.',
    ['src.explain'] = 'Empty uses the bundled engine wheel. Use a local checkout to test its current code immediately; reinstall only when '
        .. 'dependencies change. If something breaks, switch back to the tested version.',
    ['src.browse'] = 'Browse spektrafilm folder...',
    ['src.browse.tip'] = 'Choose the folder that contains pyproject.toml (the root of the spektrafilm repository).',
    ['src.browseTitle'] = 'Choose the spektrafilm folder (contains pyproject.toml)',
    ['src.usePinned'] = 'Use tested version',
    ['src.usePinned.tip'] = 'Go back to the tested engine wheel bundled with this plugin.',
    ['src.notFound'] = 'Folder not found:\n%s',
    ['src.invalid'] = 'This does not look like a spektrafilm folder:\n%s\n\n'
        .. 'Choose the repository root that contains pyproject.toml and src/spektrafilm.',
    ['src.applyTitle'] = 'spektrafilm source changed',
    ['src.applyMsg'] = 'The Python environment must be reinstalled to use the new source (a few minutes).\n'
        .. 'Reinstall now?',
    ['src.applyOk'] = 'Reinstall now',
    ['src.applyLater'] = 'Later',

    -- welcome
    ['w.title'] = 'Welcome to spektrafilm',
    ['w.tagline'] = 'Analog film simulation for Lightroom Classic',
    ['w.about.heading'] = 'What is spektrafilm?',
    ['w.intro'] = 'spektrafilm physically simulates analog colour film: the negative, the enlarger and the\n'
        .. 'photographic paper, including grain and halation. Your Lightroom edits can be kept as the input.',
    ['w.modes'] = 'Two ways to use it (Library > Plug-in Extras, or File > Plug-in Extras):\n'
        .. '  - Render film simulation: the full look with grain and halation. It creates a new 16-bit TIFF\n'
        .. '    next to the original and stacks it. Use 25 % size for a quick first try.\n'
        .. '  - Build creative profile: colour and tone as a live preview in Develop > Profile Browser\n'
        .. '    (RAW photos only; restart Lightroom after building).',
    ['w.steps'] = 'Quick start:\n'
        .. '  1. Set up the film engine once with the button below (about 200 MB, a few minutes).\n'
        .. '  2. Select a photo and run Render film simulation.\n'
        .. '  3. Hover over any option for a tip; Help opens the full guide.',
    ['w.settings.heading'] = 'Settings',
    ['w.renderProfile.note'] = 'The render profile only matters for very large-radius effects, such as a camera\n'
        .. 'diffusion filter. The chosen film, paper and look are always kept; only resolution may be reduced.',
    ['w.setup.heading'] = 'Film engine',
    ['w.status.ready'] = 'Film engine: ready',
    ['w.status.missing'] = 'Film engine: setup required',
    ['w.setup.explain'] = 'The plug-in needs its own Python environment with spektrafilm. Setup downloads about\n'
        .. '200 MB and takes a few minutes; an internet connection is required.',
    ['w.setup'] = 'Set up film engine now',
    ['w.setup.tip'] = 'Install spektrafilm into the managed Python environment. It can also be used later to '
        .. 'repair or update the engine.',
    ['w.settings.note'] = 'Change the automatic-show setting, language and these options later in\n'
        .. 'File > Plug-in Manager > spektrafilm.',
    ['w.start'] = 'Get started',
    ['w.startSetup'] = 'Get started with setup',
    ['w.help'] = 'Open help',
    ['w.help.tip'] = 'Open the user guide in your web browser.',
    ['w.close'] = 'Close',

    -- auto exposure methods
    ['ae.center_weighted'] = 'Center weighted',
    ['ae.matrix'] = 'Matrix',
    ['ae.multi_zone'] = 'Multi zone',
    ['ae.partial'] = 'Partial',
    ['ae.highlight_weighted'] = 'Highlight weighted',
    ['ae.median'] = 'Median',
    ['ae.average'] = 'Average',

    -- parameters: label and tooltip
    ['p.camera.exposure_compensation_ev'] = 'Camera exposure (EV)',
    ['p.camera.exposure_compensation_ev.tip'] = 'Exposure of the virtual negative. With print auto compensation on, '
        .. 'the print is re-balanced, so this mostly changes density and highlight/shadow latitude, not brightness.',
    ['p.camera.auto_exposure_method'] = 'Auto exposure method',
    ['p.camera.auto_exposure_method.tip'] = 'Metering method of the virtual camera when auto exposure is on.',
    ['p.camera.film_format_mm'] = 'Film format (mm)',
    ['p.camera.film_format_mm.tip'] = 'Long edge of the negative (e.g. 8, 16, 35, 60, 120). Smaller formats are '
        .. 'enlarged more, so grain and halation look bigger.',
    ['p.film_render.density_curve_gamma'] = 'Film gamma factor',
    ['p.film_render.density_curve_gamma.tip'] = 'Contrast of the negative: below 1 lower, above 1 higher contrast.',
    ['p.enlarger.print_exposure'] = 'Print exposure',
    ['p.enlarger.print_exposure.tip'] = 'Exposure time in the virtual enlarger: higher = darker print '
        .. '(for negatives). This is the main brightness control.',
    ['p.enlarger.print_exposure_compensation'] = 'Print auto compensation',
    ['p.enlarger.print_exposure_compensation.tip'] = 'Automatically adjusts the print exposure for the camera '
        .. 'exposure, like a lab printer. Turn off to let camera exposure change brightness.',
    ['p.enlarger.y_filter_shift'] = 'Print Y filter shift (CC)',
    ['p.enlarger.y_filter_shift.tip'] = 'Yellow filter of the colour enlarger, in Kodak CC units. Changes the '
        .. 'blue/yellow balance of the print (colour grading like in a darkroom).',
    ['p.enlarger.m_filter_shift'] = 'Print M filter shift (CC)',
    ['p.enlarger.m_filter_shift.tip'] = 'Magenta filter of the colour enlarger, in Kodak CC units. Changes the '
        .. 'green/magenta balance of the print.',
    ['p.enlarger.preflash_exposure'] = 'Preflash exposure',
    ['p.enlarger.preflash_exposure.tip'] = 'Pre-exposes the paper to flat light: lowers contrast and brings back '
        .. 'detail in bright areas. Small values (0.01-0.05) are enough.',
    ['p.print_render.density_curves_morph.active'] = 'Morph print curves',
    ['p.print_render.density_curves_morph.active.tip'] = 'Enables reshaping of the paper density curves with the '
        .. 'print gamma factor below.',
    ['p.print_render.density_curves_morph.gamma_factor'] = 'Print gamma factor',
    ['p.print_render.density_curves_morph.gamma_factor.tip'] = 'Paper contrast when Morph print curves is on: '
        .. 'below 1 softer, above 1 harder print.',
    ['p.film_render.grain.active'] = 'Grain',
    ['p.film_render.grain.active.tip'] = 'Adds physically simulated film grain to the negative.',
    ['p.film_render.grain.sublayers_active'] = 'Per-layer grain',
    ['p.film_render.grain.sublayers_active.tip'] = 'Simulates grain separately in the sub-layers of every colour '
        .. 'layer: more realistic, coloured grain structure.',
    ['p.film_render.grain.agx_particle_area_um2'] = 'Particle area (µm²)',
    ['p.film_render.grain.agx_particle_area_um2.tip'] = 'Size of the silver halide crystals, related to ISO: about '
        .. '0.1 for ISO 100-200, 0.4 for ISO 400. Bigger = coarser, stronger grain.',
    ['p.film_render.grain.blur'] = 'Grain blur',
    ['p.film_render.grain.blur.tip'] = 'Softening of the grain in pixels: about 0.8-0.9 for high resolution, '
        .. 'down to 0.6 for small images.',
    ['p.film_render.grain.blur_dye_clouds_um'] = 'Dye cloud blur (µm)',
    ['p.film_render.grain.blur_dye_clouds_um.tip'] = 'Size of the soft dye clouds around each grain; matters at '
        .. 'high magnification.',
    ['p.film_render.grain.n_sub_layers'] = 'Sub-layers',
    ['p.film_render.grain.n_sub_layers.tip'] = 'Number of grain sub-layers per colour layer (1-3). More = finer, '
        .. 'smoother grain, but slower.',
    ['p.film_render.halation.active'] = 'Halation & scatter',
    ['p.film_render.halation.active.tip'] = 'Halation (red glow around bright lights, light reflected from the film '
        .. 'base) and light scatter inside the emulsion.',
    ['p.film_render.halation.halation_amount'] = 'Halation amount',
    ['p.film_render.halation.halation_amount.tip'] = 'Strength of the halation glow (1 = physical default of the film).',
    ['p.film_render.halation.halation_spatial_scale'] = 'Halation size',
    ['p.film_render.halation.halation_spatial_scale.tip'] = 'Radius of the halation glow (1 = physical default).',
    ['p.film_render.halation.scatter_amount'] = 'Scatter amount',
    ['p.film_render.halation.scatter_amount.tip'] = 'Light scatter inside the emulsion: softens fine detail '
        .. '(1 = full physical scatter, 0 = none).',
    ['p.film_render.halation.scatter_spatial_scale'] = 'Scatter size',
    ['p.film_render.halation.scatter_spatial_scale.tip'] = 'Radius of the in-emulsion scatter (1 = physical default).',
    ['p.film_render.halation.boost_ev'] = 'Highlight boost (EV)',
    ['p.film_render.halation.boost_ev.tip'] = 'Reconstructs the energy of clipped highlights (in stops) so lamps '
        .. 'and the sun produce stronger halation. 0 = off.',
    ['p.film_render.halation.protect_ev'] = 'Boost protect (EV)',
    ['p.film_render.halation.protect_ev.tip'] = 'Tones up to this many stops above mid-gray are not boosted.',
    ['p.film_render.halation.boost_range'] = 'Boost range',
    ['p.film_render.halation.boost_range.tip'] = 'How quickly the highlight boost ramps in (0-1).',
    ['p.film_render.glare.active'] = 'Film glare',
    ['p.film_render.glare.active.tip'] = 'Stray light in the camera/film: slightly lifts and veils the shadows.',
    ['p.film_render.glare.percent'] = 'Film glare (%)',
    ['p.film_render.glare.percent.tip'] = 'Amount of film glare light, in percent.',
    ['p.print_render.glare.active'] = 'Print glare',
    ['p.print_render.glare.active.tip'] = 'Surface reflection of the paper: limits the deepest blacks.',
    ['p.print_render.glare.percent'] = 'Print glare (%)',
    ['p.print_render.glare.percent.tip'] = 'Amount of print glare light, in percent (typical 0.1-0.25).',
    ['p.film_render.dir_couplers.active'] = 'DIR couplers',
    ['p.film_render.dir_couplers.active.tip'] = 'Chemical inhibition between the colour layers: the source of '
        .. "film's typical saturation and edge effects.",
    ['p.film_render.dir_couplers.amount'] = 'DIR coupler amount',
    ['p.film_render.dir_couplers.amount.tip'] = 'Strength of the DIR inhibition (1 = film default). Higher = more '
        .. 'saturated colours.',
    ['p.camera.diffusion_filter.active'] = 'Camera diffusion filter',
    ['p.camera.diffusion_filter.active.tip'] = 'Simulates a diffusion filter (Pro-Mist family) on the lens: '
        .. 'soft glow around highlights.',
    ['p.camera.diffusion_filter.filter_family'] = 'Camera filter type',
    ['p.camera.diffusion_filter.filter_family.tip'] = 'Type of diffusion filter; each has its own glow shape '
        .. 'and colour.',
    ['p.camera.diffusion_filter.strength'] = 'Camera filter strength',
    ['p.camera.diffusion_filter.strength.tip'] = 'Strength of the diffusion (like 1/8, 1/4, 1/2 filter grades).',
    ['p.camera.diffusion_filter.halo_warmth'] = 'Camera halo warmth',
    ['p.camera.diffusion_filter.halo_warmth.tip'] = 'Shifts the glow colour: + warmer, - cooler (added to the '
        .. "filter type's own warmth).",
    ['p.enlarger.diffusion_filter.active'] = 'Enlarger diffusion filter',
    ['p.enlarger.diffusion_filter.active.tip'] = 'Diffusion filter under the enlarger lens: the glow spreads from '
        .. 'the shadows instead of the highlights.',
    ['p.enlarger.diffusion_filter.filter_family'] = 'Enlarger filter type',
    ['p.enlarger.diffusion_filter.filter_family.tip'] = 'Type of the enlarger diffusion filter.',
    ['p.enlarger.diffusion_filter.strength'] = 'Enlarger filter strength',
    ['p.enlarger.diffusion_filter.strength.tip'] = 'Strength of the enlarger diffusion.',
    ['p.camera.lens_blur_um'] = 'Camera lens blur (µm)',
    ['p.camera.lens_blur_um.tip'] = 'Simulated camera lens softness on the film: about 5 µm for typical lenses, '
        .. '2-4 µm for very sharp lenses. 0 = keep the digital sharpness.',
    ['p.enlarger.lens_blur'] = 'Enlarger lens blur',
    ['p.enlarger.lens_blur.tip'] = 'Softness of the enlarger lens, in pixels.',
    ['p.scanner.lens_blur'] = 'Scanner lens blur',
    ['p.scanner.lens_blur.tip'] = 'Softness of the scanner, in pixels.',
    ['p.scanner.white_correction'] = 'Scanner white correction',
    ['p.scanner.white_correction.tip'] = 'Stretches the scan so the paper white becomes pure white.',
    ['p.scanner.black_correction'] = 'Scanner black correction',
    ['p.scanner.black_correction.tip'] = 'Stretches the scan so the deepest black becomes pure black.',

    -- shareable presets
    ['preset.import'] = 'Import...',
    ['preset.import.title'] = 'Import spektrafilm preset',
    ['preset.export'] = 'Export...',
    ['preset.export.title'] = 'Export spektrafilm preset',
    ['preset.err.read'] = 'Could not read the preset file:\n\n%s',
    ['preset.err.bad'] = 'The preset file could not be imported: %s',
    ['preset.err.write'] = 'Could not write the preset file:\n\n%s',
    ['preset.err.noSelection'] = 'Choose one of your saved presets first (or save the current settings under a name).',
    ['preset.imported'] = 'Preset imported: %s',
    ['preset.exported'] = 'Preset exported to:\n%s',

    -- output tab
    ['tab.output'] = 'Output',
    ['g.outputMode'] = 'Output folder:',
    ['g.outputMode.tip'] = 'Where the rendered TIFF and its recipe sidecar are written.',
    ['g.output.original'] = 'Next to the original',
    ['g.output.subfolder'] = 'Subfolder next to the original',
    ['g.output.custom'] = 'Custom folder',
    ['g.outputSubfolder'] = 'Subfolder name:',
    ['g.outputSubfolder.tip'] = "Relative folder created below the original photo's folder (default: spektrafilm).",
    ['g.outputCustom'] = 'Folder:',
    ['g.outputCustom.tip'] = 'Absolute path of the output folder. Type it or use Browse.',
    ['g.outputBrowse'] = 'Browse...',
    ['g.outputBrowse.tip'] = 'Choose the output folder.',
    ['g.outputBrowse.title'] = 'Choose the spektrafilm output folder',
    ['g.exportJpeg'] = 'Also export a JPEG copy',
    ['g.exportJpeg.tip'] = 'After rendering, Lightroom exports a full-size sRGB JPEG copy next to the TIFF. The TIFF stays the master.',
    ['g.replacePrev'] = 'Replace the selected render',
    ['g.replacePrev.tip'] = 'On re-render, overwrite the selected render and keep the same catalog entry (no -1, -2 copies). Uncheck to keep it and create a new version.',
    ['g.recipeNote'] = 'A .sfrecipe.json file is written next to every render; re-render can read the look back from it even if the catalog metadata is lost.',

    -- preview comparison
    ['pv.before'] = 'Original',
    ['pv.after'] = 'Result',
    ['pv.compare'] = 'A/B comparison',
    ['pv.compare.tip'] = 'Show the original and the simulated result side by side.',
    ['pv.zoom'] = 'Zoom:',
    ['pv.zoom.tip'] = 'Zoom the finished preview. Fit shows the whole frame; 1:1 shows the rendered '
        .. 'preview at actual pixels (480 or 1440 px, depending on Preview quality). Zooming crops '
        .. 'the finished preview and does not render again; choose Detailed quality for more detail.',
    ['pv.zoom.fit'] = 'Fit',
    ['pv.zoom.one'] = '1:1',
    ['pv.zoom.2'] = '2×',
    ['pv.zoom.3'] = '3×',
    ['pv.zoom.4'] = '4×',
    ['pv.zoom.minus.tip'] = 'Zoom out to the previous preset.',
    ['pv.zoom.plus.tip'] = 'Zoom in to the next preset.',
    ['pv.pan.left.tip'] = 'Move the zoomed view left.',
    ['pv.pan.right.tip'] = 'Move the zoomed view right.',
    ['pv.pan.up.tip'] = 'Move the zoomed view up.',
    ['pv.pan.down.tip'] = 'Move the zoomed view down.',
    ['pv.center'] = 'Center',
    ['pv.center.tip'] = 'Move the zoomed view back to the centre.',
    ['pv.sync'] = 'Sync navigation',
    ['pv.sync.tip'] = 'Keep Original and Result at the same position and zoom. '
        .. 'Uncheck to navigate the Result panel on its own.',
    ['pv.quality'] = 'Preview quality:',
    ['pv.quality.tip'] = 'The resolution of the rendered preview. Fast (480 px) is the default and '
        .. 'stays quick. Detailed (1440 px) renders nine times as many pixels so zoomed detail '
        .. 'stays sharp, but takes longer and uses more memory. Changing it renders again.',
    ['pv.quality.fast'] = 'Fast (480 px)',
    ['pv.quality.detailed'] = 'Detailed (1440 px)',

    -- batch preflight
    ['preflight.title'] = 'Render %d photo(s)?',
    ['preflight.body'] = 'Estimated output size: %s\nEstimated time: %s\nFree disk space: %s',
    ['preflight.unknown'] = 'unknown',
    ['preflight.timeRange'] = 'about %d–%d min (rough estimate)',
    ['preflight.unknownCount'] = '%d photo(s) have unknown dimensions and are not included in the estimate.',
    ['preflight.lowSpace'] = 'WARNING: the estimated output is larger than the free disk space.',
    ['preflight.go'] = 'Render',

    -- new render messages
    ['r.notFinished'] = '%s: not rendered (the engine stopped before this photo).',
    ['r.outputDirFailed'] = 'Could not create the output folder: %s',
    ['r.replaceFailed'] = 'Could not replace the previous render %s: %s',
    ['r.recipeFailed'] = 'Could not write the recipe file next to %s: %s',
    ['r.jpegExporting'] = 'Exporting JPEG copies...',
    ['r.jpegDone'] = '%d JPEG copy(ies) exported.',
    ['r.jpegFailed'] = 'JPEG export failed (%s): %s',
    ['r.retry.title'] = 'Some photos were not rendered',
    ['r.retry.msg'] = '%d photo(s) failed or were not finished. Retry them with the same settings?',
    ['r.retry.ok'] = 'Retry',
    ['r.close'] = 'Close',

    -- generate samples
    ['samples.title'] = 'spektrafilm – Generate samples',
    ['samples.verb'] = 'Generate',
    ['samples.intro'] = 'Sample sheet for %s. Tick the films to include; every tile shows the same photo '
        .. 'simulated with that film and its recommended paper.',
    ['samples.firstOnly'] = 'Only the first selected photo is used.',
    ['samples.all'] = 'Select all',
    ['samples.all.tip'] = 'Tick every film in the list.',
    ['samples.none'] = 'Clear',
    ['samples.none.tip'] = 'Untick every film in the list.',
    ['samples.film.tip'] = 'Include this film on the sample sheet (default settings, film with its recommended paper).',
    ['samples.original'] = 'Include the original (no film)',
    ['samples.original.tip'] = 'Add a reference tile: the photo as Lightroom renders it, without a film simulation.',
    ['samples.originalLabel'] = 'Original (no film)',
    ['samples.size'] = 'Tile size:',
    ['samples.size.tip'] = 'Long edge of every tile in pixels. Larger tiles show grain and detail better but take longer.',
    ['samples.note'] = 'Saved next to the original as <name>_samples.jpg. This is a small-size comparison; '
        .. 'use Render for the final full-size image.',
    ['samples.noFilms'] = 'No film profiles are available. Run "Set up / repair film engine..." first.',
    ['samples.selectAtLeast'] = 'Tick at least one film or "Include the original".',
    ['samples.video'] = 'Videos cannot be used for samples. Select a photo instead.',
    ['samples.progress'] = 'spektrafilm samples',
    ['samples.exporting'] = 'Preparing the Lightroom render...',
    ['samples.running'] = 'Generating %d sample(s)...',
    ['samples.exportFailed'] = 'Could not create the Lightroom render for the sample sheet:\n%s',
    ['samples.cancelled'] = 'Sample sheet generation cancelled.',
    ['samples.failed'] = 'Could not generate the sample sheet',
    ['samples.exitCode'] = 'Exit code: %s\n\n%s',
    ['samples.failedGeneric'] = 'The engine stopped without an error message.',
    ['samples.partial'] = 'Sample sheet created, but some films failed',
    ['samples.doneTitle'] = 'Sample sheet ready',
    ['samples.done'] = 'Sample sheet saved:\n%s\n\n%d × %d pixels',
    ['samples.show'] = 'Show in Folder',
    ['samples.close'] = 'Close',

    -- support bundle
    ['support.title'] = 'spektrafilm support bundle',
    ['support.done'] = 'Support bundle created:\n%s',
    ['support.folderOnly'] = 'The zip could not be created (%s). The collected files are here:\n%s',
    ['support.failed'] = 'Could not create the support bundle: %s',
}

S.hu = {
    ['btn.help'] = 'Súgó',
    ['btn.reset'] = 'Alap',
    ['btn.cancel'] = 'Mégse',
    ['lang.label'] = 'Nyelv:',
    ['lang.tip'] = 'A plugin ablakainak és üzeneteinek nyelve.',
    ['lang.changed'] = 'Nyelv módosítva. A következő ablaknyitástól érvényes.',
    ['err.profiles'] = 'Nem sikerült betölteni a filmprofilokat. Előbb futtasd a „spektrafilm: Set up / repair film engine...” '
        .. 'menüpontot.\n\n%s',
    ['help.tip'] = 'A felhasználói útmutató megnyitása a böngészőben.',
    ['help.settings.tip'] = 'A Plug-in Manager beállításainak útmutatójának megnyitása a böngészőben.',

    ['preset.label'] = 'Preset:',
    ['preset.none'] = '(még nincs preset)',
    ['preset.choose'] = 'Válassz presetet…',
    ['preset.tip'] = 'Elmentett beállításaid. Kiválasztva azonnal alkalmazódik.',
    ['preset.more'] = 'Továbbiak…',
    ['preset.more.tip'] = 'Preset átnevezése, duplikálása, törlése, importálása vagy exportálása.',
    ['preset.rename'] = 'Átnevezés…',
    ['preset.rename.title'] = 'Preset átnevezése',
    ['preset.rename.prompt'] = 'Új név:',
    ['preset.rename.verb'] = 'Átnevezés',
    ['preset.rename.exists'] = 'Már létezik „%s” nevű preset. Felülírod?',
    ['preset.rename.overwrite'] = 'Felülírás',
    ['preset.renamed'] = 'Preset átnevezve: %s',
    ['preset.duplicate'] = 'Duplikálás…',
    ['preset.duplicate.title'] = 'Preset duplikálása',
    ['preset.duplicate.prompt'] = 'A másolat neve:',
    ['preset.duplicate.verb'] = 'Duplikálás',
    ['preset.duplicate.copy'] = '%s másolat',
    ['preset.duplicated'] = 'Preset duplikálva: %s',
    ['preset.delete'] = 'Törlés…',
    ['preset.delete.confirmTitle'] = 'Preset törlése',
    ['preset.delete.confirm'] = 'Törlöd a(z) „%s” presetet?',
    ['preset.delete.verb'] = 'Törlés',
    ['preset.deleted'] = 'Preset törölve: %s',
    ['preset.name.ph'] = 'új preset neve',
    ['preset.save'] = 'Mentés…',
    ['preset.save.title'] = 'Preset mentése',
    ['preset.save.prompt'] = 'Preset neve:',
    ['preset.save.confirm'] = 'Preset mentése',
    ['preset.save.tip'] = 'Az összes fül jelenlegi beállításainak eltárolása egy preset néven.',
    ['preset.saved'] = 'Preset elmentve: %s',
    ['preset.nameRequired'] = 'Előbb adj meg egy preset nevet.',

    ['tab.general'] = 'Általános',
    ['tab.exposure'] = 'Expozíció és nagyítás',
    ['tab.grain'] = 'Szemcse',
    ['tab.halation'] = 'Halation és szórt fény',
    ['tab.optics'] = 'Optika és kémia',
    ['tab.advanced'] = 'Haladó',
    ['tag.slide'] = '[dia]',
    ['tag.printfilm'] = '[print film]',
    ['tag.bw'] = '[B&W]',
    ['g.film'] = 'Film:',
    ['g.film.tip'] = 'A szimulált film. A színes negatívot a lenti papírra nagyítja; a diafilmeket ([dia]) '
        .. 'közvetlenül szkenneli, ilyenkor a papír nem számít.',
    ['g.print'] = 'Nagyítópapír:',
    ['g.print.auto'] = 'Automatikus (a filmhez ajánlott papír)',
    ['g.print.tip'] = 'A fotópapír (vagy mozi print film), amire a negatívot nagyítja. Erősen befolyásolja a '
        .. 'kontrasztot és a színeket. A film kiválasztásakor a hozzá ajánlott papír lesz kijelölve; '
        .. 'később felülírható. Az Automatikus újra a filmhez ajánlott párosítást használja.',
    ['g.ae'] = 'Automatikus expozíció:',
    ['g.ae.auto'] = 'Automatikus (RAW bemenetnél be, Lightroom rendernél ki)',
    ['g.ae.on'] = 'Be',
    ['g.ae.off'] = 'Ki',
    ['g.ae.tip'] = 'A virtuális fényképezőgép fénymérése. Kikapcsolva a Lightroomban beállított expozíció '
        .. 'marad meg; RAW bemenetnél hasznos bekapcsolva, mert ott nincs Lightroom expozíció.',
    ['g.input'] = 'Bemenet:',
    ['g.input.tiff'] = 'Lightroom render (megtartja a Develop szerkesztéseket)',
    ['g.input.tiff.tip'] = 'A Lightroom egy 16 bites ProPhoto TIFF-et exportál az összes Develop szerkesztéssel '
        .. '(vágás, expozíció, helyi korrekciók, retus), és a spektrafilm ebből dolgozik. Minden fájltípusnál működik.',
    ['g.input.raw'] = 'Eredeti RAW (jelenet-lineáris, Develop szerkesztések nélkül)',
    ['g.input.raw.tip'] = 'A spektrafilm maga dekódolja az eredeti RAW fájlt: fizikailag ez a legtisztább bemenet, '
        .. 'de a Develop szerkesztések és a vágás NEM érvényesülnek. Nem RAW fotóknál marad a Lightroom render.',
    ['g.transform'] = 'Az LR render:',
    ['g.transform.adobe'] = 'Adobe tónusozott: Adobe görbe visszavonása (alap)',
    ['g.transform.linear'] = 'Lapos/lineáris profil: csak a gamma eltávolítása',
    ['g.transform.none'] = 'Változatlan átadás',
    ['g.transform.tip'] = 'Hogyan számolja vissza a Lightroom renderből a jelenet fényét. Hagyd az alapértéken, '
        .. 'hacsak nem lapos/lineáris profillal szerkesztettél a Develop modulban.',
    ['g.wb'] = 'RAW fehéregyensúly:',
    ['g.wb.asShot'] = 'Felvételkori',
    ['g.wb.daylight'] = 'Nappali fény',
    ['g.wb.tungsten'] = 'Izzólámpa',
    ['g.wb.tip'] = 'Az eredeti RAW dekódolásakor használt fehéregyensúly (csak RAW bemenetnél).',
    ['g.lens'] = 'Objektívkorrekció',
    ['g.lens.tip'] = 'Automatikus objektívprofil-korrekció a RAW dekódolásakor (csak RAW bemenetnél).',
    ['g.space'] = 'Kimeneti színtér:',
    ['g.space.prophoto'] = 'ProPhoto RGB (ajánlott)',
    ['g.space.tip'] = 'Az új TIFF színtere. A ProPhoto minden színt megőriz a további Lightroomos szerkesztéshez.',
    ['g.size'] = 'Kimeneti méret:',
    ['g.size.100'] = 'Teljes felbontás',
    ['g.size.75'] = '75 %',
    ['g.size.50'] = '50 % (gyors előnézet)',
    ['g.size.25'] = '25 % (nagyon gyors)',
    ['g.size.tip'] = 'Kisebb méretben sokkal gyorsabb: ideális filmek és beállítások kipróbálásához.',
    ['g.renderProfile'] = 'Renderprofil:',
    ['g.renderProfile.quality'] = 'Minőség (teljes felbontás, még ha lassúbb is)',
    ['g.renderProfile.balanced'] = 'Kiegyensúlyozott (teljes felbontás, vagy legalább a kért méret 50%-a)',
    ['g.renderProfile.speed'] = 'Sebesség (a legnagyobb memóriába beférő méret, 10 százalékig)',
    ['g.renderProfile.tip'] = 'Csak a nagyon nagy sugarú effektekre hat, például a kameradiffúziós szűrőre. A Minőség sosem csökkenti a felbontást a sebességért. A Kiegyensúlyozott csak akkor engedi a teljes képes utat, ha a kért méret legalább 50%-a megmarad. A Sebesség a legnagyobb memóriába beférő méretet használja (10 százalékig); ha ez sem lehetséges, teljes felbontáson csempézik. A kiválasztott film, papír és effektek mindig megmaradnak; csak a felbontás csökkenhet. A záró összefoglaló jelzi a csökkentést.',
    ['g.stack'] = 'Az eredmény stackelése az eredeti fölé',
    ['g.stack.tip'] = 'Az új TIFF egy stackbe kerül az eredeti fotóval, így együtt maradnak.',

    ['adv.text'] = 'Bármely spektrafilm paraméter „útvonal = érték” formában (soronként vagy „;”-vel elválasztva).\n'
        .. 'Az értékek JSON-ok: 0.5, true, [1, 2], "szöveg". Ezek felülírják a többi fül beállításait.\n'
        .. 'Engine-példa: film_render.halation.halation_strength = [0.08, 0.02, 0.0]\n'
        .. 'Bridge-felülírás: bridge.render_profile = quality | balanced | speed',
    ['adv.tip'] = 'Haladó felülírások. A # jellel kezdődő sorok megjegyzések. Az engine-listát és a bridge-opciókat lásd az Expert útmutatóban.',
    ['adv.list'] = 'A renderprofil a Kimenet fülön van. Engine-lista: python sfbridge.py list-params. Bridge-felülírás: bridge.render_profile = quality | balanced | speed.',

    ['render.header'] = '%d fotó kijelölve, ebből %d RAW/DNG.',
    ['render.title'] = 'spektrafilm – Filmszimuláció',
    ['render.titleRe'] = 'spektrafilm – Újrarenderelés',
    ['render.verb'] = 'Renderelés',
    ['setup.ask.title'] = 'A spektrafilm még nincs telepítve',
    ['setup.ask.msg'] = 'A pluginnak saját Python környezet kell a spektrafilmmel (kb. 200 MB letöltés, egyszeri).\n'
        .. 'Telepítsem most? Ez néhány percig tarthat.',
    ['setup.ask.ok'] = 'Telepítés',
    ['pv.loading'] = 'Előnézet: a fotó betöltése...',
    ['pv.noPhoto'] = 'Előnézet: jelölj ki egy fotót a Library-ben az előnézethez.',
    ['pv.starting'] = 'Előnézet: a motor indul (első alkalommal akár egy percig is tarthat)...',
    ['pv.rendering'] = 'Előnézet: renderelés...',
    ['pv.preparing'] = 'Előnézet: nagyobb felbontású forrás betöltése...',
    ['pv.done'] = 'Előnézet frissítve (%.1f s). Kis méret: a szemcse finomabbnak látszik, mint 100%%-on.',
    ['pv.doneDetailed'] = 'Előnézet frissítve (%.1f s). Részletes minőség: a szemcsét és az élességet 1:1-ben ellenőrizheted.',
    ['pv.error'] = 'Az előnézet hibát adott: %s',
    ['pv.failed'] = 'Az előnézet-motor leállt. Lásd a preview.log fájlt a log mappában.',
    ['pv.outdated'] = 'A beállítások változtak - kattints az Előnézet frissítése gombra.',
    ['pv.live'] = 'Élő előnézet',
    ['pv.live.tip'] = 'Az előnézet automatikusan frissül, ha egy beállítás változik.',
    ['pv.original'] = 'Eredeti',
    ['pv.original.tip'] = 'A fotót úgy mutatja, ahogy a Lightroom rendereli, spektrafilm nélkül.',
    ['pv.update'] = 'Előnézet frissítése',
    ['pv.update.tip'] = 'Az előnézet azonnali renderelése a jelenlegi beállításokkal.',
    ['pv.profileNote'] = 'A profil közelítő előnézete (csak szín és tónus, szemcse és halation nélkül), a jelenlegi Lightroom-renderelésre alkalmazva.',
    ['setup.update.title'] = 'spektrafilm runtime frissítés',
    ['setup.update.msg'] = 'Ez a pluginverzió frissített Python környezetet igényel (más engine pin, engine-forrás, Python vagy csomagok).\nA letöltési gyorsítótárból épül újra, általában néhány perc alatt.',
    ['r.importFailed'] = 'A renderelt fájlok katalógusba vétele nem sikerült: %s\nA TIFF fájlok az eredetik mellett vannak, kézzel is importálhatod őket.',
    ['setup.progress'] = 'spektrafilm telepítés',
    ['setup.starting'] = 'Telepítés indítása...',
    ['setup.failed'] = 'A spektrafilm telepítése nem sikerült',
    ['setup.ready.title'] = 'A spektrafilm használatra kész',
    ['setup.ready.msg'] = 'spektrafilm %s, Python %s\n%s\n\n%d film/papír profil érhető el.',
    ['setup.reinstall'] = 'Újratelepítés / frissítés',
    ['setup.broken'] = 'A Python környezet létezik, de nem működik:\n\n%s\n\nMost megjavítom.',
    ['r.video'] = '%s: videó',
    ['r.lrRender'] = '%d fotó renderelése Lightroomban...',
    ['r.nothing'] = 'Nincs mit renderelni.\n\n%s',
    ['r.simulating'] = 'Filmszimuláció %d fotón... (az első futás lefordítja a kerneleket)',
    ['r.failed'] = 'A spektrafilm renderelés nem sikerült',
    ['r.exitCode'] = 'Kilépési kód: %s\n\n%s',
    ['r.killed'] = 'Az operációs rendszer leállította a Python folyamatot (kilépési kód: %s), valószínűleg '
        .. 'mert elfogyott a memória.\n\nPróbálj kisebb méretet (50%% vagy 25%%), egyszerre kevesebb fotót, '
        .. 'vagy zárj be más alkalmazásokat.\n\n%s',
    ['r.downscaled'] = '%s: %d%%-os méretben készült %d%% helyett, hogy beférjen a szabad memóriába (%.1f GB).',
    ['r.importing'] = 'Eredmények hozzáadása a katalógushoz...',
    ['r.undo'] = 'spektrafilm: renderelt fotók hozzáadása',
    ['r.addFailed'] = '%s: nem sikerült a katalógushoz adni (%s)',
    ['r.done'] = '%d fotó elkészült és bekerült a katalógusba.',
    ['r.cancelled'] = 'Megszakítva.',
    ['r.problems'] = '%s\n\nProblémák:\n%s\n\nNapló: %s',
    ['r.selectFirst'] = 'Előbb jelölj ki egy vagy több fotót.',
    ['r.selectRendered'] = 'Jelölj ki egy vagy több spektrafilmmel készült fotót (az eredetijüknek még a '
        .. 'katalógusban kell lennie).',

    ['prof.title'] = 'spektrafilm – Creative profile készítése',
    ['prof.verb'] = 'Profil készítése',
    ['prof.intro'] = 'Egy film + papír páros színeit és tónusait Adobe creative profile-ba sűríti, így a Develop\n'
        .. 'modulban (Profile Browser) élőben látszik. A szemcse, a halation, a szórt fény és más térbeli\n'
        .. 'hatások nem lehetnek egy profil részei: ezekhez használd a „Render film simulation” menüpontot.',
    ['prof.all'] = 'Profil készítése minden filmhez (a lenti beállításokkal)',
    ['prof.all.tip'] = 'Minden elérhető filmhez készít profilt egyszerre (darabonként nagyjából 15 másodperc).',
    ['prof.name'] = 'Profil neve:',
    ['prof.name.auto'] = 'automatikus',
    ['prof.name.tip'] = 'A Profile Browserben megjelenő név. Üresen hagyva film / papír név lesz. Az azonos nevű '
        .. 'profilt lecseréli.',
    ['prof.group'] = 'Profilcsoport:',
    ['prof.group.tip'] = 'A Profile Browser csoportja (mappája), ahol a profilok megjelennek.',
    ['prof.midgray'] = 'Középszürke illesztése az Adobe Standardhoz (ajánlott)',
    ['prof.midgray.tip'] = 'Az összfényerőt az Adobe Standardhoz közel tartja, így profilváltáskor a kép nem lesz '
        .. 'sokkal sötétebb vagy világosabb.',
    ['prof.look'] = 'Look paraméterek (csak pixelenkéntiek)',
    ['prof.identity'] = 'Diagnosztika: identitás profil (pontosan Adobe Standardnak kell kinéznie)',
    ['prof.identity.tip'] = 'Csak teszteléshez: olyan profilt készít, ami semmit nem változtat. Ha nem pontosan '
        .. 'olyan, mint az Adobe Standard, a profiltelepítés hibás.',
    ['prof.custom'] = '(egyedi)',
    ['prof.progress'] = 'spektrafilm: profilok készítése',
    ['prof.failed'] = 'A profil készítése nem sikerült',
    ['prof.done'] = '%d creative profile telepítve%s.\n\nIndítsd újra a Lightroom Classicot, nyiss meg egy RAW fotót '
        .. 'a Develop > Profile Browserben, és keresd a(z) „%s” csoportot. Az Amount csúszkával keverheted. '
        .. 'A profilokban nincs szemcse/halation: ezekhez renderelj.',
    ['prof.doneFolder'] = ' ide:\n%s',
    ['prof.failedList'] = '%s\n\nSikertelen:\n%s',

    ['rt.cancelling'] = 'Megszakítás az aktuális fotó után...',
    ['rt.findUv'] = 'uv keresése...',
    ['rt.installUv'] = 'uv telepítése (Python csomagkezelő)...',
    ['rt.venv'] = 'Python %s környezet létrehozása (szükség esetén letölti a Pythont)...',
    ['rt.install'] = 'A spektrafilm és core függőségeinek telepítése (első alkalommal néhány perc)...',
    ['rt.installFailed'] = 'A spektrafilm telepítése nem sikerült\n\n%s',
    ['rt.coreLockMissing'] = 'A pluginból hiányzik a requirements-core.lock fájl. Telepítsd újra a plugint.',
    ['rt.engineWheelMissing'] = 'A pluginból hiányzik a beépített motor-wheel (vendor/spektrafilm-*.whl). Telepítsd újra a plugint.',
    ['rt.offline'] = 'Telepítés az offline bundle-ból (hálózat nélkül)...',
    ['rt.offlineInvalid'] = 'Az offline bundle mappája érvénytelen vagy hiányos:\n%s',
    ['rt.offlineMismatch'] = 'Az offline bundle a(z) %s engine commitra készült, de ez a plugin a(z) %s commitot igényli. Építsd újra, vagy válassz megfelelő bundle-t.',
    ['rt.gpu'] = 'Az opcionális GPU-gyorsítás (MLX / CUDA) telepítése...',
    ['rt.gpuLockMissing'] = 'A GPU-gyorsítás kimaradt: hiányzik a szükséges GPU lock fájl. A CPU-út marad aktív.',
    ['rt.gpuInstallFailed'] = 'Az opcionális GPU-gyorsítást nem sikerült telepíteni; a renderelés a CPU-n marad.\n\n%s',
    ['rt.warmup'] = 'Bemelegítés (numerikus kernelek fordítása, kb. egy perc)...',
    ['rt.selftestFailed'] = 'A környezet települt, de az önteszt nem sikerült:\n%s',
    ['rt.ready'] = 'Kész',
    ['rt.readyMsg'] = 'A spektrafilm %s használatra kész (Python %s).',

    ['pm.tagline'] = 'Film szimuláció az Adobe Lightroom Classic-hoz',
    ['pm.header.synopsis'] = 'Verzió %s',
    ['pm.section.packs'] = 'Profilcsomagok',
    ['pm.section.engine'] = 'Spektrafilm-motor',
    ['pm.section.gpu'] = 'GPU-gyorsítás',
    ['pm.gpu.synopsis'] = 'Apple MLX · NVIDIA CUDA',
    ['pm.gpu.enable'] = 'GPU használata, ha elérhető (Apple MLX / NVIDIA CUDA)',
    ['pm.gpu.enable.tip'] = 'Az előnézeteket, fotókat és profilokat a GPU-n rendereli: Apple Siliconon MLX-szel, '
        .. 'Windows alatt NVIDIA GPU-val CuPy/CUDA 12-vel. '
        .. 'Ha a backend nem érhető el, vagy ez kikapcsolt, automatikusan a CPU-út fut. '
        .. 'A GPU-renderelés float32 pontosságot használ.',
    ['pm.gpu.detail'] = 'A GPU-renderelés sokkal gyorsabb, de float32 pontosságú: a szemcse és a fényörvény '
        .. 'véletlen mintázata eltér, és nagyon zajos, erős fényű területek kissé eltérhetnek a CPU-referenciától. '
        .. 'A CUDA/CuPy út kevésbé validált, mint az MLX; ha nincs használható GPU, a CPU-út marad aktív. '
        .. 'Egyetlen renderelés CPU-ra kényszerítéséhez írd az Advanced mezőbe: settings.compute_backend = cpu.',
    ['pm.gpu.ready'] = 'Állapot: %s GPU elérhető',
    ['pm.gpu.missing'] = 'Állapot: a GPU-backend nincs telepítve. Futtasd a „Film-motor javítása” parancsot, hogy telepítse a géphez való csomagot.',
    ['pm.gpu.unsupported'] = 'Állapot: ehhez a motorhoz vagy platformhoz nincs GPU-backend; a renderelés a CPU-n fut.',
    ['pm.gpu.off'] = 'Állapot: kikapcsolva; a renderelés a CPU-n fut.',
    ['pm.section.advanced'] = 'Speciális beállítások',
    ['pm.section.info'] = 'Plugin információi',
    ['pm.ready'] = 'Python környezet telepítve',
    ['pm.missing'] = 'Python környezet nincs telepítve',
    ['pm.about'] = 'A spektrafilm (Andrea Volpato) alapján · GPLv3',
    ['pm.folder'] = 'Környezet mappája: %s',
    ['pm.openRuntime'] = 'Környezet mappa megnyitása',
    ['pm.openLogs'] = 'Naplók megnyitása',
    ['pm.setup.install'] = 'Film-motor beállítása',
    ['pm.setup.repair'] = 'Film-motor javítása',
    ['pm.setup'] = 'Motor beállítása / javítása',
    ['pm.setupMsg'] = 'Használd a Library > Plug-in Extras > spektrafilm: Set up / repair film engine... menüpontot.',
    ['pm.welcome'] = 'Üdvözlő ablak megjelenítése',
    ['pm.welcome.tip'] = 'Az üdvözlőablak megnyitása most. Ez nem változtat az automatikus megjelenítés beállításán.',
    ['pm.welcome.heading'] = 'Üdvözlő ablak',
    ['pm.welcome.mode'] = 'Automatikus megjelenítés:',
    ['pm.welcome.mode.on'] = 'Be (első indításkor és frissítés után)',
    ['pm.welcome.mode.always'] = 'Mindig be',
    ['pm.welcome.mode.off'] = 'Ki',
    ['pm.welcome.mode.tip'] = 'A Be mód egyszer megjeleníti az üdvözlőablakot az első használatkor, és újra egy '
        .. 'nagyobb frissítés után. A Mindig be mód minden spektrafilm-munkafolyamat elején megjeleníti. '
        .. 'A Ki mód kikapcsolja az automatikus megnyitást. A lenti gomb ettől függetlenül manuálisan '
        .. 'mindig megnyitja.',
    ['pm.welcome.mode.detail'] = 'A lenti gomb mindig manuálisan nyitja meg az ablakot, és nem változtat ezen a beállításon.',
    ['pm.setup.install.tip'] = 'A kezelt Python film-motor telepítése (első alkalommal több percig tarthat).',
    ['pm.setup.repair.tip'] = 'A kezelt Python film-motor újratelepítése vagy újraépítése (több percig tarthat). Törli az egyéni Python programot.',
    ['pm.openRuntime.tip'] = 'A kezelt venv, az uv és a naplók mappájának megjelenítése a Finderben/Intézőben.',
    ['pm.openLogs.tip'] = 'Telepítési, bridge-, renderelési és profilkészítési naplók megjelenítése.',
    ['pm.packs.heading'] = 'Profilcsomagok',
    ['pm.packs.count'] = '18 profil',
    ['pm.packs.bw'] = 'Fekete-fehér filmek – FLX Film Lab',
    ['pm.packs.enable'] = 'Profilcsomag engedélyezése',
    ['pm.packs.summary'] = '18 filmprofil · 3 fotópapír · CC BY-SA 4.0',
    ['pm.packs.enabled'] = 'Engedélyezve',
    ['pm.packs.disabled'] = 'Kikapcsolva',
    ['pm.packs.bw.tip'] = '18 fekete-fehér filmprofilt és három ezüst nyomóanyag-profilját adja a film- és '
        .. 'papírlistákhoz. Alapból be van kapcsolva. A profilok Felix Jablonka (FLX Film Lab) munkái, '
        .. 'CC BY-SA 4.0 licenccel. A következő dialógus megnyitásakor lép életbe; nincs szükség runtime '
        .. 'újratelepítésre.',
    ['pm.packs.bw.detail'] = 'A plug-in része. A módosítás a következő renderelő vagy profilkészítő ablak '
        .. 'megnyitásakor lép életbe.',
    ['pm.expert'] = 'Opcionális felülírások egyéni Python-környezetekhez és fejlesztéshez. Hagyd üresen a '
        .. 'kezelt környezethez.',
    ['pm.python'] = 'Python program:',
    ['pm.python.ph'] = 'kezelt venv',
    ['pm.python.tip'] = 'Egyéni Python-értelmező. Hagyd üresen a kezelt venvhez; a Telepítés törli ezt a felülírást.',
    ['pm.uv'] = 'uv program:',
    ['pm.uv.ph'] = 'automatikus keresés / telepítés',
    ['pm.uv.tip'] = 'A Telepítés által a Python és a csomagok kezeléséhez használt uv. Hagyd üresen az automatikus kereséshez/telepítéshez.',
    ['pm.source'] = 'spektrafilm forrás:',
    ['pm.source.ph'] = 'beépített motor-wheel (üres); pl. -e C:/git/spektrafilm',
    ['pm.source.tip'] = 'A Telepítés által használt telepítési forrás: üres = beépített, tesztelt motor-wheel; helyi tárolóhoz használd a Tallózást.',
    ['pm.offline'] = 'Offline bundle mappája:',
    ['pm.offline.ph'] = 'automatikus felismerés (opcionális); pl. D:/spektrafilm-offline',
    ['pm.offline.tip'] = 'A tools/build_offline_bundle.py által készített mappa (manifest.json, wheels/, python/, uv/). Ha meg van adva, a Setup hálózat nélkül telepíti a motort, a függőségeket és a GPU kiegészítést. Üres = automatikus keresés a <plugin>/offline/<platform> alatt.',
    ['pm.source.heading'] = 'Forrás a következő telepítéshez',
    ['pm.advanced.synopsis'] = 'Opcionális felülírások',
    ['pm.info.synopsis'] = 'Verzió %s',
    ['pm.info.version'] = 'Plugin verzió: %s',
    ['pm.info.pluginFolder'] = 'Plugin mappája',
    ['pm.info.runtimeFolder'] = 'Környezet mappája',
    ['pm.info.pluginReveal.tip'] = 'A telepített plugin mappájának megjelenítése a Finderben vagy az Intézőben.',
    ['pm.info.runtimeReveal.tip'] = 'A környezet mappájának (venv, uv és naplók) megjelenítése a Finderben vagy az Intézőben.',
    ['src.status.ready'] = 'Kész',
    ['src.status.missing'] = 'Telepítés szükséges',
    ['src.heading'] = 'spektrafilm verzió',
    ['src.actual'] = 'Használatban: spektrafilm %s',
    ['src.checking'] = 'A telepített spektrafilm verzió ellenőrzése...',
    ['src.unknown'] = 'Használatban: a spektrafilm verzió nem állapítható meg (futtasd a Motor beállítása / javítása műveletet).',
    ['src.selected'] = 'Kiválasztott forrás: %s',
    ['src.pinned'] = 'tesztelt verzió (commit %s, a pluginba csomagolva)',
    ['src.local'] = 'a saját mappád:\n%s',
    ['src.custom'] = 'egyedi forrás %s',
    ['src.loadedFrom'] = 'A spektrafilm innen töltődik be: %s',
    ['src.revealFinder'] = 'Megjelenítés a Finderben',
    ['src.revealExplorer'] = 'Megjelenítés az Intézőben',
    ['src.reveal.tip'] = 'Annak a mappának a megjelenítése, ahonnan a telepített spektrafilm ténylegesen betöltődik.',
    ['src.explain'] = 'Üres értéknél a beépített motor-wheel az alapértelmezés. A helyi tároló aktuális kódját azonnal használja; újratelepíteni csak '
        .. 'függőségváltozáskor kell. Ha valami elromlik, válts vissza a tesztelt verzióra.',
    ['src.browse'] = 'spektrafilm mappa tallózása...',
    ['src.browse.tip'] = 'Azt a mappát válaszd, amelyikben a pyproject.toml van (a spektrafilm repó gyökere).',
    ['src.browseTitle'] = 'Válaszd ki a spektrafilm mappát (benne a pyproject.toml)',
    ['src.usePinned'] = 'Tesztelt verzió használata',
    ['src.usePinned.tip'] = 'Visszaállás a pluginba csomagolt, tesztelt motor-wheelra.',
    ['src.notFound'] = 'A mappa nem található:\n%s',
    ['src.invalid'] = 'Ez nem tűnik spektrafilm mappának:\n%s\n\n'
        .. 'A repó gyökerét válaszd, amelyben a pyproject.toml és az src/spektrafilm található.',
    ['src.applyTitle'] = 'A spektrafilm forrása megváltozott',
    ['src.applyMsg'] = 'Az új forráshoz újra kell telepíteni a Python környezetet (néhány perc).\n'
        .. 'Telepítsem most?',
    ['src.applyOk'] = 'Újratelepítés most',
    ['src.applyLater'] = 'Később',

    ['w.title'] = 'Üdv a spektrafilmben',
    ['w.tagline'] = 'Analóg film szimuláció a Lightroom Classichoz',
    ['w.about.heading'] = 'Mi az a spektrafilm?',
    ['w.intro'] = 'A spektrafilm fizikailag szimulálja a színes analóg filmet: a negatívot, a nagyítót és a\n'
        .. 'fotópapírt, a szemcsével és a halationnel együtt. A Lightroomban végzett szerkesztéseid\n'
        .. 'bemenetként megőrizhetők.',
    ['w.modes'] = 'Kétféleképpen használhatod (Library > Plug-in Extras vagy File > Plug-in Extras):\n'
        .. '  - Render film simulation: a teljes hatás szemcsével és halationnel. Új 16 bites TIFF készül\n'
        .. '    az eredeti mellé, stackelve. Első próbához válassz 25%-os méretet.\n'
        .. '  - Build creative profile: szín és tónus élő előnézete a Develop > Profile Browserben\n'
        .. '    (csak RAW fotókon; készítés után indítsd újra a Lightroomot).',
    ['w.steps'] = 'Gyors kezdés:\n'
        .. '  1. Állítsd be egyszer a film-motort a lenti gombbal (kb. 200 MB, néhány perc).\n'
        .. '  2. Jelölj ki egy fotót, és futtasd a Render film simulation parancsot.\n'
        .. '  3. Vidd az egeret a beállítások fölé a tippekért; a Súgó megnyitja a teljes útmutatót.',
    ['w.settings.heading'] = 'Beállítások',
    ['w.renderProfile.note'] = 'A renderprofil csak a nagyon nagy sugarú effekteknél számít, például a kameradiffúziós\n'
        .. 'szűrőnél. A kiválasztott film, papír és kinézet mindig megmarad; csak a felbontás csökkenhet.',
    ['w.setup.heading'] = 'Film-motor',
    ['w.status.ready'] = 'Film-motor: kész',
    ['w.status.missing'] = 'Film-motor: telepítés szükséges',
    ['w.setup.explain'] = 'A pluginnak saját Python környezet kell a spektrafilmmel. A telepítés kb. 200 MB-ot tölt\n'
        .. 'le, és néhány percig tart; internetkapcsolat kell hozzá.',
    ['w.setup'] = 'Motor beállítása most',
    ['w.setup.tip'] = 'A spektrafilm telepítése a kezelt Python környezetbe. Később a motor javítására vagy '
        .. 'frissítésére is használható.',
    ['w.settings.note'] = 'Az automatikus megjelenítést, a nyelvet és ezeket a beállításokat később a\n'
        .. 'File > Plug-in Manager > spektrafilm alatt módosíthatod.',
    ['w.start'] = 'Kezdhetjük',
    ['w.startSetup'] = 'Kezdhetjük a beállítással',
    ['w.help'] = 'Súgó megnyitása',
    ['w.help.tip'] = 'A felhasználói útmutató megnyitása a böngészőben.',
    ['w.close'] = 'Bezárás',

    ['ae.center_weighted'] = 'Középre súlyozott',
    ['ae.matrix'] = 'Mátrix',
    ['ae.multi_zone'] = 'Többzónás',
    ['ae.partial'] = 'Részleges',
    ['ae.highlight_weighted'] = 'Csúcsfényre súlyozott',
    ['ae.median'] = 'Medián',
    ['ae.average'] = 'Átlag',

    ['p.camera.exposure_compensation_ev'] = 'Gép expozíció (EV)',
    ['p.camera.exposure_compensation_ev.tip'] = 'A virtuális negatív expozíciója. Bekapcsolt automatikus nagyítási '
        .. 'kompenzációnál a nagyítás kiegyenlíti, így főleg a denzitást és a csúcsfény/árnyék tartalékot változtatja, '
        .. 'nem a fényerőt.',
    ['p.camera.auto_exposure_method'] = 'Fénymérési mód',
    ['p.camera.auto_exposure_method.tip'] = 'A virtuális gép fénymérési módja, ha az automatikus expozíció be van '
        .. 'kapcsolva.',
    ['p.camera.film_format_mm'] = 'Filmformátum (mm)',
    ['p.camera.film_format_mm.tip'] = 'A negatív hosszabbik oldala (pl. 8, 16, 35, 60, 120). A kisebb formátumot '
        .. 'jobban kell nagyítani, ezért a szemcse és a halation nagyobbnak látszik.',
    ['p.film_render.density_curve_gamma'] = 'Film gamma szorzó',
    ['p.film_render.density_curve_gamma.tip'] = 'A negatív kontrasztja: 1 alatt kisebb, 1 felett nagyobb kontraszt.',
    ['p.enlarger.print_exposure'] = 'Nagyítási expozíció',
    ['p.enlarger.print_exposure.tip'] = 'Expozíciós idő a virtuális nagyítóban: nagyobb = sötétebb kép '
        .. '(negatívnál). Ez a fő fényerő-szabályzó.',
    ['p.enlarger.print_exposure_compensation'] = 'Automatikus nagyítási kompenzáció',
    ['p.enlarger.print_exposure_compensation.tip'] = 'A labor-nagyítógéphez hasonlóan automatikusan igazítja a '
        .. 'nagyítási expozíciót a gép expozíciójához. Kikapcsolva a gép expozíció a fényerőt is változtatja.',
    ['p.enlarger.y_filter_shift'] = 'Nagyító Y szűrő (CC)',
    ['p.enlarger.y_filter_shift.tip'] = 'A színes nagyító sárga szűrője, Kodak CC egységben. A kép kék/sárga '
        .. 'egyensúlyát állítja (színkorrekció, mint a sötétkamrában).',
    ['p.enlarger.m_filter_shift'] = 'Nagyító M szűrő (CC)',
    ['p.enlarger.m_filter_shift.tip'] = 'A színes nagyító bíbor szűrője, Kodak CC egységben. A kép zöld/bíbor '
        .. 'egyensúlyát állítja.',
    ['p.enlarger.preflash_exposure'] = 'Előexponálás',
    ['p.enlarger.preflash_exposure.tip'] = 'A papír előzetes, egyenletes megvilágítása: csökkenti a kontrasztot, '
        .. 'és visszahozza a részleteket a világos részekben. Kis érték (0,01–0,05) elég.',
    ['p.print_render.density_curves_morph.active'] = 'Papírgörbék alakítása',
    ['p.print_render.density_curves_morph.active.tip'] = 'Bekapcsolja a papír denzitásgörbéinek átalakítását a '
        .. 'lenti papír gamma szorzóval.',
    ['p.print_render.density_curves_morph.gamma_factor'] = 'Papír gamma szorzó',
    ['p.print_render.density_curves_morph.gamma_factor.tip'] = 'Papírkontraszt, ha a papírgörbék alakítása be van '
        .. 'kapcsolva: 1 alatt lágyabb, 1 felett keményebb kép.',
    ['p.film_render.grain.active'] = 'Szemcse',
    ['p.film_render.grain.active.tip'] = 'Fizikailag szimulált filmszemcse hozzáadása a negatívhoz.',
    ['p.film_render.grain.sublayers_active'] = 'Rétegenkénti szemcse',
    ['p.film_render.grain.sublayers_active.tip'] = 'A szemcsét minden színréteg alrétegeiben külön szimulálja: '
        .. 'valósághűbb, színes szemcseszerkezet.',
    ['p.film_render.grain.agx_particle_area_um2'] = 'Kristályméret (µm²)',
    ['p.film_render.grain.agx_particle_area_um2.tip'] = 'Az ezüst-halogenid kristályok mérete, az ISO-val függ össze: '
        .. 'kb. 0,1 ISO 100–200-nál, 0,4 ISO 400-nál. Nagyobb = durvább, erősebb szemcse.',
    ['p.film_render.grain.blur'] = 'Szemcse lágyítás',
    ['p.film_render.grain.blur.tip'] = 'A szemcse lágyítása pixelben: nagy felbontásnál kb. 0,8–0,9, kis képeknél '
        .. '0,6-ig csökkentsd.',
    ['p.film_render.grain.blur_dye_clouds_um'] = 'Festékfelhő lágyítás (µm)',
    ['p.film_render.grain.blur_dye_clouds_um.tip'] = 'Az egyes szemcsék körüli lágy festékfelhők mérete; nagy '
        .. 'nagyításnál számít.',
    ['p.film_render.grain.n_sub_layers'] = 'Alrétegek',
    ['p.film_render.grain.n_sub_layers.tip'] = 'Szemcse-alrétegek száma színrétegenként (1–3). Több = finomabb, '
        .. 'simább szemcse, de lassabb.',
    ['p.film_render.halation.active'] = 'Halation és szórás',
    ['p.film_render.halation.active.tip'] = 'Halation (vöröses fénykör az erős fények körül, a filmhordozóról '
        .. 'visszavert fény) és fényszórás az emulzióban.',
    ['p.film_render.halation.halation_amount'] = 'Halation erőssége',
    ['p.film_render.halation.halation_amount.tip'] = 'A halation fénykör erőssége (1 = a film fizikai alapértéke).',
    ['p.film_render.halation.halation_spatial_scale'] = 'Halation mérete',
    ['p.film_render.halation.halation_spatial_scale.tip'] = 'A halation fénykör sugara (1 = fizikai alapérték).',
    ['p.film_render.halation.scatter_amount'] = 'Szórás erőssége',
    ['p.film_render.halation.scatter_amount.tip'] = 'Fényszórás az emulzióban: lágyítja a finom részleteket '
        .. '(1 = teljes fizikai szórás, 0 = nincs).',
    ['p.film_render.halation.scatter_spatial_scale'] = 'Szórás mérete',
    ['p.film_render.halation.scatter_spatial_scale.tip'] = 'Az emulzión belüli szórás sugara (1 = fizikai alapérték).',
    ['p.film_render.halation.boost_ev'] = 'Csúcsfény erősítés (EV)',
    ['p.film_render.halation.boost_ev.tip'] = 'Visszaállítja a beégett csúcsfények energiáját (fényértékben), így a '
        .. 'lámpák és a nap erősebb halationt adnak. 0 = kikapcsolva.',
    ['p.film_render.halation.protect_ev'] = 'Erősítés védelem (EV)',
    ['p.film_render.halation.protect_ev.tip'] = 'A középszürke felett eddig a fényértékig nem erősít.',
    ['p.film_render.halation.boost_range'] = 'Erősítés átmenete',
    ['p.film_render.halation.boost_range.tip'] = 'Milyen gyorsan lép be a csúcsfény erősítés (0–1).',
    ['p.film_render.glare.active'] = 'Film szórt fény',
    ['p.film_render.glare.active.tip'] = 'Szórt fény a gépben/filmen: kissé megemeli és fátyolossá teszi az árnyékokat.',
    ['p.film_render.glare.percent'] = 'Film szórt fény (%)',
    ['p.film_render.glare.percent.tip'] = 'A film szórt fényének mennyisége százalékban.',
    ['p.print_render.glare.active'] = 'Papír szórt fény',
    ['p.print_render.glare.active.tip'] = 'A papír felületi tükröződése: korlátozza a legmélyebb feketéket.',
    ['p.print_render.glare.percent'] = 'Papír szórt fény (%)',
    ['p.print_render.glare.percent.tip'] = 'A papír szórt fényének mennyisége százalékban (jellemzően 0,1–0,25).',
    ['p.film_render.dir_couplers.active'] = 'DIR csatolók',
    ['p.film_render.dir_couplers.active.tip'] = 'Kémiai gátlás a színrétegek között: ebből fakad a filmre jellemző '
        .. 'telítettség és kontúrhatás.',
    ['p.film_render.dir_couplers.amount'] = 'DIR csatolók erőssége',
    ['p.film_render.dir_couplers.amount.tip'] = 'A DIR gátlás erőssége (1 = a film alapértéke). Nagyobb = '
        .. 'telítettebb színek.',
    ['p.camera.diffusion_filter.active'] = 'Diffúziós szűrő (gép)',
    ['p.camera.diffusion_filter.active.tip'] = 'Diffúziós szűrő (Pro-Mist család) az objektíven: lágy fénylés a '
        .. 'csúcsfények körül.',
    ['p.camera.diffusion_filter.filter_family'] = 'Szűrő típusa (gép)',
    ['p.camera.diffusion_filter.filter_family.tip'] = 'A diffúziós szűrő típusa; mindegyiknek saját fényléskarakter '
        .. 'és szín jár.',
    ['p.camera.diffusion_filter.strength'] = 'Szűrő erőssége (gép)',
    ['p.camera.diffusion_filter.strength.tip'] = 'A diffúzió erőssége (mint az 1/8, 1/4, 1/2 szűrőfokozatok).',
    ['p.camera.diffusion_filter.halo_warmth'] = 'Fénylés melegsége (gép)',
    ['p.camera.diffusion_filter.halo_warmth.tip'] = 'A fénylés színe: + melegebb, − hidegebb (a szűrőtípus saját '
        .. 'melegségéhez adódik).',
    ['p.enlarger.diffusion_filter.active'] = 'Diffúziós szűrő (nagyító)',
    ['p.enlarger.diffusion_filter.active.tip'] = 'Diffúziós szűrő a nagyító objektívje alatt: a fénylés a csúcsfények '
        .. 'helyett az árnyékokból terül szét.',
    ['p.enlarger.diffusion_filter.filter_family'] = 'Szűrő típusa (nagyító)',
    ['p.enlarger.diffusion_filter.filter_family.tip'] = 'A nagyító diffúziós szűrőjének típusa.',
    ['p.enlarger.diffusion_filter.strength'] = 'Szűrő erőssége (nagyító)',
    ['p.enlarger.diffusion_filter.strength.tip'] = 'A nagyító diffúziójának erőssége.',
    ['p.camera.lens_blur_um'] = 'Objektív életlenség (µm)',
    ['p.camera.lens_blur_um.tip'] = 'A gép objektívjének szimulált lágysága a filmen: tipikus objektívnél kb. 5 µm, '
        .. 'nagyon éles objektívnél 2–4 µm. 0 = a digitális élesség marad.',
    ['p.enlarger.lens_blur'] = 'Nagyító életlenség',
    ['p.enlarger.lens_blur.tip'] = 'A nagyító objektívjének lágysága pixelben.',
    ['p.scanner.lens_blur'] = 'Szkenner életlenség',
    ['p.scanner.lens_blur.tip'] = 'A szkenner lágysága pixelben.',
    ['p.scanner.white_correction'] = 'Szkenner fehérpont korrekció',
    ['p.scanner.white_correction.tip'] = 'Úgy nyújtja a szkennelt képet, hogy a papírfehér tiszta fehér legyen.',
    ['p.scanner.black_correction'] = 'Szkenner feketepont korrekció',
    ['p.scanner.black_correction.tip'] = 'Úgy nyújtja a szkennelt képet, hogy a legmélyebb fekete tiszta fekete legyen.',

    ['preset.import'] = 'Importálás…',
    ['preset.import.title'] = 'spektrafilm preset importálása',
    ['preset.export'] = 'Exportálás…',
    ['preset.export.title'] = 'spektrafilm preset exportálása',
    ['preset.err.read'] = 'Nem sikerült beolvasni a preset fájlt:\n\n%s',
    ['preset.err.bad'] = 'A preset fájlt nem sikerült importálni: %s',
    ['preset.err.write'] = 'Nem sikerült kiírni a preset fájlt:\n\n%s',
    ['preset.err.noSelection'] = 'Előbb válassz egy elmentett presetet (vagy mentsd el a jelenlegi beállításokat egy néven).',
    ['preset.imported'] = 'Preset importálva: %s',
    ['preset.exported'] = 'Preset exportálva ide:\n%s',

    ['tab.output'] = 'Kimenet',
    ['g.outputMode'] = 'Kimeneti mappa:',
    ['g.outputMode.tip'] = 'Ide kerül a renderelt TIFF és a recept-oldalkártyája.',
    ['g.output.original'] = 'Az eredeti mellé',
    ['g.output.subfolder'] = 'Almappa az eredeti mellé',
    ['g.output.custom'] = 'Saját mappa',
    ['g.outputSubfolder'] = 'Almappa neve:',
    ['g.outputSubfolder.tip'] = 'Az eredeti fotó mappájában létrehozott relatív mappa (alapértelmezés: spektrafilm).',
    ['g.outputCustom'] = 'Mappa:',
    ['g.outputCustom.tip'] = 'A kimeneti mappa abszolút útvonala. Írd be, vagy használd a Tallózás gombot.',
    ['g.outputBrowse'] = 'Tallózás…',
    ['g.outputBrowse.tip'] = 'Válaszd ki a kimeneti mappát.',
    ['g.outputBrowse.title'] = 'spektrafilm kimeneti mappa kiválasztása',
    ['g.exportJpeg'] = 'JPEG másolat exportálása is',
    ['g.exportJpeg.tip'] = 'A render után a Lightroom egy teljes méretű sRGB JPEG másolatot exportál a TIFF mellé. A TIFF marad a master.',
    ['g.replacePrev'] = 'A kijelölt render cseréje',
    ['g.replacePrev.tip'] = 'Újrarendereléskor a kijelölt rendert írja felül, ugyanazzal a katalóguselemmel (nem készül -1, -2 másolat). Kikapcsolva megtartja, és új verziót készít.',
    ['g.recipeNote'] = 'Minden render mellé készül egy .sfrecipe.json fájl; ebből az újrarenderelés akkor is vissza tudja olvasni a kinézetet, ha a katalógus plugin-metaadatai elvesznek.',

    ['pv.before'] = 'Eredeti',
    ['pv.after'] = 'Eredmény',
    ['pv.compare'] = 'A/B összehasonlítás',
    ['pv.compare.tip'] = 'Az eredeti és a szimulált eredmény megjelenítése egymás mellett.',
    ['pv.zoom'] = 'Nagyítás:',
    ['pv.zoom.tip'] = 'Az elkészült előnézet nagyítása. A Teljes kép a teljes keretet mutatja, a 1:1 a '
        .. 'renderelt előnézetet valódi képpontokon (480 vagy 1440 px, az Előnézet minőségétől függően). '
        .. 'A nagyítás körülvágja a kész előnézetet, és nem renderel újra; nagyobb részlethez válaszd a Részletes minőséget.',
    ['pv.zoom.fit'] = 'Teljes kép',
    ['pv.zoom.one'] = '1:1',
    ['pv.zoom.2'] = '2×',
    ['pv.zoom.3'] = '3×',
    ['pv.zoom.4'] = '4×',
    ['pv.zoom.minus.tip'] = 'Kicsinyítés az előző nagyítási fokozatra.',
    ['pv.zoom.plus.tip'] = 'Nagyítás a következő nagyítási fokozatra.',
    ['pv.pan.left.tip'] = 'A nagyított részlet megjelenítése balra.',
    ['pv.pan.right.tip'] = 'A nagyított részlet megjelenítése jobbra.',
    ['pv.pan.up.tip'] = 'A nagyított részlet megjelenítése fel.',
    ['pv.pan.down.tip'] = 'A nagyított részlet megjelenítése le.',
    ['pv.center'] = 'Középre',
    ['pv.center.tip'] = 'A nagyított részlet visszaigazítása a közepére.',
    ['pv.sync'] = 'Navigáció szinkronizálása',
    ['pv.sync.tip'] = 'Az Eredeti és az Eredmény azonos helyen és nagyításban marad. '
        .. 'Kikapcsolva csak az Eredmény mozog.',
    ['pv.quality'] = 'Előnézet minősége:',
    ['pv.quality.tip'] = 'A renderelt előnézet felbontása. A Gyors (480 px) az alapbeállítás, és gyors marad. '
        .. 'A Részletes (1440 px) kilencszer annyi képpontot renderel, így nagyítva élesebb marad a részlet, '
        .. 'de tovább tart és több memóriát használ. Váltás után az előnézet újrarenderelődik.',
    ['pv.quality.fast'] = 'Gyors (480 px)',
    ['pv.quality.detailed'] = 'Részletes (1440 px)',

    ['preflight.title'] = '%d fotó renderelése?',
    ['preflight.body'] = 'Becsült kimeneti méret: %s\nBecsült idő: %s\nSzabad lemezterület: %s',
    ['preflight.unknown'] = 'ismeretlen',
    ['preflight.timeRange'] = 'kb. %d–%d perc (durva becslés)',
    ['preflight.unknownCount'] = '%d fotó mérete ismeretlen, ezért nem szerepel a becslésben.',
    ['preflight.lowSpace'] = 'FIGYELEM: a becsült kimenet nagyobb, mint a szabad lemezterület.',
    ['preflight.go'] = 'Renderelés',

    ['r.notFinished'] = '%s: nem készült el (a motor leállt, mielőtt erre a fotóra került volna sor).',
    ['r.outputDirFailed'] = 'Nem sikerült létrehozni a kimeneti mappát: %s',
    ['r.replaceFailed'] = 'Nem sikerült felülírni az előző rendert (%s): %s',
    ['r.recipeFailed'] = 'Nem sikerült kiírni a receptfájlt a következő mellé (%s): %s',
    ['r.jpegExporting'] = 'JPEG másolatok exportálása…',
    ['r.jpegDone'] = '%d JPEG másolat exportálva.',
    ['r.jpegFailed'] = 'A JPEG export nem sikerült (%s): %s',
    ['r.retry.title'] = 'Néhány fotó nem készült el',
    ['r.retry.msg'] = '%d fotó sikertelen vagy nem fejeződött be. Újrapróbálod őket ugyanazokkal a beállításokkal?',
    ['r.retry.ok'] = 'Újrapróbálás',
    ['r.close'] = 'Bezárás',

    ['samples.title'] = 'spektrafilm – Mintaképek készítése',
    ['samples.verb'] = 'Generálás',
    ['samples.intro'] = 'Mintaképkártya ehhez: %s. Pipáld ki a filmeket; minden csempe ugyanazt a fotót mutatja '
        .. 'az adott filmmel és annak ajánlott papírjával szimulálva.',
    ['samples.firstOnly'] = 'Csak az első kijelölt fotó kerül felhasználásra.',
    ['samples.all'] = 'Összes',
    ['samples.all.tip'] = 'Minden film bepipálása a listában.',
    ['samples.none'] = 'Egyik sem',
    ['samples.none.tip'] = 'Minden film kipipálásának törlése.',
    ['samples.film.tip'] = 'A film felvétele a mintaképkártyára (alapbeállításokkal, a film ajánlott papírjával).',
    ['samples.original'] = 'Az eredeti is (film nélkül)',
    ['samples.original.tip'] = 'Referenciacsempe: a fotó úgy, ahogy a Lightroom rendereli, filmszimuláció nélkül.',
    ['samples.originalLabel'] = 'Eredeti (film nélkül)',
    ['samples.size'] = 'Csempe mérete:',
    ['samples.size.tip'] = 'Minden csempe hosszabb éle pixelben. A nagyobb csempén jobban látszik a szemcse és a részletek, '
        .. 'de lassabban készül.',
    ['samples.note'] = 'Az eredeti mellé menti <név>_samples.jpg néven. Kis méretű összehasonlítás; '
        .. 'a végleges, teljes méretű képhez használd a Render menüpontot.',
    ['samples.noFilms'] = 'Nincsenek elérhető filmprofilok. Előbb futtasd a „spektrafilm: Set up / repair film engine...” menüpontot.',
    ['samples.selectAtLeast'] = 'Pipálj ki legalább egy filmet vagy az „Az eredeti is (film nélkül)” opciót.',
    ['samples.video'] = 'Videó nem használható mintához. Válassz helyette fotót.',
    ['samples.progress'] = 'spektrafilm mintaképek',
    ['samples.exporting'] = 'A Lightroom-render előkészítése...',
    ['samples.running'] = '%d minta generálása...',
    ['samples.exportFailed'] = 'Nem sikerült elkészíteni a Lightroom-rendert a mintaképkártyához:\n%s',
    ['samples.cancelled'] = 'A mintakép generálása megszakítva.',
    ['samples.failed'] = 'Nem sikerült a mintakép generálása',
    ['samples.exitCode'] = 'Kilépési kód: %s\n\n%s',
    ['samples.failedGeneric'] = 'A motor hibaüzenet nélkül állt le.',
    ['samples.partial'] = 'A mintakép elkészült, de néhány film nem sikerült',
    ['samples.doneTitle'] = 'A mintakép elkészült',
    ['samples.done'] = 'Mintakép mentve:\n%s\n\n%d × %d pixel',
    ['samples.show'] = 'Megjelenítés mappában',
    ['samples.close'] = 'Bezárás',

    ['support.title'] = 'spektrafilm támogatási csomag',
    ['support.done'] = 'A támogatási csomag elkészült:\n%s',
    ['support.folderOnly'] = 'A zip nem készült el (%s). Az összegyűjtött fájlok itt vannak:\n%s',
    ['support.failed'] = 'Nem sikerült létrehozni a támogatási csomagot: %s',
}

I18n.strings = S

function I18n.lang()
    local v = LrPrefs.prefsForPlugin().uiLanguage
    if S[v] then return v end
    return 'en'
end

function I18n.setLang(v)
    LrPrefs.prefsForPlugin().uiLanguage = S[v] and v or 'en'
end

-- Translate in an explicit language (used for live switching in the welcome window).
function I18n.tIn(lang, key, ...)
    local s = (S[lang] or S.en)[key] or S.en[key] or key
    if select('#', ...) > 0 then return string.format(s, ...) end
    return s
end

function I18n.t(key, ...)
    return I18n.tIn(I18n.lang(), key, ...)
end

return I18n

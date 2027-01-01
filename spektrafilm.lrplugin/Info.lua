return {
    LrSdkVersion = 10.0,
    LrSdkMinimumVersion = 6.0,
    LrToolkitIdentifier = 'io.github.spektrafilm.lrplugin',
    LrPluginName = 'spektrafilm',
    LrPluginInfoUrl = 'https://github.com/andreavolpato/spektrafilm',

    LrPluginInfoProvider = 'PluginInfoProvider.lua',
    LrMetadataProvider = 'MetadataProvider.lua',

    LrLibraryMenuItems = {
        { title = 'spektrafilm: Render film simulation...', file = 'MenuRender.lua' },
        { title = 'spektrafilm: Render with last settings', file = 'MenuRenderLast.lua' },
        { title = 'spektrafilm: Re-render with changed settings...', file = 'MenuRerender.lua' },
        { title = 'spektrafilm: Rendered photos...', file = 'MenuRenderHistory.lua' },
        { title = 'spektrafilm: Generate samples...', file = 'MenuSamples.lua' },
        { title = 'spektrafilm: Build creative profile (live preview)...', file = 'MenuProfile.lua' },
        { title = 'spektrafilm: Film Explorer', file = 'MenuFilmExplorer.lua' },
        { title = 'spektrafilm: Set up / repair film engine...', file = 'MenuSetup.lua' },
        { title = 'spektrafilm: Create support bundle...', file = 'MenuSupport.lua' },
    },
    LrExportMenuItems = {
        { title = 'spektrafilm: Render film simulation...', file = 'MenuRender.lua' },
        { title = 'spektrafilm: Render with last settings', file = 'MenuRenderLast.lua' },
        { title = 'spektrafilm: Re-render with changed settings...', file = 'MenuRerender.lua' },
        { title = 'spektrafilm: Generate samples...', file = 'MenuSamples.lua' },
        { title = 'spektrafilm: Build creative profile (live preview)...', file = 'MenuProfile.lua' },
    },

    VERSION = { major = 0, minor = 5, revision = 0, build = 0 },
}

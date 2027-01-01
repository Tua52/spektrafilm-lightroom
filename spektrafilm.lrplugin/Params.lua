--[[ Parameter definitions shared by the render and profile dialogs.

Each entry maps a dialog control onto a dotted spektrafilm parameter path.
Only values that differ from `default` are sent to the bridge as overrides,
so spektrafilm's own (possibly profile specific) defaults stay in charge.
Defaults mirror spektrafilm 0.3.4 `RuntimePhotoParams`.
]]

local LrPrefs = import 'LrPrefs'
local I18n = require 'I18n'
local JSON = require 'JSON'

local Params = {}

local DIFFUSION_FAMILIES = {
    { title = 'Black Pro-Mist', value = 'black_pro_mist' },
    { title = 'Pro-Mist', value = 'pro_mist' },
    { title = 'Glimmerglass', value = 'glimmerglass' },
    { title = 'CineBloom', value = 'cinebloom' },
}

-- Titles come from I18n ('ae.<value>').
local AE_METHODS = {
    { titleKey = 'ae.center_weighted', value = 'center_weighted' },
    { titleKey = 'ae.matrix', value = 'matrix' },
    { titleKey = 'ae.multi_zone', value = 'multi_zone' },
    { titleKey = 'ae.partial', value = 'partial' },
    { titleKey = 'ae.highlight_weighted', value = 'highlight_weighted' },
    { titleKey = 'ae.median', value = 'median' },
    { titleKey = 'ae.average', value = 'average' },
}

-- kind: 'number' | 'bool' | 'choice'; lut = usable in creative profiles.
-- Label and tooltip: I18n keys 'p.<path>' and 'p.<path>.tip'.
Params.defs = {
    -- Exposure & print
    { tab = 'exposure', path = 'camera.exposure_compensation_ev', kind = 'number',
      min = -5, max = 5, default = 0, digits = 2, lut = true },
    { tab = 'exposure', path = 'camera.auto_exposure_method', kind = 'choice',
      items = AE_METHODS, default = 'center_weighted' },
    { tab = 'exposure', path = 'camera.film_format_mm', kind = 'number',
      min = 8, max = 120, default = 35, digits = 0 },
    { tab = 'exposure', path = 'film_render.density_curve_gamma', kind = 'number',
      min = 0.5, max = 2, default = 1, digits = 2, lut = true },
    { tab = 'exposure', path = 'enlarger.print_exposure', kind = 'number',
      min = 0.2, max = 3, default = 1, digits = 2, lut = true },
    { tab = 'exposure', path = 'enlarger.print_exposure_compensation', kind = 'bool',
      default = true, lut = true },
    { tab = 'exposure', path = 'enlarger.y_filter_shift', kind = 'number',
      min = -50, max = 50, default = 0, digits = 1, lut = true },
    { tab = 'exposure', path = 'enlarger.m_filter_shift', kind = 'number',
      min = -50, max = 50, default = 0, digits = 1, lut = true },
    { tab = 'exposure', path = 'enlarger.preflash_exposure', kind = 'number',
      min = 0, max = 0.2, default = 0, digits = 3, lut = true },
    { tab = 'exposure', path = 'print_render.density_curves_morph.active', kind = 'bool',
      default = false, lut = true },
    { tab = 'exposure', path = 'print_render.density_curves_morph.gamma_factor',
      kind = 'number', min = 0.5, max = 2, default = 1, digits = 2, lut = true },

    -- Grain
    { tab = 'grain', path = 'film_render.grain.active', kind = 'bool', default = true },
    { tab = 'grain', path = 'film_render.grain.sublayers_active', kind = 'bool', default = true },
    { tab = 'grain', path = 'film_render.grain.agx_particle_area_um2', kind = 'number',
      min = 0.02, max = 2, default = 0.2, digits = 3 },
    { tab = 'grain', path = 'film_render.grain.blur', kind = 'number',
      min = 0, max = 3, default = 0.65, digits = 2 },
    { tab = 'grain', path = 'film_render.grain.blur_dye_clouds_um', kind = 'number',
      min = 0, max = 5, default = 1, digits = 2 },
    { tab = 'grain', path = 'film_render.grain.n_sub_layers', kind = 'number',
      min = 1, max = 3, default = 1, digits = 0, integer = true },

    -- Halation & glare
    { tab = 'halation', path = 'film_render.halation.active', kind = 'bool', default = true },
    { tab = 'halation', path = 'film_render.halation.halation_amount', kind = 'number',
      min = 0, max = 5, default = 1, digits = 2 },
    { tab = 'halation', path = 'film_render.halation.halation_spatial_scale', kind = 'number',
      min = 0.1, max = 5, default = 1, digits = 2 },
    { tab = 'halation', path = 'film_render.halation.scatter_amount', kind = 'number',
      min = 0, max = 5, default = 1, digits = 2 },
    { tab = 'halation', path = 'film_render.halation.scatter_spatial_scale', kind = 'number',
      min = 0.1, max = 5, default = 1, digits = 2 },
    { tab = 'halation', path = 'film_render.halation.boost_ev', kind = 'number',
      min = 0, max = 8, default = 0, digits = 2 },
    { tab = 'halation', path = 'film_render.halation.protect_ev', kind = 'number',
      min = 0, max = 8, default = 4, digits = 2 },
    { tab = 'halation', path = 'film_render.halation.boost_range', kind = 'number',
      min = 0, max = 1, default = 0.3, digits = 2 },
    { tab = 'halation', path = 'film_render.glare.active', kind = 'bool', default = true },
    { tab = 'halation', path = 'film_render.glare.percent', kind = 'number',
      min = 0, max = 0.5, default = 0.03, digits = 3 },
    { tab = 'halation', path = 'print_render.glare.active', kind = 'bool', default = true },
    { tab = 'halation', path = 'print_render.glare.percent', kind = 'number',
      min = 0, max = 0.5, default = 0.03, digits = 3 },

    -- Optics & chemistry
    { tab = 'optics', path = 'film_render.dir_couplers.active', kind = 'bool', default = true,
      lut = true },
    { tab = 'optics', path = 'film_render.dir_couplers.amount', kind = 'number',
      min = 0, max = 2, default = 1, digits = 2, lut = true },
    { tab = 'optics', path = 'camera.diffusion_filter.active', kind = 'bool', default = false },
    { tab = 'optics', path = 'camera.diffusion_filter.filter_family', kind = 'choice',
      items = DIFFUSION_FAMILIES, default = 'black_pro_mist' },
    { tab = 'optics', path = 'camera.diffusion_filter.strength', kind = 'number',
      min = 0, max = 2, default = 0.5, digits = 2 },
    { tab = 'optics', path = 'camera.diffusion_filter.halo_warmth', kind = 'number',
      min = -1, max = 1, default = 0, digits = 2 },
    { tab = 'optics', path = 'enlarger.diffusion_filter.active', kind = 'bool', default = false },
    { tab = 'optics', path = 'enlarger.diffusion_filter.filter_family', kind = 'choice',
      items = DIFFUSION_FAMILIES, default = 'black_pro_mist' },
    { tab = 'optics', path = 'enlarger.diffusion_filter.strength', kind = 'number',
      min = 0, max = 2, default = 0.5, digits = 2 },
    { tab = 'optics', path = 'camera.lens_blur_um', kind = 'number',
      min = 0, max = 20, default = 0, digits = 2 },
    { tab = 'optics', path = 'enlarger.lens_blur', kind = 'number',
      min = 0, max = 5, default = 0, digits = 2 },
    { tab = 'optics', path = 'scanner.lens_blur', kind = 'number',
      min = 0, max = 5, default = 0, digits = 2 },
    { tab = 'optics', path = 'scanner.white_correction', kind = 'bool', default = false },
    { tab = 'optics', path = 'scanner.black_correction', kind = 'bool', default = false },
}

Params.tabs = {
    { id = 'exposure', titleKey = 'tab.exposure' },
    { id = 'grain', titleKey = 'tab.grain' },
    { id = 'halation', titleKey = 'tab.halation' },
    { id = 'optics', titleKey = 'tab.optics' },
}

function Params.key(def) return 'p_' .. def.path:gsub('%.', '__') end

function Params.label(def) return I18n.t('p.' .. def.path) end

function Params.tooltip(def) return I18n.t('p.' .. def.path .. '.tip') end

-- Popup items in the current language.
function Params.items(def)
    local out = {}
    for i, it in ipairs(def.items or {}) do
        out[i] = { title = it.titleKey and I18n.t(it.titleKey) or it.title, value = it.value }
    end
    return out
end

Params.defaultSettings = {
    film = 'kodak_portra_400',
    print = '',
    inputMode = 'tiff',
    inputTransform = 'adobe_inverse',
    autoExposure = 'auto',
    outputColorSpace = 'ProPhoto RGB',
    scale = 1,
    stack = true,
    rawWhiteBalance = 'as_shot',
    rawLensCorrection = false,
    advanced = '',
    -- Output options. These are deliberately NOT saved into presets or recipe files.
    outputMode = 'original',
    outputSubfolder = 'spektrafilm',
    outputCustomFolder = '',
    exportJpeg = false,
    -- Render priority for large-radius effects: quality (never downscale for speed),
    -- balanced (downscale only to at least 50% of the requested size) or speed.
    renderProfile = 'balanced',
    -- Re-render: overwrite the selected render instead of creating another copy.
    rerenderReplace = true,
}

-- Keys that describe the local output destination/workflow rather than the look.
-- They must not travel inside shareable presets or recipe sidecars.
Params.OUTPUT_KEYS = {
    outputMode = true, outputSubfolder = true, outputCustomFolder = true,
    exportJpeg = true, renderProfile = true, rerenderReplace = true,
}

-- Copy settings into an LrBinding property table.
function Params.toProps(props, settings)
    for k, v in pairs(Params.defaultSettings) do
        local val = settings[k]
        if val == nil then val = v end
        props[k] = val
    end
    local values = settings.values or {}
    for _, d in ipairs(Params.defs) do
        local v = values[d.path]
        if v == nil then v = d.default end
        props[Params.key(d)] = v
    end
end

local function changed(d, v)
    if v == nil then return false end
    if d.kind == 'number' then return math.abs((tonumber(v) or d.default) - d.default) > 1e-9 end
    return v ~= d.default
end

-- Read settings back from a property table.
function Params.fromProps(props)
    local s = { values = {} }
    for k in pairs(Params.defaultSettings) do s[k] = props[k] end
    for _, d in ipairs(Params.defs) do
        local v = props[Params.key(d)]
        if d.kind == 'number' then
            v = tonumber(v) or d.default
            if d.integer then v = math.floor(v + 0.5) end
        end
        if changed(d, v) then s.values[d.path] = v end
    end
    return s
end

-- Build the bridge parameter spec. lutOnly limits to per-pixel parameters.
function Params.spec(settings, lutOnly)
    local overrides = JSON.object({})
    for _, d in ipairs(Params.defs) do
        local v = (settings.values or {})[d.path]
        if v ~= nil and (not lutOnly or d.lut) then overrides[d.path] = v end
    end
    return {
        film = settings.film,
        print = (settings.print ~= '' and settings.print) or JSON.null,
        overrides = overrides,
        advanced = settings.advanced or '',
    }
end

-- A shallow/deep copy of settings without the local output destination options.
function Params.presetSettings(settings)
    local out = {}
    for k, v in pairs(settings or {}) do
        if not Params.OUTPUT_KEYS[k] then
            if k == 'values' and type(v) == 'table' then
                local values = {}
                for p, pv in pairs(v) do values[p] = pv end
                out[k] = values
            else
                out[k] = v
            end
        end
    end
    return out
end

function Params.presetFromProps(props)
    return Params.presetSettings(Params.fromProps(props))
end

local function trim(s)
    return (tostring(s or ''):gsub('^%s+', ''):gsub('%s+$', ''))
end

--[[ Validate and normalise settings read from a preset or recipe file.
     Only known parameters are kept; bad types/unknown choices are rejected so a
     malformed file cannot break the dialog. Returns settings, nil or nil, reason. ]]
function Params.sanitizeSettings(raw)
    if type(raw) ~= 'table' then return nil, 'settings is not an object' end
    local s = { values = {} }
    for k, default in pairs(Params.defaultSettings) do
        local v = raw[k]
        if v ~= nil then
            if type(v) ~= type(default) then
                return nil, 'invalid value for "' .. k .. '"'
            end
            s[k] = v
        end
    end
    if type(s.film) ~= 'string' or trim(s.film) == '' then
        return nil, 'missing film'
    end
    s.film = trim(s.film)
    if s.print == nil then s.print = '' end
    if s.advanced == nil then s.advanced = '' end
    local modes = { original = true, subfolder = true, custom = true }
    if s.outputMode and not modes[s.outputMode] then
        return nil, 'invalid value for "outputMode"'
    end
    if s.scale and (s.scale <= 0 or s.scale > 1) then
        return nil, 'invalid value for "scale"'
    end
    local profiles = { quality = true, balanced = true, speed = true }
    if s.renderProfile and not profiles[s.renderProfile] then
        return nil, 'invalid value for "renderProfile"'
    end
    if raw.values ~= nil and type(raw.values) ~= 'table' then
        return nil, '"values" is not an object'
    end
    for _, d in ipairs(Params.defs) do
        local v
        if type(raw.values) == 'table' then v = raw.values[d.path] end
        if v ~= nil then
            if d.kind == 'number' then
                if type(v) ~= 'number' or v ~= v then
                    return nil, 'invalid value for "' .. d.path .. '"'
                end
                if v < d.min or v > d.max then
                    return nil, 'out of range: "' .. d.path .. '"'
                end
                if d.integer then v = math.floor(v + 0.5) end
                s.values[d.path] = v
            elseif d.kind == 'bool' then
                if type(v) ~= 'boolean' then
                    return nil, 'invalid value for "' .. d.path .. '"'
                end
                s.values[d.path] = v
            else
                local found = false
                for _, item in ipairs(d.items or {}) do
                    if item.value == v then found = true break end
                end
                if not found then return nil, 'invalid choice: "' .. d.path .. '"' end
                s.values[d.path] = v
            end
        end
    end
    return s
end

-- Spec for one render job: adds auto exposure (default: on for RAW input) and the output size.
function Params.jobSpec(settings, useRaw)
    local spec = Params.spec(settings, false)
    local ov = JSON.object({})
    for k, v in pairs(spec.overrides) do ov[k] = v end
    local ae = settings.autoExposure or 'auto'
    if ae == 'auto' then ov['camera.auto_exposure'] = useRaw else ov['camera.auto_exposure'] = (ae == 'on') end
    if settings.scale and settings.scale < 1 then ov['io.upscale_factor'] = settings.scale end
    spec.overrides = ov
    return spec
end

-- Persistence ---------------------------------------------------------------------

function Params.load(key)
    local prefs = LrPrefs.prefsForPlugin()
    local raw = prefs[key or 'lastSettings']
    if raw then
        local ok, s = pcall(JSON.decode, raw)
        if ok and type(s) == 'table' then return s end
    end
    return { values = {} }
end

function Params.save(settings, key)
    LrPrefs.prefsForPlugin()[key or 'lastSettings'] = JSON.encode(settings)
end

function Params.presets()
    local prefs = LrPrefs.prefsForPlugin()
    local ok, p = pcall(JSON.decode, prefs.presets or '{}')
    if ok and type(p) == 'table' then return p end
    return {}
end

function Params.savePresets(p)
    LrPrefs.prefsForPlugin().presets = JSON.encode(JSON.object(p))
end

function Params.summary(settings)
    local n = 0
    for _ in pairs(settings.values or {}) do n = n + 1 end
    return string.format('%s, %d changed parameter(s)', settings.film or '?', n)
end

return Params

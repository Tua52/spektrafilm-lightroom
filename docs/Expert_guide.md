# spektrafilm for Lightroom Classic: Expert guide

**English** · [Magyar](Expert_utmutato.md)

This English guide is for advanced users, developers, and debuggers. The basics are
covered in the [User guide](User_guide.md), the settings in the
[Settings guide](Settings_guide.md), and the operation of spektrafilm and the plugin in
the [README](../README.md).

Contents:

1. [Architecture in brief](#1-architecture-in-brief)
2. [Runtime, settings, folders](#2-runtime-settings-folders)
3. [spektrafilm version: pinned, local folder, custom source](#3-spektrafilm-version)
4. [Parameters: tabs, Advanced field, list-params](#4-parameters)
5. [Input modes and colour management](#5-input-modes-and-colour-management)
6. [Creative profile baking in detail](#6-creative-profile-baking)
7. [The Python bridge from the command line](#7-the-python-bridge-from-the-command-line)
8. [JSON schemas](#8-json-schemas)
9. [Metadata and Re-render](#9-metadata-and-re-render)
10. [Performance tuning](#10-performance-tuning)
11. [Troubleshooting](#11-troubleshooting)
12. [Development: extending, translating, testing](#12-development)

---

## 1. Architecture in brief

```
LrC Lua plugin ──(jobs.json / spec.json)──► .cmd/.sh wrapper ──► python sfbridge.py <command>
      ▲                                                            │
      ├── progress.json  ◄─────────────────────────────────────────┤  (continuous)
      ├── cancel.flag    ─────────────────────────────────────────►│  (cancellation)
      └── result.json    ◄─────────────────────────────────────────┘  (final result)
```

- `LrTasks.execute` in the Lua SDK only returns an exit code; stdout cannot be read
  reliably. For this reason all data travels through files and is written atomically
  (`*.tmp` → rename).
- The wrapper redirects the complete stdout/stderr output to a log file.
- Every 0.5 s, the Lua side reads `progress.json` and updates Lightroom's progress bar.
  If the user clicks "X", it creates the `cancel.flag` file. Python checks for this
  between images (during rendering) or between profiles (during baking).
- Exit codes: `0` = OK or cancelled, `1` = error, `2` = partial success (some images completed).

| File | Role |
|---|---|
| `Info.lua` | Menus, metadata, and Plug-in Manager provider |
| `Menu*.lua` | Entry points (they start after the welcome window) |
| `Dialogs.lua`, `Params.lua` | UI and parameter definitions |
| `I18n.lua`, `Help.lua`, `Welcome.lua` | Languages, help, first run |
| `RenderTask.lua`, `ProfileTask.lua` | The two workflows |
| `Runtime.lua` | uv/venv installation, process launching, progress, logs |
| `JSON.lua` | Custom JSON encoder/decoder (Lua 5.1) |
| `bridge/spektrafilm_lr_bridge/` | Python side: `cli`, `render`, `adobe_profile`, `color`, `params_map`, `protocol` |

---

## 2. Runtime, settings, folders

| | Windows | macOS |
|---|---|---|
| Data folder (venv, uv, logs) | `%APPDATA%\spektrafilm-lr\` | `~/Library/Application Support/spektrafilm-lr/` |
| Working folders (jobs/progress/result, LR export) | `%TEMP%\spektrafilm-lr\` | `$TMPDIR/spektrafilm-lr/` |
| Profiles | `%APPDATA%\Adobe\CameraRaw\Settings\<group>\` | `~/Library/Application Support/Adobe/CameraRaw/Settings/<group>/` |

**Plugin preferences** (`LrPrefs`; these can be set in the Plug-in Manager):

| Key | Meaning | Default |
|---|---|---|
| `uiLanguage` | `en` or `hu` | `en` |
| `pythonPath` | Custom Python executable; if set, it is used instead of the managed venv | empty (managed venv) |
| `uvPath` | uv executable | auto-detected, installed if needed |
| `spektrafilmSource` | Source of the spektrafilm package to install (see section 3) | bundled engine wheel |
| `bwProfilePack` | Enable the bundled FLX Film Lab black-and-white profile pack | on |
| `welcomeMode` | Welcome window automatic display: `on`, `always` or `off` | `on` |
| `welcomeShown` | Version of the welcome window the user has already seen | – |
| `lastSettings`, `lastProfileSettings`, `presets` | Saved state of the dialogs, JSON | – |

> Running `Setup` deletes the value of `pythonPath` so that the managed venv is used.
> If you use your own Python, do not run Setup. Instead, install into your own environment:
> `pip install -e <spektrafilm>`, and set `pythonPath`.

Bundled profile packs live under `<plugin>/profile-packs/<id>/`. The plug-in passes the
enabled ids to the bridge in the comma-separated `SPEKTRAFILM_LR_PROFILE_PACKS`
environment variable; the bridge reads the profile JSON files directly from the plug-in
folder and does not copy them into the venv. The bundled FLX pack is on by default, so
the variable contains `flx-bw` unless the setting is switched off (a stored `false`).
For a manual bridge invocation, set the variable yourself, for example
`SPEKTRAFILM_LR_PROFILE_PACKS=flx-bw python sfbridge.py list-profiles`.

**Custom Python environment** (e.g. conda):

```powershell
conda create -n sflr python=3.13
conda activate sflr
pip install -e C:\git\spektrafilm
# Plug-in Manager › Python executable: C:\Users\...\envs\sflr\python.exe
```

The bridge has no dependencies of its own beyond spektrafilm. `sfbridge.py` itself adds
the `bridge/` folder to `sys.path`.

The managed environment installs only the bridge's core dependency lock
(`spektrafilm.lrplugin/requirements-core.lock`); the upstream GUI and LUT-creator stack
(PySide6, napari, Pillow, ...) is skipped. A user-selected local folder or custom pip
source keeps the previous behaviour and installs that source with its own dependencies.

---

## 3. spektrafilm version

The plugin can install spektrafilm from three sources (`Runtime.spektrafilmSource()`):

| Mode | `spektrafilmSource` value | When to use |
|---|---|---|
| **Bundled (default)** | empty → engine wheel in `spektrafilm.lrplugin/vendor` | Stable, tested behaviour; no engine download |
| **Local folder** | `-e C:\git\spektrafilm` | Always runs the current code from your own clone (immediately after `git pull`) |
| **Custom pip source** | e.g. `spektrafilm @ git+https://github.com/andreavolpato/spektrafilm@v0.3.5` | A specific tag or commit |

- Select the local folder in the Plug-in Manager with the **Browse spektrafilm folder…**
  button. Validation expects a `pyproject.toml` file and an
  `src/spektrafilm/__init__.py` (or a flat `spektrafilm/__init__.py`) file.
- `-e` is an editable install: the venv only references the folder.
- Reinstalling (Setup › *Reinstall / update*) is only needed if the dependencies
  (`pyproject.toml`) changed, or if you switch to another source.
- The **spektrafilm version** section of the Plug-in Manager, the *Set up / repair film engine*
  message, and the `doctor` output (`spektrafilm_path`) show where the package is
  actually loaded from.

### Offline bundle

`tools/build_offline_bundle.py` builds a self-contained bundle for `macos-arm64`
(core wheels + MLX) or `windows-x64` (core wheels + CUDA/CuPy): the complete wheelhouse,
a standalone CPython 3.13.18, the pinned uv 0.14.0 binary and a manifest with SHA256
digests. Put it at `spektrafilm.lrplugin/offline/<platform>/`, or point the
`offlineBundle` preference (Advanced Configuration › **Offline bundle folder**) at it.
Setup then copies the bundle Python into the plug-in runtime folder and runs uv with
`--offline`, `--no-index` and `--find-links <bundle>/wheels`; it never contacts the
network. A bundle whose engine commit differs from `Runtime.SPEKTRAFILM_COMMIT` is
rejected. Without a bundle, Setup downloads the pinned uv 0.14.0 release archive,
verifies its SHA256 and then uses the normal PyPI path.

**Compatibility:** the plugin uses the following spektrafilm APIs:

- `spektrafilm.init_params(film_profile=…, print_profile=…)`
- `spektrafilm.simulate(image, params)`
- `spektrafilm.utils.io`: `load_image_oiio`, `save_image_oiio`, `read_image_metadata`, `write_image_metadata`
- `spektrafilm.utils.raw_file_processor.load_and_process_raw_file`
- the `info` block of the `data/profiles/*.json` files (list of films and papers)
- the `RuntimePhotoParams` field names: the dotted paths of the 43 UI controls in
  `Params.lua`

Each film profile's recommended paper is the `info.target_print` field in
`data/profiles/<film>.json` (for example `kodak_portra_400` points to
`kodak_portra_endura`, `kodak_vision3_250d` to `kodak_2383`). Slide films have `null`,
because their paper is ignored. The bridge uses this field when the paper is empty or
null (`params_map.resolve_print`), and the render and profile dialogs prefill the paper
popup from it when a film is selected. Other film-specific adjustments (halation
presets from `use`/`antihalation`, DIR-coupler gammas and the Velvia/Provia overrides)
are applied by upstream spektrafilm when it digests the parameters; they are not
separate per-film UI recommendations.

If any of these change upstream:

- a renamed parameter produces an `unknown parameter '…'` error; in that case the path
  in `Params.lua` needs to be fixed;
- a moved module produces an `ImportError` in the `doctor`/render log.

Check after an update:

```powershell
.venv\Scripts\python.exe -m pytest tests -q   # includes: defaults match spektrafilm
```

The `test_param_defs_match_spektrafilm_defaults` test reports if a default changes upstream.

---

## 4. Parameters

### Tabs (43 controls)

| Tab | Paths (abbreviated) | Included in profile? |
|---|---|---|
| Exposure & Print | `camera.exposure_compensation_ev`, `camera.auto_exposure_method`, `camera.film_format_mm`, `film_render.density_curve_gamma`, `enlarger.print_exposure`, `enlarger.print_exposure_compensation`, `enlarger.y_filter_shift`, `enlarger.m_filter_shift`, `enlarger.preflash_exposure`, `print_render.density_curves_morph.{active,gamma_factor}` | yes (except film format and metering method) |
| Grain | `film_render.grain.{active, sublayers_active, agx_particle_area_um2, blur, blur_dye_clouds_um, n_sub_layers}` | no |
| Halation & Glare | `film_render.halation.{active, halation_amount, halation_spatial_scale, scatter_amount, scatter_spatial_scale, boost_ev, protect_ev, boost_range}`, `film_render.glare.{active,percent}`, `print_render.glare.{active,percent}` | no |
| Optics & Chemistry | `film_render.dir_couplers.{active,amount}`, `camera.diffusion_filter.*`, `enlarger.diffusion_filter.*`, `camera.lens_blur_um`, `enlarger.lens_blur`, `scanner.lens_blur`, `scanner.{white,black}_correction` | only the DIR couplers |

- The bridge only receives values that **differ** from the default (`overrides`), so
  spektrafilm's own, profile-dependent defaults remain in effect.
- During profile baking, only parameters marked `lut = true` (per-pixel) are carried over.

### Advanced field

Any `RuntimePhotoParams` leaf field can be specified, one per line or separated by `;`:

```
# comment
film_render.grain.agx_particle_area_um2 = 0.5
film_render.halation.halation_strength = [0.08, 0.02, 0.0]
io.scan_film = true; enlarger.lens_blur = 0.8
settings.rgb_to_raw_method = "hanatos2025"
settings.compute_backend = "cpu"     # or "mlx" / "auto" on the GPU-capable engine
settings.gpu_precision = "float32"
```

Bridge-only options use the `bridge.` prefix. They are accepted in the same field but are
not engine parameters, so they do not appear in `list-params`:

```
bridge.render_profile = quality | balanced | speed
```

The same choice is normally made with the **Render profile** popup on the render dialog's
Output tab (and in the welcome window). `balanced` (the default) uses the whole-image
fallback only if at least half of the requested size remains. `quality` never reduces
resolution for speed and tiles large-margin jobs at full resolution. `speed` uses the
largest whole-image size that fits (down to 10%) and reports the downscale. The Advanced
value overrides the popup and
the `SPEKTRAFILM_LR_LARGE_EFFECT_POLICY` environment variable. The older
`bridge.large_effect_policy` value `auto` is an alias for `speed`, and `tile` for `quality`.

### GPU compute backend

The bundled engine exposes `settings.compute_backend` (`cpu` by default, `mlx` on Apple
Silicon, `cupy` on Windows with an NVIDIA GPU, `auto`, and `cuda` as an alias). In
Lightroom, the **GPU
Acceleration** preference sets `SPEKTRAFILM_LR_GPU=1` or `0` for every bridge call; the
bridge then fills in the detected backend (`mlx` or `cupy`) and
`settings.gpu_precision = float32` unless the job explicitly sets those paths. An explicit
`settings.compute_backend = cpu` therefore forces one render (or its Advanced field) to
the CPU. When running `sfbridge.py` directly, set `SPEKTRAFILM_LR_GPU=1` in the
environment to opt in; without it the bridge keeps the CPU path.

GPU renders skip the bridge's CPU tile threads, memory-based downscaling and batch
worker processes; the engine keeps large frames in row tiles on the device and the
batch reuses one GPU pipeline. If the engine has no compute backend or no GPU backend can
be initialized, `compute.available_backend()` returns none and the render stays on the
CPU. `doctor` reports `compute` and `gpu_supported` (whether Setup should install the MLX
or CUDA extra, named by `gpu_extra` / `compute.extra`: `mlx` on Apple Silicon, `cuda12` on
Windows x86_64 with an NVIDIA GPU). Setup installs MLX from `requirements-gpu.lock` or
`cupy-cuda12x`/`fastrlock` from `requirements-cuda12.lock`; the Windows NVIDIA probe uses
`nvidia-smi` and the CUDA driver API. A manually installed CuPy is still picked up by the
engine's `select_backend`. The fork's CuPy/CUDA path is experimental and less validated
than MLX. GPU arithmetic is float32: the grain/glare random pattern differs and bright
halation edges can differ slightly from the float64 CPU reference.

- Values are parsed as JSON: a number, `true`/`false`, a list, `"text"`. Anything that
  cannot be parsed as JSON is passed through as raw text.
- The type follows the existing default:
  - bool: `true/false/1/0/yes/no`;
  - integer: only integer values are accepted;
  - tuple: a list of the same length is required.
- Values in the Advanced field **override** the settings on the tabs.
- Forbidden roots: `film`, `print`, `taps`. The film and paper must be selected on the
  General tab.
- With an invalid path, the render reports an error for each image, with the exact message.

### Full parameter list

```powershell
$py = "$env:APPDATA\spektrafilm-lr\venv\Scripts\python.exe"
& $py "<plugin>\bridge\sfbridge.py" list-params --film kodak_portra_400 --out params.json
```

The output includes the path, type, and default value for every leaf field.

---

## 5. Input modes and colour management

### Lightroom render (TIFF) mode

1. `LrExportSession`: 16-bit TIFF, ProPhoto RGB, no sharpening, original size
   (or the selected size ratio), with full metadata.
2. `input_transform`:
   - `adobe_inverse` (default):
     - ProPhoto gamma 1.8 decoding;
     - inversion of the ACR3 tone curve using the RGBTone method (the curve acts on the
       max/min channels, while the middle channel keeps its relative position);
     - scaling so that Adobe's 18.4% grey becomes 18.4% scene grey.
   - `linear`: only gamma 1.8 decoding. This is a good choice if you used a
     linear/flat profile in Develop.
   - `none`: the input is unchanged.
3. spektrafilm receives linear ProPhoto input. Auto exposure is **off** by default here,
   so that the exposure set in LR counts.

Because tone adjustments made in Develop (Highlights, Shadows, Tone Curve, Texture, etc.)
are baked into the TIFF, they become part of the "scene". For the cleanest input:
Adobe Standard profile, all tone sliders at 0, sharpening 0, noise reduction as you prefer.

### Original RAW mode

- `spektrafilm.utils.raw_file_processor` (rawpy/LibRaw) decodes the file linearly.
- White balance can be `as_shot`, `daylight`, or `tungsten`; lens correction is optional.
- Develop settings (crop, retouching, masks) do **not** apply.
- Auto exposure is on by default.
- Non-RAW files (JPEG/TIFF/PSD) automatically go through the LR render in this mode too.

### Output

- Colour space: ProPhoto RGB, Adobe RGB (1998), Display P3, sRGB, or ITU-R BT.2020.
- Encoded with the corresponding transfer function (CCTF), at 16 bits, with an ICC profile.
- EXIF/IPTC/XMP is copied from the original, without the `Xmp.crs.*` (Develop) fields.

---

## 6. Creative profile baking

```
Adobe-rendered ProPhoto γ1.8 grid point (32³)
  → γ1.8 decoding → ACR3 inverse → × mid-gray gain  (= scene-linear)
  → spektrafilm simulate() (grain/halation/blur/diffusion/auto-exp./scanner correction OFF)
  → ÷ paper white → γ1.8 encoding → uint16
  → DNG RGBTable (delta relative to identity) → zlib → Adobe base85 → crs:Table_<MD5>
```

- **Paper white normalization**: the maximum of a neutral ramp from −10…+12 EV becomes
  100%. This way the profile does not make whites grey.
- **Match mid-gray** (default): finds the input gain at which an 18.4% scene grey renders
  to L\*50. This way the profile's average brightness matches Adobe Standard. If you
  disable it, you see the film's own density; this is often darker or lighter.
- **XMP properties**:
  - `PresetType=Look`, `CameraProfile=Adobe Standard`;
  - `SupportsSceneReferred=True`, `SupportsOutputReferred=False`, so it only appears on RAW;
  - `SupportsAmount=True` (Amount 0–200%).
- **Identity profile**: a diagnostic. It bakes an unchanged table. If it does not look
  exactly like Adobe Standard, the encoding or the installation is faulty.
- The encoder matches an LR-validated SpektraLR profile bit for bit. The baked table's
  average difference from those profiles is ΔE76 ≈ 0.24.
- The ACR3 curve is bundled with the bridge. It was parsed from the public
  `dng_render.cpp` file of the DNG SDK (commit `7039dd5`), so previews and renders need
  no network access. A local `dng_render.cpp` can still be supplied with the `--curve`
  switch or the `curve_source` key in the spec.

---

## 7. The Python bridge from the command line

```powershell
$py = "$env:APPDATA\spektrafilm-lr\venv\Scripts\python.exe"
$br = "<plugin>\bridge\sfbridge.py"

& $py $br doctor --full                      # versions, path, trial simulation
& $py $br list-profiles --out profiles.json  # films and papers
& $py $br list-params --film kodak_ektar_100
& $py $br render --jobs jobs.json [--curve dng_render.cpp]
& $py $br build-profile --spec spec.json
```

Every command writes JSON to stdout, and also to a file if `--out` is specified.

**Example: batch render without Lightroom**

```json
{
  "result_file": "C:/tmp/result.json",
  "defaults": {
    "input_mode": "raw",
    "raw": {"white_balance": "daylight", "lens_correction": true},
    "output_color_space": "Display P3",
    "params": {"film": "kodak_portra_400", "print": "kodak_endura_premier",
               "overrides": {"film_render.grain.agx_particle_area_um2": 0.4},
               "advanced": "enlarger.y_filter_shift = 3"}
  },
  "jobs": [
    {"input": "C:/photos/a.CR3", "output": "C:/out/a_portra.tif"},
    {"input": "C:/photos/b.NEF", "output": "C:/out/b_portra.tif"}
  ]
}
```

**Example: profile to a custom folder, without installing it**

```json
{"name": "Ektar warm", "group": "My films", "output_dir": "C:/tmp/profiles",
 "match_mid_gray": true, "divisions": 32,
 "params": {"film": "kodak_ektar_100", "overrides": {"enlarger.y_filter_shift": -4}}}
```

---

## 8. JSON schemas

### `jobs.json` (render)

| Key | Type | Description |
|---|---|---|
| `progress_file`, `cancel_file`, `result_file` | path | Protocol files (optional) |
| `defaults` | object | Defaults that apply to every job |
| `jobs[].input` | path | LR-exported TIFF or original RAW |
| `jobs[].input_mode` | `tiff` / `raw` | |
| `jobs[].input_transform` | `adobe_inverse` / `linear` / `none` | `tiff` mode only |
| `jobs[].input_gain_ev` | number | Input gain in EV |
| `jobs[].raw` | `{white_balance, temperature, tint, lens_correction}` | `raw` mode only |
| `jobs[].metadata_source` | path | Where EXIF/IPTC is copied from |
| `jobs[].output` | path | Destination TIFF |
| `jobs[].output_color_space` | string | `ProPhoto RGB`, `Adobe RGB (1998)`, `sRGB`, `Display P3`, `ITU-R BT.2020` |
| `jobs[].bit_depth` | 16 | |
| `jobs[].params` | `{film, print, overrides, advanced}` | `print` may be empty/null; in that case the film's recommended paper is used |

`result.json`: `{"status": "ok|cancelled|partial|failed|running", "results": [{ "ok", "output", "seconds" | "error", "trace" }]}`

### `spec.json` (build-profile)

| Key | Description |
|---|---|
| `profiles[]` | Multiple profiles at once; each entry can override the top-level keys |
| `name`, `group` | Display name and group in the Profile Browser |
| `output_dir` | By default, the CameraRaw Settings/`<group>` folder |
| `params` | Same as for rendering (`film`, `print`, `overrides`, `advanced`) |
| `match_mid_gray` | bool, `true` by default |
| `identity` | bool, diagnostic profile |
| `divisions` | 2–32, 32 by default |
| `curve_source` | local `dng_render.cpp` |
| `description`, `copyright` | XMP fields |

Result: `results[] = {ok, name, path, fingerprint, white_y, gain_ev, film, divisions}`.

---

## 9. Metadata and Re-render

| Field | Visible | Contents |
|---|---|---|
| `spektrafilm film` (`sfFilm`) | yes, searchable, browsable in the Library Filter | the film identifier (e.g. `kodak_portra_400`) |
| `spektrafilm source` (`sfSource`) | yes | the catalog UUID of the original photo |
| `sfParams` | hidden | the complete settings as JSON |

*Re-render* opens the dialog based on `sfParams` and recalculates from the original
photo. The original must be in the catalog (it is found by UUID).
Filter by film: Library Filter › Metadata › *spektrafilm film*.

Every render also writes a `<output name>.sfrecipe.json` sidecar next to the TIFF:

```json
{
  "format": "spektrafilm-lr-recipe", "version": 1,
  "plugin": "0.3.0", "engine": "<actual commit or version>",
  "engine_info": { "version": "0.3.4", "commit": "<commit>", "source": "<install source URL or path>" },
  "bridge": "0.3.0", "created": "2027-01-01 10:00:00",
  "source": { "uuid": "<catalog UUID>", "path": "/photos/IMG_0001.CR3" },
  "settings": { "film": "kodak_portra_400", "print": "", "values": { }, "advanced": "" }
}
```

`engine_info` records the spektrafilm package that was actually loaded by the bridge
(version, commit when it can be determined, and the install source), not just the
plugin's pinned commit. `engine` is the legacy commit field; without engine information
it falls back to the pinned commit.

The sidecar is written without output-destination options, so it is portable. When
`sfParams` is missing, *Re-render* falls back to this file and finds the source by UUID or
by path. The film/paper names are additionally added as real Lightroom keywords (child
keywords under `spektrafilm`), so normal Library filters and smart collections work.

Lightroom's plugin SDK cannot remove photos from the catalog. *Replace the selected render*
therefore overwrites the selected TIFF in place and keeps its catalog entry; when the film
or the output folder changes, a new file is created instead.

---

## 10. Performance tuning

- Starting Python and the imports take ~10 s per call.
  **Render multiple images at once**: one call processes all of them.
- On the first run, numba JIT compilation takes ~70 s; this happens only once. The cache
  stays in the venv.
- 25% size has about 16× fewer pixels. Ideal for a try-out.
- On Apple Silicon or Windows with an NVIDIA GPU, keep **GPU Acceleration** on in the
  Plug-in Manager. MLX (Apple) or CuPy/CUDA 12 (Windows NVIDIA; experimental) moves the
  pipeline to the GPU and is typically several times faster than the CPU; the
  bridge uses it for previews, renders, sample sheets and profile bakes. The GPU path is
  float32 and has its own row tiling, so the CPU tile/thread knobs below do not apply to
  it. Switch the preference off (or set `settings.compute_backend = cpu`) for the float64
  CPU reference.
- Grain (especially `n_sub_layers` > 1 and `sublayers_active`) and halation are the most
  expensive steps. Turn them off for try-outs.
- Memory usage is high because the CPU path computes in float64. Very large images (above
  50 MP) may need several GB of RAM; in that case, use a smaller output size. The GPU path
  keeps float32 buffers on the device and tiles long frames by rows, but a very large
  image still needs GPU memory.

---

## 11. Troubleshooting

| File | Contents |
|---|---|
| `logs/setup*.log` | uv installation, venv, pip |
| `logs/render.log`, `logs/profile.log` | Complete bridge output, Python stack trace |
| `%TEMP%\spektrafilm-lr\<job>\` | `jobs.json`, `spec.json`, `progress.json`, `result.json`, LR export (always deleted at the end of the operation) |

- A render can be reproduced manually: write a `jobs.json` following the example in
  section 7, and run: `python sfbridge.py render --jobs jobs.json`.
- `doctor --full`: if this works, the Python side is fine, and the error is on the Lua/LR side.
- Behind a proxy, uv uses the `HTTPS_PROXY` environment variable.
  It must be set before starting Lightroom.

---

## 12. Development

### Adding a new control

1. `Params.lua` › `Params.defs`: a new entry
   `{ tab, path, kind = 'number'|'bool'|'choice', min, max, default, digits, lut }`.
   The `default` value must match spektrafilm's default; a test checks this.
2. `I18n.lua`: `p.<path>` (label) and `p.<path>.tip` (tooltip) in **both** languages.
3. Test: `pytest tests -q`. This checks:
   - that the keys exist and that the two languages match;
   - that the `%` placeholders match;
   - that the defaults match spektrafilm's.

### Adding a new language

1. `I18n.lua`: extend the `I18n.LANGUAGES` list, and add an `S.<code>` table with the
   complete key set.
2. Create or translate the user, settings, and expert guides under `docs/`, add them
   to `GUIDES` in `tools/build_help.py`, and regenerate the HTML.

### Regenerating the help

```powershell
.venv\Scripts\python.exe tools\build_help.py
```

The build creates three linked pages per language, with embedded CSS, language
switching, and navigation between guides:

- `docs/User_guide.md` → `help/help_en.html`;
  `docs/Felhasznaloi_utmutato.md` → `help/help_hu.html`;
- `docs/Settings_guide.md` → `help/settings_en.html`;
  `docs/Settings_utmutato.md` → `help/settings_hu.html`;
- `docs/Expert_guide.md` → `help/expert_en.html`;
  `docs/Expert_utmutato.md` → `help/expert_hu.html`.

### Engine wheel

The plug-in ships the tested engine wheel in `spektrafilm.lrplugin/vendor`
(`spektrafilm-0.3.4-py3-none-any.whl`, with `engine-wheel.json` and `NOTICE.md`), and
Setup installs that local wheel. The release workflow
(`.github/workflows/engine-wheel.yml`) rebuilds it on version tags. Locally:

```powershell
.venv\Scripts\python.exe tools\build_engine_wheel.py --output-dir dist
```

The script reads the commit from `Runtime.lua`, downloads the GitHub archive (or uses
`--archive` / `--source-dir`), embeds `data/engine_build.json` in the wheel and writes
`dist/engine-wheel.json` with its SHA256. Copy the new wheel and manifest into
`spektrafilm.lrplugin/vendor` and update `Runtime.ENGINE_WHEEL` when changing the
bundled engine. The bridge reads that stamp, so recipes still record the engine commit.

### Tests

```powershell
uv venv --python 3.13
uv pip install -r requirements-dev.txt      # -e ../spektrafilm
.venv\Scripts\python.exe -m pytest tests -q
```

- `tests/test_bridge.py`: colour maths (gamma, ACR3 inverse), parameter mapping, render,
  profile encoding (round-trip encoding, identity table, small bake).
- `tests/test_engine_wheel.py`: the bundled engine wheel, its build stamp, manifest and
  SHA256, plus the GPU backend files inside it.
- `tests/test_offline_bundle.py`: platform/lock configuration, pinned uv hashes against
  `Runtime.lua`, lock parsing, and verification of locally built bundles under `dist/`.
- `tests/test_bw_pack.py`: the bundled FLX B&W pack (manifest, checksums, enabled and
  disabled listing, paper selection, and a finite/neutral render of all 18 films).
- `tests/test_help_docs.py`: builds all six HTML guides and checks their language,
  navigation, local links, and heading anchors.
- `tests/test_lua_plugin.py`: Lua 5.1 with the `lupa` package, with mocked `Lr*` modules.
  It checks:
  - that every `.lua` file compiles;
  - the JSON round-trip, the parameter spec, and I18n consistency;
  - source-folder validation;
  - a real bridge call through the generated wrapper, with a path containing spaces.
- What **cannot** be tested automatically: the Lightroom UI itself. For that, walk through
  the README's manual checklist.

### Release

1. If you pin a different spektrafilm version: change the value of
   `Runtime.SPEKTRAFILM_COMMIT`, and run the tests in a fresh venv.
2. `Info.lua` › `VERSION`.
3. Zip the `spektrafilm.lrplugin` folder. It must contain the `help/`, `bridge/` and
   `profile-packs/` folders; it must not contain `__pycache__` folders.

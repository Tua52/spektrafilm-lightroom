# spektrafilm for Lightroom Classic

**English** · [Magyar](README.hu.md)

An Adobe Lightroom Classic plugin that brings Andrea Volpato's
[spektrafilm](https://github.com/andreavolpato/spektrafilm) into Lightroom.
spektrafilm is a spectral, physically based simulation of analog film and photographic
printing.

> Status: **0.4.0, experimental.** The Python side, the Lua code, and the bundled
> documentation are covered by automated tests. Behaviour inside Lightroom Classic
> itself still has to be checked by hand (see the
> [manual test checklist](#manual-test-checklist-in-lrc)).

Documentation:

- [User guide (English)](docs/User_guide.md) · [Felhasználói útmutató (magyar)](docs/Felhasznaloi_utmutato.md):
  simple, step by step. The same guide ships inside the plugin as HTML help (the **Help**
  button in every dialog).
- [Settings guide (English)](docs/Settings_guide.md) · [Beállítások útmutatója (magyar)](docs/Settings_utmutato.md):
  every Plug-in Manager control, runtime management, engine sources, expert overrides,
  and diagnostics. The **?** button in the plugin's settings opens it directly.
- [Expert guide (English)](docs/Expert_guide.md) · [Expert útmutató (magyar)](docs/Expert_utmutato.md):
  CLI, JSON schemas, colour management maths, extending, debugging. English is the
  default edition.
- [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md): released changes and planned work.
- [spektrafilm in depth](#spektrafilm-in-depth): what the engine does, the film
  catalogue, sample renders and recipes.

---

## Contents

- [What it does](#what-it-does)
- [spektrafilm in depth](#spektrafilm-in-depth)
- [Architecture](#architecture)
- [Installation](#installation)
- [Updating spektrafilm and versions](#updating-spektrafilm-and-versions)
- [Performance](#performance-measured-windows-cpu)
- [Limitations and drawbacks](#limitations-and-drawbacks)
- [Troubleshooting](#troubleshooting)
- [Manual test checklist](#manual-test-checklist-in-lrc)
- [Development and tests](#development-and-tests)
- [Credits and licences](#credits-and-licences)

---

## What it does

The plugin works in two complementary modes.

| | **1. Render (full simulation)** | **2. Creative profile (live preview)** |
|---|---|---|
| Result | A new 16-bit TIFF (by default next to the original), stacked with it | An Adobe "creative profile" (`.xmp`) in the Develop *Profile Browser* |
| Grain | ✅ | ❌ |
| Halation / scatter / glare | ✅ | ❌ |
| Diffusion filters, lens blur | ✅ | ❌ |
| DIR couplers (inter-layer effects) | ✅ | ✅ (per-pixel part only) |
| Film + paper colour and tone | ✅ | ✅ (as a 32³ 3D LUT) |
| Speed | ~7–10 s / 0.7 MP, tens of seconds / 24 MP | instant, strength adjustable with a slider |
| Develop edits are kept | yes, in Lightroom-render input mode | yes |
| Works on JPEG/TIFF photos | yes | **no**, RAW only |

Both modes offer all 20 films and all 8 print media that spektrafilm knows (see the
[catalogue](#film-and-paper-catalogue)). A bundled **FLX Film Lab black & white pack**,
on by default and switchable in the Plug-in Manager, adds 18 more films and 3 printing
media.

### Features

- **Library / File › Plug-in Extras** menu items:
  - *Render film simulation…*: renders the selected photos.
  - *Render with last settings*: renders the selection again with the last used settings,
    without opening a dialog.
  - *Re-render with changed settings…*: re-runs an earlier render from the original
    source, starting from the saved settings.
  - *Generate samples…*: renders one photo with any ticked subset of the available films and
    saves one labelled JPEG contact sheet next to the original. Each film uses its
    default settings and recommended paper; the original can be included as a reference.
  - *Build creative profile (live preview)…*: bakes a profile for one film or for all
    of them.
  - *Set up / repair film engine…*: installs, updates and repairs the film engine
    (its managed Python environment).
  - *Create support bundle…*: zips the logs, doctor output and plugin/runtime info for a
    bug report (no photos are included).
- **Recommended paper follows the film:** selecting a film in the render or
  creative-profile dialog fills in the film's recommended paper from the profile
  metadata (`target_print`). You can override it afterwards, and *Auto* resolves the
  recommendation at render time. In the profile dialog's *All films* mode the paper is
  reset to *Auto*, so every film uses its own recommendation.
- **User-friendly, bilingual UI:**
  - English (default) and Hungarian, switchable at any time (language selector in
    every dialog and in the Plug-in Manager);
  - tooltips on every control, explaining what it does and its typical values;
  - a **Help** button opening the bundled user guide at the right section, plus a **?**
    button in the Plug-in Manager that opens the settings guide;
  - all three guides bundled as offline HTML with navigation between guides and a
    language switch;
  - a welcome window on first use with a short introduction, quick start, language and
    **Render profile** selection and a one-click film-engine setup; its automatic display
    can be set to **On**, **Always on** or **Off** under **Welcome window** in the
    Plug-in Manager.
- **Two input modes for rendering:**
  - *Lightroom render*: LR exports a 16-bit ProPhoto TIFF with your Develop settings,
    and the plugin recovers scene-linear light from it (inverse of the Adobe tone curve).
  - *Original RAW*: spektrafilm's own RAW pipeline (rawpy/LibRaw) works on true
    scene-linear data, but Develop edits are ignored.
- **Parameter tabs:** Exposure, Grain, Halation, Optics (43 controls, spektrafilm
  defaults, "Reset" buttons), plus an *Advanced* field that accepts **any** of the ~133
  spektrafilm parameters as `path = value`.
- **Preview in both dialogs:** a render of the first selected photo next to the settings,
  updated automatically ~0.5 s after a change (*Live preview*), with large Original and
  Result panels (A/B) and an *Update preview* button. **Preview quality** selects
  **Fast (480 px, the default)** or **Detailed (1440 px)**; the detailed mode renders nine
  times as many pixels so zoomed detail stays sharp, but takes longer and uses more
  memory. The choice is remembered. A dedicated toolbar offers Fit, 1:1, 2×, 3×, 4×,
  minus/plus stepping, directional pan buttons, *Center* and *Sync navigation*. The
  toolbar crops the finished preview without rendering again; at 1:1 it shows actual
  preview pixels at the selected quality. Uncheck *Sync navigation* to inspect the Result
  while Original stays at Fit. Updates take about 0.5–2 s after the
  engine has started (first start 10–60 s). The render preview shows the full simulation
  including grain and halation; the profile preview shows what the baked profile does
  (colour and tone only). RAW-mode previews are decoded at half size to keep memory low.
- **Presets:** a native preset selector that applies the chosen preset immediately, a
  **Save...** button, and a **More...** menu with Rename, Duplicate, Delete, Import and
  Export. Save asks for a name in a dialog; presets can also be imported/exported as
  shareable `.json` files. Output destination and JPEG-copy options are not part of a
  preset.
- **Metadata:** rendered images get their own fields (`spektrafilm film`,
  `spektrafilm source`, hidden parameter JSON). You can filter by film in the Library
  Filter, and *Re-render* uses these fields. The film and paper names are also added as
  keywords under `spektrafilm`. Every render gets a `.sfrecipe.json` sidecar with the
  look, source identity and engine commit; *Re-render* can recover the settings from it
  if the catalog plugin metadata is lost.
- **Output:** 16-bit TIFF in a selectable colour space (ProPhoto, Adobe RGB, Display P3,
  sRGB, Rec.2020) with an embedded ICC profile and the original's EXIF/IPTC data. The file
  is named `<original>_sf_<film>.tif`, and gets a `-1`, `-2`, … suffix on collisions.
  On the **Output** tab you can choose the original's folder, a subfolder (default
  `spektrafilm`) or a custom folder, and optionally have Lightroom export a full-size
  sRGB JPEG copy after rendering. The TIFF stays the master.
- **Re-render replaces the selected render in place** by default (same file path and
  catalog entry, no `-1`/`-2` copies). Uncheck *Replace the selected render* to keep the old
  version and create a new file. Replacement only happens when the film and output folder
  are unchanged.
- **Batch preflight and retry:** before a batch of more than one photo the plugin shows a
  rough estimate of output size, time and free disk space. If some photos fail or the
  engine stops mid-batch, the finished photos are kept and the rest can be retried with the
  same settings.
- **Size:** 100/75/50/25 % for quick tests.
- **Cancel:** the "X" on the progress bar also stops the Python side.
- **Automatic installation:** on first use the plugin downloads
  [uv](https://github.com/astral-sh/uv), creates a Python 3.13 virtual environment and
  installs the bundled, tested spektrafilm engine wheel into it (no engine download from
  GitHub).
- **Your own spektrafilm version:** you can browse to a local spektrafilm folder (for
  example a newer clone) in the Plug-in Manager. See
  [Updating spektrafilm](#updating-spektrafilm-and-versions).

---

## spektrafilm in depth

### What is spektrafilm?

[spektrafilm](https://github.com/andreavolpato/spektrafilm) by Andrea Volpato is an open-source (GPLv3) Python project that simulates **analog
colour photography**. It does not use "film look" LUTs made by eye. It models the
**physical and chemical chain** that a real photograph goes through: scene light, film,
development, enlarger and paper. The models are built from the **published data sheets**
of the film stocks.

The result differs from usual film presets:

- colours come from the **spectral sensitivities** of the film layers and the
  **absorption spectra** of the dyes, so you get film-like hue shifts, saturation
  behaviour and highlight roll-off "for free";
- the tone curve is the **characteristic (density) curve** of the negative combined
  with that of the paper, so contrast and highlight compression behave like a real
  print;
- spatial effects (grain, halation, scatter) are simulated at the **physical size** of
  the film format, so 35 mm grain looks different from 120 medium format.

### The simulated pipeline

```
 scene (linear RGB)
   │  spectral upsampling (RGB → light spectrum, "hanatos2025")
   ▼
 CAMERA     lens blur, optional diffusion filter (Pro-Mist etc.), exposure / auto exposure
   ▼
 FILM       3 colour layers (sub-layers) · spectral sensitivity → latent image
            · density curves · DIR couplers · masking couplers (orange mask)
            · halation + scatter · stochastic grain
   ▼
 ENLARGER   light source + dichroic Y/M filters (CC) · print exposure · preflash
            · enlarger lens blur / diffusion
   ▼
 PAPER      spectral sensitivity of the paper · paper density curves · glare
   ▼
 SCAN       viewing illuminant · scanner blur, white/black correction
   ▼
 output RGB (sRGB, ProPhoto, …)
```

For **negative** films the image goes through the whole chain (negative → print → scan).
For **slide (positive)** films there is no print; the developed film itself is
"scanned" (`io.scan_film = true`). With a negative and `io.scan_film = true` you can
see the raw, orange-masked negative itself.

### Key concepts

| Concept | What it is | What you see |
|---|---|---|
| **Spectral sensitivity** | How strongly each film layer reacts to each wavelength. | Film-specific colour separation, e.g. Portra's soft skin tones, Ektar's saturated reds and blues. |
| **Density (characteristic) curve** | Optical density of the developed layer as a function of log exposure (H&D curve). | Wide highlight latitude of negatives, steep contrast of slides. |
| **Masking couplers** | Coloured couplers in the negative that correct the dyes' unwanted absorptions. | The orange base of negatives; cleaner colours in the print. |
| **DIR couplers** | Development-inhibitor-releasing couplers: development in one layer slows the others, also spatially. | More saturation and local "edge" contrast (sharper-looking detail). `film_render.dir_couplers.amount` controls it. |
| **Halation** | Light passing through the emulsion reflects off the film base back into the red-sensitive layer. | Red-orange glow around lamps and bright edges (classic Vision3 night look). |
| **Scatter** | Light scattering within the emulsion. | Slight softening of fine detail and highlights. |
| **Grain** | Stochastic model of the silver halide crystals per layer and sub-layer, at physical size. | Realistic, colour-layered, density-dependent grain; finer in larger formats. |
| **Enlarger filters (CC)** | Yellow and magenta dichroic filters of a colour enlarger, in Kodak CC units. | Print colour balance: Y+ → bluer, M+ → greener (as in the darkroom). |
| **Print exposure** | Exposure time of the virtual paper. | Brighter / darker print, with a paper-like tone curve. |
| **Preflash** | Flat pre-exposure of the paper. | Lower contrast, more detail in the highlights of the print. |
| **Glare** | Flare of the film/print surface. | Slightly lifted blacks, a more "printed" feel. |

### Film and paper catalogue

Negative films (with the default paper the plugin picks for them):

| Film | Type | Default paper | Typical character / use |
|---|---|---|---|
| Kodak Portra 160 | negative, ISO 160 | Portra Endura | Fine grain, soft and neutral; portraits and weddings in good light. |
| Kodak Portra 400 | negative, ISO 400 | Portra Endura | The classic: warm skin tones, huge latitude; portraits, everyday. |
| Kodak Portra 800 / Push 1 / Push 2 | negative, ISO 800 (1600, 3200) | Portra Endura | Low light, more grain; the push variants are more contrasty. |
| Kodak Ektar 100 | negative, ISO 100 | Portra Endura | Very fine grain, high saturation; landscape, travel. |
| Kodak Gold 200 | negative, ISO 200 | Portra Endura | Warm, nostalgic consumer film. |
| Kodak Ultramax 400 | negative, ISO 400 | Portra Endura | Punchy consumer film, visible grain. |
| Kodak Vision3 50D / 250D | cinema negative, daylight | Vision 2383 | Motion-picture look, mild contrast. |
| Kodak Vision3 200T / 500T | cinema negative, tungsten | Vision 2383 | Night city, neon, strong halation; "cinematic". |
| Kodak Verita 200D | negative, daylight | Vision 2383 | Cinema-style negative. |
| Fujifilm C200 | negative, ISO 200 | Crystal Archive Type II | Cool-green consumer look. |
| Fujifilm Pro 400H | negative, ISO 400 | Crystal Archive Type II | Airy, pastel, slightly cool. |
| Fujifilm X-Tra 400 | negative, ISO 400 | Crystal Archive Type II | Consumer Fuji: greens, contrast. |

Slide (positive) films, scanned directly, no paper:

| Film | Typical character / use |
|---|---|
| Fujifilm Velvia 100 | Extremely saturated, contrasty; landscapes. |
| Fujifilm Provia 100F | Neutral, accurate slide film. |
| Kodak Ektachrome 100 | Clean, slightly cool slide film. |
| Kodak Kodachrome 64 | Legendary deep reds and dense shadows. |

Print media: Kodak Portra Endura, Supra Endura, Ultra Endura, Endura Premier,
Ektacolor Edge (papers), Kodak Vision 2383 and Vision Premier 2393 (cinema print
films), Fujifilm Crystal Archive Type II (paper). Any negative can be combined with any
print medium (e.g. Portra 400 on 2383 for a cinema-print look).

### Black & white profile pack

The **Black & white films – FLX Film Lab** pack is bundled with the plug-in and on by
default. It adds 18 black-and-white film profiles and three silver printing media to the
film and paper lists; the entries are marked `[B&W]` and appear the next time a dialog
opens. Switch it off under **File › Plug-in Manager › spektrafilm › Profile packs** to
keep the built-in 20 films and 8 print media. No Python reinstall or runtime rebuild is
needed.

The films are Agfa APX 25 / 100 / 400, Fujifilm Neopan 100 Acros II and Neopan 1600,
Ilford Delta 100 / 400 / 3200, FP4 Plus, HP5 Plus, Pan F Plus, Ortho Plus, Kodak
Double-X 5222, T-Max 100, T-Max P3200, Tri-X 400, Tri-X 400 (Push 2), and Leica
Monopan 50. The paper follows each film's `target_print` metadata: the 17 still B&W
films use **Ilford Multigrade RC Deluxe**, while Kodak Double-X 5222 uses the **Kodak
2302** print film. **Ilford Multigrade FB Classic** is available as a manual alternative
for the still films.

The profiles come unmodified from [FLX Film Lab](https://github.com/felixjablonka/flx-film-lab)
by Felix Jablonka, version 2.5.1, under CC BY-SA 4.0. The source commit and file checksums
are recorded in the pack's `manifest.json`; attribution and licence are in its
`NOTICE.md` and `LICENSE-CC-BY-SA-4.0.txt`. FLX's own extra B&W engine features (such as
Multigrade grade handling and its datasheet-derived B&W grain) are not part of the
profiles, so here the main engine's general grain and contrast controls apply.

> Upstream note: the Fujifilm data are less self-consistent than the Kodak data, so
> Fuji results may need more correction.

### Sample renders

All samples were made from the same test image (`img/test/portrait_leaves_*.tif` in the
spektrafilm repository) with **this plugin's own parameter mapping**
([tools/make_samples.py](tools/make_samples.py)), at reduced size, with default settings
unless noted. Grain is barely visible at this size.

The *Generate samples…* menu item builds the same kind of contact sheet for any of
your photos, with the films you tick and the tile size you choose.

| Reference (plain sRGB, no film) | Kodak Portra 400 | Kodak Ektar 100 | Kodak Gold 200 |
|---|---|---|---|
| ![](docs/img/samples/original.jpg) | ![](docs/img/samples/kodak_portra_400.jpg) | ![](docs/img/samples/kodak_ektar_100.jpg) | ![](docs/img/samples/kodak_gold_200.jpg) |

| Fujifilm Pro 400H | Kodak Vision3 500T (on 2383) | Fujifilm Velvia 100 (slide) | Kodak Kodachrome 64 (slide) |
|---|---|---|---|
| ![](docs/img/samples/fujifilm_pro_400h.jpg) | ![](docs/img/samples/kodak_vision3_500t.jpg) | ![](docs/img/samples/fujifilm_velvia_100.jpg) | ![](docs/img/samples/kodak_kodachrome_64.jpg) |

Parameter examples:

| Portra 400, negative scan (`io.scan_film = true`) | Portra 400, warmer print (Y −6, M −2 CC) | Portra 400, +2 EV overexposed | Vision3 500T + Black Pro-Mist 0.5 |
|---|---|---|---|
| ![](docs/img/samples/portra_400_negative_scan.jpg) | ![](docs/img/samples/portra_400_warm_print.jpg) | ![](docs/img/samples/portra_400_overexposed.jpg) | ![](docs/img/samples/vision3_500t_pro_mist.jpg) |

What to notice:

- The **reference** is a plain conversion of the linear data: digital highlights, no
  roll-off. Every film version compresses the highlights and shifts colours in its own
  way.
- **Portra 400 vs. Ektar 100:** Ektar's leaves are more saturated and contrasty; Portra
  keeps the skin softer.
- **Slides** (Velvia, Kodachrome) are much more contrasty: shadows close up, colours
  get dense.
- **Negative scan:** this is the developed negative itself, with the orange mask of the
  masking couplers.
- **+2 EV:** the negative's wide latitude plus the automatic print exposure largely
  absorb overexposure. Only the shadows and colour density change slightly. This is why
  the *Camera exposure* slider has little effect while *Print auto compensation* is on.
- **Warmer print:** lowering Y and M in the enlarger warms the print, exactly as in a
  darkroom.

To regenerate the samples (requires a spektrafilm clone next to this repository):
`.venv\Scripts\python.exe tools\make_samples.py`.

### Recipes

Settings for the render dialog. Anything not listed stays at its default. Paths in
`code` can also be typed into the *Advanced* field.

| Look | Film / paper | Settings |
|---|---|---|
| **Classic portrait** | Portra 400 / Portra Endura | defaults; optionally *Print Y filter shift* −3…−5 for warmer skin. |
| **Fine-grain medium format portrait** | Portra 160 | *Film format (mm)* = 60 (6×6) or 70 (6×7). Grain gets finer and halation smaller in proportion. |
| **Saturated landscape** | Ektar 100 | *Film format* 60; *Film gamma factor* 1.05–1.1 for extra punch. |
| **Slide-film landscape** | Velvia 100 | defaults; *Film format* 60–120 for medium/large format. Expect dense shadows, as with real slides. |
| **Cinematic night / neon** | Vision3 500T / Vision 2383 | *Halation amount* 1.5–2, *Highlight boost (EV)* 2–3 (rebuilds clipped lamp energy, so halos are visible). |
| **Cinema print look on stills** | Portra 400 / **Vision 2383** | choose the paper manually: more contrast, cinema-style colours. |
| **Dreamy / soft highlights** | any | *Camera diffusion filter* on, Black Pro-Mist, *Camera filter strength* 0.25–0.5; *Camera halo warmth* +0.3 for warm halos. |
| **Pushed, gritty** | Portra 800 Push 2 | *Particle area* 0.4–0.6 (coarser grain); *Film format* 35 or smaller (e.g. 16 for 16 mm look). |
| **Flatter, matte print** | any negative | *Preflash exposure* 0.02–0.05 or *Morph print curves* + *Print gamma factor* 0.8. |
| **Vintage consumer snapshot** | Gold 200 or Fujifilm C200 | *Film format* 35, *Film glare (%)* 0.1–0.2, *Camera lens blur (µm)* 5–10. |
| **Less "film colour", more neutral** | Portra 160 | *DIR coupler amount* 0.5; *Print Y/M filter shift* to neutralise. |

### Advanced field examples

The *Advanced* tab accepts one `path = value` per line (or `;`-separated). Values are
JSON (`true`, numbers, `[a, b, c]`, `"text"`) or plain text.

```ini
# coarser grain, softer clumps
film_render.grain.agx_particle_area_um2 = 0.5
film_render.grain.blur = 1.0

# custom halation strength per channel (R, G, B)
film_render.halation.halation_strength = [0.08, 0.02, 0]

# look at the negative itself
io.scan_film = true

# 16 mm cinema frame
camera.film_format_mm = 16

# enlarger diffusion instead of a camera filter
enlarger.diffusion_filter.active = true
enlarger.diffusion_filter.filter_family = "glimmerglass"
enlarger.diffusion_filter.strength = 0.3
```

The full, up-to-date list of parameters (with defaults) can be queried from the bridge,
see the [Expert guide](docs/Expert_guide.md):
`python sfbridge.py list-params --film kodak_portra_400`.

### spektrafilm outside Lightroom

The upstream project consists of three packages:

1. `spektrafilm`: the simulation runtime (used by this plugin).
2. `spektrafilm_gui`: a desktop app (napari) with live controls and a preview mode.
   Run it with `spektrafilm` after `pip install -e .`.
3. `spektrafilm_lut_creator`: bakes `.cube` / `.3dl` / Hald-CLUT LUT bundles and OCIO
   configs:

   ```bash
   spektrafilm-lut build --film kodak_portra_400 --print kodak_portra_endura \
       --input vlog --output srgb --ocio-config --out ./build/lut_bundles/
   spektrafilm-lut list film
   ```

Python API (as used by the bridge):

```python
from spektrafilm import init_params, simulate
from spektrafilm.utils.io import load_image_oiio, save_image_oiio

image = load_image_oiio("photo_linear_prophoto.tif")       # scene-linear ProPhoto RGB
params = init_params(film_profile="kodak_portra_400", print_profile="kodak_portra_endura")
params.camera.film_format_mm = 35
params.film_render.grain.agx_particle_area_um2 = 0.2
params.enlarger.y_filter_shift = -5
result = simulate(image, params)                            # sRGB, display-ready
save_image_oiio("photo_portra400.jpg", result)
```

Related implementations listed upstream (the Python project is the reference
implementation):

- a fast Vulkan implementation in [vkdt](https://jo.dreggn.org/vkdt/src/pipe/modules/filmsim/readme.html) by hanatos;
- an [OFX plugin](https://spektrafilm.114c.de/) by Aedan;
- a [Rust implementation](https://github.com/turbasvin/spektrafilm-rs) by turbasvin;
- a LUT-based bridge in [ART](https://artraweditor.github.io/SpectralFilmSimHowto) by agriggio.

Further reading (cited by spektrafilm): Giorgianni & Madden, *Digital Color Management*
(2nd ed., 2008); Hunt, *The Reproduction of Colour* (6th ed., 2004).

---

## Architecture

```
Lightroom Classic (Lua SDK)
  │  menus, dialogs, export, import, stack, metadata
  │
  │  jobs.json / spec.json  ──►  .cmd (Win) / .sh (mac) wrapper
  │                               │  LrTasks.execute (only the exit code comes back)
  │  progress.json  ◄──────────── │
  │  cancel.flag    ──────────►   │
  │  result.json    ◄──────────── ▼
  │                      Python 3.13 venv (uv)
  │                        sfbridge.py → spektrafilm_lr_bridge
  │                          ├─ render.py        input → simulate() → TIFF + metadata
  │                          ├─ preview.py       dialog previews (preview-serve)
  │                          ├─ samples.py       film sample sheets → JPEG grid
  │                          ├─ adobe_profile.py 3D LUT bake → RGBTable XMP
  │                          ├─ color.py         Adobe gamma 1.8 / ACR3 curve / inverse
  │                          ├─ params_map.py    UI values → RuntimePhotoParams
  │                          └─ cli.py, protocol.py
  ▼                              │
  catalog:addPhoto + stack       ▼
                           spektrafilm (pinned GPU-capable fork)
```

**Why an external process?** The Lightroom Lua SDK cannot load native code and gets
no pixel access. spektrafilm is Python + numba + scipy, so it can only run as a separate
process. The SDK's `LrTasks.execute` returns only an exit code, so all communication
goes through files: the job description, progress, cancellation and result are JSON
files.

**Why the profile?** An external render is not live: every slider change means a new
render. An Adobe creative profile is a 3D colour table (RGBTable) that the Adobe Camera
Raw engine applies in real time. The plugin "bakes" spektrafilm's colour and tone
behaviour into such a table. It is accurate, but it can only be a per-pixel mapping, so
spatial effects (grain, halation) are left out.

### Render pipeline

1. **Input**
   - *LR render* mode: `LrExportSession` → 16-bit ProPhoto TIFF into a temporary
     folder, without sharpening.
   - *RAW* mode: the path of the original file directly.
2. **Recover linear light** (`color.py`)
   - `adobe_inverse`: ProPhoto gamma 1.8 decoding, then the inverse of the ACR3 tone
     curve (RGBTone method, error ~1e-15), then mid-gray scaling so Adobe's 18% gray is
     18% at scene level too.
   - `linear`: gamma decoding only (for a flat/linear LR profile).
   - `none`: unchanged.
3. **spektrafilm `simulate()`**: linear ProPhoto input, requested output colour space
   with the matching transfer function (cctf).
4. **Save**: OpenImageIO 16-bit TIFF + ICC. Metadata is copied from the original,
   without the `Xmp.crs.*` Develop settings so LR does not apply them again.
5. **Import**: `catalog:addPhoto`, stacked above the original, custom metadata fields
   filled in, and the new photos selected.

### Profile baking

1. A neutral exposure ramp (−10…+12 EV) is simulated to measure paper white. The output
   is scaled by 1/white, so paper white becomes 100%.
2. *Match mid-gray*: find the input gain that renders 18.4% scene gray to L\*50, as
   Adobe Standard does.
3. For every point of a 32³ grid (ProPhoto, gamma 1.8, Adobe-rendered values): Adobe
   render → scene-linear (ACR3 inverse) → spektrafilm → scaling → gamma 1.8 → uint16.
4. Encoding: DNG SDK RGBTable binary → zlib → Adobe base85 → `crs:Table_<MD5>`. This
   matches a SpektraLR profile already validated in Lightroom bit for bit.
5. Installation:
   - Windows: `%APPDATA%\Adobe\CameraRaw\Settings\<group>\`
   - macOS: `~/Library/Application Support/Adobe/CameraRaw/Settings/<group>/`

   Lightroom then has to be **restarted**.

Inside spektrafilm the spatial and stochastic steps (grain, halation, blur, diffusion),
auto exposure and the scanner corrections are disabled for the LUT.

---

## Installation

Requirements:

- Lightroom Classic (SDK 6+; developed against SDK 10). Windows 10/11 or macOS.
- Internet for the first setup unless you use an offline bundle (~200–300 MB download:
  core Python dependencies, Python, uv, and the optional GPU extra; the engine wheel is
  bundled with the plug-in).
- ~700 MB free disk space.

Steps:

1. Copy the `spektrafilm.lrplugin` folder to a permanent location, e.g.
   `Documents\Lightroom Plugins\`.
2. In LrC: **File › Plug-in Manager… › Add**, then select the `spektrafilm.lrplugin`
   folder.
3. **Library › Plug-in Extras › spektrafilm: Set up / repair film engine…** (the welcome
   window also offers it). This downloads the pinned, SHA256-verified uv, creates the
   venv, installs the bundled spektrafilm engine and the locked dependencies, and runs a
   test simulation. It takes several minutes.
4. On the first real render numba compiles its kernels (~1 minute, once).

Runtime locations:

| | Windows | macOS |
|---|---|---|
| venv, uv, logs | `%APPDATA%\spektrafilm-lr\` | `~/Library/Application Support/spektrafilm-lr/` |
| Temporary work folders | `%TEMP%\spektrafilm-lr\` | `$TMPDIR/spektrafilm-lr/` |

Setup installs only the bridge's core dependencies from `requirements-core.lock` (plus
the optional MLX or CUDA extra when applicable).
The upstream GUI and LUT-creator stack (PySide6, napari, Pillow, ...) is not installed.
The ACR3 tone-curve table is bundled with the bridge, so rendering needs no network
access after the setup.

### Offline installation

The engine wheel is already bundled, and Setup can also run without any network access.
Build (or download from the CI artifacts of) the bundle for your platform:

```powershell
python tools/build_offline_bundle.py --platform macos-arm64 --output-dir dist/offline --archive
# or: --platform windows-x64
```

A bundle contains the complete wheelhouse for the core lock plus the platform's GPU
extra (`wheels/`), a standalone Python 3.13 (`python/`), the pinned uv binary (`uv/`)
and `manifest.json`. Supported platforms are **macOS arm64** (core + MLX) and
**Windows x64** (core + CUDA/CuPy). Extract the bundle so that its folder is
`spektrafilm.lrplugin/offline/<platform>/` (for example
`spektrafilm.lrplugin/offline/macos-arm64/`), or set that folder in the
Plug-in Manager under **Advanced Configuration › Offline bundle folder**. Then run
**Set up / repair film engine** as usual. Setup validates the manifest and engine
commit, copies the bundled Python into its runtime folder, creates the venv with
`uv --offline`, and installs the engine, core and GPU wheels with
`--offline --no-index --find-links`. Changing the bundle folder later does not break
the environment.

The generated bundles are large (~200–300 MB per platform), so they are build artifacts
under `dist/` (git-ignored) or CI uploads, not committed to the repository. An NVIDIA
GPU is optional; without it the Windows bundle simply installs the core wheels and the
CPU path stays active.

**Uninstall:** Plug-in Manager › Remove, then delete the `spektrafilm-lr` folder above
and the profile group under CameraRaw Settings.

---

## Updating spektrafilm and versions

By default the plugin installs its **bundled, tested** spektrafilm engine wheel
(version 0.3.4, built from the GPU-capable fork at commit `5d14af4`; see Credits and
`spektrafilm.lrplugin/vendor/NOTICE.md`). Setup installs this local wheel, so it does not
download the engine from GitHub. Updating spektrafilm on GitHub does not affect it, so
the plugin keeps working.

To use another version (e.g. a newer clone):

1. Plug-in Manager › spektrafilm › **spektrafilm version** section ›
   **Browse spektrafilm folder…** and pick the folder of the clone (the one containing
   `pyproject.toml`).
2. The plugin checks that it is really a spektrafilm source folder, saves it, and
   offers **Reinstall now**. It is installed in editable mode (`pip install -e`), so
   later `git pull`s in that folder take effect after a Lightroom restart. Only new
   dependencies require running Setup again.
3. **Use tested version** switches back to the pinned commit.

Compatibility:

- The film and paper lists are queried from the installed spektrafilm, so new stocks
  appear automatically.
- New parameters can be used immediately via the *Advanced* field.
- If upstream renames or removes a parameter that a dialog control uses, the render
  stops with a clear `unknown parameter` error instead of silently doing something
  wrong. Then switch back to the tested version or update the plugin.
- The **spektrafilm version** section shows the installed version and the folder it is
  actually loaded from; **Show in Finder** (Windows: **Show in Explorer**) opens that
  folder.

---

## Performance (measured)

Times depend on the CPU, the free memory and the engine caches. The whole-image figures
marked *older* are from the earlier Windows CPU measurement; the tile figures are from a
10-core Apple M4 / 16 GB (2027-01).

| Operation | Time |
|---|---|
| First run (numba JIT) | ~70 s once |
| Python start + imports, per call | ~1–2 s with warm Numba caches; ~10 s cold |
| Render, 0.5 MP (whole image) | ~3–5 s |
| Render, 1.5 MP | ~4.4 s whole image → ~2.6 s with threaded tiles (M4) |
| Render, 6 MP | ~12–15 s whole image → ~6–7 s with threaded tiles (M4); older whole-image measurement: ~30 s, peak ~4.3 GB |
| Render, 12 MP | ~60 s, peak ~8.2 GB (older whole-image measurement) |
| Render, 24 MP | ~2 min, peak ~16 GB (older whole-image measurement) |
| Profile bake (32³) | ~14 s / film; all 20 built-in films ~5 min |
| Render, 3.8 MP, full bridge CLI (grain + halation + glare, LUTs) | ~8.7 s CPU → ~3.3 s GPU (M4, 16 GB); render step ~7.6 → ~2.2 s |

Rendering is batched: one Python process handles all selected images, so the start-up
cost is paid once. Jobs with the same look reuse the digested parameters and the
SimulationPipeline, so the film/enlarger/scanner LUT caches stay warm between images. Use
50% or 25% size for quick tests.

**GPU acceleration.** On macOS 15 or newer (Apple Silicon), Setup installs the optional
MLX package from its own hashed lock. On Windows x86_64 with an NVIDIA GPU and a
CUDA 12-capable driver, Setup installs `cupy-cuda12x` from a separate hashed lock and the
bridge uses the fork's CuPy/CUDA backend; without an NVIDIA device Windows stays on the
CPU. The CUDA path is experimental in the fork and was not benchmarked on this machine.
The **GPU Acceleration** section in the Plug-in Manager
(on by default) makes the bridge render previews, photos, sample sheets and profiles with
`settings.compute_backend = mlx` and `settings.gpu_precision = float32`, keeping
intermediates on the GPU through Metal. The pinned engine is a GPU-capable fork of
spektrafilm; its CPU path is still the reference. The bridge turns its own CPU tile threads
off for a GPU render and lets the engine's row tiling keep large frames inside memory; a
batch then stays in one process so the GPU LUT caches are reused. If the engine has no
compute backend or the selected GPU backend (MLX/Metal or CuPy/CUDA) is missing or
unusable, the bridge silently uses the CPU.
To force one render to the CPU, put `settings.compute_backend = cpu` in its Advanced field.
GPU rendering uses float32 (Metal has no float64; the CUDA path is also set to float32): the random grain/glare pattern differs,
and the mean difference from the float64 CPU reference is typically a few 1e-4 on a 0..1
scale, with local differences at very strong highlights and halation scatter. Switch the
preference off when an exact float64 CPU render is needed.

**Memory.** spektrafilm works in float64 on the whole image. The plugin renders with
spektrafilm's enlarger/scanner LUTs (`settings.use_enlarger_lut`,
`settings.use_scanner_lut` = true), which is about 2× faster and needs about half the RAM
of the full spectral path; the difference is below 0.03 on a 0..1 scale (mean 0.0005).
You can switch back with `settings.use_enlarger_lut = false` in the Advanced field.

Before each image the bridge estimates the needed RAM (~0.62 GB per output megapixel)
and compares it with 70% of the currently free memory (Lightroom keeps some for itself). If it does not fit, the image is
**rendered in tiles at full size**: every pipeline step runs over overlapping tiles whose
margin covers that step's spatial reach (halation, DIR couplers, grain, diffusion filters,
blur), and only two float32 copies of the whole image stay in memory. Auto exposure is still
measured on the whole image. The result matches the normal render (difference below 1e-4
with grain off; the random grain/glare pattern is re-seeded per tile). Only if the installed
spektrafilm version cannot be tiled is the image downscaled instead (the summary then tells
you the percentage).

The tiles of a node are independent, so the bridge renders them concurrently in a thread
pool. The worker count is limited by the CPU count and by the room left for tile worksets;
the tile side is shrunk so that all workers' worksets fit the same memory budget, and
numba's own threads are reduced accordingly. If a tile would otherwise be so large that
only one or two exist, it is capped to keep the workers busy. Measured on the M4, a 6 MP
render drops from ~12–15 s (whole image) to ~6–7 s (peak ~2.5 GB at a 4 GB budget; ~1.9 GB
at 2 GB). Because of that, images of at least 0.25 MP use the tiled path whenever more than
one tile worker fits, even if the whole image would fit; smaller renders keep the
whole-image path. Very tight budgets still produce small tiles and can be slower.

A very large spatial reach is the exception. A camera diffusion filter such as Black
Pro-Mist 0.5 has a PSF radius above 1,300 px on a 24 MP render (at the default 35 mm film
format), so a tile core needs a halo of that width and tiling becomes extremely redundant.
The bridge accounts for the real tile size when it picks the worker count, so it no longer
starts several oversized tiles at once, and it keeps the whole-image path when such an
image would fit. If it does not fit, the **Render profile** popup on the render dialog's
Output tab decides:

- **Quality**: never reduce resolution for speed; keep full resolution and
  render in (slow) tiles.
- **Balanced** (the default): use the whole-image path at the largest size that fits, but only if that
  keeps at least 50% of the requested size; otherwise keep full resolution and tile.
- **Speed**: use the whole-image path at the largest size that fits (down to 10%), which may
  reduce resolution further; the render summary reports the percentage. If not even 10%
  fits, keep full resolution and tile.

The chosen look (including the filter) is always kept. The popup applies to the current
render and overrides the `SPEKTRAFILM_LR_LARGE_EFFECT_POLICY` environment variable. Expert
overrides can put `bridge.render_profile = quality | balanced | speed` in the Advanced
field (it wins over the popup); the older `bridge.large_effect_policy`/environment values
`auto` and `tile` remain accepted as aliases for `speed` and `quality`. Alternatively
reduce the diffusion filter's spatial scale (`camera.diffusion_filter.spatial_scale`),
switch it off for that render, or use 50%/25% size.

Set `SPEKTRAFILM_LR_TILE_THREADS=1` to disable tile threading (or to a number to cap it).
`SPEKTRAFILM_LR_BATCH_WORKERS` overrides the batch worker count. A batch stays in one
process when the tiled path already uses all cores; it splits the images over worker
processes only when every selected job would otherwise take the whole-image path (for
example many small images, or with tile threading disabled). Each worker gets a share of
the memory budget, and results stay in the input order. `SPEKTRAFILM_LR_MAX_MEMORY_GB`
overrides the memory budget. Without this guard macOS kills the process (exit code 137)
and Windows reports `MemoryError`.

On the CPU path the engine keeps using float64 arithmetic. A general float32 CPU variant
was measured and rejected: most kernels upcast to float64 anyway, and the result
(especially grain) changed. The GPU path is the deliberate exception: MLX computes in
float32 on the Apple GPU, which is where the large speed-up comes from.

---

## Limitations and drawbacks

**By design**

- **The full simulation is not live.** Grain and halation exist only in the rendered
  TIFF. The Develop module shows only the profile (colour and tone) live.
- **Profiles appear only on RAW photos.** They are scene-referred
  (`SupportsSceneReferred`) profiles, like SpektraLR's. They cannot be selected on
  JPEG/TIFF.
- **The profile is an approximation:**
  - 32³ grid points with trilinear interpolation;
  - no spatial effects;
  - the spatial (blur) part of the DIR couplers is missing;
  - it is built on Adobe Standard; with another camera profile the result differs.
- **In LR-render mode the input is already Adobe-toned.** The inverse curve only removes
  the default ACR3 curve. Tone Curve, Highlights/Shadows or another profile in Develop
  get baked into the "scene". This is intentional (your edits are kept) but not
  physically pure. RAW mode or a flat LR setting gives the cleanest result.
- **In RAW mode** Develop edits (exposure, WB fine-tuning, crop, retouching, masks)
  **are lost**. White balance can only be As shot / Daylight / Tungsten.
- **Exposure is largely compensated.** spektrafilm uses automatic print exposure
  compensation by default, so the "Camera exposure" slider has little effect (see the
  +2 EV sample). For a real change use *Print exposure* or turn off *Print auto
  compensation*.
- **Output is always a 16-bit TIFF** (large: 24 MP ≈ 140 MB). It goes next to the original
  by default; the destination folder can be changed on the *Output* tab, and must be
  writable. A JPEG copy is exported with Lightroom's own export engine.
- **Re-render replacement keeps the catalog entry** (the Lightroom SDK cannot remove photos
  from the catalog). The TIFF is replaced in place; Lightroom may need a moment to refresh
  its preview.
- **No Export filter / Publish service.** A post-process export action was left out on
  purpose, because it would mean ~10 s Python start-up per image. Possible future work.

**Practical drawbacks**

- Python environment: ~0.5 GB (core dependencies only), slow first run.
- Python 3.13 is required (uv downloads it automatically).
- GPU acceleration uses the optional MLX backend on Apple Silicon and the experimental
  CuPy/CUDA 12 backend on Windows x86_64 with an NVIDIA GPU. It runs in float32, so the
  grain/glare pattern and some very bright, high-contrast edges differ from the float64
  CPU reference. Other platforms (or no usable GPU) render on the CPU.
- UI languages: English and Hungarian only.

**Untested / risky parts** (need manual testing)

- The new *Output* tab (subfolder/custom folder, JPEG copy), in-place re-render refresh,
  preset import/export file panels inside the modal render dialog, and keyword/sidecar
  writing, plus the zoom/pan preview controls.
- The Lightroom Classic UI and runtime itself. LrC was not available during
  development; the Lua code is tested with a mock SDK under Lua 5.1.
- macOS: shell wrapper, PATH, exit code handling.
- Windows NVIDIA CUDA acceleration: GPU/driver detection, the hashed CuPy lock and the
  backend selection are tested with mocks, but the CuPy path has not been run on real
  NVIDIA hardware/Windows during this development.
- User folder names with non-ASCII characters with Lua `io.open` (Windows).
- Multi-line `edit_field` behaviour on the Advanced tab; `;` also works as a separator
  as a fallback.
- Memory: ~0.6 GB RAM per output megapixel. On 8–16 GB machines large images are
  rendered in tiles at full size with tile worker threads (see Performance). The free-memory reading on macOS
  (`vm_stat`) is not yet verified on real hardware.

---

## Troubleshooting

| Symptom | What to do |
|---|---|
| "spektrafilm is not set up yet" | Run *Set up / repair film engine…*. |
| Setup hangs or fails | Plug-in Manager › spektrafilm › *Open log folder*, check `setup-*.log`. A proxy or firewall may block uv/PyPI/GitHub downloads. |
| Render fails for an image | The final summary lists the error per image; details are in the `logs` folder. Exit code 2 means some images were done. |
| `exit code 137` (macOS) or `MemoryError` | Out of memory. Update the plugin (it now renders in tiles automatically), close other apps, or choose 50% size. |
| `unknown parameter` error | A parameter name changed in your spektrafilm version. Use *Use tested version* or update the plugin. |
| The profile is not visible | Restart LR. Look at a RAW photo, in the *spektrafilm* group of the Profile Browser. |
| The profile looks "odd" | Build a *Diagnostic: identity* profile. If it does not look exactly like Adobe Standard, it is an encoding or installation bug (please report). |
| Render too bright or dark | In LR-render mode auto exposure is off. Adjust *Print exposure*, or turn auto exposure on. |
| Need my own Python/spektrafilm | Plug-in Manager › spektrafilm: *Browse spektrafilm folder…*, or *Python executable* (see the Expert guide). |

---

## Manual test checklist (in LrC)

1. The plugin loads in the Plug-in Manager, and the status is "not set up" or "ready".
2. On first use the welcome window appears; the language selector switches the UI
   between English and Hungarian; the render-profile popup defaults to Balanced; Help
   opens the user guide and the Plug-in Manager's **?** button opens the settings guide;
   the guide navigation works offline. In the Plug-in Manager, **Welcome window › Show
   automatically** keeps On / Always on / Off across reopenings, and **Show welcome
   window** does not change that setting.
3. Setup runs, and the doctor result is OK (and shows the spektrafilm path).
4. On a RAW photo: *Build creative profile* with **Diagnostic: identity** on → restart
   LR → the profile looks exactly like Adobe Standard.
5. The same with Portra 400: warm, soft, film-like tone, and the *Amount* slider works.
6. Render in LR-render mode, 25%, 2 images → 2 TIFFs are created, stacked, with the
   `spektrafilm film` field.
7. Render in RAW mode → finishes, and Develop edits are not applied.
8. Re-render on a rendered image → the dialog opens with the previous settings, and a new
   `-2` file is created.
9. *Generate samples* on a photo with two films and the original ticked → one
   `<name>_samples.jpg` grid appears next to the photo, with labels under the tiles.
   Cancel during generation → no sheet is written.
10. Cancel during a render → it stops, and no half-finished import remains.
11. Advanced field `film_render.grain.agx_particle_area_um2 = 0.5` → visibly coarser grain.
12. *Browse spektrafilm folder…* with a local clone → Reinstall → doctor shows the new
    path; *Use tested version* switches back.

---

## Development and tests

```
spektrafilm-lrplugin/
├─ spektrafilm.lrplugin/          ← load this folder into LR
│  ├─ Info.lua, Menu*.lua         menus
│  ├─ Dialogs.lua, Params.lua     UI and parameter definitions
│  ├─ Preview.lua                 live preview panel (background bridge process)
│  ├─ I18n.lua                    English/Hungarian strings, tooltips
│  ├─ Help.lua, Welcome.lua       help button, language selector, welcome window
│  ├─ RenderTask.lua, SampleTask.lua, ProfileTask.lua
│  ├─ Runtime.lua                 uv/venv/process launch/progress/source folder
│  ├─ JSON.lua                    own JSON encoder/decoder
│  ├─ MetadataProvider.lua, PluginInfoProvider.lua
│  ├─ requirements-core.in/.lock  core Python dependency set (hashed lock)
│  ├─ requirements-gpu.in/.lock   optional Apple Silicon MLX extra (hashed lock)
│  ├─ requirements-cuda12.in/.lock optional Windows NVIDIA CUDA extra (hashed lock)
│  ├─ vendor/                    bundled spektrafilm engine wheel + manifest/notice
│  ├─ help/                       generated HTML guides, three per language
│  └─ bridge/                     Python bridge (sfbridge.py + spektrafilm_lr_bridge/)
├─ tests/                         pytest: bridge + Lua (lupa, mock LR SDK)
├─ tools/
│  ├─ build_help.py               docs/*guide*.md → help/*.html
│  ├─ build_engine_wheel.py       rebuild the bundled engine wheel + manifest
│  ├─ build_offline_bundle.py     offline wheelhouse + Python + uv bundle per platform
│  └─ make_samples.py             README sample renders
└─ docs/                          guides, sample images
```

```powershell
uv venv --python 3.13
uv pip install -r requirements-dev.txt   # -e ../spektrafilm for a local clone
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe tools\build_help.py   # after editing any bundled guide
.venv\Scripts\python.exe tools\build_engine_wheel.py   # rebuild the bundled engine wheel + manifest
.venv\Scripts\python.exe tools\build_offline_bundle.py --platform all --output-dir dist/offline --archive
```

The documentation tests build all six guide pages in a temporary directory and check
their language, navigation tabs, offline links, and heading anchors.

The Lua tests run under [lupa](https://github.com/scoder/lupa) (Lua 5.1) with the `Lr*`
modules mocked. They cover:

- every `.lua` file compiles;
- JSON round-trip;
- parameter defaults match spektrafilm;
- English/Hungarian string sets have the same keys and placeholders, and every key used
  in the code exists;
- source folder validation;
- a real bridge call through the generated `.cmd` wrapper (with a path containing a
  space).

---

## Credits and licences

- **[spektrafilm](https://github.com/andreavolpato/spektrafilm)** by Andrea Volpato,
  GPLv3. The entire simulation comes from it. By default the plugin installs the
  Apple-Silicon-capable fork [21Z121Z1/spektrafilm](https://github.com/21Z121Z1/spektrafilm)
  at commit `5d14af4e3b16b1fe282126943f03ac1d74d81c19`; it keeps the reference CPU path
  and adds the optional MLX/Metal compute backend (plus experimental CuPy/Halide
  backends). It is shipped as a prebuilt wheel in `spektrafilm.lrplugin/vendor` and
  installed from there. The film/paper data are
  CC BY-SA 4.0; baked profiles carry a "film modeling powered by spektrafilm" note. The
  sample test image comes from the spektrafilm repository. If you like spektrafilm,
  consider [supporting its author](https://buymeacoffee.com/andreavolpato).
- **[MLX](https://github.com/ml-explore/mlx)** (Apple, MIT): the optional Apple Silicon
  GPU backend used when GPU acceleration is enabled.
- **[CuPy](https://cupy.dev/)** (MIT): the optional NVIDIA CUDA 12 array backend used on
  Windows when GPU acceleration is enabled and an NVIDIA GPU is present.
- **[SpektraLR](https://github.com/ThomasHMD/SpektraLR)** (ThomasHMD, GPLv3): the
  recipe for baking Adobe profiles (ACR3 inverse, gamma 1.8 ProPhoto table, white
  normalisation). The encoder/decoder is bit-exact against their LR-validated profile;
  the baked table differs by ΔE76 = 0.24 on average.
- **[FLX Film Lab](https://github.com/felixjablonka/flx-film-lab)** (Felix Jablonka):
  the bundled black-and-white film and printing-media profiles (18 films, 3 printing
  media) come from version 2.5.1, commit `84b2260`. The profile files are unmodified
  and licensed CC BY-SA 4.0; details are in
  `spektrafilm.lrplugin/profile-packs/flx-bw/NOTICE.md`.
- **Adobe DNG SDK**: the RGBTable binary format and the ACR3 default curve. A copy of the
  ACR3 table parsed from the public DNG SDK source (commit `7039dd5`) is bundled; the
  DNG SDK licence notice is included at
  `spektrafilm.lrplugin/bridge/spektrafilm_lr_bridge/DNG_SDK_LICENSE.txt`.
- **[uv](https://github.com/astral-sh/uv)** (Astral): Python and venv management.

The plugin is licensed under **GPLv3** (see [LICENSE](LICENSE)), in line with
spektrafilm. Adobe, Lightroom, Kodak and Fujifilm are trademarks of their respective
owners. This plugin is unofficial and not affiliated with them.

# spektrafilm for Lightroom Classic

**0.5.0, experimental.** Spectral, physically based film simulation inside Adobe Lightroom Classic. **35 film stocks · 38 film profiles · 11 print media** — full-film renders with real grain, halation and diffusion, plus live creative profiles for instant previews in Develop.

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-GPLv3-2ea44f.svg" alt="GPLv3 license"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/Lightroom%20Classic-SDK%2010%2B-31a8ff.svg" alt="Lightroom Classic SDK 10 or newer"></a>
  <a href="#installation"><img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg" alt="macOS and Windows"></a>
  <a href="#film-library"><img src="https://img.shields.io/badge/films-35%20stocks%20%C2%B7%2038%20profiles-ffbe3d.svg" alt="35 film stocks and 38 film profiles"></a>
</p>

![Three real Spektrafilm renders: a Kodak Portra 400 portrait of a photographer, a Fujifilm Velvia 100 alpine landscape, and a Kodak Vision3 500T night cityscape with boosted halation](docs/img/readme-banner.jpg)

*Real renders from the plug-in: Kodak Portra 400, Fujifilm Velvia 100 and Kodak Vision3 500T with boosted halation.*

> **Status:** 0.5.0 is experimental. The Python bridge and the Lua code are covered by automated tests, while behaviour inside Lightroom Classic itself still needs manual checking — see the [manual test checklist](#manual-test-checklist-in-lrc).

**Documentation:** [User guide](docs/User_guide.md) · [Settings guide](docs/Settings_guide.md) · [Expert guide](docs/Expert_guide.md) · [Changelog](CHANGELOG.md) · [Roadmap](ROADMAP.md)

**Shortcuts:** [Install](#installation) · [Features](#feature-tour) · [Films](#film-library) · [Sample renders](#sample-renders)

---

## Contents

- [What it does](#what-it-does)
- [Feature tour](#feature-tour)
- [Film library](#film-library)
- [Sample renders](#sample-renders)
- [Recipes and advanced controls](#recipes-and-advanced-controls)
- [How the simulation works](#how-the-simulation-works)
- [Installation](#installation)
- [Updating spektrafilm and versions](#updating-spektrafilm-and-versions)
- [Performance](#performance-measured)
- [Limitations](#limitations-and-drawbacks)
- [Troubleshooting](#troubleshooting)
- [Manual test checklist](#manual-test-checklist-in-lrc)
- [Development and tests](#development-and-tests)
- [Credits and licences](#credits-and-licences)

---

## What it does

spektrafilm for Lightroom Classic puts the open-source
[spektrafilm](https://github.com/andreavolpato/spektrafilm) engine inside your
Lightroom workflow. It is not a hand-made "film look" LUT pack: the plug-in runs
the spectral film → development → print → scan chain, then gives you the result in
one of two ways.

| | **Render film simulation** | **Creative profile (live preview)** |
|---|---|---|
| Result | A new 16-bit TIFF (next to the original by default), stacked with it in Lightroom | An Adobe creative profile (`.xmp`) in the Develop **Profile Browser** |
| Grain | ✅ | — |
| Halation / scatter / glare | ✅ | — |
| Diffusion filters, lens blur | ✅ | — |
| DIR couplers (inter-layer effects) | ✅ | ✅ (per-pixel part only) |
| Film + paper colour and tone | ✅ | ✅ (as a 32³ 3D LUT) |
| Speed | seconds per image, faster with GPU acceleration | instant; strength adjustable with a slider |
| Develop edits are kept | yes, in Lightroom-render input mode | yes |
| Works on JPEG/TIFF photos | yes | no, RAW only |

With the bundled black-and-white pack enabled (the default), both workflows
offer **35 film stocks / 38 film profiles** and **11 print media**. Switch the
pack off in the Plug-in Manager for the built-in **20 film profiles** and **8
print media**. The plug-in preselects the recommended paper for each film, and
you can override it in the dialog or leave it on *Auto*.

### Why it looks different

- **Spectral colour, not a colour matrix.** Film layers respond to light by their
  published spectral sensitivities; the dyes have their own absorption spectra.
  The hue shifts, saturation and highlight roll-off come out of that model.
- **Negatives and prints, together.** A negative is developed, enlarged through a
  printable paper or cinema print film, and scanned. Slide films skip the paper
  and are scanned directly.
- **Physical scale matters.** Grain, halation and scatter are generated at the
  physical size of the chosen film format, so 35 mm and 6×6 do not look alike.
- **The whole chain is editable.** Exposure, grain, halation, optics and print
  controls are in the dialog; anything else the engine exposes can be set in the
  *Advanced* field.

---

## Feature tour

### Film Explorer

The **Film Explorer** is the fastest way to pick a look. Inside Lightroom it opens
as a native window; *Open HTML version* opens the same catalogue in your browser
as an offline, dark four-column page.

- **35 film stocks (38 render profiles)** grouped into data-driven categories:
  Colour Negative (14), Colour Reversal / Slide (4), Black & White (17), Cinema
  (6, across colour and black-and-white stock) and Favorites.
- Search, manufacturer / type / ISO filters, sort order, grid and list views.
  The category counts follow the active filters.
- **Favorites** are kept by stable stock id, survive reopening, and carry over to
  the HTML version (where they are read-only).
- A detail view with a real description, characteristics, recommended use, notes
  and the available profile variants (for example Portra 800 Standard / Push 1 /
  Push 2).
- **Try on Current Photo** takes exactly one selected photo and hands the chosen
  profile to the normal render dialog, so you still confirm the render.
- Every stock has its own credited sample simulation, rendered with the real
  engine. Each film also links to its Lomography page with community photographs
  taken on that stock.
- The HTML page is generated from `film-catalog.json`, the same file Lightroom
  reads, and carries the current search, filters, sort, favorites and selected
  film in its URL fragment.

The offline HTML version is what you see here — the same page ships in the
plug-in's `help` folder:

![Film Explorer HTML page showing the film roll hero, category filters and a grid of film cards](docs/img/film-explorer.jpg)

*The bundled offline HTML Film Explorer. The native Lightroom window exposes the
same catalogue plus Try on Current Photo.*

### Full film render

**Library / File › Plug-in Extras › spektrafilm: Render film simulation…**

- **Two input modes.**
  - *Lightroom render*: Lightroom exports a 16-bit ProPhoto TIFF with your
    Develop settings, and the bridge recovers scene-linear light from it. Your
    Develop edits are kept.
  - *Original RAW*: the engine's own raw pipeline works on scene-linear RAW data,
    but Develop edits are ignored (white balance can be As shot / Daylight /
    Tungsten).
- **Four parameter tabs** — Exposure, Grain, Halation, Optics — with **43 controls**,
  spektrafilm defaults and reset buttons. The *Advanced* tab accepts any parameter
  path from the engine (over 150 paths for a typical colour negative) as
  `path = value` lines.
- **Preview in both dialogs**: an A/B Original and Result panel that updates
  roughly half a second after a change. *Preview quality* selects Fast (480 px) or
  Detailed (1440 px). The toolbar adds Fit, 1:1, 2×–4×, step zoom, directional pan,
  Center and *Sync navigation*; the finished preview is cropped without another
  render. The render preview includes grain and halation; the profile preview shows
  the live creative profile (colour and tone only).
- **Presets**: a native selector, Save, Rename, Duplicate, Delete, Import and
  Export. Preset files are shareable `.json`; output destination and JPEG options
  are not part of a preset.
- **Output**: a 16-bit TIFF in a selectable colour space (ProPhoto, Adobe RGB,
  Display P3, sRGB, Rec.2020) with an embedded ICC profile and the original's
  EXIF/IPTC. Choose the original's folder, a subfolder (default `spektrafilm`) or
  a custom folder, and optionally a full-size sRGB JPEG copy. The TIFF stays the
  master. Output **size** can be 100 / 75 / 50 / 25 % for quick tests.
- **Batch-safe**: for more than one photo the plug-in estimates output size, time
  and free disk first. If some photos fail, finished photos are kept and the rest
  can be retried with the same settings. Cancelling in Lightroom also stops the
  Python side.
- **Metadata**: each render gets `spektrafilm film`, `spektrafilm source` and the
  hidden parameter JSON, plus film and paper keywords under `spektrafilm`. A
  `.sfrecipe.json` sidecar next to the TIFF stores the look, source identity and
  engine commit.

### Live creative profiles

*Build creative profile (live preview)…* bakes the colour and tone behaviour of
one film, or all of them, into an Adobe creative profile (a 32³ RGBTable inside an
`.xmp`). Profiles appear in the Develop **Profile Browser** after a Lightroom
restart and respond instantly to the *Amount* slider.

The profile is a per-pixel approximation: grain, halation and optical scatter are
left out, and it is built on Adobe Standard. It is scene-referred, so it can only
be selected on RAW photos. *All films* bakes one profile per film and resets the
paper to *Auto*, so each stock keeps its own recommendation.

### Samples on your own photo

**Generate samples…** renders one photo with any ticked subset of the films and
saves a labelled JPEG contact sheet next to the original. Each tile uses the
film's default settings and recommended paper; the original can be included as a
reference. The image is written only when the sheet is complete.

### Rendered photos and re-rendering

- *Render with last settings* repeats the previous look without opening a dialog.
- *Re-render with changed settings…* starts from the saved look of an earlier
  render and works from the original source.
- *Rendered photos…* lists the photos in the current catalogue that carry a
  spektrafilm render, showing the rendered file, film, engine, render date and
  recipe status. Renders made by another engine are marked **Outdated engine**; a
  missing or unreadable `.sfrecipe.json` is reported too. Outdated renders can be
  selected in one step and re-rendered.
- Re-rendering replaces the selected render **in place** by default (same file
  path and catalogue entry). Uncheck *Replace the selected render* to keep the old
  file. Recipes that need a newer plug-in version are listed but not overwritten.

### Engine setup, acceleration and help

- **Set up / repair film engine…** downloads the pinned, SHA256-verified `uv`,
  creates a Python 3.13 virtual environment and installs the bundled, tested
  spektrafilm wheel plus hashed dependency locks. After setup, rendering needs no
  network access. The runtime is about 0.5 GB and the first real render compiles
  numba kernels once (roughly a minute).
- **GPU acceleration** is on by default. On macOS 15+ Apple Silicon it uses MLX /
  Metal; on Windows x86_64 with a CUDA-12-capable NVIDIA GPU it uses the
  experimental CuPy path. It falls back to the CPU automatically, and
  `settings.compute_backend = cpu` in *Advanced* forces one render to the CPU.
- **Tiling and memory limits**: the bridge estimates memory before each image and
  renders large images in overlapping tiles at full size when needed, with
  threaded tile workers and automatic batch retry. See [Performance](#performance-measured).
- **Guides and support**: every dialog has a **Help** button that opens the bundled
  offline guide at the right section; the Plug-in Manager's **?** opens the
  Settings guide. Tooltips explain every control. The welcome window has an
  automatic-display setting (On / Always on / Off), and *Create support bundle…*
  zips logs, doctor output and version information without any photos.

---

## Film library

Five manufacturers, **35 film stocks**, **38 render profiles** and **11 print
media** — with the bundled black-and-white pack enabled. Colour negative and
slide films come from the built-in spektrafilm engine; the black-and-white films
come from the bundled FLX Film Lab pack.

[![A wall of 35 film sample images, colour films above and black-and-white films below](docs/img/film-library.jpg)](docs/img/film-library.jpg)

*All 35 Film Explorer samples on one wall. Every stock has its own credited Pexels
source photograph and was rendered with the real engine; see the
[sample credits](spektrafilm.lrplugin/catalog-images/CREDITS.md). Click the image
for the full-size version.*

**Colour negative** — 14 stocks, 16 profiles:

| Film | ISO | Profiles | Character and use |
|---|---|---|---|
| Kodak Portra 160 | 160 | Standard | Very fine grain, neutral natural colour and smooth skin tones. Portraits, weddings and enlargement. |
| Kodak Portra 400 | 400 | Standard | The all-round portrait negative: natural skin tones, forgiving latitude, fine grain. |
| Kodak Portra 800 | 800 | Standard, Push 1, Push 2 | Fast colour negative with natural skin tones; push for low light and more contrast and grain. |
| Kodak Ektar 100 | 100 | Standard | Extremely fine grain, vivid saturation and high sharpness; landscapes and travel. |
| Kodak Gold 200 | 200 | Standard | Warm, saturated consumer colour; nostalgic daylight snapshots. |
| Kodak Ultramax 400 | 400 | Standard | Bright, saturated consumer colour with good underexposure tolerance; everyday and flash. |
| Kodak Vision3 50D | 50 | Standard | Finest-grain daylight cinema negative with expanded highlight latitude. |
| Kodak Vision3 250D | 250 | Standard | Daylight cinema negative with clean shadows, strong skin tones and wide highlight latitude. |
| Kodak Vision3 200T | 200 | Standard | Tungsten-balanced cinema negative for interiors, neon and mixed light. |
| Kodak Vision3 500T | 500 | Standard | High-speed tungsten cinema stock; the classic night-and-neon look with strong halation. |
| Kodak Verita 200D | 200 | Standard | Bold ECN-2 colour, deep blacks and warm skin tones; a shorter range than Vision3. |
| Fujifilm C200 | 200 | Standard | Smooth fine grain and clean consumer colour with a cool-green Fuji palette. |
| Fujifilm Pro 400H | 400 | Standard | Fine grain, airy pastel colour and smooth skin tones. |
| Fujifilm X-Tra 400 | 400 | Standard | Fujifilm consumer colour with fine grain, vivid greens and natural skin tones. |

**Colour reversal / slide** — 4 stocks, scanned directly without a paper:

| Film | ISO | Character and use |
|---|---|---|
| Fujifilm Velvia 100 | 100 | Extremely saturated, contrasty and sharp; landscapes and vivid colour. |
| Fujifilm Provia 100F | 100 | Neutral, accurate slide film with very fine grain and smooth gradation. |
| Kodak Ektachrome 100 | 100 | Clean, slightly cool colour, lower contrast and fine grain. |
| Kodak Kodachrome 64 | 64 | Restrained natural colour, dense shadows and very high sharpness. |

**Black & white** — 17 stocks, 18 profiles (from the FLX Film Lab pack):

| Film | ISO | Profiles | Character and use |
|---|---|---|---|
| Agfa APX 25 | 25 | Standard | Extremely fine grain, crisp sharpness and clean blacks. |
| Agfa APX 100 | 100 | Standard | Fine grain, broad tonal range and good exposure latitude. |
| Agfa APX 400 | 400 | Standard | Wide-latitude ISO 400 black-and-white film with fine grain and good detail. |
| Fujifilm Neopan 100 Acros II | 100 | Standard | Very fine grain, rich gradation and high sharpness; orthopanchromatic response. |
| Fujifilm Neopan 1600 | 1600 | Standard | High-speed panchromatic film with visible grain and firm contrast. |
| Ilford Delta 100 | 100 | Standard | Exceptionally fine grain and high sharpness at EI 100. |
| Ilford Delta 400 | 400 | Standard | Fine grain and high sharpness at ISO 400; useful results over a wide EI range. |
| Ilford Delta 3200 | 3200 | Standard | High-speed black-and-white film with restrained grain for its speed and a wide tonal range. |
| Ilford FP4 Plus | 125 | Standard | Very fine grain, medium contrast and wide exposure latitude. |
| Ilford HP5 Plus | 400 | Standard | Classic ISO 400: fine grain, medium contrast, pushable up to EI 3200. |
| Ilford Ortho Plus | 80 | Standard | Orthochromatic: reds and oranges record dark; fine grain and high sharpness. |
| Ilford Pan F Plus | 50 | Standard | Exceptionally fine grain and high resolution; high contrast in bright light. |
| Kodak Double-X 5222 | 250 | Standard | Cinema black-and-white negative: fine grain, high sharpness and broad tonality. |
| Kodak T-Max 100 | 100 | Standard | Very fine grain, high resolving power and clean highlight separation. |
| Kodak T-Max P3200 | 800 | Standard | High-speed T-grain film rated ISO 800 and designed for EI 1600–6400. |
| Kodak Tri-X 400 | 400 | Standard, Push 2 | The classic gritty black-and-white look: fine grain, rich tonality and strong pushability. |
| Leica Monopan 50 | 50 | Standard | Ultra-fine grain and very high resolution with a super-panchromatic response. |

### Print media

A colour negative can be paired with any of the 11 print media. Slide films do
not use a paper. The recommended medium is preselected when you choose a film:

- **Kodak:** Professional Portra Endura, Professional Supra Endura, Professional
  Ultra Endura, Professional Endura Premier, Ektacolor Edge, Vision 2383 and
  Vision Premier 2393.
- **Fujifilm:** Crystal Archive Type II.
- **FLX Film Lab black & white pack:** Ilford Multigrade RC Deluxe, Ilford
  Multigrade FB Classic and Kodak 2302.

The defaults follow each film's `target_print` metadata: still Kodak colour
negatives use Portra Endura, Fujifilm negatives use Crystal Archive Type II,
Vision3 and Verita use Kodak Vision 2383, and the still black-and-white films use
Ilford Multigrade RC Deluxe (Double-X 5222 uses Kodak 2302). You can always
override the choice in the render dialog.

### The FLX Film Lab black & white pack

The pack is bundled with the plug-in and on by default. It adds **18 film
profiles across 17 black-and-white stocks** and **3 silver printing media**;
switch it off under **File › Plug-in Manager › spektrafilm › Profile packs** to
keep the built-in 20 film profiles and 8 print media.

The profiles come unmodified from [FLX Film Lab](https://github.com/felixjablonka/flx-film-lab)
by Felix Jablonka, version 2.5.1, under CC BY-SA 4.0. Attribution, source commit
and checksums are in the pack's `NOTICE.md` and `manifest.json`. FLX's own extra
renderer features (such as Multigrade grade handling and datasheet-derived grain)
are not part of the profiles here; the main engine's grain and contrast controls
apply.

---

## Sample renders

Every image in this section is a **real Spektrafilm render**: the bundled engine,
called through the plug-in bridge and its own parameter mapping, with the default
look of the stock unless a caption says otherwise. They are simulated film, not
scans of physical film, and the source photographs are used under the
[Pexels License](https://www.pexels.com/license/). The neutral *Reference* tiles
are a plain sRGB conversion of the scene with the same exposure normalisation,
with no film simulation.

### One portrait, eight starting points

Same source photograph (Pexels, Gus Wanderley), 720 × 1080 px renders. The same
film can look very different on a different photograph — try it on yours.

| Reference | Kodak Portra 400 | Kodak Ektar 100 | Kodak Gold 200 |
|---|---|---|---|
| ![](docs/img/samples/portrait-reference.jpg) | ![](docs/img/samples/portrait-portra-400.jpg) | ![](docs/img/samples/portrait-ektar-100.jpg) | ![](docs/img/samples/portrait-gold-200.jpg) |

| Fujifilm Pro 400H | Fujifilm Velvia 100 | Kodak Kodachrome 64 | Kodak Tri-X 400 |
|---|---|---|---|
| ![](docs/img/samples/portrait-pro-400h.jpg) | ![](docs/img/samples/portrait-velvia-100.jpg) | ![](docs/img/samples/portrait-kodachrome-64.jpg) | ![](docs/img/samples/portrait-tri-x-400.jpg) |

Portra keeps the skin tones soft and the palette warm; Ektar pushes saturation;
Velvia and Kodachrome bring slide-film contrast and dense shadows; Tri-X turns
the same frame into a grainy black-and-white portrait.

### Alpine landscape

Same source photograph (Pexels, Vadim Malitskii), 1080 × 810 px renders.

| Reference | Kodak Ektar 100 | Fujifilm Velvia 100 | Kodak Tri-X 400 |
|---|---|---|---|
| ![](docs/img/samples/alpine-reference.jpg) | ![](docs/img/samples/alpine-ektar-100.jpg) | ![](docs/img/samples/alpine-velvia-100.jpg) | ![](docs/img/samples/alpine-tri-x-400.jpg) |

### Night and cinema

Same source photograph (Pexels, Khoi Pham), 1080 × 720 px renders.

| Reference | Kodak Vision3 500T | Kodak Vision3 500T · halation boost |
|---|---|---|
| ![](docs/img/samples/night-reference.jpg) | ![](docs/img/samples/night-vision3-500t.jpg) | ![](docs/img/samples/night-vision3-500t-halation.jpg) |

| Kodak Vision3 500T · Black Pro-Mist 0.5 | Fujifilm C200 | Kodak Tri-X 400 |
|---|---|---|
| ![](docs/img/samples/night-vision3-500t-pro-mist.jpg) | ![](docs/img/samples/night-c200.jpg) | ![](docs/img/samples/night-tri-x-400.jpg) |

Vision3 500T with *Halation amount* 1.8 and *Highlight boost* +2.5 EV makes the
city lights bloom; the same stock with the camera diffusion filter (Black
Pro-Mist 0.5) softens and warms the highlights. C200 and Tri-X show two very
different consumer colour and black-and-white answers to the same night.

### Controls that change the film itself

All three are Portra 400 on the portrait source, 720 × 1080 px:

| Negative scan · `io.scan_film = true` | Warmer print · enlarger Y −6, M −2 | Overexposed · camera +2 EV |
|---|---|---|
| ![](docs/img/samples/technique-negative-scan.jpg) | ![](docs/img/samples/technique-warm-print.jpg) | ![](docs/img/samples/technique-overexposed.jpg) |

The negative scan shows the developed film with its orange mask; the warmer print
moves the colour balance exactly as dichroic enlarger filters would; the +2 EV
frame is largely absorbed by the negative's latitude and the automatic print
exposure, changing mostly shadow density and grain.

### Regenerate or explore further

The README renders come from one reproducible script:

```bash
.venv/bin/python tools/build_readme_samples.py
```

It downloads the Pexels sources named in `tools/film_sample_sources.json` (cached
under `/tmp/spektrafilm-readme-sources`, or use `--source-dir`), renders the
series through the bridge, writes `docs/img/samples/CREDITS.md`, and rebuilds the
banner and the 35-film wall. Use `--only portrait alpine night technique hero` to
render a subset.

The full credits for these four source photographs — Gus Wanderley, Vadim
Malitskii, Khoi Pham and Adrinil Dennis — are in
[docs/img/samples/CREDITS.md](docs/img/samples/CREDITS.md). The 35 Film Explorer
samples used in the wall above have their own credits in
[spektrafilm.lrplugin/catalog-images/CREDITS.md](spektrafilm.lrplugin/catalog-images/CREDITS.md).
To make a comparison sheet from one of *your* photos, use **Generate samples…**
inside Lightroom.

---

## Recipes and advanced controls

Settings below are starting points for the render dialog; anything not listed
stays at its default. The same parameter paths can be typed into *Advanced*.

| Look | Film / paper | Starting point |
|---|---|---|
| **Classic portrait** | Portra 400 / Portra Endura | defaults; optionally *Print Y filter shift* −3…−5 for warmer skin. |
| **Fine-grain 6×6 portrait** | Portra 160 | *Film format (mm)* = 60 (6×6) or 70 (6×7); grain gets finer and halation smaller. |
| **Saturated landscape** | Ektar 100 | *Film format* 60; *Film gamma factor* 1.05–1.1 for extra punch. |
| **Slide landscape** | Velvia 100 | defaults; *Film format* 60–120; expect dense shadows. |
| **Cinematic night / neon** | Vision3 500T / Vision 2383 | *Halation amount* 1.5–2, *Highlight boost (EV)* 2–3. |
| **Cinema print look on stills** | Portra 400 / Vision 2383 | choose Vision 2383 as the paper manually. |
| **Dreamy, soft highlights** | any | *Camera diffusion filter* on, Black Pro-Mist, strength 0.25–0.5; *Camera halo warmth* +0.3. |
| **Pushed and gritty** | Portra 800 Push 2 | *Particle area* 0.4–0.6; *Film format* 35, or 16 for a 16 mm look. |
| **Flatter, matte print** | any negative | *Preflash exposure* 0.02–0.05, or *Morph print curves* + *Print gamma factor* 0.8. |
| **Vintage consumer snapshot** | Gold 200 or C200 | *Film format* 35, *Film glare* 0.1–0.2 %, *Camera lens blur* 5–10 µm. |
| **Less "film colour", more neutral** | Portra 160 | *DIR coupler amount* 0.5; neutralise with the print Y/M shifts. |

### Advanced field examples

The *Advanced* tab accepts one `path = value` per line (or `;`-separated). Values
are JSON (`true`, numbers, `[a, b, c]`, `"text"`) or plain text.

```ini
# coarser grain, softer clumps
film_render.grain.agx_particle_area_um2 = 0.5
film_render.grain.blur = 1.0

# custom halation strength per channel (R, G, B)
film_render.halation.halation_strength = [0.08, 0.02, 0]

# look at the developed negative itself
io.scan_film = true

# 16 mm cinema frame
camera.film_format_mm = 16

# enlarger diffusion instead of a camera filter
enlarger.diffusion_filter.active = true
enlarger.diffusion_filter.filter_family = "glimmerglass"
enlarger.diffusion_filter.strength = 0.3
```

The full parameter list for the installed engine is available from the bridge:
`python sfbridge.py list-params --film kodak_portra_400` (see the
[Expert guide](docs/Expert_guide.md#4-parameters)).

---

## How the simulation works

[spektrafilm](https://github.com/andreavolpato/spektrafilm) by Andrea Volpato is
an open-source (GPLv3) Python project that models analog colour photography from
published film data sheets. It does not apply a fixed colour LUT made by eye: it
simulates the physical and chemical chain that a real photograph goes through.

```
 scene (linear RGB)
   │  spectral upsampling (RGB → light spectrum)
   ▼
 CAMERA     lens blur, optional diffusion filter, exposure / auto exposure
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

Negatives go through the whole chain (negative → print → scan). Slide films skip
the paper and are scanned directly. With a negative and `io.scan_film = true` you
see the developed, orange-masked negative itself.

| Concept | What it is | What you see |
|---|---|---|
| **Spectral sensitivity** | How strongly each layer reacts to each wavelength. | Film-specific colour separation: Portra's soft skin tones, Ektar's vivid colour, an orthochromatic film's dark reds. |
| **Density curve** | Optical density of a developed layer against log exposure. | The highlight latitude of negatives and the steep contrast of slides. |
| **Masking couplers** | Coloured couplers that correct the dyes' unwanted absorptions. | The orange base of colour negatives; cleaner colour in the print. |
| **DIR couplers** | Development-inhibitor-releasing couplers that slow development in nearby layers. | More saturation and local edge contrast. |
| **Halation and scatter** | Light reflecting off the film base or scattering inside the emulsion. | Red-orange glow around bright edges and slightly softer highlights. |
| **Grain** | Stochastic silver-halide crystal model at physical film size. | Fine grain in 6×6, coarser grain in 35 mm or a pushed high-speed film. |
| **Enlarger CC filters and print exposure** | Yellow/magenta dichroic filters and the exposure given to the virtual paper. | Print colour balance and brightness, with a paper-like tone curve. |
| **Preflash and paper glare** | A flat pre-exposure and the glare of the print surface. | Lower contrast and lifted blacks; a more "printed" feel. |

The engine is the same one used outside Lightroom by the upstream project and by
related implementations listed in its repository. Inside the plug-in, all of the
above is what the render mode gives you; the creative-profile mode keeps only the
per-pixel colour and tone part.

---

## Installation

Requirements:

- Lightroom Classic (SDK 6+; developed against SDK 10). Windows 10/11 or macOS.
- Internet for the first setup (roughly 200–300 MB: Python, uv, core Python
  dependencies and the optional GPU extra; the spektrafilm engine wheel is bundled
  with the plug-in).
- About 700 MB free disk space.

1. Copy the `spektrafilm.lrplugin` folder to a permanent location, for example
   `Documents\Lightroom Plugins\`.
2. In Lightroom Classic: **File › Plug-in Manager… › Add**, then select the
   `spektrafilm.lrplugin` folder.
3. Run **Library › Plug-in Extras › spektrafilm: Set up / repair film engine…** (the
   welcome window offers the same button). Setup downloads the pinned,
   SHA256-verified uv, creates the Python 3.13 virtual environment, installs the
   bundled engine wheel and the locked dependencies, and runs a test simulation.
4. Select a RAW photo and try **Render film simulation…** at 25 % first. The first
   real render compiles numba kernels for about a minute; later renders reuse the
   caches.

Runtime locations:

| | Windows | macOS |
|---|---|---|
| venv, uv, logs | `%APPDATA%\spektrafilm-lr\` | `~/Library/Application Support/spektrafilm-lr/` |
| Temporary work folders | `%TEMP%\spektrafilm-lr\` | `$TMPDIR/spektrafilm-lr/` |

Setup installs only the bridge's core dependencies (plus the optional MLX or CUDA
extra when available). The upstream GUI and LUT-creator stack is not installed.
After setup the ACR3 tone curve is bundled with the bridge, so rendering works
offline.

**Uninstall:** Plug-in Manager › Remove, then delete the `spektrafilm-lr` folder
above and the profile group under CameraRaw Settings.

---

## Updating spektrafilm and versions

By default the plug-in installs its **bundled, tested** engine wheel — spektrafilm
0.3.4, built from the GPU-capable fork
[21Z121Z1/spektrafilm](https://github.com/21Z121Z1/spektrafilm) at commit
`5d14af4e3b16b1fe282126943f03ac1d74d81c19`. Setup installs this local wheel, so
updating the upstream project on GitHub does not change your installation.

To use another version:

1. Open **Plug-in Manager › spektrafilm › spektrafilm version › Browse spektrafilm
   folder…** and select a clone (the folder containing `pyproject.toml`).
2. Choose **Reinstall now**. The clone is installed in editable mode, so later
   `git pull`s take effect after a Lightroom restart. Run Setup again only when
   new dependencies are added.
3. **Use tested version** switches back to the bundled engine.

The film and paper lists are queried from the installed engine, so new stocks
appear automatically. New parameters can be used immediately through *Advanced*.
If an upstream rename removes a parameter that a dialog control uses, the render
stops with a clear `unknown parameter` error instead of doing something wrong.

---

## Performance (measured)

Times depend on the CPU, free memory and engine caches. Whole-image figures
marked *older* are from an earlier Windows CPU measurement; tile figures are from
a 10-core Apple M4 / 16 GB (2027-01).

| Operation | Time |
|---|---|
| First run (numba JIT) | ~70 s once |
| Python start + imports, per call | ~1–2 s with warm numba caches; ~10 s cold |
| Render, 0.5 MP (whole image) | ~3–5 s |
| Render, 1.5 MP | ~4.4 s whole image → ~2.6 s with threaded tiles (M4) |
| Render, 6 MP | ~12–15 s whole image → ~6–7 s with threaded tiles (M4); older: ~30 s, peak ~4.3 GB |
| Render, 12 MP | ~60 s, peak ~8.2 GB (older whole-image measurement) |
| Render, 24 MP | ~2 min, peak ~16 GB (older whole-image measurement) |
| Profile bake (32³) | ~14 s / film; all 20 built-in films ~5 min |
| Render, 3.8 MP, full bridge CLI | ~8.7 s CPU → ~3.3 s GPU (M4, 16 GB); render step ~7.6 → ~2.2 s |

**GPU acceleration.** GPU Acceleration is on by default. On macOS 15+ Apple Silicon
the bridge renders with MLX/Metal in float32; on Windows x86_64 with an NVIDIA
GPU it uses the experimental CUDA 12 path. If the backend is unavailable it
silently falls back to the CPU. GPU renders skip the bridge's CPU tile threads and
let the engine tile large frames. Set `settings.compute_backend = cpu` in
*Advanced* for one CPU render. Float32 changes the random grain/glare pattern and
can differ slightly at very strong highlights; turn GPU acceleration off when an
exact float64 CPU render is required.

**Memory and tiling.** The bridge estimates about 0.62 GB per output megapixel and
compares it with 70 % of currently free memory. If an image does not fit, it is
rendered at full size in overlapping tiles; every pipeline step's spatial reach
(halation, DIR, grain, diffusion, blur) is covered by the tile margins. Auto
exposure is still measured on the whole image. Tiles run in a thread pool when
memory allows, and batches stay in one process to reuse the engine's LUT caches.
The **Render profile** popup on the Output tab chooses how hard to avoid tiling:

- **Quality** — never reduce resolution; tile if needed.
- **Balanced** (default) — use the whole-image path if it keeps at least 50 % of
  the requested size; otherwise keep full size and tile.
- **Speed** — use the largest whole-image size that fits, down to 10 %.

The chosen look, including a large diffusion filter, is kept in every case. On
16 GB machines large diffusion filters can still be slow; using 50 % / 25 % or a
smaller `camera.diffusion_filter.spatial_scale` helps. Expert environment
variables for tile threads, batch workers and the memory limit are documented in
the [Expert guide](docs/Expert_guide.md#10-performance-tuning).

---

## Limitations and drawbacks

**By design**

- **The full simulation is not live.** Grain and halation exist only in the
  rendered TIFF; the Develop module shows only the baked profile (colour and tone).
- **Profiles are for RAW only.** They are scene-referred creative profiles and
  cannot be selected on JPEG/TIFF photos.
- **The profile is an approximation:** 32³ grid with trilinear interpolation, no
  spatial effects, no spatial part of the DIR couplers, and built on Adobe
  Standard. A different camera profile changes the result.
- **Lightroom-render mode receives an Adobe-toned input.** The inverse curve only
  removes the default ACR3 curve; Tone Curve, Highlights/Shadows or another profile
  in Develop get baked into the "scene". This keeps your edits but is not
  physically pure. RAW mode gives the cleanest input.
- **RAW mode ignores Develop edits** (exposure, white-balance fine-tuning, crop,
  retouching, masks). White balance can only be As shot / Daylight / Tungsten.
- **Exposure is largely compensated** by automatic print exposure, so *Camera
  exposure* has little effect; use *Print exposure* or turn off *Print auto
  compensation* for a visible change.
- **Output is always a 16-bit TIFF** (a 24 MP render is about 140 MB). A JPEG copy
  is exported separately with Lightroom's export engine.
- **Re-render replacement keeps the catalogue entry**; the TIFF is replaced in
  place and Lightroom may need a moment to refresh its preview.
- **No Export filter or Publish service.** A post-process export action was left
  out because it would mean a Python start-up per image.

**Practical**

- The Python runtime is about 0.5 GB and the first render is slow.
- Python 3.13 is required (uv downloads it automatically).
- GPU acceleration is float32; the grain/glare pattern and some very bright edges
  differ from the CPU reference.
- The interface and bundled guides are English only.

**Still needing manual verification in Lightroom**

- The Lightroom Classic UI and runtime itself: the Lua code is tested with a
  mocked SDK under Lua 5.1. See the [manual checklist](#manual-test-checklist-in-lrc).
- The new Output tab (subfolder/custom folder, JPEG copy), in-place re-render
  refresh, preset import/export inside the modal dialog, keyword/sidecar writing,
  and the zoom/pan preview controls.
- macOS shell wrapper and exit-code handling; Windows NVIDIA CUDA 12 on real
  hardware; folder names with non-ASCII characters; multi-line *Advanced* fields
  on Windows.

---

## Troubleshooting

| Symptom | What to do |
|---|---|
| "spektrafilm is not set up yet" | Run *Set up / repair film engine…*. |
| Setup hangs or fails | Plug-in Manager › spektrafilm › *Open log folder*; read `setup-*.log`. A proxy or firewall may block uv/PyPI/GitHub downloads. |
| Render fails for an image | The final summary lists the error per image; details are in the `logs` folder. Exit code 2 means some images were completed. |
| `exit code 137` (macOS) or `MemoryError` | Out of memory. Update the plug-in (tiling is automatic), close other apps, choose 50 % size or lower the Render profile. |
| `unknown parameter` error | A parameter changed in your spektrafilm version. Use *Use tested version* or update the plug-in. |
| The profile is not visible | Restart Lightroom. Look at a RAW photo in the *spektrafilm* group of the Profile Browser. |
| The profile looks odd | Bake *Diagnostic: identity*. If it is not identical to Adobe Standard, it is an encoding or installation bug — please report it. |
| Render too bright or dark | In Lightroom-render mode auto exposure is off; adjust *Print exposure* or enable auto exposure. |
| Need my own Python/spektrafilm | Plug-in Manager › spektrafilm: *Browse spektrafilm folder…*, or set a custom Python executable (see the Expert guide). |

---

## Manual test checklist (in LrC)

<a id="manual-test-checklist-in-lrc"></a>

<details>
<summary><strong>Expanded checklist for a Lightroom Classic release check</strong></summary>

1. The plug-in loads in the Plug-in Manager and reports either "not set up" or "ready".
2. On first use the welcome window appears; the render-profile popup defaults to Balanced; Help opens the User guide and the **?** button opens the Settings guide; navigation works offline. *Welcome window › Show automatically* keeps On / Always on / Off across reopenings.
3. Setup runs and the doctor result is OK (and shows the spektrafilm path).
4. On a RAW photo, build the *Diagnostic: identity* profile, restart Lightroom, and confirm it looks exactly like Adobe Standard.
5. Build Portra 400: warm, soft, film-like tone, and the *Amount* slider works.
6. Render in Lightroom-render mode at 25 % with two images: two TIFFs are created, stacked, with the `spektrafilm film` field.
7. Render in RAW mode: it finishes and Develop edits are not applied.
8. Re-render on a rendered image: the dialog opens with the previous settings and a new `-2` file is created (unless in-place replacement is on).
9. *Generate samples* on a photo with two films and the original ticked: one `<name>_samples.jpg` grid appears next to the photo, with labels under the tiles. Cancel during generation: no sheet is written.
10. Cancel during a render: it stops and no half-finished import remains.
11. Advanced field `film_render.grain.agx_particle_area_um2 = 0.5` visibly coarsens the grain.
12. *Browse spektrafilm folder…* with a local clone → Reinstall → doctor shows the new path; *Use tested version* switches back.

</details>

---

## Development and tests

```
spektrafilm-lightroom/
├─ spektrafilm.lrplugin/                ← load this folder in Lightroom Classic
│  ├─ Info.lua, Menu*.lua               menus and metadata
│  ├─ FilmCatalog.lua, FilmExplorer.lua, FilmExplorerWeb.lua, FilmFavorites.lua
│  ├─ Dialogs.lua, Params.lua           the render/profile UI and its controls
│  ├─ Preview.lua                       live preview panel (background bridge process)
│  ├─ RenderTask.lua, SampleTask.lua, ProfileTask.lua, RenderHistory.lua, Recipe.lua
│  ├─ Runtime.lua                       uv/venv/process launch/progress/source folder
│  ├─ I18n.lua, Help.lua, Welcome.lua   English strings, help and the welcome window
│  ├─ JSON.lua, MetadataProvider.lua, PluginInfoProvider.lua, Support.lua
│  ├─ requirements-*.in/.lock           core, MLX and CUDA dependency locks
│  ├─ vendor/                           bundled spektrafilm wheel + manifest/notice
│  ├─ profile-packs/flx-bw/             FLX Film Lab black & white pack
│  ├─ catalog-images/                   Film Explorer samples, thumbnails and credits
│  ├─ film-catalog.json                 single source for both Film Explorers
│  ├─ help/                             generated English guides and HTML Film Explorer
│  └─ bridge/                           Python bridge (sfbridge.py + spektrafilm_lr_bridge/)
├─ docs/                                user, settings and expert guides, README images
├─ tests/                               pytest: bridge, Lua (lupa, mock SDK), HTML explorer
├─ tools/
│  ├─ build_help.py                     docs/*guide*.md → help/*.html
│  ├─ build_film_catalog.py             engine + editorial content + samples → film-catalog.json
│  ├─ build_film_explorer.py            film-catalog.json → help/film-explorer_en.html
│  ├─ build_film_samples.py             render the 35 Film Explorer sample photographs
│  ├─ build_readme_samples.py           render the README galleries, banner and film wall
│  ├─ build_engine_wheel.py             rebuild the bundled engine wheel + manifest
│  ├─ film_explorer/                    HTML template, CSS and JS of the web Film Explorer
│  └─ film_content.json, film_sample_sources.json
└─ CHANGELOG.md, ROADMAP.md, LICENSE
```

```powershell
uv venv --python 3.13
uv pip install -r requirements-dev.txt     # -e ../spektrafilm for a local clone
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe tools\build_help.py          # after editing a bundled guide
.venv\Scripts\python.exe tools\build_film_catalog.py  # after content or sample changes
.venv\Scripts\python.exe tools\build_film_explorer.py # after any catalog change
.venv\Scripts\python.exe tools\build_engine_wheel.py  # rebuild the bundled engine
```

On macOS/Linux use `.venv/bin/python` in place of `.venv\Scripts\python.exe`.

The documentation tests build the guide pages in a temporary directory and check
their language tag, navigation tabs, offline links and heading anchors. The HTML
Film Explorer tests check that it embeds the same `film-catalog.json` as
Lightroom, that the page and its hero image are up to date, and — when Node.js is
available — that the web search, filters, counts and sort order match
`FilmCatalog.lua` case for case.

The Lua tests run under [lupa](https://github.com/scoder/lupa) (Lua 5.1) with the
`Lr*` modules mocked. They cover every `.lua` file, JSON round-trips, parameter
defaults against spektrafilm, string-table consistency, source-folder validation,
Film Explorer and render-history behaviour, and a real bridge call through the
generated `.cmd` wrapper with a path containing a space. What cannot be automated
is the Lightroom UI itself.

---

## Credits and licences

- **[spektrafilm](https://github.com/andreavolpato/spektrafilm)** by Andrea Volpato,
  GPLv3. The entire simulation comes from it. By default the plug-in installs the
  GPU-capable fork [21Z121Z1/spektrafilm](https://github.com/21Z121Z1/spektrafilm)
  at commit `5d14af4e3b16b1fe282126943f03ac1d74d81c19` as a prebuilt wheel under
  `spektrafilm.lrplugin/vendor`. The film/paper data are CC BY-SA 4.0; baked
  profiles carry a "film modeling powered by spektrafilm" note. If you like
  spektrafilm, consider [supporting its author](https://buymeacoffee.com/andreavolpato).
- **[FLX Film Lab](https://github.com/felixjablonka/flx-film-lab)** by Felix Jablonka:
  the bundled black-and-white film and printing-media profiles (18 profiles,
  3 printing media) come from version 2.5.1, commit `84b2260`, under CC BY-SA 4.0.
  Files are unmodified; see `spektrafilm.lrplugin/profile-packs/flx-bw/NOTICE.md`.
- **[SpektraLR](https://github.com/ThomasHMD/SpektraLR)** (ThomasHMD, GPLv3): the
  recipe for baking Adobe profiles (ACR3 inverse, gamma 1.8 ProPhoto table, white
  normalisation). The encoder/decoder is bit-exact against their LR-validated
  profile; the baked table differs by ΔE76 = 0.24 on average.
- **[MLX](https://github.com/ml-explore/mlx)** (Apple, MIT) and
  **[CuPy](https://cupy.dev/)** (MIT): optional Apple Silicon and NVIDIA CUDA array
  backends for GPU acceleration.
- **Adobe DNG SDK**: the RGBTable binary format and the ACR3 default curve. A copy
  of the ACR3 table parsed from the DNG SDK source (commit `7039dd5`) is bundled
  with its licence notice in `spektrafilm.lrplugin/bridge/spektrafilm_lr_bridge/`.
- **[uv](https://github.com/astral-sh/uv)** (Astral): Python and venv management.
- **Sample photographs**: the Film Explorer's 35 sample sources are Pexels
  photographs, credited individually in
  [spektrafilm.lrplugin/catalog-images/CREDITS.md](spektrafilm.lrplugin/catalog-images/CREDITS.md).
  The README showcase uses Pexels photographs by Gus Wanderley, Vadim Malitskii,
  Khoi Pham and Adrinil Dennis; exact uses and links are in
  [docs/img/samples/CREDITS.md](docs/img/samples/CREDITS.md). All rendered images
  are Spektrafilm simulations, not scans of physical film.

The plug-in is licensed under **GPLv3** (see [LICENSE](LICENSE)), in line with
spektrafilm. Adobe, Lightroom, Kodak and Fujifilm are trademarks of their
respective owners. This plug-in is unofficial and not affiliated with them.

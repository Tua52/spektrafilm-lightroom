# Changelog

All notable changes to spektrafilm for Lightroom Classic are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.4.0] - 2027-01-01

### Added

- **Apple Silicon GPU acceleration (MLX/Metal):** the engine is now bundled as a
  prebuilt wheel built from the GPU-capable fork of spektrafilm. Setup installs that
  local wheel (no engine download from GitHub) and installs the optional `mlx` package from a
  separate hashed lock on macOS 15+ Apple Silicon. A new **GPU Acceleration** section in the
  Plug-in Manager (on by default) lets the bridge render previews, photos, sample sheets
  and profiles with `settings.compute_backend = mlx` and `gpu_precision = float32`.
  On a 3.8 MP real sample on the 10-core M4 / 16 GB test machine the full bridge CLI
  render with grain, halation, glare and the enlarger/scanner LUTs took about 8.7 s on
  the CPU (threaded tiles) and about 3.3 s on the MLX GPU; the render step itself was
  7.6 s vs 2.2 s. GPU renders skip the bridge's CPU tile threads and rely on the
  engine's row tiling; batches stay in one process so the GPU LUT caches are reused.
  The bridge falls back to the CPU when MLX/Metal or the engine backend is unavailable;
  `settings.compute_backend = cpu` in the Advanced field forces the CPU for one render.
- **Windows NVIDIA CUDA acceleration (experimental):** on Windows x86_64, the bridge
  probes `nvidia-smi` and the CUDA driver API; if an NVIDIA GPU/driver capable of
  CUDA 12 is found, Setup installs `cupy-cuda12x==13.6.0` and `fastrlock==0.8.4` from
  the separate hashed `requirements-cuda12.lock` (Windows cp313 wheel hashes). The
  bridge then selects the fork's CuPy/CUDA backend (`settings.compute_backend = cupy`)
  and falls back to the CPU when the driver/backend is unusable. Without an NVIDIA
  device Windows stays on the CPU. The fork's own documentation calls the CuPy path
  experimental/less validated than MLX, and it was not benchmarked on NVIDIA hardware
  during this change.
- The recipe now records which compute path was used (`engine_info.compute`).
- **Full offline installation:** `tools/build_offline_bundle.py` builds a self-contained
  bundle per platform (macOS arm64 with MLX, Windows x64 with CUDA) containing the
  complete hashed wheelhouse for the core and GPU locks, a standalone CPython 3.13.18,
  the pinned uv 0.14.0 binary and a manifest with SHA256 digests. Setup detects a bundle
  in `spektrafilm.lrplugin/offline/<platform>/` or in the new **Offline bundle folder**
  setting, copies the bundled Python into its runtime folder, creates the venv with
  `uv --offline`, and installs the engine and all wheels with
  `--offline --no-index --find-links` — no network access. The generated bundles are
  large build artifacts under `dist/` or the new `Offline bundle` GitHub Actions workflow.
- The normal network setup now downloads the pinned uv 0.14.0 release archive and verifies
  its SHA256 before extracting it, instead of running the unpinned uv install script.
  `Runtime.RUNTIME_REV` is 5, so existing managed environments are rebuilt.

### Changed

- Engine source moved to `21Z121Z1/spektrafilm` commit
  `5d14af4e3b16b1fe282126943f03ac1d74d81c19` (the same 0.3.4 code base plus the
  optional MLX/CuPy/Halide compute backends and the upstream fixes it carries). The
  resulting `spektrafilm-0.3.4-py3-none-any.whl` is committed under
  `spektrafilm.lrplugin/vendor` with its manifest, SHA256 and NOTICE; Setup installs it
  from there, so the default runtime no longer downloads the engine from GitHub.
  The grain UI parameter follows the fork's name,
  `film_render.grain.agx_particle_area_um2`.
- The thread-safe grain shim forwards calls that carry a GPU backend unchanged.
- The bridge reports the compute backend in `doctor`, and Setup reports a warning when
  the optional GPU extra cannot be installed (the CPU runtime keeps working).

### Notes

- GPU rendering uses float32 because Metal has no float64. The random grain/glare
  pattern differs from the CPU reference; with grain off, normal photos agree to a mean
  of a few 1e-4 on a 0..1 scale, with local differences at very strong highlights and
  halation scatter. Turn the preference off for exact float64 CPU renders.

## [0.3.0] - 2027-01-01

### Added

- **Welcome window controls and redesign:** the Plug-in Manager now has a persistent
  **Welcome window › Show automatically** setting with **On** (first run and after major
  updates, default), **Always on** (at the start of every spektrafilm workflow) and
  **Off**. **Show welcome window** opens the window without changing that setting. The
  redesigned window shows what spektrafilm is, its version, a short usage overview and
  quick-start steps, the language selector, the output **Render profile** preference
  (**Balanced** by default) and a film-engine setup/repair button. The old
  “Don't show this window again” checkbox, which silently turned automatic display off,
  is removed. The primary button reads **Get started with setup** until the engine is
  installed, then **Get started**.
- **Detailed preview quality:** both preview dialogs now have a **Preview quality** popup.
  **Fast (480 px)** remains the default and keeps the quick preview; **Detailed
  (1440 px)** renders nine times as many pixels and requests a correspondingly larger
  Lightroom source thumbnail, so zooming in shows real detail instead of an enlarged
  480 px image. The zoom presets follow the selected quality (1:1 maps one rendered
  preview pixel to one panel pixel; 2×–4× scale from there), the choice is remembered,
  and switching quality renders again. The preview status reports the detailed render,
  and the larger source is awaited instead of briefly rendering detailed quality from
  the old thumbnail.
- **Bundled black-and-white profile pack (FLX Film Lab, on by default):** the plug-in now bundles 18
  black-and-white film profiles and three silver printing media (Ilford Multigrade RC
  Deluxe, Ilford Multigrade FB Classic, Kodak 2302) under
  `spektrafilm.lrplugin/profile-packs/flx-bw`. A **Profile Packs** checkbox in the
  Plug-in Manager controls them; the pack is on by default and can
  be switched off without a runtime reinstall. Enabled profiles are loaded by the bridge
  directly from the plug-in folder and tagged `[B&W]`. Paper recommendation follows
  each profile's
  `target_print`: 17 still films use Multigrade RC Deluxe and Double-X 5222 uses Kodak
  2302; FB Classic is available as a manual alternative. The bridge accepts the FLX
  three-channel B&W representation (one silver layer carried as three identical
  channels) with the pinned engine: empty optional midscale data is accepted and the
  Hanatos window/surface defaults are turned off for these profiles. Profiles are from
  FLX Film Lab 2.5.1 (commit `84b2260`), unmodified, CC BY-SA 4.0, with manifest,
  checksums, licence and NOTICE. FLX's own extra B&W renderer features (Multigrade
  grade handling, datasheet grain) are not part of the profiles.
- **Faster rendering:** tiles of a pipeline node are now rendered concurrently in a thread
  pool, with memory-aware worker and tile-size planning plus thread-safe shims for the
  engine's numba, colour and grain global state. Images of at least 0.25 MP use the tiled
  path whenever more than one tile worker fits, even if the whole image would fit; batches
  whose jobs would otherwise take the whole-image path are split over worker processes
  (each gets a share of the memory budget). Jobs with the same look reuse the digested
  params and the `SimulationPipeline`, keeping the LUT caches warm. Measured on a 10-core
  Apple M4 / 16 GB: a 6 MP render drops from ~12–15 s (whole image) to ~6–7 s (peak
  ~2.5 GB at a 4 GB budget). New knobs: `SPEKTRAFILM_LR_TILE_THREADS` and
  `SPEKTRAFILM_LR_BATCH_WORKERS`. A float32 compute path was evaluated and rejected: the
  engine's kernels mostly upcast to float64, and results (especially grain) changed. Tile
  worker counts now account for each node's real spatial margin, so a large diffusion
  radius (e.g. Black Pro-Mist at 24 MP) no longer starts several oversized tiles at once;
  when the image fits, such a job stays on the whole-image path. When it does not fit, the
  new **Render profile** popup on the render dialog's Output tab decides: **Balanced** (the
  default) may use a smaller whole-image fallback only if at least 50% of the requested
  size remains, **Quality** keeps full resolution and tiles slowly, and **Speed** uses the
  largest whole-image size that fits and reports the downscale. The chooser is a
  local export option (stored with last-used settings, not in presets/recipes). The same
  choice can be made with `bridge.render_profile = quality | balanced | speed` in the
  Advanced field or the `SPEKTRAFILM_LR_LARGE_EFFECT_POLICY` environment variable
  (precedence: Advanced > popup > environment > Balanced); the legacy
  `bridge.large_effect_policy` `auto`/`tile` values map to Speed/Quality. `bridge.*` keys
  are ignored as engine parameters.
- **spektrafilm branding:** the bundled HTML guides, the render/profile/samples dialogs,
  the welcome window and the Plug-in Manager section now show the spektrafilm Lightroom
  logo at the top. The picture is a trimmed 200 px asset so Lightroom's `LrView` picture
  control stays cheap to draw; the builder copies it next to the guides.
- **Recommended paper follows the selected film:** in the render and creative-profile
  dialogs, changing the film now selects that film's recommended paper from the profile
  metadata (`info.target_print`). A paper chosen directly in saved settings is preserved
  on open, and any paper can still be overridden after the film is picked. Slide films
  fall back to *Auto* because their paper is ignored. In *Build one profile for every
  film stock* mode, ticking *All films* resets the paper to *Auto* so each profile uses
  the recommendation of its own film. The paper tooltip and the English/Hungarian user
  guides explain the behaviour.
- **Generate samples** (`spektrafilm: Generate samples...` in the Library and Export
  menus): a dialog with a checkbox per film stock (20 films), Select all / Clear, an
  optional original reference tile and a tile size choice (400/600/800 px). The plugin
  renders the selected photo through each ticked film with its default settings and
  recommended paper, then writes one labelled JPEG contact sheet next to the original
  (`<name>_samples.jpg`, never overwriting an earlier sheet). The bridge gained the
  `sample-sheet` command (`samples.py`) for the grid; progress and cancellation work as
  with normal renders. The input is a size-constrained Lightroom-rendered TIFF, so
  Develop edits are kept, and the look is a small-size comparison (full render for the
  final image). Tests cover the grid, labels, partial failures, cancellation and the
  Lua-to-bridge round trip; the user guides, READMEs and in-app strings are updated.
- Core-only managed Python environment: Setup installs the pinned spektrafilm engine
  with `--no-deps` and then the hashed `requirements-core.lock` (26 distributions,
  including transitive dependencies). The GUI/LUT stack (PySide6, napari, Pillow, ...)
  is no longer downloaded; a clean environment is about 0.49 GB instead of 2.0 GB.
- The ACR3 tone-curve table is bundled with the bridge (parsed from DNG SDK commit
  `7039dd5`), so rendering and profile baking no longer need the network. A local
  `dng_render.cpp` supplied via `--curve`/`curve_source` still overrides it. The DNG
  SDK licence notice is included.
- `tools/build_engine_wheel.py` builds the pinned engine wheel, embeds
  `data/engine_build.json` and writes `engine-wheel.json` with the SHA256. The bridge
  reads the stamp so recipes and support bundles still record the upstream commit
  after installation from a local wheel. A GitHub Actions workflow builds the wheel on
  tags and manual dispatch.
- Engine provenance tests, bundled-ACR3 tests and tests for the wheel builder.

### Changed

- **Setup or repair film-engine button with live progress:** in the Plug-in Manager the
  engine button now reads **Setup film engine** before a usable managed runtime exists
  and **Repair film engine** afterwards. It switches to Repair after a successful run
  and is disabled while setup is in progress. The Spektrafilm Engine section shows the
  current step and a text progress bar inside the panel (the native Lightroom progress
  indicator is also shown), so the work stays visible behind the open Plug-in Manager.
  The Plug-in Extras menu and the welcome window keep their existing combined wording.
- **Clearer film-engine setup action:** the Plug-in Extras menu item, the Plug-in
  Manager button and the welcome-window action are now named **Set up / repair film
  engine…** (Hungarian: **Motor beállítása / javítása** / **Motor beállítása most**),
  replacing the implementation-focused “Setup / check Python runtime” wording. Error
  messages, the guides and the bundled HTML help follow the new name.
- **Plug-in Manager settings redesigned:** the compact header now holds only branding,
  language, Help and the settings guide button. Profile Packs, Spektrafilm Engine,
  Advanced Configuration and Plugin Information are separate native collapsible
  sections. Engine readiness and source selection come before the advanced overrides;
  Setup, runtime locations, logs and the welcome window sit with the related technical
  controls. Long descriptions wrap, file-system paths gain soft break points, and the
  advanced inputs use full-width stacked fields so the panel stays inside its window.
- **Preset bar uses native Lightroom controls:** the preset list is a single popup that
  applies the chosen preset immediately, followed by a **Save...** push button and a
  **More...** popup action menu. The menu contains Rename, Duplicate, Delete, Import and
  Export; the first three use native name/confirm dialogs, and Import/Export keep their
  native file panels. Load, preset search and Reset All are gone from the bar, matching
  the simplified layout. The new preset UI strings are translated in English and
  Hungarian, and the guides were updated.
- Setup keeps the previous full dependency installation for user-selected local or
  custom sources; only the pinned engine uses the core lock.
- The runtime stamp includes a fingerprint of the dependency lock and `RUNTIME_REV` is
  now 3, so existing managed environments are rebuilt once and become core-only.
- Documentation, requirements and size estimates reflect the core-only runtime.

### Fixed

- The Setup success message now shows the final `venv` path instead of the temporary
  `venv.new` staging path that is removed after the swap.

## [0.2.0] - 2027-01-01

First release tracked with git and versioned under Semantic Versioning. It includes
the features developed after the original 0.1.0 snapshot (live preview, presets,
output options, recipe sidecars, support bundle, memory-aware tiled rendering and the
bundled guides) and the version-management and reliability work below.

### Added

- Git repository with `main` branch, annotated release tags, this changelog and a roadmap.
- Recipe sidecars now record the engine actually loaded by the bridge (`engine_info`:
  version, commit when known, install source) and the bridge version.
- Runtime stamp derived from the pinned engine commit, Python version, runtime revision
  and selected engine source. Changing any of them marks the managed environment for update.
- Version-consistency test: the plugin version in `Info.lua`, the bridge version and
  the README status line must match.

### Changed

- Plugin version is now `0.2.0` (`Info.lua` is the single source of truth; the bridge
  and the documentation follow it). The Lightroom `build` component is `0` again.
- Setup builds the new Python environment in a staging directory and replaces the
  working environment only after the new one passed the doctor self-test.
- Render TIFFs, baked profile XMP files and recipe sidecars are written to a temporary
  file and moved into place, so a crash or full disk does not leave a truncated output.
- Documentation no longer hardcodes the plugin version; the recipe example documents
  `engine_info` and `bridge`.

### Fixed

- The recipe sidecar no longer records the pinned commit when a different engine
  (for example a local checkout) is in use.
- The cached film/paper list is cleared after Setup, so a changed engine is visible
  without restarting Lightroom.
- A failed environment update no longer deletes the previously working runtime.

## [0.1.0] - 2026-12-31

Initial experimental release (the last state before git-based version management).

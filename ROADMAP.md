# Roadmap

This file collects development work that has deliberately been postponed. It is not a
commitment, only a prioritised list; the order is indicative.

## Future plans (high priority, postponed)

There are currently no open high-priority items.

## Medium priority

1. **Development environment and CI.** Pinned development dependencies (or `uv.lock`)
   and a GitHub Actions workflow: macOS + Windows, Python 3.13, pinned upstream
   spektrafilm, `pytest`. The CI should also run `tools/build_help.py --check` so the
   committed HTML help cannot go stale. (There is already a separate workflow for
   building the engine wheel; the test CI is still missing.)
2. **Release packaging.** `tools/package.py`: zip the `.lrplugin` while excluding
   `__pycache__`, `*.pyc` and `.DS_Store`, with version checking and SHA256; upload the
   release artifact for the tag.
3. **Document format versions.** Document the schema-version rule for
   presets/recipes/metadata (additive fields do not bump it, renames/deletions do), give
   `sfParams` a schema version, and sanitize `Params.load()`.
4. **Further size reduction (optional).** The core-only installation is done: the
   GUI/LUT stack is no longer installed and the venv is ~0.49 GB. Replacing upstream
   matplotlib and scikit-image remains (another ~0.1 GB saving) if upstream adopts the
   replacement.

## Lower priority

5. Point `LrPluginInfoUrl` at our own repository/documentation.
6. Re-render default behaviour: make "keep" (new file) the safer default, or show a
   stronger warning before overwriting.
7. JPEG export should not delete the old `.jpg` before the new one is ready (temp file,
   then swap); avoid deleting an unrelated similarly named JPEG.
8. Document the privacy implications of support-bundle logs (they may contain user
   paths), possibly with automatic redaction.
9. Reduce content overlap between the README and the guides.

## Completed (0.2.0)

- Git-based version control, `0.2.0`, changelog, roadmap.
- Runtime stamp based on the engine pin + Python version + revision + source.
- Setup with a staging environment, safe swap and rollback.
- The recipe records the actual engine and the bridge version.
- Profile cache invalidation after setup.
- Atomic TIFF/XMP/recipe writes.
- Version consistency test between the plugin, the bridge and the README.

## Completed (0.3.0)

- Core-only managed venv from a hashed lock (`requirements-core.lock`), installing the
  upstream engine with `--no-deps`; custom sources keep full dependency management.
- ACR3 tone curve built in (DNG SDK commit `7039dd5`, with the licence notice).
- Pinned engine wheel build script + build stamp and a GitHub Actions workflow; the
  recipe and support bundle also recognise the engine commit from a local wheel.

## Completed (0.4.0)

- Apple Silicon GPU acceleration: the GPU-capable fork engine is bundled in the plugin
  as a prebuilt wheel (`vendor/`), so Setup does not download it from GitHub. Setup
  installs MLX separately from a hashed lock, and the bridge renders with
  `settings.compute_backend = mlx` + `gpu_precision = float32`, with a CPU fallback and
  a per-render `settings.compute_backend = cpu` override.
- Windows NVIDIA CUDA 12 (experimental): NVIDIA GPU/driver detection (`nvidia-smi` and
  the CUDA driver API), installing `cupy-cuda12x==13.6.0` + `fastrlock` separately from
  a hashed lock, selecting the fork's CuPy backend and a CPU fallback.
- Downloading the pinned uv 0.14.0 archive with SHA256 verification (through the normal
  networked Setup path; the offline bundle route was abandoned).

Remaining: validate the CUDA path on real NVIDIA hardware and Windows, automatic Linux
installation (a manually installed CuPy is already recognised), and gradually upstream
the GPU fork's changes.

## Completed (0.5.0)

- Native Film Explorer with 35 film stocks (38 profiles): data-driven categories,
  search, manufacturer/type/ISO filters, sorting, favorites, detail views, distinct
  credited samples, Lomography example links and **Try on Current Photo**.
- Offline HTML Film Explorer generated from the same catalog, with search, filters,
  grid/list views, details, favorites passed from Lightroom and a responsive hero.
- Rendered photos manager with recipe/outdated-engine checks, one-step selection and
  batch re-rendering from the saved look.
- English-only interface, guides, HTML Film Explorer and documentation.
- Refreshed README with real Spektrafilm showcase renders, a banner, a 35-sample film
  wall and a reproducible `tools/build_readme_samples.py` generator.

# Changelog

All notable changes to spektrafilm for Lightroom Classic are documented here.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and this project adheres to [Semantic Versioning](https://semver.org/).

## [Unreleased]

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

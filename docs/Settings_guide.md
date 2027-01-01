# spektrafilm for Lightroom Classic: Settings guide

**English** · [Magyar](Settings_utmutato.md)

This guide explains every control under **File › Plug-in Manager › spektrafilm**.
The plug-in's controls are arranged in six collapsible sections: the compact
**spektrafilm** header, **Profile Packs**, **Spektrafilm Engine**, **GPU Acceleration**,
**Advanced Configuration**, and **Plugin Information**. The sections after these
belong to Lightroom. For day-to-day use, see the [user guide](User_guide.md). For
internal details and command-line workflows, see the
[expert guide](Expert_guide.md).

Contents:

1. [At a glance](#1-at-a-glance)
2. [Header and Profile Packs](#2-header-and-profile-packs)
3. [Spektrafilm Engine](#3-spektrafilm-engine)
4. [Advanced Configuration and Plugin Information](#4-advanced-configuration-and-plugin-information)
5. [Status: Lightroom's plug-in details](#5-status-lightrooms-plug-in-details)
6. [Plug-in Author Tools](#6-plug-in-author-tools)
7. [Which folder is which?](#7-which-folder-is-which)
8. [Recommended setup and recovery](#8-recommended-setup-and-recovery)

---

## 1. At a glance

| You want to... | Use |
|---|---|
| Install or repair the film engine, or change the installed source | **Setup film engine** / **Repair film engine** in the Plug-in Manager, or **Set up / repair film engine…** in the menu |
| Read step-by-step instructions | **Help** |
| Understand the controls in this window | **?** (this guide) |
| Use a local spektrafilm checkout | **Browse spektrafilm folder...**, then reinstall |
| Return to the stable, tested engine | **Use tested version**, then reinstall |
| Use an existing Python/Conda environment | **Python executable** under Advanced Configuration |
| See why setup or rendering failed | **Open logs** |
| Inspect the installed engine package | **Show in Finder** (Windows: **Show in Explorer**) |
| Export Lightroom plug-in diagnostics | **Save Diagnostic Log to File...** |
| Enable or disable the bundled black-and-white films | **Black & white films – FLX Film Lab** under Profile Packs (on by default) |
| Choose when the welcome window opens automatically | **Welcome window › Show automatically** under Plugin Information (On, Always on, Off) |
| Enable or disable GPU acceleration on Apple Silicon or Windows NVIDIA | **Use the GPU when available (Apple MLX / NVIDIA CUDA)** under GPU Acceleration (on by default) |

The **?** button is the quickest way back to this page. **Help** opens the user guide;
the navigation bar in every HTML guide links to the settings and expert guides as well.

---

## 2. Header and Profile Packs

The compact header groups the language selector, **Help**, the settings guide
button (**?**), and the product/version line. Primary render controls stay in the
plug-in's own dialogs; the sections below cover the settings that belong here.

### Language

Sets the language of the plug-in's dialogs, messages, and bundled guides: **English**
(default) or **Magyar**. It does not translate Lightroom itself. A changed language
applies the next time a dialog opens.

The light appearance follows your browser's color-scheme preference; the guides are
offline HTML files bundled with the plug-in and require no network connection.

### Help

Opens the **User guide** in your default browser. In render and profile dialogs, Help
opens the section for that dialog.

### ? (question mark)

Opens this **Settings guide**. It is available in the plug-in's section of the
Plug-in Manager, next to Help, so you do not have to leave Lightroom to look up a
setting.

### Profile Packs

**Black & white films – FLX Film Lab** enables the 18 black-and-white film profiles and
the three silver printing media bundled inside the plug-in. It is on by default; switch
it off to keep the built-in 20 films and 8 print media. Enabled entries are marked
`[B&W]` in the film and paper popups. The change takes effect the next time a render,
samples, or creative-profile dialog opens. It does not install anything or rebuild the
Python runtime, and it leaves Lightroom's profile browser untouched.

The paper follows the film's `target_print`: the 17 still films use Ilford Multigrade
RC Deluxe, Kodak Double-X 5222 uses Kodak 2302, and Ilford Multigrade FB Classic can be
chosen manually for the still films. The profiles were built by Felix Jablonka (FLX
Film Lab) and are bundled unmodified under CC BY-SA 4.0; source and licence details are
in the plug-in's `profile-packs/flx-bw/NOTICE.md`. FLX's own extra B&W renderer
features (for example Multigrade grade handling and its datasheet grain tables) are not
part of the profiles.

---

## 3. Spektrafilm Engine

### Set up / repair film engine

Builds, repairs or updates the plug-in's managed film-engine runtime. This is a real
installation step, not a read-only status check. In the Plug-in Manager the button is
labelled **Setup film engine** until a usable managed runtime exists, and **Repair film
engine** afterwards; both run the same complete installation. The Plug-in Extras menu
keeps the combined **Set up / repair film engine…** wording. It:

1. finds `uv`, installing it if necessary;
2. installs a suitable Python release;
3. deletes and recreates the managed `venv`;
4. installs the bundled spektrafilm engine wheel and the bridge's locked core dependencies
   (a local or custom source is installed with its own dependencies); with an offline
   bundle configured, the Python, uv and wheels come from that bundle instead of the network;
5. clears the custom **Python executable** override;
6. runs a warm-up and a full self-test.

It can take several minutes, needs internet access, and downloads the missing runtime
components (about 200 MB on the first run). A self-test failure is reported separately
from an installation failure.

While it runs, the Spektrafilm Engine section shows the current step and a progress
bar, and Lightroom's own progress indicator appears in the main window. The button is
disabled until the run finishes; the final result is shown in a message.

> If you maintain your own Python environment, do not run **Setup film engine** or
> **Repair film engine** on it. It switches the plug-in back to its managed environment.

### In use: spektrafilm ...

The version the installed Python environment actually loads, as reported by the
bridge's doctor command. While the window opens, this briefly reads *Checking the
installed spektrafilm version...*. The line below it shows the package folder when
available.

The **Show in Finder** / **Show in Explorer** button reveals that package folder. It
answers "where is this code running from?", not "where is the plug-in installed?"

### Source for next setup

The source Setup will install next. It is independent of the currently loaded
version until you reinstall:

- **tested version (commit ..., bundled in the plug-in)** — the default, bundled
  stable engine. It does not change on its own.
- **your local folder** — an editable checkout you chose with Browse.
- **custom source** — any other pip-compatible source entered under Advanced Configuration.

### Browse spektrafilm folder...

Opens a folder picker for the root of a local spektrafilm repository. The folder must
contain `pyproject.toml` and either `src/spektrafilm/__init__.py` or
`spektrafilm/__init__.py`. The plug-in validates this before accepting it.

Choosing a valid folder stores it as an editable installation and asks whether to
reinstall now. If you choose **Later**, the selected source changes but the installed
environment does not — run Setup when ready.

After installing a local clone, ordinary code changes in that folder become active
without another setup. A `git pull` is therefore enough when only code changed. If
`pyproject.toml` or the dependency set changed, run Setup again.

### Use tested version

Restores the bundled engine wheel. This is the safe fallback when a local or custom
version breaks. Like Browse, it saves the selection and offers **Reinstall now**;
the environment really changes only after that reinstallation.

### GPU Acceleration

**Use the GPU when available (Apple MLX / NVIDIA CUDA)** (on by default) lets previews,
renders, sample sheets and profile bakes run on the GPU: MLX on macOS 15+ Apple Silicon,
or CuPy/CUDA 12 on Windows x86_64 with an NVIDIA GPU. Setup installs the matching extra
(MLX or `cupy-cuda12x`) from its own hashed lock; without a usable GPU the CPU path is
used. The status line below the checkbox reports whether a backend (MLX or CUDA) is
available. If it says the GPU backend is not installed, run **Repair film engine**.

GPU rendering uses float32: grain and glare draw a different random pattern, and very
bright highlights can differ slightly from the float64 CPU reference. The CUDA/CuPy path
is experimental in the fork and less validated than MLX. Switch the
checkbox off for exact CPU renders. To force only one render to the CPU, put
`settings.compute_backend = cpu` in its Advanced field. Changing the checkbox applies
to the next bridge call and needs no reinstall.

---

## 4. Advanced Configuration and Plugin Information

These fields are advanced overrides. Leave them empty for the normal managed
environment.

### Python executable

A custom Python interpreter to run the spektrafilm bridge, for example from a Conda
environment. When set, the plug-in uses it instead of the managed `venv`. Empty means
the managed environment is used.

The interpreter must already have spektrafilm and its dependencies installed; the
plug-in does not populate an arbitrary environment. A typical manual setup is:

```powershell
conda create -n sflr python=3.13
conda activate sflr
pip install -e C:\git\spektrafilm
```

Then enter the environment's `python.exe` path in **Python executable**. Do not run
Setup afterwards for this use case, because Setup clears the override and rebuilds
the managed environment. To return to the managed environment, clear the field and
run Setup.

### uv executable

The `uv` executable that Setup uses to download Python, create the virtual environment,
and install packages. It is not used for ordinary rendering. Empty means auto-detect,
and Setup installs `uv` into its runtime folder if none is found.

A concrete path in this field is normal: Setup records the `uv` it found or installed.
If you replace or move `uv`, update this path or clear it and run Setup again.

### spektrafilm source

The installation source passed to the Python package installer. Possible forms:

| Value | Meaning |
|---|---|
| empty | bundled engine wheel; the stable default |
| `-e C:/git/spektrafilm` | editable local checkout; code changes are picked up after installing |
| a pip-compatible requirement, for example a Git tag | an advanced/reproducible custom build |

For a local checkout, **Browse spektrafilm folder...** is safer because it validates
the folder and writes the required `-e ` prefix. Editing this field directly does
not automatically reinstall anything; close the manager and run Setup afterward.

### Offline bundle folder

Path to a bundle built by `tools/build_offline_bundle.py` (or downloaded from the CI
artifacts). A bundle contains `manifest.json`, `wheels/`, `python/` and `uv/`. When this
field is set, Setup installs the engine, Python dependencies and the optional GPU extra
without network access, using the bundled Python and uv. The bundle for the loaded engine
must match its commit; an outdated bundle is rejected with a message.

Leave the field empty to auto-detect `<plugin>/offline/<platform>/` (for example
`spektrafilm.lrplugin/offline/macos-arm64/` or `.../offline/windows-x64/`). The copy of
Python is placed in the plugin's runtime folder, so removing the bundle later does not
break the managed environment.

### Plugin Information

This section collects the secondary details and utility actions. The attribution line
names the upstream project, its author, and its licence; the version below it is the
plug-in version, not the installed spektrafilm engine version.

**Plug-in folder** shows the loaded `.lrplugin` bundle. Its **Show in Finder** button
(Windows: **Show in Explorer**) reveals the Lua code and bundled guides. This is
separate from the engine package shown in Spektrafilm Engine.

### Runtime folder

A read-only path to the plug-in's private runtime directory. It contains:

- `venv` — the managed Python virtual environment;
- `uv` — the package manager used by Setup;
- `logs` — setup and rendering logs.

This is not the plug-in code folder and not your photo folder. The exact location
(which may differ by Lightroom installation) is shown in the window. Its **Show in
Finder** button opens the folder in Finder (Windows: Explorer).

### Welcome window

The **Show automatically** popup under **Welcome window** controls when the welcome
window opens:

- **On** (default) — once on first use, and again after a major plug-in update;
- **Always on** — at the start of every spektrafilm workflow;
- **Off** — only when you open it with the button below.

The choice is saved with the plug-in preferences. The welcome window itself contains a
short introduction, quick-start instructions, the language selector, the output
**Render profile** preference (**Balanced** by default) and a **Set up / repair film
engine** button. It has no "do not show this window again" checkbox: this popup is the
single place that decides automatic display.

### Show welcome window

Opens the welcome window now. It does not change the **Show automatically** setting.
The same window also starts the film-engine setup, so it remains useful after the first
run.

### Open logs

Opens the `logs` subfolder. Setup, Python startup, rendering, and profile-building
messages are written there. Check the newest relevant log first when something fails.

---

## 5. Status: Lightroom's plug-in details

This section is provided by Lightroom, not by spektrafilm.

| Control | Purpose |
|---|---|
| **Path** | The installed `.lrplugin` bundle Lightroom loaded. Useful for confirming which copy is active when several exist. |
| **Show in Finder** | Reveals that plug-in bundle in Finder. This opens the Lua plug-in code, not the Python runtime or the engine package. |
| **Web Site** | Opens the upstream spektrafilm project on GitHub. It is not the local guide; use Help or ? for that. |
| **Version** | The Lightroom plug-in version. Lightroom shows the four-part `VERSION` from `Info.lua` (major.minor.revision.build); the title at the top of the dialogs shows the three-part release version (`major.minor.revision`). It is unrelated to the spektrafilm engine version in section 3. |
| **Status** | Shows whether the plug-in is enabled and loaded. |
| **Enable / Disable** | Enables or unloads the plug-in. When it is enabled, Enable is unavailable and Disable is active. Disabling is not uninstalling: it does not remove the plug-in, its preferences, or its Python environment. |

---

## 6. Plug-in Author Tools

These are Lightroom's developer tools, not spektrafilm settings.

| Control | Purpose |
|---|---|
| **Reload Plug-in** | Unloads and reloads the plug-in's Lua code from disk. Use it after editing the Lua files; it does not rebuild or reload the Python environment. |
| **Reload plug-in on each export** | An authoring convenience that reloads the plug-in for every export. Leave it unchecked for normal use. |
| **Save Diagnostic Log to File...** | Writes Lightroom's own SDK-level diagnostic messages to a file for troubleshooting or a bug report. It does not export the Python logs from **Open logs**. |
| **No diagnostic messages** | There are currently no Lightroom SDK diagnostics to export. This does not mean that setup or rendering wrote no logs. |

---

## 7. Which folder is which?

The names can look similar, but they serve different purposes:

| Location shown | What lives there | How to open it |
|---|---|---|
| Plug-in **folder** / **Path** | The Lightroom plug-in: Lua code, HTML guides, and the Python bridge script | **Show in Finder** beside Plug-in folder in Plugin Information, or Status › Show in Finder / Show in Explorer |
| **Runtime folder** | The managed `venv`, `uv`, and `logs` | **Show in Finder** beside the runtime folder in Plugin Information |
| **spektrafilm loaded from** | The installed engine package that Python imports | The Show in Finder / Show in Explorer button beside that line |
| **Selected source** | The repository/archive that Setup will install on the next reinstall | Browse, or inspect the path shown in the source line |

The plug-in and the engine update separately. Updating the Lua plug-in does not
change the pinned engine unless Setup is run with a different source.

---

## 8. Recommended setup and recovery

### Use the standard managed setup

Leave all Advanced Configuration fields empty, keep the tested version selected, and run
**Set up / repair film engine** once. Use **Help** for workflow questions and **?** for
questions about this window.

### Work on your own spektrafilm checkout

1. **Browse spektrafilm folder...** and choose the repository root.
2. Choose **Reinstall now**.
3. Keep **Python executable** empty so the managed `venv` receives an editable install.
4. After changing only code, restart the operation or Lightroom as needed; after a
   dependency change, run Setup again.

### Use an existing Python environment

Install spektrafilm into that environment, enter its interpreter under **Python
executable**, and do not run Setup afterward. To switch back, clear the field and run
Setup, or choose **Use tested version** and reinstall.

### A setup or render fails

1. Open **Open logs** and inspect the latest setup, bridge, or render log.
2. Correct the network, path, or source problem.
3. Run **Set up / repair film engine** again.
4. If a custom source broke, use **Use tested version**, then reinstall.
5. Use **Save Diagnostic Log to File...** only for Lightroom-level SDK messages. If
   the button is unavailable, Lightroom has no such messages to save.

### The version in use does not match the selected source

The source selection describes the next installation, not necessarily the current
one. Reinstall after changing it. If the loaded package is still old, check the
**spektrafilm loaded from** path and the setup log; an editable local install can
intentionally show a local path rather than the archive path.

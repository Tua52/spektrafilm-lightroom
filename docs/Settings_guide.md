# spektrafilm for Lightroom Classic: Settings guide

**English** · [Magyar](Settings_utmutato.md)

This guide explains every control under **File › Plug-in Manager › spektrafilm**.
The first sections are part of the plug-in; the last two are Lightroom's own sections.
For day-to-day use, see the [user guide](User_guide.md). For internal details and
command-line workflows, see the [expert guide](Expert_guide.md).

Contents:

1. [At a glance](#1-at-a-glance)
2. [Runtime controls](#2-runtime-controls)
3. [spektrafilm version and source](#3-spektrafilm-version-and-source)
4. [Expert settings](#4-expert-settings)
5. [Status: Lightroom's plug-in details](#5-status-lightrooms-plug-in-details)
6. [Plug-in Author Tools](#6-plug-in-author-tools)
7. [Which folder is which?](#7-which-folder-is-which)
8. [Recommended setup and recovery](#8-recommended-setup-and-recovery)

---

## 1. At a glance

| You want to... | Use |
|---|---|
| Install or repair Python, or change the installed source | **Setup / check runtime** |
| Read step-by-step instructions | **Help** |
| Understand the controls in this window | **?** (this guide) |
| Use a local spektrafilm checkout | **Browse spektrafilm folder...**, then reinstall |
| Return to the stable, tested engine | **Use tested version**, then reinstall |
| Use an existing Python/Conda environment | **Python executable** under Expert settings |
| See why setup or rendering failed | **Open logs** |
| Inspect the installed engine package | **Show in Finder** (Windows: **Show in Explorer**) |
| Export Lightroom plug-in diagnostics | **Save Diagnostic Log to File...** |

The **?** button is the quickest way back to this page. **Help** opens the user guide;
the navigation bar in every HTML guide links to the settings and expert guides as well.

---

## 2. Runtime controls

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

### Runtime folder

A read-only path to the plug-in's private runtime directory. It contains:

- `venv` — the managed Python virtual environment;
- `uv` — the package manager used by Setup;
- `logs` — setup and rendering logs.

This is not the plug-in code folder and not your photo folder. The exact location
(which may differ by Lightroom installation) is shown in the window.

### Show welcome window

Reopens the first-run welcome screen with an introduction, language selector,
first steps, and a link to Help. The welcome window is informational; starting setup
remains an explicit choice.

### Setup / check runtime

Builds or rebuilds the plug-in's managed runtime. Despite the word "check", this is a
real installation step, not a read-only test. It:

1. finds `uv`, installing it if necessary;
2. installs a suitable Python release;
3. deletes and recreates the managed `venv`;
4. installs the selected spektrafilm source and its dependencies;
5. clears the custom **Python executable** override;
6. runs a warm-up and a full self-test.

It can take several minutes, needs internet access, and may download a large amount
of data on the first run. A self-test failure is reported separately from an
installation failure.

> If you maintain your own Python environment, do not run Setup to "check" it.
> Running Setup switches the plug-in back to its managed environment.

### Open runtime folder

Opens the runtime directory in Finder (Windows: Explorer). Useful for inspecting
`venv`, `uv`, or the cached files.

### Open logs

Opens the `logs` subfolder. Setup, Python startup, rendering, and profile-building
messages are written there. Check the newest relevant log first when something fails.

---

## 3. spektrafilm version and source

### In use: spektrafilm ...

The version the installed Python environment actually loads, as reported by the
bridge's doctor command. While the window opens, this briefly reads *Checking the
installed spektrafilm version...*. The line below it shows the package folder when
available.

The **Show in Finder** / **Show in Explorer** button reveals that package folder. It
answers "where is this code running from?", not "where is the plug-in installed?"

### Selected source: ...

The source Setup will install next. It is independent of the currently loaded
version until you reinstall:

- **tested version (commit ..., downloaded from GitHub)** — the default, pinned
  stable engine. It does not change on its own.
- **your local folder** — an editable checkout you chose with Browse.
- **custom source** — any other pip-compatible source entered in Expert settings.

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

Restores the pinned GitHub source. This is the safe fallback when a local or custom
version breaks. Like Browse, it saves the selection and offers **Reinstall now**;
the environment really changes only after that reinstallation.

---

## 4. Expert settings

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
| empty | pinned GitHub archive; the stable default |
| `-e C:/git/spektrafilm` | editable local checkout; code changes are picked up after installing |
| a pip-compatible requirement, for example a Git tag | an advanced/reproducible custom build |

For a local checkout, **Browse spektrafilm folder...** is safer because it validates
the folder and writes the required `-e ` prefix. Editing this field directly does
not automatically reinstall anything; close the manager and run Setup afterward.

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
| Plug-in **Path** | The Lightroom plug-in: Lua code, HTML guides, and the Python bridge script | Status › Show in Finder / Show in Explorer |
| **Runtime folder** | The managed `venv`, `uv`, and `logs` | Open runtime folder |
| **spektrafilm loaded from** | The installed engine package that Python imports | The Show in Finder / Show in Explorer button beside that line |
| **Selected source** | The repository/archive that Setup will install on the next reinstall | Browse, or inspect the path shown in the source line |

The plug-in and the engine update separately. Updating the Lua plug-in does not
change the pinned engine unless Setup is run with a different source.

---

## 8. Recommended setup and recovery

### Use the standard managed setup

Leave all Expert settings empty, keep the tested version selected, and run
**Setup / check runtime** once. Use **Help** for workflow questions and **?** for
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
3. Run **Setup / check runtime** again.
4. If a custom source broke, use **Use tested version**, then reinstall.
5. Use **Save Diagnostic Log to File...** only for Lightroom-level SDK messages. If
   the button is unavailable, Lightroom has no such messages to save.

### The version in use does not match the selected source

The source selection describes the next installation, not necessarily the current
one. Reinstall after changing it. If the loaded package is still old, check the
**spektrafilm loaded from** path and the setup log; an editable local install can
intentionally show a local path rather than the archive path.

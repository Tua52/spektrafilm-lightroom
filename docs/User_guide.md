# spektrafilm for Lightroom Classic: User guide

**English** · [Magyar](Felhasznaloi_utmutato.md)

A step-by-step guide that needs no technical background. For the controls in the
Plug-in Manager, see the [settings guide](Settings_guide.md); the in-depth reference
is the [expert guide](Expert_guide.md).

<a id="what"></a>
## What is it?

**spektrafilm** is a physically based film simulator. Instead of applying a "filter",
it models what happens to light in a real analog process:

1. light exposes a **negative** of a given stock (e.g. Kodak Portra 400);
2. the negative is developed (the colour layers influence each other);
3. a virtual **enlarger** prints the negative onto photographic paper;
4. the print is scanned.

Film **grain** and **halation** (the red glow around bright lights) are produced along the way.

The plugin brings this into Lightroom Classic in two ways:

| | **Render** | **Creative profile** |
|---|---|---|
| What you get | A new finished image (16-bit TIFF; by default next to the original) | A profile in Develop's *Profile Browser* |
| Grain, halation | ✅ yes | ❌ no |
| Live preview | ❌ (you have to render) | ✅ instant |
| Which photos | Any | RAW only |
| Speed | Seconds to minutes per photo | Instant (building a profile takes ~15 s) |

Tip: **pick a film with the profiles** (quick to click through), then **render** your
favourite photos for the full effect.

<a id="setup"></a>
## 1. Getting started: installation

1. **Add the plugin**
   - Copy the `spektrafilm.lrplugin` folder to a permanent place (e.g. `Documents\Lightroom Plugins`).
   - In Lightroom: **File › Plug-in Manager… › Add**, and choose the folder.
2. **Welcome window**: it appears the first time you use a menu item.
   - You can choose the language here (English by default).
   - Choose the **Render profile** preference here; **Balanced** is the default.
   - **Set up film engine now** starts the installation.
   - The main button reads **Get started with setup** until the engine is installed,
     then **Get started**.
   - **File › Plug-in Manager › spektrafilm › Welcome window › Show automatically**
     controls automatic display: **On** (first run and after updates, default),
     **Always on** (every workflow) or **Off**. **Show welcome window** always opens it
     without changing that setting.
3. **Set up the film engine**: **Library › Plug-in Extras › spektrafilm: Set up / repair film engine…**.
   - Needed once. It downloads about 200 MB and takes a few minutes; an internet connection is required.
   - It ends with the message "spektrafilm is ready".
4. **The first render is slower**: about a minute extra, because the numeric code is
   compiled once. Later renders are faster.

<a id="language"></a>
## Language and help

- The plugin is available in **English** and **Hungarian**; English is the default.
- To switch language, use any of these:
  - the welcome window (switches immediately);
  - the **Language** menu at the top of any plugin dialog (applies the next time a dialog opens);
  - **File › Plug-in Manager › spektrafilm**.
- Menu item names always stay in English because of Lightroom's limitations.
- **Hover over any option** to see a short explanation.
- The **Help** button opens this guide in your browser.
- In the Plug-in Manager, the **?** button opens the settings guide. Every HTML guide
  also has navigation tabs for the user, settings, and expert guides.

<a id="render"></a>
## 2. Render: the full film simulation

1. Select one or more photos in Library or Develop.
2. **Library › Plug-in Extras › spektrafilm: Render film simulation…**
3. On the **General** tab choose the film, the paper and the input:
   - **Film stock**: choose a film. Entries marked `[slide]` are slide films. The
     bundled FLX black-and-white pack is on by default (switchable in the Plug-in
     Manager): its 18 B&W films are listed with a `[B&W]` tag and their recommended
     silver papers are available too.
   - **Print paper**: choosing a film selects its recommended paper automatically (for
     example Portra films use Portra Endura, Vision3 films use Vision 2383, and Fujifilm
     negatives use Crystal Archive Type II). You can override it afterwards; *Auto*
     resolves the film's recommendation at render time. Slide films ignore the paper.
   - **Input**: leave it on *Lightroom render* so your Lightroom edits (crop,
     exposure, retouching) are kept.
   On the **Output** tab:
   - **Output size**: choose **25 %** for a try-out; it is much faster.
   - **Render profile**: **Quality** never reduces resolution for speed;
     **Balanced** (default) may use a smaller whole-image fallback only if at least 50 % of
     the requested size remains; **Speed** may downscale further to fit memory. It matters only
     for very large-radius effects such as a camera diffusion filter. Normal renders stay
     full size in every profile; the render summary reports any downscale.
   - **Output color space**, **Stack**, **Output folder** and the **Also export a JPEG
     copy** option.
   - The **Original** and **Result** previews on the right update automatically about half
     a second after each change (the first one takes longer while the engine starts). They
     are shown in large, synchronized panels; the preview is still small compared with
     the full-size render in Fast quality, so grain looks finer at Fit. The **Preview
     quality** popup controls the resolution of the render: **Fast (480 px)** is the
     default and stays quick, while **Detailed (1440 px)** renders nine times as many
     pixels so zoomed detail stays sharp (it takes longer and uses more memory). The
     choice is remembered between dialogs. The **Zoom** toolbar offers **Fit**, **1:1**,
     **2×**, **3×**, **4×** and **−/+** stepping. The finished preview is cropped without
     rendering again; **1:1** shows the rendered preview at actual pixels at the selected
     quality. Use the arrow buttons to pan, **Center** to reset, and **Sync navigation**
     to keep both panels together (uncheck it to inspect only Result).
4. Press **Render**. Progress is shown in the top-left bar, and the "X" cancels it.
5. Done: the new image is saved to the chosen output folder (by default next to the
   original) as `<original name>_sf_<film>.tif`, stacked with it and selected.

### Output folder, JPEG and re-rendering

- **Output folder**: next to the original / a subfolder (default `spektrafilm`) / a custom
  folder. You can pick the custom folder with **Browse...**.
- **Also export a JPEG copy**: after rendering, Lightroom exports a full-size sRGB JPEG
  copy next to the TIFF. The TIFF stays the master.
- **Replace the selected render**: on re-render this overwrites the selected render's TIFF
  and keeps the same catalog entry by default, so no `-1`, `-2` copies pile up. Uncheck it
  to keep the old render and create a new file. Replacement only happens when the film
  and the output folder are unchanged.
- Every render gets a `<name>.sfrecipe.json` sidecar with the settings, source and engine
  version. Re-render can restore the look from it even if the catalog plugin metadata is
  lost.
- The film and paper names are also added as keywords under the `spektrafilm` keyword.

### Larger batches

- When you render more than one photo, the plugin shows a rough estimate of output size,
  time and free disk space before starting. You can still back out there.
- If one photo fails, the rest continue. At the end the plugin offers to retry the
  remaining photos; the finished ones are kept.
- The **spektrafilm: Render with last settings** menu item renders the selection with the
  last used settings, without opening a dialog.

### If you don't like the result

- Select the rendered image and choose **spektrafilm: Re-render with changed settings…**.
  The dialog opens with the previous settings and renders again from the original.
  By default the selected render is replaced (see *Replace the selected render* above).
- Common adjustments:

| What do you want? | Tab and option |
|---|---|
| Brighter or darker image | *Exposure & Print* › **Print exposure**; lower = brighter |
| A different colour cast (yellower/bluer, more magenta/greener) | *Exposure & Print* › **Print Y / M filter shift** |
| Softer or harder contrast | *Exposure & Print* › **Film gamma factor**, or choose another paper |
| Less or more grain | *Grain* › **Grain** on/off, **Particle area**; larger = coarser |
| Stronger red glow around highlights | *Halation & Glare* › **Halation amount** |
| 35 mm vs. medium format look | *Exposure & Print* › **Film format (mm)**; e.g. 120 = finer grain |
| Dreamy "mist" filter look | *Optics & Chemistry* › **Camera diffusion filter** |

- Every slider has a **Reset** button next to it that restores the default.

### Presets

If you like a setting, press **Save...** and type a name in the dialog that opens. Later
choose it from the **Preset** list; selecting it applies the saved look to every tab
immediately.

The **More...** menu offers **Rename...**, **Duplicate...** and **Delete...** for the
selected preset, plus **Import...** and **Export...** to save a preset into a shareable
`.json` file and load one from such a file. The file contains only the look (film, paper,
parameters); the output folder and JPEG option are not included. If a preset with the
same name already exists, the imported one gets a `(2)`, `(3)` … suffix. Renaming or
duplicating to an existing name asks before replacing it.

<a id="samples"></a>
### Samples: compare films on one photo

Want to see which film suits a photo without rendering full-size TIFFs?

1. Select a photo (if you selected several, only the first one is used).
2. **Library › Plug-in Extras › spektrafilm: Generate samples…**
3. Tick the films you want to compare, or use **Select all** / **Clear**. Every film is
   rendered with its default settings and its recommended paper. **Include the original
   (no film)** adds a reference tile.
4. Choose the **Tile size** (400, 600 or 800 pixels on the long edge) and press
   **Generate**.
5. The progress bar names the film being rendered; the "X" cancels. When it finishes,
   the sheet is saved next to the original as `<original name>_samples.jpg`, and the
   dialog offers to show it in the folder.

The sheet uses the photo as Lightroom renders it, with your current Develop edits: it is
prepared the same way as the **Lightroom render** input. It is a small-size look
comparison, so grain and halation are simulated at that size; use a normal render for
the final image. An existing sheet is never overwritten — the next one gets a `-1`,
`-2`… suffix.

<a id="profile"></a>
## 3. Creative profile: live preview in Develop

1. **Library › Plug-in Extras › spektrafilm: Build creative profile (live preview)…**
2. Choose a film and paper, or tick **Build one profile for every film stock**, which
   builds profiles for all films in about 5 minutes. Choosing a film selects its
   recommended paper. Ticking **All films** resets the paper to *Auto*, so each profile
   uses its own film's recommendation; you can still pick a paper for all of them.
   - Select a photo before opening the dialog: the **preview** on the right shows the
     profile's colour and tone applied to it (no grain or halation, as in the real profile).
3. Press **Build profile**.
4. **Restart Lightroom.**
5. Open a **RAW** photo in Develop › **Profile Browser** (the four-squares icon next to
   the profile name) › **spektrafilm** group.
6. Click a profile. Use the **Amount** slider to weaken or strengthen it.

Good to know:

- The profile appears **only on RAW** (and DNG) photos, not on JPEGs.
- The profile has **no grain or halation**; render for those.
- Building a profile with an existing name overwrites it.

<a id="version"></a>
## 4. spektrafilm version and updates

- By default the plugin uses a **tested** spektrafilm version. It never changes by
  itself, so it does not break.
- The **spektrafilm version** section shows the installed version and the folder it is
  actually loaded from. **Show in Finder** (Windows: **Show in Explorer**) opens that
  folder.
- To use the latest version that you downloaded yourself:
  1. **File › Plug-in Manager › spektrafilm › "Browse spektrafilm folder..."**;
  2. choose the folder that contains the `pyproject.toml` file;
  3. answer **Reinstall now**.
- When you later update that folder (e.g. `git pull`), the new version works **immediately**.
- If something breaks, press **"Use tested version"**, or update the plugin.

<a id="troubleshooting"></a>
## 5. If something does not work

| What you see | What to do |
|---|---|
| "spektrafilm is not set up yet" | Run *Set up / repair film engine…*. |
| Setup stops with an error | Check your internet connection. In the Plug-in Manager, **Open logs** shows the log files. |
| I can't find the profile | Restart Lightroom and look for it on a **RAW** photo. |
| Very slow | Use 25 % or 50 % size, or set **Render profile** to **Speed**. On Apple Silicon or Windows with an NVIDIA GPU, keep **GPU Acceleration** on in the Plug-in Manager (see the settings guide); it is typically several times faster than the CPU. For a large-radius diffusion filter, Quality keeps full resolution and tiles slowly; Speed may render smaller. |
| Too bright or too dark | Adjust *Print exposure*, or set *Auto exposure* to **On**. |
| The image was not added to the catalog | The folder of the original photo must be writable. |
| Only some photos were rendered | At the end of the run choose **Retry**; the finished photos are kept. |
| I don't know what to send in a bug report | **Library › Plug-in Extras › spektrafilm: Create support bundle…**: logs and diagnostics zipped, no photos. |
| I can't find the new render | Check the **Output folder** setting; the file is `<original>_sf_<film>.tif`, with `.sfrecipe.json` next to it. |

<a id="faq"></a>
## FAQ

- **Does it change my original?** No. A new TIFF is always created.
- **How big is the TIFF?** Large: about 140 MB for a 24 MP photo. When final, export it to JPEG as usual.
- **Can I keep editing it?** Yes, the TIFF can be edited in Develop like any photo.
- **Which film should I start with?** Kodak Portra 400 for portraits, Kodak Ektar 100 or
  Fuji Velvia 100 for vivid landscapes, Kodak Vision3 500T for a cinematic mood.

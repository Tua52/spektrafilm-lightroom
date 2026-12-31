# spektrafilm for Lightroom Classic: User guide

A step-by-step guide that needs no technical background. The in-depth reference is
the [expert guide](Expert_utmutato.md) (Hungarian).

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
| What you get | A new finished image (16-bit TIFF) next to the original | A profile in Develop's *Profile Browser* |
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
   - **Run setup now** starts the installation.
3. **Install the Python runtime**: **Library › Plug-in Extras › spektrafilm: Setup / check Python runtime**.
   - Needed once. It downloads about 1 GB and takes a few minutes; an internet connection is required.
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

<a id="render"></a>
## 2. Render: the full film simulation

1. Select one or more photos in Library or Develop.
2. **Library › Plug-in Extras › spektrafilm: Render film simulation…**
3. On the **General** tab:
   - **Film stock**: choose a film. Entries marked `[slide]` are slide films.
   - **Print paper**: leave it on *Auto*, which uses the paper recommended for the film.
   - **Input**: leave it on *Lightroom render* so your Lightroom edits (crop,
     exposure, retouching) are kept.
   - **Output size**: choose **25 %** for a try-out; it is much faster.
   - The **preview** on the right updates by itself about half a second after each change
     (the first one takes longer while the engine starts). Tick **Show original** to
     compare. The preview is small, so grain looks finer than in the full-size result.
4. Press **Render**. Progress is shown in the top-left bar, and the "X" cancels it.
5. Done: the new image is saved next to the original as `<original name>_sf_<film>.tif`,
   stacked with it and selected.

### If you don't like the result

- Select the rendered image and choose **spektrafilm: Re-render with changed settings…**.
  The dialog opens with the previous settings and renders again from the original.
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
  **Reset all** restores everything.

### Presets

If you like a setting, type a name in the **Presets** row at the top and press **Save**.
Later choose it from the list and press **Load**.

<a id="profile"></a>
## 3. Creative profile: live preview in Develop

1. **Library › Plug-in Extras › spektrafilm: Build creative profile (live preview)…**
2. Choose a film and paper, or tick **Build one profile for every film stock**, which
   builds profiles for all films in about 5 minutes.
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
| "spektrafilm is not set up yet" | Run *Setup / check Python runtime*. |
| Setup stops with an error | Check your internet connection. In the Plug-in Manager, **Open logs** shows the log files. |
| I can't find the profile | Restart Lightroom and look for it on a **RAW** photo. |
| Very slow | Use 25 % or 50 % size. Full resolution can take minutes. |
| Too bright or too dark | Adjust *Print exposure*, or set *Auto exposure* to **On**. |
| The image was not added to the catalog | The folder of the original photo must be writable. |

<a id="faq"></a>
## FAQ

- **Does it change my original?** No. A new TIFF is always created.
- **How big is the TIFF?** Large: about 140 MB for a 24 MP photo. When final, export it to JPEG as usual.
- **Can I keep editing it?** Yes, the TIFF can be edited in Develop like any photo.
- **Which film should I start with?** Kodak Portra 400 for portraits, Kodak Ektar 100 or
  Fuji Velvia 100 for vivid landscapes, Kodak Vision3 500T for a cinematic mood.

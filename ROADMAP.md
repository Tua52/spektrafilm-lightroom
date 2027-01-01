# Ütemterv / Roadmap

Ez a fájl a tudatosan későbbre halasztott fejlesztéseket gyűjti. Nem kötelezettség,
csak priorizált lista; a sorrend indikatív.

## Jövőbeli terv (magas prioritású, elhalasztva)

Jelenleg nincs nyitott magas prioritású elem. A korábbi „reprodukálható, offline
telepítés” mérföldkő a 0.4.0-ban elkészült (lásd lent).

## Közepes prioritás

1. **Dev környezet és CI.** Pinelt fejlesztői függőségek (vagy `uv.lock`), és egy
   GitHub Actions munkafolyamat: macOS + Windows, Python 3.13, pinelt upstream
   spektrafilm, `pytest`. A CI futtassa a `tools/build_help.py --check` ellenőrzést is,
   hogy a commitolt HTML súgó ne avulhasson el. (Az engine wheel buildjére már van
   külön workflow; a teszt-CI még hiányzik.)
2. **Kiadási csomagolás.** `tools/package.py`: a `.lrplugin` zip-elése
   `__pycache__`, `*.pyc`, `.DS_Store` kizárásával, verzió-ellenőrzéssel és
   SHA256-tal; a release artifact feltöltése a taghez.
3. **Formátum-verziók dokumentálása.** A preset/recipe/metadata sémaverziók
   szabályának leírása (additív mező nem emel, átnevezés/törlés emel), a `sfParams`
   sémaverzióval való ellátása, és a `Params.load()` sanitize-olása.
4. **További méretcsökkentés (opcionális).** A core-only telepítés kész: a GUI/LUT
   stack már nem kerül fel, a venv ~0,49 GB. Hátravan az upstream matplotlib és
   scikit-image kiváltása (még ~0,1 GB nyereség), ha az upstream is átveszi.

## Alacsonyabb prioritás

5. A `LrPluginInfoUrl` saját repóra/dokumentációra állítása; menüpontok lokalizálása.
6. A re-render alapértelmezett viselkedése: a „megtartás” (új fájl) legyen a
   biztonságosabb alap, vagy hangsúlyosabb figyelmeztetés felülírás előtt.
7. A JPEG exportálás ne törölje a régi `.jpg`-t, mielőtt az új elkészül (temp fájl,
   majd csere); idegen, azonos nevű JPEG törlésének elkerülése.
8. A support bundle naplóinak privacy megjegyzése (felhasználói útvonalak
   szerepelhetnek bennük), esetleg automatikus redakció.
9. A README és a doksik közötti tartalmi átfedés csökkentése; a fordított
   (magyar/angol) dokumentáció szinkronjának automatizált ellenőrzése.

## Már elkészült (0.2.0)

- Git-alapú verziókezelés, `0.2.0`, changelog, roadmap.
- Runtime-pecsét az engine pin + Python verzió + revízió + forrás alapján.
- Setup staging környezettel, biztonságos cserével és visszaállítással.
- A recipe a tényleges engine-t és a bridge verzióját rögzíti.
- Profilcache invalidálása setup után.
- Atomikus TIFF/XMP/recipe írás.
- Verzió-konzisztencia teszt a plugin, a bridge és a README között.

## Már elkészült (0.3.0)

- Core-only managed venv hashelt lockból (`requirements-core.lock`), az upstream engine
  `--no-deps` telepítéssel; a saját/egyéni források megtartják a teljes függőségkezelést.
- ACR3 tónusgörbe beépítve (DNG SDK commit `7039dd5`, licencértesítéssel).
- Pinelt engine wheel build script + build-stamp és GitHub Actions workflow; a recipe
  és a support bundle helyi wheelből is felismeri az engine commitot.

## Már elkészült (0.4.0)

- Apple Silicon GPU-gyorsítás: a GPU-képes fork motor előre buildelt wheelként a
  pluginba van csomagolva (`vendor/`), így a Setup nem tölti le a GitHubról. A Setup
  külön, hashelt lockból telepíti az MLX-et, a bridge `settings.compute_backend = mlx` +
  `gpu_precision = float32` beállítással renderel, CPU-fallbackkel és egy renderre
  szóló `settings.compute_backend = cpu` felülírással.
- Windows NVIDIA CUDA 12 (kísérleti): NVIDIA GPU/driver felismerése (`nvidia-smi` és a
  CUDA driver API), a `cupy-cuda12x==13.6.0` + `fastrlock` telepítése külön, hashelt
  lockból, a fork CuPy backendjének kiválasztása és CPU-fallback.
- Reprodukálható, offline telepítés: a pinelt uv 0.14.0 archívum letöltése SHA256
  ellenőrzéssel; platformonkénti offline bundle (`tools/build_offline_bundle.py`,
  `offline-bundle.yml` CI workflow) a teljes core + GPU wheelhouse-szal, standalone
  Python 3.13.18-cal, uv binárissal és manifesttel (macOS arm64 + MLX; Windows x64 +
  CUDA). A Setup felismeri a bundle-t (`offline/<platform>` vagy **Offline bundle
  mappa**), és `--offline --no-index --find-links` módban telepít hálózat nélkül.
  A generált bundle-ök `dist/offline/` alatt vannak (git-ignored) vagy CI artifactként.

Hátra van: a CUDA-út validálása valódi NVIDIA hardveren és Windowson, a Linux automatikus
telepítése (kézzel telepített CuPy már most felismerhető), az offline bundle automatikus
csatolása a GitHub release-hez (a CI artifact már készül), valamint az, hogy a GPU-s fork
változásai fokozatosan visszakerüljenek az upstream repóba.

# spektrafilm Lightroom Classichoz: Expert útmutató

**Magyar** · [English](Expert_guide.md)

Haladóknak, fejlesztőknek és hibakeresőknek. Az alapokat a
[Felhasználói útmutató](Felhasznaloi_utmutato.md) írja le, a spektrafilm és a plugin
működését a [README](../README.hu.md).

Tartalom:

1. [Architektúra röviden](#1-architektúra-röviden)
2. [Futtatókörnyezet, beállítások, mappák](#2-futtatókörnyezet-beállítások-mappák)
3. [spektrafilm verzió: rögzített, saját mappa, egyedi forrás](#3-spektrafilm-verzió)
4. [Paraméterek: fülek, Advanced mező, list-params](#4-paraméterek)
5. [Bemeneti módok és színkezelés](#5-bemeneti-módok-és-színkezelés)
6. [Creative profile sütés részletei](#6-creative-profile-sütés)
7. [A Python bridge parancssorból](#7-a-python-bridge-parancssorból)
8. [JSON sémák](#8-json-sémák)
9. [Metaadat és Re-render](#9-metaadat-és-re-render)
10. [Teljesítmény-hangolás](#10-teljesítmény-hangolás)
11. [Hibakeresés](#11-hibakeresés)
12. [Fejlesztés: bővítés, fordítás, tesztek](#12-fejlesztés)

---

## 1. Architektúra röviden

```
LrC Lua plugin ──(jobs.json / spec.json)──► .cmd/.sh wrapper ──► python sfbridge.py <parancs>
      ▲                                                            │
      ├── progress.json  ◄─────────────────────────────────────────┤  (folyamatos)
      ├── cancel.flag    ─────────────────────────────────────────►│  (megszakítás)
      └── result.json    ◄─────────────────────────────────────────┘  (végeredmény)
```

- A Lua SDK `LrTasks.execute` csak exit kódot ad vissza, a stdout nem olvasható
  megbízhatóan. Ezért minden adat fájlon keresztül megy, atomikus írással (`*.tmp` → átnevezés).
- A wrapper a teljes stdout/stderr kimenetet egy logfájlba irányítja.
- A Lua oldal 0,5 s-onként olvassa a `progress.json` fájlt, és frissíti a Lightroom
  progress sávját. Ha a felhasználó az „X”-re kattint, létrehozza a `cancel.flag` fájlt.
  A Python ezt képek között (rendernél) vagy profilok között (sütésnél) figyeli.
- Exit kódok: `0` = ok vagy megszakítva, `1` = hiba, `2` = részleges siker (egyes képek elkészültek).

| Fájl | Szerep |
|---|---|
| `Info.lua` | Menük, metaadat- és Plug-in Manager provider |
| `Menu*.lua` | Belépési pontok (az üdvözlő ablak után indulnak) |
| `Dialogs.lua`, `Params.lua` | UI és paraméterdefiníciók |
| `I18n.lua`, `Help.lua`, `Welcome.lua` | Nyelvek, súgó, első indítás |
| `RenderTask.lua`, `ProfileTask.lua` | A két munkafolyamat |
| `Runtime.lua` | uv/venv telepítés, folyamatindítás, progress, logok |
| `JSON.lua` | Saját JSON kódoló/dekódoló (Lua 5.1) |
| `bridge/spektrafilm_lr_bridge/` | Python oldal: `cli`, `render`, `adobe_profile`, `color`, `params_map`, `protocol` |

---

## 2. Futtatókörnyezet, beállítások, mappák

| | Windows | macOS |
|---|---|---|
| Adatmappa (venv, uv, logok) | `%APPDATA%\spektrafilm-lr\` | `~/Library/Application Support/spektrafilm-lr/` |
| Munkamappák (jobs/progress/result, LR export) | `%TEMP%\spektrafilm-lr\` | `$TMPDIR/spektrafilm-lr/` |
| Profilok | `%APPDATA%\Adobe\CameraRaw\Settings\<csoport>\` | `~/Library/Application Support/Adobe/CameraRaw/Settings/<csoport>/` |

**Plugin preferenciák** (`LrPrefs`, a Plug-in Managerben állíthatók):

| Kulcs | Jelentés | Alapérték |
|---|---|---|
| `uiLanguage` | `en` vagy `hu` | `en` |
| `pythonPath` | Saját Python futtatható; ha meg van adva, a kezelt venv helyett ez fut | üres (kezelt venv) |
| `uvPath` | uv futtatható | automatikus keresés, szükség esetén telepítés |
| `spektrafilmSource` | A telepítendő spektrafilm forrása (lásd 3. pont) | beépített engine wheel |
| `bwProfilePack` | A csomagolt FLX Film Lab fekete-fehér profilcsomag engedélyezése | be |
| `welcomeMode` | Az üdvözlőablak automatikus megjelenítése: `on`, `always` vagy `off` | `on` |
| `welcomeShown` | Az üdvözlő ablak verziója, amit a felhasználó már látott | – |
| `lastSettings`, `lastProfileSettings`, `presets` | A dialógusok mentett állapota, JSON | – |

> A `Setup` lefutása törli a `pythonPath` értékét, hogy a kezelt venvet használja.
> Saját Python esetén a Setupot ne futtasd, hanem a saját környezetedbe telepíts:
> `pip install -e <spektrafilm>`, és állítsd be a `pythonPath`-t.

A csomagolt profilcsomagok a `<plugin>/profile-packs/<id>/` mappában vannak. A bővítmény
az engedélyezett azonosítókat a vesszővel elválasztott
`SPEKTRAFILM_LR_PROFILE_PACKS` környezeti változóban adja át a bridge-nek, amely a
profil JSON-fájlokat közvetlenül a bővítmény mappájából olvassa, és nem másolja őket a
venvbe. A csomagolt FLX csomag alapból be van kapcsolva, ezért a változó értéke
`flx-bw`, kivéve ha a beállítást kikapcsolják (ilyenkor `false` érték van mentve). Kézi
bridge-híváshoz állítsd be a változót te magad, például:
`SPEKTRAFILM_LR_PROFILE_PACKS=flx-bw python sfbridge.py list-profiles`.

**Saját Python környezet** (pl. conda):

```powershell
conda create -n sflr python=3.13
conda activate sflr
pip install -e C:\git\spektrafilm
# Plug-in Manager › Python executable: C:\Users\...\envs\sflr\python.exe
```

A bridge-nek nincs saját függősége a spektrafilmen felül. A `sfbridge.py` maga teszi a
`bridge/` mappát a `sys.path`-ra.

A kezelt környezet csak a híd core függőségi lockját telepíti
(`spektrafilm.lrplugin/requirements-core.lock`); az upstream GUI- és LUT-készítő
stackje (PySide6, napari, Pillow stb.) kimarad. A felhasználó által választott helyi
mappa vagy egyedi pip-forrás megtartja a korábbi viselkedést, és a forrás saját
függőségeit telepíti.

---

## 3. spektrafilm verzió

A plugin három forrásból tud telepíteni (`Runtime.spektrafilmSource()`):

| Mód | `spektrafilmSource` értéke | Mikor használd? |
|---|---|---|
| **Beépített (alap)** | üres → engine wheel a `spektrafilm.lrplugin/vendor` mappában | Stabil, tesztelt működés; nincs engine-letöltés |
| **Saját mappa** | `-e C:\git\spektrafilm` | Mindig a saját klónod aktuális kódja fut (`git pull` után azonnal) |
| **Egyedi pip forrás** | pl. `spektrafilm @ git+https://github.com/andreavolpato/spektrafilm@v0.3.5` | Adott tag vagy commit |

- A saját mappát a Plug-in Managerben a **Browse spektrafilm folder…** gombbal lehet
  kiválasztani. Az ellenőrzés `pyproject.toml` fájlt és egy `src/spektrafilm/__init__.py`
  (vagy lapos `spektrafilm/__init__.py`) fájlt vár.
- Az `-e` szerkeszthető telepítés: a venv csak hivatkozik a mappára.
- Újratelepítés (Setup › *Reinstall / update*) csak akkor kell, ha változtak a függőségek
  (`pyproject.toml`), vagy ha másik forrásra váltasz.
- A Plug-in Manager **spektrafilm verzió** szakasza, a *Set up / repair film engine* üzenet és a
  `doctor` kimenete (`spektrafilm_path`) mutatja, honnan töltődik be ténylegesen a
  csomag.

### Offline bundle

A `tools/build_offline_bundle.py` önálló bundle-t készít `macos-arm64` (core kerekek +
MLX) vagy `windows-x64` (core kerekek + CUDA/CuPy) platformra: a teljes wheelhouse-t,
egy önálló CPython 3.13.18-at, a pinelt uv 0.14.0 binárist és SHA256-okkal ellátott
manifestet. Tedd a `spektrafilm.lrplugin/offline/<platform>/` mappába, vagy állítsd az
`offlineBundle` preferenciát (Speciális beállítások › **Offline bundle mappája**) rá.
A Setup ezután a bundle Pythonját a plugin futtatókörnyezeti mappájába másolja, és az
uv-t `--offline`, `--no-index` és `--find-links <bundle>/wheels` módban futtatja; nem
ér hálózatot. Az a bundle, amelynek engine commitja eltér a
`Runtime.SPEKTRAFILM_COMMIT` értékétől, elutasításra kerül. Bundle nélkül a Setup a
pinelt uv 0.14.0 kiadási archívumát tölti le, ellenőrzi a SHA256-át, majd a szokásos
PyPI utat használja.

**Kompatibilitás:** a plugin a spektrafilm következő felületeit használja:

- `spektrafilm.init_params(film_profile=…, print_profile=…)`
- `spektrafilm.simulate(image, params)`
- `spektrafilm.utils.io`: `load_image_oiio`, `save_image_oiio`, `read_image_metadata`, `write_image_metadata`
- `spektrafilm.utils.raw_file_processor.load_and_process_raw_file`
- a `data/profiles/*.json` fájlok `info` blokkja (film- és papírlista)
- a `RuntimePhotoParams` mezőnevei: a 43 UI vezérlő pontozott útvonalai a `Params.lua` fájlban

Az egyes filmekhez ajánlott papír a filmprofilt leíró
`data/profiles/<film>.json` fájl `info.target_print` mezője (például
`kodak_portra_400` → `kodak_portra_endura`, `kodak_vision3_250d` → `kodak_2383`).
A diafilmeknél `null`, mert a papírt nem veszik figyelembe. A bridge ezt a mezőt
használja, ha a papír üres vagy null (`params_map.resolve_print`), a renderelő és a
profilkészítő ablak pedig filmválasztáskor ebből állítja be a papír legördülő menüt.
A többi filmfüggő beállítást (halation előbeállítások a `use`/`antihalation` mezőkből,
DIR-coupler gamma-értékek, Velvia/Provia felülírások) az upstream spektrafilm alkalmazza
a paraméterek feldolgozásakor; ezek nem külön filmenkénti felhasználói ajánlások.

Ha upstreamen ezek közül valami megváltozik:

- egy átnevezett paraméter `unknown parameter '…'` hibát ad, ilyenkor a `Params.lua` útvonalát kell javítani;
- egy áthelyezett modul `ImportError` hibát ad a `doctor`/render logban.

Ellenőrzés frissítés után:

```powershell
.venv\Scripts\python.exe -m pytest tests -q   # benne: alapértékek egyezése a spektrafilmmel
```

A `test_param_defs_match_spektrafilm_defaults` teszt jelzi, ha upstreamen megváltozott egy alapérték.

---

## 4. Paraméterek

### Fülek (43 vezérlő)

| Fül | Útvonalak (rövidítve) | Profilba kerül? |
|---|---|---|
| Exposure & Print | `camera.exposure_compensation_ev`, `camera.auto_exposure_method`, `camera.film_format_mm`, `film_render.density_curve_gamma`, `enlarger.print_exposure`, `enlarger.print_exposure_compensation`, `enlarger.y_filter_shift`, `enlarger.m_filter_shift`, `enlarger.preflash_exposure`, `print_render.density_curves_morph.{active,gamma_factor}` | igen (a formátum és a fénymérés kivételével) |
| Grain | `film_render.grain.{active, sublayers_active, agx_particle_area_um2, blur, blur_dye_clouds_um, n_sub_layers}` | nem |
| Halation & Glare | `film_render.halation.{active, halation_amount, halation_spatial_scale, scatter_amount, scatter_spatial_scale, boost_ev, protect_ev, boost_range}`, `film_render.glare.{active,percent}`, `print_render.glare.{active,percent}` | nem |
| Optics & Chemistry | `film_render.dir_couplers.{active,amount}`, `camera.diffusion_filter.*`, `enlarger.diffusion_filter.*`, `camera.lens_blur_um`, `enlarger.lens_blur`, `scanner.lens_blur`, `scanner.{white,black}_correction` | csak a DIR csatolók |

- A bridge csak az alapértéktől **eltérő** értékeket kapja meg (`overrides`), így a
  spektrafilm saját, profilfüggő alapértékei érvényesek maradnak.
- A profilsütésnél csak a `lut = true` jelölésű (pixelenkénti) paraméterek kerülnek át.

### Advanced mező

Bármely `RuntimePhotoParams` levélmező megadható, soronként vagy `;`-vel elválasztva:

```
# megjegyzés
film_render.grain.agx_particle_area_um2 = 0.5
film_render.halation.halation_strength = [0.08, 0.02, 0.0]
io.scan_film = true; enlarger.lens_blur = 0.8
settings.rgb_to_raw_method = "hanatos2025"
settings.compute_backend = "cpu"     # vagy "mlx" / "auto" a GPU-képes motoron
settings.gpu_precision = "float32"
```

A bridge saját opciói a `bridge.` előtagot használják. Ugyanebben a mezőben fogadhatók el,
de nem engine-paraméterek, ezért nem szerepelnek a `list-params` listájában:

```
bridge.render_profile = quality | balanced | speed
```

Ugyanezt rendszerint a render ablak **Renderprofil** menüjében állítod be a Kimenet fülön
(és az üdvözlőablakban). A `balanced` (alapértelmezés) csak akkor használ teljes képes
fallbacket, ha a kért méret legalább fele megmarad. A `quality` sebességért sosem
csökkenti a felbontást, és a nagy margós feladatokat teljes felbontáson csempézi. A
`speed` a legnagyobb beférő teljes képes méretet használja (10%-ig), és jelzi a
csökkentést. Az Advanced értéke felülírja a menüt és a
`SPEKTRAFILM_LR_LARGE_EFFECT_POLICY` környezeti változót. A régebbi
`bridge.large_effect_policy` `auto` értéke a `speed`, a `tile` a `quality` aliasa.

### GPU compute backend

A beépített motor elérhetővé teszi a `settings.compute_backend` beállítást (`cpu` az
alapértelmezés, Apple Siliconon `mlx`, NVIDIA GPU-s Windows alatt `cupy`, valamint `auto`,
és a `cuda` alias). Lightroomban a **GPU-gyorsítás** preferencia minden bridge-híváshoz
beállítja a `SPEKTRAFILM_LR_GPU=1` vagy `0` értéket; a bridge ezután kitölti a
felismert backendet (`mlx` vagy `cupy`) és a `settings.gpu_precision = float32` mezőket, kivéve,
ha a feladat kifejezetten megadta ezeket az útvonalakat. Egy explicit
`settings.compute_backend = cpu` ezért egyetlen renderelést (vagy annak Advanced mezőjét)
a CPU-ra kényszerít. Az `sfbridge.py` közvetlen futtatásakor állítsd be a
`SPEKTRAFILM_LR_GPU=1` környezeti változót az opts-inhez; enélkül a bridge a CPU-utat
használja.

GPU-rendernél a bridge kihagyja a saját CPU-s csempeszálait, a memóriaalapú
kicsinyítést és a batch worker-folyamatait; a motor a nagy képkockákat soronkénti
csempékben, az eszközön tartja, a köteg pedig egy GPU-pipeline-t használ újra. Ha a
motornak nincs compute backendje, vagy egy GPU-backend nem inicializálható, a
`compute.available_backend()` semmit sem ad vissza, és a render a CPU-n marad. A `doctor`
jelenti a `compute` és a `gpu_supported` mezőt, valamint a `gpu_extra` / `compute.extra`
értékét (utóbbi mondja meg, mit telepítsen a Setup: `mlx` Apple Siliconon, `cuda12`
NVIDIA GPU-s Windows x86_64 alatt). A Setup az MLX-et a `requirements-gpu.lock`ból, a
`cupy-cuda12x`/`fastrlock` párost a `requirements-cuda12.lock`ból telepíti; a Windows-os
NVIDIA-detektálás az `nvidia-smi`-t és a CUDA driver API-t használja. A kézzel telepített
CuPy-t a motor `select_backend` függvénye akkor is felismeri. A fork CuPy/CUDA útja
kísérleti és kevésbé validált, mint az MLX. A GPU-számítás float32: a szemcse/glare
véletlen mintázata eltér, és
az erős haláció élén kissé eltérhet a float64-es CPU-referenciától.

- Az értékek JSON-ként értelmeződnek: szám, `true`/`false`, lista, `"szöveg"`. Ami nem
  értelmezhető JSON-ként, az nyers szövegként megy tovább.
- A típus a meglévő alapértékhez igazodik:
  - bool: `true/false/1/0/yes/no`;
  - egész szám: csak egész értéket fogad el;
  - tuple: azonos hosszú lista kell.
- Az Advanced mező értékei **felülírják** a fülek beállításait.
- Tiltott gyökerek: `film`, `print`, `taps`. A filmet és a papírt a General fülön kell választani.
- Hibás útvonal esetén a render képenként hibát ad, a pontos üzenettel.

### Teljes paraméterlista

```powershell
$py = "$env:APPDATA\spektrafilm-lr\venv\Scripts\python.exe"
& $py "<plugin>\bridge\sfbridge.py" list-params --film kodak_portra_400 --out params.json
```

A kimenet minden levélmezőhöz tartalmazza az útvonalat, a típust és az alapértéket.

---

## 5. Bemeneti módok és színkezelés

### Lightroom render (TIFF) mód

1. `LrExportSession`: 16 bites TIFF, ProPhoto RGB, élesítés nélkül, eredeti méret
   (vagy a választott méretarány), teljes metaadattal.
2. `input_transform`:
   - `adobe_inverse` (alap):
     - ProPhoto gamma 1.8 dekódolás;
     - az ACR3 tónusgörbe inverze RGBTone módszerrel (a görbe a max/min csatornára hat,
       a középső csatorna megtartja relatív helyzetét);
     - skálázás úgy, hogy az Adobe 18,4%-os szürkéje 18,4% jelenetszürke legyen.
   - `linear`: csak a gamma 1.8 dekódolása. Akkor jó, ha a Developban lineáris/lapos profilt használtál.
   - `none`: változatlan bemenet.
3. A spektrafilm ProPhoto lineáris bemenetet kap. Az auto-expozíció itt alapból **ki** van kapcsolva,
   hogy az LR-ben beállított expozíció számítson.

Mivel a Developban beállított tónusmódosítások (Highlights, Shadows, Tone Curve, Texture stb.)
a TIFF-be beégnek, ezek a „jelenet” részévé válnak. A legtisztább bemenethez:
Adobe Standard profil, minden tónuscsúszka 0, élesítés 0, zajszűrés tetszés szerint.

### Eredeti RAW mód

- `spektrafilm.utils.raw_file_processor` (rawpy/LibRaw) dekódol, lineárisan.
- A fehéregyensúly lehet `as_shot`, `daylight` vagy `tungsten`; lencsekorrekció opcionális.
- A Develop beállítások (vágás, retus, maszkok) **nem** érvényesülnek.
- Az auto-expozíció alapból be van kapcsolva.
- Nem RAW fájlok (JPEG/TIFF/PSD) ebben a módban is automatikusan LR renderrel mennek.

### Kimenet

- Színtér: ProPhoto RGB, Adobe RGB (1998), Display P3, sRGB vagy ITU-R BT.2020.
- A megfelelő átviteli függvénnyel (CCTF) kódolva, 16 bitesen, ICC profillal.
- Az EXIF/IPTC/XMP az eredetiből másolódik, a `Xmp.crs.*` (Develop) mezők nélkül.

---

## 6. Creative profile sütés

```
Adobe által renderelt ProPhoto γ1.8 rácspont (32³)
  → γ1.8 dekódolás → ACR3 inverz → × mid-gray erősítés  (= jelenet-lineáris)
  → spektrafilm simulate() (grain/halation/blur/diffúzió/auto-exp./szkenner-korrekció KI)
  → ÷ papírfehér → γ1.8 kódolás → uint16
  → DNG RGBTable (delta az identitáshoz) → zlib → Adobe base85 → crs:Table_<MD5>
```

- **Papírfehér-normalizálás**: egy −10…+12 EV-s semleges rámpa maximuma lesz a 100%.
  Így a profil nem „szürkíti” a fehéret.
- **Match mid-gray** (alap): olyan bemeneti erősítést keres, amelynél a 18,4%-os
  jelenetszürke L\*50-re renderelődik. Így a profil átlagos fényessége megegyezik az
  Adobe Standardéval. Ha kikapcsolod, a film saját sűrűségét látod; ez sokszor sötétebb vagy világosabb.
- **XMP jellemzők**:
  - `PresetType=Look`, `CameraProfile=Adobe Standard`;
  - `SupportsSceneReferred=True`, `SupportsOutputReferred=False`, ezért csak RAW-on jelenik meg;
  - `SupportsAmount=True` (Amount 0–200%).
- **Identity profil**: diagnosztika. Változatlan táblát süt. Ha ez nem pontosan
  Adobe Standard kinézetű, a kódolás vagy a telepítés hibás.
- A kódoló bit-pontosan egyezik egy LR-ben validált SpektraLR profillal. A sütött tábla
  átlagos eltérése tőlük ΔE76 ≈ 0,24.
- Az ACR3 görbe a híddal együtt érkezik. A DNG SDK publikus `dng_render.cpp`
  fájljából (commit `7039dd5`) kinyert tábla kész lett, így az előnézethez és a
  renderhez nincs hálózati kapcsolat. Saját `dng_render.cpp` továbbra is megadható a
  `--curve` kapcsolóval vagy a spec `curve_source` kulcsával.

---

## 7. A Python bridge parancssorból

```powershell
$py = "$env:APPDATA\spektrafilm-lr\venv\Scripts\python.exe"
$br = "<plugin>\bridge\sfbridge.py"

& $py $br doctor --full                      # verziók, útvonal, próba-szimuláció
& $py $br list-profiles --out profiles.json  # filmek és papírok
& $py $br list-params --film kodak_ektar_100
& $py $br render --jobs jobs.json [--curve dng_render.cpp]
& $py $br build-profile --spec spec.json
```

Minden parancs JSON-t ír a stdout-ra, `--out` megadásával fájlba is.

**Példa: kötegelt render Lightroom nélkül**

```json
{
  "result_file": "C:/tmp/result.json",
  "defaults": {
    "input_mode": "raw",
    "raw": {"white_balance": "daylight", "lens_correction": true},
    "output_color_space": "Display P3",
    "params": {"film": "kodak_portra_400", "print": "kodak_endura_premier",
               "overrides": {"film_render.grain.agx_particle_area_um2": 0.4},
               "advanced": "enlarger.y_filter_shift = 3"}
  },
  "jobs": [
    {"input": "C:/photos/a.CR3", "output": "C:/out/a_portra.tif"},
    {"input": "C:/photos/b.NEF", "output": "C:/out/b_portra.tif"}
  ]
}
```

**Példa: profil saját mappába, telepítés nélkül**

```json
{"name": "Ektar warm", "group": "My films", "output_dir": "C:/tmp/profiles",
 "match_mid_gray": true, "divisions": 32,
 "params": {"film": "kodak_ektar_100", "overrides": {"enlarger.y_filter_shift": -4}}}
```

---

## 8. JSON sémák

### `jobs.json` (render)

| Kulcs | Típus | Leírás |
|---|---|---|
| `progress_file`, `cancel_file`, `result_file` | útvonal | Protokollfájlok (opcionális) |
| `defaults` | objektum | Minden jobra érvényes alapértékek |
| `jobs[].input` | útvonal | LR export TIFF vagy eredeti RAW |
| `jobs[].input_mode` | `tiff` / `raw` | |
| `jobs[].input_transform` | `adobe_inverse` / `linear` / `none` | Csak `tiff` módban |
| `jobs[].input_gain_ev` | szám | Bemeneti erősítés EV-ben |
| `jobs[].raw` | `{white_balance, temperature, tint, lens_correction}` | Csak `raw` módban |
| `jobs[].metadata_source` | útvonal | Ahonnan az EXIF/IPTC másolódik |
| `jobs[].output` | útvonal | Cél TIFF |
| `jobs[].output_color_space` | szöveg | `ProPhoto RGB`, `Adobe RGB (1998)`, `sRGB`, `Display P3`, `ITU-R BT.2020` |
| `jobs[].bit_depth` | 16 | |
| `jobs[].params` | `{film, print, overrides, advanced}` | `print` lehet üres/null: ilyenkor a film ajánlott papírja |

`result.json`: `{"status": "ok|cancelled|partial|failed|running", "results": [{ "ok", "output", "seconds" | "error", "trace" }]}`

### `spec.json` (build-profile)

| Kulcs | Leírás |
|---|---|
| `profiles[]` | Több profil egyszerre; minden elem felülírhatja a felső szintű kulcsokat |
| `name`, `group` | Megjelenő név és csoport a Profile Browserben |
| `output_dir` | Alapból a CameraRaw Settings/`<group>` mappa |
| `params` | Mint a rendernél (`film`, `print`, `overrides`, `advanced`) |
| `match_mid_gray` | bool, alapból `true` |
| `identity` | bool, diagnosztikai profil |
| `divisions` | 2–32, alapból 32 |
| `curve_source` | helyi `dng_render.cpp` |
| `description`, `copyright` | XMP mezők |

Eredmény: `results[] = {ok, name, path, fingerprint, white_y, gain_ev, film, divisions}`.

---

## 9. Metaadat és Re-render

| Mező | Látható | Tartalom |
|---|---|---|
| `spektrafilm film` (`sfFilm`) | igen, kereshető, Library Filterben böngészhető | a film azonosítója (pl. `kodak_portra_400`) |
| `spektrafilm source` (`sfSource`) | igen | az eredeti fotó katalógus-UUID-ja |
| `sfParams` | rejtett | a teljes beállítás JSON-ban |

A *Re-render* az `sfParams` alapján nyitja meg a dialógust, és az eredeti fotóból számol
újra. Az eredetinek a katalógusban kell lennie (UUID alapján keresi).
Szűrés filmre: Library Filter › Metadata › *spektrafilm film*.

Minden render mellé kerül a TIFF mellé egy `<kimeneti név>.sfrecipe.json` oldalkártya:

```json
{
  "format": "spektrafilm-lr-recipe", "version": 1,
  "plugin": "0.3.0", "engine": "<tényleges commit vagy verzió>",
  "engine_info": { "version": "0.3.4", "commit": "<commit>", "source": "<telepítési forrás URL vagy útvonal>" },
  "bridge": "0.3.0", "created": "2027-01-01 10:00:00",
  "source": { "uuid": "<katalógus-UUID>", "path": "/photos/IMG_0001.CR3" },
  "settings": { "film": "kodak_portra_400", "print": "", "values": { }, "advanced": "" }
}
```

Az `engine_info` a bridge által ténylegesen betöltött spektrafilm-csomagot rögzíti
(verzió, ha megállapítható, commit, és a telepítési forrás), nem csak a bővítmény
rögzített commitját. Az `engine` az örökölt commit-mező; engine-információ nélkül a
rögzített commitra esik vissza.

Az oldalkártya nem tartalmazza a kimeneti mappa beállításait, így hordozható. Ha az
`sfParams` hiányzik, a *Re-render* ebből a fájlból tölti be a beállításokat, és UUID vagy
útvonal alapján keresi meg a forrást. A film és a papír neve valódi Lightroom-kulcsszóként
is bekerül (a `spektrafilm` kulcsszó alá), így a szokásos Library-szűrők és okos
gyűjtemények működnek rá.

A Lightroom plugin-SDK-ja nem tud fotót törölni a katalógusból. A *Kijelölt render
cseréje* ezért a kijelölt TIFF-et írja felül helyben, megtartva a katalóguselemet; ha a film
vagy a kimeneti mappa változik, új fájl készül.

---

## 10. Teljesítmény-hangolás

- A Python indulása és az importok ~10 s-ot vesznek igénybe hívásonként.
  **Több képet egyszerre** renderelj: egy hívás dolgozza fel az összeset.
- Az első futás numba JIT fordítása ~70 s, egyszeri. A cache a venvben marad.
- A 25%-os méret kb. 16× kevesebb pixel. Próbához ideális.
- Apple Siliconon vagy NVIDIA GPU-s Windowson hagyd bekapcsolva a **GPU-gyorsítást** a
  Plug-in Managerben. Az MLX (Apple) vagy a CuPy/CUDA 12 (Windows NVIDIA; kísérleti) a
  GPU-ra teszi a pipeline-t, és jellemzően többször gyorsabb a CPU-nál; a bridge
  előnézethez, rendereléshez, mintalapokhoz és profilépítéshez is használja. A GPU-út
  float32-es és saját soros csempézése van, ezért a lenti CPU-s csempe-/szálbeállítások
  rá nem vonatkoznak. A float64-es CPU-referenciához kapcsold ki a preferenciát (vagy írd
  be: `settings.compute_backend = cpu`).
- A szemcse (különösen `n_sub_layers` > 1 és `sublayers_active`) és a halation a
  legdrágább lépések. Próbánál kapcsold ki őket.
- A memóriaigény nagy, mert a CPU-út float64-ben számol. Nagyon nagy (50 MP feletti) képeknél több GB RAM is kellhet; ilyenkor használj kisebb kimeneti méretet. A GPU-út float32 pufferokat tart az eszközön, és soronként csempézi a hosszú képkockákat, de a nagyon nagy képhez így is sok GPU-memória kell.

---

## 11. Hibakeresés

| Fájl | Tartalom |
|---|---|
| `logs/setup*.log` | uv telepítés, venv, pip |
| `logs/render.log`, `logs/profile.log` | A bridge teljes kimenete, Python stack trace |
| `%TEMP%\spektrafilm-lr\<munka>\` | `jobs.json`, `spec.json`, `progress.json`, `result.json`, LR export (a művelet végén mindig törlődik) |

- Egy render kézzel is reprodukálható: írj egy `jobs.json`-t a 7. pont mintájára, és futtasd: `python sfbridge.py render --jobs jobs.json`.
- `doctor --full`: ha ez működik, a Python oldal rendben van, a hiba a Lua/LR oldalon keresendő.
- Proxy mögött az uv a `HTTPS_PROXY` környezeti változót használja.
  Ezt a Lightroom indítása előtt kell beállítani.

---

## 12. Fejlesztés

### Új vezérlő hozzáadása

1. `Params.lua` › `Params.defs`: új elem
   `{ tab, path, kind = 'number'|'bool'|'choice', min, max, default, digits, lut }`.
   A `default` értéknek egyeznie kell a spektrafilm alapértékével; ezt teszt ellenőrzi.
2. `I18n.lua`: `p.<path>` (felirat) és `p.<path>.tip` (tooltip) **mindkét** nyelven.
3. Teszt: `pytest tests -q`. Ez ellenőrzi:
   - a kulcsok meglétét és a két nyelv egyezését;
   - a `%` helyőrzők egyezését;
   - az alapértékek egyezését a spektrafilmmel.

### Új nyelv

1. `I18n.lua`: `I18n.LANGUAGES` lista bővítése, és `S.<kód>` tábla a teljes kulcskészlettel.
2. Készítsd el vagy fordítsd le a felhasználói, beállítási és Expert útmutatót a
   `docs/` mappában, vedd fel őket a `tools/build_help.py` `GUIDES` táblázatába,
   majd generáld újra a HTML-t.

### Súgó újragenerálása

```powershell
.venv\Scripts\python.exe tools\build_help.py
```

A build nyelvenként három, egymásból elérhető oldalt készít beágyazott CSS-sel,
nyelvváltóval és az útmutatók közötti navigációval:

- `docs/User_guide.md` → `help/help_en.html`;
  `docs/Felhasznaloi_utmutato.md` → `help/help_hu.html`;
- `docs/Settings_guide.md` → `help/settings_en.html`;
  `docs/Settings_utmutato.md` → `help/settings_hu.html`;
- `docs/Expert_guide.md` → `help/expert_en.html`;
  `docs/Expert_utmutato.md` → `help/expert_hu.html`.

### Engine wheel

A plugin a tesztelt engine wheelt a `spektrafilm.lrplugin/vendor` mappában szállítja
(`spektrafilm-0.3.4-py3-none-any.whl`, `engine-wheel.json` és `NOTICE.md`), a Setup
pedig ezt a helyi wheelt telepíti. A kiadási munkafolyamat
(`.github/workflows/engine-wheel.yml`) verziócímkéknél újraépíti. Helyben:

```powershell
.venv\Scripts\python.exe tools\build_engine_wheel.py --output-dir dist
```

A szkript a commitot a `Runtime.lua` fájlból olvassa, letölti a GitHub-archívumot
(vagy a `--archive` / `--source-dir` kapcsolót használja), belemásolja a
`data/engine_build.json` build-stampet, és kiírja a `dist/engine-wheel.json`
manifestet a SHA256-tal. Motorváltáskor az új wheelt és manifestet a
`spektrafilm.lrplugin/vendor` mappába kell másolni, és a `Runtime.ENGINE_WHEEL` értékét
frissíteni. A híd a stampből olvassa ki a commitot, így a receptek továbbra is rögzítik
az engine commitját.

### Tesztek

```powershell
uv venv --python 3.13
uv pip install -r requirements-dev.txt      # -e ../spektrafilm
.venv\Scripts\python.exe -m pytest tests -q
```

- `tests/test_bridge.py`: színmatek (gamma, ACR3 inverz), paraméterleképezés, render,
  profil-kódolás (oda-vissza kódolás, identitás-tábla, kis sütés).
- `tests/test_engine_wheel.py`: a beépített engine wheel, build-stampje, manifestje és
  SHA256-ja, valamint a benne lévő GPU-backend fájlok.
- `tests/test_offline_bundle.py`: platform-/lock-konfiguráció, a pinelt uv hash-ek
  egyezése a `Runtime.lua` fájllal, lock-parszolás, valamint a `dist/` alatt helyben
  buildelt bundle-ök ellenőrzése.
- `tests/test_bw_pack.py`: a csomagolt FLX B&W profilcsomag (manifest, ellenőrzőösszegek,
  engedélyezett és kikapcsolt listázás, papírválasztás, valamint mind a 18 film véges,
  semleges renderje).
- `tests/test_help_docs.py`: mind a hat HTML-útmutatót legenerálja, és ellenőrzi a
  nyelvüket, a navigációt, a helyi hivatkozásokat és a fejezetazonosítókat.
- `tests/test_lua_plugin.py`: Lua 5.1 a `lupa` csomaggal, mockolt `Lr*` modulokkal. Ellenőrzi:
  - hogy minden `.lua` fájl lefordul;
  - a JSON round-tripet, a paraméter-specifikációt és az I18n konzisztenciát;
  - a forrásmappa-ellenőrzést;
  - egy valódi bridge-hívást a generált wrapperen át, szóközös útvonallal.
- Ami **nem** tesztelhető automatikusan: maga a Lightroom UI. Ehhez a README kézi
  ellenőrzőlistáját kell végigjárni.

### Kiadás

1. Ha más spektrafilm verziót rögzítesz: írd át a `Runtime.SPEKTRAFILM_COMMIT` értékét, és futtasd a teszteket egy friss venvben.
2. `Info.lua` › `VERSION`.
3. A `spektrafilm.lrplugin` mappát csomagold zipbe. Benne kell lennie a `help/`, a `bridge/`
   és a `profile-packs/` mappának; a `__pycache__` mappáknak nem.

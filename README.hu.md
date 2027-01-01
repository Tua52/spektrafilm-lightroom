# spektrafilm for Lightroom Classic

[English](README.md) · **Magyar**

Adobe Lightroom Classic plugin, amely Andrea Volpato
[spektrafilm](https://github.com/andreavolpato/spektrafilm) szimulációját hozza el
Lightroomba. A spektrafilm az analóg film és a fotónagyítás spektrális, fizikai alapú
szimulációja.

> Státusz: **0.2.0, kísérleti.** A Python oldal, a Lua kód és a csomagolt dokumentáció
> automatikusan tesztelt, a Lightroom Classic-on belüli működést viszont még kézzel kell
> kipróbálni (lásd [Kézi teszt-ellenőrzőlista](#kézi-teszt-ellenőrzőlista-lrc-ben)).

Dokumentáció:

- [Felhasználói útmutató (magyar)](docs/Felhasznaloi_utmutato.md) · [User guide (English)](docs/User_guide.md):
  egyszerű, lépésről lépésre. Ugyanez HTML súgóként a pluginban is benne van (a
  **Help / Súgó** gomb minden ablakban).
- [Beállítások útmutatója (magyar)](docs/Settings_utmutato.md) · [Settings guide (English)](docs/Settings_guide.md):
  a Plug-in Manager minden vezérlője, futtatókörnyezet-kezelés, motorforrások,
  szakértői felülírások és diagnosztika. A bővítmény beállításaiban a **?** gomb
  közvetlenül ezt nyitja meg.
- [Expert útmutató (magyar)](docs/Expert_utmutato.md) · [Expert guide (English)](docs/Expert_guide.md):
  CLI, JSON sémák, színkezelési matek, bővítés, hibakeresés. Az alapértelmezett
  kiadás az angol.
- [Változásnapló](CHANGELOG.md) · [Ütemterv](ROADMAP.md): kiadott változások és tervezett munka.
- [A spektrafilm részletesen](#a-spektrafilm-részletesen): mit csinál a motor,
  film-katalógus, mintarenderek, receptek.

---

## Tartalom

- [Mit tud?](#mit-tud)
- [A spektrafilm részletesen](#a-spektrafilm-részletesen)
- [Architektúra](#architektúra)
- [Telepítés](#telepítés)
- [spektrafilm frissítése és verziók](#spektrafilm-frissítése-és-verziók)
- [Teljesítmény](#teljesítmény-mért-windows-cpu)
- [Korlátok és hátrányok](#korlátok-és-hátrányok)
- [Hibakeresés](#hibakeresés)
- [Kézi teszt-ellenőrzőlista](#kézi-teszt-ellenőrzőlista-lrc-ben)
- [Fejlesztés és tesztek](#fejlesztés-és-tesztek)
- [Mi alapján készült, licencek](#mi-alapján-készült-licencek-köszönet)

---

## Mit tud?

A plugin két, egymást kiegészítő módon dolgozik.

| | **1. Render (teljes szimuláció)** | **2. Creative profile (élő előnézet)** |
|---|---|---|
| Eredmény | Új 16 bites TIFF (alapból az eredeti mellett), stackelve | Adobe „creative profile” (`.xmp`), a Develop *Profile Browser*-ben |
| Szemcse (grain) | ✅ | ❌ |
| Halation / scatter / glare | ✅ | ❌ |
| Diffúziós szűrők, lencse-blur | ✅ | ❌ |
| DIR coupler (rétegközi hatás) | ✅ | ✅ (csak pixelenkénti része) |
| Film + papír szín és tónus | ✅ | ✅ (32³-as 3D LUT-ként) |
| Sebesség | ~7–10 s / 0,7 MP, több tíz s / 24 MP | azonnali, csúszkával állítható erősség |
| Develop-szerkesztések megmaradnak | Lightroom render bemeneti módban igen | igen |
| Működik JPEG/TIFF fotón | igen | **nem**, csak RAW-on |

Mindkét módban elérhető mind a 20 film és mind a 8 nagyítópapír, amit a spektrafilm
ismer (lásd a [katalógust](#film--és-papírkatalógus)).

### Funkciók

- **Library / File › Plug-in Extras** menüpontok:
  - *Render film simulation…*: a kijelölt fotók renderelése.
  - *Render with last settings*: a kijelölés újrarenderelése az utolsó beállításokkal,
    felugró ablak nélkül.
  - *Re-render with changed settings…*: egy korábbi render újrafuttatása az eredeti
    forrásról, az elmentett beállításokkal mint kiindulóponttal.
  - *Build creative profile (live preview)…*: profil sütése egy filmhez vagy az összeshez.
  - *Setup / check Python runtime*: a Python környezet telepítése, frissítése, ellenőrzése.
  - *Create support bundle…*: naplók, doctor-eredmény és plugin-/futtatókörnyezet-adatok
    zipbe csomagolása hibabejelentéshez (fotó nem kerül bele).
- **Felhasználóbarát, kétnyelvű felület:**
  - angol (alapértelmezett) és magyar nyelv, bármikor átváltható (nyelvválasztó minden
    ablakban és a Plug-in Managerben);
  - minden vezérlőn tooltip, ami elmagyarázza, mit csinál és mik a jellemző értékek;
  - **Help / Súgó** gomb, ami a beépített felhasználói útmutatót a megfelelő fejezetnél
    nyitja meg, valamint **?** gomb a Plug-in Managerben, ami a beállítások útmutatóját
    nyitja meg;
  - mindhárom útmutató offline HTML-ként is a bővítményben van, egymás közötti
    navigációval és nyelvváltóval;
  - üdvözlőablak az első használatkor, ami elmagyarázza a két módot és a telepítést.
- **Két bemeneti mód** renderhez:
  - *Lightroom render*: LR exportál egy 16 bites ProPhoto TIFF-et a Develop
    beállításaiddal, a plugin pedig visszaszámolja belőle a jelenet-lineáris fényt
    (az Adobe tónusgörbe inverze).
  - *Original RAW*: a spektrafilm saját RAW-feldolgozója (rawpy/LibRaw) dolgozik,
    valódi jelenet-lineáris adattal, de a Develop-szerkesztések figyelmen kívül maradnak.
- **Paraméter-fülek:** Exposure, Grain, Halation, Optics (43 vezérlő, spektrafilm
  alapértékekkel, „Reset” gombokkal), plusz egy *Advanced* mező, ahol a spektrafilm
  **bármely** (~133) paramétere megadható `útvonal = érték` formában.
- **Előnézet mindkét ablakban:** az első kijelölt fotó 480 px-es renderje a
  beállítások mellett, nagyobb Eredeti és Eredmény panelekkel. Változtatás után ~0,5 s-mal
  magától frissül (*Élő előnézet*), van *Előnézet frissítése* gomb. A külön nagyítási
  eszköztáron Teljes kép, 1:1, 2×, 3×, 4×, mínusz/plusz, iránygombok, *Középre* és
  *Navigáció szinkronizálása* érhető el. A nagyítás csak a kész 480 px-es előnézetet
  vágja, nem renderel újra; 1:1 esetén valódi előnézeti képpontokat mutat. A
  szinkronizálás kikapcsolásával csak az Eredmény mozog, az Eredeti a teljes képen marad.
  A motor elindulása után egy frissítés
  kb. 0,5–2 s (az első indulás 10–60 s). A render-előnézet a teljes szimulációt mutatja
  szemcsével és halationnel, a profil-előnézet azt, amit a sütött profil csinál (csak
  szín és tónus). RAW módban az előnézet fél méretben dekódol, hogy kevés memóriát
  használjon.
- **Presetek:** kereshető preset-választó, külön Betöltés/Mentés/Törlés/Minden alapra, illetve
  Importálás/Exportálás műveletekkel. A Mentés egy sorban kér nevet az aktuális beállítások
  eltárolásához; a presetek megosztható `.json` fájlba exportálhatók és onnan importálhatók.
  A kimeneti mappa és a JPEG másolat beállítása nem része a presetnek.
- **Metaadat:** a renderelt képeken saját mezők vannak (`spektrafilm film`,
  `spektrafilm source`, rejtett paraméter-JSON). A Library Filterben filmre lehet
  szűrni, és a *Re-render* ezekből dolgozik. A film és a papír neve kulcsszóként is
  bekerül a katalógusba (a `spektrafilm` kulcsszó alá). Minden render mellé kerül egy
  `.sfrecipe.json` oldalkártya a kinézettel, a forrás azonosítójával és a motor
  commitjával; ebből a *Re-render* akkor is visszatudja olvasni a beállításokat, ha a
  katalógus plugin-metaadatai elvesznek.
- **Kimenet:** 16 bites TIFF, választható színtér (ProPhoto, Adobe RGB, Display P3,
  sRGB, Rec.2020), beágyazott ICC profillal, az eredeti EXIF/IPTC adataival.
  A neve `<eredeti>_sf_<film>.tif`, és ütközés esetén `-1`, `-2` stb. utótagot kap.
  A **Kimenet** fülön választható, hogy az eredeti mellé, egy almappába (alapértelmezés:
  `spektrafilm`) vagy saját mappába kerüljön, és bekapcsolható, hogy a Lightroom a render
  után egy teljes méretű sRGB JPEG másolatot is exportáljon. A master a TIFF marad.
- **Az újrarenderelés alapból a kijelölt rendert írja felül** (ugyanaz a fájl és
  katalóguselem, nem készül `-1`/`-2` másolat). A *Kijelölt render cseréje* kikapcsolásával
  a régi megmarad, és új fájl készül. Csak változatlan film és kimeneti mappa esetén cserél.
- **Batch előnézet és újrapróbálás:** egynél több fotós köteg előtt a plugin durva becslést
  mutat a kimeneti méretről, időről és szabad lemezterületről. Ha néhány fotó elhasal vagy
  a motor menet közben leáll, az elkészült fotók megmaradnak, a többieket ugyanazokkal a
  beállításokkal újra lehet próbálni.
- **Méret:** 100/75/50/25 % gyors próbákhoz.
- **Megszakítás:** a progress bar „X” gombja leállítja a Python oldalt is.
- **Automatikus telepítés:** első használatkor a plugin letölti az
  [uv](https://github.com/astral-sh/uv)-t, létrehoz egy Python 3.13-as virtuális
  környezetet, és telepíti bele a spektrafilmet egy rögzített, tesztelt commitból.
- **Saját spektrafilm verzió:** a Plug-in Managerben betallózhatsz egy helyi
  spektrafilm mappát (pl. egy frissebb klónt). Lásd:
  [spektrafilm frissítése](#spektrafilm-frissítése-és-verziók).

---

## A spektrafilm részletesen

### Mi a spektrafilm?

A [spektrafilm](https://github.com/andreavolpato/spektrafilm) Andrea Volpato nyílt
forráskódú (GPLv3) Python projektje, ami az **analóg színes fotózást** szimulálja. Nem
„szemre” készült film-LUT-okat használ, hanem a valódi fénykép **fizikai és kémiai
láncát** modellezi: jelenet fénye, film, előhívás, nagyító, papír. A modellek a
filmek **publikált adatlapjaiból** épülnek fel.

Ettől más az eredmény, mint a megszokott film presetekkel:

- a színek a filmrétegek **spektrális érzékenységéből** és a festékek **abszorpciós
  spektrumából** jönnek, így a filmre jellemző színeltolódás, telítettség és
  csúcsfény-lecsengés „magától” megjelenik;
- a tónusgörbe a negatív és a papír **karakterisztikus (denzitás-) görbéjének**
  kombinációja, így a kontraszt és a csúcsfény-tömörítés úgy viselkedik, mint egy valódi
  nagyításon;
- a térbeli hatásokat (szemcse, halation, szórás) a filmformátum **fizikai méretében**
  szimulálja, így a 35 mm-es szemcse másképp néz ki, mint a 120-as középformátumé.

### A szimulált folyamat

```
 jelenet (lineáris RGB)
   │  spektrális felskálázás (RGB → fényspektrum, „hanatos2025”)
   ▼
 GÉP        objektív-blur, opcionális diffúziós szűrő (Pro-Mist stb.), expozíció / auto-expozíció
   ▼
 FILM       3 színréteg (alrétegek) · spektrális érzékenység → látens kép
            · denzitásgörbék · DIR csatolók · maszkoló csatolók (narancs maszk)
            · halation + szórás · sztochasztikus szemcse
   ▼
 NAGYÍTÓ    fényforrás + dikroikus Y/M szűrők (CC) · nagyítási expozíció · előfelvillantás
            · nagyító-objektív blur / diffúzió
   ▼
 PAPÍR      a papír spektrális érzékenysége · papír denzitásgörbék · glare
   ▼
 SZKENNELÉS megvilágító · szkenner-blur, fehér/fekete korrekció
   ▼
 kimeneti RGB (sRGB, ProPhoto, …)
```

**Negatív** filmeknél a kép végigmegy a teljes láncon (negatív → nagyítás → szken).
**Dia (pozitív)** filmeknél nincs nagyítás: magát az előhívott filmet „szkenneli”
(`io.scan_film = true`). Negatívnál az `io.scan_film = true` magát a nyers, narancs
maszkos negatívot mutatja.

### Kulcsfogalmak

| Fogalom | Mi ez? | Mit látsz belőle? |
|---|---|---|
| **Spektrális érzékenység** | Mennyire reagál egy filmréteg az egyes hullámhosszakra. | Filmre jellemző színszétválasztás, pl. a Portra lágy bőrtónusai, az Ektar telített vörösei és kékjei. |
| **Denzitás- (karakterisztikus) görbe** | Az előhívott réteg optikai denzitása a log expozíció függvényében (H&D görbe). | A negatívok széles csúcsfény-tűrése, a diák meredek kontrasztja. |
| **Maszkoló csatolók** | Színes csatolók a negatívban, amelyek a festékek nem kívánt elnyelését korrigálják. | A negatívok narancs alapja; tisztább színek a nagyításon. |
| **DIR csatolók** | Előhívás-gátlót felszabadító csatolók: az egyik réteg előhívása lassítja a többit, térben is. | Nagyobb telítettség és helyi „él” kontraszt (élesebbnek látszó részletek). A `film_render.dir_couplers.amount` állítja. |
| **Halation** | Az emulzión átmenő fény a filmhordozóról visszaverődik a vörösérzékeny rétegbe. | Vörös-narancs fénylés lámpák és világos élek körül (a klasszikus Vision3 éjszakai look). |
| **Szórás (scatter)** | Fényszórás az emulzión belül. | A finom részletek és a csúcsfények enyhe lágyulása. |
| **Szemcse** | Az ezüst-halogenid kristályok sztochasztikus modellje rétegenként és alrétegenként, fizikai méretben. | Valósághű, színrétegenkénti, denzitásfüggő szemcse; nagyobb formátumon finomabb. |
| **Nagyító szűrők (CC)** | A színes nagyító sárga és bíbor dikroikus szűrői, Kodak CC egységben. | A nagyítás színegyensúlya: Y+ → kékebb, M+ → zöldebb (mint a sötétkamrában). |
| **Nagyítási expozíció** | A virtuális papír megvilágítási ideje. | Világosabb / sötétebb nagyítás, papírszerű tónusgörbével. |
| **Előfelvillantás (preflash)** | A papír egyenletes előmegvilágítása. | Kisebb kontraszt, több részlet a nagyítás csúcsfényeiben. |
| **Glare** | A film/papír felületi szórt fénye. | Kissé megemelt feketék, „nyomtatottabb” hatás. |

### Film- és papírkatalógus

Negatív filmek (és a papír, amit a plugin alapból választ hozzájuk):

| Film | Típus | Alap papír | Jellemző karakter / használat |
|---|---|---|---|
| Kodak Portra 160 | negatív, ISO 160 | Portra Endura | Finom szemcse, lágy és semleges; portré, esküvő jó fényben. |
| Kodak Portra 400 | negatív, ISO 400 | Portra Endura | A klasszikus: meleg bőrtónus, óriási expozíciós tűrés; portré, hétköznapok. |
| Kodak Portra 800 / Push 1 / Push 2 | negatív, ISO 800 (1600, 3200) | Portra Endura | Gyenge fény, több szemcse; a push változatok kontrasztosabbak. |
| Kodak Ektar 100 | negatív, ISO 100 | Portra Endura | Nagyon finom szemcse, magas telítettség; táj, utazás. |
| Kodak Gold 200 | negatív, ISO 200 | Portra Endura | Meleg, nosztalgikus amatőrfilm. |
| Kodak Ultramax 400 | negatív, ISO 400 | Portra Endura | Erőteljes amatőrfilm, látható szemcse. |
| Kodak Vision3 50D / 250D | mozi negatív, nappali | Vision 2383 | Mozis look, mérsékelt kontraszt. |
| Kodak Vision3 200T / 500T | mozi negatív, műfényes | Vision 2383 | Éjszakai város, neon, erős halation; „cinematic”. |
| Kodak Verita 200D | negatív, nappali | Vision 2383 | Mozi stílusú negatív. |
| Fujifilm C200 | negatív, ISO 200 | Crystal Archive Type II | Hűvös-zöldes amatőr look. |
| Fujifilm Pro 400H | negatív, ISO 400 | Crystal Archive Type II | Légies, pasztell, kissé hűvös. |
| Fujifilm X-Tra 400 | negatív, ISO 400 | Crystal Archive Type II | Amatőr Fuji: zöldek, kontraszt. |

Diafilmek (pozitív), közvetlenül szkennelve, papír nélkül:

| Film | Jellemző karakter / használat |
|---|---|
| Fujifilm Velvia 100 | Rendkívül telített, kontrasztos; táj. |
| Fujifilm Provia 100F | Semleges, pontos diafilm. |
| Kodak Ektachrome 100 | Tiszta, kissé hűvös diafilm. |
| Kodak Kodachrome 64 | Legendás mély vörösek és sűrű árnyékok. |

Nagyítóanyagok: Kodak Portra Endura, Supra Endura, Ultra Endura, Endura Premier,
Ektacolor Edge (papírok), Kodak Vision 2383 és Vision Premier 2393 (mozi kópiafilmek),
Fujifilm Crystal Archive Type II (papír). Bármelyik negatív bármelyik papírral
kombinálható (pl. Portra 400 a 2383-on mozikópia-lookhoz).

> Upstream megjegyzés: a Fujifilm adatok kevésbé konzisztensek, mint a Kodak adatok,
> ezért a Fuji eredmények több korrekciót igényelhetnek.

### Mintarenderek

Minden minta ugyanabból a tesztképből készült (`img/test/portrait_leaves_*.tif` a
spektrafilm repóban), **a plugin saját paraméter-leképezésével**
([tools/make_samples.py](tools/make_samples.py)), kicsinyített méretben,
alapbeállításokkal, ha nincs másként jelölve. Ekkora méretben a szemcse alig látszik.

| Referencia (sima sRGB, film nélkül) | Kodak Portra 400 | Kodak Ektar 100 | Kodak Gold 200 |
|---|---|---|---|
| ![](docs/img/samples/original.jpg) | ![](docs/img/samples/kodak_portra_400.jpg) | ![](docs/img/samples/kodak_ektar_100.jpg) | ![](docs/img/samples/kodak_gold_200.jpg) |

| Fujifilm Pro 400H | Kodak Vision3 500T (2383-on) | Fujifilm Velvia 100 (dia) | Kodak Kodachrome 64 (dia) |
|---|---|---|---|
| ![](docs/img/samples/fujifilm_pro_400h.jpg) | ![](docs/img/samples/kodak_vision3_500t.jpg) | ![](docs/img/samples/fujifilm_velvia_100.jpg) | ![](docs/img/samples/kodak_kodachrome_64.jpg) |

Paraméter-példák:

| Portra 400, negatív szken (`io.scan_film = true`) | Portra 400, melegebb nagyítás (Y −6, M −2 CC) | Portra 400, +2 EV túlexponálva | Vision3 500T + Black Pro-Mist 0,5 |
|---|---|---|---|
| ![](docs/img/samples/portra_400_negative_scan.jpg) | ![](docs/img/samples/portra_400_warm_print.jpg) | ![](docs/img/samples/portra_400_overexposed.jpg) | ![](docs/img/samples/vision3_500t_pro_mist.jpg) |

Mit érdemes megfigyelni:

- A **referencia** a lineáris adat sima konverziója: digitális csúcsfények,
  lecsengés nélkül. Minden filmes változat a maga módján tömöríti a csúcsfényeket és
  tolja el a színeket.
- **Portra 400 vs. Ektar 100:** az Ektar levelei telítettebbek és kontrasztosabbak, a
  Portra lágyabban tartja a bőrt.
- A **diák** (Velvia, Kodachrome) jóval kontrasztosabbak: az árnyékok bezárnak, a
  színek sűrűsödnek.
- **Negatív szken:** ez maga az előhívott negatív, a maszkoló csatolók narancs
  maszkjával.
- **+2 EV:** a negatív széles tűrése és az automatikus nagyítási expozíció nagyrészt
  elnyeli a túlexponálást. Csak az árnyékok és a színsűrűség változik kicsit. Ezért
  hat keveset a *Camera exposure* csúszka, amíg a *Print auto compensation* be van
  kapcsolva.
- **Melegebb nagyítás:** a nagyító Y és M szűrőjének csökkentése melegíti a képet,
  pont mint a sötétkamrában.

A minták újragenerálása (a repó mellett kell egy spektrafilm klón):
`.venv\Scripts\python.exe tools\make_samples.py`.

### Receptek

Beállítások a render ablakhoz. Ami nincs felsorolva, az alapértéken marad. A `kódként`
írt útvonalak az *Advanced* mezőbe is beírhatók. A vezérlők neve angol UI szerint
szerepel; magyar UI-n a tooltip mutatja a megfelelőt.

| Look | Film / papír | Beállítások |
|---|---|---|
| **Klasszikus portré** | Portra 400 / Portra Endura | alapértékek; melegebb bőrhöz *Print Y filter shift* −3…−5. |
| **Finomszemcsés középformátumú portré** | Portra 160 | *Film format (mm)* = 60 (6×6) vagy 70 (6×7). A szemcse finomabb, a halation arányosan kisebb lesz. |
| **Telített táj** | Ektar 100 | *Film format* 60; extra erőhöz *Film gamma factor* 1,05–1,1. |
| **Diás táj** | Velvia 100 | alapértékek; *Film format* 60–120 közép/nagyformátumhoz. Sűrű árnyékokra számíts, mint valódi diánál. |
| **Mozis éjszaka / neon** | Vision3 500T / Vision 2383 | *Halation amount* 1,5–2, *Highlight boost (EV)* 2–3 (visszaépíti a beégett lámpák energiáját, így látszanak a glóriák). |
| **Mozikópia-look állóképen** | Portra 400 / **Vision 2383** | a papírt kézzel válaszd ki: több kontraszt, mozis színek. |
| **Álomszerű / lágy csúcsfények** | bármelyik | *Camera diffusion filter* be, Black Pro-Mist, *Camera filter strength* 0,25–0,5; *Camera halo warmth* +0,3 meleg glóriához. |
| **Push, karcos** | Portra 800 Push 2 | *Particle area* 0,4–0,6 (durvább szemcse); *Film format* 35 vagy kisebb (pl. 16 a 16 mm-es lookhoz). |
| **Laposabb, matt nagyítás** | bármelyik negatív | *Preflash exposure* 0,02–0,05, vagy *Morph print curves* + *Print gamma factor* 0,8. |
| **Vintage amatőr kép** | Gold 200 vagy Fujifilm C200 | *Film format* 35, *Film glare (%)* 0,1–0,2, *Camera lens blur (µm)* 5–10. |
| **Kevesebb „filmszín”, semlegesebb** | Portra 160 | *DIR coupler amount* 0,5; *Print Y/M filter shift* a semlegesítéshez. |

### Példák az Advanced mezőhöz

Az *Advanced* fül soronként egy `útvonal = érték` sort fogad (vagy `;`-vel
elválasztva). Az érték JSON (`true`, szám, `[a, b, c]`, `"szöveg"`) vagy sima szöveg.

```ini
# durvább szemcse, lágyabb csomók
film_render.grain.particle_area_um2 = 0.5
film_render.grain.blur = 1.0

# saját halation erősség csatornánként (R, G, B)
film_render.halation.halation_strength = [0.08, 0.02, 0]

# maga a negatív
io.scan_film = true

# 16 mm-es mozi képkocka
camera.film_format_mm = 16

# diffúzió a nagyítón a gép helyett
enlarger.diffusion_filter.active = true
enlarger.diffusion_filter.filter_family = "glimmerglass"
enlarger.diffusion_filter.strength = 0.3
```

Az összes paraméter teljes, naprakész listája (alapértékekkel) lekérdezhető a
bridge-ből, lásd az [Expert útmutatót](docs/Expert_utmutato.md):
`python sfbridge.py list-params --film kodak_portra_400`.

### A spektrafilm Lightroomon kívül

Az upstream projekt három csomagból áll:

1. `spektrafilm`: a szimulációs runtime (ezt használja a plugin).
2. `spektrafilm_gui`: asztali alkalmazás (napari), élő vezérlőkkel és előnézeti
   móddal. `pip install -e .` után a `spektrafilm` paranccsal indul.
3. `spektrafilm_lut_creator`: `.cube` / `.3dl` / Hald-CLUT LUT csomagokat és OCIO
   konfigurációkat süt:

   ```bash
   spektrafilm-lut build --film kodak_portra_400 --print kodak_portra_endura \
       --input vlog --output srgb --ocio-config --out ./build/lut_bundles/
   spektrafilm-lut list film
   ```

Python API (ahogy a bridge is használja):

```python
from spektrafilm import init_params, simulate
from spektrafilm.utils.io import load_image_oiio, save_image_oiio

image = load_image_oiio("photo_linear_prophoto.tif")       # jelenet-lineáris ProPhoto RGB
params = init_params(film_profile="kodak_portra_400", print_profile="kodak_portra_endura")
params.camera.film_format_mm = 35
params.film_render.grain.particle_area_um2 = 0.2
params.enlarger.y_filter_shift = -5
result = simulate(image, params)                            # sRGB, megjelenítésre kész
save_image_oiio("photo_portra400.jpg", result)
```

Az upstream által felsorolt kapcsolódó implementációk (a Python projekt a referencia):

- gyors Vulkan implementáció a [vkdt](https://jo.dreggn.org/vkdt/src/pipe/modules/filmsim/readme.html)-ben (hanatos);
- [OFX plugin](https://spektrafilm.114c.de/) (Aedan);
- [Rust implementáció](https://github.com/turbasvin/spektrafilm-rs) (turbasvin);
- LUT-alapú híd az [ART](https://artraweditor.github.io/SpectralFilmSimHowto)-ban (agriggio).

További olvasnivaló (a spektrafilm hivatkozásai): Giorgianni & Madden, *Digital Color
Management* (2. kiadás, 2008); Hunt, *The Reproduction of Colour* (6. kiadás, 2004).

---

## Architektúra

```
Lightroom Classic (Lua SDK)
  │  Menük, dialógusok, export, import, stack, metaadat
  │
  │  jobs.json / spec.json  ──►  .cmd (Win) / .sh (mac) wrapper
  │                               │  LrTasks.execute (csak exit code jön vissza)
  │  progress.json  ◄──────────── │
  │  cancel.flag    ──────────►   │
  │  result.json    ◄──────────── ▼
  │                      Python 3.13 venv (uv)
  │                        sfbridge.py → spektrafilm_lr_bridge
  │                          ├─ render.py        bemenet → simulate() → TIFF + metaadat
  │                          ├─ preview.py       ablak-előnézetek (preview-serve)
  │                          ├─ adobe_profile.py 3D LUT sütés → RGBTable XMP
  │                          ├─ color.py         Adobe gamma 1.8 / ACR3 görbe / inverz
  │                          ├─ params_map.py    UI értékek → RuntimePhotoParams
  │                          └─ cli.py, protocol.py
  ▼                              │
  catalog:addPhoto + stack       ▼
                           spektrafilm (upstream, változatlan)
```

**Miért külső folyamat?** A Lightroom Lua SDK nem tud natív kódot betölteni, és
pixeleket sem kap. A spektrafilm Python + numba + scipy alapú, így csak külön
folyamatként futhat. Az SDK `LrTasks.execute` hívása csak exit code-ot ad vissza,
ezért a kommunikáció fájlokon át megy: a feladatleírás, a haladás, a megszakítás és az
eredmény is JSON fájl.

**Miért kell a profil?** A külső render nem élő: minden csúszkaállítás újabb
renderelést jelent. Az Adobe creative profile egy 3D színtábla (RGBTable), amit az
Adobe Camera Raw motor valós időben alkalmaz. A plugin a spektrafilm
szín- és tónusviselkedését egy ilyen táblába „süti”. Ez pontos, de csak pixelenkénti
leképezés lehet, ezért a térbeli effektusok (szemcse, halation) kimaradnak belőle.

### Renderelési folyamat

1. **Bemenet**
   - *LR render* mód: `LrExportSession` → 16 bites ProPhoto TIFF egy ideiglenes
     mappába, élesítés nélkül.
   - *RAW* mód: az eredeti fájl útvonala közvetlenül.
2. **Lineáris fény visszanyerése** (`color.py`)
   - `adobe_inverse`: ProPhoto gamma 1.8 dekódolás, utána az ACR3 tónusgörbe
     inverze (RGBTone módszer, hiba ~1e-15), majd mid-gray skálázás, hogy az Adobe
     18%-os szürkéje jelenet-szinten is 18% legyen.
   - `linear`: csak a gamma dekódolása (lapos/lineáris LR profilhoz).
   - `none`: változatlanul.
3. **spektrafilm `simulate()`**: ProPhoto lineáris bemenet, a kért kimeneti
   színtér a megfelelő átviteli függvénnyel (cctf).
4. **Mentés**: OpenImageIO 16 bites TIFF + ICC. A metaadat az eredetiből másolódik,
   az `Xmp.crs.*` Develop-beállítások nélkül, hogy LR ne alkalmazza újra őket.
5. **Import**: `catalog:addPhoto`, stack az eredeti fölé, saját metaadat-mezők
   kitöltése, végül az új fotók kijelölése.

### Profilsütés

1. Egy semleges expozíciós rámpa (−10…+12 EV) lefuttatásával megmérjük a papírfehéret.
   A kimenetet 1/fehér-tel skálázzuk, így a papírfehér lesz a 100%.
2. *Match mid-gray*: megkeressük azt a bemeneti erősítést, amellyel a 18,4%-os
   jelenetszürke L\*50-re renderelődik, ahogy az Adobe Standardnál is.
3. Egy 32³-as rács (ProPhoto, gamma 1.8, Adobe által renderelt értékek) minden
   pontjánál: Adobe-render → jelenet-lineáris (ACR3 inverz) → spektrafilm →
   skálázás → gamma 1.8 → uint16.
4. Kódolás: DNG SDK RGBTable bináris → zlib → Adobe base85 → `crs:Table_<MD5>`.
   Ez bit-pontosan egyezik egy Lightroomban már validált SpektraLR profillal.
5. Telepítés:
   - Windows: `%APPDATA%\Adobe\CameraRaw\Settings\<csoport>\`
   - macOS: `~/Library/Application Support/Adobe/CameraRaw/Settings/<csoport>/`

   Ezután az LR-t **újra kell indítani**.

A spektrafilmen belül a LUT-hoz kikapcsoljuk a térbeli és sztochasztikus lépéseket
(grain, halation, blur, diffúzió), az auto-expozíciót és a szkenner-korrekciókat.

---

## Telepítés

Követelmények:

- Lightroom Classic (SDK 6+; fejlesztve SDK 10-hez). Windows 10/11 vagy macOS.
- Internet az első setuphoz (~1 GB letöltés: numpy, scipy, numba, OpenImageIO,
  rawpy stb.).
- ~2 GB szabad hely.

Lépések:

1. Másold a `spektrafilm.lrplugin` mappát egy állandó helyre, például
   `Documents\Lightroom Plugins\`.
2. LrC: **File › Plug-in Manager… › Add**, majd válaszd ki a `spektrafilm.lrplugin`
   mappát.
3. **Library › Plug-in Extras › spektrafilm: Setup / check Python runtime** (az
   üdvözlőablak is felajánlja). Ez letölti az uv-t, létrehozza a venvet, telepíti a
   spektrafilmet, és lefuttat egy próba-szimulációt. Ez több percig tart.
4. Az első valódi rendernél a numba lefordítja a kerneleket (~1 perc, egyszeri).

A futtatókörnyezet helye:

| | Windows | macOS |
|---|---|---|
| venv, uv, ACR3 görbe cache, logok | `%APPDATA%\spektrafilm-lr\` | `~/Library/Application Support/spektrafilm-lr/` |
| Ideiglenes munkamappák | `%TEMP%\spektrafilm-lr\` | `$TMPDIR/spektrafilm-lr/` |

A `SPEKTRAFILM_LR_DATA` környezeti változóval a Python oldal adatmappája felülírható.

**Eltávolítás:** Plug-in Manager › Remove, majd töröld a fenti `spektrafilm-lr`
mappát és a CameraRaw Settings alatti profilcsoportot.

---

## spektrafilm frissítése és verziók

A plugin alapból egy **rögzített, tesztelt** spektrafilm commitot telepít
(`3bb2c2d`, 0.3.4-es verzió). Ha a spektrafilm frissül a GitHubon, az nem hat rá, így
a plugin tovább működik.

Másik verzió (pl. frissebb klón) használata:

1. Plug-in Manager › spektrafilm › **spektrafilm version** szakasz ›
   **Browse spektrafilm folder… / spektrafilm mappa tallózása…**, és válaszd ki a klón
   mappáját (amiben a `pyproject.toml` van).
2. A plugin ellenőrzi, hogy tényleg spektrafilm forrásmappa-e, elmenti, és felajánlja
   az **újratelepítést**. Szerkeszthető módban telepít (`pip install -e`), így az abban
   a mappában végzett későbbi `git pull` egy Lightroom-újraindítás után érvényes. Csak
   új függőségeknél kell újra lefuttatni a Setupot.
3. A **Use tested version / Tesztelt verzió** gomb visszaáll a rögzített commitra.

Kompatibilitás:

- A film- és papírlistát a plugin a telepített spektrafilmtől kérdezi le, így az új
  filmek automatikusan megjelennek.
- Az új paraméterek azonnal használhatók az *Advanced* mezőben.
- Ha az upstream átnevez vagy töröl egy paramétert, amit valamelyik vezérlő használ, a
  render egyértelmű `unknown parameter` hibával áll le ahelyett, hogy csendben rosszat
  csinálna. Ilyenkor válts vissza a tesztelt verzióra, vagy frissítsd a plugint.
- A **spektrafilm verzió** szakasz mutatja a telepített verziót és azt a mappát, ahonnan
  a spektrafilm ténylegesen betöltődik; a **Megjelenítés a Finderben** (Windowson
  **Megjelenítés az Intézőben**) gomb megnyitja ezt a mappát.

---

## Teljesítmény (mért, Windows, CPU)

| Művelet | Idő |
|---|---|
| Első futás (numba JIT) | ~70 s egyszer |
| Python indulás + import, hívásonként | ~10 s |
| Render, 0,5 MP | ~3–5 s |
| Render, 6 MP | ~30 s, csúcs RAM ~4,3 GB |
| Render, 12 MP | ~60 s, csúcs RAM ~8,2 GB |
| Render, 24 MP | ~2 perc, csúcs RAM ~16 GB |
| Profil sütése (32³) | ~14 s / film; mind a 20 film ~5 perc |

A renderelés kötegelt: egy Python-folyamat dolgozza fel az összes kijelölt képet, így
az indulási költség csak egyszer jelentkezik. Gyors próbához használd az 50% vagy 25%
méretet.

**Memória.** A spektrafilm float64-ben, a teljes képen dolgozik. A plugin a spektrafilm
nagyító/szkenner LUT-jaival renderel (`settings.use_enlarger_lut`,
`settings.use_scanner_lut` = true), ami kb. 2× gyorsabb és fele annyi RAM-ot igényel,
mint a teljes spektrális út; az eltérés 0..1 skálán 0,03 alatti (átlag 0,0005).
Az Advanced mezőben a `settings.use_enlarger_lut = false` sorral visszaállítható.

A bridge minden kép előtt megbecsüli a szükséges RAM-ot (~0,62 GB / kimeneti
megapixel), és összeveti a pillanatnyilag szabad memória 70%-ával (a Lightroomnak is marad). Ha nem fér bele, a
képet **teljes méretben, csempékre bontva** rendereli: a folyamat minden lépése átfedő
csempéken fut, a csempék széle (margója) akkora, amekkora távolságra az adott lépés hat
(haláció, DIR-csatolók, szemcse, diffúziós szűrő, elmosás), és a teljes képből csak két
float32 példány marad a memóriában. Az automatikus expozíciót továbbra is az egész képen
méri. Az eredmény megegyezik a normál renderrel (szemcse nélkül 1e-4 alatti eltérés; a
szemcse csempénként új véletlenmagot kap, így nem ismétlődik). Lassabb: egy 24 MP-es kép
3 GB-os keretben 199 s alatt készült ~120 s helyett, nagyon kevés szabad memóriánál több
perc is lehet. Csak ha a telepített spektrafilm-verzió nem bontható csempékre, akkor
kicsinyít (ilyenkor a záró összefoglaló kiírja a százalékot).
A keretet a `SPEKTRAFILM_LR_MAX_MEMORY_GB` környezeti változóval lehet felülírni. E
védelem nélkül a macOS kilövi a folyamatot (exit code 137), Windowson pedig
`MemoryError` jön.

---

## Korlátok és hátrányok

**Elvi korlátok**

- **Nem élő a teljes szimuláció.** A szemcse és a halation csak a renderelt TIFF-ben
  van meg. A Develop modulban csak a profil (szín és tónus) látszik élőben.
- **A profil csak RAW fotókon jelenik meg.** Jelenet-referált (`SupportsSceneReferred`)
  profil, ahogy a SpektraLR-é is. JPEG/TIFF fotón nem választható.
- **A profil közelítés:**
  - 32³ rácspont trilineáris interpolációval;
  - nincs benne térbeli effekt;
  - a DIR coupler térbeli (blur) része kimarad;
  - Adobe Standard alapprofilra épül, más kameraprofillal más az eredmény.
- **LR render módban a bemenet már Adobe-tónusozott.** Az inverz görbe csak az
  alapértelmezett ACR3 görbét veszi ki. Ha a Develop-ban Tone Curve-öt,
  Highlights/Shadows-t vagy más profilt használsz, az a „jelenetbe” sül. Ez szándékos
  (megmaradnak a szerkesztéseid), de nem fizikailag tiszta. A legtisztább
  eredményt a RAW mód vagy egy lapos LR beállítás adja.
- **RAW módban** a Develop-szerkesztések (expozíció, WB-finomítás, vágás, retus,
  maszkok) **elvesznek**. A fehéregyensúly csak As shot / Daylight / Tungsten lehet.
- **Az expozíció nagyrészt kompenzálódik.** A spektrafilm alapból automatikus
  print-expozíció kompenzációt használ, ezért a „Camera exposure” csúszka hatása
  kicsi (lásd a +2 EV mintát). Valódi világosításhoz a *Print exposure* értéket vagy a
  *Print auto compensation* kikapcsolását érdemes használni.
- **A kimenet mindig 16 bites TIFF** (nagy fájl: 24 MP ≈ 140 MB). Alapból az eredeti mellé
  kerül; a célmappa a *Kimenet* fülön megváltoztatható, és írhatónak kell lennie. A JPEG
  másolatot a Lightroom saját exportmotorja készíti.
- **Az újrarenderelés cseréje megtartja a katalóguselemet** (a Lightroom SDK nem tud fotót
  törölni a katalógusból). A TIFF helyben íródik felül; a Lightroom előnézetének frissítése
  egy pillanatig tarthat.
- **Nincs Export-filter / Publish service.** A post-process export action
  szándékosan kimaradt, mert képenként ~10 s Python indulást jelentene. Ez a jövőbeli
  fejlesztések közé tartozik.

**Gyakorlati hátrányok**

- Nagy függőség: ~1 GB Python környezet, és az első futás lassú.
- Python 3.13 kell (ezt az uv letölti magától).
- Csak CPU: a spektrafilm GPU-gyorsítását nem használjuk.
- Felületi nyelvek: csak angol és magyar.

**Nem tesztelt / kockázatos részek** (kézi teszt kell)

- Az új *Kimenet* fül (almappa/saját mappa, JPEG másolat), a helyben felülírt render
  frissítése, a preset import/export fájlválasztói a modális render-ablakban, valamint a
  kulcsszó- és oldalkártya-írás és a nagyítás/mozgatás előnézeti vezérlői.
- Maga a Lightroom Classic UI és futásidő. Fejlesztés közben nem volt elérhető LrC, a
  Lua kód mock SDK-val, Lua 5.1 alatt van tesztelve.
- macOS: shell wrapper, PATH, exit code kezelés.
- Nem ASCII karaktert tartalmazó felhasználói mappanév Lua `io.open`-nel (Windows).
- Több soros `edit_field` viselkedése az Advanced fülön; tartalékként `;` elválasztó
  is működik.
- Memória: kimeneti megapixelenként ~0,6 GB RAM. 8–16 GB-os gépeken a nagy képek
  teljes méretben, csempékre bontva készülnek, ami lassabb (lásd Teljesítmény). A szabad memória
  macOS-es kiolvasása (`vm_stat`) valódi gépen még nincs ellenőrizve.

---

## Hibakeresés

| Tünet | Teendő |
|---|---|
| „Python runtime is not set up” | Futtasd a *Setup / check Python runtime* menüpontot. |
| A setup elakad vagy hibát ad | Plug-in Manager › spektrafilm › *Open log folder*, és nézd meg a `setup-*.log` fájlt. Proxy vagy tűzfal blokkolhatja az uv/PyPI/GitHub letöltést. |
| A render hibát ad egy képre | A záró összefoglaló képenként kiírja a hibát; a részletek a `logs` mappában vannak. Az exit code 2 azt jelenti, hogy egyes képek elkészültek. |
| `exit code 137` (macOS) vagy `MemoryError` | Elfogyott a memória. Frissítsd a plugint (már automatikusan csempékre bont), zárj be más programokat, vagy válaszd az 50% méretet. |
| `unknown parameter` hiba | A te spektrafilm verziódban megváltozott egy paraméter neve. Használd a *Use tested version* gombot, vagy frissítsd a plugint. |
| Nem látszik a profil | Indítsd újra az LR-t. RAW fotón nézd, a Profile Browser *spektrafilm* csoportjában. |
| A profil „furcsa” | Készíts *Diagnostic: identity* profilt. Ha az nem pontosan Adobe Standard kinézetű, akkor kódolási vagy telepítési hibáról van szó (jelezd). |
| Túl világos vagy sötét a render | LR render módban az auto-expozíció ki van kapcsolva. Állíts a *Print exposure* értékén, vagy kapcsold be az auto-expozíciót. |
| Saját Python/spektrafilm kell | Plug-in Manager › spektrafilm: *Browse spektrafilm folder…* vagy *Python executable* (lásd az Expert útmutatót). |

---

## Kézi teszt-ellenőrzőlista (LrC-ben)

1. A plugin betöltődik a Plug-in Managerben, és a státusz „not set up” vagy „ready”.
2. Első használatkor megjelenik az üdvözlőablak; a nyelvválasztó átváltja a felületet
   angol és magyar között; a Help a felhasználói útmutatót nyitja meg, a Plug-in Manager
   **?** gombja a beállítások útmutatóját; az útmutatók navigációja offline is működik.
3. A Setup lefut, a doctor eredménye OK (és mutatja a spektrafilm útvonalát).
4. Egy RAW fotón: *Build creative profile*, **Diagnostic: identity** bekapcsolva →
   LR újraindítás → a profil pontosan úgy néz ki, mint az Adobe Standard.
5. Ugyanez Portra 400-zal: meleg, lágy, film-szerű tónus, és az *Amount* csúszka
   működik.
6. Render, LR render módban, 25%-on, 2 képre → elkészül 2 TIFF, stackelve, a
   `spektrafilm film` mezővel.
7. Render RAW módban → elkészül, és a Develop-szerkesztések nem érvényesülnek.
8. Re-render egy renderelt képen → a dialógus az előző beállításokkal nyílik, és új
   `-2` fájl készül.
9. Megszakítás render közben → leáll, és nem marad félkész import.
10. Advanced mezőbe `film_render.grain.particle_area_um2 = 0.5` → láthatóan durvább
    szemcse.
11. *Browse spektrafilm folder…* egy helyi klónnal → újratelepítés → a doctor az új
    útvonalat mutatja; a *Use tested version* visszaállít.

---

## Fejlesztés és tesztek

```
spektrafilm-lrplugin/
├─ spektrafilm.lrplugin/          ← ezt kell LR-be betölteni
│  ├─ Info.lua, Menu*.lua         menük
│  ├─ Dialogs.lua, Params.lua     UI és paraméterdefiníciók
│  ├─ Preview.lua                 élő előnézet panel (háttérben futó bridge folyamat)
│  ├─ I18n.lua                    angol/magyar szövegek, tooltipek
│  ├─ Help.lua, Welcome.lua       súgó gomb, nyelvválasztó, üdvözlőablak
│  ├─ RenderTask.lua, ProfileTask.lua
│  ├─ Runtime.lua                 uv/venv/folyamatindítás/progress/forrásmappa
│  ├─ JSON.lua                    saját JSON kódoló/dekódoló
│  ├─ MetadataProvider.lua, PluginInfoProvider.lua
│  ├─ help/                       generált HTML útmutatók, nyelvenként három
│  └─ bridge/                     Python híd (sfbridge.py + spektrafilm_lr_bridge/)
├─ tests/                         pytest: bridge + Lua (lupa, mock LR SDK)
├─ tools/
│  ├─ build_help.py               docs/*útmutató*.md → help/*.html
│  └─ make_samples.py             README mintarenderek
└─ docs/                          útmutatók, mintaképek
```

```powershell
uv venv --python 3.13
uv pip install -r requirements-dev.txt   # -e ../spektrafilm a helyi klónhoz
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe tools\build_help.py   # bármelyik csomagolt útmutató szerkesztése után
```

A dokumentációs tesztek mind a hat útmutatóoldalt egy ideiglenes mappában generálják, és
ellenőrzik a nyelvet, a navigációs füleket, az offline hivatkozásokat és a fejezet-
azonosítókat.

A Lua teszteket a [lupa](https://github.com/scoder/lupa) Lua 5.1 futtatja, az
`Lr*` modulokat mockolva. Ezeket fedik le:

- minden `.lua` fájl lefordul;
- JSON round-trip;
- a paraméter-alapértékek egyeznek a spektrafilmmel;
- az angol és magyar szövegkészlet kulcsai és helyőrzői egyeznek, és minden, a kódban
  használt kulcs létezik;
- a forrásmappa-ellenőrzés;
- egy valódi bridge-hívás a generált `.cmd` wrapperen keresztül (szóközös útvonallal).

---

## Mi alapján készült, licencek, köszönet

- **[spektrafilm](https://github.com/andreavolpato/spektrafilm)**: Andrea Volpato,
  GPLv3. A szimuláció teljes egészében ebből jön. A plugin alapból a
  `3bb2c2d2801ff68b92019cf1dbcbb133d60832bc` commitot telepíti, változtatás nélkül.
  A film/papír adatok CC BY-SA 4.0 licencűek; a sütött profilokban szerepel a
  „film modeling powered by spektrafilm” hivatkozás. A mintákhoz használt tesztkép a
  spektrafilm repóból származik. Ha tetszik a spektrafilm, érdemes
  [támogatni a szerzőt](https://buymeacoffee.com/andreavolpato).
- **[SpektraLR](https://github.com/ThomasHMD/SpektraLR)** (ThomasHMD, GPLv3): az
  Adobe-profil sütésének receptje (ACR3 inverz, gamma 1.8 ProPhoto tábla,
  fehér-normalizálás). A kódoló/dekódoló az ő LR-ben validált profiljukkal szemben
  bit-pontos, a sütött tábla eltérése átlagosan ΔE76 = 0,24.
- **Adobe DNG SDK**: az RGBTable bináris formátum és az ACR3 alapgörbe. A görbét
  **nem terjesztjük**: első használatkor letöltődik a DNG SDK publikus
  forrásából, és helyben gyorsítótárazódik.
- **[uv](https://github.com/astral-sh/uv)** (Astral): Python és venv kezelés.

A plugin licence **GPLv3** (lásd [LICENSE](LICENSE)), összhangban a spektrafilmmel.
Az Adobe, a Lightroom, a Kodak és a Fujifilm a jogtulajdonosaik védjegyei. A plugin
nem hivatalos, és nincs kapcsolatban velük.

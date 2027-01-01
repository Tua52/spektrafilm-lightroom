# spektrafilm for Lightroom Classic

[English](README.md) · **Magyar**

Adobe Lightroom Classic plugin, amely Andrea Volpato
[spektrafilm](https://github.com/andreavolpato/spektrafilm) szimulációját hozza el
Lightroomba. A spektrafilm az analóg film és a fotónagyítás spektrális, fizikai alapú
szimulációja.

> Státusz: **0.4.0, kísérleti.** A Python oldal, a Lua kód és a csomagolt dokumentáció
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
ismer (lásd a [katalógust](#film--és-papírkatalógus)). A bővítményhez csomagolt **FLX
Film Lab fekete-fehér csomag** – amely alapból be van kapcsolva, és a Plug-in Managerben
kikapcsolható – további 18 film- és 3 nyomóanyag-profillal bővíti a listát.

### Funkciók

- **Library / File › Plug-in Extras** menüpontok:
  - *Render film simulation…*: a kijelölt fotók renderelése.
  - *Render with last settings*: a kijelölés újrarenderelése az utolsó beállításokkal,
    felugró ablak nélkül.
  - *Re-render with changed settings…*: egy korábbi render újrafuttatása az eredeti
    forrásról, az elmentett beállításokkal mint kiindulóponttal.
  - *Generate samples…*: egy fotó mintakártyája: az elérhető filmek közül bármennyi kipipálható,
    a kicsinyített szimulációk pedig egyetlen feliratozott JPEG-rácsban kerülnek az
    eredeti mellé. Minden film alapbeállításokkal és az ajánlott papírjával készül; az
    eredeti referencia-csempécsként bevehető.
  - *Build creative profile (live preview)…*: profil sütése egy filmhez vagy az összeshez.
  - *Set up / repair film engine…*: a film-motor (Python-környezet) telepítése, frissítése
    és javítása.
  - *Create support bundle…*: naplók, doctor-eredmény és plugin-/futtatókörnyezet-adatok
    zipbe csomagolása hibabejelentéshez (fotó nem kerül bele).
- **A filmhez ajánlott papír követi a filmet:** a renderelő vagy a profilkészítő
  ablakban a film kiválasztásakor automatikusan beáll a filmhez ajánlott papír a
  profil metaadatából (`target_print`). Utána felülírható, az *Auto* pedig rendereléskor
  oldja fel az ajánlást. A profilkészítő *Minden film* módjában a papír *Automatikus*-ra
  áll vissza, így minden film a saját ajánlott papírjával készül.
- **Felhasználóbarát, kétnyelvű felület:**
  - angol (alapértelmezett) és magyar nyelv, bármikor átváltható (nyelvválasztó minden
    ablakban és a Plug-in Managerben);
  - minden vezérlőn tooltip, ami elmagyarázza, mit csinál és mik a jellemző értékek;
  - **Help / Súgó** gomb, ami a beépített felhasználói útmutatót a megfelelő fejezetnél
    nyitja meg, valamint **?** gomb a Plug-in Managerben, ami a beállítások útmutatóját
    nyitja meg;
  - mindhárom útmutató offline HTML-ként is a bővítményben van, egymás közötti
    navigációval és nyelvváltóval;
  - üdvözlőablak az első használatkor rövid bemutatóval, gyors kezdéssel, nyelv- és
    **Renderprofil**-választással és egy gombos filmmotor-telepítéssel; automatikus
    megjelenítése a Plug-in Manager **Üdvözlő ablak** beállításában **Be**, **Mindig be**
    vagy **Ki** módra állítható.
- **Két bemeneti mód** renderhez:
  - *Lightroom render*: LR exportál egy 16 bites ProPhoto TIFF-et a Develop
    beállításaiddal, a plugin pedig visszaszámolja belőle a jelenet-lineáris fényt
    (az Adobe tónusgörbe inverze).
  - *Original RAW*: a spektrafilm saját RAW-feldolgozója (rawpy/LibRaw) dolgozik,
    valódi jelenet-lineáris adattal, de a Develop-szerkesztések figyelmen kívül maradnak.
- **Paraméter-fülek:** Exposure, Grain, Halation, Optics (43 vezérlő, spektrafilm
  alapértékekkel, „Reset” gombokkal), plusz egy *Advanced* mező, ahol a spektrafilm
  **bármely** (~133) paramétere megadható `útvonal = érték` formában.
- **Előnézet mindkét ablakban:** az első kijelölt fotó renderje a beállítások mellett,
  nagyobb Eredeti és Eredmény panelekkel. Változtatás után ~0,5 s-mal magától frissül
  (*Élő előnézet*), van *Előnézet frissítése* gomb. Az **Előnézet minősége** választóval
  **Gyors (480 px, alapértelmezett)** vagy **Részletes (1440 px)** mód használható; a
  részletes kilencszer annyi képpontot renderel, így nagyítva élesebb marad a részlet,
  de tovább tart és több memóriát használ. A választás megjegyződik. A külön nagyítási
  eszköztáron Teljes kép, 1:1, 2×, 3×, 4×, mínusz/plusz, iránygombok, *Középre* és
  *Navigáció szinkronizálása* érhető el. A nagyítás csak a kész előnézetet vágja, nem
  renderel újra; 1:1 esetén a választott minőségű előnézet valódi képpontjait mutatja. A
  szinkronizálás kikapcsolásával csak az Eredmény mozog, az Eredeti a teljes képen marad.
  A motor elindulása után egy frissítés
  kb. 0,5–2 s (az első indulás 10–60 s). A render-előnézet a teljes szimulációt mutatja
  szemcsével és halationnel, a profil-előnézet azt, amit a sütött profil csinál (csak
  szín és tónus). RAW módban az előnézet fél méretben dekódol, hogy kevés memóriát
  használjon.
- **Presetek:** natív preset-választó, amely a kiválasztott presetet azonnal alkalmazza,
  **Mentés…** gombbal és **Továbbiak…** menüvel (Átnevezés, Duplikálás, Törlés, Importálás,
  Exportálás). A Mentés párbeszédablakban kér nevet; a presetek megosztható `.json` fájlba
  exportálhatók és onnan importálhatók. A kimeneti mappa és a JPEG másolat beállítása nem
  része a presetnek.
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
  környezetet, és telepíti bele a pluginba csomagolt, tesztelt spektrafilm-motort
  (az engine nem töltődik le a GitHubról).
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

### Fekete-fehér profilcsomag

A **Fekete-fehér filmek – FLX Film Lab** csomag a bővítménnyel együtt érkezik, és
alapból be van kapcsolva: 18 fekete-fehér filmprofilt és három ezüst nyomóanyag-profilt
ad a film- és papírlistákhoz. Az elemek `[B&W]` jelölést kapnak, és a következő
megnyitott párbeszédben már látszanak. A **File › Plug-in Manager › spektrafilm ›
Profilcsomagok** alatt kikapcsolható; ilyenkor a lista a beépített 20 filmre és 8
nyomóanyagra szűkül. Nem kell hozzá semmit telepíteni vagy a Python-környezetet
újraépíteni.

A filmek: Agfa APX 25 / 100 / 400, Fujifilm Neopan 100 Acros II és Neopan 1600,
Ilford Delta 100 / 400 / 3200, FP4 Plus, HP5 Plus, Pan F Plus, Ortho Plus,
Kodak Double-X 5222, T-Max 100, T-Max P3200, Tri-X 400, Tri-X 400 (Push 2), valamint
Leica Monopan 50. A papír a film `target_print` mezőjét követi: a 17 still B&W filmhez
**Ilford Multigrade RC Deluxe**, a Kodak Double-X 5222-höz **Kodak 2302** nyomófilm.
Az **Ilford Multigrade FB Classic** a still filmekhez kézzel választható alternatíva.

A profilok [FLX Film Lab](https://github.com/felixjablonka/flx-film-lab) (Felix
Jablonka) 2.5.1-es változatából származnak, módosítatlanul, CC BY-SA 4.0 licenccel; a
forrás commit és a fájlok ellenőrzőösszege a csomag `manifest.json` fájljában, a
licenc és az attribúció a `NOTICE.md` és a `LICENSE-CC-BY-SA-4.0.txt` fájlban van.
A FLX saját motorjának további B&W-funkciói (például a Multigrade-fokozatok kezelése
és a gyártói B&W szemcseadatok) nem részei a profiloknak, ezért itt a main motor
általános grain- és kontrasztkezelése működik.

> Upstream megjegyzés: a Fujifilm adatok kevésbé konzisztensek, mint a Kodak adatok,
> ezért a Fuji eredmények több korrekciót igényelhetnek.

### Mintarenderek

Minden minta ugyanabból a tesztképből készült (`img/test/portrait_leaves_*.tif` a
spektrafilm repóban), **a plugin saját paraméter-leképezésével**
([tools/make_samples.py](tools/make_samples.py)), kicsinyített méretben,
alapbeállításokkal, ha nincs másként jelölve. Ekkora méretben a szemcse alig látszik.

A *Generate samples…* menüpont bármelyik saját fotóból ugyanilyen mintakártyát készít,
a kipipált filmekkel és a választott csempe mérettel.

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
film_render.grain.agx_particle_area_um2 = 0.5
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
params.film_render.grain.agx_particle_area_um2 = 0.2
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
  │                          ├─ samples.py       filmminták → JPEG-rács
  │                          ├─ adobe_profile.py 3D LUT sütés → RGBTable XMP
  │                          ├─ color.py         Adobe gamma 1.8 / ACR3 görbe / inverz
  │                          ├─ params_map.py    UI értékek → RuntimePhotoParams
  │                          └─ cli.py, protocol.py
  ▼                              │
  catalog:addPhoto + stack       ▼
                           spektrafilm (pinelt, GPU-képes fork)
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
- Internet az első setuphoz, kivéve ha offline bundle-t használsz (~200–300 MB letöltés:
  core Python-függőségek, Python, uv és az opcionális GPU kiegészítés; az engine wheel
  a pluginba van csomagolva).
- ~700 MB szabad hely.

Lépések:

1. Másold a `spektrafilm.lrplugin` mappát egy állandó helyre, például
   `Documents\Lightroom Plugins\`.
2. LrC: **File › Plug-in Manager… › Add**, majd válaszd ki a `spektrafilm.lrplugin`
   mappát.
3. **Library › Plug-in Extras › spektrafilm: Set up / repair film engine…** (az
   üdvözlőablak is felajánlja). Ez letölti a pinelt, SHA256-tal ellenőrzött uv-t,
   létrehozza a venvet, telepíti a beépített spektrafilm engine-t és a lockolt
   függőségeket, majd lefuttat egy próba-szimulációt. Ez több percig tart.
4. Az első valódi rendernél a numba lefordítja a kerneleket (~1 perc, egyszeri).

A futtatókörnyezet helye:

| | Windows | macOS |
|---|---|---|
| venv, uv, logok | `%APPDATA%\spektrafilm-lr\` | `~/Library/Application Support/spektrafilm-lr/` |
| Ideiglenes munkamappák | `%TEMP%\spektrafilm-lr\` | `$TMPDIR/spektrafilm-lr/` |

A Setup csak a híd core függőségeit telepíti a `requirements-core.lock` alapján (plusz az
opcionális MLX vagy CUDA kiegészítést, ha van ilyen). Az
upstream GUI- és LUT-készítő stackje (PySide6, napari, Pillow stb.) nem kerül fel.
Az ACR3 tónusgörbe-tábla a híddal együtt érkezik, így a rendernél a setup után nincs
szükség hálózati kapcsolatra.

### Offline telepítés

Az engine wheel már a pluginba van csomagolva, és a Setup hálózat nélkül is lefuthat.
Készítsd el (vagy töltsd le a CI artifactok közül) a platformodhoz tartozó bundle-t:

```powershell
python tools/build_offline_bundle.py --platform macos-arm64 --output-dir dist/offline --archive
# vagy: --platform windows-x64
```

A bundle tartalmazza a teljes wheelhouse-t a core lockhoz és a platform GPU
kiegészítéséhez (`wheels/`), egy önálló Python 3.13-at (`python/`), a pinelt uv
binárist (`uv/`) és a `manifest.json` fájlt. Támogatott platformok: **macOS arm64**
(core + MLX) és **Windows x64** (core + CUDA/CuPy). Csomagold ki úgy, hogy a mappája
`spektrafilm.lrplugin/offline/<platform>/` legyen (például
`spektrafilm.lrplugin/offline/macos-arm64/`), vagy add meg azt a mappát a
Plug-in Manager **Speciális beállítások › Offline bundle mappája** mezőjében. Utána
futtasd a szokásos **Film-motor beállítása / javítása** műveletet. A Setup ellenőrzi a
manifestet és az engine commitot, átmásolja a bundle Pythonját a futtatókörnyezet
mappájába, `uv --offline` paranccsal létrehozza a venvet, és `--offline --no-index
--find-links` módban telepíti az engine-t, a core és a GPU kerekeket. A bundle mappa
későbbi megváltoztatása nem töri el a környezetet.

A generált bundle-ök nagyok (~200–300 MB platformonként), ezért a `dist/` alatt
(git-ignored) vagy CI artifactként élnek, nem a repóban. Az NVIDIA GPU opcionális; nélküle
a Windows bundle csak a core kerekeket telepíti, és a CPU-út marad aktív.

**Eltávolítás:** Plug-in Manager › Remove, majd töröld a fenti `spektrafilm-lr`
mappát és a CameraRaw Settings alatti profilcsoportot.

---

## spektrafilm frissítése és verziók

A plugin alapból a **beépített, tesztelt** spektrafilm engine wheelt telepíti
(0.3.4-es verzió, a GPU-képes fork `5d14af4` commitjából; lásd Köszönet és
`spektrafilm.lrplugin/vendor/NOTICE.md`). A Setup ezt a helyi wheelt telepíti, a motort
nem tölti le a GitHubról. Ha a spektrafilm frissül a GitHubon, az nem hat rá, így a plugin
tovább működik.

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

## Teljesítmény (mért)

Az idők a CPU-tól, a szabad memóriától és az engine cache-étől függnek. Az *öregebbként*
jelölt teljes képes értékek a korábbi Windows CPU-s mérésből származnak; a csempés értékek
10 magos Apple M4 / 16 GB-on (2027-01).

| Művelet | Idő |
|---|---|
| Első futás (numba JIT) | ~70 s egyszer |
| Python indulás + import, hívásonként | ~1–2 s meleg numba cache-sel; ~10 s hidegen |
| Render, 0,5 MP (teljes kép) | ~3–5 s |
| Render, 1,5 MP | ~4,4 s teljes kép → ~2,6 s szálas csempékkel (M4) |
| Render, 6 MP | ~12–15 s teljes kép → ~6–7 s szálas csempékkel (M4); korábbi teljes képes mérés: ~30 s, csúcs ~4,3 GB |
| Render, 12 MP | ~60 s, csúcs ~8,2 GB (korábbi teljes képes mérés) |
| Render, 24 MP | ~2 perc, csúcs ~16 GB (korábbi teljes képes mérés) |
| Profil sütése (32³) | ~14 s / film; mind a 20 beépített film ~5 perc |
| Render, 3,8 MP, teljes bridge CLI (szemcse + haláció + glare, LUT-ok) | ~8,7 s CPU → ~3,3 s GPU (M4, 16 GB); a render lépés ~7,6 → ~2,2 s |

A renderelés kötegelt: egy Python-folyamat dolgozza fel az összes kijelölt képet, így
az indulási költség csak egyszer jelentkezik. Az azonos beállítású feladatok újrahasználják
az előfeldolgozott paramétereket és a SimulationPipeline-t, így a film/nagyító/szkenner
LUT-cache-ek képek között is melegen maradnak. Gyors próbához használd az 50% vagy 25%
méretet.

**GPU-gyorsítás.** macOS 15 vagy újabb, Apple Silicon gépen a Setup a saját, hashelt
lockjából telepíti az opcionális MLX csomagot. Windows x86_64 alatt NVIDIA GPU-val és
CUDA 12-t támogató driverrel a Setup külön, hashelt lockból `cupy-cuda12x`-et telepít, és
a bridge a fork CuPy/CUDA backendjét használja; NVIDIA eszköz nélkül a Windows is a CPU-n
marad. A CUDA-út a forkban kísérleti, és ezen a gépen nem mértük. A Plug-in Manager **GPU-gyorsítás** szakaszában
található kapcsoló (alapértelmezésben be) hatására a bridge az előnézeteket, fotókat,
mintalapokat és profilokat `settings.compute_backend = mlx` és
`settings.gpu_precision = float32` beállítással rendereli, a köztes adatokat Metalon, a
GPU-n tartva. A pinelt motor a spektrafilm GPU-képes forkja; a CPU-út továbbra is a
referencia. GPU-rendernél a bridge kikapcsolja a saját CPU-s csempeszálait, és a motor
soros csempézésére bízza a nagy képek memóriában tartását; a köteg egy folyamatban marad,
hogy a GPU-s LUT-cache-ek újrahasznosuljanak. Ha a motornak nincs compute backendje, vagy
a kiválasztott GPU-backend (MLX/Metal vagy CuPy/CUDA) hiányzik vagy nem használható, a
bridge csendben a CPU-t használja. Egyetlen
renderelés CPU-ra kényszerítéséhez írd az Advanced mezőbe: `settings.compute_backend = cpu`.
A GPU-renderelés float32-et használ (a Metalon nincs float64; a CUDA-út is float32-re van állítva): a szemcse/glare véletlen
mintázata eltér, a float64-es CPU-referenciától való átlagos eltérés jellemzően néhány
1e-4 a 0..1 skálán, nagyon erős fényeknél és a haláció szórásánál helyi eltérésekkel.
Kapcsold ki a beállítást, ha pontos, float64-es CPU-renderre van szükség.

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
szemcse/glare véletlen mintázata csempénként új magot kap). Csak ha a telepített
spektrafilm-verzió nem bontható csempékre, akkor kicsinyít (ilyenkor a záró összefoglaló
kiírja a százalékot).

Egy node csempéi függetlenek, ezért a bridge most szálmedencében, párhuzamosan rendereli
őket. A szálak számát a CPU-k száma és a csempék munkaterületére maradó memória korlátozza;
a csempe oldalhosszát úgy csökkenti, hogy az összes szál munkaterülete ugyanabba a keretbe
férjen, és a numba saját szálait is ehhez igazítja. Ha egy csempe akkora lenne, hogy csak
egy-két csempe jutna a szálaknak, felülről korlátozza, hogy a szálak ki legyenek használva.
A M4-en mérve a 6 MP-es render ~12–15 s-ról ~6–7 s-ra csökken (csúcs ~2,5 GB 4 GB-os
keretnél, ~1,9 GB 2 GB-nál). Ezért a legalább 0,25 MP-es képek a szálas csempés utat
használják, ha egynél több csempeszál befér, akkor is, ha a teljes kép beférne; a kisebb
renderek maradnak a teljes képes úton. Nagyon szűk keretnél a csempék továbbra is kicsik
lehetnek, és lassabb a render.

A nagyon nagy térbeli hatósugár kivétel. Egy Black Pro-Mist 0,5 diffúziós szűrő PSF-sugara
24 MP-es renderen (alapértelmezett 35 mm-es filmformátumnál) 1300 px feletti, ezért a
csempe magjához ekkora halo kell, és a csempézés nagyon redundánssá válik. A bridge a
szálak számánál a valódi csempe méretet veszi figyelembe, így már nem indít egyszerre több
óriás csempét, és ha az ilyen kép befér, a teljes képes utat választja. Ha nem fér be, a
render **Renderprofil** menüje dönt a render ablak Kimenet fülén:

- **Minőség**: sebességért sosem csökkenti a felbontást; megtartja a
  teljes felbontást és lassú csempékkel renderel.
- **Kiegyensúlyozott** (alapértelmezés): a teljes képes utat használja a legnagyobb beférő méretben, de csak
  akkor, ha a kért méret legalább 50%-a megmarad; különben teljes felbontás és csempézés.
- **Sebesség**: a teljes képes utat használja a legnagyobb beférő méretben (10%-ig), ami
  tovább csökkentheti a felbontást; a záró összefoglaló kiírja a százalékot. Ha még a 10%
  sem fér be, teljes felbontás és csempézés.

A választott kinézet (a szűrővel együtt) mindig megmarad. A menü az aktuális renderre
érvényes, és felülírja a `SPEKTRAFILM_LR_LARGE_EFFECT_POLICY` környezeti változót. Szakértői
felülírásként az Advanced mezőbe írható `bridge.render_profile = quality | balanced | speed`
(ez felülírja a menüt); a régebbi `bridge.large_effect_policy`/környezeti `auto` és `tile`
értékek továbbra is a `speed`, illetve `quality` aliasei. Vagy csökkentsd a diffúziós szűrő
`camera.diffusion_filter.spatial_scale` értékét, kapcsold ki erre a renderre, illetve
használd az 50%/25% méretet.

A `SPEKTRAFILM_LR_TILE_THREADS=1` beállítással kikapcsolható a csempe-párhuzamosság (vagy
egy számmal korlátozható). A `SPEKTRAFILM_LR_BATCH_WORKERS` felülírja a batch
worker-számot. A köteg egy folyamatban marad, ha a csempés út már kihasználja az összes
magot; csak akkor osztja a képeket worker-folyamatokra, ha minden kijelölt feladat a teljes
képes utat használná (például sok kis kép, vagy kikapcsolt csempe-párhuzamosság). Minden
worker a memóriakeret egy részét kapja, az eredmények pedig a bemeneti sorrendben maradnak.
A `SPEKTRAFILM_LR_MAX_MEMORY_GB` a memóriakeretet írja felül. E védelem nélkül a macOS
kilövi a folyamatot (exit code 137), Windowson pedig `MemoryError` jön.

A CPU-úton az engine továbbra is float64-ben számol. Az általános, CPU-s float32 változat
mérve és elvetve: a kernerek többsége úgyis float64-re konvertál, és az eredmény (főleg a
grain) megváltozott. A GPU-út szándékos kivétel: az MLX az Apple GPU-ján float32-ben
számol, innen származik a nagy sebességnövekedés.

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

- Python környezet: ~0,5 GB (csak core függőségek), az első futás lassú.
- Python 3.13 kell (ezt az uv letölti magától).
- A GPU-gyorsítás Apple Siliconon az opcionális MLX backendet, Windows x86_64 alatt NVIDIA
  GPU-val a kísérleti CuPy/CUDA 12 backendet használja. float32-ben fut, ezért a
  szemcse/glare mintázata és néhány nagyon erős, nagy kontrasztú él eltér a float64-es
  CPU-referenciától. Más platformokon (vagy használható GPU nélkül) a renderelés a CPU-n fut.
- Felületi nyelvek: csak angol és magyar.

**Nem tesztelt / kockázatos részek** (kézi teszt kell)

- Az új *Kimenet* fül (almappa/saját mappa, JPEG másolat), a helyben felülírt render
  frissítése, a preset import/export fájlválasztói a modális render-ablakban, valamint a
  kulcsszó- és oldalkártya-írás és a nagyítás/mozgatás előnézeti vezérlői.
- Maga a Lightroom Classic UI és futásidő. Fejlesztés közben nem volt elérhető LrC, a
  Lua kód mock SDK-val, Lua 5.1 alatt van tesztelve.
- macOS: shell wrapper, PATH, exit code kezelés.
- Windows NVIDIA CUDA-gyorsítás: a GPU/driver felismerés, a hashelt CuPy lock és a
  backend kiválasztása mockolt tesztekkel ellenőrzött, de a CuPy utat valódi NVIDIA
  hardveren/Windowson a fejlesztés során nem futtattuk.
- Nem ASCII karaktert tartalmazó felhasználói mappanév Lua `io.open`-nel (Windows).
- Több soros `edit_field` viselkedése az Advanced fülön; tartalékként `;` elválasztó
  is működik.
- Memória: kimeneti megapixelenként ~0,6 GB RAM. 8–16 GB-os gépeken a nagy képek
  teljes méretben, csempékre bontva, csempeszálakkal készülnek (lásd Teljesítmény). A szabad memória
  macOS-es kiolvasása (`vm_stat`) valódi gépen még nincs ellenőrizve.

---

## Hibakeresés

| Tünet | Teendő |
|---|---|
| „spektrafilm is not set up yet” | Futtasd a *Set up / repair film engine…* menüpontot. |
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
   angol és magyar között; a renderprofil alapértelmezése Kiegyensúlyozott; a Help a
   felhasználói útmutatót nyitja meg, a Plug-in Manager **?** gombja a beállítások
   útmutatóját; az útmutatók navigációja offline is működik. A Plug-in Managerben az
   **Üdvözlő ablak › Automatikus megjelenítés** megőrzi a Be / Mindig be / Ki választást,
   az **Üdvözlő ablak megjelenítése** gomb pedig nem változtat rajta.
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
9. *Generate samples* egy fotón két filmmel és az eredetivel bepipálva → egy
   `<név>_samples.jpg` rács keletkezik a fotó mellé, felirattal a csempék alatt.
   Generálás közben megszakítás → nem íródik mintakép.
10. Megszakítás render közben → leáll, és nem marad félkész import.
11. Advanced mezőbe `film_render.grain.agx_particle_area_um2 = 0.5` → láthatóan durvább
    szemcse.
12. *Browse spektrafilm folder…* egy helyi klónnal → újratelepítés → a doctor az új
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
│  ├─ RenderTask.lua, SampleTask.lua, ProfileTask.lua
│  ├─ Runtime.lua                 uv/venv/folyamatindítás/progress/forrásmappa
│  ├─ JSON.lua                    saját JSON kódoló/dekódoló
│  ├─ MetadataProvider.lua, PluginInfoProvider.lua
│  ├─ requirements-core.in/.lock  core Python-függőségek (hash-elt lock)
│  ├─ requirements-gpu.in/.lock   opcionális Apple Silicon MLX kiegészítés (hash-elt lock)
│  ├─ requirements-cuda12.in/.lock opcionális Windows NVIDIA CUDA kiegészítés (hash-elt lock)
│  ├─ vendor/                    beépített spektrafilm engine wheel + manifest/notice
│  ├─ help/                       generált HTML útmutatók, nyelvenként három
│  └─ bridge/                     Python híd (sfbridge.py + spektrafilm_lr_bridge/)
├─ tests/                         pytest: bridge + Lua (lupa, mock LR SDK)
├─ tools/
│  ├─ build_help.py               docs/*útmutató*.md → help/*.html
│  ├─ build_engine_wheel.py       a beépített engine wheel + manifest újraépítése
│  ├─ build_offline_bundle.py     offline wheelhouse + Python + uv bundle platformonként
│  └─ make_samples.py             README mintarenderek
└─ docs/                          útmutatók, mintaképek
```

```powershell
uv venv --python 3.13
uv pip install -r requirements-dev.txt   # -e ../spektrafilm a helyi klónhoz
.venv\Scripts\python.exe -m pytest tests -q
.venv\Scripts\python.exe tools\build_help.py   # bármelyik csomagolt útmutató szerkesztése után
.venv\Scripts\python.exe tools\build_engine_wheel.py   # a beépített engine wheel + manifest újraépítése
.venv\Scripts\python.exe tools\build_offline_bundle.py --platform all --output-dir dist/offline --archive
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
  `5d14af4e3b16b1fe282126943f03ac1d74d81c19` commitját telepíti
  ([21Z121Z1/spektrafilm](https://github.com/21Z121Z1/spektrafilm) fork), amely megtartja
  a referenciaként szolgáló CPU-utat, és hozzáadja az opcionális MLX/Metal compute
  backendet (valamint kísérleti CuPy/Halide backendeket). Előre buildelt wheelként a
  `spektrafilm.lrplugin/vendor` mappában van, és onnan települ.
  A film/papír adatok CC BY-SA 4.0 licencűek; a sütött profilokban szerepel a
  „film modeling powered by spektrafilm” hivatkozás. A mintákhoz használt tesztkép a
  spektrafilm repóból származik. Ha tetszik a spektrafilm, érdemes
  [támogatni a szerzőt](https://buymeacoffee.com/andreavolpato).
- **[SpektraLR](https://github.com/ThomasHMD/SpektraLR)** (ThomasHMD, GPLv3): az
  Adobe-profil sütésének receptje (ACR3 inverz, gamma 1.8 ProPhoto tábla,
  fehér-normalizálás). A kódoló/dekódoló az ő LR-ben validált profiljukkal szemben
  bit-pontos, a sütött tábla eltérése átlagosan ΔE76 = 0,24.
- **[FLX Film Lab](https://github.com/felixjablonka/flx-film-lab)** (Felix Jablonka):
  a csomagolt fekete-fehér film- és nyomóanyag-profilok (18 film, 3 nyomóanyag)
  forrása a 2.5.1-es változat `84b2260` commitjából. A profilfájlok módosítatlanok,
  CC BY-SA 4.0 licencűek; a részletek a
  `spektrafilm.lrplugin/profile-packs/flx-bw/NOTICE.md` fájlban vannak.
- **Adobe DNG SDK**: az RGBTable bináris formátum és az ACR3 alapgörbe. A DNG SDK
  publikus forrásából (commit `7039dd5`) származó tábla egy példánya a pluginba van
  csomagolva; a DNG SDK licencértesítése itt található:
  `spektrafilm.lrplugin/bridge/spektrafilm_lr_bridge/DNG_SDK_LICENSE.txt`.
- **[uv](https://github.com/astral-sh/uv)** (Astral): Python és venv kezelés.
- **[MLX](https://github.com/ml-explore/mlx)** (Apple, MIT): az opcionális Apple Silicon
  GPU-backend, amelyet a GPU-gyorsítás bekapcsolásakor használ.
- **[CuPy](https://cupy.dev/)** (MIT): az opcionális NVIDIA CUDA 12 array-backend, amelyet
  Windowson, NVIDIA GPU-val, a GPU-gyorsítás bekapcsolásakor használ.

A plugin licence **GPLv3** (lásd [LICENSE](LICENSE)), összhangban a spektrafilmmel.
Az Adobe, a Lightroom, a Kodak és a Fujifilm a jogtulajdonosaik védjegyei. A plugin
nem hivatalos, és nincs kapcsolatban velük.

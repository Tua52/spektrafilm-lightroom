# spektrafilm Lightroom Classichoz: Felhasználói útmutató

**Magyar** · [English](User_guide.md)

Ez az útmutató lépésről lépésre végigvezet a plugin használatán, technikai előismeretek
nélkül. A Plug-in Manager vezérlőit a [beállítások útmutatója](Settings_utmutato.md)
magyarázza el; a részletes, szakmai leírás az [Expert útmutatóban](Expert_utmutato.md) van.

<a id="mi-ez"></a>
## Mi ez?

A **spektrafilm** egy fizikai alapú filmszimulátor. Nem „filteren” keresztül ad
filmes hangulatot, hanem lemodellezi, mi történne a fénnyel egy valódi analóg
folyamatban:

1. a fény a **negatívra** esik (adott filmtípus, pl. Kodak Portra 400);
2. a negatívot előhívják (a színcsatornák egymásra is hatnak);
3. a negatívot egy virtuális **nagyítóval** fotópapírra másolják;
4. a papírképet beszkennelik.

Közben a filmekre jellemző **szemcse** és **halation** (a csúcsfények körüli piros
derengés) is keletkezik.

A plugin ezt hozza el Lightroom Classicba, kétféleképpen:

| | **Renderelés** | **Creative profile** |
|---|---|---|
| Mit kapsz? | Egy új, kész képet (16 bites TIFF; alapból az eredeti mellett) | Egy profilt a Develop modul *Profile Browser*-ében |
| Szemcse, halation | ✅ van | ❌ nincs |
| Élő előnézet | ❌ (renderelni kell) | ✅ azonnal látszik |
| Milyen fotón? | Bármilyenen | Csak RAW fotón |
| Sebesség | Másodpercek–percek képenként | Azonnali (a profil elkészítése ~15 s) |

Tipp: **profillal válassz filmet** (gyorsan végig lehet kattintgatni), aztán a
kedvenc képeidet **rendereld** a teljes hatásért.

<a id="setup"></a>
## 1. Első lépések: telepítés

1. **Plugin hozzáadása**
   - Másold a `spektrafilm.lrplugin` mappát egy állandó helyre (pl. `Dokumentumok\Lightroom Plugins`).
   - Lightroom: **File › Plug-in Manager… › Add**, és válaszd ki a mappát.
2. **Üdvözlő ablak**: az első menühasználatkor megjelenik egy rövid bemutató.
   - Itt választhatsz nyelvet (alapból angol).
   - A **Run setup now / Telepítés most** gombbal elindíthatod a telepítést.
3. **Python környezet telepítése**: **Library › Plug-in Extras › spektrafilm: Setup / check Python runtime**.
   - Egyszer kell, kb. 1 GB-ot tölt le, és néhány percig tart. Internet kell hozzá.
   - A végén „spektrafilm is ready” üzenet jelenik meg.
4. **Az első render lassabb**: kb. 1 percet vesz igénybe, mert a program előkészíti
   (lefordítja) a számoló részeit. Utána gyorsabb.

<a id="nyelv"></a>
## Nyelv és súgó

- A plugin **angol** és **magyar** nyelven használható; alapból angol.
- Nyelvet válthatsz:
  - az üdvözlő ablakban (azonnal vált);
  - bármelyik plugin-ablak tetején a **Language / Nyelv** menüben (a következő ablaknyitástól érvényes);
  - a **File › Plug-in Manager › spektrafilm** részben.
- A menüpontok nevei a Lightroom korlátai miatt mindig angolok maradnak.
- **Minden beállítás fölé húzva az egeret** rövid magyarázat jelenik meg.
- A **Help / Súgó** gomb ezt az útmutatót nyitja meg a böngészőben.
- A Plug-in Managerben a **?** gomb a beállítások útmutatóját nyitja meg. Minden HTML
  útmutatónak van navigációs füle a felhasználói, a beállítások és az Expert útmutatóhoz.

<a id="render"></a>
## 2. Renderelés: a teljes filmszimuláció

1. Jelölj ki egy vagy több fotót a Library vagy a Develop modulban.
2. **Library › Plug-in Extras › spektrafilm: Render film simulation…**
3. Az **Általános** (*General*) fülön válaszd ki a filmet, a papírt és a bemenetet:
   - **Film** (*Film stock*): válassz filmet. A `[dia]` / `[slide]` jelűek diafilmek.
   - **Nagyítópapír** (*Print paper*): hagyd *Auto*-n, ez a filmhez ajánlott papírt használja.
   - **Bemenet** (*Input*): hagyd *Lightroom render*-en, így a Lightroomban végzett
     szerkesztéseid (vágás, expozíció, retus) megmaradnak.
   A **Kimenet** (*Output*) fülön:
   - **Kimeneti méret** (*Output size*): próbához válaszd a **25 %**-ot, mert sokkal gyorsabb.
   - **Kimeneti színtér**, **Stack**, **Kimeneti mappa** (*Output folder*) és a
     **JPEG másolat** (*Also export a JPEG copy*) beállításai.
   - A jobb oldali **Eredeti** (*Original*) és **Eredmény** (*Result*) előnézet minden
     változtatás után kb. fél másodperccel magától frissül (az első tovább tart, amíg a
     motor elindul). Nagy, egymással szinkronban lévő paneleken látszanak; az előnézet
     még mindig kicsi a teljes méretű renderhez képest, ezért Teljes képen a szemcse
     finomabbnak látszik. A **Nagyítás** (*Zoom*) eszköztáron **Teljes kép**, **1:1**,
     **2×**, **3×**, **4×**, valamint **−/+** léptetés érhető el. A kész előnézet
     körülvágása nem renderel újra; **1:1** esetén a 480 px-es előnézet valódi
     képpontjai látszanak. A nyilak mozgatnak, a **Középre** (*Center*) visszaigazít, a
     **Navigáció szinkronizálása** (*Sync navigation*) pedig együtt tartja a két panelt
     (kikapcsolva csak az Eredmény mozog).
4. Nyomd meg a **Renderelés** (*Render*) gombot. A folyamat a bal felső sávban látszik, és az „X”-szel
   megszakítható.
5. Kész: az új kép `<eredeti név>_sf_<film>.tif` néven a kiválasztott kimeneti mappába
   (alapból az eredeti mellé) kerül, vele egy stackben, és ki is lesz jelölve.

### Kimeneti mappa, JPEG és az újrarenderelés

- **Kimeneti mappa** (*Output folder*): az eredeti mellé / almappa (alapértelmezés:
  `spektrafilm`) / saját mappa. A saját mappát a **Tallózás…** (*Browse...*) gombbal is
  kiválaszthatod.
- **JPEG másolat** (*Also export a JPEG copy*): a render után a Lightroom egy teljes
  méretű, sRGB JPEG másolatot exportál a TIFF mellé. A TIFF marad a master.
- **A kijelölt render cseréje** (*Replace the selected render*): újrarendereléskor alapból
  felülírja a kijelölt render TIFF-jét ugyanazzal a katalóguselemmel, így nem készülnek
  `-1`, `-2` másolatok. Kikapcsolva a régi megmarad, és új fájl készül. Csere csak akkor
  történik, ha a film és a kimeneti mappa nem változott.
- Minden render mellé kerül egy `<név>.sfrecipe.json` fájl is: ebben a beállítások, a
  forrás és a motor verziója vannak. Az újrarenderelés ebből is vissza tudja tölteni a
  kinézetet, ha a katalógus plugin-metaadatai elvesznének.
- A film és a papír neve kulcsszóként is bekerül a katalógusba a `spektrafilm` kulcsszó alá.

### Nagyobb kötegek

- Ha egynél több fotót renderelsz, a plugin indítás előtt becslést mutat a várható
  kimeneti méretről, időről és a szabad lemezterületről. Innen még meggondolhatod magad.
- Ha egy fotó hibára fut, a többi folytatódik. A futás végén a plugin felajánlja az
  elmaradt fotók újrapróbálását; az elkészült képek megmaradnak.
- A **spektrafilm: Render with last settings** menüpont a kijelölést az utolsó
  beállításokkal rendereli, felugró ablak nélkül.

### Ha nem tetszik az eredmény

- Jelöld ki a renderelt képet, és válaszd a **spektrafilm: Re-render with changed settings…**
  menüpontot. Az ablak az előző beállításokkal nyílik, és az eredetiből számol újra.
  Alapból a kijelölt render cserélődik (lásd *A kijelölt render cseréje* fent).
- Gyakori módosítások:

| Mit szeretnél? | Melyik fül, melyik beállítás |
|---|---|
| Világosabb vagy sötétebb kép | *Expozíció és nagyítás* › **Nagyítási expozíció** (*Print exposure*); kisebb érték = világosabb |
| Más színárnyalat (sárgább/kékebb, bíborabb/zöldebb) | *Expozíció és nagyítás* › **Nagyító Y / M szűrő** (*Print Y / M filter shift*) |
| Lágyabb vagy keményebb kontraszt | *Expozíció és nagyítás* › **Film gamma szorzó** (*Film gamma factor*), vagy válassz más papírt |
| Kevesebb vagy több szemcse | *Szemcse* › **Szemcse** (*Grain*) ki/be, **Kristályméret** (*Particle area*); nagyobb = durvább |
| Erősebb piros derengés a fények körül | *Halation és szórt fény* › **Halation erőssége** (*Halation amount*) |
| Kisfilmes vagy középformátumú hatás | *Expozíció és nagyítás* › **Filmformátum (mm)**; pl. 120 = finomabb szemcse |
| „Mist” szűrős, álomszerű kép | *Optika és kémia* › **Diffúziós szűrő (gép)** (*Camera diffusion filter*) |

- Minden csúszka mellett van egy **Alap** (*Reset*) gomb, amely visszaállítja az alapértéket.
  A **Minden alapra** (*Reset all*) gomb mindent visszaállít.

### Presetek

Ha egy beállítás tetszik, a fenti **Presetek** sorban írj be egy nevet, és nyomd meg a
**Mentés** (*Save*) gombot. Később a listából választva a **Betöltés** (*Load*) gombbal visszatöltheted.

Ha tetszik egy beállítás, nyomd meg a **Mentés…** (**Save...**) gombot, és írd be a nevét
a megnyíló sorba. Később válaszd ki a **Preset** listából, majd nyomd meg a **Betöltés…**
(*Load...*) gombot. A **Presetek keresése...** (*Search presets...*) mező gépelés közben
szűri a listát; a **Törlés…** (*Delete...*) törli a kiválasztott presetet, a **Minden
alapra** (*Reset All*) pedig visszaállítja az alapértékeket.

Az **Importálás…** (*Import...*) és **Exportálás…** (*Export...*) gombokkal egy presetet
megosztható `.json` fájlba menthetsz, illetve ilyen fájlból tölthetsz be. A fájl csak a
kinézetet tartalmazza (film, papír, paraméterek); a kimeneti mappa és a JPEG-beállítás nem
kerül bele. Ha már van azonos nevű preset, az importált `(2)`, `(3)` … utótagot kap.

<a id="profile"></a>
## 3. Creative profile: élő előnézet a Develop modulban

1. **Library › Plug-in Extras › spektrafilm: Build creative profile (live preview)…**
2. Válassz filmet és papírt, vagy pipáld be a **Profil készítése minden filmhez**
   (*Build one profile for every film stock*) opciót. Ez az összes filmből készít profilt, kb. 5 perc alatt.
   - Az ablak megnyitása előtt jelölj ki egy fotót: a jobb oldali **előnézet** a profil
     színét és tónusát mutatja rajta (szemcse és halation nélkül, ahogy a valódi profil).
3. Nyomd meg a **Profil készítése** (*Build profile*) gombot.
4. **Indítsd újra a Lightroomot.**
5. Nyiss meg egy **RAW** fotót a Develop modulban › **Profile Browser** (a profil
   neve melletti négy kis négyzet ikon) › **spektrafilm** csoport.
6. Kattints egy profilra. Az **Amount** csúszkával gyengítheted vagy erősítheted a hatását.

Tudnivalók:

- A profil **csak RAW** (és DNG) fotón jelenik meg; JPEG-en nem.
- A profilban **nincs szemcse és halation**, ezekhez renderelni kell.
- Ha meglévő nevű profilt készítesz, az felülíródik.

<a id="verzio"></a>
## 4. spektrafilm verzió és frissítés

- Alapból a plugin egy **tesztelt** spektrafilm verziót használ. Ez magától nem
  változik, ezért nem is romlik el.
- A **spektrafilm verzió** szakasz mutatja a telepített verziót és azt a mappát, ahonnan
  a spektrafilm ténylegesen betöltődik. A **Megjelenítés a Finderben** (Windowson
  **Megjelenítés az Intézőben**) gomb megnyitja ezt a mappát.
- Ha a spektrafilm legújabb, saját magad által letöltött változatát szeretnéd
  használni:
  1. **File › Plug-in Manager › spektrafilm › „spektrafilm mappa tallózása...”** (*Browse spektrafilm folder...*);
  2. válaszd ki azt a mappát, amelyben a `pyproject.toml` fájl van;
  3. a kérdésre válaszolj **Újratelepítés most** (*Reinstall now*) gombbal.
- Ha a mappát később frissíted (pl. `git pull`), az új verzió **azonnal** működik.
- Ha valami elromlik, nyomd meg a **„Tesztelt verzió használata”** (*Use tested version*) gombot, vagy frissítsd a plugint.

<a id="hibak"></a>
## 5. Ha valami nem működik

| Mit látsz? | Mit tegyél? |
|---|---|
| „spektrafilm is not set up yet” | Futtasd a *Setup / check Python runtime* menüpontot. |
| A telepítés hibával leáll | Ellenőrizd az internetkapcsolatot. A Plug-in Managerben az **Open logs** gomb megmutatja a naplókat. |
| Nem látom a profilt | Indítsd újra a Lightroomot, és **RAW** fotón keresd. |
| Nagyon lassú | Használd a 25 % vagy 50 % méretet. A teljes felbontás percekig is tarthat. |
| Túl világos vagy túl sötét | Állítsd a *Nagyítási expozíció* értéket, vagy kapcsold az *Automatikus expozíció*-t **Be** állásba. |
| Nem került be a kép a katalógusba | Az eredeti fotó mappájának írhatónak kell lennie. |
| Csak néhány kép készült el | A futás végén válaszd az **Újrapróbálás** (*Retry*) gombot; az elkészült képek megmaradnak. |
| Nem tudom, mit küldjek hibabejelentéshez | **Library › Plug-in Extras › spektrafilm: Create support bundle…**: naplók és diagnosztika zipben, fotó nélkül. |
| Nem találom az új rendert | Nézd meg a **Kimeneti mappa** beállítást; a fájl neve `<eredeti>_sf_<film>.tif`, mellette `.sfrecipe.json`. |

<a id="gyik"></a>
## Gyakori kérdések

- **Módosítja az eredeti képemet?** Nem. Mindig új TIFF készül.
- **Mekkora a TIFF?** Nagy: egy 24 MP-es kép kb. 140 MB. Ha végleges, exportáld JPEG-be a szokásos módon.
- **Szerkeszthetem tovább?** Igen, a TIFF ugyanúgy szerkeszthető a Develop modulban.
- **Melyik filmmel kezdjek?** Portrénál Kodak Portra 400, élénk tájképnél Kodak Ektar 100
  vagy Fuji Velvia 100, filmes hangulathoz Kodak Vision3 500T.

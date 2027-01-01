# spektrafilm Lightroom Classichoz: Beállítások útmutatója

**Magyar** · [English](Settings_guide.md)

Ez az útmutató a **File › Plug-in Manager › spektrafilm** ablak minden vezérlőjét
elmagyarázza. A bővítmény vezérlői hat összecsukható szakaszra oszlanak: a tömör
**spektrafilm** fejléc, a **Profilcsomagok**, a **Spektrafilm-motor**, a
**GPU-gyorsítás**, a **Speciális beállítások** és a **Plugin információi**. Az ezután következő szakaszok a
Lightroom saját területei. A mindennapi használathoz lásd a
[felhasználói útmutatót](Felhasznaloi_utmutato.md), a belső működéshez és a
parancssoros munkafolyamatokhoz az [Expert útmutatót](Expert_utmutato.md).

Tartalom:

1. [Egy pillantás alatt](#1-egy-pillantás-alatt)
2. [Fejléc és profilcsomagok](#2-fejléc-és-profilcsomagok)
3. [Spektrafilm-motor](#3-spektrafilm-motor)
4. [Speciális beállítások és plugin információk](#4-speciális-beállítások-és-plugin-információk)
5. [Status: a Lightroom bővítményadatai](#5-status-a-lightroom-bővítményadatai)
6. [Plug-in Author Tools](#6-plug-in-author-tools)
7. [Melyik mappa melyik?](#7-melyik-mappa-melyik)
8. [Ajánlott beállítás és helyreállítás](#8-ajánlott-beállítás-és-helyreállítás)

---

## 1. Egy pillantás alatt

| Mit szeretnél? | Mit használj? |
|---|---|
| A film-motor telepítése vagy javítása, illetve a telepített forrás módosítása | **Film-motor beállítása** / **Film-motor javítása** a Plug-in Managerben, vagy **Motor beállítása / javítása…** a menüben |
| Lépésenkénti útmutató olvasása | **Súgó** (*Help*) |
| Ennek az ablaknak a vezérlőinek megértése | **?** (ez az útmutató) |
| Helyi spektrafilm-tároló használata | **spektrafilm mappa tallózása...**, majd újratelepítés |
| Visszatérés a stabil, tesztelt motorhoz | **Tesztelt verzió használata**, majd újratelepítés |
| Meglévő Python/Conda környezet használata | **Python program** a Speciális beállítások alatt |
| Telepítési vagy renderelési hiba okának megtekintése | **Naplók megnyitása** |
| A telepített motor csomagjának megkeresése | **Megjelenítés a Finderben** (Windows: **Megjelenítés az Intézőben**) |
| Lightroom-bővítmény diagnosztikai üzeneteinek mentése | **Save Diagnostic Log to File...** |
| A csomagolt fekete-fehér filmek be- vagy kikapcsolása | **Fekete-fehér filmek – FLX Film Lab** a Profilcsomagok alatt (alapból bekapcsolva) |
| Az üdvözlőablak automatikus megjelenítésének beállítása | **Üdvözlő ablak › Automatikus megjelenítés** a Plugin információi alatt (Be, Mindig be, Ki) |
| A GPU-gyorsítás be- vagy kikapcsolása Apple Siliconon vagy Windows NVIDIA GPU-val | **GPU használata, ha elérhető (Apple MLX / NVIDIA CUDA)** a GPU-gyorsítás alatt (alapból bekapcsolva) |

A **?** gomb a leggyorsabb út vissza erre az oldalra. A **Súgó** a felhasználói
útmutatót nyitja meg; a HTML-útmutatók navigációs sávja a beállítások és az Expert
útmutató felé is továbblépést kínál.

---

## 2. Fejléc és profilcsomagok

A tömör fejléc csoportosítja a nyelvválasztót, a **Súgó** gombot, a beállítások
útmutatójának **?** gombját, valamint a termék- és verziósort. Az elsődleges
renderelési vezérlők a bővítmény saját ablakain maradnak; az alábbi szakaszok az itt
található beállításokat ismertetik.

### Language / Nyelv

A bővítmény párbeszédablakainak, üzeneteinek és a csomagolt útmutatóknak a nyelvét
állítja: **English** (alapértelmezett) vagy **Magyar**. A Lightroomot magát nem
fordítja le. A módosított nyelv a következő megnyitott párbeszédablakban lép
érvénybe.

A világos megjelenés a böngésző színválasztási beállítását követi; az útmutatók a
bővítményhez csomagolt, offline HTML-fájlok, amelyekhez nincs szükség hálózatra.

### Súgó (Help)

A **felhasználói útmutatót** nyitja meg az alapértelmezett böngészőben. A renderelő-
és profilkészítő ablakokban a Súgó az adott ablakhoz tartozó fejezetet nyitja meg.

### ? (kérdőjel)

Ezt a **beállítások útmutatóját** nyitja meg. A Plug-in Manager bővítményhez tartozó
részében, a Súgó mellett található, így nem kell elhagynod a Lightroomot egy
beállítás kikereséséhez.

### Profilcsomagok

A **Fekete-fehér filmek – FLX Film Lab** engedélyezi a bővítménybe csomagolt 18
fekete-fehér filmprofilt és a hozzájuk tartozó három ezüst nyomóanyag-profilt. Alapból
be van kapcsolva; kikapcsolva a lista marad a beépített 20 film és 8 nyomóanyag. A
film- és papírlistában `[B&W]` jelölést kapnak. A változás a következő megnyitott
renderelő, mintakártya- vagy creative-profile párbeszédben érvényesül. Nem telepít
semmit és nem építi újra a Python-környezetet; a Lightroom saját profilböngészőjét sem
módosítja.

A papír a film `target_print` mezőjét követi: a 17 still film az Ilford Multigrade RC
Deluxe papírt kapja, a Kodak Double-X 5222 a Kodak 2302 nyomófilmet, az Ilford
Multigrade FB Classic pedig a still filmekhez kézzel választható. A profilok Felix
Jablonka (FLX Film Lab) munkái, módosítatlanul, CC BY-SA 4.0 licenccel vannak
csomagolva; a forrás és a licenc részletei a bővítmény
`profile-packs/flx-bw/NOTICE.md` fájljában vannak. A FLX saját motorjának további
B&W-funkciói (például a Multigrade-fokozatok kezelése és a gyártói szemcseadatok) nem
részei a profiloknak.

---

## 3. Spektrafilm-motor

### Motor beállítása / javítása

Felépíti, javítja vagy frissíti a bővítmény kezelt film-motor futtatókörnyezetét. Ez
valódi telepítési lépés, nem csak állapotellenőrzés. A Plug-in Managerben a gomb
**Film-motor beállítása** feliratú, amíg nincs használható kezelt futtatókörnyezet,
utána **Film-motor javítása**. Mindkettő ugyanezt a teljes telepítést futtatja. A
Plug-in Extras menüben továbbra is a **Motor beállítása / javítása…** összevont
megnevezés szerepel. A következőket teszi:

1. megkeresi az `uv`-t, és szükség esetén telepíti;
2. telepít egy megfelelő Python-kiadást;
3. törli és újralétrehozza a kezelt `venv`-et;
4. telepíti a pluginba csomagolt spektrafilm engine wheelt és a híd lockolt core függőségeit
   (a helyi vagy egyéni forrás a saját függőségeivel települ); beállított offline bundle
   esetén a Python, az uv és a kerekek onnan érkeznek, hálózat nélkül;
5. törli az egyéni **Python program** felülírást;
6. bemelegítést és teljes öntesztet futtat.

Ez több percig tarthat, internetkapcsolatot igényel, és az első futáskor letölti a
hiányzó futtatókörnyezeti elemeket (kb. 200 MB). Az önteszt hibája külön jelenik meg a
telepítés hibájától.

Futás közben a Spektrafilm-motor szakasz az aktuális lépést és egy haladássávot mutat,
a Lightroom saját folyamatjelzője pedig a főablakban jelenik meg. A gomb a futás
végéig inaktív; az eredményt egy üzenet jelzi.

> Ha saját Python-környezetet tartasz fenn, ne a **Film-motor beállítása** vagy
> **Film-motor javítása** műveletet futtasd rajta. Ez visszavált a bővítmény kezelt
> környezetére.

### Használatban: spektrafilm ...

A telepített Python-környezet által ténylegesen betöltött verzió, ahogyan a bridge
`doctor` parancsa jelenti. Az ablak megnyitása alatt rövid ideig
*A telepített spektrafilm verzió ellenőrzése...* olvasható. Az alatta lévő sor a
csomag mappáját mutatja, ha elérhető.

A **Megjelenítés a Finderben** / **Megjelenítés az Intézőben** gomb ezt a
csomagmappát mutatja meg. Arra ad választ, hogy „honnan fut ez a kód?”, nem arra,
hogy „hová van telepítve a bővítmény?”.

### Forrás a következő telepítéshez

Az a forrás, amelyet a Telepítés legközelebb telepíteni fog. Az újratelepítésig
független a ténylegesen betöltött verziótól:

- **tesztelt verzió (commit ..., a pluginba csomagolva)** — az alapértelmezett, beépített
  stabil motor. Magától nem változik.
- **a saját mappád** — egy szerkeszthető helyi tároló, amelyet a Tallózás gombbal
  választottál.
- **egyedi forrás** — bármely más, pip-kompatibilis forrás a Speciális beállításokból.

### spektrafilm mappa tallózása... (Browse spektrafilm folder...)

Mappaválasztót nyit egy helyi spektrafilm-tároló gyökeréhez. A mappában kell lennie
`pyproject.toml` fájlnak, valamint `src/spektrafilm/__init__.py` vagy
`spektrafilm/__init__.py` fájlnak. A bővítmény ezt az elfogadás előtt ellenőrzi.

Egy érvényes mappa kiválasztása szerkeszthető telepítésként menti, és megkérdezi,
hogy újratelepítsd-e most. Ha a **Later** (*Később*) lehetőséget választod, a
kiválasztott forrás megváltozik, de a telepített környezet nem — futtasd a Telepítést,
amikor készen állsz.

Helyi klón telepítése után a mappában végzett szokásos kódmódosítások külön telepítés
nélkül is érvénybe lépnek. Egy `git pull` tehát elég, ha csak a kód változott. Ha a
`pyproject.toml` vagy a függőségek halmaza változott, futtasd újra a Telepítést.

### Tesztelt verzió használata (Use tested version)

Visszaállítja a pluginba csomagolt motor-wheelt. Ez a biztonságos visszaállási lehetőség, ha
egy helyi vagy egyéni verzió elront valamit. A Tallózáshoz hasonlóan menti a
kiválasztást, és felajánlja az **Újratelepítés most** lehetőséget; a környezet csak
azután változik meg ténylegesen.

### GPU-gyorsítás

Az **GPU használata, ha elérhető (Apple MLX / NVIDIA CUDA)** (alapértelmezésben be)
hatására az előnézetek, renderelések, mintalapok és profilépítések a GPU-n futnak: Apple
Siliconon MLX-szel, Windows x86_64 alatt NVIDIA GPU-val CuPy/CUDA 12-vel. A Setup a
megfelelő kiegészítést (MLX vagy `cupy-cuda12x`) a saját, hashelt lockjából telepíti;
használható GPU nélkül a CPU-út marad. A négyzet alatti állapotsor jelzi az elérhető
backendet (MLX vagy CUDA). Ha azt írja, hogy a GPU-backend nincs telepítve, futtasd a
**Film-motor javítása** parancsot.

A GPU-renderelés float32-et használ: a szemcse és a glare más véletlen mintázatot ad, és a
nagyon erős fények kissé eltérhetnek a float64-es CPU-referenciától. A CUDA/CuPy út a
forkban kísérleti, kevésbé validált, mint az MLX. Pontos CPU-renderhez
kapcsold ki a négyzetet. Egyetlen renderelés CPU-ra kényszerítéséhez írd az Advanced mezőbe:
`settings.compute_backend = cpu`. A négyzet átállítása a következő bridge-híváson már
érvényes, és nem igényel újratelepítést.

---

## 4. Speciális beállítások és plugin információk

Ezek a mezők haladó szintű felülírások. A normál, kezelt környezethez hagyd őket
üresen.

### Python program (Python executable)

Egyéni Python-értelmező a spektrafilm bridge futtatásához, például egy Conda-környezetből.
Ha meg van adva, a bővítmény ezt használja a kezelt `venv` helyett. Az üres érték a
kezelt környezetet jelenti.

Az értelmezőben már telepítve kell lennie a spektrafilmmek és a függőségeinek; a
bővítmény nem tölt fel tetszőleges környezetet. Egy tipikus kézi beállítás:

```powershell
conda create -n sflr python=3.13
conda activate sflr
pip install -e C:\git\spektrafilm
```

Utána írd be a környezet `python.exe` útvonalát a **Python program** mezőbe. Ehhez a
felhasználási módhoz ne futtasd utána a Telepítést, mert a Telepítés törli a
felülírást és újraépíti a kezelt környezetet. A kezelt környezethez való visszatéréshez
ürítsd ki a mezőt, és futtasd a Telepítést.

### uv program (uv executable)

Az az `uv` futtatható fájl, amelyet a Telepítés használ a Python letöltéséhez, a
virtuális környezet létrehozásához és a csomagok telepítéséhez. Normál rendereléshez
nem használja a bővítmény. Az üres érték automatikus keresést jelent; ha nem talál
`uv`-t, a Telepítés a futtatókörnyezeti mappájába telepíti.

A mezőben látható konkrét útvonal normális: a Telepítés feljegyzi az általa talált vagy
telepített `uv`-t. Ha cseréled vagy áthelyezed az `uv`-t, frissítsd ezt az útvonalat,
vagy ürítsd ki, és futtasd újra a Telepítést.

### spektrafilm forrás (spektrafilm source)

A Python-csomagtelepítőnek átadott telepítési forrás. Lehetséges formák:

| Érték | Jelentés |
|---|---|
| üres | beépített motor-wheel; a stabil alapértelmezés |
| `-e C:/git/spektrafilm` | szerkeszthető helyi tároló; a kódváltozások telepítés után érvényesek |
| pip-kompatibilis követelmény, például egy Git-tag | haladó, reprodukálható egyedi build |

Helyi tárolóhoz a **spektrafilm mappa tallózása...** biztonságosabb, mert ellenőrzi a
mappát, és előállítja a szükséges `-e ` előtagot. A mező közvetlen szerkesztése nem
telepít újra semmit magától; zárd be a kezelőt, és utána futtasd a Telepítést.

### Offline bundle mappája

A `tools/build_offline_bundle.py` által készített (vagy a CI artifactok közül letöltött)
bundle mappája. A bundle tartalmaz `manifest.json`, `wheels/`, `python/` és `uv/`
tartalmat. Ha ez a mező ki van töltve, a Setup hálózat nélkül telepíti a motort, a Python
függőségeket és az opcionális GPU kiegészítést, a bundle Pythonját és uv-jét használva.
A bundle-nek a betöltött engine commitjához kell illeszkednie; az elavult bundle-t a
Setup hibaüzenettel elutasítja.

Hagyd üresen az automatikus felismeréshez: `<plugin>/offline/<platform>/` (például
`spektrafilm.lrplugin/offline/macos-arm64/` vagy `.../offline/windows-x64/`). A Python
egy példánya a plugin futtatókörnyezeti mappájába kerül, így a bundle későbbi törlése nem
töri el a kezelt környezetet.

### Plugin információi

Ez a szakasz a másodlagos adatokat és segédműveleteket gyűjti össze. Az eredetmegjelölés
az upstream projektet, annak szerzőjét és licencét nevezi meg; az alatta látható verzió
a plug-in verziója, nem a telepített spektrafilm-motoré.

**Plugin mappája** a betöltött `.lrplugin` csomagot mutatja. A **Megjelenítés a
Finderben** gomb (Windows: **Megjelenítés az Intézőben**) a Lua-kódot és a csomagolt
útmutatókat jeleníti meg. Ez különálló a Spektrafilm-motor szakaszban látható
engine-csomagtól.

### Környezet mappája (Runtime folder)

Csak olvasható útvonal a bővítmény saját futtatókörnyezeti mappájához. Tartalma:

- `venv` — a kezelt Python virtuális környezet;
- `uv` — a csomagkezelő, amelyet a Telepítés használ;
- `logs` — telepítési és renderelési naplók.

Ez nem a bővítmény kódjának mappája és nem a fotóid mappája. A pontos hely
(a Lightroom telepítésétől függően eltérhet) az ablakban látható. A sor melletti
**Megjelenítés a Finderben** gomb a Finderben nyitja meg a mappát (Windows: Intéző).

### Üdvözlő ablak

Az **Automatikus megjelenítés** menü az **Üdvözlő ablak** alatt szabályozza, mikor
nyíljon meg az üdvözlőablak:

- **Be** (alapértelmezés) — egyszer az első használatkor, és újra egy nagyobb
  pluginfrissítés után;
- **Mindig be** — minden spektrafilm-munkafolyamat elején;
- **Ki** — csak akkor, ha a lenti gombbal megnyitod.

A választást a plugin menti. Magában az üdvözlőablakban rövid bemutató, gyors kezdés,
nyelvválasztó, a kimeneti **Renderprofil** beállítás (**Kiegyensúlyozott** az
alapértelmezés) és egy **Motor beállítása / javítása** gomb van. Nincs benne „ne jelenjen
meg többé” pipa: az automatikus megjelenítésről kizárólag ez a menü dönt.

### Üdvözlő ablak megjelenítése (Show welcome window)

Most megnyitja az üdvözlőablakot. Ez nem változtat az **Automatikus megjelenítés**
beállításán. Ugyanez az ablak a filmmotor telepítését is elindítja, ezért az első futás
után is hasznos.

### Naplók megnyitása (Open logs)

Megnyitja a `logs` almappát. Ide kerülnek a telepítési, Python-indítási, renderelési
és profilkészítési üzenetek. Hiba esetén először a legfrissebb idevágó naplót
nézd meg.

---

## 5. Status: a Lightroom bővítményadatai

Ez a szakasz a Lightroomtól származik, nem a spektrafilmtől.

| Vezérlő | Célja |
|---|---|
| **Path** | A telepített `.lrplugin` csomag, amelyet a Lightroom betöltött. Segít ellenőrizni, melyik példány aktív, ha több is létezik. |
| **Show in Finder** | A bővítménycsomagot mutatja meg a Finderben. A Lua-bővítménykódot nyitja meg, nem a Python-környezetet és nem a motor csomagját. |
| **Web Site** | Az upstream spektrafilm projektet nyitja meg a GitHubon. Nem a helyi útmutató; azokhoz a Súgó vagy a ? gomb vezet. |
| **Version** | A Lightroom-bővítmény verziója. A Lightroom az `Info.lua` négytagú `VERSION` mezőjét mutatja (major.minor.revision.build); a dialógusok tetején a háromtagú kiadási verzió (`major.minor.revision`) látható. Nem függ össze a 3. szakasz spektrafilm-motor verziójával. |
| **Status** | Megmutatja, hogy a bővítmény engedélyezett és betöltött-e. |
| **Enable / Disable** | Engedélyezi vagy kiüríti a bővítményt. Ha engedélyezett, az Enable nem használható, a Disable aktív. A letiltás nem eltávolítás: nem törli a bővítményt, a beállításait vagy a Python-környezetét. |

---

## 6. Plug-in Author Tools

Ezek a Lightroom fejlesztői eszközei, nem a spektrafilm beállításai.

| Vezérlő | Célja |
|---|---|
| **Reload Plug-in** | Kiüríti és újratölti a bővítmény Lua-kódját a lemezről. A Lua-fájlok szerkesztése után használd; nem építi újra és nem tölti újra a Python-környezetet. |
| **Reload plug-in on each export** | Bővítménykészítőknek szóló kényelmi lehetőség, amely minden exportáláskor újratölti a bővítményt. Normál használatban hagyd kipipálatlanul. |
| **Save Diagnostic Log to File...** | A Lightroom saját, SDK-szintű diagnosztikai üzeneteit írja fájlba hibakereséshez vagy hibajelentéshez. Nem exportálja a **Naplók megnyitása** alatti Python-naplókat. |
| **No diagnostic messages** | Jelenleg nincsenek exportálható Lightroom-SDK diagnosztikai üzenetek. Ez nem jelenti azt, hogy a telepítés vagy a renderelés nem írt naplókat. |

---

## 7. Melyik mappa melyik?

A nevek hasonlónak tűnhetnek, de különböző dolgokat jelentenek:

| A megjelenített hely | Mi van benne? | Hogyan nyitható meg? |
|---|---|---|
| **Plugin mappája** / **Path** | A Lightroom-bővítmény: Lua-kód, HTML-útmutatók és a Python bridge script | **Megjelenítés a Finderben** a Plugin mappája mellett a Plugin információi szakaszban, vagy Status › Show in Finder / Show in Explorer |
| **Környezet mappája** | A kezelt `venv`, az `uv` és a `logs` | **Megjelenítés a Finderben** a Környezet mappája mellett a Plugin információi szakaszban |
| **A spektrafilm innen töltődik be** | A telepített motor csomagja, amelyet a Python importál | A sor melletti Megjelenítés a Finderben / Intézőben gomb |
| **Kiválasztott forrás** | A tároló vagy archívum, amelyet a Telepítés a következő újratelepítéskor telepít | Tallózás, vagy a forrássorban látható útvonal megtekintése |

A bővítmény és a motor külön frissül. A Lua-bővítmény frissítése nem változtatja meg a
rögzített motort, hacsak nem futtatod a Telepítést más forrással.

---

## 8. Ajánlott beállítás és helyreállítás

### A normál, kezelt telepítés használata

Hagyd üresen az összes Speciális beállítást, maradjon kiválasztva a tesztelt verzió,
és egyszer futtasd a **Motor beállítása / javítása** műveletet. Munkafolyamat-kérdésekhez
használd a **Súgót**, az ablakkal kapcsolatos kérdésekhez a **?** gombot.

### Munka a saját spektrafilm-tárolóddal

1. **spektrafilm mappa tallózása...**, majd válaszd ki a tároló gyökerét.
2. Válaszd az **Újratelepítés most** lehetőséget.
3. Hagyd üresen a **Python program** mezőt, hogy a kezelt `venv` szerkeszthető
   telepítést kapjon.
4. Csak a kód módosítása után indítsd újra a műveletet vagy a Lightroomot, ha kell;
   függőségváltozás után futtasd újra a Telepítést.

### Meglévő Python-környezet használata

Telepítsd a spektrafilmet abba a környezetbe, add meg az értelmezőjét a **Python
program** mezőben, és utána ne futtasd a Telepítést. A visszaváltáshoz ürítsd ki a
mezőt és futtasd a Telepítést, vagy válaszd a **Tesztelt verzió használata** lehetőséget
és telepíts újra.

### A telepítés vagy a renderelés sikertelen

1. Nyisd meg a **Naplók megnyitása** mappát, és nézd meg a legfrissebb telepítési,
   bridge- vagy renderelési naplót.
2. Javítsd a hálózati, útvonal- vagy forrásproblémát.
3. Futtasd újra a **Motor beállítása / javítása** műveletet.
4. Ha egy egyéni forrás rontott el valamit, használd a **Tesztelt verzió használata**
   lehetőséget, majd telepíts újra.
5. A **Save Diagnostic Log to File...** csak a Lightroom-szintű SDK-üzenetekhez való.
   Ha a gomb nem használható, a Lightroomnak nincsenek ilyen menthető üzenetei.

### A használatban lévő verzió nem egyezik a kiválasztott forrással

A forrás kiválasztása a következő telepítést írja le, nem feltétlenül a jelenlegit.
Módosítás után telepíts újra. Ha a betöltött csomag még mindig régi, ellenőrizd a
**A spektrafilm innen töltődik be** útvonalat és a telepítési naplót; egy szerkeszthető
helyi telepítés szándékosan helyi útvonalat mutathat az archívum útvonala helyett.

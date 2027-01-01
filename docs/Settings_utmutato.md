# spektrafilm Lightroom Classichoz: Beállítások útmutatója

**Magyar** · [English](Settings_guide.md)

Ez az útmutató a **File › Plug-in Manager › spektrafilm** ablak minden vezérlőjét
elmagyarázza. Az első szakaszok a bővítmény részei, az utolsó kettő a Lightroom saját
területe. A mindennapi használathoz lásd a [felhasználói útmutatót](Felhasznaloi_utmutato.md),
a belső működéshez és a parancssoros munkafolyamatokhoz az
[Expert útmutatót](Expert_utmutato.md).

Tartalom:

1. [Egy pillantás alatt](#1-egy-pillantás-alatt)
2. [Futtatókörnyezet vezérlői](#2-futtatókörnyezet-vezérlői)
3. [A spektrafilm verziója és forrása](#3-a-spektrafilm-verziója-és-forrása)
4. [Szakértői beállítások](#4-szakértői-beállítások)
5. [Status: a Lightroom bővítményadatai](#5-status-a-lightroom-bővítményadatai)
6. [Plug-in Author Tools](#6-plug-in-author-tools)
7. [Melyik mappa melyik?](#7-melyik-mappa-melyik)
8. [Ajánlott beállítás és helyreállítás](#8-ajánlott-beállítás-és-helyreállítás)

---

## 1. Egy pillantás alatt

| Mit szeretnél? | Mit használj? |
|---|---|
| Python telepítése vagy javítása, illetve a telepített forrás módosítása | **Telepítés / ellenőrzés** (*Setup / check runtime*) |
| Lépésenkénti útmutató olvasása | **Súgó** (*Help*) |
| Ennek az ablaknak a vezérlőinek megértése | **?** (ez az útmutató) |
| Helyi spektrafilm-tároló használata | **spektrafilm mappa tallózása...**, majd újratelepítés |
| Visszatérés a stabil, tesztelt motorhoz | **Tesztelt verzió használata**, majd újratelepítés |
| Meglévő Python/Conda környezet használata | **Python program** a Szakértői beállítások alatt |
| Telepítési vagy renderelési hiba okának megtekintése | **Naplók megnyitása** |
| A telepített motor csomagjának megkeresése | **Megjelenítés a Finderben** (Windows: **Megjelenítés az Intézőben**) |
| Lightroom-bővítmény diagnosztikai üzeneteinek mentése | **Save Diagnostic Log to File...** |

A **?** gomb a leggyorsabb út vissza erre az oldalra. A **Súgó** a felhasználói
útmutatót nyitja meg; a HTML-útmutatók navigációs sávja a beállítások és az Expert
útmutató felé is továbblépést kínál.

---

## 2. Futtatókörnyezet vezérlői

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

### Környezet mappája (Runtime folder)

Csak olvasható útvonal a bővítmény saját futtatókörnyezeti mappájához. Tartalma:

- `venv` — a kezelt Python virtuális környezet;
- `uv` — a csomagkezelő, amelyet a Telepítés használ;
- `logs` — telepítési és renderelési naplók.

Ez nem a bővítmény kódjának mappája és nem a fotóid mappája. A pontos hely
(a Lightroom telepítésétől függően eltérhet) az ablakban látható.

### Üdvözlő ablak megjelenítése (Show welcome window)

Újra megnyitja az első indítási üdvözlőablakot: bemutatót, nyelvválasztót, első
lépéseket és a Súgó hivatkozását tartalmazza. Az üdvözlőablak tájékoztató jellegű;
a telepítés elindítása továbbra is külön döntés marad.

### Telepítés / ellenőrzés (Setup / check runtime)

Felépíti vagy újraépíti a bővítmény kezelt futtatókörnyezetét. Az „ellenőrzés”
ellenére ez valódi telepítési lépés, nem csak olvasási művelet. A következőket teszi:

1. megkeresi az `uv`-t, és szükség esetén telepíti;
2. telepít egy megfelelő Python-kiadást;
3. törli és újralétrehozza a kezelt `venv`-et;
4. telepíti a kiválasztott spektrafilm-forrást és annak függőségeit;
5. törli az egyéni **Python program** felülírást;
6. bemelegítést és teljes öntesztet futtat.

Ez több percig tarthat, internetkapcsolatot igényel, és az első futáskor nagy mennyiségű
adatot tölthet le. Az önteszt hibája külön jelenik meg a telepítés hibájától.

> Ha saját Python-környezetet tartasz fenn, ne a Telepítést használd az
> „ellenőrzésére”. A Telepítés visszavált a bővítmény kezelt környezetére.

### Környezet mappa megnyitása (Open runtime folder)

Megnyitja a futtatókörnyezeti mappát a Finderben (Windows: Intéző). Hasznos a
`venv`, az `uv` vagy a gyorsítótár tartalmának megtekintéséhez.

### Naplók megnyitása (Open logs)

Megnyitja a `logs` almappát. Ide kerülnek a telepítési, Python-indítási, renderelési
és profilkészítési üzenetek. Hiba esetén először a legfrissebb idevágó naplót
nézd meg.

---

## 3. A spektrafilm verziója és forrása

### Használatban: spektrafilm ...

A telepített Python-környezet által ténylegesen betöltött verzió, ahogyan a bridge
`doctor` parancsa jelenti. Az ablak megnyitása alatt rövid ideig
*A telepített spektrafilm verzió ellenőrzése...* olvasható. Az alatta lévő sor a
csomag mappáját mutatja, ha elérhető.

A **Megjelenítés a Finderben** / **Megjelenítés az Intézőben** gomb ezt a
csomagmappát mutatja meg. Arra ad választ, hogy „honnan fut ez a kód?”, nem arra,
hogy „hová van telepítve a bővítmény?”.

### Kiválasztott forrás: ...

Az a forrás, amelyet a Telepítés legközelebb telepíteni fog. Az újratelepítésig
független a ténylegesen betöltött verziótól:

- **tesztelt verzió (commit ..., GitHubról letöltve)** — az alapértelmezett, rögzített
  stabil motor. Magától nem változik.
- **a saját mappád** — egy szerkeszthető helyi tároló, amelyet a Tallózás gombbal
  választottál.
- **egyedi forrás** — bármely más, pip-kompatibilis forrás a Szakértői beállításokból.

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

Visszaállítja a rögzített GitHub-forrást. Ez a biztonságos visszaállási lehetőség, ha
egy helyi vagy egyéni verzió elront valamit. A Tallózáshoz hasonlóan menti a
kiválasztást, és felajánlja az **Újratelepítés most** lehetőséget; a környezet csak
azután változik meg ténylegesen.

---

## 4. Szakértői beállítások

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
| üres | rögzített GitHub-archívum; a stabil alapértelmezés |
| `-e C:/git/spektrafilm` | szerkeszthető helyi tároló; a kódváltozások telepítés után érvényesek |
| pip-kompatibilis követelmény, például egy Git-tag | haladó, reprodukálható egyedi build |

Helyi tárolóhoz a **spektrafilm mappa tallózása...** biztonságosabb, mert ellenőrzi a
mappát, és előállítja a szükséges `-e ` előtagot. A mező közvetlen szerkesztése nem
telepít újra semmit magától; zárd be a kezelőt, és utána futtasd a Telepítést.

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
| Bővítmény **Path** | A Lightroom-bővítmény: Lua-kód, HTML-útmutatók és a Python bridge script | Status › Show in Finder / Show in Explorer |
| **Környezet mappája** | A kezelt `venv`, az `uv` és a `logs` | Környezet mappa megnyitása |
| **A spektrafilm innen töltődik be** | A telepített motor csomagja, amelyet a Python importál | A sor melletti Megjelenítés a Finderben / Intézőben gomb |
| **Kiválasztott forrás** | A tároló vagy archívum, amelyet a Telepítés a következő újratelepítéskor telepít | Tallózás, vagy a forrássorban látható útvonal megtekintése |

A bővítmény és a motor külön frissül. A Lua-bővítmény frissítése nem változtatja meg a
rögzített motort, hacsak nem futtatod a Telepítést más forrással.

---

## 8. Ajánlott beállítás és helyreállítás

### A normál, kezelt telepítés használata

Hagyd üresen az összes Szakértői beállítást, maradjon kiválasztva a tesztelt verzió,
és egyszer futtasd a **Telepítés / ellenőrzés** műveletet. Munkafolyamat-kérdésekhez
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
3. Futtasd újra a **Telepítés / ellenőrzés** műveletet.
4. Ha egy egyéni forrás rontott el valamit, használd a **Tesztelt verzió használata**
   lehetőséget, majd telepíts újra.
5. A **Save Diagnostic Log to File...** csak a Lightroom-szintű SDK-üzenetekhez való.
   Ha a gomb nem használható, a Lightroomnak nincsenek ilyen menthető üzenetei.

### A használatban lévő verzió nem egyezik a kiválasztott forrással

A forrás kiválasztása a következő telepítést írja le, nem feltétlenül a jelenlegit.
Módosítás után telepíts újra. Ha a betöltött csomag még mindig régi, ellenőrizd a
**A spektrafilm innen töltődik be** útvonalat és a telepítési naplót; egy szerkeszthető
helyi telepítés szándékosan helyi útvonalat mutathat az archívum útvonala helyett.

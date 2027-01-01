# Ütemterv / Roadmap

Ez a fájl a tudatosan későbbre halasztott fejlesztéseket gyűjti. Nem kötelezettség,
csak priorizált lista; a sorrend indikatív.

## Jövőbeli terv (magas prioritású, elhalasztva)

- **Reprodukálható telepítés (a korábbi 6. magas prioritású pont).** Az uv installer
  verzió és checksum nélkül fut, az ACR3 görbe a DNG SDK `master` ágáról töltődik le,
  és a tranzitív függőségek nincsenek lockolva. Alternatíva: pinelt uv + ellenőrzött
  letöltés, commitra pinelt ACR3 URL + hash, lockfile. A tulajdonos a 0.2.0 kiadás
  után úgy döntött, hogy ez jövőbeli terv marad; a függőségek kézi ellenőrzése most
  nem cél.

## Közepes prioritás

1. **Dev környezet és CI.** Pinelt fejlesztői függőségek (vagy `uv.lock`), és egy
   GitHub Actions munkafolyamat: macOS + Windows, Python 3.13, pinelt upstream
   spektrafilm, `pytest`. A CI futtassa a `tools/build_help.py --check` ellenőrzést is,
   hogy a commitolt HTML súgó ne avulhasson el.
2. **Kiadási csomagolás.** `tools/package.py`: a `.lrplugin` zip-elése
   `__pycache__`, `*.pyc`, `.DS_Store` kizárásával, verzió-ellenőrzéssel és
   SHA256-tal; a release artifact feltöltése a taghez.
3. **Formátum-verziók dokumentálása.** A preset/recipe/metadata sémaverziók
   szabályának leírása (additív mező nem emel, átnevezés/törlés emel), a `sfParams`
   sémaverzióval való ellátása, és a `Params.load()` sanitize-olása.
4. **Telepítési méret csökkentése.** Az upstream `spektrafilm` teljes csomagja a
   GUI-hoz való napari/PySide6/vispy stacket is telepíti, amelyet a bridge nem
   használ. Core-függőségekre szűkített telepítés (a saját függőséglista
   karbantartásával).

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

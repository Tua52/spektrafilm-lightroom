#!/usr/bin/env python3
"""Import the FLX Film Lab black-and-white profiles as a bundled profile pack.

The Lightroom plug-in ships these profiles in ``spektrafilm.lrplugin/profile-packs``
so they can be enabled from the Plug-in Manager without downloading anything at
runtime. This tool pins the upstream source to one commit and records the SHA-256
of every imported file in the pack manifest.

    python tools/import_flx_bw_pack.py

Only the 18 black-and-white film stocks and the three silver printing media they
target are imported. FLX Film Lab's code is not copied; the profile JSON files are
data under CC BY-SA 4.0. See the generated NOTICE.md for attribution.
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PACK_DIR = ROOT / "spektrafilm.lrplugin" / "profile-packs" / "flx-bw"

FLX_REPO = "felixjablonka/flx-film-lab"
FLX_URL = f"https://github.com/{FLX_REPO}"
FLX_VERSION = "2.5.1"
FLX_COMMIT = "84b2260c36e7b675a1ac773a953c896948196442"
RAW_BASE = f"https://raw.githubusercontent.com/{FLX_REPO}/{FLX_COMMIT}"
PACK_FORMAT = "spektrafilm-lr-profile-pack"

# Curated display order: films grouped by maker, then the printing media.
FILMS = (
    "agfa_apx_25",
    "agfa_apx_100",
    "agfa_apx_400",
    "fujifilm_neopan_100_acros_ii",
    "fujifilm_neopan_1600",
    "ilford_delta_100",
    "ilford_delta_400",
    "ilford_delta_3200",
    "ilford_fp4_plus",
    "ilford_hp5_plus",
    "ilford_ortho_plus",
    "ilford_pan_f_plus",
    "kodak_double_x_5222",
    "kodak_t_max_100",
    "kodak_t_max_p3200",
    "kodak_tri_x_400",
    "kodak_tri_x_400_push2",
    "leica_monopan_50",
)
PRINTING_MEDIA = (
    "ilford_multigrade_rc_deluxe",
    "ilford_multigrade_fb_classic",
    "kodak_2302",
)
STILL_PAPER = "ilford_multigrade_rc_deluxe"
DOUBLE_X_PRINT = "kodak_2302"
PAPERS = frozenset({"ilford_multigrade_rc_deluxe", "ilford_multigrade_fb_classic"})


class PackImportError(RuntimeError):
    pass


def _get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "spektrafilm-lr-profile-pack"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_profile(stock: str, payload: bytes, *, printing: bool) -> dict:
    data = json.loads(payload.decode("utf-8"))
    info = data.get("info") or {}
    problems = []
    if info.get("stock") != stock:
        problems.append(f"stock={info.get('stock')!r}")
    if info.get("channel_model") != "bw":
        problems.append(f"channel_model={info.get('channel_model')!r}")
    if info.get("stage") != ("printing" if printing else "filming"):
        problems.append(f"stage={info.get('stage')!r}")
    expected_support = "paper" if stock in PAPERS else "film"
    if info.get("support") != expected_support:
        problems.append(f"support={info.get('support')!r}")
    if not printing:
        target = info.get("target_print")
        expected = DOUBLE_X_PRINT if stock == "kodak_double_x_5222" else STILL_PAPER
        if target != expected:
            problems.append(f"target_print={target!r}, expected {expected!r}")
    if problems:
        raise PackImportError(f"{stock}: unexpected FLX profile metadata ({', '.join(problems)})")
    return data


def _notice() -> str:
    return f"""# FLX Film Lab black-and-white profiles

These profile files are from [FLX Film Lab]({FLX_URL}) by Felix Jablonka,
version {FLX_VERSION}, commit `{FLX_COMMIT}`. They were copied unmodified from
the upstream `profiles/` directory. Only the 18 black-and-white film profiles
and the three printing-media profiles used by their `target_print` metadata are
included.

The profiles are licensed under **CC BY-SA 4.0**; the full licence text is in
[LICENSE-CC-BY-SA-4.0.txt](LICENSE-CC-BY-SA-4.0.txt). The copyright, licence and
data-source statements embedded in each profile are part of the upstream files
and remain unchanged. Redistribution and derivatives must credit Felix Jablonka
and FLX Film Lab, link the project above, preserve the licence, and remain under
CC BY-SA 4.0; modifications must be noted.

The profiles were built from manufacturers' published datasheets and describe the
same spectral film model as [spektrafilm](https://github.com/andreavolpato/spektrafilm)
by Andrea Volpato. FLX Film Lab is a separate application; its renderer is not
included here.

In this plug-in the profiles are loaded by the Lightroom bridge from this folder
when the pack is enabled in **File > Plug-in Manager > spektrafilm > Profile
packs**. `manifest.json` records the source commit and the SHA-256 of every file.
"""


def _write(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def import_pack() -> None:
    entries = []
    for printing, stocks in ((False, FILMS), (True, PRINTING_MEDIA)):
        for stock in stocks:
            payload = _get(f"{RAW_BASE}/profiles/{stock}.json")
            _check_profile(stock, payload, printing=printing)
            relative = f"profiles/{stock}.json"
            _write(PACK_DIR / relative, payload)
            entries.append({
                "id": stock,
                "file": relative,
                "kind": "printing" if printing else "filming",
                "sha256": _sha256(payload),
            })

    licence = _get(f"{RAW_BASE}/profiles/LICENSE-CC-BY-SA-4.0.txt")
    _write(PACK_DIR / "LICENSE-CC-BY-SA-4.0.txt", licence)
    _write(PACK_DIR / "NOTICE.md", _notice().encode("utf-8"))

    manifest = {
        "format": PACK_FORMAT,
        "format_version": 1,
        "id": "flx-bw",
        "name": "FLX Film Lab black & white",
        "version": FLX_VERSION,
        "description": (
            "18 black-and-white film stocks and three silver printing media from "
            "FLX Film Lab, enabled from the plug-in's Profile packs section."
        ),
        "source": {
            "project": "FLX Film Lab",
            "author": "Felix Jablonka",
            "url": FLX_URL,
            "commit": FLX_COMMIT,
            "profiles_url": f"{FLX_URL}/tree/{FLX_COMMIT}/profiles",
        },
        "license": {
            "name": "CC BY-SA 4.0",
            "url": "https://creativecommons.org/licenses/by-sa/4.0/",
            "file": "LICENSE-CC-BY-SA-4.0.txt",
        },
        "notice": "NOTICE.md",
        "profiles": entries,
    }
    (PACK_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    import_pack()
    print(f"Imported {len(FILMS)} films and {len(PRINTING_MEDIA)} printing media into {PACK_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

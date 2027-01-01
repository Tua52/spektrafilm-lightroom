"""The bundled FLX Film Lab black-and-white profile pack."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from spektrafilm_lr_bridge import params_map, profile_packs, render


ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "spektrafilm.lrplugin" / "profile-packs" / "flx-bw"
MANIFEST = json.loads((PACK / "manifest.json").read_text(encoding="utf-8"))

FILM_IDS = [p["id"] for p in MANIFEST["profiles"] if p["kind"] == "filming"]
PRINT_IDS = [p["id"] for p in MANIFEST["profiles"] if p["kind"] == "printing"]
STILL_PAPER = "ilford_multigrade_rc_deluxe"
DOUBLE_X_PRINT = "kodak_2302"


@pytest.fixture(autouse=True)
def pack_disabled(monkeypatch):
    monkeypatch.delenv(profile_packs.ENV_VAR, raising=False)


def enable_pack(monkeypatch):
    monkeypatch.setenv(profile_packs.ENV_VAR, "flx-bw")


def test_manifest_files_are_pinned_attributed_and_unmodified():
    assert MANIFEST["format"] == profile_packs.PACK_FORMAT
    assert MANIFEST["id"] == "flx-bw"
    assert MANIFEST["source"]["commit"] == "84b2260c36e7b675a1ac773a953c896948196442"
    assert MANIFEST["license"]["name"] == "CC BY-SA 4.0"
    assert len(FILM_IDS) == 18 and len(PRINT_IDS) == 3
    assert (PACK / "LICENSE-CC-BY-SA-4.0.txt").stat().st_size > 1000
    notice = (PACK / "NOTICE.md").read_text(encoding="utf-8")
    assert "Felix Jablonka" in notice and "CC BY-SA 4.0" in notice
    assert MANIFEST["source"]["commit"][:8] in notice

    listed = [p["id"] for p in MANIFEST["profiles"]]
    assert set(listed) == set(FILM_IDS + PRINT_IDS)
    for entry in MANIFEST["profiles"]:
        payload = (PACK / entry["file"]).read_bytes()
        assert hashlib.sha256(payload).hexdigest() == entry["sha256"], entry["id"]
        info = json.loads(payload)["info"]
        assert info["stock"] == entry["id"]
        assert info["channel_model"] == "bw"
        assert info["stage"] == ("printing" if entry["kind"] == "printing" else "filming")


def test_pack_is_enabled_by_the_environment_and_keeps_builtin_catalog(monkeypatch):
    built_in = params_map.list_profile_infos()
    assert len([p for p in built_in if p["stage"] == "filming"]) == 20
    assert len([p for p in built_in if p["stage"] == "printing"]) == 8
    assert not any(p.get("pack") for p in built_in)

    enable_pack(monkeypatch)
    infos = params_map.list_profile_infos()
    films = [p for p in infos if p["stage"] == "filming"]
    prints = [p for p in infos if p["stage"] == "printing"]
    assert len(films) == 38 and len(prints) == 11

    pack_films = [p for p in films if p.get("pack") == "flx-bw"]
    pack_prints = [p for p in prints if p.get("pack") == "flx-bw"]
    assert [p["id"] for p in pack_films] == FILM_IDS
    assert [p["id"] for p in pack_prints] == PRINT_IDS
    assert all(p["channel_model"] == "bw" for p in pack_films + pack_prints)
    print_ids = {p["id"] for p in prints}
    for film in pack_films:
        assert film["target_print"] in print_ids

    # The existing colour stocks keep their own papers.
    portra = params_map.build_params({"film": "kodak_portra_400"}, render.RENDER_DEFAULTS)
    assert portra.print.info.stock == "kodak_portra_endura"


@pytest.mark.parametrize("film_id", FILM_IDS)
def test_every_pack_film_resolves_to_its_silver_print(film_id, monkeypatch):
    enable_pack(monkeypatch)
    params = params_map.build_params({"film": film_id}, render.RENDER_DEFAULTS)
    expected = DOUBLE_X_PRINT if film_id == "kodak_double_x_5222" else STILL_PAPER
    assert params.film.info.stock == film_id
    assert params.film.is_bw and params.print.is_bw
    assert params.print.info.stock == expected
    assert params.io.scan_film is False
    assert params.settings.apply_hanatos2025_adaptation_window is False
    assert params.settings.apply_hanatos2025_adaptation_surface is False
    assert params.settings.neutral_print_filters_from_database is False


def test_fb_classic_is_available_as_an_alternative(monkeypatch):
    enable_pack(monkeypatch)
    params = params_map.build_params({
        "film": "ilford_hp5_plus", "print": "ilford_multigrade_fb_classic",
    }, render.RENDER_DEFAULTS)
    assert params.print.info.name == "Ilford Multigrade FB Classic"


def test_disabled_pack_reports_how_to_enable_it():
    with pytest.raises(params_map.ParamError, match="Profile packs"):
        params_map.build_params({"film": "ilford_hp5_plus"}, render.RENDER_DEFAULTS)


def test_unknown_pack_id_is_reported(monkeypatch):
    monkeypatch.setenv(profile_packs.ENV_VAR, "not-installed")
    with pytest.raises(profile_packs.ProfilePackError, match="not installed"):
        params_map.list_profile_infos()


def test_all_pack_films_render_finite_neutral_images(tmp_path, monkeypatch):
    from spektrafilm.utils.io import load_image_oiio, save_image_oiio

    enable_pack(monkeypatch)
    x = np.linspace(0, 1, 48)
    y = np.linspace(0, 1, 32)
    gx, _ = np.meshgrid(x, y)
    img = np.dstack([gx, gx, gx]).astype(np.float64)
    # A strongly coloured strip must still come out as neutral silver grain.
    img[:, 36:, 0] = np.linspace(0.05, 0.8, 12)[None, :]
    img[:, 36:, 1] = 0.35
    img[:, 36:, 2] = 0.7
    src = tmp_path / "in.tif"
    save_image_oiio(str(src), img, 16, color_space="ProPhoto RGB")

    for film_id in FILM_IDS:
        output = tmp_path / f"{film_id}.tif"
        result = render.render_job({
            "id": film_id, "input": str(src), "input_transform": "linear",
            "output": str(output), "output_color_space": "sRGB",
            "params": {
                "film": film_id,
                "overrides": {"film_render.grain.active": False},
            },
        })
        assert result["output"] == str(output)
        out = load_image_oiio(str(output))[..., :3]
        assert out.shape == (32, 48, 3)
        assert np.isfinite(out).all(), film_id
        assert 0.05 < out.mean() < 0.95, film_id
        assert out.max() - out.min() > 0.1, film_id
        spread = np.abs(out[..., :1] - out[..., 1:]).max()
        assert spread < 0.005, (film_id, float(spread))

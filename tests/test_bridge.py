import json
import re
from pathlib import Path

import numpy as np
import pytest

from spektrafilm_lr_bridge import __version__, adobe_profile as ap
from spektrafilm_lr_bridge import cli, color, params_map, render


# ---------------------------------------------------------------- params

def test_build_params_resolves_print_and_overrides():
    params = params_map.build_params({
        "film": "kodak_vision3_250d",
        "overrides": {"enlarger.y_filter_shift": "3", "film_render.grain.active": "false",
                      "scanner.unsharp_mask": [0.1, 0.2]},
        "advanced": "camera.film_format_mm = 120; film_render.grain.n_sub_layers = 2\n# comment",
    })
    assert params.print.info.name.lower().startswith("kodak 2383") or "2383" in params.print.info.name
    assert params.enlarger.y_filter_shift == 3.0
    assert params.film_render.grain.active is False
    assert params.scanner.unsharp_mask == (0.1, 0.2)
    assert params.camera.film_format_mm == 120.0
    assert params.film_render.grain.n_sub_layers == 2


def test_slides_are_scanned():
    assert params_map.build_params({"film": "fujifilm_velvia_100"}).io.scan_film is True
    assert params_map.build_params({"film": "kodak_portra_400"}).io.scan_film is False


@pytest.mark.parametrize("path,value", [
    ("film.info", 1),
    ("taps.inject", "x"),
    ("camera.nope", 1),
    ("camera", 1),
    ("film_render.grain.n_sub_layers", 1.5),
    ("film_render.grain.active", "maybe"),
    ("scanner.unsharp_mask", [1, 2, 3]),
])
def test_invalid_overrides_are_rejected(path, value):
    with pytest.raises(params_map.ParamError):
        params_map.build_params({"overrides": {path: value}})


def test_override_text_parsing():
    parsed = params_map.parse_override_text('a.b = 1\nc = [1, 2]; d = "x" # note\ne = plain text')
    assert parsed == {"a.b": 1, "c": [1, 2], "d": "x", "e": "plain text"}
    with pytest.raises(params_map.ParamError):
        params_map.parse_override_text("no equals sign")


# ---------------------------------------------------------------- colour

def test_gamma18_and_rgbtone_invert():
    y = np.linspace(0, 1, 2001)
    assert np.abs(color.gamma18_decode(color.gamma18_encode(y)) - y).max() < 1e-9
    assert color.gamma18_encode(np.array([color._G18_X1]))[0] == pytest.approx(color._G18_Y1, rel=1e-6)
    table = np.linspace(0, 1, 1025) ** 0.6  # stand-in monotonic curve
    curve = color.ToneCurve(table)
    rgb = np.random.default_rng(0).random((500, 3))
    assert np.abs(curve.apply_rgb_tone(curve.apply_rgb_tone(rgb), inverse=True) - rgb).max() < 1e-9


def test_parse_acr3_table():
    values = ", ".join(f"{v:.5f}f" for v in np.linspace(0, 1, 1025))
    src = ("real64 dng_tone_curve_acr3_default::Evaluate (real64 x) const\n{\n"
           f"static const real32 kTable [] =\n{{\n{values}\n}};\n}}")
    assert len(color.parse_acr3_table(src)) == 1025


# ---------------------------------------------------------------- RGBTable codec

def test_table_codec_roundtrip():
    rng = np.random.default_rng(1)
    samples = rng.integers(0, 65536, size=(9, 9, 9, 3), dtype=np.uint16)
    raw = ap.table_stream(samples, 2, 2, 0, 0.0, 2.0)
    text = ap.encode_blob(raw)
    assert set(text) <= set(ap.ENCODE_TABLE)
    back = ap.decode_table(ap.decode_blob(text))
    assert (back["samples"] == samples).all()
    assert (back["primaries"], back["gamma"], back["gamut"], back["max_amount"]) == (2, 2, 0, 2.0)


def test_identity_table_has_zero_deltas():
    raw = ap.table_stream(ap.identity_samples(32))
    assert raw[16:16 + 32 ** 3 * 6] == bytes(32 ** 3 * 6)


def test_identity_profile_xmp(tmp_path):
    res = ap.build_profile({"identity": True, "name": "Id", "group": "G", "output_dir": str(tmp_path)})
    text = (tmp_path / "Id.xmp").read_text(encoding="utf-8")
    fp = re.search(r'crs:RGBTable="(\w+)"', text).group(1)
    blob = re.search(rf'crs:Table_{fp}="([^"]+)"', text).group(1)
    assert fp == res["fingerprint"] == ap.fingerprint(ap.decode_blob(blob))
    assert 'crs:PresetType="Look"' in text and "<rdf:li xml:lang=\"x-default\">G</rdf:li>" in text


# ---------------------------------------------------------------- simulation (slow-ish)

@pytest.fixture(scope="module")
def acr3_curve():
    try:
        return color.ToneCurve(color.load_acr3_table())
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"ACR3 table unavailable: {exc}")


def test_bake_small_table_is_sane(acr3_curve):
    samples, info = ap.bake_table({"film": "kodak_portra_400"}, divisions=9, curve=acr3_curve)
    assert samples.shape == (9, 9, 9, 3)
    neutral = samples[np.arange(9), np.arange(9), np.arange(9)].astype(float) / 65535
    assert np.all(np.diff(neutral.mean(axis=1)) > 0), "tone response must be monotonic"
    assert np.abs(neutral[4] - neutral[4].mean()).max() < 0.05, "mid gray should stay near neutral"
    assert -3 < info["gain_ev"] < 3


def test_render_job_and_cli(tmp_path):
    from spektrafilm.utils.io import load_image_oiio, save_image_oiio

    img = np.dstack([*np.meshgrid(np.linspace(0, 1, 48), np.linspace(0, 1, 32)), np.full((32, 48), 0.4)])
    src = tmp_path / "in put.tif"
    save_image_oiio(str(src), img, 16, color_space="ProPhoto RGB")
    jobs = {
        "progress_file": str(tmp_path / "p.json"), "result_file": str(tmp_path / "r.json"),
        "cancel_file": str(tmp_path / "cancel"),
        "jobs": [
            {"id": "1", "input": str(src), "input_transform": "linear", "output": str(tmp_path / "o ut.tif"),
             "output_color_space": "sRGB", "params": {"film": "kodak_gold_200",
                                                      "overrides": {"camera.auto_exposure": False}}},
            {"id": "2", "input": str(tmp_path / "missing.tif"), "output": str(tmp_path / "x.tif")},
        ],
    }
    (tmp_path / "jobs.json").write_text(json.dumps(jobs), encoding="utf-8")
    assert cli.main(["render", "--jobs", str(tmp_path / "jobs.json")]) == 2
    result = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert result["status"] == "partial"
    assert [r["ok"] for r in result["results"]] == [True, False]
    assert result["bridge"] == __version__
    assert result["engine"]["version"]
    out = load_image_oiio(str(tmp_path / "o ut.tif"))
    assert out.shape[:2] == (32, 48) and 0 < out.mean() < 1
    assert json.loads((tmp_path / "p.json").read_text())["fraction"] == 1.0


def test_memory_fit_factor():
    from spektrafilm_lr_bridge import memory

    w, h = 6000, 4000  # 24 MP
    assert memory.fit_factor(w, h, 1.0, None) == 1.0
    assert memory.fit_factor(w, h, 0.5, 100.0) == 0.5
    f = memory.fit_factor(w, h, 1.0, 8.0)
    assert 0.1 <= f < 1.0 and memory.estimate_gb(w, h, f) <= 8.0
    with pytest.raises(MemoryError):
        memory.fit_factor(w, h, 1.0, 0.5)


def test_render_uses_luts_but_user_can_override():
    from spektrafilm_lr_bridge.render import RENDER_DEFAULTS

    p = params_map.build_params({"film": "kodak_portra_400"}, RENDER_DEFAULTS)
    assert p.settings.use_enlarger_lut and p.settings.use_scanner_lut
    p = params_map.build_params({"film": "kodak_portra_400", "advanced": "settings.use_enlarger_lut = false"},
                                RENDER_DEFAULTS)
    assert not p.settings.use_enlarger_lut


def test_render_tiles_at_full_size_when_memory_is_short(tmp_path, monkeypatch):
    from spektrafilm.utils.io import load_image_oiio, save_image_oiio
    from spektrafilm_lr_bridge import memory, render, tiled

    img = np.full((32, 48, 3), 0.18)
    save_image_oiio(str(tmp_path / "in.tif"), img, 16, color_space="ProPhoto RGB")
    job = {"input": str(tmp_path / "in.tif"), "input_transform": "linear",
           "output": str(tmp_path / "out.tif"), "output_color_space": "sRGB",
           "params": {"film": "kodak_gold_200", "overrides": {"film_render.grain.active": False}}}
    monkeypatch.setattr(memory, "budget_gb", lambda: 0.5)
    seen = []
    res = render.render_job(job, progress=lambda f, text: seen.append(f))
    assert "downscaled" not in res and res["tiled"]["available_gb"] == 0.5
    assert load_image_oiio(str(tmp_path / "out.tif")).shape[:2] == (32, 48)
    assert seen and seen[-1] == 1.0

    def unavailable(*args, **kwargs):
        raise tiled.TilingUnavailable("old spektrafilm")

    monkeypatch.setattr(tiled, "simulate_tiled", unavailable)
    monkeypatch.setattr(memory, "fit_factor", lambda w, h, f, b: 0.5)
    res = render.render_job(job)
    assert res["downscaled"] == {"percent": 50, "requested_percent": 100, "available_gb": 0.5}
    assert load_image_oiio(str(tmp_path / "out.tif")).shape[:2] == (16, 24)


def test_tiled_render_matches_full_render(monkeypatch):
    """No seams: with the random parts (grain, glare) off, tiles reproduce the full render."""
    from spektrafilm import simulate
    from spektrafilm_lr_bridge import params_map, tiled
    from spektrafilm_lr_bridge.render import RENDER_DEFAULTS

    y, x = np.mgrid[0:300, 0:420] / 300
    img = np.dstack([0.05 + 0.3 * x, 0.05 + 0.3 * y, 0.1 + 0.1 * np.sin(20 * x)])
    img[140:150, 200:210] = 20.0  # highlight -> halation crosses tile borders

    def params():
        p = params_map.build_params({"film": "kodak_portra_400", "overrides": {
            "film_render.grain.active": False, "print_render.glare.active": False}}, RENDER_DEFAULTS)
        p.io.input_color_space = "ProPhoto RGB"
        p.io.input_cctf_decoding = False
        return p

    ref = simulate(img.copy(), params())
    monkeypatch.setattr(tiled, "MIN_CORE", 32)
    monkeypatch.setattr(tiled, "node_side", lambda room, label: 160)
    out = tiled.simulate_tiled([img.copy()], params(), 1.0)
    assert out.shape == ref.shape
    assert np.abs(out - ref).max() < 1e-4


def test_tiled_grain_is_not_repeated_per_tile():
    from spektrafilm_lr_bridge import tiled

    with tiled._offset_random_seed(0):
        np.random.seed(1)
        a = np.random.random(8)
    with tiled._offset_random_seed(7919):
        np.random.seed(1)
        b = np.random.random(8)
    assert not np.allclose(a, b)


def test_preview_server_renders_latest_request(tmp_path):
    import threading
    import time

    from spektrafilm.utils.io import load_image_oiio, save_image_oiio
    from spektrafilm_lr_bridge import preview

    thumb = tmp_path / "thumb.jpg"
    img = np.dstack([*np.meshgrid(np.linspace(0, 1, 120), np.linspace(0, 1, 80)), np.full((80, 120), 0.4)])
    save_image_oiio(str(thumb), img, 8, color_space="sRGB")
    folder = tmp_path / "pv"
    server = threading.Thread(target=preview.serve, args=(str(folder),), daemon=True)
    server.start()

    def ask(seq, **req):
        (folder / f"request-{seq}.json").write_text(json.dumps({"seq": seq, "input": str(thumb), "size": 60, **req}))
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                st = json.loads((folder / "status.json").read_text())
            except (OSError, ValueError):
                st = {}
            if st.get("state") == "done" and st.get("seq") == seq:
                return st
            time.sleep(0.1)
        raise AssertionError("no preview")

    folder.mkdir(exist_ok=True)
    st = ask(1, mode="render", params={"film": "kodak_portra_400"})
    assert st["ok"], st
    assert load_image_oiio(st["output"]).shape[:2] == (40, 60)
    assert load_image_oiio(st["before"]).shape[:2] == (40, 60)
    st = ask(2, mode="profile", params={"film": "kodak_portra_400"}, match_mid_gray=True)
    assert st["ok"], st
    st = ask(3, mode="render", params={"film": "no_such_film"})
    assert not st["ok"]
    (folder / "stop").write_text("stop")
    server.join(10)
    assert not server.is_alive()


def test_preview_raw_is_decoded_at_half_size(monkeypatch):
    from spektrafilm.utils import raw_file_processor as rfp
    from spektrafilm_lr_bridge import preview

    seen = []

    def fake_load(path, **kwargs):
        seen.append(rfp._postprocess_params("as_shot", None, None)[0])
        return np.zeros((8, 8, 3))

    monkeypatch.setattr(rfp, "load_and_process_raw_file", fake_load)
    assert preview._load_raw_small("x.dng", {}).dtype == np.float32
    assert seen[0]["half_size"] is True
    assert "half_size" not in rfp._postprocess_params("as_shot", None, None)[0]


def test_render_cancel(tmp_path):
    (tmp_path / "cancel").write_text("x")
    jobs = {"cancel_file": str(tmp_path / "cancel"), "result_file": str(tmp_path / "r.json"),
            "jobs": [{"input": "a.tif", "output": "b.tif"}]}
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    assert cli.main(["render", "--jobs", str(tmp_path / "jobs.json")]) == 0
    assert json.loads((tmp_path / "r.json").read_text())["status"] == "cancelled"


def test_preview_raw_source_uses_embedded_jpeg(tmp_path, monkeypatch):
    """Fallback when Lightroom gives no thumbnail: the original raw's camera JPEG, rotated."""
    import types

    import rawpy
    from spektrafilm.utils.io import save_image_oiio
    from spektrafilm_lr_bridge import preview

    jpg = tmp_path / "cam.jpg"
    save_image_oiio(str(jpg), np.full((40, 60, 3), 0.5), 8, color_space="sRGB")

    class FakeRaw:
        sizes = types.SimpleNamespace(flip=6)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_thumb(self):
            return types.SimpleNamespace(format=rawpy.ThumbFormat.JPEG, data=jpg.read_bytes())

    monkeypatch.setattr(rawpy, "imread", lambda path: FakeRaw())
    img = preview._load_display_small(str(tmp_path / "x.ARW"), 30, tmp_path)
    assert img.shape == (30, 20, 3)
    assert abs(float(img.mean()) - 0.5) < 0.02
    assert not (tmp_path / "embedded.jpg").exists()


def test_save_output_keeps_the_old_file_when_writing_fails(tmp_path, monkeypatch):
    import spektrafilm.utils.io as uio

    final = tmp_path / "out.tif"
    final.write_bytes(b"old")

    def boom(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(uio, "save_image_oiio", boom)
    with pytest.raises(RuntimeError, match="disk full"):
        render.save_output(np.zeros((2, 2, 3)),
                           {"output": str(final), "input": str(tmp_path / "in.tif")}, "sRGB")
    assert final.read_bytes() == b"old"
    assert not list(tmp_path.glob("*.sftmp*"))


def test_engine_info_reports_the_loaded_package():
    from importlib.metadata import version

    from spektrafilm_lr_bridge.engine import engine_info

    info = engine_info()
    assert info["version"] == version("spektrafilm")
    assert info["path"] and Path(info["path"]).name == "spektrafilm"
    assert "error" not in info
    assert info["source"] is None or isinstance(info["source"], str)
    assert info["commit"] is None or isinstance(info["commit"], str)


def test_archive_commit_parsing():
    from spektrafilm_lr_bridge.engine import _archive_commit

    sha = "3bb2c2d2801ff68b92019cf1dbcbb133d60832bc"
    assert _archive_commit(f"https://github.com/a/b/archive/{sha}.zip") == sha
    assert _archive_commit(f"https://github.com/a/b/archive/refs/tags/{sha}.zip") == sha
    assert _archive_commit("https://github.com/a/b/archive/refs/tags/v0.3.4.zip") is None

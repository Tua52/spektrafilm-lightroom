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


def test_bundled_acr3_table_needs_no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("the bundled ACR3 table must not use the network")

    monkeypatch.setattr("urllib.request.urlopen", fail)
    table = color.load_acr3_table()
    assert len(table) == 1025
    assert table[0] == 0.0 and table[-1] == 1.0
    assert np.all(np.diff(table) >= 0)
    assert color.BUNDLED_ACR3_PATH.is_file()
    assert color.DNG_SDK_COMMIT in color.DNG_RENDER_URL


def test_local_dng_render_overrides_the_bundled_table(tmp_path):
    expected = np.linspace(0, 1, 1025) ** 0.7
    values = ", ".join(f"{v:.8f}f" for v in expected)
    src = ("real64 dng_tone_curve_acr3_default::Evaluate (real64 x) const\n{\n"
           f"static const real32 kTable [] =\n{{\n{values}\n}};\n}}")
    cpp = tmp_path / "dng_render.cpp"
    cpp.write_text(src, encoding="utf-8")
    loaded = color.load_acr3_table(str(cpp))
    assert np.allclose(loaded, expected, atol=1e-7)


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


def test_gpu_backend_is_opt_in_and_explicit_override_wins(monkeypatch):
    from spektrafilm_lr_bridge import compute

    if not compute.engine_supported():
        pytest.skip("the installed engine has no compute backend")
    monkeypatch.delenv(compute.GPU_ENV, raising=False)
    p = params_map.build_params({"film": "kodak_portra_400"})
    assert p.settings.compute_backend == "cpu"

    monkeypatch.setenv(compute.GPU_ENV, "1")
    monkeypatch.setattr(compute, "available_backend", lambda: "mlx")
    p = params_map.build_params({"film": "kodak_portra_400"})
    assert p.settings.compute_backend == "mlx"
    assert p.settings.gpu_precision == "float32"

    p = params_map.build_params({"advanced": "settings.compute_backend = cpu"})
    assert p.settings.compute_backend == "cpu"
    p = params_map.build_params({"advanced": "settings.gpu_precision = float16"})
    assert p.settings.compute_backend == "mlx"
    assert p.settings.gpu_precision == "float16"


def test_gpu_install_extra_selects_mlx_or_cuda(monkeypatch):
    from spektrafilm_lr_bridge import compute

    if not compute.engine_supported():
        pytest.skip("the installed engine has no compute backend")
    compute.clear_cache()
    try:
        monkeypatch.setattr(compute, "_macos_can_install", lambda: True)
        monkeypatch.setattr(compute.platform, "system", lambda: "Darwin")
        assert compute.install_extra() == "mlx"

        compute.clear_cache()
        monkeypatch.setattr(compute, "_macos_can_install", lambda: False)
        monkeypatch.setattr(compute.platform, "system", lambda: "Windows")
        monkeypatch.setattr(compute.platform, "machine", lambda: "AMD64")
        monkeypatch.setattr(compute, "_windows_nvidia_available", lambda: True)
        info = compute.info()
        assert info["extra"] == "cuda12"
        assert info["installable"] is True

        compute.clear_cache()
        monkeypatch.setattr(compute, "_windows_nvidia_available", lambda: False)
        info = compute.info()
        assert info["extra"] is None
        assert info["installable"] is False
    finally:
        compute.clear_cache()


def test_windows_nvidia_probe_reads_the_cuda_version(tmp_path, monkeypatch):
    from spektrafilm_lr_bridge import compute

    monkeypatch.setattr(compute.platform, "system", lambda: "Windows")
    monkeypatch.setattr(compute, "_driver_reports_cuda12", lambda: False)
    fake = tmp_path / "nvidia-smi.exe"
    fake.write_text("", encoding="utf-8")
    monkeypatch.setattr(compute.shutil, "which", lambda name: str(fake))

    def fake_run(*args, **kwargs):
        class Result:
            returncode = 0
            stdout = fake_run.stdout
            stderr = ""

        return Result()

    monkeypatch.setattr(compute.subprocess, "run", fake_run)
    fake_run.stdout = "NVIDIA-SMI 570.00 Driver Version: 570.00 CUDA Version: 12.8\n"
    assert compute._windows_nvidia_available() is True
    fake_run.stdout = "NVIDIA-SMI 520.00 Driver Version: 520.00 CUDA Version: 11.8\n"
    assert compute._windows_nvidia_available() is False


def test_gpu_render_bypasses_bridge_tiling_and_batch_processes(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from spektrafilm.utils.io import save_image_oiio
    from spektrafilm_lr_bridge import render

    img = np.full((24, 32, 3), 0.18)
    save_image_oiio(str(tmp_path / "in.tif"), img, 16, color_space="ProPhoto RGB")
    job = {"input": str(tmp_path / "in.tif"), "input_transform": "linear",
           "output": str(tmp_path / "out.tif"), "output_color_space": "sRGB", "params": {}}

    class Pipeline:
        def process(self, image):
            return image

    params = SimpleNamespace(settings=SimpleNamespace(compute_backend="mlx"),
                             io=SimpleNamespace(upscale_factor=1.0))
    monkeypatch.setattr(render, "_get_pipeline", lambda job, cs: (params, Pipeline()))
    monkeypatch.setattr(render, "load_input", lambda job, curve=None: img.copy())

    def forbidden(*args, **kwargs):
        raise AssertionError("the CPU tile path must not run for a GPU render")

    monkeypatch.setattr(render.tiled, "simulate_tiled", forbidden)
    res = render.render_job(job, budget_gb=0.01)
    assert res["compute"] == "mlx"
    assert "tiled" not in res and "downscaled" not in res

    monkeypatch.delenv(render.BATCH_WORKERS_ENV, raising=False)
    monkeypatch.setattr(render.tiled, "_cpu_count", lambda: 8)
    monkeypatch.setattr(render, "_job_uses_gpu", lambda job: True)
    assert render._batch_worker_count([{}, {}], 16.0) == 1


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


def test_preview_zoom_reaches_detailed_quality_crop():
    from spektrafilm_lr_bridge import preview

    assert preview.MAX_ZOOM == 16
    image = np.zeros((960, 1440, 3), dtype=np.float32)
    view = preview.zoom_view(image, preview.MAX_ZOOM, 0.5, 0.5)
    assert view.shape == (60, 90, 3)
    # Larger requests are clamped to the detailed-quality maximum instead of cropping
    # further than the highest zoom preset.
    assert preview.zoom_view(image, 99, 0.5, 0.5).shape == (60, 90, 3)
    assert preview.zoom_view(image, 1.0, 0.5, 0.5).shape == image.shape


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


def test_engine_build_info_fills_commit_and_source(tmp_path):
    from spektrafilm_lr_bridge import engine

    package = tmp_path / "spektrafilm"
    data = package / "data"
    data.mkdir(parents=True)
    sha = "3bb2c2d2801ff68b92019cf1dbcbb133d60832bc"
    url = f"https://github.com/andreavolpato/spektrafilm/archive/{sha}.zip"
    (data / "engine_build.json").write_text(json.dumps({
        "format": "spektrafilm-lr-engine-build",
        "version": "0.3.4", "commit": sha, "source": url,
    }), encoding="utf-8")
    info = {"version": "0.3.4", "path": str(package), "commit": None,
            "source": "file:///tmp/spektrafilm-0.3.4-py3-none-any.whl"}
    engine._apply_build_info(info, str(package))
    assert info["commit"] == sha and info["source"] == url
    # A stamp for another installed version must not be trusted.
    other = {"version": "0.4.0", "path": str(package), "commit": None, "source": None}
    engine._apply_build_info(other, str(package))
    assert other["commit"] is None and other["source"] is None


def test_archive_commit_parsing():
    from spektrafilm_lr_bridge.engine import _archive_commit

    sha = "3bb2c2d2801ff68b92019cf1dbcbb133d60832bc"
    assert _archive_commit(f"https://github.com/a/b/archive/{sha}.zip") == sha
    assert _archive_commit(f"https://github.com/a/b/archive/refs/tags/{sha}.zip") == sha
    assert _archive_commit("https://github.com/a/b/archive/refs/tags/v0.3.4.zip") is None


# ---------------------------------------------------------------- sample sheet

def test_sample_sheet_columns_and_grid_layout(tmp_path):
    from PIL import Image

    from spektrafilm_lr_bridge import samples

    assert [samples.sheet_columns(n) for n in (1, 2, 4, 5, 9, 10, 21)] == [1, 2, 2, 3, 3, 4, 5]
    assert samples.sheet_columns(5, 2) == 2
    assert samples.sheet_columns(5, 99) == 5
    assert samples.sheet_columns(0) == 1

    tiles = [{"id": f"f{i}", "label": f"Film {i}", "img": np.full((40, 60, 3), 0.2 + 0.1 * i)}
             for i in range(5)]
    sheet = samples.compose_sheet(tiles, columns=2, title="grid test")
    arr = np.asarray(sheet)
    assert sheet.size == (arr.shape[1], arr.shape[0]) and sheet.mode == "RGB"
    # 2 columns x 3 rows: the grid is wider than two tiles and taller than two tiles.
    assert sheet.width > 2 * 60 and sheet.height > 2 * 40
    colors = {tuple(int(v) for v in px) for px in arr.reshape(-1, 3)}
    for i in range(5):
        value = int((0.2 + 0.1 * i) * 255 + 0.5)
        assert (value, value, value) in colors, i

    output = tmp_path / "sheet.jpg"
    samples.save_sheet(sheet, output)
    with Image.open(output) as im:
        assert im.format == "JPEG" and im.size == sheet.size
    assert not list(tmp_path.glob("*.sftmp*"))
    with pytest.raises(ValueError):
        samples.compose_sheet([])
    with pytest.raises(ValueError):
        samples.compose_sheet([{"id": "a", "label": "a", "img": np.zeros((4, 4, 3))},
                               {"id": "b", "label": "b", "img": np.zeros((5, 4, 3))}])


def _write_sample_input(tmp_path):
    from spektrafilm.utils.io import save_image_oiio

    y, x = np.mgrid[0:60, 0:90].astype(float)
    img = np.dstack([0.15 + 0.5 * x / 90, 0.1 + 0.4 * y / 60, 0.2 + 0.3 * np.sin(x / 20)])
    src = tmp_path / "in.tif"
    save_image_oiio(str(src), img, 16, color_space="ProPhoto RGB", cctf_encoding=True)
    return src


def _sample_spec(tmp_path, name, films, include_original=True, cancel=False):
    src = _write_sample_input(tmp_path) if not (tmp_path / "in.tif").exists() else tmp_path / "in.tif"
    spec = {
        "input": str(src), "films": films, "include_original": include_original, "size": 160,
        "output": str(tmp_path / f"{name}.jpg"), "title": "in.tif",
        "original_label": "Original (no film)",
        "progress_file": str(tmp_path / f"{name}.progress.json"),
        "cancel_file": str(tmp_path / f"{name}.cancel"),
        "result_file": str(tmp_path / f"{name}.result.json"),
    }
    if cancel:
        Path(spec["cancel_file"]).write_text("cancel")
    spec_path = tmp_path / f"{name}.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    return spec, spec_path


def test_sample_sheet_cli_generates_grid_and_reports_partial(tmp_path):
    from PIL import Image

    from spektrafilm_lr_bridge import samples

    spec, spec_path = _sample_spec(tmp_path, "full", ["kodak_portra_400", "fujifilm_velvia_100"])
    assert cli.main(["sample-sheet", "--spec", str(spec_path)]) == 0
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "ok" and result["failed"] == [] and "error" not in result
    assert [t["id"] for t in result["tiles"]] == ["original", "kodak_portra_400", "fujifilm_velvia_100"]
    assert [t["label"] for t in result["tiles"]] == ["Original (no film)", "Kodak Portra 400",
                                                     "Fujifilm Velvia 100"]
    with Image.open(result["output"]) as im:
        assert im.format == "JPEG" and im.size == (result["width"], result["height"])
        arr = np.asarray(im)
    assert arr.shape[2] == 3
    assert arr.std() > 0
    assert json.loads(Path(spec["progress_file"]).read_text(encoding="utf-8"))["fraction"] == 1.0

    # An unknown film is reported per film and the rest of the sheet is still written.
    spec, spec_path = _sample_spec(tmp_path, "partial", ["kodak_portra_400", "no_such_film"])
    assert cli.main(["sample-sheet", "--spec", str(spec_path)]) == 2
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "partial"
    assert [f["id"] for f in result["failed"]] == ["no_such_film"]
    assert [t["id"] for t in result["tiles"]] == ["original", "kodak_portra_400"]
    assert Path(result["output"]).is_file()


def test_sample_sheet_cli_cancel_and_complete_failure(tmp_path):
    spec, spec_path = _sample_spec(tmp_path, "cancel", ["kodak_portra_400"], cancel=True)
    assert cli.main(["sample-sheet", "--spec", str(spec_path)]) == 0
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "cancelled"
    assert not Path(spec["output"]).exists()

    spec, spec_path = _sample_spec(tmp_path, "failed", ["no_such_film"], include_original=False)
    assert cli.main(["sample-sheet", "--spec", str(spec_path)]) == 1
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "failed" and result["error"]
    assert not Path(spec["output"]).exists()

    # Validation errors are reported through the CLI's JSON error path as well.
    assert cli.main(["sample-sheet", "--spec", str(tmp_path / "missing.json")]) == 1


def test_every_film_label_names_the_profile_loaded_by_the_engine():
    """The sample sheet's tile label comes from the catalog; the engine must load the same film."""
    films = [p for p in params_map.list_profile_infos() if p["stage"] == "filming"]
    assert len(films) == 20
    for p in films:
        params = params_map.build_params({"film": p["id"]}, render.RENDER_DEFAULTS)
        assert params.film.info.name == p["name"], p["id"]
        assert params.print.info.name
        # Slides are scanned directly; the (ignored) default print must say so via scan_film.
        assert params.io.scan_film is (p["type"] == "positive"), p["id"]


# ---------------------------------------------------------------- tile threading / batch pool

def test_tile_worker_count_scales_with_room():
    from spektrafilm_lr_bridge import tiled

    labels = ["filming.expose", "filming.develop", "scanning.scan_print"]
    assert tiled.tile_worker_count(1.0, labels, 8) == 6
    assert tiled.tile_worker_count(0.5, labels, 8) == 3
    assert tiled.tile_worker_count(0.5, labels, 2) == 2
    assert tiled.tile_worker_count(0.1, labels, 8) == 1
    assert tiled.tile_worker_count(1.0, labels, 1) == 1


def test_tile_workers_account_for_margins():
    from spektrafilm_lr_bridge import tiled

    per_mp = tiled.NODE_GB_PER_MP["scanning.scan_print"]
    tile0 = per_mp * tiled.MIN_CORE ** 2 / 1e6
    assert tiled.node_worker_limit(tile0, "scanning.scan_print", 0, 8) == 1
    assert tiled.node_worker_limit(tile0 * 3.5, "scanning.scan_print", 0, 3) == 3
    # A huge spatial margin makes even one minimum-core tile far too large to multiply.
    assert tiled.node_worker_limit(tile0 * 3.5, "scanning.scan_print", 1000, 8) == 1
    assert tiled.tile_margins_ok({"filming.expose": 100})
    assert not tiled.tile_margins_ok({"filming.expose": 10_000})


def test_threadsafe_install_and_thread_local_colour_scale():
    import threading
    import time

    from spektrafilm_lr_bridge import threadsafe

    threadsafe.install()
    threadsafe.install()  # idempotent
    assert threadsafe.is_installed()
    import colour.utilities.array as colour_array

    barrier = threading.Barrier(2)
    seen = {}

    def worker(scale):
        with colour_array.domain_range_scale(scale):
            barrier.wait(timeout=10)
            time.sleep(0.05)
            seen[scale] = colour_array.get_domain_range_scale()

    threads = [threading.Thread(target=worker, args=(scale,)) for scale in ("1", "ignore")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    assert seen == {"1": "1", "ignore": "ignore"}
    assert colour_array.get_domain_range_scale() == "reference"


def test_threadsafe_grain_stream_matches_upstream_with_tile_offset():
    from spektrafilm_lr_bridge import threadsafe

    threadsafe.install()
    from spektrafilm.model import grain

    density = np.abs(np.random.RandomState(0).normal(0.8, 0.1, size=(40, 40)))
    kwargs = dict(density_max=2.2, n_particles_per_pixel=8.0, grain_uniformity=0.98, seed=7)
    try:
        threadsafe.set_tile_seed(0)
        reference = threadsafe._orig_layer_particle_model(density.copy(), **kwargs)
        got = grain.layer_particle_model(density.copy(), **kwargs)
        assert np.array_equal(reference, got)

        threadsafe.set_tile_seed(7919)
        shifted = grain.layer_particle_model(density.copy(), **kwargs)
        threadsafe.clear_tile_seed()
        # Compare with the engine itself seeded by the offset: newer engines use
        # a per-call RandomState instead of the global numpy seed, so the tile
        # offset is applied by the shim, not by re-seeding the original call.
        shifted_reference = threadsafe._orig_layer_particle_model(
            density.copy(), **{**kwargs, "seed": (kwargs["seed"] + 7919) % (2 ** 32)})
        assert not np.allclose(reference, shifted)
        assert np.array_equal(shifted_reference, shifted)
    finally:
        threadsafe.clear_tile_seed()


def test_threaded_tiles_match_full_render(monkeypatch):
    from spektrafilm import simulate
    from spektrafilm_lr_bridge import params_map, tiled
    from spektrafilm_lr_bridge.render import RENDER_DEFAULTS

    y, x = np.mgrid[0:300, 0:420] / 300
    img = np.dstack([0.05 + 0.3 * x, 0.05 + 0.3 * y, 0.1 + 0.1 * np.sin(20 * x)])
    img[140:150, 200:210] = 20.0

    def params(grain=False):
        p = params_map.build_params({"film": "kodak_portra_400", "overrides": {
            "film_render.grain.active": grain,
            "film_render.grain.micro_structure": [0.0, 0.0],
            "print_render.glare.active": False}}, RENDER_DEFAULTS)
        p.io.input_color_space = "ProPhoto RGB"
        p.io.input_cctf_decoding = False
        return p

    monkeypatch.setattr(tiled, "MIN_CORE", 32)
    monkeypatch.setattr(tiled, "node_side", lambda room, label: 140)
    monkeypatch.setenv(tiled.TILE_THREADS_ENV, "4")

    reference = simulate(img.copy(), params())
    seen = []
    out = tiled.simulate_tiled([img.copy()], params(), 1.0,
                               progress=lambda fraction, text: seen.append(fraction))
    assert np.abs(out - reference).max() < 1e-4
    assert seen and seen[-1] == 1.0

    # With grain on (and the numba-RNG micro structure/glare off) two runs with the same
    # worker count must be identical: every tile gets a deterministic seed offset.
    first = tiled.simulate_tiled([img.copy()], params(grain=True), 1.0)
    second = tiled.simulate_tiled([img.copy()], params(grain=True), 1.0)
    assert np.array_equal(first, second)


def test_batch_workers_need_full_render_headroom(monkeypatch):
    from spektrafilm_lr_bridge import render as render_mod, tiled

    monkeypatch.delenv(render_mod.BATCH_WORKERS_ENV, raising=False)
    monkeypatch.setattr(render_mod, "_probe_input_size", lambda job: tuple(job["size"]))
    monkeypatch.setattr(tiled, "_cpu_count", lambda: 8)
    # Small images (below the tile-preference threshold) and a batch large enough to pay for
    # worker startup.
    jobs = [{"size": (400, 300), "params": {}} for _ in range(20)]
    assert render_mod._batch_worker_count(jobs, 5.0) == 3
    assert render_mod._batch_worker_count(jobs, 2.0) == 1
    monkeypatch.setenv(render_mod.BATCH_WORKERS_ENV, "2")
    assert render_mod._batch_worker_count(jobs, 3.0) == 2

    monkeypatch.delenv(render_mod.BATCH_WORKERS_ENV, raising=False)
    big = [{"size": (6000, 4000), "params": {}} for _ in range(2)]
    assert render_mod._batch_worker_count(big, 12.0) == 1
    # A job that would use tile threads already saturates the cores in one process.
    tiles = [{"size": (1500, 1000), "params": {}} for _ in range(2)]
    assert render_mod._batch_worker_count(tiles, 5.0) == 1


def _write_tiny_batch(tmp_path, count=2, missing=False):
    from spektrafilm.utils.io import save_image_oiio

    img = np.dstack([*np.meshgrid(np.linspace(0, 1, 48), np.linspace(0, 1, 32)),
                     np.full((32, 48), 0.4)])
    src = tmp_path / "in.tif"
    save_image_oiio(str(src), img, 16, color_space="ProPhoto RGB")
    jobs = []
    for i in range(count):
        jobs.append({
            "id": str(i), "input": str(src), "input_transform": "linear",
            "output": str(tmp_path / f"out{i}.tif"), "output_color_space": "sRGB",
            "params": {"film": "kodak_gold_200", "overrides": {
                "film_render.grain.active": False, "print_render.glare.active": False}},
        })
    if missing:
        jobs.append({"id": "missing", "input": str(tmp_path / "missing.tif"),
                     "output": str(tmp_path / "missing_out.tif"),
                     "params": {"film": "kodak_gold_200"}})
    spec = {"progress_file": str(tmp_path / "progress.json"),
            "cancel_file": str(tmp_path / "cancel.flag"),
            "result_file": str(tmp_path / "result.json"), "jobs": jobs}
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps(spec), encoding="utf-8")
    return spec, jobs_file


def test_pipeline_is_reused_between_jobs(tmp_path, monkeypatch):
    import spektrafilm.runtime.pipeline as upstream_pipeline
    from spektrafilm_lr_bridge import memory

    spec, jobs_file = _write_tiny_batch(tmp_path)
    monkeypatch.setenv(render.BATCH_WORKERS_ENV, "1")
    monkeypatch.setattr(memory, "budget_gb", lambda: 50.0)
    original = upstream_pipeline.SimulationPipeline
    created = []

    class CountingPipeline(original):
        def __init__(self, *args, **kwargs):
            created.append(1)
            super().__init__(*args, **kwargs)

    render._clear_pipeline_cache()
    monkeypatch.setattr(upstream_pipeline, "SimulationPipeline", CountingPipeline)
    try:
        assert cli.main(["render", "--jobs", str(jobs_file)]) == 0
    finally:
        render._clear_pipeline_cache()
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "ok" and all(r["ok"] for r in result["results"])
    assert len(created) == 1


def test_huge_spatial_margin_auto_downscales_to_fit(tmp_path, monkeypatch):
    from spektrafilm.utils.io import load_image_oiio, save_image_oiio
    from spektrafilm_lr_bridge import memory, tiled

    img = np.dstack([
        np.linspace(0, 1, 700, dtype=np.float64)[None, :].repeat(700, axis=0),
        np.linspace(0, 1, 700, dtype=np.float64)[:, None].repeat(700, axis=1),
        np.full((700, 700), 0.4),
    ])
    src = tmp_path / "in.tif"
    save_image_oiio(str(src), img, 16, color_space="ProPhoto RGB")
    monkeypatch.delenv(render.BATCH_SHARE_ENV, raising=False)
    monkeypatch.delenv(render.LARGE_EFFECT_POLICY_ENV, raising=False)
    # Simulate a filter whose PSF needs a margin far larger than the tile core.
    monkeypatch.setattr(tiled, "node_margins", lambda params, px, long_edge: {
        "filming.expose": 5000, "filming.develop": 5000, "printing.expose": 5000,
        "printing.develop": 5000, "scanning.scan_film": 5000, "scanning.scan_print": 5000,
    })
    job = {
        "input": str(src), "input_transform": "linear", "output": str(tmp_path / "auto.tif"),
        "output_color_space": "sRGB",
        "render_profile": "speed",
        "params": {"film": "kodak_gold_200", "overrides": {
            "film_render.grain.active": False, "print_render.glare.active": False}},
    }
    result = render.render_job(job, budget_gb=1.0)
    assert result["downscaled"]["percent"] < 100
    assert result["width"] < 700 and result["height"] < 700
    assert "tiled" not in result
    assert load_image_oiio(str(tmp_path / "auto.tif")).shape[:2] == (result["height"], result["width"])

    # The Quality profile keeps full resolution and accepts slow tiles.
    job["render_profile"] = "quality"
    job["output"] = str(tmp_path / "quality.tif")
    result = render.render_job(job, budget_gb=1.0)
    assert "downscaled" not in result
    assert result["width"] == 700 and result["tiled"]


def test_bridge_options_are_not_engine_params(monkeypatch):
    from spektrafilm_lr_bridge import params_map, render as render_mod

    params = params_map.build_params({
        "film": "kodak_portra_400",
        "advanced": "camera.auto_exposure = false\nbridge.render_profile = balanced",
    })
    assert params.camera.auto_exposure is False
    assert params_map.bridge_options({
        "advanced": "bridge.render_profile = balanced",
    }) == {"render_profile": "balanced"}
    assert params_map.bridge_options({
        "overrides": {"bridge.large_effect_policy": "auto"},
    }) == {"large_effect_policy": "auto"}

    monkeypatch.delenv(render_mod.LARGE_EFFECT_POLICY_ENV, raising=False)
    assert render_mod._job_render_profile({"params": {}}) == "balanced"
    assert render_mod._job_render_profile({
        "render_profile": "speed",
    }) == "speed"
    monkeypatch.setenv(render_mod.LARGE_EFFECT_POLICY_ENV, "tile")
    assert render_mod._job_render_profile({"params": {}}) == "quality"
    monkeypatch.setenv(render_mod.LARGE_EFFECT_POLICY_ENV, "auto")
    assert render_mod._job_render_profile({"params": {}}) == "speed"
    monkeypatch.setenv(render_mod.LARGE_EFFECT_POLICY_ENV, "balanced")
    assert render_mod._job_render_profile({"render_profile": "speed"}) == "speed"
    assert render_mod._job_render_profile({
        "render_profile": "speed",
        "params": {"advanced": "bridge.render_profile = quality"},
    }) == "quality"
    assert render_mod._job_render_profile({
        "params": {"advanced": "bridge.large_effect_policy = auto"},
    }) == "speed"
    assert render_mod._job_render_profile({
        "params": {"advanced": "bridge.large_effect_policy = tile"},
    }) == "quality"
    with pytest.raises(ValueError):
        render_mod._job_render_profile({
            "params": {"advanced": "bridge.render_profile = fastest"},
        })

    assert render_mod._large_effect_downscale("quality", 1.0, 0.4) is None
    assert render_mod._large_effect_downscale("speed", 1.0, 0.4) == 0.4
    assert render_mod._large_effect_downscale("balanced", 1.0, 0.4) is None
    assert render_mod._large_effect_downscale("balanced", 1.0, 0.6) == 0.6
    assert render_mod._large_effect_downscale("speed", 1.0, 1.0) is None


def test_batch_pool_renders_jobs_in_order(tmp_path, monkeypatch):
    from spektrafilm.utils.io import load_image_oiio

    spec, jobs_file = _write_tiny_batch(tmp_path, count=2, missing=True)
    monkeypatch.setenv(render.BATCH_WORKERS_ENV, "2")
    monkeypatch.setenv("SPEKTRAFILM_LR_MAX_MEMORY_GB", "5.0")
    assert cli.main(["render", "--jobs", str(jobs_file)]) == 2
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "partial"
    assert [r["index"] for r in result["results"]] == [0, 1, 2]
    assert [r["ok"] for r in result["results"]] == [True, True, False]
    assert load_image_oiio(str(tmp_path / "out0.tif")).shape[:2] == (32, 48)
    progress = json.loads(Path(spec["progress_file"]).read_text(encoding="utf-8"))
    assert progress["fraction"] == 1.0


def test_batch_pool_cancels_before_rendering(tmp_path, monkeypatch):
    spec, jobs_file = _write_tiny_batch(tmp_path)
    Path(spec["cancel_file"]).write_text("cancel", encoding="utf-8")
    monkeypatch.setenv(render.BATCH_WORKERS_ENV, "2")
    monkeypatch.setenv("SPEKTRAFILM_LR_MAX_MEMORY_GB", "5.0")
    assert cli.main(["render", "--jobs", str(jobs_file)]) == 0
    result = json.loads(Path(spec["result_file"]).read_text(encoding="utf-8"))
    assert result["status"] == "cancelled"

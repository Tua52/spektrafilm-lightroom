"""Tests for the Python-only support bundle helper."""
from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path


PLUGIN = Path(__file__).resolve().parents[1] / "spektrafilm.lrplugin"


def test_support_bundle_zip_contains_relative_files(tmp_path):
    source = tmp_path / "bundle"
    (source / "logs").mkdir(parents=True)
    (source / "info.txt").write_text("hello", encoding="utf-8")
    (source / "logs" / "setup.log").write_text("log line\n", encoding="utf-8")
    out = tmp_path / "out" / "spektrafilm-support.zip"
    subprocess.check_call([
        sys.executable, str(PLUGIN / "bridge" / "sfbundle.py"),
        "--dir", str(source), "--out", str(out),
    ])
    with zipfile.ZipFile(out) as archive:
        names = sorted(archive.namelist())
        assert names == ["info.txt", "logs/setup.log"]
        assert archive.read("logs/setup.log").decode("utf-8") == "log line\n"


def test_preview_zoom_view_crops_and_pans():
    import numpy as np

    from spektrafilm_lr_bridge.preview import zoom_view

    img = np.zeros((100, 100, 3), dtype=np.float32)
    img[..., 0] = np.arange(100, dtype=np.float32)[None, :]
    assert zoom_view(img, 1).shape == img.shape
    centre = zoom_view(img, 2.0, 0.5, 0.5)
    assert centre.shape[:2] == (50, 50)
    assert float(centre[0, 0, 0]) == 25
    assert float(centre[0, -1, 0]) == 74
    assert float(zoom_view(img, 2.0, 0.1, 0.5)[0, 0, 0]) == 0
    assert float(zoom_view(img, 2.0, 0.9, 0.5)[0, 0, 0]) == 50

    wide = np.zeros((100, 200, 3), dtype=np.float32)
    wide[..., 0] = np.arange(200, dtype=np.float32)[None, :]
    cropped = zoom_view(wide, 2.0, 0.5, 0.1)
    assert cropped.shape[:2] == (50, 100)
    assert float(cropped[0, 0, 0]) == 50


def test_preview_exif_orientation_matches_pillow():
    import numpy as np
    import pytest

    pytest.importorskip("PIL")
    from PIL import Image, ImageOps

    from spektrafilm_lr_bridge.preview import apply_exif_orientation

    base = np.arange(1, 7, dtype=np.uint8).reshape(2, 3)
    rgb = np.repeat(base[..., None], 3, axis=2)
    for orientation in range(1, 9):
        image = Image.fromarray(base)
        exif = image.getexif()
        exif[0x0112] = orientation
        expected = np.array(ImageOps.exif_transpose(image))
        result = apply_exif_orientation(rgb, orientation)
        assert result.shape[:2] == expected.shape
        assert np.array_equal(result[..., 0], expected), orientation


def test_preview_read_exif_orientation(tmp_path):
    import numpy as np
    import pytest

    pytest.importorskip("PIL")
    from PIL import Image

    from spektrafilm_lr_bridge.preview import read_exif_orientation

    image = Image.fromarray(np.zeros((4, 6, 3), dtype=np.uint8))
    exif = image.getexif()
    exif[0x0112] = 6
    path = tmp_path / "thumb.jpg"
    image.save(path, exif=exif)
    assert read_exif_orientation(path) == 6


def test_preview_lightroom_orientation_mapping_and_rotation():
    import numpy as np

    from spektrafilm_lr_bridge.preview import exif_rotation_degrees, lr_orientation_exif, rotate_cw

    assert lr_orientation_exif("AB") == 1
    assert lr_orientation_exif("BC") == 6
    assert lr_orientation_exif("CD") == 3
    assert lr_orientation_exif("DA") == 8
    assert lr_orientation_exif("da") == 8
    assert lr_orientation_exif(None) is None
    assert exif_rotation_degrees(1) == 0
    assert exif_rotation_degrees(3) == 180
    assert exif_rotation_degrees(6) == 90
    assert exif_rotation_degrees(8) == 270

    base = np.array([[1, 2, 3], [4, 5, 6]])
    assert rotate_cw(base, 90).tolist() == [[4, 1], [5, 2], [6, 3]]
    assert rotate_cw(base, 180).tolist() == [[6, 5, 4], [3, 2, 1]]
    assert rotate_cw(base, 270).tolist() == [[3, 6], [2, 5], [1, 4]]
    assert rotate_cw(base, 360).tolist() == base.tolist()

"""Bake spektrafilm looks into Adobe Camera Raw / Lightroom creative profiles.

The profile is a "Look" preset carrying a 3D RGBTable (DNG SDK
``dng_rgb_table``). Lightroom feeds the table with the already rendered
image (Adobe Standard + default tone curve) in ProPhoto primaries with
Adobe's gamma 1.8 encoding. Each table node is undone back to scene-linear,
run through spektrafilm with spatial and stochastic effects disabled, and
re-encoded. Recipe after ThomasHMD/SpektraLR.
"""
from __future__ import annotations

import hashlib
import os
import struct
import uuid
import zlib
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape, quoteattr

import numpy as np

from . import color, params_map

ENCODE_TABLE = ("0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
                ".-:+=^!/*?`'|()[]{}@%$#")
_DECODE = {c: i for i, c in enumerate(ENCODE_TABLE)}

PRIMARIES = {"sRGB": 0, "Adobe": 1, "ProPhoto": 2, "P3": 3, "Rec2020": 4}
GAMMA = {"Linear": 0, "sRGB": 1, "1_8": 2, "2_2": 3, "Rec2020": 4}
GAMUT = {"clip": 0, "extend": 1}

# ProPhoto (D50) relative luminance weights.
PROPHOTO_Y = np.array([0.2880402, 0.7118741, 0.0000857])


# ---------------------------------------------------------------- codec

def nop_values(n: int) -> np.ndarray:
    i = np.arange(n, dtype=np.int64)
    return (i * 0xFFFF + (n >> 1)) // (n - 1)


def identity_samples(n: int) -> np.ndarray:
    nop = nop_values(n)
    r, g, b = np.meshgrid(nop, nop, nop, indexing="ij")
    return np.stack([r, g, b], axis=-1).astype(np.uint16)


def table_stream(samples: np.ndarray, primaries: int = 2, gamma: int = 2, gamut: int = 0,
                 min_amount: float = 0.0, max_amount: float = 2.0) -> bytes:
    """Serialize a [n,n,n,3] uint16 table (indexed r,g,b) like ``dng_rgb_table::PutStream``."""
    n = samples.shape[0]
    if samples.shape != (n, n, n, 3) or not 2 <= n <= 32:
        raise ValueError(f"bad table shape {samples.shape}")
    delta = (samples.astype(np.int64) - identity_samples(n).astype(np.int64)) & 0xFFFF
    out = struct.pack("<IIII", 1, 1, 3, n)
    out += delta.astype("<u2").tobytes(order="C")
    out += struct.pack("<IIIdd", primaries, gamma, gamut, min_amount, max_amount)
    return out


def encode_blob(raw: bytes) -> str:
    data = struct.pack("<I", len(raw)) + zlib.compress(raw)
    out = []
    remaining = len(data)
    pos = 0
    while remaining:
        chunk = data[pos:pos + 4]
        pos += 4
        x = int.from_bytes(chunk.ljust(4, b"\0"), "little")
        for k in range(min(4, remaining) + 1):
            out.append(ENCODE_TABLE[x % 85])
            x //= 85
        remaining -= min(4, remaining)
    return "".join(out)


def decode_blob(text: str) -> bytes:
    data = bytearray()
    for start in range(0, len(text), 5):
        group = text[start:start + 5]
        x = 0
        for k, ch in enumerate(group):
            x += _DECODE[ch] * 85 ** k
        data += x.to_bytes(4, "little")[:len(group) - 1]
    size = struct.unpack("<I", bytes(data[:4]))[0]
    raw = zlib.decompress(bytes(data[4:]))
    if len(raw) != size:
        raise ValueError("RGBTable size mismatch")
    return raw


def decode_table(raw: bytes) -> dict[str, Any]:
    kind, version, dims, n = struct.unpack_from("<IIII", raw, 0)
    if (kind, version, dims) != (1, 1, 3):
        raise ValueError("not a 3D RGBTable")
    count = n * n * n * 3
    delta = np.frombuffer(raw, dtype="<u2", count=count, offset=16).reshape(n, n, n, 3)
    samples = ((delta.astype(np.int64) + identity_samples(n)) & 0xFFFF).astype(np.uint16)
    primaries, gamma, gamut, mn, mx = struct.unpack_from("<IIIdd", raw, 16 + count * 2)
    return {"samples": samples, "primaries": primaries, "gamma": gamma, "gamut": gamut,
            "min_amount": mn, "max_amount": mx}


def fingerprint(raw: bytes) -> str:
    return hashlib.md5(raw).hexdigest().upper()


# ---------------------------------------------------------------- baking

def _lut_params(spec: dict[str, Any]):
    params = params_map.build_params(spec)
    params.debug.deactivate_spatial_effects = True
    params.debug.deactivate_stochastic_effects = True
    params.debug.lut_mode = False
    params.camera.auto_exposure = False
    params.film_render.halation.boost_ev = 0.0
    params.scanner.white_correction = False
    params.scanner.black_correction = False
    params.scanner.unsharp_mask = (0.0, 0.0)
    params.io.upscale_factor = 1.0
    params.io.crop = False
    params.io.input_color_space = "ProPhoto RGB"
    params.io.input_cctf_decoding = False
    params.io.output_color_space = "ProPhoto RGB"
    params.io.output_cctf_encoding = False
    return params


def _simulate_flat(values: np.ndarray, params) -> np.ndarray:
    """Run spektrafilm on a list of RGB triplets (shape [..., 3])."""
    from spektrafilm import simulate

    flat = np.asarray(values, dtype=np.float64).reshape(-1, 3)
    count = flat.shape[0]
    width = int(np.ceil(np.sqrt(count)))
    height = int(np.ceil(count / width))
    img = np.zeros((height * width, 3))
    img[:count] = flat
    img[count:] = flat[-1]
    out = simulate(img.reshape(height, width, 3), params)
    return np.asarray(out, dtype=np.float64).reshape(-1, 3)[:count].reshape(np.shape(values))


def calibrate(params, match_mid_gray: bool = True) -> tuple[float, float, float]:
    """Neutral exposure ramp: paper white scale and (optionally) the input gain (EV) that
    renders scene 18.4 % gray at L*50 like Adobe's own rendering. Returns (scale, gain_ev, white_y)."""
    evs = np.linspace(-10.0, 12.0, 1024)
    ramp = np.repeat((0.184 * 2.0 ** evs)[:, None], 3, axis=1)
    ramp_y = _simulate_flat(ramp, params) @ PROPHOTO_Y
    white_idx = int(np.argmax(ramp_y))
    white_y = float(ramp_y[white_idx])
    if white_y <= 0:
        raise RuntimeError("simulation produced a black ramp; check the parameters")
    white_scale = 1.0 / white_y
    gain_ev = 0.0
    if match_mid_gray:
        y = np.maximum.accumulate(ramp_y[:white_idx + 1] * white_scale)
        target = color.MID_GRAY_Y
        if y[0] < target < y[-1]:
            gain_ev = float(np.interp(target, y, evs[:white_idx + 1]))
    return white_scale, gain_ev, white_y


def bake_table(spec: dict[str, Any], divisions: int = 32, curve: color.ToneCurve | None = None,
               match_mid_gray: bool = True, progress=None) -> tuple[np.ndarray, dict[str, Any]]:
    """Return ([n,n,n,3] uint16 samples, info) for a ProPhoto / gamma-1.8 RGBTable."""
    if curve is None:
        curve = color.ToneCurve(color.load_acr3_table())
    params = _lut_params(spec)
    if progress:
        progress(0.05, "Measuring paper white")
    white_scale, gain_ev, white_y = calibrate(params, match_mid_gray)

    nop = nop_values(divisions) / 65535.0
    r, g, b = np.meshgrid(nop, nop, nop, indexing="ij")
    grid = np.stack([r, g, b], axis=-1)
    scene = color.adobe_rendered_to_scene(grid, curve) * 2.0 ** gain_ev
    if progress:
        progress(0.2, f"Simulating {divisions}^3 table nodes")
    out = _simulate_flat(scene, params) * white_scale
    encoded = color.gamma18_encode(np.clip(out, 0.0, 1.0))
    samples = np.clip(np.round(encoded * 65535.0), 0, 65535).astype(np.uint16)
    info = {"white_y": white_y, "gain_ev": gain_ev, "film": params.film.info.name,
            "divisions": divisions}
    return samples, info


# ---------------------------------------------------------------- XMP

def _alt(tag: str, text: str) -> str:
    return (f"   <crs:{tag}>\n    <rdf:Alt>\n     <rdf:li xml:lang=\"x-default\">{escape(text)}</rdf:li>\n"
            f"    </rdf:Alt>\n   </crs:{tag}>\n")


def profile_xmp(name: str, group: str, table_raw: bytes, description: str = "",
                copyright_: str = "", base_profile: str = "Adobe Standard",
                profile_uuid: str | None = None) -> str:
    fp = fingerprint(table_raw)
    attrs = {
        "PresetType": "Look",
        "Cluster": "",
        "UUID": profile_uuid or uuid.uuid4().hex.upper(),
        "SupportsAmount": "True",
        "SupportsColor": "True",
        "SupportsMonochrome": "False",
        "SupportsHighDynamicRange": "False",
        "SupportsNormalDynamicRange": "True",
        "SupportsSceneReferred": "True",
        "SupportsOutputReferred": "False",
        "RequiresRGBTables": "False",
        "CameraModelRestriction": "",
        "Copyright": copyright_,
        "ContactInfo": "",
        "Version": "18.0",
        "ProcessVersion": "15.4",
        "ConvertToGrayscale": "False",
        "CameraProfile": base_profile,
        "RGBTable": fp,
        f"Table_{fp}": encode_blob(table_raw),
        "HasSettings": "True",
    }
    attr_text = "\n".join(f"   crs:{k}={quoteattr(v)}" for k, v in attrs.items())
    return (
        "<x:xmpmeta xmlns:x=\"adobe:ns:meta/\" x:xmptk=\"spektrafilm-lr\">\n"
        " <rdf:RDF xmlns:rdf=\"http://www.w3.org/1999/02/22-rdf-syntax-ns#\">\n"
        "  <rdf:Description rdf:about=\"\"\n"
        "    xmlns:crs=\"http://ns.adobe.com/camera-raw-settings/1.0/\"\n"
        f"{attr_text}>\n"
        + _alt("Name", name) + _alt("ShortName", name[:64]) + _alt("SortName", name)
        + _alt("Group", group) + _alt("Description", description)
        + "  </rdf:Description>\n </rdf:RDF>\n</x:xmpmeta>\n"
    )


def default_install_dir(group: str) -> Path:
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home())) / "Adobe" / "CameraRaw" / "Settings"
    else:
        base = Path.home() / "Library" / "Application Support" / "Adobe" / "CameraRaw" / "Settings"
    return base / _safe_name(group)


def _safe_name(text: str) -> str:
    keep = "".join(c if c.isalnum() or c in " -_.()+" else "_" for c in text).strip()
    return keep or "spektrafilm"


def build_profile(spec: dict[str, Any], progress=None) -> dict[str, Any]:
    """spec: {"params": {...}, "name", "group", "output_dir", "divisions", "match_mid_gray",
    "curve_source", "identity"}"""
    divisions = int(spec.get("divisions", 32))
    name = spec.get("name") or "spektrafilm"
    group = spec.get("group") or "spektrafilm"
    out_dir = Path(spec.get("output_dir") or default_install_dir(group))
    if spec.get("identity"):
        samples, info = identity_samples(divisions), {"identity": True}
    else:
        curve = color.ToneCurve(color.load_acr3_table(spec.get("curve_source")))
        samples, info = bake_table(spec.get("params") or {}, divisions, curve,
                                   bool(spec.get("match_mid_gray", True)), progress)
    raw = table_stream(samples, PRIMARIES["ProPhoto"], GAMMA["1_8"], GAMUT["clip"], 0.0, 2.0)
    xmp = profile_xmp(
        name, group, raw,
        description=spec.get("description") or "Film simulation baked from spektrafilm "
        "(film modeling powered by spektrafilm). No grain/halation.",
        copyright_=spec.get("copyright") or "Profile data CC BY-SA 4.0, film modeling powered by spektrafilm",
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{_safe_name(name)}.xmp"
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(xmp, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    if progress:
        progress(1.0, "Done")
    return {"path": str(path), "fingerprint": fingerprint(raw), **info}


__all__ = ["build_profile", "bake_table", "table_stream", "encode_blob", "decode_blob",
           "decode_table", "profile_xmp", "fingerprint"]

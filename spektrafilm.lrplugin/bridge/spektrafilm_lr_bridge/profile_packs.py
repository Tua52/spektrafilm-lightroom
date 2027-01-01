"""Profile packs bundled with the Lightroom plug-in.

A pack is a directory under ``spektrafilm.lrplugin/profile-packs`` with a
``manifest.json`` and profile JSON files in the spektrafilm ``Profile`` format.
The plug-in enables the bundled pack by default and exports the enabled pack ids
in ``SPEKTRAFILM_LR_PROFILE_PACKS`` (comma separated); switching it off exports an
empty value. Keeping the switch at the bridge boundary means packs never have to
be copied into the managed Python environment, and disabling a pack leaves the
installed engine untouched.

The bundled FLX Film Lab B&W profiles use the three-channel representation of
the pinned three-layer engine (one silver layer carried as three identical
channels), not the one-channel B&W schema of upstream's development branch.
Only the profiles accepted by :func:`load_profile` are used for rendering.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

ENV_VAR = "SPEKTRAFILM_LR_PROFILE_PACKS"
PACK_FORMAT = "spektrafilm-lr-profile-pack"
_PACK_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

_REQUIRED_DATA = (
    "wavelengths",
    "log_sensitivity",
    "channel_density",
    "base_density",
    "log_exposure",
    "density_curves",
)


class ProfilePackError(RuntimeError):
    """A configured profile pack is missing, malformed or incompatible."""


def plugin_root() -> Path:
    return Path(__file__).resolve().parents[2]


def packs_root() -> Path:
    return plugin_root() / "profile-packs"


def enabled_pack_ids() -> list[str]:
    raw = os.environ.get(ENV_VAR, "")
    ids: list[str] = []
    for part in raw.split(","):
        pack_id = part.strip()
        if not pack_id:
            continue
        if not _PACK_ID.fullmatch(pack_id):
            raise ProfilePackError(f"invalid profile pack id {pack_id!r} in {ENV_VAR}")
        if pack_id not in ids:
            ids.append(pack_id)
    return ids


def _pack_dir(pack_id: str) -> Path:
    root = packs_root().resolve()
    directory = (root / pack_id).resolve()
    if root not in directory.parents:
        raise ProfilePackError(f"profile pack {pack_id!r} resolves outside {root}")
    if not (directory / "manifest.json").is_file():
        raise ProfilePackError(f"profile pack {pack_id!r} is not installed ({directory})")
    return directory


def _manifest(pack_id: str) -> dict[str, Any]:
    directory = _pack_dir(pack_id)
    try:
        data = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ProfilePackError(f"profile pack {pack_id!r}: cannot read manifest: {exc}") from exc
    if not isinstance(data, dict) or data.get("format") != PACK_FORMAT:
        raise ProfilePackError(f"profile pack {pack_id!r}: unsupported manifest format")
    if data.get("id") != pack_id:
        raise ProfilePackError(f"profile pack {pack_id!r}: manifest id is {data.get('id')!r}")
    profiles = data.get("profiles")
    if not isinstance(profiles, list):
        raise ProfilePackError(f"profile pack {pack_id!r}: manifest has no profiles list")
    return data


def _enabled_entries() -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen: dict[str, str] = {}
    for pack_id in enabled_pack_ids():
        manifest = _manifest(pack_id)
        directory = _pack_dir(pack_id)
        for item in manifest["profiles"]:
            if not isinstance(item, dict):
                raise ProfilePackError(f"profile pack {pack_id!r}: malformed profile entry")
            relative = item.get("file")
            if not isinstance(relative, str) or not relative:
                raise ProfilePackError(f"profile pack {pack_id!r}: profile entry without a file")
            path = (directory / relative).resolve()
            if directory not in path.parents:
                raise ProfilePackError(
                    f"profile pack {pack_id!r}: profile path escapes the pack: {relative!r}")
            if not path.is_file():
                raise ProfilePackError(f"profile pack {pack_id!r}: missing profile file {relative!r}")
            stock = item.get("id") or path.stem
            if stock != path.stem:
                raise ProfilePackError(
                    f"profile pack {pack_id!r}: id {stock!r} does not match file {path.name!r}")
            if stock in seen:
                raise ProfilePackError(
                    f"profile {stock!r} appears in both {seen[stock]!r} and {pack_id!r}")
            seen[stock] = pack_id
            entries.append({
                "id": stock,
                "file": path,
                "pack": pack_id,
                "pack_name": manifest.get("name") or pack_id,
                "sha256": item.get("sha256"),
            })
    return entries


def enabled_profile_infos() -> list[dict[str, Any]]:
    """The light metadata the plug-in UI needs for every enabled pack profile."""
    out: list[dict[str, Any]] = []
    for entry in _enabled_entries():
        try:
            info = json.loads(entry["file"].read_text(encoding="utf-8")).get("info", {})
        except (OSError, ValueError) as exc:
            raise ProfilePackError(
                f"profile pack {entry['pack']!r}: cannot read {entry['file'].name}: {exc}") from exc
        out.append({
            "id": entry["id"],
            "name": info.get("name") or entry["id"],
            "type": info.get("type"),
            "support": info.get("support"),
            "stage": info.get("stage"),
            "use": info.get("use"),
            "channel_model": info.get("channel_model"),
            "target_print": info.get("target_print"),
            "pack": entry["pack"],
            "pack_name": entry["pack_name"],
        })
    return out


def _validate_render_profile(profile: Any, stock: str) -> None:
    """Check the data layout the pinned three-layer engine needs.

    The upstream main loader additionally requires a full-length
    ``midscale_neutral_density`` array. That field is not used by the render
    pipeline (only by a plotting helper) and the FLX B&W profiles leave it
    empty, so the pack loader validates the fields that are actually required
    and accepts an empty/absent optional midscale array.
    """
    data = profile.data
    missing = [name for name in _REQUIRED_DATA
               if getattr(data, name, None) is None or getattr(data, name).size == 0]
    if missing:
        raise ProfilePackError(f"profile pack profile {stock!r} is missing data: {missing}")
    n_wl = data.wavelengths.shape[0]
    if data.log_sensitivity.shape != (n_wl, 3):
        raise ProfilePackError(
            f"profile pack profile {stock!r}: log_sensitivity must be (wavelengths, 3), "
            f"got {data.log_sensitivity.shape}")
    if data.channel_density.shape != (n_wl, 3):
        raise ProfilePackError(
            f"profile pack profile {stock!r}: channel_density must be (wavelengths, 3), "
            f"got {data.channel_density.shape}")
    if data.base_density.shape != (n_wl,):
        raise ProfilePackError(
            f"profile pack profile {stock!r}: base_density must be (wavelengths,), "
            f"got {data.base_density.shape}")
    if data.density_curves.ndim != 2 or data.density_curves.shape[1] != 3:
        raise ProfilePackError(
            f"profile pack profile {stock!r}: density_curves must have three channels, "
            f"got {data.density_curves.shape}")
    if data.density_curves.shape[0] != data.log_exposure.shape[0]:
        raise ProfilePackError(
            f"profile pack profile {stock!r}: density_curves and log_exposure lengths differ")
    midscale = getattr(data, "midscale_neutral_density", None)
    if midscale is not None and midscale.size not in (0, n_wl):
        raise ProfilePackError(
            f"profile pack profile {stock!r}: midscale_neutral_density must be empty or "
            f"have {n_wl} entries")


def load_profile(stock: str) -> Any | None:
    """Load one enabled pack profile as a spektrafilm ``Profile``.

    Returns ``None`` when ``stock`` is not part of an enabled pack, so callers
    can fall back to the engine's built-in profiles. The engine is imported
    lazily so profile listing stays light.
    """
    entry = next((e for e in _enabled_entries() if e["id"] == stock), None)
    if entry is None:
        return None
    payload = entry["file"].read_bytes()
    expected = entry.get("sha256")
    if expected and hashlib.sha256(payload).hexdigest() != expected:
        raise ProfilePackError(
            f"profile pack {entry['pack']!r}: checksum mismatch for {entry['file'].name}")
    from spektrafilm.profiles.io import profile_from_dict

    try:
        profile = profile_from_dict(json.loads(payload.decode("utf-8")))
    except (TypeError, ValueError, KeyError) as exc:
        raise ProfilePackError(
            f"profile pack {entry['pack']!r}: cannot load {entry['file'].name}: {exc}") from exc
    _validate_render_profile(profile, stock)
    return profile

"""Map the plugin's JSON parameter spec onto spektrafilm ``RuntimePhotoParams``.

Spec format (all keys optional)::

    {
      "film": "kodak_portra_400",
      "print": "kodak_portra_endura",        # "" / null -> film's target print
      "overrides": {"camera.exposure_compensation_ev": 0.5, ...}
    }

Overrides are dotted paths into ``RuntimePhotoParams``. Only existing leaf
fields can be set; values are coerced to the type of the current default.

Keys starting with ``bridge.`` are not engine parameters: they are options for the
bridge itself (currently ``bridge.large_effect_policy``). ``build_params`` ignores them;
the render code reads them with :func:`bridge_options`.
"""
from __future__ import annotations

import dataclasses
import importlib.util
import json
from pathlib import Path
from typing import Any

from . import compute, profile_packs

DEFAULT_FILM = "kodak_portra_400"
DEFAULT_PRINT = "kodak_portra_endura"

_FORBIDDEN_ROOTS = {"film", "print", "taps"}
BRIDGE_PREFIX = "bridge."


class ParamError(ValueError):
    pass


def _profiles_dir() -> Path:
    spec = importlib.util.find_spec("spektrafilm")
    if spec is None or not spec.submodule_search_locations:
        raise ParamError("spektrafilm is not installed in this Python environment")
    return Path(list(spec.submodule_search_locations)[0]) / "data" / "profiles"


def list_profile_infos() -> list[dict[str, Any]]:
    """Read profile metadata straight from the JSON files (no heavy imports)."""
    out = []
    seen = set()
    for path in sorted(_profiles_dir().glob("*.json")):
        with path.open("r", encoding="utf-8") as fh:
            info = json.load(fh).get("info", {})
        seen.add(path.stem)
        out.append({
            "id": path.stem,
            "name": info.get("name") or path.stem,
            "type": info.get("type"),
            "support": info.get("support"),
            "stage": info.get("stage"),
            "use": info.get("use"),
            "channel_model": info.get("channel_model"),
            "target_print": info.get("target_print"),
        })
    # Enabled bundled packs follow the engine's built-in profiles. A pack entry
    # whose id is already built in is shadowed by the engine's own profile, so
    # adopting an official upstream stock later cannot create duplicates.
    for info in profile_packs.enabled_profile_infos():
        if info["id"] not in seen:
            out.append(info)
    return out


def split_profiles(infos: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    films = [p for p in infos if p["stage"] == "filming"]
    prints = [p for p in infos if p["stage"] == "printing"]
    return {"films": films, "prints": prints}


def resolve_print(film_id: str, print_id: str | None, infos: list[dict[str, Any]] | None = None) -> str:
    if print_id:
        return print_id
    infos = infos if infos is not None else list_profile_infos()
    for p in infos:
        if p["id"] == film_id and p.get("target_print"):
            return p["target_print"]
    return DEFAULT_PRINT


def _coerce(current: Any, value: Any, path: str) -> Any:
    if isinstance(current, bool):
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.lower() in {"true", "false", "1", "0", "yes", "no"}:
            return value.lower() in {"true", "1", "yes"}
        if isinstance(value, (int, float)) and value in (0, 1):
            return bool(value)
        raise ParamError(f"{path}: expected a boolean, got {value!r}")
    if isinstance(current, int):
        try:
            as_float = float(value)
        except (TypeError, ValueError):
            raise ParamError(f"{path}: expected an integer, got {value!r}") from None
        if not as_float.is_integer():
            raise ParamError(f"{path}: expected an integer, got {value!r}")
        return int(as_float)
    if isinstance(current, float):
        try:
            return float(value)
        except (TypeError, ValueError):
            raise ParamError(f"{path}: expected a number, got {value!r}") from None
    if isinstance(current, str) or current is None:
        if value is None or isinstance(value, str):
            return value
        raise ParamError(f"{path}: expected a string, got {value!r}")
    if isinstance(current, tuple):
        if not isinstance(value, (list, tuple)) or len(value) != len(current):
            raise ParamError(f"{path}: expected a list of {len(current)} values, got {value!r}")
        return tuple(_coerce(c, v, f"{path}[{i}]") for i, (c, v) in enumerate(zip(current, value)))
    raise ParamError(f"{path}: unsupported field type {type(current).__name__}")


def set_param(params: Any, path: str, value: Any) -> None:
    parts = path.split(".")
    if not path or parts[0] in _FORBIDDEN_ROOTS:
        raise ParamError(f"{path}: not an overridable parameter")
    obj = params
    for i, name in enumerate(parts):
        if not dataclasses.is_dataclass(obj):
            raise ParamError(f"{path}: '{'.'.join(parts[:i])}' is not a parameter group")
        field_names = {f.name for f in dataclasses.fields(obj)}
        if name not in field_names:
            raise ParamError(f"{path}: unknown parameter '{name}'")
        if i == len(parts) - 1:
            current = getattr(obj, name)
            if dataclasses.is_dataclass(current):
                raise ParamError(f"{path}: is a group, set its fields individually")
            setattr(obj, name, _coerce(current, value, path))
        else:
            obj = getattr(obj, name)


def parse_override_text(text: str) -> dict[str, Any]:
    """Parse the dialog's free-form "path = value" entries (one per line or separated by ';').

    Values are JSON (numbers, true/false, [lists], "strings") or bare strings.
    """
    result: dict[str, Any] = {}
    entries = [e for raw in (text or "").splitlines() for e in raw.split(";")]
    for lineno, raw in enumerate(entries, start=1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if "=" not in line:
            raise ParamError(f"entry {lineno}: expected 'path = value', got {raw.strip()!r}")
        key, val = (s.strip() for s in line.split("=", 1))
        try:
            result[key] = json.loads(val)
        except json.JSONDecodeError:
            result[key] = val
    return result


def bridge_options(spec: dict[str, Any]) -> dict[str, Any]:
    """Bridge-only options from ``overrides``/Advanced, without their ``bridge.`` prefix."""
    overrides = dict(spec.get("overrides") or {})
    overrides.update(parse_override_text(spec.get("advanced", "")))
    return {path[len(BRIDGE_PREFIX):]: value for path, value in overrides.items()
            if path.startswith(BRIDGE_PREFIX)}


def _builtin_profile_exists(stock: str) -> bool:
    return (_profiles_dir() / f"{stock}.json").is_file()


def _apply_profile_compat_defaults(params: Any) -> None:
    """Adapt the pinned main engine to the bundled three-channel B&W profiles.

    The FLX B&W profiles carry one silver layer as three identical channels, so
    the ordinary three-layer calculation handles them. Two main-engine defaults
    still need adjusting: their optional Hanatos adaptation arrays are empty,
    while the engine would enable the window by default, and the neutral-print
    filter database has no entries for silver stocks.
    """
    film_bw = bool(getattr(params.film, "is_bw", False))
    print_bw = bool(getattr(params.print, "is_bw", False))
    if film_bw:
        window = getattr(params.film.data, "hanatos2025_adaptation_window_params", None)
        if window is None or getattr(window, "size", 0) == 0:
            params.settings.apply_hanatos2025_adaptation_window = False
        surface = getattr(params.film.data, "hanatos2025_adaptation_surface_params", None)
        if surface is None or getattr(surface, "size", 0) == 0:
            params.settings.apply_hanatos2025_adaptation_surface = False
    if film_bw or print_bw:
        params.settings.neutral_print_filters_from_database = False


def build_params(spec: dict[str, Any], base: dict[str, Any] | None = None):
    """Build undigested ``RuntimePhotoParams`` from a plugin spec.

    ``base`` holds bridge-side defaults that the user's overrides and Advanced text may change.
    """
    from spektrafilm import init_params

    film = spec.get("film") or DEFAULT_FILM
    print_ = resolve_print(film, spec.get("print"))
    # Profiles from an enabled bundled pack are outside the engine's package
    # data. Load them through the pack registry and place the Profile objects
    # into the runtime parameters; built-in ids still go through init_params().
    pack_film = None if _builtin_profile_exists(film) else profile_packs.load_profile(film)
    pack_print = None if _builtin_profile_exists(print_) else profile_packs.load_profile(print_)
    film_ok = pack_film is not None or _builtin_profile_exists(film)
    print_ok = pack_print is not None or _builtin_profile_exists(print_)
    try:
        params = init_params(
            film_profile=film if pack_film is None else DEFAULT_FILM,
            print_profile=print_ if pack_print is None else DEFAULT_PRINT,
        )
    except FileNotFoundError as exc:
        missing = film if not film_ok else (print_ if not print_ok else film)
        raise ParamError(
            f"profile {missing!r} is not installed in the spektrafilm engine. "
            "If it comes from a bundled profile pack, enable that pack in "
            "Lightroom's File > Plug-in Manager > spektrafilm > Profile packs."
        ) from exc
    if pack_film is not None:
        params.film = pack_film
    if pack_print is not None:
        params.print = pack_print
    params.io.scan_film = bool(params.film.is_positive)
    _apply_profile_compat_defaults(params)

    overrides = dict(base or {})
    overrides.update(spec.get("overrides") or {})
    overrides.update(parse_override_text(spec.get("advanced", "")))
    overrides = {path: value for path, value in overrides.items()
                 if not path.startswith(BRIDGE_PREFIX)}
    for path, value in overrides.items():
        set_param(params, path, value)
    # The plug-in's GPU preference is only a default: an explicit
    # ``settings.compute_backend`` override above keeps the user's choice.
    compute.apply_defaults(params, set(overrides))
    return params

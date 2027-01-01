"""Command line entry point used by the Lightroom plugin.

    python sfbridge.py doctor        [--out result.json]
    python sfbridge.py list-profiles [--out profiles.json]
    python sfbridge.py list-params   [--film ID] [--out params.json]
    python sfbridge.py render        --jobs jobs.json [--curve dng_render.cpp]
    python sfbridge.py build-profile --spec spec.json
    python sfbridge.py sample-sheet  --spec spec.json [--curve dng_render.cpp]
    python sfbridge.py preview-serve --dir FOLDER [--curve dng_render.cpp]

Every command prints JSON to stdout and, with ``--out``, also writes it to a
file (Lightroom cannot capture stdout reliably on every platform).
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import platform
import sys
import time
import traceback
from typing import Any

from . import __version__, compute, params_map
from .engine import engine_info
from .protocol import Progress, read_json, write_json_atomic


def _emit(data: Any, out: str | None) -> None:
    if out:
        write_json_atomic(out, data)
    sys.stdout.write(json.dumps(data, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def cmd_doctor(args) -> int:
    info: dict[str, Any] = {"bridge_version": __version__, "python": sys.version.split()[0],
                            "executable": sys.executable, "platform": platform.platform()}
    engine = engine_info()
    info.update(engine)
    ok = engine.get("version") is not None and not engine.get("error")
    gpu = engine.get("compute") if isinstance(engine.get("compute"), dict) else {}
    # Setup uses this to decide whether to install the optional GPU extra.
    info["gpu_supported"] = bool(gpu.get("installable"))
    # "mlx" (macOS 15+ Apple Silicon) or "cuda12" (Windows x86_64 + NVIDIA).
    info["gpu_extra"] = gpu.get("extra")
    if engine.get("version"):
        # Legacy doctor keys used by older plugin builds.
        info["spektrafilm"] = engine["version"]
        info["spektrafilm_path"] = engine.get("path")
        info["spektrafilm_source"] = engine.get("source")
        info["spektrafilm_commit"] = engine.get("commit")
    if engine.get("error"):
        info["error"] = engine["error"]
    if ok:
        try:
            info["profiles"] = len(params_map.list_profile_infos())
        except Exception as exc:  # noqa: BLE001
            ok = False
            info["error"] = f"{type(exc).__name__}: {exc}"
    if ok and args.full:
        t0 = time.time()
        try:
            import numpy as np
            from spektrafilm import init_params, simulate

            simulate(np.full((16, 16, 3), 0.18), init_params())
            info["simulate_seconds"] = round(time.time() - t0, 2)
            if compute.requested() and gpu.get("available") and gpu.get("backend"):
                t_gpu = time.time()
                try:
                    params = init_params()
                    params.settings.compute_backend = gpu["backend"]
                    params.settings.gpu_precision = "float32"
                    simulate(np.full((16, 16, 3), 0.18), params)
                    info["gpu_simulate_seconds"] = round(time.time() - t_gpu, 2)
                except Exception as exc:  # noqa: BLE001 - reported, GPU stays optional
                    info["gpu_error"] = f"{type(exc).__name__}: {exc}"
        except Exception as exc:  # noqa: BLE001
            ok = False
            info["error"] = f"{type(exc).__name__}: {exc}"
    info["ok"] = ok
    _emit(info, args.out)
    return 0 if ok else 1


def cmd_list_profiles(args) -> int:
    infos = params_map.list_profile_infos()
    _emit({"ok": True, **params_map.split_profiles(infos)}, args.out)
    return 0


def _leaf_params(obj: Any, prefix: str = "") -> list[dict[str, Any]]:
    out = []
    for f in dataclasses.fields(obj):
        path = f"{prefix}{f.name}"
        if path.split(".")[0] in params_map._FORBIDDEN_ROOTS:
            continue
        value = getattr(obj, f.name)
        if dataclasses.is_dataclass(value):
            out.extend(_leaf_params(value, path + "."))
        else:
            out.append({"path": path, "default": list(value) if isinstance(value, tuple) else value,
                        "type": type(value).__name__})
    return out


def cmd_list_params(args) -> int:
    params = params_map.build_params({"film": args.film} if args.film else {})
    _emit({"ok": True, "params": _leaf_params(params)}, args.out)
    return 0


def cmd_render(args) -> int:
    from .render import run_jobs

    return run_jobs(args.jobs, args.curve)


def cmd_build_profile(args) -> int:
    from .adobe_profile import build_profile

    spec = read_json(args.spec)
    items = spec.get("profiles") or [spec]
    progress = Progress(spec.get("progress_file"), spec.get("cancel_file"), len(items))
    results, status = [], "ok"
    for i, item in enumerate(items):
        if progress.cancelled():
            status = "cancelled"
            break
        item = {**{k: v for k, v in spec.items() if k != "profiles"}, **item}
        label = item.get("name") or "profile"
        progress.update(i, f"Building {label} ({i + 1}/{len(items)})")
        try:
            res = build_profile(item, lambda f, m, i=i: progress.update(i + f, f"{label}: {m}"))
            results.append({"ok": True, "name": label, **res})
        except Exception as exc:  # noqa: BLE001
            status = "partial"
            results.append({"ok": False, "name": label, "error": f"{type(exc).__name__}: {exc}",
                            "trace": traceback.format_exc()})
    if status == "partial" and not any(r["ok"] for r in results):
        status = "failed"
    result = {"status": status, "results": results}
    if spec.get("result_file"):
        write_json_atomic(spec["result_file"], result)
    _emit(result, None)
    return {"ok": 0, "cancelled": 0, "partial": 2}.get(status, 1)


def cmd_sample_sheet(args) -> int:
    from .samples import generate

    spec = read_json(args.spec)
    result = generate(spec, args.curve)
    _emit(result, None)
    return {"ok": 0, "cancelled": 0, "partial": 2}.get(result.get("status"), 1)


def cmd_preview_serve(args) -> int:
    from .preview import serve

    return serve(args.dir, args.curve)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sfbridge", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor")
    p.add_argument("--full", action="store_true", help="also run a tiny simulation")
    p.add_argument("--out")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("list-profiles")
    p.add_argument("--out")
    p.set_defaults(func=cmd_list_profiles)

    p = sub.add_parser("list-params")
    p.add_argument("--film")
    p.add_argument("--out")
    p.set_defaults(func=cmd_list_params)

    p = sub.add_parser("render")
    p.add_argument("--jobs", required=True)
    p.add_argument("--curve", help="local dng_render.cpp for the ACR3 tone curve")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("build-profile")
    p.add_argument("--spec", required=True)
    p.set_defaults(func=cmd_build_profile)

    p = sub.add_parser("sample-sheet")
    p.add_argument("--spec", required=True)
    p.add_argument("--curve", help="local dng_render.cpp for the ACR3 tone curve")
    p.set_defaults(func=cmd_sample_sheet)

    p = sub.add_parser("preview-serve")
    p.add_argument("--dir", required=True)
    p.add_argument("--curve", help="local dng_render.cpp for the ACR3 tone curve")
    p.set_defaults(func=cmd_preview_serve)

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001
        _emit({"ok": False, "error": f"{type(exc).__name__}: {exc}",
               "trace": traceback.format_exc()}, getattr(args, "out", None))
        return 1

"""Choose the compute backend for bridge renders.

The pinned engine is the Apple-Silicon-capable fork of spektrafilm. Its optional
MLX backend (``settings.compute_backend = "mlx"`` with
``settings.gpu_precision = "float32"``) runs the pipeline on the Apple GPU through
Metal. The Lightroom runtime sets ``SPEKTRAFILM_LR_GPU=1`` when the plug-in
preference is on; the bridge only switches a render to the GPU when that opt-in
is present, the installed engine exposes the setting, and a GPU backend can
actually be initialized. Otherwise the reference CPU path is used unchanged.

An explicit ``settings.compute_backend`` in the dialog's Advanced field (or in a
job's overrides) always wins, so a single render can still be forced to the CPU.
"""
from __future__ import annotations

import dataclasses
import functools
import os
import platform
import re
import shutil
import subprocess

GPU_ENV = "SPEKTRAFILM_LR_GPU"
_OFF_VALUES = {"", "0", "false", "no", "off", "cpu", "none"}
CUDA_EXTRA = "cuda12"


def requested() -> bool:
    """True when the plug-in preference asked for GPU acceleration."""
    raw = os.environ.get(GPU_ENV)
    if raw is None:
        return False
    return str(raw).strip().lower() not in _OFF_VALUES


@functools.lru_cache(maxsize=1)
def engine_supported() -> bool:
    """True if the loaded engine exposes the compute-backend settings."""
    try:
        from spektrafilm.runtime.params_schema import SettingsParams

        return "compute_backend" in {f.name for f in dataclasses.fields(SettingsParams)}
    except Exception:  # noqa: BLE001 - an older engine is simply CPU-only
        return False


def _macos_can_install() -> bool:
    """Apple Silicon on macOS 15+; the locked MLX wheels require it."""
    if platform.system() != "Darwin" or platform.machine() != "arm64":
        return False
    try:
        return int(str(platform.mac_ver()[0]).split(".")[0]) >= 15
    except (TypeError, ValueError):
        return False


def _driver_reports_cuda12() -> bool:
    """Query the CUDA driver API for a 12.x-capable driver (no nvidia-smi needed)."""
    try:
        import ctypes

        lib = ctypes.WinDLL("nvcuda.dll")
        version = ctypes.c_int()
        if lib.cuDriverGetVersion(ctypes.byref(version)) != 0:
            return False
        return version.value >= 12000
    except Exception:  # noqa: BLE001 - not Windows, no driver, or no CUDA device
        return False


def _windows_nvidia_available() -> bool:
    """True when Windows has an NVIDIA driver that can run CUDA 12."""
    if platform.system() != "Windows":
        return False
    candidates = []
    found = shutil.which("nvidia-smi")
    if found:
        candidates.append(found)
    system_root = os.environ.get("SystemRoot") or r"C:\Windows"
    candidates.append(os.path.join(system_root, "System32", "nvidia-smi.exe"))
    candidates.append(r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe")
    for candidate in dict.fromkeys(candidates):
        if not candidate or not os.path.isfile(candidate):
            continue
        try:
            result = subprocess.run([candidate], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            continue
        if result.returncode != 0 or not (result.stdout or "").strip():
            continue
        match = re.search(r"CUDA Version:\s*(\d+)\.", result.stdout)
        if match is None or int(match.group(1)) >= 12:
            return True
    return _driver_reports_cuda12()


@functools.lru_cache(maxsize=1)
def install_extra() -> str | None:
    """Which optional GPU package Setup should install on this machine.

    ``mlx`` on macOS 15+ Apple Silicon, ``cuda12`` on Windows x86_64 with an
    NVIDIA driver able to run CUDA 12. Other platforms (and machines without an
    NVIDIA device) stay CPU-only; a manually installed CuPy is still detected at
    render time by the engine's own ``select_backend``.
    """
    if not engine_supported():
        return None
    if _macos_can_install():
        return "mlx"
    if platform.system() == "Windows" and platform.machine().lower() in {"amd64", "x86_64"}:
        if _windows_nvidia_available():
            return CUDA_EXTRA
    return None


def platform_can_install() -> bool:
    """True if Setup has a GPU extra to install on this engine/platform."""
    return install_extra() is not None


@functools.lru_cache(maxsize=1)
def detected_backend() -> str | None:
    """Ask the engine which GPU backend (MLX or CuPy) it can really use."""
    if not engine_supported():
        return None
    try:
        from spektrafilm.gpu.backend import select_backend

        backend = select_backend("auto", precision="float32")
    except Exception:  # noqa: BLE001 - missing optional dependency or no device
        return None
    if not getattr(backend, "supports_gpu", False):
        return None
    name = str(getattr(backend, "name", "") or "").strip().lower()
    return name or None


def available_backend() -> str | None:
    """The GPU backend to use for this process, or None for the CPU path."""
    if not requested():
        return None
    return detected_backend()


def clear_cache() -> None:
    """Forget cached engine/device probes (used by tests and diagnostics)."""
    engine_supported.cache_clear()
    detected_backend.cache_clear()
    install_extra.cache_clear()


def info() -> dict:
    """Compact compute status for doctor output and recipes."""
    backend = available_backend()
    supported = engine_supported()
    extra = install_extra()
    return {
        "requested": requested(),
        "engine_supported": supported,
        "installable": bool(supported and extra is not None),
        "extra": extra,
        "available": backend is not None,
        "backend": backend,
    }


def apply_defaults(params, explicit: set[str] | None = None) -> str | None:
    """Put the GPU settings on freshly built params unless the user chose a backend.

    ``explicit`` holds every dotted path that came from the caller's overrides or
    Advanced text. A user who wrote ``settings.compute_backend = cpu`` keeps the
    CPU path for that render.
    """
    explicit = explicit or set()
    settings = getattr(params, "settings", None)
    if settings is None or not hasattr(settings, "compute_backend"):
        return None
    if "settings.compute_backend" in explicit:
        return str(getattr(settings, "compute_backend", "cpu"))
    backend = available_backend()
    if not backend:
        return None
    settings.compute_backend = backend
    if "settings.gpu_precision" not in explicit and hasattr(settings, "gpu_precision"):
        settings.gpu_precision = "float32"
    return backend


def active(params) -> bool:
    """True when these params will run through a GPU backend."""
    settings = getattr(params, "settings", None)
    name = str(getattr(settings, "compute_backend", "cpu") or "cpu").strip().lower()
    if name in ("", "cpu", "numpy", "none", "off"):
        return False
    if name == "auto":
        return detected_backend() is not None
    return True


def backend_name(params) -> str:
    """The configured backend name for these params (``cpu`` when unsupported)."""
    settings = getattr(params, "settings", None)
    name = str(getattr(settings, "compute_backend", "cpu") or "cpu").strip().lower()
    return name or "cpu"

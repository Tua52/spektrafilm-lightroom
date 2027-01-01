"""Thread-safety shims for running spektrafilm pipeline nodes on tiles concurrently.

spektrafilm's pipeline is numerically vectorised, but parts of the reference engine keep
process-global state that makes concurrent ``node.run()`` calls unsafe:

* numba ``parallel=True`` kernels share the single workqueue threading layer, which aborts
  with "Concurrent access has been detected" when entered from several Python threads. The
  thread-safe TBB/OpenMP layers are not available on every platform (notably macOS arm64),
  so each parallel numba entry point used by the pipeline is wrapped in one process-wide
  lock. Inside the lock numba still uses its normal thread pool.
* the grain model reseeds the global :mod:`numpy.random` state. It is replaced by a small
  copy of the upstream particle model that draws from a per-call ``RandomState`` seeded with
  ``seed + tile_offset``, so tiles run concurrently and deterministically.
* ``colour-science`` toggles a module-global ``domain_range_scale`` in its context manager.
  That value leaks between threads and corrupts colour conversions, so the scale is made
  thread-local.

``install()`` patches the loaded engine modules once. It resolves every expected attribute
first and raises :class:`ThreadSafetyUnavailable` instead of half-patching, so the caller
can fall back to the serial tiling path.
"""
from __future__ import annotations

import contextlib
import functools
import importlib
import sys
import threading

import numpy as np

__all__ = [
    "ThreadSafetyUnavailable",
    "install",
    "is_installed",
    "set_tile_seed",
    "clear_tile_seed",
    "get_tile_seed",
]


class ThreadSafetyUnavailable(RuntimeError):
    """The installed spektrafilm engine does not have the internals these shims need."""


_LOCK = threading.RLock()
_install_lock = threading.Lock()
_tls = threading.local()
_installed = False

# (module, attribute) pairs: every parallel=True numba entry point reachable from the
# pipeline, patched where it is imported and called. The wrappers do not change the math;
# they only serialise entry into numba's single workqueue runtime.
_NUMBA_TARGETS = (
    ("spektrafilm.utils.spectral_upsampling", ("apply_lut_cubic_2d",)),
    ("spektrafilm.utils.lut", ("apply_lut_3d", "apply_lut_cubic_2d")),
    ("spektrafilm.model.density_curves", ("fast_interp",)),
    ("spektrafilm.model.diffusion", ("fast_gaussian_filter", "fast_exponential_filter", "boost_highlights")),
    ("spektrafilm.model.couplers", ("fast_gaussian_filter", "fast_exponential_filter")),
    ("spektrafilm.model.grain", ("fast_gaussian_filter", "fast_lognormal_from_mean_std", "fast_binomial", "fast_poisson")),
    ("spektrafilm.model.glare", ("fast_gaussian_filter", "fast_lognormal_from_mean_std")),
    ("spektrafilm.runtime.stages.filming", ("boost_highlights",)),
)

_orig_layer_particle_model = None
_grain_module = None
_orig_np_seed = None


def _locked(fn):
    """Wrap a callable so that only one thread at a time enters it (re-entrant)."""
    if getattr(fn, "_sf_locked", False):
        return fn

    @functools.wraps(fn)
    def wrapped(*args, **kwargs):
        with _LOCK:
            return fn(*args, **kwargs)

    wrapped._sf_locked = True
    return wrapped


def is_installed() -> bool:
    return _installed


def set_tile_seed(offset: int) -> None:
    """Seed offset for grain drawn by the current thread (one per tile)."""
    _tls.offset = int(offset) % (2 ** 32)


def clear_tile_seed() -> None:
    try:
        del _tls.offset
    except AttributeError:
        pass


def get_tile_seed() -> int:
    return int(getattr(_tls, "offset", 0))


def _seeded(seed=None):
    """Drop-in for numpy.random.seed that adds the current thread's tile offset."""
    if seed is None:
        return _orig_np_seed(None)
    return _orig_np_seed((int(seed) + get_tile_seed()) % (2 ** 32))


def _threadsafe_layer_particle_model(
    density,
    density_max=2.2,
    n_particles_per_pixel=10,
    grain_uniformity=0.98,
    seed=None,
    blur_particle=0.0,
    method="poisson_binomial",
    use_fast_stats=False,
    backend=None,
):
    """Upstream ``layer_particle_model`` with a private RNG per call.

    For the default Poisson-binomial path this is the same algorithm and the same random
    stream as ``numpy.random.seed(seed + tile_offset)`` followed by the scipy draws; the only
    difference is that the stream lives in a local ``RandomState`` instead of the global one.
    The experimental fast/gamma-beta paths fall back to the original implementation under the
    process-wide lock, with the global seed hook supplying the tile offset. A call that
    carries a GPU ``backend`` is delegated unchanged for the same reason: only the CPU tile
    path uses this shim, and the delegate keeps GPU kernels and their own seeding intact.
    """
    if backend is not None or use_fast_stats or method != "poisson_binomial":
        with _LOCK:
            kwargs = {}
            if backend is not None:
                kwargs["backend"] = backend
            return _orig_layer_particle_model(
                density,
                density_max=density_max,
                n_particles_per_pixel=n_particles_per_pixel,
                grain_uniformity=grain_uniformity,
                seed=seed,
                blur_particle=blur_particle,
                method=method,
                use_fast_stats=use_fast_stats,
                **kwargs,
            )

    if seed is not None:
        rng = np.random.RandomState((int(seed) + get_tile_seed()) % (2 ** 32))
    else:
        rng = np.random.RandomState()

    probability_of_development = np.clip(density / density_max, 1e-6, 1 - 1e-6)
    od_particle = density_max / n_particles_per_pixel
    saturation = 1 - probability_of_development * grain_uniformity * (1 - 1e-6)

    seeds = rng.poisson(n_particles_per_pixel / saturation)
    grain = rng.binomial(seeds, probability_of_development)
    grain = np.double(grain) * od_particle * saturation

    if blur_particle > 0:
        grain = _grain_module.fast_gaussian_filter(grain, blur_particle * np.sqrt(od_particle))
    return grain


# --------------------------------------------------------------------------- colour-science

_scale_local = threading.local()
_orig_scale_get = None
_orig_scale_set = None
_orig_scale_class = None


def _current_scale() -> str:
    return getattr(_scale_local, "scale", "reference")


def _thread_scale_get() -> str:
    return _current_scale()


def _validate_scale(scale) -> str:
    value = str(scale).lower()
    if value not in ("ignore", "reference", "1", "100"):
        raise ValueError(
            f'"{scale}" scale is invalid, it must be one of (\'ignore\', \'reference\', \'1\', \'100\')!'
        )
    return value


def _thread_scale_set(scale="reference") -> None:
    _scale_local.scale = _validate_scale(scale)


class _ThreadScale:
    """Stand-in for colour's module-global ``_DOMAIN_RANGE_SCALE``.

    colour's array helpers compare the global directly (``_DOMAIN_RANGE_SCALE == "1"``), so
    the replacement has to behave like the per-thread string for comparisons and hashing.
    """

    __slots__ = ()

    def __eq__(self, other):
        return _current_scale() == other

    def __ne__(self, other):
        return _current_scale() != other

    def __hash__(self):
        return hash(_current_scale())

    def __str__(self):
        return _current_scale()

    def __repr__(self):
        return repr(_current_scale())


class _DomainRangeScale(contextlib.ContextDecorator):
    """Thread-local replacement for ``colour.utilities.domain_range_scale``."""

    def __init__(self, scale="reference"):
        self.scale = _validate_scale(scale)
        self._previous = "reference"

    def __enter__(self):
        self._previous = _current_scale()
        _scale_local.scale = self.scale
        return self

    def __exit__(self, *exc):
        _scale_local.scale = self._previous
        return False


def _resolve_colour():
    try:
        import colour.utilities.array as colour_array
    except Exception as exc:  # noqa: BLE001
        raise ThreadSafetyUnavailable(f"colour.utilities.array unavailable: {exc}") from exc
    needed = ("get_domain_range_scale", "set_domain_range_scale", "domain_range_scale", "_DOMAIN_RANGE_SCALE")
    missing = [name for name in needed if not hasattr(colour_array, name)]
    if missing:
        raise ThreadSafetyUnavailable(
            "colour-science internals changed, missing: " + ", ".join(missing)
        )
    return colour_array


def _patch_colour(colour_array, orig_get, orig_set, orig_class) -> None:
    """Make colour's domain-range scale thread-local, including already-bound imports."""
    proxy = _ThreadScale()
    colour_array._DOMAIN_RANGE_SCALE = proxy
    colour_array.get_domain_range_scale = _thread_scale_get
    colour_array.set_domain_range_scale = _thread_scale_set
    colour_array.domain_range_scale = _DomainRangeScale
    # Modules that did ``from colour.utilities.array import domain_range_scale`` before the
    # patch hold the old objects; rebind those names too. Later imports get the patched
    # module attributes and need no rewriting.
    for name, module in list(sys.modules.items()):
        if module is None or not (name == "colour" or name.startswith("colour.")):
            continue
        try:
            items = list(vars(module).items())
        except TypeError:
            continue
        for attr, value in items:
            if value is orig_get:
                setattr(module, attr, _thread_scale_get)
            elif value is orig_set:
                setattr(module, attr, _thread_scale_set)
            elif value is orig_class:
                setattr(module, attr, _DomainRangeScale)


def _resolve_numba_targets():
    resolved = []
    for module_path, names in _NUMBA_TARGETS:
        try:
            module = importlib.import_module(module_path)
        except Exception as exc:  # noqa: BLE001
            raise ThreadSafetyUnavailable(f"{module_path} unavailable: {exc}") from exc
        for name in names:
            fn = getattr(module, name, None)
            if fn is None:
                raise ThreadSafetyUnavailable(f"{module_path}.{name} not found")
            if not getattr(fn, "_sf_locked", False):
                resolved.append((module, name, fn))
    try:
        grain = importlib.import_module("spektrafilm.model.grain")
    except Exception as exc:  # noqa: BLE001
        raise ThreadSafetyUnavailable(f"spektrafilm.model.grain unavailable: {exc}") from exc
    if not hasattr(grain, "layer_particle_model"):
        raise ThreadSafetyUnavailable("spektrafilm.model.grain.layer_particle_model not found")
    try:
        import numba  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        raise ThreadSafetyUnavailable(f"numba unavailable: {exc}") from exc
    return resolved, grain


def install() -> None:
    """Patch the upstream engine once; idempotent. Raises before changing anything if the
    installed engine or colour-science does not have the expected internals."""
    global _installed, _orig_layer_particle_model, _grain_module, _orig_np_seed
    global _orig_scale_get, _orig_scale_set, _orig_scale_class
    if _installed:
        return
    with _install_lock:
        if _installed:
            return
        resolved, grain = _resolve_numba_targets()
        colour_array = _resolve_colour()
        orig_get = colour_array.get_domain_range_scale
        orig_set = colour_array.set_domain_range_scale
        orig_class = colour_array.domain_range_scale
        if not isinstance(colour_array._DOMAIN_RANGE_SCALE, str):
            # Already patched by us (or someone else) -- treat as ready only if it is our proxy.
            if not isinstance(colour_array._DOMAIN_RANGE_SCALE, _ThreadScale):
                raise ThreadSafetyUnavailable("unexpected colour domain-range scale object")

        # --- apply ---
        for module, name, fn in resolved:
            setattr(module, name, _locked(fn))
        _orig_layer_particle_model = grain.layer_particle_model
        _grain_module = grain
        grain.layer_particle_model = _threadsafe_layer_particle_model
        _orig_np_seed = np.random.seed
        np.random.seed = _seeded
        _orig_scale_get, _orig_scale_set, _orig_scale_class = orig_get, orig_set, orig_class
        _patch_colour(colour_array, orig_get, orig_set, orig_class)
        _installed = True

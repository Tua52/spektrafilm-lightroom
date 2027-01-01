# Bundled spektrafilm engine

The plug-in ships a prebuilt, platform-independent engine wheel built from the
GPU-capable fork of spektrafilm. Setup installs this local wheel; it does not
download the engine from GitHub at runtime.

| | |
|---|---|
| Upstream project | [andreavolpato/spektrafilm](https://github.com/andreavolpato/spektrafilm) (Andrea Volpato, GPLv3) |
| Engine source | [21Z121Z1/spektrafilm](https://github.com/21Z121Z1/spektrafilm) commit `5d14af4e3b16b1fe282126943f03ac1d74d81c19` |
| Engine version | 0.3.4 |
| Wheel | `spektrafilm-0.3.4-py3-none-any.whl` |
| Wheel SHA256 | `5fb19fc4f1ec2e2220b7fe62bde498b6b68951e357bc2fb471f9174a919bba9e` |
| Build stamp | `spektrafilm/data/engine_build.json` inside the wheel (`engine-wheel.json` here mirrors it) |

The fork keeps the upstream CPU reference path and adds optional MLX/Metal (Apple
Silicon), CuPy/CUDA and Halide compute backends. Only the MLX extra is installed
automatically by this plug-in, and only on macOS 15+ Apple Silicon.

Rebuild the wheel from a checkout of the pinned commit with:

```powershell
python tools/build_engine_wheel.py --source-dir <checkout> --output-dir <out>
```

The engine code is GPLv3. Film/paper profile data are CC BY-SA 4.0; see
`SPEKTRAFILM_LICENSE.txt` in this folder and the licences inside the wheel.

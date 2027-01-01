#!/usr/bin/env python3
"""Zip a folder into a support bundle. Uses only the standard library.

This script is intentionally independent of the spektrafilm package so it still
works when the installed spektrafilm version is broken.
"""
from __future__ import annotations

import argparse
import os
import sys
import zipfile


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dir", required=True, help="folder to zip")
    parser.add_argument("--out", required=True, help="output .zip path")
    args = parser.parse_args(argv)
    root = os.path.abspath(args.dir)
    out = os.path.abspath(args.out)
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for dir_path, dir_names, file_names in os.walk(root):
            dir_names.sort()
            for name in sorted(file_names):
                if name == os.path.basename(out):
                    continue
                full = os.path.join(dir_path, name)
                relative = os.path.relpath(full, root).replace(os.sep, "/")
                archive.write(full, relative)
    return 0


if __name__ == "__main__":
    sys.exit(main())

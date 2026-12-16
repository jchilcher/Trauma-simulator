"""Zip the traumasim package and its data into web/py/traumasim.zip (spec 17.1).

Pure Python, no third-party deps. The web worker unpacks this zip into the Pyodide virtual
filesystem and imports traumasim from it, so the browser build is exactly the source tree.
Run from the repo root:  python tools/build_web.py
"""
from __future__ import annotations

import hashlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "py", "traumasim.zip")
INCLUDE = ("traumasim", "data", "schemas")
SKIP_DIRS = {"__pycache__", ".git", ".pytest_cache"}
SKIP_SUFFIX = (".pyc", ".pyo")


def _files() -> list:
    out = []
    for top in INCLUDE:
        base = os.path.join(ROOT, top)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
            for fn in sorted(filenames):
                if fn.endswith(SKIP_SUFFIX):
                    continue
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, ROOT)
                out.append((full, rel.replace(os.sep, "/")))
    return out


def build() -> str:
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    files = _files()
    # deterministic archive: sorted entries, fixed timestamps
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for full, arc in files:
            zi = zipfile.ZipInfo(arc, date_time=(1980, 1, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            with open(full, "rb") as f:
                z.writestr(zi, f.read())
    h = hashlib.sha256()
    with open(OUT, "rb") as f:
        h.update(f.read())
    size = os.path.getsize(OUT)
    print("wrote %s (%d files, %.1f KiB, sha256 %s)" % (
        os.path.relpath(OUT, ROOT), len(files), size / 1024.0, h.hexdigest()[:16]))
    return OUT


if __name__ == "__main__":
    sys.exit(0 if build() else 1)

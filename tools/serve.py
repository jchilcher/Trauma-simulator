#!/usr/bin/env python3
"""Static dev server for the web app, with correct MIME types.

Python's built-in ``python -m http.server`` can serve ``.mjs`` (and, on Windows, even ``.js``)
with a non-JavaScript MIME type, because it reads types from the OS (on Windows, the registry).
Browsers refuse to execute an ES module that is not served as JavaScript, so the app hangs at
"unpacking simulation" with ``NS_ERROR_CORRUPTED_CONTENT`` on ``pyodide.mjs``. This server forces
the right types for every file the app serves, so the web app loads on any OS.

    python tools/serve.py [port]        # default 8000

Open http://localhost:PORT on this computer, or http://<this-computer-LAN-IP>:PORT on a phone on
the same Wi-Fi. Ctrl+C to stop. (No build step; serves web/ straight from the source tree.)
"""
from __future__ import annotations

import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

# Extensions the app serves that must have an exact type (overrides whatever the OS reports).
MIME = {
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".wasm": "application/wasm",
    ".json": "application/json",
    ".zip": "application/zip",
    ".css": "text/css",
    ".html": "text/html",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".webmanifest": "application/manifest+json",
}


class Handler(SimpleHTTPRequestHandler):
    def guess_type(self, path):  # type: ignore[override]
        for ext, mime in MIME.items():
            if path.endswith(ext):
                return mime
        return super().guess_type(path)

    def end_headers(self):
        # Dev server: don't let the browser HTTP cache serve stale files between edits.
        # (The app's own service worker handles real offline caching.)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, fmt, *args):
        if "404" in (fmt % args):
            super().log_message(fmt, *args)


def main() -> int:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
    httpd = ThreadingHTTPServer(("0.0.0.0", port), partial(Handler, directory=root))
    print("TraumaSim web app — serving %s" % root)
    print("  on this computer:        http://localhost:%d" % port)
    print("  on a phone (same Wi-Fi): http://<this-computer-LAN-IP>:%d" % port)
    print("Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

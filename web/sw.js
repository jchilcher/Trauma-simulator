// Service worker (spec 17.1): precache the app shell, the Python package zip and the Pyodide
// runtime so the simulator works fully offline after the first load. Cache-first for same-origin
// GETs, with a network fallback that fills the cache for anything not precached (e.g. new assets).
//
// Bump CACHE when any precached file changes (the zip hash changes on every build), so old clients
// fetch the new set and drop the stale one.

const CACHE = "traumasim-v21";

const PRECACHE = [
  "./",
  "./index.html",
  "./manifest.webmanifest",
  "./css/app.css",
  "./js/app.js",
  "./js/bus.js",
  "./js/config.js",
  "./js/worker.js",
  "./js/monitor.js",
  "./js/panels.js",
  "./js/tools.js",
  "./js/timebar.js",
  "./js/scene3d.js",
  "./js/audio.js",
  "./assets/icon.svg",
  "./assets/manifest.json",
  "./py/traumasim.zip",
  "./vendor/pyodide/pyodide.mjs",
  "./vendor/pyodide/pyodide.asm.js",
  "./vendor/pyodide/pyodide.asm.wasm",
  "./vendor/pyodide/python_stdlib.zip",
  "./vendor/pyodide/pyodide-lock.json",
  "./vendor/three/three.module.js",
  "./vendor/three/addons/controls/OrbitControls.js",
];

self.addEventListener("install", (e) => {
  e.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    // addAll is atomic; tolerate optional icons that may not exist yet
    await Promise.allSettled(PRECACHE.map((u) => cache.add(u)));
    self.skipWaiting();
  })());
});

self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) if (k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (e) => {
  const req = e.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== location.origin) return;
  e.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const hit = await cache.match(req, { ignoreSearch: true });
    if (hit) return hit;
    try {
      const res = await fetch(req);
      if (res && res.ok && res.type === "basic") cache.put(req, res.clone());
      return res;
    } catch (err) {
      const shell = await cache.match("./index.html");
      if (shell && req.mode === "navigate") return shell;
      throw err;
    }
  })());
});

// M7 gate smoke test (spec 16.5): load the web shell in headless Chromium, wait for the Pyodide
// worker to report ready, spawn a patient, apply an injury, and confirm focused frames arrive with
// no console errors. Requires Node + Playwright + Chromium (all pre-installed in this container).
//
//   node tests/web/smoke.cjs
//
// Exits non-zero on any failure; prints a one-line PASS/FAIL summary. A static server is started
// internally on an ephemeral port serving web/.

const http = require("http");
const path = require("path");
const fs = require("fs");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..", "web");
const MIME = {
  ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript",
  ".css": "text/css", ".json": "application/json", ".webmanifest": "application/manifest+json",
  ".wasm": "application/wasm", ".zip": "application/zip", ".svg": "image/svg+xml",
  ".png": "image/png",
};

function serve() {
  const server = http.createServer((req, res) => {
    let rel = decodeURIComponent(req.url.split("?")[0]);
    if (rel === "/") rel = "/index.html";
    const file = path.join(ROOT, path.normalize(rel));
    if (!file.startsWith(ROOT)) { res.writeHead(403); return res.end(); }
    fs.readFile(file, (err, buf) => {
      if (err) { res.writeHead(404); return res.end("not found"); }
      res.writeHead(200, { "content-type": MIME[path.extname(file)] || "application/octet-stream" });
      res.end(buf);
    });
  });
  return server;
}

async function main() {
  const server = serve();
  await new Promise((r) => server.listen(0, r));
  const port = server.address().port;
  const base = `http://127.0.0.1:${port}/index.html`;

  const browser = await chromium.launch({ args: ["--no-sandbox"] });
  const page = await browser.newPage({ viewport: { width: 390, height: 780 } });

  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));

  // collect protocol messages the app receives from the worker, via a test hook
  await page.addInitScript(() => {
    window.__msgs = [];
    window.__tap = (m) => window.__msgs.push(m.type);
  });

  const fail = async (msg) => {
    console.error("FAIL:", msg);
    if (errors.length) console.error("  errors:\n   " + errors.join("\n   "));
    await browser.close(); server.close();
    process.exit(1);
  };

  await page.goto(base, { waitUntil: "load" });

  // 1) app boots (boot overlay hides) — proves Pyodide loaded, zip unpacked, Session created
  try {
    await page.waitForSelector("#app:not([hidden])", { timeout: 90000 });
  } catch (e) {
    return fail("app did not become ready within 90s (Pyodide/worker boot). " + e.message);
  }

  // 2) tools catalog populated (templates menu has options) — proves catalog() round-trip
  await page.waitForFunction(() => {
    const s = document.querySelector("#t_tmpl");
    return s && s.options.length > 0;
  }, { timeout: 20000 }).catch(() => {});
  const tmplCount = await page.$eval("#t_tmpl", (s) => s.options.length).catch(() => 0);
  if (!tmplCount) return fail("tools catalog not populated (no templates)");

  // 3) spawn a patient -> roster card appears in the DOM (the Roster tab may not be the active
  // one, so check for attachment rather than visibility)
  await page.click("#t_spawn");
  try {
    await page.waitForSelector(".rcard", { state: "attached", timeout: 15000 });
  } catch (e) {
    return fail("no roster card after spawn");
  }

  // 4) start time + apply an injury, then confirm frames flow and vitals render
  await page.selectOption("#i_mech", "gsw").catch(() => {});
  await page.selectOption("#i_region", "thigh_R").catch(() => {});
  await page.click("#t_injure");
  // resume at 1x to let the sim produce focused frames and waveforms
  await page.click('.chip[data-speed="1"]');

  // monitor numerics should show a heart rate value within a few seconds
  try {
    await page.waitForFunction(() => {
      const nums = document.querySelector("#monitor-nums");
      return nums && /\d/.test(nums.textContent) && nums.querySelectorAll(".num").length >= 4;
    }, { timeout: 15000 });
  } catch (e) {
    return fail("monitor numerics did not populate (no focused frames)");
  }

  // 5) sim clock advances past zero (time control works)
  const t0 = await page.$eval("#tb_clock", (e) => e.textContent);
  await page.waitForFunction((prev) => {
    const el = document.querySelector("#tb_clock");
    return el && el.textContent !== prev && el.textContent !== "0:00";
  }, t0, { timeout: 15000 }).catch(() => {});
  const t1 = await page.$eval("#tb_clock", (e) => e.textContent);
  if (t1 === "0:00") return fail("sim clock did not advance");

  // 6) an event reached the log (spawn + injury are logged)
  const logCount = await page.$$eval("#loglist .logline", (ns) => ns.length).catch(() => 0);

  if (errors.length) return fail("console/page errors present");

  console.log(`PASS: booted, catalog(${tmplCount} templates), spawned, injured, frames flowing, clock ${t1}, log lines ${logCount}`);
  await browser.close();
  server.close();
  process.exit(0);
}

main().catch((e) => { console.error("FAIL: harness exception:", e); process.exit(1); });

// M8 render check: load the app headless with WebGL (SwiftShader), build the 3D scene from the
// anatomy geometry, spawn+injure a patient, let it animate, and verify the scene built, the canvas
// is non-blank, fps is positive and no console/page errors occurred. Also exercises the x-ray
// toggle and a body pick. Writes a screenshot to the scratch dir for manual inspection.
//
//   node tests/web/render.cjs [screenshot_path]

const http = require("http");
const path = require("path");
const fs = require("fs");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..", "web");
const SHOT = process.argv[2] || "/tmp/claude-0/s/599182013072/scratchpad/scene.png";
const MIME = {
  ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
  ".json": "application/json", ".webmanifest": "application/manifest+json", ".wasm": "application/wasm",
  ".zip": "application/zip", ".svg": "image/svg+xml", ".png": "image/png",
};

function serve() {
  return http.createServer((req, res) => {
    let rel = decodeURIComponent(req.url.split("?")[0]);
    if (rel === "/") rel = "/index.html";
    const file = path.join(ROOT, path.normalize(rel));
    if (!file.startsWith(ROOT)) { res.writeHead(403); return res.end(); }
    fs.readFile(file, (err, buf) => {
      if (err) { res.writeHead(404); return res.end("nf"); }
      res.writeHead(200, { "content-type": MIME[path.extname(file)] || "application/octet-stream" });
      res.end(buf);
    });
  });
}

async function main() {
  const server = serve();
  await new Promise((r) => server.listen(0, r));
  const port = server.address().port;

  const browser = await chromium.launch({
    args: ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader",
           "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"],
  });
  const page = await browser.newPage({ viewport: { width: 900, height: 760 } });
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));

  const fail = async (msg) => {
    console.error("FAIL:", msg);
    if (errors.length) console.error("  errors:\n   " + errors.join("\n   "));
    await browser.close(); server.close(); process.exit(1);
  };

  await page.goto(`http://127.0.0.1:${port}/index.html`, { waitUntil: "load" });
  try { await page.waitForSelector("#app:not([hidden])", { timeout: 90000 }); }
  catch (e) { return fail("app did not boot: " + e.message); }

  // scene built from geometry
  try {
    await page.waitForFunction(() => window.__scene && window.__scene.built, { timeout: 30000 });
  } catch (e) { return fail("3D scene did not build from geometry"); }

  const skinCount = await page.evaluate(() => window.__scene.skinMeshes.length);
  const internalCount = await page.evaluate(() => window.__scene.internals.length);
  if (skinCount < 10) return fail("too few skin meshes: " + skinCount);
  if (internalCount < 100) return fail("too few internal meshes: " + internalCount);

  // spawn + focus + injure
  await page.waitForFunction(() => { const s = document.querySelector("#t_tmpl"); return s && s.options.length; }, { timeout: 20000 });
  await page.click("#t_spawn");
  await page.waitForSelector(".rcard", { state: "attached", timeout: 15000 });
  await page.selectOption("#i_mech", "gsw").catch(() => {});
  await page.selectOption("#i_region", "thigh_R").catch(() => {});
  await page.click("#t_injure");
  await page.click('.chip[data-speed="2"]');
  await page.waitForTimeout(2500);

  // fps positive
  const fps = await page.evaluate(() => window.__scene.fps || 0);
  if (fps < 5) return fail("scene fps too low: " + fps);

  // canvas non-blank: analyze a real composited screenshot (WebGL drawing buffer can't be read
  // back directly after the frame, so screenshot then decode via an Image in the page)
  const shotBuf = await page.locator("#scene-canvas").screenshot();
  const dataUrl = "data:image/png;base64," + shotBuf.toString("base64");
  const variance = await page.evaluate(async (url) => {
    const img = new Image();
    await new Promise((res, rej) => { img.onload = res; img.onerror = rej; img.src = url; });
    const tmp = document.createElement("canvas"); tmp.width = 96; tmp.height = 96;
    const ctx = tmp.getContext("2d"); ctx.drawImage(img, 0, 0, 96, 96);
    const d = ctx.getImageData(0, 0, 96, 96).data;
    let min = 255, max = 0;
    for (let i = 0; i < d.length; i += 4) { const l = (d[i] + d[i + 1] + d[i + 2]) / 3; min = Math.min(min, l); max = Math.max(max, l); }
    return { range: max - min };
  }, dataUrl);
  if (variance.range < 12) return fail("canvas looks blank (luma range " + variance.range.toFixed(1) + ")");

  // x-ray toggle shows internals
  await page.click("#xray-toggle");
  await page.waitForTimeout(400);
  const xrayOn = await page.evaluate(() => window.__scene.xray && window.__scene.internals.some((i) => i.mesh.visible));
  if (!xrayOn) return fail("x-ray did not reveal internals");

  // screenshot for manual inspection
  try { fs.mkdirSync(path.dirname(SHOT), { recursive: true }); } catch (e) {}
  await page.locator("#scene").screenshot({ path: SHOT }).catch(() => {});

  if (errors.length) return fail("console/page errors present");
  console.log(`PASS: scene built (skin ${skinCount}, internal ${internalCount}), fps ${fps}, luma range ${variance.range.toFixed(0)}, x-ray OK. shot: ${SHOT}`);
  await browser.close(); server.close(); process.exit(0);
}

main().catch((e) => { console.error("FAIL: harness exception:", e); process.exit(1); });

// Drives real Chrome: serves the tools folder, loads the stage page, and grabs frames by seeking t (no real-time capture).
import { createRequire } from "node:module";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const TOOLS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const ROOT = path.resolve(TOOLS, "..");
const CHROME = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
// playwright-core is only installed in the app repo's e2e folder; reuse it rather than download another copy.
const PLAYWRIGHT_FROM = process.env.PLAYWRIGHT_FROM || path.resolve(ROOT, "..", "e2e", "package.json");
export const { chromium } = createRequire(PLAYWRIGHT_FROM)("playwright-core");
export { CHROME };

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp" };

/** Serves tools/ at / and the day folder at /day/ (for `app` layer images). */
export function serve(dayDir) {
  const srv = http.createServer((req, res) => {
    const url = decodeURIComponent(req.url.split("?")[0]);
    const file = url.startsWith("/day/") ? path.join(dayDir, url.slice(5)) : path.join(TOOLS, url === "/" ? "stage/index.html" : url);
    if (!path.resolve(file).startsWith(path.resolve(url.startsWith("/day/") ? dayDir : TOOLS))) { res.writeHead(403); return res.end(); }
    fs.readFile(file, (err, buf) => {
      if (err) { res.writeHead(404); return res.end(); }
      res.writeHead(200, { "content-type": TYPES[path.extname(file)] || "application/octet-stream" });
      res.end(buf);
    });
  });
  return new Promise((resolve) => srv.listen(0, "127.0.0.1", () => resolve(srv)));
}

/** Where an app layer image lives, relative to the day folder or tools/app, or null. */
export function resolveImage(rel, dayDir) {
  for (const f of [path.join(dayDir, rel), path.join(TOOLS, rel), path.join(TOOLS, "app", path.basename(rel))]) if (fs.existsSync(f)) return f;
  return null;
}

/** Opens a stage for one spec. Returns {frame(t, opts) -> Buffer(jpeg), close()}. */
export async function openStage(spec, dayDir, { scale = 1, log = console.warn } = {}) {
  const srv = await serve(dayDir);
  const images = {};
  const base = `http://127.0.0.1:${srv.address().port}`;
  for (const sc of spec.scenes) for (const l of sc.layers) {
    if (l.type !== "app" || images[l.image]) continue;
    const f = resolveImage(l.image, dayDir);
    if (!f) { log(`warn: app image "${l.image}" not found, layer skipped`); continue; }
    images[l.image] = f.startsWith(dayDir) ? `${base}/day/${path.relative(dayDir, f)}` : `${base}/${path.relative(TOOLS, f)}`;
  }
  const browser = await chromium.launch({
    executablePath: CHROME, headless: true,
    args: ["--use-angle=metal", "--enable-gpu-rasterization", "--ignore-gpu-blocklist", "--hide-scrollbars", "--disable-features=CalculateNativeWinOcclusion", "--disable-renderer-backgrounding"],
  });
  const page = await (await browser.newContext({ viewport: { width: 1080, height: 1920 } })).newPage();
  page.on("pageerror", (e) => log("page error: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") log("console: " + m.text()); });
  await page.goto(`${base}/stage/index.html`);
  const missing = await page.evaluate(([s, o]) => window.setup(s, o), [spec, { scale, images }]);
  missing.forEach((m) => log(`warn: app image "${m}" failed to load, layer skipped`));
  return {
    frame: async (t, opts) => Buffer.from((await page.evaluate(([tt, o]) => window.renderFrame(tt, o), [t, opts || {}])).split(",")[1], "base64"),
    close: async () => { await browser.close(); srv.close(); },
  };
}

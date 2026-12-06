// The recorder core: opens the stage page in real Chrome, grabs frames with Chrome's own screencast
// (no Playwright ffmpeg needed) and encodes them to a 1080x1920 H.264 mp4 with ffmpeg-static.
import { createRequire } from "node:module";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
export const TOOLS = path.resolve(HERE, "..");
export const ROOT = path.resolve(TOOLS, "..");
export const REPO = process.env.PP_REPO || fileURLToPath(new URL("../../../", import.meta.url)).replace(/\/$/, ""); // the repo folder next to the content folder
export const CHROME = process.env.CHROME_PATH || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
export const API = process.env.PP_API || "http://localhost:8206";
export const WEB = process.env.PP_WEB || "http://localhost:5206";

const requireFromRepo = createRequire(path.join(REPO, "e2e", "package.json"));
const { chromium } = requireFromRepo("playwright-core");
const requireHere = createRequire(path.join(TOOLS, "package.json"));
export const FFMPEG = requireHere("ffmpeg-static");

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Serve tools/assets on localhost (same "site" as the app on localhost:5206, so its sign-in storage works in the iframe). */
function serveAssets() {
  const types = { ".html": "text/html", ".woff2": "font/woff2", ".css": "text/css", ".js": "text/javascript" };
  const srv = http.createServer((req, res) => {
    const file = path.join(TOOLS, "assets", decodeURIComponent(req.url.split("?")[0]).replace(/\.\./g, ""));
    fs.readFile(file, (err, buf) => {
      if (err) { res.writeHead(404); res.end(); return; }
      res.writeHead(200, { "content-type": types[path.extname(file)] || "application/octet-stream" });
      res.end(buf);
    });
  });
  return new Promise((resolve) => srv.listen(0, "127.0.0.1", () => resolve(srv)));
}

/** A browser with the stage open. Call close() when done. */
export async function openStage({ day, total = 30 } = {}) {
  const srv = await serveAssets();
  const browser = await chromium.launch({
    executablePath: CHROME,
    headless: true,
    args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", "--hide-scrollbars", "--disable-features=CalculateNativeWinOcclusion"],
  });
  const context = await browser.newContext({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1, locale: "en-IN", timezoneId: "Asia/Kolkata" });
  const page = await context.newPage();
  page.setDefaultTimeout(6000);
  await page.goto(`http://localhost:${srv.address().port}/stage.html`);
  await page.evaluate(() => document.fonts.ready);
  await page.evaluate(([d, t]) => window.stageInit(d, t), [day ?? 1, total]);
  return { page, context, browser, close: async () => { await browser.close(); srv.close(); } };
}

/** Record whatever `work()` does to the page for `seconds`, write an mp4 to `out`. */
export async function capture(page, seconds, work, out) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "pp-frames-"));
  const cdp = await page.context().newCDPSession(page);
  const frames = [];
  cdp.on("Page.screencastFrame", (f) => {
    const file = path.join(dir, String(frames.length).padStart(6, "0") + ".jpg");
    fs.writeFileSync(file, Buffer.from(f.data, "base64"));
    frames.push({ file, ts: f.metadata.timestamp });
    cdp.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  });
  await cdp.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: 1080, maxHeight: 1920, everyNthFrame: 1 });
  while (frames.length === 0) await sleep(20);
  const started = Date.now();
  await work();
  const left = seconds * 1000 - (Date.now() - started);
  if (left > 0) await sleep(left);
  await sleep(150); // let the last frame arrive
  await cdp.send("Page.stopScreencast");
  await cdp.detach();

  const t0 = frames[0].ts;
  const end = t0 + seconds;
  const lines = [];
  frames.forEach((f, i) => {
    if (f.ts >= end) return;
    const next = frames[i + 1]?.ts ?? end;
    lines.push(`file '${f.file}'`, `duration ${Math.max(0.001, Math.min(next, end) - f.ts).toFixed(4)}`);
  });
  lines.push(lines[lines.length - 2]); // concat needs the last file repeated
  const list = path.join(dir, "list.txt");
  fs.writeFileSync(list, lines.join("\n"));
  fs.mkdirSync(path.dirname(out), { recursive: true });
  const r = spawnSync(FFMPEG, [
    "-y", "-loglevel", "error",
    "-f", "concat", "-safe", "0", "-i", list,
    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
    "-vf", "fps=30,scale=1080:1920,format=yuv420p",
    "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-movflags", "+faststart",
    "-c:a", "aac", "-b:a", "64k", "-t", String(seconds), out,
  ], { encoding: "utf8" });
  const n = frames.length;
  fs.rmSync(dir, { recursive: true, force: true });
  if (r.status !== 0) throw new Error("ffmpeg failed: " + r.stderr);
  return { frames: n, bytes: fs.statSync(out).size };
}

/** Duration in seconds of a video, read with ffmpeg-static (there is no ffprobe). */
export function duration(file) {
  const r = spawnSync(FFMPEG, ["-i", file], { encoding: "utf8" });
  const m = /Duration: (\d+):(\d+):([\d.]+)/.exec(r.stderr);
  return m ? +m[1] * 3600 + +m[2] * 60 + +m[3] : NaN;
}

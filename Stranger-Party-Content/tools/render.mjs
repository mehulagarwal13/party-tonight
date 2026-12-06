#!/usr/bin/env node
// node tools/render.mjs day-07 [--preview] [--workers 2] [--out file.mp4]   |   node tools/render.mjs --all
// Renders day-NN/spec.json to teaser.mp4 + cover.png (or a test spec .json to tools/test-out/).
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import { openStage, ROOT, TOOLS } from "./lib/engine.mjs";
import { validateSpec } from "./validate-spec.mjs";
import { renderAudio, writeWav } from "./lib/audio.mjs";

const FFMPEG = createRequire(import.meta.url)("ffmpeg-static");

function parseArgs(argv) {
  const o = { targets: [], workers: 1, preview: false, all: false, out: null, audioOnly: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--preview") o.preview = true;
    else if (a === "--all") o.all = true;
    else if (a === "--audio-only") o.audioOnly = true; // re-synthesise sound and remux, keep the existing video stream
    else if (a === "--workers") o.workers = Math.max(1, +argv[++i] || 1);
    else if (a === "--out") o.out = path.resolve(argv[++i]);
    else o.targets.push(a);
  }
  return o;
}

const ffmpeg = (args) => { const r = spawnSync(FFMPEG, ["-y", "-loglevel", "error", ...args], { encoding: "utf8" }); if (r.status !== 0) throw new Error("ffmpeg: " + r.stderr); };

/** Where a target's spec lives and where its outputs go. */
function locate(target, opts) {
  if (target.endsWith(".json")) {
    const file = path.resolve(target), name = path.basename(file, ".json");
    return { specFile: file, dayDir: path.dirname(file), mp4: opts.out || path.join(TOOLS, "test-out", `${name}${opts.preview ? "-preview" : ""}.mp4`), cover: path.join(TOOLS, "test-out", `${name}-cover.png`), name };
  }
  const dir = path.join(ROOT, path.basename(target));
  return { specFile: path.join(dir, "spec.json"), dayDir: dir, mp4: opts.out || path.join(dir, opts.preview ? "preview.mp4" : "teaser.mp4"), cover: path.join(dir, "cover.png"), name: path.basename(target) };
}

export async function renderDay(target, opts) {
  const t0 = Date.now();
  const loc = locate(target, opts);
  const spec = JSON.parse(fs.readFileSync(loc.specFile, "utf8"));
  const { errors, warnings } = validateSpec(spec, { dayDir: loc.dayDir });
  warnings.forEach((w) => console.warn(`  warn ${loc.name}: ${w}`));
  if (errors.length) throw new Error(`${loc.name} invalid:\n  ${errors.join("\n  ")}`);
  const fps = opts.preview ? 15 : spec.fps || 30, scale = opts.preview ? 0.5 : 1, n = Math.round(spec.durationSec * fps);
  const tmp = fs.mkdtempSync(path.join(os.tmpdir(), `sp-${loc.name}-`));
  fs.mkdirSync(path.dirname(loc.mp4), { recursive: true });

  const wavPath = path.join(tmp, "audio.wav");
  writeWav(wavPath, renderAudio(spec));

  if (opts.audioOnly) {
    const kept = path.join(tmp, "video-only.mp4");
    ffmpeg(["-i", loc.mp4, "-an", "-c:v", "copy", kept]);
    ffmpeg(["-i", kept, "-i", wavPath, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", loc.mp4]);
    fs.rmSync(tmp, { recursive: true, force: true });
    console.log(`${loc.name}: audio re-muxed`);
    return (Date.now() - t0) / 1000;
  }
  let done = 0, last = -1;
  const chunk = Math.ceil(n / opts.workers);
  await Promise.all(Array.from({ length: opts.workers }, async (_, w) => {
    const stage = await openStage(spec, loc.dayDir, { scale, log: (m) => console.warn(`  ${loc.name}: ${m}`) });
    try {
      for (let i = w * chunk; i < Math.min(n, (w + 1) * chunk); i++) {
        fs.writeFileSync(path.join(tmp, `f${String(i).padStart(5, "0")}.jpg`), await stage.frame(i / fps));
        const pct = Math.floor((++done / n) * 10);
        if (pct !== last) { last = pct; process.stdout.write(`  ${loc.name} ${pct * 10}% (${((Date.now() - t0) / 1000).toFixed(0)}s)\n`); }
      }
      if (w === 0 && !opts.preview) {
        const hook = Math.min(spec.meta?.hookSec ?? 2.5, 2.5);
        fs.writeFileSync(loc.cover, await stage.frame(Math.min(1.2, hook * 0.6), { cover: true, png: true }));
      }
    } finally { await stage.close(); }
  }));

  // JPEG frames are full-range; tag the mp4 as bt709 limited range so every player shows the same colours.
  ffmpeg(["-framerate", String(fps), "-i", path.join(tmp, "f%05d.jpg"), "-i", wavPath,
    "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
    "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M", "-profile:v", "high", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", loc.mp4]);
  fs.rmSync(tmp, { recursive: true, force: true });
  const secs = (Date.now() - t0) / 1000;
  console.log(`${loc.name}: ${path.relative(process.cwd(), loc.mp4)} ${(fs.statSync(loc.mp4).size / 1e6).toFixed(1)} MB in ${secs.toFixed(0)}s (${n} frames, ${opts.workers} worker${opts.workers > 1 ? "s" : ""})`);
  return secs;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const opts = parseArgs(process.argv.slice(2));
  const targets = opts.all ? fs.readdirSync(ROOT).filter((d) => /^day-\d\d$/.test(d) && fs.existsSync(path.join(ROOT, d, "spec.json"))).sort() : opts.targets;
  if (!targets.length) { console.error("usage: node tools/render.mjs day-07 [--preview] [--workers 2] [--out file.mp4] | --all"); process.exit(2); }
  let failed = 0;
  for (const t of targets) {
    try { await renderDay(t, opts); } catch (e) { failed++; console.error(`FAILED ${t}: ${e.message}`); }
  }
  process.exit(failed ? 1 : 0);
}

#!/usr/bin/env node
// Checks every day-NN/teaser.mp4 with ffmpeg: 1080x1920, 15-40 s, audio present and not silent, loudness, size, cover exists.
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";
import { createRequire } from "node:module";
import { ROOT } from "./lib/engine.mjs";
const FFMPEG = createRequire(import.meta.url)("ffmpeg-static");
const run = (args) => spawnSync(FFMPEG, ["-hide_banner", ...args], { encoding: "utf8" }).stderr;
const days = fs.readdirSync(ROOT).filter((d) => /^day-\d\d$/.test(d)).sort();
let bad = 0;
console.log("day     size   dur    res        audio  mean dB  max dB  LUFS   cover");
for (const d of days) {
  const f = path.join(ROOT, d, "teaser.mp4");
  if (!fs.existsSync(f)) { console.log(`${d}  MISSING`); bad++; continue; }
  const info = run(["-i", f]), dur = /Duration: (\d+):(\d+):([\d.]+)/.exec(info), secs = +dur[1] * 3600 + +dur[2] * 60 + +dur[3];
  const res = /Video:.*?(\d{3,4}x\d{3,4})/.exec(info)?.[1], audio = /Audio: aac/.test(info);
  const vd = run(["-i", f, "-af", "volumedetect", "-vn", "-f", "null", "-"]), mean = +/mean_volume: (-?[\d.]+)/.exec(vd)?.[1], max = +/max_volume: (-?[\d.]+)/.exec(vd)?.[1];
  const eb = run(["-i", f, "-af", "ebur128", "-vn", "-f", "null", "-"]), lufs = +[...eb.matchAll(/I:\s+(-?[\d.]+) LUFS/g)].pop()?.[1];
  const mb = fs.statSync(f).size / 1e6, cover = fs.existsSync(path.join(ROOT, d, "cover.png"));
  const ok = res === "1080x1920" && secs >= 15 && secs <= 40.5 && audio && mean > -40 && max < 0 && cover && mb < 80;
  if (!ok) bad++;
  console.log(`${d}  ${mb.toFixed(1).padStart(5)}MB ${secs.toFixed(1).padStart(5)}s ${res}  ${audio ? "yes" : "NO "}   ${String(mean).padStart(6)}  ${String(max).padStart(6)}  ${String(lufs).padStart(6)}  ${cover ? "yes" : "NO"} ${ok ? "" : "<-- CHECK"}`);
}
process.exit(bad ? 1 : 0);

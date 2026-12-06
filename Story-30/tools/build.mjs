// Builds day-NN/video.mp4 from day-NN/edit.json with ffmpeg only.
// Look: real app footage in a rounded phone on a dark light-pool backdrop (slow push), animated scenes only as blurred
// atmosphere under crisp type (never the flat vector art), film grain, vignette, a synthesized sound bed, end-card lockup.
// usage: node build.mjs 1 [2 3 ...] | --all
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { backdrop, disc, roundedMask, streak } from "./png.mjs";
import { HOME, parsePlan } from "./parse.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.dirname(HERE), CACHE = path.join(HERE, ".cache");
const FFMPEG = path.join(HOME, "Stranger-Party-Content/tools/node_modules/ffmpeg-static/ffmpeg");
const FONT = "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf";
const { renderAudio, writeWav } = await import(pathToFileURL(path.join(HOME, "Stranger-Party-Content/tools/lib/audio.mjs")).href);
fs.mkdirSync(CACHE, { recursive: true });

const BONE = "F4EFE6", AMBER = "FFB020", GHOST = "9AA0B8";
const CARD_CROP = { A: [1020, 900, 30, 400], B: [1080, 1240, 0, 165] }; // removes the old "DAY NN / 30" header
const PHONE = { w: 584, h: 1242, x: 248, y: 158 }; // the phone screen inside the old recordings
const STAGE = (d) => (d <= 7 ? "idea" : d <= 18 ? "build" : d <= 21 ? "test" : d <= 24 ? "community" : "launch");
const MOOD = { idea: ["mystery", 76, "Am"], build: ["playful", 100, "G"], test: ["warm", 88, "C"], community: ["warm", 84, "F"], launch: ["epic", 96, "Dm"] };

const run = (args) => { if (process.env.DBG) console.error(args.join(" ").slice(0,900)); const r = spawnSync(FFMPEG, ["-y", "-hide_banner", "-loglevel", "error", ...args], { encoding: "utf8" }); if (r.error || r.status !== 0) throw new Error(`exit ${r.status} ${r.signal || ""} ${String(r.error || r.stderr).slice(-1500)}`); };
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/'/g, "\u2019").replace(/:/g, "\\:").replace(/%/g, "\\%");

/** Wraps to lines that fit 900 px and returns drawtext filters, one per line (so every line is truly centred); lines land one after another. */
function type(text, { size, y, color = BONE, at = 0.25, rise = 26, bold = true, accent = false, stagger = 0.18 }) {
  const maxCh = Math.max(8, Math.floor(900 / (size * 0.5)));
  const words = text.split(" "), lines = []; let cur = "";
  for (const w of words) { if ((cur + " " + w).trim().length > maxCh && cur) { lines.push(cur); cur = w; } else cur = (cur + " " + w).trim(); }
  if (cur) lines.push(cur);
  const lh = Math.round(size * 1.18), top = y - ((lines.length - 1) * lh) / 2;
  return lines.map((l, i) => {
    const a = `min(1,max(0,(t-${(at + i * stagger).toFixed(2)})/0.3))`, c = accent && lines.length > 1 && i === lines.length - 1 ? AMBER : color;
    return `drawtext=fontfile='${FONT}':text='${esc(bold ? l.toUpperCase() : l)}':fontsize=${size}:fontcolor=0x${c}:x=(w-text_w)/2:y='${Math.round(top + i * lh)}+${rise}*(1-${a})':alpha='${a}':shadowcolor=black@0.6:shadowx=0:shadowy=5`;
  }).join(",");
}
const bigSize = (t) => (t.length <= 16 ? 112 : t.length <= 34 ? 92 : 76);

/** A moving backdrop (slow drift over an oversized light-pool image). */
const drift = (i, v) => `[${i}:v]crop=1080:1920:x='108+70*sin(t*0.5+${v})':y='192+45*cos(t*0.4+${v})'`;

/** Atmosphere for type-only scenes: a dark, heavily blurred copy of real app footage (warm, organic movement) with a light streak sweeping through. */
function atmosphere(day, idx, D, files) {
  const src = path.join(HOME, "Project-Party-Content", `day-${String(((day * 3 + idx * 7) % 30) + 1).padStart(2, "0")}`, "video.mp4");
  const ins = ["-ss", String(2 + ((idx * 3 + day) % 8)), "-t", String(D), "-i", src, "-loop", "1", "-framerate", "30", "-t", String(D), "-i", files.streak];
  const g = `[0:v]fps=30,scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,gblur=sigma=70,eq=brightness=-0.05:contrast=1.5,format=gbrp,curves=r='0/0.04 1/0.30':g='0/0.04 1/0.13':b='0/0.10 1/0.13',format=yuv420p[a];[1:v]format=rgba,colorchannelmixer=aa=0.55[s];[a][s]overlay=x='-1500+(1080+1500)*(t/${D})':y=740:format=auto`;
  return { ins, g };
}

function segment(day, idx, s, outFile, files) {
  const D = +(s.t1 - s.t0).toFixed(3), v = day + idx;
  const bgIn = ["-loop", "1", "-framerate", "30", "-t", String(D), "-i", files.bg(day)];
  const fade = `fade=t=in:st=0:d=0.12:color=0x0B0B14`;
  const out = ["-t", String(D), "-r", "30", "-c:v", "libx264", "-crf", "17", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-an", outFile];
  const usable = (s.kind === "app" || s.kind === "anim") && s.file && s.trim && fs.existsSync(s.file);
  const clip = () => { const L = s.trim[1] - s.trim[0], sf = Math.min(1.6, Math.max(0.6, D / L)); return { args: ["-ss", String(s.trim[0]), "-t", String(L), "-i", s.file], sf }; };
  const typeOnly = (text, extra = []) => { const at = atmosphere(day, idx, D, files); return { ins: at.ins, g: `${at.g}[o];[o]${[...extra, text && type(text, { size: bigSize(text), y: 900, accent: true }), fade].filter(Boolean).join(",")}` }; };
  let g, ins;

  if ((s.kind === "app" || s.kind === "anim") && !usable && s.kind === "app") { // unresolved app footage: say so on screen instead of faking it
    ({ ins, g } = typeOnly(s.text, [type("RECORD THE REAL APP HERE", { size: 54, y: 700, color: AMBER })]));
  } else if (s.kind === "app" && !s.card) {
    const { args, sf } = clip(), mask = files.mask("phone", PHONE.w, PHONE.h, 88);
    ins = [...bgIn, ...args, "-loop", "1", "-framerate", "30", "-t", String(D), "-i", mask];
    g = `${drift(0, v)}[b];[1:v]fps=30,setpts=(PTS-STARTPTS)*${sf.toFixed(3)},tpad=stop_mode=clone:stop_duration=6,crop=${PHONE.w}:${PHONE.h}:${PHONE.x}:${PHONE.y},format=yuva420p[c];[2:v]format=gray[m];[c][m]alphamerge,scale=w='trunc(${PHONE.w}*(1+0.035*t/${D})/2)*2':h=-2:eval=frame[p];[b][p]overlay=x='(W-w)/2':y='1000-h/2'[o];[o]${[type("SAMPLE DATA  -  IN DEVELOPMENT", { size: 26, y: 196, color: GHOST, rise: 0 }), s.text && type(s.text, { size: 62, y: 305 }), fade].filter(Boolean).join(",")}`;
  } else if (s.kind === "app") {
    const { args, sf } = clip(), [cw, ch, cx, cy] = CARD_CROP[s.card_variant], W = 960, H = Math.round(((W * ch) / cw) / 2) * 2, mask = files.mask("card", W, H, 46);
    ins = [...bgIn, ...args, "-loop", "1", "-framerate", "30", "-t", String(D), "-i", mask];
    g = `${drift(0, v)}[b];[1:v]fps=30,setpts=(PTS-STARTPTS)*${sf.toFixed(3)},tpad=stop_mode=clone:stop_duration=6,crop=${cw}:${ch}:${cx}:${cy},scale=${W}:${H},format=yuva420p[c];[2:v]format=gray[m];[c][m]alphamerge[p];[b][p]overlay=x=(W-w)/2:y=(H-h)/2+60[o];[o]${[s.text && type(s.text, { size: 62, y: 305 }), fade].filter(Boolean).join(",")}`;
  } else if (s.kind === "end") {
    const parts = s.text.split(/(?<=[.?!])\s+/).filter(Boolean), cta = parts.length > 1 ? parts.pop() : "", head = parts.join(" ");
    ins = [...bgIn, "-i", files.disc];
    g = `${drift(0, v)}[b];[b][1:v]overlay=x=450:y=770[o];[o]${[
      head && type(head, { size: 72, y: 500 }),
      cta && type(cta, { size: 64, y: 650, color: AMBER, at: 0.5 }),
      `drawtext=fontfile='${FONT}':text='?':fontsize=120:fontcolor=0x0B0B14:x=(w-text_w)/2:y=790`,
      type("STRANGER PARTY", { size: 84, y: 1030, at: 0.7, rise: 16 }),
      type("Strangers Today. Stories Tomorrow.", { size: 30, y: 1120, color: GHOST, at: 1.0, rise: 8, bold: false }),
      fade].filter(Boolean).join(",")}`;
  } else { // anim or text: type over atmosphere
    ({ ins, g } = typeOnly(s.text));
  }
  run([...ins, "-filter_complex", g, ...out]);
}

function build(day) {
  const e = parsePlan(day), dd = String(day).padStart(2, "0"), dir = path.join(ROOT, `day-${dd}`);
  e.scenes.forEach((s) => { s.card_variant = e.cards; });
  fs.writeFileSync(path.join(dir, "edit.json"), JSON.stringify(e, null, 1));
  const files = {
    bg: (d) => { const f = path.join(CACHE, `bg${d % 3}.png`); if (!fs.existsSync(f)) backdrop(f, d % 3, 1296, 2304); return f; },
    mask: (kind, w, h, r) => { const f = path.join(CACHE, `mask-${kind}-${w}x${h}.png`); if (!fs.existsSync(f)) roundedMask(f, w, h, r); return f; },
    disc: path.join(CACHE, "disc180.png"),
    streak: path.join(CACHE, "streak.png"),
  };
  if (!fs.existsSync(files.streak)) streak(files.streak);
  if (!fs.existsSync(files.disc)) disc(files.disc, 180);
  const bug = path.join(CACHE, "disc64.png"); if (!fs.existsSync(bug)) disc(bug, 64);
  const segs = e.scenes.map((s, i) => { const f = path.join(CACHE, `d${dd}-s${i}.mp4`); segment(day, i, s, f, files); return f; });
  const list = path.join(CACHE, `d${dd}.txt`); fs.writeFileSync(list, segs.map((f) => `file '${f}'`).join("\n"));
  const total = e.scenes.at(-1).t1, endAt = e.scenes.at(-1).t0, [mood, bpm, key] = MOOD[STAGE(day)];
  const sfx = [{ at: 0.2, name: "hit" }, ...e.scenes.slice(1).map((s, i) => ({ at: s.t0 - 0.05, name: i % 2 ? "slide" : "whoosh" })), { at: endAt + 0.7, name: "chime" }];
  const wav = path.join(CACHE, `d${dd}.wav`);
  writeWav(wav, renderAudio({ day, durationSec: total, audio: { mood, bpm, key, intensity: [[0, 0.25], [3, 0.4], [total * 0.55, 0.65], [endAt, 0.8], [total, 0.3]], sfx } }));
  const bugOn = `between(t,3,${endAt})`;
  run(["-f", "concat", "-safe", "0", "-i", list, "-i", wav, "-loop", "1", "-framerate", "30", "-t", String(total), "-i", bug, "-filter_complex",
    `[0:v]noise=alls=5:allf=t,vignette=angle=PI/5[v];[v][2:v]overlay=x=950:y=215:enable='${bugOn}'[w];[w]drawtext=fontfile='${FONT}':text='?':fontsize=44:fontcolor=0x0B0B14:x=950+(64-text_w)/2:y=215+8:enable='${bugOn}'[vv]`,
    "-map", "[vv]", "-map", "1:a", "-t", String(total), "-c:v", "libx264", "-crf", "21", "-maxrate", "9M", "-bufsize", "18M", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", path.join(dir, "video.mp4")]);
  console.log(`day ${day}: ${total}s -> day-${dd}/video.mp4`);
}

const arg = process.argv.slice(2), days = arg.includes("--all") ? Array.from({ length: 30 }, (_, i) => i + 1) : arg.map(Number).filter(Boolean);
for (const d of days) build(d);

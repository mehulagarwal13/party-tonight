// Renders Story-30 days 2+ in the Day 1 look: node render2.mjs <day> [--stills 1,5,9]
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL, fileURLToPath } from "node:url";
import { parsePlan, HOME } from "../parse.mjs";

const HERE = path.dirname(fileURLToPath(import.meta.url)), day = +process.argv[2], dd = String(day).padStart(2, "0");
const WORK = path.join(HERE, ".work", `d${dd}`), FFMPEG = path.join(HOME, "Stranger-Party-Content/tools/node_modules/ffmpeg-static/ffmpeg");
const { chromium } = createRequire(path.join(HOME, "e2e/package.json"))("playwright-core");
const { renderAudio, writeWav } = await import(pathToFileURL(path.join(HOME, "Stranger-Party-Content/tools/lib/audio.mjs")).href);
const ff = (a) => { const r = spawnSync(FFMPEG, ["-y", "-hide_banner", "-loglevel", "error", ...a], { encoding: "utf8" }); if (r.status !== 0) throw new Error(`ffmpeg ${r.status}: ${r.stderr.slice(-900)}`); };
const dur = (f) => { const r = spawnSync(FFMPEG, ["-hide_banner", "-i", f], { encoding: "utf8" }).stderr.match(/Duration: (\d+):(\d+):([\d.]+)/); return +r[1] * 3600 + +r[2] * 60 + +r[3]; };
fs.mkdirSync(path.join(WORK, "frames"), { recursive: true });

// 1. script: the plan's voiceover lines
const md = fs.readFileSync(path.join(HOME, `Story-30/day-${dd}/plan.md`), "utf8"), sec = (md.match(/^##\s*Voice.*?\n([\s\S]*?)(?=^##\s)/m) || [])[1] || "";
const clean = (s) => s.replace(/\*\*/g, "").replace(/\{\{APP_NAME\}\}/g, "Stranger Party").replace(/\s*\(.*?\)\s*/g, " ").replace(/\s+/g, " ").trim();
const raw = sec.split("\n").map((l) => (l.match(/^\s*\[(?:[A-Za-z]*\d*\s+)?\d+:\d+(?:[-–]\d+:\d+)?\]\s*(.*)/) || [])[1]).filter(Boolean).map(clean);
if (!raw.length || raw.some((l) => /\{\{|\[FILL/.test(l))) { console.log(`day ${day}: SKIPPED (needs real facts or a launch date)`); process.exit(0); }
const spoken = (l) => l.replace(/₹\s?(\d+)/g, "$1 rupees").replace(/\bIDEA\b/, "I D E A").replace(/%/g, " percent");
raw.forEach((l, i) => { const f = path.join(WORK, `vo${i + 1}`); if (!fs.existsSync(f + ".wav")) { spawnSync("say", ["-v", "Aman", "-r", "172", "-o", f + ".aiff", spoken(l)]); ff(["-i", f + ".aiff", "-ar", "44100", "-ac", "1", f + ".wav"]); } });
const GAP = 0.3, LEAD = 0.25; let at = LEAD;
const lines = raw.map((cap, i) => { const d = dur(path.join(WORK, `vo${i + 1}.wav`)), words = cap.split(" "), wt = words.map((w) => w.length + 2), sum = wt.reduce((a, b) => a + b, 0); let t = at;
  const ws = words.map((s, k) => { const w = { s, t0: t, t1: t + (d * 0.97 * wt[k]) / sum }; t = w.t1; return w; }); const ln = { start: at, end: at + d, d, words: ws }; at += d + GAP; return ln; });
const total = lines.at(-1).end + 1.4;

// 2. scenes from the plan's table, stretched to the real voice length
const plan = parsePlan(day), planEnd = plan.scenes.at(-1).t1, k = total / planEnd, CARD = { A: [1020, 900, 30, 400], B: [1080, 1240, 0, 165] }[plan.cards];
const usable = (s) => (s.kind === "app" || s.kind === "anim") && s.file && s.trim && fs.existsSync(s.file);
let head = 0; const motifs = [0, 1, 2, 3, 4].map((i) => (i + day) % 5);
const scenes = plan.scenes.map((s, i) => {
  const t0 = i === 0 ? 0 : s.t0 * k, t1 = i === plan.scenes.length - 1 ? total : s.t1 * k, base = { idx: i, t0, t1, text: s.text };
  if (i === plan.scenes.length - 1) { const m = s.text.match(/Comment\s+([A-Z]+)/i), headTxt = s.text.replace(/[^.?!]*Comment\s+[A-Za-z]+[^.?!]*[.?!]?/i, "").trim(); return { ...base, t0: Math.min(t0, total - 4.6), type: "end", cta: m ? `COMMENT  ${m[1].toUpperCase()}` : "", head: headTxt || "What do you think?" }; }
  if (s.kind === "app" && usable(s)) { const L = s.trim[1] - s.trim[0], sp = Math.min(1.6, Math.max(0.6, (t1 - t0) / L)); return { ...base, type: s.card ? "card" : "phone", speed: sp, src: s, cardH: Math.round((960 * CARD[1]) / CARD[0] / 2) * 2 }; }
  return { ...base, type: "head", motif: motifs[head++ % 5] };
});
const TL = { lines, total, scenes };
console.log(`day ${day}: ${scenes.map((s) => s.type[0]).join("")} ${total.toFixed(1)}s`);

// 3. frames for app scenes (extracted lazily per scene)
const extract = (s) => { const dir = path.join(WORK, `s${s.idx}`); fs.mkdirSync(dir, { recursive: true }); if (fs.readdirSync(dir).length < 5) {
  const vf = s.type === "phone" ? "fps=30,crop=584:1242:248:158" : `fps=30,crop=${CARD.join(":")},scale=960:${s.cardH}`; ff(["-ss", String(s.src.trim[0]), "-t", String(s.src.trim[1] - s.src.trim[0]), "-i", s.src.file, "-vf", vf, "-q:v", "3", path.join(dir, "%03d.jpg")]); }
  return fs.readdirSync(dir).sort().map((f) => pathToFileURL(path.join(dir, f)).href); };
const browser = await chromium.launch({ executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: true, args: ["--allow-file-access-from-files", "--hide-scrollbars"] });
const page = await (await browser.newContext({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 })).newPage();
await page.goto(pathToFileURL(path.join(HERE, "index2.html")).href);
await page.evaluate(() => Promise.all([document.fonts.load("900 40px Fraunces"), document.fonts.load("800 40px Inter"), document.fonts.load("600 40px Inter")]));
await page.evaluate((t) => { window.TL = t; }, TL);
let loaded = -1; const enter = async (s) => { if (s.idx === loaded) return; loaded = s.idx; await page.evaluate(() => window.clearApp2()); if (s.type === "phone" || s.type === "card") await page.evaluate((u) => window.loadApp2(u), extract(s)); };
const sceneAt = (t) => scenes.find((s) => t >= s.t0 && t < s.t1) || scenes.at(-1);

const sIdx = process.argv.indexOf("--stills");
if (sIdx > 0) { for (const t of process.argv[sIdx + 1].split(",").map(Number)) { await enter(sceneAt(t)); await page.evaluate((t) => window.render2(t, window.TL), t); fs.writeFileSync(path.join(WORK, `still-${t}.png`), await page.screenshot({ type: "png" })); } await browser.close(); console.log("stills ok"); process.exit(0); }
const N = Math.round(total * 30); fs.readdirSync(path.join(WORK, "frames")).forEach((f) => fs.unlinkSync(path.join(WORK, "frames", f)));
for (let f = 0; f < N; f++) { const t = f / 30; await enter(sceneAt(t)); await page.evaluate((t) => window.render2(t, window.TL), t); fs.writeFileSync(path.join(WORK, "frames", `${String(f).padStart(4, "0")}.jpg`), await page.screenshot({ type: "jpeg", quality: 92 })); }
await browser.close();

// 4. sound
const STAGE = day <= 7 ? ["mystery", 80, "Am"] : day <= 18 ? ["playful", 104, "C"] : day <= 21 ? ["warm", 90, "G"] : day <= 24 ? ["warm", 88, "F"] : ["epic", 96, "Dm"];
const sfx = [{ at: 0.1, name: "hit" }, ...scenes.slice(1).map((s) => ({ at: s.t0 - 0.05, name: "whoosh" })), ...scenes.filter((s) => s.type === "phone" || s.type === "card").map((s) => ({ at: s.t0 + 0.6, name: "pop" })), { at: scenes.at(-1).t0 + 1.2, name: "chime" }, { at: scenes.at(-1).t0 + 2.2, name: "hit" }];
writeWav(path.join(WORK, "music.wav"), renderAudio({ day, durationSec: total, audio: { mood: STAGE[0], bpm: STAGE[1], key: STAGE[2], intensity: [[0, 0.3], [total * 0.25, 0.5], [total * 0.6, 0.7], [total * 0.85, 0.9], [total, 0.4]], sfx } }));
const n = lines.length, voIn = lines.flatMap((_, i) => ["-i", path.join(WORK, `vo${i + 1}.wav`)]), delays = lines.map((l, i) => `[${i + 1}]adelay=${Math.round(l.start * 1000)}[a${i}]`).join(";");
const out = path.join(HOME, `Story-30/day-${dd}/video.mp4`); if (fs.existsSync(out) && !fs.existsSync(out.replace("video", "video-v1"))) fs.copyFileSync(out, out.replace("video", "video-v1"));
ff(["-framerate", "30", "-i", path.join(WORK, "frames/%04d.jpg"), ...voIn, "-i", path.join(WORK, "music.wav"), "-filter_complex",
  `${delays};${lines.map((_, i) => `[a${i}]`).join("")}amix=inputs=${n}:normalize=0,highpass=f=90,acompressor=threshold=-20dB:ratio=3:makeup=5,equalizer=f=3200:t=q:w=1:g=2,aecho=0.8:0.4:35:0.15,apad=whole_dur=${total}[vo];[vo]asplit[v1][v2];[${n + 1}]volume=0.55[m];[m][v1]sidechaincompress=threshold=0.03:ratio=9:attack=15:release=400[md];[md][v2]amix=inputs=2:normalize=0,loudnorm=I=-15:TP=-1.8:LRA=9[a]`,
  "-map", "0:v", "-map", "[a]", "-t", String(total), "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]);
console.log(`day ${day}: done ${out}`);

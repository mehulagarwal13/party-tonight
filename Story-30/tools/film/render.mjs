// Renders the Day 1 film: voiceover (macOS "say"), canvas frames from Chrome, synthesized music bed, sidechain-ducked mix.
// usage: node render.mjs --stills 1,6,12,18,23   (quick look)   |   node render.mjs   (full video -> ../../day-01/video.mp4)
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath, pathToFileURL } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url)), WORK = path.join(HERE, ".work"), HOME = path.resolve(HERE, "../../.."); // repo root
const FFMPEG = path.join(HOME, "Stranger-Party-Content/tools/node_modules/ffmpeg-static/ffmpeg");
const { chromium } = createRequire(path.join(HOME, "e2e/package.json"))("playwright-core");
const { renderAudio, writeWav } = await import(pathToFileURL(path.join(HOME, "Stranger-Party-Content/tools/lib/audio.mjs")).href);
const ff = (a) => { const r = spawnSync(FFMPEG, ["-y", "-hide_banner", "-loglevel", "error", ...a], { encoding: "utf8" }); if (r.status !== 0) throw new Error(`ffmpeg ${r.status}: ${r.stderr.slice(-1200)}`); };
const dur = (f) => { const r = spawnSync(FFMPEG, ["-hide_banner", "-i", f], { encoding: "utf8" }).stderr.match(/Duration: (\d+):(\d+):([\d.]+)/); return +r[1] * 3600 + +r[2] * 60 + +r[3]; };
fs.mkdirSync(path.join(WORK, "frames"), { recursive: true });

// 1. the script: [spoken text for the voice, caption text]
const LINES = [
  ["Nine p.m. Phone in hand. Hundreds of contacts. And nobody to call tonight.", "9 PM. Phone in hand. Hundreds of contacts. And nobody to call tonight."],
  ["Group chats say, let's meet up. Then nothing. Nobody ever makes the plan.", "Group chats say, let's meet up. Then nothing. Nobody ever makes the plan."],
  ["So we're building something different. Small parties. New people. A real reason to talk.", "So we're building something different. Small parties. New people. A real reason to talk."],
  ["Every guest is face verified. Your money is held until the party is done.", "Every guest is face verified. Your money is held until the party is done."],
  ["We're building it quietly, and we want your honest take. How do you like the idea? Comment, I D E A.", "We're building it quietly, and we want your honest take. How do you like the idea? Comment IDEA."],
];
const GAP = 0.3, LEAD = 0.25;
LINES.forEach(([say], i) => { const f = path.join(WORK, `vo${i + 1}`); if (!fs.existsSync(f + ".wav")) { spawnSync("say", ["-v", "Aman", "-r", "172", "-o", f + ".aiff", say]); ff(["-i", f + ".aiff", "-ar", "44100", "-ac", "1", f + ".wav"]); } });
let at = LEAD; const lines = LINES.map(([, cap], i) => {
  const d = dur(path.join(WORK, `vo${i + 1}.wav`)), words = cap.split(" "), wt = words.map((w) => w.length + 2 + (w === "IDEA." ? 5 : 0)), sum = wt.reduce((a, b) => a + b, 0); let t = at;
  const ws = words.map((s, k) => { const w = { s, t0: t, t1: t + (d * 0.97 * wt[k]) / sum }; t = w.t1; return w; });
  const ln = { start: at, end: at + d, d, words: ws }; at += d + GAP; return ln;
});
const end = lines[4].end + 1.4, cuts = [0, lines[1].start - 0.15, lines[2].start - 0.15, lines[3].start - 0.15, lines[4].start - 0.15];
const TL = { lines, total: end, scenes: ["A", "B", "C", "D", "E"].map((id, i) => ({ id, t0: cuts[i], t1: cuts[i + 1] ?? end })) };
console.log("timeline", TL.scenes.map((s) => `${s.id} ${s.t0.toFixed(1)}-${s.t1.toFixed(1)}`).join("  "), "total", end.toFixed(1));

// 2. app frames (the real recording, phone screen only), then the Chrome page
const AF = path.join(WORK, "app"); fs.mkdirSync(AF, { recursive: true });
if (fs.readdirSync(AF).length < 150) ff(["-ss", "12", "-t", "6", "-i", path.join(HOME, "Project-Party-Content/day-11/video.mp4"), "-vf", "fps=30,crop=584:1242:248:158", "-q:v", "3", path.join(AF, "%03d.jpg")]);
const appUrls = fs.readdirSync(AF).sort().map((f) => pathToFileURL(path.join(AF, f)).href);
const browser = await chromium.launch({ executablePath: "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", headless: true, args: ["--allow-file-access-from-files", "--hide-scrollbars"] });
const page = await (await browser.newContext({ viewport: { width: 1080, height: 1920 }, deviceScaleFactor: 1 })).newPage();
await page.goto(pathToFileURL(path.join(HERE, "index.html")).href); await page.evaluate(() => Promise.all([document.fonts.load("900 40px Fraunces"), document.fonts.load("800 40px Inter"), document.fonts.load("600 40px Inter")]));
await page.evaluate((u) => window.loadApp(u), appUrls); await page.evaluate((t) => { window.TL = t; }, TL);

const stills = process.argv.includes("--stills") ? process.argv[process.argv.indexOf("--stills") + 1].split(",").map(Number) : null;
if (stills) {
  for (const t of stills) { await page.evaluate((t) => window.render(t, window.TL), t); fs.writeFileSync(path.join(WORK, `still-${t}.png`), await page.screenshot({ type: "png" })); }
  await browser.close(); console.log("stills ok"); process.exit(0);
}
// 3. frames
const N = Math.round(end * 30); fs.readdirSync(path.join(WORK, "frames")).forEach((f) => fs.unlinkSync(path.join(WORK, "frames", f)));
for (let f = 0; f < N; f++) { await page.evaluate((t) => window.render(t, window.TL), f / 30); fs.writeFileSync(path.join(WORK, "frames", `${String(f).padStart(4, "0")}.jpg`), await page.screenshot({ type: "jpeg", quality: 93 })); if (f % 150 === 0) console.log("frame", f, "/", N); }
await browser.close();

// 4. sound: music bed + effects, voice chain, duck the music under the voice
const sfx = [{ at: 0.1, name: "hit" }, ...TL.scenes.slice(1).map((s) => ({ at: s.t0 - 0.05, name: "whoosh" })), { at: TL.scenes[1].t0 + 0.4, name: "pop" }, { at: TL.scenes[1].t0 + 1.2, name: "pop" }, { at: TL.scenes[1].t0 + 1.9, name: "pop" }, { at: TL.scenes[1].t0 + 2.5, name: "pop" }, { at: TL.scenes[3].t0 + 0.5, name: "chime" }, { at: TL.scenes[3].t0 + 2.3, name: "chime" }, { at: TL.scenes[4].t0 + 2.4, name: "hit" }, { at: TL.scenes[4].t0 + 1.2, name: "chime" }];
writeWav(path.join(WORK, "music.wav"), renderAudio({ day: 1, durationSec: end, audio: { mood: "playful", bpm: 104, key: "C", intensity: [[0, 0.3], [5, 0.5], [10, 0.6], [16, 0.75], [21, 0.9], [end, 0.4]], sfx } }));
const voIn = lines.flatMap((_, i) => ["-i", path.join(WORK, `vo${i + 1}.wav`)]), delays = lines.map((l, i) => `[${i + 1}]adelay=${Math.round(l.start * 1000)}[a${i}]`).join(";");
const out = path.join(HOME, "Story-30/day-01/video.mp4"); if (fs.existsSync(out) && !fs.existsSync(out.replace("video", "video-v1"))) fs.copyFileSync(out, out.replace("video", "video-v1"));
ff(["-framerate", "30", "-i", path.join(WORK, "frames/%04d.jpg"), ...voIn, "-i", path.join(WORK, "music.wav"), "-filter_complex",
  `${delays};${lines.map((_, i) => `[a${i}]`).join("")}amix=inputs=5:normalize=0,highpass=f=90,acompressor=threshold=-20dB:ratio=3:makeup=5,equalizer=f=3200:t=q:w=1:g=2,aecho=0.8:0.4:35:0.15,apad=whole_dur=${end}[vo];[vo]asplit[v1][v2];[6]volume=0.55[m];[m][v1]sidechaincompress=threshold=0.03:ratio=9:attack=15:release=400[md];[md][v2]amix=inputs=2:normalize=0,alimiter=limit=0.93[a]`,
  "-map", "0:v", "-map", "[a]", "-t", String(end), "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out]);
console.log("done", out);

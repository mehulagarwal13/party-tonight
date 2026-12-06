// Reads the scene table of each Story-30 day's plan.md into day-NN/edit.json (the builder's input).
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

export const HOME = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../.."); // the repo root: the three content folders sit in it
const ROOT = path.join(HOME, "Story-30");
const clean = (s) => s.replace(/\{\{APP_NAME\}\}/g, "Stranger Party").replace(/\*\*/g, "").replace(/`/g, "").replace(/^["'“”]+|["'“”]+$/g, "").replace(/\s+/g, " ").trim();
const abs = (p) => (p.startsWith("/") ? p : path.join(HOME, p.replace(/^\.\.\//, "")));

export function parsePlan(day) {
  const dir = path.join(ROOT, `day-${String(day).padStart(2, "0")}`);
  const md = fs.readFileSync(path.join(dir, "plan.md"), "utf8");
  const dd = (n) => String(+n).padStart(2, "0");
  const scenes = []; const last = {}; // last clip per family, because rows say "same file"
  for (const line of md.split("\n")) {
    const c = line.split("|").map((x) => x.trim());
    if (c.length < 5 || !/^\d+$/.test(c[1])) continue;
    const t = c[2].match(/([\d.]+)\s*[-–]\s*([\d.]+)/); if (!t) continue;
    const foot = c[3], raw = clean(c[4]).split(/\s\+\s|\s\(/)[0].trim(); // drops editor notes such as "+ a screen"
    const text = /^none/i.test(raw) ? "" : raw;
    const isAnim = /^ANIM/i.test(foot), isApp = !isAnim && (/^APP/i.test(foot) || /\bold d\d+/i.test(foot));
    const kind = /^END/i.test(foot) || /\b(end card|lockup)\b/i.test(foot) ? "end" : isAnim ? "anim" : isApp ? "app" : "text";
    const family = isAnim ? "anim" : "app";
    let file = (foot.match(/`([^`.][^`]*\.mp4)`/) || [])[1]; // skips abbreviated `.../x.mp4` mentions
    if (file) file = abs(file);
    else if (isApp && /\bold d(\d+)/i.test(foot)) file = path.join(HOME, "Project-Party-Content", `day-${dd(foot.match(/\bold d(\d+)/i)[1])}`, "video.mp4");
    else if (isAnim && /\bd(\d+)\b/i.test(foot)) file = path.join(HOME, "Stranger-Party-Content", `day-${dd(foot.match(/\bd(\d+)\b/i)[1])}`, "teaser.mp4");
    if (file) last[family] = file; else file = last[family];
    let tr = foot.match(/trim\s+([\d.]+)\s*[-–]\s*([\d.]+)/);
    tr = tr ? [+tr[1], +tr[2]] : null;
    if (isAnim && !tr) { // "d27 scene 2": that scene's span from the Stranger day's spec.json
      const m = foot.match(/\bd(\d+),?\s+scene\s+(\d+)/i);
      if (m) try { const sc = JSON.parse(fs.readFileSync(path.join(HOME, "Stranger-Party-Content", `day-${dd(m[1])}`, "spec.json"), "utf8")).scenes, s = sc[Math.min(+m[2], sc.length) - 1]; tr = [s.t0, s.t1]; } catch { /* unresolved */ }
    }
    scenes.push({ kind, t0: +t[1], t1: +t[2], text, file: kind === "app" || kind === "anim" ? file : null, trim: tr, card: kind === "app" && /CARD/i.test(foot) });
  }
  const title = (md.match(/^#\s*(.*)$/m) || [])[1] || `Day ${day}`;
  return { day, title: clean(title), cards: day <= 15 ? "A" : "B", scenes };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  for (let d = 1; d <= 30; d++) {
    const e = parsePlan(d), dir = path.join(ROOT, `day-${String(d).padStart(2, "0")}`);
    fs.writeFileSync(path.join(dir, "edit.json"), JSON.stringify(e, null, 1));
    const end = e.scenes.at(-1)?.t1, bad = e.scenes.filter((s) => (s.kind === "app" || s.kind === "anim") && (!s.file || !s.trim || !fs.existsSync(s.file)));
    console.log(`day ${d}: ${e.scenes.length} scenes, ${end}s`, bad.length ? `PROBLEM scenes ${bad.map((s) => s.t0).join(",")}` : "ok");
  }
}

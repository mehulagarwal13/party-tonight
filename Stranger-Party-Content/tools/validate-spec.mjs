#!/usr/bin/env node
// Validates day-NN/spec.json against brief/spec-format.md. Usage: node tools/validate-spec.mjs [day-07 ...]
// Errors fail the run (exit 1); warnings are style problems worth a look.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { VOCAB, SAFE, FLASH_CUT_TREATMENTS } from "./lib/vocab.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const EPS = 0.011;

/** Rows of brief/calendar.md as {day: {phase, treatment, sec}} so specs can be checked against the locked calendar. */
function readCalendar() {
  const out = {};
  const md = fs.readFileSync(path.join(ROOT, "brief", "calendar.md"), "utf8");
  for (const line of md.split("\n")) {
    const c = line.split("|").map((s) => s.trim());
    if (/^\d+$/.test(c[1] || "")) out[+c[1]] = { phase: c[2], title: c[3], treatment: c[5], sec: +c[7] };
  }
  return out;
}

const isNum = (v) => typeof v === "number" && Number.isFinite(v);
const inList = (v, list) => list.includes(v);

export function validateSpec(spec, { dayDir, calendar } = {}) {
  const errors = [];
  const warnings = [];
  const err = (m) => errors.push(m);
  const warn = (m) => warnings.push(m);

  if (!Number.isInteger(spec.day) || spec.day < 1 || spec.day > 30) err("day must be an integer 1-30");
  if (typeof spec.title !== "string" || !spec.title) err("title missing");
  if (typeof spec.phase !== "string" || !spec.phase) err("phase missing");
  if (!/^T(0[1-9]|[12]\d|30)$/.test(spec.treatment || "")) err(`treatment "${spec.treatment}" must be T01..T30`);
  if (!isNum(spec.durationSec) || spec.durationSec < 15 || spec.durationSec > 40) err(`durationSec ${spec.durationSec} must be 15-40`);
  if (spec.fps !== undefined && ![24, 25, 30, 60].includes(spec.fps)) err(`fps ${spec.fps} unsupported (use 30)`);
  const cal = calendar?.[spec.day];
  if (cal) {
    if (cal.treatment !== spec.treatment) err(`treatment ${spec.treatment} but calendar says ${cal.treatment} for day ${spec.day}`);
    if (cal.phase !== spec.phase) warn(`phase "${spec.phase}" but calendar says "${cal.phase}"`);
    if (isNum(spec.durationSec) && Math.abs(spec.durationSec - cal.sec) > 4) warn(`durationSec ${spec.durationSec} is far from calendar target ${cal.sec}`);
  }

  // audio
  const a = spec.audio;
  if (!a || typeof a !== "object") err("audio block missing");
  else {
    if (!inList(a.mood, VOCAB.moods)) err(`audio.mood "${a.mood}" not in ${VOCAB.moods.join("|")}`);
    if (!isNum(a.bpm) || a.bpm < 40 || a.bpm > 200) err(`audio.bpm ${a.bpm} must be 40-200`);
    if (!/^[A-G][#b]?m?$/.test(a.key || "")) err(`audio.key "${a.key}" must look like Am, C, F#m`);
    if (!Array.isArray(a.intensity) || a.intensity.length < 2) err("audio.intensity needs >= 2 [second, 0..1] points");
    else a.intensity.forEach((p, i) => {
      if (!Array.isArray(p) || !isNum(p[0]) || !isNum(p[1]) || p[1] < 0 || p[1] > 1) err(`audio.intensity[${i}] must be [second, 0..1]`);
      else if (isNum(spec.durationSec) && (p[0] < 0 || p[0] > spec.durationSec)) err(`audio.intensity[${i}] second ${p[0]} outside the video`);
    });
    if (!Array.isArray(a.sfx)) err("audio.sfx must be an array");
    else a.sfx.forEach((s, i) => {
      if (!inList(s?.name, VOCAB.sfx)) err(`audio.sfx[${i}].name "${s?.name}" not in vocabulary`);
      if (!isNum(s?.at) || s.at < 0 || s.at > spec.durationSec) err(`audio.sfx[${i}].at ${s?.at} outside the video`);
    });
  }

  // scenes
  const scenes = spec.scenes;
  if (!Array.isArray(scenes) || scenes.length < 5 || scenes.length > 9) err(`scenes must be an array of 5-9 (got ${Array.isArray(scenes) ? scenes.length : "none"})`);
  if (Array.isArray(scenes)) {
    const flashOk = FLASH_CUT_TREATMENTS.includes(spec.treatment);
    scenes.forEach((s, i) => {
      const w = `scene[${i}]`;
      if (!isNum(s.t0) || !isNum(s.t1)) return err(`${w} t0/t1 must be numbers`);
      if (i === 0 && Math.abs(s.t0) > EPS) err(`${w} must start at 0 (starts ${s.t0})`);
      if (i > 0 && isNum(scenes[i - 1].t1) && Math.abs(s.t0 - scenes[i - 1].t1) > EPS) err(`${w} t0 ${s.t0} is not contiguous with previous t1 ${scenes[i - 1].t1}`);
      if (s.t1 <= s.t0) err(`${w} t1 must be > t0`);
      else if (s.t1 - s.t0 < 0.6 - EPS && !flashOk) err(`${w} is ${(s.t1 - s.t0).toFixed(2)} s; scenes must be >= 0.6 s (only T12/T14 may flash-cut)`);
      if (s.transition !== undefined && !inList(s.transition, VOCAB.transition)) err(`${w}.transition "${s.transition}" not in ${VOCAB.transition.join("|")}`);
      if (typeof s.bg !== "string") warn(`${w}.bg missing (treatment default is used)`);
      if (!Array.isArray(s.layers)) return err(`${w}.layers must be an array`);
      s.layers.forEach((l, j) => validateLayer(l, `${w}.layers[${j}]`, s, dayDir, err, warn));
    });
    const last = scenes[scenes.length - 1];
    if (isNum(last?.t1) && Math.abs(last.t1 - spec.durationSec) > EPS) err(`last scene t1 ${last.t1} must equal durationSec ${spec.durationSec}`);
  }

  // end card + meta
  const e = spec.endCard;
  if (!e || typeof e !== "object") err("endCard missing");
  else {
    if (typeof e.cta !== "string" || !e.cta) err("endCard.cta missing");
    if (!isNum(e.t0) || e.t0 < 0 || e.t0 > spec.durationSec - 2) err(`endCard.t0 ${e.t0} must leave >= 2 s before durationSec ${spec.durationSec}`);
    else if (e.t0 > spec.durationSec - 3) warn(`endCard.t0 ${e.t0} leaves under 3 s for the lockup, tagline and CTA`);
    if (e.tagline !== true) warn("endCard.tagline should be true");
  }
  if (spec.meta && spec.meta.hookSec !== undefined && (!isNum(spec.meta.hookSec) || spec.meta.hookSec < 1 || spec.meta.hookSec > 3.5)) err("meta.hookSec must be 1-3.5");
  return { errors, warnings };
}

function validateLayer(l, w, scene, dayDir, err, warn) {
  if (!inList(l?.type, VOCAB.layerTypes)) return err(`${w}.type "${l?.type}" not in ${VOCAB.layerTypes.join("|")}`);
  if (!isNum(l.at) || !isNum(l.until)) return err(`${w} needs numeric at/until`);
  if (l.until <= l.at) err(`${w} until must be > at`);
  if (l.at < scene.t0 - EPS || l.until > scene.t1 + EPS) warn(`${w} (${l.at}-${l.until}) leaves its scene (${scene.t0}-${scene.t1}); times are absolute seconds`);
  if (l.type === "text") {
    if (typeof l.text !== "string" || !l.text.trim()) return err(`${w}.text missing`);
    if (l.anim !== undefined && !inList(l.anim, VOCAB.textAnim)) err(`${w}.anim "${l.anim}" not in ${VOCAB.textAnim.join("|")}`);
    if (l.size !== undefined && !inList(l.size, VOCAB.textSize)) err(`${w}.size "${l.size}" not in s|m|l|xl`);
    if (l.color !== undefined && !inList(l.color, VOCAB.textColor)) err(`${w}.color "${l.color}" not in ${VOCAB.textColor.join("|")}`);
    const p = l.pos;
    if (p !== undefined && typeof p === "object") {
      if (!isNum(p.x) || !isNum(p.y)) err(`${w}.pos custom needs numeric x,y`);
      else if (p.x < SAFE.x0 || p.x > SAFE.x1 || p.y < SAFE.y0 || p.y > SAFE.y1) err(`${w}.pos {${p.x},${p.y}} outside safe area x ${SAFE.x0}-${SAFE.x1}, y ${SAFE.y0}-${SAFE.y1}`);
    } else if (p !== undefined && !inList(p, VOCAB.textPos)) err(`${w}.pos "${p}" not in ${VOCAB.textPos.join("|")}|{x,y}`);
    const words = l.text.trim().split(/\s+/).length;
    if (words > 6) warn(`${w} has ${words} words; kinetic cards are max 6`);
  } else if (l.type === "motif") {
    if (!inList(l.motif, VOCAB.motif)) err(`${w}.motif "${l.motif}" not in ${VOCAB.motif.join("|")}`);
    if (l.anim !== undefined && !inList(l.anim, VOCAB.motifAnim)) err(`${w}.anim "${l.anim}" not in ${VOCAB.motifAnim.join("|")}`);
  } else if (l.type === "app") {
    if (typeof l.image !== "string") return err(`${w}.image missing`);
    const found = [dayDir && path.join(dayDir, l.image), path.join(ROOT, "tools", l.image), path.join(ROOT, "tools", "app", path.basename(l.image))].some((f) => f && fs.existsSync(f));
    if (!found) warn(`${w}.image "${l.image}" not found; the renderer will skip this layer`);
  }
}

function main() {
  const args = process.argv.slice(2);
  const calendar = readCalendar();
  const days = args.length ? args.map((a) => path.basename(a.replace(/\/spec\.json$/, ""))) : fs.readdirSync(ROOT).filter((d) => /^day-\d\d$/.test(d)).sort();
  let bad = 0;
  const seenTreatments = new Map();
  for (const d of days) {
    const dayDir = path.join(ROOT, d);
    const file = path.join(dayDir, "spec.json");
    if (!fs.existsSync(file)) { console.log(`${d}: no spec.json yet`); continue; }
    let spec;
    try { spec = JSON.parse(fs.readFileSync(file, "utf8")); } catch (e) { console.log(`${d}: ERROR invalid JSON: ${e.message}`); bad++; continue; }
    const { errors, warnings } = validateSpec(spec, { dayDir, calendar });
    if (`day-${String(spec.day).padStart(2, "0")}` !== d) errors.push(`day ${spec.day} does not match folder ${d}`);
    if (seenTreatments.has(spec.treatment)) errors.push(`treatment ${spec.treatment} already used by ${seenTreatments.get(spec.treatment)}`);
    else seenTreatments.set(spec.treatment, d);
    console.log(`${d}: ${errors.length ? "FAIL" : "ok"} (${spec.treatment}, ${spec.durationSec}s, ${spec.scenes?.length ?? 0} scenes)`);
    errors.forEach((m) => console.log(`  ERROR ${m}`));
    warnings.forEach((m) => console.log(`  warn  ${m}`));
    if (errors.length) bad++;
  }
  console.log(bad ? `\n${bad} day(s) with errors` : "\nall specs valid");
  process.exit(bad ? 1 : 0);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main();

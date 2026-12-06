// Pure-Node synthesis of the whole soundtrack from spec.audio: mood bed, SFX, brand "question" motif.
// Stems (pad, bass, rhythm, melody, air) are summed with kick/hit ducking, lightly reverbed, loudness-normalised, soft-limited.
import fs from "node:fs";
import { rng as makeRng } from "../stage/util.js";

const SR = 44100, TAU = Math.PI * 2;
const hz = (midi) => 440 * Math.pow(2, (midi - 69) / 12);
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));
const NOTE = { C: 0, "C#": 1, Db: 1, D: 2, "D#": 3, Eb: 3, E: 4, F: 5, "F#": 6, Gb: 6, G: 7, "G#": 8, Ab: 8, A: 9, "A#": 10, Bb: 10, B: 11 };

// ---------- DSP helpers ----------
/** In-place RBJ biquad; type lp | hp | bp. */
function biquad(buf, type, f, q = 0.707) {
  const w = (TAU * f) / SR, c = Math.cos(w), a = Math.sin(w) / (2 * q), a0 = 1 + a;
  let b0, b1, b2;
  if (type === "lp") { b0 = (1 - c) / 2; b1 = 1 - c; b2 = b0; } else if (type === "hp") { b0 = (1 + c) / 2; b1 = -(1 + c); b2 = b0; } else { b0 = a; b1 = 0; b2 = -a; }
  const a1 = (-2 * c) / a0, a2 = (1 - a) / a0; b0 /= a0; b1 /= a0; b2 /= a0;
  let x1 = 0, x2 = 0, y1 = 0, y2 = 0;
  for (let i = 0; i < buf.length; i++) { const x = buf[i], y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2; x2 = x1; x1 = x; y2 = y1; y1 = y; buf[i] = y; }
  return buf;
}
/** State-variable filter with a per-sample cutoff (sweeps for whooshes and risers). */
function sweep(buf, freqAt, q = 0.5, mode = "bp") {
  let low = 0, band = 0;
  for (let i = 0; i < buf.length; i++) {
    const f = 2 * Math.sin((Math.PI * clamp(freqAt(i / SR), 20, 7000)) / SR), high = buf[i] - low - q * band;
    band += f * high; low += f * band; buf[i] = mode === "bp" ? band : mode === "lp" ? low : high;
  }
  return buf;
}
/** Deterministic reverb: 4 damped combs + 2 allpasses per side (Freeverb layout). Returns wet {L,R}. */
function reverb(inp, fb = 0.84, damp = 0.35) {
  const n = inp.length, out = [new Float32Array(n), new Float32Array(n)];
  [0, 23].forEach((spread, ch) => {
    const combs = [1557, 1617, 1491, 1422].map((d) => ({ b: new Float32Array(d + spread), i: 0, lp: 0 }));
    const aps = [225, 556].map((d) => ({ b: new Float32Array(d + spread), i: 0 }));
    for (let i = 0; i < n; i++) {
      let s = 0;
      for (const c of combs) { const y = c.b[c.i]; c.lp = y * (1 - damp) + c.lp * damp; c.b[c.i] = inp[i] * 0.3 + c.lp * fb; if (++c.i >= c.b.length) c.i = 0; s += y; }
      for (const a of aps) { const y = a.b[a.i]; a.b[a.i] = s + y * 0.5; s = y - s * 0.5; if (++a.i >= a.b.length) a.i = 0; }
      out[ch][i] = s * 0.35;
    }
  });
  return { L: out[0], R: out[1] };
}
const env = (t, att, dec) => Math.min(1, t / att) * Math.exp(-t / dec);

class Stem {
  constructor(n) { this.L = new Float32Array(n); this.R = new Float32Array(n); this.send = new Float32Array(n); }
  /** Mix a mono snippet at second `at`; pan -1..1; wet = reverb send amount. */
  add(snip, at, gain = 1, pan = 0, wet = 0) {
    const s0 = Math.round(at * SR), gl = Math.cos((pan + 1) * Math.PI / 4) * gain, gr = Math.sin((pan + 1) * Math.PI / 4) * gain;
    for (let i = 0; i < snip.length; i++) { const k = s0 + i; if (k < 0 || k >= this.L.length) continue; const v = snip[i]; this.L[k] += v * gl; this.R[k] += v * gr; this.send[k] += v * gain * wet; }
  }
}

// ---------- instruments (all return mono snippets) ----------
const make = (sec, fn) => { const a = new Float32Array(Math.max(1, Math.round(sec * SR))); for (let i = 0; i < a.length; i++) a[i] = fn(i / SR, i); return a; };
const saw = (ph) => 2 * (ph - Math.floor(ph + 0.5));

function pad(freq, dur, { cutoff = 1200, bright = 1, att = 0.9, rel = 1.4, sub = 0 } = {}) {
  const dets = [0.994, 1, 1.006, 0.5 * 1.003];
  const s = make(dur + rel, (t) => {
    let v = 0; for (const d of dets) v += saw(((freq * d * t) % 1 + 1) % 1) * (d < 0.6 ? 0.5 : 1);
    return v * 0.22 * Math.min(1, t / att) * (t > dur ? Math.max(0, 1 - (t - dur) / rel) : 1);
  });
  return biquad(biquad(s, "lp", cutoff * bright, 0.6), "lp", cutoff * 1.6, 0.5);
}
function pluck(freq, dur = 0.5, { bright = 3000, dec = 0.16 } = {}) { // FM-ish marimba/pluck
  const s = make(dur, (t) => { const m = Math.sin(TAU * freq * 2 * t) * Math.exp(-t / 0.05) * 1.6; return Math.sin(TAU * freq * t + m) * env(t, 0.003, dec) + 0.3 * Math.sin(TAU * freq * 3.01 * t) * Math.exp(-t / 0.04); });
  return biquad(s, "lp", bright, 0.6);
}
function bell(freq, dur = 2.4, vol = 1) { // soft inharmonic bell used for chime and the brand motif
  return make(dur, (t) => {
    let v = 0; [[1, 1, 1.2], [2.01, 0.45, 0.9], [2.76, 0.3, 0.6], [5.4, 0.12, 0.3], [0.5, 0.35, 1.6]].forEach(([r, a, d]) => { v += Math.sin(TAU * freq * r * t) * a * Math.exp(-t / d); });
    return v * Math.min(1, t / 0.004) * 0.34 * vol;
  });
}
function kick(punch = 1, len = 0.34) { let ph = 0; return make(len, (t) => { const f = 42 + 110 * Math.exp(-t / 0.035); ph += (TAU * f) / SR; return (Math.sin(ph) * Math.exp(-t / 0.13) + Math.sin(ph * 2) * 0.12 * Math.exp(-t / 0.02) * punch) * Math.min(1, t / 0.002); }); }
function noiseBurst(rnd, len, decay) { return make(len, (t) => (rnd() * 2 - 1) * Math.exp(-t / decay)); }

function renderAudio(spec) {
  const dur = spec.durationSec, n = Math.round(dur * SR), a = spec.audio, rnd = makeRng(1000 + spec.day), mood = a.mood;
  const minor = /m$/.test(a.key), root = NOTE[a.key.replace(/m$/, "")] ?? 9, rootMidi = 36 + root; // bass register
  const beat = 60 / a.bpm, bar = beat * 4;
  const I = (t) => { const p = a.intensity; if (t <= p[0][0]) return p[0][1]; for (let i = 1; i < p.length; i++) if (t <= p[i][0]) { const k = (t - p[i - 1][0]) / (p[i][0] - p[i - 1][0] || 1); return p[i - 1][1] + (p[i][1] - p[i - 1][1]) * k * k * (3 - 2 * k); } return p[p.length - 1][1]; };
  const stems = { pad: new Stem(n), bass: new Stem(n), rhythm: new Stem(n), melody: new Stem(n), air: new Stem(n), sfx: new Stem(n) };
  const duck = []; // [time, depth] kick-style sidechain triggers
  const prog = minor ? [[0, 3, 7, 10], [8, 12, 15, 19], [3, 7, 10, 14], [10, 14, 17, 21]] : [[0, 4, 7, 11], [7, 11, 14, 17], [9, 12, 16, 19], [5, 9, 12, 16]];
  const penta = minor ? [0, 3, 5, 7, 10] : [0, 2, 4, 7, 9];
  const chordLen = Math.max(3.2, bar * (a.bpm > 100 ? 2 : 1));
  const level = { mystery: [0.16, 0.5], warm: [0.3, 0.7], punchy: [0.2, 0.5], epic: [0.25, 0.8], playful: [0.2, 0.55], tense: [0.2, 0.65] }[mood];

  // pads follow the chord progression
  const padCut = { mystery: 650, warm: 1500, punchy: 1100, epic: 1800, playful: 1300, tense: 900 }[mood];
  for (let c = 0, t = 0; t < dur; c++, t += chordLen) {
    const chord = prog[c % 4], vol = I(t + chordLen / 2) * 0.7 + 0.3;
    chord.slice(0, mood === "epic" ? 4 : 3).forEach((semi, k) => stems.pad.add(pad(hz(rootMidi + 24 + semi), chordLen, { cutoff: padCut, bright: 0.7 + vol * 0.6 }), t, 0.55 * level[1], (k - 1) * 0.5, 0.35));
    // bass / sub line
    const rootNote = rootMidi + prog[c % 4][0] - 12 * (mood === "mystery" ? 1 : 0);
    if (mood === "punchy" || mood === "playful") {
      for (let b = 0; b < chordLen / beat; b++) for (const off of [0.5, 0.75]) {
        if (mood === "playful" && off === 0.75) continue;
        const bt = t + (b + off) * beat; if (bt >= dur) continue;
        const f = hz(rootNote + (b % 2 && off === 0.75 ? 12 : 0)), s = make(beat * 0.4, (tt) => saw(((f * tt) % 1 + 1) % 1) * env(tt, 0.004, 0.11));
        stems.bass.add(biquad(s, "lp", 380 + 900 * I(bt), 1.2), bt, 0.55, 0, 0.02);
      }
    } else {
      const f = hz(rootNote), s = make(chordLen + 1, (tt) => (Math.sin(TAU * f * tt) + 0.25 * Math.sin(TAU * f * 2 * tt)) * Math.min(1, tt / 0.6) * (tt > chordLen ? Math.max(0, 1 - (tt - chordLen)) : 1));
      stems.bass.add(s, t, mood === "mystery" ? 0.9 : 0.6, 0, 0.05);
    }
  }

  // rhythm section per mood
  const hitAt = (t, snip, g, pan = 0, wet = 0.05) => stems.rhythm.add(snip, t, g * (0.35 + 0.65 * I(t)), pan, wet);
  const gate = (t, lo, hi) => clamp((I(t) - lo) / (hi - lo), 0, 1);
  const kickS = kick(1), clapS = (() => { const s = new Float32Array(Math.round(0.28 * SR)); for (const o of [0, 0.011, 0.024]) { const nb = noiseBurst(rnd, 0.12, o ? 0.03 : 0.07); for (let i = 0; i < nb.length; i++) s[Math.round(o * SR) + i] += nb[i]; } return biquad(biquad(s, "bp", 1500, 0.9), "hp", 500); })();
  const hatS = biquad(noiseBurst(rnd, 0.06, 0.012), "hp", 7000), openS = biquad(noiseBurst(rnd, 0.3, 0.09), "hp", 6500);
  const thump = (f, len, dec) => make(len, (t) => Math.sin(TAU * (f + 30 * Math.exp(-t / 0.04)) * t) * env(t, 0.003, dec));
  for (let t = 0, i = 0; t < dur; t += beat / 2, i++) {
    const b = i / 2, onBeat = i % 2 === 0, g = gate(t, ...(mood === "punchy" ? [0.05, 0.25] : mood === "mystery" ? [0, 0.01] : [0.3, 0.55]));
    if (mood === "mystery" && onBeat) { // heartbeat: lub-dub
      const w = 0.45 + 0.55 * I(t); stems.rhythm.add(thump(52, 0.3, 0.1), t, 0.9 * w, 0, 0.1); stems.rhythm.add(thump(46, 0.3, 0.09), t + beat * 0.3, 0.6 * w, 0, 0.1);
    } else if (mood === "punchy") {
      if (onBeat) { hitAt(t, kickS, 0.95 * g); duck.push([t, 0.55 * g]); }
      if (onBeat && b % 4 % 2 === 1) hitAt(t, clapS, 0.55 * g, 0, 0.18);
      if (!onBeat) hitAt(t, hatS, 0.28 * g, 0.25);
      if (onBeat && b % 8 === 7) hitAt(t + beat / 2, openS, 0.2 * g, -0.2);
      if (I(t) > 0.7 && !onBeat) hitAt(t + beat / 4, hatS, 0.12, -0.3);
    } else if (mood === "warm" || mood === "playful") {
      if (onBeat && b % 2 === 0) { hitAt(t, kickS, 0.5 * g); duck.push([t, 0.18 * g]); }
      if (!onBeat) hitAt(t, hatS, 0.15 * g, 0.3);
      if (onBeat && b % 2 === 1 && mood === "playful") hitAt(t, clapS, 0.3 * g, 0, 0.2);
    } else if (mood === "epic") {
      if (onBeat && b % 4 === 0) { hitAt(t, thump(70, 1.1, 0.35), 0.95 * (0.5 + 0.5 * I(t)), 0, 0.3); duck.push([t, 0.2]); }
      if (onBeat && b % 4 === 2 && I(t) > 0.6) hitAt(t, thump(70, 0.8, 0.22), 0.6, 0, 0.3);
      if (I(t) > 0.72) hitAt(t, hatS, 0.2 * gate(t, 0.7, 0.9), 0.3);
    } else if (mood === "tense") {
      const tick = make(0.05, (tt) => (rnd() * 2 - 1) * Math.exp(-tt / 0.006) + Math.sin(TAU * 1900 * tt) * Math.exp(-tt / 0.012)); // clock tick
      hitAt(t, tick, onBeat ? 0.4 : 0.22, onBeat ? -0.15 : 0.15, 0.08);
      if (onBeat && b % 4 === 0 && I(t) > 0.45) hitAt(t, thump(58, 0.6, 0.18), 0.85, 0, 0.2);
    }
  }

  // melody
  const note = (m) => hz(m + 12 * 3);
  if (mood === "mystery" || mood === "tense") {
    const gap = mood === "mystery" ? bar * 1.5 : bar * 0.75;
    for (let t = bar * 0.5, i = 0; t < dur - 1; t += gap, i++) {
      const g = gate(t, mood === "mystery" ? 0.25 : 0.4, 0.55), m = rootMidi + 24 + penta[Math.floor(rnd() * 5)] + (mood === "tense" && i % 2 ? 1 : 0);
      if (g > 0) stems.melody.add(mood === "mystery" ? bell(hz(m), 3, 0.7) : pluck(hz(m), 0.8, { bright: 1800 }), t, 0.5 * g, rnd() - 0.5, 0.6);
    }
  } else {
    const step = mood === "punchy" ? beat / 2 : beat / 2, pattern = [0, 2, 1, 3, 2, 4, 3, 1].map((k) => penta[k]);
    for (let t = 0, i = 0; t < dur; t += step, i++) {
      const g = gate(t, mood === "punchy" ? 0.55 : mood === "epic" ? 0.5 : 0.25, 0.8) * (mood === "epic" ? 0.7 : 1);
      if (g <= 0 || (mood === "punchy" && i % 2 === 0)) continue;
      const chord = prog[Math.floor(t / chordLen) % 4], m = rootMidi + 24 + chord[0] + (mood === "epic" ? chord[i % 3] : pattern[i % 8]);
      stems.melody.add(pluck(hz(m), 0.6, { bright: 2400, dec: mood === "warm" ? 0.28 : 0.15 }), t, 0.38 * g, Math.sin(i) * 0.5, 0.35);
    }
  }
  // air: breathy noise texture, rises with intensity (a riser in tense/epic)
  {
    const nz = make(dur, () => rnd() * 2 - 1);
    const fcut = mood === "tense" || mood === "epic" ? (t) => 400 + 3800 * Math.pow(I(t), 2) : (t) => 1400 + 800 * Math.sin(t * 0.3);
    sweep(nz, fcut, 0.9, "bp");
    for (let i = 0; i < n; i++) nz[i] *= (mood === "tense" || mood === "epic" ? 0.5 : 0.22) * Math.pow(I(i / SR), mood === "epic" ? 1.5 : 1) * (0.7 + 0.3 * Math.sin(i / SR * 0.7));
    stems.air.add(nz, 0, 1, 0, 0.3);
  }

  // SFX
  const sfx = a.sfx, nextImpact = (t) => sfx.filter((s) => (s.name === "hit" || s.name === "boom") && s.at > t + 0.5).map((s) => s.at).sort((x, y) => x - y)[0];
  const S = (snip, at, g, pan = 0, wet = 0.1) => stems.sfx.add(snip, at, g, pan, wet);
  for (const s of sfx) {
    const t = s.at, p = (rnd() - 0.5) * 0.3;
    switch (s.name) {
      case "knock": { const k = make(0.28, (tt) => Math.sin(TAU * (190 - 70 * Math.min(1, tt / 0.1)) * tt) * env(tt, 0.001, 0.045)); const c = biquad(noiseBurst(rnd, 0.03, 0.006), "lp", 1800); for (let i = 0; i < c.length; i++) k[i] += c[i] * 0.7; S(k, t, 1.1, p, 0.22); duck.push([t, 0.25]); break; }
      case "heartbeat": S(thump(52, 0.3, 0.1), t, 1, 0, 0.1); S(thump(46, 0.3, 0.09), t + 0.26, 0.65, 0, 0.1); break;
      case "whoosh": { const d = 0.9, w = make(d, (tt) => (rnd() * 2 - 1) * Math.sin(Math.PI * Math.min(1, tt / d)) ** 2); sweep(w, (tt) => 250 * Math.pow(14, tt / d), 0.6, "bp"); S(w, t - 0.35, 1.8, -0.4 + Math.random() * 0, 0.2); break; }
      case "hit": { const k = make(0.9, (tt) => (Math.sin(TAU * (40 + 90 * Math.exp(-tt / 0.03)) * tt) * 1.1 + 0.25 * Math.sin(TAU * 220 * tt)) * env(tt, 0.002, 0.2)); const ns = biquad(noiseBurst(rnd, 0.5, 0.09), "lp", 4000); for (let i = 0; i < ns.length; i++) k[i] += ns[i] * 0.45; S(k, t, 1.05, 0, 0.3); duck.push([t, 0.7]); break; }
      case "boom": { const k = make(2.6, (tt) => (Math.sin(TAU * (34 + 40 * Math.exp(-tt / 0.06)) * tt) * Math.exp(-tt / 0.9) + 0.5 * Math.sin(TAU * 62 * tt) * Math.exp(-tt / 0.5))); const ns = biquad(noiseBurst(rnd, 2.2, 0.5), "lp", 500); for (let i = 0; i < ns.length; i++) k[i] += ns[i] * 0.6; S(k, t, 1.1, 0, 0.35); duck.push([t, 0.8]); break; }
      case "riser": { const end = nextImpact(t), d = Math.min(end ? end - t : 2.6, 4), r = make(d + 0.1, (tt) => (rnd() * 2 - 1) * Math.pow(Math.min(1, tt / d), 2) * 0.9); sweep(r, (tt) => 300 * Math.pow(18, tt / d), 0.7, "bp"); for (let i = 0; i < r.length; i++) { const tt = i / SR; r[i] += Math.sin(TAU * (180 * Math.pow(6, tt / d)) * tt) * 0.12 * Math.pow(tt / d, 2); } S(r, t, 1.2, 0, 0.2); break; }
      case "tick": S(make(0.05, (tt) => (rnd() * 2 - 1) * Math.exp(-tt / 0.006) + Math.sin(TAU * 1900 * tt) * Math.exp(-tt / 0.012)), t, 0.55, p, 0.08); break;
      case "chime": { const m = rootMidi + 36 + penta[3]; S(bell(hz(m), 2.6), t, 0.9, -0.2, 0.55); S(bell(hz(m + 7), 2.6), t + 0.16, 0.6, 0.2, 0.55); break; }
      case "click": S(make(0.03, (tt) => (rnd() * 2 - 1) * Math.exp(-tt / 0.004) + Math.sin(TAU * 1200 * tt) * Math.exp(-tt / 0.008)), t, 0.5, p, 0.05); break;
      case "glitch": { const d = 0.32, g = new Float32Array(Math.round(d * SR)); let hold = 0; for (let i = 0; i < g.length; i++) { if (i % (40 + Math.floor((i / 900) % 5) * 60) === 0) hold = rnd() * 2 - 1; g[i] = Math.round(hold * 6) / 6 * (Math.floor(i / 2200) % 2 ? 1 : 0.4) * (1 - i / g.length); } S(biquad(g, "lp", 5500), t, 0.8, p, 0.1); break; }
      case "crowd": { const d = 3, c = make(d, () => rnd() * 2 - 1); sweep(c, (tt) => 500 + 350 * Math.sin(tt * 3.1) + 250 * Math.sin(tt * 7.3 + 1), 0.8, "bp"); for (let i = 0; i < c.length; i++) { const tt = i / SR; c[i] *= (0.45 + 0.55 * Math.abs(Math.sin(tt * 5.3) * Math.sin(tt * 2.1 + 1))) * Math.min(1, tt / 0.5) * Math.min(1, (d - tt) / 0.8) * 1.4; } S(c, t, 1, 0, 0.35); break; }
      case "laugh-bed": { // stylised: formant-filtered pulses, not real laughs
        const d = 2.4, v = make(d, () => 0); for (const base of [210, 260, 320]) { const ph0 = rnd() * 6; const x = make(d, (tt) => { const pulse = Math.pow(Math.max(0, Math.sin(tt * 2 * Math.PI * (5.2 + base / 400) + ph0)), 2) * Math.min(1, tt / 0.15) * Math.min(1, (d - tt) / 0.6); return saw(((base * (1 + 0.15 * Math.sin(tt * 3)) * tt) % 1 + 1) % 1) * pulse; }); biquad(x, "bp", 900, 2); for (let i = 0; i < v.length; i++) v[i] += x[i] * 0.6; }
        S(v, t, 0.6, 0, 0.4); break; }
      case "static": { const d = 0.7, x = make(d, (tt) => (rnd() * 2 - 1) * (0.5 + 0.5 * Math.sin(tt * 90)) * Math.exp(-tt / 0.4)); S(biquad(biquad(x, "hp", 900), "lp", 6500), t, 0.5, 0, 0.05); break; }
      case "slide": { const d = 0.55, x = make(d, (tt) => (rnd() * 2 - 1) * Math.sin(Math.PI * Math.min(1, tt / d)) * 0.8); sweep(x, (tt) => 700 + 900 * tt, 0.9, "bp"); S(x, t, 1.1, -0.3, 0.12); S(make(0.2, (tt) => Math.sin(TAU * 120 * tt) * env(tt, 0.01, 0.05)), t + 0.45, 0.4, 0, 0.1); break; }
      case "pop": S(make(0.12, (tt) => Math.sin(TAU * (380 + 700 * Math.min(1, tt / 0.04)) * tt) * env(tt, 0.002, 0.03)), t, 0.8, p, 0.12); break;
      case "snap": S(biquad(make(0.12, (tt) => (rnd() * 2 - 1) * Math.exp(-tt / 0.012) + Math.sin(TAU * 1500 * tt) * Math.exp(-tt / 0.02) * 0.6), "hp", 800), t, 0.7, p, 0.15); break;
      case "clap": S(clapS, t, 0.8, p, 0.22); break;
      case "whisper-air": { const d = 1.6, x = make(d, () => rnd() * 2 - 1); sweep(x, (tt) => 3000 + 1500 * Math.sin(tt * 4), 0.7, "bp"); for (let i = 0; i < x.length; i++) { const tt = i / SR; x[i] *= Math.pow(Math.sin(Math.PI * tt / d), 2) * (0.6 + 0.4 * Math.sin(tt * 17)); } S(x, t, 0.8, Math.sin(t * 3) * 0.6, 0.35); break; }
    }
  }

  // brand: the 2-note "question" motif (E4 -> B4) on the end-card lockup, with a soft pad swell under it
  const q = spec.endCard?.t0 ?? dur - 3;
  stems.sfx.add(bell(hz(64), 2.8, 1.05), q + 0.25, 1, -0.1, 0.6); stems.sfx.add(bell(hz(71), 3.2, 1.05), q + 0.62, 1, 0.1, 0.6);
  stems.pad.add(pad(hz(rootMidi + 24), Math.max(1, dur - q), { cutoff: 1100, att: 0.6, rel: 0.6 }), q, 0.4, 0, 0.4);
  const endDuck = (t) => (t >= q ? 0.35 * clamp((t - q) / 0.5, 0, 1) : 0); // dip the music bed under the lockup

  // duck curve: instant dip on each trigger, 0.22 s release
  const duckEnv = new Float32Array(n);
  for (const [t, depth] of duck) { const s0 = Math.round(t * SR); for (let i = 0; i < SR * 0.9 && s0 + i < n; i++) duckEnv[s0 + i] = Math.max(duckEnv[s0 + i], depth * Math.exp(-(i / SR) / 0.2)); }

  // sum: stems -> reverb sends -> master
  const gains = { pad: 0.8, bass: 0.85, rhythm: 1, melody: 0.8, air: 0.6, sfx: 1 };
  const music = ["pad", "bass", "melody", "air"];
  const L = new Float32Array(n), R = new Float32Array(n), send = new Float32Array(n);
  for (const [name, st] of Object.entries(stems)) {
    const isMusic = music.includes(name) || name === "rhythm";
    for (let i = 0; i < n; i++) {
      const t = i / SR, lv = name === "pad" || name === "air" || name === "melody" ? level[0] + (level[1] - level[0]) * I(t) + 0.25 : 1;
      const dk = isMusic && name !== "rhythm" ? (1 - duckEnv[i]) * (1 - endDuck(t)) : 1, g = gains[name] * dk * lv;
      L[i] += st.L[i] * g; R[i] += st.R[i] * g; send[i] += st.send[i] * g;
    }
  }
  const wet = reverb(biquad(biquad(send, "hp", 200), "lp", 6000), mood === "epic" ? 0.88 : 0.82);
  for (let i = 0; i < n; i++) { L[i] += wet.L[i]; R[i] += wet.R[i]; }
  return master({ rate: SR, L, R }, dur);
}

/** K-weighted loudness (BS.1770-style, absolute gate only) of a stereo buffer in LUFS. */
function lufs(L, R) {
  const kw = (x) => { const y = Float32Array.from(x); // shelf + high-pass pre-filters at 44.1 kHz
    const sh = (b, a) => { let x1 = 0, x2 = 0, y1 = 0, y2 = 0; for (let i = 0; i < y.length; i++) { const v = y[i], o = b[0] * v + b[1] * x1 + b[2] * x2 - a[0] * y1 - a[1] * y2; x2 = x1; x1 = v; y2 = y1; y1 = o; y[i] = o; } };
    sh([1.5309, -2.6511, 1.1692], [-1.6636, 0.7125]); sh([1, -2, 1], [-1.9892, 0.9892]); return y; };
  const a = kw(L), b = kw(R), blk = Math.round(0.4 * SR), hop = Math.round(0.1 * SR), ms = [];
  for (let s = 0; s + blk <= a.length; s += hop) { let e = 0; for (let i = s; i < s + blk; i++) e += a[i] * a[i] + b[i] * b[i]; ms.push(e / blk); }
  const gated = ms.filter((e) => -0.691 + 10 * Math.log10(e || 1e-12) > -70);
  const mean = gated.reduce((x, y) => x + y, 0) / (gated.length || 1);
  return -0.691 + 10 * Math.log10(mean || 1e-12);
}

/** DC block, gentle top-end roll-off, normalise to ~-14 LUFS, soft-limit under -1.8 dBFS (AAC overshoot stays below 0), 20 ms fades. */
function master({ rate, L, R }, dur) {
  for (const ch of [L, R]) { biquad(ch, "hp", 28); biquad(ch, "lp", 15000, 0.5); }
  const ceil = Math.pow(10, -1.8 / 20), knee = ceil * 0.7;
  const limit = (x) => { const a = Math.abs(x); if (a <= knee) return x; return Math.sign(x) * (knee + (ceil - knee) * Math.tanh((a - knee) / (ceil - knee))); };
  let gain = Math.pow(10, (-14 - lufs(L, R)) / 20);
  for (let pass = 0; pass < 2; pass++) {
    const tl = Float32Array.from(L, (x) => limit(x * gain)), tr = Float32Array.from(R, (x) => limit(x * gain));
    const err = -14 - lufs(tl, tr);
    if (Math.abs(err) < 0.4) break;
    gain *= Math.pow(10, err / 20);
  }
  const f = Math.round(0.02 * SR);
  for (let i = 0; i < L.length; i++) {
    const fade = Math.min(1, i / f, (L.length - 1 - i) / f);
    L[i] = limit(L[i] * gain) * fade; R[i] = limit(R[i] * gain) * fade;
  }
  return { rate, L, R };
}

export { renderAudio, lufs };
export function writeWav(file, { rate, L, R }) {
  const n = L.length, buf = Buffer.alloc(44 + n * 4);
  buf.write("RIFF", 0); buf.writeUInt32LE(36 + n * 4, 4); buf.write("WAVEfmt ", 8); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(2, 22);
  buf.writeUInt32LE(rate, 24); buf.writeUInt32LE(rate * 4, 28); buf.writeUInt16LE(4, 32); buf.writeUInt16LE(16, 34); buf.write("data", 36); buf.writeUInt32LE(n * 4, 40);
  for (let i = 0; i < n; i++) { buf.writeInt16LE(Math.round(clamp(L[i], -1, 1) * 32767), 44 + i * 4); buf.writeInt16LE(Math.round(clamp(R[i], -1, 1) * 32767), 46 + i * 4); }
  fs.writeFileSync(file, buf);
}

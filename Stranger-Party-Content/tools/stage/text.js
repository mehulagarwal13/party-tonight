// Kinetic type: wraps a text card into <= 2 lines inside the safe area and animates it per spec anim.
// Everything is drawn in block-local coordinates (origin = block centre) so anims only add transforms.
import { C, FONT, SIZE_PX } from "./style.js";
import { SAFE } from "../lib/vocab.mjs";
import { clamp, ease, lerp, W } from "./util.js";

const COLORS = { bone: C.bone, amber: C.amber, magenta: C.magenta, ultraviolet: "#8E5CFF", ghost: C.ghost };
const POS_Y = { top: 380, center: 880, bottom: 1440, "lower-third": 1340 };
const MAX_W = SAFE.x1 - SAFE.x0 - 40;
const cache = new Map();
const hash = (n) => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };

function layout(ctx, text, sizeKey, ts) {
  const key = `${text}|${sizeKey}|${ts.fam}|${ts.wt}|${ts.track}|${ts.scale}|${ts.upper}`;
  if (cache.has(key)) return cache.get(key);
  const str = ts.upper === false ? text : text.toUpperCase();
  const words = str.split(/\s+/);
  let px = SIZE_PX[sizeKey || "m"] * (ts.scale ?? 1), lay;
  for (;;) {
    const font = `${ts.wt ?? 800} ${px}px ${ts.fam ?? FONT.head}`, ls = `${(ts.track ?? 0.04) * px}px`;
    ctx.font = font; ctx.letterSpacing = ls;
    const m = (s) => ctx.measureText(s).width;
    let lines = [str];
    if (m(str) > MAX_W) { // best balanced two-line split
      let best = null;
      for (let i = 1; i < words.length; i++) {
        const a = words.slice(0, i).join(" "), b = words.slice(i).join(" "), wmax = Math.max(m(a), m(b));
        if (!best || wmax < best.wmax) best = { lines: [a, b], wmax };
      }
      if (best) lines = best.lines;
    }
    const widths = lines.map(m), widest = Math.max(...widths);
    lay = { lines, px, widths, widest, lh: px * (ts.lh ?? 1.06), font, ls };
    if (widest <= MAX_W || px <= 40) break;
    px *= 0.94;
  }
  cache.set(key, lay);
  return lay;
}

/** Draws one text layer at absolute time t. env: {bpm, yShift}. */
export function drawText(ctx, L, t, look, env) {
  const ts = look.text, p = t - L.at, life = L.until - L.at;
  if (p < 0 || t > L.until) return;
  const lay = layout(ctx, L.text, L.size, ts);
  const left = L.pos === "lower-third";
  const color = ts.map?.[L.color || "bone"] ?? COLORS[L.color || "bone"];
  const blockH = lay.lines.length * lay.lh;
  let cx = left ? SAFE.x0 + 34 + lay.widest / 2 : W / 2, cy = POS_Y[L.pos] ?? POS_Y.center;
  if (L.pos && typeof L.pos === "object") { cx = clamp(L.pos.x, SAFE.x0 + lay.widest / 2, SAFE.x1 - lay.widest / 2); cy = L.pos.y; }
  cy = clamp(cy + (env.yShift || 0), SAFE.y0 + blockH / 2, SAFE.y1 - blockH / 2);
  const lx = (i) => (left ? -lay.widest / 2 : -lay.widths[i] / 2), ly = (i) => (i + 0.5) * lay.lh - blockH / 2;

  const line = (str, x, y, col, a = 1) => {
    ctx.save();
    ctx.globalAlpha *= a;
    ctx.font = lay.font; ctx.letterSpacing = lay.ls; ctx.textBaseline = "middle"; ctx.textAlign = "left";
    if (ts.stroke) { ctx.lineWidth = ts.stroke.w; ctx.strokeStyle = ts.stroke.color; ctx.lineJoin = "round"; ctx.strokeText(str, x, y); }
    ctx.shadowColor = ts.glow ? col : ts.shadow ?? "rgba(0,0,0,.6)"; ctx.shadowBlur = ts.glow || 26; ctx.shadowOffsetY = ts.glow ? 0 : 6;
    ctx.fillStyle = col; ctx.fillText(str, x, y);
    if (ts.glow) { ctx.shadowBlur = ts.glow * 0.4; ctx.fillText(str, x, y); }
    ctx.restore();
  };
  const all = (col, a = 1, ox = 0, oy = 0) => lay.lines.forEach((s, i) => line(s, lx(i) + ox, ly(i) + oy, col, a));
  const clipLine = (i, y0, y1, fn) => { ctx.save(); ctx.beginPath(); ctx.rect(-W, ly(i) + y0, W * 2, y1 - y0); ctx.clip(); fn(); ctx.restore(); };

  // each anim sets alpha/scale/offset, optionally a custom painter and motion-blur ghosts
  let a = clamp((L.until - t) / 0.28), s = 1 + 0.035 * (p / Math.max(life, 0.5)), dy = 0, paint = () => all(color), ghosts = 0;
  const anim = L.anim || ts.anim || "fade";
  if (anim === "slam") {
    const k = clamp(p / 0.2), q = Math.max(0, p - 0.2);
    s *= lerp(1.7, 1, ease.expo(k)) + 0.04 * Math.exp(-q * 11) * Math.cos(q * 38);
    a *= clamp(p / 0.05); ghosts = k < 1 ? 3 : 0;
  } else if (anim === "fade") {
    a *= ease.out(clamp(p / 0.7)); s *= lerp(0.95, 1, ease.out(clamp(p / 0.9))); dy = lerp(14, 0, ease.out(clamp(p / 0.8)));
  } else if (anim === "rise") {
    paint = () => lay.lines.forEach((str, i) => {
      const k = ease.expo(clamp((p - i * 0.13) / 0.65));
      clipLine(i, -lay.lh * 0.52, lay.lh * 0.52, () => line(str, lx(i), ly(i) + (1 - k) * lay.lh * 0.95, color, clamp(k * 3)));
    });
  } else if (anim === "type") {
    const total = lay.lines.join("").length, cps = Math.max(14, total / Math.min(1.5, life * 0.55));
    paint = () => {
      let n = Math.floor(p * cps);
      lay.lines.forEach((str, i) => {
        const part = str.slice(0, Math.max(0, n)); n -= str.length;
        if (part) line(part, lx(i), ly(i), color);
        const blink = part.length < str.length || (p * cps < total + 8 && Math.floor(p * 5) % 2 === 0);
        if (part && blink) {
          ctx.save(); ctx.font = lay.font; ctx.letterSpacing = lay.ls; ctx.fillStyle = C.amber; ctx.shadowColor = C.amber; ctx.shadowBlur = 18;
          ctx.fillRect(lx(i) + ctx.measureText(part).width + 6, ly(i) - lay.px * 0.4, lay.px * 0.09, lay.px * 0.8); ctx.restore();
        }
      });
    };
  } else if (anim === "glitch") {
    const step = Math.floor(t * 15), burst = p < 0.6 ? 1 - p / 0.6 : hash(Math.floor(t * 8)) > 0.88 ? 0.7 : 0.05;
    a *= clamp(p / 0.04);
    paint = () => {
      const o = burst * 26 * (hash(step) + 0.3);
      ctx.save(); ctx.globalCompositeOperation = "lighter"; all("#ff2e93", 0.7, -o, 0); all("#18e0ff", 0.7, o, 0); ctx.restore();
      lay.lines.forEach((str, i) => {
        const jitter = burst > 0.1 ? (hash(step * 3 + i) - 0.5) * burst * 90 : 0;
        clipLine(i, -lay.lh * 0.5, -lay.lh * 0.5 + lay.lh * 0.5 * (0.3 + 0.7 * hash(step + i * 5)), () => line(str, lx(i) + jitter, ly(i), color));
        clipLine(i, 0, lay.lh * 0.5, () => line(str, lx(i), ly(i), color));
      });
    };
  } else if (anim === "stagger") {
    paint = () => {
      let idx = 0;
      lay.lines.forEach((str, i) => {
        let acc = "";
        for (const wd of str.split(" ")) {
          const k = ease.back(clamp((p - idx++ * 0.15) / 0.5));
          ctx.font = lay.font; ctx.letterSpacing = lay.ls;
          const wdt = ctx.measureText(wd).width, x = lx(i) + ctx.measureText(acc).width + wdt / 2;
          ctx.save(); ctx.translate(x, ly(i) + (1 - k) * 36); ctx.scale(lerp(0.85, 1, clamp(k)), lerp(0.85, 1, clamp(k)));
          line(wd, -wdt / 2, 0, color, clamp(k * 2)); ctx.restore();
          acc += wd + " ";
        }
      });
    };
  } else if (anim === "wipe") {
    const k = ease.inOut(clamp(p / 0.75)), x0 = -lay.widest / 2 - 30, wd = lay.widest + 60;
    paint = () => {
      ctx.save(); ctx.beginPath(); ctx.rect(x0, -blockH, wd * k, blockH * 2); ctx.clip(); all(color); ctx.restore();
      if (k < 1) { ctx.save(); ctx.fillStyle = C.amber; ctx.shadowColor = C.amber; ctx.shadowBlur = 24; ctx.fillRect(x0 + wd * k, -blockH / 2, 5, blockH); ctx.restore(); }
    };
  } else if (anim === "pulse") {
    const ph = (t * (env.bpm || 90)) / 60 % 1;
    a *= ease.out(clamp(p / 0.4)); s *= 1 + 0.045 * Math.pow(Math.max(0, 1 - ph * 3), 2);
  }

  ctx.save();
  ctx.translate(cx, cy + dy);
  ctx.scale(s, s);
  ctx.globalAlpha *= a;
  ts.plate?.(ctx, { w: lay.widest, h: blockH, px: lay.px, left, p, color });
  if (left) { ctx.fillStyle = C.amber; ctx.shadowColor = C.amber; ctx.shadowBlur = 16; ctx.fillRect(-lay.widest / 2 - 30, -blockH / 2, 6, blockH * ease.out(clamp(p / 0.5))); ctx.shadowBlur = 0; }
  for (let g = 1; g <= ghosts; g++) { ctx.save(); ctx.globalAlpha *= 0.16 / g; ctx.scale(1 + g * 0.07, 1 + g * 0.07); all(color); ctx.restore(); }
  paint();
  ctx.restore();
}

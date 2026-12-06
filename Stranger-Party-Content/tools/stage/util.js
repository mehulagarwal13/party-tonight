// Small deterministic helpers: easing, seeded randomness, noise, colour maths, cached scratch canvases.
export const W = 1080;
export const H = 1920;

export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const lerp = (a, b, k) => a + (b - a) * k;
export const smooth = (a, b, v) => { const k = clamp((v - a) / (b - a)); return k * k * (3 - 2 * k); };
export const ease = {
  out: (k) => 1 - Math.pow(1 - k, 3),
  inOut: (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2),
  expo: (k) => (k >= 1 ? 1 : 1 - Math.pow(2, -10 * k)),
  back: (k) => { const c = 1.9; return 1 + (c + 1) * Math.pow(k - 1, 3) + c * Math.pow(k - 1, 2); },
  elastic: (k) => (k <= 0 ? 0 : k >= 1 ? 1 : Math.pow(2, -9 * k) * Math.sin((k * 10 - 0.75) * ((2 * Math.PI) / 3)) + 1),
};

/** Seeded PRNG (mulberry32) so every frame of every render is identical. */
export function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const hash = (x, y, z = 0) => {
  let h = Math.imul(x, 374761393) + Math.imul(y, 668265263) + Math.imul(z, 1274126177);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};
/** Smooth value noise in 3D, range 0..1. */
export function noise(x, y, z = 0) {
  const xi = Math.floor(x), yi = Math.floor(y), zi = Math.floor(z);
  const u = smooth(0, 1, x - xi), v = smooth(0, 1, y - yi), w = smooth(0, 1, z - zi);
  const l = (a, b, k) => a + (b - a) * k;
  return l(
    l(l(hash(xi, yi, zi), hash(xi + 1, yi, zi), u), l(hash(xi, yi + 1, zi), hash(xi + 1, yi + 1, zi), u), v),
    l(l(hash(xi, yi, zi + 1), hash(xi + 1, yi, zi + 1), u), l(hash(xi, yi + 1, zi + 1), hash(xi + 1, yi + 1, zi + 1), u), v),
    w,
  );
}
export function fbm(x, y, z = 0, oct = 3) {
  let s = 0, a = 0.5, f = 1, n = 0;
  for (let i = 0; i < oct; i++) { s += a * noise(x * f, y * f, z + i * 7.1); n += a; a *= 0.5; f *= 2; }
  return s / n;
}

export const hex = (h) => { const n = parseInt(h.slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
export const rgba = (h, a = 1) => { const [r, g, b] = hex(h); return `rgba(${r},${g},${b},${a})`; };
export const mixHex = (a, b, k) => { const A = hex(a), B = hex(b); return `rgb(${A.map((v, i) => Math.round(lerp(v, B[i], k))).join(",")})`; };
/** Piecewise colour ramp: stops = [[pos, "#hex"], ...] with pos ascending 0..1; returns [r,g,b]. */
export function ramp(stops, v) {
  v = clamp(v);
  for (let i = 1; i < stops.length; i++) {
    if (v <= stops[i][0]) {
      const k = (v - stops[i - 1][0]) / (stops[i][0] - stops[i - 1][0] || 1);
      const A = hex(stops[i - 1][1]), B = hex(stops[i][1]);
      return A.map((c, j) => c + (B[j] - c) * k);
    }
  }
  return hex(stops[stops.length - 1][1]);
}

const scratch = new Map();
/** A reusable offscreen canvas keyed by name; resized only when the size changes. */
export function layer(key, w, h) {
  let s = scratch.get(key);
  if (!s || s.canvas.width !== w || s.canvas.height !== h) {
    const canvas = document.createElement("canvas");
    canvas.width = w; canvas.height = h;
    s = { canvas, ctx: canvas.getContext("2d") };
    scratch.set(key, s);
  }
  s.ctx.setTransform(1, 0, 0, 1, 0, 0);
  s.ctx.clearRect(0, 0, w, h);
  return s;
}

/** Pre-rendered soft round sprite (white core to transparent) for cheap glows, bokeh and particles. */
let glowSprite;
export function glow(ctx, x, y, r, color, alpha = 1) {
  if (!glowSprite) {
    glowSprite = document.createElement("canvas");
    glowSprite.width = glowSprite.height = 128;
    const g = glowSprite.getContext("2d");
    const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grd.addColorStop(0, "rgba(255,255,255,1)"); grd.addColorStop(0.25, "rgba(255,255,255,.55)");
    grd.addColorStop(0.6, "rgba(255,255,255,.14)"); grd.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grd; g.fillRect(0, 0, 128, 128);
  }
  const tinted = tint(color);
  ctx.globalAlpha *= alpha;
  ctx.drawImage(tinted, x - r, y - r, r * 2, r * 2);
  ctx.globalAlpha /= alpha || 1;
}
const tints = new Map();
function tint(color) {
  let c = tints.get(color);
  if (!c) {
    c = document.createElement("canvas"); c.width = c.height = 128;
    const g = c.getContext("2d");
    g.drawImage(glowSprite, 0, 0);
    g.globalCompositeOperation = "source-in";
    g.fillStyle = color; g.fillRect(0, 0, 128, 128);
    tints.set(color, c);
  }
  return c;
}

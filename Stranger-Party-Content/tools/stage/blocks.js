// Reusable background building blocks. Every function is deterministic in (B.t, seed).
import { C } from "./style.js";
import { W, H, clamp, lerp, rng, noise, fbm, glow, layer, rgba } from "./util.js";

export const fill = (ctx, color) => { ctx.fillStyle = color; ctx.fillRect(-40, -40, W + 80, H + 80); };

export function vgrad(ctx, stops, x0 = 0, y0 = 0, x1 = 0, y1 = H) {
  const g = ctx.createLinearGradient(x0, y0, x1, y1);
  stops.forEach(([p, c]) => g.addColorStop(p, c));
  ctx.fillStyle = g; ctx.fillRect(-40, -40, W + 80, H + 80);
}

export function radial(ctx, x, y, r, stops, alpha = 1) {
  const g = ctx.createRadialGradient(x, y, 0, x, y, r);
  stops.forEach(([p, c]) => g.addColorStop(p, c));
  ctx.save(); ctx.globalAlpha *= alpha; ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2); ctx.restore();
}

/** Floating light motes: depth-scaled drift, twinkle. dir = [dx, dy] px/s at depth 1. */
export function dust(ctx, B, { n = 60, color = C.bone, size = 3, speed = 1, dir = [6, -14], seed = 1, alpha = 0.6, glowR = 6, area = [0, 0, W, H] } = {}) {
  const r = rng(seed), [ax, ay, aw, ah] = area;
  ctx.save(); ctx.globalCompositeOperation = "lighter";
  for (let i = 0; i < n; i++) {
    const z = 0.3 + r() * 0.9, ph = r() * 6.28, x0 = r() * aw, y0 = r() * ah;
    const x = ax + (((x0 + dir[0] * z * B.t * speed + Math.sin(B.t * 0.7 + ph) * 18 * z) % aw) + aw) % aw;
    const y = ay + (((y0 + dir[1] * z * B.t * speed) % ah) + ah) % ah;
    glow(ctx, x, y, (size + glowR * z) * z * 1.6, color, alpha * z * (0.55 + 0.45 * Math.sin(B.t * 2.1 + ph)));
  }
  ctx.restore();
}

/** Out-of-focus discs. shape "hex" gives lens-aperture polygons. */
export function bokeh(ctx, B, { n = 24, colors = [C.amber, C.magenta], rmin = 40, rmax = 150, speed = 1, seed = 2, alpha = 0.35, shape = "disc", drift = [10, -20] } = {}) {
  const r = rng(seed);
  ctx.save(); ctx.globalCompositeOperation = "lighter";
  for (let i = 0; i < n; i++) {
    const rad = lerp(rmin, rmax, r() ** 1.5), z = rad / rmax, col = colors[i % colors.length], ph = r() * 6.28;
    const x = (((r() * (W + 300) + drift[0] * z * B.t * speed) % (W + 300)) + W + 300) % (W + 300) - 150, y = (((r() * (H + 300) + drift[1] * z * B.t * speed) % (H + 300)) + H + 300) % (H + 300) - 150;
    const a = alpha * (0.5 + 0.5 * Math.sin(B.t * 0.9 + ph)) * (0.35 + 0.65 * z);
    if (shape === "hex") {
      ctx.globalAlpha = a; ctx.fillStyle = rgba(col, 0.55); ctx.strokeStyle = rgba(col, 0.9); ctx.lineWidth = 2;
      ctx.beginPath(); for (let k = 0; k < 6; k++) { const an = (k / 6) * 6.283 + 0.5; ctx.lineTo(x + Math.cos(an) * rad, y + Math.sin(an) * rad); } ctx.closePath(); ctx.fill(); ctx.stroke();
    } else glow(ctx, x, y, rad * 1.4, col, a);
  }
  ctx.restore();
}

/** Colour a low-res scalar field (fn(x,y) -> [r,g,b] 0..255) and stretch it over the frame; smooth upscale = free blur. */
export function field(ctx, fn, { w = 90, h = 160, alpha = 1, op = "source-over" } = {}) {
  const s = layer("field" + w, w, h), img = s.ctx.createImageData(w, h), d = img.data;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    const c = fn(x / w, y / h), i = (y * w + x) * 4;
    d[i] = c[0]; d[i + 1] = c[1]; d[i + 2] = c[2]; d[i + 3] = 255;
  }
  s.ctx.putImageData(img, 0, 0);
  ctx.save(); ctx.globalAlpha *= alpha; ctx.globalCompositeOperation = op; ctx.imageSmoothingQuality = "high";
  ctx.drawImage(s.canvas, -40, -40, W + 80, H + 80); ctx.restore();
}

/** Soft-edged drifting colour clouds (aurora). */
export function aurora(ctx, B, blobs, { speed = 0.15, seed = 3, alpha = 1 } = {}) {
  const r = rng(seed);
  ctx.save(); ctx.globalCompositeOperation = "lighter";
  blobs.forEach((c, i) => {
    const ph = r() * 6.28, rad = 520 + r() * 420;
    const x = W / 2 + Math.sin(B.t * speed * (0.6 + r()) + ph) * 380, y = H * (0.2 + 0.6 * ((i * 0.37 + 0.1) % 1)) + Math.cos(B.t * speed * (0.5 + r()) + ph) * 300;
    glow(ctx, x, y, rad, c, alpha);
  });
  ctx.restore();
}

export function rays(ctx, x, y, { n = 9, len = 2200, color = C.amber, alpha = 0.12, spin = 0.05, t = 0, spread = 0.09 } = {}) {
  ctx.save(); ctx.globalCompositeOperation = "lighter"; ctx.translate(x, y);
  const g = ctx.createRadialGradient(0, 0, 0, 0, 0, len); g.addColorStop(0, rgba(color, alpha)); g.addColorStop(1, rgba(color, 0));
  ctx.fillStyle = g;
  for (let i = 0; i < n; i++) { const a = (i / n) * 6.283 + t * spin + Math.sin(t * 0.4 + i) * 0.05; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(Math.cos(a - spread) * len, Math.sin(a - spread) * len); ctx.lineTo(Math.cos(a + spread) * len, Math.sin(a + spread) * len); ctx.fill(); }
  ctx.restore();
}

/** Flat grid; lw in px. */
export function grid(ctx, { step = 60, color = "rgba(255,255,255,.1)", lw = 1.5, ox = 0, oy = 0, x0 = 0, y0 = 0, x1 = W, y1 = H } = {}) {
  ctx.save(); ctx.strokeStyle = color; ctx.lineWidth = lw; ctx.beginPath();
  for (let x = x0 + (((ox % step) + step) % step); x <= x1; x += step) { ctx.moveTo(x, y0); ctx.lineTo(x, y1); }
  for (let y = y0 + (((oy % step) + step) % step); y <= y1; y += step) { ctx.moveTo(x0, y); ctx.lineTo(x1, y); }
  ctx.stroke(); ctx.restore();
}

/** Human silhouette (bust) centred at x with base at y; size = head radius. */
export function person(ctx, x, y, size, color, bob = 0, hair = 0) {
  ctx.save(); ctx.translate(x, y + bob); ctx.fillStyle = color;
  ctx.beginPath(); ctx.arc(0, -size * 2.5, size, 0, 7); ctx.fill();
  ctx.beginPath(); ctx.moveTo(-size * 2.1, 0); ctx.bezierCurveTo(-size * 2.1, -size * 1.2, -size * 1.1, -size * 1.5, 0, -size * 1.5); ctx.bezierCurveTo(size * 1.1, -size * 1.5, size * 2.1, -size * 1.2, size * 2.1, 0); ctx.closePath(); ctx.fill();
  if (hair) { ctx.beginPath(); ctx.arc(0, -size * 2.75, size * 0.95, Math.PI, 0); ctx.fill(); }
  ctx.restore();
}

export const wobble = (B, i, amp = 1) => (noise(B.t * 0.8, i * 3.1) - 0.5) * amp;
export { fbm, noise };

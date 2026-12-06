// Treatments T01-T10. Each look = background + camera + grade (fx) + type style + motif style.
import { C, FONT } from "./style.js";
import { W, H, clamp, lerp, smooth, ease, rng, noise, fbm, glow, layer, rgba, mixHex } from "./util.js";
import { fill, vgrad, radial, dust, bokeh, aurora, rays, grid, person } from "./blocks.js";

const SKIN = ["#c58c6a", "#8d5a3f", "#e0b08a", "#a8704f", "#6f4430", "#d9a27c"];

export const T01 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.06 },
  cam: { push: 0.09, drift: 10, hand: 4, roll: 0.003 },
  fx: { grain: 0.075, vig: 0.8, bloom: 0.65, thr: 0.55, sat: 0.95, con: 1.1, lift: [0.0, 0.015, 0.04], gain: [1.02, 0.99, 1.02], ab: 0.002 },
  bg(ctx, B) {
    const flick = 0.82 + 0.18 * noise(B.t * 9, 1) + 0.05 * Math.sin(B.t * 31);
    if (/closeup|card/.test(B.tag) && !/glow/.test(B.tag)) { // macro: wood grain and defocused warm lights
      vgrad(ctx, [[0, "#0c0710"], [0.5, "#1c0f12"], [1, "#07060b"]]);
      ctx.save(); ctx.globalAlpha = 0.5;
      for (let i = 0; i < 70; i++) { const y = (i / 70) * H + Math.sin(i * 1.7) * 14, n = noise(i * 0.7, B.t * 0.05); ctx.strokeStyle = `rgba(${90 + n * 90},${48 + n * 40},28,${0.1 + n * 0.12})`; ctx.lineWidth = 3 + n * 14; ctx.beginPath(); ctx.moveTo(-20, y); ctx.bezierCurveTo(300, y + Math.sin(i) * 30, 700, y - Math.cos(i) * 30, W + 20, y + 10); ctx.stroke(); }
      ctx.restore();
      bokeh(ctx, B, { n: 16, colors: [C.amber, "#ff7a3a"], rmin: 60, rmax: 190, speed: 0.4, alpha: 0.4 * flick, shape: "hex", seed: 11 });
      radial(ctx, W / 2, 900, 900, [[0, "rgba(255,176,32,.28)"], [1, "rgba(255,176,32,0)"]], flick);
    } else if (/glow/.test(B.tag)) {
      vgrad(ctx, [[0, "#07060d"], [1, "#150a12"]]);
      radial(ctx, W / 2, 960, 1100, [[0, "rgba(255,176,32,.5)"], [0.4, "rgba(255,120,30,.18)"], [1, "rgba(255,120,30,0)"]], 0.7 + 0.3 * Math.sin(B.t * 2));
      rays(ctx, W / 2, 960, { n: 7, alpha: 0.1, spin: 0.04, t: B.t });
      dust(ctx, B, { n: 70, color: C.amber, size: 2.5, speed: 0.8, seed: 4, alpha: 0.8 });
    } else { // night hallway: wall, door gap light, wooden floor
      vgrad(ctx, [[0, "#04050b"], [0.55, "#0b1022"], [0.66, "#0a0d1b"], [1, "#070509"]]);
      ctx.fillStyle = "rgba(255,255,255,.025)"; for (let x = 60; x < W; x += 180) ctx.fillRect(x, 0, 6, 1250); // wall panel seams
      const horizon = 1250; // floor planks in perspective
      vgrad(ctx, [[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]]);
      ctx.save(); ctx.beginPath(); ctx.rect(-40, horizon, W + 80, H); ctx.clip();
      const fg = ctx.createLinearGradient(0, horizon, 0, H); fg.addColorStop(0, "#1b130f"); fg.addColorStop(1, "#050304"); ctx.fillStyle = fg; ctx.fillRect(-40, horizon, W + 80, H);
      ctx.strokeStyle = "rgba(0,0,0,.55)"; ctx.lineWidth = 3;
      for (let i = -8; i <= 8; i++) { ctx.beginPath(); ctx.moveTo(W / 2 + i * 26, horizon); ctx.lineTo(W / 2 + i * 190, H + 40); ctx.stroke(); }
      radial(ctx, W / 2, horizon + 40, 760, [[0, `rgba(255,176,32,${0.55 * flick})`], [0.5, `rgba(255,140,40,${0.18 * flick})`], [1, "rgba(255,140,40,0)"]]);
      ctx.restore();
      ctx.fillStyle = `rgba(255,205,120,${0.95 * flick})`; ctx.shadowColor = C.amber; ctx.shadowBlur = 50; ctx.fillRect(W / 2 - 220, horizon - 4, 440, 7); ctx.shadowBlur = 0;
      ctx.save(); ctx.globalCompositeOperation = "lighter"; // volumetric spill up the wall
      const beam = ctx.createLinearGradient(0, horizon, 0, horizon - 700); beam.addColorStop(0, `rgba(255,176,32,${0.13 * flick})`); beam.addColorStop(1, "rgba(255,176,32,0)");
      ctx.fillStyle = beam; ctx.beginPath(); ctx.moveTo(W / 2 - 230, horizon); ctx.lineTo(W / 2 + 230, horizon); ctx.lineTo(W / 2 + 420, horizon - 700); ctx.lineTo(W / 2 - 420, horizon - 700); ctx.fill(); ctx.restore();
      dust(ctx, B, { n: 55, color: "#ffd9a0", size: 2, speed: 0.7, seed: 8, alpha: 0.8, area: [W / 2 - 460, 620, 920, 640], dir: [4, -10] });
    }
  },
};

export const T02 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.02, shadow: "rgba(0,0,0,0)" },
  cam: { push: 0.03, drift: 4, shake: 0.7 },
  fx: { grain: 0.03, vig: 0.35, bloom: 0.9, thr: 0.5, con: 1.15, ab: 0.0028 },
  bg(ctx, B) {
    fill(ctx, "#000");
    const breathe = 0.5 + 0.5 * Math.sin(B.t * 0.9);
    radial(ctx, W / 2, 900, 900, [[0, `rgba(108,43,255,${0.1 + 0.07 * breathe + 0.12 * B.kick})`], [1, "rgba(108,43,255,0)"]]);
    ctx.fillStyle = `rgba(255,255,255,${0.05 * B.kick})`; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "rgba(244,239,230,.28)"; ctx.lineWidth = 3; // editorial corner marks inside the safe area
    for (const [x, y, dx, dy] of [[90, 220, 1, 1], [990, 220, -1, 1], [90, 1600, 1, -1], [990, 1600, -1, -1]]) { ctx.beginPath(); ctx.moveTo(x, y + dy * 46); ctx.lineTo(x, y); ctx.lineTo(x + dx * 46, y); ctx.stroke(); }
    ctx.fillStyle = "rgba(154,160,184,.55)"; ctx.font = `500 26px ${FONT.mono}`; ctx.letterSpacing = "4px"; ctx.textAlign = "left";
    ctx.fillText(String(B.si + 1).padStart(2, "0") + " / " + String(B.spec.scenes.length).padStart(2, "0"), 90, 1570);
    ctx.fillStyle = C.amber; ctx.globalAlpha = 0.5 + 0.5 * Math.sin(B.t * 5); ctx.fillRect(90, 1530, 22, 4); ctx.globalAlpha = 1;
    dust(ctx, B, { n: 22, size: 1.2, glowR: 2, alpha: 0.5, seed: 21, speed: 0.4 });
  },
};

export const T03 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.04, drift: 8, hand: 20, roll: 0.012, shake: 1.4 },
  fx: { grain: 0.06, vig: 0.85, bloom: 0.8, sat: 1.05, ab: 0.003, leak: 0.12, leakCol: [1, 0.4, 0.3], con: 1.06 },
  bg(ctx, B) {
    // one continuous approach: a small lit doorway grows until the party fills the frame
    const dw = Math.min(120 * Math.pow(34, clamp(B.u * 1.12)), 1500 + B.u * 500), dh = dw * 1.75, cx = W / 2, cy = 900 - Math.min(B.u, 1) * 60;
    vgrad(ctx, [[0, "#06060c"], [1, "#0a0710"]]);
    const x0 = cx - dw / 2, x1 = cx + dw / 2, y0 = cy - dh * 0.55, y1 = cy + dh * 0.45;
    const quad = (pts, fillStyle) => { ctx.fillStyle = fillStyle; ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.fill(); };
    const shade = (a) => `rgba(${16 + a * 20},${14 + a * 12},${26 + a * 30},1)`;
    quad([[-200, -200], [W + 200, -200], [x1, y0], [x0, y0]], shade(0)); quad([[-200, H + 200], [W + 200, H + 200], [x1, y1], [x0, y1]], "#120e18");
    quad([[-200, -200], [x0, y0], [x0, y1], [-200, H + 200]], shade(0.6)); quad([[W + 200, -200], [x1, y0], [x1, y1], [W + 200, H + 200]], shade(0.6));
    ctx.save(); ctx.beginPath(); ctx.rect(x0, y0, dw, y1 - y0); ctx.clip();
    vgrad(ctx, [[0, "#3a0f55"], [0.5, "#a3195f"], [1, "#ff9a3a"]], 0, y0, 0, y1);
    const sc = dw / 400;
    ctx.translate(cx, y1); ctx.scale(sc, sc);
    ctx.globalCompositeOperation = "lighter";
    const r = rng(5);
    for (let i = 0; i < 26; i++) glow(ctx, (r() - 0.5) * 360, -r() * 600, 30 + r() * 90, [C.amber, C.magenta, "#8E5CFF", "#18e0ff"][i % 4], 0.5 + 0.4 * Math.sin(B.t * 3 + i));
    ctx.globalCompositeOperation = "source-over";
    for (let row = 0; row < 3; row++) for (let i = 0; i < 6; i++) person(ctx, -170 + i * 68 + row * 28 + Math.sin(B.t * 3 + i + row) * 4, -20 - row * 70, 17 - row * 2, `rgba(10,5,18,1)`, Math.abs(Math.sin(B.t * 4 + i * 1.7)) * -6);
    ctx.restore();
    ctx.strokeStyle = "#07060b"; ctx.lineWidth = Math.max(4, dw * 0.03); ctx.strokeRect(x0, y0, dw, y1 - y0);
    radial(ctx, cx, y1, dw * 1.6, [[0, "rgba(255,150,60,.35)"], [1, "rgba(255,150,60,0)"]], clamp(B.u * 2) * 0.8);
  },
};

export const T04 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.03, drift: 6, hand: 2 },
  fx: { grain: 0.05, vig: 0.6, bloom: 0.6, sat: 1.02 },
  bg(ctx, B) {
    const m = smooth(0.55, 0.9, B.u), sx = lerp(W / 2, W + 20, ease.inOut(smooth(0.5, 0.88, B.u)));
    const room = (x0, x1, flip) => {
      ctx.save(); ctx.beginPath(); ctx.rect(x0, -40, x1 - x0, H + 80); ctx.clip();
      const cool = flip ? 0 : 1 - m * 0.85;
      vgrad(ctx, [[0, mixHex(flip ? "#2a0f2a" : "#0c1530", "#2b1226", 1 - cool)], [1, mixHex(flip ? "#12060f" : "#060a1a", "#150a10", 1 - cool)]]);
      const cx = flip ? 810 : 270, d = flip ? -1 : 1;
      ctx.fillStyle = mixHex("#1b2a55", "#ff9a3a", 1 - cool); ctx.globalAlpha = 0.9; // window with city lights
      ctx.fillRect(cx - 150, 420, 300, 420); ctx.globalAlpha = 1;
      const r = rng(flip ? 3 : 4); ctx.fillStyle = "rgba(255,230,160,.7)";
      for (let i = 0; i < 40; i++) ctx.fillRect(cx - 140 + r() * 280, 430 + r() * 400, 6, 8 * r() + 4);
      ctx.strokeStyle = "#05050a"; ctx.lineWidth = 8; ctx.strokeRect(cx - 150, 420, 300, 420); ctx.beginPath(); ctx.moveTo(cx, 420); ctx.lineTo(cx, 840); ctx.moveTo(cx - 150, 630); ctx.lineTo(cx + 150, 630); ctx.stroke();
      radial(ctx, cx + d * 190, 1140, 520, [[0, flip || m > 0.3 ? "rgba(255,176,32,.5)" : "rgba(120,160,255,.28)"], [1, "rgba(255,176,32,0)"]]);
      ctx.fillStyle = "#0a0a12"; ctx.beginPath(); ctx.roundRect(cx - d * 20 - 160, 1210, 320, 130, 30); ctx.fill(); // sofa
      person(ctx, cx - d * 20, 1250, 38, "#07070d", Math.sin(B.t * 1.4) * 3, flip);
      ctx.fillStyle = "#07070d"; ctx.fillRect(0, 1470, W, 450);
      ctx.restore();
    };
    room(-40, sx, false); room(sx, W + 40, true);
    if (sx < W) { ctx.fillStyle = "#fff"; ctx.shadowColor = "#fff"; ctx.shadowBlur = 30; ctx.fillRect(sx - 3, -40, 6, H + 80); ctx.shadowBlur = 0; }
  },
};

export const T05 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.05, drift: 12, hand: 3 },
  fx: { grain: 0.06, vig: 0.78, bloom: 0.75, con: 1.08, ab: 0.002, gain: [1, 0.98, 1.03] },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#06050d"], [0.6, "#120a22"], [1, "#07050c"]]);
    for (let i = 0; i < 3; i++) rays(ctx, 200 + i * 340 + Math.sin(B.t * 0.5 + i * 2) * 120, -60, { n: 1, len: 2100, alpha: 0.14, color: i === 1 ? C.amber : "#8E5CFF", spin: 0, t: 0, spread: 0.14 });
    const reveal = /face|reveal|unmask/.test(B.tag) ? 0 : 1, r = rng(12);
    for (let row = 0; row < 3; row++) {
      for (let i = 0; i < 4; i++) {
        const depth = 0.75 + row * 0.2, x = 170 + i * 250 + (row % 2) * 80 + Math.sin(B.t * 0.6 + i + row) * 8, y = 1300 + row * 200, size = 70 * depth;
        const lift = clamp((B.t - (0.5 + r() * 0.35) * B.dur) / 0.8), sway = Math.sin(B.t * 1.1 + i * 2) * 5 * depth;
        const skin = SKIN[(i + row * 2) % 6], bob = Math.sin(B.t * 2 + i * 1.3 + row) * 3;
        ctx.save(); ctx.translate(x + sway, y + bob);
        ctx.fillStyle = `rgba(14,10,24,1)`; ctx.beginPath(); ctx.moveTo(-size * 2.1, size * 0.9); ctx.bezierCurveTo(-size * 2.1, -size * 1.2, -size * 1.1, -size * 1.5, 0, -size * 1.5); ctx.bezierCurveTo(size * 1.1, -size * 1.5, size * 2.1, -size * 1.2, size * 2.1, size * 0.9); ctx.fill();
        ctx.fillStyle = mixHex(skin, "#0b0814", 0.62 - lift * 0.45); ctx.beginPath(); ctx.arc(0, -size * 2.5, size, 0, 7); ctx.fill();
        ctx.strokeStyle = rgba(C.amber, 0.35 + lift * 0.3); ctx.lineWidth = 2; ctx.stroke();
        const mm = 1 - ease.out(lift);
        if (mm > 0.01) { ctx.save(); ctx.translate(0, -size * 2.55 - (1 - mm) * size * 2); ctx.rotate((1 - mm) * 0.5); ctx.globalAlpha = mm;
          ctx.fillStyle = "#08070d"; ctx.beginPath(); ctx.roundRect(-size * 1.05, -size * 0.35, size * 2.1, size * 0.85, size * 0.4); ctx.fill(); ctx.strokeStyle = C.amber; ctx.lineWidth = 3; ctx.stroke();
          ctx.fillStyle = "rgba(255,176,32,.6)"; ctx.fillRect(-size * 0.5, -size * 0.05, size * 0.3, 5); ctx.fillRect(size * 0.2, -size * 0.05, size * 0.3, 5); ctx.restore(); }
        if (lift > 0.4) { ctx.strokeStyle = "rgba(20,8,10,.9)"; ctx.lineWidth = 3.5; ctx.globalAlpha = clamp((lift - 0.4) * 2); ctx.beginPath(); ctx.arc(0, -size * 2.3, size * 0.5, 0.25, Math.PI - 0.25); ctx.stroke(); ctx.fillStyle = "rgba(20,8,10,.85)"; ctx.beginPath(); ctx.arc(-size * 0.35, -size * 2.7, 3.5, 0, 7); ctx.arc(size * 0.35, -size * 2.7, 3.5, 0, 7); ctx.fill(); }
        ctx.restore();
      }
    }
    radial(ctx, W / 2, 1650, 800, [[0, "rgba(108,43,255,.22)"], [1, "rgba(108,43,255,0)"]]);
    dust(ctx, B, { n: 40, size: 1.8, alpha: 0.5, seed: 14, speed: 0.5 });
  },
};

// --- T06: tiny isometric renderer so the world has real depth, orbit and shattering glass ---
function iso(B, x, y, z) {
  const th = 0.55 + 0.35 * Math.sin(B.t * 0.16), c = Math.cos(th), s = Math.sin(th), rx = x * c - y * s, ry = x * s + y * c;
  return [W / 2 + (rx - ry) * 104, 1060 + (rx + ry) * 52 - z * 118, rx + ry];
}
function cube(ctx, B, x, y, z, w, d, h, col, alpha = 1) {
  const p = (dx, dy, dz) => iso(B, x + dx, y + dy, z + dz), face = (pts, c) => { ctx.fillStyle = c; ctx.beginPath(); pts.forEach(([px, py], i) => (i ? ctx.lineTo(px, py) : ctx.moveTo(px, py))); ctx.closePath(); ctx.fill(); };
  ctx.save(); ctx.globalAlpha *= alpha;
  face([p(0, 0, h), p(w, 0, h), p(w, d, h), p(0, d, h)], mixHex(col, "#ffffff", 0.22));
  face([p(0, d, 0), p(w, d, 0), p(w, d, h), p(0, d, h)], mixHex(col, "#000000", 0.18));
  face([p(w, 0, 0), p(w, d, 0), p(w, d, h), p(w, 0, h)], mixHex(col, "#000000", 0.38));
  ctx.restore();
}
export const T06 = {
  motifStyle: "clay",
  text: { fam: FONT.head, wt: 800, track: 0.04, shadow: "rgba(30,10,80,.7)" },
  cam: { push: 0.04, drift: 6, roll: 0.002 },
  fx: { grain: 0.03, vig: 0.4, bloom: 0.6, sat: 1.18, con: 1.05, ab: 0.0012 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#2a1470"], [0.45, "#a53dbd"], [0.75, "#ff6e9c"], [1, "#ffb36b"]]);
    radial(ctx, W / 2, 620, 800, [[0, "rgba(255,230,190,.5)"], [1, "rgba(255,230,190,0)"]]);
    const down = smooth(0.25, 0.62, B.u), items = [];
    for (let i = -4; i < 4; i++) for (let j = -4; j < 4; j++) items.push({ k: 0, x: i, y: j, depth: iso(B, i, j, 0)[2] });
    const walls = [-1, 1].map((sd) => ({ k: 1, x: sd * 1.5 - 0.1, y: -3.5, depth: iso(B, sd * 1.5, 0, 0)[2] }));
    const cast = [[-2.6, 0.4, "#ffb020"], [-2.0, -1.4, "#ff2e93"], [2.5, 0.6, "#1fd1c4"], [2.0, -1.2, "#f4efe6"]].map(([x, y, col], i) => ({ k: 2, x: lerp(x, x * 0.25, smooth(0.5, 0.95, B.u)), y, col, i, depth: iso(B, lerp(x, x * 0.25, smooth(0.5, 0.95, B.u)), y, 0)[2] }));
    for (const it of [...items, ...walls, ...cast].sort((a, b) => a.depth - b.depth)) {
      if (it.k === 0) { const p = [iso(B, it.x, it.y, 0), iso(B, it.x + 1, it.y, 0), iso(B, it.x + 1, it.y + 1, 0), iso(B, it.x, it.y + 1, 0)]; ctx.fillStyle = (it.x + it.y) & 1 ? "#7b54ff" : "#6a43ee"; ctx.beginPath(); p.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.fill(); }
      else if (it.k === 1 && down < 1) {
        cube(ctx, B, it.x, it.y, 0, 0.2, 7, 3.2, "#bfe9ff", 0.28 * (1 - down));
        const r = rng(it.x * 9 + 3); // dissolving: shards float up as light
        for (let n = 0; n < 26 * down; n++) { const p = iso(B, it.x, -3 + r() * 6, 0.4 + r() * 2.8 + down * (1 + r() * 4)); glow(ctx, p[0], p[1], 14 + r() * 14, r() > 0.5 ? C.amber : "#fff", 0.55 * (1 - down * 0.6)); }
      } else if (it.k === 2) {
        const p = iso(B, it.x, it.y, 0), bounce = Math.abs(Math.sin(B.t * 5 + it.i)) * 10 * smooth(0.5, 0.6, B.u);
        ctx.fillStyle = "rgba(20,5,60,.3)"; ctx.beginPath(); ctx.ellipse(p[0], p[1], 60, 24, 0, 0, 7); ctx.fill();
        ctx.save(); ctx.translate(p[0], p[1] - bounce); ctx.scale(1.6, 1.6);
        const g = ctx.createLinearGradient(-36, 0, 36, 0); g.addColorStop(0, mixHex(it.col, "#ffffff", 0.3)); g.addColorStop(1, mixHex(it.col, "#000000", 0.25)); ctx.fillStyle = g;
        ctx.beginPath(); ctx.roundRect(-36, -150, 72, 150, 36); ctx.fill(); ctx.fillStyle = "#14101c";
        ctx.beginPath(); ctx.arc(-12, -105, 7, 0, 7); ctx.arc(14, -105, 7, 0, 7); ctx.fill(); ctx.fillStyle = "#fff"; ctx.beginPath(); ctx.arc(-10, -107, 2.5, 0, 7); ctx.arc(16, -107, 2.5, 0, 7); ctx.fill();
        ctx.strokeStyle = "#14101c"; ctx.lineWidth = 4; ctx.lineCap = "round"; ctx.beginPath(); ctx.arc(1, -92, 9, 0.2, Math.PI - 0.2); ctx.stroke(); ctx.restore();
      }
    }
    dust(ctx, B, { n: 40, color: "#fff", size: 2, alpha: 0.6, seed: 31 });
  },
};

export const T07 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.07, glow: 5 },
  cam: { push: 0.02, drift: 6, roll: 0.001 },
  fx: { grain: 0.04, vig: 0.7, bloom: 0.8, thr: 0.62, sat: 1.1, ab: 0.003 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#070713"], [0.4, "#0a0a20"], [1, "#0c0620"]]);
    const rot = 0.22 * Math.sin(B.t * 0.12), D = 900, F = 900, ph = 0.96;
    const P = (px, py) => { const rx = px * Math.cos(rot) - py * Math.sin(rot), ry = px * Math.sin(rot) + py * Math.cos(rot) + 160 - B.t * 14, zz = D + ry * Math.sin(ph), sc = F / Math.max(zz, 60); return [W / 2 + rx * sc, 1150 - ry * Math.cos(ph) * sc, sc]; };
    const line = (pts, col, wid, a) => { ctx.strokeStyle = rgba(col, a); ctx.lineWidth = wid; ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.stroke(); };
    const R = rng(77), N = 14;
    ctx.save(); ctx.lineCap = "round"; ctx.globalCompositeOperation = "lighter";
    for (let g = -N; g <= N; g++) { // streets: a slightly wonky grid, two weights
      const major = g % 4 === 0, jit = (noise(g * 0.8, 3) - 0.5) * 60;
      line([P(g * 120 + jit, -600), P(g * 120 + jit, 2800)], major ? C.magenta : "#8E5CFF", major ? 4 : 1.6, major ? 0.55 : 0.28);
      line([P(-1800, g * 150 + 400 + jit), P(1800, g * 150 + 400 + jit)], major ? C.magenta : "#8E5CFF", major ? 4 : 1.6, major ? 0.55 : 0.28);
    }
    line(Array.from({ length: 30 }, (_, i) => P(-1600 + i * 110, 600 + Math.sin(i * 0.4) * 240 + i * 30)), "#18e0ff", 7, 0.5); // river
    for (let i = 0; i < 46; i++) { // wireframe blocks
      const bx = (R() - 0.5) * 2200, by = R() * 2600 + 100, bw = 50 + R() * 50, bh = 30 + R() * 160;
      const a = P(bx, by), b = P(bx + bw, by), c2 = P(bx + bw, by + bw), d = P(bx, by + bw), h = bh * a[2] * 0.8;
      ctx.strokeStyle = rgba("#8E5CFF", Math.min(0.5, a[2] * 0.4)); ctx.lineWidth = 1.5; ctx.beginPath();
      ctx.moveTo(...a); ctx.lineTo(...b); ctx.lineTo(...c2); ctx.lineTo(...d); ctx.closePath();
      for (const p of [a, b, c2, d]) { ctx.moveTo(p[0], p[1]); ctx.lineTo(p[0], p[1] - h); }
      ctx.moveTo(a[0], a[1] - h); ctx.lineTo(b[0], b[1] - h); ctx.lineTo(c2[0], c2[1] - h); ctx.lineTo(d[0], d[1] - h); ctx.closePath(); ctx.stroke();
    }
    const pins = 6 + Math.floor(B.u * 12);
    for (let i = 0; i < pins; i++) { // pulsing party pins, appearing over time
      const px = (rng(i * 13 + 1)() - 0.5) * 1500, py = 300 + rng(i * 7 + 5)() * 1800, [x, y, s] = P(px, py), k = (B.t * 0.7 + i * 0.37) % 1, born = clamp((B.t - i * 0.5) / 0.5);
      if (s < 0.3 || y > 1700) continue;
      ctx.strokeStyle = rgba(C.amber, (1 - k) * 0.8 * born); ctx.lineWidth = 3; ctx.beginPath(); ctx.ellipse(x, y, (30 + k * 150) * s, (30 + k * 150) * s * 0.4, 0, 0, 7); ctx.stroke();
      line([[x, y], [x, y - 120 * s * born]], C.amber, 4, 0.9);
      glow(ctx, x, y - 120 * s * born, 40 * s, C.amber, 0.9 * born);
    }
    ctx.restore();
    radial(ctx, W / 2, 560, 900, [[0, "rgba(108,43,255,.28)"], [1, "rgba(108,43,255,0)"]]);
  },
};

export const T08 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.07, drift: 16, roll: 0.006, shake: 0.8 },
  fx: { grain: 0.05, vig: 0.65, bloom: 0.95, thr: 0.45, sat: 1.12, leak: 0.28, leakCol: [1, 0.45, 0.18], soft: 0.12, ab: 0.0022 },
  bg(ctx, B) {
    const t = B.t * 0.38; // 240fps feel: everything runs at a third of real speed
    vgrad(ctx, [[0, "#12061f"], [0.5, "#3a0f4d"], [1, "#a8341f"]]);
    aurora(ctx, { t }, [rgba(C.magenta, 0.35), rgba(C.ultraviolet, 0.4), rgba(C.amber, 0.3)], { speed: 0.5, seed: 9 });
    bokeh(ctx, { t }, { n: 26, colors: [C.amber, C.magenta, "#8E5CFF", "#ffd9a0"], rmin: 50, rmax: 200, alpha: 0.4, shape: "hex", seed: 5, speed: 1 });
    const cols = [C.amber, C.magenta, "#8E5CFF", C.bone, "#18e0ff"], far = layer("confFar", W, H), near = layer("confNear", W, H);
    const piece = (c, r, i, depth, sz) => {
      const x = (r() * (W + 200) + Math.sin(t * 1.4 + i) * 60 * depth) % (W + 200) - 100, y = ((r() * (H + 300) + t * 150 * depth) % (H + 300)) - 150, spin = t * (2 + r() * 3) + i;
      c.save(); c.translate(x, y); c.rotate(spin); c.scale(1, Math.cos(spin * 1.3)); c.fillStyle = cols[i % 5]; c.globalAlpha = 0.9;
      if (i % 3 === 0) { c.beginPath(); c.arc(0, 0, sz / 2, 0, 7); c.fill(); } else c.fillRect(-sz / 2, -sz / 4, sz, sz / 2); c.restore();
    };
    const r1 = rng(41), r2 = rng(42), n = 40 + Math.floor(B.k * 50);
    for (let i = 0; i < n; i++) piece(far.ctx, r1, i, 0.6, 20);
    for (let i = 0; i < 12; i++) piece(near.ctx, r2, i, 1.5, 70);
    ctx.drawImage(far.canvas, 0, 0, W, H);
    ctx.save(); ctx.filter = "blur(14px)"; ctx.drawImage(near.canvas, 0, 0, W, H); ctx.restore();
    ctx.save(); ctx.globalCompositeOperation = "lighter"; // anamorphic streak
    const sg = ctx.createLinearGradient(0, 0, W, 0); sg.addColorStop(0, "rgba(255,150,60,0)"); sg.addColorStop(0.5, "rgba(255,190,120,.16)"); sg.addColorStop(1, "rgba(255,150,60,0)");
    ctx.fillStyle = sg; ctx.fillRect(0, 880 + Math.sin(t) * 120, W, 6); ctx.restore();
  },
};

export const T09 = {
  motifStyle: "flat",
  text: { fam: FONT.mono, wt: 700, track: 0.04, shadow: "rgba(0,0,0,.8)" },
  cam: { push: 0.02, drift: 5, hand: 7, roll: 0.004 },
  fx: { grain: 0.12, vig: 0.7, bloom: 0.5, sat: 0.78, con: 1.1, gain: [1.07, 1, 0.9], vhs: 1, scan: 0.7, soft: 0.45, ab: 0.0045, leak: 0.1 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#191622"], [0.6, "#241a1c"], [1, "#0e0a0c"]]);
    radial(ctx, 220, 780, 700, [[0, "rgba(255,170,80,.5)"], [1, "rgba(255,170,80,0)"]]); // practical lamp
    ctx.fillStyle = "#0d0b12"; ctx.fillRect(700, 420, 360, 520); // shelf
    ctx.fillStyle = "#2b2230"; for (let i = 0; i < 4; i++) ctx.fillRect(700, 520 + i * 120, 360, 10);
    const r = rng(9); for (let i = 0; i < 14; i++) { ctx.fillStyle = mixHex("#3a2a44", "#9a5a3a", r()); ctx.fillRect(716 + (i % 7) * 48, 440 + Math.floor(i / 7) * 120 + 20, 36, 70 + r() * 20); }
    ctx.fillStyle = "#3a2a2a"; ctx.fillRect(120, 560, 260, 330); ctx.fillStyle = "#6a3a4a"; ctx.fillRect(138, 578, 224, 294); // poster
    person(ctx, W / 2, 1460, 78, "#0a080e", Math.sin(B.t * 1.6) * 4);
    ctx.fillStyle = "#0b090d"; ctx.fillRect(0, 1480, W, 440);
    const blink = Math.floor(B.t * 1.2) % 2 === 0, tc = Math.floor(B.t);
    ctx.fillStyle = "#ff3b3b"; if (blink) { ctx.beginPath(); ctx.arc(120, 262, 13, 0, 7); ctx.fill(); }
    ctx.fillStyle = "#f4efe6"; ctx.font = `700 38px ${FONT.mono}`; ctx.letterSpacing = "3px"; ctx.textAlign = "left"; ctx.textBaseline = "middle";
    ctx.fillText("REC", 150, 264); ctx.fillText(`00:${String(Math.floor(tc / 60)).padStart(2, "0")}:${String(tc % 60).padStart(2, "0")}`, 110, 318);
    ctx.fillText("SP ▶", 110, 372);
  },
};

function miniPolaroid(ctx, x, y, s, rot, hue) {
  ctx.save(); ctx.translate(x, y); ctx.rotate(rot); ctx.scale(s, s);
  ctx.shadowColor = "rgba(0,0,0,.5)"; ctx.shadowBlur = 24; ctx.shadowOffsetY = 10; ctx.fillStyle = "#f6f1e7"; ctx.fillRect(-130, -155, 260, 310); ctx.shadowColor = "transparent";
  const g = ctx.createLinearGradient(-110, -135, 110, 80); g.addColorStop(0, `hsl(${hue},70%,45%)`); g.addColorStop(1, `hsl(${hue + 50},80%,60%)`); ctx.fillStyle = g; ctx.fillRect(-112, -137, 224, 224);
  ctx.fillStyle = "rgba(10,5,15,.85)"; ctx.beginPath(); ctx.arc(-36, -40, 26, 0, 7); ctx.arc(40, -30, 24, 0, 7); ctx.fill();
  ctx.beginPath(); ctx.arc(-36, 87, 56, Math.PI, 0); ctx.moveTo(100, 87); ctx.arc(46, 87, 54, 0, Math.PI, true); ctx.fill(); ctx.restore();
}
export const T10 = {
  motifStyle: "paper",
  step: 10,
  text: { fam: FONT.hand, wt: 400, track: 0.03, shadow: "rgba(0,0,0,.75)", scale: 1.05 },
  cam: { push: 0.02, drift: 4, hand: 0, roll: 0.002, shake: 0.5 },
  fx: { grain: 0.1, vig: 0.7, bloom: 0.45, sat: 0.95, gain: [1.06, 1, 0.9], leak: 0.14, ab: 0.0015 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#1a100c"], [1, "#0d0807"]]);
    ctx.save(); ctx.globalAlpha = 0.35; // wood grain
    for (let i = 0; i < 46; i++) { const y = (i / 46) * H; ctx.strokeStyle = `rgba(${60 + noise(i, 0) * 50},${34 + noise(i, 1) * 20},20,.5)`; ctx.lineWidth = 2 + noise(i, 2) * 8; ctx.beginPath(); ctx.moveTo(0, y); ctx.bezierCurveTo(350, y + noise(i, 3) * 40 - 20, 700, y + noise(i, 4) * 40 - 20, W, y); ctx.stroke(); }
    ctx.restore();
    radial(ctx, 540, 820, 1000, [[0, "rgba(255,200,120,.3)"], [1, "rgba(255,200,120,0)"]]);
    const r = rng(15), spots = [[190, 330], [880, 360], [160, 1000], [920, 1060], [220, 1480], [860, 1500], [540, 1530], [140, 640], [930, 700]];
    spots.forEach(([x, y], i) => {
      const born = (i * 0.9 + 0.3), k = clamp((B.st - born) / 0.4), jx = (r() - 0.5) * 40, rot = (r() - 0.5) * 0.7, hue = 260 + r() * 100;
      if (k <= 0) return;
      miniPolaroid(ctx, x + jx, y - (1 - ease.out(k)) * 200 + (Math.floor(B.st * 10 + i) % 2) * 2, 0.62 + 0.08 * (i % 3), rot + (1 - k) * 0.3, hue);
    });
    ctx.fillStyle = "rgba(0,0,0,.4)"; ctx.fillRect(0, 0, W, H); radial(ctx, 540, 900, 700, [[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,.25)"]]);
  },
};

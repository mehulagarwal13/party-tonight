// Treatments T21-T30.
import { C, FONT } from "./style.js";
import { W, H, clamp, lerp, smooth, ease, rng, noise, fbm, glow, layer, rgba, mixHex, ramp } from "./util.js";
import { fill, vgrad, radial, dust, bokeh, aurora, rays, grid, person, field } from "./blocks.js";

const rgb = (a) => `rgb(${a.map(Math.round).join(",")})`;

export const T21 = {
  motifStyle: "glow",
  text: { fam: FONT.mono, wt: 700, track: 0.1, glow: 9 },
  cam: { push: 0.04, drift: 6, roll: 0.01 },
  fx: { grain: 0.05, vig: 0.7, bloom: 1, sat: 1.05, scan: 0.12, ab: 0.0025 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#06060f"], [1, "#0a0820"]]);
    const cx = 540, cy = 900, R = 470, sweepA = B.t * 1.5;
    ctx.strokeStyle = "rgba(142,92,255,.35)"; ctx.lineWidth = 2;
    for (let i = 1; i <= 5; i++) { ctx.beginPath(); ctx.arc(cx, cy, (R * i) / 5, 0, 7); ctx.stroke(); }
    for (let i = 0; i < 72; i++) { const a = (i / 72) * 6.283, l = i % 6 ? 14 : 30; ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * R, cy + Math.sin(a) * R); ctx.lineTo(cx + Math.cos(a) * (R + l), cy + Math.sin(a) * (R + l)); ctx.stroke(); }
    ctx.beginPath(); ctx.moveTo(cx - R - 40, cy); ctx.lineTo(cx + R + 40, cy); ctx.moveTo(cx, cy - R - 40); ctx.lineTo(cx, cy + R + 40); ctx.stroke();
    const cg = ctx.createConicGradient(sweepA - 1.4, cx, cy); cg.addColorStop(0, "rgba(255,176,32,0)"); cg.addColorStop(0.22, "rgba(255,176,32,.42)"); cg.addColorStop(0.2201, "rgba(255,176,32,0)"); cg.addColorStop(1, "rgba(255,176,32,0)");
    ctx.save(); ctx.beginPath(); ctx.arc(cx, cy, R, 0, 7); ctx.clip(); ctx.fillStyle = cg; ctx.fillRect(cx - R, cy - R, R * 2, R * 2); ctx.restore();
    ctx.strokeStyle = C.amber; ctx.lineWidth = 4; ctx.shadowColor = C.amber; ctx.shadowBlur = 20; ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.cos(sweepA) * R, cy + Math.sin(sweepA) * R); ctx.stroke(); ctx.shadowBlur = 0;
    const r = rng(71), n = 4 + Math.floor(B.u * 10); // pings: bright when the sweep has just passed
    for (let i = 0; i < n; i++) {
      const a = r() * 6.283, d = 0.25 + r() * 0.7, since = (((sweepA - a) % 6.283) + 6.283) % 6.283, life = Math.exp(-since / 1.6);
      const x = cx + Math.cos(a) * R * d, y = cy + Math.sin(a) * R * d;
      glow(ctx, x, y, 34 + 24 * life, i % 3 ? C.amber : C.magenta, 0.35 + 0.65 * life);
      ctx.strokeStyle = rgba(C.amber, 0.7 * life); ctx.lineWidth = 3; ctx.beginPath(); ctx.arc(x, y, 12 + (1 - life) * 70, 0, 7); ctx.stroke();
    }
    glow(ctx, cx, cy, 30, C.bone, 0.9);
  },
};

export const T22 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.06, drift: 8, roll: 0.003 },
  fx: { grain: 0.05, vig: 0.6, bloom: 0.8, thr: 0.62, sat: 1.12, ab: 0.0022 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#04040c"], [0.6, "#1a0b3d"], [0.82, "#4b1060"], [1, "#07040f"]]);
    const cols = [C.amber, C.magenta, "#8E5CFF", C.bone, "#18e0ff"];
    ctx.save(); ctx.globalCompositeOperation = "lighter";
    const rate = 0.9 + 1.6 * B.k, total = Math.floor(B.t * rate) + 1; // burst schedule gets denser with intensity
    for (let b = Math.max(0, total - 6); b <= total; b++) {
      const r = rng(b * 91 + 5), bt = b / rate, k = B.t - bt; if (k < 0 || k > 2.6) continue;
      const cx = 140 + r() * 800, cy = 330 + r() * 700, col = cols[b % 5], n = 70;
      for (let i = 0; i < n; i++) {
        const a = (i / n) * 6.283 + r() * 0.08, v = 220 + r() * 220;
        for (let tr = 0; tr < 8; tr++) {
          const kk = Math.max(0, k - tr * 0.022), d = (1 - Math.exp(-2.8 * kk)) / 2.8, x = cx + Math.cos(a) * v * d * 2.3, y = cy + Math.sin(a) * v * d * 2.3 + 150 * kk * kk;
          glow(ctx, x, y, 14 - tr, col, clamp(1.1 - k * 0.42) * (1 - tr / 8) * 0.85);
        }
      }
      if (k < 0.3) glow(ctx, cx, cy, 380 * (1 - k * 2), col, (0.3 - k) * 2.5);
    }
    ctx.restore();
    const r = rng(17), lit = smooth(0, 0.9, B.u); // skyline whose windows light up
    ctx.fillStyle = "#05030a"; let x = -20;
    while (x < W + 20) { const w = 60 + r() * 90, h = 160 + r() * 380; ctx.fillRect(x, 1560 - h, w, h + 400);
      for (let wy = 1560 - h + 24; wy < 1580; wy += 34) for (let wx = x + 12; wx < x + w - 14; wx += 26) if (r() < lit * 0.7) { ctx.fillStyle = r() > 0.5 ? "rgba(255,200,110,.9)" : "rgba(255,150,200,.8)"; ctx.fillRect(wx, wy, 10, 14); }
      ctx.fillStyle = "#05030a"; x += w + 4; }
    radial(ctx, W / 2, 1560, 900, [[0, `rgba(255,120,60,${0.25 * lit})`], [1, "rgba(255,120,60,0)"]]);
  },
};

const paperCache = {};
export const T23 = {
  motifStyle: "paper",
  step: 12,
  text: { fam: FONT.head, wt: 800, track: 0.04, shadow: "rgba(255,255,255,.35)", map: { bone: "#1b1530", amber: "#b3470a", magenta: "#c20f6a", ghost: "#5a5470", ultraviolet: "#4a1fd0" } },
  cam: { push: 0.02, drift: 4, shake: 0.5 },
  fx: { grain: 0.06, vig: 0.35, bloom: 0.15, thr: 0.8, sat: 1.0, ab: 0.001 },
  bg(ctx, B) {
    fill(ctx, "#eadcc3");
    const r = rng(300); ctx.fillStyle = "rgba(120,90,50,.1)"; for (let i = 0; i < 700; i++) ctx.fillRect(r() * W, r() * H, 2 + r() * 3, 1 + r() * 2); // paper fibre
    const bands = [["#6C2BFF", 380, 0.7], ["#FF2E93", 700, 0.9], ["#FFB020", 1050, 1.1], ["#1fd1c4", 1400, 0.8]];
    bands.forEach(([col, y0, sp], i) => {
      const st = B.st * sp; ctx.save(); ctx.shadowColor = "rgba(40,20,10,.4)"; ctx.shadowBlur = 24; ctx.shadowOffsetY = 12; ctx.fillStyle = col;
      ctx.beginPath(); ctx.moveTo(-40, y0 + 320);
      for (let x = -40; x <= W + 40; x += 36) ctx.lineTo(x, y0 + Math.sin(x * 0.011 + i * 2 + st * 0.3) * 50 + (noise(x * 0.05, i) - 0.5) * 30);
      ctx.lineTo(W + 40, y0 + 320); ctx.fill(); ctx.restore();
    });
    ctx.fillStyle = "rgba(234,220,195,.82)"; ctx.fillRect(0, 0, W, H); // keep the cut paper behind a calm cream sheet so type stays legible
    const faces = Math.floor(smooth(0.05, 0.9, B.u) * 8), skin = ["#c58c6a", "#8d5a3f", "#e0b08a", "#a8704f"];
    for (let i = 0; i < faces; i++) {
      const x = 130 + (i % 4) * 270, y = 1230 + Math.floor(i / 4) * 240 + Math.sin(B.st * 2 + i) * 3, k = ease.back(clamp((B.st - 0.4 - i * 0.2) / 0.4));
      ctx.save(); ctx.translate(x, y); ctx.scale(k, k); ctx.shadowColor = "rgba(40,20,10,.45)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 8;
      ctx.fillStyle = ["#6C2BFF", "#FF2E93", "#FFB020", "#1fd1c4"][i % 4]; ctx.beginPath(); ctx.arc(0, 110, 100, Math.PI, 0); ctx.fill(); // shoulders
      ctx.fillStyle = skin[i % 4]; ctx.beginPath(); ctx.arc(0, 0, 70, 0, 7); ctx.fill(); ctx.fillStyle = "#1b1530"; ctx.beginPath(); ctx.arc(0, -22, 72, Math.PI, 0); ctx.fill();
      ctx.shadowColor = "transparent"; ctx.fillStyle = "#1b1530"; const look = clamp((B.st - 1.2 - i * 0.2) / 0.3); ctx.beginPath(); ctx.arc(-24, 4 - look * 6, 6, 0, 7); ctx.arc(24, 4 - look * 6, 6, 0, 7); ctx.fill();
      ctx.restore();
    }
  },
};

export const T24 = {
  motifStyle: "glow",
  text: { fam: FONT.body, wt: 700, track: 0.02 },
  cam: { push: 0.03, drift: 5 },
  fx: { grain: 0.04, vig: 0.6, bloom: 0.9, sat: 1.1 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#0b0618"], [1, "#12082a"]]);
    const m = ease.inOut(smooth(0.55, 0.85, B.u)), N = 49, cx = W / 2, cy = 900, r = rng(24);
    radial(ctx, cx, cy, 900, [[0, rgba(C.ultraviolet, 0.25 + 0.2 * m)], [1, "rgba(0,0,0,0)"]]);
    for (let i = 0; i < N; i++) {
      const x = 80 + i * ((W - 160) / (N - 1)), sp = 0.15 + 0.85 * Math.pow(noise(i * 0.35, B.t * 0.9), 1.4) * (0.4 + 0.6 * Math.abs(Math.sin(i * 0.55 + B.t * 5.5)));
      const wave = 30 + 460 * sp * (1 - Math.abs(i - N / 2) / (N * 0.7)), build = 120 + r() * 520 * (0.3 + 0.7 * Math.abs(Math.sin(i * 0.31))), h = lerp(wave, build, m), w = lerp(12, 19, m);
      const top = lerp(cy - h / 2, 1450 - h, m), g = ctx.createLinearGradient(0, top, 0, top + h);
      g.addColorStop(0, m > 0.5 ? "#2a1a5a" : C.amber); g.addColorStop(1, m > 0.5 ? "#150b30" : C.magenta);
      ctx.fillStyle = g; ctx.shadowColor = rgba(C.magenta, 0.5 * (1 - m)); ctx.shadowBlur = 18; ctx.beginPath(); ctx.roundRect(x - w / 2, top, w, h, lerp(7, 2, m)); ctx.fill(); ctx.shadowBlur = 0;
      if (m > 0.4) { ctx.fillStyle = `rgba(255,200,110,${(m - 0.4) * 1.4})`; for (let wy = top + 20; wy < 1440; wy += 28) if ((Math.floor(wy / 28) + i * 3) % 4) ctx.fillRect(x - 3, wy, 6, 10); }
    }
    if (m > 0.7) for (let i = 0; i < 20; i++) glow(ctx, 80 + r() * 920, 1000 + r() * 400, 40 + 30 * Math.sin(B.t * 3 + i), [C.amber, C.magenta, "#8E5CFF"][i % 3], 0.4 * (m - 0.7) * 3);
    ctx.fillStyle = "rgba(255,255,255,.1)"; ctx.beginPath(); ctx.roundRect(120, 1500, 840, 64, 32); ctx.fill(); // voice-note chip
    ctx.fillStyle = C.amber; ctx.beginPath(); ctx.arc(158, 1532, 20, 0, 7); ctx.fill(); ctx.fillStyle = "#14101c"; ctx.beginPath(); ctx.moveTo(151, 1521); ctx.lineTo(151, 1543); ctx.lineTo(171, 1532); ctx.fill();
    ctx.fillStyle = "rgba(255,255,255,.3)"; ctx.fillRect(200, 1530, 700, 4); ctx.fillStyle = C.amber; ctx.fillRect(200, 1529, 700 * B.u, 6);
  },
};

export const T25 = {
  motifStyle: "clay",
  step: 8,
  text: { fam: FONT.head, wt: 800, track: 0.05, shadow: "rgba(50,10,70,.85)" },
  cam: { push: 0.02, drift: 3, shake: 0.5 },
  fx: { grain: 0.07, vig: 0.55, bloom: 0.4, sat: 1.0, gain: [1.04, 1, 0.97] },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#4b2a66"], [1, "#2a1540"]]);
    radial(ctx, 540, 700, 900, [[0, "rgba(255,200,150,.2)"], [1, "rgba(255,200,150,0)"]]);
    const r = rng(25), cols = ["#ff7aa8", "#ffc15e", "#7a6cff", "#5ed6c4", "#f4efe6", "#ff8a5e"];
    for (let i = 0; i < 9; i++) { // clay lumps; each stop-motion frame nudges them a little
      const j = (n) => (noise(B.st * 9 + i * 3, n) - 0.5) * 14, x = r() * W + j(1), y = 260 + r() * 1400 + Math.sin(B.st * 0.8 + i) * 30 + j(2), s = 70 + r() * 110, rot = j(3) * 0.01;
      ctx.save(); ctx.translate(x, y); ctx.rotate(rot); const g = ctx.createRadialGradient(-s * 0.3, -s * 0.35, s * 0.1, 0, 0, s * 1.1); g.addColorStop(0, mixHex(cols[i % 6], "#ffffff", 0.35)); g.addColorStop(0.6, cols[i % 6]); g.addColorStop(1, mixHex(cols[i % 6], "#000000", 0.35));
      ctx.globalAlpha = 0.55; ctx.fillStyle = g; ctx.shadowColor = "rgba(0,0,0,.4)"; ctx.shadowBlur = 24; ctx.shadowOffsetY = 14; ctx.beginPath(); ctx.ellipse(0, 0, s * (1 + 0.08 * Math.sin(i)), s * 0.85, 0, 0, 7); ctx.fill(); ctx.restore();
    }
    ctx.fillStyle = "rgba(42,21,64,.45)"; ctx.fillRect(0, 0, W, H);
  },
};

export const T26 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.07 },
  cam: { push: 0.03, drift: 4 },
  fx: { grain: 0.05, vig: 0.7, bloom: 0.9, thr: 0.5, sat: 1.15, ab: 0.002 },
  bg(ctx, B) {
    fill(ctx, "#020206");
    const cols = [C.amber, C.magenta, "#8E5CFF", "#18e0ff", C.bone];
    ctx.save(); ctx.globalCompositeOperation = "lighter"; ctx.lineCap = "round"; ctx.lineJoin = "round";
    for (let j = 0; j < 5; j++) { // long-exposure trails: the last 2.4 s of each moving light
      const P = (t) => [W / 2 + Math.sin(t * (0.5 + j * 0.13) + j * 1.7) * (330 + j * 40), 880 + Math.sin(t * (0.37 + j * 0.11) * 1.3 + j) * 520 * (1 - j * 0.08) + Math.sin(t * 1.9 + j) * 60];
      for (let s = 0; s < 70; s++) {
        const t0 = B.t - (s / 70) * 2.4, t1 = B.t - ((s + 1) / 70) * 2.4, a = P(t0), b = P(t1), k = 1 - s / 70;
        ctx.strokeStyle = rgba(cols[j], 0.75 * k * k); ctx.lineWidth = 3 + 11 * k; ctx.beginPath(); ctx.moveTo(...a); ctx.lineTo(...b); ctx.stroke();
      }
      const h = P(B.t); glow(ctx, h[0], h[1], 60, cols[j], 1);
    }
    if (/card|invite/.test(B.tag)) { // trace the invitation card in the air
      const pts = [[300, 640], [780, 640], [780, 1180], [300, 1180], [300, 640]], total = 2000, drawn = total * ease.inOut(clamp(B.sp * 1.5)); let acc = 0;
      ctx.strokeStyle = C.amber; ctx.lineWidth = 10; ctx.shadowColor = C.amber; ctx.shadowBlur = 30; ctx.beginPath(); ctx.moveTo(...pts[0]);
      for (let i = 1; i < pts.length; i++) { const len = Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]), take = clamp((drawn - acc) / len); ctx.lineTo(lerp(pts[i - 1][0], pts[i][0], take), lerp(pts[i - 1][1], pts[i][1], take)); acc += len; if (take < 1) break; }
      ctx.stroke();
    }
    ctx.restore();
    const r = rng(26); for (let i = 0; i < 26; i++) glow(ctx, r() * W, 1500 + r() * 240, 30 + r() * 50, [C.amber, C.magenta, "#8E5CFF"][i % 3], 0.18 + 0.1 * Math.sin(B.t + i));
  },
};

export const T27 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.05, shadow: "rgba(10,0,50,.9)" },
  cam: { push: 0.03, drift: 6 },
  fx: { grain: 0.05, vig: 0.55, bloom: 0.7, sat: 1.08 },
  bg(ctx, B) {
    const warm = smooth(0, 1, B.u), stops = [[0, "#050a3a"], [0.22, "#1a2fb0"], [0.42, "#6C2BFF"], [0.58, "#FF2E93"], [0.8, "#FFB020"], [1, "#fff4d0"]];
    const src = Array.from({ length: 16 }, (_, i) => { const r = rng(i * 11 + 3); return [r(), 0.12 + r() * 0.76, 0.05 + r() * 0.1, i / 16]; });
    field(ctx, (x, y) => {
      let v = 0.1 + 0.2 * fbm(x * 3 + B.t * 0.05, y * 4, B.t * 0.05);
      for (const [sx, sy, rad, born] of src) { const on = smooth(born * 0.8, born * 0.8 + 0.2, B.u), d2 = ((x - sx) * 0.56) ** 2 + ((y - sy) * 1) ** 2 * 0.31; v += on * Math.exp(-d2 / (rad * rad * 0.9)) * (0.55 + 0.15 * Math.sin(B.t * 2 + sx * 9)); }
      return ramp(stops, v * (0.42 + 0.36 * warm) * 0.66);
    }, { w: 90, h: 160 });
    grid(ctx, { step: 90, color: "rgba(255,255,255,.07)", lw: 1.5 });
    ctx.strokeStyle = "rgba(255,255,255,.35)"; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(W / 2, 900, 120, 0, 7); ctx.moveTo(W / 2 - 180, 900); ctx.lineTo(W / 2 - 80, 900); ctx.moveTo(W / 2 + 80, 900); ctx.lineTo(W / 2 + 180, 900); ctx.stroke();
    ctx.fillStyle = "rgba(255,255,255,.55)"; ctx.font = `600 24px ${FONT.mono}`; ctx.letterSpacing = "3px"; ctx.textAlign = "left"; ctx.fillText(`${(8 + warm * 24).toFixed(1)}° AVG`, 100, 1560);
  },
};

export const T28 = {
  motifStyle: "flat",
  text: { fam: FONT.serif, wt: 700, track: 0.02, shadow: "rgba(30,10,0,.8)", scale: 1.0 },
  cam: { push: 0.05, drift: 6, hand: 3 },
  fx: { grain: 0.1, vig: 0.7, bloom: 0.6, sat: 0.9, bars: 0.075, gain: [1.07, 1.0, 0.9], lift: [0.03, 0.02, 0], con: 1.05 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#3b2a3a"], [0.35, "#c4642a"], [0.62, "#f2b45a"], [1, "#2b1a10"]]);
    glow(ctx, 540, 820, 520, "#ffe0a0", 0.95); ctx.fillStyle = "#fff1cc"; ctx.beginPath(); ctx.arc(540, 820, 120, 0, 7); ctx.fill();
    const layers = [["#8a4a2a", 1000, 0.4, 0.004], ["#5a3018", 1160, 0.7, 0.007], ["#2a160a", 1330, 1, 0.011]];
    layers.forEach(([col, y0, par, f], i) => { ctx.fillStyle = col; ctx.beginPath(); ctx.moveTo(-40, H); for (let x = -40; x <= W + 40; x += 30) ctx.lineTo(x, y0 + Math.sin(x * f + i * 4 + B.t * 0.02 * par) * 90 * par + noise(x * 0.01, i) * 60); ctx.lineTo(W + 40, H); ctx.fill(); });
    ctx.strokeStyle = "#140a05"; ctx.lineWidth = 5; ctx.lineCap = "round"; const r = rng(28); // swaying grass
    for (let i = 0; i < 90; i++) { const x = r() * W, h = 80 + r() * 150, sw = Math.sin(B.t * 1.3 + i) * 18; ctx.beginPath(); ctx.moveTo(x, 1640); ctx.quadraticCurveTo(x + sw * 0.4, 1640 - h / 2, x + sw, 1640 - h); ctx.stroke(); }
    ctx.strokeStyle = "#1a0d06"; ctx.lineWidth = 4; for (let i = 0; i < 5; i++) { const x = ((B.t * (60 + i * 14) + i * 280) % (W + 200)) - 100, y = 520 + i * 70 + Math.sin(B.t * 2 + i) * 20, f = Math.sin(B.t * 9 + i) * 12; ctx.beginPath(); ctx.moveTo(x - 24, y - f); ctx.lineTo(x, y); ctx.lineTo(x + 24, y - f); ctx.stroke(); } // birds
    const sp = rng(Math.floor(B.t * 12)); ctx.fillStyle = "rgba(255,245,220,.5)"; for (let i = 0; i < 14; i++) ctx.fillRect(sp() * W, sp() * H, 1 + sp() * 3, 1 + sp() * 4); // film dust, re-rolled at 12 fps
    if (sp() > 0.7) { ctx.fillStyle = "rgba(255,245,220,.18)"; ctx.fillRect(sp() * W, 0, 2, H); }
  },
};

export const T29 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.02, drift: 2, hand: 5, roll: 0.002 },
  fx: { grain: 0.06, vig: 0.65, bloom: 0.5, sat: 0.85, gain: [0.96, 1.02, 0.98], lift: [0, 0.015, 0.01] },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#26302e"], [1, "#161c1b"]]);
    for (let x = 0; x < W; x += 18) { ctx.fillStyle = `rgba(255,255,255,${0.012 + 0.02 * noise(x * 0.1, 1)})`; ctx.fillRect(x, 0, 8, H); } // brushed steel wall
    const last = B.si === B.spec.scenes.length - 1, open = last ? ease.out(clamp(B.lt / 0.8)) * 300 : 14 + 10 * Math.sin(B.t * 2) * (B.kick > 0.2 ? 1 : 0.3);
    const dx0 = 200, dx1 = 880, dy0 = 420, dy1 = 1500, mid = W / 2;
    ctx.fillStyle = "#8a7f5a"; ctx.fillRect(dx0 - 20, dy0 - 20, dx1 - dx0 + 40, dy1 - dy0 + 20); // lit corridor behind the doors
    
    for (const s of [-1, 1]) { // the two doors
      const w = (dx1 - dx0) / 2, px = s < 0 ? dx0 - open : mid + open; ctx.save(); ctx.beginPath(); ctx.rect(dx0 - 40, dy0 - 40, dx1 - dx0 + 80, dy1 - dy0 + 40); ctx.clip();
      const g = ctx.createLinearGradient(px, 0, px + w, 0); g.addColorStop(0, "#4d5755"); g.addColorStop(0.5, "#7d8886"); g.addColorStop(1, "#444d4b"); ctx.fillStyle = g; ctx.fillRect(px, dy0, w, dy1 - dy0);
      ctx.fillStyle = "rgba(0,0,0,.25)"; ctx.fillRect(px + (s < 0 ? w - 6 : 0), dy0, 6, dy1 - dy0); ctx.restore();
    }
    ctx.strokeStyle = "#0e1413"; ctx.lineWidth = 14; ctx.strokeRect(dx0 - 20, dy0 - 20, dx1 - dx0 + 40, dy1 - dy0 + 20);
    ctx.save(); ctx.globalCompositeOperation = "lighter"; const lg = ctx.createLinearGradient(0, 0, 0, 260); lg.addColorStop(0, "rgba(220,255,240,.55)"); lg.addColorStop(1, "rgba(220,255,240,0)"); ctx.fillStyle = lg; ctx.fillRect(0, 0, W, 260); ctx.restore(); // ceiling panel
    const floor = 1 + Math.min(11, Math.floor(B.u * 12)); // call panel + floor readout on the right wall
    ctx.fillStyle = "#0b0f0e"; ctx.beginPath(); ctx.roundRect(918, 640, 130, 300, 18); ctx.fill();
    ctx.fillStyle = C.amber; ctx.font = `800 64px ${FONT.mono}`; ctx.textAlign = "center"; ctx.shadowColor = C.amber; ctx.shadowBlur = 16; ctx.fillText(String(floor), 983, 730); ctx.shadowBlur = 0;
    for (let i = 0; i < 4; i++) { ctx.fillStyle = i === floor % 4 ? C.amber : "#2a3330"; ctx.beginPath(); ctx.arc(983, 790 + i * 36, 11, 0, 7); ctx.fill(); }
    ctx.fillStyle = "#0e1413"; ctx.fillRect(0, 1500, W, 420); radial(ctx, mid, 1500, 700, [[0, "rgba(200,255,230,.12)"], [1, "rgba(200,255,230,0)"]]);
  },
};

export const T30 = {
  motifStyle: "flat",
  text: { fam: FONT.cap, wt: 700, track: 0.16, shadow: "rgba(0,0,0,.85)", scale: 0.92 },
  cam: { push: 0.08, drift: 8 },
  fx: { grain: 0.07, vig: 0.8, bloom: 1.0, thr: 0.45, sat: 1.0, bars: 0.085, gain: [1.06, 1.0, 0.94], lift: [0, 0.02, 0.05], con: 1.12, ab: 0.002 },
  bg(ctx, B) {
    fill(ctx, "#030308");
    const fl = 0.8 + 0.2 * noise(B.t * 2, 3), lx = 880 - B.sp * 160, ly = 120;
    ctx.save(); ctx.globalCompositeOperation = "lighter";
    const beam = ctx.createLinearGradient(lx, ly, 160, 1600); beam.addColorStop(0, `rgba(255,170,90,${0.26 * fl})`); beam.addColorStop(1, "rgba(255,170,90,0)");
    ctx.fillStyle = beam; ctx.beginPath(); ctx.moveTo(lx - 30, ly); ctx.lineTo(lx + 60, ly); ctx.lineTo(W, 1700); ctx.lineTo(-80, 1700); ctx.fill();
    glow(ctx, lx, ly, 360, "#ffb070", 0.9 * fl); // anamorphic flare: bright core with a long horizontal streak
    const st = ctx.createLinearGradient(0, 0, W, 0); st.addColorStop(0, "rgba(60,200,255,0)"); st.addColorStop(0.5, "rgba(160,220,255,.45)"); st.addColorStop(1, "rgba(60,200,255,0)");
    ctx.fillStyle = st; ctx.fillRect(0, ly - 3, W, 6); ctx.restore();
    radial(ctx, 300, 1500, 900, [[0, "rgba(30,90,130,.35)"], [1, "rgba(30,90,130,0)"]]);
    dust(ctx, B, { n: 90, color: "#ffc58a", size: 2, alpha: 0.9, dir: [10, -34], seed: 30, glowR: 5 });
  },
};

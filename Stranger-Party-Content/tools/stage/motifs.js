// Procedural motif library. Each motif is a list of parts in a +-300 box; the look's motif style
// (glow | flat | paper | clay | blueprint | ink) decides how parts are painted, so one motif can look different every day.
import { C, FONT } from "./style.js";
import { clamp, ease, lerp, layer, rng, noise, rgba, mixHex, ramp, smooth } from "./util.js";

const PAL = { black: "#0d0d16", ink: "#1a1426", wood: "#2a1f3a", amber: C.amber, bone: C.bone, magenta: C.magenta, violet: "#7a3cff", ghost: C.ghost, red: "#ff4a5e", teal: "#1fd1c4", glass: "#cfd8ff" };
const circ = (x, y, r) => `M${x - r},${y}a${r},${r} 0 1 0 ${2 * r},0a${r},${r} 0 1 0 ${-2 * r},0Z`;
const rr = (x, y, w, h, r) => `M${x - w / 2 + r},${y - h / 2}h${w - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 ${-r},${r}h${-(w - 2 * r)}a${r},${r} 0 0 1 ${-r},${-r}v${-(h - 2 * r)}a${r},${r} 0 0 1 ${r},${-r}Z`;
const poly = (pts) => `M${pts.map((p) => p.join(",")).join("L")}Z`;
const pt = (c, d, S) => ({ c, d, ...S });

// part: {d, c: colour name, lw?: stroke width, line?: stroke only, a?: alpha, eo?: even-odd fill, text?, fn?: custom painter(ctx, style, k)}
const MOTIFS = {
  door: () => [
    pt("black", rr(0, 0, 350, 570, 14), { a: 0.9 }), pt("wood", rr(0, 10, 300, 530, 8)),
    ...[[-0, -150], [0, 100]].flatMap(([x, y]) => [pt("ink", rr(x, y, 220, y < 0 ? 170 : 230, 8), { lw: 4, line: true, a: 0.7 })]),
    pt("amber", circ(105, 20, 15)), pt("amber", circ(0, -228, 9), { line: true, lw: 4 }),
    { fn: (c) => { const g = c.createLinearGradient(0, 255, 0, 330); g.addColorStop(0, "rgba(255,176,32,.95)"); g.addColorStop(1, "rgba(255,176,32,0)"); c.fillStyle = g; c.fillRect(-150, 255, 300, 90); } },
  ],
  invite: (t) => [
    { rot: -0.13 }, pt("black", rr(0, 0, 440, 292, 18)), pt("amber", rr(0, 0, 412, 264, 10), { line: true, lw: 5 }),
    pt("amber", rr(0, 0, 392, 244, 6), { line: true, lw: 1.5, a: 0.6 }), pt("amber", circ(0, 0, 50)), pt("black", "", { text: "?", size: 76, y: 4 }),
    { fn: (c) => { c.globalAlpha *= 0.12 + 0.1 * Math.sin(t * 2); c.fillStyle = "#fff"; c.beginPath(); c.moveTo(-220, -146); c.lineTo(-90, -146); c.lineTo(-220, 60); c.fill(); } },
  ],
  card: (t) => [
    pt("black", rr(0, 0, 360, 500, 20)), pt("amber", rr(0, 0, 330, 470, 12), { line: true, lw: 6, a: 0.75 + 0.25 * Math.sin(t * 2.4) }),
    pt("amber", rr(0, 0, 300, 440, 8), { line: true, lw: 1.5, a: 0.55 }), pt("amber", circ(0, -20, 74), { line: true, lw: 7 }),
    pt("amber", "", { text: "?", size: 130, y: -14 }), pt("amber", "M-90,150h180", { line: true, lw: 3, a: 0.6 }), pt("amber", "M-60,176h120", { line: true, lw: 3, a: 0.4 }),
  ],
  mask: () => [
    pt("black", "M-240,-14C-240,-112 -120,-136 0,-102C120,-136 240,-112 240,-14C240,66 156,106 92,72C52,50 30,22 0,22C-30,22 -52,50 -92,72C-156,106 -240,66 -240,-14ZM-150,-18C-110,-52 -60,-40 -42,-6C-62,30 -120,34 -150,-18ZM150,-18C110,-52 60,-40 42,-6C62,30 120,34 150,-18Z", { eo: true }),
    pt("amber", "M-240,-14C-240,-112 -120,-136 0,-102C120,-136 240,-112 240,-14C240,66 156,106 92,72C52,50 30,22 0,22C-30,22 -52,50 -92,72C-156,106 -240,66 -240,-14Z", { line: true, lw: 8 }),
    pt("amber", "M-150,-18C-110,-52 -60,-40 -42,-6C-62,30 -120,34 -150,-18ZM150,-18C110,-52 60,-40 42,-6C62,30 120,34 150,-18Z", { line: true, lw: 4, a: 0.8 }),
    pt("ghost", "M-240,-14C-290,-10 -310,20 -320,60M240,-14C290,-10 310,20 320,60", { line: true, lw: 5, a: 0.5 }),
  ],
  chair: () => [
    pt("black", "M-60,230 L-60,300 M120,230 L120,300 M-120,230 L-130,300 M60,230 L70,300", { line: true, lw: 18, a: 0.9 }),
    pt("black", rr(0, 200, 300, 44, 10)), pt("black", rr(-118, -10, 44, 430, 14), { a: 0.95 }),
    pt("black", rr(-118, -170, 54, 120, 16)),
    pt("amber", "M-140,200 L140,200", { line: true, lw: 3, a: 0.8 }), pt("amber", "M-140,-230 L-140,180", { line: true, lw: 3, a: 0.5 }),
    pt("black", "M-200,314 a200,24 0 1 0 400,0 a200,24 0 1 0 -400,0Z", { a: 0.35 }),
  ],
  nametag: () => [
    { rot: -0.05 }, pt("bone", rr(0, 0, 470, 320, 28)), pt("red", "M-235,-90 V-132 A28,28 0 0 1 -207,-160 H207 A28,28 0 0 1 235,-132 V-90 Z"),
    pt("bone", "", { text: "HELLO", size: 56, y: -126, font: FONT.head, track: 0.12 }), pt("red", "", { text: "I'M", size: 34, y: -62, font: FONT.head, track: 0.12 }),
    pt("black", "", { text: "?", size: 128, y: 36, font: FONT.hand }), pt("ink", "M-170,110h340", { line: true, lw: 3, a: 0.35 }),
  ],
  tag: () => [
    { rot: 0.07 }, pt("amber", poly([[-110, -230], [110, -230], [160, -180], [160, 240], [-160, 240], [-160, -180]])),
    pt("black", circ(0, -176, 24)), pt("black", "", { text: "?", size: 210, y: 40 }),
    pt("ghost", "M0,-176 C-60,-330 90,-380 20,-460", { line: true, lw: 6, a: 0.8 }),
  ],
  question: (t) => [
    { fn: (c) => { c.globalAlpha *= 0.4 + 0.25 * Math.sin(t * 3); c.strokeStyle = C.amber; c.lineWidth = 3; c.beginPath(); c.arc(0, 0, 215 + 18 * Math.sin(t * 2.2), 0, 7); c.stroke(); } },
    pt("black", circ(0, 0, 190), { a: 0.85 }), pt("amber", circ(0, 0, 190), { line: true, lw: 14 }), pt("amber", "", { text: "?", size: 290, y: 12 }),
  ],
  pin: (t) => [
    ...[0, 1, 2].map((i) => { const k = (t * 0.6 + i / 3) % 1; return { fn: (c) => { c.globalAlpha *= (1 - k) * 0.8; c.strokeStyle = C.magenta; c.lineWidth = 5; c.beginPath(); c.ellipse(0, 262, 40 + k * 220, 12 + k * 62, 0, 0, 7); c.stroke(); } }; }),
    pt("magenta", "M0,-250C110,-250 160,-170 160,-110C160,-30 60,50 0,190C-60,50 -160,-30 -160,-110C-160,-170 -110,-250 0,-250Z"), pt("bone", circ(0, -112, 58)), pt("amber", circ(0, -112, 24)),
  ],
  clock: (t) => {
    const hand = (a, l, w, c) => pt(c, `M0,0L${Math.sin(a) * l},${-Math.cos(a) * l}`, { line: true, lw: w, cap: true });
    const sec = Math.floor(t) * 6 * (Math.PI / 180) + 0.1 * Math.exp(-((t % 1) * 14)) * Math.sin(t * 90);
    return [
      pt("black", circ(0, 0, 215), { a: 0.9 }), pt("bone", circ(0, 0, 215), { line: true, lw: 12 }),
      ...Array.from({ length: 12 }, (_, i) => { const a = (i / 12) * 6.283; return pt("bone", `M${Math.sin(a) * 178},${-Math.cos(a) * 178}L${Math.sin(a) * 200},${-Math.cos(a) * 200}`, { line: true, lw: i % 3 ? 5 : 10 }); }),
      hand(t * 0.1, 120, 14, "bone"), hand(t * 0.9, 170, 9, "bone"), hand(sec, 190, 4, "magenta"), pt("amber", circ(0, 0, 14)),
    ];
  },
  glass: (t) => [
    pt("glass", rr(0, 0, 440, 580, 26), { a: 0.13 }), pt("glass", rr(0, 0, 440, 580, 26), { line: true, lw: 5, a: 0.55 }),
    pt("glass", "M-110,-290L-30,-290L-190,290L-270,290Z", { a: 0.1 + 0.05 * Math.sin(t * 1.5) }), pt("glass", "M70,-290L110,-290L-50,290L-90,290Z", { a: 0.08 }),
    ...[[-120, -170, 12], [90, -60, 9], [140, 150, 14], [-60, 90, 8], [30, -200, 7]].map(([x, y, r]) => pt("glass", circ(x, y + ((t * 8) % 20), r), { a: 0.3 })),
    pt("glass", "M0,-290V290M-220,0H220", { line: true, lw: 5, a: 0.3 }),
  ],
  silhouette: (t) => {
    const ang = -1.0 + 0.45 * Math.sin(t * 7), ex = 118 + Math.sin(ang) * 175, ey = 30 - Math.cos(ang) * 175;
    return [
      pt("black", "M-170,260C-170,80 -90,10 0,10C90,10 170,80 170,260Z"), pt("black", circ(0, -90, 78)),
      pt("amber", "M-170,260C-170,80 -90,10 0,10C90,10 170,80 170,260", { line: true, lw: 4, a: 0.7 }), pt("amber", circ(0, -90, 78), { line: true, lw: 4, a: 0.7 }),
      pt("black", `M118,30L${ex},${ey}`, { line: true, lw: 40, cap: true }), pt("black", circ(ex, ey, 30)), pt("amber", circ(ex, ey, 30), { line: true, lw: 4, a: 0.8 }),
    ];
  },
  polaroid: () => [
    { rot: 0.08 }, pt("bone", rr(0, 0, 390, 470, 8)),
    { fn: (c) => { const g = c.createLinearGradient(-160, -200, 160, 120); g.addColorStop(0, "#6C2BFF"); g.addColorStop(0.55, "#FF2E93"); g.addColorStop(1, "#FFB020"); c.fillStyle = g; c.fillRect(-165, -205, 330, 330); } },
    pt("black", circ(-55, -40, 36)), pt("black", "M-130,125C-130,40 -100,10 -55,10C-10,10 20,40 20,125Z"), pt("black", circ(60, -20, 33)), pt("black", "M-10,125C-10,50 20,28 60,28C100,28 125,50 125,125Z"),
    pt("amber", rr(0, -245, 120, 42, 3), { a: 0.75 }),
  ],
  confetti: (t) => [{ fn: (c) => {
    const r = rng(7), cols = [C.amber, C.magenta, "#8E5CFF", C.bone, "#18e0ff"];
    for (let i = 0; i < 90; i++) {
      const ang = r() * 6.283, v = 250 + r() * 600, spin = (r() - 0.5) * 14, sz = 14 + r() * 22, kind = r(), col = cols[i % 5];
      const k = Math.max(0, t);
      const drag = (1 - Math.exp(-2.6 * k)) / 2.6, x = Math.cos(ang) * v * drag, y = Math.sin(ang) * v * drag - 120 * drag + 160 * k * k * 0.5;
      c.save(); c.translate(x, y); c.rotate(spin * k + i); c.scale(1, Math.cos(spin * k * 1.5 + i)); c.fillStyle = col; c.globalAlpha *= clamp(1.4 - k * 0.18);
      if (kind < 0.4) c.fillRect(-sz / 2, -sz / 4, sz, sz / 2); else if (kind < 0.7) { c.beginPath(); c.arc(0, 0, sz / 3, 0, 7); c.fill(); } else c.fillRect(-sz * 0.8, -2.5, sz * 1.6, 5);
      c.restore();
    }
  } }],
  wave: (t) => [{ fn: (c, st) => {
    for (let i = -20; i <= 20; i++) {
      const env = 0.35 + 0.65 * noise(i * 0.3, t * 0.7), h = 24 + 270 * env * (0.4 + 0.6 * Math.abs(Math.sin(i * 0.5 + t * 6 + noise(i, t * 2) * 4))) * (1 - Math.abs(i) / 26);
      c.fillStyle = `rgb(${ramp([[0, C.amber], [0.5, C.magenta], [1, "#8E5CFF"]], (i + 20) / 40).map(Math.round)})`;
      if (st.style === "glow") { c.shadowColor = c.fillStyle; c.shadowBlur = 22; }
      c.beginPath(); c.roundRect(i * 21 - 7, -h / 2, 14, h, 7); c.fill();
    }
  } }],
  ticker: (t) => {
    const T = Math.max(0, t), mm = String(Math.floor(T / 60)).padStart(2, "0"), ss = String(Math.floor(T) % 60).padStart(2, "0"), cc = String(Math.floor((T % 1) * 100)).padStart(2, "0");
    return [
      pt("black", rr(0, 0, 780, 250, 28), { a: 0.9 }), pt("amber", rr(0, 0, 780, 250, 28), { line: true, lw: 6 }),
      pt("amber", "", { text: `${mm}:${ss}.${cc}`, size: 150, y: -6, font: FONT.mono }),
      { fn: (c) => { c.strokeStyle = rgba(C.bone, 0.6); c.lineWidth = 3; for (let i = -18; i <= 18; i++) { const x = i * 20 - ((t * 120) % 20); c.beginPath(); c.moveTo(x, 78); c.lineTo(x, i % 5 ? 92 : 108); c.stroke(); } } },
    ];
  },
  firework: (t) => [{ fn: (c) => {
    const cols = [C.amber, C.magenta, "#8E5CFF", C.bone, "#18e0ff"];
    c.globalCompositeOperation = "lighter";
    for (let b = 0; b < 4; b++) {
      const r = rng(31 + b * 17), period = 2.4, k = ((t - b * 0.55) % period + period) % period;
      if (t - b * 0.55 < 0) continue;
      const cx = (r() - 0.5) * 420, cy = -90 + (r() - 0.5) * 380, col = cols[b % 5], n = 54;
      for (let i = 0; i < n; i++) {
        const a = (i / n) * 6.283 + r() * 0.1, v = 150 + r() * 160;
        for (let tr = 0; tr < 7; tr++) {
          const kk = Math.max(0, k - tr * 0.025), d = (1 - Math.exp(-3 * kk)) / 3, x = cx + Math.cos(a) * v * d * 2.2, y = cy + Math.sin(a) * v * d * 2.2 + 140 * kk * kk;
          c.fillStyle = col; c.globalAlpha = clamp(1 - k * 0.5) * (1 - tr / 7) * 0.9; c.beginPath(); c.arc(x, y, 5 - tr * 0.5, 0, 7); c.fill();
        }
      }
      if (k < 0.25) { c.globalAlpha = (0.25 - k) * 4; c.fillStyle = col; c.beginPath(); c.arc(cx, cy, 90 * (1 - k * 3), 0, 7); c.fill(); }
    }
  } }],
  blueprint: () => [
    pt("bone", rr(0, 0, 560, 400, 6), { line: true, lw: 5 }), pt("bone", circ(0, 0, 130), { line: true, lw: 4 }), pt("bone", circ(0, 0, 60), { line: true, lw: 3, a: 0.8 }),
    pt("bone", "M-300,0H300M0,-230V230", { line: true, lw: 2, a: 0.5 }), pt("bone", "M-280,-250H280M-280,-262V-238M280,-262V-238", { line: true, lw: 4 }),
    pt("bone", "M-330,-200V200M-342,-200H-318M-342,200H-318", { line: true, lw: 4 }), pt("bone", "M-200,-130L-120,-50M120,50L200,130M-200,130L-120,50M120,-50L200,-130", { line: true, lw: 3, a: 0.8 }),
    pt("amber", circ(240, -140, 28), { line: true, lw: 4 }), pt("bone", "M212,-112L150,-70", { line: true, lw: 3 }),
  ],
  phone: (t) => [
    pt("black", rr(0, 0, 340, 680, 54)), pt("bone", rr(0, 0, 340, 680, 54), { line: true, lw: 8, a: 0.9 }),
    { fn: (c) => { const g = c.createLinearGradient(0, -310, 0, 310); g.addColorStop(0, "#2a1560"); g.addColorStop(1, "#0b0b14"); c.fillStyle = g; c.beginPath(); c.roundRect(-150, -310, 300, 620, 38); c.fill(); } },
    pt("black", rr(0, -290, 110, 24, 12)), pt("amber", circ(0, -40, 66 + 6 * Math.sin(t * 3)), { line: true, lw: 8 }), pt("amber", "", { text: "?", size: 110, y: -34 }),
    pt("bone", rr(0, 130, 250, 70, 18), { a: 0.1 }), pt("bone", rr(0, 220, 250, 70, 18), { a: 0.07 }),
  ],
};

const STYLES = {
  glow: { fillA: 0.82, stroke: true, shadow: 26 },
  flat: { fillA: 1, stroke: false },
  paper: { fillA: 1, border: "#fbf7ee", shadowOff: 10 },
  clay: { fillA: 1, soft: true },
  blueprint: { fillA: 0, stroke: true, mono: "#d9ecff" },
  ink: { fillA: 1, border: "#0b0b14", borderW: 9 },
};

/** Paints one motif at the origin. k = draw-on progress 0..1, t = local seconds, style = look.motif name. */
function paintMotif(ctx, name, style, k, t) {
  const parts = MOTIFS[name](t), S = STYLES[style] || STYLES.flat;
  const rot = parts.find((p) => p.rot)?.rot || 0;
  ctx.save(); ctx.rotate(rot); ctx.lineCap = ctx.lineJoin = "round";
  for (const p of parts) {
    if (p.rot) continue;
    ctx.save();
    if (p.fn) { p.fn(ctx, { style, k }); ctx.restore(); continue; }
    const col = S.mono && p.c !== "amber" ? S.mono : PAL[p.c];
    ctx.globalAlpha *= (p.a ?? 1) * (k < 1 ? smooth(0.5, 1, k) : 1);
    const a = ctx.globalAlpha;
    if (p.text) {
      ctx.fillStyle = col; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.font = `800 ${p.size}px ${p.font || FONT.head}`; ctx.letterSpacing = `${(p.track ?? 0) * p.size}px`;
      if (style === "glow") { ctx.shadowColor = col; ctx.shadowBlur = 24; }
      ctx.fillText(p.text, 0, p.y || 0); ctx.restore(); continue;
    }
    const path = new Path2D(p.d);
    if (!p.line && S.fillA > 0) {
      ctx.globalAlpha = a * S.fillA;
      if (S.shadowOff) { ctx.shadowColor = "rgba(0,0,0,.45)"; ctx.shadowBlur = 16; ctx.shadowOffsetY = S.shadowOff; }
      ctx.fillStyle = S.soft ? softFill(ctx, col) : col; ctx.fill(path, p.eo ? "evenodd" : "nonzero");
      ctx.shadowColor = "transparent";
      if (S.border) { ctx.lineWidth = S.borderW || 7; ctx.strokeStyle = S.border; ctx.stroke(path); }
      if (S.soft) { ctx.lineWidth = 6; ctx.strokeStyle = "rgba(0,0,0,.22)"; ctx.stroke(path); }
      if (S.stroke) { ctx.globalAlpha = a * 0.9; ctx.strokeStyle = ["black", "wood", "ink"].includes(p.c) ? rgba(C.ghost, 0.55) : col; ctx.lineWidth = 3; ctx.stroke(path); }
    }
    if (p.line || S.mono) { // outlines draw on via a dash that grows with k
      ctx.globalAlpha = a;
      ctx.setLineDash(k < 1 ? [1800, 4000] : []); ctx.lineDashOffset = 1800 * (1 - clamp(k * 1.2));
      ctx.strokeStyle = style === "ink" && p.c !== "amber" && p.c !== "bone" ? S.border : col; ctx.lineWidth = (p.lw || 4) * (S.mono ? 0.75 : 1);
      if (S.stroke || style === "glow") { ctx.shadowColor = col; ctx.shadowBlur = 16; }
      ctx.stroke(path);
    }
    ctx.restore();
  }
  ctx.restore();
}
const softFill = (ctx, col) => { const g = ctx.createLinearGradient(-200, -250, 200, 250); g.addColorStop(0, mixHex(col, "#ffffff", 0.3)); g.addColorStop(0.5, col); g.addColorStop(1, mixHex(col, "#000000", 0.25)); return g; };

/** Renders the motif on a scratch canvas centred at (350,350) for shatter. */
function shatter(ctx, name, style, t, k) {
  const s = layer("shard", 700, 700);
  s.ctx.translate(350, 350); paintMotif(s.ctx, name, style, 1, t);
  const r = rng(99), cols = 6, rows = 8, w = 700 / cols, h = 700 / rows;
  const jit = Array.from({ length: (cols + 1) * (rows + 1) }, (_, i) => [((i % (cols + 1)) * w) + (r() - 0.5) * w * 0.7, Math.floor(i / (cols + 1)) * h + (r() - 0.5) * h * 0.7]);
  const at = (c, rw) => jit[rw * (cols + 1) + c];
  const e = ease.out(clamp(k)), gravity = k * k * 700;
  for (let rw = 0; rw < rows; rw++) for (let c = 0; c < cols; c++) {
    for (const tri of [[at(c, rw), at(c + 1, rw), at(c, rw + 1)], [at(c + 1, rw), at(c + 1, rw + 1), at(c, rw + 1)]]) {
      const cx = (tri[0][0] + tri[1][0] + tri[2][0]) / 3, cy = (tri[0][1] + tri[1][1] + tri[2][1]) / 3, dx = cx - 350, dy = cy - 350, d = Math.hypot(dx, dy) + 1;
      const rnd = Math.sin(cx * 12.9 + cy * 78.2) * 0.5 + 0.5;
      ctx.save();
      ctx.globalAlpha *= clamp(1.25 - k);
      ctx.translate(cx - 350 + (dx / d) * 520 * e * (0.5 + rnd), cy - 350 + (dy / d) * 520 * e * (0.5 + rnd) + gravity);
      ctx.rotate((rnd - 0.5) * 6 * k);
      ctx.beginPath(); tri.forEach(([x, y], i) => (i ? ctx.lineTo(x - cx, y - cy) : ctx.moveTo(x - cx, y - cy))); ctx.closePath(); ctx.clip();
      ctx.drawImage(s.canvas, -cx, -cy);
      ctx.restore();
    }
  }
}

/** Draws a motif layer: anim decides entrance/idle/exit transform. pos: {x, y}; scale from env. */
export function drawMotif(ctx, L, t, look, at) {
  const p = t - L.at, life = L.until - L.at;
  if (p < 0 || t > L.until) return;
  const style = look.motifStyle || "flat";
  const anim = L.anim || "none";
  let a = clamp(p / 0.25) * clamp((L.until - t) / 0.3), s = (at.scale ?? 1) * (L.scale || 1), dx = 0, dy = 0, rot = 0, k = 1, name = L.motif;
  if (anim === "slide-in") {
    const q = ease.expo(clamp(p / 0.9)), dir = Math.floor(L.at * 10) % 3;
    const off = (1 - q) * 900; dy = dir === 0 ? off : 0; dx = dir === 1 ? -off : dir === 2 ? off : 0; rot = (1 - q) * 0.12 * (dir === 1 ? -1 : 1);
  } else if (anim === "pop") {
    s *= Math.max(0.0001, ease.back(clamp(p / 0.55)));
  } else if (anim === "draw-on") {
    k = ease.inOut(clamp(p / Math.min(1.6, life * 0.7)));
  } else if (anim === "pulse") {
    const beat = clamp(1 - ((p * 1.1) % 1) * 3.2); s *= 1 + 0.045 * beat * beat; s *= 1 + 0.02 * Math.sin(t * 1.3);
  } else if (anim === "float") {
    dy = Math.sin(t * 1.4) * 16; rot = Math.sin(t * 0.9) * 0.03; s *= 1 + 0.03 * (p / life);
  } else if (anim === "morph" && L.motif !== "question") {
    const m = smooth(0.35, 0.65, p / life), wob = Math.sin(m * Math.PI) * 0.18;
    ctx.save(); ctx.translate(at.x + dx, at.y + dy); ctx.rotate(rot); ctx.scale(s * (1 + wob), s * (1 - wob));
    ctx.globalAlpha *= a * (1 - m); paintMotif(ctx, L.motif, style, 1, p); ctx.restore();
    ctx.save(); ctx.translate(at.x, at.y); ctx.scale(s * (1 - wob), s * (1 + wob)); ctx.globalAlpha *= a * m; paintMotif(ctx, "question", style, 1, p); ctx.restore();
    return;
  } else if (anim === "shatter") {
    const start = Math.max(life * 0.45, life - 0.9), q = (p - start) / 0.9;
    a = clamp(p / 0.25);
    if (q > 0) { ctx.save(); ctx.translate(at.x, at.y); ctx.scale(s, s); shatter(ctx, name, style, p, q); ctx.restore(); return; }
    s *= 1 + 0.03 * clamp(1 + q * 4);
  }
  ctx.save();
  ctx.translate(at.x + dx, at.y + dy); ctx.rotate(rot); ctx.scale(s, s); ctx.globalAlpha *= a;
  paintMotif(ctx, name, style, k, p);
  ctx.restore();
}

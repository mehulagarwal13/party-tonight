// Day 1 film, drawn frame by frame on a canvas. Palette and type come from Project-Party-Content (cream, ink, purple, lime, Fraunces + Inter).
const W = 1080, H = 1920, cv = document.getElementById("c"), ctx = cv.getContext("2d");
const C = { cream: "#F4EEE3", ink: "#0E0E0D", lav: "#C4A5FF", pur: "#7C4DFF", vio: "#A78BFA", lime: "#C6F135", yel: "#FBBF24", coral: "#FF8F86", pink: "#F0ABFC", plum: "#2A2438", sand: "#E2D8C7", ghost: "#8D867A" };
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v)), lerp = (a, b, t) => a + (b - a) * t;
const eo = (t) => 1 - Math.pow(1 - clamp(t), 3);
const eio = (t) => { t = clamp(t); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; };
const ob = (t) => { t = clamp(t); const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
const hash = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const rr = (x, y, w, h, r) => { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); };
const SERIF = (s, w = 800) => `${w} ${s}px Fraunces, Georgia, serif`, SANS = (s, w = 800) => `${w} ${s}px Inter, Helvetica, sans-serif`;

function text(str, x, y, font, color, { align = "center", alpha = 1, shadow = 0, stroke = 0, strokeColor = C.cream } = {}) {
  ctx.save(); ctx.globalAlpha *= alpha; ctx.font = font; ctx.textAlign = align; ctx.textBaseline = "middle";
  if (shadow) { ctx.shadowColor = "rgba(14,14,13,.28)"; ctx.shadowBlur = shadow; ctx.shadowOffsetY = shadow / 3; }
  if (stroke) { ctx.lineWidth = stroke; ctx.strokeStyle = strokeColor; ctx.lineJoin = "round"; ctx.strokeText(str, x, y); }
  ctx.fillStyle = color; ctx.fillText(str, x, y); ctx.restore();
}
/** A headline that pops in line by line (scale overshoot), the main "not plain text" element. */
function stamp(lines, u, t0, y, { size = 120, color = C.ink, gap = 0.16, weight = 900, outline = 0, outlineColor = C.cream, until = 99 } = {}) {
  lines.forEach((l, i) => {
    const k = (u - t0 - i * gap) / 0.38, out = 1 - eo((u - until) / 0.25); if (k <= 0 || out <= 0) return;
    ctx.save(); ctx.translate(W / 2, y + i * size * 1.08); const s = 0.6 + 0.4 * ob(k); ctx.scale(s, s); ctx.rotate((1 - eo(k)) * -0.04);
    text(l, 0, 0, SERIF(size, weight), color, { alpha: clamp(k * 2.4) * out, shadow: 0, stroke: outline, strokeColor: outlineColor }); ctx.restore();
  });
}
const glow = (x, y, r, color, a) => { const g = ctx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, color); g.addColorStop(1, "rgba(0,0,0,0)"); ctx.save(); ctx.globalAlpha = a; ctx.fillStyle = g; ctx.fillRect(x - r, y - r, r * 2, r * 2); ctx.restore(); };

// ---------- A: 9 PM, a city of lit windows, one person alone with a phone ----------
const BW = 864, BH = 1370, WW = 132, WH = 104, GX = 34, GY = 30;
const win = (c, r) => ({ x: -BW / 2 + GX + c * (WW + GX), y: -BH / 2 + GY + r * (WH + GY) });
function figure(x, y, w, h, u) {
  const g = ctx.createLinearGradient(x, y, x, y + h); g.addColorStop(0, "#3a2d62"); g.addColorStop(1, "#1b1530"); ctx.fillStyle = g; ctx.fillRect(x, y, w, h);
  glow(x + w * 0.14, y + h * 0.3, w * 0.45, C.yel, 0.35);
  ctx.fillStyle = "#241c40"; rr(x + w * 0.06, y + h * 0.62, w * 0.88, h * 0.45, 14); ctx.fill(); // sofa
  const hx = x + w * 0.56, hy = y + h * 0.4;
  ctx.fillStyle = "#120d22"; ctx.beginPath(); ctx.arc(hx, hy, h * 0.14, 0, 7); ctx.fill();
  ctx.beginPath(); ctx.ellipse(hx - 4, hy + h * 0.42, w * 0.2, h * 0.3, 0, 0, 7); ctx.fill();
  glow(hx - w * 0.1, hy + h * 0.12, w * 0.5, "#cfe0ff", 0.55 + 0.1 * Math.sin(u * 5));
  ctx.fillStyle = "#eaf1ff"; rr(hx - w * 0.2, hy + h * 0.05, w * 0.1, h * 0.17, 3); ctx.fill();
}
function sceneA(u, D) {
  const g = ctx.createLinearGradient(0, 0, 0, H); [[0, "#1d1536"], [0.42, "#5b34d6"], [0.78, "#f0abfc"], [1, "#ff8f86"]].forEach(([p, c]) => g.addColorStop(p, c)); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  for (let i = 0; i < 70; i++) { ctx.globalAlpha = 0.35 + 0.65 * Math.abs(Math.sin(u * 2 + i)); ctx.fillStyle = "#fff"; ctx.fillRect(hash(i) * W, hash(i + 9) * H * 0.45, 3, 3); } ctx.globalAlpha = 1;
  const p = clamp(u / D), z = lerp(0.8, 5.2, Math.pow(eio(p), 1.1)), tw = win(3, 6), tx = tw.x + WW / 2, ty = tw.y + WH / 2, k = eio(p);
  for (let i = 0; i < 9; i++) { const bx = i * 150 - 60 - (u * 6 * (1 - 1 / z)), bh = 300 + hash(i + 3) * 420; ctx.fillStyle = `rgba(42,36,56,${0.5 + 0.2 * hash(i)})`; ctx.fillRect(bx, 1150 - bh * 0.5 + 300, 120, bh); }
  ctx.save(); ctx.translate(W / 2, H / 2 + 60); ctx.scale(z, z); ctx.translate(-tx * k, -ty * k);
  const bg = ctx.createLinearGradient(0, -BH / 2, 0, BH / 2); bg.addColorStop(0, "#2a2438"); bg.addColorStop(1, "#1a1428"); ctx.fillStyle = bg; rr(-BW / 2, -BH / 2, BW, BH, 18); ctx.fill();
  for (let c = 0; c < 5; c++) for (let r = 0; r < 10; r++) {
    const { x, y } = win(c, r), h = hash(c * 13 + r * 7), on = eo((u - (0.15 + h * 1.3)) / 0.25), isT = c === 3 && r === 6;
    const col = isT ? "#dfe9ff" : h < 0.38 ? C.yel : h < 0.52 ? C.lav : h < 0.62 ? C.pink : "#3a2f5e";
    if (isT && z > 2.2) { ctx.save(); ctx.beginPath(); ctx.rect(x, y, WW, WH); ctx.clip(); figure(x, y, WW, WH, u); ctx.restore(); continue; }
    ctx.fillStyle = "#3a2f5e"; ctx.fillRect(x, y, WW, WH);
    if (h < 0.62 || isT) { ctx.globalAlpha = on; ctx.fillStyle = col; ctx.fillRect(x, y, WW, WH); if (z < 1.5) glow(x + WW / 2, y + WH / 2, 110, col, 0.28); ctx.globalAlpha = 1; }
  }
  ctx.restore();
  stamp(["9 PM."], u, 0.0, 520, { size: 230, color: C.cream, until: 2.1 });
  stamp(["Nobody", "to call."], u, 2.5, 330, { size: 128, color: C.cream, outline: 14, outlineColor: C.plum });
}

// ---------- B: the group chat that never becomes a plan ----------
function sceneB(u) {
  ctx.fillStyle = C.cream; ctx.fillRect(0, 0, W, H);
  glow(180, 300, 700, C.lav, 0.7); glow(980, 1500, 800, C.pink, 0.6); glow(900, 200, 500, C.yel, 0.35);
  const dim = eo((u - 4.1) / 0.5);
  ctx.save(); ctx.shadowColor = "rgba(14,14,13,.18)"; ctx.shadowBlur = 60; ctx.shadowOffsetY = 24; ctx.fillStyle = "#fff"; rr(80, 450, 920, 800, 64); ctx.fill(); ctx.restore();
  [C.pur, C.coral, C.lime].forEach((c, i) => { ctx.fillStyle = c; ctx.beginPath(); ctx.arc(170 + i * 54, 530, 30, 0, 7); ctx.fill(); ctx.strokeStyle = "#fff"; ctx.lineWidth = 5; ctx.stroke(); });
  text("Weekend plans", 380, 520, SANS(40, 800), C.ink, { align: "left" }); text("5 people", 380, 565, SANS(28, 500), C.ghost, { align: "left" });
  const msgs = [{ s: "L", t: "We should totally meet up!", at: 0.3 }, { s: "L", t: "Yesss let's plan something", at: 1.1 }, { s: "R", t: "Saturday?", at: 1.9 }, { s: "L", t: "I'm in!!", at: 2.5 }];
  let y = 640; ctx.font = SANS(38, 600);
  msgs.forEach((m, i) => {
    const k = ob((u - m.at) / 0.4); if (k <= 0) return; const w = ctx.measureText(m.t).width + 72, x = m.s === "L" ? 130 : 950 - w;
    ctx.save(); ctx.globalAlpha = clamp(k * 2); ctx.translate(0, (1 - k) * 40); ctx.fillStyle = m.s === "L" ? C.sand : C.pur; rr(x, y, w, 88, 44); ctx.fill();
    text(m.t, x + 36, y + 45, SANS(38, 600), m.s === "L" ? C.ink : "#fff", { align: "left" }); ctx.restore(); y += 118;
  });
  const tk = clamp((u - 3.1) / 0.3) * (1 - dim);
  if (tk > 0) { ctx.save(); ctx.globalAlpha = tk; ctx.fillStyle = C.sand; rr(130, y, 190, 88, 44); ctx.fill(); [0, 1, 2].forEach((i) => { ctx.fillStyle = C.ghost; ctx.globalAlpha = tk * (0.35 + 0.65 * Math.max(0, Math.sin(u * 7 - i))); ctx.beginPath(); ctx.arc(190 + i * 40, y + 44, 10, 0, 7); ctx.fill(); }); ctx.restore(); }
  if (dim > 0) { ctx.save(); ctx.globalAlpha = dim * 0.55; ctx.fillStyle = C.cream; rr(80, 450, 920, 800, 64); ctx.fill(); ctx.restore(); text("Seen", 950, 1200, SANS(30, 600), C.ghost, { align: "right", alpha: dim }); }
  stamp(["Nobody", "ever plans."], u, 3.0, 215 + 60, { size: 104, color: C.ink });
}

// ---------- C: a door opens on light and people ----------
function sceneC(u, D) {
  const g = ctx.createLinearGradient(0, 0, 0, H); g.addColorStop(0, C.lav); g.addColorStop(1, C.pink); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  const push = lerp(1, 1.16, eio(u / D)); ctx.save(); ctx.translate(W / 2, 1100); ctx.scale(push, push); ctx.translate(-W / 2, -1100);
  const p = eo((u - 0.3) / 1.4), L = 300, T = 600, DW = 480, DH = 860;
  const fl = ctx.createLinearGradient(0, T + DH, 0, 1920); fl.addColorStop(0, "rgba(251,191,36,.85)"); fl.addColorStop(1, "rgba(251,191,36,0)");
  ctx.fillStyle = fl; ctx.beginPath(); ctx.moveTo(L, T + DH); ctx.lineTo(L + DW, T + DH); ctx.lineTo(L + DW + 330 * p, 1950); ctx.lineTo(L - 330 * p, 1950); ctx.fill();
  ctx.fillStyle = C.ink; rr(L - 30, T - 30, DW + 60, DH + 60, [260, 260, 0, 0]); ctx.fill();
  const lg = ctx.createLinearGradient(0, T, 0, T + DH); lg.addColorStop(0, C.yel); lg.addColorStop(1, C.coral); ctx.save(); rr(L, T, DW, DH, [230, 230, 0, 0]); ctx.clip(); ctx.fillStyle = lg; ctx.fillRect(L, T, DW, DH);
  glow(L + DW / 2, T + 520, 360, "#fff", 0.6);
  const n = 5; for (let i = 0; i < n; i++) { const a = eo((u - 1.0 - i * 0.18) / 0.5); if (a <= 0) continue; const px = L + 80 + i * 80 + (hash(i) - 0.5) * 24, base = T + DH, hh = 330 + hash(i + 4) * 130, bob = Math.sin(u * 3 + i) * 5;
    ctx.globalAlpha = a; ctx.fillStyle = C.plum; ctx.beginPath(); ctx.arc(px, base - hh - 48 + bob, 38, 0, 7); ctx.fill(); rr(px - 44, base - hh + bob, 88, hh, 40); ctx.fill();
    if (i === 2) { ctx.strokeStyle = C.plum; ctx.lineWidth = 22; ctx.lineCap = "round"; ctx.beginPath(); ctx.moveTo(px + 38, base - hh + 40); ctx.lineTo(px + 84, base - hh - 20 + Math.sin(u * 9) * 22); ctx.stroke(); } ctx.globalAlpha = 1; }
  ctx.restore();
  ctx.fillStyle = "#1c1a2e"; ctx.beginPath(); ctx.moveTo(L, T + 40 * p); ctx.lineTo(L + DW * (1 - 0.86 * p), T + 120 * p); ctx.lineTo(L + DW * (1 - 0.86 * p), T + DH - 120 * p); ctx.lineTo(L, T + DH - 40 * p); ctx.fill();
  ctx.restore();
  for (let i = 0; i < 70; i++) { const t0 = 1.4 + hash(i) * 2.2, k = u - t0; if (k < 0) continue; const x = hash(i + 5) * W, y = -40 + k * (380 + hash(i + 1) * 300), c = [C.lime, C.yel, C.pur, C.coral, "#fff"][i % 5];
    ctx.save(); ctx.translate(x, y); ctx.rotate(k * (2 + hash(i))); ctx.fillStyle = c; ctx.fillRect(-10, -5, 20, 10); ctx.restore(); }
  stamp(["Small parties.", "New people."], u, 0.7, 290, { size: 108, color: C.ink });
}

// ---------- D: the real app, with the two promises ----------
let APP = [];
function sceneD(u) {
  ctx.fillStyle = C.cream; ctx.fillRect(0, 0, W, H); glow(900, 300, 800, C.lav, 0.85); glow(150, 1500, 800, C.pink, 0.55); glow(500, 1000, 700, C.yel, 0.25);
  const k = eo(u / 0.9), sc = 0.9 + 0.012 * Math.sin(u * 2), pw = 584, ph = 1242;
  ctx.save(); ctx.translate(W / 2, 1060 + (1 - k) * 1100); ctx.rotate((1 - k) * -0.1); ctx.scale(sc, sc);
  ctx.shadowColor = "rgba(14,14,13,.35)"; ctx.shadowBlur = 70; ctx.shadowOffsetY = 36; ctx.fillStyle = C.ink; rr(-pw / 2 - 16, -ph / 2 - 16, pw + 32, ph + 32, 100); ctx.fill(); ctx.shadowColor = "transparent";
  ctx.save(); rr(-pw / 2, -ph / 2, pw, ph, 84); ctx.clip(); const im = APP[Math.min(APP.length - 1, Math.floor(u * 30))];
  if (im) { ctx.drawImage(im, -pw / 2, -ph / 2, pw, ph); ctx.filter = "blur(14px)"; ctx.save(); ctx.beginPath(); ctx.rect(-pw / 2, -ph / 2 + 24, pw, 66); ctx.clip(); ctx.drawImage(im, -pw / 2, -ph / 2, pw, ph); ctx.restore(); ctx.filter = "none"; }
  ctx.restore(); ctx.restore();
  const pill = (label, color, x, y, at, icon) => { const q = ob((u - at) / 0.45); if (q <= 0) return; ctx.font = SANS(40, 800); const w = ctx.measureText(label).width + 150;
    ctx.save(); ctx.translate(x, y + Math.sin(u * 3 + at) * 7); ctx.scale(q, q); ctx.rotate(icon === "shield" ? -0.05 : 0.04); ctx.shadowColor = "rgba(14,14,13,.3)"; ctx.shadowBlur = 36; ctx.shadowOffsetY = 14; ctx.fillStyle = color; rr(-w / 2, -50, w, 100, 50); ctx.fill(); ctx.shadowColor = "transparent";
    ctx.fillStyle = C.ink; ctx.beginPath(); ctx.arc(-w / 2 + 56, 0, 28, 0, 7); ctx.fill(); ctx.strokeStyle = color; ctx.lineWidth = 7; ctx.lineCap = "round"; ctx.lineJoin = "round"; ctx.beginPath(); ctx.moveTo(-w / 2 + 44, 2); ctx.lineTo(-w / 2 + 54, 12); ctx.lineTo(-w / 2 + 70, -10); ctx.stroke();
    text(label, 40, 2, SANS(40, 800), C.ink); ctx.restore(); };
  pill("FACE VERIFIED", C.lime, 400, 640, 0.5, "shield"); pill("MONEY HELD TILL IT'S OVER", C.yel, 600, 1500, 2.3, "lock");
  text("SAMPLE SCREENS  -  NOT LAUNCHED YET", W / 2, 442, SANS(28, 800), C.ghost, { alpha: 0.95 });
}

// ---------- E: the ask ----------
function sceneE(u, D, TL) {
  const g = ctx.createLinearGradient(0, 0, W, H); g.addColorStop(0, C.pur); g.addColorStop(1, C.lav); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  for (let i = 0; i < 4; i++) { const k = ((u * 0.55 + i / 4) % 1); ctx.strokeStyle = C.cream; ctx.globalAlpha = (1 - k) * 0.35; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(W / 2, 960, 120 + k * 760, 0, 7); ctx.stroke(); } ctx.globalAlpha = 1;
  glow(W / 2, 960, 600, C.pink, 0.45);
  stamp(["How do you", "like the idea?"], u, 0.1, 400, { size: 118, color: C.cream, gap: 0.2 });
  const d = ob((u - 1.2) / 0.5), pulse = 1 + 0.04 * Math.sin(u * 5);
  if (d > 0) { ctx.save(); ctx.translate(W / 2, 800); ctx.scale(d * pulse, d * pulse); ctx.fillStyle = C.yel; ctx.beginPath(); ctx.arc(0, 0, 90, 0, 7); ctx.fill(); text("?", 0, 6, SERIF(130, 900), C.ink); ctx.restore(); }
  text("STRANGER PARTY", W / 2, 990, SERIF(84, 900), C.cream, { alpha: eo((u - 1.5) / 0.4) });
  text("Strangers Today. Stories Tomorrow.", W / 2, 1065, SANS(32, 500), C.cream, { alpha: 0.85 * eo((u - 1.9) / 0.4) });
  const c = ob((u - 2.4) / 0.5); if (c > 0) { ctx.save(); ctx.translate(W / 2, 1290); ctx.scale(c * (1 + 0.035 * Math.sin(u * 6)), c * (1 + 0.035 * Math.sin(u * 6))); ctx.shadowColor = "rgba(14,14,13,.35)"; ctx.shadowBlur = 40; ctx.shadowOffsetY = 16; ctx.fillStyle = C.lime; rr(-300, -78, 600, 156, 78); ctx.fill(); ctx.shadowColor = "transparent"; text("COMMENT  IDEA", 0, 4, SANS(64, 900), C.ink); ctx.restore(); }
  text("Not launched yet. We're building quietly.", W / 2, 1480, SANS(28, 600), C.cream, { alpha: 0.8 * eo((u - 3) / 0.5) });
}

// ---------- captions: a black pill, the spoken word lit lime ----------
function captions(t, TL, y) {
  for (const ln of TL.lines) {
    if (t < ln.start || t > ln.end + 0.15) continue;
    const idx = ln.words.findIndex((w) => t >= w.t0 && t < w.t1), cur = idx < 0 ? (t < ln.words[0].t0 ? 0 : ln.words.length - 1) : idx, g0 = Math.floor(cur / 3) * 3, grp = ln.words.slice(g0, g0 + 3);
    ctx.font = SANS(66, 900); const ws = grp.map((w) => ctx.measureText(w.s + " ").width), tot = ws.reduce((a, b) => a + b, 0) - ctx.measureText(" ").width, pop = 1 + 0.06 * Math.max(0, 1 - (t - ln.words[cur].t0) * 8);
    ctx.save(); ctx.translate(W / 2, y); ctx.scale(pop, pop); ctx.shadowColor = "rgba(14,14,13,.3)"; ctx.shadowBlur = 24; ctx.shadowOffsetY = 8; ctx.fillStyle = C.ink; rr(-tot / 2 - 44, -64, tot + 88, 128, 64); ctx.fill(); ctx.shadowColor = "transparent";
    let x = -tot / 2; grp.forEach((w, i) => { text(w.s, x, 4, SANS(66, 900), g0 + i === cur ? C.lime : "#fff", { align: "left" }); x += ws[i]; }); ctx.restore();
    return;
  }
}

let NOISE;
function render(t, TL) {
  const S = TL.scenes.find((s) => t >= s.t0 && t < s.t1) || TL.scenes.at(-1), u = t - S.t0, D = S.t1 - S.t0;
  ctx.save(); const punch = (1 + 0.05 * (1 - eo(u / 0.28)) * (S.id === "A" ? 0 : 1)) * (S.id === "A" ? 1 : 1 + 0.045 * (u / D)); ctx.translate(W / 2, H / 2); ctx.scale(punch, punch); ctx.translate(-W / 2, -H / 2);
  ({ A: sceneA, B: sceneB, C: sceneC, D: sceneD, E: sceneE })[S.id](u, D, TL); ctx.restore();
  if (S.id !== "E") captions(t, TL, S.id === "D" ? 330 : 1390);
  const flash = (1 - eo(u / 0.2)) * (S.id === "A" ? 0 : 0.7); if (flash > 0) { ctx.fillStyle = `rgba(255,255,255,${flash})`; ctx.fillRect(0, 0, W, H); }
  if (!NOISE) { NOISE = document.createElement("canvas"); NOISE.width = NOISE.height = 256; const n = NOISE.getContext("2d"), d = n.createImageData(256, 256); for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; } n.putImageData(d, 0, 0); }
  ctx.save(); ctx.globalAlpha = 0.045; ctx.globalCompositeOperation = "overlay"; ctx.fillStyle = ctx.createPattern(NOISE, "repeat"); ctx.translate(-(hash(Math.round(t * 30)) * 256), -(hash(Math.round(t * 30) + 7) * 256)); ctx.fillRect(0, 0, W + 256, H + 256); ctx.restore();
  if (t > 2.4 && S.id !== "E") { ctx.fillStyle = C.yel; ctx.beginPath(); ctx.arc(990, 252, 32, 0, 7); ctx.fill(); text("?", 990, 256, SERIF(44, 900), C.ink); }
}
window.render = render;
window.loadApp = (urls) => Promise.all(urls.map((u) => new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.src = u; }))).then((a) => { APP = a; });

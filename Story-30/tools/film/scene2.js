// Generic scenes for Days 2+: same look as Day 1 (shares its helpers: C, stamp, text, glow, ob, eo, captions...).
let APP2 = [];
window.loadApp2 = (urls) => Promise.all(urls.map((u) => new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.src = u; }))).then((a) => { APP2 = a; });
window.clearApp2 = () => { APP2 = []; };

const wrap = (s, max) => { const out = []; let cur = ""; for (const w of s.split(" ")) { if ((cur + " " + w).trim().length > max && cur) { out.push(cur); cur = w; } else cur = (cur + " " + w).trim(); } if (cur) out.push(cur); return out; };
const fit = (s) => { const n = s.length; return n <= 12 ? [150, 11] : n <= 26 ? [124, 13] : n <= 44 ? [100, 16] : [82, 20]; };

/** Five bright backdrops for headline scenes, cycled so neighbouring scenes never match. */
function motifBg(m, u, D) {
  const grad = (a, b, ang = 1) => { const g = ctx.createLinearGradient(0, 0, W * (ang ? 0.4 : 0), H); g.addColorStop(0, a); g.addColorStop(1, b); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); };
  if (m === 0) { grad(C.lav, C.pink); for (let i = 0; i < 90; i++) { const t0 = hash(i) * 2, k = (u + t0) % 3.2, x = hash(i + 5) * W, y = -40 + k * 640 * (0.6 + hash(i + 1)); ctx.save(); ctx.translate(x, y); ctx.rotate(k * (2 + hash(i))); ctx.fillStyle = [C.lime, C.yel, C.pur, C.coral, "#fff"][i % 5]; ctx.fillRect(-11, -5, 22, 10); ctx.restore(); } return { ink: C.ink, outline: 0 }; }
  if (m === 1) { ctx.fillStyle = C.cream; ctx.fillRect(0, 0, W, H); glow(200 + 80 * Math.sin(u), 400, 800, C.lav, 0.85); glow(900, 1300 + 60 * Math.cos(u), 850, C.pink, 0.6); glow(500, 1700, 600, C.yel, 0.4);
    for (let i = 0; i < 3; i++) { const k = (u * 0.5 + i / 3) % 1; ctx.strokeStyle = C.pur; ctx.globalAlpha = (1 - k) * 0.25; ctx.lineWidth = 6; ctx.beginPath(); ctx.arc(W / 2, 960, 100 + k * 800, 0, 7); ctx.stroke(); } ctx.globalAlpha = 1; return { ink: C.ink, outline: 0 }; }
  if (m === 2) { grad(C.pur, C.lav); ctx.save(); ctx.translate(W / 2, 900); ctx.rotate(u * 0.12); for (let i = 0; i < 12; i++) { ctx.rotate(Math.PI / 6); ctx.fillStyle = "rgba(244,238,227,.10)"; ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(-140, -1400); ctx.lineTo(140, -1400); ctx.fill(); } ctx.restore(); glow(W / 2, 900, 600, C.pink, 0.4); return { ink: C.cream, outline: 0 }; }
  if (m === 3) { grad(C.yel, C.coral); for (let i = 0; i < 14; i++) { const x = hash(i) * W, y = ((hash(i + 3) * H + u * (30 + hash(i) * 50)) % (H + 300)) - 150, r = 40 + hash(i + 9) * 90; ctx.globalAlpha = 0.28; ctx.fillStyle = [C.cream, C.pur, C.pink][i % 3]; ctx.beginPath(); ctx.arc(x, y, r, 0, 7); ctx.fill(); } ctx.globalAlpha = 1; return { ink: C.ink, outline: 0 }; }
  const g = ctx.createLinearGradient(0, 0, 0, H); [[0, "#1d1536"], [0.42, "#5b34d6"], [0.78, "#f0abfc"], [1, "#ff8f86"]].forEach(([p, c]) => g.addColorStop(p, c)); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  for (let i = 0; i < 60; i++) { ctx.globalAlpha = 0.3 + 0.7 * Math.abs(Math.sin(u * 2 + i)); ctx.fillStyle = "#fff"; ctx.fillRect(hash(i) * W, hash(i + 9) * H * 0.5, 3, 3); } ctx.globalAlpha = 1;
  ctx.fillStyle = "#2a2438"; for (let c = 0; c < 4; c++) { const bx = 40 + c * 250, bh = 700 + hash(c + 2) * 500; ctx.fillRect(bx, H - bh, 220, bh); for (let r = 0; r < Math.floor(bh / 70) - 1; r++) for (let k = 0; k < 3; k++) { const h = hash(c * 31 + r * 7 + k); if (h < 0.55) { ctx.globalAlpha = 0.5 + 0.5 * Math.abs(Math.sin(u * 0.8 + h * 9)); ctx.fillStyle = h < 0.3 ? C.yel : C.lav; ctx.fillRect(bx + 20 + k * 64, H - bh + 24 + r * 70, 44, 40); ctx.globalAlpha = 1; ctx.fillStyle = "#2a2438"; } } }
  return { ink: C.cream, outline: 12 };
}

function sceneHead(S, u, D) {
  const st = motifBg(S.motif, u, D), txt = S.text || ""; let [size, max] = fit(txt), lines = wrap(txt, max);
  const widest = () => Math.max(...lines.map((l) => { ctx.font = SERIF(size, 900); return ctx.measureText(l).width; }));
  while (size > 56 && widest() > 940) size -= 6; // long or all-caps lines shrink until they fit the frame
  const y = 820 - ((lines.length - 1) * size * 1.08) / 2;
  if (txt) stamp(lines, u, 0.15, y, { size, color: st.ink, outline: st.outline, outlineColor: C.plum });
}

function tagPill(label, u, at, color, y) {
  const q = ob((u - at) / 0.45); if (q <= 0 || !label) return; ctx.font = SANS(40, 800); const w = Math.min(960, ctx.measureText(label).width + 90);
  ctx.save(); ctx.translate(W / 2, y + Math.sin(u * 3) * 6); ctx.scale(q, q); ctx.rotate(-0.025); ctx.shadowColor = "rgba(14,14,13,.3)"; ctx.shadowBlur = 34; ctx.shadowOffsetY = 14; ctx.fillStyle = color; rr(-w / 2, -52, w, 104, 52); ctx.fill(); ctx.shadowColor = "transparent"; text(label, 0, 3, SANS(40, 800), C.ink); ctx.restore();
}
function appBg(idx) { ctx.fillStyle = C.cream; ctx.fillRect(0, 0, W, H); glow(900, 300, 800, [C.lav, C.pink, C.yel][idx % 3], 0.85); glow(150, 1500, 800, [C.pink, C.lav, C.lime][idx % 3], 0.5); glow(500, 1000, 700, C.yel, 0.22); }

function scenePhone(S, u, D) {
  appBg(S.idx);
  const k = eo(u / 0.8), sc = 0.9 + 0.012 * Math.sin(u * 2), pw = 584, ph = 1242;
  ctx.save(); ctx.translate(W / 2, 1060 + (1 - k) * 1100); ctx.rotate((1 - k) * (S.idx % 2 ? 0.1 : -0.1)); ctx.scale(sc, sc);
  ctx.shadowColor = "rgba(14,14,13,.35)"; ctx.shadowBlur = 70; ctx.shadowOffsetY = 36; ctx.fillStyle = C.ink; rr(-pw / 2 - 16, -ph / 2 - 16, pw + 32, ph + 32, 100); ctx.fill(); ctx.shadowColor = "transparent";
  ctx.save(); rr(-pw / 2, -ph / 2, pw, ph, 84); ctx.clip(); const im = APP2[Math.min(APP2.length - 1, Math.floor((u * 30) / S.speed))];
  if (im) { ctx.drawImage(im, -pw / 2, -ph / 2, pw, ph); ctx.filter = "blur(14px)"; ctx.save(); ctx.beginPath(); ctx.rect(-pw / 2, -ph / 2 + 24, pw, 66); ctx.clip(); ctx.drawImage(im, -pw / 2, -ph / 2, pw, ph); ctx.restore(); ctx.filter = "none"; }
  ctx.restore(); ctx.restore();
  text("SAMPLE SCREENS  -  NOT LAUNCHED YET", W / 2, 442, SANS(28, 800), C.ghost, { alpha: 0.95 });
  tagPill(S.text, u, 0.6, [C.lime, C.yel, C.pink][S.idx % 3], 1500);
}
function sceneCard(S, u, D) {
  appBg(S.idx);
  const k = eo(u / 0.7), W2 = 960, H2 = S.cardH, im = APP2[Math.min(APP2.length - 1, Math.floor((u * 30) / S.speed))];
  ctx.save(); ctx.translate(W / 2 + (1 - k) * (S.idx % 2 ? 900 : -900), 1020); ctx.rotate((1 - k) * 0.12 * (S.idx % 2 ? 1 : -1)); const sc = 1 + 0.012 * Math.sin(u * 2); ctx.scale(sc, sc);
  ctx.shadowColor = "rgba(14,14,13,.3)"; ctx.shadowBlur = 60; ctx.shadowOffsetY = 28; ctx.fillStyle = C.cream; rr(-W2 / 2, -H2 / 2, W2, H2, 56); ctx.fill(); ctx.shadowColor = "transparent";
  if (im) { ctx.save(); rr(-W2 / 2, -H2 / 2, W2, H2, 56); ctx.clip(); ctx.drawImage(im, -W2 / 2, -H2 / 2, W2, H2); ctx.restore(); } ctx.restore();
  tagPill(S.text, u, 0.6, [C.yel, C.lime, C.pink][S.idx % 3], 1640 - (H2 > 1050 ? 60 : 0));
}
function sceneEnd(S, u) {
  const g = ctx.createLinearGradient(0, 0, W, H); g.addColorStop(0, C.pur); g.addColorStop(1, C.lav); ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  for (let i = 0; i < 4; i++) { const k = ((u * 0.55 + i / 4) % 1); ctx.strokeStyle = C.cream; ctx.globalAlpha = (1 - k) * 0.35; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(W / 2, 960, 120 + k * 760, 0, 7); ctx.stroke(); } ctx.globalAlpha = 1; glow(W / 2, 960, 600, C.pink, 0.45);
  const [size, max] = [100, 15], lines = wrap(S.head, max).slice(0, 3); stamp(lines, u, 0.1, 420 - (lines.length - 1) * 40, { size: size - (lines.length > 2 ? 14 : 0), color: C.cream, gap: 0.2 });
  const d = ob((u - 1.2) / 0.5), pulse = 1 + 0.04 * Math.sin(u * 5); if (d > 0) { ctx.save(); ctx.translate(W / 2, 830); ctx.scale(d * pulse, d * pulse); ctx.fillStyle = C.yel; ctx.beginPath(); ctx.arc(0, 0, 90, 0, 7); ctx.fill(); text("?", 0, 6, SERIF(130, 900), C.ink); ctx.restore(); }
  text("STRANGER PARTY", W / 2, 1020, SERIF(84, 900), C.cream, { alpha: eo((u - 1.5) / 0.4) }); text("Strangers Today. Stories Tomorrow.", W / 2, 1095, SANS(32, 500), C.cream, { alpha: 0.85 * eo((u - 1.9) / 0.4) });
  const c = ob((u - 2.2) / 0.5); if (c > 0 && S.cta) { const s2 = c * (1 + 0.035 * Math.sin(u * 6)); ctx.save(); ctx.translate(W / 2, 1310); ctx.scale(s2, s2); ctx.font = SANS(64, 900); const w = ctx.measureText(S.cta).width + 150; ctx.shadowColor = "rgba(14,14,13,.35)"; ctx.shadowBlur = 40; ctx.shadowOffsetY = 16; ctx.fillStyle = C.lime; rr(-w / 2, -78, w, 156, 78); ctx.fill(); ctx.shadowColor = "transparent"; text(S.cta, 0, 4, SANS(64, 900), C.ink); ctx.restore(); }
  text("Not launched yet. We're building quietly.", W / 2, 1500, SANS(28, 600), C.cream, { alpha: 0.8 * eo((u - 3) / 0.5) });
}


/** Caption pill like Day 1's, but groups words by measured width (max 4 words, 800 px) so it never leaves the frame. */
function captions2(t, TL, y) {
  for (const ln of TL.lines) {
    if (t < ln.start || t > ln.end + 0.15) continue;
    ctx.font = SANS(66, 900); const sp = ctx.measureText(" ").width, groups = []; let g = [], w = 0;
    ln.words.forEach((wd, i) => { const ww = ctx.measureText(wd.s).width; if (g.length && (w + sp + ww > 800 || g.length >= 4)) { groups.push(g); g = []; w = 0; } w += (g.length ? sp : 0) + ww; g.push(i); }); if (g.length) groups.push(g);
    const idx = ln.words.findIndex((x) => t >= x.t0 && t < x.t1), cur = idx < 0 ? (t < ln.words[0].t0 ? 0 : ln.words.length - 1) : idx, grp = groups.find((q) => q.includes(cur)).map((i) => ln.words[i]);
    const ws = grp.map((x) => ctx.measureText(x.s + " ").width), tot = ws.reduce((a, b) => a + b, 0) - sp, pop = 1 + 0.06 * Math.max(0, 1 - (t - ln.words[cur].t0) * 8);
    ctx.save(); ctx.translate(W / 2, y); ctx.scale(pop, pop); ctx.shadowColor = "rgba(14,14,13,.3)"; ctx.shadowBlur = 24; ctx.shadowOffsetY = 8; ctx.fillStyle = C.ink; rr(-tot / 2 - 44, -64, tot + 88, 128, 64); ctx.fill(); ctx.shadowColor = "transparent";
    let x = -tot / 2; grp.forEach((x2, i) => { text(x2.s, x, 4, SANS(66, 900), grp[i] === ln.words[cur] ? C.lime : "#fff", { align: "left" }); x += ws[i]; }); ctx.restore();
    return;
  }
}

function render2(t, TL) {
  const S = TL.scenes.find((s) => t >= s.t0 && t < s.t1) || TL.scenes.at(-1), u = t - S.t0, D = S.t1 - S.t0;
  ctx.save(); ctx.translate(W / 2, H / 2); const z = (1 + 0.05 * (1 - eo(u / 0.28))) * (1 + 0.04 * (u / D)); ctx.scale(z, z); ctx.translate(-W / 2, -H / 2);
  ({ head: sceneHead, phone: scenePhone, card: sceneCard, end: sceneEnd })[S.type](S, u, D); ctx.restore();
  if (S.type !== "end") captions2(t, TL, S.type === "head" ? 1390 : 330);
  const flash = (1 - eo(u / 0.2)) * (S.idx === 0 ? 0 : 0.7); if (flash > 0) { ctx.fillStyle = `rgba(255,255,255,${flash})`; ctx.fillRect(0, 0, W, H); }
  if (!NOISE) { NOISE = document.createElement("canvas"); NOISE.width = NOISE.height = 256; const n = NOISE.getContext("2d"), d = n.createImageData(256, 256); for (let i = 0; i < d.data.length; i += 4) { const v = Math.random() * 255; d.data[i] = d.data[i + 1] = d.data[i + 2] = v; d.data[i + 3] = 255; } n.putImageData(d, 0, 0); }
  ctx.save(); ctx.globalAlpha = 0.045; ctx.globalCompositeOperation = "overlay"; ctx.fillStyle = ctx.createPattern(NOISE, "repeat"); ctx.translate(-(hash(Math.round(t * 30)) * 256), -(hash(Math.round(t * 30) + 7) * 256)); ctx.fillRect(0, 0, W + 256, H + 256); ctx.restore();
  if (t > 2.4 && S.type !== "end") { ctx.fillStyle = C.yel; ctx.beginPath(); ctx.arc(990, 252, 32, 0, 7); ctx.fill(); text("?", 990, 256, SERIF(44, 900), C.ink); }
}
window.render2 = render2;

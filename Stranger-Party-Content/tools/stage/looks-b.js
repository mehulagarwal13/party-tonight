// Treatments T11-T20.
import { C, FONT } from "./style.js";
import { W, H, clamp, lerp, smooth, ease, rng, noise, fbm, glow, layer, rgba, mixHex, ramp } from "./util.js";
import { fill, vgrad, radial, dust, bokeh, aurora, rays, grid, person, field } from "./blocks.js";

const rgb = (a) => `rgb(${a.map(Math.round).join(",")})`;
const pal = [C.ultraviolet, C.magenta, C.amber, "#1fd1c4", "#8E5CFF"];

export const T11 = {
  motifStyle: "flat",
  text: { fam: FONT.body, wt: 700, track: 0.01, shadow: "rgba(0,0,0,.55)" },
  cam: { push: 0.03, drift: 8 },
  fx: { grain: 0.03, vig: 0.45, bloom: 0.55, sat: 1.1 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#1d0f4a"], [0.55, "#2a1160"], [1, "#0d0820"]]);
    aurora(ctx, B, [rgba(C.magenta, 0.4), rgba(C.ultraviolet, 0.5), rgba(C.amber, 0.22)], { speed: 0.18, seed: 6 });
    const r = rng(33); // chat bubbles rising and fading, alternating sides, with typing dots
    for (let i = 0; i < 9; i++) {
      const side = i % 2, w = 300 + r() * 280, h = 96 + r() * 60, k = ((B.t * 0.09 + i / 9) % 1), y = 1650 - k * 1500, a = Math.sin(Math.PI * k) * 0.38;
      const x = side ? W - 110 - w : 110;
      ctx.save(); ctx.globalAlpha = a; ctx.fillStyle = side ? rgba(C.magenta, 0.55) : "rgba(255,255,255,.2)";
      ctx.beginPath(); ctx.roundRect(x, y, w, h, 38); ctx.fill();
      ctx.fillStyle = "rgba(255,255,255,.55)"; ctx.beginPath(); ctx.roundRect(x + 36, y + h / 2 - 8, w - 120 - r() * 40, 16, 8); ctx.fill();
      ctx.beginPath(); ctx.arc(side ? x + w + 36 : x - 36, y + h / 2, 24, 0, 7); ctx.fillStyle = pal[i % 5]; ctx.fill(); ctx.restore();
    }
    const dots = (B.t % 1.6 < 1.1) ? 1 : 0; // typing indicator
    ctx.fillStyle = "rgba(255,255,255,.2)"; ctx.beginPath(); ctx.roundRect(110, 1480, 170, 86, 43); ctx.fill();
    for (let i = 0; i < 3; i++) { ctx.fillStyle = `rgba(255,255,255,${0.3 + 0.6 * dots * Math.max(0, Math.sin(B.t * 7 - i))})`; ctx.beginPath(); ctx.arc(160 + i * 36, 1523, 10, 0, 7); ctx.fill(); }
    ctx.fillStyle = "rgba(244,239,230,.75)"; ctx.font = `600 28px ${FONT.body}`; ctx.textAlign = "left"; ctx.fillText("now", 116, 250); // status line
  },
};

export const T12 = {
  motifStyle: "flat",
  text: { fam: FONT.cond, wt: 800, track: 0.03, lh: 0.98 },
  cam: { push: 0.03, drift: 3, shake: 1.6 },
  fx: { grain: 0.05, vig: 0.4, bloom: 0.7, con: 1.15, ab: 0.003 },
  bg(ctx, B) {
    const flip = B.lt < 0.07 ? 1 - B.lt / 0.07 : 0, left = Math.max(0, Math.ceil(B.dur - B.t)), tickK = Math.exp(-(B.t % 1) / 0.1);
    fill(ctx, mixHex("#0B0B14", "#f4efe6", flip));
    ctx.save(); ctx.globalAlpha = 0.55; ctx.fillStyle = B.si % 2 ? rgba(C.ultraviolet, 0.4) : rgba(C.magenta, 0.35); // hard diagonal slabs
    ctx.beginPath(); ctx.moveTo(-40, 380 + B.si * 40); ctx.lineTo(W + 40, 120); ctx.lineTo(W + 40, 560); ctx.lineTo(-40, 820 + B.si * 40); ctx.fill(); ctx.restore();
    ctx.save(); ctx.font = `800 1080px ${FONT.cond}`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.lineWidth = 6; ctx.strokeStyle = rgba(C.bone, 0.14 + 0.35 * tickK); // ghost digits
    ctx.strokeText(String(left), W / 2, 880); ctx.fillStyle = rgba(C.amber, 0.05 + 0.18 * tickK); ctx.fillText(String(left), W / 2, 880); ctx.restore();
    ctx.fillStyle = `rgba(255,255,255,${0.1 * tickK})`; ctx.fillRect(0, 0, W, H);
    ctx.save(); ctx.translate(0, 1500); ctx.fillStyle = "rgba(0,0,0,.45)"; ctx.fillRect(0, -50, W, 100); // ruler timeline with fixed playhead
    ctx.strokeStyle = C.bone; for (let i = -20; i < 40; i++) { const x = W / 2 + i * 54 - (B.t * 54) % 54 * 1, major = (i + Math.floor(B.t)) % 5 === 0; ctx.lineWidth = major ? 4 : 2; ctx.beginPath(); ctx.moveTo(x, major ? -34 : -18); ctx.lineTo(x, 34 * (major ? 1 : 0.5)); ctx.stroke(); }
    ctx.fillStyle = C.amber; ctx.fillRect(W / 2 - 3, -64, 6, 128); ctx.restore();
  },
};

export const T13 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.06 },
  cam: { push: 0.03, drift: 5 },
  fx: { grain: 0.06, vig: 0.7, bloom: 0.8, sat: 1.05, soft: 0.15 },
  bg(ctx, B) {
    const s = layer("glass", 270, 480), g = s.ctx;
    g.scale(0.25, 0.25); vgrad(g, [[0, "#2a1450"], [1, "#4a1a40"]]);
    const r = rng(8); g.globalCompositeOperation = "lighter";
    for (let i = 0; i < 9; i++) glow(g, r() * W, 200 + r() * 1400, 300 + r() * 220, pal[i % 5], 0.55 + 0.25 * Math.sin(B.t * 1.2 + i));
    g.globalCompositeOperation = "source-over";
    for (let i = 0; i < 9; i++) { // crowd behind the glass, dancing
      const x = 100 + i * 110 + Math.sin(B.t * 0.7 + i) * 20, sz = 62 + (i % 3) * 14;
      person(g, x, 1250 + (i % 2) * 90, sz, "rgba(10,4,20,.88)", Math.sin(B.t * 3.2 + i * 1.7) * 14, i % 3 === 0);
    }
    const wave = Math.sin(B.t * 6) * 0.5; // the one that waves
    g.save(); g.translate(560, 1010); g.strokeStyle = "rgba(10,4,20,.9)"; g.lineWidth = 46; g.lineCap = "round"; g.beginPath(); g.moveTo(100, -100); g.lineTo(100 + Math.sin(-1 + wave) * 250, -100 - Math.cos(-1 + wave) * 250); g.stroke(); g.restore();
    person(g, 560, 1260, 96, "rgba(10,4,20,.92)", 0, 1);
    ctx.drawImage(s.canvas, -40, -40, W + 80, H + 80);
    ctx.fillStyle = "rgba(235,235,255,.1)"; ctx.fillRect(0, 0, W, H); // frost
    ctx.strokeStyle = "rgba(220,225,255,.28)"; ctx.lineWidth = 14; ctx.beginPath(); ctx.moveTo(W / 2, 0); ctx.lineTo(W / 2, H); ctx.moveTo(0, 640); ctx.lineTo(W, 640); ctx.moveTo(0, 1280); ctx.lineTo(W, 1280); ctx.stroke();
    const d = rng(21); ctx.fillStyle = "rgba(255,255,255,.22)"; for (let i = 0; i < 60; i++) { const x = d() * W, y = ((d() * H + B.t * 12 * d()) % H); ctx.beginPath(); ctx.ellipse(x, y, 4 + d() * 5, 6 + d() * 9, 0, 0, 7); ctx.fill(); }
    dust(ctx, B, { n: 25, size: 1.5, alpha: 0.3, seed: 2 });
  },
};

const ROOM_COL = [["#2a0f55", C.magenta], ["#0f3a55", "#1fd1c4"], ["#4a1d12", C.amber], ["#1e1255", "#8E5CFF"], ["#4a0f33", C.magenta]];
export const T14 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0, drift: 0, hand: 4, roll: 0.002 },
  fx: { grain: 0.06, vig: 0.65, bloom: 0.7, sat: 1.1 },
  fxAt: (B) => ({ motion: 0.16 * Math.sin(Math.PI * smooth(0.82, 1, B.sp)) * (B.si < B.spec.scenes.length - 1 ? 1 : 0) }),
  bg(ctx, B) {
    const camX = (B.si + ease.inOut(smooth(0.82, 1, B.sp))) * W;
    for (let i = Math.floor(camX / W); i <= Math.floor(camX / W) + 1; i++) {
      const [dark, hot] = ROOM_COL[i % 5], ox = i * W - camX;
      ctx.save(); ctx.translate(ox, 0); ctx.beginPath(); ctx.rect(0, 0, W, H); ctx.clip();
      vgrad(ctx, [[0, dark], [1, "#07060d"]]);
      radial(ctx, 540, 600, 800, [[0, rgba(hot, 0.45)], [1, rgba(hot, 0)]]);
      for (let k = 0; k < 9; k++) glow(ctx, 90 + k * 112, 250 + Math.sin(k * 2 + i) * 40, 70, hot, 0.8); // string lights
      ctx.fillStyle = "#0a0812"; ctx.fillRect(0, 1360, W, 600);
      const kind = i % 5;
      for (let k = 0; k < 2; k++) { // game table (round table / dartboard / cards / floor tiles / bean bags) with players
        const x = 270 + k * 540, y = 1080;
        ctx.fillStyle = "#14101c"; ctx.beginPath(); ctx.ellipse(x, y + 140, 200, 54, 0, 0, 7); ctx.fill();
        ctx.strokeStyle = rgba(hot, 0.9); ctx.lineWidth = 7; ctx.beginPath(); ctx.ellipse(x, y + 140, 200, 54, 0, 0, 7); ctx.stroke();
        for (const p of [-1, 0, 1]) person(ctx, x + p * 150, y + 230 - (p === 0 ? 70 : 0), 56 - (p === 0 ? 10 : 0), "#08060d", Math.sin(B.t * 2.5 + k + p) * 5, p >= 0);
        if (kind === 1) { ctx.strokeStyle = hot; ctx.lineWidth = 5; for (let c = 1; c < 4; c++) { ctx.beginPath(); ctx.arc(x, 700 + k * 20, c * 56, 0, 7); ctx.stroke(); } }
        if (kind === 3) { ctx.fillStyle = rgba(hot, 0.6); ctx.fillRect(x - 40, y + 60, 80, 54); }
      }
      ctx.restore();
    }
  },
};

export const T15 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.07, glow: 11 },
  cam: { push: 0.04, drift: 6, roll: 0.003 },
  fx: { grain: 0.04, vig: 0.7, bloom: 1, sat: 1.05, ab: 0.004 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#05050c"], [1, "#0a0618"]]);
    const ph = (B.t * 0.28) % 1;
    for (let i = 16; i >= 0; i--) { // endless frames receding into the mirror
      const s = Math.pow(0.82, i + ph - 1), w = W * 0.96 * s, h = H * 0.9 * s;
      ctx.save(); ctx.translate(W / 2, 960); ctx.rotate(Math.sin(B.t * 0.2) * 0.012 * (i % 2 ? 1 : -1));
      ctx.strokeStyle = i % 2 ? rgba("#8E5CFF", 0.8 * (1 - i / 17)) : rgba("#18e0ff", 0.7 * (1 - i / 17)); ctx.lineWidth = Math.max(2, 14 * s); ctx.shadowColor = ctx.strokeStyle; ctx.shadowBlur = 24 * s;
      ctx.beginPath(); ctx.roundRect(-w / 2, -h / 2, w, h, 40 * s); ctx.stroke();
      ctx.shadowBlur = 0; ctx.fillStyle = `rgba(108,43,255,${0.03 * (i % 2)})`; ctx.fill();
      if (i > 1 && i < 12) { ctx.scale(i % 2 ? -1 : 1, 1); person(ctx, 0, 300 * s, 60 * s, `rgba(244,239,230,${0.1 + 0.1 * (1 - i / 12)})`, 0, 1); }
      ctx.restore();
    }
    ctx.save(); ctx.globalCompositeOperation = "lighter"; const sx = ((B.t * 0.35) % 1.6 - 0.3) * W; // moving sheen
    const g = ctx.createLinearGradient(sx - 200, 0, sx + 200, H); g.addColorStop(0, "rgba(255,255,255,0)"); g.addColorStop(0.5, "rgba(190,200,255,.1)"); g.addColorStop(1, "rgba(255,255,255,0)");
    ctx.fillStyle = g; ctx.fillRect(0, 0, W, H); ctx.restore();
  },
};

const PANEL_FILL = ["#ffd84a", "#ff2e93", "#6C2BFF", "#25c8ff", "#f4efe6"];
const LAYOUTS = [
  [[[60, 230], [530, 215], [510, 860], [60, 880]], [[560, 215], [1020, 230], [1020, 870], [540, 860]], [[60, 905], [520, 890], [500, 1560], [60, 1570]], [[550, 895], [1020, 900], [1020, 1560], [530, 1560]]],
  [[[60, 230], [1020, 215], [1020, 650], [60, 690]], [[60, 720], [1020, 690], [1020, 1130], [60, 1170]], [[60, 1200], [1020, 1160], [1020, 1580], [60, 1590]]],
  [[[60, 230], [1020, 220], [1020, 980], [60, 1010]], [[60, 1040], [520, 1010], [510, 1580], [60, 1590]], [[550, 1005], [1020, 990], [1020, 1580], [540, 1580]]],
];
export const T16 = {
  motifStyle: "ink",
  text: { fam: FONT.comic, wt: 400, track: 0.02, stroke: { w: 14, color: "#0B0B14" }, shadow: "rgba(0,0,0,0)", lh: 1.0, scale: 1.1 },
  cam: { push: 0.02, drift: 3, shake: 1.3 },
  fx: { grain: 0.04, vig: 0.3, bloom: 0.3, sat: 1.15, comic: 1, ab: 0.0018, con: 1.1 },
  bg(ctx, B) {
    fill(ctx, "#0B0B14");
    LAYOUTS[B.si % 3].forEach((pts, i) => {
      const k = ease.back(clamp((B.lt - i * 0.12) / 0.4)), cx = pts.reduce((s, p) => s + p[0], 0) / 4, cy = pts.reduce((s, p) => s + p[1], 0) / 4;
      if (k <= 0) return;
      ctx.save(); ctx.translate(cx, cy); ctx.scale(k, k); ctx.translate(-cx, -cy);
      ctx.beginPath(); pts.forEach(([x, y], j) => (j ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); ctx.closePath();
      ctx.fillStyle = PANEL_FILL[(B.si * 2 + i) % 5]; ctx.fill(); ctx.save(); ctx.clip();
      ctx.fillStyle = "rgba(0,0,0,.13)"; const n = 28; // speed lines from the panel centre
      for (let l = 0; l < n; l++) { const a = (l / n) * 6.283 + B.t * 0.15, r = 1700; ctx.beginPath(); ctx.moveTo(cx, cy); ctx.lineTo(cx + Math.cos(a - 0.04) * r, cy + Math.sin(a - 0.04) * r); ctx.lineTo(cx + Math.cos(a + 0.04) * r, cy + Math.sin(a + 0.04) * r); ctx.fill(); }
      ctx.restore(); ctx.lineWidth = 12; ctx.strokeStyle = "#0B0B14"; ctx.lineJoin = "miter"; ctx.stroke(); ctx.restore();
    });
  },
};

export const T17 = {
  motifStyle: "blueprint",
  text: { fam: FONT.mono, wt: 700, track: 0.03, shadow: "rgba(0,20,60,.8)", scale: 0.92 },
  cam: { push: 0.02, drift: 4 },
  fx: { grain: 0.04, vig: 0.5, bloom: 0.5, sat: 0.9, gain: [0.95, 1.02, 1.1] },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#0f3a86"], [1, "#071d4a"]]);
    grid(ctx, { step: 40, color: "rgba(200,225,255,.07)", lw: 1 }); grid(ctx, { step: 200, color: "rgba(200,225,255,.16)", lw: 2 });
    ctx.save(); ctx.translate(W / 2, 960); ctx.rotate(B.t * 0.05); ctx.strokeStyle = "rgba(200,225,255,.14)"; ctx.lineWidth = 2;
    for (const r of [300, 420, 520]) { ctx.beginPath(); ctx.arc(0, 0, r, 0, 7); ctx.stroke(); }
    ctx.beginPath(); ctx.moveTo(-560, 0); ctx.lineTo(560, 0); ctx.moveTo(0, -560); ctx.lineTo(0, 560); ctx.stroke(); ctx.restore();
    const k = ease.inOut(clamp(B.sp * 1.4)), dash = (len) => ctx.setLineDash([len, 4000]);
    ctx.save(); ctx.strokeStyle = "rgba(235,245,255,.75)"; ctx.lineWidth = 3; ctx.lineCap = "round"; dash(1400 * k); ctx.lineDashOffset = 0;
    ctx.beginPath(); ctx.rect(70, 235, W - 140, 1365); ctx.stroke(); // sheet border drawn on
    dash(500 * k); ctx.beginPath(); ctx.moveTo(110, 1520); ctx.lineTo(610, 1520); ctx.moveTo(110, 1500); ctx.lineTo(110, 1540); ctx.moveTo(610, 1500); ctx.lineTo(610, 1540); ctx.stroke(); // dimension line
    ctx.setLineDash([]); ctx.fillStyle = "rgba(235,245,255,.8)"; ctx.font = `600 26px ${FONT.mono}`; ctx.textAlign = "center"; ctx.globalAlpha = k; ctx.fillText(`STEP ${B.si + 1} / ${B.spec.scenes.length}`, 360, 1486); ctx.globalAlpha = 1;
    ctx.setLineDash([14, 12]); ctx.beginPath(); ctx.arc(860, 1420, 70 * k, 0, 7); ctx.stroke(); ctx.setLineDash([]);
    ctx.font = `700 44px ${FONT.mono}`; ctx.globalAlpha = k; ctx.fillText(String(B.si + 1), 860, 1432); ctx.restore();
  },
};

export const T18 = {
  motifStyle: "paper",
  text: {
    fam: FONT.hand, wt: 400, track: 0.02, shadow: "rgba(0,0,0,0)", scale: 1.0,
    map: { bone: "#14101c", amber: "#b3470a", magenta: "#c20f6a", ghost: "#4a4a60", ultraviolet: "#4a1fd0" },
    plate(ctx, { w, h }) { // every text card sits on a HELLO I'M name tag
      const x = -w / 2 - 70, y = -h / 2 - 210, pw = w + 140, ph = h + 260;
      ctx.save(); ctx.shadowColor = "rgba(0,0,0,.55)"; ctx.shadowBlur = 40; ctx.shadowOffsetY = 18; ctx.fillStyle = C.bone; ctx.beginPath(); ctx.roundRect(x, y, pw, ph, 36); ctx.fill(); ctx.shadowColor = "transparent";
      ctx.save(); ctx.clip(); ctx.fillStyle = C.magenta; ctx.fillRect(x, y, pw, 150); ctx.restore();
      ctx.fillStyle = "#fff"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.font = `800 54px ${FONT.head}`; ctx.letterSpacing = "10px"; ctx.fillText("HELLO", 0, y + 56);
      ctx.font = `700 30px ${FONT.head}`; ctx.letterSpacing = "8px"; ctx.fillText("I'M", 0, y + 114); ctx.restore();
    },
  },
  cam: { push: 0.03, drift: 8, roll: 0.004 },
  fx: { grain: 0.05, vig: 0.6, bloom: 0.45, sat: 1.05 },
  bg(ctx, B) {
    vgrad(ctx, [[0, "#140a22"], [1, "#0b0814"]]);
    const s = layer("tags", 270, 480), g = s.ctx; g.scale(0.25, 0.25);
    for (let row = 0; row < 7; row++) {
      const dir = row % 2 ? 1 : -1, off = (B.t * 38 * dir) % 380;
      for (let i = -1; i < 5; i++) {
        const x = i * 380 + off + (row % 2) * 90, y = 150 + row * 280, hue = pal[(i + row * 2 + 10) % 5];
        g.save(); g.translate(x, y); g.rotate(((i * 7 + row * 3) % 5 - 2) * 0.04); g.fillStyle = "rgba(244,239,230,.9)"; g.beginPath(); g.roundRect(0, 0, 330, 220, 22); g.fill();
        g.fillStyle = hue; g.fillRect(0, 0, 330, 70); g.restore();
      }
    }
    ctx.globalAlpha = 0.5; ctx.save(); ctx.filter = "blur(2px)"; ctx.drawImage(s.canvas, -40, -40, W + 80, H + 80); ctx.restore(); ctx.globalAlpha = 1;
    ctx.fillStyle = "rgba(10,6,20,.58)"; ctx.fillRect(0, 0, W, H);
  },
};

export const T19 = {
  motifStyle: "flat",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.03, drift: 5 },
  fx: { grain: 0.06, vig: 0.65, bloom: 0.7, sat: 1.05, ab: 0.0015 },
  bg(ctx, B) {
    const u = B.u, sky = ramp([[0, "#1c2a4a"], [0.18, "#c97a64"], [0.4, "#5e93b8"], [0.65, "#d98f45"], [0.82, "#5a2563"], [1, "#0a0a1c"]], u).map((v) => v * 0.78);
    vgrad(ctx, [[0, rgb(sky.map((v) => v * 0.7))], [1, rgb(sky)]]);
    const wx = 150, wy = 330, ww = 780, wh = 800;
    ctx.save(); ctx.beginPath(); ctx.rect(wx, wy, ww, wh); ctx.clip(); // window onto the day's sky with sun then moon
    vgrad(ctx, [[0, rgb(sky.map((v) => v * 0.8))], [1, rgb(sky.map((v) => Math.min(255, v * 1.5)))]], 0, wy, 0, wy + wh);
    const ang = u * Math.PI, sx = wx + ww / 2 - Math.cos(ang) * 360, sy = wy + wh - Math.sin(ang) * 640;
    glow(ctx, sx, sy, 220, u > 0.78 ? "#dfe6ff" : "#ffd18a", 0.95); ctx.restore();
    ctx.strokeStyle = "#07060d"; ctx.lineWidth = 16; ctx.strokeRect(wx, wy, ww, wh); ctx.beginPath(); ctx.moveTo(wx + ww / 2, wy); ctx.lineTo(wx + ww / 2, wy + wh); ctx.stroke();
    const fy = 1250; ctx.fillStyle = "#120d14"; ctx.fillRect(-40, fy, W + 80, H); // floor
    ctx.save(); ctx.beginPath(); ctx.rect(-40, fy, W + 80, 500); ctx.clip(); ctx.globalCompositeOperation = "lighter"; ctx.fillStyle = `rgba(255,200,130,${0.22 * Math.sin(Math.PI * clamp(u * 1.15))})`;
    const px = 300 + u * 500; ctx.beginPath(); ctx.moveTo(px - 200, fy); ctx.lineTo(px + 250, fy); ctx.lineTo(px + 550 - 300 * u, fy + 420); ctx.lineTo(px - 450, fy + 420); ctx.fill(); ctx.restore();
    ctx.fillStyle = "#07060d"; ctx.beginPath(); ctx.ellipse(540, fy + 150, 150, 26, 0, 0, 7); ctx.fill(); // the chair: always there
    ctx.strokeStyle = "#07060d"; ctx.lineWidth = 16; ctx.lineCap = "round"; ctx.beginPath(); ctx.moveTo(470, fy + 110); ctx.lineTo(460, fy + 160); ctx.moveTo(610, fy + 110); ctx.lineTo(620, fy + 160); ctx.stroke();
    ctx.fillRect(455, fy + 60, 170, 24); ctx.fillRect(455, fy - 80, 22, 150);
    const n = Math.floor(smooth(0.15, 0.85, u) * 7);
    for (let i = 0; i < n; i++) { const x = [260, 820, 140, 940, 360, 720, 540][i], y = fy + 60 + (i % 3) * 70; person(ctx, x, y + 90, 38 - (i % 3) * 3, "#07060d", Math.sin(B.t * 2 + i) * 3, i % 2); }
    if (u > 0.85) { glow(ctx, 540, fy - 40, 300, C.amber, 0.25 * smooth(0.85, 1, u)); }
  },
};

export const T20 = {
  motifStyle: "glow",
  text: { fam: FONT.head, wt: 800, track: 0.05 },
  cam: { push: 0.04, drift: 12, roll: 0.006 },
  fx: { grain: 0.05, vig: 0.55, bloom: 0.8, sat: 1.1 },
  bg(ctx, B) {
    const t = B.t * 0.16, stops = [[0, "#07040f"], [0.42, "#1f0b5a"], [0.58, "#6C2BFF"], [0.72, "#FF2E93"], [0.88, "#FFB020"], [1, "#fff0d0"]];
    field(ctx, (x, y) => {
      const qx = fbm(x * 2.2 + t, y * 3.2, t * 0.7), qy = fbm(x * 2.2 + 5.2, y * 3.2 + 1.3 + t, t * 0.5);
      const v = fbm(x * 2.2 + 3 * qx, y * 3.2 + 3 * qy, t), ridge = Math.pow(1 - Math.abs(v * 2 - 1), 6) * 0.25;
      return ramp(stops, Math.pow(v, 1.7) * 1.35 + ridge - 0.05);
    }, { w: 72, h: 128 });
    dust(ctx, B, { n: 24, size: 1.5, alpha: 0.4, seed: 4 });
  },
};

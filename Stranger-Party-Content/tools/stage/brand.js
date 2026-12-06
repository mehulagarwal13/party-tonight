// Brand layer drawn on top of every scene: corner bug, end-card lockup, phone "app" frame, cover title.
import { C, FONT } from "./style.js";
import { clamp, ease, lerp, rng, W, H } from "./util.js";

const WORDMARK = "STRANGER PARTY";

export function drawBug(ctx, t, a) {
  if (a <= 0) return;
  ctx.save(); ctx.globalAlpha *= a;
  ctx.translate(972, 272);
  ctx.shadowColor = "rgba(255,176,32,.55)"; ctx.shadowBlur = 18;
  ctx.fillStyle = C.amber; ctx.beginPath(); ctx.arc(0, 0, 32, 0, 7); ctx.fill();
  ctx.shadowBlur = 0; ctx.fillStyle = "#14101c"; ctx.font = `800 44px ${FONT.head}`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText("?", 0, 3);
  ctx.restore();
}

/** Lockup per bible: amber "?" pulses once, letters stagger in, tagline in ghost, then the CTA. p = seconds since endCard.t0. */
export function drawEndCard(ctx, p, card, look) {
  if (p < 0) return;
  const dim = ease.out(clamp(p / 0.5));
  ctx.save();
  ctx.fillStyle = `rgba(8,8,16,${0.78 * dim})`; ctx.fillRect(0, 0, W, H);
  const g = ctx.createRadialGradient(540, 960, 0, 540, 960, 760);
  g.addColorStop(0, `rgba(108,43,255,${0.38 * dim})`); g.addColorStop(1, "rgba(108,43,255,0)");
  ctx.fillStyle = g; ctx.fillRect(0, 0, W, H);
  // drifting dust so the held lockup is never static
  const r = rng(5);
  ctx.fillStyle = C.bone;
  for (let i = 0; i < 46; i++) {
    const x = r() * W, y = ((r() * H - p * (14 + r() * 26)) % H + H) % H, s = 1 + r() * 2.4;
    ctx.globalAlpha = dim * (0.12 + 0.35 * r()) * (0.6 + 0.4 * Math.sin(p * 2 + i));
    ctx.beginPath(); ctx.arc(x, y, s, 0, 7); ctx.fill();
  }
  ctx.globalAlpha = 1;

  const fs = 74, cy = 960, circleD = 112;
  ctx.font = `800 ${fs}px ${FONT.head}`; ctx.letterSpacing = `${fs * 0.07}px`;
  const wordW = ctx.measureText(WORDMARK).width, total = circleD + 34 + wordW, k = Math.min(1, 880 / total);
  ctx.translate(W / 2, cy); ctx.scale(k, k);
  const x0 = -total / 2;
  // amber "?" pulses once
  const pk = clamp((p - 0.1) / 0.5), pulse = 1 + 0.16 * Math.sin(Math.min(1, pk) * Math.PI) * (pk < 1 ? 1 : 0);
  ctx.save(); ctx.translate(x0 + circleD / 2, 0); ctx.scale(pulse, pulse); ctx.globalAlpha = clamp(p / 0.2);
  ctx.shadowColor = "rgba(255,176,32,.7)"; ctx.shadowBlur = 30; ctx.fillStyle = C.amber; ctx.beginPath(); ctx.arc(0, 0, circleD / 2, 0, 7); ctx.fill();
  ctx.shadowBlur = 0; ctx.fillStyle = "#14101c"; ctx.font = `800 ${circleD * 0.78}px ${FONT.head}`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.letterSpacing = "0px"; ctx.fillText("?", 0, circleD * 0.05);
  if (pk > 0 && pk < 1) { ctx.globalAlpha = (1 - pk) * 0.7; ctx.strokeStyle = C.amber; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(0, 0, circleD / 2 + pk * 90, 0, 7); ctx.stroke(); }
  ctx.restore();
  // letters slide in; 8 frames (0.27 s) between the two words
  ctx.font = `800 ${fs}px ${FONT.head}`; ctx.letterSpacing = "0px"; ctx.textBaseline = "middle"; ctx.textAlign = "left";
  let x = x0 + circleD + 34;
  [...WORDMARK].forEach((ch, i) => {
    const adv = ctx.measureText(ch).width + fs * 0.07, delay = 0.35 + i * 0.045 + (i > 7 ? 0.27 : 0);
    const q = ease.out(clamp((p - delay) / 0.45));
    ctx.save(); ctx.globalAlpha = q; ctx.shadowColor = "rgba(108,43,255,.9)"; ctx.shadowBlur = 34; ctx.fillStyle = C.bone;
    ctx.fillText(ch, x + (1 - q) * 46, 0); ctx.restore();
    x += adv;
  });
  ctx.restore();

  const tag = ease.out(clamp((p - 1.5) / 0.6));
  ctx.save(); ctx.translate(W / 2, 1066 + (1 - tag) * 14); ctx.globalAlpha = tag;
  ctx.fillStyle = C.ghost; ctx.font = `500 40px ${FONT.body}`; ctx.letterSpacing = "1.5px"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillText("Strangers Today. Stories Tomorrow.", 0, 0); ctx.restore();

  const cta = ease.out(clamp((p - 2.0) / 0.5));
  if (card.cta && cta > 0) {
    ctx.save(); ctx.translate(W / 2, 1250 + (1 - cta) * 24); ctx.globalAlpha = cta;
    let px = 48; // long CTAs shrink so the pill always fits the safe width
    const fit = () => { ctx.font = `800 ${px}px ${FONT.head}`; ctx.letterSpacing = `${px / 12}px`; return ctx.measureText(card.cta).width; };
    while (fit() > 740 && px > 28) px -= 2;
    const tw = fit(), pw = Math.min(880, tw + 110);
    ctx.shadowColor = "rgba(255,176,32,.45)"; ctx.shadowBlur = 24; ctx.strokeStyle = C.amber; ctx.lineWidth = 4;
    ctx.beginPath(); ctx.roundRect(-pw / 2, -50, pw, 100, 50); ctx.stroke(); ctx.shadowBlur = 0;
    ctx.fillStyle = C.bone; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(card.cta, 0, 3); ctx.restore();
  }
}

/** Phone with a screenshot and a COMING SOON caption. img may be null if loading failed (caller skips then). */
export function drawApp(ctx, L, t, img) {
  const p = t - L.at;
  if (p < 0 || t > L.until) return;
  const a = clamp(p / 0.3) * clamp((L.until - t) / 0.3), q = ease.expo(clamp(p / 0.9));
  const pw = 420, ph = 860, sw = pw - 34, sh = ph - 34;
  ctx.save(); ctx.globalAlpha *= a;
  ctx.translate(W / 2, 945 + (1 - q) * 520 + Math.sin(t * 1.3) * 8); ctx.rotate((1 - q) * 0.12 + Math.sin(t * 0.8) * 0.012);
  ctx.shadowColor = "rgba(108,43,255,.55)"; ctx.shadowBlur = 70; ctx.fillStyle = "#08080f"; ctx.beginPath(); ctx.roundRect(-pw / 2, -ph / 2, pw, ph, 64); ctx.fill();
  ctx.shadowBlur = 0; ctx.strokeStyle = "rgba(244,239,230,.75)"; ctx.lineWidth = 5; ctx.stroke();
  ctx.save(); ctx.beginPath(); ctx.roundRect(-sw / 2, -sh / 2, sw, sh, 48); ctx.clip();
  const s = Math.max(sw / img.width, sh / img.height);
  ctx.drawImage(img, -img.width * s / 2, -img.height * s / 2, img.width * s, img.height * s);
  const gl = ctx.createLinearGradient(-sw / 2, -sh / 2, sw / 2, sh / 2); gl.addColorStop(0, "rgba(255,255,255,.12)"); gl.addColorStop(0.4, "rgba(255,255,255,0)");
  ctx.fillStyle = gl; ctx.fillRect(-sw / 2, -sh / 2, sw, sh);
  ctx.restore();
  ctx.fillStyle = "#08080f"; ctx.beginPath(); ctx.roundRect(-70, -sh / 2 + 10, 140, 34, 17); ctx.fill();
  ctx.restore();
  // caption pill
  const cp = ease.out(clamp((p - 0.5) / 0.4));
  ctx.save(); ctx.globalAlpha *= a * cp; ctx.translate(W / 2, 1450 + (1 - cp) * 16);
  ctx.font = `800 40px ${FONT.head}`; ctx.letterSpacing = "6px";
  const label = L.caption || "COMING SOON", tw = ctx.measureText(label).width + 90;
  ctx.fillStyle = C.amber; ctx.shadowColor = "rgba(255,176,32,.5)"; ctx.shadowBlur = 26; ctx.beginPath(); ctx.roundRect(-tw / 2, -44, tw, 88, 44); ctx.fill(); ctx.shadowBlur = 0;
  ctx.fillStyle = "#14101c"; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText(label, 3, 3); ctx.restore();
}

/** Cover: "DAY NN / 30" and the title, low in the frame, over a soft scrim. */
export function drawCoverTitle(ctx, spec) {
  const g = ctx.createLinearGradient(0, 1250, 0, 1700); g.addColorStop(0, "rgba(8,8,16,0)"); g.addColorStop(1, "rgba(8,8,16,.82)");
  ctx.save(); ctx.fillStyle = g; ctx.fillRect(0, 1250, W, 450);
  ctx.textAlign = "center"; ctx.textBaseline = "middle";
  ctx.fillStyle = C.amber; ctx.font = `800 38px ${FONT.head}`; ctx.letterSpacing = "10px"; ctx.fillText(`DAY ${String(spec.day).padStart(2, "0")} / 30`, W / 2, 1440);
  let px = 84; const title = spec.title.toUpperCase();
  ctx.font = `800 ${px}px ${FONT.head}`; ctx.letterSpacing = `${px * 0.04}px`;
  while (ctx.measureText(title).width > 880 && px > 44) { px -= 4; ctx.font = `800 ${px}px ${FONT.head}`; ctx.letterSpacing = `${px * 0.04}px`; }
  ctx.fillStyle = C.bone; ctx.shadowColor = "rgba(0,0,0,.7)"; ctx.shadowBlur = 24; ctx.fillText(title, W / 2, 1520);
  ctx.restore();
}

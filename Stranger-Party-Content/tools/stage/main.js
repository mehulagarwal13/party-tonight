// Stage entry: window.setup(spec, opts) once, then window.renderFrame(t) -> JPEG data URL, a pure function of t.
import { W, H, clamp, lerp, smooth, noise, rng } from "./util.js";
import { createPost, DEFAULT_FX, TRANS } from "./post.js";
import { drawText } from "./text.js";
import { drawMotif } from "./motifs.js";
import { drawBug, drawEndCard, drawApp, drawCoverTitle } from "./brand.js";
import { LOOKS, FALLBACK } from "./looks.js";

const TRANS_DUR = { flash: 0.36, whip: 0.42, glitch: 0.32, ink: 0.95, zoom: 0.55, dissolve: 0.7, wipe: 0.55 };
const KICK = { boom: 1.3, hit: 1, glitch: 0.5, static: 0.4, clap: 0.55, snap: 0.45, pop: 0.3, click: 0.25, knock: 0.45, whoosh: 0.12 };
const MOTIF_Y = { top: 600, center: 910, bottom: 1250, "lower-third": 1200 };

let S; // everything set up once

window.setup = async (spec, opts) => {
  const scale = opts.scale || 1;
  const out = document.getElementById("out");
  out.width = Math.round(W * scale); out.height = Math.round(H * scale);
  const mk = () => { const c = document.createElement("canvas"); c.width = out.width; c.height = out.height; return c; };
  const A = mk(), B = mk();
  const images = {};
  for (const [rel, url] of Object.entries(opts.images || {})) {
    images[rel] = await new Promise((res) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => res(null); im.src = url; });
  }
  const events = [];
  for (const s of spec.audio.sfx) if (KICK[s.name]) events.push({ t: s.at, w: KICK[s.name], glitch: s.name === "glitch" || s.name === "static" });
  for (const sc of spec.scenes) for (const l of sc.layers) if (l.type === "text" && l.anim === "slam") events.push({ t: l.at + 0.17, w: 0.8 });
  S = { spec, scale, out, A, B, ctxA: A.getContext("2d"), ctxB: B.getContext("2d"), post: createPost(out), images, events, look: LOOKS[spec.treatment] || FALLBACK, bpm: spec.audio.bpm, hook: spec.meta?.hookSec ?? 2.5 };
  return Object.keys(images).filter((k) => !images[k]);
};

const intensity = (t) => {
  const pts = S.spec.audio.intensity;
  if (t <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) if (t <= pts[i][0]) return lerp(pts[i - 1][1], pts[i][1], smooth(pts[i - 1][0], pts[i][0], t));
  return pts[pts.length - 1][1];
};
const kickAt = (t) => Math.min(1.6, S.events.reduce((s, e) => (t >= e.t ? s + e.w * Math.exp(-(t - e.t) / 0.11) : s), 0));
const glitchAt = (t) => S.events.reduce((s, e) => (e.glitch && t >= e.t ? Math.max(s, Math.exp(-(t - e.t) / 0.18)) : s), 0);

/** Camera transform: slow push, drift and handheld wobble on bg (strength 1) and a gentler version on layers. */
function camera(ctx, B, strength) {
  const c = B.look.cam || {}, sp = clamp(B.sp);
  const zoom = 1 + (0.05 + (c.push ?? 0.05) * sp) * strength + B.kick * 0.012 * strength;
  const dx = (Math.sin(B.t * 0.37 + B.si) * (c.drift ?? 14) + (noise(B.t * 2.1, B.si) - 0.5) * (c.hand ?? 0) * 2) * strength + (noise(B.t * 45, 3) - 0.5) * B.kick * 22 * (c.shake ?? 1);
  const dy = (Math.cos(B.t * 0.29 + B.si) * (c.drift ?? 14) * 0.7 + (noise(B.t * 1.7, B.si + 5) - 0.5) * (c.hand ?? 0) * 2) * strength + (noise(B.t * 45, 9) - 0.5) * B.kick * 22 * (c.shake ?? 1);
  ctx.translate(W / 2 + dx, H / 2 + dy);
  ctx.rotate((Math.sin(B.t * 0.21 + B.si * 2) * (c.roll ?? 0.004)) * strength + (noise(B.t * 40, 1) - 0.5) * B.kick * 0.008 * (c.shake ?? 1));
  ctx.scale(zoom, zoom); ctx.translate(-W / 2, -H / 2);
}

function paintScene(ctx, si, t) {
  const sc = S.spec.scenes[si], look = S.look, spec = S.spec;
  const kick = kickAt(t);
  const B = { t, st: look.step ? Math.floor(t * look.step) / look.step : t, dur: spec.durationSec, u: t / spec.durationSec, sc, si, sp: (t - sc.t0) / (sc.t1 - sc.t0), lt: t - sc.t0,
    tag: sc.bg || "", k: intensity(t), kick, look, rand: (n) => rng(si * 1000 + n), spec };
  ctx.setTransform(S.scale, 0, 0, S.scale, 0, 0);
  ctx.globalAlpha = 1; ctx.globalCompositeOperation = "source-over"; ctx.shadowColor = "transparent"; ctx.letterSpacing = "0px";
  ctx.save(); camera(ctx, B, 1); (look.bg || FALLBACK.bg)(ctx, B); ctx.restore();

  const live = sc.layers.filter((l) => t >= l.at - 0.001 && t <= l.until + 0.001);
  const centreMotif = live.some((l) => l.type === "motif" && (!l.pos || l.pos === "center"));
  const centreText = live.some((l) => l.type === "text" && (!l.pos || l.pos === "center"));
  const clash = centreMotif && centreText;
  const endP = spec.endCard ? t - spec.endCard.t0 : -1;
  const layerAlpha = endP > 0 ? 1 - smooth(0, 0.4, endP) : 1;

  ctx.save(); camera(ctx, B, 0.45); ctx.globalAlpha = layerAlpha;
  const st = look.step ? B.st : t;
  for (const l of live) {
    if (l.type === "motif") {
      const custom = l.pos && typeof l.pos === "object";
      const y = custom ? l.pos.y : clash && (!l.pos || l.pos === "center") ? 770 : MOTIF_Y[l.pos] ?? MOTIF_Y.center;
      drawMotif(ctx, { ...l, at: l.at }, st, look, { x: custom ? l.pos.x : W / 2, y, scale: clash && !custom ? 0.78 : 1 });
    } else if (l.type === "app") {
      const img = S.images[l.image];
      if (img) drawApp(ctx, l, t, img);
    }
  }
  ctx.restore();
  ctx.save(); camera(ctx, B, 0.2); ctx.globalAlpha = layerAlpha;
  for (const l of live) if (l.type === "text") drawText(ctx, l, st, look, { bpm: S.bpm, yShift: clash && (!l.pos || l.pos === "center") ? 400 : 0 });
  ctx.restore();

  ctx.setTransform(S.scale, 0, 0, S.scale, 0, 0);
  if (!S.cover) drawBug(ctx, t, smooth(S.hook, S.hook + 0.4, t) * (1 - smooth(0, 0.3, endP)));
  if (spec.endCard && endP >= 0) drawEndCard(ctx, endP, spec.endCard, look);
  if (S.cover) drawCoverTitle(ctx, spec);
  return B;
}

window.renderFrame = (t, o = {}) => {
  S.cover = !!o.cover;
  const { spec, look } = S, sc = spec.scenes;
  let si = sc.findIndex((s) => t >= s.t0 && t < s.t1); if (si < 0) si = sc.length - 1;
  // transition window straddles the boundary, only when it does not collide with the end card
  let trans = null, ai = si, bi = si;
  for (let i = 0; i < sc.length - 1; i++) {
    const type = sc[i].transition || "cut", d = TRANS_DUR[type];
    if (!d) continue;
    const start = sc[i].t1 - d * 0.35;
    if (t >= start && t < start + d && start + d < (spec.endCard?.t0 ?? 1e9)) { trans = { type: TRANS[type], p: (t - start) / d }; ai = i; bi = i + 1; }
  }
  const Bscene = paintScene(S.ctxA, trans ? ai : si, t);
  if (trans) paintScene(S.ctxB, bi, t);
  const fx = { ...DEFAULT_FX, ...look.fx };
  const kick = Bscene.kick;
  fx.ab += 0.007 * kick; fx.bloom += 0.3 * kick + 0.15 * Bscene.k; fx.glitch = Math.max(fx.glitch, glitchAt(t));
  if (trans && trans.type === TRANS.glitch) fx.glitch = Math.max(fx.glitch, Math.sin(Math.PI * trans.p) * 0.6);
  if (look.fxAt) Object.assign(fx, look.fxAt(Bscene, fx));
  fx.fade = smooth(spec.durationSec - 0.45, spec.durationSec, t);
  if (S.cover) fx.fade = 0;
  S.post(S.A, S.B, trans, fx, t);
  return o.png ? S.out.toDataURL("image/png") : S.out.toDataURL("image/jpeg", S.scale < 1 ? 0.88 : 0.93);
};

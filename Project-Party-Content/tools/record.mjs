#!/usr/bin/env node
// Records the day videos (1080x1920, silent, captions burned in) into day-NN/video.mp4.
//   node tools/record.mjs --day 8            explainer version of day 8 (no app needed)
//   node tools/record.mjs --day 8 --app      use real screen recordings of the app where the day has them
//   node tools/record.mjs --all              every day, explainer version
//   node tools/record.mjs --all --app        only the days that have app screens, recorded from the real app
//   node tools/record.mjs --list             what each day contains and what was recorded last
// The app must be running for --app: tools/start-app.sh
import fs from "node:fs";
import path from "node:path";
import { openStage, capture, duration, sleep, ROOT, TOOLS, WEB, API } from "./lib/engine.mjs";
import { makeCtx, getFlow } from "./lib/app-flows.mjs";
import { days } from "./content/days.mjs";
import { playlist } from "./lib/playlist.mjs";

const argv = process.argv.slice(2);
const flag = (n) => argv.includes("--" + n);
const val = (n) => { const i = argv.indexOf("--" + n); return i >= 0 ? argv[i + 1] : undefined; };
const STATUS = path.join(TOOLS, "status.json");
const status = fs.existsSync(STATUS) ? JSON.parse(fs.readFileSync(STATUS, "utf8")) : {};
const pad = (n) => String(n).padStart(2, "0");
const hasApp = (d) => d.beats.some((b) => b.app);

async function appUp() {
  try { return (await fetch(`${API}/ready`)).ok && (await fetch(WEB)).ok; } catch { return false; }
}

async function recordDay(d, useApp) {
  const beats = playlist(d);
  const outDir = path.join(ROOT, `day-${pad(d.n)}`);
  const out = path.join(outDir, "video.mp4");
  const total = beats.reduce((s, b) => s + b.d, 0);
  const stage = await openStage({ day: d.n, total: 30 });
  const ctx = makeCtx(stage.page);
  const appBeat = (b) => useApp && b.app;
  const prep = async (b) => { const f = getFlow(b.app); await ctx.prepare(f.as, f.path); };
  try {
    if (appBeat(beats[0])) await prep(beats[0]);
    let cover = false;
    const r = await capture(stage.page, total, async () => {
      let pending = null;
      for (let i = 0; i < beats.length; i++) {
        const b = beats[i];
        const phone = appBeat(b);
        if (phone && !b.cont && i > 0) await (pending ?? prep(b)); // pending: loaded while the previous beat played
        pending = null;
        await stage.page.evaluate((x) => window.showBeat(x), { cap: b.cap, dark: b.dark, scene: phone ? { k: "phone" } : b.scene });
        const nb = beats[i + 1];
        if (nb && appBeat(nb) && !nb.cont && !phone) pending = prep(nb);
        const t0 = Date.now();
        if (phone) {
          await getFlow(b.app).run(ctx, b.d);
        } else {
          if (i === 0 && !cover) { await sleep(1800); await stage.page.screenshot({ path: path.join(outDir, "cover.png") }); cover = true; }
          const left = b.d * 1000 - (Date.now() - t0);
          if (left > 0) await sleep(left);
        }
      }
    }, out);
    const secs = duration(out);
    Object.assign(status, fs.existsSync(STATUS) ? JSON.parse(fs.readFileSync(STATUS, "utf8")) : {}); // other recorders may have written meanwhile
    status[d.n] = { mode: useApp && d.beats.some((b) => b.app) ? "app" : "explainer", seconds: +secs.toFixed(1), at: new Date().toISOString().slice(0, 16), ...r };
    fs.writeFileSync(STATUS, JSON.stringify(status, null, 1));
    console.log(`day ${pad(d.n)}: ${status[d.n].mode}, ${secs.toFixed(1)} s, ${(r.bytes / 1e6).toFixed(1)} MB, ${r.frames} frames`);
  } finally {
    await stage.close();
  }
}

if (flag("list")) {
  for (const d of days) console.log(`day ${pad(d.n)}  ${hasApp(d) ? "app-screens" : "explainer  "}  ${d.rerecord ? "RE-RECORD " : "          "}  last: ${status[d.n]?.mode ?? "-"}  ${d.topic}`);
  process.exit(0);
}
const useApp = flag("app");
if (useApp && !(await appUp())) { console.error(`The app is not running on ${WEB} / ${API}. Start it with tools/start-app.sh`); process.exit(1); }
let list;
if (flag("all")) list = useApp ? days.filter(hasApp) : days;
else if (val("day")) list = val("day").split(",").map((n) => days.find((d) => d.n === +n) ?? (() => { throw new Error("no day " + n); })());
else { console.error("usage: node tools/record.mjs --day N [--app] | --all [--app] | --list"); process.exit(1); }
for (const d of list) await recordDay(d, useApp);

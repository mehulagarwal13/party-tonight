// All 30 days in one list: Phase 1 (1-10, idea in public) + Phase 2 (11-30, show the build).
// Edit phase1.mjs, phase2.mjs, day30.mjs (and days-1/2/3.mjs, the source material of Phase 2), then run: node tools/build-content.mjs
import { phase1 } from "./phase1.mjs";
import { phase2 } from "./phase2.mjs";
import { day30 } from "./day30.mjs";

const words = (s) => s.trim().split(/\s+/).length;
/** A beat lasts as long as it takes to say its line (about 2.6 words a second plus a breath), unless d is given. */
const secs = (say) => Math.max(3.5, Math.round((words(say) / 2.6 + 0.9) * 2) / 2);
/** Suggested posting slot by weekday (day 1 = Thursday). */
const TIMES = ["Thu 8:30 PM IST", "Fri 8:00 PM IST", "Sat 12:00 PM IST", "Sun 8:00 PM IST", "Mon 9:00 PM IST", "Tue 8:30 PM IST", "Wed 8:30 PM IST"];

export const days = [...phase1, ...phase2, day30]
  .sort((a, b) => a.n - b.n)
  .map((d) => ({ ...d, phase: d.n <= 10 ? 1 : 2, time: TIMES[(d.n - 1) % 7], beats: d.beats.map((b) => ({ ...b, d: b.d ?? secs(b.say) })), hook: d.beats[0].say }));

#!/usr/bin/env node
// Writes day-NN/script.md, caption.txt and post-notes.md for all 30 days from tools/content/days-*.mjs,
// and the calendar table inside README.md. Never touches video files.   node tools/build-content.mjs
import fs from "node:fs";
import path from "node:path";
import { ROOT } from "./lib/engine.mjs";
import { days } from "./content/days.mjs";
import { playlist } from "./lib/playlist.mjs";

const pad = (n) => String(n).padStart(2, "0");
const mmss = (s) => `0:${String(Math.round(s)).padStart(2, "0")}`;
const SCENES = { big: "Big kinetic headline", num: "Giant number", flow: "Boxes and arrows (diagram)", list: "Animated list", vs: "Two-column compare", poll: "Poll with options", code: "Terminal / code card", cta: "End card" };
const FLOWS = { feed: "feed + filter", feedScroll: "feed scroll", party: "open a party page", checkout: "booking screen", verify: "Verify page", hostDash: "host dashboard", earnings: "host earnings", codes: "host promo codes", partyRoom: "host party room (guests, scanner)", looks: "dark mode + Hindi", bottomBar: "bottom bar tour", offersFeed: "offers in the feed", leaderboard: "leaderboard page", agreements: "My agreements page" };
const flowName = (a) => (a.startsWith("admin:") ? `admin console tabs: ${a.slice(6).replaceAll(",", ", ")}` : FLOWS[a] || a);
const plain = (s) => s.replace(/\*/g, "");
const visual = (b) => (b.app ? `SCREEN RECORDING of the real app (${flowName(b.app)})${b.scene?.k && b.scene.k !== "phone" ? `; explainer fallback: ${SCENES[b.scene.k]}` : ""}` : SCENES[b.scene.k]);
const STATUS = path.join(ROOT, "tools", "status.json");
const rec = fs.existsSync(STATUS) ? JSON.parse(fs.readFileSync(STATUS, "utf8")) : {};
const hasApp = (d) => d.beats.some((b) => b.app);
const status = (d) => {
  const m = rec[d.n]?.mode, base = m === "app" ? "Video has real app screens (sample data) plus animated explainer scenes" : "Video is the animated explainer version";
  if (d.rerecord) return `${base}. NEEDS FINAL APP RE-RECORD: ${typeof d.rerecord === "string" ? d.rerecord : "run with --app when the app is finished."}`;
  if (hasApp(d) && m !== "app") return `${base}; run node tools/record.mjs --day ${d.n} --app to add the real app screens.`;
  return `Final: ${base.toLowerCase().replace("video ", "").replace("is the ", "")}.`;
};
for (const d of days) {
  const dir = path.join(ROOT, `day-${pad(d.n)}`);
  fs.mkdirSync(dir, { recursive: true });
  const list = playlist(d);
  let t = 0;
  const rows = list.map((b, i) => {
    const start = t; t += b.d;
    const say = i === list.length - 1 ? d.cta.say : b.say;
    return `| ${mmss(start)}-${mmss(t)} | ${say} | ${plain(b.cap)} | ${i === list.length - 1 ? "End card" : visual(b)} |`;
  });
  const total = t;
  const script = `# Day ${pad(d.n)}: ${d.topic}

**Format:** ${d.format}
**Length:** about ${Math.round(total)} seconds
**One takeaway:** ${d.takeaway}
**Video file status:** ${status(d)}

## Hook (the first 2 seconds)
> ${d.hook}

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
${rows.join("\n")}

## Full script (read straight through, like talking to a friend)
${[...d.beats.map((b) => b.say), d.cta.say].join("\n\n")}

## Shot list
${d.shots.map((s) => `- ${s}`).join("\n")}
- Video: \`video.mp4\` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **${d.kw}**
- Say: "${d.cta.say}"
- On screen: ${plain(d.cta.on)} (end card also asks: ${plain(d.cta.note || "")})

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.
`;
  fs.writeFileSync(path.join(dir, "script.md"), script);

  const next = d.n < 30 ? `Follow for Day ${d.n + 1}: ${d.next}.` : "Follow for what's next.";
  const caption = `${plain(d.caption.body[0])}\n\n${d.caption.body.slice(1).map(plain).join("\n\n")}\n\n${plain(d.caption.q)}\n\n${next}\n\n${d.caption.tags}\n`;
  fs.writeFileSync(path.join(dir, "caption.txt"), caption);
  const nextHi = d.n < 30 ? `Day ${d.n + 1} ke liye follow karo.` : "Aage kya hoga, jaanne ke liye follow karo.";
  fs.writeFileSync(path.join(dir, "caption-hinglish.txt"), `${d.hinglish.join("\n\n")}\n\n${d.hq}\n\n${nextHi}\n\n${d.caption.tags}\n`);

  const notes = `# Day ${pad(d.n)} post notes

**Video file status:** ${status(d)}

## Instagram Reel and YouTube Short
- **Title (Shorts title, 60 characters or fewer):** ${d.title}
- **Cover text (big, two lines max):** ${d.cover.replace("\n", " / ")}  (a ready \`cover.png\` frame is in this folder; never use a face frame)
- **Audio suggestion type:** ${d.audio}
- **Best time to post (India):** ${d.time}
- **Comment keyword (count these):** ${d.kw}
- **Pinned comment:** ${d.pinned}
- **Captions:** \`caption.txt\` (English) and \`caption-hinglish.txt\` (Hinglish). Pick one per post, or post the other in the first comment.
- **DMs and comments:** use \`comment-reply-bank.md\` and \`dm-templates.md\` at the repo root. Never share personal details.
- **First hour:** reply to every comment within 60 minutes and ask one follow-up question back.
- **YouTube Short:** upload the same video.mp4, paste the title above, put the first caption paragraph plus the hashtags in the description, add #Shorts.

${d.linkedin ? `## LinkedIn variant: ONLY AFTER THE REVEAL
**Do not post this while we are anonymous.** LinkedIn ties posts to a real name and profile. Keep it for the reveal, when it is safe to say who we are.

${d.linkedin}

(After the reveal: post the next morning, Tue to Thu 8:00-10:00 AM IST, with the video added natively, not a link.)` : `## LinkedIn
None for Phase 1: LinkedIn would reveal identity. Post on Instagram Reels and YouTube Shorts only.`}
`;
  fs.writeFileSync(path.join(dir, "post-notes.md"), notes);
}

// The calendar table in the README
const cal = `| Day | Phase | Topic | What is shown | Comment keyword | Video |
|---|---|---|---|---|---|
${days.map((d) => {
  const shown = d.beats.some((b) => b.app) ? "Real app screens + animated explainer" : "Animated explainer";
  return `| ${d.n} | ${d.phase} | ${d.topic} | ${shown} | ${d.kw} | ${d.rerecord ? "explainer, re-record later" : "final"} |`;
}).join("\n")}`;
const readme = path.join(ROOT, "README.md");
if (fs.existsSync(readme)) {
  const s = fs.readFileSync(readme, "utf8");
  const a = s.indexOf("<!-- calendar:start -->"), b = s.indexOf("<!-- calendar:end -->");
  if (a >= 0 && b > a) fs.writeFileSync(readme, s.slice(0, a) + "<!-- calendar:start -->\n" + cal + "\n" + s.slice(b));
}
console.log(`wrote ${days.length} days`);

// The status table in tools/README.md
const tr = path.join(ROOT, "tools", "README.md");
if (fs.existsSync(tr)) {
  const rows = days.map((d) => `| ${d.n} | ${rec[d.n]?.mode ?? "not recorded"} | ${rec[d.n]?.seconds ?? "-"} s | ${d.rerecord ? "**needs final app re-record**" : hasApp(d) ? "final" : "final (explainer)"} |`);
  const t = `| Day | Video made with | Length | Status |\n|---|---|---|---|\n${rows.join("\n")}`;
  const s = fs.readFileSync(tr, "utf8"), a = s.indexOf("<!-- status:start -->"), b = s.indexOf("<!-- status:end -->");
  if (a >= 0 && b > a) fs.writeFileSync(tr, s.slice(0, a) + "<!-- status:start -->\n" + t + "\n" + s.slice(b));
}

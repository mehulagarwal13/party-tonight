# Tools: the video recorder

Records `day-NN/video.mp4` (1080x1920, 9:16, silent, captions burned in, H.264 + a silent audio track) and `day-NN/cover.png`. Free tools only: Node, real Chrome, `playwright-core` (from the Project-Party repo's `e2e/node_modules`) and `ffmpeg-static` (an npm package that ships ffmpeg, installed in this folder, no signup).

How it works: it opens `assets/stage.html` in Chrome, plays each day's beats (kinetic text, boxes and arrows, big numbers, lists, polls, terminal cards; brand tokens and Fraunces/Inter fonts copied from the web app), grabs frames with Chrome's own screencast and encodes them with ffmpeg. Playwright's built-in video recorder is not used, so Playwright's ffmpeg is not needed. For app beats it shows the real app (390x844 mobile viewport, scaled up inside a phone frame) and drives it with scripted taps and scrolls.

## Commands (run from the Project-Party-Content folder)

```bash
npm --prefix tools install                 # once (installs ffmpeg-static)
node tools/record.mjs --list               # every day: explainer or app screens, re-record flag, last recording
node tools/record.mjs --day 8              # explainer version of day 8 (no app needed)
node tools/record.mjs --day 3,4,8 --app    # real app screens where the day has them (app must be running)
node tools/record.mjs --all                # every day, explainer version (about 20 minutes; run several days at once to go faster)
node tools/record.mjs --all --app          # every day that has app screens, recorded from the real app
node tools/build-content.mjs               # rewrite script.md, caption.txt, post-notes.md and the README calendar from tools/content/
```

Do not run two `record.mjs` processes that write `status.json` at the same time unless you accept that it may be out of date; the videos themselves are always right.

## Running the real app for screen recordings

```bash
tools/start-app.sh      # API on 8206, web on 5206, throwaway database in tools/.run/ (never the repo's dev.db), 30 sample parties,
                        # plus a verified demo guest guest@seed.example. Seeded hosts host1..8@seed.example, admin@example.com, all password123.
tools/stop-app.sh       # stops both
```

Needs the repo in a folder named `Project-Party` next to this content folder (override with `PP_REPO=...`) with its API venv (`api/.venv`) and `web/node_modules` installed. Chrome path: `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` (override with `CHROME_PATH=...`). The seed needs the app code to be importable, so if another change is half-written in the repo the start can fail: fix or wait and re-run.

## Where things live

| Path | What |
|---|---|
| `content/phase1.mjs` | Days 1-10 (anonymous, faceless explainers, no app screens): spoken lines, captions, Hinglish captions, scenes, comment keyword |
| `content/phase2.mjs`, `day30.mjs` | Days 11-30: the strongest old days renumbered (old number -> new number is the `plan` table in `phase2.mjs`) with a viewer-problem opener, new CTA, keyword and Hinglish caption; Day 30 is the wrap-up |
| `content/days-1.mjs`, `days-2.mjs`, `days-3.mjs` | the source material of Phase 2 in the OLD 30-day numbering (converted to "we" and "the app" automatically; unused old days: 1, 2, 5, 8, 12, 16, 20, 22, 23, 29, 30) |
| `content/days.mjs` | joins Phase 1 + Phase 2 + Day 30 and sets timings and posting slots |
| `anonymise-db.py` | scrubs real place names (the seed uses Delhi areas) from the throwaway database so screens show "Neighbourhood, Metro" |
| `lib/app-flows.mjs` | scripted tours of the real app (feed, party, booking, verify, host pages, admin tabs, leaderboard...). If a screen changes, fix the locator here |
| `assets/stage.html` | the look: brand colours, scenes, caption pill, phone frame |
| `lib/engine.mjs`, `lib/playlist.mjs`, `record.mjs` | recorder |
| `status.json` | what was recorded last (mode, seconds, size) |
| `seed-demo.mjs`, `start-app.sh`, `stop-app.sh` | app for screen recordings |

To change a day: edit its entry in `content/phase1.mjs` / `phase2.mjs` / `day30.mjs`, run `node tools/build-content.mjs` (text files) and `node tools/record.mjs --day N` (video). A beat with `app: "flowName"` is a real-app screen in `--app` mode and its `scene` is the explainer used otherwise.

## Which days have what (restructured 2026-12-06: two phases, final app HEAD 185cd53)

Every day has a finished video. **Days 1-10 are new animated explainers** (faceless, no app screens). **Days 11-30 are the strongest old days re-rendered** with a new burned-in "Day N": Days 11, 12, 13, 15, 16, 17, 18, 19, 20, 21, 23, 24, 25, 26 have real-app screens recorded with `--app` from the final app on a throwaway database; Days 14, 22, 27, 28, 29, 30 are explainers. The HUD wordmark on every video reads "Party in Public" (not the app's name); the app screens show the app's own wordmark, which is a working title (said once, Day 11).

**Anonymity checks on the app screens.** Demo data is made up: guests and hosts have invented names and `@seed.example` emails (never shown on the recorded screens), the seeded Delhi neighbourhoods are replaced by "Neighbourhood, Metro" by `anonymise-db.py`, and the profile city is "Sample City". If the app shows an email or a city in a new screen, fix the seed and re-record.

- **Days 13 and 21 change data** (they really book and sign a party as the demo guest). Restart the app first (`tools/start-app.sh`, a fresh database) before re-recording each of them, or they will find the party already held.
- **Consent is on** in the recording app (as in production): Day 13 and Day 21 sign the e-sign sheet (scroll to the end, tick the boxes, first option, type the name, "I agree and sign"), see `ctx.sign()` in `lib/app-flows.mjs`.
- **Points (Days 20, 25, 26 hubs):** `tools/seed-points.py` gives the throwaway database six finished parties and check-ins, then runs the real points award job. The people are sample accounts.
- **Admin Finance tab not shown:** the seeded data makes "In escrow" negative (payouts approved without matching payments), which would confuse viewers, so Days 15 and 23 show the Payouts, Fees, Listings and Health tabs and use the explainer scene for the ledger.
- **Sample offer and promo codes:** `seed-demo.mjs` creates one "Sample offer: 20% off tonight" and two host codes so those screens are not empty.
- Sign-in roles in `lib/app-flows.mjs`: `guest` (verified demo guest), `newbie` (unverified, for the Verify page), `host` (host1), `admin`.
- Old-to-new day map: 3->11, 4->12, 6->13, 7->14, 9->15, 10->16, 11->17, 13->18, 14->19, 15->20, 17->21, 18->22, 21->23, 19->24, 24->25, 25->26, 26->27, 27->28, 28->29, new 30.

<!-- status:start -->
| Day | Video made with | Length | Status |
|---|---|---|---|
| 1 | explainer | 29 s | final (explainer) |
| 2 | explainer | 28 s | final (explainer) |
| 3 | explainer | 30.5 s | final (explainer) |
| 4 | explainer | 29 s | final (explainer) |
| 5 | explainer | 28.5 s | final (explainer) |
| 6 | explainer | 31.5 s | final (explainer) |
| 7 | explainer | 30.5 s | final (explainer) |
| 8 | explainer | 30 s | final (explainer) |
| 9 | explainer | 28.5 s | final (explainer) |
| 10 | explainer | 29 s | final (explainer) |
| 11 | app | 38 s | final |
| 12 | app | 33.5 s | final |
| 13 | app | 42 s | final |
| 14 | explainer | 41.5 s | final (explainer) |
| 15 | app | 38.5 s | final |
| 16 | app | 36.5 s | final |
| 17 | app | 38.5 s | final |
| 18 | app | 41 s | final |
| 19 | app | 38 s | final |
| 20 | app | 41.5 s | final |
| 21 | app | 42 s | final |
| 22 | explainer | 42 s | final (explainer) |
| 23 | app | 41 s | final |
| 24 | app | 41.5 s | final |
| 25 | app | 40 s | final |
| 26 | app | 40.5 s | final |
| 27 | explainer | 41.5 s | final (explainer) |
| 28 | explainer | 37.5 s | final (explainer) |
| 29 | explainer | 37.5 s | final (explainer) |
| 30 | explainer | 42 s | final (explainer) |
<!-- status:end -->

## Known limits

- Captions are the on-screen text of each beat, not a word-for-word subtitle of what you will say. Say the script lines; the captions summarise them.
- Screencast frame rate is variable (about 15-20 fps when animating, upconverted to 30 fps). Looks smooth for text animation; fast scrolling in app recordings can look a little steppy.
- The app recording uses sample data. Parties are generated and the demo guest "Riya Demo" is not a real person.
- Videos have a silent audio track (some uploaders want one). Record your voiceover in the app you post from.
- `ffmpeg-static` is the Apple-silicon macOS build. On another machine run `npm --prefix tools install` again.

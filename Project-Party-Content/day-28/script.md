# Day 28: Stuck on a loading screen? Making the feed fast

**Format:** Explainer (faceless)
**Length:** about 38 seconds
**One takeaway:** On generated test data the typical feed request went from 59 ms to 10 ms: measure first, then fix the real slow part.
**Video file status:** Final: animated explainer version.

## Hook (the first 2 seconds)
> Day twenty-eight. Ever stared at a loading screen while the party fills up? We measured our feed.

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
| 0:00-0:08 | Day twenty-eight. Ever stared at a loading screen while the party fills up? We measured our feed. | Day 28: stuck on a loading screen? | Big kinetic headline |
| 0:08-0:14 | we made twenty thousand fake parties on a real database, and timed the feed. | 20,000 generated parties, real Postgres | Giant number |
| 0:14-0:22 | The typical request took fifty-nine milliseconds. The feed was adding up every ticket on the site, every time. | Before: 59 ms (median) | Giant number |
| 0:22-0:27 | we stopped doing that on every request. Now it's ten milliseconds. | After: 10 ms (median) | Giant number |
| 0:27-0:34 | Lesson: measure first, then fix the real slow part. Not the part you guessed. | Measure first. Fix the real slow part. | Big kinetic headline |
| 0:34-0:38 | What's the slowest app you use every day? Comment SLOW, then name it. | Comment SLOW + the app | End card |

## Full script (read straight through, like talking to a friend)
Day twenty-eight. Ever stared at a loading screen while the party fills up? We measured our feed.

we made twenty thousand fake parties on a real database, and timed the feed.

The typical request took fifty-nine milliseconds. The feed was adding up every ticket on the site, every time.

we stopped doing that on every request. Now it's ten milliseconds.

Lesson: measure first, then fix the real slow part. Not the part you guessed.

What's the slowest app you use every day? Comment SLOW, then name it.

## Shot list
- FACELESS: your face and name never appear. Use video.mp4 as is (captions are burned in).
- Record the voiceover on a device not tied to your real accounts; no names, no city, nothing identifiable in the background.
- The numbers are from the project's own commit message and runbook: median 59 ms to 10 ms with 20,000 generated parties on Postgres. They are NOT user numbers. Say 'generated test data'.
- Optional real screen: run the load-test script in api/app/scripts/loadtest.py.
- Video: `video.mp4` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **SLOW**
- Say: "What's the slowest app you use every day? Comment SLOW, then name it."
- On screen: Comment SLOW + the app (end card also asks: We're collecting villains.)

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.

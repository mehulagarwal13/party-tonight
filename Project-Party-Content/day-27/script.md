# Day 27: Crashed right when you paid? How we test

**Format:** Explainer (faceless)
**Length:** about 42 seconds
**One takeaway:** A script drives real Chrome through sign-up, face check, booking and payment, backed by hundreds of backend tests. Tests catch what we already fixed; they don't prove perfection.
**Video file status:** Final: animated explainer version.

## Hook (the first 2 seconds)
> Day twenty-seven. Ever had an app crash right when you paid? Here's how we try to stop that, with a real browser.

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
| 0:00-0:10 | Day twenty-seven. Ever had an app crash right when you paid? Here's how we try to stop that, with a real browser. | Day 27: crash right when you paid? | Big kinetic headline |
| 0:10-0:19 | A script opens real Chrome and does what a person would. Sign up, face check, book, pay, get the QR ticket. | Real Chrome. Real clicks. Real flow. | Terminal / code card |
| 0:19-0:26 | Behind that, over six hundred and fifty backend tests. Every money rule, every limit, every permission. | 650+ backend tests: money, limits, permissions | Giant number |
| 0:26-0:31 | Money tests matter most. A bug here is someone losing real rupees. | Money bugs lose real rupees | Animated list |
| 0:31-0:38 | Tests don't prove it's perfect. They prove we haven't broken what we already fixed. | Tests catch what we've already fixed | Big kinetic headline |
| 0:38-0:42 | Do you test your own work, or just hope? Comment TEST or HOPE. | Comment: TEST or HOPE | End card |

## Full script (read straight through, like talking to a friend)
Day twenty-seven. Ever had an app crash right when you paid? Here's how we try to stop that, with a real browser.

A script opens real Chrome and does what a person would. Sign up, face check, book, pay, get the QR ticket.

Behind that, over six hundred and fifty backend tests. Every money rule, every limit, every permission.

Money tests matter most. A bug here is someone losing real rupees.

Tests don't prove it's perfect. They prove we haven't broken what we already fixed.

Do you test your own work, or just hope? Comment TEST or HOPE.

## Shot list
- FACELESS: your face and name never appear. Use video.mp4 as is (captions are burned in).
- Record the voiceover on a device not tied to your real accounts; no names, no city, nothing identifiable in the background.
- Optional real screen: run `cd e2e && npm run guest` against the running app and record the browser window.
- The test list is the real folder: e2e/guest-journey.mjs, platform-checks.mjs, listing-checks.mjs, filters-checks.mjs, a11y-checks.mjs. The count is test functions under api/tests.
- Video: `video.mp4` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **TEST / HOPE**
- Say: "Do you test your own work, or just hope? Comment TEST or HOPE."
- On screen: Comment: TEST or HOPE (end card also asks: No judgement.)

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.

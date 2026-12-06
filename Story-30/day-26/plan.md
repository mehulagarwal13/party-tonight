# Day 26 (PROMOTE): How it works in 30 seconds

**Goal:** a clean, shareable 30-second explainer of the whole flow, using real (sample-data) screens. **ONE ask:** comment **HOW** + any question; we answer the best ones next. (Callback: Day 6, the first tiny look; Days 9-14, the trust features.)
Paths relative to ``. Length exactly 30 s. Voice: the Host, brisk and clear.

## Hook (0.0-3.0 s)
Timer challenge. Words: "How it works. Thirty seconds. Timer's on." First image: Midnight, a big Amber "30" starts counting down at top centre (y 260-340) and stays on screen until 0 at the end.

## Voiceover (72 words)
[B1 0:00] How it works. Thirty seconds. Timer's on.
[B2 0:03] One: find a party by vibe, price, day or area.
[B3 0:08] Two: open it. See the host, the rules and the refund policy before you pay.
[B4 0:14] Three: everyone's face-verified, and the address stays hidden until you book.
[B5 0:18] Four: book, get your QR ticket, show up. Can't go? The refund rules are already on the page.
[B6 0:24] That's it. {{APP_NAME}} is coming {{LAUNCH_DATE}}. Questions? Comment HOW.

## Scenes
| # | time | footage source | on-screen text | sound/SFX |
|---|---|---|---|---|
| 1 | 0.0-3.0 | TEXT card: Amber 30 countdown starts | 30 SECONDS. GO. | tick-tock begins |
| 2 | 3.0-8.0 | APP `Project-Party-Content/day-11/video.mp4`, trim 7.0-12.0 (home, offers strip, Chill filter), PHONE crop | 1. Find a party. | tap, whoosh |
| 3 | 8.0-14.0 | APP `Project-Party-Content/day-11/video.mp4`, trim 22.9-28.5 (party page: host, rules, refund policy), PHONE crop | 2. Rules and refunds, upfront. | tap |
| 4 | 14.0-18.0 | APP `Project-Party-Content/day-11/video.mp4`, trim 28.6-31.3 (host, offer, swipe to join) + 1.3 s hold, PHONE crop, TEXT cards overlay | 3. Face-verified. Address after booking. | confirm chime |
| 5 | 18.0-24.0 | TEXT cards on Midnight | 4. Book. QR ticket. Show up. | ticket-punch sound |
| 6 | 24.0-30.0 | END card, timer hits 0 | Questions? Comment HOW. | 2-note question motif |

## End card and CTA
Midnight, timer at 0, Amber chip "HOW", lockup y 900-1020. CTA: "Questions? Comment HOW."

## Edit notes
- PHONE crop `crop=600:1260:240:150`, scale 1.1, centred on Midnight inside y 220-1600; it removes the old "Party in Public / DAY 11 / 30" header and caption bar. Source is 38 s; the app part is 6.6-31.4.
- Add "Sample data. Test build." in Ghost under the phone in scenes 2-4. The old screens say "Project Party" (the working title); either leave it, or blur the app title bar and let the voice say {{APP_NAME}}.
- Skip day-11 14.6-22.8 (landing page and list scroll) to keep the pace.
- Timer overlay is built in the editor. Logo bug top-right (x 940, y 240) from scene 2; keep the timer centred so they do not collide.
- Do NOT show: the old end card ("Follow for Day 12"), the dark "Address hidden" card (clashes), any price as a promise.

## Truth check
- Filter by vibe/price/day/area; host, rules and refund policy before paying; address hidden until booking confirmed: `Project-Party-Content/day-11/script.md`.
- Face-verified guests (Story Day 9) and QR ticket after booking: `Project-Party-Content/day-27/script.md` (the browser flow ends with the QR ticket).
- "Coming {{LAUNCH_DATE}}": owner must confirm. Screens are sample data in a test build.

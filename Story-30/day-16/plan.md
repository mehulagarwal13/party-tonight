# Day 16 (BUILD): Offers at checkout, no code hunting

**Goal:** show that offers appear and apply by themselves. **ONE ask:** comment **OFFER** + the deal that would make you tap Book. (Callback: Day 10 "no surprise fees", Day 15 points.)
Paths below are relative to ``. Length about 33 s. Voice: the Host (warm, a little dry), "we", never "I".

## Hook (0.0-2.5 s)
Words: "Invalid code. Again." (flat, tired). First image: Midnight screen, a Bone promo box, cursor typing SAVE20, red shake, "invalid". Built as a TEXT card in the editor, no app footage yet.

## Voiceover (84 words)
[B1 0:00] Invalid code. Again.
[B2 0:02] Confession: we hate hunting for promo codes. So {{APP_NAME}} skips the hunt.
[B3 0:07] Offers show up in a strip, with a countdown. At checkout, whichever saves you more wins.
[B4 0:13] Every offer has a budget, a time window, and a limit per guest. So it can't run away.
[B5 0:19] The platform pays for it, so the host still gets the full ticket price.
[B6 0:24] Honest status: built, tested in our setup, not live.
[B7 0:27] What deal would make you tap Book? Comment OFFER, then tell us.

## Scenes
| # | time | footage source | on-screen text | sound/SFX |
|---|---|---|---|---|
| 1 | 0.0-2.5 | TEXT card (promo box typing, red shake) | INVALID CODE. AGAIN. | keyboard ticks, soft error buzz |
| 2 | 2.5-13.0 | APP `Project-Party-Content/day-18/video.mp4`, trim 7.8-16.7 (feed with offer strip, offer page, party card), PHONE crop, hold last frame 1.6 s | No code. It shows up. | warm pad enters, light swipe whoosh |
| 3 | 13.0-19.0 | APP card `Project-Party-Content/day-18/video.mp4`, trim 18.0-24.0 (budget cap, time window, limit per guest), CARD crop | Budget. Time window. Guest limit. | three soft ticks on each item |
| 4 | 19.0-24.0 | TEXT card on Midnight | The platform pays. Host keeps full price. | low bass note |
| 5 | 24.0-27.5 | APP card `Project-Party-Content/day-18/video.mp4`, trim 30.4-33.9 (dark "Built. Not live."), CARD crop | Built. Not live. | pad dips |
| 6 | 27.5-33.5 | END card | Comment OFFER + your deal | 2-note question motif at lockup |

## End card and CTA
Midnight, keyword chip "OFFER" in Amber above the lockup, STRANGER PARTY lockup centred y 900-1020, tagline in Ghost. CTA line: "What deal makes you tap Book? Comment OFFER."

## Edit notes
- PHONE crop: `crop=600:1260:240:150`, scale 1.1, centred on Midnight inside y 220-1600. CARD crop: `crop=1080:1240:0:165`. Both remove the old burned-in "Party in Public / DAY 18 / 30" header and caption bar. Never leave that header visible.
- Logo bug top-right (x 940, y 240) from scene 2 on. Text inside x 90-990, y 220-1600.
- Do NOT show: the old compare card (24-30 s, its X mark reads wrong), the old end card ("Follow for Day 19"), any brand name.
- Offers are sample data ("demo data"). Say "sample" if a frame lingers.

## Truth check
- Offers strip, countdown, applied at checkout, budget / time window / per-guest limit, never stacks with a promo code (bigger saving wins): built, see `Project-Party-Content/day-18/script.md`.
- Platform funds the offer and the host still gets the full ticket price: stated in `Project-Party-Content/day-18/post-notes.md` (LinkedIn variant).
- "Built, tested in our setup, not live": offers are created from the admin console in a test setup; nobody real uses it.
- No discount percentages are promised; the "deal" is a question, not an offer.

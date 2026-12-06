# Day 20 (TEST): What is done, what is not (honest update)

**Goal:** grade ourselves in public: done, not done, still not launched. **ONE ask:** comment **STATUS** + the red cross that worries you most. (Callback: Day 7, "tell us honestly".)
Paths relative to ``. Length about 33 s. Voice: the Host, "we".
**Before posting:** re-read the lists against reality and edit the cards if anything has changed since the source video.

## Hook (0.0-3.0 s)
Self-grading. Words: "Report card time. We grade ourselves, in public." First image: a Bone report-card sheet on Midnight, a red pen hovers over a blank "grade" box.

## Voiceover (84 words)
[B1 0:00] Report card time. We grade ourselves, in public.
[B2 0:03] Done, in our test setup: a deploy script, a backup we've actually restored, a background worker, a health screen, and tests on every change.
[B3 0:10] Not done: a lawyer's review, real payment keys, and a real server with a proper domain.
[B4 0:16] Also not done: real email sending, and a small pilot with real hosts.
[B5 0:22] So we're still building. We'll say "launched" only when it's true.
[B6 0:27] Which red cross worries you most? Comment STATUS.

## Scenes
| # | time | footage source | on-screen text | sound/SFX |
|---|---|---|---|---|
| 1 | 0.0-3.0 | TEXT card: report card, red pen | REPORT CARD. WE GRADE OURSELVES. | pen click |
| 2 | 3.0-10.0 | APP card `Project-Party-Content/day-29/video.mp4`, trim 7.6-13.4 ("Done (in our test setup)" list), CARD crop, hold last frame 1 s | Done, in our test setup. | green tick chimes |
| 3 | 10.0-16.0 | APP card `Project-Party-Content/day-29/video.mp4`, trim 14.2-20.8 (dark "Not done" list), CARD crop | Not done: lawyer, real keys, server. | low red thud per item |
| 4 | 16.0-22.0 | APP card `Project-Party-Content/day-29/video.mp4`, trim 21.5-27.5 ("Also not done": real email, pilot), CARD crop | Also not done: email, pilot. | thud |
| 5 | 22.0-27.0 | APP card `Project-Party-Content/day-29/video.mp4`, trim 28.8-33.4 ("Not launched. Yet."), CARD crop | Not launched. Yet. | pad swell |
| 6 | 27.0-33.0 | END card | Comment STATUS | 2-note question motif |

## End card and CTA
Midnight, Amber chip "STATUS", lockup y 900-1020. CTA: "Which red cross worries you? Comment STATUS."

## Edit notes
- CARD crop `crop=1080:1240:0:165` removes the old "Party in Public / DAY 29 / 30" header and the old caption bar (the old caption reads "Building. Launched only when it's true", already in our voice).
- Add a 6-frame cross dissolve between scenes 2 and 3 (beige to dark). Source clip is 37.5 s, all trims inside.
- Scene 5's source card text slides in from 28.0, so start at 28.8.
- Logo bug top-right from scene 2. Text inside x 90-990, y 220-1600.
- Do NOT show: "Follow for Day 30", old end card.

## Truth check
- Done / not done lists: `Project-Party-Content/day-29/script.md` (done: deploy script, tested backup restore, worker and health screen, tests and CI; not done: lawyer review, real Razorpay keys, real server and domain, real email, small pilot with real hosts).
- Update any item that has since changed before posting. Nothing is "launched"; we say so.
- "Done" always means in our test setup, never live.

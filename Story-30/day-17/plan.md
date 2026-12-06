# Day 17 (BUILD): Signing the rules before the party

**Goal:** show the sign-before-you-book agreement, and be honest that a lawyer must still review the wording. **ONE ask:** comment **RULES** + the one house rule every party should have. (Callback: Day 4, trust comes first.)
Paths relative to ``. Length about 33 s. Voice: the Host, "we".

## Hook (0.0-5.0 s)
Challenge. First image: a dense wall of tiny Bone text on Midnight (copy the consent wording style, blur the letters slightly), a big Amber timer 5-4-3-2-1 over it. Words: "Read this. Five seconds. Go." Then silence with ticks, then "Nobody does."

## Voiceover (86 words)
[B1 0:00] Read this. Five seconds. Go. (2 s of ticking)
[B2 0:05] Nobody does. That's the problem.
[B3 0:08] On {{APP_NAME}}, you sign the rules before every party. You scroll to the end, tick every box, and type your full name.
[B4 0:16] The time and device come from our server, not your phone. And what you signed can't be quietly edited later.
[B5 0:22] Honest part: the wording still needs a lawyer. We'll say it out loud.
[B6 0:27] Which one house rule should every party have? Comment RULES.

## Scenes
| # | time | footage source | on-screen text | sound/SFX |
|---|---|---|---|---|
| 1 | 0.0-7.5 | TEXT card: tiny-text wall + 5-second timer, then "Nobody does." | READ THIS. 5 SECONDS. / Nobody does. | clock ticks, buzzer at zero |
| 2 | 7.5-10.5 | APP `Project-Party-Content/day-21/video.mp4`, trim 9.2-12.2 (checkout, consent sheet opens), PHONE crop | Before every party, you sign. | pad in, tap |
| 3 | 10.5-16.5 | APP `Project-Party-Content/day-21/video.mp4`, trim 12.8-19.2 (scroll, ticks, typed name), PHONE crop | Scroll. Tick. Type your name. | soft tick per box |
| 4 | 16.5-22.0 | APP `Project-Party-Content/day-21/video.mp4`, trim 30.0-35.5 (My agreements), PHONE crop | Server clock. No quiet edits. | stamp thud |
| 5 | 22.0-26.5 | APP card `Project-Party-Content/day-22/video.mp4`, trim 8.0-13.0 (lawyer list: ticket money, consent wording), CARD crop | A lawyer must still check this. | low note |
| 6 | 26.5-33.0 | END card | Comment RULES + your rule | 2-note question motif |

## End card and CTA
Midnight, Amber keyword chip "RULES", lockup y 900-1020, tagline in Ghost. CTA: "Your one house rule? Comment RULES."

## Edit notes
- PHONE crop `crop=600:1260:240:150`, scale 1.1, centred on Midnight in y 220-1600. CARD crop `crop=1080:1240:0:165`. Both remove the old burned-in "Party in Public / DAY 21 / 30" header and caption bar.
- Scene 3: the consent sheet is dense text. Hold each state 1.5-2 s at most; speed up scroll 1.3x if needed. Sample name "Riya Demo" is made up and may stay.
- Scene 2: the old clip is blank 8.0-8.8, so start at 9.2.
- Do NOT show: the old end card, the old "Proof we keep" cards (their header clashes), any real signature.
- Logo bug top-right from scene 2. Text inside x 90-990, y 220-1600.

## Truth check
- Scroll to end, tick boxes, typed full name; time, address and browser taken from the server; append-only records: built, see `Project-Party-Content/day-21/script.md` (consent.py facts).
- "Wording still needs a lawyer": `Project-Party-Content/day-22/script.md`, lawyer list item 2 (consent and terms). We do not claim legal protection.
- All screens are sample data in a test setup; no real signatures exist.

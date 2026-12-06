# Day 6 of 30 | BUILD | "We're building it. A first, tiny look."

**Format:** tiny reveal, a countdown that shows only 3 seconds of the real app. **Feeling:** teasing, "peek through the door". **Length:** about 27 s.

## Goal and the ONE ask
Move from idea to proof: show the real app, but only a slight look. Ask: **which screen do you want to see next?** Keyword: **LOOK** (then the screen: booking, host, safety...).

## Hook (0-3 s)
- Words: **"Three seconds. That's all you get today."**
- First image: ANIM Stranger d21 scene 1, a night city in thin Ultraviolet wireframe on Midnight, one amber pin pulsing in a window. Card: **"3 seconds."** with a 3-2-1 amber ring counting down.

## Voiceover script (Host; about 26 s, 70 words)
[0:00] Three seconds. That's all you get today.
[0:03] For five days we only talked. Now we're building the app.
[0:07] Here's a tiny peek. Sample parties, no real people. It's early, and it's rough.
[0:13] It isn't launched, so there's nothing to download yet.
[0:17] Each pin on a map will be a small party. Quiet pins, until one lights up.
[0:22] Want a longer look? Comment LOOK, and tell us which screen to show next.

## Scene list
| # | time | footage source | on-screen text | sound/SFX |
|---|---|---|---|---|
| 1 | 0-3 | ANIM Stranger d21 scene 1: `Stranger-Party-Content/day-21/teaser.mp4` trim 0-2.5, hold 0.5 | 3 seconds. | pin pulse ping x2, countdown ticks |
| 2 | 3-7 | ANIM d21 scene 2 (pins ignite), same file trim 2.5-6.5 | We're building it now. | rising pulse |
| 3 | 7-11 | APP: `Project-Party-Content/day-11/video.mp4` trim 7.0-10.5 at 90% speed (about 3.9 s), special "slight look" crop below | A tiny first look. + small tag "Sample data. Early build." | one soft whoosh, music ducks |
| 4 | 11-15 | ANIM d21 scene 3 (arcs hesitate, dissolve), same file trim 7.5-11.5 | Sample parties. No real people. | dust shimmer |
| 5 | 15-20 | ANIM d21 scene 4 (dive to the "you" pin), same file trim 12.5-16, stretch to 5 s | Each pin: a small party. | speed-ramp whoosh, converging rings |
| 6 | 20-27 | ANIM d21 scene 6 (map folds into a black card), same file trim 20-26, then lockup | Comment LOOK + a screen | question motif on lockup |

**Slight-look crop for scene 3 (the only app footage in this video):**
1. From the 1080x1920 source, crop the inside of the phone's home feed, away from the burned header, the app's title bar and the caption pill: `crop=520:760:280:420`. Verify on a still first; the phone sits at about x 235-835, y 160-1410.
2. Scale to 780x1140 and centre on a Midnight background (scaled, blurred copy of the same frame behind it: `boxblur=40:5`, brightness -40%).
3. Blur the bottom 35% of the crop (`gblur=sigma=14`) so only the top card, search bar and filter chips are readable. Feather the edges with a 40 px vignette mask.
4. Check no readable "Project Party" title, no "DAY 11 / 30" header, no price list.

## End card and CTA line
Lockup `{{APP_NAME}}` + tagline. Text: **"Comment LOOK + a screen."** Spoken: "Comment LOOK, and tell us which screen to show next."

## Edit notes
- Never show the full tour (that is Day 26). Max 3.5 s of app, always blurred at the edges.
- Burn "Sample data. Early build." (Ghost, 40 px) for the whole of scene 3. Do not say "launch", "download" or a date.
- Corner "?" bug from second 3. Safe area x 90-990, y 220-1600. Pins are dots, no map labels.
- Pin: "A tiny look, sample data only. Comment LOOK + the screen you want next."

## Truth check
- "Now we're building the app": true; the app runs, see Project-Party-Content day-11 (real recording, sample data).
- "Sample parties, no real people": day-11 says so explicitly.
- "Pins on a map": the map is the creative idea (Stranger d21), not an app screen; say "will be", not "is".
- "Not launched": true; no downloads exist.
- "For five days we only talked": true of this series (days 1-5 were the idea phase).

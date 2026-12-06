# Day 9 of 30 | BUILD | "Everyone is face-verified"

**Format:** scenario question, then the real Verify screen. **Feeling:** unease, then relief. **Length:** about 32 s.

## Goal and the ONE ask
Show our first big trust feature. Ask: **would a quick face check make you trust a party more?** Keyword: **FACE** (then yes, no, or what worries you).

## Hook (0-3 s)
- Words: **"A guest list with no faces. Would you go?"**
- First image: ANIM Stranger d02 scene 1, one blurred silhouette behind ribbed frosted glass raises a hand and waves, amber and magenta light behind. Card: **"A guest list with no faces?"**

## Voiceover script (Host; about 31 s, 82 words)
[0:00] A guest list with no faces. Would you go?
[0:04] Who's actually coming to a party? It could be anyone. So here's what we're building.
[0:09] Before anyone joins, they pass a live face check. Not an ID card. A few quick photos and a turn of your head.
[0:16] First your email, then the face check, then your phone number.
[0:21] If the match is doubtful, a real person looks. Photos are deleted right after.
[0:26] It's built and we're testing it. It isn't launched.
[0:29] Would a quick face check make you trust a party more? Comment FACE.

## Scene list
| # | time | footage source | on-screen text | sound/SFX |
|---|---|---|---|---|
| 1 | 0-3 | ANIM Stranger d02 scene 1: `Stranger-Party-Content/day-02/teaser.mp4` trim 0-3 | A guest list with no faces? | frosted-glass thump, muffled party |
| 2 | 3-8 | ANIM d02 scene 2 (silhouettes dance and laugh), same file trim 3-8 | Who's actually coming? | muffled bass, a held note |
| 3 | 8-12 | APP-style card, old d12: `Project-Party-Content/day-12/video.mp4` trim 12-16 (diagram: 3 live photos, Compared, Verified), CARD-CROP | none extra | tick per step |
| 4 | 12-19 | APP, old d12 same file trim 16-23 (real Verify page, sample data), PHONE-CROP with the in-app title blurred | Email. Face check. Phone number. | gentle UI taps (sound design only) |
| 5 | 19-23 | old d12 same file trim 25-29 (card "Doubtful match? A person reviews it. Photos deleted after."), CARD-CROP | none extra | soft low tone |
| 6 | 23-27 | ANIM d02 scene 3 (palm presses glass, frost clears), same file trim 8-12.5, stretch to 4 s | A face, not an ID card. | warm swell, glass clears |
| 7 | 27-32 | ANIM d02 scene 6 (palm print fades), trim 17-20, hold to 5 s, then lockup | Face check: yes or no? Comment FACE | question motif |

**CARD-CROP:** `crop=1020:900:30:400` (removes the old "DAY 12 / 30" header and caption pill), centred on Midnight as a rounded card.
**PHONE-CROP:** `crop=620:1280:225:140` (phone only; verify on a still first), centred on Midnight with a blurred copy behind. Blur the app's title bar (the top 70 px of the crop): screens still carry the code name Project Party, which is not the name announced on Day 8.

## End card and CTA line
Lockup `{{APP_NAME}}` + tagline. Text: **"Comment FACE."** Spoken: "Would a quick face check make you trust a party more? Comment FACE."

## Edit notes
- Show only sample data. The glass silhouettes are imagined, label "Imagined scene" (Ghost, y 1540) on scenes 1, 2, 6, 7.
- Never show a real face, a selfie, or a camera preview with a person. Do not say "100% safe" or "no fakes".
- Corner "?" bug from second 3. Safe area x 90-990, y 220-1600.
- Pin: "Quick face check before you join a party: FACE (worth it) or NOPE?"

## Truth check
- Live face check (3 photos, head turn), email, then phone: built, Project-Party-Content day-12 (real Verify page recording).
- A person reviews doubtful matches; photos deleted after: stated in day-12 script. A lawyer must review the face-data side before launch (comment-reply-bank), so keep "we're testing it, not launched".
- "Not an ID card": per day-12. No claim of accuracy or numbers.

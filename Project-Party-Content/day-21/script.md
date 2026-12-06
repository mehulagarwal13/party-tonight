# Day 21: What if nobody agreed to the rules? Signing before a party

**Format:** Screen recording + explainer (faceless)
**Length:** about 42 seconds
**One takeaway:** Guests sign an agreement online before every party: read to the end, tick, type your name. Records can't be quietly edited. Still being built.
**Video file status:** Final: has real app screens (sample data) plus animated explainer scenes.

## Hook (the first 2 seconds)
> Day twenty-one. What if a party goes wrong and nobody agreed to any rules?

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
| 0:00-0:07 | Day twenty-one. What if a party goes wrong and nobody agreed to any rules? | Day 21: what if nobody agreed to the rules? | Big kinetic headline |
| 0:07-0:19 | You read the document to the end, tick the boxes, type your full name, and sign. That's the signature. | Read, tick the boxes, type your name, sign | SCREEN RECORDING of the real app (consent); explainer fallback: Boxes and arrows (diagram) |
| 0:19-0:27 | The time, address and browser come from the server, never from the phone. So they can't be faked. | Time and device come from the server | Animated list |
| 0:27-0:33 | Records are append-only. Nobody can quietly edit what you signed. | Append-only: no quiet edits | SCREEN RECORDING of the real app (My agreements page); explainer fallback: Big kinetic headline |
| 0:33-0:38 | Why? Parties have risks. A clear agreement means everyone knew the rules. | Everyone knows the rules, in writing | Big kinetic headline |
| 0:38-0:42 | Do you read consent forms, or just tick? Comment READ or TICK. | Comment: READ or TICK | End card |

## Full script (read straight through, like talking to a friend)
Day twenty-one. What if a party goes wrong and nobody agreed to any rules?

You read the document to the end, tick the boxes, type your full name, and sign. That's the signature.

The time, address and browser come from the server, never from the phone. So they can't be faked.

Records are append-only. Nobody can quietly edit what you signed.

Why? Parties have risks. A clear agreement means everyone knew the rules.

Do you read consent forms, or just tick? Comment READ or TICK.

## Shot list
- FACELESS: your face and name never appear. Use video.mp4 as is (captions are burned in).
- Record the voiceover on a device not tied to your real accounts; no names, no city, nothing identifiable in the background.
- The app screens use sample data only (made-up names, example emails, generic area names). Before posting, check frames for anything that could identify you.
- Beat 2 is a real recording of the e-sign sheet being scrolled, ticked and signed; beat 4 is the Our agreements page (sample data). To redo it, restart tools/start-app.sh (a fresh database) and run node tools/record.mjs --day 17 --app.
- Facts from api/app/services/consent.py: typed name, ticked boxes, version and hash of the shown text, server-side time/IP/browser, append-only.
- Video: `video.mp4` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **READ / TICK**
- Say: "Do you read consent forms, or just tick? Comment READ or TICK."
- On screen: Comment: READ or TICK (end card also asks: Be honest.)

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.

# Day 13: No surprise fees: booking a seat

**Format:** Screen recording + explainer (faceless)
**Length:** about 42 seconds
**One takeaway:** Ticket, offer, fee and total are shown before you pay, and the seats are held while you sign and pay.
**Video file status:** Final: has real app screens (sample data) plus animated explainer scenes.

## Hook (the first 2 seconds)
> Day thirteen. Ever seen a ticket price jump at checkout?

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
| 0:00-0:05 | Day thirteen. Ever seen a ticket price jump at checkout? | Day 13: no surprises at checkout | Big kinetic headline |
| 0:05-0:13 | Open a party, swipe to join, pick a ticket and how many seats. | Swipe to join, pick seats | SCREEN RECORDING of the real app (booking screen); explainer fallback: Animated list |
| 0:13-0:19 | Before you pay it shows the ticket, any offer applied, the service fee, and the total. No surprises. | Ticket, offer, fee, total: shown first | SCREEN RECORDING of the real app (checkoutMore); explainer fallback: Boxes and arrows (diagram) |
| 0:19-0:31 | You sign the consent, and the seats are held for ten minutes while you pay. | Sign the consent. Seats held for 10 minutes. | SCREEN RECORDING of the real app (reserve); explainer fallback: Giant number |
| 0:31-0:38 | Pay, in test mode here, and you get a QR ticket that opens with no signal. | QR ticket that works with no signal | SCREEN RECORDING of the real app (payTicket); explainer fallback: Animated list |
| 0:38-0:42 | Do you read the fine print before paying? Comment READ or SKIP. | Comment: READ or SKIP | End card |

## Full script (read straight through, like talking to a friend)
Day thirteen. Ever seen a ticket price jump at checkout?

Open a party, swipe to join, pick a ticket and how many seats.

Before you pay it shows the ticket, any offer applied, the service fee, and the total. No surprises.

You sign the consent, and the seats are held for ten minutes while you pay.

Pay, in test mode here, and you get a QR ticket that opens with no signal.

Do you read the fine print before paying? Comment READ or SKIP.

## Shot list
- FACELESS: your face and name never appear. Use video.mp4 as is (captions are burned in).
- Record the voiceover on a device not tied to your real accounts; no names, no city, nothing identifiable in the background.
- The app screens use sample data only (made-up names, example emails, generic area names). Before posting, check frames for anything that could identify you.
- All four beats are real screen recordings of the final app (sample data, test payment).
- To redo it: run tools/start-app.sh (a fresh database, because a guest can hold a party only once), then node tools/record.mjs --day 6 --app.
- Say: 'test payment, no real money moves'. The offer line in the video is a sample offer we made for the demo.
- Video: `video.mp4` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **READ / SKIP**
- Say: "Do you read the fine print before paying? Comment READ or SKIP."
- On screen: Comment: READ or SKIP (end card also asks: Be honest.)

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.

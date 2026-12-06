# Day 15: Hosts: when do you get paid?

**Format:** Screen recording + explainer (faceless)
**Length:** about 39 seconds
**One takeaway:** Payouts wait after the party, need real check-ins, pause on reports, and run through a ledger that must add up. Test mode, not live.
**Video file status:** Final: has real app screens (sample data) plus animated explainer scenes.

## Hook (the first 2 seconds)
> Day fifteen. Hosting a party and wondering when the money arrives? Here's the rule.

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
| 0:00-0:07 | Day fifteen. Hosting a party and wondering when the money arrives? Here's the rule. | Day 15: when does the host get paid? | Big kinetic headline |
| 0:07-0:14 | First, a wait after the party. Seventy-two hours for a new host, twenty-four for a trusted one. | Wait: 72 h new host, 24 h trusted | Boxes and arrows (diagram) |
| 0:14-0:21 | Second, at least half the sold seats must have checked in at the door. If not, a person decides. | At least half of the guests must check in | SCREEN RECORDING of the real app (admin console tabs: Payouts); explainer fallback: Giant number |
| 0:21-0:27 | And if anyone reported the party, the money pauses until it's reviewed. | A report pauses the payout | Animated list |
| 0:27-0:35 | Payouts now go out automatically through Razorpay, in test mode, and a ledger checks every rupee is explained. | Auto payouts + a ledger that must add up to zero | Boxes and arrows (diagram) |
| 0:35-0:39 | Hosts: would you wait a day or three for your money? Comment WAIT or NO. | Comment: WAIT or NO | End card |

## Full script (read straight through, like talking to a friend)
Day fifteen. Hosting a party and wondering when the money arrives? Here's the rule.

First, a wait after the party. Seventy-two hours for a new host, twenty-four for a trusted one.

Second, at least half the sold seats must have checked in at the door. If not, a person decides.

And if anyone reported the party, the money pauses until it's reviewed.

Payouts now go out automatically through Razorpay, in test mode, and a ledger checks every rupee is explained.

Hosts: would you wait a day or three for your money? Comment WAIT or NO.

## Shot list
- FACELESS: your face and name never appear. Use video.mp4 as is (captions are burned in).
- Record the voiceover on a device not tied to your real accounts; no names, no city, nothing identifiable in the background.
- The app screens use sample data only (made-up names, example emails, generic area names). Before posting, check frames for anything that could identify you.
- Beat 3 shows the real admin Payouts tab, beat 5 the Finance tab (video.mp4 when recorded with --app).
- Facts: docs/MONEY-FLOW.md. The 72h/24h wait and the half-of-sold-seats rule are in the code (host_trust.py, payouts.py). Automatic payouts, the ledger and reconciliation are built and tested with a mock gateway; real Razorpay keys are not switched on and a lawyer must confirm RazorpayX vs Route first.
- Do not say real payouts are live.
- Video: `video.mp4` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **WAIT / NO**
- Say: "Hosts: would you wait a day or three for your money? Comment WAIT or NO."
- On screen: Comment: WAIT or NO (end card also asks: Hosts, be honest.)

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.

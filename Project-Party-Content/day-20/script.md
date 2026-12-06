# Day 20: Why come back? Points, tiers and a Party Pass

**Format:** Screen recording + explainer (faceless)
**Length:** about 42 seconds
**One takeaway:** You earn points for real events, climb eight tiers, and get a shareable Party Pass. Built in a test setup.
**Video file status:** Final: has real app screens (sample data) plus animated explainer scenes.

## Hook (the first 2 seconds)
> Day twenty. Why would you open a party app again next week? Here's our answer.

Recurring hook format: "Day N." then a problem the viewer already has (not a feature). Say it fast, start on the first word, no "hi guys".

## Beats
| Time | Say (spoken) | On-screen text | Visual |
|---|---|---|---|
| 0:00-0:07 | Day twenty. Why would you open a party app again next week? Here's our answer. | Day 20: why open it again? | Big kinetic headline |
| 0:07-0:13 | You earn points for going to parties, hosting, inviting friends and writing reviews. | Earn points: attend, host, invite, review | Animated list |
| 0:13-0:21 | Eight tiers, from wallflower to legend of the night, and a leaderboard. | 8 tiers: wallflower to legend of the night | SCREEN RECORDING of the real app (leaderboard page); explainer fallback: Animated list |
| 0:21-0:30 | Going-out streaks and monthly quests pay bonuses, and your Party Pass is a card you can share. | Streaks, quests, and a shareable Party Pass | SCREEN RECORDING of the real app (hub); explainer fallback: Animated list |
| 0:30-0:38 | Ten points is one rupee off, with a monthly limit. Points come only from real events, not clicks. | 10 points = ₹1 off. Real events only. | Two-column compare |
| 0:38-0:42 | Would a leaderboard motivate you or annoy you? Comment GAME or NAH. | Comment: GAME or NAH | End card |

## Full script (read straight through, like talking to a friend)
Day twenty. Why would you open a party app again next week? Here's our answer.

You earn points for going to parties, hosting, inviting friends and writing reviews.

Eight tiers, from wallflower to legend of the night, and a leaderboard.

Going-out streaks and monthly quests pay bonuses, and your Party Pass is a card you can share.

Ten points is one rupee off, with a monthly limit. Points come only from real events, not clicks.

Would a leaderboard motivate you or annoy you? Comment GAME or NAH.

## Shot list
- FACELESS: your face and name never appear. Use video.mp4 as is (captions are burned in).
- Record the voiceover on a device not tied to your real accounts; no names, no city, nothing identifiable in the background.
- The app screens use sample data only (made-up names, example emails, generic area names). Before posting, check frames for anything that could identify you.
- Beats 3 and 4 are real screens of the final app (leaderboard; your hub with the Party Pass, streak and quests). The points shown come from demo history seeded into a throwaway database through the real award job (tools/seed-points.py); the people are sample accounts.
- Facts from api/app/services/points.py and levels.py: points for attending, first party, hosting, referrals, reviews; 8 tiers (wallflower, plus one, social butterfly, dance floor regular, after-hours insider, main character, headliner, legend of the night); streak bonuses; monthly quests; 10 points = ₹1 with a monthly redeem limit; append-only ledger so a fact is awarded once.
- Say 'built in our test setup, not live'.
- Video: `video.mp4` is silent, 1080x1920, with captions burned in. Add a faceless voiceover (phone voice memo or Instagram's editor; see the audio note in post-notes.md). Start speaking on the first frame. No face, no name.

## Closing CTA
- Comment keyword to count: **GAME / NAH**
- Say: "Would a leaderboard motivate you or annoy you? Comment GAME or NAH."
- On screen: Comment: GAME or NAH (end card also asks: Honest answers only.)

## Stay honest and anonymous
- Never say "launched", "users", "revenue" or "downloads". The product is being built and nobody uses it yet. Say "building" (Phase 1: "building quietly").
- Stay anonymous until launch: no names, face, email, company, city beyond "India", personal photos or voice-identifying details.
- Never invent audience reactions, counts or quotes. Refer to comments only as "what you write below".
- No promises of money, income, pay or equity. For hosts say "you set the price", never a figure.
- Sample data is sample data: say so when the screen shows parties, hosts or guests.

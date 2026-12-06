# Party in Public: 30 days of reels, anonymous and faceless

Series name: **Party in Public** (hashtag #PartyInPublic). One short vertical video a day, "Day 1" to "Day 30", about building a small-party app for India, honestly, in public. **We stay anonymous until we can launch.** No face, no name, no email, no company, no city beyond "India".

Everything is here: a script, a caption (English and Hinglish), post notes and a ready video for each day. The videos are silent with captions burned in; add a faceless voiceover (or post them as they are).

Also in this folder:

- `market-plan.md`: target segments, pains, content pillars, the ranked hook bank, reel formats, hashtag bank, cadence, metrics and the weekly review habit.
- `dm-templates.md`: reply templates for DMs from collaborators, creators and designers, plus how to spot scams.
- `comment-reply-bank.md`: short, anonymous, honest replies to the most common comments.
- `tools/`: the recorder that makes the videos (see `tools/README.md`).

## The two phases

**Phase 1, Days 1-10: "idea in public".** Faceless animated explainers only, no app screens. Each reel is a standalone piece a stranger would stop for (a relatable problem, a poll, a game), and the ask is the last 4 seconds: views (Day 1, 2, 3), features (4), a name (5), safety views (6), people to build with (7), a creator for the face of the app (8), a logo designer (9), then "what happens next" (10). We say we are **building quietly**, never that we haven't started and never that we've launched. Comments are only "what you write below": no invented reactions, counts or quotes.

**Phase 2, Days 11-30: "show the build".** The 19 strongest build videos from the first plan, renumbered and re-rendered, plus a new Day 30. Real app screens use sample data only (made-up names, example emails, generic area names, no city). Every reel opens with a viewer problem, not a feature, has one takeaway and one comment keyword. The app's name on screen is a working title (said once, Day 11). Day 30 is "what's next and how to join us".

Why this order: first earn attention and honest views with the idea alone (no app to judge, no face to judge), then show the build to people who already care, with the app screens as proof.

## How to use this folder (5 minutes a day)

1. Open `day-NN/script.md`. Read the spoken script once, out loud. Say "we", never "I".
2. Record a faceless voiceover (see "Anonymity in practice") over `day-NN/video.mp4`, or post it silent with the burned-in captions. 1080x1920 (9:16).
3. Paste `day-NN/caption.txt` as the caption, or `caption-hinglish.txt` for a Hinglish audience.
4. Open `day-NN/post-notes.md`: title, cover text (`cover.png` is a ready frame), audio suggestion, best time, **comment keyword to count**, pinned comment.
5. Post on Instagram Reels and YouTube Shorts. Pin the comment. Reply to every comment in the first hour using `comment-reply-bank.md`.

Post in order, Day 1 to Day 30. If you miss a day, post it the next day and keep the number.

## Honesty rules

- The app is **being built**. It is **not launched**: no users, no revenue, no downloads. Say "building" (Phase 1: "building quietly").
- Never invent audience reactions, counts, quotes, stats or testimonials. Refer to comments only as "what you write below". Say a count out loud only if you counted it yourself.
- No promises of money, income, pay or equity, to hosts, creators, designers or collaborators. For hosts: "you set the price", never a figure.
- Parties and people in the app videos are **sample data**. Money is in **test mode**. A lawyer must review the legal side before launch (Day 22).
- Numbers shown are either examples or measured on generated test data (Day 28).

## Anonymity in practice

We stay anonymous until we can launch. Rules to follow every day:

1. **Separate handle and email.** Create the Instagram, YouTube and any other accounts from a new email address made only for this project. Use a project handle with no personal name, no birth year, no school or employer. Do not link to personal accounts, and do not follow or like from the personal account on the same device.
2. **Never reuse personal photos.** Profile picture and covers come from the generated frames in this folder. Do not use a photo from your own camera roll, even cropped.
3. **Strip file metadata.** Phone photos and videos carry location and device data. The videos here are generated and clean, but if you add anything of your own, remove metadata first (for example `ffmpeg -i in.mp4 -map_metadata -1 -c copy out.mp4`, or export from an editor that strips it).
4. **Do not post from a personal device location.** Do not post from home, your office or campus Wi-Fi tied to your name, or with location services on. Use a scheduler or a device that is not linked to your personal accounts, and turn off location tagging.
5. **Voice.** Use a text-to-speech voice or a plain recording with no names, no accent jokes, no city, no personal stories. Do not mention your job, studies, family or neighbourhood. No background that shows your home, window view or belongings.
6. **Replies and DMs.** Reply from the project account only. Never share personal details (name, number, email, address, employer, UPI id) in comments or DMs; use `dm-templates.md` and `comment-reply-bank.md`. Move anything private to written, agreed terms before sharing it, and never send money or logins.
7. **Check every video frame.** Before posting any Phase 2 video, scrub through it for a name, an email, a city or a real person's photo. The app screens in this folder use sample data only.
8. **LinkedIn is for after the reveal.** The LinkedIn variants in `post-notes.md` (Days 11-30) say who we are, so they are marked "only after the reveal". Phase 1 has none.

## Best posting times for India

Rules of thumb, not guarantees. Check Instagram Insights after a week and shift toward what works.

| Where | When (IST) | Why |
|---|---|---|
| Instagram Reels / YouTube Shorts | 8:00-9:30 PM most days | 18-30 year olds scroll after dinner |
| Weekend | 11:30 AM-1:00 PM Sat/Sun, 7:30-9:30 PM Fri/Sun | Weekend planning and downtime |
| Party-planning posts | Fri 7:30 PM | People decide weekend plans on Friday |

`post-notes.md` lists a time per day assuming **Day 1 is a Thursday** (the next Thursday is 10 Dec 2026). If you start on another weekday, keep the time of day and shift the weekdays.

## One-page strategy

**Audience.** College students and first-job people in Indian metros, people new to a city, careful introverts, hosts with a space, small creators (see `market-plan.md`). Instagram first, YouTube Shorts second. LinkedIn only after the reveal.

**Promise.** Phase 1: one honest question a day about the idea, with a fun format. Phase 2: one thing built, one takeaway about trust, safety or money at parties.

**Hook format.** Every video opens with "**Day N.**" then a problem the viewer already has, in the first two seconds ("Day 1. Another weekend, and nobody to go with?"). The header always shows the day counter and progress.

**Ending format.** Last 4 seconds: the end card (Day N, one comment keyword, Follow button) and one question with a one-word answer. One CTA per video.

**Where the growth comes from.** Shares and saves, not follower counts. Every reel has one comment keyword (GO, WISHLIST, NAME, SCAM...) so replies are easy to count. See `market-plan.md` for the weekly review habit.

**Platforms per day.** Instagram Reel (`video.mp4` + `caption.txt`, cover from `cover.png`, pinned comment) and YouTube Short (same video, title from `post-notes.md`, first caption paragraph and hashtags in the description, add #Shorts). No LinkedIn in Phase 1.

## The 30-day calendar

<!-- calendar:start -->
| Day | Phase | Topic | What is shown | Comment keyword | Video |
|---|---|---|---|---|---|
| 1 | 1 | The pitch: a small party near you, with verified people | Animated explainer | GO / HOST / NO | final |
| 2 | 1 | Why we are anonymous | Animated explainer | CURIOUS / SKETCHY | final |
| 3 | 1 | Guest or host: which one are you? | Animated explainer | GUEST / HOST / BOTH | final |
| 4 | 1 | Design your dream party app (wishlist game) | Animated explainer | WISHLIST | final |
| 5 | 1 | The name game: no name yet | Animated explainer | NAME | final |
| 6 | 1 | A stranger invites you to a party: do you go? | Animated explainer | YES / MAYBE / NEVER | final |
| 7 | 1 | Build with us: roles | Animated explainer | BUILD (by DM) | final |
| 8 | 1 | The face of the app: small creators | Animated explainer | CREATOR (by DM) | final |
| 9 | 1 | Logo challenge: draw a good party | Animated explainer | LOGO | final |
| 10 | 1 | What happens next | Animated explainer | SHOW | final |
| 11 | 2 | Tired of hunting for a real party? A tour of the app | Real app screens + animated explainer | FILTER | final |
| 12 | 2 | Who's actually coming? Face-verified guests | Real app screens + animated explainer | TRUST / NOPE | final |
| 13 | 2 | No surprise fees: booking a seat | Real app screens + animated explainer | READ / SKIP | final |
| 14 | 2 | What if the host vanishes? Where your money sits | Animated explainer | SAFER / NAH | final |
| 15 | 2 | Hosts: when do you get paid? | Real app screens + animated explainer | WAIT / NO | final |
| 16 | 2 | You can't go: how much do you get back? | Real app screens + animated explainer | FAIR | final |
| 17 | 2 | Scared the party is fake? Stopping fake hosts | Real app screens + animated explainer | SCAM | final |
| 18 | 2 | Tired of promo code hunting? Offers at checkout | Real app screens + animated explainer | 10 / 20 / DRINK | final |
| 19 | 2 | Going alone is awkward: bring a friend | Real app screens + animated explainer | BRING | final |
| 20 | 2 | Why come back? Points, tiers and a Party Pass | Real app screens + animated explainer | GAME / NAH | final |
| 21 | 2 | What if nobody agreed to the rules? Signing before a party | Real app screens + animated explainer | READ / TICK | final |
| 22 | 2 | Is it even legal? What a lawyer must check | Animated explainer | LAWYER | final |
| 23 | 2 | Who's watching? The admin console and fraud controls | Real app screens + animated explainer | ADMIN | final |
| 24 | 2 | Hosting is juggling: one screen for hosts | Real app screens + animated explainer | HOST | final |
| 25 | 2 | Given up booking halfway? Built for the thumb | Real app screens + animated explainer | LIGHT / DARK | final |
| 26 | 2 | Ticket won't open at the door? A site that installs like an app | Real app screens + animated explainer | INSTALL / STORE | final |
| 27 | 2 | Crashed right when you paid? How we test | Animated explainer | TEST / HOPE | final |
| 28 | 2 | Stuck on a loading screen? Making the feed fast | Animated explainer | SLOW | final |
| 29 | 2 | So when can you use it? What's done, what's not | Animated explainer | TRUST | final |
| 30 | 2 | Thirty days in: what's next, and how to join us | Animated explainer | JOIN | final |
<!-- calendar:end -->

## Rebuilding the content and videos

Day folders are generated: edit `tools/content/phase1.mjs`, `phase2.mjs`, `day30.mjs`, then run `node tools/build-content.mjs`. To re-render videos see `tools/README.md` (`node tools/record.mjs --day N [--app]`, `--all`, `--list`).

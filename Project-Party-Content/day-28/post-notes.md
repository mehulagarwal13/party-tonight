# Day 28 post notes

**Video file status:** Final: animated explainer version.

## Instagram Reel and YouTube Short
- **Title (Shorts title, 60 characters or fewer):** Day 28: stuck on a loading screen? (59 ms to 10 ms)
- **Cover text (big, two lines max):** Day 28 / 30 / 59 ms -> 10 ms  (a ready `cover.png` frame is in this folder; never use a face frame)
- **Audio suggestion type:** Voiceover only, no face. Use a plain voice recorded in a quiet room, or a text-to-speech voice; say no names, no city and no personal details; no background that shows your home, window view or belongings. Optional: very quiet instrumental under the voice.
- **Best time to post (India):** Wed 8:30 PM IST
- **Comment keyword (count these):** SLOW
- **Pinned comment:** These numbers are from generated test data, not users. What's the slowest app you use? SLOW.
- **Captions:** `caption.txt` (English) and `caption-hinglish.txt` (Hinglish). Pick one per post, or post the other in the first comment.
- **DMs and comments:** use `comment-reply-bank.md` and `dm-templates.md` at the repo root. Never share personal details.
- **First hour:** reply to every comment within 60 minutes and ask one follow-up question back.
- **YouTube Short:** upload the same video.mp4, paste the title above, put the first caption paragraph plus the hashtags in the description, add #Shorts.

## LinkedIn variant: ONLY AFTER THE REVEAL
**Do not post this while we are anonymous.** LinkedIn ties posts to a real name and profile. Keep it for the reveal, when it is safe to say who we are.

Day 28 of Project Party: performance, with numbers. I generated 20,000 fake parties on a real Postgres database and measured the home feed. The median request took 59 ms because it recalculated a total across every ticket on the site each time. I stopped doing that per request and the median dropped to 10 ms on the same data. I also made the web server serve photos from disk, compress responses and cache the signed-out feed briefly. These are generated test numbers, not real-user traffic, and nothing has launched. The lesson is the usual one: measure first, then fix the slow part you found, not the one you guessed. What's your best 'measure first' story?

(After the reveal: post the next morning, Tue to Thu 8:00-10:00 AM IST, with the video added natively, not a link.)

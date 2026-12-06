# STRANGER PARTY: how to make the real videos (AI-tool route)

You need: one AI video tool (Veo, Kling, Runway or Sora; free tiers work for testing), and a video editor (CapCut is free and easy).

## Make Day 1 first (about 1 hour)
1. Open `day-01/prompts.txt`. Each `--- SCENE N ---` block is one prompt. Day 1 has 5 scenes of 3-4.5 seconds each.
2. Paste Scene 1 into the tool. Set aspect ratio 9:16 and the duration written in the prompt. If the tool has a negative-prompt box, paste the NEGATIVE PROMPT line there; otherwise add "Avoid: ..." at the end.
3. Generate 3-4 takes. Keep the best. Do the same for each scene, in order. The prompts say which tool suits each scene, but any tool works.
4. Day 1 has no faces, so it is the safest test of the process. If a scene looks wrong, regenerate it; don't edit the prompt much.
5. Open your editor, set the project to 1080x1920 at 30 fps, and put the 5 clips in order on the timeline.
6. Add what the pack's sections 12 to 16 and "Edit notes" say, in this order:
   - Text: each on-screen line with its exact words and times (section 15). Use a bold sans font such as Space Grotesk or Montserrat Bold, in caps.
   - Voiceover: record it yourself or use an AI voice (section 14 says how it should sound). The founders must not be identifiable, so use an AI voice or an altered voice if you want to stay anonymous.
   - Music and sound effects: section 13 gives tempo, mood and each effect with its timestamp.
   - Transitions: section 12.
   - Closing logo (section 16): the logo is not made by the AI tool. A designer, or a simple text-and-circle logo in the editor, goes at the end. Until a real logo exists, use plain text "STRANGER PARTY" with an amber "?" circle.
7. Export 1080x1920 H.264 MP4. Post with `caption-ig.txt` and `hashtags.txt`. The YouTube Shorts title and description are in `shorts.txt`.

## Days with people
Days 6 onward use recurring fictional characters (Mira, Dev, Zoya, Kabir; descriptions are in `brief/bible.md`). To keep a face consistent, first generate one clear portrait of the character, then use the tool's "image to video" or "character reference" feature with that portrait for every scene.

## Days 21, 26, 27, 29, 30
These need a 3-4 second screen recording of the real app (demo data only, marked "coming soon"). What to capture is in each pack's "Edit notes".

## Rules for every post
- No real names, faces or locations of the founders.
- AI-made story scenes are imagined, not real attendees. Don't present them as real.
- Don't announce a launch date until you have one. Captions contain `{{LAUNCH_DATE}}` and `{{DAYS_TO_GO}}`; replace them before posting.
- Check "Stranger Party" for trademark and Instagram handle availability before posting.

## What each day folder has
`prompts.txt` (paste into the AI tool) | `pack.md` (the full plan: script, camera, sound, text, logo) | `caption-ig.txt`, `caption-ig-hinglish.txt`, `hashtags.txt`, `cta.txt`, `shorts.txt` | `teaser.mp4` (my simple draft video; usable as a motion reference or title-card idea, not the final)

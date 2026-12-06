# spec.json: the contract between writers and the render engine

One file per day at `day-NN/spec.json`. Writers fill it; `tools/render.mjs day-NN` renders `teaser.mp4`, `cover.png`. `tools/validate-spec.mjs` checks every spec and prints errors. The engine author may ADD optional fields and kinds, and documents them at the top of `tools/README.md`; never remove or rename these.

```jsonc
{
  "day": 1,
  "title": "The Invitation",
  "phase": "Mystery",
  "treatment": "T01",              // catalog id; the engine maps it to a look
  "durationSec": 18,               // 15-40
  "fps": 30,
  "audio": {
    "mood": "mystery",              // mystery | warm | punchy | epic | playful | tense
    "bpm": 72,
    "key": "Am",                    // major/minor root, e.g. "Am", "C", "F#m"
    "intensity": [[0,0.2],[8,0.5],[14,0.9],[18,0.3]],  // [second, 0..1] control points
    "sfx": [{ "at": 2.1, "name": "knock" }]            // see SFX list below
  },
  "scenes": [
    {
      "id": 1,
      "t0": 0.0, "t1": 3.0,         // seconds, contiguous, last t1 == durationSec
      "bg": "door-night",           // free-form tag; engine picks by treatment, unknown tag falls back to treatment default
      "layers": [
        { "type": "text",  "text": "SOMEONE LEFT THIS", "at": 0.4, "until": 2.8, "anim": "slam", "pos": "center", "size": "xl", "color": "bone" },
        { "type": "motif", "motif": "invite", "at": 0.0, "until": 3.0, "anim": "slide-in", "pos": "center" },
        { "type": "app",   "image": "app/discover.png", "at": 0.5, "until": 3.5, "frame": "phone", "caption": "COMING SOON" }
      ],
      "transition": "flash"         // cut | flash | whip | glitch | ink | zoom | dissolve | wipe
    }
  ],
  "endCard": { "tagline": true, "cta": "FOLLOW TO FIND OUT", "t0": 15.0 },   // lockup per bible.md
  "meta": { "hookSec": 2.5, "loopable": false }
}
```

Vocabulary the engine must support (writers may only use these; ask the coordinator to add more):
- text.anim: slam | fade | type | glitch | rise | stagger | wipe | pulse
- text.pos: top | center | bottom | lower-third | custom {x,y}   (always inside the safe area)
- text.size: s | m | l | xl;  text.color: bone | amber | magenta | ultraviolet | ghost
- motif: door | invite | mask | chair | nametag | question | pin | clock | card | glass | silhouette | confetti | polaroid | tag | wave | chair | ticker | firework | blueprint | phone
- motif.anim: slide-in | pop | draw-on | pulse | float | shatter | morph | none
- sfx names: knock | heartbeat | whoosh | hit | boom | riser | tick | chime | click | glitch | crowd | laugh-bed | static | slide | pop | snap | clap | whisper-air
- 5-9 scenes for 15-40 s; no scene shorter than 0.6 s except flash-cuts in treatments T12/T14.

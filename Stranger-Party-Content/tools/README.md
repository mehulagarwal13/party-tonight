# Stranger Party render engine

Offline, deterministic renderer: `day-NN/spec.json` -> `teaser.mp4` (1080x1920, H.264, AAC 192k, +faststart) and `cover.png`.
Real Chrome (headless, Metal GPU) draws every frame by seeking `t` on a canvas + WebGL2 finishing pass, ffmpeg-static encodes, the soundtrack is synthesised in pure Node. Nothing touches the network.

## Run

```bash
cd tools && npm i                                   # once (ffmpeg-static)
node tools/validate-spec.mjs [day-07 ...]           # check specs (exit 1 on error)
node tools/render.mjs day-07                        # full quality -> day-07/teaser.mp4 + cover.png
node tools/render.mjs day-07 --preview              # 540x960 @15fps draft -> day-07/preview.mp4 (no cover)
node tools/render.mjs day-07 --workers 2 --out /tmp/x.mp4
node tools/render.mjs --all --workers 2             # every day that has a spec
node tools/render.mjs --all --audio-only            # re-synthesise sound only, keep the video
node tools/render.mjs tools/test-specs/t01-doorstep.json   # any spec file -> tools/test-out/
node tools/verify-output.mjs                        # ffmpeg checks on all teasers (res, length, audio, loudness, size)
node tools/make-app-mocks.mjs                       # redraw tools/app/*.png
```
Requires Google Chrome at `/Applications/Google Chrome.app` (override `CHROME_PATH`) and playwright-core from `../Project-Party/e2e/node_modules` (override `PLAYWRIGHT_FROM`).

## Layout

- `render.mjs` CLI, frame workers, mux. `validate-spec.mjs` spec checker (reads `brief/calendar.md` for locked treatment/phase/length). `verify-output.mjs` output checker.
- `lib/vocab.mjs` single source of the spec vocabulary + safe area. `lib/engine.mjs` Chrome + static server. `lib/audio.mjs` synthesis + mastering.
- `stage/` the page: `main.js` (scenes, transitions, camera, events), `post.js` (WebGL: transitions, aberration, bloom, grade, leak, VHS, halftone, vignette, grain), `text.js` (kinetic type), `motifs.js` (20 vector motifs, 6 paint styles), `brand.js` (corner bug, lockup, phone frame, cover title), `blocks.js` (backgrounds toolkit), `looks-a/b/c.js` (T01-T10, T11-T20, T21-T30), `looks.js` registry.
- `app/` phone-UI images for `app` layers (see below). `test-specs/` hand-written specs. `test-out/` scratch renders.

## Behaviour notes

- Every frame is a pure function of `t` (seeded noise), so re-renders are identical.
- Scene `bg` tags are free-form. Looks only react to a few words (`closeup`, `glow`, `card`, `reveal`/`face`); anything else uses the treatment default.
- Layer times are absolute seconds (as the writers use them). Layers fade out as the end card arrives; the corner bug shows from `meta.hookSec` until the lockup.
- A centre motif and a centre text on screen together are separated automatically (motif up and smaller, text down).
- Transitions straddle the scene boundary; a transition that would overlap the end card becomes a cut so the lockup never slides.
- Audio: mood bed (pad, bass, rhythm, melody, air) follows `audio.intensity`; kicks/hits duck the bed; all 18 SFX are synthesised; the E4 -> B4 bell motif plays 0.25 s and 0.62 s after `endCard.t0`. Mastered to about -14 LUFS (own K-weighting), soft-limited under -1 dBFS, 20 ms fades.
- Text is placed inside x 90-990, y 220-1600; blocks are clamped, long text shrinks to fit 2 lines.
- `app` layer: image looked up in the day folder, then `tools/<path>`, then `tools/app/<name>`; a missing file prints a warning and skips the layer.

## Spec extensions (all optional)

- Any layer: `scale` (number, motifs). Text: `pos` custom `{x,y}` is clamped into the safe area. Nothing else was added; the vocabulary in `lib/vocab.mjs` is exactly the one in `brief/spec-format.md`.
- `app` layer: `caption` overrides "COMING SOON".
- `render.mjs` accepts a path to any `.json` spec (day folder = its folder).

## App images

`tools/app/{discover,host,booking,event,join}.png` are stylised phone-UI mocks drawn by `make-app-mocks.mjs` (generic blocks, invented demo content, no faces, no real data). They are NOT screenshots of Project Party: no existing PNG under Project-Party-Content showed app UI (they are title covers). To use real demo-data screenshots, overwrite those five files (portrait, about 9:19) and re-render days 21, 26, 27, 29, 30.

## Timings (this Mac, M-series, 2 workers)

About 17 s of frame time + 15 s of encode for a 38 s video (1140 frames); 20-30 s per day at 22-30 s length. `--all` is roughly 15 minutes. Preview renders take 3-5 s.

## Known limits

- Stylised motion graphics only: no photoreal people; "people" are flat silhouettes/capsules/paper cut-outs.
- Audio was verified by measurement (LUFS, peak, mean level), not by listening. Expect synthetic timbres; the beds are low-passed and quiet by design.
- Output is ~6-8 Mbit/s because film grain is expensive to compress; instagram will re-encode anyway.
- Fonts are macOS system fonts (Avenir Next stands in for Space Grotesk, Helvetica Neue for Inter); another machine needs the same fonts or the chain in `stage/style.js`.
- Looks react to few bg tags, so two scenes with the same treatment differ mainly through motifs, text and the camera.

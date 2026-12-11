# The launch video (2 min 8 s, 15 scenes)

`docs/launch-video/Followthrough_Launch_Video.mp4` is generated from code, in
the same way as OpenMotion renders: each scene is one HTML document with one
paused GSAP timeline, and the renderer seeks it frame by frame.

| Step | Command (from the repository root) | Writes |
|---|---|---|
| 1. Capture the real app | `python video/launch/capture.py` | `build/launch-video/shots/*.png`, `meta.json` (click points) |
| 2. Build the scenes | `python video/launch/build_scenes.py` | `docs/launch-video/scenes/NN.html`, `scenes.json` |
| 3. Check the layout | `python video/launch/render.py stills` | `build/launch-video/contact-sheet.png` |
| 4. Render every frame | `python video/launch/render.py frames 30` | `build/launch-video/frames/`, `sfx.json` |
| 5. Music | `python video/launch/compose.py build/launch-video/music.wav 128` | original, synthesised |
| 6. Sound effects | `python video/launch/mix.py` | `build/launch-video/sfx.wav` |
| 7. Assemble | `python video/launch/assemble.py` | the MP4, the teaser GIF and the storyboard |

- Every product shot is a **real screenshot** taken while driving the app
  with synthetic data; the cursor and taps land on the recorded click points.
- The scenes follow the OpenMotion scene contract (`{{FONTS_CSS}}`,
  `{{GSAP}}`, `{{ASSET:...}}` tokens, `window.__SCENE_TIMELINE__`), so they
  can also be opened in OpenMotion.
- Fonts (Archivo, JetBrains Mono) and sound effects come from the OpenMotion
  install and are not redistributed here. The music is synthesised by
  `compose.py` (needs numpy and scipy), so no music licence applies.
- Needs Playwright, ffmpeg and npm (for GSAP).

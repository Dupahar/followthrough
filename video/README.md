# Followthrough videos

Launch and walkthrough videos for [Followthrough](https://github.com/Dupahar/followthrough),
built in code with [Remotion](https://www.remotion.dev/) (free for individuals
and companies of up to 3 people; larger companies need a licence).

| Video | Length | Render |
|---|---|---|
| **Launch** | 2:08 | see [`launch/README.md`](launch/README.md): HTML and GSAP scenes rendered frame by frame, with synthesised music |
| Short teaser (earlier cut) | 0:54 | `npm run render` |
| Walkthrough | 3:00 | `npm run render:demo` |
| Agent page demo | 1:37 | `python video/agent-demo/record.py` (records the live page in a browser; needs Playwright and ffmpeg) |
| Narrated versions | same | `npx remotion render src/index.ts LaunchNarrated out/launch-narrated.mp4` (or `DemoNarrated`) |

- `npm install`, then `npm run studio` for a live preview.
- Scenes and text: `src/Launch.tsx` (short) and `src/Demo.tsx` (long).
- Screenshots in `public/` come from the real app with synthetic data:
  `capture.py` (run from the repository root: `python video/capture.py`) and that repo's
  `tools/readme_screenshots.py`.
- Narration: the lines are in `vo.json`; `vo.ps1` turns them into
  `public/vo/*.wav` with Windows' built-in "Microsoft Heera" voice. To use a
  recorded human voice instead, replace those files (see `VOICEOVER.md`).

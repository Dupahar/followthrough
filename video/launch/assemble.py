"""Assemble the launch video from rendered frames, music and sound effects; then the teaser and storyboard.

    python video/launch/assemble.py
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
W = ROOT / "build" / "launch-video"
OUT = ROOT / "docs" / "launch-video" / "Followthrough_Launch_Video.mp4"
ASSETS = ROOT / "docs" / "assets"


def run(*args: str) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def main() -> None:
    total = json.loads((W / "sfx.json").read_text(encoding="utf-8"))["total"]
    run(
        "-framerate", "30", "-i", str(W / "frames" / "%05d.jpg"), "-i", str(W / "music.wav"), "-i", str(W / "sfx.wav"),
        "-filter_complex", "[1:a]volume=0.62[m];[2:a]volume=1.0[s];[m][s]amix=inputs=2:normalize=0,alimiter=limit=0.95[a]",
        "-map", "0:v", "-map", "[a]", "-t", str(total), "-c:v", "libx264", "-preset", "slow", "-crf", "19",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-c:a", "aac", "-b:a", "192k", str(OUT),
    )  # fmt: skip
    # teaser: the reveal and the first product scenes
    run(
        "-ss", "13.5", "-t", "13", "-i", str(OUT),
        "-vf", "fps=10,scale=720:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer:bayer_scale=4",
        str(ASSETS / "launch-teaser.gif"),
    )  # fmt: skip
    # storyboard: one frame from late in each scene
    scenes = json.loads((ROOT / "docs" / "launch-video" / "scenes" / "scenes.json").read_text(encoding="utf-8"))
    start, inputs = 0.0, []
    for i, s in enumerate(scenes):
        still = W / f"board-{i:02d}.png"
        run("-ss", f"{start + s['durationSec'] * 0.9:.2f}", "-i", str(OUT), "-frames:v", "1", "-vf", "scale=640:-1", str(still))
        inputs += ["-i", str(still)]
        start += s["durationSec"]
    run(*inputs, "-filter_complex", f"concat=n={len(scenes)}:v=1:a=0,tile=5x3:padding=6:margin=6:color=white", "-frames:v", "1", str(ASSETS / "storyboard.png"))
    print("wrote", OUT)


if __name__ == "__main__":
    main()

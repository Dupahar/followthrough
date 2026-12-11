"""Mix the sound-effects track for the launch video, synced to the recorded clicks, taps and reveals.

    python video/launch/mix.py        -> build/launch-video/sfx.wav   (after render.py frames)

Uses the sound-effects library bundled with OpenMotion (not redistributed here). Each scene's timeline
records when things happen (window.__SFX); render.py writes them to sfx.json with absolute times.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

W = Path(__file__).resolve().parents[2] / "build" / "launch-video"
SFX = Path.home() / "AppData/Local/Programs/openmotion/resources/sfx"
BLIPS = "ElevenLabs_Fast_clean_digital_data_blips,_high_tech_UI_counter_sound,_muted_and_professional.mp3"
# kind -> (file, volume, trim seconds or None)
SOUNDS = {
    "tap": ("click-ui-tiny.mp3", 1.8, None),
    "click": ("mixkit-select-click-1109.wav", 1.4, None),
    "count": (BLIPS, 0.35, 2.0),
    "pop": ("click-snap.mp3", 0.45, None),
    "reveal": ("mixkit-magic-sparkle-whoosh-2350.mp3", 0.3, None),
    "reveal2": ("mixkit-fast-whoosh-transition-1490.mp3", 0.25, None),
    "done": ("mixkit-confirmation-tone-2867.mp3", 0.4, None),
    "alert": ("mixkit-interface-hint-notification-911.mp3", 0.4, None),
    "msg": ("mixkit-positive-notification-951.mp3", 0.4, None),
    "strike": ("mixkit-fast-small-sweep-transition-166.wav", 0.3, None),
    "win": ("mixkit-achievement-completed-2068.mp3", 0.3, None),
}
SWEEP = "mixkit-fast-small-sweep-transition-166.wav"


def main() -> None:
    info = json.loads((W / "sfx.json").read_text(encoding="utf-8"))
    starts, t = [], 0.0
    for _, duration in info["scenes"]:
        starts.append(t)
        t += duration
    total = info["total"]
    events = [(*SOUNDS[kind][:1], at - 0.02, *SOUNDS[kind][1:]) for kind, at in info["events"]]
    # a soft sweep on every cut except into the brand reveal, which gets a riser instead
    events += [(SWEEP, start - 0.08, 0.22, None) for i, start in enumerate(starts) if i not in (0, 2)]
    events.append(("rise-smooth.mp3", starts[2] - 1.6, 0.35, 1.7))
    args, chains = ["ffmpeg", "-y", "-v", "error"], []
    for i, (name, at, volume, trim) in enumerate(events):
        args += ["-i", str(SFX / name)]
        cut = f"atrim=0:{trim},afade=t=out:st={max(trim - 0.15, 0)}:d=0.15," if trim else ""
        chains.append(
            f"[{i}:a]{cut}aformat=sample_rates=48000:channel_layouts=stereo,volume={volume},"
            f"adelay={int(max(at, 0) * 1000)}:all=1[a{i}]"
        )
    mix = "".join(f"[a{i}]" for i in range(len(events)))
    graph = ";".join(chains) + f";{mix}amix=inputs={len(events)}:normalize=0:dropout_transition=0,alimiter=limit=0.9,apad,atrim=0:{total}[out]"
    subprocess.run([*args, "-filter_complex", graph, "-map", "[out]", "-ar", "48000", str(W / "sfx.wav")], check=True)
    print(len(events), "sound events mixed over", total, "s")


if __name__ == "__main__":
    main()

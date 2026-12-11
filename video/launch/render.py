"""Render the launch-video scenes by seeking each GSAP timeline, as OpenMotion does.

    python video/launch/render.py stills          # 3 stills per scene + a contact sheet, to check layout
    python video/launch/render.py frames [fps]    # every frame, plus sfx.json (when each click/tap happens)

Resolves the OpenMotion injection tokens ({{FONTS_CSS}}, {{GSAP}}, {{ASSET:...}}), then drives a headless
browser. Work files go to build/launch-video/. Needs: npm (for GSAP), the OpenMotion fonts or any Archivo and
JetBrains Mono woff2 files in build/launch-video/fonts, and Playwright.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SCENES = ROOT / "docs" / "launch-video" / "scenes"
W = ROOT / "build" / "launch-video"
R = W / "render"
OPENMOTION_FONTS = Path.home() / "AppData/Local/Programs/openmotion/resources/fonts"
MODE = sys.argv[1] if len(sys.argv) > 1 else "stills"
FPS = int(sys.argv[2]) if len(sys.argv) > 2 else 30


def prepare() -> list[dict]:
    (R / "assets").mkdir(parents=True, exist_ok=True)
    (R / "fonts").mkdir(parents=True, exist_ok=True)
    for png in (W / "shots").glob("*.png"):
        shutil.copy(png, R / "assets" / png.name)
    fonts = W / "fonts" if (W / "fonts").exists() else OPENMOTION_FONTS
    for font in fonts.glob("*.woff2"):
        shutil.copy(font, R / "fonts" / font.name)
    gsap = W / "lib" / "gsap.min.js"
    if not gsap.exists():
        gsap.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run("npm install --no-save --prefix . gsap@3", cwd=gsap.parent, shell=True, check=True, capture_output=True)
        shutil.copy(gsap.parent / "node_modules" / "gsap" / "dist" / "gsap.min.js", gsap)
    shutil.copy(gsap, R / "gsap.min.js")

    def face(family: str, file: str, weight: int) -> str:
        return f"@font-face{{font-family:'{family}';src:url(fonts/{file}) format('woff2');font-weight:{weight};font-style:normal}}"

    fonts_css = "\n".join(
        [
            face("Display", "archivo-latin-600-normal.woff2", 600),
            face("Display", "archivo-latin-900-normal.woff2", 900),
            face("Body", "archivo-latin-300-normal.woff2", 300),
            face("Body", "archivo-latin-400-normal.woff2", 400),
            face("Mono", "jetbrains-mono-latin-500-normal.woff2", 500),
        ]
    )
    scenes = json.loads((SCENES / "scenes.json").read_text(encoding="utf-8"))
    for s in scenes:
        html = (SCENES / s["file"]).read_text(encoding="utf-8")
        html = html.replace("{{FONTS_CSS}}", fonts_css).replace("{{W}}", "1920").replace("{{H}}", "1080")
        html = html.replace("{{GSAP}}", '<script src="gsap.min.js"></script>')
        while "{{ASSET:" in html:
            a = html.index("{{ASSET:")
            b = html.index("}}", a)
            html = html[:a] + html[a + 8 : b] + html[b + 2 :]
        (R / s["file"]).write_text(html, encoding="utf-8")
    return scenes


def main() -> None:
    scenes = prepare()
    out = W / MODE
    out.mkdir(exist_ok=True)
    sfx: list[list] = []
    offset, frame_no = 0.0, 0
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--force-color-profile=srgb", "--hide-scrollbars"])
        page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        for s in scenes:
            errors.clear()
            page.goto((R / s["file"]).as_uri())
            info = page.evaluate(
                """async () => { await document.fonts.ready;
                await Promise.all([...document.images].map(i => i.complete ? 1 : new Promise(r => { i.onload = i.onerror = r; })));
                const tl = window.__SCENE_TIMELINE__;
                return { ok: !!tl, dur: tl && tl.duration(), broken: [...document.images].filter(i => !i.naturalWidth).map(i => i.src), sfx: window.__SFX || [] }; }"""
            )
            if not info["ok"] or errors or info["broken"]:
                raise SystemExit(f"{s['file']}: timeline={info['ok']} errors={errors} broken={info['broken']}")
            if abs(info["dur"] - s["durationSec"]) > 0.01:
                raise SystemExit(f"{s['file']}: timeline is {info['dur']:.2f}s, scenes.json says {s['durationSec']}s")
            sfx += [[kind, round(offset + t, 3)] for kind, t in info["sfx"]]
            times = [round(f * s["durationSec"], 2) for f in (0.3, 0.62, 0.95)] if MODE == "stills" else [f / FPS for f in range(round(s["durationSec"] * FPS))]
            for t in times:
                page.evaluate("t => { const tl = window.__SCENE_TIMELINE__; tl.pause(); tl.seek(t, false); }", t)
                if MODE == "stills":
                    page.screenshot(path=str(out / f"{s['file'][:2]}_{t:05.2f}.png"))
                else:
                    page.screenshot(path=str(out / f"{frame_no:05d}.jpg"), type="jpeg", quality=93)
                    frame_no += 1
            offset += s["durationSec"]
            print(f"done {s['file']} {s['name']} ({s['durationSec']}s)", flush=True)
        browser.close()
    if MODE == "frames":
        (W / "sfx.json").write_text(json.dumps({"total": offset, "events": sfx, "scenes": [[s["name"], s["durationSec"]] for s in scenes]}), encoding="utf-8")
        print(f"{frame_no} frames, {len(sfx)} sound events")
    else:
        from PIL import Image

        files = sorted(out.glob("*.png"))
        thumbs = [Image.open(f).resize((640, 360)) for f in files]
        sheet = Image.new("RGB", (640 * 3, 360 * ((len(thumbs) + 2) // 3)), "white")
        for i, im in enumerate(thumbs):
            sheet.paste(im, ((i % 3) * 640, (i // 3) * 360))
        sheet.save(W / "contact-sheet.png")
        print("contact sheet:", W / "contact-sheet.png")


if __name__ == "__main__":
    main()

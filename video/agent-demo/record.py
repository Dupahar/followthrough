"""Record the agent page running in a real browser, with captions, then add narration.

    ..\\..\\followthrough\\.venv\\Scripts\\python.exe record.py [URL]

Captions are an overlay added for the recording only. Writes
../out/followthrough-agent-page-demo.mp4 (under two minutes).
"""
import json, shutil, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
URL = sys.argv[1] if len(sys.argv) > 1 else "https://d23j1qtcejejv0.cloudfront.net/agents.html"
steps = json.loads((HERE / "steps.json").read_text(encoding="utf-8"))
spoken = {line.split()[0]: float(line.split()[1]) for line in (HERE / "durations.txt").read_text().splitlines()}
GAP = 0.7

CAPTION_JS = """(text) => {
  let c = document.getElementById('demo-caption');
  if (!c) { c = document.createElement('div'); c.id = 'demo-caption';
    c.style.cssText = 'position:fixed;left:0;right:0;bottom:0;z-index:99;background:rgba(11,18,32,.94);color:#fff;font:600 21px/1.35 system-ui,Segoe UI,sans-serif;padding:16px 40px;text-align:center';
    document.body.appendChild(c); }
  c.textContent = text;
}"""
FOCUS_JS = """(id) => {
  document.querySelectorAll('section.card').forEach(s => s.style.boxShadow = '');
  if (!id) { window.scrollTo({top: 0, behavior: 'smooth'}); return; }
  const s = document.getElementById(id).closest('section');
  s.style.boxShadow = '0 0 0 3px #1b64be';
  window.scrollTo({top: s.getBoundingClientRect().top + window.scrollY - 90, behavior: 'smooth'});
}"""


def act(page, step_id):
    focus = lambda i: page.evaluate(FOCUS_JS, i)  # noqa: E731
    if step_id == "intro": focus(None)
    elif step_id == "triage": focus("t1")
    elif step_id == "young":
        page.locator('#triage-form [name="age_years"]').fill(""); page.locator('#triage-form [name="age_years"]').type("30", delay=180)
        page.wait_for_timeout(300); page.get_by_role("button", name="Explain").click()
    elif step_id == "json":
        page.locator("#triage-out summary").click(); page.locator("#triage-out pre").scroll_into_view_if_needed()
        page.evaluate("window.scrollBy({top: 120, behavior: 'smooth'})")
    elif step_id == "message": focus("t3")
    elif step_id == "safe": page.get_by_role("button", name="Try a safe one").click()
    elif step_id == "summary": focus("t2")
    elif step_id == "site": page.locator("#summary-site").select_option("Riverside Clinic")
    elif step_id == "workflow": focus("t4")
    elif step_id == "agents": focus("t5")
    elif step_id == "end": focus(None)


tmp = HERE / "raw"
shutil.rmtree(tmp, ignore_errors=True)
offsets = []
with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(viewport={"width": 1280, "height": 720}, record_video_dir=str(tmp), record_video_size={"width": 1280, "height": 720})
    started = time.monotonic()
    page = context.new_page()
    page.goto(URL); page.wait_for_selector("#workflow-out table", timeout=30000)
    for step in steps:
        offsets.append(time.monotonic() - started)
        page.evaluate(CAPTION_JS, step["caption"])
        act(page, step["id"])
        left = spoken[step["id"]] + GAP - (time.monotonic() - started - offsets[-1])
        page.wait_for_timeout(max(left, 0.3) * 1000)
    end = time.monotonic() - started
    context.close(); browser.close()

raw = next(tmp.glob("*.webm"))
first = offsets[0]
out = HERE.parent / "out" / "followthrough-agent-page-demo.mp4"
inputs, filters = [], []
for i, (step, at) in enumerate(zip(steps, offsets)):
    inputs += ["-i", str(HERE / "vo" / f"{step['id']}.wav")]
    ms = int((at - first + 0.25) * 1000)
    filters.append(f"[{i + 1}:a]adelay={ms}|{ms}[a{i}]")
mix = "".join(f"[a{i}]" for i in range(len(steps))) + f"amix=inputs={len(steps)}:normalize=0[aout]"
cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{first:.2f}", "-i", str(raw), *inputs, "-filter_complex", ";".join(filters) + ";" + mix,
       "-map", "0:v", "-map", "[aout]", "-t", f"{end - first:.2f}", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-crf", "20", "-c:a", "aac", "-b:a", "128k", str(out)]
subprocess.run(cmd, check=True)
shutil.rmtree(tmp, ignore_errors=True)
print(f"wrote {out} ({end - first:.0f} s)")

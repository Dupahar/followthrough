"""Build the Followthrough launch video as OpenMotion-contract scenes.

    python video/launch/build_scenes.py        (after capture.py; from the repository root)

Each scene is one self-contained HTML document with one paused GSAP timeline
on window.__SCENE_TIMELINE__, so it can be rendered by seeking (render.py) or
opened in OpenMotion. Every product shot is a real screenshot captured while
driving the real app (capture.py); the cursor and taps land on the recorded
click points. Writes docs/launch-video/scenes/NN.html and scenes.json.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
META = json.loads((ROOT / "build" / "launch-video" / "shots" / "meta.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs" / "launch-video" / "scenes"
OUT.mkdir(parents=True, exist_ok=True)
P = META["points"]

KD = 0.84375  # desktop: display px per CSS px (1280 -> 1080 wide)
KP = 0.8462  # phone: 390 -> 330 wide
CHROME = 46

LOGO = (
    '<svg viewBox="0 0 64 64" width="100%" height="100%"><rect x="9" y="9" width="46" height="46" rx="13" fill="#0B1220"/>'
    '<rect x="5" y="5" width="46" height="46" rx="13" fill="#1B64BE" stroke="#0B1220" stroke-width="4"/>'
    '<path d="M17 29l8 8 15-17" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
CURSOR = (
    '<svg viewBox="0 0 24 24" width="44" height="44"><path d="M4.037 4.688a.495.495 0 0 1 .651-.651l16 6.5a.5.5 0 0 1-.063.947'
    "l-6.124 1.58a2 2 0 0 0-1.438 1.435l-1.579 6.126a.5.5 0 0 1-.947.063z\" "
    'fill="#0B1220" stroke="#F5F1E8" stroke-width="1.6" stroke-linejoin="round"/></svg>'
)
ICON = {
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "eye-off": '<path d="M3 3l18 18M10.6 5.1A10 10 0 0112 5c6.4 0 10 7 10 7a17 17 0 01-3.1 3.9M6.6 6.6C3.9 8.4 2 12 2 12s3.6 7 10 7a9.7 9.7 0 005.4-1.6M9.9 9.9a3 3 0 004.2 4.2"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    "code": '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0116 0"/>',
    "x": '<path d="M18 6 6 18M6 6l12 12"/>',
}


def icon(name: str, size: int, color: str = "currentColor", sw: float = 2.4) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="{sw}" '
        f'stroke-linecap="round" stroke-linejoin="round">{ICON[name]}</svg>'
    )


BASE_CSS = """{{FONTS_CSS}}
*,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
html,body{width:100%;height:100%;overflow:hidden;background:#000}
:root{--ink:#0B1220;--paper:#F5F1E8;--blue:#1B64BE;--sky:#A8D4FF;--coral:#F2603C;--mint:#7BE0A8}
.frame{position:relative;width:{{W}}px;height:{{H}}px;overflow:hidden;font-family:'Body','Nirmala UI',sans-serif;-webkit-font-smoothing:antialiased}
.frame.paper{background:var(--paper);color:var(--ink)}
.frame.ink{background:var(--ink);color:var(--paper)}
.dots{position:absolute;left:-140px;top:-140px;width:2200px;height:1360px;background-image:radial-gradient(circle,currentColor 2.2px,transparent 2.8px);background-size:44px 44px;opacity:.1}
.abs{position:absolute}
.kicker{position:absolute;left:120px;top:150px;font-family:'Mono';font-weight:500;font-size:22px;letter-spacing:.14em;text-transform:uppercase;display:flex;align-items:center;gap:14px;white-space:nowrap}
.kicker i{width:14px;height:14px;background:var(--coral);display:block;border-radius:3px}
.h{position:absolute;left:120px;top:206px;font-family:'Display';font-weight:900;font-size:86px;line-height:1.04;letter-spacing:-.025em}
.h .ln{display:block}
.sub{position:absolute;left:120px;font-family:'Body';font-weight:400;font-size:33px;line-height:1.34;width:560px}
.ink .sub{font-weight:300}
.hl{position:relative;display:inline-block;padding:0 .1em;margin:0 -.03em}
.hl .bg{position:absolute;left:0;right:0;top:.1em;bottom:.04em;background:var(--sky);transform-origin:0 50%;border-radius:8px}
.hl .tx{position:relative}
.tag{position:absolute;right:56px;bottom:40px;font-family:'Mono';font-weight:500;font-size:18px;letter-spacing:.12em;text-transform:uppercase;display:flex;gap:10px;align-items:center;opacity:.75}
.tag b{width:10px;height:10px;border-radius:50%;background:var(--coral);display:block}
.phone{position:absolute;padding:14px;border-radius:58px;background:var(--ink);box-shadow:16px 18px 0 rgba(11,18,32,.16)}
.ink .phone{background:#050912;box-shadow:0 0 0 3px rgba(245,241,232,.22),16px 18px 0 rgba(0,0,0,.4)}
.screen{position:relative;overflow:hidden;border-radius:44px;background:#fff}
.st{position:absolute;left:0;top:0;opacity:0}
.sticker{position:absolute;border:3px solid var(--ink);border-radius:24px;box-shadow:12px 12px 0 var(--ink)}
.ink .sticker{border-color:var(--paper);box-shadow:12px 12px 0 rgba(0,0,0,.5)}
.browser{position:absolute;border-radius:18px;overflow:hidden;background:#fff;border:3px solid var(--ink);box-shadow:16px 18px 0 var(--ink)}
.ink .browser{border-color:var(--paper);box-shadow:16px 18px 0 rgba(0,0,0,.5)}
.chrome{height:46px;background:var(--ink);display:flex;align-items:center;gap:9px;padding:0 18px}
.chrome .d{width:12px;height:12px;border-radius:50%;background:rgba(245,241,232,.32)}
.chrome .url{margin-left:14px;font-family:'Mono';font-weight:500;font-size:17px;color:rgba(245,241,232,.85);background:rgba(245,241,232,.1);padding:5px 14px;border-radius:8px}
.view{position:relative;overflow:hidden}
.touch{position:absolute;width:48px;height:48px;margin:-24px 0 0 -24px;border-radius:50%;background:rgba(11,18,32,.42);opacity:0;z-index:30}
.ring{position:absolute;width:70px;height:70px;margin:-35px 0 0 -35px;border-radius:50%;border:5px solid var(--coral);opacity:0;z-index:31}
.cursor{position:absolute;left:0;top:0;width:44px;height:44px;margin:-4px 0 0 -6px;z-index:40;opacity:0}
.box{position:absolute;border:5px solid var(--coral);border-radius:12px;opacity:0;z-index:25}
.mono{font-family:'Mono';font-weight:500;letter-spacing:.1em;text-transform:uppercase}
"""

HELPERS = r"""
const tl = gsap.timeline({ paused: true });
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const sfx = (kind, t) => (window.__SFX = window.__SFX || []).push([kind, t]);
function mk(parent, cls, css) { const d = document.createElement('div'); d.className = cls; Object.assign(d.style, css || {}); parent.appendChild(d); return d; }
// switch a stack of real screenshots: only `id` visible from time t
function show(id, t) {
  const el = document.getElementById(id);
  el.parentElement.querySelectorAll(':scope > .st').forEach(g => tl.set(g, { opacity: g === el ? 1 : 0 }, t));
}
// finger tap inside a phone screen (screen-space px)
function tap(screen, x, y, t) {
  sfx('tap', t);
  const d = mk(screen, 'touch', { left: x + 'px', top: y + 'px' }), r = mk(screen, 'ring', { left: x + 'px', top: y + 'px' });
  gsap.set(d, { opacity: 0, scale: 1.6 }); gsap.set(r, { opacity: 0, scale: 0.3 });
  tl.to(d, { keyframes: [{ opacity: 1, scale: 1, duration: 0.22, ease: 'power2.out' }, { opacity: 1, duration: 0.12 }, { opacity: 0, duration: 0.3, ease: 'power2.in' }] }, t - 0.24);
  tl.to(r, { keyframes: [{ opacity: 0.95, scale: 0.4, duration: 0.04, ease: 'none' }, { opacity: 0, scale: 1.5, duration: 0.6, ease: 'expo.out' }] }, t);
}
// desktop cursor in frame space
let cx = null, cy = null, cfirst = true;
function cursorTo(x, y, t, dur) {
  const c = $('#cursor');
  if (cfirst) { tl.fromTo(c, { x: x + 260, y: y + 220, opacity: 0 }, { x, y, opacity: 1, duration: dur, ease: 'power3.out' }, t); cfirst = false; }
  else tl.fromTo(c, { x: cx, y: cy }, { x, y, duration: dur, ease: 'power2.inOut', immediateRender: false }, t);
  cx = x; cy = y;
}
function click(t) {
  sfx('click', t);
  const r = mk($('.frame'), 'ring', { left: cx + 'px', top: cy + 'px' });
  tl.fromTo('#cursor', { scale: 1 }, { scale: 0.8, duration: 0.09, ease: 'power2.in', immediateRender: false, transformOrigin: '10% 10%' }, t);
  tl.fromTo('#cursor', { scale: 0.8 }, { scale: 1, duration: 0.22, ease: 'back.out(2)', immediateRender: false }, t + 0.09);
  gsap.set(r, { opacity: 0, scale: 0.3 });
  tl.to(r, { keyframes: [{ opacity: 0.95, scale: 0.4, duration: 0.04, ease: 'none' }, { opacity: 0, scale: 1.4, duration: 0.6, ease: 'expo.out' }] }, t);
}
// highlighter sweep behind a phrase; on dark scenes the words flip to ink as the marker arrives
function sweep(sel, t) {
  tl.fromTo(sel + ' .bg', { scaleX: 0 }, { scaleX: 1, duration: 0.55, ease: 'power3.out' }, t);
  if ($('.frame.ink')) tl.fromTo(sel + ' .tx', { color: '#F5F1E8' }, { color: '#0B1220', duration: 0.25, ease: 'power1.out' }, t + 0.12);
}
// standard entrance for kicker, headline lines and sub
function enter(t) {
  if ($('.kicker')) tl.fromTo('.kicker', { x: -40, opacity: 0 }, { x: 0, opacity: 1, duration: 0.5, ease: 'power3.out' }, t);
  tl.fromTo('.h .ln', { yPercent: 70, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.7, ease: 'power4.out', stagger: 0.11 }, t + 0.12);
  if ($('.hl')) sweep('.h .hl', t + 0.75);
  if ($('.sub')) tl.fromTo('.sub', { y: 24, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: 'power3.out' }, t + 0.95);
  if ($('.tag')) tl.fromTo('.tag', { opacity: 0 }, { opacity: 0.75, duration: 0.5 }, t + 0.6);
  tl.fromTo('.dots', { x: 0, y: 0 }, { x: 44, y: 22, duration: D, ease: 'none' }, 0);
}
// a device slides in, settles with a slight tilt, then keeps drifting
function device(sel, t, tilt) {
  tl.fromTo(sel, { x: 220, y: 40, rotation: tilt + 4, opacity: 0 }, { x: 0, y: 0, rotation: tilt, opacity: 1, duration: 0.95, ease: 'power4.out' }, t);
  tl.to(sel, { y: -10, duration: (D - t - 1.2) / 2, ease: 'sine.inOut', yoyo: true, repeat: 1 }, t + 0.95);
}
function boxAt(sel, t, hold) {
  tl.fromTo(sel, { opacity: 0, scale: 1.08 }, { opacity: 1, scale: 1, duration: 0.35, ease: 'back.out(2)' }, t);
  if (hold) tl.to(sel, { opacity: 0, duration: 0.3 }, t + hold);
}
function finish() { tl.to({}, { duration: Math.max(D - tl.duration(), 0.001) }); window.__SCENE_TIMELINE__ = tl; window.__SCENE_DURATION__ = D; }
"""


def hl(text: str) -> str:
    return f'<span class="hl"><span class="bg"></span><span class="tx">{text}</span></span>'


def asset(name: str) -> str:
    return "{{ASSET:assets/" + name + ".png}}"


def lines(*parts: str) -> str:
    return "".join(f'<span class="ln">{p}</span>' for p in parts)


def browser(x: int, y: int, shots: list[str], url: str, extra: str = "") -> str:
    w, h = round(1280 * KD), round(800 * KD)
    imgs = "".join(f'<img class="st" id="s-{n}" src="{asset(n)}" style="width:{w}px;height:{h}px">' for n in shots)
    return (
        f'<div class="browser" id="dev" style="left:{x}px;top:{y}px;width:{w + 6}px"><div class="chrome"><span class="d"></span>'
        f'<span class="d"></span><span class="d"></span><span class="url">{url}</span></div>'
        f'<div class="view" id="view" style="width:{w}px;height:{h}px">{imgs}{extra}</div></div>'
    )


def phone(x: int, y: int, shots: list[str]) -> str:
    w, h = round(390 * KP), round(844 * KP)
    imgs = "".join(f'<img class="st" id="s-{n}" src="{asset(n)}" style="width:{w}px;height:{h}px">' for n in shots)
    return f'<div class="phone" id="dev" style="left:{x}px;top:{y}px"><div class="screen" id="screen" style="width:{w}px;height:{h}px">{imgs}</div></div>'


def desk_pt(bx: int, by: int, name: str) -> tuple[float, float]:
    """A recorded click point, in frame pixels, for a browser placed at (bx, by)."""
    px, py = P[name]
    return round(bx + 3 + px * KD, 1), round(by + 3 + CHROME + py * KD, 1)


def phone_pt(name: str) -> tuple[float, float]:
    px, py = P[name]
    return round(px * KP, 1), round(py * KP, 1)


TAG = '<div class="tag"><b></b>Real product · synthetic data</div>'
SCENES: list[tuple[str, float, str, str, str, str]] = []


def scene(name: str, dur: float, theme: str, css: str, body: str, js: str) -> None:
    SCENES.append((name, dur, theme, css, body, js))


# ------------------------------------------------------------------ 01 hook
scene(
    "Hook: 56% never got the next test", 7, "paper",
    """.big{position:absolute;left:112px;top:250px;font-family:'Display';font-weight:900;font-size:390px;line-height:.86;letter-spacing:-.05em;color:var(--coral)}
.say{position:absolute;left:1100px;top:300px;width:720px;font-family:'Display';font-weight:600;font-size:66px;line-height:1.1;letter-spacing:-.02em}
.src{position:absolute;left:120px;bottom:70px;font-size:19px;opacity:.7}
.people{position:absolute;left:1104px;top:640px;display:grid;grid-template-columns:repeat(20,26px);gap:11px}
.people i{width:26px;height:26px;border-radius:50%;background:var(--blue);display:block}""",
    f"""<div class="kicker"><i></i>One TB programme · Bihar, India</div>
<div class="big"><span id="n">0</span>%</div>
<div class="say"><span class="w">of people with suspected TB</span> {hl("never got the next test.")}</div>
<div class="people">{"".join("<i></i>" for _ in range(100))}</div>
<div class="mono src">Source: published programme study · 55.9% of presumptive TB patients were not tested</div>""",
    """tl.fromTo('.kicker', { x: -40, opacity: 0 }, { x: 0, opacity: 1, duration: 0.5, ease: 'power3.out' }, 0.1);
tl.fromTo('.dots', { x: 0, y: 0 }, { x: 44, y: 22, duration: D, ease: 'none' }, 0);
tl.fromTo('.big', { scale: 0.86, opacity: 0, transformOrigin: '0 100%' }, { scale: 1, opacity: 1, duration: 0.7, ease: 'power4.out' }, 0.25);
const c = { v: 0 }; sfx('count', 0.45);
tl.to(c, { v: 56, duration: 1.9, ease: 'power2.out', onUpdate: () => { $('#n').textContent = Math.round(c.v); } }, 0.45);
tl.fromTo('.say', { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.7, ease: 'power3.out' }, 1.3);
sweep('.say .hl', 2.5);
const dots = $$('.people i'); const order = dots.map((_, i) => (i * 37 + 11) % 100);
tl.fromTo(dots, { scale: 0, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.3, ease: 'back.out(2)', stagger: { each: 0.008, from: 'start' } }, 1.7);
order.slice(0, 56).forEach((idx, k) => tl.to(dots[idx], { backgroundColor: 'rgba(242,96,60,0)', boxShadow: 'inset 0 0 0 3px #F2603C', scale: 0.78, duration: 0.3, ease: 'power2.out' }, 3.0 + k * 0.035));
tl.fromTo('.src', { opacity: 0 }, { opacity: 0.7, duration: 0.6 }, 4.6);""",
)

# ------------------------------------------------------------------ 02 problem
scene(
    "Problem: nobody owns the next step", 8, "ink",
    """.h{top:150px;font-size:104px}
.card{width:480px;padding:38px 40px 42px;color:var(--ink)}
.card b{display:block;font-family:'Display';font-weight:900;font-size:60px;letter-spacing:-.02em;line-height:1.02}
.card span{display:block;font-size:29px;line-height:1.3;margin-top:14px}
.card em{font-style:normal;display:block;font-size:17px;margin-bottom:18px;opacity:.75}""",
    f"""<div class="h">{lines("An AI flag is the first step.", "Then people get " + hl("lost."))}</div>
<div class="sticker card" id="c1" style="left:130px;top:520px;background:var(--coral)"><em class="mono">Why · 01</em><b>No owner</b><span>for the next step.</span></div>
<div class="sticker card" id="c2" style="left:720px;top:560px;background:var(--sky)"><em class="mono">Why · 02</em><b>No deadline</b><span>to do it by.</span></div>
<div class="sticker card" id="c3" style="left:1310px;top:510px;background:var(--paper)"><em class="mono">Why · 03</em><b>Nobody notices</b><span>when it slips.</span></div>""",
    """enter(0.1);
[['#c1', -3.5, 1.5], ['#c2', 2, 2.15], ['#c3', -2, 2.8]].forEach(([s, rot, t]) => {
  sfx('pop', t + 0.1);
  tl.fromTo(s, { y: 420, rotation: rot * 4, opacity: 0 }, { y: 0, rotation: rot, opacity: 1, duration: 0.8, ease: 'back.out(1.4)' }, t);
  tl.to(s, { y: -12, rotation: rot + 0.8, duration: (D - t - 1) / 2, ease: 'sine.inOut', yoyo: true, repeat: 1 }, t + 0.8);
});""",
)

# ------------------------------------------------------------------ 03 reveal
TRACK = ["Flagged", "Referred", "Sample collected", "Confirmed", "Treatment started"]
track_html = "".join(f'<div class="tk"><i></i><span>{s}</span></div>' for s in TRACK)
TRACK_CSS = """.track{position:absolute;display:flex}
.tk{position:relative;text-align:center;font-family:'Mono';font-weight:500;font-size:19px;letter-spacing:.06em;text-transform:uppercase}
.tk i{display:block;width:34px;height:34px;border-radius:50%;margin:0 auto 16px;border:4px solid currentColor;background:transparent;position:relative;z-index:2}
.tk::before{content:'';position:absolute;top:15px;right:50%;width:100%;height:4px;background:currentColor;opacity:.25}
.tk:first-child::before{display:none}
.tk .fill{position:absolute;top:15px;right:50%;width:100%;height:4px;background:var(--blue);transform-origin:0 50%;z-index:1}"""
scene(
    "Reveal: Followthrough", 6, "paper",
    TRACK_CSS + """.logo{position:absolute;left:120px;top:250px;width:150px;height:150px}
.word{position:absolute;left:300px;top:252px;font-family:'Display';font-weight:900;font-size:148px;letter-spacing:-.04em;line-height:1}
.say{position:absolute;left:124px;top:470px;font-family:'Display';font-weight:600;font-size:58px;letter-spacing:-.02em;line-height:1.14;width:1150px}
.track{left:120px;top:800px}.tk{width:232px}""",
    f"""<div class="kicker" style="top:176px"><i></i>Introducing</div>
<div class="logo">{LOGO}</div><div class="word">Followthrough</div>
<div class="say">From an AI flag to treatment, {hl("with nobody lost in between.")}</div>
<div class="track">{track_html}</div>
{phone(1540, 150, ["phone-tasks"])}""",
    """sfx('reveal', 0.25);
tl.fromTo('.dots', { x: 0, y: 0 }, { x: 44, y: 22, duration: D, ease: 'none' }, 0);
tl.fromTo('.kicker', { x: -40, opacity: 0 }, { x: 0, opacity: 1, duration: 0.5, ease: 'power3.out' }, 0.1);
tl.fromTo('.logo', { scale: 0, rotation: -40 }, { scale: 1, rotation: 0, duration: 0.8, ease: 'back.out(1.8)' }, 0.25);
tl.fromTo('.word', { x: -60, opacity: 0 }, { x: 0, opacity: 1, duration: 0.8, ease: 'power4.out' }, 0.45);
tl.fromTo('.say', { y: 36, opacity: 0 }, { y: 0, opacity: 1, duration: 0.7, ease: 'power3.out' }, 1.1);
sweep('.say .hl', 1.9);
show('s-phone-tasks', 0); device('#dev', 0.7, 5);
$$('.tk').forEach((el, i) => {
  tl.fromTo(el, { y: 30, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 2.5 + i * 0.12);
  if (i) { const f = mk(el, 'fill'); tl.fromTo(f, { scaleX: 0 }, { scaleX: 1, duration: 0.4, ease: 'power2.inOut' }, 3.2 + i * 0.4); }
  tl.to(el.querySelector('i'), { backgroundColor: i === 4 ? '#2FA36B' : '#1B64BE', borderColor: i === 4 ? '#2FA36B' : '#1B64BE', duration: 0.25 }, 3.2 + i * 0.4 + (i ? 0.3 : 0));
});""",
)

# ------------------------------------------------------------------ device scenes
BX, BY = 780, 196  # browser position for "headline left, browser right"
SUBTOP = 560


def desk_scene(name, dur, theme, n, kicker, head, sub, shots, js, extra="", url="followthrough · clinic"):
    scene(
        name, dur, theme,
        f".sub{{top:{SUBTOP}px}}",
        f"""<div class="kicker"><i></i>{n} · {kicker}</div><div class="h">{head}</div><div class="sub">{sub}</div>
{browser(BX, BY, shots, url, extra)}<div class="cursor" id="cursor">{CURSOR}</div>{TAG}""",
        "enter(0.1);\n" + js,
    )


ux, uy = desk_pt(BX, BY, "upload")
desk_scene(
    "Upload: X-ray in, read in a minute", 10, "paper", "01", "Radiographer uploads the X-ray",
    lines("X-ray in.", hl("Read in"), hl("a minute.")),
    "Find or register the person and upload the film. Unusable images come straight back for a re-take.",
    ["screen-ready", "screen-done"],
    f"""show('s-screen-ready', 0); device('#dev', 0.5, -1.2);
cursorTo({ux}, {uy}, 2.6, 1.1); click(3.9);
tl.fromTo('#busy', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.2 }}, 4.05);
tl.fromTo('#busy i', {{ rotation: 0 }}, {{ rotation: 720, duration: 2.2, ease: 'none' }}, 4.05);
tl.to('#busy', {{ opacity: 0, duration: 0.2 }}, 6.2); sfx('done', 6.3);
show('s-screen-done', 6.3); boxAt('#done', 6.6);""",
    extra=f"""<div id="busy" class="abs" style="left:{round(669 * KD)}px;top:{round(510 * KD)}px;width:{round(486 * KD)}px;height:{round(42 * KD)}px;background:#fff;display:flex;align-items:center;gap:12px;font-size:20px;color:#5b6578;opacity:0">
<i style="width:20px;height:20px;border-radius:50%;border:3px solid #cfd5df;border-top-color:#1B64BE;display:block"></i>Reading the image…</div>
<div class="box" id="done" style="left:{round(664 * KD)}px;top:{round(505 * KD)}px;width:{round(496 * KD)}px;height:{round(50 * KD)}px"></div>""",
)

# ------------------------------------------------------------------ 05 triage (native)
scene(
    "Triage: one threshold does not fit all", 8, "ink",
    """.sub{top:500px;width:640px}
.card{width:300px;padding:28px 30px 30px;color:var(--ink)}
.card em{font-style:normal;display:block;font-size:17px;opacity:.75}
.card b{display:block;font-family:'Display';font-weight:900;font-size:84px;letter-spacing:-.03em;line-height:1.05;margin-top:6px}
.meter{position:absolute;left:880px;top:700px;width:900px}
.bar{position:relative;height:26px;border-radius:13px;background:rgba(245,241,232,.16)}
.fill{position:absolute;left:0;top:0;bottom:0;border-radius:13px;background:var(--sky);width:54%}
.mark{position:absolute;top:-16px;width:6px;height:58px;border-radius:3px;background:var(--paper)}
.mlab{position:absolute;top:56px;font-size:19px;white-space:nowrap;transform:translateX(-50%)}
.who{position:absolute;left:880px;top:618px;font-family:'Display';font-weight:600;font-size:40px}
.verdict{position:absolute;left:1560px;top:606px;font-family:'Display';font-weight:900;font-size:44px;padding:8px 22px;border-radius:14px;background:var(--coral);color:var(--ink)}""",
    f"""<div class="kicker"><i></i>02 · Site-calibrated triage</div>
<div class="h">{lines("One threshold", hl("doesn't fit"), "every clinic.")}</div>
<div class="sub">Each site sets its own, per AI reader. Lower for the people AI is known to miss.</div>
<div class="sticker card" id="k1" style="left:880px;top:190px;background:var(--paper)"><em class="mono">Everyone</em><b>0.60</b></div>
<div class="sticker card" id="k2" style="left:1200px;top:230px;background:var(--sky)"><em class="mono">Aged 60+</em><b>0.45</b></div>
<div class="sticker card" id="k3" style="left:1520px;top:180px;background:var(--mint)"><em class="mono">Treated before</em><b>0.45</b></div>
<div class="who">AI score <b>0.54</b> · aged 64</div><div class="verdict" id="v">Flagged</div>
<div class="meter"><div class="bar"><div class="fill"></div><div class="mark" id="m" style="left:60%"></div><div class="mlab mono" id="ml" style="left:60%">threshold 0.60</div></div></div>""",
    """enter(0.1);
[['#k1', -3, 1.3], ['#k2', 2.5, 1.65], ['#k3', -1.5, 2.0]].forEach(([s, rot, t]) => {
  sfx('pop', t + 0.1);
  tl.fromTo(s, { y: -300, rotation: rot * 3, opacity: 0 }, { y: 0, rotation: rot, opacity: 1, duration: 0.7, ease: 'back.out(1.5)' }, t);
  tl.to(s, { y: 10, duration: (D - t - 0.9) / 2, ease: 'sine.inOut', yoyo: true, repeat: 1 }, t + 0.7);
});
tl.fromTo('.who', { opacity: 0, x: -30 }, { opacity: 1, x: 0, duration: 0.5, ease: 'power3.out' }, 3.0);
tl.fromTo('.meter', { opacity: 0 }, { opacity: 1, duration: 0.4 }, 3.1);
tl.fromTo('.fill', { scaleX: 0, transformOrigin: '0 50%' }, { scaleX: 1, duration: 0.8, ease: 'power3.out' }, 3.3);
tl.fromTo('#m', { left: '60%' }, { left: '45%', duration: 0.8, ease: 'power3.inOut' }, 4.6);
tl.fromTo('#ml', { left: '60%' }, { left: '45%', duration: 0.8, ease: 'power3.inOut', onUpdate() { $('#ml').textContent = this.progress() > 0.5 ? 'threshold 0.45' : 'threshold 0.60'; } }, 4.6);
tl.to('.fill', { backgroundColor: '#F2603C', duration: 0.3 }, 5.35); sfx('alert', 5.4);
tl.fromTo('#v', { scale: 0, rotation: -12, opacity: 0 }, { scale: 1, rotation: -3, opacity: 1, duration: 0.5, ease: 'back.out(2.2)' }, 5.4);""",
)

# ------------------------------------------------------------------ 06 doctor reads first
rx, ry = desk_pt(BX, BY, "reveal")
desk_scene(
    "Doctor: own view first, AI second", 11, "paper", "03", "The doctor reads first",
    lines("Own view", "first.", hl("AI second.")),
    "The AI result stays hidden until the doctor opens it. That choice is recorded with the read.",
    ["ai-hidden", "ai-shown"],
    f"""show('s-ai-hidden', 0); device('#dev', 0.5, -1.2);
boxAt('#hid', 2.4, 1.9);
cursorTo({rx}, {ry}, 4.2, 1.1); click(5.5);
show('s-ai-shown', 5.62); sfx('reveal2', 5.62);
tl.fromTo('#s-ai-shown', {{ clipPath: 'inset(0 0 100% 0)' }}, {{ clipPath: 'inset(0 0 0% 0)', duration: 0.7, ease: 'power3.out' }}, 5.62);
boxAt('#score', 6.8, 1.6); boxAt('#heat', 8.5);""",
    extra=f"""<div class="box" id="hid" style="left:{round(660 * KD)}px;top:{round(132 * KD)}px;width:{round(504 * KD)}px;height:{round(232 * KD)}px"></div>
<div class="box" id="score" style="left:{round(660 * KD)}px;top:{round(136 * KD)}px;width:{round(504 * KD)}px;height:{round(150 * KD)}px"></div>
<div class="box" id="heat" style="left:{round(664 * KD)}px;top:{round(364 * KD)}px;width:{round(496 * KD)}px;height:{round(432 * KD)}px"></div>""",
)

# ------------------------------------------------------------------ 07 decision
ax, ay = desk_pt(BX, BY, "agree")
desk_scene(
    "Doctor: agree, and it is referred", 8, "ink", "04", "The doctor decides",
    lines("Agree, and", "it's " + hl("referred.")),
    "Disagreeing needs a reason. Either way, the next step now has an owner and a date.",
    ["read", "referred"],
    f"""show('s-read', 0); device('#dev', 0.5, 1.2);
cursorTo({ax}, {ay}, 2.4, 1.1); click(3.7);
show('s-referred', 3.9); sfx('done', 3.95);
tl.fromTo('#s-referred', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35 }}, 3.9);
boxAt('#trk', 4.8);""",
    extra=f'<div class="box" id="trk" style="left:{round(150 * KD)}px;top:{round(292 * KD)}px;width:{round(980 * KD)}px;height:{round(96 * KD)}px"></div>',
)

# ------------------------------------------------------------------ 08 phone: tasks
PX, PY = 1330, 150
tx, ty = phone_pt("task")
scene(
    "Health worker: who is due, soonest first", 8, "paper",
    """.sub{top:520px;width:760px}.h{font-size:96px}
.chip{position:absolute;top:760px;font-family:'Display';font-weight:900;font-size:44px;padding:10px 24px;border-radius:14px;color:var(--ink)}""",
    f"""<div class="kicker"><i></i>05 · Health worker, in the field</div>
<div class="h">{lines("Who's due,", hl("soonest first."))}</div>
<div class="sub">On the phone they already carry. Lists become cards; deadlines count down.</div>
<div class="sticker chip" id="d1" style="left:120px;background:var(--sky)">Due in 24 h</div>
<div class="sticker chip" id="d2" style="left:470px;background:var(--coral)">Overdue by 2 d</div>
{phone(PX, PY, ["phone-tasks", "phone-case"])}{TAG}""",
    f"""enter(0.1); show('s-phone-tasks', 0); device('#dev', 0.5, 3);
[['#d1', -3, 1.9], ['#d2', 2.5, 2.3]].forEach(([s, rot, t]) => {{ sfx('pop', t + 0.1);
  tl.fromTo(s, {{ y: 200, rotation: rot * 4, opacity: 0 }}, {{ y: 0, rotation: rot, opacity: 1, duration: 0.6, ease: 'back.out(1.7)' }}, t); }});
tap($('#screen'), {tx}, {ty}, 3.6);
show('s-phone-case', 3.85);
tl.fromTo('#s-phone-case', {{ x: 120, opacity: 0 }}, {{ x: 0, opacity: 1, duration: 0.4, ease: 'power3.out' }}, 3.85);""",
)

# ------------------------------------------------------------------ 09 phone: record the step
sx, sy = phone_pt("step")
big_track = "".join(f'<div class="tk"><i></i><span>{s}</span></div>' for s in TRACK)
scene(
    "Health worker: one tap records the step", 9, "ink",
    TRACK_CSS + """.h{font-size:92px}.track{left:120px;top:640px;color:var(--paper)}.tk{width:216px;font-size:17px}
.tk .fill{background:var(--sky)}""",
    f"""<div class="kicker"><i></i>06 · One tap</div>
<div class="h">{lines("Record the step.", "The case " + hl("moves on."))}</div>
<div class="track">{big_track}</div>
{phone(PX + 60, PY, ["phone-step", "phone-confirmed"])}{TAG}""",
    f"""enter(0.1); show('s-phone-step', 0); device('#dev', 0.5, -3);
const tks = $$('.tk');
tks.forEach((el, i) => {{
  tl.fromTo(el, {{ y: 30, opacity: 0 }}, {{ y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }}, 1.5 + i * 0.1);
  if (i) el._f = mk(el, 'fill');
  if (i) gsap.set(el._f, {{ scaleX: 0 }});
}});
[0, 1, 2].forEach(i => {{
  if (i) tl.to(tks[i]._f, {{ scaleX: 1, duration: 0.3, ease: 'power2.inOut' }}, 2.2 + i * 0.3);
  tl.to(tks[i].querySelector('i'), {{ backgroundColor: '#A8D4FF', borderColor: '#A8D4FF', duration: 0.2 }}, 2.2 + i * 0.3 + 0.2);
}});
tap($('#screen'), {sx}, {sy}, 4.6);
show('s-phone-confirmed', 4.9); sfx('done', 4.95);
tl.fromTo('#s-phone-confirmed', {{ opacity: 0 }}, {{ opacity: 1, duration: 0.35 }}, 4.9);
tl.to(tks[3]._f, {{ scaleX: 1, duration: 0.5, ease: 'power2.inOut' }}, 5.0);
tl.to(tks[3].querySelector('i'), {{ backgroundColor: '#A8D4FF', borderColor: '#A8D4FF', scale: 1.35, duration: 0.3, ease: 'back.out(3)' }}, 5.4);
tl.to(tks[3], {{ color: '#A8D4FF', duration: 0.3 }}, 5.4);""",
)

# ------------------------------------------------------------------ 10 messages (native)
scene(
    "Messages that give nothing away", 9, "paper",
    """.sub{top:500px;width:640px}
.sms{position:absolute;width:720px;padding:30px 36px;background:#fff;font-size:33px;line-height:1.38}
.sms em{font-style:normal;display:block;font-size:17px;opacity:.6;margin-bottom:10px}
.no{position:absolute;top:806px;font-family:'Display';font-weight:900;font-size:44px;padding:8px 22px;border-radius:14px;border:3px solid var(--ink)}
.no s{position:absolute;left:10px;right:10px;top:50%;height:6px;margin-top:-3px;background:var(--coral);transform-origin:0 50%;border-radius:3px}""",
    f"""<div class="kicker"><i></i>07 · Reminders</div>
<div class="h">{lines("Messages that", "give " + hl("nothing away."))}</div>
<div class="sub">Anyone can read a phone screen. Every message is checked before it is queued.</div>
<div class="sticker sms" id="m1" style="left:1010px;top:170px"><em class="mono">Text message · English</em>Namaste Asha. This is City Health Centre. Please visit Room 4 on Monday for your follow-up appointment.</div>
<div class="sticker sms" id="m2" style="left:1090px;top:470px;background:var(--sky)"><em class="mono">Text message · Hindi</em>नमस्ते आशा। यह सिटी हेल्थ सेंटर से संदेश है। कृपया सोमवार को कमरा 4 आएँ।</div>
<div class="mono abs" id="nv" style="left:122px;top:760px;font-size:19px;opacity:.7">Never names</div><div class="no" id="n1" style="left:120px">the disease<s></s></div><div class="no" id="n2" style="left:476px">the test<s></s></div><div class="no" id="n3" style="left:742px">a result<s></s></div>""",
    """enter(0.1);
[['#m1', -1.5, 1.6], ['#m2', 1.8, 3.0]].forEach(([s, rot, t]) => {
  sfx('msg', t + 0.15);
  tl.fromTo(s, { scale: 0.6, y: 80, rotation: rot * 3, opacity: 0, transformOrigin: '0 100%' }, { scale: 1, y: 0, rotation: rot, opacity: 1, duration: 0.65, ease: 'back.out(1.6)' }, t);
  tl.to(s, { y: -8, duration: (D - t - 0.9) / 2, ease: 'sine.inOut', yoyo: true, repeat: 1 }, t + 0.65);
});
tl.fromTo('#nv', { opacity: 0 }, { opacity: 0.7, duration: 0.4 }, 4.4);
['#n1', '#n2', '#n3'].forEach((s, i) => {
  tl.fromTo(s, { y: 30, opacity: 0 }, { y: 0, opacity: 1, duration: 0.4, ease: 'power3.out' }, 4.6 + i * 0.15);
  sfx('strike', 5.5 + i * 0.3);
  tl.fromTo(s + ' s', { scaleX: 0 }, { scaleX: 1, duration: 0.3, ease: 'power3.out' }, 5.5 + i * 0.3);
  tl.to(s, { opacity: 0.55, duration: 0.3 }, 5.7 + i * 0.3);
});""",
)

# ------------------------------------------------------------------ 11 escalation
scene(
    "Escalation: missed deadlines get louder", 10, "ink",
    """.h{font-size:92px}
.step{width:310px;padding:26px 28px;color:var(--ink);background:var(--paper)}
.step em{font-style:normal;display:block;font-size:16px;opacity:.7}
.step b{display:block;font-family:'Display';font-weight:900;font-size:40px;letter-spacing:-.02em;line-height:1.08;margin-top:8px}
.step span{display:block;font-size:24px;margin-top:8px}
.arr{position:absolute;top:650px;width:46px;height:8px;background:var(--coral);border-radius:4px;transform-origin:0 50%}
.re{position:absolute;left:120px;top:850px;font-family:'Display';font-weight:900;font-size:46px;padding:8px 24px;border-radius:14px;background:var(--mint);color:var(--ink)}""",
    f"""<div class="kicker"><i></i>08 · Nobody slips away quietly</div>
<div class="h">{lines("Missed deadlines", hl("get louder."))}</div>
<div class="sticker step" id="e1" style="left:120px;top:560px"><em class="mono">Deadline missed</em><b>Health worker</b><span>owns the step</span></div>
<div class="arr" id="a1" style="left:442px"></div>
<div class="sticker step" id="e2" style="left:500px;top:560px"><em class="mono">Escalated</em><b>Supervisor</b><span>new deadline</span></div>
<div class="arr" id="a2" style="left:822px"></div>
<div class="sticker step" id="e3" style="left:880px;top:560px;background:var(--coral)"><em class="mono">Missed again</em><b>Programme officer</b><span>marked lost</span></div>
<div class="re" id="re">Reopened exactly where it stopped</div>
{browser(1180, 110, ["lost"], "followthrough · case #31", f'<div class="box" id="lb" style="left:{round(140 * KD)}px;top:{round(312 * KD)}px;width:{round(210 * KD)}px;height:{round(80 * KD)}px"></div>')}{TAG}""",
    """enter(0.1); show('s-lost', 0);
[['#e1', 1.5], ['#e2', 2.6], ['#e3', 3.7]].forEach(([s, t], i) => {
  sfx(i === 2 ? 'alert' : 'pop', t + 0.1);
  tl.fromTo(s, { y: 200, rotation: (i - 1) * 6, opacity: 0 }, { y: 0, rotation: (i - 1) * 1.5, opacity: 1, duration: 0.6, ease: 'back.out(1.6)' }, t);
});
tl.fromTo('#a1', { scaleX: 0 }, { scaleX: 1, duration: 0.3, ease: 'power3.out' }, 2.35);
tl.fromTo('#a2', { scaleX: 0 }, { scaleX: 1, duration: 0.3, ease: 'power3.out' }, 3.45);
tl.fromTo('#dev', { x: 700, rotation: 6, opacity: 0, scale: 0.62, transformOrigin: '0 0' }, { x: 0, rotation: 1.5, opacity: 1, scale: 0.62, duration: 0.9, ease: 'power4.out' }, 4.7);
boxAt('#lb', 5.8);
sfx('done', 7.0);
tl.fromTo('#re', { scale: 0, rotation: 6, opacity: 0, transformOrigin: '0 50%' }, { scale: 1, rotation: -2, opacity: 1, duration: 0.55, ease: 'back.out(2)' }, 7.0);""",
)

# ------------------------------------------------------------------ 12 dashboard, 13 calibration (big browser)
BX2, BY2 = 700, 250


def wide_scene(name, dur, theme, n, kicker, head, sub, shot, box, url):
    x, y, w, h = box
    scene(
        name, dur, theme,
        ".h{font-size:80px}.sub{top:520px;width:500px;font-size:31px}",
        f"""<div class="kicker"><i></i>{n} · {kicker}</div><div class="h">{head}</div><div class="sub">{sub}</div>
{browser(BX2, BY2 - 60, [shot], url, f'<div class="box" id="bx" style="left:{round(x * KD)}px;top:{round(y * KD)}px;width:{round(w * KD)}px;height:{round(h * KD)}px"></div>')}{TAG}""",
        f"enter(0.1); show('s-{shot}', 0); device('#dev', 0.5, {'-1.2' if theme == 'paper' else '1.2'}); boxAt('#bx', 3.4); sfx('pop', 3.4);",
    )


wide_scene(
    "Dashboard: see where people drop off", 9, "paper", "09", "Programme officer",
    lines("See where", "people", hl("drop off.")),
    "From flagged to treatment started, clinic by clinic. And who is past deadline right now.",
    "dashboard", (104, 330, 1072, 330), "followthrough · dashboard",
)
wide_scene(
    "Calibration: thresholds from your own data", 9, "ink", "10", "Works with any AI reader",
    lines("Thresholds", "from " + hl("your"), hl("own data.")),
    "Sensitivity and specificity with 95% confidence intervals, checked against the WHO targets.",
    "calibration", (402, 182, 760, 72), "followthrough · site settings",
)

# ------------------------------------------------------------------ 14 trust
rows = [
    ("eye-off", "The doctor reads before seeing the AI", "Judgement stays with the clinician."),
    ("user", "Every step has an owner and a deadline", "From the flag to the first dose."),
    ("list", "Every change in an audit trail", "Reads, hand-offs, escalations, messages."),
    ("code", "Open source, for any AI reader", "MIT licence. Bring a TB-validated reader."),
]
scene(
    "Trust: the AI never decides alone", 8, "paper",
    """.h{top:230px;font-size:100px}
.row{position:absolute;left:1010px;display:flex;gap:26px;align-items:center;width:800px}
.row .ic{width:76px;height:76px;border-radius:20px;background:var(--ink);color:var(--paper);display:grid;place-items:center;flex:none;box-shadow:7px 7px 0 var(--blue)}
.row b{display:block;font-family:'Display';font-weight:900;font-size:36px;letter-spacing:-.015em;line-height:1.1}
.row span{display:block;font-size:25px;margin-top:5px;opacity:.8}""",
    f"""<div class="kicker" style="top:172px"><i></i>How it is built</div>
<div class="h">{lines("The AI", "never decides", hl("alone."))}</div>
<div class="sub" style="top:640px;width:700px">Decision support, by design: a person owns every decision and every step.</div>
{"".join(f'<div class="row" style="top:{215 + i * 170}px"><div class="ic">{icon(ic, 38)}</div><div><b>{t}</b><span>{s}</span></div></div>' for i, (ic, t, s) in enumerate(rows))}""",
    """enter(0.1);
$$('.row').forEach((el, i) => {
  sfx('pop', 1.6 + i * 0.45);
  tl.fromTo(el, { x: 120, opacity: 0 }, { x: 0, opacity: 1, duration: 0.6, ease: 'power4.out' }, 1.5 + i * 0.45);
  tl.fromTo(el.querySelector('.ic'), { scale: 0, rotation: -30 }, { scale: 1, rotation: 0, duration: 0.5, ease: 'back.out(2.2)' }, 1.6 + i * 0.45);
});""",
)

# ------------------------------------------------------------------ 15 close
scene(
    "Close: nobody lost in between", 8, "ink",
    TRACK_CSS + """.logo{position:absolute;left:120px;top:176px;width:92px;height:92px}
.word{position:absolute;left:236px;top:184px;font-family:'Display';font-weight:900;font-size:76px;letter-spacing:-.03em;line-height:1}
.h{top:330px;font-size:124px}
.track{left:120px;top:650px;color:var(--paper)}.tk{width:250px}.tk .fill{background:var(--sky)}
.cta{position:absolute;left:120px;top:830px;font-family:'Display';font-weight:900;font-size:36px;padding:16px 30px;border-radius:16px;background:var(--sky);color:var(--ink);box-shadow:8px 8px 0 rgba(0,0,0,.5)}
.fine{position:absolute;left:120px;bottom:54px;font-size:18px;opacity:.6}""",
    f"""<div class="logo">{LOGO}</div><div class="word">Followthrough</div>
<div class="h">{lines("Nobody lost", hl("in between."))}</div>
<div class="track">{track_html}</div>
<div class="cta">github.com/Dupahar/followthrough</div>
<div class="mono fine">Prototype · synthetic data · decision support only, not for clinical use</div>
{phone(1500, 130, ["phone-confirmed"])}""",
    """tl.fromTo('.dots', { x: 0, y: 0 }, { x: 44, y: 22, duration: D, ease: 'none' }, 0);
tl.fromTo('.logo', { scale: 0, rotation: -40 }, { scale: 1, rotation: 0, duration: 0.7, ease: 'back.out(1.8)' }, 0.15);
tl.fromTo('.word', { x: -40, opacity: 0 }, { x: 0, opacity: 1, duration: 0.6, ease: 'power4.out' }, 0.3);
tl.fromTo('.h .ln', { yPercent: 70, opacity: 0 }, { yPercent: 0, opacity: 1, duration: 0.7, ease: 'power4.out', stagger: 0.12 }, 0.55);
sweep('.h .hl', 1.3);
show('s-phone-confirmed', 0); device('#dev', 0.6, 5);
const tks = $$('.tk');
tks.forEach((el, i) => {
  tl.fromTo(el, { y: 30, opacity: 0 }, { y: 0, opacity: 1, duration: 0.45, ease: 'power3.out' }, 1.7 + i * 0.1);
  const at = 2.4 + i * 0.42, last = i === 4;
  if (i) { const f = mk(el, 'fill'); tl.fromTo(f, { scaleX: 0 }, { scaleX: 1, duration: 0.36, ease: 'power2.inOut' }, at); }
  tl.to(el.querySelector('i'), { backgroundColor: last ? '#7BE0A8' : '#A8D4FF', borderColor: last ? '#7BE0A8' : '#A8D4FF', scale: last ? 1.4 : 1, duration: 0.25, ease: 'back.out(3)' }, at + (i ? 0.28 : 0));
  if (last) { tl.to(el, { color: '#7BE0A8', duration: 0.25 }, at + 0.28); sfx('win', at + 0.28); }
});
tl.fromTo('.cta', { y: 40, opacity: 0, rotation: -3 }, { y: 0, opacity: 1, rotation: -1.5, duration: 0.6, ease: 'back.out(1.8)' }, 4.6);
tl.fromTo('.fine', { opacity: 0 }, { opacity: 0.6, duration: 0.6 }, 5.2);""",
)


def main() -> None:
    index = []
    for i, (name, dur, theme, css, body, js) in enumerate(SCENES, 1):
        html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{i:02d} · {name}</title>
<style>{BASE_CSS}{css}</style></head>
<body><div class="frame {theme}" data-om-id="scene-{i:02d}"><div class="dots"></div>
{body}
</div>
{{{{GSAP}}}}
<script>
const D = {dur};
{HELPERS}
{js}
finish();
</script></body></html>
"""
        (OUT / f"{i:02d}.html").write_text(html, encoding="utf-8", newline="\n")
        index.append({"file": f"{i:02d}.html", "name": name, "durationSec": dur})
    (OUT / "scenes.json").write_text(json.dumps(index, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(index)} scenes, {sum(s['durationSec'] for s in index)} s -> {OUT}")


if __name__ == "__main__":
    main()

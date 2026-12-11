"""Original background music for the Followthrough launch video, synthesised here (no third-party licence applies).

Adapted from the composer written for the EcoTrace launch video: the same small synthesiser, transposed down a
minor third (A major: A - E - F#m - D) with its own arpeggio and a section map fitted to this video's scenes.
120 BPM; a bar starts exactly at the brand reveal (15.0 s) and near every section change.

    python video/launch/compose.py <out.wav> [total_seconds]      (needs numpy and scipy)
"""
import sys

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, fftconvolve, sosfilt

SR = 44100
TOTAL = float(sys.argv[2]) if len(sys.argv) > 2 else 128.0
N = int(TOTAL * SR) + SR
BEAT = 0.5                    # 120 BPM
BAR = 4 * BEAT
GRID0 = -1.0                  # bars start at odd seconds: ..., 13, 15 (reveal), 17, ...
rng = np.random.default_rng(23)
TRANSPOSE = -3                # semitones: C major -> A major


def mf(m):
    return 440.0 * 2 ** ((m + TRANSPOSE - 69) / 12)


def lp(x, hz, order=2):
    return sosfilt(butter(order, hz, "low", fs=SR, output="sos"), x)


def hp(x, hz, order=2):
    return sosfilt(butter(order, hz, "high", fs=SR, output="sos"), x)


def bp(x, lo, hi):
    return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), x)


def add(buf, sig, t):
    i = int(round(t * SR))
    if i >= len(buf) or i + len(sig) <= 0:
        return
    s0 = max(0, -i)
    j = min(len(buf), i + len(sig))
    buf[max(i, 0):j] += sig[s0:s0 + j - max(i, 0)]


def env(n, a, r, sustain_to=None):
    e = np.ones(n)
    na, nr = int(a * SR), int(r * SR)
    if na: e[:na] = np.linspace(0, 1, na)
    if nr: e[-nr:] *= np.linspace(1, 0, nr)
    return e


def saw(f, n, detune=0.0):
    t = np.arange(n) / SR
    ph = (f * (1 + detune) * t + rng.random()) % 1.0
    return 2 * ph - 1


# ------------------------------------------------------------------ harmony
# main: C - G - Am - F (I V vi IV); intro: Am - F - C - G
VOICE = {"C": [48, 55, 60, 64, 67, 71, 74], "G": [43, 55, 59, 62, 67, 69, 74], "Am": [45, 57, 60, 64, 67, 69, 72],
         "F": [41, 57, 60, 64, 65, 69, 72]}
ARP = {"C": [72, 76, 79, 83], "G": [71, 74, 79, 81], "Am": [69, 72, 76, 79], "F": [69, 72, 76, 77]}
MAIN, INTRO = ["C", "G", "Am", "F"], ["Am", "F", "C", "G"]

# section map by bar start time: (until, chords, layers)
SECTIONS = [
    (15.0, INTRO, {"pad": 0.55, "cut": 900}),                                                      # hook + problem
    (31.0, MAIN, {"pad": 0.8, "cut": 2600, "kick": 1, "hat": 0.6, "bass": 1}),                     # reveal + upload
    (75.0, MAIN, {"pad": 0.8, "cut": 3200, "kick": 1, "hat": 1, "clap": 1, "bass": 1, "arp": 1}),   # triage -> one tap
    (95.0, MAIN, {"pad": 0.85, "cut": 3600, "kick": 1, "hat": 1, "clap": 1, "bass": 1, "arp": 1, "lead": 1}),  # messages, escalation
    (113.0, MAIN, {"pad": 0.8, "cut": 3000, "kick": 1, "hat": 0.8, "clap": 1, "bass": 1}),         # dashboard, calibration
    (121.0, MAIN, {"pad": 0.9, "cut": 1800, "arp": 0.8}),                                          # trust: breakdown
    (TOTAL + 2, MAIN, {"pad": 0.9, "cut": 3800, "kick": 1, "hat": 1, "clap": 1, "bass": 1, "arp": 1, "lead": 1}),  # close
]

pad = np.zeros(N); bass = np.zeros(N); arp = np.zeros(N); drums = np.zeros(N); lead = np.zeros(N); fx = np.zeros(N)
kicks = []

bar_t = GRID0
start = None
while bar_t < TOTAL:
    sec_start = 0.0
    for until, chords, L in SECTIONS:
        if bar_t < until:
            break
        sec_start = until
    idx = int(round((bar_t - GRID0) / BAR))
    ch = chords[idx % 4]
    # pad: detuned saws, slow attack, filtered per section
    n = int((BAR + 0.6) * SR)
    voice = np.zeros(n)
    for m in VOICE[ch][1:]:
        for d in (-0.004, 0.0, 0.0045):
            voice += saw(mf(m), n, d)
    voice = lp(voice, L["cut"]) * env(n, 0.35, 0.6) * 0.035 * L["pad"]
    add(pad, voice, bar_t)
    # bass: root on 8ths, rounded tone
    if L.get("bass"):
        root = VOICE[ch][0] - 12 if VOICE[ch][0] >= 45 else VOICE[ch][0]
        for k in range(8):
            nn = int(0.24 * SR)
            t = np.arange(nn) / SR
            f = mf(root + (12 if k in (3, 7) else 0))
            s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * lp(saw(f, nn), 900)
            add(bass, s * np.exp(-t * 6) * env(nn, 0.004, 0.03) * 0.17, bar_t + k * BEAT / 2)
    # drums
    for b in range(4):
        tb = bar_t + b * BEAT
        if L.get("kick"):
            nn = int(0.4 * SR); t = np.arange(nn) / SR
            f = 46 + 95 * np.exp(-t * 32)
            k = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8.5)
            k[:int(0.003 * SR)] += rng.normal(0, 0.4, int(0.003 * SR))
            add(drums, k * 0.36, tb); kicks.append(tb)
        if L.get("clap") and b in (1, 3):
            nn = int(0.25 * SR); t = np.arange(nn) / SR
            nz = bp(rng.normal(0, 1, nn), 900, 3200)
            e = np.exp(-t * 22) + 0.6 * np.exp(-np.maximum(t - 0.012, 0) * 40) * (t > 0.012)
            add(drums, nz * e * 0.11, tb)
        if L.get("hat"):
            for off, amp in ((0.0, 0.5), (BEAT / 2, 1.0)):
                nn = int(0.06 * SR); t = np.arange(nn) / SR
                add(drums, hp(rng.normal(0, 1, nn), 7500) * np.exp(-t * 70) * 0.085 * amp * L["hat"], tb + off)
    # arp: 8th-note pluck over chord tones, the recurring hook
    if L.get("arp"):
        pat = [0, 1, 2, 3, 2, 3, 1, 2]
        for k, p in enumerate(pat):
            nn = int(0.45 * SR); t = np.arange(nn) / SR
            f = mf(ARP[ch][p])
            s = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t) + 0.08 * np.sin(6 * np.pi * f * t)) * np.exp(-t * 9)
            add(arp, s * env(nn, 0.002, 0.05) * 0.095 * L["arp"], bar_t + k * BEAT / 2)
    # lead: a simple 2-bar motif on top (only in the fullest sections)
    if L.get("lead") and idx % 2 == 0:
        motif = {"C": [(0, 79, 1.0), (1.0, 76, 0.5), (1.5, 79, 0.5), (2.0, 83, 1.5)],
                 "Am": [(0, 76, 1.0), (1.0, 72, 0.5), (1.5, 74, 0.5), (2.0, 76, 1.5)]}.get(ch)
        for off, m, d in motif or []:
            nn = int((d + 0.3) * SR); t = np.arange(nn) / SR
            f = mf(m)
            vib = 1 + 0.003 * np.sin(2 * np.pi * 5.2 * t) * np.clip(t * 3, 0, 1)
            s = lp(saw(f, nn) * 0.5 + np.sin(2 * np.pi * f * vib * t), 2400)
            add(lead, s * env(nn, 0.03, 0.25) * 0.05, bar_t + off * BEAT)
    bar_t += BAR

# transitions: soft noise riser into the reveal and the CTA, cymbal swell on the downbeat
for hit in (15.0, 121.0):
    nn = int(2.0 * SR); t = np.arange(nn) / SR
    riser = hp(rng.normal(0, 1, nn), 2000) * (t / 2.0) ** 2.5 * 0.06
    add(fx, riser, hit - 2.0)
    nn = int(2.5 * SR); t = np.arange(nn) / SR
    add(fx, hp(rng.normal(0, 1, nn), 5000) * np.exp(-t * 2.2) * 0.07, hit)
# final held chord + fade
nn = int(2.2 * SR)
chord = sum(saw(mf(m), nn, d) for m in VOICE["C"][1:] for d in (-0.004, 0.004))
add(pad, lp(chord, 2500) * env(nn, 0.02, 1.4) * 0.03, TOTAL - 2.2)

# sidechain: pad + bass duck under each kick (the "pumping" that keeps it moving under voice/SFX)
sc = np.ones(N)
for kt in kicks:
    i = int(kt * SR); nn = int(0.3 * SR)
    if 0 <= i < N:
        t = np.arange(min(nn, N - i)) / SR
        sc[i:i + len(t)] = np.minimum(sc[i:i + len(t)], 1 - 0.55 * np.exp(-t * 14))
pad *= sc; bass *= sc

# space: short plate-ish reverb on pad/arp/lead, dotted-8th echo on arp
ir_n = int(2.4 * SR); t = np.arange(ir_n) / SR
ir = lp(rng.normal(0, 1, ir_n), 5000) * np.exp(-t / 0.55); ir /= np.sqrt((ir ** 2).sum())
d = int(0.375 * SR)
echo = arp.copy()
for k in (1, 2, 3):
    echo[d * k:] += arp[:-d * k] * (0.32 ** k)
wet = fftconvolve(pad * 0.6 + echo * 0.9 + lead * 0.8, ir)[:N] * 0.35
mix = pad + bass + echo + lead + drums + fx + wet
mix = hp(mix, 30)
mix = np.tanh(mix * 1.4) / 1.4
L_ = len(mix)
fade_in, fade_out = int(1.2 * SR), int(1.0 * SR)
mix = mix[:int(TOTAL * SR)]
mix[:fade_in] *= np.linspace(0, 1, fade_in)
mix[-fade_out:] *= np.linspace(1, 0, fade_out)
mix /= np.abs(mix).max() / 0.89
stereo = np.stack([mix, np.roll(mix, int(0.011 * SR)) * 0.96 + mix * 0.04], axis=1)   # slight width
wavfile.write(sys.argv[1], SR, (stereo * 32767).astype(np.int16))
print(f"{TOTAL:.1f}s, rms {20 * np.log10(np.sqrt((mix ** 2).mean())):.1f} dBFS")

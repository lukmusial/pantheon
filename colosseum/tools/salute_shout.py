"""The gladiators' salute, "Ave! Imperator! Morituri te salutant!", made a hard, barked shout of eight men.

    python3 tools/salute_shout.py <out folder> [--install]

The takes are tools/elevenlabs_sound.py's third recording (salutebark_adam, _callum, _charlie, _harry in
assets/sound/raw/), one to each pair on the line, each shouted by two men. A take is read as its words (loud runs;
quiet of 0.2 s or more between them): "Ave!", "Imperator!", "Morituri", and the rest. The pauses between the words are
cut to GAP (BREATH before "Morituri") and the take brought to SPEECH s from its first word to its last (the tempo
changed, not the pitch), so the barks come fast and the four pairs' words nearly together. It is pitched down 2 and
3.5 semitones for the two men, the second 22 ms late with a little vibrato of his own. Each voice is then cleaned
below 110 Hz, given chest at 250 Hz and bite at 2.5 kHz, its syllables' levels evened and their attacks sharpened (a
transient shaper), driven into soft saturation, compressed hard, and given a short slap of the arena (early
reflections at 35 to 110 ms and a 0.4 s tail). The four pair tracks (salute_1..4.wav) and the line's track of all
eight (salute.wav, the four 35 ms apart) are normalised to -17 LUFS, peaks under -1 dBFS.

It prints where the pumps go (the stressed syllables: im-pe-RA-tor, mo-ri-TU-ri, sa-LU-tant) and where each take's
last word ends, for ColosseumSound.cpp SaluteTakes. Without --install it writes into <out folder> only; --install also copies the five into assets/sound/
(then re-import them: ue/build.sh sound). Needs ffmpeg and numpy/scipy (tools/polychromy_venv).
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, sosfiltfilt, lfilter, find_peaks

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "assets" / "sound" / "raw"
SR = 48000
TAKES = ["adam", "callum", "charlie", "harry"]   # salute_1..4 (sorted, as tools/elevenlabs_sound.py made them)
LUFS = -17.0
SPEECH = 4.5     # s from the first word's start to the last's end
LEAD = 0.1       # s of quiet before the first word
GAP = 0.16       # s between barks
BREATH = 0.24    # s before "Morituri"


def envelope(x, rate=100):
    """The voice band's envelope (300 Hz to 2.5 kHz, smoothed to 8 Hz), rate frames a second, its loudest 1."""
    b = sosfiltfilt(butter(2, [300, 2500], "bandpass", fs=SR, output="sos"), x)
    env = sosfiltfilt(butter(2, 8, "lowpass", fs=SR, output="sos"), np.abs(b))[:: SR // rate]
    return env / env.max()


def read_take(x):
    """The take's words (start, end s: loud runs, with quiet under 0.2 s inside a word) and syllables (its
    envelope's peaks, s)."""
    env = envelope(x)
    pk, _ = find_peaks(env, height=0.12, prominence=0.08, distance=8)
    loud, groups, i = env > 0.06, [], 0
    while i < len(loud):
        if not loud[i]:
            i += 1
            continue
        j = i
        while True:
            while j < len(loud) and loud[j]:
                j += 1
            k = j
            while k < len(loud) and not loud[k]:
                k += 1
            if k < len(loud) and k - j < 20:
                j = k
                continue
            break
        groups.append((i / 100.0, j / 100.0))
        i = j
    return groups, pk / 100.0


def tighten(x, groups):
    """The words with GAP between them (BREATH before the third), LEAD before the first; and a map from the take's
    times to the new."""
    parts, at, cuts, fade = [np.zeros(int(LEAD * SR))], LEAD, [], int(0.01 * SR)
    for g, (a, b) in enumerate(groups):
        a0, b0 = max(0, int((a - 0.03) * SR)), min(len(x), int((b + 0.05) * SR))
        seg = x[a0:b0].copy()
        seg[:fade] *= np.linspace(0.0, 1.0, fade)
        seg[-fade:] *= np.linspace(1.0, 0.0, fade)
        cuts.append((a0 / SR, at))
        parts.append(seg)
        at += len(seg) / SR
        if g < len(groups) - 1:
            pause = BREATH if g == 1 else GAP
            parts.append(np.zeros(int(pause * SR)))
            at += pause
    parts.append(np.zeros(int(0.15 * SR)))

    def remap(t):
        old, new = [c for c in cuts if c[0] <= t + 0.03][-1]
        return new + (t - old)
    return np.concatenate(parts), remap


def stressed(groups, syl):
    """The stressed syllables (s): the third of "Imperator" (im-pe-RA-tor), of "Morituri" (mo-ri-TU-ri), and the last
    but one of all (sa-LU-tant)."""
    def within(g):
        a, b = groups[g]
        return [t for t in syl if a <= t <= b]
    out = []
    for g in (1, 2):
        s = within(g)
        out.append(s[2] if len(s) > 2 else s[-1])
    return out + [syl[-2]]


def load_pitched(src, semitones, start=0.0, stretch=1.0):
    """The take at 48 kHz mono from start (s), pitched by semitones and made stretch times as long (resampled for the
    pitch, then its tempo changed back and by the stretch)."""
    r = 2.0 ** (semitones / 12.0)
    with tempfile.NamedTemporaryFile(suffix=".wav") as t:
        af = f"aresample={SR},asetrate={SR * r:.3f},aresample={SR},atempo={1.0 / (r * stretch):.6f}"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(start, 0.0):.3f}", "-i", str(src), "-af", af,
                        "-ac", "1", "-ar", str(SR), "-c:a", "pcm_f32le", t.name], check=True)
        _, x = wavfile.read(t.name)
    return x.astype(np.float64)


def eq(x):
    x = sosfilt(butter(2, 110, "highpass", fs=SR, output="sos"), x)
    body = sosfilt(butter(2, [180, 340], "bandpass", fs=SR, output="sos"), x)
    bite = sosfilt(butter(2, [1800, 3400], "bandpass", fs=SR, output="sos"), x)
    x = x + 0.5 * body + 0.9 * bite
    return sosfilt(butter(2, 7500, "lowpass", fs=SR, output="sos"), x)


def follow(x, attack, release):
    """An envelope follower (seconds)."""
    a, r = np.exp(-1.0 / (attack * SR)), np.exp(-1.0 / (release * SR))
    e = np.empty_like(x)
    v = 0.0
    ax = np.abs(x)
    for i in range(len(x)):
        c = a if ax[i] > v else r
        v = c * v + (1.0 - c) * ax[i]
        e[i] = v
    return e


def transients(x, amount=1.6):
    """Each syllable's attack sharpened: gain where the fast envelope runs ahead of the slow one."""
    fast, slow = follow(x, 0.001, 0.06), follow(x, 0.025, 0.12)
    g = np.clip((fast + 1e-6) / (slow + 1e-6), 1.0, 4.0) ** (amount - 1.0)
    return x * lfilter([0.007], [1.0, -0.993], g)   # (the gain smoothed over about 3 ms: no clicks)


def saturate(x, drive=3.0):
    # soft clipping, driven by the voice's loudness (its RMS while it sounds), not its loudest peak
    r = np.sqrt(np.mean(x[np.abs(x) > 0.05 * np.max(np.abs(x))] ** 2)) + 1e-9
    return np.tanh(drive * x / (3.0 * r))


def compress(x, threshold_db=-20.0, ratio=6.0, attack=0.003, release=0.08, makeup=True):
    # the level read ahead and behind (a zero-phase RMS over about the attack and release), so a syllable's
    # front is caught as it comes rather than let through
    hz = 1.0 / (2.0 * np.pi * max(0.5 * (attack + release), 1e-3))
    env = np.sqrt(np.maximum(sosfiltfilt(butter(2, hz, "lowpass", fs=SR, output="sos"), x * x), 0.0))
    lvl = 20.0 * np.log10(env + 1e-9)
    over = np.maximum(lvl - threshold_db, 0.0)
    g = 10.0 ** (-over * (1.0 - 1.0 / ratio) / 20.0)
    y = x * g
    return y / (np.max(np.abs(y)) + 1e-9) if makeup else y


def slap(x, wet=0.22):
    """The arena's walls: a few early reflections and a short diffuse tail."""
    rng = np.random.default_rng(7)
    n = int(0.55 * SR)
    ir = np.zeros(n)
    ir[0] = 1.0
    for ms, g in ((35, 0.45), (52, 0.35), (78, 0.3), (110, 0.22)):
        ir[int(ms * SR / 1000)] += g
    t = np.arange(n) / SR
    tail = rng.standard_normal(n) * np.exp(-t / 0.12) * (t > 0.03)
    tail = sosfilt(butter(2, [300, 5000], "bandpass", fs=SR, output="sos"), tail)
    ir += 0.06 * tail / (np.max(np.abs(tail)) + 1e-9)
    w = np.pad(np.convolve(x, ir), (0, 1))[: len(x) + n]
    d = np.concatenate([x, np.zeros(n)])
    return (1.0 - wet) * d + wet * w / (np.max(np.abs(w)) + 1e-9) * np.max(np.abs(d))


def voice(src, semitones, delay_ms, vib_hz, vib_cents, start=0.0, stretch=1.0):
    x = load_pitched(src, semitones, start, stretch)
    if vib_cents:
        # a slight wobble of his own (a varying delay of up to a fraction of a millisecond)
        t = np.arange(len(x)) / SR
        d = (vib_cents / 1200.0) / (2 * np.pi * vib_hz) * np.sin(2 * np.pi * vib_hz * t) * SR * 0.7
        x = np.interp(np.arange(len(x)) - d, np.arange(len(x)), x)
    x = compress(eq(x), -26.0, 4.0, 0.005, 0.12)   # the syllables levelled first,
    x = transients(x, 1.4)                          # then their attacks sharpened,
    x = saturate(x, 1.5)                            # driven into saturation (the bark),
    x = compress(x, -10.0, 4.0, 0.002, 0.05)        # and held hard
    return np.concatenate([np.zeros(int(delay_ms * SR / 1000)), x])


def mix(parts):
    n = max(len(p) for p in parts)
    return sum(np.pad(p, (0, n - len(p))) for p in parts)


def loudnorm(x, dest):
    """Written at LUFS (ffmpeg loudnorm, two passes' worth: linear gain), peaks limited to -1 dBFS."""
    with tempfile.NamedTemporaryFile(suffix=".wav") as t:
        wavfile.write(t.name, SR, (x / (np.max(np.abs(x)) + 1e-9) * 0.5).astype(np.float32))
        out = subprocess.run(["ffmpeg", "-hide_banner", "-i", t.name, "-af", "ebur128", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        i = float([l for l in out.splitlines() if l.strip().startswith("I:")][-1].split()[1])
        g = 10.0 ** ((LUFS - i) / 20.0)
        y = x / (np.max(np.abs(x)) + 1e-9) * 0.5 * g
        # a soft limiter for whatever the gain pushes past -1 dBFS
        ceil = 10.0 ** (-1.0 / 20.0)
        y = np.where(np.abs(y) > 0.8 * ceil, np.sign(y) * (0.8 * ceil + 0.2 * ceil * np.tanh((np.abs(y) - 0.8 * ceil) / (0.2 * ceil))), y)
    wavfile.write(str(dest), SR, (np.clip(y, -1, 1) * 32767).astype(np.int16))
    return i


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pairs, words = [], []
    for k, name in enumerate(TAKES):
        x = load_pitched(RAW / f"salutebark_{name}.mp3", 0.0)
        groups, syl = read_take(x)
        y, remap = tighten(x, groups)
        first, last = remap(groups[0][0]), remap(groups[-1][1])
        stretch = SPEECH / (last - first)
        with tempfile.NamedTemporaryFile(suffix=".wav") as t:
            wavfile.write(t.name, SR, y.astype(np.float32))
            a = voice(t.name, -2.0, 0.0, 5.1 + 0.3 * k, 0.0, 0.0, stretch)
            b = voice(t.name, -3.5, 22.0, 4.6 + 0.4 * k, 18.0, 0.0, stretch)
        # where the pumps go: the stressed syllables, through the cut and the tempo; the pump's thrust rises 0.1 s to
        # its height, so it starts that much before
        w = [remap(s) * stretch - 0.1 for s in stressed(groups, syl)]
        print(f"salute_{k + 1} ({name}): {len(groups)} words, {len(syl)} syllables, {len(x) / SR:.2f} s cut to "
              f"{(last - first) * 1:.2f} s, tempo x{1 / stretch:.2f}; pumps at", ", ".join(f"{t:.2f}" for t in w))
        words.append(w + [last * stretch])
        p = slap(compress(mix([a, 0.85 * b]), -14.0, 4.0))
        pairs.append(p)
        loudnorm(p, out / f"salute_{k + 1}.wav")
    line = slap(compress(mix([np.concatenate([np.zeros(int(0.035 * k * SR)), p]) for k, p in enumerate(pairs)]), -14.0, 3.0), 0.12)
    loudnorm(line, out / "salute.wav")
    # the line's track: the four 35 ms apart (the words at their mean, the end at the last pair's)
    lw = [float(np.mean([w[i] for w in words])) + 0.0525 for i in range(3)] + [max(w[3] for w in words) + 0.105]
    print("SaluteTakes (ColosseumSound.cpp): {" + ", ".join("{" + ", ".join(f"{t:.2f}f" for t in r) + "}" for r in [lw] + words) + "}")
    print("written", out)
    if "--install" in sys.argv:
        for f in ["salute.wav"] + [f"salute_{k + 1}.wav" for k in range(4)]:
            (ROOT / "assets" / "sound" / f).write_bytes((out / f).read_bytes())
        print("installed into assets/sound/ (re-import: ue/build.sh sound)")


if __name__ == "__main__":
    main()

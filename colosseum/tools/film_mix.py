"""Mix the fly-through film's sound track from the render's cue sheet: <render folder>/mix.wav.

Run: uv run --with numpy python tools/film_mix.py renders/<film folder> [assets/sound]

The render (ue/film.sh) writes cues.csv, one row per frame: past or ruin, the crowd's excitement and wave, the
counts of blows caught on a shield (clashes) and blows landed (hits), the camera's place and heading, and the
fight's place. This script lays the recordings in assets/sound/ (sources and licences: reference/sound.md) along
that time line:

- inside the building the crowd is heard open; in the passage and outside, muffled and further off;
- the crowd bed moves from a murmur to cheering with the excitement, and its level rises with it;
- each landed blow: a roar and, a little after, a voice calling "Habet, hoc habet!"; each blow caught on a
  shield: a clash of metal, louder when the camera is near the fight and panned to its side;
- the announcer from ANNOUNCER_AT, the salute from SALUTE_AT, both with an arena echo;
- in the ruin: wind, birds and the far-off city; at the switch the crowd is cut off under a breath of wind.

A slot whose file is missing is left silent, so the mix can be tried before every recording is in.
"""
import csv
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

RATE = 48000
FPS = 30
ANNOUNCER_AT = 20.0      # heard down the gate passage, ending before the salute (its take is 17 s)
SALUTE_AT = 37.65     # ("Ave!" as the weapons reach the top: the raise is at 37.5 s)
OUTER = (94.0, 77.9)        # outer face, metres (blender/grid.py)
ARENA = (41.5, 24.0)
HEIGHT = 48.5

# slots: file stems in assets/sound (any of .wav .flac .mp3 .ogg); one-shots may have takes stem_1, stem_2 ...
LOOPS = ("crowd_murmur", "crowd_cheer", "city_ancient", "wind", "birds", "city_modern")
SHOTS = ("crowd_roar", "clash", "announcer", "salute", "call_habet", "call_verbera", "call_iugula", "call_mitte",
         "wind_gust")


def load(folder, stem):
    """A recording as float32 stereo at RATE, or None."""
    for ext in (".wav", ".flac", ".mp3", ".ogg"):
        p = folder / (stem + ext)
        if p.exists():
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", str(p), "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"],
                                 check=True, capture_output=True).stdout
            return np.frombuffer(raw, np.float32).reshape(-1, 2).copy()
    return None


def variants(folder, stem):
    """stem, stem_1 ... stem_8: the takes of a one-shot that are present, used in turn."""
    return [s for s in [load(folder, stem)] + [load(folder, "%s_%d" % (stem, i)) for i in range(1, 9)] if s is not None]


def looped(sound, n, offset=0):
    if sound is None:
        return np.zeros((n, 2), np.float32)
    reps = (n + offset) // len(sound) + 2
    return np.tile(sound, (reps, 1))[offset:offset + n]


def lowpass(x, hz):
    """A one-pole low-pass, applied in the frequency domain (no scipy needed)."""
    a = math.exp(-2 * math.pi * hz / RATE)
    f = np.fft.rfftfreq(len(x), 1 / RATE)
    h = (1 - a) / (1 - a * np.exp(-2j * np.pi * f / RATE))
    return np.fft.irfft(np.fft.rfft(x, axis=0) * h[:, None], n=len(x), axis=0).astype(np.float32)


def echo(x, seconds=1.8, wet=0.35, seed=7):
    """An arena echo: convolution with decaying stereo noise."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    t = np.arange(n) / RATE
    ir = rng.standard_normal((n, 2)).astype(np.float32) * np.exp(-t / (seconds / 6.9))[:, None]
    ir[: int(0.03 * RATE)] = 0.0                       # the first reflection comes back from the far wall
    ir /= np.sqrt((ir ** 2).sum(axis=0))
    m = len(x) + n
    size = 1 << (m - 1).bit_length()
    wetsig = np.fft.irfft(np.fft.rfft(x, size, axis=0) * np.fft.rfft(ir, size, axis=0), size, axis=0)[:m]
    out = np.zeros((m, 2), np.float32)
    out[: len(x)] += x
    out += wet * wetsig.astype(np.float32)
    return out


def add(track, sound, at, gain=1.0, pan=0.0):
    """Lay a one-shot at `at` seconds; pan -1 left .. 1 right (equal power)."""
    if sound is None or gain <= 0:
        return
    i = int(at * RATE)
    if i >= len(track):
        return
    s = sound[: len(track) - i]
    p = (pan + 1) * math.pi / 4
    track[i: i + len(s), 0] += s[:, 0] * gain * math.cos(p) * math.sqrt(2)
    track[i: i + len(s), 1] += s[:, 1] * gain * math.sin(p) * math.sqrt(2)


def smooth(v, seconds):
    """Exponential smoothing of a per-frame curve."""
    k = 1 - math.exp(-1 / (seconds * FPS))
    out, y = np.empty_like(v), v[0]
    for i, x in enumerate(v):
        y += (x - y) * k
        out[i] = y
    return out


def main():
    film = Path(sys.argv[1])
    sounds = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent.parent / "assets" / "sound"
    rows = list(csv.DictReader(open(film / "cues.csv")))
    col = lambda k: np.array([float(r[k]) for r in rows])
    frames = len(rows)
    n = int(frames / FPS * RATE)
    t_frame = col("time")
    past, excite, wave = col("past"), col("excitement"), col("wave")
    x, y, z, yaw = col("x"), col("y"), col("z"), col("yaw")
    fx, fy = col("fight_x"), col("fight_y")
    clashes, hits = col("clashes").astype(int), col("hits").astype(int)

    # where the camera is: open to the cavea, in the building's passages, or outside at some distance
    inner = (x / (ARENA[0] + 40)) ** 2 + (y / (ARENA[1] + 40)) ** 2 < 1.0
    in_arena = (x / ARENA[0]) ** 2 + (y / ARENA[1]) ** 2 < 1.0
    within = (x / OUTER[0]) ** 2 + (y / OUTER[1]) ** 2 < 1.0
    openness = np.where(in_arena | (inner & (z > 4.5)) | (within & (z > HEIGHT)), 1.0, np.where(within, 0.35, 0.0))
    r = np.sqrt((x / OUTER[0]) ** 2 + (y / OUTER[1]) ** 2)
    outside_d = np.maximum(r - 1.0, 0.0) * 85.0
    # a crowd of fifty thousand carries far: from the city it is still a distant roar
    level = np.where(openness > 0.9, 1.0, np.where(within, 0.55, 0.12 + 0.38 * np.exp(-outside_d / 160.0)))
    level *= np.where(z > HEIGHT + 20, 0.6, 1.0)        # high above, the crowd thins out
    openness, level = smooth(openness, 0.8), smooth(level, 0.8)
    past_s = smooth(past, 0.25)
    e = smooth(excite, 0.6)
    cheer_mix = np.clip((e - 0.15) / 0.7, 0, 1)
    crowd_gain = (0.45 + 0.55 * np.clip(e / 0.8, 0, 1) + 0.25 * wave) * level * past_s

    tt = np.arange(n) / RATE
    at = lambda curve: np.interp(tt, t_frame, curve).astype(np.float32)[:, None]

    print("loading sounds from", sounds)
    loops = {k: load(sounds, k) for k in LOOPS}
    shots = {k: variants(sounds, k) for k in SHOTS}
    print("  present:", ", ".join(k for k in LOOPS if loops[k] is not None) or "-", "|",
          ", ".join("%s x%d" % (k, len(v)) for k, v in shots.items() if v) or "-")

    murmur, cheer = looped(loops["crowd_murmur"], n), looped(loops["crowd_cheer"], n, RATE * 7)
    bed = murmur * (1 - at(cheer_mix)) + cheer * at(cheer_mix)
    muffled = lowpass(bed, 500.0)
    o = at(openness)
    track = (bed * o + muffled * (1 - o) * 1.3) * at(crowd_gain)

    # outside in the past: the city; in the ruin: wind, birds, the modern city far off
    outside = at(1 - smooth(openness, 2.0))
    track += looped(loops["city_ancient"], n) * 0.25 * outside * at(past_s)
    ruin = at(1 - past_s)
    track += looped(loops["wind"], n, RATE * 3) * 0.35 * ruin
    track += looped(loops["birds"], n) * 0.06 * ruin     # a few birds, not a garden of sparrows
    track += looped(loops["city_modern"], n) * 0.15 * ruin
    track += looped(loops["wind"], n) * 0.10 * at(past_s) * at(np.clip(z / 120, 0, 1))   # height: a little wind

    def heard(i, sx, sy):
        """Gain and pan for a sound at sx, sy on the arena floor, from frame i's camera."""
        dx, dy, dz = sx - x[i], sy - y[i], -z[i]
        d = math.sqrt(dx * dx + dy * dy + dz * dz)
        rel = math.atan2(dy, dx) - math.radians(yaw[i])
        return min(1.0, 8.0 / max(d, 1.0)) * openness[i], max(-1.0, min(1.0, -math.sin(rel)))

    # the events: blows caught and landed, the switch
    calls = [k for k in ("call_verbera", "call_iugula", "call_mitte") if shots[k]]
    rng = np.random.default_rng(130)
    for i in range(1, frames):
        if not past[i]:
            if past[i - 1] and shots["wind_gust"]:
                add(track, shots["wind_gust"][0], t_frame[i] - 0.2, 0.7)
            continue
        ti = t_frame[i]
        if clashes[i] > clashes[i - 1] and shots["clash"]:
            g, pan = heard(i, fx[i], fy[i])
            add(track, shots["clash"][clashes[i] % len(shots["clash"])], ti, 0.9 * g, pan)
            if calls and excite[i] > 0.35 and rng.random() < 0.45:
                add(track, echo(shots[calls[int(rng.integers(len(calls)))]][0], 1.2, 0.3), ti + 0.4, 0.35 * level[i])
        if hits[i] > hits[i - 1]:
            g, pan = heard(i, fx[i], fy[i])
            if shots["clash"]:
                add(track, shots["clash"][(hits[i] + 3) % len(shots["clash"])], ti, 1.0 * g, pan)
            if shots["crowd_roar"]:
                add(track, shots["crowd_roar"][hits[i] % len(shots["crowd_roar"])], ti + 0.15, 0.9 * level[i])
            if shots["call_habet"]:
                add(track, echo(shots["call_habet"][0], 1.4, 0.3), ti + 0.7, 0.5 * level[i])
    if shots["announcer"]:
        add(track, echo(shots["announcer"][0], 2.2, 0.4), ANNOUNCER_AT, 0.9)
    if shots["salute"]:
        add(track, echo(shots["salute"][0], 2.0, 0.35), SALUTE_AT, 0.8)

    fade = np.clip(np.minimum(tt / 2.0, (tt[-1] - tt) / 3.0), 0, 1)[:, None]
    track *= fade
    peak = float(np.abs(track).max()) or 1.0
    track *= min(1.0, 0.89 / peak)                        # -1 dBFS at most
    out = film / "mix.wav"
    pcm = (np.clip(track, -1, 1) * 32767).astype("<i2")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "2", "-i", "-", str(out)],
                   input=pcm.tobytes(), check=True)
    print("%s: %.1f s, peak before limiting %.2f" % (out, n / RATE, peak))


if __name__ == "__main__":
    main()

"""Check the engine's recorded film sound (ue/film.sh: mix_ue.wav, and stem_*.wav with -ColosseumSoundStems).

Run: uv run --with numpy python tools/sound_check.py renders/<folder> [--compare renders/<other>] [--span 0 20]

The recording covers the saved frames, one frame of audio each (1600 samples at 48 kHz, 30 fps), ending with the last
row of cues.csv, so its first frame is the number of rows less the number of frames recorded. Prints:
- loudness (RMS, dBFS) and left/right balance (dB, + left louder) a second at a time, for the mix and each stem;
- the crowd's level by where the camera is: outside the building, in its passages, on the sand (or in the cavea);
- the herald's balance while he speaks, against the side he is on from the camera's heading (cues.csv yaw);
- sync: onsets in the arena stem against the frames where cues.csv counts a clash or a hit, and the herald's onset
  against the film's 20 s (less the lead-in of his own file);
- with --compare: the crowd stem's level and share of energy above 1.5 kHz in both folders over --span (occlusion on
  and off).
"""
import argparse
import csv
import math
import struct
from pathlib import Path

import numpy as np

RATE, FPS = 48000, 30
SPF = RATE // FPS
OUTER, ARENA = (94.0, 77.9), (41.5, 24.0)
HERALD = (0.0, -23.0, 3.0)     # Blender metres (ColosseumSound.cpp)
ANNOUNCER_AT, ANNOUNCER_LEAD = 20.0, 0.128   # the film's moment; the file's own silence before the voice
CLASH_LEAD = 0.001


def read_wav(path):
    """Float or 16-bit PCM wav as float32 (n, channels)."""
    b = Path(path).read_bytes()
    assert b[:4] == b"RIFF" and b[8:12] == b"WAVE", path
    i, fmt, data = 12, None, None
    while i < len(b) - 8:
        cid, size = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        body = b[i + 8:i + 8 + size]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif cid == b"data":
            data = body
        i += 8 + size + (size & 1)
    tag, ch, rate, _, _, bits = fmt
    assert rate == RATE, rate
    a = np.frombuffer(data, np.float32) if tag == 3 else np.frombuffer(data, "<i2").astype(np.float32) / 32768.0
    return a.reshape(-1, ch)


def db(x):
    return 20 * math.log10(max(float(x), 1e-9))


def rms(x):
    return float(np.sqrt(np.mean(np.square(x)))) if len(x) else 0.0


def balance(x):
    """dB, + when the left channel is louder."""
    return db(rms(x[:, 0])) - db(rms(x[:, 1]))


def onsets(x, hop=48, floor_s=0.5, rise_db=12.0, gap_s=0.12):
    """Times (s) where the level jumps rise_db above the quiet before it."""
    m = np.abs(x).max(axis=1)
    n = len(m) // hop
    env = m[: n * hop].reshape(n, hop).max(axis=1) + 1e-7
    lenv = 20 * np.log10(env)
    back = int(floor_s * RATE / hop)
    out, last = [], -1e9
    for k in range(back, n):
        floor = np.percentile(lenv[k - back:k], 50)
        if lenv[k] > floor + rise_db and lenv[k] > -60 and (k * hop / RATE - last) > gap_s:
            # back to the first sample over the floor + 6 dB within this hop
            seg = 20 * np.log10(m[k * hop:(k + 1) * hop] + 1e-7)
            j = int(np.argmax(seg > floor + 6.0))
            t = (k * hop + j) / RATE
            out.append(t)
            last = t
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--compare")
    ap.add_argument("--span", nargs=2, type=float, default=[0.0, 20.0])
    args = ap.parse_args()
    film = Path(args.folder)
    rows = list(csv.DictReader(open(film / "cues.csv")))
    col = lambda k: np.array([float(r[k]) for r in rows])
    mix = read_wav(film / "mix_ue.wav")
    stems = {k: read_wav(film / ("stem_%s.wav" % k)) for k in ("crowd", "voices", "arena", "ambience") if (film / ("stem_%s.wav" % k)).exists()}
    frames = len(mix) / SPF
    first = len(rows) - int(round(frames))
    print("%s: %.3f s recorded = %.2f frames; cues %d rows, so the recording starts at frame %d (%.2f s)"
          % (film, len(mix) / RATE, frames, len(rows), first, first / FPS))
    t0 = first / FPS
    x, y, z, yaw = col("x"), col("y"), col("z"), col("yaw")
    clashes, hits = col("clashes").astype(int), col("hits").astype(int)

    # loudness a second at a time
    print("\nsecond  mix dBFS  L-R |" + "".join(" %8s  L-R |" % k for k in stems) + "  camera (x y z, yaw)")
    for s in range(int(len(mix) / RATE)):
        seg = slice(s * RATE, (s + 1) * RATE)
        f = min(first + s * FPS + FPS // 2, len(rows) - 1)
        line = "%6.0f  %7.1f %+5.1f |" % (t0 + s, db(rms(mix[seg])), balance(mix[seg]))
        line += "".join(" %8.1f %+5.1f |" % (db(rms(v[seg])), balance(v[seg])) for v in stems.values())
        print(line + "  %7.1f %6.1f %5.1f, %6.1f" % (x[f], y[f], z[f], yaw[f]))

    # the crowd by where the camera is
    crowd = stems.get("crowd", mix)
    zone = {}
    for k in range(int(frames)):
        f = first + k
        r_out = (x[f] / OUTER[0]) ** 2 + (y[f] / OUTER[1]) ** 2
        r_ar = (x[f] / ARENA[0]) ** 2 + (y[f] / ARENA[1]) ** 2
        name = "sand / arena" if r_ar < 1 else "inside the building" if r_out < 1 else "outside"
        zone.setdefault(name, []).append(crowd[k * SPF:(k + 1) * SPF])
    print("\ncrowd%s by where the camera is (RMS over the frames there):" % ("" if "crowd" in stems else " (mix)"))
    for name in ("outside", "inside the building", "sand / arena"):
        if name in zone:
            seg = np.concatenate(zone[name])
            print("  %-20s %5d frames  %6.1f dBFS  L-R %+5.1f dB" % (name, len(zone[name]), db(rms(seg)), balance(seg)))

    # the herald's side as the camera turns
    voices = stems.get("voices")
    if voices is not None and t0 <= ANNOUNCER_AT:
        print("\nthe herald (voices stem), 0.5 s windows: balance L-R dB against his bearing from the camera (+ left)")
        for w in np.arange(max(ANNOUNCER_AT, t0), min(ANNOUNCER_AT + 17.4, t0 + len(mix) / RATE - 0.5), 0.5):
            a = int((w - t0) * RATE)
            seg = voices[a:a + RATE // 2]
            f = min(int(round((w + 0.25) * FPS)), len(rows) - 1)
            bearing = math.degrees(math.atan2(HERALD[1] - y[f], HERALD[0] - x[f])) - yaw[f]
            bearing = (bearing + 180) % 360 - 180
            print("  %5.1f s  %6.1f dBFS  L-R %+5.1f dB   bearing %+6.1f deg (%s)   camera %6.1f %6.1f %4.1f yaw %6.1f"
                  % (w, db(rms(seg)), balance(seg), bearing, "left" if bearing > 5 else "right" if bearing < -5 else "ahead", x[f], y[f], z[f], yaw[f]))
        on = [t + t0 for t in onsets(voices) if abs(t + t0 - ANNOUNCER_AT - ANNOUNCER_LEAD) < 1.0]
        if on:
            o = on[0] - ANNOUNCER_LEAD
            print("  herald onset %.4f s, less the file's %.3f s lead-in: %.4f s, %+.1f ms (%+.2f frames) from %.1f s"
                  % (on[0], ANNOUNCER_LEAD, o, (o - ANNOUNCER_AT) * 1000, (o - ANNOUNCER_AT) * FPS, ANNOUNCER_AT))

    # clashes and hits against cues.csv
    arena = stems.get("arena")
    if arena is not None:
        events = [first + k for k in range(1, int(frames)) if clashes[first + k] > clashes[first + k - 1] or hits[first + k] > hits[first + k - 1]]
        on = np.array(onsets(arena, rise_db=10.0, gap_s=0.05))
        print("\nsync: %d frames with a clash or hit counted in cues.csv, %d onsets in the arena stem" % (len(events), len(on)))
        offs = []
        for f in events:
            te = (f - first) / FPS
            if len(on):
                k = int(np.argmin(np.abs(on - te)))
                d = on[k] - CLASH_LEAD - te
                if abs(d) < 0.25:
                    offs.append(d)
        if offs:
            o = np.array(offs) * FPS
            within = np.mean(np.abs(o) <= 1.0) * 100
            print("  matched %d of %d: onset - counted frame, frames: mean %+.2f, median %+.2f, min %+.2f, max %+.2f; within +-1 frame: %.0f %%"
                  % (len(o), len(events), o.mean(), np.median(o), o.min(), o.max(), within))
            hist = {}
            for v in np.round(o).astype(int):
                hist[v] = hist.get(v, 0) + 1
            print("  by whole frames:", ", ".join("%+d: %d" % (k, hist[k]) for k in sorted(hist)))

    if args.compare:
        other = Path(args.compare)
        a0, a1 = args.span
        print("\ncrowd stem over %.1f-%.1f s: level and share of energy above 1.5 kHz" % (a0, a1))
        for folder in (film, other):
            r2 = list(csv.DictReader(open(folder / "cues.csv")))
            c = read_wav(folder / "stem_crowd.wav")
            st = (len(r2) - int(round(len(c) / SPF))) / FPS
            seg = c[int((a0 - st) * RATE):int((a1 - st) * RATE)].mean(axis=1)
            spec = np.abs(np.fft.rfft(seg)) ** 2
            fr = np.fft.rfftfreq(len(seg), 1 / RATE)
            hf = spec[fr > 1500].sum() / max(spec.sum(), 1e-20)
            cen = float((spec * fr).sum() / max(spec.sum(), 1e-20))
            print("  %-28s %6.1f dBFS   above 1.5 kHz %5.1f %%   spectral centroid %5.0f Hz" % (folder, db(rms(seg)), hf * 100, cen))


if __name__ == "__main__":
    main()

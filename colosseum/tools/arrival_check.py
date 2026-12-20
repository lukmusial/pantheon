"""Check the walk-in from the gladiators' gate (AColosseumArrival, -ColosseumArrivalTest=<dir>).

    tools/polychromy_venv/bin/python tools/arrival_check.py <dir>

Reads <dir>/arrival.csv, events.txt and mix_ue.wav (recorded from the first step of the walk on). Prints, half a
second at a time while walking in, the distance to the sand, the arena's excitement, the crowd bed's level and cheer
share and the mix's loudness (RMS, dBFS), then the moments after the first step onto the sand; writes
<dir>/loudness.png (loudness and excitement against time, the sand marked).
"""

import csv
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sound_check import db, read_wav, rms  # noqa: E402


def main():
    d = Path(sys.argv[1])
    rows = list(csv.DictReader(open(d / "arrival.csv")))
    events = {}
    for line in open(d / "events.txt"):
        t, what = line.rstrip("\n").split(" ", 1)
        events.setdefault(what, float(t))
    sand = events.get("sand 1", float("nan"))
    walk = [r for r in rows if r["phase"] in ("1", "2")]
    mix = read_wav(d / "mix_ue.wav") if (d / "mix_ue.wav").exists() else None
    # the recording runs in real time from the first step of the walk ("real"); the games by the engine's clock,
    # which falls behind real time when frames take longer than the engine's longest step
    print("time  from sand  distance m  excitement  crowd level  cheer share  mix dBFS")
    loud = []
    last = -1.0
    for r in rows:
        real = float(r.get("real", -1.0))
        tt = float(r["time"])
        if real < 0.0 or real - last < 0.5 or tt > sand + 30.0:
            continue
        last = real
        level = float("nan")
        if mix is not None:
            a, b = int(real * 48000), int((real + 0.5) * 48000)
            if b <= len(mix):
                level = db(rms(mix[a:b].mean(axis=1)))
        loud.append((tt - sand, float(r["excitement"]), level))
        if tt <= sand + 3.0 or len(loud) % 4 == 0:
            print("%5.1f  %8.1f  %9.1f  %10.3f  %11.3f  %11.3f  %8.1f" % (tt, tt - sand, float(r["distance"]), float(r["excitement"]),
                  float(r["crowd_level"]), float(r["cheer_share"]), level))
    print("\nafter the first step on the sand (s):")
    for k in ("roar 1", "herald 1", "emperor 1", "gladiators 1", "salute voices 1", "fights 1"):
        if k in events:
            print("  %-16s %6.2f" % (k, events[k] - sand))
    frame = [float(r["frame_ms"]) for r in walk if r["phase"] == "1"]
    if frame:
        print("\nframe while walking in: mean %.2f ms, 95th percentile %.2f ms" % (np.mean(frame), np.percentile(frame, 95)))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    x = np.array([p[0] for p in loud])
    fig, ax = plt.subplots(figsize=(9, 4), dpi=100)
    ax.plot(x, [p[2] for p in loud], color="#3b6ea8", label="mix loudness (dBFS, 0.5 s RMS)")
    ax.set_xlabel("seconds from the first step onto the sand")
    ax.set_ylabel("dBFS")
    ax2 = ax.twinx()
    ax2.plot(x, [p[1] for p in loud], color="#c0603a", label="crowd excitement")
    ax2.set_ylabel("excitement")
    ax2.set_ylim(0, 1.05)
    ax.axvline(0.0, color="#888", lw=0.8)
    fig.legend(loc="upper left", fontsize=8, frameon=False)
    fig.tight_layout()
    fig.savefig(d / "loudness.png")


if __name__ == "__main__":
    main()

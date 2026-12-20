"""Frame rate per viewpoint of a 'views' fixture run (Build/Wasm/fixtures.json, with --init-script page_fps.js):

    python views_fps.py <run folder> [...]

The fixture presses Tab every 8 s after READY (the nine viewpoints of 130 AD, the ninth Tab back to the Arena), T at 73 s, then Tab every 8 s from 88 s
(today's). Each view's numbers are the PAGEFPS seconds from 3 s after it is reached to its next key: mean fps, the
slowest second, and the worst frame (ms).
"""
import glob
import json
import os
import sys

PAST = ["Arena", "Outer corridor", "Stairs", "Seats", "Top", "Hypogeum", "North piazza", "Meta Sudans", "From the air"]


def windows():
    w = [("130 AD " + n, 8 * k + 3, 8 * k + 8) for k, n in enumerate(PAST)]
    w.append(("today Arena (T at the Arena)", 77, 88))
    w += [("today " + n, 88 + 8 * (k - 1) + 3, 88 + 8 * k) for k, n in enumerate(PAST) if k >= 1]
    return w


for folder in sys.argv[1:]:
    res = glob.glob(os.path.join(folder, "**", "result.json"), recursive=True)
    con = glob.glob(os.path.join(folder, "**", "console.log"), recursive=True)
    ready = json.load(open(res[0]))["markers_s"]["ready"]
    s = []
    for ln in open(con[0], errors="replace"):
        if "PAGEFPS" in ln:
            p = ln.split("PAGEFPS", 1)[1].split()
            s.append((float(p[0]) - ready, float(p[1]), float(p[2])))
    print("== %s (ready %.1f s)" % (folder, ready))
    for name, a, b in windows():
        x = [v for v in s if a <= v[0] < b]
        if x:
            print("  %-36s %5.1f fps  slowest second %5.1f  worst frame %5.1f ms" % (name, sum(v[1] for v in x) / len(x), min(v[1] for v in x), max(v[2] for v in x)))

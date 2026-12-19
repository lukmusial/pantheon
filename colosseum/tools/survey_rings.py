"""Read the survey points of the Colosseum's seven ring walls out of figure 7 of Rosin & Trucco
(reference/papers/rosin_trucco.pdf: 662 points, Trevisan / Migliari / Docci survey) and fit an ellipse to
each ring. The figure has no scale: it is scaled so that the fitted outer ring has the published long axis.

    uv run --with numpy tools/survey_rings.py      writes reference/survey_rings.json
"""
import json
import os
import re
import zlib

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUTER_LONG_AXIS = 188.0   # m, Platner & Ashby 1929


def streams(data):
    for m in re.finditer(rb"stream\r?\n", data):
        try:
            yield zlib.decompress(data[m.end():data.find(b"endstream", m.end())])
        except zlib.error:
            continue


def circles(content):
    """(colour, centre) of every small closed curve in the page's content stream."""
    out, colour, pts = [], None, []
    for line in content.decode("latin1").splitlines():
        m = re.search(r"([\d.]+) ([\d.]+) ([\d.]+) (?:RG|rg)\b", line)
        if m:
            colour = tuple(round(float(v), 2) for v in m.groups())
        for tok in re.finditer(r"((?:-?[\d.]+ )+)(m|l|c|h|S|s|f)\b|\b(h|S|s)\b", line):
            op = tok.group(2) or tok.group(3)
            nums = [float(v) for v in (tok.group(1) or "").split()]
            if op == "m":
                pts = [nums[-2:]]
            elif op in "lc":
                pts.append(nums[-2:])
            elif op in "Ssf" and len(pts) > 3:
                p = np.array(pts)
                if 1 < np.ptp(p[:, 0]) < 80 and 1 < np.ptp(p[:, 1]) < 80:
                    out.append((colour, (p.min(0) + p.max(0)) / 2))
                pts = []
    return out


def fit_axis_aligned(p):
    """Least squares A x2 + B y2 + C x + D y = 1 (the figure's axes are the building's)."""
    a, b, c, d = np.linalg.lstsq(np.c_[p[:, 0] ** 2, p[:, 1] ** 2, p[:, 0], p[:, 1]], np.ones(len(p)), rcond=None)[0]
    x0, y0 = -c / (2 * a), -d / (2 * b)
    k = 1 + a * x0 ** 2 + b * y0 ** 2
    return x0, y0, (k / a) ** 0.5, (k / b) ** 0.5


def robust_fit(p, keep=12.0):
    """Fit again without stray points (one or two of another ring drawn in this ring's colour)."""
    for _ in range(5):
        x0, y0, a, b = fit_axis_aligned(p)
        off = np.abs(np.hypot((p[:, 0] - x0) / a, (p[:, 1] - y0) / b) - 1)
        good = off < max(keep * np.median(off), 0.004)
        if good.all():
            break
        p = p[good]
    return p, fit_axis_aligned(p)


def main():
    data = open(os.path.join(ROOT, "reference", "papers", "rosin_trucco.pdf"), "rb").read()
    best = max((circles(s) for s in streams(data)), key=lambda c: len(c) if len({x[0] for x in c}) >= 6 else 0)
    rings = {}
    for colour, centre in best:
        rings.setdefault(colour, []).append(centre)
    fits = [(col,) + robust_fit(np.array(p)) for col, p in rings.items() if len(p) > 20]
    fits.sort(key=lambda f: -f[2][2])
    scale = OUTER_LONG_AXIS / 2 / fits[0][2][2]
    result = []
    for i, (col, p, (x0, y0, a, b)) in enumerate(fits, 1):
        q = (p - [x0, y0]) * scale
        res = np.abs(np.hypot(q[:, 0] / (a * scale), q[:, 1] / (b * scale)) - 1) * (a + b) / 2 * scale
        result.append({"ring": i, "points": len(p), "semi_long": round(a * scale, 2), "semi_short": round(b * scale, 2),
                       "centre": [round(x0 * scale, 2), round(y0 * scale, 2)], "mean_residual": round(float(res.mean()), 3),
                       "xy": [[round(float(v), 2) for v in r] for r in q]})
        print("ring %d: %3d points, semi-axes %.2f x %.2f, residual %.3f, colour %s" % (
            i, len(p), a * scale, b * scale, res.mean(), col))
    with open(os.path.join(ROOT, "reference", "survey_rings.json"), "w") as fh:
        json.dump({"source": "Rosin & Trucco, The Amphitheatre Construction Problem, fig. 7", "scaled_to_long_axis_m":
                   OUTER_LONG_AXIS, "rings": result}, fh)


main()

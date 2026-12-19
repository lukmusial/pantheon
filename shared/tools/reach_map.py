"""Maps of where the visitor can walk (the reach flood of the Monuments plugin's walk tests: reach_<state>.csv,
x,y,z in Blender metres, one standing place a line), seen from above, one panel per band of height, coloured by
height. Optional marks: a JSON list of {"name", "position"} (e.g. the hidden mosaics' finding spots).

    python reach_map.py reach_past.csv out.png [--bands -8,-0.6,5,15,30,60] [--box -200,-120,210,120] [--marks marks.json]
"""
import argparse
import json

import numpy as np
from PIL import Image, ImageDraw


def colour(t):
    """0..1 to a blue-green-yellow-red ramp."""
    stops = [(0.0, (40, 60, 200)), (0.35, (40, 180, 90)), (0.7, (240, 210, 40)), (1.0, (220, 50, 40))]
    for (a, ca), (b, cb) in zip(stops, stops[1:]):
        if t <= b:
            u = (t - a) / (b - a)
            return tuple(int(ca[i] + (cb[i] - ca[i]) * u) for i in range(3))
    return stops[-1][1]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("csv")
    p.add_argument("out")
    p.add_argument("--bands", default="-8,-0.6,5,15,30,60")
    p.add_argument("--box", default="-200,-120,210,120")
    p.add_argument("--px", type=float, default=4.0, help="pixels a metre")
    p.add_argument("--marks", default="")
    a = p.parse_args()
    pts = np.loadtxt(a.csv, delimiter=",", skiprows=1, ndmin=2)
    x0, y0, x1, y1 = (float(v) for v in a.box.split(","))
    bands = [float(v) for v in a.bands.split(",")]
    w, h = int((x1 - x0) * a.px), int((y1 - y0) * a.px)
    marks = json.load(open(a.marks)) if a.marks else []
    panels = []
    for lo, hi in zip(bands, bands[1:]):
        img = Image.new("RGB", (w, h + 24), (20, 20, 20))
        d = ImageDraw.Draw(img)
        sel = pts[(pts[:, 2] >= lo) & (pts[:, 2] < hi)]
        for x, y, z in sel:
            c = colour((z - lo) / max(hi - lo, 1e-3))
            px, py = (x - x0) * a.px, (y1 - y) * a.px
            d.rectangle([px - a.px * .25, py - a.px * .25, px + a.px * .25, py + a.px * .25], fill=c)
        for m in marks:
            mx, my, mz = m["position"]
            if lo <= mz < hi:
                px, py = (mx - x0) * a.px, (y1 - my) * a.px
                d.ellipse([px - 6, py - 6, px + 6, py + 6], outline=(255, 255, 255), width=2)
                d.text((px + 8, py - 6), m["name"], fill=(255, 255, 255))
        d.text((6, h + 4), "%s   z %.1f .. %.1f m   %d places" % (a.csv.split("/")[-1], lo, hi, len(sel)), fill=(230, 230, 230))
        panels.append(img)
    cols = 2
    rows = (len(panels) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * (h + 24)), (0, 0, 0))
    for i, im in enumerate(panels):
        sheet.paste(im, ((i % cols) * w, (i // cols) * (h + 24)))
    sheet.save(a.out)


if __name__ == "__main__":
    main()

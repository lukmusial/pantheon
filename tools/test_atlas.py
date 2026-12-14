"""Stand-in crowd atlas for the risk tests: 32 x 32 cells of 128 px, 8 dress types x 8 view angles x 16
frames. Soft figures from a few distance-field capsules; the final atlas is rendered in Blender (phase 6).

    uv run --with numpy --with pillow tools/test_atlas.py      writes assets/crowd/atlas_test.png
"""
import math
import os

import numpy as np
from PIL import Image

N, CELLS = 128, 32
yy, xx = np.mgrid[0:N, 0:N]
X, Y = (xx + .5) / N * 1.3 - .65, 1.5 - (yy + .5) / N * 1.5      # metres: 1.3 wide, 1.5 high, feet at 0


def capsule(a, b, ra, rb):
    ax, ay, bx, by = *a, *b
    dx, dy = bx - ax, by - ay
    t = np.clip(((X - ax) * dx + (Y - ay) * dy) / (dx * dx + dy * dy + 1e-6), 0, 1)
    return np.hypot(X - ax - t * dx, Y - ay - t * dy) - (ra + (rb - ra) * t)


def figure(dress, view, frame):
    a, ph = view / 8 * 2 * math.pi, frame / 16 * 2 * math.pi
    side, front = math.sin(a), abs(math.cos(a))
    cheer = max(0.0, math.sin(ph)) if dress % 2 else 0.25 * max(0.0, math.sin(ph))
    sway, lift = .02 * math.sin(ph), .05 * cheer
    w = .13 + .07 * front + .012 * (dress % 3)
    parts = [capsule((sway, 1.16 + lift), (sway, 1.2 + lift), .095, .09),
             capsule((0, .5), (sway, .98 + lift), w + .05, w),
             capsule((.0, .42), (.3 * side, .42), .14, .11), capsule((.3 * side, .4), (.33 * side, .06), .11, .08)]
    for s in (-1, 1):
        sh = (s * (.05 + .16 * front) + sway, .95 + lift)
        hand = (sh[0] + s * .1, .55 + .85 * cheer)
        parts.append(capsule(sh, hand, .055, .04))
    d = np.minimum.reduce(parts)
    body = 1 / (1 + np.exp(d * 45))
    edge = np.exp(-(d / .035) ** 2)
    fade = np.clip(Y / .35, .25, 1)
    return np.clip((.62 * body + .38 * edge) * fade, 0, 1)


out = np.zeros((N * CELLS, N * CELLS), np.uint8)
for dress in range(8):
    for view in range(8):
        for frame in range(16):
            i = (dress * 8 + view) * 16 + frame
            r, c = divmod(i, CELLS)
            out[r * N:(r + 1) * N, c * N:(c + 1) * N] = figure(dress, view, frame) * 255
path = os.path.join(os.path.dirname(__file__), "..", "assets", "crowd", "atlas_test.png")
Image.fromarray(out).save(path)

"""The garlands' leaf atlas (blender/festive.py): sprigs of laurel, oak and ivy cut from ambientCG leaf sets (CC0,
reference/sources.md), and drawn here: grapes, a rose, the skins of apple and pomegranate, a dense leaf mass for
the garland's core.

    uv run -q --with pillow,numpy,scipy python -I tools/garland_atlas.py

Writes assets/textures/Festive/GarlandAtlas.png (colour, sRGB, alpha the cut-out) and GarlandData.png (linear:
R G the leaf's normal, DirectX like the leaf sets', B roughness, A how much light passes through). A 4 x 4 grid of
512-pixel cells; the cells' order is CELLS, which festive.py repeats. Each sprig stands on the middle of its
cell's bottom edge, its tip up, so a card's base is its stem.
"""

import math
import os
import sys

import numpy as np
from PIL import Image, ImageFilter
from scipy import ndimage

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TEX = os.path.join(ROOT, "assets", "textures")
OUT = os.path.join(TEX, "Festive")
S, COLS = 512, 4
CELLS = ["laurel_a", "laurel_b", "laurel_c", "laurel_d", "laurel_e", "laurel_f", "oak_a", "oak_b",
         "ivy_a", "ivy_b", "grapes", "rose", "apple", "pomegranate", "mass", "blossom"]

# leaf colours to aim for (sRGB means of the upper face) and roughness: bay laurel dark and waxy
LAUREL, LAUREL_PALE, YELLOWED = (.20, .29, .11), (.31, .39, .19), (.55, .50, .17)
OAK, IVY = (.30, .38, .13), (.15, .24, .10)


def load(path, grey=False):
    im = Image.open(path).convert("L" if grey else "RGB")
    return np.asarray(im, np.float32) / 255.0


class LeafSet:
    """The separate leaves of an ambientCG leaf set (stem down), each with its own mask, so stray marks and the
    neighbours never come along."""

    def __init__(self, name, min_area=15000):
        d = os.path.join(TEX, name + "_2K")
        f = lambda k: os.path.join(d, "%s_2K-JPG_%s.jpg" % (name, k))
        self.col, self.nrm = load(f("Color")), load(f("NormalDX"))
        self.op, self.rough = load(f("Opacity"), True), load(f("Roughness"), True)
        lab, n = ndimage.label(self.op > .5)
        self.items = []
        for i, sl in enumerate(ndimage.find_objects(lab)):
            m = lab[sl] == i + 1
            if m.sum() < min_area:
                continue
            ys, xs = np.nonzero(m)
            y0, x0 = sl[0].start, sl[1].start
            bottom = ys.max()
            base = np.array((xs[ys > bottom - 6].mean() + x0, bottom + y0), float)
            top = ys.min()
            tip = np.array((xs[ys < top + 6].mean() + x0, top + y0), float)
            mask = np.zeros(self.op.shape, np.float32)
            pad = (slice(max(sl[0].start - 3, 0), sl[0].stop + 3), slice(max(sl[1].start - 3, 0), sl[1].stop + 3))
            grown = ndimage.binary_dilation(lab[pad] == i + 1, iterations=2)
            mask[pad] = grown * self.op[pad]
            self.items.append((base, tip, mask, self.col[m.nonzero()[0] + y0, m.nonzero()[1] + x0].mean(0)))
        print(name, len(self.items), "leaves")


def bilinear(img, x, y):
    h, w = img.shape[:2]
    x = np.clip(x, 0, w - 1.001)
    y = np.clip(y, 0, h - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = x - x0, y - y0
    if img.ndim == 3:
        fx, fy = fx[..., None], fy[..., None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) +
            img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


class Cell:
    """One cell being drawn: colour (sRGB), alpha, normal x y (DirectX, pixel axes), roughness, translucency."""

    def __init__(self):
        self.rgb = np.zeros((S, S, 3), np.float32)
        self.a = np.zeros((S, S), np.float32)
        self.n = np.zeros((S, S, 2), np.float32)
        self.r = np.zeros((S, S), np.float32)
        self.t = np.zeros((S, S), np.float32)

    def over(self, ys, xs, rgb, a, n, r, t, shadow=.35):
        """Lay a layer (alpha a) over the cell in the window ys, xs, with a soft drop shadow beneath it."""
        if shadow:
            sh = ndimage.gaussian_filter(a, 5)
            sh = ndimage.shift(sh, (5, 3), order=1)
            self.rgb[ys, xs] *= (1 - shadow * sh)[..., None]
        ai = a[..., None]
        self.rgb[ys, xs] = rgb * ai + self.rgb[ys, xs] * (1 - ai)
        self.n[ys, xs] = n * ai + self.n[ys, xs] * (1 - ai)
        self.r[ys, xs] = r * a + self.r[ys, xs] * (1 - a)
        self.t[ys, xs] = t * a + self.t[ys, xs] * (1 - a)
        self.a[ys, xs] = a + self.a[ys, xs] * (1 - a)

    def window(self, cx, cy, rad):
        x0, x1 = int(max(cx - rad, 0)), int(min(cx + rad + 1, S))
        y0, y1 = int(max(cy - rad, 0)), int(min(cy + rad + 1, S))
        if x0 >= x1 or y0 >= y1:
            return None
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        return slice(y0, y1), slice(x0, x1), xx, yy

    def leaf(self, ls, k, base, angle, length, target, flip=False, fold=.35, rough=(.25, .55), trans=1.0, shadow=.35):
        """Leaf k of a set, its stem at base (cell pixels), pointing `angle` radians clockwise from straight up,
        `length` pixels long, its colour moved to the mean `target`; its normals turn with it, and a fold
        along the midrib tilts the two halves apart."""
        b, tip, mask, mean = ls.items[k % len(ls.items)]
        src_dir = (tip - b) / np.linalg.norm(tip - b)
        src_ang = math.atan2(src_dir[0], -src_dir[1])          # the source leaf's own lean
        scale = length / np.linalg.norm(tip - b)
        w = self.window(base[0] + math.sin(angle) * length / 2, base[1] - math.cos(angle) * length / 2, length * .75)
        if w is None:
            return
        ys, xs, xx, yy = w
        th = angle - src_ang * (-1 if flip else 1)
        c, s = math.cos(th), math.sin(th)
        dx, dy = (xx - base[0]) / scale, (yy - base[1]) / scale
        u, v = c * dx + s * dy, -s * dx + c * dy                    # undo the turn
        if flip:
            u = -u
        sx, sy = b[0] + u, b[1] + v
        a = bilinear(mask, sx, sy)
        if a.max() <= 0:
            return
        rgb = bilinear(ls.col, sx, sy) * (np.asarray(target, np.float32) / np.maximum(mean, .02))
        nn = bilinear(ls.nrm, sx, sy)[..., :2] * 2 - 1
        if flip:
            nn[..., 0] = -nn[..., 0]
        nx, ny = c * nn[..., 0] - s * nn[..., 1], s * nn[..., 0] + c * nn[..., 1]
        # the fold: which side of the midrib, as seen in the cell
        d = np.array((math.sin(angle), -math.cos(angle)))
        side = np.sign((xx - base[0]) * -d[1] + (yy - base[1]) * d[0])
        nx, ny = nx + fold * side * -d[1], ny + fold * side * d[0]
        rr = rough[0] + (rough[1] - rough[0]) * bilinear(ls.rough, sx, sy)
        self.over(ys, xs, np.clip(rgb, 0, 1), a, np.dstack([nx, ny]), rr, trans, shadow)

    def stem(self, pts, w0, w1, colour=(.30, .27, .14)):
        """A twig through the points, tapering from w0 to w1 pixels, round in its normals."""
        pts = np.asarray(pts, float)
        for i in range(len(pts) - 1):
            p, q = pts[i], pts[i + 1]
            wa = w0 + (w1 - w0) * i / (len(pts) - 1)
            wb = w0 + (w1 - w0) * (i + 1) / (len(pts) - 1)
            w = self.window((p[0] + q[0]) / 2, (p[1] + q[1]) / 2, np.linalg.norm(q - p) / 2 + max(wa, wb) + 2)
            if w is None:
                continue
            ys, xs, xx, yy = w
            d = q - p
            L2 = max(d.dot(d), 1e-6)
            f = np.clip(((xx - p[0]) * d[0] + (yy - p[1]) * d[1]) / L2, 0, 1)
            ex, ey = xx - (p[0] + f * d[0]), yy - (p[1] + f * d[1])
            dist = np.hypot(ex, ey)
            half = (wa + (wb - wa) * f) / 2
            a = np.clip(half + .5 - dist, 0, 1)
            k = np.clip(dist / np.maximum(half, .5), 0, 1)
            nrm = np.dstack([ex / np.maximum(dist, 1e-3) * k * .8, ey / np.maximum(dist, 1e-3) * k * .8])
            rgb = np.asarray(colour, np.float32) * (1 - .35 * k)[..., None]
            self.over(ys, xs, rgb, a, nrm, .6, .3, shadow=0)

    def ball(self, cx, cy, rad, colour, rough=.4, trans=.1, bloom=0.0, spec=.0, rng=None):
        """A shaded sphere: a grape, a berry, an acorn's nut when squashed."""
        w = self.window(cx, cy, rad + 2)
        if w is None:
            return
        ys, xs, xx, yy = w
        ex, ey = (xx - cx) / rad, (yy - cy) / rad
        d2 = ex * ex + ey * ey
        a = np.clip((1 - np.sqrt(d2)) * rad + .5, 0, 1)
        z = np.sqrt(np.clip(1 - d2, 0, 1))
        shade = .55 + .45 * np.clip(-.45 * ex - .55 * ey + .7 * z, 0, 1)
        rgb = np.asarray(colour, np.float32) * shade[..., None]
        if bloom:
            rgb = rgb * (1 - bloom) + bloom * np.array((.55, .52, .60), np.float32) * shade[..., None]
        self.over(ys, xs, rgb, a, np.dstack([ex * .9, ey * .9]), rough, trans, shadow=.45)


# --------------------------------------------------------------------------
# The cells
# --------------------------------------------------------------------------

def sprig(cell, rng, sets, n, length, colours, spread=(.55, 1.0), stem_col=(.28, .27, .13), bend=None, rough=(.22, .5),
          start=.12, tip_leaf=True, fold=.35):
    """A twig rising from the cell's foot with n leaves set alternately along it, pointing up and out, crowded
    towards the tip, as cut for a garland."""
    bend = rng.uniform(-.25, .25) if bend is None else bend
    top = .56
    pts = [(S / 2 + bend * S * .3 * (f ** 2), S - 4 - f * S * top) for f in np.linspace(0, 1, 12)]
    cell.stem(pts, 7, 3, stem_col)
    order = list(range(n))
    for i in order:
        f = start + (1 - start) * (i / max(n - 1, 1)) ** .8 * .92
        j = min(int(f * 11), 10)
        p = np.array(pts[j]) + (np.array(pts[j + 1]) - np.array(pts[j])) * (f * 11 - j)
        side = 1 if i % 2 else -1
        ang = side * rng.uniform(*spread) * (1.0 - .45 * f) + bend * .4
        ls, k = sets[rng.randrange(len(sets))]
        col = colours[rng.randrange(len(colours))]
        L = min(length * S * rng.uniform(.82, 1.08), (p[1] - 14) / max(math.cos(ang), .35))     # kept inside the cell
        cell.leaf(ls, k if k is not None else rng.randrange(64), p, ang, L, col, flip=rng.random() < .5, rough=rough, fold=fold)
    if tip_leaf:
        ls, k = sets[0]
        p = pts[-2]
        cell.leaf(ls, rng.randrange(64), p, bend * .5 + rng.uniform(-.1, .1), min(length * S * .9, p[1] - 14), colours[0],
                  flip=rng.random() < .5, rough=rough, fold=fold)


def grapes(cell, rng):
    """A bunch hanging from its stalk (drawn stalk down: the card hangs it)."""
    cell.stem([(S / 2, S - 4), (S / 2 + 6, S - 60), (S / 2 + 2, S - 110)], 8, 5, (.32, .28, .15))
    balls = []
    for row in range(9):
        y = S - 110 - row * 38
        width = 150 * math.sin(math.pi * (row + 1.5) / 11) * (1 - row / 14)
        m = max(1, int(width / 34) + 1)
        for i in range(m):
            x = S / 2 + (i - (m - 1) / 2) * 36 + rng.uniform(-6, 6)
            balls.append((x, y + rng.uniform(-6, 6)))
    rng.shuffle(balls)
    for x, y in sorted(balls, key=lambda b: -b[1]):
        cell.ball(x, y, rng.uniform(19, 23), (.20, .06, .20), rough=.45, trans=.25, bloom=rng.uniform(.15, .35))
    vine = LEAVES["ivy"]
    cell.leaf(vine, 1, (S / 2 + 4, S - 100), -1.2, 210, (.22, .30, .12), flip=True)


def rose(cell, rng):
    """A full rose seen from the front: rings of cupped petals round a tight heart, deep rose red."""
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    cx, cy, R = S / 2, S / 2, S * .46
    dx, dy = xx - cx, yy - cy
    r = np.hypot(dx, dy) / R
    phi = np.arctan2(dy, dx)
    rgb = np.zeros((S, S, 3), np.float32)
    a = np.zeros((S, S), np.float32)
    n = np.zeros((S, S, 2), np.float32)
    base = np.array((.66, .07, .17), np.float32)
    rings = [(1.0, 5, .0), (.80, 5, .6), (.62, 5, 1.3), (.46, 4, .4), (.32, 4, 1.1), (.20, 3, .2)]
    for rr, k, ph in rings:                          # outer petals first, each ring over the last
        petal = (phi * k / (2 * math.pi) + ph + 10) % 1.0          # 0..1 across a petal
        edge = rr * (.86 + .14 * np.sin(math.pi * petal) ** .5)    # rounded petal tips
        inside = np.clip((edge - r) * R * .5, 0, 1)
        depth = np.clip(r / edge, 0, 1)
        light = .45 + .55 * depth ** 1.5 * (.75 + .25 * np.sin(math.pi * petal))    # bright rims, dark cups
        shade = np.clip(1 - .55 * np.exp(-((petal - .02) % 1.0) * 14), .3, 1)       # the overlap of the next petal
        c = base * (light * shade)[..., None] * (1 - .35 * (1 - rr))
        rgb = c * inside[..., None] + rgb * (1 - inside[..., None])
        tilt = (depth - .55) * 1.4
        nn = np.dstack([np.cos(phi) * tilt, np.sin(phi) * tilt])
        n = nn * inside[..., None] + n * (1 - inside[..., None])
        a = np.maximum(a, inside)
    heart = np.clip((.12 - r) * R * .5, 0, 1)
    rgb = rgb * (1 - heart[..., None]) + np.array((.30, .02, .07)) * heart[..., None]
    cell.over(slice(0, S), slice(0, S), rgb.astype(np.float32), a, n.astype(np.float32), .55, .7, shadow=0)


def noise(rng, shape, scales):
    out = np.zeros(shape, np.float32)
    for s, w in scales:
        out += w * ndimage.gaussian_filter(np.random.default_rng(rng.randrange(1 << 30)).standard_normal(shape).astype(np.float32), s)
    return out / max(np.abs(out).max(), 1e-6)


def skin(cell, rng, kind):
    """The whole cell filled with fruit skin: u round the fruit, v from the stalk (top row) to the eye."""
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / S
    if kind == "apple":                  # a red blush on one side over yellow-green, in streaks, with pale dots
        streak = ndimage.gaussian_filter(np.random.default_rng(3).standard_normal((S, S)).astype(np.float32), (14, 1.5))
        streak /= np.abs(streak).max()
        blush = np.clip(.5 + .5 * np.cos((xx - .5) * 2 * math.pi) + .35 * streak, 0, 1) ** 1.2
        rgb = (np.array((.74, .62, .22)) * (1 - blush[..., None]) + np.array((.58, .07, .05)) * blush[..., None])
        dots = (np.random.default_rng(4).random((S, S)) > .996).astype(np.float32)
        dots = np.clip(ndimage.gaussian_filter(dots, 1.2) * 12, 0, 1)
        rgb = rgb * (1 - .5 * dots[..., None]) + .5 * dots[..., None] * np.array((.85, .78, .45))
        rough, n = .32, np.zeros((S, S, 2), np.float32)
    else:                                # pomegranate: leathery, mottled madder red, rougher
        m = noise(rng, (S, S), [(30, 1.0), (6, .5), (1.5, .2)])
        rgb = np.array((.56, .12, .07)) * (1 + .25 * m[..., None]) + np.array((.10, .07, .03)) * np.clip(m, 0, 1)[..., None]
        bump = noise(rng, (S, S), [(3, 1.0)])
        n = np.dstack(np.gradient(bump * 2.0)[::-1]).astype(np.float32) * 4
        rough = .5
    # darker towards the stalk and the eye
    rgb = rgb * (.65 + .35 * np.clip(np.sin(math.pi * np.clip(yy * 1.05, 0, 1)), 0, 1) ** .4)[..., None]
    cell.over(slice(0, S), slice(0, S), np.clip(rgb, 0, 1).astype(np.float32), np.ones((S, S), np.float32), n, rough, .05, shadow=0)


def mass(cell, rng):
    """The garland's core: leaves bound so close that nothing shows between them, dark in the depths."""
    cell.rgb[:] = (.05, .08, .03)
    cell.a[:] = 1.0
    cell.r[:] = .6
    cell.t[:] = .4
    for i in range(170):
        x, y = rng.uniform(-40, S + 40), rng.uniform(0, S + 120)
        ls = LEAVES["laurel_b" if rng.random() < .5 else "laurel_a"]
        cell.leaf(ls, rng.randrange(64), (x, y), rng.uniform(-.5, .5), rng.uniform(150, 210),
                  [c * rng.uniform(.6, 1.0) for c in LAUREL], flip=rng.random() < .5, shadow=.5)
    cell.a[:] = 1.0


def blossom(cell, rng):
    """A myrtle-like sprig in flower: small leaves, white five-petalled flowers with yellow hearts."""
    sprig(cell, rng, [(LEAVES["laurel_c"], None)], 9, .22, [(.22, .30, .13)], spread=(.5, .9), tip_leaf=False)
    for i in range(7):
        cx, cy = S / 2 + rng.uniform(-150, 150), rng.uniform(70, 330)
        rad = rng.uniform(26, 34)
        w = cell.window(cx, cy, rad + 3)
        ys, xs, xx, yy = w
        dx, dy = xx - cx, yy - cy
        r, phi = np.hypot(dx, dy) / rad, np.arctan2(dy, dx) + rng.uniform(0, 6.3)
        edge = .55 + .45 * np.abs(np.cos(phi * 2.5)) ** .6
        a = np.clip((edge - r) * rad * .6, 0, 1)
        heart = np.clip((.28 - r) * rad * .6, 0, 1)
        col = np.array((.92, .90, .84)) * (.8 + .2 * r)[..., None]
        col = col * (1 - heart[..., None]) + np.array((.85, .70, .20)) * heart[..., None]
        cell.over(ys, xs, col.astype(np.float32), a, np.dstack([dx / rad * .5, dy / rad * .5]).astype(np.float32), .5, .8, shadow=.3)


def acorns(cell, rng, n=3):
    for i in range(n):
        cx, cy = S / 2 + rng.uniform(-90, 90), rng.uniform(140, 300)
        cell.ball(cx, cy + 12, 22, (.45, .36, .14), rough=.35, trans=.05)
        w = cell.window(cx, cy - 6, 26)
        ys, xs, xx, yy = w
        d = np.hypot((xx - cx) / 25, (yy - cy + 4) / 17)
        a = np.clip((1 - d) * 18, 0, 1) * (yy < cy + 6)
        tex = .7 + .3 * np.sin(xx * 1.3) * np.sin(yy * 1.3)
        cell.over(ys, xs, (np.array((.32, .26, .14)) * tex[..., None]).astype(np.float32), a.astype(np.float32),
                  np.zeros(a.shape + (2,), np.float32), .8, .05, shadow=.3)


def berries(cell, rng, n=9):
    cx, cy = S / 2 + rng.uniform(-60, 60), rng.uniform(120, 200)
    for i in range(n):
        a = i * 2.4
        rr = 32 * math.sqrt(i / n)
        cell.stem([(cx, cy + 50), (cx + rr * math.cos(a), cy + rr * math.sin(a))], 3, 2, (.25, .28, .12))
    for i in range(n):
        a = i * 2.4
        rr = 32 * math.sqrt(i / n)
        cell.ball(cx + rr * math.cos(a), cy + rr * math.sin(a), 13, (.06, .06, .08), rough=.3, trans=.05)


LEAVES = {}


def make():
    for key, name in (("laurel_a", "LeafSet003"), ("laurel_b", "LeafSet022"), ("laurel_c", "LeafSet013"),
                      ("oak", "LeafSet016"), ("ivy", "LeafSet017")):
        LEAVES[key] = LeafSet(name)
    L = LEAVES
    lau = [(L["laurel_a"], None), (L["laurel_b"], None), (L["laurel_b"], None)]
    rng = __import__("random").Random(11)
    atlas = np.zeros((COLS * S, COLS * S, 4), np.float32)
    data = np.zeros((COLS * S, COLS * S, 4), np.float32)
    for idx, name in enumerate(CELLS):
        c = Cell()
        if name == "laurel_a":
            sprig(c, rng, lau, 7, .40, [LAUREL, LAUREL, LAUREL_PALE])
        elif name == "laurel_b":
            sprig(c, rng, lau, 9, .36, [LAUREL, LAUREL_PALE, LAUREL])
        elif name == "laurel_c":
            sprig(c, rng, [(L["laurel_b"], None), (L["laurel_c"], None), (L["laurel_a"], None)], 9, .40, [LAUREL, LAUREL_PALE])
        elif name == "laurel_d":            # going over: a few yellowed leaves
            sprig(c, rng, lau, 8, .38, [LAUREL, YELLOWED, LAUREL_PALE, LAUREL])
        elif name == "laurel_e":            # a bunch, many leaves from near one point: the bound look of the carvings
            sprig(c, rng, lau, 13, .40, [LAUREL, LAUREL, LAUREL_PALE], spread=(.15, .75), start=.05)
        elif name == "laurel_f":
            sprig(c, rng, lau, 12, .40, [LAUREL, LAUREL_PALE, LAUREL], spread=(.2, .8), start=.08)
        elif name == "oak_a":
            sprig(c, rng, [(L["oak"], None)], 6, .42, [OAK, (.36, .42, .15)], rough=(.45, .75), spread=(.4, .9), fold=.2)
        elif name == "oak_b":
            sprig(c, rng, [(L["oak"], None)], 5, .40, [OAK, (.27, .35, .12)], rough=(.45, .75), spread=(.4, .9), fold=.2)
            acorns(c, rng)
        elif name == "ivy_a":
            sprig(c, rng, [(L["ivy"], None)], 6, .38, [IVY, (.19, .28, .12)], rough=(.2, .45), spread=(.6, 1.2), fold=.15,
                  stem_col=(.30, .22, .16))
        elif name == "ivy_b":
            sprig(c, rng, [(L["ivy"], None)], 5, .36, [IVY, (.20, .30, .12)], rough=(.2, .45), spread=(.6, 1.2), fold=.15,
                  stem_col=(.30, .22, .16))
            berries(c, rng)
        elif name == "grapes":
            grapes(c, rng)
        elif name == "rose":
            rose(c, rng)
        elif name in ("apple", "pomegranate"):
            skin(c, rng, name)
        elif name == "mass":
            mass(c, rng)
        elif name == "blossom":
            blossom(c, rng)
        if name not in ("apple", "pomegranate", "mass"):
            e = np.minimum(np.arange(S), np.arange(S)[::-1]).astype(np.float32)
            c.a *= np.clip(np.minimum.outer(e, e) / 10.0, 0, 1)        # nothing cut straight at the cell's edge
        a = c.a
        # the layers were laid over nothing, so colour and normals are premultiplied: divide, and flood them out
        # under the transparent parts so that the smaller mips keep the leaves' colour
        straight = lambda v: v / np.maximum(a, 1e-3)[..., None]
        rgb, n = straight(c.rgb), straight(c.n)
        if a.min() < 1:
            fill_rgb, fill_n, done = np.zeros_like(rgb), np.zeros_like(n), np.zeros(a.shape, bool)
            for sigma in (2, 6, 18, 50, 120):
                wgt = ndimage.gaussian_filter(a, sigma)
                take = ~done & (wgt > 1e-3)
                for dst, src, k in ((fill_rgb, c.rgb, 3), (fill_n, c.n, 2)):
                    for i in range(k):
                        dst[..., i] = np.where(take, ndimage.gaussian_filter(src[..., i], sigma) / np.maximum(wgt, 1e-6), dst[..., i])
                done |= take
            fill_rgb[~done] = (.12, .16, .07)
            solid = (a > .02)[..., None]
            rgb, n = np.where(solid, rgb, fill_rgb), np.where(solid, n, fill_n * .3)
        nz = np.sqrt(np.clip(1 - (n ** 2).sum(-1), 0, 1))
        nl = np.sqrt((n ** 2).sum(-1) + nz ** 2)
        nx, ny = n[..., 0] / np.maximum(nl, 1e-6), n[..., 1] / np.maximum(nl, 1e-6)
        big = np.hypot(nx, ny) > .9                       # keep the normals well above the face
        nx, ny = np.where(big, nx * .9, nx), np.where(big, ny * .9, ny)
        r, col = divmod(idx, COLS)
        atlas[r * S:(r + 1) * S, col * S:(col + 1) * S] = np.dstack([np.clip(rgb, 0, 1), a])
        data[r * S:(r + 1) * S, col * S:(col + 1) * S] = np.dstack([nx * .5 + .5, ny * .5 + .5, np.clip(c.r / np.maximum(a, 1e-3), .05, 1), np.clip(c.t / np.maximum(a, 1e-3), 0, 1)])
    os.makedirs(OUT, exist_ok=True)
    Image.fromarray((atlas * 255 + .5).astype(np.uint8), "RGBA").save(os.path.join(OUT, "GarlandAtlas.png"))
    Image.fromarray((data * 255 + .5).astype(np.uint8), "RGBA").save(os.path.join(OUT, "GarlandData.png"))
    # a preview on grey, for the eye
    prev = atlas[..., :3] * atlas[..., 3:] + .35 * (1 - atlas[..., 3:])
    Image.fromarray((prev * 255).astype(np.uint8)).resize((1024, 1024)).save(os.path.join(OUT, "GarlandAtlas_preview.jpg"), quality=88)
    print("written", OUT)


if __name__ == "__main__":
    make()

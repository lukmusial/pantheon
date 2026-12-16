"""Trees, shrubs and grass tufts for the surroundings (blender/surroundings.py places them).

Every species is grown from a seed in a few variants: a trunk that tapers, leans and wanders, limbs and branches
off it, and foliage as cards at the branch tips. A card is a quad showing a sprig cut out of the foliage atlas,
its base at the twig, so that a crown is a few hundred sprigs, not a lump. The species:

    pine      Pinus pinea, the umbrella pine: a tall bare trunk, often leaning or forked, under a flat crown of
              needle tufts gathered in clouds at the ends of the limbs
    cypress   Cupressus sempervirens: a narrow dark spindle of scale-leaved sprays
    holm      Quercus ilex, the holm oak: a short trunk and a dense, dark, rounded crown of small leaves
    plane     Platanus x hispanica: a straight mottled trunk, rising limbs, a tall open crown of big leaves
    oleander  a many-stemmed shrub of narrow leaves, some in flower
    laurel    Laurus nobilis: a rounded bush, or clipped as a hedge in the past's gardens
    young     a young or small broad-leaved tree

The atlas (assets/textures/Foliage/FoliageAtlas.png, 4 x 2 cells) is put together here from ambientCG's leaf
sets (CC0; reference/sources.md) and, for the pine, drawn needle by needle: make_atlas() writes it when it is
missing. Each cell holds one sprig standing on the middle of its bottom edge.

The kit cannot carry what cards need: finish() welds, gives every face the jointless UVs and a random colour
per island. So the foliage and tuft meshes enter the kit as a placeholder and dress() swaps their real data in
after finish(), with their own normals (bent outwards from the crown, so a crown shades as a whole) and two UV
sets: the atlas in the first, and in the second how deep the card sits in the crown and a random number per
card, for the material's shade and tint. Values that mean something go in U: Unreal turns V over on import. Bark goes through the kit as ordinary closed tubes.
"""

import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))      # when run alone, to make the atlas
import kit as K  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TEXTURES = os.path.join(ROOT, "assets", "textures")
ATLAS = os.path.join(TEXTURES, "Foliage", "FoliageAtlas.png")
COLS, ROWS, CELL_PX = 4, 2, 1024
CELLS = {"pine": 0, "pine2": 1, "cypress": 2, "holm": 3, "plane": 4, "laurel": 5, "oleander": 6, "young": 7}
Z = Vector((0.0, 0.0, 1.0))

OWN = {}            # mesh name: (verts, triangles, uv0, uv1, normals), swapped in by dress()


# --------------------------------------------------------------------------
# The foliage atlas
# --------------------------------------------------------------------------

def _load(path):
    """An image file as a float array, top row first, RGBA in the file's own (sRGB) values."""
    img = bpy.data.images.load(path, check_existing=False)
    img.colorspace_settings.name = "Non-Color"            # read the stored values, no conversion
    w, h = img.size
    a = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(a)
    bpy.data.images.remove(img)
    return a.reshape(h, w, 4)[::-1].copy()


def _pieces(alpha, gap=6):
    """Bounding boxes (y0, y1, x0, x1) of the separate leaves or sprays in a leaf set laid out in rows."""
    def runs(v):
        on = np.flatnonzero(v > 0)
        if not len(on):
            return []
        out, s = [], on[0]
        for a, b in zip(on, on[1:]):
            if b - a > gap:
                out.append((s, a + 1))
                s = b
        out.append((s, on[-1] + 1))
        return [r for r in out if r[1] - r[0] > 20]
    m = alpha > .5
    boxes = []
    for y0, y1 in runs(m.sum(1)):
        for x0, x1 in runs(m[y0:y1].sum(0)):
            ys = np.flatnonzero(m[y0:y1, x0:x1].sum(1))
            boxes.append((y0 + ys[0], y0 + ys[-1] + 1, x0, x1))
    return boxes


class Leaves:
    """The cut-out leaves of one leaf set. axis "y": leaves stand stem down; "x": sprays lie base to the left."""

    def __init__(self, name, axis="y"):
        folder = os.path.join(TEXTURES, name + "_2K")
        col = _load(os.path.join(folder, name + "_2K-JPG_Color.jpg"))
        op = _load(os.path.join(folder, name + "_2K-JPG_Opacity.jpg"))[..., 0]
        self.rgba = np.dstack([col[..., :3], op])
        self.items = []
        for y0, y1, x0, x1 in _pieces(op):
            if axis == "y":
                base, tip = ((x0 + x1) / 2, y1), ((x0 + x1) / 2, y0)
            else:
                base, tip = (x0, (y0 + y1) / 2), (x1, (y0 + y1) / 2)
            self.items.append((np.array(base, float), np.array(tip, float), (x0 - 2, y0 - 2, x1 + 2, y1 + 2)))


def _sample(img, x, y):
    """Bilinear samples of img at float pixel positions; outside the image is transparent."""
    h, w = img.shape[:2]
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    out = np.zeros(x.shape + (img.shape[2],), np.float32)
    for dx, dy, wt in ((0, 0, (1 - fx) * (1 - fy)), (1, 0, fx * (1 - fy)), (0, 1, (1 - fx) * fy), (1, 1, fx * fy)):
        xx, yy = x0 + dx, y0 + dy
        ok = (xx >= 0) & (xx < w) & (yy >= 0) & (yy < h)
        v = np.zeros_like(out)
        v[ok] = img[yy[ok], xx[ok]]
        out += v * wt
    return out


def _over(dst, x0, y0, src):
    """Lay src (RGBA, straight alpha) over dst at (x0, y0), clipped to dst."""
    h, w = src.shape[:2]
    H, W = dst.shape[:2]
    ax, ay, bx, by = max(x0, 0), max(y0, 0), min(x0 + w, W), min(y0 + h, H)
    if ax >= bx or ay >= by:
        return
    s = src[ay - y0:by - y0, ax - x0:bx - x0]
    d = dst[ay:by, ax:bx]
    a = s[..., 3:4]
    d[..., :3] = s[..., :3] * a + d[..., :3] * (1 - a)
    d[..., 3:4] = a + d[..., 3:4] * (1 - a)


def stamp(cell, leaves, k, base, angle, length, tint=(1, 1, 1), flip=False):
    """Leaf k of a set, its stem at `base` (cell pixels), pointing `angle` radians from straight up, `length` long."""
    b, t, box = leaves.items[k % len(leaves.items)]
    ls = np.linalg.norm(t - b)
    us = (t - b) / ls
    rs = np.array((-us[1], us[0]))
    ud = np.array((math.sin(angle), -math.cos(angle)))         # image y runs down
    rd = np.array((-ud[1], ud[0]))
    scale = length / ls
    half = length * .62 + 4                                    # a window round the leaf's middle
    mid = np.array(base) + ud * length * .5
    x0, y0 = int(mid[0] - half), int(mid[1] - half)
    n = int(2 * half)
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    dx, dy = xx + x0 - base[0], yy + y0 - base[1]
    a = (dx * ud[0] + dy * ud[1]) / scale
    c = (dx * rd[0] + dy * rd[1]) / scale * (-1 if flip else 1)
    sx, sy = b[0] + a * us[0] + c * rs[0], b[1] + a * us[1] + c * rs[1]
    px = _sample(leaves.rgba, sx, sy)
    px[..., 3] *= (sx >= box[0]) & (sx < box[2]) & (sy >= box[1]) & (sy < box[3])     # this leaf only, not its neighbours
    px[..., :3] *= np.array(tint, np.float32)
    _over(cell, x0, y0, px)


def line(cell, p, q, w0, w1, colour, alpha=1.0):
    """A tapering stroke from p to q, antialiased: twigs, petioles and needles."""
    p, q = np.array(p, float), np.array(q, float)
    pad = max(w0, w1) + 2
    x0, y0 = int(min(p[0], q[0]) - pad), int(min(p[1], q[1]) - pad)
    x1, y1 = int(max(p[0], q[0]) + pad) + 1, int(max(p[1], q[1]) + pad) + 1
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = q - p
    L2 = max(d @ d, 1e-6)
    t = np.clip(((xx - p[0]) * d[0] + (yy - p[1]) * d[1]) / L2, 0, 1)
    dist = np.hypot(xx - p[0] - t * d[0], yy - p[1] - t * d[1])
    w = (w0 + (w1 - w0) * t) * .5
    a = np.clip(w - dist + .5, 0, 1) * alpha
    src = np.zeros((y1 - y0, x1 - x0, 4), np.float32)
    src[..., :3] = colour
    src[..., 3] = a
    _over(cell, x0, y0, src)


def _twig(cell, rng, base, angle, length, width, colour, kinks=4):
    """A wandering twig; returns its points."""
    pts = [np.array(base, float)]
    a = angle
    for i in range(kinks):
        a += rng.uniform(-.18, .18)
        pts.append(pts[-1] + length / kinks * np.array((math.sin(a), -math.cos(a))))
    for i, (p, q) in enumerate(zip(pts, pts[1:])):
        line(cell, p, q, width * (1 - i / kinks * .7), width * (1 - (i + 1) / kinks * .7), colour)
    return pts


def _pine_cell(cell, rng, shoots):
    """Umbrella pine: a branching twig whose shoots end in small brushes of needles, 10-18 cm long, that point
    forwards and up; many brushes, so that a crown reads as a rough mass of needles, not as a few fans."""
    S = CELL_PX
    wood = (.30, .22, .16)
    main = _twig(cell, rng, (S / 2, S - 6), rng.uniform(-.15, .15), .55 * S, 11, wood, 4)
    tips = []
    for j in range(shoots):
        p = main[rng.randrange(1, len(main))]
        a = rng.uniform(-1.1, 1.1)
        pts = _twig(cell, rng, p, a, rng.uniform(.15, .38) * S, 6, wood, 3)
        tips.append((pts[-1], (pts[-1] - pts[-2]) / np.linalg.norm(pts[-1] - pts[-2])))
    tips.append((main[-1], (main[-1] - main[-2]) / np.linalg.norm(main[-1] - main[-2])))
    for tip, d in tips:
        ang = math.atan2(d[0], -d[1])
        for k in range(95):
            s = rng.uniform(0, .6)
            root = tip - d * s * .12 * S
            spread = rng.gauss(0, .7) * (1.25 - s)
            L = rng.uniform(.09, .15) * S
            e = root + L * np.array((math.sin(ang + spread), -math.cos(ang + spread)))
            g = rng.uniform(.65, 1.15)
            colour = (.17 * g, .27 * g + rng.uniform(-.02, .03), .09 * g)
            line(cell, root, e, 3.4, 1.2, colour, .95)


def _sprigs(cell, rng, leaves, n, leaf_len, tint, spread=1.0, twig=(.30, .26, .18), under=None, stems=3, petiole=0.0):
    """A broad-leaved sprig: a few twigs from the base, leaves along their outer halves, alternately left and right."""
    S = CELL_PX
    for j in range(stems):
        a0 = rng.uniform(-.55, .55) * spread
        pts = _twig(cell, rng, (S / 2 + rng.uniform(-30, 30), S - 6), a0, rng.uniform(.5, .78) * S, 10, twig, 5)
        for k in range(n // stems):
            f = rng.uniform(.12, 1.0) ** .8
            i = min(int(f * (len(pts) - 1)), len(pts) - 2)
            p = pts[i] + (pts[i + 1] - pts[i]) * rng.random()
            d = pts[i + 1] - pts[i]
            ang = math.atan2(d[0], -d[1]) + (1 if k % 2 else -1) * rng.uniform(.5, 1.25)
            L = leaf_len * S * rng.uniform(.75, 1.15)
            g = rng.uniform(.8, 1.15)
            t = tuple(c * g for c in (under if under and rng.random() < .22 else tint))
            if petiole:
                q = p + petiole * S * np.array((math.sin(ang), -math.cos(ang)))
                line(cell, p, q, 4, 2.5, twig)
                p = q
            stamp(cell, leaves, rng.randrange(99), p, ang, L, t, rng.random() < .5)
        # one leaf at the tip
        d = pts[-1] - pts[-2]
        stamp(cell, leaves, rng.randrange(99), pts[-1], math.atan2(d[0], -d[1]), leaf_len * S, tint, rng.random() < .5)


def _cypress_cell(cell, rng, sprays):
    """Italian cypress: dense flat sprays of scale leaves crowding up a stem."""
    S = CELL_PX
    pts = _twig(cell, rng, (S / 2, S - 4), 0.0, .85 * S, 12, (.28, .22, .16), 5)
    for k in range(56):
        f = rng.uniform(0, 1)
        i = min(int(f * (len(pts) - 1)), len(pts) - 2)
        p = pts[i] + (pts[i + 1] - pts[i]) * rng.random()
        side = 1 if k % 2 else -1
        ang = side * rng.uniform(.15, .75) * (1.1 - f * .6)
        g = rng.uniform(.75, 1.1)
        stamp(cell, sprays, rng.randrange(99), p, ang, rng.uniform(.30, .48) * S * (1.1 - f * .45), (.40 * g, .52 * g, .34 * g), rng.random() < .5)


def _blossom(cell, rng, n, colour):
    """Oleander flowers: small clusters of pink dots near the sprig's tips."""
    S = CELL_PX
    for _ in range(n):
        c = np.array((S / 2 + rng.gauss(0, S * .16), S * rng.uniform(.12, .45)))
        for _ in range(9):
            p = c + np.array((rng.gauss(0, 18), rng.gauss(0, 18)))
            line(cell, p, p + np.array((rng.uniform(-3, 3), rng.uniform(-3, 3))), 15, 13, tuple(v * rng.uniform(.85, 1.1) for v in colour))


def _dilate(img):
    """Spread the leaves' colour into the transparent background, so that mip maps and filtering show no dark rims."""
    a = img[..., 3:4]
    rgb = img[..., :3] * a
    acc, w = rgb.copy(), a.copy()
    out = img.copy()
    k = 1
    while k < 256:                                  # successively wider box blurs, nearest result wins
        acc = (acc + np.roll(acc, k, 0) + np.roll(acc, -k, 0) + np.roll(acc, k, 1) + np.roll(acc, -k, 1)) / 5
        w = (w + np.roll(w, k, 0) + np.roll(w, -k, 0) + np.roll(w, k, 1) + np.roll(w, -k, 1)) / 5
        k *= 2
    fill = acc / np.maximum(w, 1e-4)
    out[..., :3] = np.where(a > .02, img[..., :3], fill)
    return out


def make_atlas(path=ATLAS, force=False):
    """Draw the foliage atlas (4096 x 2048, RGBA) from the leaf sets; skipped when it exists."""
    if os.path.exists(path) and not force:
        return path
    try:
        holm, plane, narrow, young, spray = (Leaves("LeafSet022"), Leaves("LeafSet010"), Leaves("LeafSet013"),
                                             Leaves("LeafSet024"), Leaves("LeafSet019", axis="x"))
    except (RuntimeError, OSError) as e:
        print("foliage atlas not made, leaf sets missing:", e)
        return None
    rng = random.Random(7)
    S = CELL_PX
    atlas = np.zeros((ROWS * S, COLS * S, 4), np.float32)
    for name, i in CELLS.items():
        cell = np.zeros((S, S, 4), np.float32)
        if name == "pine":
            _pine_cell(cell, rng, 12)
        elif name == "pine2":
            _pine_cell(cell, rng, 16)
        elif name == "cypress":
            _cypress_cell(cell, rng, spray)
        elif name == "holm":       # small dark leathery leaves, felted grey beneath
            _sprigs(cell, rng, holm, 220, .11, (.34, .42, .27), under=(.70, .74, .62), stems=5)
        elif name == "plane":      # big palmate leaves on long stalks
            _sprigs(cell, rng, plane, 26, .23, (.62, .70, .50), spread=.9, stems=4, petiole=.04)
        elif name == "laurel":     # glossy dark lance-shaped leaves, crowded
            _sprigs(cell, rng, holm, 90, .15, (.46, .56, .38), stems=4)
        elif name == "oleander":   # narrow grey-green leaves, pink flowers
            _sprigs(cell, rng, narrow, 60, .26, (.58, .70, .52), stems=4)
            _blossom(cell, rng, 4, (.92, .45, .58))
        elif name == "young":      # light rounded leaves
            _sprigs(cell, rng, young, 54, .15, (.80, .86, .70), spread=1.1, stems=4, petiole=.02)
        e = np.minimum(np.arange(S), np.arange(S)[::-1]).astype(np.float32)
        cell[..., 3] *= np.clip(np.minimum.outer(e, e) / 24.0, 0, 1)      # no sprig cut straight at the cell's edge
        cell = _dilate(cell)
        r, c = divmod(i, COLS)
        atlas[r * S:(r + 1) * S, c * S:(c + 1) * S] = cell
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = bpy.data.images.new("FoliageAtlas", COLS * S, ROWS * S, alpha=True)
    img.colorspace_settings.name = "Non-Color"           # write the values as they are (they are sRGB already)
    img.alpha_mode = "STRAIGHT"
    img.pixels.foreach_set(np.clip(atlas[::-1], 0, 1).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print("foliage atlas written:", path)
    return path


def cell_uv(name):
    """The atlas cell of a sprig as (u0, v0, u1, v1) in Blender's UVs (v up), a little inset."""
    r, c = divmod(CELLS[name], COLS)
    e = .004
    return c / COLS + e, 1 - (r + 1) / ROWS + e, (c + 1) / COLS - e, 1 - r / ROWS - e


# --------------------------------------------------------------------------
# Skeletons
# --------------------------------------------------------------------------

def frames(pts):
    """A side vector per point, carried along the line without twisting."""
    tang = [(pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(len(pts))]
    s = tang[0].cross(Z)
    s = s.normalized() if s.length > 1e-4 else Vector((1, 0, 0))
    out = [s]
    for a, b in zip(tang, tang[1:]):
        s = a.rotation_difference(b) @ s
        out.append(s)
    return tang, out


def tube(m, pts, radii, sides, seed=0.0, flare=0.0):
    """A closed tapering tube along pts; the bark ripples a little, and `flare` swells the foot into roots."""
    tang, side = frames(pts)
    rings = []
    for i, (p, r) in enumerate(zip(pts, radii)):
        t = tang[i]
        s = side[i]
        u = t.cross(s)
        ring = []
        for k in range(sides):
            a = math.tau * k / sides
            rr = r * (1 + .08 * noise.noise(Vector((math.cos(a) * 2.0, math.sin(a) * 2.0, p.z * .7 + seed))))
            if flare and i < 2:
                rr *= 1 + flare * (1 - i / 2) * (.6 + .4 * math.cos(a * 3 + seed))
            ring.append(tuple(p + rr * (math.cos(a) * s + math.sin(a) * u)))
        rings.append(ring)
    m.sweep(rings)


class Branch:
    def __init__(self, pts, r0, r1, level):
        self.pts, self.r0, self.r1, self.level = pts, r0, r1, level

    def radii(self):
        n = len(self.pts) - 1
        return [self.r0 + (self.r1 - self.r0) * (i / n) ** .8 for i in range(n + 1)]

    def at(self, f):
        """Point and direction a fraction f along the branch."""
        n = len(self.pts) - 1
        i = min(int(f * n), n - 1)
        q = f * n - i
        p = self.pts[i].lerp(self.pts[i + 1], q)
        return p, (self.pts[i + 1] - self.pts[i]).normalized(), self.r0 + (self.r1 - self.r0) * f ** .8


def grow(rng, p0, d0, length, r0, r1, level, step=1.2, up=0.0, wander=.12, seed=0.0):
    """A branch that bends towards `up` (positive: rises, negative: droops) and wanders by noise."""
    n = max(2, int(length / step))
    pts, d = [Vector(p0)], Vector(d0).normalized()
    for i in range(n):
        w = noise.noise_vector(pts[-1] * .35 + Vector((seed, seed * 1.7, seed * .3)))
        d = (d + Z * up / n * 2.0 + w * wander).normalized()
        pts.append(pts[-1] + d * length / n)
    return Branch(pts, r0, r1, level)


def spread_dir(azimuth, elevation):
    """A direction at an azimuth (radians round Z) and an elevation above the horizontal."""
    ce = math.cos(elevation)
    return Vector((ce * math.cos(azimuth), ce * math.sin(azimuth), math.sin(elevation)))


# --------------------------------------------------------------------------
# Cards
# --------------------------------------------------------------------------

class Tree:
    def __init__(self):
        self.branches, self.cards, self.flare = [], [], .35

    def card(self, base, along, w, h, cell, centre, radii, face=None, roll=1.2, rng=None):
        """A sprig card from `base` along `along`. Its face is turned to show as much as it can upwards and
        outwards, then rolled at random about its length; `centre` and `radii` give the crown's ellipsoid,
        which bends the normals and says how deep inside the card sits."""
        along = along.normalized()
        out = Vector([(base[i] - centre[i]) / radii[i] ** 2 for i in range(3)])
        want = face if face is not None else out.normalized() + Z * .6
        n = want - along * want.dot(along)
        n = n.normalized() if n.length > 1e-4 else along.orthogonal().normalized()
        if rng:
            ang = rng.uniform(-roll, roll)
            n = (n * math.cos(ang) + along.cross(n) * math.sin(ang)).normalized()
        depth = 1 - min(1.0, math.sqrt(sum(((base[i] - centre[i]) / radii[i]) ** 2 for i in range(3))))
        self.cards.append((Vector(base), along, n, w, h, cell, Vector(centre), Vector(radii), depth))


def cloud(t, rng, centre, radii, count, size, cell, bottom=.35, lift=0.0, up_bias=.5, flat=False):
    """Cards scattered through an ellipsoidal cloud of foliage, most near its surface and on its upper half,
    pointing outwards. flat: the umbrella pine's tufts, which mostly lie flat and face the sky, the rest
    standing round the cloud's rim."""
    c, r = Vector(centre), Vector(radii)
    for _ in range(count):
        while True:
            v = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
            if v.z > -bottom:
                break
        depth = rng.uniform(.5, 1.0) ** .6
        p = c + Vector((v.x * r.x, v.y * r.y, v.z * r.z)) * depth
        out = Vector((v.x / r.x, v.y / r.y, v.z / r.z)).normalized()
        along = (out + Vector((rng.gauss(0, .45), rng.gauss(0, .45), rng.gauss(0, .3) + lift))).normalized()
        face = out + Z * up_bias
        if flat and rng.random() < .65:
            along = Vector((along.x, along.y, rng.uniform(.05, .45))).normalized()
            face = Z + out * .3
        s = size * rng.uniform(.8, 1.2)
        t.card(p - along * s * .3, along, s, s, cell, c, r, face=face, rng=rng, roll=.9 if flat else 1.2)


# --------------------------------------------------------------------------
# Species
# --------------------------------------------------------------------------

def pine(rng, v):
    """Pinus pinea. Variants: 0 upright, 1 leaning hard, 2 forked low into two leaders, 3 tall and bent.
    The crown is a disc of foliage clouds spread evenly over its radius, each fed by a branch from one of the
    limbs that fan out from the top of the trunk: the flat, lumpy umbrella, darker underneath."""
    t = Tree()
    H = (15.0, 13.5, 12.5, 19.0)[v % 4] * rng.uniform(.95, 1.05)
    lean = (.06, .30, .10, .16)[v % 4]
    az = rng.uniform(0, math.tau)
    fork = (.66, .64, .42, .74)[v % 4] * H
    R = H * (.42, .40, .48, .34)[v % 4]
    thick = rng.uniform(3.0, 4.2)
    d = Vector((math.cos(az) * lean, math.sin(az) * lean, 1.0)).normalized()
    trunk = grow(rng, (0, 0, -.8), d, fork + .8, H * .028, H * .018, 0, step=1.3, up=lean * .8, wander=.05, seed=v * 3.1)
    t.branches.append(trunk)
    top, top_d, rt = trunk.at(1.0)
    tops = [(top, top_d, rt)]
    if v % 4 == 2:                    # two leaders, leaning apart
        tops = []
        for s in (-1, 1):
            a = az + s * 1.4
            ld = grow(rng, top - top_d * .3, spread_dir(a, math.radians(62)), (H - fork) * .75, rt * .8, rt * .5, 0, step=1.2, up=.2, seed=s)
            t.branches.append(ld)
            tops.append(ld.at(1.0))
    cz = H - thick * .55
    cx, cy = sum(p.x for p, _, _ in tops) / len(tops), sum(p.y for p, _, _ in tops) / len(tops)
    centres = []
    tries = 0
    while len(centres) < (12, 11, 13, 10)[v % 4] and tries < 2000:
        tries += 1
        r, a = R * .80 * math.sqrt(rng.random()), rng.uniform(0, math.tau)
        p = Vector((cx + r * math.cos(a), cy + r * math.sin(a), cz + .9 * (1 - (r / R) ** 2) + rng.uniform(-.35, .35)))
        if all((p - q).length > R * .33 for q in centres):
            centres.append(p)
    limbs = (4, 4, 2, 5)[v % 4]
    groups = [[] for _ in range(limbs)]
    for p in centres:                  # each cloud hangs from the limb pointing nearest its way
        a = math.atan2(p.y - cy, p.x - cx)
        groups[int(((a - az) / math.tau % 1.0) * limbs)].append(p)
    for k, group in enumerate(groups):
        if not group:
            continue
        src, sd, sr = tops[k % len(tops)]
        aim = sum(group, Vector()) / len(group)
        dv = aim - src
        reach = dv.length * rng.uniform(.5, .65)
        limb = grow(rng, src - sd * .3, dv.normalized(), reach, sr * .85, sr * .45, 1, step=1.2, up=.15, wander=.09, seed=k + v * 7.0)
        t.branches.append(limb)
        end, _, er = limb.at(1.0)
        for j, c in enumerate(group):
            dd = c - end - Vector((0, 0, .5))
            b = grow(rng, end, dd.normalized(), dd.length, er * .8, .035, 2, step=1.0, up=.25, wander=.15, seed=j + k * 3 + v)
            t.branches.append(b)
            for q in (.7,):            # a side shoot into the cloud
                p, bd, br = b.at(q)
                t.branches.append(grow(rng, p, (bd + spread_dir(rng.uniform(0, math.tau), .3)).normalized(), rng.uniform(1.0, 2.0), br * .7, .02, 3,
                                       step=.7, up=.3))
    for c in centres:
        cr = (rng.uniform(2.4, 3.1), rng.uniform(2.4, 3.1), rng.uniform(1.3, 1.7))
        cloud(t, rng, c, cr, 46, 2.1, "pine" if rng.random() < .5 else "pine2", bottom=.55, flat=True, up_bias=1.2)
    # the underside: flat tufts facing down, so the umbrella is closed and dark from below
    for _ in range(48):
        r, a = R * .78 * math.sqrt(rng.random()), rng.uniform(0, math.tau)
        p = Vector((cx + r * math.cos(a), cy + r * math.sin(a), cz - .7 + rng.uniform(-.3, .3)))
        along = Vector((math.cos(a), math.sin(a), -.15)).normalized()
        t.card(p - along * .6, along, 2.0, 2.0, "pine2", Vector((cx, cy, cz)), (R, R, thick), face=-Z, roll=.5, rng=rng)
    # a few dead stubs low on the trunk: the tree sheds its lower limbs
    for k in range(rng.randrange(2, 5)):
        p, dd, r = trunk.at(rng.uniform(.35, .85))
        t.branches.append(grow(rng, p, spread_dir(rng.uniform(0, math.tau), rng.uniform(-.1, .4)), rng.uniform(.4, 1.0), r * .35, .02, 3, step=.5))
    return t


def cypress(rng, v):
    """Cupressus sempervirens. Variants: 0 slim, 1 broad, 2 wavering and bent, 3 forked at the top."""
    t = Tree()
    t.flare = .2
    H = (17.0, 14.0, 15.5, 16.5)[v % 4] * rng.uniform(.95, 1.05)
    Rm = (1.15, 1.75, 1.35, 1.4)[v % 4]
    bend = (.0, .03, .10, .03)[v % 4]
    az = rng.uniform(0, math.tau)
    axis = []
    for i in range(13):                               # the crown's axis: straight, or swaying
        f = i / 12
        axis.append(Vector((math.cos(az) * bend * H * f * f + .25 * math.sin(f * 6 + v) * bend * 4,
                            math.sin(az) * bend * H * f * f, f * H)))
    t.branches.append(Branch([Vector((0, 0, -.8))] + axis[1:11], .26, .05, 0))
    leaders = [axis]
    if v % 4 == 3:                                    # a second leader splits off near the top
        a2 = az + 2.4
        leaders.append([p + Vector((math.cos(a2), math.sin(a2), 0)) * max(0, (p.z / H - .72)) * 4.5 - Vector((0, 0, max(0, (p.z / H - .72)) * 1.5))
                        for p in axis])

    def radius(f):
        return Rm * (math.sin(math.pi * min(1, f / .3) * .5) ** .7 if f < .3 else (1 - (f - .3) / .7) ** .85) + .1

    n = (400, 520, 440, 440)[v % 4]
    for k in range(n):
        f = .06 + .94 * rng.random() ** 1.15
        ax = leaders[1 if len(leaders) > 1 and f > .74 and rng.random() < .45 else 0]
        i = min(int(f * 12), 11)
        c = ax[i].lerp(ax[i + 1], f * 12 - i)
        a = rng.uniform(0, math.tau)
        r = radius(f) * rng.uniform(.55, 1.0)
        out = Vector((math.cos(a), math.sin(a), 0))
        base = c + out * r * .55
        along = (Z * 1.0 + out * rng.uniform(.15, .55)).normalized()
        s = rng.uniform(1.4, 1.9) * (1.1 - .4 * f)
        t.card(base - along * s * .3, along, s * .75, s, "cypress", c, (r + .3, r + .3, 3.0), face=out, roll=.8, rng=rng)
    return t


def broadleaf(rng, kind, v):
    """Holm oak, plane and young tree share one habit: a trunk, rising limbs that fork twice, clouds at the tips."""
    t = Tree()
    if kind == "holm":
        H = (10.0, 8.5, 12.0, 9.0)[v % 4] * rng.uniform(.95, 1.05)
        clear, limbs, rise, spread, cell, csize, cards = H * (.28, .18, .30, .12)[v % 4], (4, 5, 4, 5)[v % 4], 38, .62, "holm", 1.5, 30
        r0, lean = H * .035, (.05, .14, .03, .20)[v % 4]
    elif kind == "plane":
        H = (22.0, 18.0, 25.0, 20.0)[v % 4] * rng.uniform(.95, 1.05)
        clear, limbs, rise, spread, cell, csize, cards = H * (.36, .30, .40, .33)[v % 4], (4, 3, 4, 5)[v % 4], 55, .40, "plane", 2.3, 26
        r0, lean = H * .028, (.03, .08, .02, .06)[v % 4]
    else:
        H = (5.5, 6.5, 4.5, 7.0)[v % 4] * rng.uniform(.95, 1.05)
        clear, limbs, rise, spread, cell, csize, cards = H * (.40, .45, .35, .50)[v % 4], (3, 4, 3, 4)[v % 4], 50, .32, "young", 1.2, 18
        r0, lean = H * .02, (.02, .05, .08, .03)[v % 4]
        t.flare = .15
    az = rng.uniform(0, math.tau)
    trunk = grow(rng, (0, 0, -.8), (math.cos(az) * lean, math.sin(az) * lean, 1), clear + .8, r0, r0 * .7, 0, step=1.0, up=.3, wander=.06,
                 seed=v * 1.3 + len(kind))
    t.branches.append(trunk)
    top, top_d, rt = trunk.at(1.0)
    crown_c = Vector((top.x, top.y, clear + (H - clear) * .5))
    crown_r = Vector((H * spread, H * spread, (H - clear) * .5))
    for k in range(limbs):
        a = az + math.tau * k / limbs + rng.uniform(-.35, .35)
        p0 = trunk.at(rng.uniform(.85, 1.0))[0] if k else top
        L = (H - clear) * rng.uniform(.45, .65)
        limb = grow(rng, p0, spread_dir(a, math.radians(rise + rng.uniform(-10, 10))), L, rt * .75, rt * .35, 1, step=1.0, up=.15, wander=.14,
                    seed=k * 2.1 + v)
        t.branches.append(limb)
        for j in range(3):
            p, dd, r = limb.at(rng.uniform(.4, 1.0))
            b = grow(rng, p, (dd + spread_dir(a + rng.uniform(-1.3, 1.3), rng.uniform(-.1, .7))).normalized(), L * rng.uniform(.4, .6), r * .75,
                     .025, 2, step=.9, up=.1, wander=.2, seed=j * 5.1 + k + v)
            t.branches.append(b)
            for q in (.6, 1.0):
                tip, td, _ = b.at(q)
                # keep the cloud inside the crown's outline, so the whole reads as one rounded crown
                rel = Vector([(tip[i] - crown_c[i]) / crown_r[i] for i in range(3)])
                if rel.length > .95:
                    tip = crown_c + Vector([rel[i] / rel.length * .95 * crown_r[i] for i in range(3)])
                cr = rng.uniform(.9, 1.2) * (H * .16 if kind != "young" else H * .17)
                cloud(t, rng, tip, (cr, cr, cr * .8), cards if q == 1.0 else cards // 2, csize, cell, bottom=.6, up_bias=.4)
    return t


def shrub(rng, kind, v):
    """Oleander: many thin stems from the ground. Laurel: a rounded bush (v 0, 1) or a clipped hedge (v 2)."""
    t = Tree()
    t.flare = 0.0
    if kind == "laurel" and v % 3 == 2:
        L, W, Hh = 4.0, 1.3, 1.9
        for k in range(5):
            t.branches.append(grow(rng, ((k - 2) * .8, 0, -.4), (rng.uniform(-.1, .1), rng.uniform(-.1, .1), 1), Hh * .8, .05, .02, 1, step=.5))
        c, r = Vector((0, 0, Hh * .5)), Vector((L * .5, W * .5, Hh * .5))
        for _ in range(170):                          # clipped: cards on the faces of a box, facing out
            f = rng.choice((0, 0, 1, 1, 2))
            u, w = rng.uniform(-1, 1), rng.uniform(-1, 1)
            s = rng.choice((-1, 1))
            if f == 0:
                p, n = Vector((s * r.x, u * r.y, (w * .5 + .5) * Hh)), Vector((s, 0, 0))
            elif f == 1:
                p, n = Vector((u * r.x, s * r.y, (w * .5 + .5) * Hh)), Vector((0, s, 0))
            else:
                p, n = Vector((u * r.x, w * r.y, Hh)), Vector((0, 0, 1))
            along = (n + Vector((rng.gauss(0, .5), rng.gauss(0, .5), rng.gauss(0, .5) + .3))).normalized()
            t.card(p - along * .45, along, .7, .7, "laurel", c, r * 1.2, face=n, roll=.9, rng=rng)
        return t
    H = (2.8, 3.4, 2.4)[v % 3] if kind == "oleander" else (3.2, 4.2, 3.0)[v % 3]
    H *= rng.uniform(.9, 1.1)
    stems = rng.randrange(7, 11)
    for k in range(stems):
        a = rng.uniform(0, math.tau)
        b = grow(rng, (rng.gauss(0, .15), rng.gauss(0, .15), -.4), spread_dir(a, math.radians(rng.uniform(60, 80))), H * rng.uniform(.75, 1.0),
                 .045, .015, 1, step=.6, up=.1, wander=.15, seed=k)
        t.branches.append(b)
    c, r = Vector((0, 0, H * .6)), Vector((H * .45, H * .45, H * .42))
    cloud(t, rng, c, r, 110 if kind == "oleander" else 130, .85, kind, bottom=.5, up_bias=.4)
    return t


SPECIES = {"pine": 4, "cypress": 4, "holm": 4, "plane": 4, "young": 4, "oleander": 3, "laurel": 3}
BARK = {"pine": "BarkPine", "plane": "BarkPlane"}               # the others: "Bark"
LEAVES = {"pine": "Needles", "cypress": "Needles"}              # the others: "Leaves" ("Foliage" is the hedges' solid material)


def grow_species(kind, v):
    rng = random.Random(sum(map(ord, kind)) * 31 + v * 977)
    if kind == "pine":
        return pine(rng, v)
    if kind == "cypress":
        return cypress(rng, v)
    if kind in ("holm", "plane", "young"):
        return broadleaf(rng, kind, v)
    return shrub(rng, kind, v)


def names(kind, v):
    """The bark and foliage meshes of a variant."""
    key = "%s%d" % (kind.capitalize(), v + 1)
    return "Tree" + key, "Foliage" + key


def build(kind, v):
    """Both meshes of one variant, made once."""
    bark, leaves = names(kind, v)
    if bark in K.OBJECTS:
        return bark, leaves
    t = grow_species(kind, v)
    m = K.mesh(bark, BARK.get(kind, "Bark"), joints=False, shared=True, smooth=75.0)
    for i, b in enumerate(t.branches):
        rad = b.radii()
        sides = (8, 6, 5, 4)[min(b.level, 3)] if kind not in ("oleander", "laurel", "young") else 4 + (b.level == 0)
        if rad[0] < .03:
            sides = 3
        tube(m, b.pts, rad, sides, seed=i * .37, flare=t.flare if b.level == 0 else 0.0)
    own(leaves, LEAVES.get(kind, "Leaves"), cards_mesh(t.cards))
    return bark, leaves


def cards_mesh(cards):
    """Triangles, both UV sets and bent normals for a list of cards."""
    verts, tris, uv0, uv1, nrm = [], [], [], [], []
    rng = random.Random(len(cards))
    for base, along, n, w, h, cell, c, r, depth in cards:
        side = along.cross(n).normalized()
        u0, v0, u1, v1 = cell_uv(cell)
        if rng.random() < .5:
            u0, u1 = u1, u0                                   # mirrored sprigs
        k = len(verts)
        corners = (base - side * w / 2, base + side * w / 2, base + side * w / 2 + along * h, base - side * w / 2 + along * h)
        verts += [tuple(p) for p in corners]
        uv0 += [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        rnd = rng.random()
        for p in corners:
            out = Vector([(p[i] - c[i]) / r[i] ** 2 for i in range(3)])
            out = out.normalized() if out.length > 1e-6 else n
            nn = (n * .3 + out * .7)
            nrm.append(tuple(nn.normalized()))
            uv1.append((depth, rnd))
        tris += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return verts, tris, uv0, uv1, nrm


def own(name, material, data, shared=True):
    """Register a mesh whose real data dress() swaps in after the kit's finish()."""
    m = K.mesh(name, material, joints=False, shared=shared)
    if not m.f:
        m.solid([(0, 0, 0), (.01, 0, 0), (0, .01, 0), (0, 0, .01)], [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)])
    OWN[name] = data


def dress():
    """After finish(): give the registered meshes their own triangles, UVs and normals."""
    for name, (verts, tris, uv0, uv1, nrm) in OWN.items():
        obj = bpy.data.objects.get(name)
        if obj is None:
            continue
        data = bpy.data.meshes.new(name)
        data.from_pydata(verts, [], tris)
        data.validate()
        for layer, uv in (("UVMap", uv0), ("UV1", uv1)):
            lay = data.uv_layers.new(name=layer)
            flat = np.array([uv[li] for p in data.polygons for li in p.vertices], np.float32)
            lay.data.foreach_set("uv", flat.ravel())
        data.polygons.foreach_set("use_smooth", [True] * len(data.polygons))
        if nrm:
            data.normals_split_custom_set_from_vertices(nrm)
        old = obj.data
        obj.data = data
        bpy.data.meshes.remove(old)


# --------------------------------------------------------------------------
# Grass tufts
# --------------------------------------------------------------------------

TUFTS = {"TuftA": (.22, .20, 9), "TuftB": (.36, .36, 12), "TuftC": (.30, .26, 8)}     # spread, height, blades: lawn, rank edge, dry


def tuft_meshes(material="GrassTuft"):
    """Clumps of blades for the lawns, close to the camera: each blade a bent strip of three triangles,
    tens of thousands of copies, so as few as still read as blades.
    UV0: (the height up the blade, a random number per blade); normals lean towards straight up, as the ground's."""
    for name, (spread, height, blades) in TUFTS.items():
        if name in OWN:
            continue
        rng = random.Random(name)
        verts, tris, uv0, uv1, nrm = [], [], [], [], []
        for b in range(blades):
            a = rng.uniform(0, math.tau)
            r = spread * rng.random() ** .7 * .5
            root = Vector((r * math.cos(a), r * math.sin(a), -.03))
            out = Vector((math.cos(a), math.sin(a), 0))
            hgt = height * rng.uniform(.55, 1.0)
            bend = rng.uniform(.15, .5)
            w = rng.uniform(.006, .011)
            side = Vector((-out.y, out.x, 0)).normalized()
            turn = rng.uniform(-.6, .6)
            side = (side * math.cos(turn) + out * math.sin(turn)).normalized()
            rnd = rng.random()
            k = len(verts)
            for i, f in enumerate((0.0, .55, 1.0)):
                c = root + Z * hgt * f + out * bend * hgt * f * f
                ww = w * (1 - f) ** .6 if f < 1 else 0.0
                if f < 1:
                    verts += [tuple(c - side * ww), tuple(c + side * ww)]
                    uv0 += [(f, rnd), (f, rnd)]
                    uv1 += [(0, 0), (0, 0)]
                    n = (Z * 1.6 + side.cross(Z) * .3).normalized()
                    nrm += [tuple(n), tuple(n)]
                else:
                    verts.append(tuple(c))
                    uv0.append((1.0, rnd))
                    uv1.append((0, 0))
                    nrm.append(tuple(Z))
            tris += [(k, k + 1, k + 3), (k, k + 3, k + 2), (k + 2, k + 3, k + 4)]
        own(name, material, (verts, tris, uv0, uv1, nrm))


if __name__ == "__main__":
    make_atlas(force="--force" in sys.argv)

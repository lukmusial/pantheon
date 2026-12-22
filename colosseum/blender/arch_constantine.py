"""The Arch of Constantine in detail: what the fly-through's last shot sees from 5 to 80 m.

build(f, d, state) takes the same Local frame as the builders in landmarks.py: u along the arch's width (+X, east),
v across it (+v is the north face, towards the Colosseum), z up from its foot. d is its entry in
reference/surroundings.json; only its name is read, because the measurements below are better than the entry's.

Measurements. Overall 25.9 x 7.4 m and 21 m high; central archway 6.5 m wide and 11.45 m high, side archways
3.36 x 7.4 m (Wikipedia, Arch of Constantine). Everything else is read off a near-orthographic photograph of the
south face (Commons, "Arch of Constantine (Rome) - South side, from Via triumphalis.jpg", scaled by the central
archway: 55.5 px/m across, 51.9 px/m up) and checked against photographs of the north face and the ends. That photo
puts the side archways' centres 8.05 m either side of the middle, not 7.3 m: the four piers come out nearly equal,
about 3.1 m each, and 2 x (3.1 + 3.36 + 3.1) + 6.5 = 25.9 m. The columns stand 5.0 and 11.75 m out, so the bays
between them are 6.75 m (side) and 10.0 m (centre).

Heights: pedestals 0-4.0 m (base course 0-0.3), columns 4.0-13.25 (shafts 4.45-12.2, 0.95 m across), entablature
13.25-15.8, attic 15.8-21.0 (field 16.45-20.05, cornice 20.15-20.75). The Constantinian frieze runs at 8.42-9.37,
the Hadrianic tondi are centred at 10.45 m, the votive band ("VOTIS X / SIC X") at 11.85-12.4.

The eight captive Dacians on the attic are scans (blender/arch_constantine_dacians.py, made by
blender/arch_constantine_scans.py); tondo n3 is drawn from the height map of a scanned plaster cast (CASTS).

The reliefs are true geometry: a closed solid whose face is a grid displaced by a height map made from a photograph
of that relief (assets/architecture/arch_constantine, sources in its README). The inscription is the real text in
lines, cut as sunk letter beds; in the ruin the beds are empty and show the holes that held the bronze letters' pegs,
in the past the bronze letters sit in them. "past" is the arch as dedicated in 315, not 130: the entry in
surroundings.json builds it only for the ruin.
"""

import math
import os
import random

import numpy as np

from arch_constantine_dacians import dacian as scanned_dacian
from kit import TAU, attic_base, mesh

HERE = os.path.dirname(os.path.abspath(__file__))
MAPS = os.path.join(HERE, "..", "assets", "architecture", "arch_constantine")

W2, D2 = 12.95, 3.7                     # half the width and half the depth of the body
CENTRAL = (6.5, 11.45)                  # width, crown
SIDE = (3.36, 7.4)
U_SIDE = 8.05                           # side archways' centres
COLS = (-11.75, -5.0, 5.0, 11.75)
V_COL = D2 + 1.0                        # column axes, out from the wall
DIAM = 0.95
PED_W, PED_V = 0.8, V_COL + 0.85        # pedestal die: half width, front face
Z_COL, Z_SHAFT, Z_CAP, Z_ENT, Z_ATTIC = 4.0, 4.45, 12.2, 13.25, 15.8
Z_FIELD, Z_ATTIC_CORNICE, Z_TOP = 16.45, 20.15, 21.0
FRIEZE = (8.42, 9.37)
TONDO_Z, TONDO_R = 10.45, 1.10          # relief disc; with its rim 2.35 m across
VR = V_COL + 0.45                       # front of the entablature's ressaut over each column
LESENE = 0.65                           # half width of the attic's strips behind the statues
# tondi with a scanned cast (blender/arch_constantine_scans.py): map, depth and grid cell instead of the photo map's
CASTS = {"ton_n3": ("ton_n3_cast", .194, .012)}

INSCRIPTION = ["IMP·CAES·FL·CONSTANTINO·MAXIMO·", "P·F·AVGVSTO·S·P·Q·R·", "QVOD INSTINCTV DIVINITATIS MENTIS",
               "MAGNITVDINE CVM EXERCITV SVO", "TAM DE TYRANNO QVAM DE OMNI EIVS", "FACTIONE VNO TEMPORE IVSTIS",
               "REMPVBLICAM VLTVS EST ARMIS", "ARCVM TRIVMPHIS INSIGNEM DICAVIT"]
# The plaque Clement XII set on the west end in 1733, as far as photographs read it
PLAQUE = ["CLEMENTI XII", "PONT MAX", "QVOD ARCVM", "IMP CONSTANTINO MAGNO", "ERECTVM", "OB RELATAM SALVTARI",
          "CRVCIS SIGNO", "PRAECLARAM DE MAXENTIO", "VICTORIAM", "IAM TEMPORVM INIVRIA"]


class Face:
    """A plane of the arch seen from outside: x to the viewer's right, y up, d out of it. (cu, cv) is the point
    at x = 0 on the plane, (nx, ny) its outward normal in plan."""

    def __init__(self, f, cu, cv, nx, ny):
        self.f, self.cu, self.cv, self.nx, self.ny = f, cu, cv, nx, ny

    def __call__(self, x, y, d):
        return self.f(self.cu - self.ny * x + self.nx * d, self.cv + self.nx * x + self.ny * d, y)

    def box(self, m, x0, x1, y0, y1, d0, d1):
        m.box(lambda a, b, c: self(a, c, b), x0, x1, d0, d1, y0, y1)

    def at(self, x):
        """The same plane with x = 0 moved to x."""
        return Face(self.f, self.cu - self.ny * x, self.cv + self.nx * x, self.nx, self.ny)


def faces(f):
    """The two long faces: south (v < 0) and north."""
    return {-1: Face(f, 0.0, -D2, 0, -1), 1: Face(f, 0.0, D2, 0, 1)}


def ends(f):
    return {1: Face(f, W2, 0.0, 1, 0), -1: Face(f, -W2, 0.0, -1, 0)}


def fx(side, u):
    """x on a long face for the arch's u."""
    return -side * u


# --------------------------------------------------------------------------
# Mouldings carried along a plan outline
# --------------------------------------------------------------------------

def moulding(m, f, path, profile, z0, closed=False):
    """Sweep a (projection, height) profile along a plan polyline (u, v). The profile projects to the right of the
    direction of travel, so a loop run anticlockwise (seen from above) projects outwards; corners are mitred."""
    n = len(path)
    normals = []
    for i in range(n - 1 if not closed else n):
        (a, b), (c, e) = path[i], path[(i + 1) % n]
        k = math.hypot(c - a, e - b)
        normals.append(((e - b) / k, -(c - a) / k))
    rings = []
    for i in range(n):
        if closed:
            n1, n2 = normals[i - 1], normals[i]
        else:
            n1 = normals[max(i - 1, 0)]
            n2 = normals[min(i, n - 2)]
        s = 1 + n1[0] * n2[0] + n1[1] * n2[1]
        mx, my = (n1[0] + n2[0]) / s, (n1[1] + n2[1]) / s
        u, v = path[i]
        rings.append([f(u + p * mx, v + p * my, z0 + z) for p, z in profile])
    m.sweep(rings, closed=closed)


def blocks_along(m, f, path, closed, p0, p1, z0, z1, width, step, skip=0.25, rng=None, lose=0.0):
    """Small blocks (dentils, modillions) along a plan outline, from projection p0 to p1 off it."""
    n = len(path)
    for i in range(n if closed else n - 1):
        (a, b), (c, e) = path[i], path[(i + 1) % n]
        k = math.hypot(c - a, e - b)
        tx, ty = (c - a) / k, (e - b) / k
        nx, ny = ty, -tx
        start, end = skip + p1, k - skip - p1          # keep clear of the corners, where the mitre turns
        if end - start < width:
            continue
        count = max(1, int((end - start) / step))
        gap = (end - start) / count
        for j in range(count):
            if rng and rng.random() < lose:
                continue
            s = start + gap * (j + .5)
            cu, cv = a + tx * s, b + ty * s
            q = [(cu + tx * w + nx * p, cv + ty * w + ny * p) for w, p in ((-width / 2, p0), (width / 2, p0), (width / 2, p1), (-width / 2, p1))]
            m.prism([f(u, v, z0) for u, v in q], [f(u, v, z1) for u, v in q])


# Profiles: (projection, height above the foot of the moulding); the negative part is buried in the wall
ENTABLATURE = [(-0.3, 0), (0, 0), (0, .18), (.025, .19), (.025, .38), (.05, .39), (.05, .58), (.09, .62), (.12, .66), (.12, .70),
               (0, .72), (0, 1.28), (.05, 1.31), (.12, 1.36), (.2, 1.4), (.2, 1.6), (.3, 1.64), (.36, 1.68), (.4, 1.72), (.4, 1.95),
               (.92, 1.95), (.92, 2.22), (.95, 2.26), (.98, 2.36), (1.02, 2.45), (1.02, 2.55), (-0.3, 2.55)]
PED_BASE = [(-0.3, 0), (.2, 0), (.2, .12), (.17, .15), (.17, .22), (.12, .3), (.08, .34), (.08, .4), (.03, .46), (0, .55), (-0.3, .55)]
PED_CORNICE = [(-0.3, 0), (0, 0), (.04, .06), (.1, .16), (.12, .28), (.2, .34), (.2, .46), (.23, .49), (.23, .55), (-0.3, .55)]
IMPOST = [(-0.3, 0), (0, 0), (.06, .05), (.12, .14), (.14, .22), (.2, .26), (.2, .35), (-0.3, .35)]
ATTIC_CORNICE = [(-0.3, 0), (0, 0), (.06, .06), (.12, .14), (.24, .26), (.3, .3), (.3, .45), (.33, .5), (.36, .6), (-0.3, .6)]
ATTIC_BASE = [(-0.3, 0), (.14, 0), (.14, .1), (.1, .14), (.05, .2), (.02, .26), (-0.3, .26)]
BAND_CORNICE = [(-0.3, 0), (.04, 0), (.08, .05), (.12, .12), (.12, .18), (-0.3, .18)]
BAND_FOOT = [(-0.3, 0), (.1, 0), (.1, .06), (.06, .1), (.02, .12), (-0.3, .12)]
CENTRAL_ARCHIVOLT = [(0, -.1), (0, .06), (.22, .06), (.23, .09), (.44, .09), (.45, .12), (.6, .17), (.75, .17), (.75, -.1)]
SIDE_ARCHIVOLT = [(0, -.1), (0, .05), (.18, .05), (.19, .08), (.36, .08), (.37, .1), (.5, .14), (.6, .14), (.6, -.1)]
FRAME = [(-0.05, 0), (.03, 0), (.05, .03), (.09, .05), (.1, .1), (.1, .12), (-0.05, .12)]   # round a panel, (projection, width)


def archivolt(m, f, uc, v, side, r, spring, profile, cuts=28):
    """A moulded arch round an opening on one long face; profile (distance out from the opening, projection)."""
    rings = []
    for i in range(cuts + 1):
        a = math.pi * i / cuts
        rings.append([f(uc - math.cos(a) * (r + q), v + side * p, spring + math.sin(a) * (r + q)) for q, p in profile])
    m.sweep(rings)


def frame(m, face, x0, x1, y0, y1, d=0.0, s=1.0):
    """A moulded frame round a rectangle on a face, mitred at the corners."""
    prof = [(p * s, w * s) for p, w in FRAME]
    path = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    # carry the profile round the rectangle in the face's own plane: (x, y) for plan, the profile's height outwards
    def g(x, y, z):
        return face(x, y, d + z)
    rings = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = path[i - 1], path[i], path[(i + 1) % 4]
        n1 = ((by - ay), -(bx - ax))
        n2 = ((cy - by), -(cx - bx))
        k1, k2 = math.hypot(*n1), math.hypot(*n2)
        n1, n2 = (n1[0] / k1, n1[1] / k1), (n2[0] / k2, n2[1] / k2)
        q = 1 + n1[0] * n2[0] + n1[1] * n2[1]
        mx, my = (n1[0] + n2[0]) / q, (n1[1] + n2[1]) / q
        rings.append([g(bx - w * mx, by - w * my, p) for p, w in prof])     # inwards over the panel's edge, outwards in relief
    m.sweep(rings, closed=True)


# --------------------------------------------------------------------------
# Reliefs: a closed solid whose face is a displaced grid
# --------------------------------------------------------------------------

HEIGHTS = {}


def height_map(name):
    """A height map from assets/architecture/arch_constantine as rows from the top, 0..1; None if it is missing."""
    if name in HEIGHTS:
        return HEIGHTS[name]
    path = os.path.join(MAPS, name + ".png")
    h = None
    if os.path.exists(path):
        import bpy
        img = bpy.data.images.load(path, check_existing=False)
        w, hh = img.size
        px = np.empty(w * hh * 4, np.float32)
        img.pixels.foreach_get(px)
        h = px.reshape(hh, w, 4)[::-1, :, 0].astype(float)
        bpy.data.images.remove(img)
    HEIGHTS[name] = h
    return h


def sculpted(nx, ny, seed):
    """Stand-in when a map is missing: rounded bumps of figure size, so the panel still reads as carved."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:ny, 0:nx] / max(nx, ny)
    h = np.zeros((ny, nx))
    for _ in range(14):
        cx, cy, r = rng.random() * nx / max(nx, ny), rng.random() * ny / max(nx, ny), .05 + .08 * rng.random()
        h = np.maximum(h, np.clip(1 - ((xx - cx) ** 2 / (r * .5) ** 2 + (yy - cy) ** 2 / (r * 1.4) ** 2), 0, 1) ** .5)
    return h


def sample(h, xs, ys, mirror):
    """Bilinear samples of a map at fractions xs (left to right) and ys (bottom to top)."""
    rows, cols = h.shape
    if mirror:
        xs = 1 - xs
    fx_, fy = np.clip(xs, 0, 1) * (cols - 1), np.clip(1 - ys, 0, 1) * (rows - 1)
    x0, y0 = np.floor(fx_).astype(int), np.floor(fy).astype(int)
    x1, y1 = np.minimum(x0 + 1, cols - 1), np.minimum(y0 + 1, rows - 1)
    tx, ty = fx_ - x0, fy - y0
    return ((h[y0][:, x0] * (1 - tx) + h[y0][:, x1] * tx) * (1 - ty)[:, None]
            + (h[y1][:, x0] * (1 - tx) + h[y1][:, x1] * tx) * ty[:, None])


def relief(m, face, name, x0, x1, y0, y1, depth, cell=0.035, mask=None, d0=0.0, mirror=False, seed=1, back=-0.02):
    """A relief on face over [x0, x1] x [y0, y1]: ground at d0, figures up to d0 + depth. mask(x, y) keeps cells;
    the solid is closed (grid face, walls round the kept cells, a flat back) so it comes out the right way round."""
    nx, ny = max(2, round((x1 - x0) / cell)), max(2, round((y1 - y0) / cell))
    xs, ys = np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)
    h = height_map(name)
    if h is None:
        h = sculpted(nx + 1, ny + 1, seed)
    hh = sample(h, (xs - x0) / (x1 - x0), (ys - y0) / (y1 - y0), mirror)      # [row from bottom][column]
    keep = np.ones((ny, nx), bool)
    if mask:
        cx, cy = (xs[:-1] + xs[1:]) / 2, (ys[:-1] + ys[1:]) / 2
        keep = np.array([[mask(x, y) for x in cx] for y in cy], bool)
        for _ in range(4):                                  # no two kept cells touching only at a corner
            a, b, c, e = keep[:-1, :-1], keep[:-1, 1:], keep[1:, :-1], keep[1:, 1:]
            pinch = (a & e & ~b & ~c) | (b & c & ~a & ~e)
            if not pinch.any():
                break
            jj, ii = np.nonzero(pinch)
            keep[jj, ii] = True
            keep[jj, ii + 1] = True
    if not keep.any():
        return
    used = np.zeros((ny + 1, nx + 1), bool)
    used[:-1, :-1] |= keep
    used[:-1, 1:] |= keep
    used[1:, :-1] |= keep
    used[1:, 1:] |= keep
    index = -np.ones((ny + 1, nx + 1), int)
    jj, ii = np.nonzero(used)
    index[jj, ii] = np.arange(len(jj))
    k = len(jj)
    # the ground blends to d0 at the panel's border, so the walls stay low where the photo's frame was cut off
    edge = np.minimum.outer(np.minimum(ys - y0, y1 - ys), np.minimum(xs - x0, x1 - xs))
    top = d0 + depth * hh[jj, ii] * np.clip(edge[jj, ii] / .05, 0, 1)
    verts = [face(xs[i], ys[j], t) for j, i, t in zip(jj, ii, top)] + [face(xs[i], ys[j], back) for j, i in zip(jj, ii)]
    tris = []
    kj, ki = np.nonzero(keep)
    for j, i in zip(kj, ki):
        tris.append((index[j, i], index[j, i + 1], index[j + 1, i + 1], index[j + 1, i]))
    # walls along the edges of the kept area, and the loops they make for the back
    nxt = {}
    pad = np.pad(keep, 1)
    for j, i in zip(kj, ki):
        p, q = j + 1, i + 1
        for out, a, b in ((not pad[p - 1, q], (j, i), (j, i + 1)), (not pad[p, q + 1], (j, i + 1), (j + 1, i + 1)),
                          (not pad[p + 1, q], (j + 1, i + 1), (j + 1, i)), (not pad[p, q - 1], (j + 1, i), (j, i))):
            if out:
                ia, ib = index[a], index[b]
                tris.append((ib, ia, ia + k, ib + k))
                nxt[ia] = ib
    loops, seen = [], set()
    for start in nxt:
        if start in seen:
            continue
        loop, v = [], start
        while v not in seen:
            seen.add(v)
            loop.append(v)
            v = nxt[v]
        loops.append(loop)
    flat = [[(xs[ii[v]], ys[jj[v]]) for v in loop] for loop in loops]
    order = [v for loop in loops for v in loop]
    for t in fill_loops(flat):
        tris.append(tuple(order[i] + k for i in t))
    m.solid(verts, tris)


def disc_mask(cx, cy, r):
    return lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 < r * r


# --------------------------------------------------------------------------
# Lettering: Roman capitals drawn with a broad pen, filled and cut as sunk beds
# --------------------------------------------------------------------------

def _arc(cx, cy, rx, ry, a0, a1, n=14):
    return [(cx + rx * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n))) for i in range(n + 1)]


GLYPHS = {   # width, strokes in a box one unit high
    "A": (.82, [[(0, 0), (.41, 1), (.82, 0)], [(.19, .32), (.63, .32)]]),
    "B": (.6, [[(.08, 0), (.08, 1)], [(.08, 1), (.34, 1)] + _arc(.34, .765, .22, .235, 90, -90, 10) + [(.08, .53)],
               [(.08, .53), (.38, .53)] + _arc(.38, .265, .25, .265, 90, -90, 10) + [(.08, 0)]]),
    "C": (.8, [_arc(.47, .5, .42, .5, 48, 312, 20)]),
    "D": (.82, [[(.08, 0), (.08, 1)], [(.08, 1), (.32, 1)] + _arc(.32, .5, .44, .5, 90, -90, 18) + [(.08, 0)]]),
    "E": (.55, [[(.08, 0), (.08, 1)], [(.08, 1), (.52, 1)], [(.08, .52), (.44, .52)], [(.08, 0), (.55, 0)]]),
    "F": (.52, [[(.08, 0), (.08, 1)], [(.08, 1), (.52, 1)], [(.08, .5), (.44, .5)]]),
    "G": (.84, [_arc(.47, .5, .42, .5, 45, 325, 20), [(.84, .42), (.84, .08)], [(.6, .42), (.88, .42)]]),
    "H": (.8, [[(.08, 0), (.08, 1)], [(.72, 0), (.72, 1)], [(.08, .52), (.72, .52)]]),
    "I": (.16, [[(.08, 0), (.08, 1)]]),
    "L": (.52, [[(.08, 0), (.08, 1)], [(.08, 0), (.52, 0)]]),
    "M": (1.0, [[(.05, 0), (.12, 1), (.5, 0), (.88, 1), (.95, 0)]]),
    "N": (.82, [[(.08, 0), (.08, 1), (.74, 0), (.74, 1)]]),
    "O": (.92, [_arc(.46, .5, .42, .5, 0, 360, 28)]),
    "P": (.58, [[(.08, 0), (.08, 1)], [(.08, 1), (.32, 1)] + _arc(.32, .74, .24, .26, 90, -90, 12) + [(.08, .48)]]),
    "Q": (.92, [_arc(.46, .5, .42, .5, 0, 360, 28), [(.5, .06), (.98, -.14)]]),
    "R": (.64, [[(.08, 0), (.08, 1)], [(.08, 1), (.32, 1)] + _arc(.32, .74, .24, .26, 90, -90, 12) + [(.08, .48)], [(.3, .48), (.64, 0)]]),
    "S": (.54, [_arc(.28, .755, .23, .245, 25, 270, 12) + _arc(.28, .255, .25, .255, 90, -155, 12)]),
    "T": (.72, [[(0, 1), (.72, 1)], [(.36, 1), (.36, 0)]]),
    "V": (.78, [[(0, 1), (.39, 0), (.78, 1)]]),
    "X": (.76, [[(0, 1), (.76, 0)], [(0, 0), (.76, 1)]]),
    "Y": (.74, [[(0, 1), (.37, .5), (.74, 1)], [(.37, .5), (.37, 0)]]),
    "·": (.24, [[(.1, .44), (.14, .48), (.1, .52)]]),
    " ": (.42, []),
}
PEN = (math.cos(math.radians(32)), math.sin(math.radians(32)))     # a broad pen's nib: thick downstrokes, thin hairlines


def lay_out(lines, x0, x1, y0, y1, sizes, spread=None):
    """Strokes for lines of text filling [x0, x1] x [y0, y1], each line justified to the full width.
    Returns segments (ax, ay, bx, by, half width) and peg places (x, y)."""
    segs, pegs = [], []
    n = len(lines)
    gap = ((y1 - y0) - sum(sizes)) / n
    y = y1 - gap / 2
    for t, (text, hgt) in enumerate(zip(lines, sizes)):
        y -= hgt
        widths = [GLYPHS[c][0] * hgt for c in text]
        natural = sum(widths)
        room = x1 - x0
        squeeze = min(1.0, room * .985 / (natural + .06 * hgt * (len(text) - 1)))
        space = (room - natural * squeeze) / max(1, len(text) - 1)
        if spread and t in spread:
            space = (room - natural * squeeze) / max(1, len(text) - 1)
        x = x0 if len(text) > 1 else x0 + (room - natural) / 2
        for c, w in zip(text, widths):
            for stroke in GLYPHS[c][1]:
                pts = [(x + px * hgt * squeeze, y + py * hgt) for px, py in stroke]
                for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                    k = math.hypot(bx - ax, by - ay) or 1e-6
                    dx, dy = (bx - ax) / k, (by - ay) / k
                    if c == "·":
                        hw = .07 * hgt
                    else:
                        hw = hgt * (.022 + .052 * max(.3, abs(dx * PEN[1] - dy * PEN[0])) ** 1.4)
                    segs.append((ax, ay, bx, by, hw))
                # serifs on strokes that end on the base or cap line
                for (px, py) in (pts[0], pts[-1]):
                    if c not in "·OCQGS" and (abs(py - y) < .02 * hgt or abs(py - y - hgt) < .02 * hgt):
                        segs.append((px - .09 * hgt, py, px + .09 * hgt, py, .018 * hgt))
                if c != "·":                                     # the bronze letter's pegs: two to a stroke
                    a, b = pts[0], pts[-1]
                    for s in ((.22, .78) if math.dist(a, b) > .5 * hgt else (.5,)):
                        i = min(int(s * (len(pts) - 1)), len(pts) - 2)
                        pegs.append((pts[i][0] + (pts[i + 1][0] - pts[i][0]) * .5, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * .5))
            x += w * squeeze + space
        y -= gap
    return segs, pegs


def ink(segs, x0, y0, nx, ny, c):
    """Signed coverage of the strokes on a grid of points: positive inside a letter."""
    F = np.full((ny, nx), -1.0)
    gx, gy = x0 + np.arange(nx) * c, y0 + np.arange(ny) * c
    for ax, ay, bx, by, hw in segs:
        i0, i1 = max(0, int((min(ax, bx) - hw - x0) / c) - 1), min(nx, int((max(ax, bx) + hw - x0) / c) + 2)
        j0, j1 = max(0, int((min(ay, by) - hw - y0) / c) - 1), min(ny, int((max(ay, by) + hw - y0) / c) + 2)
        if i0 >= i1 or j0 >= j1:
            continue
        px, py = np.meshgrid(gx[i0:i1], gy[j0:j1])
        dx, dy = bx - ax, by - ay
        t = np.clip(((px - ax) * dx + (py - ay) * dy) / max(dx * dx + dy * dy, 1e-12), 0, 1)
        dist = np.hypot(px - ax - t * dx, py - ay - t * dy)
        F[j0:j1, i0:i1] = np.maximum(F[j0:j1, i0:i1], (hw - dist) / c)
    return F + 1e-4


def contours(F, x0, y0, c):
    """Closed outlines where F crosses zero (marching squares), as lists of (x, y)."""
    inside = F > 0
    a, b, cc, d = inside[:-1, :-1], inside[:-1, 1:], inside[1:, 1:], inside[1:, :-1]
    case = a * 1 + b * 2 + cc * 4 + d * 8
    jj, ii = np.nonzero((case > 0) & (case < 15))

    def point(e):
        kind, j, i = e
        if kind == "h":
            f0, f1 = F[j, i], F[j, i + 1]
            return x0 + (i + f0 / (f0 - f1)) * c, y0 + j * c
        f0, f1 = F[j, i], F[j + 1, i]
        return x0 + i * c, y0 + (j + f0 / (f0 - f1)) * c

    link = {}
    for j, i in zip(jj, ii):
        k = case[j, i]
        B, R, T, L = ("h", j, i), ("v", j, i + 1), ("h", j + 1, i), ("v", j, i)
        centre = (F[j, i] + F[j, i + 1] + F[j + 1, i] + F[j + 1, i + 1]) > 0
        pairs = {1: [(L, B)], 2: [(B, R)], 3: [(L, R)], 4: [(R, T)], 6: [(B, T)], 7: [(L, T)], 8: [(T, L)], 9: [(B, T)],
                 11: [(R, T)], 12: [(L, R)], 13: [(B, R)], 14: [(L, B)],
                 5: [(B, R), (T, L)] if centre else [(L, B), (R, T)], 10: [(L, B), (R, T)] if centre else [(B, R), (T, L)]}[k]
        for p, q in pairs:
            link.setdefault(p, []).append(q)
            link.setdefault(q, []).append(p)
    loops, seen = [], set()
    for start in link:
        if start in seen:
            continue
        loop, prev, e = [], None, start
        while e not in seen:
            seen.add(e)
            loop.append(point(e))
            nb = [q for q in link[e] if q != prev]
            prev, e = e, nb[0] if nb else link[e][0]
        if len(loop) > 3:
            loops.append(simplify(loop, c * .35))
    return [lp for lp in loops if len(lp) > 2]


def simplify(loop, tol):
    """Douglas-Peucker on a closed loop."""
    pts = np.array(loop)
    far = int(np.argmax(np.hypot(*(pts - pts[0]).T)))

    def rdp(p):
        if len(p) < 3:
            return list(p)
        a, b = p[0], p[-1]
        ab = b - a
        k = np.hypot(*ab)
        d = np.abs(ab[0] * (p[:, 1] - a[1]) - ab[1] * (p[:, 0] - a[0])) / k if k > 1e-12 else np.hypot(*(p - a).T)
        i = int(np.argmax(d))
        if d[i] > tol:
            return rdp(p[:i + 1])[:-1] + rdp(p[i:])
        return [a, b]

    out = rdp(pts[:far + 1])[:-1] + rdp(np.vstack([pts[far:], pts[:1]]))[:-1]
    return [tuple(q) for q in out]


def _inside(pt, poly):
    x, y = pt
    p = np.asarray(poly)
    a, b = p, np.roll(p, -1, 0)
    cross = (a[:, 1] > y) != (b[:, 1] > y)
    xs = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / np.where(b[:, 1] == a[:, 1], 1e-12, b[:, 1] - a[:, 1])
    return bool(np.count_nonzero(cross & (x < xs)) % 2)


def fill_loops(loops):
    """Triangles (indices into the loops' points, taken in order) filling the area inside an odd number of loops.
    Blender's polygon fill is given one outline at a time with the loops directly inside it as holes, because
    given many separate outlines at once it pairs them up along scanlines."""
    from mathutils.geometry import tessellate_polygon
    n = len(loops)
    start = np.cumsum([0] + [len(lp) for lp in loops])
    box = [(min(x for x, _ in lp), min(y for _, y in lp), max(x for x, _ in lp), max(y for _, y in lp)) for lp in loops]
    parents = [[] for _ in range(n)]
    for i in range(n):
        for j in range(n):
            if i != j and box[j][0] <= box[i][0] and box[j][1] <= box[i][1] and box[j][2] >= box[i][2] and box[j][3] >= box[i][3] \
                    and _inside(loops[i][0], loops[j]):
                parents[i].append(j)
    depth = [len(p) for p in parents]
    tris = []
    for i in range(n):
        if depth[i] % 2:
            continue
        group = [i] + [j for j in range(n) if depth[j] == depth[i] + 1 and i in parents[j]]
        polys = [[(x, y, 0.0) for x, y in loops[g]] for g in group]
        order = [k for g in group for k in range(start[g], start[g + 1])]
        tris += [tuple(order[t] for t in tri) for tri in tessellate_polygon(polys)]
    return tris


def lettering(slab, letters, face, x0, x1, y0, y1, lines, sizes, d0, bed=.035, peg=.07, pegs=True, back=-.1, spread=None):
    """A panel cut with sunk letters: a closed slab from back to d0 over [x0, x1] x [y0, y1]. In the ruin the empty
    beds show their peg holes; with letters given (the past) bronze letters fill the beds."""
    segs, places = lay_out(lines, x0 + .04, x1 - .04, y0, y1, sizes, spread)
    c = min(.006, min(sizes) / 55)
    nx, ny = int((x1 - x0) / c) + 2, int((y1 - y0) / c) + 2
    F = ink(segs, x0, y0, nx, ny, c)
    loops = contours(F, x0, y0, c)
    holes = []
    if pegs:
        s = max(.006, min(sizes) * .024)
        for px, py in places:
            i, j = int((px - x0) / c), int((py - y0) / c)
            if 0 <= i < nx and 0 <= j < ny and F[j, i] * c > s * 1.15:
                holes.append([(px - s, py - s), (px + s, py - s), (px + s, py + s), (px - s, py + s)])
    verts, tris = [], []

    def add(points, d):
        n = len(verts)
        verts.extend(face(x, y, d) for x, y in points)
        return list(range(n, n + len(points)))

    rect = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    r_top, r_back = add(rect, d0), add(rect, back)
    l_top = [add(lp, d0) for lp in loops]
    l_bed = [add(lp, d0 - bed) for lp in loops]
    h_bed = [add(hp, d0 - bed) for hp in holes]
    h_low = [add(hp, d0 - peg) for hp in holes]

    def fill(groups, polys):
        order = [i for g in groups for i in g]
        for t in fill_loops(polys):
            tris.append(tuple(order[i] for i in t))

    def walls(a, b):
        for i in range(len(a)):
            tris.append((a[i], a[i - 1], b[i - 1], b[i]))

    fill([r_top] + l_top, [rect] + loops)                     # the field, round the letters and inside their counters
    fill(l_bed + h_bed, loops + holes)                        # the beds' floors, round the peg holes
    for a, b in zip(l_top, l_bed):
        walls(a, b)
    for a, b in zip(h_bed, h_low):
        walls(a, b)
        tris.append(tuple(b))
    walls(r_top, r_back)
    tris.append(tuple(r_back))
    slab.solid(verts, tris)
    if letters is not None:                                   # bronze letters standing a little proud of the field
        verts, tris = [], []
        l_low = [add(lp, d0 - bed + .002) for lp in loops]
        l_up = [add(lp, d0 + .006) for lp in loops]
        fill(l_up, loops)
        fill(l_low, loops)
        for a, b in zip(l_up, l_low):
            walls(a, b)
        letters.solid(verts, tris)


# --------------------------------------------------------------------------
# Columns, pilasters, statues
# --------------------------------------------------------------------------

def column(shaft, stone, f, uc, vc, rng):
    """A fluted Corinthian column of giallo antico on a white marble attic base, with a two-row acanthus capital."""
    d = DIAM
    x, y, z = f(uc, vc, 0.0)
    stone.box(f, uc - .655 * d, uc + .655 * d, vc - .655 * d, vc + .655 * d, Z_COL, Z_COL + .135)
    stone.lathe([(r, z + Z_COL + q) for r, q in attic_base(d, Z_SHAFT - Z_COL)], 28, x, y)
    flutes, h = 24, Z_CAP - Z_SHAFT
    rings = []
    for t, depth in ((0, 0), (.025, .5), (.05, 1), (.33, 1), (.55, 1), (.75, 1), (.95, 1), (.975, .5), (1, 0)):
        r = d / 2 * (1.0 if t < .33 else 1 - .14 * ((t - .33) / .67) ** 1.6)
        ring = []
        for k in range(flutes):
            a0 = TAU * k / flutes
            pitch = TAU / flutes
            for s, inset in ((0, 0), (.14, 0), (.32, .7), (.5, 1), (.68, .7), (.86, 0)):
                a = a0 + pitch * s
                q = r * (1 - .055 * inset * depth)
                ring.append(f(uc + q * math.cos(a), vc + q * math.sin(a), Z_SHAFT + h * t))
        rings.append(ring)
    shaft.sweep(rings)
    capital(stone, f, uc, vc, Z_CAP, d, rng)


def capital(m, f, uc, vc, z0, d, rng):
    ch = Z_ENT - z0
    r = .43 * d
    x, y, z = f(uc, vc, 0.0)
    m.lathe([(0, z + z0), (r * 1.1, z + z0), (r * 1.12, z + z0 + .04), (r * 1.0, z + z0 + .07), (r * 1.0, z + z0 + .5 * ch),
             (r * 1.12, z + z0 + .78 * ch), (r * 1.2, z + z0 + .86 * ch), (0, z + z0 + .86 * ch)], 24, x, y)

    def p(a, b, zz):
        return f(uc + a, vc + b, zz)

    for row, (top, lean, wide) in enumerate(((.4, .16, .42), (.7, .24, .40))):
        for i in range(8):
            ang = TAU * (i + .5 * row) / 8 + .02 * rng.uniform(-1, 1)
            ca, sa = math.cos(ang), math.sin(ang)
            rings = []
            n = 11
            for j in range(n + 1):
                q = j / n
                out = r * (1.0 + lean * max(0, q - .25) ** 1.5 * 2.2) + (.08 * d * (q - .8) / .2 if q > .8 else 0)
                lobe = .8 + .2 * abs(math.sin(4.5 * math.pi * q))                 # the acanthus's lobes, serrated edges
                w = wide * d * (1 - .45 * max(0, q - .5) ** 1.1) * lobe * (.45 if q == 1 else 1)
                zz = z0 + .04 * ch + (top - .04) * ch * q - (.05 * ch * (q - .85) / .15 if q > .85 else 0)
                th = .045 * d
                rings.append([p(ca * o - sa * u, sa * o + ca * u, zz) for o, u in
                              ((out - th, -w / 2), (out + .01 * d, -w / 2), (out + th * .9, -w / 4), (out + th, 0), (out + th * .9, w / 4),
                               (out + .01 * d, w / 2), (out - th, w / 2))])
            m.sweep(rings)
    for i in range(4):                                  # corner volutes and the small inner helices: a stalk, then a coil
        ang = TAU * (i + .5) / 4
        for side, reach, size, zc in ((0, .7, .12, .76), (-1, .4, .065, .8), (1, .4, .065, .8)):
            b = ang + side * .45
            cb, sb = math.cos(b), math.sin(b)
            pts = []
            for k in range(6):                          # the stalk out of the leaves
                t = k / 5
                o = r * 1.05 + (reach * d - size * d - r * 1.05) * t
                pts.append(p(cb * o, sb * o, z0 + (.55 + (zc - .55) * t) * ch + size * d * t))
            for k in range(1, 15):                      # coiled in the plane through the axis
                t = k / 14
                rad = size * d * (1 - .8 * t)
                a2 = math.pi - TAU * 1.1 * t
                o = reach * d + rad * math.cos(a2)
                pts.append(p(cb * o, sb * o, z0 + zc * ch + rad * math.sin(a2)))
            m.tube(pts, .03 * d if side == 0 else .02 * d, 6)
    out = []                                            # abacus with hollow sides
    for i in range(4):
        for j in range(-3, 3):
            b = TAU * i / 4 + TAU / 4 + j / 3 * TAU / 8
            q = .86 * d * (1 - .24 * (1 - (j / 3) ** 2))
            out.append((q * math.cos(b), q * math.sin(b)))
    m.prism([p(a, b, z0 + .86 * ch) for a, b in out], [p(a * 1.03, b * 1.03, Z_ENT) for a, b in out])
    for i in range(4):                                  # the flower in the middle of each side of the abacus
        b = TAU * i / 4
        cb, sb = math.cos(b), math.sin(b)
        q = [(o, w) for o, w in ((.6 * d, -.07 * d), (.6 * d, .07 * d), (.72 * d, .07 * d), (.72 * d, -.07 * d))]
        m.prism([p(cb * o - sb * w, sb * o + cb * w, z0 + .8 * ch) for o, w in q], [p(cb * o - sb * w, sb * o + cb * w, Z_ENT - .02) for o, w in q])


def pilaster(m, face, x):
    """The fluted pilaster on the wall behind a free-standing column."""
    w = .5
    face.box(m, x - w - .05, x + w + .05, Z_COL, Z_COL + .45, 0, .14)            # base
    face.box(m, x - w, x + w, Z_COL + .45, Z_CAP, 0, .08)
    for k in range(7):                                                            # the fillets between the flutes
        c = x - w + .08 + k * (2 * w - .16) / 6
        face.box(m, c - .025, c + .025, Z_COL + .6, Z_CAP - .15, .08, .11)
    face.box(m, x - w, x + w, Z_CAP, Z_ENT - .2, 0, .12)                          # capital: bell, leaves, abacus
    for k in range(3):
        c = x - .32 + k * .32
        for y0, y1, o in ((Z_CAP + .02, Z_CAP + .4, .2), (Z_CAP + .3, Z_CAP + .7, .17)):
            face.box(m, c - .11, c + .11, y0, y1, .12, o)
    face.box(m, x - w - .08, x + w + .08, Z_ENT - .2, Z_ENT, 0, .2)


def blob(m, P, rings, n=14, folds=None):
    """A body part as rings (z, centre a, centre b, radius a, radius b) round a vertical axis."""
    out = []
    for z, ca, cb, ra, rb in rings:
        ring = []
        for k in range(n):
            t = TAU * k / n
            w = 1 + (folds(t, z) if folds else 0)
            ring.append(P(ca + ra * w * math.cos(t), z, cb + rb * w * math.sin(t)))
        out.append(ring)
    m.sweep(out)


def dacian(body, head, P, scale=1.0, seed=0):
    """A captive Dacian standing, cloaked, hands crossed in front, in the felt cap. P(a, z, b): a across him,
    b forwards, z up from his feet. Head and hands go to `head` (restored in white marble in 1732)."""
    rng = random.Random(seed)
    s = scale

    def Q(a, z, b):
        return P(a * s, z * s, b * s)

    lean = rng.uniform(-.03, .03)
    q = [(-.42, -.36), (.42, -.36), (.42, .38), (-.42, .38)]                # his own low base
    body.prism([Q(a, 0, b) for a, b in q], [Q(a, .12, b) for a, b in q])
    for sx in (-1, 1):                                                      # shoes and baggy trousers
        blob(body, Q, [(.11, sx * .13, .08, .001, .001), (.12, sx * .13, .08, .075, .14), (.18, sx * .13, .06, .075, .13), (.22, sx * .13, .02, .075, .09),
                       (.45, sx * .13, 0, .095, .095), (.8, sx * .125, 0, .11, .105), (.81, sx * .125, 0, .001, .001)], 10)
    folds = lambda t, z: .045 * math.sin(9 * t + 2 * z) * max(0.0, 1.35 - z) / .6    # noqa: E731
    blob(body, Q, [(.66, 0, 0, .001, .001), (.68, 0, 0, .37, .28), (.8, 0, 0, .36, .27), (1.1, 0, 0, .31, .23), (1.32, 0, 0, .29, .215),
                   (1.36, 0, 0, .31, .23), (1.42, 0, 0, .3, .22), (1.7, 0, .0, .33, .23), (1.92, 0, -.01, .36, .21), (2.03, 0, -.01, .31, .19),
                   (2.1, 0, 0, .11, .1), (2.13, 0, 0, .001, .001)], 18, folds=folds)
    # the cloak, pinned on the right shoulder: round the back and both sides, open in front, in deep folds
    rings = []
    for z, ra, rb in ((.62, .47, .37), (1.0, .45, .35), (1.4, .42, .32), (1.8, .4, .29), (2.0, .4, .27), (2.1, .33, .22)):
        ring = []
        for k in range(17):
            t = math.radians(58 + 244 * k / 16) + math.pi / 2
            w = 1 + .07 * math.sin(11 * t + z) * (2.15 - z) / 1.4
            ring.append(Q(ra * w * math.cos(t), z, -.02 + rb * w * math.sin(t)))
        for k in range(16, -1, -1):
            t = math.radians(58 + 244 * k / 16) + math.pi / 2
            w = 1 + .07 * math.sin(11 * t + z) * (2.15 - z) / 1.4
            ring.append(Q((ra - .045) * w * math.cos(t), z, -.02 + (rb - .045) * w * math.sin(t)))
        rings.append(ring)
    body.sweep(rings)
    for sx in (-1, 1):                                                    # arms, sleeved, crossed at the wrists
        pts = [Q(sx * .32, 1.98, -.01), Q(sx * .36, 1.78, .03), Q(sx * .34, 1.58, .1), Q(sx * .22, 1.48, .24), Q(sx * .02, 1.45 + .03 * sx, .3)]
        body.tube(pts, .085 * s, 8)
    blob(head, Q, [(1.38, 0, .32, .001, .001), (1.39, 0, .32, .11, .07), (1.48, 0, .32, .12, .075), (1.55, 0, .31, .09, .055), (1.56, 0, .31, .001, .001)], 10)
    blob(head, Q, [(2.08, lean, .01, .001, .001), (2.09, lean, .01, .075, .075), (2.2, lean, .02, .115, .12), (2.3, lean, .02, .125, .135),
                   (2.42, lean, .0, .12, .13), (2.5, lean, -.01, .09, .1), (2.53, lean, -.01, .001, .001)], 14)
    blob(head, Q, [(1.96, lean, .1, .001, .001), (1.98, lean, .1, .05, .035), (2.1, lean, .11, .1, .06), (2.24, lean, .1, .12, .065),
                   (2.3, lean, .07, .1, .05), (2.31, lean, .07, .001, .001)], 10)          # the long beard
    blob(head, Q, [(2.36, lean, -.005, .001, .001), (2.37, lean, -.005, .135, .145), (2.48, lean, -.005, .13, .14), (2.56, lean, .02, .1, .1),
                   (2.61, lean, .05, .05, .05), (2.62, lean, .06, .001, .001)], 14)        # the rounded felt cap, falling forwards


def figure(m, P, scale, seed):
    """A small standing draped figure for a keystone."""
    def Q(a, z, b):
        return P(a * scale, z * scale, b * scale)
    blob(m, Q, [(0, 0, 0, .001, .001), (0, 0, 0, .3, .22), (.4, 0, 0, .27, .2), (.9, 0, 0, .24, .18), (1.4, 0, 0, .26, .17), (1.62, 0, 0, .2, .14),
                (1.68, 0, 0, .07, .07), (1.75, 0, 0, .1, .11), (1.95, 0, 0, .1, .11), (2.02, 0, 0, .001, .001)], 12)
    m.tube([Q(-.25, 1.55, 0), Q(-.32, 1.25, .08), Q(-.2, 1.0, .18)], .06 * scale, 6)
    m.tube([Q(.25, 1.55, 0), Q(.35, 1.8, .05), Q(.36, 2.1, .05)], .06 * scale, 6)


# --------------------------------------------------------------------------
# The arch
# --------------------------------------------------------------------------

def vault(body, ribs, bosses, f, uc, r, spring, z_top, coffers, depth, band, rib):
    """The fill over an archway with its coffered soffit: front bands at the intrados, coffers sunk `depth` between
    them, crossed by ribs; a boss in each coffer. coffers: (round the arch, along the passage)."""
    na, nv = coffers
    cuts = 4 * na

    def fill(radius, v0, v1):
        pts = [(uc - radius * math.cos(math.pi * i / cuts), spring + radius * math.sin(math.pi * i / cuts)) for i in range(cuts + 1)]
        for (a, za), (b, zb) in zip(pts, pts[1:]):
            q = [(a, za), (b, zb), (b, z_top), (a, z_top)]
            body.prism([f(u, v0, z) for u, z in q], [f(u, v1, z) for u, z in q])

    fill(r, -D2, -D2 + band)
    fill(r, D2 - band, D2)
    fill(r + depth, -D2 + band, D2 - band)
    v0, v1 = -D2 + band, D2 - band

    def at(a, rad, v):
        return f(uc - rad * math.cos(a), v, spring + rad * math.sin(a))

    half = rib / 2 / r
    for k in range(na + 1):                                 # ribs along the passage
        a = math.pi * k / na
        a0, a1 = max(0.0, a - half), min(math.pi, a + half)
        q = [(a0, r), (a1, r), (a1, r + depth + .01), (a0, r + depth + .01)]
        ribs.prism([at(t, rad, v0) for t, rad in q], [at(t, rad, v1) for t, rad in q])
    for k in range(nv + 1):                                 # and round it
        v = v0 + (v1 - v0) * k / nv
        rings = []
        for i in range(cuts + 1):
            a = math.pi * i / cuts
            rings.append([at(a, rad, w) for rad, w in ((r, v - rib / 2), (r + depth + .01, v - rib / 2), (r + depth + .01, v + rib / 2), (r, v + rib / 2))])
        ribs.sweep(rings)
    for k in range(na):
        a = math.pi * (k + .5) / na
        for j in range(nv):
            v = v0 + (v1 - v0) * (j + .5) / nv
            s = min(math.pi * r / na, (v1 - v0) / nv) * .22
            base = [(a + s / r * math.cos(TAU * i / 8), v + s * math.sin(TAU * i / 8)) for i in range(8)]
            bosses.prism([at(t, r + depth, w) for t, w in base], [at(a + (t - a) * .45, r + depth - s * .5, v + (w - v) * .45) for t, w in base])


def build(f, d, state):
    old = state == "ruin"
    stone = "MarbleOld" if old else "Marble"
    rng = random.Random(315)
    name = d.get("name", "ArchConstantine")
    body = mesh(name, stone, joints="box", bevel=.02, rough=.008 if old else 0.0, grain=.8)
    mould = mesh(name + "Mouldings", stone, joints=False)
    reliefs = mesh(name + "Reliefs", stone, joints=False, smooth=60.0)
    slab = mesh(name + "Inscriptions", stone, joints=False)
    letters = None if old else mesh(name + "Letters", "Bronze", joints=False)
    shafts = mesh(name + "Shafts", "Giallo", joints=False)
    caps = mesh(name + "Capitals", stone, joints=False)
    dacians = mesh(name + "Dacians", "Pavonazzetto", joints=False, smooth=60.0)
    heads = mesh(name + "DacianHeads", "Marble", joints=False, smooth=60.0) if old else dacians
    porphyry = mesh(name + "Porphyry", "Porphyry", joints=False)
    dark = mesh(name + "Openings", "Window", joints=False)
    F, E = faces(f), ends(f)

    # ---- the body: piers, base course, pedestals, the fills over the archways, the attic
    cw, cc = CENTRAL
    sw, sc = SIDE
    piers = [(-W2, -U_SIDE - sw / 2), (-U_SIDE + sw / 2, -cw / 2), (cw / 2, U_SIDE - sw / 2), (U_SIDE + sw / 2, W2)]
    for u0, u1 in piers:
        body.box(f, u0, u1, -D2, D2, .3, Z_ATTIC)
        body.box(f, u0 - (.12 if u0 == -W2 else 0), u1 + (.12 if u1 == W2 else 0), -D2 - .12, D2 + .12, 0, .3)
    for uc in COLS:
        for s in (-1, 1):
            v0, v1 = sorted((s * D2, s * PED_V))
            body.box(f, uc - PED_W, uc + PED_W, v0, v1, .3, Z_COL)
            body.box(f, uc - PED_W - .3, uc + PED_W + .3, min(v0, s * (PED_V + .3)), max(v1, s * (PED_V + .3)), 0, .3)
    ribs = mesh(name + "Coffers", stone, joints=False)
    vault(body, ribs, ribs, f, 0.0, cw / 2, cc - cw / 2, Z_ATTIC, (13, 7), .2, .75, .16)
    for us in (-U_SIDE, U_SIDE):
        vault(body, ribs, ribs, f, us, sw / 2, sc - sw / 2, Z_ATTIC, (7, 8), .12, .55, .1)
    body.box(f, -W2, W2, -D2, D2, Z_ATTIC, Z_ATTIC_CORNICE + .6)                     # the attic, with its coping
    body.box(f, -W2 + .15, W2 - .15, -D2 + .15, D2 - .15, Z_ATTIC_CORNICE + .6, Z_TOP)
    for uc in COLS:
        for s in (-1, 1):
            v0, v1 = sorted((s * D2, s * VR))
            body.box(f, uc - .62, uc + .62, v0, v1, Z_ENT, Z_ATTIC)                  # the ressaut's core over the column
            v0, v1 = sorted((s * D2, s * (D2 + .25)))
            body.box(f, uc - LESENE, uc + LESENE, v0, v1, Z_ATTIC, Z_ATTIC_CORNICE)  # the attic's strip behind the statue
            v0, v1 = sorted((s * D2, s * (V_COL + .55)))
            body.box(f, uc - .75, uc + .75, v0, v1, Z_ATTIC, 17.4)                   # the statue's plinth
            moulding(mould, f, [(uc - .75, s * D2), (uc - .75, s * (V_COL + .55)), (uc + .75, s * (V_COL + .55)), (uc + .75, s * D2)][::-s],
                     [(-0.3, 0), (0, 0), (.05, .05), (.08, .12), (.08, .2), (-0.3, .2)], 17.2)
            moulding(mould, f, [(uc - .75, s * D2), (uc - .75, s * (V_COL + .55)), (uc + .75, s * (V_COL + .55)), (uc + .75, s * D2)][::-s],
                     [(-0.3, 0), (.1, 0), (.1, .08), (.04, .14), (0, .2), (-0.3, .2)], Z_ATTIC)

    # ---- mouldings round each pier at the pedestals' base and cornice, the imposts in the passages
    for u0, u1 in piers:
        loop = [(u0, -D2)]
        for uc in COLS:
            if u0 < uc < u1:
                loop += [(uc - PED_W, -D2), (uc - PED_W, -PED_V), (uc + PED_W, -PED_V), (uc + PED_W, -D2)]
        loop += [(u1, -D2), (u1, D2)]
        for uc in reversed(COLS):
            if u0 < uc < u1:
                loop += [(uc + PED_W, D2), (uc + PED_W, PED_V), (uc - PED_W, PED_V), (uc - PED_W, D2)]
        loop += [(u0, D2)]
        moulding(mould, f, loop, PED_BASE, .3, closed=True)
        moulding(mould, f, loop, PED_CORNICE, Z_COL - .55, closed=True)
        for edge, spring, back in ((u1, None, -1), (u0, None, 1)):
            if abs(edge) == W2:
                continue
            central = abs(edge) == cw / 2
            spring = cc - cw / 2 if central else sc - sw / 2
            ret = .4 if central else .3
            path = [(edge + back * ret, -D2), (edge, -D2), (edge, D2), (edge + back * ret, D2)]
            moulding(mould, f, path if back < 0 else path[::-1], IMPOST, spring - .35)

    # ---- entablature, breaking forward over each column, round the whole arch
    loop = [(-W2, -D2)]
    for uc in COLS:
        loop += [(uc - .62, -D2), (uc - .62, -VR), (uc + .62, -VR), (uc + .62, -D2)]
    loop += [(W2, -D2), (W2, D2)]
    for uc in reversed(COLS):
        loop += [(uc + .62, D2), (uc + .62, VR), (uc - .62, VR), (uc - .62, D2)]
    loop += [(-W2, D2)]
    moulding(mould, f, loop, ENTABLATURE, Z_ENT, closed=True)
    blocks_along(mould, f, loop, True, .18, .29, Z_ENT + 1.42, Z_ENT + 1.6, .075, .15, .1, rng, .12 if old else 0)    # dentils
    blocks_along(mould, f, loop, True, .38, .88, Z_ENT + 1.74, Z_ENT + 1.95, .15, .55, .1, rng, .1 if old else 0)     # modillions
    # the attic's base and cornice, breaking forward over its strips
    loop = [(-W2, -D2)]
    for uc in COLS:
        loop += [(uc - LESENE, -D2), (uc - LESENE, -D2 - .25), (uc + LESENE, -D2 - .25), (uc + LESENE, -D2)]
    loop += [(W2, -D2), (W2, D2)]
    for uc in reversed(COLS):
        loop += [(uc + LESENE, D2), (uc + LESENE, D2 + .25), (uc - LESENE, D2 + .25), (uc - LESENE, D2)]
    loop += [(-W2, D2)]
    moulding(mould, f, loop, ATTIC_BASE, Z_FIELD - .26, closed=True)
    moulding(mould, f, loop, ATTIC_CORNICE, Z_ATTIC_CORNICE, closed=True)

    # ---- columns and the pilasters behind them
    for uc in COLS:
        for s in (-1, 1):
            column(shafts, caps, f, uc, s * V_COL, rng)
            pilaster(caps, F[s], fx(s, uc))

    # ---- archivolts, keystones, spandrels
    for s in (-1, 1):
        face = F[s]
        archivolt(mould, f, 0.0, s * D2, s, cw / 2, cc - cw / 2, CENTRAL_ARCHIVOLT, 32)
        for us in (-U_SIDE, U_SIDE):
            archivolt(mould, f, us, s * D2, s, sw / 2, sc - sw / 2, SIDE_ARCHIVOLT, 24)
        for x, (y0, y1, hw, proj, fig) in ((0.0, (cc + .45 - .75, cc + 1.0, .38, .42, .55)), (fx(s, -U_SIDE), (sc - .1, sc + .9, .22, .3, .36)),
                                           (fx(s, U_SIDE), (sc - .1, sc + .9, .22, .3, .36))):
            face.box(mould, x - hw, x + hw, y0, y1, 0, proj)                                      # keystone console
            face.box(mould, x - hw - .05, x + hw + .05, y1, y1 + .08, 0, proj + .04)
            k = face.at(x)
            figure(reliefs, lambda a, z, b, k=k, y0=y0, proj=proj: k(a, y0 + .1 + z, proj - .02 + b), fig, int(x * 10))
        # central arch: Victories with trophies above, the Seasons below them; side arches: river gods
        ro = cw / 2 + CENTRAL_ARCHIVOLT[-1][0] - .04
        spring = cc - cw / 2
        for name_, x0, x1 in (("spa_cl", -4.35, -0.0), ("spa_cr", 0.0, 4.39)):
            relief(reliefs, face, name_, x0, x1, spring, spring + 4.44, .12, .03,
                   lambda x, y, sp=spring, r=ro: math.hypot(x, y - sp) > r and abs(x) > .45 and y < 12.4 and abs(abs(x) - 5.0) > .55,
                   d0=.0, seed=len(name_))
        for us in (-U_SIDE, U_SIDE):
            x = fx(s, us)
            sp = sc - sw / 2
            ro = sw / 2 + SIDE_ARCHIVOLT[-1][0] - .03
            left, right = ("spa_ll", "spa_lr") if x < 0 else ("spa_rl", "spa_rr")
            for name_, a, b in ((left, -2.85, 0.0), (right, 0.0, 2.75)):
                relief(reliefs, face.at(x), name_, a, b, sp, sp + 2.7, .11, .028,
                       lambda xx, y, sp=sp, r=ro, x=x: math.hypot(xx, y - sp) > r and abs(xx) > .27 and y < FRIEZE[0] - .12 and
                       min(abs(xx + x - c) for c in (-11.75, -5.0, 5.0, 11.75)) > .56, seed=len(name_) + 3)

    # ---- the side bays: Constantinian frieze, Hadrianic tondi on their (porphyry) fields, the votive band
    for s in (-1, 1):
        face = F[s]
        for us in (-U_SIDE, U_SIDE):
            x = fx(s, us)
            east = us > 0
            tag = {(-1, False): "sw", (-1, True): "se", (1, False): "nw", (1, True): "ne"}[(s, east)]
            fl = x - 2.6, x + 2.6
            face.box(body, fl[0] - .1, fl[1] + .1, FRIEZE[0] - .12, FRIEZE[1] + .18, 0, .04)
            relief(reliefs, face, "fri_" + tag, fl[0], fl[1], FRIEZE[0], FRIEZE[1], .11, .025, d0=.04, seed=7)
            band(mould, face, fl[0] - .12, fl[1] + .12, FRIEZE[1], BAND_CORNICE)
            band(mould, face, fl[0] - .12, fl[1] + .12, FRIEZE[0] - .12, BAND_FOOT)
            stays = not old or (s == 1 and not east)            # the porphyry survives only behind the north face's west pair
            if stays:
                face.box(porphyry, x - 2.75, x + 2.75, 9.62, 11.72, 0, .03)
            # which tondo is which, in the order a viewer reads them from the left
            names = {"ne": ("ton_n1", "ton_n2"), "nw": ("ton_n3", "ton_n4"), "sw": ("ton_s1", "ton_s2"), "se": ("ton_s3", "ton_s4")}[tag]
            for k, cx in enumerate((x - 1.33, x + 1.33)):
                name_, depth, cell = CASTS.get(names[k], (names[k], .11, .022))
                relief(reliefs, face, name_, cx - TONDO_R, cx + TONDO_R, TONDO_Z - TONDO_R, TONDO_Z + TONDO_R, depth, cell,
                       disc_mask(cx, TONDO_Z, TONDO_R - .01), d0=.035, seed=k)
                rim(mould, face.at(cx), TONDO_Z, TONDO_R - .03, TONDO_R + .075, .035, .16)
            # votive band: VOTIS X / VOTIS XX on the north, SIC X / SIC XX on the south, X on the left bay
            word = ("VOTIS " if s == 1 else "SIC ") + ("X" if x < 0 else "XX")
            spaced = " ".join(word)
            lettering(slab, letters, face, x - 2.5, x + 2.5, 11.85, 12.4, [spaced], [.34], .02, pegs=False, back=-.02)

    # ---- the attic: inscription in the middle, Aurelian panels between the statues
    for s in (-1, 1):
        face = F[s]
        lettering(slab, letters, face, -4.25, 4.25, Z_FIELD, 20.05, INSCRIPTION, [.39, .39] + [.35] * 6, .04, pegs=old, back=-.02)
        frame(mould, face, -4.25, 4.25, Z_FIELD, 20.05, .04)
        names = ("aur_n1", "aur_n2", "aur_n3", "aur_n4") if s == 1 else ("aur_s1", "aur_s2", "aur_s3", "aur_s4")
        for k, cx in enumerate((-9.725, -7.025, 7.025, 9.725)):
            relief(reliefs, face, names[k], cx - 1.1, cx + 1.1, 16.7, 19.9, .16, .022, d0=.03, seed=k + 20)
            face.box(body, cx - 1.1, cx + 1.1, 16.7, 19.9, 0, .03)
            frame(mould, face, cx - 1.1, cx + 1.1, 16.7, 19.9, .03)
        face.box(dark, fx(s, -1.75 if s == -1 else -1.45) - .28, fx(s, -1.75 if s == -1 else -1.45) + .28, 15.95, 16.42, 0, .01)
    F[1].box(dark, fx(1, -9.35) - .3, fx(1, -9.35) + .3, 15.95, 16.55, 0, .01)

    # ---- the ends: Constantinian frieze all across, Sol and Luna, the great Trajanic frieze in the attic
    for e, face in E.items():
        tag = "east" if e > 0 else "west"
        face.box(body, -3.6, 3.6, FRIEZE[0] - .12, FRIEZE[1] + .18, 0, .04)
        relief(reliefs, face, "fri_" + tag, -3.5, 3.5, FRIEZE[0], FRIEZE[1], .11, .025, d0=.04, seed=9)
        band(mould, face, -D2 - .02, D2 + .02, FRIEZE[1], BAND_CORNICE)
        band(mould, face, -D2 - .02, D2 + .02, FRIEZE[0] - .12, BAND_FOOT)
        face.box(body, -1.45, 1.45, TONDO_Z + .1 - 1.45, TONDO_Z + .1 + 1.45, 0, .02)               # the square field
        frame(mould, face, -1.45, 1.45, TONDO_Z + .1 - 1.45, TONDO_Z + .1 + 1.45, .02, .9)
        relief(reliefs, face, "ton_" + tag, -TONDO_R, TONDO_R, TONDO_Z + .1 - TONDO_R, TONDO_Z + .1 + TONDO_R, .12, .024,
               disc_mask(0, TONDO_Z + .1, TONDO_R - .01), d0=.03, seed=11)
        rim(mould, face, TONDO_Z + .1, TONDO_R - .03, TONDO_R + .075, .03, .15)
        relief(reliefs, face, "tra_" + tag, -2.3, 2.3, 16.85, 19.8, .2, .026, d0=.0, seed=13)
        frame(mould, face, -2.3, 2.3, 16.85, 19.8, 0.0, 1.3)
        if e > 0:
            face.box(dark, -1.2, -.6, 15.95, 16.65, 0, .01)                    # a light into the attic's chambers
        elif old:                                                              # the door to the stair, Clement XII's plaque
            face.box(dark, -1.6, -.4, 5.2, 7.85, 0, .01)
            frame(mould, face, -1.6, -.4, 5.2, 7.85, .0, 1.2)
            lettering(slab, None, face, .4, 1.9, 5.4, 7.85, PLAQUE, [.1] * len(PLAQUE), .05, bed=.008, pegs=False, back=-.02)
            frame(mould, face, .4, 1.9, 5.4, 7.85, .05, 1.2)

    # ---- the central passage: Trajanic panels under their inscriptions
    for e, text, tag in ((-1, "FVNDATORI QVIETIS", "pw"), (1, "LIBERATORI VRBIS", "pe")):
        face = Face(f, e * cw / 2, 0.0, -e, 0)
        relief(reliefs, face, "tra_" + tag, -2.7, 2.7, 4.4, 7.3, .2, .026, d0=.0, seed=17)
        lettering(slab, letters, face, -2.7, 2.7, 7.32, 7.78, [text], [.3], .03, pegs=old, back=-.02)
        frame(mould, face, -2.7, 2.7, 4.4, 7.78, .0, 1.3)

    # ---- pedestals: Victories on the fronts, soldiers with captives on the sides
    for i, uc in enumerate(COLS):
        for s in (-1, 1):
            front = Face(f, uc, s * PED_V, 0, s)
            relief(reliefs, front, ("ped_vic_a", "ped_vic_b")[(i + (s > 0)) % 2], -.65, .65, .95, 3.25, .1, .04, d0=.0, mirror=bool(i % 2), seed=i)
            frame(mould, front, -.65, .65, .95, 3.25, 0.0, .9)
            for e in (-1, 1):
                side = Face(f, uc + e * PED_W, s * (D2 + PED_V) / 2 + s * .05, e, 0)
                relief(reliefs, side, ("ped_sol_a", "ped_sol_b")[(i + (e > 0)) % 2], -.72, .72, .95, 3.25, .1, .04, d0=.0,
                       mirror=(e * s > 0), seed=i + 5)
                frame(mould, side, -.72, .72, .95, 3.25, 0.0, .9)

    # ---- the captive Dacians on their plinths
    k = 0
    for uc in COLS:
        for s in (-1, 1):
            stand = Face(f, uc, s * V_COL, 0, s)
            scanned_dacian(dacians, heads, lambda a, z, b, st=stand: st(a, 17.4 + z, .05 + b), 1.12, k)
            k += 1

    # ---- today: the paving round it and the railing
    if old:
        pave = mesh(name + "Paving", "TravertineOld", joints="box")
        pave.box(f, -W2 - 3.6, W2 + 3.6, -PED_V - 3.2, PED_V + 3.2, -.3, .0)
        railing(mesh(name + "Railing", "Steel", joints=False), pave, f, W2 + 2.9, PED_V + 2.3)
    else:
        mesh(name + "Paving", "Paving", joints="box").box(f, -W2 - 3.6, W2 + 3.6, -PED_V - 3.2, PED_V + 3.2, -.3, .0)


def band(m, face, x0, x1, z0, profile):
    """A straight moulding across a face."""
    rings = [[face(x, z0 + h, p) for p, h in profile] for x in (x0, x1)]
    m.sweep(rings)


def rim(m, face, cy, r0, r1, d0, h, n=48):
    """The moulded round frame of a tondo."""
    prof = [(r0, d0 - .02), (r1, d0 - .02), (r1, d0 + h * .5), (r1 - .03, d0 + h), (r0 + .03, d0 + h), (r0, d0 + h * .6)]
    rings = []
    for i in range(n):
        a = TAU * i / n
        rings.append([face(r * math.cos(a), cy + r * math.sin(a), dd) for r, dd in prof])
    m.sweep(rings, closed=True)


def railing(m, kerb, f, eu, ev):
    """The iron railing round the arch today, on a low travertine kerb: spiked bars 12 cm apart, 2.1 m high."""
    pts = [(-eu, -ev), (eu, -ev), (eu, ev), (-eu, ev)]
    for (a, b), (c, e) in zip(pts, pts[1:] + pts[:1]):
        L = math.hypot(c - a, e - b)
        tu, tv = (c - a) / L, (e - b) / L
        nu, nv = tv, -tu
        q = [(a - nu * .2, b - nv * .2), (c - nu * .2, e - nv * .2), (c + nu * .2, e + nv * .2), (a + nu * .2, b + nv * .2)]
        kerb.prism([f(u, v, -.05) for u, v in q], [f(u, v, .25) for u, v in q])
        for z0, z1 in ((.3, .36), (1.0, 1.05), (1.85, 1.91)):
            q = [(a - nu * .02, b - nv * .02), (c - nu * .02, e - nv * .02), (c + nu * .02, e + nv * .02), (a + nu * .02, b + nv * .02)]
            m.prism([f(u, v, z0) for u, v in q], [f(u, v, z1) for u, v in q])
        n = int(L / .12)
        for i in range(n):
            u, v = a + tu * L * i / n, b + tv * L * i / n
            w = .035 if i % 20 == 0 else .011
            q = [(u - w, v - w), (u + w, v - w), (u + w, v + w), (u - w, v + w)]
            m.prism([f(x, y, .25) for x, y in q], [f(x, y, 2.0) for x, y in q])
            x, y, z = f(u, v, 2.14)
            m.solid([f(x_, y_, 2.0) for x_, y_ in q] + [(x, y, z)], [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])

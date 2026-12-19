"""The Meta Sudans as it stood about 130 AD: the Flavian fountain west of the amphitheatre, running.

Recorded (reference/surroundings_research.md, "1. Meta Sudans"): 17 m high, perhaps 18; a core 7 m across at its
foot with the shaft of a lead pipe up its middle; a base cylinder clad in marble, "perhaps articulated in niches",
under a cone crowned by "a flower or a sphere" (a bronze ball pierced with holes); the water came out at the top
and ran down the outside into a round pool 16 m across and 1.4 m deep. The coin of Titus shows a slender tapering
cone with a finial on a base; the photographs of the 1860s show the stripped core rising in offset tiers.

Estimates, where the records are silent: the split of the height between drum and cone, the drum's width, eight
niches between plain pilasters, the mouldings, the parapet, the paved ring, the finial's size. No statues stand in
the niches: none are attested.

Heights below are metres above the valley's basalt paving. The parts are made here as finished meshes with their
own normals and two UV sets (trees.own), not by the kit's clean-up:
    UV0  the ashlar the stone material draws: one block is W along and H up, in these units; (-1000, -1000) none
    UV1  x: the way round, 0..1. y >= 0: water runs here, metres down from the finial's seat (the wet film).
         y < 0: -(1 + how dry), 0 at the water's edge or under the cornice's drip, 9 where no water comes.
The water and the falling threads have their own layouts: see water() and threads(). Materials: ue/scripts/fountain.py.
"""

import json
import math
import os

import numpy as np

import trees as T
from kit import TAU, mesh

NOJ = (-1000.0, -1000.0)
W, H = 1.2, 0.6                  # one block of the fountain's marble in UV0 (MetaMarble's AshlarWidth, AshlarHeight)
DRY = 9.0
G = 9.81
N = 128                          # steps round the drum and the cone: a 17 cm chord on the cone's foot

FACTS = os.path.join(T.TEXTURES, "Fountain", "MetaSudans.json")    # see build()
WATER = .26                      # the pool's surface above the paving
THREADS = 64                     # falls from the cornice's drip edge
SPEED_OUT = .35                  # the water leaves the drip edge at this speed outwards, m/s


def drip(d):
    """The cornice's drip edge: radius, height."""
    return d["drum"] / 2 + .52, d["drum_height"] - .25


def thread_angle(i):
    """Where fall i leaves the drip edge: evenly round, each a little off its place (the pool's material has the same sum)."""
    return TAU * (i + .3 * math.sin(7.0 * i + 1.3)) / THREADS


def thread_flow(i):
    """How much comes down fall i: from a string of drops (0.1) to an unbroken thread (1)."""
    return .55 + .45 * math.sin(2.4 * i + .7)


class Surf:
    """Triangles with a normal and two UVs at every vertex, in metres from the fountain's foot (x, y, z0)."""

    def __init__(self, x, y, z0):
        self.o = (x, y, z0)
        self.v, self.n, self.uv0, self.uv1, self.t = [], [], [], [], []

    def add(self, p, n, uv0=NOJ, uv1=(0.0, -1.0 - DRY)):
        self.v.append((self.o[0] + p[0], self.o[1] + p[1], self.o[2] + p[2]))
        self.n.append(n)
        self.uv0.append(uv0)
        self.uv1.append(uv1)
        return len(self.v) - 1

    def quad(self, a, b, c, d):
        self.t += [(a, b, c), (a, c, d)]

    def grid(self, rows):
        for r0, r1 in zip(rows, rows[1:]):
            for j in range(len(r0) - 1):
                self.quad(r0[j], r0[j + 1], r1[j + 1], r1[j])

    def register(self, name, material):
        """Each triangle wound the way its normals look (the materials are two-sided and turn the normal of a
        face seen from behind), slivers left out."""
        V, NR, F = np.array(self.v), np.array(self.n), np.array(self.t)
        fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
        keep = np.linalg.norm(fn, axis=1) > 1e-9
        F, fn = F[keep], fn[keep]
        back = np.einsum("ij,ij->i", fn, NR[F].sum(1)) < 0
        F[back] = F[back][:, ::-1]
        NR = NR / np.maximum(np.linalg.norm(NR, axis=1), 1e-9)[:, None]
        # Unreal turns V over when it reads the file (v becomes 1 - v): written turned, so the materials read these numbers
        uv0 = [(u, v if u < -500.0 else 1.0 - v) for u, v in self.uv0]
        uv1 = [(u, 1.0 - v) for u, v in self.uv1]
        T.own(name, material, (self.v, [tuple(f) for f in F.tolist()], uv0, uv1, [tuple(q) for q in NR.tolist()]), shared=False)
        return len(F)


# --------------------------------------------------------------------------
# Turned work: a chain of runs, each a list of (r, z, ut, v, y1). ut: UV0.x over the whole way round (None: no
# joints), v: UV0.y, y1: UV1.y. Along a run the surface is smooth; a run ends where the UVs break or at an arris.
# The chain goes up the outside and inwards over the top, so the outside is on the right of the way it runs.
# --------------------------------------------------------------------------

def soften(pts, rad=.012, steps=3, over=40.0):
    """Round the corners of a line of (r, z) that turn by more than `over` degrees: no knife edges on stone."""
    pts = [p for k, p in enumerate(pts) if not k or math.dist(p, pts[k - 1]) > 1e-6]
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        d0, d1 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        l0, l1 = math.hypot(*d0), math.hypot(*d1)
        turn = math.degrees(math.acos(max(-1.0, min(1.0, (d0[0] * d1[0] + d0[1] * d1[1]) / (l0 * l1)))))
        if turn < over:
            out.append(b)
            continue
        k = min(rad, .4 * l0, .4 * l1)
        p0, p1 = (b[0] - d0[0] / l0 * k, b[1] - d0[1] / l0 * k), (b[0] + d1[0] / l1 * k, b[1] + d1[1] / l1 * k)
        for i in range(steps + 1):
            t = i / steps
            out.append(tuple((1 - t) ** 2 * p0[j] + 2 * t * (1 - t) * b[j] + t * t * p1[j] for j in (0, 1)))
    out.append(pts[-1])
    return out


def arc(cr, cz, rad, a0, a1, steps=6):
    return [(cr + rad * math.cos(math.radians(a0 + (a1 - a0) * i / steps)), cz + rad * math.sin(math.radians(a0 + (a1 - a0) * i / steps)))
            for i in range(steps + 1)]


def plain(pts, y1=-1.0 - DRY):
    """A run without joints; y1 a number or a function of (r, z)."""
    return [(r, z, None, 0.0, y1(r, z) if callable(y1) else y1) for r, z in pts]


def _turn(a, b, c):
    d0, d1 = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
    l0, l1 = math.hypot(*d0) or 1e-9, math.hypot(*d1) or 1e-9
    return math.degrees(math.acos(max(-1.0, min(1.0, (d0[0] * d1[0] + d0[1] * d1[1]) / (l0 * l1)))))


def _chain(runs, hard):
    """The runs cut at their sharp corners, and a normal (r, z) for every point: smooth along a run and across to
    the next run where the surface does not turn sharply there."""
    cut = []
    for run in runs:
        run = [p for k, p in enumerate(run) if not k or math.hypot(p[0] - run[k - 1][0], p[1] - run[k - 1][1]) > 1e-6]
        cur = [run[0]]
        for k in range(1, len(run) - 1):
            cur.append(run[k])
            if _turn(run[k - 1], run[k], run[k + 1]) > hard:
                cut.append(cur)
                cur = [run[k]]
        cur.append(run[-1])
        cut.append(cur)

    def seg(a, b):
        ln = math.hypot(b[0] - a[0], b[1] - a[1]) or 1e-9
        return ((b[1] - a[1]) / ln, -(b[0] - a[0]) / ln)
    segs = [[seg(a, b) for a, b in zip(run, run[1:])] for run in cut]
    limit = math.cos(math.radians(hard))
    normals = []
    for i, run in enumerate(cut):
        ns = []
        for k in range(len(run)):
            own = [segs[i][j] for j in (k - 1, k) if 0 <= j < len(segs[i])]
            other = None
            if k == 0 and i and math.dist(cut[i - 1][-1][:2], run[0][:2]) < 1e-6:
                other = segs[i - 1][-1]
            elif k == len(run) - 1 and i + 1 < len(cut) and math.dist(run[-1][:2], cut[i + 1][0][:2]) < 1e-6:
                other = segs[i + 1][0]
            if other and other[0] * own[0][0] + other[1] * own[0][1] >= limit:
                own = own + [other]
            nr, nz = sum(q[0] for q in own), sum(q[1] for q in own)
            ln = math.hypot(nr, nz) or 1e-9
            ns.append((nr / ln, nz / ln))
        normals.append(ns)
    return cut, normals


def flowing(runs, s0=0.0):
    """UV1.y of a wet chain: metres down the surface from its upper end."""
    lengths, total = [], 0.0
    prev = None
    for run in runs:
        row = []
        for p in run:
            if prev is not None:
                total += math.hypot(p[0] - prev[0], p[1] - prev[1])
            prev = p
            row.append(total)
        lengths.append(row)
    return [[(r, z, ut, v, s0 + total - ln) for (r, z, ut, v, _), ln in zip(run, row)] for run, row in zip(runs, lengths)]


def lathe(s, runs, angles=None, hard=40.0, joint=0.0, lift=None):
    """Turn the chain about the fountain's axis at the given angles (default: all round in N steps). joint: the
    first and last angle are the ends of one stone, drawn in by this much with the normals leaning into the gap,
    so two stones side by side have a V joint between them. lift(x, y): added to every height (the ground's)."""
    if angles is None:
        angles = [TAU * j / N for j in range(N + 1)]
    cut, normals = _chain(runs, hard)
    for run, ns in zip(cut, normals):
        rows = []
        for (r, z, ut, v, y1), (nr, nz) in zip(run, ns):
            row = []
            for j, a in enumerate(angles):
                c, sn = math.cos(a), math.sin(a)
                rr, zz, n3 = r, z, (nr * c, nr * sn, nz)
                if joint and j in (0, len(angles) - 1):
                    rr, zz = r - nr * joint, z - nz * joint
                    side = -1.0 if j == 0 else 1.0
                    n3 = (n3[0] - side * sn, n3[1] + side * c, n3[2])
                p = (rr * c, rr * sn, zz)
                if lift:
                    p = (p[0], p[1], zz + lift(p[0], p[1]))
                row.append(s.add(p, n3, NOJ if ut is None else (ut * a / TAU, v), (a / TAU, y1)))
            rows.append(row)
        s.grid(rows)


def sector(s, r0, r1, a0, a1, z0, z1, y1=-1.0 - DRY, top=True, bottom=True):
    """A block bent to the drum: its front at r1, the sides, the top and the underside."""
    steps = max(1, int(math.ceil((a1 - a0) * r1 / .15)))
    ang = [a0 + (a1 - a0) * j / steps for j in range(steps + 1)]

    def face(pts, n):
        return [s.add(p, n(p) if callable(n) else n, NOJ, (math.atan2(p[1], p[0]) % TAU / TAU, y1)) for p in pts]

    def out(p):
        ln = math.hypot(p[0], p[1])
        return (p[0] / ln, p[1] / ln, 0.0)
    s.grid([face([(r1 * math.cos(a), r1 * math.sin(a), z) for a in ang], out) for z in (z0, z1)])
    for a, side in ((a0, -1.0), (a1, 1.0)):
        n = (-side * math.sin(a), side * math.cos(a), 0.0)
        s.grid([face([(r * math.cos(a), r * math.sin(a), z) for r in (r0, r1)], n) for z in (z0, z1)])
    for z, n, wanted in ((z1, (0.0, 0.0, 1.0), top), (z0, (0.0, 0.0, -1.0), bottom)):
        if wanted:
            s.grid([face([(r * math.cos(a), r * math.sin(a), z) for a in ang], n) for r in (r0, r1)])


# --------------------------------------------------------------------------
# The parts
# --------------------------------------------------------------------------

def cone(s, d):
    """Everything the water runs over, from the cornice's drip edge up: the corona's face, the weathering on top
    of the drum, the cone in courses of a little over two Roman feet, set back a little after every third (the
    stripped core in the photographs of the 1860s rises in such offset tiers, each some 1.9 m high), and the
    finial's seat. A straight taper, no swelling."""
    r_foot, r_top = d["core"] / 2, .50
    zc = d["drum_height"]
    z_foot, z_seat = zc + .25, d["height"] - .45
    bands, per_band, back = 6, 3, .04                            # bands 1.9 m high, as the core's tiers in the photographs
    ch = (z_seat - z_foot) / (bands * per_band)
    span = per_band * ch

    def line(z):
        return r_foot + (r_top - r_foot) * (z - z_foot) / (z_seat - z_foot)

    def rad(band, z):
        """A band's face leans a little less than the cone, so each band stands back from the one below."""
        return line(z) + back * ((z - z_foot - band * span) / span - .5)
    dr, dz = drip(d)
    runs = [plain(soften([(dr, dz), (dr, zc - .09)] + arc(dr + .055, zc - .09, .055, 180, 110, 3)[1:] + [(dr + .05, zc - .03), (dr + .05, zc),
                          (dr - .02, zc + .012), (r_foot + .12, zc + .12), (r_foot + .12, zc + .19), (rad(0, z_foot), z_foot)]))]
    # the ledges between the bands: small weatherings with rounded arrises; the courses run from one to the next
    ledges = []
    for band in range(bands - 1):
        z1 = z_foot + (band + 1) * span
        ledges.append(soften([(rad(band, z1 - .03), z1 - .03), (rad(band, z1), z1), (rad(band + 1, z1 + .025), z1 + .025),
                              (rad(band + 1, z1 + .055), z1 + .055)], rad=.008)[1:-1])
    for band in range(bands):
        z0 = z_foot + band * span
        for c in range(per_band):
            lo = ledges[band - 1][-1] if band and c == 0 else (rad(band, z0 + c * ch), z0 + c * ch)
            hi = ledges[band][0] if band + 1 < bands and c == per_band - 1 else (rad(band, z0 + (c + 1) * ch), z0 + (c + 1) * ch)
            row = band * per_band + c
            blocks = max(4, round(TAU * line(z0 + (c + .5) * ch) / 1.3))
            runs.append([(*lo, blocks * W, row * H + .0005, 0.0), (*hi, blocks * W, (row + 1) * H - .0005, 0.0)])
        if band + 1 < bands:
            runs.append(plain(ledges[band]))
    rt = rad(bands - 1, z_seat)
    seat = [(rt, z_seat)] + arc(rt, z_seat + .07, .07, -90, 90, 6) + [(rt - .04, z_seat + .14), (rt - .04, z_seat + .22)] \
        + arc(rt + .14, z_seat + .22, .18, 180, 110, 4)[1:] + [(rt + .12, z_seat + .40), (rt + .12, z_seat + .45), (.20, z_seat + .47)]
    runs.append(plain(soften(seat)))
    runs = flowing(runs)
    s.cone_end = runs[1][0][4]                                   # metres of wet surface from the seat's top to the cone's foot
    lathe(s, runs)


def drum(s, d):
    """The base cylinder: a plinth standing in the pool, an Attic foot, the wall with eight round-headed niches
    between plain pilasters, a frieze and the cornice's underside out to its drip edge."""
    R = d["drum"] / 2
    z0, z1 = 1.20, d["drum_height"] - .60
    dr, dz = drip(d)

    def dry(r, z):                                               # the pool's edge on the plinth, the runs under the cornice
        return -1.0 - min(DRY, max(0.0, (z - WATER) / .12), max(0.0, (dz - z) / 1.3) + (0.0 if r > R - .02 else DRY))
    foot = soften([(R + .38, .08), (R + .38, .72), (R + .30, .78), (R + .30, .80)]) + arc(R + .20, .90, .10, -90, 90, 6) \
        + [(R + .16, 1.00), (R + .16, 1.03)] + arc(R + .16, 1.12, .09, -90, -180, 5) + arc(R + .07, 1.16, .04, -90, 90, 4) + [(R, z0)]
    lathe(s, [plain(foot, dry)])
    # the frieze, a quarter round and a hollow under the corona, its flat underside with a drip groove near the edge
    top = soften([(R, z1 - .03), (R + .05, z1), (R + .05, z1 + .19)]) + arc(R + .05, z1 + .26, .07, -90, 0, 4)[1:] \
        + soften([(R + .12, z1 + .26), (R + .12, z1 + .28), (R + .15, z1 + .28)], rad=.005)[1:] + arc(R + .22, z1 + .28, .07, 180, 90, 4)[1:] \
        + soften([(R + .22, dz), (dr - .06, dz), (dr - .06, dz + .025), (dr - .03, dz + .025), (dr - .03, dz), (dr, dz)], rad=.004)[1:]
    lathe(s, [plain(top, dry)])
    bays = d.get("niches", 8)
    bay = TAU / bays
    nw, sill, spring, deep = 1.50, 1.62, 2.86, .62            # the niche: width, sill, springing, depth
    kn = 16
    course = (z1 - z0) / 5
    blocks = round(TAU * R / 1.25)

    def wall(a, z):
        return s.add((R * math.cos(a), R * math.sin(a), z), (math.cos(a), math.sin(a), 0.0), (blocks * W * a / TAU, (z - z0) / course * H),
                     (a / TAU, dry(R, z)))
    for b in range(bays):
        ac = b * bay
        side = int(math.ceil((bay * R / 2 - nw / 2) / .16))
        for sgn in (-1, 1):                                       # the wall either side of the niche
            xs = [sgn * (nw / 2 + (bay * R / 2 - nw / 2) * k / side) for k in range(side + 1)]
            s.grid([[wall(ac + x / R, z) for x in xs] for z in (z0, sill, spring, z1)])
        al = [math.pi * i / kn for i in range(kn + 1)]
        xs = [-nw / 2 * math.cos(a) for a in al]
        up = [spring + math.sqrt(max(0.0, (nw / 2) ** 2 - x * x)) for x in xs]
        s.grid([[wall(ac + x / R, z0) for x in xs], [wall(ac + x / R, sill) for x in xs]])       # under the sill
        s.grid([[wall(ac + x / R, z) for x, z in zip(xs, up)], [wall(ac + x / R, z1) for x in xs]])   # over the arch

        def inside(x, depth, z, ref):
            """A point of the niche's lining, x along the wall and `depth` into it, with the normal a function gives."""
            a, r = ac + x / R, R - depth
            p = (r * math.cos(a), r * math.sin(a), z)
            n = ref(p)
            return s.add(p, n, NOJ, (a / TAU, -1.0 - DRY))

        def lining(alpha, beta):
            """Its upright half-cylinder (beta 0) and the quarter sphere over it."""
            x, depth, z = -nw / 2 * math.cos(alpha) * math.cos(beta), deep * math.sin(alpha) * math.cos(beta), spring + nw / 2 * math.sin(beta)
            # the normal: towards the niche's axis, as on an ellipsoid of these radii
            nx, nd, nz = math.cos(alpha) * math.cos(beta) / (nw / 2), -math.sin(alpha) * math.cos(beta) / deep, -math.sin(beta) / (nw / 2)
            a = ac + x / R
            n = (-nd * math.cos(a) - nx * math.sin(a), -nd * math.sin(a) + nx * math.cos(a), nz)
            return x, depth, z, n
        rows = []
        for z in (sill, spring):
            row = []
            for a in al:
                x, depth, _, n = lining(a, 0.0)
                row.append(inside(x, depth, z, lambda p, n=n: (n[0], n[1], 0.0)))
            rows.append(row)
        s.grid(rows)
        rows = []
        for j in range(kn // 2 + 1):
            row = []
            for a in al:
                x, depth, z, n = lining(a, math.pi / 2 * j / (kn // 2))
                row.append(inside(x, depth, z, lambda p, n=n: n))
            rows.append(row)
        s.grid(rows)
        front = [inside(x, 0.0, sill, lambda p: (0.0, 0.0, 1.0)) for x in xs]                 # the niche's floor
        back = [inside(x, deep * math.sin(a), sill, lambda p: (0.0, 0.0, 1.0)) for x, a in zip(xs, al)]
        s.grid([front, back])
        # the sill: a slab on a smaller course (estimate, as all the niche's dressing)
        for out, half, za, zb in ((.10, nw / 2 + .17, sill - .06, sill), (.055, nw / 2 + .12, sill - .17, sill - .06)):
            sector(s, R - .02, R + out, ac - half / R, ac + half / R, za, zb)
        # imposts at the springing, and on them the archivolt: a band of two faces round the head
        for sgn in (-1, 1):
            xa, xb = sorted((sgn * nw / 2, sgn * (nw / 2 + .25)))
            for out, za, zb in ((.085, spring - .06, spring), (.055, spring - .14, spring - .06)):
                sector(s, R - .02, R + out, ac + xa / R, ac + xb / R, za, zb)

        def round_head(off, out):
            """A point of the archivolt: `off` outside the opening's edge, `out` proud of the wall, at each step round the head."""
            row = []
            for be in al:
                x, z = -(nw / 2 + off) * math.cos(be), spring + (nw / 2 + off) * math.sin(be)
                a = ac + x / R
                row.append(((R + out) * math.cos(a), (R + out) * math.sin(a), z, a, be))
            return row
        for (o0, p0), (o1, p1), face in (((0.0, 0.0), (0.0, .045), -1), ((0.0, .045), (.11, .045), 0), ((.11, .045), (.11, .075), -1),
                                         ((.11, .075), (.20, .075), 0), ((.20, .075), (.20, 0.0), 1)):
            rows = []
            for off, out in ((o0, p0), (o1, p1)):
                row = []
                for x, y, z, a, be in round_head(off, out):
                    if face:                                     # an edge of the band: it looks along the wall, to or from the opening
                        k = face * -math.cos(be)
                        n = (-k * math.sin(a), k * math.cos(a), face * math.sin(be))
                    else:
                        n = (math.cos(a), math.sin(a), 0.0)
                    row.append(s.add((x, y, z), n, NOJ, (a / TAU, dry(R + .1, z))))
                rows.append(row)
            s.grid(rows)
        # the pilaster on the bay's edge, Tuscan (estimate): plinth, torus and fillet; shaft; astragal, neck, echinus, abacus
        ap = ac + bay / 2
        zb, zt = z0, z1 - .02
        for half, out, za, zc in ((.34, .13, zb, zb + .12), (.33, .115, zb + .12, zb + .145), (.335, .13, zb + .145, zb + .195),
                                  (.33, .115, zb + .195, zb + .22), (.285, .08, zb + .22, zb + .26), (.26, .06, zb + .26, zt - .34),
                                  (.275, .08, zt - .34, zt - .30), (.26, .06, zt - .30, zt - .22), (.275, .075, zt - .22, zt - .185),
                                  (.295, .095, zt - .185, zt - .15), (.31, .11, zt - .15, zt - .11), (.34, .13, zt - .11, zt)):
            sector(s, R - .02, R + out, ap - half / R, ap + half / R, za, zc, y1=dry(R + .1, (za + zc) / 2))


def basin(s, d, stones=40):
    """The pool's parapet at sitting height: stones with a moulded coping, a V joint between each two."""
    ri = d["basin_past"] / 2

    def dry(r, z):
        return -1.0 - (min(DRY, max(0.0, (z - WATER) / .10)) if r < ri + .2 else DRY)
    prof = soften([(ri + .47, .02), (ri + .47, .10), (ri + .44, .125), (ri + .44, .34)], rad=.006) + arc(ri + .49, .34, .05, 180, 90, 3)[1:] \
        + arc(ri + .49, .445, .055, -90, 90, 6)[1:] + [(ri + .40, .50), (ri - .045, .495)] + arc(ri - .045, .44, .055, 90, 270, 6)[1:] \
        + [(ri - .02, .385)] + arc(ri - .02, .365, .02, 90, 0, 3)[1:] + [(ri, .08)]
    step = TAU / stones
    gap = .006 / (ri + .45)
    for k in range(stones):
        a0, a1 = k * step, (k + 1) * step
        lathe(s, [plain(prof, dry)], angles=[a0, a0 + gap] + [a0 + step * j / 4 for j in (1, 2, 3)] + [a1 - gap, a1], joint=.006)


def paving(s, d, ground):
    """A ring of travertine slabs round the parapet, falling away from it a little and ending in a rounded nose
    that goes down into the valley's basalt, so the two meet without a gap (the basalt runs on underneath)."""
    r0, r1 = d["basin_past"] / 2 + .40, d["basin_past"] / 2 + d.get("paved_ring", 2.6)
    slabs = round(TAU * (r0 + r1) / 2 / 1.5)

    def lift(x, y):
        k = min(1.0, max(0.0, (math.hypot(x, y) - r0 - .1) / (r1 - r0 - .4)))
        return k * (ground(x, y) - s.top)                        # level at the parapet, the basalt's own height at the edge
    rows = 2
    pts = [(r0, .05), ((r0 + r1) / 2, .035), (r1 - .25, .018)] + arc(r1 - .25, .018 - .12, .12, 90, 35, 4)[1:] + [(r1, -.06)]
    pts = pts[::-1]                                              # from the outer edge inwards: a chain's top faces up that way
    span = math.hypot(r1 - r0, .1)
    lathe(s, [[(r, z, slabs * 1.9, .001 + (rows * 1.25 - .002) * min(1.0, math.hypot(r - r0, z - .05) / span), -1.0 - DRY) for r, z in pts]], lift=lift)


def water(s, d):
    """The pool's surface: a flat ring from inside the plinth to inside the parapet. UV0: metres east and north
    of the fountain's axis (the material works the falls' places, the rings and the pool's floor out from them);
    UV1: the pool's inner and outer radius (the plinth's and the parapet's faces under water)."""
    r0, r1 = d["drum"] / 2 + .30, d["basin_past"] / 2 + .03
    rows = []
    for r in (r0, r1):
        rows.append([s.add((r * math.cos(a), r * math.sin(a), WATER), (0.0, 0.0, 1.0), (r * math.cos(a), r * math.sin(a)),
                           (d["drum"] / 2 + .38, d["basin_past"] / 2)) for a in [TAU * j / 96 for j in range(97)]])
    s.grid(rows)


SPOUT_SPEED = .28                # the water leaves the finial's spouts at this speed, m/s: it spills, it does not jet


def spouts(d):
    """The finial's spouts: the ball's centre (from the fountain's foot), its radius, and the way each points."""
    rb = d.get("finial", 1.0) / 2
    c = (0.0, 0.0, d["height"] + .10 + rb)
    out = []
    for elev, count, turn in ((-25, 12, 0.0), (8, 12, .5), (40, 8, 0.0), (66, 4, .5)):
        for k in range(count):
            a, e = TAU * (k + turn) / count, math.radians(elev)
            out.append((math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)))
    return c, rb, out


def threads(s, d):
    """All the water in the air, one mesh, one material (MetaFall). UV1.y says which kind a strip is.
    The falls from the drip edge (UV1.y 0..1, how much comes down each): two upright strips crossing on the path
    (out at SPEED_OUT, down as a stone falls). UV0: across the strip 0..1, seconds since the water left the edge;
    UV1.x: the fall's number (and .5 for its second strip).
    The veil between them (UV1.y 2): one sheet all round on the same path; UV0: falls along it, seconds.
    The mist where they land (UV1.y 3): two low bands round the landing line; UV0: falls along, height 0..1.
    The arcs from the finial's spouts (as the falls, numbered from 200): out at SPOUT_SPEED until they meet the
    ball, the seat or the cone."""
    r_d, z_d = drip(d)
    t_end = math.sqrt(2 * (z_d - WATER + .04) / G)
    half = .07

    def path(t):
        return r_d + .01 + SPEED_OUT * t, z_d - .5 * G * t * t
    for i in range(THREADS):
        a = thread_angle(i)
        out, tan = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
        for strip, (ax, nrm) in enumerate(((tan, out), (out, tan))):
            rows = []
            for k in range(9):
                t = t_end * k / 8
                r, z = path(t)
                rows.append([s.add((r * out[0] + side * half * ax[0], r * out[1] + side * half * ax[1], z), (nrm[0], nrm[1], 0.0),
                                   (.5 + .5 * side, t), (i + .5 * strip, thread_flow(i))) for side in (-1, 1)])
            s.grid(rows)
    ang = [TAU * j / N for j in range(N + 1)]
    rows = []
    for k in range(9):
        t = t_end * k / 8
        r, z = path(t)
        rows.append([s.add((r * math.cos(a), r * math.sin(a), z), (math.cos(a), math.sin(a), 0.0), (a / TAU * THREADS, t), (0.0, 2.0)) for a in ang])
    s.grid(rows)
    r_w = path(math.sqrt(2 * (z_d - WATER) / G))[0]
    for r0, lean in ((r_w - .22, -.10), (r_w + .22, .45)):
        rows = [[s.add(((r0 + lean * h) * math.cos(a), (r0 + lean * h) * math.sin(a), WATER + .02 + .55 * h), (math.cos(a), math.sin(a), 0.0),
                       (a / TAU * THREADS, h), (0.0, 3.0)) for a in ang] for h in (0.0, .5, 1.0)]
        s.grid(rows)
    # the spouts
    c, rb, dirs = spouts(d)
    z_foot, z_seat = d["drum_height"] + .25, d["height"] - .45

    def solid(p):
        r = math.hypot(p[0], p[1])
        if math.dist(p, c) < rb - .01:
            return True
        if z_seat <= p[2] <= d["height"] + .02:
            return r < .70                                       # the seat's top, and a little more: what just clears its lip runs down it
        return p[2] < z_seat and r < d["core"] / 2 + (.5 - d["core"] / 2) * (p[2] - z_foot) / (z_seat - z_foot) + .02
    for i, u in enumerate(dirs):
        hl = math.hypot(u[0], u[1])
        side = (-u[1] / hl, u[0] / hl, 0.0)

        def at(t):
            return tuple(c[j] + u[j] * (rb + .06 + SPOUT_SPEED * t) - (.5 * G * t * t if j == 2 else 0.0) for j in range(3))
        t_hit = 0.0
        while t_hit < 1.0 and not solid(at(t_hit + .004)):
            t_hit += .004
        t_hit += .02
        for strip in (0, 1):
            rows = []
            for k in range(8):
                t = t_hit * k / 7
                p = at(t)
                vel = (u[0] * SPOUT_SPEED, u[1] * SPOUT_SPEED, u[2] * SPOUT_SPEED - G * t)
                up = (side[1] * vel[2] - side[2] * vel[1], side[2] * vel[0] - side[0] * vel[2], side[0] * vel[1] - side[1] * vel[0])
                ln = math.sqrt(sum(q * q for q in up)) or 1.0
                up = tuple(q / ln for q in up)
                ax, nrm = (side, up) if strip == 0 else (up, side)
                rows.append([s.add(tuple(p[j] + sd * .05 * ax[j] for j in range(3)), nrm, (.5 + .5 * sd, t), (200 + i + .5 * strip, .95))
                             for sd in (-1, 1)])
            s.grid(rows)


def finial(x, y, z0, d):
    """The bronze ball the water came out of, gilded, on a short stem: rows of small spouts round it."""
    m = mesh("MetaSudansFinial", "Gilded", joints=False, smooth=50.0)
    zs = z0 + d["height"]
    rb = d.get("finial", 1.0) / 2
    zc = zs + .10 + rb
    m.lathe([(0, zs - .05), (.24, zs - .05), (.24, zs + .02), (.17, zs + .05), (.15, zs + .13), (0, zs + .13)], 24, x, y)
    m.lathe([(0, zc - rb)] + [(rb * math.cos(math.radians(e)), zc + rb * math.sin(math.radians(e))) for e in range(-80, 81, 10)] + [(0, zc + rb)], 40, x, y)
    m.lathe([(0, zc + rb - .03), (.07, zc + rb - .03), (.09, zc + rb + .04), (.05, zc + rb + .10), (.035, zc + rb + .20), (0, zc + rb + .22)], 12, x, y)
    # the spouts: short round pipes with a flared lip, their bores open (the ball was "pierced with holes")
    for u in spouts(d)[2]:
        hl = math.hypot(u[0], u[1])
        sd = (-u[1] / hl, u[0] / hl, 0.0)
        td = (u[1] * sd[2] - u[2] * sd[1], u[2] * sd[0] - u[0] * sd[2], u[0] * sd[1] - u[1] * sd[0])
        m.sweep([[(x + u[0] * q + rad * (math.cos(TAU * j / 14) * sd[0] + math.sin(TAU * j / 14) * td[0]),
                   y + u[1] * q + rad * (math.cos(TAU * j / 14) * sd[1] + math.sin(TAU * j / 14) * td[1]),
                   zc + u[2] * q + rad * (math.cos(TAU * j / 14) * sd[2] + math.sin(TAU * j / 14) * td[2])) for j in range(14)]
                 for q, rad in ((rb - .04, .062), (rb + .006, .062), (rb + .018, .040), (rb + .045, .036), (rb + .062, .047), (rb + .068, .044),
                                (rb + .066, .027), (rb - .02, .023))])


def overflows(f, z0, d):
    """Two bronze overflow grilles in the parapet's inner face, at the water's level."""
    m = mesh("MetaSudansBronze", "MetaBronze", joints=False, bevel=.004)
    ri = d["basin_past"] / 2
    for a in (TAU * .29, TAU * .79):
        g = type(f)(f.x + ri * math.cos(a), f.y + ri * math.sin(a), z0 + WATER, math.degrees(a) + 180.0)      # u: into the pool
        m.box(g, -.02, .045, -.30, .30, -.07, -.045)
        m.box(g, -.02, .045, -.30, .30, .065, .09)
        for v0, v1 in ((-.30, -.27), (.27, .30)):
            m.box(g, -.02, .045, v0, v1, -.045, .065)
        for k in range(5):
            m.box(g, -.02, .035, -.20 + .10 * k - .012, -.20 + .10 * k + .012, -.045, .065)
        m.box(g, -.02, .008, -.27, .27, -.045, .065)              # the plate behind the bars


def build(f, d, ground):
    """f: the landmark's frame (landmarks.Local), its z the ground at the axis; ground(x, y): the top of the
    valley's paving at a point, metres from the axis."""
    d = {"basin_past": 16.0, "depth": 1.4, "core": 7.0, "drum": 8.8, "drum_height": 4.7, **d}
    ring = d["basin_past"] / 2 + d.get("paved_ring", 2.6)
    z0 = max(ground(ring * math.cos(TAU * k / 64), ring * math.sin(TAU * k / 64)) for k in range(64))       # the paving's highest point at the ring's edge
    parts = {}
    for name, material, make in (("MetaSudansCone", "MetaMarble", cone), ("MetaSudansDrum", "MetaMarble", drum), ("MetaSudansBasin", "MetaMarble", basin),
                                 ("MetaSudansWater", "MetaWater", water), ("MetaSudansFall", "MetaFall", threads)):
        s = Surf(f.x, f.y, z0)
        make(s, d)
        parts[name] = s.register(name, material)
        if name == "MetaSudansCone":
            cone_end = s.cone_end
    s = Surf(f.x, f.y, z0)
    s.top = z0
    paving(s, d, ground)
    parts["MetaSudansPaving"] = s.register("MetaSudansPaving", "Paving")
    finial(f.x, f.y, z0, d)
    overflows(f, z0, d)
    # what the pool's and the falls' materials have to know of this geometry (ue/scripts/fountain.py reads it)
    r_d, z_d = drip(d)
    t_fall = math.sqrt(2 * (z_d - WATER) / G)
    facts = {"threads": THREADS, "impact": round(r_d + .01 + SPEED_OUT * t_fall, 3), "fall_time": round(t_fall, 3),
             "fall_height": round(z_d - WATER, 3), "depth": d["depth"],
             "cone_end": round(cone_end, 2), "note": "written by blender/meta_sudans.py: the falls' number, where they land (metres from the "
             "axis) and after how long, the pool's depth, the metres of wet surface from the finial's seat to the cone's foot"}
    os.makedirs(os.path.dirname(FACTS), exist_ok=True)
    with open(FACTS, "w") as fh:
        json.dump(facts, fh, indent=1)
    print("Meta Sudans: foot at z %.3f, triangles %s" % (z0, parts))

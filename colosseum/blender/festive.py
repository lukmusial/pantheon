"""Dressing for a day of games, in the past state only (c. AD 130): festoons, hangings, banners, petals.

What each piece rests on, and how much of it is guessed, is in reference/festive.md. In short: festoons of leaves
and flowers tied with ribbons, and richly coloured cloths, are how Rome dressed its buildings on festival days
(Cassius Dio 75.1.4, Plutarch Aemilius 32.3, Tertullian Apology 35); that the Flavian Amphitheatre was dressed
so is our inference. The banners and the streamers on the masts are invented for the film.

Everything is one shared mesh placed many times (kit.place): a festoon is hung between two points by turning,
moving and scaling one mesh, so the mesh's local frame is X along the span, -Y the front, Z up, the two points
at (+-L/2, 0, 0). The cloths and ribbons are closed solids like the kit's, so kit.finish() treats them as it does
the stone. The garlands' leaves are not: they are alpha-cut cards of laurel, oak and ivy sprigs with fruit and
roses (see Festoons below), meshes of their own that trees.dress() swaps in after the kit's finish().
"""

import math
import random

import numpy as np

import grid as G
import kit as K
import trees as T
from kit import TAU, mesh, place
from parts import AXIAL, inner, outer, out_yaw

FLOWER, RIBBON = "Roses", "WoolRed"
IMPERIAL = (20, 60)                 # the boxes on the short axis; the emperor sits in 60's (build_colosseum.EMPEROR_BAY)
NEAR_BOX = 3                        # podium bays either side of a box that are hung with cloth
PODIUM_SPANS = (2.25, 2.75)         # festoon lengths along the podium, whose bays are 2.05-2.96 m there


# --------------------------------------------------------------------------
# Pieces
# --------------------------------------------------------------------------

def _frames(pts):
    """Tangent, side and normal at each point; the side stays as near +Y as the tangent lets it."""
    pts = np.asarray(pts, float)
    out = []
    for i in range(len(pts)):
        d = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
        t = d / np.linalg.norm(d)
        s = np.array((0.0, 1.0, 0.0)) - t[1] * t
        if np.linalg.norm(s) < 1e-6:
            s = np.array((1.0, 0.0, 0.0)) - t[0] * t
        s /= np.linalg.norm(s)
        out.append((t, s, np.cross(t, s)))
    return out


def rope(m, pts, radii, rng, sides=7, lump=.16):
    """A lumpy closed tube: the body of a garland, bound leaves seen as a mass."""
    rings = []
    for p, (t, s, n), r in zip(np.asarray(pts, float), _frames(pts), radii):
        ring = []
        for k in range(sides):
            a = TAU * k / sides
            q = r * (1 + lump * (rng.random() - .5) * 2)
            ring.append(tuple(p + q * (math.cos(a) * s + math.sin(a) * n)))
        rings.append(ring)
    m.sweep(rings)


def rosette(m, centre, out, r, k=6):
    """A flower: a low double cone, k petals round."""
    centre, out = np.asarray(centre, float), np.asarray(out, float)
    out /= np.linalg.norm(out)
    a = np.cross(out, (0.0, 0.0, 1.0)) if abs(out[2]) < .9 else np.cross(out, (1.0, 0.0, 0.0))
    a /= np.linalg.norm(a)
    b = np.cross(out, a)
    v = [tuple(centre + .55 * r * out), tuple(centre - .25 * r * out)]
    for i in range(k):
        q = r * (1.0 if i % 2 == 0 else .8)
        v.append(tuple(centre + q * (math.cos(TAU * i / k) * a + math.sin(TAU * i / k) * b)))
    faces = [(0, 2 + i, 2 + (i + 1) % k) for i in range(k)] + [(1, 2 + (i + 1) % k, 2 + i) for i in range(k)]
    m.solid(v, faces)


def strip(m, pts, width, thick, sides=None):
    """A flat band along pts (ribbon, streamer); width across `sides` (default: the frames' side), may taper."""
    rings = []
    widths = width if isinstance(width, (list, tuple)) else [width] * len(pts)
    for i, (p, (t, s, n)) in enumerate(zip(np.asarray(pts, float), _frames(pts))):
        s = np.asarray(sides[i], float) if sides is not None else s
        s = s - s.dot(t) * t
        s /= np.linalg.norm(s)
        n = np.cross(t, s)
        w = widths[i] / 2
        rings.append([tuple(p + a * w * s + b * thick / 2 * n) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))])
    m.sweep(rings)


def cloth(m, x0, x1, profile, depth, folds, seed, thick=.02, ease=2):
    """A hanging cloth across X from x0 to x1: profile is its (y, z) section from the top down, folds the number
    of vertical folds, depth how far they swing (growing from nothing at the first row to full by row `ease`)."""
    n = max(8, int(folds * 4))
    rng = random.Random(seed)
    phase = [rng.random() * .6 for _ in range(n + 1)]
    rings = []
    for j, (y, z) in enumerate(profile):
        grow = min(1.0, j / ease) if ease else 1.0
        front, back = [], []
        for i in range(n + 1):
            s = i / n
            x = x0 + (x1 - x0) * s
            dy = -depth * grow * (.5 + .5 * math.cos(TAU * folds * s + phase[i] * grow)) * (.6 + .4 * math.sin(math.pi * s))
            front.append((x, y + dy - thick / 2, z))
            back.append((x, y + dy + thick / 2, z))
        rings.append(front + back[::-1])
    m.sweep(rings)


def fringe(m, x0, x1, y, z, h, folds, depth, seed):
    """The border woven along a cloth's lower edge, following the same folds."""
    cloth(m, x0, x1, [(y, z), (y, z - h / 2), (y, z - h)], depth, folds, seed, thick=.03, ease=0)


def lettered(x0, x1, profile, depth, folds, seed, thick=.02, ease=2, sub=4):
    """The same cloth as cloth(), with the same folds (so its fringe still follows them), as a mesh of its own
    with UVs for a lettered design (tools/banner_texture.py): UV0 runs 0..1 across X and from the top of the
    profile (v 1) along it to its foot (v 0); UV1 is metres across and along, for the wool's weave. Both faces
    carry the design the right way round, as on a banner lettered on both sides: the back's U is turned over.
    The two faces stand thick/2 either side of the profile, along its normal (towards -Y where it hangs). `sub`
    columns between each of cloth()'s, so the folds read smooth under the letters. Data for trees.own()."""
    n = max(8, int(folds * 4))
    rng = random.Random(seed)
    phase = [rng.random() * .6 for _ in range(n + 1)]
    cols = n * sub
    prof = np.asarray(profile, float)
    seg = np.r_[0.0, np.cumsum(np.hypot(*np.diff(prof, axis=0).T))]
    total = seg[-1]
    rows = []
    for j, (y, z) in enumerate(prof):
        a, b = prof[max(j - 1, 0)], prof[min(j + 1, len(prof) - 1)]
        t = (b - a) / np.linalg.norm(b - a)
        nrm = np.array((t[1], -t[0]))                          # the profile's normal: -Y where it hangs down
        grow = min(1.0, j / ease) if ease else 1.0
        row = []
        for i in range(cols + 1):
            s = i / cols
            k = s * n
            ph = np.interp(k, np.arange(n + 1), phase)
            dy = -depth * grow * (.5 + .5 * math.cos(TAU * folds * s + ph * grow)) * (.6 + .4 * math.sin(math.pi * s))
            row.append((x0 + (x1 - x0) * s, y + dy, z, nrm))
        rows.append(row)
    verts, tris, uv0, uv1, nrms = [], [], [], [], []

    def grid(side):
        """One face: its vertices, then normals from the grid's own slopes, turned to the face's side."""
        base = len(verts)
        R, C = len(rows), cols + 1
        P = np.array([[(x, y + side * thick / 2 * nr[0], z + side * thick / 2 * nr[1]) for x, y, z, nr in row] for row in rows])
        du = np.gradient(P, axis=1)
        dv = np.gradient(P, axis=0)
        N = np.cross(du, dv)
        for j in range(R):
            want = np.array((0.0, rows[j][0][3][0], rows[j][0][3][1])) * side
            for i in range(C):
                nn = N[j, i] / max(np.linalg.norm(N[j, i]), 1e-9)
                if nn.dot(want) < 0:
                    nn = -nn
                verts.append(tuple(P[j, i]))
                nrms.append(tuple(nn))
                u = i / cols
                uv0.append((u if side > 0 else 1.0 - u, 1.0 - seg[j] / total))
                uv1.append(((x1 - x0) * u, seg[j]))
        for j in range(R - 1):
            for i in range(C - 1):
                q = [base + j * C + i, base + j * C + i + 1, base + (j + 1) * C + i + 1, base + (j + 1) * C + i]
                want = np.array(nrms[q[0]])
                for tri in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                    a, b, c = (np.array(verts[k]) for k in tri)
                    tris.append(tri if np.cross(b - a, c - a).dot(want) >= 0 else (tri[0], tri[2], tri[1]))
        return base
    front, back = grid(1), grid(-1)
    R, C = len(rows), cols + 1

    def rim(pairs, out):
        """Close the cloth along an edge: a strip of its own vertices (front, back), normals `out`."""
        for (fa, ba), (fb, bb), o in zip(pairs, pairs[1:], out):
            k = len(verts)
            for idx in (fa, fb, bb, ba):
                verts.append(verts[idx])
                nrms.append(tuple(o))
                uv0.append(uv0[idx])
                uv1.append(uv1[idx])
            for tri in ((k, k + 1, k + 2), (k, k + 2, k + 3)):
                a, b, c = (np.array(verts[q]) for q in tri)
                tris.append(tri if np.cross(b - a, c - a).dot(o) >= 0 else (tri[0], tri[2], tri[1]))
    tangents = [np.r_[0.0, (prof[min(j + 1, R - 1)] - prof[max(j - 1, 0)]) / np.linalg.norm(prof[min(j + 1, R - 1)] - prof[max(j - 1, 0)])] for j in range(R)]
    rim([(front + j * C, back + j * C) for j in range(R)], [(-1.0, 0.0, 0.0)] * R)
    rim([(front + j * C + C - 1, back + j * C + C - 1) for j in range(R)], [(1.0, 0.0, 0.0)] * R)
    rim([(front + i, back + i) for i in range(C)], [tuple(-tangents[0])] * C)
    rim([(front + (R - 1) * C + i, back + (R - 1) * C + i) for i in range(C)], [tuple(tangents[-1])] * C)
    return verts, tris, uv0, uv1, nrms


# --------------------------------------------------------------------------
# Festoons
# --------------------------------------------------------------------------
# A festoon is two meshes. name: its leaves, fruit and flowers in the garland material (alpha-cut cards on the
# atlas of tools/garland_atlas.py, round fruit and roses on its skin cells, a core of bound leaves inside), given
# its own UVs and normals by trees.dress() after the kit's finish(); name_Ribbons: the wool ties and tails, an
# ordinary kit mesh. Second UV set (trees.py's convention): U how deep a face sits in the bundle, V a random
# number per card, for the material's shade and tint.

GARLAND = "FestiveGarland"
ATLAS = ["laurel_a", "laurel_b", "laurel_c", "laurel_d", "laurel_e", "laurel_f", "oak_a", "oak_b",
         "ivy_a", "ivy_b", "grapes", "rose", "apple", "pomegranate", "mass", "blossom"]     # as tools/garland_atlas.py
# what the leaves of a bundle are cut from, and how often: bay laurel above all, some oak and ivy, a few in flower
SPRIGS = [("laurel_a", 14), ("laurel_b", 14), ("laurel_c", 10), ("laurel_e", 14), ("laurel_f", 14), ("laurel_d", 6),
          ("oak_a", 4), ("oak_b", 3), ("ivy_a", 4), ("ivy_b", 3), ("blossom", 3)]


def cell_uv(name, u0=0.0, u1=1.0, v0=0.0, v1=1.0):
    """The part (u0..u1, v0..v1 of the cell, v up from its foot) of an atlas cell, in Blender's UVs."""
    r, c = divmod(ATLAS.index(name), 4)
    e = .003
    a0, a1, b0, b1 = c / 4 + e, (c + 1) / 4 - e, 1 - (r + 1) / 4 + e, 1 - r / 4 - e
    return a0 + (a1 - a0) * u0, b0 + (b1 - b0) * v0, a0 + (a1 - a0) * u1, b0 + (b1 - b0) * v1


def _unit(v):
    v = np.asarray(v, float)
    return v / max(np.linalg.norm(v), 1e-9)


def _turn(v, axis, ang):
    """v turned by ang about the unit axis (Rodrigues)."""
    v, axis = np.asarray(v, float), np.asarray(axis, float)
    return v * math.cos(ang) + np.cross(axis, v) * math.sin(ang) + axis * axis.dot(v) * (1 - math.cos(ang))


class Garland:
    """Triangles, both UV sets and normals of one garland mesh, for trees.own()."""

    def __init__(self, rng):
        self.rng = rng
        self.v, self.tris, self.uv0, self.uv1, self.nrm = [], [], [], [], []

    def add(self, verts, uvs, normals, tris, depth, rnd):
        k = len(self.v)
        self.v += [tuple(float(c) for c in p) for p in verts]
        self.uv0 += [tuple(float(c) for c in uv) for uv in uvs]
        self.nrm += [tuple(float(c) for c in _unit(n)) for n in normals]
        self.uv1 += [(float(depth), float(rnd))] * len(verts)
        self.tris += [tuple(k + i for i in t) for t in tris]

    def card(self, base, along, face, w, h, cell, out, depth=.1, crop=(.12, .88)):
        """A sprig card from base along `along`, its front towards `face`; normals bent towards `out` (the
        bundle's outward direction there), so that the bundle shades as one mass."""
        along = _unit(along)
        n = _unit(face - along * along.dot(face))
        side = np.cross(along, n)
        u0, v0, u1, v1 = cell_uv(cell, *crop)
        if self.rng.random() < .5:
            u0, u1 = u1, u0
        base = np.asarray(base, float)
        corners = (base - side * w / 2, base + side * w / 2, base + side * w / 2 + along * h, base - side * w / 2 + along * h)
        bent = _unit(n * .4 + _unit(out) * .6)
        tipn = _unit(n * .25 + _unit(out) * .6 + along * .15)
        self.add(corners, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], [bent, bent, tipn, tipn], [(0, 1, 2), (0, 2, 3)], depth,
                 self.rng.random())

    def ball(self, centre, axis, r, cell, squash=1.0, lon=7, lat=4, crown=0.0):
        """A fruit: a low sphere about `axis` (stalk end up), its skin the whole cell; crown: a pomegranate's calyx."""
        axis = _unit(axis)
        a = _unit(np.cross(axis, (0.31, 0.17, 0.93)))
        b = np.cross(axis, a)
        u0, v0, u1, v1 = cell_uv(cell)
        verts, uvs, nrms, tris = [], [], [], []
        for i in range(lat + 1):
            th = math.pi * i / lat
            for j in range(lon + 1):
                ph = TAU * j / lon
                d = math.sin(th) * (math.cos(ph) * a + math.sin(ph) * b) + math.cos(th) * axis
                verts.append(np.asarray(centre) + r * (d - axis * d.dot(axis) * (1 - squash)))
                uvs.append((u0 + (u1 - u0) * j / lon, v1 - (v1 - v0) * i / lat))
                nrms.append(d)
        for i in range(lat):
            for j in range(lon):
                p, q = i * (lon + 1) + j, (i + 1) * (lon + 1) + j
                if i > 0:
                    tris.append((p, q + 1, p + 1))
                if i < lat - 1:
                    tris.append((p, q, q + 1))
        if crown:
            tip = np.asarray(centre) - axis * r * (squash + crown)
            k = len(verts)
            verts.append(tip)
            uvs.append((u0 + (u1 - u0) * .5, v0 + (v1 - v0) * .05))
            nrms.append(-axis)
            ring = []
            for j in range(5):
                ph = TAU * j / 5
                d = math.cos(ph) * a + math.sin(ph) * b
                verts.append(np.asarray(centre) - axis * r * squash * .85 + d * r * .32)
                uvs.append((u0 + (u1 - u0) * j / 5, v0 + (v1 - v0) * .15))
                nrms.append(_unit(d - axis))
                ring.append(k + 1 + j)
            tris += [(k, ring[(j + 1) % 5], ring[j]) for j in range(5)]
        self.add(verts, uvs, nrms, tris, 0.0, self.rng.random())

    def rose(self, centre, out, r):
        """A full-blown rose: a low dome of the rose cell facing out."""
        out = _unit(out)
        a = _unit(np.cross(out, (0.13, 0.27, 0.95)))
        b = np.cross(out, a)
        ang = self.rng.random() * TAU
        u0, v0, u1, v1 = cell_uv("rose")
        cu, cv, hu, hv = (u0 + u1) / 2, (v0 + v1) / 2, (u1 - u0) / 2, (v1 - v0) / 2
        verts, uvs, nrms = [np.asarray(centre) + out * r * .45], [(cu, cv)], [out]
        k = 10
        for ring, (f, lift) in enumerate(((.5, .32), (1.0, -.05))):
            for j in range(k):
                ph = ang + TAU * (j + .5 * ring) / k
                d = math.cos(ph) * a + math.sin(ph) * b
                verts.append(np.asarray(centre) + d * r * f + out * r * lift)
                uvs.append((cu + hu * f * math.cos(ph - ang), cv + hv * f * math.sin(ph - ang)))
                nrms.append(_unit(out + d * (.5 + .6 * f)))
        tris = [(0, 1 + j, 1 + (j + 1) % k) for j in range(k)]
        for j in range(k):
            p, q, pn = 1 + j, 1 + (j + 1) % k, 1 + k + j
            tris += [(p, pn, q), (q, pn, 1 + k + (j + 1) % k)]
        self.add(verts, uvs, nrms, tris, 0.0, self.rng.random())

    def core(self, pts, radii, frames, sides=7, lump=.2):
        """The garland's body inside the cards: bound leaves seen as a mass, each quad its own patch of the cell."""
        u0, v0, u1, v1 = cell_uv("mass")
        rings = []
        for p, (t, s, n), r in zip(np.asarray(pts, float), frames, radii):
            ring = []
            for j in range(sides):
                a = TAU * j / sides
                d = math.cos(a) * s + math.sin(a) * n
                ring.append((p + d * r * (1 + lump * (self.rng.random() - .5) * 2), d))
            rings.append(ring)
        for i in range(len(rings) - 1):
            for j in range(sides):
                q = [rings[i][j], rings[i][(j + 1) % sides], rings[i + 1][(j + 1) % sides], rings[i + 1][j]]
                du = self.rng.random() * .6
                dv = self.rng.random() * .6
                uv = [(u0 + (u1 - u0) * (du + x * .4), v0 + (v1 - v0) * (dv + y * .4)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
                self.add([c[0] for c in q], uv, [c[1] for c in q], [(0, 1, 2), (0, 2, 3)], 1.0, self.rng.random())

    def data(self):
        return self.v, self.tris, self.uv0, self.uv1, self.nrm


def _sprig(rng):
    total = sum(w for _, w in SPRIGS)
    x = rng.random() * total
    for name, w in SPRIGS:
        x -= w
        if x <= 0:
            return name
    return SPRIGS[0][0]


def catenary(half, sag):
    """The height of a chain hung between (+-half, 0) that sags `sag` in the middle, as a function of x."""
    lo, hi = 1e-3, 1e5
    for _ in range(100):
        a = math.sqrt(lo * hi)
        if a * (math.cosh(half / a) - 1) > sag:
            lo = a
        else:
            hi = a
    return lambda x: a * (math.cosh(x / a) - math.cosh(half / a))


def bundle(g, pts, radii, frames, card, toward, rng, density=1.0, twist=1.6, back=.55):
    """Leaves bound round a spine: rings of sprig cards whose bases sit inside the bundle and whose tips lean out
    and point the way the garland was bound (toward(s): a unit vector), turning a little from ring to ring (twist,
    radians a metre) so the binding spirals. Not on the side that lies against the wall (+Y, past `back`)."""
    pts = np.asarray(pts, float)
    seg = [math.dist(a, b) for a, b in zip(pts, pts[1:])]
    total = sum(seg)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    step = card * .30 / density
    d, ring = step * .5, 0
    while d < total - step * .3:
        i = min(int(np.searchsorted(cum, d, side="right") - 1), len(pts) - 2)
        f = (d - cum[i]) / max(seg[i], 1e-9)
        p = pts[i] * (1 - f) + pts[i + 1] * f
        r = radii[i] * (1 - f) + radii[i + 1] * f
        t, s, n = frames[i]
        s_ = d / total
        h = card * (.62 + .38 * min(1.0, r / max(radii))) * rng.uniform(.85, 1.12)
        k = max(3, int(round(TAU * r * 1.05 / (h * .76 * .5))))
        phase = twist * d + ring * 2.39996
        for j in range(k):
            a = phase + TAU * j / k + rng.uniform(-.3, .3)
            out = math.cos(a) * s + math.sin(a) * n
            if out[1] > back:
                continue
            way = toward(s_, t)
            tilt = rng.uniform(.18, .48)
            along = _turn(way * math.cos(tilt) + out * math.sin(tilt), out, rng.uniform(-.35, .35))
            face = _turn(out, along, rng.uniform(-.35, .35))
            base = p + out * r * .30 - way * h * .12
            g.card(base, along, face, h * .76, h, _sprig(rng), out, depth=rng.uniform(.05, .3))
        d += step * rng.uniform(.8, 1.2)
        ring += 1


def decorate(g, pts, radii, frames, spots, scale, rng, wall=.2):
    """Fruit and flowers on the front and underside, at the fractions `spots` of the spine: pomegranates,
    apples and grapes between roses, the largest group in the middle, as on the carved festoons."""
    n = len(pts) - 1
    for j, s in enumerate(spots):
        i = min(n - 1, int(s * n))
        p, (t, side, nrm), r = np.asarray(pts[i], float), frames[i], radii[i]
        middle = abs(s - .5) < .08
        kinds = ["pomegranate", "rose", "rose", "grapes", "apple"] if middle else \
            [("apple", "apple", "rose"), ("rose", "pomegranate", "rose"), ("rose", "rose", "grapes"), ("apple", "rose", "rose")][j % 4]
        for q, kind in enumerate(kinds):
            a = math.pi * rng.uniform(.95, 1.45) + (q - len(kinds) / 2) * .35
            out = math.cos(a) * side + math.sin(a) * nrm
            if out[1] > wall:
                out = _unit(out - (out[1] - wall) * np.array((0.0, 1.0, 0.0)))
            q_off = t * (q - (len(kinds) - 1) / 2) * .075 * scale
            if kind == "rose":
                g.rose(p + q_off + out * r * .78, out, .052 * scale * rng.uniform(.85, 1.1))
            elif kind == "apple":
                rr = .042 * scale * rng.uniform(.9, 1.1)
                g.ball(p + q_off + out * (r * .72 + rr * .5), _unit(out + rng.uniform(-.5, .5) * t), rr, "apple", squash=.88)
            elif kind == "pomegranate":
                rr = .055 * scale * rng.uniform(.9, 1.1)
                g.ball(p + q_off + out * (r * .70 + rr * .5), _unit(-out + .4 * nrm), rr, "pomegranate", squash=.92, crown=.25)
            elif kind == "grapes":                 # a bunch hanging below, turned to the front
                down = _unit(np.array((0.0, -.25, -1.0)))
                g.card(p + q_off + nrm * -r * .5, down, np.array((0.0, -1.0, 0.0)), .15 * scale, .24 * scale, "grapes",
                       np.array((0.0, -.7, -.7)), depth=0.0, crop=(.18, .82))


def festoon(name, length, sag, r_mid, seed, flowers=11, ribbon=.9, ribbon_material=RIBBON, card=.30, density=1.0):
    """A festoon hung between (+-length/2, 0, 0): a catenary, fat in the middle and thin at the ends as on the Ara
    Pacis, a little uneven in girth, its leaves bound from both ends towards the middle; fruit and roses along the
    front; wool ties at the ends and two along it, knots and two tails falling from each end."""
    if name in K.OBJECTS:
        return
    rng = random.Random(seed)
    half, n = length / 2, max(24, int(length * 9))
    z = catenary(half, sag)
    ph1, ph2 = rng.random(), rng.random()
    pts, radii = [], []
    for i in range(n + 1):
        s = i / n
        x = -half + length * s
        k = 1 - (2 * s - 1) ** 2
        pts.append((x, -.06 * k - r_mid * .3, z(x)))
        girth = 1 + .10 * math.sin(TAU * (2.7 * s + ph1)) + .06 * math.sin(TAU * (6.1 * s + ph2))
        radii.append(r_mid * (.36 + .64 * math.sin(math.pi * s) ** .7) * girth)
    frames = _frames(pts)
    g = Garland(rng)
    g.core(pts, [r * .62 for r in radii], frames)
    bundle(g, pts, radii, frames, card, lambda s, t: t if s < .5 else -t, rng, density=density)
    decorate(g, pts, radii, frames, [(j + .5) / flowers for j in range(flowers)], r_mid / .21 * .75 + .25, rng)
    T.own(name, GARLAND, g.data())
    rb = mesh(name + "_Ribbons", ribbon_material, joints=False, shared=True, smooth=60.0)
    for s in (.0, .22, .78, 1.0):
        i = min(n, int(round(s * n)))
        t = frames[i][0]
        p, r = np.array(pts[i]), radii[i] * (.85 if 0 < s < 1 else 1.0)
        a, b = p - t * .025, p + t * .025
        rope(rb, [a, b], [r, r], rng, sides=8, lump=0.0)
    for side in (-1, 1):
        knot = np.array((side * half, -.02, .02))
        rosette(rb, knot, (0.0, -1.0, .2), r_mid * .45, k=5)
        for j, (drop, swing) in enumerate(((ribbon, .10), (ribbon * .75, -.06))):
            tail = [knot + (side * swing * math.sin(1.4 * q) * 1.0 + side * .02 * j,
                            -.03 - .02 * math.sin(4.0 * q + j), -drop * q) for q in np.linspace(0, 1, 10)]
            strip(rb, tail, [.06 - .02 * q for q in np.linspace(0, 1, 10)], .008, sides=[(1.0, 0.0, 0.0)] * 10)


def pendant(name, length, r, seed, card=.28):
    """A garland hung straight down, bound from the top, ending in a tie and tails: on the columns of the axial
    entrances."""
    if name in K.OBJECTS:
        return
    rng = random.Random(seed)
    n = int(length * 6)
    pts = [(0.0, -.02 * math.sin(math.pi * i / n) - r * .3, -length * i / n) for i in range(n + 1)]
    radii = [r * (.55 + .45 * min(1.0, 3 * i / n) * (1 - .3 * i / n)) * (1 + .08 * math.sin(i * .9)) for i in range(n + 1)]
    frames = _frames(pts)
    g = Garland(rng)
    g.core(pts, [q * .62 for q in radii], frames)
    bundle(g, pts, radii, frames, card, lambda s, t: t, rng, twist=2.2)
    decorate(g, pts, radii, frames, [(j + .5) / int(length * 2.2) for j in range(int(length * 2.2))], .9, rng)
    T.own(name, GARLAND, g.data())
    rb = mesh(name + "_Ribbons", RIBBON, joints=False, shared=True, smooth=60.0)
    for z in (0.0, -length):
        rope(rb, [(0, -r * .3, z + .03), (0, -r * .3, z - .03)], [r * .8, r * .8], rng, sides=8, lump=0.0)
    for j, swing in enumerate((.08, -.06)):
        tail = [(swing * math.sin(1.5 * q), -.04 - r * .3 - .02 * math.sin(4 * q + j), -length - .7 * q) for q in np.linspace(0, 1, 10)]
        strip(rb, tail, .055, .008, sides=[(1.0, 0.0, 0.0)] * 10)


def hang(name, a, b, length, front=None, parts=("", "_Ribbons")):
    """Place a festoon of nominal `length` between world points a and b; front: a point its front should face."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    if front is not None:                    # front (-Y) is the chord turned a quarter clockwise
        f = np.array((d[1], -d[0]))
        if f.dot(np.asarray(front[:2], float) - (a[:2] + b[:2]) / 2) < 0:
            a, b, d = b, a, -d
    mid = (a + b) / 2
    yaw = math.degrees(math.atan2(d[1], d[0]))
    scale = round(float(np.linalg.norm(d[:2])) / length, 4)
    for p in parts:
        place(name + p, tuple(mid), yaw, scale)


# --------------------------------------------------------------------------
# Cloths and banners
# --------------------------------------------------------------------------

def arch_hanging(name, material):
    """A cloth laid over the parapet of an axial arch on the second storey and falling down its front; local
    frame of an outer bay (X along it, +Y inwards), z from the arch's floor."""
    if name in K.OBJECTS:
        return
    prof = [(.40, .03), (-.20, .03), (-.30, -.08), (-.32, -.35)] + [(-.32, -.35 - .25 * k) for k in range(1, 7)]
    # lettered S P Q R between two wreaths on the part that hangs in front (tools/banner_texture.py HANGING_*)
    T.own(name, material, lettered(-1.95, 1.95, prof, .06, 9, 7))
    fr = mesh(name + "_Fringe", "Saffron", joints=False, shared=True, smooth=80.0)
    fringe(fr, -1.95, 1.95, -.32, -1.85, .16, 9, .06, 7)


def drape(name, material, width):
    """A cloth over the podium's parapet, its cornice and down the wall; local frame on the arena's edge
    (X along it, +Y away from the arena, front -Y), heights absolute."""
    if name in K.OBJECTS:
        return
    z = G.PODIUM_Z
    m = mesh(name, material, joints=False, shared=True, smooth=80.0)
    prof = [(.21, z + .355), (.10, z + .35), (.05, z + .28), (-.38, z + .03), (-.43, z - .08), (-.44, z - .25)] + [(-.44, z - .25 - .2 * k) for k in range(1, 6)]
    cloth(m, -width / 2, width / 2, prof, .035, width * 2.2, 11)
    fr = mesh(name + "_Fringe", "Saffron", joints=False, shared=True, smooth=80.0)
    fringe(fr, -width / 2, width / 2, -.44, z - 1.25, .12, width * 2.2, .035, 11)


# The vexillum's cloth hangs from the front of its crossbar, on the side the visitor comes from (the bay frame's
# -Y, out from the building), well clear of the pole: from the front it hides the pole between the crossbar and
# the fringe. Cloth 1.44 m across; its profile starts behind the bar's top and comes over it (BAR_Y, BAR_Z).
BAR_Y, BAR_Z = (-.13, -.05), (5.40, 5.48)
VEXILLUM_CLOTH = [(-.085, 5.495), (-.135, 5.49), (-.158, 5.462), (-.165, 5.40), (-.165, 5.36)] + [(-.165, 5.36 - .218 * k) for k in range(1, 9)]


def vexillum(colour, material):
    """A square banner on a crossbar, on a pole with a gilded point and a stone foot (invented for the film), the
    cloth lettered S P Q R in gold in a border, with a laurel wreath (tools/banner_texture.py; reference/festive.md)."""
    if "FestiveVexillumPole" not in K.OBJECTS:
        p = mesh("FestiveVexillumPole", "Wood", joints=False, shared=True)
        p.lathe([(0, .35), (.065, .35), (.055, 5.9), (0, 5.9)], 10)
        p.box(K.local, -.80, .80, BAR_Y[0], BAR_Y[1], BAR_Z[0], BAR_Z[1])      # the crossbar, lashed to the pole's front
        p.box(K.local, -.05, .05, BAR_Y[1] - .03, BAR_Y[1] + .01, BAR_Z[0] - .06, BAR_Z[1] + .02)   # and its lashing
        g = mesh("FestiveVexillumTip", "Gilded", joints=False, shared=True)
        g.lathe([(0, 5.85), (.09, 5.88), (.10, 5.98), (.07, 6.05), (.045, 6.10), (.06, 6.30), (0, 6.55)], 12)
        for x in (-.80, .80):
            g.lathe([(0, 5.38), (.055, 5.40), (.055, 5.50), (0, 5.52)], 8, x=x, y=sum(BAR_Y) / 2)
        s = mesh("FestiveVexillumBase", "Travertine", bevel=.01, joints=False, shared=True)
        s.box(K.local, -.32, .32, -.32, .32, 0, .35)
        s.box(K.local, -.24, .24, -.24, .24, .35, .45)
        fr = mesh("FestiveVexillumFringe", "Saffron", joints=False, shared=True, smooth=80.0)
        y, z = VEXILLUM_CLOTH[-1]
        fringe(fr, -.72, .72, y, z, .14, 3, .05, 3)
    name = "FestiveVexillum" + colour
    if name not in T.OWN:
        T.own(name, material, lettered(-.72, .72, VEXILLUM_CLOTH, .05, 3, 3, ease=5))
    return name


def streamer(name, material):
    """A long tapering streamer tied below the top of a mast, falling and curling outwards (invented)."""
    if name in K.OBJECTS:
        return
    m = mesh(name, material, joints=False, shared=True, smooth=80.0)
    n, top, length = 18, 12.25, 3.8
    pts = []
    for i in range(n + 1):
        q = i / n
        pts.append((.06 * math.sin(2.6 * q), -.20 - .75 * q ** 1.6 - .06 * math.sin(5 * q), top - length * q + .35 * q ** 2))
    strip(m, pts, [.42 - .22 * (i / n) for i in range(n + 1)], .012, sides=[(1.0, 0.0, .15 * math.sin(4 * i / n)) for i in range(n + 1)])
    rope(m, [(0, 0, top + .06), (0, 0, top - .06)], [.19, .19], random.Random(5), sides=10, lump=0.0)


def petals(name, seed, count=28, size=(1.0, .7)):
    """Rose petals strewn on a patch of the podium's walk, centred on the origin (invented for the film)."""
    if name in K.OBJECTS:
        return
    rng = random.Random(seed)
    m = mesh(name, FLOWER, joints=False, shared=True, smooth=80.0)
    for _ in range(count):
        x, y = (rng.random() - .5) * size[0], (rng.random() - .5) * size[1]
        a, r = rng.random() * TAU, .025 + .015 * rng.random()
        pts = [(x + r * math.cos(a + k * 2.3), y + r * math.sin(a + k * 2.3) * .7) for k in range(3)]
        z = .003 + .004 * rng.random()
        m.prism([(u, v, z) for u, v in pts], [(u, v, z + .004) for u, v in pts])


# --------------------------------------------------------------------------
# Where they go
# --------------------------------------------------------------------------

OUTER_SPAN = 6.84                    # between the column fronts, all round (6.82-6.86)
STOREYS = ((7.92, -.92), (20.06, -.95))     # festoon ends: height, offset in front of the outer face
OUTER_FESTOONS = (("FestiveFestoon", 1), ("FestiveFestoonB", 3))
BOX_SPAN = 5.5                       # between the front columns of an imperial box


def outside():
    for name, seed in OUTER_FESTOONS:            # two, alternating, so neighbours differ
        festoon(name, OUTER_SPAN, 1.35, .21, seed, flowers=11, ribbon=1.1)
    pendant("FestivePendant", 4.6, .16, 2)
    for colour in ("Purple", "Red"):
        arch_hanging("FestiveArchHanging" + colour, "Hanging" + colour)
    for k, material in enumerate(("WoolRed", "Saffron")):
        streamer("FestiveStreamer%d" % k, material)
    for bay in range(G.BAYS):
        t0, t1 = G.span(bay)
        for k, (z, v) in enumerate(STOREYS):
            hang(OUTER_FESTOONS[(bay + k) % 2][0], G.at(t0, v, z), G.at(t1, v, z), OUTER_SPAN, front=G.at((t0 + t1) / 2, -10.0))
        f = outer(bay)
        place("FestiveStreamer%d" % (bay % 2), f(0, -.62, 43.35), out_yaw(bay))
        if bay not in AXIAL:
            continue
        # the entrances on the axes: garlands down the flanking columns, a cloth over the arch above, banners
        for t, yaw in ((t0, out_yaw((bay - 1) % G.BAYS, True)), (t1, out_yaw(bay, True))):
            x, y, _ = G.at(t, STOREYS[0][1] - .04)
            for n in ("", "_Ribbons"):
                place("FestivePendant" + n, (x, y, STOREYS[0][0] - .02), yaw)
        colour = "Purple" if bay in IMPERIAL else "Red"
        for n in ("FestiveArchHanging" + colour, "FestiveArchHanging%s_Fringe" % colour):
            place(n, f(0, 0, G.ARCH_BASE[1]), out_yaw(bay))
        flag = vexillum(colour, "Banner" + colour)
        for u in (-f.w / 2, f.w / 2):
            q = f(u, -3.0, -.5)
            for n in ("FestiveVexillumBase", "FestiveVexillumPole", "FestiveVexillumTip", flag, "FestiveVexillumFringe"):
                place(n, q, out_yaw(bay))


def inside():
    for k, span in enumerate(PODIUM_SPANS):
        festoon("FestivePodium%d" % k, span, .48, .11, 10 + k, flowers=5, ribbon=.6, ribbon_material="Linen", card=.22)
    festoon("FestivePodiumBox", BOX_SPAN, .50, .15, 14, flowers=9, ribbon=.8, card=.26)
    drape("FestiveDrapeRed", "WoolRed", 2.9)
    drape("FestiveDrapePurple", "Purple", 2.9)
    petals("FestivePetals", 21)
    z = G.PODIUM_Z
    for bay in range(G.BAYS):
        t0, t1 = G.span(bay)
        a, b = G.cavea(t0, -.58, z - .07), G.cavea(t1, -.58, z - .07)
        span = math.dist(a[:2], b[:2])
        k = 0 if span < sum(PODIUM_SPANS) / 2 else 1
        hang("FestivePodium%d" % k, a, b, PODIUM_SPANS[k], front=(0, 0))
        near = min(abs((bay - c + 40) % G.BAYS - 40) for c in IMPERIAL)
        if near <= NEAR_BOX:
            name = "FestiveDrapePurple" if near == 0 else "FestiveDrapeRed"
            hang(name, G.cavea(t0, 0.0, 0.0), G.cavea(t1, 0.0, 0.0), 2.9, front=(0, 0), parts=("", "_Fringe"))
        if bay in IMPERIAL:
            box(bay)
        elif bay not in AXIAL:
            for s in (.3, .7):
                t = t0 + (t1 - t0) * s
                nx, ny = G.normal(*G.ARENA, t)
                place("FestivePetals", G.cavea(t, 1.1, z), math.degrees(math.atan2(ny, nx)) + 90)


def box(bay):
    """A festoon under the entablature of an imperial box, between its front columns and well above the seat
    (the emperor's head is near z 6.1 in bay 60; this festoon hangs no lower than about 8.1). Its own mesh at
    full size: the podium's, scaled up twice, had leaves twice too big where the camera comes closest."""
    f = inner(bay)
    top = G.PODIUM_Z + 4.7
    a, b = f(-BOX_SPAN / 2, .48, top - .08), f(BOX_SPAN / 2, .48, top - .08)
    hang("FestivePodiumBox", a, b, BOX_SPAN, front=(0, 0))


def build():
    """The entry point: build_colosseum.build_past() calls it."""
    outside()
    inside()

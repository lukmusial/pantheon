"""What the past and the ruin are both built with: frames, walls, vaults, mouldings, the stairs."""

import math

import grid as G
from kit import mesh

SECTORS = 40                               # two bays a mesh: Lumen captures bigger pieces badly, they stay black
ENT_H = (2.35, 2.10, 2.00, 2.10)            # entablatures, published for the first two storeys
AXIAL = (0, 20, 40, 60)
STAIRS = range(3, 80, 4)                    # bays with a double flight from the ground to the second floor


def part(name, bay, material, **kw):
    return mesh("%s_%d" % (name, bay * SECTORS // G.BAYS), material, **kw)


class Frame:
    def __init__(self, fn, bay, ref):
        self.fn, (self.t0, self.t1) = fn, G.span(bay)
        self.w = self.width(ref)

    def width(self, v):
        return math.dist(self.fn(self.t0, v)[:2], self.fn(self.t1, v)[:2])

    def __call__(self, u, v, z):
        k = u / self.w + 0.5
        a, b = self.fn(self.t0, v), self.fn(self.t1, v)
        return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, z

    def true(self, metres, v):
        """u for a length measured at depth v."""
        return metres * self.w / self.width(v)


def outer(bay):
    return Frame(G.at, bay, 0.0)


def inner(bay):
    return Frame(G.cavea, bay, G.CAVEA_D)


class Pier:
    """Local frame on the line of a pier: u along the ring, v as in the bay frames."""

    def __init__(self, fn, bay):
        self.fn, self.t = fn, G.PIERS[bay]
        p, q = fn(self.t, 0.0), fn(self.t, 1.0)
        k = math.dist(p[:2], q[:2])
        self.dx, self.dy = (q[0] - p[0]) / k, (q[1] - p[1]) / k
        s = 1.0 if fn is G.at else -1.0      # keep +u in the direction of rising bay numbers
        self.tx, self.ty = self.dy * s, -self.dx * s

    def __call__(self, u, v, z):
        x, y, _ = self.fn(self.t, v)
        return x + self.tx * u, y + self.ty * u, z


def facing(dx, dy):
    """Yaw that turns a part's front (-Y) towards (dx, dy)."""
    return math.degrees(math.atan2(dy, dx)) + 90.0


def out_yaw(bay, at_pier=False):
    t = G.PIERS[bay] if at_pier else sum(G.span(bay)) / 2
    return facing(*G.normal(*G.OUTER, t))


# --------------------------------------------------------------------------
# Walls, vaults, mouldings
# --------------------------------------------------------------------------

def wall(m, f, v0, v1, z0, z1, width=0.0, sill=0.0, crown=0.0, arch=True, cuts=12):
    """One bay of a wall with an opening in the middle (width 0: none), `width` measured on its front face."""
    e = f.w / 2

    def piece(outline):
        m.prism([f(u, v0, z) for u, z in outline], [f(u, v1, z) for u, z in outline])

    if not width:
        return piece([(-e, z0), (e, z0), (e, z1), (-e, z1)])
    h = f.true(width, v0) / 2
    piece([(-e, z0), (-h, z0), (-h, z1), (-e, z1)])
    piece([(h, z0), (e, z0), (e, z1), (h, z1)])
    if sill > z0 + 0.001:
        piece([(-h, z0), (h, z0), (h, sill), (-h, sill)])
    if not arch:
        return piece([(-h, crown), (h, crown), (h, z1), (-h, z1)])
    r = width / 2
    pts = [(-h * math.cos(math.pi * i / cuts), crown - r + r * math.sin(math.pi * i / cuts)) for i in range(cuts + 1)]
    for a, b in zip(pts, pts[1:]):
        piece([a, b, (b[0], z1), (a[0], z1)])


def archivolt(m, f, v, width, crown, profile, cuts=20):
    """A moulding round an arch; profile (distance from the opening's edge, projection)."""
    r = width / 2
    rings = []
    for i in range(cuts + 1):
        a = math.pi * i / cuts
        c, s = -math.cos(a), math.sin(a)
        rings.append([f(f.true(c * (r + q), v), v - p, crown - r + s * (r + q)) for q, p in profile])
    m.sweep(rings)


ARCHIVOLT = [(0, -.1), (0, .05), (.15, .05), (.16, .08), (.32, .08), (.33, .11), (.42, .15), (.48, .15), (.48, -.1)]


def ring(m, fn, bay, v, z, profile, back=None, sign=-1.0, cuts=3):
    """A moulding along the curve: profile (projection, height); back replaces the profile's buried depth."""
    t0, t1 = G.span(bay)
    pts = [(-back if back is not None and p < 0 else p, h) for p, h in profile]
    m.sweep([[fn(t0 + (t1 - t0) * i / cuts, v + sign * p, z + h) for p, h in pts] for i in range(cuts + 1)])


def band(m, fn, bay, v0, v1, z0, z1, cuts=3):
    """A plain curved block."""
    t0, t1 = G.span(bay)
    m.sweep([[fn(t0 + (t1 - t0) * i / cuts, v, z) for v, z in ((v0, z0), (v1, z0), (v1, z1), (v0, z1))] for i in range(cuts + 1)])


def across(m, f, outline, u0=None, u1=None):
    """Carry a (v, z) outline along the whole bay."""
    e = f.w / 2
    a, b = -e if u0 is None else u0, e if u1 is None else u1
    m.prism([f(a, v, z) for v, z in outline], [f(b, v, z) for v, z in outline])


def vault(m, f, v0, v1, spring, top, cuts=10):
    c, r = (v0 + v1) / 2, (v1 - v0) / 2
    arc = [(c - r * math.cos(math.pi * i / cuts), spring + r * math.sin(math.pi * i / cuts)) for i in range(cuts + 1)]
    for (va, za), (vb, zb) in zip(arc, arc[1:]):
        across(m, f, [(va, za), (vb, zb), (vb, top), (va, top)])


def under(d):
    """Underside of the seating at d: the line the radial walls rise to."""
    for td, tz, n, h in G.TIERS:
        if td <= d <= td + n * G.ROW_D:
            return tz + (d - td) / G.ROW_D * h - h - .75
    return next(z for a, b, z in G.WALKS if a <= d <= b) - .75


def flights(bay, steps, walls, past=True, **kw):
    """Double flight from the ground to the second floor: up towards the arena, landing, back up to the corridor.

    The wall between the two flights rises only to the upper flight's treads, step by step (it carries that flight's
    inner edge); above it a parapet along the upper flight. Past: a marble pluteus with a coping, as the white marble
    barriers and balustrades found in Rosa's excavations of 1874-75, used as parapets and handrails (colosseo.it,
    "Barriers and balustrades"); that they stood on these inner stairs is our reading. Ruin: a modern steel handrail,
    as on the stairs visitors use today."""
    f, end = inner(bay), G.CAVEA_D - G.THIRD_T
    fl, m = part("Floors", bay, steps, joints=1.0), part("Radial", bay, walls, **kw)
    e, rise, n = f.true(f.width(30.0) / 2 - .45, 30.0), G.FLOORS[1] / 2, 29
    d0, d1 = 25.2, end - .2                      # flights between the landing and the third wall
    run = (d1 - d0) / n
    for i in range(n):
        z = rise * (i + 1) / n
        a, b = d1 - run * (i + 1), d1 - run * i
        fl.box(f, -e, -.2, a, b, max(0.0, z - .75), z)
        a, b = d0 + run * i, d0 + run * (i + 1) if i < n - 1 else end + .3     # the top step reaches the corridor
        fl.box(f, .2, e, a, b, rise + z - .75, rise + z)
        m.box(f, -.2, .2, a, min(b, end), 0.0, rise + z)                     # the wall, up to this step's tread
    fl.box(f, -e, e, G.RING4 + .7, d0, rise - .4, rise)
    # the parapet: its foot on the line of the upper flight's nosings, 0.95 m high above it
    def nose(d):
        return rise + (d - d0) * rise / (n * run)
    if past:
        r = part("StairParapet", bay, "Marble", bevel=0.01, joints=False)
        across(r, f, [(d0, nose(d0) - .2), (end, nose(end) - .2), (end, nose(end) + .87), (d0, nose(d0) + .87)], -.09, .09)
        across(r, f, [(d0, nose(d0) + .87), (end, nose(end) + .87), (end, nose(end) + .95), (d0, nose(d0) + .95)], -.13, .13)
    else:
        r = part("StairRail", bay, "Steel", joints=False)
        ds = [d0 + .15 + (end - .3 - d0) * k / 6 for k in range(7)]
        for d in ds:
            r.box(f, -.025, .025, d - .025, d + .025, nose(d) - .05, nose(d) + 1.0)
        for h in (.5, 1.0):
            r.tube([f(0.0, d, nose(d) + h) for d in (ds[0], ds[-1])], .022, 6)

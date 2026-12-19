"""The monuments round the piazza, at low detail: what reads from the Colosseum and from the air, not what reads
close up. Each entry of reference/surroundings.json "landmarks" names a builder here, a place (metres east and
north of the centre), the compass bearing of its +X axis and its sizes; sources: reference/surroundings_research.md.

Builders take a Local frame: u along the monument's +X, v along its +Y, z up from its foot.
"""

import math

import numpy as np

from kit import TAU, mesh
from parts import wall

LANDMARKS = []          # [name, x, y, z, yaw]: where build_scene.py stands the Colossus (past only)


class Local:
    def __init__(self, x, y, z, yaw, w=0.0):
        self.x, self.y, self.z, self.w = x, y, z, w
        self.yaw = yaw
        self.c, self.s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))

    def __call__(self, u, v, z):
        return (self.x + u * self.c - v * self.s, self.y + u * self.s + v * self.c, self.z + z)

    def true(self, metres, v):
        return metres

    def at(self, u0, w):
        """The same frame moved along u, `w` wide: for one bay of a wall."""
        x, y, z = self(u0, 0.0, 0.0)
        return Local(x, y, z, self.yaw, w)


def box(m, f, u0, u1, v0, v1, z0, z1):
    m.box(f, u0, u1, v0, v1, z0, z1)


def turned(m, f, u, v, profile, n=16):
    """A solid of revolution standing at (u, v); profile (radius, height above the frame's foot)."""
    x, y, z = f(u, v, 0.0)
    m.lathe([(r, z + q) for r, q in profile], n, x, y)


def column(m, f, u, v, z, h, r):
    turned(m, f, u, v, [(0, z), (r * 1.25, z), (r * 1.2, z + .3), (r, z + .5), (r * .86, z + h - .9), (r * 1.3, z + h - .3), (r * 1.3, z + h), (0, z + h)], 12)


# --------------------------------------------------------------------------

def arch(f, d, state):
    """A triumphal arch: openings (width, crown height, centre u) through a block, an attic on top."""
    w, dp, h, attic = d["width"], d["depth"], d["height"], d["attic"]
    m = mesh(d["name"], d.get("material", "Marble"), joints=False, bevel=.03)
    openings = sorted(d["openings"], key=lambda o: o[2])
    edges = [-w / 2] + [x for ow, _, cu in openings for x in (cu - ow / 2, cu + ow / 2)] + [w / 2]
    for a, b in zip(edges[0::2], edges[1::2]):                       # the piers between the openings, their feet in the ground
        box(m, f, a, b, -dp / 2, dp / 2, -.8, h - attic)
    for ow, crown, cu in openings:                                     # each opening's arch and the wall above it
        wall(m, f.at(cu, ow), -dp / 2, dp / 2, crown - ow / 2, h - attic, ow - .001, crown=crown)
    box(m, f, -w / 2, w / 2, -dp / 2, dp / 2, h - attic, h)
    box(m, f, -w / 2 - .3, w / 2 + .3, -dp / 2 - .3, dp / 2 + .3, h - attic - .6, h - attic)     # the cornice
    if d.get("columns"):                                               # free-standing columns on high bases, both faces
        c = mesh(d["name"] + "Columns", d.get("column_material", "Giallo"), joints=False)
        for k in d["columns"]:
            for side in (-1, 1):
                v = side * (dp / 2 + .9)
                box(c, f, k - 1.0, k + 1.0, v - 1.0, v + 1.0, 0, 3.4)
                column(c, f, k, v, 3.4, h - attic - 4.6, .45)
                # the entablature steps out over each column, and a statue base stands above it on the attic
                box(m, f, k - .8, k + .8, min(side * dp / 2, v + side * .8), max(side * dp / 2, v + side * .8), h - attic - 1.2, h - attic)
                box(m, f, k - .7, k + .7, min(side * dp / 2, v + side * .7), max(side * dp / 2, v + side * .7), h - attic, h - attic + 1.0)
        panel = mesh(d["name"] + "Panel", "Marble", joints=False)
        for side in (-1, 1):                                           # the inscription panels in the middle of the attic
            box(panel, f, -5.0, 5.0, min(side * dp / 2, side * (dp / 2 + .12)), max(side * dp / 2, side * (dp / 2 + .12)), h - attic + 1.2, h - 1.0)


def meta_sudans(f, d, state):
    """The Flavian fountain: a round basin, a drum and a tall cone, running (meta_sudans.py). In the ruin, its
    footprint in the paving: the ring of "basin", which is the pool as widened in the 4th century (see the data)."""
    rb, r = d["basin"] / 2, d["base"] / 2
    n = 48
    if state == "ruin":
        m = mesh("MetaSudansTrace", "TravertineOld", joints=False)
        for i in range(n):                                             # a ring of low stones marking the basin's edge
            if i % 6 == 5:
                continue
            a0, a1 = TAU * i / n, TAU * (i + .85) / n
            pts = [(q * math.cos(a), q * math.sin(a)) for q, a in ((rb - .6, a0), (rb, a0), (rb, a1), (rb - .6, a1))]
            m.prism([f(u, v, -.2) for u, v in pts], [f(u, v, .12) for u, v in pts])
        turned(m, f, 0, 0, [(0, -.2), (r, -.2), (r, .3), (0, .3)], 36)
        return
    import meta_sudans
    import surroundings as S
    h = S.height_fn(state)
    meta_sudans.build(f, d, lambda u, v: h(f.x + u, f.y + v) + S.AREA_LIFT)     # the top of the valley's paving round it


def colossus_base(f, d, state):
    """The Colossus's pedestal (its statue: build_scene.py, past only). Today a square of earth and bushes marks it."""
    w, dp = d["width"], d["depth"]
    if state == "ruin":
        m = mesh("ColossusMark", "TravertineOld", joints=False)
        for u0, u1, v0, v1 in ((-w / 2, w / 2, -dp / 2, -dp / 2 + .5), (-w / 2, w / 2, dp / 2 - .5, dp / 2), (-w / 2, -w / 2 + .5, -dp / 2, dp / 2), (w / 2 - .5, w / 2, -dp / 2, dp / 2)):
            box(m, f, u0, u1, v0, v1, -.2, .35)
        box(mesh("ColossusLawn", "GrassDry", joints=False), f, -w / 2 + .5, w / 2 - .5, -dp / 2 + .5, dp / 2 - .5, -.2, .25)
        return
    # A pedestal in the usual Roman order (all sizes but the footprint: estimate): two steps, a moulded foot, the
    # die, a crowning cornice and a low attic block that the bronze's own round plinth stands on. The figure
    # stands square on it, looking along +u, east down the valley towards the Colosseum; build_scene.py sinks the
    # arch statue's small pedestal into the top, so only its round plinth shows.
    m = mesh("ColossusBase", "Marble", joints=False, bevel=.03)
    hb = d["base_height"]
    hw, hd = w / 2, dp / 2
    for out, z0, z1 in ((1.3, -.3, .45), (.85, .45, .9)):                               # the steps
        box(m, f, -hw - out, hw + out, -hd - out, hd + out, z0, z1)
    for out, z0, z1 in ((.55, .9, 1.35), (.35, 1.35, 1.6), (.18, 1.6, 1.8)):           # the foot moulding
        box(m, f, -hw - out, hw + out, -hd - out, hd + out, z0, z1)
    box(m, f, -hw, hw, -hd, hd, 1.8, hb - 1.6)                                          # the die
    for out, z0, z1 in ((.15, hb - 1.6, hb - 1.35), (.4, hb - 1.35, hb - 1.05), (.75, hb - 1.05, hb - .55)):   # cornice
        box(m, f, -hw - out, hw + out, -hd - out, hd + out, z0, z1)
    box(m, f, -hw + .1, hw - .1, -hd + .1, hd - .1, hb - .55, hb)                       # the block under the plinth
    panel = mesh("ColossusBasePanel", "Marble", joints=False)
    for su in (-1, 1):                                                                  # inscription panels, both ends
        u0, u1 = sorted((su * hw, su * (hw + .12)))
        box(panel, f, u0, u1, -hd + 2.2, hd - 2.2, 3.4, hb - 3.0)
    x, y, z = f(0, 0, hb)
    LANDMARKS.append(["Colossus", round(x, 3), round(y, 3), round(z, 3), round(f.yaw + d.get("statue_turn", 90.0), 2)])


def temple(f, d, state):
    """The Temple of Venus and Roma at low detail: its platform, the colonnades along it, the double temple.
    In the ruin: the platform, the cella apse that stands, the bell tower and church of Santa Francesca Romana."""
    w, dp, hp = d["width"], d["depth"], d["platform"]
    tw, td, th = d["temple"]
    old = state == "ruin"
    p = mesh("TemplePlatform", "BrickOld" if old else "Travertine", joints=False)
    box(p, f, -w / 2, w / 2, -dp / 2, dp / 2, -8.0, hp)
    if old:
        t = mesh("TempleRuin", "BrickOld", joints=False, bevel=.04)
        for side in (-1, 1):                                         # the side walls of the western cella, and its apse
            box(t, f, side * (tw / 2 - 8) - 1.5, side * (tw / 2 - 8) + 1.5, 2.0, td / 2 - 6, hp, hp + th * .6)
        n = 12
        for i in range(n):
            a0, a1 = math.pi * i / n, math.pi * (i + 1) / n
            pts = [(q * math.cos(a), 2.0 - q * math.sin(a)) for q, a in ((tw / 2 - 9.5, a0), (tw / 2 - 6.5, a0), (tw / 2 - 6.5, a1), (tw / 2 - 9.5, a1))]
            t.prism([f(u, v, hp) for u, v in pts], [f(u, v, hp + th * .7) for u, v in pts])
        cols = mesh("TempleRuinColumns", "Granite", joints=False)
        for i in range(8):
            column(cols, f, -w / 2 + 8 + i * 4.4, -dp / 2 + 4, hp, 8.0 if i % 3 else 4.5, .45)
        bx, by = d["bell_tower"]
        tower = mesh("BellTower", "Brick", joints=False, bevel=.02)
        box(tower, f, bx - 3, bx + 3, by - 3, by + 3, 0, 38)
        roof = mesh("BellTowerRoof", "RoofTiles", joints=False)
        x0, y0, z0 = f(bx, by, 38)
        roof.solid([f(bx + a, by + b, 38) for a, b in ((-3.3, -3.3), (3.3, -3.3), (3.3, 3.3), (-3.3, 3.3))] + [(x0, y0, z0 + 3)],
                   [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
        church = mesh("Church", "StuccoPale", joints=False)
        cu, cv = d["church"]
        box(church, f, cu - 15, cu + 15, cv - 7, cv + 7, 0, 16)
        return
    col = mesh("TempleColonnade", "Granite", joints=False)
    roof = mesh("TempleRoof", "RoofTiles", joints=False)
    for side in (-1, 1):                                             # porticoes along the long sides of the precinct
        for i in range(int((w - 4) // 4.4)):
            column(col, f, -w / 2 + 2.2 + i * 4.4, side * (dp / 2 - 2), hp, 8.0, .45)
        box(p, f, -w / 2, w / 2, side * (dp / 2 - 5) - 3.5, side * (dp / 2 - 5) + 3.5, hp + 8.0, hp + 9.0)
        box(roof, f, -w / 2 - .3, w / 2 + .3, side * (dp / 2 - 5) - 3.8, side * (dp / 2 - 5) + 3.8, hp + 9.0, hp + 9.6)
    t = mesh("Temple", "Marble", joints=False, bevel=.04)
    box(t, f, -tw / 2, tw / 2, -td / 2, td / 2, hp, hp + 3.0)         # the temple's own podium
    box(t, f, -tw / 2 + 6, tw / 2 - 6, -td / 2 + 6, td / 2 - 6, hp + 3, hp + th - 4)   # the double cella
    tc = mesh("TempleOrder", "Marble", joints=False)
    ch = th - 5.5
    for i in range(10):                                              # ten columns across each end
        for e in (-1, 1):
            column(tc, f, -tw / 2 + 1.5 + i * (tw - 3) / 9, e * (td / 2 - 1.5), hp + 3, ch, .95)
    for i in range(1, 19):                                           # and along the sides
        for e in (-1, 1):
            column(tc, f, e * (tw / 2 - 1.5), -td / 2 + 1.5 + i * (td - 3) / 19, hp + 3, ch, .95)
    box(t, f, -tw / 2, tw / 2, -td / 2, td / 2, hp + 3 + ch, hp + th)                 # entablature
    if d.get("unfinished"):
        return
    z0 = f.z + hp + th
    base = [f(-tw / 2 - .5, -td / 2 - .5, 0), f(tw / 2 + .5, -td / 2 - .5, 0), f(tw / 2 + .5, td / 2 + .5, 0), f(-tw / 2 - .5, td / 2 + .5, 0)]
    ridge = [f(0, -td / 2 - .5, 0), f(0, td / 2 + .5, 0)]
    roof.solid([(x, y, z0) for x, y, _ in base] + [(x, y, z0 + 8.0) for x, y, _ in ridge],
               [(3, 2, 1, 0), (0, 4, 5, 3), (2, 5, 4, 1), (1, 4, 0), (3, 5, 2)])


PITS = []               # outlines (x, y) of ground dug away today: surroundings.terrain() cuts them out of the ground


def ludus(f, d, state):
    """The Ludus Magnus: cells round a courtyard with a small oval arena and its seats. Today: ludus_today()."""
    if state == "ruin":
        return ludus_today(f, d)
    w, dp, hgt = d["width"], d["depth"], d["height"]
    m = mesh("Ludus", "Stucco", joints=False)
    th = 9.0
    wings = ((-w / 2, w / 2, -dp / 2, -dp / 2 + th), (-w / 2, w / 2, dp / 2 - th, dp / 2),
             (-w / 2, -w / 2 + th, -dp / 2 + th, dp / 2 - th), (w / 2 - th, w / 2, -dp / 2 + th, dp / 2 - th))
    for u0, u1, v0, v1 in wings:
        box(m, f, u0, u1, v0, v1, -1.0, hgt)
    dark = mesh("LudusOpenings", "Window", joints=False)
    for side in (-1, 1):                                        # doors of the cells below, small windows above
        for i in range(int(w // 4.0)):
            u = -w / 2 + 2.0 + i * 4.0
            v0, v1 = sorted((side * dp / 2, side * (dp / 2 + .05)))
            box(dark, f, u - .7, u + .7, v0, v1, -.6, 2.6)
            box(dark, f, u - .5, u + .5, v0, v1, 5.6, 7.0)
        for i in range(int(dp // 4.0)):
            v = -dp / 2 + 2.0 + i * 4.0
            u0, u1 = sorted((side * w / 2, side * (w / 2 + .05)))
            box(dark, f, u0, u1, v - .7, v + .7, -.6, 2.6)
            box(dark, f, u0, u1, v - .5, v + .5, 5.6, 7.0)
    roof = mesh("LudusRoof", "RoofTiles", joints=False)
    for u0, u1, v0, v1 in wings:
        box(roof, f, u0 - .4, u1 + .4, v0 - .4, v1 + .4, hgt, hgt + .5)
    a, b = d["arena"]
    seats = mesh("LudusSeats", "Travertine", joints=False)
    n = 48
    for i in range(n):
        t0, t1 = TAU * i / n, TAU * (i + 1) / n
        for k in range(4):
            ra, rb = a / 2 + k * 1.2, b / 2 + k * 1.2
            pts = [((ra + q) * math.cos(t), (rb + q) * math.sin(t)) for q, t in ((0, t0), (1.2, t0), (1.2, t1), (0, t1))]
            seats.prism([f(u, v, -.5) for u, v in pts], [f(u, v, .9 + k * .6) for u, v in pts])
    sand = mesh("LudusFloor", "Sand", joints=False)
    pts = [(a / 2 * math.cos(TAU * i / 32), b / 2 * math.sin(TAU * i / 32)) for i in range(32)]
    sand.prism([f(u, v, -.5) for u, v in pts], [f(u, v, .05) for u, v in pts])


def ludus_today(f, d, margin=2.0, wall=.6):
    """What is to be seen of the Ludus Magnus today: the part of it that lies in the block between the streets,
    dug out `sunk` metres below them, the rest staying under the roadways and the houses. Of the footprint
    only the stretch that keeps `margin` clear of every street's pavement and of the junctions' corners is
    opened (for each metre along u one run of v); a brick retaining wall with a travertine parapet stands
    round it, the ground is cut away inside (PITS), and on the floor stand the stumps of the cells' walls and
    the curve of the arena's lowest seats, running into the retaining wall where they go on under the street."""
    import numpy as np
    import surroundings as S
    w, dp, deep = d["width"], d["depth"], d.get("sunk", 3.0)
    h = S.height_fn("ruin")
    us, vs = np.arange(-w / 2, w / 2 + .01, 1.0), np.arange(-dp / 2, dp / 2 + .01, .25)
    P = np.array([f(u, v, 0.0)[:2] for u in us for v in vs])
    free = np.ones(len(P), bool)
    for r in S.ROADS:
        if r.style != "path" and np.all(P.max(0) > r.pts.min(0) - 40) and np.all(P.min(0) < r.pts.max(0) + 40):
            free &= S.seg_distance(P, r.pts) > r.reach() + .6 + margin
    for mouth in S.MOUTHS:
        for poly in mouth.footprints:
            if np.all(P.max(0) > poly.min(0) - 10) and np.all(P.min(0) < poly.max(0) + 10):
                free &= ~S.points_inside([tuple(q) for q in poly], P[:, 0], P[:, 1]) & (S.seg_distance(P, np.vstack([poly, poly[:1]])) > margin)
    free = free.reshape(len(us), len(vs))
    lo, hi = np.full(len(us), np.nan), np.full(len(us), np.nan)
    for i, row in enumerate(free):                             # the longest clear run of v at each u
        best, start = (0, 0), None
        for j, ok in enumerate(list(row) + [False]):
            if ok and start is None:
                start = j
            elif not ok and start is not None:
                best, start = max(best, (j - start, start)), None
        if best[0] * .25 >= 10.0:
            lo[i], hi[i] = vs[best[1]], vs[best[1] + best[0] - 1]
    ok = ~np.isnan(lo)
    if not ok.any():
        return
    i0 = i1 = int(np.flatnonzero(ok)[np.abs(us[ok]).argmin()])  # the unbroken stretch of u round the middle
    while i0 > 0 and ok[i0 - 1]:
        i0 -= 1
    while i1 < len(us) - 1 and ok[i1 + 1]:
        i1 += 1
    us, lo, hi = us[i0:i1 + 1], lo[i0:i1 + 1], hi[i0:i1 + 1]

    def simplify(pts, tol=.25):                                # fewer corners, none more than tol off the line
        if len(pts) < 3:
            return pts
        a, b = np.array(pts[0]), np.array(pts[-1])
        ab = (b - a) / max(np.linalg.norm(b - a), 1e-9)
        off = [abs(ab[0] * (q[1] - a[1]) - ab[1] * (q[0] - a[0])) for q in pts]
        k = int(np.argmax(off))
        return [pts[0], pts[-1]] if off[k] < tol else simplify(pts[:k + 1], tol)[:-1] + simplify(pts[k:], tol)
    south, north = simplify(list(zip(us, lo))), simplify(list(zip(us, hi)))
    ring = south + north[::-1]                                 # anticlockwise in (u, v)
    lo_at = lambda u: float(np.interp(u, [q[0] for q in south], [q[1] for q in south]))     # the outline's two sides at u
    hi_at = lambda u: float(np.interp(u, [q[0] for q in north], [q[1] for q in north]))
    bends = sorted({float(q[0]) for q in ring})
    n = len(ring)
    edge = np.array([f(u, v, 0.0)[:2] for u, v in ring])
    PITS.append([tuple(q) for q in edge])
    top = np.array([h(x, y) for x, y in edge])                 # the street's level at each corner
    floor = float(top.min()) - deep
    # the same outline `wall` further in: each corner moved along the bisector of its two sides
    inner = []
    for k in range(n):
        a, b, c = edge[k - 1], edge[k], edge[(k + 1) % n]
        d0, d1 = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        n0, n1 = np.array((-d0[1], d0[0])), np.array((-d1[1], d1[0]))
        inner.append(b + (n0 + n1) * wall / (1.0 + float(np.dot(n0, n1))))
    inner = np.array(inner)
    brick = mesh("LudusRetaining", "BrickOld", joints=False)
    cope = mesh("LudusParapet", "TravertineOld", joints=False)
    for k in range(n):
        j = (k + 1) % n
        quad = (edge[k], edge[j], inner[j], inner[k])
        tops = (top[k], top[j], top[j], top[k])
        brick.prism([(x, y, floor - .5) for x, y in quad], [(x, y, z + .05) for (x, y), z in zip(quad, tops)])
        slim = (edge[k], edge[j], edge[j] + (inner[j] - edge[j]) * .75, edge[k] + (inner[k] - edge[k]) * .75)
        cope.prism([(x, y, z + .05) for (x, y), z in zip(slim, tops)], [(x, y, z + .95) for (x, y), z in zip(slim, tops)])
    ground = mesh("LudusFloor", "GrassDry", joints=False)
    z0 = floor - f.z                                           # the floor in the frame's own heights
    for u0, u1 in zip(bends, bends[1:]):                       # in strips between the outline's bends
        quad = ((u0, lo_at(u0)), (u1, lo_at(u1)), (u1, hi_at(u1)), (u0, hi_at(u0)))
        ground.prism([f(u, v, z0 - .5) for u, v in quad], [f(u, v, z0) for u, v in quad])
    if S.MAP is not None:                                      # no trees or tufts in the pit, a trodden strip along the parapet
        sl = S.MAP.box(edge.min(0) - 1, edge.max(0) + 1)
        if sl is not None:
            X, Y = S.MAP.coords(sl)
            S.MAP.road[sl] |= S.points_inside(PITS[-1], X, Y)
        S.MAP.ring(S.MAP.wear, np.vstack([edge, edge[:1]]), 0.0, .8, 1.2, .5)

    def stump(m, u0, u1, v0, v1, height):
        """A wall's stump on the floor: the part of the rectangle that lies inside the retaining wall."""
        u0, u1 = max(u0, bends[0] + wall), min(u1, bends[-1] - wall)
        at = sorted({u0, u1, *(u for u in bends if u0 < u < u1)}) if u1 - u0 > .05 else []
        cut = [(u, max(v0, lo_at(u) + wall), min(v1, hi_at(u) - wall)) for u in at]
        for (ua, a0, a1), (ub, b0, b1) in zip(cut, cut[1:]):
            if a1 - a0 > .05 and b1 - b0 > .05:
                quad = ((ua, a0), (ub, b0), (ub, b1), (ua, a1))
                m.prism([f(u, v, z0 - .3) for u, v in quad], [f(u, v, z0 + height) for u, v in quad])
    cells = mesh("Ludus", "BrickOld", joints=False)
    th, pitch = 9.0, 4.5
    tall = lambda k: 1.3 + 1.2 * ((k * 37 + 11) % 10) / 9.0     # each stump broken off at its own height, 1.3 to 2.5 m
    k = 0
    for side in (-1, 1):
        for u0, u1 in ((side * w / 2, side * (w / 2 - .6)), (side * (w / 2 - th + .6), side * (w / 2 - th))):       # the wings at the ends: their long walls
            k += 1
            stump(cells, min(u0, u1), max(u0, u1), -dp / 2, dp / 2, tall(k))
        for v0, v1 in ((side * dp / 2, side * (dp / 2 - .6)), (side * (dp / 2 - th + .6), side * (dp / 2 - th))):   # the wings along the streets
            k += 1
            stump(cells, -w / 2, w / 2, min(v0, v1), max(v0, v1), tall(k))
        for i in range(int(dp / pitch) + 1):                    # the walls between the cells
            k += 1
            v = -dp / 2 + i * pitch
            stump(cells, min(side * w / 2, side * (w / 2 - th)), max(side * w / 2, side * (w / 2 - th)), v, v + .5, tall(k))
        for i in range(int(w / pitch) + 1):
            k += 1
            u = -w / 2 + i * pitch
            stump(cells, u, u + .5, min(side * dp / 2, side * (dp / 2 - th)), max(side * dp / 2, side * (dp / 2 - th)), tall(k))
    a, b = d["arena"]
    seats = mesh("LudusSeats", "TravertineOld", joints=False)
    count = 64
    for i in range(count):
        t0, t1 = TAU * i / count, TAU * (i + 1) / count
        for tier in range(2):
            ra, rb = a / 2 + tier * 1.2, b / 2 + tier * 1.2
            pts = [((ra + q) * math.cos(t), (rb + q) * math.sin(t)) for q, t in ((0, t0), (1.2, t0), (1.2, t1), (0, t1))]
            if all(bends[0] + wall < u < bends[-1] - wall and lo_at(u) + wall < v < hi_at(u) - wall for u, v in pts):
                seats.prism([f(u, v, z0 - .3) for u, v in pts], [f(u, v, z0 + .7 + tier * .5) for u, v in pts])
    print("Ludus today: %.0f m along, %.0f to %.0f m across, floor %.1f m below the street" % (us[-1] - us[0], (hi - lo).min(), (hi - lo).max(), deep))


def ground_under(h, f, u0, u1, v0, v1, margin=4.0, step=4.0):
    """The lowest ground (metres, the ground's heights) under a rectangle of the frame and `margin` round it."""
    us = np.linspace(u0 - margin, u1 + margin, max(2, int((u1 - u0 + 2 * margin) / step) + 1))
    vs = np.linspace(v0 - margin, v1 + margin, max(2, int((v1 - v0 + 2 * margin) / step) + 1))
    return min(h(*f(u, v, 0.0)[:2]) for u in us for v in vs)


def massing(f, d, state):
    """A great building far enough off to be a silhouette: blocks (u0, u1, v0, v1, top), an optional flat roof.
    Each block goes down below the lowest ground under it, so none stands clear of a slope; with a "terrace" the
    blocks stand on its platform instead (terrace(), the frame's z is its top)."""
    import surroundings as S
    h = S.height_fn(state)
    m = mesh(d["name"], d.get("material", "Brick"), joints=False)
    on = "terrace" in d
    for u0, u1, v0, v1, z1 in d["blocks"]:
        z0 = -.3 if on else ground_under(h, f, u0, u1, v0, v1) - 1.5 - f.z
        box(m, f, u0, u1, v0, v1, z0, z1)
    if d.get("roof"):
        r = mesh(d["name"] + "Roof", "RoofTiles", joints=False)
        for u0, u1, v0, v1, z1 in d["blocks"]:
            box(r, f, u0 - .3, u1 + .3, v0 - .3, v1 + .3, z1, z1 + .6)
    if on:
        terrace(f, d, state, h)


def terrace(f, d, state, h):
    """The platform a building on a hillside stands on (the Baths of Trajan over the Oppian's southern slope, the
    Temple of Divus Claudius on the Caelian's edge): a level top at the frame's z, and its walls down to the
    ground wherever the hill falls away, the way Roman substructures were built. surroundings.Terrace cuts the
    ground down to the top where the hill stands higher. The walls: brick, a travertine string course under the
    top, buttresses where they stand more than 3 m out of the ground and blind arches between them where more
    than 10 m (substructure vaults; their number, size and spacing are estimates). The top is the ground's own
    material, a garden or court, laid in a slab under the string course's lip."""
    import surroundings as S
    T = S.Terrace(d)
    u0, u1, v0, v1 = T.rect
    material = d["terrace"].get("material", d.get("material", "Brick"))
    foot = ground_under(h, f, u0, u1, v0, v1, margin=20.0, step=6.0) - 2.0 - f.z
    base = mesh(d["name"] + "Terrace", material, joints=False)
    box(base, f, u0, u1, v0, v1, foot, -.4)
    top = mesh(d["name"] + "TerraceTop", "Terrain" + state.capitalize(), joints=False)
    box(top, f, u0, u1, v0, v1, -.4, 0.0)
    cope = mesh(d["name"] + "TerraceCourse", "Travertine", joints=False)
    piers = mesh(d["name"] + "TerracePiers", material, joints=False)
    arches = mesh(d["name"] + "TerraceArches", "Window", joints=False)
    pitch, pier, out = 8.0, 1.4, .7
    for (a0, b0), (du, dv) in (((u0, v0), (1, 0)), ((u1, v0), (0, 1)), ((u1, v1), (-1, 0)), ((u0, v1), (0, -1))):
        length = (u1 - u0) if du else (v1 - v0)
        nu, nv = dv, -du                                       # outwards (the sides run anticlockwise)
        at = lambda a, o: (a0 + du * a + nu * o, b0 + dv * a + nv * o)

        def slab(a, b, o0, o1, z0, z1, mesh_):
            p = [at(a, o0), at(b, o0), at(b, o1), at(a, o1)]
            mesh_.prism([f(u, v, z0) for u, v in p], [f(u, v, z1) for u, v in p])
        slab(-.4, length + .4, -.6, .4, -1.2, .25, cope)      # the string course, a little proud and above the top
        k = int(length // pitch)
        for i in range(k + 1):
            a = (length - k * pitch) / 2 + i * pitch            # the piers' centres, evenly from end to end
            g = min(h(*f(*at(a + q, .5), 0.0)[:2]) for q in (-pier / 2, 0.0, pier / 2)) - f.z
            if g < -3.0:
                slab(a - pier / 2, a + pier / 2, 0.0, out, g - 1.0, -1.2, piers)
            if i == k:
                continue
            c = a + pitch / 2                                   # a blind arch in the middle of the bay
            g = min(h(*f(*at(c + q, .3), 0.0)[:2]) for q in (-2.4, 0.0, 2.4)) - f.z
            if g < -10.0:
                w, crown = 4.6, min(g + 9.0, -3.5)
                spring = crown - w / 2
                outline = [(c - w / 2, g - .5), (c + w / 2, g - .5)] + [(c + w / 2 * math.cos(math.pi * j / 10), spring + w / 2 * math.sin(math.pi * j / 10))
                                                                           for j in range(11)]
                arches.prism([f(*at(a_, 0.0), z) for a_, z in outline], [f(*at(a_, .04), z) for a_, z in outline])
    print("%s: terrace at %.1f m, its walls down to %.1f m" % (d["name"], f.z, f.z + foot))


def retaining_wall(f, d, state):
    """Where today's ground stands above the ancient piazza: a wall along a polyline (local u, v), `height` high."""
    m = mesh(d["name"], d.get("material", "Brick"), joints=False)
    pts = d["line"]
    for (u0, v0), (u1, v1) in zip(pts, pts[1:]):
        L = math.hypot(u1 - u0, v1 - v0)
        nu, nv = -(v1 - v0) / L * .5, (u1 - u0) / L * .5
        q = [(u0, v0), (u1, v1), (u1 + nu, v1 + nv), (u0 + nu, v0 + nv)]
        m.prism([f(u, v, -.6) for u, v in q], [f(u, v, d["height"]) for u, v in q])


BUILDERS = {"arch": arch, "meta_sudans": meta_sudans, "colossus_base": colossus_base, "temple": temple, "ludus": ludus,
            "massing": massing, "retaining_wall": retaining_wall}
# landmarks modelled in detail, each in its own module, by name: they replace the generic builder of their type
DETAILED = {"VenusRoma": "temple_venus_roma", "ArchConstantine": "arch_constantine"}


def builder(d):
    module = DETAILED.get(d["name"])
    if module:
        return __import__(module).build
    return BUILDERS[d["type"]]


def build(state, h, frame, frame_yaw, data):
    for d in data["landmarks"]:
        if state not in d["states"]:
            continue
        x, y = frame(*d["centre"])
        z = d["z"] if "z" in d else d["terrace"]["level"] if "terrace" in d else h(x, y)
        builder(d)(Local(x, y, z, frame_yaw(d.get("bearing", 90.0))), d, state)

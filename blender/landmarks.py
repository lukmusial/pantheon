"""The monuments round the piazza, at low detail: what reads from the Colosseum and from the air, not what reads
close up. Each entry of reference/surroundings.json "landmarks" names a builder here, a place (metres east and
north of the centre), the compass bearing of its +X axis and its sizes; sources: reference/surroundings_research.md.

Builders take a Local frame: u along the monument's +X, v along its +Y, z up from its foot.
"""

import math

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
    for a, b in zip(edges[0::2], edges[1::2]):                       # the piers between the openings
        box(m, f, a, b, -dp / 2, dp / 2, 0, h - attic)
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
    """The Flavian fountain: a round basin, a drum and a tall cone. In the ruin, its footprint in the paving."""
    rb, r, hgt = d["basin"] / 2, d["base"] / 2, d["height"]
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
    m = mesh("MetaSudans", "Brick", joints=False)
    s = mesh("MetaSudansStone", "Marble", joints=False, bevel=.02)
    for i in range(n):                                                 # the basin's rim
        a0, a1 = TAU * i / n, TAU * (i + 1) / n
        pts = [(q * math.cos(a), q * math.sin(a)) for q, a in ((rb - .5, a0), (rb, a0), (rb, a1), (rb - .5, a1))]
        s.prism([f(u, v, -.2) for u, v in pts], [f(u, v, .9) for u, v in pts])
    turned(m, f, 0, 0, [(0, -.2), (r, -.2), (r, hgt * .22), (r * .62, hgt * .26), (r * .55, hgt * .62), (r * .2, hgt * .95), (r * .12, hgt), (0, hgt)], 36)
    turned(s, f, 0, 0, [(0, hgt - .2), (r * .2, hgt - .2), (r * .14, hgt + .9), (0, hgt + 1.3)], 24)     # the crowning knob
    water = mesh("MetaSudansWater", "Water", joints=False)
    turned(water, f, 0, 0, [(0, -.1), (rb - .5, -.1), (rb - .5, .6), (0, .6)], 48)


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


def ludus(f, d, state):
    """The Ludus Magnus: cells round a courtyard with a small oval arena and its seats. Today the excavated
    north half lies below the street: low walls, the curve of the arena."""
    w, dp, hgt = d["width"], d["depth"], d["height"]
    old = state == "ruin"
    m = mesh("Ludus", "BrickOld" if old else "Stucco", joints=False)
    z0 = -d.get("sunk", 0.0) if old else 0.0
    th = 9.0
    hh = 2.5 if old else hgt
    for u0, u1, v0, v1 in ((-w / 2, w / 2, -dp / 2, -dp / 2 + th), (-w / 2, w / 2, dp / 2 - th, dp / 2),
                           (-w / 2, -w / 2 + th, -dp / 2 + th, dp / 2 - th), (w / 2 - th, w / 2, -dp / 2 + th, dp / 2 - th)):
        if old and v1 < 0:
            continue
        box(m, f, u0, u1, v0 if not old else max(v0, 0.0), v1, z0 - .5, z0 + hh)
    if not old:
        dark = mesh("LudusOpenings", "Window", joints=False)
        for side in (-1, 1):                                        # doors of the cells below, small windows above
            for i in range(int(w // 4.0)):
                u = -w / 2 + 2.0 + i * 4.0
                v0, v1 = sorted((side * dp / 2, side * (dp / 2 + .05)))
                box(dark, f, u - .7, u + .7, v0, v1, 0, 2.6)
                box(dark, f, u - .5, u + .5, v0, v1, 5.6, 7.0)
            for i in range(int(dp // 4.0)):
                v = -dp / 2 + 2.0 + i * 4.0
                u0, u1 = sorted((side * w / 2, side * (w / 2 + .05)))
                box(dark, f, u0, u1, v - .7, v + .7, 0, 2.6)
                box(dark, f, u0, u1, v - .5, v + .5, 5.6, 7.0)
        roof = mesh("LudusRoof", "RoofTiles", joints=False)
        for u0, u1, v0, v1 in ((-w / 2, w / 2, -dp / 2, -dp / 2 + th), (-w / 2, w / 2, dp / 2 - th, dp / 2),
                               (-w / 2, -w / 2 + th, -dp / 2 + th, dp / 2 - th), (w / 2 - th, w / 2, -dp / 2 + th, dp / 2 - th)):
            box(roof, f, u0 - .4, u1 + .4, v0 - .4, v1 + .4, hgt, hgt + .5)
    a, b = d["arena"]
    seats = mesh("LudusSeats", "TravertineOld" if old else "Travertine", joints=False)
    n = 48
    for i in range(n):
        t0, t1 = TAU * i / n, TAU * (i + 1) / n
        if old and math.sin((t0 + t1) / 2) < 0:
            continue
        for k in range(1 if old else 4):
            ra, rb = a / 2 + k * 1.2, b / 2 + k * 1.2
            pts = [((ra + q) * math.cos(t), (rb + q) * math.sin(t)) for q, t in ((0, t0), (1.2, t0), (1.2, t1), (0, t1))]
            seats.prism([f(u, v, z0 - .5) for u, v in pts], [f(u, v, z0 + .9 + k * .6) for u, v in pts])
    sand = mesh("LudusFloor", "Sand" if not old else "GrassDry", joints=False)
    pts = [(a / 2 * math.cos(TAU * i / 32), b / 2 * math.sin(TAU * i / 32)) for i in range(32)]
    sand.prism([f(u, v, z0 - .5) for u, v in pts], [f(u, v, z0 + .05) for u, v in pts])


def massing(f, d, state):
    """A great building far enough off to be a silhouette: blocks (u0, u1, v0, v1, top), an optional flat roof."""
    m = mesh(d["name"], d.get("material", "Brick"), joints=False)
    for u0, u1, v0, v1, z1 in d["blocks"]:
        box(m, f, u0, u1, v0, v1, -6.0, z1)
    if d.get("roof"):
        r = mesh(d["name"] + "Roof", "RoofTiles", joints=False)
        for u0, u1, v0, v1, z1 in d["blocks"]:
            box(r, f, u0 - .3, u1 + .3, v0 - .3, v1 + .3, z1, z1 + .6)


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
        z = d["z"] if "z" in d else h(x, y)
        builder(d)(Local(x, y, z, frame_yaw(d.get("bearing", 90.0))), d, state)

"""The Temple of Venus and Roma and its precinct, in both states: Hadrian's temple finished (past) and the site
as it stands today (ruin).

build(f, d, state) follows the builders in landmarks.py: f is a landmarks.Local frame on the JSON centre, with u
along the platform's long axis (+u towards the Colosseum, east), v across it (+v north) and z up from the
frame's foot, the piazza at the east end. d is the "VenusRoma" entry of reference/surroundings.json "landmarks":
width and depth of the platform, its height ("platform", at the east end), the temple's [length, width, cornice
height], and the positions of the bell tower and of the church of Santa Francesca Romana (JSON frame).

Sources, cited in the comments by these tags:
  OL    OpenLearn, Hadrian's Rome, section 5.6: https://www.open.edu/openlearn/history-the-arts/hadrians-rome/content-section-5.6
  WP    Wikipedia, Temple of Venus and Roma: https://en.wikipedia.org/wiki/Temple_of_Venus_and_Roma
  PARK  Parco archeologico del Colosseo: https://colosseo.it/en/marvels/temple-of-venus-and-roma/
  OSM   OpenStreetMap (ODbL), data downloaded on 2026-12-15 and measured in this frame: the site relation 1841091,
        the church relation 1841087, the ten re-erected columns (ways 1006264599-606, 131358880, 131358896), the
        hedge blocks marking the peristyle (ways 136631083-206), the brick stumps along the north side
        (ways 131358882-907).
  PLAN  Chauvet's ground plan (Wikimedia Commons, public domain), for the layout of the apses.
  PHOTO Wikimedia Commons photographs, listed in the report that came with this module.
Anything else is an estimate and says so.

Every mesh holds one material. Columns are shared parts placed as instances (kit.place).
"""

import math
import random

import numpy as np
from mathutils import noise, Vector

import kit
from kit import TAU, mesh, place
from parts import wall

# --------------------------------------------------------------------------
# Where the complex lies
# --------------------------------------------------------------------------

# OSM puts the temple's axis 4.75 m north of the JSON centre and its middle 4.95 m west of it: the hedges that mark
# the flank colonnades run at v = -19.5 and +29.0 in the JSON frame (mean +4.75), the flank rows from u = -57.3 to
# +47.4 (mean -4.95), and the platform's north and south edges at +55.2 and -45.8. Everything of the ancient
# complex is built in a frame moved by this much; the church and the bell tower, which the JSON places itself,
# are not. Set this to (0, 0) if the JSON centre is moved to (-217.1, 74.2) instead.
SHIFT = (-4.95, 4.75)

# --------------------------------------------------------------------------
# The temple (past)
# --------------------------------------------------------------------------

STEPS, RISE, TREAD = 7, 0.32, 0.35      # OL: a crepis of seven steps including the stylobate; riser and tread: estimate
COL_D = 1.87                            # OL: base diameter of the fluted white marble columns
N_FRONT = 10                            # OL, WP: decastyle
# WP counts 22 columns on each long side, OL 20. OL's figure is taken here as the columns between the corners,
# which gives 22 with them: the hedges that mark the flanks on the site today (OSM) stand at 4.99 m over 104.7 m,
# that is 22 positions, and with 22 the intercolumniation of the flanks (4.9 m) is close to that of the fronts
# (5.1 m), as it should be. With 20 the flanks would have to be spaced 5.4 m.
N_SIDE = 22
AXIS_IN = 1.4                           # column axes inside the stylobate's edge: estimate
ENT = 3.9                               # entablature: estimate, a fifth of the column's height
PITCH = math.radians(14.0)              # pediments: estimate; with the apex statue the temple stands 31.6 m above
                                        # its stylobate, about the 31 m WP gives "counting the statues"
CELLA_IN, CELLA_WALL = 25.7, 2.3        # OL: two nearly square cellae about 25.70 m a side, walls up to 2.30 m
PRONAOS_U = 40.6                        # OL: each end has an interior pronaos, tetrastyle in antis; its columns
ANTA_U = 41.5                           # stand two intercolumniations behind the front (pseudodipteral): estimate
DOOR_W, DOOR_H = 7.2, 14.5              # the cella doors: estimate

# --------------------------------------------------------------------------
# The porticoes (past)
# --------------------------------------------------------------------------

PORT_D = 1.18                           # OL: column bases four Roman feet across, grey granite shafts
PORT_H = 10.8                           # estimate: 30-foot (8.9 m) shafts, the standard size of grey granite
PORT_ENT = 2.4                          # estimate
PORT_FLOOR = 0.6                        # two steps up from the precinct: estimate
NORTH_ROW, NORTH_BACK = 39.5, 45.4      # OL: north portico 13.00 m from the temple, 5.90 m deep, one row, back wall
SOUTH_ROWS = (-38.4, -42.45)            # OL: south portico 11.00 m from the temple on a 7.60 m foundation, two rows;
SOUTH_EDGE = -45.1                      # OSM: the outer row is the one re-erected today, at -42.45
PORT_PITCH = 4.71                       # OSM: the re-erected columns stand 4.77 m apart; fitted to the length
PAV_H, PAV_D, PAV_ENT = 12.6, 1.30, 2.8  # OL: five-bay pavilions in the middle of each portico, cipollino columns;
                                        # sizes: estimate

# --------------------------------------------------------------------------
# The ruin
# --------------------------------------------------------------------------

TERRACE = 1.2                           # the temple's footprint stands this much above the lawn round it: estimate
APSE_R, APSE_CHORD = 7.0, 8.0           # PLAN, PHOTO: apses about 14 m across, back to back, a 2 m spine between
APSE_SPRING, APSE_TOP = 17.0, 26.4      # PHOTO (from the east, scaled by the apse): springing and wall top
BLOCK_V = 13.8                          # OSM: the standing block is 27.6 m wide
WALL_OUT = 17.3                         # Maxentius doubled the cella walls (WP): 3.5 m: estimate
SOUTH_COLUMNS = (11.85, 16.45, 21.35, 26.25, 31.05, 35.85, 40.45, 45.25, 50.05, 54.75)   # OSM, re-erected
NORTH_STUMPS = (-35.05, -30.05, -25.45, -20.85, -16.15, 11.85, 16.75, 21.35, 26.15, 30.75, 35.75, 40.35)  # OSM
CONVENT = (-63.0, -14.35, -16.75, 30.25)   # OSM: the area the archaeological site leaves out (u0, u1, v0, v1)
CHURCH_SIZE = (41.0, 22.0)              # OSM: Santa Francesca Romana, 41 x 22 m, parallel to the temple
TOWER_W, TOWER_H = 6.6, 39.0            # PHOTO: the bell tower's width and the top of its shaft above the platform;
                                        # no published height found: estimate, from its storeys against the convent


class Frame:
    """f moved by (du, dv) along its own axes."""

    def __init__(self, f, du, dv):
        self.f, self.du, self.dv, self.yaw = f, du, dv, f.yaw

    def __call__(self, u, v, z):
        return self.f(u + self.du, v + self.dv, z)

    def true(self, metres, v):
        return metres


class Bay:
    """A frame along a wall, for parts.wall: a runs along the wall (centred on `at`), b through it, z up.
    along: "u" or "v", the frame axis the wall follows; out: +1 or -1, the direction of b in the other axis."""

    def __init__(self, g, at, along, out, w):
        self.g, self.at, self.along, self.out, self.w = g, at, along, out, w

    def __call__(self, a, b, z):
        u0, v0 = self.at
        if self.along == "u":
            return self.g(u0 + a, v0 + self.out * b, z)
        return self.g(u0 + self.out * b, v0 + a, z)

    def true(self, metres, v):
        return metres


# --------------------------------------------------------------------------
# Small helpers on top of the kit
# --------------------------------------------------------------------------

def box(m, g, u0, u1, v0, v1, z0, z1):
    m.box(g, min(u0, u1), max(u0, u1), min(v0, v1), max(v0, v1), min(z0, z1), max(z0, z1))


def plan(m, g, pts, z0, z1):
    """A vertical prism over an outline of (u, v) points."""
    m.prism([g(u, v, z0) for u, v in pts], [g(u, v, z1) for u, v in pts])


def along_u(m, g, u0, u1, outline):
    """Carry a (v, z) outline from u0 to u1."""
    m.prism([g(u0, v, z) for v, z in outline], [g(u1, v, z) for v, z in outline])


def along_v(m, g, v0, v1, outline):
    """Carry a (u, z) outline from v0 to v1."""
    m.prism([g(u, v0, z) for u, z in outline], [g(u, v1, z) for u, z in outline])


def turned(m, g, u, v, profile, n=16):
    """A solid of revolution standing at (u, v); profile (radius, height)."""
    x, y, _ = g(u, v, 0.0)
    m.lathe([(r, g(u, v, q)[2]) for r, q in profile], n, x, y)


def ring_round(m, g, hu, hv, z0, profile):
    """A moulding all round a rectangle of half sizes (hu, hv): profile (projection out of the faces, height above
    z0), a closed outline. The corners are mitred."""
    rings = [[g(su * (hu + p), sv * (hv + p), z0 + h) for p, h in profile] for su, sv in ((1, 1), (-1, 1), (-1, -1), (1, -1))]
    m.sweep(rings, closed=True)


def run(m, g, a, b, z0, profile, normal):
    """A moulding along the straight line a-b (points (u, v)); its projection grows along normal (nu, nv)."""
    nu, nv = normal
    m.sweep([[g(p0[0] + nu * p, p0[1] + nv * p, z0 + h) for p, h in profile] for p0 in (a, b)])


def stand(name, g, u, v, z, yaw=0.0, both=True):
    """Place a shared column (and its shaft) at (u, v, z)."""
    p = g(u, v, z)
    place(name, p, g.yaw + yaw)
    if both:
        place(name + "_Shaft", p, g.yaw + yaw)


def scaled(profile, k, back=None):
    """A moulding profile scaled by k; back replaces the depth of its inner side."""
    return [((back if back is not None and p < 0 else p * k), h * k) for p, h in profile]


# The temple's entablature, 3.90 m: architrave in three fasciae, frieze, cornice with dentils and modillions.
# (projection from the architrave's face, height); the inner side is set by the caller.
ENT_PROFILE = [(-1.0, 0.0), (0.0, 0.0), (0.0, .42), (.05, .44), (.05, .82), (.10, .84), (.10, 1.22), (.20, 1.30), (.22, 1.40),
               (.04, 1.42), (.04, 2.48), (.12, 2.52), (.18, 2.60), (.18, 2.82), (.30, 2.86), (.36, 2.94), (.36, 3.20),
               (1.30, 3.20), (1.30, 3.50), (1.36, 3.54), (1.48, 3.76), (1.52, 3.90), (-1.0, 3.90)]
DENTIL = (.18, .32, 2.60, 2.82, .17, .30)        # projection from, to; height from, to; width; spacing
MODILLION = (.36, 1.18, 3.00, 3.20, .36, .95)
RAKE_PROFILE = [(-1.2, 0.0), (.2, 0.0), (.3, .12), (1.1, .22), (1.1, .55), (1.2, .62), (1.32, .9), (1.32, 1.0), (-1.2, 1.0)]
CORNICE_SMALL = [(-.3, 0), (.15, 0), (.15, .25), (.35, .35), (.45, .55), (.45, .7), (-.3, .7)]
PLINTH = [(-.3, 0), (.45, 0), (.45, .35), (.3, .45), (.15, .6), (.15, .7), (-.3, .7)]


def teeth(m, g, a, b, normal, z0, spec, face):
    """Dentils or modillions along a-b: blocks standing out of a face at distance `face` from the line."""
    p0, p1, h0, h1, wd, step = spec
    nu, nv = normal
    tu, tv = (b[0] - a[0]), (b[1] - a[1])
    length = math.hypot(tu, tv)
    tu, tv = tu / length, tv / length
    n = int(length / step)
    for i in range(n):
        s = (i + .5) * length / n
        cu, cv = a[0] + tu * s, a[1] + tv * s
        q = [(cu + tu * e * wd / 2 + nu * (face + p), cv + tv * e * wd / 2 + nv * (face + p)) for e, p in ((-1, p0), (1, p0), (1, p1), (-1, p1))]
        plan(m, g, q, z0 + h0, z0 + h1)


def flight(m, g, axis, s0, s1, c0, c1, z0, z1, n, foot):
    """n steps rising from z0 at s0 to z1 at s1 along `axis` ("u" or "v"), c0..c1 across; each step a block down to foot."""
    for i in range(n):
        a, b = s0 + (s1 - s0) * i / n, s0 + (s1 - s0) * (i + 1) / n
        top = z0 + (z1 - z0) * (i + 1) / n
        if axis == "u":
            box(m, g, a, b, c0, c1, foot, top)
        else:
            box(m, g, c0, c1, a, b, foot, top)


def figure(m, g, u, v, z, h, kind="stand", face=1.0):
    """A draped statue roughed out: standing, seated, lying (along v) or winged. face: +1 or -1, the way it looks
    along u. Proxies for the pediment sculpture and the acroteria, which no source describes."""
    if kind == "lie":
        r = .16 * h
        m.tube([g(u, v - 1.7 * h, z + r), g(u, v - .6 * h, z + r * 1.1), g(u, v + .4 * h, z + r * 1.4), g(u, v + .9 * h, z + r * 2.6)], r, 8)
        turned(m, g, u, v + 1.05 * h, [(0, z + 2.9 * r), (.5 * r, z + 3.0 * r), (.6 * r, z + 3.6 * r), (.4 * r, z + 4.1 * r), (0, z + 4.2 * r)], 8)
        return
    if kind == "seat":
        box(m, g, u - face * .25 * h, u + face * .2 * h, v - .24 * h, v + .24 * h, z, z + .42 * h)               # throne
        box(m, g, u - face * .25 * h, u - face * .15 * h, v - .24 * h, v + .24 * h, z, z + .78 * h)              # its back
        box(m, g, u + face * .02 * h, u + face * .34 * h, v - .16 * h, v + .16 * h, z + .30 * h, z + .48 * h)    # lap
        box(m, g, u + face * .22 * h, u + face * .36 * h, v - .15 * h, v + .15 * h, z, z + .34 * h)              # shins
        turned(m, g, u, v, [(0, z + .42 * h), (.2 * h, z + .42 * h), (.18 * h, z + .62 * h), (.19 * h, z + .74 * h), (.2 * h, z + .80 * h),
                            (.07 * h, z + .84 * h), (.09 * h, z + .90 * h), (.08 * h, z + .97 * h), (0, z + h)], 10)
        m.tube([g(u, v + .18 * h, z + .78 * h), g(u + face * .1 * h, v + .24 * h, z + .9 * h), g(u + face * .1 * h, v + .25 * h, z + 1.08 * h)],
               .04 * h, 5)                                                                                      # holding a sceptre
        return
    turned(m, g, u, v, [(0, z), (.17 * h, z), (.18 * h, z + .05 * h), (.15 * h, z + .30 * h), (.14 * h, z + .50 * h), (.12 * h, z + .62 * h),
                        (.14 * h, z + .74 * h), (.15 * h, z + .81 * h), (.05 * h, z + .85 * h), (.065 * h, z + .90 * h), (.06 * h, z + .97 * h),
                        (0, z + h)], 10)
    m.tube([g(u, v - .14 * h, z + .80 * h), g(u + face * .08 * h, v - .2 * h, z + .62 * h), g(u + face * .12 * h, v - .12 * h, z + .5 * h)],
           .04 * h, 5)                                                                                          # the other arm
    m.tube([g(u, v + .1 * h, z + .78 * h), g(u + face * .05 * h, v + .16 * h, z + .95 * h), g(u + face * .05 * h, v + .17 * h, z + 1.12 * h)],
           .035 * h, 5)                                                                                          # a raised arm
    if kind == "wing":
        for side in (-1, 1):
            wing = [(v + side * .06 * h, z + .80 * h), (v + side * .55 * h, z + 1.05 * h), (v + side * .42 * h, z + .70 * h), (v + side * .1 * h, z + .45 * h)]
            m.prism([g(u - face * .10 * h, b, c) for b, c in wing], [g(u - face * .16 * h, b, c) for b, c in wing])


def fluted(m, d, z0, z1, flutes=24):
    """A fluted shaft (24 flutes, the Corinthian norm), standing on the origin: straight for a third, then
    narrowing to 0.86, the flutes dying out near both ends."""
    rings = []
    for s in (0.0, .015, .04, .07, .2, .33, .5, .68, .84, .93, .96, .985, 1.0):
        k = 1.0 if s < .33 else 1 - .14 * ((s - .33) / .67) ** 1.6
        r = d / 2 * k
        depth = .045 * d * k * (1.0 if .07 <= s <= .93 else .5 if s in (.04, .96) else 0.0)
        ring = []
        for i in range(flutes):
            for t in (0.0, .14, .38, .62, .86):
                dip = depth * math.sin(math.pi * (t - .14) / .72) if .14 < t < .86 else 0.0
                a = TAU * (i + t) / flutes
                ring.append(((r - dip) * math.cos(a), (r - dip) * math.sin(a), z0 + (z1 - z0) * s))
        rings.append(ring)
    m.sweep(rings)


def temple_column(name, h, d):
    """kit's Corinthian column with its plain shaft replaced by a fluted one (same mesh, same place)."""
    if name in kit.OBJECTS:
        return
    kit.column(name, "corinthian", h, d, "Marble", "Marble")
    s = kit.OBJECTS[name + "_Shaft"]
    s.v, s.f = [], []
    fluted(s, d, .5 * d, h - 1.12 * d)


# --------------------------------------------------------------------------
# Entry point
# --------------------------------------------------------------------------

def build(f, d, state):
    """The temple in `state` ("past" or "ruin"), in the landmark frame f with the JSON entry d."""
    g = Frame(f, *SHIFT)
    if state == "ruin":
        ruin(g, f, d)
    else:
        past(g, d)


# ==========================================================================
# Past: Hadrian's temple, finished
# ==========================================================================

def past(g, d):
    w, dp, hp = d["width"], d["depth"], d["platform"]
    platform_past(g, w, dp, hp)
    porticoes(g, w, hp)
    temple(g, d, hp)


def platform_past(g, w, dp, hp):
    """The platform: a concrete core faced with squared stone (OL: opus quadratum, probably peperino, on the east;
    here travertine all round), a moulded foot and cornice, a parapet, a wide flight of steps down to the Sacra Via
    in the west and two double flights at the north-east and south-east corners (OL)."""
    hu, hv = w / 2, dp / 2
    p = mesh("VenusRomaPlatform", "Travertine", joints="box", bevel=.02)
    box(p, g, -hu, hu, -hv, hv, -1.5, hp - .3)
    ring_round(p, g, hu, hv, -.2, PLINTH)
    ring_round(p, g, hu, hv, hp - 1.0, [(-.3, 0), (.1, 0), (.25, .2), (.25, .45), (.5, .62), (.55, 1.0), (-.3, 1.0)])
    pave = mesh("VenusRomaPaving", "Paving", joints="box")
    box(pave, g, -hu, hu, -hv, hv, hp - .3, hp)
    # parapet along the east edge, between the corner stairs, and along both long edges (OL assumes a balustrade)
    par = mesh("VenusRomaParapet", "Travertine", joints="box", bevel=.02)
    for v0, v1 in ((-hv + 3.2, hv - 3.2),):
        box(par, g, hu - .5, hu, v0, v1, hp, hp + 1.0)
        box(par, g, hu - .6, hu + .1, v0, v1, hp + 1.0, hp + 1.15)
    for sv in (-1, 1):
        box(par, g, -hu + 4.0, hu - .5, sv * hv - sv * .5, sv * hv, hp, hp + 1.0)
        box(par, g, -hu + 4.0, hu + .1, sv * hv - sv * .6, sv * hv + sv * .1, hp + 1.0, hp + 1.15)
    # west: a wide flight nearly the platform's width, 2.50 m down to the Sacra Via (OL); the hill buries its foot
    flight(p, g, "u", -hu - 8 * .42, -hu, -hv + 6.0, hv - 6.0, hp - 2.5, hp, 8, hp - 7.0)
    for sv in (-1, 1):                                              # the cheeks of the west flight
        box(p, g, -hu - 8 * .42 - .3, -hu, sv * (hv - 6.0), sv * (hv - 5.2), hp - 7.0, hp + .4)
    # east corners: two flights each, along the face, from the piazza to the top (OL)
    rise = hp / 2
    for sv in (-1, 1):
        top = sv * (hv - 3.0)
        u0, u1 = hu, hu + 6.5
        box(p, g, u0, u1, top, sv * hv, -1.5, hp)                                                   # top landing
        flight(p, g, "v", top - sv * 6.4, top, u0, u1, rise, hp, 16, -1.5)
        box(p, g, u0, u1, top - sv * 6.4, top - sv * 9.4, -1.5, rise)                              # half landing
        flight(p, g, "v", top - sv * 15.8, top - sv * 9.4, u0, u1, 0.0, rise, 16, -1.5)
        cheek = [(top - sv * 15.8, -1.5), (sv * hv, -1.5), (sv * hv, hp + 1.0), (top, hp + 1.0), (top - sv * 6.4, rise + 1.0),
                 (top - sv * 9.4, rise + 1.0), (top - sv * 15.8, 1.0)]
        if sv < 0:
            cheek = cheek[::-1]
        along_u(par, g, u1, u1 + .45, cheek)


def porticoes(g, w, hp):
    """The porticoes on the long sides (OL): north, one row of grey granite columns with marble capitals before a
    back wall with pilasters; south, two rows, open; a five-bay pavilion with cipollino columns in the middle of
    each. Tiled roofs, lean-to on the north, ridged over the open south colonnade (estimate)."""
    kit.column("VenusRomaPorticoColumn", "corinthian", PORT_H, PORT_D, "Marble", "Granite")
    kit.column("VenusRomaPavilionColumn", "corinthian", PAV_H, PAV_D, "Marble", "Cipollino")
    floor = mesh("VenusRomaPorticoFloor", "Travertine", joints="box", bevel=.02)
    ent = mesh("VenusRomaPorticoEntablature", "Marble", joints=False)
    walls = mesh("VenusRomaPorticoWall", "Stucco", joints="box")
    roof = mesh("VenusRomaPorticoRoof", "RoofTiles", joints=False)
    z0 = hp + PORT_FLOOR
    ze = z0 + PORT_H
    zt = ze + PORT_ENT
    hu = w / 2
    ends = w / 2 - 2.0
    n = int(round(2 * (ends - 2.2) / PORT_PITCH)) + 1
    step = 2 * (ends - 2.2) / (n - 1)
    us = [-(ends - 2.2) + i * step for i in range(n)]
    pav = 2.5 * step + .9                                       # the pavilion's half width, to its corner columns' edge
    pav_us = [(i - 2.5) * step for i in range(6)]
    k = PORT_ENT / 3.9
    prof = scaled(ENT_PROFILE, k)
    half = .43 * PORT_D                                         # half the upper diameter: the architrave's face
    tan = math.tan(math.radians(18.0))

    def entablature(v_row, face, u0, u1, back):
        """An entablature over a row of columns at v_row, its face towards `face` (+1 or -1 in v)."""
        p = [(back if q < 0 else q, h) for q, h in prof]
        run(ent, g, (u0, v_row + face * half), (u1, v_row + face * half), ze, p, (0, face))

    # North: floor, columns, entablature, back wall with pilasters, lean-to roof
    box(floor, g, -ends - 1.2, ends + 1.2, NORTH_ROW - 1.1, NORTH_BACK + 1.2, hp - .3, z0)
    box(floor, g, -ends - 1.2, ends + 1.2, NORTH_ROW - 1.6, NORTH_ROW - 1.1, hp - .3, hp + .3)
    for u in us:
        if abs(u) > pav:
            stand("VenusRomaPorticoColumn", g, u, NORTH_ROW, z0)
            box(ent, g, u - .45, u + .45, NORTH_BACK - .25, NORTH_BACK, z0, ze)                   # pilaster
            box(ent, g, u - .6, u + .6, NORTH_BACK - .35, NORTH_BACK, ze - 1.2, ze)                 # its capital
    for u0, u1 in ((-ends, -pav), (pav, ends)):
        entablature(NORTH_ROW, -1, u0, u1, -2 * half)
        box(ent, g, u0, u1, NORTH_BACK - .3, NORTH_BACK, ze, zt - .6)                               # architrave on the wall
        vf, vb = NORTH_ROW - half - 1.6 * k * 1.0, NORTH_BACK
        zf, zb = zt, zt + (vb - vf) * tan
        # at the east end (by the corner stairs' landings) the roof stands 3 cm past the entablature's end, and the end
        # walls 2 cm short of it: flush, their end faces flickered against each other (flick37)
        along_u(roof, g, u0, u1 + (.03 if u1 == ends else 0.0), [(vf, zf - .25), (vf, zf), (vb, zb), (vb, zb - .25)])
        rolls(roof, g, u0, u1, (vf, zf), (vb, zb), .62)
        box(ent, g, u0, u1, NORTH_ROW - half, NORTH_BACK - .3, zt - .6, zt - .3)                    # ceiling
    # The east ends of both porticoes stop 1.5 m short of the platform's east parapet, so that the corner stairs'
    # landings lead into the precinct (reference/circulation.md: estimate; the plan in OL gives the stairs but not
    # how they met the porticoes). The east end walls stand inside the porticoes' last bay, under the entablature's end.
    walk_u = hu - .5                                                    # the parapet's inner face
    box(walls, g, -ends - 1.2, ends, NORTH_BACK, NORTH_BACK + 1.2, hp - .3, zt + (NORTH_BACK - NORTH_ROW + half + 1.6 * k) * tan + .5)
    box(walls, g, -ends - 1.2, -ends, NORTH_ROW - 1.1, NORTH_BACK, z0, zt + 1.0)                    # end walls
    box(walls, g, ends - 1.2, ends - .02, NORTH_ROW - 1.1, NORTH_BACK, z0, zt + 1.0)
    run(ent, g, (-ends - 1.2, NORTH_BACK + 1.2), (ends + .02, NORTH_BACK + 1.2), zt + 2.2, CORNICE_SMALL, (0, 1))
    box(floor, g, ends + 1.2, walk_u, NORTH_ROW - 1.1, NORTH_BACK + 1.2, hp - .3, z0)              # the way past the end
    box(floor, g, ends + 1.2, walk_u, NORTH_ROW - 1.6, NORTH_ROW - 1.1, hp - .3, hp + .3)
    box(floor, g, ends, walk_u, NORTH_BACK + 1.2, NORTH_BACK + 1.6, hp - .3, hp + .3)
    # South: two rows, open, a ridged roof
    vi, vo = SOUTH_ROWS
    box(floor, g, -ends - 1.2, ends + 1.2, SOUTH_EDGE, vi + 1.1, hp - .3, z0)
    box(floor, g, -ends - 1.2, ends + 1.2, vi + 1.1, vi + 1.6, hp - .3, hp + .3)
    for u in us:
        if abs(u) > pav:
            for v in (vi, vo):
                stand("VenusRomaPorticoColumn", g, u, v, z0)
    ridge_v = (vi + vo) / 2
    for u0, u1 in ((-ends, -pav), (pav, ends)):
        entablature(vi, 1, u0, u1, -2 * half)
        entablature(vo, -1, u0, u1, -2 * half)
        box(ent, g, u0, u1, vo + half, vi - half, zt - .6, zt - .3)                                 # ceiling
        for vf in (vi + half + 1.6 * k, vo - half - 1.6 * k):
            zr = zt + abs(vf - ridge_v) * tan
            along_u(roof, g, u0, u1 + (.03 if u1 == ends else 0.0), [(vf, zt - .25), (vf, zt), (ridge_v, zr), (ridge_v, zr - .25)])
            rolls(roof, g, u0, u1, (vf, zt), (ridge_v, zr), .62)
        zr = zt + abs(vi + half + 1.6 * k - ridge_v) * tan
        along_u(roof, g, u0, u1 + (.03 if u1 == ends else 0.0), [(ridge_v + .22 * math.cos(TAU * i / 8), zr + .22 * math.sin(TAU * i / 8)) for i in range(8)])
    box(walls, g, -ends - 1.2, -ends, SOUTH_EDGE, vi + 1.1, z0, zt + 1.0)                            # end walls
    box(walls, g, ends - 1.2, ends - .02, SOUTH_EDGE, vi + 1.1, z0, zt + 1.0)
    box(floor, g, ends + 1.2, walk_u, SOUTH_EDGE, vi + 1.1, hp - .3, z0)                           # the way past the end
    box(floor, g, ends + 1.2, walk_u, vi + 1.1, vi + 1.6, hp - .3, hp + .3)
    box(floor, g, ends, walk_u, SOUTH_EDGE - .4, SOUTH_EDGE, hp - .3, hp + .3)
    par = mesh("VenusRomaParapet", "Travertine", joints="box", bevel=.02)
    for v0, v1 in ((NORTH_ROW - 1.6, NORTH_BACK + 1.6), (SOUTH_EDGE - .4, vi + 1.6)):            # higher beside the raised floors
        box(par, g, hu - .45, hu - .05, v0, v1, hp + 1.15, hp + 1.65)
    # The pavilions
    pavilion(g, ent, roof, floor, pav_us, NORTH_ROW - 1.5, -1, NORTH_BACK, hp, back_row=False)
    pavilion(g, ent, roof, floor, pav_us, vi + 1.5, 1, vo, hp, back_row=True)


def roll(m, g, u, low, high, r=.11):
    """One cover tile row (imbrex): a half round from low (v, z) up to high (v, z) at u."""
    half = [(-r * math.cos(math.pi * i / 4), r * math.sin(math.pi * i / 4)) for i in range(5)] + [(r, -.06), (-r, -.06)]
    m.sweep([[g(u + du, v, z + dz) for du, dz in half] for v, z in (low, high)])


def rolls(m, g, u0, u1, low, high, pitch, r=.11):
    """Cover tiles running down a roof from high (v, z) to low (v, z), every `pitch` metres along u."""
    n = max(1, int((u1 - u0) / pitch))
    for i in range(n):
        roll(m, g, u0 + (i + .5) * (u1 - u0) / n, low, high, r)


def pavilion(g, ent, roof, floor, us, v_front, face, v_back, hp, back_row):
    """A five-bay pavilion projecting from a portico towards the temple, with a pediment (OL; form: estimate).
    face: the direction (+1 or -1 in v) from the portico towards the temple; v_back: the back wall or outer row."""
    z0 = hp + PORT_FLOOR + .3
    ze = z0 + PAV_H
    zt = ze + PAV_ENT
    hu = abs(us[0]) + .9
    k = PAV_ENT / 3.9
    half = .43 * PAV_D
    box(floor, g, -hu - .8, hu + .8, v_front + face * 1.4, v_back, hp - .3, z0)
    box(floor, g, -hu - .8, hu + .8, v_front + face * 1.9, v_front + face * 1.4, hp - .3, z0 - .3)
    for u in us:
        stand("VenusRomaPavilionColumn", g, u, v_front, z0)
        if back_row:
            stand("VenusRomaPavilionColumn", g, u, v_back, z0)
    prof = [(-2 * half if q < 0 else q, h) for q, h in scaled(ENT_PROFILE, k)]
    fronts = [(v_front, face)] + ([(v_back, -face)] if back_row else [])
    for v, out in fronts:
        run(ent, g, (-hu, v + out * half), (hu, v + out * half), ze, prof, (0, out))
    for su in (-1, 1):                                       # the returns along the sides
        box(ent, g, su * (hu - 1.0), su * hu, v_front, v_back, ze, zt)
    box(ent, g, -hu, hu, v_front, v_back, zt - .6, zt - .3)
    # gable roof, ridge across the portico, pediment facing the temple (and the outside, if open there)
    rise = (hu + .6) * math.tan(math.radians(15.0))
    reach = half + 1.5 * k
    v0, v1 = sorted((v_front + face * reach, v_back - face * reach if back_row else v_back))
    n = int((v1 - v0) / .62)
    for su in (-1, 1):
        along_v(roof, g, v0, v1, [(su * (hu + .6), zt - .25), (su * (hu + .6), zt), (0, zt + rise), (0, zt + rise - .25)])
        for i in range(n):
            v = v0 + (i + .5) * (v1 - v0) / n
            half_round = [(-.11 * math.cos(math.pi * j / 4), .11 * math.sin(math.pi * j / 4)) for j in range(5)] + [(.11, -.06), (-.11, -.06)]
            roof.sweep([[g(u, v + dv, z + dz) for dv, dz in half_round] for u, z in ((su * (hu + .6), zt), (0, zt + rise))])
    along_v(roof, g, v0 - .2, v1 + .2, [(.22 * math.cos(TAU * i / 8), zt + rise + .22 * math.sin(TAU * i / 8)) for i in range(8)])
    for v, out in fronts:
        vf = v + out * reach
        tri = [(-(hu - .3), zt), (hu - .3, zt), (0, zt + rise - .5)]
        along_v(ent, g, vf - out * 1.0, vf - out * .4, tri)                                        # tympanum
        for su in (-1, 1):                                                                          # raking cornice
            ent.sweep([[g(u, vf - out * .4 + out * (p - .2) * .8, z + h * .6 - .45) for p, h in RAKE_PROFILE]
                       for u, z in ((su * (hu + .6), zt), (0, zt + rise))])


def temple(g, d, hp):
    """Hadrian's double temple (OL, WP): a crepis of seven steps all round, ten columns on the fronts and twenty-two
    on the flanks, pseudodipteral, two cellae back to back with straight ends (the apses are Maxentius's), each
    with a tetrastyle pronaos in antis; entablature with dentils and modillions, pediments with sculpture,
    acroteria, a roof of gilded bronze tiles."""
    tw, td, th = d["temple"]
    z0 = hp
    zs = z0 + STEPS * RISE                                   # stylobate top
    col_h = th - STEPS * RISE - ENT                          # 18.86 m with th = 25: ten diameters
    ze = zs + col_h
    zt = ze + ENT                                            # cornice top: hp + th
    su_, sv_ = tw / 2 - (STEPS - 1) * TREAD, td / 2 - (STEPS - 1) * TREAD     # stylobate half sizes
    cu, cv = su_ - AXIS_IN, sv_ - AXIS_IN                    # column axes
    pf, ps = 2 * cv / (N_FRONT - 1), 2 * cu / (N_SIDE - 1)
    face = .43 * COL_D                                       # the architrave's face, over the upper shaft
    au, av = cu + face, cv + face

    crepis = mesh("VenusRomaCrepis", "Marble", joints="box", bevel=.02)
    for i in range(STEPS):
        box(crepis, g, -tw / 2 + i * TREAD, tw / 2 - i * TREAD, -td / 2 + i * TREAD, td / 2 - i * TREAD, z0 - .3 if i == 0 else z0 + i * RISE - .05, z0 + (i + 1) * RISE)

    temple_column("VenusRomaColumn", col_h, COL_D)
    for i in range(N_FRONT):
        for e in (-1, 1):
            stand("VenusRomaColumn", g, e * cu, -cv + i * pf, zs)
    for i in range(1, N_SIDE - 1):
        for e in (-1, 1):
            stand("VenusRomaColumn", g, -cu + i * ps, e * cv, zs)
    for e in (-1, 1):                                        # the pronaos, four columns in antis
        for v in (-1.5 * pf, -.5 * pf, .5 * pf, 1.5 * pf):
            stand("VenusRomaColumn", g, e * PRONAOS_U, v, zs)

    # Cella walls: the long walls run on as the antae; the front walls with their doors; the dividing wall
    cella = mesh("VenusRomaCella", "Marble", joints="box", bevel=.02)
    hi, ho = CELLA_IN / 2, CELLA_IN / 2 + CELLA_WALL
    fi = CELLA_IN + CELLA_WALL / 2                            # inner face of the front wall, from the centre
    for sv in (-1, 1):
        box(cella, g, -ANTA_U, ANTA_U, sv * hi, sv * ho, zs, zt - .4)
    for su in (-1, 1):
        a, b = su * fi, su * (fi + CELLA_WALL)
        box(cella, g, a, b, -hi, -DOOR_W / 2, zs, zt - .4)
        box(cella, g, a, b, DOOR_W / 2, hi, zs, zt - .4)
        box(cella, g, a, b, -DOOR_W / 2, DOOR_W / 2, zs + DOOR_H, zt - .4)
    box(cella, g, -CELLA_WALL / 2, CELLA_WALL / 2, -hi, hi, zs, zt - .4)
    trim = mesh("VenusRomaCellaTrim", "Marble", joints=False)
    for su in (-1, 1):
        for sv in (-1, 1):                                   # anta bases and capitals
            box(trim, g, su * (ANTA_U - 2.0), su * (ANTA_U + .15), sv * (hi - .15), sv * (ho + .15), zs, zs + .9)
            box(trim, g, su * (ANTA_U - 2.0), su * (ANTA_U + .2), sv * (hi - .2), sv * (ho + .2), ze - 1.6, ze)
        x = su * (fi + CELLA_WALL)                           # the door frame
        box(trim, g, x, x + su * .3, -DOOR_W / 2 - 1.0, -DOOR_W / 2, zs, zs + DOOR_H + 1.0)
        box(trim, g, x, x + su * .3, DOOR_W / 2, DOOR_W / 2 + 1.0, zs, zs + DOOR_H + 1.0)
        box(trim, g, x, x + su * .3, -DOOR_W / 2 - 1.0, DOOR_W / 2 + 1.0, zs + DOOR_H, zs + DOOR_H + 1.0)
        box(trim, g, x, x + su * .55, -DOOR_W / 2 - 1.6, DOOR_W / 2 + 1.6, zs + DOOR_H + 1.0, zs + DOOR_H + 1.6)
    for sv in (-1, 1):                                       # a cornice along the top of the long walls
        run(trim, g, (-ANTA_U, sv * ho), (ANTA_U, sv * ho), ze - .5, [(-.3, 0), (.1, 0), (.25, .25), (.4, .5), (-.3, .5)], (0, sv))
    # the bronze doors stand closed in the doorway (user, 2026-12-22: the cellae stay shut; the pronaos, the corner
    # stairs and the porticoes stay open to the visitor; reference/circulation.md)
    doors = mesh("VenusRomaDoors", "Bronze", joints=False)
    for su in (-1, 1):
        x = su * (fi + .6)
        box(doors, g, x, x + su * .25, -DOOR_W / 2, DOOR_W / 2, zs, zs + DOOR_H)
        for vv in (-1, 1):
            for j in range(4):
                v0 = vv * .4
                v1 = vv * (DOOR_W / 2 - .4)
                za = zs + .8 + j * (DOOR_H - 1.2) / 4
                box(doors, g, x + su * .25, x + su * .33, v0, v1, za, za + (DOOR_H - 1.2) / 4 - .5)

    # Entablature all round, the beams over the pronaos, the ceiling, dentils and modillions
    ent = mesh("VenusRomaEntablature", "Marble", joints=False)
    prof = [(-2 * face if p < 0 else p, h) for p, h in ENT_PROFILE]
    ring_round(ent, g, au, av, ze, prof)
    corners = [(au, av), (-au, av), (-au, -av), (au, -av)]
    for (a0, b0), (a1, b1) in zip(corners, corners[1:] + corners[:1]):
        nu = (b1 - b0) / math.hypot(a1 - a0, b1 - b0)
        nv = -(a1 - a0) / math.hypot(a1 - a0, b1 - b0)
        nu, nv = (nu, nv) if nu * (a0 + a1) + nv * (b0 + b1) > 0 else (-nu, -nv)
        teeth(ent, g, (a0, b0), (a1, b1), (nu, nv), ze, DENTIL, 0.0)
        teeth(ent, g, (a0, b0), (a1, b1), (nu, nv), ze, MODILLION, 0.0)
    for su in (-1, 1):
        box(ent, g, su * (PRONAOS_U - face), su * (PRONAOS_U + face), -ho, ho, ze, zt - .4)
    box(ent, g, -(au - 2 * face), au - 2 * face, -(av - 2 * face), av - 2 * face, zt - .45, zt - .05)
    # the ambulatory's ceiling, seen from below between the columns: a beam from each column to the cella, a beam
    # along the middle, coffers between (estimate)
    beam = .7
    inner_u, inner_v = au - 2 * face, av - 2 * face
    for i in range(1, N_SIDE - 1):
        u = -cu + i * ps
        for sv in (-1, 1):
            box(ent, g, u - .4, u + .4, sv * ho, sv * inner_v, zt - .45 - beam, zt - .45)
    for i in range(N_FRONT):
        v = -cv + i * pf
        for su in (-1, 1):
            box(ent, g, su * (ANTA_U + .2), su * inner_u, v - .4, v + .4, zt - .45 - beam, zt - .45)
    for sv in (-1, 1):
        mid = sv * (ho + inner_v) / 2
        box(ent, g, -inner_u, inner_u, mid - .3, mid + .3, zt - .45 - beam * .7, zt - .45)
    for su in (-1, 1):
        mid = su * (ANTA_U + .2 + inner_u) / 2
        box(ent, g, mid - .3, mid + .3, -inner_v, inner_v, zt - .45 - beam * .7, zt - .45)

    # Pediments and roof
    hv = av + 1.52                                           # the cornice's outer edge
    rise = hv * math.tan(PITCH)
    ut = au + .05                                            # the tympanum's face, just behind the frieze

    def slope(v):
        return zt + rise * (1 - abs(v) / hv)

    vb = hv * (1 - .85 / rise)
    for su in (-1, 1):
        along_u(ent, g, su * (ut - 1.0), su * ut, [(-vb, zt), (vb, zt), (0, zt + rise - .85)])           # tympanum
        for sv in (-1, 1):                                                                              # raking cornice
            ent.sweep([[g(su * (ut + p), v, slope(v) - .85 + h) for p, h in RAKE_PROFILE] for v in (sv * hv, 0.0)])
            n = int(hv / .95)
            for i in range(n):                                                                          # its modillions
                v = sv * (i + .5) * hv / n
                box(ent, g, su * (ut + .3), su * (ut + 1.05), v - .17, v + .17, slope(v) - 1.05, slope(v) - .62)
    roof_gilded(g, ut, hv, rise, zt)
    pediment_sculpture(g, ut, hv, rise, zt)


def roof_gilded(g, ut, hv, rise, zt):
    """The roof of gilded bronze tiles (WP): flat tiles in courses that step down the slope, a cover-tile roll over
    every joint, a ridge roll, antefixes along both eaves. One mesh, material Gilded."""
    roof = mesh("VenusRomaRoof", "Gilded", joints=False)
    length = math.hypot(hv, rise)
    courses = int(length / .92)
    for sv in (-1, 1):
        for i in range(courses):
            s0, s1 = i / courses, (i + 1) / courses                 # from the eave (0) to the ridge (1)
            va, vb = sv * hv * (1 - s0), sv * hv * (1 - s1)
            za, zb = zt + rise * s0, zt + rise * s1
            along_u(roof, g, -ut, ut, [(va, za - .14), (va, za + .05), (vb, zb), (vb, zb - .14)])
        n = int(2 * ut / .62)
        for i in range(n):
            u = -ut + (i + .5) * 2 * ut / n
            roll(roof, g, u, (sv * hv, zt + .03), (0.0, zt + rise + .03), .12)
            outline = [(u - .2, zt - .1), (u + .2, zt - .1), (u + .16, zt + .25), (u, zt + .5), (u - .16, zt + .25)]
            m = [(a, b) for a, b in outline]
            roof.prism([g(a, sv * (hv + .02), b) for a, b in m], [g(a, sv * (hv - .08), b) for a, b in m])     # antefix
    along_u(roof, g, -ut - .2, ut + .2, [(.32 * math.cos(TAU * i / 10), zt + rise + .05 + .32 * math.sin(TAU * i / 10)) for i in range(10)])


def pediment_sculpture(g, ut, hv, rise, zt):
    """Proxy figures in both tympana (no source describes them): an enthroned goddess in the middle, Venus in the
    east and Roma in the west as on the coins (OL), standing and seated figures diminishing towards the corners,
    reclining ones at the ends. Gilded acroteria: a standing figure at each apex, Victories at the corners."""
    fig = mesh("VenusRomaPedimentFigures", "Marble", joints=False)
    acro = mesh("VenusRomaAcroteria", "Gilded", joints=False)
    clear = rise - .85                                     # the tympanum's height in the middle
    for su in (-1, 1):
        u = su * (ut + .55)

        def room(v):
            return clear * (1 - abs(v) / (hv * (1 - .85 / rise)))

        figure(fig, g, u, 0.0, zt, .88 * clear, "seat", su)
        for sv in (-1, 1):
            for vv, kind in ((2.9, "stand"), (5.3, "stand"), (7.7, "stand"), (10.1, "stand"), (12.6, "seat"), (15.1, "seat")):
                h = room(vv + .7) * .92
                figure(fig, g, u, sv * vv, zt, h, kind, su)
            figure(fig, g, u, sv * 18.3, zt, room(19.8) * 1.15, "lie", su)
        box(acro, g, su * (ut + .1), su * (ut + 1.1), -.6, .6, zt + rise - .1, zt + rise + .45)
        figure(acro, g, su * (ut + .6), 0.0, zt + rise + .45, 2.0, "stand", su)
        for sv in (-1, 1):
            box(acro, g, su * (ut + .1), su * (ut + 1.1), sv * (hv - 1.2), sv * (hv - .2), zt - .1, zt + .4)
            figure(acro, g, su * (ut + .6), sv * (hv - .7), zt + .4, 1.9, "wing", su)


# ==========================================================================
# Ruin: the site today
# ==========================================================================

def ruin(g, f, d):
    w, dp, hp = d["width"], d["depth"], d["platform"]
    rng = random.Random(135)
    platform_ruin(g, w, dp, hp, rng)
    z1 = hp + TERRACE
    terrace(g, d, hp, z1)
    apses(g, z1, rng)
    roma_cella(g, z1, rng)
    venus_remains(g, z1, rng)
    columns_ruin(g, hp, rng)
    fragments(g, d, hp, z1, rng)
    convent(g, hp)
    church(f, d, hp)
    grounds(g, d, hp, z1, rng)


# --------------------------------------------------------------------------
# The brick facing of the big faces, built as a skin with its holes and losses left open
# --------------------------------------------------------------------------

TOPS = []            # (x, y, z) along the broken wall tops, for the plants that grow there
FACING = .25         # the skin stands this far out of the wall's core face: the depth of holes and losses


def on_face(g, axis, s, c, z):
    return g(s, c, z) if axis == "u" else g(c, s, z)


def sheet(m, g, axis, ring, ca, cb):
    """A thin solid of the outline `ring` of (along, height) points in the face plane, from ca to cb across."""
    m.prism([on_face(g, axis, s, ca, z) for s, z in ring], [on_face(g, axis, s, cb, z) for s, z in ring])


def blob(rng, sc, zc, w, h, lo, hi, z_lo, n=18):
    ring = []
    for i in range(n):
        a = TAU * i / n
        r = rng.uniform(.72, 1.15)
        ring.append((min(hi, max(lo, sc + math.cos(a) * w / 2 * r)), max(z_lo, zc + math.sin(a) * h / 2 * r)))
    return ring


def crossings(ring, z):
    """The stretches along the face where the outline `ring` covers height z (even-odd)."""
    xs = []
    for (s0, z0), (s1, z1) in zip(ring, ring[1:] + ring[:1]):
        if (z0 <= z) != (z1 <= z):
            xs.append(s0 + (z - z0) / (z1 - z0) * (s1 - s0))
    xs.sort()
    return [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2)]


def subtract(spans, cuts):
    out = []
    for a, b in spans:
        pieces = [(a, b)]
        for c0, c1 in cuts:
            nxt = []
            for p, q in pieces:
                if c1 <= p or c0 >= q:
                    nxt.append((p, q))
                    continue
                if c0 > p:
                    nxt.append((p, c0))
                if c1 < q:
                    nxt.append((c1, q))
            pieces = nxt
        out += [(p, q) for p, q in pieces if q - p > .05]
    return out


def face_detail(g, axis, s0, s1, c, out, z0, top, rng, z_from=None, losses=True, cap=0.0, scars_at=(), niches=()):
    """What reads on a big brick face (PHOTO), built as a skin of facing FACING proud of the face, from z_from (or
    z0) up to top(s) + cap: rows of putlog holes every 1.3 m up and 1.6 m along, staggered, open through the skin
    and dark at the back; the bonding courses of tiles every 1.3 m, a little redder; ragged patches where the facing
    has fallen and the rough concrete core shows; the scars of robbed pilasters (scars_at: along the face) and
    round-headed niches ((along, sill, width, height)). out: the face looks towards +c (1) or -c (-1)."""
    skin = mesh("VenusRomaRuinFacing", "Latericium", joints=False)
    courses = mesh("VenusRomaRuinCourses", "Brick", joints="box")
    plates = mesh("VenusRomaRuinHoles", "Window", joints=False)
    core = mesh("VenusRomaRuinCoreFace", "Concrete", joints=False, rough=.03, grain=.9)
    lo, hi = min(s0, s1) + .3, max(s0, s1) - .3
    if hi - lo < 1.0:
        return
    zb = z_from if z_from is not None else z0
    cf = c + out * FACING

    def tp(q):
        return top(q) + cap
    z_hi = max(tp(lo + (hi - lo) * k / 8) for k in range(9))
    gaps = []                                       # outlines left open in the skin, and whether the core shows
    if losses and hi - lo > 4.0:
        for _ in range(max(1, int((hi - lo) / 8.0 * rng.uniform(.7, 1.3)))):
            sc = rng.uniform(lo + 1.5, hi - 1.5)
            if tp(sc) - zb < 3.0:
                continue
            w, h = rng.uniform(1.8, min(7.0, (hi - lo) * .35)), rng.uniform(1.6, min(7.0, (tp(sc) - zb) * .6))
            gaps.append((blob(rng, sc, rng.uniform(zb + .5 + h * .5, tp(sc) - h * .15), w, h, lo - 1, hi + 1, zb - 1), True))
    for sc in scars_at:
        zt = tp(sc) - rng.uniform(.3, 2.0)
        if zt - zb > 4.0:
            gaps.append(([(sc - .9, zb + .6), (sc + .9, zb + .6), (sc + .9 + rng.uniform(-.1, .1), zt), (sc - .9, zt + rng.uniform(-.6, .3))], True))
    for sc, sill, wd, ht in niches:
        r = wd / 2
        gaps.append(([(sc - r, sill), (sc + r, sill)] + [(sc + r * math.cos(math.pi * i / 10), sill + ht - r + r * math.sin(math.pi * i / 10)) for i in range(11)], False))
    for ring, shows in gaps:
        if shows:
            sheet(core, g, axis, [(q, min(z, tp(q) + .3)) for q, z in ring], c - out * .02, c + out * .04)
    # the rows: hole bands, course bands and the plain bands between, split so that broken edges step finely
    bands, holes = [], {}
    z = zb + 1.1
    row = 0
    marks = [zb]
    while z < z_hi - .3:
        marks += [z - .55, z - .41, z, z + .24]
        s = lo + (.8 if row % 2 else 0.0) + rng.uniform(-.1, .1)
        hs = []
        while s < hi - .2:
            if s > lo + .2 and z + .3 < tp(s) and rng.random() > .22:
                hs.append(s + rng.uniform(-.15, .15))
            s += 1.6
        holes[round(z, 3)] = hs
        z += 1.3
        row += 1
    marks = sorted(set(m for m in marks if zb <= m < z_hi)) + [z_hi]
    for za, zc in zip(marks, marks[1:]):
        k = max(1, int(math.ceil((zc - za) / .4)))
        for i in range(k):
            bands.append((za + (zc - za) * i / k, za + (zc - za) * (i + 1) / k))
    for za, zc in bands:
        zm = (za + zc) / 2
        cuts = [iv for ring, _ in gaps for iv in crossings(ring, zm)]
        hole_row = next((hz for hz in holes if hz - .001 <= za and zc <= hz + .241), None)
        if hole_row is not None:
            cuts += [(q - .13, q + .13) for q in holes[hole_row]]
        is_course = any(abs(za - (hz - .55)) < .002 for hz in holes)
        for a, b in subtract([(lo, hi)], cuts):
            n = max(1, int(math.ceil((b - a) / 1.3)))
            for j in range(n):
                p, q = a + (b - a) * j / n, a + (b - a) * (j + 1) / n
                t = min(tp(p), tp(q), tp((p + q) / 2))
                if t <= za + .05:
                    continue
                zt = min(zc, t)
                if axis == "u":
                    box(skin, g, p, q, c, cf, za, zt)
                    if is_course:
                        box(courses, g, p, q, cf, cf + out * .015, za, zt)
                else:
                    box(skin, g, c, cf, p, q, za, zt)
                    if is_course:
                        box(courses, g, cf, cf + out * .015, p, q, za, zt)
    for hz, hs in holes.items():                     # the backs of the holes, in shadow
        for q in hs:
            if not any(lo_ <= q <= hi_ for ring, _ in gaps for lo_, hi_ in crossings(ring, hz + .12)):
                sheet(plates, g, axis, [(q - .13, hz), (q + .13, hz), (q + .13, hz + .24), (q - .13, hz + .24)], c, c + out * .02)


def broken_line(tops, n, rng, jitter):
    """n + 1 heights along a broken wall: through `tops`, with notches and humps of up to `jitter` and now and then
    a deeper bite, the ends kept at their given heights."""
    hs = []
    for i in range(n + 1):
        t = i / n * (len(tops) - 1)
        j = min(int(t), len(tops) - 2)
        z = tops[j] + (tops[j + 1] - tops[j]) * (t - j)
        if 0 < i < n:
            z += rng.uniform(-jitter, jitter) - (rng.uniform(.4, 1.6) * max(jitter, .3) if rng.random() < .18 else 0.0)
        hs.append(z)
    return hs


def wall_piece(m, g, axis, a, b, c0, c1, za0, zb0, za1, zb1):
    """A block from a to b along `axis`, c0..c1 across, its foot at za0 (at a) and zb0 (at b), its top at za1, zb1."""
    if axis == "u":
        q = [(a, c0), (b, c0), (b, c1), (a, c1)]
    else:
        q = [(c0, a), (c0, b), (c1, b), (c1, a)]
    at_a = (True, False, False, True)
    m.prism([g(u, v, za0 if k else zb0) for (u, v), k in zip(q, at_a)], [g(u, v, za1 if k else zb1) for (u, v), k in zip(q, at_a)])


def ragged(m, g, axis, s0, s1, c0, c1, z0, tops, rng, jitter=.0, faces=(), step=1.3):
    """A wall from s0 to s1 along `axis`, c0..c1 across, broken off along a line through `tops` (PHOTO): the brick
    facing stops a metre or two below the break, unevenly, and the concrete core stands above it, its rubble
    left rough. faces: the sides (c0 and/or c1) that get putlog holes and bonding courses (face_detail)."""
    n = max(2, int(abs(s1 - s0) / step))
    hs = broken_line(tops, n, rng, jitter)
    thick = abs(c1 - c0)
    core = mesh("VenusRomaRuinRubble", "Concrete", joints=False, rough=.14, grain=.7) if thick > .9 else None
    loss = [0.0] + [rng.uniform(.5, 2.4) if core else 0.0 for _ in range(n - 1)] + [0.0]
    inset = min(.35, thick * .25) * (1 if c1 > c0 else -1)
    for i in range(n):
        a, b = s0 + (s1 - s0) * i / n, s0 + (s1 - s0) * (i + 1) / n
        fa, fb = max(z0 + .3, hs[i] - loss[i]), max(z0 + .3, hs[i + 1] - loss[i + 1])
        wall_piece(m, g, axis, a, b, c0, c1, z0, z0, fa, fb)
        if core:
            wall_piece(core, g, axis, a, b, c0 + inset, c1 - inset, fa - .25, fb - .25, max(fa, hs[i]), max(fb, hs[i + 1]))
        if thick > .9:
            TOPS.append(on_face(g, axis, (a + b) / 2, (c0 + c1) / 2, max(fa, hs[i], hs[i + 1]) if core else (hs[i] + hs[i + 1]) / 2))
    fac = [h - l for h, l in zip(hs, loss)]

    def top(s):
        return fac[min(n, max(0, int(round((s - s0) / (s1 - s0) * n))))] - .4
    for c in faces:
        face_detail(g, axis, s0, s1, c, 1 if c == max(c0, c1) else -1, z0, top, rng, cap=.35)
    return hs


def platform_ruin(g, w, dp, hp, rng):
    """The platform today (PHOTO): brick-faced walls, the east face towards the Colosseum with arched chambers and a
    modern double stair, the south face a brick podium wall above a lower terrace, opus caementicium showing where
    the facing has gone; a lawn on top."""
    hu, hv = w / 2, dp / 2
    p = mesh("VenusRomaRuinPlatform", "Latericium", joints=False, bevel=.03)
    south = SOUTH_EDGE                                      # the podium wall the re-erected columns stand on (OSM)
    box(p, g, -hu, hu - 2.0, south, hv, -1.5, hp - .3)
    box(p, g, -hu, hu, -hv, south, -1.5, hp - 3.7)          # the lower terrace in front of it
    lawn = mesh("VenusRomaLawn", "TerrainRuin", joints=False)       # the ground's material: its map, noise, paths
    fill = mesh("VenusRomaEarth", "Concrete", joints=False)
    # the lawn stops at the inner face of the north wall (ragged(), below), whose brick top is level with it: run
    # on under that top it lay in the same plane as the brick and the two flickered from the air
    box(lawn, g, -hu, hu - .3, south + .4, hv - 1.0, hp - .06, hp)
    box(fill, g, -hu + .05, hu - .35, south + .45, hv - 1.0, hp - .3, hp - .06)
    box(lawn, g, hu - 2.0, hu - .3, hv - 1.0, hv - .3, hp - .06, hp)       # the corner east of the wall's end
    box(fill, g, hu - 2.0, hu - .35, hv - 1.0, hv - .35, hp - .3, hp - .06)
    box(lawn, g, -hu, hu - .3, -hv + .3, south, hp - 3.56, hp - 3.5)
    box(fill, g, -hu + .05, hu - .35, -hv + .35, south - .05, hp - 3.7, hp - 3.56)
    band = mesh("VenusRomaRuinBands", "TravertineOld", joints="box")
    box(band, g, -hu, hu - .3, south - .2, south + .5, hp - .35, hp + .08)                       # capping of the podium wall
    # the east face: arched chambers in the north half, in the south half the facing gone in places
    dark = mesh("VenusRomaRuinOpenings", "Window", joints=False)
    pitch, first = 6.5, 11.0
    for i in range(6):
        v = first + i * pitch
        wall(p, Bay(g, (hu - 2.0, v), "v", 1, pitch), 0.0, 2.0, -1.5, hp - .3, 3.4, crown=5.2)
        box(dark, g, hu - 2.05, hu - 1.95, v - 1.7, v + 1.7, -.2, 5.2)
    box(p, g, hu - 2.0, hu, south, first - pitch / 2, -1.5, hp - .3)
    box(p, g, hu - 2.0, hu, first + 5.5 * pitch, hv, -1.5, hp - .3)
    core = mesh("VenusRomaRuinCore", "Concrete", joints=False, rough=.16, grain=1.0)
    for v0, v1, z1, out in ((-44.0, -36.0, hp - .6, 1.2), (-33.0, -24.0, hp - 2.5, 1.6), (-21.0, -12.0, hp - .2, .9), (-9.0, -3.0, hp - 3.5, 1.4)):
        box(core, g, hu - 1.0, hu + out, v0, v1, -1.0, z1)
    for i in range(6):                                      # lumps of the old substructure on the lower terrace
        u = -40.0 + i * 18.0 + rng.uniform(-4, 4)
        rubble = mesh("VenusRomaRuinRubble", "Concrete", joints=False, rough=.14, grain=.7)
        L = rng.uniform(3, 7)
        za, zb = hp - 3.8 + rng.uniform(.6, 3.0), hp - 3.8 + rng.uniform(.4, 2.4)
        wall_piece(rubble, g, "u", u, u + L / 2, -hv + .5 + rng.uniform(0, 1), south - .2 - rng.uniform(0, 1.5), hp - 3.9, hp - 3.9, za * .5 + zb * .5 + .4, za)
        wall_piece(rubble, g, "u", u + L / 2, u + L, -hv + .5 + rng.uniform(0, 1), south - .2 - rng.uniform(0, 1.5), hp - 3.9, hp - 3.9, za, zb)
    # the modern stair up the east face: two flights with a landing, steel railings
    st = mesh("VenusRomaStairs", "TravertineOld", joints="box")
    rail = mesh("VenusRomaRailings", "Steel", joints=False)
    u0, u1 = hu, hu + 2.6
    rise = hp / 2
    box(st, g, u0, u1, 10.0, 13.0, -1.0, hp)
    flight(st, g, "v", 22.0, 13.0, u0, u1, rise, hp, 14, -1.0)
    box(st, g, u0, u1, 22.0, 25.0, -1.0, rise)
    flight(st, g, "v", 34.0, 25.0, u0, u1, 0.0, rise, 14, -1.0)
    line = [(34.0, 1.0), (25.0, rise + 1.0), (22.0, rise + 1.0), (13.0, hp + 1.0), (10.0, hp + 1.0)]
    rail.tube([g(u1 - .05, v, z) for v, z in line], .03, 6)
    rail.tube([g(u1 - .05, v, z - .5) for v, z in line], .02, 6)
    for v, z in line:
        rail.tube([g(u1 - .05, v, z - 1.0), g(u1 - .05, v, z)], .025, 6)
    # the north face along Via dei Fori Imperiali: plain brick, broken along its top in places
    # (the core never lower than 5 cm above the brick's top, which is the lawn's level: equal, they flickered too)
    ragged(p, g, "u", -hu, hu - 2.0, hv - 1.0, hv, hp - .3, [hp + .05, hp + .2, hp + .05, hp + .5, hp + .05], rng)
    # the south faces, the podium wall and the lower terrace's front: putlog holes, tile courses, facing lost in patches
    P = "VenusRomaRuinPlatform"
    face_detail(g, "u", -hu + 1.0, hu - 3.0, south, -1, hp - 3.7, lambda q: hp - .35, rng)
    face_detail(g, "u", -hu + 1.0, hu - 1.0, -hv, -1, -.6, lambda q: hp - 3.7, rng)
    face_detail(g, "u", -hu + 1.0, hu - 3.0, hv, 1, -.6, lambda q: hp - .3, rng)


def terrace(g, d, hp, z1):
    """The temple's footprint, a grassed terrace edged by what is left of the crepis; clipped hedges where the
    columns stood (OSM maps them as 2 x 2 m blocks in two rows along each side)."""
    tw, td, _ = d["temple"]
    su_, sv_ = tw / 2 - (STEPS - 1) * TREAD, td / 2 - (STEPS - 1) * TREAD
    lawn = mesh("VenusRomaLawn", "TerrainRuin", joints=False)
    box(lawn, g, -su_, su_, -sv_, sv_, z1 - .06, z1)
    box(mesh("VenusRomaEarth", "Concrete", joints=False), g, -su_ + .05, su_ - .05, -sv_ + .05, sv_ - .05, hp - .1, z1 - .06)
    crepis(g, su_, sv_, hp, z1, random.Random(141))
    hedge_mesh()
    cu, cv = su_ - AXIS_IN, sv_ - AXIS_IN
    pf, ps = 2 * cv / (N_FRONT - 1), 2 * cu / (N_SIDE - 1)
    spots = [(e * cu, -cv + i * pf) for i in range(N_FRONT) for e in (-1, 1)]
    spots += [(-cu + i * ps, e * cv) for i in range(1, N_SIDE - 1) for e in (-1, 1)]
    ci, vi = cu - 5.0, cv - 5.0                              # the inner row, 5 m inside (OSM)
    spots += [(e * ci, -vi + i * 2 * vi / 7) for i in range(8) for e in (-1, 1)]
    spots += [(-ci + i * 2 * ci / 18, e * vi) for i in range(1, 18) for e in (-1, 1)]
    u0, u1, v0, v1 = CONVENT
    for u, v in spots:
        if u0 - 2 < u < u1 + 2 and v > v0 - 2:              # under the convent
            continue
        if abs(u) < APSE_CHORD + 1.0 and abs(v) < WALL_OUT + 1.0:
            continue
        hedge(g, u, v, z1 - .05, g.yaw + random.Random(int(u * 7 + v * 13)).choice((0, 90, 180, 270)),
              round(random.Random(int(u * 3 - v * 5)).uniform(.9, 1.08), 3))


def hedge_mesh():
    """The clipped box hedges (OSM, PHOTO), shared: one block 2 x 2 x 0.95 m where a column stood, and a 2 m length
    of the hedges that line the walks. Each is a dark core inside a skin of small-leaved sprig cards (the trees'
    atlas, blender/trees.py) on a rounded box, the clipped top a little uneven."""
    if "VenusRomaHedge" in kit.OBJECTS:
        return
    import trees as T
    for name, (L, W, H, n, seed) in (("VenusRomaHedge", (2.0, 2.0, .95, 520, 5)), ("VenusRomaHedgeRun", (2.1, 1.1, 1.05, 330, 9))):
        rng = random.Random(seed)
        core = mesh(name, "FoliageDark", joints=False, shared=True, rough=.06, grain=.3, bevel=.15)
        core.box(kit.local, -L / 2 + .08, L / 2 - .08, -W / 2 + .08, W / 2 - .08, 0.0, H - .07)
        t = T.Tree()
        c, r = Vector((0, 0, H * .5)), Vector((L / 2, W / 2, H / 2))
        k = 6.0                                             # the box's roundness: a superellipsoid
        for _ in range(n):
            while True:
                d = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
                if d.z > -.25:
                    break
            q = Vector([math.copysign(abs(d[i]) ** (2 / k), d[i]) for i in range(3)])
            lump = 1 + .05 * noise.noise((q.x * 2.1 + seed, q.y * 2.1, q.z * 2.1))
            p = c + Vector((q.x * r.x, q.y * r.y, q.z * r.z)) * lump
            nrm = Vector([math.copysign(abs(q[i]) ** (k - 1), q[i]) / r[i] for i in range(3)]).normalized()
            along = (nrm + Vector((rng.gauss(0, .45), rng.gauss(0, .45), rng.gauss(0, .45) + .25))).normalized()
            size = rng.uniform(.26, .36)
            t.card(p - along * size * .55, along, size, size, "holm", c, r * 1.1, face=nrm, roll=1.0, rng=rng)
        T.own(name + "Leaves", "Leaves", T.cards_mesh(t.cards))


def hedge(g, u, v, z, yaw, scale=1.0, kind="VenusRomaHedge"):
    for part in (kind, kind + "Leaves"):
        place(part, g(u, v, z), yaw, scale)


def hedge_run(g, a, b, z, rng):
    """A clipped hedge from a to b (u, v), in 2 m lengths."""
    hedge_mesh()
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    n = max(1, int(math.ceil(L / 1.9)))
    yaw = g.yaw + math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    for i in range(n):
        t = (i + .5) / n
        hedge(g, a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, z - .04, yaw + rng.choice((0, 180)), round(rng.uniform(.95, 1.05), 3), "VenusRomaHedgeRun")


def crepis(g, hu, hv, hp, z1, rng):
    """What is left of the temple's seven steps (OL) round the grassed footprint: the three lowest courses of
    travertine blocks, laid in lengths, many lost or sunk, the rest worn (PHOTO: estimate)."""
    m = mesh("VenusRomaCrepis", "TravertineOld", joints=False, bevel=.03, rough=.025, grain=1.4)
    rise = (z1 - hp + .25) / 3
    for k in range(3):                              # k = 0 the lowest, outermost course
        out = (2 - k) * .55 + .1
        za, zb = hp - .25 + k * rise, hp - .25 + (k + 1) * rise
        for side, (a0, a1, c, axis) in enumerate(((-hu - out, hu + out, -hv - out, "u"), (-hu - out, hu + out, hv + out, "u"),
                                                  (-hv - out, hv + out, -hu - out, "v"), (-hv - out, hv + out, hu + out, "v"))):
            sgn = 1 if side % 2 else -1
            s = a0
            while s < a1 - .2:
                L = min(rng.uniform(1.1, 2.2), a1 - s)
                gone = rng.random() < (.10, .22, .38)[k]
                if not gone:
                    sink = rng.uniform(0, .08) + (rng.uniform(.05, .2) if rng.random() < .15 else 0.0)
                    gap = rng.uniform(.01, .05)
                    d0, d1 = sorted((c, c - sgn * (.55 + .4)))
                    if axis == "u":
                        box(m, g, s + gap, s + L - gap, d0, d1, za - .3, zb - sink)
                    else:
                        box(m, g, d0, d1, s + gap, s + L - gap, za - .3, zb - sink)
                s += L


def apse(m, ribs, band, g, uc, s, z0, rng):
    """A Maxentian apse opening towards s (+1: east, Venus; -1: west, Roma), its chord on u = uc, half-domed with
    lozenge coffers (PHOTO), in a block that reaches back to u = 0 and across +-BLOCK_V. Below the springing the
    block is cut into wedges round the apse; above it into cells following the half-dome; above the crown, solid."""
    R, hv = APSE_R, BLOCK_V
    zs = z0 + APSE_SPRING
    back = abs(uc)
    corner = math.atan2(back, hv)
    angles = sorted(set([math.pi * i / 16 for i in range(17)] + [corner, math.pi - corner]))

    def out(a):
        """Where the ray from the apse's centre at azimuth a leaves the block (u, v)."""
        su, cv = math.sin(a), math.cos(a)
        t = min(back / su if su > 1e-6 else 1e9, hv / abs(cv) if abs(cv) > 1e-6 else 1e9)
        return uc - s * t * su, -t * cv

    def inner(a, r=R):
        return uc - s * r * math.sin(a), -r * math.cos(a)

    for a0, a1 in zip(angles, angles[1:]):
        plan(m, g, [inner(a0), inner(a1), out(a1), out(a0)], z0, zs)
    vault = mesh("VenusRomaRuinVault", "Concrete", joints=False)
    rows = 7
    for j in range(rows):
        p0, p1 = math.pi / 2 * j / rows, math.pi / 2 * (j + 1) / rows
        for a0, a1 in zip(angles, angles[1:]):
            pts = []
            for a, p in ((a0, p0), (a1, p0), (a1, p1), (a0, p1)):
                u, v = inner(a, R * math.cos(p))
                pts.append(g(u, v, zs + R * math.sin(p)))
            for a, p in ((a0, p0), (a1, p0), (a1, p1), (a0, p1)):
                u, v = out(a)
                pts.append(g(u, v, zs + R * math.sin(p)))
            vault.solid(pts, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1), (3, 2, 6, 7), (0, 3, 7, 4), (1, 5, 6, 2)])
    # above the crown: the concrete core, its facing gone (PHOTO), broken off unevenly along the top
    u_lo, u_hi = sorted((0.0, uc))
    tops = [z0 + APSE_TOP - k + rng.uniform(-.3, .3) for k in (0.0, .6, 1.5, .4, 2.4)]
    ragged(m, g, "v", -hv, hv, u_lo, u_hi, zs + R, tops, rng, .7)
    # the faces of the block on either side of the apse, and its flanks: putlog holes and tile courses
    for sv in (-1, 1):                                      # pilaster scars beside the apse, niches in the east face
        a0, a1 = sv * (R + .3), sv * hv
        face_detail(g, "v", a0, a1, uc, s, z0, lambda q: zs + R + 1.0, rng, scars_at=(sv * (R + 1.7),),
                    niches=((sv * (R + 4.4), z0 + .8, 2.4, 6.2),) if s > 0 else ())
        face_detail(g, "u", u_lo, u_hi, sv * hv, sv, z0, lambda q: zs + R + 1.0, rng)
    # lozenge coffers: two families of ribs crossing on the half-dome, smaller towards the crown
    rr = R - .34                                           # the ribs stand 70 cm proud of the coffers' backs

    def on(a, p, r=None):
        r = rr if r is None else r
        u, v = inner(a, r * math.cos(p))
        return g(u, v, zs + r * math.sin(p))

    k = 1.0                                                 # diamonds 15 degrees by 15, staggered rows every 7.5
    for fam in (-1, 1):
        for i in range(-12, 25):
            a0 = math.pi * i / 12
            pts = []
            for q in range(25):
                p = math.pi / 2 * q / 24 * .97
                a = a0 + fam * p / k
                if .07 <= a <= math.pi - .07:
                    pts.append(on(a, p))
            if len(pts) > 1:
                ribs.tube(pts, .36, 4)
    # in each lozenge two frames stepping in, as the coffers' mouldings (PHOTO); smaller towards the crown
    for mrow in range(1, 11):
        for i in range(-12, 13):
            a_c, p_c = (2 * i + mrow + 1) * math.pi / 24, mrow * math.pi / 24
            for k, (da, r, rad) in enumerate(((math.pi / 24 * .62, .11, R - .2), (math.pi / 24 * .4, .08, R - .1))):
                if not da < a_c < math.pi - da or (k and mrow > 8):
                    continue
                ring = [on(a_c - da, p_c, rad), on(a_c, p_c - da, rad), on(a_c + da, p_c, rad), on(a_c, p_c + da, rad), on(a_c - da, p_c, rad)]
                ribs.tube(ring, r, 4)
    # the springing cornice and the arch framing the half-dome's front
    prof = [(0.0, -.1), (.35, -.1), (.35, .15), (.5, .3), (0.0, .3)]
    rings = []
    for q in range(17):
        a = math.pi * q / 16
        rings.append([g(*inner(a, R - p), zs + h) for p, h in prof])
    band.sweep(rings)


def apses(g, z1, rng):
    """The block that stands in the middle (PHOTO, OSM): the two apses back to back, Venus's open to the east,
    seen from the Colosseum, Roma's to the west inside the restored cella; both coffered."""
    m = mesh("VenusRomaRuinWalls", "Latericium", joints=False, bevel=.03)
    ribs = mesh("VenusRomaRuinCoffers", "StuccoPale", joints=False)
    band = mesh("VenusRomaRuinBands", "TravertineOld", joints="box")
    for s in (1, -1):
        apse(m, ribs, band, g, s * APSE_CHORD, s, z1, rng)
    # the floors of the apses, a step up
    floor = mesh("VenusRomaRuinFloor", "Marble", joints="box")
    for s in (1, -1):
        pts = [(s * APSE_CHORD - s * APSE_R * math.sin(math.pi * i / 16), -APSE_R * math.cos(math.pi * i / 16)) for i in range(17)]
        plan(floor, g, pts, z1, z1 + .45)
        box(m, g, s * APSE_CHORD - s * 4.0, s * APSE_CHORD - s * 6.2, -2.0, 2.0, z1 + .45, z1 + 2.2)     # a statue base


def niche_wall(m, g, u0, u1, v_in, v_out, z0, z1, niches):
    """A wall along u (inner face at v_in, outer at v_out) with niches in its inner face: (u centre, width, sill,
    head, depth, round)."""
    sgn = 1 if v_out > v_in else -1
    edges = [min(u0, u1)]
    for uc, wd, sill, head, depth, rnd in sorted(niches):
        a, b = uc - wd / 2, uc + wd / 2
        box(m, g, edges[-1], a, v_in, v_out, z0, z1)
        vd = v_in + sgn * depth
        box(m, g, a, b, vd, v_out, z0, z1)
        box(m, g, a, b, v_in, vd, z0, z0 + sill)
        if not rnd:
            box(m, g, a, b, v_in, vd, z0 + head, z1)
        else:
            r = wd / 2
            spring = z0 + head - r
            pts = [(uc - r * math.cos(math.pi * i / 8), spring + r * math.sin(math.pi * i / 8)) for i in range(9)]
            for (pa, za), (pb, zb) in zip(pts, pts[1:]):
                along_v(m, g, v_in, vd, [(pa, za), (pb, zb), (pb, z1), (pa, z1)])
        edges.append(b)
    box(m, g, edges[-1], max(u0, u1), v_in, v_out, z0, z1)


def roma_cella(g, z1, rng):
    """Roma's cella, west of the apses, as restored in 1932-35 and 2020-21 (PARK, PHOTO): tall brick walls with
    round and square niches in turn, porphyry columns on white bases on a podium before them (six a side, OL),
    a floor of white marble and porphyry; open to the sky. Its walls stand to near full height on the south; the
    convent covers the rest."""
    m = mesh("VenusRomaRuinWalls", "Latericium", joints=False, bevel=.03)
    band = mesh("VenusRomaRuinBands", "TravertineOld", joints="box")
    front = -(CELLA_IN + CELLA_WALL / 2)                       # the inner face of its west wall, Hadrian's line
    a, b = -APSE_CHORD, front
    pitch = (a - b) / 5
    niches = [(b + (i + .5) * pitch, 2.6, 1.6, 6.8, 1.2, i % 2 == 0) for i in range(5)]
    for sv, height in ((-1, (26.0, 25.0, 23.5, 21.0)), (1, (24.0, 23.0, 22.0, 20.0))):
        niche_wall(m, g, b, a, sv * (BLOCK_V - 1.0), sv * WALL_OUT, z1, z1 + 12.0, [(n[0], *n[1:]) for n in niches])
        ragged(m, g, "u", b, a, sv * (BLOCK_V - 1.0), sv * WALL_OUT, z1 + 12.0, [z1 + h for h in height[::-1]], rng, .6, faces=(sv * WALL_OUT,))
        face_detail(g, "u", b, a, sv * WALL_OUT, sv, z1, lambda q: z1 + 12.0, rng)
        box(m, g, b, a, sv * (BLOCK_V - 1.0), sv * (BLOCK_V - 2.6), z1, z1 + 1.1)                     # podium
        box(band, g, b, a, sv * (BLOCK_V - 1.0), sv * (BLOCK_V - 2.75), z1 + 1.1, z1 + 1.3)
        for i in range(6):
            u = b + i * pitch
            stand("VenusRomaPorphyry", g, u + (.9 if i == 0 else -.9 if i == 5 else 0.0), sv * (BLOCK_V - 1.9), z1 + 1.3)
    ragged(m, g, "v", -(BLOCK_V - 1.0), BLOCK_V - 1.0, front - CELLA_WALL, front, z1, [z1 + 14.0, z1 + 16.0, z1 + 13.0], rng, .5)
    porphyry_column()
    # the floor: white marble, porphyry bands framing squares that hold discs and smaller squares in turn (PHOTO)
    floor = mesh("VenusRomaRuinFloor", "Marble", joints="box")
    inlay = mesh("VenusRomaSectile", "Porphyry", joints=False)
    hv = BLOCK_V - 2.75
    box(floor, g, b, a, -hv, hv, z1, z1 + .2)
    zt = z1 + .2
    nu, nv = 5, 6
    for i in range(nu + 1):
        u = b + (a - b) * i / nu
        box(inlay, g, u - .25, u + .25, -hv, hv, zt, zt + .012)
    for j in range(nv + 1):
        v = -hv + 2 * hv * j / nv
        box(inlay, g, b, a, v - .25, v + .25, zt, zt + .012)
    for i in range(nu):
        for j in range(nv):
            u = b + (a - b) * (i + .5) / nu
            v = -hv + 2 * hv * (j + .5) / nv
            if (i + j) % 2:
                turned(inlay, g, u, v, [(0, zt), (1.05, zt), (1.05, zt + .012), (0, zt + .012)], 24)
            else:
                box(inlay, g, u - .9, u + .9, v - .9, v + .9, zt, zt + .012)


def porphyry_column():
    """A re-erected porphyry shaft on a white marble attic base and pedestal (PHOTO); no capitals today."""
    if "VenusRomaPorphyry" in kit.OBJECTS:
        return
    base = mesh("VenusRomaPorphyry", "Marble", joints=False, shared=True)
    shaft = mesh("VenusRomaPorphyry_Shaft", "Porphyry", joints=False, shared=True)
    d = .86
    base.box(kit.local, -.7, .7, -.7, .7, 0, 1.1)
    base.lathe([(r * d, 1.1 + z * .45) for r, z in kit.attic_base(1.0, 1.0)], 20)
    kit.shaft(shaft, d, 1.55, 8.6, 20)


def venus_remains(g, z1, rng):
    """What is left of Venus's cella east of the apse (PHOTO): the stump of its south wall, a concrete core with two
    arches; a low stub of the north wall; a paved strip and steps before the apse, clipped hedges either side."""
    core = mesh("VenusRomaRuinCore", "Concrete", joints=False, rough=.16, grain=1.0)
    m = mesh("VenusRomaRuinWalls", "Latericium", joints=False, bevel=.03)
    for i, u in enumerate((APSE_CHORD + 3.0, APSE_CHORD + 9.0)):
        top = z1 + 10.5 - i * 1.8
        wall(m, Bay(g, (u, -WALL_OUT), "u", 1, 6.0), 0.0, WALL_OUT - BLOCK_V, z1, top, 3.2, crown=z1 + 7.5)
        for j in range(3):                                  # the concrete core showing along the broken top
            a = u - 3.0 + j * 2.0
            box(core, g, a, a + 2.0, -WALL_OUT + .3, -BLOCK_V - .3, top - .6, top + rng.uniform(.4, 1.6))
    ragged(m, g, "u", APSE_CHORD, CELLA_IN + CELLA_WALL / 2, BLOCK_V, WALL_OUT, z1, [z1 + 3.0, z1 + 1.6, z1 + .8], rng, .4)
    ragged(m, g, "u", APSE_CHORD + 12.0, CELLA_IN + CELLA_WALL / 2, -BLOCK_V, -WALL_OUT, z1, [z1 + 2.4, z1 + .9, z1 + .5], rng, .3)
    pave = mesh("VenusRomaRuinBands", "TravertineOld", joints="box")
    box(pave, g, APSE_CHORD, APSE_CHORD + 10.0, -BLOCK_V + .5, BLOCK_V - .5, z1 - .1, z1 + .45)
    flight(pave, g, "u", APSE_CHORD + 11.2, APSE_CHORD + 10.0, -3.0, 3.0, z1, z1 + .45, 3, z1 - .1)
    for sv in (-1, 1):
        hedge_run(g, (APSE_CHORD + 11.0, sv * 4.0), (APSE_CHORD + 11.0, sv * (BLOCK_V - .9)), z1, rng)
        hedge_run(g, (APSE_CHORD + 12.0, sv * (BLOCK_V + .8)), (CELLA_IN + CELLA_WALL, sv * (BLOCK_V + .8)), z1, rng)
    hedge_run(g, (CELLA_IN + .5, -BLOCK_V + .4), (CELLA_IN + .5, BLOCK_V - .4), z1, rng)


def stump_meshes():
    """Granite shafts broken at four heights, and their white marble bases (PHOTO). Shared: placed many times,
    turned so the breaks differ."""
    if "VenusRomaStumpBase" in kit.OBJECTS:
        return
    d = 1.02
    base = mesh("VenusRomaStumpBase", "MarbleOld", joints=False, shared=True, rough=.012, grain=.3)
    base.box(kit.local, -.8, .8, -.8, .8, -.2, .25)
    base.lathe([(r * PORT_D, .25 + z * .45) for r, z in kit.attic_base(1.0, 1.0)], 20)
    broken = mesh("VenusRomaBaseBroken", "MarbleOld", joints=False, shared=True, rough=.03, grain=.3)
    broken.box(kit.local, -.8, .8, -.8, .8, -.2, .25)               # a base whose torus has split off on one side
    broken.lathe([(r * PORT_D * (.93 if z > .5 else 1.0), .25 + z * .45) for r, z in kit.attic_base(1.0, 1.0)][:9] + [(0, .58)], 20)
    n = 24
    for name, h in (("A", 3.4), ("B", 4.9), ("C", 6.3), ("D", 7.7)):
        s = mesh("VenusRomaStump" + name, "GraniteGrey", joints=False, shared=True, rough=.012, grain=.35)
        rng = random.Random(name)
        tilt = rng.uniform(.25, .55)                                # the break runs across at a slant
        rings = []
        for q, flare in ((0.0, 1.10), (.03, 1.07), (.08, 1.0), (.35, .99), (.7, .965), (1.0, .95)):
            z = .7 + (h - .7) * q
            rings.append([(d / 2 * flare * math.cos(TAU * i / n), d / 2 * flare * math.sin(TAU * i / n), z) for i in range(n)])
        # the fracture: a jagged rim, lower on one side, a rough face inside it, a peak of the core standing up
        top = rings[-1]
        rim = []
        for i, (x, y, z) in enumerate(top):
            a = TAU * i / n
            dz = -tilt * (1 + math.cos(a)) + rng.uniform(-.07, .07) - (rng.uniform(.08, .22) if rng.random() < .2 else 0.0)
            rim.append((x * rng.uniform(.96, 1.0), y * rng.uniform(.96, 1.0), z + dz))
        rings[-1] = rim
        for k, (shrink, up) in enumerate(((.7, .05), (.38, .12))):
            rings.append([(x * shrink, y * shrink, z + up * rng.uniform(.5, 1.6)) for x, y, z in rim])
        s.sweep(rings)


def columns_ruin(g, hp, rng):
    """The re-erected grey granite columns: ten on the south edge towards the Colosseum (OSM), a row before the
    convent on the north side (PHOTO; positions on the portico's spacing: estimate), brick stumps of the north
    back wall (OSM), and the lone tall shaft at the east end (PHOTO, position: estimate)."""
    stump_meshes()
    tall = "DCDCDDCDCC"
    for u, kind in zip(SOUTH_COLUMNS, tall):
        z = hp
        place("VenusRomaStumpBase", g(u, SOUTH_ROWS[1], z), g.yaw)
        place("VenusRomaStump" + kind, g(u, SOUTH_ROWS[1], z), g.yaw + rng.uniform(0, 360))
    for i in range(11):
        u = -63.1 + i * PORT_PITCH
        kind = "ABCBCACBBCA"[i]
        place("VenusRomaStumpBase" if i % 4 else "VenusRomaBaseBroken", g(u, NORTH_ROW, hp), g.yaw + 90 * (i % 4))
        if i % 4:
            place("VenusRomaStump" + kind, g(u, NORTH_ROW, hp), g.yaw + rng.uniform(0, 360))
    for u, v in ((-6.0, -42.45), (2.5, -42.45), (-15.5, -42.45), (59.2, -42.45)):                # bases left without shafts
        place("VenusRomaBaseBroken" if u < 0 else "VenusRomaStumpBase", g(u, v, hp), g.yaw + rng.uniform(-8, 8))
    m = mesh("VenusRomaRuinWalls", "Latericium", joints=False, bevel=.03)
    for u in NORTH_STUMPS:
        box(m, g, u - .7, u + .7, NORTH_BACK, NORTH_BACK + 1.4, hp - .3, hp + rng.uniform(1.2, 3.4))
    box(m, g, 60.5, 62.5, -6.0, -4.0, hp - .3, hp + 1.6)                                       # the lone shaft's pedestal
    place("VenusRomaStumpBase", g(61.5, -5.0, hp + 1.6), g.yaw)
    place("VenusRomaStumpD", g(61.5, -5.0, hp + 1.6), g.yaw + 90)


def fragments(g, d, hp, z1, rng):
    """Marble blocks set out on the lawn and drums of granite shafts lying in rows (PHOTO); positions: estimate."""
    blocks = mesh("VenusRomaFragments", "MarbleOld", joints=False, bevel=.04, rough=.03, grain=.5)
    for i in range(40):
        u, v = rng.uniform(-50, 66), rng.choice((rng.uniform(-36, -26), rng.uniform(-22, 22), rng.uniform(26, 36)))
        if abs(u) < 30 and abs(v) < WALL_OUT + 2:
            continue
        if CONVENT[0] - 2 < u < CONVENT[1] + 2 and v > CONVENT[2] - 2:
            continue
        z = z1 if abs(u) < 52.9 and abs(v) < 24.4 else hp
        a, b, c = rng.uniform(.5, 1.8), rng.uniform(.4, 1.0), rng.uniform(.3, .9)
        t = rng.uniform(0, math.pi)
        q = [(u + a * math.cos(t) * x - b * math.sin(t) * y, v + a * math.sin(t) * x + b * math.cos(t) * y) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        plan(blocks, g, q, z, z + c)
    fragment_meshes()
    # granite drums lying in rows, as set out on the site (PHOTO), end to end with gaps, a few askew
    for k, (u0, v0, du, dv, n) in enumerate(((58.0, -1.0, 0, 2.9, 6), (14.0, -40.0, 3.4, 0, 9), (-30.0, 36.0, 3.3, 0, 5),
                                             (68.5, -30.0, 0, 3.1, 5))):
        for i in range(n):
            u, v = u0 + du * i + rng.uniform(-.2, .2), v0 + dv * i + rng.uniform(-.2, .2)
            along = 0.0 if du else 90.0
            place("VenusRomaDrum" + "ABC"[(i + k) % 3], g(u, v, hp - .06), g.yaw + along + rng.uniform(-6, 6) + rng.choice((0, 180)))
    # marble pieces of the order on the lawn: cornice blocks and capitals, some on low bases (PHOTO; positions: estimate)
    for i in range(18):
        u, v = rng.uniform(-48, 64), rng.choice((rng.uniform(-37, -27), rng.uniform(26, 36), rng.uniform(-24, 24)))
        if abs(u) < 30 and abs(v) < WALL_OUT + 3 or (CONVENT[0] - 2 < u < CONVENT[1] + 2 and v > CONVENT[2] - 2):
            continue
        z = z1 if abs(u) < 52.9 and abs(v) < 24.4 else hp
        place(rng.choice(("VenusRomaCorniceFrag", "VenusRomaCorniceFrag", "VenusRomaCapitalFrag")), g(u, v, z - .04), g.yaw + rng.uniform(0, 360),
              round(rng.uniform(.85, 1.15), 3))


def fragment_meshes():
    """Shared fragments: three granite drums lying down, broken at both ends; a block of the marble cornice with its
    mouldings and a broken end; the lower half of a Corinthian capital, the leaves worn to lumps."""
    if "VenusRomaDrumA" in kit.OBJECTS:
        return
    n = 16
    for name, L in (("A", 2.2), ("B", 3.0), ("C", 1.6)):
        m = mesh("VenusRomaDrum" + name, "GraniteGrey", joints=False, shared=True, rough=.015, grain=.35)
        rng = random.Random(L)
        r = .52
        rings = []
        for x in (-L / 2, -L / 2 + .15, 0.0, L / 2 - .15, L / 2):
            end = abs(x) > L / 2 - .01
            ring = []
            for i in range(n):
                a = TAU * i / n
                dx = (rng.uniform(-.18, .12) + .12 * math.cos(a)) * (1 if x > 0 else -1) if end else 0.0
                rr = r * (rng.uniform(.9, 1.0) if end else 1.0)
                ring.append((x + dx, rr * math.cos(a), r * .94 + rr * math.sin(a)))   # lying, a little sunk
            rings.append(ring)
        m.sweep(rings)
    m = mesh("VenusRomaCorniceFrag", "MarbleOld", joints=False, shared=True, rough=.02, grain=.3)
    prof = [(-.7, 0), (.25, 0), (.25, .22), (.4, .3), (.4, .42), (.6, .48), (.75, .62), (.75, .72), (-.7, .72)]
    rows = []
    for k, x in enumerate((-.85, -.3, .3, .85)):
        bite = .25 if k == 3 else 0.0                       # the broken end
        rows.append([(x - (bite * (z / .72) if k == 3 else 0.0), y, z) for y, z in prof])
    m.sweep(rows)
    c = mesh("VenusRomaCapitalFrag", "MarbleOld", joints=False, shared=True, rough=.05, grain=.25)
    c.box(kit.local, -.62, .62, -.62, .62, 0.0, .25)                 # set upside down on its abacus, as often on site
    c.lathe([(0, .25), (.66, .25), (.70, .45), (.62, .8), (.55, 1.05), (.47, 1.12), (0, 1.12)], 16)


def grounds(g, d, hp, z1, rng):
    """The site's ground today (PHOTO): the lawns take the ground's own material (blender/surroundings.py), so the
    paths and worn places are drawn into its map here: a gravel walk round the temple's footprint and along the
    south colonnade, from the east stair, trodden shortcuts, bare earth along the foot of the walls. Then grass:
    clumps over the lawns, ranker grass and weeds at the foot of every wall and step, and a few bushes of oleander
    and laurel grown up against the ruin."""
    import surroundings as S
    import trees as T
    M = S.MAP
    tw, td, _ = d["temple"]
    su_, sv_ = tw / 2 - (STEPS - 1) * TREAD, td / 2 - (STEPS - 1) * TREAD
    hu, hv = d["width"] / 2, d["depth"] / 2

    def xy(pts):
        return np.array([g(u, v, 0.0)[:2] for u, v in pts])

    def poly(pts, step=2.0):
        out = []
        for (a, b), (c, e) in zip(pts, pts[1:]):
            k = max(1, int(math.hypot(c - a, e - b) / step))
            out += [(a + (c - a) * i / k, b + (e - b) * i / k) for i in range(k)]
        return xy(out + [pts[-1]])
    if M is not None:
        ring = [(-su_ - 3.4, -sv_ - 3.4), (su_ + 3.4, -sv_ - 3.4), (su_ + 3.4, sv_ + 3.4), (-su_ - 3.4, sv_ + 3.4), (-su_ - 3.4, -sv_ - 3.4)]
        M.band(M.gravel, poly(ring), 1.2, 1.0)
        M.ring(M.wear, poly(ring), 1.6, .7, .9, .55)                    # the grass trodden at the walk's edges
        M.band(M.gravel, poly([(-50.0, -34.5), (66.0, -34.5)]), 1.0, .9)
        M.band(M.gravel, poly([(hu + .2, 11.5), (su_ + 3.4, 11.5)]), 1.3, 1.0)       # from the east stair's top landing (v 10-13)
        # and from the stair's foot across the lawn to the cobbles of the piazza (reference/circulation.md: estimate)
        M.band(M.gravel, poly([(73.8, 34.2), (76.5, 38.6), (104.0, 39.2)]), 1.3, 1.0)
        for a, b in (((60.0, -34.5), (su_ + 3.4, -sv_ - 3.4)), ((su_ + 3.4, sv_ + 3.4), (44.0, 44.0)), ((-46.0, -34.5), (-su_ - 3.4, -sv_ - 3.4)),
                     ((hu - 2.0, -12.0), (su_ + 3.4, -6.0)), ((20.0, -34.5), (22.0, -sv_ - 3.4))):
            M.band(M.wear, poly([a, b]), .5, .9, .7)                     # shortcuts across the lawn
        for pts in ([(APSE_CHORD, -WALL_OUT - .6), (CELLA_IN + 1.2, -WALL_OUT - .6)], [(APSE_CHORD, WALL_OUT + .6), (CELLA_IN + 1.2, WALL_OUT + .6)],
                    [(-CELLA_IN - 2.4, -WALL_OUT - .6), (0.0, -WALL_OUT - .6)], [(APSE_CHORD + 10.6, -BLOCK_V), (APSE_CHORD + 10.6, BLOCK_V)],
                    [(-hu + .5, SOUTH_EDGE + .8), (hu - .8, SOUTH_EDGE + .8)]):
            M.band(M.wear, poly(pts), .4, 1.1, .8)                       # bare earth at the foot of the walls
        for _ in range(26):                                             # patches worn bare round the fragments and benches
            u, v = rng.uniform(-50, 66), rng.uniform(-40, 40)
            M.band(M.wear, poly([(u, v), (u + rng.uniform(-3, 3), v + rng.uniform(-3, 3))]), rng.uniform(.3, 1.2), 1.5, rng.uniform(.3, .6))

    def ground_z(u, v):
        """The lawn's top at (u, v), or None where there is no lawn (walls, floors, convent)."""
        if abs(u) > hu - .6 or abs(v) > hv - .6:
            return None
        if CONVENT[0] - 1 < u < CONVENT[1] + 1 and v > CONVENT[2] - 1:
            return None
        if abs(v) < WALL_OUT + .3 and -(CELLA_IN + 1.5 * CELLA_WALL) - .3 < u < CELLA_IN + CELLA_WALL:
            if not (u > APSE_CHORD + 11.6 and abs(v) < BLOCK_V - .3):        # only the grass in Venus's cella
                return None
        if abs(u) < su_ - .1 and abs(v) < sv_ - .1:
            return z1
        if abs(u) < su_ + 2.0 and abs(v) < sv_ + 2.0:
            return None                                                 # on the steps
        if v > SOUTH_EDGE + .5:
            return hp
        if v < SOUTH_EDGE - .3:
            return hp - 3.5
        return None

    def put(kind, u, v, scale, z_off=-.02):
        z = ground_z(u, v)
        if z is None:
            return False
        x, y, _ = g(u, v, 0.0)
        if M is not None:
            wear, shade, gravel, dry, road, paved = M.at(x, y)
            if gravel > .2 or (wear > .5 and kind == "TuftA"):
                return False
        place(kind, g(u, v, z + z_off), rng.uniform(0, 360), round(scale, 3))
        return True
    placed = 0
    for _ in range(14000):                                              # clumps over the lawns, in drifts
        u, v = rng.uniform(-hu, hu), rng.uniform(-hv, hv)
        x, y, _ = g(u, v, 0.0)
        drift = noise.noise((x / 7.0, y / 7.0, 2.2)) + .45 * noise.noise((x / 2.2, y / 2.2, 6.1))
        if drift < -.1:
            continue
        kind = "TuftB" if drift > .45 else "TuftC" if rng.random() < .3 else "TuftA"
        placed += put(kind, u, v, rng.uniform(.8, 1.35))
    weeds = 0
    feet = [((-hu + .6, SOUTH_EDGE + .6), (hu - 2.6, SOUTH_EDGE + .6)), ((-hu + .6, hv - 1.6), (hu - 2.6, hv - 1.6)),
            ((APSE_CHORD + .3, -WALL_OUT - .5), (CELLA_IN + 1.2, -WALL_OUT - .5)), ((APSE_CHORD + .3, WALL_OUT + .5), (CELLA_IN + 1.2, WALL_OUT + .5)),
            ((-CELLA_IN - 2.4, -WALL_OUT - .5), (APSE_CHORD, -WALL_OUT - .5)), ((-su_ - 2.2, -sv_ - 2.2), (su_ + 2.2, -sv_ - 2.2)),
            ((-su_ - 2.2, sv_ + 2.2), (CONVENT[1], sv_ + 2.2)), ((su_ + 2.2, -sv_ - 2.2), (su_ + 2.2, sv_ + 2.2)),
            ((-hu + .6, -hv + .8), (hu - .8, -hv + .8)), ((-hu + .6, SOUTH_EDGE - .6), (hu - .8, SOUTH_EDGE - .6))]
    for (a, b), (c, e) in feet:                                         # rank grass and weeds along the foot of walls and steps
        L = math.hypot(c - a, e - b)
        for _ in range(int(L * 2.2)):
            t = rng.random()
            off = rng.gauss(0, .35)
            nu, nv = -(e - b) / L * off, (c - a) / L * off
            weeds += put(rng.choice(("TuftB", "TuftB", "TuftC")), a + (c - a) * t + nu, b + (e - b) * t + nv, rng.uniform(1.2, 2.1), -.05)
    bushes = 0
    spots = [(rng.uniform(-60, 68), SOUTH_EDGE + rng.uniform(.8, 2.0)) for _ in range(7)] + \
            [(rng.uniform(APSE_CHORD + 1, CELLA_IN), -WALL_OUT - rng.uniform(.8, 1.8)) for _ in range(3)] + \
            [(rng.uniform(-60, 68), -hv + rng.uniform(1.0, 2.5)) for _ in range(6)] + [(hu - rng.uniform(1.5, 4), rng.uniform(-40, 8)) for _ in range(4)]
    for u, v in spots:
        z = ground_z(u, v)
        if z is None:
            continue
        kind = rng.choice(("oleander", "laurel", "laurel"))
        bark, leaves = T.build(kind, rng.choice((0, 1)))
        yaw, sc = rng.uniform(0, 360), round(rng.uniform(.35, .62), 3)
        for part in (bark, leaves):
            place(part, g(u, v, z - .1), yaw, sc)
        x, y, _ = g(u, v, 0.0)
        S.TREES_AT.append((x, y, S.CROWN[kind] * sc, kind))
        bushes += 1
    # plants on the broken wall tops and in the joints of the platform's walls (PHOTO): small bushes, capers
    T.build("laurel", 0), T.build("laurel", 1), T.build("oleander", 0)
    sprouts = 0
    for x, y, z in rng.sample(TOPS, min(len(TOPS), 34)):
        kind, v = rng.choice((("laurel", 0), ("laurel", 1), ("oleander", 0)))
        bark, leaves = T.names(kind, v)
        sc, yaw = round(rng.uniform(.14, .3), 3), rng.uniform(0, 360)
        for part in (bark, leaves):
            place(part, (x, y, z - .12), yaw, sc)
        for _ in range(4):
            place(rng.choice(("TuftB", "TuftC")), (x + rng.gauss(0, .5), y + rng.gauss(0, .5), z - .05), rng.uniform(0, 360), round(rng.uniform(1.4, 2.4), 3))
        sprouts += 1
    for c, out, z_lo, z_hi, n in ((SOUTH_EDGE, -1, hp - 3.4, hp - .6, 26), (-hv, -1, .4, hp - 4.1, 22), (hv, 1, .6, hp - .9, 14)):
        for _ in range(n):
            u, z = rng.uniform(-hu + 2, hu - 4), rng.uniform(z_lo, z_hi)
            kind, v = rng.choice((("laurel", 0), ("laurel", 1)))
            bark, leaves = T.names(kind, v)
            sc, yaw = round(rng.uniform(.09, .16), 3), rng.uniform(0, 360)
            for part in (bark, leaves):
                place(part, g(u, c - out * .12, z), yaw, sc)
            sprouts += 1
    # the gravel walks' edging: low travertine kerbs laid in lengths, a few missing (PHOTO: estimate)
    edge = mesh("VenusRomaPathEdge", "TravertineOld", joints=False, bevel=.015)

    def edging(a, b, z, side):
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        du, dv = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        t = 0.0
        while t < L - .5:
            k = min(L - t, rng.uniform(2.0, 3.2))
            if rng.random() > .06:
                p0, p1 = (a[0] + du * t, a[1] + dv * t), (a[0] + du * (t + k - .03), a[1] + dv * (t + k - .03))
                if not (CONVENT[0] - 1 < p0[0] < CONVENT[1] + 1 and p0[1] > CONVENT[2] - 1):
                    nu, nv = -dv * side, du * side
                    q = [(p0[0], p0[1]), (p1[0], p1[1]), (p1[0] + nu * .14, p1[1] + nv * .14), (p0[0] + nu * .14, p0[1] + nv * .14)]
                    plan(edge, g, q, z - .12, z + rng.uniform(.03, .06))
            t += k
    for off in (2.35, 4.75):
        ru, rv = su_ + off, sv_ + off
        corners = [(-ru, -rv), (ru, -rv), (ru, rv), (-ru, rv), (-ru, -rv)]
        for a, b in zip(corners, corners[1:]):
            edging(a, b, hp, 1 if off > 3 else -1)
    for vv in (-34.5 - 1.15, -34.5 + 1.15):
        edging((-50.0, vv), (66.0, vv), hp, 1)
    # the lawns: faint mowing stripes, darker patches of clover, dry yellow ones (drawn into the ground map)
    if M is not None:
        o = np.array(g(0.0, 0.0, 0.0)[:2])
        eu = np.array(g(1.0, 0.0, 0.0)[:2]) - o
        ev = np.array(g(0.0, 1.0, 0.0)[:2]) - o
        corners = xy([(-hu, -hv), (hu, -hv), (hu, hv), (-hu, hv)])
        sl = M.box(corners.min(0), corners.max(0))
        if sl is not None:
            X, Y = M.coords(sl)
            U = (X - o[0]) * eu[0] + (Y - o[1]) * eu[1]
            V = (X - o[0]) * ev[0] + (Y - o[1]) * ev[1]
            inside = (np.abs(U) < hu - .3) & (np.abs(V) < hv - .3)
            stripe = (np.floor(V / 2.4) % 2 == 0) & inside
            M.shade[sl] = np.maximum(M.shade[sl], np.where(stripe, .13, 0.0))
            clover = np.zeros(X.shape, np.float32)
            dry = np.zeros(X.shape, np.float32)
            for i in range(0, X.shape[0]):
                for j in range(0, X.shape[1]):
                    if inside[i, j]:
                        x_, y_ = X[i, j], Y[i, j]
                        clover[i, j] = noise.noise((x_ / 5.0, y_ / 5.0, 3.7)) + .4 * noise.noise((x_ / 1.6, y_ / 1.6, 9.2))
                        dry[i, j] = noise.noise((x_ / 13.0, y_ / 13.0, 5.5)) + .35 * noise.noise((x_ / 3.0, y_ / 3.0, 1.9))
            cl = np.clip((clover - .32) / .25, 0, 1) * inside
            M.shade[sl] = np.maximum(M.shade[sl], cl * .32)
            M.dry_bias[sl] += np.clip((dry - .28) / .3, 0, 1) * inside * .45 - cl * .25
    print("Venus and Roma grounds: %d grass clumps, %d weeds, %d bushes, %d plants on walls" % (placed, weeds, bushes, sprouts))


def hip_roof(m, g, u0, u1, v0, v1, z, rise):
    """A hipped roof over a rectangle: a ridge along the longer side."""
    if u1 - u0 >= v1 - v0:
        c, h = (v0 + v1) / 2, (v1 - v0) / 2
        top = [g(u0 + h, c, z + rise), g(u1 - h, c, z + rise)]
    else:
        c, h = (u0 + u1) / 2, (u1 - u0) / 2
        top = [g(c, v0 + h, z + rise), g(c, v1 - h, z + rise)]
    base = [g(u0, v0, z), g(u1, v0, z), g(u1, v1, z), g(u0, v1, z)]
    if u1 - u0 >= v1 - v0:
        faces = [(3, 2, 1, 0), (0, 1, 5, 4), (2, 3, 4, 5), (1, 2, 5), (3, 0, 4)]
    else:
        faces = [(3, 2, 1, 0), (1, 2, 5, 4), (3, 0, 4, 5), (0, 1, 4), (2, 3, 5)]
    m.solid(base + top, faces)


def windows(m, g, u0, u1, v0, v1, z0, storeys, storey, skip=()):
    """Dark window openings on the four faces of a block, a storey apart, every 3.6 m."""
    for side, (a, b, c, axis) in enumerate(((u0, u1, v0, "u"), (u0, u1, v1, "u"), (v0, v1, u0, "v"), (v0, v1, u1, "v"))):
        if side in skip:
            continue
        n = int((b - a) / 3.6)
        for i in range(n):
            s = a + (i + .5) * (b - a) / n
            for k in range(storeys):
                z = z0 + 1.2 + k * storey
                hgt = 1.9 if k else 2.3
                if axis == "u":
                    box(m, g, s - .55, s + .55, c - .06, c + .06, z, z + hgt)
                else:
                    box(m, g, c - .06, c + .06, s - .55, s + .55, z, z + hgt)


def convent(g, hp):
    """The former Olivetan convent of Santa Francesca Romana, now the Museo del Foro (OSM: the block the
    archaeological site leaves out, round Roma's cella): a north wing beside the cella, a west wing round a
    cloister. Heights from photographs: estimate."""
    u0, u1, v0, v1 = CONVENT
    m = mesh("SantaFrancescaConvent", "StuccoOchre", joints=False)
    roof = mesh("SantaFrancescaRoof", "RoofTiles", joints=False)
    win = mesh("SantaFrancescaWindows", "Window", joints=False)
    z0 = hp - 3.0
    ue = -(CELLA_IN + 1.5 * CELLA_WALL)                    # the outer face of Roma's west wall
    wings = [(u0, u1, WALL_OUT, v1, 21.5), (u0, ue, v0, -2.5, 18.0), (u0, ue, 6.5, WALL_OUT, 18.0),
             (u0, u0 + 8.0, -2.5, 6.5, 18.0), (ue - 8.0, ue, -2.5, 6.5, 18.0)]
    for a, b, c, e, h in wings:
        # a side built against the ruin gets no eaves: the roof stops at the old wall, a plaster flashing over the
        # join, so the wing reads as built into the ruin rather than through it
        east, south = abs(b - ue) < .01, abs(c - WALL_OUT) < .01
        oe, os_ = (0.0 if east else .3), (0.0 if south else .3)
        box(m, g, a, b, c, e, z0, hp + h)
        box(m, g, a - .3, b + oe, c - os_, e + .3, hp + h - .5, hp + h)
        hip_roof(roof, g, a - .5, b + (0.0 if east else .5), c - (0.0 if south else .5), e + .5, hp + h, min(b - a, e - c) / 2 * .45)
        rise = min(b - a, e - c) / 2 * .45
        if east:
            box(m, g, b - .12, b, c, e, hp + h - .2, hp + h + rise * .35 + .3)
        if south:
            box(m, g, max(a, ue), b, c, c + .12, hp + h - .2, hp + h + rise * .35 + .3)
    windows(win, g, u0, u1, WALL_OUT, v1, hp, 5, 3.9, skip=(0,))
    windows(win, g, u0, ue, v0, WALL_OUT, hp, 4, 4.0, skip=(1, 2, 3))


def church(f, d, hp):
    """Santa Francesca Romana (Santa Maria Nova): the nave and its roof, the travertine façade of 1615 by Carlo
    Lambardi with paired pilasters, a pediment crowned by statues and a portico (WP), facing west; the Romanesque
    brick bell tower, its upper storeys opened by arcades between cornices, a low tiled cap. Placed by the JSON's
    "church" and "bell_tower" in the JSON frame (not shifted)."""
    cu, cv = d["church"]
    L, W = CHURCH_SIZE
    body = mesh("SantaFrancescaRomana", "StuccoPale", joints=False)
    roof = mesh("SantaFrancescaRoof", "RoofTiles", joints=False)
    fac = mesh("SantaFrancescaFacade", "Travertine", joints="box")
    win = mesh("SantaFrancescaWindows", "Window", joints=False)
    z0, ze = hp - 6.0, hp + 15.0
    u0, u1, v0, v1 = cu - L / 2, cu + L / 2, cv - W / 2, cv + W / 2
    box(body, f, u0 + 1.5, u1, v0 + 4.0, v1 - 4.0, z0, ze + 3.0)                     # nave
    for sv in (-1, 1):                                                                # aisles
        box(body, f, u0 + 1.5, u1 - 4.0, sv * (W / 2 - 4.0) + cv, sv * W / 2 + cv, z0, ze - 4.0)
    hip_roof(roof, f, u0 + 1.0, u1 + .5, v0 + 3.5, v1 - 3.5, ze + 3.0, 3.6)
    for sv in (-1, 1):
        along_u(roof, f, u0 + 1.5, u1 - 4.0, [(cv + sv * (W / 2 + .4), ze - 4.0), (cv + sv * (W / 2 - 4.0), ze - 1.8), (cv + sv * (W / 2 - 4.0), ze - 1.6),
                                              (cv + sv * (W / 2 + .4), ze - 3.8)])
    turned(body, f, u1 + 1.0, cv, [(0, z0), (5.0, z0), (5.0, ze), (0, ze + .5)], 16)                    # the apse
    # façade: a slab, paired pilasters in two orders, entablatures, a pediment, three arches below, statues on top
    x = u0
    box(fac, f, x, x + 1.5, v0 + 1.0, v1 - 1.0, z0, ze + 2.0)
    for k in (-1, 1):
        for vv in (2.0, 3.4, 7.6, 9.0):
            box(fac, f, x - .45, x, cv + k * vv - .5, cv + k * vv + .5, hp - 1.0, ze + 2.0)
    box(fac, f, x - .7, x + .2, v0 + .6, v1 - .6, hp + 8.0, hp + 9.4)
    box(fac, f, x - .7, x + .2, v0 + .6, v1 - .6, ze + 2.0, ze + 3.4)
    along_u(fac, f, x - .7, x + .6, [(v0 + .6, ze + 3.4), (v1 - .6, ze + 3.4), (cv, ze + 7.6)])
    for vv in (-4.6, 0.0, 4.6):
        box(win, f, x - .5, x - .35, cv + vv - 1.5, cv + vv + 1.5, hp - 1.0, hp + 5.5)
    box(win, f, x - .5, x - .35, cv - 1.4, cv + 1.4, hp + 10.5, hp + 14.0)
    statues = mesh("SantaFrancescaStatues", "Travertine", joints=False)
    for vv in (-9.5, 0.0, 9.5):
        figure(statues, f, x - .2, cv + vv, ze + (7.6 if vv == 0 else 3.4), 2.4, "stand", -1)
    windows(win, f, u0 + 3.0, u1 - 4.0, v0, v1, ze - 3.5, 1, 4.0, skip=(2, 3))
    tower(f, d, hp)


def tower(f, d, hp):
    """The Romanesque bell tower (12th-13th century, WP): a plain brick shaft to above the church's roof, then five
    storeys parted by brick and marble cornices, single arched windows in the lower two, triple arcades in the
    upper three (PHOTO), a low pyramidal tiled cap and a cross. Height: estimate from photographs."""
    bx, by = d["bell_tower"]
    t = mesh("SantaFrancescaTower", "Brick", joints="box")
    trim = mesh("SantaFrancescaTowerTrim", "Marble", joints=False)
    dark = mesh("SantaFrancescaWindows", "Window", joints=False)
    roof = mesh("SantaFrancescaRoof", "RoofTiles", joints=False)
    cross = mesh("SantaFrancescaCross", "Steel", joints=False)
    hw = TOWER_W / 2
    z0, zb = hp - 6.0, hp + 18.0
    box(t, f, bx - hw, bx + hw, by - hw, by + hw, z0, zb)
    storey = (TOWER_H - (zb - hp)) / 5
    for k in range(5):
        za = zb + k * storey
        box(t, f, bx - hw, bx + hw, by - hw, by + hw, za, za + storey)
        box(trim, f, bx - hw - .25, bx + hw + .25, by - hw - .25, by + hw + .25, za - .12, za + .12)           # marble band
        box(t, f, bx - hw - .35, bx + hw + .35, by - hw - .35, by + hw + .35, za + storey - .45, za + storey)   # brick cornice
        for side in range(4):
            n = 1 if k < 2 else 3
            for i in range(n):
                s = (i - (n - 1) / 2) * 1.6
                hgt = storey * (.45 if k < 2 else .6)
                z = za + .7
                if side == 0:
                    box(dark, f, bx - hw - .05, bx - hw + .1, by + s - .45, by + s + .45, z, z + hgt)
                elif side == 1:
                    box(dark, f, bx + hw - .1, bx + hw + .05, by + s - .45, by + s + .45, z, z + hgt)
                elif side == 2:
                    box(dark, f, bx + s - .45, bx + s + .45, by - hw - .05, by - hw + .1, z, z + hgt)
                else:
                    box(dark, f, bx + s - .45, bx + s + .45, by + hw - .1, by + hw + .05, z, z + hgt)
    top = hp + TOWER_H
    x, y, z = f(bx, by, top + 2.6)
    roof.solid([f(bx + a, by + b, top) for a, b in ((-hw - .5, -hw - .5), (hw + .5, -hw - .5), (hw + .5, hw + .5), (-hw - .5, hw + .5))] + [(x, y, z)],
               [(3, 2, 1, 0), (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)])
    cross.tube([f(bx, by, top + 2.4), f(bx, by, top + 4.6)], .07, 6)
    cross.tube([f(bx, by - .6, top + 3.9), f(bx, by + .6, top + 3.9)], .06, 6)

"""Ways up and down for the visitor on foot (reference/dimensions.md, "Stairs").

Both states: a stair into the hypogeum along the arena's north edge, in the ring corridor behind the outer cellar
wall. In 130 AD it comes up through a railed hatch in the arena floor at the edge (blender/build_colosseum.arena_past
leaves the opening); in the ruin its top landing reaches over the broken cellar wall to the passage behind the
podium. 130 AD only: stairs from the third-storey inner corridor up to the timber gallery (summum maenianum in
ligneis), through an opening in its floor. Ruin only, modern steel stairs as visitors use today: from the
second-storey terrace to the third storey of the standing north side, and from the deck onto the podium's rebuilt
marble seats. Risers 0.18-0.23 m (the visitor steps up 0.45 m); treads 0.27-0.33 m.
"""

import math

import grid as G
import kit as K
from kit import mesh
from parts import inner, outer, part

TAU = 2 * math.pi
CELLAR = -6.2
# the hypogeum stair: x of its foot and its top, and its tread across the ring corridor (d from the arena's edge)
HYPO_X = (7.05, 16.5)
HYPO_D = (-2.35, -0.40)
HYPO_STEPS = 35
# the arena floor's opening over it (130 AD): sand rings 41-46 of 46, segments 39-48 of 220 (arena_past)
HATCH_RING, HATCH_SEG = 41, range(39, 49)
# 130 AD: sixteen (Bomgardner 2021: sixteen stairways up to the attic gallery), odd bays between the doorways of their even
# neighbours, symmetric about both axes (choice)
GALLERY_STAIRS = (3, 7, 13, 17, 23, 27, 33, 37, 43, 47, 53, 57, 63, 67, 73, 77)
GALLERY_CUT = -1.50                       # true metres from the bay's middle: the ceiling and the gallery floor open beyond it
GALLERY_V = (12.40, 13.80)                # the flight's strip in the inner corridor, outer frame
UPPER_STAIR_BAY = 10                      # ruin: standing, uncovered, even (a doorway in the third storey)
# 130 AD: timber stairs from the walkway behind the gallery's top row up onto the colonnade's roof (the highest standing
# room, where the velarium's sailors worked): four, symmetric about both axes (choice; reference/circulation.md)
ROOF_STAIRS = (9, 31, 49, 71)
ROOF_U = (-3.10, -1.90, 2.15)             # true metres along the bay: the landing's far end, the landing, the flights' far end
ROOF_D = (48.20, 49.30, 49.40, 50.58)     # across, from the arena's edge: lower flight, partition, upper flight to the attic
ROOF_RISERS = 15                          # per flight: 0.19 m risers, 0.27 m treads


def edge_y(x, d):
    """y > 0 of the arena's edge pushed out by d (the ellipse family of grid.cavea, close enough at the arena)."""
    a, b = G.ARENA[0] + d, G.ARENA[1] + d
    return b * math.sqrt(max(0.0, 1 - (x / a) ** 2))


def over_hatch(x, y):
    """True where a point inside the arena's edge lies over the 130 AD hatch's segments (the net poles there stand on air)."""
    j = math.atan2(y / G.ARENA[1], x / G.ARENA[0]) % TAU * 220 / TAU
    return y > 0 and HATCH_SEG[0] <= j < HATCH_SEG[-1] + 1


def flight(m, f, along, a0, a1, w0, w1, z0, z1, n, thick=.32):
    """n steps from z0 (the floor at a0) up to z1 (the last tread, ending at a1); along "u" or "v"; w0-w1 across."""
    for i in range(n):
        z = z0 + (z1 - z0) * (i + 1) / n
        lo, hi = sorted((a0 + (a1 - a0) * i / n, a0 + (a1 - a0) * (i + 1) / n))
        if along == "u":
            m.box(f, lo, hi, w0, w1, max(z0 - .05, z - thick), z)
        else:
            m.box(f, w0, w1, lo, hi, max(z0 - .05, z - thick), z)


def rail(m, pts, posts=True):
    """Posts and two bars along a polyline of (x, y, z) floor points."""
    if posts:
        for x, y, z in pts:
            m.box(K.local, x - .04, x + .04, y - .04, y + .04, z, z + 1.05)
    for h in (.55, 1.0):
        m.tube([(x, y, z + h) for x, y, z in pts], .03, 6)


def hypogeum_stair(past):
    """From the cellar floor up to the arena's level, rising eastwards along the north edge."""
    m = mesh("AccessHypogeum", "Wood" if past else "DeckBoards", joints=False)
    (x0, x1), (d0, d1), n = HYPO_X, HYPO_D, HYPO_STEPS
    for i in range(n):
        z = CELLAR + -CELLAR * (i + 1) / n
        a, b = x0 + (x1 - x0) * i / n, x0 + (x1 - x0) * (i + 1) / n
        ya, yb = edge_y((a + b) / 2, d0), edge_y((a + b) / 2, d1)
        m.box(K.local, a, b, ya, yb, max(CELLAR, z - .32), z)
    # the top landing; in the ruin it reaches over the broken cellar wall to the kerb of the passage
    outer_d = d1 if past else -.05
    for a, b in ((x1, x1 + .8), (x1 + .8, x1 + 1.6), (x1 + 1.6, x1 + 2.2)):
        m.box(K.local, a, b, edge_y((a + b) / 2, d0), edge_y((a + b) / 2, outer_d), -.30, 0.0)
    r = mesh("AccessHypogeumRail", "Wood" if past else "Steel", joints=False)
    if past:                                   # round the hatch: along its inner side and across its deep end
        s = [HATCH_SEG[0] + k for k in range(len(HATCH_SEG) + 1)]
        k = HATCH_RING / 46
        pts = [(*G.ellipse(G.ARENA[0] * k, G.ARENA[1] * k, TAU * j / 220), .03) for j in s]
        x, y = G.ellipse(*G.ARENA, TAU * s[-1] / 220)
        rail(r, pts + [(x, y - .25, .03)])
    else:                                      # a handrail on the open side, following the flight
        xs = [x0 + (x1 - x0) * i / 7 for i in range(8)]
        rail(r, [(x, edge_y(x, d0 + .08), CELLAR + -CELLAR * (x - x0) / (x1 - x0)) for x in xs])


def gallery_stair(bay):
    """130 AD: from the third-storey inner corridor (23.20) up to the gallery's floor (29.40) in the next bay."""
    f = outer(bay)
    v = sum(GALLERY_V) / 2
    m = part("Floors", bay, "Floor", joints=1.0)
    # the last tread 5 mm under the gallery's floor, which covers its end (level, they flickered: flick37)
    flight(m, f, "u", f.true(-4.5, v), f.true(2.86, v), *GALLERY_V, G.FLOORS[2], G.GALLERY_Z - .005, 27)


def roof_stair(bay):
    """130 AD: from the walkway behind the gallery's top row (33.80) up to the roof over the colonnade (39.50), against
    the attic: a flight along the walkway to a landing, and a flight back along the attic's inner face, which comes up
    through an opening in the roof (build_colosseum.gallery leaves it, and rails it on the roof). Solid timber down to
    the walkway, so nothing opens underneath; a rail on the open side and round the landing."""
    f = inner(bay)
    m = part("GalleryWood", bay, "Wood", bevel=0.0, joints=False)
    r = part("Railing", bay, "Bronze", joints=False)
    z0 = G.GALLERY_Z + G.GALLERY_ROWS * G.GALLERY_H
    zl = z0 + (G.ROOF_Z - z0) / 2
    (ua, ul, ut), (d0, d1, d2, d3) = ROOF_U, ROOF_D
    n, foot = ROOF_RISERS, z0 - .05

    def u(metres, d):
        return f.true(metres, d)

    for i in range(n):                            # the last tread of each flight is level with the landing or the roof
        za, zb = z0 + (zl - z0) * (i + 1) / n, zl + (G.ROOF_Z - zl) * (i + 1) / n
        a, b = ut + (ul - ut) * i / n, ut + (ul - ut) * (i + 1) / n
        v = (d0 + d1) / 2
        m.box(f, u(min(a, b), v), u(max(a, b), v), d0, d1, foot, za)
        a, b = ul + (ut - ul) * i / n, ul + (ut - ul) * (i + 1) / n
        v = (d2 + d3) / 2
        m.box(f, u(a, v), u(b, v), d2, d3, foot, zb)
    v = (d0 + d3) / 2
    m.box(f, u(ua, v), u(ul, v), d0, d3, foot, zl)                               # the landing
    # the partition between the flights, up to the ceiling
    v = (d1 + d2) / 2
    m.box(f, u(ul, v), u(ut, v), d1, d2, foot, G.ROOF_Z - .6)
    # rails: the lower flight's open side, round the landing
    pts = [f(u(ut + (ul - ut) * k / 6, d0 + .05), d0 + .05, z0 + (zl - z0) * k / 6) for k in range(7)]
    rail(r, pts + [f(u(ua + .05, d0 + .05), d0 + .05, zl), f(u(ua + .05, d3 - .05), d3 - .05, zl)])


def upper_stair(sill):
    """Ruin: three steel flights in the open terrace bay up to the third-storey doorway, then steps down inside."""
    bay, f = UPPER_STAIR_BAY, inner(UPPER_STAIR_BAY)
    m = part("AccessSteps", bay, "DeckBoards", joints=False)
    s = part("AccessSteel", bay, "Steel", joints=False)
    t = lambda u: f.true(u, 30.0)               # noqa: E731
    z0, rise = G.FLOORS[1], (sill - G.FLOORS[1]) / 3
    za, zb = z0 + rise, z0 + 2 * rise
    flight(m, f, "v", 27.0, 33.2, t(.85), t(1.85), z0, za, 22)          # out
    flight(m, f, "v", 33.2, 27.0, t(-1.85), t(-.85), za, zb, 22)        # back in
    flight(m, f, "v", 27.0, 33.2, t(-.5), t(.5), zb, sill, 22)          # out again, on the middle line
    for u0, u1, d0, d1, z in ((-1.85, 1.85, 33.2, 34.4, za), (-1.85, .5, 25.8, 27.0, zb), (-.6, .6, 33.2, 36.75, sill)):
        m.box(f, t(u0), t(u1), d0, d1, z - .25, z)
        for u in (u0 + .1, u1 - .1):            # posts down to the terrace
            for d in (d0 + .1, d1 - .1):
                s.box(f, t(u) - .05, t(u) + .05, d - .05, d + .05, z0, z - .25)
    rail(s, [f(t(.6), d, sill) for d in (33.2, 35.0, 36.7)])
    rail(s, [f(t(-.6), d, sill) for d in (33.2, 35.0, 36.7)])
    o = outer(bay)                              # inside the doorway: down to the corridor floor
    v0 = G.THIRD + .05
    n = max(2, round((sill - G.FLOORS[2]) / .2))
    for k in range(n - 1):
        z = sill - (sill - G.FLOORS[2]) * (k + 1) / n
        m.box(o, o.true(-.7, v0), o.true(.7, v0), v0 - .3 * (k + 2), v0 - .3 * (k + 1), G.FLOORS[2], z)
    m.box(o, o.true(-.7, v0), o.true(.7, v0), v0 - .3, v0 + .02, G.FLOORS[2], sill)


def podium_stair(bay, top):
    """Ruin: from the deck up over the passage onto the podium's crust, beside the rebuilt seats."""
    f = inner(bay)
    m = part("AccessSteps", bay, "DeckBoards", joints=False)
    s = part("AccessSteel", bay, "Steel", joints=False)
    e = f.true(.65, 0.0)
    n = max(3, round((top - .06) / .19))
    flight(m, f, "v", -3.0, 2.65, -e, e, .06, top, n)
    zs = [.06 + (top - .06) * (d + 3.0) / 5.65 for d in (-3.0, -.8, 1.4, 2.65)]
    for side in (-1, 1):
        rail(s, [f(side * f.true(.7, d), d, z) for d, z in zip((-3.0, -.8, 1.4, 2.65), zs)])
    # a deck over the ragged crust (not walkable on its own) to the first row of the rebuilt seats
    h, w = top + .08, f.true(1.2, 4.0)
    m.box(f, -w, w, 2.65, 5.6, h - .2, h)
    for side in (-1, 1):
        rail(s, [f(side * w, d, h) for d in (2.65, 4.1, 5.6)])


# --------------------------------------------------------------------------
# 130 AD: the ways onto the seats from below (grid.PODIUM_STAIRS, IMA_STAIRS, MEDIA_STAIRS; reference/circulation.md).
# Bomgardner (2021, after Golvin 1988): the podium from the innermost ring corridor by twelve stairs; the lower part
# of the first maenianum from the middle ring corridor of the ground floor by sixteen stairs through vomitoria; the
# walkway at the top of the second maenianum through sixteen vomitoria. The model's stairs follow those counts and
# corridors; their form (straight flights in the radial passages, a mouth cut through the rows) is our estimate.
# --------------------------------------------------------------------------

def _steps(m, f, d_from, d_to, z_from, z_to, n, u0, u1, thick=.35, floor=None):
    """n steps from z_from at d_from to z_to at d_to (either direction in d), u0-u1 true metres across."""
    run = (d_to - d_from) / n
    for i in range(n):
        z = z_from + (z_to - z_from) * (i + 1) / n
        a, b = sorted((d_from + run * i, d_from + run * (i + 1)))
        v = (a + b) / 2
        m.box(f, f.true(u0, v), f.true(u1, v), a, b, max(z_from if floor is None else floor, z - thick), z)


def podium_stair_past(bay):
    """From the radial passage under the first maenianum up through ring 5 and over the innermost ring corridor (which
    stays passable underneath) onto the podium's back, beside its benches: 22 steps of 0.195 m, 0.30 m treads."""
    f = inner(bay)
    m = part("Floors", bay, "Floor", joints=1.0)
    top = G.PODIUM_Z + .30                        # the podium's step behind its benches (build_colosseum.podium)
    _steps(m, f, 11.8, 5.2, 0.0, top, 22, -.6, .6, thick=.42, floor=0.0)


def ima_stair(bay):
    """From the middle ring corridor up the radial passage, through a vomitorium's mouth cut through rows 4-7, onto
    row 3 of the first maenianum: 31 steps of 0.20 m, 0.33 m treads."""
    f = inner(bay)
    m = part("Floors", bay, "Floor", joints=1.0)
    d, z, _, h = G.TIERS[0]
    row, run = 3, .33
    end, top = d + (row + 1) * G.ROW_D, z + row * h
    _steps(m, f, end + 31 * run, end, 0.0, top, 31, -.6, .6, floor=0.0)


def media_stair(bay):
    """In the radial room of the second floor: a flight out from under the first walkway's doorway side up to a
    landing by the third wall, then a level passage back in, through a mouth cut through rows 0-4 of the third
    maenianum, onto the walkway at the top of the second maenianum (20.08 m). 42 steps of 0.198 m, 0.286 m treads."""
    f = inner(bay)
    m = part("Floors", bay, "Floor", joints=1.0)
    w = part("Radial", bay, "Stucco", bevel=0.0)
    z0, z1 = G.FLOORS[1], G.WALKS[1][2]
    d_foot, d_land, d_back = 23.3, 35.3, 36.4
    _steps(m, f, d_foot, d_land, z0, z1, 42, -1.45, -.2, floor=z0)
    # the passage meets the walkway's slab end to end (it ran 0.12 m over it, level, and flickered: flick37)
    for a, b, u0, u1 in ((d_land, d_back, -1.45, 1.45), (G.WALKS[1][1] + .1, d_land, .2, 1.45)):
        v = (a + b) / 2
        m.box(f, f.true(u0, v), f.true(u1, v), a, b, z1 - .40, z1)
    # the wall that carries the passage, from the second floor up to its underside, and a marble parapet on it
    # along the flight (the parapets of reference/circulation.md)
    v = (G.WALKS[1][1] + d_back) / 2
    w.box(f, f.true(-.2, v), f.true(.2, v), G.WALKS[1][1] + .01, d_back, z0, z1 - .40)     # 1 cm behind the tier's front
    r = part("StairParapet", bay, "Marble", bevel=0.01, joints=False)
    a, b = G.WALKS[1][1] + .3, d_land
    r.box(f, f.true(-.09, a), f.true(.09, a), a, b, z1, z1 + .87)
    r.box(f, f.true(-.13, a), f.true(.13, a), a, b, z1 + .87, z1 + .95)


def lamps():
    """130 AD: cressets (torches.add) that light the double flights, mark their doorways in the ground-floor corridor,
    and light the foot of the gallery stairs and the hypogeum. Like the gate passages' torches, our assumption for a day
    of games: the stairwells under the cavea had little daylight and visitors could not find them (play test)."""
    import torches as T
    from parts import STAIRS, Pier
    rise, n, d0, d1 = G.FLOORS[1] / 2, 29, 25.2, G.CAVEA_D - G.THIRD_T - .2
    run = (d1 - d0) / n

    def on(name, f, u, v, z, du):
        a, b = f(u, v, z), f(u + du, v, z)
        T.add(name, "stair", a, b[0] - a[0], b[1] - a[1])

    for bay in STAIRS:
        f = inner(bay)
        e = f.true(f.width(30.0) / 2 - .45, 30.0)
        d = 34.6                                 # the up flight towards the arena, a few steps above its foot
        on("Stair_%d_Foot" % bay, f, -e, d, rise * (int((d1 - d) / run) + 1) / n, 1.0)
        on("Stair_%d_Landing" % bay, f, -e, 23.6, rise, 1.0)
        d = 28.6                                 # the flight back out to the second floor, low and near its top
        on("Stair_%d_Mid" % bay, f, e, d, rise + rise * (int((d - d0) / run) + 1) / n, -1.0)
        d = 32.4
        on("Stair_%d_Top" % bay, f, e, d, rise + rise * (int((d - d0) / run) + 1) / n, -1.0)
        p = Pier(G.at, bay)                      # the corridor beside the flights' doorway
        x, y, _ = p(0.0, G.THIRD, 0.0)
        T.add("Stair_%d_Door" % bay, "stair", (x, y, 0.0), -p.dx, -p.dy)
    for bay in GALLERY_STAIRS:                   # on the second wall's pier across the corridor from the flight's foot
        p = Pier(G.at, bay - 1)
        x, y, _ = p(0.0, G.SECOND + G.SECOND_T, 0.0)
        T.add("Gallery_%d_Foot" % bay, "stair", (x, y, G.FLOORS[2]), p.dx, p.dy)
    # the feet of the stairs onto the seats: on a side wall of the radial passage or room, clear of the flight
    for group, d, side, name in ((G.PODIUM_STAIRS, 12.3, -1, "Podium"), (G.IMA_STAIRS, 18.6, -1, "Ima"), (G.MEDIA_STAIRS, 22.9, 1, "Media")):
        for bay in group:
            p = Pier(G.cavea, (bay - 1) % G.BAYS if side < 0 else bay)
            x, y, _ = p(.45 * -side, d, 0.0)
            T.add("%sStair_%d" % (name, bay), "stair", (x, y, G.FLOORS[1] if name == "Media" else 0.0), p.tx * -side, p.ty * -side)
    # the hypogeum: beside the stair on the outer wall of the ring corridor, and along the middle corridor
    for name, x, z in (("HypoStairFoot", 6.2, CELLAR), ("HypoStairMid", 11.0, CELLAR * (1 - (11.0 - HYPO_X[0]) / (HYPO_X[1] - HYPO_X[0])))):
        T.add(name, "stair", (x, edge_y(x, HYPO_D[1] + .25), z), 0.0, -1.0)
    for i, x in enumerate((-27.0, -21.0, -14.0, -7.0, 0.0, 7.0, 14.0, 21.0, 27.0)):
        side = 1 if i % 2 else -1                # about every 7 m, on alternate sides of the middle corridor
        T.add("Hypo_%d_%s" % (i, "N" if side > 0 else "S"), "stair", (x, side * 2.0, CELLAR), 0.0, -side)

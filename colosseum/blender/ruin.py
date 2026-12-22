"""What only the ruin of today has. Which bays have what: reference/ruin_map.json and the photos it names.

The standing outer wall and the corridors behind it come from build_colosseum.py. Here: the two buttresses, the
bare third wall, the walls that carried the seats and the slabs left on them, the podium, the cellars under the
arena, the modern deck and railings.
"""

import json
import math
import os
import random

from mathutils import noise

import grid as G
import kit as K
from kit import TAU, mesh, place
import access as A  # noqa: E402
from parts import (AXIAL, Pier, across, band, facing, flights, inner, outer, out_yaw, part, ring, under, wall)

MAP = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference", "ruin_map.json")))
ATTIC_END = MAP["outer_wall"]["attic_ends_before_bay"]
WALLED_UP = MAP["stern_buttress"]["bays_filled_with_brick"]
VALADIER = {int(k): v for k, v in MAP["valadier_buttress"]["storeys_by_bay"].items()}      # bay: (outer wall, second wall)
NO_UPPER = [b for a, z in MAP["third_wall"]["no_upper_wall"] for b in range(a, z + 1)]
SLABS = [b for a, z in MAP["radial_walls"]["outer_slabs"] for b in range(a, z + 1)]
INNER_SLABS = [b for a, z in MAP["radial_walls"]["inner_slabs"] for b in range(a, z + 1)]
REMNANTS = [b for a, z in MAP["radial_walls"]["outer_slab_remnants"] for b in range(a, z + 1)]
NO_FINS = [b for a, z in MAP["radial_walls"]["outer_no_walls"] for b in range(a, z + 1)]
HOLES = MAP["radial_walls"]["holes"]
NO_ARCADE, NO_INNER, PLASTERED = ([b for a, z in MAP["radial_walls"][k] for b in range(a, z + 1)]
                                  for k in ("inner_no_arcade", "inner_no_walls", "plastered_terrace_wall"))
NEW_SEATS = range(MAP["rebuilt_seats"]["bays"][0], MAP["rebuilt_seats"]["bays"][1] + 1)
DECK_X = MAP["deck"]["x_from"]
OPEN_STAIRS = (7, 23, 47, 63)                    # flights kept usable, at the bays where the whole building has them (choice)
END = G.CAVEA_D - G.THIRD_T
TERRACE = G.FLOORS[1]
CELLAR = -6.2                                    # floor under the arena

rng = random.Random(1349)                        # the year of an earthquake that brought much of it down


def wobble(*key):
    """Smooth random value, about -1 to 1."""
    return noise.noise([k * .731 + 11.3 for k in (*key, 0, 0)[:3]]) * 1.6


def ragged(m, f, v0, v1, z, height, pieces, seed):
    """Broken top: a row of blocks of uneven height on a wall."""
    w = f.w / pieces
    for i in range(pieces):
        h = height * max(0.0, .45 + .75 * wobble(seed * 3.1 + i * .9, z))
        if h > .05:
            m.box(f, -f.w / 2 + w * i, -f.w / 2 + w * (i + 1), v0, v1, z - .02, z + h)


# --------------------------------------------------------------------------
# Outside
# --------------------------------------------------------------------------

def outer_wall_damage(bay):
    """The attic's brick lining, its uneven top, and rubble where vaults were torn off."""
    f = outer(bay)
    if bay < ATTIC_END:
        m = part("AtticLining", bay, "Brick", joints=True, rough=.05, grain=.9)
        hole = (1.50, 37.80, 40.30) if bay % 2 == 0 else (.95, 34.35, 35.35)
        wall(m, f, 1.88, 2.45, G.STOREY_TOP[2] - 1.2, 44.5 + 1.6 * wobble(bay * .5, 3), *hole, arch=False)
        t = part("AtticTop", bay, "TravertineOld", bevel=.03)
        for row in range(2):
            ragged(t, f, .25 + .35 * row, 1.95 - .2 * row, G.STOREY_TOP[3] + .55 * row, .60, 6, bay * 7 + row * 40)
        b = part("AtticBlocks", bay, "TravertineOld", bevel=.03)       # the core of rough blocks shows above the brick
        for row in range(7):
            for i in range(5):
                if wobble(bay * 1.1 + i * .22, row * .8, 7) > -.15 - row * .09:
                    u = -f.w / 2 + f.w * (i + .5 * (row % 2) * .8) / 5
                    b.box(f, u, min(f.w / 2, u + f.w / 5), 1.6, 1.95 + rng.uniform(.15, .75), 43.9 + row * .66, 43.9 + row * .66 + rng.uniform(.5, .66))
    if bay >= ATTIC_END:
        return
    s = part("Stubs", bay, "TravertineOld", rough=.07, grain=.5, joints=False)
    p = Pier(G.at, bay)
    for z, reach in ((23.2, 1.0), (31.3, .8)):
        for _ in range(3):
            u = rng.uniform(-2.2, 2.2)
            s.box(p, u - rng.uniform(.3, .6), u + rng.uniform(.3, .6), G.PIER_D - .2, G.PIER_D + reach * rng.uniform(.3, 1), z + rng.uniform(0, .6), z + rng.uniform(.8, 1.5))


def wedge(bay, side, outline, v0, v1, name="Buttress", fn=outer):
    """A sloping brick end against a wall's last pier. outline: (metres from the pier, z); side -1: on the bay's left."""
    f = fn(bay)
    m = part(name, bay, "Brick", bevel=.02)
    pts = [(side * (f.w / 2 - q), z) for q, z in outline]
    m.prism([f(u, v0, z) for u, z in pts], [f(u, v1, z) for u, z in pts])


class Across:
    """Local frame along a pier line: u runs inwards, v along the ring. For the walls that close the corridors."""

    def __init__(self, bay, v0, v1):
        self.p, self.mid, self.w = Pier(G.at, bay), (v0 + v1) / 2, v1 - v0

    def width(self, v):
        return self.w

    def true(self, metres, v):
        return metres

    def __call__(self, u, v, z):
        return self.p(v, self.mid + u, z)


def buttresses():
    # Stern, east end: one tall wedge of brick, with a set-back above the first storey
    first = G.STANDING[0] - 1
    wedge(first, 1, [(-1.0, -.5), (9.6, -.5), (8.2, 13.4), (6.6, 13.6), (2.6, 47.6), (-1.0, 47.6)], -.75, 3.3)
    m = part("EndWall", first, "Brick", bevel=.02)
    for v0, v1 in ((G.PIER_D, G.SECOND), (G.SECOND + G.SECOND_T, G.THIRD)):
        f = Across(first, v0, v1)
        for s, crown in enumerate((6.6, 18.2, 28.2)):
            wall(m, f, -.7, .7, G.FLOORS[s] if s else -.5, (G.FLOORS[s + 1] if s < 2 else 30.2), 2.4, G.FLOORS[s], crown)
    # Valadier, west end: every storey stops one bay later than the one above, with a sloping end
    last = G.STANDING[-1]
    tops = (0.0, *G.STOREY_TOP)
    ends = {4: last, 3: last + 1}
    for s in (2, 1):
        ends[s] = max(b for b, (o, _) in VALADIER.items() if o >= s) + 1
    for s, bay in ends.items():
        reach = (3.6, 2.9, 2.6, 4.4)[s - 1]
        base = -.9 if s == 1 else tops[s - 1]    # the lowest stands below the sloping forecourt
        wedge(bay, -1, [(-.1, base), (reach, base), (.5, tops[s] - .1), (-.1, tops[s] - .1)], .1, G.PIER_D if s < 4 else 2.2)
    for s in (1, 2):                             # the same on the second wall, beyond the west entrance
        bay = max(b for b, (_, i) in VALADIER.items() if i >= s) + 1
        z0, z1 = G.FLOORS[s - 1] if s > 1 else -.9, G.FLOORS[s] - .2
        wedge(bay, -1, [(-.1, z0), (3.4, z0), (.5, z1), (-.1, z1)], G.SECOND, G.SECOND + G.SECOND_T)
    bay = min(b for b, (o, i) in VALADIER.items() if i and not o) if any(not o for o, _ in VALADIER.values()) else None
    if bay is not None:                          # its plaque
        m = mesh("Plaque", "Marble", bevel=.02, joints=False)
        f = outer(40)
        m.box(f, -1.35, 1.35, G.SECOND - .22, G.SECOND + .05, 8.1, 10.9)
        m.prism([f(-1.5, G.SECOND - .22, 10.9), f(1.5, G.SECOND - .22, 10.9), f(0, G.SECOND - .22, 11.8)],
                [f(-1.5, G.SECOND + .05, 10.9), f(1.5, G.SECOND + .05, 10.9), f(0, G.SECOND + .05, 11.8)])


def third_wall(bay):
    """The outside face of the whole southern half: two storeys of weathered travertine, brick with windows above."""
    f = outer(bay)
    v0, v1 = G.THIRD, G.THIRD + G.THIRD_T
    outside = bay not in G.STANDING and bay not in VALADIER
    m = part("ThirdOut", bay, "TravertineOld", rough=.06, grain=.5) if outside else part("Third", bay, "TravertineOld", bevel=.03)
    for s in range(2):
        wall(m, f, v0, v1, G.FLOORS[s] - (.3 if outside and not s else 0), G.FLOORS[s + 1], 3.40, G.FLOORS[s], (6.60, 18.40)[s])
    if outside:
        s = part("Stubs", bay, "TravertineOld", rough=.07, grain=.5, joints=False)
        p = Pier(G.at, bay)
        for z0, z1, n in ((7.0, 9.6, 3), (18.6, 21.6, 3)):      # where the vaults sprang
            for _ in range(n):
                u, z = rng.uniform(-.8, .8), rng.uniform(z0, z1)
                s.box(p, u - rng.uniform(.3, .7), u + rng.uniform(.3, .7), v0 - rng.uniform(.05, .26), v0 + .3, z, z + rng.uniform(.5, 1.1))
    b = part("ThirdUpper", bay, "Brick", rough=.045, grain=.9)
    if bay in NO_UPPER:
        ragged(b, f, v0 + .1, v1 - .1, G.FLOORS[2], .9, 6, bay)
        return
    top = MAP["third_wall"]["top"] - .5 + .35 * wobble(bay * .37, 8)
    if bay % 2 == 0:
        wall(b, f, v0 + .05, v1 - .05, G.FLOORS[2], top, 1.40, 25.0 + .4 * wobble(bay, 1), 27.3, arch=False)
    else:
        wall(b, f, v0 + .05, v1 - .05, G.FLOORS[2], top, 1.10, 26.0, 27.60, arch=False)
        if bay % 4 == 1:
            b.box(f, -.75, .75, v0 + .55, v1 - .2, 25.9, 27.7)
    ragged(b, f, v0 + .05, v1 - .05, top, .55, 7, bay)
    for side, near in ((1, bay + 1), (-1, bay - 1)):      # sloping end where the wall breaks off
        if near % G.BAYS in NO_UPPER:
            g = outer(near % G.BAYS)
            pts = [(-side * (g.w / 2 - q), z) for q, z in ((-.05, 23.1), (2.6, 23.1), (.4, top), (-.05, top))]
            b.prism([g(u, v0 + .05, z) for u, z in pts], [g(u, v1 - .05, z) for u, z in pts])


# --------------------------------------------------------------------------
# Inside
# --------------------------------------------------------------------------

def fin(bay, d0, d1, seed, brick, cap, half=.45, base=0.0):
    """One radial wall with its broken slope: brick sides, a crust of concrete on top."""
    p = Pier(G.cavea, bay)
    front = d0 + max(0.0, 1.6 * wobble(seed, 1))
    n = max(4, round((d1 - front) / 1.0))
    line = [front + (d1 - front) * i / n for i in range(n + 1)]
    worn = .55 + .7 * wobble(seed, 4)
    tops = [max(base + .8, under(d) + .55 - max(0.0, worn + .35 * wobble(seed, d * .45) + .25 * wobble(seed + 9, d * 1.4)) * min(1.0, (d1 + 1.0 - d) / 4)) for d in line]
    tops[0] = max(base + .8, tops[0] - 1.1)
    for (a, za), (b, zb) in zip(zip(line, tops), zip(line[1:], tops[1:])):
        for m, low, high, h in ((brick, (base - .3, base - .3), (za - .35, zb - .35), half), (cap, (za - .36, zb - .36), (za, zb), half + .06)):
            m.prism([p(-h, a, low[0]), p(-h, b, low[1]), p(-h, b, high[1]), p(-h, a, high[0])], [p(h, a, low[0]), p(h, b, low[1]), p(h, b, high[1]), p(h, a, high[0])])


def slab(bay, d0, d1, seed, m, hole=False, thick=.95):
    """What is left of the sloping bed of the seats, with an uneven lower edge and here and there a hole."""
    f = inner(bay)
    e, start = f.w / 2, d0 + max(0.0, .9 + 1.5 * wobble(bay * .6 + seed, 2))
    n = max(3, round((d1 - start) / 1.5))
    for i in range(n):
        p, q = start + (d1 - start) * i / n, start + (d1 - start) * (i + 1) / n
        line = [(p, under(p)), (q, under(q)), (q, under(q) + thick), (p, under(p) + thick)]
        if hole and i == n // 2:
            across(m, f, line, -e, -1.3)
            across(m, f, line, .9, e)
        else:
            across(m, f, line, -e, e)


def inside(bay):
    f = inner(bay)
    axial, stairs = bay in AXIAL, bay in OPEN_STAIRS
    brick = part("Fins", bay, "Brick", rough=.10, grain=.8)
    cap = part("Crust", bay, "Concrete", rough=.16, grain=.45, joints=False)
    beds = part("Beds", bay, "Concrete", rough=.17, grain=.6, joints=False)
    floor = part("Floors", bay, "FloorOld", joints=1.0)
    # wall towards the arena below the terrace, and the terrace
    m = part("TerraceWall", bay, "Brick", bevel=.02)
    r4 = G.RING4
    wall(part("TerracePlaster", bay, "OldPlaster", bevel=.02) if bay in PLASTERED else m, f, r4, r4 + .7, 0.0, 7.6, 4.4 if axial else 0.0 if stairs else 3.2, 0.0, 6.6 if axial else 5.5)
    if bay % 2 and not axial:
        wall(m, f, r4, r4 + .7, 7.6, TERRACE + 1.1, 1.1, 8.8, 10.2, arch=False)
    else:
        wall(m, f, r4, r4 + .7, 7.6, TERRACE + 1.1)
    if axial:                                    # brick pilasters on both sides of the passage
        for u in (-3.0, 3.0):
            m.box(f, f.true(u - .4, r4), f.true(u + .4, r4), r4 - .55, r4 + .05, 0.0, TERRACE + 1.6)
    # the terrace starts 5 cm inside the wall: level with its face, the two fought (z-fighting) in the film's view
    # from the emperor's box after the switch (film 2, 133-135 s)
    across(floor, f, [(r4 + .05, 11.35), (24.95 if stairs else END + .3, 11.35), (24.95 if stairs else END + .3, TERRACE), (r4 + .05, TERRACE)])
    if stairs:
        flights(bay, "FloorOld", "Brick", past=False)
    # outer ring of radial walls, standing on the terrace level but built from the ground
    if bay not in NO_FINS:
        fin(bay, 24.3, END, bay * 1.3, brick, cap)
    if bay in REMNANTS:                          # only the top of the bed still hangs on the third wall
        slab(bay, 29.5 + 2.5 * wobble(bay * 2.3, 6), END, 5, beds)
        for a, b in ((-f.w / 2, -1.25 + .3 * wobble(bay, 3)), (1.25 + .3 * wobble(bay, 4), f.w / 2)):
            for i in range(4):
                d, e = 24.9 + i * 1.7, 24.9 + (i + 1) * 1.7
                across(beds, f, [(d, under(d) - .3), (e, under(e) - .3), (e, under(e) + .8), (d, under(d) + .8)], a, b)
    if bay in SLABS:
        arcade = part("Arcade", bay, "Brick", rough=.05, grain=.8)
        wall(arcade, f, 24.2, 24.9, TERRACE - .3, under(24.5) + .3, 3.1, TERRACE - .3, 14.9)
        slab(bay, 24.0, END, 3, beds, bay in HOLES["outer"])
    # inner ring: an arcade facing the arena, a strip of vault behind it, then bare walls or slabs
    r5, covered = G.RING5, bay in INNER_SLABS
    back = G.RING4 if bay in range(1, 7) else 17.6 if covered else 16.6 if 42 <= bay <= 78 else 19.0
    arcade = part("InnerArcade", bay, "Brick", rough=.06, grain=.8)
    if not axial and bay not in NO_ARCADE:
        wall(arcade, f, r5, r5 + .7, -.3, 5.3, 2.7, -.3, 4.3)
        if not covered:
            across(beds, f, [(r5 - .1, 5.1), (11.3, 5.3), (11.3, 6.0), (r5 - .1, 5.8)])
    if bay not in (79, 39) and bay not in NO_INNER:                      # the axial passages keep their width
        fin(bay, 8.1 if bay in NO_ARCADE else 9.2, back, bay * 2.1 + 50, brick, cap)
    if covered and not axial:
        slab(bay, 8.6, back, 17, beds, bay in HOLES["inner"])
    podium(bay, f, axial)
    ground(bay, f)


def podium(bay, f, axial):
    m = part("PodiumRuin", bay, "Brick", rough=.12, grain=.6)
    top = part("PodiumCrust", bay, "Concrete", rough=.15, grain=.4, joints=False)
    edge = part("Kerb", bay, "TravertineOld", bevel=.03)
    band(edge, G.cavea, bay, -.05, .75, -.6, .12, cuts=2)
    if axial or wobble(bay * 1.9, 21) < -.55:
        return
    h = 2.5 + .7 * wobble(bay * .8, 5)
    e = f.w / 2
    u0, u1 = -e + (.8 if wobble(bay, 33) > .3 else 0), e - (.8 if wobble(bay, 35) > .3 else 0)
    hole = 1.0 if bay % 2 else 0.0
    if hole:
        m.box(f, u0, -hole / 2 - .2, 2.7, 5.5, -.3, h)
        m.box(f, hole / 2 + .2, u1, 2.7, 5.5, -.3, h)
        m.box(f, -hole / 2 - .2, hole / 2 + .2, 3.7, 5.5, -.3, h)
        m.box(f, -hole / 2 - .2, hole / 2 + .2, 2.7, 3.7, 1.7, h)
    else:
        m.box(f, u0, u1, 2.7, 5.5, -.3, h)
    top.box(f, u0 - .05, u1 + .05, 2.6, 5.6, h - .02, h + .45)
    if bay in NEW_SEATS:                         # the few rows of marble seats put back in the 1930s
        s = part("NewSeats", bay, "Marble", bevel=.02)
        for i in range(8):
            d, z = 5.75 + i * G.ROW_D, 2.9 + i * G.SEAT_W
            s.box(f, -e + .1, e - .1, d, d + G.ROW_D + .05, 2.0, z)


def ground(bay, f):
    fl = part("GroundFloor", bay, "FloorOld", joints=1.0)
    across(fl, f, [(.7, -.5), (G.CAVEA_D, -.5), (G.CAVEA_D, 0.0), (.7, 0.0)])
    o = outer(bay)
    if bay in VALADIER and not VALADIER[bay][0]:
        across(part("Forecourt", bay, "Cobbles", joints=1.0), o, [(-1.95, -.9), (G.SECOND + .1, -.9), (G.SECOND + .1, 0.0), (-1.95, -.50)])
        across(fl, o, [(G.SECOND, -.5), (G.THIRD, -.5), (G.THIRD, 0.0), (G.SECOND, 0.0)])
    elif bay in G.STANDING or bay in VALADIER:
        across(fl, o, [(.4, -.5), (G.THIRD, -.5), (G.THIRD, 0.0), (.4, 0.0)])
    else:                                        # the two lost corridors: open paving, pale slabs where the piers stood
        c = part("Forecourt", bay, "Cobbles", joints=1.0)
        across(c, o, [(-1.9, -.9), (G.THIRD + .1, -.9), (G.THIRD + .1, -.12), (-1.9, -.50)])
        if bay not in range(1, 4):
            w = part("PierMarks", bay, "TravertineOld", bevel=.03)
            p = Pier(G.at, bay)
            for v0, v1 in ((0.0, G.PIER_D), (G.SECOND, G.SECOND + G.SECOND_T)):
                zs = [-.50 + (v + 1.9) / (G.THIRD + 1.9) * .38 + .05 for v in (v0, v1)]
                w.prism([p(u, v, -.8) for u, v in ((-1.2, v0), (1.2, v0), (1.2, v1), (-1.2, v1))], [p(u, v, z) for (u, v), z in zip(((-1.2, v0), (1.2, v0), (1.2, v1), (-1.2, v1)), (zs[0], zs[0], zs[1], zs[1]))])
    band(part("Piazza", bay, "Cobbles", joints=1.0), G.at, bay, -19.5, -1.9, -1.0, -.50)


# --------------------------------------------------------------------------
# Under the arena
# --------------------------------------------------------------------------

class Straight:
    """Frame of one stretch of a straight wall along X."""

    def __init__(self, x0, x1, y):
        self.mid, self.w, self.y = (x0 + x1) / 2, x1 - x0, y

    def width(self, v):
        return self.w

    def true(self, metres, v):
        return metres

    def __call__(self, u, v, z):
        return self.mid + u, self.y + v, z


def cellars(past=False):
    """past: the same walls whole, up to the underside of the arena's floor (-0.45), with no crust."""
    if past:
        m = [mesh("Hypogeum_%d" % i, "Brick", joints="box", rough=.04, grain=.8) for i in range(8)]
        crust = [None] * 8
        ragged = lambda *a, **k: None          # noqa: E731
    else:
        m = [mesh("Cellar_%d" % i, "BrickOld", joints="box", rough=.10, grain=.55) for i in range(8)]
        crust = [mesh("CellarCrust_%d" % i, "Concrete", joints=False, rough=.14, grain=.4) for i in range(8)]
        ragged = globals()["ragged"]
    ceiling = -.46

    def pick(x, y):
        return (0 if x < -14 else 1 if x < 0 else 2 if x < 14 else 3) + (4 if y > 0 else 0)

    def length(y, d):
        a, b = G.ARENA[0] + d, G.ARENA[1] + d
        return a * math.sqrt(max(0.0, 1 - (y / b) ** 2))

    # straight walls in pairs with cross walls between them, the middle corridor open
    for side in (-1, 1):
        for y0, y1, pair in ((2.0, 2.9, 4.5), (4.5, 5.3, None), (7.4, 8.2, 9.7), (9.7, 10.4, None)):
            half = length(y1, -9.6)
            n = max(2, round(2 * half / 4.4))
            for i in range(n):
                x0, x1 = -half + 2 * half * i / n, -half + 2 * half * (i + 1) / n
                f = Straight(x0, x1, side * y0 if side > 0 else -y1)
                top = ceiling if past else -1.1 + .75 * wobble(i * .8 + y0 * 3, side)
                door = 1.5 if (i + int(y0)) % 3 == 1 else 0.0
                wall(m[pick(f.mid, side)], f, 0.0, y1 - y0, CELLAR - .3, top, door, CELLAR - .3, -3.1)
                m[pick(f.mid, side)].box(K.local, x0 - .2, x0 + .2, side * (y0 + y1) / 2 - (y1 - y0) / 2 - .09, side * (y0 + y1) / 2 + (y1 - y0) / 2 + .09, CELLAR - .3, top - (0 if past else .5))   # pilaster over the joint
                ragged(m[pick(f.mid, side)], f, .05, y1 - y0 - .05, top, .7, 4, i * 5 + y0 * 9 + side)
                if not past:
                    crust[pick(f.mid, side)].box(f, -f.w / 2, f.w / 2, -.05, y1 - y0 + .05, top - .05, top + .18)
                if pair:
                    for k in range(1 + i % 2):   # low cross walls, some with the pale stone blocks that held the lifts
                        x = x0 + (x1 - x0) * (k + .3) / 2
                        zc = top - 1.5 - 1.6 * abs(wobble(x, y0))
                        a, b = sorted((side * (y1 - .1), side * (pair + .1)))
                        m[pick(x, side)].box(K.local, x - .2, x + .2, a, b, CELLAR, zc)
                        if (i + k) % 3 == 0:
                            place("Block", (x, (a + b) / 2, zc - .1), 90 * (k + 1), .55)
    # curved walls that follow the arena's edge, and the outer wall with its ring of niches
    for bay in range(G.BAYS):
        f = inner(bay)
        x, y = f(0, -5, 0)[:2]
        k = pick(x, y)
        wall(m[k], f, -.15, .75, CELLAR - .3, ceiling if past else -.55, 2.0 if bay % 2 else 0.0, CELLAR - .3, -2.4)
        p = Pier(G.cavea, bay)
        m[k].box(p, -.22, .22, -.3, .6, CELLAR - .3, -.7)
        if bay % 2:
            m[k].box(f, -1.2, 1.2, .7, 1.5, CELLAR, -1.9)
            m[k].box(f, -1.2, 1.2, .0, .8, -2.6, -2.3)
        for d, gap, side_only in ((-2.9, 5, False), (-5.6, 4, True), (-8.2, 7, True)):
            if bay % 20 in (19, 0, 1) and bay % 40 in (39, 0, 1) or side_only and abs(y) < 11.3:
                continue                         # open at the ends, where the long corridors leave
            top = ceiling if past else -.9 + .8 * wobble(bay * .55, d)
            wall(m[k], f, d - .45, d + .35, CELLAR - .3, top, 1.4 if bay % gap == 2 else 0.0, CELLAR - .3, -3.2)
            m[k].box(p, -.2, .2, d - .55, d + .45, CELLAR - .3, top - (0 if past else .5))
            ragged(m[k], f, d - .4, d + .3, top, .55, 3, bay * 2 + d)
            if not past:
                across(crust[k], f, [(d - .5, top - .05), (d + .4, top - .05), (d + .4, top + .16), (d - .5, top + .16)])
    pts = [G.ellipse(G.ARENA[0] + 1.6, G.ARENA[1] + 1.6, TAU * i / 120) for i in range(120)]
    mesh("HypogeumFloor" if past else "CellarFloor", "Ground", joints=False).prism([(x, y, CELLAR - .5) for x, y in pts], [(x, y, CELLAR) for x, y in pts])


def deck():
    """The modern floor over the eastern end."""
    a, b = G.ARENA
    n = 60
    t0 = math.acos(DECK_X / (a + .1))
    arc = [G.ellipse(a + .1, b + .1, -t0 + 2 * t0 * i / n) for i in range(n + 1)]
    m = mesh("Deck", "DeckBoards", joints=False)
    m.prism([(x, y, -.22) for x, y in arc], [(x, y, .06) for x, y in arc])
    s = mesh("DeckFrame", "Steel", joints=False)
    half = arc[-1][1]
    for x in (DECK_X + .15, 24.0, 30.0, 35.5):
        y = b * math.sqrt(max(0.0, 1 - (x / a) ** 2))
        s.box(K.local, x - .12, x + .12, -y, y, -.60, -.23)
        for k in range(-3, 4):
            if abs(k * 5.2) < y - 1 and abs(k) != 0:
                s.box(K.local, x - .11, x + .11, k * 5.2 - .11, k * 5.2 + .11, CELLAR, -.6)
    for y in (-12, -6, 0, 6, 12):
        x = a * math.sqrt(max(0.0, 1 - (y / b) ** 2))
        s.box(K.local, DECK_X, x, y - .09, y + .09, -.45, -.23)
    rail(s, [(DECK_X + .1, -half + (2 * half) * i / 18, .06) for i in range(19)])


def rail(m, pts):
    """Plain modern railing: posts and three bars."""
    for x, y, z in pts:
        m.box(K.local, x - .025, x + .025, y - .025, y + .025, z, z + 1.08)
    for h in (.40, .74, 1.06):
        m.tube([(x, y, z + h) for x, y, z in pts], .022, 6)


def railings():
    for bay in range(G.BAYS):
        s = part("Rails", bay, "Steel", joints=False)
        f = inner(bay)
        ends = [f(u, .45, .12) for u in (-f.w / 2, f.w / 2)]
        onto_stair = all(y > 0 for _, y, _ in ends) and min(x for x, _, _ in ends) < A.HYPO_X[1] + 2.4 and max(x for x, _, _ in ends) > A.HYPO_X[1]
        if f(0, .3, 0)[0] < DECK_X - 1 and bay != 40 and not onto_stair:       # open where the hypogeum stair lands
            rail(s, [f(-f.w / 2 + f.w * i / 2, .45, .12) for i in range(3)])
        if bay in OPEN_STAIRS:                   # round the open stair on the terrace
            e = f.w / 2 - .6
            rail(s, [f(u, 24.8, TERRACE) for u in (-e, -e / 3, e / 3, e)])


def fallen_stones():
    for name, (w, d, h) in (("Block", (1.25, .75, .6)), ("Block_B", (.8, .8, .5)), ("Block_C", (1.7, .6, .45))):
        m = mesh(name, "TravertineOld", joints=False, shared=True, rough=.05, grain=.22)
        m.box(K.local, -w / 2, w / 2, -d / 2, d / 2, 0, h)
    m = mesh("Drum", "TravertineOld", joints=False, shared=True, rough=.03, grain=.25)
    m.lathe([(0, 0), (.44, 0), (.45, .9), (0, .9)], 18)
    names = ("Block", "Block_B", "Block_C", "Drum")
    for _ in range(90):                          # along the inner walkway
        bay = rng.randrange(G.BAYS)
        if bay in AXIAL:
            continue
        f = inner(bay)
        place(rng.choice(names), f(rng.uniform(-2, 2), rng.choice((6.5, 7.2, 20.6)) + rng.uniform(-.4, .4), -.04), rng.uniform(0, 360), rng.uniform(.6, 1.05))
    for _ in range(70):                          # outside, where the south side came down
        bay = rng.choice([b for b in range(43, 80)])
        f = outer(bay)
        v = rng.uniform(-14, -4) if rng.random() < .6 else rng.uniform(10.5, 13)
        z = -.52 if v < -1.9 else -.5 + (v + 1.9) / (G.THIRD + 1.9) * .38 - .05
        place(rng.choice(names), f(rng.uniform(-3, 3), v, z), rng.uniform(0, 360), rng.uniform(.7, 1.2))


def build():
    for bay in range(G.BAYS):
        third_wall(bay)
        inside(bay)
        if bay in G.STANDING:
            outer_wall_damage(bay)
    buttresses()
    fallen_stones()
    cellars()
    deck()
    railings()
    A.hypogeum_stair(False)
    b = A.UPPER_STAIR_BAY
    A.upper_stair(25.0 + .4 * wobble(b, 1))     # the doorway's sill in third_wall
    seats = [b for b in NEW_SEATS if not (b in AXIAL or wobble(b * 1.9, 21) < -.55)]
    if seats:                                   # onto the podium beside the rebuilt seats
        A.podium_stair(seats[0], 2.5 + .7 * wobble(seats[0] * .8, 5) + .45)

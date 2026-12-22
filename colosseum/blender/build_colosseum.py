"""The Colosseum in two states that share one grid (blender/grid.py), built from the kit (blender/kit.py).

    blender -b --factory-startup --python blender/build_colosseum.py -- --state past --export assets/architecture/fbx
    ... --state ruin --export assets/architecture/fbx
    ... --preview renders/previews/past          (Workbench pictures)
    ... --only Outer                             (export only the parts whose names start so)

Axes: metres, Z up, arena floor at 0, long axis on X (+X east entrance, +Y north entrance). Parts that stand in
both states are built by the same calls, so the two line up exactly. Sizes: reference/dimensions.md.

Two local frames per bay, both flat between the pier centres: outer(bay) with v running inwards from the outer
face, and inner(bay) with d running outwards from the arena's edge. u runs along the bay, 0 at its middle.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Vector, noise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grid as G  # noqa: E402
import kit as K  # noqa: E402
import ruin as R  # noqa: E402
import surroundings as S  # noqa: E402
import landmarks as L  # noqa: E402
import access as A  # noqa: E402
from kit import TAU, mesh, place  # noqa: E402
from parts import (ARCHIVOLT, AXIAL, ENT_H, SECTORS, STAIRS, Pier, across, archivolt, band, facing, flights, inner, out_yaw,  # noqa: E402
                   outer, part, ring, under, vault, wall)

STATUE_SLOTS = []


# --------------------------------------------------------------------------
# The outer wall
# --------------------------------------------------------------------------

def shared_parts(stone="Travertine"):
    """Meshes that are placed many times; the front is -Y, the foot at z = 0."""
    L = K.local
    for s, order in enumerate(("tuscan", "ionic", "corinthian")):
        K.column("Column_%s" % order.capitalize(), order, G.STOREY_TOP[s] - ENT_H[s] - G.ARCH_BASE[s], 0.95, stone)
    h = G.STOREY_TOP[3] - ENT_H[3] - G.STOREY_TOP[2] - 2.10
    m = mesh("Pilaster", stone, joints=False, shared=True)
    m.box(L, -.62, .62, -.42, .3, 0, .22)
    m.box(L, -.57, .57, -.36, .3, .22, .40)
    m.box(L, -.48, .48, -.26, .3, .40, h - 1.1)
    m.box(L, -.52, .52, -.30, .3, h - 1.1, h - 1.03)
    m.box(L, -.48, .48, -.26, .3, h - 1.03, h - .14)
    m.box(L, -.68, .68, -.46, .3, h - .14, h)
    for row, (z0, z1, n) in enumerate(((h - 1.02, h - .62, 3), (h - .72, h - .30, 4))):
        for i in range(n):                       # plain leaves
            x = (i - (n - 1) / 2) * .34
            m.prism([(x - .14, -.25, z0), (x + .14, -.25, z0), (x + .14, -.30, z0), (x, -.33, z0), (x - .14, -.30, z0)],
                    [(x - .08, -.25, z1), (x + .08, -.25, z1), (x + .08, -.42, z1), (x, -.46, z1), (x - .08, -.42, z1)])
    m = mesh("Corbel", stone, joints=False, shared=True)
    for z0, z1, y in ((0, .22, .35), (.22, .44, .62), (.44, .75, .92)):
        m.box(L, -.30, .30, -y, .2, z0, z1)
    m = mesh("Console", stone, joints=False, shared=True)
    m.prism([(-.14, .1, 0), (-.14, -.12, 0), (-.14, -.2, .12), (-.14, -.55, .34), (-.14, -.6, .55), (-.14, .1, .55)],
            [(.14, .1, 0), (.14, -.12, 0), (.14, -.2, .12), (.14, -.55, .34), (.14, -.6, .55), (.14, .1, .55)])


def outer_bay(bay, stone="Travertine", storeys=3, attic=True, fill=None):
    """fill: material that walls up the arches (the ruin's buttress at the east end)."""
    f, p = outer(bay), Pier(G.at, bay)
    new = "New" if stone == "Brick" else ""      # own meshes, since each has one material
    yaw = out_yaw(bay, True)
    w = part("Outer" + new, bay, stone, bevel=0.025)
    trim = part("OuterTrim" + new, bay, "Travertine" if stone == "Travertine" else "TravertineOld", joints=False)
    below = 0.0
    for s in range(storeys):
        base, crown, top = G.ARCH_BASE[s], G.ARCH_CROWN[s], G.STOREY_TOP[s]
        wall(w, f, 0.0, G.PIER_D, below, top, G.ARCH_W, base, crown, cuts=16)
        archivolt(trim, f, 0.0, G.ARCH_W, crown, ARCHIVOLT)
        spring, h, e = crown - G.ARCH_W / 2, G.ARCH_W / 2, f.w / 2
        for side in (-1, 1):                     # imposts, returning into the arch
            for z0, z1, q in ((.50, .36, .05), (.36, .20, .09), (.20, .0, .14)):
                u0, u1 = sorted((side * (h - q), side * (e - .35)))
                trim.box(f, u0, u1, -q, G.PIER_D + .02, spring - z0, spring - z1)
        if s:                                    # pedestal zone: dies under the columns, a moulded parapet between
            for half, v, z0, z1 in ((.82, -.82, below, below + .30), (.70, -.70, below + .30, base - .25), (.82, -.82, base - .25, base)):
                trim.box(p, -half, half, v, .1, z0, z1)
            ring(trim, G.at, bay, 0.0, below, K.foot_moulding(.35, .16))
            ring(trim, G.at, bay, 0.0, base - .28, K.small_cornice(.28, .20))
            if s == 2 or bay not in AXIAL:       # 80 + 76 = the published 156; the axial arches below held other groups
                t = sum(G.span(bay)) / 2
                x, y, _ = G.at(t, 1.15)
                STATUE_SLOTS.append({"bay": bay, "storey": s + 1, "position": [round(x, 3), round(y, 3), base], "yaw": round(out_yaw(bay), 2)})
        place("Column_%s" % ("Tuscan", "Ionic", "Corinthian")[s], p(0, -.22, base), yaw)
        ring(trim, G.at, bay, -.52, top - ENT_H[s], K.entablature(ENT_H[s], .72), back=.7)
        below = top
        if fill:
            wall(part("Infill", bay, fill), f, .25, G.PIER_D - .2, base, crown + .05)
    import arch_numbers; arch_numbers.carve(bay, stone)       # the entrance number over the ground-floor arch
    # two steps all round, on the piazza's paving
    for k in range(2):
        band(part("Steps" + new, bay, stone, bevel=0.02), G.at, bay, -2.0 + .45 * k, 0.4, -.50 + .25 * k, -.25 + .25 * k)


    if not attic:
        return
    # attic: a large window in every second bay, a small one low down in the others
    z0, top = G.STOREY_TOP[2], G.STOREY_TOP[3]
    a = part("Attic", bay, stone, bevel=0.025)
    if bay % 2 == 0:
        wall(a, f, 0.0, 1.9, z0, top, 1.50, 37.80, 40.30, arch=False)
        for u0, u1, za, zb in ((-.98, -.75, 37.8, 40.3), (.75, .98, 37.8, 40.3), (-.98, .98, 40.3, 40.55), (-1.05, 1.05, 37.6, 37.8)):
            trim.box(f, u0, u1, -.10, .1, za, zb)
    else:
        wall(a, f, 0.0, 1.9, z0, top, .95, 34.35, 35.35, arch=False)
    ring(trim, G.at, bay, 0.0, z0, K.foot_moulding(.40, .22))
    ring(trim, G.at, bay, 0.0, z0 + 1.80, K.small_cornice(.30, .22))
    trim.box(p, -.75, .75, -.48, .1, z0, z0 + .35)
    trim.box(p, -.66, .66, -.40, .1, z0 + .35, z0 + 1.80)
    trim.box(p, -.75, .75, -.52, .1, z0 + 1.80, z0 + 2.10)
    place("Pilaster", p(0, 0, z0 + 2.10), yaw)
    ring(trim, G.at, bay, -.28, top - ENT_H[3], K.entablature(ENT_H[3], .95), back=.4)
    for k in range(3):
        place("Corbel", f((k - 1) * 2.15, 0.0, 42.60), out_yaw(bay))
    for k in range(6):
        place("Console", f((k - 2.5) * f.w / 6, -.28, top - ENT_H[3] + .87), out_yaw(bay))


def attic_ornaments(bay):
    """What only the finished building had: gilded shields, masts."""
    f = outer(bay)
    if "Shield" not in K.OBJECTS:
        m = mesh("Shield", "Gilded", joints=False, shared=True, smooth=50.0)
        prof = [(0, .0), (1.30, .0), (1.30, .08), (1.18, .13), (1.10, .09), (.95, .15), (.60, .25), (.42, .28), (.40, .36), (.30, .42), (.15, .47), (0, .48)]
        m.lathe(prof, 40)
        m.v = [(x, -z - .05, y) for x, y, z in m.v]
        m = mesh("Mast", "Wood", joints=False, shared=True)
        m.lathe([(0, 0), (.21, 0), (.20, 6.0), (.15, 12.4), (0, 12.4)], 12)
        for z in (.6, 5.6, 11.6):
            m.lathe([(0, z), (.235, z), (.235, z + .16), (0, z + .16)], 12)
    if bay % 2:
        place("Shield", f(0, 0, 39.60), out_yaw(bay))
    for k in range(3):
        place("Mast", f((k - 1) * 2.15, -.62, 43.35), out_yaw(bay))


# --------------------------------------------------------------------------
# Corridors behind it
# --------------------------------------------------------------------------

def corridors(bay, past, first=3, second=3):
    """first, second: how many storeys of the outer and of the inner corridor there are."""
    stone, f = "Travertine" if past else "TravertineOld", outer(bay)
    s1, t1, s2 = G.SECOND, G.SECOND + G.SECOND_T, G.THIRD
    m = part("Second", bay, stone, bevel=0.02)
    v = part("Vaults", bay, "Stucco" if past else "Tufa", joints=False)
    fl = part("Floors", bay, "Floor" if past else "FloorOld", joints=1.0)
    tops = (G.FLOORS[1] - .15, G.FLOORS[2] - .15, 30.40)
    for s in range(second):
        crown = (6.80, 18.80, 28.80)[s]
        # upstairs the floor slab below runs through the doorway (its top is the floor there): no sill of its own,
        # whose top lay in the slab's top and flickered against it (flick37)
        wall(m, f, s1, t1, G.FLOORS[s] - (.15 if s else 0.0), tops[s], 3.90, G.FLOORS[s] - (.15 if s else 0.0), crown)
        if s < 2:
            if s < first:
                vault(v, f, G.PIER_D, s1, (7.25, 19.35)[s], tops[s])
            vault(v, f, t1, s2, (7.25, 19.35)[s], tops[s])
            v0 = G.PIER_D if s < first else s1
            across(fl, f, [(v0, tops[s]), (s2 + .05, tops[s]), (s2 + .05, tops[s] + .15), (v0, tops[s] + .15)])
        elif past:                               # plastered ceilings under the timber gallery
            across(v, f, [(G.PIER_D, 31.0), (s1, 30.2), (s1, 30.4), (G.PIER_D, 31.2)])
            if bay in A.GALLERY_STAIRS:          # open over the stair's upper part (access.gallery_stair)
                c, zc = 12.3, 28.95 - .2 * (12.3 - t1) / (s2 - t1)
                across(v, f, [(t1, 28.95), (c, zc), (c, zc + .15), (t1, 29.1)])
                across(v, f, [(c, zc), (s2, 28.75), (s2, 28.9), (c, zc + .15)], None, f.true(A.GALLERY_CUT, 13.1))
            else:
                across(v, f, [(t1, 28.95), (s2, 28.75), (s2, 28.9), (t1, 29.1)])


def third_wall(bay):
    f = outer(bay)
    m = part("Third", bay, "Travertine", bevel=0.02)
    v0, v1 = G.THIRD, G.THIRD + G.THIRD_T
    # the storeys meet 5 mm under the second floor: in the upper doorway the lower storey's top is the threshold, and
    # the floors on both sides run 0.05-0.3 m into the wall at the floor's level; level with them it flickered
    # against them (the tops of the double flights, flick37)
    meet = (G.FLOORS[0], G.FLOORS[1] - .005, G.FLOORS[2])
    for s in range(2):
        wall(m, f, v0, v1, meet[s], meet[s + 1], 3.40, meet[s], (6.60, 18.40)[s])
    # the wall behind the seats, published as 5 m above them with doors and windows
    c = part("CaveaWall", bay, "Marble", bevel=0.015)
    if bay % 2 == 0:
        # the sill 5 mm under the third walkway and the corridor's top step, which both run into the doorway (flick37)
        wall(c, f, v0, v1, G.FLOORS[2], G.GALLERY_Z - .5, 1.40, G.WALKS[2][2] - .005, 27.00, arch=False)
        for k in range(6):                   # steps up from the corridor
            z = G.FLOORS[2] + .2 * (k + 1)
            part("Floors", bay, "Floor", joints=1.0).box(f, -1.1, 1.1, v0 - .30 * (6 - k), v0 + .02, G.FLOORS[2], z)
    else:
        wall(c, f, v0, v1, G.FLOORS[2], G.GALLERY_Z - .5, 1.10, 26.0, 27.60, arch=False)


# --------------------------------------------------------------------------
# Seating and what carries it
# --------------------------------------------------------------------------

def tier_outline(k, skip=0, under=.75):
    """(d, z) outline of one block of rows: stepped above, sloping below."""
    d, z, n, h = G.TIERS[k]
    foot = (G.PODIUM_Z, G.TIERS[1][1], G.WALKS[1][2])[k]
    pts = [(d + skip * G.ROW_D, foot)]
    for i in range(skip, n):
        pts += [(d + i * G.ROW_D, z + i * h), (d + (i + 1) * G.ROW_D, z + i * h)]
    end = d + n * G.ROW_D
    drop = z + (n - 1) * h
    return pts + [(end, drop - h - under), (d + skip * G.ROW_D, foot - under)]


def stepped(m, f, pts, skip=0, holes=()):
    """Seating block as convex slices, one per row, so every face stays simple. holes: (first row, last row, u0, u1)
    of the tier, u in true metres from the bay's middle: those rows are left open there (a vomitorium's mouth)."""
    top, (d1, z1), (d0, z0) = pts[:-2], pts[-2], pts[-1]

    def low(d):
        return z0 + (z1 - z0) * (d - d0) / (d1 - d0)

    for i in range(1, len(top) - 1, 2):
        (a, z), (b, _) = top[i], top[i + 1]
        row, outline = skip + (i - 1) // 2, [(a, low(a)), (b, low(b)), (b, z), (a, z)]
        cut = [(u0, u1) for r0, r1, u0, u1 in holes if r0 <= row <= r1]
        if not cut:
            across(m, f, outline)
            continue
        u0, u1 = cut[0]
        v = (a + b) / 2
        across(m, f, outline, None, f.true(u0, v))
        across(m, f, outline, f.true(u1, v), None)


def seating(bay):
    f, p = inner(bay), Pier(G.cavea, bay)
    m = part("Cavea", bay, "Marble", bevel=0.018, joints=1.0)
    holes = [[(r0, r1, u0, u1) for k, r0, r1, u0, u1 in G.slots(bay) if k == tier] for tier in range(3)]
    stepped(m, f, tier_outline(0), 0, holes[0])
    stepped(m, f, tier_outline(1, skip=1), 1, holes[1])
    stepped(m, f, tier_outline(2), 0, holes[2])
    for (d0, d1, z), thick in zip(G.WALKS, (.75, .75, .75)):
        d1 = min(d1, G.CAVEA_D - G.THIRD_T)
        across(m, f, [(d0, z - thick), (d1 + .1, z - thick), (d1 + .1, z), (d0, z)])
    # the wall above the first walkway, with doorways
    b = part("Balteus", bay, "Marble", bevel=0.015)
    d, z = G.TIERS[1][0], G.TIERS[1][1]
    door = bay in G.DOORS
    # the doorway's sill 5 mm under the first walkway, whose slab runs 0.1 m into the wall (level, they flickered: flick37)
    wall(b, f, d, d + G.ROW_D, 11.36, z, 1.40 if door else 0.0, G.WALKS[0][2] - .005, 15.35, arch=False)   # foot 1 cm into the floor slab
    t = part("MarbleTrim", bay, "Marble", joints=False)
    ring(t, G.cavea, bay, d, z - .265, K.small_cornice(.26, .14))       # 5 mm under the wall's top, which covers its back
    if door:
        for u0, u1, za, zb in ((-.90, -.70, 13.26, 15.35), (.70, .90, 13.26, 15.35), (-.98, .98, 15.35, 15.50)):
            t.box(f, f.true(u0, d), f.true(u1, d), d - .08, d + .1, za, zb)
        for k in range(7):                       # down to the second floor (the eighth riser lands on its floor)
            za = G.WALKS[0][2] - (k + 1) * (G.WALKS[0][2] - G.FLOORS[1]) / 8
            part("Floors", bay, "Floor", joints=1.0).box(f, -f.true(1.2, d), f.true(1.2, d), d + G.ROW_D + .3 * k, d + G.ROW_D + .3 * (k + 1), 11.40, za)
    # stairs on every second pier line: a half step before each row
    if bay % 2:
        s = part("Aisles", bay, "Marble", bevel=0.012, joints=False)
        half = G.AISLE / 2
        for k, (td, tz, n, h) in enumerate(G.TIERS):
            foot = (G.PODIUM_Z + .30, None, G.WALKS[1][2])[k]
            if foot is not None:                 # up to the first row
                c = max(2, round((tz - foot) / .22))
                for i in range(1, c):
                    s.box(p, -half, half, td - .28 * (c - i), td + .02, foot - .02, foot + (tz - foot) * i / c)
            for i in range(1, n):
                r = td + i * G.ROW_D
                s.box(p, -half, half, r - .36, r + .01, tz + (i - 1) * h - .02, tz + (i - .5) * h)
        # along the wall above the first walkway, away from the doorways
        side = -1 if (bay + 1) % G.BAYS in G.DOORS else 1
        rise, c = z - G.WALKS[0][2], 13
        s.box(p, -half, half, d - .85, d + .01, G.WALKS[0][2] - .02, z)
        for i in range(1, c):
            u0, u1 = sorted((side * (half + .27 * (c - 1 - i)), side * (half + .27 * (c - i))))
            s.box(p, u0, u1, d - .85, d + .01, G.WALKS[0][2] - .02, G.WALKS[0][2] + rise * i / c)


def substructure(bay):
    """Radial walls, the inner ring walls and the stairs under the seats."""
    f, p = inner(bay), Pier(G.cavea, bay)
    m = part("Radial", bay, "Stucco", bevel=0.0)
    half, end = .45, G.CAVEA_D - G.THIRD_T

    for d0, d1 in ((G.RING5 + .6, 19.0), (G.RING4 + .7, end)):
        n = max(3, round((d1 - d0) / 1.2))
        line = [(d0 + (d1 - d0) * i / n) for i in range(n + 1)]
        # One solid per run of wall, with no top: the top lies against the seating's underside. As 1.2 m blocks,
        # their hidden tops and ends caught sunlight in Lumen's coarse cards and lit the passage ceilings
        # (film 2, 14-23 s: a bright strip over the west gate passage)
        side = [(d0, 0.0), (d1, 0.0)] + [(d, under(d)) for d in reversed(line)]
        k = len(side)
        a, b = [p(-half, d, z) for d, z in side], [p(half, d, z) for d, z in side]
        m.solid(a + b, [tuple(range(k - 1, -1, -1)), tuple(range(k, 2 * k)), (0, 1, k + 1, k), (1, 2, k + 2, k + 1), (k - 1, 0, k, 2 * k - 1)])
    axial = bay in AXIAL
    if bay in G.PODIUM_STAIRS:                   # the podium stair climbs through it (access.podium_stair): narrower, taller
        wall(m, f, G.RING5, G.RING5 + .6, 0.0, under(G.RING5), 1.7, 0.0, 4.9)
    else:
        wall(m, f, G.RING5, G.RING5 + .6, 0.0, under(G.RING5), 2.6 if not axial else 3.6, 0.0, 3.0 if not axial else 3.4, arch=not axial)
    wall(m, f, G.RING4, G.RING4 + .7, 0.0, 11.35, 0.0 if bay in STAIRS else 3.2, 0.0, 5.5)
    fl = part("Floors", bay, "Floor", joints=1.0)
    if bay not in STAIRS:
        across(fl, f, [(G.RING4, 11.35), (end + .3, 11.35), (end + .3, 11.75), (G.RING4, 11.75)])   # into the wall: the two frames leave a slit
    else:
        flights(bay, "Floor", "Stucco")
    if bay in G.PODIUM_STAIRS:
        A.podium_stair_past(bay)
    if bay in G.IMA_STAIRS:
        A.ima_stair(bay)
    if bay in G.MEDIA_STAIRS:
        A.media_stair(bay)


def podium(bay):
    f, p = inner(bay), Pier(G.cavea, bay)
    gate, box_, hatch = bay in (0, 40), bay in (20, 60), bay % 6 == 3
    m = part("Podium", bay, "Marble", bevel=0.015)
    z = G.PODIUM_Z
    wall(m, f, 0.0, .9, -.5, z - .45, *((4.2, 0.0, 3.35) if gate else (1.25, 0.0, 2.0) if hatch else (0.0, 0.0, 0.0)), arch=False)
    band(m, G.cavea, bay, 0.0, G.PODIUM_D, z - .45, z, cuts=1)
    band(m, G.cavea, bay, 2.75, G.PODIUM_D, z, z + .30, cuts=1)
    if not gate:
        wall(m, f, G.RING6, G.PODIUM_D, 0.0, z - .45)
    t = part("MarbleTrim", bay, "Marble", joints=False)
    if not gate:
        ring(t, G.cavea, bay, 0.0, 0.0, K.foot_moulding(.42, .16), cuts=1) if not hatch else None
    ring(t, G.cavea, bay, 0.0, z - .505, K.small_cornice(.50, .34))      # 5 mm under the podium's floor, which covers its back
    # coloured facing between white frames
    e = f.w / 2
    c = part("PodiumPanels", bay, ("Giallo", "Pavonazzetto")[bay * SECTORS // G.BAYS % 2], bevel=0.008, joints=False)
    cells = [(-.94, -.36), (.36, .94)] if hatch else [(-.94, -.36), (-.28, .28), (.36, .94)]
    for a, b in [] if gate else cells:
        c.box(f, a * e, b * e, -.035, .05, .75, 3.05)
        for u0, u1, za, zb in ((a, b, .66, .75), (a, b, 3.05, 3.14)):
            t.box(f, u0 * e - .06, u1 * e + .06, -.06, .05, za, zb)
        for u in (a, b):
            t.box(f, u * e - .06, u * e + .06, -.06, .05, .75, 3.05)
    if hatch:
        g = part("Grilles", bay, "Wood", joints=False)
        g.box(f, -f.true(.62, 0), f.true(.62, 0), .30, .42, 0.0, 2.0)
        for k in range(4):
            g.box(f, -f.true(.62, 0), f.true(.62, 0), .26, .31, .25 + .5 * k, .37 + .5 * k)
    # parapet: marble sill and bronze lattice
    band(t, G.cavea, bay, .12, .42, z, z + .34, cuts=2)
    if not box_:
        b = part("Railing", bay, "Bronze", joints=False)
        band(b, G.cavea, bay, .24, .31, z + .86, z + .93, cuts=2)
        n = 12
        for i in range(n):
            u0, u1 = -e + f.w * i / n, -e + f.w * (i + 1) / n
            for a, q in ((u0, u1), (u1, u0)):
                b.prism([f(a - .018, .26, z + .34), f(a + .018, .26, z + .34), f(q + .018, .26, z + .87), f(q - .018, .26, z + .87)],
                        [f(a - .018, .29, z + .34), f(a + .018, .29, z + .34), f(q + .018, .29, z + .87), f(q - .018, .29, z + .87)])
        if "Bench" not in K.OBJECTS:
            s = mesh("Bench", "Marble", bevel=0.01, joints=False, shared=True)
            s.box(K.local, -.36, .36, -.22, .24, .36, .44)
            for x in (-.30, .20):
                s.box(K.local, x, x + .10, -.18, .20, 0, .36)
        if not gate:
            for d, h in ((1.9, 0.0), (3.4, .30)):
                n = int(f.width(d) // .84)
                for i in range(n):
                    u = f.true((i - (n - 1) / 2) * .84, d)
                    q = f(u, d, z + h)
                    if bay % 2 and u > f.w / 2 - 1.2 or not bay % 2 and u < -f.w / 2 + 1.2:
                        continue                 # foot of the stairs
                    place("Bench", q, facing(*[-k for k in G.normal(*G.ARENA, sum(G.span(bay)) / 2)]))
    else:
        imperial_box(f, bay)
    # poles that carried the net against the animals, in front of the wall
    if "NetPole" not in K.OBJECTS:
        s = mesh("NetPole", "Wood", joints=False, shared=True)
        s.lathe([(0, 0), (.13, 0), (.10, 4.6), (0, 4.6)], 10)
        g = mesh("NetPole_Tip", "Gilded", joints=False, shared=True)
        g.lathe([(0, 4.6), (.15, 4.6), (.17, 4.75), (.10, 4.9), (.12, 5.0), (.06, 5.15), (0, 5.2)], 12)
    if bay % 2 and not gate and not A.over_hatch(*p(0, -1.6, 0)[:2]):     # none over the hypogeum stair's hatch
        q = p(0, -1.6, 0)
        if bay in NET_POLE_SHIFT:                # off the west gate's axis, so the way out onto the sand is clear
            t = G.PIERS[bay] + NET_POLE_SHIFT[bay] * (G.PIERS[bay] - G.PIERS[bay - 1])
            q = (*G.cavea(t, -1.6)[:2], 0.0)
        place("NetPole", q)
        place("NetPole_Tip", q)


# Net poles moved along the net line, in bays (negative: towards the lower pier numbers). The pole of bay 39 stood
# 1 m off the west gate's axis, in the view of anyone coming out; it now stands on pier 38, matching pier 41's pole
# on the gate's other side, and the pole of bay 37 moves half a bay to even out the spacing towards pier 35.
NET_POLE_SHIFT = {39: -1.0, 37: -0.5}


# the south box, where the emperor sits in the past view
EMPEROR_BAY = 60


def imperial_box(f, bay):
    """The emperor's place on the short axis (north) and the one facing it: an estimate, after the general
    descriptions of a raised box there."""
    z = G.PODIUM_Z
    m = mesh("Pulvinar_%d" % bay, "Marble", bevel=0.015, joints=False)
    m.box(f, -2.9, 2.9, .45, 5.15, z, z + .8)
    for k in range(3):
        m.box(f, 2.9 + .3 * k, 3.2 + .3 * k, 1.2, 3.6, z, z + .8 - .27 * (k + 1) + .07)
    K.column("BoxColumn", "corinthian", 3.9, .40, "Marble", "Giallo")
    t = sum(G.span(bay)) / 2
    for u in (-2.5, 2.5):
        for d in (.85, 4.7):
            place("BoxColumn", f(u, d, z + .8), out_yaw(bay) + 180)
            place("BoxColumn_Shaft", f(u, d, z + .8), out_yaw(bay) + 180)
    top = z + 4.7
    for z0, z1, q in ((top, top + .22, 0.0), (top + .22, top + .42, .05), (top + .42, top + .62, .28)):
        m.box(f, -2.75 - q, 2.75 + q, .60 - q, 4.95 + q, z0, z1)
    m.prism([f(-3.0, .35, top + .62), f(3.0, .35, top + .62), f(0, .35, top + 1.55)], [f(-3.0, 5.2, top + .62), f(3.0, 5.2, top + .62), f(0, 5.2, top + 1.55)])
    c = mesh("Curtain_%d" % bay, "Purple", joints=False)
    for a, b, d in ((-2.35, -1.55, 4.7), (1.55, 2.35, 4.7), (-1.4, 1.4, 4.85)):
        n = 24
        pts = [(a + (b - a) * i / n, d + .05 * math.sin(i * 2.1)) for i in range(n + 1)]
        outline = pts + [(u, v + .03) for u, v in reversed(pts)]
        for i in range(n):
            q = [pts[i], pts[i + 1], (pts[i + 1][0], pts[i + 1][1] + .03), (pts[i][0], pts[i][1] + .03)]
            c.prism([f(u, v, z + .82) for u, v in q], [f(u, v, top) for u, v in q])
    if bay == EMPEROR_BAY:
        return t                 # Hadrian's statue brings its own seat (ue/scripts/build_scene.py place_emperor)
    s = mesh("Throne_%d" % bay, "Gilded", bevel=0.01, joints=False)
    s.box(f, -.42, .42, 2.2, 2.95, z + 1.10, z + 1.22)
    s.box(f, -.42, .42, 2.85, 2.97, z + 1.22, z + 2.15)
    for u in (-.42, .32):
        for d in (2.2, 2.85):
            s.box(f, u, u + .10, d, d + .10, z + .8, z + 1.10)
        s.box(f, u, u + .10, 2.2, 2.9, z + 1.42, z + 1.50)
    return t


def upper_wall_front(bay):
    """Architectural facing on the wall behind the seats: a framed doorway or a niche, pilasters, cornice."""
    f = inner(bay)
    d, z = G.CAVEA_D - G.THIRD_T, G.WALKS[2][2]
    t = part("MarbleTrim", bay, "Marble", joints=False)
    if "Doorway" not in K.OBJECTS:
        m = mesh("Doorway", "Marble", bevel=0.008, joints=False, shared=True)
        L = K.local
        for x in (-.95, .95):
            m.box(L, x - .25, x + .25, -.42, .05, 0, .30)
        m.box(L, -1.25, 1.25, -.40, .05, 2.75, 2.95)
        m.box(L, -1.22, 1.22, -.36, .05, 2.95, 3.12)
        m.box(L, -1.38, 1.38, -.55, .05, 3.12, 3.26)
        m.prism([(-1.38, -.50, 3.26), (1.38, -.50, 3.26), (0, -.50, 3.85)], [(-1.38, .05, 3.26), (1.38, .05, 3.26), (0, .05, 3.85)])
        K.column("DoorColumn", "corinthian", 2.45, .27, "Marble", "Cipollino")
        m = mesh("Niche", "Marble", bevel=0.008, joints=False, shared=True)
        for x0, x1, z0, z1 in ((-.80, -.55, 1.45, 3.35), (.55, .80, 1.45, 3.35), (-.95, .95, 3.20, 3.42), (-.95, .95, 1.38, 1.60)):
            m.box(L, x0, x1, -.14, .05, z0, z1)
        m = mesh("WallPanel", "Giallo", bevel=0.006, joints=False, shared=True)
        m.box(L, -.50, .50, -.03, .03, 1.45, 3.55)
    yaw = facing(*[-k for k in G.normal(*G.ARENA, sum(G.span(bay)) / 2)])
    q = f(0, d, z)
    place("Doorway" if bay % 2 == 0 else "Niche", q, yaw)
    if bay % 2 == 0:
        for u in (-.95, .95):
            for n in ("DoorColumn", "DoorColumn_Shaft"):
                place(n, f(f.true(u, d), d - .20, z + .30), yaw)
    for u in (-2.05, 2.05):
        place("WallPanel", f(f.true(u, d), d, z), yaw)
    pier = Pier(G.cavea, bay)
    for half, v, z0, z1 in ((.36, .16, z, z + .30), (.28, .10, z + .30, 28.0), (.36, .16, 28.0, 28.3)):
        t.box(pier, -half, half, d - v, d + .05, z0, z1)
    ring(t, G.cavea, bay, d, z, K.foot_moulding(.25, .08)) if bay % 2 else None
    # its top 5 mm under the gallery's floor, which covers its buried back (level, they flickered: flick37)
    ring(t, G.cavea, bay, d, 28.295, K.entablature(1.10, .55), cuts=2)


def gallery(bay):
    f, p = inner(bay), Pier(G.cavea, bay)
    z, front = G.GALLERY_Z, G.CAVEA_D - G.THIRD_T
    col = front + .75
    w = part("GalleryWood", bay, "Wood", bevel=0.0, joints=False)
    m = part("GalleryStone", bay, "Marble", bevel=0.012, joints=False)
    if bay in A.GALLERY_STAIRS:                  # the stair from the third storey comes up behind the colonnade
        c = G.CAVEA_D - .05
        across(m, f, [(front, z - .5), (c, z - .5), (c, z), (front, z)])
        across(m, f, [(c, z - .5), (G.GALLERY_D, z - .5), (G.GALLERY_D, z), (c, z)], None, f.true(A.GALLERY_CUT, 39.3))
        A.gallery_stair(bay)
    else:
        across(m, f, [(front, z - .5), (G.GALLERY_D, z - .5), (G.GALLERY_D, z), (front, z)])
    for i in range(G.GALLERY_ROWS):
        d, top = G.GALLERY_D + i * G.ROW_D, z + (i + 1) * G.GALLERY_H
        w.prism([f(-f.w / 2, v, h) for v, h in ((d, top - .5), (d + G.ROW_D, top - .5), (d + G.ROW_D, top), (d, top))],
                [f(f.w / 2, v, h) for v, h in ((d, top - .5), (d + G.ROW_D, top - .5), (d + G.ROW_D, top), (d, top))])
        if bay % 2 and i:
            w.box(p, -.5, .5, d - .36, d + .01, top - G.GALLERY_H - .02, top - G.GALLERY_H / 2)
    last = G.GALLERY_D + G.GALLERY_ROWS * G.ROW_D
    back = G.CAVEA_D + G.THIRD - 1.9
    topz = z + G.GALLERY_ROWS * G.GALLERY_H
    across(w, f, [(last, topz - .4), (back, topz - .4), (back, topz), (last, topz)])
    # colonnade
    under = G.ROOF_Z - .6
    h = under - .9 - z
    for name, stone in (("GalleryColumnA", "Cipollino"), ("GalleryColumnB", "Granite")):
        K.column(name, "corinthian", h, .82, "Marble", stone)
    name = "GalleryColumnA" if bay % 2 else "GalleryColumnB"
    q, yaw = p(0, col, z), out_yaw(bay, True) + 180
    place(name, q, yaw)
    place(name + "_Shaft", q, yaw)
    ring(m, G.cavea, bay, col - .40, under - .9, K.entablature(.9, .45), back=.8, cuts=2)
    e = f.w / 2 - f.true(.60, col)
    m.box(f, -e, e, col - .12, col + .12, z + .82, z + .98)
    m.box(f, -e, e, col - .14, col + .14, z, z + .16)
    for i in range(9):
        u = -e + 2 * e * (i + .5) / 9
        m.box(f, u - .07, u + .07, col - .07, col + .07, z + .16, z + .82)
    # timber ceiling and the roof people stood on; in the roof stairs' bays (access.roof_stair) an opening over the
    # upper flight and the landing's outer half, against the attic, railed on the roof
    hole = None
    if bay in A.ROOF_STAIRS:
        hd, v = A.ROOF_D[2], (A.ROOF_D[2] + back) / 2
        hole = (f.true(A.ROOF_U[0], v), f.true(A.ROOF_U[2], v))
        A.roof_stair(bay)
    for i in range(4):
        u = -f.w / 2 + f.w * (i + .5) / 4
        inside = hole and hole[0] - .14 < u < hole[1] + .14
        w.box(f, u - .14, u + .14, col + .4, hd if inside else back, under - .38, under)
    for d in (41.0, 44.0, 47.0):
        across(w, f, [(d - .16, under - .30), (d + .16, under - .30), (d + .16, under), (d - .16, under)])
    for mesh_, z0_, z1_ in ((w, under, under + .12), (m, under + .12, G.ROOF_Z)):
        if hole is None:
            across(mesh_, f, [(col - .4, z0_), (back, z0_), (back, z1_), (col - .4, z1_)])
            continue
        across(mesh_, f, [(col - .4, z0_), (back, z0_), (back, z1_), (col - .4, z1_)], None, hole[0])
        across(mesh_, f, [(col - .4, z0_), (hd, z0_), (hd, z1_), (col - .4, z1_)], hole[0], hole[1])
        across(mesh_, f, [(col - .4, z0_), (back, z0_), (back, z1_), (col - .4, z1_)], hole[1], None)
    b = part("Railing", bay, "Bronze", joints=False)
    if hole is not None:                         # round the opening, open at the upper flight's top
        rd = hd - .06
        ua, ut = A.ROOF_U[0] - .06, A.ROOF_U[2]
        A.rail(b, [f(f.true(ut + (ua - ut) * k / 4, rd), rd, G.ROOF_Z) for k in range(5)] + [f(f.true(ua, back - .05), back - .05, G.ROOF_Z)])
    for h_ in (.55, 1.05):
        band(b, G.cavea, bay, col - .25, col - .20, G.ROOF_Z + h_ - .05, G.ROOF_Z + h_, cuts=2)
    for i in range(4):
        u = -f.w / 2 + f.w * (i + .5) / 4
        b.box(f, u - .03, u + .03, col - .255, col - .195, G.ROOF_Z, G.ROOF_Z + 1.02)


# --------------------------------------------------------------------------
# Awning, arena, ground
# --------------------------------------------------------------------------

OPENING_D, OPENING_Z = 5.0, 43.0            # edge of the awning's opening (estimate)


def awning():
    """240 ropes from the masts to an oval ring cable, with linen strips hung between them (an estimate:
    ancient authors name masts, ropes and cloth, but no source gives the layout)."""
    ropes = []
    for bay in range(G.BAYS):
        f = outer(bay)
        t0, t1 = G.span(bay)
        for k in range(3):
            u = (k - 1) * 2.15
            x, y, _ = f(u, -.62, 0)
            t = t0 + (t1 - t0) * (u / f.w + .5)
            ix, iy, _ = G.cavea(t, OPENING_D)
            pts = []
            for i in range(17):
                s = i / 16
                z = 55.2 + (OPENING_Z - 55.2) * s - 2.4 * 4 * s * (1 - s) * .5
                pts.append((x + (ix - x) * s, y + (iy - y) * s, z))
            ropes.append(pts)
    r = mesh("Ropes", "Rope", joints=False)
    for n, pts in enumerate(ropes):
        r.tube(pts[::2], .035, 5)
    ring_pts = [p[-1] for p in ropes]
    r.sweep([[(x * (1 + .0012 * math.cos(TAU * j / 6)), y * (1 + .0018 * math.cos(TAU * j / 6)), z + .07 * math.sin(TAU * j / 6)) for j in range(6)] for x, y, z in ring_pts], closed=True)
    for n in range(len(ropes)):
        a, b = ropes[n], ropes[(n + 1) % len(ropes)]
        # games-day colour (reference/festive.md): every fourth strip dyed, saffron, red and purple in turn
        dye = ("Saffron", "Red", "Saffron", "Purple")[n // 4 % 4] if n % 4 == 2 else ""
        m = mesh("Awning%s_%d" % (dye, n * SECTORS // len(ropes)), "Linen" + dye, joints=False, smooth=80.0)
        verts, cols = [], 6
        rows = range(2, 17)
        for i in rows:
            width = math.dist(a[i][:2], b[i][:2])
            for j in range(cols + 1):
                s = -.01 + 1.02 * j / cols   # strips overlap: open slits became white specks on the seats
                sag = width * .16 * 4 * s * (1 - s) * (1 + .25 * math.sin(n * 2.3 + i * .55))
                verts.append(tuple(a[i][q] + (b[i][q] - a[i][q]) * s for q in (0, 1)) + (a[i][2] + (b[i][2] - a[i][2]) * s - .04 - sag,))
        w = cols + 1
        m.solid(verts, [(i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j) for i in range(len(rows) - 1) for j in range(cols)])


TRAPS = [(x, y) for y in (-12.5, -6.5, 6.5, 12.5) for x in (-25, -17, -9, 0, 9, 17, 25) if (x / 34) ** 2 + (y / 18) ** 2 < 1]


def arena_past():
    m = mesh("ArenaSand", "Sand", joints=False, smooth=80.0)
    a, b = G.ARENA
    rings, seg = 46, 220
    verts = [(0.0, 0.0, 0.0)]
    for i in range(1, rings + 1):
        for j in range(seg):
            x, y = G.ellipse(a * i / rings, b * i / rings, TAU * j / seg)
            clear = min([1.0] + [max(0.0, max(abs(x - u), abs(y - v)) - 1.3) for u, v in TRAPS])
            z = .06 * noise.noise((x * .35, y * .35, 0)) + .025 * noise.noise((x * 1.3, y * 1.3, 4))
            verts.append((x, y, .03 + z * clear * min(1.0, (rings - i) / 3)))
    faces = [(0, 1 + j, 1 + (j + 1) % seg) for j in range(seg)]
    for i in range(rings - 1):
        p, q = 1 + i * seg, 1 + (i + 1) * seg
        faces += [(p + j, q + j, q + (j + 1) % seg, p + (j + 1) % seg) for j in range(seg)
                  if not (i + 1 >= A.HATCH_RING and j in A.HATCH_SEG)]       # the hatch over the hypogeum stair
    m.solid(verts, faces)
    w = mesh("ArenaBoards", "Wood", bevel=0.0, joints=False)
    for u, v in TRAPS:
        for i in range(8):
            w.box(K.local, u - 1.0 + .25 * i + .006, u - .75 + .25 * i - .006, v - 1.0, v + 1.0, -.1, .055)
        for x0, x1, y0, y1 in ((-1.12, 1.12, -1.12, -1.01), (-1.12, 1.12, 1.01, 1.12), (-1.12, -1.01, -1.01, 1.01), (1.01, 1.12, -1.01, 1.01)):
            w.box(K.local, u + x0, u + x1, v + y0, v + y1, -.1, .07)
    k = A.HATCH_RING / rings                     # the floor under the sand, open over the hypogeum stair
    inside = [G.ellipse(a * k, b * k, TAU * j / seg) for j in range(seg)]
    w.prism([(x, y, -.45) for x, y in inside], [(x, y, -.12) for x, y in inside])
    edge = [G.ellipse(a + .05, b + .05, TAU * j / seg) for j in range(seg)]
    for j in range(seg):
        if j not in A.HATCH_SEG:
            q = [inside[j], inside[(j + 1) % seg], edge[(j + 1) % seg], edge[j]]
            w.prism([(x, y, -.45) for x, y in q], [(x, y, -.12) for x, y in q])
    for i in range(len(A.HATCH_SEG) + 1):        # timber kerb round the opening
        j = A.HATCH_SEG[0] + i
        x, y = inside[j % seg]
        w.box(K.local, x - .08, x + .08, y - .08, y + .08, -.45, .10)
    # a timber sill over the opening's east edge, where the visitor steps from the stair's landing onto the sand: the sand's
    # bare edge (3-5 cm above the landing) caught the walk
    (x0, y0), (x1, y1) = inside[A.HATCH_SEG[0]], edge[A.HATCH_SEG[0]]
    k = math.hypot(x1 - x0, y1 - y0)
    nx, ny = -(y1 - y0) / k * .25, (x1 - x0) / k * .25
    q = [(x0 - nx, y0 - ny), (x1 - nx, y1 - ny), (x1 + nx, y1 + ny), (x0 + nx, y0 + ny)]      # anticlockwise
    # its top a gentle ramp (6 degrees), flush with the landing on the west (+n) side and with the sand on the east: a flat
    # 7 cm top left 3-7 cm lips that the walk probe's floor sweep started inside (walks at y 20.5 and 20.8 stopped there)
    w.prism([(x, y, -.12) for x, y in q], [(x, y, z) for (x, y), z in zip(q, (.05, .05, .005, .005))])


def ground(bay):
    f = inner(bay)
    fl = part("GroundFloor", bay, "Floor", joints=1.0)
    across(fl, outer(bay), [(0.4, -.5), (G.THIRD, -.5), (G.THIRD, 0.0), (0.4, 0.0)])
    across(fl, f, [(0.0, -.5), (G.CAVEA_D, -.5), (G.CAVEA_D, 0.0), (0.0, 0.0)])
    band(part("Piazza", bay, "Paving", joints=1.0), G.at, bay, -19.5, -1.9, -1.0, -.50)


def boundary_stones(bay):
    if "Cippus" not in K.OBJECTS:
        m = mesh("Cippus", "Travertine", bevel=0.02, joints=False, shared=True)
        m.box(K.local, -.33, .33, -.20, .20, -.3, 1.55)
        pts = [(.33 * math.cos(math.pi * i / 10), 1.55 + .20 * math.sin(math.pi * i / 10)) for i in range(11)]
        m.prism([(x, -.20, z) for x, z in pts], [(x, .20, z) for x, z in pts])
    if bay % 2 == 0:
        place("Cippus", Pier(G.at, bay)(0, -19.1, -.5), out_yaw(bay, True))


def build_past():
    shared_parts()
    for bay in range(G.BAYS):
        outer_bay(bay)
        corridors(bay, True)
        third_wall(bay)
        substructure(bay)
        ground(bay)
        attic_ornaments(bay)
        seating(bay)
        podium(bay)
        upper_wall_front(bay)
        gallery(bay)
        boundary_stones(bay)
    awning()
    arena_past()
    R.cellars(past=True)             # the hypogeum under the floor, and the stair down to it
    A.hypogeum_stair(True)
    import festive                   # a day of games: festoons, hangings, banners (reference/festive.md)
    festive.build()
    import torches                   # iron cressets in the gate passages and corridors (flames and lights in Unreal)
    torches.build()
    A.lamps()                        # the stairwells, their doorways and the hypogeum
    S.build("past")


def build_ruin():
    """The walls that still stand come from the same calls as the whole building's; ruin.py adds the rest."""
    shared_parts("TravertineOld")
    for bay in G.STANDING:
        outer_bay(bay, "TravertineOld", attic=bay < R.ATTIC_END, fill="Brick" if bay in R.WALLED_UP else None)
        corridors(bay, False)
    for bay, (outside, inside) in R.VALADIER.items():        # rebuilt in 1826 in brick, stepping down to the west entrance
        if outside:
            outer_bay(bay, "Brick", storeys=outside, attic=False)
        corridors(bay, False, outside, inside)
    R.build()
    S.build("ruin")


def build(state):
    build_past() if state == "past" else build_ruin()


# --------------------------------------------------------------------------

VIEWS = {"air": ((130, -190, 130), (0, 0, 8), 35), "north": ((40, 165, 2), (0, 60, 20), 24), "arena": ((-30, -6, 1.7), (30, 12, 14), 18),
         "facade": ((18, 112, 1.3), (6, 78, 17), 22), "attic": ((14, 130, 42), (4, 77, 40), 50), "corridor": ((10.0, 72.3, 1.7), (-12, 72.0, 3.0), 18),
         "seats": ((-14, -44, 16.0), (6, 20, 8), 20), "podium": ((10, 6, 1.7), (2, 24, 4.5), 24), "gallery": ((8, -61, 32.6), (-20, 40, 20), 18)}
RUIN_VIEWS = {"east": ((190, 75, 95), (0, 0, 8), 40), "west": ((-185, 28, 12), (-60, 8, 17), 32), "south": ((20, -175, 12), (0, -60, 14), 30), "north": VIEWS["north"],
              "top": ((95, 5, 150), (0, 0, 0), 40), "terrace": ((-12, -47, 16), (8, 20, 6), 20), "cellar": ((-36, 2, 4), (10, 0, -3), 22),
              "fins": ((-30, 36, 14), (10, -50, 14), 24), "forecourt": ((30, -96, 1.3), (-20, -66, 12), 20)}


def preview(prefix, objects, views, state):
    for mesh_name, rows in K.INSTANCES.items():
        src = next((o for o in objects if o.name == mesh_name), None)
        if not src:
            print("no mesh for", mesh_name)
            continue
        for x, y, z, yaw, scale in rows:
            o = bpy.data.objects.new(mesh_name, src.data)
            o.location, o.rotation_euler, o.scale = (x, y, z), (0, 0, math.radians(yaw)), (scale,) * 3
            bpy.context.scene.collection.objects.link(o)
        src.hide_render = True
    colours = {"Travertine": (.78, .72, .60), "Marble": (.90, .88, .84), "Stucco": (.86, .82, .74), "Wood": (.42, .29, .18), "Sand": (.85, .72, .50),
               "Gilded": (.95, .70, .25), "Bronze": (.45, .33, .18), "Giallo": (.85, .62, .30), "Pavonazzetto": (.72, .58, .68), "Linen": (.90, .84, .70),
               "Cipollino": (.55, .66, .56), "Granite": (.60, .56, .54), "Purple": (.36, .08, .25), "Brick": (.62, .38, .28), "Floor": (.70, .64, .54), "FloorOld": (.60, .55, .47), "TravertineOld": (.72, .66, .55), "Concrete": (.48, .43, .37), "Cobbles": (.42, .40, .38),
               "BrickOld": (.50, .34, .25), "Steel": (.25, .25, .26), "DeckBoards": (.80, .74, .63), "Paving": (.62, .58, .50)}
    for o in objects:
        mat = bpy.data.materials.get(o["material"]) or bpy.data.materials.new(o["material"])
        mat.diffuse_color = (*colours.get(o["material"], (.6, .55, .48)), 1)
        o.data.materials.append(mat)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_shadows, sh.show_cavity = "STUDIO", "MATERIAL", True, True
    scene.render.resolution_x, scene.render.resolution_y = 1280, 720
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    cam.data.clip_end = 2000.0
    scene.collection.objects.link(cam)
    scene.camera = cam
    table = VIEWS if state == "past" else RUIN_VIEWS
    for tag in views or table:
        pos, target, cam.data.lens = table[tag]
        cam.location = pos
        cam.rotation_euler = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = "%s_%s.png" % (prefix, tag)
        bpy.ops.render.render(write_still=True)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]

    def opt(name):
        return argv[argv.index(name) + 1] if name in argv else None

    state = opt("--state") or "past"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build(state)
    objects = K.finish() + [S.terrain(state)]
    tris = sorted(((len(o.data.polygons) * max(1, len(K.INSTANCES.get(o.name, []))), o.name) for o in objects), reverse=True)
    print("largest:", ", ".join("%s %dk" % (n, t // 1000) for t, n in tris[:12]), "| total %.2fM" % (sum(t for t, _ in tris) / 1e6))
    if opt("--export"):
        folder = os.path.abspath(opt("--export"))
        K.export(objects, folder, state, opt("--only"))
        path = os.path.join(folder, state, "manifest.json")
        data = json.load(open(path))
        data["statue_slots"] = STATUE_SLOTS if state == "past" else []
        data["landmarks"] = L.LANDMARKS
        import torches
        data["torches"] = torches.SLOTS if state == "past" else []
        with open(path, "w") as fh:
            json.dump(data, fh, indent=1)
    if opt("--preview"):
        preview(os.path.abspath(opt("--preview")), [o for o in objects if not o.get("collision_for")], (opt("--views") or "").split(",") if opt("--views") else None, state)


main()

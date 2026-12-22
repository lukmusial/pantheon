"""The Colosseum's grid: 80 bays, ring walls and storeys, shared by the past and the ruin.

No Blender imports, so it can be tested alone:  python3 blender/grid.py
Numbers and their sources: reference/dimensions.md. Metres, Z up, arena floor at z = 0, long axis on X.
Bays are numbered 0-79 counter-clockwise from +X; bay 0, 20, 40 and 60 hold the axial entrances.
"""

import math
import random

BAYS = 80
OUTER = (94.00, 77.90)        # ring 1 of the survey, outside face
PIER_W, PIER_D = 2.40, 2.70
ARCH_W = 4.20
ARENA = (41.5, 24.0)          # 83 x 48
STOREY_TOP = (10.40, 22.30, 33.65, 48.50)
ARCH_BASE = (0.0, 12.75, 24.25)          # floor of each arch: cornice below + pedestal zone
ARCH_CROWN = (7.05, 19.20, 30.65)
FLOORS = (0.0, 11.75, 23.20)             # corridor floors; the upper arches keep a 1 m parapet (estimate)
SECOND, SECOND_T = 7.40, 2.10            # second wall: face from the outer face (ring 2 of the survey), thickness (estimate)
THIRD, THIRD_T = 14.00, 1.80             # third wall (ring 3)
RING4, RING5, RING6 = 22.1, 8.3, 4.65    # inner walls, metres from the arena's edge (rings 4-6 on the long axis)

# Seating. d = metres out from the arena's edge, measured on the long axis; CAVEA_D is the third wall.
CAVEA_D = 38.5
PODIUM_Z, PODIUM_D = 4.0, 5.2            # height published; depth an estimate
ROW_D, SEAT_W = 0.72, 0.44
# first row's d, its height, number of rows, row height. Rows: 20 and 16 in two parts, as published
TIERS = ((5.20, 4.90, 20, 0.44), (21.80, 15.76, 9, 0.54), (30.10, 21.16, 7, 0.54))
WALKS = ((19.60, 21.80, 13.26), (28.28, 30.10, 20.08), (35.14, 38.50, 24.40))     # walkways: from, to, height
GALLERY_Z = 29.40             # 5 m above the last walkway, as published
GALLERY_ROWS, GALLERY_D, GALLERY_H = 11, 40.20, 0.40     # wooden seats behind the colonnade (estimate)
ROOF_Z, ROOF_ROWS = 39.50, 4  # the colonnade's roof with standing room (estimate)
AISLE = 1.0                   # stairs between wedges, at every second pier (estimate)
DOORS = range(2, 80, 4)       # bays with a doorway from the second floor to the first walkway (estimate)
# Ways onto the seats from below (blender/access.py; reference/circulation.md, after Bomgardner 2021 and Golvin 1988):
#   PODIUM_STAIRS  from the innermost ring corridor (d 5.2-8.3) up onto the podium: twelve, two groups of six about
#                  the east and west gates
#   IMA_STAIRS     from the middle ring corridor (d 19.0-22.1) up through vomitoria onto the lower part of the first
#                  maenianum: sixteen, symmetric about both axes, every fourth bay
#   MEDIA_STAIRS   from the second floor up through vomitoria onto the walkway at the top of the second maenianum
#                  (the media cavea's praecinctio): sixteen, every fourth bay
# The bays are our choice within those rules (estimate).
PODIUM_STAIRS = (75, 77, 79, 1, 3, 5, 35, 37, 39, 41, 43, 45)
IMA_STAIRS = tuple(b for b in range(6, 80, 4) if b not in (38, 42, 78))
MEDIA_STAIRS = (4, 8, 12, 16, 24, 28, 32, 36, 44, 48, 52, 56, 64, 68, 72, 76)


def slots(bay):
    """The openings these stairs cut through the rows of a bay: (tier, first row, last row, u0, u1), u in true metres
    along the row from the bay's middle (build_colosseum.seating leaves them out; tools/crowd_places.py empties the
    places over them)."""
    out = []
    if bay in PODIUM_STAIRS:
        out.append((0, 0, 3, -.65, .65))       # rows 0-3: the stair passes under row 4 with 1.8 m clear
    if bay in IMA_STAIRS:
        out.append((0, 4, 7, -.65, .65))
    if bay in MEDIA_STAIRS:
        out.append((2, 0, 4, .15, 1.50))
    return out


# No spectators in the imperial boxes (build_colosseum.imperial_box, 3.8 m wide, to 5.15 m from the arena) or on the
# four rows right behind them: |x| and d (row front) below these. A cheering ghost there stood through the box's
# back curtain, behind Hadrian's head (film 2, frames 3195-3250).
BOX_CLEAR = (3.0, 7.7)


# Arch numbers rise counter-clockwise from the south entrance (bay 60): I-XIX, east entrance (bay 0),
# XX-XXXVIII, north entrance (bay 20), XXXIX-LVII, west entrance (bay 40), LVIII-LXXVI. The outer wall stands
# from XXIII to LIV: with the north entrance 33 arches, bays 4 to 36, 16 on each side of it.
STANDING = range(4, 37)


def arch_number(bay):
    """1-76 for a numbered arch, None for the four axial entrances."""
    k = (bay - 60) % BAYS
    return None if k % 20 == 0 else k - k // 20


def ellipse(a, b, t):
    return a * math.cos(t), b * math.sin(t)


def normal(a, b, t):
    nx, ny = b * math.cos(t), a * math.sin(t)
    k = math.hypot(nx, ny)
    return nx / k, ny / k


def _bay_edges(n=20000):
    """Parameter t of the 80 pier centres: equal lengths along the outer ellipse, an arch on each axis."""
    a, b = OUTER
    ts = [2 * math.pi * i / n for i in range(n + 1)]
    run, pts = [0.0], [ellipse(a, b, t) for t in ts]
    for p, q in zip(pts, pts[1:]):
        run.append(run[-1] + math.dist(p, q))
    total, out, j = run[-1], [], 0
    for i in range(BAYS):
        want = total * (i + 0.5) / BAYS
        while run[j + 1] < want:
            j += 1
        out.append(ts[j] + (ts[j + 1] - ts[j]) * (want - run[j]) / (run[j + 1] - run[j]))
    return out, total


PIERS, PERIMETER = _bay_edges()
ARC_T = [2 * math.pi * i / 4000 for i in range(4001)]        # running length along the outer wall
ARC_S = [0.0]
for _a, _b in zip(ARC_T, ARC_T[1:]):
    ARC_S.append(ARC_S[-1] + math.dist(ellipse(*OUTER, _a), ellipse(*OUTER, _b)))


def span(bay):
    """Parameters t of the pier centres on the two sides of a bay."""
    return PIERS[bay - 1] - (2 * math.pi if bay == 0 else 0.0), PIERS[bay]


def at(t, offset, z=0.0):
    """A point `offset` metres inside (positive) the outer face, along the outer wall's normal at t."""
    x, y = ellipse(*OUTER, t)
    nx, ny = normal(*OUTER, t)
    return x - nx * offset, y - ny * offset, z


def cavea(t, d, z=0.0):
    """d metres out from the arena's edge: between the arena's ellipse and the third wall the rows spread
    evenly, so that radial walls and stairs line up with the outer piers; beyond it they follow the outer wall."""
    if d > CAVEA_D:
        return at(t, THIRD - (d - CAVEA_D), z)
    ax, ay = ellipse(*ARENA, t)
    ox, oy, _ = at(t, THIRD)
    k = d / CAVEA_D
    return ax + (ox - ax) * k, ay + (oy - ay) * k, z


def seating_rows():
    """(d of the front edge, height, tier) of each row: 0-2 marble, 3 gallery, 4 standing on its roof."""
    out = [(d + i * ROW_D, z + i * h, k) for k, (d, z, n, h) in enumerate(TIERS) for i in range(n)]
    out += [(GALLERY_D + i * ROW_D, GALLERY_Z + (i + 1) * GALLERY_H, 3) for i in range(GALLERY_ROWS)]
    return out + [(CAVEA_D + 1.0 + i * 1.2, ROOF_Z, 4) for i in range(ROOF_ROWS)]


def seats(seed=80):
    """Every spectator: (x, y, z, yaw towards the arena in degrees, tier, random 0-1)."""
    rng, out = random.Random(seed), []
    rows = [(1.9, PODIUM_Z, 0), (3.4, PODIUM_Z + 0.3, 0)] + seating_rows()      # chairs on the podium first
    for i, (d, z, tier) in enumerate(rows):
        width = SEAT_W * (1.9 if i < 2 else 1.0)
        for bay in range(BAYS):
            if i < 2 and bay in (0, 20, 40, 60):
                continue                                                        # gates and the imperial boxes
            t0, t1 = span(bay)
            p, q = cavea(t0, d + 0.3), cavea(t1, d + 0.3)
            w = math.dist(p, q)
            left = 0.15 + (AISLE / 2 if bay % 2 else 0.0)                       # stairs at every second pier
            right = 0.15 + (0.0 if bay % 2 else AISLE / 2)
            n = int((w - left - right) / width)
            for k in range(n):
                u = (left + (w - left - right) * (k + 0.5) / n) / w
                t = t0 + (t1 - t0) * u
                nx, ny = normal(*ARENA, t)
                x, y, _ = cavea(t, d + 0.3)
                r = rng.random()                         # drawn for every seat, so the others keep theirs
                if d < BOX_CLEAR[1] and abs(x) < BOX_CLEAR[0]:
                    continue                             # in and behind the imperial boxes, either end of the short axis
                out.append((x, y, z, math.degrees(math.atan2(-ny, -nx)), tier, r))
    return out


def check():
    assert [arch_number(b) for b in (STANDING[0], 19, 20, 21, STANDING[-1])] == [23, 38, None, 39, 54]
    assert len(PODIUM_STAIRS) == 12 and len(IMA_STAIRS) == 16 and len(MEDIA_STAIRS) == 16
    assert not set(PODIUM_STAIRS) & set(IMA_STAIRS) and not set(MEDIA_STAIRS) & (set(range(2, 80, 4)) | set(range(3, 80, 4)))
    for group in (IMA_STAIRS, MEDIA_STAIRS):     # symmetric about both axes
        assert all((40 - b) % BAYS in group and (80 - b) % BAYS in group for b in group)
    pitch = PERIMETER / BAYS
    print("perimeter %.1f, bay %.2f (pier %.2f + arch %.2f = %.2f)" % (PERIMETER, pitch, PIER_W, ARCH_W, PIER_W + ARCH_W))
    rows = seating_rows()
    print("rows %d" % len(rows))
    s = seats()
    print("seats %d, per tier %s" % (len(s), [sum(1 for q in s if q[4] == k) for k in range(5)]))
    assert abs(pitch - (PIER_W + ARCH_W)) < 0.35
    for (d, z, n, h), (w0, w1, wz) in zip(TIERS, WALKS):
        assert abs(d + n * ROW_D - w0) < 0.01 and abs(z + (n - 1) * h - wz) < 0.01 and w1 > w0
    assert WALKS[-1][1] == CAVEA_D and abs(GALLERY_Z - WALKS[-1][2] - 5.0) < 0.01
    top = GALLERY_D + GALLERY_ROWS * ROW_D
    print("gallery: top row ends %.1f m out, %.1f m before the outer wall" % (top, CAVEA_D + THIRD - 1.9 - top))
    assert top < CAVEA_D + THIRD - 1.9 and GALLERY_Z + GALLERY_ROWS * GALLERY_H + 2.0 < ROOF_Z - 0.6 < STOREY_TOP[3]
    for t, ring in ((0.0, RING4), (0.0, RING5), (math.pi / 2, RING4)):
        print("ring at d %.2f: %.2f m from the centre" % (ring, math.hypot(*cavea(t, ring)[:2])))
    return s


if __name__ == "__main__":
    check()

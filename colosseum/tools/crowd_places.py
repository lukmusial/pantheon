"""How the audience really sits: ue/Colosseum/Content/Data/crowd_places.bin, read by AColosseumCrowd beside
seats.bin (same order; float32 along, fore, turn, empty, drop, lift per seat; Unreal centimetres and degrees, metres).

The seats of seats.bin stand on a grid, 0.44 m apart in exact columns. The benches were continuous stone, so:
  - people sit in small groups: one, two or three draw together (up to GROUP m each towards the group's middle)
    and turn towards one another (up to TURN degrees), with the room they leave between the groups;
  - everyone sits a little off his place besides (ALONG m along the row, FORE m fore and aft, a few degrees);
    the rows are worked out one by one, so the columns up the tiers are gone;
  - places stay empty: singly and in runs of two to four, by a noise along the row, fewer on the podium and in
    the knights' rows, more at the ends of a wedge (by the stairs) and in the upper tiers.
A seat at the end of a run (by a stair or an opening) is only ever moved inwards. along is measured along the
row to the figure's left, fore towards the arena, turn anticlockwise seen from above (Unreal's yaw).

Every figure must have stone under its feet (check_support). Its soles lie 0.44 m below the seat and up to 0.72 m
ahead of it, on the tread in front (the row before, a walkway, the podium's step, the gallery's floor); the near
figures and the cards draw the legs out to that tread (drop, written here per seat) when it lies 0.38-0.62 m down.
A place whose feet would hang over an edge (the front rows of the second and third tiers sit on the wall over the
walkway and its doorways, 2.5 m and 1.1 m up: their legs hung down the wall face and the feet stuck out of its
cornice and the doorways' frames, film 6 at 93.1 s) is moved back onto a tread if that helps, else left empty; the
other places are left empty that much less often, so the audience keeps its number. The rows of the three tiers
are moved AISLE / 2 along, off the stairs at their ends (off_stairs: grid.seats leaves its wide gap at the wrong
pier, so the end figures stood half in the stairs' half steps and their toes stuck out of the steps' faces). The podium's two rows are
bisellia (build_colosseum.podium's benches): each senator sits on the nearest one, LIFT above his place (chairs). Every
seated figure is set behind its row's real front edge, a straight chord a bay long (edges), so that its lower legs
clear the stone, and its legs are drawn to the tread for its own size. The roof's standing room is flat.

    python3 tools/crowd_places.py [share of empty places, default 0.10]
Writes along, fore (cm), turn (degrees), empty (0/1), drop (m), lift (m) per seat as float32; CROWD_PLACES_OUT=<file> writes
elsewhere (for a look without changing the build). It stops with an error if any figure is left without support.
"""
import json
import math
import os
import struct
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA = os.path.join(ROOT, "ue", "Colosseum", "Content", "Data")
sys.path.insert(0, os.path.join(ROOT, "blender"))
import grid as G  # noqa: E402
GROUP, ALONG, FORE, TURN, SPIN = 0.075, 0.035, 0.05, 20.0, 7.0
NEAREST = 0.33                  # two neighbours never sit closer than this (m)
EMPTY_BY_TIER = (0.45, 1.0, 1.35, 1.5, 1.6)      # how much more often a place is empty, by tier (the podium: 0.15)
# Support (check_support). The figures' pivot is 0.30 m behind the row's front edge (grid.seats: cavea(t, d + 0.3)), their
# soles 0.44 m below it (blender/crowd_mh.py: STEP); the shoes reach 0.24-0.67 m ahead of the pivot seated and 0.40-0.67
# standing (assets/crowd/full/fig), times the seat's size 0.92-1.08. The part ahead of the riser must stand on one tread.
PIVOT_BACK, LEGS = 0.30, 0.44
FEET = (0.36, 0.73)             # metres ahead of the pivot that must be over the tread
DEPTH = (0.38, 0.62)            # how far below the seat the tread may lie: the legs are drawn out (or in) to it
MOVE_BACK = 0.15                # at most this far back to bring the feet onto a tread
PODIUM_STEP = 2.75              # the podium's step, 0.30 m high, from here to the first row (build_colosseum.podium)
# The stairs (build_colosseum.seating: AISLE wide, centred on the odd piers, a half step before every row of the three
# tiers). grid.seats leaves the wide gap (AISLE / 2 + 0.15) at the even piers and only 0.15 at the stairs, so the
# figure at each end of a row sat half on the stair, its feet in the half step and the toes out of its face (the loose
# feet). off_stairs moves every row of a bay AISLE / 2 along, away from its stair; the feet must then clear it.
BODY = 0.30                     # half a figure's width at the hips and knees (m, size 1; assets/crowd/full/fig: 0.23-0.31)
FOOT = 0.25                     # how far the outer foot reaches to the side of the figure's middle line (m, size 1; 0.22-0.25)
# The rows' real front edges (edges): build_colosseum.seating lays each row of a bay as one straight block between the
# bay's two pier lines (parts.across), so its front edge is the chord cavea(t0, d) - cavea(t1, d), not grid's curve,
# and lies up to 0.14 m nearer the arena than the curve (2026-12-22, crowd38: the shins of a seated figure stood up to
# 0.2 m inside its own row's face). Each seated figure is set so far behind its row's real edge that the backs of its
# lower legs (CALF: per class and turn, from the figures' meshes) clear the edge by CLEAR to CLEAR + EASE.
CLEAR, EASE = 0.005, 0.02
SEAT_MIN = 0.17                 # never less than this behind the edge (m): the buttocks (0.12 behind the pivot) stay on the stone
# The podium's two rows of bisellia (build_colosseum.podium: "Bench", seat 0.44 high, 0.72 wide, its front 0.22 before
# its middle): each senator sits on the one nearest his place, BENCH_BACK behind its middle; places without one stay
# empty. LIFT (the 6th float): how far the figure is raised off its place's height (the bench's seat).
BENCH_H, BENCH_FRONT, BENCH_REACH = 0.44, 0.22, 1.0
MANIFEST = os.path.join(ROOT, "assets", "architecture", "fbx", "past", "manifest.json")
FIGS = os.path.join(ROOT, "assets", "crowd", "full")


def calf_table():
    """For each class (assets/crowd/full/figures.txt) and whole degree of turn 0-40: how far ahead of the pivot the backs
    of the seated lower legs reach at least (m, size 1): the 2nd percentile of the skin and the shoes 0.08-0.40 m below
    the seat, the least over the class's figures."""
    out = {}
    cls = {}
    for line in open(os.path.join(FIGS, "figures.txt")):
        a = line.split()
        if len(a) == 2:
            cls[int(a[0])] = int(a[1])
    ang = np.radians(np.arange(41.0))
    for n, c in cls.items():
        f = os.path.join(FIGS, "fig", "v%02d_0.npz" % n)
        if not os.path.exists(f):
            continue
        d = np.load(f)
        p, k = d["p"].astype(np.float64), d["kind"]
        m = (p[:, 2] > -0.40) & (p[:, 2] < -0.08) & np.isin(k, (0, 5))
        x, y = p[m, 0], np.abs(p[m, 1])
        reach = np.array([np.percentile(x * np.cos(a) - y * np.sin(a), 2.0) for a in ang])
        out[c] = np.minimum(out[c], reach) if c in out else reach
    return out


def class_of(s, tier):
    """AColosseumCrowd::ClassFor."""
    r = np.modf(s[:, 5].astype(np.float64) * 7.31 + 0.17)[0]
    z = s[:, 2]
    c = np.full(len(s), 6)
    c[tier == 0] = np.where(z[tier == 0] < 470.0, 0, np.where(r[tier == 0] < 0.90, 1, 2))
    c[tier == 1] = np.where(r[tier == 1] < 0.62, 2, np.where(r[tier == 1] < 0.85, 3, 4))
    c[tier == 2] = np.where(r[tier == 2] < 0.10, 2, np.where(r[tier == 2] < 0.55, 3, 4))
    c[tier == 3] = np.where(r[tier == 3] < 0.86, 5, np.where(r[tier == 3] < 0.95, 3, 4))
    return c


def edges(s, tier, along):
    """For each seated place of the rows (not the chairs, not the roof): how far ahead of its grid point (moved `along`)
    its row's real front edge lies, along its facing (m); nan elsewhere."""
    front, chair = rows_of(s, tier)
    on = (tier < 4) & ~chair & ~np.isnan(front)
    yaw = np.radians(s[:, 3].astype(np.float64))
    pos = s[:, :2].astype(np.float64) / 100.0 * np.array((1.0, -1.0))          # Blender's plan
    fwd = np.stack((np.cos(yaw), -np.sin(yaw)), 1)
    left = np.stack((-fwd[:, 1], fwd[:, 0]), 1)
    pos = pos + left * along[:, None]
    out = np.full(len(s), np.nan)
    for d in np.unique(front[on]):
        rows = np.where(on & (front == d))[0]
        A = np.array([G.cavea(G.span(b)[0], d)[:2] for b in range(G.BAYS)])
        B = np.array([G.cavea(G.span(b)[1], d)[:2] for b in range(G.BAYS)])
        E = B - A
        P, F = pos[rows][:, None, :], fwd[rows][:, None, :]
        # P + t F = A + u E
        det = F[..., 0] * (-E[None, :, 1]) - F[..., 1] * (-E[None, :, 0])
        r = A[None] - P
        t = (r[..., 0] * (-E[None, :, 1]) - r[..., 1] * (-E[None, :, 0])) / det
        u = (F[..., 0] * r[..., 1] - F[..., 1] * r[..., 0]) / det
        t = np.where((u >= -0.02) & (u <= 1.02) & (t > -0.5), t, np.inf)
        out[rows] = t.min(1)
    return out


def chairs(s, tier, rng):
    """The podium's senators onto the bisellia: (along, fore, turn, empty, lift) for the chair places (else 0)."""
    _, chair = rows_of(s, tier)
    benches = np.array([b[:3] for b in json.load(open(MANIFEST))["instances"]["Bench"]])
    yaw = np.radians(s[:, 3].astype(np.float64))
    pos = s[:, :2].astype(np.float64) / 100.0 * np.array((1.0, -1.0))
    fwd = np.stack((np.cos(yaw), -np.sin(yaw)), 1)
    left = np.stack((-fwd[:, 1], fwd[:, 0]), 1)
    n = len(s)
    along, fore, turn, lift = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n)
    empty = np.zeros(n, bool)
    idx = np.where(chair)[0]
    pairs = []
    for i in idx:
        same = np.abs(benches[:, 2] - s[i, 2] / 100.0) < 0.05
        d = np.hypot(*(benches[:, :2] - pos[i]).T)
        for j in np.where(same & (d < BENCH_REACH))[0]:
            pairs.append((d[j], i, j))
    taken, done = set(), set()
    calf = calf_table()[0]
    size = 0.92 + 0.16 * np.modf(s[:, 5].astype(np.float64) * 17.0)[0]
    for dist, i, j in sorted(pairs):
        if i in done or j in taken:
            continue
        done.add(i)
        taken.add(j)
        t = rng.uniform(-5.0, 5.0)
        back = min(calf[int(round(abs(t)))] * size[i] - BENCH_FRONT - CLEAR, 0.09)
        to = benches[j, :2] - fwd[i] * back - pos[i]
        along[i], fore[i], turn[i] = to @ left[i], to @ fwd[i], t
        lift[i] = benches[j, 2] + BENCH_H - s[i, 2] / 100.0
    empty[idx] = [i not in done for i in idx]
    return along, fore, turn, empty, lift, "chairs: %d senators' places, %d on a bisellium (of %d), %d without one left empty" % (
        len(idx), len(done), len(benches), len(idx) - len(done))


def treads():
    """The cavea's section: every level surface a foot can rest on, (d from, d to, height) in metres."""
    out = [(d, d + G.ROW_D, z) for d, z, tier in G.seating_rows() if tier < 4]
    out += [(0.0, G.PODIUM_D, G.PODIUM_Z), (PODIUM_STEP, G.PODIUM_D, G.PODIUM_Z + 0.30)]
    out += [(d0, d1, z) for d0, d1, z in G.WALKS]
    out += [(G.CAVEA_D - G.THIRD_T, G.GALLERY_D, G.GALLERY_Z)]
    return np.array(out)


def rows_of(s, tier):
    """Each seat's row: the d of its front edge (m), and whether it is one of the podium's chairs."""
    rows = [(1.9, G.PODIUM_Z, 0, True), (3.4, G.PODIUM_Z + 0.3, 0, True)] + [(d, z, t, False) for d, z, t in G.seating_rows()]
    by_z = {(t, int(round(z * 100))): (d, chair) for d, z, t, chair in rows if t < 4}
    front, chair = np.full(len(s), np.nan), np.zeros(len(s), bool)
    for i, (z, t) in enumerate(zip(s[:, 2], tier)):
        if t < 4:
            front[i], chair[i] = by_z[(t, int(round(float(z))))]
    return front, chair


def support(front, z, fore, size, steps):
    """How far below the seat the tread under the feet lies (m), or nan if the feet are not all over one tread."""
    pivot = front + PIVOT_BACK - fore
    near, far = np.minimum(pivot - FEET[0] * size, front - 0.01), pivot - FEET[1] * size     # behind the riser: in its stone
    best = np.full(len(front), np.nan)
    for d0, d1, h in steps:
        below = z - h
        on = (d0 <= far + 1e-6) & (near <= d1 + 1e-6) & (below > 0.2)
        best = np.where(on & ~(best < below), below, best)       # the highest tread that holds both ends
    # a higher tread under part of the feet (an edge between them) leaves them standing on it only in part
    for d0, d1, h in steps:
        below = z - h
        part = (d0 < near) & (d1 > far) & (below > 0.2) & (below < best - 1e-6)
        best = np.where(part, np.nan, best)
    return best


def off_stairs(s, tier, along, fore, turn, empty):
    """Moves the rows of the three tiers off the stairs (along += AISLE / 2 away from the stair at the bay's end);
    turns back a figure whose feet would still reach over a stair, and leaves the place empty if that is not
    enough. Returns (along, turn, empty, moved, report)."""
    front, chair = rows_of(s, tier)
    on = (tier < 3) & ~chair & ~np.isnan(front)
    size = 0.92 + 0.16 * np.modf(s[:, 5].astype(np.float64) * 17.0)[0]
    pos = s[:, :2].astype(np.float64) / 100.0
    yaw = np.radians(s[:, 3].astype(np.float64))
    left = np.stack((np.sin(yaw), -np.cos(yaw)), 1)
    lat = np.full(len(s), np.inf)                    # to the figure's left of the nearest stair's centre line (m)
    base, across = np.zeros((len(s), 2)), np.zeros((len(s), 2))   # that line's point and its normal, to the figure's left
    for d in np.unique(front[on]):
        rows = np.where(on & (front == d))[0]
        for bay in range(1, G.BAYS, 2):
            x0, y0, _ = G.cavea(G.PIERS[bay], d + PIVOT_BACK)
            x1, y1, _ = G.cavea(G.PIERS[bay], d + PIVOT_BACK + 1.0)
            q = np.array([x0, -y0])                  # Unreal's plan: y mirrored (tools/export_seats.py)
            r = np.array([x1 - x0, y0 - y1])
            r /= np.linalg.norm(r)
            v = pos[rows] - q
            u = v @ np.array([-r[1], r[0]])          # across the stair's line
            k = (np.abs(v @ r) < 3.0) & (np.abs(u) < np.abs(lat[rows]))
            n = np.array([-r[1], r[0]]) * np.sign((left[rows[k]] * np.array([-r[1], r[0]])).sum(1))[:, None]
            lat[rows[k]] = (v[k] * n).sum(1)
            base[rows[k]], across[rows[k]] = q, n
    near = on & np.isfinite(lat)
    away = np.sign(lat)
    along = along + np.where(near, away * G.AISLE / 2, 0.0)

    def clear(tn):
        """Do the hips and the feet (their middle 0.36-0.73 m ahead, turned with the figure) keep off the stair?"""
        out = np.ones(len(s), bool)
        a = yaw + np.radians(tn)
        ahead = np.stack((np.cos(a), np.sin(a)), 1)
        at = pos + left * along[:, None] + np.stack((np.cos(yaw), np.sin(yaw)), 1) * fore[:, None]
        for reach, half in ((0.0, BODY), (0.36, FOOT), (0.55, FOOT), (0.73, FOOT)):
            side = away * ((at + ahead * (reach * size)[:, None] - base) * across).sum(1)
            out &= side - half * size > G.AISLE / 2 + 0.02
        return out | ~near

    good = clear(turn)
    turned = np.zeros(len(s), bool)
    for f in (0.5, 0.0):
        fits = ~good & ~empty & clear(turn * f)
        turn = np.where(fits, turn * f, turn)
        turned |= fits
        good |= fits
    dropped = ~good & ~empty
    report = "stairs: %d places moved %.2f m along, away from the stair at their row's end (by tier %s); %d of them turned back to keep their feet off it, %d left empty" % (
        near.sum(), G.AISLE / 2, " ".join("%d" % (near & (tier == t)).sum() for t in range(3)), turned.sum(), dropped.sum())
    return along, turn, empty | dropped, near, report


def check_support(s, tier, fore, empty, edge=None):
    """Moves back, or leaves empty, every place whose figure would have no tread under its feet; returns
    (fore, empty, drop, report). Raises if one is left unsupported. edge: the rows' real front edges (edges()); the
    section's d of each pivot follows them."""
    front, chair = rows_of(s, tier)
    size = 0.92 + 0.16 * np.modf(s[:, 5].astype(np.float64) * 17.0)[0]         # as AColosseumCrowd: 0.92-1.08
    z, steps = s[:, 2].astype(np.float64) / 100.0, treads()
    fore = fore - (np.nan_to_num(edge - PIVOT_BACK) if edge is not None else 0.0)   # the pivot as the section sees it
    checked = (tier < 4) & ~chair
    sizes = np.stack((np.full(len(s), 0.92), size, np.full(len(s), 1.08)))
    ok = lambda d: (d >= DEPTH[0]) & (d <= DEPTH[1])
    good = np.all([ok(support(front, z, fore, k, steps)) for k in sizes], 0)
    bad = checked & ~good
    moved = np.zeros(len(s), bool)
    for back in np.arange(0.025, MOVE_BACK + 1e-6, 0.025):
        try_fore = fore - back
        fits = np.all([ok(support(front, z, try_fore, k, steps)) for k in sizes], 0) & bad & ~moved
        fore = np.where(fits, try_fore, fore)
        moved |= fits
    dropped = bad & ~moved
    depth = support(front, z, fore, size, steps)
    # the legs (0.44 m at size 1) are drawn to the tread: the engine scales the figure by its size about the seat and
    # then draws what lies below the seat out by drop / 0.44, so the soles reach depth when drop = depth / size - 0.44
    drop = np.where(checked & ~dropped, depth / size - LEGS, 0.0)
    drop[tier == 4] = 0.0
    drop[chair] = 0.0
    left = checked & ~dropped & ~np.all([ok(support(front, z, fore, k, steps)) for k in sizes], 0)
    if left.any():
        raise SystemExit("crowd_places: %d places still without stone under the feet" % left.sum())
    where = {}
    for i in np.where(dropped)[0]:
        key = "tier %d row at %.2f m (%s)" % (tier[i], front[i], "no tread" if np.isnan(depth[i]) else "%.2f m down" % depth[i])
        where[key] = where.get(key, 0) + 1
    report = "support: %d places checked (%d podium chairs and %d standing room not), %d moved back, %d left empty [%s]; legs drawn to the tread: %s" % (
        checked.sum(), chair.sum(), (tier == 4).sum(), moved.sum(), dropped.sum(), "; ".join("%s: %d" % kv for kv in sorted(where.items())),
        ", ".join("%+.2f m %d" % (v, (np.round(drop[checked & ~dropped], 1) == v).sum()) for v in np.unique(np.round(drop[checked & ~dropped], 1))))
    if edge is not None:
        fore = fore + np.nan_to_num(edge - PIVOT_BACK)                      # back to the real plan
    return fore, empty | dropped, drop, dropped, report


def over_slots(s, tier):
    """Places over the mouths of the vomitoria cut through the rows (grid.slots: blender/access.py's stairs onto the
    seats): the rows they cut, and the row behind, whose feet would rest on a cut row. True where a place must stay
    empty."""
    x, y = s[:, 0].astype(np.float64) / 100.0, -s[:, 1].astype(np.float64) / 100.0
    out = np.zeros(len(s), bool)
    for bay in range(G.BAYS):
        t0, t1 = G.span(bay)
        for k, r0, r1, u0, u1 in G.slots(bay):
            d0, _, _, _ = G.TIERS[k]
            a, b = d0 + r0 * G.ROW_D, d0 + (r1 + 2) * G.ROW_D        # the seats' pivots sit 0.30 m behind the row's front
            quad = []
            for d, u in ((a, u0 - .35), (a, u1 + .35), (b, u1 + .35), (b, u0 - .35)):
                p, q = np.array(G.cavea(t0, d)[:2]), np.array(G.cavea(t1, d)[:2])
                w = np.linalg.norm(q - p)
                quad.append(p + (q - p) * (u / w + .5))
            inside = tier == k
            e0, e1 = quad[1] - quad[0], quad[2] - quad[1]
            turn = np.sign(e0[0] * e1[1] - e0[1] * e1[0])
            for i in range(4):
                e = quad[(i + 1) % 4] - quad[i]
                c = e[0] * (y - quad[i][1]) - e[1] * (x - quad[i][0])
                inside &= c * turn >= 0
            out |= inside
    return out


# The timber gallery's floor in front of its first row is open over the stairs from the third storey (blender/access.py
# GALLERY_STAIRS, GALLERY_CUT; build_colosseum.gallery): from the third wall's edge to the first row, beyond GALLERY_CUT
# true metres from the bay's middle (2026-12-22: 148 figures of the first row had their feet over the stairwell).
GALLERY_STAIRS = (3, 7, 13, 17, 23, 27, 33, 37, 43, 47, 53, 57, 63, 67, 73, 77)
GALLERY_CUT = -1.50
GALLERY_HOLE_D = (G.CAVEA_D - 0.05, G.GALLERY_D)


def in_quad(pts, quad):
    """Which of the plan points (n x 2) lie in the convex quadrilateral."""
    inside = np.ones(len(pts), bool)
    e0, e1 = quad[1] - quad[0], quad[2] - quad[1]
    turn = np.sign(e0[0] * e1[1] - e0[1] * e1[0])
    for i in range(4):
        e = quad[(i + 1) % 4] - quad[i]
        inside &= (e[0] * (pts[:, 1] - quad[i][1]) - e[1] * (pts[:, 0] - quad[i][0])) * turn >= 0
    return inside


def bay_quad(bay, d0, d1, u0, u1):
    """A patch of a bay between depths d0, d1 and true metres u0, u1 from its middle (as parts.Frame lays it)."""
    t0, t1 = G.span(bay)
    quad = []
    for d, u in ((d0, u0), (d0, u1), (d1, u1), (d1, u0)):
        p, q = np.array(G.cavea(t0, d)[:2]), np.array(G.cavea(t1, d)[:2])
        quad.append(p + (q - p) * (u / np.linalg.norm(q - p) + .5))
    return quad


def over_holes(s, tier, along, fore, turn):
    """Figures, where they finally sit, with their hips or their feet over an opening in the stone: a vomitorium's
    mouth cut through the rows (grid.slots), or the gallery's floor open over its stairs. True where a place must stay
    empty. (over_slots tests the grid places only; the shifts along and fore can carry a figure's feet over the edge.)"""
    size = 0.92 + 0.16 * np.modf(s[:, 5].astype(np.float64) * 17.0)[0]
    yaw = np.radians(s[:, 3].astype(np.float64))
    pos = s[:, :2].astype(np.float64) / 100.0 * np.array((1.0, -1.0))
    fwd = np.stack((np.cos(yaw), -np.sin(yaw)), 1)
    left = np.stack((-fwd[:, 1], fwd[:, 0]), 1)
    pos = pos + left * along[:, None] + fwd * fore[:, None]
    a = yaw + np.radians(turn)
    tf = np.stack((np.cos(a), -np.sin(a)), 1)
    tl = np.stack((-tf[:, 1], tf[:, 0]), 1)
    pts = [pos + (tf * x + tl * y) * size[:, None] for x, y in ((0.0, -0.2), (0.0, 0.2), (0.15, 0.0), (0.40, -0.14), (0.40, 0.14),
                                                                (0.58, -0.14), (0.58, 0.14))]
    out = np.zeros(len(s), bool)
    for bay in range(G.BAYS):
        patches = []
        for k, r0, r1, u0, u1 in G.slots(bay):
            d0 = G.TIERS[k][0]
            patches.append((k, bay_quad(bay, d0 + r0 * G.ROW_D, d0 + (r1 + 1) * G.ROW_D, u0 - 0.03, u1 + 0.03)))
        if bay in GALLERY_STAIRS:
            t0, t1 = G.span(bay)
            half = min(np.linalg.norm(np.subtract(G.cavea(t1, d)[:2], G.cavea(t0, d)[:2])) for d in GALLERY_HOLE_D) / 2
            patches.append((3, bay_quad(bay, GALLERY_HOLE_D[0], GALLERY_HOLE_D[1], GALLERY_CUT - 0.03, half)))
        for k, quad in patches:
            near = tier == k
            for q in pts:
                out |= near & in_quad(q, quad)
    return out


def main(share, write=True):
    """Works out the places with `share` of them empty by the noise (and those that hold no figure); returns the
    share left empty at the stairs besides, so that a second pass can ask for that much less."""
    s = np.fromfile(os.path.join(DATA, "seats.bin"), np.float32).reshape(-1, 6)
    n = len(s)
    rng = np.random.default_rng(11)
    pos = s[:, :2].astype(np.float64) / 100.0
    yaw = np.radians(s[:, 3].astype(np.float64))
    left = np.stack((np.sin(yaw), -np.cos(yaw)), 1)         # the figure's left in Unreal's plan (y runs to its right)
    tier = np.round(s[:, 4]).astype(int)
    # runs: seats that follow one another along a row
    step = np.linalg.norm(pos[1:] - pos[:-1], axis=1)
    joined = (step < 0.62) & (tier[1:] == tier[:-1]) & (np.abs(s[1:, 2] - s[:-1, 2]) < 1.0)
    starts = np.concatenate(([0], np.where(~joined)[0] + 1, [n]))
    along, fore, turn, empty = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n, bool)
    # empty places: a slow noise along each run (runs of empties) and a quick one (single ones)
    # the places that can hold no figure (check_support, on the grid places): empty whatever the noise says
    _, _, _, ledge, _ = check_support(s, tier, np.zeros(n), np.zeros(n, bool))
    weight = np.array([EMPTY_BY_TIER[t] for t in tier])
    weight[(tier == 0) & (s[:, 2] < 470.0)] = 0.15
    slow, quick, edge = np.zeros(n), rng.random(n), np.zeros(n)
    for a, b in zip(starts[:-1], starts[1:]):
        m = b - a
        knots = rng.random(m // 4 + 3)
        x = np.arange(m) / 4.0 + rng.random()
        i = np.floor(x).astype(int)
        f = x - i
        f = f * f * (3 - 2 * f)
        slow[a:b] = knots[i] * (1 - f) + knots[i + 1] * f
        d = np.minimum(np.arange(m), m - 1 - np.arange(m))
        edge[a:b] = np.clip(1.0 - d / 3.0, 0.0, 1.0)             # 1 at the run's end, 0 from the fourth seat in
    score = (0.65 * slow + 0.35 * quick) - 0.10 * edge
    lo, hi = 0.0, 1.0
    for _ in range(40):                                          # the threshold that gives the share asked for
        mid = (lo + hi) / 2
        got = np.mean((score < mid * (0.55 + 0.45 * weight / weight.mean())) | ledge)
        lo, hi = (mid, hi) if got < share else (lo, mid)
    empty = (score < lo * (0.55 + 0.45 * weight / weight.mean())) | ledge
    # groups among those who are there, between the empties and the runs' ends
    closest = 9.0
    for a, b in zip(starts[:-1], starts[1:]):
        if b - a < 2:
            continue
        sign = 1.0 if np.dot(pos[a + 1] - pos[a], left[a]) > 0 else -1.0      # does the file run to the figures' left?
        i = a
        while i < b:
            if empty[i]:
                i += 1
                continue
            j = i
            while j < b and not empty[j]:
                j += 1
            k = i
            while k < j:                                         # seats i..j-1 sit side by side: cut into groups
                size = min(int(rng.choice((1, 2, 3), p=(0.30, 0.42, 0.28))), j - k)
                middle = (size - 1) / 2.0
                for q in range(size):
                    off = middle - q                             # places towards the group's middle, along the file
                    pull = np.sign(off) * min(abs(off), 1.0) * GROUP * rng.uniform(0.6, 1.0)
                    along[k + q] = sign * pull
                    turn[k + q] = -np.sign(off) * sign * TURN * rng.uniform(0.45, 1.0) * (1.0 if size > 1 else 0.0)
                k += size
            i = j
        idx = np.arange(a, b)
        along[idx] += rng.uniform(-ALONG, ALONG, b - a)
        fore[idx] = rng.uniform(-FORE, FORE, b - a)
        turn[idx] += rng.uniform(-SPIN, SPIN, b - a)
        # the ends only inwards; neighbours not too close
        along[a] = sign * max(sign * along[a], 0.0)
        along[b - 1] = sign * min(sign * along[b - 1], 0.0)
        for _ in range(3):
            for q in range(a, b - 1):
                gap = step[q] + sign * (along[q + 1] - along[q])
                if gap < NEAREST and not (empty[q] or empty[q + 1]):
                    fix = (NEAREST - gap) / 2
                    along[q] -= sign * fix
                    along[q + 1] += sign * fix
        there = ~(empty[a:b - 1] | empty[a + 1:b])
        gaps = (step[a:b - 1] + sign * (along[a + 1:b] - along[a:b - 1]))[there]
        if len(gaps):
            closest = min(closest, gaps.min())
    tiers4 = tier == 4
    fore[tiers4] = rng.uniform(-0.15, 0.15, int(tiers4.sum()))   # the standing room: no bench to sit against
    was = empty.copy()
    along, turn, empty, _, stairs = off_stairs(s, tier, along, fore, turn, empty)   # the rows' ends off the stairs
    # the senators on their bisellia
    _, chair = rows_of(s, tier)
    c_along, c_fore, c_turn, c_empty, lift, benches = chairs(s, tier, np.random.default_rng(23))
    along, fore, turn = np.where(chair, c_along, along), np.where(chair, c_fore, fore), np.where(chair, c_turn, turn)
    empty = np.where(chair, empty | c_empty, empty)
    if not write:
        return np.mean(empty & ~was)
    # every seated figure just behind its row's real edge, the backs of its lower legs clear of the edge
    size = 0.92 + 0.16 * np.modf(s[:, 5].astype(np.float64) * 17.0)[0]
    edge = edges(s, tier, along)
    calf, cls = calf_table(), class_of(s, tier)
    seated = np.isfinite(edge)
    reach = np.array([calf[c][min(int(round(abs(t))), 40)] if c in calf else PIVOT_BACK for c, t in zip(cls, turn)])
    gap = np.maximum(reach * size - CLEAR - rng.uniform(0.0, EASE, n), SEAT_MIN)
    fore = np.where(seated, edge - gap, fore)
    print("edges: %d seated places; the row's real edge lies %.3f / %.3f / %.3f m (5 / 50 / 95 %%) ahead of the grid's; "
          "the pivots now %.3f / %.3f / %.3f m behind it" % (seated.sum(), *np.percentile(edge[seated] - PIVOT_BACK, (5, 50, 95)),
                                                             *np.percentile(gap[seated], (5, 50, 95))))
    fore, empty, drop, _, report = check_support(s, tier, fore, empty, edge)      # again with the shifts: none may hang over an edge
    # the chairs' legs reach the floor (or the step) the bench stands on
    drop = np.where(chair, BENCH_H / size - LEGS, drop)
    slot = over_slots(s, tier)
    hole = over_holes(s, tier, along, fore, turn) & ~slot & ~empty
    empty |= slot | hole
    print("over the vomitoria's mouths: %d places left empty; %d more whose hips or feet came over an opening (a mouth, the gallery's stairs)" % (
        int(slot.sum()), int(hole.sum())))
    print(benches)
    out = np.stack((along * 100.0, fore * 100.0, turn, empty.astype(np.float64), drop, lift), 1).astype(np.float32)
    out.tofile(os.environ.get("CROWD_PLACES_OUT", os.path.join(DATA, "crowd_places.bin")))
    print(stairs)
    print(report)
    print("the other places left empty: %.1f %% (%.1f %% of all with those that hold no figure)" % (
        100 * empty[~ledge].mean(), 100 * empty.mean()))
    runs = []
    for a, b in zip(starts[:-1], starts[1:]):
        e = empty[a:b].astype(int)
        r = np.diff(np.concatenate(([0], e, [0])))
        runs += list(np.where(r == -1)[0] - np.where(r == 1)[0])
    runs = np.array(runs)
    print("places %d, empty %.1f %% (by tier %s); runs of empties: 1: %d, 2-4: %d, longer: %d; neighbours no closer than %.2f m; shift along up to %.2f m" % (
        n, 100 * empty.mean(), " ".join("%.0f" % (100 * empty[tier == t].mean()) for t in range(5)), (runs == 1).sum(),
        ((runs >= 2) & (runs <= 4)).sum(), (runs > 4).sum(), closest, np.abs(along).max()))


asked = float(sys.argv[1]) if len(sys.argv) > 1 else 0.10
main(asked - main(asked, write=False))        # those left empty at the stairs count towards the share

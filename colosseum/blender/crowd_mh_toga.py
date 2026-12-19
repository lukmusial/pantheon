"""The toga for blender/crowd_mh.py, laid on a posed figure and settled by cloth simulation.

A toga of Hadrian's time is a cloth of about 5 x 2.5 m with one curved edge, worn folded lengthwise. It is made
here as its folded band: one strip whose straight edge follows a wrapping path over the figure and whose width
hangs from that edge. The path, from the figure's landmarks (the figure faces -y, its left is +x):

    standing   front end from the ground in front of the left foot up the left of the chest, over the left shoulder
               (pinned), down across the back, under the right arm, forward round the right hip; there the band's
               full width hangs in a curve to the knees (the sinus) as it climbs across the belly and the chest (the
               balteus) back to the left shoulder (pinned, the outer layer); the back end falls down the back to the
               calves. The left forearm is held forward under the cloth, which falls over it.
    seated     front end on the ground by the left foot, up the left shin, over the knee and the thigh, up the left
               of the chest, over the left shoulder, across the back and under the right arm as standing; from the
               right hip the band's width lies forward over the lap and falls over the knees to the shins (the seated
               sinus), climbs across the belly to the left shoulder; the back end falls down the back to the seat.

The strip starts as a ruled surface shrink-wrapped on the figure (each part at its own distance, so that the outer
layer lies on the inner one), with pleats running down its width; it is then simulated (gravity, self-collision)
with its path edge pinned at the shoulder and lightly across the back. Afterwards a pouch of the balteus is pulled
out over the belly (the umbo)."""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

DOWN = (0.0, 0.0, -1.0)
DS = 0.03            # the strip's rows along the path
NT = 26              # and across its width
GAP = 0.014
BEND = 0.14
PLEAT = 1.5
REACH = 0.22         # how far off the figure a point of the start shape may be and still be laid on it


def nz(v):
    v = np.asarray(v, float)
    return v / (np.linalg.norm(v) + 1e-9)


def path_standing(L, sole_z):
    sl, sr = L["upperarm_l"], L["upperarm_r"]
    s1, s2, s3, pel = L["spine_01"].z, L["spine_02"].z, L["spine_03"].z, L["pelvis"]
    knee = (L["calf_l"].z + L["calf_r"].z) / 2
    y0 = pel.y
    inward = (-1.0, 0.0, -0.18)
    # (point, offset, width, D1, TB, D2, pin, O1, O2, torso)
    return [
        ((sl.x + 0.02, y0 - 0.3, sole_z + 0.10), 0.03, 0.24, inward, 9, DOWN, 0.0, (0.1, -1, 0), (0.1, -1, 0), False),
        ((sl.x + 0.02, y0 - 0.3, knee), 0.03, 0.26, inward, 9, DOWN, 0.0, (0.1, -1, 0), (0.1, -1, 0), False),
        ((sl.x + 0.01, y0 - 0.3, pel.z), 0.025, 0.28, (-0.8, -0.1, -0.5), 9, DOWN, 0.0, (0.2, -1, 0), (0.2, -1, 0), False),
        ((sl.x - 0.03, y0 - 0.3, s3), 0.02, 0.30, (-0.2, 0.0, -1.0), 9, DOWN, 0.0, (0.3, -1, 0.2), (0.3, -1, 0.2), False),
        ((sl.x - 0.04, sl.y - 0.09, sl.z + 0.01), 0.018, 0.30, (0.25, 0.0, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.01, sl.y + 0.02, sl.z + 0.07), 0.018, 0.30, (0.25, 0.05, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.03, sl.y + 0.12, sl.z - 0.05), 0.018, 0.28, (0.1, 0.12, -1.0), 9, DOWN, 1.0, (1, 0.5, 0.4), (1, 0.5, 0.4), False),
        ((0.0, y0 + 0.3, s3 - 0.06), 0.018, 0.30, (0.0, 0.10, -1.0), 9, DOWN, 0.6, (0, 1, 0.2), (0, 1, 0.2), False),
        ((sr.x + 0.05, y0 + 0.3, s1 + 0.05), 0.02, 0.26, (-0.15, 0.1, -1.0), 9, DOWN, 0.3, (-0.5, 1, 0.2), (-0.5, 1, 0.2), True),
        ((sr.x + 0.02, y0, s1 + 0.02), 0.025, 0.30, (-0.15, -0.2, -1.0), 9, DOWN, 0.0, (-1, -0.3, 0), (-1, -0.3, 0), True),
        ((sr.x + 0.08, y0 - 0.3, s1 + 0.04), 0.03, 0.52, (0.0, -0.25, -1.0), 9, DOWN, 0.0, (0, -1, 0), (0, -1, 0), True),
        ((0.0, y0 - 0.3, s2 - 0.02), 0.045, 0.66, (0.0, -0.25, -1.0), 9, DOWN, 0.0, (0, -1, 0), (0, -1, 0), False),
        ((sl.x - 0.08, y0 - 0.3, s3 + 0.04), 0.05, 0.40, (0.2, -0.2, -1.0), 9, DOWN, 0.0, (0.6, -1, 0.3), (0.6, -1, 0.3), False),
        ((sl.x - 0.04, sl.y - 0.08, sl.z + 0.04), 0.05, 0.28, (0.25, -0.1, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.01, sl.y + 0.03, sl.z + 0.10), 0.05, 0.26, (0.25, 0.05, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.03, sl.y + 0.14, sl.z - 0.04), 0.05, 0.24, (0.0, 0.10, -1.0), 9, DOWN, 0.8, (1, 0.5, 0.4), (1, 0.5, 0.4), False),
        ((sl.x + 0.01, y0 + 0.3, s1), 0.05, 0.26, (-1.0, 0.1, -0.3), 9, DOWN, 0.0, (0.1, 1, 0), (0.1, 1, 0), False),
        ((sl.x + 0.01, y0 + 0.3, knee + 0.02), 0.05, 0.26, (-1.0, 0.1, -0.2), 9, DOWN, 0.0, (0.1, 1, 0), (0.1, 1, 0), False),
    ], [10, 11, 12]


def path_seated(L, seat_z, sole_z):
    sl, sr = L["upperarm_l"], L["upperarm_r"]
    s1, s2, s3, pel = L["spine_01"].z, L["spine_02"].z, L["spine_03"].z, L["pelvis"]
    kl = L["calf_l"]
    y0 = pel.y
    return [
        ((kl.x + 0.04, kl.y - 0.10, sole_z + 0.03), 0.03, 0.22, (0.5, -0.2, -0.3), 9, DOWN, 0.0, (0.3, -1, 0.2), (0.3, -1, 0.2), False),
        ((kl.x + 0.03, kl.y - 0.08, (sole_z + kl.z) / 2), 0.03, 0.28, (0.6, -0.2, -0.4), 9, DOWN, 0.0, (0.3, -1, 0.2), (0.3, -1, 0.2), False),
        ((kl.x + 0.02, kl.y - 0.05, kl.z + 0.05), 0.03, 0.32, (0.5, -0.3, -0.6), 9, DOWN, 0.0, (0.3, -1, 0.4), (0.3, -1, 0.4), False),
        ((L["thigh_l"].x + 0.04, (L["thigh_l"].y + kl.y) / 2, seat_z + 0.16), 0.025, 0.34, (0.5, -0.1, -0.8), 9, DOWN, 0.0, (0.3, -0.3, 1), (0.3, -0.3, 1), False),
        ((sl.x - 0.06, y0 - 0.3, s2), 0.02, 0.36, (0.6, 0.0, -0.8), 9, DOWN, 0.0, (0.5, -1, 0.2), (0.5, -1, 0.2), False),
        ((sl.x - 0.04, sl.y - 0.09, sl.z + 0.01), 0.018, 0.38, (0.45, 0.0, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.01, sl.y + 0.02, sl.z + 0.07), 0.018, 0.38, (0.45, 0.05, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.03, sl.y + 0.12, sl.z - 0.05), 0.018, 0.30, (0.3, 0.12, -1.0), 9, DOWN, 1.0, (1, 0.5, 0.4), (1, 0.5, 0.4), False),
        ((0.0, y0 + 0.3, s3 - 0.06), 0.018, 0.26, (0.0, 0.12, -1.0), 9, DOWN, 0.6, (0, 1, 0.2), (0, 1, 0.2), False),
        ((sr.x + 0.05, y0 + 0.3, s1 + 0.06), 0.02, 0.22, (-0.15, 0.1, -1.0), 9, DOWN, 0.4, (-0.5, 1, 0.2), (-0.5, 1, 0.2), True),
        ((sr.x + 0.02, y0, s1 + 0.02), 0.025, 0.24, (-0.15, -0.2, -1.0), 9, DOWN, 0.0, (-1, -0.3, 0), (-1, -0.3, 0), True),
        ((sr.x + 0.04, y0 - 0.12, pel.z + 0.10), 0.03, 0.30, (-0.1, -0.7, -0.6), 9, DOWN, 0.0, (-0.8, -0.8, 0.3), (-0.8, -0.8, 0.3), True),
        ((sr.x + 0.10, y0 - 0.3, pel.z + 0.06), 0.03, 0.80, (0.0, -0.95, -0.25), 0.36, (0, -0.15, -1), 0.0, (0, 0, 1), (0, -1, 0), True),
        ((0.0, (kl.y + y0) / 2, seat_z + 0.20), 0.06, 0.62, (0.0, -0.6, -0.4), 0.12, (0, -0.15, -1), 0.0, (0, -0.5, 1), (0, -1, 0), False),
        ((0.06, y0 - 0.3, pel.z + 0.16), 0.05, 0.72, (0.0, -0.95, -0.35), 0.34, (0, -0.15, -1), 0.0, (0, 0, 1), (0, -1, 0), False),
        ((sl.x - 0.08, y0 - 0.3, s3), 0.05, 0.45, (0.5, -0.4, -0.8), 9, DOWN, 0.0, (0.6, -1, 0.3), (0.6, -1, 0.3), False),
        ((sl.x - 0.04, sl.y - 0.08, sl.z + 0.04), 0.05, 0.32, (0.45, -0.1, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.01, sl.y + 0.03, sl.z + 0.10), 0.05, 0.30, (0.45, 0.05, -1.0), 9, DOWN, 1.0, (1, 0, 0.6), (1, 0, 0.6), False),
        ((sl.x - 0.03, sl.y + 0.14, sl.z - 0.04), 0.05, 0.26, (0.25, 0.10, -1.0), 9, DOWN, 0.8, (1, 0.5, 0.4), (1, 0.5, 0.4), False),
        ((sl.x - 0.04, y0 + 0.3, s1), 0.05, 0.24, (0.6, 0.05, -0.8), 9, DOWN, 0.0, (0.3, 1, 0), (0.3, 1, 0), False),
        ((sl.x - 0.04, y0 + 0.3, seat_z + 0.06), 0.05, 0.20, (0.8, 0.05, -0.4), 9, DOWN, 0.0, (0.3, 1, 0), (0.3, 1, 0), False),
    ], [12, 13, 14]


def toga(L, solid, seated, seat_z, sole_z, kit, arms, seed=0):
    """The toga as one object, settled on the figure. solid: the figure's meshes (body first, shoes, tunic); kit:
    the calling module (crowd_mh), for its cloth helpers; arms: per point of the body, how much it belongs to the
    forearms and hands ("forearm") and to the whole arms ("arm"). Seat and floor colliders are expected in the
    scene. The band is laid on the figure from outside; along most of the path the forearms (held forward over
    the lap or under the fold) are not in the way, and under the right arm only the torso counts."""
    dg = bpy.context.evaluated_depsgraph_get()
    trees = {o.name: BVHTree.FromObject(o, dg) for o in solid}
    body = solid[0]
    bp = kit.points(body)
    polys = [tuple(p.vertices) for p in body.data.polygons]
    for key in ("forearm", "arm"):
        keep = arms[key] < 0.3
        trees["Body_" + key] = BVHTree.FromPolygons([Vector(v) for v in bp], [q for q in polys if keep[list(q)].all()])
    others = [o.name for o in solid[1:]]
    tunic = [n for n in others if n.startswith("Tunic")]
    TARGETS = {"all": [o.name for o in solid], "free": ["Body_forearm"] + others, "torso": ["Body_arm"] + tunic}
    path, sinus = path_seated(L, seat_z, sole_z) if seated else path_standing(L, sole_z)
    # rows over the shoulder take the whole figure, under the right arm only the torso, elsewhere all but the forearms
    path = [p[:9] + ("torso" if p[9] else ("all" if p[6] >= 0.8 else "free"),) for p in path]

    def wrap(p, o, names, gap):
        o = Vector(o).normalized()
        best = None
        for n in names:
            hit, nrm, _, d = trees[n].ray_cast(Vector(p) + o * 1.0, -o, 2.0)
            if hit is not None and (best is None or d < best[1]):
                best = (hit, d)
        # shrink-wrapped: a point under the surface comes out, one in the air within reach comes down onto it
        if best is not None and best[1] < 1.0 + REACH:
            return np.array(best[0] + o * gap)
        return np.array(p)

    # the path itself, on the surface
    on = np.array([wrap(p[0], p[7], TARGETS[p[9]], max(p[1], GAP)) for p in path])
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(on, axis=0), axis=1))]
    total = seg[-1]
    ns = int(total / DS) + 1
    s = np.linspace(0, total, ns)

    def interp(values):
        a = np.asarray(values, float)
        if a.ndim == 1:
            return np.interp(s, seg, a)
        return np.array([np.interp(s, seg, a[:, k]) for k in range(a.shape[1])]).T

    def unit(values):
        a = interp([nz(v) for v in values])
        return a / (np.linalg.norm(a, axis=1, keepdims=True) + 1e-9)

    C = interp(on)
    H = interp([p[2] for p in path])
    OFF = interp([max(p[1], GAP) for p in path])
    D1, TB, D2 = unit([p[3] for p in path]), interp([min(p[4], 2.0) for p in path]), unit([p[5] for p in path])
    PIN = interp([p[6] for p in path])
    O1, O2 = unit([p[7] for p in path]), unit([p[8] for p in path])
    TOR = interp([{"torso": 2.0, "free": 1.0, "all": 0.0}[p[9]] for p in path])
    P = np.zeros((ns, NT + 1, 3))
    ST = np.zeros((ns, NT + 1, 2))
    floor = sole_z + GAP
    for i in range(ns):
        q0, tt = C[i].copy(), 0.0
        for j in range(NT + 1):
            t = j / NT * H[i]
            if j:
                x = np.clip(((t + tt) / 2 - TB[i]) / BEND + 0.5, 0, 1)
                x = x * x * (3 - 2 * x)
                q0 = q0 + nz((1 - x) * D1[i] + x * D2[i]) * (t - tt)
                tt = t
            q = wrap(q0, O1[i] if t <= TB[i] else O2[i], TARGETS["torso" if TOR[i] > 1.5 else ("free" if TOR[i] > 0.5 else "all")], OFF[i])
            if seated and q[2] < seat_z + GAP and q[1] > C[i][1] - 0.05:
                q[2] = seat_z + GAP
            q[2] = max(q[2], floor)
            P[i, j], ST[i, j] = q, (s[i], t)
    # Each point was laid on the figure by itself, so neighbours that met different surfaces (a forearm, the thigh
    # under it) are far apart: the sheet is smoothed on its own grid, kept clear of the figure, before anything else.
    names = [o.name for o in solid]

    def clear(v, gap=0.010):
        v = Vector(v)
        for _ in range(3):
            moved = False
            for n in names:
                loc, nrm, _, d = trees[n].find_nearest(v, 0.05)
                if loc is not None and (v - loc).dot(nrm) < gap:
                    v = loc + nrm * gap
                    moved = True
            if v.z < floor:
                v.z, moved = floor, True
            if not moved:
                break
        return np.array(v)

    for it in range(int(os.environ.get("CROWD_TOGA_SMOOTH", "24"))):
        Q = P.copy()
        avg = np.zeros_like(P)
        cnt = np.zeros(P.shape[:2] + (1,))
        avg[1:] += P[:-1]
        cnt[1:] += 1
        avg[:-1] += P[1:]
        cnt[:-1] += 1
        avg[:, 1:] += P[:, :-1]
        cnt[:, 1:] += 1
        avg[:, :-1] += P[:, 1:]
        cnt[:, :-1] += 1
        Q = P + 0.5 * (avg / cnt - P)
        # the path's edge keeps its place where it is pinned (the shoulder), elsewhere it is smoothed along the path only
        edge = P[:, 0].copy()
        edge[1:-1] = P[1:-1, 0] + 0.5 * ((P[:-2, 0] + P[2:, 0]) / 2 - P[1:-1, 0])
        Q[:, 0] = np.where(PIN[:, None] > 0.5, P[:, 0], edge)
        P = Q
        if it % 6 == 5:
            P = np.array([[clear(v) for v in row] for row in P])
    # pleats down the width
    phase = np.random.default_rng(seed).uniform(0, 2 * math.pi)
    G = P.copy()
    for i in range(ns):
        for j in range(1, NT + 1):
            tau = j / NT
            n = np.cross(G[min(i + 1, ns - 1), j] - G[max(i - 1, 0), j], G[i, j] - G[i, j - 1])
            ln = np.linalg.norm(n)
            if ln < 1e-9:
                continue
            amp = PLEAT * (0.002 + 0.018 * tau) * min(1.0, H[i] / 0.6)
            P[i, j] = G[i, j] + n / ln * amp * math.sin(2 * math.pi * s[i] / 0.26 + phase + 0.6 * math.sin(3 * tau))
    P = P.reshape(-1, 3)
    ST = ST.reshape(-1, 2)

    # open up collapsed edges (the wrap can fold rows onto each other), keeping clear of the figure
    edges = []
    for i in range(ns):
        for j in range(NT + 1):
            k = i * (NT + 1) + j
            if i + 1 < ns:
                edges.append((k, k + NT + 1))
            if j < NT:
                edges.append((k, k + 1))
    E = np.array(edges)
    rest = np.linalg.norm(ST[E[:, 0]] - ST[E[:, 1]], axis=1)
    fixed = np.tile(np.arange(NT + 1), ns) == 0
    for it in range(16):
        dv = P[E[:, 1]] - P[E[:, 0]]
        ln = np.linalg.norm(dv, axis=1) + 1e-9
        err = np.where(ln < 0.7 * rest, (ln - rest) / ln, 0.0)
        corr = dv * err[:, None] * 0.3
        acc = np.zeros_like(P)
        cnt = np.zeros(len(P))
        np.add.at(acc, E[:, 0], corr)
        np.add.at(acc, E[:, 1], -corr)
        np.add.at(cnt, E[:, 0], 1)
        np.add.at(cnt, E[:, 1], 1)
        P = P + np.where(fixed[:, None], 0.0, acc / np.maximum(cnt, 1)[:, None])
        if it % 4 == 3:
            P = np.array([clear(v) for v in P])
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    vs = [bm.verts.new(tuple(p)) for p in P]
    hmax = float(H.max())
    for i in range(ns - 1):
        for j in range(NT):
            a = i * (NT + 1) + j
            f = bm.faces.new((vs[a], vs[a + NT + 1], vs[a + NT + 2], vs[a + 1]))
            for lp, k in zip(f.loops, (a, a + NT + 1, a + NT + 2, a + 1)):
                lp[uvl].uv = (ST[k, 0] / total, ST[k, 1] / hmax)
    o = kit.from_bmesh(bm, "Toga")
    jj = np.tile(np.arange(NT + 1), ns)
    ii = np.repeat(np.arange(ns), NT + 1)
    pin = o.vertex_groups.new(name="pin")
    for k in range(len(P)):
        w = PIN[ii[k]] if jj[k] <= 1 else 0.0
        if w > 0.01:
            pin.add([k], float(w), "REPLACE")
    start = P.copy()
    # simulate on the figure (standing still), with seat and floor
    under = kit.static_collider(solid, off=0.008)
    ground = None
    if not seated:
        ground = kit.new_object("TogaFloor", [(-2, -2, sole_z), (2, -2, sole_z), (2, 2, sole_z), (-2, 2, sole_z)], [(0, 1, 2, 3)])
        kit.collider(ground, 20.0, 0.004)
    frames = int(os.environ.get("CROWD_TOGA_FRAMES", "0"))
    if frames == 0:
        bpy.data.objects.remove(under)
        if ground:
            bpy.data.objects.remove(ground)
        o.vertex_groups.clear()
        return [o]
    c = kit.cloth(o, frames, pin="pin", stiff=15.0, bend=1.6, mass=0.6, self_collide=True, quality=8)
    c.settings.tension_damping = c.settings.compression_damping = c.settings.shear_damping = 5.0
    c.collision_settings.self_distance_min = 0.007
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, frames
    for f in range(1, frames + 1):
        scene.frame_set(f)
    kit.bake(o)
    bpy.data.objects.remove(under)
    if ground:
        bpy.data.objects.remove(ground)
    o.vertex_groups.clear()
    V = kit.points(o)
    # points caught between colliders (edges stretched far past their start) go back among their neighbours
    L0 = np.linalg.norm(start[E[:, 0]] - start[E[:, 1]], axis=1) + 1e-6
    nb = [[] for _ in range(len(V))]
    for a, b in E:
        nb[a].append(b)
        nb[b].append(a)
    for _ in range(100):
        bad = np.unique(E[np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1) > 1.8 * L0 + 0.006].ravel())
        if not len(bad):
            break
        for v in bad:
            V[v] = V[nb[v]].mean(0)
    # the umbo: a pouch of the balteus pulled out over the belly, where the band climbs from the sinus to the chest
    k = int(np.argmin(np.abs(s - (seg[sinus[-1]] - 0.10))))
    cu = V[(ii == k) & (jj <= 3)].mean(0)
    g = np.exp(-(np.linalg.norm(V - cu, axis=1) / 0.07) ** 2) * (jj < NT * 0.4)
    V = V + g[:, None] * np.array((0.0, -0.045, -0.035))
    kit.set_points(o, V)
    # what is still torn (faces with an edge at more than twice its start length) goes
    long = np.linalg.norm(V[E[:, 0]] - V[E[:, 1]], axis=1) > 2.0 * L0 + 0.01
    torn = set(map(tuple, np.sort(E[long], 1)))
    bm = bmesh.new()
    bm.from_mesh(o.data)
    gone = [f for f in bm.faces if any(tuple(sorted((e.verts[0].index, e.verts[1].index))) in torn for e in f.edges)]
    bmesh.ops.delete(bm, geom=gone, context="FACES")
    bm.to_mesh(o.data)
    bm.free()
    print("toga: %d torn faces removed" % len(gone))
    print("toga: path %.2f m, %d x %d points, %s" % (total, ns, NT + 1, "seated" if seated else "standing"))
    return [o]

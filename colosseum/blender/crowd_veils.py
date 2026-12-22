"""A veiled or hooded figure's veil draped onto the MetaHuman head fitted in its place, by Blender's cloth simulation,
and the figure's rest mesh with that drape for the seats that show the head.

    blender -b --factory-startup -P blender/crowd_veils.py -- <mh dir> <n> [<n> ...]

The user (2026-12-22): the hood sits too far back and merges with the head; drape it as cloth, with collision. So:
1. the figure's outer garment (kind 4) round the head is set up close over the fitted head (blender/crowd_mhheads.py,
   <mh dir>/Fig<NN>_MHhead.npz): each point along the line from the cranium's middle to 12 mm off the head's outermost
   skin, and the front edge brought forward to the hairline, so that it frames the face as a palla drawn over the head;
2. Blender's cloth: collision with the head and a hair proxy (the head 6 mm out over the scalp: the hair is laid flat
   under a veil) and with the body, self-collision, gravity; pinned where it rests on the body (below the neck, or
   further than 13 cm from the head), the pin let go gradually above, the front edge held at the hairline; heavy
   wool (stiff in bending, as stiff in compression as in tension, damped); the veil cut finer (each edge in three);
   144 frames at 24 a second; then one smoothing pass over the free cloth and the collision checked again;
3. the figure's rest mesh (assets/crowd/full/near/Fig<NN>_0.fbx) with the settled veil and its normals there, as
   <mh dir>/Fig<NN>_Rest.fbx: ue/scripts/crowd_grooms.py import_mh makes it /Game/Runtime/MHHeads/SM_Fig<NN>_Rest,
   which AColosseumCrowd draws in place of the rest mesh on the few seats that show the MetaHuman head; the
   instanced crowd keeps its own;
4. checked: every head point the veil covered before stays covered (a line out from the cranium's middle through it
   meets the draped veil), and how many veil points come nearer the skin than 6 mm.
"""
import json
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FULL = os.path.join(ROOT, "assets", "crowd", "full")
OFF = 0.010            # m: the set-up's distance from the head with its hair
OFF_FRONT = 0.002      # m: the same along the front edge (at the hairline)
EAR_FRONT = 0.025      # m forward of the cranium's middle: the sides drawn at least this far forward, over the ears
HAIR = 0.006           # m: the hair proxy over the scalp
ENVELOPE = 40          # smoothing passes of the envelope over the head (the hollows filled in)
HAIRLINE = 0.045       # m above the brows' middle, over the forehead's middle
FRAMES = int(os.environ.get("VEIL_FRAMES", "144"))     # 6 s at 24 a second
ENV = lambda k, d: float(os.environ.get(k, d))
BACK = -1.6            # rad: the angle (from the top, towards the front) down the back from which the cloth is drawn forward


def log(m):
    print("[crowd_veils] " + m, flush=True)


def mesh_object(name, pts, tris):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in pts], [], [tuple(int(i) for i in t) for t in tris])
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    return o


def smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3 - 2 * x)


def drape(mh, n):
    fig = np.load(os.path.join(FULL, "fig", "v%02d_0.npz" % n))
    p, tris, kind = fig["p"].astype(np.float64), fig["tris"], fig["kind"]
    H = np.load(os.path.join(mh, "Fig%02d_MHhead.npz" % n))
    hp, ht = H["p"].astype(np.float64), H["tris"]
    brows, cen, cut_p, cut_n = H["brows"], H["skull"], H["cut_p"], H["cut_n"]
    head = BVHTree.FromPolygons([tuple(v) for v in hp], [tuple(int(i) for i in t) for t in ht])

    def outer(dirn):
        far, start = None, cen.copy()
        for _ in range(4):
            hit = head.ray_cast(Vector(start), Vector(dirn), 0.3)
            if hit[0] is None:
                break
            far = np.linalg.norm(np.array(hit[0]) - cen)
            start = np.array(hit[0]) + dirn * 0.0005
        return far

    fwd = brows - cen
    fwd = fwd - cut_n * (fwd @ cut_n)
    fwd /= np.linalg.norm(fwd)
    side = np.cross(cut_n, fwd)
    h = (p - cut_p) @ cut_n
    # the head as the cloth meets it: over the scalp, the ears and the back of the head, a smooth envelope of the
    # head with its hair (seen from the cranium's middle: in each direction the outermost skin, the hair's
    # thickness over it, the hollows behind the ears and above the nape filled in), so that the wool spans the ears
    # as a heavy cloth does instead of folding into every hollow; the face and the neck left as they are
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
    D = np.array([tuple(v.co) for v in bm.verts])
    D /= np.linalg.norm(D, axis=1, keepdims=True)
    DF = np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    r_raw = np.array([outer(d) or np.nan for d in D])
    hit = cen + D * np.nan_to_num(r_raw)[:, None]
    face = (D @ fwd > 0.3) & ((hit - brows) @ cut_n < 0.03)
    keep = np.isfinite(r_raw) & ~face & ((hit - cut_p) @ cut_n > 0.02)
    r_raw = np.where(keep, r_raw + HAIR, 0.0)
    nbr = [[] for _ in range(len(D))]
    for a_, b_, c_ in DF:
        nbr[a_] += [b_, c_]
        nbr[b_] += [a_, c_]
        nbr[c_] += [a_, b_]
    nbr = [np.unique(x) for x in nbr]
    r_env = r_raw.copy()
    for _ in range(ENVELOPE):
        m = np.array([r_env[x][keep[x]].mean() if keep[x].any() else 0.0 for x in nbr])
        r_env = np.where(keep, np.maximum(r_raw, m), 0.0)
    helmet_p = cen + D * r_env[:, None]
    helmet_t = DF[keep[DF].all(1)]
    kd = KDTree(len(D))
    for k, d in enumerate(D):
        kd.insert(Vector(d), k)
    kd.balance()

    def envelope(dirn):
        k = kd.find(Vector(dirn))[1]
        if keep[k]:
            return r_env[k]
        far = outer(dirn)
        return None if far is None else far
    vt = tris[(kind[tris] == 4).all(1)]
    used = np.unique(vt)
    # how free each of its points is: 1 round the head, 0 where it rests on the body
    # (the gap to the MetaHuman head it is draped onto: a hood's peak, standing well off the figure's own head, is
    # free too)
    free = np.zeros(len(p))
    for i in used:
        loc, _, _, gap = head.find_nearest(Vector(p[i]), 0.5)
        b = (0.20 - gap) / 0.06 if loc is not None else 0.0
        free[i] = smoothstep((h[i] + 0.06) / 0.08) * smoothstep(b)
    # 1. the set-up: close over the head, the front edge at the hairline
    edges = {}
    for t in vt:
        for a_, b_ in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            k = (min(a_, b_), max(a_, b_))
            edges[k] = edges.get(k, 0) + 1
    boundary = set(i for k, c in edges.items() if c == 1 for i in k)
    start = p.copy()
    # the cloth brought forward over the head: seen from the cranium's middle, each point's angle from the top towards
    # the front (phi), from BACK down the back, stretched so that the veil's front edge, band by band across the head,
    # comes to the hairline
    U = p - cen
    U /= np.maximum(np.linalg.norm(U, axis=1, keepdims=True), 1e-9)
    ua, ub, uc = U @ cut_n, U @ fwd, U @ side
    phi = np.arctan2(ub, ua)
    bands = np.linspace(-0.8, 0.8, 9)
    scale_b = np.ones(len(bands))
    hair_b = np.full(len(bands), 0.4)
    for k, c0 in enumerate(bands):
        m = np.array([i for i in used if free[i] > 0.5 and abs(uc[i] - c0) < 0.1 and ua[i] > -0.3])
        if not len(m):
            continue
        edge = phi[m].max()
        lat = c0 * 0.08
        line = HAIRLINE - 0.015 * min(abs(lat) / 0.07, 1.0) ** 2
        aim = brows + cut_n * line + side * lat - cen
        hair = np.arctan2(aim @ fwd, aim @ cut_n)
        log("band %.1f: edge %.2f, hairline %.2f rad (%d points)" % (c0, edge, hair, len(m)))
        hair_b[k] = hair
        if edge < hair:
            scale_b[k] = min((hair - BACK) / (edge - BACK), 1.8)
    DIR, PH = {}, {}
    for i in used:
        if free[i] <= 0.0:
            continue
        dirn = U[i]
        ph = phi[i]
        if phi[i] > BACK:
            sk = 1.0 + (np.interp(uc[i], bands, scale_b) - 1.0) * free[i]
            ph = BACK + (phi[i] - BACK) * sk
            rad = np.hypot(ua[i], ub[i])
            dirn = cut_n * rad * np.cos(ph) + fwd * rad * np.sin(ph) + side * uc[i]
            dirn /= np.linalg.norm(dirn)
        DIR[i], PH[i] = dirn, ph
    # the sides over the ears: seen from above, each point's angle from the front (theta, 0 in front, pi behind)
    # stretched band by band down the side of the head so that the cloth comes forward of the ear (EAR_FRONT
    # forward of the cranium's middle), as a palla drawn over the head covers the ears
    ids = np.array(list(DIR))
    if len(ids):
        Dv = np.array([DIR[i] for i in ids])
        up_d = ((cen + Dv * 0.09) - brows) @ cut_n
        x_, y_ = Dv @ fwd, Dv @ side
        th = np.arctan2(np.abs(y_), x_)
        th_new = th.copy()
        los = np.arange(-0.11, 0.03, 0.02)
        for sgn in (1, -1):
            ks = np.ones(len(los))
            for b_, lo in enumerate(los):
                m = (np.sign(y_) == sgn) & (up_d >= lo) & (up_d < lo + 0.02) & (free[ids] > 0.5)
                if m.sum() < 3:
                    continue
                r = np.hypot(x_[m], y_[m]).mean()
                target = np.arccos(np.clip(EAR_FRONT / max(r * 0.09, 1e-6), -1.0, 1.0)) if r > 0.2 else None
                edge = th[m].min()
                if target is not None and edge > target:
                    ks[b_] = (np.pi - target) / (np.pi - edge)
            # (from band to band smoothly, fading out above and below the bands)
            m = np.sign(y_) == sgn
            kk = np.interp(up_d[m], np.r_[los[0] - 0.03, los + 0.01, los[-1] + 0.05], np.r_[1.0, ks, 1.0])
            th_new[m] = np.pi - (np.pi - th[m]) * kk
        for j, i in enumerate(ids):
            if th_new[j] == th[j]:
                continue
            w = free[i]
            t_ = th[j] + (th_new[j] - th[j]) * w
            hz = Dv[j] @ cut_n
            rr = np.hypot(x_[j], y_[j])
            d = cut_n * hz + fwd * rr * np.cos(t_) + side * np.sign(y_[j]) * rr * np.sin(t_)
            DIR[i] = d / np.linalg.norm(d)
    for i, dirn in DIR.items():
        ph = PH[i]
        far = envelope(dirn)
        if far is None:
            continue
        # (close over the head; closest along the front edge, which lies on the hair at the hairline)
        t = np.clip((ph - (np.interp(uc[i], bands, hair_b) - 0.3)) / 0.3, 0.0, 1.0)
        start[i] = p[i] + (cen + dirn * (far + OFF * (1.0 - t) + OFF_FRONT * t) - p[i]) * free[i]
    nb = [[] for _ in range(len(p))]
    for a_, b_ in edges:
        nb[a_].append(b_)
        nb[b_].append(a_)
    mv = start - p
    for _ in range(4):
        m2 = mv.copy()
        for i in used:
            if nb[i] and free[i] > 0.0 and i not in boundary:
                m2[i] = 0.5 * mv[i] + 0.5 * mv[nb[i]].mean(0)
        mv = m2
    start = p + mv
    # pinned: where it rests on the body; the front edge held at the hairline (as a palla is held by its pins or
    # its weight on the head), the cloth near it firmly and the rest round the head lightly (it settles from the
    # set-up, it does not slide off backwards)
    # (and along the front edge down the temples and in front of the ears, so the cloth cannot bunch at the ear)
    front = np.array([i for i in used if free[i] > 0.5 and (
        ((start[i] - cen) @ fwd > 0.0 and abs((start[i] - brows) @ side) < 0.075 and ((start[i] - brows) @ cut_n) < HAIRLINE + 0.02)
        or (i in boundary and (start[i] - cen) @ fwd > 0.5 * EAR_FRONT and -0.10 < ((start[i] - brows) @ cut_n) < HAIRLINE + 0.02))])
    near_front = np.full(len(p), 1.0)
    if len(front):
        fb = BVHTree.FromPolygons([tuple(v) for v in start[front]], [(k, k, k) for k in range(len(front))])
        for i in used:
            loc, _, _, dd = fb.find_nearest(Vector(start[i]), 0.5)
            near_front[i] = dd if loc is not None else 1.0
    pin = np.ones(len(p))
    for i in used:
        held = 1.0 if near_front[i] < 0.005 else (0.7 if near_front[i] < 0.03 else 0.3)
        pin[i] = max(1.0 - free[i], held * free[i])
    # 2. the cloth, on the figure's own mesh (the project's rest mesh: its UVs, offsets and shade come along), the
    # veil cut finer for the simulation (each edge in three)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    src = os.path.join(os.environ.get("CROWD_NEAR_SRC") or os.path.join(FULL, "near"), "Fig%02d_0.fbx" % n)
    bpy.ops.import_scene.fbx(filepath=src, use_custom_normals=True)
    fig_o = next(x for x in bpy.data.objects if x.type == "MESH")
    bpy.context.view_layer.objects.active = fig_o
    fig_o.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    me = fig_o.data
    if len(me.vertices) != len(p):
        raise RuntimeError("Fig%02d_0.fbx: %d points, the figure %d" % (n, len(me.vertices), len(p)))
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    A, *_ = np.linalg.lstsq(np.c_[p, np.ones(len(p))], co, rcond=None)
    err = np.abs(np.c_[p, np.ones(len(p))] @ A - co).max()
    if err > 1e-4:
        raise RuntimeError("Fig%02d_0.fbx: its points are not the figure's (%.5f off)" % (n, err))
    to_file = lambda x: np.c_[x, np.ones(len(x))] @ A
    Ainv = np.linalg.pinv(np.r_[A.T, [[0, 0, 0, 1]]])
    to_fig = lambda x: (np.c_[x, np.ones(len(x))] @ Ainv.T)[:, :3]
    me.vertices.foreach_set("co", to_file(start).ravel())
    vg = fig_o.vertex_groups.new(name="pin")
    for i in used:
        vg.add([int(i)], float(pin[i]), "REPLACE")
    is_veil = np.zeros(len(p), bool)
    is_veil[used] = True
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    for poly in me.polygons:
        poly.select = bool(is_veil[list(poly.vertices)].all())
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    veil_o = next(x for x in bpy.data.objects if x.type == "MESH" and x is not fig_o)
    veil_o.name = "veil"
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = veil_o
    veil_o.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.subdivide(number_cuts=2)
    bpy.ops.object.mode_set(mode="OBJECT")
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, FRAMES
    mod = veil_o.modifiers.new("cloth", "CLOTH")
    cs = mod.settings
    # heavy wool: stiff in bending, heavy, damped, as stiff in compression as in tension (it hangs in a few broad
    # folds and does not buckle into small creases)
    cs.quality = int(ENV("VEIL_QUALITY", "16"))
    cs.mass = ENV("VEIL_MASS", "0.6")
    cs.air_damping = ENV("VEIL_AIR", "5.0")
    cs.tension_stiffness = ENV("VEIL_TENSION", "40.0")
    cs.compression_stiffness = ENV("VEIL_COMPRESSION", "40.0")
    cs.shear_stiffness = ENV("VEIL_SHEAR", "20.0")
    cs.bending_stiffness = ENV("VEIL_BEND", "30.0")
    cs.bending_damping = 1.0
    cs.vertex_group_mass = "pin"
    cs.pin_stiffness = 2.0
    cc = mod.collision_settings
    cc.use_collision = True
    cc.distance_min = 0.003
    cc.use_self_collision = True
    cc.self_distance_min = 0.002
    cc.collision_quality = 4
    mod.point_cache.frame_start, mod.point_cache.frame_end = 1, FRAMES
    # the colliders: the head with the hair proxy round it, and the body below the neck (in the file's frame)
    hn = np.zeros_like(hp)
    tri_n = np.cross(hp[ht[:, 1]] - hp[ht[:, 0]], hp[ht[:, 2]] - hp[ht[:, 0]])
    for k in range(3):
        np.add.at(hn, ht[:, k], tri_n)
    hn /= np.maximum(np.linalg.norm(hn, axis=1, keepdims=True), 1e-9)
    hn *= np.where(((hp - cen) * hn).sum(1, keepdims=True) < 0, -1.0, 1.0)
    scalp = ((hp - brows) @ cut_n > 0.02) | ((hp - cen) @ fwd < -0.02)
    proxy = hp + hn * np.where(scalp, HAIR, 0.0)[:, None]
    head_o = mesh_object("head", to_file(proxy), ht)
    helmet_o = mesh_object("helmet", to_file(helmet_p), helmet_t)
    cen_f = to_file(cen[None])[0]
    body_o = mesh_object("body", to_file(p), tris[(kind[tris].min(1) <= 3) & (h[tris].max(1) < 0.0)])
    for o in (head_o, helmet_o, body_o):
        o.modifiers.new("collision", "COLLISION")
        o.collision.thickness_outer = 0.003
        o.collision.cloth_friction = 5.0
    for f in range(1, FRAMES + 1):
        sc.frame_set(f)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = veil_o
    veil_o.select_set(True)
    bpy.ops.object.modifier_apply(modifier="cloth")
    vco = np.empty(len(veil_o.data.vertices) * 3)
    veil_o.data.vertices.foreach_get("co", vco)
    vco = vco.reshape(-1, 3)
    # small crumples smoothed out of the free cloth (SMOOTH passes, the pinned parts held), then the collision
    # checked again: a point nearer the head (with its hair) than 3 mm, or inside it, set 3 mm out
    gi = veil_o.vertex_groups["pin"].index
    held = np.array([next((g.weight for g in v.groups if g.group == gi), 1.0) for v in veil_o.data.vertices])
    ev = np.empty(len(veil_o.data.edges) * 2, np.int64)
    veil_o.data.edges.foreach_get("vertices", ev)
    ev = ev.reshape(-1, 2)
    deg = np.bincount(ev.ravel(), minlength=len(vco)).astype(float)
    bnd_e = {}
    for poly in veil_o.data.polygons:
        for k in poly.edge_keys:
            bnd_e[k] = bnd_e.get(k, 0) + 1
    on_edge = np.zeros(len(vco), bool)
    for k, c in bnd_e.items():
        if c == 1:
            on_edge[list(k)] = True
    w = np.where(on_edge, 0.0, 1.0 - held) * 0.5
    for _ in range(int(ENV("VEIL_SMOOTH", "1"))):
        acc = np.zeros_like(vco)
        np.add.at(acc, ev[:, 0], vco[ev[:, 1]])
        np.add.at(acc, ev[:, 1], vco[ev[:, 0]])
        mean = acc / np.maximum(deg, 1.0)[:, None]
        vco = vco + (mean - vco) * w[:, None]
    both_p = np.r_[to_file(proxy), to_file(helmet_p)]
    both_t = [tuple(int(i) for i in t) for t in ht] + [tuple(int(i) + len(proxy) for i in t) for t in helmet_t]
    proxy_t = BVHTree.FromPolygons([tuple(v) for v in both_p], both_t)
    pushed = 0
    for j in range(len(vco)):
        loc, nrm, _, dd = proxy_t.find_nearest(Vector(vco[j]), 0.01)
        if loc is None:
            continue
        out = np.array(loc) - cen_f
        nn = np.array(nrm)
        if nn @ out < 0:
            nn = -nn
        inside = (vco[j] - np.array(loc)) @ nn < 0
        if inside or dd < 0.003:
            vco[j] = np.array(loc) + nn * 0.003
            pushed += 1
    veil_o.data.vertices.foreach_set("co", vco.ravel())
    veil_o.data.update()
    log("Fig%02d: %d veil points set out to 3 mm from the head after smoothing" % (n, pushed))
    veil_fig = to_fig(vco)
    vtris = []
    for poly in veil_o.data.polygons:
        vs = list(poly.vertices)
        for k in range(1, len(vs) - 1):
            vtris.append((vs[0], vs[k], vs[k + 1]))
    # 3. the checks
    before = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(int(i) for i in t) for t in vt])
    after = BVHTree.FromPolygons([tuple(v) for v in veil_fig], vtris)
    covered = bare = 0
    for i in np.unique(ht):
        if (hp[i] - cut_p) @ cut_n < 0.03:
            continue
        v = hp[i] - cen
        v /= np.linalg.norm(v)
        o_ = Vector(proxy[i] + v * 0.001)
        if before.ray_cast(o_, Vector(v), 0.4)[0] is None:
            continue
        covered += 1
        if after.ray_cast(o_, Vector(v), 0.4)[0] is None:
            bare += 1
    near = 0
    for q in veil_fig:
        loc, _, _, dd = head.find_nearest(Vector(q), 0.02)
        near += int(loc is not None and dd < 0.006)
    np.savez_compressed(os.path.join(mh, "Fig%02d_veilsim.npz" % n), start=start, settled_p=veil_fig, settled_t=np.array(vtris), free=free)
    log("Fig%02d: front brought forward by %s" % (n, " ".join("%.2f" % x for x in scale_b)))
    log("Fig%02d: veil draped: %d points simulated; of %d head points it covered, %d bare; %d veil points under 6 mm from the skin" % (
        n, len(veil_fig), covered, bare, near))
    # 4. the rest mesh with the drape: the figure as it was, the veil draped (smooth, its normals its own)
    for poly in veil_o.data.polygons:
        poly.use_smooth = True
    if veil_o.data.has_custom_normals:
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    bpy.ops.object.select_all(action="DESELECT")
    for o in (head_o, helmet_o, body_o):
        bpy.data.objects.remove(o, do_unlink=True)
    me.vertices.foreach_set("co", co.ravel())       # (the figure's own points; the veil is the separated part)
    me.update()
    fig_o.select_set(True)
    veil_o.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(mh, "Fig%02d_Rest.fbx" % n), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE", colors_type="LINEAR", use_custom_props=False)
    jp = os.path.join(mh, "Fig%02d_MH.json" % n)
    info = json.load(open(jp))
    info["rest"] = "Fig%02d_Rest.fbx" % n
    info["veil_bare"] = bare
    json.dump(info, open(jp, "w"), indent=1)
    return bare


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    mh = argv[0]
    for a in argv[1:]:
        drape(mh, int(a))


if __name__ == "__main__":
    main()

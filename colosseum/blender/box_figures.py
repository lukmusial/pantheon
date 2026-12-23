"""The people in the two boxes on the short axis: the praetorians behind Hadrian (south, bay 60) and, facing them across
the arena (north, bay 20), the editor of the games on his chair with a Vestal and a praetorian (reference/sources.md,
"The boxes on the short axis").

    blender -b --factory-startup -P blender/box_figures.py -- guard GuardA|GuardB|GuardC
    blender -b --factory-startup -P blender/box_figures.py -- seated Editor|Vestal

Reads and writes assets/emperor (git-ignored: MetaHuman-derived meshes and textures stay out of the repository):
    guards/src/, hadrian/src/   the figures as first exported from the EmperorMH test project (2026-12-15), kept as
                                they were: GuardA, GuardB (bodies, faces, idle loops) and Hadrian (seated, dressed)
    mh/<Preset>/                MetaHuman Creator presets exported by ue/scripts/mh_export.py (Face.fbx, Body.fbx in
                                the A pose, the face textures from the Creator's local texture synthesis, body textures)
    guards/SK_<Name>.fbx, A_<Name>_Idle.fbx, <Name>_Hair.abc, <Name>_Crest.abc     written here (ue/scripts/emperor.py)
    box20/SK_<Name>.fbx, A_<Name>_Idle.fbx                                          written here

Guards. The first export's bodies had the trunk and the tops of the arms cut away under the kit, and the kit did not
cover them (a torn tunic, a mail shirt open at the arms): from close by one looked into the hollow body. The body is
made whole again from a MetaHuman body of the same topology (matched vertex by vertex through the UVs; the missing
part takes the template's shape, bent to the guard's pose, plus the guard's own offset carried in smoothly from the
edge), and the kit is built anew on it, every piece from the body's own surface so that nothing passes through it:
tunic with short sleeves and a pleated skirt, mail shirt with short sleeves, belt, a military cloak pinned at both
shoulders, and an Imperial Gallic helmet (bowl, brow reinforcement, neck guard, hinged cheek pieces, ear guards, crest
holder and a horsehair crest), fitted to the skull by casting rays at it and skinned to the head bone alone, so it
stays on the head however he moves. Shoes, shield, spear and sword are kept from the first export.

Seated figures. The editor and the Vestal are new MetaHuman Creator figures (presets, local only) seated in Hadrian's
pose; their clothes are Hadrian's drape (tunic and toga, simulated in the first export) carried over onto their bodies:
Hadrian's body is matched to theirs through the UVs, his clothes are bound to it with a surface deform and follow it
into the new shape. The editor wears it as the toga praetexta; for the Vestal the tunic becomes a stola to the feet,
the toga a palla, and she gets the suffibulum, the infula and the vittae.
"""
import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import seat_contact as SC                                   # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "emperor")
GROOM_SCALE = 100.0       # the grooms' Alembic files are in centimetres (ue/scripts/emperor.py imports them unscaled)
OLD_KIT = ("Tunic", "Mail", "Cloak", "Helmet", "Cheeks", "CrestBase", "Belt", "Skirt")
KEEP_KIT = ("Shoes", "Shield", "Spear", "Gladius", "Sphere")


def log(m):
    print("[box_figures] " + m, flush=True)


# ---------------------------------------------------------------- scene helpers

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, use_anim=True, ignore_leaf_bones=False, automatic_bone_orientation=False)
    return [o for o in bpy.data.objects if o not in before]


def armature_of(objs):
    return next(o for o in objs if o.type == "ARMATURE")


def remove(objs):
    for o in list(objs):
        bpy.data.objects.remove(o, do_unlink=True)


def world_co(o):
    m = o.matrix_world
    return np.array([m @ v.co for v in o.data.vertices])


def evaluated_co(o):
    """vertex positions with the modifiers (the armature's pose) applied, world space"""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    m = o.matrix_world
    co = np.array([m @ v.co for v in me.vertices])
    ev.to_mesh_clear()
    return co


def material(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def weights_of(o):
    """{vertex index: {group name: weight}}"""
    names = {g.index: g.name for g in o.vertex_groups}
    return {v.index: {names[g.group]: g.weight for g in v.groups if g.weight > 0} for v in o.data.vertices}


def set_weights(o, w):
    for v, gw in w.items():
        for name, x in gw.items():
            g = o.vertex_groups.get(name) or o.vertex_groups.new(name=name)
            g.add([v], x, "REPLACE")


def bind_to(o, arm):
    o.parent = arm
    o.matrix_parent_inverse = arm.matrix_world.inverted()
    for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
        o.modifiers.remove(m)
    o.modifiers.new("Armature", "ARMATURE").object = arm


def mesh_object(name, verts, faces, mat, arm=None, weights=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    me.update()
    o = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(o)
    me.materials.append(material(mat))
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    if weights:
        set_weights(o, weights)
    if arm:
        bind_to(o, arm)
    return o


# ---------------------------------------------------------------- matching meshes through their UVs

def uv_keys(o):
    me, uv = o.data, o.data.uv_layers[0].data
    out = {}
    for lp in me.loops:
        out.setdefault(lp.vertex_index, set()).add((round(uv[lp.index].uv[0], 4), round(uv[lp.index].uv[1], 4)))
    return out


def match_by_uv(part, full):
    """part vertex -> full vertex, for meshes cut from the same topology (MetaHuman bodies share theirs)"""
    idx = {}
    for v, keys in uv_keys(full).items():
        for k in keys:
            idx.setdefault(k, set()).add(v)
    out = {}
    for v, keys in uv_keys(part).items():
        c = set()
        for k in keys:
            c |= idx.get(k, set())
        if len(c) == 1:
            out[v] = c.pop()
    return out


def pose_like(arm, target, locate=("root", "pelvis")):
    """bend arm's bones to target's rest directions (world rotations; locations for the root and pelvis only)"""
    bpy.context.view_layer.update()
    tb = {b.name: target.matrix_world @ b.matrix_local for b in target.data.bones}
    bpy.context.view_layer.objects.active = arm
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        if pb.name in tb:
            c = pb.constraints.new("COPY_ROTATION")
            c.target, c.subtarget = target, pb.name
            if pb.name in locate:
                c2 = pb.constraints.new("COPY_LOCATION")
                c2.target, c2.subtarget = target, pb.name
    # the target at rest: its pose cleared
    for pb in target.pose.bones:
        pb.matrix_basis = Matrix()
    bpy.context.view_layer.update()


def apply_pose_as_rest(arm, meshes):
    """the current pose becomes the rest pose, meshes and all (constraints baked first)"""
    bpy.context.view_layer.update()
    mats = {pb.name: pb.matrix.copy() for pb in arm.pose.bones}
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
    for pb in sorted(arm.pose.bones, key=lambda p: len(p.parent_recursive)):
        pb.matrix = mats[pb.name]
        bpy.context.view_layer.update()
    for o in meshes:
        bpy.context.view_layer.objects.active = o
        for m in [m for m in o.modifiers if m.type == "ARMATURE"]:
            # keep the shape, keep the groups
            data = o.data
            ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            new = bpy.data.meshes.new_from_object(ev)
            o.modifiers.remove(m)
            o.data = new
            bpy.data.meshes.remove(data)
            o.modifiers.new("Armature", "ARMATURE").object = arm
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")


def neighbours(faces, n):
    nb = [set() for _ in range(n)]
    for f in faces:
        for i in range(len(f)):
            a, b = f[i], f[(i + 1) % len(f)]
            nb[a].add(b)
            nb[b].add(a)
    return nb


def diffuse(values, known, nb, iters=3000):
    """harmonic fill: unknown entries become the mean of their neighbours, the known ones stay"""
    n = len(nb)
    rows = np.repeat(np.arange(n), [len(s) for s in nb])
    cols = np.fromiter((j for s in nb for j in s), dtype=np.int64, count=len(rows))
    deg = np.maximum(1, np.bincount(rows, minlength=n))[:, None]
    v = values.copy()
    free = ~known
    for _ in range(iters):
        acc = np.zeros_like(v)
        np.add.at(acc, rows, v[cols])
        v[free] = (acc / deg)[free]
    return v


def restore_body(body, arm, template_fbx):
    """Make body whole: the vertices it lacks come from a MetaHuman body of the same topology (template_fbx, A pose),
    bent to arm's rest pose, plus the body's own offset from the template spread in from the edge of the gap."""
    new = import_fbx(template_fbx)
    tarm = armature_of(new)
    tbody = next(o for o in new if o.type == "MESH" and o.name.endswith("LOD0"))
    remove([o for o in new if o.type == "MESH" and o is not tbody])
    m = match_by_uv(body, tbody)
    if len(m) != len(body.data.vertices):
        raise RuntimeError("body does not match the template: %d of %d vertices" % (len(m), len(body.data.vertices)))
    pose_like(tarm, arm)
    pt = evaluated_co(tbody)
    g = world_co(body)
    n = len(tbody.data.vertices)
    known = np.zeros(n, bool)
    d = np.zeros((n, 3))
    for a, b in m.items():
        known[b] = True
        d[b] = g[a] - pt[b]
    faces = [tuple(p.vertices) for p in tbody.data.polygons]
    d = diffuse(d, known, neighbours(faces, n))
    co = pt + d
    for a, b in m.items():
        co[b] = g[a]
    log("%s: %d vertices restored of %d" % (body.name, n - len(m), n))
    # the template's topology and UVs with the new positions; the body's weights where it had the vertex
    me = tbody.data.copy()
    inv = body.matrix_world.inverted()
    for i, v in enumerate(me.vertices):
        v.co = inv @ Vector(co[i])
    bw, tw = weights_of(body), weights_of(tbody)
    back = {b: a for a, b in m.items()}
    w = {i: (bw[back[i]] if i in back else tw[i]) for i in range(n)}
    mats = [s.material for s in body.material_slots]
    old = body.data
    body.data = me
    body.vertex_groups.clear()
    set_weights(body, w)
    me.materials.clear()
    for mt in mats:
        me.materials.append(mt)
    for p in me.polygons:
        p.material_index = 0
    bpy.data.meshes.remove(old)
    remove([tbody, tarm])
    return body


# ---------------------------------------------------------------- reading the body

class Body:
    """the body at rest, for shaping the kit round it: vertices, normals, a ray tree, bone frames, dominant bones"""

    def __init__(self, body, arm):
        self.o, self.arm = body, arm
        bm = bmesh.new()
        bm.from_mesh(body.data)
        bm.transform(body.matrix_world)
        bm.normal_update()
        self.bm = bm
        self.tree = BVHTree.FromBMesh(bm)
        self.co = np.array([v.co for v in bm.verts])
        self.no = np.array([v.normal for v in bm.verts])
        self.faces = [tuple(v.index for v in f.verts) for f in bm.faces]
        self.w = weights_of(body)
        self.bones = {b.name: (arm.matrix_world @ b.head_local, arm.matrix_world @ b.tail_local) for b in arm.data.bones}

    def head(self, name):
        return Vector(self.bones[name][0])

    def share(self, v, prefixes):
        return sum(x for g, x in self.w[v].items() if g.startswith(prefixes))

    def nearest(self, p):
        loc, nrm, i, dist = self.tree.find_nearest(Vector(p))
        return loc, nrm, dist

    def nearest_weights(self, p, k=6):
        """bone weights blended from the k nearest body vertices"""
        d = np.linalg.norm(self.co - np.array(p), axis=1)
        idx = np.argpartition(d, k)[:k]
        out = {}
        tot = 0.0
        for i in idx:
            f = 1.0 / (d[i] + 1e-3)
            tot += f
            for g, x in self.w[int(i)].items():
                out[g] = out.get(g, 0.0) + x * f
        return {g: x / tot for g, x in out.items() if x / tot > 0.01}


def normalise(w, keep=4):
    top = sorted(w.items(), key=lambda kv: -kv[1])[:keep]
    s = sum(x for _, x in top) or 1.0
    return {g: x / s for g, x in top}


# ---------------------------------------------------------------- cutting and offsetting surfaces

def triangles(faces):
    out = []
    for f in faces:
        for i in range(1, len(f) - 1):
            out.append((f[0], f[i], f[i + 1]))
    return out


def blend(wa, wb, t):
    out = {}
    for g, x in wa.items():
        out[g] = out.get(g, 0.0) + x * (1 - t)
    for g, x in wb.items():
        out[g] = out.get(g, 0.0) + x * t
    return out


def level_cut(co, tris, attrs, f):
    """The part of a triangle mesh where f >= 0, cut exactly along f = 0 (a clean hem, not the mesh's zigzag).
    co (n, 3), attrs: per-vertex weight dicts (interpolated on the cut), f (n,). Returns co, tris, attrs, boundary set."""
    co = [Vector(c) for c in co]
    attrs = list(attrs)
    keep = {}
    edge = {}

    def vid(i):
        if i not in keep:
            keep[i] = len(out_co)
            out_co.append(co[i])
            out_w.append(attrs[i])
        return keep[i]

    def cut(a, b):
        k = (min(a, b), max(a, b))
        if k not in edge:
            t = f[a] / (f[a] - f[b])
            edge[k] = len(out_co)
            out_co.append(co[a].lerp(co[b], t))
            out_w.append(blend(attrs[a], attrs[b], t))
            hem.add(edge[k])
        return edge[k]

    out_co, out_w, out_t, hem = [], [], [], set()
    for t in tris:
        s = [f[i] >= 0 for i in t]
        n = sum(s)
        if n == 3:
            out_t.append(tuple(vid(i) for i in t))
        elif n == 0:
            continue
        else:
            # rotate so the odd one out is first
            for r in range(3):
                a, b, c = t[r], t[(r + 1) % 3], t[(r + 2) % 3]
                sa, sb, sc = f[a] >= 0, f[b] >= 0, f[c] >= 0
                if sb == sc != sa:
                    break
            ab, ac = cut(a, b), cut(a, c)
            if sa:      # one inside: a small triangle
                out_t.append((vid(a), ab, ac))
            else:       # two inside: a quad as two triangles
                out_t.append((ab, vid(b), vid(c)))
                out_t.append((ab, vid(c), ac))
    return np.array([tuple(v) for v in out_co]), out_t, out_w, hem


def vertex_normals(co, tris):
    n = np.zeros_like(co)
    t = np.array(tris)
    fn = np.cross(co[t[:, 1]] - co[t[:, 0]], co[t[:, 2]] - co[t[:, 0]])
    for k in range(3):
        np.add.at(n, t[:, k], fn)
    return n / np.maximum(1e-12, np.linalg.norm(n, axis=1))[:, None]


def smooth(co, tris, iters, fixed=None, lam=0.5):
    nb = neighbours(tris, len(co))
    rows = np.repeat(np.arange(len(co)), [len(s) for s in nb])
    cols = np.fromiter((j for s in nb for j in s), dtype=np.int64, count=len(rows))
    deg = np.maximum(1, np.bincount(rows, minlength=len(co)))[:, None]
    c = co.copy()
    for _ in range(iters):
        acc = np.zeros_like(c)
        np.add.at(acc, rows, c[cols])
        new = c + lam * (acc / deg - c)
        if fixed is not None:
            new[fixed] = c[fixed]
        c = new
    return c


def push_out(co, trees, gap, reach=0.05):
    """every point at least gap outside each surface near it (trees: BVH trees whose normals face out); points
    further than reach from a surface are left alone (open surfaces: their edges must not pull far points in)"""
    out = co.copy()
    for i, p in enumerate(out):
        for tree in trees:
            loc, nrm, _, d = tree.find_nearest(Vector(p), reach)
            if loc is None:
                continue
            s = (Vector(p) - loc).dot(nrm)
            if s < gap:
                out[i] = np.array(loc + nrm * gap)
                p = out[i]
    return out


def shell(body, f, offset, smooth_iters=6, min_gap=None, trees=()):
    """the body's surface where f(vertex) >= 0, cut along f = 0, lifted off the skin by offset, smoothed over the
    hollows like cloth and kept min_gap clear of the skin and of the layers under it (trees)"""
    tris = triangles(body.faces)
    fv = np.array([f(i, body.co[i]) for i in range(len(body.co))])
    co = body.co + body.no * offset
    co, tris, w, hem = level_cut(co, tris, [body.w[i] for i in range(len(body.co))], fv)
    # drop the unused vertices of the cut (level_cut only adds used ones) and smooth like cloth
    co = smooth(co, tris, smooth_iters)
    co = push_out(co, (body.tree,) + tuple(trees), min_gap if min_gap is not None else offset * 0.8)
    return co, tris, [normalise(x) for x in w], hem


# ---------------------------------------------------------------- the praetorian's kit

ARM_BONES = ("upperarm", "lowerarm", "hand", "thumb", "index", "middle", "ring", "pinky")
LEG_BONES = ("thigh", "calf", "foot", "ball")


def side_share(w, bones, side):
    return sum(x for g, x in w.items() if g.startswith(bones) and g.endswith("_" + side))


def along(p, a, b):
    """where p projects on the segment a-b, 0 at a, 1 at b"""
    ab = b - a
    return float(np.dot(p - a, ab) / np.dot(ab, ab))


def upper_arm_t(body, side, p):
    return along(np.array(p), np.array(body.head("upperarm_" + side)), np.array(body.head("lowerarm_" + side)))


def neckline(body, p, front_drop, back_drop, radius, half=0.06):
    """>= 0 outside the neck opening: an oval round the neck, lower in front than behind"""
    n = body.head("neck_01")
    s = max(-1.0, min(1.0, (p[1] - n.y) / half))         # -1 in front (-Y), +1 behind
    z = n.z - (front_drop + back_drop) / 2 + (front_drop - back_drop) / 2 * s
    dx, dy = p[0] - n.x, (p[1] - n.y) * (1.15 if p[1] < n.y else 1.4)
    return max(math.hypot(dx, dy) - radius, z - p[2])


def garment_field(body, sleeve, front_drop, back_drop, bottom, radius=0.085):
    def f(i, p):
        w = body.w[i]
        out = p[2] - bottom
        out = min(out, neckline(body, p, front_drop, back_drop, radius))
        for s in ("l", "r"):
            if side_share(w, ARM_BONES, s) > 0.5:
                out = min(out, sleeve - upper_arm_t(body, s, p))
        return out
    return f


def tree_of(co, tris):
    return BVHTree.FromPolygons([tuple(v) for v in co], [tuple(t) for t in tris])


def polar_radius(points, centre, bins):
    """max radius per angle bin round a vertical axis (angle 0 = front, -Y), empty bins filled from their neighbours"""
    r = np.full(bins, np.nan)
    d = points[:, :2] - centre[:2]
    ang = (np.arctan2(d[:, 0], -d[:, 1]) % (2 * math.pi)) / (2 * math.pi) * bins
    rad = np.linalg.norm(d, axis=1)
    for k, x in zip(ang.astype(int) % bins, rad):
        if np.isnan(r[k]) or x > r[k]:
            r[k] = x
    ok = ~np.isnan(r)
    if not ok.any():
        return None
    idx = np.arange(bins)
    r = np.interp(idx, idx[ok], r[ok], period=bins)
    r = np.maximum(r, (np.roll(r, 1) + np.roll(r, -1)) / 2)      # cloth bridges small dips
    return (np.roll(r, 1) + r + np.roll(r, -1)) / 3


def ring_at(c, r, z, bins):
    return np.array([(c[0] + r[j] * math.sin(2 * math.pi * j / bins), c[1] - r[j] * math.cos(2 * math.pi * j / bins), z) for j in range(bins)])


def loft(rings, centre):
    """rings: (n, 3) arrays of the same n, closed round, top to bottom; quads between them, facing away from centre"""
    n = len(rings[0])
    co = np.concatenate(rings)
    tris = []
    for k in range(len(rings) - 1):
        for j in range(n):
            a, b = k * n + j, k * n + (j + 1) % n
            tris += [(a, a + n, b + n), (a, b + n, b)]
    t0 = tris[0]
    nrm = np.cross(co[t0[1]] - co[t0[0]], co[t0[2]] - co[t0[0]])
    out = co[t0[0]] - np.array([centre[0], centre[1], co[t0[0]][2]])
    if np.dot(nrm, out) < 0:
        tris = [(a, c, b) for a, b, c in tris]
    return co, tris


def non_arm_points(body):
    keep = [i for i in range(len(body.co)) if side_share(body.w[i], ARM_BONES, "l") + side_share(body.w[i], ARM_BONES, "r") < 0.3]
    return body.co[keep]


def skirt(body, centre, top_z, hem_z, offset, folds=22, bins=96):
    """the tunic's skirt, from under the mail to above the knee: it hangs from the widest part of hips and legs above
    each level, a little flared, in soft pleats; weights from the pelvis, more of the thighs towards the hem"""
    pts = non_arm_points(body)
    levels = np.linspace(top_z, hem_z, 26)
    rmax, rings, wts = None, [], []
    for k, z in enumerate(levels):
        r = polar_radius(pts[np.abs(pts[:, 2] - z) < 0.015], centre, bins)
        rmax = r if rmax is None else np.maximum(rmax, r)
        u = k / (len(levels) - 1)
        rr = np.array([rmax[j] + offset + 0.045 * u * u + 0.0045 * (0.3 + u) * math.sin(folds * 2 * math.pi * j / bins) for j in range(bins)])
        ring = ring_at(centre, rr, z, bins)
        rings.append(ring)
        for p in ring:
            nw = body.nearest_weights((p[0], p[1], max(z, hem_z + 0.15)))
            wts.append(normalise(blend({"pelvis": 1.0}, nw, 0.1 + 0.4 * u)))
    co, tris = loft(rings, centre)
    return co, tris, wts


def band(surface_co, centre, z0, z1, gap, thick, bins=96):
    """a band round a surface between two heights (the belt): inner face gap off it, thick deep, closed at the edges"""
    pts = surface_co[(surface_co[:, 2] > z0 - 0.012) & (surface_co[:, 2] < z1 + 0.012)]
    r = polar_radius(pts, centre, bins) + gap
    rings = [ring_at(centre, r, z1, bins), ring_at(centre, r + thick, z1, bins), ring_at(centre, r + thick, z0, bins),
             ring_at(centre, r, z0, bins), ring_at(centre, r, z1, bins)]
    co, tris = loft(rings[:3], centre)
    co2, tris2 = loft(rings[2:], centre)
    return np.concatenate([co, co2]), tris + [tuple(i + len(co) for i in t) for t in tris2], r


def box_faces(base):
    q = lambda a, b, c: base + 4 * a + 2 * b + c
    return [(q(0, 0, 1), q(1, 0, 1), q(1, 1, 1), q(0, 1, 1)), (q(0, 0, 0), q(0, 1, 0), q(1, 1, 0), q(1, 0, 0)),
            (q(0, 0, 0), q(0, 0, 1), q(0, 1, 1), q(0, 1, 0)), (q(1, 0, 0), q(1, 1, 0), q(1, 1, 1), q(1, 0, 1)),
            (q(0, 0, 0), q(1, 0, 0), q(1, 0, 1), q(0, 0, 1)), (q(0, 1, 0), q(0, 1, 1), q(1, 1, 1), q(1, 1, 0))]


def belt_plates(r, centre, z0, z1, bins=96, step=4):
    """the belt's bronze plates, standing 3 mm proud, and a buckle plate in front"""
    verts, faces = [], []
    for j in list(range(step, bins - step + 1, step)) + [None]:
        if j is None:
            a0, a1, lo, hi, rr, d = -0.10, 0.10, z0 - 0.004, z1 + 0.004, r[0] + 0.0055, 0.005
        else:
            a0, a1 = 2 * math.pi * (j + 0.5) / bins, 2 * math.pi * (j + step - 0.5) / bins
            lo, hi, rr, d = z0 + 0.005, z1 - 0.005, r[j] + 0.0055, 0.003
        base = len(verts)
        for a in (a0, a1):
            for z in (lo, hi):
                for dd in (0.0, d):
                    verts.append((centre[0] + (rr + dd) * math.sin(a), centre[1] - (rr + dd) * math.cos(a), z))
        faces += box_faces(base)
    return np.array(verts), faces


def smoothstep(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def cloak(body, centre, surfaces, top_z, hem_z, half=1.55, cols=44, rows=46, frames=90):
    """The sagum: a rectangle of wool pinned along the tops of the shoulders and round the back of the neck, left to
    fall by Blender's cloth simulation onto everything it covers (surfaces: (co, tris) of the mail, belt and skirt, and
    the body) and kept as it settles. Weights from the trunk under it, never from the arms."""
    pts = np.concatenate([non_arm_points(body)] + [s[0] for s in surfaces])
    bins = 180
    top = polar_radius(pts[np.abs(pts[:, 2] - top_z) < 0.015], centre, bins)
    back = polar_radius(pts[(pts[:, 2] < top_z - 0.05) & (pts[:, 2] > hem_z)], centre, bins)
    grid = []
    for k in range(rows):
        v = k / (rows - 1)
        z = top_z - v * (top_z - hem_z) * 1.05
        for j in range(cols):
            s = j / (cols - 1) * 2 - 1
            a = math.pi + s * half * (1 - 0.25 * smoothstep(0, 0.3, v))
            ji = int(round(a / (2 * math.pi) * bins)) % bins
            r = (top[ji] + 0.01) if k == 0 else max(top[ji], back[ji]) + 0.03 + 0.02 * v
            grid.append((centre[0] + r * math.sin(a), centre[1] - r * math.cos(a), z))
    faces = []
    for k in range(rows - 1):
        for j in range(cols - 1):
            a, b, c, d = k * cols + j, k * cols + j + 1, (k + 1) * cols + j, (k + 1) * cols + j + 1
            faces.append((a, c, d, b))
    cl = mesh_object("CloakSim", grid, faces, "Cloak")
    pin = cl.vertex_groups.new(name="pin")
    pin.add(list(range(cols)), 1.0, "REPLACE")
    # the collider: the trunk and what it wears, as one mesh
    allc, allt = [body.co], [np.array(triangles(body.faces))]
    off = len(body.co)
    for co, tris in surfaces:
        allc.append(co)
        allt.append(np.array(tris) + off)
        off += len(co)
    col = mesh_object("Collider", np.concatenate(allc), np.concatenate(allt), "Collider")
    cm = col.modifiers.new("Collision", "COLLISION")
    col.collision.thickness_outer, col.collision.cloth_friction = 0.006, 5.0
    m = cl.modifiers.new("Cloth", "CLOTH")
    st = m.settings
    st.quality, st.mass, st.tension_stiffness, st.compression_stiffness, st.shear_stiffness = 8, 0.35, 20, 20, 8
    st.bending_stiffness, st.air_damping, st.vertex_group_mass = 0.6, 2.0, "pin"
    m.collision_settings.distance_min, m.collision_settings.collision_quality = 0.006, 4
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames
    m.point_cache.frame_start, m.point_cache.frame_end = 1, frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
    co = evaluated_co(cl)
    remove([cl, col])
    sc.frame_set(1)
    tris = triangles(faces)
    keep_arm = lambda w: {g: x for g, x in w.items() if not g.startswith(ARM_BONES)}
    wts = []
    for p in co:
        w = keep_arm(body.nearest_weights(p, k=8))
        wts.append(normalise(w if w else {"spine_05": 1.0}))
    return co, tris, wts


# ---------------------------------------------------------------- the helmet (Imperial Gallic, Robinson's type)

class Head:
    """the face mesh's skin, for fitting the helmet: rays cast at it from outside"""

    def __init__(self, face, head_bone):
        me = face.data
        skin = [i for i, s in enumerate(face.material_slots) if s.material and s.material.name.startswith(("Skin_Head", "head_shader"))]
        m = face.matrix_world
        co = [m @ v.co for v in me.vertices]
        polys = [tuple(p.vertices) for p in me.polygons if p.material_index in skin]
        self.tree = BVHTree.FromPolygons(co, polys)
        used = sorted({i for p in polys for i in p})
        self.co = np.array([co[i] for i in used])
        self.bone = head_bone
        eyes = np.array([co[i] for p in me.polygons if face.material_slots[p.material_index].material.name.startswith(("EyeLeft", "eyeLeft")) for i in p.vertices])
        self.eye_top, self.eye_y = float(eyes[:, 2].max()), float(eyes[:, 1].min())
        self.top = float(self.co[:, 2].max())
        band = self.co[(self.co[:, 2] > self.eye_top - 0.09) & (self.co[:, 2] < self.eye_top + 0.03)]
        ears = band[np.abs(band[:, 0]) > np.abs(band[:, 0]).max() - 0.010]
        self.ear_top, self.ear_bottom = float(ears[:, 2].max()), float(ears[:, 2].min())
        self.ear_y = float(ears[:, 1].mean())
        self.centre = Vector((0.0, (self.eye_y + self.co[:, 1].max()) / 2 + 0.01, (self.eye_top + self.top) / 2 - 0.02))
        log("head: top %.3f, eyes %.3f, ears %.3f..%.3f at y %.3f, centre %s" % (self.top, self.eye_top, self.ear_bottom, self.ear_top, self.ear_y, tuple(round(x, 3) for x in self.centre)))

    def cast(self, origin, direction):
        loc, nrm, i, d = self.tree.ray_cast(Vector(origin), Vector(direction).normalized(), 1.0)
        return loc, nrm


def sph(phi, alpha):
    """phi round from the front (-Y) towards the figure's left (+X), alpha up from the horizontal (radians)"""
    return Vector((math.sin(phi) * math.cos(alpha), -math.cos(phi) * math.cos(alpha), math.sin(alpha)))


def lerp_table(x, table):
    xs, ys = zip(*table)
    return float(np.interp(x, xs, ys))


class Helmet:
    GAP = 0.013          # bowl off the scalp: short hair and the felt lining
    CHEEK_GAP = 0.014    # cheek pieces off the cheeks (a short beard)
    EAR_CLEAR = 11.0     # degrees between the cheek piece's back edge and the ear

    def __init__(self, head):
        self.h = head
        c = head.centre
        brow = head.eye_top + 0.030
        nape = head.bone.z + 0.012
        # the rim's height round the head (degrees from the front): over the brow, cut out over the ears, down to the nape
        self.rim = [(0, brow), (55, brow - 0.004), (72, head.ear_top + 0.004), (106, head.ear_top + 0.006),
                    (128, nape + 0.035), (150, nape + 0.008), (180, nape)]
        self.c = c

    def rim_z(self, phi):
        return lerp_table(abs(math.degrees((phi + math.pi) % (2 * math.pi) - math.pi)), self.rim)

    def bowl(self, nphi=128, nalpha=48):
        c, rows = self.c, []
        alphas = np.linspace(math.radians(-55), math.radians(86), nalpha)
        for a in alphas:
            ring = []
            for j in range(nphi):
                phi = 2 * math.pi * j / nphi
                d = sph(phi, a)
                loc, nrm = self.h.cast(c + d * 0.5, -d)
                if loc is None:
                    loc = c + d * 0.09
                    nrm = d
                n = (nrm + d).normalized()
                ring.append(tuple(loc + n * self.GAP))
            rows.append(ring)
        top = c + Vector((0, 0, 0))
        loc, nrm = self.h.cast(c + Vector((0, 0, 0.5)), Vector((0, 0, -1)))
        apex = loc + Vector((0, 0, self.GAP))
        co = [p for r in rows for p in r] + [tuple(apex)]
        tris = []
        for k in range(nalpha - 1):
            for j in range(nphi):
                a, b = k * nphi + j, k * nphi + (j + 1) % nphi
                tris += [(a, b, b + nphi), (a, b + nphi, a + nphi)]
        ap = len(co) - 1
        for j in range(nphi):
            a, b = (nalpha - 1) * nphi + j, (nalpha - 1) * nphi + (j + 1) % nphi
            tris.append((a, b, ap))
        co = np.array(co)
        co = smooth(co, tris, 3)
        phis = [2 * math.pi * (i % nphi) / nphi for i in range(len(co) - 1)] + [0.0]
        f = np.array([co[i][2] - self.rim_z(phis[i]) for i in range(len(co))])
        co, tris, _, hem = level_cut(co, tris, [{}] * len(co), f)
        return co, tris, hem

    def cheek(self, side, nphi=26, nz=30):
        """a cheek piece hinged at the rim in front of the ear, down over the cheek to the jaw, its front edge cut
        back round the eye and the corner of the mouth"""
        h, c = self.h, self.c
        sgn = 1 if side == "l" else -1
        top = self.rim_z(math.radians(70)) + 0.012
        bottom = h.eye_top - 0.105
        ear = math.degrees(math.atan2(0.07, -(h.ear_y - c.y))) - self.EAR_CLEAR     # clear of the tragus when the head turns
        co, f = [], []
        for k in range(nz):
            z = top - (top - bottom) * k / (nz - 1)
            for j in range(nphi):
                phi_deg = 26 + (ear + 4 - 26) * j / (nphi - 1)
                phi = math.radians(phi_deg) * sgn
                d = Vector((math.sin(phi), -math.cos(phi), 0))
                o = Vector((c.x, c.y, z)) + d * 0.4
                loc, nrm = h.cast(o, -d)
                if loc is None:
                    loc, nrm = Vector((c.x, c.y, z)) + d * 0.08, d
                n = (Vector((nrm.x, nrm.y, 0)).normalized() + d).normalized()
                co.append(tuple(loc + n * self.CHEEK_GAP))
                # the outline: the front edge by height (eye notch high up, the cheekbone, the mouth corner), the back
                # edge in front of the ear, a rounded foot
                u = k / (nz - 1)
                front = lerp_table(u, [(0, 50), (0.15, 56), (0.35, 40), (0.6, 36), (0.8, 42), (1.0, 58)])
                back = ear - lerp_table(u, [(0, 0), (0.7, 2), (1.0, 9)])
                f.append(min(phi_deg - front, back - phi_deg, (1.0 - u) * 30))
        tris = []
        for k in range(nz - 1):
            for j in range(nphi - 1):
                a, b, cc, d = k * nphi + j, k * nphi + j + 1, (k + 1) * nphi + j, (k + 1) * nphi + j + 1
                tris += [(a, cc, d), (a, d, b)] if sgn > 0 else [(a, d, cc), (a, b, d)]
        co, tris, _, hem = level_cut(np.array(co), tris, [{}] * len(co), np.array(f))
        return co, tris, hem


def boundary_loops(tris, co):
    """ordered vertex loops along the open edges of a triangle mesh"""
    count = {}
    for t in tris:
        for i in range(3):
            e = (t[i], t[(i + 1) % 3])
            k = (min(e), max(e))
            count[k] = count.get(k, 0) + 1
    nxt = {}
    for t in tris:
        for i in range(3):
            a, b = t[i], t[(i + 1) % 3]
            if count[(min(a, b), max(a, b))] == 1:
                nxt[a] = b
    loops, seen = [], set()
    for s in nxt:
        if s in seen:
            continue
        loop, v = [], s
        while v not in seen and v in nxt:
            seen.add(v)
            loop.append(v)
            v = nxt[v]
        if len(loop) > 2:
            loops.append([tuple(co[i]) for i in loop])
    return loops


def tube(points, radius, closed=True, sides=8, name="tube"):
    """a round bead along a polyline, as mesh data (co, faces)"""
    pts = [Vector(p) for p in points]
    n = len(pts)
    co, faces = [], []
    for i in range(n):
        a = pts[(i - 1) % n] if closed or i > 0 else pts[i]
        b = pts[(i + 1) % n] if closed or i < n - 1 else pts[i]
        t = (b - a).normalized()
        u = t.orthogonal().normalized()
        v = t.cross(u)
        for k in range(sides):
            ang = 2 * math.pi * k / sides
            co.append(tuple(pts[i] + (u * math.cos(ang) + v * math.sin(ang)) * radius))
    for i in range(n if closed else n - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            c, d = ((i + 1) % n) * sides + k, ((i + 1) % n) * sides + (k + 1) % sides
            faces.append((a, b, d, c))
    return np.array(co), faces


def resample(points, step):
    pts = [Vector(p) for p in points]
    out = [pts[0]]
    acc = 0.0
    for a, b in zip(pts, pts[1:] + pts[:1]):
        L = (b - a).length
        while acc + L >= step:
            t = (step - acc) / L if L else 0
            a = a.lerp(b, t)
            out.append(a)
            L = (b - a).length
            acc = 0.0
        acc += L
    return [tuple(p) for p in out]


def phi_of(c, p):
    return math.atan2(p[0] - c.x, -(p[1] - c.y))


def helmet_parts(helm):
    """all the helmet's pieces as (name, material, co, faces, solidify thickness or 0)"""
    h, c = helm.h, helm.c
    parts = []
    co, tris, hem = helm.bowl()
    parts.append(("Helmet", "Iron", co, tris, 0.0022))
    rim = max(boundary_loops(tris, co), key=len)
    # start the loop at the back, so the front and the nape are each one run
    k0 = max(range(len(rim)), key=lambda i: abs(phi_of(c, rim[i])))
    rim = rim[k0:] + rim[:k0]
    if phi_of(c, rim[len(rim) // 4]) < 0:
        rim = rim[::-1]
    rim = resample(rim, 0.004)
    bc, bf = tube(rim, 0.0028, closed=True, name="rim")
    parts.append(("HelmetRim", "Bronze", bc, bf, 0.0))

    def strip(sel, widths, name, mat, thick, taper=None):
        flags = [sel(math.degrees(phi_of(c, p))) for p in rim]
        start = flags.index(False)
        loop = rim[start:] + rim[:start]
        idx = [i for i, p in enumerate(loop) if sel(math.degrees(phi_of(c, p)))]
        run = loop[idx[0]:idx[-1] + 1]
        cols = []
        for p in run:
            p = Vector(p)
            hz = Vector((p.x - c.x, p.y - c.y, 0)).normalized()
            k = taper(math.degrees(phi_of(c, p))) if taper else 1.0
            cols.append([tuple(p + hz * a * k + Vector((0, 0, b * k))) for a, b in widths])
        n = len(widths)
        pco = [q for col in cols for q in col]
        faces = []
        for i in range(len(cols) - 1):
            for j in range(n - 1):
                a, b = i * n + j, i * n + j + 1
                faces.append((a, b, b + n, a + n))
        parts.append((name, mat, np.array(pco), faces, thick))
        return cols

    # the brow reinforcement: a peak standing out over the face, turned up a little
    peak = strip(lambda d: abs(d) < 62, [(-0.002, -0.004), (0.010, 0.001), (0.022, 0.006)], "HelmetPeak", "Bronze", 0.002)
    parts.append(("HelmetPeakEdge", "Bronze") + tube([col[-1] for col in peak], 0.0022, closed=False) + (0.0,))
    # the neck guard: wide, sloping down and out behind, with two ridges across it
    neck = strip(lambda d: abs(d) > 112, [(-0.004, 0.004), (0.018, -0.010), (0.038, -0.021), (0.058, -0.030)], "HelmetNeck", "Iron", 0.0025,
                 taper=lambda d: smoothstep(112, 140, abs(d)))
    for j, r in ((1, 0.0022), (3, 0.0026)):
        parts.append(("HelmetNeckRidge%d" % j, "Bronze") + tube([col[j] for col in neck], r, closed=False) + (0.0,))
    # the embossed brows over the forehead, a Gallic ornament of the type
    for sgn in (1, -1):
        pts = []
        for k in range(18):
            d = 5 + 50 * k / 17
            phi = math.radians(d) * sgn
            z = helm.rim_z(0) + 0.016 + 0.014 * math.sin(math.pi * (d - 5) / 50) ** 0.7
            dirn = Vector((math.sin(phi), -math.cos(phi), 0))
            loc, nrm = h.cast(Vector((c.x, c.y, z)) + dirn * 0.4, -dirn)
            if loc:
                pts.append(tuple(loc + (nrm + dirn).normalized() * (helm.GAP + 0.0025)))
        if len(pts) > 2:
            parts.append(("HelmetBrow", "Bronze") + tube(pts, 0.0024, closed=False) + (0.0,))
    # the crest holder: a beam over the crown from front to back on two posts
    beam = []
    for d in list(range(42, 91, 4)) + list(range(90, 39, -4)):
        phi = 0.0 if len(beam) < 13 else math.pi
        dirn = sph(phi, math.radians(d))
        loc, nrm = h.cast(c + dirn * 0.5, -dirn)
        if loc:
            beam.append(tuple(loc + (nrm + dirn).normalized() * (helm.GAP + 0.016)))
    parts.append(("HelmetCrestBeam", "Bronze") + tube(beam, 0.0055, closed=False) + (0.0,))
    for p in (beam[1], beam[-2]):
        p = Vector(p)
        parts.append(("HelmetCrestPost", "Bronze") + tube([tuple(p), tuple(p - (p - c).normalized() * 0.018)], 0.0035, closed=False) + (0.0,))
    # the cheek pieces, each with a rolled edge and a hinge at the rim
    for side in ("l", "r"):
        cco, ctris, chem = helm.cheek(side)
        parts.append(("HelmetCheek_" + side, "Iron", cco, ctris, 0.002))
        edge = max(boundary_loops(ctris, cco), key=len)
        parts.append(("HelmetCheekEdge_" + side, "Bronze") + tube(resample(edge, 0.004), 0.0022) + (0.0,))
        top = max(range(len(cco)), key=lambda i: cco[i][2])
        p = Vector(cco[top])
        t = Vector((0, 1, 0))
        parts.append(("HelmetHinge_" + side, "Bronze") + tube([tuple(p - t * 0.012), tuple(p + t * 0.012)], 0.0035, closed=False) + (0.0,))
    return parts, beam


def crest_strands(beam, c, count=26000, seed=7):
    """the horsehair crest on its holder: strands from the beam, standing up and sweeping back, the hindmost falling
    over the back of the helmet (one strand: 10 points)"""
    rng = np.random.default_rng(seed)
    pts = [Vector(p) for p in beam]
    seg = np.cumsum([0] + [(b - a).length for a, b in zip(pts, pts[1:])])
    out = []
    for _ in range(count):
        s = rng.uniform(0, 1)
        x = s * seg[-1]
        i = min(len(pts) - 2, int(np.searchsorted(seg, x) - 1))
        t = (x - seg[i]) / max(1e-6, seg[i + 1] - seg[i])
        root = pts[i].lerp(pts[i + 1], t) + Vector((rng.normal(0, 0.0025), 0, 0.004))
        up = (root - c).normalized()
        back = Vector((0, 1, 0))
        length = 0.075 + 0.05 * s + rng.normal(0, 0.006)
        lean = -0.25 + 1.15 * s ** 1.4 + rng.normal(0, 0.06)
        side = rng.normal(0, 0.18)
        p, strand = root.copy(), [tuple(root)]
        d = (up * math.cos(lean) + back * math.sin(lean)).normalized()
        for k in range(9):
            droop = 0.010 * (k / 8) ** 2 * (0.5 + s)
            step = d * (length / 9) + Vector((side * 0.002, 0, -droop))
            p = p + step
            strand.append(tuple(p))
        out.append(strand)
    return out


def write_curves(name, strands, radius, curve_attrs=None):
    """radius: a number, or (root, tip) to taper each strand; curve_attrs: {name: one float per strand}"""
    if not strands:
        raise RuntimeError("no strands for " + name)
    hc = bpy.data.hair_curves.new(name)
    hc.add_curves([len(s) for s in strands])
    flat = [tuple(x * GROOM_SCALE for x in q) for s in strands for q in s]
    hc.position_data.foreach_set("vector", [x for q in flat for x in q])
    if "radius" not in hc.attributes:
        hc.attributes.new("radius", "FLOAT", "POINT")
    if isinstance(radius, tuple):
        r0, r1 = radius
        rads = [r0 + (r1 - r0) * (j / max(1, len(s) - 1)) for s in strands for j in range(len(s))]
    else:
        rads = [radius] * len(flat)
    hc.attributes["radius"].data.foreach_set("value", [r * GROOM_SCALE for r in rads])
    for k, vals in (curve_attrs or {}).items():
        hc.attributes.new(k, "FLOAT", "CURVE").data.foreach_set("value", [float(v) for v in vals])
    o = bpy.data.objects.new(name, hc)
    bpy.context.scene.collection.objects.link(o)
    return o


def read_curves(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.alembic_import(filepath=path)
    o = next(x for x in bpy.data.objects if x not in before)
    d = o.data
    pos = np.array([p.position for p in d.points]) if hasattr(d, "points") else None
    m = o.matrix_world
    pos = np.array([tuple(m @ Vector(p)) for p in pos]) / GROOM_SCALE
    sizes = [c.points_length for c in d.curves]
    strands, k = [], 0
    for n in sizes:
        strands.append(pos[k:k + n])
        k += n
    bpy.data.objects.remove(o, do_unlink=True)
    return strands


def export_curves(o, path):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.wm.alembic_export(filepath=path, selected=True, start=1, end=1)
    log("wrote %s" % path)


def hair_under_helmet(strands, helm, bowl_tree):
    """the guard's own hair where the helmet leaves it showing: strands rooted under the bowl go, and the others are
    cut where they would reach into it"""
    c, out = helm.c, []
    for s in strands:
        root = s[0]
        if root[2] > helm.rim_z(phi_of(c, root)) - 0.006:
            continue
        keep = [s[0]]
        for p in s[1:]:
            loc, nrm, _, d = bowl_tree.find_nearest(Vector(p))
            if loc is not None and (Vector(p) - loc).dot(nrm) < 0.004 and p[2] > helm.rim_z(phi_of(c, p)) - 0.02:
                break
            keep.append(p)
        if len(keep) >= 3:
            out.append([tuple(q) for q in keep])
    return out


# ---------------------------------------------------------------- putting a figure together

WRAPPED = ("Tunic", "Mail", "Cloak", "Skirt", "Belt")


def metric_uvs(o):
    """UVs in metres for the tiling materials (emperor.cloth): garments round the body unrolled about the vertical
    axis through their centre (u = arc length at 15 cm, v = height), everything else projected along the axis its
    face looks down"""
    me = o.data
    uv = me.uv_layers.new(name="UVMap").data
    co = np.array([tuple(v.co) for v in me.vertices])
    cx, cy = co[:, 0].mean(), co[:, 1].mean()
    wrapped = any(k in o.name for k in WRAPPED)
    for p in me.polygons:
        n = p.normal
        angs = [math.atan2(co[i, 0] - cx, -(co[i, 1] - cy)) for i in p.vertices]
        if wrapped and max(angs) - min(angs) > math.pi:          # a face across the seam at the back
            angs = [a + 2 * math.pi if a < 0 else a for a in angs]
        for k, li in enumerate(p.loop_indices):
            x, y, z = co[me.loops[li].vertex_index]
            if wrapped:
                uv[li].uv = (angs[k] * 0.15, z)
            elif abs(n.z) >= max(abs(n.x), abs(n.y)):
                uv[li].uv = (x, y)
            elif abs(n.x) >= abs(n.y):
                uv[li].uv = (y, z)
            else:
                uv[li].uv = (x, z)


def piece(name, mat, co, faces, arm, weights, thick=0.0, recalc=False):
    o = mesh_object(name, co, faces, mat, weights=weights)
    metric_uvs(o)
    if recalc:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
    if thick:
        bpy.context.view_layer.objects.active = o
        m = o.modifiers.new("Solidify", "SOLIDIFY")
        m.thickness, m.offset, m.use_rim = thick, 1.0, True
        with bpy.context.temp_override(object=o, active_object=o):
            bpy.ops.object.modifier_apply(modifier=m.name)
    bind_to(o, arm)
    return o


def export_fbx(arm, path):
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    for o in arm.children:
        if o.type == "MESH":
            o.select_set(True)
    bpy.context.view_layer.objects.active = arm
    os.makedirs(os.path.dirname(path), exist_ok=True)
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False,
                             bake_anim=False, mesh_smooth_type="FACE", use_armature_deform_only=False)
    log("wrote %s" % path)


def praetorian_kit(name, arm, body_obj, face):
    """build the kit on a whole body at rest; returns the helmet (for the hair) and the crest strands"""
    B = Body(body_obj, arm)
    pelvis, knee = B.head("pelvis"), B.head("calf_l")
    centre = np.array([pelvis.x, pelvis.y + 0.01, 0.0])
    # the tunic: red wool, short sleeves to the middle of the upper arm, a round neck; the skirt to above the knee
    tco, ttris, tw, _ = shell(B, garment_field(B, 0.46, 0.075, 0.020, pelvis.z - 0.035, 0.080), 0.004, smooth_iters=4, min_gap=0.003)
    sco, stris, sw = skirt(B, centre, pelvis.z + 0.09, knee.z + 0.075, 0.011)
    # the mail shirt (lorica hamata) over it: shorter sleeves, down over the hips, off the tunic and the skirt
    mco, mtris, mw, _ = shell(B, garment_field(B, 0.30, 0.090, 0.030, pelvis.z - 0.005, 0.090), 0.016, smooth_iters=12, min_gap=0.012)
    mco = push_out(mco, (tree_of(tco, ttris), tree_of(sco, stris)), 0.006)
    # the belt and its plates
    z0, z1 = pelvis.z + 0.040, pelvis.z + 0.085
    bco, btris, br = band(mco, centre, z0, z1, 0.003, 0.005)
    bw = [normalise(B.nearest_weights(p)) for p in bco]
    pco, pf = belt_plates(br, centre, z0, z1)
    pw = [normalise(B.nearest_weights(p)) for p in pco]
    # the cloak, pinned at the shoulders
    top = B.head("clavicle_l").z + 0.035
    cco, ctris, cw = cloak(B, centre, [(mco, mtris), (bco, btris), (sco, stris)], top, knee.z + 0.10)
    objs = [piece(name + "_Tunic", "Tunic", tco, ttris, arm, dict(enumerate(tw)), thick=0.0015),
            piece(name + "_Skirt", "Tunic", sco, stris, arm, dict(enumerate(sw)), thick=0.002),
            piece(name + "_Mail", "Mail", mco, mtris, arm, dict(enumerate(mw)), thick=0.003),
            piece(name + "_Belt", "Leather", bco, btris, arm, dict(enumerate(bw))),
            piece(name + "_BeltPlates", "Bronze", pco, pf, arm, dict(enumerate(pw)), recalc=True),
            piece(name + "_Cloak", "Cloak", cco, ctris, arm, dict(enumerate(cw)), thick=0.003)]
    # the brooches at the shoulders
    for side, j in (("l", 0), ("r", 43)):
        p = Vector(cco[j])
        disc, df = tube([tuple(p + Vector((0, -0.004, 0))), tuple(p + Vector((0, -0.012, 0)))], 0.014, closed=False, sides=16)
        objs.append(piece(name + "_Brooch_" + side, "Bronze", disc, df, arm, {i: normalise(B.nearest_weights(p)) for i in range(len(disc))}))
    # the helmet, on the head bone alone
    hd = Head(face, B.head("head"))
    helm = Helmet(hd)
    helm.CHEEK_GAP, helm.EAR_CLEAR = CHEEK_GAPS.get(name, (Helmet.CHEEK_GAP, Helmet.EAR_CLEAR))
    parts, beam = helmet_parts(helm)
    head_w = lambda n: {i: {"head": 1.0} for i in range(n)}
    # the cheek pieces hang on hinges: their lower part follows the jaw and the neck under it as the head turns
    # (the face's own weights there), so the plates never cut into the face
    from mathutils.kdtree import KDTree
    fm, fw = face.matrix_world, weights_of(face)
    kd = KDTree(len(face.data.vertices))
    for v in face.data.vertices:
        kd.insert(fm @ v.co, v.index)
    kd.balance()
    top_z, foot_z = helm.rim_z(math.radians(70)), hd.eye_top - 0.105

    def cheek_w(co):
        out = {}
        for i, p in enumerate(co):
            t = smoothstep(top_z - 0.03, foot_z + 0.01, p[2])
            w = {}
            for _, vi, d in kd.find_n(Vector(p), 8):
                for g, x in fw[vi].items():
                    w[g] = w.get(g, 0.0) + x / 8
            w = {g: x * t for g, x in normalise(w).items()}
            w["head"] = w.get("head", 0.0) + (1 - t)
            out[i] = normalise(w)
        return out
    bowl = None
    for pn, mat, co, faces, thick in parts:
        wts = cheek_w(co) if "Cheek" in pn and "Hinge" not in pn else head_w(len(co))
        o = piece("%s_%s" % (name, pn), mat, co, faces, arm, wts, thick=thick)
        if pn == "Helmet":
            bowl = o
    crest = crest_strands(beam, helm.c)
    bm = bmesh.new()
    bm.from_mesh(bowl.data)
    bm.transform(bowl.matrix_world)
    tree = BVHTree.FromBMesh(bm)
    log("%s: kit built (%d pieces)" % (name, len(objs) + len(parts)))
    return helm, crest, tree


# cheek pieces closer on a guard with a library beard (short, lying flat under the plate) than on a grown one
# and their back edge further from the ear where the ears stand out (Victor's): (gap, degrees)
CHEEK_GAPS = {"GuardC": (0.008, 15.0)}
# the guards: their base export in guards/src, a MetaHuman face in place of its own (None: its own), where they go
GUARDS = {"GuardA": ("GuardA", None, "guards"), "GuardB": ("GuardB", None, "guards"), "GuardC": ("GuardA", "Victor", "box20")}


def guard(name, template="Victor"):
    base, mh, folder = GUARDS[name]
    reset()
    if mh:
        figure_textures(name, mh)
    src = os.path.join(SRC, "guards", "src")
    objs = import_fbx(os.path.join(src, "SK_%s.fbx" % base))
    arm = armature_of(objs)
    rest_pelvis = (arm.matrix_world @ arm.data.bones["pelvis"].head_local).copy()
    for o in objs:
        if o.type == "MESH":            # GuardA's stray "Sphere" too: named after the guard, it would sort before the face
            o.name = name + (o.name[len(base):] if o.name.startswith(base) else "_" + o.name)
    body = next(o for o in objs if o.name.endswith("_Body"))
    face = next(o for o in objs if o.name.endswith("_Face"))
    face.name = name + "_AFace"          # the face first, so its skin is material 0 (the library grooms' binding)
    remove([o for o in objs if o.type == "MESH" and any(o.name.endswith("_" + k) for k in OLD_KIT)])
    restore_body(body, arm, os.path.join(SRC, "mh", template, "Body.fbx"))
    if mh:
        swap_face(face, arm, os.path.join(SRC, "mh", mh, "Face.fbx"))
    helm, crest, bowl_tree = praetorian_kit(name, arm, body, face)
    out = os.path.join(SRC, folder)
    export_fbx(arm, os.path.join(out, "SK_%s.fbx" % name))
    export_curves(write_curves(name + "_Crest", crest, 0.0004), os.path.join(out, "%s_Crest.abc" % name))
    if mh:
        # a new head: the library's hair, brows and beard go on it in the engine (bound through the UVs), its idle
        # is the base guard's turned onto its skeleton
        if "--beard" in sys.argv:
            beard(name, face, arm, GUARD_BEARDS[name], out)
        bake_idle(arm, os.path.join(src, "A_%s_Idle.fbx" % base), os.path.join(out, "A_%s_Idle.fbx" % name), rest_pelvis)
        if "--save" in sys.argv:
            bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--save") + 1])
        return
    old = read_curves(os.path.join(src, "%s_Hair.abc" % name))
    roots = np.array([s[0] for s in old])
    log("%s: %d hair strands, roots z %.3f..%.3f, y %.3f..%.3f" % (name, len(old), roots[:, 2].min(), roots[:, 2].max(), roots[:, 1].min(), roots[:, 1].max()))
    hair = hair_under_helmet(read_curves(os.path.join(src, "%s_Hair.abc" % name)), helm, bowl_tree)
    export_curves(write_curves(name + "_Hair", hair, 0.0002), os.path.join(out, "%s_Hair.abc" % name))
    log("%s: %d crest strands, %d hair strands left under the helmet" % (name, len(crest), len(hair)))
    if "--beard" in sys.argv:           # a grown beard: not chosen (the MetaHuman library's are being compared)
        beard(name, face, arm, GUARD_BEARDS[name], out)
    if "--save" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--save") + 1])



# ---------------------------------------------------------------- beards: strand grooms grown on the face

# kinds of beard (lengths in metres). Hadrian's portraits (British Museum 1805,0703.95; Capitoline, Palazzo dei
# Conservatori; reference/sources.md) show a short full beard of small tight curls in locks over the jaw, chin and the
# lower cheeks, thinning up the cheeks, and a moustache drooping to the mouth corners where it joins the beard; the
# lips stay clear (Historia Augusta, Hadrian 26.1: "promissa barba"). The guards wear the fashion he set, shorter.
#   length: strand length at the chin (the cheeks get about half); curl: radius and pitch of the curls;
#   density: roots per square metre where the beard is full; clumps: locks per square metre; tight: how far a strand
#   is drawn into its lock towards the tip
BEARDS = {
    "hadrian": dict(length=0.020, curl=(0.0024, 0.0042), density=200e4, clumps=3.5e4, tight=0.62, neck=0.030, grey=0.22),
    "curly": dict(length=0.018, curl=(0.0014, 0.0045), density=130e4, clumps=5.5e4, tight=0.7, neck=0.026, grey=0.0),
    "short_full": dict(length=0.009, curl=(0.0008, 0.0040), density=160e4, clumps=8e4, tight=0.5, neck=0.020, grey=0.0),
}


UPRIGHT_HEAD = Matrix(((0.0, 0.0, -1.0), (0.0, 1.0, 0.0), (1.0, 0.0, 0.0)))


def upright(arm):
    """(Q, centre): Q turns the figure's head into the upright frame about the head bone (Hadrian's is bowed 6 deg)"""
    m = arm.matrix_world @ arm.data.bones["head"].matrix_local
    r = m.to_3x3().normalized()
    return UPRIGHT_HEAD @ r.inverted(), m.translation.copy()


class FaceLandmarks:
    def __init__(self, face, Q=None, h=None):
        me = face.data
        m = face.matrix_world
        if Q is not None:
            m = Matrix.Translation(h) @ Q.to_4x4() @ Matrix.Translation(-h) @ m
        mats = [s.material.name if s.material else "" for s in face.material_slots]
        def pts(prefixes):
            return np.array([tuple(m @ me.vertices[i].co) for p in me.polygons if mats[p.material_index].startswith(prefixes) for i in p.vertices])
        teeth = pts(("Teeth", "teeth"))
        eyes = pts(("EyeLeft", "eyeLeft", "EyeRight", "eyeRight"))
        self.mouth = Vector((0.0, float(teeth[:, 1].min()) - 0.012, float(teeth[:, 2].mean()) + 0.004))
        self.eye_z = float(eyes[:, 2].mean())
        self.eye_y = float(eyes[:, 1].min())
        skin = [i for i, n in enumerate(mats) if n.startswith(("Skin_Head", "head_shader"))]
        self.skin_polys = [p for p in me.polygons if p.material_index in skin]
        co = np.array([tuple(m @ v.co) for v in me.vertices])
        self.co = co
        sk = co[sorted({i for p in self.skin_polys for i in p.vertices})]
        mid = sk[(np.abs(sk[:, 0]) < 0.006) & (sk[:, 2] < self.mouth.z - 0.015) & (sk[:, 2] > self.mouth.z - 0.07)]
        self.chin_z = float(mid[np.argmin(mid[:, 1])][2]) - 0.016          # below the chin's most forward point
        self.nose_z = self.eye_z - 0.045
        band = sk[(sk[:, 2] > self.eye_z - 0.07) & (sk[:, 2] < self.eye_z + 0.01)]
        self.ear_y = float(band[np.abs(band[:, 0]) > np.abs(band[:, 0]).max() - 0.01][:, 1].mean())
        log("face: mouth %s, chin %.3f, eyes %.3f, ear y %.3f" % (tuple(round(x, 3) for x in self.mouth), self.chin_z, self.eye_z, self.ear_y))


def beard_zone(L, p, neck):
    """(density 0..1, fullness 0..1) of the beard at skin point p (in the upright head frame). Density falls off over
    1-2 cm at the cheek line, the sideburns and the neck line, and over 3 mm round the lips; fullness (length and lift)
    is greatest at the chin and along the jaw, least high on the cheeks"""
    x, y, z = p
    ax = abs(x)
    # the cheek line: low in front by the nose, rising to the sideburn
    top = L.nose_z - 0.010 + 0.020 * smoothstep(0.022, 0.065, ax)
    d_top = smoothstep(0.0, 0.016, top - z)
    # the sideburn: in front of the ear, fading backwards
    d_side = smoothstep(0.0, 0.014, (L.ear_y - 0.004) - y)
    # the neck line: from under the ear lobe down and forward to the throat
    under = float(np.interp(y, [L.mouth.y + 0.04, L.ear_y], [L.chin_z - neck, L.mouth.z - 0.020]))
    d_neck = smoothstep(0.0, 0.018, z - under)
    # the lips (an ellipse round the mouth, a little above its centre line), clear with a soft rim
    e = math.sqrt((x / 0.027) ** 2 + ((z - L.mouth.z) / (0.0068 if z > L.mouth.z else 0.0095)) ** 2)
    d_lips = 1.0 if y > L.mouth.y + 0.025 else smoothstep(1.0, 1.25, e)
    # the nose and nostrils
    d_nose = 1.0 if ax > 0.020 else smoothstep(0.0, 0.004, (L.nose_z - 0.006) - z)
    if ax < 0.034 and z > L.mouth.z + 0.004:
        # the moustache: the whole upper lip up to the nose, fading only at the nostrils and past the mouth corners
        lip_top = smoothstep(0.0, 0.004, (L.nose_z - 0.003) - z)
        d_top = lip_top if ax < 0.022 else max(d_top, lip_top * smoothstep(0.034, 0.024, ax))
    dens = d_top * d_side * d_neck * d_lips * d_nose
    # fullness: the chin and jaw below the mouth full, the cheeks thinner and short so the jaw line and the cheek
    # show through (as on the British Museum bust), the moustache in between
    low = smoothstep(L.mouth.z + 0.005, L.mouth.z - 0.030, z)
    full = 0.25 + 0.75 * low
    if ax < 0.03 and z > L.mouth.z:
        full = 0.6                                           # the moustache
    else:
        dens *= 0.5 + 0.5 * low
    return dens, full * (0.55 + 0.45 * dens)


def _polyline_at(pts, cum, s):
    """the point at arc length s along a polyline (pts with cumulative lengths cum)"""
    i = int(np.searchsorted(cum, s))
    if i <= 0:
        return pts[0]
    if i >= len(pts):
        return pts[-1]
    t = (s - cum[i - 1]) / max(1e-9, cum[i] - cum[i - 1])
    return pts[i - 1] + (pts[i] - pts[i - 1]) * t


def beard_flow(L, r, n):
    """the way the hair lies at root r with skin normal n: down the cheeks, down and forward along the jaw and under
    the chin, outward and down from the middle of the upper lip to the mouth corners"""
    x, y, z = r
    f = np.array([0.0, -0.25, -1.0])
    if z < L.chin_z + 0.012:
        f = np.array([0.0, -0.75, -0.65])
    if abs(x) < 0.03 and z > L.mouth.z:
        f = np.array([math.copysign(0.5, x if x else 1.0), -0.15, -0.85])
    f = f - n * f.dot(n)
    return f / max(1e-6, np.linalg.norm(f))


def grow_beard(face, kind, arm, seed=3):
    """strands rooted on the face skin, in locks. Lock guides first: each rises a little off the skin along the
    hair's flow, curls round its axis (a helix of the beard's curl radius and pitch) and bends back towards the skin;
    each strand follows the guide of the nearest lock from its own root, drawn into the lock towards its tip, with its
    own small waviness and length. Returns (strands, per-strand grey flag)."""
    P = BEARDS[kind]
    rng = np.random.default_rng(seed)
    Q, h = upright(arm)
    L = FaceLandmarks(face, Q, h)
    back = Matrix.Translation(h) @ Q.inverted().to_4x4() @ Matrix.Translation(-h)
    tris = []
    for p in L.skin_polys:
        v = list(p.vertices)
        for i in range(1, len(v) - 1):
            tris.append((v[0], v[i], v[i + 1]))
    tris = np.array(tris)
    a, b, c = L.co[tris[:, 0]], L.co[tris[:, 1]], L.co[tris[:, 2]]
    cen = (a + b + c) / 3
    zf = np.array([beard_zone(L, q, P["neck"]) for q in cen])
    area = 0.5 * np.linalg.norm(np.cross(b - a, c - a), axis=1)
    wsum = area * zf[:, 0]
    skin = BVHTree.FromPolygons([tuple(q) for q in L.co], [tuple(p.vertices) for p in L.skin_polys])

    def sample(count, weights):
        pick = rng.choice(len(tris), size=count, p=weights / weights.sum())
        r1, r2 = rng.random(count), rng.random(count)
        s = np.sqrt(r1)
        roots = a[pick] * (1 - s)[:, None] + b[pick] * (s * (1 - r2))[:, None] + c[pick] * (s * r2)[:, None]
        nrm = np.cross(b[pick] - a[pick], c[pick] - a[pick])
        return roots, nrm / np.linalg.norm(nrm, axis=1)[:, None]

    def above(q, gap=0.0009):
        loc, nn, _, _ = skin.find_nearest(Vector(q), 0.03)
        if loc is not None and (Vector(q) - loc).dot(nn) < gap:
            return np.array(loc + nn * gap)
        return q

    # the locks, on the area where the beard is at least half dense
    groots, gnrm = sample(max(1, int((area * (zf[:, 0] > 0.3)).sum() * P["clumps"])), area * (zf[:, 0] > 0.3))
    K = 18
    guides = []
    cr, pitch = P["curl"]
    for r, n in zip(groots, gnrm):
        dens, full = beard_zone(L, r, P["neck"])
        f = beard_flow(L, r, n)
        side = np.cross(f, n)
        length = P["length"] * full * rng.uniform(0.85, 1.15)
        moustache = abs(r[0]) < 0.03 and r[2] > L.mouth.z
        lift = math.radians(6 if moustache else 8 + 22 * full)     # flat on the cheeks and the lip, standing off at the chin
        rad = cr * rng.uniform(0.7, 1.3) * (0.6 + 0.4 * full)
        turns = length / (pitch * rng.uniform(0.85, 1.2))
        ph = rng.uniform(0, 2 * math.pi)
        hand = rng.choice((-1.0, 1.0))
        pts = []
        for j in range(K):
            t = j / (K - 1)
            ang = lift * (1 - t) - math.radians(25) * t * t     # rises, then falls back along the skin
            axis = r + (f * math.cos(ang) + n * math.sin(ang)) * length * t
            w = min(1.0, t * 4)
            q = axis + (side * math.cos(ph + hand * 2 * math.pi * turns * t) + n * 0.7 * math.sin(ph + hand * 2 * math.pi * turns * t)) * rad * w
            pts.append(above(q, 0.0012))
        pts = np.array(pts)
        cum = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])
        guides.append((r, pts, cum))
    from mathutils.kdtree import KDTree
    kd = KDTree(len(groots))
    for i, q in enumerate(groots):
        kd.insert(Vector(q), i)
    kd.balance()

    n = int(wsum.sum() * P["density"])
    roots, nrm = sample(n, wsum)
    strands, grey = [], []
    for i in range(n):
        r = roots[i]
        _, gi, dist = kd.find(Vector(r))
        g_root, g_pts, g_cum = guides[gi]
        dens, full = beard_zone(L, r, P["neck"])
        frac = rng.uniform(0.65, 1.05) * (0.6 + 0.4 * dens)       # shorter at the beard's edges
        total = g_cum[-1] * frac
        off = r - g_root
        own_r, own_ph = rng.uniform(0.0002, 0.0006), rng.uniform(0, 6.3)
        k = 10 if total > 0.006 else 6
        pts = []
        for j in range(k):
            t = j / (k - 1)
            q = _polyline_at(g_pts, g_cum, total * t) + off * (1 - P["tight"] * t ** 0.8)
            q = q + nrm[i] * own_r * math.sin(own_ph + 9 * t) * t
            pts.append(above(q) if j else r)
        strands.append([tuple(back @ Vector(q)) for q in pts])
        grey.append(1 if rng.random() < P["grey"] else 0)
    log("%s beard: %d strands in %d locks over %.0f cm2" % (kind, n, len(guides), wsum.sum() * 1e4))
    return strands, grey


def beard_shadow(face, kind, arm, src_png, out_png, res=1024, strength=0.5):
    """the skin under a beard is darker than shaved skin round it (the roots and the hair's shadow): the beard's
    density, painted into the face's UV space, darkens the base colour where the texture is still as light as bare
    skin (the MetaHuman textures already carry stubble on the jaw, not on the upper lip)"""
    P = BEARDS[kind]
    Q, h = upright(arm)
    L = FaceLandmarks(face, Q, h)
    uv = face.data.uv_layers[0].data
    mask = np.zeros((res, res), np.float32)
    for p in L.skin_polys:
        vs = list(p.vertices)
        ls = list(p.loop_indices)
        dens = [beard_zone(L, L.co[v], P["neck"])[0] for v in vs]
        if max(dens) <= 0:
            continue
        uvs = np.array([uv[l].uv for l in ls]) * res
        for i in range(1, len(vs) - 1):
            tri = uvs[[0, i, i + 1]]
            d = np.array([dens[0], dens[i], dens[i + 1]])
            x0, y0 = np.floor(tri.min(axis=0)).astype(int)
            x1, y1 = np.ceil(tri.max(axis=0)).astype(int)
            xs, ys = np.meshgrid(np.arange(max(0, x0), min(res, x1 + 1)) + 0.5, np.arange(max(0, y0), min(res, y1 + 1)) + 0.5)
            (ax_, ay), (bx, by), (cx, cy) = tri
            den = (by - cy) * (ax_ - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-12:
                continue
            w0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
            w1 = ((cy - ay) * (xs - cx) + (ax_ - cx) * (ys - cy)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -0.01) & (w1 >= -0.01) & (w2 >= -0.01)
            val = w0 * d[0] + w1 * d[1] + w2 * d[2]
            sub = mask[max(0, y0):min(res, y1 + 1), max(0, x0):min(res, x1 + 1)]
            sub[inside] = np.maximum(sub[inside], val[inside])
    mask[int(res * 0.85):] = 0.0                          # the UV islands at the top (inside the mouth and ears) take none
    for axis in (0, 1):                                    # soften over about 4 texels
        k = 4
        c = np.cumsum(np.pad(mask, [(k, k) if a == axis else (0, 0) for a in (0, 1)], mode="edge"), axis=axis)
        mask = ((np.take(c, range(2 * k, c.shape[axis]), axis=axis) - np.take(c, range(0, c.shape[axis] - 2 * k), axis=axis)) / (2 * k)).astype(np.float32)
    img = bpy.data.images.load(src_png)
    W, H = img.size
    px = np.empty(W * H * img.channels, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, img.channels)
    up = np.kron(mask, np.ones((H // res, W // res), np.float32))
    lum = px[..., :3] @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    ref = float(np.median(lum[(up < 0.01)]))
    still_light = np.clip((lum / ref - 0.80) / 0.2, 0, 1)
    amt = (strength * up * still_light)[..., None]
    px[..., :3] = px[..., :3] * (1 - amt) + px[..., :3] * np.array([0.55, 0.50, 0.48], np.float32) * amt
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = out_png
    img.file_format = "PNG"
    img.save()
    log("beard shadow on %s: %.1f%% of the texture darkened, reference skin luminance %.3f" % (os.path.basename(out_png), 100 * float((amt > 0.02).mean()), ref))


# ---------------------------------------------------------------- beards on the figures

GUARD_BEARDS = {"GuardA": "short_full", "GuardB": "curly", "GuardC": "short_full"}


def textures_src(name):
    """the texture as it came (kept in textures/src the first time a step changes it)"""
    t = os.path.join(SRC, "textures", name)
    s = os.path.join(SRC, "textures", "src", name)
    if not os.path.exists(s):
        os.makedirs(os.path.dirname(s), exist_ok=True)
        import shutil
        shutil.copy2(t, s)
    return s, t


def beard(name, face, arm, kind, out):
    """<name>_Beard.abc in out, and the beard's shadow on the face's base colour"""
    strands, grey = grow_beard(face, kind, arm)
    export_curves(write_curves(name + "_Beard", strands, (0.00005, 0.000015), {"grey": grey}), os.path.join(out, "%s_Beard.abc" % name))
    src, dst = textures_src("T_%s_Head_BC.png" % name)
    beard_shadow(face, kind, arm, src, dst)


def hadrian():
    reset()
    objs = import_fbx(os.path.join(SRC, "hadrian", "src", "SK_Hadrian.fbx"))
    arm = armature_of(objs)
    face = next(o for o in objs if o.name.endswith(("_AFace", "_Face")))
    beard("Hadrian", face, arm, "hadrian", os.path.join(SRC, "hadrian"))


# ---------------------------------------------------------------- new faces and bodies on built figures

BOX20 = os.path.join(SRC, "box20")


def mh_part(fbx):
    """(mesh LOD0, its armature) of a MetaHuman Face.fbx or Body.fbx export, the other LODs removed"""
    objs = import_fbx(fbx)
    lod0 = next(o for o in objs if o.type == "MESH" and o.name.endswith("LOD0"))
    arm = next(m.object for m in lod0.modifiers if m.type == "ARMATURE")
    remove([o for o in objs if o.type == "MESH" and o is not lod0])
    return lod0, arm


def same_order(a, b):
    """{i: i} when the two meshes are one MetaHuman mesh in the same vertex order (the same UVs at every index; the
    eyes, teeth and lashes share UVs left and right, so matching through UVs alone leaves them out), else None"""
    if len(a.data.vertices) != len(b.data.vertices):
        return None
    ka, kb = uv_keys(a), uv_keys(b)
    if all(ka[i] == kb.get(i) for i in ka):
        return {i: i for i in range(len(a.data.vertices))}
    return None


def open_edges(faces):
    count = {}
    for f in faces:
        for i in range(len(f)):
            k = tuple(sorted((f[i], f[(i + 1) % len(f)])))
            count[k] = count.get(k, 0) + 1
    return {v for k, c in count.items() if c == 1 for v in k}


def depth_order(arm):
    return sorted(arm.data.bones, key=lambda b: len(b.parent_recursive))


def move_bones(arm, world_heads):
    """bones to new rest positions (world {name: Vector}), each keeping its direction, length and roll; a bone not
    given moves with its nearest moved ancestor"""
    inv = arm.matrix_world.inverted()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm.data.edit_bones
    shift = {}
    for b in sorted(eb, key=lambda e: len(e.parent_recursive)):
        if b.name in world_heads:
            d = inv @ world_heads[b.name] - b.head
        else:
            d = next((shift[p.name] for p in b.parent_recursive if p.name in shift), Vector())
        shift[b.name] = d.copy()
        cur = b.head.copy()
        moved_by_parent = b.use_connect
        if moved_by_parent:
            b.use_connect = False
        b.head = cur + d
        b.tail = b.tail + d
    bpy.ops.object.mode_set(mode="OBJECT")


def swap_face(face, arm, fbx, fix_seam=True):
    """face takes the shape of a MetaHuman face (Face.fbx export) bent to arm's rest pose: the same topology,
    matched through the UVs. With fix_seam the face's neck edge stays where it meets the body and the neck between
    eases from one to the other; the facial bones move to the new face."""
    src, sarm = mh_part(fbx)
    m = same_order(face, src) or match_by_uv(face, src)
    n = len(face.data.vertices)
    if len(m) < 0.99 * n:
        raise RuntimeError("%s does not match %s: %d of %d vertices" % (face.name, fbx, len(m), n))
    pose_like(sarm, arm)
    pco = evaluated_co(src)
    bpy.context.view_layer.update()
    ours = (arm.matrix_world @ arm.data.bones["head"].matrix_local).translation
    theirs = (sarm.matrix_world @ sarm.pose.bones["head"].matrix).translation
    T = np.array(ours - theirs)
    g = world_co(face)
    target = g.copy()
    for a, b in m.items():
        target[a] = pco[b] + T
    d = target - g
    w = weights_of(face)
    headness = np.array([sum(x for k, x in w[i].items() if k == "head" or k.startswith("FACIAL")) for i in range(n)])
    faces = [tuple(p.vertices) for p in face.data.polygons]
    if fix_seam:
        seam = np.zeros(n, bool)
        seam[list(open_edges(faces))] = True
        seam &= headness < 0.5
        d[seam] = 0.0
        known = seam | (headness > 0.95)
        d = diffuse(d, known, neighbours(faces, n))
        log("%s: neck seam of %d vertices kept, %d eased" % (face.name, seam.sum(), (~known).sum()))
    inv = face.matrix_world.inverted()
    for i, v in enumerate(face.data.vertices):
        v.co = inv @ Vector(g[i] + d[i])
    # the facial bones (below the head) to the new face
    heads = {}
    for b in arm.data.bones:
        if b.name in sarm.pose.bones and any(p.name == "head" for p in b.parent_recursive):
            heads[b.name] = (sarm.matrix_world @ sarm.pose.bones[b.name].matrix).translation + Vector(T)
    move_bones(arm, heads)
    log("%s: face of %s, head moved by %.1f mm, %d facial bones moved" % (face.name, os.path.basename(os.path.dirname(fbx)), 1000 * np.linalg.norm(T), len(heads)))
    remove([src, sarm])


def surface_follow(clothes, body):
    """bind clothes to body (Surface Deform); returns a function that, once the body has changed, applies the
    clothes' new shape"""
    mods = []
    for o in clothes:
        m = o.modifiers.new("Follow", "SURFACE_DEFORM")
        m.target = body
        o.modifiers.move(len(o.modifiers) - 1, 0)
        with bpy.context.temp_override(object=o, active_object=o):
            bpy.ops.object.surfacedeform_bind(modifier=m.name)
        if not m.is_bound:
            raise RuntimeError("%s did not bind to %s" % (o.name, body.name))
        mods.append((o, m))

    def apply(ease=40):
        """the clothes' move, eased over each garment's surface (the binding to a body of another build leaves
        small creases that are not the cloth's own)"""
        for o, m in mods:
            new = evaluated_co(o)
            o.modifiers.remove(m)
            old = world_co(o)
            faces = [tuple(p.vertices) for p in o.data.polygons]
            nb = neighbours(faces, len(old))
            rows = np.repeat(np.arange(len(old)), [len(x) for x in nb])
            cols = np.fromiter((j for x in nb for j in x), dtype=np.int64, count=len(rows))
            deg = np.maximum(1, np.bincount(rows, minlength=len(old)))[:, None]
            d = new - old
            for _ in range(ease):
                acc = np.zeros_like(d)
                np.add.at(acc, rows, d[cols])
                d = 0.5 * d + 0.5 * acc / deg
            inv = o.matrix_world.inverted()
            for i, v in enumerate(o.data.vertices):
                v.co = inv @ Vector(old[i] + d[i])
    return apply


def reshape_body(body, arm, fbx, clothes, others):
    """body takes the shape of a MetaHuman body (Body.fbx export) bent to arm's rest pose, set down so its feet rest
    on the floor (z 0); the clothes follow the body, the skeleton follows the new proportions, and other meshes
    (the face) move with the head"""
    src, sarm = mh_part(fbx)
    m = same_order(body, src) or match_by_uv(body, src)
    n = len(body.data.vertices)
    if len(m) < 0.99 * n:
        raise RuntimeError("%s does not match %s: %d of %d vertices" % (body.name, fbx, len(m), n))
    pose_like(sarm, arm)
    pco = evaluated_co(src)
    drop = float(pco[:, 2].min()) - 0.006                   # the soles
    pco[:, 2] -= drop
    follow = surface_follow(clothes, body)
    g = world_co(body)
    inv = body.matrix_world.inverted()
    for a, b in m.items():
        body.data.vertices[a].co = inv @ Vector(pco[b])
    body.data.update()
    follow()
    heads = {}
    for b in arm.data.bones:
        if b.name in sarm.pose.bones:
            heads[b.name] = (sarm.matrix_world @ sarm.pose.bones[b.name].matrix).translation - Vector((0, 0, drop))
    old_head = (arm.matrix_world @ arm.data.bones["head"].matrix_local).translation.copy()
    move_bones(arm, heads)
    new_head = (arm.matrix_world @ arm.data.bones["head"].matrix_local).translation
    for o in others:
        o.location = o.location + (new_head - old_head)
        bpy.context.view_layer.update()
        o.data.transform(o.matrix_basis)
        o.matrix_basis = Matrix()
    log("%s: shape of %s, %d vertices, set down %.3f m" % (body.name, os.path.basename(os.path.dirname(fbx)), len(m), drop))
    remove([src, sarm])


def idle_setup(arm, idle_fbx, rest_pelvis, reach=None, held=()):
    """arm posed by the idle loop of idle_fbx: every bone turned as in the idle (world rotations: arm's bones point
    as the idle's skeleton's at rest), the pelvis moved by the idle's offsets from rest_pelvis (the idle skeleton's
    rest position of it); the arms reaching (reach) or held (held: sides) left to the IK; a held arm's hand, fingers
    and forearm twists too. Returns (idle armature, its parent, first frame, last frame)."""
    objs = import_fbx(idle_fbx)
    iarm = armature_of(objs)
    remove([o for o in objs if o.type == "MESH"])
    act = iarm.animation_data.action
    f0, f1 = (int(round(x)) for x in act.frame_range)
    # the idle skeleton moved so its pelvis at rest is where arm's is (copied as a world position, no offset: with
    # the offset it was added to arm's own and every figure rose by its pelvis height)
    own_rest = arm.matrix_world @ arm.data.bones["pelvis"].head_local
    shift = bpy.data.objects.new("_idle_shift", None)           # a parent: the idle's own keys keep the object's place
    bpy.context.scene.collection.objects.link(shift)
    shift.location = own_rest - Vector(rest_pelvis)
    top = iarm
    while top.parent:
        top = top.parent
    top.parent = shift
    sides = set(held) | {h.rsplit("_", 1)[1] for h in (reach or {})}
    ik_bones = {"%sarm_%s" % (k, s) for s in sides for k in ("upper", "lower")}
    held_bones = set()
    for s in held:
        held_bones |= SC.subtree(arm, "hand_" + s) | {"lowerarm_twist_0%d_%s" % (k, s) for k in (1, 2)}
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        pb.matrix_basis = Matrix()
        if pb.name not in iarm.pose.bones or pb.name in ik_bones or pb.name in held_bones:
            continue                                # the IK alone turns the arm that reaches; held hands are set
        c = pb.constraints.new("COPY_ROTATION")
        c.target, c.subtarget = iarm, pb.name
        if sides and below_arm(pb, {"hand_" + s: None for s in sides}):      # the hands follow their lower arms
            c.owner_space = c.target_space = "LOCAL"
        if pb.name == "pelvis":
            c2 = pb.constraints.new("COPY_LOCATION")
            c2.target, c2.subtarget, c2.use_offset = iarm, pb.name, False
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = f0, f1
    sc.frame_set(f0)
    return iarm, shift, f0, f1


def idle_teardown(arm, iarm, shift):
    """arm back at rest: constraints, keys and the idle's skeleton gone"""
    for pb in arm.pose.bones:
        for c in list(pb.constraints):
            pb.constraints.remove(c)
        pb.matrix_basis = Matrix()
    if arm.animation_data:
        arm.animation_data_clear()
    remove([iarm])
    bpy.data.objects.remove(shift)
    bpy.context.view_layer.update()


def bake_idle(arm, idle_fbx, out, rest_pelvis, reach=None, hold=None):
    """the idle loop of idle_fbx on arm (idle_setup), baked to an animation FBX. reach: {hand bone: wrist}, each arm
    set once by two-bone IK, then held; hold: {side: (wrist, hand turn, finger poses, elbow hint)} from
    seated_contact, the hand put back there every frame (IK for the arm, the hand's world turn, its forearm's
    twists sharing the turn), so it stays where it rests while the body breathes"""
    hold = hold or {}
    iarm, shift, f0, f1 = idle_setup(arm, idle_fbx, rest_pelvis, reach=None if hold else reach, held=tuple(hold))
    sc = bpy.context.scene
    if reach and not hold:                          # each reaching arm set once, by two-bone IK, then held
        sc.frame_set(f0)
        for bone, at in reach.items():
            side = bone.rsplit("_", 1)[1]
            hint = Vector((0.7 if side == "l" else -0.7, 0.5, -0.25))          # the elbow out and back
            SC.two_bone(arm, side, arm.matrix_world @ Vector(at), hint)
            log("reach %s: wrist %s for %s" % (bone, tuple(round(x, 3) for x in arm.matrix_world @ arm.pose.bones[bone].head), at))
    if hold:
        meshes = [o for o in arm.children if o.type == "MESH"]
        for o in meshes:                            # the meshes need not follow while the arms are keyed
            for m in o.modifiers:
                if m.type == "ARMATURE":
                    m.show_viewport = False
        hands = {s: SC.Hand(arm, None, s, []) for s in hold}
        rest_rel = {s: SC.rest_relation(arm, s) for s in hold}
        worst = 0.0
        for f in range(f0, f1 + 1):
            sc.frame_set(f)
            for s, (W, Rw, fingers, hint) in hold.items():
                for n, mb in fingers.items():
                    arm.pose.bones[n].matrix_basis = mb
                hands[s].hold(W, Rw, hint, rest_rel[s])
                hb = arm.pose.bones["hand_" + s]
                worst = max(worst, ((arm.matrix_world @ hb.head) - W).length)
                for n in ["upperarm_" + s, "lowerarm_" + s, "hand_" + s] + [t.name for t in hands[s].twists] + \
                        (list(fingers) if f in (f0, f1) else []):
                    pb = arm.pose.bones[n]
                    for path in ("location", "rotation_quaternion", "scale"):
                        pb.keyframe_insert(path, frame=f)
        log("held hands %s: wrists within %.2f mm of their rests over frames %d..%d" % (sorted(hold), worst * 1000, f0, f1))
        for o in meshes:
            for m in o.modifiers:
                if m.type == "ARMATURE":
                    m.show_viewport = True
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.export_scene.fbx(filepath=out, use_selection=True, object_types={"ARMATURE"}, add_leaf_bones=False, bake_anim=True,
                             bake_anim_use_all_bones=True, bake_anim_use_nla_strips=False, bake_anim_use_all_actions=False,
                             bake_anim_force_startend_keying=True, bake_anim_step=1.0, bake_anim_simplify_factor=0.0,
                             use_armature_deform_only=False)
    idle_teardown(arm, iarm, shift)
    log("wrote %s (frames %d..%d at %d fps)" % (out, f0, f1, sc.render.fps))


def below_arm(pb, reach):
    """a bone of an arm whose hand is in reach (the upper arm down to the fingers, the twist bones too): turned as in
    the idle relative to its parent, so the hand and the twists follow the arm the IK moves"""
    roots = {"upperarm_" + h.rsplit("_", 1)[1] for h in reach}
    q = pb
    while q is not None:
        if q.name in roots:
            return True
        q = q.parent
    return False


def object_tree(o):
    bm = bmesh.new()
    bm.from_mesh(o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data if o.modifiers else o.data)
    bm.transform(o.matrix_world)
    bm.normal_update()
    t = BVHTree.FromBMesh(bm)
    bm.free()
    return t


def collision_proxy(o, zmin, faces=None):
    """a light stand-in for a collider: its evaluated surface above zmin, decimated to about faces triangles"""
    bm = bmesh.new()
    bm.from_mesh(o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
    bm.transform(o.matrix_world)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < zmin], context="VERTS")
    me = bpy.data.meshes.new("_proxy")
    bm.to_mesh(me)
    bm.free()
    p = bpy.data.objects.new("_proxy_" + o.name, me)
    bpy.context.scene.collection.objects.link(p)
    if faces and len(me.polygons) > faces:
        m = p.modifiers.new("Decimate", "DECIMATE")
        m.ratio = faces / len(me.polygons)
        with bpy.context.temp_override(object=p, active_object=p):
            bpy.ops.object.modifier_apply(modifier=m.name)
    return p


def settle_cloth(co, tris, pin, colliders, thick=None, frames=30, stitch=None):
    """a sheet (points co, triangles tris) settled by Blender's cloth solver on light stand-ins for the colliders
    (collision_proxy: above the sheet's lowest point, collision margin thick[o] or 4 mm), points weighted by pin held
    where they are; the settled points"""
    thick = thick or {}
    zmin = float(np.asarray(co)[:, 2].min()) - 0.05
    colliders = [(collision_proxy(c, zmin), thick.get(c, 0.004)) for c in colliders]
    log("cloth: %d points, colliders of %s triangles" % (len(co), [len(p.data.polygons) for p, _ in colliders]))
    n0 = len(co)
    stitch = stitch or {}
    sew = list(stitch.items())
    verts = [tuple(v) for v in co] + [tuple(q) for _, q in sew]           # each stitch: a pinned point on the palla
    me = bpy.data.meshes.new("_settle")
    me.from_pydata(verts, [(i, n0 + k) for k, (i, _) in enumerate(sew)], [tuple(t) for t in tris])
    me.update()
    o = bpy.data.objects.new("_settle", me)
    bpy.context.scene.collection.objects.link(o)
    g = o.vertex_groups.new(name="pin")
    for i, w in enumerate(pin):
        if w > 0:
            g.add([i], float(w), "REPLACE")
    if sew:
        g.add(list(range(n0, n0 + len(sew))), 1.0, "REPLACE")
    m = o.modifiers.new("Cloth", "CLOTH")
    s = m.settings
    s.quality, s.mass, s.air_damping = 10, 0.10, 4.0                  # fine wool: light, soft in bending
    s.tension_stiffness = s.compression_stiffness = 12.0
    s.shear_stiffness, s.bending_stiffness = 4.0, 0.4
    s.vertex_group_mass, s.pin_stiffness = "pin", 1.0
    if sew:                                                     # the loose edges sewn shut over the settling
        s.use_sewing_springs, s.sewing_force_max = True, 0.0           # unbounded
    cs = m.collision_settings
    cs.use_collision, cs.distance_min, cs.collision_quality, cs.use_self_collision = True, 0.003, 2, False
    m.point_cache.frame_start, m.point_cache.frame_end = 1, frames
    for c, t in colliders:
        c.modifiers.new("Collision", "COLLISION")
        c.collision.thickness_outer = t
        c.collision.thickness_inner = 0.02
        c.collision.damping = 1.0
        c.collision.cloth_friction = 20.0
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = 1, frames
    import time
    t0 = time.time()
    for f in range(1, frames + 1):
        sc.frame_set(f)
        if f % 10 == 0:
            log("cloth frame %d of %d, %.0f s" % (f, frames, time.time() - t0))
    eo = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    out = np.array([tuple(o.matrix_world @ v.co) for v in eo.data.vertices])
    if sew:
        gap = np.array([np.linalg.norm(out[i] - out[n0 + k]) for k, (i, _) in enumerate(sew)])
        log("cloth: %d stitches, %.1f mm apart median, %.1f mm at most after settling" % (len(sew), np.median(gap) * 1000, gap.max() * 1000))
    out = out[:n0]
    moved = np.linalg.norm(out - np.asarray(co), axis=1)
    bad = np.nonzero(moved > 0.2)[0]
    if len(bad):
        log("cloth: %d points flew off, first %s at %s from %s" % (len(bad), bad[0], tuple(np.round(out[bad[0]], 3)), tuple(np.round(np.asarray(co)[bad[0]], 3))))
        raise RuntimeError("the cloth blew up: %d points moved over 20 cm (a collider that is not closed or decimated?)" % len(bad))
    log("cloth settled over %d frames: points moved %.1f mm median, %.1f mm at most" % (frames, np.median(moved) * 1000, moved.max() * 1000))
    for c, _ in colliders:
        bpy.data.objects.remove(c)
    sc.frame_set(1)
    bpy.data.objects.remove(o)
    return out


# the Vestal's head: her hairline over the middle of the forehead (from the top of the eyes), the infula's middle cord
# bound round the head over the hair a little behind it, its distance off the skin (over the hair), and the top of the
# veil's opening, over the fillet; the hair shows between the hairline and the fillet and at the temples
HAIRLINE = 0.062
INFULA_Z, INFULA_OFF = 0.085, 0.013
VEIL_TOP = 0.113


def vestal_headdress(name, arm, face, body, clothes):
    """The Vestal's insignia (reference/sources.md): the suffibulum, a white veil over the head and shoulders, open
    for the face and pinned under the chin; under its front edge the infula, a woollen fillet of white and red bound
    round the head, and its vittae, ribbons falling from it behind the ears to the shoulders."""
    hd = Head(face, None)
    c = hd.centre
    B = Body(body, arm)
    trees = [object_tree(o) for o in [body] + clothes]
    chin = hd.eye_top - 0.125
    # the veil: a lat-long grid round the head's centre; on the head 2.2 cm off the skin (over the hair and the
    # fillet), below the ears falling and widening over the shoulders
    nphi, ne = 144, 96
    ring_e, low_e = -12.0, -80.0
    # the head part: the distance from the centre to the skin along each direction, closed over the ears and
    # smoothed (cloth bridges hollows), plus the offset
    es = [88.0 - (88.0 - low_e) * k / (ne - 1) for k in range(ne)]
    k_ring = max(k for k in range(ne) if es[k] >= ring_e)
    dirs = np.zeros((ne, nphi, 3))
    R = np.full((ne, nphi), 0.10)
    for k in range(k_ring + 1):
        e = math.radians(es[k])
        for j in range(nphi):
            phi = math.radians(-180 + 360 * j / nphi)
            d = Vector((math.sin(phi) * math.cos(e), -math.cos(phi) * math.cos(e), math.sin(e)))
            dirs[k, j] = d
            loc, nrm = hd.cast(c + d * 0.4, -d)
            if loc is not None:
                R[k, j] = (loc - c).length
    Rh = R[:k_ring + 1]
    for _ in range(3):                                      # close: a running maximum, 5 x 5
        Rh = np.max([np.roll(np.pad(Rh, ((2, 2), (0, 0)), mode="edge"), (dk, dj), axis=(0, 1))[2:-2] for dk in range(-2, 3) for dj in range(-2, 3)], axis=0)
    for _ in range(12):                                     # and smooth
        P = np.pad(Rh, ((1, 1), (0, 0)), mode="edge")
        Rh = (P[1:-1] * 4 + P[:-2] + P[2:] + np.roll(P[1:-1], 1, axis=1) + np.roll(P[1:-1], -1, axis=1)) / 8
    co = []
    for k in range(ne):
        for j in range(nphi):
            if k <= k_ring:
                p = c + Vector(dirs[k, j]) * (Rh[k, j] + 0.012)
            else:
                r0 = c + Vector(dirs[k_ring, j]) * (Rh[k_ring, j] + 0.012)
                t = (ring_e - es[k]) / (ring_e - low_e)
                h = Vector((r0.x - c.x, r0.y - c.y, 0))
                # below the neck it widens only a little, so it falls onto the shoulders, the palla and the upper
                # chest in the settling instead of standing off them like a collar
                p = Vector((c.x, c.y, 0)) + h * (1 + 0.45 * t) + Vector((0, 0, r0.z - t * 0.42))
            co.append(tuple(p))
    tris = []
    for k in range(ne - 1):
        for j in range(nphi):
            a0, b0 = k * nphi + j, k * nphi + (j + 1) % nphi
            c0, d0 = (k + 1) * nphi + j, (k + 1) * nphi + (j + 1) % nphi
            tris += [(a0, c0, d0), (a0, d0, b0)]
    pole = len(co)                                          # the crown closed
    co.append(tuple(c + Vector((0, 0, 1)) * (float(Rh[0].mean()) + 0.012)))
    tris += [(pole, j, (j + 1) % nphi) for j in range(nphi)]
    co = np.array(co)
    for _ in range(4):                                      # over the shoulders and the palla, never through them
        co = push_out(co, trees, 0.010, reach=0.06)
        co = smooth(co, tris, 10, lam=0.5)
    co = smooth(co, tris, 15, lam=0.5)
    neck = Vector((c.x, c.y, chin - 0.05))

    def over_all(pts, gap=0.006, below=chin - 0.03, held=None):
        """points below the chin that lie under the outermost layer (the palla, or the stola where the palla leaves
        her) lifted onto it, gap over it, straight out from the neck: the veil lies over the dress, never inside it"""
        pts = np.array(pts)
        for i, p in enumerate(pts):
            if p[2] > below or (held is not None and held[i]):
                continue
            dvec = Vector(p) - neck
            if dvec.length < 1e-4:
                continue
            dvec.normalize()
            start = Vector(p) + dvec * 0.12
            best = None
            for t in trees:
                loc, nrm, _, d = t.ray_cast(start, -dvec, 0.24)
                if loc is not None and nrm.dot(dvec) > 0.0 and (best is None or d < best[1]):
                    best = (loc + nrm * gap, d)
            if best is not None and (best[0] - Vector(p)).dot(dvec) > 0.0 and (best[0] - Vector(p)).length < 0.10:
                pts[i] = np.array(best[0])
        return pts
    for _ in range(3):
        co = smooth(over_all(co, 0.010), tris, 4, lam=0.5)
    co = over_all(co, 0.010)

    z_top = hd.eye_top + VEIL_TOP                         # the opening: from over the fillet (its top cord at
                                                            # INFULA_Z + 0.014) to the chin, so the fillet shows
    zc, zh = (z_top + chin) / 2, (z_top - chin) / 2

    def field(i, p):
        """>= 0 where the veil is: outside the face's opening (an ellipse, 62 deg either side in the grid's own
        directions, from just over the fillet to the chin) and above the hem"""
        if i == pole:
            return 1.0
        k, j = divmod(i, nphi)
        phi = -180.0 + 360.0 * j / nphi
        face_open = 1.0 - math.hypot(phi / 62.0, (p[2] - zc) / zh)
        hem = c.z - 0.33 - 0.04 * smoothstep(120, 40, abs(phi))      # over the upper chest in front
        return min(-face_open * 40.0, (p[2] - hem) * 10.0)
    co, tris, _, hem = level_cut(co, tris, [{}] * len(co), np.array([field(i, p) for i, p in enumerate(co)]))
    co = np.array(co)
    # the cut edge smoothed along itself (a straight cut across draped rows still steps from row to row)
    nb = neighbours(tris, len(co))
    count = {}
    for t in tris:
        for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
            k = (min(e), max(e))
            count[k] = count.get(k, 0) + 1
    bnb = {}
    for (u, v), n in count.items():
        if n == 1:
            bnb.setdefault(u, []).append(v)
            bnb.setdefault(v, []).append(u)
    bnd = [u for u, vs in bnb.items() if len(vs) == 2]
    for _ in range(30):
        new = co.copy()
        for u in bnd:
            new[u] = co[u] * 0.5 + (co[bnb[u][0]] + co[bnb[u][1]]) * 0.25
        co = new
    interior = np.array(sorted(set(range(len(co))) - set(bnb)))
    fixed = np.array(sorted(bnb))
    co = smooth(co, tris, 4, fixed=fixed, lam=0.5)
    # the cloth itself: settled under gravity on her head, shoulders, stola and palla (a cloth simulation, its result
    # kept as the drape), pinned where a veil is pinned: along the fillet at the hairline, at the face's opening down
    # to the chin (the suffibulum's pin) and where it lies on the shoulders
    inf = []
    for j in range(41):
        phi = math.radians(-95 + 190 * j / 40)
        z = hd.eye_top + INFULA_Z + 0.012 * (1 - math.cos(phi)) / 2
        dvec = Vector((math.sin(phi), -math.cos(phi), 0))
        loc, nrm = hd.cast(Vector((c.x, c.y, z)) + dvec * 0.4, -dvec)
        if loc is not None:
            inf.append(loc + dvec * INFULA_OFF)
    # the opening's sides drawn in to frame the face, 1.6 cm off the cheeks, as a veil pinned under the chin falls
    # (the shell above stands off them, as it is closed over the ears); the cloth near them follows, fading over 4 cm
    from mathutils import kdtree
    ftree = object_tree(face)
    edge = [i for i in bnb if chin - 0.03 < co[i][2] < hd.eye_top + 0.02]
    log("%s: %d boundary points, %d on the face's opening" % (name, len(bnb), len(edge)))
    D = {}
    for i in edge:                  # level, towards the head's axis, in front of the ears only, at most 4 cm
        p = Vector(co[i])
        h = Vector((c.x - p.x, c.y - p.y, 0))
        if h.length < 1e-4 or p.y > c.y:
            continue
        h.normalize()
        loc, nrm, _, d = ftree.ray_cast(p, h, 0.2)
        if loc is not None and d > 0.016:
            D[i] = np.array(h * min(0.04, d - 0.016))
    if D:
        kd = kdtree.KDTree(len(D))
        keys = list(D)
        for n, i in enumerate(keys):
            kd.insert(Vector(co[i]), n)
        kd.balance()
        moved = co.copy()
        for i, p in enumerate(co):
            q, n, d = kd.find(Vector(p))
            if d < 0.06:
                moved[i] = p + D[keys[n]] * math.exp(-(d / 0.025) ** 2) * smoothstep(hd.eye_top + 0.04, hd.eye_top + 0.01, p[2])
        near = np.nonzero(np.linalg.norm(moved - co, axis=1) > 1e-6)[0]
        moved[near] = push_out(moved[near], [ftree], 0.012, reach=0.04)     # none drawn into her face before it moves
        co = moved
        log("%s: face opening drawn in, %d edge points" % (name, len(D)))
    pin = np.zeros(len(co))
    for i, p in enumerate(co):
        v = Vector(p)
        if inf and min((v - q).length for q in inf) < 0.025:
            pin[i] = 1.0
        elif i in bnb and p[2] > chin - 0.03:                  # the face's opening
            pin[i] = 1.0
        elif chin - 0.12 < p[2] < chin - 0.04 and abs(p[0] - c.x) > 0.09 and any(
                t.find_nearest(v, 0.015)[0] is not None for t in trees):     # on the tops of the shoulders
            pin[i] = 1.0
    # the veil's lower edge sewn onto the palla (or the stola, where the palla does not cover her), 6 mm over the
    # outermost layer straight in from it, so the veil and the palla read as one dress, no gap under the hem
    def outermost(p):
        """6 mm over the outermost layer straight in from p (level, towards the body's axis); None if none is near"""
        out = Vector((p[0] - c.x, p[1] - c.y, 0.0))
        if out.length < 1e-4:
            return None
        out.normalize()
        start = Vector(p) + out * 0.15
        best = None
        for t in trees:
            loc, nrm, _, d = t.ray_cast(start, -out, 0.30)
            if loc is not None and nrm.dot(out) > 0.0 and (best is None or d < best[1]):
                best = (loc + nrm * 0.006, d)
        if best is None or (best[0] - Vector(p)).length > 0.08:
            return None
        return np.array(best[0])

    stitch = {}
    for i in bnb:
        p = co[i]
        if p[2] > chin - 0.10 or pin[i] > 0:
            continue
        q = outermost(p)
        if q is not None:
            stitch[i] = q
    log("%s: %d hem points sewn to the palla (%.1f mm away median before settling)" % (name, len(stitch),
        np.median([np.linalg.norm(co[i] - q) for i, q in stitch.items()]) * 1000 if stitch else 0))
    co = settle_cloth(co, tris, pin, [face, body] + clothes, {face: 0.008}, stitch=stitch, frames=45)
    # the small crumples the settling leaves where the crown's cloth gathered, eased out (pinned points kept)
    co = smooth(co, tris, 6, fixed=np.nonzero(pin > 0)[0], lam=0.5)
    co = push_out(co, [ftree], 0.004, reach=0.03)                           # never inside her (the solver's margin)
    # clear of the palla and the stola everywhere (no fold of them through it): the lift each point needs, eased over
    # its neighbours so the cloth rises as cloth does, not point by point, a few times; then the last few mm exactly
    nbv = neighbours(tris, len(co))
    held = pin > 0
    for _ in range(6):
        tgt = push_out(over_all(push_out(co, trees, 0.006, reach=0.04), held=held), [ftree], 0.004, reach=0.03)
        D = tgt - co
        for _ in range(4):
            D = np.array([D[u] if held[u] else (D[u] + sum(D[v] for v in nbv[u]) / max(1, len(nbv[u]))) * 0.5
                          for u in range(len(co))])
            D[held] = 0.0
        co = co + np.maximum(np.linalg.norm(D, axis=1), np.linalg.norm(tgt - co, axis=1))[:, None] * \
            np.nan_to_num(D / np.maximum(np.linalg.norm(D, axis=1), 1e-9)[:, None])
    co = push_out(over_all(push_out(co, trees, 0.006, reach=0.04), held=held), [ftree], 0.004, reach=0.03)
    # the hem eased along itself (the cut across the settled folds steps), and the small crumples where the cloth
    # landed on the shoulders eased out, each time lifted back over the dress
    lower = np.array([p[2] < chin - 0.03 for p in co])         # (the shoulders' pins too: their job was the settling)
    hem_loop = {i: vs for i, vs in bnb.items() if co[i][2] < chin - 0.06 and len(vs) == 2}
    for _ in range(4):
        for _ in range(5):
            new = co.copy()
            for i, vs in hem_loop.items():
                new[i] = co[i] * 0.5 + (co[vs[0]] + co[vs[1]]) * 0.25
            co = new
        co = smooth(co, tris, 5, fixed=np.nonzero(~lower)[0], lam=0.5)
        co = push_out(over_all(push_out(co, trees, 0.006, reach=0.04)), [ftree], 0.004, reach=0.03)
    # the dimples the sewing pinched along the hem eased out: the cloth within 8 cm of the hem smoothed, then lifted
    # back over the dress
    if stitch:
        kh = kdtree.KDTree(len(stitch))
        for n, i in enumerate(stitch):
            kh.insert(Vector(co[i]), n)
        kh.balance()
        near_hem = np.array([kh.find(Vector(p))[2] < 0.08 and p[2] < chin - 0.03 for p in co])
        for _ in range(3):
            co = smooth(co, tris, 8, fixed=np.nonzero(~near_hem)[0], lam=0.5)
            co = push_out(over_all(push_out(co, trees, 0.006, reach=0.04)), [ftree], 0.004, reach=0.03)
        log("%s: %d points within 8 cm of the hem eased" % (name, int(near_hem.sum())))
    # single points left in a pit or on a spike (pushed to the wrong side of an open layer's edge) set back among their
    # neighbours, then lifted over the dress only outward (the outermost layer; the body is closed, the palla is not)
    nbl = [list(v) for v in neighbours(tris, len(co))]
    for it in range(6):
        mean = np.array([co[v].mean(axis=0) if v else co[i] for i, v in enumerate(nbl)])
        off = np.linalg.norm(mean - co, axis=1)
        spike = (off > 0.004) & np.array([p[2] < chin - 0.03 for p in co])
        co[spike] = mean[spike]
        co = push_out(over_all(push_out(co, trees[:1], 0.006, reach=0.04)), [ftree], 0.004, reach=0.03)
        if it == 0 or it == 5:
            log("%s: %d single points out of line with their neighbours eased (pass %d)" % (name, int(spike.sum()), it + 1))
    if stitch:
        gap = []
        for i, q in stitch.items():
            best = None
            for t in trees:
                loc, nrm, _, d = t.find_nearest(Vector(co[i]), 0.1)
                if loc is not None and (best is None or d < best):
                    best = d
            gap.append(best if best is not None else 0.1)
        log("%s: the hem over the palla: %.1f mm median, %.1f mm at most, %d points over 12 mm" % (
            name, np.median(gap) * 1000, max(gap) * 1000, sum(1 for g in gap if g > 0.012)))
    inside = sum(1 for p in co for t in [ftree] + trees
                 if (lambda h: h[0] is not None and (Vector(p) - h[0]).dot(h[1]) < 0.0)(t.find_nearest(Vector(p), 0.02)))
    log("%s: veil points inside her after settling: %d" % (name, inside))
    log("%s: veil settled, %d of %d points pinned" % (name, int(pin.sum()), len(co)))

    def drape_w(p):
        t = smoothstep(chin + 0.02, chin - 0.10, p[2])
        return normalise(blend({"head": 1.0}, normalise(B.nearest_weights(p)), t))
    parts = [piece(name + "_Veil", "Veil", co, tris, arm, {i: drape_w(p) for i, p in enumerate(co)}, thick=0.002)]
    # the infula: three cords round the head at the hairline, white between red, rising a little behind
    for dz, mat in ((-0.009, "InfulaRed"), (0.0, "InfulaWhite"), (0.009, "InfulaRed")):
        pts = []
        for j in range(41):
            phi = math.radians(-95 + 190 * j / 40)               # the front; the veil covers the rest
            z = hd.eye_top + INFULA_Z + dz + 0.012 * (1 - math.cos(phi)) / 2
            dvec = Vector((math.sin(phi), -math.cos(phi), 0))
            loc, nrm = hd.cast(Vector((c.x, c.y, z)) + dvec * 0.4, -dvec)
            pts.append(tuple((loc if loc is not None else Vector((c.x, c.y, z)) + dvec * 0.09) + dvec * INFULA_OFF))
        tco, tf = tube(pts, 0.0050, closed=False, sides=8)
        parts.append(piece("%s_Infula%+d" % (name, int(dz * 1000)), mat, tco, tf, arm, {i: {"head": 1.0} for i in range(len(tco))}))
    # the vittae: two ribbons from the fillet behind the ears down over the veil to the shoulders
    vt = object_tree(parts[0])
    for sgn in (1, -1):
        phi = math.radians(112) * sgn
        dvec = Vector((math.sin(phi), -math.cos(phi), 0))
        side = Vector((math.cos(phi), math.sin(phi), 0))
        rows = []
        for k in range(24):
            z = hd.eye_top + 0.04 - 0.30 * k / 23
            o = Vector((c.x, c.y, z)) + dvec * 0.5
            hit = vt.ray_cast(o, -dvec, 1.0)
            base = (hit[0] + hit[1] * 0.004) if hit[0] is not None else Vector((c.x, c.y, z)) + dvec * 0.12
            rows.append([tuple(base - side * 0.012), tuple(base + side * 0.012)])
        rco = np.array([p for r in rows for p in r])
        rf = [(2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2) for k in range(len(rows) - 1)]
        parts.append(piece("%s_Vitta_%s" % (name, "l" if sgn > 0 else "r"), "InfulaWhite", rco, rf, arm,
                           {i: drape_w(p) for i, p in enumerate(rco)}, thick=0.0015))
    log("%s: veil of %d vertices, infula and vittae" % (name, len(co)))
    return parts


def vestal_hair(name, face, covers, out, seed=11):
    """The Vestal's own hair where the veil and the fillet leave it showing (reference/sources.md): parted in the
    middle and waved to either side over the temples, then back under the veil behind the ears, where the six braids
    of the seni crines are bound up (all under the veil). Strands rooted on the scalp from the hairline back, lying
    on it in layers 0.4-4.5 mm deep, their waves in step across the head (the phase runs with the distance from the
    parting), each point kept 1.5 mm inside whatever covers it (the veil, the infula's cords: rays out along the
    scalp's normal) and stopped 3 cm after it goes under the veil. <name>_Hair.abc in out; and the scalp under the
    hair tinted hair-brown in the head's base colour, so no skin shows between the strands."""
    rng = np.random.default_rng(seed)
    hd = Head(face, None)
    c = hd.centre
    trees = [object_tree(o) for o in covers]
    skin = hd.tree

    def hairline(phi):
        """the hairline's height (z) at azimuth phi (deg, 0 in front): across the forehead, down at the temples in
        front of the ears, low behind them"""
        a = abs(phi)
        front = hd.eye_top + HAIRLINE + 0.006 * (a / 35.0) ** 2
        temple = hd.ear_top - 0.004
        if a <= 35:
            return front
        if a <= 78:
            return front + (temple - front) * smoothstep(35, 78, a)
        return temple + (hd.ear_bottom - 0.035 - temple) * smoothstep(78, 100, a)

    def scalp_at(phi, z):
        d = Vector((math.sin(math.radians(phi)), -math.cos(math.radians(phi)), 0))
        loc, nrm = hd.cast(Vector((c.x, c.y, z)) + d * 0.4, -d)
        return loc

    def onto(p):
        loc, nrm, _, _ = skin.find_nearest(Vector(p))
        return loc, nrm

    def cover_gap(p, n):
        best = 0.05
        for t in trees:
            loc, _, _, d = t.ray_cast(Vector(p) + Vector(n) * 0.0002, Vector(n), 0.05)
            if loc is not None:
                best = min(best, d)
        return best

    # roots: over the scalp from the hairline to 5 cm above it (dense near the hairline), front and sides
    roots = []
    for phi in np.arange(-108.0, 108.0, 0.55):
        z0 = hairline(phi)
        for k in range(int(4 + 26 * smoothstep(100, 30, abs(phi)))):
            dz = 0.05 * (rng.random() ** 1.6)
            ph = phi + rng.uniform(-0.3, 0.3)
            loc = scalp_at(ph, z0 + dz + 0.0015)
            if loc is not None and loc.z < hd.top - 0.01:
                roots.append((loc, ph))
    ear_back = {s: Vector((c.x + s * 0.070, hd.ear_y + 0.040, hd.ear_bottom - 0.010)) for s in (-1, 1)}
    lam, amp = 0.022, 0.0028
    strands = []
    for root, ph in roots:
        side = 1 if root.x > c.x else -1
        if abs(root.x - c.x) < 0.002:
            side = 1 if rng.random() < 0.5 else -1
        hmax = rng.uniform(0.0015, 0.0045)
        L = rng.uniform(0.10, 0.16)
        s0 = abs(math.radians(ph)) * 0.085                 # distance from the parting: the waves' phase
        jit = rng.uniform(-0.3, 0.3)
        p, s, covered, pts = Vector(root), 0.0, 0.0, []
        prev_dir = None
        while s < L:
            loc, nrm = onto(p)
            t_dir = ear_back[side] - loc
            t_dir = (t_dir - nrm * t_dir.dot(nrm))
            if t_dir.length < 1e-5:
                break
            t_dir.normalize()
            if prev_dir is not None:                      # strands turn gently
                t_dir = (prev_dir * 0.6 + t_dir * 0.4).normalized()
            prev_dir = t_dir
            lat = nrm.cross(t_dir).normalized()
            ph_w = 2 * math.pi * (s + s0) / lam + jit
            h = 0.0004 + (hmax - 0.0004) * smoothstep(0.0, 0.012, s) + 0.0007 * math.sin(ph_w) * smoothstep(0.0, 0.01, s)
            gap = cover_gap(loc, nrm)
            if gap < 0.05:
                covered += 0.003
                h = min(h, max(0.0003, gap - 0.0015)) if gap > 0.0018 else gap * 0.5
            q = loc + nrm * h + lat * (amp * math.sin(ph_w) * smoothstep(0.0, 0.015, s))
            pts.append(tuple(q))
            if covered > 0.03:
                break
            p = loc + t_dir * 0.003
            s += 0.003
        if len(pts) >= 4:
            strands.append(pts)
    # every point inside the covers and over the skin, checked
    outside = 0
    for st in strands:
        for q in st:
            loc, nrm = onto(q)
            if (Vector(q) - loc).dot(nrm) < 0.0001:
                outside += 1
            for t in trees:
                hit = t.ray_cast(Vector(q), nrm, 0.0015)
                if hit[0] is not None:
                    outside += 1
                    break
    log("%s: hair of %d strands, %d points; %d points under the skin or within 1.5 mm of a cover" % (
        name, len(strands), sum(len(x) for x in strands), outside))
    export_curves(write_curves(name + "_Hair", strands, (0.00004, 0.000015)), os.path.join(out, "%s_Hair.abc" % name))
    # the scalp under the hair, hair-brown in the base colour (soft over 4 mm at the hairline)
    src, dst = textures_src("T_%s_Head_BC.png" % name)
    me = face.data
    uv = me.uv_layers[0].data
    m = face.matrix_world
    res = 1024
    mask = np.zeros((res, res), np.float32)
    skin_mats = [i for i, sl in enumerate(face.material_slots) if sl.material and sl.material.name.startswith(("Skin_Head", "head_shader"))]
    dens = {}
    for v in me.vertices:
        p = m @ v.co
        phi = math.degrees(math.atan2(p.x - c.x, -(p.y - c.y)))
        dens[v.index] = smoothstep(-0.002, 0.004, p.z - hairline(phi)) if abs(phi) < 110 else 0.0
    for poly in me.polygons:
        if poly.material_index not in skin_mats:
            continue
        vs, ls = list(poly.vertices), list(poly.loop_indices)
        d = [dens[v] for v in vs]
        if max(d) <= 0:
            continue
        uvs = np.array([uv[l].uv for l in ls]) * res
        for i in range(1, len(vs) - 1):
            tri = uvs[[0, i, i + 1]]
            dd = np.array([d[0], d[i], d[i + 1]])
            x0, y0 = np.floor(tri.min(axis=0)).astype(int)
            x1, y1 = np.ceil(tri.max(axis=0)).astype(int)
            xs, ys = np.meshgrid(np.arange(max(0, x0), min(res, x1 + 1)) + 0.5, np.arange(max(0, y0), min(res, y1 + 1)) + 0.5)
            (ax_, ay), (bx, by), (cx, cy) = tri
            den = (by - cy) * (ax_ - cx) + (cx - bx) * (ay - cy)
            if abs(den) < 1e-12:
                continue
            w0 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
            w1 = ((cy - ay) * (xs - cx) + (ax_ - cx) * (ys - cy)) / den
            w2 = 1 - w0 - w1
            inside = (w0 >= -0.01) & (w1 >= -0.01) & (w2 >= -0.01)
            val = w0 * dd[0] + w1 * dd[1] + w2 * dd[2]
            sub = mask[max(0, y0):min(res, y1 + 1), max(0, x0):min(res, x1 + 1)]
            sub[inside] = np.maximum(sub[inside], val[inside])
    img = bpy.data.images.load(src)
    W, H = img.size
    px = np.empty(W * H * img.channels, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(H, W, img.channels)
    up = np.kron(mask, np.ones((H // res, W // res), np.float32))[..., None] * 0.85
    hair = np.array([0.20, 0.13, 0.085], np.float32)              # a mid brown, linear (melanin 0.55, a little red)
    px[..., :3] = px[..., :3] * (1 - up) + hair * up
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = dst
    img.file_format = "PNG"
    img.save()
    log("%s: scalp under the hair tinted, %.1f%% of the head texture" % (name, 100 * float((up > 0.05).mean())))


def load_px(path, raw=False):
    img = bpy.data.images.load(path)
    if raw:     # the stored values (a 16-bit PNG is read as float and would be turned linear from sRGB)
        img.colorspace_settings.name = "Non-Color"
    px = np.empty(img.size[0] * img.size[1] * img.channels, np.float32)
    img.pixels.foreach_get(px)
    return img, px.reshape(img.size[1], img.size[0], img.channels)


def save_px(img, px, path):
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()


def figure_textures(name, mh):
    """the textures a figure from a MetaHuman export uses, in textures/: T_<name>_Head_BC (its face, 4k when the
    high-resolution set has been downloaded: mh/<mh>/hires), T_<name>_Head_N, and T_<name>_Body_BC, the MetaHuman
    body texture (which the MetaHuman material tints) tinted here to the face's skin"""
    d = os.path.join(SRC, "mh", mh)
    hi = os.path.join(d, "hires")
    T = os.path.join(SRC, "textures")
    import shutil
    face_bc = os.path.join(hi, "Face_basecolor.png") if os.path.exists(os.path.join(hi, "Face_basecolor.png")) else os.path.join(d, "Face_basecolor.png")
    os.makedirs(os.path.join(T, "src"), exist_ok=True)
    shutil.copy2(face_bc, os.path.join(T, "src", "T_%s_Head_BC.png" % name))
    shutil.copy2(face_bc, os.path.join(T, "T_%s_Head_BC.png" % name))
    face_n = os.path.join(hi, "Face_normal.png")
    shutil.copy2(face_n if os.path.exists(face_n) else os.path.join(T, "T_Head_N.png"), os.path.join(T, "T_%s_Head_N.png" % name))
    body = os.path.join(hi, "body_basecolor.png") if os.path.exists(os.path.join(hi, "body_basecolor.png")) else os.path.join(d, "body_basecolor.png")
    _, f = load_px(face_bc)
    img, b = load_px(body)
    H, W = f.shape[:2]
    cheek = f[int(H * 0.45):int(H * 0.55), int(W * 0.25):int(W * 0.35), :3].reshape(-1, 3)
    skin_b = b[..., :3].reshape(-1, 3)
    skin_b = skin_b[skin_b.sum(1) > 0.3]
    gain = np.median(cheek, axis=0) / np.maximum(1e-3, np.median(skin_b, axis=0))
    b[..., :3] = np.clip(b[..., :3] * gain, 0, 1)
    if b.shape[2] == 4:
        b[..., 3] = 1.0
    save_px(img, b, os.path.join(T, "T_%s_Body_BC.png" % name))
    log("%s textures: face %s (%dx%d), body tinted by %s" % (name, os.path.relpath(face_bc, SRC), W, H, tuple(round(float(x), 2) for x in gain)))


# where the seated figures' wrists rest (the hand bone's head, the figure's own metres, facing -Y; its right side is -X):
# the editor's on the guest chair's arms (build_colosseum Throne_<bay>: its arms 0.32-0.42 bay units out, at box 20's
# depth 0.17-0.23 m, their tops 0.70 m over the box floor; he sits 0.018 m above it), the Vestal's in her lap. Only a
# first reach: seated_contact then rests the hands on what they touch (seat_contact.rest_hand)
SEATED_HANDS = {"Editor": {"hand_r": (-0.20, -0.20, 0.71), "hand_l": (0.20, -0.20, 0.71)},
                "Vestal": {"hand_r": (-0.07, -0.25, 0.655), "hand_l": (0.07, -0.25, 0.655)}}
# the editor's chair is the architecture's Throne_20 (build_colosseum imperial_box), its seat 0.42 m over the box floor;
# he sits 14 cm forward of its middle (ue/scripts/emperor.py BOX20_FIGURES), so the seat's front edge is behind his
# knees: at the middle its thick slab cut 5 cm into his calves
CHAIR_FBX = os.path.join(ROOT, "assets", "architecture", "fbx", "past", "Past_Throne_20.fbx")
EDITOR_AT = (0.0, 26.515, 4.818)
# the garments settled again on the posed figure, where they meet the hands, the seat and the posed arms
SETTLED = ("Toga", "Tunic", "TunicLong", "TunicNeck", "TunicNeckTop")


def seat_solids(name):
    """the seat a seated figure rests on, in the figure's frame: (points, polygons)"""
    if name == "Editor":
        path, off = CHAIR_FBX, -Vector(EDITOR_AT)
    else:
        path, off = os.path.join(BOX20, "SM_VestalSeat.fbx"), Vector()
    objs = import_fbx(path)
    co, polys = [], []
    for o in objs:
        if o.type == "MESH":
            base, m = len(co), o.matrix_world
            co += [tuple(m @ v.co + off) for v in o.data.vertices]
            polys += [tuple(base + i for i in p.vertices) for p in o.data.polygons]
    remove(objs)
    return np.array(co), polys


def seated_contact(name, arm, parts, rest_pelvis):
    """the seated figure's hands at rest on what they touch and its clothes settled round them (seat_contact.py), in
    the pose of the idle's first frame: the editor's palms on his chair's arm rails, the fingers over their front
    ends; the Vestal's on her lap, pressing a little into the palla, which the cloth solver settles under and round
    them. Every
    garment is settled again where it meets the hands, the seat or the posed arms, and carried back to the rest pose.
    The body was cut away under the clothes in the first export: cloth is lifted out of the arms and hands only
    (closed), and settled without gravity. Returns the hands' holds for bake_idle."""
    body, face = parts["Body"], parts["AFace"]
    idle = os.path.join(SRC, "hadrian", "A_Hadrian_Idle.fbx")
    iarm, shift, f0, f1 = idle_setup(arm, idle, rest_pelvis, held=("l", "r"))
    # (the long hem, hanging between the knees under the toga, only put back under it: its top edge, hidden, is too
    # ragged to simulate)
    garments = [o for o in arm.children if o.type == "MESH" and o.name.split("_", 1)[-1] in SETTLED]
    hem = [o for o in garments if o.name.endswith("_TunicLong")]
    meshes = [o for o in arm.children if o.type == "MESH"]
    dom = SC.dominant(body)
    arm_bones = SC.subtree(arm, "clavicle_l") | SC.subtree(arm, "clavicle_r")
    limb_bones = arm_bones - {"clavicle_l", "clavicle_r"}
    core = set(i for i, g in enumerate(dom) if g not in arm_bones)
    cpolys = SC.polys_of(body)
    core_polys = [p for p in cpolys if all(v in core for v in p)]
    limb_polys = [p for p in cpolys if all(dom[v] in limb_bones for v in p)]     # the arms and hands: closed
    skin_mats = [i for i, sl in enumerate(face.material_slots) if sl.material and sl.material.name.startswith(("Skin_Head", "head_shader"))]
    face_polys = SC.polys_of(face, skin_mats)
    solids = [seat_solids(name)]
    solid_trees = [SC.tree_of(c, p) for c, p in solids]
    for side in ("l", "r"):                         # the arms brought near first
        SC.two_bone(arm, side, Vector(SEATED_HANDS[name]["hand_" + side]), Vector((0.7 if side == "l" else -0.7, 0.5, -0.25)))

    def skin(polys):
        cco = SC.posed_co(body)
        return np.vstack([cco, SC.posed_co(face)]), polys + [tuple(i + len(cco) for i in p) for p in face_polys]

    def settle(groups, polys, what):
        skin_co, skin_polys = skin(polys)
        inner = [o for o in garments if not o.name.endswith("_Toga") and o not in hem]
        outer = [o for o in garments if o.name.endswith("_Toga")]
        core_tree = SC.tree_of(skin_co[:len(body.data.vertices)], core_polys)
        # the toga first, round the hands, the seat and the body; then the tunics, under it
        res = SC.settle_posed([[(o, SC.posed_co(o)) for o in outer], [(o, SC.posed_co(o)) for o in inner]] +
                              ([[(o, SC.posed_co(o)) for o in hem]] if hem else []),
                              # colliding with the arms and hands (closed) and the seat; not the trunk and legs, cut
                              # away under the clothes in the first export (cloth starting inside them blew apart)
                              skin_co, limb_polys, solids, groups, core_tree, lift_polys=limb_polys, push_only=hem)
        hand_bones = SC.subtree(arm, "hand_l") | SC.subtree(arm, "hand_r")
        hand_polys = [p for p in cpolys if all(dom[v] in hand_bones for v in p)]
        SC.clear_hands([(o, SC.posed_co(o)) for o in outer + inner + hem], res, skin_co[:len(body.data.vertices)], hand_polys)
        for o, moved in res.items():
            idx = np.array(sorted(moved))
            rest = SC.unpose(o, arm, idx, np.array([moved[i] for i in idx]))
            for k, i in enumerate(idx):
                o.data.vertices[int(i)].co = Vector(rest[k])
            o.data.update()
            log("%s: %s, %d points of %s settled" % (name, what, len(idx), o.name))
        bpy.context.view_layer.update()
        for o in hem:                                   # the hem's hidden top, where it shows past the toga (in its
            toga = next(g for g in garments if g.name.endswith("_Toga"))      # gap between the knees): under it
            tco = SC.posed_co(toga)
            ttree = SC.tree_of(tco, SC.polys_of(toga))
            hco = SC.posed_co(o)
            idx, new = [], []
            for i, p in enumerate(hco):
                if not (abs(p[0]) < 0.26 and -0.41 < p[1] < 0.1 and p[2] > 0.45):    # the lap, behind the knees' front
                    continue
                # seen (from above, the front or the sides, as one sees the box) past the toga: under its top below
                def hidden(q):
                    return all(ttree.ray_cast(Vector(q), Vector(d).normalized(), 0.4)[0] is not None
                               for d in ((0, 0, 1), (0, -1, 1), (0, -1, 0.3), (1, -1, 0.5), (-1, -1, 0.5)))
                if hidden(p):
                    continue
                for k in range(1, 26):              # down until hidden
                    q = (p[0], p[1], p[2] - 0.01 * k)
                    if hidden(q):
                        idx.append(i)
                        new.append((q[0], q[1], q[2] - 0.004))
                        break
            # and its ragged top edge in the lap (thin spikes seen past the toga from above) smoothed out among its
            # neighbours
            hco2 = hco.copy()
            for i, q in zip(idx, new):
                hco2[i] = q
            box = (np.abs(hco2[:, 0]) < 0.22) & (hco2[:, 1] > -0.45) & (hco2[:, 1] < -0.05) & (hco2[:, 2] > 0.5)
            nb = [set() for _ in range(len(hco2))]
            for poly in o.data.polygons:
                vs = list(poly.vertices)
                for a in vs:
                    if box[a]:
                        nb[a].update(vs)
            sm = [i for i in np.nonzero(box)[0] if len(nb[i]) > 1]
            for _ in range(25):
                upd = {i: hco2[[j for j in nb[i] if j != i]].mean(axis=0) for i in sm}
                for i, q in upd.items():
                    hco2[i] = q
            moved = sorted(set(idx) | set(int(i) for i in sm))
            idx, new = moved, [tuple(hco2[i]) for i in moved]
            log("%s: %d points of %s's top edge in the lap smoothed" % (name, len(sm), o.name))
            if idx:
                idx = np.array(idx)
                rest = SC.unpose(o, arm, idx, np.array(new))
                for k, i in enumerate(idx):
                    o.data.vertices[int(i)].co = Vector(rest[k])
                o.data.update()
                bpy.context.view_layer.update()
            log("%s: %d points of %s's hidden top tucked under the palla" % (name, len(idx), o.name))
        if os.environ.get("BOX_FIGURES_DEBUG"):         # the posed figure after each settling, for a look
            bpy.ops.wm.save_as_mainfile(filepath="%s_%s_%s.blend" % (os.environ["BOX_FIGURES_DEBUG"], name, what.split()[-1]), copy=True)
            if os.environ.get("BOX_FIGURES_STOP") == what.split()[-1]:
                raise SystemExit("stopped after %s" % what)

    core_tree = SC.tree_of(SC.posed_co(body), core_polys)
    surf = SC.Surfaces()
    for c, p in solids:
        surf.solid(c, p)
    if name == "Vestal":                            # her lap: the clothes on it (not the palla round her arms)
        for o in garments:
            if o.name.endswith(("_Toga", "_Tunic", "_TunicLong")):
                gd = SC.dominant(o)
                surf.height(SC.posed_co(o), [p for p in SC.polys_of(o) if not any(gd[v] in arm_bones for v in p)], core_tree,
                            keep=lambda c: -0.50 < c[1] < -0.08 and abs(c[0]) < 0.22 and 0.45 < c[2] < 0.75)
    for o in meshes:
        for m in o.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = o is body
    hold, hands = {}, {}
    for side in ("r", "l"):
        hand = SC.Hand(arm, body, side, dom)
        hands[side] = hand
        sx = -1.0 if side == "r" else 1.0
        hint = Vector((0.7 * sx, 0.5, -0.25))
        if name == "Editor":
            c = solids[0][0]
            rail = c[(c[:, 2] > 0.55) & (c[:, 2] < 0.75) & (c[:, 0] * sx > 0.12)]
            x_c, y_front, z_top = (rail[:, 0].min() + rail[:, 0].max()) / 2, rail[:, 1].min(), rail[:, 2].max()
            log("%s: hand_%s on the rail x %.3f..%.3f, front end y %.3f, top z %.3f" % (name, side, rail[:, 0].min(), rail[:, 0].max(), y_front, z_top))
            W, Rw = SC.rest_hand(hand, surf, (x_c, y_front + 0.05, z_top), (0, -1, 0), (0, 0, -1), hint, 0.0035, 0.003,
                                 relax=(SC.RELAX_GRIP, SC.THUMB_GRIP),     # loosely round the rail's front end,
                                 knuckles_at=(x_c, y_front + 0.012, z_top))  # the knuckles just behind it
        else:
            hit = None
            for dx in (0.0, 0.01, -0.01, 0.02, -0.02):    # on the top of the thigh, the fingers clear of the gap
                hit = surf.down((sx * (0.125 + dx), -0.29, 1.2), (0, 0, -1), reach=1.0)
                if hit is not None:
                    break
            if hit is None:
                raise RuntimeError("%s: no lap under hand_%s" % (name, side))
            up = hit[1].normalized()
            if up.z < 0:
                up = -up
            yaw = math.radians(10)
            a_t = Vector((-sx * math.sin(yaw), -math.cos(yaw), 0))
            a_t = (a_t - up * a_t.dot(up)).normalized()         # along the thigh's slope (the left thigh is the lower)
            W, Rw = SC.rest_hand(hand, surf, hit[0], a_t, -up, hint, 0.002, 0.002, roll=True,
                                 roll_range=25, relax=(SC.RELAX_LAP, SC.THUMB_LAP))   # palms down, soft on the lap
        fingers = {n: arm.pose.bones[n].matrix_basis.copy() for n in hand.bones if n != "hand_" + side}
        hold[side] = (W, Rw, fingers, hint)
    for o in meshes:
        for m in o.modifiers:
            if m.type == "ARMATURE":
                m.show_viewport = True
    for side, (W, Rw, fingers, hint) in hold.items():
        hands[side].hold(W, Rw, hint, SC.rest_relation(arm, side))
    # the clothes on the posed figure, round the hands, the seat and the posed arms
    bco = SC.posed_co(body)
    skin_co, skin_polys = skin(cpolys)
    skin_tree = SC.tree_of(skin_co, limb_polys)                 # cloth inside the arms or hands
    near_seat, inside = [], []
    for o in garments:
        for p in SC.posed_co(o):
            for t in solid_trees:                   # in the seat, or touching it
                loc, nrm, _, d = t.find_nearest(Vector(p), 0.03)
                if loc is not None and (Vector(p) - loc).dot(nrm) < 0.005:
                    near_seat.append(p)
                    break
            loc, nrm, _, d = skin_tree.find_nearest(Vector(p), 0.02)
            if loc is not None and (Vector(p) - loc).dot(nrm) < 0.0005:
                inside.append(p)
    hand_pts = np.vstack([bco[hands[s].all] for s in hands])
    log("%s: settling round %d hand points, %d garment points near the seat, %d inside the skin" % (name, len(hand_pts), len(near_seat), len(inside)))
    settle([(hand_pts, 0.05), (np.array(near_seat), 0.03), (np.array(inside), 0.03)], cpolys, "round the hands, the seat and the arms")
    idle_teardown(arm, iarm, shift)
    return hold


SEATED = {
    # name: MetaHuman export (assets/emperor/mh/<name>), body shape too, beard
    "Editor": ("Lorenzo", False, "short_full"),
    "Vestal": ("Vivian", True, None),
}


def seated(name):
    """a figure seated as Hadrian is, from his body, clothes, skeleton and idle, with a MetaHuman face (and body).
    --pre <blend> saves the figure as it is before seated_contact; --from <blend> starts from such a file."""
    mh, body_too, beard_kind = SEATED[name]
    if "--from" in sys.argv:
        bpy.ops.wm.open_mainfile(filepath=sys.argv[sys.argv.index("--from") + 1])
        arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        parts = {o.name.split("_", 1)[1]: o for o in arm.children if o.type == "MESH"}
        face = parts["AFace"]
        seated_rest(name, arm, parts, face, Vector(arm["rest_pelvis"]), beard_kind)
        return
    reset()
    figure_textures(name, mh)
    objs = import_fbx(os.path.join(SRC, "hadrian", "src", "SK_Hadrian.fbx"))
    arm = armature_of(objs)
    rest_pelvis = (arm.matrix_world @ arm.data.bones["pelvis"].head_local).copy()
    parts = {}
    for o in objs:
        if o.type == "MESH":
            k = o.name.split("_", 1)[1]
            o.name = "%s_%s" % (name, k)
            if o.data.shape_keys:
                o.shape_key_clear()
            parts[k] = o
    remove([parts.pop("Wreath")])
    face = parts["AFace"]
    mhdir = os.path.join(SRC, "mh", mh)
    if body_too:
        reshape_body(parts["Body"], arm, os.path.join(mhdir, "Body.fbx"), [parts[k] for k in ("Tunic", "Toga", "Shoes")], [face])
    swap_face(face, arm, os.path.join(mhdir, "Face.fbx"), fix_seam=not body_too)
    long_hem(name, arm, parts["Body"], parts["Tunic"], "Tunic", over=[parts["Toga"]])
    if name == "Vestal":
        covers = vestal_headdress(name, arm, face, parts["Body"], [parts["Toga"], parts["Tunic"]])
        vestal_hair(name, face, [o for o in covers if "Vitta" not in o.name], BOX20)
    if name == "Editor":
        tunic_neck(name, arm, parts["Body"], [parts["Tunic"], parts["Toga"]], face)
    if "--pre" in sys.argv:
        arm["rest_pelvis"] = tuple(rest_pelvis)
        bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--pre") + 1], copy=True)
    seated_rest(name, arm, parts, face, rest_pelvis, beard_kind)


def seated_rest(name, arm, parts, face, rest_pelvis, beard_kind):
    """seated: the contacts, the export and the idle"""
    hold = seated_contact(name, arm, parts, rest_pelvis)
    export_fbx(arm, os.path.join(BOX20, "SK_%s.fbx" % name))
    if beard_kind and "--beard" in sys.argv:
        beard(name, face, arm, beard_kind, BOX20)
    bake_idle(arm, os.path.join(SRC, "hadrian", "A_Hadrian_Idle.fbx"), os.path.join(BOX20, "A_%s_Idle.fbx" % name), rest_pelvis,
              hold=hold)
    co = world_co(parts["Body"])
    sel = co[(np.abs(co[:, 0]) < 0.2) & (co[:, 1] > -0.25) & (co[:, 1] < 0.15)]
    log("%s: seat height (underside of the thighs) %.3f m" % (name, sel[:, 2].min()))
    if "--save" in sys.argv:
        bpy.ops.wm.save_as_mainfile(filepath=sys.argv[sys.argv.index("--save") + 1])


def tunic_neck(name, arm, body, over, face=None):
    """the tunic over the chest and shoulders up to a round neck, under the clothes already there: Hadrian's tunic,
    which the editor wears, is cut low and showed his chest where the toga leaves it open; the MetaHuman head's mesh
    goes on down the neck onto the shoulders' tops, so the tunic is shaped over both. Its UV1 is the rest (x, z), as
    the tunic's, so the senator's broad stripes (emperor.cloth clavi) run on through it."""
    B = Body(body, arm)
    trees = [object_tree(o) for o in over]
    chest = B.head("spine_03").z - 0.04
    # a tunica's round neck: an oval round the neck, 9.5 cm to the sides, in front down to 5 cm under the throat
    # notch (the top of the chest's skin, where the neck begins: the head's mesh starts there), 2 cm behind
    nk = B.head("neck_01")
    sel = B.co[(np.abs(B.co[:, 0]) < 0.012) & (B.co[:, 1] < nk.y)]
    notch = float(sel[:, 2].max())
    fd, bd = nk.z - (notch - 0.05), 0.020

    def hole(p):
        sg = max(-1.0, min(1.0, (p[1] - nk.y) / 0.06))
        zl = nk.z - (fd + bd) / 2 + (fd - bd) / 2 * sg
        dy = (p[1] - nk.y) / (0.135 if p[1] < nk.y else 0.08)
        return max((math.hypot((p[0] - nk.x) / 0.095, dy) - 1.0) * 0.1, zl - p[2])

    def on_body(X, i, p):
        out = min(p[2] - chest, hole(p))
        for sd in ("l", "r"):
            if side_share(X.w[i], ARM_BONES, sd) > 0.5:
                out = min(out, 0.30 - upper_arm_t(X, sd, p))
        return out

    def on_head(X, i, p):
        return min(hole(p), notch + 0.09 - p[2])         # the neck's base and the shoulders' tops, never the jaw

    made = []
    for X, f0, part in ((B, on_body, "TunicNeck"), (Body(face, arm) if face else None, on_head, "TunicNeckTop")):
        if X is None:
            continue
        # only where the skin shows (no layer within 1.2 cm over it along its normal: a fold standing off the chest
        # leaves it in view), and 2.5 cm on under their edges
        bare = np.zeros(len(X.co), bool)
        for i, (p, n) in enumerate(zip(X.co, X.no)):
            if f0(X, i, p) > -0.01:
                o_ = Vector(p) + Vector(n) * 0.001
                bare[i] = all(t.ray_cast(o_, Vector(n), 0.012)[0] is None for t in trees)
        near = bare.copy()
        nb = neighbours(triangles(X.faces), len(X.co))
        frontier = list(np.nonzero(bare)[0])
        dist = {i: 0.0 for i in frontier}
        while frontier:
            nxt = []
            for i in frontier:
                for j in nb[i]:
                    d = dist[i] + float(np.linalg.norm(X.co[i] - X.co[j]))
                    if d < 0.025 and d < dist.get(j, 1.0):
                        dist[j] = d
                        nxt.append(j)
            frontier = nxt
        for j in dist:
            near[j] = True
        if not bare.any():
            continue

        def f(i, p, X=X, f0=f0, near=near):
            return min(f0(X, i, p), 0.01 if near[i] else -0.01)
        co, tris, w, _ = shell(X, f, 0.0035, smooth_iters=4, min_gap=0.0025)
        co = np.array(co)
        if X is not B:              # its lower edge (the head mesh's own edge) laid on over the body's piece, 1.5 cm,
            cnt = {}                # so no line of skin shows between the two
            for t in tris:
                for e in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                    k = (min(e), max(e))
                    cnt[k] = cnt.get(k, 0) + 1
            edge = {v for k, n in cnt.items() if n == 1 for v in k}
            for v in edge:
                p = Vector(co[v])
                if p.z > notch + 0.03:
                    continue
                for _ in range(3):
                    away = Vector((p.x - nk.x, p.y - nk.y, 0.0))
                    if away.length < 1e-4:
                        break
                    q = p + away.normalized() * 0.005 + Vector((0, 0, -0.004))
                    loc, nrm, _, _ = B.tree.find_nearest(q, 0.05)
                    if loc is None:
                        break
                    p = loc + nrm * 0.0035
                co[v] = np.array(p)
        o = piece(name + "_" + part, "Tunic", co, tris, arm, dict(enumerate(w)), thick=0.0012)
        me = o.data
        uv1 = me.uv_layers.new(name="UV1").data
        for p_ in me.polygons:
            for li in p_.loop_indices:
                x, y, z = me.vertices[me.loops[li].vertex_index].co
                uv1[li].uv = (x, z)
        log("%s: the tunic's neck on the %s, %d skin points bare, %d vertices, z %.3f..%.3f (the throat notch at %.3f m)"
            % (name, "body" if X is B else "head's mesh", int(bare.sum()), len(co), co[:, 2].min(), co[:, 2].max(), notch))
        made.append(o)
    return made


def long_hem(name, arm, body, tunic, mat, over=()):
    """the tunic's fall below the knees to the ankles, hanging from its hem round the seated legs: Hadrian's tunic
    ends at the knee, which seated left the shins and feet bare through the toga's opening and behind. The stola
    reached the feet; the editor's long fall stands for the toga's lower folds (estimate)."""
    B = Body(body, arm)
    co = world_co(tunic)
    # the ring it hangs from: round the knees (the tunic is closed, with thickness, so no hem loop to follow): the
    # outline from above of the tunic's lap in front of the seat's edge, each point at the cloth's underside there
    knee = (B.head("calf_l") + B.head("calf_r")) / 2
    lap = co[(co[:, 2] < knee.z + 0.12) & (co[:, 1] < knee.y + 0.13)]
    # seated, the tunic ends on the thighs: the ring goes on round the knees, 1.5 cm off them
    knees = []
    for side in ("calf_l", "calf_r"):
        kc = np.array(B.head(side))
        near = (np.linalg.norm(B.co - kc, axis=1) < 0.09) & (B.co[:, 2] > kc[2] - 0.04)
        knees.append(B.co[near] + B.no[near] * 0.015)
    knees = np.vstack(knees)
    P = sorted(set((round(float(x), 4), round(float(y), 4)) for x, y in np.vstack([lap, knees])[:, :2]))

    def cross(o, a_, b_):
        return (a_[0] - o[0]) * (b_[1] - o[1]) - (a_[1] - o[1]) * (b_[0] - o[0])
    lower, upper = [], []
    for q in P:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], q) <= 0:
            lower.pop()
        lower.append(q)
    for q in reversed(P):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], q) <= 0:
            upper.pop()
        upper.append(q)
    hull = np.array(lower[:-1] + upper[:-1])
    ring = []
    for x, y in hull:
        near = lap[np.hypot(lap[:, 0] - x, lap[:, 1] - y) < 0.03]
        nk = knees[np.hypot(knees[:, 0] - x, knees[:, 1] - y) < 0.03]
        ring.append((x, y, near[:, 2].min() + 0.01 if len(near) else (nk[:, 2].max() if len(nk) else knee.z + 0.05)))
    ring = np.array(ring)
    # an even ring: resampled to 160 points along its length
    seg = np.linalg.norm(np.roll(ring, -1, axis=0) - ring, axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    m = 160
    ts = np.linspace(0, s[-1], m, endpoint=False)
    closed = np.vstack([ring, ring[:1]])
    ring = np.array([closed[np.searchsorted(s, t, side="right") - 1] + (closed[np.searchsorted(s, t, side="right")] - closed[np.searchsorted(s, t, side="right") - 1])
                     * ((t - s[np.searchsorted(s, t, side="right") - 1]) / max(1e-9, seg[np.searchsorted(s, t, side="right") - 1])) for t in ts])
    floor = B.co[:, 2].min() + 0.025
    rows = 28
    grid = []
    # it falls along the shins (from each knee to its ankle), the two legs' directions blended across
    dl, dr = np.array(B.head("foot_l") - B.head("calf_l")), np.array(B.head("foot_r") - B.head("calf_r"))
    xl, xr = B.head("calf_l").x, B.head("calf_r").x
    wl = np.array([smoothstep(xr, xl, x) for x in ring[:, 0]])[:, None]
    D = dl * wl + dr * (1 - wl)
    D = D * ((floor - ring[:, 2]) / np.minimum(-1e-3, D[:, 2]))[:, None]
    for k in range(rows + 1):
        grid.append(ring + D * (k / rows))
    pts = np.vstack(grid)
    faces = [(k * m + j, k * m + (j + 1) % m, (k + 1) * m + (j + 1) % m, (k + 1) * m + j) for k in range(rows) for j in range(m)]
    tris = [(f[0], f[1], f[2]) for f in faces] + [(f[0], f[2], f[3]) for f in faces]
    fixed = np.arange(m)                                   # the first row stays on the hem
    for _ in range(5):                                      # round the shins and feet, never through them
        pts = push_out(pts, [B.tree], 0.008, reach=0.10)
        pts = smooth(pts, tris, 6, fixed=fixed, lam=0.5)
    # under the toga (or palla): each point kept 6 mm inside the first cloth met going out from its leg's axis
    trees = [object_tree(o) for o in over]
    legs = [(np.array(B.head("calf_" + sd)), np.array(B.head("foot_" + sd))) for sd in ("l", "r")]
    moved = 0
    for i, p in enumerate(pts):
        best = None
        for a0, a1 in legs:
            d = a1 - a0
            t = np.clip(np.dot(p - a0, d) / np.dot(d, d), -0.3, 1.0)
            q = a0 + d * t
            if best is None or np.linalg.norm(p - q) < np.linalg.norm(p - best):
                best = q
        v = p - best
        L = np.linalg.norm(v)
        if L < 1e-6:
            continue
        for tr in trees:
            hit = tr.ray_cast(Vector(best), Vector(v / L), L + 0.01)
            if hit[0] is not None:
                pts[i] = best + v / L * max(0.0, hit[3] - 0.006)
                moved += 1
                break
    pts = smooth(pts, tris, 3, fixed=fixed, lam=0.5)
    w = {i: normalise(B.nearest_weights(p)) for i, p in enumerate(pts)}
    o = piece(name + "_TunicLong", mat, pts, faces, arm, w, thick=0.0015)
    log("%s: the tunic's long fall, %d points from the hem at %.2f m to %.2f m, %d kept under the toga" % (name, len(pts), ring[:, 2].mean(), floor, moved))
    return o


def vestal_seat(height):
    """the Vestal's seat beside the editor's chair: a marble block (the Vestals had seats of honour at the games,
    Suetonius Aug. 44; the form is an estimate) with a red wool cushion, its top at her seat height; SM_VestalSeat.fbx"""
    reset()
    w, d, cush = 0.62, 0.50, 0.06
    objs = []
    for name, mat, (x0, x1, y0, y1, z0, z1) in (
            ("Base", "Marble", (-w / 2, w / 2, -d / 2, d / 2, 0.0, 0.06)),
            ("Block", "Marble", (-w / 2 + 0.04, w / 2 - 0.04, -d / 2 + 0.04, d / 2 - 0.04, 0.06, height - cush - 0.05)),
            ("Top", "Marble", (-w / 2, w / 2, -d / 2, d / 2, height - cush - 0.05, height - cush)),
            ("Cushion", "Cushion", (-w / 2 + 0.03, w / 2 - 0.03, -d / 2 + 0.03, d / 2 - 0.03, height - cush, height))):
        co = [(x, y, z) for z in (z0, z1) for y in (y0, y1) for x in (x0, x1)]
        f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
        o = mesh_object("SM_VestalSeat_" + name, co, f, mat, smooth=False)
        m = o.modifiers.new("Bevel", "BEVEL")
        m.width, m.segments = (0.02 if name == "Cushion" else 0.006), (4 if name == "Cushion" else 2)
        with bpy.context.temp_override(object=o, active_object=o):
            bpy.ops.object.modifier_apply(modifier=m.name)
        metric_uvs(o)
        objs.append(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    objs[0].name = "SM_VestalSeat"
    path = os.path.join(BOX20, "SM_VestalSeat.fbx")
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, object_types={"MESH"}, mesh_smooth_type="FACE")
    log("wrote %s (seat top %.3f m)" % (path, height))


def _box_blur(a, r):
    """separable box blur of an (h, w[, c]) array, radius r pixels, edges clamped"""
    for ax in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[ax] = (r + 1, r)
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax, dtype=np.float64)
        n = a.shape[ax]
        a = (np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=ax) - np.take(c, np.arange(0, n), axis=ax)) / (2 * r + 1)
    return a.astype(np.float32)


def clean_wrinkles():
    """Hadrian's head textures (textures/src, from the old EmperorMH project) carry hand-drawn wrinkles: three wavy
    forehead lines, two bars between the brows, crow's feet, crescents under the eyes and the nasolabial lines, of even
    width and depth, that read as scars in the game. Found by their depth in the normal map (the eyelids, lips, nostrils
    and ears, which are the face's own, left out) and filled from the skin round them, in the normal map and the colour."""
    T = os.path.join(SRC, "textures")
    imgN, N = load_px(os.path.join(T, "src", "T_Hadrian_Head_N.png"), raw=True)
    imgC, C = load_px(os.path.join(T, "src", "T_Hadrian_Head_BC.png"))
    H, W = N.shape[:2]
    dev = np.hypot(N[..., 0] - 0.5, N[..., 1] - 0.5)
    d = _box_blur(np.clip(dev * 4, 0, 1), 3) > 0.35
    # in an 800 px frame of the texture, image rows from the top (load_px rows run from the bottom)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    xx, yy = xx * 800.0 / W, (H - 1 - yy) * 800.0 / H
    keep = (xx > 200) & (xx < 600) & (yy > 140) & (yy < 560)
    for cx, cy, rx, ry in ((302, 300, 50, 28), (498, 300, 50, 28), (400, 465, 72, 22), (372, 402, 24, 20), (428, 402, 24, 20)):
        keep &= ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2 > 1
    hard = (_box_blur((d & keep).astype(np.float32), 8) > 0.01).astype(np.float32)        # grown over the line's edge
    soft = np.clip(_box_blur(hard, 6) * 1.5, 0, 1)[..., None]
    for img, A, name in ((imgN, N, "T_Hadrian_Head_N.png"), (imgC, C, "T_Hadrian_Head_BC.png")):
        w = (1 - hard)[..., None]
        fill, done = np.zeros_like(A), np.zeros(A.shape[:2], bool)
        for r in (40, 120, 360):                                # the skin round the line, the line left out
            ws = _box_blur(w, r)
            ok = (ws[..., 0] > 0.05) & ~done
            fill[ok] = (_box_blur(A * w, r) / np.maximum(1e-4, ws))[ok]
            done |= ok
            if done[hard > 0].all():
                break
        if A is N:
            fill[..., :2] = 0.5 + (fill[..., :2] - 0.5) * 0.3                       # flat there, with a trace of the round
        out = A * (1 - soft) + fill * soft
        if A.shape[2] == 4:
            out[..., 3] = 1.0
        save_px(img, out, os.path.join(T, name))
    # the relief itself from a real face of the same UV layout where the 4k set is there (MetaHuman Lorenzo, a man
    # in his forties): pores and the face's own lines in place of the drawn ones
    real = os.path.join(SRC, "mh", "Lorenzo", "hires", "Face_normal.png")
    if os.path.exists(real):
        import shutil
        shutil.copy2(real, os.path.join(T, "T_Hadrian_Head_N.png"))
    log("Hadrian's drawn wrinkles filled: %.1f %% of the texture; normal map from %s" % (
        100 * float(hard.mean()), "Lorenzo's 4k" if os.path.exists(real) else "the cleaned original"))


def purple_border():
    """the toga praetexta's border: plain Tyrian purple wool (the colour Hadrian's tunic stripes use), no metal"""
    T = os.path.join(ROOT, "assets", "emperor", "textures")
    for name, rgb in (("T_BorderPurple_C", (0.16, 0.015, 0.07)), ("T_BorderPurple_M", (0.0, 0.0, 0.0))):
        img = bpy.data.images.new(name, 64, 64, alpha=False)
        img.colorspace_settings.name = "sRGB" if name.endswith("_C") else "Non-Color"
        img.pixels.foreach_set(np.tile(np.array(rgb + (1.0,), np.float32), 64 * 64))
        img.filepath_raw = os.path.join(T, name + ".png")
        img.file_format = "PNG"
        img.save()
        log("wrote %s" % img.filepath_raw)


if __name__ == "__main__" and "--" in sys.argv:
    args = sys.argv[sys.argv.index("--") + 1:]
    if args[0] == "guard":
        guard(args[1], *(a for a in args[2:3] if not a.startswith("--")))
    elif args[0] == "hadrian":
        hadrian()
    elif args[0] == "seated":
        seated(args[1])
    elif args[0] == "seat":
        vestal_seat(float(args[1]))
    elif args[0] == "purple":
        purple_border()
    elif args[0] == "wrinkles":
        clean_wrinkles()

"""The seated figures' garments (blender/box_figures.py `seated`), each one whole piece of cloth, simulated.

The figure sits as the idle's first frame has it, its body whole (box_figures.restore_body). A garment starts as the
surface round the body at a small distance: the level set of the body's solids (OpenVDB, which Blender carries), the
hollows a cloth bridges (between the knees, at the groin) closed first, cut along clean lines at the neck, the sleeves
and the hem. That surface is given more cloth than it needs (its rest shape is wider than the surface) and let fall by
Blender's cloth solver, under gravity, on the body, the seat and the garments already on her, so the folds, the sag of
the lap and the fall from the knees are the solver's. Nothing is offset by hand afterwards.
"""
import math
import time

import bmesh
import bpy
import numpy as np
import openvdb as vdb
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree

import seat_contact as SC


def log(m):
    print("[seated_drape] " + m, flush=True)


# ---------------------------------------------------------------- solids and level sets

def closed(co, polys, weld=0.0008):
    """a closed triangle mesh of a surface: near points welded, every open loop filled"""
    bm = bmesh.new()
    vs = [bm.verts.new(p) for p in co]
    for p in polys:
        try:
            bm.faces.new([vs[i] for i in p])
        except ValueError:
            pass
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=weld)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.verts.index_update()
    out = np.array([v.co for v in bm.verts]), np.array([[v.index for v in f.verts] for f in bm.faces])
    bm.free()
    return out


class Grid:
    """a dense box of voxels: signed distances to solids as arrays over it"""

    def __init__(self, lo, hi, h):
        self.h = h
        self.i0 = np.floor(np.array(lo) / h).astype(int)
        self.n = np.ceil(np.array(hi) / h).astype(int) - self.i0 + 1
        self.t = vdb.createLinearTransform(voxelSize=h)

    def axes(self):
        g = np.meshgrid(*[(self.i0[k] + np.arange(self.n[k])) * self.h for k in range(3)], indexing="ij")
        return np.stack(g, axis=-1)

    def _set(self, co, tris, reach):
        quads = tris.shape[1] == 4
        return vdb.FloatGrid.createLevelSetFromPolygons(
            np.asarray(co, np.float32), **({"quads": tris.astype(np.uint32)} if quads else {"triangles": tris.astype(np.uint32)}),
            transform=self.t, halfWidth=reach / self.h + 2)

    def sdf(self, co, tris, reach):
        """distances to a closed mesh, exact to reach, constant beyond"""
        a = np.empty(tuple(self.n), np.float32)
        self._set(co, tris, reach).copyToArray(a, ijk=tuple(int(i) for i in self.i0))
        return a

    def closing(self, co, tris, r):
        """distances to the mesh's solid with the hollows narrower than 2 r filled (grown by r, then shrunk)"""
        p, q = self._set(co, tris, r + 3 * self.h).convertToQuads(r)
        return self.sdf(p, q, r + 0.05) + r

    def quads(self, a, iso=0.0):
        g = vdb.FloatGrid(float(a.max()))
        g.copyFromArray(np.asarray(a, np.float32), ijk=tuple(int(i) for i in self.i0))
        g.transform = self.t
        p, q = g.convertToQuads(iso)
        return np.array(p, float), np.array(q, int)


def blur(a, n):
    """n rounds of a 3-voxel mean along each axis: the creases where solids meet rounded"""
    for _ in range(n):
        for ax in range(3):
            b = np.concatenate([np.take(a, [0], ax), a, np.take(a, [-1], ax)], ax)
            m = a.shape[ax]
            a = (np.take(b, range(0, m), ax) + 2 * a + np.take(b, range(2, m + 2), ax)) / 4
    return a


def step(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------- sheets

def cut(co, faces, f, keep_largest=True):
    """the part of a sheet where f >= 0, cut exactly along f = 0; its largest piece"""
    bm = bmesh.new()
    lay = bm.verts.layers.float.new("f")            # (before the points: a new layer drops the references to them)
    vs = [bm.verts.new(p) for p in co]
    for v, x in zip(vs, f):
        v[lay] = float(x) if abs(x) > 1e-5 else 1e-5
    for q in faces:
        bm.faces.new([vs[i] for i in q])
    for e in list(bm.edges):                        # points close to the line moved onto it: no slivers along the hem
        a, b = e.verts
        if a[lay] * b[lay] < 0:
            t = a[lay] / (a[lay] - b[lay])
            for v, w, s in ((a, b, t), (b, a, 1 - t)):
                if s < 0.25 and v[lay] < 0:
                    v.co = v.co.lerp(w.co, s)
                    v[lay] = 1e-5
                    break
    split = []
    for e in list(bm.edges):
        a, b = e.verts
        if a[lay] * b[lay] < 0:
            split.append((e, a, a[lay] / (a[lay] - b[lay])))
    new = []
    for e, a, t in split:
        _, v = bmesh.utils.edge_split(e, a, t)
        v[lay] = 0.0
        new.append(v)
    nset = set(new)
    for face in list(bm.faces):
        on = [v for v in face.verts if v in nset or 0 <= v[lay] <= 1.1e-5]
        if len(on) == 2 and any(v[lay] < 0 for v in face.verts) and any(v[lay] > 1.1e-5 for v in face.verts):
            try:
                bmesh.utils.face_split(face, on[0], on[1])
            except ValueError:
                pass
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[lay] < 0], context="VERTS")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    if keep_largest:
        left, best = set(bm.verts), []
        while left:
            todo, isl = [left.pop()], []
            while todo:
                v = todo.pop()
                isl.append(v)
                for e in v.link_edges:
                    w = e.other_vert(v)
                    if w in left:
                        left.discard(w)
                        todo.append(w)
            if len(isl) > len(best):
                best = isl
        best = set(best)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v not in best], context="VERTS")
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    bm.verts.index_update()
    out = np.array([v.co for v in bm.verts]), [tuple(v.index for v in f.verts) for f in bm.faces]
    bm.free()
    return out


class Sheet:
    """a sheet's adjacency, for smoothing and its rim"""

    def __init__(self, n, faces):
        cnt = {}
        for f in faces:
            for a, b in zip(f, f[1:] + f[:1]):
                k = (a, b) if a < b else (b, a)
                cnt[k] = cnt.get(k, 0) + 1
        self.edges = np.array(list(cnt))
        self.rim_edges = np.array([k for k, c in cnt.items() if c == 1] or np.zeros((0, 2), int))
        self.rim = np.zeros(n, bool)
        self.rim[self.rim_edges.ravel()] = True
        self.n = n
        # a rim point has its rim neighbours alone: a hem is eased along itself and does not shrink in
        r = self.rim
        e = np.array([k for k in self.edges if not (r[k[0]] or r[k[1]])] or np.zeros((0, 2), int))
        mixed = np.array([k for k in self.edges if r[k[0]] != r[k[1]]] or np.zeros((0, 2), int))
        inn = np.where(r[mixed[:, 0]], mixed[:, 1], mixed[:, 0])
        out = np.where(r[mixed[:, 0]], mixed[:, 0], mixed[:, 1])
        re = self.rim_edges
        self.rows = np.concatenate([e[:, 0], e[:, 1], inn, re[:, 0], re[:, 1]])
        self.cols = np.concatenate([e[:, 1], e[:, 0], out, re[:, 1], re[:, 0]])
        self.deg = np.maximum(1, np.bincount(self.rows, minlength=n))

    def mean(self, x):
        x = np.asarray(x, float)
        if x.ndim == 1:
            return np.bincount(self.rows, x[self.cols], self.n) / self.deg
        return np.stack([np.bincount(self.rows, x[self.cols, k], self.n) for k in range(x.shape[1])], 1) / self.deg[:, None]

    def smooth(self, x, n, lam=0.5, taubin=False, fixed=None):
        x = np.asarray(x, float).copy()
        for k in range(n):
            for lm in ((lam, -lam * 1.04) if taubin else (lam,)):
                d = lm * (self.mean(x) - x)
                if fixed is not None:
                    d[fixed] = 0
                x += d
        return x

    def rim_distance(self, co, which=None):
        """each point's distance along the sheet from its rim (or from the points `which`)"""
        import heapq
        d = np.full(self.n, np.inf)
        nb = [[] for _ in range(self.n)]
        ln = np.linalg.norm(co[self.edges[:, 0]] - co[self.edges[:, 1]], axis=1)
        for (a, b), l in zip(self.edges.tolist(), ln.tolist()):
            nb[a].append((b, l))
            nb[b].append((a, l))
        q = [(0.0, int(i)) for i in np.nonzero(self.rim if which is None else which)[0]]
        for _, i in q:
            d[i] = 0.0
        while q:
            x, i = heapq.heappop(q)
            if x > d[i]:
                continue
            for j, l in nb[i]:
                if x + l < d[j]:
                    d[j] = x + l
                    heapq.heappush(q, (x + l, j))
        return d


# ---------------------------------------------------------------- the solver

def collider(co, tris, thick, friction=4.0):
    me = bpy.data.meshes.new("_col")
    me.from_pydata([tuple(p) for p in co], [], [tuple(int(i) for i in t) for t in tris])
    me.update()
    o = bpy.data.objects.new("_col", me)
    bpy.context.scene.collection.objects.link(o)
    o.modifiers.new("Collision", "COLLISION")
    c = o.collision
    c.thickness_outer, c.thickness_inner, c.damping, c.cloth_friction = thick, 0.02, 0.8, friction
    return o


def simulate(name, co, faces, rest, pin, colliders, frames=90, bend=2.0, mass=0.3, stiff=25.0, press=10.0, self_gap=0.0, gap=0.003,
             gravity=1.0, quality=8, air=2.0, seed=1):
    """the sheet (co, faces) with rest shape rest let fall on the colliders [(co, tris, thickness)], points held by
    their pin weight; returns the settled points"""
    sc = bpy.context.scene
    act = bpy.context.view_layer.objects.active
    cur, fr = sc.frame_current, (sc.frame_start, sc.frame_end)
    cols = [collider(*c) for c in colliders]
    rng = np.random.default_rng(seed)
    start = co + rng.normal(0, 0.0004, co.shape) * (pin < 0.5)[:, None]
    me = bpy.data.meshes.new("_cloth")
    me.from_pydata([tuple(p) for p in start], [], faces)
    me.update()
    o = bpy.data.objects.new("_cloth", me)
    sc.collection.objects.link(o)
    o.shape_key_add(name="Basis")
    k = o.shape_key_add(name="Rest")
    k.data.foreach_set("co", np.asarray(rest, np.float32).ravel())
    k.value = 0.0
    g = o.vertex_groups.new(name="pin")
    for i in np.nonzero(pin > 0)[0]:
        g.add([int(i)], float(min(1, pin[i])), "REPLACE")
    m = o.modifiers.new("Cloth", "CLOTH")
    s = m.settings
    s.quality, s.mass, s.air_damping = quality, mass, air
    s.tension_stiffness, s.compression_stiffness = stiff, press     # (soft in compression: slack is taken up in the
    # weave, only longer lengths of it fall into folds)
    s.shear_stiffness, s.bending_stiffness = stiff * 0.3, bend
    s.tension_damping = s.compression_damping = s.shear_damping = 8.0
    s.bending_damping = 0.6
    s.vertex_group_mass, s.pin_stiffness = "pin", 1.0
    s.rest_shape_key = k
    s.effector_weights.gravity = gravity
    c = m.collision_settings
    c.use_collision, c.distance_min, c.collision_quality, c.impulse_clamp = True, gap, 4, 0.02
    c.use_self_collision = self_gap > 0
    if self_gap > 0:
        c.self_distance_min, c.self_friction, c.self_impulse_clamp = self_gap, 5.0, 0.01
    m.point_cache.frame_start, m.point_cache.frame_end = 1, frames
    sc.frame_start, sc.frame_end = 1, frames
    t0, last = time.time(), None
    for f in range(1, frames + 1):
        sc.frame_set(f)
        if f % 15 == 0 or f == frames:
            ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
            out = np.empty(len(co) * 3, np.float32)
            ev.data.vertices.foreach_get("co", out)
            out = out.reshape(-1, 3).astype(float)
            mv = 0 if last is None else np.percentile(np.linalg.norm(out - last, axis=1), 95) * 1000
            last = out
            log("%s: frame %d of %d, %.0f s; the last 15 moved %.1f mm (95 %%); at most %.0f mm from the start" % (
                name, f, frames, time.time() - t0, mv, np.linalg.norm(out - co, axis=1).max() * 1000))
    for q in cols + [o]:
        d = q.data
        bpy.data.objects.remove(q, do_unlink=True)
        bpy.data.meshes.remove(d)
    sc.frame_start, sc.frame_end = fr
    sc.frame_set(cur)
    bpy.context.view_layer.objects.active = act
    return last


def finer(co, faces, extra=()):
    """the settled sheet with every face divided once more, its folds rounded (Catmull-Clark, the rim kept): (points,
    faces, extra: arrays per point carried along)"""
    me = bpy.data.meshes.new("_fine")
    me.from_pydata([tuple(p) for p in co], [], faces)
    o = bpy.data.objects.new("_fine", me)
    bpy.context.scene.collection.objects.link(o)
    for k, x in enumerate(extra):
        at = me.attributes.new("x%d" % k, "FLOAT_VECTOR", "POINT")
        at.data.foreach_set("vector", np.asarray(x, np.float32).ravel())
    m = o.modifiers.new("Subdivision", "SUBSURF")
    m.levels, m.boundary_smooth = 1, "ALL"
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    n = len(ev.vertices)

    def read(d, key):
        a = np.empty(n * 3, np.float32)
        d.foreach_get(key, a)
        return a.reshape(-1, 3).astype(float)
    out = read(ev.vertices, "co"), [tuple(p.vertices) for p in ev.polygons], [read(ev.attributes["x%d" % k].data, "vector") for k in range(len(extra))]
    bpy.data.objects.remove(o, do_unlink=True)
    return out


def edge_distance(co, faces, step_len=0.003):
    """each point's straight distance to the sheet's edge"""
    s = Sheet(len(co), faces)
    pts = [co[a] * (1 - t) + co[b] * t for a, b in s.rim_edges for t in np.arange(0, 1, step_len / max(step_len, np.linalg.norm(co[a] - co[b])))]
    kd = kdtree.KDTree(len(pts))
    for i, p in enumerate(pts):
        kd.insert(Vector(p), i)
    kd.balance()
    return np.array([kd.find(Vector(p))[2] for p in co])


def lighter(co, faces, points, extra=()):
    """the sheet in triangles, collapsed to about `points` points where it is flat; the arrays per point carried over"""
    s = Sheet(len(co), faces)
    co = s.smooth(co, 8, fixed=~s.rim)              # (its hems even first, and after)
    me = bpy.data.meshes.new("_light")
    me.from_pydata([tuple(p) for p in co], [], faces)
    o = bpy.data.objects.new("_light", me)
    bpy.context.scene.collection.objects.link(o)
    o.modifiers.new("Triangles", "TRIANGULATE")
    m = o.modifiers.new("Decimate", "DECIMATE")
    m.ratio = min(1.0, points / len(co))
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    out, f = np.array([v.co for v in ev.vertices]), [tuple(p.vertices) for p in ev.polygons]
    bpy.data.objects.remove(o, do_unlink=True)
    ex = [carry(co, faces, x, out) for x in extra]
    s = Sheet(len(out), f)
    return s.smooth(out, 4, fixed=~s.rim), f, ex


def carry(co, faces, x, at):
    """an array x over a sheet's points read at places on (or near) it"""
    tris = np.array(triangles(faces))
    t = SC.tree_of(co, tris.tolist())
    out = np.zeros((len(at),) + np.shape(x)[1:])
    for i, p in enumerate(at):
        loc, _, k, _ = t.find_nearest(Vector(p))
        a, b, c = (co[j] for j in tris[k])
        q = np.array(loc)
        v0, v1, v2 = b - a, c - a, q - a
        d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
        den = max(1e-18, d00 * d11 - d01 * d01)
        v, w = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
        out[i] = (1 - v - w) * x[tris[k][0]] + v * x[tris[k][1]] + w * x[tris[k][2]]
    return out


def directions(n=48):
    k = np.arange(n) + 0.5
    z, ph = 1 - 2 * k / n, np.pi * (1 + 5 ** 0.5) * k
    r = np.sqrt(1 - z * z)
    return np.stack([r * np.cos(ph), r * np.sin(ph), z], 1)


def seen(co, nrm, trees, reach=0.6, n=64):
    """which points can be seen from anywhere outside past the covers: some ray off the point, on its outer side, that
    meets none of them"""
    D = directions(n)
    out = np.zeros(len(co), bool)
    for i, (p, m) in enumerate(zip(co, nrm)):
        q = Vector(p + m * 0.0008)
        for d in D[D @ m > 0.05]:
            if all(t.ray_cast(q, Vector(d), reach)[0] is None for t in trees):
                out[i] = True
                break
    return out


def grown(mask, co, faces, r):
    """a set of points grown over the surface by the distance r"""
    if not mask.any():
        return mask
    s = Sheet(len(co), [tuple(f) for f in faces])
    return s.rim_distance(co, mask) <= r


def clear_of(co, trees, gap, reach=0.03, rounds=1, held=None):
    """the solver's last millimetres: points nearer than gap to a closed solid (or inside it) set gap over it"""
    out, n = np.array(co), 0
    for _ in range(rounds):
        for t in trees:
            for i, p in enumerate(out):
                if held is not None and held[i]:
                    continue
                loc, nrm, _, d = t.find_nearest(Vector(p), reach)
                if loc is not None and (Vector(p) - loc).dot(nrm) < gap:
                    out[i] = loc + nrm * gap
                    n += 1
    return out, n


# ---------------------------------------------------------------- the figure's solids

class Figure:
    """the posed figure: its skin (body and head) as solids by part, its joints"""

    def __init__(self, arm, body, face, seat, shoes=None):
        self.arm, self.body, self.face = arm, body, face
        self.bones = {b.name: np.array(arm.matrix_world @ b.head) for b in arm.pose.bones}
        self.co = SC.posed_co(body)
        self.polys = SC.polys_of(body)
        self.dom = SC.dominant(body)
        self.seat = closed(seat[0], seat[1], 1e-5)
        s = self.seat[0]                                # its front edge, and its top where the figure sits
        t = SC.tree_of(*self.seat).ray_cast(Vector((0, -0.05, self.bones["pelvis"][2] + 0.05)), Vector((0, 0, -1)), 1.0)[0]
        self.seat_top = t.z
        self.seat_front = float(s[(np.abs(s[:, 2] - t.z) < 0.03) & (np.abs(s[:, 0]) < 0.4), 1].min())
        mats = [i for i, s in enumerate(face.material_slots) if s.material and s.material.name.startswith(("Skin_Head", "head_shader"))]
        self.face_co, self.face_polys = SC.posed_co(face), SC.polys_of(face, mats)
        self.arm_of = {s: SC.subtree(arm, "upperarm_" + s) for s in "lr"}
        self.hand_of = {s: SC.subtree(arm, "hand_" + s) for s in "lr"}
        self.shoes = closed(SC.posed_co(shoes), SC.polys_of(shoes)) if shoes else None
        self.feet = SC.subtree(arm, "foot_l") | SC.subtree(arm, "foot_r")

    def solid(self, test, head=False):
        co, polys = self.co, [p for p in self.polys if all(test(self.dom[i]) for i in p)]
        if head:
            polys = polys + [tuple(i + len(co) for i in p) for p in self.face_polys]
            co = np.vstack([co, self.face_co])
        return closed(co, polys)

    def lap(self, h=0.012):
        """a first stand-in for the clothes: the closed surface 14 mm over the trunk and the legs"""
        arms = self.arm_of["l"] | self.arm_of["r"]
        co, tris = self.solid(lambda b: b not in arms and b not in self.feet)
        g = Grid(co.min(0) - 0.08, co.max(0) + 0.08, h)
        return Garment(*g.quads(blur(g.closing(co, tris, 0.10), 3) - 0.014), None, None)

    def skin(self, without=(), h=0.005):
        """the whole skin, body and head, as one closed even surface (the head's mesh lies on the body's with a slit
        between: both in one level set, slits under 1.6 cm closed)"""
        co, tris = self.solid(lambda b: b not in without, head=True)
        if self.shoes is not None:
            tris = np.vstack([tris, self.shoes[1] + len(co)])
            co = np.vstack([co, self.shoes[0]])
        g = Grid(co.min(0) - 0.05, co.max(0) + 0.05, h)
        a = g.closing(co, tris, 0.008)
        p, q = g.quads(a)
        log("skin: %d points" % len(p))
        return p, np.vstack([q[:, :3], q[:, [0, 2, 3]]])

    def t_arm(self, side, x):
        """where points x project along an arm: 0 the shoulder, 1 the elbow, 2 the wrist"""
        a, b, c = (self.bones[k + side] for k in ("upperarm_", "lowerarm_", "hand_"))
        t1 = ((x - a) @ (b - a)) / ((b - a) @ (b - a))
        t2 = ((x - b) @ (c - b)) / ((c - b) @ (c - b))
        d1 = np.linalg.norm(x - (a + np.clip(t1, 0, 1)[..., None] * (b - a)), axis=-1)
        d2 = np.linalg.norm(x - (b + np.clip(t2, 0, 1)[..., None] * (c - b)), axis=-1)
        return np.where(d2 < d1, 1 + np.maximum(t2, 0), np.minimum(t1, 1)), np.minimum(d1, d2)


class Garment:
    def __init__(self, co, faces, start, pin):
        self.co, self.faces, self.start, self.pin = co, faces, start, pin


def triangles(faces):
    return [(f[0], f[i], f[i + 1]) for f in faces for i in range(1, len(f) - 1)]


def tunic(fig, neck, hem=0.115, sleeve=(1.05, 1.05), sleeve_gap=(0.010, 0.040), h=0.012, gaps=(0.012, 0.014, 0.022),
          pleats=(15, 0.020, 0.007), cloth=(1.10, 0.96, 0.95), friction=0.5, frames=100, bend=2.0, quality=8, press=10.0):
    """a tunic from the neck to the ankles in one piece. neck: (half width, drop in front, rise behind) of its opening
    round the neck; sleeve: its ends along the right and left arm (Figure.t_arm); gaps: how far it starts from the body
    at the chest, the lap and the hem (its fullness: the cloth that falls into folds); pleats: folds round the skirt
    and their depth at the hem. Returns (settled points, faces, start points, held, the skin it lies on)"""
    B = fig.bones
    arms = fig.arm_of["l"] | fig.arm_of["r"]
    legs = SC.subtree(fig.arm, "thigh_l") | SC.subtree(fig.arm, "thigh_r")
    trunk = fig.solid(lambda b: b not in arms and b not in fig.feet)
    leg = fig.solid(lambda b: b in legs and b not in fig.feet)
    lo = np.array([fig.co[:, 0].min(), fig.co[:, 1].min(), 0.0]) - (0.10, 0.10, 0.05)
    hi = np.array([fig.co[:, 0].max(), fig.co[:, 1].max(), B["neck_01"][2]]) + (0.10, 0.10, 0.16)
    g = Grid(lo, hi, h)
    X = g.axes()
    a = np.minimum(g.closing(trunk[0], trunk[1], 0.10), g.closing(leg[0], leg[1], 0.60))
    ankle = max(B["foot_l"][2], B["foot_r"][2]) + 0.03
    k = int(round(ankle / h)) - g.i0[2]                 # below the ankles the skirt goes straight on down
    a[:, :, :k] = a[:, :, k:k + 1]
    hip, knee = B["pelvis"][2], B["calf_l"][2]
    Z = X[..., 2]
    a -= gaps[0] + (gaps[1] - gaps[0]) * step(hip + 0.16, hip, Z) + (gaps[2] - gaps[1]) * step(knee, 0.1, Z)
    arm = np.full(a.shape, 1.0, np.float32)
    for s, end in zip("rl", sleeve):
        hand = fig.hand_of[s]
        c, q = fig.solid(lambda b: b in fig.arm_of[s] and b not in hand)
        t, _ = fig.t_arm(s, X)
        d = g.sdf(c, q, 0.07) - (sleeve_gap[0] + (sleeve_gap[1] - sleeve_gap[0]) * step(0.1, end, t))
        arm = np.minimum(arm, np.maximum(d, (t - end - 0.05) * 0.25))      # (ending just past the sleeve's end, cut below)
    solid = g.sdf(fig.seat[0], fig.seat[1], 0.10)       # the seat carved out, so no cloth starts inside it or round a rail
    co, faces = g.quads(np.maximum(blur(np.minimum(a, arm), 4), 0.008 - solid))
    ij = tuple(np.clip(np.round(co / h).astype(int) - g.i0, 0, g.n - 1).T)
    on_arm = arm[ij] < a[ij] + 0.004
    nk = B["neck_01"]
    notch = float(fig.co[(np.abs(fig.co[:, 0]) < 0.012) & (fig.co[:, 1] < nk[1]), 2].max())
    # the opening: an ellipse round the neck seen from above, its plane falling from the nape to under the throat
    w, drop, rise = neck
    y_f = nk[1] - 0.075
    plane = notch - drop + (nk[2] + rise - notch + drop) * np.clip((co[:, 1] - y_f) / (nk[1] + 0.055 - y_f), 0, 1)
    e = np.hypot((co[:, 0] - nk[0]) / w, (co[:, 1] - (nk[1] - 0.010)) / w) - 1
    f = np.maximum(e * w, plane - co[:, 2])
    f = np.where(co[:, 2] > nk[2] + 0.05, -0.01, f)
    f = np.minimum(f, co[:, 2] - hem)
    for s, end in zip("rl", sleeve):
        t, d = fig.t_arm(s, co)
        L = np.linalg.norm(B["lowerarm_" + s] - B["hand_" + s])
        f = np.where(on_arm & (t > 0.6) & (d < 0.16), np.minimum(f, (end - t) * L), f)
    co, faces = cut(co, faces, f)
    sh = Sheet(len(co), faces)
    ij = tuple(np.clip(np.round(co / h).astype(int) - g.i0, 0, g.n - 1).T)
    on_arm_c = arm[ij] < a[ij] + 0.004
    co = sh.smooth(co, 25, taubin=True)
    co = sh.smooth(co, 3)
    # the skirt's folds: gathered cloth, starting as shallow pleats that deepen to the hem; the solver settles them
    if pleats:
        cx, cy = (B["calf_l"] + B["calf_r"])[:2] / 2
        ang = np.arctan2(co[:, 0] - cx, -(co[:, 1] - cy))
        amp = pleats[1] * step(knee + 0.10, 0.15, co[:, 2])
        nrm = SC.vertex_normals(co, faces)
        side = np.sign(((co[:, :2] - (cx, cy)) * nrm[:, :2]).sum(1))[:, None]
        co = co + nrm * side * (amp * (np.sin(pleats[0] * ang + 0.7 * np.sin(3 * ang)) + 0.4))[:, None]
        # and over the chest and back soft folds that fall from the neck to the lap
        up = pleats[2] * step(hip, hip + 0.12, co[:, 2]) * step(nk[2] - 0.02, nk[2] - 0.14, co[:, 2]) * ~on_arm_c
        ang = np.arctan2(co[:, 0] - nk[0], -(co[:, 1] - 0.03))
        side = np.sign(((co[:, :2] - (nk[0], 0.03)) * nrm[:, :2]).sum(1))[:, None]
        co = co + nrm * side * (up * (np.sin(18 * ang + 0.9 * np.sin(2 * ang + 0.5)) + 0.5))[:, None]
        co = sh.smooth(co, 2)
    # out of the seat; where the figure sits on the cloth it is held flat between the two
    seat_t = SC.tree_of(*fig.seat)
    skin = fig.skin({b for s in "lr" for b in fig.hand_of[s]})
    skin_t = SC.tree_of(*skin)
    pin = np.zeros(len(co))
    for i, p in enumerate(co):
        ls, ns, _, ds = seat_t.find_nearest(Vector(p), 0.12)
        if ls is None:
            continue
        inside = SC._parity(seat_t, p)
        lb = skin_t.find_nearest(Vector(p), 0.09)
        if (inside or ds < 0.012) and lb[0] is not None and p[2] < hip and lb[1].z < -0.2:
            pin[i] = 1.0                                # sat on
            hit = seat_t.ray_cast(Vector((p[0], p[1], p[2] + 0.12)), Vector((0, 0, -1)), 0.3)
            if hit[0] is not None:
                co[i] = hit[0] + Vector((0, 0, 0.002))
        elif inside:
            co[i] = ls + ns * 0.004
    rim_neck = sh.rim & (co[:, 2] > nk[2] - 0.13) & (np.abs(co[:, 0]) < w + 0.03)
    dn = sh.rim_distance(co, rim_neck)
    # the opening lies on the skin: its edge drawn to 5 mm over it, fading over 4 cm
    pull = np.exp(-(dn / 0.025) ** 2)
    near = np.nonzero(pull > 0.02)[0]
    for _ in range(3):
        for i in near:
            loc, nrm, _, d = skin_t.find_nearest(Vector(co[i]), 0.10)
            if loc is not None:
                co[i] = co[i] * (1 - pull[i]) + np.array(loc + nrm * 0.005) * pull[i]
        co = sh.smooth(co, 6, fixed=pull < 0.02)
    pin = np.maximum(pin, np.where(dn < 0.010, 1.0, 0.0))
    co, n_in = clear_of(co, [skin_t, seat_t], 0.004, held=pin > 0.99)      # nothing starts inside what it falls on
    log("tunic: %d points started inside, lifted out" % n_in)
    log("tunic: %d points, %d faces, %d held (%d on the seat, %d at the neck); throat notch %.3f m" % (
        len(co), len(faces), (pin > 0.99).sum(), ((pin > 0.99) & (dn > 0.05)).sum(), (dn < 0.010).sum(), notch))
    # its rest shape a little shorter down the figure than the surface and wider across it: it hangs in tension, and the
    # spare width falls into folds along the fall
    rest = co * np.array(cloth)
    out = simulate("tunic", co, faces, rest, pin, [(skin[0], skin[1], 0.003, friction), (fig.seat[0], fig.seat[1], 0.002, friction)], frames=frames,
                   bend=bend, quality=quality, press=press)
    r = Garment(out, faces, co, pin)
    r.g, r.trunk, r.skin = g, a, skin
    return r

def mantle(fig, under, line, foot, sleeve_end=1.5, gap=0.012, h=0.012, folds=(9, 0.012), cloth=(1.0, 1.0, 1.0), friction=3.0,
           frames=100, bend=2.0, press=10.0, quality=8):
    """the toga or palla over the tunic: one cloth from the left shoulder, across the chest and under the right arm, over
    the lap to the shins, the left arm in it. under: the tunic (its settled points, faces, and the level set it began
    as); line: the upper edge in front and behind: (x at the shoulder's top, height at the right side, sag);
    foot: the height of its lower edge at the right and the left leg. Returns (points, faces, start, held)"""
    B = fig.bones
    g, a = under.g, under.trunk.copy()
    X = g.axes()
    hip, knee, nk, sh = B["pelvis"][2], B["calf_l"][2], B["neck_01"], B["upperarm_l"]
    # the left upper arm and the trunk are wrapped together, the forearm has the cloth round it alone
    c, q = fig.solid(lambda b: b in fig.arm_of["l"] and b not in fig.hand_of["l"])
    t, _ = fig.t_arm("l", X)
    d = g.sdf(c, q, 0.10)
    arm = d - 0.012 - 0.020 * step(0.2, sleeve_end, t)
    k = 0.05                                            # a wide fillet between arm and trunk: a hanging cloth bridges it
    s1 = a - 0.004
    m = np.clip(0.5 + 0.5 * (arm - s1) / k, 0, 1)
    both = arm * (1 - m) + s1 * m - k * m * (1 - m) * step(1.35, 0.9, t)
    arm = np.maximum(arm, (t - sleeve_end - 0.05) * 0.25)
    solid = g.sdf(fig.seat[0], fig.seat[1], 0.10)
    co, faces = g.quads(np.maximum(blur(np.minimum(np.where(t < 1.3, both, s1), arm), 4) - gap, 0.014 - solid))
    ij = tuple(np.clip(np.round(co / g.h).astype(int) - g.i0, 0, g.n - 1).T)
    on_arm = arm[ij] < s1[ij] - 0.004
    seat_top = fig.seat_top
    x, y, z = co.T
    tl, dl = fig.t_arm("l", co)
    # the upper edge: from beside the neck on the left shoulder down to under the right arm, hanging in a shallow curve
    x0, z1, sag = line
    xr = B["upperarm_r"][0] + 0.02
    u = np.clip((x0 - x) / (x0 - xr), 0, 1.3)
    zt = nk[2] + 0.03
    edge = zt + (z1 - zt) * u - sag * 4 * u * (1 - np.minimum(u, 1))
    f = np.where(x > x0, np.maximum((x - x0), edge - z), edge - z)
    f = np.minimum(f, np.hypot(x - nk[0], y - nk[1] + 0.01) - 0.075) if x0 < 0.08 else f
    # the lower edge: over the shins, slanting; open behind the legs; ending on the seat
    fr, fl = foot
    zl = fr + (fl - fr) * step(-0.16, 0.16, x)
    f = np.minimum(f, np.where(y < fig.seat_front, z - zl, z - seat_top - 0.015))
    back = (B["calf_l"][1] + B["foot_l"][1]) / 2 + 0.05
    f = np.minimum(f, np.where(z < seat_top + 0.02, back - y, 1.0))
    L = np.linalg.norm(B["lowerarm_l"] - B["hand_l"])
    f = np.where(on_arm & (tl > 0.6) & (dl < 0.12), np.minimum(np.maximum(f, 0.05), (sleeve_end - tl) * L), f)
    co, faces = cut(co, faces, f)
    S = Sheet(len(co), faces)
    co = S.smooth(co, 25, taubin=True)
    co = S.smooth(co, 5)
    ij = tuple(np.clip(np.round(co / g.h).astype(int) - g.i0, 0, g.n - 1).T)
    on_arm = arm[ij] < s1[ij] + 0.004
    nrm = SC.vertex_normals(co, faces)
    sgn = 1.0                                           # the level set's faces look outward
    # its folds: from the left shoulder fanning across the chest; round the legs down the skirt
    p0 = np.array([sh[0] - 0.03, sh[2] + 0.02])
    fan = np.arctan2(co[:, 0] - p0[0], p0[1] - co[:, 2])
    chest = step(hip + 0.05, hip + 0.15, co[:, 2]) * ~on_arm
    cx, cy = (B["calf_l"] + B["calf_r"])[:2] / 2
    ang = np.arctan2(co[:, 0] - cx, -(co[:, 1] - cy - 0.05))
    low = step(knee + 0.12, knee - 0.15, co[:, 2])
    dn = S.rim_distance(co)
    w = folds[1] * step(0.0, 0.04, dn) * chest * (np.sin(folds[0] * 2.2 * fan) + 0.3) + \
        folds[1] * 1.3 * low * (np.sin(folds[0] * 1.6 * ang + 0.8) + 0.3)
    co = S.smooth(co + sgn * nrm * w[:, None], 2)
    # over the tunic as it lies, out of the seat, nothing starting inside what it falls on
    skin_t, seat_t = SC.tree_of(*under.skin), SC.tree_of(*fig.seat)
    ut = SC.tree_of(under.co, under.faces)
    for _ in range(3):
        co, n1 = clear_of(co, [ut], 0.007, reach=0.05)
        co, n2 = clear_of(co, [skin_t, seat_t], 0.007, reach=0.05)
        co = S.smooth(co, 2)
    co, _ = clear_of(co, [ut, seat_t], 0.006, reach=0.05)
    log("mantle: %d points, %d faces; %d lifted over the tunic, %d off the skin or the seat" % (len(co), len(faces), n1, n2))
    # held where it is fastened: on the top of the left shoulder beside the neck
    top = np.array([x0 + 0.03, nk[1], nk[2]])
    pin = np.where((np.abs(co[:, 0] - top[0]) < 0.03) & (co[:, 2] > sh[2] + 0.02), 1.0, 0.0)
    out = simulate("mantle", co, faces, co * np.array(cloth), pin,
                   [(under.skin[0], under.skin[1], 0.003, friction), (fig.seat[0], fig.seat[1], 0.002, friction),
                    (under.co, triangles(under.faces), 0.004, friction)], frames=frames, bend=bend, quality=quality, press=press)
    return Garment(out, faces, co, pin)


def tucked(co, over, over_faces, gap=0.004, reach=0.02):
    """an inner cloth's points that came through the cloth over it set back gap under it (not round its edge)"""
    t = SC.tree_of(over, over_faces)
    rim = Sheet(len(over), over_faces).rim
    out, n = np.array(co), 0
    for i, p in enumerate(out):
        loc, nrm, k, d = t.find_nearest(Vector(p), reach)
        if loc is None or any(rim[v] for v in over_faces[k]):
            continue
        s = (Vector(p) - loc).dot(nrm)
        if s > -gap and abs(s) > 0.9 * d - 1e-5:
            out[i] = loc - nrm * gap
            n += 1
    return out, n


def spread(solids, r=0.05, h=0.006, back=0.0, rounds=4):
    """a cloth spread over solids [(points, triangles, how far over it)]: one even surface round them all, the hollows
    narrower than 2 r bridged, as a cloth hangs from a head to the shoulders; back: drawn in again by this much.
    Returns (points, triangles)"""
    lo = np.min([np.min(c, axis=0) for c, _, _ in solids], axis=0) - 2 * r
    hi = np.max([np.max(c, axis=0) for c, _, _ in solids], axis=0) + 2 * r
    g = Grid(lo, hi, h)
    a = np.min([g.sdf(c, np.asarray(t), 0.06) - over for c, t, over in solids], axis=0)
    p, q = g.quads(blur(g.closing(*g.quads(a), r), rounds), -back)
    return p, np.vstack([q[:, :3], q[:, [0, 2, 3]]])


def dressed(body, head, clothes):
    """the figure's outside as one closed surface (objects as posed): her skin, each open end filled, and the clothes on
    it, the steps between them narrower than 5 cm bridged. What the veil lies on. Returns (points, triangles)"""
    solids = [closed(SC.posed_co(o), SC.polys_of(o)) + (0.0,) for o in (body, head)]
    for o in clothes:                               # (thin shells: a little thicker, so that the level set holds them)
        solids.append((SC.posed_co(o), np.array(triangles(SC.polys_of(o))), 0.004))
    return spread(solids, r=0.025, h=0.005, back=0.004, rounds=1)


def follow(before, after, *garments):
    """the garments carried along as the arms went from one Figure to the next: every point moves as the skin it lies on
    (the hands left out), eased over the cloth. Keeps how far each point went in garment.moved, for `press`"""
    kd = kdtree.KDTree(len(before.co))
    for i, p in enumerate(before.co):
        kd.insert(Vector(p), i)
    kd.balance()
    D = after.co - before.co
    D[[b in before.hand_of["l"] or b in before.hand_of["r"] for b in before.dom]] = 0
    for g in garments:
        d = np.array([np.mean([D[i] for _, i, _ in kd.find_n(Vector(p), 8)], axis=0) for p in g.co])
        d = Sheet(len(g.co), g.faces).smooth(d, 25)
        g.co, g.moved = g.co + d, np.linalg.norm(d, axis=1)
        log("follow: %.1f mm at most" % (g.moved.max() * 1000))


def dented(co, faces, trees, gap):
    """the cloth under the hands pressed down out of them: a point in a hand, or less than gap under it, goes straight
    down to gap under the hand's lowest side there, its neighbours a little with it. (Never to the nearest side: that
    throws the cloth up round the wrist.) Returns the points and how many were in the way"""
    z, up = np.zeros(len(co)), Vector((0, 0, 1))
    for i, p in enumerate(co):
        for t in trees:
            hit = t.ray_cast(Vector(p) - up * 0.030, up, 0.030 + gap)[0]
            if hit is not None:
                z[i] = min(z[i], hit.z - gap - p[2])
    s = Sheet(len(co), faces)
    d = z
    for _ in range(3):
        d = np.minimum(z, s.smooth(d[:, None], 2)[:, 0])
    return co + d[:, None] * np.array((0, 0, 1.0)), int((z < -0.0005).sum())


def press(fig, tunic, over, hands, near=0.020, edge=0.045, frames=30):
    """the cloth under the hands settled again with them lying on it, and the sleeves on the arms that moved (`follow`):
    the tunic, then the toga or palla over it, each held where nothing moved and the hands are not near, on the body, the seat and what lies under it. hands: {side: (points, polygons)}.
    Both garments' points are changed"""
    hs = [closed(c, p) for c, p in hands.values()]
    trees = [SC.tree_of(*h) for h in hs]
    skin = fig.skin({b for s in "lr" for b in fig.hand_of[s]})
    skin_t = SC.tree_of(*skin)
    inner = [(skin_t, 0.003)]
    below = [(skin[0], skin[1], 0.001, 8.0), (fig.seat[0], fig.seat[1], 0.002, 8.0)]
    for g, gap in ((tunic, 0.0065), (over, 0.0025)):
        d = np.array([min(((t.find_nearest(Vector(p), near + edge)[3]) or 9.0) for t in trees) for p in g.co])
        pin = np.minimum(step(near, near + edge, d), step(0.008, 0.002, g.moved))
        if (pin < 1).any():
            co, still = g.co, g.moved < 0.002       # (what lies in the lap is not to be cleared of the arm over it)
            for t, x in inner:
                co, _ = clear_of(co, [t], x + 0.001, reach=0.03, held=still)
            co, n = dented(co, g.faces, trees, gap + 0.001)
            out = simulate("press", co, g.faces, g.co, pin, [(h[0], h[1], gap - 0.0005, 8.0) for h in hs] + below, frames=frames, bend=2.0,
                           press=10.0, gap=0.001)
            for t, x in inner:
                out, _ = clear_of(out, [t], x, reach=0.02, held=still)
            out, m = dented(out, g.faces, trees, gap)
            moved = np.linalg.norm(out - g.co, axis=1)
            log("press: %d points near the hands, %d were in them, %d after; moved %.1f mm at most" % ((pin < 1).sum(), n, m, moved.max() * 1000))
            g.co = out
        below = [(g.co, triangles(g.faces), 0.0015, 8.0)] + below
        inner = [(skin_t, 0.006), (SC.tree_of(g.co, g.faces), 0.003)]
    tunic.co, n = tucked(tunic.co, over.co, over.faces)
    # and none of that into the skin: there it is the outer cloth that gives way
    tunic.co, m = clear_of(tunic.co, [skin_t], 0.002, reach=0.02)
    over.co, k = clear_of(over.co, [skin_t], 0.0055, reach=0.02)
    log("press: %d points of the tunic set back under the toga or palla, %d and %d lifted off the skin again" % (n, m, k))

"""Geometry shared by the seated figures' steps (blender/box_figures.py `seated`, calm_hands.py, seated_drape.py):
signed distances to what a hand can rest on (Surfaces: closed solids, and open sheets whose outer side faces away from
the trunk), two-bone IK for an arm that reaches, the hold that keeps a hand where it rests through the whole idle (each
frame the arm is set again to the same wrist and the hand to the same turn, as the idle's own arm motion would slide
it), and the inverse of a mesh's skinning, which carries what was settled on the posed figure back to the rest pose.
"""
import math
import time

import bpy
import os
import numpy as np
from mathutils import Matrix, Quaternion, Vector, kdtree
from mathutils.bvhtree import BVHTree

FINGERS = ("index", "middle", "ring", "pinky")
# a relaxed finger's curl at its three joints (degrees) where nothing is under it to rest on


def log(m):
    print("[seat_contact] " + m, flush=True)


def subtree(arm, root):
    out, todo = set(), [arm.data.bones[root]]
    while todo:
        b = todo.pop()
        out.add(b.name)
        todo += list(b.children)
    return out


def dominant(o):
    names = {g.index: g.name for g in o.vertex_groups}
    out = []
    for v in o.data.vertices:
        best = max(v.groups, key=lambda g: g.weight, default=None)
        out.append(names[best.group] if best else "")
    return out


def posed_co(o):
    """world positions of o's vertices as posed now"""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get("co", co)
    ev.to_mesh_clear()
    m = o.matrix_world
    return co.reshape(n, 3) @ np.array(m.to_3x3()).T + np.array(m.translation)


def tree_of(co, polys):
    return BVHTree.FromPolygons([tuple(p) for p in co], polys)


def polys_of(o, mats=None):
    if mats is None:
        return [tuple(p.vertices) for p in o.data.polygons]
    return [tuple(p.vertices) for p in o.data.polygons if p.material_index in mats]


def face_sides(co, polys, core_tree):
    """+1 / -1 per polygon: its normal turned to face away from the trunk"""
    s = np.ones(len(polys))
    for k, poly in enumerate(polys):
        a, b, c = co[poly[0]], co[poly[1]], co[poly[2]]
        n = np.cross(b - a, c - a)
        ctr = co[list(poly)].mean(axis=0)
        loc = core_tree.find_nearest(Vector(ctr))[0]
        if loc is not None and np.dot(n, ctr - np.array(loc)) < 0:
            s[k] = -1.0
    return s


def _parity(tree, p, d=Vector((0.31, 0.47, 0.83)).normalized()):
    """p inside the closed surface: an odd number of crossings along a ray"""
    q, n = Vector(p), 0
    for _ in range(50):
        loc = tree.ray_cast(q, d, 5.0)[0]
        if loc is None:
            break
        n += 1
        q = loc + d * 1e-5
    return n % 2 == 1


class Surfaces:
    """what a hand may rest on: closed convex solids (nearest-face sign is exact outside a convex solid) and open
    sheets (their outer side away from the trunk; a point counts only where it lies straight over the sheet)"""

    def __init__(self):
        self.solids, self.sheets, self.heights = [], [], []

    def solid(self, co, polys):
        self.solids.append(tree_of(co, polys))

    def sheet(self, co, polys, core_tree, keep=None):
        """keep: a test of a polygon's centre (only those kept are a surface)"""
        if keep is not None:
            n0 = len(polys)
            polys = [p for p in polys if keep(co[list(p)].mean(axis=0))]
            log("surface: %d of %d polygons kept" % (len(polys), n0))
        self.sheets.append((tree_of(co, polys), face_sides(co, polys, core_tree)))

    def height(self, co, polys, core_tree, keep=None, top=1.5):
        """a lap: the top of the clothes on it, as seen from above (their faces that look up, away from the trunk);
        a point's distance is its height over it"""
        sides = face_sides(co, polys, core_tree)
        up = []
        for k, p in enumerate(polys):
            a, b, c = co[p[0]], co[p[1]], co[p[2]]
            n = np.cross(b - a, c - a) * sides[k]
            ctr = co[list(p)].mean(axis=0)
            if n[2] > 0.2 * np.linalg.norm(n) and (keep is None or keep(ctr)):
                up.append(p)
        log("lap surface: %d of %d polygons look up" % (len(up), len(polys)))
        self.heights.append((tree_of(co, up), top))

    def sd(self, p, reach=0.04):
        p = Vector(p)
        best = reach
        for t, top in self.heights:
            loc = t.ray_cast(Vector((p.x, p.y, top)), Vector((0, 0, -1)), 3.0)[0]
            if loc is not None:
                best = min(best, p.z - loc.z)
        for t in self.solids:
            loc, nrm, _, d = t.find_nearest(p, reach)
            if loc is not None:
                # inside by the nearest face's normal: checked by a ray's crossings (by an edge the nearest face's
                # normal can point either way)
                inside = (p - loc).dot(nrm) < 0 and _parity(t, p)
                best = min(best, -d if inside else d)
        for t, sides in self.sheets:
            loc, nrm, i, d = t.find_nearest(p, reach)
            if loc is None:
                continue
            s = (p - loc).dot(nrm) * sides[i]
            if d > 1e-5 and abs(s) < 0.9 * d:
                continue
            best = min(best, s)
        return best

    def min_sd(self, pts, reach=0.04):
        return min((self.sd(p, reach) for p in pts), default=reach)

    def down(self, p, n, reach=0.3):
        """the first surface along direction n from p (a sheet hit from its outer side, or a solid): (point, normal)"""
        best = None
        for t in self.solids:
            loc, nrm, _, d = t.ray_cast(Vector(p), Vector(n), reach)
            if loc is not None and (best is None or d < best[2]):
                best = (loc, nrm, d)
        for t, sides in self.sheets:
            loc, nrm, i, d = t.ray_cast(Vector(p), Vector(n), reach)
            if loc is not None and (best is None or d < best[2]):
                best = (loc, nrm * sides[i], d)
        for t, top in self.heights:
            loc, nrm, i, d = t.ray_cast(Vector(p), Vector(n), reach)
            if loc is not None and (best is None or d < best[2]):
                best = (loc, nrm if nrm.z > 0 else -nrm, d)
        return best


# ---------------------------------------------------------------- the arm and the hand

def update():
    bpy.context.view_layer.update()


def world(arm, pb):
    return arm.matrix_world @ pb.matrix


def set_world(arm, pb, m):
    pb.matrix = arm.matrix_world.inverted() @ m


def rotate_about(arm, pb, axis, angle, centre):
    """pb (and so its children) turned in world space by angle about axis through centre"""
    r = Matrix.Translation(centre) @ Matrix.Rotation(angle, 4, Vector(axis)) @ Matrix.Translation(-Vector(centre))
    set_world(arm, pb, r @ world(arm, pb))


def two_bone(arm, side, target, hint):
    """upper and lower arm turned so the wrist (the hand bone's head) is at target, the elbow out towards hint"""
    up, lo, hand = (arm.pose.bones["%s_%s" % (k, side)] for k in ("upperarm", "lowerarm", "hand"))
    mw = arm.matrix_world
    S, E0, W0 = (mw @ b.head for b in (up, lo, hand))
    T = Vector(target)
    L1, L2 = (E0 - S).length, (W0 - E0).length
    d = min((T - S).length, L1 + L2 - 1e-4)
    u = (T - S).normalized()
    a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
    hgt = math.sqrt(max(0.0, L1 * L1 - a * a))
    v = (Vector(hint) - u * Vector(hint).dot(u)).normalized()
    E = S + u * a + v * hgt
    r1 = (E0 - S).rotation_difference(E - S).to_matrix().to_4x4()
    set_world(arm, up, Matrix.Translation(S) @ r1 @ Matrix.Translation(-S) @ world(arm, up))
    update()
    E1, W1 = mw @ lo.head, mw @ hand.head
    r2 = (W1 - E1).rotation_difference(T - E1).to_matrix().to_4x4()
    set_world(arm, lo, Matrix.Translation(E1) @ r2 @ Matrix.Translation(-E1) @ world(arm, lo))
    update()
    return (mw @ hand.head - T).length


class Hand:
    """one hand of a posed figure: its bones, its vertices by part (palm, each finger's segments, the thumb's)"""

    def __init__(self, arm, body, side, dom):
        self.arm, self.body, self.side = arm, body, side
        b = lambda n: arm.pose.bones["%s_%s" % (n, side)]
        self.pb = b
        hand_set = subtree(arm, "hand_" + side)
        self.bones = hand_set
        fingers = {}
        for f in FINGERS + ("thumb",):
            fingers[f] = [subtree(arm, "%s_0%d_%s" % (f, j, side)) for j in (1, 2, 3)]
        self.fingers = fingers
        in_finger = set().union(*[s[0] for s in fingers.values()])
        self.palm = np.array([i for i, g in enumerate(dom) if g in hand_set and g not in in_finger])
        self.seg = {f: [np.array([i for i, g in enumerate(dom) if g in s]) for s in segs] for f, segs in fingers.items()}
        self.all = np.array([i for i, g in enumerate(dom) if g in hand_set])
        tw = [arm.pose.bones.get("lowerarm_twist_0%d_%s" % (k, side)) for k in (1, 2)]
        self.twists = [t for t in tw if t is not None]

    def frame(self):
        """world (wrist, finger axis a, side axis s from the little finger to the index, palm normal n)"""
        arm, b = self.arm, self.pb
        mw = arm.matrix_world
        W = mw @ b("hand").head
        Ki, Kp, Km = (mw @ b(n).head for n in ("index_01", "pinky_01", "middle_01"))
        a = (Km - W).normalized()
        s = (Ki - Kp)
        s = (s - a * s.dot(a)).normalized()
        n = a.cross(s)
        tip = mw @ b("middle_03").head
        th = mw @ b("thumb_02").head
        if (tip - Km).dot(n) + 0.5 * (th - W).dot(n) < 0:
            n = -n
        return W, a, s, n

    def turn_to(self, a_t, n_t):
        """the hand's rotation (world) that brings its finger axis to a_t and its palm normal to n_t"""
        W, a, s, n = self.frame()
        a_t = Vector(a_t).normalized()
        n_t = Vector(n_t)
        n_t = (n_t - a_t * n_t.dot(a_t)).normalized()
        sgn = 1.0 if s.dot(n.cross(a)) > 0 else -1.0
        s_t = n_t.cross(a_t) * sgn
        F0 = Matrix((a, s, n)).transposed()
        F1 = Matrix((a_t, s_t, n_t)).transposed()
        return F1 @ F0.transposed()

    def place(self, W, R, hint):
        """wrist at W by IK, then the hand turned by R (world) about the wrist"""
        two_bone(self.arm, self.side, W, hint)
        hb = self.pb("hand")
        m = world(self.arm, hb)
        rot = (R @ m.to_3x3()).normalized()
        set_world(self.arm, hb, Matrix.Translation(W) @ rot.to_4x4())
        update()

    def hold(self, W, Rw, hint, rest_rel):
        """the hand at W turned to Rw (world), its forearm's twist bones sharing the turn; rest_rel: the hand's rotation
        relative to the lower arm at rest"""
        arm = self.arm
        two_bone(arm, self.side, W, hint)
        lo, hb = self.pb("lowerarm"), self.pb("hand")
        set_world(arm, hb, Matrix.Translation(W) @ Rw.to_4x4())
        for t in self.twists:
            t.matrix_basis = Matrix()
        update()
        if self.twists:
            mlo = world(arm, lo).to_3x3().normalized()
            follow = mlo @ rest_rel
            delta = (Rw @ follow.inverted()).to_quaternion()
            u = (Vector(W) - arm.matrix_world @ lo.head).normalized()
            q = Vector((delta.x, delta.y, delta.z))
            tau = 2.0 * math.atan2(q.dot(u), delta.w)
            tau = (tau + math.pi) % (2 * math.pi) - math.pi
            for t in self.twists:
                k = 1.0 - (Vector(W) - arm.matrix_world @ t.head).length / max(1e-4, (Vector(W) - arm.matrix_world @ lo.head).length)
                rotate_about(arm, t, u, tau * max(0.0, min(1.0, k)), arm.matrix_world @ t.head)
            update()


def rest_relation(arm, side):
    """the hand's rotation relative to its lower arm in the rest pose"""
    bl, bh = arm.data.bones["lowerarm_" + side], arm.data.bones["hand_" + side]
    return bl.matrix_local.to_3x3().inverted() @ bh.matrix_local.to_3x3()


# ---------------------------------------------------------------- clothes settled on the posed figure

def deform_matrices(arm):
    """{bone: 4x4 world deform matrix} of the current pose"""
    mw = arm.matrix_world
    mwi = mw.inverted()
    return {pb.name: np.array(mw @ pb.matrix @ arm.data.bones[pb.name].matrix_local.inverted() @ mwi) for pb in arm.pose.bones}


def skin_matrices(o, mats, idx):
    """the blended skinning matrix of each vertex in idx (as the armature modifier blends them: normalised weights)"""
    names = {g.index: g.name for g in o.vertex_groups}
    out = np.zeros((len(idx), 4, 4))
    for k, i in enumerate(idx):
        tot, M = 0.0, np.zeros((4, 4))
        for g in o.data.vertices[int(i)].groups:
            nm = names[g.group]
            if nm in mats and g.weight > 0:
                M += g.weight * mats[nm]
                tot += g.weight
        out[k] = M / tot if tot > 0 else np.eye(4)
    return out


def unpose(o, arm, idx, posed):
    """rest positions (o's local space) whose skinning in the current pose gives the world points posed"""
    mats = deform_matrices(arm)
    M = skin_matrices(o, mats, idx)
    ow = np.array(o.matrix_world)
    owi = np.linalg.inv(ow)
    out = np.zeros((len(idx), 3))
    for k in range(len(idx)):
        # posed_world = ow @ M_obj ... the modifier works in object space: p_obj' = (owi M ow) p_obj
        Mo = owi @ M[k] @ ow
        p = owi @ np.append(posed[k], 1.0)
        out[k] = (np.linalg.inv(Mo) @ p)[:3]
    return out


def vertex_normals(co, polys):
    n = np.zeros_like(co)
    for poly in polys:
        a, b, c = co[poly[0]], co[poly[1]], co[poly[2]]
        fn = np.cross(b - a, c - a)
        for v in poly:
            n[v] += fn
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]

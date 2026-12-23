"""The seated figures' hands at rest on what they touch, and their clothes settled round the posed figure
(blender/box_figures.py `seated`).

The hands. The arms that reach are set by two-bone IK; the hand is then turned so its palm faces the surface it rests
on (the chair's arm rail, the lap), moved so the palm lies 2-5 mm over it, and each finger is curled joint by joint, as
a relaxed finger falls, until it nearly touches (draping over the rail's end, round the thigh), never into it: every
hand vertex is tested by signed distance against the surfaces (BVH trees: closed solids, and open sheets whose outer
side faces away from the trunk). The pose found at the idle's first frame is then held through the whole loop: each
frame the arm is set again by IK to the same wrist and the hand to the same turn, so the hands stay where they rest
while the body breathes (the idle's own arm motion would slide them over the rail).

The clothes. With the figure posed, the garments where they meet the hands, the chair and the body's posed arms are
settled again by Blender's cloth solver (the rest kept where it was, pinned with a soft edge), colliding with the posed
body and hands, the seat and each other (self collision: the layers stay in order); first lifted out of anything they
were inside, and pushed back out of the skin and the seat after. The settled cloth is carried back to the rest pose by
inverting each vertex's skinning, so the game's skinned mesh, posed by the idle, lies as settled.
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
RELAXED, THUMB_RELAXED = (20, 25, 15), (10, 15, 10)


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


def curl_fingers(hand, surf, clearance, limits=((-20, 80), (-15, 70), (-10, 50)), thumb_limits=((-25, 40), (-20, 50), (-15, 50))):
    """each finger curled at its three joints in turn, as far as it falls before nearly touching (clearance): the
    angle swept from the low limit up, kept at the last angle whose segments stay clearance clear of every surface"""
    arm, body = hand.arm, hand.body
    W, a, s, n = hand.frame()
    report = {}
    for f in FINGERS + ("thumb",):
        segs = hand.seg[f]
        if f == "thumb":
            th0, th1 = (arm.matrix_world @ hand.pb("thumb_0%d" % k).head for k in (1, 3))
            ax = n.cross((th1 - th0).normalized()).normalized()
        else:
            ax = s
        lims = thumb_limits if f == "thumb" else limits
        angles = []
        for j in range(3):
            pb = hand.pb("%s_0%d" % (f, j + 1))
            base = pb.matrix_basis.copy()
            centre = arm.matrix_world @ pb.head
            idx = np.concatenate([segs[k] for k in range(j, 3) if len(segs[k])]) if any(len(segs[k]) for k in range(j, 3)) else np.array([], int)
            if not len(idx):
                angles.append(0.0)
                continue
            # which way curls: the fingertip towards the palm side
            tip0 = arm.matrix_world @ hand.pb("%s_03" % f).tail
            rotate_about(arm, pb, ax, 0.1, centre)
            update()
            tip1 = arm.matrix_world @ hand.pb("%s_03" % f).tail
            sign = 1.0 if (tip1 - tip0).dot(n) > 0 else -1.0
            pb.matrix_basis = base
            update()

            def clear_at(deg):
                pb.matrix_basis = base
                update()
                rotate_about(arm, pb, ax, sign * math.radians(deg), centre)
                update()
                co = posed_co(body)[idx]
                return surf.min_sd(co, reach=0.10)
            lo, hi = lims[j]
            relaxed = (THUMB_RELAXED if f == "thumb" else RELAXED)[j]
            best, prev_ok = None, None
            for deg in range(int(lo), int(hi) + 1, 5):
                c = clear_at(deg)
                if c >= clearance:
                    best = deg
                    prev_ok = True
                    if c >= 0.0999 and deg >= relaxed:     # nothing under it: a relaxed finger hangs, half curled
                        break
                elif prev_ok:
                    break
            if best is None:                                  # never clear: the angle that clears it most
                best = max(range(int(lo), int(hi) + 1, 5), key=clear_at)
            else:                                           # refined to a degree
                for deg in range(best + 1, min(best + 5, int(hi)) + 1):
                    if clear_at(deg) >= clearance:
                        best = deg
                    else:
                        break
            pb.matrix_basis = base
            update()
            rotate_about(arm, pb, ax, sign * math.radians(best), centre)
            update()
            angles.append(best)
        co = posed_co(body)
        allf = np.concatenate([x for x in segs if len(x)])
        if f == "thumb" and surf.min_sd(co[allf]) < clearance:     # still touching: the thumb lifted off sideways
            pb = hand.pb("thumb_01")
            base = pb.matrix_basis.copy()
            centre = arm.matrix_world @ pb.head
            W2, a2, s2, n2 = hand.frame()
            best = None                             # about the hand's forward axis or its normal, the least turn
            for axn, axis in (("roll", a2), ("spread", n2)):
                for sgn in (1.0, -1.0):
                    for deg in range(5, 55, 5):
                        pb.matrix_basis = base
                        update()
                        rotate_about(arm, pb, axis, sgn * math.radians(deg), centre)
                        update()
                        if surf.min_sd(posed_co(body)[allf]) >= clearance:
                            if best is None or deg < best[0]:
                                best = (deg, axn, axis, sgn)
                            break
            pb.matrix_basis = base
            update()
            if best:
                rotate_about(arm, pb, best[2], best[3] * math.radians(best[0]), centre)
                update()
                angles.append("%s %+d" % (best[1], best[3] * best[0]))
            co = posed_co(body)
        report[f] = (angles, round(float(surf.min_sd(co[allf])) * 1000, 1))
    log("hand_%s fingers (curl degrees at the three joints, clearance mm): %s" % (hand.side, report))
    return report


# relaxed fingers: flexion (degrees) at the three joints, graded from the index to the little finger (the little
# finger the most curled), and their spread from the middle finger, as in a hand at rest (the seated statues'
# hands, photographs of relaxed hands); the thumb's curl at its three joints
RELAX_LAP = {"index": (12, 22, 14), "middle": (16, 26, 16), "ring": (20, 30, 18), "pinky": (25, 36, 22)}
RELAX_GRIP = {"index": (25, 40, 22), "middle": (30, 44, 24), "ring": (34, 48, 26), "pinky": (38, 52, 28)}
RELAX_SPREAD = {"index": 5.0, "ring": 4.0, "pinky": 10.0}
THUMB_LAP, THUMB_GRIP = (8, 12, 10), (5, 15, 15)


def relax_fingers(hand, surf, flex, thumb_flex, clearance, touch=0.004, extra=30):
    """the fingers from straight (no joint bent back) to a relaxed hand: each brought to a natural spread from the
    middle finger, then curled joint by joint towards flex (stopping clearance clear of every surface), then curled
    a little further, all three joints together, until it rests (touch over a surface) or extra degrees are used;
    the thumb the same with thumb_flex. Returns {finger: (degrees at the joints, clearance mm)}"""
    arm, body = hand.arm, hand.body
    W, a, s, n = hand.frame()
    mw = arm.matrix_world
    for f in FINGERS:                               # straight first: each joint unbent in the curl's plane (the
        pbs = [hand.pb("%s_0%d" % (f, j + 1)) for j in range(3)]     # thumb kept as the idle has it)
        ref = a
        for j, pb in enumerate(pbs):
            d = ((mw @ pbs[j + 1].head) if j < 2 else (mw @ pb.tail)) - mw @ pb.head
            d = (d - s * d.dot(s)).normalized()
            r = (ref - s * ref.dot(s)).normalized()
            ang = math.atan2(r.cross(d).dot(s), r.dot(d))
            rotate_about(arm, pb, s, -ang, mw @ pb.head)
            update()
            ref = ((mw @ pbs[j + 1].head) if j < 2 else (mw @ pb.tail)) - mw @ pb.head

    def flat(v):
        v = Vector(v) - n * Vector(v).dot(n)
        return v.normalized()
    dm = flat(mw @ hand.pb("middle_02").head - mw @ hand.pb("middle_01").head)
    for f, want in RELAX_SPREAD.items():            # the spread
        pb = hand.pb("%s_01" % f)
        df = flat(mw @ hand.pb("%s_02" % f).head - mw @ pb.head)
        ang = math.atan2(dm.cross(df).dot(n), dm.dot(df))
        sgn = 1.0 if ang >= 0 else -1.0
        rotate_about(arm, pb, n, sgn * math.radians(want) - ang, mw @ pb.head)
        update()
    report = {}
    log("hand_%s frame: wrist %s a %s s %s n %s" % (hand.side, tuple(round(x, 3) for x in W), tuple(round(x, 2) for x in a),
                                                    tuple(round(x, 2) for x in s), tuple(round(x, 2) for x in n)))
    for f in FINGERS + ("thumb",):
        segs = hand.seg[f]
        allf = np.concatenate([x for x in segs if len(x)])
        if f == "thumb":
            th0, th1 = (mw @ hand.pb("thumb_0%d" % k).head for k in (1, 3))
            ax = n.cross((th1 - th0).normalized()).normalized()
            goal = thumb_flex
        else:
            ax = s
            goal = flex[f]
        pbs = [hand.pb("%s_0%d" % (f, j + 1)) for j in range(3)]
        signs = []
        for j, pb in enumerate(pbs):                # which way curls: the fingertip towards the palm side
            base = pb.matrix_basis.copy()
            tip0 = mw @ pbs[2].tail
            rotate_about(arm, pb, ax, 0.1, mw @ pb.head)
            update()
            signs.append(1.0 if ((mw @ pbs[2].tail) - tip0).dot(n) > 0 else -1.0)
            pb.matrix_basis = base
            update()
        got = [0, 0, 0]

        def turn(j, deg):
            rotate_about(arm, pbs[j], ax, signs[j] * math.radians(deg), mw @ pbs[j].head)
            update()

        def clear():
            return surf.min_sd(posed_co(body)[allf], reach=0.10)
        if clear() < clearance:                     # straight, it is already in what it lies on: lifted off
            if f == "thumb":                        # the thumb: turned aside, the least turn
                base = pbs[0].matrix_basis.copy()
                best = None
                for axis in (a, n, -a, -n, ax, -ax):
                    for deg in range(4, 72, 4):
                        pbs[0].matrix_basis = base
                        update()
                        rotate_about(arm, pbs[0], axis, math.radians(deg), mw @ pbs[0].head)
                        update()
                        if clear() >= clearance:
                            if best is None or deg < best[0]:
                                best = (deg, axis)
                            break
                pbs[0].matrix_basis = base
                update()
                if best:
                    rotate_about(arm, pbs[0], best[1], math.radians(best[0]), mw @ pbs[0].head)
                    update()
                log("hand_%s thumb: %s" % (hand.side, "turned %d deg aside" % best[0] if best else "found no turn clear"))
            else:                                   # a finger: a little back at its knuckle (12 degrees at most)
                for _ in range(6):
                    turn(0, -2)
                    got[0] -= 2
                    if clear() >= clearance:
                        break
        for j in range(3):                          # towards the relaxed curl, joint by joint, never into a surface
            for _ in range(0, goal[j], 2):
                turn(j, 2)
                if clear() < clearance:
                    turn(j, -2)
                    break
                got[j] += 2
        c = clear()
        used = 0
        while touch < c < 0.06 and used < extra and sum(got) < 150:    # and on until it rests on what is under it
            # (not one hanging free, nor curled past 150 degrees in all: a hook)
            for j, w in enumerate((1.0, 1.0, 0.7)):
                turn(j, 2 * w)
            c2 = clear()
            if c2 < clearance:
                for j, w in enumerate((1.0, 1.0, 0.7)):
                    turn(j, -2 * w)
                break
            used += 2
            got = [g + 2 * w for g, w in zip(got, (1.0, 1.0, 0.7))]
            c = c2
        if f == "thumb" and clear() < clearance:
            cc = posed_co(body)[allf]
            ds = [surf.sd(q, 0.10) for q in cc]
            k = int(np.argmin(ds))
            log("hand_%s thumb: worst at %s (%.1f mm)" % (hand.side, tuple(round(float(x), 3) for x in cc[k]), ds[k] * 1000))
        report[f] = ([round(g) for g in got], round(float(clear()) * 1000, 1),
                     tuple(round(x, 3) for x in (mw @ pbs[0].head)), tuple(round(x, 3) for x in (mw @ pbs[2].tail)))
    log("hand_%s fingers relaxed (curl degrees at the three joints, clearance mm): %s" % (hand.side, report))
    return report


def rest_hand(hand, surf, palm_at, a_t, n_t, hint, palm_clear, finger_clear, iters=6, roll=False, curl=None, relax=None,
              roll_range=30, knuckles_at=None):
    """the hand turned to (a_t, n_t) (and rolled about its fingers, roll, so the thumb's side rests clear too), its
    palm's centre over palm_at, lowered until the palm is palm_clear over the surfaces, its fingers curled down to
    finger_clear"""
    arm, body = hand.arm, hand.body
    hb = hand.pb("hand")
    H0 = world(arm, hb).to_3x3().normalized()
    W0, a, s, n = hand.frame()
    R = hand.turn_to(a_t, n_t)
    co = posed_co(body)
    pc = Vector(co[hand.palm].mean(axis=0)) - W0           # the palm's centre from the wrist, before the turn
    kc0 = arm.matrix_world @ hand.pb("middle_01").head - W0    # and the knuckles
    n_t = Vector(n_t).normalized()

    def put(W, Hw):
        two_bone(arm, hand.side, W, hint)
        set_world(arm, hb, Matrix.Translation(W) @ Hw.to_4x4())
        update()
    Hw = R @ H0
    if roll:
        thumb = np.concatenate([x for x in hand.seg["thumb"] if len(x)])
        pinky = np.concatenate([x for x in hand.seg["pinky"] if len(x)])
        best = None
        for deg in range(-roll_range, roll_range + 1, 5):     # level across the hand: thumb and little finger clear
            Rr = Matrix.Rotation(math.radians(deg), 3, (R @ a).normalized()) @ R
            put(Vector(palm_at) - Rr @ pc - n_t * 0.01, Rr @ H0)
            c = posed_co(body)
            gap_t = min(surf.min_sd(c[thumb], 0.10), surf.min_sd(c[pinky], 0.10)) - surf.min_sd(c[hand.palm], 0.10)
            if best is None or gap_t > best[0] + 1e-4:
                best = (gap_t, deg, Rr)
        log("hand_%s: rolled %d deg (thumb and little finger %.1f mm over the palm's level)" % (hand.side, best[1], best[0] * 1000))
        R = best[2]
        Hw = R @ H0
    if knuckles_at is not None:                     # along the hand, its knuckles (the middle finger's) over this point
        at = Vector(a_t).normalized()
        shift = (Vector(knuckles_at) - (Vector(palm_at) + R @ (kc0 - pc))).dot(at)
        palm_at = Vector(palm_at) + at * shift
    W = Vector(palm_at) - R @ pc - n_t * 0.03                # start 3 cm off, then down
    for it in range(iters):
        put(W, Hw)
        c = surf.min_sd(posed_co(body)[hand.palm], reach=0.08)
        if abs(c - palm_clear) < 0.0005:
            break
        W = W + n_t * (c - palm_clear)
    put(W, Hw)
    co = posed_co(body)
    log("hand_%s: palm %.1f mm over the surface (wanted %.1f), wrist %s" % (hand.side, surf.min_sd(co[hand.palm], 0.08) * 1000,
                                                                    palm_clear * 1000, tuple(round(x, 3) for x in W)))
    if relax:
        relax_fingers(hand, surf, relax[0], relax[1], finger_clear)
    else:
        curl_fingers(hand, surf, finger_clear, **({"limits": curl} if curl else {}))
    co = posed_co(body)
    worst = surf.min_sd(co[hand.all], reach=0.08)
    log("hand_%s: every hand vertex at least %.1f mm from the surfaces" % (hand.side, worst * 1000))
    return W, world(arm, hb).to_3x3().normalized()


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


def region(co, groups, edge):
    """weights 1 within the radius of any seed of a group [(seeds, radius)], falling to 0 over edge beyond"""
    w = np.zeros(len(co))
    for seeds, radius in groups:
        if not len(seeds):
            continue
        kd = kdtree.KDTree(len(seeds))
        for i, p in enumerate(seeds):
            kd.insert(Vector(p), i)
        kd.balance()
        for i, p in enumerate(co):
            _, _, d = kd.find(Vector(p))
            w[i] = max(w[i], 1.0 if d <= radius else max(0.0, 1.0 - (d - radius) / edge))
    return w


def lift_out(co, trees, gap, reach=0.05, skip=None):
    """points inside a closed surface (the skin, a solid: normals out) moved out to gap over it"""
    out = co.copy()
    n = 0
    for i, p in enumerate(out):
        if skip is not None and skip[i]:
            continue
        for t in trees:
            loc, nrm, _, d = t.find_nearest(Vector(p), reach)
            if loc is None:
                continue
            s = (Vector(p) - loc).dot(nrm)
            if s < gap:
                out[i] = np.array(loc + nrm * gap)
                p = out[i]
                n += 1
    return out, n


def vertex_normals(co, polys):
    n = np.zeros_like(co)
    for poly in polys:
        a, b, c = co[poly[0]], co[poly[1]], co[poly[2]]
        fn = np.cross(b - a, c - a)
        for v in poly:
            n[v] += fn
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def _collider(co, polys, lo, hi, thick=0.001):
    """a collision object of the polygons of (co, polys) with a point inside the box lo..hi"""
    co = np.asarray(co)
    inside = np.all((co >= lo) & (co <= hi), axis=1)
    ps = [q for q in polys if any(inside[v] for v in q)]
    if not ps:
        return None
    used = sorted({v for q in ps for v in q})
    rm = {v: k for k, v in enumerate(used)}
    me = bpy.data.meshes.new("_col")
    me.from_pydata([tuple(co[v]) for v in used], [], [tuple(rm[v] for v in q) for q in ps])
    me.update()
    ob = bpy.data.objects.new("_col", me)
    bpy.context.scene.collection.objects.link(ob)
    ob.modifiers.new("Collision", "COLLISION")
    ob.collision.thickness_outer = thick
    ob.collision.thickness_inner = 0.01
    ob.collision.damping = 1.0
    ob.collision.cloth_friction = 15.0
    return ob


def shell_sheet(o, co, free, core_tree):
    """A garment as built is a thin closed shell (a sheet given thickness: two sides joined at the rims). Its points
    are paired across it (Solidify's vertex i and i + n, or else the nearest point within 6 mm whose normal is
    opposed), each pair (merged as groups) a point of the mid-surface half way between; a face of either side is a
    face of the mid-surface (once; the rims fold away), turned to face away from the trunk. Only the region (free > 0).
    Returns (groups [member indices], mid points, faces, pins)."""
    polys = [tuple(p.vertices) for p in o.data.polygons]
    used = np.nonzero(free > 0)[0]
    uset = set(int(i) for i in used)
    parent = {int(i): int(i) for i in used}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def join(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    n2 = len(co) // 2
    if len(co) % 2 == 0 and np.percentile(np.linalg.norm(co[:n2] - co[n2:], axis=1), 95) < 0.008:
        for i in used:
            j = int(i) + n2 if i < n2 else int(i) - n2
            if j in uset:
                join(int(i), j)
    else:
        nrm = vertex_normals(co, polys)
        kd = kdtree.KDTree(len(used))
        for i in used:
            kd.insert(Vector(co[i]), int(i))
        kd.balance()
        # the partner across the shell (about its thickness away, facing the other way, each the other's nearest):
        # not a point of a fold lying on this one (those touch, under 2 mm apart)
        bestof = {}
        for i in used:
            best = None
            for q, j, d in kd.find_range(Vector(co[i]), 0.0045):
                if j != i and d >= 0.002 and np.dot(nrm[i], nrm[j]) < -0.7 and (best is None or d < best[1]):
                    best = (j, d)
            if best:
                bestof[int(i)] = best[0]
        for i, j in bestof.items():
            if bestof.get(j) == i and i < j:
                join(i, j)
    roots = sorted({find(int(i)) for i in used})
    gid = {r: k for k, r in enumerate(roots)}
    members = [[] for _ in roots]
    for i in used:
        members[gid[find(int(i))]].append(int(i))
    mid = np.array([co[m].mean(axis=0) for m in members])
    # mid points closer than 1.5 mm welded (where the pairing left two of one place: springs that short make the
    # solver blow up)
    kd = kdtree.KDTree(len(mid))
    for k, p in enumerate(mid):
        kd.insert(Vector(p), k)
    kd.balance()
    wp = list(range(len(mid)))

    def wf(x):
        while wp[x] != x:
            wp[x] = wp[wp[x]]
            x = wp[x]
        return x
    for k, p in enumerate(mid):
        for q, j, d in kd.find_range(Vector(p), 0.0015):
            a, b = wf(k), wf(j)
            if a != b:
                wp[max(a, b)] = min(a, b)
    wroots = sorted({wf(k) for k in range(len(mid))})
    wid = {r: i for i, r in enumerate(wroots)}
    merged = [[] for _ in wroots]
    for k, m in enumerate(members):
        merged[wid[wf(k)]] += m
    gid = {r: wid[wf(gid[r])] for r in gid}
    members = merged
    mid = np.array([co[m].mean(axis=0) for m in members])
    spread = max((float(np.linalg.norm(co[m] - mid[k], axis=1).max()) for k, m in enumerate(members)), default=0.0)
    pins = np.array([1.0 - min(free[m]) for m in members])
    faces, seen = [], set()
    tris = []
    for p in polys:                                 # in triangles, a point welded twice into one taken once
        if not all(v in uset for v in p):
            continue
        g = tuple(dict.fromkeys(gid[find(v)] for v in p))
        tris += [(g[0], g[k], g[k + 1]) for k in range(1, len(g) - 1)]
    for g in tris:
        key = tuple(sorted(g))
        if key in seen:
            continue
        seen.add(key)
        a, b, c = mid[g[0]], mid[g[1]], mid[g[2]]
        fn = np.cross(b - a, c - a)
        if np.linalg.norm(fn) < 2e-7:              # a sliver (under about 0.5 mm wide on a 1 cm edge)
            continue
        ctr = mid[list(g)].mean(axis=0)
        loc = core_tree.find_nearest(Vector(ctr))[0]
        if loc is not None and np.dot(fn, ctr - np.array(loc)) < 0:
            g = tuple(reversed(g))
        faces.append(g)
    edges = {}
    for k, f in enumerate(faces):
        for e in zip(f, f[1:] + f[:1]):
            edges.setdefault(tuple(sorted(e)), []).append(k)
    bad = set()
    for e, ks in edges.items():
        if len(ks) > 2:
            bad.update(ks[2:])
    faces = [f for k, f in enumerate(faces) if k not in bad]
    deg = np.zeros(len(members), int)
    for f in faces:
        for v in f:
            deg[v] += 1
    pins[deg < 2] = 1.0                             # a point on no face, or one only (a region's ragged edge): held
    log("shell %s: %d region points in %d pairs, %d mid-surface faces (points at most %.1f mm off it)" % (
        o.name, len(used), len(members), len(faces), spread * 1000))
    return members, mid, faces, pins


def settle_posed(layers, skin_co, skin_polys, solids, groups, core_tree, lift_polys=None, edge=0.04, frames=30, gap=0.0025,
                 push_only=()):
    """layers: the garments outer to inner (an inner one first put back under those settled over it where it came
    through them), [[(object, posed points)]]; the mid-surfaces (shell_sheet) of their parts
    within the seed groups' reach [(seeds, radius)] settled by the cloth solver, a layer at a time, colliding with the
    skin, the solids [(co, polys)] and the layers under it as settled; first lifted out of the skin (lift_polys: its
    closed parts, the arms and hands) and the solids where they were inside, and again after. No gravity: the cloth
    is settled round what it meets, it does not fall (the bodies were cut away under it in the first export). Every
    point of a shell follows its pair's mid point, turned with it. Returns {object: {vertex index: settled point}}"""
    skin_tree = tree_of(skin_co, lift_polys if lift_polys is not None else skin_polys)
    solid_trees = [tree_of(c, p) for c, p in solids]
    skin_full = tree_of(skin_co, skin_polys)
    res, under, over = {}, [], []
    sc = bpy.context.scene
    for layer in layers:
        verts, faces, pins, owners = [], [], [], []
        for o, co in layer:
            free = region(co, groups, edge)
            if not (free > 0).any():
                continue
            members, mid, fc, pn = shell_sheet(o, co, free, core_tree)
            if not fc:
                continue
            base = len(verts)
            verts += list(mid)
            faces += [tuple(base + v for v in f) for f in fc]
            pins += list(pn)
            owners.append((o, co, members, base))
        if not verts:
            under += [(co, [tuple(p.vertices) for p in o.data.polygons]) for o, co in layer]
            continue
        verts, pins = np.array(verts), np.array(pins)
        # the mid-surface kept half a shell (1.5 mm) and a little off what it meets; more and cloth caught between
        # two colliders (a hand on the lap) has no room and the solver blows it apart
        margin = 0.002
        lifted, n_in = lift_out(verts, [skin_tree] + solid_trees, margin, reach=0.03, skip=pins >= 0.999)
        n_under = 0
        n_self = vertex_normals(lifted, faces)
        for t in over:                              # under the layers settled over it, where it came through them
            for i, p in enumerate(lifted):          # (where the two lie the same way: not at a hem or a fold's edge)
                if pins[i] >= 0.999:
                    continue
                loc, nrm, _, d = t.find_nearest(Vector(p), 0.012)
                if loc is None or nrm.dot(Vector(n_self[i])) < (0.3 if owners[0][0] in push_only else 0.6):
                    continue
                sd = (Vector(p) - loc).dot(nrm)
                if sd > -(0.0015 + margin) and abs(sd) >= 0.9 * d:
                    lifted[i] = np.array(loc - nrm * (0.0015 + margin))
                    n_under += 1
        if over:
            log("settle: %d points put back under the layers over them" % n_under)
        if all(o in push_only for o, _, _, _ in owners):   # only put back under those over it, no simulation
            # and where it shows from above in the region, through a gap in them, tucked under the gap's edge
            n_tuck = 0
            for i, p in enumerate(lifted):          # (any point of the region: its ragged edge too)
                if not over:
                    continue
                if any(t.ray_cast(Vector(p), Vector((0, 0, 1)), 0.5)[0] is not None for t in over):
                    continue
                best = None
                for t in over:
                    loc, nrm, _, d = t.find_nearest(Vector(p), 0.06)
                    if loc is not None and (best is None or d < best[1]):
                        best = (loc, d)
                if best:
                    lifted[i] = np.array(best[0]) - np.array((0.0, 0.0, 0.0015 + margin))
                    n_tuck += 1
            log("settle: %d points tucked under a gap's edge" % n_tuck)
            out = lifted
            log("settle: %s put back under the layers over them only" % [o.name for o, _, _, _ in owners])
            n_old = n_new = vertex_normals(verts, faces)
            for ob, co, members, base in owners:
                res[ob] = {v: co[v] + (out[base + k] - verts[base + k]) for k, mem in enumerate(members) for v in mem}
            over.append(tree_of(out, faces))
            continue
        log("settle: %d mid-surface points of %s, %d lifted out of the skin or the seat first" % (
            len(verts), [o.name for o, _, _, _ in owners], n_in))
        lo, hi = verts.min(axis=0) - 0.06, verts.max(axis=0) + 0.06
        colliders = [c for c in (_collider(c, p, lo, hi) for c, p in [(skin_co, skin_polys)] + list(solids) + under) if c]
        me = bpy.data.meshes.new("_settle")
        me.from_pydata([tuple(p) for p in lifted], [], faces)
        me.update()
        o = bpy.data.objects.new("_settle", me)
        sc.collection.objects.link(o)
        g = o.vertex_groups.new(name="pin")
        for i, w in enumerate(pins):
            if w > 0:
                g.add([i], float(min(1.0, w)), "REPLACE")
        m = o.modifiers.new("Cloth", "CLOTH")
        s = m.settings
        s.quality, s.mass, s.air_damping = 10, 0.15, 5.0               # wool
        s.tension_stiffness = s.compression_stiffness = 15.0
        s.shear_stiffness, s.bending_stiffness = 5.0, 0.5
        s.vertex_group_mass, s.pin_stiffness = "pin", 1.0
        s.effector_weights.gravity = 0.0
        cs = m.collision_settings
        cs.use_collision, cs.distance_min, cs.collision_quality = True, margin, 4
        cs.impulse_clamp = 0.02                     # a collision moves a point at most 2 cm a step: no blow-ups
        cs.use_self_collision = False
        m.point_cache.frame_start, m.point_cache.frame_end = 1, frames
        f_start, f_end, f_cur = sc.frame_start, sc.frame_end, sc.frame_current
        sc.frame_start, sc.frame_end = 1, frames
        t0 = time.time()
        for f in range(1, frames + 1):
            sc.frame_set(f)
        eo = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        out = np.array([tuple(o.matrix_world @ v.co) for v in eo.data.vertices])
        if os.environ.get("BOX_FIGURES_DEBUG"):        # the raw result kept for a look
            dbg = bpy.data.meshes.new("_raw")
            dbg.from_pydata([tuple(p) for p in out], [], faces)
            sc.collection.objects.link(bpy.data.objects.new("_raw_%d" % len(res), dbg))
            dbg = bpy.data.meshes.new("_start")
            dbg.from_pydata([tuple(p) for p in lifted], [], faces)
            sc.collection.objects.link(bpy.data.objects.new("_start_%d" % len(res), dbg))
        for ob in colliders + [o]:
            bpy.data.objects.remove(ob, do_unlink=True)
        sc.frame_start, sc.frame_end = f_start, f_end
        sc.frame_set(f_cur)
        moved = np.linalg.norm(out - verts, axis=1)
        flew = moved > 0.06
        if flew.any():
            deg = np.zeros(len(verts), int)
            for f in faces:
                for v in f:
                    deg[v] += 1
            fl = np.nonzero(flew)[0]
            log("settle: flew: %d loose, faces per point %s, pins %s, start dist to skin %s, mean at %s" % (
                int((deg[fl] == 0).sum()), np.percentile(deg[fl], [10, 50, 90]).tolist(),
                np.percentile(pins[fl], [10, 50, 90]).round(2).tolist(),
                np.percentile([ (Vector(lifted[i]) - skin_full.find_nearest(Vector(lifted[i]))[0]).length for i in fl], [10, 50, 90]).round(4).tolist(),
                verts[fl].mean(axis=0).round(3).tolist()))
        if flew.any():                              # stray points (caught between two colliders): back between
            nb = [set() for _ in range(len(verts))]   # their neighbours as settled
            for f in faces:
                for a in f:
                    nb[a].update(f)
            fl = np.nonzero(flew)[0]
            out[flew] = lifted[flew]
            for _ in range(30):
                for i in fl:
                    q = [j for j in nb[i] if j != i]
                    if q:
                        out[i] = out[q].mean(axis=0)
            log("settle: WARNING %d stray points over 6 cm put back between their neighbours" % int(flew.sum()))
        # spikes (a point caught between colliders, pushed far from its neighbours): back to where its neighbours
        # and its own place among them at the start put it
        nb = [set() for _ in range(len(verts))]
        for f in faces:
            for a in f:
                nb[a].update(f)
        nbl = [np.array(sorted(q - {i})) for i, q in enumerate(nb)]
        has = np.array([len(q) > 0 for q in nbl])

        def lap(x):
            return np.array([x[i] - x[q].mean(axis=0) if len(q) else np.zeros(3) for i, q in enumerate(nbl)])
        l0 = lap(lifted)
        n_spk = 0
        for _ in range(15):
            bad = has & (np.linalg.norm(lap(out) - l0, axis=1) > 0.004) & (pins < 0.999)
            if not bad.any():
                break
            n_spk = max(n_spk, int(bad.sum()))
            for i in np.nonzero(bad)[0]:
                out[i] = out[nbl[i]].mean(axis=0) + l0[i]
        if n_spk:
            log("settle: %d spiked points smoothed back among their neighbours" % n_spk)
        out, n_after = lift_out(out, [skin_tree] + solid_trees, margin, reach=0.02, skip=pins >= 0.999)
        log("settle: %d frames in %.0f s, moved %.1f mm median, %.1f mm at most; %d points lifted out after" % (
            frames, time.time() - t0, np.median(moved) * 1000, moved.max() * 1000, n_after))
        n_old, n_new = vertex_normals(verts, faces), vertex_normals(out, faces)
        for ob, co, members, base in owners:
            d = {}
            for k, mem in enumerate(members):
                q = base + k
                r = Vector(n_old[q]).rotation_difference(Vector(n_new[q])).to_matrix() if np.any(n_old[q]) and np.any(n_new[q]) else Matrix.Identity(3)
                for v in mem:
                    d[v] = np.array(Vector(out[q]) + r @ Vector(co[v] - verts[q]))
            res[ob] = d
        over.append(tree_of(out, faces))            # its mid-surface, faces turned away from the trunk
        for ob, co in layer:                        # the layer as settled, against the next
            co = co.copy()
            for v, p in res.get(ob, {}).items():
                co[v] = p
            under.append((co, [tuple(p.vertices) for p in ob.data.polygons]))
    return res


def clear_hands(garments, res, hand_co, hand_polys, gap=0.003, iters=10):
    """after the settling: where a garment's triangles still cut a hand's (a fingertip between two of the cloth's
    points, or a shell's inner side the solver does not see), their points pushed out of the hand to gap over it,
    further each round they still cut. garments: [(object, posed points)]; res as settle_posed's, added to.
    Returns {object name: (pairs before, pairs after)}"""
    ht = tree_of(hand_co, hand_polys)
    out = {}
    for o, co in garments:
        co = co.copy()
        for v, p in res.get(o, {}).items():
            co[v] = p
        polys = [tuple(p.vertices) for p in o.data.polygons]
        first = None
        g = gap
        for it in range(iters):
            pairs = tree_of(co, polys).overlap(ht)
            if first is None:
                first = len(pairs)
            if not pairs:
                break
            # each cut: the cloth triangle moved off the hand, along the hand's normal nearest to it, until its points
            # are g past the hand's furthest point that way (the finger it is caught on); the points within 5 mm (the
            # shell's other side) moved as far
            by_tri = {}
            for a, b in pairs:
                by_tri.setdefault(a, set()).update(hand_polys[b])
            push = {}
            for a, hv in by_tri.items():
                t = co[list(polys[a])].mean(axis=0)
                loc, nrm, _, d = ht.find_nearest(Vector(t), 0.05)
                if loc is None:
                    continue
                n = np.array(nrm)
                top = float(np.max(hand_co[list(hv)] @ n)) + g
                for v in polys[a]:
                    dv = top - float(co[v] @ n)
                    if dv > 0 and (v not in push or dv > np.linalg.norm(push[v])):
                        push[v] = n * dv
            if push:
                kd = kdtree.KDTree(len(co))
                for k, p in enumerate(co):
                    kd.insert(Vector(p), k)
                kd.balance()
                extra = {}
                for v, dvec in push.items():
                    for _, u, _ in kd.find_range(Vector(co[v]), 0.005):
                        if u not in push and (u not in extra or np.linalg.norm(dvec) > np.linalg.norm(extra[u])):
                            extra[u] = dvec
                push.update(extra)
            for v, dvec in push.items():
                co[v] = co[v] + dvec
                res.setdefault(o, {})[v] = co[v]
            g += 0.001
        last = len(tree_of(co, polys).overlap(ht))
        out[o.name] = (first, last)
        if first:
            log("%s: %d triangle pairs cutting the hands, %d after" % (o.name, first, last))
    return out

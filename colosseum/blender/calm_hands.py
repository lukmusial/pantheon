"""The seated figures' hands: a calm hand laid on what it rests on (blender/box_figures.py `seated`).

The hand is the MetaHuman's own, as it is modelled: its A pose (assets/emperor/mh/<preset>/Body.fbx) is a relaxed hand,
the fingers nearly straight in one soft curve. It is laid down whole: turned and tilted until the palm and the
undersides of the fingers lie on the surface, each finger then bent a little at its knuckle to follow it, inside the
range of a hand at rest (CALM). The middle and last joints take one even curve and are never bent to find contact: a small
gap under a fingertip is better than a hook. The skin is carried from the A pose straight to the pose found and back to
the figure's rest pose through its own skinning, so no joint is bent twice.

The fingers' last bones point across the finger (their tails are no fingertips): the fingertip here is the skin's.
"""
import math

import numpy as np
from mathutils import Matrix, Vector

import seat_contact as SC

FINGERS = ("index", "middle", "ring", "pinky")
# degrees at the knuckle (over the back of the hand's line), the middle and the last joint: the range of a hand lying
# at rest, for the solver and for contact_check.py; and how far the fingers stand apart from the middle finger
CALM = ((0, 25), (6, 28), (2, 15))
LAP = {"index": (9, 7), "middle": (11, 8), "ring": (13, 9), "pinky": (15, 10)}             # middle and last joint
GRIP = {"index": (22, 11), "middle": (24, 12), "ring": (24, 12), "pinky": (25, 12)}
SPREAD = {"index": 1.0, "middle": 0.0, "ring": -1.5, "pinky": -4.0}      # + towards the index finger: loose, on a rail
CLOSE = {"index": -3.0, "middle": 0.0, "ring": 2.5, "pinky": 3.0}        # together, in the lap


def rot(axis, deg, at=(0, 0, 0)):
    at = Vector(at)
    return np.array(Matrix.Translation(at) @ Matrix.Rotation(math.radians(deg), 4, Vector(axis)) @ Matrix.Translation(-at))


def unit(v):
    return v / np.linalg.norm(v)


def ap(m, p):
    return p @ m[:3, :3].T + m[:3, 3]


class CalmHand:
    """one hand of a MetaHuman body in its A pose (co: its world points, weights: per point {bone: weight}), its bones"""

    def __init__(self, co, weights, arm, side):
        self.side, self.apart = side, SPREAD
        self.bones = sorted(SC.subtree(arm, "hand_" + side))
        rest = {}                                   # places in metres (the export's armature is scaled to centimetres)
        for b in arm.data.bones:
            m = arm.matrix_world @ b.matrix_local
            rest[b.name] = np.array(Matrix.Translation(m.translation) @ m.to_3x3().normalized().to_4x4())
        self.rest = rest
        self.idx = np.array([i for i, w in weights.items() if sum(x for b, x in w.items() if b in set(self.bones)) > 0.0])
        self.w = {int(i): weights[int(i)] for i in self.idx}
        self.co = co
        col = {b: k for k, b in enumerate(self.bones)}
        W = np.zeros((len(self.idx), len(self.bones)))
        for k, i in enumerate(self.idx):
            for b, x in self.w[int(i)].items():
                W[k, col[b] if b in col else col["hand_" + side]] += x
        self.W = W / W.sum(1, keepdims=True)
        self.x0 = co[self.idx]
        P = lambda n: rest["%s_%s" % (n, side)][:3, 3]
        self.wrist = P("hand")
        self.a = unit(P("middle_01") - self.wrist)
        s = P("index_01") - P("pinky_01")
        self.s = unit(s - self.a * (s @ self.a))
        n = np.cross(self.a, self.s)
        if (P("middle_03") - P("middle_01")) @ n < 0:
            n = -n
        self.n = n                                           # out of the palm
        self.sub = {b: SC.subtree(arm, b) for b in self.bones}
        dom = np.array(self.bones)[self.W.argmax(1)]
        self.part = {}
        for f in FINGERS + ("thumb",):
            self.part[f] = np.array([d in self.sub["%s_01_%s" % (f, side)] for d in dom])
        thumb_end = np.array([d in self.sub["thumb_02_" + side] for d in dom])
        self.palm = ~np.any(list(self.part.values()), axis=0) & ((self.x0 - self.wrist) @ self.a > 0.02)
        self.part["thumb_end"] = thumb_end
        self.tip = {}
        for f in FINGERS + ("thumb",):
            j = P(f + "_03")
            c = self.x0[np.array([d in self.sub["%s_03_%s" % (f, side)] for d in dom])]
            d = np.linalg.norm(c - j, axis=1)
            self.tip[f] = c[np.argsort(-d)[:max(4, len(c) // 10)]].mean(0)

    def shape(self, knuckle, joints, thumb=(10.0, 10.0, 10.0, 3.0)):
        """the hand bent: knuckle {finger: degrees}, joints {finger: (middle, last)}; thumb: its degrees out to the side
        from the index finger's line, down from the palm's plane, and at its two joints. Returns ({bone: world matrix in the A pose's
        frame}, points)"""
        M = {b: np.eye(4) for b in self.bones}
        sd = self.side

        def turn(root, m):
            for b in self.sub["%s_%s" % (root, sd)]:
                M[b] = m @ M[b]

        def at(root):
            return ap(M["%s_%s" % (root, sd)], self.rest["%s_%s" % (root, sd)][:3, 3])

        def aim(root, v, d):
            ax = np.cross(v, d)
            if np.linalg.norm(ax) > 1e-6:
                turn(root, rot(ax, math.degrees(math.atan2(np.linalg.norm(ax), v @ d)), at(root)))
        a, s, n = self.a, self.s, self.n
        for f in FINGERS:
            k, sp = math.radians(knuckle[f]), math.radians(self.apart[f])
            d = math.cos(k) * (math.cos(sp) * a + math.sin(sp) * s) + math.sin(k) * n
            hinge = unit(np.cross(d, n))
            hinge = hinge if np.cross(hinge, d) @ n > 0 else -hinge       # turning about it bends towards the palm
            aim(f + "_01", unit(at(f + "_02") - at(f + "_01")), d)
            for j, deg in ((2, joints[f][0]), (3, joints[f][1])):
                dj = np.array(Matrix.Rotation(math.radians(deg), 3, Vector(hinge))) @ d
                end = at(f + "_03") if j == 2 else ap(M["%s_03_%s" % (f, sd)], self.tip[f])
                v = unit(end - at("%s_0%d" % (f, j)))
                aim("%s_0%d" % (f, j), v, dj)
                d = dj
        out, down, j2, j3 = thumb
        o, dn = math.radians(out), math.radians(down)
        d = math.cos(dn) * (math.cos(o) * a + math.sin(o) * s) + math.sin(dn) * n
        # its three bones: the first carries it beside the palm, the others go on in one line, a little back in
        v1 = unit(at("thumb_02") - at("thumb_01"))
        o1 = math.radians(out + 16)
        d1 = math.cos(dn) * (math.cos(o1) * a + math.sin(o1) * s) + math.sin(dn) * n
        aim("thumb_01", v1, unit(d1))
        aim("thumb_02", unit(at("thumb_03") - at("thumb_02")), unit(d))
        o3 = math.radians(out - j3)
        d3 = math.cos(dn) * (math.cos(o3) * a + math.sin(o3) * s) + math.sin(dn) * n
        aim("thumb_03", unit(ap(M["thumb_03_" + sd], self.tip["thumb"]) - at("thumb_03")), unit(d3))
        # its nail turned up from the side a little, as a thumb lying down has it
        turn("thumb_01", rot(unit(d), self.roll_sign() * j2, at("thumb_01")))
        X = np.zeros_like(self.x0)
        for k, b in enumerate(self.bones):
            w = self.W[:, k]
            m = w > 0
            if m.any():
                X[m] += w[m, None] * ap(M[b], self.x0[m])
        return M, X

    def roll_sign(self):
        return 1.0 if np.cross(self.a, self.s) @ self.n > 0 else -1.0

    def place(self, a_t, n_t, wrist):
        """the rigid move (4x4) that brings the hand's line to a_t and its palm to face n_t, the wrist to `wrist`"""
        a_t = unit(np.array(a_t, float))
        n_t = np.array(n_t, float)
        n_t = unit(n_t - a_t * (n_t @ a_t))
        sg = 1.0 if self.s @ np.cross(self.n, self.a) > 0 else -1.0
        F0 = np.stack([self.a, self.s, self.n], 1)
        F1 = np.stack([a_t, np.cross(n_t, a_t) * sg, n_t], 1)
        m = np.eye(4)
        m[:3, :3] = F1 @ F0.T
        m[:3, 3] = np.array(wrist) - m[:3, :3] @ self.wrist
        return m


def joint_angles(P, tip, wrist, palm_n):
    """a finger's flexion in degrees at its knuckle, middle and last joint, + towards the palm: P its joints' places, tip
    its fingertip; the bend seen from the side (along the axis the finger bends about)"""
    v = [unit(P[0] - wrist)] + [unit(q - p) for p, q in zip(P, list(P[1:]) + [tip])]
    out = []
    for u, w in zip(v, v[1:]):
        side = unit(np.cross(u, palm_n))
        f = np.cross(side, u)                       # towards the palm, or away: signed
        f = f if f @ palm_n > 0 else -f
        out.append(math.degrees(math.atan2(w @ f, w @ u)))
        palm_n = unit(palm_n - w * (palm_n @ w))
    return out


def lay(hand, surf, at, a_t, up, joints, sink=0.002, knuckle0=8.0, pitch=(-14, 15), roll=(-16, 17), limits=(1, 22), thumb=(10.0, 14.0, 10.0, 3.0),
        only=None):
    """the hand laid on a surface with its palm's middle over the point `at`: the pitch and the roll whose palm and
    fingers lie closest along it (the undersides' median gap smallest), lowered until its lowest twentieth of points
    are `sink` into it (cloth gives; the clothes are settled round it after), each finger then bent at its knuckle, in
    limits, until it touches (only: on something narrower than the hand, the palm lies on it and these
    fingers find it, the others going with them); the thumb is laid down beside the index finger as far as the surface
    lets it. Returns ({bone: world matrix}, world points, report)"""
    up, a_t = unit(np.array(up, float)), np.array(a_t, float)
    a_t = unit(a_t - up * (a_t @ up))
    sidev = np.cross(up, a_t)
    kn = {f: knuckle0 for f in FINGERS}
    th = list(thumb)
    gaps = lambda X: np.array([surf.sd(p, 0.10) for p in X])

    def pose(kn, pt, rl, lift):
        M, X = hand.shape(kn, joints, th)
        a2 = np.array(Matrix.Rotation(math.radians(pt), 3, Vector(sidev))) @ a_t
        n2 = np.array(Matrix.Rotation(math.radians(rl), 3, Vector(a2))) @ -np.array(Matrix.Rotation(math.radians(pt), 3, Vector(sidev)) @ Vector(up))
        T = hand.place(a2, n2, (0, 0, 0))
        c = ap(T, X[hand.palm]).mean(0)
        T[:3, 3] += np.array(at) - c + up * lift
        return M, T, ap(T, X)

    def under_of(X, T):
        """the points that look down: for each finger and the palm its lowest third"""
        idx = []
        for m in [hand.palm] + [hand.part[f] for f in FINGERS]:
            k = np.nonzero(m)[0]
            h = X[k] @ up
            idx.append(k[h < np.percentile(h, 30)])
        return idx

    def drop(kn, pt, rl):
        M, T, X = pose(kn, pt, rl, 0.03)
        for _ in range(4):
            g = gaps(X[hand.palm if only else hand.palm | hand.part["middle"] | hand.part["ring"] | hand.part["index"] | hand.part["pinky"]][::3])
            d = np.percentile(g, 3) + sink
            if not only:                            # the ball of the thumb no more than 9 mm into the cloth
                d = min(d, np.percentile(gaps(X[hand.part["thumb"]][::3]), 3) + 0.009)
            T[:3, 3] -= up * d
            X = X - up * d
            if abs(d) < 0.0004:
                break
        return M, T, X

    def score(X, T):
        gs = [np.median(np.maximum(0, gaps(X[k][::4]))) for k in under_of(X, T)]
        return gs[0] * 1.5 + sum(gs[1:])
    best = None
    for _ in range(2):
        for pt in range(pitch[0], pitch[1], 4) if best is None else np.arange(best[1] - 3, best[1] + 4, 1.5):
            for rl in range(roll[0], roll[1], 8) if best is None else np.arange(best[2] - 6, best[2] + 7, 3):
                M, T, X = drop(kn, pt, rl)
                sc = score(X, T) + 0.00004 * abs(pt) + 0.00004 * abs(rl)
                if best is None or sc < best[0]:
                    best = (sc, pt, rl)
        for _ in range(16 if only else 3):           # the knuckles, at this tilt
            M, T, X = drop(kn, best[1], best[2])
            for f in only or FINGERS:
                m = hand.part[f]
                L = 0.08
                h = X[m] @ up
                # (on a rail its edge meets the finger's root, so there the whole finger is looked at)
                g = np.percentile(gaps(X[m][::2]), 1) if only else np.percentile(gaps(X[m][h < np.percentile(h, 40)][::2]), 25)
                kn[f] = float(np.clip(kn[f] + 0.7 * math.degrees((g + sink * 0.5 - (0.001 if only else 0)) / L), *limits))
            mean = np.mean([kn[f] for f in only or FINGERS])       # alike from finger to finger
            kn = {f: float(np.clip(x, mean - 5, mean + 5)) for f, x in kn.items()}
    for down in range(int(thumb[1]) + 8, -28, -3):
        th[1] = float(down)
        M, T, X = drop(kn, best[1], best[2])
        if gaps(X[hand.part["thumb_end"]]).min() > -sink - 0.001:
            break
    g = gaps(X)
    rep = {"pitch": best[1], "roll": best[2], "thumb_down": th[1], "knuckles": {f: round(x, 1) for f, x in kn.items()},
           "gap_mm": {f: round(float(np.percentile(g[m], 5)) * 1000, 1) for f, m in list(hand.part.items()) + [("palm", hand.palm)]}}
    SC.log("hand_%s laid: %s" % (hand.side, rep))
    return {b: T @ M[b] @ hand.rest[b] for b in hand.bones}, X, rep


def set_hand(arm, mats, hint):
    """the figure's arm brought to the laid hand (IK to its wrist), the hand's bones to their places; returns the hold for
    box_figures.bake_idle: (wrist, the hand's turn, {bone: basis}, elbow hint)"""
    side = next(iter(mats)).rsplit("_", 1)[1]
    hb = "hand_" + side
    Hm = Matrix(mats[hb])
    W, R = Hm.translation.copy(), Hm.to_3x3().normalized()
    h = SC.Hand(arm, None, side, [])
    order = sorted((b for b in mats if b in arm.data.bones and b != hb), key=lambda b: len(arm.data.bones[b].parent_recursive))
    h.hold(W, R, hint, SC.rest_relation(arm, side))
    basis = {}
    # each bone's basis from its and its parent's places, so the whole chain is set at once
    for b in order:
        bn, par = arm.data.bones[b], arm.data.bones[b].parent
        rel_rest = par.matrix_local.inverted() @ bn.matrix_local
        rel = Matrix(mats[par.name]).inverted() @ Matrix(mats[b])
        basis[b] = rel_rest.inverted() @ rel
        arm.pose.bones[b].matrix_basis = basis[b]
    SC.update()
    return W, R, basis, hint


def dress(body, arm, hand):
    """the body's hand skin set to the A pose hand's as posed (through its own weights, over the arm's posed bones) and carried back
    to the figure's rest pose; at the wrist it eases into the forearm's skin"""
    pose = {b.name: np.array(arm.matrix_world @ b.matrix) for b in arm.pose.bones}
    now = SC.posed_co(body)
    share = np.array([sum(x for b, x in hand.w[int(i)].items() if b in hand.sub["hand_" + hand.side]) for i in hand.idx])
    tgt = np.zeros((len(hand.idx), 3))
    inv = {}
    for k, i in enumerate(hand.idx):
        tot = 0.0
        for b, x in hand.w[int(i)].items():
            if b not in pose:
                continue
            if b not in inv:
                q = pose[b].copy()
                q[:3, :3] = np.array(Matrix(q[:3, :3]).normalized())
                inv[b] = q @ np.linalg.inv(hand.rest[b])
            tgt[k] += x * ap(inv[b], hand.co[int(i)])
            tot += x
        tgt[k] /= tot
    t = np.clip(share / 0.6, 0, 1)
    t = (t * t * (3 - 2 * t))[:, None]
    tgt = now[hand.idx] * (1 - t) + tgt * t
    rest = SC.unpose(body, arm, hand.idx, tgt)
    for k, i in enumerate(hand.idx):
        body.data.vertices[int(i)].co = Vector(rest[k])
    body.data.update()
    SC.update()
    return float(np.linalg.norm(now[hand.idx] - tgt, axis=1).max())

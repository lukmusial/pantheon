"""Where the box figures meet their seats, each other's layers and their own skin: a penetration check of the built
figures (assets/emperor, as ue/scripts/emperor.py imports them), posed by their idle loops.

    blender -b --factory-startup -P blender/contact_check.py -- [Editor Vestal GuardC Hadrian GuardA GuardB] [--frames N] [--json out.json]

Each figure's mesh (SK_<Name>.fbx) is posed by its idle (A_<Name>_Idle.fbx) at N frames spread over the loop, and with
its seat placed as the game places it (the editor's chair is the architecture's Throne_20, the Vestal's seat and
Hadrian's throne their own meshes). Every vertex is tested with signed distances from BVH trees:
  skin       the part's vertices inside the skin (body and head, closed, normals out): cloth or kit sunk into her
  seat       the skin's and every part's vertices inside the seat (closed solids; inside by ray parity, so edges and
             corners do not fool it), and the hands' clearance over it
  layers     an inner layer's vertices outside the layer over it (the outer sheet's side facing away from the trunk;
             only where the point lies straight over the sheet, within 2 cm): an inner layer through an outer one
  hands      the hands' vertices under a garment (as for layers) and the triangle pairs where a hand cuts a sheet
and the worst depth over the frames is reported per pair, with the bone nearest to it.
"""
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector, kdtree
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "assets", "emperor")
ARCH = os.path.join(ROOT, "assets", "architecture", "fbx", "past")

# folder, the seats (name, FBX, offset into the figure's frame: the game places it at the figure's origin, or the
# architecture's in world coordinates)
FIGURES = {
    "Editor": ("box20", [("Chair", os.path.join(ARCH, "Past_Throne_20.fbx"), (0.0, -26.515, -4.818))]),   # box_figures EDITOR_AT
    "Vestal": ("box20", [("Seat", os.path.join(SRC, "box20", "SM_VestalSeat.fbx"), (0.0, 0.0, 0.0))]),
    "GuardC": ("box20", []),
    "Hadrian": ("hadrian", [("Throne", os.path.join(SRC, "hadrian", "SM_Throne.fbx"), (0.0, 0.0, 0.0))]),
    "GuardA": ("guards", []),
    "GuardB": ("guards", []),
}
# the garments' layers, inner to outer
GUARD_LAYERS = [("Tunic", "Skirt"), ("Mail",), ("Belt", "BeltPlates"), ("Cloak",)]
LAYERS = {
    "Editor": [("Tunic", "TunicLong", "TunicNeck", "TunicNeckTop"), ("Toga",)],
    "Vestal": [("Tunic", "TunicLong"), ("Toga",), ("Veil",)],
    "Hadrian": [("Tunic",), ("Toga",)],
    "GuardA": GUARD_LAYERS, "GuardB": GUARD_LAYERS, "GuardC": GUARD_LAYERS,
}
ARM_ROOTS = ("clavicle_", "upperarm_", "lowerarm_", "hand_")
FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def log(m):
    print("[contact] " + m, flush=True)


def import_fbx(path):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path, use_anim=True, ignore_leaf_bones=False, automatic_bone_orientation=False)
    return [o for o in bpy.data.objects if o not in before]


def subtree(arm, root):
    out, todo = set(), [arm.data.bones[root]]
    while todo:
        b = todo.pop()
        out.add(b.name)
        todo += list(b.children)
    return out


def dominant(o):
    """each vertex's strongest group name"""
    names = {g.index: g.name for g in o.vertex_groups}
    out = []
    for v in o.data.vertices:
        best = max(v.groups, key=lambda g: g.weight, default=None)
        out.append(names[best.group] if best else "")
    return out


def region_of(bone, arm_sets):
    for side in ("l", "r"):
        if bone in arm_sets["hand_" + side]:
            return "hand_" + side
        if bone in arm_sets["arm_" + side]:
            return "arm_" + side
    if bone.startswith(("thigh", "calf", "foot", "ball")):
        return "leg_" + bone.rsplit("_", 1)[-1][:1]
    if bone.startswith(("head", "neck", "FACIAL")):
        return "head"
    return "trunk"


def follow(arm, iarm):
    """arm posed as iarm, bone by bone in world space: the idle FBX's armature has its first frame as its rest, so its
    keys are not arm's; its bones' world transforms are what the game plays (local transforms per bone)"""
    for pb in arm.pose.bones:
        if pb.name in iarm.pose.bones:
            c = pb.constraints.new("COPY_TRANSFORMS")
            c.target, c.subtarget = iarm, pb.name


class Pose:
    """a part's posed vertices, polygons, and a BVH tree of them"""

    def __init__(self, o, polys=None):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        m = o.matrix_world
        n = len(me.vertices)
        co = np.empty(n * 3)
        me.vertices.foreach_get("co", co)
        co = co.reshape(n, 3) @ np.array(m.to_3x3()).T + np.array(m.translation)
        ev.to_mesh_clear()
        self.co = co
        self.polys = polys if polys is not None else [tuple(p.vertices) for p in o.data.polygons]
        self.tree = BVHTree.FromPolygons(co.tolist(), self.polys)


def solid_inside(tree, p, reach):
    """depth of p inside a closed solid (ray parity along three directions, majority), 0 outside; reach: points
    further than this from its surface are taken as outside"""
    loc, nrm, _, d = tree.find_nearest(Vector(p), reach)
    if loc is None:
        return 0.0
    votes = 0
    for dv in ((0.0, 0.0, 1.0), (0.577, 0.577, -0.577), (-0.6, 0.48, 0.64)):
        dv = Vector(dv).normalized()
        o, hits = Vector(p), 0
        for _ in range(16):
            h = tree.ray_cast(o, dv, 10.0)
            if h[0] is None:
                break
            hits += 1
            o = h[0] + dv * 1e-5
        votes += hits % 2
    return d if votes >= 2 else 0.0


def oriented_sides(pose, core_tree):
    """+1 / -1 per polygon: its normal turned to face away from the trunk"""
    co = pose.co
    s = np.ones(len(pose.polys))
    for k, poly in enumerate(pose.polys):
        a, b, c = co[poly[0]], co[poly[1]], co[poly[2]]
        n = np.cross(b - a, c - a)
        ctr = co[list(poly)].mean(axis=0)
        loc = core_tree.find_nearest(Vector(ctr))[0]
        if loc is not None and np.dot(n, ctr - np.array(loc)) < 0:
            s[k] = -1.0
    return s


def sheet_side(tree, sides, p, reach):
    """signed distance of p from an open sheet (+ on its outer side), or None where p does not lie straight over it"""
    loc, nrm, i, d = tree.find_nearest(Vector(p), reach)
    if loc is None:
        return None
    v = Vector(p) - loc
    s = v.dot(nrm) * sides[i]
    if d > 1e-5 and abs(s) < 0.95 * d:
        return None
    return s


class Worst:
    def __init__(self):
        self.r = {}

    def add(self, key, depth, count, where, frame):
        cur = self.r.get(key)
        if cur is None or depth > cur["depth_mm"]:
            self.r[key] = {"depth_mm": round(depth * 1000, 1), "count_over_1mm": int(count), "where": where, "frame": frame}
        elif cur is not None:
            cur["count_over_1mm"] = max(cur["count_over_1mm"], int(count))


def check(name, frames=13):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    folder, seats = FIGURES[name]
    objs = import_fbx(os.path.join(SRC, folder, "SK_%s.fbx" % name))
    arm = next(o for o in objs if o.type == "ARMATURE")
    parts = {o.name.split("_", 1)[-1]: o for o in objs if o.type == "MESH"}
    idle = import_fbx(os.path.join(SRC, folder, "A_%s_Idle.fbx" % name))
    iarm = next(o for o in idle if o.type == "ARMATURE")
    act = iarm.animation_data.action
    for o in idle:
        if o is not iarm:
            bpy.data.objects.remove(o)
    follow(arm, iarm)
    f0, f1 = (int(round(x)) for x in act.frame_range)
    seat_trees = {}
    for sname, path, off in seats:
        so = [o for o in import_fbx(path) if o.type == "MESH"]
        co, polys = [], []
        for o in so:
            base = len(co)
            m = o.matrix_world
            co += [tuple(m @ v.co + Vector(off)) for v in o.data.vertices]
            polys += [tuple(base + i for i in p.vertices) for p in o.data.polygons]
        seat_trees[sname] = (BVHTree.FromPolygons(co, polys), np.array(co))
    arm_sets = {}
    for side in ("l", "r"):
        arm_sets["hand_" + side] = subtree(arm, "hand_" + side)
        arm_sets["arm_" + side] = subtree(arm, "clavicle_" + side) - arm_sets["hand_" + side]
    body, face = parts["Body"], parts["AFace"]
    skin_mats = [i for i, s in enumerate(face.material_slots) if s.material and s.material.name.startswith(("Skin_Head", "head_shader"))]
    face_polys = [tuple(p.vertices) for p in face.data.polygons if p.material_index in skin_mats]
    body_dom = dominant(body)
    body_reg = [region_of(b, arm_sets) for b in body_dom]
    hand_idx = {s: np.array([i for i, r in enumerate(body_reg) if r == "hand_" + s]) for s in ("l", "r")}
    finger_idx = {s: np.array([i for i in hand_idx[s] if body_dom[i].startswith(FINGERS)]) for s in ("l", "r")}
    core = set(i for i, r in enumerate(body_reg) if not r.startswith(("hand", "arm")))
    core_polys = [tuple(p.vertices) for p in body.data.polygons if all(v in core for v in p.vertices)]
    hand_polys = {s: [tuple(p.vertices) for p in body.data.polygons if all(body_reg[v] == "hand_" + s for v in p.vertices)] for s in ("l", "r")}
    others = [k for k in parts if k not in ("Body", "AFace")]
    layers = LAYERS.get(name, [])
    sheets = sorted({k for g in layers for k in g if k in parts})
    W = Worst()
    contact = {}
    sc = bpy.context.scene
    fr = sorted(set(int(round(f0 + (f1 - f0) * k / max(1, frames - 1))) for k in range(frames)))
    log("%s: %d parts, frames %s, seats %s" % (name, len(parts), fr, list(seat_trees)))
    for f in fr:
        sc.frame_set(f)
        bp = Pose(body)
        fp = Pose(face, face_polys)
        skin_co = np.vstack([bp.co, fp.co])
        skin_tree = BVHTree.FromPolygons(skin_co.tolist(), bp.polys + [tuple(i + len(bp.co) for i in p) for p in face_polys])
        kd = kdtree.KDTree(len(bp.co))
        for i, p in enumerate(bp.co):
            kd.insert(p, i)
        kd.balance()
        core_tree = BVHTree.FromPolygons(bp.co.tolist(), core_polys)
        poses = {k: Pose(parts[k]) for k in others}

        def where(p):
            _, i, _ = kd.find(Vector(p))
            return "%s %s" % (body_dom[i], tuple(round(float(x), 3) for x in p))

        # parts sunk into the skin, by the region of the skin they are in
        for k, ps in poses.items():
            per = {}
            for p in ps.co:
                loc, nrm, _, d = skin_tree.find_nearest(Vector(p), 0.03)
                if loc is None:
                    continue
                s = (Vector(p) - loc).dot(nrm)
                if s < 0:
                    _, i, _ = kd.find(Vector(p))
                    reg = body_reg[i]
                    e = per.setdefault(reg, [0.0, 0, None])
                    if -s > 0.001:
                        e[1] += 1
                    if -s > e[0]:
                        e[0], e[2] = -s, p.copy()
            for reg, (dep, cnt, p) in per.items():
                if p is not None:
                    W.add("skin: %s into %s" % (k, reg), dep, cnt, where(p), f)
        # seats: the skin (by region) and every part inside them; the hands' clearance over them
        for sname, (st, _) in seat_trees.items():
            per = {}
            for i, p in enumerate(bp.co):
                dep = solid_inside(st, p, 0.05)
                if dep > 0:
                    e = per.setdefault("skin " + body_reg[i], [0.0, 0, None])
                    e[1] += dep > 0.001
                    if dep > e[0]:
                        e[0], e[2] = dep, p.copy()
            for k, ps in poses.items():
                for p in ps.co:
                    dep = solid_inside(st, p, 0.05)
                    if dep > 0:
                        e = per.setdefault(k, [0.0, 0, None])
                        e[1] += dep > 0.001
                        if dep > e[0]:
                            e[0], e[2] = dep, p.copy()
            for what, (dep, cnt, p) in per.items():
                W.add("seat: %s into %s" % (what, sname), dep, cnt, where(p), f)
            for s in ("l", "r"):
                ds = [st.find_nearest(Vector(p), 0.2)[3] for p in bp.co[hand_idx[s]]]
                ds = [d for d in ds if d is not None]
                if ds:
                    c = contact.setdefault("hand_%s over %s" % (s, sname), [])
                    c.append(round(min(ds) * 1000, 1))
            ov = {s: len(st.overlap(BVHTree.FromPolygons(bp.co.tolist(), hand_polys[s]))) for s in ("l", "r")}
            for s, n in ov.items():
                if n:
                    W.add("seat: hand_%s cuts %s (triangle pairs)" % (s, sname), n / 1000.0, n, "", f)
        # layers: an inner sheet's points outside the sheet over it
        sides = {k: oriented_sides(poses[k], core_tree) for k in sheets}
        for gi, inner in enumerate(layers):
            for outer in layers[gi + 1:]:
                for ki in inner:
                    for ko in outer:
                        if ki not in poses or ko not in poses:
                            continue
                        to, so = poses[ko].tree, sides[ko]
                        dep, cnt, wp = 0.0, 0, None
                        for p in poses[ki].co:
                            s = sheet_side(to, so, p, 0.02)
                            if s is not None and s > 0:
                                cnt += s > 0.001
                                if s > dep:
                                    dep, wp = s, p.copy()
                        if wp is not None:
                            W.add("layers: %s through %s" % (ki, ko), dep, cnt, where(wp), f)
        # hands under a sheet, and the triangle pairs where a hand cuts one
        for s in ("l", "r"):
            ht = BVHTree.FromPolygons(bp.co.tolist(), hand_polys[s])
            for k in others:
                pairs = ht.overlap(poses[k].tree)
                n = len(pairs)
                if n:
                    hp = sorted({a for a, _ in pairs})
                    pts = np.array([bp.co[list(hand_polys[s][a])].mean(axis=0) for a in hp])
                    # where: the cut's middle, and how many hand polygons over how wide a span
                    wh = "%s; %d hand polygons over %.0f mm" % (where(pts.mean(axis=0)), len(hp),
                                                                  1000 * float(np.linalg.norm(pts.max(axis=0) - pts.min(axis=0))))
                    W.add("hands: hand_%s cuts %s (triangle pairs)" % (s, k), n / 1000.0, n, wh, f)
                if k not in sides:
                    continue
                dep, cnt, wp = 0.0, 0, None
                for i in hand_idx[s]:
                    v = sheet_side(poses[k].tree, sides[k], bp.co[i], 0.03)
                    if v is not None and v < 0:
                        cnt += -v > 0.001
                        if -v > dep:
                            dep, wp = -v, bp.co[i].copy()
                if wp is not None:
                    W.add("hands: hand_%s under %s" % (s, k), dep, cnt, where(wp), f)
        log("%s: frame %d checked" % (name, f))
    out = {"figure": name, "frames": fr, "worst": dict(sorted(W.r.items(), key=lambda kv: -kv[1]["depth_mm"])),
           "hand_clearance_mm": {k: (min(v), max(v)) for k, v in contact.items()}}
    for k, v in out["worst"].items():
        if "triangle pairs" in k:
            v["depth_mm"] = None
    return out


def summary(res):
    lines = []
    for r in res:
        lines.append("%s (frames %d..%d):" % (r["figure"], r["frames"][0], r["frames"][-1]))
        for k, v in r["hand_clearance_mm"].items():
            lines.append("  clearance %s: %.1f..%.1f mm" % ((k,) + tuple(v)))
        for k, v in r["worst"].items():
            if v["depth_mm"] is None:
                lines.append("  %-52s %6d pairs (frame %d)" % (k, v["count_over_1mm"], v["frame"]))
            else:
                lines.append("  %-52s %6.1f mm  %5d pts>1mm  %s (frame %d)" % (k, v["depth_mm"], v["count_over_1mm"], v["where"], v["frame"]))
    return "\n".join(lines)


if __name__ == "__main__" and "--" in sys.argv:
    args = sys.argv[sys.argv.index("--") + 1:]
    frames = int(args[args.index("--frames") + 1]) if "--frames" in args else 13
    jpath = args[args.index("--json") + 1] if "--json" in args else None
    names = [a for a in args if a in FIGURES] or list(FIGURES)
    res = [check(n, frames) for n in names]
    text = summary(res)
    print(text)
    if jpath:
        with open(jpath, "w") as fh:
            json.dump(res, fh, indent=1)
        with open(os.path.splitext(jpath)[0] + ".txt", "w") as fh:
            fh.write(text + "\n")

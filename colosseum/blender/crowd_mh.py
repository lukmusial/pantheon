"""The audience's figures on MakeHuman (the default look of the ghost crowd; CROWD_LOOK=0 builds the old capsule
ghosts). Replaces blender/crowd_real.py, which made them from the three MetaHuman faces on disk.

Each figure of blender/crowd_mh_list.py, from its base figure (blender/crowd_mh_cast.py: MakeHuman's body with a
face of its own, the game-engine rig, eyes, brows, lashes, hair and beard fitted and weighted), in two states: at
rest (seated; the roof's figures stand) and standing to cheer.

    pose      the skeleton seats the figure so that its soles rest on the step below the seat (0.44 m; the
              engine stretches the shins for the 0.54 m rows), then the figure's own gestures; the eyes turn to
              the figure's gaze (to the arena, a neighbour, the box)
    dress     tunic, stola and paenula are dropped on the standing body by cloth simulation and follow it as it
              sits down (seat and step as colliders); palla and hood are dropped on the finished figure; the toga
              is laid on the posed body as its folded band (blender/crowd_mh_toga.py) and settled by cloth
              simulation: the balteus from under the right arm to the left shoulder, the sinus, the umbo, the fall
              over the left shoulder and forearm; seated it covers the lap and the legs
    shoes     the foot's skin thickened (closed calcei with the toga, pale soft shoes else)
    clean     the body's skin under the dress is removed (it would poke through and costs triangles)
    paint     one texture per figure (both states): the skin's face at the head's size, the rest of the skin,
              eyes, brows, lashes, hair and beard copied from their own textures into one layout, the dress as
              wool with its stripes. Alpha says what a texel is (DRESS): hair-like cards hold their cover there
    shade     per point: what part of the sky it sees, with the seat and the steps (vertex colour red)
    move      two small changes of pose as offsets per point (UV sets 1-3), as before

Written per figure and state (0 at rest, 1 cheering) into assets/crowd/full/:
    near/Fig<NN>_<s>.fbx     the near figure: UV 0 the texture, 1-3 the two offsets, vertex colour the shade
    near/Fig<NN>_C.png       its texture (both states), 2048 x 1024
    fig/v<NN>_<s>.npz        the same mesh with everything tools/crowd_atlas_real.py needs for the cards
    preview/v<NN>_<s>_<n>.png  four plain views

    blender -b --factory-startup --python blender/crowd_mh.py -- <n>[,..] [0|1] [preview]
    blender -b --factory-startup --python blender/crowd_mh.py -- list
"""
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from crowd_mh_list import CAST  # noqa: E402
import crowd_mh_toga as toga_lib  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.environ.get("CROWD_OUT") or os.path.join(ROOT, "assets", "crowd", "full")     # CROWD_OUT: elsewhere, for tests
CAST_DIR = os.path.join(ROOT, "assets", "crowd", "mh", "cast")

STEP = 0.44                    # the feet's step below the seat
STAND_FORWARD = 0.48           # a standing figure's feet are this far ahead of its seat
RISE_LEAN = 24.0               # degrees the trunk bends forward half way up from the seat (over the spine; the head a third back)
ROMAN = 0.955                  # the figures are a little smaller than MakeHuman's (men about 1.68 m, women 1.55 m)
# what a texel or point is (the texture's alpha; tools/crowd_atlas_real.py and ue/scripts/crowd_look.py: DRESS):
# hair-like cards below HAIR_TOP hold their cover (0 to HAIR_TOP), 0.2 skin, 0.3 the eyes, 0.4 a thing of its own
# colour (shoes, stripes), 0.7 the garment, 1 the outer garment (toned and tinted per seat)
HAIR_TOP, SKIN, EYE, OWN, GARMENT, OUTER = 0.15, 0.2, 0.3, 0.4, 0.7, 1.0
WOOL = (0.80, 0.78, 0.72)
PURPLE = (0.22, 0.035, 0.11)
LEATHER = {"brown": (0.20, 0.12, 0.07), "red": (0.42, 0.07, 0.05), "black": (0.05, 0.045, 0.04), "pale": (0.42, 0.30, 0.20),
           "bare": (0.36, 0.23, 0.16)}       # bare: the sailors' bare feet (blender/sailors.py), skin with the dust of the decks
TEX_W, TEX_H = 2048, 1024
# the texture's layout: (x, y, w, h) in pixels from the top left
LAYOUT = {"face": (0, 0, 448, 1024), "skin": (448, 0, 512, 512), "Hair": (960, 0, 512, 512), "Beard": (1472, 0, 512, 512),
          "Eyes": (448, 512, 256, 256), "Brows": (704, 512, 256, 128), "Lashes": (704, 640, 256, 128),
          "tunic": (960, 512, 704, 512), "wool": (1664, 512, 384, 384), "leather": (1664, 896, 128, 128)}
FACE_UV = (0.615, 0.03, 1.0, 0.97)       # the head's part of MakeHuman's skin layout (u0, v0, u1, v1)
PAD = 8
HAIRLIKE = ("Hair", "Beard", "Brows", "Lashes")

# Irises (2026-12-22): MakeHuman's "brown" eye texture has a red iris. Its iris recoloured, by luminance, to a natural
# colour picked per figure: dark brown and brown mostly, some hazel, a few grey (MakeHuman's sclera keeps its own).
IRIS_TONES = ((0.16, 0.085, 0.040), (0.26, 0.15, 0.070), (0.30, 0.24, 0.10), (0.27, 0.31, 0.35))
IRIS_SHARE = (0.45, 0.30, 0.15, 0.10)


def iris_tone(rgba, n):
    """An eye texture (RGBA floats, sRGB as stored) with its red iris in figure n's natural colour; idempotent (a
    recoloured iris is not red any more)."""
    import numpy as _np
    rgb = rgba[..., :3]
    lin = _np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    red = (r - 0.5 * (g + b)) / _np.maximum(r, 1e-4)
    w = _np.clip((red - 0.35) / 0.2, 0.0, 1.0) * _np.clip((0.35 - lum) / 0.1, 0.0, 1.0)
    if not (w > 0.5).any():
        return rgba
    k = int(_np.searchsorted(_np.cumsum(IRIS_SHARE), ((n * 0.6180339) % 1.0) * 0.9999, side="right"))
    tone = _np.array(IRIS_TONES[min(k, len(IRIS_TONES) - 1)])
    mean = float(lum[w > 0.5].mean())
    new = tone[None, None, :] * _np.clip(lum / max(mean, 1e-4), 0.0, 2.5)[..., None]
    new = _np.clip(new, 0.0, 1.0)
    out_lin = lin * (1.0 - w[..., None]) + new * w[..., None]
    out = rgba.copy()
    out[..., :3] = _np.where(out_lin <= 0.0031308, out_lin * 12.92, 1.055 * out_lin ** (1 / 2.4) - 0.055)
    return out
# triangles each garment keeps on the near figure
CLOTH_FACES = {"Tunic": 7000, "Cloak": 5000, "Palla": 5000, "Hood": 2500, "Toga": 9000}

# Poses: (bone, "aim", direction) turns a bone about its head so that it points along the direction (x the figure's
# left, -y forward, z up); (bone, "turn", axis, degrees) turns it about a world axis; (bone, "move", (x, y, z)).
POSES = {
    "hand_thigh_r": [("upperarm_r", "aim", (-0.05, -0.18, -1.0)), ("lowerarm_r", "aim", (0.06, -1.0, -0.30))],
    "hold_l": [("upperarm_l", "aim", (0.18, -0.05, -1.0)), ("lowerarm_l", "aim", (-0.25, -1.0, 0.18))],
    "toga_l": [("upperarm_l", "aim", (0.16, -0.10, -1.0)), ("lowerarm_l", "aim", (0.08, -1.0, 0.05))],
    "head_l": [("head", "turn", "Z", 12.0)], "head_r": [("head", "turn", "Z", -12.0)], "nod": [("head", "turn", "X", 9.0)],
    "lean": [("spine_02", "turn", "X", 8.0)],
    "side_l": [("spine_02", "turn", "Y", -6.0), ("spine_03", "turn", "Z", 8.0)], "side_r": [("spine_02", "turn", "Y", 6.0), ("spine_03", "turn", "Z", -8.0)],
    "chin_r": [("upperarm_r", "aim", (-0.02, -0.25, -1.0)), ("lowerarm_r", "aim", (0.30, -0.25, 0.95))],
    "point_r": [("upperarm_r", "aim", (-0.15, -0.45, -0.75)), ("lowerarm_r", "aim", (-0.05, -0.8, 0.35))],
    "cheer_r": [("upperarm_r", "aim", (-0.62, -0.22, 0.42)), ("lowerarm_r", "aim", (-0.05, -0.25, 1.0))],
    "cheer_l": [("upperarm_l", "aim", (0.66, -0.18, 0.25)), ("lowerarm_l", "aim", (0.20, -0.35, 1.0))],
    "high_r": [("upperarm_r", "aim", (-0.35, -0.30, 0.80)), ("lowerarm_r", "aim", (-0.15, -0.15, 1.0))],
    "high_l": [("upperarm_l", "aim", (0.35, -0.30, 0.80)), ("lowerarm_l", "aim", (0.15, -0.15, 1.0))],
    "half_r": [("upperarm_r", "aim", (-0.45, -0.45, 0.05)), ("lowerarm_r", "aim", (-0.05, -0.35, 1.0))],
    "half_l": [("upperarm_l", "aim", (0.45, -0.45, 0.05)), ("lowerarm_l", "aim", (0.05, -0.35, 1.0))],
    "fist_r": [("upperarm_r", "aim", (-0.30, -0.60, 0.30)), ("lowerarm_r", "aim", (0.08, -0.12, 1.0))],
    "clap": [("upperarm_r", "aim", (-0.10, -0.38, -1.0)), ("lowerarm_r", "aim", (0.55, -0.75, 0.42)),
             ("upperarm_l", "aim", (0.10, -0.38, -1.0)), ("lowerarm_l", "aim", (-0.55, -0.75, 0.42))],
    "rest_r": [("upperarm_r", "aim", (-0.14, 0.02, -1.0)), ("lowerarm_r", "aim", (0.0, -0.30, -1.0))],
    "rest_l": [("upperarm_l", "aim", (0.14, 0.02, -1.0)), ("lowerarm_l", "aim", (0.0, -0.30, -1.0))],
    "lap_r": [("upperarm_r", "aim", (-0.08, -0.25, -1.0)), ("lowerarm_r", "aim", (0.30, -0.95, -0.12))],
    "lap_l": [("upperarm_l", "aim", (0.08, -0.25, -1.0)), ("lowerarm_l", "aim", (-0.30, -0.95, -0.12))],
    "knee_r": [("upperarm_r", "aim", (-0.10, -0.45, -1.0)), ("lowerarm_r", "aim", (0.0, -1.0, -0.40))],
    "knee_l": [("upperarm_l", "aim", (0.10, -0.45, -1.0)), ("lowerarm_l", "aim", (0.0, -1.0, -0.40))],
}
LEFT_ARM_UP = ("cheer_l", "high_l", "half_l", "clap")
# the two offsets of each state: what moves when the weight goes from 0 to 1 (the engine swings them both ways)
IDLE = ([("spine_02", "turn", "Y", 2.5), ("spine_03", "turn", "Y", 1.5), ("head", "turn", "Z", 14.0)],
        [("spine_02", "turn", "X", 3.0), ("head", "turn", "X", 6.0), ("lowerarm_r", "turn", "X", -8.0), ("clavicle_l", "turn", "Y", 3.0)])
CHEER = ([("upperarm_r", "turn", "Y", 10.0), ("lowerarm_r", "turn", "Y", 9.0), ("upperarm_l", "turn", "Y", -6.0), ("head", "turn", "Z", 9.0),
          ("spine_03", "turn", "Y", 2.0)],
         [("pelvis", "move", (0.0, 0.0, 0.035)), ("upperarm_l", "turn", "Y", -9.0), ("lowerarm_l", "turn", "X", 9.0), ("spine_02", "turn", "X", 3.5),
          ("head", "turn", "X", -6.0)])
FREE_OF_CLOTH = ("hand", "index", "middle", "ring", "pinky", "thumb", "head", "neck")


# ------------------------------------------------------------------------------------------------ small tools

def update():
    bpy.context.view_layer.update()


def bake(o):
    """Replace the object's mesh by what its modifiers make of it (keeps the vertex groups if the count holds)."""
    update()
    mesh = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()), preserve_all_data_layers=True,
                                           depsgraph=bpy.context.evaluated_depsgraph_get())
    old = o.data
    o.modifiers.clear()
    o.data = mesh
    bpy.data.meshes.remove(old)
    update()


def points(o):
    out = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", out)
    return out.reshape(-1, 3)


def set_points(o, p):
    o.data.vertices.foreach_set("co", np.ascontiguousarray(p, np.float32).ravel())
    o.data.update()


def evaluated_points(o):
    dg = bpy.context.evaluated_depsgraph_get()
    e = o.evaluated_get(dg)
    m = e.to_mesh()
    out = np.empty(len(m.vertices) * 3, np.float32)
    m.vertices.foreach_get("co", out)
    e.to_mesh_clear()
    w = np.array(o.matrix_world)
    p = out.reshape(-1, 3)
    return p @ w[:3, :3].T + w[:3, 3]


def triangles(o):
    me = o.data
    me.calc_loop_triangles()
    n = len(me.loop_triangles)
    tris, loops = np.empty(n * 3, np.int32), np.empty(n * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tris)
    me.loop_triangles.foreach_get("loops", loops)
    return tris.reshape(-1, 3), loops.reshape(-1, 3)


def new_object(name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    mesh.update()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    return o


def from_bmesh(bm, name):
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    return o


def modify(o, kind, **more):
    m = o.modifiers.new(kind, kind)
    for k, v in more.items():
        setattr(m, k, v)
    return m


def wpos(rig, bone, tail=False):
    pb = rig.pose.bones[bone]
    return rig.matrix_world @ (pb.tail if tail else pb.head)


def pose(arm, steps, share=1.0, reset=True):
    """Pose the skeleton; a share below 1 stops that part of the way. Without reset the steps come on top of the pose."""
    if reset:
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        update()
    for step in steps:
        pb = arm.pose.bones[step[0]]
        if step[1] == "curl":
            # about the bone's own X axis (the fingers: positive closes them; blender/sailors.py)
            pb.matrix_basis = pb.matrix_basis @ Matrix.Rotation(math.radians(step[3]) * share, 4, "X")
            update()
            continue
        world = arm.matrix_world @ pb.matrix
        at = world.translation.copy()
        if step[1] == "move":
            new = Matrix.Translation(Vector(step[2]) * share) @ world
        else:
            if step[1] == "aim":
                child = pb.children[0] if len(pb.children) == 1 else next(c for c in pb.children if c.name.startswith(("lowerarm", "calf", "hand", "foot", "ball")))
                q = ((arm.matrix_world @ child.matrix).translation - at).rotation_difference(Vector(step[2]))
            else:
                q = Matrix.Rotation(math.radians(step[3]), 4, step[2]).to_quaternion()
            new = Matrix.Translation(at) @ Quaternion().slerp(q, share).to_matrix().to_4x4() @ Matrix.Translation(-at) @ world
        pb.matrix = arm.matrix_world.inverted() @ new
        update()


def bone_matrices(arm):
    return {pb.name: np.array(arm.matrix_world @ pb.matrix) for pb in arm.pose.bones}


def read_weights(o, bones):
    """The four strongest bones of every point: indices into bones and weights."""
    names = {g.index: g.name for g in o.vertex_groups}
    index = {b: i for i, b in enumerate(bones)}
    n = len(o.data.vertices)
    idx, wts = np.zeros((n, 4), np.int32), np.zeros((n, 4), np.float32)
    for v in o.data.vertices:
        best = sorted(((g.weight, index[names[g.group]]) for g in v.groups if g.group in names and names[g.group] in index), reverse=True)[:4]
        for k, (w, b) in enumerate(best):
            idx[v.index, k], wts[v.index, k] = b, w
    return idx, wts / np.maximum(wts.sum(1, keepdims=True), 1e-6)


# ------------------------------------------------------------------------------------------------ the base figure

def load(n):
    bpy.ops.wm.open_mainfile(filepath=os.path.join(CAST_DIR, "F%02d.blend" % n))
    scene = bpy.context.scene
    scene.render.fps = 30
    rig = bpy.data.objects["Rig"]
    parts = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
    body = parts["Body"]
    # the helpers (MakeHuman's fitting shapes for tights, skirt, hair) go; so do the parts of the mouth
    groups = {g.name: g.index for g in body.vertex_groups}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    dl = bm.verts.layers.deform.verify()
    keep = groups["body"]
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v[dl].get(keep, 0.0) < 0.5], context="VERTS")
    bm.to_mesh(body.data)
    bm.free()
    # the eyes' clear outer shells (the cornea, drawn see-through in MakeHuman) go: opaque they hide the iris; the
    # near material makes the eyeball itself wet
    eyes = parts.get("Eyes")
    if eyes:
        me = eyes.data
        uv = np.empty(len(me.loops) * 2, np.float32)
        me.uv_layers.active.data.foreach_get("uv", uv)
        uv = uv.reshape(-1, 2)
        bm = bmesh.new()
        bm.from_mesh(me)
        uvl = bm.loops.layers.uv.active
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(l[uvl].uv.x > 0.8 and l[uvl].uv.y < 0.15 for l in f.loops)], context="FACES")
        bm.to_mesh(me)
        bm.free()
    for o in parts.values():
        for p in o.data.polygons:
            p.use_smooth = True
    return rig, parts


def gaze(eyes, yaw, pitch):
    """Turn each eye about its own centre: yaw to the figure's left, pitch up (degrees)."""
    p = points(eyes)
    out = p.copy()
    for side in (-1, 1):
        m = p[:, 0] * side > 0
        c = (p[m].min(0) + p[m].max(0)) / 2
        R = np.array(Matrix.Rotation(math.radians(yaw), 3, "Z") @ Matrix.Rotation(math.radians(-pitch), 3, "X"))
        out[m] = (p[m] - c) @ R.T + c
    set_points(eyes, out)


def sit_steps(rig, body, step):
    """The seated legs: thighs forward, shins down and a little forward, solved so that the soles lie `step` below
    the underside of the buttocks. Returns the steps and the underside's height and depth."""
    names = {g.index: g.name for g in body.vertex_groups}
    bones = [pb.name for pb in rig.pose.bones]
    idx, wts = read_weights(body, bones)
    foot = np.isin(np.array(bones)[idx[:, 0]], ["foot_l", "foot_r", "ball_l", "ball_r"]) & (wts[:, 0] > 0.5)
    seatish = np.isin(np.array(bones)[idx[:, 0]], ["pelvis", "thigh_l", "thigh_r"])

    def steps(s):
        up = 0.06 if s > 0 else -0.45 * (-s)
        tilt = max(s, 0.0) * 0.85
        out = [("thigh_r", "aim", (-0.10, -1.0, up)), ("thigh_l", "aim", (0.10, -1.0, up)),
               ("calf_r", "aim", (-0.02, -tilt, -1.0)), ("calf_l", "aim", (0.02, -tilt, -1.0)),
               ("foot_r", "aim", (-0.08, -1.0, -0.42)), ("foot_l", "aim", (0.08, -1.0, -0.42))]
        return out

    def measure(s):
        pose(rig, steps(s))
        p = evaluated_points(body)
        hip = wpos(rig, "pelvis")
        under = p[seatish & (p[:, 1] > hip.y - 0.02)]
        seat = float(np.percentile(under[:, 2], 1.0))
        sole = float(p[foot][:, 2].min())
        return seat - sole, seat, sole
    lo, hi = -1.0, 1.0
    for _ in range(14):
        mid = (lo + hi) / 2
        span, _, _ = measure(mid)
        if span > step:
            lo = mid
        else:
            hi = mid
    span, seat, sole = measure((lo + hi) / 2)
    print("seated: legs %.2f, buttocks to soles %.3f m (wanted %.3f)" % ((lo + hi) / 2, span, step))
    return steps((lo + hi) / 2), seat, sole


def steps_for(names):
    out = []
    for n in names:
        out += POSES[n]
    return out


def state_names(entry, state):
    """The gestures of a state (0 at rest, 1 cheering): a togate figure's left arm carries the toga's fold, so it stays
    bent forward under the cloth whatever the right arm does."""
    names = list(entry["cheer"] if state else entry["rest"])
    if entry["dress"].get("toga"):
        names = [k for k in names if k not in LEFT_ARM_UP and not k.endswith("_l")] + ["toga_l"]
        if state and not any(k.endswith("_r") for k in names):
            names.append("high_r")
    return names


def rise_poses(rig, entry, scale, seat_legs, seat_sole, stand_sole, want):
    """The figure between its two states, for the near mesh's rise (crowd_mh_out: the rise offsets). Each bone turns
    from its pose at rest to its cheering one (0 to 1); a seated figure's trunk bends forward on the way up (RISE_LEAN
    at the half) and its feet stay where they are: the ankles move from where they are seated to where they are
    standing, in the figures' frames, so the figure comes up off the seat over its feet. Returns for each share in
    want the bones' world matrices and the frame's origin there (the frames of the two states as export makes them)."""
    roof = entry["cls"] == "roof"
    ends = []
    for st in (0, 1):
        sits = st == 0 and not roof
        pose(rig, (list(seat_legs) if sits else []) + steps_for(state_names(entry, st)))
        L = landmarks(rig)
        ankle = (L["foot_l"] + L["foot_r"]) / 2
        if sits:
            origin = Vector((0.0, L["pelvis"].y + 0.03, seat_sole + STEP / scale))
        else:
            origin = Vector((0.0, ankle.y + STAND_FORWARD / scale - 0.02, stand_sole + STEP / scale))
        ends.append(({pb.name: pb.matrix_basis.copy() for pb in rig.pose.bones}, ankle - origin))
    out = {}
    for share in want:
        for pb in rig.pose.bones:
            la, ra, sa = ends[0][0][pb.name].decompose()
            lb, rb, sb = ends[1][0][pb.name].decompose()
            pb.matrix_basis = Matrix.LocRotScale(la.lerp(lb, share), ra.slerp(rb, share), sa.lerp(sb, share))
        update()
        if not roof:
            a = RISE_LEAN * math.sin(math.pi * share)
            pose(rig, [("spine_01", "turn", "X", 0.35 * a), ("spine_02", "turn", "X", 0.35 * a), ("spine_03", "turn", "X", 0.30 * a),
                       ("head", "turn", "X", -0.35 * a)], reset=False)
        L = landmarks(rig)
        ankle = (L["foot_l"] + L["foot_r"]) / 2
        out[share] = (bone_matrices(rig), ankle - ends[0][1].lerp(ends[1][1], share))
    return out


# ------------------------------------------------------------------------------------------------ cloth

def cloth(o, last, pin=None, shrink=None, stiff=8.0, bend=0.12, mass=0.15, self_collide=False, quality=12):
    c = modify(o, "CLOTH")
    s = c.settings
    s.quality, s.mass, s.air_damping = quality, mass, 2.0
    s.tension_stiffness = s.compression_stiffness = stiff
    s.shear_stiffness, s.bending_stiffness = stiff * 0.5, bend
    if pin:
        s.vertex_group_mass = pin
        s.pin_stiffness = 1.0
    if shrink:
        s.vertex_group_shrink, s.shrink_min, s.shrink_max = shrink[0], 0.0, shrink[1]
    c.collision_settings.distance_min, c.collision_settings.collision_quality = 0.006, 5
    c.collision_settings.use_self_collision = self_collide
    if self_collide:
        c.collision_settings.self_distance_min = 0.004
    c.point_cache.frame_start, c.point_cache.frame_end = 1, last
    return c


def collider(o, friction=25.0, outer=0.008):
    modify(o, "COLLISION")
    o.collision.thickness_outer, o.collision.cloth_friction, o.collision.damping = outer, friction, 0.8


def body_collider(body, rig, faces=12000):
    """A lighter copy of the body that follows the skeleton, for the cloth to fall on."""
    c = body.copy()
    c.data = body.data.copy()
    c.name = "BodyCollider"
    bpy.context.scene.collection.objects.link(c)
    for m in list(c.modifiers):
        c.modifiers.remove(m)
    d = modify(c, "DECIMATE", ratio=min(1.0, faces / max(len(c.data.polygons), 1)))
    bpy.context.view_layer.objects.active = c
    with bpy.context.temp_override(object=c):
        bpy.ops.object.modifier_apply(modifier=d.name)
    modify(c, "ARMATURE", object=rig)
    collider(c)
    return c


def landmarks(rig):
    L = {}
    for b in ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "head", "upperarm_l", "upperarm_r", "lowerarm_l", "lowerarm_r", "hand_l", "hand_r",
              "thigh_l", "thigh_r", "calf_l", "calf_r", "foot_l", "foot_r", "clavicle_l", "clavicle_r"):
        L[b] = wpos(rig, b)
    L["head_top"] = wpos(rig, "head", tail=True)
    return L


def tunic(L, length, wide=1.0, stripes=0.0, stola=False):
    """A sleeveless tunic (or stola) before it falls, on the standing body: a yoke with the neck hole, a wide tube
    below it with an armhole either side, widening to the hem. A band at the waist is marked to shrink (the belt;
    the stola's is high, under the bust); the purple stripes run down from the shoulders, front and back."""
    sh = (L["upperarm_l"] + L["upperarm_r"]) / 2
    cx, cy = sh.x, (L["spine_03"].y + L["pelvis"].y) / 2 - 0.01
    top = max(L["upperarm_l"].z, L["upperarm_r"].z) + 0.045
    half = abs(L["upperarm_l"].x - L["upperarm_r"].x) / 2
    rx, ry = (half + 0.075) * wide, 0.165 * wide
    knee = (L["calf_l"].z + L["calf_r"].z) / 2
    ankle = (L["foot_l"].z + L["foot_r"].z) / 2
    hem = {"thigh": knee + 0.07, "knee": knee - 0.04, "calf": (knee + ankle) / 2 - 0.02, "foot": ankle - 0.01}[length]
    waist = L["spine_03"].z - 0.02 if stola else L["spine_01"].z + 0.01
    armpit = top - 0.24
    around, rings = 112, 6
    rows = int((top - hem) / 0.018)
    bm = bmesh.new()
    loops = []
    for r in range(rings + 1):
        t = r / rings
        loops.append([bm.verts.new((cx + math.cos(a) * (0.085 + (rx - 0.085) * t), cy + 0.02 * (1 - t) + math.sin(a) * (0.09 + (ry - 0.09) * t), top))
                      for a in (2 * math.pi * i / around for i in range(around))])
    for r in range(1, rows + 1):
        z = top - (top - hem) * r / rows
        k = 1.0 + (0.32 if not stola else 0.40) * min(max((waist - z) / max(waist - hem, 0.01), 0.0), 1.0)
        loops.append([bm.verts.new((cx + math.cos(a) * rx * k, cy + math.sin(a) * ry * k, z)) for a in (2 * math.pi * i / around for i in range(around))])
    # the cloth's own layout (UV): unrolled, round the body across and from the neck down; the purple stripes are
    # painted into it from where they lie now, so that both states of a figure share one texture
    uvl = bm.loops.layers.uv.new("UVMap")
    nl = len(loops)
    paint = dict(tris=[], width=stripes, apart=0.075)
    for r in range(nl - 1):
        for i in range(around):
            a = 2 * math.pi * (i + 0.5) / around
            z = (loops[r][i].co.z + loops[r + 1][i].co.z) / 2
            if r >= rings and z > armpit and abs(math.sin(a)) < 0.50:
                continue
            corners = ((r, i), (r, i + 1), (r + 1, i + 1), (r + 1, i))
            f = bm.faces.new([loops[rr][ii % around] for rr, ii in corners])
            uv = [(ii / around, 1.0 - rr / (nl - 1)) for rr, ii in corners]
            for lp, q in zip(f.loops, uv):
                lp[uvl].uv = q
            across = [loops[rr][ii % around].co.x - cx for rr, ii in corners]
            paint["tris"] += [(uv[0], uv[1], uv[2], across[0], across[1], across[2]), (uv[0], uv[2], uv[3], across[0], across[2], across[3])]
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    o = from_bmesh(bm, "Tunic")
    belt = o.vertex_groups.new(name="belt")
    for v in o.data.vertices:
        w = 1.0 - min(abs(v.co.z - waist) / 0.05, 1.0)
        if w > 0.0:
            belt.add([v.index], w * w * (3.0 - 2.0 * w), "REPLACE")
    return o, paint


def round_cloak(L, length):
    """A paenula before it falls: a round of cloth with the neck hole, lying just over the shoulders."""
    top = L["neck_01"].z + 0.015
    cx, cy = L["neck_01"].x, L["neck_01"].y + 0.01
    around, rows = 120, int(length / 0.02)
    bm = bmesh.new()
    loops = [[bm.verts.new((cx + math.cos(2 * math.pi * i / around) * r * 1.05, cy + math.sin(2 * math.pi * i / around) * r, top + 0.03 * (r - 0.09)))
              for i in range(around)] for r in (0.09 + (length - 0.09) * k / rows for k in range(rows + 1))]
    uvl = bm.loops.layers.uv.new("UVMap")
    for r in range(rows):
        for i in range(around):
            corners = ((r, i), (r, i + 1), (r + 1, i + 1), (r + 1, i))
            f = bm.faces.new([loops[rr][ii % around] for rr, ii in corners])
            for lp, (rr, ii) in zip(f.loops, corners):
                lp[uvl].uv = (ii / around, rr / rows)
    return from_bmesh(bm, "Cloak")


def sheet(name, centre, wide, long, z, nx=64, ny=84, front=0.0, notch=0.0):
    """A rectangle of cloth above the figure: wide across, long from its front edge (at centre.y - front) back.
    notch: a hollow for the neck in the middle (a shawl laid on the shoulders)."""
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new("UVMap")
    grid = [[bm.verts.new((centre.x + (i / nx - 0.5) * wide, centre.y - front + j / ny * long, z)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            mid = (grid[j][i].co + grid[j + 1][i + 1].co) / 2
            if notch and abs(mid.x - centre.x) < notch and mid.y < centre.y + notch * 0.8:
                continue
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            for lp, (jj, ii) in zip(f.loops, ((j, i), (j, i + 1), (j + 1, i + 1), (j + 1, i))):
                lp[uvl].uv = (ii / nx, jj / ny)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    return from_bmesh(bm, name)


def trim_on_seat(o, body, seat_z, back_y, reach=0.08):
    """Cloth that has fallen on the bench beside or behind the figure goes (on the stand it would lie in the
    neighbours' places, and the cards could not show it); what hangs in front of the knees stays."""
    tree = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    bm = bmesh.new()
    bm.from_mesh(o.data)
    off = set()
    for v in bm.verts:
        if v.co.z < seat_z + 0.07 and v.co.y > back_y:
            loc, _, _, d = tree.find_nearest(v.co, reach)
            if loc is None:
                off.add(v.index)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(v.index in off for v in f.verts)], context="FACES")
    bm.to_mesh(o.data)
    bm.free()


def static_collider(solid, faces=40000, off=0.010):
    """The finished figure as one still collider."""
    scene = bpy.context.scene
    copies = []
    for src in solid:
        c = src.copy()
        c.data = src.data.copy()
        scene.collection.objects.link(c)
        for m in list(c.modifiers):
            c.modifiers.remove(m)
        copies.append(c)
    bpy.ops.object.select_all(action="DESELECT")
    for c in copies:
        c.select_set(True)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    under = bpy.context.view_layer.objects.active
    if len(under.data.polygons) > faces:
        modify(under, "DECIMATE", ratio=faces / len(under.data.polygons))
        bake(under)
    collider(under, 40.0, off)
    return under


def drape(solid, o, frames=70, floor=None, pin=None, off=0.010, stiff=6.0, bend=0.2, mass=0.12):
    """Let a cloth fall on the finished figure (standing still), kept off it by so much."""
    scene = bpy.context.scene
    under = static_collider(solid, off=off)
    cloth(o, frames, pin=pin, stiff=stiff, bend=bend, mass=mass)
    scene.frame_start, scene.frame_end = 1, frames
    for f in range(1, frames + 1):
        scene.frame_set(f)
    bake(o)
    bpy.data.objects.remove(under)
    if floor is not None:
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < floor], context="VERTS")
        bm.to_mesh(o.data)
        bm.free()
    return o


def repair(o, rest):
    """Mend what the simulation tore: points on an edge stretched past twice its length (caught between two
    colliders) are put back among their neighbours."""
    p = points(o)
    e = np.array([ed.vertices[:] for ed in o.data.edges], np.int64)
    if not len(e):
        return 0
    l0 = np.linalg.norm(rest[e[:, 0]] - rest[e[:, 1]], axis=1)
    l1 = np.linalg.norm(p[e[:, 0]] - p[e[:, 1]], axis=1)
    bad = np.zeros(len(p), bool)
    over = l1 > 2.0 * np.maximum(l0, 1e-4)
    bad[e[over].ravel()] = True
    if not bad.any():
        return 0
    # grow the bad set by a ring, then fill it from the good points around it
    for _ in range(2):
        grow = bad.copy()
        grow[e[bad[e[:, 0]] | bad[e[:, 1]]].ravel()] = True
        bad = grow
    deg = np.bincount(e.ravel(), minlength=len(p)).astype(np.float32)[:, None]
    for _ in range(60):
        acc = np.zeros_like(p)
        np.add.at(acc, e[:, 0], p[e[:, 1]])
        np.add.at(acc, e[:, 1], p[e[:, 0]])
        p[bad] = (acc / np.maximum(deg, 1.0))[bad]
    set_points(o, p)
    return int(bad.sum())


def outward(o, solid):
    """Make the cloth's faces agree with each other, then turn the whole piece (each loose part) so that most of it
    faces away from the body under it."""
    trees = [BVHTree.FromObject(s, bpy.context.evaluated_depsgraph_get()) for s in solid]
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.faces.ensure_lookup_table()
    seen = set()
    for f0 in bm.faces:
        if f0.index in seen:
            continue
        part, stack = [], [f0]
        seen.add(f0.index)
        while stack:
            f = stack.pop()
            part.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        vote = 0.0
        for f in part[::max(1, len(part) // 400)]:
            c = f.calc_center_median()
            best = None
            for t in trees:
                loc, nrm, _, d = t.find_nearest(c, 0.4)
                if loc is not None and (best is None or d < best[1]):
                    best = (loc, d)
            if best is not None:
                vote += 1.0 if (c - best[0]).dot(f.normal) >= 0 else -1.0
        if vote < 0:
            bmesh.ops.reverse_faces(bm, faces=part)
    bm.to_mesh(o.data)
    bm.free()


def finish_cloth(o, solid=(), faces=None, smooth=2):
    """The simulated cloth as the near figure has it: smoothed, one-sided (the material is two-sided; the cards'
    tool shows both sides), reduced to so many triangles, facing out."""
    modify(o, "SMOOTH", factor=0.5, iterations=smooth)
    bake(o)
    if faces and len(o.data.polygons) * 2 > faces:
        modify(o, "DECIMATE", ratio=faces / (len(o.data.polygons) * 2.0))
        bake(o)
    if solid:
        outward(o, solid)
    for p in o.data.polygons:
        p.use_smooth = True


def shoes(body, rig, bones):
    """The foot's own skin, thickened."""
    idx, wts = read_weights(body, bones)
    footish = np.array([any(k in b for k in ("foot", "ball")) for b in bones])
    foot = (wts * footish[idx]).sum(1)
    p = points(body)
    low = p[:, 2].min()
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(foot[v.index] > 0.45 or v.co.z < low + 0.06 for v in f.verts)], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    o = from_bmesh(bm, "Shoes")
    modify(o, "SMOOTH", factor=0.6, iterations=4)
    modify(o, "DISPLACE", strength=0.005, mid_level=0.0, direction="NORMAL")
    modify(o, "DECIMATE", ratio=0.5)
    bake(o)
    for poly in o.data.polygons:
        poly.use_smooth = True
    return o


# ------------------------------------------------------------------------------------------------ the figure

CARRY_REACH = (0.06, 0.30)     # metres: how far round a cloth point the body's moves are taken when the arms go up


def carries(entry, state):
    """Standing to cheer in a cloak, palla or hood. Draped on the cheering pose, the raised arm took the cloth up with
    it and the standing figure wore other clothes than the seated one: a hood or a veil gone off the head, a palla
    held up like a sheet (CROWD_CARRY=0: as before)."""
    return state == 1 and any(entry["dress"].get(k) for k in ("cloak", "palla", "hood")) and os.environ.get("CROWD_CARRY", "1") != "0"


def arms_down(entry, names):
    """The state's gestures with the arms as they are at rest (the seated figure's), the rest kept."""
    def arms(k):
        return all("arm" in s[0] for s in POSES[k])
    return [k for k in names if not arms(k)] + [k for k in entry["rest"] if arms(k)]


def world_points(o):
    m = np.array(o.matrix_world)
    return points(o) @ m[:3, :3].T + m[:3, 3], m


def carry_arms(rig, parts, cloths, shoe, weights, bones, P_low, final):
    """Raise the arms of a figure dressed with them down: the body moves with its own weights, every cloth point by
    the body's move around it (Gaussian, within CARRY_REACH or twice its distance from the body), so cloth on an arm
    goes up with it and cloth on the head and shoulders stays; then cloth pushed in is put back outside the body.
    Returns the new pose's bone matrices and landmarks."""
    pose(rig, final)
    P_hi = bone_matrices(rig)
    T = np.stack([P_hi[b] @ np.linalg.inv(P_low[b]) for b in bones]).astype(np.float32)

    def lbs(p, idx, wts):
        hom = np.concatenate([p, np.ones((len(p), 1), np.float32)], 1)
        out = np.zeros_like(p)
        for k in range(idx.shape[1]):
            out += wts[:, k:k + 1] * np.einsum("nij,nj->ni", T[idx[:, k]], hom)[:, :3]
        return out

    def put(o, p, m):
        set_points(o, (p - m[:3, 3]) @ np.linalg.inv(m[:3, :3]).T)

    body = parts["Body"]
    bp, _ = world_points(body)
    bidx, bwts = weights["Body"]
    moved = lbs(bp, bidx, bwts)
    move = moved - bp
    # the cloth follows the arms only so far (CROWD_CARRY_ARM, 0-1): a raised arm comes out from under a cloak or
    # a palla and lifts its edge, rather than taking the whole side of it up like a wing
    share = float(os.environ.get("CROWD_CARRY_ARM", "0.3"))
    on_arm = np.array([any(k in b for k in ("upperarm", "lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb")) for b in bones])
    armw = (bwts * on_arm[bidx]).sum(1)
    cloth_move = move * (1.0 - (1.0 - share) * armw)[:, None]
    kd = KDTree(len(bp))
    for i, q in enumerate(bp):
        kd.insert(q, i)
    kd.balance()
    for name, o in parts.items():
        p, m = world_points(o)
        idx, wts = weights[name]
        if len(idx) != len(p):
            near = np.array([kd.find(q)[1] for q in p], np.int64)
            idx, wts = bidx[near], bwts[near]
        put(o, lbs(p, idx, wts), m)
    p, m = world_points(shoe)
    near = np.array([kd.find(q)[1] for q in p], np.int64)
    put(shoe, lbs(p, bidx[near], bwts[near]), m)
    tree = BVHTree.FromPolygons([tuple(map(float, q)) for q in moved], [tuple(f.vertices) for f in body.data.polygons])
    pushed = 0
    for name, o in cloths.items():
        p, m = world_points(o)
        out = np.empty_like(p)
        for i, q in enumerate(p):
            reach = min(max(CARRY_REACH[0], 2.0 * kd.find(q)[2]), CARRY_REACH[1])
            hits = kd.find_range(q, reach)
            j = np.array([h[1] for h in hits], np.int64)
            g = np.exp(-(np.array([h[2] for h in hits], np.float32) / (0.5 * reach)) ** 2)
            out[i] = q + (g / g.sum()) @ cloth_move[j]
            loc, nrm, _, dist = tree.find_nearest(Vector(out[i]), 0.04)
            if loc is not None and (Vector(out[i]) - loc).dot(nrm) < 0.008:
                out[i] = np.array(loc + nrm * 0.008, np.float32)
                pushed += 1
        put(o, out, m)
    update()
    print("carry: arms raised over the dress; %d cloth points put back outside the body" % pushed)
    return P_hi, landmarks(rig)


def make(n, state):
    entry = CAST[n]
    rig, parts = load(n)
    body = parts["Body"]
    scene = bpy.context.scene
    bones = [pb.name for pb in rig.pose.bones]
    scale = ROMAN * entry.get("size", 1.0)
    step = STEP / scale
    dress = entry["dress"]
    togate = bool(dress.get("toga"))
    roof = entry["cls"] == "roof"
    seated = state == 0 and not roof
    gaze(parts["Eyes"], *entry["gaze"])
    names = state_names(entry, state)
    gest = steps_for(names)
    # a cloak, palla or hood is put on with the arms as they are seated, and the cheering arms are raised after
    # (carry_arms), so the standing figure wears it as the seated one does: on the head, round the shoulders
    carry = carries(entry, state)
    gest_up = gest
    if carry:
        gest = steps_for(arms_down(entry, names))
    L0 = landmarks(rig)
    # the poses on the way between the two states, for the near mesh's rise: from this state's own pose to the half
    # way one (a quarter and a half of the way; crowd_mh_out: rise offsets). The rig is posed again below.
    rise = None
    if os.environ.get("CROWD_RISE", "1") != "0":
        seat_legs, _, seat_sole = sit_steps(rig, body, step) if not roof else ([], None, None)
        pose(rig, [])
        stand_sole = float(evaluated_points(body)[:, 2].min())
        rise = rise_poses(rig, entry, scale, seat_legs, seat_sole, stand_sole, (0.25, 0.5) if state == 0 else (0.75, 0.5))
        pose(rig, [])
    legs, seat_z, sole_z = sit_steps(rig, body, step) if seated else ([], None, None)
    if not seated:
        pose(rig, [])
        sole_z = float(evaluated_points(body)[:, 2].min())
    final = legs + gest
    # --- garments dropped on the standing body, following it into its pose
    col = body_collider(body, rig)
    cloths = {}
    paint = None
    if dress.get("tunic") or dress.get("stola"):
        t = dress.get("tunic") or {}
        stripe = {"broad": 0.026, "narrow": 0.011}.get(t.get("stripe"), 0.0)
        cloths["Tunic"], paint = tunic(L0, "foot" if dress.get("stola") else t.get("length", "knee"), wide=0.96 if dress.get("stola") else 1.0,
                                stripes=stripe, stola=bool(dress.get("stola")))
    if dress.get("cloak"):
        cloths["Cloak"] = round_cloak(L0, 0.95)
    colliders = [col]
    if seated:
        hip = wpos(rig, "pelvis")
        front = hip.y + 0.03 - 0.30
        seat = new_object("Seat", [(-0.9, front, sole_z - 1.0), (0.9, front, sole_z - 1.0), (0.9, front + 0.9, sole_z - 1.0), (-0.9, front + 0.9, sole_z - 1.0),
                                   (-0.9, front, seat_z), (0.9, front, seat_z), (0.9, front + 0.9, seat_z), (-0.9, front + 0.9, seat_z)],
                           [(4, 5, 6, 7), (0, 1, 5, 4)])
        floor = new_object("Floor", [(-0.9, front - 1.2, sole_z), (0.9, front - 1.2, sole_z), (0.9, front, sole_z), (-0.9, front, sole_z)], [(0, 1, 2, 3)])
        for o in (seat, floor):
            collider(o, 10.0)
        colliders += [seat, floor]
        pose(rig, [])
    last = 110 if seated else 90
    rest = {name: points(o) for name, o in cloths.items()}
    for name, o in cloths.items():
        cloth(o, last, shrink=("belt", 0.30) if name == "Tunic" else None, bend=0.10 if name == "Tunic" else 0.35,
              mass=0.15 if name == "Tunic" else 0.3)
    scene.frame_start, scene.frame_end = 1, last
    for f in range(1, last + 1):
        t = min(max((f - 25) / (60.0 if seated else 42.0), 0.0), 1.0)          # the dress settles, then the figure takes its pose
        pose(rig, final, t * t * (3.0 - 2.0 * t))
        if seated:
            # the bench comes up from the floor as the figure sits: standing, its legs and skirt would be inside it
            # (the cloth caught there rode up to the thighs)
            u = min(max((t - 0.55) / 0.45, 0.0), 1.0)
            seat.location.z = (sole_z - 0.02 - seat_z) * (1.0 - u * u * (3.0 - 2.0 * u))
        scene.frame_set(f)
    for name, o in cloths.items():
        bake(o)
        mended = repair(o, rest[name])
        if mended:
            print("%s: %d points mended after the simulation" % (name, mended))
    bpy.data.objects.remove(col)
    # --- the posed figure, frozen; its weights read for the offsets
    P0 = bone_matrices(rig)
    weights = {}
    for name, o in parts.items():
        weights[name] = read_weights(o, bones)
        bake(o)
    shoe = shoes(parts["Body"], rig, bones)
    weights["Shoes"] = None
    L = landmarks(rig)
    solid = [parts["Body"], shoe]
    for name, o in cloths.items():
        finish_cloth(o, solid, CLOTH_FACES.get(name, 6000))
    solid += list(cloths.values())
    # --- the toga, laid on the posed body and settled
    if togate:
        idx, wts = weights["Body"]
        fore = np.array([any(k in b for k in ("lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb")) for b in bones])
        arm = fore | np.array(["upperarm" in b for b in bones])
        masks = {"forearm": (wts * fore[idx]).sum(1), "arm": (wts * arm[idx]).sum(1)}
        for o in toga_lib.toga(L, solid, seated, seat_z, sole_z, sys.modules[__name__], masks, seed=n):
            finish_cloth(o, solid, CLOTH_FACES["Toga"], smooth=1)
            cloths[o.name] = o
            solid.append(o)
    # --- cloths that fall on the finished figure
    head_top = L["head_top"]
    face_pts = points(parts["Body"])
    crown = face_pts[face_pts[:, 2] > face_pts[:, 2].max() - 0.03]
    cx, cy, top = float(crown[:, 0].mean()), float(crown[:, 1].mean()), float(face_pts[:, 2].max())
    hairs = [parts[k] for k in ("Hair",) if k in parts]
    floor_z = sole_z + 0.015
    if dress.get("palla"):
        how = dress["palla"]
        if how == "head":
            o = sheet("Palla", Vector((cx, cy, 0.0)), 1.0, 1.10, top + 0.03, front=0.02)
            o.vertex_groups.new(name="pin").add([v.index for v in o.data.vertices if (v.co.x - cx) ** 2 + (v.co.y - cy) ** 2 < 0.05 ** 2], 1.0, "REPLACE")
            drape(solid + hairs, o, floor=floor_z, pin="pin")
        else:
            neck = L["neck_01"]
            o = sheet("Palla", Vector((neck.x, neck.y, 0.0)), 1.15, 0.95, neck.z + 0.07, front=0.34, notch=0.085)
            drape(solid, o, floor=floor_z)
        finish_cloth(o, solid, CLOTH_FACES["Palla"])
        cloths["Palla"] = o
        solid.append(o)
    if dress.get("hood"):
        o = sheet("Hood", Vector((cx, cy, 0.0)), 0.80, 0.85, top + 0.03, nx=48, ny=52, front=0.09)
        o.vertex_groups.new(name="pin").add([v.index for v in o.data.vertices if (v.co.x - cx) ** 2 + (v.co.y - cy) ** 2 < 0.05 ** 2], 1.0, "REPLACE")
        drape(solid + hairs, o, floor=floor_z, pin="pin")
        finish_cloth(o, solid, CLOTH_FACES["Hood"])
        cloths["Hood"] = o
    for o in [o for o in scene.objects if o.name in ("Seat", "Floor")]:
        bpy.data.objects.remove(o)
    if carry:
        P0, L = carry_arms(rig, parts, cloths, shoe, weights, bones, P0, legs + gest_up)
    if seated:
        for name, o in cloths.items():
            if name != "Tunic":
                trim_on_seat(o, parts["Body"], seat_z, L["pelvis"].y - 0.25)
    covered = bool(dress.get("hood")) or dress.get("palla") == "head"
    return dict(entry=entry, rig=rig, parts=parts, cloths=cloths, paint=paint, shoe=shoe, weights=weights, bones=bones, P0=P0, L=L, seated=seated,
                sole_z=sole_z, scale=scale, covered=covered, rise=rise)


# ------------------------------------------------------------------------------------------------ cleaning

def lighten(fig, ratio=0.45):
    """Fewer triangles away from the head and hands: what is left of the rest of the body is reduced."""
    body = fig["parts"]["Body"]
    idx, wts = fig["weights"]["Body"]
    bones = fig["bones"]
    head = np.array([b in ("head", "neck_01") or any(k in b for k in ("hand", "index", "middle", "ring", "pinky", "thumb")) for b in bones])
    hw = (wts * head[idx]).sum(1)
    g = body.vertex_groups.get("keep") or body.vertex_groups.new(name="keep")
    g.add([int(i) for i in np.where(hw > 0.3)[0]], 1.0, "REPLACE")
    before = len(body.data.vertices)
    kept = hw > 0.3
    faces = np.array([kept[list(p.vertices)].all() for p in body.data.polygons])
    total = (faces.sum() + ratio * (~faces).sum()) / len(faces)
    modify(body, "DECIMATE", ratio=total, vertex_group="keep", invert_vertex_group=True, vertex_group_factor=1000.0)
    bake(body)
    body.vertex_groups.remove(body.vertex_groups["keep"])
    # the reduction carries the weights along (interpolated): read them again
    fig["weights"]["Body"] = read_weights(body, bones)
    return before - len(body.data.vertices)


def hide_under_cloth(fig):
    """The body's skin under the dress goes: a face is hidden when every one of its points has cloth just outside it."""
    body = fig["parts"]["Body"]
    trees = [BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()) for o in list(fig["cloths"].values()) + [fig["shoe"]]]
    idx, wts = fig["weights"]["Body"]
    bones = fig["bones"]
    free = np.array([any(k in b for k in FREE_OF_CLOTH) for b in bones])
    freew = (wts * free[idx]).sum(1)
    me = body.data
    hidden = np.zeros(len(me.vertices), bool)
    for v in me.vertices:
        if freew[v.index] > 0.5:
            continue
        n = v.normal
        for t in trees:
            hit = t.ray_cast(v.co + n * 0.001, n, 0.09)
            if hit[0] is not None:
                hidden[v.index] = True
                break
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    gone = [f for f in bm.faces if all(hidden[v.index] for v in f.verts)]
    bmesh.ops.delete(bm, geom=gone, context="FACES_ONLY")
    loose = [v for v in bm.verts if not v.link_faces]
    # remember which old points survive, for the weights
    alive = np.ones(len(me.vertices), bool)
    for v in loose:
        alive[v.index] = False
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    fig["weights"]["Body"] = (idx[alive], wts[alive])
    return int((~alive).sum())


# ------------------------------------------------------------------------------------------------ main

def figure(n, state, want_preview):
    import crowd_mh_out as out
    fig = make(n, state)
    hidden = hide_under_cloth(fig)
    print("body: %d points under the dress removed, %d by the reduction" % (hidden, lighten(fig, float(os.environ.get("CROWD_LIGHTEN", "0.45"))) if os.environ.get("CROWD_LIGHTEN", "0.45") != "1" else 0))
    out.export(fig, n, state, want_preview)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    os.makedirs(OUT, exist_ok=True)
    if "list" in args:
        print("VARIANTS " + " ".join("%d:%s" % (i, s["cls"]) for i, s in enumerate(CAST)))
        return
    which = [int(k) for k in args[0].split(",")] if args and args[0][0].isdigit() else range(len(CAST))
    states = [int(a) for a in args[1:] if a in ("0", "1")] or [0, 1]
    for n in which:
        for state in states:
            figure(n, state, "preview" in args)


if __name__ == "__main__":
    main()

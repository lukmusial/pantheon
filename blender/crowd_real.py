"""The audience's figures (the default look of the ghost crowd; CROWD_LOOK=0 builds the old capsule ghosts).

Every figure is a real body in real dress, in two states: at rest (seated; the roof's figures stand) and
standing to cheer. Two ways of making one:

    "hadrian"  Hadrian's seated body with his tunic and toga (assets/emperor/hadrian/SK_Hadrian.fbx). To stand
               up, the skeleton straightens its legs while the toga, pinned on the left shoulder, falls again
               as cloth.
    "body"     the gladiators' whole body (assets/gladiators/Gladiator_FullBody.fbx) in dress made here and
               dropped on it by cloth simulation: a wide sleeveless tunic or a long stola drawn in at the waist,
               a round cloak (paenula), a palla or a hood over the head. A seated figure sits down in its dress
               on a step, so the cloth lies over the lap.

Heads are the three MetaHuman faces on disk (Hadrian, the two guards), which share one topology and so can be
mixed and exaggerated; hair, beards and brows come from their grooms (the strands thickened into a mass), or
hair is made here (a woman's parted hair and knot, a balding crown). Shoes are the foot's own skin thickened.
The senators' and knights' tunics carry the broad and the narrow purple stripes.

The parts are joined into one closed skin by a voxel remesh, what cannot be seen from outside is removed, and
every point of the skin gets, from the part nearest to it: its colour (the faces' and Hadrian's body's own
textures, brows, eyes), its place in the dress (hair and shoes keep their colour, skin is toned and the garment
and the outer garment are tinted per seat), and its skin weights. From the weights two small changes of pose are
worked out (sway and turn of the head, a gesture; for the cheering: arms pumping, a bounce) and kept as
offsets, so the engine can move every figure smoothly without frames.

Written per figure and state (0 at rest, 1 cheering) into assets/crowd/full/:
    fig/v<NN>_<s>.npz       the skin's points with colour, dress, offsets; and the near figure with its UVs
    near/Fig<NN>_<s>.fbx    the near figure, FACES triangles: UV set 0 its texture, sets 1-3 the two offsets
    preview/v<NN>_<s>_<n>.png   four plain views
tools/crowd_atlas_real.py turns the .npz files into the cards' atlases and the near figures' textures.

    blender -b --factory-startup --python blender/crowd_real.py -- lib                 heads and grooms, once
    blender -b --factory-startup --python blender/crowd_real.py -- <variant>[,..] [0|1] [preview]
    blender -b --factory-startup --python blender/crowd_real.py -- list                the variants, for scripts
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

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "assets", "crowd", "full")
EMPEROR = os.path.join(ROOT, "assets", "emperor")
HADRIAN = os.path.join(EMPEROR, "hadrian", "SK_Hadrian.fbx")
BODY = os.path.join(ROOT, "assets", "gladiators", "Gladiator_FullBody.fbx")
HEADS = {"hadrian": HADRIAN, "guarda": os.path.join(EMPEROR, "guards", "SK_GuardA.fbx"), "guardb": os.path.join(EMPEROR, "guards", "SK_GuardB.fbx")}
GROOMS = {"hadrian": ("hadrian", "hadrian/Hadrian_Hair.abc"), "guarda": ("guarda", "guards/GuardA_Hair.abc"),
          "guardb": ("guardb", "guards/GuardB_Hair.abc"), "beard": ("guardb", "guards/GuardB_Beard.abc"),
          "brows": ("guarda", "guards/GuardA_Brows.abc")}
TEXTURES = {"hadrian": "T_Hadrian_Head_BC.png", "guarda": "T_GuardA_Head_BC.png", "guardb": "T_GuardB_Head_BC.png",
            "hadrian_body": "T_Hadrian_Body_BC.png"}

STEP = 0.44                               # the feet's step below the seat (crowd_figures.STEP)
STAND_FORWARD = 0.48                      # where a standing figure's feet are, ahead of its seat
VOXEL, FACES = 0.005, 9000
# dress: 0 keeps its own colour (shoes, stripes, eyes), 0.125 hair and 0.25 skin (toned per seat), 0.5 the garment,
# 1 the outer garment (tinted per seat)
OWN, HAIR_TONE, SKIN_TONE, GARMENT, OUTER = 0.0, 0.125, 0.25, 0.5, 1.0
WOOL = (0.80, 0.78, 0.72)                 # cloth before its tint
PURPLE = (0.22, 0.035, 0.11)
LEATHER = {"brown": (0.20, 0.12, 0.07), "red": (0.42, 0.07, 0.05), "black": (0.05, 0.045, 0.04), "pale": (0.42, 0.30, 0.20)}
HAIR = {"black": (0.045, 0.035, 0.03), "brown": (0.13, 0.08, 0.05), "fair": (0.36, 0.25, 0.14), "grey": (0.36, 0.35, 0.34),
        "white": (0.62, 0.61, 0.59), "red": (0.28, 0.11, 0.05)}
SKIN_BODY = (0.56, 0.38, 0.28)

# Poses: (bone, "aim", direction) turns a bone about its head so that it points along the direction (source
# frame: x the figure's left, -y forward, z up); (bone, "turn", axis, degrees) turns it about a world axis;
# (bone, "move", (x, y, z)) shifts it.
ARM_DOWN_R = [("upperarm_r", "aim", (-0.03, -0.16, -0.22)), ("lowerarm_r", "aim", (0.03, -0.19, -0.18))]   # Hadrian's hand on the thigh
LEAN = [("spine_02", "turn", "X", 9.0)]
CHIN_R = [("upperarm_r", "aim", (-0.02, -0.20, -0.20)), ("lowerarm_r", "aim", (0.22, -0.10, 0.50))]       # the hand to the chin
POINT_R = [("upperarm_r", "aim", (-0.15, -0.40, -0.65)), ("lowerarm_r", "aim", (-0.05, -0.75, 0.30))]        # a hand lifted to make a point
CHEER_R = [("upperarm_r", "aim", (-0.62, -0.22, 0.42)), ("lowerarm_r", "aim", (-0.05, -0.25, 1.0))]
CHEER_L = [("upperarm_l", "aim", (0.66, -0.18, 0.25)), ("lowerarm_l", "aim", (0.20, -0.35, 1.0))]
HIGH_R = [("upperarm_r", "aim", (-0.35, -0.30, 0.80)), ("lowerarm_r", "aim", (-0.15, -0.15, 1.0))]
HALF_R = [("upperarm_r", "aim", (-0.45, -0.45, 0.05)), ("lowerarm_r", "aim", (-0.05, -0.35, 1.0))]
HALF_L = [("upperarm_l", "aim", (0.45, -0.45, 0.05)), ("lowerarm_l", "aim", (0.05, -0.35, 1.0))]
HOLD_L = [("upperarm_l", "aim", (0.22, -0.02, -1.0)), ("lowerarm_l", "aim", (-0.60, -0.55, 0.40))]         # the hand at the chest
HIGH_L = [("upperarm_l", "aim", (0.35, -0.30, 0.80)), ("lowerarm_l", "aim", (0.15, -0.15, 1.0))]
FIST_R = [("upperarm_r", "aim", (-0.30, -0.60, 0.30)), ("lowerarm_r", "aim", (0.08, -0.12, 1.0))]            # the fist raised before the shoulder
# (An arm thrown straight forward was tried: a block of them reads as a salute of another age.)
CLAP = [("upperarm_r", "aim", (-0.10, -0.38, -1.0)), ("lowerarm_r", "aim", (0.50, -0.75, 0.42)),
        ("upperarm_l", "aim", (0.10, -0.38, -1.0)), ("lowerarm_l", "aim", (-0.50, -0.75, 0.42))]             # the hands together before the chest
SIDE_L, SIDE_R = [("spine_02", "turn", "Y", -7.0)], [("spine_02", "turn", "Y", 7.0)]                         # leaning to a neighbour
REST_R = [("upperarm_r", "aim", (-0.16, 0.02, -1.0)), ("lowerarm_r", "aim", (0.02, -0.30, -1.0))]
REST_L = [("upperarm_l", "aim", (0.16, 0.02, -1.0)), ("lowerarm_l", "aim", (-0.02, -0.30, -1.0))]
LAP_R = [("upperarm_r", "aim", (-0.10, -0.25, -1.0)), ("lowerarm_r", "aim", (0.25, -0.90, -0.15))]         # the body's hands on its lap
LAP_L = [("upperarm_l", "aim", (0.10, -0.25, -1.0)), ("lowerarm_l", "aim", (-0.25, -0.90, -0.15))]
KNEE_R = [("upperarm_r", "aim", (-0.12, -0.45, -1.0)), ("lowerarm_r", "aim", (0.0, -1.0, -0.35))]
KNEE_L = [("upperarm_l", "aim", (0.12, -0.45, -1.0)), ("lowerarm_l", "aim", (0.0, -1.0, -0.35))]
# Hadrian stands up: the pelvis stays, the legs straighten below it (the figure is lifted afterwards)
STAND_UP = [("thigh_r", "aim", (-0.03, -0.02, -1.0)), ("thigh_l", "aim", (0.03, -0.02, -1.0)), ("calf_r", "aim", (0.0, 0.02, -1.0)),
            ("calf_l", "aim", (0.0, 0.02, -1.0)), ("foot_r", "aim", (-0.1, -1.0, -0.45)), ("foot_l", "aim", (0.1, -1.0, -0.45)),
            ("spine_02", "turn", "X", -6.0)]
# the body sits down: the pelvis goes down and back over the step, the thighs forward
SIT_DOWN = [("pelvis", "move", (0.0, 0.42, -0.415)), ("thigh_r", "aim", (-0.10, -1.0, -0.10)), ("thigh_l", "aim", (0.10, -1.0, -0.10)),
            ("calf_r", "aim", (0.0, 0.03, -1.0)), ("calf_l", "aim", (0.0, 0.03, -1.0)), ("foot_r", "aim", (-0.1, -1.0, -0.45)),
            ("foot_l", "aim", (0.1, -1.0, -0.45))]


def head(turn=0.0, nod=0.0):
    return [("head", "turn", "Z", turn), ("head", "turn", "X", nod)]


# The two offsets of each state: what moves when the weight goes from 0 to 1 (the engine swings them both ways).
IDLE = ([("spine_02", "turn", "Y", 2.5), ("spine_04", "turn", "Y", 1.5), ("head", "turn", "Z", 16.0)],
        [("spine_02", "turn", "X", 3.0), ("head", "turn", "X", 7.0), ("lowerarm_r", "turn", "X", -9.0), ("clavicle_l", "turn", "Y", 3.0)])
CHEER = ([("upperarm_r", "turn", "Y", 10.0), ("lowerarm_r", "turn", "Y", 9.0), ("upperarm_l", "turn", "Y", -6.0), ("head", "turn", "Z", 9.0),
          ("spine_03", "turn", "Y", 2.0)],
         [("pelvis", "move", (0.0, 0.0, 0.035)), ("upperarm_l", "turn", "Y", -9.0), ("lowerarm_l", "turn", "X", 9.0), ("spine_02", "turn", "X", 3.5),
          ("head", "turn", "X", -6.0)])

# The variants. cls: where the figure sits (senator, eques, togate, tunic, cloak, woman, roof). base: how it is made.
# head: the mix of faces (weights may pass 1 or go below 0, which exaggerates). The dress of a "body" figure:
# tunic = (length from the neck, waist height), stola likewise, cloak = length, palla = size and "head" or "shoulders".
V = []


def variant(**spec):
    spec.setdefault("rest", [])
    spec.setdefault("cheer", CHEER_R + HOLD_L)
    V.append(spec)


# senators on the podium: broad stripes, red shoes
variant(cls="senator", base="hadrian", head={"hadrian": 1.0}, hair=("hadrian", "grey"), stripes=0.028, shoes="red",
        rest=ARM_DOWN_R, cheer=HIGH_R)
variant(cls="senator", base="hadrian", head={"hadrian": 0.7, "guardb": 0.6, "guarda": -0.3}, hair=("bald", "white"), stripes=0.028, shoes="red",
        rest=CHIN_R + LEAN + head(-8.0), cheer=CLAP + head(-6.0), size=1.03)
# knights in the rows behind: narrow stripes
variant(cls="eques", base="hadrian", head={"guarda": 1.0}, hair=("guarda", "black"), stripes=0.012, shoes="black",
        rest=ARM_DOWN_R + SIDE_L + head(10.0), cheer=CHEER_R + CHEER_L + head(6.0))
variant(cls="eques", base="hadrian", head={"guardb": 1.0}, hair=("guardb", "brown"), beard="brown", stripes=0.012, shoes="black",
        rest=POINT_R + LEAN + head(-8.0, -4.0), cheer=FIST_R + head(-6.0), size=0.97)
# citizens in the toga
variant(cls="togate", base="hadrian", head={"guarda": 0.5, "guardb": 0.5}, hair=("guardb", "black"), shoes="brown",
        rest=ARM_DOWN_R + SIDE_R + head(-12.0), cheer=HALF_R + HALF_L + head(8.0))
variant(cls="togate", base="hadrian", head={"hadrian": 0.6, "guarda": 0.4}, hair=("guarda", "grey"), beard="grey", shoes="brown",
        rest=CHIN_R + head(8.0), cheer=HIGH_L + REST_R, size=1.02)
# men in the tunic
variant(cls="tunic", base="body", head={"guarda": 1.3, "guardb": -0.3}, hair=("guarda", "brown"), tunic=(0.95, 1.10), shoes="brown",
        rest=KNEE_R + KNEE_L + LEAN + head(10.0), cheer=CHEER_R + CHEER_L)
variant(cls="tunic", base="body", head={"guardb": 1.2, "hadrian": -0.2}, hair=("guardb", "black"), beard="black", tunic=(1.05, 1.08), shoes="pale",
        rest=LAP_R + LAP_L + SIDE_L + head(-10.0), cheer=CLAP + head(-6.0), size=1.04, girth=1.08)
variant(cls="tunic", base="body", head={"hadrian": 0.5, "guardb": 0.5}, hair=("bald", "grey"), tunic=(0.90, 1.12), shoes="brown",
        rest=LAP_R + KNEE_L + head(6.0, 5.0), cheer=HIGH_R + HOLD_L, size=0.96)
# the poor in dark cloaks
variant(cls="cloak", base="body", head={"guarda": 0.6, "hadrian": 0.4}, hair=("guardb", "brown"), tunic=(0.95, 1.10), cloak=0.95, shoes="brown",
        rest=LAP_R + LAP_L + LEAN + head(-10.0), cheer=HALF_R + REST_L)
variant(cls="cloak", base="body", head={"guardb": 0.8, "guarda": 0.2}, hair=("guarda", "black"), beard="black", tunic=(0.95, 1.10), cloak=1.05, hood=1.0,
        shoes="pale", rest=LAP_R + LAP_L + SIDE_R + head(8.0, 6.0), cheer=HALF_L + REST_R, size=1.02)
# women in stola and palla
variant(cls="woman", base="body", woman=True, head={"guarda": 0.9, "guardb": 0.4, "hadrian": -0.3}, hair=("bun", "black"), stola=(1.38, 1.22),
        palla=(1.0, "head"), shoes="pale", rest=LAP_R + LAP_L + head(8.0), cheer=CLAP, size=0.93)
variant(cls="woman", base="body", woman=True, head={"guarda": 1.2, "hadrian": -0.2}, hair=("bun", "brown"), stola=(1.38, 1.20),
        palla=(1.0, "shoulders"), shoes="pale", rest=LAP_R + LAP_L + SIDE_L + head(-10.0), cheer=HIGH_R + HOLD_L + head(-8.0), size=0.91)
variant(cls="woman", base="body", woman=True, head={"guardb": 0.7, "guarda": 0.5, "hadrian": -0.2}, hair=("bun", "red"), stola=(1.38, 1.22),
        shoes="pale", rest=KNEE_R + LAP_L + LEAN + head(12.0), cheer=HALF_R + HALF_L, size=0.95)
variant(cls="woman", base="body", woman=True, head={"hadrian": 0.5, "guarda": 0.6}, hair=("bun", "grey"), stola=(1.38, 1.22),
        palla=(1.1, "head"), shoes="pale", rest=LAP_R + LAP_L + LEAN + head(-6.0, 6.0), cheer=CHEER_L + REST_R, size=0.90, girth=1.10)
# the standing room on the roof: both states stand
variant(cls="roof", base="body", head={"guarda": 0.5, "guardb": 0.7, "hadrian": -0.2}, hair=("guarda", "black"), tunic=(0.92, 1.10), shoes="brown",
        rest=REST_R + REST_L + head(15.0), cheer=CHEER_R + CHEER_L)
variant(cls="roof", base="body", head={"guardb": 1.0}, hair=("guardb", "brown"), beard="brown", tunic=(0.95, 1.10), cloak=0.90, shoes="pale",
        rest=REST_R + REST_L + head(-12.0), cheer=CLAP, size=1.03)

INSIDE_HEAD = ("Teeth", "Saliva", "EyeShell", "Eyelashes", "EyeEdge", "Cartilage")
FREE_OF_CLOTH = ("hand", "index", "middle", "ring", "pinky", "thumb", "foot", "ball", "toe", "head", "neck", "FACIAL")


# ------------------------------------------------------------------------------------------------ small tools

def update():
    bpy.context.view_layer.update()


def bake(o):
    """Replace the object's mesh by what its modifiers make of it."""
    update()
    mesh = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    old = o.data
    o.modifiers.clear()
    o.data = mesh
    bpy.data.meshes.remove(old)
    update()


def freeze(o):
    """The object's place and scale into its mesh (the gladiators' body comes in centimetres under a scaled parent)."""
    world = o.matrix_world.copy()
    o.parent = None
    o.data.transform(world)
    o.matrix_world = Matrix.Identity(4)
    update()


def points(o):
    out = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", out)
    return out.reshape(-1, 3)


def triangles(o):
    """The mesh's triangles: the points' indices and the corners' (for UVs)."""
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


def pose(arm, steps, share=1.0, reset=True):
    """Pose the skeleton; a share below 1 stops that part of the way. Without reset the steps come on top of the pose."""
    if reset:
        for pb in arm.pose.bones:
            pb.matrix_basis = Matrix.Identity(4)
        update()
    for step in steps:
        pb = arm.pose.bones[step[0]]
        world = arm.matrix_world @ pb.matrix
        at = world.translation.copy()
        if step[1] == "move":
            new = Matrix.Translation(Vector(step[2]) * share) @ world
        else:
            if step[1] == "aim":
                child = next(c for c in pb.children if "twist" not in c.name and "corrective" not in c.name.lower())
                q = ((arm.matrix_world @ child.matrix).translation - at).rotation_difference(Vector(step[2]))
            else:
                q = Matrix.Rotation(math.radians(step[3]), 4, step[2]).to_quaternion()
            new = Matrix.Translation(at) @ Quaternion().slerp(q, share).to_matrix().to_4x4() @ Matrix.Translation(-at) @ world
        pb.matrix = arm.matrix_world.inverted() @ new
        update()


def bone_matrices(arm):
    return {pb.name: np.array(arm.matrix_world @ pb.matrix) for pb in arm.pose.bones}


def bone_frame(arm, name):
    """A bone's place and turn in the world, without the skeleton's scale (the body's skeleton is in centimetres)."""
    loc, rot, _ = (arm.matrix_world @ arm.pose.bones[name].matrix).decompose()
    return Matrix.Translation(loc) @ rot.to_matrix().to_4x4()


def lib():
    return np.load(os.path.join(OUT, "lib.npz"))


def lib_face():
    """The face's triangles, corner UVs and which of them are the eyes (the same for the three heads)."""
    return np.load(os.path.join(OUT, "face.npz"))


# ------------------------------------------------------------------------------------------------ heads and grooms

def build_lib():
    """The three faces in their head bones' frames, the grooms' strands likewise as points, the face's triangles."""
    out, frames = {}, {}
    for tag, path in HEADS.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.fbx(filepath=path)
        arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
        face = next(o for o in bpy.data.objects if o.type == "MESH" and "Face" in o.name)
        inv = np.array(bone_frame(arm, "head").inverted())
        frames[tag] = inv
        out["head_" + tag] = (points(face) @ inv[:3, :3].T + inv[:3, 3]).astype(np.float32)
        if tag == "hadrian":
            me = face.data
            tris, loops = triangles(face)
            slot = np.empty(len(tris), np.int32)
            me.loop_triangles.foreach_get("material_index", slot)
            uv = np.empty(len(me.loops) * 2, np.float32)
            me.uv_layers.active.data.foreach_get("uv", uv)
            inside = np.array([any(k in m.name for k in INSIDE_HEAD) for m in me.materials])
            eye = np.array([m.name in ("EyeLeft", "EyeRight") for m in me.materials])
            keep = ~inside[slot]
            np.savez_compressed(os.path.join(OUT, "face.npz"), tris=tris[keep], uv=uv.reshape(-1, 2)[loops][keep], eye=eye[slot][keep])
    rng = np.random.default_rng(3)
    for tag, (owner, path) in GROOMS.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.wm.alembic_import(filepath=os.path.join(EMPEROR, path))
        o = next(o for o in bpy.data.objects if o.type == "CURVES")
        p = np.empty(len(o.data.points) * 3, np.float32)
        o.data.attributes["position"].data.foreach_get("vector", p)
        world = np.array(o.matrix_world)
        p = (p.reshape(-1, 3) @ world[:3, :3].T + world[:3, 3]) * 0.01        # the grooms come out in centimetres
        inv = frames[owner]
        p = p @ inv[:3, :3].T + inv[:3, 3]
        out["groom_" + tag] = p[rng.choice(len(p), min(len(p), 60000), replace=False)].astype(np.float32)
    np.savez_compressed(os.path.join(OUT, "lib.npz"), **out)
    print("lib:", {k: v.shape for k, v in out.items()})


def mixed_head(spec):
    """The face's points in the head bone's frame: the mix of the three faces, pushed away from their mean."""
    data = lib()
    mean = (data["head_hadrian"] + data["head_guarda"] + data["head_guardb"]) / 3.0
    mix = sum(w * data["head_" + k] for k, w in spec["head"].items()) / sum(spec["head"].values())
    return mean + (mix - mean) * 1.9, max(spec["head"], key=spec["head"].get)


def spheres(pts, radius, name):
    """A mass of small solids at the points: strands of hair as something a remesh can join."""
    t = (1.0 + math.sqrt(5.0)) / 2.0
    base = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t), (t, 0, -1), (t, 0, 1), (-t, 0, -1),
                     (-t, 0, 1)], np.float32)
    base *= radius / np.linalg.norm(base[0])
    tris = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8), (3, 9, 4),
                     (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)], np.int32)
    verts = (pts[:, None, :] + base[None, :, :]).reshape(-1, 3).astype(np.float32)
    faces = (tris[None, :, :] + (np.arange(len(pts), dtype=np.int32) * 12)[:, None, None]).reshape(-1, 3)
    mesh = bpy.data.meshes.new(name)
    mesh.vertices.add(len(verts))
    mesh.vertices.foreach_set("co", verts.ravel())
    mesh.loops.add(len(faces) * 3)
    mesh.loops.foreach_set("vertex_index", faces.ravel())
    mesh.polygons.add(len(faces))
    mesh.polygons.foreach_set("loop_start", np.arange(0, len(faces) * 3, 3, dtype=np.int32))
    mesh.polygons.foreach_set("loop_total", np.full(len(faces), 3, np.int32))
    mesh.update()
    mesh.validate()
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    return o


def cap(scalp, forward, thick, line, rough, name, crown=None, parting=False):
    """The scalp thickened into hair: thin at the hairline (line moves it down the brow), rough with locks. crown:
    leave the top bare above that height (a balding head). parting: a furrow down the middle."""
    # the head's own points only: the face's object also holds loose ones (teeth, lashes) that would pull the middle
    # forward and leave a bare round at the back of the head
    used = {i for poly in scalp.data.polygons for i in poly.vertices}
    pts = [scalp.data.vertices[i].co.copy() for i in used]
    top = max(p.z for p in pts)
    near = [p for p in pts if p.z > top - 0.12]
    centre = sum(near, Vector()) / len(near)
    centre.z = top - 0.105
    side = forward.cross(Vector((0, 0, 1))).normalized()
    bm = bmesh.new()
    bm.from_mesh(scalp.data)
    depth = {}
    for v in bm.verts:
        d = v.co - centre
        n = d.normalized()
        edge = d.z / 0.1 - (0.22 - line + 0.78 * max(n.dot(forward), -0.75))          # above 0: under the hair
        if crown is not None and n.z > crown:
            edge = min(edge, (crown + 0.10 - n.z) * 4.0)
        if d.length < 0.19 and edge > 0.0:
            depth[v] = min(edge * 3.0, 1.0)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(v in depth for v in f.verts)], context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    grown = [(v.co.copy(), depth[v]) for v in bm.verts]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)          # the scalp has a patch that faces inwards: the hair would grow into the skull
    o = from_bmesh(bm, name)
    kd = KDTree(len(grown))
    for i, (p, _) in enumerate(grown):
        kd.insert(p, i)
    kd.balance()
    modify(o, "SOLIDIFY", thickness=thick, offset=1.0)
    bake(o)
    for v in o.data.vertices:
        p, i, dist = kd.find(v.co)
        if dist > thick * 0.5:                                     # the outer side
            k = grown[i][1]
            lift = rough * (1.0 + noise.noise(v.co * 60.0) + 0.4 * noise.noise(v.co * 150.0)) * k
            if parting:
                x = (v.co - centre).dot(side)
                lift -= thick * 0.55 * math.exp(-(x / 0.006) ** 2) * max(0.0, (v.co - centre).normalized().z)
            v.co += v.normal * (lift - thick * (1.0 - k))
    return o


def hair_parts(spec, head_world, scalp, forward):
    """Hair and beard as objects in the world: the groom's strands as a mass on a thin cap of scalp, or hair
    made here. scalp: the head's object (posed, frozen)."""
    data = lib()
    R, t = np.array(head_world)[:3, :3], np.array(head_world)[:3, 3]
    style, colour = spec["hair"]
    rng = np.random.default_rng(len(style) * 7 + len(colour))
    tone = np.array(HAIR[colour], np.float32)
    out = []
    palla = spec.get("palla")
    if spec.get("hood") or (palla and palla[1] == "head"):
        # under a hood or a veil the hair lies flat (a mass of it would push through the cloth)
        out.append((cap(scalp, forward, 0.004, 0.22, 0.0, "Hair"), tone))
    elif style in ("hadrian", "guarda", "guardb"):
        p = data["groom_" + style]
        p = p[rng.choice(len(p), min(len(p), 34000), replace=False)]
        out.append((spheres(p @ R.T + t, 0.0031, "Hair"), tone))
        # Hadrian's groom is a whole head of curls; the guards' is only what shows under a helmet (fringe, temples,
        # nape), so the crown gets a cap of its own
        if style == "hadrian":
            out.append((cap(scalp, forward, 0.004, 0.30, 0.0, "Scalp"), tone * 0.8))
        else:
            out.append((cap(scalp, forward, 0.006, 0.22, 0.003, "Crown"), tone))
    elif style == "bald":
        out.append((cap(scalp, forward, 0.007, -0.10, 0.004, "Hair", crown=0.62), tone))        # a wreath of hair round a bare crown
    elif style == "bun":
        # a woman's hair: parted, drawn back over the ears into a knot at the nape
        out.append((cap(scalp, forward, 0.008, 0.16, 0.004, "Hair", parting=True), tone))
        back = Vector(np.array([0.045, 0.105, 0.0]) @ R.T + t)               # behind and a little above the head bone
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.044)
        for v in bm.verts:
            p = Vector((v.co.x * 1.05, v.co.y * 0.80, v.co.z * 0.95))
            v.co = p + p.normalized() * 0.004 * noise.noise(p * 90.0) + back
        out.append((from_bmesh(bm, "Bun"), tone))
    if spec.get("beard"):
        p = data["groom_beard"]
        p = p[rng.choice(len(p), min(len(p), 14000), replace=False)]
        out.append((spheres(p @ R.T + t, 0.0024, "Beard"), np.array(HAIR[spec["beard"]], np.float32)))
    return out


# ------------------------------------------------------------------------------------------------ dress

def cloth(o, last, pin=None, shrink=None, stiff=8.0, bend=0.12, mass=0.15):
    c = modify(o, "CLOTH")
    s = c.settings
    s.quality, s.mass, s.air_damping = 10, mass, 2.0
    s.tension_stiffness = s.compression_stiffness = stiff
    s.shear_stiffness, s.bending_stiffness = stiff * 0.5, bend
    if pin:
        s.vertex_group_mass = pin
    if shrink:
        s.vertex_group_shrink, s.shrink_min, s.shrink_max = shrink[0], 0.0, shrink[1]
    c.collision_settings.distance_min, c.collision_settings.collision_quality = 0.008, 4
    c.collision_settings.use_self_collision = False
    c.point_cache.frame_start, c.point_cache.frame_end = 1, last
    return c


def collider(o, friction=25.0):
    modify(o, "COLLISION")
    o.collision.thickness_outer, o.collision.cloth_friction, o.collision.damping = 0.010, friction, 0.8


def tunic(centre, length, waist, wide=1.0, stripes=0.0):
    """A sleeveless tunic before it falls: a flat yoke with the neck hole, a wide tube below it with an armhole
    either side, widening to the hem. The band at the waist is marked to shrink (the belt); the two purple
    stripes, front and back, are marked where they run down from the shoulders."""
    around, rx, ry, top = 112, 0.225 * wide, 0.19 * wide, 1.50
    rings = 6
    rows = int(length / 0.018)
    bm = bmesh.new()
    loops = []
    for r in range(rings + 1):                                   # the yoke, from the neck hole out
        t = r / rings
        loops.append([bm.verts.new((centre.x + math.cos(a) * (0.085 + (rx - 0.085) * t), centre.y + 0.02 * (1 - t) + math.sin(a) * (0.095 + (ry - 0.095) * t), top))
                      for a in (2 * math.pi * i / around for i in range(around))])
    for r in range(1, rows + 1):                                 # the tube
        z = top - length * r / rows
        k = 1.0 + 0.30 * min(max((waist - z) / max(waist - (top - length), 0.01), 0.0), 1.0)
        loops.append([bm.verts.new((centre.x + math.cos(a) * rx * k, centre.y + math.sin(a) * ry * k, z))
                      for a in (2 * math.pi * i / around for i in range(around))])
    for r in range(len(loops) - 1):
        for i in range(around):
            a = 2 * math.pi * (i + 0.5) / around
            z = (loops[r][i].co.z + loops[r + 1][i].co.z) / 2
            if r >= rings and z > 1.24 and abs(math.sin(a)) < 0.50:      # the armholes
                continue
            bm.faces.new((loops[r][i], loops[r][(i + 1) % around], loops[r + 1][(i + 1) % around], loops[r + 1][i]))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    o = from_bmesh(bm, "Tunic")
    belt = o.vertex_groups.new(name="belt")
    stripe = o.data.attributes.new("stripe", "FLOAT", "POINT")
    for v in o.data.vertices:
        w = 1.0 - min(abs(v.co.z - waist) / 0.05, 1.0)
        if w > 0.0:
            belt.add([v.index], w * w * (3.0 - 2.0 * w), "REPLACE")
        stripe.data[v.index].value = 1.0 if stripes and abs(abs(v.co.x - centre.x) - 0.075) < stripes else 0.0
    return o


def wrap(centre, wide):
    """A toga's wrap before it falls: a band of cloth round the body, its upper edge lying on the left shoulder
    and passing under the right arm, the cloth below it outside the left arm. The edge on the shoulder is pinned."""
    around, rows = 128, int(wide / 0.02)
    bm = bmesh.new()
    loops = []
    for j in range(rows + 1):
        row = []
        for i in range(around):
            a = 2 * math.pi * i / around
            left = max(math.cos(a), 0.0) ** 2
            k = 1.0 - 0.66 * math.exp(-j / 2.5) * left                      # the upper edge drawn in onto the shoulder
            row.append(bm.verts.new((centre.x + 0.38 * math.cos(a) * k, centre.y + 0.30 * math.sin(a), 1.335 + 0.165 * math.cos(a) - wide * j / rows)))
        loops.append(row)
    for j in range(rows):
        for i in range(around):
            bm.faces.new((loops[j][i], loops[j][(i + 1) % around], loops[j + 1][(i + 1) % around], loops[j + 1][i]))
    o = from_bmesh(bm, "Toga")
    o.vertex_groups.new(name="pin").add([v.index for v in o.data.vertices if v.co.z > 1.47 and v.co.x > centre.x + 0.08], 1.0, "REPLACE")
    return o


def round_cloak(centre, length):
    """A paenula before it falls: a round of cloth with the neck hole, lying just over the shoulders."""
    around, rows, top = 120, int(length / 0.02), 1.515
    bm = bmesh.new()
    loops = [[bm.verts.new((centre.x + math.cos(2 * math.pi * i / around) * r * 1.05, centre.y + 0.01 + math.sin(2 * math.pi * i / around) * r, top + 0.03 * (r - 0.09)))
              for i in range(around)] for r in (0.09 + (length - 0.09) * k / rows for k in range(rows + 1))]
    for r in range(rows):
        for i in range(around):
            bm.faces.new((loops[r][i], loops[r][(i + 1) % around], loops[r + 1][(i + 1) % around], loops[r + 1][i]))
    return from_bmesh(bm, "Cloak")


def sheet(name, centre, wide, long, z, nx=64, ny=84, front=0.0, notch=0.0):
    """A rectangle of cloth above the figure: wide across, long from its front edge (at centre.y - front) back.
    notch: a hollow for the neck in the middle (a shawl laid on the shoulders)."""
    bm = bmesh.new()
    grid = [[bm.verts.new((centre.x + (i / nx - 0.5) * wide, centre.y - front + j / ny * long, z)) for i in range(nx + 1)] for j in range(ny + 1)]
    for j in range(ny):
        for i in range(nx):
            mid = (grid[j][i].co + grid[j + 1][i + 1].co) / 2
            if notch and abs(mid.x - centre.x) < notch and mid.y < centre.y + notch * 0.8:
                continue
            bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    return from_bmesh(bm, name)


def finish_cloth(o, thick=0.008, smooth=3):
    for kind, more in (("SUBSURF", dict(levels=1)), ("SMOOTH", dict(factor=0.5, iterations=smooth)), ("SOLIDIFY", dict(thickness=thick, offset=1.0))):
        modify(o, kind, **more)
    bake(o)


def drape(solid, o, frames=70, floor=None, pin=None, off=0.010):
    """Let a cloth fall on the finished figure (joined and reduced, standing still), kept off it by so much."""
    scene = bpy.context.scene
    bpy.ops.object.select_all(action="DESELECT")
    copies = []
    for src in solid:
        if len(src.data.polygons) > 150000:
            continue                    # the mass of hair: it would take all the triangles the reduction leaves
        c = src.copy()
        c.data = src.data.copy()
        scene.collection.objects.link(c)
        c.select_set(True)
        copies.append(c)
    bpy.context.view_layer.objects.active = copies[0]
    bpy.ops.object.join()
    under = bpy.context.view_layer.objects.active
    modify(under, "DECIMATE", ratio=min(1.0, 45000 / max(len(under.data.polygons), 1)))
    bake(under)
    collider(under, 40.0)
    under.collision.thickness_outer = off
    cloth(o, frames, pin=pin, stiff=6.0, bend=0.20, mass=0.12)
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
    finish_cloth(o, 0.009, 6)
    return o


# ------------------------------------------------------------------------------------------------ the two makes

def texture(name):
    img = bpy.data.images.load(os.path.join(EMPEROR, "textures", TEXTURES[name]), check_existing=True)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)[..., :3]
    return np.where(px <= 0.04045, px / 12.92, ((px + 0.055) / 1.055) ** 2.4)         # to linear


def read_weights(o, bones):
    """The four strongest bones of every point: indices into bones and weights."""
    names = {g.index: g.name for g in o.vertex_groups}
    index = {b: i for i, b in enumerate(bones)}
    n = len(o.data.vertices)
    idx, wts = np.zeros((n, 4), np.int32), np.zeros((n, 4), np.float32)
    for v in o.data.vertices:
        best = sorted(((g.weight, index[names[g.group]]) for g in v.groups if names[g.group] in index), reverse=True)[:4]
        for k, (w, b) in enumerate(best):
            idx[v.index, k], wts[v.index, k] = b, w
    return idx, wts / np.maximum(wts.sum(1, keepdims=True), 1e-6)


def hadrian(spec, state):
    """A togate figure from Hadrian's seated body; state 1 stands up with the toga falling as cloth."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=HADRIAN)
    scene = bpy.context.scene
    arm = next(o for o in scene.objects if o.type == "ARMATURE")
    bpy.data.objects.remove(next(o for o in scene.objects if "Wreath" in o.name))
    obj = {k: next(o for o in scene.objects if o.type == "MESH" and k in o.name) for k in ("Body", "Face", "Shoes", "Toga", "Tunic")}
    mixed, skin_of = mixed_head(spec)
    rest_head = np.array(bone_frame(arm, "head"))
    obj["Face"].data.vertices.foreach_set("co", (mixed @ rest_head[:3, :3].T + rest_head[:3, 3]).astype(np.float32).ravel())
    obj["Face"].data.update()
    # the stripes, where the tunic's front and back lie either side of the middle (in the rest pose)
    stripe = obj["Tunic"].data.attributes.new("stripe", "FLOAT", "POINT")
    if spec.get("stripes"):
        for v in obj["Tunic"].data.vertices:
            stripe.data[v.index].value = 1.0 if abs(abs(v.co.x) - 0.075) < spec["stripes"] else 0.0
    steps = spec["cheer"] if state else spec["rest"]
    if state:
        toga = obj["Toga"]
        # lighter cloth for the simulation, pinned where it lies on the left shoulder and the upper back
        bpy.ops.object.select_all(action="DESELECT")
        bpy.context.view_layer.objects.active = toga
        toga.select_set(True)
        d = toga.modifiers.new("reduce", "DECIMATE")
        d.ratio = 0.22
        bpy.ops.object.modifier_move_to_index(modifier="reduce", index=0)
        bpy.ops.object.modifier_apply(modifier="reduce")
        pin = toga.vertex_groups.new(name="pin")
        for v in toga.data.vertices:
            w = min(max((v.co.z - 0.98) / 0.06, 0.0), 1.0) * (1.0 if v.co.x > -0.02 or v.co.y > 0.05 else 0.0)
            if w > 0.0:
                pin.add([v.index], w, "REPLACE")
        for k in ("Body", "Tunic", "Shoes"):
            collider(obj[k])
        last = 96
        cloth(toga, last, pin="pin", stiff=10.0, bend=0.5, mass=0.3)
        scene.frame_start, scene.frame_end = 1, last
        for f in range(1, last + 1):
            t = min(max((f - 6) / 50.0, 0.0), 1.0)
            pose(arm, STAND_UP + steps, t * t * (3.0 - 2.0 * t))
            scene.frame_set(f)
    else:
        pose(arm, steps)
    return arm, obj, skin_of


def body(spec, state):
    """A figure from the gladiators' whole body, dressed by cloth simulation; state 0 sits down unless it is of the roof."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=BODY)
    scene = bpy.context.scene
    arm = next(o for o in scene.objects if o.type == "ARMATURE")
    whole = next(o for o in scene.objects if o.name.endswith("LOD0"))
    proxy = next(o for o in scene.objects if o.name.endswith("LOD1"))          # what the cloth falls on
    for o in [o for o in scene.objects if o.type == "MESH" and o not in (whole, proxy)]:
        bpy.data.objects.remove(o)
    woman, girth = spec.get("woman", False), spec.get("girth", 1.0)
    for o in (whole, proxy):
        # the shape, in the mesh's own centimetres: a belly, or a woman's bust, waist and hips
        for v in o.data.vertices:
            p = v.co
            if girth != 1.0 and 90.0 < p.z < 135.0 and abs(p.x) < 22.0:
                k = math.exp(-((p.z - 108.0) / 16.0) ** 2) * (girth - 1.0)
                v.co = Vector((p.x * (1.0 + k), (p.y - 2.0) * (1.0 + 1.6 * k if p.y < 2.0 else 1.0 + k) + 2.0, p.z))
            if woman:
                p = v.co
                bust = sum(math.exp(-(((p.x - s * 8.5) / 6.0) ** 2 + ((p.z - 127.5) / 6.5) ** 2)) for s in (-1, 1)) if p.y < 0.0 else 0.0
                hips = math.exp(-((p.z - 94.0) / 10.0) ** 2) * min(abs(p.x) / 15.0, 1.0)
                waist = math.exp(-((p.z - 112.0) / 7.0) ** 2) if abs(p.x) < 24.0 else 0.0
                v.co = Vector((p.x * (1.0 + 0.10 * hips - 0.07 * waist), p.y - 4.2 * bust - 1.0 * hips * (1.0 if p.y > 2.0 else 0.0), p.z))
    # its own head gives way to one of the three faces, riding on the head bone
    names = {g.index: g.name for g in whole.vertex_groups}
    bm = bmesh.new()
    bm.from_mesh(whole.data)
    deform = bm.verts.layers.deform.verify()
    gone = [v for v in bm.verts if v.co.z > 152.0 and abs(v.co.x) < 16.0 and abs(v.co.y) < 22.0 and
            (v.co.z > 156.0 or sum(w for g, w in v[deform].items() if "FACIAL" in names[g] or names[g] == "head") > 0.55)]
    bmesh.ops.delete(bm, geom=gone, context="VERTS")
    bm.to_mesh(whole.data)
    bm.free()
    mixed, skin_of = mixed_head(spec)
    rest_head = np.array(bone_frame(arm, "head"))
    face = new_object("Face", mixed @ rest_head[:3, :3].T + rest_head[:3, 3], lib_face()["tris"])
    face.vertex_groups.new(name="head").add(list(range(len(mixed))), 1.0, "REPLACE")
    modify(face, "ARMATURE", object=arm)
    collider(proxy)
    centre = Vector(((arm.matrix_world @ arm.pose.bones["neck_01"].head).x, -0.005, 0.0))
    dress = {}
    if "tunic" in spec or "stola" in spec:
        length, waist = spec.get("tunic") or spec["stola"]
        dress["Tunic"] = tunic(centre, length, waist, wide=1.0 if "tunic" in spec else 0.96, stripes=spec.get("stripes", 0.0))
    if "cloak" in spec:
        dress["Cloak"] = round_cloak(centre, spec["cloak"])
    seated = state == 0 and spec["cls"] != "roof"
    steps = (SIT_DOWN if seated else []) + (spec["cheer"] if state else spec["rest"])
    if seated:
        # the step it sits on and the one its feet stand on (the sitting pose puts the pelvis 0.42 m back)
        seat = new_object("Seat", [(-0.9, 0.17, 0.0), (0.9, 0.17, 0.0), (0.9, 1.3, 0.0), (-0.9, 1.3, 0.0), (-0.9, 0.17, 0.44), (0.9, 0.17, 0.44),
                                   (0.9, 1.3, 0.44), (-0.9, 1.3, 0.44)], [(4, 5, 6, 7), (0, 1, 5, 4)])
        floor = new_object("Floor", [(-0.9, -1.2, 0.0), (0.9, -1.2, 0.0), (0.9, 0.17, 0.0), (-0.9, 0.17, 0.0)], [(0, 1, 2, 3)])
        for o in (seat, floor):
            collider(o, 10.0)
    last = 110 if seated else 95
    for name, o in dress.items():
        cloth(o, last, shrink=("belt", 0.36) if name == "Tunic" else None, bend=0.12 if name == "Tunic" else 0.35,
              mass=0.15 if name == "Tunic" else 0.3)
    scene.frame_start, scene.frame_end = 1, last
    for f in range(1, last + 1):
        t = min(max((f - 28) / (55.0 if seated else 42.0), 0.0), 1.0)          # the dress settles, then the figure takes its pose
        pose(arm, steps, t * t * (3.0 - 2.0 * t))
        scene.frame_set(f)
    for o in dress.values():
        bake(o)
    for o in [o for o in scene.objects if o.name in ("Seat", "Floor")] + [proxy]:
        bpy.data.objects.remove(o)
    return arm, dict(Body=whole, Face=face, **dress), skin_of


# ------------------------------------------------------------------------------------------------ one skin

DIRECTIONS = [Vector(d).normalized() for d in ((x, y, z) for x in (-1, 0, 1) for y in (-1, 0, 1) for z in (-1, 0, 1)) if any(d)]


def outer_skin(o):
    """Keep what can be seen from outside. The remesh also skins every hollow: the inside of the tunic, the mouth,
    the space between toga and tunic. A face is hidden if no ray from it gets away; hidden faces are removed where
    they form a large patch (not the bottom of a fold) or a whole loose piece."""
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm)
    hidden = set()
    for f in bm.faces:
        n, c = f.normal, f.calc_center_median()
        start = c + n * 0.003
        if not any(d.dot(n) > 0.15 and bvh.ray_cast(start, d, 3.0)[0] is None for d in [n] + DIRECTIONS):
            hidden.add(f.index)
    drop, seen = [], set()
    for i in hidden:
        if i in seen:
            continue
        stack, patch = [bm.faces[i]], []
        seen.add(i)
        while stack:
            f = stack.pop()
            patch.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index in hidden and g.index not in seen:
                        seen.add(g.index)
                        stack.append(g)
        if len(patch) > 1500:
            drop += [f for f in patch if all(g.index in hidden for e in f.edges for g in e.link_faces)]
    bmesh.ops.delete(bm, geom=drop, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    seen, islands = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, island = [v], []
        seen.add(v.index)
        while stack:
            a = stack.pop()
            island.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b.index not in seen:
                    seen.add(b.index)
                    stack.append(b)
        islands.append(island)
    islands.sort(key=len, reverse=True)
    bmesh.ops.delete(bm, geom=[v for island in islands[1:] for v in island if len(island) < 4000], context="VERTS")
    bm.to_mesh(o.data)
    bm.free()


def barycentric(p, a, b, c):
    v0, v1, v2 = b - a, c - a, p - a
    d00, d01, d11 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1)
    d20, d21 = (v2 * v0).sum(1), (v2 * v1).sum(1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-12)
    v = np.clip((d11 * d20 - d01 * d21) / den, 0.0, 1.0)
    w = np.clip((d00 * d21 - d01 * d20) / den, 0.0, 1.0)
    u = np.clip(1.0 - v - w, 0.0, 1.0)
    out = np.stack((u, v, w), 1)
    return out / np.maximum(out.sum(1, keepdims=True), 1e-6)


def doubled(a, count):
    """Per-point data of a sheet after it was thickened: the second skin's points follow the first's in the same order."""
    if a is None or len(a) == count:
        return a
    return np.concatenate([a, a]) if len(a) * 2 == count else None


def figure(index, state, want_preview):
    spec = V[index]
    if spec["base"] == "hadrian" and state == 1:
        # Standing, a togate figure is made the other way: the whole body in a long tunic with the wrap dropped on
        # it. (Tried: Hadrian's skeleton stands up while his toga falls again as cloth; it came out crumpled.)
        left = [] if any(step[0].endswith("arm_l") for step in spec["cheer"]) else REST_L          # the arm hangs under the cloth unless the pose lifts it
        spec = dict(spec, base="body", tunic=(1.22, 1.10), toga=1.0, cheer=spec["cheer"] + left)
    is_body = spec["base"] == "body"
    arm, obj, skin_of = (body if is_body else hadrian)(spec, state)
    scene = bpy.context.scene
    seated = state == 0 and spec["cls"] != "roof"
    bones = [pb.name for pb in arm.pose.bones]
    # --- the parts as they stand now, with their weights; the skeleton stays for the offsets
    parts = []
    for name, o in obj.items():
        p = dict(name=name, o=o, kind="cloth" if name in ("Tunic", "Toga", "Cloak") else "skin")
        if len(o.vertex_groups) > 3 or name == "Face":
            p["weights"] = read_weights(o, bones)
        bake(o)
        freeze(o)
        if name in ("Body", "Face") and not is_body and o.data.uv_layers.active:
            tris, loops = triangles(o)
            raw = np.empty(len(o.data.loops) * 2, np.float32)
            o.data.uv_layers.active.data.foreach_get("uv", raw)
            p["uv"] = raw.reshape(-1, 2)[loops]
        parts.append(p)
    rec = {p["name"]: p for p in parts}
    P0 = bone_matrices(arm)
    head_world = bone_frame(arm, "head")
    face = rec["Face"]
    if is_body:
        face["uv"], face["eye"] = lib_face()["uv"], lib_face()["eye"]
    else:
        # Hadrian's own face object: what lies inside the head goes (the points stay, so the weights still fit)
        me = face["o"].data
        slots = [i for i, m in enumerate(me.materials) if m and any(k in m.name for k in INSIDE_HEAD)]
        eyes = [i for i, m in enumerate(me.materials) if m and m.name in ("EyeLeft", "EyeRight")]
        slot = np.empty(len(me.loop_triangles), np.int32)
        me.loop_triangles.foreach_get("material_index", slot)
        keep = ~np.isin(slot, slots)
        face["uv"], face["eye"] = face["uv"][keep], np.isin(slot, eyes)[keep]
        bm = bmesh.new()
        bm.from_mesh(me)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in slots], context="FACES_ONLY")
        bm.to_mesh(me)
        bm.free()
    # which way the face looks: from the middle of the head to between the eyes, level (the head bones of the two
    # skeletons do not agree on it)
    fp, ft = points(face["o"]), triangles(face["o"])[0]
    eyes = fp[np.unique(ft[face["eye"]])].mean(0) if len(face["eye"]) == len(ft) and face["eye"].any() else None
    skull = fp[np.unique(ft)]
    skull = skull[skull[:, 2] > skull[:, 2].max() - 0.20].mean(0)
    forward = Vector((float(eyes[0] - skull[0]), float(eyes[1] - skull[1]), 0.0)).normalized() if eyes is not None else Vector((0.0, -1.0, 0.0))
    print("face looks", tuple(round(c, 2) for c in forward), "head bone -y", tuple(round(c, 2) for c in (head_world.to_3x3() @ Vector((0.0, -1.0, 0.0)))))
    # --- hair, shoes
    for o, tone in hair_parts(spec, head_world, face["o"], forward):
        parts.append(dict(name=o.name, o=o, kind="hair", colour=tone))
    body_o = rec["Body"]["o"]
    low = min(v.co.z for v in body_o.data.vertices)
    if "Shoes" in rec:
        rec["Shoes"]["kind"] = "shoes"
        modify(rec["Shoes"]["o"], "SOLIDIFY", thickness=0.004, offset=1.0)
        bake(rec["Shoes"]["o"])
    else:
        # shoes: the foot's own skin, thickened
        idx, wts = rec["Body"]["weights"]
        footish = np.array([any(k in b for k in ("foot", "ball", "toe")) for b in bones])
        foot = (wts * footish[idx]).sum(1)
        bm = bmesh.new()
        bm.from_mesh(body_o.data)
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if not all(foot[v.index] > 0.5 or v.co.z < low + 0.07 for v in f.verts)], context="FACES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        shoes = from_bmesh(bm, "Shoes")
        modify(shoes, "SOLIDIFY", thickness=0.007, offset=1.0)
        modify(shoes, "SMOOTH", factor=0.6, iterations=6)
        bake(shoes)
        parts.append(dict(name="Shoes", o=shoes, kind="shoes"))
    for name in ("Tunic", "Toga", "Cloak"):
        if name in rec:
            if is_body:
                finish_cloth(rec[name]["o"])
            else:
                modify(rec[name]["o"], "SOLIDIFY", thickness=0.008, offset=1.0)
                bake(rec[name]["o"])
            rec[name]["outer"] = name != "Tunic"
    # --- cloths that fall on the finished figure
    solid = [p["o"] for p in parts]
    top = max(v.co.z for v in face["o"].data.vertices)
    crown = [v.co for v in face["o"].data.vertices if v.co.z > top - 0.03]
    cx, cy = sum(p.x for p in crown) / len(crown), sum(p.y for p in crown) / len(crown)
    if "palla" in spec:
        size, how = spec["palla"]
        if how == "head":
            o = sheet("Palla", Vector((cx, cy, 0.0)), 1.15 * size, 1.45 * size, top + 0.012, front=0.085)
            o.vertex_groups.new(name="pin").add([v.index for v in o.data.vertices if (v.co.x - cx) ** 2 + (v.co.y - cy) ** 2 < 0.045 ** 2], 1.0, "REPLACE")
            drape(solid, o, floor=low + 0.02, pin="pin")
        else:
            neck = arm.matrix_world @ arm.pose.bones["neck_01"].head
            o = sheet("Palla", Vector((neck.x, neck.y, 0.0)), 1.5 * size, 1.25 * size, neck.z + 0.06, front=0.42, notch=0.085)
            drape(solid, o, floor=low + 0.02)
        parts.append(dict(name="Palla", o=o, kind="cloth", outer=True))
        solid.append(o)
    if "toga" in spec:
        # Standing, the toga is shown by its fall from the left shoulder: a long breadth of cloth laid over the shoulder
        # and the arm, hanging to the shins before and behind. (Tried: a band round the body, over the left shoulder and
        # under the right arm, left to fall; it crumpled into rags against the tunic, twice.)
        neck = arm.matrix_world @ arm.pose.bones["neck_01"].head
        o = sheet("Toga", Vector((neck.x + 0.43, neck.y, 0.0)), 0.66, 2.5 * spec["toga"], neck.z + 0.075, nx=40, ny=128, front=1.25 * spec["toga"])
        o.vertex_groups.new(name="pin").add([v.index for v in o.data.vertices if abs(v.co.y - neck.y) < 0.035 and v.co.x < neck.x + 0.27], 1.0, "REPLACE")
        drape(solid, o, frames=90, floor=low + 0.02, pin="pin", off=0.014)
        parts.append(dict(name="Toga", o=o, kind="cloth", outer=True))
        solid.append(o)
    if "hood" in spec:
        o = sheet("Hood", Vector((cx, cy, 0.0)), 0.80 * spec["hood"], 0.85 * spec["hood"], top + 0.012, nx=48, ny=52, front=0.09)
        o.vertex_groups.new(name="pin").add([v.index for v in o.data.vertices if (v.co.x - cx) ** 2 + (v.co.y - cy) ** 2 < 0.045 ** 2], 1.0, "REPLACE")
        drape(solid, o, floor=low + 0.02, pin="pin")
        parts.append(dict(name="Hood", o=o, kind="cloth", outer=True))
    # --- the figure's frame: forward (-y here) to +x, its left to +y; the origin at the seat, the feet STEP below
    if seated:
        origin = Vector((0.0, (arm.matrix_world @ arm.pose.bones["pelvis"].head).y + 0.03, low + STEP))
    else:
        feet = [arm.matrix_world @ arm.pose.bones[b].head for b in ("foot_l", "foot_r")]
        origin = Vector((0.0, (feet[0].y + feet[1].y) / 2 + STAND_FORWARD - 0.02, low + STEP))
    size = spec.get("size", 1.0)
    frame = Matrix.Diagonal((size, size * (0.90 if spec.get("woman") else 1.0), size, 1.0)) @ Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Translation(-origin)
    F = np.array(frame)
    for p in parts:
        o = p["o"]
        o.data.transform(frame @ o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
        p["pts"], p["tris"] = points(o), triangles(o)[0]
        p["tree"] = BVHTree.FromPolygons([tuple(v) for v in p["pts"]], [tuple(t) for t in p["tris"]])
        if "stripe" in o.data.attributes and o.data.attributes["stripe"].domain == "POINT" and len(o.data.attributes["stripe"].data) == len(p["pts"]):
            p["stripe"] = np.empty(len(p["pts"]), np.float32)
            o.data.attributes["stripe"].data.foreach_get("value", p["stripe"])
        if "weights" in p:
            p["weights"] = tuple(doubled(a, len(p["pts"])) for a in p["weights"])
            if p["weights"][0] is None:
                p["weights"] = None
    update()
    bpy.ops.object.select_all(action="DESELECT")
    for p in parts:
        p["o"].select_set(True)
    bpy.context.view_layer.objects.active = parts[0]["o"]
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = "Skin"
    o.data.materials.clear()
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0002)
    bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary], sides=0)
    bm.to_mesh(o.data)
    bm.free()
    modify(o, "REMESH", mode="VOXEL", voxel_size=VOXEL, use_smooth_shade=True)
    bake(o)
    outer_skin(o)
    modify(o, "SMOOTH", factor=0.5, iterations=2)
    bake(o)
    for poly in o.data.polygons:
        poly.use_smooth = True
    hi, hi_tris = points(o), triangles(o)[0]
    normals = np.empty(len(hi) * 3, np.float32)
    o.data.vertices.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    # --- paint and weights from the nearest part (an outer garment and hair lie on top of what they touch)
    n = len(hi)
    which, tri_of, dist = np.zeros(n, np.int32), np.zeros(n, np.int32), np.full(n, 9.0, np.float32)
    hit = np.zeros((n, 3), np.float32)
    for k, p in enumerate(parts):
        off = 0.012 if p.get("outer") else 0.004 if p["kind"] in ("hair", "shoes") else 0.0
        find = p["tree"].find_nearest
        for i in range(n):
            loc, _, t, d = find(hi[i], 0.05)                # with a reach: a search without one crawls through the mass of hair
            if d is not None and d - off < dist[i]:
                dist[i], which[i], tri_of[i] = d - off, k, t
                hit[i] = loc
    colour, dress = np.zeros((n, 3), np.float32), np.zeros(n, np.float32)
    w_idx, w_wt = np.zeros((n, 12), np.int32), np.zeros((n, 12), np.float32)
    has_w = np.zeros(n, bool)
    fw = np.array(frame.to_3x3() @ forward)
    fw /= np.linalg.norm(fw)
    for k, p in enumerate(parts):
        m = which == k
        if not m.any():
            continue
        name = p["name"]
        tri = p["tris"][tri_of[m]]
        bary = barycentric(hit[m], p["pts"][tri[:, 0]], p["pts"][tri[:, 1]], p["pts"][tri[:, 2]])
        if p["kind"] == "skin":
            key = skin_of if name == "Face" else (None if is_body else "hadrian_body")
            if key and p.get("uv") is not None and len(p["uv"]) == len(p["tris"]):
                img = texture(key)
                uv = (p["uv"][tri_of[m]] * bary[:, :, None]).sum(1)
                x = np.clip((uv[:, 0] % 1.0) * img.shape[1], 0, img.shape[1] - 1).astype(int)
                y = np.clip((uv[:, 1] % 1.0) * img.shape[0], 0, img.shape[0] - 1).astype(int)
                col = img[y, x].astype(np.float32)
            else:
                col = np.tile(np.array(SKIN_BODY, np.float32), (int(m.sum()), 1))
            if name == "Face" and len(p["eye"]) == len(p["tris"]):
                eye = p["eye"][tri_of[m]]
                if eye.any():
                    # the eyes: white, with a dark iris where the ball looks forward
                    pe = hi[m][eye]
                    mid = np.median(pe[:, 1])
                    where = np.where(eye)[0]
                    for side in (-1, 1):
                        sel = (pe[:, 1] - mid) * side > 0
                        if sel.any():
                            c = pe[sel].mean(0) - fw * 0.004
                            ahead = ((pe[sel] - c) / np.maximum(np.linalg.norm(pe[sel] - c, axis=1, keepdims=True), 1e-6)) @ fw
                            col[where[sel]] = np.where(ahead > 0.78, 0.03, 0.38)[:, None] * np.array([[1.0, 0.97, 0.93]], np.float32)
            colour[m], dress[m] = col, SKIN_TONE
            if name == "Face" and len(p["eye"]) == len(p["tris"]):
                dress[np.where(m)[0][p["eye"][tri_of[m]]]] = OWN
        elif p["kind"] == "hair":
            g = np.array([0.92 + 0.16 * noise.noise(Vector(q) * 45.0) for q in hi[m]], np.float32)[:, None]
            colour[m], dress[m] = p["colour"][None, :] * g, HAIR_TONE
            if spec.get("hood") or spec.get("palla", (0, ""))[1] == "head":
                # under a veil or a hood the hair behind the ears is covered: where it pokes through the cloth it is cloth
                back = np.where(m)[0][hi[m][:, 0] < float((F @ np.append(np.array(head_world.translation), 1.0))[0]) - 0.01]
                colour[back], dress[back] = np.array(WOOL, np.float32), OUTER
        elif p["kind"] == "shoes":
            colour[m], dress[m] = np.array(LEATHER[spec.get("shoes", "brown")], np.float32)[None, :], OWN
        else:
            colour[m], dress[m] = np.array(WOOL, np.float32)[None, :], OUTER if p.get("outer") else GARMENT
            if p.get("stripe") is not None:
                idx = np.where(m)[0][(p["stripe"][tri] * bary).sum(1) > 0.5]
                colour[idx], dress[idx] = np.array(PURPLE, np.float32), OWN
        if p.get("weights") is not None:
            idx, wts = p["weights"]
            w_idx[m] = idx[tri].reshape(-1, 12)
            w_wt[m] = (wts[tri] * bary[:, :, None]).reshape(-1, 12)
            has_w[m] = True
    # the body's skin takes the face's tone (the faces have their own textures, the whole body a plain colour, and
    # Hadrian's body its own: arms paler than the face read as gloves)
    k_face = [k for k, p in enumerate(parts) if p["name"] == "Face"][0]
    k_body = [k for k, p in enumerate(parts) if p["name"] == "Body"][0]
    of_face, of_body = (which == k_face) & (dress == SKIN_TONE), (which == k_body) & (dress == SKIN_TONE)
    if of_face.any() and of_body.any():
        colour[of_body] *= (np.median(colour[of_face], 0) / np.maximum(np.median(colour[of_body], 0), 1e-3))[None, :]
    # under cloth the body's skin is cloth (the tunics were cut to be worn under more, and the skin shows through)
    cloth_trees = [p["tree"] for p in parts if p["kind"] == "cloth"]
    free_bones = np.array([any(k in b for k in FREE_OF_CLOTH) for b in bones])
    body_k = [k for k, p in enumerate(parts) if p["name"] == "Body"][0]
    for i in np.where((which == body_k) & ((w_wt * free_bones[w_idx]).sum(1) < 0.3))[0]:
        if any(t.find_nearest(hi[i], 0.03)[3] is not None for t in cloth_trees):
            colour[i], dress[i] = WOOL, GARMENT
    # the same for the face's own neck and collar, which reach down under the dress
    face_k = [k for k, p in enumerate(parts) if p["name"] == "Face"][0]
    collar = float((F @ np.append(np.array(head_world.translation), 1.0))[2]) - 0.085          # below the chin
    for i in np.where((which == face_k) & (hi[:, 2] < collar))[0]:
        if any(t.find_nearest(hi[i], 0.03)[3] is not None for t in cloth_trees):
            colour[i], dress[i] = WOOL, GARMENT
    # the brows: the groom's strands darken the face under them
    brows = lib()["groom_brows"] @ np.array(head_world)[:3, :3].T + np.array(head_world)[:3, 3]
    brows = brows[::4] @ F[:3, :3].T + F[:3, 3]
    kd = KDTree(len(brows))
    for i, q in enumerate(brows):
        kd.insert(q, i)
    kd.balance()
    hair_tone = np.array(HAIR[spec["hair"][1]], np.float32)
    for i in np.where(which == face_k)[0]:
        if kd.find(hi[i])[2] < 0.0045:
            colour[i] = colour[i] * 0.35 + hair_tone * 0.5
    # Where hair and beard meet the skin the one runs into the other over a centimetre or two: a hard border reads
    # as a cap or a mask. Hair close to bare skin lets the skin through, skin close to hair is shaded by it.
    hair_kinds = [k for k, p in enumerate(parts) if p["kind"] == "hair"]
    hairy = np.where(np.isin(which, hair_kinds) & (dress == HAIR_TONE))[0]
    bare = np.where((which == face_k) & (dress == SKIN_TONE))[0][::2]
    if len(hairy) and len(bare):
        kd_skin, kd_hair = KDTree(len(bare)), KDTree(len(hairy[::2]))
        for j, i in enumerate(bare):
            kd_skin.insert(hi[i], j)
        for j, i in enumerate(hairy[::2]):
            kd_hair.insert(hi[i], j)
        kd_skin.balance()
        kd_hair.balance()
        before = colour.copy()
        for i in hairy:
            _, j, d = kd_skin.find(hi[i])
            a = min(d / 0.014, 1.0)
            a = a * a * (3.0 - 2.0 * a)
            colour[i] = before[bare[j]] * (0.55 * (1.0 - a)) + before[i] * (0.45 + 0.55 * a)
        for i in np.where((which == face_k) & (dress == SKIN_TONE))[0]:
            _, j, d = kd_hair.find(hi[i])
            a = 1.0 - min(d / 0.009, 1.0)
            colour[i] = before[i] * (1.0 - 0.45 * a) + before[hairy[::2][j]] * (0.45 * a)
    # points without weights of their own (dropped cloth, hair) take those of the nearest point that has them
    owners = np.where(has_w)[0]
    kd = KDTree(len(owners))
    for j, i in enumerate(owners):
        kd.insert(hi[i], j)
    kd.balance()
    for i in np.where(~has_w)[0]:
        j = owners[kd.find(hi[i])[1]]
        w_idx[i], w_wt[i] = w_idx[j], w_wt[j]
    w_wt /= np.maximum(w_wt.sum(1, keepdims=True), 1e-6)
    # --- the two offsets: the skin under two small changes of pose
    inv = np.linalg.inv(np.stack([F @ P0[b] for b in bones]))
    saved = {pb.name: pb.matrix_basis.copy() for pb in arm.pose.bones}
    hom = np.concatenate([hi, np.ones((n, 1), np.float32)], 1)
    offsets = []
    for steps in (CHEER if state else IDLE):
        pose(arm, steps, reset=False)
        now = bone_matrices(arm)
        T = (np.stack([F @ now[b] for b in bones]) @ inv).astype(np.float32)                    # (bones, 4, 4)
        moved = np.zeros((n, 3), np.float32)
        for k in range(12):
            moved += w_wt[:, k:k + 1] * np.einsum("nij,nj->ni", T[w_idx[:, k]], hom)[:, :3]
        offsets.append(moved - hi)
        for pb in arm.pose.bones:
            pb.matrix_basis = saved[pb.name]
        update()
    # smooth the offsets over the skin, so that cloth bound to different limbs does not tear
    edges = np.concatenate([hi_tris[:, [0, 1]], hi_tris[:, [1, 2]], hi_tris[:, [2, 0]]])
    deg = np.bincount(edges.ravel(), minlength=n).astype(np.float32)[:, None]
    for d in offsets:
        for _ in range(12):
            acc = np.zeros_like(d)
            np.add.at(acc, edges[:, 0], d[edges[:, 1]])
            np.add.at(acc, edges[:, 1], d[edges[:, 0]])
            d[:] = 0.5 * d + 0.5 * acc / np.maximum(deg, 1.0)
    head_z = float((F @ np.append(np.array(head_world.translation), 1.0))[2]) - 0.10
    bpy.data.objects.remove(arm)
    if want_preview:
        preview(o, colour, index, state)
    # --- the near figure: fewer triangles, a texture layout that favours the head, the offsets in UV sets
    o.name = "Fig%02d_%d" % (index, state)
    modify(o, "DECIMATE", ratio=min(1.0, FACES / max(len(hi_tris), 1)))
    bake(o)
    for poly in o.data.polygons:
        poly.use_smooth = True
    unwrap(o, head_z)
    lo = points(o)
    kd = KDTree(n)
    for i in range(n):
        kd.insert(hi[i], i)
    kd.balance()
    nearest = np.array([kd.find(q)[1] for q in lo])
    d1, d2 = offsets[0][nearest], offsets[1][nearest]
    me = o.data
    vert = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vert)
    # Unreal turns v over on import (1 - v), so v is stored turned over here
    for k, (a, b) in enumerate(((d1[:, 0], d1[:, 1]), (d1[:, 2], d2[:, 0]), (d2[:, 1], d2[:, 2]))):
        me.uv_layers.new(name="Move%d" % (k + 1)).data.foreach_set("uv", np.stack((a[vert], 1.0 - b[vert]), 1).astype(np.float32).ravel())
    lo_tris, lo_loops = triangles(o)
    raw = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers[0].data.foreach_get("uv", raw)
    lo_n = np.empty(len(lo) * 3, np.float32)
    me.vertices.foreach_get("normal", lo_n)
    for d in ("fig", "near"):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
    np.savez_compressed(os.path.join(OUT, "fig", "v%02d_%d.npz" % (index, state)), p=hi, n=normals, tris=hi_tris, colour=colour, dress=dress,
                        d1=offsets[0], d2=offsets[1], lo=lo, lo_tris=lo_tris, lo_uv=raw.reshape(-1, 2)[lo_loops], lo_n=lo_n.reshape(-1, 3),
                        stands=np.array(0 if seated else 1), cls=np.array(spec["cls"]))
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, "near", "Fig%02d_%d.fbx" % (index, state)), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE", colors_type="NONE")
    print("figure %02d state %d (%s): skin %d points, near %d triangles, z %.2f..%.2f, forward %.2f..%.2f, across %.2f..%.2f, offsets %.3f %.3f m" % (
        index, state, spec["cls"], n, len(lo_tris), hi[:, 2].min(), hi[:, 2].max(), hi[:, 0].min(), hi[:, 0].max(), hi[:, 1].min(), hi[:, 1].max(),
        np.abs(offsets[0]).max(), np.abs(offsets[1]).max()))


def unwrap(o, head_z):
    """A texture layout for the near figure: the head's pieces 3 times the size of the rest."""
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(66.0), island_margin=0.004)
    bm = bmesh.from_edit_mesh(o.data)
    uv = bm.loops.layers.uv.verify()
    bm.faces.ensure_lookup_table()
    seen = set()
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, island = [f], []
        seen.add(f.index)
        while stack:
            a = stack.pop()
            island.append(a)
            for la in a.loops:
                for lb in la.vert.link_loops:
                    if lb.face.index not in seen and (lb[uv].uv - la[uv].uv).length < 1e-5:
                        seen.add(lb.face.index)
                        stack.append(lb.face)
        if sum(1 for a in island if a.calc_center_median().z > head_z) > len(island) / 2:
            c = sum((l[uv].uv for a in island for l in a.loops), Vector((0.0, 0.0))) / sum(len(a.loops) for a in island)
            for a in island:
                for l in a.loops:
                    l[uv].uv = c + (l[uv].uv - c) * 3.0
    bmesh.update_edit_mesh(o.data)
    bpy.ops.uv.pack_islands(margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")


def preview(o, colour, index, state):
    scene = bpy.context.scene
    col = o.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    col.data.foreach_set("color", np.concatenate([np.clip(colour, 0, 1) ** (1 / 2.2), np.ones((len(colour), 1), np.float32)], 1).ravel())
    o.data.color_attributes.active_color = col
    o.data.color_attributes.render_color_index = o.data.color_attributes.find("Col")
    scene.render.engine = "BLENDER_WORKBENCH"
    sh = scene.display.shading
    sh.light, sh.color_type, sh.show_cavity, sh.cavity_type = "STUDIO", "VERTEX", True, "BOTH"
    r = scene.render
    r.resolution_x, r.resolution_y, r.film_transparent = 440, 660, False
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("none")
    scene.world.color = (0.25, 0.25, 0.27)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type, cam.data.ortho_scale = "ORTHO", 2.15
    centre = Vector((0.25, 0.0, 0.45))
    os.makedirs(os.path.join(OUT, "preview"), exist_ok=True)
    for i, a in enumerate((0, 50, 180, 270)):
        d = Vector((math.cos(math.radians(a)), -math.sin(math.radians(a)), 0.15)).normalized()
        cam.location = centre + d * 6.0
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        r.filepath = os.path.join(OUT, "preview", "v%02d_%d_%d.png" % (index, state, i))
        bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(cam)
    o.data.color_attributes.remove(col)


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    os.makedirs(OUT, exist_ok=True)
    if "list" in args:
        print("VARIANTS " + " ".join("%d:%s" % (i, s["cls"]) for i, s in enumerate(V)))
        return
    if "lib" in args:
        build_lib()
        return
    which = [int(k) for k in args[0].split(",")] if args and args[0][0].isdigit() else range(len(V))
    states = [int(a) for a in args[1:] if a in ("0", "1")] or [0, 1]
    for index in which:
        for state in states:
            figure(index, state, "preview" in args)


main()

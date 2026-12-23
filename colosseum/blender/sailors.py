"""The velarium's crew in 130 AD: sailors of the fleet at Misenum (classiarii) working the awning's lines on the
colonnade's roof over the timber gallery. Made with the audience's figures (blender/crowd_mh.py: the same MakeHuman
bodies, dress by cloth simulation, one texture a figure), standing, barefoot, in short belted tunics.

What the sources say (reference/sources.md, "The velarium's crew"):
    - marines of the fleet worked the awning: "milites classiarii qui vela ducebant" (Historia Augusta, Commodus
      15.6); they were quartered in Rome in the castra Misenatium by the amphitheatre (the regionary catalogues);
    - the fleet's men went barefoot (Suetonius, Vespasian 8.3: Vespasian refused the marines who marched between
      Ostia or Puteoli and Rome their shoe money "and ever since they go unshod");
    - the awning hung from masts in the 240 sockets of the attic's corbels (Platner & Ashby, Amphitheatrum Flavium).
Our estimates (no source gives them): how the lines came down to the crew, how many hauled together, the short
belted tunic (the working dress of sailors and labourers in Roman art), its undyed or faded blue wool.

Each sailor is one of the audience's male bodies (BASES) in two working poses (its states 0 and 1):
    haul_reach   leaning back on a line held at arm's length, one foot braced forward
    haul_pull    the line pulled in to the chest, leaning further back
    belay        bent to the bitt, both hands on the turns of the line
    coil         the line's slack in loops over the left forearm
    rest         arms down, looking up to the masts
    call         the boatswain, right arm up to the masts
Each also has a working loop (CYCLES, crowd40): key poses blended into CYCLE_FRAMES frames of one cycle (the haulers:
reach forward, grip, lean back and pull, step, return; the belayer takes in, the coiler and the man at rest look about,
the boatswain beats time). blender/crowd_mh_out.py reduces the loop's vertex offsets to a few fields (UV sets 1-6) and
their weights to a Fourier series (sailors.json "coef"), which M_Sailor plays on the engine's clock, each man at his
own phase and period (tools/sailors_place.py). "hand" is the Fourier series of the hands' midpoint through the cycle:
the lines' ends follow it (ue/scripts/sailors.py, M_SailorLine). "lineonly" writes only near/SailorLine.fbx.
Written into assets/sailors/ (as crowd_mh writes the audience): near/Fig<NN>_<s>.fbx, near/Fig<NN>_C.png,
fig/v<NN>_<s>.npz, preview/; and sailors.json: per figure and state its pose and where its hands grip (the figure's
frame: x forward, y to its left, z up, metres, the soles at z -0.44).

    blender -b --factory-startup --python blender/sailors.py -- [k,...] [preview]     (k: 0-5, all by default)
"""
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, ".."))
OUT = os.path.join(ROOT, "assets", "sailors")
os.environ["CROWD_OUT"] = OUT
os.environ.setdefault("CROWD_RISE", "0")           # they do not sit down or rise

import numpy as np  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402

import crowd_mh as C  # noqa: E402
from crowd_mh_list import CAST  # noqa: E402

FIRST = 60          # the sailors' numbers (Fig60_0 ...), apart from the audience's
# the figure faces -y in the rig (its left +x); "aim" points a bone, "turn" turns it (degrees)
LEGS_BRACED = [("thigh_l", "aim", (0.10, -0.42, -1.0)), ("calf_l", "aim", (0.02, -0.06, -1.0)), ("foot_l", "aim", (0.10, -1.0, -0.42)),
               ("thigh_r", "aim", (-0.10, 0.34, -1.0)), ("calf_r", "aim", (-0.02, 0.36, -1.0)), ("foot_r", "aim", (-0.10, -1.0, -0.42))]
LEGS_APART = [("thigh_l", "aim", (0.16, -0.08, -1.0)), ("calf_l", "aim", (0.04, 0.0, -1.0)), ("foot_l", "aim", (0.15, -1.0, -0.42)),
              ("thigh_r", "aim", (-0.16, 0.06, -1.0)), ("calf_r", "aim", (-0.04, 0.0, -1.0)), ("foot_r", "aim", (-0.15, -1.0, -0.42))]
FINGERS = [(f + "_%02d_%s" % (k, side), "curl", "X", 45.0 if k == 1 else 60.0)
           for side in ("l", "r") for f in ("index", "middle", "ring", "pinky") for k in (1, 2, 3)]
POSES = {
    "haul_reach": LEGS_BRACED + [("spine_01", "turn", "X", -16.0), ("spine_02", "turn", "X", -8.0), ("head", "turn", "X", 12.0),
                                 ("upperarm_r", "aim", (0.16, -0.95, -0.30)), ("lowerarm_r", "aim", (0.06, -1.0, 0.04)),
                                 ("upperarm_l", "aim", (-0.10, -0.80, -0.50)), ("lowerarm_l", "aim", (-0.14, -1.0, 0.10))],
    "haul_pull": LEGS_BRACED + [("spine_01", "turn", "X", -22.0), ("spine_02", "turn", "X", -10.0), ("head", "turn", "X", 16.0),
                                ("upperarm_r", "aim", (-0.05, 0.25, -1.0)), ("lowerarm_r", "aim", (0.35, -1.0, 0.30)),
                                ("upperarm_l", "aim", (0.06, -0.10, -1.0)), ("lowerarm_l", "aim", (-0.30, -1.0, 0.15))],
    "belay": LEGS_APART + [("spine_01", "turn", "X", 14.0), ("spine_02", "turn", "X", 10.0), ("head", "turn", "X", 8.0),
                           ("upperarm_r", "aim", (0.10, -0.55, -1.0)), ("lowerarm_r", "aim", (0.10, -1.0, -0.55)),
                           ("upperarm_l", "aim", (-0.10, -0.55, -1.0)), ("lowerarm_l", "aim", (-0.10, -1.0, -0.35))],
    "coil": LEGS_APART + [("head", "turn", "X", 12.0), ("head", "turn", "Z", -10.0),
                          ("upperarm_l", "aim", (0.12, -0.20, -1.0)), ("lowerarm_l", "aim", (-0.15, -1.0, 0.05)),
                          ("upperarm_r", "aim", (-0.10, -0.35, -1.0)), ("lowerarm_r", "aim", (0.25, -1.0, -0.20))],
    "rest": LEGS_APART + [("head", "turn", "X", -16.0), ("head", "turn", "Z", 12.0),
                          ("upperarm_r", "aim", (-0.14, 0.02, -1.0)), ("lowerarm_r", "aim", (0.0, -0.30, -1.0)),
                          ("upperarm_l", "aim", (0.14, 0.02, -1.0)), ("lowerarm_l", "aim", (0.0, -0.30, -1.0))],
    "call": LEGS_APART + [("head", "turn", "X", -20.0), ("spine_02", "turn", "X", -4.0),
                          ("upperarm_r", "aim", (-0.30, -0.45, 0.85)), ("lowerarm_r", "aim", (-0.10, -0.40, 1.0)),
                          ("upperarm_l", "aim", (0.14, 0.02, -1.0)), ("lowerarm_l", "aim", (0.0, -0.30, -1.0))],
}
# The working cycles (crowd40; the user: "the sailors appear frozen rather than work the rope"). A team hauling on a
# line, each man in his own time: reach forward along the line with the trunk upright, grip, pull back with the body
# (leaning back, the hands to the waist), the front foot lifted and set down again, the hands slid forward to the
# reach (our estimate of the stroke, from rope hauling by teams on a line; no source describes the classiarii's).
# Each cycle is a loop of key poses (phase 0-1, pose name); between keys the bones turn smoothly (blender's own
# rotation blend), and CYCLE_FRAMES poses of the loop are baked into the figure as vertex offsets (crowd_mh_out.export:
# "cycle"), which M_Sailor plays in a period of its own per man (ue/scripts/sailors.py).
HAUL_FORWARD = [("spine_01", "turn", "X", -3.0), ("spine_02", "turn", "X", -2.0), ("head", "turn", "X", 4.0),
                ("upperarm_r", "aim", (0.14, -0.92, -0.40)), ("lowerarm_r", "aim", (0.05, -1.0, -0.12)),
                ("upperarm_l", "aim", (-0.10, -0.90, -0.45)), ("lowerarm_l", "aim", (-0.12, -1.0, -0.06))]
POSES.update({
    # the stroke's start: trunk upright, arms out along the line
    "haul_forward": LEGS_BRACED + HAUL_FORWARD,
    # the stroke's end with the front foot lifted (re-set as the weight comes back onto it)
    "haul_step": [("thigh_l", "aim", (0.10, -0.62, -0.80)), ("calf_l", "aim", (0.02, -0.12, -1.0)), ("foot_l", "aim", (0.10, -1.0, -0.30)),
                  ("thigh_r", "aim", (-0.10, 0.38, -1.0)), ("calf_r", "aim", (-0.02, 0.40, -1.0)), ("foot_r", "aim", (-0.10, -1.0, -0.42))]
                 + [s for s in POSES["haul_pull"] if not s[0].startswith(("thigh", "calf", "foot"))],
    # the hands sliding forward again, the trunk coming up
    "haul_return": LEGS_BRACED + [("spine_01", "turn", "X", -12.0), ("spine_02", "turn", "X", -6.0), ("head", "turn", "X", 8.0),
                                  ("upperarm_r", "aim", (0.10, -0.55, -0.80)), ("lowerarm_r", "aim", (0.10, -1.0, 0.10)),
                                  ("upperarm_l", "aim", (-0.06, -0.50, -0.85)), ("lowerarm_l", "aim", (-0.18, -1.0, 0.14))],
    # the belayer taking in the slack round the bitt: leaning back a little, both hands drawn up the turns
    "belay_take": LEGS_APART + [("spine_01", "turn", "X", 6.0), ("spine_02", "turn", "X", 4.0), ("head", "turn", "X", 6.0),
                                ("upperarm_r", "aim", (0.10, -0.40, -1.0)), ("lowerarm_r", "aim", (0.10, -1.0, -0.20)),
                                ("upperarm_l", "aim", (-0.10, -0.42, -1.0)), ("lowerarm_l", "aim", (-0.10, -1.0, -0.05))],
    # the coiler and the resting man look about (arms as they are: the coils hang from the hands)
    "coil_look": LEGS_APART + [("head", "turn", "X", 4.0), ("head", "turn", "Z", 14.0), ("spine_03", "turn", "X", 2.0)]
                 + [s for s in POSES["coil"] if s[0].startswith(("upperarm", "lowerarm"))],
    "rest_look": LEGS_APART + [("spine_01", "turn", "Y", 2.5), ("head", "turn", "X", -6.0), ("head", "turn", "Z", -18.0)]
                 + [s for s in POSES["rest"] if s[0].startswith(("upperarm", "lowerarm"))],
    # the boatswain beating the time: the raised arm swung down and forward on the pull
    "call_beat": LEGS_APART + [("head", "turn", "X", -6.0), ("spine_02", "turn", "X", 3.0),
                               ("upperarm_r", "aim", (-0.25, -0.90, 0.10)), ("lowerarm_r", "aim", (-0.10, -1.0, -0.15)),
                               ("upperarm_l", "aim", (0.14, 0.02, -1.0)), ("lowerarm_l", "aim", (0.0, -0.30, -1.0))],
})
CYCLES = {
    "haul": [(0.0, "haul_forward"), (0.16, "haul_reach"), (0.50, "haul_pull"), (0.64, "haul_step"), (0.80, "haul_return")],
    "belay": [(0.0, "belay"), (0.5, "belay_take")],
    "coil": [(0.0, "coil"), (0.5, "coil_look")],
    "rest": [(0.0, "rest"), (0.5, "rest_look")],
    "call": [(0.0, "call"), (0.35, "call_beat"), (0.55, "call_beat")],
}
CYCLE_FRAMES = 32
GRIPPING = {"haul_reach", "haul_pull", "belay", "coil", "haul_forward", "haul_step", "haul_return", "belay_take", "coil_look"}
# (the audience's figure it is made from, its two poses, tunic colour: undyed or faded blue, an estimate)
BASES = [(14, "haul_reach", "haul_pull", "undyed"), (15, "haul_pull", "haul_reach", "blue"), (19, "haul_reach", "belay", "undyed"),
         (21, "haul_pull", "coil", "undyed"), (23, "haul_reach", "rest", "blue"), (17, "call", "rest", "undyed")]


def entry_for(k):
    base, rest, cheer, colour = BASES[k]
    e = dict(CAST[base])
    e.update(cls="roof", dress=dict(tunic=dict(stripe=None, length="thigh"), shoes="bare"), rest=[rest], cheer=[cheer],
             gaze=(0.0, -4.0) if rest.startswith("haul") else (0.0, 12.0), sailor=dict(base=base, colour=colour))
    return base, e


def grips(rig):
    """Where the hands close: between the wrist and the middle finger's first joint."""
    out = {}
    for side in ("l", "r"):
        a = C.wpos(rig, "hand_" + side)
        b = C.wpos(rig, "middle_01_" + side)
        out[side] = a + (b - a) * 0.75
    return out


def smooth(t):
    return t * t * (3.0 - 2.0 * t)


def cycle(fig, role):
    """The role's loop (CYCLES) sampled at CYCLE_FRAMES phases: per frame the bones' world matrices (crowd_mh.bone_matrices)
    and the hands' grip point. The rig is left in the figure's own pose."""
    rig = fig["rig"]
    saved = {pb.name: pb.matrix_basis.copy() for pb in rig.pose.bones}
    keys = []
    for at, name in CYCLES[role]:
        C.pose(rig, C.steps_for([name]))
        keys.append((at, {pb.name: pb.matrix_basis.copy() for pb in rig.pose.bones}))
    frames, hands = [], []
    for f in range(CYCLE_FRAMES):
        u = f / CYCLE_FRAMES
        k = max(i for i, (at, _) in enumerate(keys) if at <= u + 1e-9)
        a0, A = keys[k]
        a1, B = keys[(k + 1) % len(keys)]
        span = (a1 if k + 1 < len(keys) else 1.0) - a0
        s = smooth((u - a0) / span)
        for pb in rig.pose.bones:
            la, ra, sa = A[pb.name].decompose()
            lb, rb, sb = B[pb.name].decompose()
            pb.matrix_basis = Matrix.LocRotScale(la.lerp(lb, s), ra.slerp(rb, s), sa.lerp(sb, s))
        C.update()
        frames.append(C.bone_matrices(rig))
        g = grips(rig)
        hands.append((g["l"] + g["r"]) / 2)
    for pb in rig.pose.bones:
        pb.matrix_basis = saved[pb.name]
    C.update()
    return frames, hands


def fourier(values, harmonics):
    """Fourier coefficients of a loop sampled evenly (rows: frames): a0, then a_h, b_h for h = 1..harmonics."""
    v = np.asarray(values, np.float64)
    n = len(v)
    w = 2.0 * np.pi * np.arange(n) / n
    out = [v.mean(0)]
    for h in range(1, harmonics + 1):
        out += [2.0 / n * (v * np.cos(h * w)[:, None]).sum(0), 2.0 / n * (v * np.sin(h * w)[:, None]).sum(0)]
    return np.array(out)


def frame_of(fig):
    """crowd_mh_out.export's frame for a standing figure."""
    L, scale = fig["L"], fig["scale"]
    feet = (L["foot_l"] + L["foot_r"]) / 2
    origin = Vector((0.0, feet.y + C.STAND_FORWARD / scale - 0.02, fig["sole_z"] + C.STEP / scale))
    return Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Translation(-origin)


def line_mesh():
    """near/SailorLine.fbx: the lines' piece, a cylinder 1 m long and 1 m across like the engine's (so a piece is scaled
    as before: its radius x 2 across, its length long), centred, in 12 lengths for the sag, 8 sides; UV u round, v along."""
    import bpy
    import bmesh
    rings, sides = 13, 8
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    grid = [[bm.verts.new((0.5 * math.cos(2 * math.pi * j / sides), 0.5 * math.sin(2 * math.pi * j / sides), -0.5 + i / (rings - 1)))
             for j in range(sides)] for i in range(rings)]
    for i in range(rings - 1):
        for j in range(sides):
            f = bm.faces.new((grid[i][j], grid[i][(j + 1) % sides], grid[i + 1][(j + 1) % sides], grid[i + 1][j]))
            for loop, (a, b) in zip(f.loops, ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j))):
                loop[uv].uv = (b / sides, a / (rings - 1))
    me = bpy.data.meshes.new("SailorLine")
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new("SailorLine", me)
    bpy.context.scene.collection.objects.link(o)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, "near", "SailorLine.fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE")
    bpy.data.objects.remove(o)
    print("sailor line piece: %d points" % len(me.vertices))


def main():
    import crowd_mh_out as out
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    which = [int(a) for a in args[0].split(",")] if args and args[0][0].isdigit() else range(len(BASES))
    C.POSES.update(POSES)
    for name in GRIPPING:
        C.POSES[name] = C.POSES[name] + FINGERS
    for d in ("near", "fig", "preview", "log"):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
    meta_path = os.path.join(OUT, "sailors.json")
    meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
    line_mesh()
    if "lineonly" in args:
        return
    for k in which:
        base, e = entry_for(k)
        for state in (0, 1):
            CAST[base] = e
            C.CAST[base] = e
            fig = C.make(base, state)
            # the soles where the pose put them (make takes them from the figure standing at rest)
            low = min(float(C.points(o)[:, 2].min()) for o in (fig["parts"]["Body"], fig["shoe"]))
            fig["sole_z"] = low
            g = grips(fig["rig"])
            F = frame_of(fig)
            pose = e["cheer" if state else "rest"][0]
            role = "haul" if pose.startswith("haul") else pose
            # the working loop, before the figure is lightened (its rig as posed)
            frames, hands = cycle(fig, role)
            fig["cycle"] = frames
            mid = (g["l"] + g["r"]) / 2
            hand_moves = [list((F @ h) - (F @ mid)) for h in hands]
            hidden = C.hide_under_cloth(fig)
            C.lighten(fig, 0.45)
            n = FIRST + k
            out.export(fig, n, state, "preview" in args)
            fit = fig["cycle_fit"]
            meta["Fig%02d_%d" % (n, state)] = dict(base=base, pose=pose, colour=e["sailor"]["colour"], grips=pose in GRIPPING,
                                                    hand_l=[round(v, 4) for v in F @ g["l"]], hand_r=[round(v, 4) for v in F @ g["r"]],
                                                    # the loop (ue/scripts/sailors.py): the four offset fields' weights over the
                                                    # phase (a0, a1, b1, ... a5, b5; x4), the grip's move (a0, a1, b1, a2, b2;
                                                    # the figure's frame, metres) and how well the fields carry the loop
                                                    cycle=role, coef=[[round(float(v), 6) for v in row] for row in fit["coef"]],
                                                    hand=[[round(float(v), 5) for v in row] for row in fourier(hand_moves, 2)],
                                                    hand_range=round(float(np.ptp(np.array(hand_moves), 0).max()), 3),
                                                    fit_error=fit["error"])
            print("sailor Fig%02d_%d (%s, from figure %d): hands l %s r %s, %d body points under the dress removed" % (
                n, state, pose, base, meta["Fig%02d_%d" % (n, state)]["hand_l"], meta["Fig%02d_%d" % (n, state)]["hand_r"], hidden))
            json.dump(meta, open(meta_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()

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
GRIPPING = {"haul_reach", "haul_pull", "belay", "coil"}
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


def frame_of(fig):
    """crowd_mh_out.export's frame for a standing figure."""
    L, scale = fig["L"], fig["scale"]
    feet = (L["foot_l"] + L["foot_r"]) / 2
    origin = Vector((0.0, feet.y + C.STAND_FORWARD / scale - 0.02, fig["sole_z"] + C.STEP / scale))
    return Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Translation(-origin)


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
            hidden = C.hide_under_cloth(fig)
            C.lighten(fig, 0.45)
            n = FIRST + k
            out.export(fig, n, state, "preview" in args)
            meta["Fig%02d_%d" % (n, state)] = dict(base=base, pose=pose, colour=e["sailor"]["colour"], grips=pose in GRIPPING,
                                                    hand_l=[round(v, 4) for v in F @ g["l"]], hand_r=[round(v, 4) for v in F @ g["r"]])
            print("sailor Fig%02d_%d (%s, from figure %d): hands l %s r %s, %d body points under the dress removed" % (
                n, state, pose, base, meta["Fig%02d_%d" % (n, state)]["hand_l"], meta["Fig%02d_%d" % (n, state)]["hand_r"], hidden))
            json.dump(meta, open(meta_path, "w"), indent=1, sort_keys=True)


if __name__ == "__main__":
    main()

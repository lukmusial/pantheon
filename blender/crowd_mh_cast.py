"""The audience's cast on MakeHuman: one base figure per entry of CAST, shaped, rigged and given eyes, brows,
lashes, hair and beard, saved for blender/crowd_mh.py (which poses, dresses and exports them).

The figures come from MakeHuman's base mesh and targets through MPFB, the MakeHuman plugin for Blender (GPL code;
the base mesh, targets, rig and the system assets are CC0). MPFB is not part of this repository: install it once
into a Blender profile of its own and run this script with that profile, for example

    BLENDER_USER_RESOURCES=/path/to/profile blender -b --factory-startup --python blender/crowd_mh_cast.py -- [n,..]

with MPFB 2.0.18 unpacked in /path/to/profile/extensions/user_default/mpfb. The hair, beards, brows, lashes, eyes
and skins are read from assets/crowd/mh/src (copies of the MakeHuman assets, licences in
assets/crowd/mh/LICENSES.md), not from MPFB's library.

Each figure: the macro shape (sex, age, muscle, weight, height, proportions; for women the bust), then a
face of its own: every face modifier (head, forehead, brows, eyes, nose, cheeks, mouth, chin, ears, neck) set
at random within a range, from the figure's own seed, so no two figures share a face. Then the game-engine
rig (bone names as the old figures': pelvis, spine_01-03, neck_01, head, clavicle, upperarm, lowerarm, hand,
thigh, calf, foot, ball), and the proxies fitted to the shape and weighted to the rig.

Written: assets/crowd/mh/cast/F<NN>.blend (objects Body, Rig, Eyes, Brows, Lashes, Hair, Beard; each part's
texture in its custom property "texture"), and assets/crowd/mh/cast/F<NN>.json (the entry, for the sheets).
"""
import json
import math
import os
import random
import sys

import bpy

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = os.path.join(ROOT, "assets", "crowd", "mh", "src")
CAST_DIR = os.path.join(ROOT, "assets", "crowd", "mh", "cast")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crowd_mh_list import CAST  # noqa: E402

FACE_GROUPS = ("head", "forehead", "eyebrows", "eyes", "nose", "cheek", "mouth", "chin", "ears", "neck")
# how far each group's modifiers go either way (MakeHuman's own range is -1 to 1)
FACE_RANGE = {"head": 0.55, "forehead": 0.6, "eyebrows": 0.6, "eyes": 0.5, "nose": 0.75, "cheek": 0.6, "mouth": 0.6,
              "chin": 0.7, "ears": 0.6, "neck": 0.4}
FACE_SCALE = float(os.environ.get("CROWD_FACE_SCALE", "0.3"))     # the spread of the face modifiers, a share of the range
AGE_YEARS = ((1, 0.0), (11, 0.1875), (25, 0.5), (90, 1.0))      # MakeHuman's age slider against years


def age_value(years):
    for (y0, v0), (y1, v1) in zip(AGE_YEARS, AGE_YEARS[1:]):
        if years <= y1:
            return v0 + (v1 - v0) * (years - y0) / (y1 - y0)
    return 1.0


def mpfb():
    bpy.ops.preferences.addon_enable(module="bl_ext.user_default.mpfb")
    from bl_ext.user_default.mpfb.services.humanservice import HumanService
    from bl_ext.user_default.mpfb.services.locationservice import LocationService
    from bl_ext.user_default.mpfb.services.targetservice import TargetService
    return HumanService, TargetService, LocationService


def texture_of(mhclo):
    """The diffuse texture named by the asset's material file."""
    folder = os.path.dirname(mhclo)
    material = None
    for line in open(mhclo, errors="ignore"):
        if line.startswith("material "):
            material = os.path.join(folder, line.split(None, 1)[1].strip())
    if not material or not os.path.exists(material):
        found = [f for f in os.listdir(folder) if f.endswith(".mhmat")]
        material = os.path.join(folder, found[0]) if found else None
    if material:
        for line in open(material, errors="ignore"):
            if line.startswith("diffuseTexture"):
                return os.path.join(os.path.dirname(material), line.split(None, 1)[1].strip())
    return None


def face(basemesh, entry, TargetService, targets):
    """A face of its own: every face modifier at random within its group's range (a little asymmetry on sided ones)."""
    rng = random.Random(entry["seed"])
    catalogue = json.load(open(os.path.join(targets, "target.json")))
    set_ = 0
    for group in FACE_GROUPS:
        single = [c for c in catalogue[group]["categories"] if "opposites" not in c]
        if single:
            # one-sided shapes (the head's outline, a pointed chin): one of them, part of the way
            c = rng.choice(single)
            TargetService.load_target(basemesh, os.path.join(targets, group, c["targets"][0] + ".target.gz"), weight=rng.uniform(0.15, 0.6))
            set_ += 1
        for cat in catalogue[group]["categories"]:
            if "opposites" not in cat:
                continue
            reach = FACE_RANGE[group] * (1.0 + entry.get("character", 0.0))
            value = max(-1.0, min(1.0, rng.gauss(0.0, reach * FACE_SCALE)))
            op = cat["opposites"]
            sides = [("left", 1.0 + rng.uniform(-0.15, 0.15)), ("right", 1.0)] if cat["has_left_and_right"] else [("unsided", 1.0)]
            for side, k in sides:
                name = op["positive-" + side] if value > 0 else op["negative-" + side]
                if not name:
                    continue
                path = os.path.join(targets, group, name + ".target.gz")
                if os.path.exists(path):
                    TargetService.load_target(basemesh, path, weight=min(abs(value) * k, 1.0))
                    set_ += 1
    # chosen features on top (a hooked nose, a heavy jaw): name -> weight
    for name, w in entry.get("features", {}).items():
        for g in os.listdir(targets):
            path = os.path.join(targets, g, name + ".target.gz")
            if os.path.exists(path):
                TargetService.load_target(basemesh, path, weight=w)
    return set_


def build(n):
    entry = CAST[n]
    bpy.ops.wm.read_factory_settings(use_empty=True)
    HumanService, TargetService, LocationService = mpfb()
    targets = LocationService.get_mpfb_data("targets")
    macro = TargetService.get_default_macro_info_dict()
    woman = entry["sex"] == "f"
    macro.update(gender=0.0 if woman else 1.0, age=age_value(entry["years"]), muscle=entry.get("muscle", 0.5),
                 weight=entry.get("weight", 0.5), height=entry.get("height", 0.5), proportions=entry.get("proportions", 0.5),
                 cupsize=entry.get("cup", 0.5), firmness=entry.get("firm", 0.5))
    macro["race"] = dict(caucasian=0.70, asian=0.15, african=0.15)
    macro["race"].update(entry.get("race", {}))
    body = HumanService.create_human(macro_detail_dict=macro)
    count = face(body, entry, TargetService, targets)
    rig_ok = HumanService.add_builtin_rig(body, "game_engine")
    rig = body.parent if body.parent and body.parent.type == "ARMATURE" else next(o for o in bpy.data.objects if o.type == "ARMATURE")
    parts = {"Eyes": ("eyes", "eyes/high-poly/high-poly.mhclo"), "Brows": ("eyebrows", "eyebrows/%s/%s.mhclo" % (entry["brows"], entry["brows"])),
             "Lashes": ("eyelashes", "eyelashes/%s/%s.mhclo" % (entry["lashes"], entry["lashes"]))}
    if entry.get("hair"):
        parts["Hair"] = ("hair", "hair/%s/%s.mhclo" % (entry["hair"], entry["hair"]))
    if entry.get("beard"):
        parts["Beard"] = ("clothes", "clothes/%s/%s.mhclo" % (entry["beard"], entry["beard"]))
    for name, (kind, rel) in parts.items():
        path = os.path.join(SRC, rel)
        o = HumanService.add_mhclo_asset(path, body, asset_type=kind.capitalize() if kind != "clothes" else "Clothes", subdiv_levels=0,
                                         material_type="MAKESKIN")
        o.name = name
        o.data.name = name
        tex = os.path.join(SRC, "eyes", "materials", entry["eyes"] + "_eye.png") if name == "Eyes" else texture_of(path)
        o["texture"] = os.path.relpath(tex, ROOT) if tex else ""
    skin_dir = os.path.join(SRC, "skins", entry["skin"])
    body["texture"] = os.path.relpath(os.path.join(skin_dir, next(f for f in sorted(os.listdir(skin_dir)) if f.endswith(".png"))), ROOT)
    TargetService.bake_targets(body)
    body.name = "Body"
    body.data.name = "Body"
    rig.name = "Rig"
    for o in bpy.data.objects:
        if o.type == "MESH":
            for m in list(o.modifiers):
                if m.type == "MASK":
                    o.modifiers.remove(m)          # the helpers' mask: crowd_mh.py removes the helpers itself
    os.makedirs(CAST_DIR, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(CAST_DIR, "F%02d.blend" % n), compress=True)
    json.dump(entry, open(os.path.join(CAST_DIR, "F%02d.json" % n), "w"), indent=1)
    print("cast %02d (%s %s, %d years): %d face modifiers, rig %s, parts %s, height %.2f m" % (
        n, entry["cls"], entry["sex"], entry["years"], count, rig_ok is not False, ",".join(parts), body.dimensions.z))


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    which = [int(k) for k in args[0].split(",")] if args and args[0][0].isdigit() else range(len(CAST))
    for n in which:
        build(n)


main()

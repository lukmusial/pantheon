"""The twenty hidden tile mosaics of the walk-through (PLAN.md, "Interactive mode and invaders"): one static mesh a
design in /Game/Invaders, with the glazed-tile material, and their places for the game.

The meshes come from shared/blender/invaders.py:

    blender -b --python shared/blender/invaders.py -- --out colosseum/assets/architecture/fbx/invaders

The places are reference/invaders.json (name, design, state, position, normal, up, the spot to stand at, a hint);
the game reads a copy in Content/Data and puts the mosaics on their walls at run time (AMonumentsInvaders in the
shared plugin), showing those of the state on view. No map is rebuilt for them. ue/build.sh invaders runs this.
"""

import glob
import json
import os
import shutil
import sys

import unreal

# the material library is shared with the Pantheon (shared/ue/scripts/material_lib.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "ue", "scripts"))
import material_lib as ml  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FBX = os.path.join(ROOT, "assets", "architecture", "fbx", "invaders")
PKG = "/Game/Invaders"
TILE = PKG + "/M_InvaderTile"
DATA = os.path.join(ROOT, "ue", "Colosseum", "Content", "Data")
PLACES = os.path.join(ROOT, "reference", "invaders.json")


def log(msg):
    unreal.log_warning("[colosseum] invaders: " + msg)


def invader_assets():
    places = json.load(open(PLACES))
    wanted = sorted({p["design"] for p in places["invaders"]})
    files = [os.path.join(FBX, "SM_Invader_%s.fbx" % d) for d in wanted]
    missing = [f for f in files if not os.path.exists(f)]
    if missing:
        raise RuntimeError("invader meshes missing (run shared/blender/invaders.py): %s" % ", ".join(missing))
    mat = ml.build_invader_tile(TILE, float(os.environ.get("INVADER_GLOW", "0")))
    # through Interchange (no FbxImportUI), which keeps the vertex colours, as the Pantheon's place_invaders.py
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        for k, v in (("filename", f), ("destination_path", PKG), ("automated", True), ("replace_existing", True), ("save", True)):
            t.set_editor_property(k, v)
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    for d in wanted:
        mesh = unreal.load_asset("%s/SM_Invader_%s" % (PKG, d))
        if not isinstance(mesh, unreal.StaticMesh):
            raise RuntimeError("import of invader %s failed" % d)
        nanite = mesh.get_editor_property("nanite_settings")
        nanite.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", nanite)
        for i in range(mesh.get_num_sections(0)):
            mesh.set_material(i, mat)
        unreal.EditorAssetLibrary.save_loaded_asset(mesh)
    os.makedirs(DATA, exist_ok=True)
    shutil.copyfile(PLACES, os.path.join(DATA, "invaders.json"))
    log("%d designs in %s, %d places to Content/Data/invaders.json" % (len(wanted), PKG, len(places["invaders"])))

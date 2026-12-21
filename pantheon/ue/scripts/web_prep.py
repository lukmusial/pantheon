"""Web-only texture groups for the Pantheon's browser version (run in the editor, under the Pantheon content lock).

    UnrealEditor-Cmd Pantheon.uproject -run=pythonscript -script=pantheon/ue/scripts/web_prep.py

The Wasm device profile (Platforms/Wasm/Config/WasmDeviceProfiles.ini) caps each texture group: World 1024 px,
WorldNormalMap and WorldSpecular 512 px. Several imported sets (the Megascans surfaces and plinths, the roughness maps
of the stone and metal sets) left their normal, roughness, ORM and height maps in the World group, so the web cooked them
at the colour maps' 1024 px. This script moves them by role:

- normal maps (compression TC_Normalmap) in World -> WorldNormalMap;
- roughness, ORM and height maps (TC_Grayscale, TC_Masks, TC_Alpha) in World -> WorldSpecular.

The Mac app does not change: its device profile (Config/DefaultDeviceProfiles.ini) gives World, WorldNormalMap and
WorldSpecular identical lines (2048 px, the same filtering and mip settings), so the Mac cook of these textures is the
same before and after (proven by a Mac cook of the moved textures, 2026-12-21: scratchpad psize21 texproof). Only those
three groups may be used for such moves; the others have different Mac lines or none.

NOT IN USE (2026-12-21): moving every such map by its role is a blanket cap; the rule (user) is per texture, by its
largest on-screen size at the normal field of view from where a visitor can stand (the Colosseum's measurement found
most textures need their full size). The role-based candidates below are only the list to measure from; apply moves
only for textures whose measured need fits the web cap, with close-up stills at arm's length before/after.

PANTHEON_WEB_GROUPS=apply moves the candidates and lists them in web_tex_groups.tsv beside this script (package, group
before, group after); PANTHEON_WEB_GROUPS=revert moves the listed ones back and removes the table;
PANTHEON_WEB_GROUPS=list writes the candidates to PANTHEON_WEB_GROUPS_LIST (one package per line) and changes nothing.
Without PANTHEON_WEB_GROUPS the script changes nothing.
"""
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
TABLE = os.path.join(HERE, "web_tex_groups.tsv")
G = unreal.TextureGroup
C = unreal.TextureCompressionSettings
TO_NORMAL = (C.TC_NORMALMAP,)
TO_SPECULAR = (C.TC_GRAYSCALE, C.TC_MASKS, C.TC_ALPHA)
MIN_SIDE = 1024          # textures this small or smaller are under every web cap already


def log(msg):
    unreal.log_warning("WEBPREP " + msg)


def candidates():
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    out = []
    for ad in reg.get_assets_by_path("/Game", recursive=True):
        if str(ad.asset_class_path.asset_name) != "Texture2D":
            continue
        path = str(ad.package_name)
        t = unreal.load_asset(path)
        if t.get_editor_property("lod_group") != G.TEXTUREGROUP_WORLD:
            continue
        if max(t.blueprint_get_size_x(), t.blueprint_get_size_y()) <= MIN_SIDE:
            continue
        comp = t.get_editor_property("compression_settings")
        if comp in TO_NORMAL:
            out.append((path, t, G.TEXTUREGROUP_WORLD_NORMAL_MAP))
        elif comp in TO_SPECULAR:
            out.append((path, t, G.TEXTUREGROUP_WORLD_SPECULAR))
    return out


def set_group(t, group):
    t.set_editor_property("lod_group", group)
    unreal.EditorAssetLibrary.save_loaded_asset(t, False)


def main():
    mode = os.environ.get("PANTHEON_WEB_GROUPS", "")
    if mode not in ("apply", "revert", "list"):
        log("nothing done: set PANTHEON_WEB_GROUPS=apply|revert|list")
        return
    if mode == "list":
        found = candidates()
        open(os.environ["PANTHEON_WEB_GROUPS_LIST"], "w").write("".join(p + "\n" for p, _, _ in found))
        log("listed %d textures" % len(found))
        return
    if mode == "revert":
        if not os.path.exists(TABLE):
            log("nothing to move back (no %s)" % TABLE)
            return
        n = 0
        for line in open(TABLE).read().splitlines()[1:]:
            path, before, _after = line.split("\t")
            set_group(unreal.load_asset(path), getattr(G, before))
            n += 1
        os.remove(TABLE)
        log("moved %d textures back" % n)
        return
    found = candidates()
    rows = []
    if os.path.exists(TABLE):        # keep the earlier runs' moves (those textures are no longer in World)
        rows = open(TABLE).read().splitlines()[1:]
    done = set(r.split("\t")[0] for r in rows)
    for path, t, group in found:
        set_group(t, group)
        if path not in done:
            rows.append("%s\tTEXTUREGROUP_WORLD\t%s" % (path, str(group).split(".")[-1].split(":")[0].strip("<> ")))
    open(TABLE, "w").write("package\tbefore\tafter\n" + "".join(r + "\n" for r in rows))
    log("moved %d textures (%d in the table)" % (len(found), len(rows)))


main()

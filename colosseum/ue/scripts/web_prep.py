"""The browser version's per-platform settings on existing content (ue/build.sh web).

Only what the Wasm cook reads changes; the Mac app, the editor and the films see the same content as before:
- statues: the web cook starts at LOD 1 (about 40 % of LOD 0's triangles); r.StaticMesh.StripMinLodDataDuringCooking
  (Config/DefaultEngine.ini) leaves LOD 0 out of the web download. Mac keeps every LOD (its minimum stays 0).
- near spectators (/Game/Runtime/Crowd/Fig*): the same, LOD 1 (18,000 of 36,000 triangles).
- roughness maps (single-channel, uncompressed G8): moved to the WorldSpecular texture group. The Mac profile caps it at
  2048 as it caps World (Config/DefaultDeviceProfiles.ini), the editor at 16384, so only the web profile's 1024 differs
  (Platforms/Wasm/Config/WasmDeviceProfiles.ini).
COLOSSEUM_WEB_STATUE_MINLOD and COLOSSEUM_WEB_NEAR_MINLOD (default 1; 0 keeps every LOD on the web) and COLOSSEUM_WEB_ROUGH_GROUP=0 (leave the textures alone) change it.
"""
import os
import unreal

assets = unreal.EditorAssetLibrary
reg = unreal.AssetRegistryHelpers.get_asset_registry()


def log(s):
    unreal.log_warning("[colosseum] web: " + s)   # as build_scene.log: ue/build.sh shows these lines


def min_lods(folder, min_lod, prefix=""):
    n = 0
    for ad in reg.get_assets_by_path(folder, recursive=True):
        if str(ad.asset_class_path.asset_name) != "StaticMesh" or not str(ad.asset_name).startswith(prefix):
            continue
        m = unreal.load_asset(str(ad.package_name))
        lod = min(min_lod, m.get_num_lods() - 1)
        if m.get_minimum_lod_for_platforms().get("Wasm", 0) != lod:
            m.modify()
            m.set_minimum_lod_for_platform("Wasm", lod)
            assets.save_loaded_asset(m, False)      # the setter does not mark the package dirty
            n += 1
    log("%s%s: web minimum LOD %d on %d meshes" % (folder, prefix and "/" + prefix + "*", min_lod, n))


def roughness():
    n = 0
    for ad in reg.get_assets_by_path("/Game/Textures", recursive=True):
        if str(ad.asset_class_path.asset_name) != "Texture2D":
            continue
        t = unreal.load_asset(str(ad.package_name))
        if t.get_editor_property("compression_settings") != unreal.TextureCompressionSettings.TC_GRAYSCALE:
            continue
        if "Roughness" not in t.get_name():
            continue
        if t.get_editor_property("lod_group") != unreal.TextureGroup.TEXTUREGROUP_WORLD_SPECULAR:
            t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_WORLD_SPECULAR)
            assets.save_loaded_asset(t, False)
            n += 1
    log("roughness maps moved to WorldSpecular: %d" % n)


def build():
    min_lods("/Game/Statues", int(os.environ.get("COLOSSEUM_WEB_STATUE_MINLOD", "1")))
    # the near spectators (AColosseumCrowd's meshes within 8 m): LOD 1 has half of LOD 0's 36,000 triangles
    min_lods("/Game/Runtime/Crowd", int(os.environ.get("COLOSSEUM_WEB_NEAR_MINLOD", "1")), "Fig")
    if os.environ.get("COLOSSEUM_WEB_ROUGH_GROUP", "1") != "0":
        roughness()


if __name__ == "__main__":
    build()
    log("done")

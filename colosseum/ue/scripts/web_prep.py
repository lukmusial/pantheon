"""The browser version's per-platform settings on existing content (ue/build.sh web).

Only what the Wasm cook reads changes; the Mac app, the editor and the films see the same content as before:
- statues: the web cook starts at LOD 3 (3,000 of LOD 0's 150,000 triangles; LOD 1, then 2, before; they stand in the
  outer arcades of storeys 2 and 3); r.StaticMesh.StripMinLodDataDuringCooking (Config/DefaultEngine.ini) leaves the LODs below it out of the
  web download. Mac keeps every LOD (its minimum stays 0).
- near spectators (/Game/Runtime/Crowd/Fig*) and the velarium sailors (/Game/Runtime/Sailors/Fig*): the same, LOD 3 (4,400 of 35,000 triangles; LOD 1, then 2, before), and their
  colour maps in TEXTUREGROUP_Project01 (World on the Mac and in the editor, 512 on the web).
- the emperor, the guards and the gladiators (skeletal): the web cook starts at LOD 1 (r.SkeletalMesh.StripMinLodDataDuringCooking).
- roughness maps (single-channel, uncompressed G8): moved to the WorldSpecular texture group. The Mac profile caps it at
  2048 as it caps World (Config/DefaultDeviceProfiles.ini), the editor at 16384, so only the web profile's 1024 differs
  (Platforms/Wasm/Config/WasmDeviceProfiles.ini).
- the guards' shield faces (T_Shield_C, T_Shield_M: 1024 x 1706, imported without mips, so they cook uncompressed, 7 MB
  each before the containers' compression): half size on the web (the per-platform Downscale, which applies only to
  textures without mips and is editor data: the Mac cook reads its own value, unset).
- mask maps of the figures' kit and colour maps only seen from afar: 512 px on the web (web_groups, TEXTUREGROUP_Project01).
COLOSSEUM_WEB_MASK_GROUP=0 / COLOSSEUM_WEB_FAR_GROUP=0 move them back to World.
COLOSSEUM_WEB_STATUE_MINLOD (default 2; 3 smoothed the arcade statues' folds at 3.5 m), COLOSSEUM_WEB_NEAR_MINLOD (3), COLOSSEUM_WEB_SKEL_MINLOD (1) ( 0 keeps every LOD on the web) and COLOSSEUM_WEB_ROUGH_GROUP=0 / COLOSSEUM_WEB_CROWD_GROUP=0 (leave the textures alone) change it.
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


def skeletal_min_lods(paths, min_lod):
    """the web's minimum LOD of skeletal meshes (r.SkeletalMesh.StripMinLodDataDuringCooking leaves the LODs below it out)"""
    for p in paths:
        m = unreal.load_asset(p)
        if not m:
            log("%s: missing" % p)
            continue
        lod = min(min_lod, unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem).get_lod_count(m) - 1)
        pp = m.get_editor_property("min_lod")
        before = pp.export_text()
        pp.import_text('(Default=%d,PerPlatform=(("Wasm", %d)))' % (pp.get_editor_property("default"), lod))
        if pp.export_text() != before:
            m.modify()
            m.set_editor_property("min_lod", pp)
            assets.save_loaded_asset(m, False)
        log("%s: minimum LOD %s" % (p, m.get_editor_property("min_lod").export_text()))


def crowd_colours():
    """the near spectators' colour maps to Project01: World on the Mac and in the editor, 512 on the web (DeviceProfiles)"""
    n = 0
    for ad in reg.get_assets_by_path("/Game/Runtime/Crowd", recursive=True):
        name = str(ad.asset_name)
        if str(ad.asset_class_path.asset_name) != "Texture2D" or not (name.startswith("Fig") and name.endswith("_C")):
            continue
        t = unreal.load_asset(str(ad.package_name))
        if t.get_editor_property("lod_group") != unreal.TextureGroup.TEXTUREGROUP_PROJECT01:
            t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_PROJECT01)
            assets.save_loaded_asset(t, False)
            n += 1
    log("crowd colour maps moved to Project01: %d" % n)


def shield_downscale(factor):
    """the guards' shield faces at 1/factor of their size on the web only (Texture.Downscale, per platform)"""
    for p in ["/Game/Figures/Textures/T_Shield_C", "/Game/Figures/Textures/T_Shield_M"]:
        t = unreal.load_asset(p)
        if not t:
            log("%s: missing" % p)
            continue
        pp = t.get_editor_property("downscale")
        before = pp.export_text()
        pp.import_text('(Default=%f,PerPlatform=(("Wasm", %f)))' % (pp.get_editor_property("default"), factor))
        if pp.export_text() != before:
            t.modify()
            t.set_editor_property("downscale", pp)
            assets.save_loaded_asset(t, False)
        log("%s: downscale %s" % (p, t.get_editor_property("downscale").export_text()))


SKIN_MASKS = ("T_Glad_Body_M", "T_Glad_Head_M", "T_Glad_Head_R", "T_Head_R")   # drive skin, hair, beard and sweat
FAR_COLOURS = ("/Game/Textures/Festive/", "/Game/Textures/Surroundings/FoliageAtlas", "/Game/Textures/Bark",
               "/Game/Fab/Megascans/Surfaces/Red_Roof_Tiles_tfqnfggs/")


def web_groups(masks, far):
    """Textures the web draws at most 512 px: TEXTUREGROUP_Project01, which the Mac and the editor cap as World.
    masks: the World-group mask maps (roughness, metal, AO packed: guards, emperor, gladiators' kit) but skin's;
    far: colour maps only seen from afar (the festive garlands and banners high on the cavea, the trees, the city's roofs).
    A switch turned off moves its textures back to World."""
    n = [0, 0]
    for folder in ("/Game/Figures", "/Game/Guards", "/Game/Emperor", "/Game/Runtime/Gladiators", "/Game/Textures", "/Game/Fab"):
        for ad in reg.get_assets_by_path(folder, recursive=True):
            if str(ad.asset_class_path.asset_name) != "Texture2D":
                continue
            p, name = str(ad.package_name), str(ad.asset_name)
            is_far = p.startswith(FAR_COLOURS) and not name.endswith(("_N", "_NormalDX", "_Roughness", "_ORM", "_H"))
            t = None
            if not is_far:
                if not folder.startswith(("/Game/Figures", "/Game/Guards", "/Game/Emperor", "/Game/Runtime")) or name in SKIN_MASKS:
                    continue
                t = unreal.load_asset(p)
                if t.get_editor_property("compression_settings") != unreal.TextureCompressionSettings.TC_MASKS:
                    continue
            t = t or unreal.load_asset(p)
            want = (far if is_far else masks)
            g = t.get_editor_property("lod_group")
            new = None
            if want and g == unreal.TextureGroup.TEXTUREGROUP_WORLD:
                new = unreal.TextureGroup.TEXTUREGROUP_PROJECT01
            elif not want and g == unreal.TextureGroup.TEXTUREGROUP_PROJECT01:
                new = unreal.TextureGroup.TEXTUREGROUP_WORLD
            if new is not None:
                t.set_editor_property("lod_group", new)
                assets.save_loaded_asset(t, False)
                n[is_far] += 1
    log("512 px on the web (Project01): masks %s, far colour maps %s; changed %d masks, %d far colour maps" %
        (masks, far, n[0], n[1]))


def screen_caps(path):
    """Round 16: per-texture web caps by the largest on-screen size at the normal field of view (90 degrees, 1920 px),
    measured from the walkable area (the reach floods in assets/reach, round size16). path: lines
    "<texture package>\t<group>", group one of the four whose Mac lines are identical (World, Project01, WorldNormalMap,
    WorldSpecular; web caps 1024, 512, 512, 256), so a move changes the web cook only (size15 texproof)."""
    groups = {"World": unreal.TextureGroup.TEXTUREGROUP_WORLD, "Project01": unreal.TextureGroup.TEXTUREGROUP_PROJECT01,
              "WorldNormalMap": unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP,
              "WorldSpecular": unreal.TextureGroup.TEXTUREGROUP_WORLD_SPECULAR}
    if not os.path.isfile(path):
        log("screen caps: no %s" % path)
        return
    n = bad = 0
    for line in open(path).read().split("\n"):
        f = line.strip().split("\t")
        if len(f) < 2 or line.startswith("#"):
            continue
        g = groups.get(f[1])
        t = unreal.load_asset(f[0]) if g is not None else None
        if t is None or not isinstance(t, unreal.Texture2D):
            bad += 1
            continue
        if t.get_editor_property("lod_group") not in groups.values():
            bad += 1   # a group outside the four (e.g. Character, UI): left alone
            continue
        if t.get_editor_property("lod_group") != g:
            t.set_editor_property("lod_group", g)
            assets.save_loaded_asset(t, False)
            n += 1
    log("screen caps: %d textures moved, %d lines skipped (%s)" % (n, bad, path))


def build():
    min_lods("/Game/Statues", int(os.environ.get("COLOSSEUM_WEB_STATUE_MINLOD", "2")))
    # the near spectators (AColosseumCrowd's meshes within 8 m): LOD 2 has a quarter of LOD 0's triangles
    min_lods("/Game/Runtime/Crowd", int(os.environ.get("COLOSSEUM_WEB_NEAR_MINLOD", "3")), "Fig")
    # the velarium sailors on the colonnade roof (ue/scripts/sailors.py: near-crowd meshes, the same LODs): the same
    # web start; at LOD 0 their 12 meshes were 13 MB of the web download (web39, 2026-12-22)
    min_lods("/Game/Runtime/Sailors", int(os.environ.get("COLOSSEUM_WEB_NEAR_MINLOD", "3")), "Fig")
    if os.environ.get("COLOSSEUM_WEB_CROWD_GROUP", "1") != "0":
        crowd_colours()
    skeletal_min_lods(["/Game/Emperor/SK_Hadrian", "/Game/Guards/SK_GuardA", "/Game/Guards/SK_GuardB",
                       "/Game/Runtime/Gladiators/SK_Gladiator"], int(os.environ.get("COLOSSEUM_WEB_SKEL_MINLOD", "1")))
    if os.environ.get("COLOSSEUM_WEB_ROUGH_GROUP", "1") != "0":
        roughness()
    shield_downscale(float(os.environ.get("COLOSSEUM_WEB_SHIELD_DOWNSCALE", "2")))
    web_groups(os.environ.get("COLOSSEUM_WEB_MASK_GROUP", "1") != "0", os.environ.get("COLOSSEUM_WEB_FAR_GROUP", "1") != "0")
    screen_caps(os.environ.get("COLOSSEUM_WEB_SCREEN_CAPS", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                          "web_tex_caps.tsv")))


if __name__ == "__main__":
    build()
    log("done")

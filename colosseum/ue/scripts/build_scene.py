"""The level: materials, meshes and the three maps.

    ue/build.sh [runtime] [statues] [emperor] [sound] [sailors] [past] [ruin] [shared] [invaders]   (nothing named: all these)
    ue/build.sh gladiators | crowd | grooms | materials | web                    (never part of "all")

"statues" imports the figures again, "emperor" Hadrian and his guards (emperor.py), "sound" the recordings (sound.py); "past" alone places those already imported.
"sailors" the velarium's crew (sailors.py): imported, and placed into the past's map as it is unless "past" builds it.
"crowd" alone builds only the audience's part of "runtime" (card, atlases, near figures and their two materials):
the full look (crowd_look.py), or with CROWD_LOOK=0 in the environment the old capsule ghosts.
"grooms" the front rows' beards, brows and hair (crowd_grooms.py): ue/build.sh runs "grooms-lib" (the library's strands out),
Blender, then "grooms" (the figures' own in). "gladiators" the gladiators' part of "runtime"; "materials" the stones alone;
"web" the browser version's per-platform settings (web_prep.py).

/Game/Maps/Colosseum holds sky, sun and post-process; /Game/Maps/Past and /Game/Maps/Ruin hold one state each
(AColosseumTime loads both and shows one). Geometry: blender/build_colosseum.py, assets/architecture/fbx.
"""
import glob
import json
import math
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
# shared with the Pantheon: the material library, the statues, the ambientCG textures, the fire flipbooks
SHARED = os.path.abspath(os.path.join(ROOT, "..", "shared"))
sys.path.insert(0, os.path.join(SHARED, "ue", "scripts"))
import material_lib as ml  # noqa: E402
import emperor  # noqa: E402
import gladiator_look  # noqa: E402
import invaders  # noqa: E402
import crowd_look  # noqa: E402
import sound  # noqa: E402
import fountain  # noqa: E402
import clouds  # noqa: E402
import sailors  # noqa: E402
import fab_surfaces  # noqa: E402

assets, tools, mel = ml.assets, ml.tools, ml.mel
WHAT = os.environ.get("COLOSSEUM_BUILD", "").split() or ["runtime", "statues", "emperor", "sound", "sailors", "past", "ruin", "shared", "invaders"]
# The audience's look: real figures, filled, lit and coloured (crowd_look.py), unless CROWD_LOOK=0 asks for the old
# capsule ghosts (crowd_material, near_ghost_material below).
CROWD_LOOK = os.environ.get("CROWD_LOOK", "C").upper()

# CC0 texture set (ambientCG, assets/textures), tint, brightness, tile in cm, roughness, relief, further parameters
STONES = {
    "Travertine": ("Travertine009", (1.0, .96, .88), .84, 300, .80, .9, dict(AshlarMix=1.0, AshlarWidth=1.75, AshlarHeight=.60, StreakAmount=.22, StreakWidth=260.0,
                                                                             StreakLength=1600.0, GrimeAmount=.15, GrimeHeight=250.0)),
    "Floor": ("Plaster001", (1.0, .87, .70), .80, 300, .80, .8, dict(AshlarMix=1.0, AshlarWidth=1.5, AshlarHeight=1.0, AshlarVariation=.30)),
    "Paving": ("Plaster001", (.95, .82, .65), .66, 300, .88, 1.2, dict(AshlarMix=1.0, AshlarWidth=1.9, AshlarHeight=1.25, AshlarVariation=.35)),
    "Marble": ("Marble021", (1.0, .97, .92), .80, 300, .50, .25, dict(AshlarMix=.8, AshlarWidth=2.1, AshlarHeight=50.0, AshlarLine=.006, AshlarVariation=.12)),
    "Giallo": ("Marble014", (1.0, .78, .45), 1.05, 200, .42, .25, {}),
    "Pavonazzetto": ("Marble012", (1.0, .96, 1.0), 1.6, 350, .45, .25, {}),
    "Cipollino": ("Marble012", (.70, .86, .72), 1.2, 250, .40, .25, {}),
    "Granite": ("Granite004A", (.95, .85, .80), .85, 80, .45, .3, {}),
    # the Arch of Constantine today: weathered, greyed Proconnesian marble, streaked and grimed (blender/arch_constantine.py)
    "MarbleOld": ("Marble021", (.93, .88, .80), .72, 300, .85, .6, dict(StreakAmount=.40, StreakWidth=120.0, StreakLength=700.0,
                                                                          GrimeAmount=.35, GrimeHeight=400.0)),
    # red porphyry, polished: the arch's tondo fields, the temple's cella columns and inlay (temple_venus_roma.py)
    "Porphyry": ("Granite004A", (.80, .30, .34), .55, 60, .35, .3, {}),
    "Stucco": ("Plaster001", (1.0, .96, .88), .95, 400, .88, .7, {}),
    "Tufa": ("Plaster001", (.62, .52, .40), .80, 250, .95, 1.2, {}),
    # the ruin. Roman bricks are long and thin, unlike any brick texture: drawn as ashlar, 28 x 5.5 cm, pale mortar
    "OldPlaster": ("Plaster001", (.92, .68, .42), .60, 260, .93, 1.2, dict(StreakAmount=.55, StreakWidth=220.0, StreakLength=700.0)),
    "Brick": ("Plaster001", (.76, .47, .31), .45, 220, .93, 1.3, dict(AshlarMix=1.0, AshlarWidth=.28, AshlarHeight=.055, AshlarLine=.012, AshlarLineShade=1.35,
                                                                      AshlarVariation=.55, StreakAmount=.60, StreakWidth=260.0, StreakLength=800.0)),
    "BrickOld": ("Plaster001", (.66, .46, .32), .42, 220, .95, 1.6, dict(AshlarMix=1.0, AshlarWidth=.28, AshlarHeight=.055, AshlarLine=.012, AshlarLineShade=1.25,
                                                                         AshlarVariation=.5, StreakAmount=.55, StreakWidth=120.0, StreakLength=500.0)),
    "TravertineOld": ("Travertine009", (.96, .90, .83), .66, 300, .92, 2.0, dict(AshlarMix=1.0, AshlarWidth=1.75, AshlarHeight=.60, AshlarLine=.022, AshlarVariation=.38,
                                                                                 HoleAmount=.42, StreakAmount=.60, StreakWidth=170.0, StreakLength=1100.0,
                                                                                 GrimeAmount=.40, GrimeHeight=350.0)),
    "FloorOld": ("Plaster001", (.92, .82, .68), .55, 260, .92, 1.6, dict(AshlarMix=1.0, AshlarWidth=1.5, AshlarHeight=1.0, AshlarLine=.025, AshlarVariation=.45)),
    "Concrete": ("Ground103", (.84, .96, 1.16), 1.10, 240, .97, 2.2, {}),
    "Cobbles": ("PavingStones070", (.85, .82, .78), .80, 200, .85, 1.0, {}),
    "DeckBoards": ("Ground054", (1.0, .98, .95), 1.25, 300, .90, .3, {}),
    "Steel": ("Metal008", (.35, .35, .36), .6, 100, .55, .2, dict(Metallic=.7)),
    # the torches (blender/torches.py): sooty forged iron, and pitch-soaked wood in the baskets
    "Iron": ("Metal008", (.16, .15, .14), .55, 60, .62, .35, dict(Metallic=.75)),
    "Pitch": ("Planks039", (.12, .08, .05), .45, 40, .85, .8, {}),
    "Wood": ("Planks039", (.72, .55, .40), .62, 160, .78, .8, {}),
    "Sand": ("Ground054", (1.15, 1.0, .78), 1.15, 260, .95, 1.0, {}),
    "Ground": ("Ground103", (1.0, .95, .85), 1.0, 400, .95, 1.0, {}),
    # the surroundings (blender/surroundings.py)
    "Grass": ("Grass004", (1.0, 1.0, 1.0), .85, 300, .95, .6, {}),
    "GrassDry": ("Grass004", (1.15, 1.0, .62), .85, 300, .95, .6, {}),
    "Asphalt": ("Asphalt031", (.95, .95, .97), .55, 300, .9, .6, {}),
    "RoofTiles": ("RoofingTiles006", (1.0, 1.0, 1.0), .95, 200, .85, 1.0, {}),
    "StuccoOchre": ("Plaster001", (1.0, .80, .55), .85, 400, .9, .6, {}),
    "StuccoRed": ("Plaster001", (.92, .60, .45), .78, 400, .9, .6, {}),
    "StuccoPale": ("Plaster001", (1.0, .93, .80), .92, 400, .9, .6, {}),
    "Window": ("Plaster001", (.30, .28, .27), .12, 400, .5, .2, {}),
    # crowns: the grass texture, small and dark, gives a leafy speckle at a distance
    "Foliage": ("Grass004", (.55, .62, .38), .55, 90, .95, 2.0, {}),
    "Basalt": ("PavingStones070", (.42, .42, .44), .45, 160, .8, 1.0, {}),     # Roman roads: polygonal basalt
    "Water": ("Plaster001", (.30, .40, .44), .30, 400, .04, .05, {}),
    "FoliageDark": ("Grass004", (.42, .50, .34), .38, 70, .95, 2.0, {}),
    "Bronze": ("Metal008", (1.0, .72, .42), .9, 120, .42, .4, dict(Metallic=1.0)),
    "Gilded": ("Metal048C", (1.0, .80, .42), 1.0, 60, .38, .2, dict(Metallic=.9)),
    "Purple": ("Fabric061", (.36, .05, .20), .9, 12, .85, .6, {}),
    "Rope": ("Fabric061", (.75, .62, .42), .9, 10, .9, .6, {}),
    # games-day dressing (blender/festive.py, reference/festive.md): madder-red wool, saffron yellow, roses
    "WoolRed": ("Fabric061", (.62, .06, .05), .9, 12, .88, .6, {}),
    "Saffron": ("Fabric061", (1.0, .62, .10), .9, 12, .88, .6, {}),
    "Roses": ("Fabric061", (.85, .20, .32), .9, 8, .75, .4, {}),
    # entrance numbers over the ground-floor arches (blender/arch_numbers.py): red paint in the cuts; today worn and grimed
    "NumeralRed": ("Travertine009", (.80, .12, .07), .78, 300, .85, .5, {}),
    "NumeralWorn": ("Travertine009", (.80, .72, .62), .40, 300, .95, 2.0, dict(HoleAmount=.42, StreakAmount=.60, StreakWidth=170.0, StreakLength=1100.0,
                                                                            GrimeAmount=.40, GrimeHeight=350.0)),
    # the temple of Venus and Roma today (blender/temple_venus_roma.py): its brick facing drawn as a texture of thin
    # Roman bricks (tools/latericium_texture.py), runs and grime from the broken tops; the re-erected grey granite shafts
    "Latericium": ("Latericium", (1.0, .80, .70), .86, 300, .92, 1.1, dict(StreakAmount=.65, StreakWidth=140.0, StreakLength=900.0, StreakCover=.45,
                                                                           GrimeAmount=.30, GrimeHeight=260.0)),
    "GraniteGrey": ("Granite002A", (.84, .85, .86), .74, 90, .58, .45, dict(StreakAmount=.40, StreakWidth=45.0, StreakLength=380.0,
                                                                            GrimeAmount=.35, GrimeHeight=110.0)),
}
# ground colour, vein colour, threshold, contrast, invert, median, from the Pantheon's measurements of these textures
VEINS = {"Marble": ("#DDD8CF", "#A39C94", .935, 12.0, 0.0, .957), "Giallo": ("#DDB46A", "#8C4A28", .74, 8.0, 0.0, .788),
         "Pavonazzetto": ("#CFC6C0", "#653856", .64, 7.0, 0.0, .694), "Cipollino": ("#B9C4AE", "#54705A", .64, 7.0, 0.0, .694)}


def log(m):
    unreal.log_warning("[colosseum] " + m)


def srgb(h):
    v = [int(h[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    return unreal.LinearColor(*[c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4 for c in v], 1.0)


def stone_materials():
    ids = sorted({v[0] for v in STONES.values()})
    # the sets both projects use are links into shared/assets/textures (Asphalt031, Ground054 and the others are the
    # Colosseum's own), so this reads them through assets/textures
    files = [os.path.join(ROOT, "assets", "textures", "%s_4K" % t, "%s_4K-JPG_%s.jpg" % (t, k)) for t in ids for k in ("Color", "Roughness", "NormalDX")]
    files = [f for f in files if not assets.does_asset_exist("/Game/Textures/" + os.path.basename(f)[:-4])]
    if files:
        for f, tex in zip(files, import_files(files, "/Game/Textures", texture=True).values()):
            if "_Color" not in f:
                tex.set_editor_property("srgb", False)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if "Normal" in f
                                        else unreal.TextureCompressionSettings.TC_GRAYSCALE)
                assets.save_loaded_asset(tex)
    master = ml.build_stone_master("/Game/Materials/M_Stone", ashlar=True, fx=True)
    master.set_editor_property("used_with_instanced_static_meshes", True)
    mel.recompile_material(master)
    assets.save_loaded_asset(master)
    out = {}
    for name, (tex, tint, bright, tile, rough, relief, more) in STONES.items():
        path = "/Game/Materials/MI_" + name
        mi = unreal.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(
            "MI_" + name, "/Game/Materials", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
        mel.clear_all_material_instance_parameters(mi)
        mel.set_material_instance_parent(mi, master)
        for p, k in (("Albedo", "Color"), ("RoughnessMap", "Roughness"), ("NormalMap", "NormalDX")):
            mel.set_material_instance_texture_parameter_value(mi, p, unreal.load_asset("/Game/Textures/%s_4K-JPG_%s" % (tex, k)))
        mel.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(*tint, 1.0))
        values = dict(Brightness=bright, TileSize=tile, Roughness=rough, NormalStrength=relief, JointRadius=8600.0, **more)
        if name in VEINS:
            g, v, level, contrast, inv, median = VEINS[name]
            mel.set_material_instance_vector_parameter_value(mi, "GroundColor", srgb(g))
            mel.set_material_instance_vector_parameter_value(mi, "VeinColor", srgb(v))
            values.update(VeinLevel=level, VeinContrast=contrast, VeinInvert=inv, TexMedian=median, DetailAmount=.5, VeinMix=1.0)
        values = fab_surfaces.apply(mi, name, tex, tint, values) or values       # the Megascans sets (fab_surfaces.py)
        for k, v in values.items():
            mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
        assets.save_loaded_asset(mi)
        out[name] = mi
    out.update({name: linen_material(name) for name in LINENS})
    out.update(surround_materials())
    out.update(garland_materials())
    out.update(banner_materials())
    try:                                    # the Meta Sudans's marble, pool and falls (fountain.py)
        out.update(fountain.materials(ROOT, import_files, STONES["Marble"], VEINS["Marble"]))
    except Exception as e:
        fountain.problem("materials failed (%s)" % e)
    fountain.check("materials")             # stops here unless FOUNTAIN_OPTIONAL=1: then plain marble and the old flat water
    if "MetaFall" not in out:
        log("fountain materials failed: plain stand-ins")
        out.update(MetaMarble=out["Marble"], MetaWater=out["Water"], MetaFall=out["Water"], MetaBronze=out["Bronze"])
    return out


# The festoons' leaves, fruit and roses (blender/festive.py): M_Garland instances on the atlas that
# tools/garland_atlas.py draws from ambientCG leaf sets (CC0, reference/sources.md). Greens from a dark glossy
# bay laurel (TintA) to a yellower one (TintB), a garland each
GARLANDS = {"FestiveGarland": dict(TintA=(.72, .86, .74), TintB=(1.0, 1.0, .74), InnerShade=.35, Yellowing=.06, Brightness=.88, Specular=.6,
                                   RoughnessScale=.85)}


def garland_materials():
    files = [os.path.join(ROOT, "assets", "textures", "Festive", n + ".png") for n in ("GarlandAtlas", "GarlandData")]
    made = import_files(files, "/Game/Textures/Festive", texture=True)
    atlas, data = made["GarlandAtlas"], made["GarlandData"]
    # the leaves keep their outline in the smaller mips (as the trees' atlas); the data map is not colour
    for k, v in (("do_scale_mips_for_alpha_coverage", True), ("alpha_coverage_thresholds", unreal.Vector4(0.0, 0.0, 0.0, 0.4))):
        try:
            atlas.set_editor_property(k, v)
        except Exception as e:
            log("garland atlas: %s not set (%s)" % (k, e))
    data.set_editor_property("srgb", False)
    data.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)
    for t in (atlas, data):
        assets.save_loaded_asset(t)
    master = ml.build_garland_master("/Game/Materials/M_Garland", atlas, data)
    return {name: set_params(instance(name, master), dict(Atlas=atlas, Data=data, **more)) for name, more in GARLANDS.items()}


# The banners and arch hangings lettered S P Q R (blender/festive.py, tools/banner_texture.py; reference/festive.md):
# M_Banner instances, the dye as the plain cloths' (WoolRed, Purple), the mask for the vexillum or the hanging
BANNERS = {"BannerRed": ("BannerSPQR", (.62, .06, .05)), "BannerPurple": ("BannerSPQR", (.36, .05, .20)),
           "HangingRed": ("HangingSPQR", (.62, .06, .05)), "HangingPurple": ("HangingSPQR", (.36, .05, .20))}


def banner_materials():
    files = [os.path.join(ROOT, "assets", "textures", "Festive", n + ".png") for n in ("BannerSPQR", "HangingSPQR")]
    made = import_files(files, "/Game/Textures/Festive", texture=True)
    for t in made.values():
        t.set_editor_property("srgb", False)
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)
        assets.save_loaded_asset(t)
    fabric = unreal.load_asset("/Game/Textures/Fabric061_4K-JPG_Color")
    normal = unreal.load_asset("/Game/Textures/Fabric061_4K-JPG_NormalDX")
    master = ml.build_banner_master("/Game/Materials/M_Banner", fabric, normal, made["BannerSPQR"])
    return {name: set_params(instance(name, master), dict(Mask=made[tex], Fabric=fabric, FabricNormal=normal, Wool=wool))
            for name, (tex, wool) in BANNERS.items()}


# The surroundings (blender/surroundings.py, blender/trees.py). Texture sets: ambientCG, CC0 (reference/sources.md),
# at the resolution downloaded; the ground maps and the foliage atlas are written by the Blender build.
SURROUND_SETS = {"Grass002": "2K", "Grass003": "2K", "Grass004": "4K", "Ground037": "2K", "Gravel040": "2K", "Asphalt026C": "2K",
                 "Asphalt031": "4K", "PavingStones127": "2K", "Travertine009": "4K", "Rock062": "4K", "Bark001": "2K", "Bark011": "2K",
                 "Bark014": "2K"}
# Bark: M_Stone instances, world-aligned like the stone (texture set, tint, brightness, tile in cm, roughness, relief)
BARKS = {"Bark": ("Bark001", (.80, .72, .64), .70, 140, .95, 1.2), "BarkPine": ("Bark014", (.92, .80, .72), .80, 160, .95, 1.4),
         "BarkPlane": ("Bark011", (1.0, 1.0, .95), .95, 220, .85, .8)}
# Streets and squares: M_Road instances. Main texture set, its tile in m, tint, second texture (asphalt repairs),
# parameters (material_lib ROAD_COMMON). Kerbs 22 cm wide and 14 high (travertine) or 40 by 30 (basalt).
# Junction 1: the surface reads how near a junction is from its second UV set (crossings and stop lines on
# asphalt, ruts fading on basalt, asphalt running into a square of setts: there the second texture is the asphalt's,
# with the street's tile and tint). The squares' basalt has the streets' CellSize, so the blocks run through.
ROADS = {
    "RoadAsphalt": ("Asphalt026C", 3.0, (.85, .85, .87), "Asphalt031", dict(Mode=0, LaneDark=.78, Marking=.7, Cracks=.8, Patches=.18, Grime=.6, Polish=.8,
                                                                               Junction=1)),
    "RoadSetts": ("PavingStones127", 2.0, (.92, .88, .82), None, dict(Mode=1, Uneven=.6, JointGrass=.6, GrassEdge=1.2, Polish=.75, Grime=.5, NormalStrength=.8)),
    "AreaSetts": ("PavingStones127", 2.0, (.95, .90, .84), "Asphalt026C", dict(Mode=1, EdgeFromUV1=1, Uneven=.35, JointGrass=.9, GrassEdge=2.5, Polish=.85,
                                                                                Grime=.5, NormalStrength=.8, Junction=1, SecondTile=3.0,
                                                                                SecondTint=(.85, .85, .87), SecondRoughness=.46)),
    "Sidewalk": ("PavingStones127", 1.6, (.82, .80, .78), None, dict(Mode=1, Uneven=.3, JointGrass=.25, GrassEdge=.6, Polish=.9, Grime=.4)),
    "RoadBasalt": ("Rock062", 1.5, (.30, .30, .32), None, dict(Mode=2, CellSize=.8, Dish=.15, Ruts=.5, Polish=.7, NormalStrength=.4, Junction=1)),
    "RoadBasaltOld": ("Rock062", 1.5, (.40, .40, .41), None, dict(Mode=2, CellSize=.8, Dish=.45, Ruts=.9, Missing=.06, JointGrass=.9, Polish=.65,
                                                                   NormalStrength=.5)),
    "AreaBasalt": ("Rock062", 1.5, (.31, .31, .33), None, dict(Mode=2, EdgeFromUV1=1, CellSize=.8, Dish=.12, Polish=.75, NormalStrength=.4)),
    "Kerb": ("Travertine009", 1.2, (.95, .91, .84), None, dict(Mode=3, BlockLength=1.0, SlabWidth=100, Grime=.35, JointGrass=.3, NormalStrength=.6)),
    "KerbBasalt": ("Rock062", 1.2, (.30, .30, .32), None, dict(Mode=3, BlockLength=1.3, SlabWidth=100, Grime=.2, NormalStrength=.5)),
    "Crepido": ("Travertine009", 1.2, (.90, .86, .78), None, dict(Mode=3, BlockLength=1.2, SlabWidth=.9, Grime=.1, JointGrass=.2, NormalStrength=.6)),
}
# The ground of each state: the grass greener in the past (watered gardens, no summer of traffic dust)
GROUNDS = {"TerrainRuin": ("Ruin", dict(DryTint=(.95, .82, .50), GreenTint=(.85, .95, .78))),
           "TerrainPast": ("Past", dict(DryTint=(.92, .84, .55), GreenTint=(.80, .95, .72)))}
# Leaf and needle cards: M_Foliage instances (material_lib build_foliage_master)
LEAVES = {"Leaves": dict(TintA=(.95, 1.0, .90), TintB=(1.05, .98, .85), InnerShade=.45, Yellowing=.08, Wind=3.0),
          "Needles": dict(TintA=(.90, .95, .90), TintB=(1.0, 1.0, .92), InnerShade=.40, Yellowing=0.0, Wind=2.0)}


def surround_textures():
    """Import the surroundings' textures that are not in /Game yet; returns tex(set, kind) and the maps."""
    files = [os.path.join(ROOT, "assets", "textures", "%s_%s" % (t, r), "%s_%s-JPG_%s.jpg" % (t, r, k))
             for t, r in SURROUND_SETS.items() for k in ("Color", "Roughness", "NormalDX")]
    files = [f for f in files if not assets.does_asset_exist("/Game/Textures/" + os.path.basename(f)[:-4])]
    if files:
        for f, tex in zip(files, import_files(files, "/Game/Textures", texture=True).values()):
            if "_Color" not in f:
                tex.set_editor_property("srgb", False)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if "Normal" in f
                                        else unreal.TextureCompressionSettings.TC_GRAYSCALE)
                assets.save_loaded_asset(tex)
    # written by the Blender build, so imported every time: the ground maps (data, not colour) and the atlas
    pics = [os.path.join(ROOT, "assets", "textures", "Ground", "GroundMap_%s.png" % s) for s in ("Ruin", "Past")]
    pics = [f for f in pics if os.path.exists(f)] + [os.path.join(ROOT, "assets", "textures", "Foliage", "FoliageAtlas.png")]
    made = import_files(pics, "/Game/Textures/Surroundings", texture=True)
    for name, tex in made.items():
        if name.startswith("GroundMap"):
            tex.set_editor_property("srgb", False)
            tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
            tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
        else:
            # the leaves keep their outline in the smaller mips: each mip's alpha is scaled to cover as
            # much as the full picture does at the material's clip value
            for k, v in (("do_scale_mips_for_alpha_coverage", True), ("alpha_coverage_thresholds", unreal.Vector4(0.0, 0.0, 0.0, 0.4))):
                try:
                    tex.set_editor_property(k, v)
                except Exception as e:
                    log("atlas: %s not set (%s)" % (k, e))
        assets.save_loaded_asset(tex)

    def tex(t, kind):
        return unreal.load_asset("/Game/Textures/%s_%s-JPG_%s" % (t, SURROUND_SETS[t], kind))
    return tex, made


def instance(name, master):
    path = "/Game/Materials/MI_" + name
    mi = unreal.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(
        "MI_" + name, "/Game/Materials", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.clear_all_material_instance_parameters(mi)
    mel.set_material_instance_parent(mi, master)
    return mi


def set_params(mi, values):
    for k, v in values.items():
        if isinstance(v, tuple):
            mel.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*v, 1.0))
        elif isinstance(v, unreal.Texture):
            mel.set_material_instance_texture_parameter_value(mi, k, v)
        else:
            mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
    assets.save_loaded_asset(mi)
    return mi


def surround_materials():
    """Ground, streets, bark, leaves and grass of the surroundings: their masters (material_lib) and instances."""
    tex, made = surround_textures()
    white = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    flat = unreal.load_asset("/Engine/EngineMaterials/DefaultNormal")
    black = unreal.load_asset("/Engine/EngineResources/Black")
    out = {}
    stone = unreal.load_asset("/Game/Materials/M_Stone")
    for name, (t, tint, bright, tile, rough, relief) in BARKS.items():
        out[name] = set_params(instance(name, stone), dict(Albedo=tex(t, "Color"), RoughnessMap=tex(t, "Roughness"), NormalMap=tex(t, "NormalDX"),
                                                           BaseColor=tint, Brightness=bright, TileSize=tile, Roughness=rough, NormalStrength=relief,
                                                           JointRadius=8600.0))
    ground = ml.build_ground_master("/Game/Materials/M_Ground", white, flat, black)
    for name, (state, more) in GROUNDS.items():
        if "GroundMap_" + state not in made:
            continue
        out[name] = set_params(instance(name, ground), dict(GroundMap=made["GroundMap_" + state], GrassA=tex("Grass002", "Color"),
                                                            GrassB=tex("Grass003", "Color"), GrassNormal=tex("Grass002", "NormalDX"),
                                                            Earth=tex("Ground037", "Color"), EarthNormal=tex("Ground037", "NormalDX"),
                                                            Gravel=tex("Gravel040", "Color"), GravelNormal=tex("Gravel040", "NormalDX"), **more))
    road = ml.build_road_master("/Game/Materials/M_Road", white, flat)
    for name, (t, tile, tint, second, more) in ROADS.items():
        out[name] = set_params(instance(name, road), fab_surfaces.road(name, dict(Albedo=tex(t, "Color"), NormalMap=tex(t, "NormalDX"), RoughnessMap=tex(t, "Roughness"),
                                                          Second=tex(second or t, "Color"), Grass=tex("Grass004", "Color"), TileSize=tile,
                                                          BaseColor=tint, **more)))
    leaves = ml.build_foliage_master("/Game/Materials/M_Foliage", made["FoliageAtlas"])
    for name, more in LEAVES.items():
        out[name] = set_params(instance(name, leaves), dict(Atlas=made["FoliageAtlas"], **more))
    tuft = ml.build_tuft_master("/Game/Materials/M_GrassTuft", black)
    for state in ("Ruin", "Past"):
        if "GroundMap_" + state in made:
            out["GrassTuft" + state] = set_params(instance("GrassTuft" + state, tuft), dict(GroundMap=made["GroundMap_" + state]))
    return out


# the awning's cloths: undyed linen, and the dyed strips Lucretius saw in the theatres (4.75-83: "lutea russaque
# vela et ferrugina", yellow, red and dark purple), darker and low and high ends of each strip's variation
LINENS = {"Linen": ((0.66, 0.58, 0.44), (0.80, 0.74, 0.62)), "LinenSaffron": ((0.78, 0.46, 0.08), (0.90, 0.60, 0.16)),
          "LinenRed": ((0.52, 0.10, 0.06), (0.64, 0.16, 0.09)), "LinenPurple": ((0.30, 0.07, 0.17), (0.38, 0.11, 0.22))}


def linen_material(name="Linen"):
    """The awning: thin cloth that glows when the sun is behind it; strips differ a little."""
    lo, hi = LINENS[name]
    mat = ml.fresh_material("/Game/Materials/M_" + name)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("two_sided", True)
    g = ml.Graph(mat)
    f3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
    wp, vc = g.expr(unreal.MaterialExpressionWorldPosition, -900, 0), g.expr(unreal.MaterialExpressionVertexColor, -900, 150)
    col = custom(g, "float w = 0.94 + 0.06 * sin(P.x * 0.9) * sin(P.y * 0.9); return lerp(float3(%g,%g,%g), float3(%g,%g,%g), V) * w;" % (lo + hi), f3,
                 {"P": (wp, ""), "V": (vc, "R")}, -500, 0)
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.mul(col, g.const(.55, -500, 220), -250, 160), unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    g.out(g.const(.95, -250, 300), unreal.MaterialProperty.MP_ROUGHNESS)
    # instanced meshes use the linen too: a cooked game has only the usages saved with the material (the editor adds a
    # missing one as it draws, a cook does not), and draws the default material without this one
    # (web cook: "M_Linen missing usage flag InstancedStaticMeshes! Default Material will be used in game")
    unreal.MaterialEditingLibrary.set_material_usage(mat, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES)
    return ml.finish(mat)


def import_files(files, dest, texture=False, paint=False):
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        for k, v in (("filename", f), ("destination_path", dest), ("automated", True), ("replace_existing", True), ("save", True)):
            t.set_editor_property(k, v)
        if not texture:
            o = unreal.FbxImportUI()
            for k, v in (("import_mesh", True), ("import_materials", False), ("import_textures", False), ("import_as_skeletal", False)):
                o.set_editor_property(k, v)
            sm = o.get_editor_property("static_mesh_import_data")
            for k, v in (("combine_meshes", True), ("auto_generate_collision", False), ("generate_lightmap_u_vs", False)):
                sm.set_editor_property(k, v)
            if paint:
                o.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)
                for k, v in (("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE), ("convert_scene", True), ("convert_scene_unit", True)):
                    sm.set_editor_property(k, v)
            t.set_editor_property("options", o)
        tasks.append(t)
    tools.import_asset_tasks(tasks)
    return {os.path.splitext(os.path.basename(f))[0]: unreal.load_asset(dest + "/" + os.path.splitext(os.path.basename(f))[0]) for f in files}


def custom(g, code, kind, inputs, x, y):
    e = g.expr(unreal.MaterialExpressionCustom, x, y, code=code, output_type=kind)
    pins = []
    for n in inputs:
        p = unreal.CustomInput()
        p.set_editor_property("input_name", n)
        pins.append(p)
    e.set_editor_property("inputs", pins)
    for n, (src, out) in inputs.items():
        g.connect(src, out, e, n)
    return e


# The crowd's figures (blender/crowd_figures.py, tools/crowd_atlas.py): the card's size in cm, and the
# atlas cell of kind k, view v, frame f is (k * 8 + v) * 16 + f in a grid of 32 x 32.
CARD_W, CARD_Z0, CARD_Z1 = 130.0, -50.0, 160.0

CROWD_CELL_HLSL = """
float a = atan2(C.y, C.x) - Yaw;
float view = fmod(floor(frac(a / 6.2831853) * 8.0 + 0.5), 8.0);
float k = Kind;
float f = floor(frac(T / (3.2 + 2.0 * frac(Rnd * 7.0)) + Rnd * 13.0) * 16.0);
if (Cheer > 0.5)
{
    k = Kind > 5.5 ? 7.0 : (Kind < 0.5 ? 1.0 : 3.0);
    f = floor(frac(T / (1.1 + 0.4 * frac(Rnd * 11.0)) + Rnd * 5.0) * 16.0);
}
float i = (k * 8.0 + view) * 16.0 + f;
return (float2(fmod(i, 32.0), floor(i / 32.0)) + clamp(UV, 0.01, 0.99)) / 32.0;"""


def crowd_material(atlas):
    """Unlit, blended cards (AColosseumCrowd). Custom data per instance: 0 random, 1 the seated kind
    (0 toga, 2 tunic, 4 cloak, 5 standing at rest, 6 woman), 2 yaw (radians), 3 tier, 4 the seat's
    azimuth round the arena (radians). The crowd sets the excitement and the wave on its own instance.

    Each card shows its figure seated and cheering, two atlas cells blended by how much this spectator
    cheers now: the excitement, plus a wave that runs round the cavea (WaveAngle, WaveStrength), against
    a threshold of its own. Cards close to the camera fade out: the near ghosts take over there."""
    mat = ml.fresh_material("/Game/Runtime/M_Crowd")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ALPHA_COMPOSITE)
    mat.set_editor_property("enable_responsive_aa", True)    # the frames change: keep them out of the temporal smear
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = ml.Graph(mat)
    f1, f2, f3 = (getattr(unreal.CustomMaterialOutputType, "CMOT_FLOAT%d" % i) for i in (1, 2, 3))
    data = [g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1600, 120 * i, data_index=i) for i in range(5)]
    rnd, kind, yaw, tier, az = data
    cam = g.expr(unreal.MaterialExpressionCameraPositionWS, -1600, 700)
    piv = g.expr(unreal.MaterialExpressionObjectPositionWS, -1600, 800)
    to_cam = g.op(unreal.MaterialExpressionSubtract, cam, piv, -1350, 720)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -1600, 920)
    t = g.expr(unreal.MaterialExpressionTime, -1600, 1000)
    # turn the upright card about its seat to face the camera: its u axis along the camera's right
    rel = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1600, 1100), piv, -1350, 1100)
    wpo = custom(g, "float2 f = normalize(C.xy + float2(1e-3, 0)); float u = (UV.x - 0.5) * W;"
                    "return float3(f.y * u, -f.x * u, R.z) - R;", f3,
                 {"C": (to_cam, ""), "UV": (uv, ""), "R": (rel, ""), "W": (g.const(CARD_W, -1350, 1200), "")}, -1000, 1100)
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    cheer = custom(g, "float w = WaveS * pow(saturate(cos(Az - WaveA)), 10.0);"
                      "return saturate((Ex * 1.15 + w - frac(Rnd * 31.7)) * 5.0);", f1,
                   {"Ex": (g.scalar("Excitement", 0.15, -1350, 300), ""), "WaveA": (g.scalar("WaveAngle", 0.0, -1350, 360), ""),
                    "WaveS": (g.scalar("WaveStrength", 0.0, -1350, 420), ""), "Az": (az, ""), "Rnd": (rnd, "")}, -1000, 340)
    samples = []
    for n, on in enumerate((0.0, 1.0)):
        cell = custom(g, CROWD_CELL_HLSL, f2, {"C": (to_cam, ""), "Yaw": (yaw, ""), "Rnd": (rnd, ""), "Kind": (kind, ""),
                                               "Cheer": (g.const(on, -1000, 100 + 60 * n), ""), "T": (t, ""), "UV": (uv, "")},
                      -800, 100 + 220 * n)
        tex = g.expr(unreal.MaterialExpressionTextureSample, -550, 100 + 220 * n, texture=atlas,
                     sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR)
        g.connect(cell, "", tex, "UVs")
        samples.append(tex)
    # As the near ghosts' glass: a faint veil (the mist's opacity, red) that lets the stone through, and
    # a glowing edge (green, the surface's fresnel) that outlines each figure against sunlit marble.
    # A white mist alone made a white wall of the crowd at any brightness (renders/crowd1, tune_g*).
    look = custom(g, "float a = saturate(lerp(A.r, B.r, Ch) * 1.6); float r = lerp(A.g, B.g, Ch);"
                     "return float2(a * (0.25 + 0.75 * r) * Op * saturate((length(C) - Near) / max(Wd, 1.0)), r);",
                  unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                  {"A": (samples[0], "RGB"), "B": (samples[1], "RGB"), "Ch": (cheer, ""), "Op": (g.scalar("Opacity", 0.6, -550, 560), ""),
                   "C": (to_cam, ""), "Near": (g.scalar("NearFade", 250.0, -550, 620), ""),
                   "Wd": (g.scalar("NearWidth", 500.0, -550, 680), "")}, -250, 250)
    alpha = g.mask(look, -50, 250, r=True)
    rim = g.mask(look, -50, 330, r=False, g=True)
    g.out(alpha, unreal.MaterialProperty.MP_OPACITY)
    # ghostly and cool against the warm stone, faintly by dress: pale togas, greyer tunics, dark cloaks,
    # a violet tinge to the women. The veil is darker than sunlit marble and only the edges glow, so a
    # figure reads as an outline in sun and in shade, not as snow on the steps; brighter while cheering
    tone = custom(g, """
float3 c = Kind < 0.5 ? float3(0.66, 0.80, 1.0) : Kind < 2.5 ? float3(0.52, 0.63, 0.80) :
           Kind < 4.5 ? float3(0.34, 0.42, 0.56) : Kind < 5.5 ? float3(0.46, 0.56, 0.72) : float3(0.72, 0.64, 0.96);
float v = frac(Rnd * 53.0);
return c * (0.3 + 1.7 * v * v) * (1.0 + 0.5 * Ch) * Glow * (0.12 + 2.4 * Rim) * A;""", f3,
                  {"Kind": (kind, ""), "Rnd": (rnd, ""), "Ch": (cheer, ""), "Glow": (g.scalar("Glow", 0.2, -250, 450), ""),
                   "A": (alpha, ""), "Rim": (rim, "")}, 150, 0)
    g.out(tone, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return ml.finish(mat)


def near_ghost_material():
    """The near ghosts (AColosseumCrowd): unlit and see-through, faint in the middle and glowing at the
    edges, tinted by dress as the cards are; they fade in where the cards fade out (7.5 to 2.5 m).
    Custom data per instance: 0 random, 1 the seated kind."""
    mat = ml.fresh_material("/Game/Runtime/M_NearGhost")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = ml.Graph(mat)
    f1, f3 = unreal.CustomMaterialOutputType.CMOT_FLOAT1, unreal.CustomMaterialOutputType.CMOT_FLOAT3
    rnd = g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1200, 0, data_index=0)
    kind = g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1200, 120, data_index=1)
    to_cam = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionCameraPositionWS, -1400, 300),
                  g.expr(unreal.MaterialExpressionObjectPositionWS, -1400, 400), -1150, 320)
    fres = g.expr(unreal.MaterialExpressionFresnel, -1150, 500, exponent=2.2, base_reflect_fraction=0.0)
    weight = g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1200, 240, data_index=2, const_default_value=1.0)
    alpha = custom(g, "return (0.10 + 0.75 * F) * Op * Wt * (1.0 - saturate((length(C) - Near) / max(Wd, 1.0)));", f1,
                   {"F": (fres, ""), "Op": (g.scalar("Opacity", 0.6, -900, 560), ""), "C": (to_cam, ""), "Wt": (weight, ""),
                    "Near": (g.scalar("NearFade", 250.0, -900, 620), ""), "Wd": (g.scalar("NearWidth", 500.0, -900, 680), "")}, -600, 400)
    g.out(alpha, unreal.MaterialProperty.MP_OPACITY)
    tone = custom(g, """
float3 c = Kind < 0.5 ? float3(0.66, 0.80, 1.0) : Kind < 2.5 ? float3(0.52, 0.63, 0.80) :
           Kind < 4.5 ? float3(0.34, 0.42, 0.56) : Kind < 5.5 ? float3(0.46, 0.56, 0.72) : float3(0.72, 0.64, 0.96);
return c * (0.8 + 0.4 * frac(Rnd * 53.0)) * Glow * (0.4 + 1.6 * F);""", f3,
                  {"Kind": (kind, ""), "Rnd": (rnd, ""), "Glow": (g.scalar("Glow", 0.35, -900, 100), ""), "F": (fres, "")}, -600, 0)
    g.out(tone, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return ml.finish(mat)


def wave_material():
    """Post-process: the old picture where the new scene lies beyond Radius, with a ragged misty edge."""
    mat = ml.fresh_material("/Game/Runtime/M_TimeWave")
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_POST_PROCESS)
    mat.set_editor_property("blendable_location", unreal.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)
    g = ml.Graph(mat)
    f3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
    uv = g.expr(unreal.MaterialExpressionScreenPosition, -1000, 0)
    old = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -700, 0, parameter_name="OldPicture",
                 texture=unreal.load_asset("/Engine/EngineResources/Black"), sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    g.connect(uv, "ViewportUV", old, "UVs")
    new = g.expr(unreal.MaterialExpressionSceneTexture, -700, 250, scene_texture_id=unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    depth = g.expr(unreal.MaterialExpressionSceneDepth, -700, 450)
    noise = g.expr(unreal.MaterialExpressionTextureSample, -700, 600, texture=unreal.load_asset(ml.NOISE_TEX))
    g.connect(uv, "ViewportUV", noise, "UVs")
    mix = custom(g, "float d = min(D, 50000.0) * (0.75 + 0.5 * N); float w = 150.0 + 0.25 * max(R, 0.0);"
                    "float k = saturate((R - d) / w); float m = k * (1.0 - k) * 4.0;"
                    "return lerp(Old, New.rgb, k) + m * float3(0.10, 0.12, 0.15);", f3,
                 {"Old": (old, "RGB"), "New": (new, "Color"), "D": (depth, ""), "N": (noise, "R"),
                  "R": (g.scalar("Radius", -1000.0, -700, 800), "")}, -300, 100)
    g.out(mix, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return ml.finish(mat)


def statue_material():
    maps, colour = fab_surfaces.statue_maps()
    return ml.build_statue_master("/Game/Materials/M_Statue", colour, look="colosseum_fx", maps=maps)


def statue_meshes():
    """Figures for the arches (blender/process_statues.py). Each stands a few times; what counts is the distance,
    so every copy is an actor with its own level of detail."""
    files = sorted(glob.glob(os.path.join(ROOT, "assets", "statues", "arches", "*.fbx")))
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")     # Interchange drops the paint
    meshes = import_files(files, "/Game/Statues", paint=True)
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 1")
    mat = statue_material()
    for name, mesh in meshes.items():
        if not mesh:
            raise RuntimeError("not imported: " + name)
        unreal.ColosseumParts.prepare_mesh(mesh, 16)
        unreal.ColosseumParts.set_detail_levels(mesh, [unreal.Vector2D(p, size) for p, size in ((1.0, 1.0), (.30, .35), (.08, .14), (.02, .05))])
        mesh.set_material(0, mat)
        assets.save_loaded_asset(mesh)
        size = mesh.get_bounding_box()
        log("statue %s: triangles %s, %.0f cm high from %.0f" % (name, [mesh.get_num_triangles(i) for i in range(mesh.get_num_lods())],
                                                                 size.max.z - size.min.z, size.min.z))


def place_statues(actors):
    slots = json.load(open(os.path.join(ROOT, "reference", "statue_slots.json")))
    for s in slots:
        x, y, z = s["position"]
        a = spawn(actors, unreal.StaticMeshActor, "Statue_%d_%02d_%s" % (s["storey"], s["bay"], s["statue"]), (x * 100, -y * 100, z * 100), (0, 0, -s["yaw"]))
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        c.set_static_mesh(unreal.load_asset("/Game/Statues/" + s["statue"]))
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    log("%d statues placed, %d figures" % (len(slots), len({s["statue"] for s in slots})))


def place_emperor(actors):
    """Hadrian at the games, seated in the imperial box (south, bay 60; blender/build_colosseum.py imperial_box, which
    leaves out its throne there), on a gilded throne of his own, with two praetorians behind him: animated figures
    (emperor.py, AColosseumFigure). They replace the painted statue that sat there (assets/statues/painted/hadrian_emperor)."""
    emperor.place_emperor(actors)


def place_landmarks(actors, rows):
    """The Colossus: one of the arch statues, scaled to the height recorded in reference/surroundings.json, in bronze."""
    data = {d["name"]: d for d in json.load(open(os.path.join(ROOT, "reference", "surroundings.json")))["landmarks"]}
    for name, x, y, z, yaw in rows:
        d = data[name]
        # its own copy of the arch figure with LOD 0 only: the packaged app traced its shadows against a coarser LOD
        # than the one drawn (only the coarsest ray tracing LOD stays resident; ray tracing ignores the forced LOD),
        # which left dark islands on the bronze. Costs the web about 150,000 triangles.
        src, path = "/Game/Statues/" + d["statue"], "/Game/Statues/%s_%s" % (d["statue"], name.lower())
        if not assets.does_asset_exist(path):
            assets.duplicate_asset(src, path)
        mesh = unreal.load_asset(path)
        if mesh.get_num_lods() > 1:
            # the commandlet has no editor subsystems registered: a plain instance does the same work
            (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.StaticMeshEditorSubsystem()).remove_lods(mesh)
            assets.save_loaded_asset(mesh, False)
        log("%s: %d LOD, %d triangles" % (path, mesh.get_num_lods(), mesh.get_num_triangles(0)))
        size = mesh.get_bounding_box()
        # the arch figure's own pedestal (statue_pedestal metres) is sunk into the landmark's base: the figure and
        # its round plinth make up statue_height, standing on the base's top
        foot = size.min.z + d.get("statue_pedestal", 0.0) * 100
        scale = d["statue_height"] * 100 / max(1.0, size.max.z - foot)
        # statue_sink: the pedestal's top under the base's top, not level with it (it flickered against the marble)
        a = spawn(actors, unreal.StaticMeshActor, name, (x * 100, -y * 100, z * 100 - foot * scale - d.get("statue_sink", 0.0) * 100), (0, 0, -yaw))
        a.set_actor_scale3d(unreal.Vector(scale, scale, scale))
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        c.set_static_mesh(mesh)
        # LOD 0 always: ray-traced shadows traced against another LOD than the one drawn left dark islands on the bronze
        c.set_editor_property("forced_lod_model", 1)
        for i in range(c.get_num_materials()):
            c.set_material(i, unreal.load_asset("/Game/Materials/MI_Bronze"))
        log("%s: %s, %.1f m, scale %.1f" % (name, d["statue"], d["statue_height"], scale))


# The torches (blender/torches.py SLOTS): the Pantheon's fire flipbook (assets/fire/flipbooks, CC0 JangaFX EmberGen
# simulation rendered by blender/render_fire_flipbook.py, sheet by tools/assemble_flipbook.py) on a camera-facing
# card, and a warm point light with a flicker light function. Flame size in cm; light in candelas, radius in cm.
TORCH_SHEET = os.path.join(SHARED, "assets", "fire", "flipbooks", "campfire_2x128_16x16.png")
TORCH_FLAME = dict(Width=24.0, Height=40.0, USpan=0.62, EmissiveStrength=8.0, FramesPerSecond=30.0)
# candela, radius (cm), shadows. Daylight is 4 lux here and the passages are dark, so the auto exposure opens
# up on them: a torch is a small fraction of a candela, or the walls go orange. No shadows: ray-traced ones cost
# 4-5 ms in the gate passage (bench gate_a, 2026-12); the radius keeps the light within a bay or two.
TORCH_LIGHT = {"passage": (0.025, 300.0, False), "corridor": (0.025, 300.0, False), "gate": (0.025, 260.0, False),
               "stair": (0.07, 650.0, False)}      # blender/access.lamps: stairwells, their doorways, the hypogeum
TORCH_TILT = (45.0, 45.0, 0.0)      # the card's bounds as a box, not a slab (the Pantheon's CARD_TILT): roll, pitch, yaw


def torch_materials():
    folder = "/Game/Runtime/Fire"
    sheet = "%s/%s" % (folder, os.path.splitext(os.path.basename(TORCH_SHEET))[0])
    tex = unreal.load_asset(sheet) if assets.does_asset_exist(sheet) else import_files([TORCH_SHEET], folder, texture=True)[sheet.split("/")[-1]]
    tex.set_editor_property("srgb", True)
    tex.set_editor_property("address_x", unreal.TextureAddress.TA_CLAMP)
    tex.set_editor_property("address_y", unreal.TextureAddress.TA_CLAMP)
    tex.set_editor_property("never_stream", True)
    assets.save_loaded_asset(tex)
    flame = ml.build_flame(folder + "/M_Flame", tex)
    path = folder + "/MI_Flame_Torch"
    mi = unreal.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(
        "MI_Flame_Torch", folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, flame)
    set_params(mi, TORCH_FLAME)
    # an open torch flame swings more than a lamp's, less than a bonfire's; the flipbook carries the licking
    flicker = ml.build_flicker(folder + "/M_TorchFlicker", 0.80, 1.10)
    return mi, flicker


def place_torches(actors, slots):
    if not slots:
        return
    flame, flicker = torch_materials()
    plane = unreal.load_asset("/Engine/BasicShapes/Plane")
    k = max(TORCH_FLAME["Width"], TORCH_FLAME["Height"]) / 100.0
    for s in slots:
        x, y, z = s["position"]
        a = spawn(actors, unreal.StaticMeshActor, "TorchFlame_" + s["name"], (x * 100, -y * 100, z * 100), TORCH_TILT)
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        c.set_static_mesh(plane)
        c.set_material(0, flame)
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        for p, v in (("cast_shadow", False), ("bounds_scale", 6.0), ("affect_dynamic_indirect_lighting", False), ("visible_in_ray_tracing", False)):
            c.set_editor_property(p, v)
        a.set_actor_scale3d(unreal.Vector(k, k, k))
        candela, radius, shadows = TORCH_LIGHT[s["kind"]]
        light = spawn(actors, unreal.PointLight, "TorchLight_" + s["name"], (x * 100, -y * 100, z * 100 + 15))
        lc = light.get_component_by_class(unreal.PointLightComponent)
        for p, v in (("mobility", unreal.ComponentMobility.MOVABLE), ("intensity_units", unreal.LightUnits.CANDELAS), ("intensity", candela),
                     ("use_temperature", True), ("temperature", 2700.0), ("attenuation_radius", radius), ("source_radius", 6.0),
                     ("soft_source_radius", 12.0), ("cast_shadows", shadows), ("volumetric_scattering_intensity", 0.0),
                     ("light_function_material", flicker), ("max_draw_distance", 4500.0), ("max_distance_fade_range", 1500.0)):
            lc.set_editor_property(p, v)
        if s["kind"] == "stair":                # many and close together: no light function (a pass of its own per light), nearer cut-off
            for p, v in (("light_function_material", None), ("max_draw_distance", 2500.0), ("max_distance_fade_range", 800.0)):
                lc.set_editor_property(p, v)
    log("torches: %d flames and lights" % len(slots))


def spawn(actors, cls, label, loc=(0, 0, 0), rot=(0, 0, 0)):
    a = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(*rot))
    a.set_actor_label(label)
    return a


def to_unreal(row):
    x, y, z, yaw, scale = row
    return unreal.Transform(unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, -yaw), unreal.Vector(scale, scale, scale))


# no collision where nobody walks or where it would only catch the visitor
NO_COLLISION = ("Ropes", "Awning", "OuterTrim", "MarbleTrim", "Curtain", "Mast", "Console", "Corbel", "Pilaster", "Shield", "Bench", "NetPole_Tip", "Stubs", "AtticTop",
                "Foliage", "Tuft", "FestiveFestoon", "FestivePendant", "FestivePodium", "FestiveDrape", "FestivePetals",
                "FestiveStreamer", "FestiveArchHanging", "FestiveVexillumFringe", "FestiveVexillumRed", "FestiveVexillumPurple", "ArchNumeral")


def state_map(actors, state, mats):
    folder = os.path.join(ROOT, "assets", "architecture", "fbx", state)
    manifest = json.load(open(os.path.join(folder, "manifest.json")))
    objects = manifest["objects"]
    meshes = import_files([os.path.join(folder, o["file"]) for o in objects], "/Game/Architecture/" + state.capitalize())
    world = unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    parts = spawn(actors, unreal.ColosseumParts, state.capitalize() + "_Parts")
    # the unbevelled twins of the parts people step on (blender/kit.py FLAT_COLLISION): each part's collision
    flat = {o["collision_for"]: meshes[o["name"]] for o in objects if o.get("collision_for")}
    for o in objects:
        mesh = meshes[o["name"]]
        if not mesh:
            raise RuntimeError("not imported: " + o["name"])
        if o.get("collision_for"):
            unreal.ColosseumParts.prepare_mesh(mesh, 1)
            mesh.get_editor_property("body_setup").set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
            assets.save_loaded_asset(mesh)
            continue                                 # never placed: only the collision of its part
        if o["part"] in flat:
            mesh.set_editor_property("complex_collision_mesh", flat[o["part"]])
        # No Nanite: ray tracing sees only its simplified stand-in, which gave false shadows on sunlit walls
        # and concave pieces need more Lumen captures than the usual 12
        unreal.ColosseumParts.prepare_mesh(mesh, 32)
        mesh.set_material(0, mats[o["material"]])
        if o["part"].startswith("MetaSudans"):
            fountain.prepare(o["part"], mesh)
        solid = not o["part"].startswith(NO_COLLISION)
        body = mesh.get_editor_property("body_setup")
        body.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
        body.set_editor_property("double_sided_geometry", True)
        assets.save_loaded_asset(mesh)
        if o["shared"]:
            groups = {}
            for row in manifest["instances"].get(o["part"], []):     # by eighths of the ring, for culling
                groups.setdefault(int((math.atan2(row[1] / 78, row[0] / 94) / math.tau % 1.0) * 8), []).append(to_unreal(row))
            for g in groups.values():
                parts.add_part(mesh, g, solid)
            continue
        a = spawn(actors, unreal.StaticMeshActor, o["name"])
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        c.set_static_mesh(mesh)
        if not solid:
            c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    if state == "past":
        place_statues(actors)
        place_emperor(actors)
        place_torches(actors, manifest.get("torches", []))
        fountain.place_all(actors)          # the desktop app's liquid falls (fountain.py; not in the web build)
        sailors.place_sailors(actors)       # the velarium's crew on the colonnade's roof (sailors.py)
    place_landmarks(actors, manifest.get("landmarks", []))
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, "/Game/Maps/" + state.capitalize()):
        raise RuntimeError("map not saved")
    log("%s: %d meshes, %d copies" % (state, len(meshes), sum(len(v) for v in manifest["instances"].values())))


def shared_map(actors):
    world = unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    # A June morning about half past nine. The long axis points about 112 degrees east of north, so the sun
    # stands 22 degrees round from the east entrance towards the north one, 42 degrees up.
    sun = spawn(actors, unreal.DirectionalLight, "Sun", (0, 0, 9000), (0, -42, 158)).get_component_by_class(unreal.DirectionalLightComponent)
    for k, v in (("mobility", unreal.ComponentMobility.MOVABLE), ("intensity", 4.0), ("atmosphere_sun_light", True), ("light_source_angle", 1.0)):
        sun.set_editor_property(k, v)
    spawn(actors, unreal.SkyAtmosphere, "SkyAtmosphere")
    sky = spawn(actors, unreal.SkyLight, "SkyLight", (0, 0, 6000)).get_component_by_class(unreal.SkyLightComponent)
    sky.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
    sky.set_editor_property("real_time_capture", True)
    # summer haze over the city: the ground ends 2.6 km out (blender/surroundings.py), the fog hides its edge
    fog = spawn(actors, unreal.ExponentialHeightFog, "Haze", (0, 0, 0)).get_component_by_class(unreal.ExponentialHeightFogComponent)
    for k, v in (("fog_density", 0.012), ("fog_height_falloff", 0.06), ("start_distance", 600.0 * 100), ("fog_max_opacity", 0.92),
                 ("fog_inscattering_luminance", unreal.LinearColor(0.42, 0.50, 0.62, 1.0))):
        fog.set_editor_property(k, v)
    clouds.add(actors, sun)      # the volumetric cumulus (clouds.py); CLOUDS=web: the browser's procedural sky (clouds_options.py)
    ppv = spawn(actors, unreal.PostProcessVolume, "PostProcess")
    ppv.set_editor_property("unbound", True)
    s = ppv.get_editor_property("settings")
    # The eye adapts, within limits: sunlit views keep the exposure that a fixed bias of 1.6 gave them (the upper
    # limit, luminance 1 / 2^1.6), corridors get at most two stops more. A fixed exposure left shade at 1/300 of sunlit stone.
    for k, v in (("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM), ("auto_exposure_apply_physical_camera_exposure", False),
                 ("auto_exposure_bias", 0.0), ("auto_exposure_min_brightness", 0.083), ("auto_exposure_max_brightness", 0.33),
                 ("auto_exposure_speed_up", 3.0), ("auto_exposure_speed_down", 1.5), ("bloom_intensity", 0.2),
                 ("local_exposure_highlight_contrast_scale", 0.6), ("local_exposure_shadow_contrast_scale", 0.7)):
        s.set_editor_property("override_" + k, True)
        s.set_editor_property(k, v)
    ppv.set_editor_property("settings", s)
    # COLOSSEUM_SHARED_MAP saves the sky map elsewhere, to try other clouds without touching the game's map (clouds.py)
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, os.environ.get("COLOSSEUM_SHARED_MAP", "/Game/Maps/Colosseum")):
        raise RuntimeError("map not saved")


def crowd_assets():
    """The audience (AColosseumCrowd): the card with its atlas and material, the near figures with theirs."""
    crowd = os.path.join(ROOT, "assets", "crowd")
    log("crowd look " + ("old" if CROWD_LOOK == "0" else "full"))
    figures = os.path.join(ROOT, "ue", "Colosseum", "Content", "Data", "crowd_figures.txt")
    if CROWD_LOOK != "0":
        crowd_look.build(ROOT, import_files)
        return
    if os.path.exists(figures):
        os.remove(figures)                  # the crowd takes the old look when this list is not there
    atlas = import_files([os.path.join(crowd, "atlas.png")], "/Game/Runtime", texture=True)["atlas"]
    atlas.set_editor_property("srgb", False)
    atlas.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)   # opacity and edge glow
    atlas.set_editor_property("never_stream", True)      # every card samples it: no blurry start
    assets.save_loaded_asset(atlas)
    card = import_files([os.path.join(crowd, "CrowdCard.fbx")], "/Game/Runtime")["CrowdCard"]
    ns = card.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", False)
    card.set_editor_property("nanite_settings", ns)
    ext = unreal.Vector(70, 70, 10)     # the card turns in the material: its bounds must hold it at every angle
    card.set_editor_property("positive_bounds_extension", ext)
    card.set_editor_property("negative_bounds_extension", ext)
    card.set_material(0, crowd_material(atlas))
    assets.save_loaded_asset(card)
    near = near_ghost_material()
    files = sorted(glob.glob(os.path.join(crowd, "near", "Ghost*.fbx")))
    for name, mesh in import_files(files, "/Game/Runtime").items():
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", ns)
        mesh.set_material(0, near)
        assets.save_loaded_asset(mesh)


def runtime_assets():
    crowd_assets()
    wave_material()
    # the arena's ghosts (AColosseumArena): the Pantheon's marched mist
    ml.build_ghost_mist("/Game/Runtime/M_GhostMist", unreal.load_asset("/Engine/EngineResources/Black"))


def gladiator_assets():
    """The arena's gladiators (AColosseumArena::SpawnBodies): the MetaHuman body as a plain skeletal mesh (exported
    from the GhostMH test project, so no MetaHuman plugin is needed here), the six types' kit (assets/gladiators/kit,
    attachment table in its README) and the ghost skin they are drawn in."""
    src = os.path.join(ROOT, "assets", "gladiators")
    dest = "/Game/Runtime/Gladiators"
    t = unreal.AssetImportTask()
    for k, v in (("filename", os.path.join(src, "Gladiator_FullBody.fbx")), ("destination_path", dest), ("automated", True),
                 ("replace_existing", True), ("save", True)):
        t.set_editor_property(k, v)
    o = unreal.FbxImportUI()
    for k, v in (("import_mesh", True), ("import_as_skeletal", True), ("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH),
                 ("import_materials", False), ("import_textures", False), ("import_animations", False), ("create_physics_asset", False)):
        o.set_editor_property(k, v)

    t.set_editor_property("options", o)
    tools.import_asset_tasks([t])
    body = unreal.load_asset(dest + "/Gladiator_FullBody")
    if not body:
        raise RuntimeError("gladiator body not imported")
    log("gladiator body: %s" % body.get_path_name())
    ml.build_ghost_skin(dest + "/M_GhostSkin")
    # the men as they are shown now, solid and lit: the body in material slots, the kit with its materials (the
    # same kit meshes serve the old ghost look, -ColosseumGhostFighters, which overrides every slot)
    gladiator_look.build(dest)


def main():
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if "runtime" in WHAT:
        runtime_assets()
    elif "crowd" in WHAT:
        crowd_assets()
    if "runtime" in WHAT or "gladiators" in WHAT:
        gladiator_assets()
    if "grooms-lib" in WHAT:
        import crowd_grooms
        crowd_grooms.export_lib(os.path.join(ROOT, "assets", "crowd", "grooms", "lib"))
    if "grooms" in WHAT:
        import crowd_grooms
        crowd_grooms.import_figs(os.path.join(ROOT, "assets", "crowd", "grooms", "out"))
    if "statues" in WHAT:
        statue_meshes()
    if "emperor" in WHAT:
        emperor.emperor_assets()
    if "sound" in WHAT:
        sound.sound_assets()
    if "sailors" in WHAT:
        sailors.sailor_assets(import_files)
        if "past" not in WHAT:
            sailors.update_past(actors)
    if "past" in WHAT or "ruin" in WHAT:
        mats = stone_materials()
        statue_material()
        for state in ("past", "ruin"):
            if state in WHAT:
                state_map(actors, state, mats)
    elif "materials" in WHAT:
        stone_materials()
        statue_material()
    if "shared" in WHAT:
        shared_map(actors)
    if "invaders" in WHAT:
        invaders.invader_assets()
    # the browser version's per-platform settings (web_prep.py): only the Wasm cook reads them. "web" alone sets them on
    # the content as it is; COLOSSEUM_WEB=1 sets them again after any other target (a rebuilt statue or near spectator
    # starts with a minimum LOD of 0 on every platform)
    if "web" in WHAT or os.environ.get("COLOSSEUM_WEB") == "1":
        import web_prep
        web_prep.build()
    log("done: " + " ".join(WHAT))


main()

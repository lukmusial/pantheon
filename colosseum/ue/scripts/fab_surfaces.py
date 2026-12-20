"""The Colosseum's surfaces on the Megascans sets from Fab (shared/assets/fab/manifest.md), drawn by the stone
master's upgraded surface (material_lib.build_stone_master(fx=True)) and the statue master's maps.

build_scene.py's STONES table keeps each family's colour, brightness, roughness and weathering; FAB below says
which set draws it, how it is projected and what the new surface adds. The tint is carried over: it is scaled
by the old set's mean colour over the new set's (MEANS, linear, measured from the 4K colour maps), so a family
keeps the colour it was given and gains the new set's detail.

Projection 1 (the mesh's UVs in metres, blender/kit.py) for the amphitheatre's walls and floors, so every ashlar
block or slab gets its own piece of the texture; 2 (one projection per face) for the city's flat-faced houses and
roofs; 0 (world-aligned) for the rest. ParallaxDepth (cm) and the detail normal are desktop-only in the material.
"""

import unreal

mel = unreal.MaterialEditingLibrary
assets = unreal.EditorAssetLibrary

SETS = {"wjpkbiev": "Travertine_Marble", "thzldg2qx": "Roman_Limestone_Wall", "tetmdb0k": "Roman_Brick_Wall",
        "tgzkdehv": "Ziarat_White_Marble", "ubxldfwbw": "Wooden_Planks", "thjldijbw": "Cobblestone", "tfqnfggs": "Red_Roof_Tiles",
        "teqlebdg": "Stone_Wall", "ugxodcls": "Stucco_Wall", "ubqnfetaw": "Rough_Wall_Plaster"}
HAS_H = {"wjpkbiev", "thzldg2qx", "tetmdb0k", "ubxldfwbw", "thjldijbw", "teqlebdg", "ugxodcls", "ubqnfetaw"}
ASPECT = {"wjpkbiev": 2.0, "tfqnfggs": 2.0}
# mean linear colour of each colour map (256 px copies): the old ambientCG sets and the new ones
MEANS = {"Plaster001": (.680, .653, .630), "Travertine009": (.741, .601, .414), "Marble021": (.901, .890, .876),
         "Planks039": (.498, .326, .146), "Ground054": (.332, .257, .155), "RoofingTiles006": (.182, .061, .028),
         "Latericium": (.520, .365, .270),
         "wjpkbiev": (.380, .332, .266), "thzldg2qx": (.373, .274, .182), "tetmdb0k": (.238, .210, .201), "tgzkdehv": (.318, .315, .313),
         "ubxldfwbw": (.257, .127, .067), "thjldijbw": (.166, .139, .112), "tfqnfggs": (.119, .070, .041), "teqlebdg": (.118, .103, .084),
         "ugxodcls": (.365, .258, .142), "ubqnfetaw": (.692, .600, .430)}

# each height map's 1st..99th percentile (4K maps): stretched to 0..1 for the parallax, the pores and the grime
HRANGE = {"wjpkbiev": (.78, .92), "thzldg2qx": (.27, .90), "tetmdb0k": (.13, .91), "ubxldfwbw": (.07, .78), "teqlebdg": (.05, .99),
          "ugxodcls": (.05, .28), "ubqnfetaw": (.43, .63)}

# each ORM map's median green (roughness), so RoughMean makes STONES' Roughness the set's average; the Ziarat
# marble's ORM has no occlusion (red 0 everywhere: it turned the podium's trims, and the statues, black in shade)
ROUGH_MEAN = {"wjpkbiev": .80, "teqlebdg": .88, "tgzkdehv": .21, "thzldg2qx": .80, "tetmdb0k": .77, "ubxldfwbw": .85,
              "tfqnfggs": .87, "ugxodcls": .89, "ubqnfetaw": .77}
NO_AO = {"tgzkdehv"}

# The Mac app caps world textures at 2048 px (Config/DefaultDeviceProfiles.ini), so a 4K set over 2.2 m keeps
# about 9 texels a cm: at 1 m from a wall (1920 px, 70 degrees) the screen has about 14 px a cm. The detail layer
# (the set's own normal and colour grain at DetailTile cm, within DetailFade cm) gives the close-up texture back.
_DETAIL = dict(DetailTile=40.0, DetailStrength=.9, DetailFade=450.0, DetailColour=.5)
# the amphitheatre's cut stone: its own piece of texture per block, joints cut in (chamfer, occlusion, shade), worn edges
# Joints are fine lines (real ones 0.5-1.5 cm, softly occluded): 8 mm chamfers, the occlusion in the joint itself
# (the 2.5 cm chamfers, JointAO .75 and the line shade .55 together drew thick black bands, staged Mac app 2026-12-20)
_ASHLAR = dict(_DETAIL, Projection=1, BlockShift=1, BlockFlip=1, BlockRotate=4.0, JointDepth=.006, JointBevel=.008, JointAO=.5,
               JointShade=.3, EdgeWear=.5, MacroAmount=.10, AshlarLineShade=.78)
_CITY = dict(Projection=2, InstanceVar=.55, CornerDark=.30, EaveDark=.42, MacroAmount=.14, MacroScale=700.0, StreakAmount=.30,
             StreakWidth=160.0, StreakLength=900.0)
# The brick set (Roman Brick Wall, 2 m: about 30 courses, a 4 cm brick and 2.5 cm of mortar each) draws its bricks
# hardly brighter than its grey mortar, and its height map has broad low bands across several courses: the pores
# and the grime keyed to the height drew those bands as dark smeared patches and horizontal streaks (staged Mac app,
# 2026-12-20), so the brick has neither, and ColourSaturation brings the red courses out of the mortar.
# Brick (the ruin's walls and podium) is world-aligned (0): the podium's ring UVs (kit.py _ring_uv on an eroded
# mesh) swap between along-the-ring and radius from face to face, which smeared the set; a sharp triplanar keeps one
# projection per face (both side projections share the courses' height, so blends do not blur them). BrickOld (the
# ruin's hypogeum, box UVs) keeps the mesh-UV projection (1) that read as good brick in round 2.
_BRICK = dict(_DETAIL, DetailColour=0.0, DetailStrength=.4, AshlarMix=0.0, PoreShade=0.0, ColourSaturation=2.0, ColourContrast=1.3)
# the paving's joints as they were (approved): its own chamfers, the old occlusion and line shade
_FLOORJ = dict(JointAO=.75, AshlarLineShade=.55)
# the ruin: deeper joints, grime in the low and occluded parts, in patches
_RUIN = dict(GrimeCavity=.55, MacroAmount=.18, MacroHue=.08)
# STONES name: (set, tile cm, parameters over STONES' own)
def _p(*parts, **more):
    """The parameter sets merged in order, the later ones winning."""
    out = {}
    for d in parts + (more,):
        out.update(d)
    return out


FAB = {
    "Travertine": ("wjpkbiev", 220, _p(_ASHLAR, NormalStrength=1.6, ParallaxDepth=1.0, PoreShade=.55, PoreLevel=.40)),
    "TravertineOld": ("wjpkbiev", 220, _p(_ASHLAR, _RUIN, NormalStrength=2.0, JointDepth=.01, JointBevel=.012, JointAO=.6, JointShade=.4,
                                           EdgeWear=.25, ParallaxDepth=1.6, PoreShade=.65, PoreLevel=.50)),
    "NumeralRed": ("wjpkbiev", 220, _p(_DETAIL, Projection=1, NormalStrength=1.2, PoreShade=.4, PoreLevel=.4)),
    "NumeralWorn": ("wjpkbiev", 220, _p(_DETAIL, Projection=1, NormalStrength=1.6, PoreShade=.5, PoreLevel=.45)),
    "Floor": ("thzldg2qx", 200, _p(_ASHLAR, _FLOORJ, BlockRotate=0.0, NormalStrength=1.3, JointDepth=.012, JointBevel=.015, JointShade=.45,
                                     ParallaxDepth=2.5, EdgeWear=.7, PoreShade=.3, PoreLevel=.12)),
    "Paving": ("thzldg2qx", 200, _p(_ASHLAR, _FLOORJ, BlockRotate=0.0, NormalStrength=1.4, JointDepth=.015, JointBevel=.02, JointShade=.5,
                                      ParallaxDepth=3.0, EdgeWear=.6, PoreShade=.3, PoreLevel=.12)),
    "FloorOld": ("thzldg2qx", 200, _p(_ASHLAR, _FLOORJ, _RUIN, BlockRotate=0.0, NormalStrength=1.7, JointDepth=.03, JointBevel=.035, JointShade=.6,
                                        ParallaxDepth=3.5, EdgeWear=.4, PoreShade=.4, PoreLevel=.15)),
    # world-aligned (0): the seats' treads have no extent in the mesh's V (metres up the wall), so the UV projection
    # smeared the marble across them. The Ziarat set's soft grey swirls read as grainy sand on the seats (staged Mac
    # app, 2026-12-20), so the master's veins (VEINS, VeinMix) colour it as before the Fab sets: fine veins from its
    # darkest lines (VeinLevel its 8th percentile, sRGB) on clean white; polished (Roughness .3), little grain,
    # no grime in 130 AD. 2 m, the set's own size.
    "Marble": ("tgzkdehv", 200, _p(_ASHLAR, Projection=0, BlockRotate=8.0, NormalStrength=.3, JointDepth=.006, JointBevel=.008, JointShade=.3,
                                     EdgeWear=.4, Roughness=.30, RoughVar=.08, MacroAmount=.03, DetailStrength=.12, DetailColour=0.0,
                                     VeinMix=1.0, VeinLevel=.545, VeinContrast=10.0,
                                     TexMedian=.60, DetailAmount=.15)),
    "MarbleOld": ("tgzkdehv", 220, _p(_DETAIL, _RUIN, GrimeCavity=.4, VeinMix=0.0, NormalStrength=.9, CavityShade=.5, DetailStrength=.6)),
    "Stucco": ("ugxodcls", 260, _p(_DETAIL, Projection=0, NormalStrength=1.4, MacroAmount=.12, DetailStrength=.7, DetailColour=.4,
                                     PoreShade=.25, PoreLevel=.15)),
    "OldPlaster": ("ubqnfetaw", 240, _p(_DETAIL, _RUIN, GrimeCavity=.5, Projection=0, NormalStrength=1.7, ParallaxDepth=1.2,
                                          PoreShade=.3, PoreLevel=.2)),
    "Tufa": ("teqlebdg", 260, _p(_DETAIL, _RUIN, GrimeCavity=.45, Projection=0, NormalStrength=1.6, ParallaxDepth=3.0,
                                   PoreShade=.35, PoreLevel=.10)),
    "Brick": ("tetmdb0k", 200, _p(_BRICK, Projection=0, TriplanarSharpness=12.0, NormalStrength=1.4, ParallaxDepth=1.5,
                                    MacroAmount=.12, EdgeWear=.3)),
    "BrickOld": ("tetmdb0k", 200, _p(_BRICK, _RUIN, GrimeCavity=.15, Projection=1, NormalStrength=1.4, ParallaxDepth=1.2,
                                       MacroAmount=.16, EdgeWear=.2, ColourSaturation=1.8)),
    "Latericium": ("tetmdb0k", 200, _p(_DETAIL, DetailColour=0.0, DetailStrength=.4, Projection=0, NormalStrength=1.6, ParallaxDepth=2.5, MacroAmount=.16, PoreShade=.40, PoreLevel=.30)),
    "DeckBoards": ("ubxldfwbw", 300, _p(_DETAIL, Projection=0, NormalStrength=1.2, ParallaxDepth=1.2, MacroAmount=.14, EdgeWear=.3,
                                          GrimeCavity=.3)),
    "Wood": ("ubxldfwbw", 180, _p(_DETAIL, Projection=0, NormalStrength=1.1, MacroAmount=.10)),
    "Pitch": ("ubxldfwbw", 60, _p(Projection=0, NormalStrength=.8)),
    "RoofTiles": ("tfqnfggs", 200, _p(_CITY, CornerDark=0.0, EaveDark=0.0, StreakAmount=0.0, NormalStrength=1.1, MacroAmount=.18)),
    "StuccoOchre": ("ugxodcls", 300, _p(_CITY, NormalStrength=1.0)),
    "StuccoRed": ("ugxodcls", 300, _p(_CITY, NormalStrength=1.0)),
    "StuccoPale": ("ugxodcls", 300, _p(_CITY, NormalStrength=1.0)),
    "Window": ("ugxodcls", 300, _p(Projection=2, NormalStrength=.5)),
    "Water": ("ugxodcls", 400, _p(Projection=0, NormalStrength=.05, AOAmount=0.0, RoughTexture=0.0, RoughVar=0.0, CavityRough=0.0)),
}
# families whose carried-over tint reads wrong on the new set: (BaseColor, Brightness) given outright
TINT = {"DeckBoards": ((.75, .95, 1.25), .85),      # weathered timber, grey-brown (the sand's tint made it pale)
        # the brick set has its own red bricks and grey mortar: the plaster's carried tint turned both orange and flat
        "Brick": ((1.35, 1.10, .95), 1.0), "BrickOld": ((1.25, 1.05, .95), .85), "Latericium": ((1.40, 1.10, .92), .95)}


def carry(tint, old, new, bright):
    """The tint scaled by the old set's mean colour over the new one's; above 2.4 the whole colour is scaled down
    and the rest moved to the brightness, so the hue stays (clamping each channel turned the stucco houses green)."""
    t = [max(.05, c * o / n) for c, o, n in zip(tint, old, new)]
    k = max(1.0, max(t) / 2.4)
    return [c / k for c in t], bright * k
STATUE_SET = "tgzkdehv"
LOD_GROUP = {"N": unreal.TextureGroup.TEXTUREGROUP_WORLD_NORMAL_MAP, "ORM": unreal.TextureGroup.TEXTUREGROUP_WORLD_SPECULAR,
             "H": unreal.TextureGroup.TEXTUREGROUP_WORLD_SPECULAR}


def texture(sid, kind):
    """A set's map; normal, ORM and height maps go to the texture groups the web profile caps at 512 (the Mac
    profile caps World, WorldNormalMap and WorldSpecular alike at 2048, so the desktop is unchanged)."""
    path = "/Game/Fab/Megascans/Surfaces/%s_%s/High/%s_tier_1/Textures/T_%s_4K_%s" % (SETS[sid], sid, sid, sid, kind)
    if not assets.does_asset_exist(path):
        return None
    tex = unreal.load_asset(path)
    if kind in LOD_GROUP and tex.get_editor_property("lod_group") != LOD_GROUP[kind]:
        tex.set_editor_property("lod_group", LOD_GROUP[kind])
        assets.save_loaded_asset(tex)
    return tex


def apply(mi, name, old_set, tint, values):
    """Point the instance at its Fab set (textures, carried-over tint, the FAB parameters). Returns the scalar values
    to set, or None when the family stays on its ambientCG set."""
    if name not in FAB:
        return None
    sid, tile, more = FAB[name]
    for param, kind in (("Albedo", "B"), ("NormalMap", "N"), ("ORMMap", "ORM"), ("HeightMap", "H")):
        tex = texture(sid, kind) if (kind != "H" or sid in HAS_H) else None
        if tex:
            mel.set_material_instance_texture_parameter_value(mi, param, tex)
    old, new = MEANS.get(old_set, MEANS["Plaster001"]), MEANS[sid]
    out = dict(values)
    t, out["Brightness"] = carry(tint, old, new, values.get("Brightness", 1.0))
    if name in TINT:
        t, out["Brightness"] = TINT[name]
    mel.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(t[0], t[1], t[2], 1.0))
    out.update(TileSize=tile, TexAspect=ASPECT.get(sid, 1.0), RoughnessMapOn=0.0, RoughMean=ROUGH_MEAN.get(sid, .65), RoughTexture=.9)
    if sid not in HAS_H:
        more = dict(more, ParallaxDepth=0.0, PoreShade=0.0)
    else:
        out.update(HeightLo=HRANGE[sid][0], HeightHi=HRANGE[sid][1])
    out.update(more)
    if sid in NO_AO:
        out.update(AOAmount=0.0, CavityShade=0.0, CavityRough=0.0)
    return out


def statue_maps():
    return ({"normal": texture(STATUE_SET, "N"), "orm": texture(STATUE_SET, "ORM"), "ao": 0.0 if STATUE_SET in NO_AO else 1.0},
            texture(STATUE_SET, "B"))


# Streets and squares of setts (M_Road mode 1): the Megascans Cobblestone in place of PavingStones127; its ORM map's
# green is the roughness (RoughG). The tint is carried over as for the stone.
ROAD_SETS = {"RoadSetts": "thjldijbw", "AreaSetts": "thjldijbw", "Sidewalk": "thjldijbw"}
_PAVING127 = (.086, .083, .076)     # mean linear colour of PavingStones127's colour map


def road(name, values):
    sid = ROAD_SETS.get(name)
    if not sid:
        return values
    out = dict(values, Albedo=texture(sid, "B"), NormalMap=texture(sid, "N"), RoughnessMap=texture(sid, "ORM"), RoughG=1.0)
    tint = out.get("BaseColor", (1.0, 1.0, 1.0))
    # a little warmer than the carried tint: under the open sky the grey setts read blue (before and after)
    t, k = carry([c * w for c, w in zip(tint, (1.06, 1.0, .88))], _PAVING127, MEANS[sid], 1.0)
    out["BaseColor"] = tuple(c * k for c in t)      # the road master has no brightness: keep the scale in the tint
    return out

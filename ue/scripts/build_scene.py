"""The level: materials, meshes and the three maps.

    ue/build.sh [past] [ruin] [shared] [runtime] [statues]        (nothing named: all)

"statues" imports the figures again; "past" alone places those already imported.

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
import material_lib as ml  # noqa: E402

assets, tools, mel = ml.assets, ml.tools, ml.mel
WHAT = os.environ.get("COLOSSEUM_BUILD", "").split() or ["runtime", "statues", "past", "ruin", "shared"]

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
    "Bark": ("Rock062", (.62, .50, .42), .55, 120, .95, 1.5, {}),
    # crowns: the grass texture, small and dark, gives a leafy speckle at a distance
    "Foliage": ("Grass004", (.55, .62, .38), .55, 90, .95, 2.0, {}),
    "Basalt": ("PavingStones070", (.42, .42, .44), .45, 160, .8, 1.0, {}),     # Roman roads: polygonal basalt
    "Water": ("Plaster001", (.30, .40, .44), .30, 400, .04, .05, {}),
    "FoliageDark": ("Grass004", (.42, .50, .34), .38, 70, .95, 2.0, {}),
    "Bronze": ("Metal008", (1.0, .72, .42), .9, 120, .42, .4, dict(Metallic=1.0)),
    "Gilded": ("Metal048C", (1.0, .80, .42), 1.0, 60, .38, .2, dict(Metallic=.9)),
    "Purple": ("Fabric061", (.36, .05, .20), .9, 12, .85, .6, {}),
    "Rope": ("Fabric061", (.75, .62, .42), .9, 10, .9, .6, {}),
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
    files = [os.path.join(ROOT, "assets", "textures", "%s_4K" % t, "%s_4K-JPG_%s.jpg" % (t, k)) for t in ids for k in ("Color", "Roughness", "NormalDX")]
    files = [f for f in files if not assets.does_asset_exist("/Game/Textures/" + os.path.basename(f)[:-4])]
    if files:
        for f, tex in zip(files, import_files(files, "/Game/Textures", texture=True).values()):
            if "_Color" not in f:
                tex.set_editor_property("srgb", False)
                tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if "Normal" in f
                                        else unreal.TextureCompressionSettings.TC_GRAYSCALE)
                assets.save_loaded_asset(tex)
    master = ml.build_stone_master("/Game/Materials/M_Stone")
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
        for k, v in values.items():
            mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
        assets.save_loaded_asset(mi)
        out[name] = mi
    out["Linen"] = linen_material()
    return out


def linen_material():
    """The awning: thin undyed cloth that glows when the sun is behind it; strips differ a little."""
    mat = ml.fresh_material("/Game/Materials/M_Linen")
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("two_sided", True)
    g = ml.Graph(mat)
    f3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
    wp, vc = g.expr(unreal.MaterialExpressionWorldPosition, -900, 0), g.expr(unreal.MaterialExpressionVertexColor, -900, 150)
    col = custom(g, "float w = 0.94 + 0.06 * sin(P.x * 0.9) * sin(P.y * 0.9); return lerp(float3(0.66,0.58,0.44), float3(0.80,0.74,0.62), V) * w;", f3,
                 {"P": (wp, ""), "V": (vc, "R")}, -500, 0)
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.mul(col, g.const(.55, -500, 220), -250, 160), unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    g.out(g.const(.95, -250, 300), unreal.MaterialProperty.MP_ROUGHNESS)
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
                     "return float2(a * (0.25 + 0.75 * r) * Op * saturate((length(C) - Near) / 500.0), r);",
                  unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                  {"A": (samples[0], "RGB"), "B": (samples[1], "RGB"), "Ch": (cheer, ""), "Op": (g.scalar("Opacity", 0.6, -550, 560), ""),
                   "C": (to_cam, ""), "Near": (g.scalar("NearFade", 250.0, -550, 620), "")}, -250, 250)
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
    alpha = custom(g, "return (0.10 + 0.75 * F) * Op * (1.0 - saturate((length(C) - Near) / 500.0));", f1,
                   {"F": (fres, ""), "Op": (g.scalar("Opacity", 0.6, -900, 560), ""), "C": (to_cam, ""),
                    "Near": (g.scalar("NearFade", 250.0, -900, 620), "")}, -600, 400)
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
    return ml.build_statue_master("/Game/Materials/M_Statue", unreal.load_asset("/Game/Textures/Marble021_4K-JPG_Color"))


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


def place_landmarks(actors, rows):
    """The Colossus: one of the arch statues, scaled to the height recorded in reference/surroundings.json, in bronze."""
    data = {d["name"]: d for d in json.load(open(os.path.join(ROOT, "reference", "surroundings.json")))["landmarks"]}
    for name, x, y, z, yaw in rows:
        d = data[name]
        mesh = unreal.load_asset("/Game/Statues/" + d["statue"])
        size = mesh.get_bounding_box()
        scale = d["statue_height"] * 100 / max(1.0, size.max.z - size.min.z)
        a = spawn(actors, unreal.StaticMeshActor, name, (x * 100, -y * 100, z * 100 - size.min.z * scale), (0, 0, -yaw))
        a.set_actor_scale3d(unreal.Vector(scale, scale, scale))
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        c.set_static_mesh(mesh)
        for i in range(c.get_num_materials()):
            c.set_material(i, unreal.load_asset("/Game/Materials/MI_Bronze"))
        log("%s: %s, %.1f m, scale %.1f" % (name, d["statue"], d["statue_height"], scale))


def spawn(actors, cls, label, loc=(0, 0, 0), rot=(0, 0, 0)):
    a = actors.spawn_actor_from_class(cls, unreal.Vector(*loc), unreal.Rotator(*rot))
    a.set_actor_label(label)
    return a


def to_unreal(row):
    x, y, z, yaw, scale = row
    return unreal.Transform(unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, -yaw), unreal.Vector(scale, scale, scale))


# no collision where nobody walks or where it would only catch the visitor
NO_COLLISION = ("Ropes", "Awning", "OuterTrim", "MarbleTrim", "Curtain", "Mast", "Console", "Corbel", "Pilaster", "Shield", "Bench", "NetPole_Tip", "Stubs", "AtticTop")


def state_map(actors, state, mats):
    folder = os.path.join(ROOT, "assets", "architecture", "fbx", state)
    manifest = json.load(open(os.path.join(folder, "manifest.json")))
    objects = manifest["objects"]
    meshes = import_files([os.path.join(folder, o["file"]) for o in objects], "/Game/Architecture/" + state.capitalize())
    world = unreal.EditorLoadingAndSavingUtils.new_blank_map(False)
    parts = spawn(actors, unreal.ColosseumParts, state.capitalize() + "_Parts")
    for o in objects:
        mesh = meshes[o["name"]]
        if not mesh:
            raise RuntimeError("not imported: " + o["name"])
        # No Nanite: ray tracing sees only its simplified stand-in, which gave false shadows on sunlit walls
        # and concave pieces need more Lumen captures than the usual 12
        unreal.ColosseumParts.prepare_mesh(mesh, 32)
        mesh.set_material(0, mats[o["material"]])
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
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, "/Game/Maps/Colosseum"):
        raise RuntimeError("map not saved")


def runtime_assets():
    crowd = os.path.join(ROOT, "assets", "crowd")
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
    wave_material()
    near = near_ghost_material()
    files = sorted(glob.glob(os.path.join(crowd, "near", "Ghost*.fbx")))
    for name, mesh in import_files(files, "/Game/Runtime").items():
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", ns)
        mesh.set_material(0, near)
        assets.save_loaded_asset(mesh)
    # the arena's ghosts (AColosseumArena): the Pantheon's marched mist
    ml.build_ghost_mist("/Game/Runtime/M_GhostMist", unreal.load_asset("/Engine/EngineResources/Black"))


def main():
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if "runtime" in WHAT:
        runtime_assets()
    if "statues" in WHAT:
        statue_meshes()
    if "past" in WHAT or "ruin" in WHAT:
        mats = stone_materials()
        for state in ("past", "ruin"):
            if state in WHAT:
                state_map(actors, state, mats)
    elif "materials" in WHAT:
        stone_materials()
        statue_material()
    if "shared" in WHAT:
        shared_map(actors)
    log("done: " + " ".join(WHAT))


main()

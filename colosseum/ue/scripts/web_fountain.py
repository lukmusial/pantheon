"""The web's water for the Meta Sudans (crowd26, 2026-12-21).

The Mac draws the falls as liquid: a baked FLIP simulation (a looping Geometry Cache of one wedge, 16 copies round the
drip edge) with a live FLIP band near the visitor (fountain.py place_baked). Both are Mac-only: web_arch.py leaves them
out of the web maps (drop_mac_only), and the web was left with the masked threads, which read as thin streaks over a
bare drum. Here the web gets a still stand-in at no simulation cost: one frame of the same Alembic as a static mesh
(about 21,000 triangles), placed like the Mac's 16 wedges, in the Mac's own unlit additive liquid material
(fountain._liquid_material: a faint sky-coloured sheen, stronger edge-on); crowd27: glassy lit translucent water
instead (water_material; FOUNTAIN_WEB_WATER=sheen goes back to the Mac's additive sheen). As on the Mac, the masked falls and veil are
switched off (custom primitive data "Desk" = 1); their mist and spouts stay.

web_arch.py calls place() on the past's web map copy after drop_mac_only; build() makes the assets when missing.
FOUNTAIN_WEB_FRAME picks the frame (of 90), FOUNTAIN_WEB_HIDE_MASKED=0 keeps the masked threads as well.
"""
import math
import os
import sys

import unreal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fountain  # noqa: E402  (its constants and material_lib)

ml = fountain.ml
assets = ml.assets
MP = unreal.MaterialProperty

MESH = "/Game/Web/Fountain/SM_MetaFallsFrame"
MAT = "/Game/Web/Fountain/MI_WebFallsLiquid"
FRAME = int(os.environ.get("FOUNTAIN_WEB_FRAME", "45"))
HIDE_MASKED = os.environ.get("FOUNTAIN_WEB_HIDE_MASKED", "1") == "1"
FALL = "/Game/Architecture/Past/Past_MetaSudansFall"

LIQUID_MAT = "/Game/Fountain/M_FountainLiquid"   # the Mac's (fountain._liquid_material); not in web_arch.MAC_ONLY


WATER = "/Game/Web/Fountain/M_WebFallsWater"


def _enum(t, *names):
    for n in names:
        if hasattr(getattr(unreal, t, None), n):
            return getattr(getattr(unreal, t), n)
    return None


def water_material():
    """Glassy water for the still frame (crowd27), after the Mac's near falls (fountain_flip.py M_FlipWater: lit
    translucent, two-sided, dark tint, roughness 0.06, opacity 0.05 face-on to 0.40 edge-on by Fresnel, refraction
    1.25) but drawn at every distance (the Mac's fades out past 23.5 m, where its baked wedges take over). The mobile
    renderer lights translucency forward (sun specular on the frame's ripples, the sky light); its shaded side would
    go near-black (fountain._liquid_material's note), so a faint sky-coloured sheen, stronger edge-on, is added as
    emissive. The crowd26 stand-in (the Mac's additive sheen, Hold 1, 16 overlapping wedges) read as a frosted sheet."""
    if assets.does_asset_exist(WATER) and os.environ.get("FOUNTAIN_WEB_WATER_REBUILD") != "1":
        return unreal.load_asset(WATER)   # built once in an editor with a renderer (web_arch's commandlet has none)
    mat = ml.fresh_material(WATER)
    for k, v in (("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT),
                 ("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT), ("two_sided", True),
                 ("translucency_lighting_mode", _enum("TranslucencyLightingMode", "TLM_SURFACE_FORWARD_SHADING",
                                                      "TLM_SURFACE_PER_PIXEL_LIGHTING", "TLM_SURFACE")),
                 ("refraction_method", _enum("RefractionMode", "RM_PIXEL_NORMAL_OFFSET"))):
        try:
            if v is not None:
                mat.set_editor_property(k, v)
        except Exception as e:  # noqa: BLE001
            ml.log("web fountain: %s not set (%s)" % (k, e))
    g = ml.Graph(mat)
    fres = g.expr(unreal.MaterialExpressionFresnel, -900, 300, exponent=3.0, base_reflect_fraction=0.04)
    g.out(g.vector("Tint", (0.10, 0.13, 0.13), -500, -200), MP.MP_BASE_COLOR)
    g.out(g.scalar("Roughness", 0.06, -500, -100), MP.MP_ROUGHNESS)
    g.out(g.scalar("Specular", 0.5, -500, 0), MP.MP_SPECULAR)
    g.out(g.lerp(g.scalar("OpacityFace", 0.05, -700, 200), g.scalar("OpacityEdge", 0.40, -700, 250), fres, -400, 250),
          MP.MP_OPACITY)
    g.out(g.mul(g.vector("Sky", (0.62, 0.74, 0.86), -700, 400),
                g.lerp(g.scalar("SheenFace", 0.02, -900, 450), g.scalar("SheenEdge", 0.12, -900, 500), fres, -700, 500),
                -400, 450), MP.MP_EMISSIVE_COLOR)
    g.out(g.scalar("Refraction", 1.25, -500, 600), MP.MP_REFRACTION)
    try:
        return ml.finish(mat)
    except RuntimeError as e:   # no renderer (-AllowCommandletRendering builds it properly): the cook compiles it
        ml.log("web fountain: %s; saved uncompiled" % e)
        mat.set_editor_property("two_sided", True)
        assets.save_loaded_asset(mat)
        return mat


def material():
    """The instance the wedges draw with (its parameters tune the look without a new material)."""
    parent = water_material() if os.environ.get("FOUNTAIN_WEB_WATER", "glass") == "glass" else unreal.load_asset(LIQUID_MAT)
    mi = unreal.load_asset(MAT) if assets.does_asset_exist(MAT) else ml.tools.create_asset(
        MAT.rsplit("/", 1)[1], MAT.rsplit("/", 1)[0], unreal.MaterialInstanceConstant,
        unreal.MaterialInstanceConstantFactoryNew())
    ml.mel.clear_all_material_instance_parameters(mi)
    ml.mel.set_material_instance_parent(mi, parent)
    if parent.get_path_name().startswith(LIQUID_MAT):
        ml.mel.set_material_instance_scalar_parameter_value(mi, "Hold", 1.0)
    else:
        # fount31: on the drum's shaded side the glass took the stone's colour through its 5 % face-on opacity and
        # 0.02 sheen: from the rim (c_rim) the falls could not be told from the drum behind them, where the Mac's
        # live falls stand out pale. The mobile renderer has no Lumen reflections to light them there; a little
        # more body and sky sheen face-on brings them back without frosting the sunlit side (c_drum). The user chose
        # 0.12 / 0.07 from sample videos (rimvid35, 2026-12-22): faint from the rim, but the sunlit drum keeps its stone.
        for name, default in (("OpacityFace", "0.12"), ("SheenFace", "0.07")):
            ml.mel.set_material_instance_scalar_parameter_value(
                mi, name, float(os.environ.get("FOUNTAIN_WEB_" + name.upper(), default)))
    # by path and always: a new parent does not mark the instance dirty, so save_loaded_asset kept the old one on disk
    assets.save_asset(MAT, only_if_is_dirty=False)
    return mi


def frame_mesh():
    """One frame of the wedge's Alembic as a static mesh (the same conversion as fountain.baked_falls)."""
    if not assets.does_asset_exist(MESH):
        o = unreal.AbcImportSettings()
        o.set_editor_property("import_type", unreal.AlembicImportType.STATIC_MESH)
        cs = o.get_editor_property("conversion_settings")
        cs.set_editor_property("scale", unreal.Vector(100.0, -100.0, 100.0))
        cs.set_editor_property("rotation", unreal.Vector(90.0, 0.0, 0.0))
        o.set_editor_property("conversion_settings", cs)
        ss = o.get_editor_property("sampling_settings")
        ss.set_editor_property("frame_start", FRAME)
        ss.set_editor_property("frame_end", FRAME + 1)
        o.set_editor_property("sampling_settings", ss)
        sm = o.get_editor_property("static_mesh_settings")
        sm.set_editor_property("merge_meshes", True)
        sm.set_editor_property("propagate_matrix_transformations", True)
        o.set_editor_property("static_mesh_settings", sm)
        t = unreal.AssetImportTask()
        for k, v in (("filename", os.path.abspath(fountain.LIQUID_ABC)), ("destination_path", MESH.rsplit("/", 1)[0]),
                     ("destination_name", MESH.rsplit("/", 1)[1]), ("automated", True), ("save", True),
                     ("replace_existing", True), ("options", o)):
            t.set_editor_property(k, v)
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    mesh = unreal.load_asset(MESH)
    if not mesh:
        raise RuntimeError("frame not imported: " + fountain.LIQUID_ABC)
    return mesh


def build():
    mat = material()
    mesh = frame_mesh()
    for i in range(max(1, len(mesh.get_editor_property("static_materials")))):
        mesh.set_material(i, mat)
    mesh.set_editor_property("light_map_resolution", 4)
    assets.save_asset(MESH, only_if_is_dirty=False)
    n = mesh.get_num_triangles(0) if hasattr(mesh, "get_num_triangles") else -1
    unreal.log_warning("[colosseum] web fountain: frame %d, %d triangles" % (FRAME, n))
    return mesh


def place(actors):
    """The 16 still wedges round the drip edge of the current (past) web map, and the masked falls switched off.
    Returns the number of wedges placed."""
    mesh = build()
    water = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansWater").get_bounding_box()
    cx, cy, zw = (water.min.x + water.max.x) / 2, (water.min.y + water.max.y) / 2, water.max.z
    for k in range(fountain.WEDGES):
        th = 360.0 * k / fountain.WEDGES
        loc = unreal.Vector(cx + fountain.DRIP_R * 100 * math.cos(math.radians(th)),
                            cy + fountain.DRIP_R * 100 * math.sin(math.radians(th)), zw)
        a = actors.spawn_actor_from_class(unreal.StaticMeshActor, loc, unreal.Rotator(0, 0, th - 90.0))
        a.set_actor_label("WebMetaSudansLiquid_%02d" % k)
        c = a.static_mesh_component
        c.set_mobility(unreal.ComponentMobility.MOVABLE)
        c.set_static_mesh(mesh)
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        for p, v in (("cast_shadow", False), ("ld_max_draw_distance", fountain.CULL_M * 100)):
            c.set_editor_property(p, v)
        a.tags = ["FountainWater"]
    hidden = 0
    for a in actors.get_all_level_actors():
        for c in a.get_components_by_class(unreal.StaticMeshComponent):
            m = c.get_editor_property("static_mesh")
            if m and m.get_path_name().split(".")[0] == FALL:
                # fount31: no shadows from the masked falls, film and spouts, as on the Mac (fountain.prepare keeps
                # them out of the ray-traced scene). The browser's shadow map drew them: dark bars on the sunlit cone.
                c.set_editor_property("cast_shadow", False)
                if HIDE_MASKED:
                    c.set_default_custom_primitive_data_float(0, 1.0)
                    hidden += 1
    unreal.log_warning("[colosseum] web fountain: %d still wedges round %.0f %.0f at %.0f cm, %d masked fall components"
                       " switched off" % (fountain.WEDGES, cx, cy, zw, hidden))
    return fountain.WEDGES

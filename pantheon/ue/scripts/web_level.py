"""Make the browser version's level, /Game/Web/PantheonWeb, from the Mac level /Game/Maps/Pantheon.

The web runs Unreal's mobile renderer, which has no Lumen, no ray tracing and no virtual shadow maps. In the
Mac level the interior is lit almost only by Lumen's bounce light, and the movable sky light is occluded by
Lumen too; on the mobile renderer that sky light reaches every interior wall unshadowed and the rotunda reads
as a flat, pale room (renders/web/sheet_00_baseline.jpg). So the web level bakes its light with Lightmass:

- the architecture gets copies of its meshes in /Game/Web/Meshes with generated lightmap UVs (the Mac
  meshes are left as they are), static, with a lightmap resolution from the mesh's size;
- the sun and the sky light are static: their direct light, the sky through the oculus and the bounce light
  are baked into lightmaps, and into the volumetric lightmap for the movable statues;
- the oculus spot light and the fire lights stay movable (the spot lights Jupiter crisply, the fires flicker
  through their light functions);
- statues and capitals (Nanite on the Mac, their fallback meshes on the web) are movable, lit by the
  volumetric lightmap and the movable lights;
- reflection captures for the mobile renderer's reflections, a Lightmass importance volume round the
  building, and a soft additive shaft under the oculus in place of the volumetric fog the mobile renderer
  lacks.

Run headless (static lighting must be allowed for this editor run only; the Mac project keeps it off):
    UnrealEditor-Cmd ue/Pantheon/Pantheon.uproject -run=pythonscript -script=ue/scripts/web_level.py \
        -unattended -nosplash -nop4 -nullrhi "-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True"
then bake the light (tools/web_build.sh does both):
    UnrealEditor-Cmd ... -run=ResavePackages -buildlighting -quality=Production -map=/Game/Web/PantheonWeb \
        -AllowCommandletRendering "-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True"

PANTHEON_WEB_STEPS (default copy,meshes,lights,usage,save) picks steps ("usage,shaft,save" changes the
materials' usage flags and the shaft on the baked level without a new bake); PANTHEON_WEB_LMSCALE scales every
lightmap resolution (default 1.0); PANTHEON_WEB_SHAFT is the shaft's brightness. Re-run after the Mac level or its meshes change.
"""

import math
import os

import unreal

SRC_MAP = "/Game/Maps/Pantheon"
WEB_MAP = "/Game/Web/PantheonWeb"
MESH_DIR = "/Game/Web/Meshes"
SHAFT_MAT = "/Game/Web/M_WebShaft"
STEPS = os.environ.get("PANTHEON_WEB_STEPS", "copy,meshes,lights,usage,save").split(",")
LMSCALE = float(os.environ.get("PANTHEON_WEB_LMSCALE", "1.0"))
SHAFT = float(os.environ.get("PANTHEON_WEB_SHAFT", "0.004"))

assets = unreal.EditorAssetLibrary
actors_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def log(msg):
    # a warning, so that a commandlet's log (Display and above) shows it
    unreal.log_warning("WEBLEVEL " + msg)


def lightmap_resolution(mesh):
    """Power of two from the mesh's largest extent: about 16 texels a metre, 32 to 1024."""
    b = mesh.get_bounding_box()
    ext = max(b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z) / 100.0
    want = max(32.0, min(1024.0, ext * 16.0 * LMSCALE))
    return int(2 ** round(math.log2(want)))


def mesh_lib():
    """The static mesh editing API (the subsystem; the older function library where it is missing)."""
    try:
        sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    except Exception:  # noqa: BLE001
        sub = None
    return sub or unreal.EditorStaticMeshLibrary


def web_mesh(src):
    """The web copy of an architecture mesh, with lightmap UVs in channel 1."""
    dest = "%s/%s" % (MESH_DIR, src.get_name())
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    m = assets.duplicate_asset(src.get_path_name().split(".")[0], dest)
    res = lightmap_resolution(src)
    lib = mesh_lib()
    m.set_editor_property("light_map_coordinate_index", 1)
    m.set_editor_property("light_map_resolution", res)
    unwrapped = uv0_is_empty(m) and unwrap_lightmap_uvs(m, res)
    if unwrapped:
        BOXED.append(m.get_name())
    # generated lightmap UVs in channel 1, packed (and padded) for this resolution
    if not hasattr(lib, "get_lod_build_settings"):
        lib.set_generate_lightmap_uv(m, True)
        log("mesh %s: lightmap UVs without a minimum resolution (no build-settings API)" % m.get_name())
    # the LOD count comes from render data, which a commandlet does not build (-1 there): at least LOD 0
    for lod in range(max(1, lib.get_lod_count(m)) if hasattr(lib, "get_lod_build_settings") else 0):
        bs = lib.get_lod_build_settings(m, lod)
        # generated from channel 0, except where channel 1 was unwrapped above
        bs.set_editor_property("generate_lightmap_u_vs", not unwrapped)
        bs.set_editor_property("src_lightmap_index", 0)
        bs.set_editor_property("dst_lightmap_index", 1)
        bs.set_editor_property("min_lightmap_resolution", res)
        lib.set_lod_build_settings(m, lod, bs)
    assets.save_loaded_asset(m, False)
    return m, res


BOXED = []


def uv0_is_empty(m):
    """True when UV channel 0 is (nearly) one point, as on the meshes textured in world space."""
    md = m.get_static_mesh_description(0)
    n = md.get_vertex_instance_count() if md else 0
    seen = set()
    for i in range(0, n, max(1, n // 400)):
        uv = md.get_vertex_instance_uv(unreal.VertexInstanceID(i), 0)
        seen.add((round(uv.x, 4), round(uv.y, 4)))
        if len(seen) > 2:
            return False
    return True


def unwrap_lightmap_uvs(m, res):
    """The stone meshes are textured in world space (triplanar), so their UV channel 0 is all zero, and the
    lightmap UVs the mesh build makes from channel 0 collapse to one point: the bake came out black. For those,
    unwrap channel 1 here (Geometry Script's patch builder, then packed with padding for the lightmap's size);
    the build then keeps it (no generated lightmap UVs). Needs the GeometryScripting plugin, which web_build.sh
    enables for its own run only."""
    gs_uv, gs_asset = unreal.GeometryScript_UVs, unreal.GeometryScript_AssetUtils
    dm = unreal.DynamicMesh()
    lod = unreal.GeometryScriptMeshReadLOD()
    lod.set_editor_property("lod_type", unreal.GeometryScriptLODType.SOURCE_MODEL)
    dm, outcome = gs_asset.copy_mesh_from_static_mesh(m, dm, unreal.GeometryScriptCopyMeshFromAssetOptions(), lod)
    if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
        log("mesh %s: could not read it for the unwrap" % m.get_name())
        return False
    dm = gs_uv.set_num_uv_sets(dm, 2)
    ext = m.get_bounds().box_extent
    if ext.z < 0.02 * max(ext.x, ext.y):
        # flat (the paving, the ground): one top-down projection; a patch unwrap of the 160 000-vertex
        # paving packs into specks and its lightmap came out black
        dm = gs_uv.set_mesh_u_vs_from_planar_projection(dm, 1, unreal.Transform(), unreal.GeometryScriptMeshSelection())
    else:
        dm = gs_uv.auto_generate_patch_builder_mesh_u_vs(dm, 1, unreal.GeometryScriptPatchBuilderOptions())
    pack = unreal.GeometryScriptRepackUVsOptions()
    pack.set_editor_property("target_image_width", int(res))
    dm = gs_uv.repack_mesh_u_vs(dm, 1, pack)
    write = unreal.GeometryScriptCopyMeshToAssetOptions()
    # generate_lightmap_u_vs off: the build would otherwise remake channel 1 from the empty channel 0
    for k, v in (("enable_recompute_normals", False), ("enable_recompute_tangents", False), ("emit_transaction", False),
                 ("generate_lightmap_u_vs", False)):
        try:
            write.set_editor_property(k, v)
        except Exception:  # noqa: BLE001
            pass
    wlod = unreal.GeometryScriptMeshWriteLOD()
    dm, outcome = gs_asset.copy_mesh_to_static_mesh(dm, m, write, wlod)
    if outcome != unreal.GeometryScriptOutcomePins.SUCCESS:
        log("mesh %s: could not write the unwrapped mesh" % m.get_name())
        return False
    return True


def is_nanite(mesh):
    try:
        return mesh.get_editor_property("nanite_settings").enabled
    except Exception:  # noqa: BLE001
        return False


def mesh_actors():
    for a in actors_sub.get_all_level_actors():
        if isinstance(a, unreal.StaticMeshActor):
            c = a.get_component_by_class(unreal.StaticMeshComponent)
            if c is not None and c.get_editor_property("static_mesh") is not None:
                yield a, c


def convert_meshes():
    done = {}
    total = 0
    for a, c in mesh_actors():
        mesh = c.get_editor_property("static_mesh")
        path = mesh.get_path_name()
        if is_nanite(mesh) or not path.startswith(("/Game/Architecture/", "/Game/Web/Meshes/")):
            # statues, capitals and anything else: movable, lit by the volumetric lightmap
            c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
            continue
        name = mesh.get_name()
        if name not in done:
            src = mesh
            if path.startswith("/Game/Web/Meshes/"):
                src = unreal.load_asset("/Game/Architecture/%s" % name) or mesh
            done[name] = web_mesh(src)
            total += done[name][1] ** 2
        c.set_static_mesh(done[name][0])
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        # the Mac level keeps the sun off the interior (lighting channel 1 only there; its oculus light is a spot);
        # here the baked sun lights the oculus patch and its bounce, so every static mesh takes channel 0 as well
        c.set_editor_property("lighting_channels", unreal.LightingChannels(channel0=True, channel1=True, channel2=False))
    fix_lightmap_index([m for m, _ in done.values()])
    log("meshes: %d with lightmap UVs (%d unwrapped, UV 0 empty), %.1f M lightmap texels" % (len(done), len(BOXED), total / 1e6))


def fix_lightmap_index(meshes):
    """Point the lightmap at the generated UV channel 1. Setting the property the usual way rebuilds the mesh and
    then clamps the index to the UV channels of its render data, which a commandlet does not build: so the index
    fell back to 0 (the texture UVs, which overlap) and the bake came out black. Set it without the change
    notification; the bake's own load sees the built mesh with its two channels and keeps it."""
    never = unreal.PropertyAccessChangeNotifyMode.NEVER
    for m in meshes:
        m.set_editor_property("light_map_coordinate_index", 1, never)
        assets.save_loaded_asset(m, False)
    log("lightmap channel 1 set on %d meshes" % len(meshes))


def find(label):
    for a in actors_sub.get_all_level_actors():
        if a.get_actor_label() == label:
            return a
    return None


def set_props(obj, props):
    for k, v in props:
        try:
            obj.set_editor_property(k, v)
        except Exception as exc:  # noqa: BLE001
            log("property %s skipped: %s" % (k, exc))


def shaft_material():
    """Unlit additive shaft: bright on its axis, fading to its rim (view-facing falloff) and to the floor."""
    if assets.does_asset_exist(SHAFT_MAT):
        assets.delete_asset(SHAFT_MAT)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset("M_WebShaft", "/Game/Web", unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    set_props(mat, (("shading_model", unreal.MaterialShadingModel.MSM_UNLIT),
                    ("blend_mode", unreal.BlendMode.BLEND_ADDITIVE),
                    ("two_sided", False)))
    # edge = |dot(vertex normal, camera vector)|^2: bright where the cylinder faces the camera, gone at its
    # silhouette (the Fresnel node gave a flat, hard-edged cylinder on the mobile renderer)
    nrm = mel.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -1000, 0)
    cam = mel.create_material_expression(mat, unreal.MaterialExpressionCameraVectorWS, -1000, 100)
    dot = mel.create_material_expression(mat, unreal.MaterialExpressionDotProduct, -850, 0)
    mel.connect_material_expressions(nrm, "", dot, "A")
    mel.connect_material_expressions(cam, "", dot, "B")
    absd = mel.create_material_expression(mat, unreal.MaterialExpressionAbs, -750, 0)
    mel.connect_material_expressions(dot, "", absd, "")
    one_minus = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -650, 0)
    mel.connect_material_expressions(absd, "", one_minus, "A")
    mel.connect_material_expressions(absd, "", one_minus, "B")
    # brighter towards the oculus: world height over the oculus height (43 m), from 0.35 at the floor to 1
    wpos = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -1000, 200)
    mask = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -850, 200)
    set_props(mask, (("r", False), ("g", False), ("b", True), ("a", False)))
    mel.connect_material_expressions(wpos, "", mask, "")
    scale = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -700, 200)
    mel.connect_material_expressions(mask, "", scale, "A")
    set_props(scale, (("const_b", 0.65 / 4300.0),))
    lift = mel.create_material_expression(mat, unreal.MaterialExpressionAdd, -600, 200)
    mel.connect_material_expressions(scale, "", lift, "A")
    set_props(lift, (("const_b", 0.35),))
    fade = mel.create_material_expression(mat, unreal.MaterialExpressionSaturate, -450, 200)
    mel.connect_material_expressions(lift, "", fade, "")
    near = mel.create_material_expression(mat, unreal.MaterialExpressionDepthFade, -450, 350)
    set_props(near, (("fade_distance_default", 300.0),))
    colour = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -450, -150)
    set_props(colour, (("parameter_name", "Brightness"), ("default_value", SHAFT)))
    tint = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -450, -300)
    set_props(tint, (("constant", unreal.LinearColor(1.0, 0.93, 0.82, 1.0)),))
    m1 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 0)
    mel.connect_material_expressions(one_minus, "", m1, "A")
    mel.connect_material_expressions(fade, "", m1, "B")
    m2 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -200, 0)
    mel.connect_material_expressions(m1, "", m2, "A")
    mel.connect_material_expressions(near, "", m2, "B")
    m3 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -100, 0)
    mel.connect_material_expressions(m2, "", m3, "A")
    mel.connect_material_expressions(colour, "", m3, "B")
    m4 = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, 0, 0)
    mel.connect_material_expressions(m3, "", m4, "A")
    mel.connect_material_expressions(tint, "", m4, "B")
    mel.connect_material_property(m4, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def set_lights():
    sun = find("Sun")
    if sun:
        set_props(sun.get_component_by_class(unreal.DirectionalLightComponent), (
            ("mobility", unreal.ComponentMobility.STATIC),
            ("light_source_angle", 1.0),          # baked penumbra; 2 degrees blurred the oculus rim
            ("indirect_lighting_intensity", float(os.environ.get("PANTHEON_WEB_SUN_GI", "1.0"))),
            ("cast_cloud_shadows", False)))
    sky = find("SkyLight")
    if sky:
        set_props(sky.get_component_by_class(unreal.SkyLightComponent), (
            ("real_time_capture", False),
            ("mobility", unreal.ComponentMobility.STATIC)))
    shaft = find("OculusShaft")
    if shaft:
        # The Mac interior is lit by this spot (on Jupiter and the floor in front of him) and Lumen's bounce
        # of it; the 3 lux sun barely shows there. So the spot is baked, shadowed, with its bounce; a movable
        # copy on lighting channel 2 alone lights the movable meshes (statues, paintings, people) directly,
        # which the baked light reaches only through the coarse volumetric lightmap.
        spot = shaft.get_component_by_class(unreal.SpotLightComponent)
        if not find("OculusShaftMovables"):
            # a new spot light with the same placement and cone (duplicate_actor hangs in a commandlet)
            mov = actors_sub.spawn_actor_from_class(unreal.SpotLight, shaft.get_actor_location(), shaft.get_actor_rotation())
            mov.set_actor_label("OculusShaftMovables")
            mc = mov.get_component_by_class(unreal.SpotLightComponent)
            for k in ("intensity", "intensity_units", "light_color", "attenuation_radius", "inner_cone_angle",
                      "outer_cone_angle", "source_radius", "use_temperature", "temperature"):
                try:
                    mc.set_editor_property(k, spot.get_editor_property(k))
                except Exception:  # noqa: BLE001
                    pass
            set_props(mc, (
                ("mobility", unreal.ComponentMobility.MOVABLE),
                ("cast_shadows", False),
                ("lighting_channels", unreal.LightingChannels(channel0=False, channel1=False, channel2=True))))
            log("movables spot: %.0f, cone %.1f" % (mc.get_editor_property("intensity"), mc.get_editor_property("outer_cone_angle")))
        set_props(spot, (
            ("mobility", unreal.ComponentMobility.STATIC),
            ("cast_shadows", True),
            ("indirect_lighting_intensity", float(os.environ.get("PANTHEON_WEB_SPOT_GI", "1.0")))))
        for a in actors_sub.get_all_level_actors():
            for c in a.get_components_by_class(unreal.PrimitiveComponent):
                if c.get_editor_property("mobility") == unreal.ComponentMobility.MOVABLE and a.get_actor_label() != "WebShaft":
                    ch = c.get_editor_property("lighting_channels")
                    c.set_editor_property("lighting_channels", unreal.LightingChannels(
                        channel0=ch.channel0, channel1=ch.channel1, channel2=True))
    # fire lights: movable, unshadowed on the mobile renderer (point light shadows are not supported there)
    for a in actors_sub.get_all_level_actors():
        if a.get_actor_label().startswith("Fire_"):
            set_props(a.get_component_by_class(unreal.PointLightComponent), (("cast_shadows", False),))
    # Lightmass importance volume round the building and forecourt (Blender metres: rotunda r 22, portico to y 45)
    if not find("WebImportance"):
        v = actors_sub.spawn_actor_from_class(unreal.LightmassImportanceVolume, unreal.Vector(0, -3000, 2400))
        v.set_actor_label("WebImportance")
        v.set_actor_scale3d(unreal.Vector(40.0, 60.0, 26.0))   # brush is 200 cm: 80 x 120 x 52 m
    # reflection captures: rotunda (large), portico, forecourt
    for label, loc, radius in (("WebRefl_Rotunda", (0, 0, 1200), 3000.0), ("WebRefl_Floor", (0, 0, 200), 2400.0),
                               ("WebRefl_Portico", (0, -3800, 400), 1600.0), ("WebRefl_Forecourt", (0, -8000, 400), 4000.0)):
        if not find(label):
            r = actors_sub.spawn_actor_from_class(unreal.SphereReflectionCapture, unreal.Vector(*loc))
            r.set_actor_label(label)
            set_props(r.get_component_by_class(unreal.SphereReflectionCaptureComponent), (("influence_radius", radius),))
    # the shaft: a cylinder along the sun line from the oculus (UE z 4300) down to the floor (UE y about 2650)
    if not find("WebShaft"):
        mat = shaft_material()
        cyl = unreal.load_asset("/Engine/BasicShapes/Cylinder")
        a = actors_sub.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
        a.set_actor_label("WebShaft")
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        c.set_static_mesh(cyl)
        c.set_material(0, mat)
        set_props(c, (("cast_shadow", False), ("translucency_sort_priority", 1)))
        a.set_actor_enable_collision(False)
        # sun travels along (0, +0.524, -0.852) in UE axes (pitch -58.4, yaw 90); from the oculus centre at
        # z 4300 to the floor (z 0) is 4300 / 0.852 = 5047 cm, ending at y 2645
        length, diameter = 5047.0, 820.0
        mid = unreal.Vector(0.0, 0.5 * length * 0.524, 4300.0 - 0.5 * length * 0.852)
        a.set_actor_location(mid, False, False)
        # the cylinder's axis is local Z: point it back up the sun line
        a.set_actor_rotation(unreal.MathLibrary.make_rot_from_z(unreal.Vector(0.0, -0.524, 0.852)), False)
        a.set_actor_scale3d(unreal.Vector(diameter / 100.0, diameter / 100.0, length / 100.0))
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    ws = world.get_world_settings()
    lm = ws.get_editor_property("lightmass_settings")
    set_props(lm, (("num_indirect_lighting_bounces", 4), ("num_sky_lighting_bounces", 2),
                   ("indirect_lighting_quality", 2.0), ("indirect_lighting_smoothness", 0.8),
                   ("environment_color", unreal.Color(0, 0, 0, 255)),
                   ("volumetric_lightmap_detail_cell_size", 100.0)))
    ws.set_editor_property("lightmass_settings", lm)
    set_props(ws, (("force_no_precomputed_lighting", False),))
    log("lights set")


def set_usage():
    """Unreal 5.9 compiles lightmap shaders only for materials marked for static lighting: without the flag the
    cooked game draws every lightmapped mesh with the default material ("missing usage flag StaticLighting").
    The flag only adds shader permutations, which the Mac cook (static lighting off) never builds."""
    mel = unreal.MaterialEditingLibrary
    seen, marked = set(), 0
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.PrimitiveComponent):
            if c.get_editor_property("mobility") != unreal.ComponentMobility.STATIC:
                continue
            mats = [c.get_material(i) for i in range(c.get_num_materials())]
            mesh = c.get_editor_property("static_mesh") if isinstance(c, unreal.StaticMeshComponent) else None
            if mesh:
                # the mesh's own slots too: an override of one slot hides the others from get_material
                mats += [sm.get_editor_property("material_interface") for sm in mesh.get_editor_property("static_materials")]
            for m in mats:
                base = m.get_base_material() if m else None
                if base is None or base.get_path_name() in seen or base.get_path_name().startswith("/Engine/"):
                    continue
                seen.add(base.get_path_name())
                # always set and save: a material that sets its usage automatically in the editor reports the flag
                # as soon as the level's meshes are loaded, but only in memory, and the cook reads the saved asset
                base.set_editor_property("used_with_static_lighting", True)
                mel.set_material_usage(base, unreal.MaterialUsage.MATUSAGE_STATIC_LIGHTING)
                if assets.save_loaded_asset(base, False):
                    marked += 1
    log("materials: %d base materials on static meshes, %d saved with the static lighting usage" % (len(seen), marked))


def tune_shaft():
    """Re-make the shaft material (brightness PANTHEON_WEB_SHAFT) without touching the baked light."""
    shaft = find("WebShaft")
    if shaft:
        shaft.get_component_by_class(unreal.StaticMeshComponent).set_material(0, shaft_material())
        log("shaft brightness %.3f" % SHAFT)


def main():
    if "copy" in STEPS:
        log("step %s" % "copy")
        # the map and its baked data (a copy onto a map whose built data is still there fails)
        for old in (WEB_MAP + "_BuiltData", WEB_MAP):
            if assets.does_asset_exist(old) and not assets.delete_asset(old):
                log("could not delete " + old)
        if not assets.duplicate_asset(SRC_MAP, WEB_MAP):
            raise RuntimeError("could not copy %s to %s" % (SRC_MAP, WEB_MAP))
        log("copied %s to %s" % (SRC_MAP, WEB_MAP))
    world = unreal.EditorLoadingAndSavingUtils.load_map(WEB_MAP)
    if "meshes" in STEPS:
        log("step %s" % "meshes")
        convert_meshes()
    if "lights" in STEPS:
        log("step %s" % "lights")
        set_lights()
    if "usage" in STEPS:
        log("step %s" % "usage")
        set_usage()
    if "shaft" in STEPS:
        log("step %s" % "shaft")
        tune_shaft()
    if "save" in STEPS:
        log("step %s" % "save")
        if not unreal.EditorLoadingAndSavingUtils.save_map(world, WEB_MAP):
            raise RuntimeError("could not save " + WEB_MAP)
        log("saved %s: %d actors" % (WEB_MAP, len(actors_sub.get_all_level_actors())))


main()

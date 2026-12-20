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

PANTHEON_WEB_STEPS (default copy,meshes,paintings,slim,lights,fog,usage,save) picks steps ("usage,shaft,save" changes the
materials' usage flags and the shaft on the baked level without a new bake); PANTHEON_WEB_LMSCALE scales every
lightmap resolution (default 1.0); PANTHEON_WEB_SHAFT is the shaft's brightness; PANTHEON_WEB_SIMPLIFY the
tolerance (cm) the dense mesh copies are simplified to (default 0.1, 0 keeps them whole); PANTHEON_WEB_FOG_START
where the height fog starts (cm, default 4500; "fog,save" changes it on the baked level without a new bake). PANTHEON_WEB_UNWRAP
(xatlas or patch), PANTHEON_WEB_UNWRAP_ALL and PANTHEON_WEB_GUTTER pick how the lightmap UVs are made (see web_geometry);
PANTHEON_WEB_DOME_FILL the baked fill light under the dome (cd, 0 for none; see dome_fill). Re-run after the Mac level or its meshes change.
"""

import math
import os

import unreal

SRC_MAP = "/Game/Maps/Pantheon"
WEB_MAP = "/Game/Web/PantheonWeb"
MESH_DIR = "/Game/Web/Meshes"
SHAFT_MAT = "/Game/Web/M_WebShaft"
STEPS = os.environ.get("PANTHEON_WEB_STEPS", "copy,meshes,paintings,slim,lights,fog,usage,save").split(",")
# where the height fog starts (cm from the eye): past the rotunda's 43 m, so the interior views are clear of it
FOG_START = float(os.environ.get("PANTHEON_WEB_FOG_START", "4500"))
LMSCALE = float(os.environ.get("PANTHEON_WEB_LMSCALE", "1.0"))
SHAFT = float(os.environ.get("PANTHEON_WEB_SHAFT", "0.0025"))
# web copies above SIMPLIFY_MIN_TRIS triangles are simplified to SIMPLIFY_TOL cm (0 turns it off)
SIMPLIFY_TOL = float(os.environ.get("PANTHEON_WEB_SIMPLIFY", "0.1"))
SIMPLIFY_MIN_TRIS = 5000
# how channel 1 is unwrapped: "xatlas" (default) or "patch" (Geometry Script's patch builder); PANTHEON_WEB_UNWRAP_ALL=1
# (default) unwraps every web copy, not only those whose channel 0 is empty (the lightmap UVs the mesh build makes
# from channel 0 overlap where the texture UVs are mirrored or stacked)
UNWRAP = os.environ.get("PANTHEON_WEB_UNWRAP", "xatlas")
UNWRAP_ALL = os.environ.get("PANTHEON_WEB_UNWRAP_ALL", "1") == "1"
GUTTER = max(1, int(os.environ.get("PANTHEON_WEB_GUTTER", "2")))

assets = unreal.EditorAssetLibrary
actors_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def log(msg):
    # a warning, so that a commandlet's log (Display and above) shows it
    unreal.log_warning("WEBLEVEL " + msg)


# lightmaps where the eye never comes close: the city round the forecourt (seen from 20 m and more, over 450 m),
# the ground beyond it, the roofs, and the dark recesses and blockers behind the city's openings
LM_FIXED = {"Forecourt_City_Red": 256, "Forecourt_City_Ochre": 256, "Forecourt_City_Cream": 256,
            "Forecourt_City_Brick": 256, "Ground": 256, "Forecourt_Roofs": 512, "Forecourt_Void": 64,
            "Forecourt_Blockers": 32,
            # the coffers: at 512 (from its size) each coffer had a few texels and the dome read flat (sheet_06)
            "Dome_Inner": 2048}


def lightmap_resolution(mesh):
    """Power of two from the mesh's largest extent: about 16 texels a metre, 32 to 1024 (LM_FIXED for some)."""
    if mesh.get_name() in LM_FIXED:
        return LM_FIXED[mesh.get_name()]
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
    unwrapped = web_geometry(m, res, UNWRAP_ALL or uv0_is_empty(m))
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
# meshes whose triangles face away from the rotunda's centre (3002 of 3007 sampled on Dome_Inner, all of
# Gilded_Rosettes): seen from inside only through their two-sided materials. Lightmass lights the front side,
# which faces the outer shell, so the coffers baked black (lum.py w08 .04 against the Mac's .32, and no brighter
# with a 40 000 cd light under the dome); the web copies are turned inside out (triangles and normals)
FLIP_INWARD = ("Dome_Inner", "Gilded_Rosettes")
SIMPLIFIED = []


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


def simplify(m, dm):
    """Thin out a dense web copy to a geometric tolerance of SIMPLIFY_TOL cm (1 mm by default): the architecture
    meshes are not Nanite, and their full density (Dome_Inner 746 000 triangles) was most of the web download,
    since each mesh also cooks its complex collision from the same triangles. At 1 mm Dome_Inner keeps 105 000.
    Hard edges and UV seams are kept (the simplifier's defaults)."""
    q = unreal.GeometryScript_MeshQueries
    before = q.get_num_triangle_i_ds(dm)
    if SIMPLIFY_TOL <= 0 or before < SIMPLIFY_MIN_TRIS:
        return dm, False
    dm = unreal.GeometryScript_MeshSimplification.apply_simplify_to_tolerance(
        dm, SIMPLIFY_TOL, unreal.GeometryScriptSimplifyMeshOptions())
    after = q.get_num_triangle_i_ds(dm)
    SIMPLIFIED.append((m.get_name(), before, after))
    return dm, after < before


def web_geometry(m, res, unwrap):
    """Simplify the web copy (see simplify) and, where unwrap is set, give it its own lightmap UVs; returns True
    when it unwrapped. The stone meshes are textured in world space (triplanar), so their UV channel 0 is all zero,
    and the lightmap UVs the mesh build makes from channel 0 collapse to one point: the bake came out black. For
    those (and, with UNWRAP_ALL, every copy) unwrap channel 1 here (XAtlas, then packed with padding for the lightmap's size);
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
    dm, simplified = simplify(m, dm)
    if m.get_name() in FLIP_INWARD:
        dm = unreal.GeometryScript_Normals.flip_normals(dm)
        simplified = True   # changed: written back below
    if not unwrap and not simplified:
        return False
    if not unwrap:
        write_geometry(m, dm, False)
        return False
    dm = gs_uv.set_num_uv_sets(dm, 2)
    if UNWRAP == "patch":
        dm = gs_uv.auto_generate_patch_builder_mesh_u_vs(dm, 1, unreal.GeometryScriptPatchBuilderOptions())
    else:
        # XAtlas: charts that never overlap (the earlier top-down projection of the flat meshes put their side
        # and bottom faces on the top's texels, and the patch builder's islands overlapped too: the bake log
        # flagged 51 meshes, and the dome and the paving came out black)
        dm = gs_uv.auto_generate_x_atlas_mesh_u_vs(dm, 1, unreal.GeometryScriptXAtlasOptions())
    pack = unreal.GeometryScriptRepackUVsOptions()
    # packed for res / GUTTER texels: the gaps between islands (one texel of the packing size) come out GUTTER
    # texels wide in the lightmap; with one, the bake still flagged the meshes with many small charts (the aediculae,
    # Attic_Wall, Drum_Outer) as overlapping
    pack.set_editor_property("target_image_width", max(16, int(res) // GUTTER))
    dm = gs_uv.repack_mesh_u_vs(dm, 1, pack)
    return write_geometry(m, dm, True)


def write_geometry(m, dm, unwrapped):
    """Write the dynamic mesh back to the web copy's LOD 0 (source model)."""
    gs_asset = unreal.GeometryScript_AssetUtils
    write = unreal.GeometryScriptCopyMeshToAssetOptions()
    # generate_lightmap_u_vs off where channel 1 was unwrapped: the build would otherwise remake it from the empty
    # channel 0 (the LOD build settings in web_mesh say the same)
    for k, v in (("enable_recompute_normals", False), ("enable_recompute_tangents", False), ("emit_transaction", False),
                 ("generate_lightmap_u_vs", not unwrapped)):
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
        name = mesh.get_name()
        if name.startswith("Invader_"):
            # the hidden invader mosaics keep their Mac meshes: the Monuments plugin finds them in the level by
            # mesh path (/Game/Architecture/Invader_*, PantheonGameMode.cpp); small, movable, no lightmap
            if path.startswith("/Game/Web/Meshes/"):
                c.set_static_mesh(unreal.load_asset("/Game/Architecture/%s" % name))
            c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
            continue
        if is_nanite(mesh) or not path.startswith(("/Game/Architecture/", "/Game/Web/Meshes/")):
            # statues, capitals and anything else: movable, lit by the volumetric lightmap
            c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
            continue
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
    if SIMPLIFIED:
        b, a = sum(x[1] for x in SIMPLIFIED), sum(x[2] for x in SIMPLIFIED)
        log("meshes: %d simplified to %.2f cm, %d to %d triangles" % (len(SIMPLIFIED), SIMPLIFY_TOL, b, a))
    log("meshes: %d with lightmap UVs (%d unwrapped), %.1f M lightmap texels" % (len(done), len(BOXED), total / 1e6))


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
        sc = sky.get_component_by_class(unreal.SkyLightComponent)
        # bake 5 (sheet_06): the interior as bright as the Mac's on average but blue-grey all over, the baked sky
        # through the oculus outweighing the warm bounce of the spot; PANTHEON_WEB_SKY scales the sky light (0.6 then;
        # back to 1.0 since the blue-grey turned out to be the unshadowed height fog, see set_fog)
        set_props(sc, (
            ("real_time_capture", False),
            ("mobility", unreal.ComponentMobility.STATIC),
            ("intensity", sc.get_editor_property("intensity") * float(os.environ.get("PANTHEON_WEB_SKY", "1.0")))))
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
            ("indirect_lighting_intensity", float(os.environ.get("PANTHEON_WEB_SPOT_GI", "1.6")))))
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
    dome_fill()
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    ws = world.get_world_settings()
    lm = ws.get_editor_property("lightmass_settings")
    set_props(lm, (("num_indirect_lighting_bounces", 4), ("num_sky_lighting_bounces", 2),
                   ("indirect_lighting_quality", 2.0), ("indirect_lighting_smoothness", 0.8),
                   ("environment_color", unreal.Color(0, 0, 0, 255)),
                   # 200 (the default): at 100 the volumetric lightmap was 17 MB raw of the download
                   ("volumetric_lightmap_detail_cell_size", 200.0)))
    ws.set_editor_property("lightmass_settings", lm)
    set_props(ws, (("force_no_precomputed_lighting", False),))
    log("lights set")



# the dome fill's intensity (cd; 0: none) and its height (cm above the rotunda floor, on the rotunda's axis)
DOME_FILL = float(os.environ.get("PANTHEON_WEB_DOME_FILL", "500"))
DOME_FILL_Z = 150.0


def dome_fill():
    """A baked spot light at the rotunda's centre, pointing up, for part of the light Lumen's bounce gives the Mac's
    rotunda and dome: the baked bounce of the oculus spot leaves the interior at about 0.6 of the Mac's brightness
    (lum.py, bake 9). Static and shadowed, so the coffer ribs shade the recesses from below the way a bounce from
    the floor does; it costs nothing at run time. 40 000 cd blew the walls out (bake 11); with the dome turned
    inward (FLIP_INWARD) 4000 cd still left the interior over three times the Mac's brightness (bake 12)."""
    old = find("WebDomeFill")
    if old:
        actors_sub.destroy_actor(old)
    if DOME_FILL <= 0:
        return
    loc = unreal.Vector(0.0, 0.0, DOME_FILL_Z)   # the rotunda's axis (the oculus is at 0, 0, 4300)
    fill = actors_sub.spawn_actor_from_class(unreal.SpotLight, loc, unreal.Rotator(roll=0.0, pitch=90.0, yaw=0.0))
    fill.set_actor_label("WebDomeFill")
    set_props(fill.get_component_by_class(unreal.SpotLightComponent), (
        ("mobility", unreal.ComponentMobility.STATIC),
        ("intensity_units", unreal.LightUnits.CANDELAS),
        ("intensity", DOME_FILL),
        ("light_color", unreal.Color(r=255, g=244, b=228, a=255)),   # the warm stone's bounce
        ("attenuation_radius", 6000.0),
        ("inner_cone_angle", 40.0),
        ("outer_cone_angle", 75.0),
        ("source_radius", 400.0),
        ("cast_shadows", True),
        ("indirect_lighting_intensity", 1.0),
        ("lighting_channels", unreal.LightingChannels(channel0=True, channel1=False, channel2=False))))
    log("dome fill: %.0f cd at z %.0f" % (DOME_FILL, DOME_FILL_Z))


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


PAINT_DIR = "/Game/Web/Paintings"


def web_texture(tex):
    """The web copy of a painting texture, stretched to powers of two. The paintings' sizes are not powers of two
    (the 16 tabernacle panels are 775 x 1000), so they cooked without mips, and as 775 is no multiple of 4, as
    uncompressed BGRA8 (3.1 MB each; on the web the BC formats need whole 4 x 4 blocks). Stretched, the copy has
    mips, compresses as BC and is capped by the Wasm device profile like any world texture (1024). The originals
    are imported with the EditorIcon compression (uncompressed BGRA8), so the copy also gets the default (BC)
    compression: with EditorIcon kept, the stretched copies with mips were 3.5 MB each in the dev7 download.
    The friezes (3000 x 160) are left as they are: their power-of-two size would be capped to a quarter of their width."""
    w, h = tex.blueprint_get_size_x(), tex.blueprint_get_size_y()
    if "Frieze" in tex.get_name() or (w and h and max(w, h) > 4 * min(w, h)):
        return None
    dest = "%s/%s" % (PAINT_DIR, tex.get_name())
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    t = assets.duplicate_asset(tex.get_path_name().split(".")[0], dest)
    if t is None:
        return None
    set_props(t, (("power_of_two_mode", unreal.TexturePowerOfTwoSetting.STRETCH_TO_POWER_OF_TWO),
                  ("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_FROM_TEXTURE_GROUP),
                  ("compression_settings", unreal.TextureCompressionSettings.TC_DEFAULT)))
    assets.save_loaded_asset(t, False)
    return t


def web_painting(mi, done):
    """The web copy of a painting's material instance, with its textures replaced by their web copies."""
    mel = unreal.MaterialEditingLibrary
    swaps = []
    for pv in mi.get_editor_property("texture_parameter_values"):
        tex = pv.get_editor_property("parameter_value")
        if tex is None or not tex.get_path_name().startswith("/Game/Paintings/"):
            continue
        key = tex.get_path_name()
        if key not in done:
            done[key] = web_texture(tex)
        if done[key]:
            swaps.append((pv.get_editor_property("parameter_info").get_editor_property("name"), done[key]))
    if not swaps:
        return None
    dest = "%s/%s" % (PAINT_DIR, mi.get_name())
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    copy = assets.duplicate_asset(mi.get_path_name().split(".")[0], dest)
    for name, tex in swaps:
        mel.set_material_instance_texture_parameter_value(copy, name, tex)
    assets.save_loaded_asset(copy, False)
    return copy


def web_paintings():
    """Give the static meshes of the web level the web copies of the painting materials: component overrides, and
    the slots of the web mesh copies in /Game/Web/Meshes as well, since a slot that still names the original
    material instance cooks the original texture too (dev7 carried both, 55 + 30 MB). The Mac meshes and the Mac
    level keep the originals."""
    mis, texes, slots, meshes = {}, {}, 0, {}

    def web_mi(m):
        if not isinstance(m, unreal.MaterialInstanceConstant) or not m.get_path_name().startswith("/Game/Paintings/"):
            return None
        key = m.get_path_name()
        if key not in mis:
            mis[key] = web_painting(m, texes)
        return mis[key]

    for a, c in mesh_actors():
        for i in range(c.get_num_materials()):
            w = web_mi(c.get_material(i))
            if w:
                c.set_material(i, w)
                slots += 1
        mesh = c.get_editor_property("static_mesh")
        if mesh.get_path_name().startswith(MESH_DIR + "/"):
            meshes[mesh.get_path_name()] = mesh
    fixed = []
    for mesh in meshes.values():
        changed = False
        for i, sm in enumerate(mesh.get_editor_property("static_materials")):
            w = web_mi(sm.get_editor_property("material_interface"))
            if w:
                mesh.set_material(i, w)
                changed = True
        if changed:
            fixed.append(mesh)
    if fixed:
        # set_material rebuilds the mesh, which in a commandlet clamps the lightmap index back to 0 (fix_lightmap_index)
        fix_lightmap_index(fixed)
    log("paintings: %d material copies, %d texture copies, %d component slots, %d mesh copies" % (
        sum(1 for v in mis.values() if v), sum(1 for v in texes.values() if v), slots, len(fixed)))


def drop_unused():
    """Remove what the web renderer does not draw: the volumetric clouds (their textures were 9 MB of the download)."""
    for a in list(actors_sub.get_all_level_actors()):
        if isinstance(a, unreal.VolumetricCloud):
            label = a.get_actor_label()
            actors_sub.destroy_actor(a)
            log("removed %s (volumetric clouds)" % label)


def set_fog():
    """Start the height fog past the rotunda. On the Mac the fog inside the building is volumetric, shadowed by the
    walls and lit only where the shaft passes; the mobile renderer has no volumetric fog, so the same height fog
    filled every interior view with unshadowed sky-blue inscattering. That haze, not the baked light, made the
    web interior blue-grey and flat (coffers, stone and paintings washed out; dev7 with ShowFlag.Fog 0: the coffers
    view fell from 0.19 to 0.02 mean luminance and its pattern came back). The forecourt keeps its distant haze."""
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.ExponentialHeightFogComponent):
            set_props(c, (("start_distance", FOG_START),))
            log("fog %s: starts at %.0f cm" % (a.get_actor_label(), FOG_START))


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
    if "paintings" in STEPS:
        log("step %s" % "paintings")
        web_paintings()
    if "slim" in STEPS:
        log("step %s" % "slim")
        drop_unused()
    if "lights" in STEPS:
        log("step %s" % "lights")
        set_lights()
    if "fog" in STEPS:
        log("step %s" % "fog")
        set_fog()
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

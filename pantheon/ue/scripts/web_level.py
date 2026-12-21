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
PANTHEON_WEB_DOME_FILL the baked fill light under the dome (cd, 0 for none; see dome_fill); PANTHEON_WEB_REFL the reflection captures' brightness. Re-run after the Mac level or its meshes change.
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
SHAFT = float(os.environ.get("PANTHEON_WEB_SHAFT", "0.008"))
# brightness of the reflection captures (see set_lights)
REFL = float(os.environ.get("PANTHEON_WEB_REFL", "0.0"))
# brightness of the reflection captures outside the drum (portico, forecourt)
REFL_OUT = float(os.environ.get("PANTHEON_WEB_REFL_OUT", "1.0"))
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
            "Dome_Inner": 2048,
            # lightmap texels by need (round 19b, scratchpad web19b/texneed.py): a texel at most 2 screen pixels at
            # 1920 wide and 90 degrees from the nearest standing place (UV1 texels a metre >= 480 / distance in m).
            # Dome_Inner meets it exactly at 2048 (24 a metre, 20 m away); the 25 meshes at 1024 are all under it
            # (most are within reach: 0-2 m) but Recess_Ceilings (1.4x, and 512 would be under), so they stay. The
            # only mesh at twice its need is the eagle's ribbons (61 a metre at 256, 16 m away, need 30).
            "Portico_EagleRibbons": 128,
            # raised where the rule says more is needed and a defect shows: the step rings under the dome cap, seen
            # from the forecourt, read as dark blocks a few texels across at 1024 (6.5 a metre, need 36; bake 56)
            "Drum_Outer_Upper": int(os.environ.get("PANTHEON_WEB_DOU_LM", "2048"))}
# the apse behind Jupiter, where the oculus spot falls (PANTHEON_WEB_APSE_LM, 0 = from their size: Drum_Lower_Apse
# 256, about 15 texels a metre; Bay_Apse, the half-dome above, 128, about 7.5 a metre; probe web19). Given, the
# wall takes that resolution and the half-dome half of it.
APSE_LM = int(os.environ.get("PANTHEON_WEB_APSE_LM", "0"))
if APSE_LM > 0:
    LM_FIXED.update({"Drum_Lower_Apse": APSE_LM, "Bay_Apse": max(32, APSE_LM // 2)})
# actors whose lightmap resolution is set on the component, from their own size (see convert_meshes)
LM_ACTOR = ("Ground_Forecourt",)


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
# Drum_Lower, the rotunda's inner wall (one sheet of strips, build_drum in build_pantheon.py), is the same: all of
# its 845 m2 at the inner wall face (r 21.4 to 22 m) faces into the wall (probe_r, 2026-12-20; area-weighted
# normal against the axis +0.69, as Dome_Inner's +0.68 before its flip). Where the wall shows between the
# panels and the door it baked the wall's inside, blue-white sky light: the bands either side of the door at w09
# (lum +48% at bake 21) and the pale wall beside the pictures at w07. PANTHEON_WEB_FLIP_INWARD (comma-separated)
# picks the meshes turned. None by default since 2026-12-21: build_pantheon.py now builds Drum_Lower, Dome_Inner,
# Gilded_Rosettes and the two bays facing the room (FACE_INWARD there), for the Mac app as well, and turning them
# here again would put them back inside out.
FLIP_INWARD = tuple(n for n in os.environ.get("PANTHEON_WEB_FLIP_INWARD", "").split(",") if n)
# single faces turned the wrong way, flipped on the web copies. Per mesh: (box min, box max, the wrong normal's x
# sign) in the mesh's own space (the actors sit at the origin). Empty since 2026-12-21: the door's reveals
# (Bay_Entrance, x +-298, boxes (290, -2950, -50)-(306, -2780, 2500) with sign 1 and its mirror with -1) were
# listed here, but FACE_INWARD in build_pantheon.py now turns Bay_Entrance the right way at the source.
FLIP_FACES = {}
SIMPLIFIED = []
# flat meshes of many separate slabs, seen only from above: the forecourt paving (54 504 triangles, 3 mm thick
# stones). XAtlas gave each stone its own charts with gutters, so the tops got a texel or two each and baked
# dark with their sides' and undersides' light (w01 paving lum .11 against the Mac's .55). Their web copies keep
# only the faces that look up, with lightmap UVs from a top-down projection: one continuous sheet, no overlaps.
TOP_PLANAR = ("Forecourt_Paving",)


def top_planar(dm):
    """Drop the faces that do not look up (more than 30 degrees off), then project UV channel 1 from above,
    stretched to fill the unit square with a 1% margin."""
    sel_lib, gs_uv = unreal.GeometryScript_MeshSelection, unreal.GeometryScript_UVs
    kind = unreal.GeometryScriptMeshSelectionType.TRIANGLES

    def pick(r, cls):
        return r if isinstance(r, cls) else [v for v in r if isinstance(v, cls)][-1]
    up = pick(sel_lib.select_mesh_elements_by_normal_angle(dm, unreal.Vector(0, 0, 1), 30.0, kind, False, 3),
              unreal.GeometryScriptMeshSelection)
    # (an inverted selection deleted nothing; the up faces copied to a new mesh instead)
    dm = pick(unreal.GeometryScript_MeshDecomposition.copy_mesh_selection_to_mesh(
        dm, unreal.DynamicMesh(), up, False, False), unreal.DynamicMesh)
    dm = gs_uv.set_num_uv_sets(dm, 2)
    everything = unreal.GeometryScriptMeshSelection()
    gs_uv.set_mesh_u_vs_from_planar_projection(dm, 1, unreal.Transform(), everything)
    uvb = pick(gs_uv.get_mesh_uv_size_info(dm, 1, everything), unreal.Box2D)
    lo, hi = uvb.get_editor_property("min"), uvb.get_editor_property("max")
    gs_uv.translate_mesh_u_vs(dm, 1, unreal.Vector2D(-lo.x, -lo.y), everything)
    gs_uv.scale_mesh_u_vs(dm, 1, unreal.Vector2D(0.98 / max(1e-6, hi.x - lo.x), 0.98 / max(1e-6, hi.y - lo.y)),
                          unreal.Vector2D(0, 0), everything)
    gs_uv.translate_mesh_u_vs(dm, 1, unreal.Vector2D(0.01, 0.01), everything)
    uvb = pick(gs_uv.get_mesh_uv_size_info(dm, 1, everything), unreal.Box2D)
    log("top-down lightmap UVs: %d triangles kept, UV %.3f,%.3f..%.3f,%.3f" % (
        unreal.GeometryScript_MeshQueries.get_num_triangle_i_ds(dm), *(getattr(uvb.get_editor_property(k), a) for k in ("min", "max") for a in "xy")))
    return dm


def flip_faces(name, dm):
    """Turn round the triangles of FLIP_FACES[name] that lie inside a box and face the wrong way (normal within 30
    degrees of the given x direction); returns the mesh and the number of triangles flipped."""
    sel_lib, edits = unreal.GeometryScript_MeshSelection, unreal.GeometryScript_MeshEdits
    kind = unreal.GeometryScriptMeshSelectionType.TRIANGLES

    def pick(r, cls):
        return r if isinstance(r, cls) else [v for v in r if isinstance(v, cls)][-1]
    flipped = 0
    for lo, hi, nx in FLIP_FACES.get(name, ()):
        in_box = pick(sel_lib.select_mesh_elements_in_box(
            dm, unreal.Box(unreal.Vector(*lo), unreal.Vector(*hi)), kind, False, 3), unreal.GeometryScriptMeshSelection)
        facing = pick(sel_lib.select_mesh_elements_by_normal_angle(
            dm, unreal.Vector(nx, 0, 0), 30.0, kind, False, 3), unreal.GeometryScriptMeshSelection)
        sel = pick(sel_lib.combine_mesh_selections(in_box, facing, unreal.GeometryScriptCombineSelectionMode.INTERSECTION),
                   unreal.GeometryScriptMeshSelection)
        part = pick(unreal.GeometryScript_MeshDecomposition.copy_mesh_selection_to_mesh(
            dm, unreal.DynamicMesh(), sel, False, False), unreal.DynamicMesh)
        n = unreal.GeometryScript_MeshQueries.get_num_triangle_i_ds(part)
        if n:
            edits.delete_selected_triangles_from_mesh(dm, sel, True)
            edits.append_mesh(dm, unreal.GeometryScript_Normals.flip_normals(part), unreal.Transform())
            flipped += n
    return dm, flipped


# single-sheet meshes seen from both sides, given a back side of their own on the web copies (PANTHEON_WEB_BACK_FACES=0
# leaves them as they are). The entrance bay's vault, door wall and door surround (Bay_Entrance) are one sheet facing
# outward, to the portico and the hollow above the bay; from inside the bay one sees and gathers light from its back
# (probe web13/probe_sky2: a quarter of the rays from the bay's side walls). Its two-sided material gives that back
# the lightmap of the outer side: the bay's side walls gathered the sky-lit outside through it (blue-white jambs at
# w09, 130,143,160 at bake 27 against the Mac's 26,14,11), and the frame round the doors drew dark grey where the Mac
# (Lumen lights each side) shows it lit. The web copy is made a shell (Geometry Script), its sheet plus a copy the
# given gap (cm) behind it, facing the other way, with texels of its own.
BACK_FACES = {} if os.environ.get("PANTHEON_WEB_BACK_FACES", "1") == "0" else {"Bay_Entrance": 2.0}


def back_faces(name, dm):
    """Make the mesh a shell BACK_FACES[name] cm thick behind its faces; returns the mesh and the triangles added."""
    q = unreal.GeometryScript_MeshQueries
    before = q.get_num_triangle_i_ds(dm)
    opts = unreal.GeometryScriptMeshOffsetOptions()
    for k, v in (("offset_distance", -BACK_FACES[name]), ("solve_steps", 0), ("smooth_alpha", 0.0), ("fixed_boundary", False)):
        opts.set_editor_property(k, v)
    r = unreal.GeometryScript_MeshModeling.apply_mesh_shell(dm, opts)
    dm = r if isinstance(r, unreal.DynamicMesh) else [v for v in r if isinstance(v, unreal.DynamicMesh)][-1]
    return dm, q.get_num_triangle_i_ds(dm) - before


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
    # The simplifier can collapse meshes made of many separate flat boxes to almost nothing: the city round the
    # forecourt (Forecourt_City_Brick 8618 triangles to 1, Forecourt_City_Red 6368 to 1, Forecourt_City_Cream to
    # 36, Forecourt_Void to 48; round 19, web19/tricount.txt). With the facades gone, w01/w02 showed the colonnades'
    # roofs as dark slabs against the sky. A copy whose bounds shrink by more than a few tolerances keeps its triangles.
    def extent(d):
        b = q.get_mesh_bounding_box(d)
        b = b if hasattr(b, "min") else next(v for v in b if hasattr(v, "min"))
        return (b.max.x - b.min.x, b.max.y - b.min.y, b.max.z - b.min.z)
    e0 = extent(dm)
    dm = unreal.GeometryScript_MeshSimplification.apply_simplify_to_tolerance(
        dm, SIMPLIFY_TOL, unreal.GeometryScriptSimplifyMeshOptions())
    e1 = extent(dm)
    if any(a - b > max(4.0 * SIMPLIFY_TOL, 0.01 * a) for a, b in zip(e0, e1)):
        log("mesh %s: simplified bounds %.0f,%.0f,%.0f against %.0f,%.0f,%.0f: kept unsimplified" % ((m.get_name(),) + e1 + e0))
        # the copy asset still holds the full mesh (nothing written yet): read it again
        lod = unreal.GeometryScriptMeshReadLOD()
        lod.set_editor_property("lod_type", unreal.GeometryScriptLODType.SOURCE_MODEL)
        r = unreal.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(
            m, unreal.DynamicMesh(), unreal.GeometryScriptCopyMeshFromAssetOptions(), lod)
        return (r[0] if isinstance(r, tuple) else r), False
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
    if m.get_name() in FLIP_FACES:
        dm, n = flip_faces(m.get_name(), dm)
        log("mesh %s: %d wrong-way faces flipped" % (m.get_name(), n))
        simplified = simplified or n > 0
    if m.get_name() in BACK_FACES:
        dm, n = back_faces(m.get_name(), dm)
        log("mesh %s: %d faces given a back side" % (m.get_name(), n))
        simplified = simplified or n > 0
    if m.get_name() in TOP_PLANAR:
        dm = gs_uv.set_num_uv_sets(top_planar(dm), 2)
        return write_geometry(m, dm, True)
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
        if a.get_actor_label() in LM_ACTOR:
            # a mesh shared with a bigger actor (Ground_Forecourt is the Ground mesh scaled to the forecourt):
            # its own resolution from its world size, about 16 texels a metre, at most 1024
            o, e = a.get_actor_bounds(False)
            want = max(32.0, min(1024.0, 2.0 * max(e.x, e.y) / 100.0 * 16.0 * LMSCALE))
            set_props(c, (("override_light_map_res", True), ("overridden_light_map_res", int(2 ** round(math.log2(want))))))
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


def jupiter_shadow():
    """A hidden, static block where Jupiter stands, so that Lightmass bakes his shadow. The oculus spot runs down the
    sun line past him onto the apse wall behind (Drum_Lower), where its cone, 4.4 m across, lit a patch from the floor
    to 5 m. On the Mac the statue (movable, shadowed every frame) keeps that wall dark; on the web the statue is
    movable and so casts nothing into the lightmaps: the patch baked at full sun, an opaque white slab behind him
    in w03 to w05 (ShowFlag diagnostics on bake 24: not the shaft mesh, not the fires) and a large bounce that lit
    the whole interior. The block is the statue's bounds, widened to the cone (x +-230 round the beam's axis);
    lit by the volumetric lightmap only (no lightmap of its own), hidden in game, casting its hidden shadow.
    PANTHEON_WEB_JUPITER_SHADOW=0 leaves it out."""
    for label in ("WebJupiterShadow", "WebApseShadow"):
        old = find(label)
        if old:
            actors_sub.destroy_actor(old)
    apse_shadow()
    if os.environ.get("PANTHEON_WEB_JUPITER_SHADOW", "1") != "1":
        return
    statue = next((a for a in actors_sub.get_all_level_actors() if a.get_actor_label().startswith("Statue_jupiter")), None)
    if statue is None:
        log("jupiter shadow: no statue found")
        return
    o, e = statue.get_actor_bounds(False)
    half_x = max(e.x, 230.0)
    loc = unreal.Vector(0.0, o.y, o.z)
    hidden_caster("WebJupiterShadow", loc, (2.0 * half_x, 2.0 * e.y, 2.0 * e.z), mesh_material(statue))
    log("jupiter shadow: block %.0f x %.0f x %.0f cm at (%.0f, %.0f, %.0f)" % (2 * half_x, 2 * e.y, 2 * e.z, loc.x, loc.y, loc.z))


def mesh_material(actor):
    """The first material of an actor's first static mesh component (None if it has none)."""
    if actor is None:
        return None
    c = actor.get_component_by_class(unreal.StaticMeshComponent)
    return c.get_material(0) if c and c.get_num_materials() else None


# The hidden casters' bounce (PANTHEON_WEB_CASTER_BOUNCE, Lightmass diffuse boost; 0 makes them black to Lightmass).
# They sit where the oculus spot lands: its 200000 cd cone (about 550 lm, the only white light inside) falls on
# Jupiter and the apse behind him, and on the Mac Lumen bounces it off the white statue round the whole room; it is
# what lights the paintings, the marble panels and the floor in front of Jupiter there. Black (bakes 25 to 35), the
# boxes swallowed that light, so the baked interior was lit by the fires (1850 K) and the dome fill alone: dark,
# orange, and pushed to near black and saturated by the filmic tonemapper's toe. With the bounce they reflect it
# with the albedo of what they stand for (Jupiter's marble, the apse wall), as the Mac's statue and wall do.
CASTER_BOUNCE = float(os.environ.get("PANTHEON_WEB_CASTER_BOUNCE", "1.0"))


def hidden_caster(label, loc, size, material=None):
    """A hidden, static box (size in cm) that casts its shadow into the bake and bounces the light it takes with
    the given material's albedo (diffuse boost CASTER_BOUNCE): no lightmap of its own, no collision."""
    a = actors_sub.spawn_actor_from_class(unreal.StaticMeshActor, loc)
    a.set_actor_label(label)
    c = a.get_component_by_class(unreal.StaticMeshComponent)
    c.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))   # 100 cm, centred
    a.set_actor_scale3d(unreal.Vector(size[0] / 100.0, size[1] / 100.0, size[2] / 100.0))
    ls = c.get_editor_property("lightmass_settings")
    ls.set_editor_property("diffuse_boost", CASTER_BOUNCE)
    if material is not None:
        c.set_material(0, material)
    set_props(c, (("mobility", unreal.ComponentMobility.STATIC), ("cast_shadow", True), ("cast_hidden_shadow", True),
                  ("lightmap_type", unreal.LightmapType.FORCE_VOLUMETRIC), ("lightmass_settings", ls)))
    a.set_actor_hidden_in_game(True)
    a.set_actor_enable_collision(False)
    log("%s: bounce %.2f, material %s" % (label, CASTER_BOUNCE, material.get_name() if material else "default"))
    return a


# The apse wall behind Jupiter (Drum_Lower, y 2602 at x 0). The oculus spot (pitch -58.4, cone 1.7 degrees) has its
# axis through Jupiter at 6.7 m and on into the wall foot (y 2647 at the floor): its cone, 8.9 m across there and
# stretched to some 17 m up the wall by the slant, lit the wall from the floor to about 11 m round the statue, which
# shadows only the wall below some 3 m (rays to higher points pass over his head; probe web10/probe_t). On the Mac
# that wall is dark: the light shows only on Jupiter, the floor and the altar, and as the beam in the air. A hidden
# box (WebApseShadow) fills the recess behind him (back at y 2333), so the spot reaches neither the back wall nor the
# recess side walls at x +-445: with a 10 cm plane at y 2480 (bake 26) the cone's edge still lit two bright vertical
# strips on the side walls in front of it. The box runs from y 2340 to 2700 (through the wall), x +-460 (into the side
# walls), the floor to 14 m. Everything nearer the spot keeps its light. Since round 19 the Mac lights that wall
# (mac17b) and the box made a stepped dark block on it ending at the box top (bake 55 without it: gone), so it is
# off by default: PANTHEON_WEB_APSE_SHADOW=1 puts it back ("y0,y1,width,height" in cm for a box, "y,width,height"
# for a 10 cm plane at y).
_APSE = os.environ.get("PANTHEON_WEB_APSE_SHADOW", "0")
APSE_SHADOW = None if _APSE == "0" else [float(v) for v in (_APSE if _APSE.count(",") in (2, 3) else "2340,2700,920,1400").split(",")]


def apse_shadow():
    if not APSE_SHADOW:
        return
    if len(APSE_SHADOW) == 3:
        y, w, h = APSE_SHADOW
        y0, y1 = y - 5.0, y + 5.0
    else:
        y0, y1, w, h = APSE_SHADOW
    # the apse wall it stands for: Drum_Lower_Apse since 2026-12-21 (its darker niche finish), else Drum_Lower
    walls = [a for a in actors_sub.get_all_level_actors() if a.get_actor_label().startswith("Drum_Lower")]
    wall = next((a for a in walls if a.get_actor_label().startswith("Drum_Lower_Apse")), walls[0] if walls else None)
    hidden_caster("WebApseShadow", unreal.Vector(0.0, (y0 + y1) / 2.0, h / 2.0), (w, y1 - y0, h), mesh_material(wall))
    log("apse shadow: box %.0f x %.0f x %.0f cm, y %.0f to %.0f" % (w, y1 - y0, h, y0, y1))


# (Bake 31 put hidden boxes in the drum hollow behind the side walls of the entrance bay and of the apse, x +-455
# to 1100, y +-2200 to 2785, to 15 m: the walls' blue-white sky light did not change, 155,158,171 against 153,156,170,
# so the light does not come through or from the hollow there; the boxes were taken out again.)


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
        # which the baked light reaches only through the coarse volumetric lightmap. Its bounce: PANTHEON_WEB_SPOT_GI
        # (1.0; 0.5 left the rotunda 26% under the Mac with the apse box, bake 31 against 34).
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
    # fire lights. Movable, they are unshadowed on the mobile renderer (no point light shadows there), so each
    # lit the niches and walls round it through the columns and aediculae, and the room evenly (bake 24: a tenth
    # of the interior's luminance); 27 movable lights also cost every frame. Static (PANTHEON_WEB_FIRE_STATIC=1,
    # the default) they are baked with their shadows: dark niches as on the Mac, nothing at run time. Their
    # flicker (a light function) goes; the statues take them from the volumetric lightmap.
    fire_static = os.environ.get("PANTHEON_WEB_FIRE_STATIC", "1") == "1"
    # their bounce light in the bake (PANTHEON_WEB_FIRE_GI, the share of their direct light that Lightmass bounces)
    fire_gi = float(os.environ.get("PANTHEON_WEB_FIRE_GI", "1.0"))
    # the lamp stands' lights (0.05 cd on the Mac) times PANTHEON_WEB_STAND_GAIN: on the Mac most of a stand's light
    # is Lumen's bounce from its emissive flame cards (the warm glow up the entrance jambs at w09), which Lightmass
    # does not see; the stronger baked light stands in for it
    stand_gain = float(os.environ.get("PANTHEON_WEB_STAND_GAIN", "1.0"))
    fires = stands = 0
    for a in actors_sub.get_all_level_actors():
        if a.get_actor_label().startswith("Fire_"):
            pc = a.get_component_by_class(unreal.PointLightComponent)
            if stand_gain != 1.0 and pc.get_editor_property("intensity") < 0.1:
                pc.set_editor_property("intensity", pc.get_editor_property("intensity") * stand_gain)
                stands += 1
            if fire_static:
                set_props(pc, (("mobility", unreal.ComponentMobility.STATIC), ("cast_shadows", True),
                               ("light_function_material", None), ("indirect_lighting_intensity", fire_gi)))
            else:
                set_props(pc, (("cast_shadows", False),))
            fires += 1
    log("fire lights: %d %s; %d lamp stands at %.1fx" % (
        fires, "static, baked with shadows" if fire_static else "movable, unshadowed", stands, stand_gain))
    jupiter_shadow()
    # PANTHEON_WEB_BAY_BLOCK=1: hidden blocks in the drum's mass behind the entrance bay's side walls (x +-455 to
    # +-650, y -2160 to -2700, z 0 to 1400; behind the room's wall, clear of the niches at az -114 deg and of the
    # outer face), a test of whether the blue-white sky on the w09 jambs leaks into the bake from the hollow drum
    # behind them (bake 46: half the sky took 30% off the jambs; bounce and reflection knobs changed nothing)
    if os.environ.get("PANTHEON_WEB_BAY_BLOCK", "0") == "1":
        for s, side in ((-1.0, "L"), (1.0, "R")):
            if not find("WebBayBlock_" + side):
                hidden_caster("WebBayBlock_" + side, unreal.Vector(s * 552.5, -2430.0, 700.0), (195.0, 540.0, 1400.0))
    # Lightmass importance volume round the building and forecourt (Blender metres: rotunda r 22, portico to y 45)
    if not find("WebImportance"):
        v = actors_sub.spawn_actor_from_class(unreal.LightmassImportanceVolume, unreal.Vector(0, -3000, 2400))
        v.set_actor_label("WebImportance")
        v.set_actor_scale3d(unreal.Vector(40.0, 60.0, 26.0))   # brush is 200 cm: 80 x 120 x 52 m
    # reflection captures: rotunda (large), portico, forecourt, and the entrance bay in the drum wall (UE y -2117
    # to -2913): without its own capture the bay's marble jambs took the sunlit portico's capture and showed as two
    # bright blue-white bands either side of the door at w09 (bakes 6 to 14)
    # (WebRefl_Apse, PANTHEON_WEB_APSE_REFL=1, off by default, untested alone: the floor in front of Jupiter took the rotunda's capture, which sees
    # the room from its middle, and read 0.64 of the Mac's at w05, where Lumen shows the sunlit niche in the polish)
    apse = [("WebRefl_Apse", (0, 1750, 150), 750.0)] if os.environ.get("PANTHEON_WEB_APSE_REFL", "0") == "1" else []
    for label, loc, radius in [("WebRefl_Rotunda", (0, 0, 1200), 3000.0), ("WebRefl_Floor", (0, 0, 200), 2400.0),
                               ("WebRefl_Bay", (0, -2450, 500), 650.0)] + apse + [
                               ("WebRefl_Portico", (0, -3800, 400), 1600.0), ("WebRefl_Forecourt", (0, -8000, 400), 4000.0)]:
        if not find(label):
            r = actors_sub.spawn_actor_from_class(unreal.SphereReflectionCapture, unreal.Vector(*loc))
            r.set_actor_label(label)
            set_props(r.get_component_by_class(unreal.SphereReflectionCaptureComponent), (("influence_radius", radius),))
    # their brightness (PANTHEON_WEB_REFL): the mobile renderer puts the captured room on the polished floor and
    # columns at full strength, where Lumen's reflections on the Mac see mostly the dark walls; at 1.0 the floor
    # read white, its porphyry discs too, once the dome was lit (bake 18, w06). Outside the drum (the portico and
    # the forecourt) the captures keep PANTHEON_WEB_REFL_OUT: the gilded eagle on the pediment is metal, all
    # reflection, and went black with the captures at 0 (bake 21, w01 eagle RGB 51 against the Mac's 185)
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.ReflectionCaptureComponent):
            p = c.get_world_location()
            outside = p.y < -2900   # the bay capture (y -2450) counts as inside
            c.set_editor_property("brightness", REFL_OUT if outside else REFL)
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
    # PANTHEON_WEB_BOUNCES / PANTHEON_WEB_SKY_BOUNCES: Lightmass bounces (default 4 / 2). The web's lower drum wall
    # is pale marble facing the room, where the Mac's reads dark, so every extra bounce between the walls brightens
    # the web room more than Lumen does the Mac's
    set_props(lm, (("num_indirect_lighting_bounces", int(os.environ.get("PANTHEON_WEB_BOUNCES", "4"))),
                   ("num_sky_lighting_bounces", int(os.environ.get("PANTHEON_WEB_SKY_BOUNCES", "2"))),
                   ("indirect_lighting_quality", 2.0), ("indirect_lighting_smoothness", 0.8),
                   # PANTHEON_WEB_DIFFUSE_BOOST scales what every surface gives back in the bounces (direct light
                   # stays): the Mac's Lumen bounces less between the drum's walls than Lightmass does
                   ("diffuse_boost", float(os.environ.get("PANTHEON_WEB_DIFFUSE_BOOST", "1.0"))),
                   ("environment_color", unreal.Color(0, 0, 0, 255)),
                   # 200 (the default): at 100 the volumetric lightmap was 17 MB raw of the download
                   ("volumetric_lightmap_detail_cell_size", 200.0)))
    ws.set_editor_property("lightmass_settings", lm)
    set_props(ws, (("force_no_precomputed_lighting", False),))
    log("lights set")



# the dome fill's intensity (cd; 0: none) and its height (cm above the rotunda floor, on the rotunda's axis)
DOME_FILL = float(os.environ.get("PANTHEON_WEB_DOME_FILL", "350"))
DOME_FILL_Z = 150.0
# its cone (outer half-angle, degrees; the inner is 10 less): the dome springs at 47 degrees off the vertical seen from
# the fill, so up to 47 the fill lights the dome alone and the drum walls only through its bounce
DOME_FILL_CONE = float(os.environ.get("PANTHEON_WEB_DOME_FILL_CONE", "47"))
# the share of the fill that Lightmass bounces on (1.0: all)
DOME_FILL_GI = float(os.environ.get("PANTHEON_WEB_DOME_FILL_GI", "0.0"))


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
        ("inner_cone_angle", max(1.0, DOME_FILL_CONE - 10.0)),
        ("outer_cone_angle", DOME_FILL_CONE),
        ("source_radius", 400.0),
        ("cast_shadows", True),
        ("indirect_lighting_intensity", DOME_FILL_GI),
        ("lighting_channels", unreal.LightingChannels(channel0=True, channel1=False, channel2=False))))
    log("dome fill: %.0f cd at z %.0f, cone %.0f, bounce %.2f" % (DOME_FILL, DOME_FILL_Z, DOME_FILL_CONE, DOME_FILL_GI))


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


# the dome's paint on the web, per channel (linear) on its three blues (PANTHEON_WEB_DOME_TINT "r,g,b"; "1,1,1"
# keeps the Mac's). Lit by the white dome fill alone, the coffers came out saturated blue, where on the Mac the
# warm bounce from the sunlit floor greys them (w08 coffers, Mac sRGB 53,68,127 against bake 21's 37,72,141)
DOME_TINT = [float(v) for v in os.environ.get("PANTHEON_WEB_DOME_TINT", "1.4,0.95,0.85").split(",")]
DOME_MAT = "/Game/Materials/M_DomeSky"
DOME_COLOURS = (("RibColor", "#5B7FCC"), ("CofferColor", "#3460BE"), ("DeepColor", "#23479E"))


def web_dome():
    """A web copy of the dome's material (an instance of M_DomeSky with its blues tinted by DOME_TINT), on the web
    level's components and the web mesh copies' slots that use M_DomeSky. The Mac keeps M_DomeSky itself."""
    if DOME_TINT == [1.0, 1.0, 1.0] or not assets.does_asset_exist(DOME_MAT):
        return
    parent = unreal.load_asset(DOME_MAT)
    mel = unreal.MaterialEditingLibrary
    dest = "/Game/Web/MI_WebDomeSky"
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "MI_WebDomeSky", "/Game/Web", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    for name, hexc in DOME_COLOURS:
        lin = [int(hexc[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in lin]
        mel.set_material_instance_vector_parameter_value(
            mi, name, unreal.LinearColor(*[min(1.0, c * k) for c, k in zip(lin, DOME_TINT)], 1.0))
    assets.save_loaded_asset(mi, False)
    slots, meshes = 0, {}
    for a, c in mesh_actors():
        for i in range(c.get_num_materials()):
            m = c.get_material(i)
            if m and m.get_path_name().split(".")[0] == DOME_MAT:
                c.set_material(i, mi)
                slots += 1
        mesh = c.get_editor_property("static_mesh")
        if mesh.get_path_name().startswith(MESH_DIR + "/"):
            meshes[mesh.get_path_name()] = mesh
    fixed = []
    for mesh in meshes.values():
        hit = False
        for i, sm in enumerate(mesh.get_editor_property("static_materials")):
            m = sm.get_editor_property("material_interface")
            if m and m.get_path_name().split(".")[0] == DOME_MAT:
                mesh.set_material(i, mi)
                hit = True
        if hit:
            fixed.append(mesh)
    if fixed:
        fix_lightmap_index(fixed)
    log("dome: tint %s, %d component slots, %d mesh copies" % (DOME_TINT, slots, len(fixed)))


# The dome's gilded bronze outside (MI_Gilded_Roof: fully metallic) is all reflection. The mobile renderer takes a
# metal's light from the reflection captures alone (the gilded eagle went black with them at 0, bake 21), and none
# reaches the dome (the rotunda's ends 3000 cm from its centre at 12 m, the dome is 3200 to 3300 cm away; the
# portico's and the forecourt's are far below): the cap drew near black (w01 8,17,31 against the Mac's 159,130,80;
# probe web19/probe2: Dome_Outer, front side). A web copy MI_WebGildedRoof with Metallic PANTHEON_WEB_ROOF_METAL
# (1.0 leaves the dome as it is) takes the baked sunlight on its diffuse part. The Mac keeps MI_Gilded_Roof.
ROOF_METAL = float(os.environ.get("PANTHEON_WEB_ROOF_METAL", "0.3"))
ROOF_MAT = "/Game/Materials/MI_Gilded_Roof"
ROOF_OF = ("Dome_Outer",)    # Dome_Outer, _Rim, _Ribs


def web_roof():
    if ROOF_METAL >= 1.0 or not assets.does_asset_exist(ROOF_MAT):
        return
    parent = unreal.load_asset(ROOF_MAT)
    mel = unreal.MaterialEditingLibrary
    dest = "/Game/Web/MI_WebGildedRoof"
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        "MI_WebGildedRoof", "/Game/Web", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    mel.set_material_instance_scalar_parameter_value(mi, "Metallic", ROOF_METAL)
    mel.update_material_instance(mi)
    assets.save_loaded_asset(mi, False)
    slots, meshes = 0, {}
    for a, c in mesh_actors():
        mesh = c.get_editor_property("static_mesh")
        if not mesh.get_name().startswith(ROOF_OF):
            continue        # the eagle on the pediment keeps its metal (the portico's capture reaches it)
        for i in range(c.get_num_materials()):
            m = c.get_material(i)
            if m and m.get_path_name().split(".")[0] == ROOF_MAT:
                c.set_material(i, mi)
                slots += 1
        if mesh.get_path_name().startswith(MESH_DIR + "/"):
            meshes[mesh.get_path_name()] = mesh
    fixed = []
    for mesh in meshes.values():
        hit = False
        for i, sm in enumerate(mesh.get_editor_property("static_materials")):
            m = sm.get_editor_property("material_interface")
            if m and m.get_path_name().split(".")[0] == ROOF_MAT:
                mesh.set_material(i, mi)
                hit = True
        if hit:
            fixed.append(mesh)
    if fixed:
        fix_lightmap_index(fixed)
    log("roof: metallic %.2f, %d component slots, %d mesh copies (%s)" % (
        ROOF_METAL, slots, len(fixed), ",".join(f.get_name() for f in fixed)))


# web copies drawn and baked one-sided (PANTHEON_WEB_ONE_SIDED, comma-separated; "" for none). Drum_Lower is a
# single sheet with the hollow drum behind it, open to the sky; through its two-sided material Lightmass gave the
# entrance bay's side walls (x +-445) that hollow's sky light, whichever way they faced: the blue-white bands at
# w09 (bakes 5 to 22). Facing the room (built so since 2026-12-21), it needs no back side on the web.
ONE_SIDED = [n for n in os.environ.get("PANTHEON_WEB_ONE_SIDED", "Drum_Lower,Drum_Lower_Apse").split(",") if n]
# PANTHEON_WEB_WALL_BOOST: the Lightmass diffuse boost of the drum wall's component (WALL_BOOST_OF meshes; not the
# sunlit apse niche), what the wall gives back in the bake; its drawn colour stays. Lightmass bounces the pale drum
# wall onto itself more than Lumen does, so at 1.0 the web wall read about 2x the Mac's (linear) while the Giallo
# panels set in it matched (bakes 43 to 48, 2026-12-21; the global PANTHEON_WEB_DIFFUSE_BOOST 0.5 fixed the walls but
# dimmed the panels, paintings and floor too).
WALL_BOOST = float(os.environ.get("PANTHEON_WEB_WALL_BOOST", "1.0"))
WALL_BOOST_OF = ("Drum_Lower",)
# PANTHEON_WEB_WALL_ALBEDO: the drawn colour of the drum wall's stone (ground and vein colours of its web one-sided
# copy; not the apse niche's WallNiche). Bakes 48 to 51 (2026-12-21): the wall and the Giallo panels set in it rise
# and fall together with the bounce (global boost 0.5 halved both), so they take the same light; yet against the Mac
# the panels match (0.9-1.0, linear) while the wall reads 2.1-2.7x (cells, w05 to w09). Lumen gives the honed wall
# less than Lightmass does and the polished panels' reflections make up theirs; with the wall's own bounce of no
# account (bake 50), its drawn albedo is the lever that moves the wall alone.
WALL_ALBEDO = float(os.environ.get("PANTHEON_WEB_WALL_ALBEDO", "1.0"))
WALL_ALBEDO_OF = ("MI_Pavonazzetto_Wall",)
# PANTHEON_WEB_FLOOR_BOOST: the same for the floor meshes (Ground and every Floor_* mesh: bands, recesses, bedding).
# Lightmass bounces every surface as purely diffuse, while Lumen sends much of the polished floor's light into its
# reflections; with the drum wall's own boost changing nothing (bake 50), the floor's bounce (w06 floor 4.75x the
# Mac's, linear) is what lifts the walls. Only what the floor gives back changes; its own lightmap and colour stay.
FLOOR_BOOST = float(os.environ.get("PANTHEON_WEB_FLOOR_BOOST", "1.0"))


def is_floor(name):
    return name == "Ground" or name.startswith("Floor_")


def web_floor_boost():
    if FLOOR_BOOST == 1.0:
        return
    names = set()
    for a, c in mesh_actors():
        name = c.get_editor_property("static_mesh").get_name()
        if is_floor(name):
            ls = c.get_editor_property("lightmass_settings")
            ls.set_editor_property("diffuse_boost", FLOOR_BOOST)
            c.set_editor_property("lightmass_settings", ls)
            names.add(name)
    log("floor meshes %s: Lightmass diffuse boost %.2f" % (",".join(sorted(names)), FLOOR_BOOST))


# PANTHEON_WEB_FLOOR_ALBEDO (the floor meshes' stones) and PANTHEON_WEB_MARBLE_ALBEDO (MI_WhiteMarble: the aediculae,
# capitals, statue bases), as PANTHEON_WEB_WALL_ALBEDO for the wall: web copies of their instances drawn at this share
# of their colour (ground and vein colours of the veined stones, else the tint). Bakes 44 to 53 (2026-12-21): the
# floor is mostly diffuse (reflections at 0.3 took 18% off at w06) and reads 1.4-3.9x the Mac's (linear) away from
# the spot, its own bounce of no account (bake 51); the aediculae 0.2-0.7 of web (cells, w05 to w09).
FLOOR_ALBEDO = float(os.environ.get("PANTHEON_WEB_FLOOR_ALBEDO", "1.0"))
MARBLE_ALBEDO = float(os.environ.get("PANTHEON_WEB_MARBLE_ALBEDO", "1.0"))
MARBLE_ALBEDO_OF = ("MI_WhiteMarble",)


def web_albedo():
    if FLOOR_ALBEDO == 1.0 and MARBLE_ALBEDO == 1.0:
        return
    mel, tools_ = unreal.MaterialEditingLibrary, unreal.AssetToolsHelpers.get_asset_tools()
    made, slots = {}, 0

    def scaled(m, f):
        key = (m.get_path_name(), f)
        if key not in made:
            name = "MI_WebAlb%02d_%s" % (int(round(f * 100)), m.get_name())
            dest = "/Game/Web/" + name
            if assets.does_asset_exist(dest):
                assets.delete_asset(dest)
            mi = tools_.create_asset(name, "/Game/Web", unreal.MaterialInstanceConstant,
                                     unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(mi, m)
            veined = mel.get_material_instance_scalar_parameter_value(mi, "VeinMix") > 0.5
            for k in (("GroundColor", "VeinColor") if veined else ("BaseColor",)):
                c0 = mel.get_material_instance_vector_parameter_value(mi, k)
                mel.set_material_instance_vector_parameter_value(
                    mi, k, unreal.LinearColor(c0.r * f, c0.g * f, c0.b * f, 1.0))
            mel.update_material_instance(mi)
            assets.save_loaded_asset(mi, False)
            made[key] = mi
            log("albedo copy %s (%s x%.2f)" % (name, "ground+vein" if veined else "tint", f))
        return made[key]
    for a, c in mesh_actors():
        floor = is_floor(c.get_editor_property("static_mesh").get_name())
        for i in range(c.get_num_materials()):
            m = c.get_material(i)
            if not m:
                continue
            # floors: the interior's polished paving only (Ground also carries the forecourt's flagstones and
            # travertine, and the bedding concrete; those keep their colour)
            floor_stone = floor and m.get_name().endswith("_Floor") and "Concrete" not in m.get_name()
            f = FLOOR_ALBEDO if floor_stone else MARBLE_ALBEDO if m.get_name() in MARBLE_ALBEDO_OF else 1.0
            if f != 1.0:
                c.set_material(i, scaled(m, f))
                slots += 1
    log("albedo: %d copies, %d component slots (floor x%.2f, marble x%.2f)" % (len(made), slots, FLOOR_ALBEDO, MARBLE_ALBEDO))
# (PANTHEON_WEB_ONE_SIDED_BRIGHT, which scaled their stone's Brightness parameter, is gone: the stone material
# never used that parameter, so it changed nothing in any bake, rounds 10 and 11.)


# (PANTHEON_WEB_ONE_SIDED_SHADOW2, which made the ONE_SIDED meshes block light from their backs too in the bake, is
# gone: with Drum_Lower turned to face the room it changed nothing, bake 27 within 0.003 of bake 26 everywhere.)


def web_one_sided():
    """One-sided web copies (instances with the two-sided override off) of the materials of the ONE_SIDED meshes,
    on their components and the web mesh copies' slots."""
    if not ONE_SIDED:
        return
    mel, tools_ = unreal.MaterialEditingLibrary, unreal.AssetToolsHelpers.get_asset_tools()
    made, slots, fixed = {}, 0, []

    def one_sided(m):
        key = m.get_path_name()
        if key not in made:
            name = "MI_Web1S_" + m.get_name()
            dest = "/Game/Web/" + name
            if assets.does_asset_exist(dest):
                assets.delete_asset(dest)
            mi = tools_.create_asset(name, "/Game/Web", unreal.MaterialInstanceConstant,
                                     unreal.MaterialInstanceConstantFactoryNew())
            mel.set_material_instance_parent(mi, m)
            o = mi.get_editor_property("base_property_overrides")
            o.set_editor_property("override_two_sided", True)
            o.set_editor_property("two_sided", False)
            mi.set_editor_property("base_property_overrides", o)
            if m.get_name() in WALL_ALBEDO_OF and WALL_ALBEDO != 1.0:
                for k in ("GroundColor", "VeinColor"):
                    c0 = mel.get_material_instance_vector_parameter_value(mi, k)
                    mel.set_material_instance_vector_parameter_value(
                        mi, k, unreal.LinearColor(c0.r * WALL_ALBEDO, c0.g * WALL_ALBEDO, c0.b * WALL_ALBEDO, 1.0))
                log("one-sided %s: ground and vein albedo x%.2f (ground now %s)" % (
                    name, WALL_ALBEDO, mel.get_material_instance_vector_parameter_value(mi, "GroundColor")))
            mel.update_material_instance(mi)
            assets.save_loaded_asset(mi, False)
            made[key] = mi
        return made[key]
    meshes = {}
    for a, c in mesh_actors():
        mesh = c.get_editor_property("static_mesh")
        if mesh.get_name() not in ONE_SIDED:
            continue
        if mesh.get_name() in WALL_BOOST_OF and WALL_BOOST != 1.0:
            ls = c.get_editor_property("lightmass_settings")
            ls.set_editor_property("diffuse_boost", WALL_BOOST)
            c.set_editor_property("lightmass_settings", ls)
            log("one-sided %s: Lightmass diffuse boost %.2f" % (a.get_actor_label(), WALL_BOOST))
        for i in range(c.get_num_materials()):
            m = c.get_material(i)
            if m:
                c.set_material(i, one_sided(m))
                slots += 1
        if mesh.get_path_name().startswith(MESH_DIR + "/"):
            meshes[mesh.get_path_name()] = mesh
    for mesh in meshes.values():
        for i, sm in enumerate(mesh.get_editor_property("static_materials")):
            m = sm.get_editor_property("material_interface")
            if m:
                mesh.set_material(i, one_sided(m))
        fixed.append(mesh)
    if fixed:
        fix_lightmap_index(fixed)
    log("one-sided: %d materials, %d component slots, %d mesh copies (%s)" % (len(made), slots, len(fixed), ",".join(ONE_SIDED)))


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
        web_dome()
        web_roof()
        web_one_sided()
        web_floor_boost()
        web_albedo()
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

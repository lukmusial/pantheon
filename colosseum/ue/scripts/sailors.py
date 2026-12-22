"""The velarium's crew on the colonnade's roof in 130 AD (blender/sailors.py makes the figures, tools/sailors_place.py
says where they work): static figures with the audience's look, their lines, blocks and bitts.

    sailor_assets()     imports assets/sailors (near/Fig<NN>_<s>.fbx, Fig<NN>_C.png) into /Game/Runtime/Sailors and
                        makes M_Sailor (the near spectators' texture codes, lit as they are; build_scene "sailors")
    place_sailors(actors)   the figures, lines, blocks and posts of placement.json into the past's map
                        (build_scene.state_map "past"); nothing when the sailors have not been built
    update_past(actors) the same into the past's map as it is (build_scene "sailors" without "past"): the
                        sailors placed before are taken out first
"""
import json
import math
import os
import sys

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "shared", "ue", "scripts"))
import material_lib as ml  # noqa: E402
from crowd_look import custom, F1, F3, texture, import_meshes  # noqa: E402
import crowd_look  # noqa: E402

ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "assets", "sailors")
DEST = "/Game/Runtime/Sailors"
assets = unreal.EditorAssetLibrary
# tunic wool (linear): undyed, a faded blue (estimates); skin: sun-browned; hair by figure (the base figures' ages)
CLOTH = {"undyed": (0.50, 0.44, 0.34), "blue": (0.16, 0.22, 0.32)}
SKIN = (0.86, 0.70, 0.60)
HAIR = {60: (0.10, 0.07, 0.05), 61: (0.12, 0.08, 0.05), 62: (0.09, 0.07, 0.06), 63: (0.07, 0.05, 0.04), 64: (0.05, 0.04, 0.035), 65: (0.30, 0.28, 0.26)}


def log(m):
    unreal.log_warning("[colosseum] " + m)


def material():
    mat = ml.fresh_material(DEST + "/M_Sailor")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("tangent_space_normal", False)
    mat.set_editor_property("opacity_mask_clip_value", 0.5)
    g = ml.Graph(mat)
    tex = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Colour",
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    shade = g.expr(unreal.MaterialExpressionVertexColor, -900, 250)
    base = custom(g, """
float a = C.a;
// the texture's alpha says what a texel is (blender/crowd_mh_out.py): hair-like cards hold their cover below 0.16,
// skin 0.2, eyes 0.3, the dress above
float hairy = a < 0.16 ? 1.0 : 0.0;
float skin = (a > 0.16 && a < 0.25) ? 1.0 : 0.0;
float eye = (a > 0.25 && a < 0.35) ? 1.0 : 0.0;
float3 tint = hairy > 0.5 ? Hair * 2.0 : (skin > 0.5 ? Skin : (eye > 0.5 ? float3(1.0, 1.0, 1.0) : Cloth * 2.0));
Mask = hairy > 0.5 ? saturate(a / 0.15) : 1.0;
Rough = eye > 0.5 ? 0.15 : (skin > 0.5 ? 0.55 : 0.9);
Spec = eye > 0.5 ? 0.5 : (skin > 0.5 ? 0.35 : 0.2);
return C.rgb * tint * (0.42 + 0.58 * Ao);""", F3,
                  {"C": (tex, "RGBA"), "Ao": (shade, "R"), "Cloth": (g.vector("Cloth", CLOTH["undyed"], -900, 400), ""),
                   "Skin": (g.vector("Skin", SKIN, -900, 480), ""), "Hair": (g.vector("Hair", HAIR[60], -900, 560), "")}, -500, 0,
                  more=(("Mask", F1), ("Rough", F1), ("Spec", F1)))
    g.out(base, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(base, unreal.MaterialProperty.MP_OPACITY_MASK, "Mask")
    g.out(base, unreal.MaterialProperty.MP_ROUGHNESS, "Rough")
    g.out(base, unreal.MaterialProperty.MP_SPECULAR, "Spec")
    ni = g.expr(unreal.MaterialExpressionVertexNormalWS, -900, 650)
    # backfaces lit from their own side (the engine does not turn world-space normals for them); hair cards keep theirs
    g.out(custom(g, "return normalize(N + float3(0.0, 0.0, 1e-5)) * (C.a < 0.16 ? 1.0 : S);", F3,
                 {"N": (ni, ""), "C": (tex, "RGBA"), "S": (g.expr(unreal.MaterialExpressionTwoSidedSign, -900, 720), "")}, -500, 650),
          unreal.MaterialProperty.MP_NORMAL)
    unreal.MaterialEditingLibrary.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def instance(mat, name, colour, cloth, hair):
    path = DEST + "/" + name
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, DEST, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel = unreal.MaterialEditingLibrary
    mel.set_material_instance_parent(mi, mat)
    mel.set_material_instance_texture_parameter_value(mi, "Colour", colour)
    mel.set_material_instance_vector_parameter_value(mi, "Cloth", unreal.LinearColor(*cloth, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "Hair", unreal.LinearColor(*hair, 1.0))
    assets.save_loaded_asset(mi)
    return mi


def sailor_assets(import_files):
    if not os.path.exists(os.path.join(SRC, "sailors.json")):
        log("sailors: none built (blender -b --factory-startup --python blender/sailors.py, then tools/sailors_place.py)")
        return
    meta = json.load(open(os.path.join(SRC, "sailors.json")))
    mat = material()
    old = crowd_look.DEST
    crowd_look.DEST = DEST              # texture() and import_meshes() write there
    try:
        textures = {}
        for n in sorted({int(k[3:5]) for k in meta}):
            textures[n] = texture(import_files, os.path.join(SRC, "near", "Fig%02d_C.png" % n), True)
        files = [os.path.join(SRC, "near", k + ".fbx") for k in sorted(meta)]
        meshes = import_meshes(files)
    finally:
        crowd_look.DEST = old
    for name, mesh in meshes.items():
        n = int(name[3:5])
        mi = instance(mat, "MI_" + name, textures[n], CLOTH[meta[name]["colour"]], HAIR.get(n, HAIR[60]))
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", ns)
        mesh.set_material(0, mi)
        mesh.set_editor_property("lod_group", "LargeProp")
        assets.save_loaded_asset(mesh)
    log("sailors: %d figures, %d textures" % (len(meshes), len(textures)))


def segment(actors, mesh, mat, a, b, radius, label):
    """A cylinder (the engine's: 1 m across, 1 m tall, centred) from a to b (Blender metres)."""
    ax, ay, az = a[0] * 100, -a[1] * 100, a[2] * 100
    bx, by, bz = b[0] * 100, -b[1] * 100, b[2] * 100
    dx, dy, dz = bx - ax, by - ay, bz - az
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 1.0:
        return None
    # the cylinder's axis is +Z: tilt it from the vertical towards +X (a negative pitch: a positive one lifts +X
    # towards +Z), then turn it to the segment's heading
    yaw = math.degrees(math.atan2(dy, dx))
    pitch = -math.degrees(math.atan2(math.hypot(dx, dy), dz))
    rot = unreal.MathLibrary.compose_rotators(unreal.Rotator(0, pitch, 0), unreal.Rotator(0, 0, yaw))
    act = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector((ax + bx) / 2, (ay + by) / 2, (az + bz) / 2), rot)
    act.set_actor_label(label)
    c = act.get_component_by_class(unreal.StaticMeshComponent)
    c.set_static_mesh(mesh)
    c.set_material(0, mat)
    c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    act.set_actor_scale3d(unreal.Vector(radius * 2, radius * 2, length / 100.0))
    c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
    return act


def place_sailors(actors):
    path = os.path.join(SRC, "placement.json")
    if not os.path.exists(path) or not assets.does_asset_exist(DEST + "/M_Sailor"):
        log("sailors: not built, none placed")
        return
    plan = json.load(open(path))
    cylinder = unreal.load_asset("/Engine/BasicShapes/Cylinder")
    cube = unreal.load_asset("/Engine/BasicShapes/Cube")
    rope = unreal.load_asset("/Game/Materials/MI_Rope")
    wood = unreal.load_asset("/Game/Materials/MI_Wood")
    for i, f in enumerate(plan["figures"]):
        mesh = unreal.load_asset(DEST + "/" + f["name"])
        x, y, z = f["at"]
        a = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, -f["yaw"]))
        a.set_actor_label("Sailor_%d_%s" % (i, f["name"]))
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_static_mesh(mesh)
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
    r = plan["rope_radius"]
    count = 0
    for k, line in enumerate(plan["ropes"]):
        for j, (p, q) in enumerate(zip(line, line[1:])):
            count += segment(actors, cylinder, rope, p, q, r, "SailorLine_%d_%d" % (k, j)) is not None
    for k, post in enumerate(plan["posts"]):
        x, y, z = post["at"]
        segment(actors, cylinder, wood, (x, y, z), (x, y, z + post["height"]), post["radius"], "SailorBitt_%d" % k)
    for k, b in enumerate(plan["blocks"]):
        x, y, z = b["at"]
        yaw = math.degrees(math.atan2(b["out"][1], b["out"][0]))
        a = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, -yaw))
        a.set_actor_label("SailorBlock_%d" % k)
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_static_mesh(cube)
        c.set_material(0, wood)
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        a.set_actor_scale3d(unreal.Vector(0.14, 0.10, 0.26))
    log("sailors: %d figures, %d line segments, %d bitts, %d blocks" % (len(plan["figures"]), count, len(plan["posts"]), len(plan["blocks"])))


def update_past(actors):
    """Into /Game/Maps/Past as it is, without building the map again."""
    world = unreal.EditorLoadingAndSavingUtils.load_map("/Game/Maps/Past")
    if not world:
        raise RuntimeError("no /Game/Maps/Past")
    gone = 0
    for a in actors.get_all_level_actors():
        if a.get_actor_label().startswith(("Sailor_", "SailorLine_", "SailorBitt_", "SailorBlock_")):
            actors.destroy_actor(a)
            gone += 1
    place_sailors(actors)
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, "/Game/Maps/Past"):
        raise RuntimeError("map not saved")
    log("sailors: past map updated (%d earlier pieces removed)" % gone)

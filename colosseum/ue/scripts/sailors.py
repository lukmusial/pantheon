"""The velarium's crew on the colonnade's roof in 130 AD (blender/sailors.py makes the figures, tools/sailors_place.py
says where they work): figures with the audience's look working their loops, their lines, blocks and bitts.
M_Sailor plays each figure's loop (UV sets 1-6 and the Fourier weights K0-K10, on the engine's clock, at the phase and
period of custom data 0 and 1); M_SailorLine bends each line piece between the hands of the men at its ends, with a
little sag as they come closer, and slides the strands' lay along it while they haul (custom data 0-35).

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
    # the working loop (crowd40; blender/sailors.py CYCLES): four offset fields in UV sets 1-6 (the figure's frame,
    # metres, y to its left), their weights over the phase a Fourier series (the figure's K0-K10: a0, a1, b1, ... a5,
    # b5, one weight per field in x-w), played in the man's own period and phase (the actor's custom primitive data 0
    # and 1, set by place_sailors). The normals stay the figure's own: at the 5-30 m the sailors are seen from, the
    # light on them does not show it.
    uvs = [g.expr(unreal.MaterialExpressionTextureCoordinate, -1300, 900 + 40 * i, coordinate_index=i) for i in range(1, 7)]
    ks = [g.vector("K%d" % i, (0.0, 0.0, 0.0), -1300, 1150 + 60 * i) for i in range(11)]
    phase = g.expr(unreal.MaterialExpressionScalarParameter, -1300, 1600, parameter_name="Phase", default_value=0.0,
                   use_custom_primitive_data=True, primitive_data_index=0)
    period = g.expr(unreal.MaterialExpressionScalarParameter, -1300, 1660, parameter_name="Period", default_value=3.0,
                    use_custom_primitive_data=True, primitive_data_index=1)
    ins = {"U%d" % (i + 1): (uvs[i], "") for i in range(6)}
    ins.update({"K%d" % i: (ks[i], "RGBA") for i in range(11)})
    ins.update({"T": (g.expr(unreal.MaterialExpressionTime, -1300, 1720), ""), "Phase": (phase, ""), "Period": (period, ""),
                "On": (g.scalar("Working", 0.0, -1300, 1780), "")})
    local = custom(g, """
float a = 6.2831853 * frac(T / max(Period, 0.5) + Phase);
float4 c = K0 + K1 * cos(a) + K2 * sin(a) + K3 * cos(2.0 * a) + K4 * sin(2.0 * a) + K5 * cos(3.0 * a) + K6 * sin(3.0 * a)
         + K7 * cos(4.0 * a) + K8 * sin(4.0 * a) + K9 * cos(5.0 * a) + K10 * sin(5.0 * a);
float3 o = float3(U1.x, U1.y, U2.x) * c.x + float3(U2.y, U3.x, U3.y) * c.y + float3(U4.x, U4.y, U5.x) * c.z + float3(U5.y, U6.x, U6.y) * c.w;
return float3(o.x, -o.y, o.z) * 100.0 * On;""", F3, ins, -800, 1200)
    world = g.expr(unreal.MaterialExpressionTransform, -500, 1200, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                   transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    g.connect(local, "", world, "")
    g.out(world, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    unreal.MaterialEditingLibrary.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def instance(mat, name, colour, cloth, hair, coef=None):
    path = DEST + "/" + name
    if assets.does_asset_exist(path):
        assets.delete_asset(path)
    mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, DEST, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel = unreal.MaterialEditingLibrary
    mel.set_material_instance_parent(mi, mat)
    mel.set_material_instance_texture_parameter_value(mi, "Colour", colour)
    mel.set_material_instance_vector_parameter_value(mi, "Cloth", unreal.LinearColor(*cloth, 1.0))
    mel.set_material_instance_vector_parameter_value(mi, "Hair", unreal.LinearColor(*hair, 1.0))
    if coef:
        for i, row in enumerate(coef):
            mel.set_material_instance_vector_parameter_value(mi, "K%d" % i, unreal.LinearColor(*row))
        mel.set_material_instance_scalar_parameter_value(mi, "Working", 1.0)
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
    looping = 0
    for name, mesh in meshes.items():
        n = int(name[3:5])
        mi = instance(mat, "MI_" + name, textures[n], CLOTH[meta[name]["colour"]], HAIR.get(n, HAIR[60]), meta[name].get("coef"))
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", ns)
        mesh.set_material(0, mi)
        mesh.set_editor_property("lod_group", "LargeProp")
        # the loop moves the figure up to half a metre from its own pose
        reach = unreal.Vector(60, 60, 40)
        mesh.set_editor_property("positive_bounds_extension", reach)
        mesh.set_editor_property("negative_bounds_extension", reach)
        assets.save_loaded_asset(mesh)
        if "coef" in meta[name]:
            looping += 1
    line_assets(import_files)
    log("sailors: %d figures (%d with their working loop), %d textures" % (len(meshes), looping, len(textures)))


ROPE = (0.42, 0.34, 0.22)     # the lines' hemp (linear), as the awning's ropes (build_scene: "Rope", a little darker)
LINE_SPEED = 14.0             # cm/s: the hauled line running on through the blocks (a stroke of 0.4 m every 3 s, men in turn)


def line_material():
    """M_SailorLine (crowd40): the lines on the pieces of near/SailorLine.fbx (blender/sailors.py line_mesh: 1 m, 12
    lengths). Their three strands' lay runs along them at the line's speed (custom primitive data 35, cm/s), so the line
    is seen running through the block and the hands; an end where a hauler holds it follows his hands round his stroke
    (custom primitive data: 0-3 phase and period of the man at end a and b, 0 period: a fixed end; 4-18 and 19-33 the
    hands' move at a and b, world cm, a Fourier series a0, a1, b1, a2, b2 of xyz), and a piece whose ends come closer
    than its length (plus its slack, 34, cm) sags a little in the middle."""
    mat = ml.fresh_material(DEST + "/M_SailorLine")
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    g = ml.Graph(mat)
    data = [g.expr(unreal.MaterialExpressionVectorParameter, -1400, 60 * i, parameter_name="D%d" % i, default_value=unreal.LinearColor(0, 0, 0, 0),
                   use_custom_primitive_data=True, primitive_data_index=4 * i) for i in range(9)]
    t = g.expr(unreal.MaterialExpressionTime, -1400, 600)
    piv = g.expr(unreal.MaterialExpressionObjectPositionWS, -1400, 660)
    rel = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1400, 720), piv, -1200, 700)
    axis = g.expr(unreal.MaterialExpressionTransform, -1200, 800, transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                  transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    g.connect(g.expr(unreal.MaterialExpressionConstant3Vector, -1400, 800, constant=unreal.LinearColor(0.0, 0.0, 100.0, 0.0)), "", axis, "")
    ins = {"D%d" % i: (data[i], "RGBA") for i in range(9)}
    ins.update({"T": (t, ""), "Rel": (rel, ""), "Axis": (axis, "")})
    unpack = "float d[36] = {" + ", ".join("D%d.%s" % (i, c) for i in range(9) for c in "xyzw") + "};"
    wpo = custom(g, unpack + """
float len = max(length(Axis), 0.001);
float s = saturate(dot(Rel, Axis / len) / len + 0.5);
float3 oa = float3(0.0, 0.0, 0.0), ob = float3(0.0, 0.0, 0.0);
if (d[1] > 0.1)
{
    float w = 6.2831853 * frac(T / d[1] + d[0]);
    oa = float3(d[4], d[5], d[6]) + float3(d[7], d[8], d[9]) * cos(w) + float3(d[10], d[11], d[12]) * sin(w)
       + float3(d[13], d[14], d[15]) * cos(2.0 * w) + float3(d[16], d[17], d[18]) * sin(2.0 * w);
}
if (d[3] > 0.1)
{
    float w = 6.2831853 * frac(T / d[3] + d[2]);
    ob = float3(d[19], d[20], d[21]) + float3(d[22], d[23], d[24]) * cos(w) + float3(d[25], d[26], d[27]) * sin(w)
       + float3(d[28], d[29], d[30]) * cos(2.0 * w) + float3(d[31], d[32], d[33]) * sin(2.0 * w);
}
float3 o = lerp(oa, ob, s);
// the sag: a share of what a hanging line would take up if its ends came that much closer (the line runs through the
// hands, so it stays nearly taut), at most 8 cm
float now = length(Axis + ob - oa);
float give = max(len + d[34] - now, 0.0);
float sag = min(sqrt(0.375 * now * give) * 0.35, 8.0) * (1.0 - abs(Axis.z / len));
o.z -= sag * 4.0 * s * (1.0 - s);
Lay = d[35] * T;
return o;""", F3, ins, -900, 300, more=(("Lay", F1),))
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -1200, 1000, coordinate_index=0)
    base = custom(g, """
float along = UV.y * length(Axis) - Lay;
float p = frac(3.0 * UV.x + along / 4.0);
float strand = sin(3.14159265 * p);
return Tint * (0.55 + 0.45 * strand * strand);""", F3,
                  {"UV": (uv, ""), "Axis": (axis, ""), "Lay": (wpo, "Lay"), "Tint": (g.vector("Tint", ROPE, -1200, 1100), "")}, -600, 1000)
    g.out(base, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.const(0.9, -600, 1150), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(g.const(0.2, -600, 1200), unreal.MaterialProperty.MP_SPECULAR)
    unreal.MaterialEditingLibrary.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def line_assets(import_files):
    """SailorLine (the lines' piece) and M_SailorLine; nothing when blender/sailors.py has not made the piece."""
    fbx = os.path.join(SRC, "near", "SailorLine.fbx")
    if not os.path.exists(fbx):
        log("sailors: no line piece (blender/sailors.py), the lines stay plain cylinders")
        return
    old = crowd_look.DEST
    crowd_look.DEST = DEST
    try:
        mesh = import_meshes([fbx])["SailorLine"]
    finally:
        crowd_look.DEST = old
    ns = mesh.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", False)
    mesh.set_editor_property("nanite_settings", ns)
    # its ends follow the hands and it sags: up to half a metre off its own place (it is scaled to the piece's length)
    reach = unreal.Vector(60, 60, 60)
    mesh.set_editor_property("positive_bounds_extension", reach)
    mesh.set_editor_property("negative_bounds_extension", reach)
    mesh.set_material(0, line_material())
    assets.save_loaded_asset(mesh)


def hands_world(meta, fig):
    """A hauler's hands' move round his stroke (sailors.json "hand": a0, a1, b1, a2, b2 in his frame, metres) in the world
    (Unreal cm), 15 floats."""
    fx, fy = fig["facing"]
    out = []
    for x, y, z in meta[fig["name"]]["hand"]:
        bx, by = fx * x - fy * y, fy * x + fx * y
        out += [bx * 100.0, -by * 100.0, z * 100.0]
    return out


def segment(actors, mesh, mat, a, b, radius, label, data=None):
    """A cylinder (the engine's: 1 m across, 1 m tall, centred) from a to b (Blender metres); data: its custom primitive
    data (M_SailorLine)."""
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
    for i, v in enumerate(data or []):
        c.set_default_custom_primitive_data_float(i, float(v))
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
    line_mat = unreal.load_asset(DEST + "/M_SailorLine") if assets.does_asset_exist(DEST + "/M_SailorLine") else rope
    wood = unreal.load_asset("/Game/Materials/MI_Wood")
    meta = json.load(open(os.path.join(SRC, "sailors.json")))
    piece = unreal.load_asset(DEST + "/SailorLine") if assets.does_asset_exist(DEST + "/SailorLine") else None
    for i, f in enumerate(plan["figures"]):
        mesh = unreal.load_asset(DEST + "/" + f["name"])
        x, y, z = f["at"]
        a = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, -f["yaw"]))
        a.set_actor_label("Sailor_%d_%s" % (i, f["name"]))
        c = a.get_component_by_class(unreal.StaticMeshComponent)
        c.set_static_mesh(mesh)
        c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
        # his working loop's time (M_Sailor: Phase, Period)
        c.set_default_custom_primitive_data_float(0, float(f.get("phase", 0.0)))
        c.set_default_custom_primitive_data_float(1, float(f.get("period", 3.0)))
    r = plan["rope_radius"]
    count = 0
    follow = plan.get("follow") or [[-1] * len(line) for line in plan["ropes"]]
    figs = plan["figures"]
    for k, line in enumerate(plan["ropes"]):
        # the hauled line (it has haulers) runs on; the belay's turns and the coils stay
        runs = any(h >= 0 for h in follow[k])
        for j, (p, q) in enumerate(zip(line, line[1:])):
            data = None
            if piece:
                ends = []
                for h in (follow[k][j], follow[k][j + 1]):
                    ok = h >= 0 and "hand" in meta.get(figs[h]["name"], {})
                    ends.append(([figs[h]["phase"], figs[h]["period"]], hands_world(meta, figs[h])) if ok else ([0.0, 0.0], [0.0] * 15))
                between = follow[k][j] >= 0 and follow[k][j + 1] >= 0
                data = ends[0][0] + ends[1][0] + ends[0][1] + ends[1][1] + [1.5 if between else 0.5, LINE_SPEED if runs else 0.0]
            count += segment(actors, piece or cylinder, line_mat if piece else rope, p, q, r, "SailorLine_%d_%d" % (k, j), data) is not None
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

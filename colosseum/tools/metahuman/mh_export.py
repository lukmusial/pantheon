"""MetaHuman presets out of the engine as body and face FBX with their textures, for the box figures (blender/box_figures.py)
and the crowd's faces. A commandlet in a scratch project (tools/metahuman/export.sh makes it); no rig and no cloud.

MH_JOB = a json file {"out": folder, "chars": [{"name": ..., "preset": ..., "constraints": {name: value}, "skin": {...}}]};
"constraints" (body measurements) and "skin" (skin settings) are optional. The presets used: tools/metahuman/presets.json.

Each preset is copied to /Game/P37/<name> of the scratch project, opened for editing and spawned; to <out>/<name>/ go
Face.fbx, Body.fbx, Face_basecolor/_normal/_cavity.png (drawn through a render target: the synthesised textures have no
source to export), the body's textures, and info.json (preset, measurements, skin, grooms).
Needs the MetaHumanCharacter plugin with its Optional content, and -AllowCommandletRendering. What it writes is Epic's
MetaHuman content (usable in Unreal projects only): it belongs in assets/emperor/mh, which is not in the repository.
"""
import json
import os

import unreal



def L(m):
    unreal.log_warning("[mh_export] " + str(m))


EAL = unreal.EditorAssetLibrary
sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
job = json.load(open(os.environ["MH_JOB"]))
unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/MetaHumanCharacter/Optional/Presets", "/Game"], True)

WORLD = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
BLIT = {}


def blit_material(kind):
    """an unlit material drawing a texture parameter: colour (sRGB target), normal (packed back to 0..1) or linear"""
    if kind in BLIT:
        return BLIT[kind]
    path = "/Game/P37/M_Blit_" + kind
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    m = AT.create_asset("M_Blit_" + kind, "/Game/P37", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    ts = MEL.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0)
    ts.set_editor_property("parameter_name", "Tex")
    st = {"color": unreal.MaterialSamplerType.SAMPLERTYPE_COLOR, "normal": unreal.MaterialSamplerType.SAMPLERTYPE_NORMAL,
          "linear": unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR, "gray": unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_GRAYSCALE,
          "masks": unreal.MaterialSamplerType.SAMPLERTYPE_MASKS}[kind]
    ts.set_editor_property("sampler_type", st)
    if kind == "normal":
        mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -400, 0)
        mul.set_editor_property("const_b", 0.5)
        add = MEL.create_material_expression(m, unreal.MaterialExpressionAdd, -200, 0)
        add.set_editor_property("const_b", 0.5)
        MEL.connect_material_expressions(ts, "RGB", mul, "A")
        MEL.connect_material_expressions(mul, "", add, "A")
        MEL.connect_material_property(add, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    else:
        MEL.connect_material_property(ts, "RGB", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m)
    BLIT[kind] = m
    return m


def blit(t, path, kind):
    w, h = t.blueprint_get_size_x(), t.blueprint_get_size_y()
    fmt = unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB if kind == "color" else unreal.TextureRenderTargetFormat.RTF_RGBA8
    rt = unreal.RenderingLibrary.create_render_target2d(WORLD, w, h, fmt)
    mi = unreal.MaterialLibrary.create_dynamic_material_instance(WORLD, blit_material(kind))
    mi.set_texture_parameter_value("Tex", t)
    unreal.RenderingLibrary.draw_material_to_render_target(WORLD, rt, mi)
    unreal.RenderingLibrary.export_render_target(WORLD, rt, os.path.dirname(path), os.path.basename(path))
    L("blit %s %dx%d %s -> %s" % (t.get_name(), w, h, kind, path))


def tex_kind(t):
    cs = t.get_editor_property("compression_settings")
    if cs == unreal.TextureCompressionSettings.TC_NORMALMAP:
        return "normal"
    if cs in (unreal.TextureCompressionSettings.TC_GRAYSCALE, unreal.TextureCompressionSettings.TC_ALPHA):
        return "gray"
    return "color" if t.get_editor_property("srgb") else "linear"


def export(obj, path):
    t = unreal.AssetExportTask()
    for k, v in (("object", obj), ("filename", path), ("automated", True), ("replace_identical", False), ("prompt", False)):
        t.set_editor_property(k, v)
    if path.endswith(".fbx"):
        t.set_editor_property("options", unreal.FbxExportOption())
    ok = unreal.Exporter.run_asset_export_task(t)
    L("export %s -> %s %s" % (obj.get_name(), path, ok))
    return ok

for ch in job["chars"]:
    out = os.path.join(job["out"], ch["name"])
    os.makedirs(out, exist_ok=True)
    dst = "/Game/P37/%s" % ch["name"]
    if EAL.does_asset_exist(dst):
        EAL.delete_asset(dst)
    unreal.load_asset("/MetaHumanCharacter/Optional/Presets/" + ch["preset"])
    c = EAL.duplicate_asset("/MetaHumanCharacter/Optional/Presets/" + ch["preset"], dst)
    sub.try_add_object_to_edit(c)
    if ch.get("constraints"):
        cons = sub.get_body_constraints(c, False)
        for k in cons:
            if k.name in ch["constraints"]:
                k.set_editor_property("target_measurement", float(ch["constraints"][k.name]))
                k.set_editor_property("is_active", True)
        sub.set_body_constraints(c, cons)
        sub.commit_body_state(c)
    ss = c.get_editor_property("skin_settings")
    if ch.get("skin"):
        sk = ss.get_editor_property("skin")
        for k, v in ch["skin"].items():
            sk.set_editor_property(k, v)
        ss.set_editor_property("skin", sk)
    sub.commit_skin_settings(c, ss)
    info = {"preset": ch["preset"], "constraints": {str(k.name): k.target_measurement for k in sub.get_body_constraints(c, False)},
            "skin": str(ss.get_editor_property("skin"))}
    a = sub.spawn_meta_human_actor(c, True)
    for comp in a.get_components_by_class(unreal.SkeletalMeshComponent):
        m = comp.get_skeletal_mesh_asset()
        if m:
            export(m, os.path.join(out, comp.get_name() + ".fbx"))
    for comp in a.get_components_by_class(unreal.GroomComponent):
        g = comp.get_editor_property("groom_asset")
        info.setdefault("grooms", {})[comp.get_name()] = g.get_path_name() if g else None
    for k, t in c.get_editor_property("synthesized_face_textures").items():
        kn = getattr(k, "name", str(k)).split(".")[-1].lower()
        L("face tex key %s %s" % (kn, t))
        if t and kn in ("basecolor", "normal", "cavity"):
            blit(t, os.path.join(out, "Face_%s.png" % kn), tex_kind(t))
    for k, p in c.get_editor_property("body_textures").items():
        kn = getattr(k, "name", str(k)).split(".")[-1].lower()
        t = unreal.load_asset(str(p).split("'")[1] if "'" in str(p) else str(p))
        L("body tex key %s %s" % (kn, t))
        if t and "underwear" not in kn:
            export(t, os.path.join(out, "%s.png" % kn))
    json.dump(info, open(os.path.join(out, "info.json"), "w"), indent=1)
    L("done %s" % ch["name"])
EAL.save_directory("/Game/P37")
L("all done")

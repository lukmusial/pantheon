"""The high-resolution MetaHuman textures (4k faces, 8k body) of characters that mh_export.py made in the scratch project.
A commandlet in that project (tools/metahuman/export.sh hires).

The high-resolution set must have been downloaded before, by hand: open the scratch project's /Game/P37/<name> in the
editor's MetaHuman Creator, signed in to an Epic account, and ask for it there. No script signs in or downloads.

MH_JOB = a json file {"out": folder, "chars": [{"name": ...}, ...]}. The textures load when a character is opened for
editing and finish as the loaders are pumped; they are drawn into render targets and saved to <out>/<name>/ as
Face_basecolor, Face_normal, Face_cavity, body_basecolor and body_normal.png. Only an sRGB target exports, so what is not a
colour is written raised to 2.2; hires_decode.py undoes it: run it on the folder afterwards, once.
Needs -AllowCommandletRendering and the MetaHumanCharacter plugin.
"""
import json
import os
import re
import time

import unreal

WANT = {"Face_basecolor", "Face_normal", "Face_cavity", "body_basecolor", "body_normal"}


def L(m):
    unreal.log_warning("[mh_hires] " + str(m))


sub = unreal.get_editor_subsystem(unreal.MetaHumanCharacterEditorSubsystem)
job = json.load(open(os.environ["MH_JOB"]))
WORLD = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()


def kind_of(t):
    cs = t.get_editor_property("compression_settings")
    if cs == unreal.TextureCompressionSettings.TC_NORMALMAP:
        return "normal"
    return "color" if t.get_editor_property("srgb") else "linear"


BLIT = {}
EAL, AT, MEL = unreal.EditorAssetLibrary, unreal.AssetToolsHelpers.get_asset_tools(), unreal.MaterialEditingLibrary


def blit_material(kind, vt, tex):
    """unlit, the texture to emissive; the sampler matching the texture (virtual textures need virtual samplers)"""
    key = (kind, vt)
    if key in BLIT:
        return BLIT[key]
    name = "M_Blit4_%s%s" % (kind, "_VT" if vt else "")
    if EAL.does_asset_exist("/Game/P37/" + name):
        EAL.delete_asset("/Game/P37/" + name)
    m = AT.create_asset(name, "/Game/P37", unreal.Material, unreal.MaterialFactoryNew())
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    ts = MEL.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0)
    ts.set_editor_property("parameter_name", "Tex")
    T = unreal.MaterialSamplerType
    st = {("color", False): T.SAMPLERTYPE_COLOR, ("normal", False): T.SAMPLERTYPE_NORMAL, ("linear", False): T.SAMPLERTYPE_LINEAR_COLOR,
          ("masks", False): T.SAMPLERTYPE_MASKS,
          ("color", True): T.SAMPLERTYPE_VIRTUAL_COLOR, ("normal", True): T.SAMPLERTYPE_VIRTUAL_NORMAL,
          ("linear", True): T.SAMPLERTYPE_VIRTUAL_LINEAR_COLOR, ("masks", True): T.SAMPLERTYPE_VIRTUAL_MASKS}[key]
    ts.set_editor_property("sampler_type", st)
    ts.set_editor_property("texture", tex)      # a default of the sampler's kind, or the material does not compile
    src = ts
    if kind == "normal":
        mul = MEL.create_material_expression(m, unreal.MaterialExpressionMultiply, -400, 0)
        mul.set_editor_property("const_b", 0.5)
        add = MEL.create_material_expression(m, unreal.MaterialExpressionAdd, -200, 0)
        add.set_editor_property("const_b", 0.5)
        MEL.connect_material_expressions(ts, "RGB", mul, "A")
        MEL.connect_material_expressions(mul, "", add, "A")
        src = add
    if kind != "color":
        # only the sRGB target exports: raw values raised to 2.2 here, undone after reading (decode, then ^ 1/2.2)
        pw = MEL.create_material_expression(m, unreal.MaterialExpressionPower, -100, 0)
        pw.set_editor_property("const_exponent", 2.2)
        MEL.connect_material_expressions(src, "RGB" if src is ts else "", pw, "Base")
        src = pw
    MEL.connect_material_property(src, "RGB" if src is ts else "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    MEL.recompile_material(m)
    BLIT[key] = m
    return m


def blit(t, path, kind):
    w, h = t.blueprint_get_size_x(), t.blueprint_get_size_y()
    vt = bool(t.get_editor_property("virtual_texture_streaming"))
    cs = t.get_editor_property("compression_settings")
    if cs == unreal.TextureCompressionSettings.TC_MASKS:
        kind = "masks"
    fmt = unreal.TextureRenderTargetFormat.RTF_RGBA8_SRGB
    rt = unreal.RenderingLibrary.create_render_target2d(WORLD, w, h, fmt)
    mi = unreal.MaterialLibrary.create_dynamic_material_instance(WORLD, blit_material(kind, vt, t))
    mi.set_texture_parameter_value("Tex", t)
    unreal.RenderingLibrary.draw_material_to_render_target(WORLD, rt, mi)
    unreal.RenderingLibrary.export_render_target(WORLD, rt, os.path.dirname(path), os.path.basename(path))
    L("blit %s %dx%d %s vt %s cs %s srgb %s -> %s" % (t.get_name(), w, h, kind, vt, cs, t.get_editor_property("srgb"), path))


for name in [c["name"] for c in job["chars"]]:
    c = unreal.load_asset("/Game/P37/" + name)
    L("%s: high resolution %s, edit %s" % (name, c.get_editor_property("has_high_resolution_textures"), sub.try_add_object_to_edit(c)))
    tx = {}
    for i in range(120):
        unreal.AutomationLibrary.finish_loading_before_screenshot()
        tx = {}
        for prop, pre in (("synthesized_face_textures", "Face_"), ("body_textures", "")):
            for k, t in c.get_editor_property(prop).items():
                kn = re.search(r"\.(\w+)", str(k)).group(1).lower()       # <EFaceTextureType.BASECOLOR: 0>
                if t and (pre + kn) in WANT:
                    tx[pre + kn] = t
        if tx and all(t.blueprint_get_size_x() > 1 for t in tx.values()):
            break
        time.sleep(0.5)
    out = os.path.join(job["out"], name)
    os.makedirs(out, exist_ok=True)
    for k, t in sorted(tx.items()):
        blit(t, os.path.join(out, k + ".png"), kind_of(t))
    sub.remove_object_to_edit(c)
L("all done")

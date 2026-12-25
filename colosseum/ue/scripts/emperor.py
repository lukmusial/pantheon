"""Hadrian at the games and two praetorians, in the imperial box (south, bay 60; blender/build_colosseum.py imperial_box).

    emperor_assets()        imports them into /Game/Emperor, /Game/Guards and /Game/Box20, and the textures more than one of
                            them wears into /Game/Figures/Textures ("emperor" in ue/build.sh)
    place_emperor(actors)   puts them in the past level (build_scene.state_map); the ruin has no one in the box

The figures are MetaHuman bodies dressed and fitted in Blender (the EmperorMH test project), exported to assets/emperor:
    hadrian/  SK_Hadrian.fbx: Hadrian at about 54, in tunic, purple toga with gold border and red shoes; its morph target
              ArmpitFix is a corrective for the raised right arm, driven by a curve of that name in each animation
              (<animation>_ArmpitFix.json: the weight per frame). A_Hadrian_Idle.fbx (24 s loop), A_Hadrian_Salute.fbx
              (6 s, from the idle's first pose and back to it). Hadrian_Hair, Hadrian_HairGrey.abc: his curls, dark and
              grey. SM_Throne.fbx: the gilded throne, lowered to his seat height, with its cushion.
    guards/   SK_GuardA, SK_GuardB.fbx with their 24 s idle loops; hair, helmet crests, brows and GuardB's beard as Alembic.
              blender/box_figures.py builds them from the exports kept in guards/src: the body made whole, tunic,
              mail, belt, skirt and sagum, and the iron helmet with its cheek pieces and crest.
    box20/    the editor's box (north, bay 20), facing the emperor's: SK_Editor (the giver of the games, in the guest
              chair), SK_Vestal (a Vestal Virgin in suffibulum, infula and vittae, on SM_VestalSeat) and SK_GuardC (a
              praetorian at the rail), each with its idle; blender/box_figures.py makes them from MetaHuman presets
              (Lorenzo, Vivian, Victor) on the emperor's and the guards' bodies and clothes.
    textures/ skin (aged for Hadrian), wool, leather, gold, mail and shield.
Hadrian's beard, moustache, brows and peach fuzz are grooms of the MetaHuman library (the MetaHumanCharacter plugin's
Optional content), used as shipped and bound to SK_Hadrian by UV transfer from the MetaHuman head each was made on;
only their materials are ours (dark brown with about a quarter grey). The C++ side: AColosseumFigure.
"""
import json
import os

import unreal

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "assets", "emperor")
EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()

EMP, GUARDS = "/Game/Emperor", "/Game/Guards"
# what figures of more than one folder wear, imported once (each folder had its own copy until 2026-12-24)
FIGURE_TEXTURES = "/Game/Figures/Textures"
SHARED_TEXTURES = ("Wool", "WoolWhite", "Leather", "Gold", "Mail", "Shield")     # T_<name>_*
SHARED_SKIN = ("T_Head_R",)
MH = "/MetaHumanCharacter"
LIB = MH + "/Optional/Grooms"
# MetaHuman library grooms per figure: kind folder, name, our material style ("hair", "brows" greying less, "fuzz").
# Hadrian's set is the user's pick from in-game samples (2026-12-22, option B): a full short curly beard with a full
# moustache, short tight curls, strand lashes. Every figure has the thin strand lashes; the heads' lash cards draw
# nothing (eyes_and_mouth), as they read as mascara at 1 m. The guards' beards are shorter, of the same curly family.
LASHES = ("Eyelashes", "Eyelashes_S_Thin", "brows")
LIB_GROOMS = {
    "Hadrian": (("Hair", "Hair_S_Coil", "hair"), ("Beards", "Beard_M_Curly", "hair"), ("Mustaches", "Mustache_S_Full", "hair"),
                ("Eyebrows", "Eyebrows_M_Full", "brows"), ("Peachfuzz", "Peachfuzz_M_Thin", "fuzz"), LASHES),
    "GuardA": (("Beards", "Beard_S_Curly", "hair"), ("Mustaches", "Mustache_S_Curly", "hair"), ("Eyebrows", "Eyebrows_M_Natural", "brows"), LASHES),
    "GuardB": (("Beards", "Beard_S_Curly", "hair"), ("Mustaches", "Mustache_S_Full", "hair"), ("Eyebrows", "Eyebrows_M_Full", "brows"), LASHES)}
# their colour: melanin, redness, grey (WhiteAmount); Hadrian, 54 in 130, mid-dark brown with salt-and-pepper grey
LIB_HAIR = {"Hadrian": (0.80, 0.28, 0.18), "GuardA": (0.78, 0.20, 0.0), "GuardB": (0.70, 0.30, 0.05)}
# Blender grooms: strand width at the root in cm (the Alembic widths are near zero)
WIDTH = {"Hair": 0.018, "HairGrey": 0.018, "Beard": 0.025, "Brows": 0.020, "Crest": 0.06}
# Blender metres: Hadrian sits on the throne in the box, 4.8 m above the arena, the guards stand behind him either side;
# all face the arena (north, +Y). Idle offsets in seconds keep the three from breathing together, and Hadrian's
# brings his idle back to its first frame at 37.5 s, where the film's salute starts (tools/film/flythrough.txt: raise)
FIGURES = (("Hadrian", EMP, (0.0, -26.655, 4.8), (), 10.5),
           ("GuardA", GUARDS, (1.0, -27.7, 4.8), ("Hair", "Crest"), 3.0),
           ("GuardB", GUARDS, (-1.0, -27.7, 4.8), ("Hair", "Crest"), 7.0))
YAW = 180.0
# the editor's box (north, bay 20): facing the arena (south, -Y), so turned the other way; the editor on the box's
# guest chair (build_colosseum's Throne_20, its seat 0.42 m over the box floor at 4.8 m; he sits 14 cm forward of its
# middle, box_figures.py EDITOR_AT, so its front edge is behind his knees), the Vestal on her own seat at his right, a
# guard behind at the rail's end. Library grooms per figure: kind folder, name, our style.
BOX20 = "/Game/Box20"
BOX20_YAW = 0.0
# The editor, a man of standing under Hadrian, wears the emperor's fashion: Hadrian's beard and moustache (option B);
# the guard, younger, a close-cropped one
BOX20_FIGURES = (("Editor", (0.0, 26.515, 4.818), 4.0, (("Hair", "Hair_S_RecedeMessy", "hair"), ("Beards", "Beard_M_Curly", "hair"),
                                                       ("Mustaches", "Mustache_S_Full", "hair"), ("Eyebrows", "Eyebrows_M_Full", "brows"), LASHES)),
                 ("Vestal", (-0.85, 26.655, 4.8), 13.0, (("Eyebrows", "Eyebrows_M_Fine", "brows"), LASHES)),
                 ("GuardC", (0.9, 27.7, 4.8), 9.0, (("Hair", "Hair_S_BuzzCut", "hair"), ("Beards", "Beard_M_Stubble", "hair"),
                                                   ("Mustaches", "Mustache_M_Stubble", "hair"), ("Eyebrows", "Eyebrows_M_Natural", "brows"), LASHES)))
# their hair: melanin, redness, grey (the editor a man in his forties, the guard younger, the Vestal's brows fair-brown)
BOX20_HAIR = {"Editor": (0.70, 0.25, 0.10), "Vestal": (0.55, 0.35, 0.0), "GuardC": (0.80, 0.20, 0.0)}
LODS = 4


def log(m):
    unreal.log_warning("[colosseum] emperor: " + m)


def console(*commands):
    for c in commands:
        unreal.SystemLibrary.execute_console_command(None, c)


def finish_compiling():
    """Bindings built while their meshes still compile come out empty, and a groom component drops a binding that does
    not match its groom: wait for both (DefaultEngine.ini also turns the asynchronous builds off in the editor)."""
    console("Editor.AsyncSkeletalMeshCompilationFinishAll", "Editor.AsyncGroomBindingCompilationFinishAll")


# ---------------------------------------------------------------- imports

def run_import(src, dest, name, options=None):
    t = unreal.AssetImportTask()
    for k, v in (("filename", src), ("destination_path", dest), ("destination_name", name), ("automated", True),
                 ("replace_existing", True), ("save", True)):
        t.set_editor_property(k, v)
    if options:
        t.set_editor_property("options", options)
    AT.import_asset_tasks([t])
    got = [unreal.load_asset(p) for p in t.get_editor_property("imported_object_paths")]
    if not got:
        raise RuntimeError("not imported: " + src)
    return got


def fbx_options(kind, skeleton=None, morphs=False):
    o = unreal.FbxImportUI()
    for k, v in (("import_materials", False), ("import_textures", False), ("create_physics_asset", False)):
        o.set_editor_property(k, v)
    if kind == "skeletal":
        for k, v in (("import_mesh", True), ("import_as_skeletal", True), ("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH),
                     ("import_animations", False)):
            o.set_editor_property(k, v)
        d = o.get_editor_property("skeletal_mesh_import_data")
        for k, v in (("import_morph_targets", morphs), ("convert_scene", True), ("use_t0_as_ref_pose", False),
                     ("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)):
            d.set_editor_property(k, v)
    elif kind == "animation":
        for k, v in (("import_mesh", False), ("import_animations", True), ("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION),
                     ("skeleton", skeleton)):
            o.set_editor_property(k, v)
        a = o.get_editor_property("anim_sequence_import_data")
        for k, v in (("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME), ("convert_scene", True),
                     ("remove_redundant_keys", False)):
            a.set_editor_property(k, v)
    else:
        for k, v in (("import_mesh", True), ("import_as_skeletal", False), ("mesh_type_to_import", unreal.FBXImportType.FBXIT_STATIC_MESH)):
            o.set_editor_property(k, v)
        s = o.get_editor_property("static_mesh_import_data")
        s.set_editor_property("combine_meshes", True)
        s.set_editor_property("convert_scene", True)
    return o


_imported = {}      # the shared textures this build has made: name -> (texture, kind)


def is_shared(name):
    return name in SHARED_SKIN or name.split("_")[1] in SHARED_TEXTURES


def texture(name, dest, kind="color"):
    """a file of assets/emperor/textures, in dest, or in FIGURE_TEXTURES if figures share it (imported once a build)"""
    if is_shared(name):
        dest = FIGURE_TEXTURES
        if name in _imported:
            tex, was = _imported[name]
            if was != kind:
                raise RuntimeError("%s: imported as %s, asked for as %s" % (name, was, kind))
            return tex
    path = os.path.join(SRC, "textures", name + (".png" if os.path.exists(os.path.join(SRC, "textures", name + ".png")) else ".jpg"))
    tex = run_import(path, dest, name)[0]
    if kind == "normal":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
    elif kind == "linear":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    EAL.save_loaded_asset(tex)
    if is_shared(name):
        _imported[name] = (tex, kind)
    return tex


def trio(name, dest):
    """colour, normal and roughness of a tiling cloth or metal texture"""
    return texture("T_%s_C" % name, dest), texture("T_%s_N" % name, dest, "normal"), texture("T_%s_R" % name, dest, "linear")


def skeletal(folder, name, dest, morphs=False):
    sk = [a for a in run_import(os.path.join(SRC, folder, "SK_%s.fbx" % name), dest, "SK_" + name, fbx_options("skeletal", morphs=morphs))
          if isinstance(a, unreal.SkeletalMesh)][0]
    EAL.save_loaded_asset(sk.get_editor_property("skeleton"), False)
    # levels of detail, by the engine's reduction: 130 000 to 170 000 vertices each, skinned on the GPU with tangents
    # recomputed and updated in the ray-tracing scene every frame, cost a few milliseconds even across the arena.
    # Before the grooms are bound: a binding is built for each level of the mesh.
    if not unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem).regenerate_lod(sk, LODS, False, False):
        raise RuntimeError("no levels of detail for " + name)
    EAL.save_loaded_asset(sk)
    return sk


def animation(folder, name, dest, skeleton):
    anim = [a for a in run_import(os.path.join(SRC, folder, "A_%s.fbx" % name), dest, "A_" + name, fbx_options("animation", skeleton))
            if isinstance(a, unreal.AnimSequence)][0]
    # the armpit corrective's weight, a key per frame, as a curve named after the morph target it drives
    cj = os.path.join(SRC, folder, name + "_ArmpitFix.json")
    if os.path.exists(cj):
        cd = json.load(open(cj))
        lib, curve, values = unreal.AnimationLibrary, cd["curve"], cd["values"]
        if lib.does_curve_exist(anim, curve, unreal.RawCurveTrackTypes.RCT_FLOAT):
            lib.remove_curve(anim, curve)
        lib.add_curve(anim, curve, unreal.RawCurveTrackTypes.RCT_FLOAT, False)
        lib.add_float_curve_keys(anim, curve, [i / float(cd["fps"]) for i in range(len(values))], values)
    EAL.save_loaded_asset(anim, False)
    log("%s: %.1f s" % (anim.get_name(), anim.get_play_length()))
    return anim


def groom(folder, name, dest):
    o = unreal.GroomImportOptions()
    cs = o.get_editor_property("conversion_settings")
    cs.set_editor_property("rotation", unreal.Vector(90, 0, 0))     # Blender's Alembic: Y up, and X mirrored
    cs.set_editor_property("scale", unreal.Vector(1, -1, 1))
    o.set_editor_property("conversion_settings", cs)
    g = [a for a in run_import(os.path.join(SRC, folder, name + ".abc"), dest, "GR_" + name, o) if isinstance(a, unreal.GroomAsset)][0]
    EAL.save_loaded_asset(g)
    return g


def bind(path, groom_asset, mesh, source=None):
    """A groom binding, built at once and checked: a binding saved with no groups leaves the strands where the groom
    was authored, floating off the head."""
    finish_compiling()
    console("Editor.AsyncGroomBindingCompilation 0")
    if source:
        b = unreal.GroomLibrary.create_new_groom_binding_asset_with_path(path, groom_asset, mesh, 100, source, 0)
    else:
        b = unreal.GroomLibrary.create_new_groom_binding_asset_with_path(path, groom_asset, mesh, 100)
    finish_compiling()
    if b and not b.get_editor_property("group_infos"):
        b.set_editor_property("matching_section", 0)     # an edit rebuilds it
        finish_compiling()
    if not b or not b.get_editor_property("group_infos"):
        raise RuntimeError("groom binding empty: " + path)
    EAL.save_loaded_asset(b)
    return b


# ---------------------------------------------------------------- materials

def new_asset(path, cls, factory):
    pkg, name = path.rsplit("/", 1)
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    return AT.create_asset(name, pkg, cls, factory)


class Graph:
    """a material under construction"""

    def __init__(self, path):
        self.m = new_asset(path, unreal.Material, unreal.MaterialFactoryNew())

    def node(self, cls, x, y, **props):
        e = MEL.create_material_expression(self.m, cls, x, y)
        for k, v in props.items():
            e.set_editor_property(k, v)
        return e

    def tex(self, name, tex, x, y, uv=None):
        cs = tex.get_editor_property("compression_settings")
        st = unreal.MaterialSamplerType
        sampler = (st.SAMPLERTYPE_NORMAL if cs == unreal.TextureCompressionSettings.TC_NORMALMAP else
                   st.SAMPLERTYPE_MASKS if cs == unreal.TextureCompressionSettings.TC_MASKS else
                   st.SAMPLERTYPE_COLOR if tex.get_editor_property("srgb") else st.SAMPLERTYPE_LINEAR_COLOR)
        e = self.node(unreal.MaterialExpressionTextureSampleParameter2D, x, y, parameter_name=name, texture=tex, sampler_type=sampler)
        if uv is not None:
            self.link(uv, "", e, "UVs")
        return e

    def scalar(self, name, v, x, y):
        return self.node(unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=v)

    def vector(self, name, v, x, y):
        return self.node(unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=unreal.LinearColor(*v))

    def const(self, v, x, y):
        return self.node(unreal.MaterialExpressionConstant, x, y, r=v)

    def op(self, cls, a, b, x, y, ao="", bo=""):
        e = self.node(cls, x, y)
        self.link(a, ao, e, "A")
        self.link(b, bo, e, "B")
        return e

    def lerp(self, a, b, alpha, x, y, ao="", bo=""):
        e = self.node(unreal.MaterialExpressionLinearInterpolate, x, y)
        self.link(a, ao, e, "A")
        self.link(b, bo, e, "B")
        self.link(alpha, "", e, "Alpha")
        return e

    def mask(self, src, channel, x, y):
        e = self.node(unreal.MaterialExpressionComponentMask, x, y, r=channel == "r", g=channel == "g")
        self.link(src, "", e, "")
        return e

    def step(self, a, b, x, y, below=1.0, above=0.0):
        """below if a < b (or equal), above otherwise"""
        e = self.node(unreal.MaterialExpressionIf, x, y)
        self.link(a, "", e, "A")
        self.link(b, "", e, "B")
        for pin, v in (("A < B", below), ("A == B", below), ("A > B", above)):
            self.link(self.const(v, x - 150, y + 80), "", e, pin)
        return e

    def link(self, a, ao, b, bi):
        MEL.connect_material_expressions(a, ao, b, bi)

    def out(self, e, o, prop):
        MEL.connect_material_property(e, o, getattr(unreal.MaterialProperty, "MP_" + prop))

    def done(self):
        self.m.set_editor_property("used_with_skeletal_mesh", True)
        MEL.recompile_material(self.m)
        EAL.save_loaded_asset(self.m)
        return self.m


def skin(path, bc, nrm, rough):
    g = Graph(path)
    g.m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
    g.out(g.op(unreal.MaterialExpressionMultiply, g.tex("BaseColor", bc, -600, -200), g.vector("Tint", (1, 1, 1, 1), -600, -420), -300, -250, ao="RGB"),
          "", "BASE_COLOR")
    g.out(g.tex("Normal", nrm, -600, 50), "RGB", "NORMAL")
    g.out(g.op(unreal.MaterialExpressionMultiply, g.tex("Roughness", rough, -600, 300), g.scalar("RoughnessScale", 1.0, -600, 520), -300, 330, ao="R"),
          "", "ROUGHNESS")
    g.out(g.scalar("Specular", 0.45, -300, 500), "", "SPECULAR")
    return g.done()


def cloth(path, col, nrm, rough, tint, tiling=5.0, raw=False, metal=0.0, metal_mask=None, opacity=None, two_sided=False, rough_scale=1.0,
          clavi=None, border=None):
    """A tiling texture in metric UVs: colour = tint x texture luminance x 2 (or tint x texture colour, raw).
    clavi = (centre, half width, tint): the tunic's two purple stripes, from UV1 = the rest position's (x, z).
    border = (colour, mask, normal, width): the toga's gold border, where UV1's v (from the cloth's edge) < width."""
    g = Graph(path)
    if two_sided:
        g.m.set_editor_property("two_sided", True)
    mul = unreal.MaterialExpressionMultiply
    uv = g.op(mul, g.node(unreal.MaterialExpressionTextureCoordinate, -1400, 0), g.scalar("Tiling", tiling, -1400, 150), -1200, 50)
    c = g.tex("Color", col, -1000, -300, uv)
    desat = g.node(unreal.MaterialExpressionDesaturation, -750, -300)
    g.link(c, "RGB", desat, "")
    lum = g.op(mul, desat, g.scalar("LumGain", 2.0, -750, -150), -550, -300)
    base = g.op(mul, c if raw else lum, g.vector("Tint", tint, -750, -450), -350, -350, ao="RGB" if raw else "")
    n, n_out = g.tex("Normal", nrm, -1000, 100, uv), "RGB"
    rm = g.op(mul, g.tex("Roughness", rough, -1000, 400, uv), g.scalar("RoughnessScale", rough_scale, -750, 550), -550, 420, ao="R")
    met = g.scalar("Metallic", metal, -550, 600)
    if metal_mask is not None:
        met = g.op(mul, g.tex("MetalMask", metal_mask, -1000, 700, uv), met, -350, 650, ao="R")
    if clavi is not None:
        uv1 = g.node(unreal.MaterialExpressionTextureCoordinate, -1600, 1500, coordinate_index=1)
        ax = g.node(unreal.MaterialExpressionAbs, -1300, 1500)
        g.link(g.mask(uv1, "r", -1450, 1500), "", ax, "")
        d = g.node(unreal.MaterialExpressionAbs, -1000, 1500)
        g.link(g.op(unreal.MaterialExpressionSubtract, ax, g.scalar("ClaviCentre", clavi[0], -1300, 1600), -1150, 1500), "", d, "")
        inside = g.step(d, g.scalar("ClaviHalfWidth", clavi[1], -1000, 1600), -850, 1500)
        stripe = g.op(mul, lum, g.vector("ClaviTint", clavi[2], -850, 1650), -700, 1650)
        base = g.lerp(base, stripe, inside, -250, -500)
    if border is not None:
        bcol, bmask, bnrm, width = border
        bw = g.scalar("BorderWidth", width, -1400, 800)
        uvr = g.node(unreal.MaterialExpressionTextureCoordinate, -1900, 900, coordinate_index=1)
        flip = g.node(unreal.MaterialExpressionOneMinus, -1650, 950)     # the FBX import flips v: (u, 1 - v)
        g.link(g.mask(uvr, "g", -1750, 950), "", flip, "")
        buv = g.op(unreal.MaterialExpressionAppendVector, g.mask(uvr, "r", -1750, 850), flip, -1550, 900)
        inside = g.step(g.mask(buv, "g", -1200, 700), bw, -900, 750)
        puv = g.op(unreal.MaterialExpressionDivide, buv, bw, -1100, 1100)    # the pattern: (u, v) / width
        base = g.lerp(base, g.tex("BorderTex", bcol, -900, 1050, puv), inside, -200, -300, bo="RGB")
        rm = g.lerp(rm, g.scalar("BorderRoughness", 0.38, -550, 900), inside, -200, 420)
        gm = g.op(mul, g.tex("BorderMask", bmask, -900, 1250, puv), g.scalar("BorderMetallic", 0.75, -550, 1000), -400, 1050, ao="R")
        met = g.lerp(met, gm, inside, -200, 600)
        n, n_out = g.lerp(n, g.tex("BorderNormal", bnrm, -900, 1400, puv), inside, -200, 200, ao="RGB", bo="RGB"), ""
    g.out(base, "", "BASE_COLOR")
    g.out(n, n_out, "NORMAL")
    g.out(rm, "", "ROUGHNESS")
    g.out(met, "", "METALLIC")
    if opacity is not None:
        g.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        g.out(g.tex("Opacity", opacity, -1000, 1300, uv), "R", "OPACITY_MASK")
    return g.done()


def plain(path, color, rough=0.5, metal=0.0, spec=0.5):
    g = Graph(path)
    for prop, e in (("BASE_COLOR", g.vector("Color", color, -400, 0)), ("ROUGHNESS", g.scalar("Roughness", rough, -400, 200)),
                    ("METALLIC", g.scalar("Metallic", metal, -400, 300)), ("SPECULAR", g.scalar("Specular", spec, -400, 400))):
        g.out(e, "", prop)
    return g.done()


def strands(path, color, rough=0.5, scatter=0.3):
    """the Hair shading model with a plain colour: the guards' crests, horsehair dyed red (melanin makes no crimson)"""
    g = Graph(path)
    g.m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_HAIR)
    g.m.set_editor_property("used_with_hair_strands", True)
    for prop, e in (("BASE_COLOR", g.vector("Color", color, -400, 0)), ("ROUGHNESS", g.scalar("Roughness", rough, -400, 200)),
                    ("METALLIC", g.scalar("Scatter", scatter, -400, 300)), ("SPECULAR", g.scalar("Specular", 0.4, -400, 400))):
        g.out(e, "", prop)      # in the Hair model the Metallic pin is Scatter
    MEL.recompile_material(g.m)
    EAL.save_loaded_asset(g.m)
    return g.m


def instance(path, parent, scalars):
    mi = new_asset(path, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, unreal.load_asset(parent))
    for k, v in scalars.items():
        MEL.set_material_instance_scalar_parameter_value(mi, k, v)
    MEL.update_material_instance(mi)
    EAL.save_loaded_asset(mi)
    return mi


def hair_instance(path, melanin, redness, grey, rough=0.35):
    """MetaHuman's strand material, by melanin, redness and the share of grey strands"""
    return instance(path, MH + "/Lookdev_UHM/Hair/Materials/M_hair_unified", {"Melanin": melanin, "Redness": redness, "Gray Hair Amount": grey,
                                                                              "Roughness Min": rough - 0.05, "Roughness Max": rough + 0.1})


def assign(mesh, slots):
    """materials by slot name (or its start: Blender adds .001 to repeated names)"""
    mats = []
    for sm in mesh.get_editor_property("materials"):
        n = str(sm.get_editor_property("material_slot_name"))
        mi = slots.get(n) or next((v for k, v in slots.items() if n.startswith(k)), None)
        if mi is None:
            raise RuntimeError("no material for slot %s of %s" % (n, mesh.get_name()))
        sm.set_editor_property("material_interface", mi)
        mats.append(sm)
    mesh.set_editor_property("materials", mats)
    EAL.save_loaded_asset(mesh)


def no_lash_cards(path):
    """a material that draws nothing, for the heads' lash cards: the library's strand lashes (LASHES) in their place"""
    if EAL.does_asset_exist(path):
        return unreal.load_asset(path)
    m = plain(path, (0, 0, 0, 1))
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    MEL.connect_material_property(MEL.create_material_expression(m, unreal.MaterialExpressionConstant, -300, 600), "",
                                  unreal.MaterialProperty.MP_OPACITY_MASK)
    MEL.recompile_material(m)
    EAL.save_loaded_asset(m)
    return m


def eyes_and_mouth(cartilage):
    """MetaHuman's eye, tear film and teeth materials (MetaHumanCharacter plugin), our cartilage for the rest, and no
    lash cards"""
    L = MH + "/Lookdev_UHM/"
    eye = unreal.load_asset(L + "Eye/Materials/MI_eye_eyeball_unified_MH_preset_left")
    fluid = unreal.load_asset(L + "Eye/Materials/MI_eye_lacrimal_fluid_unified")
    return {"Teeth": unreal.load_asset(L + "Teeth/Materials/MI_teeth_unified_MH_preset"), "Saliva": fluid, "EyeLeft": eye, "EyeRight": eye,
            "EyeShell": unreal.load_asset(L + "Eye/Materials/MI_eye_occlusion_unified"), "EyeEdge": fluid,
            "Eyelashes": no_lash_cards(cartilage.get_path_name().split(".")[0].rsplit("/", 1)[0] + "/M_NoLashCards"), "Cartilage": cartilage}


# ---------------------------------------------------------------- the figures

def hadrian():
    T, M = EMP + "/Textures", EMP + "/Materials"
    head_r = texture("T_Head_R", T, "linear")
    flat = unreal.load_asset("/Engine/EngineMaterials/FlatNormal")
    white = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    wool, white_wool, leather, gold = trio("Wool", T), trio("WoolWhite", T), trio("Leather", T), trio("Gold", T)
    slots = {"Skin_Head": skin(M + "/M_Hadrian_SkinHead", texture("T_Hadrian_Head_BC", T), texture("T_Hadrian_Head_N", T, "normal"), head_r),
             "Skin_Body": skin(M + "/M_Hadrian_SkinBody", texture("T_Hadrian_Body_BC", T), flat, white),
             # unbleached wool with the senator's two purple stripes; the toga Tyrian purple with a gold border
             "Tunic": cloth(M + "/M_Hadrian_Tunic", *white_wool, (0.716, 0.638, 0.509, 1), tiling=6.0, clavi=(0.095, 0.022, (0.045, 0.004, 0.022, 1))),
             "Toga": cloth(M + "/M_Hadrian_Toga", *wool, (0.058, 0.005, 0.030, 1), tiling=5.0, two_sided=True,
                           border=(texture("T_BorderGold_C", T), texture("T_BorderGold_M", T, "linear"), texture("T_BorderGold_N", T, "normal"), 0.09)),
             "Shoes": cloth(M + "/M_Hadrian_Shoes", *leather, (0.32, 0.03, 0.02, 1), tiling=8.0),
             # build_scene's Gilded: ambientCG Metal048C x (1.0, 0.80, 0.42), metallic 0.9, roughness 0.38
             "Gold": cloth(M + "/M_Gold", gold[0], gold[1], white, (1.0, 0.80, 0.42, 1), tiling=1.6, metal=0.9, raw=True, rough_scale=0.38)}
    slots.update(eyes_and_mouth(plain(M + "/M_Cartilage", (0.55, 0.25, 0.22, 1), rough=0.3)))
    # the face first in the FBX, so Skin_Head is material 0, as on the MetaHuman heads the library grooms are bound from
    sk = skeletal("hadrian", "Hadrian", EMP, morphs=True)
    assign(sk, slots)
    first = str(sk.get_editor_property("materials")[0].get_editor_property("material_slot_name"))
    if first != "Skin_Head":
        raise RuntimeError("SK_Hadrian: material 0 is %s, not Skin_Head" % first)
    skeleton = sk.get_editor_property("skeleton")
    for a in ("Hadrian_Idle", "Hadrian_Salute"):
        animation("hadrian", a, EMP + "/Animations", skeleton)
    throne = [a for a in run_import(os.path.join(SRC, "hadrian", "SM_Throne.fbx"), EMP, "SM_Throne", fbx_options("static"))
              if isinstance(a, unreal.StaticMesh)][0]
    cushion = cloth(M + "/M_ThroneCushion", *wool, (0.10, 0.012, 0.03, 1), tiling=5.0)
    for i, sm in enumerate(throne.get_editor_property("static_materials")):
        throne.set_material(i, cushion if "Cushion" in str(sm.get_editor_property("material_slot_name")) else slots["Gold"])
    EAL.save_loaded_asset(throne)
    library(sk, EMP, "Hadrian", LIB_GROOMS["Hadrian"], LIB_HAIR["Hadrian"])


def guards():
    T, M = GUARDS + "/Textures", GUARDS + "/Materials"
    head_n, head_r = texture("T_Head_N", T, "normal"), texture("T_Head_R", T, "linear")
    flat = unreal.load_asset("/Engine/EngineMaterials/FlatNormal")
    white = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    wool, leather, gold, mail = trio("Wool", T), trio("Leather", T), trio("Gold", T), trio("Mail", T)
    shared = {"Tunic": cloth(M + "/M_Guard_Tunic", *wool, (0.42, 0.035, 0.03, 1), tiling=5.0),
              "Cloak": cloth(M + "/M_Guard_Cloak", *wool, (0.30, 0.025, 0.025, 1), tiling=4.0, two_sided=True),
              "Mail": cloth(M + "/M_Guard_Mail", *mail, (0.62, 0.60, 0.57, 1), tiling=12.0, metal=1.0, metal_mask=texture("T_Mail_M", T, "linear"),
                            opacity=texture("T_Mail_O", T, "linear"), raw=True),
              "Leather": cloth(M + "/M_Guard_Leather", *leather, (0.20, 0.10, 0.05, 1), tiling=8.0),
              "Shoes": cloth(M + "/M_Guard_Shoes", *leather, (0.22, 0.12, 0.06, 1), tiling=8.0),
              "Bronze": cloth(M + "/M_Guard_Bronze", *gold, (0.62, 0.40, 0.20, 1), tiling=4.0, metal=1.0),
              "Spear": cloth(M + "/M_Guard_SpearShaft", *leather, (0.30, 0.20, 0.11, 1), tiling=3.0),
              "SpearTip": plain(M + "/M_Guard_SpearTip", (0.56, 0.57, 0.58, 1), rough=0.32, metal=1.0),     # forged iron, polished
              "Iron": plain(M + "/M_Guard_Iron", (0.50, 0.50, 0.51, 1), rough=0.36, metal=1.0),          # the helmet, iron
              "Shield": cloth(M + "/M_Guard_Shield", texture("T_Shield_C", T), flat, white, (1, 1, 1, 1), tiling=1.0, metal=1.0,
                              metal_mask=texture("T_Shield_M", T, "linear"), raw=True)}
    shared.update(eyes_and_mouth(plain(M + "/M_Guard_Cartilage", (0.55, 0.25, 0.22, 1), rough=0.3)))
    crest = strands(M + "/M_Guard_Crest", (0.30, 0.012, 0.010, 1))
    for name, melanin, redness, grey in (("GuardA", 0.78, 0.20, 0.0), ("GuardB", 0.70, 0.30, 0.05)):
        slots = dict(shared, Skin_Head=skin("%s/M_%s_SkinHead" % (M, name), texture("T_%s_Head_BC" % name, T), head_n, head_r),
                     Skin_Body=skin("%s/M_%s_SkinBody" % (M, name), texture("T_%s_Body_BC" % name, T), flat, white))
        sk = skeletal("guards", name, GUARDS)
        assign(sk, slots)
        first = str(sk.get_editor_property("materials")[0].get_editor_property("material_slot_name"))
        if first != "Skin_Head":
            raise RuntimeError("SK_%s: material 0 is %s, not Skin_Head" % (name, first))
        animation("guards", name + "_Idle", GUARDS + "/Animations", sk.get_editor_property("skeleton"))
        hair = hair_instance("%s/MI_%s_Hair" % (M, name), melanin, redness, grey)
        for g in next(f[3] for f in FIGURES if f[0] == name):
            ga = groom("guards", "%s_%s" % (name, g), GUARDS + "/Grooms")
            set_groom_material(ga, crest if g == "Crest" else hair)
            bind("%s/Grooms/GB_%s_%s" % (GUARDS, name, g), ga, sk)
        library(sk, GUARDS, name, LIB_GROOMS[name], LIB_HAIR[name])


def library(sk, folder, fig, lib, colour):
    """a figure's library grooms bound to its mesh, and our instances of the library's hair materials in its colour"""
    M = folder + "/Materials"
    mel, red, grey = colour
    for st, vals in (("hair", dict(hairMelanin=mel, hairRedness=red, WhiteAmount=grey)),
                     ("brows", dict(hairMelanin=mel, hairRedness=red, WhiteAmount=grey * 0.45))):
        for parent in ("MI_Hair", "MI_Facial_Hair", "MI_Hair_Cards", "MI_Hair_Helmet"):
            instance("%s/MI_%s_Lib_%s_%s" % (M, fig, st, parent[3:]), MH + "/Materials/" + parent, vals)
    instance("%s/MI_%s_Lib_PeachFuzz" % (M, fig), MH + "/Materials/MI_PeachFuzz", dict(FrontMelanin=0.6, EdgeMelanin=0.6))
    for kind, n, st in lib:
        bind_library(sk, folder + "/Grooms", fig, kind, n)


def bind_library(sk, dest, fig, kind, name):
    """a library groom bound to one of our MetaHuman-faced meshes, by UV transfer from the head it was made on"""
    ga = unreal.load_asset("%s/GroomAssets/%s/%s/%s" % (LIB, kind, name, name))
    shipped = unreal.load_asset("%s/Bindings/%s/%s_Binding" % (LIB, kind, name))
    source = shipped.get_editor_property("source_skeletal_mesh") if shipped else None
    if not ga or not source:
        raise RuntimeError("MetaHuman library groom missing: %s (MetaHumanCharacter plugin, Optional content)" % name)
    unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem).get_num_verts(source, 0)     # loads it fully
    b = bind("%s/GB_%s_%s" % (dest, fig, name), ga, sk, source)
    log("%s: %s bound from %s, %d groups" % (fig, name, source.get_name(), len(b.get_editor_property("group_infos"))))
    return b


def box20():
    """the editor, the Vestal and a guard in the editor's box (BOX20_FIGURES)"""
    T, M, G, A = BOX20 + "/Textures", BOX20 + "/Materials", BOX20 + "/Grooms", BOX20 + "/Animations"
    head_r = texture("T_Head_R", T, "linear")
    flat = unreal.load_asset("/Engine/EngineMaterials/FlatNormal")
    white = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    wool, white_wool, leather, gold, mail = trio("Wool", T), trio("WoolWhite", T), trio("Leather", T), trio("Gold", T), trio("Mail", T)
    cart = plain(M + "/M_Box20_Cartilage", (0.55, 0.25, 0.22, 1), rough=0.3)
    common = eyes_and_mouth(cart)
    # the editor: a senator's tunic with the broad stripe and the magistrate's toga praetexta, white wool with a purple
    # border (UV1 from the cloth's edge, as Hadrian's gold one); black senatorial shoes
    purple = texture("T_BorderPurple_C", T)
    no_metal = texture("T_BorderPurple_M", T, "linear")
    editor = {"Tunic": cloth(M + "/M_Editor_Tunic", *white_wool, (0.716, 0.638, 0.509, 1), tiling=6.0, clavi=(0.095, 0.022, (0.13, 0.012, 0.05, 1)), two_sided=True),
              "Toga": cloth(M + "/M_Editor_Toga", *white_wool, (0.80, 0.76, 0.66, 1), tiling=5.0, two_sided=True,
                            border=(purple, no_metal, white_wool[1], 0.07)),
              "Shoes": cloth(M + "/M_Editor_Shoes", *leather, (0.05, 0.04, 0.035, 1), tiling=8.0)}
    # the Vestal: white wool stola and palla, the white veil, the fillet's red and white wool; light shoes
    vestal = {"Tunic": cloth(M + "/M_Vestal_Stola", *white_wool, (0.80, 0.77, 0.70, 1), tiling=6.0, two_sided=True),
              "Toga": cloth(M + "/M_Vestal_Palla", *white_wool, (0.82, 0.79, 0.72, 1), tiling=5.0, two_sided=True),
              "Veil": cloth(M + "/M_Vestal_Veil", *white_wool, (0.86, 0.84, 0.78, 1), tiling=7.0, two_sided=True),
              "InfulaWhite": cloth(M + "/M_Vestal_InfulaWhite", *white_wool, (0.85, 0.83, 0.76, 1), tiling=14.0),
              "InfulaRed": cloth(M + "/M_Vestal_InfulaRed", *wool, (0.45, 0.04, 0.03, 1), tiling=14.0),
              "Shoes": cloth(M + "/M_Vestal_Shoes", *leather, (0.45, 0.33, 0.22, 1), tiling=8.0)}
    # the guard: the emperor's guards' kit
    guard = {"Tunic": cloth(M + "/M_GuardC_Tunic", *wool, (0.42, 0.035, 0.03, 1), tiling=5.0),
             "Cloak": cloth(M + "/M_GuardC_Cloak", *wool, (0.30, 0.025, 0.025, 1), tiling=4.0, two_sided=True),
             "Mail": cloth(M + "/M_GuardC_Mail", *mail, (0.62, 0.60, 0.57, 1), tiling=12.0, metal=1.0, metal_mask=texture("T_Mail_M", T, "linear"),
                           opacity=texture("T_Mail_O", T, "linear"), raw=True),
             "Leather": cloth(M + "/M_GuardC_Leather", *leather, (0.20, 0.10, 0.05, 1), tiling=8.0),
             "Shoes": cloth(M + "/M_GuardC_Shoes", *leather, (0.22, 0.12, 0.06, 1), tiling=8.0),
             "Bronze": cloth(M + "/M_GuardC_Bronze", *gold, (0.62, 0.40, 0.20, 1), tiling=4.0, metal=1.0),
             "Spear": cloth(M + "/M_GuardC_SpearShaft", *leather, (0.30, 0.20, 0.11, 1), tiling=3.0),
             "SpearTip": plain(M + "/M_GuardC_SpearTip", (0.56, 0.57, 0.58, 1), rough=0.32, metal=1.0),
             "Iron": plain(M + "/M_GuardC_Iron", (0.50, 0.50, 0.51, 1), rough=0.36, metal=1.0),
             "Shield": cloth(M + "/M_GuardC_Shield", texture("T_Shield_C", T), flat, white, (1, 1, 1, 1), tiling=1.0, metal=1.0,
                             metal_mask=texture("T_Shield_M", T, "linear"), raw=True)}
    clothes = {"Editor": editor, "Vestal": vestal, "GuardC": guard}
    crest = strands(M + "/M_GuardC_Crest", (0.30, 0.012, 0.010, 1))
    for name, _, _, lib in BOX20_FIGURES:
        slots = dict(common, **clothes[name])
        slots["Skin_Head"] = skin("%s/M_%s_SkinHead" % (M, name), texture("T_%s_Head_BC" % name, T), texture("T_%s_Head_N" % name, T, "normal"), head_r)
        slots["Skin_Body"] = skin("%s/M_%s_SkinBody" % (M, name), texture("T_%s_Body_BC" % name, T), flat, white)
        sk = skeletal("box20", name, BOX20)
        assign(sk, slots)
        first = str(sk.get_editor_property("materials")[0].get_editor_property("material_slot_name"))
        if first != "Skin_Head":
            raise RuntimeError("SK_%s: material 0 is %s, not Skin_Head" % (name, first))
        animation("box20", name + "_Idle", A, sk.get_editor_property("skeleton"))
        if name == "GuardC":
            ga = groom("box20", "GuardC_Crest", G)
            set_groom_material(ga, crest)
            bind(G + "/GB_GuardC_Crest", ga, sk)
        library(sk, BOX20, name, lib, BOX20_HAIR[name])
        if name == "Vestal":
            # her own hair where the veil and the fillet leave it showing (box_figures.py vestal_hair), in the
            # library's hair material at her brows' colour
            ga = groom("box20", "Vestal_Hair", G)
            set_groom_material(ga, unreal.load_asset(M + "/MI_Vestal_Lib_hair_Hair"))
            bind(G + "/GB_Vestal_Hair", ga, sk)
    seat = [a for a in run_import(os.path.join(SRC, "box20", "SM_VestalSeat.fbx"), BOX20, "SM_VestalSeat", fbx_options("static"))
            if isinstance(a, unreal.StaticMesh)][0]
    marble = plain(M + "/M_VestalSeat_Marble", (0.78, 0.75, 0.68, 1), rough=0.45)
    cushion = cloth(M + "/M_VestalSeat_Cushion", *wool, (0.40, 0.03, 0.03, 1), tiling=5.0)
    for i, sm in enumerate(seat.get_editor_property("static_materials")):
        seat.set_material(i, cushion if "Cushion" in str(sm.get_editor_property("material_slot_name")) else marble)
    EAL.save_loaded_asset(seat)


def place_box20(actors):
    """the editor's box: its three figures as AColosseumFigure actors with their grooms, and the Vestal's seat; nothing
    placed until `ue/build.sh emperor` has imported box 20 (its meshes, idles, seat and groom bindings)"""
    need = [BOX20 + "/SM_VestalSeat", BOX20 + "/Grooms/GB_GuardC_Crest", BOX20 + "/Grooms/GB_Vestal_Hair"]
    for name, _, _, lib in BOX20_FIGURES:
        need += ["%s/SK_%s" % (BOX20, name), "%s/Animations/A_%s_Idle" % (BOX20, name)]
        need += ["%s/Grooms/GB_%s_%s" % (BOX20, name, n) for _, n, _ in lib]
    missing = [p for p in need if not EAL.does_asset_exist(p)]
    if missing:
        log("box20: not built, none placed (%d assets missing, first %s)" % (len(missing), missing[0]))
        return
    for name, (x, y, z), offset, lib in BOX20_FIGURES:
        loc, rot = unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, BOX20_YAW)
        a = actors.spawn_actor_from_class(unreal.ColosseumFigure, loc, rot)
        a.set_actor_label("Figure_" + name)
        a.get_editor_property("body").set_skeletal_mesh_asset(unreal.load_asset("%s/SK_%s" % (BOX20, name)))
        a.set_editor_property("idle", unreal.load_asset("%s/Animations/A_%s_Idle" % (BOX20, name)))
        a.set_editor_property("idle_offset", offset)
        own = {"GuardC": "Crest", "Vestal": "Hair"}.get(name)
        grooms = [(own, "%s/Grooms/GR_%s_%s" % (BOX20, name, own), "%s/Grooms/GB_%s_%s" % (BOX20, name, own), None)] if own else []
        grooms += [(n, "%s/GroomAssets/%s/%s/%s" % (LIB, kind, n, n), "%s/Grooms/GB_%s_%s" % (BOX20, name, n), st) for kind, n, st in lib]
        for g, ga_path, gb_path, style in grooms:
            ga, gb = unreal.load_asset(ga_path), unreal.load_asset(gb_path)
            ga_actor = actors.spawn_actor_from_class(unreal.GroomActor, loc, rot)
            ga_actor.set_actor_label("Figure_%s_%s" % (name, g))
            gc = ga_actor.get_component_by_class(unreal.GroomComponent)
            gc.set_editor_property("binding_asset", gb)
            gc.set_groom_asset(ga)
            if style is None:
                d = unreal.HairGroupDesc()
                for k, v in (("hair_width", WIDTH[g]), ("hair_width_override", True), ("hair_root_scale", 1.0), ("hair_root_scale_override", True),
                             ("hair_tip_scale", 0.35), ("hair_tip_scale_override", True)):
                    d.set_editor_property(k, v)
                gc.set_editor_property("groom_groups_desc", [d] * max(1, len(gc.get_editor_property("groom_groups_desc"))))
            else:
                for i, m in enumerate(lib_materials(ga, BOX20, name, style)):
                    gc.set_material(i, m)
            if gc.get_editor_property("binding_asset") is None:
                finish_compiling()
                gc.set_binding_asset(gb)
            if gc.get_editor_property("binding_asset") is None:
                raise RuntimeError("groom %s of %s has no binding" % (g, name))
            ga_actor.attach_to_actor(a, "", unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD, False)
        if name == "Vestal":
            t = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x * 100, -y * 100, 480.0), rot)
            t.set_actor_label("Figure_Vestal_Seat")
            c = t.get_component_by_class(unreal.StaticMeshComponent)
            c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
            c.set_static_mesh(unreal.load_asset(BOX20 + "/SM_VestalSeat"))
        b = a.get_actor_bounds(False)
        lo, hi = b[0] - b[1], b[0] + b[1]
        log("%s at (%.2f, %.2f, %.2f) m, %d grooms; Blender bounds x %.2f..%.2f, y %.2f..%.2f, z %.2f..%.2f" % (
            name, x, y, z, len(grooms), lo.x / 100, hi.x / 100, -hi.y / 100, -lo.y / 100, lo.z / 100, hi.z / 100))


def set_groom_material(ga, mat):
    hm = ga.get_editor_property("hair_groups_materials")
    if hm:
        hm[0].set_editor_property("material", mat)
    else:
        e = unreal.HairGroupsMaterial()
        e.set_editor_property("material", mat)
        e.set_editor_property("slot_name", "Hair")
        hm = [e]
    ga.set_editor_property("hair_groups_materials", hm)
    EAL.save_loaded_asset(ga)


def lib_materials(ga, folder, fig, style):
    """our instances (library()) in place of a library groom's shipped materials, slot by slot"""
    out = []
    for hm in ga.get_editor_property("hair_groups_materials"):
        m = hm.get_editor_property("material")
        pn = m.get_name() if m else ""
        p = "%s/Materials/MI_%s_Lib_" % (folder, fig) + ("PeachFuzz" if pn == "MI_PeachFuzz" else "%s_%s" % (style, pn[3:]))
        out.append(unreal.load_asset(p) if EAL.does_asset_exist(p) else m)
    return out


def emperor_assets():
    for d in (EMP, GUARDS, BOX20, FIGURE_TEXTURES):
        if EAL.does_directory_exist(d):
            EAL.delete_directory(d)
    _imported.clear()
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")    # the FBX importer's options above
    try:
        hadrian()
        guards()
        box20()
    finally:
        unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 1")
    check_references()


def check_references():
    """everything the figures use is in their three folders, FIGURE_TEXTURES, the MetaHumanCharacter plugin or the engine"""
    reg = unreal.AssetRegistryHelpers.get_asset_registry()
    opts = unreal.AssetRegistryDependencyOptions(include_soft_package_references=True, include_hard_package_references=True)
    bad, n = set(), 0
    for d in (EMP, GUARDS, BOX20, FIGURE_TEXTURES):
        for path in EAL.list_assets(d, recursive=True, include_folder=False):
            n += 1
            for dep in reg.get_dependencies(path.split(".")[0], opts) or []:
                dep = str(dep)
                if not dep.startswith((EMP, GUARDS, BOX20, FIGURE_TEXTURES, MH + "/", "/Engine/", "/Script/", "/HairStrands/")):
                    bad.add("%s -> %s" % (path, dep))
    if bad:
        raise RuntimeError("figures reference outside assets: " + "; ".join(sorted(bad)))
    log("%d assets, references checked" % n)


def place_emperor(actors):
    """Hadrian on his throne and the guards behind him, as AColosseumFigure actors with their grooms attached."""
    for name, folder, _, _, _ in FIGURES:
        for kind, n, st in LIB_GROOMS[name]:
            if EAL.does_asset_exist("%s/Grooms/GB_%s_%s" % (folder, name, n)):
                unreal.load_asset("%s/Grooms/GB_%s_%s" % (folder, name, n))     # load every binding and let it build first
    finish_compiling()
    for name, folder, (x, y, z), own, offset in FIGURES:
        loc, rot = unreal.Vector(x * 100, -y * 100, z * 100), unreal.Rotator(0, 0, YAW)
        a = actors.spawn_actor_from_class(unreal.ColosseumFigure, loc, rot)
        a.set_actor_label("Figure_" + name)
        sk = unreal.load_asset("%s/SK_%s" % (folder, name))
        body = a.get_editor_property("body")
        body.set_skeletal_mesh_asset(sk)
        a.set_editor_property("idle", unreal.load_asset("%s/Animations/A_%s_Idle" % (folder, name)))
        if name == "Hadrian":
            a.set_editor_property("salute", unreal.load_asset(EMP + "/Animations/A_Hadrian_Salute"))
        a.set_editor_property("idle_offset", offset)
        grooms = [(g, "%s/Grooms/GR_%s_%s" % (folder, name, g), "%s/Grooms/GB_%s_%s" % (folder, name, g), None) for g in own]
        grooms += [(n, "%s/GroomAssets/%s/%s/%s" % (LIB, kind, n, n), "%s/Grooms/GB_%s_%s" % (folder, name, n), st) for kind, n, st in LIB_GROOMS[name]]
        for g, ga_path, gb_path, style in grooms:
            if not EAL.does_asset_exist(gb_path):           # content older than this script: `ue/build.sh emperor` binds it
                log("WARNING: %s of %s not bound yet (ue/build.sh emperor), left out" % (g, name))
                continue
            ga, gb = unreal.load_asset(ga_path), unreal.load_asset(gb_path)
            ga_actor = actors.spawn_actor_from_class(unreal.GroomActor, loc, rot)
            ga_actor.set_actor_label("Figure_%s_%s" % (name, g))
            gc = ga_actor.get_component_by_class(unreal.GroomComponent)
            gc.set_editor_property("binding_asset", gb)
            gc.set_groom_asset(ga)
            if style is None:
                # our grooms: the strand width per component (the asset's arrays take no edits from Python)
                d = unreal.HairGroupDesc()
                for k, v in (("hair_width", WIDTH[g]), ("hair_width_override", True), ("hair_root_scale", 1.0), ("hair_root_scale_override", True),
                             ("hair_tip_scale", 0.35), ("hair_tip_scale_override", True)):
                    d.set_editor_property(k, v)
                gc.set_editor_property("groom_groups_desc", [d] * max(1, len(gc.get_editor_property("groom_groups_desc"))))
            else:
                for i, m in enumerate(lib_materials(ga, folder, name, style)):
                    gc.set_material(i, m)
            if gc.get_editor_property("binding_asset") is None:     # dropped while it was still building: again
                finish_compiling()
                gc.set_binding_asset(gb)
            if gc.get_editor_property("binding_asset") is None:
                raise RuntimeError("groom %s of %s has no binding" % (g, name))
            ga_actor.attach_to_actor(a, "", unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD, False)
        if name == "Hadrian":
            t = actors.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
            t.set_actor_label("Figure_Hadrian_Throne")
            c = t.get_component_by_class(unreal.StaticMeshComponent)
            c.set_editor_property("mobility", unreal.ComponentMobility.STATIC)
            c.set_static_mesh(unreal.load_asset(EMP + "/SM_Throne"))
            c.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        b = a.get_actor_bounds(False)
        lo, hi = b[0] - b[1], b[0] + b[1]
        log("%s at (%.2f, %.2f, %.2f) m, %d grooms; Blender bounds x %.2f..%.2f, y %.2f..%.2f, z %.2f..%.2f" % (
            name, x, y, z, len(grooms), lo.x / 100, hi.x / 100, -hi.y / 100, -lo.y / 100, lo.z / 100, hi.z / 100))
    place_box20(actors)

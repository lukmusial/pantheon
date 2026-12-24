"""The front rows' grooms, a sample (2026-12-22): the MetaHuman library's beard, moustache and brows re-rooted onto the
spectators' own faces, for the few figures nearest the visitor (AColosseumCrowd -ColosseumCrowdGrooms).

    export_lib(out)    the library grooms' strands (ColosseumGroomExport, "CGS1" files) and the MetaHuman head each was
                       made on (FBX) to out, for blender/crowd_grooms.py; nothing of them is kept in the repository
    import_figs(src)   src/Fig<NN>.abc (blender/crowd_grooms.py) as /Game/Runtime/Grooms/GR_Fig<NN>, with the library's
                       facial hair material in a dark brown with some grey

Run by `ue/build.sh grooms`: the export (build_scene.py's "grooms-lib"), Blender, the import ("grooms"); all of it by way of
assets/crowd/grooms, which is not in the repository. It needs the crowd's figures (tools/crowd_build.sh).
The library grooms are the MetaHumanCharacter plugin's Optional content, as ue/scripts/emperor.py uses them.
"""
import glob
import os

import unreal

EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
AT = unreal.AssetToolsHelpers.get_asset_tools()
LIB = "/MetaHumanCharacter/Optional/Grooms"
DEST = "/Game/Runtime/Grooms"
# the sample's grooms: kind folder and name (the beard until the user picks one from people37's sheet)
GROOMS = (("Beards", "Beard_S_Curly"), ("Mustaches", "Mustache_M_Curly"), ("Eyebrows", "Eyebrows_M_Full"), ("Eyebrows", "Eyebrows_M_Fine"),
          ("Eyelashes", "Eyelashes_S_Fine"), ("Hair", "Hair_S_Messy"), ("Hair", "Hair_S_Updo"), ("Hair", "Hair_S_PulledBack"), ("Hair", "Hair_S_LowPonytail"), ("Hair", "Hair_S_UpdoBuns"),
          ("Hair", "Hair_S_UpdoBraids"), ("Hair", "Hair_M_TwistedBraids"),
          ("Beards", "Beard_M_Curly"), ("Mustaches", "Mustache_S_Full"))       # the user's pick for Hadrian (B), 2026-12-22


def log(m):
    unreal.log_warning("[crowd_grooms] " + str(m))


def export_lib(out):
    os.makedirs(out, exist_ok=True)
    heads = {}
    for kind, name in GROOMS:
        ga = unreal.load_asset("%s/GroomAssets/%s/%s/%s" % (LIB, kind, name, name))
        if not ga:
            raise RuntimeError("no library groom " + name)
        if not unreal.ColosseumGroomExport.export_groom_strands(ga, os.path.join(out, name + ".cgs")):
            raise RuntimeError("strands not written: " + name)
        b = unreal.load_asset("%s/Bindings/%s/%s_Binding" % (LIB, kind, name))
        src = b.get_editor_property("source_skeletal_mesh") if b else None
        heads[name] = src.get_path_name() if src else ""
        log("%s: strands written, made on %s" % (name, heads[name]))
    for path in sorted(set(h for h in heads.values() if h)):
        mesh = unreal.load_asset(path)
        t = unreal.AssetExportTask()
        t.set_editor_property("object", mesh)
        t.set_editor_property("filename", os.path.join(out, mesh.get_name() + ".fbx"))
        t.set_editor_property("automated", True)
        t.set_editor_property("prompt", False)
        t.set_editor_property("replace_identical", True)
        t.set_editor_property("exporter", unreal.SkeletalMeshExporterFBX())
        if not unreal.Exporter.run_asset_export_task(t):
            raise RuntimeError("not exported: " + path)
        log("head %s exported" % mesh.get_name())
    with open(os.path.join(out, "heads.txt"), "w") as f:
        for name, h in heads.items():
            f.write("%s %s\n" % (name, h.split("/")[-1].split(".")[0]))


def material():
    path = DEST + "/MI_CrowdFacialHair"
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    mi = AT.create_asset("MI_CrowdFacialHair", DEST, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, unreal.load_asset("/MetaHumanCharacter/Materials/MI_Facial_Hair"))
    for k, v in dict(hairMelanin=0.78, hairRedness=0.30, WhiteAmount=0.15).items():
        MEL.set_material_instance_scalar_parameter_value(mi, k, v)
    MEL.update_material_instance(mi)
    EAL.save_loaded_asset(mi)
    return mi


CAST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "assets", "crowd", "mh", "cast")


def hair_colour(n):
    """figure n's hair: melanin (dark brown to black, a few brown), redness, and grey by age (the cast's years)"""
    import json
    years = 35
    try:
        years = json.load(open(os.path.join(CAST, "F%02d.json" % n))).get("years", 35)
    except OSError:
        pass
    r = ((n * 0.6180339) % 1.0)
    melanin = 0.62 + 0.33 * r
    redness = 0.18 + 0.22 * ((n * 0.4142136) % 1.0)
    grey = 0.45 if years >= 55 else (0.2 if years >= 45 else (0.06 if years >= 35 else 0.0))
    return dict(hairMelanin=melanin, hairRedness=redness, WhiteAmount=grey)


def figure_mi(n, parent, prefix, dest):
    """figure n's strand material: MetaHuman's unified hair material (as emperor.hair_instance, Hadrian's beard), in
    the figure's colour; AColosseumCrowd::GroomColour sets each seat's own (its hair tone) at run time. (MetaHuman's
    MI_Facial_Hair took the melanin but stayed pale: 2026-12-22 face sheet.) `parent` is kept for the callers."""
    import emperor as E
    path = "%s/%s%02d" % (dest, prefix, n)
    if EAL.does_asset_exist(path):
        EAL.delete_asset(path)
    c = hair_colour(n)
    return E.hair_instance(path, c["hairMelanin"], c["hairRedness"], c["WhiteAmount"])


def one_material(ga, mi):
    """the groom's material (as emperor.set_groom_material: one entry, which every group without a slot name takes)"""
    e = unreal.HairGroupsMaterial()
    e.set_editor_property("material", mi)
    e.set_editor_property("slot_name", "Hair")
    ga.set_editor_property("hair_groups_materials", [e])
    EAL.save_loaded_asset(ga)


def import_figs(src):
    files = sorted(glob.glob(os.path.join(src, "Fig*.abc")))
    if not files:           # the folder below is made anew: nothing to import must not empty it
        raise RuntimeError("no Fig*.abc in %s: blender/crowd_grooms.py makes them (ue/build.sh grooms runs it)" % src)
    if EAL.does_directory_exist(DEST):
        EAL.delete_directory(DEST)
    mi = material()
    n = 0
    for path in files:
        name = "GR_" + os.path.splitext(os.path.basename(path))[0]
        o = unreal.GroomImportOptions()
        cs = o.get_editor_property("conversion_settings")
        cs.set_editor_property("rotation", unreal.Vector(90, 0, 0))     # Blender's Alembic: Y up, and X mirrored (as emperor.py)
        cs.set_editor_property("scale", unreal.Vector(1, -1, 1))
        o.set_editor_property("conversion_settings", cs)
        t = unreal.AssetImportTask()
        for k, v in (("filename", path), ("destination_path", DEST), ("destination_name", name), ("automated", True),
                     ("replace_existing", True), ("save", True)):
            t.set_editor_property(k, v)
        t.set_editor_property("options", o)
        AT.import_asset_tasks([t])
        ga = next((a for a in (unreal.load_asset(p) for p in t.get_editor_property("imported_object_paths")) if isinstance(a, unreal.GroomAsset)), None)
        if not ga:
            raise RuntimeError("not imported: " + path)
        fmi = figure_mi(int(name[-2:]), "/MetaHumanCharacter/Materials/MI_Facial_Hair", "MI_FacialHair_Fig", DEST)
        one_material(ga, fmi)
        n += 1
        log("%s: %d groups" % (name, len(ga.get_editor_property("hair_groups_info"))))
    log("%d grooms imported" % n)


MH_DEST = "/Game/Runtime/MHHeads"
VEIL_BARE_MAX = 20     # head points a veil's drape may leave uncovered (of the 3-7 thousand it covered)


def mh_skin(path, bc, nrm, cav):
    """The preset's skin: its 4k colour, normals and cavity (darker in pores and creases: there a little darker,
    rougher and less shiny), subsurface profile; masked, its last 2.5 cm at the neck dithered in by the vertex alpha
    (blender/crowd_mhheads.py), over the figure's own neck"""
    import emperor as E
    g = E.Graph(path)
    m = g.m
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mul = unreal.MaterialExpressionMultiply
    c = g.tex("Cavity", cav, -900, 300)
    darken = g.lerp(g.const(0.82, -750, -100), g.const(1.0, -750, -50), c, -600, -100)
    g.link(c, "R", darken, "Alpha")
    base = g.op(mul, g.tex("BaseColor", bc, -900, -400), darken, -300, -350, ao="RGB")
    g.out(base, "", "BASE_COLOR")
    g.out(g.tex("Normal", nrm, -900, 50), "RGB", "NORMAL")
    rough = g.lerp(g.const(0.62, -600, 350), g.const(0.46, -600, 400), c, -400, 350)
    g.link(c, "R", rough, "Alpha")
    g.out(rough, "", "ROUGHNESS")
    spec = g.lerp(g.const(0.25, -600, 500), g.const(0.5, -600, 550), c, -400, 500)
    g.link(c, "R", spec, "Alpha")
    g.out(spec, "", "SPECULAR")
    vc = g.node(unreal.MaterialExpressionVertexColor, -900, 700)
    m.set_editor_property("dither_opacity_mask", True)      # (the fade dithered, resolved by the temporal AA)
    g.out(vc, "A", "OPACITY_MASK")
    m.set_editor_property("used_with_static_lighting", False)
    return g.done()


def import_mh(src, hires):
    """blender/crowd_mhheads.py's heads (src/Fig<NN>_MH.fbx, .abc, .json; src may list several folders, joined by ":") as /Game/Runtime/MHHeads/SM_Fig<NN>_MH (with
    sockets Cut and CutN: the cut across the neck, for the figure's material) and GR_MHFig<NN>; the presets' skin from
    hires/<Preset>/Face_basecolor, _normal, _cavity.png (people37's exports), MetaHuman's eye and teeth materials"""
    import json
    import emperor as E
    if EAL.does_directory_exist(MH_DEST):
        EAL.delete_directory(MH_DEST)
    figs = sorted((j for d in src.split(os.pathsep) for j in glob.glob(os.path.join(d, "Fig*_MH.json"))), key=os.path.basename)
    skins = {}
    for j in figs:
        preset = json.load(open(j))["preset"]
        if preset in skins:
            continue
        tex = {}
        for k, kind in (("basecolor", "color"), ("normal", "normal"), ("cavity", "linear")):
            t = E.run_import(os.path.join(hires, preset, "Face_%s.png" % k), MH_DEST, "T_%s_Face_%s" % (preset, k))[0]
            if kind == "normal":
                t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
                t.set_editor_property("srgb", False)
            elif kind == "linear":
                t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
                t.set_editor_property("srgb", False)
            EAL.save_loaded_asset(t)
            tex[k] = t
        m = mh_skin("%s/M_%s_Skin" % (MH_DEST, preset), tex["basecolor"], tex["normal"], tex["cavity"])
        skins[preset] = m
        log("%s: skin %s" % (preset, m.get_name()))
    for j in figs:
        info = json.load(open(j))
        base = j[:-5]
        name = os.path.basename(base)
        if info.get("veil_bare", 0) > VEIL_BARE_MAX:
            # a veiled figure whose drape (blender/crowd_veils.py) leaves head points bare keeps its own head: the
            # MetaHuman head would show through its veil
            log("%s: skipped, its veil drape leaves %d head points bare" % (name, info["veil_bare"]))
            continue
        mats = E.eyes_and_mouth(skins[info["preset"]])
        mats["Skin_Head"] = skins[info["preset"]]
        t = unreal.AssetImportTask()
        for k, v in (("filename", base + ".fbx"), ("destination_path", MH_DEST), ("destination_name", "SM_" + name), ("automated", True),
                     ("replace_existing", True), ("save", True)):
            t.set_editor_property(k, v)
        o = unreal.FbxImportUI()
        for k, v in (("import_mesh", True), ("import_materials", False), ("import_textures", False), ("import_as_skeletal", False)):
            o.set_editor_property(k, v)
        sm = o.get_editor_property("static_mesh_import_data")
        for k, v in (("combine_meshes", True), ("auto_generate_collision", False), ("generate_lightmap_u_vs", False),
                     ("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE),
                     ("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)):
            sm.set_editor_property(k, v)
        t.set_editor_property("options", o)
        AT.import_asset_tasks([t])
        mesh = unreal.load_asset("%s/SM_%s" % (MH_DEST, name))
        if not mesh:
            raise RuntimeError("not imported: " + base + ".fbx")
        # (a new list of the slots, as emperor.assign: the array's structs come out as copies, and the slots kept
        # MetaHuman's grid material; 2026-12-22 face sheet)
        sms = []
        for sm_ in mesh.get_editor_property("static_materials"):
            slot = str(sm_.get_editor_property("material_slot_name"))
            key = next((k for k in mats if slot.startswith(k)), None)
            sm_.set_editor_property("material_interface", mats.get(key) if key else skins[info["preset"]])
            sms.append(sm_)
        mesh.set_editor_property("static_materials", sms)
        log("%s: slots %s" % (mesh.get_name(), ", ".join("%s=%s" % (x.get_editor_property("material_slot_name"), x.get_editor_property("material_interface").get_name() if x.get_editor_property("material_interface") else None)
                                                         for x in mesh.get_editor_property("static_materials"))))
        # the cut, in the mesh's frame: Blender's (x, y, z) m is Unreal's (x, -y, z) cm, as the figures' meshes
        cp, cn = info["hide_point"], info["cut_normal"]      # (the figure's own head goes above the head's fade)
        socks = [("Cut", cp), ("CutN", [cp[i] + cn[i] * 0.1 for i in range(3)])]
        for sname, loc in socks:
            sock = unreal.StaticMeshSocket(mesh)
            sock.set_editor_property("socket_name", sname)
            sock.set_editor_property("relative_location", unreal.Vector(loc[0] * 100.0, -loc[1] * 100.0, loc[2] * 100.0))
            mesh.add_socket(sock)
        EAL.save_loaded_asset(mesh)
        b = mesh.get_bounding_box()
        log("%s: %d slots, bounds %s - %s, cut at %s" % (mesh.get_name(), len(sms), b.min, b.max, cp))
        # a veiled figure's rest mesh with the veil draped onto this head (blender/crowd_veils.py), as the figures'
        if info.get("rest") and os.path.exists(os.path.join(os.path.dirname(j), info["rest"])):
            rn = "SM_" + os.path.splitext(info["rest"])[0]
            t = unreal.AssetImportTask()
            for k, v in (("filename", os.path.join(os.path.dirname(j), info["rest"])), ("destination_path", MH_DEST), ("destination_name", rn), ("automated", True),
                         ("replace_existing", True), ("save", True)):
                t.set_editor_property(k, v)
            o = unreal.FbxImportUI()
            for k, v in (("import_mesh", True), ("import_materials", False), ("import_textures", False), ("import_as_skeletal", False)):
                o.set_editor_property(k, v)
            smd = o.get_editor_property("static_mesh_import_data")
            for k, v in (("combine_meshes", True), ("auto_generate_collision", False), ("generate_lightmap_u_vs", False),
                         ("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE),
                         ("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)):
                smd.set_editor_property(k, v)
            t.set_editor_property("options", o)
            AT.import_asset_tasks([t])
            rm = unreal.load_asset("%s/%s" % (MH_DEST, rn))
            if not rm:
                raise RuntimeError("not imported: " + info["rest"])
            log("%s: the draped rest mesh, %d bare head points" % (rn, info.get("veil_bare", -1)))
        # its grooms
        gname = "GR_MH" + name.replace("_MH", "")
        o = unreal.GroomImportOptions()
        cs = o.get_editor_property("conversion_settings")
        cs.set_editor_property("rotation", unreal.Vector(90, 0, 0))
        cs.set_editor_property("scale", unreal.Vector(1, -1, 1))
        o.set_editor_property("conversion_settings", cs)
        t = unreal.AssetImportTask()
        for k, v in (("filename", base + ".abc"), ("destination_path", MH_DEST), ("destination_name", gname), ("automated", True),
                     ("replace_existing", True), ("save", True)):
            t.set_editor_property(k, v)
        t.set_editor_property("options", o)
        AT.import_asset_tasks([t])
        ga = next((a for a in (unreal.load_asset(p) for p in t.get_editor_property("imported_object_paths")) if isinstance(a, unreal.GroomAsset)), None)
        if not ga:
            raise RuntimeError("not imported: " + base + ".abc")
        groups = info.get("groups", [])
        nf = int(name[3:5])
        # one material for all its groups (a group's slot name is not open to Python): MetaHuman's head hair
        # material, in the figure's colour, for the hair, brows, lashes and beard alike
        one_material(ga, figure_mi(nf, "/MetaHumanCharacter/Materials/MI_Hair", "MI_MHHair_Fig", MH_DEST))
        log("%s: groups %s" % (gname, groups))

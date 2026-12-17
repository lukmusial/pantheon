"""The gladiators as living men: skin, eyes and the kit's materials (the "real" look; AGhostGladiator::SetLook).

    gladiator_look.build(dest)      called from build_scene.gladiator_assets(), "gladiators" in ue/build.sh

It imports
    assets/gladiators/SK_Gladiator.fbx      the body in material slots (blender/gladiator_kit/body.py)
    assets/gladiators/kit/SM_*.fbx          the kit: slots named after their stuff, UV set 0 in metres, UV set 1 the
                                            design space, vertex colours R occlusion, G convexity, B dust
                                            (blender/gladiator_kit/bl_kit_more.py)
    assets/gladiators/textures/T_Glad_*     tools/gladiator_textures.py
and makes, in <dest>/Look, four master materials and their instances; each kit mesh gets, slot by slot, the instance
its slot's name and its own name ask for (KIT_SLOTS). What differs from fighter to fighter (skin tone, body hair,
the shield's painting, a tinned helmet, dyed cloth...) is set at run time on dynamic instances, by parameter name.

    M_Glad_Skin     subsurface skin as Hadrian's (emperor.skin), plus: a tint, hair and beard growth, scars, sweat
                    and oil (a lower roughness where it stands), sand dust low on the legs; the body also takes the
                    MetaHuman library's body detail (colour variation and normal: the plugin's Optional content,
                    used in place, not copied)
    M_Glad_Metal    worked sheet metal, lit as metal: hammer facets and scratches laid on from three sides (no UVs
                    needed, no seams), embossed work from UV set 1 in a frame built from the pixel's own derivatives,
                    dark oxide in what the vertex colours call recesses, bright rubbed metal on what stands proud,
                    dust; bronze, tinned bronze, iron and lead are its instances, the belt's plates on leather too
    M_Glad_Cloth    linen, quilted padding, leather, wood, bone, rope and horsehair: a tiling detail in metres, a tint
    M_Glad_Shield   a painted board: the design, knocked and scraped down to the ground
    M_Glad_Cutout   the same as cloth with holes: the gathered net's meshes, a feather's vane
"""
import glob
import os

import unreal

import emperor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
SRC = os.path.join(ROOT, "assets", "gladiators")
EAL = unreal.EditorAssetLibrary
MEL = unreal.MaterialEditingLibrary
MH = "/MetaHumanCharacter"
F1, F3, F4 = (getattr(unreal.CustomMaterialOutputType, "CMOT_FLOAT%d" % i) for i in (1, 3, 4))
# the period of each tiling texture in metres (tools/gladiator_textures.py PERIOD)
PERIOD = {"Hammer": 0.24, "Linen": 0.06, "Quilt": 0.12, "Leather": 0.10, "Wood": 0.30, "Rope": 0.03, "Hair": 0.06, "Net": 0.06}
# the arena's sand in the sun (build_scene: Ground054 x (1.15, 1.0, 0.78)), as dust on skin and kit
DUST = (0.46, 0.37, 0.25, 1.0)
# slot name -> instance; a tuple picks by the mesh's name: ((part of the name, instance), ..., default)
KIT_SLOTS = {
    "Bronze": (("SecutorHelmet", "MI_Glad_BronzeSmooth"), ("Helmet", "MI_Glad_BronzeHelmet"), ("Thigh", "MI_Glad_Bronze"), ("Greave", "MI_Glad_BronzeGreave"),
               ("Galerus", "MI_Glad_BronzeGalerus"), ("Cardiophylax", "MI_Glad_BronzeBreast"), ("SM_Parma.", "MI_Glad_BronzeParma"), "MI_Glad_Bronze"),
    "Iron": "MI_Glad_Iron", "Steel": "MI_Glad_Steel", "Lead": "MI_Glad_Lead", "Belt": "MI_Glad_Belt", "Wood": "MI_Glad_Wood", "Grip": "MI_Glad_Bone",
    "Leather": "MI_Glad_Leather", "Quilt": (("Legging", "MI_Glad_QuiltLegging"), "MI_Glad_Quilt"), "Linen": "MI_Glad_Linen",
    "ShieldFace": "MI_Glad_Shield", "Feather": "MI_Glad_Feather", "Horsehair": "MI_Glad_Horsehair", "Rope": "MI_Glad_Rope", "NetMesh": "MI_Glad_Net",
}


def log(m):
    unreal.log_warning("[colosseum] gladiators: " + m)


# ---------------------------------------------------------------- imports
def textures(dest):
    out = {}
    for path in sorted(glob.glob(os.path.join(SRC, "textures", "T_Glad_*.png"))):
        name = os.path.splitext(os.path.basename(path))[0]
        tex = emperor.run_import(path, dest, name)[0]
        kind = name.rsplit("_", 1)[1]
        if kind == "N":
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property("srgb", False)
        elif kind in ("M", "H", "R"):
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
            tex.set_editor_property("srgb", False)
        if "Shield" in name or "Emb" in name and "Belt" not in name:
            for ax in ("address_x", "address_y"):                    # a design does not repeat: no bleed across its edges
                tex.set_editor_property(ax, unreal.TextureAddress.TA_CLAMP)
        EAL.save_loaded_asset(tex)
        out[name] = tex
    # the face's fine detail: the emperor's bake of the scan (assets/emperor is not in git; without it, flat)
    for name, kind in (("T_Head_N", "normal"),):
        p = os.path.join(emperor.SRC, "textures", name + ".png")
        if os.path.exists(p):
            tex = emperor.run_import(p, dest, "T_Glad_HeadDetail_N")[0]
            tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
            tex.set_editor_property("srgb", False)
            EAL.save_loaded_asset(tex)
            out["T_Glad_HeadDetail_N"] = tex
    log("%d textures" % len(out))
    return out


def body(dest):
    sk = [a for a in emperor.run_import(os.path.join(SRC, "SK_Gladiator.fbx"), dest, "SK_Gladiator", emperor.fbx_options("skeletal"))
          if isinstance(a, unreal.SkeletalMesh)][0]
    EAL.save_loaded_asset(sk.get_editor_property("skeleton"), False)
    sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem)
    if not sub.regenerate_lod(sk, 3, False, False):
        log("no levels of detail for the body")
    EAL.save_loaded_asset(sk)
    log("body: %s, %s vertices by level, slots %s" % (sk.get_name(), [sub.get_num_verts(sk, i) for i in range(sub.get_lod_count(sk))],
                                                      [str(m.get_editor_property("material_slot_name")) for m in sk.get_editor_property("materials")]))
    return sk


def kit(dest):
    out = {}
    for path in sorted(glob.glob(os.path.join(SRC, "kit", "SM_*.fbx"))):
        name = os.path.splitext(os.path.basename(path))[0]
        o = emperor.fbx_options("static")
        s = o.get_editor_property("static_mesh_import_data")
        for k, v in (("vertex_color_import_option", unreal.VertexColorImportOption.REPLACE), ("auto_generate_collision", False),
                     ("generate_lightmap_u_vs", False), ("normal_import_method", unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS)):
            s.set_editor_property(k, v)
        mesh = [a for a in emperor.run_import(path, dest, name, o) if isinstance(a, unreal.StaticMesh)][0]
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", ns)
        out[name] = mesh
    return out


def grooms(L):
    """The bare-headed fighter's hair, beard growth and brows as strands (blender/gladiator_kit/hair.py), in the
    body's mesh space: AGhostGladiator carries them on the head bone. The strand material is MetaHuman's, as on
    Hadrian and the guards (emperor.hair_instance): dark brown."""
    mat = emperor.hair_instance(L + "/MI_Glad_HairStrands", 0.80, 0.22, 0.0, rough=0.40)
    n = 0
    for name in ("Glad_Hair", "Glad_Brows"):
        path = os.path.join(SRC, name + ".abc")
        if not os.path.exists(path):
            log("no %s.abc (blender/gladiator_kit/hair.py): the bare head has painted hair only" % name)
            continue
        o = unreal.GroomImportOptions()
        cs = o.get_editor_property("conversion_settings")
        cs.set_editor_property("rotation", unreal.Vector(90, 0, 0))     # Blender's Alembic: Y up, and X mirrored
        cs.set_editor_property("scale", unreal.Vector(1, -1, 1))
        o.set_editor_property("conversion_settings", cs)
        g = [a for a in emperor.run_import(path, L, "GR_" + name, o) if isinstance(a, unreal.GroomAsset)][0]
        emperor.set_groom_material(g, mat)
        n += 1
    log("%d grooms" % n)


# ---------------------------------------------------------------- material graphs
class Graph(emperor.Graph):
    def custom(self, code, kind, inputs, x, y):
        """A Custom expression; inputs: name -> expression or (expression, output pin)."""
        e = self.node(unreal.MaterialExpressionCustom, x, y, code=code, output_type=kind)
        pins = []
        for n in inputs:
            p = unreal.CustomInput()
            p.set_editor_property("input_name", n)
            pins.append(p)
        e.set_editor_property("inputs", pins)
        for n, src in inputs.items():
            src, pin = src if isinstance(src, tuple) else (src, "")
            self.link(src, pin, e, n)
        return e

    def texobj(self, name, tex, x, y):
        return self.node(unreal.MaterialExpressionTextureObjectParameter, x, y, parameter_name=name, texture=tex)

    def uv(self, index, x, y):
        return self.node(unreal.MaterialExpressionTextureCoordinate, x, y, coordinate_index=index)

    def local(self, x, y):
        """The mesh's own position and normal (cm; before skinning on the body), carried to the pixel."""
        out = []
        for k, cls in enumerate((unreal.MaterialExpressionPreSkinnedPosition, unreal.MaterialExpressionPreSkinnedNormal)):
            vi = self.node(unreal.MaterialExpressionVertexInterpolator, x + 200, y + 150 * k)
            self.link(self.node(cls, x, y + 150 * k), "", vi, "")
            out.append(vi)
        return out


# hammer facets and their mask from three sides of the mesh's own space: LP, LN local position and normal, Tile per cm
TRI = """
float3 w_ = pow(abs(normalize(LN)), 4.0); w_ /= (w_.x + w_.y + w_.z);
float2 ux_ = LP.yz * Tile + Seed, uy_ = LP.xz * Tile + Seed * 1.7 + 0.37, uz_ = LP.xy * Tile + Seed * 2.3 + 0.71;
"""
METAL_SURFACE = TRI + """
float4 mm = Texture2DSample(HM, HMSampler, ux_) * w_.x + Texture2DSample(HM, HMSampler, uy_) * w_.y + Texture2DSample(HM, HMSampler, uz_) * w_.z;
float4 eh = Texture2DSample(EH, EHSampler, UV1 * ETile.xy);
float ao = VC.r, convex = saturate((VC.g - 0.5) * 2.2), crease = saturate((0.5 - VC.g) * 2.2);
float emb = eh.r * Emb;
float cav = saturate((1.0 - ao) * 1.5 + crease * 0.9 + (mm.b - 0.3) * 1.1 * Age - convex * 1.2 - emb * 0.9);
float tar = saturate(cav * (0.35 + Age));
float3 metal = lerp(Base.rgb, Tin.rgb, Tinned);
float3 c = lerp(metal, Tarnish.rgb, tar * 0.85);
c *= 1.0 + 0.10 * convex + 0.08 * emb;
float r = Rough * lerp(0.75, 1.25, mm.r);
r = lerp(r, r * 0.55, saturate(convex + emb * 0.7));
r = saturate(r + tar * 0.30 + mm.g * 0.10);
c = lerp(Leather.rgb * (0.7 + 0.3 * ao), c, eh.g);
r = lerp(0.62, r, eh.g);
float d = saturate(VC.b * Dust * (0.5 + mm.b));
c = lerp(c, DustCol.rgb, d * 0.85);
r = lerp(r, 0.92, d);
return float4(c, r);"""
METAL_NORMAL = TRI + """
float2 hn = (Texture2DSample(HN, HNSampler, ux_).xy * w_.x + Texture2DSample(HN, HNSampler, uy_).xy * w_.y + Texture2DSample(HN, HNSampler, uz_).xy * w_.z) * 2.0 - 1.0;
float3 nv = normalize(NV);
float3 t_ = normalize(cross(nv, abs(nv.z) < 0.9 ? float3(0.0, 0.0, 1.0) : float3(1.0, 0.0, 0.0)));
float3 b_ = cross(nv, t_);
float plate = Texture2DSample(EH, EHSampler, UV1 * ETile.xy).g;
float3 n = nv + (t_ * hn.x + b_ * hn.y) * Hammer * plate;
float2 uv = UV1 * ETile.xy;
float2 en = (Texture2DSample(EN, ENSampler, uv).xy * 2.0 - 1.0) * Emb;
float3 dp1 = ddx(WP), dp2 = ddy(WP);
float2 du1 = ddx(uv), du2 = ddy(uv);
float3 dp2p = cross(dp2, nv), dp1p = cross(nv, dp1);
float3 T = dp2p * du1.x + dp1p * du2.x, B = dp2p * du1.y + dp1p * du2.y;
float m2 = max(dot(T, T), dot(B, B));
if (m2 > 1e-14) { n += (T * en.x + B * en.y) * rsqrt(m2); }
return normalize(n);"""
METAL_METALLIC = """
float plate = Texture2DSample(EH, EHSampler, UV1 * ETile.xy).g;
return plate * (1.0 - saturate(VC.b * Dust) * 0.85);"""

CLOTH_COLOUR = """
float4 m = Texture2DSample(DM, DMSampler, UV0 * Tile);
float3 c = Tint.rgb * lerp(1.0, m.r, Var.r) * lerp(1.0, m.g, Var.g) * lerp(1.0, m.b, Var.b);
c *= lerp(1.0, VC.r, AO) * (1.0 + 0.12 * saturate((VC.g - 0.5) * 2.0));
float d = saturate(VC.b * Dust * (0.6 + 0.8 * m.b));
c = lerp(c, DustCol.rgb, d * 0.8);
return float4(c, d);"""

SHIELD_COLOUR = """
float4 m = Texture2DSample(SM, SMSampler, UV1);
float3 c = Texture2DSample(Design, DesignSampler, UV1).rgb;
float edge = saturate((VC.g - 0.62) * 4.0);
float worn = saturate(m.g * Wear * 1.6 + edge * Wear);
c = lerp(c, Ground.rgb * (0.8 + 0.4 * m.r), worn);
c *= lerp(1.0, 0.62, m.b * Grime) * lerp(0.6, 1.0, VC.r);
float d = saturate(VC.b * Dust * (0.4 + m.b));
c = lerp(c, DustCol.rgb, d * 0.8);
return float4(c, saturate(0.5 + 0.25 * m.r + 0.25 * worn + 0.3 * d));"""

SKIN_COLOUR = """
float3 c = BC * Tint.rgb;
c *= lerp(float3(1.0, 1.0, 1.0), clamp(OV / float3(0.446, 0.430, 0.434), 0.55, 1.6), OvS * M.a);
float h = saturate(M.r * Hair + M.g * GIsBeard * Beard);
c = lerp(c, HairCol.rgb, h * 0.92);
float sa = saturate((M.b - 0.25) * 4.0) * step(M.b, 0.625) * ScarA;
float sb = saturate((M.b - 0.75) * 4.0) * ScarB;
float s = saturate(sa + sb);
c = lerp(c, c * float3(1.22, 1.06, 1.03) + 0.015, s);
float d = saturate(Dust * (smoothstep(46.0, 5.0, LP.z) * 0.9 + 0.06) * (0.35 + 1.1 * NZ));
c = lerp(c, DustCol.rgb, d * 0.85);
return float4(c, d);"""
SKIN_ROUGH = """
float h = saturate(M.r * Hair + M.g * GIsBeard * Beard);
float wet = saturate(lerp(lerp(0.45, M.g, M.a), 0.45, GIsBeard) * Sweat);
float r = R * RScale;
r = lerp(r, r * 0.5, wet);
r = lerp(r, 0.78, h * 0.8);
r = lerp(r, 0.93, D);
return float2(r, 0.42 + 0.14 * wet * (1.0 - D));"""


def metal_master(path, T):
    g = Graph(path)
    g.m.set_editor_property("tangent_space_normal", False)
    lp, ln = g.local(-2200, -200)
    uv1 = g.uv(1, -2200, 200)
    vc = g.node(unreal.MaterialExpressionVertexColor, -2200, 350)
    hm, hn = g.texobj("HammerMask", T["T_Glad_Hammer_M"], -2200, 500), g.texobj("HammerNormal", T["T_Glad_Hammer_N"], -2200, 650)
    eh, en = g.texobj("EmbossHeight", T["T_Glad_EmbNone_H"], -2200, 800), g.texobj("EmbossNormal", T["T_Glad_EmbNone_N"], -2200, 950)
    P = dict(Tile=g.scalar("HammerTile", 1.0 / (PERIOD["Hammer"] * 100.0), -1900, 1100), Seed=g.scalar("Seed", 0.0, -1900, 1200),
             ETile=g.vector("EmbossTile", (1, 1, 0, 0), -1900, 1300), Emb=g.scalar("Emboss", 0.0, -1900, 1450), Age=g.scalar("Age", 0.6, -1900, 1550),
             Base=g.vector("Base", (0.60, 0.42, 0.22, 1), -1600, 1100), Tin=g.vector("Tin", (0.80, 0.80, 0.76, 1), -1600, 1250), Tinned=g.scalar("Tinned", 0.0, -1600, 1400),
             Tarnish=g.vector("Tarnish", (0.075, 0.052, 0.034, 1), -1600, 1500), Rough=g.scalar("Roughness", 0.44, -1600, 1650),
             Leather=g.vector("Leather", (0.15, 0.08, 0.04, 1), -1300, 1100), Dust=g.scalar("Dust", 1.0, -1300, 1250), DustCol=g.vector("DustColor", DUST, -1300, 1350),
             Hammer=g.scalar("Hammer", 0.6, -1300, 1500))
    pick = lambda *names: {n: P[n] for n in names}
    surf = g.custom(METAL_SURFACE, F4, dict(LP=lp, LN=ln, UV1=uv1, VC=vc, HM=hm, EH=eh, **pick("Tile", "Seed", "ETile", "Emb", "Age", "Base", "Tin", "Tinned", "Tarnish",
                                                                                              "Rough", "Leather", "Dust", "DustCol")), -900, -200)
    nrm = g.custom(METAL_NORMAL, F3, dict(LP=lp, LN=ln, UV1=uv1, HN=hn, EH=eh, EN=en, NV=g.node(unreal.MaterialExpressionVertexNormalWS, -1300, 500),
                                          WP=g.node(unreal.MaterialExpressionWorldPosition, -1300, 650, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE), **pick("Tile", "Seed", "ETile", "Emb", "Hammer")), -900, 300)
    met = g.custom(METAL_METALLIC, F1, dict(UV1=uv1, VC=vc, EH=eh, **pick("ETile", "Dust")), -900, 700)
    rgb = g.node(unreal.MaterialExpressionComponentMask, -600, -250, r=True, g=True, b=True, a=False)
    g.link(surf, "", rgb, "")
    a = g.node(unreal.MaterialExpressionComponentMask, -600, -100, r=False, g=False, b=False, a=True)
    g.link(surf, "", a, "")
    g.out(rgb, "", "BASE_COLOR")
    g.out(a, "", "ROUGHNESS")
    g.out(nrm, "", "NORMAL")
    g.out(met, "", "METALLIC")
    return g.done()


def cloth_master(path, T, cutout=False):
    g = Graph(path)
    if cutout:
        g.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
        g.m.set_editor_property("two_sided", True)
    uv0 = g.uv(0, -2000, 0)
    tile = g.vector("Tile", (1.0 / PERIOD["Linen"], 1.0 / PERIOD["Linen"], 0, 0), -2000, 150)
    t2 = g.node(unreal.MaterialExpressionComponentMask, -1800, 150, r=True, g=True, b=False, a=False)
    g.link(tile, "", t2, "")
    uvt = g.op(unreal.MaterialExpressionMultiply, uv0, t2, -1600, 50)
    vc = g.node(unreal.MaterialExpressionVertexColor, -2000, 400)
    dm = g.texobj("DetailMask", T["T_Glad_Linen_M"], -2000, 550)
    col = g.custom(CLOTH_COLOUR, F4, dict(UV0=uv0, VC=vc, DM=dm, Tile=t2, Tint=g.vector("Tint", (0.78, 0.72, 0.60, 1), -1600, 700), Var=g.vector("Var", (0.3, 0.3, 0.2, 0), -1600, 850),
                                          AO=g.scalar("AO", 0.7, -1600, 1000), Dust=g.scalar("Dust", 1.0, -1600, 1100), DustCol=g.vector("DustColor", DUST, -1600, 1200)), -900, 0)
    rgb = g.node(unreal.MaterialExpressionComponentMask, -600, -50, r=True, g=True, b=True, a=False)
    g.link(col, "", rgb, "")
    g.out(rgb, "", "BASE_COLOR")
    n = g.tex("DetailNormal", T["T_Glad_Linen_N"], -1300, 300, uvt)
    flat = g.node(unreal.MaterialExpressionConstant3Vector, -1300, 550, constant=unreal.LinearColor(0, 0, 1, 0))
    detail = g.lerp(flat, n, g.scalar("NormalStrength", 1.0, -1300, 700), -900, 400, bo="RGB")
    # folds: a second, larger normal over the weave (hanging cloth; 0 on everything stiff)
    fuv = g.op(unreal.MaterialExpressionMultiply, uv0, g.scalar("FoldTile", 4.0, -1600, 1350), -1400, 1300)
    fn = g.tex("FoldNormal", T["T_Glad_Folds_N"], -1200, 1300, fuv)
    g.out(g.custom("return normalize(float3(N1.xy + N2.xy * S, N1.z));", F3, dict(N1=detail, N2=(fn, "RGB"), S=g.scalar("Folds", 0.0, -1200, 1550)), -600, 500), "", "NORMAL")
    g.out(g.scalar("Roughness", 0.85, -900, 650), "", "ROUGHNESS")
    g.out(g.scalar("Specular", 0.3, -900, 750), "", "SPECULAR")
    if cutout:
        cut = g.tex("Cutout", T["T_Glad_Net_M"], -1300, 900, uvt)
        ch = g.scalar("CutoutGreen", 0.0, -1300, 1150)       # 0: the mask is the red channel, 1: the green
        g.out(g.lerp(cut, cut, ch, -900, 950, ao="R", bo="G"), "", "OPACITY_MASK")
    return g.done()


def shield_master(path, T):
    g = Graph(path)
    uv1 = g.uv(1, -2000, 0)
    vc = g.node(unreal.MaterialExpressionVertexColor, -2000, 300)
    col = g.custom(SHIELD_COLOUR, F4, dict(UV1=uv1, VC=vc, SM=g.texobj("SurfaceMask", T["T_Glad_ShieldSurf_M"], -2000, 450), Design=g.texobj("Design", T["T_Glad_Shield0_C"], -2000, 600),
                                           Wear=g.scalar("Wear", 0.5, -1600, 750), Grime=g.scalar("Grime", 0.5, -1600, 850), Ground=g.vector("Ground", (0.50, 0.40, 0.27, 1), -1600, 950),
                                           Dust=g.scalar("Dust", 1.0, -1600, 1100), DustCol=g.vector("DustColor", DUST, -1600, 1200)), -900, 0)
    rgb = g.node(unreal.MaterialExpressionComponentMask, -600, -50, r=True, g=True, b=True, a=False)
    g.link(col, "", rgb, "")
    a = g.node(unreal.MaterialExpressionComponentMask, -600, 100, r=False, g=False, b=False, a=True)
    g.link(col, "", a, "")
    g.out(rgb, "", "BASE_COLOR")
    g.out(a, "", "ROUGHNESS")
    g.out(g.tex("SurfaceNormal", T["T_Glad_ShieldSurf_N"], -1300, 300, uv1), "RGB", "NORMAL")
    g.out(g.scalar("Specular", 0.35, -900, 500), "", "SPECULAR")
    return g.done()


def skin_master(path, T, flat, overlay, micro):
    g = Graph(path)
    g.m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
    uv0 = g.uv(0, -2400, 0)
    lp, _ = g.local(-2400, 150)
    bc = g.tex("BaseColor", T["T_Glad_Body_BC"], -2000, -400)
    m = g.tex("Mask", T["T_Glad_Body_M"], -2000, -150)
    ov = g.tex("Overlay", overlay, -2000, 100)
    nzuv = g.custom("return float2(LP.x + 0.6 * LP.y, LP.z) * 0.03;", unreal.CustomMaterialOutputType.CMOT_FLOAT2, dict(LP=lp), -2200, 450)
    nz = g.tex("Blotch", T["T_Glad_Hammer_M"], -2000, 350, nzuv)
    P = dict(Tint=g.vector("Tint", (1, 1, 1, 1), -1600, 600), HairCol=g.vector("HairColor", (0.035, 0.026, 0.02, 1), -1600, 750), Hair=g.scalar("Hair", 0.5, -1600, 900),
             Beard=g.scalar("Beard", 0.0, -1600, 1000), GIsBeard=g.scalar("GIsBeard", 0.0, -1600, 1100), ScarA=g.scalar("ScarA", 0.0, -1600, 1200),
             ScarB=g.scalar("ScarB", 0.0, -1600, 1300), Dust=g.scalar("Dust", 1.0, -1300, 600), DustCol=g.vector("DustColor", DUST, -1300, 700),
             OvS=g.scalar("OverlayStrength", 0.0, -1300, 850), Sweat=g.scalar("Sweat", 0.6, -1300, 950), RScale=g.scalar("RoughnessScale", 1.0, -1300, 1050))
    col = g.custom(SKIN_COLOUR, F4, dict(BC=(bc, "RGB"), M=(m, "RGBA"), OV=(ov, "RGB"), LP=lp, NZ=(nz, "B"),
                                         **{k: P[k] for k in ("Tint", "HairCol", "Hair", "Beard", "GIsBeard", "ScarA", "ScarB", "Dust", "DustCol", "OvS")}), -900, -300)
    rgb = g.node(unreal.MaterialExpressionComponentMask, -600, -350, r=True, g=True, b=True, a=False)
    g.link(col, "", rgb, "")
    d = g.node(unreal.MaterialExpressionComponentMask, -600, -200, r=False, g=False, b=False, a=True)
    g.link(col, "", d, "")
    g.out(rgb, "", "BASE_COLOR")
    rt = g.tex("Roughness", T["T_Glad_White_M"], -2000, 600)
    rs = g.custom(SKIN_ROUGH, unreal.CustomMaterialOutputType.CMOT_FLOAT2, dict(M=(m, "RGBA"), R=(rt, "R"), D=d, **{k: P[k] for k in ("Hair", "Beard", "GIsBeard", "Sweat", "RScale")}), -900, 100)
    g.out(g.mask(rs, "r", -600, 100), "", "ROUGHNESS")
    g.out(g.mask(rs, "g", -600, 200), "", "SPECULAR")
    # the normal: the skin's own map and, tiled over it, the library's pore-scale detail
    n1 = g.tex("Normal", flat, -2000, 850)
    muv = g.op(unreal.MaterialExpressionMultiply, uv0, g.scalar("MicroTile", 40.0, -2400, 1000), -2200, 950)
    n2 = g.tex("MicroNormal", micro, -2000, 1100, muv)
    g.out(g.custom("return normalize(float3(N1.xy + N2.xy * S, N1.z));", F3, dict(N1=(n1, "RGB"), N2=(n2, "RGB"), S=g.scalar("MicroStrength", 0.35, -1600, 1400)), -900, 500),
          "", "NORMAL")
    return g.done()


DUST_OPACITY = """
float2 p = UV * 2.0 - 1.0;
float n = Texture2DSample(NM, NMSampler, UV * 0.55 + Seed).b;
float n2 = Texture2DSample(NM, NMSampler, UV * 1.7 - Seed * 0.7).r;
float a = saturate(1.0 - length(p) - 0.35 * (1.0 - n));
return saturate(a * a * (0.5 + 1.0 * n2) * 2.2 * Op);"""


def dust_master(path, T):
    """A puff of sand kicked up by a foot or a fall (AGhostGladiator::TickPuffs): a soft, blotchy disc turned to the
    camera, lit as a volume (so it is dim in the awning's shade), fading where it meets the ground. Each puff's
    opacity and pattern come as custom primitive data 0 and 1."""
    g = Graph(path)
    g.m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    g.m.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL)
    g.m.set_editor_property("two_sided", True)
    op = g.scalar("Opacity", 0.0, -1200, 200)
    seed = g.scalar("Seed", 0.0, -1200, 300)
    for e, i in ((op, 0), (seed, 1)):
        e.set_editor_property("use_custom_primitive_data", True)
        e.set_editor_property("primitive_data_index", i)
    a = g.custom(DUST_OPACITY, F1, dict(UV=g.uv(0, -1200, 0), NM=g.texobj("Blotch", T["T_Glad_Hammer_M"], -1200, 450), Op=op, Seed=seed), -800, 100)
    fade = g.node(unreal.MaterialExpressionDepthFade, -500, 100, fade_distance_default=10.0)
    g.link(a, "", fade, "Opacity")
    g.out(fade, "", "OPACITY")
    g.out(g.vector("Color", (DUST[0] * 1.15, DUST[1] * 1.15, DUST[2] * 1.15, 1.0), -500, -100), "", "BASE_COLOR")
    g.out(g.const(1.0, -500, 300), "", "ROUGHNESS")
    g.out(g.const(0.0, -500, 400), "", "SPECULAR")
    return g.done()


def instance(path, parent, scalars=None, vectors=None, texs=None):
    mi = emperor.new_asset(path, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    MEL.set_material_instance_parent(mi, parent)
    for k, v in (scalars or {}).items():
        MEL.set_material_instance_scalar_parameter_value(mi, k, v)
    for k, v in (vectors or {}).items():
        MEL.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*(tuple(v) + (1.0,))[:4]))
    for k, v in (texs or {}).items():
        MEL.set_material_instance_texture_parameter_value(mi, k, v)
    MEL.update_material_instance(mi)
    EAL.save_loaded_asset(mi)
    return mi


def flat_emboss(dest):
    """What a plain piece has in place of embossing: no relief, all plate. Made here as two tiny textures, since a
    texture parameter needs a default and the engine has none with green = 1 and a flat normal in one."""
    import tempfile
    d = tempfile.mkdtemp()
    out = {}
    for name, rgb in (("T_Glad_EmbNone_H", (0, 255, 0)), ("T_Glad_EmbNone_N", (128, 128, 255)), ("T_Glad_White_M", (255, 255, 255))):
        p = os.path.join(d, name + ".tga")
        with open(p, "wb") as f:                                         # an uncompressed 4x4 TGA
            f.write(bytes([0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 0, 0, 4, 0, 4, 0, 24, 0]) + bytes([rgb[2], rgb[1], rgb[0]]) * 16)
        tex = emperor.run_import(p, dest, name)[0]
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP if name.endswith("_N") else unreal.TextureCompressionSettings.TC_MASKS)
        EAL.save_loaded_asset(tex)
        out[name] = tex
    return out


def materials(L, T):
    flat = unreal.load_asset("/Engine/EngineMaterials/FlatNormal")
    T.update(flat_emboss(L))
    M = {}
    # ---- skin; the library's textures are the master's defaults where they exist (a sampler takes its kind from
    # its default, and an instance may only put a texture of that kind in its place)
    ov = unreal.load_asset(MH + "/Optional/BodyTextures/T_Skin_V1_Body_BC")
    # (the body detail of scan Chr0011, a lean man: Chr0005's, used before, is a woman's, and its breasts' outlines,
    # laid on this male body's chest, made the retiarius read as a woman in the film's close shot at 66 s)
    bn = unreal.load_asset(MH + "/Optional/BodyTextures/SurfaceDetail/T_Chr0011_Body_N")
    micro = unreal.load_asset(MH + "/Lookdev_UHM/Skin/Textures/T_SkinMicroNormal") or unreal.load_asset(MH + "/Textures/T_SkinMicroNormal")
    for t in (ov, bn, micro):
        if t:
            log("library texture %s: srgb %s, %s" % (t.get_name(), t.get_editor_property("srgb"), t.get_editor_property("compression_settings")))
    if not (ov and bn and micro):
        log("MetaHuman library skin detail missing (MetaHumanCharacter plugin, Optional content): the body without it")
    if bn and bn.get_editor_property("compression_settings") != unreal.TextureCompressionSettings.TC_NORMALMAP:
        bn = None
    if micro and micro.get_editor_property("compression_settings") != unreal.TextureCompressionSettings.TC_NORMALMAP:
        micro = None
    skin = skin_master(L + "/M_Glad_Skin", T, flat, ov or unreal.load_asset("/Engine/EngineMaterials/DefaultDiffuse"), micro or flat)
    texs = {"BaseColor": T["T_Glad_Body_BC"], "Mask": T["T_Glad_Body_M"]}
    texs.update({k: v for k, v in (("Normal", bn),) if v})
    M["Skin_Body"] = instance(L + "/MI_Glad_SkinBody", skin, dict(OverlayStrength=0.8 if ov else 0.0, GIsBeard=0.0, RoughnessScale=0.60, MicroTile=55.0, MicroStrength=0.10), texs=texs)
    texs = {"BaseColor": T["T_Glad_Head_BC"], "Mask": T["T_Glad_Head_M"], "Roughness": T["T_Glad_Head_R"]}
    texs.update({k: v for k, v in (("Normal", T.get("T_Glad_HeadDetail_N")),) if v})
    M["Skin_Head"] = instance(L + "/MI_Glad_SkinHead", skin, dict(OverlayStrength=0.0, GIsBeard=1.0, RoughnessScale=1.0, MicroTile=30.0, MicroStrength=0.12), texs=texs)
    M.update({k: v for k, v in emperor.eyes_and_mouth(emperor.plain(L + "/M_Glad_Cartilage", (0.55, 0.25, 0.22, 1), rough=0.3)).items()
              if k in ("Teeth", "EyeLeft", "EyeRight", "Eyelashes", "Cartilage")})
    # ---- metal
    metal = metal_master(L + "/M_Glad_Metal", T)
    def emb(name):
        return {"EmbossHeight": T["T_Glad_Emb%s_H" % name], "EmbossNormal": T["T_Glad_Emb%s_N" % name]}
    K = {"MI_Glad_Bronze": instance(L + "/MI_Glad_Bronze", metal),
         "MI_Glad_BronzeSmooth": instance(L + "/MI_Glad_BronzeSmooth", metal, dict(Hammer=0.22, Roughness=0.36, Age=0.4)),
         "MI_Glad_BronzeHelmet": instance(L + "/MI_Glad_BronzeHelmet", metal, dict(Emboss=1.0), texs=emb("Helmet")),
         "MI_Glad_BronzeGreave": instance(L + "/MI_Glad_BronzeGreave", metal, dict(Emboss=1.0), texs=emb("Greave")),
         "MI_Glad_BronzeGalerus": instance(L + "/MI_Glad_BronzeGalerus", metal, dict(Emboss=1.0), texs=emb("Galerus")),
         "MI_Glad_BronzeBreast": instance(L + "/MI_Glad_BronzeBreast", metal, dict(Emboss=1.0), texs=emb("Breast")),
         "MI_Glad_BronzeParma": instance(L + "/MI_Glad_BronzeParma", metal, dict(Emboss=1.0, Roughness=0.40), texs=emb("Parma")),
         "MI_Glad_Belt": instance(L + "/MI_Glad_Belt", metal, dict(Emboss=1.0, Hammer=0.5, Roughness=0.5), dict(EmbossTile=(4.0, 1.0, 0.0, 0.0)), emb("Belt")),
         "MI_Glad_Iron": instance(L + "/MI_Glad_Iron", metal, dict(Roughness=0.48, Hammer=0.3, Age=0.6), dict(Base=(0.36, 0.37, 0.39), Tarnish=(0.06, 0.05, 0.045))),
         # a blade's ground bevels: polished, little hammering, kept bright (the edge catches the light)
         "MI_Glad_Steel": instance(L + "/MI_Glad_Steel", metal, dict(Roughness=0.16, Hammer=0.06, Age=0.2), dict(Base=(0.58, 0.59, 0.61), Tarnish=(0.20, 0.19, 0.18))),
         "MI_Glad_Lead": instance(L + "/MI_Glad_Lead", metal, dict(Roughness=0.62, Hammer=0.5, Age=0.8), dict(Base=(0.40, 0.41, 0.43), Tarnish=(0.22, 0.22, 0.23)))}
    # ---- cloth, leather, wood, bone, rope, horsehair
    cloth = cloth_master(L + "/M_Glad_Cloth", T)
    def det(name):
        return {"DetailMask": T["T_Glad_%s_M" % name], "DetailNormal": T["T_Glad_%s_N" % name]}
    def tile(name, u=1.0, v=1.0):
        return {"Tile": (u / PERIOD[name], v / PERIOD[name], 0.0, 0.0)}
    K["MI_Glad_Linen"] = instance(L + "/MI_Glad_Linen", cloth, dict(Roughness=0.88, NormalStrength=0.8, Folds=0.32, FoldTile=2.2), dict(Tint=(0.76, 0.70, 0.58), Var=(0.25, 0.30, 0.22), **tile("Linen")), det("Linen"))
    K["MI_Glad_Quilt"] = instance(L + "/MI_Glad_Quilt", cloth, dict(Roughness=0.9, NormalStrength=0.35, AO=0.9), dict(Tint=(0.58, 0.51, 0.39), Var=(0.10, 0.30, 0.30), **tile("Quilt")), det("Quilt"))
    K["MI_Glad_QuiltLegging"] = instance(L + "/MI_Glad_QuiltLegging", cloth, dict(Roughness=0.9, NormalStrength=1.0, AO=0.9), dict(Tint=(0.58, 0.51, 0.39), Var=(0.30, 0.45, 0.30), **tile("Quilt")), det("Quilt"))
    K["MI_Glad_Leather"] = instance(L + "/MI_Glad_Leather", cloth, dict(Roughness=0.58, Specular=0.45, NormalStrength=1.0), dict(Tint=(0.19, 0.105, 0.055), Var=(0.25, 0.35, 0.35), **tile("Leather")), det("Leather"))
    K["MI_Glad_Wood"] = instance(L + "/MI_Glad_Wood", cloth, dict(Roughness=0.62, Specular=0.4, NormalStrength=0.35), dict(Tint=(0.44, 0.31, 0.17), Var=(0.55, 0.25, 0.25), **tile("Wood")), det("Wood"))
    K["MI_Glad_Bone"] = instance(L + "/MI_Glad_Bone", cloth, dict(Roughness=0.45, Specular=0.5, NormalStrength=0.25), dict(Tint=(0.74, 0.67, 0.52), Var=(0.18, 0.10, 0.25), **tile("Wood", 2.0, 2.0)), det("Wood"))
    K["MI_Glad_Rope"] = instance(L + "/MI_Glad_Rope", cloth, dict(Roughness=0.92, NormalStrength=1.0, AO=0.5), dict(Tint=(0.50, 0.41, 0.26), Var=(0.45, 0.25, 0.30), Tile=(1.0 / 0.03, 1.0 / 0.011, 0.0, 0.0)), det("Rope"))
    K["MI_Glad_Horsehair"] = instance(L + "/MI_Glad_Horsehair", cloth, dict(Roughness=0.5, Specular=0.5, NormalStrength=1.0, AO=0.8), dict(Tint=(0.30, 0.025, 0.02), Var=(0.55, 0.35, 0.30), **tile("Hair")), det("Hair"))
    K["MI_Glad_Shield"] = shield_master(L + "/M_Glad_Shield", T)
    dust_master(L + "/M_Glad_Dust", T)
    cut = cloth_master(L + "/M_Glad_Cutout", T, cutout=True)
    K["MI_Glad_Net"] = instance(L + "/MI_Glad_Net", cut, dict(Roughness=0.92, NormalStrength=0.0, AO=0.6, CutoutGreen=0.0), dict(Tint=(0.50, 0.41, 0.26), Var=(0.0, 0.4, 0.0), **tile("Net")),
                                {"DetailMask": T["T_Glad_Net_M"], "Cutout": T["T_Glad_Net_M"]})
    K["MI_Glad_Feather"] = instance(L + "/MI_Glad_Feather", cut, dict(Roughness=0.6, NormalStrength=0.0, AO=0.3, CutoutGreen=1.0, Dust=0.0), dict(Tint=(0.85, 0.83, 0.78), Var=(1.0, 0.0, 0.0), Tile=(1.0, 1.0, 0.0, 0.0)),
                                    {"DetailMask": T["T_Glad_Feather_M"], "Cutout": T["T_Glad_Feather_M"]})
    return M, K


def assign_kit(meshes, K):
    n = 0
    for name, mesh in meshes.items():
        for i, sm in enumerate(mesh.get_editor_property("static_materials")):
            slot = str(sm.get_editor_property("material_slot_name"))
            want = KIT_SLOTS.get(slot) or next((v for k, v in KIT_SLOTS.items() if slot.startswith(k)), None)
            if want is None:
                continue                                                 # an old flat piece: one default slot
            if isinstance(want, tuple):
                want = next((w[1] for w in want[:-1] if w[0] in name + "."), want[-1])
            mesh.set_material(i, K[want])
            n += 1
        EAL.save_loaded_asset(mesh)
    log("kit: %d pieces, %d slots dressed" % (len(meshes), n))


def build(dest):
    """Everything of the real look, into dest (/Game/Runtime/Gladiators): SK_Gladiator, Kit/, Look/."""
    L = dest + "/Look"
    for d in (L, dest + "/Kit"):                 # afresh: a re-import keeps a mesh's old material slots beside the new
        if EAL.does_directory_exist(d):
            EAL.delete_directory(d)
    unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 0")     # the FBX importer's options
    try:
        T = textures(L)
        M, K = materials(L, T)
        sk = body(dest)
        emperor.assign(sk, M)
        assign_kit(kit(dest + "/Kit"), K)
        grooms(L)
    finally:
        unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX 1")
    log("look built: %d skin and eye materials, %d kit materials" % (len(M), len(K)))

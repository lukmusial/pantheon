"""Material graphs shared by the Pantheon and the Colosseum (imported by their ue/scripts/build_scene.py
and the other level scripts).

- build_stone_master: world-aligned (triplanar) colour, roughness and normal maps with large-scale
  colour variation; two-sided because the Blender shells have mixed winding. ashlar=True adds the
  masonry joints drawn from the mesh UVs (the Colosseum's blender/kit.py writes them).
- build_painted_master: UV-mapped painting (fresco or painted decoration) with matte roughness.
- build_flame: unlit additive camera-facing flame playing a flipbook rendered from a fluid simulation
  (shared/blender/render_fire_flipbook.py).
- build_flicker: light function that makes the fire lights flicker.
- build_statue_master: marble with subsurface scattering; vertex colour paints over it
  (RGB = paint colour, A = coverage, written by shared/blender/paint_statues.py). look="pantheon"
  (indoor statues, eyes that can follow the visitor) or look="colosseum" (statues in the sun).
- The Colosseum's ground, road, foliage, garland, banner and ghost-skin masters follow build_statue_master.

The options default to what the Pantheon used before the two projects shared this file, so its graphs are
unchanged; the Colosseum passes ashlar=True and look="colosseum" to get its own.
"""

import unreal

assets = unreal.EditorAssetLibrary
mel = unreal.MaterialEditingLibrary
tools = unreal.AssetToolsHelpers.get_asset_tools()

WAT = "/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedTexture.WorldAlignedTexture"
WAN = "/Engine/Functions/Engine_MaterialFunctions01/Texturing/WorldAlignedNormal.WorldAlignedNormal"
# the Noise expression's input pin is not reachable from Python in 5.9; a panned noise texture instead
NOISE_TEX = "/Engine/Functions/Engine_MaterialFunctions02/ExampleContent/Textures/LowResBlurredNoise"


def noise_sample(g, uv_expr, x, y):
    """R channel of the engine's blurred noise texture at the given UVs (0..1)."""
    tex = g.expr(unreal.MaterialExpressionTextureSample, x, y, texture=unreal.load_asset(NOISE_TEX))
    g.connect(uv_expr, "", tex, "UVs")
    return g.mask(tex, x + 200, y, a_out="R")


def log(msg):
    unreal.log("PANTHEON " + msg)


class Graph:
    """Small helper around MaterialEditingLibrary."""

    def __init__(self, mat):
        self.mat = mat

    def expr(self, cls, x, y, **props):
        e = mel.create_material_expression(self.mat, cls, x, y)
        for k, v in props.items():
            e.set_editor_property(k, v)
        return e

    def connect(self, a, out, b, inp):
        if not mel.connect_material_expressions(a, out, b, inp):
            log("connect failed in %s: %s.%s -> %s.%s" % (self.mat.get_name(), a.get_name(), out, b.get_name(), inp))

    def out(self, e, prop, name=""):
        if not mel.connect_material_property(e, name, prop):
            log("output failed in %s: %s -> %s" % (self.mat.get_name(), e.get_name(), prop))

    def scalar(self, name, value, x, y):
        return self.expr(unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=value)

    def vector(self, name, rgb, x, y):
        return self.expr(unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                         default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))

    def const(self, value, x, y):
        return self.expr(unreal.MaterialExpressionConstant, x, y, r=value)

    def op(self, cls, a, b, x, y, a_out="", b_out=""):
        e = self.expr(cls, x, y)
        self.connect(a, a_out, e, "A")
        self.connect(b, b_out, e, "B")
        return e

    def mul(self, a, b, x, y, a_out="", b_out=""):
        return self.op(unreal.MaterialExpressionMultiply, a, b, x, y, a_out, b_out)

    def add(self, a, b, x, y, a_out="", b_out=""):
        return self.op(unreal.MaterialExpressionAdd, a, b, x, y, a_out, b_out)

    def append(self, a, b, x, y):
        return self.op(unreal.MaterialExpressionAppendVector, a, b, x, y)

    def lerp(self, a, b, alpha, x, y, a_out="", b_out="", alpha_out=""):
        e = self.expr(unreal.MaterialExpressionLinearInterpolate, x, y)
        self.connect(a, a_out, e, "A")
        self.connect(b, b_out, e, "B")
        self.connect(alpha, alpha_out, e, "Alpha")
        return e

    def unary(self, cls, a, x, y, a_out=""):
        e = self.expr(cls, x, y)
        self.connect(a, a_out, e, "")
        return e

    def mask(self, a, x, y, r=True, g=False, b=False, a_out=""):
        e = self.expr(unreal.MaterialExpressionComponentMask, x, y, r=r, g=g, b=b, a=False)
        self.connect(a, a_out, e, "")
        return e


def fresh_material(path):
    folder, name = path.rsplit("/", 1)
    if assets.does_asset_exist(path):
        mat = unreal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = tools.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    return mat


def finish(mat):
    mel.recompile_material(mat)
    assets.save_loaded_asset(mat)
    return mat


def world_tex(g, param, default, fn, x, y, size):
    tex = g.expr(unreal.MaterialExpressionTextureObjectParameter, x, y, parameter_name=param, texture=default)
    call = g.expr(unreal.MaterialExpressionMaterialFunctionCall, x + 350, y)
    call.set_material_function(fn)
    g.connect(tex, "", call, "TextureObject")
    g.connect(size, "", call, "TextureSize")
    return call


def relief_normal(g, ncall, strength, x, y):
    """The world normal for a world-aligned normal map (ncall: a WorldAlignedNormal call): the
    vertex normal tilted by the map's sideways part only, normalize(N + s * (W - (W.N) N)).

    Blending the map's output straight into the vertex normal (lerp) went wrong on every face that
    looks down -X or -Y: there the function's normal points the other way, so at strength 0.5 the
    two cancelled and the normal came out pointing up, and at 1.0 it pointed into the wall. Such
    faces were shaded as if they faced elsewhere and caught the light of fires behind them (user,
    2026-11-24: the door braziers glowed on the outside of the bronze door frame). Taking only the
    part across the vertex normal keeps the relief and can never turn a face round."""
    vn = g.expr(unreal.MaterialExpressionVertexNormalWS, x, y + 100)
    d = g.op(unreal.MaterialExpressionDotProduct, ncall, vn, x + 200, y, a_out="XYZ Texture")
    across = g.op(unreal.MaterialExpressionSubtract, ncall, g.mul(d, vn, x + 350, y + 60), x + 500, y,
                  a_out="XYZ Texture")
    tilted = g.add(vn, g.mul(across, strength, x + 650, y), x + 800, y + 60)
    return g.unary(unreal.MaterialExpressionNormalize, tilted, x + 950, y + 60)


def _ashlar(g, base):
    """The Colosseum's masonry joints, multiplied into the stone colour (build_stone_master(ashlar=True))."""
    # Ashlar from the mesh's UVs (metres along the ring and up the wall, blender/kit.py): running bond, each block
    # a little lighter or darker. UVs below -500 mark parts without joints. The line keeps its darkness but
    # widens to a pixel with distance, so it fades instead of flickering.
    ash = g.expr(unreal.MaterialExpressionCustom, 3600, 640, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3, code="""
if (UV.x < -500.0 || Mix <= 0.0) return float3(0.0, 0.5, 0.0);
float row = floor(UV.y / H);
float u = UV.x + W * (0.5 * frac(row * 0.5) * 2.0 + 0.22 * frac(sin(row * 12.9898) * 43758.5453));
float col = floor(u / W);
float du = (0.5 - abs(frac(u / W) - 0.5)) * W, dv = (0.5 - abs(frac(UV.y / H) - 0.5)) * H;
float fu = max(fwidth(UV.x), 1e-5), fv = max(fwidth(UV.y), 1e-5);
float lu = saturate(1.0 - (du - 0.5 * L) / max(fu, 0.25 * L)) * saturate(L / fu);
float lv = saturate(1.0 - (dv - 0.5 * L) / max(fv, 0.25 * L)) * saturate(L / fv);
float4 rnd = frac(sin(dot(float2(row, col), float2(127.1, 311.7)) + float4(0.0, 1.7, 3.1, 5.9)) * 43758.5453);
// holes hacked out around the joints for the iron clamps, one block in 1 / Holes
float hole = 0.0;
if (rnd.y < Holes)
{
    float2 c = float2(W * (0.08 + 0.84 * rnd.z), H * (rnd.w < 0.5 ? 0.10 : 0.90));
    float2 q = float2(frac(u / W) * W, frac(UV.y / H) * H) - c;
    float r = 0.035 + 0.050 * rnd.x + 0.008 * sin(atan2(q.y, q.x) * 2.0 + rnd.z * 40.0);
    hole = saturate((r - length(q * float2(1.0, 0.8))) / max(0.035, max(fu, fv)) + 0.5) * saturate(0.08 / max(fu, fv));
}
// single blocks smaller than a pixel would glitter: fade to their average
return float3(max(lu, lv) * Mix, lerp(0.5, rnd.x, saturate(0.7 * H / fv - 0.4) * saturate(0.7 * W / fu - 0.4)), hole);""")
    pins = []
    for n in ("UV", "W", "H", "L", "Mix", "Holes"):
        pin = unreal.CustomInput()
        pin.set_editor_property("input_name", n)
        pins.append(pin)
    ash.set_editor_property("inputs", pins)
    g.connect(g.expr(unreal.MaterialExpressionTextureCoordinate, 3300, 640), "", ash, "UV")
    for n, name, v, y in (("W", "AshlarWidth", 1.7, 700), ("H", "AshlarHeight", 0.6, 760), ("L", "AshlarLine", 0.010, 820), ("Mix", "AshlarMix", 0.0, 880), ("Holes", "HoleAmount", 0.0, 940)):
        g.connect(g.scalar(name, v, 3300, y), "", ash, n)
    ash_line, ash_rnd = g.mask(ash, 3750, 640), g.mask(ash, 3750, 720, r=False, g=True)
    ash_shade = g.add(g.const(1.0, 3750, 800), g.mul(g.add(ash_rnd, g.const(-0.5, 3750, 860), 3900, 760), g.scalar("AshlarVariation", 0.16, 3750, 920), 4050, 780), 4200, 760)
    base = g.mul(g.mul(base, ash_shade, 4350, 300), g.lerp(g.const(1.0, 4050, 600), g.scalar("AshlarLineShade", 0.42, 4050, 640), ash_line, 4200, 560), 4500, 300)
    base = g.mul(base, g.lerp(g.const(1.0, 4350, 600), g.const(0.20, 4350, 640), g.mask(ash, 3750, 1000, r=False, b=True), 4500, 560), 4650, 300)
    return base


# --------------------------------------------------------------------------
# The upgraded stone surface (build_stone_master(fx=...), build_statue_master(maps=...)): Megascans-style
# texture sets (B colour, N normal, ORM occlusion/roughness/metal, H height) sampled by one Custom node.
# --------------------------------------------------------------------------
# What it does, each part switched by its parameters (0 turns it off):
# - Projection 0 world-aligned (triplanar; projections under 2 % weight are skipped), 1 the mesh's UVs in metres
#   (blender/kit.py writes them for parts with joints; parts without fall back to 0), 2 one projection along
#   each face (flat-faced buildings and roofs: the tiles run down the slope whatever the building's yaw).
# - BlockRotate / BlockFlip / BlockShift: with Projection 1 every ashlar block (the joints' running bond) gets
#   its own piece of the texture, turned by up to BlockRotate degrees, half of them by 180, so the repeat breaks.
# - MacroAmount / MacroHue at MacroScale cm: brightness and warmth drifting with a separate noise.
# - AOAmount: occlusion from the ORM map (to the AO output; CavityShade of it darkens the colour too; the
#   joints' occlusion goes to the AO output and, by JointShade alone, to the colour: not twice).
# - JointDepth (m) and JointBevel (m): the ashlar joints cut in, with chamfers that bend the normal and an
#   occlusion (JointAO) inside; they fade when a chamfer is smaller than a pixel.
# - Roughness from ORM green, or an ambientCG roughness map (RoughnessMapOn; the defaults give the old
#   0.6..1.4 x Roughness), scaled so RoughMean reads as Roughness, varied by noise (RoughVar), raised in
#   the cavities (CavityRough) and by the slab's vertex colour (SlabRough).
# - EdgeWear: where the vertex normal leans off the face (the bevels kit.py cuts on steps, cornices, seat
#   fronts), lighter and smoother stone, broken up by noise.
# - InstanceVar, CornerDark, EaveDark: per-building colour and texture offset (instanced houses), dirt down the
#   vertical corners and under the eaves, from the mesh's local bounds.
# - Desktop only (feature level SM5 and up; the browser's mobile renderer skips them): ParallaxDepth (cm) of
#   parallax occlusion from the H map within ParallaxFade cm, and a fine detail normal (the set's own normal
#   map at DetailTile cm) that fades in under DetailFade cm.
# - ColourSaturation / ColourContrast: the set's colour pushed from its own grey (saturation, brightness kept)
#   and its brightness from the set's mean (contrast); 1 and 1 leave it as scanned. The brick set's red bricks and
#   grey mortar are nearly equally bright, so its courses only read with more saturation; the marble's swirls
#   read as sand ripples unless their contrast is lowered.
STONE_FX = r"""
float3 Pw = P;
float3 n0 = normalize(VN);
float3 vv = CAM - Pw; float dist = length(vv); float3 V = vv / max(dist, 1e-3);
float3 dp1 = ddx(Pw), dp2 = ddy(Pw);
float3 fn = cross(dp1, dp2); fn = dot(fn, fn) > 1e-12 ? normalize(fn) : n0; if (dot(fn, n0) < 0.0) fn = -fn;
float S = max(Tile, 1.0);
float rnd = PIR;
float3 Po = Pw + InstanceVar * float3(rnd * 5113.0, frac(rnd * 7.31) * 4271.0, 0.0);
bool hasUV = UV.x > -500.0;
float row = floor(UV.y / AH);
float ub = UV.x + AW * (frac(row * 0.5) + 0.22 * frac(sin(row * 12.9898) * 43758.5453));
float colb = floor(ub / AW);
float4 br = frac(sin(dot(float2(row, colb), float2(127.1, 311.7)) + float4(0.0, 1.7, 3.1, 5.9)) * 43758.5453);
float2 du1 = ddx(UV), du2 = ddy(UV);
float3 c2 = cross(dp2, fn), c1 = cross(fn, dp1);
float3 Tu = c2 * du1.x + c1 * du2.x, Bu = c2 * du1.y + c1 * du2.y;
Tu = dot(Tu, Tu) > 1e-20 ? normalize(Tu) : float3(1.0, 0.0, 0.0);
Bu = dot(Bu, Bu) > 1e-20 ? normalize(Bu) : float3(0.0, 0.0, 1.0);

float2 uvs[3]; float3 Ts[3]; float3 Bs[3]; float ws[3];
float3 aw = pow(abs(n0), TriSharp); aw /= (aw.x + aw.y + aw.z);
uvs[0] = float2(Po.y, -Po.z) / S; Ts[0] = float3(0.0, 1.0, 0.0); Bs[0] = float3(0.0, 0.0, -1.0); ws[0] = aw.x;
uvs[1] = float2(Po.x, -Po.z) / S; Ts[1] = float3(1.0, 0.0, 0.0); Bs[1] = float3(0.0, 0.0, -1.0); ws[1] = aw.y;
uvs[2] = float2(Po.x, Po.y) / S;  Ts[2] = float3(1.0, 0.0, 0.0); Bs[2] = float3(0.0, 1.0, 0.0);  ws[2] = aw.z;
if (Projection > 0.5 && Projection < 1.5 && hasUV)
{
    float a = (br.x - 0.5) * 2.0 * BlockRotate * 0.0174533 + (br.y < 0.5 ? 0.0 : 3.14159265 * BlockFlip);
    float ca = cos(a), sa = sin(a);
    float2 q = float2(UV.x, -UV.y) * 100.0 / S;
    uvs[0] = float2(ca * q.x - sa * q.y, sa * q.x + ca * q.y) + br.zw * 13.0 * BlockShift + rnd * 7.0;
    Ts[0] = ca * Tu + sa * Bu; Bs[0] = sa * Tu - ca * Bu;
    ws[0] = 1.0; ws[1] = 0.0; ws[2] = 0.0;
}
else if (Projection > 1.5)
{
    float3 T2 = abs(n0.z) > 0.97 ? float3(1.0, 0.0, 0.0) : normalize(float3(-n0.y, n0.x, 0.0));
    float3 B2 = abs(n0.z) > 0.97 ? float3(0.0, 1.0, 0.0) : -cross(n0, T2);
    uvs[0] = float2(dot(Po, T2), dot(Po, B2)) / S; Ts[0] = T2; Bs[0] = B2;
    ws[0] = 1.0; ws[1] = 0.0; ws[2] = 0.0;
}
int dom = ws[0] >= ws[1] ? (ws[0] >= ws[2] ? 0 : 2) : (ws[1] >= ws[2] ? 1 : 2);
[unroll] for (int a_ = 0; a_ < 3; a_++) uvs[a_].y *= TexAspect;      // sets twice as wide as high: 2

float pomD = 0.0, dfade = 0.0;
#if FEATURE_LEVEL >= FEATURE_LEVEL_SM5
pomD = ParallaxDepth * saturate((ParallaxFade - dist) / (0.3 * ParallaxFade));
dfade = DetailStrength * saturate((DetailFade - dist) / 150.0);
#endif
float3 col = 0.0, orm = 0.0, nsum = 0.0; float wsum = 0.0;
float hk = 1.0 / max(HHi - HLo, 0.01);     // the set's height range stretched to 0..1 (HeightLo..HeightHi)
float2 uvdom = uvs[dom]; float3 Tdom = Ts[dom], Bdom = Bs[dom];
[unroll] for (int i = 0; i < 3; i++)
{
    float2 uv = uvs[i]; float2 g1 = ddx(uv), g2 = ddy(uv);
    if (ws[i] > 0.02)
    {
        if (pomD > 0.0 && i == dom)
        {
            float3 vt = float3(dot(V, Ts[i]), dot(V, Bs[i]), max(dot(V, n0), 0.2));
            float2 st = -vt.xy / vt.z * (pomD / S);
            st.y *= TexAspect;
            float nst = lerp(14.0, 6.0, vt.z);
            float d = 0.0, dprev = 0.0;
            float hcur = saturate((TexH.SampleGrad(TexHSampler, uv, g1, g2).r - HLo) * hk), hprev = hcur;
            [loop] for (int s = 0; s < 14; s++)
            {
                if (s >= nst || d >= 1.0 - hcur) break;
                dprev = d; hprev = hcur; d += 1.0 / nst;
                hcur = saturate((TexH.SampleGrad(TexHSampler, uv + st * d, g1, g2).r - HLo) * hk);
            }
            float a1 = (1.0 - hcur) - d, a0 = (1.0 - hprev) - dprev;
            uv += st * lerp(dprev, d, saturate(a0 / max(a0 - a1, 1e-4)));
            uvdom = uv;
        }
        float3 cb = TexB.SampleGrad(TexBSampler, uv, g1, g2).rgb;
        float2 tn = TexN.SampleGrad(TexNSampler, uv, g1, g2).xy * 2.0 - 1.0;
        float3 o = TexO.SampleGrad(TexOSampler, uv, g1, g2).rgb;
        if (RMapOn > 0.5) o.g *= TexR.SampleGrad(TexRSampler, uv, g1, g2).r;      // an ambientCG set's roughness map
        col += ws[i] * cb; orm += ws[i] * o; nsum += ws[i] * (tn.x * Ts[i] + tn.y * Bs[i]); wsum += ws[i];
    }
}
col /= max(wsum, 1e-3); orm /= max(wsum, 1e-3); nsum /= max(wsum, 1e-3);
float2 duv = uvdom * (S / max(DetailTile, 1.0)) + 0.37; float2 dg1 = ddx(duv), dg2 = ddy(duv);
if (dfade > 0.001)
{
    float2 dn = TexN.SampleGrad(TexNSampler, duv, dg1, dg2).xy * 2.0 - 1.0;
    nsum += dfade * (dn.x * Tdom + dn.y * Bdom);
    // the colour's own grain at the detail scale, as a brightness ratio to the set's mean (its last mip)
    float3 dc = TexB.SampleGrad(TexBSampler, duv, dg1, dg2).rgb, mc = TexB.SampleLevel(TexBSampler, duv, 12.0).rgb;
    col *= lerp(1.0, clamp(dot(dc, 0.333) / max(dot(mc, 0.333), 1e-3), 0.4, 1.6), DetailColour * dfade / max(DetailStrength, 1e-3));
}
if (abs(ColSat - 1.0) + abs(ColCon - 1.0) > 0.001)
{
    float lm = max(dot(TexB.SampleLevel(TexBSampler, uvdom, 12.0).rgb, 0.333), 1e-3);     // the set's mean (its last mip)
    float lc = max(dot(col, 0.333), 1e-4);
    col = max(lc + (col - lc) * ColSat, 0.0) * (max(lm + (lc - lm) * ColCon, 0.0) / lc);
}
// height at the (parallax-shifted) dominant projection: pores, and dirt in the low parts
float hfin = saturate((TexH.SampleGrad(TexHSampler, uvdom, ddx(uvs[dom]), ddy(uvs[dom])).r - HLo) * hk);

float2 mp = Pw.xy + Pw.zz * float2(0.61, -0.47);
// explicit gradients: ray tracing hit shaders have no implicit ones
float2 mg1 = ddx(mp), mg2 = ddy(mp); float ms1 = 1.0 / max(MacroScale, 1.0), ms2 = 1.0 / max(MacroScale * 0.23, 1.0);
float m1 = TexNoise.SampleGrad(TexNoiseSampler, mp * ms1, mg1 * ms1, mg2 * ms1).r;
float m2 = TexNoise.SampleGrad(TexNoiseSampler, mp * ms2 + 0.41, mg1 * ms2, mg2 * ms2).r;
float n3 = TexNoise.SampleGrad(TexNoiseSampler, mp / 23.0 + 0.77, mg1 / 23.0, mg2 / 23.0).r;
float macro = 1.0 + MacroAmount * ((m1 - 0.5) * 1.6 + (m2 - 0.5) * 0.8);
float3 hue = 1.0 + MacroHue * (m1 - 0.5) * float3(1.0, 0.2, -1.0);

float3 njoint = 0.0; float jao = 1.0;
if (hasUV && JointDepth > 0.0 && AMix > 0.0)
{
    float fu = frac(ub / AW), fv = frac(UV.y / AH);
    float du = (0.5 - abs(fu - 0.5)) * AW, dv = (0.5 - abs(fv - 0.5)) * AH;
    float dd = min(du, dv);
    float t = saturate((dd - 0.5 * AL) / max(JointBevel, 1e-4));
    float sm = t * t * (3.0 - 2.0 * t);
    float slope = JointDepth * 6.0 * t * (1.0 - t) / max(JointBevel, 1e-4);
    float px = max(max(fwidth(UV.x), fwidth(UV.y)), 1e-5);
    float vis = saturate(JointBevel / px - 0.5) * AMix;
    float3 dir = du < dv ? -sign(fu - 0.5) * Tu : -sign(fv - 0.5) * Bu;
    njoint = -slope * vis * dir;
    // occlusion in the joint and the inner half of the chamfer only: a fine dark line, not a band
    float jt = saturate((dd - 0.5 * AL) / max(0.5 * JointBevel, 1e-4));
    jao = lerp(1.0, 1.0 - JointAO, (1.0 - jt * jt * (3.0 - 2.0 * jt)) * saturate(AL / px) * AMix);
}
float3 side = nsum * NS + njoint;
side -= dot(side, n0) * n0;
FxNormal = normalize(n0 + side);

float wear = saturate((1.0 - saturate(dot(n0, fn)) - 0.02) * 12.0) * EdgeWear * smoothstep(0.35, 0.6, n3 + (dot(col, 0.33) - 0.4));
float3 iv = 1.0;
if (InstanceVar > 0.0)
{
    float r2 = frac(rnd * 13.71);
    iv = (1.0 + InstanceVar * (rnd - 0.5) * 1.2) * (1.0 + InstanceVar * 0.6 * (r2 - 0.5) * float3(1.0, 0.1, -1.0));
}
float occ = 1.0;
if (CornerDark + EaveDark > 0.0 && abs(n0.z) < 0.6)
{
    // distances clamped at 0: a position outside the bounds (e.g. bounds not in the instance's space) must not
    // blow the exponentials up (that turned the city's houses black)
    float dx = max(min(LP.x - BMin.x, BMax.x - LP.x), 0.0), dy = max(min(LP.y - BMin.y, BMax.y - LP.y), 0.0);
    occ = (1.0 - CornerDark * exp(-max(dx, dy) / 70.0)) * (1.0 - EaveDark * exp(-max(BMax.z - LP.z, 0.0) / 110.0));
    occ = clamp(occ, 0.3, 1.0);
}
float aomap = lerp(1.0, orm.r, AOAmount);
float ao = aomap * jao;
float pore = saturate((PoreLevel - hfin) / 0.08) * PoreShade;
// grime (the ruin): settles in the low parts of the height map and the occluded ones, in patches, more on the
// faces that look up and near the ground of each storey (the joints' rows)
float gpatch = smoothstep(0.35, 0.75, m1 * 0.55 + n3 * 0.45 + 0.15 * (m2 - 0.5));
float gcav = saturate((1.0 - hfin) * 1.4 + (1.0 - ao) * 1.5);
float grime = Grime * saturate(gpatch * (0.45 + 0.55 * gcav) + 0.35 * saturate(n0.z) * gpatch);
FxAO = ao;
float rough = Roughness * lerp(1.0, orm.g / max(RoughMean, 0.05), RoughTex);
rough *= 1.0 + RoughVar * ((m2 - 0.5) * 1.5 + (n3 - 0.5));
rough += CavityRough * (1.0 - ao);
rough *= lerp(1.0 - SlabRough, 1.0 + SlabRough, VC.g);
rough = lerp(rough, rough * 0.72, wear);
rough += 0.25 * grime + 0.2 * pore;
FxRough = clamp(rough, 0.04, 1.0);
float3 c = col * macro * hue * iv * occ * lerp(1.0, aomap, CavityShade) * lerp(1.0, jao, JointShade) * (1.0 - pore) * (1.0 + 0.22 * wear);
c = lerp(c, c * float3(0.50, 0.46, 0.38), grime);
return max(c, 0.0);
"""

# name in the HLSL -> (parameter, default); the ashlar's names are shared with _ashlar
STONE_FX_SCALARS = (("Projection", "Projection", 0.0), ("TriSharp", "TriplanarSharpness", 4.0), ("AW", "AshlarWidth", 1.7),
                    ("AH", "AshlarHeight", 0.6), ("AL", "AshlarLine", 0.010), ("AMix", "AshlarMix", 0.0),
                    ("BlockRotate", "BlockRotate", 0.0), ("BlockFlip", "BlockFlip", 0.0), ("BlockShift", "BlockShift", 0.0),
                    ("MacroAmount", "MacroAmount", 0.12), ("MacroScale", "MacroScale", 900.0), ("MacroHue", "MacroHue", 0.05),
                    ("DetailTile", "DetailTile", 45.0), ("DetailStrength", "DetailStrength", 0.5), ("DetailFade", "DetailFade", 400.0),
                    ("ParallaxDepth", "ParallaxDepth", 0.0), ("ParallaxFade", "ParallaxFade", 1500.0),
                    ("JointDepth", "JointDepth", 0.0), ("JointBevel", "JointBevel", 0.02), ("JointAO", "JointAO", 0.5),
                    ("NS", "NormalStrength", 1.0), ("Roughness", "Roughness", 0.8), ("RoughMean", "RoughMean", 0.5),
                    ("RoughTex", "RoughTexture", 0.4), ("RoughVar", "RoughVar", 0.15), ("CavityRough", "CavityRough", 0.15),
                    ("SlabRough", "SlabRough", 0.12), ("AOAmount", "AOAmount", 1.0), ("CavityShade", "CavityShade", 0.35),
                    ("EdgeWear", "EdgeWear", 0.0), ("InstanceVar", "InstanceVar", 0.0), ("CornerDark", "CornerDark", 0.0),
                    ("EaveDark", "EaveDark", 0.0), ("TexAspect", "TexAspect", 1.0), ("RMapOn", "RoughnessMapOn", 1.0),
                    ("HLo", "HeightLo", 0.0), ("HHi", "HeightHi", 1.0), ("PoreShade", "PoreShade", 0.0), ("PoreLevel", "PoreLevel", 0.15),
                    ("JointShade", "JointShade", 0.0), ("DetailColour", "DetailColour", 0.0), ("Grime", "GrimeCavity", 0.0),
                    ("ColSat", "ColourSaturation", 1.0), ("ColCon", "ColourContrast", 1.0))


def _custom_outputs(e, outs):
    """Extra outputs of a Custom node (name, type): the code assigns them by name."""
    pins = []
    for n, kind in outs:
        o = unreal.CustomOutput()
        o.set_editor_property("output_name", n)
        o.set_editor_property("output_type", kind)
        pins.append(o)
    e.set_editor_property("additional_outputs", pins)


def _stone_fx(g, tile, white, flat):
    """The STONE_FX node (see above): main output the colour before tint, outputs FxNormal, FxRough, FxAO."""
    x = -2600
    ins = {"P": (g.expr(unreal.MaterialExpressionWorldPosition, x, -900), ""),
           "VN": (g.expr(unreal.MaterialExpressionVertexNormalWS, x, -800), ""),
           "CAM": (g.expr(unreal.MaterialExpressionCameraPositionWS, x, -700), ""),
           "UV": (g.expr(unreal.MaterialExpressionTextureCoordinate, x, -600), ""),
           "VC": (g.expr(unreal.MaterialExpressionVertexColor, x, -500), ""),
           "PIR": (g.expr(unreal.MaterialExpressionPerInstanceRandom, x, -400), ""),
           "LP": (g.expr(unreal.MaterialExpressionLocalPosition, x, -300), ""),
           "Tile": (tile, "")}
    # the mesh's own bounds, in the space LocalPosition uses for each instance (ObjectLocalBounds is the whole
    # instanced component's)
    bounds = g.expr(unreal.MaterialExpressionPreSkinnedLocalBounds, x, -200)
    ins["BMin"], ins["BMax"] = (bounds, "Min"), (bounds, "Max")
    for i, (n, param, default) in enumerate((("TexB", "Albedo", white), ("TexN", "NormalMap", flat), ("TexO", "ORMMap", white),
                                             ("TexH", "HeightMap", white), ("TexR", "RoughnessMap", white))):
        ins[n] = (tex_param(g, param, default, None, x, -100 + 100 * i), "")
    ins["TexNoise"] = (g.expr(unreal.MaterialExpressionTextureObject, x, 300, texture=unreal.load_asset(NOISE_TEX)), "")
    for i, (n, param, v) in enumerate(STONE_FX_SCALARS):
        ins[n] = (g.scalar(param, v, x - 300, -900 + 60 * i), "")
    e = custom_node(g, STONE_FX, unreal.CustomMaterialOutputType.CMOT_FLOAT3, ins, -2000, -400, "StoneSurface")
    _custom_outputs(e, (("FxNormal", unreal.CustomMaterialOutputType.CMOT_FLOAT3), ("FxRough", unreal.CustomMaterialOutputType.CMOT_FLOAT1),
                        ("FxAO", unreal.CustomMaterialOutputType.CMOT_FLOAT1)))
    return e


def build_stone_master(path, ashlar=False, fx=False):
    """fx=True: the STONE_FX surface (texture sets with ORM and height, see above) in place of the three
    world-aligned maps; the colouring, slab variation, joints and weathering below stay. False (the default,
    the Pantheon's): the graph is exactly the one it was before fx existed."""
    mat = fresh_material(path)
    g = Graph(mat)
    white = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    flat = unreal.load_asset("/Engine/EngineMaterials/DefaultNormal")
    wat_fn, wan_fn = unreal.load_asset(WAT), unreal.load_asset(WAN)
    tile = g.scalar("TileSize", 200.0, -1700, 0)

    if fx:
        albedo, a_out = _stone_fx(g, tile, white, flat), ""
        macro_m = g.const(1.0, -800, -170)          # the surface node varies the colour itself
    else:
        albedo, a_out = world_tex(g, "Albedo", white, wat_fn, -1600, -400, tile), "XYZ Texture"
        # large-scale variation: the same texture at 7x the tile size, as a brightness modulation
        big = g.mul(tile, g.const(7.0, -1700, -200), -1600, -200)
        macro = world_tex(g, "Albedo", white, wat_fn, -1600, -150, big)
        macro_l = g.mask(macro, -1000, -150, a_out="XYZ Texture")
        macro_m = g.lerp(g.const(0.86, -900, -220), g.const(1.12, -900, -190), macro_l, -800, -170)
    tint = g.vector("BaseColor", (1.0, 1.0, 1.0), -1000, -550)
    bright = g.scalar("Brightness", 1.0, -1000, -470)
    c1 = g.mul(albedo, tint, -800, -450, a_out=a_out)
    c2 = g.mul(c1, bright, -650, -430)
    c3 = g.mul(c2, macro_m, -520, -400)
    tinted = g.unary(unreal.MaterialExpressionSaturate, c3, -380, -400)

    # Stone recolouring: the texture's own light/dark pattern drives a ground colour and a vein (or
    # speck) colour, so each stone gets its real colours (e.g. pavonazzetto: white with violet veins)
    lum = g.expr(unreal.MaterialExpressionDotProduct, -760, -760)
    g.connect(albedo, a_out, lum, "A")
    g.connect(g.expr(unreal.MaterialExpressionConstant3Vector, -900, -700,
                     constant=unreal.LinearColor(0.299, 0.587, 0.114, 1.0)), "", lum, "B")
    # texture samples arrive linear; the thresholds were measured on the sRGB files, so compare in sRGB
    lum_lin = lum
    lum = g.expr(unreal.MaterialExpressionPower, -680, -700)
    g.connect(lum_lin, "", lum, "Base")
    g.connect(g.const(0.4545, -800, -640), "", lum, "Exponent")
    level = g.scalar("VeinLevel", 0.6, -900, -860)
    invert = g.scalar("VeinInvert", 0.0, -900, -930)
    diff = g.op(unreal.MaterialExpressionSubtract, level, lum, -620, -820)
    sign = g.op(unreal.MaterialExpressionSubtract, g.const(1.0, -760, -980),
                g.mul(invert, g.const(2.0, -760, -1040), -640, -980), -520, -960)
    mask = g.unary(unreal.MaterialExpressionSaturate,
                   g.mul(g.mul(diff, sign, -470, -860), g.scalar("VeinContrast", 6.0, -620, -1100), -360, -900),
                   -240, -900)
    veined = g.lerp(g.vector("GroundColor", (0.9, 0.88, 0.84), -400, -1200),
                    g.vector("VeinColor", (0.4, 0.38, 0.36), -400, -1120), mask, -120, -1000)
    ratio = g.op(unreal.MaterialExpressionDivide, lum, g.scalar("TexMedian", 0.7, -620, -1250), -470, -1200)
    detail = g.lerp(g.const(1.0, -360, -1300), ratio, g.scalar("DetailAmount", 0.5, -360, -1360), -220, -1250)
    vc = g.mul(g.mul(veined, detail, 0, -1050), macro_m, 120, -950)
    base = g.lerp(tinted, g.unary(unreal.MaterialExpressionSaturate, vc, 240, -950),
                  g.scalar("VeinMix", 0.0, 120, -800), 360, -600)
    # Per-slab variation: blender/build_pantheon.py gives every separate block or slab a random vertex
    # colour (R, G). R shifts brightness and warmth a little, G the polish, so neighbouring slabs
    # read as separately quarried pieces. Meshes without vertex colour (white) get a uniform shift.
    vcol = g.expr(unreal.MaterialExpressionVertexColor, 300, -300)
    var = g.scalar("SlabVariation", 0.07, 300, -180)
    one = g.const(1.0, 300, -60)
    vc_r = g.mul(vcol, one, 480, -320, a_out="R")     # the single-channel pins; the RGB pin did not connect
    vc_g = g.mul(vcol, one, 480, -80, a_out="G")
    vr = g.add(vc_r, g.const(-0.5, 480, -240), 620, -300)     # -0.5 .. 0.5
    shade = g.add(g.const(1.0, 620, -200), g.mul(g.mul(vr, var, 760, -280), g.const(2.0, 760, -200), 880, -260),
                  1000, -240)
    warm = g.lerp(g.expr(unreal.MaterialExpressionConstant3Vector, 880, -120,
                         constant=unreal.LinearColor(0.985, 1.0, 1.02, 1.0)),
                  g.expr(unreal.MaterialExpressionConstant3Vector, 880, -40,
                         constant=unreal.LinearColor(1.02, 1.0, 0.975, 1.0)),
                  vc_g, 1050, -100)
    base = g.unary(unreal.MaterialExpressionSaturate, g.mul(g.mul(base, shade, 1150, -400), warm, 1280, -300),
                   1400, -300)
    # Slab joints for the curved drum walls (JointMix 1 on the wall instances): thin dark lines every
    # JointHeight up the wall and every JointWidth along its arc (radius JointRadius about the axis)
    jwp = g.expr(unreal.MaterialExpressionWorldPosition, 1500, 300)
    jx = g.mask(jwp, 1650, 300, r=True)
    jy = g.mask(jwp, 1650, 380, r=False, g=True)
    jz = g.mask(jwp, 1650, 460, r=False, b=True)
    ang = g.expr(unreal.MaterialExpressionArctangent2, 1800, 320)
    g.connect(jy, "", ang, "Y")
    g.connect(jx, "", ang, "X")
    arc = g.mul(ang, g.scalar("JointRadius", 2172.0, 1800, 420), 1950, 340)
    half = g.mul(g.scalar("JointLine", 1.2, 1800, 620), g.const(0.5, 1800, 700), 1950, 640)   # half line width, cm

    def joint(coord, period, y):
        fr = g.unary(unreal.MaterialExpressionFrac, g.op(unreal.MaterialExpressionDivide, coord, period, 2100, y),
                     2250, y)
        dist = g.mul(g.unary(unreal.MaterialExpressionAbs, g.add(fr, g.const(-0.5, 2250, y + 70), 2400, y), 2550, y),
                     period, 2700, y)                                   # 0 at the joint .. period/2 mid-slab
        return g.unary(unreal.MaterialExpressionSaturate,
                       g.op(unreal.MaterialExpressionSubtract, g.const(1.0, 2700, y + 80),
                            g.op(unreal.MaterialExpressionDivide, dist, half, 2850, y), 3000, y), 3150, y)

    jmask = g.mul(g.op(unreal.MaterialExpressionMax, joint(arc, g.scalar("JointWidth", 240.0, 1950, 440), 300),
                       joint(jz, g.scalar("JointHeight", 150.0, 1950, 560), 520), 3300, 400),
                  g.scalar("JointMix", 0.0, 3150, 640), 3450, 440)
    base = g.mul(base, g.lerp(g.const(1.0, 3450, 560), g.const(0.5, 3450, 600), jmask, 3600, 500), 3750, 300)
    if ashlar:
        base = _ashlar(g, base)

    # Weathering, for the outside (the "_Ext" instances; 0 inside): grime that climbs from the ground
    # (GrimeAmount, fading out by GrimeHeight cm) and long vertical rain streaks, darker runs StreakWidth
    # cm across and StreakLength cm long, placed along the wall by the same arc as the joints
    grime = g.unary(unreal.MaterialExpressionSaturate,
                    g.op(unreal.MaterialExpressionSubtract, g.const(1.0, 3600, 760),
                         g.op(unreal.MaterialExpressionDivide, jz, g.scalar("GrimeHeight", 180.0, 3450, 820), 3600, 820),
                         3750, 780), 3900, 780)
    grime = g.mul(g.mul(grime, grime, 4050, 780), g.scalar("GrimeAmount", 0.0, 4050, 860), 4200, 800)
    suv = g.append(g.op(unreal.MaterialExpressionDivide, arc, g.scalar("StreakWidth", 90.0, 3450, 960), 3600, 940),
                   g.op(unreal.MaterialExpressionDivide, jz, g.scalar("StreakLength", 1400.0, 3450, 1040), 3600, 1020),
                   3750, 980)
    runs = noise_sample(g, suv, 3900, 980)
    cover = g.scalar("StreakCover", 0.55, 4100, 1060)          # the higher, the fewer runs
    streak = g.unary(unreal.MaterialExpressionSaturate,
                     g.mul(g.op(unreal.MaterialExpressionSubtract, runs, cover, 4400, 1000), g.const(4.0, 4400, 1080),
                           4550, 1000), 4700, 1000)
    # broken up along the wall at a larger scale, so the runs gather in places instead of a regular comb
    patch_uv = g.append(g.op(unreal.MaterialExpressionDivide, arc, g.const(1300.0, 3450, 1160), 3600, 1140),
                        g.op(unreal.MaterialExpressionDivide, jz, g.const(5000.0, 3450, 1240), 3600, 1220), 3750, 1180)
    patch = g.unary(unreal.MaterialExpressionSaturate,
                    g.mul(g.add(noise_sample(g, patch_uv, 3900, 1180), g.const(-0.35, 4250, 1260), 4400, 1200),
                          g.const(3.0, 4400, 1280), 4550, 1200), 4700, 1200)
    # only on walls: rain does not run across a roof or a step
    nz = g.unary(unreal.MaterialExpressionAbs,
                 g.mask(g.expr(unreal.MaterialExpressionVertexNormalWS, 4250, 1340), 4400, 1340, r=False, b=True), 4550, 1340)
    upright = g.unary(unreal.MaterialExpressionSaturate,
                      g.op(unreal.MaterialExpressionSubtract, g.const(1.0, 4550, 1420),
                           g.mul(nz, g.const(2.0, 4550, 1480), 4700, 1440), 4850, 1420), 5000, 1420)
    streak = g.mul(g.mul(g.mul(streak, patch, 4850, 1100), upright, 5000, 1100),
                   g.scalar("StreakAmount", 0.0, 4700, 1080), 5150, 1040)
    dirt = g.op(unreal.MaterialExpressionSubtract, g.const(1.0, 4850, 880),
                g.op(unreal.MaterialExpressionMax, grime, streak, 4850, 940), 5000, 900)
    base = g.mul(base, dirt, 5150, 300)
    g.out(base, unreal.MaterialProperty.MP_BASE_COLOR)

    if fx:
        g.out(albedo, unreal.MaterialProperty.MP_ROUGHNESS, "FxRough")
        g.out(albedo, unreal.MaterialProperty.MP_NORMAL, "FxNormal")
        g.out(albedo, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION, "FxAO")
        mat.set_editor_property("tangent_space_normal", False)
    else:
        rough_tex = world_tex(g, "RoughnessMap", white, wat_fn, -1600, 250, tile)
        rmask = g.mask(rough_tex, -1000, 250, a_out="XYZ Texture")
        rl = g.lerp(g.const(0.6, -900, 330), g.const(1.4, -900, 360), rmask, -760, 300)
        rough = g.mul(rl, g.scalar("Roughness", 0.3, -900, 420), -600, 320)
        rvar = g.lerp(g.const(0.88, -600, 420), g.const(1.12, -600, 460),
                      vc_g, -450, 440)
        rough = g.mul(rough, rvar, -300, 360)
        g.out(rough, unreal.MaterialProperty.MP_ROUGHNESS)

        ncall = world_tex(g, "NormalMap", flat, wan_fn, -1600, 600, tile)
        nrm = relief_normal(g, ncall, g.scalar("NormalStrength", 0.5, -1100, 780), -1100, 650)
        g.out(nrm, unreal.MaterialProperty.MP_NORMAL)
        mat.set_editor_property("tangent_space_normal", False)

    g.out(g.scalar("Metallic", 0.0, -600, 880), unreal.MaterialProperty.MP_METALLIC)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("two_sided", True)
    return finish(mat)


def build_painted_master(path):
    mat = fresh_material(path)
    g = Graph(mat)
    white = unreal.load_asset("/Engine/EngineResources/WhiteSquareTexture")
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -1200, 0)
    tex = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Painting", texture=white)
    g.connect(uv, "", tex, "UVs")
    tint = g.vector("Tint", (1.0, 1.0, 1.0), -900, -250)
    g.out(g.mul(tex, tint, -600, -100, a_out="RGB"), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.scalar("Roughness", 0.75, -600, 150), unreal.MaterialProperty.MP_ROUGHNESS)
    # fresco plaster: faint world-aligned relief so the paint sits on a hand-trowelled surface
    flat = unreal.load_asset("/Engine/EngineMaterials/DefaultNormal")
    ncall = world_tex(g, "PlasterNormal", flat, unreal.load_asset(WAN), -1600, 400,
                      g.scalar("PlasterTile", 120.0, -1700, 500))
    g.out(relief_normal(g, ncall, g.scalar("PlasterStrength", 0.35, -1100, 580), -1100, 450),
          unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    mat.set_editor_property("used_with_nanite", True)
    mat.set_editor_property("two_sided", True)
    return finish(mat)


def srgb(hex_colour):
    """An sRGB colour "#RRGGBB" as linear (r, g, b)."""
    out = []
    for i in (1, 3, 5):
        c = int(hex_colour[i:i + 2], 16) / 255.0
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


def build_dome_sky(path, plaster_tex, plaster_normal, centre_cm=(0.0, 0.0, 2172.0), radius_cm=2172.0):
    """The inner dome painted as the night sky (user, 2026-11-24): blue stucco, deepest in the coffers,
    where the gilded stars (the mesh Gilded_Rosettes) sit. A blue starry dome is a scholarly conjecture
    for the Pantheon (Thomas 2017, after Dio's remark that it resembled the heavens), not a finding:
    see reference/attic_niches.md, coffer centres.

    The coffers are told from the ribs by how far a point lies behind the dome's sphere (centre and
    radius in cm): 0 on the ribs and the plain zones, 18 cm and more on the steps of a coffer.
    Parameters: RibColor, CofferColor, DeepColor (the back panel), Mottle (how much of the plaster
    texture shows in the paint), TileSize, Roughness, NormalStrength."""
    mat = fresh_material(path)
    g = Graph(mat)
    wat_fn, wan_fn = unreal.load_asset(WAT), unreal.load_asset(WAN)
    tile = g.scalar("TileSize", 400.0, -1700, 0)
    wp = g.expr(unreal.MaterialExpressionWorldPosition, -1700, -700)
    centre = g.vector("DomeCentre", centre_cm, -1700, -600)
    rel = g.op(unreal.MaterialExpressionSubtract, wp, g.mask(centre, -1500, -600, r=True, g=True, b=True), -1300, -680)
    dist = g.unary(unreal.MaterialExpressionLength, rel, -1150, -680)
    depth = g.op(unreal.MaterialExpressionSubtract, dist, g.scalar("DomeRadius", radius_cm, -1300, -560), -1000, -660)

    def ramp(lo, hi, y):
        t = g.unary(unreal.MaterialExpressionSaturate,
                    g.op(unreal.MaterialExpressionDivide, g.add(depth, g.const(-lo, -1000, y + 60), -850, y),
                         g.const(hi - lo, -850, y + 60), -700, y), -550, y)
        return t

    in_coffer = ramp(3.0, 12.0, -660)      # past the rib's edge
    in_back = ramp(40.0, 70.0, -480)       # the innermost steps and the back panel
    paint = g.lerp(g.vector("RibColor", srgb("#5B7FCC"), -550, -900),
                   g.lerp(g.vector("CofferColor", srgb("#3460BE"), -550, -820),
                          g.vector("DeepColor", srgb("#23479E"), -550, -740), in_back, -350, -780),
                   in_coffer, -200, -820)
    # brushed on plaster: the plaster's own light and dark show through a little
    albedo = world_tex(g, "Albedo", plaster_tex, wat_fn, -1600, -300, tile)
    lum = g.expr(unreal.MaterialExpressionDotProduct, -1000, -300)
    g.connect(albedo, "XYZ Texture", lum, "A")
    g.connect(g.expr(unreal.MaterialExpressionConstant3Vector, -1150, -220,
                     constant=unreal.LinearColor(0.299, 0.587, 0.114, 1.0)), "", lum, "B")
    big = g.mul(tile, g.const(6.0, -1700, -120), -1600, -120)
    macro = world_tex(g, "Albedo", plaster_tex, wat_fn, -1600, -80, big)
    mlum = g.mask(macro, -1000, -80, a_out="XYZ Texture")
    shade = g.mul(g.lerp(g.const(0.7, -850, -340), g.const(1.25, -850, -310), lum, -700, -320),
                  g.lerp(g.const(0.85, -850, -120), g.const(1.15, -850, -90), mlum, -700, -100), -550, -220)
    mottled = g.lerp(paint, g.mul(paint, shade, -50, -700), g.scalar("Mottle", 0.8, -200, -600), 100, -760)
    g.out(g.unary(unreal.MaterialExpressionSaturate, mottled, 250, -760), unreal.MaterialProperty.MP_BASE_COLOR)

    g.out(g.scalar("Roughness", 0.8, -600, 320), unreal.MaterialProperty.MP_ROUGHNESS)
    ncall = world_tex(g, "NormalMap", plaster_normal, wan_fn, -1600, 600, tile)
    nrm = relief_normal(g, ncall, g.scalar("NormalStrength", 0.7, -1100, 780), -1100, 650)
    g.out(nrm, unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    g.out(g.const(0.0, -600, 880), unreal.MaterialProperty.MP_METALLIC)
    mat.set_editor_property("two_sided", True)
    return finish(mat)


def build_invader_tile(path, glow=0.0):
    """Glazed ceramic tiles of the easter-egg mosaics (blender/build_pantheon.py, build_invaders): the
    colour of each tile and of the grout is the mesh's vertex colour, stored as sRGB values (Unreal
    hands them over unconverted). Parameters: Roughness (glazed: low), Glow (the tiles' own light as
    a share of their colour: 0 unless a mosaic sits where no light reaches)."""
    mat = fresh_material(path)
    g = Graph(mat)
    vc = g.mask(g.expr(unreal.MaterialExpressionVertexColor, -900, 0), -750, 0, r=True, g=True, b=True)
    colour = g.expr(unreal.MaterialExpressionPower, -600, 0)
    g.connect(vc, "", colour, "Base")
    g.connect(g.const(2.2, -750, 100), "", colour, "Exponent")
    g.out(colour, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.scalar("Roughness", 0.25, -600, 200), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(g.const(0.0, -600, 300), unreal.MaterialProperty.MP_METALLIC)
    g.out(g.mul(colour, g.scalar("Glow", glow, -600, 420), -400, 400), unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(mat)


def build_flame(path, sheet, tiles=16, fps=24.0, smoke=False, loop=128, views=2):
    """Camera-facing flame playing a flipbook rendered from a fluid simulation.

    For the engine's 1 m Plane mesh placed at the base of a flame (tilted, so that its bounds are a
    box and not a flat slab: see build_scene.add_flames). World position offset turns the
    card to face the camera about the vertical axis and sizes it (Width, Height in cm). Two
    neighbouring flipbook frames are blended, so sub-frame samples in Movie Render Queue see smooth
    motion. Each fire starts at a different frame, taken from its position.

    Variety (user, 2026-11-23: more frames, more varied): the sheet holds `views` loops of `loop`
    frames, each the same simulation seen from another side (tools/assemble_flipbook.py). From a hash
    of its position every fire picks a view, a playback rate (0.8-1.25x), whether it is mirrored, and
    a phase for a slow rise and fall of its height, so no two fires move alike.

    smoke=True builds the matching smoke plume instead: the sheet is a coverage mask from the same
    simulation, used as the opacity of a lit translucent card, so the smoke takes its light from the
    fire below and the room. (Now unlit with a fixed dim warm grey: see the note in the code.)
    """
    mat = fresh_material(path)
    if smoke:
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        # unlit: lit translucency rendered as a dotted veil without temporal anti-aliasing
        mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    else:
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
        mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    g = Graph(mat)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -2400, 0)
    u = g.mask(uv, -2200, -60)
    v = g.mask(uv, -2200, 60, r=False, g=True)
    pivot = g.expr(unreal.MaterialExpressionObjectPositionWS, -2400, 900)
    t = g.expr(unreal.MaterialExpressionTime, -2400, 300)

    # --- per-fire hashes from the position (0..1)
    pxy = g.mask(pivot, -2200, 800, r=True, g=True)
    hsh = g.unary(unreal.MaterialExpressionFrac,
                  g.mul(g.add(g.mask(pxy, -2050, 760), g.mul(g.mask(pxy, -2050, 840, r=False, g=True),
                                                             g.const(1.7, -2050, 900), -1900, 860), -1750, 800),
                        g.const(0.0137, -1750, 880), -1600, 820), -1450, 820)

    def rehash(mult, add, y):
        return g.unary(unreal.MaterialExpressionFrac,
                       g.add(g.mul(hsh, g.const(mult, -1450, y), -1300, y), g.const(add, -1300, y + 40), -1150, y),
                       -1000, y)

    h_view, h_rate, h_mirror, h_phase = rehash(7.31, 0.37, 2000), rehash(13.7, 0.71, 2100), \
        rehash(29.3, 0.13, 2200), rehash(3.9, 0.55, 2300)

    # --- billboard about the vertical axis
    cam = g.expr(unreal.MaterialExpressionCameraPositionWS, -2400, 1000)
    to_cam = g.op(unreal.MaterialExpressionSubtract, cam, pivot, -2200, 950)
    up = g.expr(unreal.MaterialExpressionConstant3Vector, -2200, 1100, constant=unreal.LinearColor(0.0, 0.0, 1.0, 0.0))
    right = g.unary(unreal.MaterialExpressionNormalize,
                    g.op(unreal.MaterialExpressionCrossProduct, up, to_cam, -2000, 1000), -1850, 1000)
    side = g.mul(g.add(u, g.const(-0.5, -2000, 1200), -1850, 1180), g.scalar("Width", 50.0, -2000, 1260), -1700, 1200)
    # slow rise and fall of the flame height, two incommensurate rates, phase per fire
    def wave(rate, amp, y):
        ph = g.add(g.mul(t, g.const(rate, -2000, y), -1850, y), h_phase, -1700, y)
        return g.mul(g.unary(unreal.MaterialExpressionSine, ph, -1550, y), g.const(amp, -1550, y + 40), -1400, y)
    breathe = g.add(g.const(1.0, -1400, 1700), g.add(wave(0.21, 0.07, 1750), wave(0.53, 0.05, 1850), -1250, 1800),
                    -1100, 1750)
    rise = g.mul(g.mul(g.unary(unreal.MaterialExpressionOneMinus, v, -2000, 1380),
                       g.scalar("Height", 75.0, -2000, 1450), -1850, 1400), breathe, -1700, 1400)
    target = g.add(g.add(pivot, g.mul(right, side, -1550, 1100), -1400, 1000), g.mul(up, rise, -1550, 1350), -1250, 1100)
    wp = g.expr(unreal.MaterialExpressionWorldPosition, -1550, 1550,
                world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
    g.out(g.op(unreal.MaterialExpressionSubtract, target, wp, -1050, 1250),
          unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)

    # --- flipbook frame: per fire a start frame, a playback rate and one of the views
    n = float(loop)
    rate = g.lerp(g.const(0.8, -2250, 420), g.const(1.25, -2250, 460), h_rate, -2100, 440)
    frame = g.add(g.mul(g.mul(t, g.scalar("FramesPerSecond", fps, -2250, 360), -2050, 320), rate, -1950, 340),
                  g.mul(hsh, g.const(n, -1450, 900), -1300, 840), -1150, 400)
    view_base = g.mul(g.unary(unreal.MaterialExpressionFloor,
                              g.mul(h_view, g.const(float(views) - 0.001, -1000, 2050), -850, 2000), -700, 2000),
                      g.const(n, -700, 2060), -550, 2000)
    mirror = g.unary(unreal.MaterialExpressionFloor, g.add(h_mirror, g.const(0.5, -1000, 2250), -850, 2200), -700, 2200)
    blend = g.unary(unreal.MaterialExpressionFrac, frame, -1000, 480)
    f0 = g.unary(unreal.MaterialExpressionFloor, frame, -1000, 380)
    # narrower fires use the middle of the sheet frame
    span = g.scalar("USpan", 1.0, -2250, -200)
    u_m = g.lerp(u, g.unary(unreal.MaterialExpressionOneMinus, u, -2200, -300), mirror, -2100, -260)
    cell_u = g.add(g.mul(g.add(u_m, g.const(-0.5, -2050, -220), -1900, -200), span, -1750, -200),
                   g.const(0.5, -1750, -120), -1600, -180)
    cell = g.append(cell_u, v, -1450, -100)

    def sample(f, y):
        idx = g.add(g.op(unreal.MaterialExpressionFmod, f, g.const(n, -850, y + 60), -800, y), view_base, -700, y)
        col = g.op(unreal.MaterialExpressionFmod, idx, g.const(float(tiles), -700, y + 80), -550, y)
        row = g.unary(unreal.MaterialExpressionFloor,
                      g.op(unreal.MaterialExpressionDivide, idx, g.const(float(tiles), -700, y + 140), -550, y + 100),
                      -400, y + 100)
        uvs = g.op(unreal.MaterialExpressionDivide, g.add(cell, g.append(col, row, -250, y + 40), -100, y),
                   g.const(float(tiles), -100, y + 120), 50, y)
        tex = g.expr(unreal.MaterialExpressionTextureSample, 200, y, texture=sheet)
        g.connect(uvs, "", tex, "UVs")
        return tex

    a = sample(f0, 300)
    b = sample(g.add(f0, g.const(1.0, -1000, 620), -850, 600), 600)
    rgb = g.lerp(a, b, blend, 450, 450, a_out="RGB", b_out="RGB")
    # fade the lowest 6 % so the flame does not end in a hard line at the bowl
    base = g.unary(unreal.MaterialExpressionSaturate,
                   g.mul(g.unary(unreal.MaterialExpressionOneMinus, v, 300, 800), g.const(16.0, 300, 870), 450, 820),
                   600, 820)
    if smoke:
        # thin towards the top of the card so the plume dissolves instead of ending at an edge
        top = g.unary(unreal.MaterialExpressionSaturate, g.mul(v, g.const(3.0, 300, 950), 450, 930), 600, 930)
        # drop the faint render noise around the plume, so the card is fully clear outside it
        dens = g.unary(unreal.MaterialExpressionSaturate,
                       g.mul(g.add(g.mask(rgb, 600, 450), g.const(-0.06, 600, 380), 720, 430),
                             g.const(1.1, 720, 360), 840, 420), 960, 420)
        cover = g.mul(g.mul(dens, base, 1080, 500), top, 1200, 560)
        g.out(g.mul(cover, g.scalar("Opacity", 0.22, 1080, 650), 1350, 560), unreal.MaterialProperty.MP_OPACITY)
        g.out(g.vector("SmokeColor", (0.035, 0.03, 0.026), 1200, 300), unreal.MaterialProperty.MP_EMISSIVE_COLOR)
        return finish(mat)
    # From far away a flame is only a few pixels wide and its licking tongues become a sparkle. With
    # distance (FarStart..FarEnd, cm) the flipbook fades to a third and a steady glow of the flame's
    # shape and colour takes over, breathing gently.
    dist = g.unary(unreal.MaterialExpressionLength, to_cam, 300, 1100)
    far = g.unary(unreal.MaterialExpressionSaturate,
                  g.op(unreal.MaterialExpressionDivide,
                       g.op(unreal.MaterialExpressionSubtract, dist, g.scalar("FarStart", 1000.0, 300, 1180), 450, 1120),
                       g.op(unreal.MaterialExpressionSubtract, g.scalar("FarEnd", 2500.0, 300, 1260),
                            g.scalar("FarStart", 1000.0, 300, 1180), 450, 1220), 600, 1150), 750, 1150)
    du = g.mul(g.add(cell_u, g.const(-0.5, 300, 1400), 450, 1380), g.const(1.0 / 0.12, 450, 1440), 600, 1400)
    dv = g.mul(g.add(v, g.const(-0.62, 300, 1520), 450, 1500), g.const(1.0 / 0.19, 450, 1560), 600, 1520)
    r2 = g.add(g.mul(du, du, 750, 1400), g.mul(dv, dv, 750, 1520), 900, 1450)
    blob = g.expr(unreal.MaterialExpressionPower, 1200, 1450)
    g.connect(g.const(2.718, 900, 1380), "", blob, "Base")
    g.connect(g.mul(r2, g.const(-1.0, 900, 1540), 1050, 1480), "", blob, "Exponent")
    gentle = g.add(g.const(1.0, 900, 1650), g.add(wave(5.3, 0.05, 1700), wave(8.9, 0.04, 1800), 1050, 1750), 1200, 1680)
    glow = g.mul(g.mul(g.mul(blob, gentle, 1350, 1500), far, 1500, 1450),
                 g.vector("FarGlow", (0.6, 0.27, 0.07), 1350, 1250), 1650, 1400)
    flick = g.mul(rgb, g.lerp(g.const(1.0, 750, 1000), g.const(0.33, 750, 1040), far, 900, 1000), 1050, 700)
    em = g.mul(g.mul(g.add(flick, glow, 1800, 900), base, 1950, 700), g.scalar("EmissiveStrength", 30.0, 600, 650), 2100, 520)
    g.out(em, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(mat)


def build_soot(path):
    """Deferred decal: a soft, uneven patch of lamp soot for the wall behind and above a fire."""
    mat = fresh_material(path)
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    g = Graph(mat)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -900, 0)
    dist = g.op(unreal.MaterialExpressionDistance, uv,
                g.expr(unreal.MaterialExpressionConstant2Vector, -900, 120, r=0.5, g=0.5), -700, 40)
    fall = g.unary(unreal.MaterialExpressionSaturate,
                   g.op(unreal.MaterialExpressionSubtract, g.const(1.0, -700, 160),
                        g.mul(dist, g.const(2.0, -700, 220), -550, 120), -400, 100), -250, 100)
    soft = g.mul(fall, fall, -100, 100)
    uneven = g.lerp(g.const(0.55, -250, 260), g.const(1.0, -250, 300),
                    noise_sample(g, g.mul(uv, g.const(1.7, -700, 340), -550, 320), -450, 320), -100, 280)
    g.out(g.mul(g.mul(soft, uneven, 50, 160), g.scalar("Strength", 0.85, -100, 400), 200, 200),
          unreal.MaterialProperty.MP_OPACITY)
    g.out(g.vector("SootColor", (0.012, 0.010, 0.009), 50, -100), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.const(0.95, 50, 0), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(mat)


def build_leak(path, default_tex):
    """Deferred decal for the Megascans water streaks (BaseColor in RGB, opacity in A).

    User, 2026-11-23: the streaks were too strong and did not follow gravity: projected along the
    wall's radius, a decal box also lands on the cornices and soffits it crosses, where the texture
    is smeared into straight lines. The surface normal is rebuilt from the screen-space derivatives
    of the surface position (decals cannot read the scene normal before the base pass), and the
    streak fades out on any surface that is not close to vertical, so it only runs down walls.
    Strength scales the whole decal.
    """
    mat = fresh_material(path)
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    g = Graph(mat)
    tex = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -900, 0, parameter_name="Streaks",
                 texture=default_tex)
    wp = g.expr(unreal.MaterialExpressionWorldPosition, -1300, 400)
    dx = g.unary(unreal.MaterialExpressionDDX, wp, -1150, 360)
    dy = g.unary(unreal.MaterialExpressionDDY, wp, -1150, 440)
    nrm = g.unary(unreal.MaterialExpressionNormalize, g.op(unreal.MaterialExpressionCrossProduct, dx, dy, -1000, 400),
                  -850, 400)
    nz = g.unary(unreal.MaterialExpressionAbs, g.mask(nrm, -700, 400, r=False, b=True), -600, 400)
    # 1 on walls (|nz| < 0.15), 0 from |nz| 0.35 on (cornice tops, soffits, the dome)
    upright = g.unary(unreal.MaterialExpressionSaturate,
                      g.mul(g.op(unreal.MaterialExpressionSubtract, g.const(0.35, -600, 480), nz, -450, 440),
                            g.const(5.0, -450, 520), -300, 460), -150, 460)
    op = g.mul(g.mul(tex, upright, -300, 160, a_out="A"),
               g.scalar("Strength", 0.45, -300, 260), -100, 200)
    g.out(op, unreal.MaterialProperty.MP_OPACITY)
    g.out(g.mul(tex, g.const(1.0, -300, 0), -150, 0, a_out="RGB"), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.const(0.9, -100, 320), unreal.MaterialProperty.MP_ROUGHNESS)
    return finish(mat)


GHOST_HLSL = """
// Count groups of 15 texels: a bounding sphere (centre, radius), then 14 capsules
// (row 0: A and radius, row 1: B and strength). A group out of reach is skipped.
float m = 0.0;
int n = (int)Count;
for (int g = 0; g < n; g++)
{
    int base = g * 15;
    float4 s = Tex.Load(int3(base, 0, 0));
    if (length(P - s.xyz) > s.w + Soft)
        continue;
    for (int k = 1; k < 15; k++)
    {
        float4 a = Tex.Load(int3(base + k, 0, 0));
        float4 b = Tex.Load(int3(base + k, 1, 0));
        float3 pa = P - a.xyz;
        float3 ba = b.xyz - a.xyz;
        float h = saturate(dot(pa, ba) / max(dot(ba, ba), 1.0));
        float d = length(pa - ba * h) - a.w;
        m = max(m, b.w * saturate(1.0 - d / Soft));
    }
}
return m;
"""


def build_ghost_fog(path, placeholder_tex):
    """F3: Volume-domain fog over the floor, with the ghosts carved out.

    The look (user, 2026-11-23): held to about figure height, but not a flat sheet. Its top rises and
    falls in slow waves; inside, denser and lighter areas drift past, with streaky wisps that reach
    above the top. A thin haze fills the rest of the box so the oculus beam shows too.

        top     = FogTop + WaveAmp * wave(x, y, t)            slow 2D waves that evolve over time
        floor   = saturate((top + WispReach * wisp - z) / FogFade)
        density = Density * (floor * patches * wisp' + Haze) * (1 - carve)

    patches: large, slow lighter/denser areas; wisp: smaller noise stretched along the drift. The carve
    comes from capsules written by AF3GhostDriver into CapsuleData (row 0: endpoint A and radius, row 1:
    endpoint B and strength, cm, relative to the fog box) with a soft edge of Soft cm. CarveDebug 1
    shows the carved shapes themselves as fog.
    """
    mat = fresh_material(path)
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_VOLUME)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE)
    g = Graph(mat)

    def noise(pos, x, y, levels=3):
        n = g.expr(unreal.MaterialExpressionNoise, x, y, noise_function=unreal.NoiseFunction.NOISEFUNCTION_GRADIENT_TEX,
                   levels=levels, scale=1.0, output_min=0.0, output_max=1.0, turbulence=False)
        g.connect(pos, "", n, "")   # first input, Position
        return n

    wp = g.expr(unreal.MaterialExpressionWorldPosition, -2000, 0)
    t = g.expr(unreal.MaterialExpressionTime, -2000, 200)
    wind = g.vector("FogWind", (14.0, 5.0, 0.0), -2000, 300)           # cm/s drift
    moved = g.op(unreal.MaterialExpressionSubtract, wp, g.mul(t, wind, -1800, 250), -1650, 100)
    x = g.mask(wp, -1650, 400)
    y = g.mask(wp, -1650, 460, r=False, g=True)
    z = g.mask(wp, -1650, 520, r=False, b=True)

    # slow waves of the top surface: 2D noise over the floor, its third axis running with time
    wave_pos = g.append(g.append(g.mul(x, g.const(0.0007, -1500, 380), -1350, 380),
                                 g.mul(y, g.const(0.0007, -1500, 460), -1350, 460), -1200, 420),
                        g.mul(t, g.scalar("WaveSpeed", 0.025, -1500, 540), -1350, 540), -1050, 460)
    wave = g.add(noise(wave_pos, -900, 460, levels=2), g.const(-0.5, -900, 560), -750, 480)
    top = g.add(g.scalar("FogTop", 150.0, -750, 380), g.mul(wave, g.scalar("WaveAmp", 90.0, -750, 600), -600, 560),
                -450, 450)

    # lighter and denser areas, several metres across
    patch_n = noise(g.mul(moved, g.scalar("PatchScale", 0.0009, -1500, 0), -1350, 0), -1200, 0, levels=2)
    patches = g.lerp(g.scalar("PatchLow", 0.15, -1050, -80), g.scalar("PatchHigh", 1.5, -1050, -20), patch_n, -900, 0)
    # wisps: finer noise stretched along the drift (longer in x and y than in z)
    wisp_pos = g.mul(moved, g.vector("WispScale", (0.0025, 0.0035, 0.009), -1500, 140), -1350, 140)
    wisp_n = noise(wisp_pos, -1200, 140, levels=3)
    wisp = g.unary(unreal.MaterialExpressionSaturate,
                   g.add(g.mul(wisp_n, g.const(2.2, -1050, 200), -900, 160), g.const(-0.55, -900, 220), -750, 160),
                   -600, 160)
    reach = g.add(top, g.mul(wisp, g.scalar("WispReach", 70.0, -600, 260), -450, 240), -300, 300)
    floor = g.unary(unreal.MaterialExpressionSaturate,
                    g.op(unreal.MaterialExpressionDivide,
                         g.op(unreal.MaterialExpressionSubtract, reach, z, -150, 350),
                         g.scalar("FogFade", 70.0, -150, 430), 0, 380), 150, 380)
    body = g.add(g.mul(g.mul(floor, patches, 300, 200), g.lerp(g.const(0.35, 300, 280), g.const(1.0, 300, 320),
                                                              wisp, 450, 300), 600, 250),
                 g.scalar("Haze", 0.035, 450, 420), 750, 300)

    custom = g.expr(unreal.MaterialExpressionCustom, -600, 900, code=GHOST_HLSL,
                    output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, description="GhostCarve")
    inputs = []
    for name in ("P", "Tex", "Count", "Soft"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", name)
        inputs.append(ci)
    custom.set_editor_property("inputs", inputs)
    # relative to the fog box: large-world coordinates do not arrive in a custom node as plain world
    # centimetres; the driver writes the capsules relative to the box as well
    rel = g.op(unreal.MaterialExpressionSubtract, wp,
               g.expr(unreal.MaterialExpressionObjectPositionWS, -1050, 960), -800, 920)
    g.connect(rel, "", custom, "P")
    tex = g.expr(unreal.MaterialExpressionTextureObjectParameter, -900, 1000, parameter_name="CapsuleData",
                 texture=placeholder_tex)
    g.connect(tex, "", custom, "Tex")
    g.connect(g.scalar("CapsuleCount", 0.0, -900, 1080), "", custom, "Count")
    g.connect(g.scalar("Soft", 14.0, -900, 1140), "", custom, "Soft")
    # Ghosts made of fog (user, 2026-11-23): thin ambient fog, and the figures and their wakes as
    # denser, misty shapes (the wisp noise breaks them up). CarveAmount still thins the ambient fog
    # inside them a little; CarveDebug 1 shows the shapes alone.
    ambient = g.mul(body, g.unary(unreal.MaterialExpressionOneMinus,
                                  g.mul(custom, g.scalar("CarveAmount", 0.0, -400, 980), -250, 950), -100, 950),
                    900, 400)
    ghost = g.mul(g.mul(custom, g.lerp(g.const(0.45, 300, 1000), g.const(1.0, 300, 1040), wisp, 450, 1000), 600, 980),
                  g.scalar("GhostDensity", 1.0, 600, 1080), 750, 1000)
    normal = g.add(g.mul(ambient, g.scalar("Density", 0.8, 900, 560), 1050, 480), ghost, 1150, 600)
    dens = g.lerp(normal, custom, g.scalar("CarveDebug", 0.0, 1050, 700), 1250, 600)
    g.out(dens, unreal.MaterialProperty.MP_SUBSURFACE_COLOR)                 # extinction
    g.out(g.vector("FogAlbedo", (0.92, 0.9, 0.86), 1050, 100), unreal.MaterialProperty.MP_BASE_COLOR)
    return finish(mat)


GHOST_MIST_HLSL = r"""
struct FGhostMist
{
	float Hash(float3 p)
	{
		p = frac(p * 0.3183099 + 0.1);
		p *= 17.0;
		return frac(p.x * p.y * p.z * (p.x + p.y + p.z));
	}
	float Noise(float3 x)
	{
		float3 i = floor(x);
		float3 f = frac(x);
		f = f * f * (3.0 - 2.0 * f);
		float a = lerp(lerp(Hash(i), Hash(i + float3(1, 0, 0)), f.x), lerp(Hash(i + float3(0, 1, 0)), Hash(i + float3(1, 1, 0)), f.x), f.y);
		float b = lerp(lerp(Hash(i + float3(0, 0, 1)), Hash(i + float3(1, 0, 1)), f.x), lerp(Hash(i + float3(0, 1, 1)), Hash(i + float3(1, 1, 1)), f.x), f.y);
		return lerp(a, b, f.z);
	}
	float Fbm(float3 x)
	{
		return 0.62 * Noise(x) + 0.38 * Noise(x * 2.17 + 11.3);
	}
	float Cone(float3 p, float3 a, float3 b, float ra, float rb)
	{
		float3 ab = b - a;
		float h = saturate(dot(p - a, ab) / max(dot(ab, ab), 0.001));
		return length(p - a - ab * h) - lerp(ra, rb, h);
	}
	float SMin(float a, float b, float k)
	{
		float h = saturate(0.5 + 0.5 * (b - a) / k);
		return lerp(b, a, h) - k * h * (1.0 - h);
	}
};
FGhostMist Fn;
float3 RayO = CamRel + QuadPos;
float3 ToPix = PixRel - CamRel;
float PixT = max(length(ToPix), 0.001);
float3 RayD = ToPix / PixT;
float MaxT = SceneD * PixT / max(PixD, 0.001);
float3 ToBound = Bound - RayO;
float BoundT = dot(ToBound, RayD);
if (dot(ToBound, ToBound) - BoundT * BoundT > BoundR * BoundR)
{
	return 0.0;
}
int NumPrims = min(int(Count + 0.5), 40);
int Row3 = int(Row + 0.5) * 3;
// the capsules this ray passes: the body's, and the trail's ribbon segments (a puff and the next)
float4 BodyA[28];
float4 BodyB[28];
float4 TrA0[12];
float4 TrB0[12];
float4 TrC0[12];
float4 TrA1[12];
float4 TrB1[12];
float4 TrC1[12];
float4 TrAxis[12];
float3 TrMid[12];
float4 TrNow[12];
int NumBody = 0;
int NumTrail = 0;
float BodyPad = 0.0;
float NearT = 1.0e9;
float FarT = -1.0e9;
for (int i = 0; i < NumPrims; i++)
{
	float4 a = Tex.Load(int3(i, Row3, 0));
	float4 b = Tex.Load(int3(i, Row3 + 1, 0));
	float4 c = Tex.Load(int3(i, Row3 + 2, 0));
	if (c.y < 0.5)
	{
		float3 Mid = 0.5 * (a.xyz + b.xyz);
		float Rad = 0.5 * length(a.xyz - b.xyz) + max(a.w, b.w) + c.z;
		float3 ToMid = Mid - RayO;
		float MidT = dot(ToMid, RayD);
		if (NumBody < 28 && dot(ToMid, ToMid) - MidT * MidT < Rad * Rad && MidT + Rad > 0.0)
		{
			BodyA[NumBody] = a;
			BodyB[NumBody] = b;
			BodyPad = max(BodyPad, c.z);
			NumBody++;
			NearT = min(NearT, MidT - Rad);
			FarT = max(FarT, MidT + Rad);
		}
	}
	else if (c.y < 1.5)
	{
		float4 a1 = Tex.Load(int3(i + 1, Row3, 0));
		float4 b1 = Tex.Load(int3(i + 1, Row3 + 1, 0));
		float4 c1 = Tex.Load(int3(i + 1, Row3 + 2, 0));
		float3 Mid = 0.25 * (a.xyz + b.xyz + a1.xyz + b1.xyz);
		float Rad = max(max(length(a.xyz - Mid) + a.w, length(b.xyz - Mid) + b.w),
			max(length(a1.xyz - Mid) + a1.w, length(b1.xyz - Mid) + b1.w)) + max(c.z, c1.z);
		float3 ToMid = Mid - RayO;
		float MidT = dot(ToMid, RayD);
		if (NumTrail < 12 && dot(ToMid, ToMid) - MidT * MidT < Rad * Rad && MidT + Rad > 0.0)
		{
			TrA0[NumTrail] = a;
			TrB0[NumTrail] = b;
			TrC0[NumTrail] = c;
			TrA1[NumTrail] = a1;
			TrB1[NumTrail] = b1;
			TrC1[NumTrail] = c1;
			float3 M0 = 0.5 * (a.xyz + b.xyz);
			float3 E = 0.5 * (a1.xyz + b1.xyz) - M0;
			TrMid[NumTrail] = M0;
			TrAxis[NumTrail] = float4(E, 1.0 / max(dot(E, E), 0.01));
			NumTrail++;
			NearT = min(NearT, MidT - Rad);
			FarT = max(FarT, MidT + Rad);
		}
	}
}
if (NumBody + NumTrail == 0)
{
	return 0.0;
}
NearT = max(NearT, 0.0);
FarT = min(FarT, MaxT);
if (FarT <= NearT)
{
	return 0.0;
}
float Frame = fmod(floor(Secs * 60.0), 8.0);
float Jitter = frac(52.9829189 * frac(dot(Parameters.SvPosition.xy + 5.588238 * Frame, float2(0.06711056, 0.00583715))));
float MinStep = max(2.5, NearT * 0.0035);
float RayT = NearT + Jitter * MinStep * 2.0;
float Tau = 0.0;
for (int s = 0; s < 72; s++)
{
	if (RayT >= FarT || Tau > 6.0)
	{
		break;
	}
	float3 p = RayO + RayD * RayT;
	float BodyD = 1.0e6;
	float AnyD = 1.0e6;
	for (int j = 0; j < NumBody; j++)
	{
		BodyD = Fn.SMin(BodyD, Fn.Cone(p, BodyA[j].xyz, BodyB[j].xyz, BodyA[j].w, BodyB[j].w), Blend);
	}
	AnyD = BodyD - BodyPad;
	for (int k = 0; k < NumTrail; k++)
	{
		// the ribbon between two puffs: the capsule interpolated to where p lies along it
		float h = saturate(dot(p - TrMid[k], TrAxis[k].xyz) * TrAxis[k].w);
		float4 a = lerp(TrA0[k], TrA1[k], h);
		float4 b = lerp(TrB0[k], TrB1[k], h);
		float4 c = lerp(TrC0[k], TrC1[k], h);
		float d = Fn.Cone(p, a.xyz, b.xyz, a.w, b.w);
		TrNow[k] = float4(d, 0.5 * (a.w + b.w), c.x, c.w);
		AnyD = min(AnyD, d - c.z);
	}
	if (AnyD > 0.0)
	{
		RayT += max(AnyD, MinStep);
		continue;
	}
	float BodyN = Fn.Fbm((p - Anchor) * NoiseScale + float3(0.0, 0.0, -Secs * 0.22));
	float WideN = Fn.Fbm(p * (NoiseScale * 0.4) + float3(Secs * 0.02, 0.0, -Secs * 0.07));
	// The figure is a garment of mist, not a solid: densest in a layer ShellT thick under its
	// surface, with a few broad folds winding down it, thinner inside (Hollow), so the edges
	// of the shape read stronger than its middle. Round it a faint, wispy halo (Halo, HaloReach).
	float EdgeD = BodyD + (BodyN - 0.5) * 2.0 * BodyNoise;
	float Outer = saturate(0.5 - EdgeD / Soft);
	Outer = Outer * Outer * (3.0 - 2.0 * Outer);
	float Deep = saturate((-EdgeD - ShellT) / (ShellT * 1.5));
	float2 Round = p.xy - Anchor.xy;
	// a few broad folds that wind down round the figure, as a draped toga's do (not upright pleats)
	float Fold = 0.5 + 0.5 * sin((atan2(Round.y, Round.x) - Yaw) * PleatCount + p.z * PleatRise + (WideN - 0.5) * 2.0);
	float BodyF = Outer * lerp(1.0 - Pleat * Fold, Hollow, Deep) * lerp(0.7, 1.0, WideN);
	float HaloF = saturate(1.0 - max(EdgeD, 0.0) / HaloReach);
	BodyF = max(BodyF, Halo * HaloF * HaloF * lerp(0.3, 1.7, BodyN));
	float TrailF = 0.0;
	for (int m = 0; m < NumTrail; m++)
	{
		float u = saturate(-(TrNow[m].x + (WideN - 0.5) * 2.0 * TrNow[m].w) / TrNow[m].y);
		TrailF = max(TrailF, TrNow[m].z * u * u * (3.0 - 2.0 * u));
	}
	float Field = max(BodyF, TrailF * TrailDensity) * lerp(FeetLow, 1.0, saturate(p.z / 70.0));
	float Step = clamp(0.3 * abs(BodyD), MinStep, 9.0);
	Tau += Field * Density * Step;
	RayT += Step;
}
return 1.0 - exp(-Tau);
"""


def build_ghost_mist(path, placeholder_tex):
    """F3: the ghosts themselves, as volumes of mist marched in the pixel shader.

    AF3GhostDriver describes each ghost as up to 40 tapered capsules in a float texture (three rows
    per ghost: end A and radius, end B and radius, then strength / kind / pad / noise amplitude; world
    cm). Kind 0 capsules are the robed body: they melt into one smooth shape (smooth minimum, Blend
    cm), so there are no joints, and the shape's edge is eroded by noise that rises through the
    figure; the mist reaches at most their pad beyond them (HaloReach + BodyNoise must fit in it).
    The body is drawn as a garment rather than a solid: see the shader. Kind 1 and 2 capsules are the trail the
    figure leaves behind, newest first: upright puffs with their own strength, each joined to the
    next into a ribbon (kind 2 ends it), densest along its middle and fading outwards. The shader
    runs on a camera-facing quad that the driver keeps in front of the
    ghost; for each pixel it walks the camera ray through the capsules near it (skipping empty space
    by distance, stopping at the scene depth) and returns 1 - exp(-density along the ray).

    Lit like smoke (volumetric, non-directional translucency), so the fires and the sky colour it.
    The floor is z = 0: the mist thins towards it (FeetLow) to sink into the floor fog.
    """
    mat = fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("translucency_lighting_mode",
                            unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL)
    mat.set_editor_property("two_sided", True)
    g = Graph(mat)

    custom = g.expr(unreal.MaterialExpressionCustom, -300, 0, code=GHOST_MIST_HLSL,
                    output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1, description="GhostMist")
    names = ("CamRel", "PixRel", "QuadPos", "SceneD", "PixD", "Tex", "Row", "Count", "Secs", "Anchor", "Bound",
             "BoundR", "Density", "Soft", "Blend", "BodyNoise", "NoiseScale", "TrailDensity", "FeetLow", "ShellT",
             "Hollow", "Pleat", "PleatCount", "Halo", "HaloReach", "PleatRise", "Yaw")
    inputs = []
    for name in names:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", name)
        inputs.append(ci)
    custom.set_editor_property("inputs", inputs)

    # camera and pixel relative to the quad (large-world positions do not go into a custom node);
    # the driver passes the quad's own position as QuadPos, so the shader works in world cm
    obj = g.expr(unreal.MaterialExpressionObjectPositionWS, -1100, -300)
    cam = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionCameraPositionWS, -1100, -400), obj,
               -850, -380)
    pix = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1100, -200), obj,
               -850, -220)
    g.connect(cam, "", custom, "CamRel")
    g.connect(pix, "", custom, "PixRel")
    g.connect(g.vector("QuadPos", (0.0, 0.0, 0.0), -850, -100), "", custom, "QuadPos")
    g.connect(g.expr(unreal.MaterialExpressionSceneDepth, -850, 20), "", custom, "SceneD")
    g.connect(g.expr(unreal.MaterialExpressionPixelDepth, -850, 100), "", custom, "PixD")
    tex = g.expr(unreal.MaterialExpressionTextureObjectParameter, -850, 180, parameter_name="PrimData",
                 texture=placeholder_tex)
    g.connect(tex, "", custom, "Tex")
    g.connect(g.scalar("Row", 0.0, -850, 380), "", custom, "Row")
    g.connect(g.scalar("Count", 0.0, -850, 440), "", custom, "Count")
    g.connect(g.expr(unreal.MaterialExpressionTime, -850, 500), "", custom, "Secs")
    anchor = g.vector("Anchor", (0.0, 0.0, 0.0), -850, 560)   # the ghost's feet; alpha: its yaw (radians)
    g.connect(anchor, "", custom, "Anchor")
    g.connect(anchor, "A", custom, "Yaw")
    bound = g.vector("Bound", (0.0, 0.0, 0.0), -850, 760)
    g.connect(bound, "", custom, "Bound")
    g.connect(bound, "A", custom, "BoundR")
    y = 960
    for name, value in (("Density", 0.02), ("Soft", 5.0), ("Blend", 6.0), ("BodyNoise", 3.5), ("NoiseScale", 0.085),
                        ("TrailDensity", 0.22), ("FeetLow", 0.45), ("ShellT", 5.0), ("Hollow", 0.3), ("Pleat", 0.5),
                        ("PleatCount", 1.5), ("Halo", 0.12), ("HaloReach", 20.0), ("PleatRise", 0.11)):
        g.connect(g.scalar(name, value, -850, y), "", custom, name)
        y += 60

    g.out(custom, unreal.MaterialProperty.MP_OPACITY)
    g.out(g.vector("GhostColor", (0.62, 0.66, 0.72), 0, -250), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.vector("GhostGlow", (0.012, 0.014, 0.018), 0, -150), unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(mat)


def build_flicker(path, low=0.68, high=1.12):
    mat = fresh_material(path)
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_LIGHT_FUNCTION)
    g = Graph(mat)
    # Fire flicker: two noise rates mixed, offset by world position so neighbouring fires do not pulse
    # together. Open bowl fires swing about +-25 %, lamp flames only a few percent (measured flame
    # behaviour, reference/revision3_research.md); the flame animation carries the liveliness.
    t = g.expr(unreal.MaterialExpressionTime, -1100, 0)
    wp = g.expr(unreal.MaterialExpressionWorldPosition, -1100, 200)
    offs = g.mul(g.mask(wp, -950, 200, r=True, g=True), g.const(0.0007, -950, 280), -800, 220)
    fast = g.add(g.append(g.mul(t, g.const(0.9, -950, 60), -820, 40), g.const(0.3, -820, 110), -700, 40),
                 offs, -560, 100)
    slow = g.add(g.append(g.mul(t, g.const(0.23, -950, 340), -820, 320), g.const(0.7, -820, 390), -700, 320),
                 offs, -560, 360)
    n = g.add(g.mul(noise_sample(g, fast, -450, 0), g.const(0.65, -250, 80), -150, 40),
              g.mul(noise_sample(g, slow, -450, 300), g.const(0.35, -250, 360), -150, 320), -20, 150)
    g.out(g.lerp(g.const(low, 100, 60), g.const(high, 100, 100), n, 240, 120),
          unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return finish(mat)


STATUE_EYES_HLSL = r"""
struct FStatueEye
{
	float Arc(float s, float Peak, float Height, float Power)
	{
		float x = s < Peak ? s / Peak * 0.5 : 0.5 + (s - Peak) / (1.0 - Peak) * 0.5;
		return Height * pow(max(sin(3.14159265 * saturate(x)), 0.0), Power);
	}
	float4 Draw(float4 Old, float3 P, float3 Cam, float3 C, float W, float3 U, float3 V, float TOff, float3 Iris)
	{
		float3 d = P - C;
		if (W < 0.01 || dot(d, d) > 0.5625 * W * W)
		{
			return Old;
		}
		// the painted eye's own template (tools/polychromy/face.py, eye_layers): s from the inner
		// to the outer corner, t up the face, both in eye widths
		float s = 0.5 + dot(d, U) / W;
		float t = dot(d, V) / W;
		float sc = saturate(s);
		float Up = Arc(sc, 0.45, 0.20, 0.75) + TOff;
		float Lo = -Arc(sc, 0.55, 0.14, 0.9) + TOff;
		float Open = saturate(0.5 - (max(max(t - Up, Lo - t), max(-s, s - 1.0)) + 0.008) / 0.02);
		if (Open <= 0.0)
		{
			return Old;
		}
		float2 Centre = float2(0.5, TOff + 0.02);
		// the eyeball turned towards the camera: the iris slides in the opening, more sideways than up
		float3 Gaze = normalize(Cam - C);
		float2 Shift = float2(clamp(dot(Gaze, U) * 0.45, -0.2, 0.2), clamp(dot(Gaze, V) * 0.3, -0.06, 0.07));
		float Was = saturate(0.5 - (length(float2(s, t) - Centre) - 0.2) / 0.02) * Open;
		float Dist = length(float2(s, t) - Centre - Shift);
		float IrisF = saturate(0.5 - (Dist - 0.18) / 0.02) * Open;
		float RingF = IrisF * saturate((Dist - 0.1404) / 0.02 + 0.5) * 0.9;
		float PupilF = saturate(0.5 - (Dist - 0.0756) / 0.02) * Open;
		// eye white where the painted iris was, then the iris, its darker ring and the pupil
		float4 New = lerp(Old, float4(0.8388, 0.7767, 0.6790, 0.25), Was);
		New = lerp(New, float4(Iris, 1.0), IrisF);
		New.rgb = lerp(New.rgb, float3(0.0232, 0.0091, 0.0037), RingF);
		New.rgb = lerp(New.rgb, float3(0.0037, 0.0022, 0.0020), PupilF);
		return New;
	}
};
float4 Paint = float4(PaintIn, CovIn);
if (Follow < 0.5)
{
	return Paint;
}
FStatueEye Eye;
Paint = Eye.Draw(Paint, P, Cam, EyeAC, EyeAW, EyeAU, EyeAV, EyeAT, Iris);
Paint = Eye.Draw(Paint, P, Cam, EyeBC, EyeBW, EyeBU, EyeBV, EyeBT, Iris);
return Paint;
"""


def statue_eyes(g, paint_rgb, cov):
    """F3 ghost mode: the statue's eyes follow the visitor. Returns the paint colour and coverage
    with the painted iris moved towards the camera.

    The eyes are painted (vertex colour) from a template fitted to the eye corners; the app's ghost
    driver hands each statue the template's frame (tools/statue_eyes.py -> F3StatueEyes.inl) through
    a dynamic instance: EyeAC / EyeBC centre and width (alpha), EyeAU / EyeBU the axis from the inner
    to the outer corner and the template's vertical offset (alpha), EyeAV / EyeBV the axis up the
    face, all in the mesh's own space (cm), and EyeIris. The shader redraws the template's opening
    there: eye white over the painted iris, and the iris, ring and pupil shifted towards the camera.
    With EyesFollow 0 (the default: the films, and the app outside ghost mode) nothing changes.
    """
    wp = g.expr(unreal.MaterialExpressionWorldPosition, -1500, 900)
    cam = g.expr(unreal.MaterialExpressionCameraPositionWS, -1500, 1000)
    local = []
    for src, y in ((wp, 900), (cam, 1000)):
        t = g.expr(unreal.MaterialExpressionTransformPosition, -1250, y,
                   transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                   transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
        g.connect(src, "", t, "")
        local.append(t)
    custom = g.expr(unreal.MaterialExpressionCustom, -850, 900, code=STATUE_EYES_HLSL,
                    output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4, description="StatueEyes")
    names = ("PaintIn", "CovIn", "P", "Cam", "Follow", "Iris", "EyeAC", "EyeAW", "EyeAU", "EyeAT", "EyeAV",
             "EyeBC", "EyeBW", "EyeBU", "EyeBT", "EyeBV")
    inputs = []
    for name in names:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", name)
        inputs.append(ci)
    custom.set_editor_property("inputs", inputs)
    g.connect(paint_rgb, "", custom, "PaintIn")
    g.connect(cov, "", custom, "CovIn")
    g.connect(local[0], "", custom, "P")
    g.connect(local[1], "", custom, "Cam")
    g.connect(g.scalar("EyesFollow", 0.0, -1250, 1100), "", custom, "Follow")
    g.connect(g.vector("EyeIris", (0.1, 0.04, 0.013), -1250, 1160), "", custom, "Iris")
    y = 1360
    for eye in ("A", "B"):
        c = g.vector("Eye%sC" % eye, (0.0, 0.0, 0.0), -1250, y)
        u = g.vector("Eye%sU" % eye, (1.0, 0.0, 0.0), -1250, y + 200)
        v = g.vector("Eye%sV" % eye, (0.0, 0.0, 1.0), -1250, y + 400)
        g.connect(c, "", custom, "Eye%sC" % eye)
        g.connect(c, "A", custom, "Eye%sW" % eye)
        g.connect(u, "", custom, "Eye%sU" % eye)
        g.connect(u, "A", custom, "Eye%sT" % eye)
        g.connect(v, "", custom, "Eye%sV" % eye)
        y += 600
    rgb = g.mask(custom, -550, 880, r=True, g=True, b=True)
    a = g.expr(unreal.MaterialExpressionComponentMask, -550, 960, r=False, g=False, b=False, a=True)
    g.connect(custom, "", a, "")
    return rgb, a


# The statue master's two looks. "pantheon": white marble indoors, a thin glaze of paint, the eyes that follow
# the visitor in ghost mode (statue_eyes). "colosseum": statues in the arches, in full sun: darker, rougher marble,
# cloth, hair and metal covering it fully, a thicker subsurface, no eyes.
STATUE_LOOKS = {
    "pantheon": {"tint": (1.0, 0.97, 0.92), "roughness": 0.32, "subsurface": (0.9, 0.78, 0.62), "opacity": 0.35,
                 "eyes": True, "full_cover": False},
    "colosseum": {"tint": (0.74, 0.70, 0.63), "roughness": 0.45, "subsurface": (0.45, 0.37, 0.28), "opacity": 0.7,
                  "eyes": False, "full_cover": True},
    # the Colosseum on the Ziarat White Marble set (build_statue_master(maps=...)): that set is darker than Marble021
    "colosseum_fx": {"tint": (1.50, 1.42, 1.28), "roughness": 0.45, "subsurface": (0.45, 0.37, 0.28), "opacity": 0.7,
                     "eyes": False, "full_cover": True},
}


STATUE_FX = r"""
float3 n = normalize(VN);
float3 px = ddx(P), py = ddy(P);
float k = dot(ddx(n), px) / max(dot(px, px), 1e-6) + dot(ddy(n), py) / max(dot(py, py), 1e-6);
float cav = saturate(-k * CavityScale - 0.05);
float2 sp = (P.xy + P.zz * float2(0.53, -0.61)) / 37.0;
float nz = TexNoise.SampleGrad(TexNoiseSampler, sp, ddx(sp), ddy(sp)).r;
float r = lerp(RoughLo, RoughHi, saturate((ORM.g - 0.35) * 1.6 + (nz - 0.5) * RoughNoise + cav * 0.5));
float ao = lerp(1.0, ORM.r, AOAmount) * (1.0 - 0.6 * cav);
return float3(lerp(1.0, ORM.r, 0.5 * AOAmount) * (1.0 - CavityDark * cav), r, ao);"""


def build_statue_master(path, marble_tex, look="pantheon", maps=None):
    """maps: None (the default, the graph as before) or {"normal": texture, "orm": texture, "ao": 0..1}: the marble set's
    normal and roughness maps, roughness RoughLo..RoughHi from the ORM map and noise, and the folds darkened and
    occluded by the mesh's own curvature (the cavities, from screen-space derivatives of the normal)."""
    lk = STATUE_LOOKS[look]
    mat = fresh_material(path)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_SUBSURFACE)
    g = Graph(mat)
    wat_fn = unreal.load_asset(WAT)
    tile = g.scalar("TileSize", 120.0, -1500, 0)
    call = world_tex(g, "Albedo", marble_tex, wat_fn, -1500, -250, tile)
    marble = g.mul(call, g.vector("MarbleTint", lk["tint"], -1100, -400), -850, -250, a_out="XYZ Texture")
    vc = g.expr(unreal.MaterialExpressionVertexColor, -1100, 100)
    # the painted FBX stores sRGB colours and Unreal hands them to the material unconverted, which made
    # every paint read too pale (Jupiter's violet mantle came out pink); approximate sRGB -> linear
    paint_srgb = g.mask(vc, -1000, 80, r=True, g=True, b=True)
    paint_rgb = g.expr(unreal.MaterialExpressionPower, -880, 80)
    g.connect(paint_srgb, "", paint_rgb, "Base")
    g.connect(g.const(2.2, -1000, 160), "", paint_rgb, "Exponent")
    if lk["full_cover"]:
        # cloth, hair and metal cover the marble fully, or it shines through in the sun and bleaches them;
        # skin stays the thin glaze it was painted as
        cov = g.expr(unreal.MaterialExpressionCustom, -750, 200, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT1,
                     code="return lerp(C, 1.0, 0.92 * smoothstep(0.50, 0.78, C));")
        pin = unreal.CustomInput()
        pin.set_editor_property("input_name", "C")
        cov.set_editor_property("inputs", [pin])
        g.connect(vc, "A", cov, "C")
    else:
        cov = g.mul(vc, g.scalar("PaintStrength", 1.0, -900, 250), -750, 200, a_out="A")
    if lk["eyes"]:
        paint_rgb, cov = statue_eyes(g, paint_rgb, cov)
    marble_rough = None
    if maps:
        flat = unreal.load_asset("/Engine/EngineMaterials/DefaultNormal")
        orm = world_tex(g, "ORMMap", maps["orm"], wat_fn, -1500, 900, tile)
        ins = {"P": (g.expr(unreal.MaterialExpressionWorldPosition, -1500, 1200), ""),
               "VN": (g.expr(unreal.MaterialExpressionVertexNormalWS, -1500, 1300), ""),
               "ORM": (orm, "XYZ Texture"),
               "TexNoise": (g.expr(unreal.MaterialExpressionTextureObject, -1500, 1400, texture=unreal.load_asset(NOISE_TEX)), "")}
        for i, (n, v) in enumerate((("CavityScale", 6.0), ("CavityDark", 0.35), ("RoughLo", 0.35), ("RoughHi", 0.55), ("RoughNoise", 0.6),
                                    ("AOAmount", maps.get("ao", 1.0)))):
            ins[n] = (g.scalar(n, v, -1800, 1200 + 60 * i), "")
        sfx = custom_node(g, STATUE_FX, unreal.CustomMaterialOutputType.CMOT_FLOAT3, ins, -1100, 1100, "StatueSurface")
        marble = g.mul(marble, g.mask(sfx, -900, 1000), -700, -250)
        marble_rough = g.mask(sfx, -900, 1100, r=False, g=True)
        g.out(g.mask(sfx, -900, 1200, r=False, b=True), unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
        ncall = world_tex(g, "NormalMap", maps["normal"] or flat, unreal.load_asset(WAN), -1500, 1600, tile)
        g.out(relief_normal(g, ncall, g.scalar("NormalStrength", 0.8, -1100, 1700), -1100, 1600), unreal.MaterialProperty.MP_NORMAL)
        mat.set_editor_property("tangent_space_normal", False)
    g.out(g.lerp(marble, paint_rgb, cov, -550, -50), unreal.MaterialProperty.MP_BASE_COLOR)
    rough = g.lerp(marble_rough or g.scalar("MarbleRoughness", lk["roughness"], -750, 350), g.scalar("PaintRoughness", 0.6, -750, 420), cov, -550, 380)
    g.out(rough, unreal.MaterialProperty.MP_ROUGHNESS)
    sss = g.mul(g.vector("SubsurfaceColor", lk["subsurface"], -750, 550),
                g.unary(unreal.MaterialExpressionOneMinus, cov, -750, 650), -550, 600)
    g.out(sss, unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    g.out(g.scalar("Opacity", lk["opacity"], -550, 720), unreal.MaterialProperty.MP_OPACITY)
    mat.set_editor_property("used_with_nanite", True)
    return finish(mat)


# --------------------------------------------------------------------------
# The surroundings (blender/surroundings.py, blender/trees.py): ground, streets, trees, grass
# --------------------------------------------------------------------------
#
# The HLSL below is written without functions of its own (a Custom node's code is the body of one function):
# the pieces used more than once, noise, a hash and a cell pattern, are spliced in as text by the helpers here.

def hlsl_hash(out, p):
    """A float 0..1 from a float2 (Dave Hoskins' hash without sine: steady on large coordinates)."""
    return "float %s; { float3 q_ = frac((%s).xyx * 0.1031); q_ += dot(q_, q_.yzx + 33.33); %s = frac((q_.x + q_.y) * q_.z); }\n" % (out, p, out)


def hlsl_noise(out, p):
    """Smooth value noise 0..1 at float2 p, one unit per cell."""
    return """float %(o)s;
{ float2 i_ = floor(%(p)s), f_ = frac(%(p)s); f_ = f_ * f_ * (3.0 - 2.0 * f_); float4 c_;
  [unroll] for (int k_ = 0; k_ < 4; k_++) { float2 q_ = i_ + float2(k_ & 1, k_ >> 1); float3 r_ = frac(q_.xyx * 0.1031);
    r_ += dot(r_, r_.yzx + 33.33); c_[k_] = frac((r_.x + r_.y) * r_.z); }
  %(o)s = lerp(lerp(c_.x, c_.y, f_.x), lerp(c_.z, c_.w, f_.x), f_.y); }
""" % {"o": out, "p": p}


def hlsl_cells(out, p, jitter):
    """Cells round jittered points (Voronoi) at float2 p: out.xy the way to the cell's point, out.z the
    distance to the nearest border, out.w the distance to the point; out_id the cell, for a hash."""
    return """float4 %(o)s; float2 %(o)s_id;
{ float2 i_ = floor(%(p)s), f_ = frac(%(p)s); float2 mg_ = 0.0, mr_ = 0.0; float md_ = 8.0;
  [unroll] for (int k_ = 0; k_ < 9; k_++) { float2 g_ = float2(k_ %% 3 - 1, k_ / 3 - 1); float2 q_ = i_ + g_;
    float3 h_ = frac(q_.xyx * float3(0.1031, 0.1030, 0.0973)); h_ += dot(h_, h_.yzx + 33.33);
    float2 r_ = g_ + 0.5 + (%(j)s) * (frac((h_.xx + h_.yz) * h_.zy) - 0.5) - f_; float d_ = dot(r_, r_);
    if (d_ < md_) { md_ = d_; mr_ = r_; mg_ = g_; } }
  float ed_ = 8.0;
  [unroll] for (int k2_ = 0; k2_ < 25; k2_++) { float2 g_ = mg_ + float2(k2_ %% 5 - 2, k2_ / 5 - 2); float2 q_ = i_ + g_;
    float3 h_ = frac(q_.xyx * float3(0.1031, 0.1030, 0.0973)); h_ += dot(h_, h_.yzx + 33.33);
    float2 r_ = g_ + 0.5 + (%(j)s) * (frac((h_.xx + h_.yz) * h_.zy) - 0.5) - f_;
    float2 dd_ = r_ - mr_; if (dot(dd_, dd_) > 1e-5) ed_ = min(ed_, dot(0.5 * (mr_ + r_), normalize(dd_))); }
  %(o)s = float4(mr_, ed_, sqrt(md_)); %(o)s_id = i_ + mg_; }
""" % {"o": out, "p": p, "j": jitter}


def custom_node(g, code, kind, inputs, x, y, description=""):
    """A Custom expression; inputs: name -> (expression, output pin)."""
    e = g.expr(unreal.MaterialExpressionCustom, x, y, code=code, output_type=kind, description=description)
    pins = []
    for n in inputs:
        p = unreal.CustomInput()
        p.set_editor_property("input_name", n)
        pins.append(p)
    e.set_editor_property("inputs", pins)
    for n, (src, out) in inputs.items():
        g.connect(src, out, e, n)
    return e


def tex_param(g, name, default, sampler, x, y):
    """A texture object for a Custom node to sample. Its sampler type is left at the default, as for the stone
    master's maps (world_tex): what it should be (sampler) only matters where a TextureSample node checks it."""
    return g.expr(unreal.MaterialExpressionTextureObjectParameter, x, y, parameter_name=name, texture=default)


ST = unreal.MaterialSamplerType
F1, F3, F4 = (getattr(unreal.CustomMaterialOutputType, "CMOT_FLOAT%d" % i) for i in (1, 3, 4))

# The ground: the map (red worn earth, green crown shade, blue gravel, alpha dryness; blender/surroundings.py) over
# MapHalf metres either side of the centre, grass from two textures at two scales and turned against each
# other, so neither repeats visibly, broken up by noise of 9, 37 and 140 m; straw where it is dry, darker
# under the trees; earth and gravel where the map says, their edges frayed by noise.
GROUND_COMMON = """
float2 xy = P.xy / 100.0;
float4 m = Texture2DSample(Map, MapSampler, (xy + H) / (2.0 * H));
""" + hlsl_noise("n1", "xy / 37.0") + hlsl_noise("n2", "xy / 9.0 + 5.3") + hlsl_noise("n3", "xy / 140.0 + 11.1") + hlsl_noise("n4", "xy / 1.7 + 2.9") + """
float edge = saturate((H - max(abs(xy.x), abs(xy.y))) / 60.0);           // beyond the map: noise only
m = lerp(float4(0.0, 0.0, 0.0, saturate(0.45 + (n3 - 0.5) * 1.1 + (n1 - 0.5) * 0.4)), m, edge);
float w = smoothstep(WearLo, WearHi, m.r + (n2 - 0.5) * 0.3 + (n4 - 0.5) * 0.25);
float gv = smoothstep(0.3, 0.6, m.b + (n4 - 0.5) * 0.3);
float2 ua = xy / TG, eu = xy / TE, vu = xy / TV;
"""
GROUND_COLOUR = GROUND_COMMON + """
float dry = saturate(m.a + (n1 - 0.5) * 0.3);
float2 ub = float2(xy.x * 0.766 - xy.y * 0.643, xy.x * 0.643 + xy.y * 0.766) / (TG * 1.37);
float3 ga = Texture2DSample(GA, GASampler, ua).rgb;
float3 gb = Texture2DSample(GB, GBSampler, ub).rgb;
float3 gf = Texture2DSample(GA, GASampler, ua * 0.173 + 0.31).rgb;
float3 grass = lerp(lerp(ga, gb, smoothstep(0.3, 0.7, n2)), gf, 0.3);
float3 straw = dot(grass, float3(0.3, 0.59, 0.11)) * DryTint + grass * 0.25;
grass = lerp(grass * GreenTint, straw, smoothstep(0.35, 0.9, dry));
grass *= lerp(float3(1.0, 1.0, 1.0), ShadeTint, m.g);
float hue = (n2 - 0.5) + (n4 - 0.5) * 0.5;                              // lawn colour drifting at 2-10 m, seen from afar
grass *= float3(1.0 + 0.07 * hue, 1.0 + 0.03 * hue, 1.0 - 0.08 * hue) * lerp(0.9, 1.08, n2);
float3 earth = Texture2DSample(E, ESampler, eu).rgb * EarthTint * lerp(1.0, 0.8, m.g);
float3 gravel = Texture2DSample(V, VSampler, vu).rgb * GravelTint;
float3 col = lerp(lerp(grass, earth, w), gravel, gv) * Bright * lerp(0.92, 1.08, n3);
return float4(col, lerp(0.92, 0.97, w));"""
GROUND_NORMAL = GROUND_COMMON + """
float2 tg = Texture2DSample(GN, GNSampler, ua).xy * 2.0 - 1.0;
float2 te = Texture2DSample(EN, ENSampler, eu).xy * 2.0 - 1.0;
float2 tv = Texture2DSample(GVN, GVNSampler, vu).xy * 2.0 - 1.0;
float3 side = float3(lerp(lerp(tg * 0.6, te, w), tv, gv) * NS, 0.0);
""" + hlsl_noise("b0", "xy / 3.1") + hlsl_noise("bx", "(xy + float2(0.3, 0.0)) / 3.1") + hlsl_noise("by", "(xy + float2(0.0, 0.3)) / 3.1") + \
    hlsl_noise("c0", "xy / 1.2 + 7.7") + hlsl_noise("cx", "(xy + float2(0.12, 0.0)) / 1.2 + 7.7") + hlsl_noise("cy", "(xy + float2(0.0, 0.12)) / 1.2 + 7.7") + """
side.xy += (float2(b0 - bx, b0 - by) * 2.2 + float2(c0 - cx, c0 - cy) * 0.9) * (1.0 - w) * (1.0 - gv);   // the lawn's lumps, which a texture loses with distance
float3 nv = normalize(VN);
return normalize(nv + side - dot(side, nv) * nv);"""


def build_ground_master(path, white, flat, map_default):
    """The surroundings' ground (blender/surroundings.py terrain()): see GROUND_COMMON. World-space normal."""
    mat = fresh_material(path)
    g = Graph(mat)
    P, VN = g.expr(unreal.MaterialExpressionWorldPosition, -1400, 0), g.expr(unreal.MaterialExpressionVertexNormalWS, -1400, 100)
    ins = {"P": (P, ""), "VN": (VN, ""), "Map": (tex_param(g, "GroundMap", map_default, ST.SAMPLERTYPE_LINEAR_COLOR, -1400, 200), "")}
    for i, (n, d, s) in enumerate((("GA", "GrassA", ST.SAMPLERTYPE_COLOR), ("GB", "GrassB", ST.SAMPLERTYPE_COLOR), ("E", "Earth", ST.SAMPLERTYPE_COLOR),
                                   ("V", "Gravel", ST.SAMPLERTYPE_COLOR), ("GN", "GrassNormal", ST.SAMPLERTYPE_NORMAL),
                                   ("EN", "EarthNormal", ST.SAMPLERTYPE_NORMAL), ("GVN", "GravelNormal", ST.SAMPLERTYPE_NORMAL))):
        ins[n] = (tex_param(g, d, flat if s == ST.SAMPLERTYPE_NORMAL else white, s, -1400, 300 + 100 * i), "")
    for i, (n, v) in enumerate((("H", 640.0), ("TG", 2.5), ("TE", 3.0), ("TV", 1.6), ("WearLo", 0.2), ("WearHi", 0.7), ("Bright", 1.0), ("NS", 0.6))):
        ins[n] = (g.scalar({"H": "MapHalf", "TG": "GrassTile", "TE": "EarthTile", "TV": "GravelTile", "NS": "NormalStrength", "Bright": "Brightness"}.get(n, n),
                           v, -1700, 100 * i), "")
    for i, (n, v) in enumerate((("DryTint", (0.95, 0.82, 0.50)), ("GreenTint", (0.85, 0.95, 0.78)), ("ShadeTint", (0.62, 0.70, 0.58)),
                                ("EarthTint", (1.0, 1.0, 1.0)), ("GravelTint", (1.0, 0.97, 0.90)))):
        ins[n] = (g.vector(n, v, -1700, 900 + 100 * i), "")
    col = custom_node(g, GROUND_COLOUR, F4, {k: v for k, v in ins.items() if k not in ("VN", "GN", "EN", "GVN", "NS")}, -800, 0, "GroundColour")
    g.out(g.mask(col, -500, 0, r=True, g=True, b=True), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(_alpha(g, col, -500, 120), unreal.MaterialProperty.MP_ROUGHNESS)
    keep = ("P", "VN", "Map", "GN", "EN", "GVN", "H", "TG", "TE", "TV", "WearLo", "WearHi", "NS")
    nrm = custom_node(g, GROUND_NORMAL, F3, {k: ins[k] for k in keep}, -800, 400, "GroundNormal")
    g.out(nrm, unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    return finish(mat)


def _alpha(g, e, x, y):
    """The fourth channel of a float4 expression (ComponentMask with A only)."""
    m = g.expr(unreal.MaterialExpressionComponentMask, x, y, r=False, g=False, b=False, a=True)
    g.connect(e, "", m, "")
    return m


# Streets, kerbs and squares (blender/surroundings.py build_road(), build_area()). UV0: metres across the street
# from its middle and metres along it (a kerb: metres round its profile from the road; a pavement: metres from
# the kerb); UV1.x: across, -1 at one edge, 1 at the other (a square: metres in from its edge, EdgeFromUV1 1).
# Textures are laid by world position, one projection chosen by the face's main direction. Mode picks the surface:
# 0 asphalt: tyre-darkened lanes 3.5 m wide, faded markings, rectangular repairs, cracks, dust in the gutters
# 1 setts (sampietrini): lifted and sunk stones, polished wheel tracks, grass in the joints near the edges
# 2 basalt: polygonal blocks of CellSize metres drawn here, each dished in the middle, cart ruts a gauge of
#   1.45 m apart, dark joints, grass in them and blocks missing (Missing) on the old road
# 3 slabs: blocks BlockLength long along a kerb, in rows SlabWidth wide on a pavement, splashed low down
# Junction 1 (off by default, and then UV1.y is not read): the second UV set's V says how near a junction is
# (surroundings.py Mouth: 0 none, 1 in its mouth, the sign the side of the lane towards it; Unreal turns V over
# on import, so it is read as 1 - UV1.y). On asphalt the lane lines stop short of the junction behind a
# pedestrian crossing and a stop line on the lane towards it, and the tyre tracks run on through the mouth to
# where the value climbs from 1 to 2, giving way there to even wear; on basalt the ruts fade; on a square of
# setts it is how much asphalt (Second, SecondTile, SecondTint, SecondRoughness: the mean of the asphalt's
# roughness map, which the square's material does not carry) has run in from a street's mouth, the line between
# the two broken up by noise.
ROAD_COMMON = """
float2 xy = P.xy / 100.0;
float3 nv = normalize(VN);
float3 an = abs(nv);
float2 tuv; float3 ax, ay;
if (an.z >= max(an.x, an.y)) { tuv = xy; ax = float3(1, 0, 0); ay = float3(0, 1, 0); }
else if (an.x > an.y) { tuv = P.yz / 100.0; ax = float3(0, 1, 0); ay = float3(0, 0, 1); }
else { tuv = P.xz / 100.0; ax = float3(1, 0, 0); ay = float3(0, 0, 1); }
tuv /= Tile;
float3 a = Texture2DSample(A, ASampler, tuv).rgb * Tint;
float4 rq = Texture2DSample(AR, ARSampler, tuv); float r = lerp(rq.r, rq.g, RoughG) * Rough;     // RoughG 1: an ORM map
float2 tn = (Texture2DSample(AN, ANSampler, tuv).xy * 2.0 - 1.0) * NS;
float3 tilt = ax * tn.x + ay * tn.y;
float t = UV0.x, s = UV0.y, x = abs(t);
float hw = abs(UV1.x) > 0.05 ? abs(t / UV1.x) : 99.0;
float ed = EdgeUV1 > 0.5 ? UV1.x : hw - x;                // metres in from the edge
float jn = Junction > 0.5 ? 1.0 - UV1.y : 0.0, ja = min(abs(jn), 1.0), je = saturate(abs(jn) - 1.0);
""" + hlsl_noise("n1", "xy / 3.1") + hlsl_noise("n1x", "(xy + float2(0.15, 0.0)) / 3.1") + hlsl_noise("n1y", "(xy + float2(0.0, 0.15)) / 3.1") + \
    hlsl_noise("n2", "xy / 0.7 + 3.3") + hlsl_noise("n3", "xy / 23.0 + 7.7") + """
float3 grassc = Texture2DSample(G, GSampler, xy / 0.9).rgb * GrassTint;
float3 col = a;
float lm = fmod(x, 3.5);
float dtr = min(abs(lm - 0.9), abs(lm - 2.6));            // to the nearest wheel track: lanes 3.5 m wide from the middle
if (Mode < 0.5)
{
    float track = lerp(exp(-dtr * dtr / 0.12) * step(0.4, ed), 0.6, je);      // at a mouth's far edge wheels go every way: worn all over
    col *= lerp(1.0, LaneDark, track * (0.7 + 0.6 * n1));
    r = lerp(r, r * Polish, track);
    float lb = min(lm, 3.5 - lm);
    float dash = step(frac(s / 9.0), 0.45) * (1.0 - smoothstep(0.06, 0.09, lb)) * step(4.5, hw) * step(0.5, x);
    float eline = 1.0 - smoothstep(0.06, 0.09, abs(ed - 0.45));
    if (ja > 0.001)
    {
        float dj = 16.0 * (1.0 - ja);                      // metres back from the junction's throat (surroundings.py APPROACH)
        float zebra = step(1.5, dj) * step(dj, 5.5) * step(frac(x + 0.25), 0.5) * step(0.7, ed);
        float halt = step(6.4, dj) * step(dj, 6.9) * step(jn * t, 0.0) * step(0.6, ed);
        dash = max(dash * step(7.5, dj), max(zebra, halt));
    }
    float mark = saturate(max(dash, eline)) * Marking * smoothstep(0.3, 0.7, 0.6 * n2 + 0.6 * n1);
    col = lerp(col, float3(0.55, 0.55, 0.52), mark);
    r = lerp(r, 0.6, mark);
    float2 pc = float2(floor(x / 3.5) + (t < 0.0 ? 50.0 : 0.0), floor(s / 7.0));
""" + hlsl_hash("ph", "pc") + hlsl_hash("ph2", "pc + 17.0") + """
    float2 pf = float2(frac(x / 3.5), frac(s / 7.0));
    float inP = step(ph, Patches) * step(0.05 + 0.25 * ph2, pf.x) * step(pf.x, 0.95 - 0.25 * frac(ph2 * 7.0))
              * step(0.1, pf.y) * step(pf.y, 0.9 - 0.3 * frac(ph2 * 13.0));
    col = lerp(col, Texture2DSample(B, BSampler, tuv * 1.3).rgb * Tint * 0.75, inP);
""" + hlsl_cells("cv", "xy / 1.4", "1.0") + """
    float cm = smoothstep(0.55, 0.8, n3 + 0.25 * n1 + 0.3 * (1.0 - smoothstep(0.2, 1.5, ed))) * Cracks * (1.0 - inP);
    float crack = (1.0 - smoothstep(0.0, 0.025, cv.z)) * cm;
    col *= 1.0 - 0.65 * crack;
    r = lerp(r, 1.0, crack);
    col = lerp(col, col * float3(1.05, 0.98, 0.88), (1.0 - smoothstep(0.1, 0.7, ed)) * Grime);
}
else if (Mode < 1.5)
{
    float lum = dot(a, float3(0.3, 0.59, 0.11)) / max(dot(Tint, float3(0.3, 0.59, 0.11)), 0.01);
    float joint = 1.0 - smoothstep(0.12, 0.3, lum);
    tilt.xy += Uneven * float2(n1 - n1x, n1 - n1y) * 6.0;
    float worn = EdgeUV1 > 0.5 ? smoothstep(2.0, 12.0, ed) : exp(-dtr * dtr / 0.2) * step(0.4, ed);
    r = lerp(r, r * Polish, worn);
    col *= lerp(1.0, 0.92, worn);
    float gz = JointGrass * (1.0 - smoothstep(0.0, GrassEdge, ed)) * smoothstep(0.35, 0.65, 0.7 * n1 + 0.5 * n2 - 0.1);
    col = lerp(col * lerp(1.0, 0.75, joint * Grime), grassc, joint * saturate(gz * 1.5));
    r = lerp(r, 0.9, joint * gz);
    if (ja > 0.001)
    {
        float am = smoothstep(0.42, 0.58, ja + (n1 - 0.5) * 0.35 + (n2 - 0.5) * 0.2);
        col = lerp(col, Texture2DSample(B, BSampler, xy / Tile2).rgb * Tint2 * (0.92 + 0.16 * n3), am);
        r = lerp(r, Rough2, am);
        tilt *= 1.0 - 0.85 * am;
    }
}
else if (Mode < 2.5)
{
""" + hlsl_cells("bv", "xy / Cell", "0.9") + hlsl_hash("cr", "bv_id") + hlsl_hash("cr2", "bv_id + 31.0") + """
    float jw = 0.02 / Cell;
    float joint = 1.0 - smoothstep(jw, jw * 2.5, bv.z);
    col = a * (0.82 + 0.36 * cr);
    tilt.xy += Dish * bv.xy * 0.6;                         // hollowed: the face leans towards the stone's middle
    r = lerp(r, r * Polish, Dish * (1.0 - joint));
    float lane = hw > 3.6 ? hw * 0.5 : 0.0;
    float c1 = abs(lane - 0.72), c2 = lane + 0.72;
    float c = abs(x - c1) < abs(x - c2) ? c1 : c2;
    float rut = exp(-(x - c) * (x - c) / 0.02) * Ruts * step(0.5, ed) * (1.0 - step(0.5, EdgeUV1)) * (1.0 - ja);
    col *= 1.0 - 0.3 * rut;
    r = lerp(r, r * Polish, rut);
    float3 dpx = ddx(P), dpy = ddy(P);                    // across the street: the gradient of UV0.x on the surface
    float3 r1 = cross(dpy, nv), r2 = cross(nv, dpx);
    float det = dot(dpx, r1);
    float3 gt = (r1 * ddx(t) + r2 * ddy(t)) / (abs(det) > 1e-8 ? det : 1e-8);
    float3 acr = length(gt) > 1e-9 ? normalize(gt) : float3(0, 0, 0);
    tilt += -4.0 * (x - c) * rut * sign(t) * acr;
    float gone = step(cr2, Missing);
    float gz = JointGrass * smoothstep(0.3, 0.6, 0.7 * n1 + 0.5 * n2 - 0.1);
    col = lerp(col * lerp(1.0, 0.55, joint), grassc, saturate(joint * gz * 1.5));
    col = lerp(col, lerp(float3(0.20, 0.16, 0.11), grassc, smoothstep(0.3, 0.7, n2)), gone);
    tilt = lerp(tilt, float3(0, 0, 0), gone);
    r = lerp(r, 0.95, max(gone, joint * 0.5));
}
else
{
    float row = floor(t / SlabW);
""" + hlsl_hash("rr", "float2(row, 3.7)") + """
    float sl = s + rr * BlockLen;
    float k = floor(sl / BlockLen);
""" + hlsl_hash("bl", "float2(k, row)") + """
    float fr = frac(sl / BlockLen) * BlockLen;
    float fc = frac(t / SlabW) * SlabW;
    float dj = min(min(fr, BlockLen - fr), SlabW < 50.0 ? min(fc, SlabW - fc) : 99.0);
    float joint = 1.0 - smoothstep(0.004, 0.012, dj);
    col = a * (0.86 + 0.28 * bl) * lerp(1.0, 0.6, joint);
    col *= lerp(1.0, 1.0 - Grime, 1.0 - smoothstep(0.0, 0.18, t));
    col = lerp(col, grassc, joint * JointGrass * smoothstep(0.4, 0.7, n1));
    r *= lerp(1.0, 1.1, joint);
}
"""
ROAD_COLOUR = ROAD_COMMON + "return float4(saturate(col * Bright), saturate(r));"
ROAD_NORMAL = ROAD_COMMON + "return normalize(nv + tilt - dot(tilt, nv) * nv);"
ROAD_SCALARS = (("Mode", 0.0), ("Tile", 3.0), ("Bright", 1.0), ("Rough", 1.0), ("NS", 0.5), ("LaneDark", 0.8), ("Marking", 0.0), ("Cracks", 0.0),
                ("Patches", 0.0), ("JointGrass", 0.0), ("GrassEdge", 1.0), ("Ruts", 0.0), ("Dish", 0.0), ("Cell", 0.8), ("Missing", 0.0),
                ("Polish", 0.8), ("EdgeUV1", 0.0), ("Grime", 0.3), ("BlockLen", 1.0), ("SlabW", 100.0), ("Uneven", 0.0), ("Junction", 0.0),
                ("Tile2", 3.0), ("Rough2", 0.5), ("RoughG", 0.0))
ROAD_NAMES = {"Bright": "Brightness", "Rough": "Roughness", "NS": "NormalStrength", "Cell": "CellSize", "EdgeUV1": "EdgeFromUV1",
              "BlockLen": "BlockLength", "SlabW": "SlabWidth", "Tile": "TileSize", "Tile2": "SecondTile", "Rough2": "SecondRoughness"}


def build_road_master(path, white, flat):
    """Streets, kerbs, pavements and squares: see ROAD_COMMON. World-space normal; two-sided for the skirts."""
    mat = fresh_material(path)
    g = Graph(mat)
    ins = {"P": (g.expr(unreal.MaterialExpressionWorldPosition, -1400, 0), ""), "VN": (g.expr(unreal.MaterialExpressionVertexNormalWS, -1400, 100), ""),
           "UV0": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 200, coordinate_index=0), ""),
           "UV1": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 300, coordinate_index=1), "")}
    for i, (n, d, s) in enumerate((("A", "Albedo", ST.SAMPLERTYPE_COLOR), ("AN", "NormalMap", ST.SAMPLERTYPE_NORMAL),
                                   ("AR", "RoughnessMap", ST.SAMPLERTYPE_LINEAR_GRAYSCALE), ("B", "Second", ST.SAMPLERTYPE_COLOR),
                                   ("G", "Grass", ST.SAMPLERTYPE_COLOR))):
        ins[n] = (tex_param(g, d, flat if s == ST.SAMPLERTYPE_NORMAL else white, s, -1400, 400 + 100 * i), "")
    for i, (n, v) in enumerate(ROAD_SCALARS):
        ins[n] = (g.scalar(ROAD_NAMES.get(n, n), v, -1700, 100 * i), "")
    ins["Tint"] = (g.vector("BaseColor", (1.0, 1.0, 1.0), -1700, 2200), "")
    ins["GrassTint"] = (g.vector("GrassTint", (0.62, 0.70, 0.42), -1700, 2300), "")
    ins["Tint2"] = (g.vector("SecondTint", (1.0, 1.0, 1.0), -1700, 2400), "")
    col = custom_node(g, ROAD_COLOUR, F4, ins, -800, 0, "RoadColour")
    g.out(g.mask(col, -500, 0, r=True, g=True, b=True), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(_alpha(g, col, -500, 120), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(custom_node(g, ROAD_NORMAL, F3, ins, -800, 400, "RoadNormal"), unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    mat.set_editor_property("two_sided", True)
    return finish(mat)


# Flat paving from one scanned texture set (B colour, N normal, ORM occlusion/roughness/metal, H height), for ground
# without UVs: laid by world position from above (the faces are level; P.xy). Against the repeat, a second copy of the
# set turned by Rotate2 degrees and scaled by Scale2 takes over in patches of noise BlendScale metres across; where
# the two meet, the taller of the two heights wins within BlendDepth, so whole stones change over rather than ghosting
# into each other. MacroAmount / MacroHue at MacroScale metres: brightness and warmth drifting with a separate noise.
# CavityShade: the ORM occlusion multiplied into the colour as well (it also goes to the AO output, by AOAmount).
PAVING = """
float2 xy = P.xy / 100.0;
float2 uv1 = xy / (Tile / 100.0);
float ca = cos(Rot2 * 0.0174533), sa = sin(Rot2 * 0.0174533);
float2 uv2 = float2(ca * uv1.x - sa * uv1.y, sa * uv1.x + ca * uv1.y) * Scale2 + float2(0.37, 0.71);
""" + hlsl_noise("nb", "xy / BlendScale + 4.1") + hlsl_noise("nb2", "xy / (0.37 * BlendScale) + 9.7") + \
    hlsl_noise("nm1", "xy / MacroScale + 1.3") + hlsl_noise("nm2", "xy / (0.27 * MacroScale) + 6.2") + \
    hlsl_noise("nm3", "xy / (0.61 * MacroScale) + 3.9") + """
float w = AntiTile * smoothstep(0.3, 0.7, 0.75 * nb + 0.25 * nb2);
float h1 = Texture2DSample(TexH, TexHSampler, uv1).r, h2 = Texture2DSample(TexH, TexHSampler, uv2).r;
float a1 = h1 + 1.0 - w, a2 = h2 + w, ma = max(a1, a2) - max(BlendDepth, 0.01);
float b1 = max(a1 - ma, 0.0), b2 = max(a2 - ma, 0.0), k = b2 / max(b1 + b2, 1e-4);
float3 c1 = Texture2DSample(TexB, TexBSampler, uv1).rgb, c2 = Texture2DSample(TexB, TexBSampler, uv2).rgb;
float3 o1 = Texture2DSample(TexO, TexOSampler, uv1).rgb, o2 = Texture2DSample(TexO, TexOSampler, uv2).rgb;
float2 t1 = Texture2DSample(TexN, TexNSampler, uv1).xy * 2.0 - 1.0, t2 = Texture2DSample(TexN, TexNSampler, uv2).xy * 2.0 - 1.0;
float3 tilt1 = float3(t1.x, t1.y, 0.0);
float3 tilt2 = float3(t2.x * ca + t2.y * sa, -t2.x * sa + t2.y * ca, 0.0);     // the turned copy's U and V in the world
float3 col = lerp(c1, c2, k), orm = lerp(o1, o2, k), tilt = lerp(tilt1, tilt2, k) * NS;
float macro = 1.0 + MacroAmount * ((nm1 - 0.5) * 1.6 + (nm2 - 0.5) * 0.8);
float3 hue = lerp(float3(0.96, 1.0, 1.05), float3(1.04, 1.0, 0.95), nm3);
col = col * Tint * Bright * macro * lerp(float3(1.0, 1.0, 1.0), hue, MacroHue) * lerp(1.0, orm.r, CavityShade);
float3 nv = normalize(VN);
PavNormal = normalize(nv + tilt - dot(tilt, nv) * nv);
PavAO = lerp(1.0, orm.r, AOAmount);
return float4(saturate(col), saturate(orm.g * Rough));
"""
PAVING_SCALARS = (("Tile", "TileSize", 300.0), ("Rot2", "Rotate2", 37.0), ("Scale2", "Scale2", 1.13),
                  ("AntiTile", "AntiTile", 1.0), ("BlendScale", "BlendScale", 9.0), ("BlendDepth", "BlendDepth", 0.15),
                  ("MacroAmount", "MacroAmount", 0.12), ("MacroScale", "MacroScale", 17.0), ("MacroHue", "MacroHue", 0.5),
                  ("Bright", "Brightness", 1.0), ("Rough", "Roughness", 1.0), ("NS", "NormalStrength", 1.0),
                  ("CavityShade", "CavityShade", 0.5), ("AOAmount", "AOAmount", 1.0))


def build_paving_master(path, white, flat):
    """Level paving from a scanned texture set without UVs, the repeat broken up: see PAVING. World-space normal."""
    mat = fresh_material(path)
    g = Graph(mat)
    ins = {"P": (g.expr(unreal.MaterialExpressionWorldPosition, -1400, 0), ""),
           "VN": (g.expr(unreal.MaterialExpressionVertexNormalWS, -1400, 100), "")}
    for i, (n, d, s) in enumerate((("TexB", "Albedo", ST.SAMPLERTYPE_COLOR), ("TexN", "NormalMap", ST.SAMPLERTYPE_NORMAL),
                                   ("TexO", "ORMMap", ST.SAMPLERTYPE_LINEAR_COLOR), ("TexH", "HeightMap", ST.SAMPLERTYPE_LINEAR_GRAYSCALE))):
        ins[n] = (tex_param(g, d, flat if s == ST.SAMPLERTYPE_NORMAL else white, s, -1400, 200 + 100 * i), "")
    for i, (n, param, v) in enumerate(PAVING_SCALARS):
        ins[n] = (g.scalar(param, v, -1700, 100 * i), "")
    ins["Tint"] = (g.vector("BaseColor", (1.0, 1.0, 1.0), -1700, 100 * len(PAVING_SCALARS)), "")
    e = custom_node(g, PAVING, F4, ins, -800, 0, "Paving")
    _custom_outputs(e, (("PavNormal", F3), ("PavAO", F1)))
    g.out(g.mask(e, -500, 0, r=True, g=True, b=True), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(_alpha(g, e, -500, 120), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(e, unreal.MaterialProperty.MP_NORMAL, "PavNormal")
    g.out(e, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION, "PavAO")
    mat.set_editor_property("tangent_space_normal", False)
    return finish(mat)


def build_foliage_master(path, atlas):
    """Leaf and needle cards (blender/trees.py): masked by the atlas's alpha, two-sided, lit through.
    UV0: the atlas; UV1.x: how deep the card sits in its crown (0 outside, 1 at the heart: darker), UV1.y: a
    random number per card. Each tree (an instance) gets its own tint between TintA and TintB and its own
    brightness; a few (Yellowing) turn yellow in places. A slight sway, more on the outer cards."""
    mat = fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("opacity_mask_clip_value", 0.4)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = Graph(mat)
    uv1 = g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 200, coordinate_index=1)
    tex = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1100, 0, parameter_name="Atlas", texture=atlas,
                 sampler_type=ST.SAMPLERTYPE_COLOR)
    rnd = g.expr(unreal.MaterialExpressionPerInstanceRandom, -1400, 300)
    col = custom_node(g, """
float3 tint = lerp(TintA, TintB, frac(R * 3.17));
float card = 0.85 + 0.3 * frac(D.y * 13.7);
float3 c = C * tint * card * lerp(1.0, Inner, saturate(D.x)) * Bright * (0.88 + 0.24 * frac(R * 11.3));
float y = step(1.0 - Yellow, frac(R * 5.71)) * frac(D.y * 3.3);
return lerp(c, dot(c, float3(0.3, 0.59, 0.11)) * YellowTint * 2.0, y * 0.6);""", F3,
                      {"C": (tex, "RGB"), "D": (uv1, ""), "R": (rnd, ""), "TintA": (g.vector("TintA", (0.95, 1.0, 0.90), -1400, 400), ""),
                       "TintB": (g.vector("TintB", (1.05, 0.98, 0.85), -1400, 500), ""), "Inner": (g.scalar("InnerShade", 0.45, -1400, 600), ""),
                       "Bright": (g.scalar("Brightness", 1.0, -1400, 700), ""), "Yellow": (g.scalar("Yellowing", 0.0, -1400, 800), ""),
                       "YellowTint": (g.vector("YellowTint", (0.95, 0.80, 0.35), -1400, 900), "")}, -700, 100, "LeafColour")
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.mul(col, g.scalar("Translucency", 0.55, -700, 300), -450, 250), unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    g.out(tex, unreal.MaterialProperty.MP_OPACITY_MASK, "A")
    g.out(g.scalar("Roughness", 0.55, -450, 400), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(g.scalar("Specular", 0.35, -450, 480), unreal.MaterialProperty.MP_SPECULAR)
    wind = custom_node(g, """
float ph = dot(P.xy, float2(0.013, 0.011));
float sw = sin(T * 1.3 + ph) * 0.6 + sin(T * 2.7 + ph * 1.7 + D.y * 6.0) * 0.4;
return float3(sw, sw * 0.6, 0.0) * Wind * (0.4 + 0.6 * (1.0 - saturate(D.x)));""", F3,
                       {"P": (g.expr(unreal.MaterialExpressionWorldPosition, -1100, 700), ""), "D": (uv1, ""),
                        "T": (g.expr(unreal.MaterialExpressionTime, -1100, 800), ""), "Wind": (g.scalar("Wind", 3.0, -1100, 900), "")},
                       -700, 700, "LeafSway")
    g.out(wind, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    return finish(mat)


def build_tuft_master(path, map_default):
    """Grass tufts (blender/trees.py tuft_meshes()): dark at the root, light at the tip (UV0.x: up the blade,
    UV0.y: a random number per blade), straw-coloured where the ground map says dry, darker under the crowns.
    Between FadeStart and FadeEnd cm from the camera the blades sink into the ground, where the ground's own
    texture has taken over; nearer they sway a little."""
    mat = fresh_material(path)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = Graph(mat)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 0)
    P = g.expr(unreal.MaterialExpressionWorldPosition, -1400, 100)
    col = custom_node(g, """
float2 xy = P.xy / 100.0;
float4 m = Texture2DSampleLevel(Map, MapSampler, (xy + H) / (2.0 * H), 0.0);
float3 tip = lerp(Tip, DryTip, smoothstep(0.4, 0.85, m.a));
float3 c = lerp(Root, tip, saturate(UV.x)) * (0.75 + 0.5 * frac(UV.y * 7.3 + R * 3.1));
return c * lerp(1.0, 0.7, m.g);""", F3,
                      {"UV": (uv, ""), "P": (P, ""), "R": (g.expr(unreal.MaterialExpressionPerInstanceRandom, -1400, 200), ""),
                       "Map": (tex_param(g, "GroundMap", map_default, ST.SAMPLERTYPE_LINEAR_COLOR, -1400, 300), ""),
                       "H": (g.scalar("MapHalf", 640.0, -1400, 400), ""), "Root": (g.vector("RootColor", (0.035, 0.05, 0.015), -1400, 500), ""),
                       "Tip": (g.vector("TipColor", (0.20, 0.26, 0.07), -1400, 600), ""),
                       "DryTip": (g.vector("DryTipColor", (0.42, 0.36, 0.17), -1400, 700), "")}, -700, 0, "TuftColour")
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.mul(col, g.const(0.6, -700, 250), -450, 250), unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    g.out(g.scalar("Roughness", 0.7, -450, 350), unreal.MaterialProperty.MP_ROUGHNESS)
    wpo = custom_node(g, """
float f = saturate((length(P - Cam) - FadeStart) / max(FadeEnd - FadeStart, 1.0));
float k = UV.x * UV.x;
float ph = dot(P.xy, float2(0.021, 0.017));
float2 w = float2(sin(T * 1.9 + ph), sin(T * 1.4 + ph * 1.3)) * Wind * k;
return float3(w * (1.0 - f), -UV.x * Height * f);""", F3,
                      {"UV": (uv, ""), "P": (P, ""), "Cam": (g.expr(unreal.MaterialExpressionCameraPositionWS, -1100, 600), ""),
                       "T": (g.expr(unreal.MaterialExpressionTime, -1100, 700), ""), "FadeStart": (g.scalar("FadeStart", 5000.0, -1100, 800), ""),
                       "FadeEnd": (g.scalar("FadeEnd", 8000.0, -1100, 900), ""), "Height": (g.scalar("SinkDepth", 55.0, -1100, 1000), ""),
                       "Wind": (g.scalar("Wind", 2.0, -1100, 1100), "")}, -700, 700, "TuftFade")
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    return finish(mat)


def build_garland_master(path, atlas, data):
    """The festoons' leaves, fruit and roses (blender/festive.py; the atlas: tools/garland_atlas.py). Masked by the
    atlas's alpha, two-sided foliage lit through the leaves; no sway, so the shadows stay cached. The data map
    holds each leaf's normal (R G, DirectX), its roughness (B: bay laurel waxy, oak dull) and how much light passes
    through (A). UV1.x: how deep in the bundle (darker), UV1.y: a random number per card. Each garland (an instance)
    gets its own green between TintA and TintB, each card a little more or less, and a few cards (Yellowing) are
    turning; only what is green is tinted, so fruit, roses and flowers keep their colours."""
    mat = fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("opacity_mask_clip_value", 0.4)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = Graph(mat)
    uv1 = g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 200, coordinate_index=1)
    tex = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1100, 0, parameter_name="Atlas", texture=atlas,
                 sampler_type=ST.SAMPLERTYPE_COLOR)
    dat = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1100, 350, parameter_name="Data", texture=data,
                 sampler_type=ST.SAMPLERTYPE_LINEAR_COLOR)
    rnd = g.expr(unreal.MaterialExpressionPerInstanceRandom, -1400, 300)
    col = custom_node(g, """
float green = saturate((C.g / max(C.r, 0.002) - 1.1) * 3.0);
float ri = frac(R * 7.31);
float rc = D.y;
float3 leaf = C * lerp(TintA, TintB, frac(ri + rc * 0.37)) * (0.78 + 0.44 * frac(rc * 13.7));
float y = step(1.0 - Yellow, frac(rc * 5.71 + ri * 2.3));
leaf = lerp(leaf, dot(leaf, float3(0.3, 0.59, 0.11)) * YellowTint * 1.6, y * 0.65);
float3 c = lerp(C * (0.9 + 0.2 * frac(rc * 3.3)), leaf, green);
return c * lerp(1.0, Inner, saturate(D.x)) * Bright;""", F3,
                      {"C": (tex, "RGB"), "D": (uv1, ""), "R": (rnd, ""), "TintA": (g.vector("TintA", (0.80, 0.92, 0.78), -1400, 400), ""),
                       "TintB": (g.vector("TintB", (1.08, 1.04, 0.78), -1400, 500), ""), "Inner": (g.scalar("InnerShade", 0.35, -1400, 600), ""),
                       "Bright": (g.scalar("Brightness", 1.0, -1400, 700), ""), "Yellow": (g.scalar("Yellowing", 0.06, -1400, 800), ""),
                       "YellowTint": (g.vector("YellowTint", (0.95, 0.80, 0.35), -1400, 900), "")}, -700, 100, "GarlandColour")
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    nrm = custom_node(g, """
float2 xy = (N.rg * 2.0 - 1.0) * Strength;
return float3(xy, sqrt(saturate(1.0 - dot(xy, xy))));""", F3,
                      {"N": (dat, "RGBA"), "Strength": (g.scalar("NormalStrength", 1.0, -1100, 650), "")}, -700, 400, "GarlandNormal")
    g.out(nrm, unreal.MaterialProperty.MP_NORMAL)
    g.out(g.mul(dat, g.scalar("RoughnessScale", 1.0, -700, 560), -450, 520, a_out="B"), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(g.scalar("Specular", 0.55, -450, 600), unreal.MaterialProperty.MP_SPECULAR)
    lit = g.mul(col, g.scalar("Translucency", 0.6, -700, 700), -450, 680)
    g.out(g.mul(lit, dat, -250, 700, b_out="A"), unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    ao = custom_node(g, "return lerp(1.0, AO, saturate(D.x));", F1, {"D": (uv1, ""), "AO": (g.scalar("DepthOcclusion", 0.55, -700, 850), "")},
                     -450, 820, "GarlandDepth")
    g.out(ao, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    g.out(tex, unreal.MaterialProperty.MP_OPACITY_MASK, "A")
    return finish(mat)


def build_banner_master(path, fabric, fabric_normal, mask):
    """The games-day banners and arch hangings lettered S P Q R (blender/festive.py lettered(); the mask:
    tools/banner_texture.py, R the gold, G a dark edge round it, B the thread's highlight). UV0 lays the design on
    the cloth, UV1 is metres across and along it, for the wool's weave (the stone sets' Fabric061 at TileSize
    metres). The wool takes its dye from Wool, as the plain cloths' M_Stone instances do (albedo x tint x
    brightness); the gold is embroidered thread, a little metallic and smoother, its weave flatter."""
    mat = fresh_material(path)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = Graph(mat)
    uv0 = g.expr(unreal.MaterialExpressionTextureCoordinate, -1600, 0)
    uv1 = g.expr(unreal.MaterialExpressionTextureCoordinate, -1600, 300, coordinate_index=1)
    weave = g.op(unreal.MaterialExpressionDivide, uv1, g.scalar("TileSize", 0.12, -1600, 400), -1400, 320)
    m = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1200, 0, parameter_name="Mask", texture=mask,
               sampler_type=ST.SAMPLERTYPE_LINEAR_COLOR)
    g.connect(uv0, "", m, "UVs")
    f = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1200, 300, parameter_name="Fabric", texture=fabric,
               sampler_type=ST.SAMPLERTYPE_COLOR)
    g.connect(weave, "", f, "UVs")
    fn = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1200, 600, parameter_name="FabricNormal", texture=fabric_normal,
                sampler_type=ST.SAMPLERTYPE_NORMAL)
    g.connect(weave, "", fn, "UVs")
    col = custom_node(g, """
float gold = M.r;
float3 wool = F * Wool * Bright * (1.0 - EdgeShade * M.g);
float lum = dot(F, float3(0.3, 0.59, 0.11));
float3 thread = Gold * (0.70 + 0.6 * lum) * (1.0 + 0.35 * M.b);
return lerp(wool, thread, gold);""", F3,
                      {"M": (m, "RGB"), "F": (f, "RGB"), "Wool": (g.vector("Wool", (0.62, 0.06, 0.05), -1600, 700), ""),
                       "Gold": (g.vector("Gold", (0.95, 0.66, 0.24), -1600, 800), ""), "Bright": (g.scalar("Brightness", 0.9, -1600, 900), ""),
                       "EdgeShade": (g.scalar("EdgeShade", 0.55, -1600, 1000), "")}, -800, 0, "BannerColour")
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(g.mul(m, g.scalar("GoldMetallic", 0.7, -800, 250), -550, 250, a_out="R"), unreal.MaterialProperty.MP_METALLIC)
    g.out(g.lerp(g.scalar("Roughness", 0.88, -800, 350), g.scalar("GoldRoughness", 0.42, -800, 420), m, -550, 350, alpha_out="R"),
          unreal.MaterialProperty.MP_ROUGHNESS)
    nrm = custom_node(g, """
float s = lerp(Strength, Strength * 0.4, M.r);
return normalize(float3(N.xy * s, N.z));""", F3,
                      {"N": (fn, "RGB"), "M": (m, "RGB"), "Strength": (g.scalar("NormalStrength", 0.6, -1600, 1100), "")}, -800, 600, "BannerNormal")
    g.out(nrm, unreal.MaterialProperty.MP_NORMAL)
    return finish(mat)


# --------------------------------------------------------------------------
# The gladiators' ghost skin (AGhostGladiator; tried in the GhostMH test project, its variant C)
#
# M_GhostSkin: translucent, lit by the translucency volume (soft, no shadows), a faint body and a Fresnel rim, its
# density drifting with a slowly rising noise, softened where it meets the sand (depth fade) and thinning towards
# the feet as the arena's mist does. Only the surface nearest the camera of each figure is drawn: every part of a
# figure writes custom depth with the figure's stencil (index + 1, r.CustomDepth=3), and a pixel behind its own
# figure's nearest surface is dropped, so arms, shield and helmet do not pile up layer on layer. The kit uses the
# same material with Kit = 1 (a cooler, brighter colour) and a denser body (set per instance by the arena).

GHOST_SKIN_HLSL = r"""
struct FGN
{
	float Hash(float3 p) { p = frac(p * 0.3183099 + 0.1); p *= 17.0; return frac(p.x * p.y * p.z * (p.x + p.y + p.z)); }
	float Noise(float3 x)
	{
		float3 i = floor(x); float3 f = frac(x); f = f * f * (3.0 - 2.0 * f);
		float a = lerp(lerp(Hash(i), Hash(i + float3(1, 0, 0)), f.x), lerp(Hash(i + float3(0, 1, 0)), Hash(i + float3(1, 1, 0)), f.x), f.y);
		float b = lerp(lerp(Hash(i + float3(0, 0, 1)), Hash(i + float3(1, 0, 1)), f.x), lerp(Hash(i + float3(0, 1, 1)), Hash(i + float3(1, 1, 1)), f.x), f.y);
		return lerp(a, b, f.z);
	}
	float Fbm(float3 x) { return 0.62 * Noise(x) + 0.38 * Noise(x * 2.17 + 11.3); }
};
FGN Fn;
float3 n = normalize(N);
float3 v = normalize(V);
float F = pow(1.0 - saturate(abs(dot(n, v))), RimPower);
float nz = Fn.Fbm(P * NoiseScale + float3(0.0, 0.0, -Secs * 0.25));
float wide = Fn.Fbm(P * (NoiseScale * 0.35) + float3(Secs * 0.03, 0.0, -Secs * 0.08));
float m = lerp(1.0 - NoiseAmp, 1.0 + NoiseAmp, 0.6 * nz + 0.4 * wide);
float a = saturate((Body + Rim * F) * m);
a *= lerp(FeetLow, 1.0, saturate(P.z / 70.0));
float front = 1.0;
if (FrontOnly > 0.5 && abs(Sten - (Id + 1.0)) < 0.5 && PixD > CustD + 1.5)
{
	front = 0.0;
}
return float4(a * front, F, m, front);
"""


def _ghost_inputs(g, custom, scene=True):
    names = ("N", "V", "P", "Secs", "Body", "Rim", "RimPower", "NoiseScale", "NoiseAmp", "FeetLow", "FrontOnly",
             "Sten", "Id", "PixD", "CustD")
    ins = []
    for n in names:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    custom.set_editor_property("inputs", ins)
    g.connect(g.expr(unreal.MaterialExpressionPixelNormalWS, -900, -400), "", custom, "N")
    g.connect(g.expr(unreal.MaterialExpressionCameraVectorWS, -900, -340), "", custom, "V")
    rel = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1100, -280),
               g.expr(unreal.MaterialExpressionObjectPositionWS, -1100, -220), -900, -260)
    g.connect(rel, "", custom, "P")
    g.connect(g.expr(unreal.MaterialExpressionTime, -900, -180), "", custom, "Secs")
    y = -120
    for name, v in (("Body", 0.26), ("Rim", 0.7), ("RimPower", 1.8), ("NoiseScale", 0.06), ("NoiseAmp", 0.45),
                    ("FeetLow", 0.55), ("FrontOnly", 1.0)):
        g.connect(g.scalar(name, v, -900, y), "", custom, name)
        y += 60
    if scene:
        st = g.expr(unreal.MaterialExpressionSceneTexture, -900, y, scene_texture_id=unreal.SceneTextureId.PPI_CUSTOM_STENCIL)
        g.connect(g.mask(st, -700, y, a_out="Color"), "", custom, "Sten")
        cd = g.expr(unreal.MaterialExpressionSceneTexture, -900, y + 80, scene_texture_id=unreal.SceneTextureId.PPI_CUSTOM_DEPTH)
        g.connect(g.mask(cd, -700, y + 80, a_out="Color"), "", custom, "CustD")
    else:
        # opaque materials cannot read custom depth: the depth test does the work
        g.connect(g.const(0.0, -900, y), "", custom, "Sten")
        g.connect(g.const(1.0e9, -900, y + 80), "", custom, "CustD")
    gid = g.expr(unreal.MaterialExpressionScalarParameter, -900, y + 160, parameter_name="GhostId", default_value=0.0)
    gid.set_editor_property("use_custom_primitive_data", True)
    gid.set_editor_property("primitive_data_index", 0)
    g.connect(gid, "", custom, "Id")
    g.connect(g.expr(unreal.MaterialExpressionPixelDepth, -900, y + 220), "", custom, "PixD")


def _ghost_colour(g, custom, x, y):
    """Emissive: the glow, a little in the body and most at the rim, kit a shade cooler and brighter."""
    F = g.mask(custom, x, y, r=False, g=True, a_out="")
    m = g.mask(custom, x, y + 60, r=False, b=True, a_out="")
    k = g.scalar("Kit", 0.0, x, y + 120)
    rimglow = g.add(g.scalar("GlowBody", 0.12, x, y + 180), g.mul(F, g.scalar("GlowRim", 0.6, x, y + 240), x + 200, y + 220), x + 400, y + 200)
    em = g.mul(g.mul(rimglow, m, x + 550, y + 200), g.vector("GhostGlow", (0.032, 0.040, 0.056), x + 550, y + 300), x + 750, y + 250)
    em = g.mul(em, g.add(g.const(1.0, x + 600, y + 400), g.mul(k, g.const(0.4, x + 600, y + 460), x + 750, y + 440), x + 900, y + 420), x + 1050, y + 300)
    col = g.lerp(g.vector("GhostColor", (0.20, 0.25, 0.34), x + 750, y - 100), g.vector("KitColor", (0.24, 0.29, 0.38), x + 750, y - 20), k, x + 950, y - 60)
    return em, col


def build_ghost_skin(path):
    mat = fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_DIRECTIONAL)
    mat.set_editor_property("two_sided", False)
    for prop, v in (("used_with_skeletal_mesh", True), ("used_with_static_lighting", False)):
        try:
            mat.set_editor_property(prop, v)
        except Exception as e:
            log("prop %s: %s" % (prop, e))
    g = Graph(mat)
    custom = g.expr(unreal.MaterialExpressionCustom, -500, 0, code=GHOST_SKIN_HLSL,
                    output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT4, description="GhostSkin")
    _ghost_inputs(g, custom)
    a = g.mask(custom, -200, 0)
    fade = g.expr(unreal.MaterialExpressionDepthFade, 0, 100)
    g.connect(a, "", fade, "Opacity")
    g.connect(g.scalar("FadeDist", 12.0, -200, 160), "", fade, "FadeDistance")
    g.out(fade, unreal.MaterialProperty.MP_OPACITY)
    em, col = _ghost_colour(g, custom, -200, 300)
    g.out(em, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    g.out(col, unreal.MaterialProperty.MP_BASE_COLOR)
    return finish(mat)

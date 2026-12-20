"""The Meta Sudans's materials (blender/meta_sudans.py makes the meshes and says what their UVs carry).

    MetaMarble   the stone master with a layer over it (M_FountainStone): where UV1.y >= 0 a film of water runs
                 down, metres from the finial's seat; elsewhere the stains and the damp of the water nearby
    MetaWater    the pool (M_FountainWater): an opaque surface that draws what lies under it, the floor 1.4 m
                 down and the walls, bent by the surface as water bends it, so nothing has to be drawn through
                 anything; rings spread from where the falls land, foam there
    MetaFall     all the water in the air (M_FountainFall), masked: the falls from the cornice as threads and a
                 broken veil between them, the pattern moving with the water as it gathers speed; mist where
                 they land; the spills from the finial's spouts
    MetaBronze   dark weathered bronze for the overflow grilles (an instance of the stone master)

All three take their patterns from one noise picture, assets/textures/Fountain/FountainFlow.png
(tools/fountain_texture.py). Nothing is translucent: the cost is that of three more opaque materials.
"""
import json
import os

import unreal

import sys
# the material library is shared with the Pantheon (shared/ue/scripts/material_lib.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "ue", "scripts"))
import material_lib as ml  # noqa: E402

assets, mel, tools = ml.assets, ml.mel, ml.tools
MP = unreal.MaterialProperty

# what blender/meta_sudans.py writes beside the noise picture when it builds the fountain (MetaSudans.json): the
# falls' number, where they land (metres from the axis) and after how long, the pool's depth, the metres of wet
# surface from the finial's seat to the cone's foot (below it the water gathers on the cornice)
FACTS = dict(threads=64, impact=5.25, fall_time=0.92, fall_height=4.19, depth=1.4, cone_end=13.2)

FILM = """
float3 col = Base; float rough = Rough;
float3 vn = normalize(VN);
float th = UV1.x, y1 = UV1.y;
Tilt = float3(0.0, 0.0, 0.0);
float2 dtx = float2(ddx(th), ddy(th)), dsx = float2(ddx(y1), ddy(y1));
if (abs(dtx.x) + abs(dtx.y) > 0.3) dtx = float2(0.0, 0.0);
if (y1 >= 0.0)
{
    float s = y1;
    // as the cone widens the water runs in more lanes, each about as wide as the last: two sets, one fading into the next
    float rr = 0.5 + 0.24 * min(s, CONE);
    float lv = log2(rr * 3.1);
    float l0 = floor(lv), fr = lv - l0; fr = fr * fr * (3.0 - 2.0 * fr);
    float n0 = exp2(l0), n1 = n0 * 2.0;
    // what stays where it is (lanes, stains) is laid by the metres down the surface; what moves, by how long the
    // water has been on its way: it gathers speed, 2.5 times as fast at the cone's foot as under the seat, and the
    // waves draw apart as they go
    float sp = log(1.0 + 0.12 * s) / 0.12, dsp = 1.0 / (1.0 + 0.12 * s);
    #define FLOW(n, off, len) Texture2DSampleGrad(F, FSampler, float2(th * (n) + (off), s / (len)), float2(dtx.x * (n), dsx.x / (len)), float2(dtx.y * (n), dsx.y / (len)))
    #define RUN(n, off, len, speed) Texture2DSampleGrad(F, FSampler, float2(th * (n) + (off), sp / (len) - T * (speed)), float2(dtx.x * (n), dsx.x * dsp / (len)), float2(dtx.y * (n), dsx.y * dsp / (len)))
    // rivulets keep to their paths and wander sideways as they go down (wd), two sets of unlike width each its
    // own way, so lanes run together and part again
    float wd = (FLOW(3.0, 0.9, 3.1).a - 0.5) * 0.16;
    float la = lerp(FLOW(n0, 0.37 * l0 + wd, 2.6).r, FLOW(n1, 0.37 * (l0 + 1.0) + wd, 2.6).r, fr) * 0.6
        + lerp(FLOW(n0 * 0.5, 0.71 * l0 - wd, 6.5).r, FLOW(n0, 0.71 * (l0 + 1.0) - wd, 6.5).r, fr) * 0.4;
    // roll waves: two trains of different length and speed, so they never fall into step, and long surges
    float3 w1 = lerp(RUN(n0 * 2.0, 0.11, 1.0, 0.75).gba, RUN(n1 * 2.0, 0.11, 1.0, 0.75).gba, fr);
    float3 w2 = lerp(RUN(n0 * 3.0, 0.53, 0.55, 1.25).gba, RUN(n1 * 3.0, 0.53, 0.55, 1.25).gba, fr);
    float3 w3 = lerp(RUN(n0, 0.29, 6.0, 0.16).gba, RUN(n1, 0.29, 6.0, 0.16).gba, fr);
    float thin = saturate((s - 0.9) / (CONE - 0.9));        // the film thins and breaks on the way down
    float gather = smoothstep(CONE, CONE + 0.4, s);         // and gathers on the cornice
    float wv = 0.6 * w1.x + 0.4 * w2.x;
    float cov = saturate((la + 0.30 * (wv - 0.5) + 0.20 * (w3.x - 0.5) - lerp(-0.25, 0.40, thin) + 0.45 * gather) * 3.5);
    // the water's surface: the waves' slopes down the flow, and at a rivulet's edge its rounded shoulder, which
    // is what catches the light
    float slope = ((w1.y - 0.5) * 0.55 + (w2.y - 0.5) * 0.45 + (w3.y - 0.5) * 0.35) * (0.35 + 0.65 * cov);
    float2 dc = float2(ddx(cov), ddy(cov));
    float across = (dc.x * dtx.x + dc.y * dtx.y) / max(dtx.x * dtx.x + dtx.y * dtx.y, 1e-10) / (6.2832 * rr);     // per metre round
    float3 tng = normalize(cross(float3(0.0, 0.0, 1.0), vn) + float3(1e-4, 0.0, 0.0));
    Tilt = cross(tng, vn) * slope * Ripple - tng * clamp(across * 0.012, -0.45, 0.45) * Edge;
    // lime where the water has run for years, most below the top; algae lower down, where it is slow
    float st = FLOW(6.0, 0.0, 9.0).r, st2 = FLOW(15.0, 0.4, 4.0).r;
    float patch = smoothstep(0.30, 0.62, FLOW(0.25, 0.2, 16.0).a);             // in patches some metres wide, not a comb
    float lime = smoothstep(0.55, 0.80, st) * (0.30 + 0.70 * exp(-s / 3.5)) * (0.35 + 0.65 * patch) * Stain;
    float alg = smoothstep(0.50, 0.75, 1.0 - st2) * (0.20 + 0.55 * thin) * (1.0 - 0.7 * patch) * Stain;
    col = lerp(col, float3(0.66, 0.63, 0.55), lime * 0.55);
    col = lerp(col, col * float3(0.62, 0.70, 0.46), alg * 0.50);
    // wet all over: darker, deeper in colour, and glossy; under the running water a little darker still, and its
    // waves show as light moving in the gloss, hardly as shade
    col = pow(col, 1.25) * lerp(0.62, 0.54, cov) * (1.0 + (0.05 * (wv - 0.5) - 0.07 * (w3.x - 0.5)) * cov);
    rough = lerp(lerp(0.22, 0.45, lime), 0.07 + 0.09 * (1.0 - wv), cov);
    #undef RUN
    #undef FLOW
}
else
{
    float dry = -y1 - 1.0;
    float nearw = exp(-dry * 1.1);
    #define FLOW(n, off, len) Texture2DSampleGrad(F, FSampler, float2(th * (n) + (off), dry * (len)), float2(dtx.x * (n), -dsx.x * (len)), float2(dtx.y * (n), -dsx.y * (len)))
    float st = FLOW(14.0, 0.0, 0.22).r;
    float st2 = FLOW(31.0, 0.4, 0.40).r;
    float run = smoothstep(0.50, 0.78, st + 0.25 * nearw) * nearw * Stain;
    float lime = run * smoothstep(0.35, 0.60, st2), alg = run - lime;
    col = lerp(col, float3(0.70, 0.67, 0.60), lime * 0.50);
    col = lerp(col, col * float3(0.50, 0.62, 0.36), alg * 0.65);
    float wetline = exp(-dry * 4.0);                        // damp just above the water
    col *= 1.0 - 0.40 * wetline;
    rough = lerp(rough, 0.22, wetline);
}
#undef FLOW
return float4(saturate(col), saturate(rough));
"""

FILM_NORMAL = "float3 n = normalize(N); return normalize(n + Tilt - dot(Tilt, n) * n);"

WATER = """
float2 p = UV0;                                              // metres from the axis: Blender's x and y
float rin = UV1.x, rout = UV1.y;
float3 vb = -float3(CV.x, -CV.y, CV.z);                      // from the eye to here, in those axes
float px = length(fwidth(p));
// the eye, in the same axes and from the axis; its height over the water
float2 eye = float2(CP.x, -CP.y) / 100.0 - (float2(WP.x, -WP.y) / 100.0 - p);
float he = max((CP.z - WP.z) / 100.0, 0.05);
float mirror = 0.0;
// rings from where the falls land: the seven nearest, each fading with distance
float ang = atan2(p.y, p.x);
float bi = floor(ang / 6.2831853 * NT);
float2 g = float2(0.0, 0.0);
float foam = 0.0;
float fine = saturate(1.3 - px * KW / 2.0);                  // rings finer than a pixel would glitter
[unroll] for (int k = -3; k <= 3; k++)
{
    float i = bi + k;
    i -= NT * floor(i / NT);
    float a = 6.2831853 * (i + 0.3 * sin(7.0 * i + 1.3)) / NT;
    float fl = 0.55 + 0.45 * sin(2.4 * i + 0.7);
    float2 dv = p - RI * float2(cos(a), sin(a));
    float dist = length(dv) + 1e-3;
    float amp = fl * exp(-dist / 1.5) / sqrt(dist + 0.12);
    g += amp * cos(dist * KW - T * 19.0 + i * 2.3) * dv / dist;
    foam += fl * exp(-dist * dist / 0.010) * (0.6 + 0.4 * sin(T * (5.0 + 3.0 * fl) + i * 1.7));
    // the fall itself, mirrored: a streak from where it lands towards the eye (the falls are not in the ray-traced
    // scene, so the pool's real reflections do not have them)
    float2 ec = eye - RI * float2(cos(a), sin(a));
    float ed = max(length(ec), 0.1);
    float al = dot(dv, ec) / ed, ac = abs(dv.x * ec.y - dv.y * ec.x) / ed;
    float zr = al * he / max(ed - al, 0.05);                 // how high up the fall the point mirrored here is
    mirror += fl * step(0.0, al) * step(zr, FALLH) * exp(-ac * ac / (0.0012 + 0.0015 * al)) * (0.55 + 0.45 * sin(zr * 7.0 + T * 11.0 + i * 1.9));
}
g *= 0.075 * fine;
// a slow swell out from the falls' ring and back from the walls, and a light chop everywhere
float sw = sin((length(p) - RI) * 7.0 - T * 2.6) * 0.012 + sin((rout - length(p)) * 5.3 - T * 2.1 + 1.0) * 0.008;
g += sw * p / max(length(p), 0.1);
float2 c1 = Texture2DSample(F, FSampler, p / 6.1 + T * float2(0.011, 0.007)).bg;
float2 c2 = Texture2DSample(F, FSampler, p.yx / 4.3 - T * float2(0.009, 0.012)).bg;
g += float2(c2.x - 0.5, c1.x - 0.5) * 0.11 * Chop;
float3 nb = normalize(float3(-g, 1.0));
// what lies under the surface: the floor DEPTH down, the parapet's wall, the plinth's
float3 d = refract(vb, nb, 0.75);
d.z = min(d.z, -0.05);
float tf = DEPTH / -d.z;
// under the parapet the floor steps up to a bench: the pool is not one even depth
float dep = DEPTH * (1.0 - 0.55 * smoothstep(rout - 1.15, rout - 0.90, length(p + d.xy * tf)));
tf = dep / -d.z;
#define LOD(size) max(0.0, log2(px * 1024.0 / (size)))       // the noise picture's level for a lookup `size` metres across
float qa = max(dot(d.xy, d.xy), 1e-6), qb = dot(p, d.xy);
float to = (-qb + sqrt(max(qb * qb - qa * (dot(p, p) - rout * rout), 0.0))) / qa;
float di = qb * qb - qa * (dot(p, p) - rin * rin);
float ti = di > 0.0 && qb < 0.0 ? (-qb - sqrt(di)) / qa : 1e6;
float t = min(tf, min(to, ti));
float2 hit = p + d.xy * t;
float deep = -d.z * t;
float3 under;
if (t == tf)
{
    // slabs laid in rings, a few lifted a shade; silt in the joints and drifted against the wall
    float hr = length(hit), ha = atan2(hit.y, hit.x);
    float ring = floor(hr / 0.92);
    float per = floor(6.2831853 * (ring + 0.5) * 0.92 / 1.25);
    float cell = floor(ha / 6.2831853 * per + ring * 0.37);
    float2 q = float2(frac(hr / 0.92), frac(ha / 6.2831853 * per + ring * 0.37));
    float jd = min(min(q.x, 1.0 - q.x) * 0.92, min(q.y, 1.0 - q.y) * 1.25);
    float jw = max(0.012, px * 0.7);
    float joint = (1.0 - smoothstep(0.0, jw, jd)) * saturate(0.03 / max(px, 1e-4));
    float rnd = frac(sin(dot(float2(ring, cell), float2(127.1, 311.7))) * 43758.5453);
    float silt = Texture2DSampleLevel(F, FSampler, hit / 6.5, LOD(6.5)).a;
    under = float3(0.64, 0.58, 0.48) * (0.88 + 0.20 * rnd) * lerp(1.0, 0.40, joint);
    under = lerp(under, float3(0.27, 0.29, 0.17), saturate(silt * 2.0 - 0.80 + 0.35 * smoothstep(rin + 1.6, rin + 0.3, hr)) * 0.50);
    under *= lerp(0.72, 1.0, smoothstep(rin + 0.2, rin + 1.8, hr));              // the cornice's shade and the falls' churn by the plinth
    // light gathered by the surface's ripples
    float ca = Texture2DSampleLevel(F, FSampler, hit / 0.83 + T * float2(0.031, 0.017), LOD(0.83)).a
        * Texture2DSampleLevel(F, FSampler, hit.yx / 0.67 - T * float2(0.023, 0.029), LOD(0.67)).a;
    under *= 0.90 + 1.1 * saturate(ca * 4.0 - 0.75) * Caustic;
}
else
{
    under = float3(0.55, 0.53, 0.44) * lerp(0.62, 0.30, saturate(deep / DEPTH));        // marble going green down the wall
}
float3 col = under * exp(-t * float3(0.36, 0.09, 0.14)) + float3(0.009, 0.032, 0.024) * (1.0 - exp(-t * 0.5));
float cosv = saturate(dot(nb, -vb));
col *= 1.0 - (0.02 + 0.98 * pow(1.0 - cosv, 5.0));           // what the surface throws back does not come through
float fn = Texture2DSample(F, FSampler, p / 0.61 + T * float2(0.07, 0.23)).a * Texture2DSample(F, FSampler, p.yx / 0.43 - T * float2(0.19, 0.05)).a;
foam = saturate(foam * fn * 5.0 - 0.30) * Foam;                // broken white where a fall lands, never a disc
col = lerp(col, float3(0.74, 0.79, 0.79), foam * 0.8);
col = lerp(col, float3(0.74, 0.80, 0.83), saturate(mirror) * 0.32);
// ripples too small to draw at this distance still scatter what the surface mirrors
float rgh = saturate(Rough + 0.30 * saturate(px * 9.0));
#undef LOD
"""
WATER_COLOUR = WATER + "return float4(saturate(col), lerp(rgh, 0.55, foam));"
WATER_NORMAL = WATER + "return float3(nb.x, -nb.y, nb.z);"

FALL = """
float kind = UV1.y;
float t0 = T - UV0.y;                                        // when this water left the edge
float fwx = fwidth(UV0.x);
float3 dark = float3(0.42, 0.50, 0.55), bright = float3(0.97, 0.98, 0.99);
float3 col = bright; float alpha = 0.0;
#define NOISE(u, v) Texture2DSampleLevel(F, FSampler, float2(u, v), 0.0)
if (kind > 2.5)
{
    // mist where the falls land: low, drifting up and thinning
    float u = UV0.x, h = UV0.y;
    float n1 = NOISE(u * 0.21 + T * 0.02, h * 0.35 - T * 0.45).a, n2 = NOISE(u * 0.07 - T * 0.013, h * 0.20 - T * 0.22 + 0.4).a;
    alpha = saturate(n1 * n2 * 3.4 - 0.32) * pow(1.0 - h, 1.3) * smoothstep(0.0, 0.10, h) * 0.55 * Mist;
    col = float3(0.84, 0.88, 0.90);
}
else if (kind > 1.5)
{
    // the veil: streams hanging side by side from the edge, full in places and gaping in others, tearing into
    // drops as they fall
    float u = UV0.x, t = UV0.y;
    float brk = smoothstep(0.05, 0.75, t / FallTime);
    float lane = NOISE(u * 0.31, 0.37 + t0 * 0.06).r;
    float broad = NOISE(u * 0.043 + 0.5, t0 * 0.021).r;
    float strand = NOISE(u * 1.07 + 0.2, 0.61 + t0 * 0.11).r;        // each stream is a bundle of thinner ones
    float fine = Texture2DSampleLevel(F, FSampler, float2(u * 0.9 + 0.3, t0 * 1.6), max(0.0, log2(fwx * 0.9 * 1024.0))).a;
    float v = (lane - 0.5) * 1.2 + (broad - 0.5) * 1.7 + (strand - 0.5) * 0.9 - 0.02 + (fine - 0.5) * lerp(0.3, 1.7, brk) - 0.30 * brk;
    alpha = saturate(v * 6.0) * smoothstep(0.0, 0.04, t) * Veil;
    col = lerp(dark, bright, smoothstep(0.02, 0.22, v * 2.5));       // a thin dark rim where the water's edge bends the light
}
else
{
    float x = UV0.x * 2.0 - 1.0, t = UV0.y;
    float id = floor(UV1.x), fl = kind;
    float rnd = frac(sin(id * 12.9898) * 43758.5453);
    float2 q = float2(rnd * 7.3 + id * 0.137, t0 * 0.9 + rnd * 5.0);
    float lane = NOISE(q.x, q.y * 0.35).r;                           // slowly: how much comes
    float fine = NOISE(q.x * 3.0 + 0.3, q.y * 1.7).a;                // quickly: the drops
    float sway = NOISE(q.x + 0.5, q.y * 0.6).a - 0.5;
    float amount = fl * (0.55 + 0.9 * (lane - 0.5));
    // an unbroken thread under the edge; lower down it necks and breaks into drops
    float brk = smoothstep(0.08, 0.60, t / FallTime);
    float body = saturate((amount + (fine - 0.5) * lerp(0.4, 2.6, brk) - lerp(0.0, 0.42, brk)) * 4.0);
    float cx = sway * 0.7 * (0.2 + t);
    float w = lerp(0.30, 0.36, brk) * (0.55 + 0.7 * amount);         // 2 to 5 cm of water, spreading as it breaks
    float we = max(w, fwx * 1.8);                                    // never thinner than a pixel: fainter instead
    float prof = saturate(1.0 - abs(x - cx) / we);
    alpha = body * smoothstep(0.0, 0.5, prof) * sqrt(saturate(w / we)) * smoothstep(0.0, 0.03, t);
    col = lerp(dark, bright, smoothstep(0.30, 0.75, prof) * body);
}
#undef NOISE
return float4(col, alpha * Opacity);
"""


def _instance(name, master):
    path = "/Game/Materials/MI_" + name
    mi = unreal.load_asset(path) if assets.does_asset_exist(path) else tools.create_asset(
        "MI_" + name, "/Game/Materials", unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.clear_all_material_instance_parameters(mi)
    mel.set_material_instance_parent(mi, master)
    return mi


def _outputs(node, outputs):
    """Further outputs of a Custom node, each a variable its code assigns: name -> type."""
    rows = []
    for name, kind in outputs.items():
        o = unreal.CustomOutput()
        o.set_editor_property("output_name", name)
        o.set_editor_property("output_type", kind)
        rows.append(o)
    node.set_editor_property("additional_outputs", rows)


def build_stone(path, flow):
    """The stone master's own graph (so the fountain's marble is the marble of the arches, joints, veins and
    weather), and between it and the outputs the water's layer."""
    mat = ml.build_stone_master(path, ashlar=True)
    g = ml.Graph(mat)
    was = {p: (mel.get_material_property_input_node(mat, p), mel.get_material_property_input_node_output_name(mat, p))
           for p in (MP.MP_BASE_COLOR, MP.MP_ROUGHNESS, MP.MP_NORMAL)}
    ins = {"Base": was[MP.MP_BASE_COLOR], "Rough": was[MP.MP_ROUGHNESS],
           "VN": (g.expr(unreal.MaterialExpressionVertexNormalWS, 5600, 500), ""),
           "UV1": (g.expr(unreal.MaterialExpressionTextureCoordinate, 5600, 600, coordinate_index=1), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, 5600, 700), ""),
           "F": (ml.tex_param(g, "Flow", flow, ml.ST.SAMPLERTYPE_LINEAR_COLOR, 5600, 800), ""),
           "Ripple": (g.scalar("FilmRipple", 1.3, 5600, 900), ""), "Stain": (g.scalar("FountainStain", 0.6, 5600, 1000), ""),
           "Edge": (g.scalar("FilmEdge", 1.0, 5600, 1050), ""),
           "CONE": (g.const(FACTS["cone_end"], 5600, 1100), "")}
    film = ml.custom_node(g, FILM, ml.F4, ins, 6000, 300, "FountainFilm")
    _outputs(film, {"Tilt": ml.F3})
    g.out(g.mask(film, 6400, 300, r=True, g=True, b=True), MP.MP_BASE_COLOR)
    g.out(ml._alpha(g, film, 6400, 420), MP.MP_ROUGHNESS)
    nrm = ml.custom_node(g, FILM_NORMAL, ml.F3, {"N": was[MP.MP_NORMAL], "Tilt": (film, "Tilt")}, 6400, 600, "FountainFilmNormal")
    g.out(nrm, MP.MP_NORMAL)
    return ml.finish(mat)


def build_water(path, flow):
    mat = ml.fresh_material(path)
    mat.set_editor_property("tangent_space_normal", False)
    g = ml.Graph(mat)
    ins = {"UV0": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 0, coordinate_index=0), ""),
           "UV1": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 100, coordinate_index=1), ""),
           "CV": (g.expr(unreal.MaterialExpressionCameraVectorWS, -1400, 200), ""),
           "CP": (g.expr(unreal.MaterialExpressionCameraPositionWS, -1400, 240), ""),
           "WP": (g.expr(unreal.MaterialExpressionWorldPosition, -1400, 280), ""),
           "FALLH": (g.const(FACTS["fall_height"], -1400, 680), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1400, 300), ""),
           "F": (ml.tex_param(g, "Flow", flow, ml.ST.SAMPLERTYPE_LINEAR_COLOR, -1400, 400), ""),
           "NT": (g.const(float(FACTS["threads"]), -1400, 500), ""), "RI": (g.const(FACTS["impact"], -1400, 560), ""),
           "DEPTH": (g.const(FACTS["depth"], -1400, 620), "")}
    for i, (name, param, v) in enumerate((("KW", "RingWaveNumber", 36.0), ("Chop", "Chop", 1.0), ("Caustic", "Caustics", 0.18),
                                          ("Foam", "Foam", 1.0), ("Rough", "Roughness", 0.10))):
        ins[name] = (g.scalar(param, v, -1700, 100 * i), "")
    col = ml.custom_node(g, WATER_COLOUR, ml.F4, ins, -800, 0, "PoolColour")
    g.out(g.mask(col, -500, 0, r=True, g=True, b=True), MP.MP_BASE_COLOR)
    g.out(ml._alpha(g, col, -500, 120), MP.MP_ROUGHNESS)
    g.out(ml.custom_node(g, WATER_NORMAL, ml.F3, ins, -800, 500, "PoolNormal"), MP.MP_NORMAL)
    g.out(g.const(0.255, -500, 240), MP.MP_SPECULAR)             # water: 2% thrown back at a square look
    return ml.finish(mat)


def build_fall(path, flow):
    mat = ml.fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("opacity_mask_clip_value", 0.3333)
    for k, v in (("dither_opacity_mask", True), ("cast_ray_traced_shadows", False)):      # soft edges; no shadows of threads
        try:
            mat.set_editor_property(k, v)
        except Exception as e:
            ml.log("fountain: %s not set (%s)" % (k, e))
    mat.set_editor_property("tangent_space_normal", False)
    g = ml.Graph(mat)
    ins = {"UV0": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 0, coordinate_index=0), ""),
           "UV1": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1400, 100, coordinate_index=1), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1400, 200), ""),
           "F": (ml.tex_param(g, "Flow", flow, ml.ST.SAMPLERTYPE_LINEAR_COLOR, -1400, 300), ""),
           "FallTime": (g.const(FACTS["fall_time"], -1400, 400), ""), "Opacity": (g.scalar("Opacity", 1.0, -1400, 500), ""),
           "Veil": (g.scalar("Veil", 1.0, -1400, 600), ""), "Mist": (g.scalar("Mist", 1.0, -1400, 700), "")}
    col = ml.custom_node(g, FALL, ml.F4, ins, -800, 0, "FallColour")
    g.out(g.mask(col, -500, 0, r=True, g=True, b=True), MP.MP_BASE_COLOR)
    g.out(ml._alpha(g, col, -500, 120), MP.MP_OPACITY_MASK)
    g.out(g.scalar("Roughness", 0.10, -500, 240), MP.MP_ROUGHNESS)
    g.out(g.scalar("Specular", 1.0, -500, 320), MP.MP_SPECULAR)
    # lit as round drops are, which catch the whole sky: a normal that looks up and towards the eye. The strips'
    # own sides would go dark edge-on, and water darker than the shaded marble behind it reads as wire
    cv = g.expr(unreal.MaterialExpressionCameraVectorWS, -800, 400)
    up = g.expr(unreal.MaterialExpressionConstant3Vector, -800, 500, constant=unreal.LinearColor(0.0, 0.0, 2.2, 1.0))
    g.out(g.unary(unreal.MaterialExpressionNormalize, g.add(cv, up, -600, 440), -450, 440), MP.MP_NORMAL)
    return ml.finish(mat)


def prepare(part, mesh):
    """Settings of the fountain's own meshes (build_scene.state_map calls this for each of them). The falls stay
    out of the ray-traced scene: there their strips count as solid, and stood as dark bars in the pool's reflection."""
    if part == "MetaSudansFall":
        try:
            mesh.set_editor_property("support_ray_tracing", False)
        except Exception as e:
            ml.log("fountain: support_ray_tracing not set on %s (%s)" % (part, e))


def materials(root, import_files, marble, veins):
    """The fountain's three materials by the names its meshes carry in the manifest. marble, veins: build_scene's
    rows for "Marble", so the fountain's stone is the same one."""
    folder = os.path.join(root, "assets", "textures", "Fountain")
    if os.path.exists(os.path.join(folder, "MetaSudans.json")):
        FACTS.update({k: v for k, v in json.load(open(os.path.join(folder, "MetaSudans.json"))).items() if k in FACTS})
    file = os.path.join(folder, "FountainFlow.png")
    flow = import_files([file], "/Game/Textures/Fountain", texture=True)["FountainFlow"]
    for k, v in (("srgb", False), ("compression_settings", unreal.TextureCompressionSettings.TC_BC7)):
        flow.set_editor_property(k, v)
    assets.save_loaded_asset(flow)
    stone = build_stone("/Game/Materials/M_FountainStone", flow)
    tex, tint, bright, tile, rough, relief, _ = marble
    mi = _instance("MetaMarble", stone)
    for p, k in (("Albedo", "Color"), ("RoughnessMap", "Roughness"), ("NormalMap", "NormalDX")):
        mel.set_material_instance_texture_parameter_value(mi, p, unreal.load_asset("/Game/Textures/%s_4K-JPG_%s" % (tex, k)))
    mel.set_material_instance_texture_parameter_value(mi, "Flow", flow)
    mel.set_material_instance_vector_parameter_value(mi, "BaseColor", unreal.LinearColor(*tint, 1.0))
    ground, vein, level, contrast, inv, median = veins
    # the fountain's own marble: the same stone with its dark flecks toned down (they read as dirt on a wet cone)
    vein, contrast = "#C6C0B8", 7.0
    for name, hexa in (("GroundColor", ground), ("VeinColor", vein)):
        mel.set_material_instance_vector_parameter_value(mi, name, unreal.LinearColor(*ml.srgb(hexa), 1.0))
    # blocks 1.2 by 0.6 in the meshes' UVs: courses of two Roman feet, blocks about 1.3 m long (estimate)
    for k, v in dict(Brightness=bright, TileSize=tile, Roughness=rough, NormalStrength=relief, JointRadius=8600.0, AshlarMix=.9, AshlarWidth=1.2,
                     AshlarHeight=.6, AshlarLine=.007, AshlarVariation=.14, VeinLevel=level, VeinContrast=contrast, VeinInvert=inv, TexMedian=median,
                     DetailAmount=.35, VeinMix=1.0).items():
        mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
    assets.save_loaded_asset(mi)
    # the overflow grilles: dark weathered bronze (the level's "Bronze" is the bright metal of statues)
    bronze = _instance("MetaBronze", unreal.load_asset("/Game/Materials/M_Stone"))
    for p, k in (("Albedo", "Color"), ("RoughnessMap", "Roughness"), ("NormalMap", "NormalDX")):
        mel.set_material_instance_texture_parameter_value(bronze, p, unreal.load_asset("/Game/Textures/Metal008_4K-JPG_" + k))
    mel.set_material_instance_vector_parameter_value(bronze, "BaseColor", unreal.LinearColor(0.42, 0.36, 0.24, 1.0))
    for k, v in dict(Brightness=.34, TileSize=60.0, Roughness=.62, NormalStrength=.35, JointRadius=8600.0, Metallic=.8).items():
        mel.set_material_instance_scalar_parameter_value(bronze, k, float(v))
    assets.save_loaded_asset(bronze)
    return {"MetaMarble": mi, "MetaBronze": bronze, "MetaWater": build_water("/Game/Materials/M_FountainWater", flow),
            "MetaFall": build_fall("/Game/Materials/M_FountainFall", flow)}

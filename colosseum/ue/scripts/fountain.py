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
float aer = 0.0, foamM = 0.0, envI = 0.0;
float lr = length(p), ls = atan2(p.y, p.x) * RI, ld = lr - RI, ldd = max(ld, 0.0);
// the fine noise, at the level for a tile L metres across (a level from the pixel size, not from derivatives, which jump
// where atan2 wraps); the scales along the line divide its length (2 pi RI), so the pattern closes without a seam
#define N2(u, v, L) (Texture2DSampleLevel(F, FSampler, float2(u, v), max(0.0, log2(px * 1024.0 / (L)))).a - 0.5)
if (Mac > 0.5)
{
    // the desktop app (custom data "Mac", set by AColosseumDesktopWater): its falls are sheets, so the water is struck
    // along the whole landing line, not at the threads' points. ls: metres along that line, ld: metres out from it
    float2 rad = p / max(lr, 0.1), tng = float2(-rad.y, rad.x);
    // waves running out from the line: three trains at deep-water speeds (12, 6 and 25 cm), their crests bent and their
    // strength changing along the line and in time, so they never line up into rings
    float ph = N2(ls * 0.36378, T * 0.05, 2.7) * 7.0, am = N2(ls * 0.24252 + 0.4, T * 0.13, 4.1) + 0.5;
    float fineM = saturate(1.3 - px * 105.0 / 2.0);
    float env = exp(-ldd / 1.1) * smoothstep(-0.03, 0.08, ld);
    // the struck water: 0-1.5 m out the surface is torn up (chop, steeper trains, churn), calming to the trains by 2 m
    envI = exp(-ldd / 0.50) * smoothstep(-0.03, 0.05, ld);
    float sl = 0.03 * am * sin(ldd * 52.0 - T * 22.6 + ph) + 0.02 * fineM * sin(ldd * 105.0 - T * 32.1 + ph * 1.7 + 1.3)
             + 0.025 * (1.0 - am * 0.5) * sin(ldd * 25.0 - T * 15.7 + ph * 0.6 + 2.1);
    g += (rad + tng * ph * 0.04) * sl * env * (1.0 + 2.0 * envI);
    // and over them a choppy, broken surface carried outward (the trains alone read as ruled lines)
    float envC = exp(-ldd / 1.6) * smoothstep(-0.03, 0.08, ld);
    float2 c1 = float2(N2(ls / 0.24252 + 0.11, (ld - T * 0.50) / 0.2425 + T * 0.07, 0.2425), N2(ls / 0.24252 + 0.53, (ld - T * 0.50) / 0.2425 - T * 0.05, 0.2425));
    float2 c2 = float2(N2(ls / 0.089883 + 0.29, (ld - T * 0.62) / 0.0899 + T * 0.3, 0.0899), N2(ls / 0.089883 + 0.71, (ld - T * 0.62) / 0.0899 - T * 0.3, 0.0899));
    g += (c1 * 0.30 + c2 * 0.22 * saturate(1.3 - px * 9.0 / 0.0899 / 2.0)) * envC * (1.0 + 1.5 * envI);
    float2 c3 = float2(N2(ls / 0.035673 + 0.13, (ld - T * 0.70) / 0.0357 + T * 0.9, 0.0357), N2(ls / 0.035673 + 0.47, (ld - T * 0.70) / 0.0357 - T * 0.8, 0.0357));
    g += c3 * 0.45 * envI * saturate(1.3 - px * 9.0 / 0.0357 / 2.0);
    // the churn: the surface boiling where the sheet goes in, fine and fast, carried outward
    float band = exp(-abs(ld) / 0.45);
    float2 b1 = float2(N2(ls / 0.31120, (ld - T * 0.35) / 0.3112, 0.3112), N2(ls / 0.31120 + 0.37, (ld - T * 0.35) / 0.3112 + 0.61, 0.3112));
    float2 b2 = float2(N2(ls / 0.10996 + 0.5, (ld - T * 0.45) / 0.11 + T * 0.4, 0.11), N2(ls / 0.10996 + 0.83, (ld - T * 0.45) / 0.11 - T * 0.4, 0.11));
    g += (b1 * 0.80 + b2 * 0.60 * saturate(1.3 - px * 9.0 / 0.11 / 2.0)) * band;
    // foam: white where the sheet strikes, carried out on the water and breaking into lace as it goes; bubbles under it
    // lighten the water round the line
    float fo1 = N2(ls / 0.45188, (ld - T * 0.22) / 0.45, 0.45), fo2 = N2(ls / 0.16013 + 0.2, (ld - T * 0.27) / 0.16 - T * 0.12, 0.16);
    float fo3 = N2(ls / 0.054979 + 0.7, (ld - T * 0.30) / 0.055 + T * 0.5, 0.055);
    float core = exp(-ld * ld / 0.0050);
    float tail = exp(-ldd / 0.55) * smoothstep(-0.03, 0.05, ld);     // foam carried out 0.5-1 m (fount37)
    // inside the line, between the sheets and the drum, the water churns all the way in: without it the plinth's wall
    // seen through clear water read as a dark trough under the falls
    float inner = exp(min(ld, 0.0) / 0.60) * step(ld, 0.0);
    float cover = saturate(core * 1.15 + tail * 0.8 + inner * 0.95);
    float tex = 0.5 + fo1 * 1.1 + fo2 * 0.6 + fo3 * 0.35 * saturate(1.3 - px * 9.0 / 0.055 / 2.0);
    foamM = saturate((tex - (1.0 - cover) * 0.85 - 0.20) * 2.6) * saturate(cover * 3.0);
    aer = cover * (0.75 + 0.5 * fo1);
}
else
{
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
}
// a slow swell out from the falls' ring and back from the walls, and a light chop everywhere
float sw = sin((length(p) - RI) * 7.0 - T * 2.6) * 0.012 + sin((rout - length(p)) * 5.3 - T * 2.1 + 1.0) * 0.008;
g += sw * p / max(length(p), 0.1);
float2 c1 = Texture2DSample(F, FSampler, p / 6.1 + T * float2(0.011, 0.007)).bg;
float2 c2 = Texture2DSample(F, FSampler, p.yx / 4.3 - T * float2(0.009, 0.012)).bg;
g += float2(c2.x - 0.5, c1.x - 0.5) * 0.11 * Chop;
float3 nb = normalize(float3(-g, 1.0));
if (Mac > 0.5)
{
    // the sheets mirrored, as one curtain: the eye'ls ray thrown back up by the rippled surface meets the ring the sheets
    // stand on (radius RI) at height zr; the sheets' strands run down it (the falls are not in the ray-traced scene)
    float3 rv = reflect(vb, nb);
    float pd = dot(p, rv.xy), qa2 = max(dot(rv.xy, rv.xy), 1e-5);
    float disc = pd * pd - qa2 * (lr * lr - RI * RI);
    if (lr > RI && disc > 0.0 && pd < 0.0)
    {
        float th = (-pd - sqrt(disc)) / qa2;
        float zr = th * rv.z;
        float2 hp = p + rv.xy * th;
        float sh = atan2(hp.y, hp.x) * RI;
        float st = 0.55 + 0.9 * N2(sh / 0.089883, zr * 0.12 - T * 1.1, 0.09) + 0.5 * N2(sh / 0.035018 + 0.3, zr * 0.3 - T * 2.3, 0.035);
        mirror = saturate(st) * smoothstep(0.0, 0.12, zr) * (1.0 - smoothstep(FALLH - 0.35, FALLH, zr)) * step(0.0, th);
    }
}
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
foam = (Mac > 0.5 ? foamM : saturate(foam * fn * 5.0 - 0.30)) * Foam;   // broken white where a fall lands, never a disc
col = lerp(col, float3(0.46, 0.60, 0.58), saturate(aer) * 0.45);           // the bubbles under the foam line (Mac)
col = lerp(col, float3(0.50, 0.62, 0.60), Mac > 0.5 ? saturate(-ld / 0.10) * 0.55 : 0.0);   // milky behind the sheets
col = lerp(col, float3(0.74, 0.79, 0.79), foam * 0.8);
col = lerp(col, float3(0.74, 0.80, 0.83), saturate(mirror) * 0.32 * (1.0 - 0.6 * envI));
// ripples too small to draw at this distance still scatter what the surface mirrors
float rgh = saturate(Rough + 0.30 * saturate(px * 9.0));
#undef LOD
#undef N2
"""
WATER_COLOUR = WATER + "return float4(saturate(col), lerp(saturate(rgh + 0.25 * saturate(aer) * envI), 0.55, foam));"   # bubbles break the mirror

# the struck water's displacement (fount37, desktop only): on the dense ring over the pool (AColosseumDesktopWater
# RingMesh) the surface heaves in the waves running out from the line and the chop over them, 0-1.5 m out, and lies flat
# again by 2 m; cm up, never below the pool's own surface by more than the ring's lift
WATER_WPO = """
float2 p = UV0;
float lr = length(p), ld = lr - RI, ldd = max(ld, 0.0);
if (Mac < 0.5 || ld < -0.25 || ld > 2.2) return float3(0.0, 0.0, 0.0);
float ls = atan2(p.y, p.x) * RI;
float env = exp(-ldd / 0.55) * smoothstep(-0.20, 0.02, ld) * smoothstep(2.1, 1.4, ld);
float am = Texture2DSampleLevel(F, FSampler, float2(ls * 0.06, T * 0.05), 0.0).a;
float h = 0.9 * sin(ldd * 25.0 - T * 15.7 + am * 6.0) + 0.6 * sin(ldd * 52.0 - T * 22.6 + am * 9.0);
float n1 = Texture2DSampleLevel(F, FSampler, float2(ls / 0.30, (ld - T * 0.50) / 0.30), 0.0).a - 0.5;
float n2 = Texture2DSampleLevel(F, FSampler, float2(ls / 0.12 + 0.3, (ld - T * 0.60) / 0.12 + T * 0.3), 0.0).a - 0.5;
return float3(0.0, 0.0, env * (h * 0.8 + n1 * 3.0 + n2 * 1.6 + 1.6));
"""
WATER_NORMAL = WATER + "return float3(nb.x, -nb.y, nb.z);"

FALL = """
float kind = UV1.y;
float t0 = T - UV0.y;                                        // when this water left the edge
float fwx = fwidth(UV0.x);
float3 dark = float3(0.42, 0.50, 0.55), bright = float3(0.97, 0.98, 0.99);
float3 col = bright; float alpha = 0.0;
// the desktop app draws its own falls and veil (AColosseumDesktopWater sets the custom data): only mist and spouts stay
if (Desk > 0.5 && kind < 2.5 && UV1.x < 199.5) return float4(col, 0.0);
// and on the desktop app (custom data 1, "Mac") the dithered mist goes too: its splash system has drops and soft mist
if (Mac > 0.5 && kind > 2.5) return float4(col, 0.0);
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
           "DEPTH": (g.const(FACTS["depth"], -1400, 620), ""),
           # custom primitive data 0, set by AColosseumDesktopWater (desktop app only): the sheets' foam, waves and
           # mirror in place of the threads' rings (fount37)
           "Mac": (g.expr(unreal.MaterialExpressionScalarParameter, -1400, 740, parameter_name="Mac", default_value=0.0,
                          use_custom_primitive_data=True, primitive_data_index=0), "")}
    for i, (name, param, v) in enumerate((("KW", "RingWaveNumber", 36.0), ("Chop", "Chop", 1.0), ("Caustic", "Caustics", 0.18),
                                          ("Foam", "Foam", 1.0), ("Rough", "Roughness", 0.10))):
        ins[name] = (g.scalar(param, v, -1700, 100 * i), "")
    col = ml.custom_node(g, WATER_COLOUR, ml.F4, ins, -800, 0, "PoolColour")
    g.out(g.mask(col, -500, 0, r=True, g=True, b=True), MP.MP_BASE_COLOR)
    g.out(ml._alpha(g, col, -500, 120), MP.MP_ROUGHNESS)
    g.out(ml.custom_node(g, WATER_NORMAL, ml.F3, ins, -800, 500, "PoolNormal"), MP.MP_NORMAL)
    wpo = {k: ins[k] for k in ("UV0", "T", "F", "RI", "Mac")}
    g.out(ml.custom_node(g, WATER_WPO, ml.F3, wpo, -800, 800, "PoolHeave"), MP.MP_WORLD_POSITION_OFFSET)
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
           "Veil": (g.scalar("Veil", 1.0, -1400, 600), ""), "Mist": (g.scalar("Mist", 1.0, -1400, 700), ""),
           # custom primitive data 0 (UE 5.9 has no CustomPrimitiveData node: a scalar parameter reads it)
           "Desk": (g.expr(unreal.MaterialExpressionScalarParameter, -1400, 800, parameter_name="Desk", default_value=0.0,
                           use_custom_primitive_data=True, primitive_data_index=0), ""),
           "Mac": (g.expr(unreal.MaterialExpressionScalarParameter, -1400, 900, parameter_name="Mac", default_value=0.0,
                          use_custom_primitive_data=True, primitive_data_index=1), "")}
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


# ---- the water in motion: Niagara particles over the meshes above (2026-12-20) --------------------------------------
# Four lightweight (stateless) Niagara systems under /Game/Fountain, each a copy of the engine's FountainLightweight
# template with its modules set here: drops torn from the falls, falling under gravity from the cornice's drip edge
# and stretched by their speed; the splash where the falls strike the pool; a low mist there; the spills from the
# finial's spouts. Stateless emitters integrate each particle's path in closed form on the GPU (no simulation state),
# so they cost little and cannot drift. All are drawn with one masked, dithered sprite material (M_FountainDrop), as
# the rest of the fountain is masked or opaque. They are culled beyond CULL_M metres, and their emitters are pruned
# from the browser's cook (their platform sets leave out the Wasm device profiles), so the web keeps the shader water.
DRIP_R = 4.90          # the cornice's drip edge, metres from the axis (blender/meta_sudans.py: 9.8 m across)
CULL_M = 90.0
WASM_PROFILES = ("Wasm", "Wasm_Desktop")
TEMPLATE = "/Niagara/DefaultAssets/Templates/Systems/FountainLightweight"

DROP = r"""
float2 d = UV * 2.0 - 1.0;
float r2 = dot(d, d);
float disc = saturate(1.0 - r2);
float m = pow(disc, Soft) * ColA * Alpha;
return float4(normalize(float3(d * 0.85, sqrt(disc) + 0.15)), m);
"""


def _drop_material(path):
    mat = ml.fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)     # clear water, lit per pixel, refracting
    for k, v in (("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE),
                 ("used_with_niagara_sprites", True), ("cast_ray_traced_shadows", False)):
        try:
            mat.set_editor_property(k, v)
        except Exception as e:
            ml.log("fountain: %s not set (%s)" % (k, e))
    g = ml.Graph(mat)
    col = g.expr(unreal.MaterialExpressionParticleColor, -1200, 0)
    ins = {"UV": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1200, -200, coordinate_index=0), ""),
           "ColA": (col, "A"), "Soft": (g.scalar("Soft", 0.6, -1200, 200), ""),
           "Alpha": (g.scalar("Alpha", 1.0, -1200, 300), "")}
    c = ml.custom_node(g, DROP, ml.F4, ins, -800, 0, "Drop")
    g.out(g.mask(c, -500, 100, True, True, True), MP.MP_NORMAL)
    alpha = g.expr(unreal.MaterialExpressionComponentMask, -500, 250, r=False, g=False, b=False, a=True)
    g.connect(c, "", alpha, "")
    g.out(alpha, MP.MP_OPACITY)
    g.out(g.scalar("IOR", 1.33, -500, 700), MP.MP_REFRACTION)
    g.out(g.mul(g.vector("Tint", (0.70, 0.75, 0.76), -800, 300), col, -500, 400), MP.MP_BASE_COLOR)
    g.out(g.scalar("Roughness", 0.12, -500, 500), MP.MP_ROUGHNESS)
    g.out(g.scalar("Specular", 0.7, -500, 600), MP.MP_SPECULAR)
    return ml.finish(mat)


def _f(lo, hi=None):
    hi = lo if hi is None else hi
    return "(Min=%f,Max=%f,Mode=%s,ChannelConstantsAndRanges=(%f,%f))" % (lo, hi, "UniformConstant" if lo == hi else "UniformRange", lo, hi)


def _v(*c):
    n = len(c)
    xyz = ",".join("%s=%f" % (k, x) for k, x in zip("XYZ", c))
    return "(Min=(%s),Max=(%s),Mode=NonUniformConstant,ChannelConstantsAndRanges=(%s))" % (xyz, xyz, ",".join("%f" % x for x in c))


def _v2(lo, hi):                     # a 2-vector, each channel from lo to hi: (x, y) pairs
    a = "X=%f,Y=%f" % lo
    b = "X=%f,Y=%f" % hi
    return "(Min=(%s),Max=(%s),Mode=NonUniformRange,ChannelConstantsAndRanges=(%f,%f,%f,%f))" % (a, b, lo[0], lo[1], hi[0], hi[1])


def _set(obj, prop, text):
    v = obj.get_editor_property(prop)
    v = type(v)()
    v.import_text(text)
    obj.set_editor_property(prop, v)


def _system(path, mi, spawn_rate, life, size, shape, velocity, gravity=-980.0, drag=0.0, stretch=None, fade=False,
            bounds=((-600, -600, -500), (600, 600, 200)), aligned=True):
    """A copy of the lightweight template with its modules set; shape: (radius m, spread m); velocity: ("point", lo,
    hi) radially out from the axis, or ("cone", lo, hi, degrees) upwards, cm/s."""
    folder, name = path.rsplit("/", 1)
    if assets.does_asset_exist(path):          # set again below in full; the copy is made once
        s = unreal.load_asset(path)
    else:
        s = tools.duplicate_asset(name, folder, unreal.load_asset(TEMPLATE))     # engine content: by object, not by path
    e = s.get_editor_property("emitter_handles")[0].get_editor_property("stateless_emitter")
    info = e.get_editor_property("spawn_infos")
    t = info[0].export_text().replace("90.000000", "%f" % spawn_rate)
    si = type(info[0])()
    si.import_text(t)
    e.set_editor_property("spawn_infos", [si])
    e.set_editor_property("fixed_bounds", unreal.Box(unreal.Vector(*bounds[0]), unreal.Vector(*bounds[1])))
    off = ",".join('(ProfileName="%s",QualityLevelMask=0,SetQualityLevelMask=255)' % p for p in WASM_PROFILES)
    _set(e, "platforms", "(DeviceProfileStates=(%s),CVarConditions=,QualityLevelMask=-1)" % off)
    for m in e.get_editor_property("modules"):
        n = type(m).__name__.split("_", 1)[1]
        on = n in ("InitializeParticle", "ShapeLocation", "AddVelocity", "GravityForce", "Drag", "SolveVelocitiesAndForces",
                   "CalculateAccurateVelocity") or (n == "ScaleColor" and fade) or (n == "ScaleSpriteSizeBySpeed" and stretch)
        try:
            m.set_editor_property("module_enabled", bool(on))
        except Exception:
            pass
        if n == "InitializeParticle":
            _set(m, "lifetime_distribution", _f(*life))
            _set(m, "sprite_size_distribution", _v2(*size))
        elif n == "ShapeLocation":
            m.set_editor_property("shape_primitive", unreal.NSM_ShapePrimitive.RING)
            _set(m, "ring_radius", _f(shape[0] * 100 - shape[1] * 50, shape[0] * 100 + shape[1] * 50))
        elif n == "AddVelocity":
            if velocity[0] == "point":
                m.set_editor_property("velocity_type", unreal.NSM_VelocityType.FROM_POINT)
                _set(m, "point_velocity_distribution", _f(velocity[1], velocity[2]))
                if len(velocity) > 3:        # from a point under the axis: out from the ring and up at a set angle
                    try:
                        m.set_editor_property("point_origin", unreal.Vector3f(0.0, 0.0, -float(velocity[3])))
                    except Exception as ex:
                        ml.log("fountain: point_origin not set (%s)" % ex)
            else:
                m.set_editor_property("velocity_type", unreal.NSM_VelocityType.IN_CONE)
                _set(m, "cone_direction", _v(0.0, 0.0, 1.0))
                m.set_editor_property("cone_angle", float(velocity[3]))
                _set(m, "cone_velocity_distribution", _f(velocity[1], velocity[2]))
        elif n == "GravityForce":
            _set(m, "gravity_distribution", _v(0.0, 0.0, gravity))
        elif n == "Drag":
            _set(m, "drag_distribution", _f(drag))
        elif n == "ScaleSpriteSizeBySpeed" and stretch:
            _set(m, "min_scale_factor", _v(1.0, 1.0))
            _set(m, "max_scale_factor", _v(1.0, stretch))
            _set(m, "velocity_threshold", _f(900.0))
    r = e.get_editor_property("renderer_properties")[0]
    r.set_editor_property("material", mi)
    r.set_editor_property("alignment", unreal.NiagaraSpriteAlignment.VELOCITY_ALIGNED if aligned else unreal.NiagaraSpriteAlignment.UNALIGNED)
    r.set_editor_property("enable_camera_distance_culling", True)
    r.set_editor_property("max_camera_distance", CULL_M * 100)
    for k, v in (("cast_shadows", False),):
        try:
            r.set_editor_property(k, v)
        except Exception as ex:
            ml.log("fountain: %s not set (%s)" % (k, ex))
    try:
        s.request_compile(True)
    except Exception:
        pass
    assets.save_loaded_asset(s)
    return s


def particles():
    """The four systems and their material; returns {name: system}."""
    base = _drop_material("/Game/Fountain/M_FountainDrop")
    drop = _instance("FountainDrop", base)
    mist = _instance("FountainMist", base)
    for mi, vals in ((drop, {"Soft": 0.35, "Alpha": 0.75}), (mist, {"Soft": 1.6, "Alpha": 0.30})):
        for k, v in vals.items():
            mel.set_material_instance_scalar_parameter_value(mi, k, v)
    mel.set_material_instance_vector_parameter_value(mist, "Tint", unreal.LinearColor(0.75, 0.78, 0.8, 1))
    for mi in (drop, mist):
        mel.update_material_instance(mi)
        assets.save_loaded_asset(mi)
    t = FACTS["fall_time"]
    out = {
        # from the drip edge, 0.38 m/s outward (they land FACTS["impact"] from the axis after fall_time)
        "Drops": _system("/Game/Fountain/NS_MetaDrops", drop, 4200, (t * 0.97, t * 1.0), ((2.2, 3.0), (4.0, 5.5)),
                         (DRIP_R, 0.10), ("point", 30, 46), stretch=12.0, bounds=((-600, -600, -460), (600, 600, 40))),
        "Splash": _system("/Game/Fountain/NS_MetaSplash", drop, 7000, (0.18, 0.45), ((1.6, 2.0), (3.5, 4.5)),
                          (FACTS["impact"], 0.30), ("cone", 60, 210, 38), drag=0.6, stretch=3.0,
                          bounds=((-650, -650, -10), (650, 650, 120))),
        "Mist": _system("/Game/Fountain/NS_MetaMist", mist, 70, (1.6, 2.6), ((40, 40), (90, 90)),
                        (FACTS["impact"], 0.6), ("cone", 8, 30, 60), gravity=4.0, drag=0.8, fade=True, aligned=False,
                        bounds=((-700, -700, -20), (700, 700, 260))),
        "Spouts": _system("/Game/Fountain/NS_MetaSpouts", drop, 1400, (0.30, 0.36), ((0.9, 1.2), (1.6, 2.2)),
                          (0.47, 0.03), ("point", 22, 34), stretch=4.0, bounds=((-120, -120, -80), (120, 120, 20))),
    }
    return out


MIST = r"""
// a soft puff of spray: round, broken by the noise picture (each sprite its own patch of it, drifting), thinning to its edge
float2 d = UV * 2.0 - 1.0;
float r2 = dot(d, d);
float n = Texture2DSampleLevel(F, FSampler, UV * 0.35 + Seed * float2(0.37, 0.61) + T * float2(0.010, -0.025), 2.0).a;
float m = saturate(1.0 - r2) * saturate(1.0 - r2);
return m * saturate(n * 1.8 - 0.35) * ColA * Alpha;
"""


def _mist_material(path):
    """The splash's mist (fount37): translucent, lit from the translucency volume without direction (cheap, and it never
    goes black in shade the way surface-lit translucency did here), soft against what it meets (depth fade)."""
    mat = ml.fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    for k, v in (("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL),
                 ("used_with_niagara_sprites", True), ("cast_ray_traced_shadows", False)):
        try:
            mat.set_editor_property(k, v)
        except Exception as e:
            ml.log("fountain: %s not set (%s)" % (k, e))
    g = ml.Graph(mat)
    col = g.expr(unreal.MaterialExpressionParticleColor, -1200, 0)
    flow = unreal.load_asset("/Game/Textures/Fountain/FountainFlow")
    rnd = g.expr(unreal.MaterialExpressionParticleRandom, -1200, 500)
    ins = {"UV": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1200, -200, coordinate_index=0), ""),
           "ColA": (col, "A"), "Alpha": (g.scalar("Alpha", 1.0, -1200, 300), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1200, 400), ""), "Seed": (rnd, ""),
           "F": (ml.tex_param(g, "Flow", flow, ml.ST.SAMPLERTYPE_LINEAR_COLOR, -1200, 600), "")}
    c = ml.custom_node(g, MIST, ml.F1, ins, -800, 0, "Mist")
    fade = g.expr(unreal.MaterialExpressionDepthFade, -500, 250)
    g.connect(c, "", fade, "Opacity")
    g.connect(g.scalar("FadeDistance", 35.0, -800, 350), "", fade, "FadeDistance")
    g.out(fade, MP.MP_OPACITY)
    g.out(g.mul(g.vector("Tint", (0.82, 0.86, 0.88), -800, 300), col, -500, 400), MP.MP_BASE_COLOR)
    g.out(g.const(1.0, -500, 500), MP.MP_ROUGHNESS)
    g.out(g.const(0.0, -500, 600), MP.MP_SPECULAR)
    return ml.finish(mat)


WHITE = r"""
// white water where a sheet strikes: a churning puff, torn by a fast-moving patch of the noise picture (flicker), and
// clumped along the line by a slow one in world space, so the band comes and goes in broken stretches, never a ring
float2 d = UV * 2.0 - 1.0;
float r2 = dot(d, d);
float n = Texture2DSampleLevel(F, FSampler, UV * 0.45 + Seed * float2(0.37, 0.61) + T * float2(0.07, -0.21), 1.0).a;
float c = Texture2DSampleLevel(F, FSampler, WP.xy / 260.0 + T * float2(0.035, -0.02), 3.0).a;
float m = saturate(1.0 - r2);
m *= m;
return m * saturate(n * 2.4 - 0.75) * saturate(c * 2.2 - 0.45) * ColA * Alpha;
"""


def _white_material(path):
    """The splash's white water (fount37): like the mist, translucent and lit from the translucency volume (the sun
    included, never black in shade), broken by the noise picture and clumped along the line; bright, soft at the water."""
    mat = ml.fresh_material(path)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    for k, v in (("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL),
                 ("used_with_niagara_sprites", True), ("cast_ray_traced_shadows", False)):
        try:
            mat.set_editor_property(k, v)
        except Exception as e:
            ml.log("fountain: %s not set (%s)" % (k, e))
    g = ml.Graph(mat)
    col = g.expr(unreal.MaterialExpressionParticleColor, -1200, 0)
    flow = unreal.load_asset("/Game/Textures/Fountain/FountainFlow")
    ins = {"UV": (g.expr(unreal.MaterialExpressionTextureCoordinate, -1200, -200, coordinate_index=0), ""),
           "ColA": (col, "A"), "Alpha": (g.scalar("Alpha", 1.0, -1200, 300), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1200, 400), ""),
           "Seed": (g.expr(unreal.MaterialExpressionParticleRandom, -1200, 500), ""),
           "WP": (g.expr(unreal.MaterialExpressionWorldPosition, -1200, 700), ""),
           "F": (ml.tex_param(g, "Flow", flow, ml.ST.SAMPLERTYPE_LINEAR_COLOR, -1200, 600), "")}
    c = ml.custom_node(g, WHITE, ml.F1, ins, -800, 0, "White")
    fade = g.expr(unreal.MaterialExpressionDepthFade, -500, 250)
    g.connect(c, "", fade, "Opacity")
    g.connect(g.scalar("FadeDistance", 12.0, -800, 350), "", fade, "FadeDistance")
    g.out(fade, MP.MP_OPACITY)
    g.out(g.mul(g.vector("Tint", (0.92, 0.94, 0.94), -800, 300), col, -500, 400), MP.MP_BASE_COLOR)
    g.out(g.const(1.0, -500, 500), MP.MP_ROUGHNESS)
    g.out(g.const(0.0, -500, 600), MP.MP_SPECULAR)
    return ml.finish(mat)


def splash():
    """The desktop app's splash where the sheets strike the pool (fount37), stateless systems on the ring of radius
    FACTS["impact"] round the axis (all sixteen wedges' landing line), made at play by the first wedge
    (AColosseumDesktopWater SplashSystems). As at a curtain fountain or a weir's foot: broken white water churning up
    20-40 cm along the line and flickering (M_FountainWhite), spray thrown up and out 0.3-1 m that falls back (the drop
    material, stretched by its speed, glinting), and a fine mist drifting up off it (M_FountainMist). The pool's own
    material draws the foam carried out on the water and the rings (MetaWater, custom data "Mac")."""
    E = os.environ.get
    base = unreal.load_asset("/Game/Fountain/M_FountainDrop") or _drop_material("/Game/Fountain/M_FountainDrop")
    drop = _instance("FountainSplashDrop", base)
    for k, v in {"Soft": 0.45, "Alpha": float(E("FOUNTAIN_SPRAY_ALPHA", "0.85")), "Specular": 1.0, "Roughness": 0.05}.items():
        mel.set_material_instance_scalar_parameter_value(drop, k, v)
    mel.set_material_instance_vector_parameter_value(drop, "Tint", unreal.LinearColor(0.86, 0.89, 0.90, 1))
    mel.update_material_instance(drop)
    assets.save_loaded_asset(drop)
    mist = _instance("FountainSplashMist", _mist_material("/Game/Fountain/M_FountainMist"))
    mel.set_material_instance_scalar_parameter_value(mist, "Alpha", float(E("FOUNTAIN_MIST_ALPHA", "0.24")))
    mel.update_material_instance(mist)
    assets.save_loaded_asset(mist)
    white = _instance("FountainSplashWhite", _white_material("/Game/Fountain/M_FountainWhite"))
    mel.set_material_instance_scalar_parameter_value(white, "Alpha", float(E("FOUNTAIN_WHITE_ALPHA", "0.9")))
    mel.update_material_instance(white)
    assets.save_loaded_asset(white)
    ri = FACTS["impact"]
    import math
    under = lambda deg: ri * 100.0 * math.tan(math.radians(deg))    # the point under the axis that throws at deg degrees
    return [
        # white water: thrown out low (25 degrees) off the line, 0.2-0.6 m, churning on the surface; puffs 8-24 cm
        _system("/Game/Fountain/NS_MacSplashWhite", white, float(E("FOUNTAIN_WHITE_RATE", "9000")), (0.30, 0.60),
                ((8, 8), (24, 24)), (ri + 0.06, 0.20), ("point", 150, 260, under(25)), drag=0.9, fade=True, aligned=False,
                bounds=((-680, -680, -20), (680, 680, 70))),
        # spray: out and away from the drum at 22 and 40 degrees, 0.3-1.2 m, falling back onto the pool
        _system("/Game/Fountain/NS_MacSplashDrops", drop, float(E("FOUNTAIN_DROPS_RATE", "3200")), (0.35, 0.75),
                ((0.6, 1.0), (1.4, 2.4)), (ri + 0.07, 0.12), ("point", 200, 390, under(22)), drag=0.2, stretch=3.0,
                bounds=((-700, -700, -20), (700, 700, 80))),
        _system("/Game/Fountain/NS_MacSplashSpray", drop, float(E("FOUNTAIN_SPRAY_RATE", "2400")), (0.40, 0.95),
                ((0.6, 1.0), (1.4, 2.4)), (ri + 0.07, 0.12), ("point", 180, 350, under(40)), drag=0.2, stretch=3.0,
                bounds=((-700, -700, -20), (700, 700, 110))),
        _system("/Game/Fountain/NS_MacSplashMist", mist, float(E("FOUNTAIN_MIST_RATE", "260")), (2.0, 3.4),
                ((50, 50), (140, 140)), (ri + 0.25, 0.6), ("cone", 12, 45, 70), gravity=8.0, drag=0.8, fade=True, aligned=False,
                bounds=((-760, -760, -20), (760, 760, 260))),
    ]


RING = "/Game/Fountain/SM_PoolImpactRing"


def impact_ring():
    """The pool's surface where the sheets strike it, dense enough for the water material's displacement (fount37):
    5.0-7.2 m from the axis, 48 rows by 1024; the first wedge lays it over the pool with the splash."""
    if assets.does_asset_exist(RING) and os.environ.get("FOUNTAIN_RING_REBUILD", "0") != "1":
        return unreal.load_asset(RING)            # made once (rebuilding over a saved one does not save)
    pool = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansWater")
    mat = pool.get_material(0)
    ok = unreal.ColosseumDesktopWater.build_ring_mesh(RING, mat, FACTS["impact"] - 0.25, FACTS["impact"] + 1.95, 48, 1024,
                                                      8.8 / 2 + 0.38, 16.0 / 2)
    unreal.log_warning("[colosseum] fountain: impact ring %s (%s)" % (ok, mat.get_path_name() if mat else None))
    return unreal.load_asset(RING) if ok else None


def place_water(actors):
    """The systems in the past's map, each where its water starts: the drip edge, the pool's surface where the falls
    strike it, the finial's spouts. Heights from the fountain's own meshes (they stand in world space)."""
    systems = particles()
    water = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansWater").get_bounding_box()
    fall = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansFall").get_bounding_box()
    fin = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansFinial").get_bounding_box()
    cx, cy = (water.min.x + water.max.x) / 2, (water.min.y + water.max.y) / 2
    zw = water.max.z
    zlip = zw + FACTS["fall_height"] * 100
    zball = fin.max.z - 50
    unreal.log_warning("[colosseum] fountain: axis %.0f %.0f, water %.0f, drip edge %.0f (fall mesh top %.0f), ball %.0f cm" % (cx, cy, zw, zlip, fall.max.z, zball))
    for name, z in (("Drops", zlip), ("Splash", zw + 1), ("Mist", zw + 2), ("Spouts", zball)):
        a = actors.spawn_actor_from_class(unreal.NiagaraActor, unreal.Vector(cx, cy, z), unreal.Rotator(0, 0, 0))
        a.set_actor_label("MetaSudansWater_" + name)
        c = a.get_component_by_class(unreal.NiagaraComponent)
        c.set_asset(systems[name])
        c.set_editor_property("ld_max_draw_distance", CULL_M * 100)
        a.tags = ["FountainWater"]
    return systems


# The falls as a liquid simulation, for the desktop app only (2026-12-20): Mantaflow FLIP in Blender of one 22.5-degree
# wedge of the ring (1.95 m chord, 2.3 cm cells), 3 s of it at 30 fps after the falls reach the pool, decimated to about
# 21,000 triangles a frame (scratchpad fountain/flip_bake.py, abc_export.py), imported as a looping Geometry Cache and
# repeated 16 times round the drip edge, each copy started at another point of the loop so the seams do not coincide.
# AColosseumDesktopWater (C++) keeps the copies out of the Wasm cook and hides the masked fall meshes in the desktop app.
LIQUID_ABC = os.environ.get("FOUNTAIN_LIQUID_ABC", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                                                                 "assets", "fountain", "falls_wedge.abc"))
LIQUID = "/Game/Fountain/Baked/GC_MetaFalls"
WEDGES = 16
# The near band (2026-12-20): within LIVE_CM of a wedge, if the wedge faces the visitor (not behind the drum), its live
# FLIP fall (/Game/Fountain/Live/NS_FlipFall, built by fountain_flip.py) runs instead; the wedge is held until the
# live fall is full, then both cross-fade by distance over LIVE_FADE (cm). FOUNTAIN_LIVE=0 builds without the live falls.
LIVE = "/Game/Fountain/Live/NS_FlipFall"
LIVE_CM = float(os.environ.get("FOUNTAIN_LIVE", "2500"))
LIVE_FADE = (2000.0, 2350.0)
# fount37: at most LIVE_MAX wedges live at once, those nearest the middle of the view (the others show their cache, or
# stay parked with their water kept), and the live falls simulated at about LIVE_HZ, taking turns (AColosseumDesktopWater
# MaxLive, SimHz); SPLASH: the Mac's splash systems (splash()). FOUNTAIN_MAX_LIVE=0 / FOUNTAIN_SIM_HZ=0: no limit.
LIVE_MAX = int(os.environ.get("FOUNTAIN_MAX_LIVE", "0"))
LIVE_HZ = float(os.environ.get("FOUNTAIN_SIM_HZ", "0"))
SPLASH = os.environ.get("FOUNTAIN_SPLASH", "1") == "1"
# fount37: the live fall recorded offline at a finer quality (NS_FlipFall_HQ through AColosseumDesktopWater's
# -FountainRecord: a vertex-animation texture of its surface, a slot mesh and an M_FlipWaterVAT instance) and replayed on
# every wedge in place of the live simulation (ReplayMesh; each wedge starts at its own point of the loop).
# FOUNTAIN_REPLAY=none: live.
REPLAY = os.environ.get("FOUNTAIN_REPLAY", "/Game/Fountain/Live/SM_FlipFallHQ")


def _liquid_material(path):
    """Clear moving water: additive, unlit, a faint sky-coloured sheen that grows where the surface is seen edge-on.
    It never darkens what lies behind and does not depend on the light, so the shaded side reads like the sunlit one.
    A material test (Sample_BakedDiag2, 2026-12-20): every lit translucent variant (refracting or not, per-surface or
    per-pixel lighting) went near-black on the shaded side, because translucency gets almost no sky light here; a
    flat 0.3 opacity read as opaque white plaster in the sun (the veil has several layers on one line of sight)."""
    mat = ml.fresh_material(path)
    for k, v in (("blend_mode", unreal.BlendMode.BLEND_ADDITIVE), ("shading_model", unreal.MaterialShadingModel.MSM_UNLIT),
                 ("used_with_geometry_cache", True), ("two_sided", False)):
        try:
            mat.set_editor_property(k, v)
        except Exception as e:
            ml.log("fountain: %s not set (%s)" % (k, e))
    g = ml.Graph(mat)
    fres = g.expr(unreal.MaterialExpressionFresnel, -900, 200, exponent=3.0, base_reflect_fraction=0.0)
    k = g.lerp(g.scalar("Sheen", 0.05, -900, 0), g.scalar("EdgeSheen", 0.2, -900, 100), fres, -650, 100)
    # Hold (AColosseumDesktopWater) keeps the wedge drawn while its live FLIP fall fills; once that is full, the wedge
    # shows only beyond LIVE_FADE, where the live fall's material (fountain_flip.py) has faded out
    dist = g.expr(unreal.MaterialExpressionDistance, -1300, 400)
    g.connect(g.expr(unreal.MaterialExpressionCameraPositionWS, -1500, 350), "", dist, "A")
    g.connect(g.expr(unreal.MaterialExpressionWorldPosition, -1500, 450), "", dist, "B")
    f0, f1 = LIVE_FADE
    ramp = g.unary(unreal.MaterialExpressionSaturate, g.add(g.mul(dist, g.const(1.0 / (f1 - f0), -1300, 500), -1100, 400),
                                                             g.const(-f0 / (f1 - f0), -1100, 500), -950, 400), -800, 400)
    vis = g.op(unreal.MaterialExpressionMax, g.scalar("Hold", 1.0, -800, 300), ramp, -650, 300)
    k = g.mul(k, vis, -500, 150)
    g.out(g.mul(g.vector("Sky", (0.62, 0.74, 0.86), -650, -100), k, -400, 0), MP.MP_EMISSIVE_COLOR)
    g.out(g.const(1.0, -400, 200), MP.MP_OPACITY)
    return ml.finish(mat)


def baked_falls(abc=LIQUID_ABC):
    """Imports the wedge's Alembic as a Geometry Cache (metres, Y up) once; returns (cache, material)."""
    mat = _liquid_material("/Game/Fountain/M_FountainLiquid")
    if not assets.does_asset_exist(LIQUID):
        o = unreal.AbcImportSettings()
        o.set_editor_property("import_type", unreal.AlembicImportType.GEOMETRY_CACHE)
        cs = o.get_editor_property("conversion_settings")
        cs.set_editor_property("scale", unreal.Vector(100.0, -100.0, 100.0))
        cs.set_editor_property("rotation", unreal.Vector(90.0, 0.0, 0.0))
        o.set_editor_property("conversion_settings", cs)
        gs = o.get_editor_property("geometry_cache_settings")
        gs.set_editor_property("flatten_tracks", True)
        o.set_editor_property("geometry_cache_settings", gs)
        t = unreal.AssetImportTask()
        for k, v in (("filename", os.path.abspath(abc)), ("destination_path", LIQUID.rsplit("/", 1)[0]),
                     ("destination_name", LIQUID.rsplit("/", 1)[1]), ("automated", True), ("save", True),
                     ("replace_existing", True), ("options", o)):
            t.set_editor_property(k, v)
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    cache = unreal.load_asset(LIQUID)
    if not cache:
        raise RuntimeError("geometry cache not imported: " + abc)
    cache.set_editor_property("materials", [mat] * max(1, len(cache.get_editor_property("materials"))))
    assets.save_asset(LIQUID, only_if_is_dirty=False)   # fresh_material re-creates the material: re-save the reference
    return cache, mat


def place_baked(actors):
    """The 16 wedges round the drip edge (wedge space: x along the edge, y outward, z up from the pool's surface)."""
    import math
    cache, mat = baked_falls()
    live = unreal.load_asset(LIVE) if assets.does_asset_exist(LIVE) else None
    water = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansWater").get_bounding_box()
    cx, cy, zw = (water.min.x + water.max.x) / 2, (water.min.y + water.max.y) / 2, water.max.z
    fall = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansFall")
    pool = unreal.load_asset("/Game/Architecture/Past/Past_MetaSudansWater")
    replay = unreal.load_asset(REPLAY) if REPLAY != "none" and assets.does_asset_exist(REPLAY) else None
    for k in range(WEDGES):
        th = 360.0 * k / WEDGES
        loc = unreal.Vector(cx + DRIP_R * 100 * math.cos(math.radians(th)), cy + DRIP_R * 100 * math.sin(math.radians(th)), zw)
        a = actors.spawn_actor_from_class(unreal.ColosseumDesktopWater, loc, unreal.Rotator(0, 0, th - 90.0))
        a.set_actor_label("MetaSudansLiquid_%02d" % k)
        c = a.get_component_by_class(unreal.GeometryCacheComponent)
        c.set_editor_property("geometry_cache", cache)
        for i in range(max(1, c.get_num_materials())):   # on the component too, so the wedges never fall back to
            c.set_material(i, mat)                        # the default material if the cache's slot goes stale
        for p, v in (("looping", True), ("running", True), ("start_time_offset", (k * 7 % WEDGES) * 3.0 / WEDGES),
                     ("cast_shadow", False), ("ld_max_draw_distance", CULL_M * 100)):
            c.set_editor_property(p, v)
        if k == 0:
            a.set_editor_property("hide_mesh", fall)          # its falls and veil; the spouts stay
            a.set_editor_property("hide_mesh_data_index", 0)
            # fount37: the dithered mist goes too (custom data 1 on the falls), the pool draws the sheets' foam line,
            # waves and mirror (custom data 0 on the pool), and the splash systems take the mist's place
            a.set_editor_property("mac_data_index", 1)
            a.set_editor_property("pool_mesh", pool)
            a.set_editor_property("pool_data_index", 0)
            if SPLASH:
                a.set_editor_property("splash_systems", splash())
                a.set_editor_property("ring_mesh", impact_ring())
        if live and LIVE_CM > 0:
            for p, v in (("live_system", live), ("live_distance", LIVE_CM), ("axis_radius", DRIP_R * 100),
                         ("live_extents", unreal.Vector(80.0, 195.0, 450.0)), ("live_offset", unreal.Vector(0.0, 0.0, -12.0)),
                         ("live_yaw", 90.0), ("max_live", LIVE_MAX), ("sim_hz", LIVE_HZ), ("live_hide_index", 0)):
                a.set_editor_property(p, v)
            if replay:
                for p, v in (("replay_mesh", replay), ("replay_phase", ((k * 7) % WEDGES) / WEDGES)):
                    a.set_editor_property(p, v)
        a.tags = ["FountainWater"]
    unreal.log_warning("[colosseum] fountain: %d liquid wedges (live %s, replay %s) round %.0f %.0f at %.0f cm" % (WEDGES, bool(live), bool(replay), cx, cy, zw))


def place_all(actors):
    """The 130 AD map's moving water for the desktop app (build_scene.py calls this in the past's branch): the baked
    falls with their live near band. The web keeps the masked falls (the wedges do not cook for Wasm). The particles
    (place_water) are left out: their drops read as white beads beside the liquid. A failure leaves the masked falls
    alone and the build goes on."""
    for f in (place_baked,):
        try:
            f(actors)
        except Exception as e:
            unreal.log_error("[colosseum] fountain: %s failed (%s)" % (f.__name__, e))

"""The game's sky and the other skies of the comparison (renders/clouds2, PLAN.md "Cloud options" and "Photo sky B as
default"). Picked by CLOUDS=<style> in the environment of ue/build.sh shared (clouds.add calls add() here). Unset (or
CLOUDS=pantheon) the Mac sky is the Pantheon's clouds (shared/ue/scripts/volumetric_clouds.py, user decision of
2026-12-22); CLOUDS=current is clouds.py's cumulus (the default 2026-12-21 to 2026-12-22, and film 7); the photographed
sky "b" was the default from 2026-12-19.

- "a": better volumetric cumulus. Discrete fair-weather cumulus 0.5-2 km across, flat bases at 1.2 km, rounded
  cauliflower tops built from inverted Worley noise in puffs of 100-400 m, eroded wispy below and billowy above;
  a stronger forward scattering lobe (silver lining), two multiple-scattering octaves and the full light march
  (darker bases, brighter edges); the clear patch round the sun cut to the sun's disc. Cirrus at 9 km is drawn on
  a sky dome (2D), over the sky atmosphere.
- "b": a photographed sky. Poly Haven's CC0 "Kloofendal 48d Partly Cloudy (Pure Sky)", 16k, its upper half
  (assets/textures/Sky_Kloofendal48, made by tools/sky_convert.py), on a sky dome: the clouds of the photo,
  turned so its sun stands where ours does, laid over the engine's sky atmosphere by a cloud mask (the photo's
  alpha), so the blue, the haze and the sun's disc stay the engine's. No volumetric clouds. Within a few degrees of
  our sun the photo fades out (SunClear, SunSoft), so the photo's clamped sun never shows and ours does. The default
  from 2026-12-19 to 2026-12-21.
- "stock": the engine's own m_SimpleVolumetricCloud, tuned only by its exposed parameters (STOCK below).
- "web": the browser version's sky (2026-12-21), built into its own copy of the shared map, /Game/Web/Maps/Colosseum
  (COLOSSEUM_SHARED_MAP; the Wasm build starts there, Platforms/Wasm/Config/WasmEngine.ini). The user chose procedural
  clouds for the web (2026-12-21; the photo is 3.3 MB of its download), so a sky dome draws procedural cumulus
  over the engine's sky atmosphere: math only (no texture). The clouds are rounded domes, one on most cells of a grid
  on a deck at clouds.py's base height, merged into clusters, frayed at the edges by noise and lit as domes facing the
  viewer, with flat bases low down, the same clear patch round the sun and the same wind (DOME_WEB). A first version
  marched six slices through the layer; from the ground and the air its clouds came apart into stacked fins
  (renders/sky18_mac_sheet.jpg), so the deck is a flattened dome instead: it keeps the clouds finite and rounded down
  to the horizon. Its sun and everything else in the map are as on the Mac.

In every style the sun casts no cloud shadows and the sky light does not see the clouds or the dome, so the arena's
light and the awning's shade are as before. With a dome ("a", "b", "web") the sky light sees a twin of it that draws
only the sky atmosphere (see add()). CLOUDS_TUNE (as in clouds.py) overrides "params"/"layer"/"advanced"/"dome".
"""
import json

import os

import unreal

import sys
# the material library is shared with the Pantheon (shared/ue/scripts/material_lib.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "ue", "scripts"))
import material_lib as ml  # noqa: E402
import clouds as base

assets, mel, tools = ml.assets, ml.mel, ml.tools
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SKY_EXR = os.path.join(ROOT, "assets", "textures", "Sky_Kloofendal48", "sky_k48_upper_16k.exr")
SKY_TEX = "/Game/Sky/T_Sky_Kloofendal48"
# where the photo's sun is: u across the full panorama, and its elevation (sky_convert.py's report)
PHOTO_SUN = dict(PhotoSunU=0.59506, PhotoSunEl=47.85)

# ---- a: better volumetric cumulus ------------------------------------------------------------------------------------
PARAMS_A = dict(Coverage=0.32, CovSoft=0.08, Round=0.9, ScaleCov=10.0, ScaleShape=1.8, ShapeAmt=0.7, ScaleDetail=0.45,
                ScaleFine=0.14, DetailAmt=0.18, FineAmt=0.06, CumBand=1.0, Density=0.06, WindX=6.0, WindY=2.5,
                Evolve=0.0012, SunClear=1.5, SunSoft=1.5, BaseAO=0.22, Albedo=(1.0, 1.0, 1.0))
LAYER_A = dict(layer_bottom_altitude=1.2, layer_height=1.8, shadow_view_sample_count_scale=1.0, shadow_tracing_distance=3.0)
ADVANCED_A = dict(const_phase_g=0.75, const_phase_g2=-0.25, const_phase_blend=0.3, const_multi_scattering_contribution=0.55,
                  const_multi_scattering_occlusion=0.55, const_multi_scattering_eccentricity=0.7,
                  multi_scattering_approximation_octave_count=2)
COMMON_A = """
float3 p = P / 100000.0;                                    // km
float2 wind = float2(WindX, WindY) * T / 1000.0;
float2 q = p.xy - wind;
float c1 = Texture3DSampleLevel(Noise, NoiseSampler, float3(q / ScaleCov, 0.37), 0).r;
float c2 = Texture3DSampleLevel(Noise, NoiseSampler, float3(q / (ScaleCov * 0.43) + 0.53, 0.71), 0).r;
float cn = c1 * 0.65 + c2 * 0.35;
float ex = saturate((cn - (1.0 - Coverage)) / max(Coverage, 0.01));     // 0 at a cell's edge, 1 at its strongest
float sunward = dot(normalize(p), normalize(SunDir.xyz));
float clear = smoothstep(cos(radians(SunClear + SunSoft)), cos(radians(SunClear)), sunward);
ex *= 1.0 - clear;
float hn = saturate(H / CumBand);
// a dome over a flat base: at height hn a cell reaches only where it is strong enough, so tops are rounded and the
// strongest cells rise highest; most cells stay lower than they are wide
float covh = smoothstep(0.0, CovSoft, ex - Round * hn * hn - 0.02) * (H < CumBand ? 1.0 : 0.0);
float prof = smoothstep(0.0, 0.02, hn);
"""
CONSERVATIVE_A = COMMON_A + "return covh * prof;"
MAIN_A = COMMON_A + """
float cp = covh * prof;
if (cp <= 0.0) return float3(0.0, 1.0, 0.0);
float3 u = float3(q, p.z) / ScaleShape + float3(0.0, 0.0, T * Evolve);
float4 n = Texture3DSampleLevel(Noise, NoiseSampler, u, 0);
float wf = n.g * 0.625 + n.b * 0.25 + n.a * 0.125;
float shape = saturate((n.r - (wf - 1.0)) / max(2.0 - wf, 0.001));       // Perlin-Worley, rounded by Worley
float d = saturate(cp * 1.5 - (1.0 - shape) * ShapeAmt);                 // the edge broken into lobes
float4 m = Texture3DSampleLevel(Noise, NoiseSampler, float3(q, p.z) / ScaleDetail + float3(0.0, 0.0, T * Evolve * 3.0), 0);
float hf = m.g * 0.625 + m.b * 0.25 + m.a * 0.125;
float up = saturate(hn * 6.0);
float er = lerp(hf, 1.0 - hf, up);                          // wispy low down, billowy (cauliflower) above
d = saturate((d - er * DetailAmt) / max(1.0 - er * DetailAmt, 0.001));
float f = Texture3DSampleLevel(Erosion, ErosionSampler, float3(q, p.z) / ScaleFine + float3(0.0, 0.0, T * Evolve * 6.0), 0).r;
f = lerp(f, 1.0 - f, up);
d = saturate((d - f * FineAmt) / max(1.0 - f * FineAmt, 0.001));
d = saturate(d * 3.0);                                      // firm edges
float ao = lerp(BaseAO, 1.0, pow(saturate(hn * 2.5), 0.6)); // dark flat bases: little sky from above
return float3(d * Density, ao, 0.0);"""

# ---- stock: the engine's material, exposed parameters only -------------------------------------------------------------
STOCK_PARENT = "/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud"
STOCK_INST = "/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst"
VARIANT = os.environ.get("CLOUDS_VARIANT", "")     # a suffix for the assets, to keep trial variants apart
STOCK_PATH = "/Game/Sky/MI_Clouds_Stock" + VARIANT
STOCK = dict(Layout_CloudGlobalScale=48.0, Cloud_GlobalCoverage=-0.35, Cloud_GlobalDensity=0.03,
             Noise1_Coordinates=(2.0, 2.0, 4.0, 7.0), Noise2_Coordinates=(24.0, 24.0, 30.0, -6.0),
             Multiscatter_Controls=(0.7, 0.4, 0.25, 1.0), Phase_Controls=(0.75, 0.25, 0.55, 1.0))
LAYER_STOCK = dict(layer_bottom_altitude=1.3, layer_height=2.8, shadow_view_sample_count_scale=1.0, shadow_tracing_distance=3.0)

# ---- the sky dome ----------------------------------------------------------------------------------------------------
DOME_RADIUS_CM = 2.0e8         # 2000 km: beyond the clouds' tracing, so they draw over it
DOME_A = dict(CirrusAlt=9.0, CirrusCov=0.33, CirrusScale=20.0, CirrusAmt=0.32, CirrusBright=3.2, WindX=14.0, WindY=4.0)
# Round the sun the photo is glare: its clear sky is 50 times the reference sky 2 degrees out, 12 times at 4, 5 times at
# 10 and 3 times at 25 (the fit in DOME_PHOTO), so everything there burnt out to white and hid our sun's disc at 23 s.
# Deglare divides that profile out and puts the engine sky's own brightness in its place (Deglare 1: fully; 0.6, kept,
# leaves the cloud edges by the sun bright and no dark patch in the cloud above it, renders/sky_b), within DeglareFrom
# degrees of the sun and easing back to the untouched photo by DeglareTo; the clouds keep their shapes and our disc and
# its glow show between them. Within SunClear + SunSoft degrees the photo fades out altogether, so its own clamped sun
# never shows. Roll turns the photo about the sun's direction (degrees), keeping its sun on ours.
DOME_B = dict(PhotoAmt=1.0, PhotoGain=1.0, Spin=0.0, Flip=1.0, HorizonFade=1.5, SunClear=0.5, SunSoft=1.0, Roll=0.0,
              Deglare=0.6, DeglareFrom=20.0, DeglareTo=35.0, **PHOTO_SUN)
DOME_COMMON = """
float3 d = normalize(-CamVec);
float3 s = normalize(SunDir.xyz);
float lumref = dot(Ref, float3(0.2126, 0.7152, 0.0722));   // the clear sky's brightness, the engine's units
"""
DOME_CIRRUS = DOME_COMMON + """
float3 col = Atmo;
if (d.z > 0.01)
{
    float2 xy = d.xy / d.z * CirrusAlt - float2(WindX, WindY) * T / 1000.0;    // km on the cirrus deck
    float2 wd = normalize(float2(WindX, WindY));
    float2 st = float2(dot(xy, wd), dot(xy, float2(-wd.y, wd.x))) / float2(CirrusScale * 4.0, CirrusScale);
    float n1 = Texture3DSampleLevel(Noise, NoiseSampler, float3(st, 0.21), 0).r;
    float n2 = Texture3DSampleLevel(Noise, NoiseSampler, float3(st * float2(3.1, 7.3) + 0.4, 0.63), 0).r;
    float n3 = Texture3DSampleLevel(Noise, NoiseSampler, float3(st * float2(9.0, 21.0) + 0.7, 0.11), 0).r;
    float n = n1 * 0.68 + n2 * 0.24 + n3 * 0.08;
    float c = smoothstep(1.0 - CirrusCov, 1.0 - CirrusCov + 0.35, n) * CirrusAmt;
    c *= smoothstep(0.01, 0.12, d.z);                       // thin out towards the horizon, into the haze
    float mu = dot(d, s);
    float ph = 0.6 + 4.0 * pow(saturate(mu), 12.0) + 0.6 * pow(saturate(mu), 3.0);   // bright near the sun
    col = lerp(Atmo, lumref * CirrusBright * ph * float3(1.0, 0.99, 0.96), c);
}
return col + Disk;"""
DOME_CAPTURE = "return Atmo;"

# ---- web: procedural cumulus on a dome (the browser version) ---------------------------------------------------------
WEB_DOME = "/Game/Web/Sky/M_SkyDome_Web"
WEB_CAPTURE = "/Game/Web/Sky/M_SkyDome_Capture"
# The deck: Base km up (clouds.py's base), drawn on a flattened dome: a direction meets it Base * cos(el) / (sin(el) +
# Flat) km out, so overhead it is the flat deck and towards the horizon the clouds shrink and flatten (by about Flat)
# but stay finite, where a flat deck would smear them into streaks. Clouds: on each CellKm cell of the deck a dome
# (present on Coverage of the cells, radius RadMin..RadMax cells, jittered by Jit), merged with their neighbours by a
# soft union (K: higher = crisper creases), grown into clusters and clearings by a coarse noise (ClusterK cells a
# feature, GrowMin the smallest growth), frayed by noise (Erode, ErodeKm), which also makes their light lumpy (Detail). Low down they reach RoundUp times further
# out from the viewer than the deck's own flattening, so they look rounder, and their bases are BaseFlat times flatter
# than their tops. Light: each point is lit as a dome facing the viewer (Wrap: wrapped diffuse), its middle Core
# darker, rims towards the sun brighter (Silver), thin parts glowing against the sun (Trans); SunBright and AmbBright
# scale the clear sky's own brightness (the engine's units, so day and exposure follow the atmosphere), BaseAO is the
# underside. Soft and Thick: the edge's softness and the opacity. The clouds fade into the haze below HazeEl degrees
# and thin out up to HazeTo. SunClear/SunSoft and the wind (m/s) are clouds.py's PARAMS.
DOME_WEB = dict(Base=1.3, Flat=0.20, CellKm=0.6, Coverage=0.75, RadMin=0.35, RadMax=0.6, Jit=0.7, K=6.0, ClusterK=4.0,
                ClusterC=2.0, GrowMin=0.1, ClusterLo=0.4, ClusterHi=0.75, Erode=1.1, ErodeKm=0.16, Detail=0.35,
                RoundUp=1.6, BaseFlat=2.2, Wrap=0.4, Core=0.15, Silver=2.5, Trans=0.8, SunBright=6.5, AmbBright=1.3,
                BaseAO=0.55, Soft=0.12, Thick=4.0, HazeEl=1.5, HazeTo=8.0, SunClear=7.0, SunSoft=6.0, WindX=6.0, WindY=2.5)
DOME_WEB_CODE = DOME_COMMON + """
struct CloudNoise
{
    float h(float2 p)
    {
        float3 p3 = frac(float3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return frac((p3.x + p3.y) * p3.z);
    }
    float v(float2 p)
    {
        float2 i = floor(p);
        float2 f = frac(p);
        f = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(h(i), h(i + float2(1.0, 0.0)), f.x), lerp(h(i + float2(0.0, 1.0)), h(i + float2(1.0, 1.0)), f.x), f.y);
    }
    float fbm(float2 p, int octaves, float contrast)
    {
        float a = 0.5;
        float sum = 0.0;
        float norm = 0.0;
        for (int k = 0; k < octaves; k++)
        {
            sum += a * v(p);
            norm += a;
            p = float2(1.6 * p.x - 1.2 * p.y, 1.2 * p.x + 1.6 * p.y) + 5.17;
            a *= 0.5;
        }
        return saturate((sum / norm - 0.5) * contrast + 0.5);
    }
};
CloudNoise N;
float3 col = Atmo + Disk;
float el = degrees(asin(clamp(d.z, -1.0, 1.0)));
if (el > -0.6)
{
    float ez = max(d.z, 0.0);
    float l = max(length(d.xy), 1e-4);
    float2 hd = d.xy / l;                                              // out from the viewer on the deck
    float2 ht = float2(-hd.y, hd.x);                                   // across
    float mu = dot(d, s);
    float clear = smoothstep(cos(radians(SunClear + SunSoft)), cos(radians(SunClear)), mu);
    float2 p = hd * (Base * l / (ez + Flat)) - float2(WindX, WindY) * T / 1000.0;   // km on the deck
    float asp = (ez + Flat) / (1.0 + Flat * ez);                       // how much flatter than wide the deck looks here
    float stretch = clamp(asp * RoundUp, asp, 1.0);
    float bflat = lerp(BaseFlat, 1.0, ez * ez);
    float cn = N.fbm(p / (CellKm * ClusterK) + float2(1.9, 7.3), 3, ClusterC);
    float grow = GrowMin + (1.0 - GrowMin) * smoothstep(ClusterLo, ClusterHi, cn);
    float2 g = p / CellKm;
    float2 ic = floor(g);
    float sw = 1e-12;
    float2 sg = 0.0;
    float sr = 0.0;
    for (int oy = -1; oy <= 1; oy++)
    {
        for (int ox = -1; ox <= 1; ox++)
        {
            float2 c = ic + float2(ox, oy);
            if (N.h(c + float2(18.7, -11.0)) < Coverage)
            {
                float rho = (RadMin + (RadMax - RadMin) * N.h(c + float2(-11.0, 3.3))) * grow;
                float2 o = g - (c + 0.5 + (float2(N.h(c + float2(11.0, 0.0)), N.h(c + float2(0.0, 11.0))) - 0.5) * Jit);
                float2 tv = float2(dot(o, ht), -dot(o, hd) * stretch);   // across, and up the screen
                tv.y *= 1.0 + (bflat - 1.0) / (1.0 + exp(tv.y * 8.0));    // flat bases (smoothly: a kink shows as a crease)
                // a dome leaves the 3x3 search 1.5 - Jit / 2 cells from its middle: fade it out before then, or the
                // cell borders show as creases where stretched domes reach that far
                float2 oc = abs(o);
                float reach = 1.5 - 0.5 * Jit;
                float w = exp(K * min(1.0 - dot(tv, tv) / (rho * rho), 1.0)) * smoothstep(reach, reach - 0.35, max(oc.x, oc.y));
                sw += w;
                sg += w * tv / (rho * rho);
                sr += w * rho;
            }
        }
    }
    float v0 = log(sw) / K;                                            // the soft union: 1 at a dome's middle, 0 at its rim
    float2 tv = sg / sw * (sr / sw);                                   // the union's slope: the facing dome's normal
    tv /= max(length(tv), 1.0);
    float er = N.fbm(p / ErodeKm + float2(9.1, 4.4), 4, 1.4);
    float val = (v0 - (er - 0.5) * Erode * smoothstep(0.5, 4.0, el)) * (1.0 - clear);
    float nz = sqrt(saturate(1.0 - dot(tv, tv)));
    float3 n = normalize(tv.x * float3(ht, 0.0) + tv.y * float3(-hd * ez, l) - nz * d);
    float lam = saturate((dot(n, s) + Wrap) / (1.0 + Wrap));
    float pf = 1.0 + Silver * pow(saturate(mu), 6.0) * (1.0 - nz) * (1.0 - nz);
    float lumpy = 1.0 + Detail * (er - 0.5) * 2.0 * smoothstep(0.5, 4.0, el);   // the puffs catch the light unevenly
    float sun = SunBright * (lam * pf * lumpy * (1.0 - saturate(v0) * Core) + Trans * pow(saturate(mu), 4.0) * exp(-saturate(val) * 3.0));
    float amb = AmbBright * lerp(BaseAO, 1.0, 0.5 + 0.5 * n.z);
    float3 c = lumref * (sun * float3(1.0, 0.98, 0.94) + amb * float3(0.86, 0.9, 1.0));
    float a = smoothstep(0.0, Soft, val) * (1.0 - exp(-saturate(val) * Thick - 0.5));
    a *= smoothstep(-0.3, HazeEl, el) * (0.45 + 0.55 * smoothstep(0.0, HazeTo, el));
    col = lerp(Atmo + Disk, c, a);
}
return col;"""
DOME_PHOTO = DOME_COMMON + """
float el = degrees(asin(clamp(d.z, -1.0, 1.0)));
float sunang = degrees(acos(clamp(dot(d, s), -1.0, 1.0)));
// turn the photo about the sun (Rodrigues): the direction we look up in the photo
float rr = radians(Roll);
float3 dp = d * cos(rr) + cross(s, d) * sin(rr) + s * dot(s, d) * (1.0 - cos(rr));
dp = normalize(dp);
float elp = degrees(asin(clamp(dp.z, -1.0, 1.0)));
float sel = degrees(asin(clamp(s.z, -1.0, 1.0)));
// stretch the photo's elevations so its sun (PhotoSunEl) lands on ours; the horizon and the zenith stay put
float ep = elp <= sel ? elp * PhotoSunEl / sel : PhotoSunEl + (elp - sel) * (90.0 - PhotoSunEl) / (90.0 - sel);
ep = clamp(ep, 0.05, 90.0);
float az = atan2(dp.y, dp.x), saz = atan2(s.y, s.x);
float u = PhotoSunU + Flip * (az - saz) / 6.2831853 + T * Spin / 360.0;
float2 uv = float2(u, (90.0 - ep) / 90.0);
float2 gx = ddx(uv), gy = ddy(uv);
gx.x -= round(gx.x); gy.x -= round(gy.x);                    // no seam where the panorama wraps
float4 c = Texture2DSampleGrad(Sky, SkySampler, uv, gx, gy);
float m = saturate(c.a * PhotoAmt) * smoothstep(-0.5, HorizonFade, el) * smoothstep(SunClear, SunClear + SunSoft, sunang);
// the photo's clear-sky glare against the angle from its sun, in units of its reference sky (fit to the clear side of
// the 16k photo, within 15 % from 2 to 40 degrees; it is clamped at the clamped sun's 132), falling to 1 past 40 degrees
float gp = min(132.0, 1.742 + 490.19 * exp(-sunang / 0.9) + 9.66 * exp(-sunang / 11.0));
gp = lerp(gp, 1.0, smoothstep(30.0, 50.0, sunang));
float ga = dot(Atmo, float3(0.2126, 0.7152, 0.0722)) / max(lumref, 1e-6);   // the engine sky here, same units
float dg = lerp(min(1.0, ga / gp), 1.0, smoothstep(DeglareFrom, DeglareTo, sunang));
dg = lerp(1.0, dg, Deglare);
return lerp(Atmo, c.rgb * lumref * PhotoGain * dg, m) + Disk;"""


def _tune(style):
    t = json.loads(os.environ.get("CLOUDS_TUNE", "{}") or "{}")
    if style == "a":
        p, lay, adv, dome = dict(PARAMS_A), dict(LAYER_A), dict(ADVANCED_A), dict(DOME_A)
    elif style == "stock":
        p, lay, adv, dome = dict(STOCK), dict(LAYER_STOCK), {}, {}
    elif style == "web":
        p, lay, adv, dome = {}, {}, {}, dict(DOME_WEB)
    else:
        p, lay, adv, dome = {}, {}, {}, dict(DOME_B)
    for d, k in ((p, "params"), (lay, "layer"), (adv, "advanced"), (dome, "dome")):
        d.update({kk: tuple(v) if isinstance(v, list) else v for kk, v in t.get(k, {}).items()})
    return p, lay, adv, dome


def _volumetric_material(path, main, cons, params, advanced, sun_dir, log):
    mat = ml.fresh_material(path)
    for k, v in (("material_domain", unreal.MaterialDomain.MD_VOLUME), ("blend_mode", unreal.BlendMode.BLEND_ADDITIVE),
                 ("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)):
        mat.set_editor_property(k, v)
    usage = getattr(unreal.MaterialUsage, "MATUSAGE_VOLUMETRIC_CLOUD", None)
    if usage is not None:
        mel.set_material_usage(mat, usage)
    try:
        mat.set_editor_property("used_with_volumetric_cloud", True)
    except Exception as exc:  # noqa: BLE001
        log("cloud usage flag: %s" % exc)
    g = ml.Graph(mat)
    ins = {"P": (g.expr(unreal.MaterialExpressionWorldPosition, -1600, 0), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1600, 100), ""),
           "Noise": (ml.tex_param(g, "Noise", unreal.load_asset(base.NOISE), None, -1600, 300), ""),
           "Erosion": (ml.tex_param(g, "Erosion", unreal.load_asset(base.EROSION), None, -1600, 450), ""),
           "SunDir": (g.vector("SunDir", sun_dir, -1600, 520), ""),
           "H": (g.expr(unreal.MaterialExpressionCloudSampleAttribute, -1600, 200), "NormAltitudeInLayer")}
    y = 600
    for k, v in params.items():
        if not isinstance(v, tuple):
            ins[k] = (g.scalar(k, float(v), -1600, y), "")
            y += 60
    mnode = ml.custom_node(g, main, ml.F3, ins, -900, 0, "Clouds")
    used = {k: v for k, v in ins.items() if k in ("P", "T", "Noise", "SunDir", "H") or k in cons}
    cnode = ml.custom_node(g, cons, ml.F1, used, -900, 500, "CloudsConservative")
    ext = g.mask(mnode, -500, 0)
    ao = g.expr(unreal.MaterialExpressionComponentMask, -500, 150, r=False, g=True, b=False, a=False)
    g.connect(mnode, "", ao, "")
    g.out(g.vector("Albedo", params["Albedo"], -500, -150), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(ext, unreal.MaterialProperty.MP_SUBSURFACE_COLOR)
    g.out(ao, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    adv = g.expr(unreal.MaterialExpressionVolumetricAdvancedMaterialOutput, -200, 400)
    for k, v in advanced.items():
        try:
            adv.set_editor_property(k, v)
        except Exception as exc:  # noqa: BLE001
            log("cloud advanced %s skipped: %s" % (k, exc))
    g.connect(cnode, "", adv, "ConservativeDensity")
    return ml.finish(mat)


def _stock_material(params, log):
    parent = unreal.load_asset(STOCK_PARENT)
    inst = unreal.load_asset(STOCK_INST)
    if assets.does_asset_exist(STOCK_PATH):
        mi = unreal.load_asset(STOCK_PATH)
    else:
        mi = tools.create_asset(STOCK_PATH.rsplit("/", 1)[1], "/Game/Sky", unreal.MaterialInstanceConstant,
                                unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, parent)
    mel.clear_all_material_instance_parameters(mi)
    # the engine's own instance first (its layout and noise textures, as the Environment Light Mixer's clouds use)
    for name in mel.get_texture_parameter_names(inst):
        mel.set_material_instance_texture_parameter_value(mi, name, mel.get_material_instance_texture_parameter_value(inst, name))
    for name in mel.get_scalar_parameter_names(inst):
        mel.set_material_instance_scalar_parameter_value(mi, name, mel.get_material_instance_scalar_parameter_value(inst, name))
    for name in mel.get_vector_parameter_names(inst):
        mel.set_material_instance_vector_parameter_value(mi, name, mel.get_material_instance_vector_parameter_value(inst, name))
    for k, v in params.items():
        if isinstance(v, tuple):
            ok = mel.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(*v))
        else:
            ok = mel.set_material_instance_scalar_parameter_value(mi, k, float(v))
        if not ok:
            log("stock clouds: parameter %s not set" % k)
    mel.update_material_instance(mi)
    assets.save_loaded_asset(mi)
    return mi


def _sky_texture(log):
    if not assets.does_asset_exist(SKY_TEX):
        t = unreal.AssetImportTask()
        for k, v in (("filename", SKY_EXR), ("destination_path", "/Game/Sky"), ("destination_name", SKY_TEX.rsplit("/", 1)[1]),
                     ("automated", True), ("replace_existing", True), ("save", False)):
            t.set_editor_property(k, v)
        tools.import_asset_tasks([t])
    tex = unreal.load_asset(SKY_TEX)
    for k, v in (("srgb", False), ("compression_settings", unreal.TextureCompressionSettings.TC_HDR_COMPRESSED),
                 ("lod_group", unreal.TextureGroup.TEXTUREGROUP_SKYBOX), ("address_x", unreal.TextureAddress.TA_WRAP),
                 ("address_y", unreal.TextureAddress.TA_CLAMP), ("never_stream", True)):
        try:
            tex.set_editor_property(k, v)
        except Exception as exc:  # noqa: BLE001
            log("sky texture %s: %s" % (k, exc))
    assets.save_loaded_asset(tex)
    log("sky texture %s: %dx%d" % (SKY_TEX, tex.blueprint_get_size_x(), tex.blueprint_get_size_y()))
    return tex


def _dome_material(path, code, params, sun_dir, photo, log):
    mat = ml.fresh_material(path)
    props = [("shading_model", unreal.MaterialShadingModel.MSM_UNLIT), ("two_sided", True), ("is_sky", True)]
    if path.startswith("/Game/Web/"):
        # the web's mobile renderer computes in half precision unless told: the noise lattice needs full floats
        props.append(("float_precision_mode", unreal.MaterialFloatPrecisionMode.MFPM_FULL))
    for k, v in props:
        try:
            mat.set_editor_property(k, v)
        except Exception as exc:  # noqa: BLE001
            log("dome material %s: %s" % (k, exc))
    g = ml.Graph(mat)
    disk = g.expr(unreal.MaterialExpressionSkyAtmosphereLightDiskLuminance, -1600, 300)
    ins = {"CamVec": (g.expr(unreal.MaterialExpressionCameraVectorWS, -1600, 0), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1600, 100), ""),
           "Atmo": (g.expr(unreal.MaterialExpressionSkyAtmosphereViewLuminance, -1600, 200), ""),
           "Disk": (disk, ""),
           "Ref": (g.expr(unreal.MaterialExpressionSkyAtmosphereDistantLightScatteredLuminance, -1600, 400), ""),
           "SunDir": (g.vector("SunDir", sun_dir, -1600, 500), "")}
    if photo:
        ins["Sky"] = (ml.tex_param(g, "Sky", _sky_texture(log), None, -1600, 600), "")
    elif photo is not None:
        ins["Noise"] = (ml.tex_param(g, "Noise", unreal.load_asset(base.NOISE), None, -1600, 600), "")
    y = 700
    for k, v in params.items():
        ins[k] = (g.scalar(k, float(v), -1600, y), "")
        y += 60
    node = ml.custom_node(g, code, ml.F3, ins, -900, 0, "SkyDome")
    g.out(node, unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    return ml.finish(mat)


def _dome(actors, mat, log, capture=False):
    """The sky dome, seen in the main view only; capture=True: its twin for the sky light's real-time capture only."""
    a = actors.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(0, 0, 0))
    a.set_actor_label("SkyDome_Capture" if capture else "SkyDome")
    comp = a.static_mesh_component
    comp.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
    comp.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Sphere"))   # 100 cm across
    k = DOME_RADIUS_CM / 50.0
    a.set_actor_scale3d(unreal.Vector(k, k, k))
    comp.set_material(0, mat)
    for p, v in (("cast_shadow", False), ("visible_in_real_time_sky_captures", capture), ("render_in_main_pass", not capture),
                 ("render_in_depth_pass", not capture), ("visible_in_reflection_captures", False),
                 ("affect_distance_field_lighting", False), ("affect_dynamic_indirect_lighting", False),
                 ("affect_indirect_lighting_while_hidden", False), ("visible_in_ray_tracing", False),
                 ("collision_enabled", unreal.CollisionEnabled.NO_COLLISION), ("generate_overlap_events", False)):
        try:
            comp.set_editor_property(p, v)
        except Exception as exc:  # noqa: BLE001
            log("dome %s: %s" % (p, exc))
    try:
        comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    except Exception:  # noqa: BLE001
        pass
    return a


def _cloud_actor(actors, sun, mat, layer):
    a = actors.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0))
    a.set_actor_label("Clouds")
    comp = a.get_component_by_class(unreal.VolumetricCloudComponent)
    comp.set_editor_property("material", mat)
    for k, v in layer.items():
        comp.set_editor_property(k, v)
    comp.set_editor_property("visible_in_real_time_sky_captures", False)
    return a


def add(style, actors, sun, log):
    params, layer, advanced, dome = _tune(style)
    f = sun.get_forward_vector()
    sun_dir = (-f.x, -f.y, -f.z)
    for k, v in (("cast_cloud_shadows", False), ("cast_shadows_on_clouds", True)):
        sun.set_editor_property(k, v)
    if style == "a":

        code_cons = CONSERVATIVE_A
        mat = _volumetric_material("/Game/Sky/M_Clouds_A" + VARIANT, MAIN_A, code_cons, params, advanced, sun_dir, log)

        _cloud_actor(actors, sun, mat, layer)
        _dome(actors, _dome_material("/Game/Sky/M_SkyDome_Cirrus" + VARIANT, DOME_CIRRUS, dome, sun_dir, False, log), log)
    elif style == "b":
        _dome(actors, _dome_material("/Game/Sky/M_SkyDome_Photo" + VARIANT, DOME_PHOTO, dome, sun_dir, True, log), log)
    elif style == "web":
        _dome(actors, _dome_material(WEB_DOME, DOME_WEB_CODE, dome, sun_dir, None, log), log)
    if style in ("a", "b", "web"):
        # A mesh with a sky material changes the sky light's real-time capture: it then draws only the IsSky meshes that
        # are visible in sky captures, and no longer the sky atmosphere itself (ReflectionEnvironmentRealTimeCapture.cpp).
        # The dome above is kept out of the capture, so without this twin the sky light captured no sky at all, and lit
        # the scene 5-20 % brighter with flat grey shades (PLAN.md "Photo sky B as default"). The twin draws only the
        # atmosphere, into the capture only, so the sky light sees the clear sky exactly as with no dome.
        cap = WEB_CAPTURE if style == "web" else "/Game/Sky/M_SkyDome_Capture"
        _dome(actors, _dome_material(cap, DOME_CAPTURE, {}, sun_dir, None, log), log, capture=True)
    elif style == "stock":
        _cloud_actor(actors, sun, _stock_material(params, log), layer)
    else:
        raise RuntimeError("CLOUDS=%s: unknown style (a, b, stock, web or current)" % style)
    log("clouds style %s: %s" % (style, json.dumps({"params": params, "layer": layer, "advanced": advanced, "dome": dome})))
    return None

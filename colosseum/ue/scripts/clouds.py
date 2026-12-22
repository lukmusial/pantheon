"""The clouds over the shared level (build_scene.shared_map): the game's sky.
User decision 2026-12-22 ("the clouds in the pantheon are perfect - you should use exactly the same ones for
colosseum"): with CLOUDS unset (or CLOUDS=pantheon) the Mac app draws the Pantheon's clouds, built by the script both
projects share (shared/ue/scripts/volumetric_clouds.py: the engine's cloud material, layer 2-10 km, cloud shadows from
the sun, the sky light's capture sees them), except that here the clouds cast no shade on the ground (the user,
2026-12-22: cloud shadows cost about 5.7 ms of GPU time a frame on the Mac at 1920x1080, the capture under 1 ms;
flick37 bench). COLOSSEUM_CLOUD_SHADOWS=1 builds them with the Pantheon's shade (strength 0.6). The browser version
keeps its procedural clouds (CLOUDS=web, clouds_options.py), which copy the cumulus below.

CLOUDS=current builds the cumulus this file drew from 2026-12-18 (film 7) and again from 2026-12-21 to 2026-12-22 (they
flickered in the app: its quarter-resolution clouds are reprojected from frame to frame). The photographed sky "b" of
clouds_options.py was the default from 2026-12-19 to 2026-12-21.

The cumulus ("current"): A Volumetric Cloud actor, as the Pantheon's sky
(ue/scripts/add_clouds.py there), with a material of our own for a fair summer morning over Rome: scattered
fair-weather cumulus with flat bases, and a thin, streaky higher layer above them, drifting on a light wind.

The Pantheon used the engine's m_SimpleVolumetricCloud. Its layout textures are 32 x 32 and give broad, wispy
stratocumulus here, which hid the sun (renders/clouds/trials). This material draws the cumulus from the engine's
Perlin-Worley volume noise instead (/Engine/EngineSky/VolumetricClouds), in one Custom node:
- coverage: two octaves of the noise on a flat slice, ScaleCov km a tile; Coverage is the share of sky under cloud;
- each cloud's top rises with its coverage, so the edges of a group are low and its middle towers a little;
- shape and erosion: the noise in 3D, ScaleShape and ScaleDetail km a tile;
- the high layer: the same noise stretched 5:1 along the wind, in a thin band near the top of the layer.
Everything moves with the wind (WindX, WindY m/s, game time), so the film, which runs on a fixed time step, draws
the same sky on every run. A cheap second node gives the conservative density, so the tracer skips clear sky.

Kept from the Pantheon: the sun lights the clouds and the sky atmosphere colours them. Changed: the sun casts no
cloud shadows, so the sunlit arena and the awning's shade the crowd and the fights rely on stay as they were.
CLOUDS_TUNE='{"params": {...}, "layer": {...}, "advanced": {...}}' in the environment overrides the values below.
"""
import json
import os

import unreal

import sys
# the material library is shared with the Pantheon (shared/ue/scripts/material_lib.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "ue", "scripts"))
import material_lib as ml  # noqa: E402

assets, mel, tools = ml.assets, ml.mel, ml.tools
PATH = "/Game/Sky/M_Clouds"
NOISE = "/Engine/EngineSky/VolumetricClouds/VT_PerlinWorley_Balanced"
EROSION = "/Engine/EngineSky/VolumetricClouds/T_VolumeNoiseErosion32"

# the material's parameters: scales in km, wind in m/s, densities are extinction per metre
PARAMS = dict(Coverage=0.36, CovSoft=0.10, ScaleCov=14.0, ScaleShape=4.0, ScaleDetail=1.6, DetailAmt=0.30,
              CumBand=0.55, TopMin=0.30, Density=0.04, WindX=6.0, WindY=2.5, Evolve=0.0008,
              HighLo=0.86, HighHi=0.96, HighCov=0.30, HighScale=6.0, HighDensity=0.006, SunClear=7.0, SunSoft=6.0,
              Albedo=(0.95, 0.95, 0.95))
# the layer, km above the ground (VolumetricCloudComponent)
# and the tracing: the sun's light is marched with half the samples, at most 4 km into the cloud (cost, see PLAN.md)
LAYER = dict(layer_bottom_altitude=1.3, layer_height=3.2, shadow_view_sample_count_scale=0.5, shadow_tracing_distance=4.0)
# the multiple-scattering approximation (MaterialExpressionVolumetricAdvancedMaterialOutput)
ADVANCED = dict(const_phase_g=0.6, const_phase_g2=-0.3, const_phase_blend=0.25, const_multi_scattering_contribution=0.6,
                const_multi_scattering_occlusion=0.4, const_multi_scattering_eccentricity=0.6,
                multi_scattering_approximation_octave_count=1)

COMMON = """
float3 p = P / 100000.0;                                    // km
float2 wind = float2(WindX, WindY) * T / 1000.0;            // km drifted
float2 q = p.xy - wind;
float c1 = Texture3DSampleLevel(Noise, NoiseSampler, float3(q / ScaleCov, 0.37), 0).r;
float c2 = Texture3DSampleLevel(Noise, NoiseSampler, float3(q / (ScaleCov * 0.41) + 0.53, 0.71), 0).r;
float cn = c1 * 0.7 + c2 * 0.3;
float cov = smoothstep(1.0 - Coverage - CovSoft, 1.0 - Coverage + CovSoft, cn);
// a clear patch round the sun as seen from the building, fixed in the world (the clouds dissolve as they drift in)
float sunward = dot(normalize(p), normalize(SunDir.xyz));
float clear = smoothstep(cos(radians(SunClear + SunSoft)), cos(radians(SunClear)), sunward);
cov *= 1.0 - clear;
float hc = H / CumBand;                                     // 0 at the cloud base, 1 at the highest tops
float top = lerp(TopMin, 1.0, cov);
float prof = smoothstep(0.0, 0.05, hc) * (1.0 - smoothstep(top * 0.45, top, hc));
float hh = saturate((H - HighLo) / max(HighHi - HighLo, 0.001));
float hprof = sin(hh * 3.14159);
float2 wd = normalize(float2(WindX, WindY) + 1e-4);
float2 s = float2(dot(q, wd), dot(q, float2(-wd.y, wd.x))) / float2(HighScale * 5.0, HighScale);
float hn = Texture3DSampleLevel(Noise, NoiseSampler, float3(s, 0.19), 0).r;
float hcov = smoothstep(1.0 - HighCov, 1.0 - HighCov + 0.12, hn) * hprof * ((H > HighLo && H < HighHi) ? 1.0 : 0.0) * (1.0 - clear);
"""
CONSERVATIVE = COMMON + "return cov * prof + hcov;"
MAIN = COMMON + """
float3 u = float3(q, p.z) / ScaleShape + float3(0.0, 0.0, T * Evolve);
float base = Texture3DSampleLevel(Noise, NoiseSampler, u, 0).r;
float cp = cov * prof;
float d = saturate((base - (1.0 - cp)) / max(cp, 0.001));
float e = Texture3DSampleLevel(Erosion, ErosionSampler, float3(q, p.z) / ScaleDetail + float3(0.0, 0.0, T * Evolve * 4.0), 0).r;
float er = DetailAmt * lerp(1.0, 0.5, saturate(hc));         // wispier low down, firmer tops
d = saturate((d - e * er) / max(1.0 - e * er, 0.001));
float hd = 0.0;
if (hcov > 0.0)
{
    float hn2 = Texture3DSampleLevel(Erosion, ErosionSampler, float3(s * 6.0, H * 4.0), 0).r;
    hd = saturate(hcov - hn2 * 0.6) * HighDensity;
}
float ext = d * Density + hd;
float ao = lerp(0.45, 1.0, saturate(hc / max(top, 0.05)));   // darker under the cloud: less sky from above
return float3(ext, ao, 0.0);"""


def _log(m):
    unreal.log_warning("[colosseum] " + m)


def _tuned():
    t = json.loads(os.environ.get("CLOUDS_TUNE", "{}") or "{}")
    p = dict(PARAMS)
    p.update({k: tuple(v) if isinstance(v, list) else v for k, v in t.get("params", {}).items()})
    lay = dict(LAYER)
    lay.update(t.get("layer", {}))
    adv = dict(ADVANCED)
    adv.update(t.get("advanced", {}))
    return p, lay, adv


def material(params, advanced, sun_dir):
    mat = ml.fresh_material(PATH)
    for k, v in (("material_domain", unreal.MaterialDomain.MD_VOLUME), ("blend_mode", unreal.BlendMode.BLEND_ADDITIVE),
                 ("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)):
        mat.set_editor_property(k, v)
    # without this usage the cloud renderer skips the material: nothing reaches the sky light's capture, whose
    # uninitialised cloud texture then turned the whole frame black (trial t2)
    usage = getattr(unreal.MaterialUsage, "MATUSAGE_VOLUMETRIC_CLOUD", None)
    ok = False
    if usage is not None:
        mel.set_material_usage(mat, usage)
        ok = True
    try:
        mat.set_editor_property("used_with_volumetric_cloud", True)
        ok = True
    except Exception as exc:  # noqa: BLE001
        _log("cloud usage flag: %s" % exc)
    _log("cloud usage set: %s (enum %s)" % (ok, usage))
    g = ml.Graph(mat)
    ins = {"P": (g.expr(unreal.MaterialExpressionWorldPosition, -1600, 0), ""),
           "T": (g.expr(unreal.MaterialExpressionTime, -1600, 100), ""),
           "Noise": (ml.tex_param(g, "Noise", unreal.load_asset(NOISE), None, -1600, 300), ""),
           "Erosion": (ml.tex_param(g, "Erosion", unreal.load_asset(EROSION), None, -1600, 450), "")}
    ins["SunDir"] = (g.vector("SunDir", sun_dir, -1600, 520), "")
    attr = g.expr(unreal.MaterialExpressionCloudSampleAttribute, -1600, 200)
    ins["H"] = (attr, "NormAltitudeInLayer")
    y = 600
    for k, v in params.items():
        if not isinstance(v, tuple):
            ins[k] = (g.scalar(k, float(v), -1600, y), "")
            y += 60
    main = ml.custom_node(g, MAIN, ml.F3, ins, -900, 0, "Clouds")
    skip = ("ScaleShape", "ScaleDetail", "DetailAmt", "Density", "Evolve", "HighDensity", "Erosion")
    cons = ml.custom_node(g, CONSERVATIVE, ml.F1, {k: v for k, v in ins.items() if k not in skip}, -900, 500, "CloudsConservative")
    ext = g.mask(main, -500, 0)
    ao = g.expr(unreal.MaterialExpressionComponentMask, -500, 150, r=False, g=True, b=False, a=False)
    g.connect(main, "", ao, "")
    g.out(g.vector("Albedo", params["Albedo"], -500, -150), unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(ext, unreal.MaterialProperty.MP_SUBSURFACE_COLOR)       # the extinction, in a volume material
    g.out(ao, unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    adv = g.expr(unreal.MaterialExpressionVolumetricAdvancedMaterialOutput, -200, 400)
    for k, v in advanced.items():
        try:
            adv.set_editor_property(k, v)
        except Exception as exc:  # noqa: BLE001
            _log("cloud advanced %s skipped: %s" % (k, exc))
    g.connect(cons, "", adv, "ConservativeDensity")
    return ml.finish(mat)


def add(actors, sun):
    """Spawn the sky's clouds into the open (shared) map; sun: its DirectionalLightComponent.
    The default (CLOUDS unset or "pantheon") is the Pantheon's clouds (user decision 2026-12-22); "current" the cumulus
    here (film 7). "b" is the
    photographed sky of clouds_options.py (the default 2026-12-19 to 2026-12-21, PLAN.md "Photo sky B as default"),
    "web" the browser version's procedural sky, "a" and "stock" the other skies kept from the comparison (renders/clouds2)."""
    style = os.environ.get("CLOUDS", "pantheon") or "pantheon"
    if style == "pantheon":
        import volumetric_clouds         # shared/ue/scripts, on the path since material_lib's import above
        shadows = os.environ.get("COLOSSEUM_CLOUD_SHADOWS", "0") == "1"      # off by default (the user, 2026-12-22)
        a = volumetric_clouds.add(actors, sun, _log, cloud_shadows=shadows)
        if os.environ.get("COLOSSEUM_CLOUD_CAPTURE", "1") == "0":   # a cost measurement only: the sky light without them
            a.get_component_by_class(unreal.VolumetricCloudComponent).set_editor_property("visible_in_real_time_sky_captures", False)
        _log("clouds: the Pantheon's (%s, cloud shadows %s, in the sky light's capture %s)" % (
            volumetric_clouds.MATERIAL, "on" if shadows else "off", os.environ.get("COLOSSEUM_CLOUD_CAPTURE", "1") != "0"))
        return a
    if style != "current":
        import clouds_options
        return clouds_options.add(style, actors, sun, _log)
    params, layer, advanced = _tuned()
    a = actors.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0))
    a.set_actor_label("Clouds")
    comp = a.get_component_by_class(unreal.VolumetricCloudComponent)
    f = sun.get_forward_vector()          # the way the light travels: the sun is the other way
    comp.set_editor_property("material", material(params, advanced, (-f.x, -f.y, -f.z)))
    for k, v in layer.items():
        comp.set_editor_property(k, v)
    # The sky light does not see the clouds: it keeps lighting the scene from the clear sky, as before the clouds,
    # so the arena and the awning's shade are lit as they were, and its every-frame capture need not draw them.
    comp.set_editor_property("visible_in_real_time_sky_captures", False)
    for k, v in (("cast_cloud_shadows", False), ("cast_shadows_on_clouds", True)):
        sun.set_editor_property(k, v)
    _log("clouds: " + json.dumps({"layer": layer, "params": {k: v for k, v in params.items()}, "advanced": advanced}))
    return a

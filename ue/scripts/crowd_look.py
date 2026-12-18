"""The audience's default look (build_scene.crowd_assets; CROWD_LOOK=0 builds the old capsule ghosts instead).

Real figures in real dress (blender/crowd_mh.py, on MakeHuman; before 2026-12-16 evening blender/crowd_real.py), solid
and lit like everything else in the scene (by the user's decision of 2026-12-16 the audience are people, no longer
ghosts; the names stay):

    M_Crowd       the cards. Masked and lit like the stone, so the sun, the awning's shadow and the light off the
                  marble fall on the crowd as on everything else. A card is a picture of its figure from the
                  camera's side (tools/crowd_atlas_mh.py: 12 directions x 3 heights), standing a third of a
                  metre before the seat, so the legs show before the step's edge. The picture is not played in
                  frames: the atlas holds how it moves under the figure's two small changes of pose, and the card
                  shifts it by them, each seat in its own time. Near the border between two views the next is
                  mixed in. A seat rising shows the standing picture growing from a crouch. Dress, skin and hair
                  are toned per seat. Nothing is drawn as a screen of dots: each seat hands over to its near
                  figure at once, at its own distance in a short band, and a rising figure's picture changes at once.
    M_NearGhost   the nearest figures as meshes with their own textures (one per figure; hair cards hold their
                  cover in its alpha), moved by the same two offsets (in the meshes' UV sets), their folds'
                  shade in vertex colour, masked and lit as the cards are, so the two match where one hands over
                  to the other. (Tried: see-through meshes drawing only their nearest surface. Clean, but lit
                  another way than the cards, and 8 ms at the viewpoint among the spectators.)

AColosseumCrowd places both and sets the mood over the last second (Mood0-Mood11), the crowd's clock and frame
(CrowdTime, CrowdTimeWas, CrowdFrame: the film's when it renders, so that two renders of a frame match) and the
hand-over (NearFade, NearWidth). Custom data of a card: 0 random, 1 figure,
2 yaw, 3 class, 4 azimuth, 5 size, 6 lag, 7 drop; of a near figure: 0 random, 1 class, 2 weight, 3 size, 4 yaw, 5 drop
(how much deeper than 0.44 m the step below the seat is, in metres: the legs are drawn out to it).
"""
import glob
import json
import math
import os
import shutil

import unreal

import material_lib as ml

assets = ml.assets
F1, F2, F3, F4 = (getattr(unreal.CustomMaterialOutputType, "CMOT_FLOAT%d" % i) for i in (1, 2, 3, 4))
DEST = "/Game/Runtime/Crowd"


def log(m):
    unreal.log_warning("[colosseum] " + m)


def custom(g, code, kind, inputs, x, y, more=()):
    """A custom node; more: further outputs as (name, type)."""
    e = g.expr(unreal.MaterialExpressionCustom, x, y, code=code, output_type=kind)
    pins = []
    for n in inputs:
        p = unreal.CustomInput()
        p.set_editor_property("input_name", n)
        pins.append(p)
    e.set_editor_property("inputs", pins)
    if more:
        outs = []
        for name, t in more:
            o = unreal.CustomOutput()
            o.set_editor_property("output_name", name)
            o.set_editor_property("output_type", t)
            outs.append(o)
        e.set_editor_property("additional_outputs", outs)
    for n, (src, out) in inputs.items():
        g.connect(src, out, e, n)
    return e


# How far a seat has risen to cheer (AColosseumCrowd::CheerOf): 0 seated, 1 up. Its own mix of the quick and the
# slow mood, plus the wave that runs round the cavea, against its own threshold: above it the seat is up. The
# crowd gives the mood over the last second (Mood0-Mood11, 0.1 s apart: quick, slow, the wave's angle and strength).
# Each seat reads it a little late (up to 0.45 s, its own share) and takes its own time to rise or sit (0.3-0.6 s):
# how far it has gone is how long ago its mood passed its threshold, against that time (the samples are searched
# for the crossing, the mood running straight between them). So a blow brings the seats up one after another,
# every rise takes the seat's own time whatever the mood does, and under a steady mood nobody is caught half way.
# (Before 2026-12-18: the mood now against the mood 0.6 s ago, the same for all; after a jump in the mood a seat
# could go from seated to standing in a frame or two.) At the arena's resting excitement (0.1) everyone sits; at
# 0.9 all are up but those who never rise.
MOOD_SAMPLES, MOOD_STEP = 12, 0.1
CHEER_HLSL = """
float thr = frac(Rnd * 31.7);
float4 Hs[12] = {H0, H1, H2, H3, H4, H5, H6, H7, H8, H9, H10, H11};
float hDelay = 0.45 * frac(Rnd * 37.3 + 0.13), hRise = 0.30 + 0.30 * frac(Rnd * 59.1 + 0.71);
float hK = clamp(hDelay / 0.1, 0.0, 10.999);
int hI = int(hK);
float4 hL = Hs[hI], hU = Hs[hI + 1];
float hPrevA = hDelay;
float hPrevM = lerp((lerp(hL.x, hL.y, Lag) - 0.1) * 1.28 + hL.w * pow(saturate(cos(Az - hL.z)), 10.0),
                    (lerp(hU.x, hU.y, Lag) - 0.1) * 1.28 + hU.w * pow(saturate(cos(Az - hU.z)), 10.0), hK - hI);
bool hAbove = hPrevM > thr;
float hTau = -1.0;
for (int hk = 1; hk < 12; ++hk)
{
    float hA = hk * 0.1;
    if (hA <= hPrevA)
    {
        continue;
    }
    float4 hS = Hs[hk];
    float hM = (lerp(hS.x, hS.y, Lag) - 0.1) * 1.28 + hS.w * pow(saturate(cos(Az - hS.z)), 10.0);
    if ((hM > thr) != hAbove)
    {
        hTau = hPrevA + (thr - hPrevM) / (hM - hPrevM) * (hA - hPrevA) - hDelay;
        break;
    }
    hPrevA = hA;
    hPrevM = hM;
}
float cheer = hTau < 0.0 ? (hAbove ? 1.0 : 0.0) : (hAbove ? saturate(hTau / hRise) : 1.0 - saturate(hTau / hRise));
// one in five keeps his seat whatever happens, of the senators one in three
cheer *= frac(Rnd * 13.9 + 0.47) < (Cls < 0.5 ? 0.34 : 0.22) ? 0.0 : 1.0;
"""


def mood_inputs(g, x, y):
    """The mood's samples for CHEER_HLSL, as custom node inputs H0-H11 (AColosseumCrowd sets Mood0-Mood11)."""
    return {"H%d" % k: (g.vector("Mood%d" % k, (0.15, 0.15, 0.0), x, y + 60 * k), "RGBA") for k in range(MOOD_SAMPLES)}


# The swap between sitting and standing: at cheer 0.3, early in the seat's own rise (0.3-0.6 s, after its own delay:
# CHEER_HLSL), the seated picture or mesh gives way to the standing one, which then grows from a crouch to its height.
# It is one frame a seat, but the seats come up one after another. (Tried 2026-12-18: a dissolve over cheer 0.15-0.45
# in a per-frame noise; on the near figures, 2.5-8 m off in the fly-over, it read as a spray of dots for 3-4 frames,
# film 6 at 92.2 s. The noise and the 0/1 form are kept, so a dissolve is one line away.)
SWAP_HLSL = "(%s > 0.30 ? 1.0 : 0.0)"

# A rising figure: early in the rise the seated picture (or mesh) gives way to the standing one, which then grows
# from a crouch (0.74 of its height, the seated figure's) to its full height, feet on the step below the seat.
GROW_HLSL = "lerp(0.74, 1.0, smoothstep(0.3, 1.0, %s))"

# The dress and the skin by class (0 senator, 1 knight, 2 citizen in the toga, 3 tunic, 4 dark cloak, 5 woman,
# 6 standing room) and seat. The textures hold the cloth as plain wool (0.80, 0.78, 0.72) and the skin mid-toned;
# Dress says what a pixel is: 0 hair, 0.2 skin, 0.4 a thing that keeps its colour (shoes, the purple stripes, the
# eyes), 0.7 the garment, 1 the outer garment (tools/crowd_atlas_mh.py: DRESS; neighbours in this order are
# neighbours on the figure, so a pixel mixed of two gets a tone between theirs). Hair is mid grey in the textures and takes its colour here: black, dark brown,
# brown, light brown, grey, white or red-brown by seat. Togas are undyed wool, a shade below the marble: off-white, cream or grey-white,
# each a little lighter or darker; tunics undyed, brown, dull red, ochre, grey-blue, green; the cloaks of the poor
# dark; the women's stola and palla in two of saffron, rose, violet, sea green, sky, white. Skin runs from fair
# to dark olive.
DRESS_HLSL = """
float h1 = frac(Rnd * 53.0), h2 = frac(Rnd * 97.3 + 0.41), h3 = frac(Rnd * 193.7 + 0.73), h4 = frac(Rnd * 29.3 + 0.19);
float3 woolA = h3 < 0.40 ? float3(0.62, 0.58, 0.50) : (h3 < 0.75 ? float3(0.64, 0.55, 0.40) : float3(0.53, 0.53, 0.51));
float3 woolB = h1 < 0.40 ? float3(0.58, 0.54, 0.46) : (h1 < 0.75 ? float3(0.60, 0.51, 0.37) : float3(0.50, 0.50, 0.48));
float3 garment = woolA * (0.88 + 0.20 * h1);
float3 outer = woolB * (0.82 + 0.28 * h2);
if (Cls > 4.5 && Cls < 5.5)
{
    float t = h2 * 6.0, u = h3 * 6.0;
    garment = t < 1.0 ? float3(0.80, 0.52, 0.14) : t < 2.0 ? float3(0.70, 0.30, 0.32) : t < 3.0 ? float3(0.42, 0.25, 0.50) :
              t < 4.0 ? float3(0.25, 0.48, 0.40) : t < 5.0 ? float3(0.34, 0.48, 0.68) : float3(0.72, 0.68, 0.62);
    outer = u < 1.0 ? float3(0.60, 0.26, 0.28) : u < 2.0 ? float3(0.70, 0.66, 0.60) : u < 3.0 ? float3(0.30, 0.42, 0.60) :
            u < 4.0 ? float3(0.72, 0.48, 0.14) : u < 5.0 ? float3(0.38, 0.23, 0.45) : float3(0.24, 0.42, 0.36);
}
else if (Cls > 3.5 && Cls < 4.5)
{
    garment = float3(0.42, 0.36, 0.28) * (0.7 + 0.5 * h1);
    outer = float3(0.15, 0.12, 0.10) * (0.7 + 0.9 * h2);
}
else if (Cls > 2.5)
{
    float t = h2 * 6.0;
    garment = t < 1.0 ? float3(0.55, 0.47, 0.36) : t < 2.0 ? float3(0.36, 0.25, 0.17) : t < 3.0 ? float3(0.45, 0.16, 0.12) :
              t < 4.0 ? float3(0.58, 0.44, 0.20) : t < 5.0 ? float3(0.30, 0.36, 0.42) : float3(0.28, 0.35, 0.22);
    garment *= 0.75 + 0.5 * h1;
    outer = float3(0.20, 0.16, 0.13) * (0.7 + 0.8 * h3);
}
float3 wool = float3(0.80, 0.78, 0.72);
float3 skin = lerp(float3(1.14, 1.10, 1.06), float3(0.58, 0.54, 0.50), h4 * h4);
float h5 = frac(Rnd * 71.9 + 0.31), h6 = frac(Rnd * 157.3 + 0.57);
float3 hairTone = h5 < 0.26 ? float3(0.032, 0.027, 0.023) : h5 < 0.56 ? float3(0.055, 0.036, 0.023) : h5 < 0.76 ? float3(0.110, 0.070, 0.040) :
                  h5 < 0.85 ? float3(0.190, 0.125, 0.070) : h5 < 0.93 ? float3(0.270, 0.260, 0.250) : h5 < 0.96 ? float3(0.440, 0.430, 0.410) :
                  float3(0.190, 0.085, 0.040);
float3 hair = hairTone * (2.0 * (0.85 + 0.3 * h6));
float3 tint = Dress < 0.2 ? lerp(hair, skin, smoothstep(0.55, 1.0, Dress * 5.0)) :      // hair's tone holds far towards the skin: see DRESS
              Dress < 0.4 ? lerp(skin, float3(1.0, 1.0, 1.0), Dress * 5.0 - 1.0) :
              Dress < 0.7 ? lerp(float3(1.0, 1.0, 1.0), garment / wool, (Dress - 0.4) / 0.3) : lerp(garment / wool, outer / wool, (Dress - 0.7) / 0.3);
"""

# Half of those not in a toga are their figure's mirror image (AColosseumCrowd does the same to the near meshes).
MIRROR_HLSL = "float mir = (Cls > 2.5 && frac(Rnd * 5.37 + 0.11) > 0.5) ? -1.0 : 1.0;\n"

# The two weights of a figure's offsets: slow and each seat's own while it sits, quick while it cheers.
SWAY_HLSL = """
float q1 = frac(Rnd * 7.13), q2 = frac(Rnd * 11.71);
float w1 = Stands > 0.5 ? sin(T * (5.2 + 2.6 * q1) + q2 * 6.28) : sin(T * (0.45 + 0.5 * q1) + q2 * 6.28);
float w2 = Stands > 0.5 ? sin(T * (7.1 + 2.2 * q2) + q1 * 6.28) : sin(T * (0.70 + 0.6 * q2) + q1 * 6.28 + 1.3);
"""


def seat_hlsl(lay):
    """What a card's corners work out about its seat, once, for its pixels: where the camera stands round the figure
    (af: in views, el: degrees up), how much the seat cheers, how far the hand-over has gone (fade), and how wide
    the band is in which one view is mixed into the next (band, in views)."""
    return CHEER_HLSL + MIRROR_HLSL + """
float cy = cos(Yaw), sy = sin(Yaw);
float3 mid = Piv + float3(cy * 26.0, sy * 26.0, 35.0) * Size;
float3 toCam = Cam - mid;
float dist = length(toCam);
float3 L = float3(toCam.x * cy + toCam.y * sy, -toCam.x * sy + toCam.y * cy, toCam.z) / max(dist, 1.0);
float af = (atan2(L.y * mir, L.x) * 57.29578 + (frac(Rnd * 61.7) - 0.5) * 12.0) / %(step).1f;
float el = asin(clamp(L.z, -1.0, 1.0)) * 57.29578 + (frac(Rnd * 83.1) - 0.5) * 8.0;
// the hand-over: each seat changes from card to mesh at once, at its own distance within the band (the mesh's
// material makes the same test on the same pivot), so nothing dissolves in dots
float fade = length(Cam - Piv) > Near + Wd * frac(Rnd * 41.3 + 0.27) ? 1.0 : 0.0;
float band = 0.05;
""" % dict(step=360.0 / lay["az"])


def pick_hlsl(lay):
    """From af, el, cheer: the nearest view (a0, e0), the card's own frame q and its axes (right0, up0)."""
    f0, f1 = lay["frames"]["0"], lay["frames"]["1"]
    e = lay["elevations"]
    return """
float a0 = floor(af + 0.5);
float e0 = el < %(lo).1f ? 0.0 : (el < %(hi).1f ? 1.0 : 2.0);
float roof = Cls > 5.5 ? 1.0 : 0.0;
float q = (cheer > 0.002 || roof > 0.5) ? 1.0 : 0.0;       // the standing figure's card as soon as the seat begins to rise
float2 sizeQ = q > 0.5 ? float2(%(w1)f, %(h1)f) : float2(%(w0)f, %(h0)f);
float2 centreQ = q > 0.5 ? float2(%(cf1)f, %(cu1)f) : float2(%(cf0)f, %(cu0)f);
float drop = roof > 0.5 ? 0.0 : Drop;
sizeQ.y += max(drop, 0.0);
centreQ.y -= max(drop, 0.0) * 0.5;
float3 elevCos = float3(%(c0)f, %(c1)f, %(c2)f), elevSin = float3(%(s0)f, %(s1)f, %(s2)f);
float ang0 = a0 * %(step_rad)f;
float ca0 = cos(ang0), sa0 = sin(ang0), ce0 = elevCos[int(e0)], se0 = elevSin[int(e0)];
float3 right0 = float3(sa0 * mir, -ca0, 0.0), up0 = float3(-se0 * ca0, -se0 * sa0 * mir, ce0);       // a mirror image's picture runs the other way
""" % dict(lo=(e[0] + e[1]) / 2.0, hi=(e[1] + e[2]) / 2.0, step_rad=6.2831853 / lay["az"],
           w0=f0["size"][0], h0=f0["size"][1], w1=f1["size"][0], h1=f1["size"][1], cf0=f0["centre"][0], cu0=f0["centre"][1],
           cf1=f1["centre"][0], cu1=f1["centre"][1],
           c0=math.cos(math.radians(e[0])), c1=math.cos(math.radians(e[1])), c2=math.cos(math.radians(e[2])),
           s0=math.sin(math.radians(e[0])), s1=math.sin(math.radians(e[1])), s2=math.sin(math.radians(e[2])))


def card_material(lay, tn, tc, tm):
    mat = ml.fresh_material("/Game/Runtime/M_Crowd")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("tangent_space_normal", False)
    mat.set_editor_property("opacity_mask_clip_value", 0.5)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = ml.Graph(mat)
    rnd, fig, yaw, cls, az, size, lag, drop = [g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1900, 100 * i, data_index=i, const_default_value=d)
                                               for i, d in enumerate((0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.5, 0.0))]
    cam = g.expr(unreal.MaterialExpressionCameraPositionWS, -1900, 800)
    piv = g.expr(unreal.MaterialExpressionObjectPositionWS, -1900, 880)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -1900, 960)
    t = g.scalar("CrowdTime", 0.0, -1900, 1040)              # the crowd's clock: the film's when it renders (AColosseumCrowd)
    frame = g.scalar("CrowdFrame", 0.0, -1900, 1300)
    seat = {"Rnd": (rnd, ""), "Yaw": (yaw, ""), "Az": (az, ""), "Size": (size, ""), "Lag": (lag, ""), "Cam": (cam, ""), "Piv": (piv, ""), "Cls": (cls, ""), "Drop": (drop, ""),
            "Near": (g.scalar("NearFade", 250.0, -1650, 540), ""), "Wd": (g.scalar("NearWidth", 500.0, -1650, 600), "")}
    seat.update(mood_inputs(g, -2150, 100))
    about = seat_hlsl(lay)
    # The card's corners: the picture's plane in the nearest view's frame, a third of a metre before the seat on the
    # camera's side. From the arena that is before the step's edge, so the legs show down to the feet on the step
    # below; from behind it is still before the next riser. (Tried: the plane a metre out and every pixel pushed back
    # to the figure's surface. Right at every angle, but it turns off the early depth test and cost 13 ms.)
    # Over the last 3 m before the hand-over the plane comes back to the seat, so that the picture covers the near
    # figure's place when it takes over (a plane a third of a metre out puts the heads up to 15 cm off). There the
    # seat's stone hid the picture's legs: a seat showed a bust and then, at the hand-over, a whole figure with its
    # legs (the user on film 6, the low pass at 93 s: "their legs appear all of a sudden"). So each lower corner is
    # drawn forward along its ray from the camera, which keeps it at the same place in the picture, by as much as
    # takes it out of the stone: up over the seat's top, or forward past its edge 0.30 m before the seat, whichever is
    # less. The upper corners stay, so the head and body are as before and nothing comes before the row in front.
    rel = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1900, 1120), piv, -1650, 1120)
    wpo = custom(g, about + pick_hlsl(lay) + """
float ramp = saturate((dist - Near) / (Wd + 300.0));
float2 toward = normalize(L.xy + float2(1e-4, 0.0)) * 0.33 * ramp;    // none where the near figure takes over
float3 p = float3(centreQ.x + toward.x, toward.y, centreQ.y) + right0 * ((UV.x - 0.5) * sizeQ.x) + up0 * ((0.5 - UV.y) * sizeQ.y);
float pull = Legs * max(0.0, min((0.05 - p.z) / max(L.z, 0.05), 0.33 * (1.0 - ramp) / max(length(L.xy), 0.3)));
p *= 100.0 * Size;
float3 w = float3(p.x * cy - p.y * sy, p.x * sy + p.y * cy, p.z);
float3 toEye = Cam - Piv - w;
float dv = max(length(toEye), 1.0);
w += toEye * (min(pull * 100.0 * Size, 0.5 * dv) / dv);
return w - R;""", F3, dict(seat, UV=(uv, ""), R=(rel, ""), Legs=(g.scalar("Legs", 1.0, -1650, 1200), "")), -1200, 1100)
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    # worked out at the corners, carried to the pixels
    carried = []
    for i, (code, kind, extra) in enumerate((("return float4(af, el, cheer, fade);", F4, {}), ("return float4(cy, sy, Rnd, band);", F4, {}))):
        v = custom(g, about + code, kind, dict(seat, **extra), -1200, 100 + 260 * i)
        vi = g.expr(unreal.MaterialExpressionVertexInterpolator, -900, 100 + 260 * i)
        g.connect(v, "", vi, "VS")
        carried.append(vi)
    linear, colour = unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR
    f0, f1 = lay["frames"]["0"], lay["frames"]["1"]
    values = dict(cw0=float(f0["cell"][0]), ch0=float(f0["cell"][1]), cw1=float(f1["cell"][0]), ch1=float(f1["cell"][1]), cols0=float(f0["cols"]),
                  cols1=float(f1["cols"]), top1=float(f1["top"]), views=float(lay["views"]), aw=float(lay["atlas"][0]), ah=float(lay["atlas"][1]),
                  move=lay["move"], variants=float(lay["variants"]), first_roof=float(lay["variants"] - lay["roof"]), az=float(lay["az"]),
                  w0=f0["size"][0], h0=f0["size"][1], w1=f1["size"][0], h1=f1["size"][1], cf0=f0["centre"][0], cu0=f0["centre"][1],
                  cf1=f1["centre"][0], cu1=f1["centre"][1], lo=(lay["elevations"][0] + lay["elevations"][1]) / 2.0,
                  hi=(lay["elevations"][1] + lay["elevations"][2]) / 2.0, step_rad=6.2831853 / lay["az"])
    head = """
float af = A.x, el = A.y, cheer = A.z, fade = A.w, cy = B.x, sy = B.y, Rnd = B.z, band = B.w;
""" + MIRROR_HLSL + pick_hlsl(lay) + """
float fr = Frame;                       // the crowd's frame (the film's when it renders), 0-172
float n0 = InterleavedGradientNoise(Parameters.SvPosition.xy, fr);
float n2 = InterleavedGradientNoise(Parameters.SvPosition.xy + 71.3, fr + 91.0);
// the view: near the border between two views the next one is mixed in, up to half and half at the border itself
// (each seat's borders lie at its own angles). A screen of dots did this before and read as a net over the heads.
float aside = af - a0;
float wA = saturate((abs(aside) - 0.5 + band) / (2.0 * band));
float toLo = el - (%(lo).1f), toHi = el - (%(hi).1f);
float eside = abs(toLo) < abs(toHi) ? toLo : toHi;
float eOther = abs(toLo) < abs(toHi) ? (toLo < 0.0 ? 1.0 : 0.0) : (toHi < 0.0 ? 2.0 : 1.0);
float wE = saturate((band * 30.0 - abs(eside)) / (band * 60.0));
float wB = max(wA, wE);
float aB = wA >= wE ? a0 + (aside > 0.0 ? 1.0 : -1.0) : a0;
float eB = wA >= wE ? e0 : eOther;
// sitting or standing: early in the rise the seated picture gives way to the standing one (SWAP_HLSL; the
// standing card holds both), which then grows from a crouch to its height
float stands = n0 < SWAP ? 1.0 : 0.0;
float t = max(stands, roof);
float slot = stands > 0.5 ? Fig : (roof > 0.5 ? %(variants).1f + Fig - %(first_roof).1f : Fig);
float2 sizeT = t > 0.5 ? float2(%(w1)f, %(h1)f) : float2(%(w0)f, %(h0)f);
float2 centreT = t > 0.5 ? float2(%(cf1)f, %(cu1)f) : float2(%(cf0)f, %(cu0)f);
float2 planeQ = float2((UV.x - 0.5) * sizeQ.x, (0.5 - UV.y) * sizeQ.y);
float3 shift = float3(centreQ.x - centreT.x, 0.0, centreQ.y - centreT.y);
float2 planeT = float2(planeQ.x + dot(shift, right0), planeQ.y + dot(shift, up0));
// the seat's step lies Drop lower than the figures' 0.44 m: a seated figure's legs are drawn out to it, a standing
// figure stands that much lower
float zf = planeT.y + centreT.y;
zf = t > 0.5 ? (roof > 0.5 ? zf : zf + drop) : (zf < 0.0 ? zf * 0.44 / (0.44 + drop) : zf);
planeT.y = zf - centreT.y;
if (stands > 0.5 && roof < 0.5)
{
    float feet = -0.45 - centreT.y;
    planeT.y = feet + (planeT.y - feet) / (GROW);
}
float2 uvT = float2(planeT.x / sizeT.x + 0.5, 0.5 - planeT.y / sizeT.y);
float inside = (uvT.x > 0.0 && uvT.x < 1.0 && uvT.y > 0.0 && uvT.y < 1.0) ? 1.0 : 0.0;
uvT.x = mir < 0.0 ? 1.0 - uvT.x : uvT.x;
float2 cell = t > 0.5 ? float2(%(cw1)f, %(ch1)f) : float2(%(cw0)f, %(ch0)f);
float cols = t > 0.5 ? %(cols1)f : %(cols0)f;
float top = t > 0.5 ? %(top1)f : 0.0;
float2 atlas = float2(%(aw)f, %(ah)f);
float2 k = sizeQ / sizeT * cell / atlas;
float2 gx = ddx(UV) * k, gy = ddy(UV) * k;
float2 edge = 0.6 / cell;
// the picture moves under the figure's two offsets, in the seat's own time
float Stands = stands;
""" % values
    head = head.replace("GROW", GROW_HLSL % "cheer").replace("SWAP", SWAP_HLSL % "cheer")
    # one view of the figure (AZ, EL: which), moved, with its direction in the figure's frame
    view = """
float i@ = slot * %(views)f + EL * %(az).1f + fmod(fmod(AZ, %(az).1f) + %(az).1f, %(az).1f);
float2 origin@ = float2(fmod(i@, cols) * cell.x, top + floor(i@ / cols) * cell.y);
float2 uv@ = (origin@ + clamp(uvT, edge, 1.0 - edge) * cell) / atlas;
float4 mv@ = (Texture2DSampleGrad(Tm, TmSampler, uv@, gx, gy) - 0.5) * (2.0 * %(move)f);
uv@ = (origin@ + clamp(uvT - float2(w1 * mv@.r + w2 * mv@.b, w1 * mv@.g + w2 * mv@.a), edge, 1.0 - edge) * cell) / atlas;
float4 nd@ = Texture2DSampleGrad(Tn, TnSampler, uv@, gx, gy);
float4 cd@ = Texture2DSampleGrad(Tc, TcSampler, uv@, gx, gy);
float2 d@ = nd@.rg * 2.0 - 1.0;
float vang@ = AZ * %(step_rad)f;
float vca@ = cos(vang@), vsa@ = sin(vang@), vce@ = elevCos[int(EL)], vse@ = elevSin[int(EL)];
float3 nl@ = float3(vsa@, -vca@, 0.0) * d@.x + float3(-vse@ * vca@, -vse@ * vsa@, vce@) * d@.y
             + float3(vce@ * vca@, vce@ * vsa@, vse@) * sqrt(saturate(1.0 - dot(d@, d@)));
"""
    mid = (view.replace("AZ", "a0").replace("EL", "e0").replace("@", "0") + """
float4 cd = cd0;
float3 nl = nl0;
float cover = nd0.a;
[branch] if (wB > 0.004)
{""" + view.replace("AZ", "aB").replace("EL", "eB").replace("@", "1") + """
    float k0 = nd0.a * (1.0 - wB), k1 = nd1.a * wB, ks = max(k0 + k1, 1e-4);
    cd = float4((cd0.rgb * k0 + cd1.rgb * k1) / ks, k0 >= k1 ? cd0.a : cd1.a);
    nl = nl0 * k0 + nl1 * k1;
    cover = lerp(nd0.a, nd1.a, wB);
}
float Dress = cd.a;
""") % values
    tail = """
float3 base = cd.rgb * tint;
nl.y *= mir;
Normal = normalize(float3(nl.x * cy - nl.y * sy, nl.x * sy + nl.y * cy, nl.z) + float3(0.0, 0.0, 1e-4));
// whole inside the figure; the card gives way to the near figure over the hand-over's band
// the edge is kept one pixel wide at any distance (the atlas's smaller copies blur the cover)
float sharp = saturate((cover - 0.5) / max(fwidth(cover), 0.04) + 0.5);
Mask = sharp * inside * fade * (Solid > 0.999 ? 1.0 : (n0 < Solid ? 1.0 : 0.0));
return base;"""
    body = head + SWAY_HLSL + mid + DRESS_HLSL + tail
    inputs = {"A": (carried[0], ""), "B": (carried[1], ""), "Fig": (fig, ""), "Cls": (cls, ""), "UV": (uv, ""), "T": (t, ""), "Drop": (drop, ""), "Frame": (frame, ""),
              "Tn": (g.expr(unreal.MaterialExpressionTextureObject, -900, 700, texture=tn, sampler_type=linear), ""),
              "Tc": (g.expr(unreal.MaterialExpressionTextureObject, -900, 780, texture=tc, sampler_type=colour), ""),
              "Tm": (g.expr(unreal.MaterialExpressionTextureObject, -900, 860, texture=tm, sampler_type=linear), ""),
              "Solid": (g.scalar("Solid", 1.0, -900, 940), "")}
    main = custom(g, body, F3, inputs, -500, 300, more=(("Normal", F3), ("Mask", F1)))
    g.out(main, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(main, unreal.MaterialProperty.MP_NORMAL, "Normal")
    g.out(main, unreal.MaterialProperty.MP_OPACITY_MASK, "Mask")
    g.out(g.const(0.9, -200, 800), unreal.MaterialProperty.MP_ROUGHNESS)
    g.out(g.const(0.15, -200, 860), unreal.MaterialProperty.MP_SPECULAR)
    return ml.finish(mat)


def near_material(colour_default):
    mat = ml.fresh_material("/Game/Runtime/M_NearGhost")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    # two-sided: a mirror image's triangles wind the other way, and an instance cannot say so to the culling; the
    # cloth is one sheet. The normal is given in world space from the mesh's own (turned and mirrored here as the
    # instance is), which the engine does not flip for back faces.
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("tangent_space_normal", False)
    mat.set_editor_property("opacity_mask_clip_value", 0.5)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = ml.Graph(mat)
    rnd, cls, weight, size, yaw, drop = [g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1600, 100 * i, data_index=i, const_default_value=d)
                                         for i, d in enumerate((0.0, 0.0, 1.0, 1.0, 0.0, 0.0))]
    # the crowd's clock (the film's when it renders); the frame before for the motion vectors, as the engine's Time gives them
    t = g.expr(unreal.MaterialExpressionPreviousFrameSwitch, -1600, 620)
    g.connect(g.scalar("CrowdTime", 0.0, -1850, 600), "", t, "CurrentFrame")
    g.connect(g.scalar("CrowdTimeWas", 0.0, -1850, 660), "", t, "PreviousFrame")
    state = g.scalar("State", 0.0, -1600, 700)
    uvs = [g.expr(unreal.MaterialExpressionTextureCoordinate, -1600, 780 + 70 * i, coordinate_index=i) for i in range(4)]
    piv = g.expr(unreal.MaterialExpressionObjectPositionWS, -1600, 1100)
    to_cam = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionCameraPositionWS, -1600, 1180), piv, -1350, 1140)
    rel = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1600, 1260), piv, -1350, 1260)
    # the two offsets (metres, the figure's frame with y to its left) from UV sets 1-3, swung in the seat's own time;
    # a standing figure early in its rise is lower (it grows from a crouch, feet on the step below the seat); the
    # seat's step lies Drop lower than the figures' 0.44 m: seated, the legs are drawn out to it, standing, the
    # figure stands that much lower
    wpo = custom(g, "float Stands = State;" + SWAY_HLSL + MIRROR_HLSL + """
float3 o = float3(A.x, A.y, B.x) * w1 + float3(B.y, C.x, C.y) * w2;
o = float3(o.x, -o.y * mir, o.z) * 100.0 * Size;
float cy = cos(Yaw), sy = sin(Yaw);
float roof = Cls > 5.5 ? 1.0 : 0.0;
float grow = (State > 0.5 && roof < 0.5) ? GROW : 1.0;
float dz = roof > 0.5 ? 0.0 : (State > 0.5 ? -Drop * 100.0 * Size : min(P.z, 0.0) * Drop / 0.44);
return float3(o.x * cy - o.y * sy, o.x * sy + o.y * cy, o.z + (P.z + 45.0 * Size) * (grow - 1.0) + dz);""".replace("GROW", GROW_HLSL % "Wt"), F3,
                 {"A": (uvs[1], ""), "B": (uvs[2], ""), "C": (uvs[3], ""), "Rnd": (rnd, ""), "T": (t, ""), "State": (state, ""), "Size": (size, ""),
                  "Yaw": (yaw, ""), "Cls": (cls, ""), "Wt": (weight, ""), "P": (rel, ""), "Drop": (drop, "")}, -1000, 760)
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    tc = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1350, 0, parameter_name="Colour", texture=colour_default,
                sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    shade = g.expr(unreal.MaterialExpressionVertexColor, -1350, 200)
    # What a texel is (blender/crowd_mh.py): hair cards hold their cover below 0.15, 0.2 skin, 0.3 the eyes (their
    # own colour, wet), 0.4 a thing of its own colour, 0.7 the garment, 1 the outer garment. The texture is unshaded:
    # the folds' and hollows' shade is in the vertex colour, as the cards have it in their pictures.
    base = custom(g, """
float Dress = Paint < 0.16 ? 0.0 : (Paint < 0.35 && Paint > 0.25 ? 0.4 : Paint);
""" + DRESS_HLSL + """
float wet = Paint < 0.35 && Paint > 0.25 ? 1.0 : 0.0;
Rough = lerp(0.9, 0.18, wet);
Spec = lerp(0.15, 0.5, wet);
return Col * tint * (%f + %f * Ao);""" % (0.42, 0.58), F3,
                  {"Col": (tc, "RGB"), "Paint": (tc, "A"), "Cls": (cls, ""), "Rnd": (rnd, ""), "Ao": (shade, "R")}, -900, 0,
                  more=(("Rough", F1), ("Spec", F1)))
    g.out(base, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(base, unreal.MaterialProperty.MP_ROUGHNESS, "Rough")
    g.out(base, unreal.MaterialProperty.MP_SPECULAR, "Spec")
    # the mesh's own normal, turned and mirrored as the instance is, worked out at the corners
    nlocal = g.expr(unreal.MaterialExpressionPreSkinnedNormal, -1600, 420)
    nturn = custom(g, MIRROR_HLSL + "float3 n = N; n.y *= mir; float cy = cos(Yaw), sy = sin(Yaw);"
                      "return normalize(float3(n.x * cy - n.y * sy, n.x * sy + n.y * cy, n.z));", F3,
                   {"N": (nlocal, ""), "Yaw": (yaw, ""), "Cls": (cls, ""), "Rnd": (rnd, "")}, -1200, 420)
    ni = g.expr(unreal.MaterialExpressionVertexInterpolator, -900, 420)
    g.connect(nturn, "", ni, "VS")
    normal = custom(g, "return normalize(N + float3(0.0, 0.0, 1e-5));", F3, {"N": (ni, "")}, -700, 420)
    g.out(normal, unreal.MaterialProperty.MP_NORMAL)
    # The cover: the hair cards' from the texture; the figure takes over from its card at once, at the seat's own
    # distance in the hand-over's band (the card makes the same test); early in a rise the mesh at rest gives way
    # to the standing one (SWAP_HLSL, as the card; the weight is how far the seat has risen, or for the mesh at rest
    # how far it has not). Solid can thin the whole figure, FeetLow its feet.
    mask = custom(g, """
float fr = Frame;
float n0 = InterleavedGradientNoise(Parameters.SvPosition.xy, fr);
float hair = Paint < 0.16 ? saturate(Paint / 0.15) : 1.0;
float near = length(C) <= Near + Wd * frac(Rnd * 41.3 + 0.27) ? 1.0 : 0.0;
float up = State > 0.5 ? Wt : 1.0 - Wt;
float swap = SWAP;
float risen = State > 0.5 ? (n0 < swap ? 1.0 : 0.0) : (n0 < swap ? 0.0 : 1.0);
float thin = Solid * lerp(FeetLow, 1.0, saturate((P.z + 44.0) / 40.0));
return hair * near * risen * (thin > 0.999 ? 1.0 : (n0 < thin ? 1.0 : 0.0));""".replace("SWAP", SWAP_HLSL % "up"), F1,
                  {"Frame": (g.scalar("CrowdFrame", 0.0, -1350, 1880), ""), "C": (to_cam, ""), "P": (rel, ""), "Wt": (weight, ""), "State": (state, ""), "Rnd": (rnd, ""), "Paint": (tc, "A"),
                   "Solid": (g.scalar("Solid", 1.0, -1350, 1580), ""), "FeetLow": (g.scalar("FeetLow", 1.0, -1350, 1700), ""),
                   "Near": (g.scalar("NearFade", 250.0, -1350, 1760), ""), "Wd": (g.scalar("NearWidth", 500.0, -1350, 1820), "")}, -900, 1300)
    g.out(mask, unreal.MaterialProperty.MP_OPACITY_MASK)
    return ml.finish(mat)


def texture(import_files, path, srgb):
    name = os.path.splitext(os.path.basename(path))[0]
    tex = import_files([path], DEST, texture=True)[name]
    if not tex:
        raise RuntimeError("not imported: " + path)
    tex.set_editor_property("srgb", srgb)
    tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_BC7)
    tex.set_editor_property("never_stream", True)
    assets.save_loaded_asset(tex)
    return tex


def import_meshes(files):
    """The near figures, with their own normals (the hair cards' lean outwards) and their shade in vertex colour."""
    tasks = []
    for f in files:
        t = unreal.AssetImportTask()
        for k, v in (("filename", f), ("destination_path", DEST), ("automated", True), ("replace_existing", True), ("save", True)):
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
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    return {os.path.splitext(os.path.basename(f))[0]: unreal.load_asset(DEST + "/" + os.path.splitext(os.path.basename(f))[0]) for f in files}


def build(root, import_files):
    """Everything the full look needs: atlases, the card with its material, the near figures with theirs."""
    full = os.path.join(root, "assets", "crowd", "full")
    state = os.path.join(full, "state")
    if os.path.exists(state) and open(state).read().strip() == "building":
        raise RuntimeError("the audience's figures are being rebuilt (tools/crowd_build.sh): build the crowd when it has finished")
    lay = json.load(open(os.path.join(full, "atlas.json")))
    tn = texture(import_files, os.path.join(full, "atlas_n.png"), False)
    tc = texture(import_files, os.path.join(full, "atlas_c.png"), True)
    tm = texture(import_files, os.path.join(full, "atlas_m.png"), False)
    card = import_files([os.path.join(root, "assets", "crowd", "CrowdCard.fbx")], "/Game/Runtime")["CrowdCard"]
    ns = card.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", False)
    card.set_editor_property("nanite_settings", ns)
    ext = unreal.Vector(220, 220, 120)     # the card stands up to 1.25 m before its seat, turned any way
    card.set_editor_property("positive_bounds_extension", ext)
    card.set_editor_property("negative_bounds_extension", ext)
    card.set_material(0, card_material(lay, tn, tc, tm))
    assets.save_loaded_asset(card)
    files = sorted(glob.glob(os.path.join(full, "near", "Fig*.fbx")))
    # one texture a figure, for both its states (blender/crowd_mh.py)
    first = None
    for f in sorted(glob.glob(os.path.join(full, "near", "Fig*_C.png"))):
        tex = texture(import_files, f, True)
        first = first or tex
    near = near_material(first)
    # the earlier figures' textures (one per state, with normals: blender/crowd_real.py) go, now that the new
    # material no longer refers to them
    lib = unreal.EditorAssetLibrary
    gone = 0
    for path in lib.list_assets(DEST, recursive=False):
        name = path.split("/")[-1].split(".")[0]
        if len(name) == 9 and name.startswith("Fig") and name[5] == "_" and name[7] == "_" and name[8] in "CN":
            gone += 1 if lib.delete_asset(path) else 0
    if gone:
        log("crowd: %d textures of the earlier figures removed" % gone)
    triangles = 0
    for name, mesh in import_meshes(files).items():
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", False)
        mesh.set_editor_property("nanite_settings", ns)
        mesh.set_material(0, near)
        # Lighter copies for the figures farther off, from the engine's "Large Prop" group: four levels of 100, 50,
        # 25 and 12.5 % of the triangles, changing where the error would reach 10 pixels (CROWD_NEAR_LOD_GROUP names
        # another group, "" none). The editor's own reduction tools are not open to a commandlet.
        group = os.environ.get("CROWD_NEAR_LOD_GROUP", "LargeProp")
        if group:
            mesh.set_editor_property("lod_group", group)
        assets.save_loaded_asset(mesh)
        triangles += mesh.get_num_triangles(0)
    data = os.path.join(root, "ue", "Colosseum", "Content", "Data")
    shutil.copyfile(os.path.join(full, "figures.txt"), os.path.join(data, "crowd_figures.txt"))
    log("crowd: full look, %d figures, %d near meshes of %d triangles on average (%s)" % (lay["variants"], len(files), triangles // max(len(files), 1),
        ", ".join("LOD%d %d" % (k, mesh.get_num_triangles(k)) for k in range(mesh.get_num_lods()))))

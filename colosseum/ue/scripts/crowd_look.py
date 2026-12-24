"""The audience's default look (build_scene.crowd_assets; CROWD_LOOK=0 builds the old capsule ghosts instead).

Real figures in real dress (blender/crowd_mh.py, on MakeHuman), solid
and lit like everything else in the scene (by the user's decision of 2026-12-16 the audience are people, no longer
ghosts; the names stay):

    M_Crowd       the cards. Masked and lit like the stone, so the sun, the awning's shadow and the light off the
                  marble fall on the crowd as on everything else. A card is a picture of its figure from the
                  camera's side (tools/crowd_atlas_mh.py: 12 directions x 3 heights), standing a third of a
                  metre before the seat, so the legs show before the step's edge. The picture is not played in
                  frames: the atlas holds how it moves under the figure's two small changes of pose, and the card
                  shifts it by them, each seat in its own time. Near the border between two views the next is
                  mixed in. A seat rising changes picture half way and the standing one grows from a crouch. Dress, skin and hair
                  are toned per seat. Nothing is drawn as a screen of dots: each seat hands over to its near
                  figure at once, at its own distance in a short band, and a rising figure's picture changes at once.
    M_NearGhost   the nearest figures as meshes with their own textures (one per figure; hair cards hold their
                  cover in its alpha), moved by the same two offsets (in the meshes' UV sets), rising and sitting
                  down in a continuous movement (RISE_HLSL, from the meshes' UV sets 4-7), their folds'
                  shade in vertex colour, masked and lit as the cards are, so the two match where one hands over
                  to the other. (Tried: see-through meshes drawing only their nearest surface. Clean, but lit
                  another way than the cards, and 8 ms at the viewpoint among the spectators.)

AColosseumCrowd places both and sets the mood over the last second (Mood0-Mood11), the crowd's clock and frame
(CrowdTime, CrowdTimeWas, CrowdFrame: the film's when it renders, so that two renders of a frame match) and the
hand-over (NearFade, NearWidth; with CrowdSeatSwap the seats picked by their size on the screen, each card told by its
ninth float, crowd40). Custom data of a card: 0 random, 1 figure,
2 yaw, 3 class, 4 azimuth, 5 size, 6 lag, 7 drop, 8 hand-over step x 4 + kept cheer + 1; of a near figure: 0 random, 1 class, 2 weight, 3 size, 4 yaw, 5 drop
(how much deeper than 0.44 m the step below the seat is, in metres: the legs are drawn out to it).
"""
import glob
import json
import math
import os
import re
import shutil

import unreal

import sys
# the material library is shared with the Pantheon (shared/ue/scripts/material_lib.py)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "shared", "ue", "scripts"))
import material_lib as ml  # noqa: E402

assets = ml.assets
F1, F2, F3, F4 = (getattr(unreal.CustomMaterialOutputType, "CMOT_FLOAT%d" % i) for i in (1, 2, 3, 4))
DEST = "/Game/Runtime/Crowd"
# The heads at full detail (tools/crowd_heads.py: Fig<NN>_H, 2048 x 2048): a texel of the figure's own texture (2048 x
# 1024, blender/crowd_mh.py LAYOUT, 8 texels of margin) in the face, the hair, the eyes, the brows or the lashes is the
# same point of the head's texture (16 of margin). DETAIL: skin_detail.png's tiles per unit of UV (one tile 25 mm of
# skin; the face 0.53 mm a head texel, the body's skin 3.54 mm a texel of its own texture).
HEAD_PARTS = (((0, 0, 448, 1024), (0, 0, 864, 2048)), ((960, 0, 512, 512), (864, 0, 1024, 1024)),
              ((448, 512, 256, 256), (864, 1024, 512, 512)), ((704, 512, 256, 128), (1376, 1024, 512, 256)),
              ((704, 640, 256, 128), (1376, 1280, 512, 256)), ((1472, 0, 512, 512), (864, 1536, 1024, 512)))
DETAIL_FACE, DETAIL_BODY = 2048 * 0.533 / 25.0, (2048 * 3.54 / 25.0, 1024 * 3.54 / 25.0)


def head_hlsl():
    """UV (the figure's texture) -> HUV (the head's), In (1 in a part the head holds, 0 else), DUV (skin_detail's UV),
    Face (1 in the face)."""
    code = "float2 px = float2(UV.x * 2048.0, UV.y * 1024.0);\nHUV = UV;\nfloat Inside = 0.0;\nFace = 0.0;\n"
    for k, ((x, y, w, h), (X, Y, W, H)) in enumerate(HEAD_PARTS):
        code += ("%sif (px.x >= %d.0 && px.x < %d.0 && px.y >= %d.0 && px.y < %d.0) { float2 s = (px - float2(%d.0, %d.0)) / float2(%d.0, %d.0); "
                 "HUV = (float2(%d.0, %d.0) + s * float2(%d.0, %d.0)) / 2048.0; Inside = 1.0;%s }\n") % (
                     "else " if k else "", x, x + w, y, y + h, x + 8, y + 8, w - 16, h - 16, X + 16, Y + 16, W - 32, H - 32, " Face = 1.0;" if k == 0 else "")
    code += "DUV = Face > 0.5 ? HUV * %f : UV * float2(%f, %f);\nreturn Inside;" % (DETAIL_FACE, DETAIL_BODY[0], DETAIL_BODY[1])
    return code


def log(m):
    unreal.log_warning("[colosseum] " + m)


FLOAT_LITERAL = re.compile(r"(?<![\w.])(\d+\.\d*(?:[eE][-+]?\d+)?|\d+[eE][-+]?\d+)(?![\w.])")


def crowd_clock(g, x, y):
    """The crowd's clock (seconds): the engine's game time plus CrowdClockOffset, which AColosseumCrowd sets to its own
    clock (the film's when it renders, the world's in the game) less the world's time. The velocity pass draws the
    previous frame's offsets with the previous frame's game time, so a swaying figure gets its motion vectors and the
    temporal upscaler keeps its history (crowd40: with the clock as a parameter the previous frame had today's time,
    the figures' motion vectors were nil, and at the game's 50 % resolution TSR redrew the moving crowd from the frame
    alone: the front rows were blurred from the arena). CrowdEngineClock 0: the parameter CrowdTime, as before."""
    return custom(g, "return Engine > 0.5 ? Time + Offset : Param;", F1,
                  {"Time": (g.expr(unreal.MaterialExpressionTime, x - 200, y), ""), "Offset": (g.scalar("CrowdClockOffset", 0.0, x - 200, y + 60), ""),
                   "Param": (g.scalar("CrowdTime", 0.0, x - 200, y + 120), ""), "Engine": (g.scalar("CrowdEngineClock", 1.0, x - 200, y + 180), "")}, x, y)


def custom(g, code, kind, inputs, x, y, more=()):
    """A custom node; more: further outputs as (name, type).

    Every decimal literal gets an f: the compiler takes an unsuffixed literal as a 64-bit "literal float", and a
    chain of ternaries of literals only (colsP, topP: c ? 91.0 : (d ? 68.0 : 60.0)) stays in doubles at run time.
    The Mac's ray tracing hit shaders cannot hold doubles (MetalShaderConverter: "Unhandled FP64 usage"), so the
    cook dropped M_Crowd for the default material and the packaged app drew the cards as grey panes (2026-12-20).
    The editor showed nothing wrong."""
    code = FLOAT_LITERAL.sub(r"\1f", code)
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


# The swap between sitting and standing: half way through the seat's own rise (0.3-0.6 s, after its own delay:
# CHEER_HLSL), the seated picture or mesh gives way to the standing one. It is one frame a seat, but the seats come
# up one after another, and a near figure is then in the same pose either way (RISE_HLSL), so only its dress
# changes. (Before 2026-12-18 at cheer 0.3, with the standing figure growing from a crouch. Tried 2026-12-18: a
# dissolve over cheer 0.15-0.45 in a per-frame noise; on the near figures, 2.5-8 m off in the fly-over, it read as a
# spray of dots for 3-4 frames, film 6 at 92.2 s. The noise and the 0/1 form are kept, so a dissolve is one line away.)
SWAP_HLSL = "(%s > 0.50 ? 1.0 : 0.0)"

# A rising card shows the nearest of five pictures of its figure: seated, a quarter, half and three quarters of the
# way up (the near figure's own poses there, RISE_HLSL: tools/crowd_atlas_mh.py --rise, an atlas of their own) and
# standing, each over the eighth of the rise either side of its own share. So a card rises in four steps of a
# quarter, and where it hands over to its near figure the two are in nearly the same pose. (Before
# 2026-12-18 evening: one swap half way up, the standing picture growing from 0.82 of its height; the user saw the
# cards 7-10 m off jump from seated to standing, portrait 92.2 s.)
POSE_HLSL = """
float poseF = cheer * 4.0;
float pose = roof > 0.5 ? (cheer > 0.5 ? 4.0 : 0.0) : floor(poseF + 0.5);
"""
# Between its pictures a rising card's picture is moved to where the near figure is at that moment: stretched up
# from the feet and leant forward, so that the eyes are where the figure's are now (between the five poses' eyes,
# tools/crowd_atlas_mh.py --rise measures them per figure: "eyes" in atlas.json). So the head rises and comes
# forward without a break, and at a step only the figure's shape changes, by a quarter of the rise. Worked out at
# the corners (the figure's own table of eyes) and carried to the pixels: W = stretch, lean (m forward at the eyes),
# the picture's own eye height. (Tried 2026-12-18: mixing the next picture's colour in towards each step, with the
# outline moving on coarser covers. Held, half way between two pictures the heads were pale double images; in the
# film too, 1-2 frames a step.)
def warp_hlsl(lay):
    eyes = lay["rise"]["eyes"]
    ez = ", ".join("%.4f" % e[0] for row in eyes for e in row)
    ex = ", ".join("%.4f" % e[1] for row in eyes for e in row)
    return """
static const float EyeZ[%(n)d] = {%(ez)s};
static const float EyeX[%(n)d] = {%(ex)s};
int wFig = int(min(Fig, %(last)d.0) + 0.5) * 5;
float wF = cheer * 4.0;
int wK = int(min(floor(wF), 3.0));
int wPose = int(floor(wF + 0.5));
float wT = wF - wK;
float wNowZ = lerp(EyeZ[wFig + wK], EyeZ[wFig + wK + 1], wT), wNowX = lerp(EyeX[wFig + wK], EyeX[wFig + wK + 1], wT);
bool wRoof = Cls > 5.5;
float4 warp = wRoof ? float4(1.0, 0.0, EyeZ[wFig], 0.0)
                    : float4((wNowZ + 0.44) / (EyeZ[wFig + wPose] + 0.44), wNowX - EyeX[wFig + wPose], EyeZ[wFig + wPose], 0.0);
warp.xy = lerp(float2(1.0, 0.0), warp.xy, Warp);     // -ColosseumCrowdWarp=0: the pictures unmoved, for comparison
""" % dict(n=5 * len(eyes), ez=ez, ex=ex, last=len(eyes) - 1)

# A near figure rising or sitting down: the mesh moves continuously from its own pose to the one half way to the
# other state, where the other mesh takes over in the same pose (SWAP_HLSL). blender/crowd_mh_out.py bakes, per
# point, its move a quarter and half of the way there (UV sets 4-6, the bones turned part of the way, the trunk bent
# forward, the feet kept on the step) and the normal half way (UV 7, octahedral); between them it runs on a curve
# (through the quarter), so a limb swings rather than shrinking along the straight line. The pose follows the rise
# eased in and out (Rp); S is how far this mesh is from its own pose (0 there, 1 half way). The sway fades out on
# the way, so the two meshes meet without it.
RISE_HLSL = """
float rUp = State > 0.5 ? Wt : 1.0 - Wt;
float Rp = rUp * rUp * (3.0 - 2.0 * rUp);
float S = State > 0.5 ? saturate(2.0 - 2.0 * Rp) : saturate(2.0 * Rp);
"""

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
// the ninth custom float (AColosseumCrowd::UpdateKept): 4 x the hand-over's step (crowd40: 0 a card, 1-7 the card coming
// back to its seat, 8 its mesh shown) + its kept pose as cheer + 1 (0: its own rule)
float swapN = Swap > 0.5 ? floor(Kept / 4.0 + 1e-3) : 0.0;
float keptC = Kept - 4.0 * swapN;
// a seat near the camera: its kept pose, run on with its rate (the tenth float) over the crowd's clock less its time
// now: nothing this frame, the pose a frame before in the velocity pass (crowd40: its rise writes its motion)
cheer = keptC > 0.5 ? saturate(keptC - 1.0 + KRate * (KT - KNow)) : cheer;
cheer = Held >= 0.0 ? Held : cheer;       // stills of the rise (-ColosseumCrowdCheer=)
float cy = cos(Yaw), sy = sin(Yaw);
float3 mid = Piv + float3(cy * 26.0, sy * 26.0, 35.0) * Size;
float3 toCam = Cam - mid;
float dist = length(toCam);
float3 L = float3(toCam.x * cy + toCam.y * sy, -toCam.x * sy + toCam.y * cy, toCam.z) / max(dist, 1.0);
float af = (atan2(L.y * mir, L.x) * 57.29578 + (frac(Rnd * 61.7) - 0.5) * 12.0) / %(step).1f;
float el = asin(clamp(L.z, -1.0, 1.0)) * 57.29578 + (frac(Rnd * 83.1) - 0.5) * 8.0;
// the hand-over: each seat changes from card to mesh at once. With Swap (crowd40, the full look) the crowd picks the
// seats by their size on the screen and tells each card (swapN); otherwise at its own distance within the band (the
// mesh's material makes the same test on the same pivot), so nothing dissolves in dots
float fade = Swap > 0.5 ? (swapN > 7.5 ? 0.0 : 1.0) : (length(Cam - Piv) > Near + Wd * frac(Rnd * 41.3 + 0.27) ? 1.0 : 0.0);
float back = Swap > 0.5 ? 1.0 - swapN / 8.0 : -1.0;   // how far the card's plane stands out (1: all of it)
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
// the card: the seated figure's, the standing one's, or on the way up the one that holds all the pictures between
float q = roof > 0.5 ? 1.0 : (cheer <= 0.002 ? 0.0 : (cheer < 0.999 ? 2.0 : 1.0));
float2 sizeQ = q > 1.5 ? float2(%(wq)f, %(hq)f) : (q > 0.5 ? float2(%(w1)f, %(h1)f) : float2(%(w0)f, %(h0)f));
float2 centreQ = q > 1.5 ? float2(%(cfq)f, %(cuq)f) : (q > 0.5 ? float2(%(cf1)f, %(cu1)f) : float2(%(cf0)f, %(cu0)f));
float drop = roof > 0.5 ? 0.0 : Drop;
sizeQ.y += max(drop, 0.0);
centreQ.y -= max(drop, 0.0) * 0.5;
float3 elevCos = float3(%(c0)f, %(c1)f, %(c2)f), elevSin = float3(%(s0)f, %(s1)f, %(s2)f);
float ang0 = a0 * %(step_rad)f;
float ca0 = cos(ang0), sa0 = sin(ang0), ce0 = elevCos[int(e0)], se0 = elevSin[int(e0)];
float3 right0 = float3(sa0 * mir, -ca0, 0.0), up0 = float3(-se0 * ca0, -se0 * sa0 * mir, ce0);       // a mirror image's picture runs the other way
""" % dict(lo=(e[0] + e[1]) / 2.0, hi=(e[1] + e[2]) / 2.0, step_rad=6.2831853 / lay["az"],
           wq=lay["rise"]["quad"]["size"][0], hq=lay["rise"]["quad"]["size"][1], cfq=lay["rise"]["quad"]["centre"][0], cuq=lay["rise"]["quad"]["centre"][1],
           w0=f0["size"][0], h0=f0["size"][1], w1=f1["size"][0], h1=f1["size"][1], cf0=f0["centre"][0], cu0=f0["centre"][1],
           cf1=f1["centre"][0], cu1=f1["centre"][1],
           c0=math.cos(math.radians(e[0])), c1=math.cos(math.radians(e[1])), c2=math.cos(math.radians(e[2])),
           s0=math.sin(math.radians(e[0])), s1=math.sin(math.radians(e[1])), s2=math.sin(math.radians(e[2])))


def card_material(lay, tn, tc, tm, trn, trc):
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
    # the ninth: a seat near the camera kept in its pose, as cheer + 1 (0: its own rule; AColosseumCrowd::UpdateKept)
    kept = g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1900, 720, data_index=8, const_default_value=0.0)
    # how fast the kept cheer changes (float 9, per second, AColosseumCrowd::UpdateKept): the offset's cheer runs on
    # with it over the crowd's clock less its time now (seat_hlsl), so a kept rise writes its motion (crowd40)
    kept_rate = g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1900, 760, data_index=9, const_default_value=0.0)
    cam = g.expr(unreal.MaterialExpressionCameraPositionWS, -1900, 800)
    piv = g.expr(unreal.MaterialExpressionObjectPositionWS, -1900, 880)
    uv = g.expr(unreal.MaterialExpressionTextureCoordinate, -1900, 960)
    t = crowd_clock(g, -1900, 1040)                            # the crowd's clock: the film's when it renders (AColosseumCrowd)
    frame = g.scalar("CrowdFrame", 0.0, -1900, 1300)
    seat = {"Rnd": (rnd, ""), "Yaw": (yaw, ""), "Az": (az, ""), "Size": (size, ""), "Lag": (lag, ""), "Cam": (cam, ""), "Piv": (piv, ""), "Cls": (cls, ""), "Drop": (drop, ""),
            "Near": (g.scalar("NearFade", 250.0, -1650, 540), ""), "Wd": (g.scalar("NearWidth", 500.0, -1650, 600), ""),
            "Held": (g.scalar("HeldCheer", -1.0, -1650, 660), ""), "Kept": (kept, ""),
            "Swap": (g.scalar("CrowdSeatSwap", 0.0, -1650, 480), ""),
            "KRate": (kept_rate, ""), "KT": (t, ""), "KNow": (g.scalar("CrowdTime", 0.0, -1650, 420), "")}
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
    def offset(sd, y):
        return custom(g, about + pick_hlsl(lay) + """
float ramp = back >= 0.0 ? back : saturate((dist - Near) / (Wd + 300.0));
float2 toward = normalize(L.xy + float2(1e-4, 0.0)) * 0.33 * ramp;    // none where the near figure takes over
float3 p = float3(centreQ.x + toward.x, toward.y, centreQ.y) + right0 * ((UV.x - 0.5) * sizeQ.x) + up0 * ((0.5 - UV.y) * sizeQ.y);
float pull = Legs * max(0.0, min((0.05 - p.z) / max(L.z, 0.05), 0.33 * (1.0 - ramp) / max(length(L.xy), 0.3)));
p *= 100.0 * Size;
float3 w = float3(p.x * cy - p.y * sy, p.x * sy + p.y * cy, p.z);
float3 toEye = Cam - Piv - w;
float dv = max(length(toEye), 1.0);
w += toEye * (min(pull * 100.0 * Size, 0.5 * dv) / dv);
return w - R;""", F3, dict(sd, UV=(uv, ""), R=(rel, ""), Legs=(g.scalar("Legs", 1.0, -1650, 1200), "")), -1200, y)
    wpo = offset(seat, 1100)
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    # worked out at the corners, carried to the pixels
    # one node for all three, so that the seat's mood and rise are worked out once a corner
    carried = []
    v = custom(g, about + warp_hlsl(lay) + "Seat = float4(cy, sy, Rnd, band);\nWarped = warp;\nreturn float4(af, el, cheer, fade);", F4,
               dict(seat, Fig=(fig, ""), Warp=(g.scalar("Warp", 1.0, -1650, 720), "")), -1200, 100, more=(("Seat", F4), ("Warped", F4)))
    for i, out in enumerate(("", "Seat", "Warped")):
        vi = g.expr(unreal.MaterialExpressionVertexInterpolator, -900, 100 + 260 * i)
        g.connect(v, out, vi, "VS")
        carried.append(vi)
    linear, colour = unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR, unreal.MaterialSamplerType.SAMPLERTYPE_COLOR
    f0, f1 = lay["frames"]["0"], lay["frames"]["1"]
    values = dict(cw0=float(f0["cell"][0]), ch0=float(f0["cell"][1]), cw1=float(f1["cell"][0]), ch1=float(f1["cell"][1]), cols0=float(f0["cols"]),
                  cols1=float(f1["cols"]), top1=float(f1["top"]), views=float(lay["views"]), aw=float(lay["atlas"][0]), ah=float(lay["atlas"][1]),
                  move=lay["move"], variants=float(lay["variants"]), first_roof=float(lay["variants"] - lay["roof"]), az=float(lay["az"]),
                  w0=f0["size"][0], h0=f0["size"][1], w1=f1["size"][0], h1=f1["size"][1], cf0=f0["centre"][0], cu0=f0["centre"][1],
                  cf1=f1["centre"][0], cu1=f1["centre"][1], lo=(lay["elevations"][0] + lay["elevations"][1]) / 2.0,
                  hi=(lay["elevations"][1] + lay["elevations"][2]) / 2.0, step_rad=6.2831853 / lay["az"])
    rise = lay["rise"]
    for j, f in enumerate(rise["frames"]):
        values.update({"cw%d" % (j + 2): float(f["cell"][0]), "ch%d" % (j + 2): float(f["cell"][1]), "cols%d" % (j + 2): float(f["cols"]),
                       "top%d" % (j + 2): float(f["top"]), "w%d" % (j + 2): f["size"][0], "h%d" % (j + 2): f["size"][1],
                       "cf%d" % (j + 2): f["centre"][0], "cu%d" % (j + 2): f["centre"][1]})
    assert rise["at"] == [0.25, 0.5, 0.75] and len(rise["frames"]) == 3 and rise["seated"] == lay["variants"] - lay["roof"], "the rise atlas does not match POSE_HLSL"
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
// sitting, standing or on the way (POSE_HLSL): the nearest of the five pictures, moved towards where the figure is
// now (WARP_HLSL: carried from the corners as W)
POSE_HERE
float warpS = W.x, warpX = W.y, eyeZ = W.z;
float2 planeQ = float2((UV.x - 0.5) * sizeQ.x, (0.5 - UV.y) * sizeQ.y);
float2 atlas = float2(%(aw)f, %(ah)f);
float2 dUx = ddx(UV), dUy = ddy(UV);
// the picture moves under the figure's two offsets, in the seat's own time (the in-between pictures hold still: the
// near figure's sway fades out on the way)
float Stands = cheer > 0.5 ? 1.0 : 0.0;
""" % values
    head = head.replace("POSE_HERE", POSE_HLSL)
    # where one of the pictures (pose PV; t 0 seated, 1 standing, 2 in between, from their own atlas) has this pixel
    frame_of = """
float pose$ = PV;
float rp$ = pose$ < 0.5 ? 0.0 : (pose$ < 1.5 ? 0.15625 : (pose$ < 2.5 ? 0.5 : (pose$ < 3.5 ? 0.84375 : 1.0)));
float st$ = pose$ > 3.5 ? 1.0 : 0.0;
float t$ = (pose$ > 0.5 && pose$ < 3.5) ? 2.0 : max(st$, roof);
float r$ = pose$ - 1.0;                  // in between: which (a quarter, half, three quarters up), each a block of its atlas
float slot$ = t$ > 1.5 ? Fig : (st$ > 0.5 ? Fig : (roof > 0.5 ? %(variants).1f + Fig - %(first_roof).1f : Fig));
float2 sizeT$ = t$ > 1.5 ? (r$ < 0.5 ? float2(%(w2)f, %(h2)f) : (r$ < 1.5 ? float2(%(w3)f, %(h3)f) : float2(%(w4)f, %(h4)f)))
                        : (t$ > 0.5 ? float2(%(w1)f, %(h1)f) : float2(%(w0)f, %(h0)f));
float2 centreT$ = t$ > 1.5 ? (r$ < 0.5 ? float2(%(cf2)f, %(cu2)f) : (r$ < 1.5 ? float2(%(cf3)f, %(cu3)f) : float2(%(cf4)f, %(cu4)f)))
                          : (t$ > 0.5 ? float2(%(cf1)f, %(cu1)f) : float2(%(cf0)f, %(cu0)f));
float3 shift$ = float3(centreQ.x - centreT$.x, 0.0, centreQ.y - centreT$.y);
float2 planeT$ = float2(planeQ.x + dot(shift$, right0), planeQ.y + dot(shift$, up0));
// the picture leant and stretched from its own pose to the figure's now (WARP_HLSL): the eyes where they are now, the
// feet where they stand
float feet$ = -0.44 - drop;
float tf$ = saturate((planeT$.y + centreT$.y - feet$) / (eyeZ + 0.44 + 1e-3));
planeT$ -= warpX * float2(right0.x, up0.x) * tf$;
planeT$.y = feet$ + (planeT$.y + centreT$.y - feet$) / warpS - centreT$.y;
// the seat's step lies Drop lower than the figures' 0.44 m: a seated figure's legs are drawn out to it, a standing
// figure stands that much lower, and on the way between the two as the near figure (rp: how far it has risen)
float zf$ = planeT$.y + centreT$.y + rp$ * drop;
zf$ = zf$ < 0.0 ? zf$ / (1.0 + (1.0 - rp$) * drop / 0.44) : zf$;
planeT$.y = zf$ - centreT$.y;
float2 uvT$ = float2(planeT$.x / sizeT$.x + 0.5, 0.5 - planeT$.y / sizeT$.y);
float inside$ = (uvT$.x > 0.0 && uvT$.x < 1.0 && uvT$.y > 0.0 && uvT$.y < 1.0) ? 1.0 : 0.0;
uvT$.x = mir < 0.0 ? 1.0 - uvT$.x : uvT$.x;
float2 cell$ = t$ > 1.5 ? (r$ < 0.5 ? float2(%(cw2)f, %(ch2)f) : (r$ < 1.5 ? float2(%(cw3)f, %(ch3)f) : float2(%(cw4)f, %(ch4)f)))
                       : (t$ > 0.5 ? float2(%(cw1)f, %(ch1)f) : float2(%(cw0)f, %(ch0)f));
float cols$ = t$ > 1.5 ? (r$ < 0.5 ? %(cols2)f : (r$ < 1.5 ? %(cols3)f : %(cols4)f)) : (t$ > 0.5 ? %(cols1)f : %(cols0)f);
float top$ = t$ > 1.5 ? (r$ < 0.5 ? %(top2)f : (r$ < 1.5 ? %(top3)f : %(top4)f)) : (t$ > 0.5 ? %(top1)f : 0.0);
float2 k$ = sizeQ / sizeT$ * cell$ / atlas;
float2 gx$ = dUx * k$, gy$ = dUy * k$;
float2 edge$ = 0.6 / cell$;
"""
    # one view of the figure (AZ, EL: which) in one of the pictures, moved, with its direction in the figure's frame
    view = """
float i@ = slot$ * %(views)f + EL * %(az).1f + fmod(fmod(AZ, %(az).1f) + %(az).1f, %(az).1f);
float2 origin@ = float2(fmod(i@, cols$) * cell$.x, top$ + floor(i@ / cols$) * cell$.y);
float2 uv@ = (origin@ + clamp(uvT$, edge$, 1.0 - edge$) * cell$) / atlas;
float4 nd@, cd@;
[branch] if (t$ > 1.5)
{
    nd@ = Texture2DSampleGrad(Trn, TrnSampler, uv@, gx$, gy$);
    cd@ = Texture2DSampleGrad(Trc, TrcSampler, uv@, gx$, gy$);
}
else
{
    float4 mv@ = (Texture2DSampleGrad(Tm, TmSampler, uv@, gx$, gy$) - 0.5) * (2.0 * %(move)f);
    uv@ = (origin@ + clamp(uvT$ - float2(w1 * mv@.r + w2 * mv@.b, w1 * mv@.g + w2 * mv@.a), edge$, 1.0 - edge$) * cell$) / atlas;
    nd@ = Texture2DSampleGrad(Tn, TnSampler, uv@, gx$, gy$);
    cd@ = Texture2DSampleGrad(Tc, TcSampler, uv@, gx$, gy$);
}
float2 d@ = nd@.rg * 2.0 - 1.0;
float vang@ = AZ * %(step_rad)f;
float vca@ = cos(vang@), vsa@ = sin(vang@), vce@ = elevCos[int(EL)], vse@ = elevSin[int(EL)];
float3 nl@ = float3(vsa@, -vca@, 0.0) * d@.x + float3(-vse@ * vca@, -vse@ * vsa@, vce@) * d@.y
             + float3(vce@ * vca@, vce@ * vsa@, vse@) * sqrt(saturate(1.0 - dot(d@, d@)));
"""
    # a picture's colour, direction, cover and coarse cover, the next view mixed in near a border
    picture = (frame_of + view.replace("AZ", "a0").replace("EL", "e0").replace("@", "0$") + """
float4 cd$ = cd0$;
float3 nl$ = nl0$;
float cover$ = nd0$.a * inside$;
[branch] if (wB > 0.004)
{""" + view.replace("AZ", "aB").replace("EL", "eB").replace("@", "1$") + """
    float k0 = nd0$.a * (1.0 - wB), k1 = nd1$.a * wB, ks = max(k0 + k1, 1e-4);
    cd$ = float4((cd0$.rgb * k0 + cd1$.rgb * k1) / ks, k0 >= k1 ? cd0$.a : cd1$.a);
    nl$ = nl0$ * k0 + nl1$ * k1;
    cover$ = lerp(nd0$.a, nd1$.a, wB) * inside$;
}
""")
    mid = (picture.replace("PV", "pose").replace("$", "P") + """
float4 cd = cdP;
float3 nl = nlP;
float cover = coverP;
float Dress = cd.a;
""") % values
    tail = """
float3 base = cd.rgb * tint;
nl.y *= mir;
Normal = normalize(float3(nl.x * cy - nl.y * sy, nl.x * sy + nl.y * cy, nl.z) + float3(0.0, 0.0, 1e-4));
// whole inside the figure; the card gives way to the near figure over the hand-over's band
// the edge is kept one pixel wide at any distance (the atlas's smaller copies blur the cover)
float sharp = saturate((cover - 0.5) / max(fwidth(cover), 0.04) + 0.5);
Mask = sharp * fade * (Solid > 0.999 ? 1.0 : (n0 < Solid ? 1.0 : 0.0));
return base;"""
    body = head + SWAY_HLSL + mid + DRESS_HLSL + tail
    inputs = {"A": (carried[0], ""), "B": (carried[1], ""), "Fig": (fig, ""), "Cls": (cls, ""), "UV": (uv, ""), "T": (t, ""), "Drop": (drop, ""), "Frame": (frame, ""),
              "Tn": (g.expr(unreal.MaterialExpressionTextureObject, -900, 700, texture=tn, sampler_type=linear), ""),
              "Tc": (g.expr(unreal.MaterialExpressionTextureObject, -900, 780, texture=tc, sampler_type=colour), ""),
              "Tm": (g.expr(unreal.MaterialExpressionTextureObject, -900, 860, texture=tm, sampler_type=linear), ""),
              "Trn": (g.expr(unreal.MaterialExpressionTextureObject, -700, 700, texture=trn, sampler_type=linear), ""),
              "Trc": (g.expr(unreal.MaterialExpressionTextureObject, -700, 780, texture=trc, sampler_type=colour), ""),
              "Solid": (g.scalar("Solid", 1.0, -900, 940), ""),
              "W": (carried[2], "")}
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
    # skin is lit through (subsurface profile: the engine's default, made for skin), everything else plainly (the
    # shading model per pixel, below)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_FROM_MATERIAL_EXPRESSION)
    # two-sided: a mirror image's triangles wind the other way, and an instance cannot say so to the culling; the
    # cloth is one sheet. The normal is given in world space from the mesh's own (turned and mirrored here as the
    # instance is), which the engine does not flip for back faces.
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("tangent_space_normal", False)
    mat.set_editor_property("opacity_mask_clip_value", 0.5)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    g = ml.Graph(mat)
    rnd, cls, wraw, size, yaw, drop, wrate = [g.expr(unreal.MaterialExpressionPerInstanceCustomData, -1600, 100 * i, data_index=i, const_default_value=d)
                                                  for i, d in enumerate((0.0, 0.0, 1.0, 1.0, 0.0, 0.0, 0.0))]
    # the weight; above 1 (AColosseumCrowd::UpdateGrooms, -ColosseumCrowdGrooms) a figure at rest given a groom: 1 + how
    # far its sway has eased off, and at 1 its groom shows in place of the texture's beard and brows
    weight = custom(g, "return min(W, 1.0);", F1, {"W": (wraw, "")}, -1450, 200)

    groomed = custom(g, "return W > 2.5 ? 0.0 : saturate(W - 1.0);", F1, {"W": (wraw, "")}, -1450, 260)
    # 3 + ease (-ColosseumCrowdMHHeads): a MetaHuman head fitted in its place (blender/crowd_mhheads.py); at 1 the
    # figure's own head goes above the head's cut (CutP, CutN: the figure's frame, cm; set per figure by AColosseumCrowd)
    mhead = custom(g, "return W > 2.5 ? saturate(W - 3.0) : 0.0;", F1, {"W": (wraw, "")}, -1450, 320)
    eased = custom(g, "return max(A, B);", F1, {"A": (groomed, ""), "B": (mhead, "")}, -1300, 290)
    # the crowd's clock (the film's when it renders). Not through a PreviousFrameSwitch for the motion vectors: with
    # one anywhere in the offset, UE 5.9 compiles the material as having none, and the figures stood still (sway,
    # rise and the legs drawn out to the step all lost, 2026-12-18); the engine's time instead (crowd_clock)
    t = crowd_clock(g, -1600, 620)
    state = g.scalar("State", 0.0, -1600, 700)
    uvs = [g.expr(unreal.MaterialExpressionTextureCoordinate, -1600, 780 + 40 * i, coordinate_index=i) for i in range(8)]
    piv = g.expr(unreal.MaterialExpressionObjectPositionWS, -1600, 1100)
    to_cam = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionCameraPositionWS, -1600, 1180), piv, -1350, 1140)
    rel = g.op(unreal.MaterialExpressionSubtract, g.expr(unreal.MaterialExpressionWorldPosition, -1600, 1260), piv, -1350, 1260)
    # the two offsets (metres, the figure's frame with y to its left) from UV sets 1-3, swung in the seat's own time,
    # and the rise from UV sets 4-6 (RISE_HLSL); the seat's step lies Drop lower than the figures' 0.44 m: seated,
    # the legs are drawn out to it, standing, the figure stands that much lower, and on the way between the two
    def offset(wt, y):
            return custom(g, "float Stands = State;" + SWAY_HLSL + MIRROR_HLSL + RISE_HLSL + """
    float3 dq = float3(E.x, E.y, F.x), dm = float3(F.y, G.x, G.y);
    float3 r = S * (4.0 * dq - dm) + S * S * (2.0 * dm - 4.0 * dq);
    float calm = 1.0 - S * S * (3.0 - 2.0 * S);
    float3 o = (float3(A.x, A.y, B.x) * w1 + float3(B.y, C.x, C.y) * w2) * calm * (1.0 - Gr) + r;
    o = float3(o.x, -o.y * mir, o.z) * 100.0 * Size;
    float cy = cos(Yaw), sy = sin(Yaw);
    float roof = Cls > 5.5 ? 1.0 : 0.0;
    float z = P.z + o.z;
    float dz = roof > 0.5 ? 0.0 : lerp(min(z, 0.0) * Drop / 0.44, -Drop * 100.0 * Size, Rp);
    return float3(o.x * cy - o.y * sy, o.x * sy + o.y * cy, o.z + dz);""", F3,
                     {"A": (uvs[1], ""), "B": (uvs[2], ""), "C": (uvs[3], ""), "E": (uvs[4], ""), "F": (uvs[5], ""), "G": (uvs[6], ""),
                      "Rnd": (rnd, ""), "T": (t, ""), "State": (state, ""), "Size": (size, ""),
                      "Yaw": (yaw, ""), "Cls": (cls, ""), "Wt": (wt, ""), "P": (rel, ""), "Drop": (drop, ""), "Gr": (eased, "")}, -1000, y)
    # the offset's weight runs on with its rate (float 6, per second, AColosseumCrowd::UpdateNear) over the crowd's
    # clock less its time now: nothing in this frame, and in the velocity pass, which draws the previous frame at the
    # previous frame's time, the weight a frame before, so a figure rising or sitting writes its motion (crowd40:
    # without it the temporal upscaler smeared the rising figures at zoom 7, the coordinator, 2026-12-23 evening;
    # a PreviousFrameSwitch in the offset loses the whole offset in UE 5.9)
    moving = custom(g, "return Rate != 0.0 ? saturate(W + Rate * (T - Now)) : W;", F1,
                    {"W": (weight, ""), "Rate": (wrate, ""), "T": (t, ""), "Now": (g.scalar("CrowdTime", 0.0, -1450, 60), "")}, -1300, 140)
    wpo = offset(moving, 760)
    g.out(wpo, unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    tc0 = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1350, 0, parameter_name="Colour", texture=colour_default,
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    # the head's parts from the head's texture (tools/crowd_heads.py), where the figure has one (HeadOn, set by
    # AColosseumCrowd); the skin's fine relief and mottling from skin_detail
    remap = custom(g, head_hlsl(), F1, {"UV": (uvs[0], "")}, -1900, -300, more=(("HUV", F2), ("DUV", F2), ("Face", F1)))
    th = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1650, -400, parameter_name="Head", texture=colour_default,
                sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    g.connect(remap, "HUV", th, "UVs")
    # (the material's defaults are the figure's own texture: the heads and the detail are set only by AColosseumCrowd,
    # on the Mac, so that nothing else brings them into the web's paks)
    td0 = g.expr(unreal.MaterialExpressionTextureSampleParameter2D, -1650, -200, parameter_name="SkinDetail", texture=colour_default,
                 sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    g.connect(remap, "DUV", td0, "UVs")
    td = custom(g, "return DetailOn > 0.5 ? D : float3(0.5, 0.5, 0.5);", F3,
                {"D": (td0, "RGB"), "DetailOn": (g.scalar("DetailOn", 0.0, -1650, -100), "")}, -1450, -250)
    tc = custom(g, """
float use = In * HeadOn > 0.5 ? 1.0 : 0.0;
float4 c = use > 0.5 ? H : C;
Paint = c.a;
Skin = (c.a > 0.16 && c.a < 0.25) ? 1.0 : 0.0;
FaceOut = Face * use;
return c.rgb;""", F3, {"C": (tc0, "RGBA"), "H": (th, "RGBA"), "In": (remap, ""), "Face": (remap, "Face"), "HeadOn": (g.scalar("HeadOn", 0.0, -1650, -500), "")},
                -1350, -150, more=(("Paint", F1), ("Skin", F1), ("FaceOut", F1)))
    shade = g.expr(unreal.MaterialExpressionVertexColor, -1350, 200)
    # What a texel is (blender/crowd_mh.py): hair cards hold their cover below 0.15, 0.2 skin, 0.3 the eyes (their
    # own colour, wet), 0.4 a thing of its own colour, 0.7 the garment, 1 the outer garment. The texture is unshaded:
    # the folds' and hollows' shade is in the vertex colour, as the cards have it in their pictures.
    base = custom(g, """
float Dress = Paint < 0.16 ? 0.0 : (Paint < 0.35 && Paint > 0.25 ? 0.4 : Paint);
""" + DRESS_HLSL + """
float wet = Paint < 0.35 && Paint > 0.25 ? 1.0 : 0.0;
// skin: a little sheen (rough 0.38-0.62 by skin_detail's B), a faint mottling of its colour (G); eyes wet
// hair, beards and brows (their cover below 0.16): glints, and their strands' light and dark drawn out (on dark hair
// the texture's grey alone sank into one flat black)
float hairy = Paint < 0.16 ? 1.0 : 0.0;
// (the eyes' wet sheen as occluded as their shade: in a hood's shadow the eye reflected the open sky and glowed,
// 2026-12-22; the same AO path as the skin)
float occl = saturate(Ao);
Rough = Skin > 0.5 ? 0.5 + 0.24 * (D.b - 0.5) : (hairy > 0.5 ? 0.42 : lerp(0.9, lerp(0.45, 0.1, occl), wet));
Spec = Skin > 0.5 ? 0.38 : (hairy > 0.5 ? 0.45 : lerp(0.15, 0.5 * occl * occl, wet));
float mottle = Skin > 0.5 ? 0.94 + 0.12 * D.g : 1.0;
float3 c = hairy > 0.5 ? 2.0 * Col * Col : Col;          // the same middle (0.5), twice the spread round it
// grey hair (hairTone's two grey bands) without the texture's own warm brown, so it reads grey, not blond, and as the
// seat's groom strands do (AColosseumCrowd::GroomColour; 2026-12-22)
c = (hairy > 0.5 && h5 >= 0.85 && h5 < 0.96) ? dot(c, float3(0.3, 0.59, 0.11)).xxx : c;
// (the eyes' white darkens with the shade fully, as the skin's colour does in the subsurface's own light)
float ao = wet > 0.5 ? %f + %f * Ao : %f + %f * Ao;
return c * tint * mottle * ao;""" % (0.15, 0.85, 0.42, 0.58), F3,
                  {"Col": (tc, ""), "Paint": (tc, "Paint"), "Skin": (tc, "Skin"), "D": (td, ""), "Cls": (cls, ""), "Rnd": (rnd, ""), "Ao": (shade, "R")}, -900, 0,
                  more=(("Rough", F1), ("Spec", F1)))
    g.out(base, unreal.MaterialProperty.MP_BASE_COLOR)
    g.out(base, unreal.MaterialProperty.MP_ROUGHNESS, "Rough")
    g.out(base, unreal.MaterialProperty.MP_SPECULAR, "Spec")
    # the baked shade (vertex colour R: the sky each point sees, blender/crowd_mh_out.py) also as the material's
    # ambient occlusion, so the sky's and the bounced light do not fill the eye sockets, the nostrils and under the
    # chin: with it only in the base colour a face under the arena's open sky read flat, as if pasted on (the
    # coordinator, after_mid_zoom7, 2026-12-23 evening)
    g.out(custom(g, "return saturate(0.15 + 0.85 * Ao);", F1, {"Ao": (shade, "R")}, -450, 1020), unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    # the mesh's own normal, on the way to its normal half way up as the mesh rises (UV 7, octahedral, Blender's y),
    # turned and mirrored as the instance is, worked out at the corners
    nlocal = g.expr(unreal.MaterialExpressionPreSkinnedNormal, -1600, 420)
    nturn = custom(g, MIRROR_HLSL + RISE_HLSL + """
float3 m = float3(H.x, H.y, 1.0 - abs(H.x) - abs(H.y));
float f = saturate(-m.z);
m.x += m.x >= 0.0 ? -f : f;
m.y += m.y >= 0.0 ? -f : f;
m = normalize(m);
float3 n = normalize(lerp(N, float3(m.x, -m.y, m.z), S));
n.y *= mir;
float cy = cos(Yaw), sy = sin(Yaw);
return normalize(float3(n.x * cy - n.y * sy, n.x * sy + n.y * cy, n.z));""", F3,
                   {"N": (nlocal, ""), "H": (uvs[7], ""), "Yaw": (yaw, ""), "Cls": (cls, ""), "Rnd": (rnd, ""), "State": (state, ""), "Wt": (weight, "")}, -1200, 420)
    ni = g.expr(unreal.MaterialExpressionVertexInterpolator, -900, 420)
    g.connect(nturn, "", ni, "VS")
    # the skin's relief on the mesh's normal, from a height (cm) without tangents: the surface gradient of the height
    # across the pixel's footprint (ddx, ddy of the camera-relative position): skin_detail's pores and fine lines
    # (SkinDepth), and on the face the colour's own light and dark as a faint relief (FaceRelief: creases, lips, lids)
    wp = g.expr(unreal.MaterialExpressionWorldPosition, -1000, 560,
                world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE)
    normal = custom(g, """
float3 n = normalize(N + float3(0.0, 0.0, 1e-5));
n *= Paint < 0.16 ? 1.0 : TwoSided;
#if PIXELSHADER && !RAYHITGROUPSHADER
if (Skin > 0.5)
{
    float h = (D.r - 0.5) * Depth + dot(Col, float3(0.3, 0.59, 0.11)) * Relief * Face;
    float3 dpdx = ddx(P), dpdy = ddy(P);
    float3 r1 = cross(dpdy, n), r2 = cross(n, dpdx);
    float det = dot(dpdx, r1);
    float3 grad = (det < 0.0 ? -1.0 : 1.0) * (ddx(h) * r1 + ddy(h) * r2);
    float3 m = abs(det) * n - grad;
    n = dot(m, m) > 1e-20 ? normalize(m) : n;
}
#endif
return n;""", F3,
                    {"N": (ni, ""), "P": (wp, ""), "D": (td, ""), "Col": (tc, ""), "Skin": (tc, "Skin"), "Face": (tc, "FaceOut"), "Paint": (tc, "Paint"),
                     "TwoSided": (g.expr(unreal.MaterialExpressionTwoSidedSign, -1000, 760), ""),
                     "Depth": (g.scalar("SkinDepth", 0.006, -1000, 640), ""), "Relief": (g.scalar("FaceRelief", 0.05, -1000, 700), "")}, -700, 420)
    g.out(normal, unreal.MaterialProperty.MP_NORMAL)
    # the shading model per pixel: skin through the subsurface profile (scatter 1), the rest default lit
    sss = g.expr(unreal.MaterialExpressionShadingModel, -700, 820, shading_model=unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
    lit = g.expr(unreal.MaterialExpressionShadingModel, -700, 880, shading_model=unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
    pick = g.expr(unreal.MaterialExpressionIf, -450, 840)
    g.connect(tc, "Skin", pick, "A")
    g.connect(g.const(0.5, -700, 940), "", pick, "B")
    g.connect(sss, "", pick, "AGreaterThanB")
    g.connect(lit, "", pick, "AEqualsB")
    g.connect(lit, "", pick, "ALessThanB")
    g.out(pick, unreal.MaterialProperty.MP_SHADING_MODEL)
    g.out(g.const(1.0, -450, 960), unreal.MaterialProperty.MP_OPACITY)
    # The cover: the hair cards' from the texture; the figure takes over from its card at once, at the seat's own
    # distance in the hand-over's band (the card makes the same test); half way through a rise the mesh at rest gives
    # way to the standing one (SWAP_HLSL, as the card; the weight is how far the seat has risen, or for the mesh at
    # rest how far it has not). Solid can thin the whole figure, FeetLow its feet.
    mask = custom(g, """
float fr = Frame;
float n0 = InterleavedGradientNoise(Parameters.SvPosition.xy, fr);
// hair-like cards: their cover dithered over a band (the temporal upscaler blends it), so beards, brows and hair end in
// soft strands, not a cut edge; solid where the cover is
float cover = Paint < 0.16 ? saturate((saturate(Paint / 0.15) - 0.12) / 0.6) : 1.0;
float n1 = InterleavedGradientNoise(Parameters.SvPosition.xy + float2(17.0, 43.0), fr);
float hair = cover >= 0.999 ? 1.0 : (cover > n1 ? 1.0 : 0.0);
// a groomed figure (its groom shown): the texture's beard and brows go (their places in the figure's texture,
// blender/crowd_mh.py LAYOUT: Beard 1472-1984 x 0-512, Brows 704-960 x 512-640 of 2048 x 1024)
float inBeard = (UV.x > 0.71875 && UV.x < 0.96875 && UV.y < 0.5) ? 1.0 : 0.0;
float inBrows = (UV.x > 0.34375 && UV.x < 0.46875 && UV.y > 0.5 && UV.y < 0.625) ? 1.0 : 0.0;
hair *= (Gr > 0.999 && Paint < 0.16 && inBeard + inBrows > 0.5) ? 0.0 : 1.0;
// a MetaHuman head in its place: the figure's own skin and eyes above the cut go, and all its own hair near it
// (braids down the neck too; not its garments)
float mirh = (Cls > 2.5 && frac(Rnd * 5.37 + 0.11) > 0.5) ? -1.0 : 1.0;
float3 lp = P / max(Sz, 0.01);
float3 fp = float3(lp.x * cos(Yw) + lp.y * sin(Yw), (-lp.x * sin(Yw) + lp.y * cos(Yw)) * mirh, lp.z);
hair *= (Mh > 0.999 && length(fp - CP) < 40.0 && (Paint < 0.14 || (Paint < 0.35 && dot(fp - CP, CN) > 0.0))) ? 0.0 : 1.0;
float near = length(C) <= Near + Wd * frac(Rnd * 41.3 + 0.27) ? 1.0 : 0.0;
float up = State > 0.5 ? Wt : 1.0 - Wt;
float swap = SWAP;
float risen = State > 0.5 ? (n0 < swap ? 1.0 : 0.0) : (n0 < swap ? 0.0 : 1.0);
float thin = Solid * lerp(FeetLow, 1.0, saturate((P.z + 44.0) / 40.0));
return hair * near * risen * (thin > 0.999 ? 1.0 : (n0 < thin ? 1.0 : 0.0));""".replace("SWAP", SWAP_HLSL % "up"), F1,
                  {"Frame": (g.scalar("CrowdFrame", 0.0, -1350, 1880), ""), "C": (to_cam, ""), "P": (rel, ""), "Wt": (weight, ""), "State": (state, ""), "Rnd": (rnd, ""), "Paint": (tc, "Paint"),
                   "Gr": (groomed, ""), "UV": (uvs[0], ""), "Mh": (mhead, ""), "Sz": (size, ""), "Yw": (yaw, ""), "Cls": (cls, ""),
                   "CP": (g.vector("CutP", (0.0, 0.0, 1.0e6), -1350, 1940), ""), "CN": (g.vector("CutN", (0.0, 0.0, 1.0), -1350, 2000), ""), "Solid": (g.scalar("Solid", 1.0, -1350, 1580), ""), "FeetLow": (g.scalar("FeetLow", 1.0, -1350, 1700), ""),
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
    now = open(state).read().strip() if os.path.exists(state) else "missing"
    if now != "ready":
        raise RuntimeError("the audience's figures are not ready (assets/crowd/full/state: %s): run tools/crowd_build.sh, or "
                           "wait for the one that runs" % now)
    lay = json.load(open(os.path.join(full, "atlas.json")))
    tn = texture(import_files, os.path.join(full, "atlas_n.png"), False)
    tc = texture(import_files, os.path.join(full, "atlas_c.png"), True)
    tm = texture(import_files, os.path.join(full, "atlas_m.png"), False)
    if "rise" not in lay:
        raise RuntimeError("the atlas has no in-between poses: tools/polychromy_venv/bin/python tools/crowd_atlas_mh.py --rise")
    trn = texture(import_files, os.path.join(full, "atlas_r_n.png"), False)
    trc = texture(import_files, os.path.join(full, "atlas_r_c.png"), True)
    card = import_files([os.path.join(root, "assets", "crowd", "CrowdCard.fbx")], "/Game/Runtime")["CrowdCard"]
    ns = card.get_editor_property("nanite_settings")
    ns.set_editor_property("enabled", False)
    card.set_editor_property("nanite_settings", ns)
    ext = unreal.Vector(220, 220, 120)     # the card stands up to 1.25 m before its seat, turned any way
    card.set_editor_property("positive_bounds_extension", ext)
    card.set_editor_property("negative_bounds_extension", ext)
    card.set_material(0, card_material(lay, tn, tc, tm, trn, trc))
    assets.save_loaded_asset(card)
    files = sorted(glob.glob(os.path.join(full, "near", "Fig*.fbx")))
    # one texture a figure, for both its states (blender/crowd_mh.py)
    first = None
    for f in sorted(glob.glob(os.path.join(full, "near", "Fig*_C.png"))):
        tex = texture(import_files, f, True)
        first = first or tex
    # the heads at full detail and the skin's fine relief (tools/crowd_heads.py); the Mac app only (the browser's
    # copies leave the heads out: Platforms/Wasm/Config/WasmPakFileRules.ini, and the figures take their own textures)
    head = None
    for f in sorted(glob.glob(os.path.join(full, "near", "Fig*_H.png"))):
        tex = texture(import_files, f, True)
        head = head or tex
    detail = texture(import_files, os.path.join(full, "skin_detail.png"), False) if os.path.exists(os.path.join(full, "skin_detail.png")) else None
    near = near_material(first)
    # the earlier figures' textures (one per state, with normals, of 2026-12-16) go, now that the new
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

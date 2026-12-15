"""The spectators' figures: poses and dress as tapered capsules, shared by the crowd's image atlas
(tools/crowd_atlas.py) and the near ghosts' meshes (blender/crowd_meshes.py). Plain Python, no bpy.

A figure's own frame, in metres: x to its right, y forward (towards the arena), z up. The origin is
where it sits: the surface of its step, under the middle of the buttocks. The feet rest on the step
below, 0.44 m lower; a spectator who stands up stays on that lower step. The standing room on the
colonnade's roof is flat, so its seats are exported 0.44 m higher (tools/export_seats.py).

Eight kinds of figure, the atlas's dress index:
    0 toga, seated          1 toga, standing and cheering
    2 tunic, seated         3 tunic, standing and cheering
    4 hooded cloak, seated  5 tunic, standing at rest (the standing room)
    6 woman, seated         7 woman, standing and cheering
Each moves through a loop of FRAMES frames: a slow sway, a turn of the head and a gesture while
seated, arms pumping and a little bounce while cheering.
"""
import math

FRAMES = 16
KINDS = 8
STEP = 0.44                    # the feet's step below the seat
SEATED, CHEER, REST = 0, 1, 2
DRESS = ("toga", "toga", "tunic", "tunic", "cloak", "tunic", "woman", "woman")
POSE = (SEATED, CHEER, SEATED, CHEER, SEATED, REST, SEATED, CHEER)

UPPER_ARM, FOREARM = 0.29, 0.27
THIGH, SHIN = 0.42, 0.40


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def lerp(a, b, t):
    return add(a, mul(sub(b, a), t))


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def norm(a):
    n = math.sqrt(dot(a, a)) or 1.0
    return mul(a, 1.0 / n)


def elbow(shoulder, hand, pole):
    """Two-bone IK: the elbow between shoulder and hand, bent towards pole (a direction)."""
    d = sub(hand, shoulder)
    dist = min(math.sqrt(dot(d, d)), UPPER_ARM + FOREARM - 1e-3)
    axis = norm(d)
    hand = add(shoulder, mul(axis, dist))
    along = (UPPER_ARM ** 2 - FOREARM ** 2 + dist ** 2) / (2 * dist)
    out = math.sqrt(max(UPPER_ARM ** 2 - along ** 2, 0.0))
    side = norm(sub(pole, mul(axis, dot(pole, axis))))
    return add(add(shoulder, mul(axis, along)), mul(side, out)), hand


def lean_about(p, centre, angle):
    """Rotate p about the x axis through centre; a positive angle tips the top forward."""
    y, z = p[1] - centre[1], p[2] - centre[2]
    c, s = math.cos(angle), math.sin(angle)
    return (p[0], centre[1] + y * c + z * s, centre[2] - y * s + z * c)


def skeleton(kind, frame):
    """The joints of figure kind at frame (0..FRAMES-1)."""
    pose, dress = POSE[kind], DRESS[kind]
    ph = 2 * math.pi * frame / FRAMES
    female = dress == "woman"
    j = {}
    half_sh = 0.16 if female else 0.18
    if pose == SEATED:
        pelvis = (0.0, 0.03, 0.12)
        hip_z, hip_y = 0.10, 0.05
        for s, x in ((0, -0.10), (1, 0.10)):
            knee_y = hip_y + math.sqrt(THIGH ** 2 - (hip_z - 0.04) ** 2)
            j["hip%d" % s] = (x * 0.9, hip_y, hip_z)
            j["knee%d" % s] = (x, knee_y, 0.04)
            j["ankle%d" % s] = (x * 1.05, knee_y + 0.05, -STEP + 0.08)
            j["toe%d" % s] = (x * 1.1, knee_y + 0.18, -STEP + 0.025)
        lean = 0.10 + 0.06 * math.sin(ph) + (0.14 if dress == "tunic" else 0.0)
        sway = 0.015 * math.sin(ph + 1.0)
        spine = {"waist": (sway * 0.5, 0.02, 0.27), "chest": (sway, 0.01, 0.46), "neck": (sway, 0.02, 0.66),
                 "head": (sway * 1.2, 0.04, 0.77)}
        shoulder_z = 0.58
    else:
        feet_y, base = 0.48, -STEP
        bounce = 0.035 * max(0.0, math.sin(2 * ph)) if pose == CHEER else 0.0
        shift = 0.025 * math.sin(ph) if pose == REST else 0.0          # the weight moves from foot to foot
        for s, x in ((0, -0.10), (1, 0.10)):
            j["ankle%d" % s] = (x, feet_y, base + 0.08 + bounce * 0.3)
            j["toe%d" % s] = (x * 1.05, feet_y + 0.14, base + 0.025 + bounce * 0.2)
            j["knee%d" % s] = (x * 0.95 + shift, feet_y + 0.02, base + 0.48 + bounce * 0.7)
            j["hip%d" % s] = (x * 0.9 + shift * 1.5, feet_y - 0.03, base + 0.90 + bounce)
        hip = base + 0.90 + bounce
        pelvis = (shift * 1.5, feet_y - 0.03, hip + 0.02)
        lean = 0.04 + (0.05 * math.sin(2 * ph) if pose == CHEER else 0.0)
        sway, y0 = shift * 1.8, feet_y - 0.03
        spine = {"waist": (sway * 0.7, y0, hip + 0.16), "chest": (sway, y0 - 0.01, hip + 0.35),
                 "neck": (sway, y0, hip + 0.56), "head": (sway, y0 + 0.02, hip + 0.68)}
        shoulder_z = hip + 0.47
    shy = spine["chest"][1] - 0.01
    spine["sh0"] = (spine["chest"][0] - half_sh, shy, shoulder_z)
    spine["sh1"] = (spine["chest"][0] + half_sh, shy, shoulder_z)
    for k, p in spine.items():
        j[k] = lean_about(p, pelvis, lean)
    j["pelvis"] = pelvis
    # the head turns from side to side (only its centre moves a little: the figure has no face)
    turn = math.sin(ph * (1 if pose == SEATED else 2) + 0.6 * kind)
    h = j["head"]
    j["head"] = (h[0] + 0.012 * turn, h[1], h[2])
    j["fwd"] = norm((0.0, math.cos(lean), -math.sin(lean)))

    chest, waist = j["chest"], j["waist"]
    for s in (0, 1):
        side = -1.0 if s == 0 else 1.0
        sh = j["sh%d" % s]
        if pose == SEATED:
            # hands on the thighs; the right hand rises to point or wave for part of the loop
            rest = lerp(j["hip%d" % s], j["knee%d" % s], 0.55)
            rest = (rest[0] * 0.9, rest[1], rest[2] + 0.09)
            if dress == "tunic":
                rest = lerp(j["knee%d" % s], j["hip%d" % s], 0.15)          # elbows on the knees, leaning forward
                rest = (rest[0] * 0.8, rest[1], rest[2] + 0.12)
            lift = max(0.0, math.sin(ph - 0.8)) ** 2 if (s == 1 and dress in ("toga", "tunic")) else 0.0
            if dress == "woman":
                lift = 0.5 * max(0.0, math.sin(ph + 2.0)) ** 2 if s == 1 else 0.0
            hand = lerp(rest, add(sh, (side * 0.12, 0.30, 0.10)), lift)
            if dress == "toga" and s == 0:
                hand = add(lerp(chest, waist, 0.45), (side * 0.05, 0.14, 0.0))   # the left arm holds the fold
            pole = (side * 0.6, -0.4, -1.0)
        elif pose == CHEER:
            k = 0.5 + 0.5 * math.sin(2 * ph + (0.0 if s == 1 else math.pi))      # the arms pump in turn
            if dress == "woman":
                k = 0.35 + 0.35 * math.sin(2 * ph + s * 1.3)
            hand = lerp(add(sh, (side * 0.26, 0.20, 0.18)), add(sh, (side * 0.16, 0.12, 0.50)), k)
            if dress == "toga" and s == 0:
                hand = add(lerp(chest, waist, 0.4), (side * 0.06, 0.15, 0.0))
            pole = (side * 1.0, -0.2, -0.5)
        else:
            # at rest in the standing room: the arms folded
            hand = add(lerp(chest, waist, 0.55 if s == 0 else 0.45), (-side * 0.05, 0.16, 0.0 if s == 0 else 0.02))
            pole = (side * 0.8, 0.2, -1.0)
        j["elbow%d" % s], j["hand%d" % s] = elbow(sh, hand, norm(pole))
    return j


def capsules(kind, frame):
    """The figure as (a, b, ra, rb) tapered capsules, metres, in its own frame."""
    j = skeleton(kind, frame)
    dress, pose = DRESS[kind], POSE[kind]
    out = []

    def cap(a, b, ra, rb=None):
        out.append((a, b, ra, ra if rb is None else rb))

    female, cloak = dress == "woman", dress == "cloak"
    fwd = j["fwd"]
    head, neck, chest, waist, pelvis = j["head"], j["neck"], j["chest"], j["waist"], j["pelvis"]
    sh0, sh1 = j["sh0"], j["sh1"]
    shmid = lerp(sh0, sh1, 0.5)
    g = 0.92 if female else 1.0
    cap(head, head, 0.098 if female else 0.103)
    cap(neck, lerp(neck, head, 0.6), 0.058, 0.06)
    cap(lerp(sh0, shmid, 0.2), lerp(sh1, shmid, 0.2), 0.072 * g)
    cap(sub(shmid, (0, 0, 0.03)), chest, 0.13 * g, 0.155 * g)
    cap(chest, waist, 0.155 * g, 0.14 * g)
    cap(waist, pelvis, 0.14 * g, 0.155 * g)
    if female:
        for s in (0, 1):
            cap(sub(lerp(j["sh%d" % s], shmid, 0.25), (0, 0, 0.06)), lerp(j["hip%d" % s], j["sh%d" % s], 0.12), 0.085, 0.095)

    if not cloak:                                              # under a cloak the arms are hidden
        for s in (0, 1):
            k = 1.2 if (dress == "toga" and s == 0) else 1.0
            sh, el, ha = j["sh%d" % s], j["elbow%d" % s], j["hand%d" % s]
            cap(sh, el, 0.056 * k, 0.047 * k)
            cap(el, ha, 0.047 * k, 0.039 * k)
            cap(ha, ha, 0.044)
    if dress in ("toga", "woman"):
        # the drape from the left shoulder across the chest to the right hip, and down the back
        on = add(lerp(sh0, shmid, 0.35), (0, 0, 0.01))
        cap(on, add(j["hip1"], mul(fwd, 0.07)), 0.05, 0.07)
        cap(on, add(sub(pelvis, mul(fwd, 0.09)), (-0.06, 0, 0)), 0.05, 0.07)
    if female or cloak:
        # the palla, or the cloak's hood, drawn over the head and down onto the shoulders
        crown = sub(head, mul(fwd, 0.02 if female else 0.03))
        r = 0.116 if female else 0.125
        cap(crown, crown, r)
        cap(crown, sub(shmid, mul(fwd, 0.05)), r * 0.96, 0.13 if female else 0.15)
    if cloak:
        # a bell of cloth from the shoulders over the lap to the knees
        knees = lerp(j["knee0"], j["knee1"], 0.5)
        cap(shmid, add(knees, (0, -0.06, 0.02)), 0.19, 0.19)
        for s in (0, 1):
            side = -1.0 if s == 0 else 1.0
            cap(j["sh%d" % s], add(j["knee%d" % s], (side * 0.05, -0.08, 0.04)), 0.11, 0.13)

    if dress in ("toga", "woman", "cloak"):
        # one long garment below the waist, not two trouser legs
        hem = []
        for s in (0, 1):
            a = j["ankle%d" % s]
            hem.append((a[0], a[1], max(a[2] - 0.02, -STEP + 0.03)))
            cap(j["hip%d" % s], j["knee%d" % s], 0.12 * g, 0.115 * g)
            cap(j["knee%d" % s], hem[s], 0.115 * g, 0.115 * g)
        cap(j["knee0"], j["knee1"], 0.115 * g)
        cap(hem[0], hem[1], 0.115 * g)
        lap = lerp(hem[0], hem[1], 0.5) if pose != SEATED else lerp(j["knee0"], j["knee1"], 0.5)
        cap(pelvis, lap, 0.14 * g, 0.115 * g)
    else:
        for s in (0, 1):
            cap(j["hip%d" % s], j["knee%d" % s], 0.125, 0.12)
            cap(j["knee%d" % s], j["ankle%d" % s], 0.065, 0.048)
            cap(j["ankle%d" % s], j["toe%d" % s], 0.05, 0.043)
        if pose != SEATED:
            cap(j["knee0"], j["knee1"], 0.12)
        cap(pelvis, lerp(j["knee0"], j["knee1"], 0.5), 0.145, 0.12)
    return out


if __name__ == "__main__":
    for k in range(KINDS):
        c = capsules(k, 0)
        zs = [p[2] for a, b, ra, rb in c for p in (a, b)]
        print(k, DRESS[k], len(c), "capsules, z %.2f..%.2f" % (min(zs), max(zs)))

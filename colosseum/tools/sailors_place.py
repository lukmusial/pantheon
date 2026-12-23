"""Where the velarium's crew works (blender/sailors.py makes the figures): assets/sailors/placement.json for
ue/scripts/sailors.py.

The colonnade's roof over the timber gallery (blender/access.py: z 39.50, from 37.05 to 50.6 m out from the arena's
edge) holds the standing room of its first four metres or so (tier 4 of the seats, 39.5 to 43.1 m); the crew works
behind it, against the attic wall. Four groups round the ring, in the middle of bays well away from the four stairs
up to the roof (access.ROOF_STAIRS). In each group (our estimate, no source describes it): a line comes down from the
mast in the middle of the bay (build_colosseum.attic_ornaments: three masts a bay outside the attic, 43.35 to 55.75 m
up), over the attic's top and down its inner face to a block at chest height, and runs back along the roof; three or
four men haul on it, one belays it to a post (a bitt) beside the block, the boatswain calls, one coils the slack or
rests. The haulers stand where their hands meet the line (sailors.json: each figure's grip).

    python3 tools/sailors_place.py
"""
import json
import math
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "blender"))
import grid as G  # noqa: E402

OUT = os.path.join(ROOT, "assets", "sailors")
ROOF_Z = 39.50
WALL_D = 50.60              # the attic's inner face (the roof's outer edge)
OUTER_D = G.CAVEA_D + G.THIRD    # the outer face (grid.at offset 0)
MAST_V, MAST_BASE, MAST_TOP = -0.62, 43.35, 55.75
ATTIC_TOP = G.STOREY_TOP[3]
SEAT = 0.44                 # the figures' frame: the soles 0.44 below its origin
BLOCK_Z = 1.15              # the block on the wall, above the roof
# (bay, figures): each figure (name, role); haulers in order from the block
GROUPS = [
    (4, [("Fig60_0", "haul"), ("Fig61_0", "haul"), ("Fig63_0", "haul"), ("Fig62_1", "belay"), ("Fig65_0", "call")]),
    (24, [("Fig60_1", "haul"), ("Fig61_1", "haul"), ("Fig62_0", "haul"), ("Fig63_1", "coil")]),
    (44, [("Fig61_0", "haul"), ("Fig64_0", "haul"), ("Fig60_0", "haul"), ("Fig62_1", "belay")]),
    (64, [("Fig62_0", "haul"), ("Fig60_1", "haul"), ("Fig64_1", "rest")]),
]
HAUL_FIRST, HAUL_STEP = 1.25, 1.05      # metres from the block to the first hauler's grip, between haulers
# The working loops (blender/sailors.py CYCLES, crowd40): each man in his own time, so that no two move together. A
# group's stroke takes about 3 s (our estimate for a heavy line); each man's a little more or less, and his phase
# along it spread over the group (the line moves on as one or another pulls). The coiler and the resting man look
# about more slowly.
GROUP_PERIOD = [3.1, 3.4, 2.9, 3.6]
SLOW_PERIOD = {"coil": 6.3, "rest": 7.1}


def timing(g, i, role):
    """(phase 0-1, period s) of the i-th man of group g."""
    period = SLOW_PERIOD.get(role, GROUP_PERIOD[g % len(GROUP_PERIOD)] * (1.0 + 0.045 * ((i * 7) % 3 - 1)))
    phase = (0.13 + 0.41 * g + 0.37 * i + 0.05 * math.sin(3.7 * g + 1.3 * i)) % 1.0
    return round(phase, 4), round(period, 4)


def point(bay, u, d, z):
    """u metres along the bay from its middle (at the outer face's width), d out from the arena's edge."""
    t0, t1 = G.span(bay)
    v = OUTER_D - d
    a, b = G.at(t0, v), G.at(t1, v)
    w = math.dist(G.at(t0, 0.0)[:2], G.at(t1, 0.0)[:2])
    k = u / w + 0.5
    return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, z]


def axes(bay, u, d):
    """Unit vectors at (u, d): out (growing d) and along the ring (growing u)."""
    p, q, r = point(bay, u, d, 0), point(bay, u, d + 0.5, 0), point(bay, u + 0.5, d, 0)
    o = [(q[0] - p[0]) / 0.5, (q[1] - p[1]) / 0.5]
    a = [(r[0] - p[0]) / 0.5, (r[1] - p[1]) / 0.5]
    no, na = math.hypot(*o), math.hypot(*a)
    return [o[0] / no, o[1] / no], [a[0] / na, a[1] / na]


def stand(grip, at, facing):
    """The figure's origin (x, y) so that its grip (frame: x forward, y left) is at `at`, facing `facing`."""
    fx, fy = facing
    lx, ly = -fy, fx
    return [at[0] - fx * grip[0] - lx * grip[1], at[1] - fy * grip[0] - ly * grip[1]]


def main():
    meta = json.load(open(os.path.join(OUT, "sailors.json")))
    figures, ropes, follow, posts, blocks = [], [], [], [], []
    for gi, (bay, crew) in enumerate(GROUPS):
        if any(min((bay - s) % G.BAYS, (s - bay) % G.BAYS) < 3 for s in (9, 31, 49, 71)):
            raise SystemExit("group at bay %d is beside a stair to the roof" % bay)
        out, along = axes(bay, 0.0, WALL_D - 3.0)
        inward = [-out[0], -out[1]]
        block = point(bay, 0.0, WALL_D - 0.12, ROOF_Z + BLOCK_Z)
        line = [point(bay, 0.0, OUTER_D - MAST_V, MAST_TOP - 0.9), point(bay, 0.0, OUTER_D - MAST_V, ATTIC_TOP + 1.2),
                point(bay, 0.0, WALL_D + 0.05, ATTIC_TOP + 0.12), point(bay, 0.0, WALL_D - 0.10, ATTIC_TOP - 0.05), block]
        blocks.append(dict(at=block, out=out))
        along = [-1] * len(line)        # per point of the line: the hauler whose hands it follows (index into figures), or -1
        haul = [(n, m) for n, m in crew if m == "haul"]
        for i, (name, _) in enumerate(haul):
            g = meta[name]
            grip = [(g["hand_l"][k] + g["hand_r"][k]) / 2 for k in range(3)]
            s = HAUL_FIRST + i * HAUL_STEP
            at = point(bay, 0.0, WALL_D - 0.12 - s, 0.0)
            z = ROOF_Z + SEAT + grip[2]
            xy = stand(grip, at, out)
            phase, period = timing(gi, i, "haul")
            figures.append(dict(name=name, role="haul", bay=bay, at=[xy[0], xy[1], ROOF_Z + SEAT], facing=out, phase=phase, period=period))
            along.append(len(figures) - 1)
            line.append([at[0], at[1], z])
        last = line[-1]
        tail = point(bay, 0.0, WALL_D - 0.12 - HAUL_FIRST - len(haul) * HAUL_STEP - 0.3, ROOF_Z + 0.03)
        line += [tail, point(bay, 0.35, WALL_D - 0.12 - HAUL_FIRST - len(haul) * HAUL_STEP - 1.6, ROOF_Z + 0.03)]
        ropes.append(line)
        follow.append(along + [-1, -1])
        for name, role in crew:
            if role == "belay":
                g = meta[name]
                grip = [(g["hand_l"][k] + g["hand_r"][k]) / 2 for k in range(3)]
                post = point(bay, 1.0, WALL_D - 0.55, 0.0)
                top = ROOF_Z + SEAT + grip[2] - 0.04
                posts.append(dict(at=[post[0], post[1], ROOF_Z], height=top - ROOF_Z, radius=0.12))
                facing = [math.cos(math.atan2(out[1], out[0]) + 0.5), math.sin(math.atan2(out[1], out[0]) + 0.5)]
                xy = stand(grip, post, facing)
                phase, period = timing(gi, len(haul), role)
                figures.append(dict(name=name, role=role, bay=bay, at=[xy[0], xy[1], ROOF_Z + SEAT], facing=facing, phase=phase, period=period))
                # the line's turns on the post, from the block
                ropes.append([point(bay, 0.0, WALL_D - 0.35, ROOF_Z + BLOCK_Z - 0.1), [post[0], post[1], top - 0.12]])
                follow.append([-1, -1])
            elif role in ("call", "rest", "coil"):
                u, d, turn = {"call": (-1.7, WALL_D - 3.4, 0.25), "rest": (-1.5, WALL_D - 5.6, 2.4), "coil": (1.4, WALL_D - 5.2, -1.9)}[role]
                o, _ = axes(bay, u, d)
                a = math.atan2(o[1], o[0]) + turn
                p = point(bay, u, d, ROOF_Z + SEAT)
                phase, period = timing(gi, len(haul) + 1, role)
                figures.append(dict(name=name, role=role, bay=bay, at=p, facing=[math.cos(a), math.sin(a)], phase=phase, period=period))
                if role == "coil":
                    # the slack in loops hanging from his hands
                    g = meta[name]
                    fx, fy = math.cos(a), math.sin(a)
                    gx = (g["hand_l"][0] + g["hand_r"][0]) / 2
                    gy = (g["hand_l"][1] + g["hand_r"][1]) / 2
                    gz = ROOF_Z + SEAT + (g["hand_l"][2] + g["hand_r"][2]) / 2
                    cx, cy = p[0] + fx * gx - fy * gy, p[1] + fy * gx + fx * gy
                    for k, r in enumerate((0.19, 0.21, 0.23)):
                        loop = []
                        for j in range(13):
                            w = 2 * math.pi * j / 12
                            side = r * 0.55 * math.sin(w)
                            loop.append([cx - fy * side + fx * 0.02 * k, cy + fx * side + fy * 0.02 * k, gz - r + r * math.cos(w)])
                        ropes.append(loop)
                        follow.append([-1] * len(loop))
    for f in figures:
        f["yaw"] = math.degrees(math.atan2(f["facing"][1], f["facing"][0]))
    assert len(follow) == len(ropes) and all(len(f) == len(r) for f, r in zip(follow, ropes))
    json.dump(dict(figures=figures, ropes=ropes, follow=follow, posts=posts, blocks=blocks, rope_radius=0.018,
                   note="Blender metres (x, y, z); yaw degrees from +x towards +y; the figures' frame x forward"),
              open(os.path.join(OUT, "placement.json"), "w"), indent=1)
    print("%d sailors in %d groups (bays %s), %d lines, %d posts" % (len(figures), len(GROUPS), ", ".join(str(b) for b, _ in GROUPS), len(ropes), len(posts)))
    for f in figures:
        print("  %s %-5s bay %2d at %.2f %.2f %.2f yaw %.0f, phase %.2f of %.2f s" % (f["name"], f["role"], f["bay"], f["at"][0], f["at"][1], f["at"][2],
                                                                            f["yaw"], f["phase"], f["period"]))


if __name__ == "__main__":
    main()

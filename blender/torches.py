"""Iron wall cressets that light the gate passages and the corridors next to them, in the past state only.

One shared mesh (kit.place), front -Y away from the wall, foot (the bottom of the wall plate) at z = 0: a forged
plate, a bracket with a stay, and an open basket of bars holding a lump of pitch-soaked wood. The flame and its
light are added in Unreal (ue/scripts/build_scene.py place_torches) from SLOTS, written into the manifest.

Where: both side walls of the four axial passages, under the seats (8.9-19 m from the arena) and between the
third wall and ring 4 (22.8-36.7 m); the piers of the second and third walls where the passages cross the
corridors (ambulacra); and either side of the two arena gates (east and west) on the podium wall. Torches in
these passages are our assumption for a day of games: the corridors under the cavea had little daylight.
"""

import math

import grid as G
import kit as K
from kit import TAU, mesh, place
from parts import AXIAL, STAIRS, Pier, facing, inner

SLOTS = []                 # {"name", "kind", "position": flame base (Blender m), "yaw"}
FOOT = 2.05                # the plate's foot above the floor
FLAME = 0.40               # the flame's base above the foot: the top of the fuel in the basket
OUT = 0.33                 # the basket's axis in front of the wall


def model():
    m = mesh("Torch", "Iron", joints=False, shared=True)
    L = K.local
    m.box(L, -.055, .055, -.03, 0.0, 0.0, .38)                      # wall plate
    m.box(L, -.035, .035, -.045, -.03, .05, .09)                    # nail heads
    m.box(L, -.035, .035, -.045, -.03, .29, .33)
    m.tube([(0, -.03, .10), (0, -.16, .17), (0, -OUT + .02, .21)], .014, 6)     # bracket
    m.tube([(0, -.03, .33), (0, -.18, .27), (0, -OUT + .03, .23)], .011, 6)     # stay
    bars, r0, r1, z0, z1 = 6, .025, .115, .17, .43
    for i in range(bars):                                           # the basket's bars, flaring out
        a = TAU * (i + .5) / bars
        c, s = math.cos(a), math.sin(a)
        m.tube([(r0 * c, -OUT + r0 * s, z0), (r1 * .8 * c, -OUT + r1 * .8 * s, (z0 + z1) / 2), (r1 * c, -OUT + r1 * s, z1)], .008, 5)
    for r, z in ((r1, z1), (r1 * .62, .26)):                       # rings round the bars
        m.tube([(r * math.cos(TAU * k / 16), -OUT + r * math.sin(TAU * k / 16), z) for k in range(17)], .009, 5)
    m.lathe([(0, z0 - .02), (.03, z0 - .02), (.03, z0 + .02), (0, z0 + .02)], 8, 0.0, -OUT)   # collar under the basket
    f = mesh("TorchFuel", "Pitch", joints=False, shared=True)
    f.lathe([(0, .21), (.06, .24), (.09, .32), (.095, FLAME - .02), (.06, FLAME + .03), (0, FLAME + .04)], 10, 0.0, -OUT)


def add(name, kind, p, dx, dy):
    """A torch on the wall at p (x, y, floor z), facing (dx, dy) away from it."""
    yaw = facing(dx, dy)
    x, y, z = p
    place("Torch", (x, y, z + FOOT), yaw)
    place("TorchFuel", (x, y, z + FOOT), yaw)
    k = math.hypot(dx, dy)
    SLOTS.append({"name": name, "kind": kind, "position": [round(x + dx / k * OUT, 4), round(y + dy / k * OUT, 4), round(z + FOOT + FLAME, 4)],
                  "yaw": round(yaw, 2)})


def build():
    model()
    for bay in AXIAL:
        left, right = Pier(G.cavea, bay - 1), Pier(G.cavea, (bay) % G.BAYS)
        # side walls of the passage: the radial walls are .45 either side of the pier lines
        for d in (11.2, 16.4, 26.0, 32.2):
            for tag, p, u, sign in (("L", left, .45, 1.0), ("R", right, -.45, -1.0)):
                x, y, _ = p(u, d, 0.0)
                add("Passage_%d_%s_%d" % (bay, tag, round(d)), "passage", (x, y, 0.0), p.tx * sign, p.ty * sign)
        # the piers of the second and third walls, facing the corridors the passage crosses
        for b in (bay - 1, bay):
            p = Pier(G.at, b % G.BAYS)
            for v, out, tag in ((G.SECOND, -1.0, "A"), (G.SECOND + G.SECOND_T, 1.0, "B"), (G.THIRD, -1.0, "C")):
                if tag == "B" and b % G.BAYS in STAIRS:
                    continue                     # the flights' doorway cuts into that face
                x, y, _ = p(0.0, v, 0.0)
                add("Corridor_%d_%d_%s" % (bay, b % G.BAYS, tag), "corridor", (x, y, 0.0), p.dx * out, p.dy * out)
    for bay in (0, 40):                          # beside the arena gates, on the podium wall of the bays either side
        for side in (-1, 1):
            f = inner((bay + side) % G.BAYS)
            # on the coloured panel next to the gate, 3.5 cm proud of the wall, clear of the hatch in mid-bay (bay 39)
            u = f.true(-.65 * side, 0.0)
            a, b = f(u, -.035, 0.0), f(u, 1.0, 0.0)
            add("Gate_%d_%s" % (bay, "L" if side < 0 else "R"), "gate", (a[0], a[1], -.25), a[0] - b[0], a[1] - b[1])
    print("torches: %d" % len(SLOTS))

"""Checks on the exported meshes: overall sizes against reference/dimensions.md, parts that stand in both states
lie on each other, and the stairs from the ground to the seats can be walked.

    blender -b --factory-startup --python-exit-code 1 --python tools/check_geometry.py
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "blender"))
import grid as G  # noqa: E402

bad = []


def load(state, prefixes):
    out = {}
    folder = os.path.join(ROOT, "assets/architecture/fbx", state)
    for entry in json.load(open(os.path.join(folder, "manifest.json")))["objects"]:     # older files may lie beside them
        f, name = os.path.join(folder, entry["file"]), entry["part"]
        if prefixes and name.rsplit("_", 1)[0] not in prefixes:
            continue
        before = set(bpy.data.objects)
        bpy.ops.import_scene.fbx(filepath=f)
        for o in set(bpy.data.objects) - before:
            if o.type == "MESH":
                out[name] = ([o.matrix_world @ v.co for v in o.data.vertices], [tuple(p.vertices) for p in o.data.polygons])
    return out


def check(what, got, want, tol):
    ok = abs(got - want) <= tol
    print("%-46s %8.2f  published %8.2f  %s" % (what, got, want, "ok" if ok else "OFF"))
    if not ok:
        bad.append(what)


bpy.ops.wm.read_factory_settings(use_empty=True)
parts = ("Outer", "Attic", "Second", "Third", "Floors", "GroundFloor", "Cavea", "Balteus", "Aisles", "Radial", "Podium", "OuterTrim", "Vaults")
past, ruin = load("past", parts), load("ruin", ("Outer", "Attic", "Second", "Vaults", "OuterTrim"))
print("loaded", len(past), len(ruin))


def extent(prefix, axis):
    c = [v[axis] for n, (vs, _) in past.items() if n.rsplit("_", 1)[0] == prefix for v in vs]
    return min(c), max(c)


x, y = extent("Outer", 0), extent("Outer", 1)
check("long axis, wall face", x[1] - x[0], 188.0, .6)
check("short axis, wall face", y[1] - y[0], 156.0, .6)
check("height to the cornice", extent("OuterTrim", 2)[1], 48.5, .3)
px, py = extent("Podium", 0), extent("Podium", 1)
inner = [v for n, (vs, _) in past.items() if n.startswith("Podium_") for v in vs]
check("arena, half length", min(abs(v.x) for v in inner if abs(v.y) < 1.5), G.ARENA[0], .3)
check("arena, half width", min(abs(v.y) for v in inner if abs(v.x) < 1.5), G.ARENA[1], .3)

# every vertex of a part that stands today must lie on the finished building's surface too
for prefix in ("Outer", "Attic", "Second", "OuterTrim"):
    off = []
    for n, (vs, _) in ruin.items():
        if n.rsplit("_", 1)[0] == prefix:
            surface = BVHTree.FromPolygons(*past[n])
            off += [(surface.find_nearest(v)[3], n, tuple(round(c, 2) for c in v)) for v in vs]
    off.sort(reverse=True)
    print("%-10s %6d ruin vertices, farthest from the past state's surface: %.3f m %s" % (prefix, len(off), off[0][0], off[0][1:]))
    if off[0][0] > .03:     # where the ruin ends, its last corner is rounded (0.025 m) and the whole building's is not
        bad.append(prefix + " does not line up")

def solid(meshes):
    verts, faces = [], []
    for vs, fs in meshes:
        base = len(verts)
        verts += vs
        faces += [tuple(i + base for i in f) for f in fs]
    return BVHTree.FromPolygons(verts, faces)


tree = solid(past.values())


def walk(name, bay, path):
    """path: (u, d) points on the bay's inner frame; the walker keeps to the floor, steps up at most 0.45 m."""
    t0, t1 = G.span(bay)
    z, low, steep = 0.0, 9.0, 0.0
    if name == "upper":
        z = G.FLOORS[1]
    last = None
    for (ua, da), (ub, db) in zip(path, path[1:]):
        n = max(2, int(math.hypot((ub - ua) * 6, db - da) / .08))
        for i in range(n + 1):
            u, d = ua + (ub - ua) * i / n, da + (db - da) * i / n
            a, b = G.cavea(t0, d), G.cavea(t1, d)
            p = Vector((a[0] + (b[0] - a[0]) * (u + .5), a[1] + (b[1] - a[1]) * (u + .5), z + .5))
            hit = tree.ray_cast(p, Vector((0, 0, -1)), 2.0)[0]
            if hit is None:
                return "no floor at d %.1f, z %.1f" % (d, z)
            steep = max(steep, abs(hit.z - z))
            z = hit.z
            up = tree.ray_cast(Vector((p.x, p.y, z + .3)), Vector((0, 0, 1)), 30.0)[0]
            low = min(low, up.z - z if up else 9.0)
            here = Vector((p.x, p.y, z + 1.0))
            if last is not None and (here - last).length > 1e-4:
                block = tree.ray_cast(last, (here - last).normalized(), (here - last).length)[0]
                if block is not None:
                    return "blocked at d %.1f, z %.1f" % (d, z)
            last = here
    return "top %.2f, steepest step %.2f, least headroom %.2f" % (z, steep, low)


end = G.CAVEA_D - G.THIRD_T
results = {}
for bay in range(3, 80, 4):
    r = walk("ground", bay, [(0, end + 3.0), (0, end + .4), (-.25, end + .1), (-.25, 24.0), (.25, 24.0), (.25, end + .6)])
    results.setdefault(("ground to second floor", r), []).append(bay)
for bay in G.DOORS:
    r = walk("upper", bay, [(0, end + 1.5), (0, 20.6)])
    results.setdefault(("second floor to the first walkway", r), []).append(bay)
for (what, r), bays in results.items():
    print("%s: %s  (%d bays: %s)" % (what, r, len(bays), bays[:6]))
    if "top" not in r:
        bad.append(what)
# the ruin: flights that are open, the terrace all the way round, the ground-floor walk, the two long passages
tree = solid(load("ruin", ("Floors", "GroundFloor", "Third", "ThirdOut", "ThirdUpper", "Fins", "Crust", "Beds", "TerraceWall", "Arcade", "InnerArcade", "Radial", "PodiumRuin",
                           "PodiumCrust", "Kerb", "Second", "Vaults", "Forecourt", "EndWall", "Buttress", "Deck", "NewSeats")).values())
ruin_walks = {"ruin, ground to terrace": ("ground", (7, 23, 47, 63), [(0, end + 3.0), (0, end + .4), (-.25, end + .1), (-.25, 24.0), (.25, 24.0), (.25, end + .6)]),
              "ruin, terrace": ("upper", range(80), [(-.5, 23.4), (.5, 23.4)]),
              "ruin, behind the podium": ("ground", range(80), [(-.5, 6.9), (.5, 6.9)]),
              "ruin, round the arena": ("ground", range(80), [(-.5, 1.6), (.5, 1.6)]),
              "ruin, long passages": ("ground", (0, 40), [(0, end + 3.0), (0, 1.2)])}
for what, (kind, bays, path) in ruin_walks.items():
    got = {}
    for bay in bays:
        got.setdefault(walk(kind, bay, path).split(",")[0], []).append(bay)
    for r, where in got.items():
        print("%s: %s  (%d bays: %s)" % (what, r, len(where), where[:8]))
        want = {"ruin, ground to terrace": G.FLOORS[1], "ruin, terrace": G.FLOORS[1]}.get(what, 0.0)
        if "top" not in r or abs(float(r.split()[1]) - want) > .3:
            bad.append(what)
print("FAILED: " + "; ".join(dict.fromkeys(bad)) if bad else "ALL CHECKS PASS")

"""The Colosseum's neighbourhood in both states: the valley and its hills, roads, trees and, further off, the city as
low blocks. The monuments nearby: landmarks.py. Positions and sizes: reference/surroundings.json (sources in
reference/surroundings_research.md).

The data gives places in metres east and north of the Colosseum's centre; frame() turns them into the building's
axes (long axis on X, towards the east entrance). The ground is one mesh, a polar grid round the building: fine
next to the piazza, coarse at the horizon. Inside the piazza's paving it drops out of sight, and inside the outer
wall it has a hole, so the arena and the cellars under it stay clear.

Called from build_colosseum.py: build(state) adds the kit's parts; terrain(state) returns the ground object,
which is made outside the kit (it is an open surface, not a closed solid).
"""

import json
import math
import os
import random

import bmesh
import bpy
from mathutils import noise

import grid as G
import kit as K
from kit import TAU, mesh, place

DATA = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference", "surroundings.json")))
BEARING = math.radians(DATA["long_axis_bearing"])        # of the long axis towards the east entrance, from north
GROUND_Z = -0.52                                         # the top of the earth round the piazza (ground() in build_colosseum.py)
PAVED = 19.5                                             # the piazza's paving reaches this far out from the outer face
REACH = 2600.0                                           # the ground's edge; the fog hides it


def frame(e, n):
    """Metres east and north of the centre: the building's x and y."""
    return (e * math.sin(BEARING) + n * math.cos(BEARING), -e * math.cos(BEARING) + n * math.sin(BEARING))


def frame_yaw(bearing):
    """A compass bearing (degrees) of something's +X axis: its yaw in the building's axes (degrees, from +X towards +Y)."""
    return math.degrees(BEARING) - bearing


def out_from_wall(x, y):
    """Roughly how far a point lies outside the outer face (metres; negative inside)."""
    a, b = G.OUTER
    t = math.atan2(y / b, x / a)
    k = math.hypot(x / a, y / b)
    ex, ey = G.ellipse(a, b, t)
    return (k - 1.0) * math.hypot(ex, ey)


# --------------------------------------------------------------------------
# Height of the ground
# --------------------------------------------------------------------------

def smooth(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


class Hill:
    """A plateau: flat top inside an ellipse, slopes falling over `edge` metres."""

    def __init__(self, d):
        self.x, self.y = frame(*d["centre"])
        self.a, self.b = d["radii"]
        self.yaw = math.radians(frame_yaw(d.get("bearing", 90.0)))
        self.h, self.edge = d["height"], d.get("edge", 60.0)

    def __call__(self, x, y):
        dx, dy = x - self.x, y - self.y
        c, s = math.cos(self.yaw), math.sin(self.yaw)
        u, v = dx * c + dy * s, -dx * s + dy * c
        r = math.hypot(u / self.a, v / self.b)
        if r < 1e-6:
            return self.h
        rim = (r - 1.0) * math.hypot(u, v) / r                 # metres outside the top, along the line from its centre
        return self.h * smooth(1.0 - rim / self.edge)


def height_fn(state):
    hills = [Hill(d) for d in DATA["hills"]]
    raised = [(frame(*d["centre"]), d["radius"], d["edge"], d["height"]) for d in DATA.get("modern_ground", [])] if state == "ruin" else []

    def h(x, y):
        z = GROUND_Z
        for hill in hills:
            z = max(z, GROUND_Z + hill(x, y))
        for (cx, cy), r, edge, dz in raised:
            z = max(z, GROUND_Z + dz * smooth(1.0 - (math.hypot(x - cx, y - cy) - r) / edge))
        out = out_from_wall(x, y)
        if out > PAVED + 25.0:                                   # undulation away from the piazza
            z += (noise.noise((x / 140.0, y / 140.0, 3.7)) * 1.6 + noise.noise((x / 37.0, y / 37.0, 1.3)) * .35) * smooth((out - PAVED - 25.0) / 80.0)
        return z
    return h


def terrain(state):
    """The ground: a polar grid from just inside the paving to REACH, flat at GROUND_Z next to the piazza."""
    h = height_fn(state)
    a, b = G.OUTER
    rings = [8.0, PAVED - .6, PAVED - .1]
    o = PAVED + 1.5
    while o < REACH:
        rings.append(o)
        o = o * 1.045 + 1.5
    rings.append(REACH)
    n = 400
    verts, faces = [], []
    for o in rings:
        for j in range(n):
            t = TAU * j / n
            ex, ey = G.ellipse(a, b, t)
            nx, ny = G.normal(a, b, t)
            x, y = ex + nx * o, ey + ny * o
            z = -1.6 if o < PAVED - .3 else h(x, y)
            verts.append((x, y, z))
    for i in range(len(rings) - 1):
        for j in range(n):
            k = (j + 1) % n
            faces.append((i * n + j, i * n + k, (i + 1) * n + k, (i + 1) * n + j))
    data = bpy.data.meshes.new("Terrain")
    data.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(data)
    bm.normal_update()
    for f in bm.faces:
        if f.normal.z < 0:
            f.normal_flip()
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY")
    uv = bm.loops.layers.uv.new("UVMap")
    col = bm.loops.layers.color.new("Col")
    c = (0.5, 0.5, 0.0, 1.0)                                     # one block: a tint per face made facets of the grass
    for f in bm.faces:
        f.smooth = True
        for loop in f.loops:
            loop[uv].uv = (-1000.0, -1000.0)                     # as the kit's jointless parts: the material draws no joints
            loop[col] = c
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new("Terrain", data)
    bpy.context.scene.collection.objects.link(obj)
    obj["material"] = "Grass" if state == "ruin" else "Ground"
    K.OBJECTS["Terrain"] = K.Mesh("Terrain", obj["material"], joints=False)   # no faces: finish() skips it, export() reads it
    return obj


# --------------------------------------------------------------------------
# Draped strips: roads, paths, lawns
# --------------------------------------------------------------------------

def strip(m, h, pts, width, lift=.05, step=6.0):
    """A band `width` wide along the polyline pts (building axes), laid on the ground, 0.4 m thick."""
    dense = []
    for p, q in zip(pts, pts[1:]):
        k = max(1, int(math.dist(p, q) / step))
        dense += [(p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k) for i in range(k)]
    dense.append(pts[-1])
    for p, q in zip(dense, dense[1:]):
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L * .3, dy / L * .3                       # a little longer than the segment, so the joints close
        sx, sy = -dy / L * width / 2, dx / L * width / 2
        p0, q0 = (p[0] - ux, p[1] - uy), (q[0] + ux, q[1] + uy)
        quad = [(p0[0] - sx, p0[1] - sy), (q0[0] - sx, q0[1] - sy), (q0[0] + sx, q0[1] + sy), (p0[0] + sx, p0[1] + sy)]
        top = [(x, y, h(x, y) + lift) for x, y in quad]
        m.prism([(x, y, z - .4) for x, y, z in top], top)


def inside(outline, x, y):
    c = False
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def patch(m, h, outline, lift=.03, cell=8.0):
    """An area laid on the ground (building axes), in cells so it follows the slope."""
    xs, ys = [p[0] for p in outline], [p[1] for p in outline]
    x = min(xs)
    while x < max(xs):
        y = min(ys)
        while y < max(ys):
            if inside(outline, x + cell / 2, y + cell / 2) and out_from_wall(x + cell / 2, y + cell / 2) > PAVED - 1.0:
                q = [(x, y), (x + cell, y), (x + cell, y + cell), (x, y + cell)]
                top = [(u, v, h(u, v) + lift) for u, v in q]
                m.prism([(u, v, z - .4) for u, v, z in top], top)
            y += cell
        x += cell


# --------------------------------------------------------------------------
# Trees and houses: a few meshes, many copies
# --------------------------------------------------------------------------

def lump(m, cx, cy, cz, rx, rz, n=10):
    m.lathe([(0.0, cz - rz)] + [(rx * math.sin(math.pi * i / 6), cz - rz * math.cos(math.pi * i / 6)) for i in range(1, 6)] + [(0.0, cz + rz)], n, cx, cy)


def tree_meshes():
    if "PineCrown" in K.OBJECTS:
        return
    rng = random.Random(12)
    # umbrella pine: a bare trunk that leans and forks, a broad flat crown of several lumps
    t = mesh("PineTrunk", "Bark", joints=False, shared=True)
    t.tube([(0, 0, -.5), (.3, 0, 5), (.9, .2, 10), (1.2, .3, 13.5)], .35, 8)
    t.tube([(.9, .2, 10), (-.6, .8, 12.5), (-1.4, 1.1, 13.4)], .2, 6)
    c = mesh("PineCrown", "Foliage", joints=False, shared=True)
    for i in range(7):
        a = TAU * i / 7
        lump(c, .2 + 3.6 * math.cos(a), .5 + 3.6 * math.sin(a), 14.3 + rng.uniform(-.4, .5), rng.uniform(2.6, 3.4), rng.uniform(1.1, 1.6))
    lump(c, .2, .5, 14.8, 3.4, 1.5)
    # Italian cypress: a narrow dark spindle
    t = mesh("CypressTrunk", "Bark", joints=False, shared=True)
    t.tube([(0, 0, -.5), (0, 0, 2.5)], .25, 6)
    c = mesh("CypressCrown", "FoliageDark", joints=False, shared=True)
    c.lathe([(0, 1.0)] + [(1.25 * math.sin(math.pi * min(1.0, i / 9.0) * .5 + .3) * (1 - i / 14.0), 1.0 + i) for i in range(1, 14)] + [(0, 15.5)], 10)
    # a broad-leaved tree (plane, holm oak): a rounder crown on a short trunk
    t = mesh("OakTrunk", "Bark", joints=False, shared=True)
    t.tube([(0, 0, -.5), (.2, 0, 3.5), (.5, .3, 6)], .4, 8)
    c = mesh("OakCrown", "Foliage", joints=False, shared=True)
    for i in range(6):
        a = TAU * i / 6
        lump(c, 2.4 * math.cos(a), 2.4 * math.sin(a), 7.5 + rng.uniform(-.8, .8), rng.uniform(2.4, 3.0), rng.uniform(2.0, 2.6))
    lump(c, 0, 0, 9.0, 3.0, 2.6)


def tree(kind, x, y, h, rng, scale=None, lift=0.0):
    s = scale or rng.uniform(.8, 1.15)
    yaw = rng.uniform(0, 360)
    z = h(x, y) + lift
    for p in ("Trunk", "Crown"):
        place({"pine": "Pine", "cypress": "Cypress", "oak": "Oak"}[kind] + p, (x, y, z), yaw, s)


HOUSES = (("A", 18.0, 14.0, 4), ("B", 26.0, 16.0, 5), ("C", 12.0, 12.0, 3), ("D", 34.0, 22.0, 6), ("E", 22.0, 22.0, 4))    # width, depth, storeys
STOREY = 3.4
WINDOWS_WITHIN = 450.0
TINTS = ("Ochre", "Red", "Pale")


def house_meshes():
    for name, w, d, n in HOUSES:
        top = n * STOREY
        for tint in TINTS:
            key = "House%s_%s" % (name, tint)
            if key not in K.OBJECTS:
                mesh(key, "Stucco" + tint, joints=False, shared=True).box(K.local, -w / 2, w / 2, -d / 2, d / 2, -6.0, top)   # deep foot for slopes
        win = mesh("Windows" + name, "Window", joints=False, shared=True)
        if not win.f:                                 # dark windows proud of the long faces, storey by storey
            for k in range(n):
                z0 = k * STOREY + 1.0
                for i in range(int(w // 3.2)):
                    u = -w / 2 + 1.6 + i * 3.2
                    for side in (-1, 1):
                        v0, v1 = sorted((side * d / 2, side * (d / 2 + .05)))
                        win.box(K.local, u - .5, u + .5, v0, v1, z0, z0 + 1.6)
        r = "Roof" + name
        if r not in K.OBJECTS:
            m = mesh(r, "RoofTiles", joints=False, shared=True)
            rise, ov = min(w, d) * .22, .5
            base = [(-w / 2 - ov, -d / 2 - ov), (w / 2 + ov, -d / 2 - ov), (w / 2 + ov, d / 2 + ov), (-w / 2 - ov, d / 2 + ov)]
            ridge = (w - d) / 2 if w > d else 0.0
            m.solid([(x, y, top) for x, y in base] + [(-ridge, 0, top + rise), (ridge + 1e-3, 0, top + rise)],
                    [(3, 2, 1, 0), (0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)])


def house(x, y, h, rng, yaw, kinds="ABCDE"):
    name = rng.choice(kinds)
    w, d = next((w, d) for k, w, d, n in HOUSES if k == name)
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    z = min(h(x + u * c - v * s, y + u * s + v * c) for u in (-w / 2, w / 2) for v in (-d / 2, d / 2))
    tint = rng.choice(("Ochre", "Ochre", "Red", "Pale"))
    near = math.hypot(x, y) < WINDOWS_WITHIN                # further off the windows are lost in the haze
    for p in ("House%s_%s" % (name, tint), "Roof" + name) + (("Windows" + name,) if near else ()):
        place(p, (x, y, z), yaw, 1.0)


def blocked(x, y, zones):
    return any(math.hypot(x - cx, y - cy) < r for (cx, cy), r in zones)


def near_road(x, y, lines):
    """Within half a road's width and a house's half-size of any road."""
    for pts, w in lines:
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            t = max(0.0, min(1.0, ((x - x0) * dx + (y - y0) * dy) / (dx * dx + dy * dy)))
            if math.hypot(x - x0 - t * dx, y - y0 - t * dy) < w / 2 + 16.0:
                return True
    return False


def city(state, h, rng):
    """Blocks of houses on a jittered grid, between the open ground near the Colosseum and the horizon."""
    c = DATA["city"][state]
    zones = [(frame(*z["centre"]), z["radius"]) for z in DATA["open"][state]]
    pitch, lim = c["pitch"], c["reach"]
    gy = math.radians(frame_yaw(c["grid_bearing"]))
    kinds = c.get("kinds", "ABCDE")
    lines = [([frame(*q) for q in r["line"]], r["width"]) for r in DATA["roads"][state]]
    k = int(lim / pitch)
    count = 0
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            u, v = (i + rng.uniform(-.2, .2)) * pitch, (j + rng.uniform(-.2, .2)) * pitch
            x, y = u * math.cos(gy) - v * math.sin(gy), u * math.sin(gy) + v * math.cos(gy)
            if math.hypot(x, y) > lim or out_from_wall(x, y) < c["clear"] or blocked(x, y, zones) or rng.random() > c["density"] or near_road(x, y, lines):
                continue
            house(x, y, h, rng, math.degrees(gy) + rng.choice((0, 90, 180, 270)) + rng.uniform(-4, 4), kinds)
            count += 1
    print("city:", count, "houses")


def woods(state, h, rng):
    """Trees in groups and along lines, as reference/surroundings.json lists them."""
    count = 0
    for g in DATA["trees"][state]:
        if "line" in g:
            pts = [frame(*p) for p in g["line"]]
            for p, q in zip(pts, pts[1:]):
                k = max(1, int(math.dist(p, q) / g["spacing"]))
                for i in range(k):
                    x, y = p[0] + (q[0] - p[0]) * i / k, p[1] + (q[1] - p[1]) * i / k
                    tree(g["kind"], x + rng.uniform(-1, 1), y + rng.uniform(-1, 1), h, rng, lift=g.get("lift", 0.0))
                    count += 1
        else:
            cx, cy = frame(*g["centre"])
            for _ in range(g["count"]):
                a, r = rng.uniform(0, TAU), g["radius"] * math.sqrt(rng.random())
                x, y = cx + r * math.cos(a), cy + r * math.sin(a)
                if out_from_wall(x, y) < PAVED + 6:
                    continue
                kind = g["kind"] if g["kind"] != "mixed" else rng.choice(("pine", "pine", "oak", "oak", "cypress"))
                tree(kind, x, y, h, rng, lift=g.get("lift", 0.0))
                count += 1
    print("trees:", count)


def roads(state, h):
    for r in DATA["roads"][state]:
        strip(mesh("Road" + r["material"], r["material"], joints="box"), h, [frame(*p) for p in r["line"]], r["width"])
    for a in DATA.get("areas", {}).get(state, []):
        patch(mesh("Area" + a["material"], a["material"], joints="box"), h, [frame(*p) for p in a["outline"]])


def build(state):
    import landmarks as L
    rng = random.Random(1930 if state == "ruin" else 130)
    h = height_fn(state)
    tree_meshes()
    house_meshes()
    roads(state, h)
    L.build(state, h, frame, frame_yaw, DATA)
    woods(state, h, rng)
    city(state, h, rng)

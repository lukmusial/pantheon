"""The Colosseum's neighbourhood in both states: the valley and its hills, roads, trees and, further off, the city as
low blocks. The monuments nearby: landmarks.py; the trees themselves: trees.py. Positions and sizes:
reference/surroundings.json (sources in reference/surroundings_research.md).

The data gives places in metres east and north of the Colosseum's centre; frame() turns them into the building's
axes (long axis on X, towards the east entrance). The ground is one mesh, a polar grid round the building: fine
next to the piazza, coarse at the horizon. Inside the piazza's paving it drops out of sight, and inside the outer
wall it has a hole, so the arena and the cellars under it stay clear. Under the streets and squares it is let
down a little, so that the coarse grid cannot poke through them.

Streets are splines through the data's points, so they bend where the real ones bend and meet at their own
angles. Modern ones get a travertine kerb and a pavement each side, Roman ones (the past) basalt kerbs and raised
side walks, the crepidines; the old Roman road in the ruin lies bare, grass in its joints. Their UVs carry metres
across the street in U (Unreal turns V over on import) and metres along it in V, so the materials can lay tyre
tracks, ruts and worn edges across it. Squares are cells clipped to a rounded outline, with a kerb round them.
Gravel and earth paths are not meshes: they are drawn into the ground map, which the ground's material reads,
so they fade into the grass instead of ending at a cut edge.

The ground map (assets/textures/Ground/GroundMap_<State>.png, MAP_PX pixels over MAP_HALF metres either way of
the centre, the building's +Y up): red is worn or bare earth (paths, verges, round the squares, under dense
crowns; in the past the trodden valley), green the shade of the crowns, blue gravel, alpha dryness. Beyond it the
material carries on with its own noise.

Called from build_colosseum.py: build(state) adds the kit's parts; terrain(state) returns the ground object,
which is made outside the kit (it is an open surface, not a closed solid). terrain() runs after the kit's
finish(), so it also swaps in the meshes that need their own UVs and normals (trees.dress()) and scatters the
grass tufts on the finished ground.
"""

import json
import math
import os
import random

import bmesh
import bpy
import numpy as np
from mathutils import Vector, geometry, noise
from mathutils.bvhtree import BVHTree

import grid as G
import kit as K
import trees as T
from kit import TAU, mesh, place

DATA = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference", "surroundings.json")))
BEARING = math.radians(DATA["long_axis_bearing"])        # of the long axis towards the east entrance, from north
GROUND_Z = -0.52                                         # the top of the earth round the piazza (ground() in build_colosseum.py)
PAVED = 19.5                                             # the piazza's paving reaches this far out from the outer face
REACH = 2600.0                                           # the ground's edge; the fog hides it
MAP_HALF, MAP_PX = 640.0, 4096                           # the ground map: metres from the centre to its edge, pixels across
MAP_FILE = os.path.join(T.TEXTURES, "Ground", "GroundMap_%s.png")
TUFT_COUNT = {"ruin": 40000, "past": 12000}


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


# --------------------------------------------------------------------------
# The ground
# --------------------------------------------------------------------------

def carve(xy):
    """How far to let the ground down (metres) at points xy (n x 2): 0.15 m under a street and its pavements,
    0.3 m under a square, back to nothing 3 m beyond, so the coarse grid never pokes through them. Deeper, and
    the streets stood on banks above the grass."""
    out = np.zeros(len(xy))
    for r in ROADS:
        if r.style == "path":
            continue
        reach = r.reach() + 3.0
        lo, hi = r.pts.min(0) - reach, r.pts.max(0) + reach
        near = np.flatnonzero(np.all((xy > lo) & (xy < hi), 1))
        if not len(near):
            continue
        k = np.clip((reach - seg_distance(xy[near], r.pts)) / 3.0, 0, 1)
        out[near] = np.maximum(out[near], .15 * k * k * (3 - 2 * k))
    for a in AREAS:
        poly = np.array(a.outline)
        lo, hi = poly.min(0) - 4, poly.max(0) + 4
        near = np.flatnonzero(np.all((xy > lo) & (xy < hi), 1))
        if not len(near):
            continue
        d = seg_distance(xy[near], np.vstack([poly, poly[:1]]))
        ins = points_inside(a.outline, xy[near, 0], xy[near, 1])
        k = np.where(ins, 1.0, np.clip((4.0 - d) / 4.0, 0, 1))
        out[near] = np.maximum(out[near], .3 * k)
    return out


def terrain(state):
    """The ground: a polar grid from just inside the paving to REACH, flat at GROUND_Z next to the piazza.
    It runs after the kit's finish(): first the trees' and streets' own meshes are swapped in, and at the end
    the grass tufts are scattered on this very surface."""
    T.dress()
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
    down = carve(np.array([(x, y) for x, y, _ in verts]))
    verts = [(x, y, z - (dz if z > -1.0 else 0.0)) for (x, y, z), dz in zip(verts, down)]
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
    obj["material"] = "Terrain" + state.capitalize()            # the ground master with this state's map
    K.OBJECTS["Terrain"] = K.Mesh("Terrain", obj["material"], joints=False)   # no faces: finish() skips it, export() reads it
    scatter_tufts(state, data)
    return obj


# --------------------------------------------------------------------------
# Streets: splines with kerbs, pavements and crepidines; squares
# --------------------------------------------------------------------------

ROADS, AREAS = [], []
KERBS = {"travertine": (.22, .14, "Kerb"), "basalt": (.40, .30, "KerbBasalt")}           # width, height above the road, material
SURFACE = {("Asphalt", "modern"): "RoadAsphalt", ("Cobbles", "modern"): "RoadSetts", ("Basalt", "roman"): "RoadBasalt",
           ("Basalt", "ancient"): "RoadBasaltOld"}
WALK = {"modern": "Sidewalk", "roman": "Crepido"}
AREA_SURFACE = {"Cobbles": "AreaSetts", "Basalt": "AreaBasalt"}


def seg_distance(p, line):
    """Distance from each point p (n x 2) to the polyline (m x 2)."""
    best = np.full(len(p), np.inf)
    a, b = line[:-1], line[1:]
    for i in range(0, len(a), 256):
        aa, bb = a[i:i + 256], b[i:i + 256]
        d = bb - aa
        L2 = np.maximum((d * d).sum(1), 1e-9)
        t = np.clip(((p[:, None, :] - aa[None]) * d[None]).sum(2) / L2[None], 0, 1)
        q = aa[None] + t[..., None] * d[None]
        best = np.minimum(best, np.sqrt(((p[:, None, :] - q) ** 2).sum(2)).min(1))
    return best


def catmull(pts, step):
    """A centripetal Catmull-Rom spline through pts, points about `step` apart: corners become bends, and the
    curve never overshoots into loops. A line that ends where it starts is closed."""
    P = [np.array(p, float) for p in pts]
    closed = np.linalg.norm(P[0] - P[-1]) < 1e-6
    if closed:
        P = P[:-1]
        ext = [P[-1]] + P + [P[0], P[1]]
    else:
        ext = [2 * P[0] - P[1]] + P + [2 * P[-1] - P[-2]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1:i + 3]
        t0 = 0.0
        t1 = t0 + max(np.linalg.norm(p1 - p0), 1e-6) ** .5
        t2 = t1 + max(np.linalg.norm(p2 - p1), 1e-6) ** .5
        t3 = t2 + max(np.linalg.norm(p3 - p2), 1e-6) ** .5
        k = max(1, int(np.linalg.norm(p2 - p1) / step))
        for j in range(k):
            t = t1 + (t2 - t1) * j / k
            a1 = (t1 - t) / (t1 - t0) * p0 + (t - t0) / (t1 - t0) * p1
            a2 = (t2 - t) / (t2 - t1) * p1 + (t - t1) / (t2 - t1) * p2
            a3 = (t3 - t) / (t3 - t2) * p2 + (t - t2) / (t3 - t2) * p3
            b1 = (t2 - t) / (t2 - t0) * a1 + (t - t0) / (t2 - t0) * a2
            b2 = (t3 - t) / (t3 - t1) * a2 + (t - t1) / (t3 - t1) * a3
            out.append((t2 - t) / (t2 - t1) * b1 + (t - t1) / (t2 - t1) * b2)
    out.append(P[0] if closed else P[-1])
    return np.array(out)


def chaikin(outline, rounds=3):
    """A closed outline with its corners cut round."""
    pts = [np.array(p, float) for p in outline]
    for _ in range(rounds):
        new = []
        for p, q in zip(pts, pts[1:] + pts[:1]):
            new += [p * .75 + q * .25, p * .25 + q * .75]
        pts = new
    return [tuple(p) for p in pts]


def inside(outline, x, y):
    c = False
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            c = not c
    return c


def points_inside(outline, X, Y):
    """inside() for whole arrays of points."""
    c = np.zeros(np.shape(X), bool)
    for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):
        if y0 == y1:
            continue
        c ^= ((Y > y0) != (Y > y1)) & (X < x0 + (Y - y0) * (x1 - x0) / (y1 - y0))
    return c


class Road:
    """One street or path of the data: its spline and its cross-section."""

    def __init__(self, d, state, order):
        self.d, self.name = d, d["name"]
        self.style = d.get("style", "modern" if state == "ruin" else "roman")
        self.material = d["material"]
        self.pts = catmull([frame(*p) for p in d["line"]], 2.0 if self.style != "path" else 1.5)
        self.hw = d["width"] / 2
        self.walk = d.get("walk", [0.0, 0.0])
        self.kw, self.kh, self.kerb_mat = KERBS.get(d.get("kerb"), (0.0, 0.0, None))
        self.lift = .06 + .012 * min(order, 8)               # later streets lie a hair higher where two cross
        tang = np.gradient(self.pts, axis=0)
        tang /= np.linalg.norm(tang, axis=1)[:, None]
        self.left = np.stack([-tang[:, 1], tang[:, 0]], 1)
        self.s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(self.pts, axis=0), axis=1))])

    def reach(self):
        """Half the street's whole width, kerb and the wider pavement included."""
        return self.hw + self.kw + max(self.walk)

    def covers(self, x, y, margin=0.0):
        """Is (x, y) on this street's carriageway?"""
        return seg_distance(np.array([[x, y]]), self.pts)[0] < self.hw + margin


class Sheet:
    """An open mesh built here with two UV sets, swapped into the kit's placeholder by trees.dress()."""

    def __init__(self):
        self.v, self.t, self.uv0, self.uv1, self.keys = [], [], [], [], {}

    def add(self, p, uv0, uv1=(0.0, 0.0), key=None):
        if key is not None and key in self.keys:
            return self.keys[key]
        self.v.append(tuple(p))
        self.uv0.append(uv0)
        self.uv1.append(uv1)
        if key is not None:
            self.keys[key] = len(self.v) - 1
        return len(self.v) - 1

    def quad(self, a, b, c, d):
        self.t += [(a, b, c), (a, c, d)]

    def grid(self, rows, keep=None):
        """Quads between consecutive rows of vertex indices; keep(i) false leaves out the band after row i."""
        for i, (r0, r1) in enumerate(zip(rows, rows[1:])):
            if keep and not keep(i):
                continue
            for j in range(len(r0) - 1):
                self.quad(r0[j], r0[j + 1], r1[j + 1], r1[j])

    def register(self, name, material, each=False):
        """Hand the mesh to trees.own(), its faces turned to look up: all of them together, as the sum of their
        upward parts says (a kerb's sides keep facing out), or each triangle on its own (each)."""
        if not self.t:
            return
        V, F = np.array(self.v), np.array(self.t)
        up = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])[:, 2]
        flip = up < 0 if each else np.full(len(F), up.sum() < 0)
        F[flip] = F[flip][:, ::-1]
        T.own(name, material, (self.v, [tuple(f) for f in F.tolist()], self.uv0, self.uv1, None), shared=False)


def safe(name):
    return "".join(c for c in name.title() if c.isalnum())


def blocked_edge(road, x, y):
    """Where a kerb or pavement must stop: on another street, on a square, or on the building's paving."""
    if out_from_wall(x, y) < PAVED + .5 or any(inside(a.outline, x, y) for a in AREAS):
        return True
    return any(r is not road and r.style != "path" and r.covers(x, y, .3) for r in ROADS)


def build_road(road, h):
    """The carriageway, cambered and following the ground, then on each side a kerb and a pavement where the
    data asks for them and no other street or square is in the way. Without a kerb the edge drops into the
    ground as a short skirt. UV0: (metres across from the middle, metres along); UV1.x: across, -1 to 1."""
    if road.style == "path":
        return
    key = "Road" + safe(road.name)
    hw, n = road.hw, max(3, int(math.ceil(road.d["width"] / 2.5)) | 1)
    camber = .018 * hw
    surf = Sheet()
    rows, edge_z = [], []
    for p, l, s in zip(road.pts, road.left, road.s):
        row, zs = [], []
        for t in np.linspace(-hw, hw, n):
            x, y = p + l * t
            z = h(x, y) + road.lift + camber * (1 - (t / hw) ** 2)
            row.append(surf.add((x, y, z), (t, s), (t / hw, 0.0)))
            zs.append(z)
        rows.append(row)
        edge_z.append((zs[0], zs[-1]))
    mids = (road.pts[:-1] + road.pts[1:]) / 2
    on_square = [out_from_wall(*m) < PAVED or any(inside(a.outline, *m) for a in AREAS) for m in mids]
    surf.grid(rows, keep=lambda i: not on_square[i])
    kerb, walk = Sheet(), Sheet()
    for side in (-1, 1):                      # -1: the edge at t = -hw, 1: the other
        wl = road.walk[0 if side > 0 else 1]
        free = [not blocked_edge(road, *(p + l * side * (hw + road.kw * .5 + .05))) for p, l in zip(road.pts, road.left)]
        ez = [e[1] if side > 0 else e[0] for e in edge_z]
        flip = (lambda rs: rs) if side > 0 else (lambda rs: [r[::-1] for r in rs])
        if not road.kw:                        # no kerb: a skirt down into the ground
            sk = [[surf.add((*(p + l * side * hw), z), (side * hw, s), (side * 1.0, 0.0)),
                   surf.add((*(p + l * side * (hw + .05)), z - .55), (side * (hw + .6), s), (side * 1.1, 0.0))]
                  for p, l, s, z in zip(road.pts, road.left, road.s, ez)]
            surf.grid(flip(sk), keep=lambda i: not on_square[i])
            continue
        krows, wrows = [], []
        o0, o1 = hw, hw + road.kw
        for p, l, s, z in zip(road.pts, road.left, road.s, ez):
            x0, y0 = p + l * side * o0
            x1, y1 = p + l * side * o1
            top = h(x1, y1) + road.lift + road.kh
            prof = [((x0, y0, z - .05), 0.0), ((x0, y0, z + road.kh), road.kh + .05), ((x1, y1, top), road.kh + .05 + road.kw)]
            if not wl:                         # the back of the kerb: a short slope of earth down to the ground
                x2, y2 = p + l * side * (o1 + .5)
                prof.append(((x2, y2, h(x2, y2) - .2), road.kh + .05 + road.kw + .6))
            krows.append([kerb.add(q, (u, s), (u, 0.0)) for q, u in prof])
            if wl:
                ws = []
                for f in ((0.0, .5, 1.0) if wl > 2.5 else (0.0, 1.0)):
                    x, y = p + l * side * (o1 + wl * f)
                    ws.append(walk.add((x, y, h(x, y) + road.lift + road.kh), (wl * f, s), (f, 0.0)))
                x, y = p + l * side * (o1 + wl + .6)      # the pavement's outer edge slopes down into the ground
                ws.append(walk.add((x, y, h(x, y) - .2), (wl + .65, s), (1.2, 0.0)))
                wrows.append(ws)
        keep = (lambda fr: lambda i: fr[i] and fr[i + 1] and not on_square[i])(free)
        kerb.grid(flip(krows), keep)
        if wl:
            walk.grid(flip(wrows), keep)
    surf.register(key, SURFACE.get((road.material, road.style), "RoadAsphalt"))
    if road.kw:
        kerb.register(key + "Kerb", road.kerb_mat)
        walk.register(key + "Walk", WALK.get(road.style, "Sidewalk"))


class Area:
    def __init__(self, d):
        self.d, self.name = d, d["name"]
        self.outline = chaikin([frame(*p) for p in d["outline"]])
        self.kw, self.kh, self.kerb_mat = KERBS.get(d.get("kerb"), (0.0, 0.0, None))


def clip(poly, x0, y0, x1, y1):
    """The part of a polygon inside an axis-aligned rectangle (Sutherland-Hodgman)."""
    def cut(pts, keep, at):
        out = []
        for i, p in enumerate(pts):
            q = pts[i - 1]
            if keep(p):
                if not keep(q):
                    out.append(at(q, p))
                out.append(p)
            elif keep(q):
                out.append(at(q, p))
        return out

    def on_x(c):
        return lambda a, b: (c, a[1] + (b[1] - a[1]) * (c - a[0]) / (b[0] - a[0]))

    def on_y(c):
        return lambda a, b: (a[0] + (b[0] - a[0]) * (c - a[1]) / (b[1] - a[1]), c)
    pts = list(poly)
    for keep, at in ((lambda p: p[0] >= x0, on_x(x0)), (lambda p: p[0] <= x1, on_x(x1)), (lambda p: p[1] >= y0, on_y(y0)), (lambda p: p[1] <= y1, on_y(y1))):
        pts = cut(pts, keep, at)
        if not pts:
            return []
    return pts


def paving_edge(t):
    """The outer edge of the building's paving at ellipse parameter t: the point and its outward normal."""
    a, b = G.OUTER
    ex, ey = G.ellipse(a, b, t)
    nx, ny = G.normal(a, b, t)
    return np.array((ex + nx * PAVED, ey + ny * PAVED)), np.array((nx, ny))


def clip_paving(piece):
    """The part of a polygon outside the building's paving. Where a square's cell crosses the paving's edge it is
    cut along the edge's tangent at the nearest point (a 4 m cell bends from the curve by a centimetre or two,
    which the kerb round the paving covers), so the square meets the paving in a curve, not in steps of cells."""
    if len(piece) < 3:
        return piece
    outs = [out_from_wall(x, y) for x, y in piece]
    if min(outs) >= PAVED:
        return piece
    if max(outs) <= PAVED:
        return []
    a, b = G.OUTER
    cx, cy = sum(p[0] for p in piece) / len(piece), sum(p[1] for p in piece) / len(piece)
    t0 = math.atan2(cy / b, cx / a)
    ts = np.linspace(t0 - .15, t0 + .15, 61)
    best = min(ts, key=lambda t: float(np.linalg.norm(paving_edge(t)[0] - (cx, cy))))
    q, n = paving_edge(best)
    side = [float(np.dot(np.array(p) - q, n)) for p in piece]
    out = []
    for i, p in enumerate(piece):
        j = i - 1
        if (side[i] >= 0) != (side[j] >= 0):
            k = side[j] / (side[j] - side[i])
            out.append((piece[j][0] + (p[0] - piece[j][0]) * k, piece[j][1] + (p[1] - piece[j][1]) * k))
        if side[i] >= 0:
            out.append(tuple(p))
    return out


def paving_kerb(state, h, n=640):
    """A travertine kerb all round the building's paving, where it meets the squares, the streets and the grass:
    the edge of the travertine ring round the building (the past), of today's paved ellipse (the ruin). 30 cm
    wide, 8 cm proud of the paving, its outer face going down into the ground."""
    top = -.5 + .08
    kerb = Sheet()
    rows = []
    s = 0.0
    prev = None
    for j in range(n + 1):
        t = TAU * (j % n) / n
        q, nrm = paving_edge(t)
        if prev is not None:
            s += float(np.linalg.norm(q - prev))
        prev = q
        p0, p1 = q - nrm * .08, q + nrm * .22
        z1 = min(h(*p1) - .25, -.75)
        prof = (((*p0, -.55), 0.0), ((*p0, top), .14), ((*p1, top), .44), ((*p1, z1), .44 + top - z1))
        rows.append([kerb.add(v, (u, s), (u, 0.0)) for v, u in prof])
    kerb.grid(rows)
    kerb.register("PavingKerb", "Kerb")


def build_area(area, h, cell=4.0):
    """A paved square laid on the ground: square cells clipped to its rounded outline, so the edge is a curve,
    not a staircase of cells; a kerb round it except where streets come in. UV1.x: metres in from the edge,
    for the grass that grows in the outer joints."""
    lift = .045
    poly = area.outline
    ring_pts = np.array(poly + poly[:1])
    sheet = Sheet()
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x = min(xs)
    while x < max(xs):
        y = min(ys)
        while y < max(ys):
            piece = clip_paving(clip(poly, x, y, x + cell, y + cell))
            if len(piece) >= 3:
                edge = seg_distance(np.array(piece), ring_pts)
                ids = [sheet.add((px, py, h(px, py) + lift), (px, py), (float(d), 0.0), key=(round(px, 3), round(py, 3)))
                       for (px, py), d in zip(piece, edge)]
                for tri in geometry.tessellate_polygon([[Vector((px, py, 0)) for px, py in piece]]):
                    sheet.t.append(tuple(ids[k] for k in tri))
            y += cell
        x += cell
    sheet.register("Area" + safe(area.name), AREA_SURFACE.get(area.d["material"], "AreaSetts"), each=True)
    if not area.kw:
        return
    kerb = Sheet()
    ring = catmull(poly + poly[:1], 2.0)[:-1]
    s = 0.0
    rows, free = [], []
    for i, p in enumerate(ring):
        d = ring[(i + 1) % len(ring)] - ring[i - 1]
        d /= np.linalg.norm(d)
        out = np.array((d[1], -d[0]))
        if inside(poly, *(p + out * .5)):
            out = -out
        s += float(np.linalg.norm(p - ring[i - 1])) if i else 0.0
        q = p + out * area.kw
        z0, z1 = h(*p) + lift, h(*q) + lift
        prof = (((*p, z0 - .05), 0.0), ((*p, z0 + area.kh), area.kh + .05), ((*q, z1 + area.kh), area.kh + .05 + area.kw),
                ((*q, z1 - .5), 2 * area.kh + area.kw + .55))
        rows.append([kerb.add(v, (u, s), (u, 0.0)) for v, u in prof])
        mid = p + out * area.kw * .5
        free.append(out_from_wall(*mid) > PAVED + .5 and not any(r.style != "path" and r.covers(*mid, .3) for r in ROADS))
    rows.append(rows[0])
    kerb.grid(rows, keep=lambda i: free[i] and free[(i + 1) % len(free)])
    kerb.register("Area" + safe(area.name) + "Kerb", area.kerb_mat)


def roads(state, h):
    ROADS[:] = [Road(d, state, i) for i, d in enumerate(DATA["roads"][state])]
    AREAS[:] = [Area(a) for a in DATA.get("areas", {}).get(state, [])]
    for r in ROADS:
        build_road(r, h)
    for a in AREAS:
        build_area(a, h)
    paving_kerb(state, h)


# --------------------------------------------------------------------------
# The ground map
# --------------------------------------------------------------------------

class GroundMap:
    """The four channels at MAP_PX x MAP_PX over the map's square, and masks of the streets and paths
    (`road`) and of the squares (`paved`)."""

    def __init__(self):
        n = MAP_PX
        self.px = 2 * MAP_HALF / n
        self.wear, self.shade, self.gravel, self.dry = (np.zeros((n, n), np.float32) for _ in range(4))
        self.dry_bias = np.zeros((n, n), np.float32)        # added to the dryness finish_map works out (lawns' patches)
        self.road = np.zeros((n, n), bool)
        self.paved = np.zeros((n, n), bool)

    def ij(self, x, y):
        return (MAP_HALF - y) / self.px - .5, (x + MAP_HALF) / self.px - .5

    def box(self, lo, hi):
        """Row and column slices covering building-axis bounds lo..hi, or None outside the map."""
        i0, j0 = self.ij(lo[0], hi[1])
        i1, j1 = self.ij(hi[0], lo[1])
        i0, j0, i1, j1 = max(int(i0), 0), max(int(j0), 0), min(int(i1) + 2, MAP_PX), min(int(j1) + 2, MAP_PX)
        if i0 >= i1 or j0 >= j1:
            return None
        return slice(i0, i1), slice(j0, j1)

    def coords(self, sl):
        rows, cols = np.arange(sl[0].start, sl[0].stop), np.arange(sl[1].start, sl[1].stop)
        return np.meshgrid(-MAP_HALF + (cols + .5) * self.px, MAP_HALF - (rows + .5) * self.px)

    def along(self, pts, fn, reach):
        """Call fn(slices, distance) with the distance of every pixel round the polyline to all of it. The
        distance is worked out piece by piece, near each piece only, but handed on whole: a band measured per
        piece would show a ring round every piece's ends."""
        sl = self.box(pts.min(0) - reach, pts.max(0) + reach)
        if sl is None:
            return
        dist = np.full((sl[0].stop - sl[0].start, sl[1].stop - sl[1].start), np.inf, np.float32)
        for k in range(0, len(pts) - 1, 24):
            part = pts[k:k + 25]
            sub = self.box(part.min(0) - reach, part.max(0) + reach)
            if sub is None:
                continue
            X, Y = self.coords(sub)
            d = seg_distance(np.stack([X.ravel(), Y.ravel()], 1), part).reshape(X.shape)
            r0, c0 = sub[0].start - sl[0].start, sub[1].start - sl[1].start
            view = dist[r0:r0 + d.shape[0], c0:c0 + d.shape[1]]
            np.minimum(view, d, out=view)
        fn(sl, dist)

    def band(self, layer, pts, core, edge, value=1.0):
        """value within `core` metres of the line, falling smoothly to nothing `edge` metres further out."""
        def put(sl, d):
            k = np.clip((core + edge - d) / max(edge, 1e-3), 0, 1)
            layer[sl] = np.maximum(layer[sl], value * k * k * (3 - 2 * k))
        self.along(pts, put, core + edge)

    def ring(self, layer, pts, inner, width, edge, value):
        """value in a band from `inner` to `inner + width` metres off the line, soft on both sides."""
        def put(sl, d):
            k = np.clip(np.minimum(d - inner + edge, inner + width + edge - d) / edge, 0, 1)
            layer[sl] = np.maximum(layer[sl], value * k * k * (3 - 2 * k))
        self.along(pts, put, inner + width + edge)

    def occupy(self, pts, reach):
        def put(sl, d):
            self.road[sl] |= d < reach
        self.along(pts, put, reach)

    def at(self, x, y):
        """wear, shade, gravel, dryness, on a street or path, on a square."""
        i, j = self.ij(x, y)
        i, j = int(round(i)), int(round(j))
        if 0 <= i < MAP_PX and 0 <= j < MAP_PX:
            return self.wear[i, j], self.shade[i, j], self.gravel[i, j], self.dry[i, j], self.road[i, j], self.paved[i, j]
        return 0.0, 0.0, 0.0, .4, False, False


MAP = None


def lay_out_map(state):
    """What the streets, paths and squares put on the map: path surfaces, worn verges, the paved footprint."""
    global MAP
    MAP = m = GroundMap()
    for r in ROADS:
        if r.style == "path":
            m.band(m.gravel if r.material == "Gravel" else m.wear, r.pts, r.hw * .8, r.hw * .5)
            m.ring(m.wear, r.pts, r.hw * .9, .6, .8, .55)            # trodden verges either side
            m.occupy(r.pts, r.hw * .9)
            continue
        w = r.reach()
        m.occupy(r.pts, w + .2)
        if r.style == "roman":
            m.ring(m.wear, r.pts, w, 1.5, 1.5, .9)                   # beaten earth beside the crepidines
        elif r.style == "ancient":
            m.ring(m.wear, r.pts, w - .4, 1.2, 1.2, .55)
        else:
            m.ring(m.wear, r.pts, w, .9, 1.2, .45)                   # people step off the pavement
    for a in AREAS:
        ring = np.array(a.outline + a.outline[:1])
        sl = m.box(ring.min(0) - 1, ring.max(0) + 1)
        if sl is not None:
            X, Y = m.coords(sl)
            m.paved[sl] |= points_inside(a.outline, X, Y)
        m.ring(m.wear, ring, a.kw, 1.6, 1.8, .6 if state == "ruin" else .9)


def _upsample(a, n):
    """Bilinear resampling of a small square array to n x n."""
    k = a.shape[0]
    t = (np.arange(n) + .5) * k / n - .5
    i0 = np.clip(np.floor(t).astype(int), 0, k - 1)
    i1 = np.clip(i0 + 1, 0, k - 1)
    f = np.clip(t - i0, 0, 1)
    rows = a[i0] * (1 - f)[:, None] + a[i1] * f[:, None]
    return rows[:, i0] * (1 - f)[None] + rows[:, i1] * f[None]


def finish_map(state, h):
    """Shade and litter under the crowns, dryness, the past's trodden valley; then write the picture."""
    m = MAP
    for x, y, r, kind in TREES_AT:
        sl = m.box((x - r * 1.6, y - r * 1.6), (x + r * 1.6, y + r * 1.6))
        if sl is None:
            continue
        X, Y = m.coords(sl)
        d2 = ((X - x) ** 2 + (Y - y) ** 2) / (r * r)
        m.shade[sl] = np.maximum(m.shade[sl], np.exp(-d2 * 1.6) * (.6 if kind in ("cypress", "young") else 1.0))
        if kind in ("pine", "holm"):           # needles and dry leaves where the crown is dense: bare, brown ground
            m.wear[sl] = np.maximum(m.wear[sl], .5 * np.exp(-d2 * 3.5))
    k = 512
    c = (np.arange(k) + .5) / k * 2 * MAP_HALF - MAP_HALF
    dry = np.zeros((k, k), np.float32)
    lush = np.zeros((k, k), np.float32)
    for i, y in enumerate(-c):
        for j, x in enumerate(c):
            dry[i, j] = noise.noise((x / 95.0, y / 95.0, 7.1)) + .5 * noise.noise((x / 31.0, y / 31.0, 2.3))
            if state == "past":
                lush[i, j] = smooth((h(x, y) - GROUND_Z - 2.0) / 6.0)          # the hills stay green
    m.dry = np.clip(np.clip(_upsample(dry, MAP_PX) * .9 + .45, 0, 1) * (1 - .7 * m.shade) + m.dry_bias, 0, 1)
    if state == "past":
        green = _upsample(lush, MAP_PX)
        for g in DATA["trees"]["past"]:
            if "centre" in g:                   # gardens are watered lawns
                cx, cy = frame(*g["centre"])
                sl = m.box((cx - g["radius"], cy - g["radius"]), (cx + g["radius"], cy + g["radius"]))
                if sl is not None:
                    X, Y = m.coords(sl)
                    green[sl] = np.maximum(green[sl], np.clip((1 - np.hypot(X - cx, Y - cy) / g["radius"]) * 3, 0, 1))
        m.wear = np.maximum(m.wear, np.clip(1 - green, 0, 1) * .85)
    rgba = np.stack([m.wear, m.shade, m.gravel, m.dry], -1)
    path = MAP_FILE % state.capitalize()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    img = bpy.data.images.new("GroundMap", MAP_PX, MAP_PX, alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.alpha_mode = "STRAIGHT"
    img.pixels.foreach_set(np.clip(rgba[::-1], 0, 1).astype(np.float32).ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print("ground map written:", path)


# --------------------------------------------------------------------------
# Trees
# --------------------------------------------------------------------------

TREES_AT = []        # (x, y, crown radius, species), for the shade on the map
CROWN = {"pine": 6.5, "holm": 5.0, "plane": 7.5, "cypress": 1.6, "young": 2.2, "oleander": 1.6, "laurel": 1.8}
UPRIGHT = {"pine": (0, 3), "cypress": (0, 1), "holm": (0, 2), "plane": (0, 2), "young": (0, 1, 3), "oleander": (0, 1, 2), "laurel": (0, 1)}
SPACING = {"pine": 13.0, "plane": 12.0, "holm": 8.0, "cypress": 5.0, "laurel": 4.2, "young": 6.0, "oleander": 3.5}


def tree(kind, x, y, h, rng, cultivated=False, lift=0.0, yaw=None, variant=None):
    """One tree: a variant of its species (an upright one where trees are tended), turned and sized at random;
    Unreal tints each copy a little by its own random number."""
    if kind not in T.SPECIES:
        kind = "holm"                     # the data's older "oak"
    if variant is None:
        variant = rng.choice(UPRIGHT[kind]) if cultivated else rng.randrange(T.SPECIES[kind])
    bark, leaves = T.build(kind, variant)
    s = rng.uniform(.92, 1.08) if cultivated else rng.uniform(.75, 1.2)
    z = h(x, y) + lift
    yaw = rng.uniform(0, 360) if yaw is None else yaw
    for p in (bark, leaves):
        place(p, (x, y, z), yaw, round(s, 3))
    TREES_AT.append((x, y, CROWN[kind] * s, kind))


def free_spot(x, y):
    """Not on a street or path, and clear of the building's paving. Squares are allowed: trees stand in them."""
    if out_from_wall(x, y) < PAVED + 6:
        return False
    return not (MAP and MAP.at(x, y)[4])


def pick(mix, rng):
    kinds, weights = zip(*sorted(mix.items()))
    return rng.choices(kinds, weights)[0]


def woods(state, h, rng):
    """Trees in groups and along lines, as reference/surroundings.json lists them. A group's "mix" weighs its
    species, the shrubs growing in clumps; "cultivated" groups (the past's gardens) are planted, see garden()."""
    count = 0
    for g in DATA["trees"][state]:
        if "line" in g:
            pts = [frame(*p) for p in g["line"]]
            for p, q in zip(pts, pts[1:]):
                k = max(1, int(math.dist(p, q) / g["spacing"]))
                for i in range(k):
                    x, y = p[0] + (q[0] - p[0]) * i / k + rng.uniform(-1, 1), p[1] + (q[1] - p[1]) * i / k + rng.uniform(-1, 1)
                    if g.get("lift") or free_spot(x, y):
                        tree(g["kind"], x, y, h, rng, lift=g.get("lift", 0.0))
                        count += 1
            continue
        cx, cy = frame(*g["centre"])
        mix = g.get("mix") or {g["kind"]: 1}
        if g.get("cultivated"):
            count += garden(g, cx, cy, mix, h, rng)
            continue
        for _ in range(g["count"]):
            for _ in range(20):
                a, r = rng.uniform(0, TAU), g["radius"] * math.sqrt(rng.random())
                x, y = cx + r * math.cos(a), cy + r * math.sin(a)
                if free_spot(x, y):
                    break
            else:
                continue
            kind = pick(mix, rng)
            tree(kind, x, y, h, rng, lift=g.get("lift", 0.0))
            count += 1
            if kind in ("oleander", "laurel") and rng.random() < .6:
                for _ in range(rng.randrange(1, 4)):
                    u, v = x + rng.gauss(0, 2.2), y + rng.gauss(0, 2.2)
                    if free_spot(u, v):
                        tree(kind, u, v, h, rng)
                        count += 1
    print("trees:", count)


def garden(g, cx, cy, mix, h, rng):
    """A tended garden: plots of 46 m on the city's grid, each one species in a quincunx at its own spacing,
    the upright variants only and little spread in size; laurels as clipped hedges along two sides of a plot."""
    plot, R = 46.0, g["radius"]
    k = int(R // plot) + 1
    cells = [(i, j) for i in range(-k, k + 1) for j in range(-k, k + 1) if math.hypot(i * plot, j * plot) < R]
    rng.shuffle(cells)
    gy = math.radians(frame_yaw(DATA["city"]["past"]["grid_bearing"]))
    placed = 0
    for i, j in cells:
        if placed >= g["count"]:
            break
        kind = pick(mix, rng)
        sp = SPACING[kind]
        yaw = gy + rng.choice((0, math.pi / 2))
        c, s = math.cos(yaw), math.sin(yaw)
        ox = cx + i * plot * math.cos(gy) - j * plot * math.sin(gy)
        oy = cy + i * plot * math.sin(gy) + j * plot * math.cos(gy)
        n = int(plot * .8 // sp)
        for a in range(2 if kind == "laurel" else n):
            for b in range(n):
                if kind == "laurel":
                    u, v = (b - (n - 1) / 2) * sp, (a - .5) * plot * .7
                else:
                    u, v = (b - (n - 1) / 2 + .5 * (a % 2)) * sp, (a - (n - 1) / 2) * sp * .87
                x, y = ox + u * c - v * s, oy + u * s + v * c
                if placed >= g["count"] or math.hypot(x - cx, y - cy) > R or not free_spot(x, y):
                    continue
                if kind == "laurel":
                    tree(kind, x, y, h, rng, cultivated=True, yaw=math.degrees(yaw) + rng.uniform(-1, 1), variant=2)
                else:
                    tree(kind, x + rng.uniform(-.3, .3), y + rng.uniform(-.3, .3), h, rng, cultivated=True)
                placed += 1
    return placed


# --------------------------------------------------------------------------
# Grass tufts
# --------------------------------------------------------------------------

def scatter_tufts(state, terrain_mesh):
    """Clumps of grass where the camera comes low: the lawns within about 200 m of the building in the ruin,
    the unpaved edges along the streets and squares in the past. Each lies on the finished ground (a ray down
    onto the terrain mesh), in drifts of a noise, off paths, streets, squares and worn ground."""
    if MAP is None:
        return
    bvh = BVHTree.FromPolygons([v.co for v in terrain_mesh.vertices], [p.vertices for p in terrain_mesh.polygons])
    rng = random.Random(55 if state == "ruin" else 56)
    want, tries, placed = TUFT_COUNT[state], 0, 0
    a, b = G.OUTER
    edges = [r.pts for r in ROADS if r.style != "path"] + [np.array(ar.outline + ar.outline[:1]) for ar in AREAS]
    while placed < want and tries < want * 12:
        tries += 1
        if state == "ruin" or rng.random() < .3:
            t = rng.uniform(0, TAU)
            o = PAVED + 2 + 200 * rng.random() ** 1.4
            ex, ey = G.ellipse(a, b, t)
            nx, ny = G.normal(a, b, t)
            x, y = ex + nx * o, ey + ny * o
        else:                                   # the past: along the edges of the paving
            e = edges[rng.randrange(len(edges))]
            k = rng.randrange(len(e) - 1)
            d = e[k + 1] - e[k]
            nrm = np.array((-d[1], d[0])) / max(np.linalg.norm(d), 1e-6)
            x, y = e[k] + d * rng.random() + nrm * rng.choice((-1, 1)) * rng.uniform(1.0, 9.0)
        wear, shade, gravel, dry, road, paved = MAP.at(x, y)
        if road or paved or gravel > .15 or wear > .45 or out_from_wall(x, y) < PAVED + 1:
            continue
        drift = noise.noise((x / 9.0, y / 9.0, 4.2)) + .4 * noise.noise((x / 2.5, y / 2.5, 1.7))
        if drift < -.15 + .5 * wear:
            continue
        hit = bvh.ray_cast(Vector((x, y, 200.0)), Vector((0, 0, -1)))
        if hit[0] is None:
            continue
        kind = "TuftC" if dry > .62 and rng.random() < .7 else "TuftB" if (wear > .15 or shade > .5 or drift > .55) else "TuftA"
        place(kind, (x, y, hit[0].z - .02), rng.uniform(0, 360), round(rng.uniform(.75, 1.3), 3))
        placed += 1
    print("grass tufts:", placed)


# --------------------------------------------------------------------------
# Houses: a few meshes, many copies
# --------------------------------------------------------------------------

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


def on_square(x, y, margin):
    for a in AREAS:
        if inside(a.outline, x, y) or seg_distance(np.array([[x, y]]), np.array(a.outline + a.outline[:1]))[0] < margin:
            return True
    return False


def city(state, h, rng):
    """Blocks of houses on a jittered grid, between the open ground near the Colosseum and the horizon."""
    c = DATA["city"][state]
    zones = [(frame(*z["centre"]), z["radius"]) for z in DATA["open"][state]]
    pitch, lim = c["pitch"], c["reach"]
    gy = math.radians(frame_yaw(c["grid_bearing"]))
    kinds = c.get("kinds", "ABCDE")
    lines = [([frame(*q) for q in r["line"]], r["width"] + 2 * max(r.get("walk", (0, 0)))) for r in DATA["roads"][state]]
    k = int(lim / pitch)
    count = 0
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            u, v = (i + rng.uniform(-.2, .2)) * pitch, (j + rng.uniform(-.2, .2)) * pitch
            x, y = u * math.cos(gy) - v * math.sin(gy), u * math.sin(gy) + v * math.cos(gy)
            if math.hypot(x, y) > lim or out_from_wall(x, y) < c["clear"] or blocked(x, y, zones) or rng.random() > c["density"] or near_road(x, y, lines):
                continue
            if on_square(x, y, 14.0):                     # not on a paved square, nor with its corner over the kerb
                continue
            house(x, y, h, rng, math.degrees(gy) + rng.choice((0, 90, 180, 270)) + rng.uniform(-4, 4), kinds)
            count += 1
    print("city:", count, "houses")


def build(state):
    import landmarks as L
    rng = random.Random(1930 if state == "ruin" else 130)
    h = height_fn(state)
    T.make_atlas()
    house_meshes()
    TREES_AT.clear()
    roads(state, h)
    lay_out_map(state)
    L.build(state, h, frame, frame_yaw, DATA)
    woods(state, h, rng)
    finish_map(state, h)
    T.tuft_meshes("GrassTuft" + state.capitalize())        # the tufts take their dryness from this state's ground map
    city(state, h, rng)

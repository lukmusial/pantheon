"""The Colosseum's neighbourhood in both states: the valley and its hills, roads, trees and, further off, the city as
low blocks. The monuments nearby: landmarks.py; the trees themselves: trees.py. Positions and sizes:
reference/surroundings.json (sources in reference/surroundings_research.md; corrected by hand, no script writes it).

The data gives places in metres east and north of the Colosseum's centre; frame() turns them into the building's
axes (long axis on X, towards the east entrance). The ground is one mesh, a polar grid round the building: fine
next to the piazza, coarse at the horizon. Inside the piazza's paving it drops out of sight, and inside the outer
wall it has a hole, so the arena and the cellars under it stay clear. Under the streets and squares it is let
down a little, so that the coarse grid cannot poke through them.

Streets are splines through the data's points, so they bend where the real ones bend and meet at their own
angles. Modern ones get a travertine kerb and a pavement each side, Roman ones (the past) basalt kerbs and raised
side walks, the crepidines; the old Roman road in the ruin lies bare, grass in its joints. Their UVs carry metres
across the street in U (Unreal turns V over on import) and metres along it in V, so the materials can lay tyre
tracks, ruts and worn edges across it. Squares are triangles filling a rounded outline, with a kerb round them.
Where a street ends on a square or on another street it opens into it (Mouth): kerb returns, the pavements
turned round the corner, the surfaces flush; the data must leave each such junction some 25 m of the street it
lies on clear of the next one.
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


class Terrace:
    """A level platform a great building stands on, where the hill does not give one (a landmark's "terrace" in
    the data: its top `level`, in the ground's heights; the rectangle: "rect" or the bounds of its blocks, in the
    landmark's own u, v). The ground is cut down to the top where the hill stands higher, as a bank of slope
    `bank` rising away from the platform's edge; where the hill falls away the ground is left as it is, and the
    platform's own walls (landmarks.terrace()) go down to it. Trees on it stand on its top."""

    TOP_GAP = .3                                         # the cut ground lies this far under the platform's top

    def __init__(self, d):
        t = d["terrace"]
        self.x, self.y = frame(*d["centre"])
        yaw = math.radians(frame_yaw(d.get("bearing", 90.0)))
        self.c, self.s = math.cos(yaw), math.sin(yaw)
        b = d.get("blocks", [])
        self.rect = t.get("rect") or [min(q[0] for q in b), max(q[1] for q in b), min(q[2] for q in b), max(q[3] for q in b)]
        self.level, self.bank = t["level"], t.get("bank", .8)
        self.blocks = b

    def local(self, x, y):
        dx, dy = x - self.x, y - self.y
        return dx * self.c + dy * self.s, -dx * self.s + dy * self.c

    def outside(self, x, y):
        """Metres from the platform's edge (0 on it or inside it)."""
        u, v = self.local(x, y)
        u0, u1, v0, v1 = self.rect
        return math.hypot(max(u0 - u, 0.0, u - u1), max(v0 - v, 0.0, v - v1))

    def cut(self, x, y, z):
        top = self.level - self.TOP_GAP
        if z <= top:
            return z
        return min(z, top + self.bank * self.outside(x, y))

    def covers(self, x, y):
        return self.outside(x, y) == 0.0

    def in_block(self, x, y, margin=1.0):
        u, v = self.local(x, y)
        return any(u0 - margin < u < u1 + margin and v0 - margin < v < v1 + margin for u0, u1, v0, v1, _ in self.blocks)


def terraces(state):
    return [Terrace(d) for d in DATA["landmarks"] if "terrace" in d and state in d["states"]]


def height_fn(state):
    hills = [Hill(d) for d in DATA["hills"]]
    raised = [(frame(*d["centre"]), d["radius"], d["edge"], d["height"]) for d in DATA.get("modern_ground", [])] if state == "ruin" else []
    levels = terraces(state)

    def h(x, y):
        z = GROUND_Z
        for hill in hills:
            z = max(z, GROUND_Z + hill(x, y))
        for (cx, cy), r, edge, dz in raised:
            z = max(z, GROUND_Z + dz * smooth(1.0 - (math.hypot(x - cx, y - cy) - r) / edge))
        out = out_from_wall(x, y)
        if out > PAVED + 25.0:                                   # undulation away from the piazza
            z += (noise.noise((x / 140.0, y / 140.0, 3.7)) * 1.6 + noise.noise((x / 37.0, y / 37.0, 1.3)) * .35) * smooth((out - PAVED - 25.0) / 80.0)
        for t in levels:                                         # cut down where a platform is let into the hill
            z = t.cut(x, y, z)
        return z
    return h


# --------------------------------------------------------------------------
# The ground
# --------------------------------------------------------------------------

def carve(xy):
    """How far to let the ground down (metres) at points xy (n x 2): 0.15 m under a street, its pavements and
    its junctions, 0.3 m under a square, back to nothing 3 m beyond, so the coarse grid never pokes through
    them. Deeper, and the streets stood on banks above the grass."""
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
    for m in MOUTHS:                                             # the junctions: as under the streets
        for poly in m.footprints:
            lo, hi = poly.min(0) - 3, poly.max(0) + 3
            near = np.flatnonzero(np.all((xy > lo) & (xy < hi), 1))
            if not len(near):
                continue
            d = seg_distance(xy[near], np.vstack([poly, poly[:1]]))
            ins = points_inside([tuple(q) for q in poly], xy[near, 0], xy[near, 1])
            k = np.where(ins, 1.0, np.clip((3.0 - d) / 3.0, 0, 1))
            out[near] = np.maximum(out[near], .15 * k * k * (3 - 2 * k))
    return out


def cut_out(bm, outline):
    """Take the ground away inside a closed outline (x, y). The grid is too coarse to end at such a line by
    itself, so its faces are first cut along each side of the outline (the cut runs a few metres on past the
    side's ends, which does no harm); then what lies inside goes. What stands there has to hide the edge."""
    pts = [np.array(p, float) for p in outline]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        lo, hi = np.minimum(a, b) - 9.0, np.maximum(a, b) + 9.0
        faces = [f for f in bm.faces if all(lo[0] < v.co.x < hi[0] and lo[1] < v.co.y < hi[1] for v in f.verts)]
        geom = set(faces) | {e for f in faces for e in f.edges} | {v for f in faces for v in f.verts}
        bmesh.ops.bisect_plane(bm, geom=list(geom), dist=1e-4, plane_co=(a[0], a[1], 0.0), plane_no=(a[1] - b[1], b[0] - a[0], 0.0))
    ring = [tuple(p) for p in pts]
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if inside(ring, *f.calc_center_median()[:2])], context="FACES")


def fit_terraces(bm, h, levels):
    """Cut the ground's grid along each platform's edges and put the cut's vertices at the ground's height there.
    The grid is some 7 x 20 m out on the hills, so without this a face reaching from the cut bank outside to the
    cut-down ground inside rises through the platform's top (by up to 4.4 m at the Baths of Trajan)."""
    for t in levels:
        u0, u1, v0, v1 = t.rect
        corners = [(t.x + u * t.c - v * t.s, t.y + u * t.s + v * t.c) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
        pts = [np.array(p, float) for p in corners]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            lo, hi = np.minimum(a, b) - 30.0, np.maximum(a, b) + 30.0
            faces = [f for f in bm.faces if all(lo[0] < v.co.x < hi[0] and lo[1] < v.co.y < hi[1] for v in f.verts)]
            geom = set(faces) | {e for f in faces for e in f.edges} | {v for f in faces for v in f.verts}
            bmesh.ops.bisect_plane(bm, geom=list(geom), dist=1e-4, plane_co=(a[0], a[1], 0.0), plane_no=(a[1] - b[1], b[0] - a[0], 0.0))
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY")
        near = [v for v in bm.verts if t.outside(v.co.x, v.co.y) < 40.0]
        xy = np.array([(v.co.x, v.co.y) for v in near])
        down = carve(xy)
        for v, dz in zip(near, down):
            z = h(v.co.x, v.co.y)
            v.co.z = z - (dz if z > -1.0 else 0.0)              # as terrain() lays every vertex
    bm.normal_update()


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
    import landmarks as L
    for pit in L.PITS:                                           # ground dug away today (the Ludus Magnus)
        cut_out(bm, pit)
    fit_terraces(bm, h, terraces(state))
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3], quad_method="BEAUTY")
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
CAMBER = .018                                            # a carriageway's crown, a part of its half-width
AREA_LIFT = .045                                         # a square's surface above the ground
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
        self.columns = max(3, int(math.ceil(d["width"] / 2.5)) | 1)      # vertices across the carriageway
        # set by the junctions (Mouth): the rows the ribbon keeps, the rows where another street comes in over the
        # kerb on either side, and for every row how near a junction is (UV1.y, see Mouth)
        self.first, self.last = 0, len(self.pts) - 1
        self.gap = {1: set(), -1: set()}
        self.near = np.zeros(len(self.pts))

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

    def facing(self, ids, ref):
        """A triangle or a quad of these vertices, each triangle wound so that its face looks the way of ref
        (a face that looks away is lit from behind and shows black)."""
        for tri in ((ids[0], ids[1], ids[2]),) if len(ids) == 3 else ((ids[0], ids[1], ids[2]), (ids[0], ids[2], ids[3])):
            a, b, c = (np.array(self.v[i]) for i in tri)
            self.t.append(tri if np.dot(np.cross(b - a, c - a), ref) >= 0 else tri[::-1])

    def grid(self, rows, keep=None):
        """Quads between consecutive rows of vertex indices; keep(i) false leaves out the band after row i."""
        for i, (r0, r1) in enumerate(zip(rows, rows[1:])):
            if keep and not keep(i):
                continue
            for j in range(len(r0) - 1):
                self.quad(r0[j], r0[j + 1], r1[j + 1], r1[j])

    def register(self, name, material, each=False, turned=False):
        """Hand the mesh to trees.own(), its faces turned to look up: all of them together, as the sum of their
        upward parts says (a kerb's sides keep facing out), or each triangle on its own (each). A sheet made
        with facing() is turned already."""
        if not self.t:
            return
        V, F = np.array(self.v), np.array(self.t)
        if not turned:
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
    hw, n = road.hw, road.columns
    camber = CAMBER * hw
    surf = Sheet()
    rows, edge_z = [], []
    for p, l, s, near in zip(road.pts, road.left, road.s, road.near):
        row, zs = [], []
        for t in np.linspace(-hw, hw, n):
            x, y = p + l * t
            z = h(x, y) + road.lift + camber * (1 - (t / hw) ** 2)
            row.append(surf.add((x, y, z), (t, s), (t / hw, near)))
            zs.append(z)
        rows.append(row)
        edge_z.append((zs[0], zs[-1]))
    mids = (road.pts[:-1] + road.pts[1:]) / 2
    # the ribbon stops at a junction's throat (Mouth), and wherever else it would lie on a square or on the paving
    on_square = [not road.first <= i < road.last or out_from_wall(*m) < PAVED or any(inside(a.outline, *m) for a in AREAS) for i, m in enumerate(mids)]
    surf.grid(rows, keep=lambda i: not on_square[i])
    kerb, walk = Sheet(), Sheet()
    for side in (-1, 1):                      # -1: the edge at t = -hw, 1: the other
        wl = road.walk[0 if side > 0 else 1]
        free = [i not in road.gap[side] and not blocked_edge(road, *(p + l * side * (hw + road.kw * .5 + .05)))
                for i, (p, l) in enumerate(zip(road.pts, road.left))]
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


class Bound:
    """The line a street runs up to: a square's outline (closed) or the near edge of another street's
    carriageway. Its points are the ones that square's or street's own kerb is built on, so a kerb return can
    hand over to it at one of them; `normals` point away from the square or carriageway."""

    def __init__(self, owner, pts, normals, closed, lift, walk=0.0, side=0):
        self.owner, self.pts, self.normals, self.closed, self.lift, self.walk, self.side = owner, pts, normals, closed, lift, walk, side
        self.line = np.vstack([pts, pts[:1]]) if closed else pts
        self.s = lengths(self.line)
        self.total = self.s[-1]

    def at(self, d):
        """The point and the unit tangent d metres along."""
        return locate(self.line, self.s, d % self.total if self.closed else d)

    def _ahead(self, a, sign):
        """How far on from a metres along each point lies, going up the line (sign 1) or down it."""
        d = sign * (self.s[:len(self.pts)] - a)
        return d % self.total if self.closed else d

    def between(self, a, b, sign):
        """The points passed on the way from a metres along to b metres along, in that order."""
        d = self._ahead(a, sign)
        span = sign * (b - a) % self.total if self.closed else sign * (b - a)
        return sorted((i for i in range(len(self.pts)) if 1e-6 < d[i] < span - 1e-6), key=lambda i: d[i])

    def next(self, a, sign, gap=.5):
        """The first point at least `gap` metres on from a metres along."""
        d = self._ahead(a, sign)
        return min((i for i in range(len(self.pts)) if d[i] >= gap), key=lambda i: d[i])


class Area:
    def __init__(self, d):
        self.d, self.name = d, d["name"]
        self.outline = chaikin([frame(*p) for p in d["outline"]])
        self.kw, self.kh, self.kerb_mat = KERBS.get(d.get("kerb"), (0.0, 0.0, None))
        self.ring = catmull(self.outline + self.outline[:1], 2.0)[:-1]          # the kerb's line, a point about every 2 m
        along = np.roll(self.ring, -1, 0) - np.roll(self.ring, 1, 0)
        out = np.stack([along[:, 1], -along[:, 0]], 1) / np.linalg.norm(along, axis=1)[:, None]
        self.bound = Bound(self, self.ring, -out if inside(self.outline, *(self.ring[0] + out[0] * .5)) else out, True, AREA_LIFT)
        # set by the junctions (Mouth): the ring's points where a street comes in over the kerb, the points the
        # mouths add to the outline, and where asphalt runs in (see build_area)
        self.gap, self.cuts, self.aprons = set(), [], []


def paving_edge(t):
    """The outer edge of the building's paving at ellipse parameter t: the point and its outward normal."""
    a, b = G.OUTER
    ex, ey = G.ellipse(a, b, t)
    nx, ny = G.normal(a, b, t)
    return np.array((ex + nx * PAVED, ey + ny * PAVED)), np.array((nx, ny))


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


def fill(outline, cell, holes=(), more=(), skip=None):
    """Triangles filling a closed outline less the holes (a constrained Delaunay triangulation). The outlines'
    own points stay where they are, so two fills that share a stretch of outline share its vertices; inside
    go a grid of points `cell` apart (but not where skip(points) says) and the points `more`. Returns the
    points (n x 2) and the triangles (m x 3)."""
    loops = [np.asarray(lp, float) for lp in (outline, *holes)]
    as_lists = [[tuple(p) for p in lp] for lp in loops]

    def within(P):
        ok = points_inside(as_lists[0], P[:, 0], P[:, 1])
        for hole in as_lists[1:]:
            ok &= ~points_inside(hole, P[:, 0], P[:, 1])
        return ok

    def clear(P, margin):
        if not len(P):
            return P
        d = np.min([seg_distance(P, np.vstack([lp, lp[:1]])) for lp in loops], 0)
        return P[within(P) & (d > margin)]
    lo, hi = loops[0].min(0), loops[0].max(0)
    gx, gy = np.meshgrid(np.arange(lo[0] + cell / 2, hi[0], cell), np.arange(lo[1] + cell / 2, hi[1], cell))
    grid = np.stack([gx.ravel(), gy.ravel()], 1)
    if skip is not None:
        grid = grid[~skip(grid)]
    pts, edges = [], []
    for lp in as_lists:
        edges += [(len(pts) + i, len(pts) + (i + 1) % len(lp)) for i in range(len(lp))]
        pts += lp
    pts += [tuple(p) for p in clear(grid, .3 * cell)] + [tuple(p) for p in clear(np.asarray(more, float).reshape(-1, 2), .5)]
    out = geometry.delaunay_2d_cdt([Vector(p) for p in pts], edges, [], 0, 1e-5, False)
    V = np.array([tuple(p) for p in out[0]])
    F = np.array([f for f in out[2] if len(f) == 3])
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    area = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])) / 2
    longest = np.max([np.sum((q - p) ** 2, 1) for p, q in ((a, b), (b, c), (c, a))], 0)
    # no slivers along a straight stretch of the outline: on a cambered street they would stand on edge and
    # turn the normals of the points they hang on
    return V, F[within((a + b + c) / 3) & (area > 2e-3 * longest)]


def build_area(area, h, cell=4.0):
    """A paved square laid on the ground: triangles filling its outline, less the building's own paving, with a
    kerb round it except where streets come in. UV1.x: metres in from the kerb, for the grass that grows in
    the outer joints. UV1.y: where an asphalt street comes in, how much the asphalt has the better of the
    setts, 1 at the street's mouth and falling to nothing a few metres into the square along a half-oval
    (the material breaks the line up); 0 everywhere else."""
    g = area.bound
    order = sorted([(g.s[i], tuple(p)) for i, p in enumerate(area.ring)] + [(s % g.total, tuple(p)) for s, p in area.cuts])
    outline = [p for k, (_, p) in enumerate(order) if not k or math.dist(p, order[k - 1][1]) > .02]
    paving = [tuple(paving_edge(TAU * j / 640)[0]) for j in range(640)]         # the points paving_kerb() stands on

    def asphalt(P):
        j = np.zeros(len(P))
        for c, chord, ahead, half in area.aprons:          # every point as c + u chord + v ahead
            det = chord[0] * ahead[1] - chord[1] * ahead[0]
            rel = P - c
            u = (rel[:, 0] * ahead[1] - rel[:, 1] * ahead[0]) / det
            v = (chord[0] * rel[:, 1] - chord[1] * rel[:, 0]) / det
            oval = np.hypot(u / (1.3 * half), np.maximum(v, 0.0) / min(max(.4 * half, 4.0), 7.0))
            j = np.maximum(j, np.clip(.5 + (1.0 - oval) * 1.5, 0.0, 1.0))
        return j

    def mixed(P):
        j = asphalt(P)
        return (j > .01) & (j < .99)
    fine = []
    for c, chord, ahead, half in area.aprons:               # a closer grid where the two surfaces mix
        r = 1.8 * half + 8.0
        gx, gy = np.meshgrid(np.arange(c[0] - r, c[0] + r, 1.5), np.arange(c[1] - r, c[1] + r, 1.5))
        P = np.stack([gx.ravel(), gy.ravel()], 1)
        fine.append(P[mixed(P)])
    V, F = fill(outline, cell, [paving], np.vstack(fine) if fine else (), mixed if fine else None)
    # the kerbed stretches of the ring: the grass in the joints keeps to them and does not grow across a street's mouth
    n = len(area.ring)
    kerbed = [i not in area.gap for i in range(n)]
    runs = []
    if all(kerbed):
        runs.append(g.line)
    else:
        start = kerbed.index(False)
        run = []
        for k in range(start, start + n + 1):
            if kerbed[k % n]:
                run.append(area.ring[k % n])
            else:
                if len(run) > 1:
                    runs.append(np.array(run))
                run = []
    edge = np.min([seg_distance(V, run) for run in runs], 0)
    sheet = Sheet()
    used = np.unique(F)
    ids = dict(zip(used.tolist(), (sheet.add((x, y, h(x, y) + AREA_LIFT), (x, y), (float(e), float(j)))
                                   for (x, y), e, j in zip(V[used], edge[used], asphalt(V[used])))))
    sheet.t = [tuple(ids[k] for k in f) for f in F.tolist()]
    sheet.register("Area" + safe(area.name), AREA_SURFACE.get(area.d["material"], "AreaSetts"), each=True)
    if not area.kw:
        return
    kerb = Sheet()
    s = 0.0
    rows, free = [], []
    for i, (p, out) in enumerate(zip(area.ring, g.normals)):
        s += float(np.linalg.norm(p - area.ring[i - 1])) if i else 0.0
        q = p + out * area.kw
        z0, z1 = h(*p) + AREA_LIFT, h(*q) + AREA_LIFT
        prof = (((*p, z0 - .05), 0.0), ((*p, z0 + area.kh), area.kh + .05), ((*q, z1 + area.kh), area.kh + .05 + area.kw),
                ((*q, z1 - .5), 2 * area.kh + area.kw + .55))
        rows.append([kerb.add(v, (u, s), (u, 0.0)) for v, u in prof])
        mid = p + out * area.kw * .5
        free.append(kerbed[i] and out_from_wall(*mid) > PAVED + .5 and not any(r.style != "path" and r.covers(*mid, .3) for r in ROADS))
    rows.append(rows[0])
    kerb.grid(rows, keep=lambda i: free[i] and free[(i + 1) % len(free)])
    kerb.register("Area" + safe(area.name) + "Kerb", area.kerb_mat)


# --------------------------------------------------------------------------
# Junctions: a street's end on a square or on the side of another street
# --------------------------------------------------------------------------

MOUTHS = []
RETURN = {"modern": 6.0, "roman": 3.5}                   # the least radius of a kerb return
BLEND = 3.0                                              # this near to what it runs onto, a street has come to that one's height
APPROACH = 16.0                                          # a street's UV1.y climbs from 0 to 1 over this length before its throat
EVEN = 8.0                                               # an asphalt mouth's tyre tracks fade out over this length before its far edge
UP = np.array((0.0, 0.0, 1.0))


def ease(k):
    k = np.clip(k, 0.0, 1.0)
    return k * k * (3.0 - 2.0 * k)


def lengths(pts):
    """Metres along a polyline at each of its points."""
    return np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))])


def locate(pts, s, at):
    """The point and the unit tangent `at` metres along a polyline whose points lie at lengths s."""
    at = min(max(at, s[0]), s[-1])
    i = min(max(int(np.searchsorted(s, at, side="right")) - 1, 0), len(pts) - 2)
    d = pts[i + 1] - pts[i]
    return pts[i] + d * ((at - s[i]) / (s[i + 1] - s[i])), d / (s[i + 1] - s[i])


def crossings(a, b):
    """Where polyline a crosses polyline b: (metres along a, metres along b, the point), in order along a."""
    sa, sb = lengths(a), lengths(b)
    p, r = a[:-1, None, :], np.diff(a, axis=0)[:, None, :]
    q, s = b[None, :-1, :], np.diff(b, axis=0)[None, :, :]
    den = r[..., 0] * s[..., 1] - r[..., 1] * s[..., 0]
    den = np.where(np.abs(den) < 1e-12, np.nan, den)
    qp = q - p
    with np.errstate(invalid="ignore"):
        t = (qp[..., 0] * s[..., 1] - qp[..., 1] * s[..., 0]) / den
        u = (qp[..., 0] * r[..., 1] - qp[..., 1] * r[..., 0]) / den
        hits = np.argwhere((t >= 0) & (t < 1) & (u >= 0) & (u < 1))
    return sorted(((float(sa[i] + t[i, j] * (sa[i + 1] - sa[i])), float(sb[j] + u[i, j] * (sb[j + 1] - sb[j])), a[i] + t[i, j] * (a[i + 1] - a[i]))
                   for i, j in hits), key=lambda c: c[0])


def project(p, line, s):
    """The nearest place on a polyline (its points at lengths s) to each point p (n x 2): metres along the
    line and metres to its left."""
    best = np.full(len(p), np.inf)
    along, off = np.zeros(len(p)), np.zeros(len(p))
    a, d = line[:-1], np.diff(line, axis=0)
    L = np.maximum(np.linalg.norm(d, axis=1), 1e-9)
    rows = np.arange(len(p))
    for i in range(0, len(a), 256):
        aa, dd, ll = a[i:i + 256], d[i:i + 256], L[i:i + 256]
        rel = p[:, None, :] - aa[None]
        t = np.clip((rel * dd[None]).sum(2) / (ll * ll)[None], 0, 1)
        dist = np.linalg.norm(rel - t[..., None] * dd[None], axis=2)
        k = dist.argmin(1)
        better = dist[rows, k] < best
        best = np.where(better, dist[rows, k], best)
        along = np.where(better, s[i + k] + t[rows, k] * ll[k], along)
        off = np.where(better, (dd[k, 0] * rel[rows, k, 1] - dd[k, 1] * rel[rows, k, 0]) / ll[k], off)
    return along, off


def offset(pts, nrm, by):
    """pts moved by `by` (one distance, or one for each point) along nrm. On the inside of a tight bend such a
    line would run back on itself: there its points stay where the last one that still went forward is."""
    out = pts + nrm * np.broadcast_to(by, (len(pts),))[:, None]
    for k in range(1, len(out)):
        if np.dot(out[k] - out[k - 1], pts[k] - pts[k - 1]) < 0:
            out[k] = out[k - 1]
    return out


def kerb_strip(sheet, pts, nrm, lift, kw, kh, h):
    """A kerb along pts, the street on the side nrm points away from: its face, its top and a slope of earth
    down behind it, as build_road()'s. lift: the carriageway's height above the ground at each point."""
    run = lengths(pts)
    rows = []
    for p, q, e, lf, s in zip(pts, offset(pts, nrm, kw), offset(pts, nrm, kw + .5), lift, run):
        z = h(*p) + lf
        prof = (((*p, z - .05), 0.0), ((*p, z + kh), kh + .05), ((*q, h(*q) + lf + kh), kh + .05 + kw), ((*e, h(*e) - .2), kh + .65 + kw))
        rows.append([sheet.add(v, (u, s), (u, 0.0)) for v, u in prof])
    for k, (r0, r1) in enumerate(zip(rows, rows[1:])):
        for j, ref in enumerate(((-nrm[k][0], -nrm[k][1], 0.0), UP, UP)):
            sheet.facing([r0[j], r0[j + 1], r1[j + 1], r1[j]], ref)


def walk_strip(sheet, pts, nrm, width, lift, kw, kh, h):
    """A pavement behind the kerb along pts, `width` wide at each point, its outer edge sloping into the ground."""
    run = lengths(pts)
    cols = [offset(pts, nrm, kw + width * f) for f in (0.0, .5, 1.0)] + [offset(pts, nrm, kw + width + .6)]
    rows = []
    for k, (w, lf, s) in enumerate(zip(width, lift, run)):
        row = [sheet.add((*cols[j][k], h(*cols[j][k]) + lf + kh), (w * f, s), (f, 0.0)) for j, f in enumerate((0.0, .5, 1.0))]
        row.append(sheet.add((*cols[3][k], h(*cols[3][k]) - .2), (w + .65, s), (1.2, 0.0)))
        rows.append(row)
    for r0, r1 in zip(rows, rows[1:]):
        for j in range(3):
            sheet.facing([r0[j], r0[j + 1], r1[j + 1], r1[j]], UP)


class Mouth:
    """The end of a street on a square or on the side of another street (its Bound). The street's ribbon stops
    at the `throat`, the last row that is still clear of the junction. From there the carriageway opens
    between two kerb returns, curves that leave the street's edges and come round into the bound's line; the
    kerbs follow them and hand over to the square's or the other street's kerb at one of its own points; the
    pavements turn the corner with them, then join the other street's pavement or, along a square, narrow to
    nothing behind its kerb. The carriageway's height and camber go over to the bound's on the last BLEND
    metres, so the surfaces meet flush. A street without kerbs just runs up to the line.

    UV1.y of the street's surface says how near the junction is, for the material: 0 along the street, climbing
    to 1 over the last APPROACH metres before the throat, 1 in the mouth; its sign says on which side the lane
    towards the junction lies (plus: at negative UV0.x). In an asphalt mouth it goes on from 1 to 2 over the
    last EVEN metres before the mouth's far edge: there the tyre tracks give way to even wear."""

    def __init__(self, road, end, bound, at):
        self.road, self.end, self.g = road, end, bound
        r, g = road, bound
        n = len(r.pts)
        turn = slice(None) if end == -1 else slice(None, None, -1)             # rows in order towards the junction
        mid = r.pts[turn]
        own = (lambda i: i) if end == -1 else (lambda i: n - 1 - i)            # such a row's number in the street itself
        self.sign = 1.0 if end == -1 else -1.0
        ahead = (mid[-1] - mid[-2]) / np.linalg.norm(mid[-1] - mid[-2])
        self.sides, self.footprints, self.ok = [], [], False
        for sd in (1, -1):                                                     # the edge at UV0.x = hw, then the other
            lat = (r.left * sd)[turn]
            E = np.vstack([mid + lat * r.hw, mid[-1] + lat[-1] * r.hw + ahead * 60.0])     # the edge, carried on straight
            sE = lengths(E)
            hits = crossings(E, g.line)
            if not hits:
                return
            sx, gx, X = min(hits, key=lambda c: float(np.linalg.norm(c[2] - at)))
            dr, tg = locate(E, sE, sx)[1], g.at(gx)[1]
            sgn = 1.0 if np.dot(tg, lat[min(int(np.searchsorted(sE, sx)), len(lat) - 1)]) > 0 else -1.0     # the way along the bound, off the street
            bend = math.pi - math.acos(float(np.clip(np.dot(-dr, tg * sgn), -1, 1)))                        # the kerb turns by this much
            wr = r.walk[0 if sd > 0 else 1] if r.kw else 0.0
            T = rad = 0.0
            if r.kw:                             # the return: a radius that leaves the pavements room, the tangents T long
                rad = max(RETURN.get(r.style, 6.0), r.kw + max(wr, g.walk) + 1.5)
                T = max(min(rad * math.tan(bend / 2), 22.0, sx - 6.0), 2.5)          # a slight bend gets a wider curve, not a kink
                rad = T / math.tan(bend / 2)
            last = int(np.searchsorted(sE[:-1], sx - T - .3, side="right")) - 1         # the last row before the return
            if last < 1:
                return
            self.sides.append(dict(sd=sd, lat=lat, E=E, sE=sE, sx=sx, gx=gx, X=X, sgn=sgn, bend=bend, T=T, rad=rad, last=last, wr=wr,
                                   gb=gx + sgn * T))
        i = min(s["last"] for s in self.sides)
        while i > 1 and seg_distance(np.array([s["E"][i] for s in self.sides] + [mid[i]]), g.line).min() < BLEND:
            i -= 1
        self.throat = own(i)
        for s in self.sides:
            pts = [s["E"][k] for k in range(i, s["last"] + 1)]
            nrm = [s["lat"][k] for k in range(i, s["last"] + 1)]
            s["a"] = len(pts)                                                  # where the return starts
            if s["T"]:
                A, dA = locate(s["E"], s["sE"], s["sx"] - s["T"])
                B, dB = g.at(s["gb"])
                k = 4 / 3 * math.tan(s["bend"] / 4) * s["rad"]                   # a cubic's handles for an arc of this radius
                c0, c1, c2, c3 = A, A + dA * k, B - dB * s["sgn"] * k, B
                u = np.linspace(0, 1, max(6, int(s["bend"] * s["rad"] / .8)) + 1)[:, None]
                curve = (1 - u) ** 3 * c0 + 3 * (1 - u) ** 2 * u * c1 + 3 * (1 - u) * u ** 2 * c2 + u ** 3 * c3
                tang = np.gradient(curve, axis=0)
                across = np.stack([-tang[:, 1], tang[:, 0]], 1) / np.linalg.norm(tang, axis=1)[:, None]
                pts += list(curve)
                nrm += list(across if np.dot(across[0], nrm[-1]) > 0 else -across)
            else:
                pts.append(s["X"])
                nrm.append(g.normals[g.next(s["gx"], s["sgn"], 0.0)])
            s["b"] = len(pts) - 1                                              # where it reaches the bound
            s["j"] = j = g.next(s["gb"], s["sgn"])                             # and the bound's own point that takes over
            on = g.between(s["gb"], g.s[j], s["sgn"]) + [j]
            s["K"], s["N"] = np.array(pts + [g.pts[q] for q in on]), np.array(nrm + [g.normals[q] for q in on])
        p, m = self.sides
        if p["sgn"] == m["sgn"]:
            return
        along = [g.pts[q] for q in g.between(p["gb"], m["gb"], -p["sgn"])]
        row = [mid[i] + r.left[own(i)] * t for t in np.linspace(-r.hw, r.hw, r.columns)[1:-1]]
        self.line = np.array([p["K"][p["b"]]] + along + [m["K"][m["b"]]])      # the mouth: the stretch of the bound between the returns
        self.outline = np.array(list(p["K"][:p["b"]]) + list(self.line) + list(m["K"][:m["b"]][::-1]) + row)
        far = mid[-1] + ahead * 60.0
        self.axis = np.vstack([r.pts, far]) if end == -1 else np.vstack([far, r.pts])       # the street's line carried on, for UV0
        self.axis_s = np.append(r.s, r.s[-1] + 60.0) if end == -1 else np.append(-60.0, r.s)
        self.ahead = locate(mid, lengths(mid), project(at[None], mid, lengths(mid))[0][0])[1]
        # what the junction takes from the street and from what it runs onto
        s0 = r.s[self.throat]
        near = np.clip(1.0 - np.abs(r.s - s0) / APPROACH, 0.0, 1.0)
        kept = r.s <= s0 if end == -1 else r.s >= s0
        r.near = np.where(kept & (near > np.abs(r.near)), self.sign * near, r.near)
        if end == -1:
            r.last = min(r.last, self.throat)
        else:
            r.first = max(r.first, self.throat)
        gone = g.between(g.s[p["j"]], g.s[m["j"]], -p["sgn"])                  # the bound's kerb stops between the two hand-overs
        if g.closed:
            g.owner.gap.update(gone)
            g.owner.cuts += [(s["gb"], s["K"][s["b"]]) for s in self.sides]
            if r.material == "Asphalt" and g.owner.d["material"] == "Cobbles":
                chord = self.line[0] - self.line[-1]
                half = float(np.linalg.norm(chord)) / 2
                chord = chord / (2 * half)
                ahead_in = self.ahead if abs(chord[0] * self.ahead[1] - chord[1] * self.ahead[0]) > .5 else np.array((-chord[1], chord[0]))
                if np.dot(ahead_in, self.ahead) < 0:
                    ahead_in = -ahead_in
                g.owner.aprons.append(((self.line[0] + self.line[-1]) / 2, chord, ahead_in, half))
        else:
            g.owner.gap[g.side].update(gone)
        self.ok = True
        print("junction: %s %s on %s, throat %.0f m from its end, returns %s" % (
            r.name, "end" if end == -1 else "start", g.owner.name, abs(r.s[self.throat] - r.s[end]),
            ", ".join("%.1f m radius %.0f deg" % (s["rad"], math.degrees(s["bend"])) for s in self.sides)))

    def build(self, h, sheet):
        """The meshes, into the sheets sheet(material) hands out."""
        r, g = self.road, self.g
        surf = sheet(SURFACE.get((r.material, r.style), "RoadAsphalt"))
        kerbs = [s["K"][:s["b"] + 1] for s in self.sides]
        V, F = fill(self.outline, 2.0)

        def height(P, t):
            b = ease(seg_distance(P, g.line) / BLEND)
            return [h(x, y) + g.lift + (r.lift - g.lift) * k + CAMBER * r.hw * max(0.0, 1.0 - (u / r.hw) ** 2) * k for (x, y), u, k in zip(P, t, b)]

        def add(P):
            along, off = project(P, self.axis, self.axis_s)
            edge = np.min([seg_distance(P, k) for k in kerbs], 0)
            even = np.zeros(len(P))
            if r.material == "Asphalt":          # tyre tracks run on from the throat and give way to even wear on the last EVEN metres
                even = (1.0 - ease(seg_distance(P, g.line) / EVEN)) * np.clip(np.abs(along - r.s[self.throat]) / 3.0, 0.0, 1.0)
            return [surf.add((x, y, z), (t, s), (t / (abs(t) + e) if abs(t) > .02 else 0.0, self.sign * (1.0 + k)))
                    for (x, y), z, s, t, e, k in zip(P, height(P, off), along, off, edge, even)]
        ids = add(V)
        for f in F.tolist():
            surf.facing([ids[k] for k in f], UP)
        # a lip under the edge of what the street runs onto, so no chink shows between the two
        lip = []
        for a, b in zip(self.line, self.line[1:]):
            inward = np.array((a[1] - b[1], b[0] - a[0])) / max(np.linalg.norm(b - a), 1e-9) * .35
            if np.dot(inward, self.ahead) < 0:
                inward = -inward
            lip += [a, b, b + inward, a + inward]
        lids = add(np.array(lip))
        for k in range(0, len(lids), 4):
            for q in lids[k + 2:k + 4]:
                x, y, z = surf.v[q]
                surf.v[q] = (x, y, z - .1)
            surf.facing(lids[k:k + 4], UP)
        self.footprints = [self.outline]
        for s, edge in zip(self.sides, kerbs):
            K, N = s["K"], s["N"]
            if not r.kw:                         # no kerb of its own: a skirt down into the ground, and the square's kerb up to its edge
                sk = add(np.vstack([edge, edge + N[:len(edge)] * .05]))
                for k in range(len(edge) - 1):
                    for q in (len(edge) + k, len(edge) + k + 1):
                        x, y, z = surf.v[sk[q]]
                        surf.v[sk[q]] = (x, y, min(z, h(x, y) - .45))
                    surf.facing([sk[k], sk[k + 1], sk[len(edge) + k + 1], sk[len(edge) + k]], UP + np.append(N[k], 0.0))
            kw, kh, mat = (r.kw, r.kh, r.kerb_mat) if r.kw else (g.owner.kw, g.owner.kh, g.owner.kerb_mat)
            k0 = 0 if r.kw else s["b"]
            if not kw or len(K) - k0 < 2:
                continue
            lift = g.lift + (r.lift - g.lift) * ease(seg_distance(K, g.line) / BLEND)
            kerb_strip(sheet(mat), K[k0:], N[k0:], lift[k0:], kw, kh, h)
            self.footprints.append(np.vstack([K[k0:], (K[k0:] + N[k0:] * (kw + .5))[::-1]]))
            wr, wg = s["wr"], g.walk
            if not (wr if g.closed else wr or wg):
                continue
            P, Nw = K, N
            nose = g.closed and r.style == "modern"
            if nose:                             # along a square today's pavement runs on a few metres behind its kerb to a rounded end
                taper = wr + 1.0
                done = float(g._ahead(s["gb"], s["sgn"])[s["j"]])
                stops = sorted({*np.arange(done + .5, taper, .5).tolist(), taper,
                                *(float(g._ahead(s["gb"], s["sgn"])[q]) for q in g.between(g.s[s["j"]], s["gb"] + s["sgn"] * taper, s["sgn"]))})
                more = [g.at(s["gb"] + s["sgn"] * q) for q in stops]
                turn = 1.0 if np.dot((more[0][1][1], -more[0][1][0]), N[-1]) > 0 else -1.0
                P = np.vstack([K] + [q for q, _ in more])
                Nw = np.vstack([N] + [(turn * t[1], -turn * t[0]) for _, t in more])
            elif g.closed:                       # the crepidines narrow to nothing over a longer stretch
                taper = 3.0 * wr + 4.0
                on = g.between(g.s[s["j"]], s["gb"] + s["sgn"] * taper, s["sgn"])
                P = np.vstack([K, g.pts[on].reshape(-1, 2), g.at(s["gb"] + s["sgn"] * taper)[0]])
                Nw = np.vstack([N, g.normals[on].reshape(-1, 2), g.normals[on[-1] if on else s["j"]]])
            u = lengths(P)
            ua, ub = u[s["a"]], u[s["b"]]
            if nose:
                w = wr * np.sqrt(np.clip(1.0 - (np.maximum(u - ub, 0.0) / taper) ** 2, 0.0, 1.0))
            elif g.closed:
                w = np.where(u <= ub, wr, wr * (1.0 - (u - ub) / taper))
            elif wr:                             # round the corner into the other street's pavement
                w = np.where(u <= ua, wr, np.where(u >= ub, wg, wr + (wg - wr) * (u - ua) / max(ub - ua, 1e-6)))
            else:                                # none of its own: the other street's comes round the corner and narrows away
                w = wg * np.clip(u / ub, 0.0, 1.0)
            w = np.maximum(w, .04)
            lift = g.lift + (r.lift - g.lift) * ease(seg_distance(P, g.line) / BLEND)
            walk_strip(sheet(WALK.get(r.style, "Sidewalk")), P, Nw, w, lift, kw, kh, h)
            self.footprints.append(np.vstack([P, (P + Nw * (kw + w + .6)[:, None])[::-1]]))


def junction(road, end):
    """The Mouth of a street's end that lies on another street's carriageway or runs onto a square, else None."""
    mid = road.pts if end == -1 else road.pts[::-1]
    tip = mid[-1]
    line = np.vstack([mid, tip + (tip - mid[-2]) / np.linalg.norm(tip - mid[-2]) * 15.0])
    for m in ROADS:
        if m is road or m.style == "path" or seg_distance(tip[None], m.pts)[0] > m.hw + 1.0:
            continue
        back = mid[max(len(mid) - 1 - int((m.hw + 10.0) / 2), 0)]            # a point well off the other street, to tell the side
        side = 1 if project(back[None], m.pts, m.s)[1][0] > 0 else -1
        g = Bound(m, m.pts + m.left * side * m.hw, m.left * side, False, m.lift, m.walk[0 if side > 0 else 1] if m.kw else 0.0, side)
        hits = crossings(line, g.line)
        if hits:
            return Mouth(road, end, g, hits[-1][2])
    for a in AREAS:
        hits = crossings(line, a.bound.line)
        if hits and (inside(a.outline, *tip) or hits[-1][0] > lengths(mid)[-1] - 20.0):
            return Mouth(road, end, a.bound, hits[-1][2])
    return None


def roads(state, h):
    ROADS[:] = [Road(d, state, i) for i, d in enumerate(DATA["roads"][state])]
    AREAS[:] = [Area(a) for a in DATA.get("areas", {}).get(state, [])]
    found = [junction(r, end) for r in ROADS if r.style != "path" for end in (0, -1)]
    MOUTHS[:] = [m for m in found if m and m.ok]
    for m in found:
        if m and not m.ok:
            print("junction: %s could not be opened onto %s" % (m.road.name, m.g.owner.name))
    for m in MOUTHS:                 # a junction on a street needs that street's own kerb either side of it
        if not m.g.closed and not all(m.g.owner.first < s["j"] < m.g.owner.last for s in m.sides):
            print("junction: %s lies in the mouth of %s, move it along" % (m.road.name, m.g.owner.name))
    for r in ROADS:
        build_road(r, h)
    sheets = {}
    for m in MOUTHS:
        m.build(h, lambda material: sheets.setdefault(material, Sheet()))
    for material, sheet in sorted(sheets.items()):
        sheet.register("Junction" + material, material, turned=True)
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
    for mouth in MOUTHS:                                         # the junctions' flared carriageways and corner pavements
        for poly in mouth.footprints:
            sl = m.box(poly.min(0) - 1, poly.max(0) + 1)
            if sl is not None:
                X, Y = m.coords(sl)
                m.road[sl] |= points_inside([tuple(q) for q in poly], X, Y)
            m.ring(m.wear, np.vstack([poly, poly[:1]]), 0.0, .9, 1.2, .9 if state == "past" else .45)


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
    on = next((t for t in TERRACES if t.covers(x, y)), None)
    if on is not None:                    # on a platform: on its top, and none inside its buildings
        if on.in_block(x, y):
            return
        z = on.level + lift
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
# On a slope a house is let into it: it stands HOUSE_SET of the fall across its corners above the lowest corner
# (no more than HOUSE_FOOT - 1 m: its wall goes down HOUSE_FOOT), so the uphill side is buried by a fraction of
# the fall, not all of it; where the fall is more than HOUSE_STEEP no house is built (it would be buried by
# more than a storey). Until 2026-12-17 houses stood on their lowest corner, buried up to 19 m uphill.
HOUSE_FOOT, HOUSE_SET, HOUSE_STEEP = 10.0, .7, 14.0
TINTS = ("Ochre", "Red", "Pale")


def house_meshes():
    for name, w, d, n in HOUSES:
        top = n * STOREY
        for tint in TINTS:
            key = "House%s_%s" % (name, tint)
            if key not in K.OBJECTS:
                mesh(key, "Stucco" + tint, joints=False, shared=True).box(K.local, -w / 2, w / 2, -d / 2, d / 2, -HOUSE_FOOT, top)   # deep foot for slopes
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
    ground = [h(x + u * c - v * s, y + u * s + v * c) for u in (-w / 2, 0.0, w / 2) for v in (-d / 2, 0.0, d / 2)]
    lo, fall = min(ground), max(ground) - min(ground)
    z = lo + min(HOUSE_SET * fall, HOUSE_FOOT - 1.0)
    tint = rng.choice(("Ochre", "Ochre", "Red", "Pale"))
    if fall > HOUSE_STEEP:                                  # too steep: left as hillside (the same random draws)
        return False
    near = math.hypot(x, y) < WINDOWS_WITHIN                # further off the windows are lost in the haze
    for p in ("House%s_%s" % (name, tint), "Roof" + name) + (("Windows" + name,) if near else ()):
        place(p, (x, y, z), yaw, 1.0)
    return True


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
            count += house(x, y, h, rng, math.degrees(gy) + rng.choice((0, 90, 180, 270)) + rng.uniform(-4, 4), kinds)
    print("city:", count, "houses")


TERRACES = []           # this state's platforms (Terrace), for tree()


def build(state):
    import landmarks as L
    rng = random.Random(1930 if state == "ruin" else 130)
    h = height_fn(state)
    TERRACES[:] = terraces(state)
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

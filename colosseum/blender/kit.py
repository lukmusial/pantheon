"""Building kit: closed solids, swept mouldings, columns, then clean-up and export.

Every solid is closed when it is added. finish() turns each one outwards, removes the faces where two solids
touch, welds, bevels hard edges, and gives each vertex colour (R, G random per separate block) and UVs in
metres along the ring and up the wall, which the stone material uses to draw ashlar joints.
"""

import json
import math
import os
import random

import bmesh
import bpy
import numpy as np
from mathutils import noise

import grid as G

OBJECTS = {}
# Bevelled parts people step up and down: their nosings, bevelled at 45 degrees, are just too steep for the visitor's
# movement (walkable up to 44.8 degrees), which lands on the bevel when it steps up and refuses the step (walk test
# "route", December 2026). Each gets a twin without the bevel, "<name>_Flat", that Unreal uses as its collision
# (ue/scripts/build_scene.py: the mesh's complex collision mesh); the bevel stays where it is seen.
FLAT_COLLISION = ("Aisles", "Cavea", "Podium", "GalleryStone", "Steps", "Kerb", "NewSeats", "VenusRomaCrepis", "VenusRomaPlatform",
                  "VenusRomaPorticoFloor", "VenusRomaRuinPlatform", "VenusRomaPathEdge",
                  "Balteus", "CaveaWall", "Second", "Third", "Doorway", "TerraceWall")    # the walls with sills stepped over
FLATS = []
INSTANCES = {}          # mesh name: [[x, y, z, yaw in degrees, scale], ...]
TAU = 2 * math.pi


class Mesh:
    """joints: UVs in metres, so the material draws masonry joints; "box" for walls that do not follow the ring,
    False puts every face inside one block. rough: erosion in metres, on a surface cut into pieces of `grain`."""

    def __init__(self, name, material, bevel=0.0, joints=True, smooth=40.0, shared=False, rough=0.0, grain=0.6):
        self.name, self.material, self.bevel, self.joints, self.smooth, self.shared = name, material, bevel, joints, smooth, shared
        self.rough, self.grain = rough, grain
        self.v, self.f = [], []

    def solid(self, verts, faces):
        n = len(self.v)
        self.v.extend(tuple(p) for p in verts)
        self.f.extend(tuple(n + i for i in f) for f in faces)

    def prism(self, a, b):
        """A closed solid between two matching outlines."""
        k = len(a)
        self.solid(list(a) + list(b), [tuple(range(k - 1, -1, -1)), tuple(range(k, 2 * k))]
                   + [(i, (i + 1) % k, k + (i + 1) % k, k + i) for i in range(k)])

    def sweep(self, rings, closed=False):
        """A closed outline carried through several positions."""
        k, n = len(rings[0]), len(rings)
        faces = [] if closed else [tuple(range(k - 1, -1, -1)), tuple(range((n - 1) * k, n * k))]
        for r in range(n if closed else n - 1):
            a, b = r * k, (r + 1) % n * k
            faces += [(a + i, a + (i + 1) % k, b + (i + 1) % k, b + i) for i in range(k)]
        self.solid([p for ring in rings for p in ring], faces)

    def box(self, f, u0, u1, v0, v1, z0, z1):
        """f maps local (u, v, z) to the world."""
        q = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
        self.prism([f(u, v, z0) for u, v in q], [f(u, v, z1) for u, v in q])

    def lathe(self, profile, n=24, x=0.0, y=0.0):
        """Revolved (radius, z) profile; first and last point should lie on or near the axis."""
        rings = []
        for j in range(n):
            c, s = math.cos(TAU * j / n), math.sin(TAU * j / n)
            rings.append([(x + max(r, 0.001) * c, y + max(r, 0.001) * s, z) for r, z in profile])
        m = len(profile)
        faces = [(j * m + i, (j + 1) % n * m + i, (j + 1) % n * m + i + 1, j * m + i + 1) for j in range(n) for i in range(m - 1)]
        faces += [tuple(j * m for j in range(n - 1, -1, -1)), tuple(j * m + m - 1 for j in range(n))]
        self.solid([p for r in rings for p in r], faces)

    def tube(self, pts, r, n=6):
        rings = []
        for i, p in enumerate(pts):
            a, b = np.array(pts[max(i - 1, 0)], float), np.array(pts[min(i + 1, len(pts) - 1)], float)
            d = (b - a) / np.linalg.norm(b - a)
            s = np.cross(d, (0, 0, 1.0))
            s = s / np.linalg.norm(s) if np.linalg.norm(s) > 1e-6 else np.array((1.0, 0, 0))
            t = np.cross(s, d)
            rings.append([tuple(np.array(p) + r * (math.cos(TAU * k / n) * s + math.sin(TAU * k / n) * t)) for k in range(n)])
        self.sweep(rings)


def mesh(name, material, **kw):
    if name not in OBJECTS:
        OBJECTS[name] = Mesh(name, material, **kw)
    return OBJECTS[name]


def place(name, p, yaw=0.0, scale=1.0):
    INSTANCES.setdefault(name, []).append([round(p[0], 4), round(p[1], 4), round(p[2], 4), round(yaw, 3), scale])


# --------------------------------------------------------------------------
# Profiles: (projection, height above the profile's foot)
# --------------------------------------------------------------------------

def entablature(h, out):
    """Architrave in two fascias, frieze, cornice."""
    return [(-0.2, 0), (.02 * out, 0), (.02 * out, .13 * h), (.07 * out, .135 * h), (.07 * out, .27 * h), (.17 * out, .30 * h), (.17 * out, .335 * h),
            (.03 * out, .34 * h), (.03 * out, .60 * h), (.14 * out, .64 * h), (.20 * out, .70 * h), (.72 * out, .73 * h), (.72 * out, .85 * h),
            (.80 * out, .86 * h), (.86 * out, .90 * h), (.96 * out, .95 * h), (out, .97 * h), (out, h), (-0.2, h)]


def small_cornice(h, out):
    return [(-0.15, 0), (.1 * out, 0), (.25 * out, .22 * h), (.7 * out, .42 * h), (.7 * out, .68 * h), (.92 * out, .85 * h), (out, .88 * h), (out, h), (-0.15, h)]


def foot_moulding(h, out):
    return [(-0.15, 0), (out, 0), (out, .55 * h), (.8 * out, .68 * h), (.35 * out, .82 * h), (.2 * out, h), (-0.15, h)]


def attic_base(d, b):
    pts = [(0, .30), (.62, .30), (.66, .36), (.67, .44), (.64, .52), (.58, .56), (.56, .58), (.52, .62), (.50, .70), (.52, .76), (.56, .78), (.58, .80),
           (.59, .86), (.57, .92), (.52, .96), (.50, 1), (0, 1)]
    return [(r * d, z * b) for r, z in pts]


# --------------------------------------------------------------------------
# Columns
# --------------------------------------------------------------------------

def local(u, v, z):
    return u, v, z


def shaft(m, d, z0, z1, n=28):
    """Straight for a third, then narrowing to 0.86."""
    pts = [(0, z0)]
    for i in range(7):
        s = i / 6
        k = 1.0 if s < .33 else 1 - .14 * ((s - .33) / .67) ** 1.6
        pts.append((d / 2 * k, z0 + (z1 - z0) * s))
    m.lathe(pts + [(0, z1)], n)


def column(name, order, h, d, material="Travertine", shaft_material=None):
    """A whole column standing on the origin, facing -Y; engaged ones are simply set into the wall."""
    if name in OBJECTS:
        return
    m = mesh(name, material, joints=False, shared=True)
    s = mesh(name + "_Shaft", shaft_material, joints=False, shared=True) if shaft_material else m
    bh = .5 * d
    m.box(local, -.69 * d, .69 * d, -.69 * d, .69 * d, 0, .3 * bh)
    if order == "tuscan":
        m.lathe([(0, .3 * bh)] + [(x * d, z * bh) for x, z in [(.60, .3), (.66, .38), (.67, .52), (.63, .66), (.55, .74), (.55, .84), (.50, 1)]] + [(0, bh)], 28)
        ch, r = .5 * d, .43 * d
        shaft(s, d, bh, h - ch)
        m.lathe([(0, h - ch), (r, h - ch), (r * 1.12, h - .95 * ch), (r * 1.12, h - .86 * ch), (r, h - .84 * ch), (r, h - .6 * ch), (r * 1.1, h - .57 * ch)]
                + [(r * (1.1 + .32 * math.sin(a)), h - ch * (.57 - .27 * (1 - math.cos(a)))) for a in (.4, .8, 1.2, 1.57)] + [(0, h - .3 * ch)], 28)
        m.box(local, -.63 * d, .63 * d, -.63 * d, .63 * d, h - .3 * ch, h)
        return
    m.lathe(attic_base(d, bh), 28)
    if order == "ionic":
        ch, r = .55 * d, .43 * d
        zt, rv = h - .18 * ch, .25 * d
        shaft(s, d, bh, h - ch)
        m.lathe([(0, h - ch), (r, h - ch), (r * 1.1, h - .95 * ch), (r, h - .88 * ch), (r, h - .7 * ch), (r * 1.3, h - .42 * ch), (r * 1.3, zt), (0, zt)], 28)
        m.box(local, -.66 * d, .66 * d, -.6 * d, .6 * d, zt, h)
        for sx in (-1, 1):
            cx, cz = sx * .47 * d, zt - rv * .98
            for y0, y1, rr in ((-.58, .58, .80), (-.61, -.42, 1.0), (.42, .61, 1.0), (-.635, -.56, .42), (.56, .635, .42)):
                ring = [(cx + rv * rr * math.cos(TAU * i / 18), cz + rv * rr * math.sin(TAU * i / 18)) for i in range(18)]
                m.prism([(x, y0 * d, z) for x, z in ring], [(x, y1 * d, z) for x, z in ring])
        return
    # Corinthian. The Colosseum's own capitals were left in this plain form: smooth leaves, no acanthus carving
    ch, r = 1.12 * d, .43 * d
    z0 = h - ch
    shaft(s, d, bh, z0)
    m.lathe([(0, z0), (r * 1.08, z0), (r * 1.12, z0 + .03 * ch), (r, z0 + .06 * ch), (r, z0 + .5 * ch), (r * 1.1, z0 + .75 * ch), (r * 1.38, z0 + .87 * ch), (0, z0 + .87 * ch)], 24)
    for row, (top, lean) in enumerate(((.40, .30), (.70, .42))):
        for i in range(8):
            a = TAU * (i + .5 * row) / 8
            ca, sa = math.cos(a), math.sin(a)
            rings = []
            for q, tip in ((0, 0), (.35, 0), (.65, 0), (.85, 0), (1.0, .05), (1.03, .10)):
                out = r * (1.0 + lean * max(0, q - .3) ** 1.6 * 2.1) + tip * d
                w = .34 * d * (1 - .55 * max(0, q - .45) ** 1.3) * (.7 if tip > .06 else 1)
                z, th = z0 + .05 * ch + (top - .05) * ch * q, .05 * d
                rings.append([(ca * o - sa * u, sa * o + ca * u, z) for o, u in
                              ((out - th, -w / 2), (out + .015 * d, -w / 2), (out + th * .9, 0), (out + .015 * d, w / 2), (out - th, w / 2))])
            m.sweep(rings)
    for i in range(4):                      # corner volutes
        a = TAU * (i + .5) / 4
        ca, sa = math.cos(a), math.sin(a)
        ring = [(.72 * d + .12 * d * math.cos(TAU * j / 12), z0 + .78 * ch + .12 * d * math.sin(TAU * j / 12)) for j in range(12)]
        m.prism([(ca * q + sa * .06 * d, sa * q - ca * .06 * d, z) for q, z in ring], [(ca * q - sa * .06 * d, sa * q + ca * .06 * d, z) for q, z in ring])
    out = []                                # abacus with hollow sides
    for i in range(4):
        for j in range(-3, 3):
            b = TAU * i / 4 + TAU / 4 + j / 3 * TAU / 8
            q = .86 * d * (1 - .26 * (1 - (j / 3) ** 2))
            out.append((q * math.cos(b), q * math.sin(b)))
    m.prism([(x, y, z0 + .87 * ch) for x, y in out], [(x * 1.04, y * 1.04, h) for x, y in out])


# --------------------------------------------------------------------------
# Clean-up and export
# --------------------------------------------------------------------------

def _ring_uv(co, normal, scale):
    """Metres along the ring (or across it, on faces that run inwards) and height."""
    a, b = G.OUTER
    t = np.unwrap(np.arctan2(co[:, 1] / b, co[:, 0] / a))
    s = np.interp(np.mod(t, TAU), G.ARC_T, G.ARC_S)
    s = np.where(np.abs(s - s[0]) > G.PERIMETER / 2, s - np.sign(s - s[0]) * G.PERIMETER, s) * scale
    r = np.hypot(co[:, 0], co[:, 1])
    if abs(normal.z) > .7:
        return np.stack([s, r], 1)
    c = np.mean(co, 0)
    out = G.normal(a, b, math.atan2(c[1] / b, c[0] / a))
    along = abs(normal.x * out[0] + normal.y * out[1]) / max(1e-6, math.hypot(normal.x, normal.y))
    return np.stack([s if along > .6 else r, co[:, 2]], 1)


TURNED = {}


def _volume(faces):
    total = 0.0
    for f in faces:
        c = [v.co for v in f.verts]
        total += sum(c[0].dot(c[i].cross(c[i + 1])) for i in range(1, len(c) - 1))
    return total / 6


def _islands(bm):
    done = set()
    for start in bm.verts:
        if start in done:
            continue
        stack, island = [start], []
        done.add(start)
        while stack:
            v = stack.pop()
            island.append(v)
            for e in v.link_edges:
                o = e.other_vert(v)
                if o not in done:
                    done.add(o)
                    stack.append(o)
        yield island


def _erode(bm, amount, grain):
    """Cut the faces small, then push every vertex about by a noise that depends only on where it is, so that
    neighbours stay together."""
    for _ in range(8):
        long = [e for e in bm.edges if e.calc_length() > grain * 1.6]
        if not long:
            break
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    for v in bm.verts:
        v.co += amount * (noise.noise_vector(v.co * .55) + .55 * noise.noise_vector(v.co * 1.7) + .3 * noise.noise_vector(v.co * 4.1))


def build_object(m, rng):
    data = bpy.data.meshes.new(m.name)
    data.from_pydata(m.v, [], m.f)
    bm = bmesh.new()
    bm.from_mesh(data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])      # every solid is still a closed island
    for island in _islands(bm):                               # the guess above turned curled leaves inside out
        faces = {f for v in island for f in v.link_faces}
        if all(e.is_manifold for f in faces for e in f.edges) and _volume(faces) < 0:
            bmesh.ops.reverse_faces(bm, faces=list(faces))
            TURNED[m.name] = TURNED.get(m.name, 0) + 1
    seen = {}                                                 # faces shared by two touching solids
    for f in bm.faces:
        key = tuple(sorted((round(v.co.x, 3), round(v.co.y, 3), round(v.co.z, 3)) for v in f.verts))
        seen.setdefault(key, []).append(f)
    twins = [f for fs in seen.values() if len(fs) == 2 for f in fs]
    if twins:
        bmesh.ops.delete(bm, geom=twins, context="FACES")
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0005)
    col = bm.loops.layers.color.new("Col")
    for island in _islands(bm):
        c = (rng.random(), rng.random(), 0.0, 1.0)
        for v in island:
            for loop in v.link_loops:
                loop[col] = c
    if m.bevel and not m.rough and m.name.split("_")[0] in FLAT_COLLISION:
        _flat_twin(m, bm)
    if m.bevel:
        edges = [e for e in bm.edges if e.is_manifold and e.calc_face_angle(0.0) > math.radians(35)]
        if edges:
            bmesh.ops.bevel(bm, geom=edges, offset=m.bevel, offset_type="OFFSET", segments=1, profile=0.5, affect="EDGES", clamp_overlap=True)
    bmesh.ops.dissolve_degenerate(bm, dist=0.0005, edges=bm.edges[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    if m.rough:
        _erode(bm, m.rough, m.grain)
        bm.normal_update()
    uv = bm.loops.layers.uv.new("UVMap")
    scale = m.joints if isinstance(m.joints, float) else 1.0
    for f in bm.faces:
        f.smooth = True
        if m.joints and not m.shared:
            co = np.array([loop.vert.co for loop in f.loops])
            n = f.normal
            if m.joints == "box":
                flat = co[:, :2] if abs(n.z) > .7 else co[:, [1, 2]] if abs(n.x) > abs(n.y) else co[:, [0, 2]]
            else:
                flat = _ring_uv(co, n, scale)
            for loop, q in zip(f.loops, flat):
                loop[uv].uv = q
        else:
            for loop in f.loops:
                loop[uv].uv = (-1000.0, -1000.0)      # the material draws no joints here
    hard = math.cos(math.radians(m.smooth))
    for e in bm.edges:
        fs = e.link_faces
        if len(fs) != 2 or fs[0].normal.dot(fs[1].normal) < hard:
            e.smooth = False
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new(m.name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj["material"] = m.material
    if m.bevel:
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("n", "WEIGHTED_NORMAL")
        mod.mode, mod.weight, mod.keep_sharp = "FACE_AREA", 50, True
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return obj


def _flat_twin(m, bm):
    """The collision twin of a bevelled part: the same solids, unbevelled and unroughened, no UVs."""
    flat = bm.copy()
    bmesh.ops.dissolve_degenerate(flat, dist=0.0005, edges=flat.edges[:])
    bmesh.ops.triangulate(flat, faces=flat.faces[:], quad_method="BEAUTY", ngon_method="BEAUTY")
    flat.loops.layers.uv.new("UVMap")
    data = bpy.data.meshes.new(m.name + "_Flat")
    flat.to_mesh(data)
    flat.free()
    obj = bpy.data.objects.new(m.name + "_Flat", data)
    bpy.context.scene.collection.objects.link(obj)
    obj["material"] = m.material
    obj["collision_for"] = m.name
    FLATS.append(obj)


def finish():
    rng = random.Random(80)
    built = [build_object(m, rng) for _, m in sorted(OBJECTS.items()) if m.f]
    print("turned right side out:", TURNED)
    print("flat collision twins:", len(FLATS))
    return built + FLATS


def export(objects, folder, state, only=None):
    folder = os.path.join(folder, state)
    os.makedirs(folder, exist_ok=True)
    entries = []
    for obj in objects:
        file = "%s_%s.fbx" % (state.capitalize(), obj.name)
        base = obj.get("collision_for")
        entries.append({"name": file[:-4], "file": file, "part": obj.name, "material": obj["material"], "triangles": len(obj.data.polygons),
                        "shared": OBJECTS[base or obj.name].shared})
        if base:
            entries[-1]["collision_for"] = base
        if only and not obj.name.startswith(only):
            continue
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.fbx(filepath=os.path.join(folder, file), use_selection=True, mesh_smooth_type="OFF", colors_type="LINEAR",
                                 apply_scale_options="FBX_SCALE_UNITS", add_leaf_bones=False, bake_anim=False)
    with open(os.path.join(folder, "manifest.json"), "w") as fh:
        json.dump({"units": "metres, Blender axes", "state": state, "objects": entries, "instances": INSTANCES}, fh, indent=1)
    drawn = sum(e["triangles"] * (len(INSTANCES.get(e["part"], [])) if e["shared"] else 1) for e in entries if "collision_for" not in e)
    print("exported %d objects, %d triangles stored, %d drawn with copies" % (len(entries), sum(e["triangles"] for e in entries), drawn))

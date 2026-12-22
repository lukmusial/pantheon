"""Scanned figures and reliefs for the Arch of Constantine: the captive Dacians on the attic and the Hadrianic tondo
whose plaster cast was scanned.

    blender -b --factory-startup --python-exit-code 1 --python blender/arch_constantine_scans.py -- [key ...] [--check DIR]

Reads the raw scans from shared/assets/statues/raw/<Zenodo record>/model.glb (not in git; the URLs are in SCANS and
TONDI) and writes into assets/architecture/arch_constantine:

- dacians/Dacian_<key>.fbx and dacians/Dacian_<key>Head.fbx: one standing captive in metres, z up, facing -Y, his
  base on z = 0 and centred on x = y = 0, at the height of the arch's figures (FIGURE, or the scan's own "height"). "Head"
  holds the head and the hands, which on the arch are Pietro Bracci's restorations of 1732 in white marble; the rest is
  pavonazzetto. Exported with the FBX settings of the arch's parts (kit.export). dacians/dacians.json lists the files, triangles and
  sources; blender/arch_constantine_dacians.py puts them on the plinths.
- ton_<name>_cast.png for each scanned tondo: a height map of the cast (white is high) like the photo map ton_<name>.png
  beside it, turned and mirrored to match it, at 4 mm a pixel; arch_constantine.relief() reads it by name.

--check DIR renders check pictures (body grey, head and hands white; the height maps beside the photo maps) into DIR.
"""

import json
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
RAW = os.path.abspath(os.path.join(ROOT, "..", "shared", "assets", "statues", "raw"))
OUT = os.path.join(ROOT, "assets", "architecture", "arch_constantine")
# the generated figure's height with its own base (arch_constantine.dacian at scale 1.12), fitted to the photograph
# of the south face: plinth top at 17.4 m, top of the head at about 20.3 m
FIGURE = 2.62 * 1.12
TRIS = 60_000               # a figure: the attic is 17.4 m up, seen from 10 m or more (1 px is about 1 cm there)

# height: the figure's height in metres with its base (FIGURE unless given; a capped figure stands taller, so that its
# shoulders are at the height of the others');
# the head: above neck * height within neck_r of a point `beard` forward of the head's axis (neck and beard), and above
# chin * height within head_r of the axis;
# hands: (z0, z1) as fractions of the height, half width in metres, depth behind the most forward point in metres, and
# optionally the box's offset across from the head's axis in metres; or a list of such boxes, one a hand
SCANS = {
    "ludovisi_left": {
        "record": "10379781", "title": "Dacian On the Left", "author": "kemcclin", "licence": "CC BY 4.0",
        "sketchfab": "https://sketchfab.com/3d-models/dacian-on-the-left-8ef08ba64d0e47cf8713c9a32d158ca0",
        "zenodo": "https://zenodo.org/records/10379781",
        "statue": "captive Dacian, Casino dell'Aurora (Casino di Villa Boncompagni Ludovisi), Rome, left of the pair",
        "neck": 0.825, "neck_r": 0.12, "beard": 0.06, "chin": 0.855, "head_r": 0.2, "hands": (0.56, 0.645, 0.18, 0.12),
    },
    "ludovisi_right": {
        "record": "10241280", "title": "Dacian on the Right", "author": "kemcclin", "licence": "CC BY 4.0",
        "sketchfab": "https://sketchfab.com/3d-models/dacian-on-the-right-b614f5b7823042979c5d1d2e30691fff",
        "zenodo": "https://zenodo.org/records/10241280",
        "statue": "captive Dacian, Casino dell'Aurora (Casino di Villa Boncompagni Ludovisi), Rome, right of the pair",
        "neck": 0.825, "neck_r": 0.12, "beard": 0.06, "chin": 0.855, "head_r": 0.2, "hands": (0.56, 0.645, 0.18, 0.12),
    },
    "naples": {
        "record": "21646435", "title": "Statue of a Dacian", "author": "Scan the World", "licence": "CC BY-NC-SA 4.0",
        "myminifactory": "https://www.myminifactory.com/object/3d-print-85697",
        "zenodo": "https://zenodo.org/records/21646435",
        "statue": "captive Dacian wearing the pileus, Naples (Scan the World)",
        "height": 3.08,
        "neck": 0.775, "neck_r": 0.12, "beard": 0.06, "chin": 0.815, "head_r": 0.21,
        # two hands apart: one raised to the cloak at his right shoulder (viewer's left), the other at his waist
        "hands": [(0.705, 0.79, 0.07, 0.10, -0.18), (0.505, 0.60, 0.085, 0.09, 0.19)],
    },
}
TONDI = {
    "ton_n3": {
        "record": "10308378", "title": "Moulage de l'un des tondi d'Hadrien",
        "author": "Université Paris 1 Panthéon-Sorbonne (Sketchfab: Sorbonne-university-Paris1); model by Constance Thirouard and Emma Legrand",
        "licence": "CC BY 4.0",
        "sketchfab": "https://sketchfab.com/3d-models/moulage-de-lun-des-tondi-dhadrien-e6ba3288948f4ee1b3b2dbfb70420e36",
        "zenodo": "https://zenodo.org/records/10308378",
        "statue": "plaster cast of a Hadrianic tondo of the arch, Institut d'art et d'archéologie, Paris",
        "front": (1.0, 0.0, 0.0), "up": (0.0, 0.0, 1.0),           # the carved face looks along +X in the scan, +Z is up
        "cast_area": {"r": 0.93, "y_min": -0.62},                    # the cast stands for the carving inside these (radius, height / R)
    },
}
FBX = dict(use_selection=True, mesh_smooth_type="OFF", colors_type="LINEAR", apply_scale_options="FBX_SCALE_UNITS",
           add_leaf_bones=False, bake_anim=False)


def points(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def active(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for o in meshes:
        m = o.matrix_world.copy()
        o.parent = None
        o.data.transform(m)
        o.matrix_world = Matrix.Identity(4)
    for o in [o for o in bpy.data.objects if o.type != "MESH"]:
        bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    obj.data.materials.clear()
    return obj


def clean(obj, keep=0.002):
    """Weld the scan's chunks, then drop loose pieces with fewer than `keep` of the faces (floating scan noise)."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.0005)
    bmesh.ops.dissolve_degenerate(bm, dist=0.0001, edges=bm.edges[:])
    bm.faces.ensure_lookup_table()
    seen, islands = set(), []
    for f in bm.faces:
        if f.index in seen:
            continue
        stack, isl = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        islands.append(isl)
    small = [f for isl in islands if len(isl) < keep * len(bm.faces) for f in isl]
    if small:
        bmesh.ops.delete(bm, geom=small, context="FACES")
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(obj.data)
    bm.free()
    return len(islands), len(small)


def settle(obj, height=FIGURE):
    """Scale to `height`, base on z = 0, the base's footprint centred on the axis."""
    co = points(obj)
    obj.data.transform(Matrix.Scale(height / (co[:, 2].max() - co[:, 2].min()), 4))
    co = points(obj)
    low = co[co[:, 2] < co[:, 2].min() + 0.15]
    c = (low.min(0) + low.max(0)) / 2
    obj.data.transform(Matrix.Translation(Vector((-c[0], -c[1], -co[:, 2].min()))))


def tilt(obj):
    """The tilt of the base's underside in degrees (a plane fitted to the lowest centimetre)."""
    co = points(obj)
    low = co[co[:, 2] < co[:, 2].min() + 0.01]
    if len(low) < 10:
        return 0.0
    a, b, _ = np.linalg.lstsq(np.c_[low[:, 0], low[:, 1], np.ones(len(low))], low[:, 2], rcond=None)[0]
    return math.degrees(math.atan(math.hypot(a, b)))


def close(obj):
    """Fill the scan's holes (the open back and underside, gaps in the scan), so each piece is a closed solid and
    kit.finish() can tell its outside: on an open shell its guess flips whole figures inside out."""
    active(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.fill_holes(sides=0)
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.quads_convert_to_tris(quad_method="BEAUTY", ngon_method="BEAUTY")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    seen = set()
    for f in bm.faces:                                              # each piece the right way out: positive volume
        if f.index in seen:
            continue
        stack, isl = [f], []
        seen.add(f.index)
        while stack:
            g = stack.pop()
            isl.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h.index not in seen:
                        seen.add(h.index)
                        stack.append(h)
        vol = sum(g.verts[0].co.dot(g.verts[i].co.cross(g.verts[i + 1].co)) for g in isl for i in range(1, len(g.verts) - 1))
        if vol < 0:
            bmesh.ops.reverse_faces(bm, faces=isl)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    bm.to_mesh(obj.data)
    bm.free()
    return open_edges


def decimate(obj, most):
    if tris(obj) <= most:
        return
    active(obj)
    mod = obj.modifiers.new("d", "DECIMATE")
    mod.ratio = most / tris(obj)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def split_head(obj, cfg):
    """Move the head (above the neck, near the head's axis) and the hands into a second object."""
    H = cfg.get("height", FIGURE)
    co = points(obj)
    ax = co[co[:, 2] > 0.9 * H][:, :2].mean(0)
    cen = np.empty(len(obj.data.polygons) * 3)
    obj.data.polygons.foreach_get("center", cen)
    cen = cen.reshape(-1, 3)
    r = np.hypot(cen[:, 0] - ax[0], cen[:, 1] - ax[1])
    rb = np.hypot(cen[:, 0] - ax[0], cen[:, 1] - ax[1] + cfg["beard"])          # the beard hangs forward of the head's axis
    head = ((cen[:, 2] > cfg["neck"] * H) & (rb < cfg["neck_r"])) | ((cen[:, 2] > cfg["chin"] * H) & (r < cfg["head_r"]))
    boxes = cfg["hands"] if isinstance(cfg["hands"], list) else [cfg["hands"]]
    hands = np.zeros(len(cen), bool)
    for box in boxes:
        z0, z1, hw, hd = box[:4]
        hx = ax[0] + (box[4] if len(box) > 4 else 0.0)
        front = co[(co[:, 2] > z0 * H) & (co[:, 2] < z1 * H) & (np.abs(co[:, 0] - hx) < hw)]
        hy = front[:, 1].min()                                      # the most forward point there (the front is -Y)
        hands |= (cen[:, 2] > z0 * H) & (cen[:, 2] < z1 * H) & (np.abs(cen[:, 0] - hx) < hw) & (cen[:, 1] < hy + hd)
    sel = head | hands
    active(obj)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="DESELECT")
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.data.polygons.foreach_set("select", sel)
    obj.data.update()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.separate(type="SELECTED")
    bpy.ops.object.mode_set(mode="OBJECT")
    other = [o for o in bpy.data.objects if o.type == "MESH" and o != obj][0]
    return other, float(sel.mean())


def export(obj, name):
    os.makedirs(os.path.join(OUT, "dacians"), exist_ok=True)
    obj.name = obj.data.name = name
    active(obj)
    path = os.path.join(OUT, "dacians", name + ".fbx")
    bpy.ops.export_scene.fbx(filepath=path, **FBX)
    return os.path.relpath(path, ROOT)


def picture(objs, path, height=FIGURE):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.show_cavity = True
    scene.render.resolution_x, scene.render.resolution_y = 420, 560
    w = bpy.data.worlds.new("w")
    w.color = (0.55, 0.6, 0.68)
    scene.world = w
    for o, col in objs:
        m = bpy.data.materials.new("m")
        m.diffuse_color = col
        o.data.materials.clear()
        o.data.materials.append(m)
    cd = bpy.data.cameras.new("c")
    cd.type = "ORTHO"
    cd.ortho_scale = height * 1.1
    cam = bpy.data.objects.new("c", cd)
    scene.collection.objects.link(cam)
    scene.camera = cam
    shots = []
    for k, (ang, el) in enumerate(((0, 0), (35, -30), (180, 0))):
        a, e = math.radians(ang), math.radians(el)
        d = Vector((-math.sin(a) * math.cos(e), math.cos(a) * math.cos(e), -math.sin(e)))   # camera -> figure
        cam.location = Vector((0, 0, height / 2)) - d * 20
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        f = path.replace(".png", "_%d.png" % k)
        scene.render.filepath = f
        bpy.ops.render.render(write_still=True)
        shots.append(f)
    return shots


def figure(key, cfg, check):
    obj = load(os.path.join(RAW, cfg["record"], "model.glb"))
    raw = tris(obj)
    height = cfg.get("height", FIGURE)
    settle(obj, height)
    islands, scraps = clean(obj)
    settle(obj, height)
    decimate(obj, TRIS)
    holes = close(obj)
    if obj.data.has_custom_normals:
        active(obj)
        bpy.ops.mesh.customdata_custom_splitnormals_clear()
    head, share = split_head(obj, cfg)
    holes = close(obj) + close(head)                                # cap the cuts at the neck and wrists
    co = points(obj)
    entry = {"key": key, "body": export(obj, "Dacian_" + key), "head": export(head, "Dacian_%sHead" % key),
             "triangles": tris(obj) + tris(head), "raw_triangles": raw, "non_manifold_edges_left": holes, "islands": islands, "scrap_faces_removed": scraps,
             "head_and_hands_share": round(share, 3), "height_m": round(height, 3),
             "footprint_m": [round(float(np.ptp(co[:, 0])), 3), round(float(np.ptp(co[:, 1])), 3)],
             "base_tilt_deg": round(tilt(obj), 2)}
    entry.update({k: cfg[k] for k in ("title", "author", "licence", "sketchfab", "myminifactory", "zenodo", "statue") if k in cfg})
    if check:
        os.makedirs(check, exist_ok=True)
        picture([(obj, (0.62, 0.56, 0.6, 1)), (head, (0.97, 0.97, 0.95, 1))], os.path.join(check, "dacian_%s.png" % key), height)
    print("REPORT", json.dumps(entry))
    return entry


# --------------------------------------------------------------------------
# Tondi: the cast as a height map
# --------------------------------------------------------------------------

PX = 0.004                  # m a pixel
TONDO_R = 1.10              # the relief disc in arch_constantine.py
RIM_R = 1.175               # the outside of its rim (2.35 m across)
PHOTO_DEPTH = 0.11          # the depth arch_constantine.py gives the tondi drawn from photographs


def read_png(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, 4)[::-1, :, 0].astype(float)             # rows from the top


def bilinear(img, x, y):
    """Samples of img (rows from the top) at fractional pixel positions; outside is 0."""
    h, w = img.shape
    ok = (x >= 0) & (y >= 0) & (x <= w - 1) & (y <= h - 1)
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    tx, ty = x - x0, y - y0
    v = (img[y0, x0] * (1 - tx) + img[y0, x0 + 1] * tx) * (1 - ty) + (img[y0 + 1, x0] * (1 - tx) + img[y0 + 1, x0 + 1] * tx) * ty
    return np.where(ok, v, 0.0)


def edges(img):
    gy, gx = np.gradient(img)
    g = np.hypot(gx, gy)
    for _ in range(2):                                              # a little blur, so near misses still count
        g = (g + np.roll(g, 1, 0) + np.roll(g, -1, 0) + np.roll(g, 1, 1) + np.roll(g, -1, 1)) / 5
    return g


def tondo(name, cfg, check):
    """A height map of a scanned tondo cast, registered (turn, scale, shift) on the photo map it replaces."""
    obj = load(os.path.join(RAW, cfg["record"], "model.glb"))
    co = points(obj)
    c = co.mean(0)
    _, v = np.linalg.eigh(np.cov((co - c).T))
    n = v[:, 0]                                                     # the thin axis: the disc's normal
    if n @ np.array(cfg["front"]) < 0:
        n = -n                                                      # the carved face looks along cfg["front"]
    up = np.array(cfg["up"], float)
    e2 = up - (up @ n) * n
    e2 /= np.linalg.norm(e2)                                        # up in the picture
    e1 = np.cross(e2, n)                                            # right, seen from the front
    q = (co - c) @ np.c_[e1, e2, n]
    R = float(np.percentile(np.hypot(q[:, 0], q[:, 1]), 99.9))      # the scan's outline, plaster round the rim included
    # 1. the whole cast as a depth map along -n, at about PX in the scan's own units
    span = 2 * R
    big = int(round(span / (PX * span / (2 * RIM_R))))
    us = (np.arange(big) + 0.5) / big * span - R
    bvh = BVHTree.FromObject(obj, bpy.context.evaluated_depsgraph_get())
    top = float(q[:, 2].max()) + 0.1
    h = np.full((big, big), np.nan)
    N = Vector(-n)
    for j, y in enumerate(us[::-1]):                                # rows from the top
        for i, x in enumerate(us):
            hit = bvh.ray_cast(Vector(c + x * e1 + y * e2 + top * n), N)
            if hit[0] is not None:
                h[j, i] = top - hit[3]
    ok = ~np.isnan(h)
    yy, xx = np.meshgrid(us[::-1], us, indexing="ij")
    # 2. the field behind the figures: the lowest points of cells a fifteenth of the cast across, fitted with a gentle
    # quadratic surface (cells full of figures dropped), so a cast that is tilted or bowed comes out flat
    cell = max(4, big // 15)
    gx, gy, gz = [], [], []
    for j in range(0, big - cell + 1, cell):
        for i in range(0, big - cell + 1, cell):
            blk = ok[j:j + cell, i:i + cell]
            if blk.sum() > 0.8 * cell * cell:
                gz.append(np.percentile(h[j:j + cell, i:i + cell][blk], 5))
                gx.append(xx[j + cell // 2, i + cell // 2])
                gy.append(yy[j + cell // 2, i + cell // 2])
    gx, gy, gz = map(np.array, (gx, gy, gz))
    basis = lambda x, y: np.c_[np.ones_like(x), x, y, x * x, x * y, y * y]   # noqa: E731
    keep = np.ones(len(gz), bool)
    for _ in range(4):
        coef = np.linalg.lstsq(basis(gx[keep], gy[keep]), gz[keep], rcond=None)[0]
        res = gz - basis(gx, gy) @ coef
        keep = res < np.percentile(res, 55)
    depth = np.where(ok, h - (basis(xx.ravel(), yy.ravel()) @ coef).reshape(xx.shape), 0.0)
    # 3. register on the photo map: turn, scale and shift that line the carving's edges up with the photograph's
    ref = read_png(os.path.join(OUT, name + ".png"))
    rs = ref.shape[0]
    rv = (np.arange(rs) + 0.5) / rs * 2 * TONDO_R - TONDO_R         # metres on the arch
    ry, rx = np.meshgrid(rv[::-1], rv, indexing="ij")
    disc = np.hypot(rx, ry) < TONDO_R - 0.06
    ref_e = edges(ref)[disc]
    ref_e = (ref_e - ref_e.mean()) / ref_e.std()
    dep_e = edges(depth)

    def warp(rot, sc, dx, dy, X, Y, img):
        """img (the depth or its edges) seen on the arch's disc: arch metres -> scan units -> pixels of img."""
        a = math.radians(rot)
        u = (math.cos(a) * X - math.sin(a) * Y) / sc + dx
        w = (math.sin(a) * X + math.cos(a) * Y) / sc + dy
        return bilinear(img, (u + R) / span * big - 0.5, (R - w) / span * big - 0.5)

    best = (-9.0, None)
    s0 = RIM_R / R
    for rot in np.arange(-20, 20.1, 2.0):
        for sc in s0 * np.arange(0.9, 1.45, 0.05):
            for dx in np.arange(-0.15, 0.151, 0.05) * R:
                for dy in np.arange(-0.15, 0.151, 0.05) * R:
                    e = warp(rot, sc, dx, dy, rx[disc], ry[disc], dep_e)
                    sd = e.std()
                    if sd > 0:
                        score = float(((e - e.mean()) / sd * ref_e).mean())
                        if score > best[0]:
                            best = (score, (rot, sc, dx, dy))
    rot0, sc0, dx0, dy0 = best[1]
    for rot in rot0 + np.arange(-2, 2.01, 0.5):                     # refine round the best
        for sc in sc0 * np.arange(0.97, 1.031, 0.01):
            for dx in dx0 + np.arange(-0.03, 0.031, 0.01) * R:
                for dy in dy0 + np.arange(-0.03, 0.031, 0.01) * R:
                    e = warp(rot, sc, dx, dy, rx[disc], ry[disc], dep_e)
                    sd = e.std()
                    if sd > 0:
                        score = float(((e - e.mean()) / sd * ref_e).mean())
                        if score > best[0]:
                            best = (score, (rot, sc, dx, dy))
    score, (rot, sc, dx, dy) = best
    # 4. the map: the registered depth on the arch's disc at PX, scaled to metres, white the highest carving
    size = int(round(2 * TONDO_R / PX))
    xs = (np.arange(size) + 0.5) * PX - TONDO_R
    Y, X = np.meshgrid(xs[::-1], xs, indexing="ij")
    d = warp(rot, sc, dx, dy, X, Y, depth) * sc                     # metres
    inside = np.hypot(X, Y) < TONDO_R
    hi = float(np.percentile(d[inside], 99.7))
    hm = np.where(inside, np.clip(d / hi, 0, 1), 0.0)
    # where the cast is not the carving (the plaster along its cut edge, the ground strip below the feet, which the cast
    # fills in), the photo map takes over, at the depth it is drawn with on the arch (PHOTO_DEPTH)
    keep = cfg.get("cast_area", {})
    r = np.hypot(X, Y) / TONDO_R
    w = np.clip((keep.get("r", 0.93) - r) / 0.05, 0, 1) * np.clip((Y / TONDO_R - keep.get("y_min", -1.0)) / 0.06, 0, 1)
    photo = bilinear(ref, (X + TONDO_R) / (2 * TONDO_R) * rs - 0.5, (TONDO_R - Y) / (2 * TONDO_R) * rs - 0.5) * PHOTO_DEPTH / hi
    hm = np.where(inside, w * hm + (1 - w) * np.clip(photo, 0, 1), 0.0)
    img = bpy.data.images.new(name, size, size)
    rgba = np.ones((size, size, 4), np.float32)
    rgba[..., 0] = rgba[..., 1] = rgba[..., 2] = hm
    img.pixels.foreach_set(rgba[::-1].ravel())
    out = os.path.join(OUT, name + "_cast.png")
    img.filepath_raw = out
    img.file_format = "PNG"
    img.save()
    entry = {"key": name, "map": os.path.relpath(out, ROOT), "photo_map": os.path.relpath(os.path.join(OUT, name + ".png"), ROOT),
             "pixels": size, "m_per_px": PX, "relief_depth_m": round(hi, 3), "turn_deg": round(float(rot), 2),
             "scale_m_per_scan_unit": round(float(sc), 4), "shift_scan_units": [round(float(dx), 3), round(float(dy), 3)],
             "edge_match": round(score, 3)}
    entry.update({kk: cfg[kk] for kk in ("title", "author", "licence", "sketchfab", "zenodo", "statue")})
    print("REPORT", json.dumps(entry, ensure_ascii=False))
    return entry


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    check = None
    if "--check" in argv:
        i = argv.index("--check")
        check = os.path.abspath(argv[i + 1])
        argv = argv[:i] + argv[i + 2:]
    keys = argv or list(SCANS) + list(TONDI)
    listing = os.path.join(OUT, "dacians", "dacians.json")
    done = json.load(open(listing)) if os.path.exists(listing) else {}
    done.setdefault("figures", {})
    done.setdefault("tondi", {})
    for key in keys:
        if key in SCANS:
            done["figures"][key] = figure(key, SCANS[key], check)
        elif key in TONDI:
            done["tondi"][key] = tondo(key, TONDI[key], check)
        else:
            raise SystemExit("unknown key " + key)
    done["units"] = "metres, z up, figure facing -Y, base on z = 0; height maps white is high"
    os.makedirs(os.path.dirname(listing), exist_ok=True)
    with open(listing, "w") as fh:
        json.dump(done, fh, indent=1, ensure_ascii=False)


main()

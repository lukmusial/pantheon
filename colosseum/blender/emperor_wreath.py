"""Hadrian's laurel wreath: gilded leaves round the painted head, joined to the figure.

Run (after each paint of the figure, which writes the figure without it):
    Blender -b --factory-startup -P blender/emperor_wreath.py
Reads shared/assets/statues/painted/hadrian_seated.fbx (blender/paint_statues.py) and writes
shared/assets/statues/painted/hadrian_emperor.fbx, which ue/scripts/build_scene.py places in the imperial box.

The figure is 2 m high with its base, facing -Y; the head was measured on the painted mesh (2026-12-15): its crown
at z 1.98, the brow at about 1.78, the hairline at 1.87 over the forehead, the skull centred near (0.05, 0.445).
The wreath sits on the hair just above the hairline, rising a little towards the back of the head, as on the
portraits of emperors crowned with laurel. Its band is found by casting rays from outside the head inwards to the
hair, so it lies on the curls. Two rows of leaves on each side run from the tie at the back of the head to the
front, where they stop just short of each other over the forehead, as on the coins. The leaves carry the paint
attribute "Col" as gilding (linear RGB, coverage 1), so the statue material shows them as gold.
"""
import math
import os

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# the painted statues are in the library shared with the Pantheon (shared/assets/statues)
SRC = os.path.join(ROOT, "..", "shared", "assets", "statues", "painted", "hadrian_seated.fbx")
OUT = os.path.join(ROOT, "..", "shared", "assets", "statues", "painted", "hadrian_emperor.fbx")

CENTRE = Vector((0.05, 0.445))
Z_FRONT, Z_BACK = 1.875, 1.915     # the band's height over the forehead and at the back of the head
GOLD_SRGB = (0.80, 0.62, 0.24)
LEAF_LEN, LEAF_W, LEAF_T = 0.034, 0.012, 0.003
STEP = 0.019                       # along the band, between the leaves of one row
FRONT_GAP = 0.012                  # metres left bare over the forehead between the two sides
RAYS = 144


def lin(c):
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def load():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=SRC, colors_type="SRGB")
    ob = [o for o in bpy.context.scene.objects if o.type == "MESH"][0]
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return ob


def band(bvh):
    """The band round the head, from the back of the head (+Y) round to the forehead (-Y) and on round to the
    back again: points just off the hair with their outward directions, one per ray."""
    pts = []
    for k in range(RAYS):
        a = math.pi / 2 + 2 * math.pi * k / RAYS          # start at the back
        d = Vector((math.cos(a), math.sin(a), 0.0))
        front = max(0.0, -math.sin(a))                    # 1 at the forehead (-Y), 0 at the sides and back
        z = Z_BACK + (Z_FRONT - Z_BACK) * front
        o = Vector((CENTRE.x, CENTRE.y, z))
        hit = bvh.ray_cast(o + d * 0.4, -d, 0.4)
        if hit[0] is not None:
            pts.append((hit[0] + d * 0.004, d))
    return pts


def leaf(bm, base, along, out, tilt):
    """A pointed laurel leaf from base, its tip along `along`, turned about the outward direction by `tilt`."""
    rot = Matrix.Rotation(tilt, 3, out)
    a = (rot @ along).normalized()
    u = out.cross(a).normalized()
    rows, backs = [], []
    for s, w in ((0.0, 0.0), (0.25, 0.85), (0.55, 1.0), (0.8, 0.6), (1.0, 0.0)):
        c = base + a * (LEAF_LEN * s) + out * (0.004 * s)       # the tip stands off the hair a little
        rows.append([bm.verts.new(c - u * (LEAF_W / 2 * w)), bm.verts.new(c + out * (LEAF_T * 0.5)),
                     bm.verts.new(c + u * (LEAF_W / 2 * w))])
        backs.append(bm.verts.new(c - out * (LEAF_T * 0.6)))
    for i in range(len(rows) - 1):
        r0, r1 = rows[i], rows[i + 1]
        for f in ((r0[0], r1[0], r1[1], r0[1]), (r0[1], r1[1], r1[2], r0[2]),
                  (r0[2], r1[2], backs[i + 1], backs[i]), (backs[i], backs[i + 1], r1[0], r0[0])):
            try:
                bm.faces.new(f)
            except ValueError:
                pass                                            # the pointed ends share vertices


def main():
    ob = load()
    bm0 = bmesh.new()
    bm0.from_mesh(ob.data)
    bvh = BVHTree.FromBMesh(bm0)
    pts = band(bvh)
    print("WREATH band points:", len(pts), "of", RAYS)
    ring = [p for p, _ in pts] + [pts[0][0]]
    outs = [d for _, d in pts] + [pts[0][1]]
    # distance along the band from the back of the head, round by -X (his right) and back by +X
    dist = [0.0]
    for i in range(1, len(ring)):
        dist.append(dist[-1] + (ring[i] - ring[i - 1]).length)
    total = dist[-1]

    def at(s):
        """The point and outward direction at distance s along the band (0 and total: the back)."""
        s = min(max(s, 0.0), total)
        i = max(0, min(len(dist) - 2, int(np.searchsorted(dist, s)) - 1))
        f = (s - dist[i]) / max(dist[i + 1] - dist[i], 1e-9)
        return ring[i].lerp(ring[i + 1], f), outs[i].lerp(outs[i + 1], f).normalized()

    bm = bmesh.new()
    half = total / 2
    count = int((half - FRONT_GAP / 2) / STEP)
    for side in (1, -1):                  # from the back round each side to the forehead
        for k in range(count):
            s = (k + 0.6) * STEP
            if s > half - FRONT_GAP / 2 - LEAF_LEN * 0.6:
                break
            pos = s if side == 1 else total - s
            p, d = at(pos)
            p2, _ = at(pos + side * 0.004)
            along = (p2 - p).normalized()
            for lift, tilt in ((0.004, 0.42), (-0.004, -0.42)):
                leaf(bm, p + Vector((0.0, 0.0, lift)), along, d, tilt * side)
    # the band under the leaves: a thin stem, bare over the forehead
    for i in range(len(ring) - 1):
        mid = 0.5 * (dist[i] + dist[i + 1])
        if abs(mid - half) < FRONT_GAP / 2:
            continue
        p0, p1 = ring[i], ring[i + 1]
        v = p1 - p0
        if v.length < 1e-6:
            continue
        geom = bmesh.ops.create_cone(bm, cap_ends=False, segments=6, radius1=0.0022, radius2=0.0022, depth=v.length)
        rot = v.normalized().to_track_quat("Z", "Y").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) / 2) @ rot, verts=geom["verts"])
    wm = bpy.data.meshes.new("Wreath")
    bm.to_mesh(wm)
    bm.free()
    w = bpy.data.objects.new("Wreath", wm)
    bpy.context.scene.collection.objects.link(w)
    attr = wm.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    attr.data.foreach_set("color", np.tile(np.array([*lin(GOLD_SRGB), 1.0], np.float32), len(wm.vertices)).ravel())
    print("WREATH leaves: %d vertices, %d faces, band %.3f m round" % (len(wm.vertices), len(wm.polygons), total))

    bpy.ops.object.select_all(action="DESELECT")
    w.select_set(True)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.join()
    ob.data.color_attributes.active_color = ob.data.color_attributes["Col"]
    bpy.ops.export_scene.fbx(filepath=OUT, use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False,
                             colors_type="SRGB", prioritize_active_color=True)
    print("WREATH wrote", OUT)


main()

"""The near ghosts' meshes: each kind of spectator (crowd_figures.py) in the first frame of its loop, as
one smooth closed mesh, for the few figures close to the visitor where a card would look flat.

The capsules are laid as spheres and cones, joined by a voxel remesh, smoothed (so the joints melt as
the mist's smooth minimum does) and reduced. Unreal's yaw turns +X forward, so the figure's forward
(y in crowd_figures) goes to +X and its right to -Y: after the export's Y flip, Unreal's right (+Y).

    blender -b --factory-startup --python blender/crowd_meshes.py      assets/crowd/near/Ghost<kind>.fbx
"""
import os
import sys

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crowd_figures as F  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "crowd", "near")
VOXEL, FACES = 0.012, 6000


def blender(p):
    return Vector((p[1], -p[0], p[2]))


def figure(kind):
    bm = bmesh.new()
    for a, b, ra, rb in F.capsules(kind, 0):
        a, b = blender(a), blender(b)
        for p, r in ((a, ra), (b, rb)):
            g = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=10, radius=r)
            bmesh.ops.translate(bm, verts=g["verts"], vec=p)
        d = b - a
        if d.length > 1e-3:
            g = bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=ra, radius2=rb, depth=d.length)
            rot = Vector((0, 0, 1)).rotation_difference(d.normalized()).to_matrix().to_4x4()
            bmesh.ops.transform(bm, matrix=rot, verts=g["verts"])
            bmesh.ops.translate(bm, verts=g["verts"], vec=(a + b) / 2)
    mesh = bpy.data.meshes.new("Ghost%d" % kind)
    bm.to_mesh(mesh)
    bm.free()
    o = bpy.data.objects.new("Ghost%d" % kind, mesh)
    bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.objects.active = o
    o.select_set(True)
    m = o.modifiers.new("remesh", "REMESH")
    m.mode, m.voxel_size = "VOXEL", VOXEL
    s = o.modifiers.new("smooth", "SMOOTH")
    s.factor, s.iterations = 0.6, 12
    d = o.modifiers.new("reduce", "DECIMATE")
    bpy.ops.object.modifier_apply(modifier="remesh")
    bpy.ops.object.modifier_apply(modifier="smooth")
    d.ratio = min(1.0, FACES / max(len(o.data.polygons), 1))
    bpy.ops.object.modifier_apply(modifier="reduce")
    bpy.ops.object.shade_smooth()
    return o


def main():
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for kind in range(F.KINDS):
        o = figure(kind)
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        path = os.path.join(OUT, "Ghost%d.fbx" % kind)
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                                 add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE")
        print("Ghost%d: %d faces, height %.2f" % (kind, len(o.data.polygons), max(v.co.z for v in o.data.vertices)))
        bpy.data.objects.remove(o)


main()

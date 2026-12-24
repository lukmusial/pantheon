"""The baked wedge (flip_bake.py) exported again with a Decimate modifier:

    blender -b --factory-startup --python blender/fountain/abc_export.py -- <bake folder> <ratio> <first> <last> <name>.abc

<bake folder> holds flip_bake.py's falls_wedge.blend and its cache; the Alembic is written there. The shipped falls: ratio
0.07 (300,000 to 21,000 triangles a frame), frames 46 to 135 (tools/fountain_falls.sh).
"""
import bpy, sys, os
a = sys.argv[sys.argv.index("--") + 1:]; D, R, A, B, N = a[0], float(a[1]), int(a[2]), int(a[3]), a[4]
bpy.ops.wm.open_mainfile(filepath=os.path.join(D, "falls_wedge.blend"))
dom = bpy.data.objects["Falls"]
sc = bpy.context.scene; sc.frame_set(90)
dg = bpy.context.evaluated_depsgraph_get(); n0 = len(dom.evaluated_get(dg).data.polygons)
if R < 1.0:
    m = dom.modifiers.new("Dec", "DECIMATE"); m.ratio = R
sc.frame_set(91); dg = bpy.context.evaluated_depsgraph_get(); n1 = len(dom.evaluated_get(dg).data.polygons)
print("POLYS", n0, n1)
for o in sc.objects: o.select_set(o == dom)
bpy.context.view_layer.objects.active = dom
bpy.ops.wm.alembic_export(filepath=os.path.join(D, N), start=A, end=B, selected=True, uvs=False, normals=True,
                          face_sets=False, export_hair=False, export_particles=False, triangulate=True)
print("DONE")

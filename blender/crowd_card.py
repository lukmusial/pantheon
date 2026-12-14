"""The spectator's card: an upright quad 1.3 x 1.5 m, feet at the origin. blender -b --python blender/crowd_card.py"""
import os
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
m = bpy.data.meshes.new("CrowdCard")
m.from_pydata([(-.65, 0, 0), (.65, 0, 0), (.65, 0, 1.5), (-.65, 0, 1.5)], [], [(0, 1, 2, 3)])
uv = m.uv_layers.new(name="UVMap")
for i, c in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
    uv.data[i].uv = c
o = bpy.data.objects.new("CrowdCard", m)
bpy.context.scene.collection.objects.link(o)
o.select_set(True)
bpy.context.view_layer.objects.active = o
bpy.ops.export_scene.fbx(filepath=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "crowd", "CrowdCard.fbx"),
                         use_selection=True, apply_scale_options="FBX_SCALE_UNITS", add_leaf_bones=False, bake_anim=False)

"""The gladiators' body for the real, lit look: assets/gladiators/Gladiator_FullBody.fbx (the MetaHuman body and head
merged into one skeletal mesh, one material) split into material slots and written as assets/gladiators/SK_Gladiator.fbx.

    blender -b --factory-startup -P blender/gladiator_kit/body.py

The merged mesh holds, as separate connected parts: the body (its UVs in the second tile, u 1..2), the head (u 0..1),
the teeth, the two eyeballs, the caruncles, the lashes, and the thin wet shells MetaHuman draws over eye and teeth.
Here:
- slots Skin_Head, Skin_Body, Teeth, EyeLeft, EyeRight, Eyelashes, Cartilage (the names ue/scripts/emperor.py uses
  for Hadrian); the wet shells over the eyes and the saliva are left out (translucent, for a close portrait);
- the body's UVs are moved into 0..1 (it has a slot and a texture of its own now);
- head and body are welded along the neck, so the shading runs across the join;
- skeleton, skinning and the reference pose are unchanged: the kit (bl_kit_more.py) still fits, and
  AGhostGladiator poses it as before.
It also writes, for tools/gladiator_textures.py, what each texel of the two skins is on the body:
renders/glad_kit/maps/{head,body}.npz with pos (metres, Blender axes: left +X, front -Y, up +Z) and nrm.
"""
import bpy, bmesh, os, sys
import numpy as np
from mathutils import Vector, Matrix

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = os.path.join(ROOT, "assets", "gladiators", "Gladiator_FullBody.fbx")
DST = os.path.join(ROOT, "assets", "gladiators", "SK_Gladiator.fbx")
MAPS = os.path.join(ROOT, "renders", "glad_kit", "maps")
os.makedirs(MAPS, exist_ok=True)
SIZE = 2048
SLOTS = ["Skin_Head", "Skin_Body", "Teeth", "EyeLeft", "EyeRight", "Eyelashes", "Cartilage"]
COLOURS = {"Skin_Head": (0.8, 0.6, 0.5), "Skin_Body": (0.7, 0.5, 0.4), "Teeth": (1, 1, 0.9), "EyeLeft": (0.2, 0.4, 1), "EyeRight": (0.2, 1, 0.4),
           "Eyelashes": (0.05, 0.05, 0.05), "Cartilage": (1, 0.2, 0.6)}

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=SRC, use_custom_normals=False, ignore_leaf_bones=False, automatic_bone_orientation=False)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("LOD0"))
for o in list(bpy.data.objects):
    if o.type == "MESH" and o is not body:
        bpy.data.objects.remove(o)
# The file's own centimetres are kept (armature and mesh data as they came, the 0.01 of the FBX's scene empties
# dropped, the scene's unit set to a centimetre): the bones then reach Unreal with scale 1 and lengths in cm, as in
# the mesh this replaces. (Brought to metres and exported, the root bone carries a scale of 100 and every bone under
# it a length in metres, which AGhostGladiator's solver cannot use.)
U = 0.01                                         # metres per unit of the data
arm.parent = None
arm.matrix_world = Matrix.Identity(4)
for o in list(bpy.data.objects):
    if o.type == "EMPTY":
        bpy.data.objects.remove(o)
body.matrix_world = Matrix.Identity(4)
bpy.context.scene.unit_settings.scale_length = U
arm.name = "root"
body.name = "Gladiator"
me = body.data
me.materials.clear()
for n in SLOTS:
    m = bpy.data.materials.new(n)
    m.diffuse_color = COLOURS[n] + (1.0,)
    me.materials.append(m)

bm = bmesh.new()
bm.from_mesh(me)
bm.verts.ensure_lookup_table()
uv = bm.loops.layers.uv[0]
# connected parts
comp = {}
parts = []
for v in bm.verts:
    if v in comp:
        continue
    stack, vs = [v], [v]
    comp[v] = len(parts)
    while stack:
        a = stack.pop()
        for e in a.link_edges:
            b = e.other_vert(a)
            if b not in comp:
                comp[b] = len(parts)
                stack.append(b)
                vs.append(b)
    parts.append(vs)


def describe(vs):
    cs = [v.co * U for v in vs]
    lo = Vector([min(c[i] for c in cs) for i in range(3)])
    hi = Vector([max(c[i] for c in cs) for i in range(3)])
    us = [l[uv].uv for v in vs for l in v.link_loops]
    return lo, hi, (min(u.x for u in us), max(u.x for u in us), min(u.y for u in us), max(u.y for u in us))


order = sorted(range(len(parts)), key=lambda i: -len(parts[i]))
slot_of, drop = {}, []
eye_z = None
for rank, i in enumerate(order):
    vs = parts[i]
    lo, hi, ub = describe(vs)
    n = len(vs)
    cx = (lo.x + hi.x) / 2
    if rank == 0:
        s = "Skin_Body"
    elif rank == 1:
        s = "Skin_Head"
    elif n > 2000:
        s = "Teeth"
    elif 300 < n < 500:                                  # the eyeballs
        s = "EyeLeft" if cx > 0 else "EyeRight"
        eye_z = (lo.z + hi.z) / 2
    elif n > 100 and abs(cx) < 0.01:                     # across the mouth: saliva
        s = None
    elif n > 100 and (ub[1] - ub[0]) > 0.9 and (ub[3] - ub[2]) > 0.9:   # the occlusion shell over each eye
        s = None
    elif n > 100:                                        # caruncle and the lid's wet edge
        s = "Cartilage"
    else:
        s = "Eyelashes"
    print("PART rank %d verts %d -> %s  x %.3f..%.3f z %.3f..%.3f uv %.2f..%.2f %.2f..%.2f" % (rank, n, s, lo.x, hi.x, lo.z, hi.z, *ub))
    if s is None:
        drop += vs
    else:
        for v in vs:
            slot_of[v] = SLOTS.index(s)
for f in bm.faces:
    v0 = f.verts[0]
    if v0 in slot_of:
        f.material_index = slot_of[v0]
        f.smooth = True
        if slot_of[v0] == 1:                             # the body's tile
            for l in f.loops:
                l[uv].uv.x -= 1.0
bmesh.ops.delete(bm, geom=drop, context="VERTS")
# weld head and body along the neck: the two open edges there
border = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges) and 1.36 < v.co.z * U < 1.45 and slot_of.get(v) in (0, 1)]
before = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=border, dist=0.0004 / U)
print("NECK border verts %d, welded %d" % (len(border), before - len(bm.verts)))
left = [v for v in bm.verts if v.is_valid and any(e.is_boundary for e in v.link_edges) and 1.36 < v.co.z * U < 1.45]
print("NECK open verts left %d" % len(left))
bm.to_mesh(me)
me.update()
print("SLOT faces", {SLOTS[i]: sum(1 for f in bm.faces if f.material_index == i) for i in range(len(SLOTS))})

# ---------------------------------------------------------------- what each texel is on the body
def raster(slot):
    pos = np.zeros((SIZE, SIZE, 3), np.float32)
    nrm = np.zeros((SIZE, SIZE, 3), np.float32)
    got = np.zeros((SIZE, SIZE), bool)
    bm.normal_update()
    tris = bm.calc_loop_triangles()
    for tri in tris:
        if tri[0].face.material_index != slot:
            continue
        p = np.array([l.vert.co for l in tri], np.float32) * U
        nn = np.array([l.vert.normal for l in tri], np.float32)
        t = np.array([(l[uv].uv.x * SIZE, (1.0 - l[uv].uv.y) * SIZE) for l in tri], np.float32)     # image rows from the top: Unreal's v
        x0, x1 = int(max(np.floor(t[:, 0].min()) - 1, 0)), int(min(np.ceil(t[:, 0].max()) + 1, SIZE - 1))
        y0, y1 = int(max(np.floor(t[:, 1].min()) - 1, 0)), int(min(np.ceil(t[:, 1].max()) + 1, SIZE - 1))
        if x1 < x0 or y1 < y0:
            continue
        xs, ys = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        d = (t[1, 1] - t[2, 1]) * (t[0, 0] - t[2, 0]) + (t[2, 0] - t[1, 0]) * (t[0, 1] - t[2, 1])
        if abs(d) < 1e-9:
            continue
        a = ((t[1, 1] - t[2, 1]) * (xs - t[2, 0]) + (t[2, 0] - t[1, 0]) * (ys - t[2, 1])) / d
        b = ((t[2, 1] - t[0, 1]) * (xs - t[2, 0]) + (t[0, 0] - t[2, 0]) * (ys - t[2, 1])) / d
        c = 1 - a - b
        e = -0.6 / max(abs(d) ** 0.5, 1.0)                                # a little over the edge: no gaps along seams
        m = (a >= e) & (b >= e) & (c >= e)
        if not m.any():
            continue
        w = np.stack([a[m], b[m], c[m]], 1)
        iy, ix = (ys[m] - 0.5).astype(int), (xs[m] - 0.5).astype(int)
        pos[iy, ix] = w @ p
        nrm[iy, ix] = w @ nn
        got[iy, ix] = True
    return pos, nrm, got


for name, slot in (("head", 0), ("body", 1)):
    pos, nrm, got = raster(slot)
    np.savez_compressed(os.path.join(MAPS, name + ".npz"), pos=pos, nrm=nrm, got=got)
    print("MAP %s: %.1f%% of the texture used" % (name, 100.0 * got.mean()))
bm.free()

J = {b.name: (arm.matrix_world @ b.head_local) * U for b in arm.data.bones}
print("BONES head %s neck_01 %s pelvis %s" % (tuple(J["head"]), tuple(J["neck_01"]), tuple(J["pelvis"])))

bpy.ops.object.select_all(action="DESELECT")
arm.select_set(True)
body.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.export_scene.fbx(filepath=DST, use_selection=True, object_types={"ARMATURE", "MESH"}, add_leaf_bones=False, bake_anim=False,
                         mesh_smooth_type="FACE", use_armature_deform_only=False, apply_scale_options="FBX_SCALE_NONE")
print("EXPORTED", DST)

if "prev" in sys.argv:
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.display.shading.light = "STUDIO"
    scn.display.shading.color_type = "MATERIAL"
    scn.render.resolution_x, scn.render.resolution_y = 900, 700
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scn.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    scn.camera = cam
    for name, loc, rot, scale in (("face", (0, -2, 1.60), (1.5708, 0, 0), 0.30), ("eye", (0.033, -2, 1.622), (1.5708, 0, 0), 0.06),
                                  ("neck", (1.2, -1.6, 1.45), (1.5708, 0, 0.6435), 0.5)):
        cam.location, cam.rotation_euler, cam.data.ortho_scale = Vector(loc) / U, rot, scale / U
        cam.data.clip_end = 10.0 / U
        scn.render.filepath = os.path.join(ROOT, "renders", "glad_kit", "body_%s.png" % name)
        bpy.ops.render.render(write_still=True)

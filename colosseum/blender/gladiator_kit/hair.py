"""The bare-headed fighter's hair as strands: cropped hair on the scalp, brows, and a few days' beard, grown on the
head of assets/gladiators/SK_Gladiator.fbx where the masks of tools/gladiator_textures.py say (T_Glad_Head_M: red
the scalp's hair, green the beard) and where the face's own texture has its brows.

    blender -b --factory-startup -P blender/gladiator_kit/hair.py

Writes assets/gladiators/Glad_Hair.abc (hair and beard) and Glad_Brows.abc, in the body's mesh space (metres here,
centimetres in the file), for ue/scripts/gladiator_look.py to import as grooms. The head has no moving face, so in
Unreal the grooms ride on the head bone as the helmets do (AGhostGladiator), with no binding to the skin.
"""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SRC = os.path.join(ROOT, "assets", "gladiators", "SK_Gladiator.fbx")
TEX = os.path.join(ROOT, "assets", "gladiators", "textures")
OUT = os.path.join(ROOT, "assets", "gladiators")
rng = np.random.default_rng(5)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=SRC, use_custom_normals=False)
body = next(o for o in bpy.data.objects if o.type == "MESH")
M = body.matrix_world
me = body.data
slot = next(i for i, m in enumerate(me.materials) if m and m.name.startswith("Skin_Head"))
bm = bmesh.new()
bm.from_mesh(me)
bm.normal_update()
uvl = bm.loops.layers.uv[0]
tris = [t for t in bm.calc_loop_triangles() if t[0].face.material_index == slot]
P = np.array([[M @ l.vert.co for l in t] for t in tris], np.float64)                    # (n, 3, 3)
N = np.array([[(M.to_3x3() @ l.vert.normal).normalized() for l in t] for t in tris], np.float64)
UV = np.array([[l[uvl].uv for l in t] for t in tris], np.float64)
area = 0.5 * np.linalg.norm(np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]), axis=1)
print("HEAD triangles", len(tris), "area m2 %.4f" % area.sum())


def image(name):
    im = bpy.data.images.load(os.path.join(TEX, name))
    a = np.array(im.pixels[:], np.float32).reshape(im.size[1], im.size[0], im.channels)
    return a[::-1]                                                                      # rows from the top: Unreal's v


def sample(img, uv):
    h, w = img.shape[:2]
    x = np.clip((uv[:, 0] * w).astype(int), 0, w - 1)
    y = np.clip(((1.0 - uv[:, 1]) * h).astype(int), 0, h - 1)                              # Blender's v is up
    return img[y, x]


mask = image("T_Glad_Head_M.png")
face = image("T_Glad_Head_BC.png")


def roots(n, weight):
    """n candidate points spread evenly over the head's skin; kept with the probability weight(uv, pos) gives."""
    t = rng.choice(len(tris), n, p=area / area.sum())
    a, b = rng.random(n), rng.random(n)
    flip = a + b > 1
    a[flip], b[flip] = 1 - a[flip], 1 - b[flip]
    w = np.stack([1 - a - b, a, b], 1)[..., None]
    pos, nrm, uv = (P[t] * w).sum(1), (N[t] * w).sum(1), (UV[t] * w).sum(1)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    keep = rng.random(n) < weight(uv, pos)
    return pos[keep], nrm[keep], uv[keep]


def strands(pos, nrm, comb, length, lift, npts=4, wave=0.0006):
    """Each strand leaves the skin at 'lift' (1: straight out) and lies over towards comb (a direction per root,
    taken along the skin), a little out of true."""
    c = comb - nrm * (comb * nrm).sum(1, keepdims=True)
    c /= np.maximum(np.linalg.norm(c, axis=1, keepdims=True), 1e-9)
    d = nrm * lift + c * (1 - lift)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    out = []
    for k in range(npts):
        u = k / (npts - 1)
        bend = c * (0.35 * u * u) - nrm * (0.10 * u * u)                                # it curves over as it grows
        out.append(pos + (d + bend) * (length * u)[:, None] + rng.normal(0, wave, pos.shape) * u)
    return np.stack(out, 1)


# cropped hair: about 9 mm, combed forward over the brow and down at the sides and nape (the fringe of the time)
p, n, uv = roots(260000, lambda uv, pos: sample(mask, uv)[:, 0] * 0.9)
back = np.clip((p[:, 1:2] + 0.035) / 0.07, 0, 1)                                       # 0 over the brow, 1 behind the ears
fwd = np.array([[0.0, -0.8, -0.6]]) * (1 - back) + np.array([[0.0, 0.25, -1.0]]) * back
hair = strands(p, n, fwd + rng.normal(0, 0.25, p.shape), rng.uniform(0.006, 0.011, len(p)), 0.45)
# beard: three or four days, 2-3 mm, straight out and a little down
p, n, uv = roots(160000, lambda uv, pos: sample(mask, uv)[:, 1] * 0.55)
beard = strands(p, n, np.array([[0.0, -0.2, -1.0]]) + rng.normal(0, 0.3, p.shape), rng.uniform(0.0018, 0.0034, len(p)), 0.7, wave=0.0003)
# brows: where the face's texture has them (dark, in the brows' part of the layout); lying outwards and a little up
def brow_w(uv, pos):
    c = sample(face, uv)[:, :3]
    lum = c.mean(1)
    box = (uv[:, 0] > 0.30) & (uv[:, 0] < 0.70) & (1 - uv[:, 1] > 0.265) & (1 - uv[:, 1] < 0.345) & (np.abs(uv[:, 0] - 0.5) > 0.028)
    return box * np.clip((0.40 - lum) / 0.16, 0, 1) * 0.5
p, n, uv = roots(900000, brow_w)
out = np.stack([np.sign(p[:, 0]), np.zeros(len(p)), 0.22 + 0.5 * np.clip(1 - np.abs(p[:, 0]) / 0.03, 0, 1)], 1)
brows = strands(p, n, out + rng.normal(0, 0.12, p.shape), rng.uniform(0.005, 0.008, len(p)), 0.18, wave=0.0002)
print("STRANDS hair %d beard %d brows %d" % (len(hair), len(beard), len(brows)))
print("BROWS box x %.3f..%.3f z %.3f..%.3f" % (p[:, 0].min(), p[:, 0].max(), p[:, 2].min(), p[:, 2].max()) if len(p) else "BROWS none")


def curves(name, S, r0, r1):
    n, m, _ = S.shape
    cv = bpy.data.hair_curves.new(name)
    cv.add_curves([m] * n)
    cv.position_data.foreach_set("vector", S.reshape(-1).astype(np.float32))
    if "radius" not in cv.attributes:
        cv.attributes.new("radius", "FLOAT", "POINT")
    cv.attributes["radius"].data.foreach_set("value", np.tile(np.linspace(r0, r1, m), n).astype(np.float32))
    ob = bpy.data.objects.new(name, cv)
    bpy.context.scene.collection.objects.link(ob)
    return ob


for name, S, r0, r1 in (("Glad_Hair", np.concatenate([hair, beard]), 0.00010, 0.00005), ("Glad_Brows", brows, 0.00008, 0.00004)):
    ob = curves(name, S, r0, r1)
    bpy.ops.object.select_all(action="DESELECT")
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.wm.alembic_export(filepath=os.path.join(OUT, name + ".abc"), start=1, end=1, selected=True, global_scale=100.0, uvs=False, normals=False)
    print("WROTE", name, S.shape)

if "prev" in sys.argv:
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.display.shading.light = "STUDIO"
    scn.display.shading.color_type = "SINGLE"
    scn.render.resolution_x, scn.render.resolution_y = 700, 700
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scn.collection.objects.link(cam)
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 0.34
    scn.camera = cam
    for nm, loc, rot in (("front", (0, -2, 1.62), (1.5708, 0, 0)), ("side", (2, 0, 1.62), (1.5708, 0, 1.5708)), ("back", (0, 2, 1.62), (1.5708, 0, 3.14159))):
        cam.location, cam.rotation_euler = loc, rot
        scn.render.filepath = os.path.join(ROOT, "renders", "glad_kit", "hair_%s.png" % nm)
        bpy.ops.render.render(write_still=True)

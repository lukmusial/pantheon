"""Statues for the arches: one budget, one height, and who stands where.

    blender -b --factory-startup --python-exit-code 1 --python blender/process_statues.py -- [key ...] [--slots]
    ... -- --raw [key ...]                       (new scans: before blender/paint_statues.py)

Reads reference/statues.json (file, licence, kind, turn of each figure). Writes assets/statues/arches/<key>.fbx,
on a pedestal standing on z = 0, facing -Y, with the paint as vertex colour "Col" (RGB paint, A coverage),
a check picture beside it, and with --slots reference/statue_slots.json: the figure for each of the 156 arches.
"""

import json
import math
import os
import random
import sys

import bpy
import numpy as np
from mathutils import Matrix

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
LIST = os.path.join(ROOT, "reference", "statues.json")
OUT = os.path.join(ROOT, "assets", "statues", "arches")
FIGURE, SEATED, PEDESTAL = 3.70, 3.10, 0.55      # metres: figure with its own base, seated figure, our pedestal (estimates)
MAX_TRIS, RAW_TRIS = 150_000, 700_000
MAX_WIDTH = 3.3                                  # of the 4.20 m opening
APART = 8                                        # bays between two copies of a figure, in either storey


def points(obj):
    co = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ext = os.path.splitext(path)[1].lower()
    run = {".glb": bpy.ops.import_scene.gltf, ".stl": bpy.ops.wm.stl_import, ".obj": bpy.ops.wm.obj_import, ".fbx": bpy.ops.import_scene.fbx}[ext]
    run(filepath=path)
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
    obj.rotation_mode = "XYZ"
    return obj


def pedestal(obj):
    """A stepped block that fits the figure's own base; the figure is lifted onto it."""
    co = points(obj)
    foot = co[co[:, 2] < .03]
    (x0, y0), (x1, y1) = foot.min(0)[:2], foot.max(0)[:2]
    verts, faces = [], []
    for out, z in ((.16, 0), (.16, .12), (.06, .12), (.06, PEDESTAL - .12), (.14, PEDESTAL - .12), (.14, PEDESTAL)):
        n = len(verts)
        verts += [(x0 - out, y0 - out, z), (x1 + out, y0 - out, z), (x1 + out, y1 + out, z), (x0 - out, y1 + out, z)]
        if n:
            faces += [(n - 4 + i, n - 4 + (i + 1) % 4, n + (i + 1) % 4, n + i) for i in range(4)]
    faces += [(3, 2, 1, 0), tuple(len(verts) - 4 + i for i in range(4))]
    obj.data.transform(Matrix.Translation((0, 0, PEDESTAL - .01)))
    me = bpy.data.meshes.new("Pedestal")
    me.from_pydata(verts, [], faces)
    kind = obj.data.color_attributes["Col"]
    c = me.color_attributes.new("Col", kind.data_type, kind.domain)
    c.data.foreach_set("color", np.zeros(len(c.data) * 4, dtype=np.float32))
    block = bpy.data.objects.new("Pedestal", me)
    bpy.context.scene.collection.objects.link(block)
    bpy.ops.object.select_all(action="DESELECT")
    block.select_set(True)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.join()


def upright(obj, cfg):
    """Turned to face -Y, the museum's pedestal cut off."""
    me = obj.data
    for axis, a in zip("XYZ", cfg.get("turn", [0, 0, 0])):       # degrees about X, then Y, then Z
        if a:
            me.transform(Matrix.Rotation(math.radians(a), 4, axis))
    if "floor" in cfg:                           # museum pedestal: cut off below this fraction of the height
        co = points(obj)
        lo, hi = co[:, 2].min(), co[:, 2].max()
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.mesh.bisect(plane_co=(0, 0, lo + cfg["floor"] * (hi - lo)), plane_no=(0, 0, 1), clear_inner=True, use_fill=True)
        bpy.ops.object.mode_set(mode="OBJECT")


def settle(obj, height, width=1e9):
    """Scaled, the foot's middle over the origin."""
    co = points(obj)
    lo, hi = co.min(0), co.max(0)
    scale = min(height / (hi[2] - lo[2]), width / (hi[0] - lo[0]))
    foot = co[co[:, 2] < lo[2] + .04 * (hi[2] - lo[2])]
    mid = (foot.min(0) + foot.max(0)) / 2
    obj.data.transform(Matrix.Scale(scale, 4) @ Matrix.Translation((-mid[0], -mid[1], -lo[2])))


def reduce(obj, most):
    bpy.ops.object.mode_set(mode="EDIT")         # scans are often loose triangles
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.remove_doubles(threshold=.0004)
    bpy.ops.mesh.quads_convert_to_tris()
    bpy.ops.object.mode_set(mode="OBJECT")
    tris = len(obj.data.polygons)
    if tris > most:
        mod = obj.modifiers.new("Cut", "DECIMATE")
        mod.ratio = most / tris
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return tris


def drop_scraps(obj):
    """Loose bits that float round a scan: pieces under 0.2 % of the triangles."""
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="LOOSE")
    bpy.ops.object.mode_set(mode="OBJECT")
    pieces = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    total = sum(len(o.data.polygons) for o in pieces)
    keep = [o for o in pieces if len(o.data.polygons) > .002 * total]
    for o in pieces:
        if o not in keep:
            bpy.data.objects.remove(o)
    bpy.ops.object.select_all(action="DESELECT")
    for o in keep:
        o.select_set(True)
    bpy.context.view_layer.objects.active = keep[0]
    if len(keep) > 1:
        bpy.ops.object.join()
    return bpy.context.view_layer.objects.active, len(pieces) - len(keep)


def raw(key, cfg):
    """A new scan made ready for painting: shared/assets/statues/processed/<key>.fbx, two metres tall."""
    obj = load(os.path.join(ROOT, cfg["raw"]))
    settle(obj, 2.0)
    before = reduce(obj, RAW_TRIS)
    obj, scraps = drop_scraps(obj)
    upright(obj, cfg)
    settle(obj, 2.0)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(60))
    folder = os.path.join(ROOT, "..", "shared", "assets", "statues", "processed")   # the library shared with the Pantheon
    os.makedirs(folder, exist_ok=True)
    obj.name = obj.data.name = key
    bpy.ops.export_scene.fbx(filepath=os.path.join(folder, key + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", add_leaf_bones=False, bake_anim=False)
    n = len(obj.data.polygons)
    obj.data.transform(Matrix.Scale(1.9, 4))
    for name in [a.name for a in obj.data.color_attributes]:
        obj.data.color_attributes.remove(obj.data.color_attributes[name])
    obj.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    picture(obj, np.zeros((len(obj.data.vertices), 4), dtype=np.float32), os.path.join(folder, key + ".png"))
    print("RAW", json.dumps(dict(key=key, triangles_in=before, triangles=n, scraps=scraps)))


def process(key, cfg):
    obj = load(os.path.join(ROOT, cfg["file"]))
    settle(obj, (SEATED if cfg.get("seated") else FIGURE) * cfg.get("size", 1.0), MAX_WIDTH)
    tris = reduce(obj, MAX_TRIS)
    me = obj.data
    if "Col" not in me.color_attributes:         # bare stone
        c = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        c.data.foreach_set("color", np.zeros(len(me.vertices) * 4, dtype=np.float32))
    for name in [a.name for a in me.color_attributes if a.name != "Col"]:
        me.color_attributes.remove(me.color_attributes[name])
    me.color_attributes.active_color = me.color_attributes["Col"]
    pedestal(obj)
    bpy.ops.mesh.customdata_custom_splitnormals_clear()          # the importer's normals would stay otherwise
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(60))
    obj.name = me.name = "Arch_" + key
    co = points(obj)
    lo, hi = co.min(0), co.max(0)
    col = me.color_attributes["Col"]
    paint = np.empty(len(col.data) * 4, dtype=np.float32)
    col.data.foreach_get("color", paint)
    paint = paint.reshape(-1, 4)
    os.makedirs(OUT, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, key + ".fbx"), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             mesh_smooth_type="FACE", colors_type="SRGB", prioritize_active_color=True, add_leaf_bones=False, bake_anim=False)
    info = dict(key=key, triangles_in=tris, triangles=len(me.polygons), size=[round(float(v), 2) for v in hi - lo],
                painted=round(float((paint[:, 3] > .1).mean()), 2))
    picture(obj, paint, os.path.join(OUT, key + ".png"))
    print("STATUE", json.dumps(info))


def picture(obj, paint, path):
    """Front, side and back beside each other, with the paint over pale stone."""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    sh = sc.display.shading
    sh.light, sh.color_type, sh.show_cavity = "STUDIO", "VERTEX", True
    shown = np.ones_like(paint)
    shown[:, :3] = paint[:, :3] * paint[:, 3:] + .75 * (1 - paint[:, 3:])
    obj.data.color_attributes["Col"].data.foreach_set("color", shown.ravel())
    for i, a in enumerate((90, 180)):
        o = obj.copy()
        sc.collection.objects.link(o)
        o.rotation_euler.z, o.location.x = math.radians(a), 2.9 * (i + 1)
    cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam"))
    sc.collection.objects.link(cam)
    cam.data.type, cam.data.ortho_scale = "ORTHO", 9.0
    cam.location, cam.rotation_euler = (2.9, -30, 1.95), (math.radians(90), 0, 0)
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = 900, 440
    sc.render.filepath = path
    bpy.ops.render.render(write_still=True)


def slots(statues):
    """A figure for each arch. Copies stay APART bays from each other, counting both storeys; all are used about equally."""
    manifest = json.load(open(os.path.join(ROOT, "assets", "architecture", "fbx", "past", "manifest.json")))
    places = sorted(manifest["statue_slots"], key=lambda s: (s["bay"], s["storey"]))
    rng = random.Random(156)
    for attempt in range(500):
        used, where, out = {k: 0 for k in statues}, {k: [] for k in statues}, []
        for s in places:
            free = [k for k in statues if all(min((s["bay"] - b) % 80, (b - s["bay"]) % 80) >= APART for b in where[k])]
            if not free:
                break
            k = min(free, key=lambda k: (used[k] / statues[k].get("share", 1.0), rng.random()))
            used[k] += 1
            where[k].append(s["bay"])
            out.append(dict(s, statue=k))
        else:
            break
    else:
        raise SystemExit("no arrangement keeps copies %d bays apart: more figures needed" % APART)
    json.dump(out, open(os.path.join(ROOT, "reference", "statue_slots.json"), "w"), indent=0)
    print("SLOTS", len(out), "figures", len(statues), "each", min(used.values()), "to", max(used.values()), "attempt", attempt + 1)


def main():
    args = sys.argv[sys.argv.index("--") + 1:]
    statues = json.load(open(LIST))["statues"]
    keys = [a for a in args if not a.startswith("--")] or ([] if "--slots" in args else list(statues))
    for key in keys:
        if "--raw" not in args:
            process(key, statues[key])
        elif "raw" in statues[key]:
            raw(key, statues[key])
    if "--slots" in args:
        slots(statues)


main()

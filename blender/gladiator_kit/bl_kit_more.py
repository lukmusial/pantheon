"""The gladiators' kit: retiarius, secutor, hoplomachus and provocator, and the smooth remakes ("...2") of the murmillo
and thraex kit, modelled round the MetaHuman body in its reference pose (headless Blender). Run:

    blender -b --factory-startup -P blender/gladiator_kit/bl_kit_more.py  [-- prev] [-- pieces]

It writes assets/gladiators/kit/SM_<Name>.fbx (35 pieces). "prev" also renders the contact sheet of each type's kit
into renders/glad_kit/ (coloured by material slot).

Each piece carries (for the real, lit look: ue/scripts/gladiator_look.py, AGhostGladiator::SetLook):
- material slots named after what a part is made of (MATERIALS below): Bronze, Iron, Wood, Grip, Leather, Quilt,
  Linen, Belt, ShieldFace, Feather, Horsehair, Rope, NetMesh, Lead. A slot name is all Unreal needs to pick a material.
- UV set 0 in metres (tiling detail: weave, grain, hammer marks): a box projection by default, round the limb for
  the padded pieces and the belt, along the cord for ropes and straps.
- UV set 1, 0..1, the "design" space of the parts that carry a pattern: the shield's face (u across, v up, as seen
  from the front), a helmet (u round the head with the face at 0.5, v from the lower edge to the crown), a greave
  (u round the shin with the front at 0.5, v from its top to its lower edge), the belt (u round the waist),
  the galerus and the breastplate (across and up). Other parts have (0, 0).
- vertex colours: R ambient occlusion (dark in recesses), G convexity (0.5 flat, 1 on raised edges and ridges,
  0 in creases), B how much sand dust the place collects (low on the leg, the shield's lower edge), A 1.

Conventions follow ../scripts/bl_kit.py (the murmillo and thraex kit):
- Blender world metres, as the body's FBX comes in: the body's left +X, forward -Y, up +Z. Unreal mesh space is
  (x, -y, z) * 100 and the FBX round trip maps it back.
- Pieces worn on the body (helmets, manicae, galerus, belt, breastplate, the folded net... see README) are modelled
  in mesh space round the reference pose, object origin at the mesh origin, and attached with
  AGhostGladiator::AddKit(mesh, bone): offset RefCS[bone].Inverse().
- Weapons are modelled in their own frame, the (main) grip at the origin, the business end +X (Unreal +X), the flat
  of a blade's edge along Blender -Y (Unreal +Y), +Z up: SetWeapon puts the origin at the right fist with X along the
  figure's blade direction.
- Shields: the middle of the face at the origin, face +X, top +Z (SetShield).
- One FBX per piece, SM_<Name>.fbx, exported as bl_kit.py exports them (selection only, mesh, smoothing FACE,
  no leaf bones). Unlike bl_kit.py, faces are smooth with hard edges split by angle, so the normals survive any
  importer.

Shapes and sizes: /Users/lukasz/dev/colosseum/reference/fighting.md and the sources in README.md.
Helpers tube(), ellipsoid(), blade(), conform(), around_bone(), bands() are copied from bl_kit.py (which must not be
imported: it runs on import)."""
import bpy, bmesh, math, json, os, sys
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
BODY_FBX = os.path.join(ROOT, "assets", "gladiators", "Gladiator_FullBody.fbx")
OUT = os.path.join(ROOT, "assets", "gladiators", "kit")
K = os.path.join(ROOT, "renders", "glad_kit")
PREV = K + "/prev"
LOGS = K + "/logs"
for d in (OUT, PREV, LOGS):
    os.makedirs(d, exist_ok=True)
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=BODY_FBX)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
body = next(o for o in bpy.data.objects if o.type == "MESH" and o.name.endswith("LOD0"))
for o in list(bpy.data.objects):
    if o.type == "MESH" and o is not body:
        bpy.data.objects.remove(o)
J = {b.name: arm.matrix_world @ b.head_local for b in arm.data.bones}
BW = body.matrix_world
VERTS = [BW @ v.co for v in body.data.vertices]
NORMS = [(BW.to_3x3() @ v.normal).normalized() for v in body.data.vertices]
FACES = [list(p.vertices) for p in body.data.polygons]
VA = np.array([tuple(v) for v in VERTS])
BODY_BVH = BVHTree.FromPolygons([tuple(v) for v in VERTS], FACES)
FWD = Vector((0, -1, 0))
report = {"tris": {}, "dims": {}}


# ================================================================ materials: a slot per kind of stuff
# name: preview colour. Every mesh gets all of them in this order while it is built (so joining keeps the indices);
# the unused ones are dropped at export.
MATERIALS = {"Bronze": (0.70, 0.50, 0.22), "Iron": (0.55, 0.57, 0.60), "Wood": (0.42, 0.28, 0.15), "Grip": (0.85, 0.80, 0.66),
             "Leather": (0.30, 0.17, 0.09), "Quilt": (0.80, 0.74, 0.60), "Linen": (0.92, 0.90, 0.84), "Belt": (0.60, 0.40, 0.16),
             "ShieldFace": (0.60, 0.10, 0.08), "Feather": (0.85, 0.85, 0.82), "Horsehair": (0.55, 0.08, 0.06), "Rope": (0.62, 0.52, 0.34),
             "NetMesh": (0.55, 0.46, 0.30), "Lead": (0.35, 0.36, 0.38), "Steel": (0.80, 0.82, 0.86)}
# ("Steel", last so the older indices stand: the ground bevels of a blade, polished, catching the light along the edge)
MAT_INDEX = {n: i for i, n in enumerate(MATERIALS)}
for _n, _c in MATERIALS.items():
    _m = bpy.data.materials.new(_n)
    _m.diffuse_color = (_c[0], _c[1], _c[2], 1.0)
UV0, UV1 = "UVMap", "Design"


def paint(bm, mat):
    """Every face made since the last paint() is of this material."""
    lay = bm.faces.layers.int.get("painted") or bm.faces.layers.int.new("painted")
    for f in bm.faces:
        if not f[lay]:
            f.material_index = MAT_INDEX[mat]
            f[lay] = 1


def set_uv(bm, face, uvs):
    lay = bm.loops.layers.uv.get(UV0) or bm.loops.layers.uv.new(UV0)
    for loop, uv in zip(face.loops, uvs):
        loop[lay].uv = uv


# ================================================================ helpers (bl_kit.py's, plus finishing)
def new_obj(name, bm, mat="Bronze"):
    """The mesh of bm; faces not painted yet are of mat."""
    paint(bm, mat)
    if not bm.loops.layers.uv.get(UV0):
        bm.loops.layers.uv.new(UV0)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for n in MATERIALS:
        me.materials.append(bpy.data.materials[n])
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def apply_mods(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev)
    ob.modifiers.clear()
    old = ob.data
    ob.data = me
    bpy.data.meshes.remove(old)


def solidify(ob, thick, offset=-1.0, rim=True):
    m = ob.modifiers.new("solid", "SOLIDIFY")
    m.thickness = thick
    m.offset = offset
    m.use_rim = rim
    apply_mods(ob)


def bevel(ob, width, segs=2, angle=40):
    m = ob.modifiers.new("bevel", "BEVEL")
    m.width = width
    m.segments = segs
    m.limit_method = "ANGLE"
    m.angle_limit = math.radians(angle)
    m.use_clamp_overlap = True
    apply_mods(ob)


def decimate(ob, target_tris):
    t = tris(ob)
    if t > target_tris:
        m = ob.modifiers.new("dec", "DECIMATE")
        m.decimate_type = "COLLAPSE"
        m.ratio = target_tris / t
        apply_mods(ob)


def boolean_diff(ob, cutters):
    for c in cutters:
        m = ob.modifiers.new("bool", "BOOLEAN")
        m.operation = "DIFFERENCE"
        m.solver = "EXACT"
        m.object = c
        apply_mods(ob)
        bpy.data.objects.remove(c)


def tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def flip_out(bm, centre):
    """Make an open surface's normals point away from centre (a point or a callable giving the inside point)."""
    bm.normal_update()
    s = 0.0
    for f in bm.faces:
        c = f.calc_center_median()
        p = centre(c) if callable(centre) else centre
        s += f.normal.dot(c - p)
    if s < 0:
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))


def join(name, obs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    obs[0].name = name
    obs[0].data.name = name
    return obs[0]


def finish(ob, angle=38):
    """Smooth faces, hard edges (over angle) split so the normals export as they look; triangle count logged."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    # every part faces outwards (a tube built on a given 'up' may come out wound the other way: in Unreal, lit as
    # its own inside, the murmillo's crest was black)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    for f in bm.faces:
        f.smooth = True
    shade(bm)
    sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(angle)]
    bmesh.ops.split_edges(bm, edges=sharp)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    report["tris"][ob.name] = tris(ob)
    lo = Vector([min(v.co[i] for v in ob.data.vertices) for i in range(3)])
    hi = Vector([max(v.co[i] for v in ob.data.vertices) for i in range(3)])
    report["dims"][ob.name] = {"min": [round(x, 4) for x in lo], "max": [round(x, 4) for x in hi]}
    return ob


AO_DIRS = []
for _k in range(20):                       # a hemisphere of directions (z up), cosine-weighted enough for a mask
    _z = (_k + 0.5) / 20
    _a = _k * 2.399963
    _r = math.sqrt(1 - _z * _z)
    AO_DIRS.append(Vector((_r * math.cos(_a), _r * math.sin(_a), _z)))


def shade(bm):
    """Vertex colours for wear and dirt (welded mesh, before the hard edges are split): R ambient occlusion within
    6 cm (1 open, dark in grooves and under rims), G convexity (0.5 flat; ridges and rims towards 1, creases towards
    0), from how far a vertex stands above the mean of its neighbours, relative to their distance."""
    bm.normal_update()
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    ao, cv = [], []
    for v in bm.verts:
        n = v.normal
        if n.length < 1e-6 or not v.link_edges:
            ao.append(1.0)
            cv.append(0.5)
            continue
        u, w = frame_of(n)
        hit = 0.0
        o = v.co + n * 0.0008
        for d in AO_DIRS:
            dd = u * d.x + w * d.y + n * d.z
            h = tree.ray_cast(o, dd, 0.06)
            if h[0] is not None:
                hit += 1.0 - h[3] / 0.06
        ao.append(1.0 - hit / len(AO_DIRS))
        nb = [e.other_vert(v).co for e in v.link_edges]
        mean = sum(nb, Vector()) / len(nb)
        size = sum((p - v.co).length for p in nb) / len(nb)
        cv.append((v.co - mean).dot(n) / max(size, 1e-5))
    # one smoothing pass of the convexity, so single facets do not speckle
    cv2 = []
    for v in bm.verts:
        nb = [cv[e.other_vert(v).index] for e in v.link_edges]
        cv2.append(0.5 * cv[v.index] + 0.5 * (sum(nb) / len(nb) if nb else cv[v.index]))
    lay = bm.loops.layers.float_color.get("Col") or bm.loops.layers.float_color.new("Col")
    for f in bm.faces:
        for loop in f.loops:
            i = loop.vert.index
            loop[lay] = (max(0.0, min(1.0, ao[i])), max(0.0, min(1.0, 0.5 + 1.6 * cv2[i])), 0.0, 1.0)


def frame_of(d):
    d = d.normalized()
    ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
    u = d.cross(ref).normalized()
    return u, d.cross(u).normalized()


def tube(bm, pts, radii, seg=10, cap=True, closed=False, ups=None, squash=1.0, lump=None):
    """A tube along a polyline (radius per point). closed: a loop. ups: per-point 'up' for an elliptical section
    (radius*squash across, radius up). lump(k, j): radius factor."""
    rings = []
    n = len(pts)
    for k in range(n):
        if closed:
            d = (pts[(k + 1) % n] - pts[(k - 1) % n]).normalized()
        else:
            d = (pts[min(k + 1, n - 1)] - pts[max(k - 1, 0)]).normalized()
        if ups is not None:
            v = (ups[k] - d * ups[k].dot(d)).normalized()
            u = d.cross(v).normalized()
        else:
            u, v = frame_of(d)
        r = radii[k] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for j in range(seg):
            a = 2 * math.pi * j / seg
            f = lump(k, j) if lump else 1.0
            ring.append(bm.verts.new(pts[k] + (u * math.cos(a) * squash + v * math.sin(a)) * r * f))
        rings.append(ring)
    along = [0.0]
    for k in range(n):
        along.append(along[-1] + (pts[(k + 1) % n] - pts[k]).length)
    for k in range(n if closed else n - 1):
        k2 = (k + 1) % n
        rk = radii[k] if isinstance(radii, (list, tuple)) else radii
        girth = 2 * math.pi * rk
        for j in range(seg):
            f = bm.faces.new([rings[k][j], rings[k][(j + 1) % seg], rings[k2][(j + 1) % seg], rings[k2][j]])
            # UV set 0, metres: u along the tube, v round it
            set_uv(bm, f, [(along[k], girth * j / seg), (along[k], girth * (j + 1) / seg), (along[k + 1], girth * (j + 1) / seg), (along[k + 1], girth * j / seg)])
    if cap and not closed:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])
    return rings


def ellipsoid(bm, c, r, seg=24, rings=16, zmin=-1.0, zmax=1.0, close=False):
    """Part of an ellipsoid between two heights (as fractions of its z radius)."""
    verts = []
    a0, a1 = math.asin(max(-1, min(1, zmin))), math.asin(max(-1, min(1, zmax)))
    lat = [a0 + (a1 - a0) * k / rings for k in range(rings + 1)]
    for a in lat:
        row = []
        for j in range(seg):
            th = 2 * math.pi * j / seg
            row.append(bm.verts.new(c + Vector((r.x * math.cos(a) * math.sin(th), -r.y * math.cos(a) * math.cos(th), r.z * math.sin(a)))))
        verts.append(row)
    for k in range(rings):
        for j in range(seg):
            bm.faces.new([verts[k][j], verts[k][(j + 1) % seg], verts[k + 1][(j + 1) % seg], verts[k + 1][j]])
    if close:
        bmesh.ops.remove_doubles(bm, verts=[v for row in (verts[0], verts[-1]) for v in row], dist=1e-7)
    return verts


def bead(bm, c, along, rl, rr, seg=8, rings=5):
    """A closed ellipsoid bead (a lead weight, a stud) centred at c, long axis 'along'."""
    d = along.normalized()
    u, v = frame_of(d)
    pole0 = bm.verts.new(c - d * rl)
    pole1 = bm.verts.new(c + d * rl)
    rows = []
    for k in range(1, rings):
        a = -math.pi / 2 + math.pi * k / rings
        rows.append([bm.verts.new(c + d * rl * math.sin(a) + (u * math.cos(2 * math.pi * j / seg) + v * math.sin(2 * math.pi * j / seg)) * rr * math.cos(a)) for j in range(seg)])
    for j in range(seg):
        bm.faces.new([pole0, rows[0][(j + 1) % seg], rows[0][j]])
        bm.faces.new([pole1, rows[-1][j], rows[-1][(j + 1) % seg]])
    for k in range(len(rows) - 1):
        for j in range(seg):
            bm.faces.new([rows[k][j], rows[k][(j + 1) % seg], rows[k + 1][(j + 1) % seg], rows[k + 1][j]])


def blade(bm, centre, width, thick, normal, rib=0.0):
    """A blade along a centreline, width across in the plane normal to 'normal'. rib > 0: a midrib (8-sided section,
    the rib's half width as a fraction of the width); else the lozenge of bl_kit.py."""
    rings = []
    n = len(centre)
    for k in range(n):
        d = (centre[min(k + 1, n - 1)] - centre[max(k - 1, 0)]).normalized()
        a = normal.cross(d).normalized()
        w, t = width[k], thick[k]
        c = centre[k]
        if rib:
            sec = [a * w, a * w * 0.55 + normal * t * 0.35, a * w * rib + normal * t * 0.55, normal * t,
                   -a * w * rib + normal * t * 0.55, -a * w * 0.55 + normal * t * 0.35, -a * w,
                   -a * w * 0.55 - normal * t * 0.35, -a * w * rib - normal * t * 0.55, -normal * t,
                   a * w * rib - normal * t * 0.55, a * w * 0.55 - normal * t * 0.35]
        else:
            sec = [a * w, normal * t, -a * w, -normal * t]
        rings.append([bm.verts.new(c + s) for s in sec])
    m = len(rings[0])
    for k in range(n - 1):
        for j in range(m):
            bm.faces.new([rings[k][j], rings[k][(j + 1) % m], rings[k + 1][(j + 1) % m], rings[k + 1][j]])
    bm.faces.new(list(reversed(rings[0])))
    tip = rings[-1]
    bmesh.ops.pointmerge(bm, verts=tip, merge_co=sum((v.co for v in tip), Vector()) / len(tip))


def lathe(bm, prof, seg=16, x0=0.0):
    """A solid of revolution round the X axis: prof = [(x, r), ...], closed at r == 0 ends."""
    rings = []
    for x, r in prof:
        rings.append([bm.verts.new(Vector((x, -r * math.cos(2 * math.pi * j / seg), r * math.sin(2 * math.pi * j / seg)))) for j in range(seg)])
    for k in range(len(rings) - 1):
        for j in range(seg):
            bm.faces.new([rings[k][j], rings[k][(j + 1) % seg], rings[k + 1][(j + 1) % seg], rings[k + 1][j]])
    for ring, rev in ((rings[0], True), (rings[-1], False)):
        bm.faces.new(list(reversed(ring)) if rev else ring)
    return rings


# ---------------------------------------------------------------- the body-fitted shells (bl_kit.py's method)
def seg_param(p, a, b):
    ab = b - a
    t = (p - a).dot(ab) / ab.length_squared
    return t, (p - (a + ab * t))


def around_bone(a, b, t0, t1, rmax, front=None, extra=None):
    def keep(i):
        t, off = seg_param(VERTS[i], a, b)
        if t < t0 or t > t1 or off.length > rmax:
            return False
        if front is not None and off.normalized().dot(FWD) < front:
            return False
        return extra(i) if extra else True
    return keep


def bands(a, b, n, amp, t0=0.0, t1=1.0):
    def band(i):
        t, _ = seg_param(VERTS[i], a, b)
        u = (t - t0) / (t1 - t0)
        return amp * (0.5 + 0.5 * math.cos(2 * math.pi * u * n))
    return band


def conform(name, keep, offset, thick, band=None, smooth=4, target=None, mat="Bronze"):
    """The body's faces whose vertices all pass keep(i), pushed out along the normals by offset (+ band(i)), with
    thickness: a shell that fits this body. target: decimate the surface to about this many triangles first."""
    sel = [keep(i) for i in range(len(VERTS))]
    bm = bmesh.new()
    idx = {}
    for i, ok in enumerate(sel):
        if ok:
            idx[i] = bm.verts.new(VERTS[i] + NORMS[i] * (offset + (band(i) if band else 0.0)))
    for f in FACES:
        if all(sel[i] for i in f):
            try:
                bm.faces.new([idx[i] for i in f])
            except ValueError:
                pass
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    # the cut follows the body's triangles: relax the edge along itself so it runs clean
    bnd = [v for v in bm.verts if any(e.is_boundary for e in v.link_edges)]
    for _ in range(25):
        new = {}
        for v in bnd:
            nb = [e.other_vert(v).co for e in v.link_edges if e.is_boundary]
            if len(nb) == 2:
                new[v] = 0.5 * v.co + 0.25 * (nb[0] + nb[1])
        for v, c in new.items():
            v.co = c
    ob = new_obj(name, bm, mat)
    if smooth:
        m = ob.modifiers.new("smooth", "SMOOTH")
        m.factor = 0.5
        m.iterations = smooth
        apply_mods(ob)
    if target:
        decimate(ob, target / 2.2)
    solidify(ob, thick, 1.0)
    return ob


def on_skin(p, off):
    """The nearest point of the body's skin to p, pushed out along its normal."""
    q, n, _, _ = BODY_BVH.find_nearest(p)
    return q + n.normalized() * off, n.normalized()


def ribbon(bm, ctrl, width, off, n=40, thick=0.002):
    """A strap lying on the skin along a path through ctrl points (Catmull-Rom), width across, solid."""
    pts = []
    m = len(ctrl)
    for s in range(n + 1):
        u = s / n * (m - 1)
        k = min(int(u), m - 2)
        t = u - k
        p0, p1, p2, p3 = ctrl[max(k - 1, 0)], ctrl[k], ctrl[k + 1], ctrl[min(k + 2, m - 1)]
        p = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3)
        pts.append(on_skin(p, off))
    vs = []
    for s, (p, nrm) in enumerate(pts):
        d = (pts[min(s + 1, n)][0] - pts[max(s - 1, 0)][0]).normalized()
        a = nrm.cross(d).normalized()
        vs.append([bm.verts.new(p + a * width / 2), bm.verts.new(p - a * width / 2),
                   bm.verts.new(p - a * width / 2 - nrm * thick), bm.verts.new(p + a * width / 2 - nrm * thick)])
    for s in range(n):
        for j in range(4):
            bm.faces.new([vs[s][j], vs[s][(j + 1) % 4], vs[s + 1][(j + 1) % 4], vs[s + 1][j]])
    bm.faces.new(list(reversed(vs[0])))
    bm.faces.new(vs[-1])


# ================================================================ the head, measured
hv = [v for v in VERTS if v.z > J["head"].z - 0.03 and (Vector((v.x, v.y)) - Vector((J["head"].x, J["head"].y))).length < 0.16]
lo = Vector((min(v.x for v in hv), min(v.y for v in hv), min(v.z for v in hv)))
hi = Vector((max(v.x for v in hv), max(v.y for v in hv), max(v.z for v in hv)))
HC = (lo + hi) / 2
HR = (hi - lo) / 2
ZTOPHEAD = hi.z
zchin = min(v.z for v in VERTS if v.y < J["head"].y - 0.05 and abs(v.x) < 0.03 and v.z > J["head"].z - 0.12 and v.z < J["head"].z + 0.02)
EYE_Z, EYE_X = 1.627, 0.033            # measured on this face: the eye sockets at x +-3.2 cm, z 1.62-1.64
report["head"] = {"box": [list(lo), list(hi)], "chin": zchin}

# the head and neck, radially round the head's vertical axis: r_max per 5 mm of height and 5 degrees
CX, CY = HC.x, HC.y
DZ, DTH, Z0 = 0.005, 5.0, 1.38
_sel = (VA[:, 2] > Z0) & (np.hypot(VA[:, 0] - CX, VA[:, 1] - CY) < 0.17)
_P = VA[_sel]
_r = np.hypot(_P[:, 0] - CX, _P[:, 1] - CY)
_th = np.degrees(np.arctan2(_P[:, 0] - CX, -(_P[:, 1] - CY))) % 360
NZ, NT = int((1.80 - Z0) / DZ) + 1, int(360 / DTH)
RT = np.zeros((NZ, NT))
np.maximum.at(RT, (np.clip(((_P[:, 2] - Z0) / DZ).round().astype(int), 0, NZ - 1), (_th / DTH).round().astype(int) % NT), _r)
_D = RT.copy()
for s in (-2, -1, 1, 2):                 # dilate 1 cm up and down, 5 degrees round
    sh = np.zeros_like(RT)
    if s > 0:
        sh[s:] = RT[:-s]
    else:
        sh[:s] = RT[-s:]
    _D = np.maximum(_D, sh)
RT = np.maximum(np.maximum(_D, np.roll(_D, 1, 1)), np.roll(_D, -1, 1))


def body_r(z, th):
    iz = int(round((z - Z0) / DZ))
    if iz < 0 or iz >= NZ:
        return 0.0
    return float(RT[iz, int(round(th / DTH)) % NT])


def hpt(th, r, z):
    t = math.radians(th)
    return Vector((CX + r * math.sin(t), CY - r * math.cos(t), z))


class Shell:
    """A helmet shell round the head: an egg-shaped dome over a lower part down to a lower edge, every point at
    least 'gap' outside the skin, smoothed. Rows from the crown down; columns round from the front (th 0) to the
    left (+X, 90) and back (180)."""

    def __init__(self, nseg, n_up, n_low, ztop, zm, zbot, Rx, Ry, low, gap, smooth=8):
        self.nseg, self.ths = nseg, [360.0 * j / nseg for j in range(nseg)]
        self.ztop, self.zm = ztop, zm
        ell = lambda th: 1.0 / math.sqrt((math.sin(math.radians(th)) / Rx) ** 2 + (math.cos(math.radians(th)) / Ry) ** 2)
        R, Z = [], []
        for k in range(1, n_up + 1):
            ph = (math.pi / 2) * k / n_up
            R.append([ell(th) * math.sin(ph) for th in self.ths])
            Z.append([zm + (ztop - zm) * math.cos(ph)] * nseg)
        for k in range(1, n_low + 1):
            s = k / n_low
            R.append([ell(th) * low(s, th) for th in self.ths])
            Z.append([zm + (zbot(th) - zm) * s for th in self.ths])
        R, Z = np.array(R), np.array(Z)
        B = np.array([[body_r(Z[k, j], self.ths[j]) + gap for j in range(nseg)] for k in range(len(R))])
        B[B <= gap] = 0.0
        R = np.maximum(R, B)
        for _ in range(smooth):
            up = np.vstack([R[:1] * 0.5, R[:-1]])
            dn = np.vstack([R[1:], R[-1:]])
            R = 0.4 * R + 0.15 * (np.roll(R, 1, 1) + np.roll(R, -1, 1) + up + dn)
            R = np.maximum(R, B)
        self.R, self.Z = R, Z
        self.P = [[hpt(self.ths[j], R[k, j], Z[k, j]) for j in range(nseg)] for k in range(len(R))]
        self.top = Vector((CX, CY, ztop))

    def mesh(self, name, skip=None, rows=None):
        """The shell's surface (rows: a range of row indices; skip(k, j): leave out the quad below row k, column j)."""
        bm = bmesh.new()
        r0, r1 = rows if rows else (0, len(self.P))
        V = [[bm.verts.new(p) for p in self.P[k]] for k in range(r0, r1)]
        if r0 == 0:
            pole = bm.verts.new(self.top)
            for j in range(self.nseg):
                bm.faces.new([pole, V[0][(j + 1) % self.nseg], V[0][j]])
        for k in range(len(V) - 1):
            for j in range(self.nseg):
                if skip and skip(k + r0, j):
                    continue
                bm.faces.new([V[k][j], V[k][(j + 1) % self.nseg], V[k + 1][(j + 1) % self.nseg], V[k + 1][j]])
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        flip_out(bm, lambda c: Vector((CX, CY, min(max(c.z, self.zm - 0.05), self.zm))))
        return new_obj(name, bm)

    def bvh(self):
        bm = bmesh.new()
        V = [[bm.verts.new(p) for p in row] for row in self.P]
        pole = bm.verts.new(self.top)
        for j in range(self.nseg):
            bm.faces.new([pole, V[0][(j + 1) % self.nseg], V[0][j]])
        for k in range(len(V) - 1):
            for j in range(self.nseg):
                bm.faces.new([V[k][j], V[k][(j + 1) % self.nseg], V[k + 1][(j + 1) % self.nseg], V[k + 1][j]])
        t = BVHTree.FromBMesh(bm)
        bm.free()
        return t

    def surf(self, tree, th, z, out=0.0):
        """The shell's outer surface at (th, z), pushed out along its normal."""
        d = hpt(th, 1.0, z) - Vector((CX, CY, z))
        hit = tree.ray_cast(Vector((CX, CY, z)) + d * 0.5, -d)
        if hit[0] is None:
            return None
        return hit[0] + hit[1].normalized() * out

    def surf_front(self, tree, x, z, out=0.0):
        hit = tree.ray_cast(Vector((x, CY - 0.5, z)), Vector((0, 1, 0)))
        return None if hit[0] is None else hit[0] + hit[1].normalized() * out, hit[1]

    def mid(self, front_rows, back_rows):
        """Points of the shell's middle line from the front row front_rows[0] up over the crown to the back."""
        f = [self.P[k][0] for k in range(front_rows, -1, -1)]
        b = [self.P[k][self.nseg // 2] for k in range(0, back_rows + 1)]
        return f + [self.top] + b

    def row_at(self, z, th=0.0):
        j = int(round(th / (360.0 / self.nseg))) % self.nseg
        return min(range(len(self.P)), key=lambda k: abs(self.Z[k, j] - z))


def hole_rim(bm, tree, sh, cx, cz, r, rt, n=20):
    pts = []
    for a in range(n):
        t = 2 * math.pi * a / n
        p, _ = sh.surf_front(tree, cx + r * math.cos(t), cz + r * math.sin(t), -0.0008)
        if p is not None:
            pts.append(p)
    tube(bm, pts, rt, 6, closed=True)


def cylinder_y(name, x, z, r, seg=24):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=0.4,
                          matrix=Matrix.Translation((x, CY - 0.1, z)) @ Matrix.Rotation(math.radians(90), 4, "X"))
    return new_obj(name, bm)


def fin2(bm, bases, tops, half):
    """A thin plate between two polylines, closed at the ends."""
    L, R = [], []
    for b, t in zip(bases, tops):
        L.append((bm.verts.new(b + Vector((half, 0, 0))), bm.verts.new(t + Vector((half, 0, 0)))))
        R.append((bm.verts.new(b - Vector((half, 0, 0))), bm.verts.new(t - Vector((half, 0, 0)))))
    for k in range(len(bases) - 1):
        bm.faces.new([L[k][0], L[k + 1][0], L[k + 1][1], L[k][1]])
        bm.faces.new([R[k][1], R[k + 1][1], R[k + 1][0], R[k][0]])
        bm.faces.new([L[k][1], L[k + 1][1], R[k + 1][1], R[k][1]])
    for k, rev in ((0, False), (-1, True)):
        f = [L[k][0], L[k][1], R[k][1], R[k][0]]
        bm.faces.new(list(reversed(f)) if rev else f)


def feather(bm, base, side, h=0.20):
    """A plume feather standing in a holder on the bowl's side: a quill and a vane, curving out and back."""
    up = Vector((0, 0, 1))
    pts, wid = [], []
    for k in range(13):
        u = k / 12
        pts.append(base + up * h * u + Vector((side * 0.05 * u ** 2, 0.06 * u ** 2, 0)))
        wid.append(0.024 * math.sin(math.pi * min(1.0, 0.15 + u * 0.95)) ** 0.7)
    paint(bm, "Bronze")                       # whatever came before the feather
    tube(bm, pts, [0.0022 - 0.0016 * k / 12 for k in range(13)], 5)
    for f in bm.faces:                        # the quill: the middle of the vane's picture
        if not f[bm.faces.layers.int["painted"]]:
            set_uv(bm, f, [(0.5, 0.02)] * len(f.verts))
    a = Vector((0, 1, 0))
    vs = []
    for k, (p, w) in enumerate(zip(pts, wid)):
        if k == 0:
            continue
        vs.append((bm.verts.new(p + a * w + Vector((side * 0.006, 0, 0))), bm.verts.new(p), bm.verts.new(p - a * w + Vector((side * 0.006, 0, 0)))))
    nv = len(vs) - 1
    for k in range(nv):
        # UV set 0 of a feather: u across the vane (0.5 the quill), v along it, 0..1
        f = bm.faces.new([vs[k][0], vs[k + 1][0], vs[k + 1][1], vs[k][1]])
        set_uv(bm, f, [(0.0, k / nv), (0.0, (k + 1) / nv), (0.5, (k + 1) / nv), (0.5, k / nv)])
        f = bm.faces.new([vs[k][1], vs[k + 1][1], vs[k + 1][2], vs[k][2]])
        set_uv(bm, f, [(0.5, k / nv), (0.5, (k + 1) / nv), (1.0, (k + 1) / nv), (1.0, k / nv)])
    paint(bm, "Feather")
    # the holder: a short tube
    tube(bm, [base - up * 0.03, base + up * 0.012], 0.0055, 8)
    paint(bm, "Bronze")


def crest_feathers(bm, bases, outs, h, lean=Vector((0, 1, 0))):
    """A crista of feathers: one standing on each base point along its 'out', leaning back, the vanes turned a little
    this way and that so the row has body from the front too (thraex and hoplomachus wore feather crests, not
    horsehair: Junkelmann)."""
    paint(bm, "Bronze")
    n = len(bases)
    for i, (b, o) in enumerate(zip(bases, outs)):
        t = (bases[min(i + 1, n - 1)] - bases[max(i - 1, 0)]).normalized()
        tw = 0.45 * (1 if i % 2 else -1)
        across = (t * math.cos(tw) + Vector((1, 0, 0)) * math.sin(tw)).normalized()
        hh = h * (0.80 + 0.20 * math.sin(math.pi * (i + 0.5) / n))
        pts, wid = [], []
        for k in range(11):
            u = k / 10
            pts.append(b + o * hh * u + lean * 0.30 * hh * u ** 2)
            wid.append(0.021 * math.sin(math.pi * min(1.0, 0.12 + u * 0.95)) ** 0.7)
        tube(bm, pts, [0.0020 - 0.0014 * k / 10 for k in range(11)], 4)
        for f in bm.faces:
            if not f[bm.faces.layers.int["painted"]]:
                set_uv(bm, f, [(0.5, 0.02)] * len(f.verts))
        vs = [(bm.verts.new(p + across * w), bm.verts.new(p), bm.verts.new(p - across * w)) for p, w in zip(pts[1:], wid[1:])]
        nv = len(vs) - 1
        for k in range(nv):
            f = bm.faces.new([vs[k][0], vs[k + 1][0], vs[k + 1][1], vs[k][1]])
            set_uv(bm, f, [(0.0, k / nv), (0.0, (k + 1) / nv), (0.5, (k + 1) / nv), (0.5, k / nv)])
            f = bm.faces.new([vs[k][1], vs[k + 1][1], vs[k + 1][2], vs[k][2]])
            set_uv(bm, f, [(0.5, k / nv), (0.5, (k + 1) / nv), (1.0, (k + 1) / nv), (1.0, k / nv)])
        paint(bm, "Feather")


# ================================================================ secutor helmet
def secutor_helmet():
    """Smooth egg, all-enclosing, two round eye holes 3 cm across, a low fin crest brow to nape, a short smooth
    neck flange, the face-piece line at the temples (it lifted from the eye-piece: Herculaneum helmet)."""
    back = lambda th: 0.5 - 0.5 * math.cos(math.radians(th))
    zbot = lambda th: zchin - 0.022 - 0.012 * back(th)
    low = lambda s, th: 1.0 - 0.16 * s ** 2 * (1 - back(th)) - 0.06 * s ** 2 + 0.22 * back(th) * s ** 3
    sh = Shell(40, 12, 15, ZTOPHEAD + 0.034, EYE_Z + 0.01, zbot, HR.x + 0.026, HR.y + 0.024, low, 0.022)
    ob = sh.mesh("SM_SecutorHelmet")
    tree = sh.bvh()
    solidify(ob, 0.003)
    bevel(ob, 0.0012)
    boolean_diff(ob, [cylinder_y("eyeL", EYE_X + 0.002, EYE_Z, 0.015), cylinder_y("eyeR", -EYE_X - 0.002, EYE_Z, 0.015)])
    bm = bmesh.new()
    for x in (EYE_X + 0.002, -EYE_X - 0.002):
        hole_rim(bm, tree, sh, x, EYE_Z, 0.0165, 0.0022)
    # rolled lower edge
    tube(bm, [p + (p - Vector((CX, CY, p.z))).normalized() * -0.0012 for p in sh.P[-1]], 0.0028, 6, closed=True)
    # the fin crest: low, longest-highest behind the crown
    mid = sh.mid(sh.row_at(1.70), sh.row_at(1.63, 180))
    bases, tops = [], []
    n = len(mid)
    cen = Vector((CX, CY, sh.zm))
    for k, p in enumerate(mid):
        u = k / (n - 1)
        h = 0.006 + 0.034 * math.sin(math.pi * u) ** 0.9 * (0.75 + 0.25 * u)
        o = (p - cen).normalized()
        bases.append(p - o * 0.003)
        tops.append(p + o * h)
    fin2(bm, bases, tops, 0.0022)
    tube(bm, tops, 0.0032, 6)
    # the face-piece's line: brow to the lower edge in front of each ear
    for side in (1, -1):
        pts = []
        for k in range(12):
            u = k / 11
            z = 1.705 - (1.705 - (zchin - 0.02)) * u
            th = side * (42 + 42 * u ** 1.3)
            p = sh.surf(tree, th, z, 0.0005)
            if p is not None:
                pts.append(p)
        tube(bm, pts, 0.0018, 5)
    ob = join("SM_SecutorHelmet", [ob, new_obj("sec_detail", bm)])
    return finish(ob)


# ================================================================ provocator helmet
def provocator_helmet():
    """No brim, no crest: a close bowl, a deep neck guard sloping down and out at the back, a visor over the whole
    face with two large round eye openings covered by grilles, a holder and feather on each side (Pompeii
    provocator helmets, Naples)."""
    back = lambda th: 0.5 - 0.5 * math.cos(math.radians(th))
    zbot = lambda th: zchin - 0.02 - 0.03 * back(th) ** 2
    low = lambda s, th: 1.0 - 0.10 * s ** 2 * (1 - back(th)) + 0.42 * back(th) ** 3 * s ** 2.5
    sh = Shell(40, 11, 15, ZTOPHEAD + 0.026, EYE_Z + 0.03, zbot, HR.x + 0.022, HR.y + 0.020, low, 0.019)
    ob = sh.mesh("SM_ProvocatorHelmet")
    tree = sh.bvh()
    solidify(ob, 0.003)
    bevel(ob, 0.0012, 1)
    er = 0.0255
    ex = EYE_X + 0.006
    boolean_diff(ob, [cylinder_y("eyeL", ex, EYE_Z, er, 32), cylinder_y("eyeR", -ex, EYE_Z, er, 32)])
    bm = bmesh.new()
    for x in (ex, -ex):
        hole_rim(bm, tree, sh, x, EYE_Z, er + 0.002, 0.0042, 24)
        # the grille: bars across the round opening, set a little back from the rim
        for k in range(-3, 4):
            o = k * er / 3.6
            w = math.sqrt(max(er * er - o * o, 0)) + 0.001
            for a, b in (((x + o, EYE_Z - w), (x + o, EYE_Z + w)), ((x - w, EYE_Z + o), (x + w, EYE_Z + o))):
                pts = []
                for t in range(4):
                    q = sh.surf_front(tree, a[0] + (b[0] - a[0]) * t / 3, a[1] + (b[1] - a[1]) * t / 3, -0.0035)[0]
                    if q is not None:
                        pts.append(q)
                if len(pts) > 1:
                    tube(bm, pts, 0.0013, 4)
    # the visor's edge: across the brow and down in front of the ears to the lower edge; the rolled lower edge
    pts = []
    for k in range(25):
        th = -100 + 200 * k / 24
        pts.append(sh.surf(tree, th, 1.688 - 0.012 * abs(th) / 100, 0.0006))
    tube(bm, [p for p in pts if p], 0.0026, 6)
    for side in (1, -1):
        pts = [sh.surf(tree, side * 100, 1.676 - (1.676 - zchin + 0.02) * k / 10, 0.0006) for k in range(11)]
        tube(bm, [p for p in pts if p], 0.0026, 6)
    tube(bm, [p + (p - Vector((CX, CY, p.z))).normalized() * -0.0012 for p in sh.P[-1]], 0.003, 6, closed=True)
    # a ridge across the neck guard's root
    pts = [sh.surf(tree, 120 + 120 * k / 16, 1.545, 0.0006) for k in range(17)]
    tube(bm, [p for p in pts if p], 0.0024, 6)
    for side in (1, -1):
        p = sh.surf(tree, side * 96, 1.655, -0.004)
        feather(bm, p, side, 0.19)
    ob = join("SM_ProvocatorHelmet", [ob, new_obj("prov_detail", bm)])
    return finish(ob)


# ================================================================ hoplomachus helmet
def hoplomachus_helmet():
    """Brimmed bowl, a tall arched crest holder carrying a horsehair plume that falls behind, a feather each side,
    a visor whose upper half is a grille and lower half a plate in two halves meeting down the middle (Pompeii
    thraex/hoplomachus helmets, Naples; the hoplomachus' has plume and feathers, no griffin)."""
    back = lambda th: 0.5 - 0.5 * math.cos(math.radians(th))
    zbot = lambda th: zchin - 0.03 - 0.01 * back(th)
    low = lambda s, th: 1.0 - 0.04 * s + 0.12 * back(th) * s ** 2
    ZB = 1.684                                     # the brim, at the brow
    sh = Shell(40, 9, 13, ZTOPHEAD + 0.030, ZB, zbot, HR.x + 0.024, HR.y + 0.022, low, 0.021)
    tree = sh.bvh()
    kb = 9                                         # the first row under the dome = the brim's row (index n_up-1 is ZB)
    GR = 56                                        # the grille's half-width, degrees
    zg = EYE_Z - 0.038                             # its lower edge
    in_grille = lambda k, j: k >= kb - 1 and (min(sh.ths[j], 360 - sh.ths[j]) < GR - 1 and min(sh.ths[(j + 1) % 40], 360 - sh.ths[(j + 1) % 40]) < GR + 1) \
        and sh.Z[min(k + 1, len(sh.P) - 1), j] > zg - 0.002
    ob = sh.mesh("SM_HoplomachusHelmet", skip=in_grille)
    solidify(ob, 0.003)
    bevel(ob, 0.0012, 1)
    bm = bmesh.new()
    # brim: a ring sloping a little down, wider at the back, a rolled edge
    row = sh.P[kb - 1]
    inner, outer, edge = [], [], []
    for j, p in enumerate(row):
        th = sh.ths[j]
        w = 0.034 + 0.030 * back(th)
        d = (p - Vector((CX, CY, p.z))).normalized()
        inner.append(bm.verts.new(p - d * 0.004))
        q = p + d * w - Vector((0, 0, 0.28 * w))
        outer.append(bm.verts.new(q))
        edge.append(q)
    for j in range(40):
        bm.faces.new([inner[j], inner[(j + 1) % 40], outer[(j + 1) % 40], outer[j]])
    brim = new_obj("brim", bm)
    solidify(brim, 0.003, 0.0)
    bm = bmesh.new()
    tube(bm, edge, 0.0035, 6, closed=True)
    tube(bm, [p + (p - Vector((CX, CY, p.z))).normalized() * -0.0012 for p in sh.P[-1]], 0.003, 6, closed=True)
    # the grille in the opening and its frame
    def g(th, z, out):
        return sh.surf(tree, th, z, out)
    ztop_g = sh.Z[kb - 1, 0] - 0.002
    for k in range(15):
        th = -GR + 2 * GR * k / 14
        tube(bm, [g(th, ztop_g - (ztop_g - zg) * u / 5, -0.002) for u in range(6)], 0.0016, 4)
    for k in range(6):
        z = ztop_g - (ztop_g - zg) * (k + 0.5) / 6
        tube(bm, [g(-GR + 2 * GR * u / 12, z, -0.0008) for u in range(13)], 0.0016, 4)
    for th in (-GR, GR):
        tube(bm, [g(th, ztop_g + 0.004 - (ztop_g + 0.004 - zg) * u / 8, 0.0008) for u in range(9)], 0.0045, 6)
    tube(bm, [g(-GR + 2 * GR * u / 18, zg, 0.0008) for u in range(19)], 0.0045, 6)
    # the visor's two halves meet down the middle
    tube(bm, [g(0, zg - (zg - zchin + 0.025) * u / 6, 0.0006) for u in range(7)], 0.0025, 6)
    # crest holder: an arch from the brow over the crown to the nape, a plume along it falling behind
    mid = sh.mid(kb - 2, sh.row_at(1.60, 180))
    n = len(mid)
    cen = Vector((CX, CY, sh.zm - 0.02))
    bases, tops, ups = [], [], []
    for k, p in enumerate(mid):
        u = k / (n - 1)
        h = 0.016 + 0.048 * math.sin(math.pi * min(1.0, 0.1 + u)) ** 0.6
        o = (p - cen).normalized()
        bases.append(p - o * 0.003)
        tops.append(p + o * h)
        ups.append(o)
    fin2(bm, bases, tops, 0.004)
    tube(bm, tops, 0.005, 8)
    # the plume: a flat comb of horsehair along the top, carried on past the nape and falling down the back
    pl, rad = [], []
    tail = tops[-1]
    tdir = (tops[-1] - tops[-3]).normalized()
    ext = [tail + Vector((0, 0.028 * i, -0.030 * i - 0.004 * i * i)) for i in range(1, 4)]
    path = tops[2:-1] + ext
    for k, p in enumerate(path):
        u = k / (len(path) - 1)
        rad.append(0.012 + 0.024 * math.sin(math.pi * min(1.0, 0.1 + u * 0.95)) ** 0.6)
        o = ups[min(k + 2, len(ups) - 1)]
        pl.append(p + o * rad[-1] * 0.85)
    pu = [ups[min(k + 2, len(ups) - 1)] for k in range(len(pl))]
    # (a comb of horsehair stood here at first; the evidence is for feathers on this type)
    row = list(range(1, len(tops) - 1))
    crest_feathers(bm, [tops[k] for k in row], [ups[k] for k in row], 0.15)
    for side in (1, -1):
        feather(bm, sh.surf(tree, side * 92, ZB + 0.008, -0.004), side, 0.17)
    ob = join("SM_HoplomachusHelmet", [ob, brim, new_obj("hop_detail", bm)])
    return finish(ob)


# ================================================================ galerus (left shoulder)
def galerus():
    """A bronze plate strapped to the top of the left manica: over the shoulder's cap and up beside the neck, its
    top 12-13 cm above the shoulder and flared outwards; 30-35 cm long, about as wide (Pompeii finds, Junkelmann)."""
    C = Vector((0.165, 0.0, 1.335))
    yc = J["upperarm_l"].y - 0.004
    us = [yc - 0.125 + 0.25 * i / 22 for i in range(23)]
    A = [-18 + 108 * k / 12 for k in range(13)]       # degrees from +X (out) up to past vertical over the shoulder
    def br(a, y):
        d = np.array([math.cos(math.radians(a)), math.sin(math.radians(a))])
        m = (np.abs(VA[:, 1] - y) < 0.012)
        P = VA[m][:, [0, 2]] - np.array([C.x, C.z])
        if len(P) == 0:
            return None
        ang = np.degrees(np.arctan2(P[:, 1], P[:, 0]))
        sel = np.abs(ang - a) < 4
        sel &= np.hypot(P[:, 0], P[:, 1]) < 0.2
        return float(np.hypot(P[sel, 0], P[sel, 1]).max()) if sel.any() else None
    Rg = np.zeros((len(us), len(A)))
    for i, y in enumerate(us):
        for k, a in enumerate(A):
            Rg[i, k] = br(a, y) or 0
    # empty slices (off the body front and back) take the nearest filled slice's profile
    for i in range(len(us)):
        for k in range(len(A)):
            if Rg[i, k] == 0:
                near = min((abs(i2 - i), i2) for i2 in range(len(us)) if Rg[i2, k] > 0)[1]
                Rg[i, k] = Rg[near, k]
    Rg += 0.02
    for _ in range(6):                                  # stiffen: a plate, not a skin
        Rg[1:-1] = 0.5 * Rg[1:-1] + 0.25 * (Rg[:-2] + Rg[2:])
        Rg[:, 1:-1] = 0.6 * Rg[:, 1:-1] + 0.2 * (Rg[:, :-2] + Rg[:, 2:])
    grid = []
    for i, y in enumerate(us):
        u = (i / (len(us) - 1)) * 2 - 1
        row = [Vector((C.x + Rg[i, k] * math.cos(math.radians(a)), y, C.z + Rg[i, k] * math.sin(math.radians(a)))) for k, a in enumerate(A)]
        top = row[-1]
        rise = 0.135 * (1 - 0.55 * u ** 4)              # the top edge rounded at its ends
        for k in range(1, 9):
            t = k / 8
            row.append(top + Vector((-0.022 * t + 0.040 * t ** 3.2, 0, rise * t)))
        grid.append(row)
    bm = bmesh.new()
    V = [[bm.verts.new(p) for p in row] for row in grid]
    for i in range(len(V) - 1):
        for k in range(len(V[0]) - 1):
            bm.faces.new([V[i][k], V[i][k + 1], V[i + 1][k + 1], V[i + 1][k]])
    flip_out(bm, lambda c: Vector((C.x - 0.06, c.y, c.z)))
    ob = new_obj("SM_Galerus", bm)
    solidify(ob, 0.003)
    bevel(ob, 0.0012)
    bm = bmesh.new()
    tube(bm, [row[-1] for row in grid], 0.004, 6)                 # the flared top edge, rolled
    # three embossed ribs along the plate (the Pompeii galeri are decorated; here only ribs)
    for i in (6, 11, 16):
        tube(bm, [grid[i][k] + Vector((0.0015, 0, 0)) for k in range(2, len(grid[i]) - 2)], 0.0022, 5)
    # strap to the manica, round the upper arm
    UA, LA = J["upperarm_l"], J["lowerarm_l"]
    c = UA + (LA - UA) * 0.27
    d = (LA - UA).normalized()
    u, v = frame_of(d)
    pts = []
    for j in range(24):
        a = 2 * math.pi * j / 24
        p = c + (u * math.cos(a) + v * math.sin(a)) * 0.12
        q, _ = on_skin(p, 0.016)
        pts.append(q)
    paint(bm, "Bronze")
    tube(bm, pts, 0.004, 5, closed=True, squash=0.4, ups=[d] * 24)
    paint(bm, "Leather")
    ob = join("SM_Galerus", [ob, new_obj("gal_detail", bm)])
    return finish(ob)


# ================================================================ cardiophylax (provocator)
def rounded_rect(W, H, rc, n_side=6, n_corner=5):
    """A rounded rectangle's outline, (u, v), counter-clockwise from the right middle."""
    pts = []
    corners = [(W / 2 - rc, H / 2 - rc, 0), (-W / 2 + rc, H / 2 - rc, 90), (-W / 2 + rc, -H / 2 + rc, 180), (W / 2 - rc, -H / 2 + rc, 270)]
    for ci, (cx, cy, a0) in enumerate(corners):
        nx_, ny_ = corners[(ci + 1) % 4][:2]
        for k in range(n_corner + 1):
            a = math.radians(a0 + 90 * k / n_corner)
            pts.append((cx + rc * math.cos(a), cy + rc * math.sin(a)))
        ex, ey = pts[-1]
        tx, ty = nx_ + rc * math.cos(math.radians(a0 + 90)), ny_ + rc * math.sin(math.radians(a0 + 90))
        for k in range(1, n_side):
            pts.append((ex + (tx - ex) * k / n_side, ey + (ty - ey) * k / n_side))
    return pts


def disc_rings(bm, outline, rings, place):
    """A board filling an outline: concentric copies shrinking to the middle, placed by place(u, v)."""
    n = len(outline)
    V = []
    for m in range(rings):
        f = 1 - m / rings
        V.append([bm.verts.new(place(u * f, v * f)) for u, v in outline])
    c = bm.verts.new(place(0.0, 0.0))
    for m in range(rings - 1):
        for i in range(n):
            bm.faces.new([V[m][i], V[m][(i + 1) % n], V[m + 1][(i + 1) % n], V[m + 1][i]])
    for i in range(n):
        bm.faces.new([V[-1][i], V[-1][(i + 1) % n], c])
    return V


def cardiophylax():
    """A small rectangular bronze plate over the upper chest (the earlier form; later ones crescent-shaped), rolled
    rim, four studs, straps over the shoulders crossing on the back to a band round the ribs."""
    W, H, zc = 0.205, 0.150, 1.318
    outline = rounded_rect(W, H, 0.018)
    hits = {}

    def place(u, v, out=0.012):
        x, z = u, zc + v
        hit = BODY_BVH.ray_cast(Vector((x, -0.6, z)), Vector((0, 1, 0)))
        return Vector((x, hit[0].y - out, z))
    # rigid plate: the skin's front, smoothed hard so it bridges the breastbone's hollow
    bm = bmesh.new()
    V = disc_rings(bm, outline, 9, place)
    for _ in range(30):
        for v in bm.verts:
            nb = [e.other_vert(v).co for e in v.link_edges]
            avg = sum(nb, Vector()) / len(nb)
            v.co.y = 0.5 * v.co.y + 0.5 * avg.y
            skin = place(v.co.x, v.co.z - zc, 0.010).y
            v.co.y = min(v.co.y, skin)
    flip_out(bm, Vector((0, 0.1, zc)))
    ob = new_obj("SM_Cardiophylax", bm)
    solidify(ob, 0.0025)
    bevel(ob, 0.001)
    bm = bmesh.new()
    # the rolled rim: along the outline, on the plate's front
    tree = BVHTree.FromObject(ob, bpy.context.evaluated_depsgraph_get())
    pts = []
    for u, v in outline:
        h = tree.ray_cast(Vector((u * 0.985, -0.6, zc + v * 0.985)), Vector((0, 1, 0)))
        pts.append(h[0] + Vector((0, 0.0004, 0)))
    tube(bm, pts, 0.0032, 6, closed=True)
    # an inner raised border
    pts = []
    for u, v in outline:
        h = tree.ray_cast(Vector((u * 0.80, -0.6, zc + v * 0.76)), Vector((0, 1, 0)))
        pts.append(h[0] + Vector((0, 0.0008, 0)))
    tube(bm, pts, 0.0016, 5, closed=True)
    studs = []
    for su, sv in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        h = tree.ray_cast(Vector((su * (W / 2 - 0.018), -0.6, zc + sv * (H / 2 - 0.016))), Vector((0, 1, 0)))
        bead(bm, h[0], h[1], 0.0045, 0.006, 8, 4)
        studs.append(h[0])
    # straps: over the shoulders, crossing on the back to the band round the ribs; the band from the lower corners
    paint(bm, "Bronze")
    yb = 0.11
    for s in (1, -1):
        top = studs[0 if s == 1 else 1]
        ctrl = [top + Vector((0, 0.01, 0.005)), Vector((s * 0.105, -0.07, 1.42)), Vector((s * 0.125, 0.03, 1.462)),
                Vector((s * 0.10, 0.12, 1.39)), Vector((0.0, 0.14, 1.28)), Vector((-s * 0.10, yb + 0.02, 1.215))]
        ribbon(bm, ctrl, 0.026, 0.006, 48)
    zband = 1.215
    ctrl = [studs[2] + Vector((0, 0.01, 0)), Vector((0.135, -0.09, zband)), Vector((0.165, 0.0, zband)), Vector((0.13, 0.10, zband)),
            Vector((0.0, 0.135, zband)), Vector((-0.13, 0.10, zband)), Vector((-0.165, 0.0, zband)), Vector((-0.135, -0.09, zband)), studs[3] + Vector((0, 0.01, 0))]
    ribbon(bm, ctrl, 0.03, 0.0065, 64)
    paint(bm, "Leather")
    ob = join("SM_Cardiophylax", [ob, new_obj("card_detail", bm)])
    return finish(ob)


# ================================================================ belt (broad) and subligaculum
def belt_wide():
    """A broad belt (balteus) over the loincloth's knot, with rolled edges; the subligaculum below, and its front
    fold hanging over the belt-line (retiarius; also secutor and provocator: 'a folded loincloth held by a broad
    belt')."""
    zp = J["pelvis"].z
    torso = lambda i: abs(VERTS[i].x) < 0.21 and abs(VERTS[i].y - J["pelvis"].y) < 0.18
    z0, z1 = zp + 0.012, zp + 0.125
    def edge(i):
        z = VERTS[i].z
        return 0.004 * (math.exp(-((z - z0 - 0.006) / 0.006) ** 2) + math.exp(-((z - z1 + 0.006) / 0.006) ** 2))
    b = conform("BeltW", lambda i: torso(i) and z0 < VERTS[i].z < z1, 0.015, 0.005, edge, smooth=3, target=2600, mat="Belt")
    crotch = min(v.z for v in VERTS if abs(v.x) < 0.02 and abs(v.y - J["pelvis"].y) < 0.12 and v.z < zp)
    cloth = conform("ClothW", lambda i: torso(i) and crotch - 0.012 + 1.25 * abs(VERTS[i].x) ** 1.15 < VERTS[i].z < zp + 0.03, 0.009, 0.004, smooth=4, target=3000, mat="Linen")
    # the front fold: a flap from under the belt to below the crotch, standing off the body, softly pleated
    bm = bmesh.new()
    nu, nv = 10, 12
    G = []
    for iv in range(nv + 1):
        t = iv / nv
        z = zp + 0.02 - (zp + 0.02 - (crotch - 0.035)) * t
        w = 0.085 - 0.030 * t
        row = []
        for iu in range(nu + 1):
            s = -1 + 2 * iu / nu
            x = s * w
            hit = BODY_BVH.ray_cast(Vector((x, -0.6, z)), Vector((0, 1, 0)))
            y = hit[0].y - 0.022 if hit[0] else 1.0
            if G:
                y = min(y, G[-1][iu].y + 0.004)       # cloth hangs: it does not follow the body back in
            row.append(Vector((x, y - 0.004 * math.cos(3 * math.pi * s) * t, z)))
        G.append(row)
    # stiffen across so it hangs as cloth, not skin
    for _ in range(4):
        for iv in range(1, nv + 1):
            ys = [p.y for p in G[iv]]
            for iu in range(1, nu):
                G[iv][iu].y = min(0.5 * ys[iu] + 0.25 * (ys[iu - 1] + ys[iu + 1]), ys[iu])
    V = [[bm.verts.new(p) for p in row] for row in G]
    for iv in range(nv):
        for iu in range(nu):
            bm.faces.new([V[iv][iu], V[iv][iu + 1], V[iv + 1][iu + 1], V[iv + 1][iu]])
    flip_out(bm, Vector((0, 0.1, zp - 0.1)))
    flap = new_obj("flap", bm, "Linen")
    solidify(flap, 0.004)
    bevel(flap, 0.001)
    ob = join("SM_BeltWide", [b, cloth, flap])
    return finish(ob)


# ================================================================ left manica (retiarius)
def band_valleys(n, t0, t1, which):
    """Where along the bone the hollows between the padded bands are (bands()): the ties sit in them."""
    return [t0 + (t1 - t0) * (k + 0.5) / n for k in which]


def ties(name, a, b, ts, off, knot_dir, r=0.0028, mat="Leather", knot=True):
    """Thongs round a limb (bone a to b) at the fractions ts, lying off the skin by 'off', each with a knot and two
    short ends on the side knot_dir points to: what holds a padded sleeve, a legging or a greave on."""
    bm = bmesh.new()
    d = (b - a).normalized()
    u, v = frame_of(d)

    def out(c, w, o):
        # the limb's skin seen from its bone, in the direction w, and o further out
        w = (w - d * w.dot(d)).normalized()
        hit = BODY_BVH.ray_cast(c, w, 0.25)
        return (hit[0] if hit[0] is not None else c + w * 0.05) + w * o, w
    for t in ts:
        c = a + (b - a) * t
        pts = [out(c, u * math.cos(2 * math.pi * j / 28) + v * math.sin(2 * math.pi * j / 28), off)[0] for j in range(28)]
        for _ in range(2):                    # even out the ring
            pts = [0.5 * pts[j] + 0.25 * (pts[j - 1] + pts[(j + 1) % 28]) for j in range(28)]
        tube(bm, pts, r, 5, closed=True, squash=0.55, ups=[d] * 28)
        if knot:
            k0, w = out(c, knot_dir, off + r)
            bead(bm, k0, d, 0.0075, 0.0055, 8, 4)
            down = Vector((0, 0, -1))
            for s in (1, -1):
                e1 = k0 + d * s * 0.012 + w * 0.002
                e2 = out(c + d * s * 0.030 + down * 0.012, knot_dir + down * 0.25, off + 0.001)[0]
                e3 = out(c + d * s * 0.040 + down * 0.035, knot_dir + down * 0.55, off)[0]
                tube(bm, [k0, e1, e2, e3], [r, r, r * 0.9, r * 0.7], 5)
    return new_obj(name, bm, mat)


def manica_left():
    UA, LA, HA = J["upperarm_l"], J["lowerarm_l"], J["hand_l"]
    a = conform("SM_ManicaUpperL", around_bone(UA, LA, 0.10, 0.93, 0.085), 0.010, 0.004, bands(UA, LA, 7, 0.006, 0.10, 0.93), target=3600, mat="Quilt")
    b = conform("SM_ManicaLowerL", around_bone(LA, HA, 0.05, 0.86, 0.07), 0.009, 0.004, bands(LA, HA, 8, 0.005, 0.05, 0.86), target=3600, mat="Quilt")
    a = join("SM_ManicaUpperL", [a, ties("tie", UA, LA, band_valleys(7, 0.10, 0.93, (1, 3, 5)), 0.017, Vector((1, 0, 0)))])
    b = join("SM_ManicaLowerL", [b, ties("tie", LA, HA, band_valleys(8, 0.05, 0.86, (1, 4, 6)), 0.015, Vector((1, 0, 0)))])
    return finish(a), finish(b)


# ================================================================ weapons (grip at the origin, business end +X)
def grip_wrap(bm, x0, x1, r, n=7):
    """A leather or cord binding: a little thicker than the shaft, ridged."""
    prof = []
    for k in range(n * 2 + 1):
        x = x0 + (x1 - x0) * k / (n * 2)
        prof.append(Vector((x, 0, 0)))
    tube(bm, prof, [r * (1.08 + 0.05 * (k % 2)) for k in range(len(prof))], 12)


def trident():
    """About a man's height (1.80 m here); three barbed prongs 21.6 cm long, 5 cm apart (the Ephesus harbour
    trident and the wounds it matches). Origin at the rear (right) hand's grip, 12 cm from the butt; the forward
    (left) hand's grip at +0.60 m. Prongs spread along Blender Y (Unreal Y), like a gladius' edges."""
    bm = bmesh.new()
    xb, xs = -0.12, 1.43
    tube(bm, [Vector((xb + 0.02, 0, 0)), Vector((0.5, 0, 0)), Vector((xs, 0, 0))], [0.0145, 0.0142, 0.0135], 14)
    paint(bm, "Wood")
    tube(bm, [Vector((xb, 0, 0)), Vector((xb + 0.008, 0, 0)), Vector((xb + 0.05, 0, 0))], [0.009, 0.0155, 0.0152], 14)   # butt ferrule
    paint(bm, "Iron")
    grip_wrap(bm, -0.06, 0.06, 0.0145)
    grip_wrap(bm, 0.54, 0.66, 0.0142)
    paint(bm, "Leather")
    tube(bm, [Vector((xs - 0.04, 0, 0)), Vector((xs + 0.05, 0, 0)), Vector((xs + 0.065, 0, 0))], [0.0155, 0.0135, 0.010], 14)   # socket
    xh = xs + 0.065
    sp = 0.05
    # the bow joining the prongs
    bow = [Vector((xh + 0.04 * (abs(t) ** 1.6), -sp * t, 0)) for t in [x / 6 for x in range(-6, 7)]]
    tube(bm, bow, [0.0075 + 0.002 * (1 - abs(t / 6)) for t in range(-6, 7)], 8)
    L = 0.216
    for s in (-1, 0, 1):
        x0 = xh + (0.04 if s else 0.0)
        top = xh + 0.04 + L - 0.04 if s else xh + L
        pts = [Vector((x0 + (top - x0) * k / 10, -sp * s, 0)) for k in range(11)]
        rad = [0.0062 - 0.0045 * (k / 10) ** 1.4 for k in range(11)]
        rad[-1] = 0.0004
        tube(bm, pts, rad, 6)
        # a barb near the point, bent back
        b0 = Vector((top - 0.035, -sp * s, 0))
        dirb = Vector((-0.022, -0.010 * (s if s else 1), 0))
        tube(bm, [b0 + Vector((0.008, 0, 0)), b0 + dirb], [0.0035, 0.0004], 5)
        if s == 0:
            tube(bm, [b0 + Vector((0.008, 0, 0)), b0 + Vector((-0.022, 0.010, 0))], [0.0035, 0.0004], 5)
    ob = new_obj("SM_Trident", bm, "Iron")
    return finish(ob, 50)


PUGIO_BLADE = 0.28


def ease01(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def pugio_hilt(bm):
    # grip with its central swelling, pommel and guard
    lathe(bm, [(-0.058, 0.0), (-0.058, 0.020), (-0.052, 0.024), (-0.046, 0.020), (-0.044, 0.013), (-0.022, 0.014),
               (0.0, 0.019), (0.022, 0.014), (0.040, 0.013), (0.042, 0.0)], 14)
    paint(bm, "Grip")
    # the guard: a flat lozenge plate
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((0.048, 0, 0)) @ Matrix.Diagonal((0.012, 0.072, 0.016, 1)))
    paint(bm, "Bronze")


def pugio_width(x):
    u = (x - 0.054) / PUGIO_BLADE
    w = 0.026 - 0.008 * math.sin(math.pi * min(u / 0.8, 1.0)) ** 1.2 if u < 0.80 else 0.018 * max(0.0, 1 - (u - 0.80) / 0.20) ** 0.9
    return max(w, 0.0004)


def pugio():
    """A long straight dagger (the retiarius' last weapon; the hoplomachus' second): a waisted, midribbed blade 28 cm
    long (gladiator_kit.md: 'the Pompeii daggers have blades of about 30 cm') and 5 cm wide at the shoulders, the
    edges ground to a bevel each side of the rib (Steel), a broad guard, a grip swelling in the middle, a disc
    pommel. Grip centre at the origin, blade +X, edges along Blender Y. (Before 2026-12-16: a 22 cm blade.)"""
    bm = bmesh.new()
    pugio_hilt(bm)
    xs = [0.054 + PUGIO_BLADE * k / 18 for k in range(19)]
    secs = []
    for x in xs:
        u = (x - 0.054) / PUGIO_BLADE
        w, t = pugio_width(x), max(0.0042 * (1 - 0.6 * u), 0.0004)
        top = [(w, 0.0), (w * 0.62, t * 0.42), (w * 0.13, t * 0.92), (0.0, t), (-w * 0.13, t * 0.92), (-w * 0.62, t * 0.42)]
        secs.append(top + [(-w, 0.0)] + [(a, -b) for a, b in reversed(top[1:])])
    mats = ["Steel", "Iron", "Iron", "Iron", "Iron", "Steel", "Steel", "Iron", "Iron", "Iron", "Iron", "Steel"]
    loft(bm, [Vector((x, 0, 0)) for x in xs], Vector((0, 0, 1)), secs, mats)
    ob = new_obj("SM_Pugio", bm, "Iron")
    return finish_blade(ob, 35, 8)


def pugio_sheathed():
    """The pugio in its sheath, worn at the belt (the hoplomachus across the back, the retiarius at the right hip):
    the hilt as on the dagger, the sheath a flat oval of wood under leather, 6 cm wide at the mouth, closing round
    the blade's waisted outline, bronze bands at the mouth and twice down it and a knob at the tip (the chape).
    Grip centre at the origin, the sheath along +X, its flats facing Blender +-Z."""
    bm = bmesh.new()
    pugio_hilt(bm)
    xs = [0.054 + (PUGIO_BLADE + 0.012) * k / 18 for k in range(19)]
    secs = []
    for x in xs:
        u = (x - 0.054) / (PUGIO_BLADE + 0.012)
        w = pugio_width(min(x, 0.054 + PUGIO_BLADE * 0.97)) + 0.005
        w = max(w * (1.0 - ease01((u - 0.92) / 0.08) * 0.75), 0.004)
        t = 0.0085 - 0.003 * u
        secs.append([(w * math.cos(2 * math.pi * j / 12), t * math.sin(2 * math.pi * j / 12)) for j in range(12)])
    loft(bm, [Vector((x, 0, 0)) for x in xs], Vector((0, 0, 1)), secs, ["Leather"] * 12, tip=True)
    for x0, x1 in ((0.054, 0.068), (0.125, 0.133), (0.215, 0.222)):
        xm = 0.5 * (x0 + x1)
        w = pugio_width(xm) + 0.0058
        t = 0.0085 - 0.003 * (xm - 0.054) / PUGIO_BLADE + 0.0008
        ring = [Vector((xm, w * math.cos(2 * math.pi * j / 16), t * math.sin(2 * math.pi * j / 16))) for j in range(16)]
        tube(bm, ring, 0.5 * (x1 - x0) if x1 - x0 < 0.01 else 0.0035, 6, closed=True)
    bead(bm, Vector((0.054 + PUGIO_BLADE + 0.012, 0, 0)), Vector((1, 0, 0)), 0.009, 0.010, 10, 5)
    paint(bm, "Bronze")
    ob = new_obj("SM_PugioSheathed", bm, "Leather")
    return finish(ob, 38)


def hasta():
    """A light thrusting spear, 1.95 m: an ash shaft 2.6 cm thick, a socketed leaf-shaped head 25 cm long, a butt
    spike. Origin at the right hand's grip, 65 cm from the butt (the low guard of fighting.md)."""
    bm = bmesh.new()
    xb, xs = -0.65, 1.07
    tube(bm, [Vector((xb + 0.05, 0, 0)), Vector((0.0, 0, 0)), Vector((xs, 0, 0))], [0.0128, 0.0130, 0.0122], 14)
    paint(bm, "Wood")
    grip_wrap(bm, -0.07, 0.07, 0.013)
    paint(bm, "Leather")
    # butt spike
    tube(bm, [Vector((xb, 0, 0)), Vector((xb + 0.03, 0, 0)), Vector((xb + 0.07, 0, 0))], [0.002, 0.0105, 0.0138], 12)
    # socket, then the blade
    tube(bm, [Vector((xs - 0.03, 0, 0)), Vector((xs + 0.05, 0, 0)), Vector((xs + 0.075, 0, 0))], [0.0142, 0.0115, 0.0075], 12)
    x0 = xs + 0.07
    xs_ = [x0 + 0.18 * k / 16 for k in range(17)]
    wd = [max(0.0005, 0.034 * math.sin(math.pi * min(1, ((x - x0) / 0.18) ** 0.62 * 1.0)) ** 0.9) for x in xs_]
    wd[0] = 0.008
    secs = []
    for x, w in zip(xs_, wd):
        t = max(0.0006, 0.0065 * (1 - (x - x0) / 0.18) + 0.001)
        top = [(w, 0.0), (w * 0.55, t * 0.35), (w * 0.12, t * 0.55), (0.0, t), (-w * 0.12, t * 0.55), (-w * 0.55, t * 0.35)]
        secs.append(top + [(-w, 0.0)] + [(a, -b) for a, b in reversed(top[1:])])
    loft(bm, [Vector((x, 0, 0)) for x in xs_], Vector((0, 0, 1)), secs,
         ["Steel", "Iron", "Iron", "Iron", "Iron", "Steel", "Steel", "Iron", "Iron", "Iron", "Iron", "Steel"])
    ob = new_obj("SM_Hasta", bm, "Iron")
    return finish_blade(ob, 35, 10)


# ================================================================ the net: folded in the hand, and thrown
def net_folded():
    """The net gathered for the cast: a bunched neck in the right fist (along X, the weapon frame's grip), the mass
    hanging below (-Z) and a little behind (-X), its weighted rim gathered at the bottom. Weapon frame, fist at the
    origin."""
    bm = bmesh.new()
    nt, nr = 18, 24
    L = 0.46
    rows = []
    centre = lambda t: Vector((-0.05 * t ** 1.5, 0.01 * math.sin(2 * t), -L * t))
    for k in range(nt + 1):
        t = k / nt
        r = 0.022 + 0.10 * math.sin(math.pi * min(1.0, t * 0.85)) ** 0.8 * (0.55 + 0.45 * t)
        row = []
        for j in range(nr):
            a = 2 * math.pi * j / nr
            fold = 1 + 0.22 * t * math.sin(7 * a + 5 * t) + 0.08 * math.sin(3 * a - 2 * t)
            row.append(bm.verts.new(centre(t) + Vector((math.cos(a) * r * fold, math.sin(a) * r * fold * 0.85, 0))))
        rows.append(row)
    for k in range(nt):
        for j in range(nr):
            bm.faces.new([rows[k][j], rows[k][(j + 1) % nr], rows[k + 1][(j + 1) % nr], rows[k + 1][j]])
    flip_out(bm, lambda c: Vector((c.x * 0.0 - 0.02, 0, c.z)))
    sack = new_obj("SM_NetFolded", bm, "NetMesh")
    solidify(sack, 0.008)
    bm = bmesh.new()
    # the gathered neck through the fist
    tube(bm, [Vector((0.055, 0, 0.004)), Vector((0.02, 0, 0.0)), Vector((-0.02, 0, -0.004)), Vector((-0.03, 0, -0.03)), centre(0.08)],
         [0.010, 0.017, 0.018, 0.019, 0.022], 10)
    # cords over the bundle: two families of helices
    for fam in (1, -1):
        for c in range(9):
            pts = []
            for k in range(2, nt + 1):
                t = k / nt
                a = 2 * math.pi * c / 9 + fam * 2.4 * t
                r = 0.022 + 0.10 * math.sin(math.pi * min(1.0, t * 0.85)) ** 0.8 * (0.55 + 0.45 * t)
                fold = 1 + 0.22 * t * math.sin(7 * a + 5 * t) + 0.08 * math.sin(3 * a - 2 * t)
                pts.append(centre(t) + Vector((math.cos(a) * (r * fold + 0.004), math.sin(a) * (r * fold * 0.85 + 0.004), 0)))
            tube(bm, pts, 0.0022, 4)
    paint(bm, "Rope")
    # the rim rope and lead weights, bunched at the bottom
    cb = centre(1.0)
    for w in range(14):
        a = 2 * math.pi * w / 14
        r = 0.075 + 0.02 * math.sin(3 * a)
        p = cb + Vector((math.cos(a) * r, math.sin(a) * r * 0.85, -0.012 - 0.025 * (0.5 + 0.5 * math.sin(2 * a + 1))))
        bead(bm, p, Vector((-math.sin(a), math.cos(a), 0.3)), 0.017, 0.010, 8, 4)
    ob = join("SM_NetFolded", [sack, new_obj("netf_detail", bm, "Lead")])
    return finish(ob, 50)


def net_spread():
    """The net in flight, opening: 3 m round when flat, here a bell about 2.1 m across and 0.7 m deep, the rim
    scalloped between 24 lead weights, a perimeter rope with its ends trailing back to the thrower (-X; cut short).
    Origin at the middle of the rim's circle, the crown up (+Z), flying +X."""
    bm = bmesh.new()
    Rrim, h, rings, nrad = 1.05, 0.72, 12, 36
    NW = 24

    def P(s, phi):
        # s: 0 at the crown to 1 at the rim; a quarter-ellipse bell, the rim sagging at the weights
        rr = Rrim * math.sin(s * math.pi / 2)
        z = h * math.cos(s * math.pi / 2) - (0.05 * math.cos(NW * phi) + 0.06) * s ** 3 + 0.05 * math.sin(3 * phi + 0.7) * s ** 2
        rr *= 1 + 0.035 * math.sin(2 * phi) * s
        return Vector((rr * math.cos(phi), rr * math.sin(phi), z))
    # radial cords: 18 from the crown, 36 from half way out
    for j in range(nrad):
        phi = 2 * math.pi * j / nrad
        k0 = 0 if j % 2 == 0 else rings // 2
        tube(bm, [P(k / rings, phi) for k in range(k0, rings + 1)], 0.0035, 3, cap=False)
    # ring cords
    for k in range(1, rings):
        s = k / rings
        n = nrad if k >= rings // 2 else nrad // 2
        tube(bm, [P(s, 2 * math.pi * j / n) for j in range(n)], 0.0035, 3, closed=True)
    # perimeter rope and lead weights
    rim = [P(1.0, 2 * math.pi * j / 96) for j in range(96)]
    tube(bm, rim, 0.0065, 6, closed=True)
    paint(bm, "Rope")
    for w in range(NW):
        phi = 2 * math.pi * w / NW
        p = P(1.0, phi) - Vector((0, 0, 0.012))
        bead(bm, p, Vector((-math.sin(phi), math.cos(phi), 0)), 0.019, 0.011, 8, 4)
    paint(bm, "Lead")
    # the rope's two ends, trailing back
    r0 = P(1.0, math.pi)
    tube(bm, [r0, r0 + Vector((-0.2, 0.02, -0.05)), r0 + Vector((-0.45, 0.03, -0.08)), r0 + Vector((-0.7, 0.02, -0.08))], 0.0065, 6)
    ob = new_obj("SM_NetSpread", bm, "Rope")
    return finish(ob, 50)


# ================================================================ shields (middle of the face at the origin, face +X)
def dome_x(bm, rx, ry, seg, rings):
    """A dome facing +X on the YZ plane (a shield boss), closed at its tip."""
    rows = []
    for k in range(rings):
        a = (math.pi / 2) * k / rings
        rows.append([bm.verts.new(Vector((rx * math.sin(a), ry * math.cos(a) * math.cos(2 * math.pi * j / seg), ry * math.cos(a) * math.sin(2 * math.pi * j / seg)))) for j in range(seg)])
    tip = bm.verts.new(Vector((rx, 0, 0)))
    for k in range(rings - 1):
        for j in range(seg):
            bm.faces.new([rows[k][j], rows[k][(j + 1) % seg], rows[k + 1][(j + 1) % seg], rows[k + 1][j]])
    for j in range(seg):
        bm.faces.new([rows[-1][j], rows[-1][(j + 1) % seg], tip])


def shield_board(name, outline, depth_fn, thick, rim_r, rings=10, face_mat="ShieldFace"):
    bm = bmesh.new()
    V = disc_rings(bm, outline, rings, lambda u, v: Vector((depth_fn(u, v), u, v)))
    flip_out(bm, Vector((-1, 0, 0)))
    ob = new_obj(name, bm, face_mat)
    solidify(ob, thick)
    bevel(ob, 0.0015)
    if face_mat == "ShieldFace":
        for p in ob.data.polygons:             # the board's back and edge: bare wood
            if p.normal.x < 0.25:
                p.material_index = MAT_INDEX["Wood"]
    bm = bmesh.new()
    tube(bm, [Vector((depth_fn(u, v) - thick * 0.4, u, v)) for u, v in outline], rim_r, 8, closed=True)
    paint(bm, "Bronze")
    return ob, bm


def provocator_scutum():
    """Concave rectangular scutum, smaller than the murmillo's: 0.62 x 0.90 m (est.), curved 9 cm across, rounded
    corners, a bronze-bound edge, a central boss and a spine, the grip behind the boss."""
    W, H, sag = 0.62, 0.90, 0.09
    outline = rounded_rect(W, H, 0.05, 10, 5)
    dep = lambda u, v: -sag * (2 * u / W) ** 2
    ob, bm = shield_board("SM_ProvocatorScutum", outline, dep, 0.014, 0.010)
    tube(bm, [Vector((0.004, 0, -H / 2 + 0.05)), Vector((0.006, 0, -0.07)), Vector((0.006, 0, 0.07)), Vector((0.004, 0, H / 2 - 0.05))], 0.008, 8)
    paint(bm, "ShieldFace")
    # boss: a low dome on a round plate
    dome_x(bm, 0.045, 0.065, 24, 7)
    tube(bm, [Vector((0.002, 0.068 * math.sin(2 * math.pi * j / 32), 0.068 * math.cos(2 * math.pi * j / 32))) for j in range(32)], 0.004, 6, closed=True)
    paint(bm, "Bronze")
    # grip, behind
    tube(bm, [Vector((-0.016, -0.06, 0)), Vector((-0.045, -0.05, 0)), Vector((-0.05, 0.0, 0)), Vector((-0.045, 0.05, 0)), Vector((-0.016, 0.06, 0))], 0.011, 8)
    det = new_obj("sc_detail", bm, "Leather")
    ob = join("SM_ProvocatorScutum", [ob, det])
    return finish(ob)


def parma():
    """The hoplomachus' small round, strongly convex bronze shield: 44 cm across (40-50, est.), domed 7 cm, a rolled
    rim, two raised rings; behind, an arm band and a hand grip (the dagger is held in this hand too)."""
    R, depth = 0.22, 0.07
    outline = [(R * math.cos(2 * math.pi * i / 48), R * math.sin(2 * math.pi * i / 48)) for i in range(48)]
    dep = lambda u, v: -depth * ((u * u + v * v) / (R * R))
    ob, bm = shield_board("SM_Parma", outline, dep, 0.005, 0.0085, 12, face_mat="Bronze")
    for rr in (0.62, 0.30):
        tube(bm, [Vector((dep(rr * u, rr * v) + 0.0008, rr * u, rr * v)) for u, v in outline], 0.0024, 5, closed=True)
    bead(bm, Vector((0.0, 0, 0)), Vector((1, 0, 0)), 0.010, 0.022, 12, 5)
    paint(bm, "Bronze")
    # One grip behind the boss, a bar across like the other shields' (5 cm behind the face's middle): the arena's
    # figure holds every shield by the fist behind its middle. (The first model had an arm band at the middle and a
    # hand grip 15 cm to the right, as on a hoplite's shield; no fist ever reached that grip.)
    tube(bm, [Vector((-0.012, -0.06, 0)), Vector((-0.045, -0.05, 0)), Vector((-0.05, 0.0, 0)), Vector((-0.045, 0.05, 0)), Vector((-0.012, 0.06, 0))], 0.011, 8)
    ob = join("SM_Parma", [ob, new_obj("parma_detail", bm, "Leather")])
    return finish(ob)



# ================================================================ hoplomachus greaves: shin greave and thigh guard
def hopl_greaves():
    """'A pair of high greaves reaching to mid-thigh' over quilted leggings (Wikipedia: Hoplomachus; Junkelmann).
    The record gives the reach, not the construction; a rigid one-piece greave over a bending knee would cut
    into the thigh, so each is made as two parts that overlap over the knee: a shin greave with a raised knee
    boss, ankle to above the knee (calf_*), and a thigh guard from the knee to mid-thigh over the legging (thigh_*)."""
    out = []
    for side in ("l", "r"):
        C, F, T = J["calf_" + side], J["foot_" + side], J["thigh_" + side]
        hit = BODY_BVH.ray_cast(Vector((C.x, -0.6, C.z + 0.012)), Vector((0, 1, 0)))
        knee = hit[0]
        ridges = bands(C, F, 3, 0.003, -0.16, 0.92)
        def shin_band(i, knee=knee, ridges=ridges, C=C, F=F):
            t, _ = seg_param(VERTS[i], C, F)
            over = 0.010 * max(0.0, min(1.0, (0.06 - t) / 0.08))      # stands off the legging's lower edge
            return ridges(i) + 0.010 * math.exp(-((VERTS[i] - knee).length / 0.04) ** 2) + over
        a = conform("SM_HoplGreave" + side.upper(), around_bone(C, F, -0.17, 0.92, 0.11, front=-0.25), 0.013, 0.004, shin_band, smooth=4, target=3600)
        b = conform("SM_HoplGreaveThigh" + side.upper(), around_bone(T, C, 0.48, 0.99, 0.15, front=-0.10), 0.027, 0.004, bands(T, C, 2, 0.003, 0.48, 0.99), smooth=5, target=3000)
        bevel(a, 0.001, 1)
        bevel(b, 0.001, 1)
        sx = Vector((1 if side == "l" else -1, 0, 0))
        a = join(a.name, [a, ties("strap", C, F, (0.20, 0.54, 0.86), 0.0145, sx, 0.005, knot=False)])
        b = join(b.name, [b, ties("strap", T, C, (0.60, 0.88), 0.020, sx, 0.005, knot=False)])
        out += [finish(a), finish(b)]
    return out


# ================================================================ leg wraps
def fasciae():
    """Fasciae: padded linen wrapped round the lower leg from under the knee to the ankle, tied below the knee and
    above the ankle; worn under a greave and on the leg that has none (Junkelmann: padded wrappings and gaiters,
    leather straps tied below the knee). The feet stay bare here."""
    out = []
    for side in ("l", "r"):
        C, F = J["calf_" + side], J["foot_" + side]
        sx = Vector((1 if side == "l" else -1, 0, 0))
        def turns(i, C=C, F=F):
            t, off = seg_param(VERTS[i], C, F)
            a = math.atan2(off.x, -off.y)
            return 0.0022 * (0.5 + 0.5 * math.cos(2 * math.pi * ((t - 0.10) / 0.83 * 9 + a / (2 * math.pi))))     # the wrap climbs as it goes round
        w = conform("SM_Fascia" + side.upper(), around_bone(C, F, 0.10, 0.93, 0.14), 0.0075, 0.003, turns, smooth=2, target=3600, mat="Quilt")
        w = join(w.name, [w, ties("tie", C, F, (0.135, 0.90), 0.0125, sx, 0.0024)])
        out.append(finish(w))
    return out


# ================================================================ remakes of the flat murmillo/thraex kit (bl_kit.py's shapes, smooth, bevelled)
def remake_limbs():
    out = []
    UA, LA, HA = J["upperarm_r"], J["lowerarm_r"], J["hand_r"]
    out.append(conform("SM_ManicaUpper2", around_bone(UA, LA, 0.16, 0.93, 0.085), 0.010, 0.004, bands(UA, LA, 7, 0.006, 0.16, 0.93), target=3600, mat="Quilt"))
    out.append(conform("SM_ManicaLower2", around_bone(LA, HA, 0.05, 0.86, 0.07), 0.009, 0.004, bands(LA, HA, 8, 0.005, 0.05, 0.86), target=3600, mat="Quilt"))
    straps = {"SM_ManicaUpper2": ties("tie", UA, LA, band_valleys(7, 0.16, 0.93, (1, 3, 5)), 0.017, Vector((-1, 0, 0))),
              "SM_ManicaLower2": ties("tie", LA, HA, band_valleys(8, 0.05, 0.86, (1, 4, 6)), 0.015, Vector((-1, 0, 0)))}
    for side in ("l", "r"):
        C, F, T = J["calf_" + side], J["foot_" + side], J["thigh_" + side]
        sx = Vector((1 if side == "l" else -1, 0, 0))
        out.append(conform("SM_GreaveHigh%s2" % side.upper(), around_bone(C, F, -0.14, 0.92, 0.095, front=-0.25), 0.012, 0.004,
                           bands(C, F, 3, 0.003, -0.14, 0.92), target=3000))
        straps[out[-1].name] = ties("strap", C, F, (0.18, 0.52, 0.84), 0.0145, sx, 0.005, knot=False)
        out.append(conform("SM_Legging%s2" % side.upper(), around_bone(T, C, 0.22, 0.9, 0.13), 0.011, 0.004, bands(T, C, 9, 0.005, 0.22, 0.9), target=4400, mat="Quilt"))
        straps[out[-1].name] = ties("tie", T, C, band_valleys(9, 0.22, 0.9, (0, 4, 8)), 0.018, sx)
    C, F = J["calf_l"], J["foot_l"]
    out.append(conform("SM_GreaveLowL2", around_bone(C, F, 0.14, 0.92, 0.095, front=-0.3), 0.012, 0.004, bands(C, F, 2, 0.003, 0.14, 0.92), target=2400))
    straps[out[-1].name] = ties("strap", C, F, (0.24, 0.56, 0.86), 0.0145, Vector((1, 0, 0)), 0.005, knot=False)
    done = []
    for o in out:
        if o.data.polygons[0].material_index == MAT_INDEX["Bronze"]:
            bevel(o, 0.001, 1)
        name = o.name
        done.append(finish(join(name, [o, straps[name]])))
    return done


def remake_belt():
    zp = J["pelvis"].z
    torso = lambda i: abs(VERTS[i].x) < 0.20 and abs(VERTS[i].y - J["pelvis"].y) < 0.17
    belt = conform("Belt2", lambda i: torso(i) and zp + 0.02 < VERTS[i].z < zp + 0.10, 0.013, 0.006, smooth=2, target=2400, mat="Belt")
    crotch = min(v.z for v in VERTS if abs(v.x) < 0.02 and abs(v.y - J["pelvis"].y) < 0.12 and v.z < zp)
    cloth = conform("Cloth2", lambda i: torso(i) and crotch - 0.01 + 0.75 * abs(VERTS[i].x) < VERTS[i].z < zp + 0.04, 0.008, 0.004, smooth=3, target=3800, mat="Linen")
    for o in (belt, cloth):
        bevel(o, 0.001, 1)
    return [finish(join("SM_Belt2", [belt, cloth]))]


def fin(bm, bases, tops, half):
    lt, rt = [], []
    for b, t in zip(bases, tops):
        for p in (b, t):
            lt.append(bm.verts.new(p + Vector((half, 0, 0))))
            rt.append(bm.verts.new(p + Vector((-half, 0, 0))))
    for k in range(len(bases) - 1):
        a0, a1, b0, b1 = 2 * k, 2 * k + 1, 2 * k + 2, 2 * k + 3
        bm.faces.new([lt[a0], lt[b0], lt[b1], lt[a1]])
        bm.faces.new([rt[a1], rt[b1], rt[b0], rt[a0]])
        bm.faces.new([lt[a1], lt[b1], rt[b1], rt[a1]])


def sag(c, R, phi_deg, lift=0.0):
    ph = math.radians(phi_deg)
    return Vector((0, c.y - (R.y + lift) * math.sin(ph), c.z + (R.z + lift) * math.cos(ph)))


def fish_crest(top, R, c):
    n = 18
    bases, tops = [], []
    for k in range(n + 1):
        u = k / n
        phi = 50 - 125 * u
        b = sag(c, R, phi, -0.004)
        h = 0.025 + 0.12 * math.sin(math.pi * min(1.0, u * 1.1)) ** 0.7 * (0.55 + 0.45 * u)
        out = Vector((0, -math.sin(math.radians(phi)) * 0.35, 1)).normalized()
        bases.append(b)
        tops.append(b + out * h)
    bm = bmesh.new()
    fin2(bm, bases, tops, 0.006)
    ob = new_obj("crest", bm)
    bevel(ob, 0.0015, 1)
    bm = bmesh.new()
    for k in range(2, n - 1, 2):
        tube(bm, [bases[k], bases[k] + (tops[k] - bases[k]) * 0.95], 0.0035, 6)
    tube(bm, tops, 0.006, 8)
    paint(bm, "Bronze")
    # the plume the crest box carried: a comb of horsehair standing along its top, falling a little behind
    outs = [(t - b).normalized() for b, t in zip(bases, tops)]
    path = tops[1:] + [tops[-1] + Vector((0, 0.03, -0.03)), tops[-1] + Vector((0, 0.05, -0.075))]
    ou = outs[1:] + [outs[-1], outs[-1]]
    rad = [0.016 + 0.030 * math.sin(math.pi * min(1.0, 0.08 + 0.92 * k / (len(path) - 1))) ** 0.6 for k in range(len(path))]
    comb = [p + o * r * 0.8 for p, o, r in zip(path, ou, rad)]
    tube(bm, comb, rad, 12, ups=ou, squash=0.32, lump=lambda k, j: 1.0 + 0.08 * math.sin(4 * 2 * math.pi * j / 12 + k * 1.7) + 0.05 * math.sin(k * 2.3))
    paint(bm, "Horsehair")
    return [ob, new_obj("crest_ribs", bm)]


def griffin_crest(top, R, c):
    pts, rad, bases = [], [], []
    for k in range(17):
        u = k / 16
        phi = -75 + 120 * u
        lift = 0.012 + 0.11 * u ** 1.5
        pts.append(sag(c, R, phi, lift) + Vector((0, -0.02 * u ** 2, 0.03 * u ** 2)))
        bases.append(sag(c, R, phi, -0.004))
        rad.append(0.010 + 0.011 * math.sin(math.pi * u))
    bm = bmesh.new()
    tube(bm, pts, rad, 10)
    h = pts[-1]
    d = (pts[-1] - pts[-2]).normalized()
    head = [h, h + d * 0.03 + Vector((0, 0, 0.012)), h + d * 0.06 + Vector((0, 0, 0.004)), h + d * 0.075 + Vector((0, 0, -0.022))]
    tube(bm, head, [0.022, 0.019, 0.011, 0.002], 10)
    tube(bm, [h + Vector((0, 0.012, 0.012)), h + Vector((0, 0.045, 0.05))], [0.008, 0.002], 6)
    ob = new_obj("crest", bm)
    bm = bmesh.new()
    fin2(bm, bases[3:], [p - Vector((0, 0, 0.004)) for p in pts[3:]], 0.004)
    return [ob, new_obj("fin", bm)]


def helmet2(name, brim_out, brim_back, crest):
    """bl_kit.py's helmet(): bowl, brim, a shell down to the jaw open in front, a grille visor; here bevelled, the
    brim's edge rolled, the lower shell's edge rolled, smooth."""
    obs = []
    g = 0.022
    R = Vector((HR.x + g, HR.y + g, HR.z + g))
    c = HC.copy()
    zb = HC.z + 0.05 * HR.z
    fb = (zb - c.z) / R.z
    bm = bmesh.new()
    ellipsoid(bm, c, R, 32, 14, fb, 1.0)
    ob = new_obj(name + "_bowl", bm)
    solidify(ob, 0.006)
    bevel(ob, 0.0015, 1)
    obs.append(ob)
    bm = bmesh.new()
    seg = 40
    inner, outer, edge = [], [], []
    rb = math.cos(math.asin(max(-1, min(1, fb))))
    for j in range(seg):
        th = 2 * math.pi * j / seg
        back = 0.5 - 0.5 * math.cos(th)
        w = brim_out + (brim_back - brim_out) * back
        p0 = Vector((c.x + R.x * rb * math.sin(th), c.y - R.y * rb * math.cos(th), zb))
        d = Vector((math.sin(th) * R.x, -math.cos(th) * R.y, 0)).normalized()
        inner.append(bm.verts.new(p0 - d * 0.004))
        q = p0 + d * w - Vector((0, 0, 0.35 * w))
        outer.append(bm.verts.new(q))
        edge.append(q)
    for j in range(seg):
        bm.faces.new([inner[j], inner[(j + 1) % seg], outer[(j + 1) % seg], outer[j]])
    ob = new_obj(name + "_brim", bm)
    solidify(ob, 0.005, 0.0)
    obs.append(ob)
    bm = bmesh.new()
    tube(bm, edge, 0.0042, 6, closed=True)
    obs.append(new_obj(name + "_brimedge", bm))
    bm = bmesh.new()
    zlow = zchin - 0.035
    rows, open_deg = 6, 62
    grid = []
    for k in range(rows + 1):
        z = zb - (zb - zlow) * k / rows
        f = (z - c.z) / R.z
        rr = math.cos(math.asin(max(-1, min(1, f)))) if abs(f) < 1 else 0.0
        rr = max(rr, 0.82)
        flare = 1.0 + 0.10 * (k / rows) ** 2
        row = []
        for j in range(25):
            th = math.radians(open_deg + (360 - 2 * open_deg) * j / 24)
            back = 0.5 - 0.5 * math.cos(th)
            fl = 1.0 + (flare - 1.0) * back
            row.append(bm.verts.new(Vector((c.x + R.x * rr * fl * math.sin(th), c.y - R.y * rr * fl * math.cos(th), z))))
        grid.append(row)
    for k in range(rows):
        for j in range(24):
            bm.faces.new([grid[k][j], grid[k][j + 1], grid[k + 1][j + 1], grid[k + 1][j]])
    lowedge = [v.co.copy() for v in grid[-1]]
    flip_out(bm, lambda q: Vector((c.x, c.y, q.z)))
    ob = new_obj(name + "_shell", bm)
    solidify(ob, 0.005)
    bevel(ob, 0.0015, 1)
    obs.append(ob)
    bm = bmesh.new()
    tube(bm, [p + (p - Vector((c.x, c.y, p.z))).normalized() * -0.0025 for p in lowedge], 0.0038, 6)

    def at(th_deg, z, out=0.0):
        th = math.radians(th_deg)
        f = (z - c.z) / R.z
        rr = math.cos(math.asin(max(-1, min(1, f)))) if abs(f) < 1 else 0.0
        rr = max(rr, 0.82)
        return Vector((c.x + (R.x * rr + out) * math.sin(th), c.y - (R.y * rr + out) * math.cos(th), z))
    for k in range(13):
        th = -open_deg + 2 * open_deg * k / 12
        tube(bm, [at(th, zb - 0.002 - (zb - zlow) * u / 8) for u in range(9)], 0.0022, 6)
    for k in range(6):
        z = zb - (zb - zlow) * (k + 0.5) / 6
        tube(bm, [at(-open_deg + 2 * open_deg * u / 16, z, 0.001) for u in range(17)], 0.0022, 6)
    for th in (-open_deg, open_deg):
        tube(bm, [at(th, zb - (zb - zlow) * u / 8, 0.002) for u in range(9)], 0.006, 8)
    tube(bm, [at(-open_deg + 2 * open_deg * u / 16, zlow, 0.002) for u in range(17)], 0.006, 8)
    for side in (1, -1):
        feather(bm, at(side * 92, zb + 0.030, -0.004), side, 0.16)
    obs.append(new_obj(name + "_grille", bm))
    obs += crest(c + Vector((0, 0, R.z)), R, c)
    return [finish(join(name, obs))]


def hilt2(bm, guard_w):
    """bl_kit.py's hilt: grip 9.5 cm (here with finger ridges), a round pommel, a guard."""
    pts = [Vector((-0.05 + 0.095 * k / 16, 0, 0)) for k in range(17)]
    tube(bm, pts, [0.0155 + 0.0012 * math.cos(2 * math.pi * 4 * k / 16) for k in range(17)], 12)
    paint(bm, "Grip")                          # bone, turned with finger grooves
    lathe(bm, [(-0.078, 0.0), (-0.077, 0.008), (-0.073, 0.018), (-0.066, 0.0235), (-0.058, 0.021), (-0.051, 0.0145), (-0.049, 0.0)], 14)
    lathe(bm, [(0.044, 0.0), (0.044, guard_w * 0.85), (0.047, guard_w), (0.058, guard_w * 0.95), (0.062, guard_w * 0.75), (0.063, 0.0)], 14)
    paint(bm, "Wood")                          # pommel and guard


def loft(bm, centre, normal, sections, mats, tip=True):
    """A surface through cross sections along a centreline: sections[k] a closed loop of (across, normal) points (cm
    scale: metres) at centre[k], across = normal x the line's direction; mats[j] the material of the strip between
    loop points j and j+1. The first loop is capped; with tip, the last is drawn to a point."""
    rings = []
    n = len(centre)
    for k in range(n):
        d = (centre[min(k + 1, n - 1)] - centre[max(k - 1, 0)]).normalized()
        a = normal.cross(d).normalized()
        nn = d.cross(a).normalized()
        rings.append([bm.verts.new(centre[k] + a * u + nn * v) for u, v in sections[k]])
    m = len(rings[0])
    lay = bm.faces.layers.int.get("painted") or bm.faces.layers.int.new("painted")
    for k in range(n - 1):
        for j in range(m):
            f = bm.faces.new([rings[k][j], rings[k][(j + 1) % m], rings[k + 1][(j + 1) % m], rings[k + 1][j]])
            f.material_index = MAT_INDEX[mats[j]]
            f[lay] = 1
    f = bm.faces.new(list(reversed(rings[0])))
    f.material_index = MAT_INDEX[mats[0]]
    f[lay] = 1
    if tip:
        bmesh.ops.pointmerge(bm, verts=rings[-1], merge_co=sum((v.co for v in rings[-1]), Vector()) / m)
    return rings


def edge2(w, t, bev, fw, fd):
    """A double-edged blade's section: the two edges, their ground bevels (bev: the bevel's share of the half width),
    the flats, and a fuller down the middle (fw: its half width, fd: its depth, as shares of the half width and the
    half thickness). 12 points round; returns the points and each strip's material."""
    wb, f, dd = w * (1.0 - bev), max(fw, 0.12) * w, t * (1.0 - fd)
    top = [(w, 0.0), (wb, t), (f, t), (0.0, dd), (-f, t), (-wb, t)]
    pts = top + [(-w, 0.0)] + [(x, -y) for x, y in reversed(top[1:])]
    mats = ["Steel", "Iron", "Iron", "Iron", "Iron", "Steel", "Steel", "Iron", "Iron", "Iron", "Iron", "Steel"]
    return pts, mats


def finish_blade(ob, angle=38, steel_angle=10):
    """finish(), with the ground bevels' edges kept crisp: an edge of a Steel face splits over steel_angle."""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    for f in bm.faces:
        f.smooth = True
    shade(bm)
    st = MAT_INDEX["Steel"]
    sharp = []
    for e in bm.edges:
        if len(e.link_faces) != 2:
            continue
        a = e.calc_face_angle(0)
        lim = steel_angle if any(f.material_index == st for f in e.link_faces) else angle
        if a > math.radians(lim):
            sharp.append(e)
    bmesh.ops.split_edges(bm, edges=sharp)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()
    report["tris"][ob.name] = tris(ob)
    lo = Vector([min(v.co[i] for v in ob.data.vertices) for i in range(3)])
    hi = Vector([max(v.co[i] for v in ob.data.vertices) for i in range(3)])
    report["dims"][ob.name] = {"min": [round(x, 4) for x in lo], "max": [round(x, 4) for x in hi]}
    return ob


def remake_gladius():
    """The gladiator's gladius (2026-12-16): shorter than the legion's, as fighting.md note 2 has it (a 35-45 cm blade,
    50-55 cm overall, est.): a 40 cm blade, 4.6 cm wide with near-parallel edges (the Pompeii type), an 8 cm
    triangular point drawn to a sharp tip, ground bevels down both edges (polished: Steel) and a shallow fuller down
    the middle of the flats; 5.8 mm thick at the guard. 54 cm overall. Grip centre at the origin, blade +X, edges along
    Blender Y. (The first remake: a 47 cm slab 9 mm thick, a 1.3 cm blunt end.)"""
    bm = bmesh.new()
    hilt2(bm, 0.032)
    x0, xp, xt = 0.063, 0.383, 0.463
    xs = [x0 + (xp - x0) * k / 12 for k in range(13)] + [xp + (xt - xp) * k / 8 for k in range(1, 9)]
    secs, mats = [], None
    for x in xs:
        u = (x - x0) / (xt - x0)
        if x <= xp:
            w = 0.0235 - 0.001 * (x - x0) / (xp - x0)
        else:
            v = (x - xp) / (xt - xp)
            w = 0.0225 * (1.0 - v ** 1.12) * (1.0 + 0.12 * v * (1 - v))      # a little full, an ogive point
        w = max(w, 0.0004)
        t = max(0.0029 - 0.0008 * u - 0.0016 * max(0.0, (x - xp) / (xt - xp)) ** 1.5, 0.0004)
        bev = 0.30 if x <= xp else 0.30 + 0.70 * ((x - xp) / (xt - xp)) ** 0.8    # the point all bevel: a diamond
        ful = ease01((x - 0.075) / 0.03) * ease01((0.33 - x) / 0.05)
        pts, mats = edge2(w, t, bev, 0.26 * ful + 0.12 * (1 - ful), 0.28 * ful)
        secs.append(pts)
    loft(bm, [Vector((x, 0, 0)) for x in xs], Vector((0, 0, 1)), secs, mats)
    return [finish_blade(new_obj("SM_Gladius2", bm, "Iron"), 35, 8)]


SICA_STRAIGHT, SICA_ARC, SICA_TURN = 0.13, 0.21, math.radians(45.0)


def remake_sica():
    """The thraex's sica (2026-12-16): 34 cm along its curve (the Wikipedia list, Junkelmann 2000 pp. 51-57: 'about
    34 cm'), straight for 13 cm beyond the guard, then bent 45 degrees through its last 21 cm towards its edge: one
    edge, on the inside (concave) of the curve, ground and polished (Steel), the back square and slightly rounded,
    tapering from 3.6 cm wide to a needle point. The curve bends towards Blender -Z (the edge's side); Unreal keeps a
    sica's -Z to the side the knuckles face (GhostGladiator::Solve). (The first remake: 48 cm, both edges, 4 mm thick
    all along, a blunt end.)"""
    bm = bmesh.new()
    hilt2(bm, 0.022)
    x0 = 0.063
    r = SICA_ARC / SICA_TURN
    L = SICA_STRAIGHT + SICA_ARC
    cl, secs = [], []
    n = 22
    for k in range(n + 1):
        s_ = L * k / n
        if s_ <= SICA_STRAIGHT:
            cl.append(Vector((x0 + s_, 0, 0)))
        else:
            a = (s_ - SICA_STRAIGHT) / r
            cl.append(Vector((x0 + SICA_STRAIGHT + r * math.sin(a), 0, -r * (1 - math.cos(a)))))
        u = s_ / L
        w = max(0.018 - 0.004 * u - 0.014 * max(0.0, (u - 0.78) / 0.22) ** 1.3, 0.0004)
        t = max(0.0033 - 0.0016 * u - 0.0013 * max(0.0, (u - 0.78) / 0.22), 0.0004)
        bev = 0.38 + 0.4 * max(0.0, (u - 0.78) / 0.22)
        # one edge (+across: the concave side), the back (-across) square with its corners eased
        secs.append([(w, 0.0), (w * (1 - bev), t), (-w * 0.55, t), (-w + t * 0.4, t * 0.92), (-w, t * 0.45), (-w, -t * 0.45), (-w + t * 0.4, -t * 0.92),
                     (-w * 0.55, -t), (w * (1 - bev), -t)])
    mats = ["Steel", "Iron", "Iron", "Iron", "Iron", "Iron", "Iron", "Iron", "Steel"]
    loft(bm, cl, Vector((0, 1, 0)), secs, mats)
    return [finish_blade(new_obj("SM_SicaThraex2", bm, "Iron"), 35, 8)]


def remake_shield(name, W, H, sag_, boss, spine):
    """bl_kit.py's shield(): a board curved across, a rim, a spine, an oval boss; here with slightly rounded corners,
    bevels, smooth, and a grip behind."""
    outline = rounded_rect(W, H, 0.015, 12, 3)
    dep = lambda u, v: -sag_ * (2 * u / W) ** 2
    ob, bm = shield_board(name, outline, dep, 0.012, 0.009, 10)
    if spine:
        tube(bm, [Vector((0.004, 0, -H / 2 + 0.04)), Vector((0.006, 0, -boss)), Vector((0.006, 0, boss)), Vector((0.004, 0, H / 2 - 0.04))], 0.007, 8)
        paint(bm, "ShieldFace")
    if boss:
        rows = []
        seg, rings = 24, 7
        for k in range(rings):
            a = (math.pi / 2) * k / rings
            rows.append([bm.verts.new(Vector((boss * math.sin(a), boss * math.cos(a) * math.cos(2 * math.pi * j / seg), boss * 0.55 * math.cos(a) * math.sin(2 * math.pi * j / seg)))) for j in range(seg)])
        tip = bm.verts.new(Vector((boss, 0, 0)))
        for k in range(rings - 1):
            for j in range(seg):
                bm.faces.new([rows[k][j], rows[k][(j + 1) % seg], rows[k + 1][(j + 1) % seg], rows[k + 1][j]])
        for j in range(seg):
            bm.faces.new([rows[-1][j], rows[-1][(j + 1) % seg], tip])
        tube(bm, [Vector((0.002, boss * 1.04 * math.cos(2 * math.pi * j / 32), boss * 0.57 * math.sin(2 * math.pi * j / 32))) for j in range(32)], 0.004, 6, closed=True)
    paint(bm, "Bronze")
    tube(bm, [Vector((-0.014, -0.06, 0)), Vector((-0.045, -0.05, 0)), Vector((-0.05, 0.0, 0)), Vector((-0.045, 0.05, 0)), Vector((-0.014, 0.06, 0))], 0.011, 8)
    return [finish(join(name, [ob, new_obj(name + "_detail", bm, "Leather")]))]


def remakes():
    out = remake_limbs() + remake_belt()
    out += helmet2("SM_MurmilloHelmet2", 0.050, 0.075, fish_crest)
    out += helmet2("SM_ThraexHelmet2", 0.030, 0.045, griffin_crest)
    out += remake_gladius() + remake_sica()
    out += remake_shield("SM_Scutum2", 0.64, 1.02, 0.085, 0.085, True)
    out += remake_shield("SM_Parmula2", 0.52, 0.58, 0.025, 0.045, False)
    return out


# ================================================================ build and export
built = {}
for f in (secutor_helmet, provocator_helmet, hoplomachus_helmet, galerus, cardiophylax, belt_wide, trident, pugio,
          pugio_sheathed, hasta, net_folded, net_spread, provocator_scutum, parma):
    o = f()
    built[o.name] = o
    print("BUILT", o.name, report["tris"][o.name])
for o in list(manica_left()) + hopl_greaves() + fasciae() + remakes():
    built[o.name] = o
    print("BUILT", o.name, report["tris"][o.name])
for o in list(bpy.context.scene.objects):
    if o.type == "MESH" and o is not body and o.name not in built:
        bpy.data.objects.remove(o)


# ================================================================ UVs and the dust mask, per piece
def smooth01(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def round_axis(co, a, d, front):
    """Round the axis through a along d: the angle from 'front' (radians, positive towards d x front), the length
    along, the distance from the axis."""
    p = co - a
    t = p.dot(d)
    q = p - d * t
    f = (front - d * front.dot(d)).normalized()
    return math.atan2(q.dot(d.cross(f)), q.dot(f)), t, q.length


def limb_of(name):
    """The bone a limb piece is cut round: (head, tail)."""
    side = "l" if name.rstrip("2").endswith("L") else "r"
    if "ManicaUpper" in name:
        return J["upperarm_" + side], J["lowerarm_" + side]
    if "ManicaLower" in name:
        return J["lowerarm_" + side], J["hand_" + side]
    if "Thigh" in name or "Legging" in name:
        return J["thigh_" + side], J["calf_" + side]
    return J["calf_" + side], J["foot_" + side]


def unwrap(ob):
    """UV set 0 (metres) where a part has none yet, UV set 1 (the design space, 0..1), the dust mask in the vertex
    colours' blue. See the head of this file."""
    name = ob.name
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.normal_update()
    uv0 = bm.loops.layers.uv[UV0]
    uv1 = bm.loops.layers.uv.get(UV1) or bm.loops.layers.uv.new(UV1)
    col = bm.loops.layers.float_color.get("Col") or bm.loops.layers.float_color.new("Col")
    worn = not any(k in name for k in ("Trident", "Pugio", "Hasta", "Net", "Gladius", "Sica", "Scutum", "Parm"))
    shield = any(k in name for k in ("Scutum", "Parm"))
    up, zero = Vector((0, 0, 1)), Vector((0, 0, 0))
    pel = Vector((0.0, J["pelvis"].y, 0.0))
    by_mat = {}
    for f in bm.faces:
        by_mat.setdefault(f.material_index, []).append(f)
    box = {}
    for mi, fs in by_mat.items():
        cs = [v.co for f in fs for v in f.verts]
        box[mi] = (Vector([min(c[i] for c in cs) for i in range(3)]), Vector([max(c[i] for c in cs) for i in range(3)]))
    zmin = min(v.co.z for v in bm.verts)
    limb = limb_of(name) if any(k in name for k in ("Manica", "Greave", "Legging", "Fascia")) else None
    tr = None
    if limb and MAT_INDEX["Bronze"] in by_mat:
        dl = (limb[1] - limb[0]).normalized()
        ts = [round_axis(v.co, limb[0], dl, FWD)[1] for f in by_mat[MAT_INDEX["Bronze"]] for v in f.verts]
        tr = (min(ts), max(ts))
    for f in bm.faces:
        mat = list(MATERIALS)[f.material_index]
        lo, hi = box[f.material_index]
        n = f.normal
        c = f.calc_center_median()
        has = any(loop[uv0].uv.length_squared > 1e-12 for loop in f.loops)
        # ---- UV set 0, metres
        if mat in ("Quilt",) and limb:
            dl = (limb[1] - limb[0]).normalized()
            th0, _, _ = round_axis(c, limb[0], dl, -FWD)
            for loop in f.loops:
                th, t, r = round_axis(loop.vert.co, limb[0], dl, -FWD)
                th = th0 + (th - th0 + math.pi) % (2 * math.pi) - math.pi
                loop[uv0].uv = (th * 0.055, t)
        elif mat in ("Linen", "Belt"):
            th0, _, _ = round_axis(c, pel, up, -FWD)
            for loop in f.loops:
                th, t, r = round_axis(loop.vert.co, pel, up, -FWD)
                th = th0 + (th - th0 + math.pi) % (2 * math.pi) - math.pi
                loop[uv0].uv = (th * 0.16, t)
        elif mat == "NetMesh":
            # the bunched net: round the hanging bundle and down it
            for loop in f.loops:
                p = loop.vert.co
                th = math.atan2(p.y, p.x + 0.02)
                th0 = math.atan2(c.y, c.x + 0.02)
                th = th0 + (th - th0 + math.pi) % (2 * math.pi) - math.pi
                loop[uv0].uv = (th * 0.09, p.z)
        elif mat == "Wood" and shield:
            for loop in f.loops:
                loop[uv0].uv = (loop.vert.co.z, loop.vert.co.y)     # the grain runs up the board
        elif not has:
            ax = max(range(3), key=lambda i: abs(n[i]))
            for loop in f.loops:
                p = loop.vert.co
                loop[uv0].uv = ((p.y, p.z), (p.x, p.z), (p.x, p.y))[ax]
        # ---- UV set 1, the design space (Blender v = 1 - the design's v from the top: the FBX import flips it back)
        for loop in f.loops:
            p = loop.vert.co
            d = None
            if mat == "ShieldFace" or (mat == "Bronze" and "Parma" in name and "Parmula" not in name):
                flo, fhi = box[MAT_INDEX["ShieldFace"]] if MAT_INDEX["ShieldFace"] in box else (lo, hi)
                d = (0.5 + p.y / (fhi.y - flo.y), 0.5 - p.z / (fhi.z - flo.z))
            elif mat == "Bronze" and "Helmet" in name:
                th, t, r = round_axis(p, Vector((CX, CY, 0.0)), up, FWD)
                th0 = round_axis(c, Vector((CX, CY, 0.0)), up, FWD)[0]
                th = th0 + (th - th0 + math.pi) % (2 * math.pi) - math.pi
                d = (0.5 + th / (2 * math.pi), (ZTOPHEAD + 0.035 - p.z) / (ZTOPHEAD + 0.035 - (zchin - 0.04)))
            elif mat == "Bronze" and limb and tr:
                dl = (limb[1] - limb[0]).normalized()
                th, t, r = round_axis(p, limb[0], dl, FWD)
                th0 = round_axis(c, limb[0], dl, FWD)[0]
                th = th0 + (th - th0 + math.pi) % (2 * math.pi) - math.pi
                d = (0.5 + th / (2 * math.pi), (t - tr[0]) / max(tr[1] - tr[0], 1e-4))
            elif mat == "Belt":
                th, t, r = round_axis(p, pel, up, FWD)
                th0 = round_axis(c, pel, up, FWD)[0]
                th = th0 + (th - th0 + math.pi) % (2 * math.pi) - math.pi
                d = (0.5 + th / (2 * math.pi), (hi.z - p.z) / (hi.z - lo.z))
            elif mat == "Bronze" and "Galerus" in name:
                d = ((p.y - lo.y) / (hi.y - lo.y), (hi.z - p.z) / (hi.z - lo.z))
            elif mat == "Bronze" and "Cardiophylax" in name:
                d = (0.5 + p.x / 0.205, 0.5 - (p.z - 1.318) / 0.150)
            loop[uv1].uv = (d[0], 1.0 - d[1]) if d else (0.0, 0.0)
            # ---- dust: low on the leg; the lower edge of a shield
            dust = smooth01((0.45 - p.z) / 0.40) if worn else (0.7 * smooth01((0.16 - (p.z - zmin)) / 0.16) if shield else 0.0)
            cc = loop[col]
            loop[col] = (cc[0], cc[1], dust, 1.0)
    bm.to_mesh(ob.data)
    bm.free()
    # only the slots in use
    used = sorted({p.material_index for p in ob.data.polygons})
    remap = {old: new for new, old in enumerate(used)}
    index = [remap[p.material_index] for p in ob.data.polygons]
    mats = [ob.data.materials[i] for i in used]
    ob.data.materials.clear()                 # (this resets every face to slot 0)
    for m in mats:
        ob.data.materials.append(m)
    ob.data.polygons.foreach_set("material_index", index)
    ob.data.update()
    counts = {m.name: index.count(i) for i, m in enumerate(mats)}
    report.setdefault("faces", {})[name] = counts
    report.setdefault("slots", {})[name] = [m.name for m in mats]


ONLY = [a[5:].split(",") for a in ARGS if a.startswith("only=")]
ONLY = set(ONLY[0]) if ONLY else None
for name, o in built.items():
    if ONLY is not None and name not in ONLY:
        continue                              # (-- only=SM_A,SM_B: export just these, leave the other files alone)
    unwrap(o)
    for x in bpy.context.scene.objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath="%s/%s.fbx" % (OUT, name), use_selection=True, object_types={"MESH"},
                             mesh_smooth_type="FACE", add_leaf_bones=False, colors_type="LINEAR")
report["pieces"] = sorted(built)
json.dump(report, open(LOGS + "/bl_kit_more.json", "w"), indent=1, default=str)
print("EXPORTED", len(built))
if "prev" not in ARGS and "pieces" not in ARGS:
    sys.exit(0)

# ================================================================ previews: each type's kit laid out, and worn on a posed body
# (Workbench; new pieces blue, the remakes of the murmillo/thraex kit ("...2") lighter blue; the body posed with a
# two-bone IK on the arms)
OBJ = {o.name: o for o in bpy.context.scene.objects if o.name.startswith("SM_")}
M0 = {n: o.matrix_world.copy() for n, o in OBJ.items()}
REST = {b.name: arm.matrix_world @ b.matrix_local for b in arm.data.bones}

TYPES = {
    "retiarius": {"worn": [("SM_Galerus", "upperarm_l"), ("SM_ManicaUpperL", "upperarm_l"), ("SM_ManicaLowerL", "lowerarm_l"), ("SM_BeltWide", "pelvis")],
                  "held": ["SM_Trident", "SM_Pugio", "SM_NetFolded"], "loose": ["SM_NetSpread"]},
    "secutor": {"worn": [("SM_SecutorHelmet", "head"), ("SM_ManicaUpper2", "upperarm_r"), ("SM_ManicaLower2", "lowerarm_r"), ("SM_GreaveLowL2", "calf_l"), ("SM_BeltWide", "pelvis")],
                "held": ["SM_Gladius2", "SM_Scutum2"]},
    "hoplomachus": {"worn": [("SM_HoplomachusHelmet", "head"), ("SM_ManicaUpper2", "upperarm_r"), ("SM_ManicaLower2", "lowerarm_r"), ("SM_HoplGreaveL", "calf_l"),
                             ("SM_HoplGreaveR", "calf_r"), ("SM_HoplGreaveThighL", "thigh_l"), ("SM_HoplGreaveThighR", "thigh_r"), ("SM_LeggingL2", "thigh_l"),
                             ("SM_LeggingR2", "thigh_r"), ("SM_Belt2", "pelvis")],
                    "held": ["SM_Hasta", "SM_Pugio", "SM_Parma"]},
    "provocator": {"worn": [("SM_ProvocatorHelmet", "head"), ("SM_Cardiophylax", "spine_05"), ("SM_ManicaUpper2", "upperarm_r"), ("SM_ManicaLower2", "lowerarm_r"),
                            ("SM_GreaveHighL2", "calf_l"), ("SM_BeltWide", "pelvis")],
                   "held": ["SM_Gladius2", "SM_ProvocatorScutum"]},
    "murmillo": {"worn": [("SM_MurmilloHelmet2", "head"), ("SM_ManicaUpper2", "upperarm_r"), ("SM_ManicaLower2", "lowerarm_r"), ("SM_GreaveLowL2", "calf_l"), ("SM_Belt2", "pelvis")],
                 "held": ["SM_Gladius2", "SM_Scutum2"]},
    "thraex": {"worn": [("SM_ThraexHelmet2", "head"), ("SM_ManicaUpper2", "upperarm_r"), ("SM_ManicaLower2", "lowerarm_r"), ("SM_GreaveHighL2", "calf_l"),
                        ("SM_GreaveHighR2", "calf_r"), ("SM_LeggingL2", "thigh_l"), ("SM_LeggingR2", "thigh_r"), ("SM_Belt2", "pelvis")],
               "held": ["SM_SicaThraex2", "SM_Parmula2"]},
}
FISTB = ["index_01", "middle_01", "ring_01", "pinky_01", "middle_02", "middle_03"]


def bone_world(n):
    return arm.matrix_world @ arm.pose.bones[n].matrix


def fist(side):
    """The fist's centre as GhostGladiator takes it: the middle of the finger roots, here in the (open) pose."""
    pts = [bone_world(b + "_" + side).translation for b in FISTB]
    return sum(pts, Vector()) / len(pts)


def set_world(n, Wm):
    arm.pose.bones[n].matrix = arm.matrix_world.inverted() @ Wm
    bpy.context.view_layer.update()


def reset_pose():
    for pb in arm.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def ik_arm(side, target, pole):
    """Put the fist at target: upper arm and forearm by two-bone IK, elbow towards pole; the hand follows the
    forearm."""
    ua, la, ha = "upperarm_" + side, "lowerarm_" + side, "hand_" + side
    h_ua, h_la, h_ha = REST[ua].translation, REST[la].translation, REST[ha].translation
    L1, L2 = (h_la - h_ua).length, (h_ha - h_la).length
    wrist = target.copy()
    for _ in range(4):
        Sx = bone_world(ua).translation
        d = min((wrist - Sx).length, L1 + L2 - 1e-4)
        n = (wrist - Sx).normalized()
        a = (L1 * L1 - L2 * L2 + d * d) / (2 * d)
        h = math.sqrt(max(L1 * L1 - a * a, 0))
        pp = (pole - n * pole.dot(n)).normalized()
        E = Sx + n * a + pp * h
        T = Sx + n * d
        q1 = (h_la - h_ua).rotation_difference(E - Sx)
        q2 = (q1 @ (h_ha - h_la)).rotation_difference(T - E) @ q1
        for b, q, head, rh in ((ua, q1, Sx, h_ua), (la, q2, E, h_la), (ha, q2, T, h_ha)):
            set_world(b, Matrix.Translation(head) @ q.to_matrix().to_4x4() @ Matrix.Translation(-rh) @ REST[b])
        wrist = wrist + (target - fist(side))


def frame(xdir, up=Vector((0, 0, 1))):
    x = xdir.normalized()
    z = (up - x * up.dot(x))
    z = z.normalized() if z.length > 1e-4 else Vector((0, -1, 0))
    y = z.cross(x)
    return Matrix((x, y, z)).transposed().to_4x4()


def hold(name, at, xdir, up=Vector((0, 0, 1)), shift=0.0):
    """A weapon-frame piece with its origin at 'at' (shift: the origin moved back along X, e.g. the trident held at
    its forward grip)."""
    x = xdir.normalized()
    OBJ[name].matrix_world = Matrix.Translation(at - x * shift) @ frame(x, up) @ M0[name]


def wear(name, bone):
    OBJ[name].matrix_world = bone_world(bone) @ REST[bone].inverted() @ M0[name]


V = Vector
POSES = {
    # fist targets (body space: left +X, forward -Y), elbow poles, then the held pieces
    "secutor": dict(R=(V((-0.21, -0.27, 0.99)), V((-1, 0.6, -0.5))), L=(V((0.05, -0.36, 0.95)), V((1, 0.2, -0.9))),
                    held=lambda: (hold("SM_Gladius2", fist("r"), V((0.05, -1, 0.02))),
                                  hold("SM_Scutum2", fist("l") + V((-0.25, -1, 0)).normalized() * 0.075, V((-0.25, -1, 0))))),
    "provocator": dict(R=(V((-0.22, -0.25, 1.08)), V((-1, 0.6, -0.5))), L=(V((0.06, -0.35, 0.97)), V((1, 0.2, -0.9))),
                       held=lambda: (hold("SM_Gladius2", fist("r"), V((0.12, -1, 0.06))),
                                     hold("SM_ProvocatorScutum", fist("l") + V((-0.15, -1, 0)).normalized() * 0.075, V((-0.15, -1, 0))))),
    "hoplomachus": dict(R=(V((-0.20, -0.17, 1.00)), V((-1, 0.6, -0.5))), L=(V((0.10, -0.32, 1.10)), V((1, 0.3, -0.8))),
                        held=lambda: (hold("SM_Hasta", fist("r"), V((0.08, -1, -0.09))),
                                      hold("SM_Parma", fist("l") + V((-0.3, -1, 0)).normalized() * 0.06 + V((0, 0, 0.15)), V((-0.3, -1, 0.1))),
                                      hold("SM_Pugio", fist("l"), V((-0.1, -0.5, -0.86))))),
    "retiarius": dict(R=(V((-0.24, 0.05, 0.90)), V((-1, 0.5, -0.4))), L=(V((0.25, -0.17, 1.00)), V((1, 0.5, -0.6))),
                      held=lambda: (hold("SM_NetFolded", fist("r"), V((0, -1, 0))),
                                    hold("SM_Trident", fist("l"), V((0.05, -0.40, -0.915)), V((0, -1, 0)), 0.60),
                                    hold("SM_Pugio", fist("l") + V((0, 0, 0.01)), V((0.25, -0.9, 0.35))))),
    "murmillo": dict(R=(V((-0.21, -0.27, 0.99)), V((-1, 0.6, -0.5))), L=(V((0.05, -0.36, 0.95)), V((1, 0.2, -0.9))),
                     held=lambda: (hold("SM_Gladius2", fist("r"), V((0.05, -1, 0.02))),
                                   hold("SM_Scutum2", fist("l") + V((-0.3, -1, 0)).normalized() * 0.075, V((-0.3, -1, 0))))),
    "thraex": dict(R=(V((-0.21, -0.24, 1.02)), V((-1, 0.6, -0.5))), L=(V((0.08, -0.33, 1.05)), V((1, 0.3, -0.8))),
                   held=lambda: (hold("SM_SicaThraex2", fist("r"), V((0.05, -1, 0.25))),
                                 hold("SM_Parmula2", fist("l") + V((-0.3, -1, 0)).normalized() * 0.06, V((-0.3, -1, 0))))),
    "retiarius2": dict(R=(V((-0.12, 0.08, 1.00)), V((-1, 0.6, -0.6))), L=(V((-0.12, 0.08, 1.00)) + V((0.31, -0.935, 0.156)).normalized() * 0.60, V((1, 0.2, -0.9))),
                       held=lambda: (hold("SM_Trident", fist("r"), V((0.31, -0.935, 0.156))),)),
}

scn = bpy.context.scene
scn.render.engine = "BLENDER_WORKBENCH"
PW, PH = 480, 600
scn.render.resolution_x, scn.render.resolution_y = PW, PH
scn.render.resolution_percentage = 100
sh_ = scn.display.shading
sh_.light = "STUDIO"
sh_.color_type = "MATERIAL"
sh_.show_cavity = True
sh_.cavity_type = "BOTH"
sh_.show_specular_highlight = True
if not scn.world:
    scn.world = bpy.data.worlds.new("w")
scn.world.color = (0.035, 0.04, 0.05)
body.color = (0.78, 0.74, 0.70, 1)
for n, o in OBJ.items():
    o.color = (0.50, 0.66, 0.90, 1) if n.endswith("2") else (0.30, 0.52, 0.92, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scn.collection.objects.link(cam)
cam.data.type = "ORTHO"
cam.data.clip_end = 100
scn.camera = cam
lab = bpy.data.objects.new("label", bpy.data.curves.new("label", "FONT"))
scn.collection.objects.link(lab)
lab.color = (0.92, 0.88, 0.72, 1)


def corners(o):
    if o is body:
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg)
        me = ev.to_mesh()
        pts = [body.matrix_world @ v.co for i, v in enumerate(me.vertices) if i % 7 == 0]
        ev.to_mesh_clear()
        return pts
    return [o.matrix_world @ Vector(c) for c in o.bound_box]


def shoot(path, objs, view, text, margin=1.12, extra=None, fit=None):
    """Ortho camera looking along 'view' at the objects (framed on fit, else all of them); a caption top left."""
    for o in scn.objects:
        if o.type in ("MESH", "FONT"):
            o.hide_render = o not in objs and o is not lab
    f = view.normalized()
    r = f.cross(Vector((0, 0, 1))).normalized()
    u = r.cross(f)
    pts = [p for o in (fit if fit is not None else objs) for p in corners(o)] + (extra or [])
    xs, ys, ds = [p.dot(r) for p in pts], [p.dot(u) for p in pts], [p.dot(f) for p in pts]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    scale = max(h, w * PH / PW) * margin
    centre = r * cx + u * cy + f * min(ds)
    cam.location = centre - f * 4
    cam.rotation_euler = Matrix((r, u, -f)).transposed().to_euler()
    cam.data.ortho_scale = scale
    lab.data.body = text
    lab.data.size = scale * 0.032
    lab.rotation_euler = cam.rotation_euler
    lab.location = centre - f * 1.0 + u * (scale / 2 - scale * 0.05) - r * (scale * PW / PH / 2 - scale * 0.03)
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)


LONG = ("SM_Trident", "SM_Hasta")


def layout(names, gap=0.07):
    """Pieces side by side on a line, shields facing the camera, swords and the dagger point up; the trident and
    spear lying in a row below, flat towards the camera."""
    x = 0.0
    zlong = -0.10
    for n in names:
        o = OBJ[n]
        o.matrix_world = M0[n]
        if n in LONG:
            o.matrix_world = Matrix.Rotation(math.radians(90), 4, "X") @ M0[n]
            bpy.context.view_layer.update()
            c = corners(o)
            o.matrix_world = Matrix.Translation(Vector((-min(p.x for p in c), 0, zlong - max(p.z for p in c)))) @ o.matrix_world
            zlong -= 0.10
            continue
        if n in ("SM_Pugio", "SM_Gladius2", "SM_SicaThraex2", "SM_NetFolded"):
            R = Matrix.Rotation(math.radians(90), 4, "Z") @ Matrix.Rotation(math.radians(-90), 4, "Y") if n != "SM_NetFolded" else Matrix.Identity(4)
        elif n in ("SM_Scutum2", "SM_Parmula2", "SM_ProvocatorScutum", "SM_Parma"):
            R = Matrix.Rotation(math.radians(-90), 4, "Z")
        else:
            R = Matrix.Identity(4)
        o.matrix_world = R @ M0[n]
        bpy.context.view_layer.update()
        c = corners(o)
        lo_ = Vector([min(p[i] for p in c) for i in range(3)])
        hi_ = Vector([max(p[i] for p in c) for i in range(3)])
        o.matrix_world = Matrix.Translation(Vector((x - lo_.x, -(lo_.y + hi_.y) / 2, -lo_.z))) @ o.matrix_world
        x += (hi_.x - lo_.x) + gap
    bpy.context.view_layer.update()


def pose(name):
    reset_pose()
    P = POSES[name]
    ik_arm("r", *P["R"])
    ik_arm("l", *P["L"])
    for t, spec in TYPES.items():
        pass
    P["held"]()


shots = []
for t in ("retiarius", "secutor", "hoplomachus", "provocator", "murmillo", "thraex"):
    spec = TYPES[t]
    worn = [n for n, b in spec["worn"]]
    held = spec["held"]
    reset_pose()
    layout(worn + held)
    p0 = "%s/%s_layout.png" % (PREV, t)
    shoot(p0, [OBJ[n] for n in worn + held], V((0.35, 1, -0.3)), "%s: kit laid out" % t)
    pose(t)
    for n, b in spec["worn"]:
        wear(n, b)
    bpy.context.view_layer.update()
    on = [body] + [OBJ[n] for n in worn + held]
    v1 = V((0.75, 1, -0.15)) if t == "retiarius" else V((-0.75, 1, -0.15))
    p1 = "%s/%s_posed_a.png" % (PREV, t)
    shoot(p1, on, v1, "%s: worn, guard (approx.)" % t, 1.06)
    if t == "retiarius":
        pose("retiarius2")
        for n, b in spec["worn"]:
            wear(n, b)
        for n in ("SM_NetFolded", "SM_Pugio"):
            OBJ[n].hide_render = True
        bpy.context.view_layer.update()
        p2 = "%s/%s_posed_b.png" % (PREV, t)
        shoot(p2, [body] + [OBJ[n] for n in worn + ["SM_Trident"]], V((0.9, 0.6, -0.15)), "retiarius: trident two-handed", 1.06)
        OBJ["SM_NetSpread"].matrix_world = M0["SM_NetSpread"]
        p3 = "%s/%s_net_spread.png" % (PREV, t)
        shoot(p3, [OBJ["SM_NetSpread"]], V((0.4, 1, -0.45)), "retiarius: SM_NetSpread (2.1 m)", 1.05)
    else:
        p2 = "%s/%s_posed_b.png" % (PREV, t)
        shoot(p2, on, V((0.85, -0.7, -0.1)), "%s: worn, from behind left" % t, 1.06)
        helm = OBJ[worn[0]]
        p3 = "%s/%s_helmet.png" % (PREV, t)
        reset_pose()
        for n, b in spec["worn"]:
            wear(n, b)
        bpy.context.view_layer.update()
        shoot(p3, [body, helm] + ([OBJ["SM_Cardiophylax"]] if t == "provocator" else []), V((-0.55, 1, -0.12)),
              "%s helmet" % t, 1.08, extra=[V((0, -0.05, 1.22)) if t == "provocator" else V((0, -0.05, 1.40))], fit=[helm])
    shots.append([p0, p1, p2, p3])

# every new piece alone, two views, for checking
if "pieces" in ARGS:
    reset_pose()
    for n in sorted(built):
        o = OBJ[n]
        o.matrix_world = M0[n]
        bpy.context.view_layer.update()
        for k, v in enumerate((V((-0.6, 1, -0.25)), V((0.9, -0.5, -0.2)))):
            shoot("%s/piece_%s_%d.png" % (LOGS, n, k), [o], v, "%s  %d tris" % (n, report["tris"][n]), 1.1)
    for n, views in (("SM_Galerus", (V((0, 1, 0)), V((-1, 0, 0)), V((0.6, -1, -0.2)))), ("SM_Cardiophylax", (V((-1, 0, 0)), V((0, -1, 0)))),
                     ("SM_BeltWide", (V((-1, 0, 0)), V((0, 1, 0)))), ("SM_ManicaUpperL", (V((0, 1, 0)),))):
        for k, v in enumerate(views):
            shoot("%s/worn_%s_%d.png" % (LOGS, n, k), [body, OBJ[n]], v, n, 1.5, fit=[OBJ[n]])

# the contact sheet: a row per type
SW, SH = PW * 4, PH * len(shots)
sheet = np.zeros((SH, SW, 4), dtype=np.float32)
for r, row in enumerate(shots):
    for c, p in enumerate(row):
        im = bpy.data.images.load(p)
        a = np.array(im.pixels[:], dtype=np.float32).reshape(im.size[1], im.size[0], 4)
        y0 = (len(shots) - 1 - r) * PH
        sheet[y0:y0 + PH, c * PW:(c + 1) * PW] = a[:PH, :PW]
        bpy.data.images.remove(im)
sheet[:, :, 3] = 1.0
for c in range(1, 4):
    sheet[:, c * PW - 1:c * PW + 1, :3] = 0.25
for r in range(1, len(shots)):
    sheet[r * PH - 1:r * PH + 1, :, :3] = 0.25
img = bpy.data.images.new("sheet", SW, SH, alpha=False)
img.pixels.foreach_set(sheet.ravel())
img.filepath_raw = K + "/sheet.jpg"
img.file_format = "JPEG"
scn.render.image_settings.quality = 90
img.save()
print("SHEET", K + "/sheet.jpg")

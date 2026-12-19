"""The kit for murmillo and thraex, modelled round the MetaHuman body in its reference pose (headless Blender).

Coordinates: Blender world metres, as the body's FBX comes in (its left +X, forward -Y, up +Z); Unreal mesh space
is (x, -y, z) * 100, and the FBX round trip maps it back. Weapons and shields are modelled in their own frames:
Unreal +X forward (Blender +X), Unreal +Y right (Blender -Y), +Z up.

Pieces that sit on the skin (manica, greaves, leggings, belt and loincloth) are cut from the body's own surface
round a bone, pushed out and given thickness, so they fit this body exactly; helmets, weapons and shields are built
from primitives to the proportions in reference/fighting.md."""
import bpy, bmesh, math, json, os, sys
from mathutils import Vector, Matrix

S = "/private/tmp/claude-501/s/883446729817/scratchpad/ghost_mh"
KIT = S + "/blender/kit"
os.makedirs(KIT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=S + "/blender/Gladiator_FullBody.fbx")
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
FWD = Vector((0, -1, 0))
report = {}


def new_obj(name, bm):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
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


def conform(name, keep, offset, thick, band=None, smooth=4):
    """The body's faces whose vertices all pass keep(i), pushed out along the normals by offset (+ band(i)),
    with thickness: a shell that fits this body."""
    sel = [keep(i) for i in range(len(VERTS))]
    bm = bmesh.new()
    idx = {}
    for i, ok in enumerate(sel):
        if ok:
            push = offset + (band(i) if band else 0.0)
            idx[i] = bm.verts.new(VERTS[i] + NORMS[i] * push)
    for f in FACES:
        if all(sel[i] for i in f):
            try:
                bm.faces.new([idx[i] for i in f])
            except ValueError:
                pass
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    ob = new_obj(name, bm)
    if smooth:
        m = ob.modifiers.new("smooth", "SMOOTH")
        m.factor = 0.5
        m.iterations = smooth
    m = ob.modifiers.new("solid", "SOLIDIFY")
    m.thickness = thick
    m.offset = 1.0
    apply_mods(ob)
    report[name] = len(ob.data.vertices)
    return ob


def seg_param(p, a, b):
    ab = b - a
    t = (p - a).dot(ab) / ab.length_squared
    closest = a + ab * t
    return t, (p - closest)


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


def tube(bm, pts, radii, seg=10, cap=True):
    """A tube along a polyline (radius per point)."""
    rings = []
    n = len(pts)
    for k in range(n):
        d = (pts[min(k + 1, n - 1)] - pts[max(k - 1, 0)]).normalized()
        ref = Vector((0, 0, 1)) if abs(d.z) < 0.9 else Vector((1, 0, 0))
        u = d.cross(ref).normalized()
        v = d.cross(u).normalized()
        r = radii[k] if isinstance(radii, (list, tuple)) else radii
        rings.append([bm.verts.new(pts[k] + (u * math.cos(2 * math.pi * j / seg) + v * math.sin(2 * math.pi * j / seg)) * r) for j in range(seg)])
    for k in range(n - 1):
        for j in range(seg):
            bm.faces.new([rings[k][j], rings[k][(j + 1) % seg], rings[k + 1][(j + 1) % seg], rings[k + 1][j]])
    if cap:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def ellipsoid(bm, c, r, seg=24, rings=16, zmin=-1.0, zmax=1.0):
    """Part of an ellipsoid between two heights (as fractions of its z radius), open."""
    verts = []
    lat = [math.asin(max(-1, min(1, zmin))) + (math.asin(max(-1, min(1, zmax))) - math.asin(max(-1, min(1, zmin)))) * k / rings for k in range(rings + 1)]
    for a in lat:
        row = []
        for j in range(seg):
            th = 2 * math.pi * j / seg
            row.append(bm.verts.new(c + Vector((r.x * math.cos(a) * math.sin(th), -r.y * math.cos(a) * math.cos(th), r.z * math.sin(a)))))
        verts.append(row)
    for k in range(rings):
        for j in range(seg):
            bm.faces.new([verts[k][j], verts[k][(j + 1) % seg], verts[k + 1][(j + 1) % seg], verts[k + 1][j]])
    return verts


def solidify(ob, thick, offset=-1.0):
    m = ob.modifiers.new("solid", "SOLIDIFY")
    m.thickness = thick
    m.offset = offset
    apply_mods(ob)


def join(name, obs):
    for o in bpy.context.scene.objects:
        o.select_set(False)
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    obs[0].name = name
    obs[0].data.name = name
    report[name] = len(obs[0].data.vertices)
    return obs[0]


# ---------------------------------------------------------------- pieces on the skin
UA, LA, HA = J["upperarm_r"], J["lowerarm_r"], J["hand_r"]
conform("SM_ManicaUpper", around_bone(UA, LA, 0.16, 0.93, 0.085), 0.010, 0.004, bands(UA, LA, 7, 0.006, 0.16, 0.93))
conform("SM_ManicaLower", around_bone(LA, HA, 0.05, 0.86, 0.07), 0.009, 0.004, bands(LA, HA, 8, 0.005, 0.05, 0.86))
for side in ("l", "r"):
    C, F, T = J["calf_" + side], J["foot_" + side], J["thigh_" + side]
    conform("SM_GreaveHigh" + side.upper(), around_bone(C, F, -0.14, 0.92, 0.095, front=-0.25), 0.012, 0.004,
            bands(C, F, 3, 0.003, -0.14, 0.92))
    conform("SM_Legging" + side.upper(), around_bone(T, C, 0.22, 0.9, 0.13), 0.011, 0.004, bands(T, C, 9, 0.005, 0.22, 0.9))
C, F = J["calf_l"], J["foot_l"]
conform("SM_GreaveLowL", around_bone(C, F, 0.14, 0.92, 0.095, front=-0.3), 0.012, 0.004, bands(C, F, 2, 0.003, 0.14, 0.92))
# belt and loincloth: a band round the waist, the cloth from it down to the crotch (on the trunk, not the arms)
zp = J["pelvis"].z
zc = 0.5 * (J["thigh_l"].z + J["calf_l"].z)    # mid-thigh, only for limits
torso = lambda i: abs(VERTS[i].x) < 0.20 and abs(VERTS[i].y - J["pelvis"].y) < 0.17
belt = conform("Belt", lambda i: torso(i) and zp + 0.02 < VERTS[i].z < zp + 0.10, 0.013, 0.006, smooth=2)
crotch = min(v.z for v in VERTS if abs(v.x) < 0.02 and abs(v.y - J["pelvis"].y) < 0.12 and v.z < zp)
# the leg openings rise to the hips at the sides, as a wrapped subligaculum
cloth = conform("Cloth", lambda i: torso(i) and crotch - 0.01 + 0.75 * abs(VERTS[i].x) < VERTS[i].z < zp + 0.04, 0.008, 0.004, smooth=3)
join("SM_Belt", [belt, cloth])

# ---------------------------------------------------------------- helmets
hv = [v for v in VERTS if v.z > J["head"].z - 0.03 and (Vector((v.x, v.y)) - Vector((J["head"].x, J["head"].y))).length < 0.16]
lo = Vector((min(v.x for v in hv), min(v.y for v in hv), min(v.z for v in hv)))
hi = Vector((max(v.x for v in hv), max(v.y for v in hv), max(v.z for v in hv)))
HC = (lo + hi) / 2
HR = (hi - lo) / 2
report["head_box"] = [list(lo), list(hi)]
zchin = min(v.z for v in VERTS if v.y < J["head"].y - 0.05 and abs(v.x) < 0.03 and v.z > J["head"].z - 0.12 and v.z < J["head"].z + 0.02)
report["chin"] = zchin


def helmet(name, brim_out, brim_back, crest):
    """Bowl over the head, brim, a shell down to the jaw round the back and sides, a grille visor in front."""
    obs = []
    g = 0.022                                   # clearance over the skin
    R = Vector((HR.x + g, HR.y + g, HR.z + g))
    c = HC + Vector((0, 0, 0.0))
    zb = HC.z + 0.05 * HR.z                       # the brim, at the brow
    fb = (zb - c.z) / R.z
    bm = bmesh.new()
    ellipsoid(bm, c, R, 32, 14, fb, 1.0)
    ob = new_obj(name + "_bowl", bm); solidify(ob, 0.006); obs.append(ob)
    # the brim: a ring sloping down outwards, wider at the back
    bm = bmesh.new()
    seg = 40
    inner, outer = [], []
    rb = math.cos(math.asin(max(-1, min(1, fb))))
    for j in range(seg):
        th = 2 * math.pi * j / seg
        back = 0.5 - 0.5 * math.cos(th)           # 0 in front, 1 behind
        w = brim_out + (brim_back - brim_out) * back
        p0 = Vector((c.x + R.x * rb * math.sin(th), c.y - R.y * rb * math.cos(th), zb))
        d = Vector((math.sin(th) * R.x, -math.cos(th) * R.y, 0)).normalized()
        inner.append(bm.verts.new(p0 - d * 0.004))
        outer.append(bm.verts.new(p0 + d * w - Vector((0, 0, 0.35 * w))))
    for j in range(seg):
        bm.faces.new([inner[j], inner[(j + 1) % seg], outer[(j + 1) % seg], outer[j]])
    ob = new_obj(name + "_brim", bm); solidify(ob, 0.005, 0.0); obs.append(ob)
    # the lower shell: round the back and sides from the brim down to below the jaw, open in front
    bm = bmesh.new()
    zlow = zchin - 0.035
    rows = 6
    open_deg = 62
    grid = []
    for k in range(rows + 1):
        z = zb - (zb - zlow) * k / rows
        f = (z - c.z) / R.z
        rr = math.cos(math.asin(max(-1, min(1, f)))) if abs(f) < 1 else 0.0
        rr = max(rr, 0.82)                       # the face guard and neck guard do not close in under the chin
        flare = 1.0 + 0.10 * (k / rows) ** 2      # the neck guard flares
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
    ob = new_obj(name + "_shell", bm); solidify(ob, 0.005); obs.append(ob)
    # the grille: a frame and a lattice of thin bars over the face
    bm = bmesh.new()
    def at(th_deg, z, out=0.0):
        th = math.radians(th_deg)
        f = (z - c.z) / R.z
        rr = math.cos(math.asin(max(-1, min(1, f)))) if abs(f) < 1 else 0.0
        rr = max(rr, 0.82)
        return Vector((c.x + (R.x * rr + out) * math.sin(th), c.y - (R.y * rr + out) * math.cos(th), z))
    for k in range(13):                           # upright bars
        th = -open_deg + 2 * open_deg * k / 12
        tube(bm, [at(th, zb - 0.002 - (zb - zlow) * u / 8) for u in range(9)], 0.0022, 6)
    for k in range(6):                            # across
        z = zb - (zb - zlow) * (k + 0.5) / 6
        tube(bm, [at(-open_deg + 2 * open_deg * u / 16, z, 0.001) for u in range(17)], 0.0022, 6)
    for th in (-open_deg, open_deg):              # the frame's sides
        tube(bm, [at(th, zb - (zb - zlow) * u / 8, 0.002) for u in range(9)], 0.006, 8)
    tube(bm, [at(-open_deg + 2 * open_deg * u / 16, zlow, 0.002) for u in range(17)], 0.006, 8)
    obs.append(new_obj(name + "_grille", bm))
    top = c + Vector((0, 0, R.z))
    obs += crest(top, R, c)
    return join(name, obs)


def sag(c, R, phi_deg, lift=0.0):
    """A point on the bowl's middle line: phi from the top, positive towards the front (Blender -Y)."""
    ph = math.radians(phi_deg)
    return Vector((0, c.y - (R.y + lift) * math.sin(ph), c.z + (R.z + lift) * math.cos(ph)))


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


def fish_crest(top, R, c):
    """The murmillo's: a tall fin from brow to nape, its upper edge highest behind the middle, as a fish's
    dorsal fin, with ribs."""
    n = 18
    bases, tops = [], []
    for k in range(n + 1):
        u = k / n                                  # 0 at the brow, 1 at the nape
        phi = 50 - 125 * u
        b = sag(c, R, phi, -0.004)
        h = 0.025 + 0.12 * math.sin(math.pi * min(1.0, u * 1.1)) ** 0.7 * (0.55 + 0.45 * u)
        out = Vector((0, -math.sin(math.radians(phi)) * 0.35, 1)).normalized()
        bases.append(b)
        tops.append(b + out * h)
    bm = bmesh.new()
    fin(bm, bases, tops, 0.006)
    ob = new_obj("crest", bm)
    bm = bmesh.new()
    for k in range(2, n - 1, 2):
        tube(bm, [bases[k], bases[k] + (tops[k] - bases[k]) * 0.95], 0.0035, 6)
    tube(bm, tops, 0.006, 8)
    return [ob, new_obj("crest_ribs", bm)]


def griffin_crest(top, R, c):
    """The thraex's: a crest rising from the nape over the bowl and sweeping forward into a griffin's head."""
    pts, rad, bases = [], [], []
    for k in range(17):
        u = k / 16                                 # 0 at the nape, 1 at the head
        phi = -75 + 120 * u
        lift = 0.012 + 0.11 * u ** 1.5
        pts.append(sag(c, R, phi, lift) + Vector((0, -0.02 * u ** 2, 0.03 * u ** 2)))
        bases.append(sag(c, R, phi, -0.004))
        rad.append(0.010 + 0.011 * math.sin(math.pi * u))
    bm = bmesh.new()
    tube(bm, pts, rad, 10)
    h = pts[-1]
    d = (pts[-1] - pts[-2]).normalized()
    # the griffin's head: a hooked beak forward and down; a tuft behind
    head = [h, h + d * 0.03 + Vector((0, 0, 0.012)), h + d * 0.06 + Vector((0, 0, 0.004)), h + d * 0.075 + Vector((0, 0, -0.022))]
    tube(bm, head, [0.022, 0.019, 0.011, 0.002], 10)
    tube(bm, [h + Vector((0, 0.012, 0.012)), h + Vector((0, 0.045, 0.05))], [0.008, 0.002], 6)
    ob = new_obj("crest", bm)
    bm = bmesh.new()
    fin(bm, bases[3:], [p - Vector((0, 0, 0.004)) for p in pts[3:]], 0.004)
    return [ob, new_obj("fin", bm)]


helmet("SM_MurmilloHelmet", 0.050, 0.075, fish_crest)
helmet("SM_ThraexHelmet", 0.030, 0.045, griffin_crest)

# ---------------------------------------------------------------- weapons (grip at the origin, blade +X)
def blade(bm, centre, width, thick, normal):
    """A lozenge-section blade along a centreline; width across in the plane of 'normal'."""
    rings = []
    n = len(centre)
    for k in range(n):
        d = (centre[min(k + 1, n - 1)] - centre[max(k - 1, 0)]).normalized()
        a = normal.cross(d).normalized()           # across the blade
        w, t = width[k], thick[k]
        rings.append([bm.verts.new(centre[k] + a * w), bm.verts.new(centre[k] + normal * t),
                      bm.verts.new(centre[k] - a * w), bm.verts.new(centre[k] - normal * t)])
    for k in range(n - 1):
        for j in range(4):
            bm.faces.new([rings[k][j], rings[k][(j + 1) % 4], rings[k + 1][(j + 1) % 4], rings[k + 1][j]])
    bm.faces.new(list(reversed(rings[0])))


def hilt(bm, guard_w):
    tube(bm, [Vector((-0.05, 0, 0)), Vector((0.045, 0, 0))], [0.016, 0.016], 12)
    tube(bm, [Vector((-0.075, 0, 0)), Vector((-0.065, 0, 0)), Vector((-0.05, 0, 0))], [0.012, 0.024, 0.014], 12)
    tube(bm, [Vector((0.045, 0, 0)), Vector((0.062, 0, 0))], [guard_w, guard_w * 0.8], 12)


bm = bmesh.new()
hilt(bm, 0.032)
xs = [0.062 + 0.46 * k / 10 for k in range(11)] + [0.535]
cl = [Vector((x, 0, 0)) for x in xs]
wd = [0.028 - 0.004 * k / 10 for k in range(10)] + [0.016, 0.0005]
# the gladius' edge along Unreal +Y (Blender -Y): its flat faces Unreal +Z
blade(bm, cl, wd, [0.0035] * 11 + [0.0005], Vector((0, 0, 1)))
new_obj("SM_Gladius", bm)

bm = bmesh.new()
hilt(bm, 0.022)
cl = []
for k in range(15):
    s = 0.48 * k / 14                                # along the blade, 6 cm to 54 cm of curve
    if s < 0.2:
        p = Vector((0.06 + s, 0, 0))
    else:
        a = (s - 0.2) / 0.28 * math.atan(0.9)         # bending down to 42 degrees by the tip
        r = 0.28 / math.atan(0.9)
        p = Vector((0.26 + r * math.sin(a), 0, -r * (1 - math.cos(a))))
    cl.append(p)
wd = [0.020 - 0.006 * k / 14 for k in range(14)] + [0.0005]
# the sica's blade lies in the plane of its bend (X, Z): its flat faces Unreal Y
blade(bm, cl, wd, [0.003] * 14 + [0.0005], Vector((0, 1, 0)))
new_obj("SM_Sica", bm)

# ---------------------------------------------------------------- shields (middle at the origin, face +X)
def shield(name, W, H, sag, boss, spine, corner):
    bm = bmesh.new()
    nu, nv = 16, 20
    grid = []
    for i in range(nv + 1):
        z = -H / 2 + H * i / nv
        row = []
        for j in range(nu + 1):
            y = -W / 2 + W * j / nu
            x = -sag * (2 * y / W) ** 2
            row.append(bm.verts.new(Vector((x, y, z))))
        grid.append(row)
    for i in range(nv):
        for j in range(nu):
            bm.faces.new([grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]])
    rim = [grid[0][j].co.copy() for j in range(nu + 1)] + [grid[i][nu].co.copy() for i in range(1, nv + 1)] + \
          [grid[nv][j].co.copy() for j in range(nu - 1, -1, -1)] + [grid[i][0].co.copy() for i in range(nv - 1, -1, -1)]
    ob = new_obj(name + "_board", bm)
    solidify(ob, 0.012, -1.0)
    obs = [ob]
    bm = bmesh.new()
    tube(bm, [p + Vector((0.002, 0, 0)) for p in rim], 0.009, 8, cap=False)
    if spine:
        tube(bm, [Vector((0.006, 0, -H / 2 + 0.04)), Vector((0.006, 0, H / 2 - 0.04))], 0.007, 8)
    obs.append(new_obj(name + "_rim", bm))
    if boss:
        bm = bmesh.new()
        ellipsoid(bm, Vector((0.0, 0, 0)), Vector((boss * 0.55, boss, boss)), 24, 8, 0.0, 1.0)
        b = new_obj(name + "_boss", bm)
        b.rotation_euler = (0, math.radians(90), 0)
        b.data.transform(Matrix.Rotation(math.radians(90), 4, "Y"))
        b.rotation_euler = (0, 0, 0)
        solidify(b, 0.004)
        obs.append(b)
    return join(name, obs)


shield("SM_Scutum", 0.64, 1.02, 0.085, 0.085, True, 0.0)
shield("SM_Parmula", 0.52, 0.58, 0.025, 0.045, False, 0.0)

# ---------------------------------------------------------------- export, one FBX each
pieces = [o for o in bpy.context.scene.objects if o.name.startswith("SM_")]
for o in pieces:
    for x in bpy.context.scene.objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath="%s/%s.fbx" % (KIT, o.name), use_selection=True, object_types={"MESH"},
                             mesh_smooth_type="FACE", add_leaf_bones=False)
report["pieces"] = [o.name for o in pieces]
json.dump(report, open(S + "/logs/bl_kit.json", "w"), indent=1, default=str)

# ---------------------------------------------------------------- a fitting check: the body with each man's kit
scn = bpy.context.scene
scn.render.engine = "BLENDER_WORKBENCH"
scn.render.resolution_x, scn.render.resolution_y = 700, 1000
scn.display.shading.light = "STUDIO"
scn.display.shading.color_type = "OBJECT"
body.color = (0.8, 0.75, 0.7, 1)
for o in pieces:
    o.color = (0.4, 0.55, 0.85, 1)
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
scn.collection.objects.link(cam)
cam.data.type = "ORTHO"
scn.camera = cam
loose = {"SM_Gladius", "SM_Sica", "SM_Scutum", "SM_Parmula"}
murm = {"SM_MurmilloHelmet", "SM_ManicaUpper", "SM_ManicaLower", "SM_GreaveLowL", "SM_Belt"}
thr = {"SM_ThraexHelmet", "SM_ManicaUpper", "SM_ManicaLower", "SM_GreaveHighL", "SM_GreaveHighR", "SM_LeggingL", "SM_LeggingR", "SM_Belt"}
for who, on in (("murmillo", murm), ("thraex", thr)):
    for o in pieces:
        o.hide_render = o.name not in on
    for view, loc, rot, scale, z in (("front", (0, -4, 0), (1.5708, 0, 0), 2.0, 0.9), ("side", (4, 0, 0), (1.5708, 0, 1.5708), 2.0, 0.9),
                                      ("head", (2.2, -2.2, 0), (1.5708, 0, 0.7854), 0.55, HC.z)):
        cam.location = Vector(loc) + Vector((0, 0, z))
        cam.rotation_euler = rot
        cam.data.ortho_scale = scale
        scn.render.filepath = "%s/logs/kit_%s_%s.png" % (S, who, view)
        bpy.ops.render.render(write_still=True)
for o in pieces:
    o.hide_render = o.name not in loose
# weapons and shields laid out side by side
offs = {"SM_Gladius": (0, 0.0, 0.9), "SM_Sica": (0, 0.0, 0.6), "SM_Scutum": (0, 0.6, 0.6), "SM_Parmula": (0, -0.6, 0.6)}
body.hide_render = True
for n, p in offs.items():
    bpy.data.objects[n].location = p
cam.location = (3, 0, 0.6)
cam.rotation_euler = (1.5708, 0, 1.5708)
cam.data.ortho_scale = 2.0
scn.render.filepath = S + "/logs/kit_loose_side.png"
bpy.ops.render.render(write_still=True)
cam.location = (0, 0, 3)
cam.rotation_euler = (0, 0, 0)
scn.render.filepath = S + "/logs/kit_loose_top.png"
bpy.ops.render.render(write_still=True)
print("KIT DONE", report)

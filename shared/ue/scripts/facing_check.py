"""Inside-out surface check: which meshes a visitor sees from their back side.

A one-sided material draws only the side its triangles' winding faces. An open sheet whose winding points away
from the visitor (Blender's recalc_face_normals turns open sheets away from their own centre, which for a room's
wall means away from the room) is then drawn from its back: Lumen gives it almost no bounce light, a baked web
build lights it differently, and the bug hides as "a lighting difference" (the Pantheon's Drum_Lower, Bay_Entrance,
Bay_Apse, Dome_Inner and Gilded_Rosettes, found 2026-12-21 after many lighting rounds).

The check stands at places a visitor can be (reach files of the walk tests, shot viewpoints), casts rays in all
directions, takes the first surface each ray meets (GeometryScript BVH on the source mesh, no physics), and
counts per mesh how often it was met from its back. A mesh fails when most of its hits are from the back,
whether or not its material is two-sided: the Pantheon's inside-out walls all had two-sided materials, which
draw the back but still shade and light it wrongly (Lumen's surface cache and a baked lightmap take the
winding's side). Thin things meant to be seen from both sides (foliage, cloth) sit near half and half. Run it in the editor commandlet after every scene build and before every
package (shared/tools/facing_check.sh wraps it):

    UnrealEditor-Cmd <project> -run=pythonscript -script=shared/ue/scripts/facing_check.py -unattended -nosplash

Settings (environment):
    FACING_MAPS     comma-separated maps (default /Game/Maps/Pantheon)
    FACING_POINTS   comma-separated point files. *.csv: x,y,z of the feet in Blender metres (reach_<state>.csv);
                    *.txt: shot viewpoints "name eye_x eye_y eye_z ..." in Blender metres. Required.
    FACING_EYE      eye height above the feet for csv points, metres (default 1.6)
    FACING_MAX      at most this many points per file, spread evenly (default 150)
    FACING_RAYS     rays per point (default 400)
    FACING_RADIUS   only meshes whose bounds come within this many metres of a point (default 80)
    FACING_OUT      report path (default facing_check.txt in the current directory)
    FACING_FAIL     a mesh fails above this back-hit fraction (default 0.5) ...
    FACING_MIN      ... with at least this many hits (default 20)
    FACING_IGNORE   comma-separated mesh-name substrings never failed (default Foliage,Tree,Hedge,Leaves,Grass,Tuft,Plane: the camera-facing flame and smoke cards)
    FACING_SELFTEST 1: count front hits as back ones, to prove the check can fail (every mesh should fail)
The report lists every mesh met (hits, back hits, fraction, material, two-sided) and ends with the line
"facing check: PASS" or "facing check: FAIL <n> meshes: ...", also written to the log.
"""
import math
import os

import unreal

V, ML = unreal.Vector, unreal.MathLibrary
GS, Q = unreal.GeometryScript_MeshSpatial, unreal.GeometryScript_MeshQueries

MAPS = [m for m in os.environ.get("FACING_MAPS", "/Game/Maps/Pantheon").split(",") if m]
POINTS = [p for p in os.environ.get("FACING_POINTS", "").split(",") if p]
EYE = float(os.environ.get("FACING_EYE", "1.6")) * 100.0
MAXP = int(os.environ.get("FACING_MAX", "150"))
RAYS = int(os.environ.get("FACING_RAYS", "400"))
RADIUS = float(os.environ.get("FACING_RADIUS", "80")) * 100.0
OUT = os.environ.get("FACING_OUT", "facing_check.txt")
FAIL = float(os.environ.get("FACING_FAIL", "0.5"))
MINHITS = int(os.environ.get("FACING_MIN", "20"))
IGNORE = tuple(k for k in os.environ.get("FACING_IGNORE", "Foliage,Tree,Hedge,Leaves,Grass,Tuft,Plane").split(",") if k)
SELFTEST = os.environ.get("FACING_SELFTEST", "0") == "1"


def ue(x, y, z):
    """Blender metres (y forward) to Unreal centimetres (y right), as the projects' exporters do."""
    return V(x * 100.0, -y * 100.0, z * 100.0)


def load_points(path):
    pts = []
    for ln in open(path):
        ln = ln.strip()
        if not ln or ln.startswith("#"):
            continue
        if path.endswith(".csv"):
            try:
                x, y, z = (float(v) for v in ln.split(",")[:3])
            except ValueError:
                continue                                  # header line
            p = ue(x, y, z)
            pts.append(V(p.x, p.y, p.z + EYE))
        else:
            f = ln.split()
            try:
                pts.append(ue(float(f[1]), float(f[2]), float(f[3])))
            except (IndexError, ValueError):
                continue
    if len(pts) > MAXP:                                   # spread evenly over the file's order (the flood's order)
        step = len(pts) / float(MAXP)
        pts = [pts[int(i * step)] for i in range(MAXP)]
    return pts


def directions(n):
    """n directions spread evenly over the sphere (Fibonacci)."""
    out, g = [], math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        z = 1.0 - 2.0 * (i + 0.5) / n
        r = math.sqrt(max(0.0, 1.0 - z * z))
        out.append(V(math.cos(g * i) * r, math.sin(g * i) * r, z))
    return out


_bvh = {}


def bvh(mesh):
    k = mesh.get_path_name()
    if k not in _bvh:
        dm = unreal.DynamicMesh()
        lod = unreal.GeometryScriptMeshReadLOD()
        lod.set_editor_property("lod_type", unreal.GeometryScriptLODType.SOURCE_MODEL)
        r = unreal.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(
            mesh, dm, unreal.GeometryScriptCopyMeshFromAssetOptions(), lod)
        dm = r[0] if isinstance(r, tuple) else dm
        b = GS.build_bvh_for_mesh(dm)
        b = next(x for x in b if isinstance(x, unreal.GeometryScriptDynamicMeshBVH)) if isinstance(b, tuple) else b
        _bvh[k] = (dm, b)
    return _bvh[k]


def two_sided(mat):
    if mat is None:
        return False
    try:
        ov = mat.get_editor_property("base_property_overrides")
        if ov.get_editor_property("override_two_sided"):
            return bool(ov.get_editor_property("two_sided"))
    except Exception:
        pass
    try:
        return bool(mat.get_base_material().get_editor_property("two_sided"))
    except Exception:
        return False


def surfaces():
    """(label, component, mesh, transform, centre, radius) for every drawn static mesh and mesh instance."""
    out = []
    for a in unreal.get_editor_subsystem(unreal.EditorActorSubsystem).get_all_level_actors():
        if a.is_hidden_ed():
            continue
        for c in a.get_components_by_class(unreal.StaticMeshComponent):
            m = c.get_editor_property("static_mesh")
            if m is None or not c.is_visible() or c.get_editor_property("hidden_in_game"):
                continue
            box = m.get_bounding_box()
            lc = (box.min + box.max) * 0.5
            lr = (box.max - box.min).length() * 0.5
            if isinstance(c, unreal.InstancedStaticMeshComponent):
                xfs = [c.get_instance_transform(i, True) for i in range(c.get_instance_count())]
                xfs = [t[1] if isinstance(t, tuple) else t for t in xfs]
            else:
                xfs = [c.get_world_transform()]
            for T in xfs:
                s = T.scale3d
                out.append((a.get_actor_label(), c, m, T, ML.transform_location(T, lc),
                            lr * max(abs(s.x), abs(s.y), abs(s.z))))
    return out


def hits_sphere(o, d, centre, r):
    oc = centre - o
    t = oc.dot(d)
    if t < -r:
        return False
    return (oc - d * t).length() <= r


def first_hit(o, d, near):
    best = None
    for label, c, m, T, centre, r in near:
        if not hits_sphere(o, d, centre, r):
            continue
        lo = ML.inverse_transform_location(T, o)
        ld = ML.inverse_transform_direction(T, d)
        ld = ld * (1.0 / ld.length())
        dm, b = bvh(m)
        h = GS.find_nearest_ray_intersection_with_mesh(dm, b, lo, ld, unreal.GeometryScriptSpatialQueryOptions())
        h = next(x for x in h if isinstance(x, unreal.GeometryScriptRayHitResult)) if isinstance(h, tuple) else h
        if not h.get_editor_property("hit"):
            continue
        p = ML.transform_location(T, h.get_editor_property("hit_position"))
        dist = (p - o).length()
        if best is None or dist < best[0]:
            tid = h.get_editor_property("hit_triangle_id")
            n = Q.get_triangle_face_normal(dm, tid)
            n = n if hasattr(n, "x") else next(v for v in n if hasattr(v, "x"))
            nw = ML.transform_direction(T, n)
            # a mirrored transform reverses the winding; Unreal reverses its culling with it, so the drawn
            # side follows the transformed normal either way
            mid = unreal.GeometryScript_Materials.get_triangle_material_id(dm, tid)
            mid = mid[0] if isinstance(mid, tuple) else mid
            mat = c.get_material(mid) if 0 <= mid < c.get_num_materials() else None
            back = nw.dot(d) > 0
            best = (dist, m.get_name(), label, mat, (not back) if SELFTEST else back)
    return best


def check_map(path, pts, dirs, lines):
    unreal.EditorLoadingAndSavingUtils.load_map(path)
    surf = surfaces()
    tally = {}                                            # mesh -> [hits, back, material, two-sided, actor]
    for o in pts:
        near = [s for s in surf if (s[4] - o).length() - s[5] <= RADIUS]
        for d in dirs:
            b = first_hit(o, d, near)
            if b is None:
                continue
            _dist, mesh, label, mat, back = b
            ts = two_sided(mat)
            t = tally.setdefault(mesh, [0, 0, mat.get_name() if mat else "-", ts, label])
            t[0] += 1
            if back:
                t[1] += 1
    bad = []
    lines.append("# %s: %d points, %d rays each, %d surfaces" % (path, len(pts), len(dirs), len(surf)))
    for mesh, (n, back, mat, ts, label) in sorted(tally.items(), key=lambda kv: -kv[1][1] / max(1, kv[1][0])):
        frac = back / float(n)
        flag = n >= MINHITS and frac > FAIL and not any(k in mesh for k in IGNORE)
        if flag:
            bad.append("%s (%s, %.0f%% of %d hits from the back)" % (mesh, path.split("/")[-1], 100 * frac, n))
        lines.append("%s\t%s\thits %d\tback %d\t%.2f\t%s\ttwo-sided %s\t%s" % (
            "FAIL" if flag else "ok", mesh, n, back, frac, mat, ts, label))
    return bad


def main():
    if not POINTS:
        raise SystemExit("facing check: set FACING_POINTS to reach_<state>.csv and/or shot viewpoint files")
    pts = []
    for p in POINTS:
        pts += load_points(p)
    dirs = directions(RAYS)
    lines, bad = [], []
    for m in MAPS:
        bad += check_map(m, pts, dirs, lines)
    verdict = "facing check: PASS" if not bad else "facing check: FAIL %d meshes: %s" % (len(bad), "; ".join(bad))
    lines.append(verdict)
    open(OUT, "w").write("\n".join(lines) + "\n")
    unreal.log_warning(verdict)


main()

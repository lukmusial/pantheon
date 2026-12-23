"""The browser version's own copies of the two state maps, with lighter architecture (web only).

    "/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd" "$PWD/colosseum/ue/Colosseum/Colosseum.uproject" \
        -run=pythonscript -script="$PWD/colosseum/ue/scripts/web_arch.py" -EnablePlugins=GeometryScripting \
        -unattended -nosplash -stdout

Copies /Game/Maps/Past and /Game/Maps/Ruin to /Game/Web/Maps/Past and /Game/Web/Maps/Ruin, and gives every
architecture mesh there of at least COLOSSEUM_WEB_MIN_TRIS triangles (default 1000) a copy under
/Game/Web/Architecture/ (the same sub-paths) simplified to a geometric tolerance of COLOSSEUM_WEB_TOL centimetres (default 0.5;
hard edges and UV seams are kept). Its complex collision (the mesh's ComplexCollisionMesh, a second copy under
/Game/Web/Collision/...) is the Mac mesh's own triangles wherever the walking visitor can touch them (near any place the
walk test reached, renders/walk/r10) and a copy simplified to COLOSSEUM_WEB_COLL_TOL centimetres (default 2) elsewhere, so
the web walk reaches exactly the Mac's places; a mesh no component collides with gets no collision. With COLOSSEUM_WEB_COLL_DATA=1 (the
default) no collision copy is cooked: the copies cook no collision triangles, and the same collision triangles (and those
of the colliding Mac meshes left alone before, which then get verbatim copies) ship as compact mesh data in
Content/WebData/coll.bin, which AColosseumWebCollision cooks when the web maps load (ColosseumWebCollision.h). The architecture is
not Nanite and cooks its complex collision from the same
triangles (complex-as-simple, which the copy keeps), so both the drawn mesh and its collision shrink; the Arch of
Constantine's reliefs alone were 934,000 triangles. Only the web reads the copies: AColosseumTime loads the web maps
under PLATFORM_WASM, and colosseum/tools/web_package.sh cooks them in place of the Mac maps. Run it again after
ue/build.sh past or ruin. Needs the GeometryScripting plugin, enabled on the command line for this run only.
"""
import bisect
import hashlib
import json
import math
import collections
import os
import time
import struct
import unreal

assets = unreal.EditorAssetLibrary
actors_sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
TOL = float(os.environ.get("COLOSSEUM_WEB_TOL", "0.5"))
COLL_TOL = float(os.environ.get("COLOSSEUM_WEB_COLL_TOL", "2.0"))
MIN_TRIS = int(os.environ.get("COLOSSEUM_WEB_MIN_TRIS", "1000"))
# plants are cards of separate leaves, which simplifying to a tolerance removes (the trees were bare in the first web copy)
# how far (cm) each mesh lies from the nearest place a visitor can stand: the reach flood's reach_<state>.csv (Blender
# metres of the feet, ColosseumWalkTests; the Mac's, and reach_<state>_web.csv the web's) in COLOSSEUM_WEB_REACH
# (default colosseum/renders/walk/r10); missing files mean 0 everywhere
REACH = os.environ.get("COLOSSEUM_WEB_REACH", os.path.join(os.path.dirname(__file__), "..", "..", "renders", "walk", "r10"))
PIXEL = float(os.environ.get("COLOSSEUM_WEB_PIXEL", "0.001"))     # one pixel at 1080p and 90 degrees, per cm of distance
COLL_PIXEL = float(os.environ.get("COLOSSEUM_WEB_COLL_PIXEL", "0.005"))
WEB_FIGURES = os.environ.get("COLOSSEUM_WEB_FIGURES", "1") == "1"   # the emperor and guards on web copies (plain eyes)
WEB_GROOMS = os.environ.get("COLOSSEUM_WEB_GROOMS", "0") == "1"     # 1: keep their grooms, bound to the copies
# the festive garlands (blender/festive.py: Festoon, FestoonB, Pendant, Podium0/1/Box, all MI_FestiveGarland) are alpha-cut
# leaf cards like the foliage: simplified they lost every card (3193 -> 134 triangles, 1388 -> 6), so the web showed
# only their ribbons (crowd25, 2026-12-21)
# the Meta Sudans (Drum 25808 -> 3977 with spiky holes, Cone 25344 -> 3142, Fall 6128 -> 1128) look broken simplified
# beside the fountain, where the visitor stands (crowd26)
# crowd27: those two holds (and the guard's per-mesh ones) gave way to the drawn error rule below; the garlands' cards
# stay held by the guard's masked-material rule. KEEP is now the plant cards only.
KEEP = ("Foliage", "Tree", "Hedge", "Leaves", "Grass")
# where a visitor can touch the architecture, its web collision is the Mac mesh's own triangles (see touch_collision):
# the walk is sensitive to 1-7 cm (a coarse copy holed the arena sand and sealed the arena, moved a wall 1.3 cm and opened
# the Venus and Roma side stairs, lost the aisles' chamfered step edges). COLOSSEUM_WEB_EXACT_COLL still names meshes
# (substrings) that stay on the Mac mesh altogether, drawn and collision (its own cooked collision, as on the Mac). The
# default: the Ruin's broken third-storey top and the crust below it, where a switch at Top from the Past lands (the Mac
# capsule finds the wall top's edge unwalkable and drops onto the crust; exact coll.bin triangles there still stood).
# Round 16: the Ruin's four meshes there did not change the landing; what differs is where the Past start lands: the
# start search (Monuments::FindFreeFloor) takes the nearest floor on a ring of columns 25 cm out, and on the flat gallery
# floor two columns tie to a fraction of a millimetre, so the 0.3 mm lattice of coll.bin picked the other column (the web
# start stood 19 cm off). The default is now the Past's top gallery around the Top viewpoint (size14/near.txt).
EXACT_COLL = tuple(k for k in os.environ.get(
    "COLOSSEUM_WEB_EXACT_COLL", "Past_GalleryStone_30,Past_GalleryStone_31,Past_GalleryWood_30,Past_GalleryWood_31,"
    "Past_CaveaWall_30,Past_CaveaWall_31,Past_MarbleTrim_30,Past_MarbleTrim_31,Past_Railing_30,Past_Railing_31,"
    "Past_Vaults_31,Past_GalleryColumn,Past_WallPanel").split(",") if k)
# the web copies build without a lightmap UV channel (the web has no static lighting; the Mac meshes generate one):
# one UV less per vertex and no vertex splits along the lightmap charts
NO_LMUV = os.environ.get("COLOSSEUM_WEB_NO_LMUV", "1") == "1"
# coll.bin CWC2 (COLOSSEUM_WEB_COLL_PAR=1): a new vertex is stored as its change from the parallelogram prediction
# (ColosseumWebCollision.cpp MeshFor); the same triangles and lattice, 0.5 MB less after the pak's Oodle (round 17)
COLL_PAR = os.environ.get("COLOSSEUM_WEB_COLL_PAR", "1") == "1"
# the touch region: every TOUCH_CELL cm cell within TOUCH_XY cells across and TOUCH_Z cells up or down of the feet of a
# place the walk test reached, on the Mac or the web, in either state (all reach_*.csv in COLOSSEUM_WEB_REACH)
TOUCH_CELL = float(os.environ.get("COLOSSEUM_WEB_TOUCH_CELL", "100"))
TOUCH_XY = int(os.environ.get("COLOSSEUM_WEB_TOUCH_XY", "2"))
TOUCH_Z = int(os.environ.get("COLOSSEUM_WEB_TOUCH_Z", "3"))
# the switch test (and a player) changes state where a viewpoint stands and lands on whatever the other state has below or
# beside: places the reach flood never walks (the Ruin has no gallery at Top: the Mac capsule falls off the third storey's
# broken wall top onto the crust 5.5 m below, while a coarse copy of that wall top held the web capsule). The column under
# each standing viewpoint's eye (Blender metres, as in ColosseumVisitor.cpp MakeViewpoints) joins the touch region, from
# SWITCH_DOWN cm below the eye to 1 m above it, in both states.
SWITCH_EYES = ((20.0, -4.0, 1.7), (26.0, 4.0, 1.7), (10.0, 72.3, 1.7), (17.5, 64.0, 1.6), (-14.0, -44.0, 16.0),
               (-12.0, -47.5, 13.25), (8.6, -67.6, 32.6), (-9.0, -6.5, 1.7), (-20.0, 0.0, -4.5), (35.0, 104.0, 1.7),
               (-108.0, -45.0, 1.1), (-108.0, -70.0, 1.1))
SWITCH_DOWN = float(os.environ.get("COLOSSEUM_WEB_SWITCH_DOWN", "1200"))
# inside the touch region only what the walking capsule's floor, step-up and side tests meet stays exact (COLOSSEUM_WEB_BAND=1):
# near-horizontal faces (|normal z| > WALK_NZ: floors, treads, sills) and any face that reaches into the band from BAND_DOWN cm
# below to BAND_UP cm above the feet of a reached place within BAND_XY 50 cm columns across (risers, kerbs, jamb and wall
# feet). The rest of the region (higher walls, vaults, decoration) comes from a copy simplified to REST_TOL cm.
BAND = os.environ.get("COLOSSEUM_WEB_BAND", "0") == "1"   # 0: round 10 rule (all exact); r2 failed parity, see handover
WALK_NZ = float(os.environ.get("COLOSSEUM_WEB_WALK_NZ", "0.7"))
BAND_UP = float(os.environ.get("COLOSSEUM_WEB_BAND_UP", "60"))
BAND_DOWN = float(os.environ.get("COLOSSEUM_WEB_BAND_DOWN", "50"))
BAND_XY = int(os.environ.get("COLOSSEUM_WEB_BAND_XY", "2"))
REST_TOL = float(os.environ.get("COLOSSEUM_WEB_REST_TOL", "2"))
EXACT_TOL = float(os.environ.get("COLOSSEUM_WEB_EXACT_TOL", "0.05"))   # cm; 0 keeps the band's triangles untouched
COLOSSUS = ("/Game/Statues/apollo_belvedere_colossus", "/Game/Statues/apollo_belvedere")   # Mac mesh, web mesh
MAPS = os.environ.get("COLOSSEUM_WEB_MAPS", "Past,Ruin").split(",")
# 1: the copies cook no collision triangles; their collision triangles ship as compact mesh data in Content/WebData/coll.bin
# (staged for the web only) and AColosseumWebCollision cooks them at load. 0: cooked complex collision copies (round 10).
COLL_DATA = os.environ.get("COLOSSEUM_WEB_COLL_DATA", "1") == "1"
# with COLL_DATA, the colliding Mac meshes the copies used to leave alone (small ones, little to simplify) get a verbatim
# web copy too, so their collision ships as data as well
COLL_MAC = os.environ.get("COLOSSEUM_WEB_COLL_MAC", "1") == "1"
COLL_BFS = os.environ.get("COLOSSEUM_WEB_COLL_BFS", "1") == "1"   # coll.bin triangles in breadth-first order (bfs_order)
COLL_GRID = 1.0 / 32   # cm: the positions' lattice in coll.bin (0.3 mm)
COLL_BIN = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir()), "WebData", "coll.bin")


def log(s):
    unreal.log_warning("[colosseum] web_arch: " + s)


def read(m):
    dm = unreal.DynamicMesh()
    lod = unreal.GeometryScriptMeshReadLOD()
    lod.set_editor_property("lod_type", unreal.GeometryScriptLODType.SOURCE_MODEL)
    dm, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_from_static_mesh(
        m, dm, unreal.GeometryScriptCopyMeshFromAssetOptions(), lod)
    return dm if outcome == unreal.GeometryScriptOutcomePins.SUCCESS else None


def write(dm, m):
    opts = unreal.GeometryScriptCopyMeshToAssetOptions()
    for k, v in (("enable_recompute_normals", False), ("enable_recompute_tangents", False), ("emit_transaction", False)):
        try:
            opts.set_editor_property(k, v)
        except Exception:  # noqa: BLE001
            pass
    dm, outcome = unreal.GeometryScript_AssetUtils.copy_mesh_to_static_mesh(
        dm, m, opts, unreal.GeometryScriptMeshWriteLOD())
    return outcome == unreal.GeometryScriptOutcomePins.SUCCESS


STATS = []
BLOB = {}   # web copy path -> its record in coll.bin
done = {}   # Mac mesh path -> its web copy or None, across both maps
FAR = {}    # Mac mesh path -> its distance in the map converted first (a mesh shared by both maps takes the nearer)
XFS = {}    # Mac mesh path -> the world transforms of its components (both maps)
COLL_ON = set()   # Mac mesh paths that some component collides with


def reach_cells(state, cell=300.0):
    """The reach flood's standing places (Unreal cm, body middle), one per cell of `cell` cm."""
    path = os.path.join(REACH, "reach_%s.csv" % state.lower())
    if not os.path.exists(path):
        log("no %s: distances are 0" % path)
        return []
    cells = {}
    for line in open(path).read().split("\n")[1:]:
        f = line.split(",")
        if len(f) == 3:
            x, y, z = float(f[0]) * 100, -float(f[1]) * 100, float(f[2]) * 100 + 90
            cells.setdefault((int(x // cell), int(y // cell), int(z // cell)), (x, y, z))
    return list(cells.values())


def distance(points, lo, hi, cell=300.0):
    """cm from the box lo..hi to the nearest point, less the cells' own size (never more than the truth)."""
    best = 1e12
    for x, y, z in points:
        dx = max(0.0, lo.x - x, x - hi.x)
        dy = max(0.0, lo.y - y, y - hi.y)
        dz = max(0.0, lo.z - z, z - hi.z)
        d = dx * dx + dy * dy + dz * dz
        if d < best:
            best = d
    return max(0.0, best ** 0.5 - cell * 0.87) if points else 0.0


def simplified(src, tol, bare=False):
    dm = read(src)
    if dm is None:
        return None
    if bare:
        # collision needs no normals, UVs or their seams: drop them and weld, so the simplifier can merge freely
        try:
            unreal.GeometryScript_MeshEdits.discard_mesh_attributes(dm)
            unreal.GeometryScript_MeshRepair.weld_mesh_edges(dm, unreal.GeometryScriptWeldEdgesOptions())
        except Exception as e:  # noqa: BLE001
            log("bare copy of %s: %s" % (src.get_name(), e))
    return unreal.GeometryScript_MeshSimplification.apply_simplify_to_tolerance(
        dm, tol, unreal.GeometryScriptSimplifyMeshOptions())


# ---------------------------------------------------------------- drawn error rule (crowd27, 2026-12-21)
# Every drawn copy keeps its shape to within ERR_PX pixels (default 1) at 1920 x 1080 and the visitor's normal 90 degree
# field of view, seen from the nearest place the visitor's eye can be (the rule the textures follow: capped by their
# on-screen size at normal view). Allowed error, cm: PX_ANGLE * max(NEAR_MIN, near - NEAR_SLACK), PX_ANGLE =
# ERR_PX * 2 tan(45 deg) / 1920 (0.00104 per cm). near: cm from the nearest eye position to any vertex of the mesh under
# any of its components' transforms in either map (colosseum/tools/eye_field.py: a 50 cm distance field of the eye,
# walkable floor of the reach flood + 152 cm; flying does not count, so what only a flyer gets close to counts as far).
# NEAR_MIN 30 cm is the capsule radius; NEAR_SLACK covers where the eye may be beyond the flood's points (eye height
# to 25 cm, a visitor between flood points 35 cm); the distance to the points themselves is exact (eye_exact).
# The error is measured both ways (MeasureDistancesBetweenMeshes, symmetric: every vertex of either mesh to the other's
# surface). The simplifier's own tolerance is one-sided (the copy's vertices to the source), so it folded away what
# sticks out: the fence posts and spikes round the Arch of Constantine (64798 -> 1853 triangles at "0.5 cm"), the
# festival drapes and standards (97-99 % dropped), the door columns. A copy that fails is searched by triangle count
# (QEM to a count) for the fewest triangles that pass, ERR_STEPS bisections; a copy that needs more than 85 % of the
# source's triangles is not made (the Mac mesh is used, as before). Collision copies keep their own rule (below).
ERR_PX = float(os.environ.get("COLOSSEUM_WEB_ERR_PX", "1"))
PX_ANGLE = ERR_PX * 2.0 * math.tan(math.radians(float(os.environ.get("COLOSSEUM_WEB_PX_FOV", "90")) / 2)) / float(
    os.environ.get("COLOSSEUM_WEB_PX_W", "1920"))
NEAR_MIN = float(os.environ.get("COLOSSEUM_WEB_NEAR_MIN", "30"))
NEAR_SLACK = float(os.environ.get("COLOSSEUM_WEB_NEAR_SLACK", "60"))
ERR_STEPS = int(os.environ.get("COLOSSEUM_WEB_ERR_STEPS", "7"))
ERR_SAMPLES = int(os.environ.get("COLOSSEUM_WEB_ERR_SAMPLES", "1500"))   # vertices per transform for `near`
NEAR_EYE = {}   # Mac mesh path -> near (cm), the smaller of both maps
EYE_FIELDS = {}
RULE_LOG = []


def eye_field(state):
    """(layout, uint16 array) of the eye distance field of state, built by eye_field.py when missing or stale."""
    import array
    import subprocess
    st = state.lower()
    if st in EYE_FIELDS:
        return EYE_FIELDS[st]
    EYE_FIELDS[st] = None
    src = os.path.join(REACH, "reach_%s.csv" % st)
    if not os.path.exists(src):
        log("no %s: every copy keeps its error for the nearest distance (%.0f cm)" % (src, NEAR_MIN))
        return None
    sha = hashlib.sha1(open(src, "rb").read()).hexdigest()
    meta_p, bin_p = os.path.join(CACHE_DIR, "eye_%s.json" % st), os.path.join(CACHE_DIR, "eye_%s.bin" % st)
    meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
    if meta.get("reach_sha") != sha or not os.path.exists(bin_p):
        tools = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools")
        r = subprocess.run([os.path.join(tools, "polychromy_venv", "bin", "python"), os.path.join(tools, "eye_field.py"),
                            REACH, CACHE_DIR, st], capture_output=True, text=True)
        log("eye field %s: %s" % (st, (r.stdout + r.stderr).strip()[-300:]))
        meta = json.load(open(meta_p)) if os.path.exists(meta_p) else {}
        if meta.get("reach_sha") != sha:
            return None
    a = array.array("H")
    a.frombytes(open(bin_p, "rb").read())
    EYE_FIELDS[st] = (meta, a)
    return EYE_FIELDS[st]


# The field holds the distance to the eyes snapped to voxel centres (up to EYE_SNAP cm off), and a query point is up
# to half a voxel diagonal from the voxel it reads: so the field only bounds the distance, within about 90 cm both
# ways. That made a floor the visitor stands on (eye 152 cm above it) read as 83 cm near. The bounds now only prune;
# a point that may be the nearest is measured exactly against the eye positions themselves (eye_exact, within
# REFINE_MAX cm; farther, the lower bound stands: its error is then small against the distance).
EYE_SNAP = 25.0 * math.sqrt(3.0)
EYE_CELL = 200.0
REFINE_MAX = float(os.environ.get("COLOSSEUM_WEB_REFINE_MAX", "800"))
EYE_PTS = {}


def _eye_bounds(f, p):
    """(lower, upper) bounds of the eye's distance (cm) from the point p (x, y, z) read from the field f (the field
    is 1-Lipschitz; outside the grid, where no eye lies, the way to the grid less a voxel bounds it from below)."""
    meta, a = f
    v, (nx, ny, nz) = meta["vox"], meta["n"]
    ix, iy, iz = (min(n - 1, max(0, int(round((c - o) / v)))) for c, o, n in zip(p, meta["origin"], (nx, ny, nz)))
    off = math.sqrt(sum((c - o - i * v) ** 2 for c, o, i in zip(p, meta["origin"], (ix, iy, iz))))
    d = a[(ix * ny + iy) * nz + iz]
    return max(0.0, d - off - EYE_SNAP, off - v - EYE_SNAP), (d + off + EYE_SNAP if off <= v else 1e12)


def eye_points(st):
    """{cell: [(x, y, z)]} of the eye positions of state st, cm, in EYE_CELL cells (placed as eye_field.py does)."""
    if st not in EYE_PTS:
        f = EYE_FIELDS.get(st)
        eye = f[0].get("eye", 152.0) if f else 152.0
        h = {}
        with open(os.path.join(REACH, "reach_%s.csv" % st)) as fh:
            next(fh)
            for line in fh:
                x, y, z = (float(v) for v in line.split(",")[:3])
                q = (x * 100.0, -y * 100.0, z * 100.0 + eye)
                h.setdefault(tuple(int(math.floor(c / EYE_CELL)) for c in q), []).append(q)
        EYE_PTS[st] = h
    return EYE_PTS[st]


def eye_exact(st, p, upper):
    """cm from p to the nearest eye position of st, when nearer than upper (else upper)."""
    h = eye_points(st)
    k = int(math.ceil(upper / EYE_CELL))
    cx, cy, cz = (int(math.floor(c / EYE_CELL)) for c in p)
    px, py, pz = p
    best = upper * upper
    for i in range(cx - k, cx + k + 1):
        for j in range(cy - k, cy + k + 1):
            for l in range(cz - k, cz + k + 1):
                for q in h.get((i, j, l), ()):
                    d = (q[0] - px) ** 2 + (q[1] - py) ** 2 + (q[2] - pz) ** 2
                    if d < best:
                        best = d
    return math.sqrt(best)


def near_eye(dm, xfs, f, samples=None, st=None):
    """cm from the nearest eye position of state st (field f) to the vertices of dm under the transforms xfs (0 when
    unknown); samples: vertices tried per transform (ERR_SAMPLES)."""
    if f is None or not xfs or dm is None:
        return 0.0
    out = unreal.GeometryScript_MeshQueries.get_all_vertex_positions(dm, True)
    vl = next((x for x in (out if isinstance(out, tuple) else (out,)) if isinstance(x, unreal.GeometryScriptVectorList)),
              None)
    pts = list(unreal.GeometryScript_List.convert_vector_list_to_array(vl)) if vl is not None else []
    if not pts:
        return 0.0
    pts = pts[::max(1, len(pts) // (samples or ERR_SAMPLES))]
    lo = [min(getattr(q, k) for q in pts) for k in "xyz"]
    hi = [max(getattr(q, k) for q in pts) for k in "xyz"]
    mid = unreal.Vector(*((a + b) / 2 for a, b in zip(lo, hi)))
    rad = math.sqrt(sum((b - a) ** 2 for a, b in zip(lo, hi))) / 2
    order = []
    for xf in xfs:
        c = xf.transform_location(mid)
        s = xf.get_editor_property("scale3d")
        order.append((_eye_bounds(f, (c.x, c.y, c.z))[0] - rad * max(abs(s.x), abs(s.y), abs(s.z)), xf))
    best = 1e12
    for lb, xf in sorted(order, key=lambda t: t[0]):
        if lb >= best:
            break
        for q in pts:
            w = xf.transform_location(q)
            p = (w.x, w.y, w.z)
            low, up = _eye_bounds(f, p)
            if low >= best:
                continue
            if st is None or low > REFINE_MAX:
                best = low
            else:
                best = eye_exact(st, p, min(up, best))
    return best


def eye_pass(state):
    """NEAR_EYE for every architecture mesh of the Mac map of state (the nearer of both maps)."""
    f = eye_field(state)
    unreal.EditorLoadingAndSavingUtils.load_map("/Game/Maps/" + state)
    xfs = collections.defaultdict(list)
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.StaticMeshComponent):
            mesh = c.get_editor_property("static_mesh")
            if mesh is not None and mesh.get_path_name().startswith("/Game/Architecture/"):
                xfs[mesh.get_path_name()].append(c.get_world_transform())
    EYE_XFS[state.lower()] = dict(xfs)
    t0 = time.time()
    for k, xl in xfs.items():
        d = near_eye(read(unreal.load_asset(k)), xl, f, None, state.lower()) if f is not None else 0.0
        NEAR_EYE[k] = min(NEAR_EYE.get(k, 1e12), d)
    log("%s: eye distance of %d meshes in %.0f s" % (state, len(xfs), time.time() - t0))


def allowed_error(key):
    """cm the drawn copy of the mesh at path key may deviate (the rule above)."""
    return round(PX_ANGLE * max(NEAR_MIN, NEAR_EYE.get(key, 0.0) - NEAR_SLACK), 4)


def deviation(a, b):
    """The largest distance (cm) between the meshes a and b, both ways (1e9 when it cannot be measured)."""
    if a is None or b is None:
        return 1e9
    opts = unreal.GeometryScriptMeasureMeshDistanceOptions()
    opts.set_editor_property("symmetric", True)
    r = unreal.GeometryScript_MeshComparison.measure_distances_between_meshes(a, b, opts)
    nums = [x for x in (r if isinstance(r, tuple) else (r,)) if isinstance(x, float)]
    return nums[0] if nums else 1e9


def _append(dst, dm):
    """dm appended to dst (all attributes of either kept), dst returned."""
    unreal.GeometryScript_MeshEdits.append_mesh(dst, dm, unreal.Transform(), False,
                                               unreal.GeometryScriptAppendMeshOptions())
    return dst


def _copy(dm):
    return _append(unreal.DynamicMesh(), dm)


def to_tolerance(dm, tol):
    """A copy of dm simplified to tol cm (the simplifier's one-sided tolerance)."""
    return unreal.GeometryScript_MeshSimplification.apply_simplify_to_tolerance(
        _copy(dm), tol, unreal.GeometryScriptSimplifyMeshOptions())


def to_count(dm, n):
    """A copy of dm simplified to n triangles (QEM)."""
    return unreal.GeometryScript_MeshSimplification.apply_simplify_to_triangle_count(
        _copy(dm), max(1, int(n)), unreal.GeometryScriptSimplifyMeshOptions())


def drawn_copy(orig, err, before, cap=0.85):
    """(the drawn copy of the mesh orig within err cm of it both ways or None: not worth making (more than cap of its
    triangles), deviation cm, tries)."""
    dm = to_tolerance(orig, err)
    d, tries = deviation(orig, dm), 1
    if d <= err:
        return dm, d, tries
    lo, hi = count(dm), int(cap * before)
    if lo >= hi:
        return None, d, tries
    best = to_count(orig, hi)
    bd, tries = deviation(orig, best), tries + 1
    if bd > err:
        return None, bd, tries
    hi = count(best)
    for _ in range(ERR_STEPS):
        if hi - lo <= max(8, hi // 20):
            break
        c = to_count(orig, int(math.sqrt(max(1, lo) * hi)))
        dc, tries = deviation(orig, c), tries + 1
        if dc <= err and count(c) < hi:
            best, bd, hi = c, dc, count(c)
        else:
            lo = int(math.sqrt(max(1, lo) * hi))
    return best, bd, tries


# ---------------------------------------------------------------- per-piece nearness (crowd28, 2026-12-21)
# A mesh's nearest eye is often one small part of it: the Arch of Constantine's reliefs are 2 m from the path at the
# plinth and 20 m up on the attic. So the rule above is applied per piece: the mesh is split into its vertex-connected
# parts (SplitMeshByVertexOverlap, 0.01 cm, so UV and normal seams do not split a part); parts under PIECE_MIN
# triangles are gathered by the PIECE_CELL cm cell (mesh space) of their bounds' centre. Each piece gets its own nearest
# eye (near_eye, both Mac maps, PIECE_SAMPLES vertices per transform) and its own allowed error. Pieces whose errors lie
# within a factor PIECE_BAND share one simplification at the smallest of their errors (a band), measured both ways
# against the band's own source triangles (drawn_copy, searched up to all of its triangles: a band may stay exact). The
# bands are joined into the copy; the copy's 85 % rule (Mac mesh) and the guard still apply to the whole.
PIECES = os.environ.get("COLOSSEUM_WEB_PIECES", "1") == "1"
# meshes (name parts, comma separated) whose drawn copy is made the old way (crowd26: simplified(src, tol), no rule), e.g.
# the Arch of Constantine's reliefs, shapeless in the source and due to be replaced by real models
OLD_COPY = tuple(k for k in os.environ.get("COLOSSEUM_WEB_OLD_COPY", "").split(",") if k)
PIECE_MIN = int(os.environ.get("COLOSSEUM_WEB_PIECE_MIN", "500"))
PIECE_CELL = float(os.environ.get("COLOSSEUM_WEB_PIECE_CELL", "200"))
PIECE_SAMPLES = int(os.environ.get("COLOSSEUM_WEB_PIECE_SAMPLES", "400"))
PIECE_BAND = float(os.environ.get("COLOSSEUM_WEB_PIECE_BAND", "1.25"))
EYE_XFS = {}   # state -> Mac mesh path -> its components' world transforms in that Mac map (eye_pass)


def eye_key(path):
    """What the pieces' errors of the mesh at path depend on: the rule's settings, both eye fields, its transforms."""
    s = [PIECES, PIECE_MIN, PIECE_CELL, PIECE_SAMPLES, PIECE_BAND, PX_ANGLE, NEAR_MIN, NEAR_SLACK]
    for st in sorted(EYE_XFS):
        f = EYE_FIELDS.get(st)
        s.append((st, f[0].get("reach_sha") if f else None, sorted(_xf(x) for x in EYE_XFS[st].get(path, []))))
    return _sha(*s)


def _bounds(dm):
    b = unreal.GeometryScript_MeshQueries.get_mesh_bounding_box(dm)
    lo, hi = b.get_editor_property("min"), b.get_editor_property("max")
    return (lo.x, lo.y, lo.z), (hi.x, hi.y, hi.z)


def piece_near(dm, path):
    """cm from the nearest eye (either Mac map that uses the mesh at path) to dm, a part of that mesh."""
    best = None
    for st, xs in EYE_XFS.items():
        if xs.get(path):
            f = eye_field(st)
            d = near_eye(dm, xs[path], f, PIECE_SAMPLES, st) if f is not None else 0.0
            best = d if best is None else min(best, d)
    return best if best is not None else NEAR_EYE.get(path, 0.0)


def pieces(dm, path):
    """[(piece, its allowed error cm)] of dm, the mesh at path (the per-piece rule above)."""
    r = unreal.GeometryScript_MeshDecomposition.split_mesh_by_vertex_overlap(dm, None, 0.01)
    parts = next((x for x in (r if isinstance(r, tuple) else (r,)) if not isinstance(x, unreal.DynamicMesh)), [])
    big, cells = [], {}
    for p in parts:
        n = count(p)
        if n == 0:
            continue
        if n >= PIECE_MIN:
            big.append(p)
            continue
        lo, hi = _bounds(p)
        cell = tuple(int(math.floor((a + b) / 2 / PIECE_CELL)) for a, b in zip(lo, hi))
        cells[cell] = _append(cells[cell] if cell in cells else unreal.DynamicMesh(), p)
    return [(p, round(PX_ANGLE * max(NEAR_MIN, piece_near(p, path) - NEAR_SLACK), 4))
            for p in big + list(cells.values())]


def _lost(src, what, want, got):
    """None (the whole-mesh rule applies) after logging that joining src's pieces lost triangles."""
    RULE_LOG.append("lost %s %s join %d -> %d triangles: whole-mesh rule" % (src.get_name(), what, want, got))
    log("pieces of %s: %s join kept %d of %d triangles, whole-mesh rule used" % (src.get_name(), what, got, want))
    return None


def piece_copy(src, orig, before):
    """(the drawn copy of src made piece by piece, its largest deviation cm, its largest deviation over the allowed
    error, tries) or None when src is one piece (the whole-mesh rule then applies)."""
    path = src.get_path_name()
    ps = pieces(_copy(orig), path)
    if len(ps) <= 1:
        return None
    # (a join can drop triangles: AppendMesh refuses one it cannot add, the "NewTriID >= 0" ensure. Every join is
    # counted; a copy that lost any falls back to the whole-mesh rule.)
    if sum(count(p) for p, _ in ps) != before:
        return _lost(src, "pieces", before, sum(count(p) for p, _ in ps))
    bands = {}
    for p, e in ps:
        b = int(math.floor(math.log(max(e, 1e-3)) / math.log(PIECE_BAND)))
        g = bands.setdefault(b, [unreal.DynamicMesh(), e, 0, 0])
        _append(g[0], p)
        g[1], g[2], g[3] = min(g[1], e), g[2] + 1, g[3] + count(p)
    out, worst, ratio, tries, exact, want = unreal.DynamicMesh(), 0.0, 0.0, 0, 0, 0
    for b in sorted(bands):
        g, e, k, n0 = bands[b]
        n = count(g)
        if n != n0:
            return _lost(src, "band", n0, n)
        c, d, t = drawn_copy(g, e, n, 1.0)   # (a band may keep all of its triangles: the whole's 85 % rule decides)
        tries += t
        if c is None:   # (the band keeps its triangles: exact)
            c, d, exact = g, 0.0, exact + n
        _append(out, c)
        want += count(c)
        if count(out) != want:
            return _lost(src, "copy", want, count(out))
        worst, ratio = max(worst, d), max(ratio, d / e)
        RULE_LOG.append("band %s err %.3f pieces %d %d -> %d dev %.3f%s" % (
            src.get_name(), e, k, n, count(c), d, " EXACT" if c is g else ""))
    RULE_LOG.append("pieces %s %d pieces %d bands err %.3f..%.3f exact %d" % (
        src.get_name(), len(ps), len(bands), min(e for _, e in ps), max(e for _, e in ps), exact))
    return out, worst, ratio, tries


def no_lightmap_uvs(m):
    """m (a web copy) builds no lightmap UVs (NO_LMUV); write() then builds it with the target LOD's setting."""
    if not NO_LMUV or m is None:
        return
    try:
        lib = unreal.EditorStaticMeshLibrary
        bs = lib.get_lod_build_settings(m, 0)
        if bs.get_editor_property("generate_lightmap_u_vs"):
            bs.set_editor_property("generate_lightmap_u_vs", False)
            lib.set_lod_build_settings(m, 0, bs)
        m.set_editor_property("light_map_coordinate_index", 0)
    except Exception as e:  # noqa: BLE001
        log("lightmap UVs of %s: %s" % (m.get_name(), e))


def copy_of(src, folder, dm):
    dest = folder + src.get_path_name().split(".")[0][len("/Game"):]
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    m = assets.duplicate_asset(src.get_path_name().split(".")[0], dest)
    if folder == "/Game/Web":
        no_lightmap_uvs(m)
    if m is None or not write(dm, m):
        log("could not write %s" % dest)
        return None
    return m


def _varint(out, v):
    while v >= 0x80:
        out.append((v & 0x7F) | 0x80)
        v >>= 7
    out.append(v)


def bfs_order(tris):
    """tris in breadth-first order over shared vertices (round 16): each triangle's corners are then recent vertices, so
    the back references and the position deltas stay small and coll.bin compresses to about 60% (lzma: references 7.7 to
    2.5 MB, positions 6.7 to 6.3). The same triangles, corners in their own order (same winding); only the order changes."""
    if not COLL_BFS:
        return tris
    vt = {}
    for i, t in enumerate(tris):
        for v in t:
            vt.setdefault(v, []).append(i)
    seen, out = [False] * len(tris), []
    for s in range(len(tris)):
        if seen[s]:
            continue
        seen[s] = True
        q = collections.deque([s])
        while q:
            i = q.popleft()
            out.append(tris[i])
            for v in tris[i]:
                for j in vt[v]:
                    if not seen[j]:
                        seen[j] = True
                        q.append(j)
    return out


def coll_record(path, dm):
    """dm's triangles as a coll.bin record (AColosseumWebCollision::MeshFor reads it): vertices in first-use order,
    each axis a run of zigzag LEB128 changes on the COLL_GRID lattice (from the vertex before; with COLL_PAR from the
    parallelogram prediction where the new vertex's triangle has its other two corners and an earlier triangle on their
    edge), then per corner 0 (the next new vertex) or how many vertices before the next new one it is."""
    q, lu = unreal.GeometryScript_MeshQueries, unreal.GeometryScript_List
    pos = lu.convert_vector_list_to_array(_out(q.get_all_vertex_positions(dm, False), unreal.GeometryScriptVectorList))
    tris = lu.convert_triangle_list_to_array(_out(q.get_all_triangle_indices(dm, False), unreal.GeometryScriptTriangleList))
    remap, order, codes, nxt, nt, faces = {}, [], bytearray(), 0, 0, []
    for t in bfs_order([(t.x, t.y, t.z) for t in tris if t.x >= 0]):
        nt += 1
        face = []
        for v in t:
            r = remap.get(v)
            if r is None:
                remap[v] = r = nxt
                order.append(v)
                nxt += 1
                _varint(codes, 0)
            else:
                _varint(codes, nxt - r)
            face.append(r)
        faces.append(face)
    qp = [tuple(int(round(x / COLL_GRID)) for x in (pos[v].x, pos[v].y, pos[v].z)) for v in order]
    axes, prev, known, opposite = [bytearray(), bytearray(), bytearray()], (0, 0, 0), 0, {}
    for f in faces:
        for c in range(3):
            v = f[c]
            if v != known:
                continue
            pred = prev
            a, b = f[(c + 1) % 3], f[(c + 2) % 3]
            if COLL_PAR and a < v and b < v and (b, a) in opposite:
                o = opposite[(b, a)]
                pred = tuple(qp[a][k] + qp[b][k] - qp[o][k] for k in range(3))
            for k in range(3):
                d = qp[v][k] - pred[k]
                _varint(axes[k], (d << 1) if d >= 0 else ((-d << 1) - 1))
            prev, known = qp[v], known + 1
        if COLL_PAR:
            for c in range(3):
                opposite[(f[c], f[(c + 1) % 3])] = f[(c + 2) % 3]
    assert known == len(order)
    pb = path.encode()
    return (struct.pack("<H", len(pb)) + pb + struct.pack("<6I", len(order), nt, len(axes[0]), len(axes[1]), len(axes[2]),
            len(codes)) + bytes(axes[0]) + bytes(axes[1]) + bytes(axes[2]) + bytes(codes)), nt


def no_cooked_collision(m):
    """m cooks no collision of its own: no simple shapes, simple-as-complex (its collision comes from coll.bin)."""
    try:
        unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem).remove_collisions(m)
    except Exception:  # noqa: BLE001
        unreal.EditorStaticMeshLibrary.remove_collisions(m)
    m.set_editor_property("complex_collision_mesh", None)
    bs = m.get_editor_property("body_setup")
    if bs is not None:
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX)


def exact_of(src):
    dm = read(src)
    if dm is None:
        return None
    unreal.GeometryScript_MeshEdits.discard_mesh_attributes(dm)
    unreal.GeometryScript_MeshRepair.weld_mesh_edges(dm, unreal.GeometryScriptWeldEdgesOptions())
    unreal.GeometryScript_MeshRepair.compact_mesh(dm)
    return dm


def coll_src(src):
    """The mesh whose triangles are src's collision on the Mac: its complex collision mesh when build_scene.py gave it one
    (the unbevelled twin <part>_Flat of a part people step on, blender/kit.py FLAT_COLLISION), else src itself. The web
    collision is made from it, so the browser walks the same seats, stairs and kerbs as the Mac."""
    c = src.get_editor_property("complex_collision_mesh")
    return c if c is not None else src


def data_clone(src):
    """A verbatim web copy of src that draws the same and collides with src's collision triangles (coll_src) shipped
    in coll.bin."""
    exact = exact_of(coll_src(src))
    dest = "/Game/Web" + src.get_path_name().split(".")[0][len("/Game"):]
    if exact is None:
        return None
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    m = assets.duplicate_asset(src.get_path_name().split(".")[0], dest)
    if m is None:
        return None
    no_lightmap_uvs(m)
    no_cooked_collision(m)
    assets.save_loaded_asset(m, False)
    BLOB[m.get_path_name()], n = coll_record(m.get_path_name(), exact)
    STATS.append((src.get_name(), n, n, n, 0.0, n))
    return m


def write_blob():
    if not COLL_DATA:
        if os.path.exists(COLL_BIN):
            os.remove(COLL_BIN)
        return
    os.makedirs(os.path.dirname(COLL_BIN), exist_ok=True)
    # a run of some maps (COLOSSEUM_WEB_MAPS) keeps the records of the others' copies from the file as it was
    kept = {k: v for k, v in blob_records(COLL_BIN).items() if k not in BLOB and record_map(k) not in MAPS}
    records = dict(BLOB, **kept)
    with open(COLL_BIN + ".tmp", "wb") as f:
        f.write((b"CWC2" if COLL_PAR else b"CWC1") + struct.pack("<If", len(records), COLL_GRID))
        for k in sorted(records):
            f.write(records[k])
    os.replace(COLL_BIN + ".tmp", COLL_BIN)
    log("coll.bin: %d meshes (%d of this run, %d kept of %s), %d bytes" % (
        len(records), len(BLOB), len(kept), ", ".join(sorted({record_map(k) for k in kept})) or "no other map",
        os.path.getsize(COLL_BIN)))


def record_map(path):
    """The map a coll.bin record's web copy belongs to: /Game/Web/Architecture/<Past|Ruin>/... (build_scene.py imports
    each state's meshes under /Game/Architecture/<State>)."""
    parts = path.split("/")
    return parts[4] if len(parts) > 4 and parts[3] == "Architecture" else None


def blob_records(path):
    """path -> record bytes of an existing coll.bin (coll_record's layout); {} when there is none or it was written with
    another format or lattice (then the other maps' records cannot be kept: run both maps)."""
    if not os.path.exists(path):
        return {}
    data = open(path, "rb").read()
    if len(data) < 12 or data[:4] != (b"CWC2" if COLL_PAR else b"CWC1") or struct.unpack_from("<f", data, 8)[0] != COLL_GRID:
        log("coll.bin: the old file has another format or lattice: its records are not kept")
        return {}
    n, at, out = struct.unpack_from("<I", data, 4)[0], 12, {}
    for _ in range(n):
        start = at
        ln = struct.unpack_from("<H", data, at)[0]
        name = data[at + 2:at + 2 + ln].decode()
        sizes = struct.unpack_from("<6I", data, at + 2 + ln)
        at += 2 + ln + 24 + sum(sizes[2:])
        out[name] = data[start:at]
    if at != len(data):
        log("coll.bin: the old file does not parse to its end: its records are not kept")
        return {}
    return out


_touch = None


def touch_region():
    """The cells (TOUCH_CELL cm) near the feet of every place the walk test reached, both states, Mac and web."""
    global _touch
    if _touch is not None:
        return _touch
    feet = set()
    names = sorted(f for f in os.listdir(REACH) if f.startswith("reach_") and f.endswith(".csv")) \
        if os.path.isdir(REACH) else []
    for name in names:
        for line in open(os.path.join(REACH, name)).read().split("\n")[1:]:
            f = line.split(",")
            if len(f) == 3:
                feet.add(_key(int(math.floor(float(f[0]) * 100 / TOUCH_CELL)), int(math.floor(-float(f[1]) * 100 / TOUCH_CELL)),
                              int(math.floor(float(f[2]) * 100 / TOUCH_CELL))))
    n_reach = len(feet)
    for x, y, z in SWITCH_EYES:
        cx, cy = int(math.floor(x * 100 / TOUCH_CELL)), int(math.floor(-y * 100 / TOUCH_CELL))
        for cz in range(int(math.floor((z * 100 - SWITCH_DOWN) / TOUCH_CELL)), int(math.floor((z * 100 + 100) / TOUCH_CELL)) + 1):
            feet.add(_key(cx, cy, cz))
    log("touch region: %d feet cells from the switch columns" % (len(feet) - n_reach))
    cells = feet
    for step, r in ((1 << 42, TOUCH_XY), (1 << 21, TOUCH_XY), (1, TOUCH_Z)):
        cells = set(c + d * step for c in cells for d in range(-r, r + 1))
    log("touch region: %d cells of %.0f cm from %d reach files (%d feet cells)" % (len(cells), TOUCH_CELL, len(names),
                                                                                    len(feet)))
    _touch = cells
    return cells


def _key(x, y, z):
    return ((x + (1 << 20)) << 42) | ((y + (1 << 20)) << 21) | (z + (1 << 20))


def _out(r, t):
    """the first value of type t in an out-parameter result"""
    if isinstance(r, (tuple, list)):
        return [x for x in r if isinstance(x, t)][0]
    return r


def touched(dm, xfs):
    """Triangle ids of dm (mesh space) whose world box, under any of the component transforms xfs, meets the touch
    region, and the ids of the others."""
    q, lu = unreal.GeometryScript_MeshQueries, unreal.GeometryScript_List
    region, cell = touch_region(), TOUCH_CELL
    pos = lu.convert_vector_list_to_array(_out(q.get_all_vertex_positions(dm, False), unreal.GeometryScriptVectorList))
    tris = lu.convert_triangle_list_to_array(_out(q.get_all_triangle_indices(dm, False), unreal.GeometryScriptTriangleList))
    pts = [(v.x, v.y, v.z) for v in pos]
    hit = [False] * len(tris)
    for xf in xfs:
        o = xf.transform_location(unreal.Vector(0, 0, 0))
        ax = [xf.transform_location(unreal.Vector(*e)) - o for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        m = [(ax[0].x, ax[1].x, ax[2].x, o.x), (ax[0].y, ax[1].y, ax[2].y, o.y), (ax[0].z, ax[1].z, ax[2].z, o.z)]
        w = [tuple((r[0] * x + r[1] * y + r[2] * z + r[3]) / cell for r in m) for x, y, z in pts]
        for i, t in enumerate(tris):
            if hit[i] or t.x < 0:
                continue
            a, b, c = w[t.x], w[t.y], w[t.z]
            lo = [int(math.floor(min(a[k], b[k], c[k]))) for k in range(3)]
            hi = [int(math.floor(max(a[k], b[k], c[k]))) for k in range(3)]
            if any(_key(x, y, z) in region for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1)
                   for z in range(lo[2], hi[2] + 1)):
                hit[i] = True
    yes = [i for i, t in enumerate(tris) if hit[i] and t.x >= 0]
    no = [i for i, t in enumerate(tris) if not hit[i] and t.x >= 0]
    return yes, no


_feet = None


def feet_columns():
    """50 cm columns -> sorted feet heights (cm) of every reached place in them, all reach files."""
    global _feet
    if _feet is not None:
        return _feet
    cols = {}
    names = sorted(f for f in os.listdir(REACH) if f.startswith("reach_") and f.endswith(".csv")) \
        if os.path.isdir(REACH) else []
    for name in names:
        for line in open(os.path.join(REACH, name)).read().split("\n")[1:]:
            f = line.split(",")
            if len(f) == 3:
                x, y, z = float(f[0]) * 100, -float(f[1]) * 100, float(f[2]) * 100
                cols.setdefault((int(math.floor(x / 50)), int(math.floor(y / 50))), set()).add(round(z))
    _feet = {k: sorted(v) for k, v in cols.items()}
    log("feet band: %d columns" % len(_feet))
    return _feet


def _band(feet, a, b, c, d, zlo, zhi, inside):
    """inside False: some feet height h within d columns has [zlo, zhi] meeting [h - BAND_DOWN, h + BAND_UP];
    inside True: [zlo, zhi] lies within such a band."""
    x0, x1 = int(math.floor(min(a[0], b[0], c[0]) / 50)) - d, int(math.floor(max(a[0], b[0], c[0]) / 50)) + d
    y0, y1 = int(math.floor(min(a[1], b[1], c[1]) / 50)) - d, int(math.floor(max(a[1], b[1], c[1]) / 50)) + d
    lo, hi = (zhi - BAND_UP, zlo + BAND_DOWN) if inside else (zlo - BAND_UP, zhi + BAND_DOWN)
    if lo > hi:
        return False
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            hs = feet.get((x, y))
            if hs:
                i = bisect.bisect_left(hs, lo)
                if i < len(hs) and hs[i] <= hi:
                    return True
    return False


def classify(dm, xfs):
    """Per triangle id of dm (mesh space), under any of the component transforms xfs: bit 1 its world box meets the touch
    region; bit 2 also it is near-horizontal or reaches into the feet band (kept exact); bit 4 also it is neither flat
    (|nz| > 0.9) nor wholly inside the band of a column one cell away (taken from the rest copy). -1: no triangle."""
    q, lu = unreal.GeometryScript_MeshQueries, unreal.GeometryScript_List
    region, cell, feet = touch_region(), TOUCH_CELL, feet_columns()
    pos = lu.convert_vector_list_to_array(_out(q.get_all_vertex_positions(dm, False), unreal.GeometryScriptVectorList))
    tris = lu.convert_triangle_list_to_array(_out(q.get_all_triangle_indices(dm, False), unreal.GeometryScriptTriangleList))
    pts = [(v.x, v.y, v.z) for v in pos]
    bits = [0 if t.x >= 0 else -1 for t in tris]
    for xf in xfs:
        o = xf.transform_location(unreal.Vector(0, 0, 0))
        ax = [xf.transform_location(unreal.Vector(*e)) - o for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        m = [(ax[0].x, ax[1].x, ax[2].x, o.x), (ax[0].y, ax[1].y, ax[2].y, o.y), (ax[0].z, ax[1].z, ax[2].z, o.z)]
        w = [tuple(r[0] * x + r[1] * y + r[2] * z + r[3] for r in m) for x, y, z in pts]
        for i, t in enumerate(tris):
            s = bits[i]
            if s < 0 or s == 7 or (s and not BAND):
                continue
            a, b, c = w[t.x], w[t.y], w[t.z]
            if not s & 1:
                lo = [int(math.floor(min(a[k], b[k], c[k]) / cell)) for k in range(3)]
                hi = [int(math.floor(max(a[k], b[k], c[k]) / cell)) for k in range(3)]
                if not any(_key(x, y, z) in region for x in range(lo[0], hi[0] + 1) for y in range(lo[1], hi[1] + 1)
                           for z in range(lo[2], hi[2] + 1)):
                    continue
                s |= 1
            if BAND:
                ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
                vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
                nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
                ln = math.sqrt(nx * nx + ny * ny + nz * nz)
                fz = abs(nz) / ln if ln > 0 else 0.0
                zlo, zhi = min(a[2], b[2], c[2]), max(a[2], b[2], c[2])
                if not s & 2 and (fz > WALK_NZ or _band(feet, a, b, c, BAND_XY, zlo, zhi, False)):
                    s |= 2
                if not s & 4 and not (fz > 0.9 or _band(feet, a, b, c, 1, zlo, zhi, True)):
                    s |= 4
            bits[i] = s
    return bits


def keep_only(dm, ids_to_delete):
    if ids_to_delete:
        sel = _out(unreal.GeometryScript_MeshSelection.convert_index_array_to_mesh_selection(
            dm, ids_to_delete, unreal.GeometryScriptMeshSelectionType.TRIANGLES), unreal.GeometryScriptMeshSelection)
        unreal.GeometryScript_MeshEdits.delete_selected_triangles_from_mesh(dm, sel)
    return dm


def touch_collision(src, coarse, xfs, coarse_tol=1e9):
    """src's collision for the web: its own triangles (no simplification) wherever the walking visitor can touch them,
    the coarse copy's triangles elsewhere. Inside the touch region the web collision then is the Mac's, so the walk
    reaches the same places (it never comes near the region's edge, where the two parts meet). Returns the mesh and
    how many of its triangles are exact."""
    exact = read(src)
    unreal.GeometryScript_MeshEdits.discard_mesh_attributes(exact)
    unreal.GeometryScript_MeshRepair.weld_mesh_edges(exact, unreal.GeometryScriptWeldEdgesOptions())
    unreal.GeometryScript_MeshRepair.compact_mesh(exact)
    bits = classify(exact, xfs)
    if not any(s > 0 for s in bits):
        return coarse, 0
    want = 2 if BAND else 1
    drop = [i for i, s in enumerate(bits) if s >= 0 and not s & want]
    n_exact = sum(1 for s in bits if s > 0 and s & want)
    keep_only(exact, drop)
    if BAND and EXACT_TOL > 0:
        # merge the coplanar runs of floors, treads and risers (sub-millimetre error; -12% of the kept triangles)
        unreal.GeometryScript_MeshRepair.compact_mesh(exact)
        exact = _out(unreal.GeometryScript_MeshSimplification.apply_simplify_to_tolerance(
            exact, EXACT_TOL, unreal.GeometryScriptSimplifyMeshOptions()), unreal.DynamicMesh)
        n_exact = count(exact)
    # the rest of the region from a REST_TOL copy, or from the coarse copy when that is no coarser
    rest = None
    if BAND and REST_TOL < coarse_tol:
        rest = simplified(src, REST_TOL, bare=True)
        if rest is not None:
            unreal.GeometryScript_MeshRepair.compact_mesh(rest)
            rb = classify(rest, xfs)
            keep_only(rest, [i for i, s in enumerate(rb) if s >= 0 and not s & 4])
    parts = [p for p in (rest,) if p is not None and count(p)]
    if coarse is not None:
        unreal.GeometryScript_MeshRepair.compact_mesh(coarse)
        cb = classify(coarse, xfs)
        from_rest = BAND and rest is None
        keep_only(coarse, [i for i, s in enumerate(cb) if s >= 0 and s & 1 and not (from_rest and s & 4)])
        if count(coarse):
            parts.append(coarse)
    for p in parts:
        exact = _out(unreal.GeometryScript_MeshEdits.append_mesh(exact, p, unreal.Transform()), unreal.DynamicMesh)
    return exact, n_exact


def count(dm):
    return dm.get_triangle_count() if dm is not None else 0


def used_only(dm):
    """dm without the vertices no triangle uses (and compacted), dm returned. Some sources carry them (the Arch of
    Constantine's reliefs 420772, the arena sand 45, the roads and kerbs dozens): they draw nothing, but the deviation
    measures every vertex, so one stray vertex 274 cm off the sand failed every copy of it at any error (crowd29)."""
    unreal.GeometryScript_MeshRepair.remove_unused_vertices(dm)
    unreal.GeometryScript_MeshRepair.compact_mesh(dm)
    return dm


def web_mesh(src, dist=0.0, xfs=(), coll_on=True, err=None):
    """The web copy of src (or None: src is light enough, or could not be read). err: cm the drawn copy may deviate
    (the drawn error rule; None: the rule's nearest case). dist: cm to the nearest standing place, for the collision
    copy only. Its collision is the Mac's where a visitor can touch it and coarser elsewhere (touch_collision); none at
    all when every component of the mesh has collision off."""
    dm = read(src)
    if dm is None:
        log("could not read %s" % src.get_path_name())
        return None
    before = count(dm)
    if any(k in src.get_name() for k in KEEP + EXACT_COLL):
        return None
    used_only(dm)
    if before < MIN_TRIS:
        return data_clone(src) if COLL_DATA and COLL_MAC and coll_on else None
    tol, ctol = max(TOL, PIXEL * dist), max(COLL_TOL, COLL_PIXEL * dist)   # (the collision copy's, as before)
    if err is None:
        err = round(PX_ANGLE * NEAR_MIN, 4)
    orig = dm
    old_rule = any(k in src.get_name() for k in OLD_COPY)
    pc = piece_copy(src, orig, before) if PIECES and not old_rule else None
    if old_rule:   # (the copy as made before the drawn error rule: one-sided tolerance from the standing distance)
        dm = simplified(src, tol)
        dev, tries = deviation(orig, dm), 1
        ratio = dev / err
    elif pc is None:
        dm, dev, tries = drawn_copy(orig, err, before)
        ratio = dev / err
    else:
        dm, dev, ratio, tries = pc
    RULE_LOG.append("rule %s %d %d err %.3f dev %.3f ratio %.2f tries %d%s" % (
        src.get_name(), before, count(dm) if dm else before, err, min(dev, 999.0), min(ratio, 999.0), tries,
        " pieces" if pc else " old" if old_rule else ""))
    if dm is None:
        if COLL_DATA:
            return data_clone(src) if COLL_MAC and coll_on else None
        return None
    after = count(dm)
    coll, n_exact = None, 0
    if coll_on:
        csrc = coll_src(src)
        coll, n_exact = touch_collision(csrc, simplified(csrc, max(ctol, tol), bare=True), xfs, max(ctol, tol))
    after_c = count(coll)
    # the Mac mesh draws and collides with the same triangles: keep it when the copy would save little
    if COLL_DATA:
        if after > 0.85 * before:
            return data_clone(src) if COLL_MAC and coll_on else None
    elif after + after_c > 0.85 * before * (2 if coll_on else 1):
        return None
    m = copy_of(src, "/Game/Web", dm)
    if m is None:
        return None
    bs = m.get_editor_property("body_setup")
    if coll is not None and COLL_DATA:
        no_cooked_collision(m)
        BLOB[m.get_path_name()], _ = coll_record(m.get_path_name(), coll)
    elif coll is not None:
        c = copy_of(src, "/Game/Web/Collision", coll)
        if c is None:
            assets.delete_asset(m.get_path_name().split(".")[0])
            return None
        # the collision copy draws nothing and cooks no collision of its own (the web cook's default is simple-as-complex)
        c.get_editor_property("body_setup").set_editor_property(
            "collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_DEFAULT)
        assets.save_loaded_asset(c, False)
        m.set_editor_property("complex_collision_mesh", c)
    elif bs is not None:
        # no component collides with it: cook no triangles for it
        bs.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_DEFAULT)
    assets.save_loaded_asset(m, False)
    STATS.append((src.get_name(), before, after, after_c, dist, n_exact))
    return m


# ---------------------------------------------------------------- the emperor and his guards

FIGS = ("/Game/Emperor/SK_Hadrian", "/Game/Guards/SK_GuardA", "/Game/Guards/SK_GuardB")
MH_LOOK = "/MetaHumanCharacter/Lookdev_UHM/"
figs = {}   # Mac mesh or binding path -> its web copy


def web_looks():
    """Plain eye, teeth and hidden (tear film, eye shell) materials: the MetaHuman ones bring 12 MB of textures."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import emperor

    class NoCompile:
        """emperor's material helpers, but a commandlet without a renderer cannot compile materials: the cook does"""
        def __getattr__(self, name):
            return getattr(unreal.MaterialEditingLibrary, name)

        @staticmethod
        def recompile_material(m):
            try:
                unreal.MaterialEditingLibrary.recompile_material(m)
            except RuntimeError:
                m.modify()   # set_editor_property already ran PostEditChange; the cook compiles
    emperor.MEL = NoCompile()
    W, U = "/Game/Web/Characters", unreal
    g = emperor.Graph(W + "/M_WebEye")
    d = g.node(U.MaterialExpressionDistance, -900, 0)
    g.link(g.node(U.MaterialExpressionTextureCoordinate, -1100, 0), "", d, "A")
    g.link(g.node(U.MaterialExpressionConstant2Vector, -1100, 100, r=0.5, g=0.5), "", d, "B")

    def inside(radius, soft, y, name):
        # 1 within radius of the eye's centre (the iris is drawn around UV 0.5, 0.5), softened over `soft`
        e = g.op(U.MaterialExpressionSubtract, g.scalar(name, radius, -900, y), d, -700, y)
        e = g.op(U.MaterialExpressionDivide, e, g.const(soft, -700, y + 60), -550, y)
        sat = g.node(U.MaterialExpressionSaturate, -400, y)
        g.link(e, "", sat, "")
        return sat
    iris, pupil, core = inside(0.15, 0.012, 200, "IrisRadius"), inside(0.052, 0.008, 400, "PupilRadius"), inside(0.12, 0.03, 600, "LimbalInner")
    sclera, colour = g.vector("Sclera", (0.70, 0.64, 0.60, 1), -400, -300), g.vector("Iris", (0.13, 0.07, 0.03, 1), -400, -200)
    ring = g.op(U.MaterialExpressionMultiply, colour, g.const(0.45, -400, -100), -250, -150)
    c = g.lerp(ring, colour, core, -100, -200)
    c = g.lerp(sclera, c, iris, 50, -200)
    c = g.lerp(c, g.const(0.01, 50, 0), pupil, 200, -200)
    g.out(c, "", "BASE_COLOR")
    g.out(g.scalar("Roughness", 0.08, 50, 100), "", "ROUGHNESS")
    eye = g.done()
    teeth = emperor.plain(W + "/M_WebTeeth", (0.62, 0.57, 0.50, 1), rough=0.3)
    g = emperor.Graph(W + "/M_WebHidden")
    g.m.set_editor_property("blend_mode", U.BlendMode.BLEND_MASKED)
    g.out(g.const(0.0, -300, 0), "", "OPACITY_MASK")
    hidden = g.done()
    return {"EyeLeft": eye, "EyeRight": eye, "Teeth": teeth, "Saliva": hidden, "EyeShell": hidden, "EyeEdge": hidden}


# the emperor's cloth, leather and gold textures and his head roughness are byte-identical to the guards' (the same
# sources, imported twice: 2.26 MB cooked): the web copies of his materials sample the guards' textures
TWINS = ("T_Wool_C", "T_Wool_N", "T_Wool_R", "T_Leather_C", "T_Leather_N", "T_Leather_R", "T_Gold_C", "T_Gold_N", "T_Head_R")
TWIN_FROM, TWIN_TO = "/Game/Emperor/Textures/", "/Game/Guards/Textures/"


def _connected(m):
    """The expressions that feed m's outputs."""
    mel, seen, todo = unreal.MaterialEditingLibrary, [], []
    mp = unreal.MaterialProperty
    for p in (mp.MP_BASE_COLOR, mp.MP_NORMAL, mp.MP_ROUGHNESS, mp.MP_METALLIC, mp.MP_SPECULAR, mp.MP_AMBIENT_OCCLUSION,
              mp.MP_OPACITY, mp.MP_OPACITY_MASK, mp.MP_EMISSIVE_COLOR, mp.MP_SUBSURFACE_COLOR, mp.MP_WORLD_POSITION_OFFSET):
        try:
            e = mel.get_material_property_input_node(m, p)
        except Exception:
            e = None
        if e is not None:
            todo.append(e)
    while todo:
        e = todo.pop()
        if e in seen:
            continue
        seen.append(e)
        todo += [i for i in mel.get_inputs_for_material_expression(m, e) if i is not None]
    return seen


def _sampled(m):
    """The textures m's connected texture expressions sample (package paths)."""
    out = []
    for e in _connected(m):
        if isinstance(e, unreal.MaterialExpressionTextureBase):
            t = e.get_editor_property("texture")
            if t is not None:
                out.append(t.get_path_name().split(".")[0])
    return out


def web_twin_material(mi):
    """mi, or its web copy sampling the guards' twins of the emperor's textures."""
    path = mi.get_path_name().split(".")[0]
    if not isinstance(mi, unreal.Material) or not path.startswith("/Game/Emperor/"):
        return mi
    if path in figs:
        return figs[path]
    # get_used_textures lists nothing in a commandlet (no compiled shaders): walk the expressions instead
    used = _sampled(mi)
    if not any(u.startswith(TWIN_FROM) and u[len(TWIN_FROM):] in TWINS for u in used):
        figs[path] = mi
        return mi
    dest = "/Game/Web" + path[len("/Game"):]
    if assets.does_asset_exist(dest):
        assets.delete_asset(dest)
    m = assets.duplicate_asset(path, dest)
    n = 0
    for e in _connected(m):
        if isinstance(e, unreal.MaterialExpressionTextureBase):
            t = e.get_editor_property("texture")
            p = t.get_path_name().split(".")[0] if t is not None else ""
            if p.startswith(TWIN_FROM) and p[len(TWIN_FROM):] in TWINS:
                e.set_editor_property("texture", unreal.load_asset(TWIN_TO + p[len(TWIN_FROM):]))
                n += 1
    try:
        unreal.MaterialEditingLibrary.recompile_material(m)
    except RuntimeError:
        m.modify()   # a commandlet without a renderer compiles no materials: the cook does
    assets.save_loaded_asset(m, False)
    left = _sampled(m)
    log("%s: %d texture samples on the guards' twins; uses %s" % (dest, n, ", ".join(x.split("/")[-1] for x in left)))
    figs[path] = m
    return m


def web_figure(path):
    """The web copy of a figure's mesh, its MetaHuman eye and mouth materials replaced (the eyelashes stay)."""
    if path not in figs:
        if "looks" not in figs:
            figs["looks"] = web_looks()
        looks, dest = figs["looks"], "/Game/Web" + path[len("/Game"):]
        if assets.does_asset_exist(dest):
            assets.delete_asset(dest)
        sk = assets.duplicate_asset(path, dest)
        mats = []
        for sm in sk.get_editor_property("materials"):
            mi, n = sm.get_editor_property("material_interface"), str(sm.get_editor_property("material_slot_name"))
            if mi is not None and mi.get_path_name().startswith(MH_LOOK):
                k = next((k for k in looks if n.startswith(k)), None)
                if k is None:
                    raise RuntimeError("no web look for slot %s of %s" % (n, path))
                sm.set_editor_property("material_interface", looks[k])
            elif mi is not None:
                sm.set_editor_property("material_interface", web_twin_material(mi))
            mats.append(sm)
        sk.set_editor_property("materials", mats)
        assets.save_loaded_asset(sk, False)
        figs[path] = sk
    return figs[path]


def web_binding(gb):
    """The web copy of a groom binding, bound to the web copy of its figure."""
    path = gb.get_path_name().split(".")[0]
    if path not in figs:
        dest = "/Game/Web" + path[len("/Game"):]
        if assets.does_asset_exist(dest):
            assets.delete_asset(dest)
        c = assets.duplicate_asset(path, dest)
        c.set_editor_property("target_skeletal_mesh", web_figure(gb.get_editor_property("target_skeletal_mesh").get_path_name().split(".")[0]))
        assets.save_loaded_asset(c, False)
        figs[path] = c
    return figs[path]


def swap_figures():
    n = 0
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.SkeletalMeshComponent):
            sk = c.get_editor_property("skeletal_mesh_asset")
            if sk is not None and sk.get_path_name().split(".")[0] in FIGS:
                c.set_skeletal_mesh_asset(web_figure(sk.get_path_name().split(".")[0]))
                n += 1
        for c in a.get_components_by_class(unreal.GroomComponent):
            # the web's mobile renderer draws no hair strands (no hair, brows or crest plumes in the dev5 close stills):
            # the figures' grooms are left out of the web maps, and /Game/Guards/Grooms out of the web cook
            gb = c.get_editor_property("binding_asset")
            t = gb.get_editor_property("target_skeletal_mesh") if gb is not None else None
            if t is not None and t.get_path_name().split(".")[0] in FIGS:
                if WEB_GROOMS:
                    c.set_editor_property("binding_asset", web_binding(gb))
                else:
                    c.set_editor_property("binding_asset", None)
                    c.set_editor_property("groom_asset", None)
                n += 1
    return n


def collision_switches():
    """actor label/component name -> collision enabled, for every primitive of the loaded map."""
    out = {}
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.PrimitiveComponent):
            out[a.get_actor_label() + "/" + c.get_name()] = c.get_collision_enabled()
    return out


def restore_collision(switches):
    n = 0
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.PrimitiveComponent):
            want = switches.get(a.get_actor_label() + "/" + c.get_name())
            if want is not None and c.get_collision_enabled() != want:
                # these use the mesh's default collision (use_default_collision), which overrides the component's
                # own switch on copy, load and mesh swap: turn that off so the switch is saved and kept
                if isinstance(c, unreal.StaticMeshComponent):
                    c.set_editor_property("use_default_collision", False)
                c.set_collision_enabled(want)
                n += 1
    return n


def web_colossus():
    """The Mac Colossus draws its own single-LOD copy (150k triangles, for the ray-traced shadows); the web has no
    ray tracing: put it back on the statue with LODs (the web's minimum LOD 2), so the copy is not cooked."""
    mac, web = COLOSSUS
    if not assets.does_asset_exist(web):
        return 0
    lod = None
    n = 0
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.StaticMeshComponent):
            m = c.get_editor_property("static_mesh")
            if m is not None and m.get_path_name().split(".")[0] == mac:
                lod = lod or assets.load_asset(web)
                c.set_static_mesh(lod)
                n += 1
    return n


# Mac-only fountain content: the desktop water (AColosseumDesktopWater: a baked geometry cache of the falls, a live FLIP
# Niagara system and its materials) draws only on the Mac; the web draws the masked-sheet fountain (its "Desk" custom
# primitive data stays 0 without the desktop water). NeedsLoadForTargetPlatform strips the actor from the web cook, but
# the cooker still cooked its hard references (GC_MetaFalls alone was 45 MB): the web map copies leave the actors out.
MAC_ONLY = ("/Game/Fountain/Baked", "/Game/Fountain/Live", "NS_FlipFall", "M_FlipWater", "ET_FlipNear", "FlipMetalFix",
            "GC_MetaFalls", "/NiagaraFluids")
# The editor's box (bay 20, people37: the editor, the Vestal and a guard, MetaHuman-derived, with strand grooms and 4k
# maps) is Mac-only as well: the web draws no strands, its eye and mouth materials are not cooked for the web, and the
# figures have no web copies (FIGS above). Its figure, groom and seat actors are left out of the web maps (web39,
# 2026-12-22), so /Game/Box20 is not cooked; COLOSSEUM_WEB_BOX20=1 keeps them.
if os.environ.get("COLOSSEUM_WEB_BOX20", "0") != "1":
    MAC_ONLY += ("/Game/Box20/",)


def mac_only_refs(a):
    """Why actor a belongs to the Mac only (empty: it does not)."""
    why = ["class " + a.get_class().get_name()] if a.get_class().get_name() == "ColosseumDesktopWater" else []
    for c in a.get_components_by_class(unreal.ActorComponent):
        objs = []
        for prop in ("geometry_cache", "asset", "static_mesh", "skeletal_mesh_asset", "groom_asset", "binding_asset"):
            try:
                v = c.get_editor_property(prop)
            except Exception:
                continue
            if v is not None:
                objs.append(v)
        try:
            objs += [m for m in c.get_materials() if m is not None]
        except AttributeError:
            pass   # billboards, shapes: no materials
        why += ["%s -> %s" % (c.get_name(), o.get_path_name()) for o in objs if any(b in o.get_path_name() for b in MAC_ONLY)]
    return why


def drop_mac_only(web_map):
    n = 0
    for a in actors_sub.get_all_level_actors():
        why = mac_only_refs(a)
        if why:
            log("%s: left out %s (%s)" % (web_map, a.get_actor_label(), "; ".join(why)[:200]))
            actors_sub.destroy_actor(a)
            n += 1
    return n


# Velarium masts and ropes throw no shadow on the web (fount31, 2026-12-22). The Mac's sun is ray traced with a 1 degree
# source: a 30-40 cm mast's umbra ends within about 20 m and a rope's within a metre or two, so on the cavea, the piazza
# and the fountain they cast almost nothing. The browser's shadow map is hard-edged and drew them as sharp black bars
# (the Meta Sudans cone, 62-66 m from the nearest mast and rope). Only the attic top beside a mast loses a real shadow.
NO_SHADOW_PARTS = ("_Mast", "_Ropes")


def no_far_shadows(web_map):
    n = 0
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.StaticMeshComponent):
            m = c.get_editor_property("static_mesh")
            if m and m.get_name().endswith(NO_SHADOW_PARTS) and c.get_editor_property("cast_shadow"):
                c.set_editor_property("cast_shadow", False)
                n += 1
    log("%s: %d mast and rope components cast no shadow" % (web_map, n))
    return n


# ---------------------------------------------------------------- incremental rebuild
# A web copy is rebuilt only when something it is made from changed: the Mac mesh's package files (geometry, material
# slots, build settings), the distance, component transforms and collision switch web_mesh gets, whether KEEP or
# EXACT_COLL names it, the settings above, the conversion code itself (its bytecode) and the engine version, and for a
# colliding mesh the touch-region cells within its components' world bounds (so a change in the reach files rebuilds
# only the meshes near what changed). Everything else reuses the copy already on disk (its package files must still be
# the ones this cache recorded) and its coll.bin record, kept in Saved/WebArch (records.bin; cache.json indexes it), so
# coll.bin is reassembled without recomputing. The maps' copy, swaps and figures stay a full pass (seconds).
# COLOSSEUM_WEB_FULL=1 ignores the cache (and writes a fresh one). Off when COLOSSEUM_WEB_COLL_DATA=0.
FULL = os.environ.get("COLOSSEUM_WEB_FULL", "0") == "1"
CACHE_ON = COLL_DATA
CONTENT = unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir())
CACHE_DIR = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_saved_dir()), "WebArch")
CACHE_JSON, CACHE_REC = os.path.join(CACHE_DIR, "cache.json"), os.path.join(CACHE_DIR, "records.bin")
CACHE_VERSION = 1
CACHE_OLD, CACHE_OLD_REC, CACHE_NEW = {}, b"", {}   # Mac mesh path -> entry (the last run's, this run's)
CACHE_WHY = collections.Counter()
_settings = None
_blocks = None   # touch-region block -> digest of its cells


def _sha(*parts):
    return hashlib.sha1(repr(parts).encode()).hexdigest()


def pkg_hash(path):
    """sha1 of the package files of an asset path (/Game/...), or None when it has none on disk."""
    base = os.path.join(CONTENT, path.split(".")[0][len("/Game/"):])
    h, n = hashlib.sha1(), 0
    for ext in (".uasset", ".uexp", ".ubulk", ".uptnl"):
        if os.path.exists(base + ext):
            n += 1
            h.update(ext.encode())
            with open(base + ext, "rb") as f:
                for b in iter(lambda: f.read(1 << 20), b""):
                    h.update(b)
    return h.hexdigest() if n else None


def _code(h, co):
    h.update(co.co_code)
    h.update(repr(co.co_names).encode())
    for c in co.co_consts:
        if hasattr(c, "co_code"):
            _code(h, c)
        elif isinstance(c, frozenset):
            h.update(repr(sorted(repr(x) for x in c)).encode())
        else:
            h.update(repr(c).encode())


def settings_key():
    """Everything global that a web copy or its coll.bin record depends on."""
    global _settings
    if _settings is None:
        h = hashlib.sha1()
        for f in (read, write, simplified, coll_src, no_lightmap_uvs, copy_of, _varint, bfs_order, coll_record, no_cooked_collision,
                  exact_of, data_clone, touch_region, _key, _out, feet_columns, _band, classify, keep_only,
                  touch_collision, count, web_mesh, cached_web_mesh, region_key, deviation, to_count, drawn_copy,
                  _append, _copy, to_tolerance, eye_key, _bounds, piece_near, pieces, piece_copy, _eye_bounds,
                  eye_points, eye_exact, near_eye, used_only, _lost):
            _code(h, f.__code__)
        s = [CACHE_VERSION, unreal.SystemLibrary.get_engine_version(), h.hexdigest(), TOL, COLL_TOL, MIN_TRIS, PIXEL,
             COLL_PIXEL, NO_LMUV, COLL_PAR, COLL_DATA, COLL_MAC, COLL_BFS, COLL_GRID, BAND, WALK_NZ, BAND_UP, BAND_DOWN,
             BAND_XY, REST_TOL, EXACT_TOL, TOUCH_CELL, TOUCH_XY, TOUCH_Z, ERR_STEPS]
        if BAND:   # the feet band reads every reach file
            for name in sorted(os.listdir(REACH)) if os.path.isdir(REACH) else []:
                if name.startswith("reach_") and name.endswith(".csv"):
                    s.append((name, hashlib.sha1(open(os.path.join(REACH, name), "rb").read()).hexdigest()))
        _settings = _sha(*s)
    return _settings


def region_key(src, xfs):
    """A digest of the touch region near src: every block of 4 x 4 x 4 cells that its bounds (one cell wider) meet under
    any component transform (whole blocks, so this errs towards rebuilding)."""
    global _blocks
    if _blocks is None:
        cells, mask = {}, (1 << 21) - 1
        for k in touch_region():
            c = ((k >> 42) - (1 << 20), ((k >> 21) & mask) - (1 << 20), (k & mask) - (1 << 20))
            cells.setdefault((c[0] >> 2, c[1] >> 2, c[2] >> 2), []).append(c)
        _blocks = {q: _sha(sorted(v)) for q, v in cells.items()}
    box = src.get_bounding_box()
    lo, hi = box.min, box.max
    corners = [unreal.Vector(x, y, z) for x in (lo.x, hi.x) for y in (lo.y, hi.y) for z in (lo.z, hi.z)]
    keys = set()
    for xf in xfs:
        w = [xf.transform_location(c) for c in corners]
        a = [(int(math.floor(min(getattr(p, k) for p in w) / TOUCH_CELL)) - 1) >> 2 for k in "xyz"]
        b = [(int(math.floor(max(getattr(p, k) for p in w) / TOUCH_CELL)) + 1) >> 2 for k in "xyz"]
        if (b[0] - a[0] + 1) * (b[1] - a[1] + 1) * (b[2] - a[2] + 1) <= len(_blocks):
            keys.update((i, j, k) for i in range(a[0], b[0] + 1) for j in range(a[1], b[1] + 1)
                        for k in range(a[2], b[2] + 1) if (i, j, k) in _blocks)
        else:
            keys.update(q for q in _blocks if all(a[d] <= q[d] <= b[d] for d in range(3)))
    return _sha(*[(q, _blocks[q]) for q in sorted(keys)])


def _xf(xf):
    t, r, s = xf.translation, xf.rotation, xf.scale3d
    return (t.x, t.y, t.z, r.x, r.y, r.z, r.w, s.x, s.y, s.z)


def load_cache():
    global CACHE_OLD, CACHE_OLD_REC
    if not CACHE_ON or not os.path.exists(CACHE_JSON) or not os.path.exists(CACHE_REC):
        return
    try:
        d = json.load(open(CACHE_JSON))
        rec = open(CACHE_REC, "rb").read()
        if d.get("version") == CACHE_VERSION and d.get("rec_sha") == hashlib.sha1(rec).hexdigest():
            CACHE_OLD, CACHE_OLD_REC = d["meshes"], rec
        else:
            log("cache of another version or records: full rebuild")
    except Exception as e:  # noqa: BLE001
        log("cache unreadable (%s): full rebuild" % e)


def cached_web_mesh(src, dist, xfs, coll_on, err=None):
    """web_mesh(src, dist, xfs, coll_on, err), or the copy and coll.bin record the last run made from the same inputs."""
    path, name = src.get_path_name(), src.get_name()
    held = any(k in name for k in KEEP + EXACT_COLL)
    if not CACHE_ON:
        return web_mesh(src, dist, xfs, coll_on, err)
    twin = coll_src(src)
    e = {"src": pkg_hash(path) if twin is src else _sha(pkg_hash(path), pkg_hash(twin.get_path_name())), "set": settings_key(), "use": _sha(dist, sorted(_xf(x) for x in xfs), coll_on, held, err,
                                                                 eye_key(path), any(k in name for k in OLD_COPY)),
         "region": region_key(src, xfs) if coll_on and not held else None}
    old, why = CACHE_OLD.get(path), None
    if FULL:
        why = "full"
    elif old is None:
        why = "new"
    else:
        why = next((k for k in ("src", "set", "use", "region") if old.get(k) != e[k]), None)
    if why is None and old["web"] is not None:
        if pkg_hash(old["web"]) != old["web_hash"]:
            why = "copy changed on disk"
    if why is None:
        m = unreal.load_asset(old["obj"]) if old["web"] is not None else None
        if old["web"] is not None and m is None:
            why = "copy missing"
        else:
            if old["rec"] is not None:
                BLOB[old["blob"]] = CACHE_OLD_REC[old["rec"][0]:old["rec"][0] + old["rec"][1]]
            STATS.extend(tuple(s) for s in old["stats"])
            e.update(web=old["web"], obj=old["obj"], web_hash=old["web_hash"], blob=old["blob"], stats=old["stats"],
                     reused=True)
            CACHE_NEW[path] = e
            CACHE_WHY["reused"] += 1
            return m
    CACHE_WHY[why] += 1
    if why != "full" and sum(v for k, v in CACHE_WHY.items() if k != "reused") <= 40:
        log("rebuild %s (%s)" % (name, why))
    n0 = len(STATS)
    m = web_mesh(src, dist, xfs, coll_on, err)
    obj = m.get_path_name() if m is not None else None
    e.update(web=obj.split(".")[0] if obj else None, obj=obj, web_hash=None, blob=obj if obj in BLOB else None,
             stats=[list(s) for s in STATS[n0:]], reused=False)
    CACHE_NEW[path] = e
    return m


# ---------------------------------------------------------------- simplifier guard (crowd25, 2026-12-21)
# The simplifier can destroy a mesh without failing: alpha-cut cards (the garlands: 3193 -> 134 triangles, a podium
# festoon 1388 -> 6) and, in the Pantheon, whole buildings (8618 -> 1). So, around cached_web_mesh (kept out of it and of
# web_mesh, whose bytecode keys the cache, so only the meshes the guard touches are rebuilt):
# - a mesh with a masked (alpha-cut) material in any slot is never simplified: it is held like KEEP;
# - a copy with fewer than GUARD_FLOOR of the source's triangles (at least GUARD_MIN), or whose bounds collapse on any
#   axis (shrink by more than GUARD_SHRINK of the extent and more than GUARD_SHRINK_CM, or by more than GUARD_SHRINK_MAX
#   cm), is refused: the Mac mesh is used and the refusal logged. Smaller shrinks (a 40 cm column at 37 cm, a torch, a
#   curtain hem: the simplifier trims thin rims) are logged as "shrink" lines and kept (crowd26: the first rule, 1 %
#   and 1 cm, refused 19 harmless copies).
# Guard holds are exact names (HELD), scoped to that mesh's own call: KEEP matches substrings, so adding a held name to
# KEEP for good held every mesh whose name contains it (Past_DoorColumn also held Past_DoorColumn_Shaft).
# Every copy that drops over 90 % of its triangles is logged as "drop90 <mesh> <source tris> <web tris> <blend modes>".
GUARD_FLOOR = float(os.environ.get("COLOSSEUM_WEB_GUARD_FLOOR", "0.01"))
GUARD_MIN = int(os.environ.get("COLOSSEUM_WEB_GUARD_MIN", "12"))
GUARD_SHRINK = float(os.environ.get("COLOSSEUM_WEB_GUARD_SHRINK", "0.05"))
GUARD_SHRINK_CM = float(os.environ.get("COLOSSEUM_WEB_GUARD_SHRINK_CM", "10"))
GUARD_SHRINK_MAX = float(os.environ.get("COLOSSEUM_WEB_GUARD_SHRINK_MAX", "100"))
GUARD_LOG = []
HELD = set()


def _blend_modes(src):
    out = []
    for sm in src.get_editor_property("static_materials"):
        mi = sm.get_editor_property("material_interface")
        try:
            base = mi.get_base_material() if mi else None
            out.append(str(getattr(base.get_editor_property("blend_mode"), "name", base.get_editor_property("blend_mode"))).replace("BLEND_", "") if base else "NONE")
        except Exception:  # noqa: BLE001
            out.append("?")
    return out


def _hold(name):
    """Hold the mesh named name (exactly) from now on."""
    HELD.add(name)


def _cached(src, dist, xfs, coll_on, err=None):
    """cached_web_mesh with KEEP extended by src's own name while it runs when the guard holds it (web_mesh and
    cached_web_mesh read KEEP when called; no other mesh sees the extension)."""
    global KEEP
    name, saved = src.get_name(), KEEP
    if name in HELD and not any(k in name for k in KEEP):
        KEEP = KEEP + (name,)
    try:
        return cached_web_mesh(src, dist, xfs, coll_on, err)
    finally:
        KEEP = saved


def guarded_web_mesh(src, dist, xfs, coll_on, err=None):
    """cached_web_mesh(src, dist, xfs, coll_on, err) behind the guard above."""
    path, name = src.get_path_name(), src.get_name()
    blends = _blend_modes(src)
    if "MASKED" in blends and not any(k in name for k in KEEP + EXACT_COLL):
        log("guard: %s holds (masked material: %s)" % (name, ",".join(blends)))
        _hold(name)
    m = _cached(src, dist, xfs, coll_on, err)
    if m is None:
        return None
    st = (CACHE_NEW.get(path) or {}).get("stats") or []
    before, after = (st[0][1], st[0][2]) if st and len(st[0]) > 2 else (None, None)
    why = None
    if before and after is not None:
        if after < max(GUARD_MIN, GUARD_FLOOR * before) and before > GUARD_MIN:
            why = "%d -> %d triangles" % (before, after)
        elif after < 0.1 * before:
            GUARD_LOG.append("drop90 %s %d %d %s" % (name, before, after, ",".join(blends)))
    if why is None:
        a, b = src.get_bounding_box(), m.get_bounding_box()
        for ax in ("x", "y", "z"):
            ea = getattr(a.max, ax) - getattr(a.min, ax)
            eb = getattr(b.max, ax) - getattr(b.min, ax)
            d = ea - eb
            if (d > GUARD_SHRINK * ea and d > GUARD_SHRINK_CM) or d > GUARD_SHRINK_MAX:
                why = "bounds %s %.0f -> %.0f cm" % (ax, ea, eb)
                break
            if d > max(1.0, 0.01 * ea):
                log("guard: shrink %s %s %.0f -> %.0f cm (kept)" % (name, ax, ea, eb))
    if why is None:
        return m
    log("guard: refused the web copy of %s (%s): the Mac mesh is used" % (name, why))
    BLOB.pop(m.get_path_name(), None)
    _hold(name)
    return _cached(src, dist, xfs, coll_on, err)


def save_cache():
    """Write this run's entries (and the last run's for meshes this run did not see) with their coll.bin records."""
    if not CACHE_ON:
        return
    rec, out = bytearray(), {}
    for path, e in CACHE_NEW.items():
        if e["web"] is not None and not e["reused"]:
            e["web_hash"] = pkg_hash(e["web"])
    for path in sorted(set(CACHE_OLD) - set(CACHE_NEW)):
        o = dict(CACHE_OLD[path])
        o["data"] = CACHE_OLD_REC[o["rec"][0]:o["rec"][0] + o["rec"][1]] if o["rec"] is not None else None
        out[path] = o
    for path, e in CACHE_NEW.items():
        o = {k: e[k] for k in ("src", "set", "use", "region", "web", "obj", "web_hash", "blob", "stats")}
        o["data"] = BLOB.get(e["blob"]) if e["blob"] is not None else None
        out[path] = o
    for path in sorted(out):
        data = out[path].pop("data")
        out[path]["rec"] = [len(rec), len(data)] if data is not None else None
        if data is not None:
            rec += data
    os.makedirs(CACHE_DIR, exist_ok=True)
    with open(CACHE_REC + ".tmp", "wb") as f:
        f.write(rec)
    with open(CACHE_JSON + ".tmp", "w") as f:
        json.dump({"version": CACHE_VERSION, "rec_sha": hashlib.sha1(bytes(rec)).hexdigest(), "meshes": out}, f)
    os.replace(CACHE_REC + ".tmp", CACHE_REC)
    os.replace(CACHE_JSON + ".tmp", CACHE_JSON)
    n = len(CACHE_NEW)
    k = sum(1 for e in CACHE_NEW.values() if e["reused"])
    why = ", ".join("%s %d" % (w, c) for w, c in sorted(CACHE_WHY.items()) if w != "reused")
    log("%d of %d copies rebuilt, %d reused%s" % (n - k, n, k, " (%s)" % why if why else ""))


def convert(state):
    src_map, web_map = "/Game/Maps/" + state, "/Game/Web/Maps/" + state
    # (the asset functions do not see an earlier run's map copy in a commandlet: remove the file and rescan)
    old = os.path.join(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir()),
                       "Web", "Maps", state + ".umap")
    if os.path.exists(old):
        os.remove(old)
        unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game/Web/Maps"], True)
    # the copy loses the components' own collision switch (awnings, trims, stubs set to no collision by build_scene
    # came back blocking, which sealed the arena on the web): read it from the Mac map and put it back
    unreal.EditorLoadingAndSavingUtils.load_map(src_map)
    switches = collision_switches()
    if not assets.duplicate_asset(src_map, web_map):
        raise RuntimeError("could not copy %s to %s" % (src_map, web_map))
    world = unreal.EditorLoadingAndSavingUtils.load_map(web_map)
    log("%s: %d components given back their Mac collision switch" % (web_map, restore_collision(switches)))
    log("%s: %d actors with Mac-only content (fountain, box 20) left out" % (web_map, drop_mac_only(web_map)))
    no_far_shadows(web_map)
    if state == "Past" and os.environ.get("COLOSSEUM_WEB_FOUNTAIN", "1") == "1":
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import web_fountain   # the still stand-in for the Mac's liquid falls (crowd26)
        log("%s: %d still fountain wedges" % (web_map, web_fountain.place(actors_sub)))
    points = reach_cells(state)
    # a mesh used in several places takes the nearest: first the distance of every use, then the copies
    near = {}
    for a in actors_sub.get_all_level_actors():
        cs = [c for c in a.get_components_by_class(unreal.StaticMeshComponent) if c.get_editor_property("static_mesh")]
        if not cs:
            continue
        o, e = a.get_actor_bounds(False)
        d = distance(points, o - e, o + e)
        for c in cs:
            k = c.get_editor_property("static_mesh").get_path_name()
            near[k] = min(near.get(k, 1e12), d)
            XFS.setdefault(k, []).append(c.get_world_transform())
            if c.get_collision_enabled() != unreal.CollisionEnabled.NO_COLLISION:
                COLL_ON.add(k)
    log("%s: %d Colossus components back on the statue with LODs" % (web_map, web_colossus()))
    swapped, kept = 0, 0
    for a in actors_sub.get_all_level_actors():
        for c in a.get_components_by_class(unreal.StaticMeshComponent):
            mesh = c.get_editor_property("static_mesh")
            if mesh is None or not mesh.get_path_name().startswith("/Game/Architecture/"):
                continue
            key = mesh.get_path_name()
            if key not in done:
                done[key] = guarded_web_mesh(mesh, min(near.get(key, 0.0), FAR.get(key, 1e12)), XFS.get(key, []),
                                             key in COLL_ON, allowed_error(key))
            if done[key] is None:
                kept += 1
                continue
            c.set_static_mesh(done[key])
            swapped += 1
    for k, d in near.items():
        FAR[k] = min(FAR.get(k, 1e12), d)
    if WEB_FIGURES:
        log("%s: %d figure meshes and groom bindings on web copies" % (web_map, swap_figures()))
    n = restore_collision(switches)
    if n:
        log("%s: %d more collision switches put back after the swaps" % (web_map, n))
    if not unreal.EditorLoadingAndSavingUtils.save_map(world, web_map):
        raise RuntimeError("could not save " + web_map)
    log("%s: %d components on web meshes, %d left on the Mac meshes" % (web_map, swapped, kept))


def main():
    t0 = time.time()
    load_cache()
    # a commandlet's asset registry may not have scanned the earlier run's copies yet (the map copy then fails)
    unreal.AssetRegistryHelpers.get_asset_registry().scan_paths_synchronous(["/Game/Web"], True)
    for state in MAPS:
        eye_pass(state)
    for state in MAPS:
        n0 = len(STATS)
        convert(state)
        b, a, c, e = (sum(x[i] for x in STATS[n0:]) for i in (1, 2, 3, 5))
        far = sum(1 for x in STATS[n0:] if x[4] > 300)
        log("%s: %d of the copies stand more than 3 m from any standing place" % (state, far))
        log("%s: %d meshes simplified to %.2f cm, %d to %d triangles (collision %d, of them %d exact; coarse %.2f cm)" % (
            state, len(STATS) - n0, TOL, b, a, c, e, COLL_TOL))
    for name, b, a, c, d, e in sorted(STATS, key=lambda x: -x[1])[:25]:
        log("  %s %d -> %d, collision %d (%d exact; %.0f m away)" % (name, b, a, c, e, d / 100))
    write_blob()
    save_cache()
    with open(os.path.join(CACHE_DIR, "rule.txt"), "w") as fh:
        fh.write("\n".join(RULE_LOG + ["near %s %.0f %.4f" % (k.split(".")[-1], v, allowed_error(k))
                                        for k, v in sorted(NEAR_EYE.items())]) + "\n")
    log("drawn error rule: %d copies measured this run (%s)" % (len(RULE_LOG), os.path.join(CACHE_DIR, "rule.txt")))
    for line in GUARD_LOG:
        log(line)
    log("guard: %d copies drop over 90 %% of their triangles" % len(GUARD_LOG))
    log("done in %.0f s" % (time.time() - t0))


if os.environ.get("COLOSSEUM_WEB_ARCH_NOMAIN") != "1":
    main()

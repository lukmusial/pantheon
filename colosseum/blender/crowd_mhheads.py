"""MetaHuman heads for the front rows, a sample (2026-12-22): a MetaHuman preset's head (LOD1, with its eyes and teeth)
fitted onto a spectator's head and neck, for AColosseumCrowd -ColosseumCrowdMHHeads (the few figures nearest the
visitor swap their own heads for it), with the library's brows, lashes, beard and hair moved onto it.

    blender -b -P blender/crowd_mhheads.py -- <lib> <presets> <out> [figure numbers]

<lib>: ue/scripts/crowd_grooms.py export_lib's strands (<groom>.cgs) and the heads they were made on (FBX); <presets>:
the MetaHuman presets' exports (people37's mh_out/presets/<Name>/Face.fbx). Per figure (assets/crowd/full/fig/v<NN>_0.npz):
1. the preset's head fitted to the figure's: a similarity by trimmed ICP from the preset's LOD0 head near its brows to
   the figure's face near its own (as blender/crowd_grooms.py), started from the brows (the library brows' roots, found
   on the preset through MetaHuman's shared topology);
2. the LOD1 head cut across the neck 17 cm below the brows, and its last 4 cm drawn onto the figure's own neck, so
   that it joins the body below the cut (the figure's material hides its own head above it: the cut's plane is in
   <out>/Fig<NN>_MH.json and goes to the mesh as its socket "Cut");
3. the library grooms carried from the head they were made on to the preset's (each root on its triangle, the same
   triangle of the shared topology) and on by the fit: brows, lashes, the beard and moustache where the figure has a
   beard, and hair where no veil or hood covers it.
Writes <out>/Fig<NN>_MH.fbx (the head: materials Skin_Head, Teeth, EyeLeft, EyeRight, EyeShell, Saliva, EyeEdge,
Cartilage), <out>/Fig<NN>_MH.abc and <out>/Fig<NN>_MH.json. Nothing of it is kept in the repository (MetaHuman
content: Epic's, local only).
"""
import json
import os
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import crowd_grooms as G       # noqa: E402  (its main() runs only as a script)

PRESETS = {"m": ("Lorenzo", "Victor"), "f": ("Vivian",)}
HAIR = {"m": "Hair_S_Messy", "f": "Hair_S_LowPonytail"}     # (the user: women's hair tied behind; Hair_S_Updo where missing)
LASHES = "Eyelashes_S_Fine"
HAIRLINE = 0.05             # m above the brows' middle, over the forehead's middle (women's swept-back hair)
CUT_BELOW_BROWS = float(os.environ.get("MH_CUT", "0.17"))      # m, in the preset's own size: below the collars
FADE = 0.025                # m above the cut: the head fades in (dithered, vertex alpha) over the figure's own neck
BAND = 0.05                 # m above the cut: the head's points drawn onto the figure's neck (wholly up to FADE)
KEEP = {"head_shader": "Skin_Head", "teeth_shader": "Teeth", "eyeLeft_shader": "EyeLeft", "eyeRight_shader": "EyeRight",
        "eyeshell_shader": "EyeShell", "saliva_shader": "Saliva", "eyeEdge_shader": "EyeEdge", "cartilage_shader": "Cartilage"}


def log(m):
    print("[crowd_mhheads] " + m, flush=True)


def import_lods(path):
    """{lod: (points (world, m), triangles, uv per triangle corner, material name per triangle)}"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    out = {}
    for o in bpy.data.objects:
        if o in before or o.type != "MESH":
            continue
        lod = int(o.name.split("LOD")[-1][:1]) if "LOD" in o.name else 0
        dg = bpy.context.evaluated_depsgraph_get()
        m = o.evaluated_get(dg).to_mesh()
        m.calc_loop_triangles()
        mw = o.matrix_world
        pts = np.array([tuple(mw @ v.co) for v in m.vertices])
        tris = np.array([tuple(t.vertices) for t in m.loop_triangles])
        uvl = m.uv_layers[0].data
        uv = np.array([[tuple(uvl[li].uv) for li in t.loops] for t in m.loop_triangles])
        names = [mm.name if mm else "" for mm in m.materials]
        mat = [names[t.material_index] for t in m.loop_triangles]
        out[lod] = (pts, tris, uv, mat)
    for o in [o for o in bpy.data.objects if o not in before]:
        bpy.data.objects.remove(o, do_unlink=True)
    return out


def bind(points, tris, roots):
    """each root's triangle and barycentric weights on a head (its nearest point)"""
    tree = BVHTree.FromPolygons([tuple(q) for q in points], [tuple(int(i) for i in t) for t in tris])
    out = []
    for r in roots:
        loc, _, idx, _ = tree.find_nearest(Vector(r))
        a, b, c = points[tris[idx]]
        v0, v1, v2 = b - a, c - a, np.array(loc) - a
        d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
        den = d00 * d11 - d01 * d01
        w1 = (d11 * d20 - d01 * d21) / den if den else 0.0
        w2 = (d00 * d21 - d01 * d20) / den if den else 0.0
        out.append((idx, 1 - w1 - w2, w1, w2))
    return out


def at(points, tris, b):
    """the bound point on another head of the same topology: its points, with the triangles of the head bound to (the
    vertex order is MetaHuman's on every head; Unreal's and the presets' exports triangulate differently)"""
    idx, w0, w1, w2 = b
    a, bb, c = points[tris[idx]]
    return w0 * a + w1 * bb + w2 * c


def head_only(lods, lod):
    pts, tris, uv, mat = lods[lod]
    mat = np.array(mat)
    names, counts = np.unique(mat, return_counts=True)
    head = next((m for m in names if m.startswith("head_shader")), names[np.argmax(counts)])     # (Unreal's export: unnamed)
    return pts, tris[mat == head]


VEIL_OFF = 0.014              # m: the veil this far off the MetaHuman head's skin (over the flat hair)
VEIL_MIN = 0.010              # m: and never nearer it than this, after the smoothing
VEIL_MAX = 0.15               # m: the most a point of it moves (and the range of its encoding, blender/crowd_mh_out.py)


def fit_veil(n, p, tris, kind, q1, t1, mat1, cut_p, cut_n, cen, out):
    """The figure's veil or hood (its outer garment's part round the head) drawn down onto the fitted MetaHuman head:
    each point to VEIL_OFF off the head's nearest skin, wholly above the cut, fading to nothing 8 cm below it; the
    moves smoothed over the cloth, written as Fig<NN>_veil.npy (one per figure point, the figure's frame, m) for the
    figure's rest mesh (blender/crowd_mh_out.py puts them in its vertex colour; the near material applies them
    where the MetaHuman head shows)"""
    ht = np.array([tt for tt, m in zip(t1, mat1) if m.startswith("head_shader")])
    head = BVHTree.FromPolygons([tuple(v) for v in q1], [tuple(int(i) for i in tt) for tt in ht])
    h = (p - cut_p) @ cut_n
    # (the part round the head is told by the figure's own head, skin and hair above the cut, which it was made on)
    ot = tris[(kind[tris].max(1) <= 2) & (h[tris].min(1) > 0.0)]
    own = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(int(i) for i in tt) for tt in ot])
    sel = np.where((kind == 4) & (np.linalg.norm(p - cen, axis=1) < 0.35) & (h > -0.08))[0]
    if not len(sel):
        return False
    d = np.zeros_like(p)
    w = np.zeros(len(p))
    fallback = []
    for i in sel:
        # along the line from the head's middle (so the cloth's folds and layers keep their order), or failing that
        # (below the jaw) to the nearest skin
        x = np.clip((h[i] + 0.08) / 0.08, 0.0, 1.0)
        # and only the part round the head: wholly within 6 cm of the figure's own head, fading out by 11 cm (the drape on the
        # shoulders and down the back stays as it hangs)
        loc0, _, _, gap = own.find_nearest(Vector(p[i]), 0.5)
        y = float(np.clip((0.11 - gap) / 0.05, 0.0, 1.0)) if loc0 is not None else 0.0
        w[i] = x * x * (3 - 2 * x) * y * y * (3 - 2 * y)
        v = p[i] - cen
        r = np.linalg.norm(v)
        # (the last skin along it: over the ears, not through them)
        far, start = None, cen.copy()
        for _ in range(4):
            hit = head.ray_cast(Vector(start), Vector(v / r), 0.3)
            if hit[0] is None:
                break
            far = np.linalg.norm(np.array(hit[0]) - cen)
            start = np.array(hit[0]) + v / r * 0.0005
        if far is not None and far < r + 0.02:
            d[i] = cen + v / r * (far + VEIL_OFF) - p[i]
            continue
        loc, nrm, _, _ = head.find_nearest(Vector(p[i]), 0.3)
        fallback.append(i)
        if loc is None:
            continue
        nrm = np.array(nrm)
        if (np.array(loc) - cen) @ nrm < 0:
            nrm = -nrm
        d[i] = np.array(loc) + nrm * VEIL_OFF - p[i]
    nb = [[] for _ in range(len(p))]
    vt = tris[(kind[tris] == 4).all(1)]
    for a_, b_ in np.concatenate([vt[:, [0, 1]], vt[:, [1, 2]], vt[:, [2, 0]]]):
        nb[a_].append(b_)
        nb[b_].append(a_)
    d *= w[:, None]
    for _ in range(8):
        d2 = d.copy()
        for i in sel:
            if nb[i]:
                d2[i] = 0.5 * d[i] + 0.5 * d[nb[i]].mean(0)
        d = d2
    # after smoothing: nowhere nearer than VEIL_MIN to the head's outermost skin along the line from its middle
    def outer(dirn):
        far, start = None, cen.copy()
        for _ in range(4):
            hit = head.ray_cast(Vector(start), Vector(dirn), 0.3)
            if hit[0] is None:
                break
            far = np.linalg.norm(np.array(hit[0]) - cen)
            start = np.array(hit[0]) + dirn * 0.0005
        return far
    # (and the more where its triangles are large: a flat triangle between points on a round head sags into it by
    # about edge^2 / 8 r)
    raised = set()
    for _ in range(4):
        q_all = p + d
        for i in sel:
            q = q_all[i]
            v = q - cen
            r = np.linalg.norm(v)
            far = outer(v / r)
            if far is None:
                continue
            edge = max((np.linalg.norm(q_all[j] - q) for j in nb[i]), default=0.0)
            need = VEIL_MIN + edge * edge / (5.0 * far)
            if r < far + need:
                d[i] = cen + v / r * (far + need) - p[i]
                raised.add(i)
    raised = len(raised)
    ln = np.linalg.norm(d, axis=1, keepdims=True)
    d = np.where(ln > VEIL_MAX, d / np.maximum(ln, 1e-9) * VEIL_MAX, d)
    # the check: every skin point of the head that the veil covered before (a line from the middle through it met the
    # veil beyond it) is still covered
    vt = tris[(kind[tris] == 4).all(1)]
    before = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(int(i) for i in tt) for tt in vt])
    after = BVHTree.FromPolygons([tuple(v) for v in p + d], [tuple(int(i) for i in tt) for tt in vt])
    hv = np.unique(ht)
    covered_n = bare = 0
    bare_t = []
    for i in hv:
        v = q1[i] - cen
        r = np.linalg.norm(v)
        if r < 1e-6 or (q1[i] - cut_p) @ cut_n < 0.03:
            continue
        hb = before.ray_cast(Vector(q1[i] + v / r * 0.001), Vector(v / r), 0.4)
        if hb[0] is None:
            continue
        covered_n += 1
        if after.ray_cast(Vector(q1[i] + v / r * 0.001), Vector(v / r), 0.4)[0] is None:
            bare += 1
            bare_t.append(hb[2])
    if os.environ.get("MH_VEIL_DEBUG"):
        np.savez(os.path.join(out, "Fig%02d_veildbg.npz" % n), w=w, d=d, sel=sel, bare_t=np.array(bare_t), vt=vt, fb=np.array(fallback))
    np.save(os.path.join(out, "Fig%02d_veil.npy" % n), d.astype(np.float32))
    log("Fig%02d: veil drawn onto the head: %d points, %.1f cm at most, %.1f mean, %d raised to %d mm; of the %d head points it covered, %d bare" % (
        n, len(sel), np.linalg.norm(d, axis=1).max() * 100, np.linalg.norm(d[sel], axis=1).mean() * 100, raised, VEIL_MIN * 1000, covered_n, bare))
    return True


def under_veil(strands, c, p, tris, kind, cut_p, cut_n):
    """Hair under a veil or hood (fitted to the figure's own, larger, hair): each strand's reach beyond its root (from
    the head's middle c) scaled so that its farthest point lies 4 mm inside the veil: the hair fills it, as the
    hair bound up under a palla did, and none comes through. Strands that reach no veil (the face's opening) stay."""
    cen = p[tris].mean(1)
    veil_t = (kind[tris].min(1) >= 3) & (np.linalg.norm(cen - c, axis=1) < 0.25) & ((cen - cut_p) @ cut_n > 0.0)
    if not veil_t.any():
        return strands, [1.0]
    veil = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(int(i) for i in tt) for tt in tris[veil_t]])
    out, ks = [], []
    for q in strands:
        r0 = np.linalg.norm(q[0] - c)
        limits = []
        for pt in q[1:]:
            v = pt - c
            r = np.linalg.norm(v)
            if r <= r0 + 1e-4:
                continue
            loc, _, _, dist = veil.ray_cast(Vector(c), Vector(v / r), 0.3)
            if loc is not None:
                limits.append((dist - 0.004 - r0) / (r - r0))
        if not limits:
            out.append(q)
            continue
        k = float(np.clip(min(limits), 0.2, 1.25))     # (no more than a quarter longer: an updo, not a bob)
        ks.append(k)
        d = q - c
        rr = np.linalg.norm(d, axis=1, keepdims=True)
        out.append(c + d / rr * (r0 + (rr - r0) * k))
    return out, (ks or [1.0])


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    lib, presets, out = argv[0], argv[1], argv[2]
    want = [int(a) for a in argv[3:]]
    os.makedirs(out, exist_ok=True)
    heads = dict(w for w in (line.split() for line in open(os.path.join(lib, "heads.txt"))) if len(w) == 2)   # (a groom with no binding: none)
    groom_heads, strands_of, preset_lods = {}, {}, {}

    def groom(name):
        """a library groom's strands and radii (Blender m) and the head (LOD0 points, triangles) it was made on"""
        if name not in strands_of:
            raw, radii = G.read_cgs(os.path.join(lib, name + ".cgs"))
            if heads[name] not in groom_heads:
                groom_heads[heads[name]] = head_only(import_lods(os.path.join(lib, heads[name] + ".fbx")), 0)
            strands_of[name] = (G.to_blender(raw, True), [r / 100.0 for r in radii], groom_heads[heads[name]])
        return strands_of[name]

    for f in sorted(os.listdir(G.CAST)):
        if not (f.startswith("F") and f.endswith(".json")):
            continue
        n = int(f[1:3])
        if want and n not in want:
            continue
        entry = json.load(open(os.path.join(G.CAST, f)))
        sex = entry["sex"]
        preset = PRESETS[sex][n % len(PRESETS[sex])]
        if preset not in preset_lods:
            preset_lods[preset] = import_lods(os.path.join(presets, preset, "Face.fbx"))
        lods = preset_lods[preset]
        p0, t0 = head_only(lods, 0)
        d = np.load(os.path.join(G.FULL, "fig", "v%02d_0.npz" % n))
        p, tris, uv = d["p"].astype(np.float64), d["tris"], d["uv"].astype(np.float64)
        brow_t = G.region_tris(uv, G.BROWS)
        brows_c = p[tris[brow_t]].reshape(-1, 3).mean(0)
        face_t = G.region_tris(uv, G.FACE)
        near_face = face_t & (np.linalg.norm(p[tris].mean(1) - brows_c, axis=1) < G.REACH)
        face_pts = p[np.unique(tris[near_face])]
        # 1. the brows on the preset (the library brows' roots through the shared topology), and the fit
        bname = G.BROWS_GROOM[sex]
        bst, _, (gp, gt) = groom(bname)
        bb = bind(gp, gt, [q[0] for q in bst])
        mh_brows = np.mean([at(p0, gt, b) for b in bb], 0)
        near_mh = p0[np.linalg.norm(p0 - mh_brows, axis=1) < G.REACH]
        s, R, t, err = G.fit(near_mh, face_pts, mh_brows, brows_c, near_mh.mean(0), face_pts.mean(0), (0.75, 1.05))

        def xf(q):
            return (s * (R @ np.asarray(q).T)).T + t
        # the cut: across the neck, CUT_BELOW_BROWS under the brows in the preset's frame (z up)
        cut_p = xf(mh_brows - np.array([0.0, 0.0, CUT_BELOW_BROWS]))
        cut_n = R @ np.array([0.0, 0.0, 1.0])
        # 2. the LOD1 head, fitted, cut, its neck drawn onto the figure's
        p1, t1, uv1, mat1 = lods[1]
        q1 = xf(p1)
        h = (q1 - cut_p) @ cut_n
        # the neck's axis: through the middle of the head's neck just above the cut (not the brows' point, which is
        # in front of it), so that the join's rays run out from inside the neck
        hs_ = np.zeros(len(q1), bool)
        for tt, m in zip(t1, mat1):
            if m.startswith("head_shader"):
                hs_[tt] = True
        ring = hs_ & (h > 0.0) & (h < 0.02)
        mid = q1[ring].mean(0)
        cut_p = mid - cut_n * ((mid - cut_p) @ cut_n)
        h = (q1 - cut_p) @ cut_n
        # the figure's own neck: its skin round the neck's axis (the line through the cut along its normal), not
        # its jaw or chin; each head point in the join's band is moved out (or in) along the ray from the axis to it,
        # onto the figure's neck: wholly up to FADE above the cut, less to nothing at BAND
        kind = d["kind"]
        cen = p[tris].mean(1)
        hc = (cen - cut_p) @ cut_n
        radial = cen - cut_p - np.outer(hc, cut_n)
        round_neck = (hc > -0.08) & (hc < 0.12) & (np.linalg.norm(radial, axis=1) < 0.13)
        neck_t = (kind[tris].max(1) == 0) & round_neck
        neck = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(int(i) for i in tt) for tt in tris[neck_t]])
        # and its garments there (the skin under them is gone): no point of the head may lie outside them
        cloth_t = (kind[tris].min(1) >= 3) & round_neck
        cloth = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(int(i) for i in tt) for tt in tris[cloth_t]]) if cloth_t.any() else None
        is_head = np.zeros(len(q1), bool)
        for tt, m in zip(t1, mat1):
            if m.startswith("head_shader"):
                is_head[tt] = True
        # the join as a smooth surface: our neck's radius round the axis, R(h, angle), sampled by rays (skin, or
        # 4 mm inside the garment where the garment covers it), gaps filled round the circle and smoothed; the head's
        # points in the band take that radius (wholly up to FADE, less to nothing at BAND), and no point of the head
        # up to 12 cm lies outside the garment there: one smooth seam, no point left behind, nothing spiking out
        u = np.cross(cut_n, [0.0, 0.0, 1.0] if abs(cut_n[2]) < 0.9 else [1.0, 0.0, 0.0])
        u /= np.linalg.norm(u)
        v_ = np.cross(cut_n, u)
        hs = np.arange(-0.03, 0.125, 0.005)
        angs = np.radians(np.arange(0, 360, 7.5))
        skin_r = np.full((len(hs), len(angs)), np.nan)
        cloth_r = np.full((len(hs), len(angs)), np.nan)
        for a_i, hh in enumerate(hs):
            o = cut_p + cut_n * hh
            for b_i, an in enumerate(angs):
                d_ = u * np.cos(an) + v_ * np.sin(an)
                hit = neck.ray_cast(Vector(o), Vector(d_), 0.12)
                if hit[0] is not None:
                    skin_r[a_i, b_i] = hit[3]
                if cloth is not None:
                    hit = cloth.ray_cast(Vector(o), Vector(d_), 0.15)
                    if hit[0] is not None:
                        cloth_r[a_i, b_i] = hit[3] - 0.004

        def smooth_ring(m, passes=3):
            m = m.copy()
            for row in m:                       # fill gaps round the circle (linear, wrapping)
                ok = ~np.isnan(row)
                if ok.sum() == 0:
                    continue
                idx = np.arange(len(row))
                row[~ok] = np.interp(idx[~ok], idx[ok], row[ok], period=len(row))
            rows = ~np.isnan(m).all(1)
            if rows.any():                      # rows with nothing at all: the nearest row's
                good = np.where(rows)[0]
                for i in np.where(~rows)[0]:
                    m[i] = m[good[np.argmin(abs(good - i))]]
            for _ in range(passes):
                m = (np.roll(m, 1, 1) + 2 * m + np.roll(m, -1, 1)) / 4
                m[1:-1] = (m[:-2] + 2 * m[1:-1] + m[2:]) / 4
            return m
        # the head's own neck radius, as a field the same way (median radius of its points per cell): our neck's is
        # taken only where it is within 1.5 cm of that (rays that miss our neck reach collars, jaws or nothing)
        own = np.full((len(hs), len(angs)), np.nan)
        sel = np.where(is_head & (h > hs[0]) & (h < hs[-1]))[0]
        rv_all = q1[sel] - cut_p - np.outer(h[sel], cut_n)
        ri = np.clip(np.round((h[sel] - hs[0]) / 0.005).astype(int), 0, len(hs) - 1)
        rj = np.round((np.arctan2(rv_all @ v_, rv_all @ u) % (2 * np.pi)) / np.radians(7.5)).astype(int) % len(angs)
        rr_all = np.linalg.norm(rv_all, axis=1)
        for a_i in range(len(hs)):
            for b_i in range(len(angs)):
                m_ = (ri == a_i) & (rj == b_i)
                if m_.any():
                    own[a_i, b_i] = np.median(rr_all[m_])
        own = smooth_ring(own, 1)
        ours = np.fmin(skin_r, cloth_r)
        # (ours + 1.5 mm where it is ours: nothing of our neck, visible below the fade, shows through the head's)
        target = np.where(np.abs(ours - own) < 0.025, ours + 0.0015, own)
        target = smooth_ring(target)
        limit = smooth_ring(cloth_r) if cloth is not None and not np.isnan(cloth_r).all() else None

        def sample(m, hh, an):
            fi = np.clip((hh - hs[0]) / 0.005, 0, len(hs) - 1.001)
            fj = (an % (2 * np.pi)) / np.radians(7.5)
            i0, j0 = int(fi), int(fj) % len(angs)
            j1 = (j0 + 1) % len(angs)
            ti, tj = fi - i0, fj - int(fj)
            r0 = m[i0, j0] * (1 - tj) + m[i0, j1] * tj
            r1 = m[i0 + 1, j0] * (1 - tj) + m[i0 + 1, j1] * tj
            return r0 * (1 - ti) + r1 * ti
        drawn = tucked = 0
        for i in np.where(is_head & (h < 0.12) & (h > -0.03))[0]:
            a = cut_p + cut_n * h[i]
            r = q1[i] - a
            rv = r - cut_n * (r @ cut_n)
            rl = np.linalg.norm(rv)
            if rl < 1e-4:
                continue
            an = np.arctan2(rv @ v_, rv @ u)
            rad_to = rl
            if h[i] < BAND and not np.isnan(target).all():
                w = 1.0 if h[i] <= FADE else float(np.clip(1.0 - (h[i] - FADE) / (BAND - FADE), 0.0, 1.0))
                w = w * w * (3 - 2 * w)
                rad_to = rl * (1 - w) + (sample(target, h[i], an) + 0.0006) * w
                drawn += 1
            q1[i] = a + rv / rl * rad_to
        # nothing of the head's neck in front of a garment: a point within 3 cm of one and not 3 mm behind it is
        # moved behind it, along the garment's normal (the chest under a low neckline, the collar's edge); the moves
        # spread smoothly over the neck (so it dents, not creases), then a last strict pass
        if cloth is not None and os.environ.get("MH_TUCK"):
            ht = np.array([tt for tt, m in zip(t1, mat1) if m.startswith("head_shader")])
            nb = [[] for _ in range(len(q1))]
            for a_, b_ in np.concatenate([ht[:, [0, 1]], ht[:, [1, 2]], ht[:, [2, 0]]]):
                nb[a_].append(b_)
                nb[b_].append(a_)
            zone = np.where(is_head & (h < 0.1) & (h > -0.03))[0]

            def pushes(strict):
                dsp = np.zeros_like(q1)
                for i in zone:
                    loc, nrm, _, dd = cloth.find_nearest(Vector(q1[i]), 0.03)
                    if loc is None:
                        continue
                    nrm = np.array(nrm)
                    off = (q1[i] - np.array(loc)) @ nrm
                    if off > (-0.001 if strict else -0.003):
                        dsp[i] = -nrm * (off + 0.003)
                return dsp
            for it in range(3):
                dsp = pushes(False)
                moved = np.linalg.norm(dsp, axis=1) > 0
                tucked = max(tucked, int(moved.sum()))
                for _ in range(12):
                    avg = np.array([dsp[nb[i]].mean(0) if nb[i] else dsp[i] for i in zone])
                    keep_ = dsp[zone]
                    # the larger of its own push and its neighbours' mean (so pushes only spread, never shrink)
                    big = np.linalg.norm(keep_, axis=1) >= np.linalg.norm(avg, axis=1)
                    dsp[zone] = np.where(big[:, None], keep_, avg)
                q1 += dsp
            dsp = pushes(True)
            q1 += dsp
        keep = []
        for k, (tt, m) in enumerate(zip(t1, mat1)):
            base = next((v for kk, v in KEEP.items() if m.startswith(kk)), None)
            if base is None:
                continue
            if base == "Skin_Head" and (h[tt] < 0.0).all():
                continue
            keep.append((k, base))
        me = bpy.data.meshes.new("Fig%02d_MH" % n)
        bm = bmesh.new()
        used = sorted(set(int(i) for k, _ in keep for i in t1[k]))
        remap = {i: j for j, i in enumerate(used)}
        verts = [bm.verts.new(tuple(q1[i])) for i in used]
        bm.verts.ensure_lookup_table()
        slots = list(dict.fromkeys(b for _, b in keep))
        uvl = bm.loops.layers.uv.new("UVMap")
        for k, base in keep:
            try:
                fc = bm.faces.new([verts[remap[int(i)]] for i in t1[k]])
            except ValueError:
                continue
            fc.material_index = slots.index(base)
            fc.smooth = True
            for lp, c in zip(fc.loops, uv1[k]):
                lp[uvl].uv = tuple(c)
        # a clean edge: cut along the plane itself (Skin_Head only reaches it), and the fade in vertex alpha
        bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=Vector(cut_p),
                               plane_no=Vector(cut_n), clear_inner=True, dist=1e-5)
        col = bm.verts.layers.float_color.new("Col")
        for v in bm.verts:
            a = float(np.clip((np.array(v.co) - cut_p) @ cut_n / FADE, 0.0, 1.0))
            v[col] = (1.0, 1.0, 1.0, a)
        bm.to_mesh(me)
        bm.free()
        for sl in slots:
            me.materials.append(bpy.data.materials.get(sl) or bpy.data.materials.new(sl))
        o = bpy.data.objects.new("Fig%02d_MH" % n, me)
        bpy.context.scene.collection.objects.link(o)
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.export_scene.fbx(filepath=os.path.join(out, "Fig%02d_MH.fbx" % n), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                                 add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE", use_custom_props=False,
                                 colors_type="LINEAR")
        bpy.data.objects.remove(o, do_unlink=True)
        # 3. the grooms (under a veil or hood, the veil first drawn onto the head)
        covered = entry["dress"].get("palla") == "head" or bool(entry["dress"].get("hood"))
        skull = xf(p0[(p0 - mh_brows) @ np.array([0.0, 0.0, 1.0]) > -0.03].mean(0))     # the cranium's middle
        # the fitted head for the veil's cloth drape (blender/crowd_veils.py): its skin, the brows' middle, the cranium's
        hs_t = np.array([tt for tt, m in zip(t1, mat1) if m.startswith("head_shader")])
        np.savez_compressed(os.path.join(out, "Fig%02d_MHhead.npz" % n), p=q1.astype(np.float32), tris=hs_t, brows=xf(mh_brows), skull=skull,
                            cut_p=cut_p, cut_n=cut_n)
        veil = covered and os.environ.get("MH_VEIL_FIELD") and fit_veil(n, p, tris, kind, q1, t1, mat1, cut_p, cut_n, skull, out)
        veil_bvh = None
        if veil:
            pv = p + np.load(os.path.join(out, "Fig%02d_veil.npy" % n))
            vt_ = tris[(kind[tris] == 4).all(1)]
            veil_bvh = BVHTree.FromPolygons([tuple(v) for v in pv], [tuple(int(i) for i in tt) for tt in vt_])
        parts = [("Brows", [bname]), ("Lashes", [LASHES])]
        if entry.get("beard"):
            parts.append(("Beard", list(G.BEARD_GROOMS)))
        hair = HAIR[sex] if os.path.exists(os.path.join(lib, HAIR[sex] + ".cgs")) else "Hair_S_Updo"
        parts.append(("Hair", [hair]))
        objs, counts, labels = [], [], []
        for label, names in parts:
            names = [nm for nm in names if os.path.exists(os.path.join(lib, nm + ".cgs"))]
            if not names:
                log("Fig%02d: no strands for %s in %s" % (n, label, lib))
                continue
            got, rad = [], []
            for name in names:
                st, rr, (gp, gt) = groom(name)
                bs = bind(gp, gt, [q[0] for q in st])
                for q, r, b in zip(st, rr, bs):
                    root = at(p0, gt, b)
                    got.append(xf(q - q[0] + root))
                    rad.append(r * s)
            if label == "Hair" and sex == "f":
                # the locks by the face go, and the updo's fringe is swept back: hair bound up, parted, off the face (the period's
                # portraits); a strand with any point below the brows and in front of the ears
                bw = xf(mh_brows)
                fwd = bw - xf(p0.mean(0))
                fwd = fwd - cut_n * (fwd @ cut_n)
                fwd /= np.linalg.norm(fwd)
                side = np.cross(cut_n, fwd)
                rng = np.random.default_rng(n)
                got2, rad2 = [], []
                for q, r in zip(got, rad):
                    low = (q - bw) @ cut_n < -0.005
                    front = (q - bw) @ fwd > -0.075
                    # and the fringe: a strand from the front of the scalp whose tip hangs below its root
                    fringe = hair == "Hair_S_Updo" and (q[0] - bw) @ fwd > -0.06 and (q[-1] - q[0]) @ cut_n < -0.01
                    lat_ = (q[0] - bw) @ side
                    up_ = (q[0] - bw) @ cut_n
                    # a natural hairline: none rooted below it on the forehead (lowest at the temples, highest
                    # over the middle), thinning over its last centimetre
                    if (q[0] - bw) @ fwd > -0.05:
                        line = HAIRLINE - 0.012 * min(abs(lat_) / 0.06, 1.0) ** 2
                        if up_ < line or (up_ < line + 0.01 and rng.random() > (up_ - line) / 0.01):
                            continue
                    if fringe:
                        # swept back from a centre parting: the strand's way from its root turned over (down to up,
                        # forward to back) and out to its side, then laid onto the scalp (flush at the root, at
                        # most 1.2 cm off it further on)
                        dd = q - q[0]
                        dd = dd - 2.0 * np.outer(np.minimum(dd @ cut_n, 0.0), cut_n)
                        dd = dd - 2.0 * np.outer(np.maximum(dd @ fwd, 0.0), fwd)
                        arc = np.linalg.norm(dd, axis=1)
                        dd = dd + np.outer(arc * 0.35 * (1.0 if lat_ >= 0 else -1.0), side)
                        q = q[0] + dd
                        cen = xf(p0.mean(0))
                        r0 = np.linalg.norm(q[0] - cen)
                        v = q - cen
                        rr = np.linalg.norm(v, axis=1, keepdims=True)
                        lift = 0.012 * np.clip(arc / 0.04, 0.0, 1.0)[:, None]
                        q = cen + v / rr * np.clip(rr, r0, r0 + lift)
                        low = (q - bw) @ cut_n < -0.005
                        front = (q - bw) @ fwd > -0.075
                    if not (low & front).any():
                        got2.append(q)
                        rad2.append(r)
                counts.append("%d hair strands by the face dropped" % (len(got) - len(got2)))
                got, rad = got2, rad2
            cen = xf(p0[(p0 - mh_brows) @ np.array([0.0, 0.0, 1.0]) > -0.03].mean(0))     # the cranium's middle
            if label == "Hair" and covered:
                # under a veil or hood (the user, 2026-12-22: the hood close to the head, the hair loose or tied
                # behind, no bun): every strand laid flat, no further than 4 mm off the scalp
                flat = []
                for q in got:
                    r0 = np.linalg.norm(q[0] - cen)
                    v = q - cen
                    rr = np.linalg.norm(v, axis=1, keepdims=True)
                    qf = cen + v / rr * np.clip(rr, r0, r0 + 0.004)
                    if veil_bvh is not None:
                        # and nothing through the veil: each point 3 mm inside it, along the line from the middle
                        for j in range(len(qf)):
                            vj = qf[j] - cen
                            rj = np.linalg.norm(vj)
                            hit = veil_bvh.ray_cast(Vector(cen), Vector(vj / rj), rj + 0.01)
                            if hit[0] is not None and hit[3] < rj + 0.003:
                                qf[j] = cen + vj / rj * max(hit[3] - 0.003, 0.0)
                    flat.append(qf)
                got = flat
                counts.append("hair laid flat under the veil")

            if label == "Brows" and sex == "f":
                # light, fine brows: every other strand of the library's fine ones, thinner
                got, rad = got[::2], [r * 0.75 for r in rad[::2]]
            counts.append("%s %d" % (label, len(got)))
            labels.append(label)
            objs.append(G.write_curves("Fig%02d_MH_%s" % (n, label), got, rad))
        bpy.ops.object.select_all(action="DESELECT")
        for ob in objs:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.wm.alembic_export(filepath=os.path.join(out, "Fig%02d_MH.abc" % n), selected=True, start=1, end=1)
        for ob in objs:
            bpy.data.objects.remove(ob, do_unlink=True)
        json.dump({"veil": bool(veil), "preset": preset, "hide_point": list(cut_p + cut_n * FADE), "cut_point": list(cut_p), "cut_normal": list(cut_n), "scale": s, "fit_mm": err * 1000, "groups": labels},
                  open(os.path.join(out, "Fig%02d_MH.json" % n), "w"), indent=1)
        log("Fig%02d (%s): %s, fit scale %.3f, %.1f mm off; neck: %d points drawn onto the figure's, %d tucked inside its garments; %s" % (
            n, sex, preset, s, err * 1000, drawn, tucked, ", ".join(counts)))


main()

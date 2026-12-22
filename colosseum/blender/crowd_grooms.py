"""The front rows' grooms, a sample (2026-12-22): the MetaHuman library's beard, moustache and brows re-rooted onto
the spectators' own faces, for AColosseumCrowd -ColosseumCrowdGrooms (the few figures nearest the visitor).

    blender -b -P blender/crowd_grooms.py -- <lib> <out> [figure numbers]

<lib> holds what ue/scripts/crowd_grooms.py export_lib wrote: each library groom's strands (<name>.cgs, as authored,
Unreal centimetres) and the MetaHuman head it was made on (<head>.fbx, heads.txt). For each figure (assets/crowd/full:
fig/v<NN>_0.npz, the figure at rest as its near mesh, and near/Fig<NN>_C.png) this:
1. fits the MetaHuman head to the figure's own head: a similarity (turn, scale, shift) by trimmed ICP from the head's
   points to the figure's face within 13 cm of the brows, started with the two brows' and faces' fronts aligned;
2. moves every strand with it, then shifts each strand so its root sits on the figure's skin (the nearest point of the
   face), keeping its shape;
3. keeps the strands whose root lies under the figure's own beard or brow cards where their texture has cover
   (MakeHuman's proxies: where this figure has hair), and roots copies of the nearest strand where the cover has none;
4. writes <out>/Fig<NN>.abc: the beard (with the moustache) and the brows as two curve objects, in the figure's frame
   (metres x 100, as blender/box_figures.py writes grooms), rigid, no binding.
The library grooms are the MetaHumanCharacter plugin's Optional content (Epic's); their re-rooted strands are written
to assets/crowd/grooms, which is not in the repository.
"""
import json
import os
import struct
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
FULL = os.path.join(ROOT, "assets", "crowd", "full")
CAST = os.path.join(ROOT, "assets", "crowd", "mh", "cast")
GROOM_SCALE = 100.0
TEX_W, TEX_H = 2048, 1024
FACE = (0, 0, 448, 1024)
BEARD = (1472, 0, 512, 512)
BROWS = (704, 512, 256, 128)
HAIR_TOP = 0.15
REACH = 0.13          # m round the brows: the part of both heads the fit uses
# the sample's library grooms (ue/scripts/crowd_grooms.py GROOMS): beard and moustache for every bearded figure, brows
# by sex
BEARD_GROOMS = ("Beard_M_Curly", "Mustache_S_Full")          # the user's pick for Hadrian (B), 2026-12-22
BROWS_GROOM = {"m": "Eyebrows_M_Full", "f": "Eyebrows_M_Fine"}
# scalp hair over the figure's own painted hair (the user's option 2, 2026-12-22: strands visibly in front of the cap at
# 1 m), by sex; none under a hood or a palla drawn over the head
HAIR_GROOM = {"m": "Hair_S_Messy"}        # (the women's pulled-back and ponytail strands stood off their braids and buns:
                                        # their own painted hair stays, 2026-12-22)
HAIR = (960, 0, 512, 512)
HAIR_LIFT = 0.0015      # m off the cap along its normal, roots and strands, so they lie in front of the painted hair
HAIR_OFF = 0.012        # m: a strand ends where it stands further than this off the cap


def log(m):
    print("[crowd_grooms] " + m, flush=True)


def read_cgs(path):
    """strands (list of (n, 3) arrays, Unreal cm) and radii (list of (n,) arrays), all groups together"""
    b = open(path, "rb").read()
    assert b[:4] == b"CGS1", path
    k = 4
    (groups,) = struct.unpack_from("<i", b, k)
    k += 4
    strands, radii = [], []
    for _ in range(groups):
        curves, points = struct.unpack_from("<ii", b, k)
        k += 8
        counts = np.frombuffer(b, "<i4", curves, k)
        k += 4 * curves
        pts = np.frombuffer(b, "<f4", points * 4, k).reshape(points, 4)
        k += 16 * points
        off = np.concatenate([[0], np.cumsum(counts)])
        for c in range(curves):
            strands.append(pts[off[c]:off[c + 1], :3].astype(np.float64))
            radii.append(pts[off[c]:off[c + 1], 3].astype(np.float64))
    return strands, radii


def tri_tree(p, tris):
    return BVHTree.FromPolygons([tuple(map(float, q)) for q in p], [tuple(map(int, t)) for t in tris])


def head_points(path):
    """the MetaHuman head's vertices (Blender metres, as imported) and its triangles"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    pts, tris = [], []
    for o in bpy.data.objects:
        if o in before or o.type != "MESH":
            continue
        dg = bpy.context.evaluated_depsgraph_get()
        m = o.evaluated_get(dg).to_mesh()
        m.calc_loop_triangles()
        base = sum(len(q) for q in pts)
        mw = o.matrix_world
        pts.append(np.array([tuple(mw @ v.co) for v in m.vertices]))
        tris.extend([(t.vertices[0] + base, t.vertices[1] + base, t.vertices[2] + base) for t in m.loop_triangles])
    for o in [o for o in bpy.data.objects if o not in before]:
        bpy.data.objects.remove(o, do_unlink=True)
    return np.concatenate(pts), np.array(tris)


def to_blender(strands, flip):
    """Unreal cm to Blender m: x, -y, z (Unreal's importers mirror y), or as is when flip is False"""
    s = np.array([1.0, -1.0 if flip else 1.0, 1.0]) / 100.0
    return [q * s for q in strands]


def umeyama(a, b):
    """s, R, t with b ~ s R a + t (least squares)"""
    ma, mb = a.mean(0), b.mean(0)
    A, B = a - ma, b - mb
    U, S, Vt = np.linalg.svd(B.T @ A / len(a))
    D = np.eye(3)
    D[2, 2] = np.sign(np.linalg.det(U @ Vt))
    R = U @ D @ Vt
    s = np.trace(np.diag(S) @ D) / (A ** 2).sum(1).mean()
    return s, R, mb - s * R @ ma


def turn_z(v_from, v_to):
    a = np.arctan2(v_to[1], v_to[0]) - np.arctan2(v_from[1], v_from[0])
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def fit(src, dst, src_brows, dst_brows, src_mid, dst_mid, scale_range=None):
    """the similarity taking the MetaHuman head (src points) onto the figure's (dst points); scale_range: (lo, hi) to
    keep the scale in, started at the two point sets' size ratio"""
    f_src = (src_brows - src_mid) * np.array([1, 1, 0])
    f_dst = (dst_brows - dst_mid) * np.array([1, 1, 0])
    R = turn_z(f_src, f_dst)
    s = 1.0
    if scale_range:
        s = float(np.clip(np.sqrt(((dst - dst.mean(0)) ** 2).sum(1).mean() / ((src - src.mean(0)) ** 2).sum(1).mean()), *scale_range))
    t = dst_brows - s * R @ src_brows
    kd = KDTree(len(dst))
    for i, q in enumerate(dst):
        kd.insert(Vector(q), i)
    kd.balance()
    rng = np.random.default_rng(1)
    pick = src[rng.choice(len(src), min(4000, len(src)), replace=False)]
    for it in range(40):
        moved = (s * (R @ pick.T)).T + t
        near = np.array([kd.find(Vector(q))[0] for q in moved])
        d = np.linalg.norm(near - moved, axis=1)
        keep = d <= np.quantile(d, 0.75)
        s, R, t = umeyama(pick[keep], near[keep])
        if scale_range and not scale_range[0] <= s <= scale_range[1]:
            s = float(np.clip(s, *scale_range))
            t = near[keep].mean(0) - s * R @ pick[keep].mean(0)
    moved = (s * (R @ pick.T)).T + t
    d = np.array([kd.find(Vector(q))[2] for q in moved])
    return s, R, t, float(np.median(d))


def cover_at(tree, p, tris, uv, alpha, region, q):
    """the hair cover (0-1) of the card nearest q within 2 cm and in region of the texture, else 0"""
    loc, nrm, idx, dist = tree.find_nearest(Vector(q), 0.02)
    if loc is None:
        return 0.0
    a, b, c = p[tris[idx]]
    v0, v1, v2 = b - a, c - a, np.array(loc) - a
    d00, d01, d11, d20, d21 = v0 @ v0, v0 @ v1, v1 @ v1, v2 @ v0, v2 @ v1
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-18:
        return 0.0
    w1 = (d11 * d20 - d01 * d21) / den
    w2 = (d00 * d21 - d01 * d20) / den
    t = uv[idx]
    u, v = (1 - w1 - w2) * t[0] + w1 * t[1] + w2 * t[2]
    x, y = int(u * TEX_W), int((1.0 - v) * TEX_H)
    x0, y0, w, h = region
    if not (x0 <= x < x0 + w and y0 <= y < y0 + h):
        return 0.0
    return min(alpha[y, x] / HAIR_TOP, 1.0) if alpha[y, x] < 0.16 else 0.0


def region_tris(uv, region):
    c = uv.mean(1)
    x, y = c[:, 0] * TEX_W, (1.0 - c[:, 1]) * TEX_H
    x0, y0, w, h = region
    return (x > x0) & (x < x0 + w) & (y > y0) & (y < y0 + h)


def lift(m, cap, centre):
    """a strand on the cap: each point at least HAIR_LIFT in front of the cap's surface (along its normal), so the
    strands show in front of the painted hair and none sinks into it"""
    m = m.copy()
    for i in range(len(m)):
        loc, nrm, _, dist = cap.find_nearest(Vector(m[i]), 0.03)
        if loc is None:
            continue
        nrm = np.array(nrm)
        if (np.array(loc) - centre) @ nrm < 0:          # (the cards' winding: outwards from the head)
            nrm = -nrm
        h = (m[i] - np.array(loc)) @ nrm
        if h < HAIR_LIFT:
            m[i] = m[i] + (HAIR_LIFT - h) * nrm
    return m


def trim(m, cap, p, tris, uv, alpha):
    """a strand cut where it leaves the painted hair (off the cap's cover, or more than HAIR_OFF from it): the
    library's fringe and tails go, the strands lie over the figure's own hair and end at its hairline"""
    for i in range(1, len(m)):
        loc, _, _, dist = cap.find_nearest(Vector(m[i]), HAIR_OFF)
        if loc is None or cover_at(cap, p, tris, uv, alpha, HAIR, m[i]) < 0.3:
            return m[:i] if i >= 3 else None
    return m


def reroot(strands, radii, skin, cards, p, tris, uv, alpha, region, spacing, centre=None):
    """the strands (each with the fit of its head) moved by the fit, rooted on the skin, kept under the cards' cover,
    and filled where it has none"""
    out, rad = [], []
    for (xf, q), r in zip(strands, radii):
        s, R, t = xf
        m = (s * (R @ q.T)).T + t
        loc, nrm, _, _ = skin.find_nearest(Vector(m[0]))
        if loc is None:
            continue
        m = m + (np.array(loc) - m[0])
        if region == HAIR:
            m = trim(lift(m, cards, centre), cards, p, tris, uv, alpha)
            if m is None:
                continue
        # beards: under the cards' cover; brows (thin cards whose cover is a few texels across, which a fit a few mm
        # off misses): under the cards at all
        if (cover_at(cards, p, tris, uv, alpha, region, m[0]) > 0.25 if region != BROWS
                else cards.find_nearest(Vector(m[0]), 0.012)[0] is not None):
            out.append(m)
            rad.append((r * s)[:len(m)])
    kept = len(out)
    if not out:
        return out, rad, 0, 0
    # the cover's own points with no strand within the library's spacing: the nearest kept strand again, there
    kd = KDTree(len(out))
    for i, q in enumerate(out):
        kd.insert(Vector(q[0]), i)
    kd.balance()
    cells = {}

    def cell(q):
        return tuple(np.floor(q / spacing).astype(int))

    for q in out:
        cells.setdefault(cell(q[0]), []).append(q[0])

    def crowded(q):
        c = cell(q)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for o in cells.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if np.linalg.norm(o - q) < spacing * 1.5:
                            return True
        return False

    sel = np.where(region_tris(uv, region))[0]
    rng = np.random.default_rng(7)
    added = 0
    for ti in sel:
        a, b, c = p[tris[ti]]
        area = 0.5 * np.linalg.norm(np.cross(b - a, c - a))
        for _ in range(rng.poisson(area / (spacing * spacing))):
            w = rng.random(2)
            if w.sum() > 1:
                w = 1 - w
            q = a + w[0] * (b - a) + w[1] * (c - a)
            if cover_at(cards, p, tris, uv, alpha, region, q) < 0.5:
                continue
            loc, _, _, _ = skin.find_nearest(Vector(q))
            if loc is None:
                continue
            root = np.array(loc)
            if crowded(root):
                continue
            _, k, _ = kd.find(Vector(root))
            q = out[k] - out[k][0] + root
            if region == HAIR:
                q = trim(lift(q, cards, centre), cards, p, tris, uv, alpha)
                if q is None:
                    continue
            out.append(q)
            rad.append(rad[k][:len(q)])
            cells.setdefault(cell(root), []).append(root)
            added += 1
    return out, rad, kept, added


def write_curves(name, strands, radii):
    hc = bpy.data.hair_curves.new(name)
    hc.add_curves([len(q) for q in strands])
    flat = np.concatenate(strands) * GROOM_SCALE
    hc.position_data.foreach_set("vector", flat.ravel().tolist())
    if "radius" not in hc.attributes:
        hc.attributes.new("radius", "FLOAT", "POINT")
    hc.attributes["radius"].data.foreach_set("value", (np.concatenate(radii) * GROOM_SCALE).tolist())
    o = bpy.data.objects.new(name, hc)
    bpy.context.scene.collection.objects.link(o)
    return o


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    lib, out = argv[0], argv[1]
    want = [int(a) for a in argv[2:]]
    os.makedirs(out, exist_ok=True)
    heads = dict(w for w in (line.split() for line in open(os.path.join(lib, "heads.txt"))) if len(w) == 2)   # (a groom with no binding: none)

    def alpha_of(path):
        img = bpy.data.images.load(path)
        img.colorspace_settings.name = "Non-Color"
        w, h = img.size
        px = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        return px.reshape(h, w, 4)[::-1, :, 3].astype(np.float64)
    report = []
    cache = {}

    def library(name):
        """a library groom, in Blender metres, with its head's points and triangles"""
        if name in cache:
            return cache[name]
        hp, ht = head_points(os.path.join(lib, heads[name] + ".fbx"))
        raw, radii = read_cgs(os.path.join(lib, name + ".cgs"))
        tree = tri_tree(hp, ht)
        best = None
        for flip in (True, False):
            st = to_blender(raw, flip)
            roots = np.array([q[0] for q in st[::max(1, len(st) // 500)]])
            d = np.median([tree.find_nearest(Vector(r))[3] for r in roots])
            if best is None or d < best[0]:
                best = (d, flip, st)
        log("%s: %d strands, roots %.1f mm from its head (y %s), radius %.4f-%.4f cm" % (
            name, len(raw), best[0] * 1000, "mirrored" if best[1] else "as is", min(r.min() for r in radii), max(r.max() for r in radii)))
        cache[name] = (best[2], [r / 100.0 for r in radii], hp)
        return cache[name]

    for f in sorted(os.listdir(CAST)):
        if not (f.startswith("F") and f.endswith(".json")):
            continue
        n = int(f[1:3])
        if want and n not in want:
            continue
        entry = json.load(open(os.path.join(CAST, f)))
        d = np.load(os.path.join(FULL, "fig", "v%02d_0.npz" % n))
        p, tris, uv = d["p"].astype(np.float64), d["tris"], d["uv"].astype(np.float64)
        alpha = alpha_of(os.path.join(FULL, "near", "Fig%02d_C.png" % n))
        brow_t = region_tris(uv, BROWS)
        beard_t = region_tris(uv, BEARD)
        face_t = region_tris(uv, FACE)
        brows_c = p[tris[brow_t]].reshape(-1, 3).mean(0)
        near_face = face_t & (np.linalg.norm(p[tris].mean(1) - brows_c, axis=1) < REACH)
        face_pts = p[np.unique(tris[near_face])]
        skin = tri_tree(p, tris[near_face])
        objs = []
        line = "Fig%02d (%s, %s)" % (n, entry["sex"], entry.get("beard") or "no beard")
        parts = [("Brows", (BROWS_GROOM[entry["sex"]],), brow_t, BROWS, 0.0007)]
        if entry.get("beard"):
            parts.insert(0, ("Beard", BEARD_GROOMS, beard_t, BEARD, 0.0012))
        dress = entry.get("dress") or {}
        if entry["sex"] in HAIR_GROOM and not (dress.get("hood") or dress.get("palla") == "head"):
            parts.append(("Hair", (HAIR_GROOM[entry["sex"]],), region_tris(uv, HAIR), HAIR, 0.0015))
        fits = {}       # per MetaHuman head the grooms were made on
        for label, names, sel, region, spacing in parts:
            cards = tri_tree(p, tris[sel])
            sub_tris = tris[sel]
            sub_uv = uv[sel]
            strands, radii = [], []
            for name in names:
                st, rr, hp = library(name)
                if heads[name] not in fits:
                    # the fit, once per figure and head: the MetaHuman head onto this face, started from the brows
                    # made on that head
                    brows_name = next(b for b in BROWS_GROOM.values() if heads[b] == heads[name])
                    bst, _, _ = library(brows_name)
                    mh_brows = np.array([q[0] for q in bst]).mean(0)
                    near_mh = hp[np.linalg.norm(hp - mh_brows, axis=1) < REACH]
                    s, R, t, err = fit(near_mh, face_pts, mh_brows, brows_c, near_mh.mean(0), face_pts.mean(0))
                    fits[heads[name]] = (s, R, t)
                    line += "; fit to %s: scale %.3f, %.1f mm off (median)" % (heads[name], s, err * 1000)
                xf = fits[heads[name]]
                strands += [(xf, q) for q in st]
                radii += rr
            got, rad, kept, added = reroot(strands, radii, cards if region == HAIR else skin, cards, p, sub_tris, sub_uv, alpha, region, spacing,
                                           p[np.unique(sub_tris)].mean(0))
            line += "; %s %d of %d kept, %d added" % (label, kept, len(strands), added)
            if got:
                objs.append(write_curves("Fig%02d_%s" % (n, label), got, rad))
        if objs:
            bpy.ops.object.select_all(action="DESELECT")
            for o in objs:
                o.select_set(True)
            bpy.context.view_layer.objects.active = objs[0]
            bpy.ops.wm.alembic_export(filepath=os.path.join(out, "Fig%02d.abc" % n), selected=True, start=1, end=1)
            for o in objs:
                bpy.data.objects.remove(o, do_unlink=True)
        log(line)
        report.append(line)
    with open(os.path.join(out, "report.txt"), "w") as fh:
        fh.write("\n".join(report) + "\n")


if __name__ == "__main__":
    main()

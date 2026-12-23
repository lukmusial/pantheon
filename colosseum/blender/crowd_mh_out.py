"""The second half of blender/crowd_mh.py: a posed, dressed figure into the near figure (FBX), its texture, and the
file the cards are made from (tools/crowd_atlas_real.py).

    weights   the skinned parts keep MakeHuman's; the dress takes those of the nearest point of the body
    offsets   the two small changes of pose (crowd_mh.IDLE, CHEER) as each point's move, in the figure's frame
    frame     forward (-y in Blender) to +x, the figure's left to +y; the origin at the seat (seated) or 0.48 m
              behind the feet (standing), the soles 0.44 m below it; scaled to the figure's size
    layout    every part's own UVs moved into its place in the figure's texture (crowd_mh.LAYOUT); the dress gets
              new UVs packed into the cloth's place
    texture   the parts' own textures copied into the layout: skin to a common middle tone (the engine tones it per
              seat), hair, beard, brows and lashes as grey with their own light and dark (the engine colours them
              per seat), their cover in alpha below crowd_mh.HAIR_TOP; the dress as wool, stripes and leather
    shade     what part of the sky each point sees, by rays against the figure (without its hair) and the stone
              it sits on: the seat, the riser below its edge, the step below and the riser behind
"""
import math
import os

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

import crowd_mh as C


def srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def load_image(path):
    """An image as RGBA floats, rows from the top, values as stored (sRGB)."""
    img = bpy.data.images.load(os.path.join(C.ROOT, path), check_existing=True)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(h, w, 4)[::-1].copy()


def resize(a, w, h):
    """Resample an RGBA float array (rows from the top) to w x h, by Blender's image scaling."""
    img = bpy.data.images.new("resize", a.shape[1], a.shape[0], alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.ascontiguousarray(a[::-1], np.float32).ravel())
    img.scale(w, h)
    out = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(out)
    bpy.data.images.remove(img)
    return out.reshape(h, w, 4)[::-1].copy()


def freeze(o):
    world = o.matrix_world.copy()
    o.parent = None
    o.data.transform(world)
    o.matrix_world = Matrix.Identity(4)


def uv_array(o):
    me = o.data
    if not me.uv_layers:
        return None
    raw = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers.active.data.foreach_get("uv", raw)
    return raw.reshape(-1, 2)


def set_uv(o, uv, name="UVMap"):
    me = o.data
    while me.uv_layers:
        me.uv_layers.remove(me.uv_layers[0])
    layer = me.uv_layers.new(name=name)
    layer.data.foreach_set("uv", np.ascontiguousarray(uv, np.float32).ravel())


def region_uv(uv, rect, src=(0.0, 0.0, 1.0, 1.0)):
    """Move UVs from the source rectangle (u0, v0, u1, v1) into a layout rectangle (pixels from the top left)."""
    x, y, w, h = rect
    u = (uv[:, 0] - src[0]) / (src[2] - src[0])
    v = (uv[:, 1] - src[1]) / (src[3] - src[1])
    pu = (x + C.PAD + u * (w - 2 * C.PAD)) / C.TEX_W
    pv = 1.0 - (y + C.PAD + (1.0 - v) * (h - 2 * C.PAD)) / C.TEX_H
    return np.stack((pu, pv), 1)


def paste(tex, rect, img, src=(0.0, 0.0, 1.0, 1.0)):
    """Copy the source rectangle of an image (RGBA float) into the layout rectangle, with a margin of its edge."""
    H, W = img.shape[:2]
    x0, x1 = int(src[0] * W), int(math.ceil(src[2] * W))
    y0, y1 = int((1.0 - src[3]) * H), int(math.ceil((1.0 - src[1]) * H))
    x, y, w, h = rect
    inner = np.clip(resize(img[y0:y1, x0:x1], w - 2 * C.PAD, h - 2 * C.PAD), 0, 1)
    tex[y + C.PAD:y + h - C.PAD, x + C.PAD:x + w - C.PAD] = inner
    # the margin: the edge's texels carried out
    block = tex[y:y + h, x:x + w]
    block[:C.PAD] = block[C.PAD:C.PAD + 1]
    block[h - C.PAD:] = block[h - C.PAD - 1:h - C.PAD]
    block[:, :C.PAD] = block[:, C.PAD:C.PAD + 1]
    block[:, w - C.PAD:] = block[:, w - C.PAD - 1:w - C.PAD]


def hair_grey(img):
    """A hair texture as grey with its own light and dark (middle 0.5 in linear light), cover in alpha."""
    rgb, a = linear(img[..., :3]), img[..., 3]
    lum = rgb @ np.array((0.3, 0.59, 0.11), np.float32)
    covered = a > 0.5
    mid = float(np.median(lum[covered])) if covered.any() else 0.2
    g = np.clip(0.5 * np.clip(lum / max(mid, 1e-3), 0.45, 1.7), 0, 1)
    out = np.zeros_like(img)
    out[..., :3] = srgb(g)[..., None]
    out[..., 3] = C.HAIR_TOP * a
    return out


SKIN_MID = np.array((0.50, 0.345, 0.27), np.float32)     # the skin's middle tone in linear light (the engine tones it per seat)


def skin_tone(img, face_src):
    rgb = linear(img[..., :3])
    H, W = rgb.shape[:2]
    x0, x1 = int(face_src[0] * W), int(face_src[2] * W)
    y0, y1 = int((1 - face_src[3]) * H), int((1 - face_src[1]) * H)
    face = rgb[y0:y1, x0:x1].reshape(-1, 3)
    face = face[face.sum(1) > 0.15]
    k = SKIN_MID / np.maximum(np.median(face, 0), 1e-3)
    out = img.copy()
    out[..., :3] = srgb(rgb * k[None, None, :])
    out[..., 3] = C.SKIN
    return out


def raster(tex, uv_px, tris, colour, dress):
    """Paint triangles (pixel UVs) with per-corner colour (linear) and dress into the texture."""
    H, W = tex.shape[:2]
    for t in range(len(tris)):
        a, b, c = uv_px[t]
        x0, x1 = int(max(math.floor(min(a[0], b[0], c[0])) - 1, 0)), int(min(math.ceil(max(a[0], b[0], c[0])) + 1, W - 1))
        y0, y1 = int(max(math.floor(min(a[1], b[1], c[1])) - 1, 0)), int(min(math.ceil(max(a[1], b[1], c[1])) + 1, H - 1))
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if x1 < x0 or y1 < y0 or abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        u = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / den
        v = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / den
        w = 1.0 - u - v
        inside = (u >= -0.05) & (v >= -0.05) & (w >= -0.05)
        if inside.any():
            col = u[inside, None] * colour[t, 0] + v[inside, None] * colour[t, 1] + w[inside, None] * colour[t, 2]
            tex[y0:y1 + 1, x0:x1 + 1][inside, :3] = srgb(col)
            tex[y0:y1 + 1, x0:x1 + 1][inside, 3] = dress[t]


def grow(block, painted, steps=12):
    """Carry painted texels out into the unpainted ones around them, a texel a step (filtering then mixes in no
    empty texels)."""
    out, have = block.copy(), painted.astype(np.float32)
    for _ in range(steps):
        acc = np.zeros_like(out)
        cnt = np.zeros(have.shape, np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            acc += np.roll(np.roll(out * have[..., None], dy, 0), dx, 1)
            cnt += np.roll(np.roll(have, dy, 0), dx, 1)
        new = (have == 0) & (cnt > 0)
        out[new] = acc[new] / cnt[new][:, None]
        have = np.maximum(have, new.astype(np.float32))
    return out


def save_png(tex, path):
    img = bpy.data.images.new(os.path.basename(path), tex.shape[1], tex.shape[0], alpha=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(np.ascontiguousarray(np.clip(tex[::-1], 0, 1), np.float32).ravel())
    part = path + ".%d.png" % os.getpid()
    img.filepath_raw = part
    img.file_format = "PNG"
    img.alpha_mode = "STRAIGHT"
    img.save()
    bpy.data.images.remove(img)
    os.replace(part, path)          # both states write the same texture: whole, never half


def grain(w, h, seed):
    """Wool's weave and unevenness: fine noise over a coarse one, about 1 around 1."""
    rng = np.random.default_rng(seed)
    out = np.ones((h, w), np.float32)
    for cell, amp in ((2, 0.05), (6, 0.04), (24, 0.05)):
        small = rng.random((h // cell + 2, w // cell + 2)).astype(np.float32)
        big = np.kron(small, np.ones((cell, cell), np.float32))[:h, :w]
        out += amp * (big - 0.5) * 2.0
    return out


def paint_cloth(tex, paint, dress):  # noqa: C901
    """The tunic's place: wool with the purple stripes where they lie; the wool patch; the leather patch."""
    x, y, w, h = C.LAYOUT["tunic"]
    tex[y:y + h, x:x + w, :3] = srgb(np.array(C.WOOL, np.float32) * grain(w, h, 3)[..., None])
    tex[y:y + h, x:x + w, 3] = C.GARMENT
    if paint and paint["width"]:
        # where each texel lay across the body before the cloth fell (m from the middle): the stripes are drawn by
        # that, texel by texel, so their edges are straight
        uv = np.array([[q[0], q[1], q[2]] for q in paint["tris"]], np.float32)                 # (T, 3, 2)
        across = np.array([q[3:] for q in paint["tris"]], np.float32)
        px = np.empty_like(uv)
        px[..., 0] = x + C.PAD + uv[..., 0] * (w - 2 * C.PAD)
        px[..., 1] = y + C.PAD + (1.0 - uv[..., 1]) * (h - 2 * C.PAD)
        where = np.zeros_like(tex)
        # raster writes sRGB of what it is given: give it values in 0-1 and undo that
        raster(where, px, np.arange(len(uv)), np.repeat(((across + 0.5) * 0.5)[..., None], 3, 2) ** 1.0, np.ones(len(uv), np.float32))
        got = where[y:y + h, x:x + w]
        painted = got[..., 3] > 0
        val = linear(got[..., 0]) / 0.5 - 0.5
        # each texel's share of stripe (its edge drawn with coverage: how far inside the stripe, over how much of
        # "across" one texel spans), so that the edge is straight and smooth, not a staircase of whole texels
        inside = paint["width"] - np.abs(np.abs(val) - paint["apart"])
        gy, gx = np.gradient(np.where(painted, val, 0.0))
        span = np.hypot(gx, gy)
        span = np.where(painted & (span > 0) & (span < 0.05), span, np.median(span[painted & (span > 0)]) if (painted & (span > 0)).any() else 1e-3)
        cover = np.where(painted, np.clip(inside / span + 0.5, 0.0, 1.0), 0.0).astype(np.float32)
        on = cover > 0.0
        block = tex[y:y + h, x:x + w]
        wool = linear(block[..., :3])
        purple = np.array(C.PURPLE, np.float32) * grain(w, h, 4)[..., None]
        mixed = wool * (1.0 - cover[..., None]) + purple * cover[..., None]
        block[on, :3] = srgb(mixed[on])
        block[cover >= 0.5, 3] = C.OWN
    x, y, w, h = C.LAYOUT["wool"]
    tex[y:y + h, x:x + w, :3] = srgb(np.array(C.WOOL, np.float32) * grain(w, h, 5)[..., None])
    tex[y:y + h, x:x + w, 3] = C.OUTER
    x, y, w, h = C.LAYOUT["leather"]
    tex[y:y + h, x:x + w, :3] = srgb(np.array(C.LEATHER[dress.get("shoes", "pale")], np.float32))
    tex[y:y + h, x:x + w, 3] = C.OWN


def lbs(p, idx, wts, T):
    """Points moved by the skeleton's change (T: bones x 4 x 4)."""
    hom = np.concatenate([p, np.ones((len(p), 1), np.float32)], 1)
    out = np.zeros_like(p)
    for k in range(idx.shape[1]):
        out += wts[:, k:k + 1] * np.einsum("nij,nj->ni", T[idx[:, k]], hom)[:, :3]
    return out


HEMI = None
CYCLE_FIELDS = 4       # a working loop's offset fields (UV sets 1-6; blender/sailors.py)
CYCLE_HARMONICS = 5    # and the Fourier terms of their weights over the phase (ue/scripts/sailors.py M_Sailor)
RISE_REACH = 0.12      # metres: how far round a cloth point the body's weights are taken for the rise


def directions(count=40):
    g = (1 + 5 ** 0.5) / 2
    out = []
    for i in range(count * 2):
        z = 1 - (2 * i + 1) / (count * 2)
        r = math.sqrt(max(0.0, 1 - z * z))
        out.append(Vector((r * math.cos(2 * math.pi * i / g), r * math.sin(2 * math.pi * i / g), z)))
    return out


def stone(seated, low):
    """The stone the figure sits or stands on, in its frame (x forward): seat, riser, step below, riser behind."""
    if not seated:
        return [((-1.5, -1.5, low), (1.5, -1.5, low), (1.5, 1.5, low), (-1.5, 1.5, low))]
    s = C.STEP
    return [((-0.42, -1.2, 0.0), (0.30, -1.2, 0.0), (0.30, 1.2, 0.0), (-0.42, 1.2, 0.0)),
            ((0.30, -1.2, 0.0), (0.30, 1.2, 0.0), (0.30, 1.2, -s), (0.30, -1.2, -s)),
            ((0.30, -1.2, -s), (1.4, -1.2, -s), (1.4, 1.2, -s), (0.30, 1.2, -s)),
            ((-0.42, -1.2, 0.0), (-0.42, 1.2, 0.0), (-0.42, 1.2, 0.55), (-0.42, -1.2, 0.55))]


def sky(p, n, tris, solid_tris, seated, low):
    """What part of the sky each point sees (1 open), by rays against the solid triangles and the stone."""
    verts = [Vector(v) for v in p]
    polys = [tuple(t) for t in solid_tris]
    base = len(verts)
    for quad in stone(seated, low):
        verts += [Vector(q) for q in quad]
        polys.append((base, base + 1, base + 2, base + 3))
        base += 4
    tree = BVHTree.FromPolygons(verts, polys)
    dirs = directions(24)
    out = np.zeros(len(p), np.float32)
    for i in range(len(p)):
        nv = Vector(n[i])
        start = Vector(p[i]) + nv * 0.004
        seen = total = 0.0
        for d in dirs:
            c = d.dot(nv)
            if c <= 0.05:
                continue
            total += c
            if tree.ray_cast(start, d, 0.6)[0] is None:
                seen += c
        out[i] = seen / max(total, 1e-6)
    return out


def scalp(tex, parts):
    """The skin under the hair is painted as hair (opaque, a little darker than the cards), so the scalp does not
    show through the cards as bare skin. A point is under the hair when a ray out along its normal meets the hair
    within 4 cm and it lies above the brows."""
    if "Hair" not in parts:
        return
    body, hair = parts["Body"], parts["Hair"]
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(hair, dg)
    me = body.data
    brow = max((points(parts[k])[:, 2].max() for k in ("Brows",) if k in parts), default=None)
    if brow is None:
        return
    p = points(body)
    nrm = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("normal", nrm)
    nrm = (np.array(body.matrix_world.to_3x3()) @ nrm.reshape(-1, 3).T).T
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    under = np.zeros(len(p), bool)
    for i in np.nonzero(p[:, 2] > brow + 0.03)[0]:
        if nrm[i, 2] > -0.3:
            o = Vector(p[i]) + Vector(nrm[i]) * 0.001
            under[i] = tree.ray_cast(o, Vector(nrm[i]), 0.04)[0] is not None
    uv = uv_array(body)
    tris, px = [], []
    for poly in me.polygons:
        vs = list(poly.vertices)
        if sum(under[v] for v in vs) < len(vs) - 1:
            continue
        ls = list(range(poly.loop_start, poly.loop_start + poly.loop_total))
        for k in range(1, len(ls) - 1):
            px.append([uv[ls[0]], uv[ls[k]], uv[ls[k + 1]]])
    if not px:
        return
    px = np.array(px, np.float32)
    px[..., 0] *= C.TEX_W
    px[..., 1] = (1.0 - px[..., 1]) * C.TEX_H
    col = np.full((len(px), 3, 3), 0.30, np.float32)
    raster(tex, px, np.arange(len(px)), col, np.full(len(px), C.HAIR_TOP, np.float32))
    print("scalp: %d points under the hair" % under.sum())


def export(fig, n, state, want_preview):
    entry, rig, bones = fig["entry"], fig["rig"], fig["bones"]
    parts, cloths, shoe = fig["parts"], fig["cloths"], fig["shoe"]
    scale, seated = fig["scale"], fig["seated"]
    dress = entry["dress"]
    # --- every piece in the world, with its kind
    pieces = []
    for name, o in parts.items():
        freeze(o)
        pieces.append((name, o, "hair" if name in C.HAIRLIKE else ("eye" if name == "Eyes" else "skin")))
    for name, o in cloths.items():
        freeze(o)
        pieces.append((name, o, "garment" if name == "Tunic" else "outer"))
    freeze(shoe)
    pieces.append(("Shoes", shoe, "shoes"))
    # under a veil or a hood the hair that lies wholly under the cloth goes (the cloth fell on it, so none pokes out)
    if fig["covered"] and "Hair" in parts:
        veil = [o for k, o in cloths.items() if k in ("Palla", "Hood")]
        trees = [BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()) for o in veil]
        hair = parts["Hair"]
        hp = points(hair)
        c = hp.mean(0)
        under = np.zeros(len(hp), bool)
        for i, q in enumerate(hp):
            d = Vector(q - c).normalized()
            under[i] = any(t.ray_cast(Vector(q) + d * 0.002, d, 0.06)[0] is not None for t in trees)
        bm = bmesh.new()
        bm.from_mesh(hair.data)
        bm.verts.ensure_lookup_table()
        bmesh.ops.delete(bm, geom=[f for f in bm.faces if all(under[v.index] for v in f.verts)], context="FACES_ONLY")
        alive = np.array([bool(v.link_faces) for v in bm.verts])
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bm.to_mesh(hair.data)
        bm.free()
        w = fig["weights"]["Hair"]
        fig["weights"]["Hair"] = (w[0][alive], w[1][alive])
    # --- weights: the dress takes the body's nearest point's
    body = parts["Body"]
    bp = points(body)
    bidx, bwts = fig["weights"]["Body"]
    kd = KDTree(len(bp))
    for i, q in enumerate(bp):
        kd.insert(q, i)
    kd.balance()
    W = {}
    for name, o, kind in pieces:
        w = fig["weights"].get(name)
        if w is not None and len(w[0]) == len(o.data.vertices):
            W[name] = w
        else:
            near = np.array([kd.find(v.co)[1] for v in o.data.vertices], np.int64)
            W[name] = (bidx[near], bwts[near])
    # --- the rise moves the dress as the body around it moves: each cloth point takes the mean move of the body's
    # points around it (Gaussian, within RISE_REACH or twice its distance from the body), and their mean weights
    # for its normal. Cloth clear of the body is carried, not swung: a sheet hanging from a raised arm comes down
    # with the arm and still hangs. The forearms and hands are left out unless raised over the shoulder (the seated
    # toga under the hands stays on the lap, a palla lifted by a raised arm comes down with it). With the nearest
    # point's weights a skirt bent at the knees parted into trouser legs, the seated toga lying under the hands went
    # up with the arm, and a cloak hanging from a raised arm swung down through the floor.
    WR, GR = dict(W), {}
    if fig.get("rise"):
        nb = len(bones)
        L_own = fig["L"]
        raised = [side for side in ("l", "r") if L_own["hand_" + side].z > L_own["upperarm_" + side].z]
        loose = np.array([any(k in b for k in ("lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb")) and not b.endswith(tuple("_" + x for x in raised))
                          for b in bones])
        firm = np.where(~loose[bidx[:, 0]])[0]
        dense = np.zeros((len(firm), nb), np.float32)
        for k in range(bidx.shape[1]):
            np.add.at(dense, (np.arange(len(firm)), bidx[firm, k]), bwts[firm, k])
        kf = KDTree(len(firm))
        for j, i in enumerate(firm):
            kf.insert(bp[i], j)
        kf.balance()
        for name, o, kind in pieces:
            if kind not in ("garment", "outer") or not len(o.data.vertices):
                continue
            rows, cols, vals = [], [], []
            acc = np.zeros((len(o.data.vertices), nb), np.float32)
            for v in o.data.vertices:
                reach = min(max(RISE_REACH, 2.0 * kf.find(v.co)[2]), 0.30)
                hits = kf.find_range(v.co, reach)
                j = np.array([h[1] for h in hits], np.int64)
                g = np.exp(-(np.array([h[2] for h in hits], np.float32) / (0.5 * reach)) ** 2)
                g /= g.sum()
                acc[v.index] = g @ dense[j]
                rows.append(np.full(len(j), v.index, np.int64))
                cols.append(firm[j])
                vals.append(g)
            top = np.argsort(-acc, 1)[:, :4].astype(np.int32)
            tw = np.take_along_axis(acc, top, 1)
            WR[name] = (top, tw / np.maximum(tw.sum(1, keepdims=True), 1e-8))
            GR[name] = (np.concatenate(rows), np.concatenate(cols), np.concatenate(vals).astype(np.float32), len(o.data.vertices))
        print("rise: arms raised %s; dress carried by %d body points" % (raised or "none", len(firm)))
    # --- the two offsets (world, before the frame)
    P0 = fig["P0"]
    inv = np.linalg.inv(np.stack([P0[b] for b in bones]))
    saved = {pb.name: pb.matrix_basis.copy() for pb in rig.pose.bones}
    Ts = []
    for steps in (C.CHEER if state else C.IDLE):
        C.pose(rig, steps, reset=False)
        now = C.bone_matrices(rig)
        Ts.append((np.stack([now[b] for b in bones]) @ inv).astype(np.float32))
        for pb in rig.pose.bones:
            pb.matrix_basis = saved[pb.name]
        C.update()
    # --- the frame
    L = fig["L"]
    if seated:
        origin = Vector((0.0, L["pelvis"].y + 0.03, fig["sole_z"] + C.STEP / scale))
    else:
        feet = (L["foot_l"] + L["foot_r"]) / 2
        origin = Vector((0.0, feet.y + C.STAND_FORWARD / scale - 0.02, fig["sole_z"] + C.STEP / scale))
    frame = Matrix.Diagonal((scale, scale, scale, 1.0)) @ Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Translation(-origin)
    F = np.array(frame)
    # --- the rise: the bones and the frame a quarter and half of the way to the other state (crowd_mh.rise_poses);
    # each point's move there, in this frame, and its turn half way (for the normals)
    turn = np.array(Matrix.Rotation(math.radians(90.0), 3, "Z"))
    rise = []
    # a working loop (blender/sailors.py: fig["cycle"], the bones' world matrices at each phase): its poses against this
    # one, each point's move there written below as c<k>, and after the join reduced to the four offset fields
    # (CYCLE_FIELDS) the material plays
    loop = [(np.stack([m[b] for b in bones]) @ inv).astype(np.float32) for m in fig.get("cycle") or []]
    floor_z = float(fig["sole_z"]) - 0.002        # the soles, in the world (both states' stand at the same height in the frame)
    for share, (mats, at) in sorted((fig.get("rise") or {}).items(), key=lambda kv: abs(kv[0] - (0.0 if seated or state == 0 else 1.0))):
        rise.append(((np.stack([mats[b] for b in bones]) @ inv).astype(np.float32), np.array(at, np.float32), np.array(origin, np.float32)))
    # --- per piece: offsets, UVs into the layout, attributes; then one mesh
    tex = np.zeros((C.TEX_H, C.TEX_W, 4), np.float32)
    cloth_pieces = []
    stats = {}
    for name, o, kind in pieces:
        p = points(o)
        idx, wts = W[name]
        d = [lbs(p, idx, wts, T) - p for T in Ts]
        # the rise: where a point is in the pose part of the way, in that pose's frame, against where it is in its own
        ridx, rwts = WR[name]
        if name in GR:
            rows, cols, vals, count = GR[name]
            r = []
            for T, at, own in rise:
                body_move = (lbs(bp, bidx, bwts, T) - at) - (bp - own)
                x = np.zeros((count, 3), np.float32)
                np.add.at(x, rows, vals[:, None] * body_move[cols])
                r.append(x)
        else:
            r = [(lbs(p, ridx, rwts, T) - at) - (p - own) for T, at, own in rise]
        # nothing goes under the step the feet stand on
        for x in r:
            x[:, 2] = np.maximum(p[:, 2] + x[:, 2], np.minimum(p[:, 2], floor_z)) - p[:, 2]
        # the loop moves the dress with the body under it, the forearms and hands left out: with the nearest point's
        # weights the tunic by the forearms held to the waist (haul_pull) went out with them on the reach
        lidx, lwts = idx, wts
        if loop and kind in ("garment", "outer"):
            if "loop_kd" not in fig:
                fore = np.array([any(k in b for k in ("lowerarm", "hand", "index", "middle", "ring", "pinky", "thumb")) for b in bones])
                firm_l = np.where(~fore[bidx[:, 0]])[0]
                kl = KDTree(len(firm_l))
                for j, i in enumerate(firm_l):
                    kl.insert(bp[i], j)
                kl.balance()
                fig["loop_kd"] = (kl, firm_l)
            kl, firm_l = fig["loop_kd"]
            near = firm_l[np.array([kl.find(v)[1] for v in p], np.int64)]
            lidx, lwts = bidx[near], bwts[near]
        for k, T in enumerate(loop):
            x = (lbs(p, lidx, lwts, T) - p) @ F[:3, :3].T
            a = o.data.attributes.new("c%d" % k, "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", np.ascontiguousarray(x, np.float32).ravel())
        o.data.transform(frame)
        d = [x @ F[:3, :3].T for x in d] + [x @ F[:3, :3].T for x in r]
        for k, x in enumerate(d):
            a = o.data.attributes.new("d%d" % (k + 1), "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", np.ascontiguousarray(x, np.float32).ravel())
        if rise:
            # the points' turn half way (the weighted bones' rotation), in the frame: the normals there
            T = rise[-1][0]
            R = np.einsum("nk,nkij->nij", rwts, T[ridx][:, :, :3, :3])
            R = np.einsum("ij,njk,lk->nil", turn, R, turn)
            for k in range(3):
                a = o.data.attributes.new("m%d" % k, "FLOAT_VECTOR", "POINT")
                a.data.foreach_set("vector", np.ascontiguousarray(R[:, k, :], np.float32).ravel())
        kd_ = o.data.attributes.new("kind", "INT", "POINT")
        kd_.data.foreach_set("value", np.full(len(o.data.vertices), ("skin", "eye", "hair", "garment", "outer", "shoes").index(kind), np.int32))
        stats[name] = len(o.data.polygons)
        if kind in ("garment", "outer", "shoes"):
            cloth_pieces.append((name, o, kind))
            continue
        uv = uv_array(o)
        img_path = o.get("texture", "")
        img = load_image(img_path) if img_path else None
        if name == "Body":
            me = o.data
            corner_face = np.empty(len(me.loops), np.int32)
            for poly in me.polygons:
                corner_face[poly.loop_start:poly.loop_start + poly.loop_total] = poly.index
            u0, v0, u1, v1 = C.FACE_UV
            inside = (uv[:, 0] >= u0) & (uv[:, 0] <= u1) & (uv[:, 1] >= v0) & (uv[:, 1] <= v1)
            face_of = np.ones(len(me.polygons), bool)
            np.logical_and.at(face_of, corner_face, inside)
            in_face = face_of[corner_face]
            new = np.where(in_face[:, None], region_uv(uv, C.LAYOUT["face"], C.FACE_UV), region_uv(uv, C.LAYOUT["skin"]))
            set_uv(o, new)
            toned = skin_tone(img, C.FACE_UV)
            paste(tex, C.LAYOUT["face"], toned, C.FACE_UV)
            paste(tex, C.LAYOUT["skin"], toned)
        else:
            set_uv(o, region_uv(uv, C.LAYOUT[name]))
            if kind == "hair":
                paste(tex, C.LAYOUT[name], hair_grey(img))
            else:
                e = C.iris_tone(img.copy(), n)
                e[..., 3] = C.EYE
                paste(tex, C.LAYOUT[name], e)
    scalp(tex, parts)
    # the dress: every garment brought its own layout (UV, 0-1: blender/crowd_mh.py); the tunic (or stola) goes to
    # its place with its stripes, the outer garments share a patch of plain wool, the shoes a patch of leather. The
    # painting does not depend on the pose, so the figure's two states share the texture.
    for name, o, kind in cloth_pieces:
        uv = uv_array(o)
        if kind == "shoes" or uv is None:
            x, y, w, h = C.LAYOUT["leather"]
            new = np.tile(((x + w / 2) / C.TEX_W, 1.0 - (y + h / 2) / C.TEX_H), (len(o.data.loops), 1))
        else:
            new = region_uv(np.clip(uv, 0.0, 1.0), C.LAYOUT["tunic" if name == "Tunic" else "wool"])
        set_uv(o, new)
    paint_cloth(tex, fig["paint"], dress)
    # --- one mesh
    bpy.ops.object.select_all(action="DESELECT")
    objs = [o for _, o, _ in pieces]
    for o in objs:
        o.select_set(True)
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        o.vertex_groups.clear()
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = "Fig%02d_%d" % (n, state)
    o.data.materials.clear()
    me = o.data
    nv = len(me.vertices)
    p = points(o)
    def vectors(name):
        a = np.empty(nv * 3, np.float32)
        me.attributes[name].data.foreach_get("vector", a)
        return a.reshape(-1, 3)
    d1, d2 = vectors("d1"), vectors("d2")
    rising = "d4" in me.attributes
    dq, dm = (vectors("d3"), vectors("d4")) if rising else (None, None)
    kind = np.empty(nv, np.int32)
    me.attributes["kind"].data.foreach_get("value", kind)
    tris, loops = C.triangles(o)
    # smooth the dress's offsets over its own surface, so that cloth bound to different limbs does not tear
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    clothy = kind >= 3
    e = edges[clothy[edges[:, 0]] & clothy[edges[:, 1]]]
    deg = np.bincount(e.ravel(), minlength=nv).astype(np.float32)[:, None]
    looped = "c0" in me.attributes
    loop_d = [vectors("c%d" % k) for k in range(len(fig.get("cycle") or []))] if looped else []
    for dd in (d1, d2) + ((dq, dm) if rising else ()) + tuple(loop_d):
        for _ in range(10):
            acc = np.zeros_like(dd)
            np.add.at(acc, e[:, 0], dd[e[:, 1]])
            np.add.at(acc, e[:, 1], dd[e[:, 0]])
            sm = 0.5 * dd + 0.5 * acc / np.maximum(deg, 1.0)
            dd[clothy & (deg[:, 0] > 0)] = sm[clothy & (deg[:, 0] > 0)]
    # normals: hair-like cards lean towards the direction out from the head (they light as a mass, not as sheets)
    normals = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    hairy = kind == 2
    if hairy.any():
        centre = (p[hairy].min(0) + p[hairy].max(0)) / 2
        centre[2] -= 0.03
        radial = p[hairy] - centre
        radial /= np.maximum(np.linalg.norm(radial, axis=1, keepdims=True), 1e-6)
        own = normals[hairy] * np.sign((normals[hairy] * radial).sum(1, keepdims=True) + 1e-6)
        mix = 0.7 * radial + 0.3 * own
        normals[hairy] = mix / np.maximum(np.linalg.norm(mix, axis=1, keepdims=True), 1e-6)
        me.normals_split_custom_set_from_vertices([tuple(v) for v in normals])
    # shade
    solid = tris[kind[tris].min(1) != 2]
    ao = sky(p, normals, tris, solid, seated, float(p[:, 2].min()))
    col = me.color_attributes.new("Shade", "BYTE_COLOR", "POINT")
    col.data.foreach_set("color", np.stack([ao, ao, ao, np.ones(nv, np.float32)], 1).ravel())
    # offsets into UV sets 1-3 (Unreal turns v over on import: 1 - v stored)
    vert = np.empty(len(me.loops), np.int32)
    me.loops.foreach_get("vertex_index", vert)
    sets = [(d1[:, 0], d1[:, 1]), (d1[:, 2], d2[:, 0]), (d2[:, 1], d2[:, 2])]
    if looped:
        # the working loop (blender/sailors.py; ue/scripts/sailors.py M_Sailor): its frames' moves reduced to
        # CYCLE_FIELDS offset fields (a singular value decomposition: the fields that carry most of the moves), each
        # field's weight over the phase as a Fourier series of CYCLE_HARMONICS; the fields go into UV sets 1-6 in
        # place of the audience's sway (the sailors do not sway)
        X = np.stack([x.ravel() for x in loop_d]).astype(np.float64)
        U, S, Vt = np.linalg.svd(X, full_matrices=False)
        K = CYCLE_FIELDS
        fields = [(Vt[k] * S[k]).reshape(-1, 3).astype(np.float32) for k in range(K)]
        weights = U[:, :K]
        nfr = len(loop_d)
        w = 2.0 * np.pi * np.arange(nfr) / nfr
        coef = [weights.mean(0)]
        for h in range(1, CYCLE_HARMONICS + 1):
            coef += [2.0 / nfr * (weights * np.cos(h * w)[:, None]).sum(0), 2.0 / nfr * (weights * np.sin(h * w)[:, None]).sum(0)]
        coef = np.array(coef)
        back = np.tile(coef[0], (nfr, 1))
        for h in range(1, CYCLE_HARMONICS + 1):
            back += np.cos(h * w)[:, None] * coef[2 * h - 1] + np.sin(h * w)[:, None] * coef[2 * h]
        rebuilt = back @ np.stack([f.ravel() for f in fields])
        err = np.linalg.norm((rebuilt - X).reshape(nfr, -1, 3), axis=2)
        err_fields = np.linalg.norm((weights @ np.stack([f.ravel() for f in fields]) - X).reshape(nfr, -1, 3), axis=2)
        print("loop: the fields alone %.4f m at most, %.5f mean" % (err_fields.max(), err_fields.mean()))
        move = np.linalg.norm(X.reshape(nfr, -1, 3), axis=2)
        fig["cycle_fit"] = dict(coef=coef, error=dict(move_max=round(float(move.max()), 4), error_max=round(float(err.max()), 4),
                                                      error_p99=round(float(np.percentile(err, 99)), 4), error_mean=round(float(err.mean()), 5),
                                                      energy=round(float((S[:K] ** 2).sum() / (S ** 2).sum()), 5)))
        print("loop: %d frames, %d fields (%.4f of the energy): move up to %.3f m, error %.4f m at most, %.4f p99, %.5f mean" % (
            nfr, K, fig["cycle_fit"]["error"]["energy"], move.max(), err.max(), np.percentile(err, 99), err.mean()))
        a = np.concatenate(fields, 1)
        sets = [(a[:, k], a[:, k + 1]) for k in range(0, K * 3, 2)]
        if rising:
            raise RuntimeError("a figure with both a working loop and a rise: they share the UV sets")
    if rising:
        # the rise into UV sets 4-7: the move a quarter (q) and half (m) of the way to the other state, and the corners'
        # normals half way, octahedral (ue/scripts/crowd_look.py: RISE_HLSL)
        sets += [(dq[:, 0], dq[:, 1]), (dq[:, 2], dm[:, 0]), (dm[:, 1], dm[:, 2])]
        R = np.stack([vectors("m%d" % k) for k in range(3)], 1)
        rn = np.einsum("nij,nj->ni", R, normals)
        cn = np.empty(len(me.loops) * 3, np.float32)
        me.corner_normals.foreach_get("vector", cn)
        nm = np.einsum("nij,nj->ni", R[vert], cn.reshape(-1, 3))
        nm /= np.maximum(np.abs(nm).sum(1, keepdims=True), 1e-8)
        fold = (1.0 - np.abs(nm[:, ::-1][:, 1:])) * np.where(nm[:, :2] >= 0.0, 1.0, -1.0)
        oct_ = np.where(nm[:, 2:3] >= 0.0, nm[:, :2], fold)
        sets_loop = (oct_[:, 0], oct_[:, 1])
    for k, (a, b) in enumerate(sets):
        me.uv_layers.new(name="Move%d" % (k + 1)).data.foreach_set("uv", np.stack((a[vert], 1.0 - b[vert]), 1).astype(np.float32).ravel())
    if rising:
        me.uv_layers.new(name="Move7").data.foreach_set("uv", np.stack((sets_loop[0], 1.0 - sets_loop[1]), 1).astype(np.float32).ravel())
    for a in ("d1", "d2", "d3", "d4", "m0", "m1", "m2", "kind", "stripe") + tuple("c%d" % k for k in range(len(loop_d))):
        if a in me.attributes:
            me.attributes.remove(me.attributes[a])
    uv = np.empty(len(me.loops) * 2, np.float32)
    me.uv_layers["UVMap"].data.foreach_get("uv", uv)
    me.uv_layers.active = me.uv_layers["UVMap"]
    me.uv_layers["UVMap"].active_render = True
    for d in ("fig", "near", "preview"):
        os.makedirs(os.path.join(C.OUT, d), exist_ok=True)
    # the texture (the same for both states)
    tex_name = "Fig%02d_C" % n
    tex_path = os.path.join(C.OUT, "near", tex_name + ".png")
    # the first state's makes it: the hair under a veil or hood, and so the scalp painted as hair, can differ between
    # the two, and the one finished last used to win (the standing state's then went on the seated mesh, too)
    if state == 0 or not os.path.exists(tex_path):
        save_png(tex, tex_path)
    # the rise for the cards' in-between pictures (tools/crowd_atlas_mh.py --rise): each point's move a quarter (rq)
    # and half (rm) of the way to the other state, and its normal half way (rn), in the figure's frame
    more = {}
    if rising:
        more = dict(rq=dq, rm=dm, rn=rn / np.maximum(np.linalg.norm(rn, axis=1, keepdims=True), 1e-8))
    np.savez_compressed(os.path.join(C.OUT, "fig", "v%02d_%d.npz" % (n, state)), p=p, n=normals, tris=tris, uv=uv.reshape(-1, 2)[loops], ao=ao,
                        d1=d1, d2=d2, kind=kind, stands=np.array(0 if seated else 1), cls=np.array(entry["cls"]), texture=np.array(tex_name), **more)
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath=os.path.join(C.OUT, "near", "Fig%02d_%d.fbx" % (n, state)), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE", colors_type="LINEAR", use_custom_props=False)
    print("figure %02d state %d (%s): %d points, %d triangles (%s), z %.2f..%.2f, forward %.2f..%.2f, shade %.2f, offsets %.3f %.3f m" % (
        n, state, entry["cls"], nv, len(tris), ", ".join("%s %d" % kv for kv in stats.items()), p[:, 2].min(), p[:, 2].max(), p[:, 0].min(), p[:, 0].max(),
        ao.mean(), np.abs(d1).max(), np.abs(d2).max()))
    if rising:
        print("figure %02d state %d rise: half way %.3f m at most, %.3f mean; head top %.3f m above the seat there" % (
            n, state, np.linalg.norm(dm, axis=1).max(), np.linalg.norm(dm, axis=1).mean(), float((p + dm)[:, 2].max())))
    if want_preview:
        preview(o, n, state, tex_path)


def points(o):
    return C.points(o)


def preview(o, n, state, tex_path):
    scene = bpy.context.scene
    img = bpy.data.images.load(tex_path)
    img.alpha_mode = "CHANNEL_PACKED"
    m = bpy.data.materials.new("prev")
    m.use_nodes = True
    nt = m.node_tree
    bsdf = next(x for x in nt.nodes if x.type == "BSDF_PRINCIPLED")
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = img
    t.interpolation = "Closest"
    ao = nt.nodes.new("ShaderNodeVertexColor")
    ao.layer_name = "Shade"
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 1.0
    ins = [x for x in mul.inputs if x.type == "RGBA"]
    nt.links.new(t.outputs["Color"], ins[0])
    shade = nt.nodes.new("ShaderNodeMath")
    shade.operation = "MULTIPLY_ADD"
    nt.links.new(ao.outputs["Color"], shade.inputs[0])
    shade.inputs[1].default_value = 0.58
    shade.inputs[2].default_value = 0.42
    nt.links.new(shade.outputs[0], ins[1])
    nt.links.new(next(x for x in mul.outputs if x.type == "RGBA"), bsdf.inputs["Base Color"])
    cover = nt.nodes.new("ShaderNodeMath")
    cover.operation = "LESS_THAN"
    nt.links.new(t.outputs["Alpha"], cover.inputs[0])
    cover.inputs[1].default_value = C.HAIR_TOP + 0.01
    sub = nt.nodes.new("ShaderNodeMath")
    sub.operation = "GREATER_THAN"
    nt.links.new(t.outputs["Alpha"], sub.inputs[0])
    sub.inputs[1].default_value = C.HAIR_TOP * 0.5
    keep = nt.nodes.new("ShaderNodeMath")
    keep.operation = "SUBTRACT"
    one = nt.nodes.new("ShaderNodeMath")
    one.operation = "SUBTRACT"
    one.inputs[0].default_value = 1.0
    nt.links.new(cover.outputs[0], one.inputs[1])
    mx = nt.nodes.new("ShaderNodeMath")
    mx.operation = "MAXIMUM"
    nt.links.new(one.outputs[0], mx.inputs[0])
    nt.links.new(sub.outputs[0], mx.inputs[1])
    nt.links.new(mx.outputs[0], bsdf.inputs["Alpha"])
    bsdf.inputs["Roughness"].default_value = 0.7
    o.data.materials.append(m)
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.device = "GPU"
    r = scene.render
    r.resolution_x, r.resolution_y = 440, 660
    scene.view_settings.view_transform = "Standard"
    scene.world = bpy.data.worlds.new("w")
    scene.world.use_nodes = True
    bg = next(x for x in scene.world.node_tree.nodes if x.type == "BACKGROUND")
    bg.inputs["Color"].default_value = (0.45, 0.45, 0.48, 1.0)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(45), 0, math.radians(-60))
    sun.data.energy = 3.0
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.type, cam.data.ortho_scale = "ORTHO", 2.15
    centre = Vector((0.25, 0.0, 0.45))
    for i, a in enumerate((0, 50, 180, 270)):
        d = Vector((math.cos(math.radians(a)), -math.sin(math.radians(a)), 0.15)).normalized()
        cam.location = centre + d * 6.0
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        r.filepath = os.path.join(C.OUT, "preview", "v%02d_%d_%d.png" % (n, state, i))
        bpy.ops.render.render(write_still=True)
    if os.environ.get("CROWD_SAVE"):
        bpy.ops.wm.save_as_mainfile(filepath=os.environ["CROWD_SAVE"])

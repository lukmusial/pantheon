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
        on = painted & (np.abs(np.abs(val) - paint["apart"]) < paint["width"])
        block = tex[y:y + h, x:x + w]
        block[on, :3] = srgb(np.array(C.PURPLE, np.float32) * grain(w, h, 4)[on][:, None])
        block[on, 3] = C.OWN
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
    # --- per piece: offsets, UVs into the layout, attributes; then one mesh
    tex = np.zeros((C.TEX_H, C.TEX_W, 4), np.float32)
    cloth_pieces = []
    stats = {}
    for name, o, kind in pieces:
        p = points(o)
        idx, wts = W[name]
        d = [lbs(p, idx, wts, T) - p for T in Ts]
        o.data.transform(frame)
        d = [x @ F[:3, :3].T for x in d]
        for k, x in enumerate(d):
            a = o.data.attributes.new("d%d" % (k + 1), "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", np.ascontiguousarray(x, np.float32).ravel())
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
                e = img.copy()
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
    d1, d2 = np.empty(nv * 3, np.float32), np.empty(nv * 3, np.float32)
    me.attributes["d1"].data.foreach_get("vector", d1)
    me.attributes["d2"].data.foreach_get("vector", d2)
    d1, d2 = d1.reshape(-1, 3), d2.reshape(-1, 3)
    kind = np.empty(nv, np.int32)
    me.attributes["kind"].data.foreach_get("value", kind)
    tris, loops = C.triangles(o)
    # smooth the dress's offsets over its own surface, so that cloth bound to different limbs does not tear
    edges = np.concatenate([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    clothy = kind >= 3
    e = edges[clothy[edges[:, 0]] & clothy[edges[:, 1]]]
    deg = np.bincount(e.ravel(), minlength=nv).astype(np.float32)[:, None]
    for dd in (d1, d2):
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
    for k, (a, b) in enumerate(((d1[:, 0], d1[:, 1]), (d1[:, 2], d2[:, 0]), (d2[:, 1], d2[:, 2]))):
        me.uv_layers.new(name="Move%d" % (k + 1)).data.foreach_set("uv", np.stack((a[vert], 1.0 - b[vert]), 1).astype(np.float32).ravel())
    for a in ("d1", "d2", "kind", "stripe"):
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
    save_png(tex, tex_path)
    np.savez_compressed(os.path.join(C.OUT, "fig", "v%02d_%d.npz" % (n, state)), p=p, n=normals, tris=tris, uv=uv.reshape(-1, 2)[loops], ao=ao,
                        d1=d1, d2=d2, kind=kind, stands=np.array(0 if seated else 1), cls=np.array(entry["cls"]), texture=np.array(tex_name))
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.export_scene.fbx(filepath=os.path.join(C.OUT, "near", "Fig%02d_%d.fbx" % (n, state)), use_selection=True, apply_scale_options="FBX_SCALE_UNITS",
                             add_leaf_bones=False, bake_anim=False, mesh_smooth_type="FACE", colors_type="LINEAR", use_custom_props=False)
    print("figure %02d state %d (%s): %d points, %d triangles (%s), z %.2f..%.2f, forward %.2f..%.2f, shade %.2f, offsets %.3f %.3f m" % (
        n, state, entry["cls"], nv, len(tris), ", ".join("%s %d" % kv for kv in stats.items()), p[:, 2].min(), p[:, 2].max(), p[:, 0].min(), p[:, 0].max(),
        ao.mean(), np.abs(d1).max(), np.abs(d2).max()))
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

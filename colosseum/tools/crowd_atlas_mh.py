"""The audience's atlases from the MakeHuman figures blender/crowd_mh.py writes (assets/crowd/full/fig/v<NN>_<s>.npz;
state s = 0 at rest, 1 cheering; each figure's texture near/Fig<NN>_C.png). Replaces tools/crowd_atlas_real.py, which
did the same for blender/crowd_real.py's figures and also made the near figures' textures (now Blender's).

A card shows its figure as a picture taken from the side the camera is on: 12 directions round the figure (30
degrees apart, from the front towards its right) at 3 heights (the camera 28 degrees below, level, 30 above),
36 views. A picture is taken by throwing points spread over the figure's triangles onto the picture's plane and
keeping the nearest in every pixel (three times finer than the cell, then averaged). Every point takes its colour
and what it is from the figure's texture, as the near figure does; points of hair cards fall where the card's
texture has hair, so the hair keeps its locks and gaps. Seated figures have cells of 112 x 176 px for 1.0 x 1.6 m,
standing ones 136 x 216 px for 1.25 x 2.0 m (9 mm a pixel); the roof's figures stand in both states.

    atlas_n.png   red, green: the surface's direction across and up the picture; blue: how far the surface lies
                  behind the card's plane; alpha: cover
    atlas_c.png   colour (sRGB), darkened by what part of the sky each point sees (blender/crowd_mh_out.py works
                  that out, with the stone the figure sits on); alpha: what the pixel is (0 hair, 0.2 skin, 0.4 a
                  thing of its own colour: shoes, stripes, eyes; 0.7 the garment, 1 the outer garment)
    atlas_m.png   half size: how the picture moves under the figure's two offsets (red, green the first, blue,
                  alpha the second), in cells, 0.5 = still, scale MOVE
    atlas.json    the layout, for ue/scripts/crowd_look.py; figures.txt: each variant's number and class, for
                  the crowd (AColosseumCrowd)
    sheet_<n>.jpg every figure from four sides, to look at

    tools/polychromy_venv/bin/python tools/crowd_atlas_mh.py
"""
import glob
import json
import math
import os
import sys

import numpy as np
import torch
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FULL = os.path.join(ROOT, "assets", "crowd", "full")
AZ, ELEVATIONS = 12, (-28.0, 0.0, 30.0)
VIEWS = AZ * len(ELEVATIONS)
SUPER = 3
# frame: cell in px, size in m, centre (forward, up) from the seat, the card's plane this far before the centre
FRAMES = {0: dict(cell=(112, 176), size=(1.0, 1.6), centre=(0.26, 0.27), reach=1.0),
          1: dict(cell=(136, 216), size=(1.25, 2.0), centre=(0.30, 0.50), reach=1.25)}
# the rise's in-between poses (rise, below), a frame each, 86 px a metre (all three fit one atlas): wide and high
# enough for 99 % of the views (a quarter of the way up as the seated figure, half and three quarters wider, with
# their leaning forward and arms; within RISE_QUAD, the card that holds them)
RISE_FRAMES = (dict(cell=(90, 139), size=(1.05, 1.62), centre=(0.30, 0.20), reach=1.25),
               dict(cell=(120, 150), size=(1.40, 1.74), centre=(0.30, 0.26), reach=1.25),
               dict(cell=(120, 174), size=(1.40, 2.02), centre=(0.30, 0.44), reach=1.25))
RISE_QUAD = dict(size=(1.40, 2.11), centre=(0.30, 0.445))
ATLAS = (8192, 8192)
MOVE = 0.20               # an offset of this many cells is the most the atlas holds
SHADE = (0.42, 0.58)      # colour = own colour x (SHADE[0] + SHADE[1] x the sky seen)
CLASSES = ("senator", "eques", "togate", "tunic", "cloak", "woman", "roof")
torch.set_grad_enabled(False)


DRESS = {"hair": 0.0, "skin": 0.2, "own": 0.4, "garment": 0.7, "outer": 1.0}
HAIR_TOP = 0.15           # in the figures' textures: hair cards hold their cover below this (blender/crowd_mh.py)


def linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def what(alpha):
    """The figures' texture alpha as DRESS: hair cover below HAIR_TOP, 0.2 skin, 0.3 eyes, 0.4 own colour, 0.7, 1."""
    return np.select([alpha < HAIR_TOP + 0.02, alpha < 0.25, alpha < 0.55, alpha < 0.85], [DRESS["hair"], DRESS["skin"], DRESS["own"], DRESS["garment"]],
                     DRESS["outer"]).astype(np.float32)


def basis(view):
    """The picture's axes in the figure's frame (x forward, y left, z up): across, up, and towards the camera."""
    a = 2 * math.pi * (view % AZ) / AZ
    e = math.radians(ELEVATIONS[view // AZ])
    out = np.array((math.cos(e) * math.cos(a), -math.cos(e) * math.sin(a), math.sin(e)))
    right = np.array((math.sin(a), math.cos(a), 0.0))
    return right, np.cross(out, right), out


def dense(fig, tex, per=7):
    """Points over the figure's triangles, close enough for the finer picture, with everything the corners carry,
    and colour and dress from the texture. A point of a hair card is kept as often as the texture's cover there."""
    rng = np.random.default_rng(1)
    # as many points on a triangle as its area asks for (one per 2.2 mm square, at least `per`), so that large
    # triangles (the cloth's) leave no holes for what lies under them to show through
    tris = fig["tris"]
    q = fig["p"][tris]
    area = 0.5 * np.linalg.norm(np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]), axis=1)
    count = np.clip(np.ceil(area / 5e-6), per, 1000).astype(np.int64)
    of = np.repeat(np.arange(len(tris)), count)
    w = rng.dirichlet((1.0, 1.0, 1.0), len(of)).astype(np.float32)                  # (S, 3)
    out = {}
    for k in ("p", "n", "d1", "d2", "ao"):
        v = fig[k] if fig[k].ndim == 2 else fig[k][:, None]
        out[k] = (v[tris[of]] * w[:, :, None]).sum(1)
    uv = (fig["uv"][of] * w[:, :, None]).sum(1)                                      # uv: (T, 3, 2)
    H, W = tex.shape[:2]
    x = np.clip((uv[:, 0] * W).astype(np.int64), 0, W - 1)
    y = np.clip(((1.0 - uv[:, 1]) * H).astype(np.int64), 0, H - 1)
    texel = tex[y, x]
    alpha = texel[:, 3]
    out["colour"] = linear(texel[:, :3]).astype(np.float32)
    out["dress"] = what(alpha)[:, None]
    hair = alpha < HAIR_TOP + 0.02
    keep = ~hair | (np.clip(alpha / HAIR_TOP, 0.0, 1.0) > rng.random(len(alpha)))
    out = {k: v[keep] for k, v in out.items()}
    out["n"] /= np.maximum(np.linalg.norm(out["n"], axis=1, keepdims=True), 1e-6)
    return {k: torch.from_numpy(np.ascontiguousarray(v, np.float32)) for k, v in out.items()}


def picture(pts, view, frame):
    """One view of a figure at the cell's size: cover, and (direction x y, depth, colour, dress, the two moves)."""
    cw, ch = frame["cell"]
    W, H = cw * SUPER, ch * SUPER
    right, up, out = (torch.tensor(v, dtype=torch.float32) for v in basis(view))
    rel = pts["p"] - torch.tensor((frame["centre"][0], 0.0, frame["centre"][1]))
    x = ((rel @ right) / frame["size"][0] + 0.5) * W
    y = (0.5 - (rel @ up) / frame["size"][1]) * H
    depth = (frame["reach"] - rel @ out) / (2 * frame["reach"])
    ok = (x >= 0) & (x < W) & (y >= 0) & (y < H) & ((pts["n"] @ out) > -0.25)
    pix = (y.long() * W + x.long())[ok]
    depth = depth[ok]
    zbuf = torch.full((W * H,), 9.0).scatter_reduce(0, pix, depth, reduce="amin")
    front = depth <= zbuf[pix] + 0.006 / (2 * frame["reach"])
    pix = pix[front]
    sel = {k: v[ok][front] for k, v in pts.items()}
    data = torch.cat([torch.ones(len(pix), 1), (sel["n"] @ right)[:, None], (sel["n"] @ up)[:, None], depth[front][:, None],
                      sel["colour"] * (SHADE[0] + SHADE[1] * sel["ao"]), sel["dress"],
                      (sel["d1"] @ right)[:, None] / frame["size"][0], -(sel["d1"] @ up)[:, None] / frame["size"][1],
                      (sel["d2"] @ right)[:, None] / frame["size"][0], -(sel["d2"] @ up)[:, None] / frame["size"][1]], 1)
    acc = torch.zeros(W * H, data.shape[1]).index_add_(0, pix, data)
    acc = acc.view(H, W, -1).permute(2, 0, 1)[None]
    # pixels the points missed inside the figure take their neighbours' mean
    near = torch.nn.functional.avg_pool2d(acc, 3, 1, 1) * 9.0
    acc = torch.where((acc[:, :1] == 0) & (near[:, :1] >= 4), near, acc)
    there = (acc[:, :1] > 0).float()
    img = torch.cat([there, acc[:, 1:] / acc[:, :1].clamp(min=1e-6) * there], 1)
    small = torch.nn.functional.avg_pool2d(img, SUPER)
    cover = small[:, :1]
    rest = small[:, 1:] / cover.clamp(min=1e-6)
    # carry the edge's values out over the empty part, so that filtering does not mix in nothing
    filled = (cover > 0).float()
    for _ in range(8):
        spread = torch.nn.functional.avg_pool2d(rest * filled, 3, 1, 1) / torch.nn.functional.avg_pool2d(filled, 3, 1, 1).clamp(min=1e-6)
        rest = torch.where(filled > 0, rest, spread)
        filled = torch.nn.functional.max_pool2d(filled, 3, 1, 1)
    return cover[0, 0].numpy(), rest[0].permute(1, 2, 0).numpy()


def srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def main():
    figs = {}
    for f in sorted(glob.glob(os.path.join(FULL, "fig", "v*_*.npz"))):
        v, s = (int(k) for k in os.path.basename(f)[1:-4].split("_"))
        figs[(v, s)] = f
    variants = sorted({v for v, _ in figs if (v, 0) in figs and (v, 1) in figs})
    cls = {v: str(np.load(figs[(v, 0)])["cls"]) for v in variants}
    roof = [v for v in variants if int(np.load(figs[(v, 0)])["stands"])]
    assert roof == variants[len(variants) - len(roof):], "the roof's variants must come last"
    # the layout: the seated figures' block above, the standing ones' below (all cheering states, then the roof's rest)
    blocks = {0: [(v, 0) for v in variants if v not in roof], 1: [(v, 1) for v in variants] + [(v, 0) for v in roof]}
    cols = {t: ATLAS[0] // FRAMES[t]["cell"][0] for t in (0, 1)}
    rows = {t: (len(blocks[t]) * VIEWS + cols[t] - 1) // cols[t] for t in (0, 1)}
    top = {0: 0, 1: rows[0] * FRAMES[0]["cell"][1]}
    assert top[1] + rows[1] * FRAMES[1]["cell"][1] <= ATLAS[1], "the atlas is full"
    an = np.zeros((ATLAS[1], ATLAS[0], 4), np.float32)
    ac = np.zeros((ATLAS[1], ATLAS[0], 4), np.float32)
    am = np.full((ATLAS[1], ATLAS[0], 4), 0.5, np.float32)
    looks, worst = {}, 0.0
    for t in (0, 1):
        frame = FRAMES[t]
        cw, ch = frame["cell"]
        for slot, key in enumerate(blocks[t]):
            raw = np.load(figs[key])
            fig = {k: raw[k] for k in raw.files}
            tex = np.asarray(Image.open(os.path.join(FULL, "near", str(fig["texture"]) + ".png")).convert("RGBA"), np.float32) / 255.0
            pts = dense(fig, tex)
            for view in range(VIEWS):
                cover, rest = picture(pts, view, frame)
                i = slot * VIEWS + view
                x0, y0 = (i % cols[t]) * cw, top[t] + (i // cols[t]) * ch
                an[y0:y0 + ch, x0:x0 + cw, 0:2] = rest[..., 0:2] * 0.5 + 0.5
                an[y0:y0 + ch, x0:x0 + cw, 2] = rest[..., 2]
                an[y0:y0 + ch, x0:x0 + cw, 3] = cover
                ac[y0:y0 + ch, x0:x0 + cw, :3] = srgb(rest[..., 3:6])
                ac[y0:y0 + ch, x0:x0 + cw, 3] = rest[..., 6]
                worst = max(worst, float(np.abs(rest[..., 7:11] * (cover[..., None] > 0)).max()))
                am[y0:y0 + ch, x0:x0 + cw] = np.clip(rest[..., 7:11] / MOVE * 0.5 + 0.5, 0, 1)
                if view // AZ == 1 and view % 3 == 0:
                    looks.setdefault(key, []).append((cover, rest))
            print("figure %02d state %d: %d points, sky %.2f" % (key[0], key[1], len(pts["p"]), fig["ao"].mean()), flush=True)
    Image.fromarray((np.clip(an, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(FULL, "atlas_n.png"))
    Image.fromarray((np.clip(ac, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(FULL, "atlas_c.png"))
    Image.fromarray((np.clip(am, 0, 1) * 255 + 0.5).astype(np.uint8)).resize((ATLAS[0] // 2, ATLAS[1] // 2), Image.BOX).save(os.path.join(FULL, "atlas_m.png"))
    layout = dict(atlas=ATLAS, views=VIEWS, az=AZ, elevations=ELEVATIONS, variants=len(variants), roof=len(roof), move=MOVE,
                  frames={str(t): dict(FRAMES[t], cols=cols[t], top=top[t]) for t in (0, 1)})
    json.dump(layout, open(os.path.join(FULL, "atlas.json"), "w"), indent=1)
    open(os.path.join(FULL, "figures.txt"), "w").write("".join("%d %d\n" % (v, CLASSES.index(cls[v])) for v in variants))
    print("atlases %d x %d: %d variants (%d of the roof), largest move %.3f of a cell (the atlas holds %.2f)" % (ATLAS[0], ATLAS[1], len(variants), len(roof), worst, MOVE))
    # sheets to look at: every figure's level views from four sides, lit from the upper left, on stone
    stone = np.array((0.50, 0.47, 0.42), np.float32)
    keys = sorted(looks)
    for part in range(0, len(keys), 12):
        tiles = []
        for key in keys[part:part + 12]:
            row = []
            for cover, rest in looks[key]:
                nx, ny = rest[..., 0], rest[..., 1]
                nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
                lit = rest[..., 3:6] * (0.35 + 0.85 * np.clip(-0.45 * nx + 0.6 * ny + 0.66 * nz, 0, 1))[..., None]
                img = srgb(lit * cover[..., None] + stone * (1 - cover[..., None]))
                row.append(np.asarray(Image.fromarray((img * 255).astype(np.uint8)).resize((204, 324), Image.LANCZOS)))
            tiles.append(np.concatenate(row, 1))
        if len(tiles) % 2:
            tiles.append(np.zeros_like(tiles[0]))
        Image.fromarray(np.concatenate([np.concatenate(tiles[i:i + 2], 1) for i in range(0, len(tiles), 2)], 0)).save(
            os.path.join(FULL, "sheet_%d.jpg" % (part // 12)), quality=88)


# The cards' in-between pictures for a seat rising or sitting down (ue/scripts/crowd_look.py: the card shows the
# nearest of five poses as its seat rises: seated, these three, standing). Each is the near figure's pose at a
# quarter, half and three quarters of the rise (blender/crowd_mh_out.py stores each point's move a quarter and half
# of the way to the other state, rq and rm, and its normal half way, rn; the near material plays them on a curve:
# RISE_HLSL), the first two from the seated figure, the last from the standing one. Without their two offsets: the
# near figure's sway fades out on the way. One atlas of their own, every seated variant's 36 views of each pose:
# atlas_r_n.png, atlas_r_c.png as atlas_n and atlas_c, and their layout in atlas.json ("rise").
RISE_AT = (0.25, 0.5, 0.75)


def rise_pose(fig, at):
    """The figure's points and normals at this share of its rise, as the near material has them (RISE_HLSL)."""
    rp = at * at * (3.0 - 2.0 * at)
    s = 2.0 * rp if at <= 0.5 else 2.0 - 2.0 * rp
    s = min(max(s, 0.0), 1.0)
    rq, rm = fig["rq"], fig["rm"]
    p = fig["p"] + s * (4.0 * rq - rm) + s * s * (2.0 * rm - 4.0 * rq)
    n = fig["n"] * (1.0 - s) + fig["rn"] * s
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    out = dict(fig, p=p.astype(np.float32), n=n.astype(np.float32))
    out["d1"] = np.zeros_like(fig["d1"])
    out["d2"] = np.zeros_like(fig["d2"])
    return out


def rise():
    lay = json.load(open(os.path.join(FULL, "atlas.json")))
    variants = [int(l.split()[0]) for l in open(os.path.join(FULL, "figures.txt"))]
    seated = variants[:lay["variants"] - lay["roof"]]
    # where each seated variant's eyes are (up from the seat, forward) seated, in the three poses and standing: the card
    # moves its picture between them as the seat rises (ue/scripts/crowd_look.py: WARP_HLSL)
    eyes = []
    for v in seated:
        row = []
        for at, st in ((None, 0),) + tuple((a, 0 if a <= 0.5 else 1) for a in RISE_AT) + ((None, 1),):
            raw = np.load(os.path.join(FULL, "fig", "v%02d_%d.npz" % (v, st)))
            fig = {k: raw[k] for k in raw.files}
            p = (rise_pose(fig, at) if at is not None else fig)["p"][fig["kind"] == 1]
            row.append((round(float(p[:, 2].mean()), 4), round(float(p[:, 0].mean()), 4)))
        eyes.append(row)
    poses = []
    for at in RISE_AT:
        for v in seated:
            raw = np.load(os.path.join(FULL, "fig", "v%02d_%d.npz" % (v, 0 if at <= 0.5 else 1)))
            fig = {k: raw[k] for k in raw.files}
            assert "rm" in fig, "the figures carry no rise (blender/crowd_mh_out.py): make them again"
            poses.append(((at, v), rise_pose(fig, at)))
    # the frames, one block of rows each
    frames, top = [], 0
    for f in RISE_FRAMES:
        cols = ATLAS[0] // f["cell"][0]
        frames.append(dict(f, cols=cols, top=top))
        top += (len(seated) * VIEWS + cols - 1) // cols * f["cell"][1]
    assert top <= ATLAS[1], "the rise atlas is full (%d rows of %d)" % (top, ATLAS[1])
    an = np.zeros((ATLAS[1], ATLAS[0], 4), np.float32)
    ac = np.zeros((ATLAS[1], ATLAS[0], 4), np.float32)
    cut = 0
    for n, ((at, v), fig) in enumerate(poses):
        frame = frames[n // len(seated)]
        slot, cols, (cw, ch) = n % len(seated), frame["cols"], frame["cell"]
        tex = np.asarray(Image.open(os.path.join(FULL, "near", str(fig["texture"]) + ".png")).convert("RGBA"), np.float32) / 255.0
        pts = dense(fig, tex)
        for view in range(VIEWS):
            cover, rest = picture(pts, view, frame)
            cut += int(max(cover[0].max(), cover[-1].max(), cover[:, 0].max(), cover[:, -1].max()) > 0.5)
            i = slot * VIEWS + view
            x0, y0 = (i % cols) * cw, frame["top"] + (i // cols) * ch
            an[y0:y0 + ch, x0:x0 + cw, 0:2] = rest[..., 0:2] * 0.5 + 0.5
            an[y0:y0 + ch, x0:x0 + cw, 2] = rest[..., 2]
            an[y0:y0 + ch, x0:x0 + cw, 3] = cover
            ac[y0:y0 + ch, x0:x0 + cw, :3] = srgb(rest[..., 3:6])
            ac[y0:y0 + ch, x0:x0 + cw, 3] = rest[..., 6]
        print("rise %.2f figure %02d: %d points" % (at, v, len(pts["p"])), flush=True)
    print("%d of %d pictures reach their cell's border (the standing ones: 1 in 4)" % (cut, len(poses) * VIEWS))
    Image.fromarray((np.clip(an, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(FULL, "atlas_r_n.png"))
    Image.fromarray((np.clip(ac, 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(FULL, "atlas_r_c.png"))
    lay["rise"] = dict(frames=frames, quad=RISE_QUAD, at=list(RISE_AT), seated=len(seated), eyes=eyes)
    json.dump(lay, open(os.path.join(FULL, "atlas.json"), "w"), indent=1)
    print("rise atlas %d x %d (%d rows used): %d poses of %d seated variants, cells %s" % (ATLAS[0], ATLAS[1], top, len(RISE_AT), len(seated),
          ", ".join("%d x %d for %.2f x %.2f m" % (*f["cell"], *f["size"]) for f in frames)))


if "--rise" in sys.argv:
    rise()
else:
    main()

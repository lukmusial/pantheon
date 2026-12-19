"""The audience's atlases and the near figures' textures, from the skins blender/crowd_real.py writes
(assets/crowd/full/fig/v<NN>_<s>.npz; state s = 0 at rest, 1 cheering).

A card shows its figure as a picture taken from the side the camera is on: 12 directions round the figure (30
degrees apart, from the front towards its right) at 3 heights (the camera 28 degrees below, level, 30 above),
36 views. A picture is taken by throwing the skin's points, made dense, onto the picture's plane and keeping
the nearest in every pixel (three times finer than the cell, then averaged). Seated figures have cells of
112 x 176 px for 1.0 x 1.6 m, standing ones 136 x 216 px for 1.25 x 2.0 m (9 mm a pixel); the roof's figures
stand in both states.

    atlas_n.png   red, green: the surface's direction across and up the picture; blue: how far the surface lies
                  behind the card's plane (which stands in front of the figure; the engine pushes every pixel
                  back by it, so a card meets the steps as a body would: the legs show before the riser);
                  alpha: cover
    atlas_c.png   colour (sRGB), darkened in folds and hollows and where the figure meets the stone it sits on,
                  by what part of the sky each point sees; alpha: what the pixel is (0 hair, 0.2 skin, 0.4 a thing
                  of its own colour, 0.7 the garment, 1 the outer garment: toned and tinted per seat)
    atlas_m.png   half size: how the picture moves under the figure's two offsets (red, green the first, blue,
                  alpha the second), in cells, 0.5 = still, scale MOVE. The engine shifts the picture by them
                  instead of playing frames.
    near/Fig<NN>_<s>_C.png, _N.png   the near figure's texture, 768 px: colour and dress as above; the surface's
                  direction in the figure's own frame
    atlas.json    the layout, for ue/scripts/build_scene.py; figures.txt: each variant's number and class, for
                  the crowd (AColosseumCrowd)
    sheet_<n>.jpg every figure from four sides, to look at

    tools/polychromy_venv/bin/python tools/crowd_atlas_real.py
"""
import glob
import json
import math
import os

import numpy as np
import torch
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FULL = os.path.join(ROOT, "assets", "crowd", "full")
AZ, ELEVATIONS = 12, (-28.0, 0.0, 30.0)
VIEWS = AZ * len(ELEVATIONS)
SUPER = 3
# frame: cell in px, size in m, centre (forward, up) from the seat, the card's plane this far before the centre
FRAMES = {0: dict(cell=(112, 176), size=(1.0, 1.6), centre=(0.26, 0.27), reach=1.0),
          1: dict(cell=(136, 216), size=(1.25, 2.0), centre=(0.30, 0.50), reach=1.25)}
ATLAS = (8192, 4096)
MOVE = 0.20               # an offset of this many cells is the most the atlas holds
NEAR = 768
SHADE = (0.42, 0.58)      # colour = own colour x (SHADE[0] + SHADE[1] x the sky seen)
CLASSES = ("senator", "eques", "togate", "tunic", "cloak", "woman", "roof")
torch.set_grad_enabled(False)


DRESS = {"hair": 0.0, "skin": 0.2, "own": 0.4, "garment": 0.7, "outer": 1.0}


def basis(view):
    """The picture's axes in the figure's frame (x forward, y left, z up): across, up, and towards the camera."""
    a = 2 * math.pi * (view % AZ) / AZ
    e = math.radians(ELEVATIONS[view // AZ])
    out = np.array((math.cos(e) * math.cos(a), -math.cos(e) * math.sin(a), math.sin(e)))
    right = np.array((math.sin(a), math.cos(a), 0.0))
    return right, np.cross(out, right), out


def dense(fig, per=7):
    """Points over the skin's triangles, close enough for the finer picture, with everything the corners carry."""
    rng = np.random.default_rng(1)
    tris = fig["tris"]
    w = rng.dirichlet((1.0, 1.0, 1.0), (len(tris), per)).astype(np.float32)         # (T, per, 3)
    out = {}
    for k in ("p", "n", "colour", "d1", "d2", "ao"):
        v = fig[k] if fig[k].ndim == 2 else fig[k][:, None]
        out[k] = (v[tris][:, None, :, :] * w[:, :, :, None]).sum(2).reshape(-1, v.shape[1])
    # the dress is not mixed across its borders: a point between skin and outer garment is not the garment
    out["dress"] = fig["dress"][tris][np.arange(len(tris))[:, None], w.argmax(2)].reshape(-1, 1)
    out["n"] /= np.maximum(np.linalg.norm(out["n"], axis=1, keepdims=True), 1e-6)
    return {k: torch.from_numpy(np.ascontiguousarray(v, np.float32)) for k, v in out.items()}


def sky(fig):
    """What part of the sky each point of the skin sees (1 open, 0 buried), by looking from 42 sides."""
    p, n, tris = torch.from_numpy(fig["p"]), torch.from_numpy(fig["n"]), fig["tris"]
    # the stone the figure sits or stands on shades it too: the seat's step behind its edge (0.30 m before the
    # seat's origin), the riser below the edge, the step below (0.44 m lower) in front, the riser behind
    g = np.arange(-0.9, 1.4, 0.012, dtype=np.float32)
    side = np.arange(-0.9, 0.9, 0.012, dtype=np.float32)
    down = np.arange(-0.44, 0.0, 0.012, dtype=np.float32)
    def plane(xs, ys, zs):
        a, b, c = np.meshgrid(xs, ys, zs, indexing="ij")
        return np.stack((a.ravel(), b.ravel(), c.ravel()), 1)
    if int(fig["stands"]):                                   # the standing room: a floor
        stone = plane(g, side, np.float32([float(fig["p"][:, 2].min())]))
    else:                                                    # with the riser of the row behind (the rows are 0.72 m deep)
        stone = np.concatenate([plane(g[(g < 0.30) & (g > -0.42)], side, np.float32([0.0])), plane(np.float32([0.30]), side, down),
                                plane(g[g >= 0.30], side, np.float32([-0.44])), plane(np.float32([-0.42]), side, -down)])
    cloud = torch.cat([p, torch.from_numpy(fig["p"][tris].mean(1)), torch.from_numpy(stone)])
    centre = (p.amin(0) + p.amax(0)) / 2
    res, span = 620, 3.2
    seen, total = torch.zeros(len(p)), torch.zeros(len(p))
    g = (1 + 5 ** 0.5) / 2
    for i in range(42):
        z = 1 - (2 * i + 1) / 42
        r = math.sqrt(1 - z * z)
        d = torch.tensor((r * math.cos(2 * math.pi * i / g), r * math.sin(2 * math.pi * i / g), z), dtype=torch.float32)
        a = torch.linalg.cross(d, torch.tensor((0.0, 0.0, 1.0)) if abs(z) < 0.9 else torch.tensor((1.0, 0.0, 0.0)))
        a = a / a.norm()
        b = torch.linalg.cross(d, a)

        def place(q):
            rel = q - centre
            x = ((rel @ a) / span + 0.5).mul(res).long().clamp(0, res - 1)
            y = ((rel @ b) / span + 0.5).mul(res).long().clamp(0, res - 1)
            return y * res + x, -(rel @ d)
        pix, depth = place(cloud)
        zbuf = torch.full((res * res,), 1e9).scatter_reduce(0, pix, depth, reduce="amin")
        around = -torch.nn.functional.max_pool2d(-zbuf.view(1, 1, res, res), 3, 1, 1).view(-1)
        zbuf = torch.where(zbuf > 1e8, around, zbuf)                      # close pinholes
        pix, depth = place(p)
        facing = (n @ d).clamp(min=0.0)
        seen += facing * (depth <= zbuf[pix] + 0.02).float()
        total += facing
    return (seen / total.clamp(min=1e-3)).numpy()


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


def lattice(p, cell, seed):
    """Smooth noise (0-1) over space: random values at the corners of cells, blended."""
    q = p / cell
    base = np.floor(q).astype(np.int64)
    f = q - base
    f = f * f * (3.0 - 2.0 * f)
    out = np.zeros(len(p), np.float32)
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((base[:, 0] + dx) * 374761393 + (base[:, 1] + dy) * 668265263 + (base[:, 2] + dz) * 2246822519 + seed * 3266489917) & 0xFFFFFFFF
                h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
                value = ((h ^ (h >> 16)) & 0xFFFF) / 65535.0
                out += value * (f[:, 0] if dx else 1 - f[:, 0]) * (f[:, 1] if dy else 1 - f[:, 1]) * (f[:, 2] if dz else 1 - f[:, 2])
    return out


def near_texture(fig, name):
    """The near figure's two textures: every texel takes the skin's nearest point."""
    lo, tris, uv = fig["lo"], fig["lo_tris"], fig["lo_uv"]                 # uv: (T, 3, 2)
    size = NEAR
    pos = np.zeros((size, size, 3), np.float32)
    hit = np.zeros((size, size), bool)
    px = uv * size
    lo3 = lo[tris]
    for t in range(len(tris)):
        a, b, c = px[t]
        x0, x1 = int(max(math.floor(min(a[0], b[0], c[0])) - 1, 0)), int(min(math.ceil(max(a[0], b[0], c[0])) + 1, size - 1))
        y0, y1 = int(max(math.floor(min(a[1], b[1], c[1])) - 1, 0)), int(min(math.ceil(max(a[1], b[1], c[1])) + 1, size - 1))
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if x1 < x0 or y1 < y0 or abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1) + 0.5, np.arange(y0, y1 + 1) + 0.5)
        u = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / den
        v = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / den
        w = 1.0 - u - v
        inside = (u >= -0.02) & (v >= -0.02) & (w >= -0.02)
        if inside.any():
            pos[y0:y1 + 1, x0:x1 + 1][inside] = u[inside, None] * lo3[t, 0] + v[inside, None] * lo3[t, 1] + w[inside, None] * lo3[t, 2]
            hit[y0:y1 + 1, x0:x1 + 1] |= inside
    # the skin's four nearest points, weighed by nearness: the nearest alone left borders (the hairline) in steps
    dist, near4 = cKDTree(fig["p"]).query(pos[hit], k=4, workers=-1)
    w = 1.0 / (dist + 0.0015) ** 2
    w /= w.sum(1, keepdims=True)
    idx = near4[:, 0]
    col = np.zeros((size, size, 4), np.float32)
    nrm = np.zeros((size, size, 3), np.float32)
    shaded = fig["colour"] * (SHADE[0] + SHADE[1] * fig["ao"][:, None])
    lin = (shaded[near4] * w[:, :, None]).sum(1)
    n = (fig["n"][near4] * w[:, :, None]).sum(1)
    # hair: the skin holds it as a smooth mass, which close up reads as a cap. Locks half a centimetre across, darker
    # between them and each turned its own way, give it a surface.
    kind = (fig["dress"][near4] * w).sum(1)                  # mixed as the colour is, so that the two agree
    hair = kind < (DRESS["hair"] + DRESS["skin"]) / 2
    if hair.any():
        at = pos[hit][hair]
        locks = [0.65 * lattice(at, 0.006, k) + 0.35 * lattice(at, 0.0028, k + 7) for k in range(3)]
        lin[hair] *= (0.62 + 0.76 * locks[0])[:, None]
        n[hair] += 1.1 * (np.stack(locks, 1) - 0.5)
    col[hit, :3] = srgb(lin)
    col[hit, 3] = kind
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    nrm[hit] = n * np.array((1.0, -1.0, 1.0), np.float32) * 0.5 + 0.5          # Unreal's y runs the other way
    _, (iy, ix) = ndimage.distance_transform_edt(~hit, return_indices=True)                 # spread into the gaps between the pieces
    col, nrm = col[iy, ix], nrm[iy, ix]
    # image rows run down, v runs up
    Image.fromarray((np.clip(col[::-1], 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(FULL, "near", name + "_C.png"))
    Image.fromarray((np.clip(nrm[::-1], 0, 1) * 255 + 0.5).astype(np.uint8)).save(os.path.join(FULL, "near", name + "_N.png"))
    return float(hit.mean())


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
            # hair is kept without its colour, as mid grey with its own light and dark: each seat gives it a colour
            # (ue/scripts/crowd_look.py), so one figure is dark-haired here and grey there
            # What a point is, as the pictures hold it (DRESS): neighbours in this order are neighbours on the figure,
            # so a pixel mixed of two gets a tone between theirs and not a third thing's (hair's dark between a
            # stripe and its cloth, say). The figures' files say it as blender/crowd_real.py does.
            was = fig["dress"]
            fig["dress"] = np.select([was < 0.06, was < 0.19, was < 0.37, was < 0.75], [DRESS["own"], DRESS["hair"], DRESS["skin"], DRESS["garment"]],
                                     DRESS["outer"]).astype(np.float32)
            hairy = fig["dress"] == DRESS["hair"]
            bare = fig["dress"] == DRESS["skin"]
            if hairy.any() and bare.any():
                # The figures' files shade the skin beside the hair with the figure's own hair colour (0.45 of it at
                # the hair, none 9 mm away). Under another seat's hair colour that shade is wrong, and a grey-haired
                # figure's left a pale line round dark hair: taken out again.
                tone = np.median(fig["colour"][hairy], 0)
                d, _ = cKDTree(fig["p"][hairy]).query(fig["p"][bare], workers=-1)
                a = (0.45 * np.clip(1.0 - d / 0.009, 0.0, 1.0))[:, None]
                fig["colour"][bare] = np.clip((fig["colour"][bare] - tone[None, :] * a) / (1.0 - a), 0.0, 1.0)
            if hairy.any():
                light = fig["colour"][hairy].mean(1, keepdims=True)
                # (its light against the middle hair's, within bounds: the figures' files already let skin into the
                # hair at its borders, which is many times lighter than dark hair and would come out white)
                grey = 0.5 * np.clip(light / max(float(np.median(light)), 1e-3), 0.6, 1.4) * np.ones((1, 3), np.float32)
                if bare.any():
                    # towards bare skin the hair thins out over a centimetre and a half: part skin in colour and in
                    # what the seat's tones do to it (a beard with a hard border reads as a mask)
                    d, j = cKDTree(fig["p"][bare]).query(fig["p"][hairy], workers=-1)
                    a = np.clip(d / 0.016, 0.0, 1.0)
                    part = (0.9 * (1.0 - a * a * (3.0 - 2.0 * a)))[:, None]
                    # (the colour goes over to the skin's early, the tone late: a pixel half grey hair and half
                    # skin-toned would be pale grey, lighter than either)
                    own = np.clip(part / 0.2, 0.0, 1.0)
                    grey = grey * (1.0 - own) + fig["colour"][bare][j] * own
                    fig["dress"][hairy] = DRESS["hair"] + (DRESS["skin"] - DRESS["hair"]) * part[:, 0]
                fig["colour"][hairy] = grey
            fig["ao"] = sky(fig)
            pts = dense(fig)
            used = near_texture(fig, "Fig%02d_%d" % key)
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
            print("figure %02d state %d: %d points, sky %.2f, near texture %.0f %% used" % (key[0], key[1], len(pts["p"]), fig["ao"].mean(), used * 100), flush=True)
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


main()

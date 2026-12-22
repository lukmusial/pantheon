"""The near spectators' heads at full detail: one 2048 x 2048 texture a figure, Fig<NN>_H.png beside its Fig<NN>_C.png
(assets/crowd/full/near), and the skin's fine relief, skin_detail.png (assets/crowd/full), read by M_NearGhost
(ue/scripts/crowd_look.py) for the front rows' faces at 1-2 m and through the visitor's zoom.

The figure's own texture (blender/crowd_mh_out.py) gives the whole head 448 x 1024 texels of its 2048 x 1024: the face
itself about 230 texels from brow to chin, 1 mm a texel, and the brows, lashes, eyes and hair a quarter of their
sources. Here the same parts are painted again from the same MakeHuman sources (assets/crowd/mh/src, CC0), the same way
(skin toned to the common middle tone, eyes wet, hair-like cards grey with their cover in alpha), at about their
sources' own size: the face 832 x 2016 (0.53 mm a texel), hair 1008, eyes 496, brows and lashes 496 x 240, the
beard 992 x 480 (twice across, as much down as before). Brows and beards get their strands' light and dark from their
cover (strands(): MakeHuman's brows are one flat grey, so they looked painted). The scalp
painted as hair under the hair cards is carried over from the figure's own texture. The material maps a texel of the
figure's texture in one of these parts to the same point here (HEAD below; crowd_look.py HEAD_HLSL).

skin_detail.png (1024 x 1024, tiling, made here, no source): R the skin's fine relief (pores and the fine lines
between them) as height, G a faint mottling of the colour, B the roughness's spread. One tile is about 25 mm of skin.

    tools/polychromy_venv/bin/python tools/crowd_heads.py [figure numbers...]
"""
import glob
import json
import os
import sys

import numpy as np
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
FULL = os.path.join(ROOT, "assets", "crowd", "full")
CAST = os.path.join(ROOT, "assets", "crowd", "mh", "cast")
SRC = os.path.join(ROOT, "assets", "crowd", "mh", "src")
# the figure's own texture (blender/crowd_mh.py LAYOUT, PAD) and the parts it shares with the head's
TEX_W, TEX_H, PAD = 2048, 1024, 8
LAYOUT = {"face": (0, 0, 448, 1024), "Hair": (960, 0, 512, 512), "Eyes": (448, 512, 256, 256),
          "Brows": (704, 512, 256, 128), "Lashes": (704, 640, 256, 128), "Beard": (1472, 0, 512, 512)}
FACE_UV = (0.615, 0.03, 1.0, 0.97)
HAIR_TOP, SKIN, EYE = 0.15, 0.2, 0.3
SKIN_MID = np.array((0.50, 0.345, 0.27), np.float32)
# the head's texture
HEAD_W, HEAD_PAD = 2048, 16
HEAD = {"face": (0, 0, 864, 2048), "Hair": (864, 0, 1024, 1024), "Eyes": (864, 1024, 512, 512),
        "Brows": (1376, 1024, 512, 256), "Lashes": (1376, 1280, 512, 256), "Beard": (864, 1536, 1024, 512)}
DETAIL_N, DETAIL_MM = 1024, 25.0


def srgb(x):
    x = np.clip(x, 0.0, 1.0)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def linear(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


# Irises (2026-12-22): MakeHuman's "brown" eye texture has a red iris. Its iris recoloured, by luminance, to a natural
# colour picked per figure: dark brown and brown mostly, some hazel, a few grey (MakeHuman's sclera keeps its own).
IRIS_TONES = ((0.16, 0.085, 0.040), (0.26, 0.15, 0.070), (0.30, 0.24, 0.10), (0.27, 0.31, 0.35))
IRIS_SHARE = (0.45, 0.30, 0.15, 0.10)


def iris_tone(rgba, n):
    """An eye texture (RGBA floats, sRGB as stored) with its red iris in figure n's natural colour; idempotent (a
    recoloured iris is not red any more)."""
    _np = np
    rgb = rgba[..., :3]
    lin = _np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    lum = 0.3 * r + 0.59 * g + 0.11 * b
    red = (r - 0.5 * (g + b)) / _np.maximum(r, 1e-4)
    w = _np.clip((red - 0.35) / 0.2, 0.0, 1.0) * _np.clip((0.35 - lum) / 0.1, 0.0, 1.0)
    if not (w > 0.5).any():
        return rgba
    k = int(_np.searchsorted(_np.cumsum(IRIS_SHARE), ((n * 0.6180339) % 1.0) * 0.9999, side="right"))
    tone = _np.array(IRIS_TONES[min(k, len(IRIS_TONES) - 1)])
    mean = float(lum[w > 0.5].mean())
    new = tone[None, None, :] * _np.clip(lum / max(mean, 1e-4), 0.0, 2.5)[..., None]
    new = _np.clip(new, 0.0, 1.0)
    out_lin = lin * (1.0 - w[..., None]) + new * w[..., None]
    out = rgba.copy()
    out[..., :3] = _np.where(out_lin <= 0.0031308, out_lin * 12.92, 1.055 * out_lin ** (1 / 2.4) - 0.055)
    return out


def load(path):
    """RGBA floats 0-1 as stored (sRGB), rows from the top."""
    im = Image.open(path).convert("RGBA")
    return np.asarray(im, np.float32) / 255.0


def resize(a, w, h):
    """Lanczos per channel (float), clipped to 0-1."""
    out = np.empty((h, w, a.shape[2]), np.float32)
    for c in range(a.shape[2]):
        out[..., c] = np.asarray(Image.fromarray(a[..., c]).resize((w, h), Image.LANCZOS))
    return np.clip(out, 0.0, 1.0)


def paste(tex, rect, img, pad, src=(0.0, 0.0, 1.0, 1.0)):
    """As crowd_mh_out.paste: the source rectangle into the rectangle's inside, its edge texels carried out."""
    H, W = img.shape[:2]
    x0, x1 = int(src[0] * W), int(np.ceil(src[2] * W))
    y0, y1 = int((1.0 - src[3]) * H), int(np.ceil((1.0 - src[1]) * H))
    x, y, w, h = rect
    tex[y + pad:y + h - pad, x + pad:x + w - pad] = resize(img[y0:y1, x0:x1], w - 2 * pad, h - 2 * pad)
    margins(tex, rect, pad)


def margins(tex, rect, pad):
    x, y, w, h = rect
    b = tex[y:y + h, x:x + w]
    b[:pad] = b[pad:pad + 1]
    b[h - pad:] = b[h - pad - 1:h - pad]
    b[:, :pad] = b[:, pad:pad + 1]
    b[:, w - pad:] = b[:, w - pad - 1:w - pad]


def skin_tone(img):
    rgb = linear(img[..., :3])
    H, W = rgb.shape[:2]
    face = rgb[int((1 - FACE_UV[3]) * H):int((1 - FACE_UV[1]) * H), int(FACE_UV[0] * W):int(FACE_UV[2] * W)].reshape(-1, 3)
    face = face[face.sum(1) > 0.15]
    k = SKIN_MID / np.maximum(np.median(face, 0), 1e-3)
    out = img.copy()
    out[..., :3] = srgb(rgb * k[None, None, :])
    out[..., 3] = SKIN
    return out


def hair_grey(img):
    rgb, a = linear(img[..., :3]), img[..., 3]
    lum = rgb @ np.array((0.3, 0.59, 0.11), np.float32)
    covered = a > 0.5
    mid = float(np.median(lum[covered])) if covered.any() else 0.2
    g = np.clip(0.5 * np.clip(lum / max(mid, 1e-3), 0.45, 1.7), 0, 1)
    out = np.zeros_like(img)
    out[..., :3] = srgb(g)[..., None]
    out[..., 3] = HAIR_TOP * a
    return out


def blur(a, r):
    """Box blur of a 2-D array, r texels each way, three passes (near a Gaussian)."""
    out = a.astype(np.float32)
    for _ in range(3):
        c = np.cumsum(np.pad(out, ((r + 1, r), (0, 0)), mode="edge"), 0)
        out = (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)
        c = np.cumsum(np.pad(out, ((0, 0), (r + 1, r)), mode="edge"), 1)
        out = (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)
    return out


def strands(img, seed):
    """Brows and beards whose sources hold their strands only in the cover (MakeHuman's brows are one flat grey): light
    and dark drawn from the cover's own fine detail (each strand against the mass round it) and a streaked noise, so
    that they read as hair, not as paint."""
    a = img[..., 3]
    out = img.copy()
    if not (a > 0.02).any():
        return out
    fine = a - blur(a, 2)
    rng = np.random.default_rng(seed)
    h, w = a.shape
    streak = rng.random((h, max(w // 16, 2))).astype(np.float32)
    streak = np.asarray(Image.fromarray(streak).resize((w, h), Image.BILINEAR))
    rgb = linear(img[..., :3])
    lum = rgb @ np.array((0.3, 0.59, 0.11), np.float32)
    mid = float(np.median(lum[a > 0.3 * HAIR_TOP])) if (a > 0.3 * HAIR_TOP).any() else 0.5
    own = np.clip(lum / max(mid, 1e-3), 0.6, 1.5)
    g = 0.5 * np.clip(own * (0.78 + 2.2 * fine / HAIR_TOP + 0.45 * (streak - 0.5)), 0.25, 1.6)
    out[..., :3] = srgb(np.clip(g, 0.0, 1.0))[..., None]
    return out


def texture_of(folder, name):
    """The diffuse texture of a MakeHuman asset (its .mhclo's material, as blender/crowd_mh_cast.texture_of)."""
    d = os.path.join(SRC, folder, name)
    material = None
    clo = os.path.join(d, name + ".mhclo")
    if os.path.exists(clo):
        for line in open(clo, errors="ignore"):
            if line.startswith("material "):
                material = os.path.join(d, line.split(None, 1)[1].strip())
    if not material or not os.path.exists(material):
        found = sorted(f for f in os.listdir(d) if f.endswith(".mhmat"))
        material = os.path.join(d, found[0]) if found else None
    for line in open(material, errors="ignore"):
        if line.startswith("diffuseTexture"):
            return os.path.join(os.path.dirname(material), os.path.basename(line.split(None, 1)[1].strip()))
    raise SystemExit("no texture for %s/%s" % (folder, name))


def inner(rect, pad):
    x, y, w, h = rect
    return x + pad, y + pad, w - 2 * pad, h - 2 * pad


def streaks(h, w, seed, along=24):
    """0-1 noise drawn out down the texture (a hair's way on the brow and the nape), fine across"""
    rng = np.random.default_rng(seed)
    a = rng.random((max(h // along, 2), w)).astype(np.float32)
    return np.asarray(Image.fromarray(a).resize((w, h), Image.BILINEAR))


def hairline(face, big, n):
    """The scalp painted as hair (the figure's own texture paints it by whole body polygons, so its edge on the brow
    stepped a centimetre at a time, the user's 1 m zoom, 2026-12-22): its mask brought up smooth, the edge drawn as
    strands (streaked noise round the half-way line, a few millimetres across), and the skin just below it a little
    shaded, as fine hairs and the hair's own shadow do."""
    m0 = big[..., 3] > 0.5
    if not m0.any():
        return
    soft = blur(big[..., 3], 12)                        # (0.5 mm a texel: the polygons' steps round off)
    jag = streaks(*soft.shape, 300 + n)
    m = soft > 0.5 + 0.38 * (jag - 0.5)
    col = np.median(big[m0, :3], 0)
    tone = 0.9 + 0.2 * streaks(*soft.shape, 400 + n, along=6)
    face[m, :3] = np.clip(col[None, :] * tone[m][:, None], 0.0, 1.0)
    face[m, 3] = HAIR_TOP
    shade = np.clip((soft - 0.08) / 0.4, 0.0, 1.0) * (~m)
    face[..., :3] *= (1.0 - 0.28 * shade)[..., None]


def head(n):
    """Fig<NN>_H.png for figure n; returns the mean difference (0-255) of its parts, brought down to the figure's own
    texture's size, against that texture (a check that both paint the same)."""
    entry = json.load(open(os.path.join(CAST, "F%02d.json" % n)))
    own = load(os.path.join(FULL, "near", "Fig%02d_C.png" % n))
    tex = np.zeros((HEAD_W, HEAD_W, 4), np.float32)
    skin_dir = os.path.join(SRC, "skins", entry["skin"])
    skin = load(os.path.join(skin_dir, sorted(f for f in os.listdir(skin_dir) if f.endswith(".png"))[0]))
    paste(tex, HEAD["face"], skin_tone(skin), HEAD_PAD, FACE_UV)
    # the scalp under the hair, as the figure's own texture has it (crowd_mh_out.scalp: painted as hair, alpha HAIR_TOP)
    x, y, w, h = inner(LAYOUT["face"], PAD)
    X, Y, W, H = inner(HEAD["face"], HEAD_PAD)
    lo = own[y:y + h, x:x + w]
    scalp = (np.abs(lo[..., 3] - HAIR_TOP) < 0.02).astype(np.float32)
    big = resize(np.concatenate((lo[..., :3], scalp[..., None]), 2), W, H)
    face = tex[Y:Y + H, X:X + W]
    hairline(face, big, n)
    margins(tex, HEAD["face"], HEAD_PAD)
    eyes = iris_tone(load(os.path.join(SRC, "eyes", "materials", entry["eyes"] + "_eye.png")), n)
    eyes[..., 3] = EYE
    paste(tex, HEAD["Eyes"], eyes, HEAD_PAD)
    paste(tex, HEAD["Brows"], hair_grey(load(texture_of("eyebrows", entry["brows"]))), HEAD_PAD)
    x, y, w, h = HEAD["Brows"]
    tex[y:y + h, x:x + w] = strands(tex[y:y + h, x:x + w], n)
    if entry.get("beard"):
        paste(tex, HEAD["Beard"], hair_grey(load(texture_of("clothes", entry["beard"]))), HEAD_PAD)
        x, y, w, h = HEAD["Beard"]
        tex[y:y + h, x:x + w] = strands(tex[y:y + h, x:x + w], 100 + n)
    paste(tex, HEAD["Lashes"], hair_grey(load(texture_of("eyelashes", entry["lashes"]))), HEAD_PAD)
    if entry.get("hair"):
        paste(tex, HEAD["Hair"], hair_grey(load(texture_of("hair", entry["hair"]))), HEAD_PAD)
    Image.fromarray(np.round(tex * 255).astype(np.uint8), "RGBA").save(os.path.join(FULL, "near", "Fig%02d_H.png" % n))
    diffs = {}
    for part in ("face", "Eyes", "Brows", "Lashes") + (("Hair",) if entry.get("hair") else ()) + (("Beard",) if entry.get("beard") else ()):
        x, y, w, h = inner(LAYOUT[part], PAD)
        X, Y, W, H = inner(HEAD[part], HEAD_PAD)
        small = resize(tex[Y:Y + H, X:X + W], w, h)
        a = own[y:y + h, x:x + w]
        keep = a[..., 3] > 0.1 if part != "face" else np.ones(a.shape[:2], bool)
        diffs[part] = float(np.abs(small[..., :3] - a[..., :3])[keep].mean() * 255)
    return diffs


def tileable_noise(n, cells, rng):
    """Smooth value noise on a torus: cells x cells random values, cubic interpolation, wrapping."""
    g = rng.random((cells, cells)).astype(np.float32)
    t = np.arange(n, dtype=np.float32) * cells / n
    i = np.floor(t).astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    a = g[i % cells][:, i % cells]
    b = g[i % cells][:, (i + 1) % cells]
    c = g[(i + 1) % cells][:, i % cells]
    d = g[(i + 1) % cells][:, (i + 1) % cells]
    fx, fy = f[None, :], f[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def detail():
    """skin_detail.png: pores and the fine lines between them, tiling (no source: made here)."""
    n, rng = DETAIL_N, np.random.default_rng(38)
    mm = DETAIL_MM / n
    h = np.zeros((n, n), np.float32)
    # the fine lines: the shallow furrows round small irregular plateaus of skin (0.4-0.9 mm across, a little longer one
    # way than the other), a tiling Voronoi pattern: F2 - F1 is small along the cells' edges
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    for cells, amp, stretch in ((36, 0.7, 1.35), (18, 0.45, 1.2)):
        jit = rng.random((cells, cells, 2)).astype(np.float32)
        cs = n / cells
        cx, cy = (xx // cs).astype(int), (yy // cs).astype(int)
        f1 = np.full((n, n), 1e9, np.float32)
        f2 = np.full((n, n), 1e9, np.float32)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                gx, gy = cx + dx, cy + dy
                j = jit[gy % cells, gx % cells]
                px_, py_ = (gx + j[..., 0]) * cs, (gy + j[..., 1]) * cs
                d = np.hypot((px_ - xx) / stretch, (py_ - yy) * stretch)
                f2 = np.where(d < f1, f1, np.minimum(f2, d))
                f1 = np.minimum(f1, d)
        edge = np.clip((f2 - f1) / (0.18 * cs), 0.0, 1.0)
        groove = 1.0 - (1.0 - edge) ** 2
        h += amp * (groove - 1.0) * (0.6 + 0.8 * tileable_noise(n, 10, rng))
    # pores: small round dimples, 0.06-0.13 mm across, about 2 a square millimetre, some groups denser
    count = int(2.0 * DETAIL_MM ** 2)
    dens = tileable_noise(n, 6, rng)
    px, py = rng.random(count) * n, rng.random(count) * n
    keep = rng.random(count) < 0.35 + 0.65 * dens[py.astype(int) % n, px.astype(int) % n]
    px, py = px[keep], py[keep]
    r = (0.03 + 0.035 * rng.random(len(px))) / mm
    pores = np.zeros((n, n), np.float32)
    R = int(np.ceil(r.max() * 2.5))
    oy, ox = np.mgrid[-R:R + 1, -R:R + 1].astype(np.float32)
    for x, y, rr in zip(px, py, r):
        ix, iy = int(x), int(y)
        d2 = ((ox + ix - x) ** 2 + (oy + iy - y) ** 2) / (rr * rr)
        dimple = np.exp(-d2 * 1.6)
        rows, cols = (np.arange(iy - R, iy + R + 1) % n)[:, None], (np.arange(ix - R, ix + R + 1) % n)[None, :]
        pores[rows, cols] = np.maximum(pores[rows, cols], dimple)
    h -= 1.3 * pores
    h += 0.25 * (tileable_noise(n, 24, rng) - 0.5)
    h = (h - h.min()) / (h.max() - h.min())
    # colour: faint mottling (2-6 mm), pores a touch darker; roughness spread
    tone = 0.5 + 0.35 * (tileable_noise(n, 5, rng) - 0.5) + 0.25 * (tileable_noise(n, 11, rng) - 0.5) - 0.12 * pores
    rough = 0.5 + 0.4 * (tileable_noise(n, 9, rng) - 0.5) + 0.2 * pores
    out = np.stack((h, np.clip(tone, 0, 1), np.clip(rough, 0, 1), np.ones_like(h)), 2)
    Image.fromarray(np.round(out * 255).astype(np.uint8), "RGBA").save(os.path.join(FULL, "skin_detail.png"))


def main():
    figs = [int(a) for a in sys.argv[1:]] or sorted(int(os.path.basename(f)[3:5]) for f in glob.glob(os.path.join(FULL, "near", "Fig??_C.png")))
    for n in figs:
        d = head(n)
        print("Fig%02d_H: against its own texture, mean difference %s" % (n, ", ".join("%s %.1f" % kv for kv in d.items())))
    detail()
    print("skin_detail.png: %d px for %.0f mm" % (DETAIL_N, DETAIL_MM))


if __name__ == "__main__":
    main()

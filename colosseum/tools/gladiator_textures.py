"""Textures of the gladiators' kit and skin, made here from nothing but arithmetic (no photographs, no downloads).

    tools/polychromy_venv/bin/python tools/gladiator_textures.py [kit] [shields] [skin]      (nothing named: all)

Writes assets/gladiators/textures/. The kit's pieces carry two UV sets (blender/gladiator_kit/bl_kit_more.py):
metres for the tiling detail, and a 0..1 "design" space for what has a pattern. ue/scripts/gladiator_look.py imports
these and builds the materials; reference/gladiator_kit.md says what each surface is after.

  tiling, sampled in metres (the period of each is in PERIOD, repeated in gladiator_look.py):
    T_Glad_Hammer_N/_M     worked sheet bronze: hammer facets, a few dents, scratches (M: R roughness, G scratches, B stains)
    T_Glad_Linen_N/_M      plain weave (M: R threads' height, G thread-to-thread colour, B blotches)
    T_Glad_Quilt_N/_M      padding quilted in lozenges, on the same weave (M: R height, G seams, B blotches)
    T_Glad_Leather_N/_M    grain and creases
    T_Glad_Wood_N/_M       grain along u
    T_Glad_Rope_N/_M       three-strand lay, u along the rope
    T_Glad_Hair_N/_M       horsehair, strands along v
    T_Glad_Net_M           the gathered net's meshes (R: cord)
    T_Glad_Feather_M       a feather's vane: R shade, G opacity (u across, the quill at 0.5; v along)
  designs, in UV set 1 (N: normal, H: R height, G bronze plate as against leather where it applies):
    T_Glad_EmbHelmet, T_Glad_EmbGreave, T_Glad_EmbBelt, T_Glad_EmbGalerus, T_Glad_EmbBreast, T_Glad_EmbParma
    T_Glad_Shield<n>_C     painted shield faces (and T_Glad_ShieldSurf_N/_M: boards, brushwork, knocks)
  skin: see skin() below.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "assets", "gladiators", "textures")
MAPS = os.path.join(ROOT, "renders", "glad_kit", "maps")
os.makedirs(OUT, exist_ok=True)
WHAT = sys.argv[1:] or ["kit", "shields", "skin"]
PERIOD = {"Hammer": 0.24, "Linen": 0.06, "Quilt": 0.12, "Leather": 0.10, "Wood": 0.30, "Rope": 0.03, "Hair": 0.06, "Net": 0.06}


# ---------------------------------------------------------------- helpers
def save(name, a, mode=None):
    a = np.clip(a, 0.0, 1.0)
    im = Image.fromarray((a * 255.0 + 0.5).astype(np.uint8), mode)
    im.save(os.path.join(OUT, name + ".png"), optimize=True)
    print("wrote %s %s" % (name, im.size))


def fbm(shape, beta, seed, lo=0.0, hi=1e9, aniso=(1.0, 1.0)):
    """Tileable noise with a power spectrum 1/f^beta between the spatial frequencies lo and hi (cycles a tile),
    scaled to mean 0, deviation 1. aniso stretches it (rows, columns)."""
    rng = np.random.default_rng(seed)
    h, w = shape
    fy = np.fft.fftfreq(h)[:, None] * h * aniso[0]
    fx = np.fft.fftfreq(w)[None, :] * w * aniso[1]
    f = np.sqrt(fx * fx + fy * fy)
    amp = np.where((f > lo) & (f < hi) & (f > 0), 1.0 / np.maximum(f, 1e-6) ** (beta / 2.0), 0.0)
    spec = amp * np.exp(2j * np.pi * rng.random(shape))
    a = np.real(np.fft.ifft2(spec))
    return (a - a.mean()) / (a.std() + 1e-12)


def blur(a, sigma, wrap=True):
    """Gaussian blur by FFT (tileable) or, with wrap off, on an edge-padded copy."""
    if sigma <= 0:
        return a
    if not wrap:
        p = int(3 * sigma) + 1
        a2 = np.pad(a, ((p, p), (p, p)) + ((0, 0),) * (a.ndim - 2), mode="edge")
        return blur(a2, sigma)[p:-p, p:-p]
    h, w = a.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (fx * fx + fy * fy))
    if a.ndim == 3:
        return np.stack([np.real(np.fft.ifft2(np.fft.fft2(a[..., c]) * g)) for c in range(a.shape[2])], -1)
    return np.real(np.fft.ifft2(np.fft.fft2(a) * g))


def normal_from(height, strength, wrap=True):
    """Tangent-space normal map (Unreal's: green down) from a height field; strength is the height's range in
    pixels of the map (so a slope of 1 is 45 degrees)."""
    hgt = height * strength
    if wrap:
        dx = (np.roll(hgt, -1, 1) - np.roll(hgt, 1, 1)) * 0.5
        dy = (np.roll(hgt, -1, 0) - np.roll(hgt, 1, 0)) * 0.5
    else:
        dy, dx = np.gradient(hgt)
    n = np.dstack([-dx, -dy, np.ones_like(hgt)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return n * 0.5 + 0.5


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def norm01(a):
    return (a - a.min()) / (a.max() - a.min() + 1e-12)


def cells(size, n, seed, k=2):
    """Distances to the nearest and second nearest of n random points on a tile, and the nearest's index."""
    from scipy.spatial import cKDTree
    rng = np.random.default_rng(seed)
    pts = rng.random((n, 2))
    tree = cKDTree(pts, boxsize=1.0)
    ys, xs = np.mgrid[0:size, 0:size]
    q = np.stack([(xs.ravel() + 0.5) / size, (ys.ravel() + 0.5) / size], 1)
    d, i = tree.query(q, k=k)
    return d.reshape(size, size, k), i.reshape(size, size, k), pts


def draw(size, fn, scale=4, blur_px=0.0):
    """A greyscale drawing made with PIL at 'scale' times the size (antialiased), as an array 0..1."""
    w, h = (size, size) if isinstance(size, int) else size
    im = Image.new("L", (w * scale, h * scale), 0)
    fn(ImageDraw.Draw(im), w * scale, h * scale)
    im = im.resize((w, h), Image.LANCZOS)
    if blur_px:
        im = im.filter(ImageFilter.GaussianBlur(blur_px))
    return np.asarray(im, np.float32) / 255.0


# ---------------------------------------------------------------- tiling detail
def hammer():
    """Sheet bronze raised and planished with a hammer: shallow overlapping facets about a centimetre across, the odd
    deeper knock, fine scratches mostly one way (from polishing), dull stains."""
    S = 1024
    d, i, pts = cells(S, 420, 11)
    rng = np.random.default_rng(12)
    depth = rng.uniform(0.4, 1.0, len(pts))
    r = d[..., 0] * S
    facet = depth[i[..., 0]] * (r / 26.0) ** 2            # each facet a shallow dish
    facet = np.minimum(facet, 1.2)
    hgt = blur(facet, 2.0) * 0.55
    d2, i2, p2 = cells(S, 14, 13, k=1)                     # dents
    hgt -= 0.9 * np.exp(-(d2[..., 0] * S / 22.0) ** 2)
    hgt += 0.10 * fbm((S, S), 2.2, 14, lo=1, hi=12)        # the sheet is not flat
    scr = np.zeros((S, S), np.float32)
    im = Image.new("L", (S * 2, S * 2), 0)
    dr = ImageDraw.Draw(im)
    for k in range(260):
        x, y = rng.uniform(0, S * 2), rng.uniform(0, S * 2)
        a = rng.normal(0.25, 0.5) if k % 5 else rng.uniform(0, math.pi)
        ln = rng.uniform(30, 260)
        for ox in (-S * 2, 0, S * 2):
            for oy in (-S * 2, 0, S * 2):
                dr.line([(x + ox, y + oy), (x + ox + ln * math.cos(a), y + oy + ln * math.sin(a))], fill=int(rng.uniform(90, 255)), width=1 if k % 7 else 2)
    scr = np.asarray(im.resize((S, S), Image.LANCZOS), np.float32) / 255.0
    hgt -= 0.10 * scr
    save("T_Glad_Hammer_N", normal_from(hgt, 7.0))
    rough = norm01(0.5 * fbm((S, S), 1.6, 15, lo=2, hi=60) + 0.5 * fbm((S, S), 2.5, 16, lo=1, hi=8))
    stain = smooth(0.55, 0.85, norm01(fbm((S, S), 2.8, 17, lo=1, hi=10)))
    save("T_Glad_Hammer_M", np.dstack([rough, np.clip(scr * 1.6, 0, 1), stain]))


def weave(S, threads, seed):
    """Plain weave: the height of warp over weft, each thread a little uneven. threads across the tile."""
    ys, xs = np.mgrid[0:S, 0:S] / float(S)
    rng = np.random.default_rng(seed)
    jx = blur(rng.normal(0, 1, (1, S)).repeat(S, 0), 1.0)
    wob_x = 0.15 * fbm((S, S), 2.0, seed + 1, lo=1, hi=6) / threads
    wob_y = 0.15 * fbm((S, S), 2.0, seed + 2, lo=1, hi=6) / threads
    u, v = (xs + wob_x) * threads, (ys + wob_y) * threads
    warp = np.abs(np.sin(np.pi * u))                        # ridges running down
    weft = np.abs(np.sin(np.pi * v))
    over = (np.floor(u) + np.floor(v)) % 2                  # which lies on top in this cell
    hgt = np.where(over > 0.5, warp ** 0.6 * (0.6 + 0.4 * np.sin(np.pi * (v % 1.0))), weft ** 0.6 * (0.6 + 0.4 * np.sin(np.pi * (u % 1.0))))
    tw = np.random.default_rng(seed + 3).uniform(0.75, 1.0, threads + 1)
    tone = np.where(over > 0.5, tw[np.clip(np.floor(u).astype(int) % threads, 0, threads)], tw[np.clip(np.floor(v).astype(int) % threads, 0, threads)])
    return hgt.astype(np.float32), tone.astype(np.float32)


def linen():
    S = 512
    hgt, tone = weave(S, 48, 21)
    slub = np.clip(fbm((S, S), 1.5, 24, lo=2, hi=40, aniso=(6.0, 0.6)), 0, 3) / 3.0       # thick places in the yarn
    hgt = hgt + 0.25 * slub
    save("T_Glad_Linen_N", normal_from(hgt, 2.2))
    blot = norm01(fbm((S, S), 2.6, 25, lo=1, hi=8))
    save("T_Glad_Linen_M", np.dstack([norm01(hgt), tone, blot]))


def quilt():
    """Padding: two layers of linen stuffed and stitched through in lozenges about 3 cm across; the cloth puffs
    between the seams and puckers along them."""
    S = 1024
    ys, xs = np.mgrid[0:S, 0:S] / float(S)
    n = 4.0
    a, b = (xs + ys) * n, (xs - ys) * n
    da = np.abs(a - np.round(a))
    db = np.abs(b - np.round(b))
    seam = np.minimum(da, db)                               # 0 on a seam, 0.5 in the middle of a lozenge
    puff = np.sqrt(np.clip(seam * 2.0, 0, 1)) * np.sqrt(np.clip(np.maximum(da, db) * 2.0, 0, 1)) ** 0.5
    stitch_phase = np.where(da < db, b, a) * 14.0
    stitch = (seam < 0.022) * (np.sin(2 * np.pi * stitch_phase) > -0.2)
    pucker = np.exp(-(seam / 0.05) ** 2) * 0.12 * np.sin(2 * np.pi * stitch_phase * 0.5)
    w, tone = weave(S, 96, 31)
    hgt = puff * 1.0 + pucker + 0.035 * w + 0.05 * fbm((S, S), 2.2, 33, lo=1, hi=10) + 0.06 * blur(stitch.astype(np.float32), 1.0)
    save("T_Glad_Quilt_N", normal_from(hgt, 22.0))
    blot = norm01(fbm((S, S), 2.6, 34, lo=1, hi=8))
    save("T_Glad_Quilt_M", np.dstack([norm01(puff), np.clip(blur(stitch.astype(np.float32), 0.7) * 1.5, 0, 1) * 0.6 + 0.4 * (1 - smooth(0.0, 0.08, seam)), 0.5 * blot + 0.5 * tone]))


def leather():
    S = 512
    d, i, pts = cells(S, 2600, 41)
    grain = smooth(0.0, 0.012, d[..., 1] - d[..., 0])       # the furrows between the grain's little pads
    crease = np.abs(fbm((S, S), 2.0, 42, lo=2, hi=24, aniso=(0.5, 1.6)))
    crease = 1.0 - smooth(0.0, 0.25, crease)                # thin lines where the noise crosses zero
    hgt = 0.5 * grain - 0.6 * crease + 0.3 * fbm((S, S), 2.4, 43, lo=1, hi=8)
    save("T_Glad_Leather_N", normal_from(hgt, 3.0))
    rub = norm01(fbm((S, S), 2.4, 44, lo=1, hi=10))
    save("T_Glad_Leather_M", np.dstack([norm01(hgt), crease, rub]))


def wood():
    S = 1024
    # grain along u (columns): rings cut lengthwise are long streaks, wavering, with the odd cathedral figure
    base = fbm((S, S), 2.2, 51, lo=1, hi=5, aniso=(1.0, 0.25))
    ys = np.mgrid[0:S, 0:S][0] / float(S)
    rings = np.sin(2 * np.pi * (ys * 22.0 + 0.28 * base))
    fine = fbm((S, S), 1.2, 52, lo=4, hi=400, aniso=(1.0, 0.03))
    hgt = 0.22 * rings + 0.45 * fine
    save("T_Glad_Wood_N", normal_from(hgt, 1.6))
    dark = norm01(0.35 * smooth(-0.2, 0.9, rings) + 0.65 * norm01(fine))
    pores = smooth(1.2, 2.2, fbm((S, S), 0.8, 53, lo=20, hi=500, aniso=(1.0, 0.05)))
    save("T_Glad_Wood_M", np.dstack([dark, pores, norm01(fbm((S, S), 2.6, 54, lo=1, hi=6))]))


def rope():
    """Three strands laid right-handed: seen along the rope, bulges running diagonally; each strand of twisted yarns."""
    W, H = 256, 256                                         # u: one lay (3 cm), v: one turn round
    ys, xs = np.mgrid[0:H, 0:W]
    u, v = xs / float(W), ys / float(H)
    ph = (u + v) * 3.0                                      # three strands cross a turn
    strand = np.abs(np.sin(np.pi * ph)) ** 0.7
    yarn = 0.5 + 0.5 * np.sin(2 * np.pi * (u * 4.0 - v * 9.0))   # the yarns in a strand run the other way
    fuzz = fbm((H, W), 1.0, 61, lo=8, hi=120)
    hgt = strand + 0.18 * yarn * strand + 0.05 * fuzz
    save("T_Glad_Rope_N", normal_from(hgt, 26.0))
    save("T_Glad_Rope_M", np.dstack([norm01(hgt), yarn, norm01(fbm((H, W), 2.0, 62, lo=1, hi=6))]))


def hair():
    S = 512
    st = fbm((S, S), 1.0, 71, lo=3, hi=250, aniso=(0.02, 1.0))          # streaks along v (rows)
    clump = fbm((S, S), 2.0, 72, lo=1, hi=14, aniso=(0.08, 1.0))
    hgt = 0.6 * st + 0.8 * clump
    save("T_Glad_Hair_N", normal_from(hgt, 3.5))
    save("T_Glad_Hair_M", np.dstack([norm01(hgt), smooth(0.3, 1.6, st), norm01(clump)]))


def folds():
    """Cloth that hangs and is tucked: soft ridges running mostly down the cloth (along v), some slanting, none
    sharp."""
    S = 512
    a = fbm((S, S), 2.6, 111, lo=2, hi=14, aniso=(0.22, 1.0))
    b = fbm((S, S), 2.4, 112, lo=3, hi=20, aniso=(0.5, 1.0))
    hgt = 0.7 * (1.0 - np.abs(a) * 0.9) + 0.35 * b
    save("T_Glad_Folds_N", normal_from(blur(hgt, 1.5), 9.0))


def net():
    S = 256
    ys, xs = np.mgrid[0:S, 0:S] / float(S)
    a, b = (xs + ys) * 2.0, (xs - ys) * 2.0
    d = np.minimum(np.abs(a - np.round(a)), np.abs(b - np.round(b)))    # distance to a cord, in lozenges
    cord = 1.0 - smooth(0.018, 0.034, d)
    knot = np.exp(-(((np.abs(a - np.round(a)) ** 2 + np.abs(b - np.round(b)) ** 2) ** 0.5) / 0.055) ** 2)
    m = np.clip(cord + knot, 0, 1)
    save("T_Glad_Net_M", np.dstack([m, norm01(1.0 - d * 6.0), knot]))


def feather():
    W, H = 256, 512
    ys, xs = np.mgrid[0:H, 0:W]
    u, v = xs / float(W - 1), ys / float(H - 1)
    side = np.abs(u - 0.5) * 2.0                            # 0 at the quill, 1 at the vane's edge
    barb = np.sin(2 * np.pi * (v * 70.0 + side * 9.0))      # barbs sweep towards the tip
    rng = np.random.default_rng(81)
    # splits in the vane: wedges cut in from the edge at a few places
    alpha = np.ones((H, W), np.float32)
    for k in range(9):
        vc, w, dp = rng.uniform(0.08, 0.92), rng.uniform(0.004, 0.012), rng.uniform(0.3, 0.75)
        s = 1 if k % 2 else -1
        wedge = (np.abs(v - vc + 0.10 * (side - 1.0)) < w * (side - (1 - dp)) / dp) & (side > 1 - dp) & (np.sign(u - 0.5) == s)
        alpha[wedge] = 0.0
    edge = 1.0 - 0.06 * (0.5 + 0.5 * np.sin(2 * np.pi * v * 70.0))      # the edge is toothed by the barbs' ends
    alpha *= (side < edge)
    shade = 0.72 + 0.14 * barb * smooth(0.04, 0.2, side) + 0.14 * (1.0 - side)
    shade = np.where(side < 0.035, 0.95, shade)             # the quill
    save("T_Glad_Feather_M", np.dstack([shade, blur(alpha, 0.6, wrap=False), 0.5 + 0.5 * barb]))


# ---------------------------------------------------------------- embossed designs (UV set 1)
def emboss(name, size, fn, strength, plate=None, soften=1.2):
    """A repousse design: fn draws the raised work (white = high) at 4x; softened, since sheet metal cannot hold a
    knife edge; a little hammer waviness is added by the material, not here."""
    hgt = draw(size, fn, 4, soften)
    save("T_Glad_Emb%s_N" % name, normal_from(hgt, strength, wrap=False))
    chans = [hgt, plate if plate is not None else np.ones_like(hgt), np.zeros_like(hgt)]
    save("T_Glad_Emb%s_H" % name, np.dstack(chans))


def beads(d, x0, y0, x1, y1, pitch, r, fill=255):
    n = max(1, int(math.hypot(x1 - x0, y1 - y0) / pitch))
    for k in range(n + 1):
        x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def scroll(d, x, y, r, turns, w, mirror=1, fill=200, start=0.0):
    """A running tendril's volute: a spiral from the stem into its eye."""
    pts = []
    for k in range(int(60 * turns) + 1):
        t = k / 60.0
        a = start + mirror * 2 * math.pi * t
        rr = r * (1 - t / (turns + 0.25))
        pts.append((x + rr * math.cos(a), y + rr * math.sin(a)))
    d.line(pts, fill=fill, width=w, joint="curve")
    d.ellipse([pts[-1][0] - w, pts[-1][1] - w, pts[-1][0] + w, pts[-1][1] + w], fill=fill)


def rosette(d, x, y, r, petals, fill=220, ry=None):
    ry = ry or r
    for k in range(petals):
        a = 2 * math.pi * k / petals
        cx, cy = x + 0.58 * r * math.cos(a), y + 0.58 * ry * math.sin(a)
        d.ellipse([cx - 0.30 * r, cy - 0.30 * ry, cx + 0.30 * r, cy + 0.30 * ry], fill=fill)
    d.ellipse([x - 0.32 * r, y - 0.32 * ry, x + 0.32 * r, y + 0.32 * ry], fill=255)
    d.ellipse([x - r, y - ry, x + r, y + ry], outline=fill, width=max(2, int(r * 0.07)))


def palmette(d, x, y, h, w, fill=210, up=-1):
    """A fan of leaves on a pair of volutes (the commonest filler of Roman repousse)."""
    for k in range(-3, 4):
        a = k * 0.36
        ln = h * (1.0 - 0.10 * abs(k))
        tip = (x + ln * math.sin(a) * w / h * 1.3, y + up * ln * math.cos(a))
        d.line([(x, y), tip], fill=fill, width=max(3, int(h * 0.09)))
        d.ellipse([tip[0] - h * 0.07, tip[1] - h * 0.07, tip[0] + h * 0.07, tip[1] + h * 0.07], fill=fill)
    for s in (-1, 1):
        scroll(d, x + s * w * 0.42, y - up * h * 0.12, h * 0.2, 1.2, max(3, int(h * 0.07)), mirror=s, fill=fill, start=math.pi / 2)


def emb_helmet():
    """u round the head (0.5 the face, 0 and 1 the nape), v from above the crown (0) to below the chin (1). The
    bowl of the brimmed helmets is v 0.05..0.42. On it: a rosette boss over the brow with a palmette above and
    tendrils running back along the bowl, a beaded band above the brim, a beaded line along the lower edge."""
    def fn(d, W, H):
        beads(d, 0, 0.405 * H, W, 0.405 * H, W / 150.0, H * 0.0075)
        d.line([(0, 0.385 * H), (W, 0.385 * H)], fill=170, width=int(H * 0.006))
        d.line([(0, 0.425 * H), (W, 0.425 * H)], fill=170, width=int(H * 0.006))
        rosette(d, 0.5 * W, 0.285 * H, 0.030 * W, 8, ry=0.052 * H)
        palmette(d, 0.5 * W, 0.215 * H, 0.085 * H, 0.05 * W)
        for s in (-1, 1):
            for k in range(5):
                x = 0.5 * W + s * (0.075 + 0.062 * k) * W
                y = (0.30 + (0.012 if k % 2 else -0.012)) * H
                scroll(d, x, y, 0.030 * W * (1 - 0.08 * k), 1.6, int(H * 0.008), mirror=s * (1 if k % 2 else -1), fill=200, start=0 if k % 2 else math.pi)
                d.line([(x - s * 0.062 * W, 0.30 * H), (x, 0.30 * H)], fill=160, width=int(H * 0.006))
        beads(d, 0, 0.925 * H, W, 0.925 * H, W / 170.0, H * 0.006, 200)
        # the crest's foot: two lines either side of the middle line, over the crown
        for s in (-1, 1):
            d.line([((0.5 + s * 0.035) * W, 0.04 * H), ((0.5 + s * 0.035) * W, 0.16 * H)], fill=120, width=int(H * 0.004))
    emboss("Helmet", (2048, 1024), fn, 9.0)


def emb_greave():
    """u round the shin (0.5 the front; the plate reaches about 0.2..0.8), v from its top (0) to the ankle (1): a
    mask-like boss on the knee, a ridge down the shin bone, tendrils either side, beaded borders."""
    def fn(d, W, H):
        for x in (0.265, 0.735):
            beads(d, x * W, 0.02 * H, x * W, 0.98 * H, H / 110.0, W * 0.010, 190)
            d.line([((x + (0.022 if x < 0.5 else -0.022)) * W, 0.02 * H), ((x + (0.022 if x < 0.5 else -0.022)) * W, 0.98 * H)], fill=150, width=int(W * 0.006))
        rosette(d, 0.5 * W, 0.16 * H, 0.085 * W, 10, ry=0.060 * H)
        d.line([(0.5 * W, 0.26 * H), (0.5 * W, 0.93 * H)], fill=230, width=int(W * 0.016))
        palmette(d, 0.5 * W, 0.34 * H, 0.085 * H, 0.10 * W, up=1)
        for k in range(5):
            y = (0.45 + 0.10 * k) * H
            for s in (-1, 1):
                scroll(d, (0.5 + s * 0.085) * W, y, 0.055 * W * (1 - 0.07 * k), 1.5, int(W * 0.010), mirror=s if k % 2 else -s, fill=190, start=math.pi / 2)
        beads(d, 0.27 * W, 0.965 * H, 0.73 * W, 0.965 * H, W / 60.0, W * 0.010, 190)
        beads(d, 0.27 * W, 0.035 * H, 0.73 * W, 0.035 * H, W / 60.0, W * 0.010, 190)
    emboss("Greave", (1024, 1024), fn, 8.0)


def emb_belt():
    """A quarter of the way round the waist (repeated four times): oblong bronze plates riveted to the leather, each
    with a raised frame, a row of punched bosses and rivets at its corners; the leather shows between and along
    the edges. H's green: 1 on a plate."""
    S = (1024, 512)
    def plates(d, W, H):
        for k in range(3):
            x0, x1 = (k + 0.035) * W / 3.0, (k + 0.965) * W / 3.0
            d.rounded_rectangle([x0, 0.10 * H, x1, 0.90 * H], radius=H * 0.03, fill=255)
    def fn(d, W, H):
        for k in range(3):
            x0, x1 = (k + 0.035) * W / 3.0, (k + 0.965) * W / 3.0
            d.rounded_rectangle([x0, 0.10 * H, x1, 0.90 * H], radius=H * 0.03, fill=120)
            d.rounded_rectangle([x0 + 0.04 * H, 0.16 * H, x1 - 0.04 * H, 0.84 * H], radius=H * 0.02, outline=215, width=int(H * 0.022))
            xm = 0.5 * (x0 + x1)
            for j in range(5):
                x = xm + (j - 2) * (x1 - x0) * 0.17
                for y, r in ((0.5, 0.050), (0.30, 0.026), (0.70, 0.026)):
                    d.ellipse([x - r * H, y * H - r * H, x + r * H, y * H + r * H], fill=235)
            for cx in (x0 + 0.045 * H, x1 - 0.045 * H):
                for cy in (0.135, 0.865):
                    d.ellipse([cx - 0.022 * H, cy * H - 0.022 * H, cx + 0.022 * H, cy * H + 0.022 * H], fill=255)
    plate = draw(S, plates, 4, 0.8)
    emboss("Belt", S, fn, 7.0, plate=plate)


def emb_galerus():
    """u front to back across the plate, v from its flared top edge (0) down over the shoulder (1). A border, and
    between the three ribs the model has, the net fighter's emblems as plain raised shapes: a trident, an anchor
    and a steering oar (the Pompeii galeri carry such marine emblems)."""
    def fn(d, W, H):
        d.rounded_rectangle([0.05 * W, 0.05 * H, 0.95 * W, 0.95 * H], radius=0.06 * W, outline=200, width=int(W * 0.014))
        beads(d, 0.09 * W, 0.09 * H, 0.91 * W, 0.09 * H, W / 40.0, W * 0.010, 190)
        beads(d, 0.09 * W, 0.91 * H, 0.91 * W, 0.91 * H, W / 40.0, W * 0.010, 190)
        lw = int(W * 0.016)
        # trident (middle panel)
        x = 0.5 * W
        d.line([(x, 0.80 * H), (x, 0.26 * H)], fill=230, width=lw)
        d.arc([x - 0.085 * W, 0.30 * H, x + 0.085 * W, 0.50 * H], 0, 180, fill=230, width=lw)
        for s in (-1, 1):
            d.line([(x + s * 0.085 * W, 0.40 * H), (x + s * 0.085 * W, 0.24 * H)], fill=230, width=lw)
            d.polygon([(x + s * 0.085 * W - 0.022 * W, 0.26 * H), (x + s * 0.085 * W + 0.022 * W, 0.26 * H), (x + s * 0.085 * W, 0.19 * H)], fill=230)
        d.polygon([(x - 0.022 * W, 0.26 * H), (x + 0.022 * W, 0.26 * H), (x, 0.17 * H)], fill=230)
        # anchor (front panel)
        x = 0.235 * W
        d.line([(x, 0.30 * H), (x, 0.72 * H)], fill=220, width=lw)
        d.line([(x - 0.06 * W, 0.36 * H), (x + 0.06 * W, 0.36 * H)], fill=220, width=lw)
        d.ellipse([x - 0.025 * W, 0.24 * H, x + 0.025 * W, 0.30 * H], outline=220, width=int(lw * 0.7))
        d.arc([x - 0.085 * W, 0.52 * H, x + 0.085 * W, 0.74 * H], 0, 180, fill=220, width=lw)
        # steering oar (back panel)
        x = 0.765 * W
        d.line([(x - 0.03 * W, 0.26 * H), (x + 0.02 * W, 0.56 * H)], fill=220, width=lw)
        d.polygon([(x + 0.02 * W, 0.52 * H), (x + 0.075 * W, 0.60 * H), (x + 0.045 * W, 0.76 * H), (x - 0.005 * W, 0.70 * H), (x - 0.012 * W, 0.58 * H)], fill=220)
    emboss("Galerus", (1024, 1024), fn, 8.0)


def emb_breast():
    """The provocator's breastplate: a gorgon's head on a ground of scales, as on the Pompeii relief (Naples 6704).
    The head is no portrait: a round boss with eyes, brows and mouth pushed out, and locks like rays round it."""
    def fn(d, W, H):
        for row in range(12):
            y = (0.10 + 0.072 * row) * H
            for k in range(11):
                x = (0.08 + 0.085 * k + (0.0425 if row % 2 else 0.0)) * W
                d.arc([x - 0.0425 * W, y - 0.040 * H, x + 0.0425 * W, y + 0.040 * H], 0, 180, fill=150, width=int(H * 0.009))
        cx, cy, r = 0.5 * W, 0.5 * H, 0.185 * H
        for k in range(18):
            a = 2 * math.pi * (k + 0.5) / 18
            scroll(d, cx + 1.22 * r * math.cos(a), cy + 1.22 * r * math.sin(a), 0.19 * r, 1.1, int(H * 0.010), mirror=1 if k % 2 else -1, fill=200, start=a)
        d.ellipse([cx - 1.02 * r, cy - 1.02 * r, cx + 1.02 * r, cy + 1.02 * r], fill=40)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=150)
        d.ellipse([cx - 0.86 * r, cy - 0.90 * r, cx + 0.86 * r, cy + 0.82 * r], fill=195)
        for s in (-1, 1):
            d.ellipse([cx + s * 0.36 * r - 0.17 * r, cy - 0.22 * r - 0.10 * r, cx + s * 0.36 * r + 0.17 * r, cy - 0.22 * r + 0.10 * r], fill=250)
            d.arc([cx + s * 0.36 * r - 0.26 * r, cy - 0.52 * r, cx + s * 0.36 * r + 0.26 * r, cy - 0.12 * r], 200, 340, fill=250, width=int(H * 0.012))
        d.polygon([(cx - 0.10 * r, cy + 0.16 * r), (cx + 0.10 * r, cy + 0.16 * r), (cx, cy - 0.20 * r)], fill=245)
        d.rounded_rectangle([cx - 0.36 * r, cy + 0.34 * r, cx + 0.36 * r, cy + 0.50 * r], radius=0.07 * r, fill=250)
    emboss("Breast", (1024, 1024), fn, 8.0)


def emb_parma():
    """The hoplomachus's round bronze shield: between the model's two raised rings, a wreath of leaves; rays round
    the boss; a beaded edge."""
    def fn(d, W, H):
        c = 0.5 * W
        for k in range(44):
            a = 2 * math.pi * k / 44
            rr = 0.405 * W
            x, y = c + rr * math.cos(a), c + rr * math.sin(a)
            for s in (-1, 1):
                b = a + math.pi / 2 + s * 0.5
                d.line([(x, y), (x + 0.045 * W * math.cos(b) * 1.0, y + 0.045 * W * math.sin(b))], fill=200, width=int(W * 0.012))
        for k in range(120):
            a = 2 * math.pi * k / 120
            x, y = c + 0.475 * W * math.cos(a), c + 0.475 * W * math.sin(a)
            d.ellipse([x - 0.006 * W, y - 0.006 * W, x + 0.006 * W, y + 0.006 * W], fill=200)
        for k in range(20):
            a = 2 * math.pi * k / 20
            d.polygon([(c + 0.07 * W * math.cos(a - 0.1), c + 0.07 * W * math.sin(a - 0.1)), (c + 0.07 * W * math.cos(a + 0.1), c + 0.07 * W * math.sin(a + 0.1)),
                       (c + 0.135 * W * math.cos(a), c + 0.135 * W * math.sin(a))], fill=190)
        for k in range(16):
            a = 2 * math.pi * (k + 0.5) / 16
            rosette(d, c + 0.235 * W * math.cos(a), c + 0.235 * W * math.sin(a), 0.026 * W, 6, fill=190)
    emboss("Parma", (1024, 1024), fn, 8.0)


def kit():
    hammer()
    linen()
    quilt()
    leather()
    folds()
    wood()
    rope()
    hair()
    net()
    feather()
    emb_helmet()
    emb_greave()
    emb_belt()
    emb_galerus()
    emb_breast()
    emb_parma()


if "kit" in WHAT:
    kit()


# ---------------------------------------------------------------- painted shield faces (UV set 1 of the face)
OCHRE, RED, WHITE, BLACK, GREEN, BLUE, MADDER = (196, 150, 58), (150, 34, 26), (226, 218, 198), (30, 27, 26), (38, 78, 52), (36, 52, 92), (120, 30, 40)


def shield_surface():
    """What every painted board shares: the planks under the facing show as faint lines, the brush left ridges, use
    left knocks and scrapes. N, and M (R roughness, G where the paint is gone to the ground, B grime)."""
    S = 1024
    rng = np.random.default_rng(91)
    xs = np.mgrid[0:S, 0:S][1] / float(S)
    planks = np.zeros((S, S), np.float32)
    for k in range(1, 7):
        planks += np.exp(-((xs - k / 7.0 + 0.004 * fbm((S, S), 2.0, 92 + k, lo=1, hi=4)[:, :1]) / 0.0022) ** 2)
    brush = fbm((S, S), 1.4, 93, lo=6, hi=300, aniso=(0.06, 1.0)) * 0.5 + fbm((S, S), 1.4, 94, lo=6, hi=300, aniso=(1.0, 0.06)) * 0.25
    im = Image.new("L", (S * 2, S * 2), 0)
    dr = ImageDraw.Draw(im)
    for k in range(70):                                     # cuts and scrapes: mostly slanting down, as blows land
        x, y = rng.uniform(0, S * 2), rng.uniform(0, S * 2) ** 1.0
        a = rng.normal(1.1, 0.5) * (1 if rng.random() < 0.5 else -1)
        ln = rng.uniform(20, 240) * (1.6 if k % 6 == 0 else 1.0)
        dr.line([(x, y), (x + ln * math.cos(a), y + ln * math.sin(a))], fill=int(rng.uniform(120, 255)), width=int(rng.choice([1, 2, 2, 3, 5])))
    for k in range(40):                                     # chips, more of them towards the edges
        e = rng.random()
        x, y = (rng.uniform(0, S * 2), rng.choice([rng.uniform(0, 0.08), rng.uniform(0.92, 1.0)]) * S * 2) if e < 0.5 else (rng.choice([rng.uniform(0, 0.06), rng.uniform(0.94, 1.0)]) * S * 2, rng.uniform(0, S * 2))
        r = rng.uniform(4, 22)
        dr.ellipse([x - r, y - r * rng.uniform(0.5, 1.2), x + r, y + r * rng.uniform(0.5, 1.2)], fill=int(rng.uniform(150, 255)))
    cuts = np.asarray(im.resize((S, S), Image.LANCZOS), np.float32) / 255.0
    worn = np.clip(cuts * 1.4 + 0.5 * smooth(2.0, 2.7, fbm((S, S), 1.6, 95, lo=6, hi=90)), 0, 1)
    hgt = 0.10 * brush - 0.35 * planks - 0.8 * cuts
    save("T_Glad_ShieldSurf_N", normal_from(hgt, 5.0, wrap=False))
    grime = norm01(fbm((S, S), 2.4, 96, lo=1, hi=10))
    save("T_Glad_ShieldSurf_M", np.dstack([norm01(0.6 * brush + 0.4 * grime), worn, grime]))


def paint_shield(n, fn, w_mm, h_mm, size=(768, 1152)):
    """A face painted in tempera on the facing: flat colours, drawn at 3x. fn(d, X, Y, u) gets a drawing context and
    converters from millimetres (origin the middle, x right, y up) to pixels."""
    W, H = size
    sc = 3
    im = Image.new("RGB", (W * sc, H * sc), (0, 0, 0))
    d = ImageDraw.Draw(im)
    X = lambda mm: (0.5 + mm / w_mm) * W * sc
    Y = lambda mm: (0.5 - mm / h_mm) * H * sc
    u = lambda mm: mm / w_mm * W * sc                      # a length across
    fn(d, X, Y, u)
    im = im.resize((W, H), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255.0
    # the hand shows: colour a little uneven within each field, edges not ruled
    rng_n = fbm((H, W), 2.0, 100 + n, lo=1, hi=30)[..., None]
    a = np.clip(a * (1.0 + 0.045 * rng_n), 0, 1)
    save("T_Glad_Shield%d_C" % n, a, "RGB")


def rect(d, X, Y, x0, y0, x1, y1, **kw):
    d.rectangle([X(min(x0, x1)), Y(max(y0, y1)), X(max(x0, x1)), Y(min(y0, y1))], **kw)


def wreath(d, X, Y, u, cx, cy, rx, ry, colour, n=30, leaf=26):
    for k in range(n):
        a = 2 * math.pi * k / n
        px, py = cx + rx * math.cos(a), cy + ry * math.sin(a)
        for s in (-1, 1):
            b = a + math.pi / 2 + s * 0.55
            qx, qy = px + leaf * math.cos(b), py + leaf * math.sin(b)
            d.line([(X(px), Y(py)), (X(qx), Y(qy))], fill=colour, width=int(u(9)))
            d.ellipse([X(qx) - u(5), Y(qy) - u(5), X(qx) + u(5), Y(qy) + u(5)], fill=colour)


def star(d, X, Y, cx, cy, r, colour, points=8):
    pts = []
    for k in range(points * 2):
        a = math.pi * k / points
        rr = r if k % 2 == 0 else r * 0.42
        pts.append((X(cx + rr * math.sin(a)), Y(cy + rr * math.cos(a))))
    d.polygon(pts, fill=colour)


def crescent(d, X, Y, u, cx, cy, r, colour, ground, up=True):
    d.ellipse([X(cx - r), Y(cy + r), X(cx + r), Y(cy - r)], fill=colour)
    o = r * 0.38 * (1 if up else -1)
    d.ellipse([X(cx - r * 0.82), Y(cy + o + r * 0.82), X(cx + r * 0.82), Y(cy + o - r * 0.82)], fill=ground)


def shields():
    shield_surface()
    Wm, Hm = 640.0, 1020.0                                  # the murmillo's scutum, mm

    def s0(d, X, Y, u):
        # red, a yellow border and a yellow laurel wreath round the boss, yellow bars along the spine's ends
        rect(d, X, Y, -400, -600, 400, 600, fill=RED)
        rect(d, X, Y, -290, -480, 290, 480, outline=OCHRE, width=int(u(22)))
        rect(d, X, Y, -262, -452, 262, 452, outline=OCHRE, width=int(u(6)))
        wreath(d, X, Y, u, 0, 0, 150, 200, OCHRE)
        for s in (-1, 1):
            for k in range(4):
                y = s * (290 + 42 * k)
                d.line([(X(-90 + 14 * k), Y(y)), (X(0), Y(y + s * 30)), (X(90 - 14 * k), Y(y))], fill=OCHRE, width=int(u(9)))
    paint_shield(0, s0, Wm, Hm)

    def s1(d, X, Y, u):
        # the Borghese mosaic's shield: dark green, a net of red and yellow lines, a red and yellow lozenge in the middle
        rect(d, X, Y, -400, -600, 400, 600, fill=GREEN)
        for k in range(-12, 13):
            c = RED if k % 2 else OCHRE
            d.line([(X(-320 + 0), Y(k * 110 - 320)), (X(320), Y(k * 110 + 320))], fill=c, width=int(u(7)))
            d.line([(X(-320), Y(k * 110 + 320)), (X(320), Y(k * 110 - 320))], fill=c, width=int(u(7)))
        d.polygon([(X(0), Y(250)), (X(165), Y(0)), (X(0), Y(-250)), (X(-165), Y(0))], fill=RED)
        d.polygon([(X(0), Y(200)), (X(132), Y(0)), (X(0), Y(-200)), (X(-132), Y(0))], outline=OCHRE, width=int(u(12)))
        rect(d, X, Y, -300, -490, 300, 490, outline=OCHRE, width=int(u(16)))
    paint_shield(1, s1, Wm, Hm)

    def s2(d, X, Y, u):
        # yellow ochre, a red border, red crescents and stars above and below the boss
        rect(d, X, Y, -400, -600, 400, 600, fill=OCHRE)
        rect(d, X, Y, -292, -482, 292, 482, outline=RED, width=int(u(26)))
        for s in (-1, 1):
            crescent(d, X, Y, u, 0, s * 300, 95, RED, OCHRE, up=s > 0)
            for x in (-175, 175):
                star(d, X, Y, x, s * 300, 46, RED)
            star(d, X, Y, 0, s * 130, 30, BLACK, 6)
        d.ellipse([X(-150), Y(110), X(150), Y(-110)], outline=RED, width=int(u(12)))
    paint_shield(2, s2, Wm, Hm)

    def s3(d, X, Y, u):
        # white, a running red wave border, a red ansate tablet round the boss, black thunderbolt zigzags
        rect(d, X, Y, -400, -600, 400, 600, fill=WHITE)
        rect(d, X, Y, -296, -486, 296, 486, outline=MADDER, width=int(u(10)))
        for k in range(26):
            y = -450 + 36 * k
            for x, s in ((-268, 1), (268, -1)):
                d.arc([X(x - 20), Y(y + 18), X(x + 20), Y(y - 18)], 90 if s > 0 else 270, 270 if s > 0 else 90, fill=MADDER, width=int(u(7)))
        rect(d, X, Y, -170, -120, 170, 120, fill=MADDER)
        for s in (-1, 1):
            d.polygon([(X(s * 170), Y(70)), (X(s * 235), Y(120)), (X(s * 235), Y(-120)), (X(s * 170), Y(-70))], fill=MADDER)
            pts = [(X(0), Y(s * 150))]
            for k in range(1, 7):
                pts.append((X((34 if k % 2 else -34)), Y(s * (150 + 48 * k))))
            d.line(pts, fill=BLACK, width=int(u(11)), joint="curve")
            d.polygon([(X(-26), Y(s * 440)), (X(26), Y(s * 440)), (X(0), Y(s * 480))], fill=BLACK)
    paint_shield(3, s3, Wm, Hm)

    def s4(d, X, Y, u):
        # blue-black, white border, a white saltire with yellow rosettes in the quarters
        rect(d, X, Y, -400, -600, 400, 600, fill=BLUE)
        rect(d, X, Y, -292, -482, 292, 482, outline=WHITE, width=int(u(18)))
        d.line([(X(-285), Y(475)), (X(285), Y(-475))], fill=WHITE, width=int(u(20)))
        d.line([(X(-285), Y(-475)), (X(285), Y(475))], fill=WHITE, width=int(u(20)))
        for x, y in ((0, 300), (0, -300), (-185, 0), (185, 0)):
            star(d, X, Y, x, y, 52, OCHRE, 6)
            d.ellipse([X(x - 14), Y(y + 14), X(x + 14), Y(y - 14)], fill=RED)
        d.ellipse([X(-130), Y(130), X(130), Y(-130)], fill=BLUE, outline=WHITE, width=int(u(12)))
    paint_shield(4, s4, Wm, Hm)

    def s5(d, X, Y, u):
        # the thraex's small shield: red, concentric yellow frames, a white star-wreath in the middle
        rect(d, X, Y, -400, -400, 400, 400, fill=MADDER)
        for k, c in ((0, OCHRE), (1, WHITE), (2, OCHRE)):
            rect(d, X, Y, -232 + 34 * k, -260 + 34 * k, 232 - 34 * k, 260 - 34 * k, outline=c, width=int(u(9)))
        wreath(d, X, Y, u, 0, 0, 105, 105, WHITE, n=20, leaf=20)
        for x in (-1, 1):
            for y in (-1, 1):
                star(d, X, Y, x * 150, y * 172, 30, OCHRE, 6)
    paint_shield(5, s5, 520.0, 580.0, (896, 1024))


# ---------------------------------------------------------------- skin
def noise3(p, freq, seed):
    """Value noise in space (metres): the same on both sides of a seam between two textures."""
    q = p * freq
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    def h(ix, iy, iz):
        n = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 144665) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0
    out = 0.0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                w = (f[..., 0] if dx else 1 - f[..., 0]) * (f[..., 1] if dy else 1 - f[..., 1]) * (f[..., 2] if dz else 1 - f[..., 2])
                out = out + w * h(i[..., 0] + dx, i[..., 1] + dy, i[..., 2] + dz)
    return out * 2.0 - 1.0


def fill_holes(a, got):
    """Texels off the mesh take the nearest texel's value (so mip maps do not bleed black along the seams)."""
    from scipy import ndimage
    idx = ndimage.distance_transform_edt(~got, return_distances=False, return_indices=True)
    return a[idx[0], idx[1]]


def seg_dist(p, a, b):
    a, b = np.array(a, np.float32), np.array(b, np.float32)
    ab = b - a
    t = np.clip(((p - a) @ ab) / float(ab @ ab), 0, 1)
    return np.linalg.norm(p - (a + t[..., None] * ab), axis=-1), t


def skin_tone(pos):
    """The body's colour as a function of place (linear-ish sRGB factors round 1): blotchy at three scales, a touch
    redder in the blotches. Used by the body's texture and by the head's below the neck: the two meet on the chest."""
    m = 0.045 * noise3(pos, 9.0, 1) + 0.035 * noise3(pos, 35.0, 2) + 0.022 * noise3(pos, 140.0, 3)
    red = np.clip(noise3(pos, 22.0, 4), 0, 1)
    return np.stack([1.0 + m + 0.035 * red, 1.0 + m - 0.008 * red, 1.0 + m - 0.016 * red], -1)


def skin():
    """The gladiators' skin, in the MetaHuman head and body UVs, from the maps blender/gladiator_kit/body.py leaves
    (what each texel is on the body) and the face of assets/emperor/textures (the project's own bake of the
    Lee Perry-Smith head scan, CC BY 3.0; see reference/sources.md):
      T_Glad_Head_BC   that face, its colour below the neck's root run into the body's (the head's mesh reaches
                       down onto the chest and shoulders, and there the two skins must be one)
      T_Glad_Head_R    its roughness, likewise
      T_Glad_Head_M    R cropped hair on the scalp, G beard and moustache growth, B a scar, A 1 minus how near the
                       join with the body is
      T_Glad_Body_BC   the body: one tone (the neck's), blotched; nipples, navel, knuckles, elbows and knees
      T_Glad_Body_M    R body hair, G where sweat stands, B scars (two sets: 0.5 and 1.0), A as the head's
    The tone here is one man's; each fighter's own is a tint in his material (AGhostGladiator::SetLook)."""
    S = 2048
    src = os.path.join(ROOT, "assets", "emperor", "textures")
    Image.MAX_IMAGE_PIXELS = None
    face = np.asarray(Image.open(os.path.join(src, "T_GuardA_Head_BC.png")).convert("RGB").resize((S, S), Image.LANCZOS), np.float32) / 255.0
    rough = np.asarray(Image.open(os.path.join(src, "T_Head_R.png")).convert("L").resize((S, S), Image.LANCZOS), np.float32) / 255.0
    hd = np.load(os.path.join(MAPS, "head.npz"))
    bd = np.load(os.path.join(MAPS, "body.npz"))
    hp, hn, hg = hd["pos"], hd["nrm"], hd["got"]
    bp, bn, bg = bd["pos"], bd["nrm"], bd["got"]
    # the tone: the face texture's own, on the neck under the jaw
    neck = hg & (hp[..., 2] > 1.47) & (hp[..., 2] < 1.50) & (hn[..., 1] < -0.3)
    tone = face[neck].mean(0)
    print("skin tone (sRGB 0..1)", tone.round(3))

    # ---- head
    z = hp[..., 2]
    join = smooth(1.445, 1.485, z)                           # 0 on chest and shoulders, 1 from the neck up
    def sunned(pos, nrm):
        """One skin either side of the join: the tone, and darker where it faces the sun above the waist."""
        up = smooth(0.2, 0.9, nrm[..., 2]) * (pos[..., 2] > 1.2) * 0.9
        return tone * skin_tone(pos) * (1 + up[..., None] * (np.array((0.90, 0.86, 0.84), np.float32) - 1))
    body_like = sunned(hp, hn)
    bc = face * join[..., None] + body_like * (1 - join[..., None])
    # hair: above a hairline that runs from the forehead down in front of the ear, over it, and round the nape
    yc = -0.012
    phi = np.degrees(np.arctan2(np.abs(hp[..., 0]), -(hp[..., 1] - yc)))            # 0 the face, 180 the back
    knots = np.array([0, 28, 50, 68, 80, 86, 100, 108, 135, 180], np.float32)
    line = np.array([1.686, 1.688, 1.690, 1.662, 1.618, 1.640, 1.642, 1.598, 1.572, 1.562], np.float32)
    zl = np.interp(phi, knots, line) + 0.004 * noise3(hp, 60.0, 11) + 0.002 * noise3(hp, 240.0, 12)
    grain = norm01(fbm((S, S), 0.6, 13, lo=40, hi=1000))
    dens = smooth(-0.002, 0.012, z - zl)
    ear = (np.abs(hp[..., 0]) > 0.0805) & (z < 1.645) & (z > 1.55)
    dens = np.where(ear, 0.0, dens)
    hair_m = np.clip(dens * (0.72 + 0.56 * grain), 0, 1)
    # beard growth: jaw, chin, upper lip and the neck under the jaw; not the lips
    front = -(hp[..., 1] - yc)
    lips = np.exp(-(((hp[..., 0]) / 0.027) ** 2 + ((z - 1.558) / 0.0085) ** 2)) * (front > 0.08)
    jaw_top = 1.598 - 0.030 * smooth(0.0, 0.055, np.abs(hp[..., 0])) + 0.050 * smooth(0.055, 0.080, np.abs(hp[..., 0]))
    beard = smooth(0.0, 0.012, jaw_top - z) * smooth(1.488, 1.512, z) * (phi < 100) * (1 - np.clip(lips * 1.6, 0, 1))
    beard = np.where(ear, 0.0, beard) * smooth(100, 84, phi)
    beard_m = np.clip(beard * (0.6 + 0.8 * grain), 0, 1)
    # a scar: across the left cheekbone
    d1, t1 = seg_dist(hp, (0.046, -0.098, 1.612), (0.064, -0.080, 1.588))
    scar = (1 - smooth(0.0006, 0.0019, d1 + 0.0006 * noise3(hp, 300.0, 14))) * np.maximum(np.sin(np.pi * np.clip(t1, 0, 1)), 0.0) ** 0.5
    save("T_Glad_Head_BC", fill_holes(bc, hg), "RGB")
    save("T_Glad_Head_R", fill_holes(rough * join + 0.60 * (1 - join), hg))
    save("T_Glad_Head_M", fill_holes(np.dstack([hair_m, beard_m, scar, join]), hg), "RGBA")

    # ---- body
    x, y, z = bp[..., 0], bp[..., 1], bp[..., 2]
    ax = np.abs(x)
    col = sunned(bp, bn)
    def tint(mask, rgb):
        nonlocal col
        col = col * (1 + mask[..., None] * (np.array(rgb, np.float32) - 1))
    # nipples and navel (a man's: small, a little darker than the skin; the larger, darker discs before read as a
    # woman's in the film's close shots)
    for s in (1, -1):
        d = np.where(bn[..., 1] < 0, np.sqrt((x - s * 0.104) ** 2 + (z - 1.268) ** 2), 1.0)
        tint((1 - smooth(0.006, 0.011, d + 0.0015 * noise3(bp, 400.0, 21))) * (z > 1.2), (0.80, 0.68, 0.66))
        tint((1 - smooth(0.0, 0.0035, d)) * (z > 1.2), (0.88, 0.80, 0.80))
    dn = np.where(bn[..., 1] < 0, np.sqrt(x ** 2 + ((z - 1.063) * 0.8) ** 2), 1.0)
    tint(1 - smooth(0.002, 0.010, dn), (0.62, 0.52, 0.50))
    # blood nearer the surface: knuckles, elbows, knees, heels; palms and soles paler
    hands = (ax > 0.40) & (z < 0.95)
    tint(hands * smooth(0.2, 1.0, noise3(bp, 110.0, 22)) * 0.5, (1.06, 0.90, 0.88))
    for s in (1, -1):
        for c, r, k in (((s * 0.365, 0.03, 1.165), 0.045, 0.5), ((s * 0.105, -0.035, 0.50), 0.055, 0.45), ((s * 0.10, 0.045, 0.045), 0.05, 0.35)):
            d = np.linalg.norm(bp - np.array(c, np.float32), axis=-1)
            tint((1 - smooth(r * 0.3, r, d)) * k, (1.05, 0.88, 0.85))
    sole = (z < 0.03) & (bn[..., 2] < -0.4)
    tint(sole.astype(np.float32), (1.12, 1.02, 0.98))
    # the sun: shoulders, upper back, forearms and the tops of the thighs darker; inner arm and inner thigh paler
    upfacing = smooth(0.2, 0.9, bn[..., 2])
    inner_thigh = (z > 0.55) & (z < 0.95) & (ax < 0.07)
    tint(inner_thigh.astype(np.float32) * 0.6, (1.07, 1.06, 1.05))
    # hair: chest, the line down the belly, forearms, shins and calves, thighs (thinner), armpits; nothing on palms,
    # soles, nipples
    grain = norm01(fbm((S, S), 0.7, 23, lo=30, hi=1000))
    frontf = smooth(0.1, 0.7, -bn[..., 1])
    chest = frontf * smooth(1.19, 1.25, z) * smooth(1.40, 1.33, z) * smooth(0.17, 0.11, ax) * (0.6 + 0.4 * smooth(0.10, 0.02, ax))
    belly = frontf * smooth(0.95, 1.00, z) * smooth(1.24, 1.14, z) * np.exp(-(ax / (0.018 + 0.03 * smooth(1.10, 0.96, z))) ** 2)
    arm_t = np.clip((ax - 0.20) / 0.30, 0, 1)                # 0 at the shoulder, 1 at the wrist (A pose)
    forearm = smooth(0.42, 0.58, arm_t) * smooth(1.02, 0.94, arm_t) * (ax > 0.2) * (z > 0.85) * (0.45 + 0.55 * smooth(-0.2, 0.6, bn[..., 2] * 0.5 - bn[..., 1] * 0.5 + np.sign(x) * bn[..., 0] * 0.5))
    legs = (z < 0.90) * (ax < 0.25) * (z > 0.09)
    shin = legs * smooth(0.10, 0.16, z) * smooth(0.50, 0.42, z) * 0.9
    thigh = legs * smooth(0.52, 0.60, z) * smooth(0.90, 0.80, z) * 0.45 * (1 - 0.6 * inner_thigh)
    pit = np.exp(-(((ax - 0.185) / 0.03) ** 2 + ((z - 1.305) / 0.04) ** 2 + ((y - 0.01) / 0.05) ** 2)) * (ax > 0.12)
    patch = 0.75 + 0.5 * noise3(bp, 18.0, 24)
    hair_b = np.clip((0.85 * chest + 0.8 * belly + 0.7 * forearm + shin + thigh) * patch + 1.2 * pit, 0, 1) * (0.5 + 1.0 * grain)
    hair_b = np.clip(hair_b, 0, 1)
    # sweat: where it runs and stands (brow of the chest, breastbone, shoulders, small of the back, upper arms), beaded
    beads = smooth(0.62, 0.9, norm01(fbm((S, S), 0.9, 25, lo=60, hi=500)))
    back = smooth(0.2, 0.8, bn[..., 1])
    wet = np.clip(0.55 * smooth(1.05, 1.30, z) * (ax < 0.24) + 0.35 * upfacing + 0.4 * back * np.exp(-(ax / 0.05) ** 2) * smooth(0.98, 1.1, z), 0, 1)
    wet = np.clip(wet * (0.65 + 0.35 * noise3(bp, 14.0, 26)) + 0.5 * beads * wet, 0, 1)
    # scars, two sets, thin and pale: A (0.5) right forearm and left thigh, B (1.0) left shoulder and right ribs
    def scars(segs, seed):
        m = np.zeros((S, S), np.float32)
        for a, b_, w in segs:
            d, t = seg_dist(bp, a, b_)
            m = np.maximum(m, (1 - smooth(w * 0.4, w * 1.6, d + w * 0.5 * noise3(bp, 260.0, seed))) * np.sin(np.pi * np.clip(t, 0.02, 0.98)) ** 0.6)
        return m
    sa = scars([((-0.375, -0.035, 1.150), (-0.425, -0.030, 1.085), 0.0012), ((0.135, -0.075, 0.760), (0.165, -0.050, 0.690), 0.0014)], 27)
    sb = scars([((0.170, -0.060, 1.400), (0.215, -0.035, 1.372), 0.0013), ((-0.150, -0.075, 1.180), (-0.168, -0.045, 1.125), 0.0012),
                ((0.155, 0.085, 1.250), (0.105, 0.110, 1.215), 0.0011)], 28)
    # one channel for both sets: set A in 0.25..0.5, set B in 0.75..1 (the material tells them apart at 0.625)
    scar_b = np.where(sb > 0.2, 0.75 + 0.25 * smooth(0.2, 0.6, sb), np.where(sa > 0.2, 0.25 + 0.25 * smooth(0.2, 0.6, sa), 0.0))
    join_b = np.where(z > 1.36, smooth(0.0, 0.06, dist_to_join(bp, hp, hg)), 1.0)
    save("T_Glad_Body_BC", fill_holes(col, bg), "RGB")
    save("T_Glad_Body_M", fill_holes(np.dstack([hair_b, wet, scar_b, join_b]), bg), "RGBA")


def dist_to_join(bp, hp, hg):
    """How far each body texel is from the head's skin (metres): the head mesh's lower edge is the join."""
    from scipy.spatial import cKDTree
    edge = hp[hg & (hp[..., 2] < 1.47)][::7]
    d, _ = cKDTree(edge).query(bp.reshape(-1, 3), k=1, distance_upper_bound=0.12)
    return np.minimum(d, 0.12).reshape(bp.shape[:2]).astype(np.float32)


if "shields" in WHAT:
    shields()
if "skin" in WHAT:
    skin()

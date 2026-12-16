"""The ruin's brick facing (opus latericium), drawn as a tiling texture set in ambientCG's layout:
assets/textures/Latericium_4K/Latericium_4K-JPG_{Color,Roughness,NormalDX}.jpg, 4096 px over 300 cm.

Roman wall bricks are long and thin and laid with thick joints, unlike any brick texture to hand: Hadrianic
facing in Rome is courses of bricks 3.5-4.5 cm high with mortar joints 1.5-2.5 cm, face lengths of 16-42 cm
(the bricks are triangles broken from square tiles, so their faces vary), a module of about 6 cm a course
(estimate, from the photographs in reference/sources.md, "Temple of Venus and Roma today"). Here: fired colours from orange-red to yellow-ochre with a few dark
over-fired ones, weathered round edges, mortar eroded back from the face, a few bricks lost, and the stains of
two thousand years at the scale of the tile: soot-blackened and lime-washed patches (the material repeats the
texture at seven times its size for the larger variation). Deterministic. Run: uv run --with numpy --with pillow
python -I tools/latericium_texture.py"""
import os
import numpy as np
from PIL import Image

N, CM = 4096, 300.0                     # pixels across, centimetres across
PX = N / CM
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "textures", "Latericium_4K")
rng = np.random.default_rng(1932)


def fbm(scale_cm, octaves=4, seed=0, tall=1.0):
    """Periodic noise, about `scale_cm` across its largest features, zero mean, unit spread; `tall` times as
    long up and down as across (runs)."""
    r = np.random.default_rng(seed)
    f = (np.fft.fftfreq(N)[:, None] * tall) ** 2 + np.fft.fftfreq(N)[None, :] ** 2
    f = np.sqrt(f) * PX                      # cycles per cm
    out = np.zeros((N, N), np.float32)
    amp = 1.0
    for k in range(octaves):
        c = 1.0 / (scale_cm / 2 ** k)
        band = np.exp(-((f - c) / (c * .6)) ** 2)
        spec = np.fft.fft2(r.standard_normal((N, N)).astype(np.float32)) * band
        n = np.real(np.fft.ifft2(spec)).astype(np.float32)
        out += amp * n / (n.std() + 1e-9)
        amp *= .5
    return out / out.std()


def courses():
    """Course rows: (top, brick height, joint height) in pixels, summing to N exactly."""
    hs = []
    while sum(b + j for b, j in hs) < CM - 3:
        hs.append((rng.uniform(3.4, 4.6), rng.uniform(1.3, 2.1)))
    k = CM / sum(b + j for b, j in hs)
    rows, y = [], 0.0
    for b, j in hs:
        rows.append((y * PX, b * k * PX, j * k * PX))
        y += (b + j) * k
    return rows


def main():
    os.makedirs(OUT, exist_ok=True)
    yy = np.arange(N)
    xx = np.arange(N, dtype=np.float32)
    brick_id = np.full((N, N), -1, np.int32)
    edge = np.zeros((N, N), np.float32)          # distance to the brick's edge, cm (0 in the mortar)
    nid = 0
    for top, bh, jh in courses():
        lengths = []
        while sum(lengths) < CM:
            lengths.append(rng.uniform(16, 42))
        joints = rng.uniform(.8, 1.6, len(lengths))
        k = CM / sum(lengths)
        ends = np.cumsum(np.array(lengths) * k) * PX
        starts = np.concatenate([[0.0], ends[:-1]]) + joints * PX
        shift = rng.uniform(0, N)
        x = (xx + shift) % N
        idx = np.searchsorted(ends, x, side="right").clip(0, len(ends) - 1)
        inside = x >= starts[idx]
        dx = np.minimum(x - starts[idx], ends[idx] - x) / PX
        r0, r1 = int(round(top)), int(round(top + bh))
        for r in range(r0, min(r1, N)):
            dy = min(r - top, top + bh - r) / PX
            row_edge = np.where(inside, np.minimum(dx, dy), 0.0)
            brick_id[r] = np.where(inside, nid + idx, -1)
            edge[r] = row_edge
        nid += len(ends)
    # the bricks: fired colours, a few lost, edges chipped irregularly
    pal = np.array([(.60, .30, .19), (.66, .38, .23), (.72, .47, .29), (.76, .56, .36), (.52, .27, .18), (.40, .22, .16)], np.float32)
    weight = np.array([.24, .26, .2, .12, .12, .06])
    pick = rng.choice(len(pal), nid, p=weight)
    mix = rng.uniform(0, 1, nid)
    other = rng.choice(len(pal), nid, p=weight)
    colours = pal[pick] * (1 - mix[:, None] * .5) + pal[other] * (mix[:, None] * .5)
    colours *= rng.uniform(.88, 1.1, (nid, 1))
    lost = rng.random(nid) < .035
    medium = fbm(6.0, 3, seed=1)
    fine = fbm(.5, 3, seed=2)
    large = fbm(45.0, 3, seed=3, tall=3.0)
    huge = fbm(160.0, 2, seed=4)
    is_brick = brick_id >= 0
    bid = np.where(is_brick, brick_id, 0)
    chipped = edge - .2 * np.abs(medium) - .1 * fine
    face = is_brick & (chipped > 0) & ~lost[bid]
    # height (cm): brick faces proud, worn round at the edges; mortar eroded back; lost bricks a pocket
    h = np.where(face, .9 - .9 * np.exp(-np.clip(chipped, 0, None) / .35) + .05 * fine, -.45 + .12 * medium + .06 * fine)
    h = np.where(is_brick & lost[bid], -1.6 + .2 * medium, h)
    # colour
    mortar = np.array((.54, .48, .42), np.float32)
    col = np.where(face[..., None], colours[bid], mortar[None, None, :] * (1 + .10 * fine[..., None] + .06 * medium[..., None]))
    col = np.where(face[..., None], col * (1 + .10 * fine[..., None] + .05 * medium[..., None]), col)
    core = np.array((.50, .44, .38), np.float32) * (1 + .25 * medium[..., None] + .15 * fine[..., None])
    col = np.where((is_brick & lost[bid])[..., None], core * .7, col)       # the bedding behind a lost brick
    soot = np.clip((large + .6 * huge - .6) / 1.4, 0, 1) ** 1.3          # blackened runs and patches
    lime = np.clip((-large + .4 * huge - 1.1) / 1.0, 0, 1)                # lime-washed, salt-whitened ones
    col = col * (1 - .4 * soot[..., None]) + lime[..., None] * (np.array((.74, .70, .64)) - col) * .4
    col *= (1 + .07 * huge)[..., None]
    col *= np.where(h < 0, .82, 1.0)[..., None]                           # the joints in shade of the faces
    srgb = np.clip(col, 0, 1) ** (1 / 2.2)
    Image.fromarray((srgb * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, "Latericium_4K-JPG_Color.jpg"), quality=92)
    rough = np.where(face, .80 + .06 * fine, .95) + .04 * soot
    Image.fromarray((np.clip(rough, 0, 1) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, "Latericium_4K-JPG_Roughness.jpg"), quality=92)
    # DirectX normal map: +Y down the picture
    k = .6 * PX / 2                                                        # slope per cm, softened a little
    dhdx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * k
    dhdy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * k
    n = np.stack([-dhdx, -dhdy, np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    Image.fromarray(((n * .5 + .5) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, "Latericium_4K-JPG_NormalDX.jpg"), quality=95)
    print("written", OUT, "bricks", nid, "lost", int(lost.sum()))


main()

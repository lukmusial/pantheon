"""The ghost crowd's image atlas: assets/crowd/atlas.png, 32 x 32 cells of 128 px, two channels used.

Cell i = (kind * 8 + view) * 16 + frame, row i // 32, column i % 32 (kinds and frames: blender/
crowd_figures.py). View v shows the figure from a camera v * 45 degrees round from its front towards its
right. A cell covers the card: CARD_W wide, from CARD_Z0 to CARD_Z1 above the seat (metres).

Each figure is mist, as the arena ghosts are (material_lib.GHOST_MIST_HLSL): its capsules melt into
one shape by a smooth minimum, the mist is densest in a shell under the surface and thinner inside, a
faint halo surrounds it, and noise erodes the edge. Rays are marched through it in parallel views
(a card is small), on the graphics card through torch.

Red is the mist's opacity, 1 - exp(-density along the ray). Green is the edge glow where the ray first
meets the figure's surface, (1 - |n.v|)^2.2 as the near ghosts' glass has it (build_scene.
near_ghost_material): bright at the outline and where the body turns away, so a far spectator reads as
an outlined figure against sunlit marble, and hands over to its mesh without a change of look.

    tools/polychromy_venv/bin/python tools/crowd_atlas.py            the atlas, and atlas_sheet.png to look at
    tools/polychromy_venv/bin/python tools/crowd_atlas.py --sheet    only the sheet (frame 0 of every kind and view)
"""
import math
import os
import sys
import time

import numpy as np
import torch
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "blender"))
import crowd_figures as F  # noqa: E402

CELL, GRID, VIEWS = 128, 32, 8
CARD_W, CARD_Z0, CARD_Z1 = 1.3, -0.5, 1.6
SUPER = 2                       # rays per pixel along each side
# the mist, in metres (the arena ghosts' values, in cm there, made a little denser and crisper: a
# spectator is small on screen)
BLEND, SOFT, SHELL, HOLLOW, HALO, HALO_REACH, EDGE_NOISE, NOISE_SCALE, DENSITY = \
    0.05, 0.035, 0.045, 0.28, 0.10, 0.10, 0.025, 9.0, 3.2
PAD = HALO_REACH + EDGE_NOISE
STEP_M = 0.01                   # march step (m)
DEV = torch.device("mps" if torch.backends.mps.is_available() else "cpu")


def frac(x):
    """HLSL's frac (torch.frac keeps the sign of negative numbers)."""
    return x - torch.floor(x)


def hash3(p):
    p = frac(p * 0.3183099 + 0.1) * 17.0
    return frac(p[..., 0] * p[..., 1] * p[..., 2] * (p[..., 0] + p[..., 1] + p[..., 2]))


def noise(x):
    i = torch.floor(x)
    f = x - i
    f = f * f * (3.0 - 2.0 * f)

    def h(dx, dy, dz):
        return hash3(i + torch.tensor((dx, dy, dz), device=x.device, dtype=x.dtype))
    a = torch.lerp(torch.lerp(h(0, 0, 0), h(1, 0, 0), f[..., 0]), torch.lerp(h(0, 1, 0), h(1, 1, 0), f[..., 0]), f[..., 1])
    b = torch.lerp(torch.lerp(h(0, 0, 1), h(1, 0, 1), f[..., 0]), torch.lerp(h(0, 1, 1), h(1, 1, 1), f[..., 0]), f[..., 1])
    return torch.lerp(a, b, f[..., 2])


def fbm(x):
    return 0.62 * noise(x) + 0.38 * noise(x * 2.17 + 11.3)


def body_distance(p, caps):
    """Smooth union of tapered capsules (the shader's Cone and SMin). p (..., 3); caps (P, 8)."""
    d = None
    for c in caps:
        a, b, ra, rb = c[0:3], c[3:6], c[6], c[7]
        ab = b - a
        h = torch.clamp(((p - a) * ab).sum(-1) / torch.clamp((ab * ab).sum(), min=1e-6), 0.0, 1.0)
        e = torch.linalg.norm(p - a - ab * h[..., None], dim=-1) - (ra + (rb - ra) * h)
        if d is None:
            d = e
        else:
            k = torch.clamp(0.5 + 0.5 * (e - d) / BLEND, 0.0, 1.0)
            d = torch.lerp(e, d, k) - BLEND * k * (1.0 - k)
    return d


def render(kind, frame, views):
    """Mist opacity of one figure from several views: a list of (CELL, CELL) numpy arrays.

    Every view's rays are marched together in even, jittered steps of STEP_M through the slab the figure
    fills (sphere tracing stalled on rays that graze a surface, between the knees or along the feet)."""
    figure = F.capsules(kind, frame)
    caps = torch.tensor([(*a, *b, ra, rb) for a, b, ra, rb in figure], device=DEV, dtype=torch.float32)
    n = CELL * SUPER
    u = (torch.arange(n, device=DEV, dtype=torch.float32) + 0.5) / n
    zz, xx = torch.meshgrid(CARD_Z1 - u * (CARD_Z1 - CARD_Z0), (u - 0.5) * CARD_W, indexing="ij")
    up = torch.tensor((0.0, 0.0, 1.0), device=DEV)
    origins, dirs, near, depth = [], [], [], []
    for v in views:
        a = 2 * math.pi * v / VIEWS
        d = (math.sin(a), math.cos(a), 0.0)                                     # towards the camera
        right = torch.tensor((-math.cos(a), math.sin(a), 0.0), device=DEV)     # the camera's right: cross(-d, up)
        along = [F.dot(p, d) for c in figure for p in c[:2]]
        radius = max(max(c[2], c[3]) for c in figure) + PAD
        front, back = max(along) + radius, min(along) - radius
        origins.append(right * xx[..., None] + up * zz[..., None] + torch.tensor(d, device=DEV) * front)
        dirs.append(torch.tensor(d, device=DEV))
        depth.append(front - back)
    steps = int(math.ceil(max(depth) / STEP_M))
    origin = torch.stack(origins)                                               # (V, n, n, 3)
    ray = -torch.stack(dirs)[:, None, None, :]
    step = (torch.tensor(depth, device=DEV) / steps)[:, None, None]
    gen = torch.Generator(device="cpu").manual_seed(kind * 1000 + frame)
    t = torch.rand(origin.shape[:3], generator=gen).to(DEV) * step
    tau = torch.zeros(origin.shape[:3], device=DEV)
    hit = torch.zeros(origin.shape[:3], dtype=torch.bool, device=DEV)
    first = torch.zeros(origin.shape, device=DEV)
    for _ in range(steps):
        p = origin + ray * t[..., None]
        bd = body_distance(p, caps)
        new = (~hit) & (bd < 0.0)
        first = torch.where(new[..., None], p, first)
        hit = hit | new
        wide = fbm(p * (NOISE_SCALE * 0.4) + 3.1)
        edge = bd + (fbm(p * NOISE_SCALE) - 0.5) * 2.0 * EDGE_NOISE
        outer = torch.clamp(0.5 - edge / SOFT, 0.0, 1.0)
        outer = outer * outer * (3.0 - 2.0 * outer)
        deep = torch.clamp((-edge - SHELL) / (SHELL * 1.5), 0.0, 1.0)
        field = outer * (1.0 + (HOLLOW - 1.0) * deep) * (0.75 + 0.25 * wide)
        halo = torch.clamp(1.0 - torch.clamp(edge, min=0.0) / HALO_REACH, 0.0, 1.0)
        tau = tau + torch.maximum(field, HALO * halo * halo) * DENSITY * step
        t = t + step
    alpha = (1.0 - torch.exp(-tau)).reshape(len(views), CELL, SUPER, CELL, SUPER).mean(dim=(2, 4))
    # the surface's normal where each ray first met it, by central differences
    e = 0.004
    grad = torch.stack([body_distance(first + torch.tensor(o, device=DEV) * e, caps) -
                        body_distance(first - torch.tensor(o, device=DEV) * e, caps)
                        for o in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))], dim=-1)
    facing = (torch.nn.functional.normalize(grad, dim=-1) * ray).sum(-1).abs()
    rim = torch.where(hit, (1.0 - facing).clamp(0.0, 1.0) ** 2.2, torch.zeros_like(facing))
    rim = rim.reshape(len(views), CELL, SUPER, CELL, SUPER).mean(dim=(2, 4))
    return list(torch.stack((alpha, rim), dim=-1).cpu().numpy())


def sheet(path, frames=(0,)):
    """Every kind (rows) from every view (columns), on dark grey, larger, to judge the shapes."""
    rows = [np.concatenate(render(k, f, range(VIEWS)), axis=1) for k in range(F.KINDS) for f in frames]
    img = np.concatenate(rows, axis=0)
    # as the cards show it: a faint veil with glowing edges, over warm grey stone
    a, rim = img[..., 0], img[..., 1]
    op = np.clip(a * 1.6, 0, 1) * (0.25 + 0.75 * rim)
    glow = op[..., None] * np.array((0.66, 0.80, 1.0)) * (0.4 + 1.6 * rim[..., None])
    stone = np.array((0.62, 0.58, 0.52))
    pic = Image.fromarray((np.clip(glow + (1 - op[..., None]) * stone, 0, 1) * 255).astype(np.uint8))
    pic.resize((pic.width * 2, pic.height * 2), Image.LANCZOS).save(path)
    print("wrote", path)


def atlas(path):
    out = np.zeros((CELL * GRID, CELL * GRID, 3), np.float32)
    start = time.time()
    for k in range(F.KINDS):
        for f in range(F.FRAMES):
            for v, img in enumerate(render(k, f, range(VIEWS))):
                i = (k * VIEWS + v) * F.FRAMES + f
                r, c = divmod(i, GRID)
                out[r * CELL:(r + 1) * CELL, c * CELL:(c + 1) * CELL, :2] = img
        print("kind %d done, %.0f s" % (k, time.time() - start), flush=True)
    Image.fromarray(np.clip(out * 255 + 0.5, 0, 255).astype(np.uint8)).save(path)
    print("wrote", path, "opacity max %.2f mean %.3f, rim mean %.3f" % (out[..., 0].max(), out[..., 0].mean(), out[..., 1].mean()))


if __name__ == "__main__":
    crowd = os.path.join(ROOT, "assets", "crowd")
    sheet(os.path.join(crowd, "atlas_sheet.png"))
    if "--sheet" not in sys.argv:
        atlas(os.path.join(crowd, "atlas.png"))

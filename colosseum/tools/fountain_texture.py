"""The noise the Meta Sudans's water is drawn from (ue/scripts/fountain.py): assets/textures/Fountain/FountainFlow.png,
1024 px, tiling both ways, linear data, not colour.

    red    lanes: long runs up and down the picture, where water gathers into rivulets (and stains of lime and algae)
    green  waves: short fronts lying across, the roll waves of a film running down stone
    blue   the waves' slope up the picture, 0.5 level: the film's and the pool's normal is tilted by it
    alpha  fine even noise: the breaking of a falling thread into drops, the pool's caustics, foam

Deterministic. Run: uv run --with numpy --with pillow python -I tools/fountain_texture.py"""
import os

import numpy as np
from PIL import Image

N = 1024
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "textures", "Fountain")


def fbm(across, up, octaves=4, seed=0, slope=1.6):
    """Periodic noise with about `across` features across the picture and `up` up it, 0..1 with a flat histogram
    in the middle (mean 0.5)."""
    r = np.random.default_rng(seed)
    fy, fx = np.fft.fftfreq(N)[:, None] * N, np.fft.fftfreq(N)[None, :] * N
    out = np.zeros((N, N))
    amp = 1.0
    for k in range(octaves):
        f = np.sqrt((fx / (across * 2 ** k)) ** 2 + (fy / (up * 2 ** k)) ** 2)
        spec = np.exp(-(f - 1.0) ** 2 / .18) * (f > 0)
        field = np.fft.ifft2(spec * np.exp(2j * np.pi * r.random((N, N)))).real
        out += amp * field / field.std()
        amp /= slope
    out = out / out.std()
    return np.clip(.5 + out * .22, 0, 1), out


def main():
    os.makedirs(OUT, exist_ok=True)
    lanes, _ = fbm(8, 1.2, 4, 1)
    waves, raw = fbm(5, 28, 3, 2, slope=1.9)
    # the fronts are steep on the downstream side: sharpen the crests a little
    waves = np.clip(waves + .25 * (waves - .5) * np.abs(waves - .5) * 4, 0, 1)
    slope = np.roll(waves, -1, 0) - np.roll(waves, 1, 0)
    slope = np.clip(.5 + slope / slope.std() * .2, 0, 1)                         # a spread of 0.2 either side of level
    fine, _ = fbm(24, 24, 4, 3)
    rgba = np.stack([lanes, waves, slope, fine], -1)
    Image.fromarray((rgba * 255 + .5).astype(np.uint8), "RGBA").save(os.path.join(OUT, "FountainFlow.png"))
    print("FountainFlow.png: means", [round(float(rgba[..., i].mean()), 3) for i in range(4)], "spread",
          [round(float(rgba[..., i].std()), 3) for i in range(4)])


main()

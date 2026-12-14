"""Does the new state flash up before the wave? For every switch_* series in a benchmark folder: mean
difference of each frame from the first (old) and last (new) picture.

    uv run --with numpy --with pillow tools/check_switch.py renders/bench2
"""
import glob
import os
import re
import sys

import numpy as np
from PIL import Image

series = {}
for f in sorted(glob.glob(os.path.join(sys.argv[1], "switch_*_[0-9][0-9][0-9].png"))):
    series.setdefault(re.sub(r"_\d+\.png$", "", os.path.basename(f)), []).append(f)
for name, files in series.items():
    p = [np.asarray(Image.open(f).convert("RGB").resize((480, 270)), float) for f in files]
    whole = np.abs(p[-1] - p[0]).mean()
    old = np.array([np.abs(x - p[0]).mean() / whole for x in p])      # 0 = old picture, 1 = new
    start = next(i for i, v in enumerate(old) if v > 0.05)
    jump = np.abs(np.diff([0, *old]))
    back = max(0.0, (np.maximum.accumulate(old) - old).max())
    print(f"{name}: {len(p)} frames, wave starts at {start}, worst before it {old[:start].max():.3f}, "
          f"largest step {jump.max():.2f} at {jump.argmax()}, largest step back {back:.3f}")
    print("   ", " ".join(f"{v:.2f}" for v in old[:60]))

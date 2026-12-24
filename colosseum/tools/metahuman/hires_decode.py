"""hires_export.py's pictures back to their own values, for box_figures.py and the crowd's heads:

    tools/polychromy_venv/bin/python tools/metahuman/hires_decode.py <hires_export's out> <assets/emperor/mh>

Reads <out>/<name>/*.png and writes <assets/emperor/mh>/<name>/hires/*.png: the sRGB curve and the 2.2 power that the export
put on the linear maps are undone; Face_basecolor is copied as it is. The body's colour went through the same step as
the normals when the shipped figures were made (2026-12-22), so it does here; box_figures.figure_textures tints it anyway.
"""
import glob
import os
import shutil
import sys

import numpy as np
from PIL import Image

src, dst = sys.argv[1], sys.argv[2]
files = sorted(glob.glob(os.path.join(src, "*", "*.png")))
if not files:
    sys.exit("hires_decode: no <name>/*.png in " + src)
for f in files:
    name, tex = os.path.basename(os.path.dirname(f)), os.path.basename(f)
    out = os.path.join(dst, name, "hires", tex)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if tex == "Face_basecolor.png":
        shutil.copy2(f, out)
    else:
        v = np.asarray(Image.open(f).convert("RGB"), float) / 255.0
        lin = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
        Image.fromarray(np.clip(np.round(lin ** (1 / 2.2) * 255), 0, 255).astype(np.uint8)).save(out)
    print(name, tex)

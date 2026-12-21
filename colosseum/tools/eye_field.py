"""Distance field of the visitor's eye for the web copies' simplification (web_arch.py, crowd27).

For each map state, reads the walk reach flood (reach_<state>.csv: Blender metres of the feet, one point per 50 cm on
every walkable floor) and writes, in <out>/eye_<state>.bin, a grid of 50 cm voxels (Unreal centimetres) holding the
distance in cm (uint16) from the voxel centre to the nearest eye position (feet + 152 cm: capsule half height 88 + eye
64 above the capsule centre, MonumentsVisitor.h). The grid's layout is in eye_<state>.json. Flying is not counted: only
where a visitor can walk. Run with the polychromy venv python (numpy, scipy):
  polychromy_venv/bin/python eye_field.py <reach dir> <out dir> [past ruin]
"""
import hashlib
import json
import os
import sys

import numpy as np
from scipy import ndimage

VOX = 50.0         # cm, the reach flood's own spacing: the feet points sit on voxel centres in x and y
EYE = 152.0        # cm above the feet
MARGIN_XY = 6000.0
MARGIN_DOWN = 1000.0
MARGIN_UP = 5000.0


def build(reach_dir, out_dir, state):
    src = os.path.join(reach_dir, "reach_%s.csv" % state)
    raw = open(src, "rb").read()
    a = np.loadtxt(src, delimiter=",", skiprows=1, ndmin=2)
    eye = np.stack([a[:, 0] * 100.0, -a[:, 1] * 100.0, a[:, 2] * 100.0 + EYE], axis=1)
    lo = np.floor((eye.min(0) - [MARGIN_XY, MARGIN_XY, MARGIN_DOWN]) / VOX) * VOX
    hi = eye.max(0) + [MARGIN_XY, MARGIN_XY, MARGIN_UP]
    n = (np.ceil((hi - lo) / VOX) + 1).astype(int)
    idx = np.rint((eye - lo) / VOX).astype(int)
    grid = np.ones(tuple(n), dtype=np.uint8)
    grid[idx[:, 0], idx[:, 1], idx[:, 2]] = 0
    d = ndimage.distance_transform_edt(grid, sampling=VOX)
    del grid
    d = np.minimum(np.rint(d), 65535).astype("<u2")
    with open(os.path.join(out_dir, "eye_%s.bin" % state), "wb") as f:
        f.write(d.tobytes(order="C"))
    meta = {"origin": [float(x) for x in lo], "vox": VOX, "n": [int(x) for x in n], "eye": EYE,
            "reach_sha": hashlib.sha1(raw).hexdigest(), "points": int(len(eye)), "order": "x,y,z C uint16 cm"}
    json.dump(meta, open(os.path.join(out_dir, "eye_%s.json" % state), "w"))
    print("eye field %s: %d points, grid %s, %.0f MB" % (state, len(eye), "x".join(map(str, n)), d.nbytes / 1e6))


if __name__ == "__main__":
    reach, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for s in sys.argv[3:] or ["past", "ruin"]:
        build(reach, out, s)

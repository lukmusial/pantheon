"""The captive Dacians on the attic of the Arch of Constantine from scans (blender/arch_constantine_scans.py).

dacian(body, head, P, scale, seed) has the signature of arch_constantine.dacian and is a drop-in for it: P(a, z, b)
maps a figure's frame to the world (a across him, to the viewer's right, b forwards, out of the arch, z up from his
feet). The seed is the plinth's number k = 0..7 in arch_constantine.build (COLS from west to east, south face first
at each column), which picks the scan, whether it is mirrored and a small turn from SLOTS, so the eight differ as the
real ones do. `scale` is ignored: the scans are already at the arch's figure height. If the exported scans are missing,
it falls back to the generated figure.

The scans are open at the back and underneath, where the statues stood against a wall; on the arch the backs face the
attic, so nothing visible is missing.
"""

import math
import os

import bpy
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "..", "assets", "architecture", "arch_constantine", "dacians")

# k: (scan, mirrored, turn in degrees about his own axis, positive to his left). k = 2 * column + (0 south, 1 north),
# columns west to east. The photographs of the arch (MM, Wikimedia Commons, ArcoCostDaceN1-N4 and S1-S4) number the
# figures left to right as seen: S1-S4 are k = 0, 2, 4, 6 and N1-N4 are k = 7, 5, 3, 1. The four beside the inscription
# (S2, S3, N2, N3) wear the Dacian cap and take the capped Naples scan, plain on the viewer's left of the inscription and
# mirrored on the right; the bareheaded ones at the ends take the two Ludovisi scans.
SLOTS = {
    0: ("ludovisi_left", False, 4.0),       # south face, west end (S1)
    2: ("naples", False, -3.0),             # S2
    4: ("naples", True, 2.0),               # S3
    6: ("ludovisi_right", False, -4.0),     # south face, east end (S4)
    1: ("ludovisi_left", True, -3.0),       # north face, west end (N4)
    3: ("naples", True, 4.0),               # N3
    5: ("naples", False, -2.0),             # N2
    7: ("ludovisi_right", True, 3.0),       # north face, east end (N1)
}
_CACHE = {}


def _read(name):
    """(vertices, triangles) of an exported part, in its own frame (metres, facing -Y)."""
    if name in _CACHE:
        return _CACHE[name]
    path = os.path.join(DIR, name + ".fbx")
    if not os.path.exists(path):
        _CACHE[name] = None
        return None
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    verts, faces = [], []
    for o in new:
        if o.type != "MESH":
            continue
        m = o.matrix_world
        n = len(verts)
        verts.extend(tuple(m @ v.co) for v in o.data.vertices)
        faces.extend(tuple(n + i for i in p.vertices) for p in o.data.polygons)
    for o in new:
        data = o.data if o.type == "MESH" else None
        bpy.data.objects.remove(o)
        if data is not None and data.users == 0:
            bpy.data.meshes.remove(data)
    _CACHE[name] = (np.array(verts), faces)
    return _CACHE[name]


def _add(m, part, P, mirrored, turn):
    v, faces = part
    x, y, z = v[:, 0].copy(), v[:, 1].copy(), v[:, 2]
    if mirrored:
        x = -x
        faces = [f[::-1] for f in faces]                    # a mirror turns the faces inside out: turn them back
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    x, y = c * x - s * y, s * x + c * y
    # his frame: a = x (to the viewer's right), b = -y (he faces -Y), z up
    m.solid([P(a, h, -b) for a, b, h in zip(x, y, z)], faces)


def _split_scraps(part, share=0.02):
    """(the body without its small loose pieces, those pieces). The head cut (arch_constantine_scans.split_head) leaves
    a few bits of the hair at the back and side of the head on the body: drawn in the body's pavonazzetto they showed
    as purple slivers beside the white head, so they go to the head. Pieces of one vertex draw nothing and are dropped."""
    v, faces = part
    parent = list(range(len(v)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for f in faces:
        r = find(f[0])
        for i in f[1:]:
            q = find(i)
            if q != r:
                parent[q] = r
    size = {}
    for f in faces:
        r = find(f[0])
        size[r] = size.get(r, 0) + 1
    big = share * len(faces)
    keep = [f for f in faces if size[find(f[0])] >= big]
    bits = [f for f in faces if size[find(f[0])] < big]
    return _compact(v, keep), _compact(v, bits)


def _compact(v, faces):
    used = sorted({i for f in faces for i in f})
    remap = {i: k for k, i in enumerate(used)}
    return v[used] if used else v[:0], [tuple(remap[i] for i in f) for f in faces]


def _join(a, b):
    va, fa = a
    vb, fb = b
    n = len(va)
    return np.concatenate([va, vb]) if len(vb) else va, list(fa) + [tuple(n + i for i in f) for f in fb]


def dacian(body, head, P, scale=1.0, seed=0):
    key, mirrored, turn = SLOTS[seed % 8]
    b, h = _read("Dacian_" + key), _read("Dacian_%sHead" % key)
    if b is None or h is None:
        import arch_constantine
        return arch_constantine.dacian(body, head, P, scale, seed)
    b, scraps = _split_scraps(b)
    _add(body, b, P, mirrored, turn)
    _add(head, _join(h, scraps), P, mirrored, turn)

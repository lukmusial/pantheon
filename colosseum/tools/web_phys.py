"""The browser version's copies of the gladiators' physics recordings, at half the tick rate and 16-bit values (web only).

    python3 colosseum/tools/web_phys.py

Reads ue/Colosseum/Content/Data/phys_fig*.bin (UGladiatorPhysRig::SaveRecording) and writes every second tick to
ue/Colosseum/Content/WebData/, the folder the Wasm build stages (Platforms/Wasm/Config/WasmGame.ini) and reads the
recordings from (GladiatorPhys.cpp, PLATFORM_WASM). The replay interpolates between recorded ticks (Lookup), so the
motion is the same curve sampled half as often. A tick where the fight's decision key changes is always kept, with
its neighbours, so every stretch of the fight keeps ticks of its own key. Run again after tools/record_phys.sh.

It also writes the web's copies of the crowd's seat files (Data/seats.bin, 24-byte records, and Data/crowd_places.bin,
24-byte records (20 before 2026-12-22); ue/scripts/crowd_look.py, tools/crowd_places.py): the same bytes, byte k of record i at k * records + i
(ColosseumCrowd.cpp LoadWebRecords, PLATFORM_WASM). The pak stored the originals uncompressed (1.5 MB): the cooker hands
them over itself, and UnrealPak left them raw; these copies come from WebData and pack to about 0.6 MB. Run again after
the crowd is rebuilt. Platforms/Wasm/Config/WasmPakFileRules.ini keeps the originals out of the web's paks.
"""
import glob
import os
import struct

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ue", "Colosseum", "Content")
HEAD = struct.Struct("<Iiiiiif")


def halve(src, dst):
    data = open(src, "rb").read()
    magic, version, side, kind, nb, nt, dt = HEAD.unpack_from(data, 0)
    off = HEAD.size + 32
    size = 8 + nb * 40      # clock, key, then per body: position, rotation, relative position (floats)
    if len(data) != off + nt * size:
        raise SystemExit("%s: %d bytes, expected %d" % (src, len(data), off + nt * size))
    ticks = [data[off + i * size: off + (i + 1) * size] for i in range(nt)]
    keys = [struct.unpack_from("<I", t, 4)[0] for t in ticks]
    keep = [i for i in range(nt) if i % 2 == 0 or i == nt - 1
            or keys[i] != keys[i - 1] or (i + 1 < nt and keys[i] != keys[i + 1])]
    head = HEAD.pack(Q16_MAGIC, version, side, kind, nb, len(keep), dt * 2) + data[HEAD.size:off]
    out = head + quantized([ticks[i] for i in keep], nb)
    with open(dst, "wb") as f:
        f.write(out)
    print("%s: %d -> %d ticks, %d -> %d bytes" % (os.path.basename(src), nt, len(keep), len(data), len(out)))


Q16_MAGIC = 0x32525047     # "GPR2" (GladiatorPhys.cpp RecMagicQ16)


def quantized(ticks, nb):
    """Per body the middle and step of its positions and relative positions (12 floats), then per tick the clock, the key
    and per body ten 16-bit values (position, rotation x 32767, relative position), each stored as the change from the
    tick before (wrapping), which the pak's compression packs far better than the floats."""
    vals = [[struct.unpack_from("<10f", t, 8 + b * 40) for b in range(nb)] for t in ticks]
    rng, q = [], [[None] * nb for _ in ticks]
    for b in range(nb):
        r = []
        for j in (0, 1, 2, 7, 8, 9):
            lo = min(v[b][j] for v in vals); hi = max(v[b][j] for v in vals)
            r.append(((lo + hi) / 2, max(hi - lo, 1e-6) / 65530))
        rng.append([x[0] for x in r[:3]] + [x[1] for x in r[:3]] + [x[0] for x in r[3:]] + [x[1] for x in r[3:]])
        for i, v in enumerate(vals):
            w = v[b]
            pos = [round((w[j] - r[k][0]) / r[k][1]) for k, j in enumerate((0, 1, 2))]
            rel = [round((w[j] - r[k + 3][0]) / r[k + 3][1]) for k, j in enumerate((7, 8, 9))]
            q[i][b] = pos + [round(max(-1.0, min(1.0, w[j])) * 32767) for j in (3, 4, 5, 6)] + rel
    out = [struct.pack("<12f", *rng[b]) for b in range(nb)]
    prev = [[0] * 10 for _ in range(nb)]
    for i, t in enumerate(ticks):
        out.append(t[:8])
        for b in range(nb):
            out.append(struct.pack("<10H", *[(q[i][b][j] - prev[b][j]) & 0xFFFF for j in range(10)]))
            prev[b] = q[i][b]
    return b"".join(out)


os.makedirs(os.path.join(ROOT, "WebData"), exist_ok=True)
for p in sorted(glob.glob(os.path.join(ROOT, "Data", "phys_fig*.bin"))):
    halve(p, os.path.join(ROOT, "WebData", os.path.basename(p)))


def planes(name, stride):
    data = open(os.path.join(ROOT, "Data", name), "rb").read()
    if len(data) % stride:
        raise SystemExit("%s: %d bytes, not whole %d-byte records" % (name, len(data), stride))
    n = len(data) // stride
    out = b"".join(data[k::stride] for k in range(stride))
    assert len(out) == len(data) and n * stride == len(data)
    open(os.path.join(ROOT, "WebData", name), "wb").write(out)


planes("seats.bin", 24)
planes("crowd_places.bin", 24 if os.path.getsize(os.path.join(ROOT, "Data", "crowd_places.bin")) % 24 == 0 else 20)   # 24 since 2026-12-22 (lift)

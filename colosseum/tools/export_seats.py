"""Seats for the ghost crowd: ue/Colosseum/Content/Data/seats.bin (float32 x, y, z, yaw, tier, random; Unreal cm).

    python3 tools/export_seats.py             the building's own seats
    python3 tools/export_seats.py 50000       also seats_50000.bin: more people on the same rows, for stress tests
"""
import os
import random
import struct
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "blender"))
import grid as G  # noqa: E402


STANDING_TIER, STEP = 4, 0.44     # the roof's standing room is flat: its figures stand where others rest their feet


def write(name, seats):
    path = os.path.join(ROOT, "ue", "Colosseum", "Content", "Data", name)
    with open(path, "wb") as fh:
        for x, y, z, yaw, tier, r in seats:
            z += STEP if tier == STANDING_TIER else 0.0
            fh.write(struct.pack("<6f", x * 100, -y * 100, z * 100, -yaw, tier, r))
    print(name, len(seats))


base = G.seats()
write("seats.bin", base)
if len(sys.argv) > 1:
    n, rng = int(sys.argv[1]), random.Random(1)
    extra = [(x + rng.uniform(-.2, .2), y + rng.uniform(-.2, .2), z, yaw, tier, rng.random())
             for x, y, z, yaw, tier, _ in (rng.choice(base) for _ in range(n - len(base)))]
    write("seats_%d.bin" % n, base + extra)

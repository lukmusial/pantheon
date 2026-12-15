"""Write the fly-through film's camera path: tools/film/flythrough.txt (format: AColosseumGameMode::LoadFilm).

Run: python3 tools/film_path.py
Blender metres: arena floor z = 0, long axis on X (east +X, west -X), north +Y. The emperor's box is the south
one on the short axis, at (0, -27.6), floor 4.8 m; the pair salute him from (0, -14.5). Shot list:
reference/film.md.
"""
import math
from pathlib import Path

OUTER = (94.0, 77.9)          # blender/grid.py
BOX_EYE = (0.0, -25.9, 6.6)   # in front of the emperor's seat, high enough to see over the box's parapet
SALUTE = (0.0, -14.5)         # the pair's midpoint at the salute (ColosseumArena.cpp, Salute)

keys, events = [], []


def key(t, eye, look, fov=70.0):
    keys.append((t, eye, look, fov))


def wall(deg, out=0.0, z=0.0):
    """A point `out` metres outside the outer face at ellipse parameter `deg`."""
    t = math.radians(deg)
    a, b = OUTER
    nx, ny = b * math.cos(t), a * math.sin(t)
    k = math.hypot(nx, ny)
    return (a * math.cos(t) + nx / k * out, b * math.sin(t) + ny / k * out, z)


# 1 (0-20): high over the valley from the west, down past the Colossus (-130, 33) and the Meta Sudans (-126, -59)
key(0, (-560, 70, 175), (-130, 10, 30), 55)
key(7, (-380, 55, 110), (-130, 25, 32), 58)
key(14, (-235, 40, 58), (-130, 33, 38), 62)
key(20, (-125, 72, 30), (-60, 58, 24), 66)

# 2 (20-45): along the outer wall of the north-west quarter, level with the statues of the second and third storeys
for i, deg in enumerate(range(128, 171, 7)):
    t = 24 + i * 3.5
    key(t, wall(deg, 15.0, 23.0 - 0.6 * i), wall(deg + 9, 0.0, 21.0), 62)

# 3 (45-60): down to the west gate and through the passage under the cavea
key(49, (-128, 3, 7), (-94, 0, 4), 66)
key(53, (-108, 0, 1.9), (-70, 0, 2.2), 70)
key(55.5, (-80, 0, 1.8), (-40, 0, 2.2), 72)
key(58.5, (-50, 0, 1.8), (-20, 0, 3.0), 76)

# 4 (60-75): out onto the sand; look round the cavea and the awning, from the east through north and west to the south
key(63, (-34, 0, 1.75), (0, 0, 8), 80)
for i, a in enumerate((20, 70, 120, 170, 220, 260)):
    r = math.radians(a)
    key(65 + i * 1.8, (-30 + i * 0.5, 0, 1.75), (-30 + 60 * math.cos(r), 60 * math.sin(r), 22 - i * 2), 82)

# 5 (75-95): the pair before the emperor's box, seen from behind with the box beyond; they raise their swords;
# then round to their side
key(78, (0.8, -7.0, 1.6), (0, -22, 4.4), 56)
key(86, (1.2, -8.2, 1.55), (0, -21, 4.0), 54)
key(92, (5.5, -13.0, 1.5), (0, -15, 2.0), 54)
key(95, (6.5, -11.5, 1.6), (0, -14.5, 1.6), 58)
events += [("salute", 0), ("raise", 85.5), ("bout", 96)]

# 6 (95-130): round the fighters as the bout starts (the camera keeps with the fight as it wanders)
for i in range(9):
    a = math.radians(47 + i * 40)
    t = 97 + i * 4.2
    key(t, (SALUTE[0] + 7.5 * math.cos(a), SALUTE[1] + 7.5 * math.sin(a), 2.1 + 0.4 * math.sin(i)), (SALUTE[0], SALUTE[1], 1.2), 60)
events += [("follow", 95, 131, "both", *SALUTE), ("hit", 117)]

# 7 (130-150): up over the front rows on the north side and low over the crowd, up the tiers
# (off the short axis: the box of the magistrates stands on it at the north end)
key(134, (9, 6, 5.5), (9, 40, 11), 72)
key(137, (9, 22, 7.5), (9, 50, 14), 74)
key(140, (9, 31, 9.0), (9, 58, 17), 76)
key(143.5, (9, 41, 15.0), (9, 66, 22), 76)
key(146, (9, 47, 19.5), (9, 74, 27), 76)
key(148.5, (11, 55, 26.0), (48, 62, 26), 72)

# 8 (150-160): turn and fly across the arena to the emperor's box on the south side
key(150.5, (13, 54, 30), (30, 10, 16), 68)
key(153, (3, 32, 26), (0, -27, 6), 66)
key(157, (0, -6, 15), (0, -27, 6), 66)
key(158.6, (0, -17, 10.5), (-14, -27, 5), 62)
key(160.2, (0, -24.4, 7.3), (-9, -12, 2), 54)

# 9 (160-176): the emperor's view of the fight; a hit, and the crowd rises
key(162, BOX_EYE, (0, -13.5, 1.0), 40)
key(176, (0.3, -25.8, 6.6), (0, -13.0, 1.0), 34)
events += [("follow", 160, 177, "look", 0, -13.5), ("hit", 166)]

# 10 (176-180): the switch to today, from the box: the camera stays still while the mist goes round
key(178.6, (0.3, -25.8, 6.6), (0, -13.0, 1.0), 34)
events += [("ruin", 176.2)]

# 11 (180-228): up out of the cavea and a slow climbing orbit round the ruin, ending on the standing north wall
# (straight up first: the south side's remains stand about 30 m high)
key(182, (0, -27, 13), (0, 0, 5), 56)
key(186, (0, -40, 42), (0, 0, 12), 56)
key(190, (0, -92, 52), (0, 0, 14), 56)
for i in range(11):
    a = math.radians(-90 + i * 21)
    r = 120 + min(i, 3) * 18
    key(193 + i * 3.6, (r * math.cos(a), r * math.sin(a) * 0.92, 54 + 2.5 * i), (0, 0, 14), 54)

lines = ["# The fly-through film's camera path, written by tools/film_path.py (do not edit by hand).",
         "# <seconds> <eye x y z> <look x y z> <field of view>, Blender metres; events below. Shots: reference/film.md."]
lines += ["%.2f  %.2f %.2f %.2f  %.2f %.2f %.2f  %.1f" % (t, *e, *l, f) for t, e, l, f in sorted(keys)]
lines += [" ".join(str(x) for x in ev) for ev in events]
out = Path(__file__).resolve().parent / "film" / "flythrough.txt"
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(lines) + "\n")
print("%s: %d keys, %.0f s" % (out, len(keys), max(k[0] for k in keys)))

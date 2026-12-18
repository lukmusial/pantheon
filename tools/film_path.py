"""Write the fly-through film's camera path: tools/film/flythrough.txt (format: AColosseumGameMode::LoadFilm).

Run: python3 tools/film_path.py [--landscape]
The film is portrait, 1080 x 1920 (ue/film.sh). Fields of view are written here as the vertical angle and turned
into the horizontal one the engine takes. With --landscape it writes tools/film/flythrough_landscape.txt for the
1920 x 1080 version (FILM_RES=1920x1080 FILM_PATH=... ue/film.sh): by default each key's horizontal angle there is
the portrait one's vertical angle, so the landscape frame is the portrait frame turned on its side, with the same
diagonal; a key's `land` argument overrides that horizontal angle where the wider frame would show too much. On the fast flights the camera banks into its turns: the roll comes from
how fast the path turns, at speed (bank()).

Blender metres: arena floor z = 0, long axis on X (east +X, west -X), north +Y. The emperor's box is the south
one on the short axis, at (0, -27.6), floor 4.8 m; Hadrian sits at (0, -26.65) facing north, his head at y -26.95
(ue/scripts/build_scene.py, place_emperor). The eight gladiators salute him in a line at y = -14.5, x -7 to 7;
then the pairs go to their own parts of the arena (ColosseumArena.cpp, BeginPlay):
    bout 0  murmillo v thraex         (0, -10.5)    before the box, the lead pair
    bout 1  retiarius v secutor       (-23.5, -2.5) the west end
    bout 2  hoplomachus v murmillo    (23.5, -2.5)  the east end
    bout 3  provocator v provocator   (0, 12)       the north side
Shot list: reference/film.md.
"""
import math
import sys
from pathlib import Path

LANDSCAPE = "--landscape" in sys.argv

ASPECT = 1080 / 1920          # width over height
OUTER = (94.0, 77.9)          # blender/grid.py
EMPEROR = (0.0, -26.65, 4.8)  # his seat; his head about 1.3 m above the box floor
HOME = {0: (0.0, -10.5), 1: (-23.5, -2.5), 2: (23.5, -2.5), 3: (0.0, 12.0)}

keys, events = [], []


def key(t, eye, look, vfov=60.0, roll=None, land=None):
    keys.append([t, tuple(eye), tuple(look), vfov, roll, land])


def wall(deg, out=0.0, z=0.0):
    """A point `out` metres outside the outer face at ellipse parameter `deg`."""
    t = math.radians(deg)
    a, b = OUTER
    nx, ny = b * math.cos(t), a * math.sin(t)
    k = math.hypot(nx, ny)
    return (a * math.cos(t) + nx / k * out, b * math.sin(t) + ny / k * out, z)


def around(c, r, deg, z):
    a = math.radians(deg)
    return (c[0] + r * math.cos(a), c[1] + r * math.sin(a), z)


def hfov(v):
    return math.degrees(2.0 * math.atan(math.tan(math.radians(v) / 2.0) * ASPECT))


# 1 (0-8): a fast dive out of the sky from the west, low over the gilded roof of the temple of Venus and Rome
# (-224, -5), then on past the Colossus (-130, 33) towards the north-west of the building (about 50 m/s)
key(0, (-430, -45, 150), (-224, -5, 20), 56)
key(3.5, (-262, 22, 78), (-120, 45, 22), 58)
key(6.2, (-128, 98, 47), (-55, 45, 22), 62)

# 2 (8-14): banking hard right onto the outer wall of the north-west quarter and low along it, heading south, the
# statues of the upper storeys flashing past
for i, deg in enumerate(range(132, 172, 9)):
    key(8.0 + i * 1.25, wall(deg, 16.0 - i, 26.0 - 3.2 * i), wall(deg + 16, 0.0, 20.0 - 2.5 * i), 66)

# 3 (14-23): banking left into the west gate and through the passage under the cavea, at speed
key(14.6, (-106, 2, 5.0), (-80, 0, 3.0), 68)
key(16.4, (-95, 0, 2.0), (-60, 0, 2.2), 70)
key(18.6, (-72, 0, 1.8), (-40, 0, 2.2), 72)
key(20.6, (-50, 0, 1.8), (-20, 0, 3.0), 74)

# 4 (24-35): out onto the sand, rising and turning south, the cavea wheeling round, to settle behind the line of
# eight before the emperor's box: their backs, the box and Hadrian beyond
key(22.8, (-36, 0, 2.2), (0, 10, 14), 78)
key(26.0, (-24, 8, 6.5), (10, -10, 9), 78)
key(29.0, (-8, 10, 7.5), (2, -20, 5), 70)
key(32.0, (0, 9, 6.2), (0, -21, 4.2), 64)
key(35.5, (0, 7.5, 5.6), (0, -21, 4.4), 62)
events += [("salute", 0), ("raise", 37.5)]

# 5 (35-46): down to the line; swords up (37.5); round its west end to face them, the north cavea behind
key(38.5, (-2, -4, 2.4), (0, -22, 4.6), 62)
key(41.5, (-10.5, -16.5, 1.9), (-4, -14.5, 1.7), 62)
key(44.5, (-4, -21.5, 2.2), (0, -14.5, 2.0), 64)
key(46.5, (1, -20, 2.4), (0, -12, 1.6), 64)
events += [("bout", 46)]

# The fight shots (6, 7, 9) are tighter across in landscape (land=40), or the pair stand small in a field of sand
# 6 (46-62): round the lead pair, murmillo and thraex, as they fight before the box; a blow lands (56)
c = HOME[0]
# After the thraex's kick (57.5) the murmillo falls straight back, about 2 m to the north-west, and lies there till
# about 61. The keys at 58.9 and 61.5 aim 1.1 m his way and open the portrait frame (80 and 74), so he stays in it
# as he falls and gets up; the landscape frame keeps its angle (land). (The engine draws a portrait key's angle much
# tighter than written here: tan(vertical / 2) = 0.75 tan(hfov(v) / 2), about 26 degrees for 58, 37 for 80)
AIM6 = {4: (-0.8, 0.8, 80), 5: (-0.8, 0.8, 74)}
for i in range(6):
    dx, dy, v = AIM6.get(i, (0.0, 0.0, 58))
    key(48.5 + i * 2.6, around(c, 9.0, -80 + i * 36, 2.6 + 0.3 * math.sin(i)), (c[0] + dx, c[1] + dy, 1.1), v, land=40)
events += [("follow", 46, 62, "both", *c, 0), ("hit", 56, 0)]

# 7 (62-74): rising west to the net fighter and the secutor; he casts the net (66) and the camera circles them
c = HOME[1]
key(63.5, (-8, -6, 4.5), (-20, -3, 1.6), 60, land=38)
# disarmed (66.3), the secutor falls back to the north; the key at 67.9 aims 0.5 m his way, wider in portrait (70)
for i in range(4):
    dx, dy, v = (0.0, 0.5, 70) if i == 1 else (0.0, 0.0, 58)
    key(65.5 + i * 2.4, around(c, 9.5, -10 - i * 40, 2.6), (c[0] + dx, c[1] + dy, 1.1), v, land=34)
events += [("follow", 63, 74, "both", *c, 1), ("hit", 64, 1)]

# 8 (74-82): up and across the whole arena, all four pairs below: from the west end high along the long axis
key(76, (-40, -3, 16), (0, 0, 0), 66)
key(79, (-10, 6, 22), (25, -2, 0), 68)
key(81.5, (12, 3, 9), (23.5, -2.5, 1.2), 62)
# (the follow runs on to 88, past the turn away at 86.8: ended at 86, it let go of the pair as the murmillo was
# barged off to the north and fell, and the camera swung off them)
events += [("follow", 80, 88, "both", *HOME[2], 2), ("hit", 81.5, 2)]

# 9 (82-87): the hoplomachus and his murmillo at the east end, the spear's reach
# the hoplomachus barges the murmillo (84.5), who falls to the north-east: the aim leads 1.4 m his way, the portrait
# frame opens (70, 84), and the turn away comes at 86.8, not 86, so he is seen lying
key(84, (15.5, -8, 2.6), (24.5, -1.5, 1.2), 70, land=40)
key(86.8, (17, 3, 2.8), (24.5, -1.5, 1.2), 84, land=40)

# 10 (86-98): up over the front rows on the north side and low over the crowd, up the tiers
key(88.5, (14, 10, 5.5), (12, 40, 11), 72)
key(90.5, (12, 24, 8.5), (10, 52, 15), 74)
key(92.5, (10, 36, 12.0), (9, 62, 19), 74)
key(94.5, (10, 47, 19.5), (9, 74, 27), 74)
key(96.5, (12, 55, 27.0), (45, 60, 26), 70)

# 11 (98-109): bank round and fly across the arena to the emperor's box; settle on Hadrian, face to face
key(98.5, (14, 52, 31), (24, 10, 16), 66)
key(101, (4, 26, 24), (0, -27, 6), 62)
key(104, (0, -10, 11), (0, -26.95, 5.8), 50)
key(106.5, (0.4, -22.5, 6.6), (0, -26.95, 5.9), 36)
key(109, (0.6, -23.3, 6.4), (0, -26.95, 5.85), 34)

# 12 (109-116): up over his head (between the box's front columns, x +-1.29 at y -24.86) and round behind it: the
# emperor's view of the lead pair, past his wreath; a blow lands (113)
key(111.5, (0.3, -25.4, 7.1), (0, -12.0, 2.5), 44, land=36)
# landscape: the box's front columns stand about 20 degrees either side of this view, so its angle across stays 34
key(114.5, (0.14, -28.5, 6.55), (0, -11.5, 1.0), 52, land=34)
key(116.2, (0.14, -28.45, 6.6), (0, -11.5, 1.0), 52, land=34)
events += [("follow", 110, 118, "look", *HOME[0], 0), ("hit", 110.5, 0)]

# 13 (116-131): his eyes lift from the sand and pan the whole building: the west end, the north side across the
# arena, the east end, and back to hold on the north cavea and its attic, the side that still stands today. The
# camera moves over his head to the front of the box, so its columns stay out of the frame
for i, (deg, z, v) in enumerate(((165, 18, 62), (135, 26, 68), (100, 30, 72), (60, 28, 72), (25, 22, 70), (75, 28, 74))):
    key(117.5 + i * 2.4, (0.3, -24.0, 6.9), (70 * math.cos(math.radians(deg)), 62 * math.sin(math.radians(deg)), z), v)
key(131, (0.3, -24.0, 6.9), (18, 60, 28), 76)

# 14 (131-135): the switch to today, from the box: the camera stays still while the mist goes round
key(135, (0.3, -24.0, 6.9), (18, 60, 28), 76)
events += [("ruin", 131.3)]

# 15 (135-175): up out of the cavea and west over the south side's remains (about 30 m high), down past the
# Arch of Constantine (-115, -92), round its west end, over the ruined temple of Venus and Rome (-224, -5), and
# back round to end on the standing north wall. Over the temple the camera stays above 60 m: its platform is
# 7.5 m up, the apse walls reach 35 m and the bell tower 46 m; it stays 120 m or more out so the whole
# 145 m platform fits the portrait frame
key(137.5, (0.5, -27, 14), (8, 20, 14), 72)
key(141, (0, -40, 42), (0, 10, 12), 66)
key(145, (-20, -95, 48), (-80, -90, 10), 62)
key(149, (-70, -130, 30), (-115, -92, 9), 58)
key(153, (-122, -140, 26), (-115, -92, 9), 52)
key(157, (-170, -108, 28), (-115, -92, 9), 56)
key(161, (-185, -125, 78), (-224, -5, 14), 64)
key(165, (-282, -112, 88), (-224, -5, 14), 64)
key(169, (-305, 30, 86), (-150, 30, 20), 62)
key(175, (-112, 165, 60), (0, 60, 20), 56)

def bank():
    """Roll from the turn rate of the eye's path, at speed: into the turn, at most 18 degrees."""
    keys.sort(key=lambda k: k[0])
    n = len(keys)
    head, speed = [0.0] * n, [0.0] * n
    for i in range(n):
        a, b = keys[max(i - 1, 0)], keys[min(i + 1, n - 1)]
        dx, dy = b[1][0] - a[1][0], b[1][1] - a[1][1]
        head[i] = math.atan2(dy, dx)
        speed[i] = math.hypot(dx, dy) / max(b[0] - a[0], 1e-3)
    for i in range(n):
        if keys[i][4] is not None:
            continue
        a, b = max(i - 1, 0), min(i + 1, n - 1)
        turn = (head[b] - head[a] + math.pi) % (2 * math.pi) - math.pi
        rate = math.degrees(turn) / max(keys[b][0] - keys[a][0], 1e-3)       # degrees a second, + to the left
        # Unreal's roll is clockwise seen from behind: a left turn (+) banks the left side down, a negative roll
        keys[i][4] = max(-18.0, min(18.0, -0.45 * rate * min(1.0, speed[i] / 12.0)))


bank()
lines = ["# The fly-through film's camera path, written by tools/film_path.py (do not edit by hand).",
         "# <seconds> <eye x y z> <look x y z> <horizontal field of view> <roll>, Blender metres; portrait 1080x1920;",
         "# events below. Shots: reference/film.md."]
def wide(v, land):
    """The horizontal angle the engine takes: portrait from the vertical angle, landscape the same angle across."""
    return (land if land is not None else v) if LANDSCAPE else hfov(v)


if LANDSCAPE:
    lines[1] = lines[1].replace("portrait 1080x1920", "landscape 1920x1080")
lines += ["%.2f  %.2f %.2f %.2f  %.2f %.2f %.2f  %.1f  %.1f" % (t, *e, *l, wide(v, d), r) for t, e, l, v, r, d in keys]
lines += [" ".join(str(x) for x in ev) for ev in events]
out = Path(__file__).resolve().parent / "film" / ("flythrough_landscape.txt" if LANDSCAPE else "flythrough.txt")
out.parent.mkdir(exist_ok=True)
out.write_text("\n".join(lines) + "\n")
print("%s: %d keys, %.0f s, roll %.1f to %.1f" % (out, len(keys), keys[-1][0], min(k[4] for k in keys), max(k[4] for k in keys)))

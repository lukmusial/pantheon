"""The entrance numbers cut over the ground-floor arches: I to LXXVI, the four axial entrances unnumbered.

Research and sources: reference/sources.md ("Entrance numbers"). In short:
- 76 of the 80 arches were numbered; the four on the axes were not (Platner & Ashby 1929; CIL VI 1796 = 32263).
- Number I stood right of the south entrance as seen from the Caelian, LXXVI left of it (Colagrossi 1913, p. 85),
  so the numbers rise counter-clockwise seen from above: south, east, north, west. grid.arch_number() maps bays.
- Cut "on the facade just beneath the architrave" (Platner & Ashby), over the archivolt's crown; 34 cm high, about
  2 cm deep, painted red (the 2015 restoration's finds). Narrow strokes, small serifs at most.
- Written as on the stone (CIL, as Colagrossi copies it): IIII and VIIII added, not subtracted (XXIIII, XXXVIIII),
  but XL for forty (XL, XLI ... XLVIIII).
- Today XXIII to LIIII remain, on the standing north wall (bays 4 to 36). XXVI and XLVIII are marked lost or
  unread in the CIL list (Colagrossi prints xxvi in italics and leaves XLVIII out); they are left off the ruin.

Each letter is one shared mesh (I, V, X, L) placed once per letter: the 76 numbers are about 380 copies of four
small meshes. The cut is drawn, not modelled: every stroke is two flat strips 3 mm proud of the wall, split along
its middle, whose normals lean in towards the middle as the two faces of a V-cut do, so the sun lights one side of
a stroke and leaves the other dark. The strips carry their own normals, so they go in through trees.own(), which
swaps their data in after the kit's finish(). Past: painted red. Ruin: weathered, the edges eaten, no serifs.
"""

import math
import random

import grid as G
import kit as K
import trees as T
from parts import ARCHIVOLT, ENT_H, outer

H = .42                                   # letter height: published as 34 cm, but the photo of LII (sources.md) reads 40-45
THICK, THIN = .030, .020                  # stroke widths: thick and thin, as in Roman square capitals
GAP = .045                                # between letters
SURFACE, STEP = .003, .0012               # first strip in front of the wall; each further strip a little nearer
TILT = math.radians(50)                   # how far a V-cut face leans
SERIF, SERIF_H = .014, .022               # how far a serif reaches beyond its stroke, and its height
SOFFIT = G.STOREY_TOP[0] - ENT_H[0]       # underside of the ground storey's entablature
BASELINE = SOFFIT - .05 - H               # the letters hang just under it, as in the photos
LOST = {26, 48}                           # missing from today's run XXIII-LIIII (see above)


def roman(n):
    """The number as it is cut on the building: IIII and VIIII, but XL."""
    out = "L" * (n // 50) + ("XL" if n % 50 >= 40 else "X" * (n % 50 // 10))
    unit = n % 10
    return out + ("V" if unit >= 5 else "") + "I" * (unit % 5)


# --------------------------------------------------------------------------
# Letters: strokes as (from, to, width) in the letter's own frame, x across from its left edge, z up from the baseline
# --------------------------------------------------------------------------

WIDTH = {"I": THICK, "V": .20, "X": .21, "L": .15}


def strokes(ch):
    w = WIDTH[ch]
    if ch == "I":
        return [((w / 2, 0), (w / 2, H), THICK)]
    if ch == "V":
        return [((THICK / 2, H), (w / 2, 0), THICK), ((w / 2, 0), (w - THIN / 2, H), THIN)]
    if ch == "X":
        return [((THICK / 2, H), (w - THICK / 2, 0), THICK), ((THIN / 2, 0), (w - THIN / 2, H), THIN)]
    if ch == "L":
        return [((THICK / 2, 0), (THICK / 2, H), THICK), ((0, THIN / 2), (w, THIN / 2), THIN)]
    raise ValueError(ch)


def serifs(ch):
    """Horizontal (or, at the end of L's foot, upright) bars at the free ends: (centre, half length, upright)."""
    w = WIDTH[ch]
    top, foot = H - SERIF_H / 2, SERIF_H / 2
    if ch == "I":
        return [((w / 2, top), w / 2 + SERIF, False), ((w / 2, foot), w / 2 + SERIF, False)]
    if ch == "V":
        return [((THICK / 2, top), THICK / 2 + SERIF, False), ((w - THIN / 2, top), THIN / 2 + SERIF, False)]
    if ch == "X":
        return [((THICK / 2, top), THICK / 2 + SERIF, False), ((w - THICK / 2, foot), THICK / 2 + SERIF, False),
                ((THIN / 2, foot), THIN / 2 + SERIF, False), ((w - THIN / 2, top), THIN / 2 + SERIF, False)]
    if ch == "L":
        return [((THICK / 2, top), THICK / 2 + SERIF, False), ((w - SERIF_H / 2, THIN + .02), .03, True)]
    raise ValueError(ch)


class Glyph:
    """verts, triangles, UVs and normals for trees.own(); local frame as the kit's: X along, -Y out of the wall."""

    def __init__(self):
        self.v, self.t, self.n = [], [], []

    def strip(self, a, b, width, layer, rough=None):
        """A stroke from a to b: two halves, each leaning towards the middle line."""
        (x0, z0), (x1, z1) = a, b
        length = math.hypot(x1 - x0, z1 - z0)
        dx, dz = (x1 - x0) / length, (z1 - z0) / length
        px, pz = -dz, dx                                       # across the stroke
        y = -(SURFACE + STEP * layer)
        cuts = 1 if rough is None else max(3, int(length / .06))
        for side in (-1, 1):
            n = (-side * px * math.sin(TILT), -math.cos(TILT), -side * pz * math.sin(TILT))
            edge = [width / 2 * (1 if rough is None else rough.uniform(.8, 1.35)) for _ in range(cuts + 1)]
            for i in range(cuts):
                s0, s1 = i / cuts, (i + 1) / cuts
                q = [(x0 + (x1 - x0) * s, z0 + (z1 - z0) * s) for s in (s0, s1)]
                quad = [(q[0][0], y, q[0][1]), (q[1][0], y, q[1][1]),
                        (q[1][0] + side * px * edge[i + 1], y, q[1][1] + side * pz * edge[i + 1]),
                        (q[0][0] + side * px * edge[i], y, q[0][1] + side * pz * edge[i])]
                k = len(self.v)
                self.v += quad
                self.n += [n] * 4
                # front faces towards -Y: wind them so
                self.t += [(k, k + 1, k + 2), (k, k + 2, k + 3)] if side > 0 else [(k, k + 2, k + 1), (k, k + 3, k + 2)]

    def data(self):
        uv = [(-1000.0, -1000.0)] * len(self.v)                 # the stone material draws no joints here
        return self.v, self.t, uv, [(0.0, 0.0)] * len(self.v), self.n


def glyph(ch, worn):
    g, rng = Glyph(), random.Random("worn" + ch) if worn else None
    for layer, (a, b, w) in enumerate(strokes(ch)):
        g.strip(a, b, w * (1.15 if worn else 1.0), layer, rng)
    if not worn:                                                # serifs are the first to weather away
        for k, ((x, z), half, upright) in enumerate(serifs(ch)):
            a, b = ((x, z - half), (x, z + half)) if upright else ((x - half, z), (x + half, z))
            g.strip(a, b, SERIF_H, 2 + k)
    return g


# --------------------------------------------------------------------------
# Placing them
# --------------------------------------------------------------------------

def layout(text):
    """Left edges of the letters, the whole number centred on 0."""
    total = sum(WIDTH[c] for c in text) + GAP * (len(text) - 1)
    out, x = [], -total / 2
    for c in text:
        out.append(x)
        x += WIDTH[c] + GAP
    return out


def name(ch):
    return "ArchNumeral_" + ch


def carve(bay, stone):
    """outer_bay()'s hook: the number over this bay's ground-floor arch, in the past or in the ruin."""
    n = G.arch_number(bay)
    if n is None or stone not in ("Travertine", "TravertineOld"):
        return
    worn = stone == "TravertineOld"
    if worn and n in LOST:
        return
    material = "NumeralWorn" if worn else "NumeralRed"
    for ch in "IVXL":
        if name(ch) not in T.OWN:
            T.own(name(ch), material, glyph(ch, worn).data())
    f = outer(bay)
    a, b = f(-f.w / 2, 0.0, 0.0), f(f.w / 2, 0.0, 0.0)
    yaw = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))   # along the wall's flat face, reading left to right
    text = roman(n)
    for ch, x in zip(text, layout(text)):
        K.place(name(ch), f(x, 0.0, BASELINE), yaw)          # each letter's origin is its left edge
    PLACED[bay] = text


PLACED = {}


def check():
    assert BASELINE - (G.ARCH_CROWN[0] + ARCHIVOLT[-1][0]) > .05, "letters would sit on the archivolt"
    assert [roman(n) for n in (4, 9, 14, 19, 24, 29, 38, 39, 40, 44, 48, 49, 54, 74, 76)] == \
        ["IIII", "VIIII", "XIIII", "XVIIII", "XXIIII", "XXVIIII", "XXXVIII", "XXXVIIII", "XL", "XLIIII", "XLVIII", "XLVIIII",
         "LIIII", "LXXIIII", "LXXVI"]
    nums = [G.arch_number(b) for b in range(G.BAYS)]
    assert sorted(n for n in nums if n) == list(range(1, 77)) and [nums[b] for b in (0, 20, 40, 60)] == [None] * 4
    assert (nums[19], nums[21], nums[61], nums[59]) == (38, 39, 1, 76)
    widest = max(sum(WIDTH[c] for c in roman(n)) + GAP * (len(roman(n)) - 1) for n in range(1, 77))
    print("numbers: baseline %.2f, top %.2f, archivolt top %.2f, soffit %.2f; widest %.2f m" %
          (BASELINE, BASELINE + H, G.ARCH_CROWN[0] + ARCHIVOLT[-1][0], SOFFIT, widest))

"""The lettering of the games-day banners (blender/festive.py): S P Q R in Roman capitals with a border and a
laurel wreath, as a mask that the banner material (ue/scripts/material_lib.py build_banner_master) lays in gold
over the dyed wool. Evidence and what is reconstruction: reference/festive.md, "SPQR on the banners".

    tools/polychromy_venv/bin/python tools/banner_texture.py

Writes assets/textures/Festive/BannerSPQR.png (the vexillum, 1.44 x 1.78 m) and HangingSPQR.png (the cloth over
the axial arches' parapet, 3.9 m across), 1024 px square and 2048 x 1024; R the gold, G a dark edge round it
(the shadow of the raised embroidery on the wool), B a lighter line inside the gold (thread catching the light).
Both are drawn at the cloth's own proportions and then squeezed into the square; the UVs of festive.py undo it.
The letters: Big Caslon (macOS system font), the nearest to inscriptional capitals on this machine, made a little
heavier so they hold at the film's distance. Only the mask is kept; the font itself is not copied.
"""
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "assets", "textures", "Festive")
FONT = "/System/Library/Fonts/Supplemental/BigCaslon.ttf"
SS = 2                                   # drawn at twice the size, then reduced: smooth edges

# the vexillum: cloth 1.44 m across; its UV v runs along the whole profile, 1.93 m, of which the top 0.15 m
# go over the crossbar and the rest, 1.78 m, hang in front of it down to the fringe (festive.VEXILLUM_CLOTH)
BANNER_M = (1.44, 1.93)
BANNER_WRAP = 0.15
# the arch hanging: its UV v runs along the whole profile, 2.52 m, of which the lowest 1.77 m hang in front
# (festive.arch_hanging); the design keeps to that part
HANGING_M = (3.90, 2.52)
HANGING_FRONT = 1.77


def letters(d, text, centre, cap, max_width, font_path=FONT, weight=.035, gap=.16, dots=True):
    """Text centred at `centre`, capitals `cap` px high (less if it would be wider than max_width); `gap` extra
    space between letters (of cap); triangular stops between them at mid-height, as cut in inscriptions."""
    def layout(cap):
        probe = ImageFont.truetype(font_path, 400)
        b = d.textbbox((0, 0), "H", font=probe)
        font = ImageFont.truetype(font_path, max(8, int(400 * cap / (b[3] - b[1]))))
        stroke = max(1, int(cap * weight))
        boxes = [d.textbbox((0, 0), ch, font=font, stroke_width=stroke) for ch in text]
        total = sum(b[2] - b[0] for b in boxes) + cap * gap * (len(text) - 1)
        return font, stroke, boxes, total
    font, stroke, boxes, total = layout(cap)
    if total > max_width:
        cap *= max_width / total
        font, stroke, boxes, total = layout(cap)
    space = cap * gap
    x = centre[0] - total / 2
    hb = d.textbbox((0, 0), "H", font=font, stroke_width=stroke)
    y = centre[1] - (hb[1] + hb[3]) / 2
    for i, (ch, b) in enumerate(zip(text, boxes)):
        d.text((x - b[0], y), ch, font=font, fill=255, stroke_width=stroke, stroke_fill=255)
        x += b[2] - b[0]
        if dots and i < len(text) - 1:
            cx, cy, r = x + space / 2, centre[1], cap * .07
            d.polygon([(cx - r, cy - r * .8), (cx + r, cy - r * .8), (cx, cy + r)], fill=255)
        x += space
    return cap


def leaf(d, at, angle, length, width):
    """A laurel leaf: pointed at both ends, its axis at `angle` (radians) from its stalk end `at`."""
    ca, sa = math.cos(angle), math.sin(angle)
    pts = []
    for k in range(13):
        t = k / 12
        w = width * math.sin(math.pi * t) ** .8
        pts.append((t * length, w))
    pts += [(t, -w) for t, w in reversed(pts[1:-1])]
    d.polygon([(at[0] + u * ca - v * sa, at[1] + u * sa + v * ca) for u, v in pts], fill=255)


def wreath(d, centre, radius, leaf_len, leaves=11, stem=.012):
    """A corona of laurel: two branches from the bottom round to the top, the leaves in pairs pointing up the
    branch, a ribbon tied where the branches meet below, its ends hanging."""
    cx, cy = centre
    for side in (-1, 1):
        a0, a1 = math.radians(100), math.radians(262)      # from just right of the bottom up to near the top
        pts = []
        for k in range(41):
            a = a0 + (a1 - a0) * k / 40
            pts.append((cx + side * radius * math.cos(a), cy + radius * math.sin(a)))
        d.line(pts, fill=255, width=max(2, int(radius * stem * 2)), joint="curve")
        for k in range(leaves):
            t = (k + .6) / (leaves + .2)
            a = a0 + (a1 - a0) * t
            p = (cx + side * radius * math.cos(a), cy + radius * math.sin(a))
            tangent = (side * -math.sin(a), math.cos(a))                     # along the branch, towards its tip
            head = math.atan2(tangent[1], tangent[0])
            scale = 1.0 - .25 * t
            for out in (-1, 1):                                              # a pair: one outside the ring, one in
                leaf(d, p, head + out * side * .55, leaf_len * scale, leaf_len * .26 * scale)
        tip = (cx + side * radius * math.cos(a1), cy + radius * math.sin(a1))
        leaf(d, tip, math.atan2(math.cos(a1), side * -math.sin(a1)), leaf_len * .7, leaf_len * .2)
    # the tie and its two ends, short and fluttering out to the sides
    by = cy + radius
    d.ellipse([cx - radius * .08, by - radius * .06, cx + radius * .08, by + radius * .06], fill=255)
    for side in (-1, 1):
        for k in range(2):
            pts = [(cx + side * radius * .05, by + radius * .02)]
            for j in range(1, 7):
                t = j / 6
                pts.append((cx + side * radius * (.05 + .30 * t + .04 * k), by + radius * (.10 + .16 * t + .06 * k) + radius * .04 * math.sin(t * 7 + k)))
            d.line(pts, fill=255, width=max(3, int(radius * .045)), joint="curve")


def border(d, box, band, line):
    """A gold band inset from the cloth's edge and a thin line inside it."""
    x0, y0, x1, y1 = box
    d.rectangle([x0, y0, x1, y1], outline=255, width=int(band))
    g = band * 2.2
    d.rectangle([x0 + g, y0 + g, x1 - g, y1 - g], outline=255, width=max(2, int(line)))


def finish(mask, size, name):
    """Edge shadow and thread highlight from the gold mask; squeeze to the texture's size and save."""
    w, h = mask.size
    r = max(2, int(w * .004))
    halo = mask.filter(ImageFilter.MaxFilter(2 * r + 1)).filter(ImageFilter.GaussianBlur(r))
    edge = ImageChops.subtract(halo, mask)
    inner = mask.filter(ImageFilter.MinFilter(2 * r + 1))
    thread = ImageChops.subtract(mask, inner).filter(ImageFilter.GaussianBlur(r / 2))
    img = Image.merge("RGB", (mask, edge, thread)).resize(size, Image.LANCZOS)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    img.save(path)
    print("written", path, img.size)
    return img


def banner():
    W = 1024 * SS
    H = int(W * BANNER_M[1] / BANNER_M[0])
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    top = H * BANNER_WRAP / BANNER_M[1]                # below this the cloth hangs in front of the bar
    front_h = H - top
    m = W * .045
    border(d, (m, top + m * .8, W - m, H - m), W * .018, W * .006)
    letters(d, "SPQR", (W / 2, top + front_h * .30), W * .21, W * .80, weight=.05, gap=.15)
    wreath(d, (W / 2, top + front_h * .64), W * .17, W * .085)
    return finish(mask, (1024, 1024), "BannerSPQR.png")


def hanging():
    W = 2048 * SS
    H = int(W * HANGING_M[1] / HANGING_M[0])
    mask = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(mask)
    top = H * (1 - HANGING_FRONT / HANGING_M[1])       # where the cloth comes over the cornice to hang in front
    front_h = H - top
    m = front_h * .07
    border(d, (m, top + front_h * .14, W - m, H - m), front_h * .035, front_h * .012)
    mid = top + front_h * .14 + (H - m - top - front_h * .14) / 2
    letters(d, "SPQR", (W / 2, mid), front_h * .36, W * .46, weight=.05, gap=.20)
    for side in (-1, 1):
        wreath(d, (W / 2 + side * W * .335, mid - front_h * .04), front_h * .165, front_h * .085)
    return finish(mask, (2048, 1024), "HangingSPQR.png")


def preview(b, hg):
    """The masks over red wool, to look at."""
    def show(img):
        r, g, bl = img.split()
        wool = Image.new("RGB", img.size, (150, 18, 14))
        dark = Image.new("RGB", img.size, (60, 8, 6))
        gold = Image.new("RGB", img.size, (225, 170, 70))
        out = Image.composite(dark, wool, g)
        return Image.composite(gold, out, r)
    show(b).save(os.path.join(OUT, "BannerSPQR_preview.jpg"), quality=90)
    show(hg).save(os.path.join(OUT, "HangingSPQR_preview.jpg"), quality=90)


if __name__ == "__main__":
    preview(banner(), hanging())

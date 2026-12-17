"""Comparison sheets of the audience: the old look, the sample of the chosen look and the full look, from the
stills of the same viewpoints (tools/views/crowd_samples.txt) in renders/crowd_samples and renders/crowd_full.

    renders/crowd_full/sheet_v1_across_calm.jpg ... v4      one viewpoint, the three side by side, calm: the whole
                                                            frame above, the marked part enlarged below
    renders/crowd_full/sheet_v1_across_film100.jpg, v4      the same at the film's full internal resolution
    renders/crowd_full/sheet_excited.jpg                    the four viewpoints (rows) in the three, excited
    renders/crowd_full/sheet_closeup.jpg                    single figures: near ones at full size, far cards
                                                            through a long lens and enlarged
    renders/crowd_full/spacing_before_after.jpg             the seating on its grid and as it is now

    tools/polychromy_venv/bin/python tools/crowd_look_sheets.py
"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RENDERS = os.path.join(ROOT, "renders")
OUT = os.path.join(RENDERS, "crowd_full")
LOOKS = (("BEFORE: capsule ghosts", "crowd_samples/look0"), ("SAMPLE of look C", "crowd_samples/lookC"), ("NOW: real figures", "crowd_full/full"))
VIEWS = (("v1_across", "1 across the arena, stands 60-90 m away", (700, 330, 1340, 690)),
         ("v2_podium", "2 from the sand up a wedge, nearest about 17 m", (640, 520, 1280, 880)),
         ("v3_among", "3 among the spectators, nearest 2-4 m", (1000, 300, 1640, 660)),
         ("v4_film92", "4 the film at 92 s, low over the stands", (640, 420, 1280, 780)))


def font(size):
    for path in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def still(look, state, view):
    path = os.path.join(RENDERS, "%s_%s" % (LOOKS[look][1], state), "%s_past_ghosts.png" % view)
    return Image.open(path).convert("RGB") if os.path.exists(path) else Image.new("RGB", (1920, 1080), (60, 0, 0))


def label(draw, xy, text, size=30):
    draw.rectangle((xy[0], xy[1], xy[0] + draw.textlength(text, font=font(size)) + 16, xy[1] + size + 12), fill=(0, 0, 0))
    draw.text((xy[0] + 8, xy[1] + 4), text, fill=(255, 255, 255), font=font(size))


def save(img, name, most=3_900_000):
    path = os.path.join(OUT, name)
    quality = 90
    while True:
        img.save(path, quality=quality, subsampling=0 if quality > 80 else 2)
        if os.path.getsize(path) < most or quality <= 40:
            break
        quality -= 6
    print(path, "%.1f MB" % (os.path.getsize(path) / 1e6), "q%d" % quality)


def main():
    w, h = 1280, 720
    for state, note in (("calm", "Calm (excitement 0.2), the walk-through's quality (half internal resolution)."),
                        ("film100", "Calm, the film's quality (full internal resolution).")):
        for view, title, box in VIEWS:
            if state == "film100" and view not in ("v1_across", "v4_film92"):
                continue
            sheet = Image.new("RGB", (3 * w + 40, 60 + h + 20 + h + 20), (24, 24, 26))
            d = ImageDraw.Draw(sheet)
            d.text((20, 12), "Viewpoint %s. %s Below: the marked part enlarged 2x." % (title, note), fill=(255, 255, 255), font=font(30))
            for i, (name, _) in enumerate(LOOKS):
                im = still(i, state, view)
                x = 10 + i * (w + 10)
                small = im.resize((w, h), Image.LANCZOS)
                ImageDraw.Draw(small).rectangle([c * w // 1920 for c in box], outline=(255, 255, 0), width=2)
                sheet.paste(small, (x, 60))
                sheet.paste(im.crop(box).resize((w, h), Image.LANCZOS), (x, 60 + h + 20))
                label(d, (x + 8, 68), name)
            save(sheet, "sheet_%s_%s.jpg" % (view, state))
    w, h = 960, 540
    sheet = Image.new("RGB", (3 * w + 40, 60 + 4 * (h + 10)), (24, 24, 26))
    d = ImageDraw.Draw(sheet)
    d.text((20, 12), "Excited (excitement 0.9): viewpoints 1-4 (rows)", fill=(255, 255, 255), font=font(32))
    for r, (view, title, _) in enumerate(VIEWS):
        for i, (name, _) in enumerate(LOOKS):
            sheet.paste(still(i, "excited", view).resize((w, h), Image.LANCZOS), (10 + i * (w + 10), 60 + r * (h + 10)))
            label(d, (18 + i * (w + 10), 68 + r * (h + 10)), "%s, view %s" % (name.split(":")[0], title.split(",")[0]), 22)
    save(sheet, "sheet_excited.jpg")
    # single figures: (state, view, box in the still, caption); every crop is shown 640 px wide
    rows = (("calm", "v6_close", (640, 220, 1280, 780), "near figures (view 6, 45 degrees), full size"),
            ("excited", "v6_close", (640, 220, 1280, 780), "the same, excited"),
            ("calm", "v5_tele", (640, 260, 1280, 820), "cards about 25 m away through a long lens (view 5), full size"),
            ("calm", "v2_podium", (880, 640, 1040, 780), "cards about 20 m away in view 2, enlarged 4x"),
            ("calm", "v1_across", (1000, 440, 1160, 580), "cards about 70 m away in view 1, enlarged 4x"))
    cw, ch = 640, 560
    sheet = Image.new("RGB", (3 * cw + 40, 60 + len(rows) * (ch + 10)), (24, 24, 26))
    d = ImageDraw.Draw(sheet)
    d.text((20, 12), "Single figures", fill=(255, 255, 255), font=font(32))
    for r, (state, view, box, caption) in enumerate(rows):
        for i, (name, _) in enumerate(LOOKS):
            crop = still(i, state, view).crop(box)
            crop = crop.resize((cw, ch), Image.LANCZOS if crop.width >= cw else Image.BICUBIC)
            sheet.paste(crop, (10 + i * (cw + 10), 60 + r * (ch + 10)))
            label(d, (18 + i * (cw + 10), 68 + r * (ch + 10)), "%s: %s" % (name.split(":")[0], caption), 18)
    save(sheet, "sheet_closeup.jpg")
    # the seating: everyone on the grid of seats.bin (-ColosseumCrowdGrid) against the way they sit now
    views = (("v4_film92", "the film at 92 s"), ("v5_tele", "a long lens up a wedge"), ("v2_podium", "from the sand up a wedge"), ("v7_air", "across a sector from the top of the stands"))
    w, h = 960, 540
    sheet = Image.new("RGB", (2 * w + 30, 60 + len(views) * (h + 10)), (24, 24, 26))
    d = ImageDraw.Draw(sheet)
    d.text((20, 12), "Seating: on the grid (left) and as they sit now: groups, shifts, empty places (right)", fill=(255, 255, 255), font=font(30))
    for r, (view, title) in enumerate(views):
        for i, (folder, name) in enumerate((("crowd_full/grid_calm", "GRID"), ("crowd_full/full_calm", "NOW"))):
            path = os.path.join(RENDERS, folder, "%s_past_ghosts.png" % view)
            im = Image.open(path).convert("RGB") if os.path.exists(path) else Image.new("RGB", (1920, 1080), (60, 0, 0))
            sheet.paste(im.resize((w, h), Image.LANCZOS), (10 + i * (w + 10), 60 + r * (h + 10)))
            label(d, (18 + i * (w + 10), 68 + r * (h + 10)), "%s: %s" % (name, title), 22)
    save(sheet, "spacing_before_after.jpg", 1_450_000)


main()

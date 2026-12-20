"""Side-by-side comparison sheets: one row per viewpoint, one column per source (e.g. Mac app, web).

    python compare_sheet.py --out sheet.jpg --col "Mac app=<dir>" --col "Web deferred=<dir>" [--names a,b,c]
        [--width 800] [--title "..."]

Each column is a folder of PNG or JPG files named after the viewpoints (a web harness run's files may carry a
prefix: the first file whose name ends with the viewpoint's name is used). Missing images show as grey.
Needs Pillow (e.g. colosseum/tools/polychromy_venv/bin/python).
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont


def find(folder, name):
    for ext in (".png", ".jpg", ".jpeg"):
        p = os.path.join(folder, name + ext)
        if os.path.exists(p):
            return p
    for f in sorted(os.listdir(folder)):
        stem, ext = os.path.splitext(f)
        if ext.lower() in (".png", ".jpg", ".jpeg") and stem.endswith(name):
            return os.path.join(folder, f)
    return None


def font(size):
    for f in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--col", action="append", required=True, help="label=folder")
    ap.add_argument("--names", default="", help="viewpoints, comma separated (default: the first column's files)")
    ap.add_argument("--width", type=int, default=800, help="width of one image")
    ap.add_argument("--title", default="")
    a = ap.parse_args()
    cols = [c.split("=", 1) for c in a.col]
    names = [n for n in a.names.split(",") if n] or sorted(
        os.path.splitext(f)[0] for f in os.listdir(cols[0][1]) if f.lower().endswith((".png", ".jpg")))
    w = a.width
    h = w * 9 // 16
    head, label_h, pad = (60 if a.title else 0) + 40, 28, 8
    sheet = Image.new("RGB", (pad + len(cols) * (w + pad), head + len(names) * (h + label_h + pad)), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    if a.title:
        d.text((pad, 14), a.title, fill=(240, 240, 240), font=font(30))
    for j, (label, _) in enumerate(cols):
        d.text((pad + j * (w + pad), head - 34), label, fill=(240, 220, 160), font=font(24))
    for i, n in enumerate(names):
        y = head + i * (h + label_h + pad)
        d.text((pad, y + 2), n, fill=(200, 200, 200), font=font(20))
        for j, (_, folder) in enumerate(cols):
            p = find(folder, n)
            x = pad + j * (w + pad)
            if p:
                im = Image.open(p).convert("RGB")
                im = im.resize((w, im.height * w // im.width), Image.LANCZOS)
                sheet.paste(im.crop((0, 0, w, min(h, im.height))), (x, y + label_h))
            else:
                d.rectangle((x, y + label_h, x + w, y + label_h + h), fill=(90, 90, 90))
                d.text((x + 10, y + label_h + 10), "missing", fill=(255, 255, 255), font=font(20))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    sheet.save(a.out, quality=88)
    print(a.out, sheet.size)


if __name__ == "__main__":
    main()

"""Contact sheet: uv run --with pillow tools/contact.py out.jpg columns width image..."""
import sys
from PIL import Image, ImageDraw
out, cols, w, files = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:]
ims = [Image.open(f).convert("RGB") for f in files]
h = round(w * ims[0].height / ims[0].width)
sheet = Image.new("RGB", (w * cols, h * -(-len(ims) // cols)))
for i, (f, im) in enumerate(zip(files, ims)):
    t = im.resize((w, h), Image.LANCZOS)
    ImageDraw.Draw(t).text((8, 6), f.rsplit("/", 1)[-1][:-4], fill=(255, 90, 60))
    sheet.paste(t, (i % cols * w, i // cols * h))
sheet.save(out, quality=88)

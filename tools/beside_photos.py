"""Renders beside the real photos they were aimed at: tools/beside_photos.py <renders folder>. Needs pillow."""
import sys
from PIL import Image, ImageDraw

PAIRS = (("r_photo_c", "04_2022_Roma_Colosseo_Sostruzioni_voltate_a_botte_delle_grad.jpg", "Paolo Villa, CC BY-SA 4.0"),
         ("r_photo_i2", "0_Colosseum_Rome_111001_2a.jpg", "Wikimedia Commons, CC BY-SA 3.0"),
         ("r_photo_i7", "0_Colosseum_Rome_111001_7a.jpg", "Wikimedia Commons, CC BY-SA 3.0"),
         ("r_photo_a4", "Rom_Colosseum_Sept_2021_4.jpg", "Wikimedia Commons, CC BY-SA 4.0"))
W, H, T = 1200, 675, 34
out = Image.new("RGB", (2 * W, len(PAIRS) * (H + T)), "black")
draw = ImageDraw.Draw(out)
for row, (name, photo, credit) in enumerate(PAIRS):
    a = Image.open("%s/%s_ruin.png" % (sys.argv[1], name)).convert("RGB").resize((W, H), Image.LANCZOS)
    b = Image.open("reference/images/" + photo).convert("RGB")
    cut = b.width * H / W                        # same width of view, top and bottom trimmed to 16:9
    b = b.crop((0, round((b.height - cut) / 2), b.width, round((b.height + cut) / 2))).resize((W, H), Image.LANCZOS)
    y = row * (H + T)
    out.paste(a, (0, y + T)); out.paste(b, (W, y + T))
    draw.text((10, y + 6), "MY RENDER", fill="orange", font_size=20)
    draw.text((W + 10, y + 6), "REAL PHOTO  (%s)" % credit, fill="white", font_size=20)
out.save(sys.argv[1] + "/beside_photos.jpg", quality=90)

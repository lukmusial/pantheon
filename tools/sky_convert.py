# blender -b --factory-startup --python sky_convert.py -- <in.hdr> <out.exr> <preview.png>
# The upper half of an equirectangular sky (zenith to horizon), 16384 x 4096: RGB normalised so the clear blue sky at
# 30-60 degrees up, away from the sun, has luminance 1; the sun clamped; alpha = how much of the pixel is cloud.
import sys
import bpy
import numpy as np

src, dst, prev = sys.argv[sys.argv.index("--") + 1:][:3]
img = bpy.data.images.load(src)
W, H = img.size
a = np.empty(W * H * 4, np.float32)
img.pixels.foreach_get(a)
a = a.reshape(H, W, 4)[::-1]          # row 0 = zenith now
bpy.data.images.remove(img)
top = np.ascontiguousarray(a[: H // 2, :, :3])
del a
h = top.shape[0]
lum = top @ np.array([0.2126, 0.7152, 0.0722], np.float32)
# the sun: the brightest pixel
k = int(np.argmax(lum)); sy, sx = divmod(k, W)
sun_el = 90.0 - (sy + 0.5) / h * 90.0
print("SUN u=%.5f v_top=%.5f elevation=%.2f lum=%.1f" % ((sx + 0.5) / W, (sy + 0.5) / (2 * h), sun_el, lum[sy, sx]))
rb = top[..., 0] / np.maximum(top[..., 2], 1e-6)
x0, x1 = 0.55, 0.82
t = np.clip((rb - x0) / (x1 - x0), 0, 1)
mask = t * t * (3 - 2 * t)
# reference: clear sky 30-60 degrees up, more than 40 degrees from the sun
el = 90.0 - (np.arange(h) + 0.5) / h * 90.0
az = (np.arange(W) + 0.5) / W * 2 * np.pi
saz = (sx + 0.5) / W * 2 * np.pi
ce, se = np.cos(np.radians(el))[:, None], np.sin(np.radians(el))[:, None]
cosd = se * np.sin(np.radians(sun_el)) + ce * np.cos(np.radians(sun_el)) * np.cos(az[None, :] - saz)
sel = (mask < 0.05) & (el[:, None] > 30) & (el[:, None] < 60) & (cosd < np.cos(np.radians(40)))
ref = float(np.median(lum[sel]))
cl = lum[mask > 0.9]
lb = np.clip((lum / ref - 1.8) / 1.7, 0, 1)
mask = np.maximum(mask, lb * lb * (3 - 2 * lb))
print("REF clear-sky lum %.4f, n=%d; cloud lum p50 %.3f p99 %.3f max %.1f (normalised)" % (
    ref, int(sel.sum()), np.median(cl) / ref, np.percentile(cl, 99) / ref, cl.max() / ref))
print("cloud fraction above 10 deg: %.3f" % float(mask[el > 10].mean()))
top /= ref
# the sun: clamp to the brightest clouds, keeping the colour
cap = float(np.percentile(cl, 99.5) / ref) * 1.5
l2 = top @ np.array([0.2126, 0.7152, 0.0722], np.float32)
s = np.minimum(1.0, cap / np.maximum(l2, 1e-6))
top *= s[..., None]
print("CAP %.2f, pixels clamped %d" % (cap, int((s < 1).sum())))
out = np.concatenate([top, mask[..., None]], axis=2)[::-1].astype(np.float32)   # back to bottom-up for Blender
o = bpy.data.images.new("sky", W, h, alpha=True, float_buffer=True)
o.pixels.foreach_set(out.ravel())
o.filepath_raw = dst
o.file_format = "OPEN_EXR"
sc = bpy.context.scene
sc.render.image_settings.file_format = "OPEN_EXR"
sc.render.image_settings.color_depth = "16"
sc.render.image_settings.exr_codec = "ZIP"
sc.render.image_settings.color_mode = "RGBA"
o.save_render(dst, scene=sc)
# a small preview, tone-mapped
p = top[::16, ::16] / (1 + top[::16, ::16])
p = np.clip(p * 1.6, 0, 1) ** (1 / 2.2)
pm = np.concatenate([p, np.ones(p.shape[:2] + (1,), np.float32)], axis=2)[::-1]
q = bpy.data.images.new("prev", p.shape[1], p.shape[0], alpha=True)
q.pixels.foreach_set(pm.astype(np.float32).ravel())
q.filepath_raw = prev
q.file_format = "PNG"
q.save()
mm = np.repeat(mask[::16, ::16, None], 3, 2)
mm = np.concatenate([mm, np.ones(mm.shape[:2] + (1,), np.float32)], axis=2)[::-1]
r = bpy.data.images.new("mask", mm.shape[1], mm.shape[0], alpha=True)
r.pixels.foreach_set(mm.astype(np.float32).ravel())
r.filepath_raw = prev.replace(".png", "_mask.png")
r.file_format = "PNG"
r.save()
print("WROTE", dst, W, h)

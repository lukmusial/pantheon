"""Small tile mosaics of pixel creatures, in the manner of the street mosaics set on city walls: the easter egg
of the monument walk-throughs (first the Pantheon's seven, blender/build_pantheon.py; then the Colosseum's twenty).

mosaic() builds one as a mesh: a glazed tile (a low, slightly pillowed block) per letter of a design, on a bed of
grout. The colours go into the vertex colours as sRGB values, which the material M_InvaderTile
(shared/ue/scripts/material_lib.py, build_invader_tile) turns into linear ones. Export with colors_type="LINEAR".

The designs here are our own creatures, drawn for these games; none copies a real artist's work.
By default a mosaic is built about the origin in the Y-Z plane, facing +X (Blender axes), so that in Unreal (Y
flipped) it faces +X with its up on +Z: the game turns it onto its wall (AMonumentsInvaders in the shared plugin).

    blender -b --python shared/blender/invaders.py -- --out <folder> [--pitch 0.045] [--only a,b] [--sheet sheet.png]

writes SM_Invader_<design>.fbx for every design (and a preview sheet of them all).
"""

import math
import os
import random
import sys

try:
    import bpy
    from mathutils import Vector
except ImportError:           # the designs can be read without Blender (tests, previews)
    bpy = None

TILE_COLOURS = {"W": "#F2EFE6", "K": "#141416", "R": "#C8281E", "Y": "#F2C230", "G": "#2E8B3A", "P": "#6A2C91",
                "B": "#2456B4", "O": "#E8761E", "C": "#2BB3C4", "N": "#7B4A27", "S": "#A9ADB2", "M": "#D0407F",
                "L": "#8CCB3C", "grout": "#8F8C84"}

# One letter a tile (TILE_COLOURS), "." none. Drawn as seen, top row first.
DESIGNS = {
    # a murmillo's helmet, the fish crest in red
    "murmillo": ["....RRR....", "...RRRRR...", "...SSSSS...", "..SSSSSSS..", ".SSKKSKKSS.", ".SSSSSSSSS.", "SSS.SSS.SSS",
                 "S..SS.SS..S", "..S.....S.."],
    # a lion of the beast hunts, in its mane
    "lion": [".O.OOOOO.O.", "OOOYYYYYOOO", "OOYKYYYKYOO", "OOYYYYYYYOO", ".OYYYKYYYO.", ".OOYRRRYOO.", "..OOOOOOO..",
             ".Y.Y...Y.Y."],
    # a net-fighter with his trident (on the left as seen)
    "retiarius": ["Y.Y.Y......", "YYYYY..BB..", "..Y...BBBB.", "..Y..BWBBWB", "..Y..BKBBKB", "..YYYBBBBBB", "..Y...B..B.",
                  "..Y..B....B"],
    # the emperor's: purple, crowned with laurel
    "laurel": ["G.G.....G.G", ".GGG...GGG.", "..GPPPPPG..", ".PPWKPWKPP.", "PPPPPPPPPPP", "PP.PYYYP.PP", "P..P...P..P",
               "..PP...PP.."],
    # a legion's eagle
    "aquila": ["Y.........Y", "YY...Y...YY", "YYY.YYY.YYY", "YYYYYKYYYYY", ".YYYYOYYYY.", "..YYYYYYY..", "...YY.YY...",
               "..Y.....Y.."],
    # a wine jar on legs
    "amphora": ["..NNNNN..", "N..NNN..N", "NNNNNNNNN", ".NWKNWKN.", ".NNNNNNN.", "..NOOON..", "..NNNNN..", "...NNN...",
                "..N...N.."],
    # a bat of the cellars, red-eyed
    "bat": ["PP.......PP", "PPP.P.P.PPP", "PPPPPPPPPPP", "PPPPRPRPPPP", ".PPPPPPPPP.", "..P.PPP.P..", "....P.P...."],
    # a crab with raised claws
    "crab": ["RR.......RR", "R.R.....R.R", ".RR.RRR.RR.", "..RRRRRRR..", ".RRWKRWKRR.", "RRRRRRRRRRR", ".R.R...R.R.",
             "R...R.R...R"],
    # a lime-green octopus
    "octopus": ["...LLLLL...", ".LLLLLLLLL.", "LLLKLLLKLLL", "LLLLLLLLLLL", ".L.L.L.L.L.", "L.L.L.L.L.L", ".L...L...L."],
    # the sun with its rays
    "sol": ["O....Y....O", ".O..YYY..O.", "...YYYYY...", "YYYYKYKYYYY", "..YYYYYYY..", "...YRRRY...", ".O..YYY..O.",
            "O....Y....O"],
    # the she-wolf
    "lupa": [".S.......S.", ".SS.....SS.", ".SSSSSSSSS.", "SSWKSSSKWSS", "SSSSSSSSSSS", ".SSSSKSSSS.", "..SSRRRSS..",
             "...S.S.S..."],
    # Minerva's owl
    "noctua": [".N.......N.", ".NN.....NN.", ".NNNNNNNNN.", "NYYYNNNYYYN", "NYKYNNNYKYN", "NYYYNONYYYN", ".NNNNONNNN.",
               ".NWNWNWNWN.", "..NNNNNNN..", "..Y..Y..Y.."],
    # a dolphin of the fountain, swimming to the left as seen
    "delphinus": ["......C....", ".....CC....", "..CCCCCCC..", ".CCKCCCCCCC", "CCCCCCCCCC.", ".WWWCCCC...", "......CCC..",
                  ".......C.C."],
    # a snake, head at the top left
    "serpens": ["..GGGG.....", ".GKGGGG....", ".GGGG.GG...", "..R....GG..", "......GG...", "....GGG....", "...GG......",
                "...GGGGGGG.", "........GG."],
    # a theatre mask
    "persona": [".WWWWWWWWW.", "WWWWWWWWWWW", "WWKKWWWKKWW", "WWKKWWWKKWW", "WWWWWRWWWWW", "WRWWWWWWWRW", ".WRRRRRRRW.",
                "..WWWWWWW..", "...W.W.W..."],
    # a legionary's shield come alive
    "scutum": ["YRRRRRRRY", "RRRRYRRRR", "RRWKYWKRR", "RYYYYYYYR", "RRRRYRRRR", "RRRRYRRRR", "YRRRRRRRY", ".R.R.R.R.",
               "R.......R"],
    # a torch's flame
    "fax": [".....R.....", "....ROR....", "...ROYOR...", "..ROYYYOR..", "..OYKYKYO..", "..OYYYYYO..", "...OYYYO...",
            "....NNN....", "....NNN....", "...N.N.N..."],
    # a pigeon of today's Rome, looking left as seen
    "columba": ["...SSS.....", "..SKSSS....", "OSSSSSS....", "..MLSSSSS..", "...SSSSSSSS", "...SSSSSSS.", "....SSSSS..",
                ".....O.O..."],
    # an ice cream
    "gelato": ["...MMMMM...", "..MMWMMMM..", "..MMMMMMM..", "..YYYYYYY..", "...YKYKY...", "...YYYYY...", "....YRY....",
               "....YYY....", ".....Y....."],
    # one of the Colosseum's cats
    "cattus": [".K.......K.", ".KK.....KK.", ".KKKKKKKKK.", "KKLKKKKKLKK", "KKKKKOKKKKK", "KKKWKKKWKKK", ".KKKKKKKKK.",
               "..K.K.K.K.."],
}


def check_designs():
    for name, rows in DESIGNS.items():
        assert len({len(r) for r in rows}) == 1, name
        assert all(c in TILE_COLOURS or c == "." for r in rows for c in r), name
    # no two alike
    assert len({"/".join(r) for r in DESIGNS.values()}) == len(DESIGNS)


def mosaic(name, rows, centre=(0.0, 0.0, 0.0), right=(0.0, 1.0, 0.0), up=(0.0, 0.0, 1.0), pitch=0.045, seed=1, colours=None):
    """A tile mosaic as a mesh object: one tile per letter of rows, on a bed of grout, about centre in the plane of
    right and up (as the viewer sees it; it faces right x up). pitch is the spacing of the tiles in metres."""
    colours = colours or TILE_COLOURS
    centre, right, up = Vector(centre), Vector(right).normalized(), Vector(up).normalized()
    out = right.cross(up)
    rng = random.Random(seed)
    thick = 0.22 * pitch
    verts, faces, cols = [], [], []

    def block(cx, cy, half, z0, z1, inset, colour):
        base = len(verts)
        for z, h in ((z0, half), (z1, half - inset)):
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                verts.append(tuple(centre + right * (cx + sx * h) + up * (cy + sy * h) + out * z))
        faces.append((base + 4, base + 5, base + 6, base + 7))
        for k in range(4):
            faces.append((base + k, base + (k + 1) % 4, base + 4 + (k + 1) % 4, base + 4 + k))
        cols.extend([colour] * 5)

    def rgb(key, vary=0.0):
        h = colours[key]
        f = 1.0 + rng.uniform(-vary, vary)
        return tuple(min(1.0, f * int(h[i:i + 2], 16) / 255.0) for i in (1, 3, 5))

    w, h = len(rows[0]), len(rows)
    for r, row in enumerate(rows):
        for c, key in enumerate(row):
            if key == ".":
                continue
            cx, cy = (c - 0.5 * (w - 1)) * pitch, (0.5 * (h - 1) - r) * pitch
            block(cx, cy, 0.5 * pitch, 0.0, 0.45 * thick, 0.0, rgb("grout"))
            # set by hand: no two tiles quite in line or quite the same shade
            block(cx + rng.uniform(-0.025, 0.025) * pitch, cy + rng.uniform(-0.025, 0.025) * pitch,
                  0.455 * pitch, 0.3 * thick, thick * rng.uniform(0.92, 1.08), 0.07 * pitch, rgb(key, 0.06))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    attr = mesh.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="CORNER")
    for poly in mesh.polygons:
        for li in poly.loop_indices:
            attr.data[li].color = (*cols[poly.index], 1.0)
    mesh.color_attributes.active_color = attr
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def export(obj, path):
    """One mosaic to FBX, as the projects export their architecture (linear vertex colours, metres to centimetres)."""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=path, use_selection=True, mesh_smooth_type="FACE", colors_type="LINEAR",
                             apply_scale_options="FBX_SCALE_UNITS", add_leaf_bones=False, bake_anim=False)


def sheet(path, cell=24, cols=5):
    """A picture of every design, for checking them (Pillow)."""
    from PIL import Image, ImageDraw
    names = sorted(DESIGNS)
    rows = (len(names) + cols - 1) // cols
    cw, ch = 14 * cell, 13 * cell
    img = Image.new("RGB", (cols * cw, rows * ch), (40, 40, 40))
    d = ImageDraw.Draw(img)
    for i, n in enumerate(names):
        x0, y0 = (i % cols) * cw + cell, (i // cols) * ch + cell
        for r, row in enumerate(DESIGNS[n]):
            for c, k in enumerate(row):
                colour = TILE_COLOURS[k] if k != "." else TILE_COLOURS["grout"] if False else None
                if colour:
                    d.rectangle([x0 + c * cell, y0 + r * cell, x0 + (c + 1) * cell - 2, y0 + (r + 1) * cell - 2], fill=colour)
        d.text((x0, y0 + 11 * cell), n, fill=(230, 230, 230))
    img.save(path)


def main(argv):
    import argparse
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--pitch", type=float, default=0.045)
    p.add_argument("--pitches", default="", help="design=pitch,... for some designs")
    p.add_argument("--only", default="")
    p.add_argument("--prefix", default="SM_Invader_")
    a = p.parse_args(argv)
    check_designs()
    os.makedirs(a.out, exist_ok=True)
    pitches = dict((k, float(v)) for k, v in (kv.split("=") for kv in a.pitches.split(",") if kv))
    names = [n for n in sorted(DESIGNS) if not a.only or n in a.only.split(",")]
    for k, n in enumerate(names):
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        obj = mosaic(a.prefix + n, DESIGNS[n], pitch=pitches.get(n, a.pitch), seed=11 + k)
        export(obj, os.path.join(a.out, a.prefix + n + ".fbx"))
        print("invader %s: %d x %d tiles, %.2f x %.2f m" % (n, len(DESIGNS[n][0]), len(DESIGNS[n]), len(DESIGNS[n][0]) * pitches.get(n, a.pitch),
                                                           len(DESIGNS[n]) * pitches.get(n, a.pitch)))


if __name__ == "__main__":
    if bpy is None:
        check_designs()
        print("%d designs ok" % len(DESIGNS))
    else:
        main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])

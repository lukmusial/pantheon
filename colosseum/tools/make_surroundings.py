"""Writes reference/surroundings.json from the numbers in reference/surroundings_research.md: python3 tools/make_surroundings.py"""
import json
import math

SHIFT = 9.0     # the research's origin lies 9 m west of the building's centre (its OSM outline)


def p(e, n):
    return [round(e - SHIFT, 1), round(n, 1)]


def polar(d, bearing):
    return [d * math.sin(math.radians(bearing)), d * math.cos(math.radians(bearing))]


def along(c, bearing, half):
    dx, dy = polar(half, bearing)
    return [p(c[0] - dx, c[1] - dy), p(c[0] + dx, c[1] + dy)]


both, past, ruin = ["past", "ruin"], ["past"], ["ruin"]
# heights: metres above the Flavian ground (about 23 m above sea level)
hills = [
    {"name": "Palatine", "centre": p(-390, -185), "radii": [230, 150], "bearing": 135, "height": 27, "edge": 55,
     "note": "51 m a.s.l.; summit 417 m at 244 deg, NE edge 295 m at 257 deg"},
    {"name": "Caelian", "centre": p(100, -430), "radii": [380, 240], "bearing": 75, "height": 26, "edge": 75,
     "note": "almost 50 m a.s.l.; the slope starts behind Via Celio Vibenna"},
    {"name": "Oppian", "centre": p(400, 330), "radii": [220, 150], "bearing": 60, "height": 29, "edge": 150,
     "note": "about 51-55 m a.s.l. (estimate, from a surface model)"},
    {"name": "OppianSpur", "centre": p(30, 230), "radii": [120, 60], "bearing": 100, "height": 8, "edge": 55,
     "note": "Largo Gaetana Agnesi terrace: 5-10 m above the piazza (estimate)"},
    {"name": "Velia", "centre": p(-330, 95), "radii": [110, 70], "bearing": 30, "height": 7, "edge": 60,
     "note": "the saddle at the Arch of Titus is about 28 m a.s.l."},
    {"name": "Esquiline", "centre": p(750, 650), "radii": [450, 300], "bearing": 60, "height": 38, "edge": 220, "note": "estimate"},
    {"name": "Capitoline", "centre": p(-950, 330), "radii": [150, 100], "bearing": 30, "height": 24, "edge": 60, "note": "estimate"},
    {"name": "Aventine", "centre": p(-1150, -950), "radii": [350, 250], "bearing": 40, "height": 22, "edge": 100, "note": "estimate"},
]

temple_c = (-205, 68)
south_edge = [temple_c[0] - 50 * math.sin(math.radians(20)), temple_c[1] - 50 * math.cos(math.radians(20))]
landmarks = [
    {"type": "meta_sudans", "name": "MetaSudans", "states": both, "centre": p(-129, -15), "basin": 25.0, "base": 17.0, "height": 17.0},
    {"type": "colossus_base", "name": "Colossus", "states": past, "centre": p(-103, 73), "bearing": 110, "width": 16.5, "depth": 13.8,
     "base_height": 11.0, "statue": "apollo_belvedere", "statue_height": 35.0, "statue_turn": 20.0,
     "note": "facing not recorded: turned to face the Colosseum (choice)"},
    {"type": "colossus_base", "name": "ColossusMark", "states": ruin, "centre": p(-103, 73), "bearing": 110, "width": 9.0, "depth": 8.0},
    {"type": "temple", "name": "VenusRoma", "states": both, "centre": p(*temple_c), "bearing": 110, "width": 145.0, "depth": 100.0,
     "platform": 8.0, "z": -0.52, "temple": [110.0, 53.0, 25.0], "unfinished": True,
     "bell_tower": [-60.0, -30.0], "church": [-52.0, -12.0], "note": "c. 130 AD the temple was still being built: shown without its roof"},
    {"type": "arch", "name": "ArchConstantine", "states": ruin, "centre": p(-130, -50), "bearing": 103, "width": 25.9, "depth": 7.4,
     "height": 21.0, "attic": 6.2, "openings": [[6.5, 11.45, 0.0], [3.36, 7.4, -7.3], [3.36, 7.4, 7.3]],
     "columns": [-11.0, -4.45, 4.45, 11.0], "material": "TravertineOld", "column_material": "Giallo"},
    {"type": "arch", "name": "ArchTitus", "states": past, "centre": p(-302.2, 51.4), "bearing": 23, "width": 13.5, "depth": 4.75,
     "height": 15.4, "attic": 4.4, "openings": [[5.36, 8.3, 0.0]], "material": "Marble"},
    {"type": "arch", "name": "ArchTitusOld", "states": ruin, "centre": p(-302.2, 51.4), "bearing": 23, "width": 13.5, "depth": 4.75,
     "height": 15.4, "attic": 4.4, "openings": [[5.36, 8.3, 0.0]], "material": "TravertineOld"},
    {"type": "ludus", "name": "LudusMagnus", "states": both, "centre": p(225, -25), "bearing": 110, "width": 100.0, "depth": 72.0, "height": 10.0,
     "arena": [63.0, 42.0], "note": "whole complex about 60 x 90 m on the Marble Plan; drawn larger so its 63 x 42 m arena fits (estimate)"},
    {"type": "massing", "name": "BathsTrajan", "states": past, "centre": p(380, 210), "bearing": 120, "material": "Brick", "roof": True,
     "blocks": [[-160, 160, -160, -150, 12], [-160, 160, 150, 160, 12], [-160, -150, -150, 150, 12], [150, 160, -150, 150, 12],
                [-95, 95, -70, 70, 30], [-30, 30, -90, 90, 34]], "note": "on the Oppian, about 340 x 330 m (estimate)"},
    {"type": "massing", "name": "BathsTrajanRuin", "states": ruin, "centre": p(380, 210), "bearing": 120, "material": "BrickOld",
     "blocks": [[-160, -150, -150, 40, 9], [150, 160, -60, 150, 11], [-40, 40, 140, 160, 14], [-95, -80, -70, 10, 7]]},
    {"type": "massing", "name": "Claudium", "states": past, "centre": p(80, -290), "bearing": 110, "material": "Travertine", "roof": True,
     "blocks": [[-90, 90, -100, 100, 3], [-22, 22, -13, 13, 22]], "note": "Temple of Divus Claudius on the Caelian (estimate)"},
    {"type": "massing", "name": "Palace", "states": past, "centre": p(-430, -200), "bearing": 115, "material": "Brick", "roof": True,
     "blocks": [[-120, 40, -70, 70, 22], [40, 140, -90, 20, 28], [-60, 10, 70, 120, 16]], "note": "Domus Flavia and Augustana on the Palatine (estimate)"},
    {"type": "massing", "name": "PalaceRuin", "states": ruin, "centre": p(-430, -200), "bearing": 115, "material": "BrickOld",
     "blocks": [[-120, -40, -70, -60, 12], [40, 140, -90, -80, 18], [130, 140, -90, 20, 20], [-60, -50, 70, 120, 9]]},
]

roads = {
    "ruin": [
        {"name": "Fori Imperiali", "material": "Asphalt", "width": 30.0, "line": [p(-105, 119), p(-330, 230), p(-560, 340), p(-900, 500)]},
        {"name": "San Gregorio", "material": "Asphalt", "width": 25.0, "line": [p(-140, -70), p(-150, -190), p(-210, -590), p(-260, -900)]},
        {"name": "Celio Vibenna", "material": "Asphalt", "width": 12.0, "line": [p(-180, -125), p(-60, -128), p(110, -100), p(170, -40)]},
        {"name": "Labicana", "material": "Asphalt", "width": 20.0, "line": [p(130, 30), p(170, 20), p(480, -40), p(900, -140)]},
        {"name": "San Giovanni in Laterano", "material": "Cobbles", "width": 10.0, "line": [p(171, -10), p(500, -150), p(900, -320)]},
        {"name": "Nicola Salvi", "material": "Asphalt", "width": 10.0, "line": [p(-65, 139), p(30, 120), p(112, 95), p(150, 60)]},
        {"name": "Via Sacra (footpath)", "material": "Cobbles", "width": 8.0, "line": [p(-302, 51), p(-230, 20), p(-158, -3)]},
    ],
    "past": [
        {"name": "Via Sacra", "material": "Basalt", "width": 10.0, "line": [p(-302, 51), p(-230, 20), p(-158, -3), p(-140, -20)]},
        {"name": "to the Circus", "material": "Basalt", "width": 10.0, "line": [p(-140, -40), p(-150, -190), p(-210, -590)]},
        {"name": "Labicana", "material": "Basalt", "width": 8.0, "line": [p(140, 25), p(480, -40), p(900, -140)]},
        {"name": "to the Lateran", "material": "Basalt", "width": 8.0, "line": [p(160, -40), p(500, -170), p(900, -320)]},
        {"name": "up the Oppian", "material": "Basalt", "width": 7.0, "line": [p(60, 120), p(150, 200), p(250, 260)]},
    ],
}

trees = {
    "ruin": [
        {"name": "Colle Oppio park", "kind": "mixed", "centre": p(300, 240), "radius": 210, "count": 380},
        {"name": "Palatine", "kind": "mixed", "centre": p(-390, -185), "radius": 230, "count": 420},
        {"name": "Villa Celimontana", "kind": "mixed", "centre": p(250, -450), "radius": 150, "count": 240},
        {"name": "Caelian slope", "kind": "oak", "line": [p(-170, -145), p(-60, -150), p(100, -125)], "spacing": 9},
        {"name": "Fori Imperiali pines", "kind": "pine", "line": [p(-130, 140), p(-330, 245), p(-560, 360)], "spacing": 16},
        {"name": "Venus and Roma cypresses", "kind": "cypress", "lift": 8.0,
         "line": along(south_edge, 110, 60), "spacing": 10, "note": "13 cypresses along the platform's south edge"},
        {"name": "Colossus square", "kind": "oak", "centre": p(-103, 73), "radius": 3, "count": 3},
        {"name": "Ludus edge", "kind": "pine", "line": [p(180, -60), p(270, -95)], "spacing": 15},
    ],
    "past": [
        {"name": "Palatine gardens", "kind": "mixed", "centre": p(-390, -185), "radius": 220, "count": 90},
        {"name": "Caelian villas", "kind": "mixed", "centre": p(150, -420), "radius": 260, "count": 130},
        {"name": "Oppian gardens", "kind": "mixed", "centre": p(330, 320), "radius": 220, "count": 70},
        {"name": "Horti on the Esquiline", "kind": "mixed", "centre": p(750, 600), "radius": 280, "count": 160},
        {"name": "Venus and Roma precinct", "kind": "cypress", "lift": 8.0, "line": along(south_edge, 110, 50), "spacing": 14},
    ],
}

open_ = {
    "ruin": [
        {"name": "Palatine", "centre": p(-390, -185), "radius": 300}, {"name": "Forum", "centre": p(-480, 150), "radius": 230},
        {"name": "Colle Oppio", "centre": p(300, 240), "radius": 240}, {"name": "Villa Celimontana", "centre": p(250, -450), "radius": 170},
        {"name": "Circus Maximus", "centre": p(-650, -480), "radius": 260}, {"name": "Caelian church", "centre": p(-20, -320), "radius": 150},
        {"name": "Venus and Roma", "centre": p(-205, 68), "radius": 110}, {"name": "Ludus", "centre": p(225, -25), "radius": 75},
        {"name": "Arch", "centre": p(-130, -50), "radius": 60}],
    "past": [
        {"name": "Palace", "centre": p(-430, -200), "radius": 180}, {"name": "Venus and Roma", "centre": p(-205, 68), "radius": 110},
        {"name": "Ludus", "centre": p(225, -25), "radius": 75}, {"name": "Baths of Trajan", "centre": p(380, 210), "radius": 240},
        {"name": "Claudium", "centre": p(80, -290), "radius": 140}, {"name": "Forum", "centre": p(-480, 150), "radius": 180},
        {"name": "Circus Maximus", "centre": p(-650, -480), "radius": 260}, {"name": "Meta Sudans", "centre": p(-129, -15), "radius": 40},
        {"name": "Colossus", "centre": p(-103, 73), "radius": 35}],
}

city = {
    "ruin": {"pitch": 34.0, "density": 0.8, "reach": 1700.0, "clear": 60.0, "grid_bearing": 20.0, "kinds": "ABDE"},
    "past": {"pitch": 25.0, "density": 0.95, "reach": 1700.0, "clear": 45.0, "grid_bearing": 20.0, "kinds": "ABCE"},
}

out = {"note": "built by blender/surroundings.py and landmarks.py; numbers from reference/surroundings_research.md. Places: metres east and north "
               "of the Colosseum's centre (the research's origin moved 9 m east). Heights: metres above the Flavian ground (about 23 m a.s.l.).",
       "long_axis_bearing": 109.0, "hills": hills, "modern_ground": [], "landmarks": landmarks, "roads": roads, "trees": trees,
       "open": open_, "city": city, "areas": {
           "past": [{"name": "the valley's streets", "material": "Basalt", "outline": [p(*q) for q in (
               (-150, -30), (-150, 60), (-60, 130), (60, 140), (150, 90), (260, 30), (260, -70), (100, -120), (-60, -125), (-140, -90))]}],
           "ruin": [{"name": "Piazza del Colosseo and the way to the arch", "material": "Cobbles", "outline": [p(*q) for q in (
               (-160, -75), (-170, 10), (-120, 60), (-60, 110), (60, 115), (130, 60), (140, -30), (100, -95), (-60, -115))]}]}}
json.dump(out, open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "reference", "surroundings.json"), "w"), indent=1)
print("ok")

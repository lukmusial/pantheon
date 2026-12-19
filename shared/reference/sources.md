# Sources of the shared assets

The Pantheon and the Colosseum use these assets from `shared/assets/`. None of the files are in the
repository (`shared/.gitignore`); this file and the manifests record where each came from and under which
licence, so they can be fetched again. Sources used by only one of the projects stay in that project's
`reference/sources.md`, which points here.

## Statues

Every scan in the statue library `shared/assets/statues/raw/` (museum scans and open models from SMK,
Scan the World, threedscans.com, VIMUNE and others), with its author, licence and download page, is listed in
[`shared/assets/statues/manifest.md`](../assets/statues/manifest.md). Most allow only non-commercial use, and
adaptations must be shared under the same licence (CC BY-NC-SA 4.0), which is why both projects are
non-commercial. The normalised (`processed/`) and painted (`painted/`) versions are made by the projects'
`blender/process_statues.py` and by `shared/blender/paint_statues.py`; the paint is ours.

The Pantheon has normalised and painted 29 of the figures and places 25 in its niches, aediculae, attic and
portico (`pantheon/blender/build_pantheon.py`); the Colosseum places 32 in its arches, 17 of them the Pantheon's,
and Hadrian in the imperial box (`colosseum/reference/statues.json`, `colosseum/assets/statues/manifest.md`).

## Textures

ambientCG, licence CC0 1.0 (https://docs.ambientcg.com/license/), each set at https://ambientcg.com/view?id=<name>,
fetched as the JPG zip of the given resolution and unpacked to `shared/assets/textures/<name>_4K/` (the 2K sets to `<name>/`):

| Set | Resolutions | Used by |
|---|---|---|
| Granite002A | 2K, 4K | Pantheon, Colosseum |
| Granite004A | 2K, 4K | Pantheon, Colosseum |
| Marble006 | 2K, 4K | Pantheon, Colosseum |
| Marble012 | 2K, 4K | Pantheon, Colosseum |
| Marble014 | 2K, 4K | Pantheon, Colosseum |
| Marble021 | 2K, 4K | Pantheon, Colosseum |
| Metal008 | 4K | Pantheon, Colosseum |
| Metal048C | 4K | Pantheon, Colosseum |
| Plaster001 | 2K, 4K | Pantheon, Colosseum |
| Plaster002 | 4K | Pantheon |
| Travertine009 | 2K, 4K | Pantheon, Colosseum |

The build scripts use the 4K sets; the 2K sets are the Pantheon's first pass, kept for its older renders. The
Colosseum's folders of the shared sets are links into `shared/assets/textures/`; its other sets (ground, roads,
bark, leaves, roofing, fabric) are its own (`colosseum/reference/sources.md`, "Textures").

## Fire

JangaFX free VDB animations made with EmberGen, licence CC0
(https://jangafx.com/software/embergen/download/free-vdb-animations): "Small Campfire" (`SmallCampfireVDB.zip`)
and "Fire 01" (`Fire_01.rar`), kept as downloaded in `shared/assets/fire/dl/` and unpacked to
`shared/assets/fire/vdb/campfire/` and `fire01/`. `shared/blender/render_fire_flipbook.py` renders them to
flipbooks in Cycles and `shared/tools/assemble_flipbook.py` lays them out in `shared/assets/fire/flipbooks/`.
The Pantheon's braziers and torches use `campfire_2x128_16x16.png` and `campfire_smoke_2x128_16x16.png`; the
Colosseum's torches use `campfire_2x128_16x16.png` (a link in `colosseum/assets/fire/flipbooks/`).

## Software

The statue painter's models, all run locally in `shared/tools/polychromy_venv` (weights in its `models/`
folder): GroundingDINO (IDEA-Research/grounding-dino-base, Apache 2.0) and SAM 2.1 (facebook/sam2.1-hiera-large,
Apache 2.0) from Hugging Face, and the MediaPipe Face Landmarker (Apache 2.0). Versions are in
`shared/tools/polychromy/requirements.txt`.

# Shared by the Pantheon and the Colosseum

The two projects in this repository are built the same way: Blender scripts generate the architecture and
prepare the statues, Unreal Engine 5.9 Python scripts build the materials and the level, and a C++ module adds
the walk-through. The Colosseum began as a copy of many of the Pantheon's files and then went its own way. This
folder holds what the two now share, so that a fix or a new statue serves both.

`shared/` is laid out like a project folder, so a script moved here finds its companions by the same relative
paths as before (`ROOT` in these scripts is `shared/`):

| Folder | What is in it |
|---|---|
| `blender/` | The statue painter (`paint_statues.py`, run with the venv's Python, and its Blender half `polychromy_blender.py`), its colour and region settings for every statue (`polychromy_palette.json`, `polychromy_regions.json`), and the fire flipbook renderer (`render_fire_flipbook.py`) |
| `tools/` | The painter's Python package (`polychromy/`), its environment and model weights (`polychromy_venv/`, not tracked), its per-statue cache (`polychromy_cache/`, not tracked), and `assemble_flipbook.py` |
| `ue/scripts/` | `material_lib.py`, the Unreal material graphs of both projects |
| `ue/Plugins/Monuments/` | The shared Unreal plugin: the visitor, its HUD, the leak test and the invader count (being written; see below) |
| `web/` | Shared pieces of the browser versions |
| `assets/` | Downloaded and generated data, not tracked (`.gitignore`): the statue library (`statues/raw`, `processed`, `painted`), the ambientCG texture sets (`textures/`), the JangaFX fire simulations and flipbooks (`fire/`). `assets/statues/manifest.md` is tracked |
| `reference/` | `sources.md`: where every shared asset came from and its licence |

Run the shared scripts from `shared/`, for example
`cd shared && tools/polychromy_venv/bin/python blender/paint_statues.py <key>`, or with full paths from anywhere.
`pantheon/tools/polychromy_venv` and `colosseum/tools/polychromy_venv` are links to the shared environment, so
the projects' own tools that run with that Python are unchanged.

## How the projects use it

- **Statues.** One library for both. Each project normalises its scans with its own `blender/process_statues.py`
  (the Pantheon's sizes each figure for its niche; the Colosseum's `--raw` does the same for its new scans and
  then makes the arch figures, on a pedestal and cut to 150,000 triangles, in `colosseum/assets/statues/arches`).
  Both write to `shared/assets/statues/processed`, and `shared/blender/paint_statues.py` paints any key found there
  into `painted/`. The Pantheon's `ue/scripts/build_scene.py` imports from `painted/`; the Colosseum's statue list
  (`colosseum/reference/statues.json`) names its files under `../shared/assets/statues/`.
- **Materials.** `ue/scripts/material_lib.py` is the union of the Pantheon's `pantheon_materials.py` and the
  Colosseum's `material_lib.py`. Where the two had diverged it has options instead of two copies:
  `build_stone_master(path, ashlar=False)` adds the Colosseum's masonry joints when true, and
  `build_statue_master(path, marble_tex, look="pantheon")` takes `look="colosseum"` for statues in the sun (darker,
  rougher marble, opaque cloth, no moving eyes). The defaults are the Pantheon's, so its graphs did not change.
  The Pantheon's level scripts import it now; the Colosseum's will in phase 2.
- **Textures and fire.** The Pantheon reads `shared/assets/textures` and `shared/assets/fire` directly. In the
  Colosseum, the ten texture sets it shares and the campfire flipbook are links from its own `assets/` folders
  into `shared/assets`, so its scripts read them unchanged.

## What is shared and what is not

Compared file by file on 2026-12-19: "identical" means byte for byte.

| Candidate | Pantheon | Colosseum | Comparison | Decision |
|---|---|---|---|---|
| Statue painter | `blender/paint_statues.py`, `polychromy_blender.py` | the same | identical | Moved to `shared/blender/` |
| Painter settings | `blender/polychromy_palette.json`, `polychromy_regions.json` | the same files with 16 more statues | the Colosseum's are a superset; all 29 Pantheon entries and the defaults identical | The Colosseum's version moved to `shared/blender/` |
| Painter package | `tools/polychromy/` (8 files) | the same | identical | Moved to `shared/tools/polychromy/` |
| Painter environment, cache | `tools/polychromy_venv/`, `tools/polychromy_cache/` | a link to the Pantheon's venv; its own cache | no statue in both caches | Moved to `shared/tools/`; links left at both venv paths |
| Statue scans | 29 processed and painted, 100 raw files | 16 processed and painted, Hadrian, 25 raw; 17 of the Pantheon's painted figures used by path | no key in both | One library in `shared/assets/statues/` |
| Statue manifest, licences | `assets/statues/manifest.md` | `assets/statues/manifest.md` (the arch figures), `reference/statues.json` | different subjects | The Pantheon's manifest moved to `shared/assets/statues/` with the Colosseum's new scans added; the Colosseum's stays as the list of its arch figures |
| `process_statues.py` | normalises the Pantheon's scans to niche heights | `--raw` normalises new scans; makes the arch figures and their slots | diverged: different jobs | Kept in each project, both writing to the shared library |
| `process_capital.py`, the scanned Corinthian capital | used for the exedra columns | not copied; the Colosseum's capitals are modelled | Pantheon only | Stays in the Pantheon |
| Builder helpers (`Builder`, `order_column`, `cbox`, `slab_into`, `paving`, `hip_roof`, `block`, `refine`, `export_fbx`) | in `blender/build_pantheon.py` | rewritten as `blender/kit.py`, `parts.py`, `grid.py` (closed solids, ring UVs for ashlar joints, erosion, instancing) | diverged | Kept apart. A shared kit would mean moving the Pantheon onto the Colosseum's newer one and rebuilding every mesh |
| Material library | `ue/scripts/pantheon_materials.py` | `ue/scripts/material_lib.py` | of the top-level definitions, 25 identical, 2 diverged, 2 only in the Pantheon (the statue eyes), 22 only in the Colosseum | One library, `shared/ue/scripts/material_lib.py`, with options for the 2 diverged builders. Pantheon uses it; Colosseum in phase 2 |
| `build_scene.py` | the Pantheon's level | the Colosseum's levels | diverged: only `HERE` and `ROOT` identical, 5 names in both with different code | Kept apart; it now takes shared paths. Common helpers (FBX import tasks, spawning) can move to `shared/ue/scripts` later |
| Clouds | `ue/scripts/add_clouds.py`, the engine's cloud material | `clouds.py`, `clouds_options.py`, its own cloud material and a photographed sky | diverged | Kept apart |
| Fire flipbooks | `blender/render_fire_flipbook.py`, `tools/assemble_flipbook.py`, `assets/fire/` | the same scripts; one flipbook | scripts identical; the flipbook identical | Scripts to `shared/blender`, `shared/tools`; data to `shared/assets/fire`; the Colosseum's flipbook is a link |
| ambientCG textures | 11 sets in 21 folders (2K and 4K) in `assets/textures/` | 10 of the 4K sets (3 of their 10 files each) and 34 folders of its own | the 10 shared sets identical | The Pantheon's library moved to `shared/assets/textures`; the Colosseum's 10 copies replaced by links; its own sets stay |
| Megascans | `assets/megascans/` (Fab licence, not redistributable) | not used (the leak decal material came along unused) | Pantheon only | Stays in the Pantheon |
| Contact sheets | `tools/polychromy/contact_sheet.py` | the same, and `tools/contact.py`, `crowd_look_sheets.py` | the painter's identical; the others Colosseum only | The painter's moved with its package; the rest stays |
| Packaging | `tools/package_mac.sh` | none in the repository | Pantheon only | Phase 2: one script for both games |
| Film and render scripts | `ue/render.sh`, `film.sh`, `encode.sh` (Movie Render Queue films) | `ue/film.sh`, `tools/film_encode.sh`, `film_mix.py`, `film_path.py` | diverged | Kept apart |
| Walk-through C++ (visitor, HUD, game mode, leak test, shots and tour modes) | `ue/Pantheon/Source/Pantheon` | `ue/Colosseum/Source/Colosseum` (grown from a copy) | diverged | Being moved into the `Monuments` plugin; the Pantheon follows in phase 2 |
| Ghost mist | `F3GhostDriver`, `build_ghost_mist` | the same material builder, its own driver | the material identical | The material is in the shared library; the driver with the plugin in phase 2 |
| Ignore rules | `.gitignore` | `.gitignore` | | The rules for moved data moved to `shared/.gitignore`; both projects ignore the links |
| Licence files | `LICENSE`, `LICENSE-CONTENT` at the top | `colosseum/LICENSE`, `LICENSE-CONTENT` | content licences identical; code licences differ only in the paths they list | Unchanged |

## How the move was checked

Every moved file has the same SHA-1 as before (1,436 asset files). The material library was run against a
stand-in for Unreal's Python API that records every call: with its default options it makes exactly the calls the
Pantheon's old file made (11 builders, 2,109 calls), and with `ashlar=True` and `look="colosseum"` exactly the
Colosseum's (18 builders, 3,291 calls). The Blender scripts whose paths changed were run before and after and their
FBX files compared by mesh statistics, and the Pantheon's content was rebuilt and photographed from the same
viewpoints before and after. The numbers are in each project's `PLAN.md`, "Shared pipelines (2026-12-19)".

## Plan

1. **Phase 1 (done 2026-12-19).** The inventory above; the identical and reconcilable code, the statue library,
   the textures and the fire moved here; the Pantheon's scripts read from here; the Colosseum's Blender scripts,
   tools and asset paths too.
2. **Phase 2.** The Colosseum's Unreal scripts import `shared/ue/scripts/material_lib.py` with its options (a patch
   is prepared) and read the shared textures and fire without links. The Pantheon moves onto the `Monuments`
   plugin (visitor, HUD, leak test, the invader count, so the Pantheon shows "found N of 7" too). One packaging
   script for both games.
3. **Later, if worth it.** Common Unreal import and spawn helpers in `shared/ue/scripts`; the Pantheon's
   architecture on the Colosseum's building kit.

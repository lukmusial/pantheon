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
| `tools/` | The painter's Python package (`polychromy/`), its environment and model weights (`polychromy_venv/`, not tracked), its per-statue cache (`polychromy_cache/`, not tracked), `assemble_flipbook.py`, `package_mac.sh`, which makes the Mac app and disk image of either game, `facing_check.sh`, the inside-out surface check of both, `fifo_lock.sh`, a first-come lock, and `ue_env.sh`, where the engine is (`UE_ROOT`) |
| `ue/scripts/` | `material_lib.py`, the Unreal material graphs of both projects |
| `ue/Plugins/Monuments/` | The shared Unreal plugin: the visitor, its HUD, the hidden mosaics and their count, the leak test, the reach and free-floor tests (see below) |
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
  The level scripts of both projects import it (the Colosseum's since phase 2, with `ashlar=True` and `look="colosseum"`;
  its own copy is gone).
- **Textures and fire.** The Pantheon reads `shared/assets/textures` and `shared/assets/fire` directly. In the
  Colosseum, the ten texture sets it shares are links from its own `assets/textures` into `shared/assets` (its
  own sets lie beside them there), so its scripts read them unchanged; its torches read the fire flipbook from
  `shared/assets/fire`.
- **The walk-through.** Both `.uproject` files list `../../../shared/ue/Plugins` in `AdditionalPluginDirectories`
  and enable `Monuments`; both game modules depend on it. The plugin's `AMonumentsVisitor` walks with collision,
  climbs steps, flies, zooms, goes through the viewpoints (Tab), shows the help (H) and the status line
  (`AMonumentsHUD`), and runs the test modes `-<Game>Tour`, `-<Game>Shots=<file>`, `-<Game>InvaderTour=<folder>`
  and `-<Game>Quality=`; `Monuments::RunLeakTest`, `RunReach` and `FindFreeFloor` are the collision tests.
  `APantheonVisitor` and `AColosseumVisitor` subclass it and hand in their viewpoints, help text and test data; the
  Pantheon adds its exposure by place, its quality settings, the ghosts (G) and the films recorded from the game,
  the Colosseum its two states (past and ruin) and the switch between them.
- **The hidden mosaics.** `AMonumentsInvaders` counts finds ("Invader found: N of M", a chime, the help shows the
  count) and saves them in a SaveGame slot of the game's own. The Colosseum's twenty are listed in
  `colosseum/reference/invaders.json` (copied to `Content/Data`) and placed at run time from the meshes of
  `shared/blender/invaders.py`; the Pantheon's seven are part of its level (`place_invaders.py`) and its game mode
  hands the plugin a list made in code, which names each mosaic's level mesh, where to stand and how near to be.
- **Checks after structural changes.** When a round changes geometry (a Blender build or export, a mesh
  re-import, the web copies' geometry, actors added or moved), run the leak test (`Monuments::RunLeakTest`), the
  walk tests (`colosseum/tools/walk_tests.sh` for the Colosseum) and the inside-out surface check
  `shared/tools/facing_check.sh <pantheon|colosseum>`; rounds that change only textures, materials, sky, lighting,
  packaging or code skip them. The inside-out check (`ue/scripts/facing_check.py`) is also the first thing to run
  when a surface lights differently between the Mac and the web build: from the places a visitor can be it casts rays all round and fails any mesh
  that is seen mostly from its back, two-sided material or not. Such a mesh does not look broken; it only lights
  wrongly (Lumen gives it almost no bounce, a baked web build lights it pale), so it passes for a lighting
  problem. Blender's `recalc_face_normals` makes it: it turns an open sheet away from its own centre, which for
  a room's wall means away from the room (the Pantheon's drum walls, entrance and apse bays, inner dome and
  rosettes until 2026-12-21; `build_pantheon.py` now reverses them through `FACE_INWARD`).
- **Packaging.** `tools/package_mac.sh [version]` in each project sets its names, credits and the keys for the disk
  image's note and runs `shared/tools/package_mac.sh <project> [version]`: a Shipping build, symbols stripped, the
  credits, signed ad hoc with the app sandbox, `dist/<Name>.app` and `dist/<Name>-<version>-mac.dmg`.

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
| Material library | `ue/scripts/pantheon_materials.py` | `ue/scripts/material_lib.py` | of the top-level definitions, 25 identical, 2 diverged, 2 only in the Pantheon (the statue eyes), 22 only in the Colosseum | One library, `shared/ue/scripts/material_lib.py`, with options for the 2 diverged builders; both use it (the Colosseum since phase 2) |
| `build_scene.py` | the Pantheon's level | the Colosseum's levels | diverged: only `HERE` and `ROOT` identical, 5 names in both with different code | Kept apart; it now takes shared paths. Common helpers (FBX import tasks, spawning) can move to `shared/ue/scripts` later |
| Clouds | `ue/scripts/add_clouds.py`, the engine's cloud material | `clouds.py`, `clouds_options.py`, its own cloud material and a photographed sky | diverged | Kept apart |
| Fire flipbooks | `blender/render_fire_flipbook.py`, `tools/assemble_flipbook.py`, `assets/fire/` | the same scripts; one flipbook | scripts identical; the flipbook identical | Scripts to `shared/blender`, `shared/tools`; data to `shared/assets/fire`; the Colosseum's flipbook is a link |
| ambientCG textures | 11 sets in 21 folders (2K and 4K) in `assets/textures/` | 10 of the 4K sets (3 of their 10 files each) and 34 folders of its own | the 10 shared sets identical | The Pantheon's library moved to `shared/assets/textures`; the Colosseum's 10 copies replaced by links; its own sets stay |
| Megascans | `assets/megascans/` (Fab licence, not redistributable) | not used (the leak decal material came along unused) | Pantheon only | Stays in the Pantheon |
| Contact sheets | `tools/polychromy/contact_sheet.py` | the same, and `tools/contact.py` | the painter's identical; the others Colosseum only | The painter's moved with its package; the rest stays |
| Packaging | `tools/package_mac.sh` | `tools/package_mac.sh` (a copy, since the walk-through) | the same steps, different names, credits and key notes | One script, `shared/tools/package_mac.sh`; each project's `tools/package_mac.sh` only sets its names, credits and key notes |
| Film and render scripts | `ue/render.sh`, `film.sh`, `encode.sh` (Movie Render Queue films) | `ue/film.sh`, `tools/film_encode.sh`, `film_mix.py`, `film_path.py` | diverged | Kept apart |
| Walk-through C++ (visitor, HUD, game mode, leak test, shots and tour modes) | `ue/Pantheon/Source/Pantheon` | `ue/Colosseum/Source/Colosseum` (grown from a copy) | diverged | In the `Monuments` plugin; both games subclass its visitor and hand in their own viewpoints, help, exposure, quality and test data |
| Ghost mist | `F3GhostDriver`, `build_ghost_mist` | the same material builder, its own driver | the material identical; the drivers do different things (worshippers in the rotunda; gladiators and a crowd) | The material is in the shared library; each game keeps its driver |
| Ignore rules | `.gitignore` | `.gitignore` | | The rules for moved data moved to `shared/.gitignore`; both projects ignore the links |
| Licence files | `LICENSE`, `LICENSE-CONTENT` at the top | `colosseum/LICENSE`, `LICENSE-CONTENT` | content licences identical; code licences differ only in the paths they list | Unchanged |

## How the move was checked

Every moved file has the same SHA-1 as before (1,436 asset files). The material library was run against a
stand-in for Unreal's Python API that records every call: with its default options it makes exactly the calls the
Pantheon's old file made (11 builders, 2,109 calls), and with `ashlar=True` and `look="colosseum"` exactly the
Colosseum's (18 builders, 3,291 calls). The Blender scripts whose paths changed were run before and after and their
FBX files compared by mesh statistics, and the Pantheon's content was rebuilt and photographed from the same
viewpoints before and after. The numbers are in each project's `PLAN.md`, "Shared pipelines (2026-12-19)".

In phase 2 the Colosseum's materials were rebuilt from the shared library and photographed from 7 viewpoints
before (twice) and after: the change (mean 0.81 of 255) is within the run-to-run noise (0.89). The Pantheon on the
plugin: the leak test finds the same (0 of 28 seeds leak, every seed with the same number of cells), the tour
reaches its 9 viewpoints, the 14 README stills differ from before only by the status line the old shots mode drew
into them (without it, 0.72 against a noise of 0.71), and the invader tour finds all seven mosaics. The numbers are
in each `PLAN.md`, "Shared pipelines, phase 2 (2026-12-19)".

## Plan

1. **Phase 1 (done 2026-12-19).** The inventory above; the identical and reconcilable code, the statue library,
   the textures and the fire moved here; the Pantheon's scripts read from here; the Colosseum's Blender scripts,
   tools and asset paths too.
2. **Phase 2 (done 2026-12-19).** The Colosseum's Unreal scripts import `shared/ue/scripts/material_lib.py` with
   its options, and its fire flipbook from `shared/assets/fire`. The Pantheon is on the `Monuments` plugin
   (visitor, HUD, leak test, and the count of its seven mosaics). One packaging script for both games.
3. **Later, if worth it.** Common Unreal import and spawn helpers in `shared/ue/scripts`; the Pantheon's
   architecture on the Colosseum's building kit; the Colosseum reading the ten shared texture sets from
   `shared/assets/textures` without the links (its own sets would then move to a folder of their own).

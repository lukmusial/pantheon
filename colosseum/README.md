# The Colosseum, c. 130 AD and today

A reconstruction of the Flavian Amphitheatre in Rome, built at its published dimensions and rendered in Unreal
Engine 5. It is a walk-through app for macOS, a browser version, and films recorded from the engine. One key switches
between a games day about 130 AD and the ruin as it stands today; both states share one grid, so they line up exactly.

On the games day the awning is spread, painted statues stand in the arches, about 34,000 people sit in the tiers,
gladiators fight in the arena, Hadrian watches from the imperial box and the giver of the games from the box opposite.
Outside stand the Meta Sudans with its running water, the Colossus, the Temple of Venus and Roma and the valley's houses;
today, the Arch of Constantine and the excavated cellars.

Where the evidence runs out, the choices are marked as reconstructions in the notes under [`reference/`](reference/):
dimensions with their sources, the statues, the audience's dress and seating, the fight, the banners, the surroundings.

## The walk-through app

A Shipping build for macOS (Apple silicon, Metal SM6) made from `ue/Colosseum`.

| Keys | |
|---|---|
| W A S D, arrows, mouse | walk and look |
| Shift | walk briskly |
| F | fly; E or Space, Q or C move up and down |
| Tab | the next viewpoint |
| T | c. 130 AD or today |
| G | the crowd and the games, on and off |
| 1, 2, 3 | the crowd: half, three quarters, all |
| `-` `=`, mouse wheel | zoom; the right mouse button or Z, held, looks closer |
| `[` `]` | exposure |
| R | reset zoom and brightness |
| H, F1 | help |
| Esc | quit |

Twenty little tile mosaics hide in and around the building; the help counts those found.

## How it is built

| Step | Tool | Where |
|---|---|---|
| Architecture of both states, surroundings | Blender, Python | `blender/build_colosseum.py` on `grid.py`, `kit.py`, `ruin.py`, `surroundings.py`, `landmarks.py` |
| Statues for the 156 arches | Blender | `blender/process_statues.py`, `../shared/blender/paint_statues.py`; list in `reference/statues.json` |
| The audience | MakeHuman bodies, Blender cloth simulation | `blender/crowd_mh_cast.py`, `tools/crowd_build.sh` |
| The figures in the two boxes, the gladiators | MetaHuman bodies, Blender | `tools/metahuman/`, `blender/box_figures.py`, `blender/gladiator_kit/` |
| The fountain's water | Blender's and Niagara's liquid simulations | `tools/fountain_falls.sh`, `tools/fountain_near.sh` |
| Materials, import, the maps | Unreal Engine 5.9, Python | `ue/build.sh`, `ue/scripts/build_scene.py`, `../shared/ue/scripts/material_lib.py` (shared with the Pantheon) |
| The walk-through, the crowd, the fight, films | C++ | `ue/Colosseum/Source/Colosseum`, on the plugin shared with the Pantheon (`../shared/ue/Plugins/Monuments`) |
| The browser version | Unreal's Wasm platform | `tools/web_build.sh`, `tools/web_package.sh`, [`../shared/web/README.md`](../shared/web/README.md) |

Large and downloaded files (scans, textures, FBX exports, the Unreal content, renders) are not in the repository: the
scripts and manifests rebuild or fetch them, with the exceptions named below. The project was made on an Apple M5 Pro with
Unreal Engine 5.9.0, Blender 5.3 and Xcode 27.2. The scripts look for the engine in `/Users/Shared/Epic Games/UE_5.9`;
set `UE_ROOT` if it is elsewhere (`../shared/tools/ue_env.sh`).

## Rebuilding everything, in order

Run from this folder. Later steps read what earlier ones wrote; each script's header says what it needs.

1. **Downloads.** The statue scans (`../shared/assets/statues/manifest.md`), the ambientCG textures and the MakeHuman
   assets, listed in `reference/sources.md`; `tools/polychromy_venv` is the painter's Python environment (`../shared/README.md`).
2. **Drawn textures:** `tools/banner_texture.py`, `garland_atlas.py`, `latericium_texture.py`, `fountain_texture.py`.
3. **Statues:** `blender/process_statues.py -- --raw` (the new scans), `../shared/blender/paint_statues.py`, then
   `blender/process_statues.py` (the arch figures) and the same with `-- --slots` (who stands where).
4. **Architecture:** `blender -b --factory-startup --python-exit-code 1 --python blender/build_colosseum.py -- --state past
   --export assets/architecture/fbx`, the same with `ruin`; `tools/check_geometry.py` checks the sizes.
5. **Seats and audience:** `tools/export_seats.py`, `tools/crowd_places.py`; the base figures once with
   `blender/crowd_mh_cast.py`; `tools/crowd_build.sh` (figures, card atlases and textures; it writes "ready" to
   `assets/crowd/full/state`, and the Unreal build takes nothing else); `tools/sailors_place.py` and `blender/sailors.py`
   for the awning's crew.
6. **Figures of the boxes and gladiators:** `tools/metahuman/export.sh` (MetaHuman presets; the high-resolution face
   textures need a signed-in editor), `blender/box_figures.py` (the guards), `tools/seated_figures.sh` (the editor and the
   Vestal: hands, simulated clothes and their check), and the gladiators' kit as `assets/gladiators/README.md` says.
7. **Sound:** `reference/sound.md`.
8. **The Unreal module:** build `ColosseumEditor` (Mac, Development).
9. **The fountain's falls all round:** `tools/fountain_falls.sh`, a Blender bake; and the live fall near the visitor,
   `tools/fountain_near.sh live`.
10. **Unreal content:** `FOUNTAIN_REPLAY=none ue/build.sh` with nothing named: what the game spawns, statues, box figures,
    sound, crew, the two state maps, the sky and the mosaics. Then `ue/build.sh grooms` (the front rows' hair and beards, from
    the MetaHuman library), `tools/fountain_near.sh record` (the recorded near fall, taken in the game from the map just built)
    and `ue/build.sh past` (the map with it).
11. **The fight's recordings** for the films: `tools/record_phys.sh`.
12. **Checks:** `tools/walk_tests.sh <out> --keep-reach` walks both states and keeps the floods of every standing place in
    `assets/reach`, which the next step and the inside-out surface check (`../shared/tools/facing_check.sh colosseum`) read.
13. **The app:** `tools/package_mac.sh <version>` writes `dist/Colosseum.app` and `dist/Colosseum-<version>-mac.dmg`.
14. **The browser version:** `tools/web_build.sh sky,settings,phys,arch,package <out> Shipping -nodebuginfo`.

After a change, run only the steps from the changed one on. For the architecture alone, `tools/rebuild.sh <folder>` does
step 4, the stone materials and the two state maps, and takes stills. Any Unreal build of content that the browser shows
needs `tools/web_build.sh` again: the browser has its own copies.

**What cannot be rebuilt from the repository alone.** The first exports of Hadrian, his guards and the gladiators'
body (`assets/emperor/*/src`, `assets/gladiators/Gladiator_FullBody.fbx`) came from two test projects that are not here, and
MetaHuman content may not be published as files. The fountain's near fall is a new simulation each time it is recorded: the
same settings, not the same drops.

## Sources and credits

- **Dimensions and history:** `reference/dimensions.md` and `reference/sources.md`.
- **Statues:** museum scans and open models, listed with their licences in `../shared/assets/statues/manifest.md` and
  `reference/statues.json`. Most are non-commercial, so the project as a whole is for non-commercial use.
- **The audience:** MakeHuman system and community assets (CC0, two beards CC BY 4.0), credited in `reference/sources.md`.
- **The emperor, his party and the gladiators:** Epic's MetaHuman content, under the Unreal Engine licence, not included here.
- **Stone, metal and cloth textures:** ambientCG (CC0); some scanned surfaces from Quixel Megascans through Fab, not included.
- **Fire:** JangaFX's free fire simulations (CC0), rendered to flipbooks in Blender.

## Licence

- **Code** (`blender/`, `tools/`, `ue/scripts/`, `ue/Colosseum/Source/`, the project's configuration and the shell scripts):
  [MIT](../LICENSE).
- **Everything else** (this README, the research notes in `reference/`, the shot lists and the manifests):
  [CC BY-NC-SA 4.0](../LICENSE-CONTENT).
- **Third-party assets** keep their own licences.

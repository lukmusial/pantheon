# Browser versions (Unreal 5.9 Wasm: WebAssembly and WebGPU)

The scripts in this folder package an Unreal project of this repository for the web, run it in Chrome with the
engine's browser harness, take screenshots from a list of viewpoints and put them side by side with the Mac app's.
Both projects use them; nothing here is specific to one of them except the defaults named below. The engine's own
documentation is in `Engine/Platforms/Wasm/Docs/` of the engine (README.md first). The scripts look for the engine in
`/Users/Shared/Epic Games/UE_5.9`; set `UE_ROOT` if it is elsewhere (`../tools/ue_env.sh`).

The web runs Unreal's mobile renderer (the mobile deferred tier on desktop GPUs, the forward tier on phones). It
has no Nanite, Lumen, ray tracing, virtual shadow maps or volumetric fog, so a level lit by Lumen needs its own
lighting for the web. The Pantheon's web level is a copy of the Mac level with baked light (see "The Pantheon"
below); the Mac app and its level are not changed by any of this.

## What has to be installed

- emscripten 6.0.10 in `~/dev/emsdk` (`emsdk install 6.0.10`, `emsdk activate 6.0.10`). `env.sh` sets
  `WASM_EMSDK_ROOT` to it. Check with
  `"/Users/Shared/Epic Games/UE_5.9/Engine/Build/BatchFiles/RunUBT.sh" -Mode=ValidatePlatforms -Platforms=Wasm`,
  which prints `Wasm VALID`.
- A Python environment with Playwright and Brotli for the browser harness in `~/dev/ue-web-venv`
  (`python3 -m venv ~/dev/ue-web-venv`, then `~/dev/ue-web-venv/bin/pip install playwright brotli`). It drives the
  installed Google Chrome.
- Pillow for the comparison sheets: `colosseum/tools/polychromy_venv/bin/python` has it.

Run the commands from the repository root. `env.sh` is sourced by every script; source it yourself
(`. shared/web/env.sh`) to get `$UAT`, `$UE_PY`, `$WASM_TOOLS` and `$WEB_VENV_PY` in your shell.

## The scripts

| Script | What it does |
|---|---|
| `env.sh` | Paths of the engine, emscripten and the harness's Python |
| `package.sh` | Builds, cooks, stages and packages a project for the web, then runs the engine's stage check |
| `run.sh` | Loads a stage in Chrome with the engine's harness (`webrun.py`) and writes `result.json`, the console log and screenshots |
| `webshots.py` | Screenshots from a views file, through the project's shots mode (Development stages only) |
| `compare_sheet.py` | A sheet with one row per viewpoint and one column per source (Mac app, web, ...) |
| `engine_patches/apply.sh` | Puts our fix into the engine's browser harness (below) |
| `serve.sh` | Serves a stage locally with the headers a web build needs, to open it in a browser by hand |
| `with_lock.sh` | Runs a command while holding a mkdir lock (the GPU lock for browser runs, a project's content lock for cooks) |

### Package

    WEB_LOCK=<content lock folder> shared/web/package.sh <project.uproject> <output folder> [Development|Shipping] [BuildCookRun arguments]

The site ends up in `<output folder>/Wasm`; files that must never be published (symbols, UAT manifests) in
`<output folder>/Wasm-Debug`. `WEB_LOCK` names the project's content lock, taken while cooking. `WEB_COOKER_ARGS`
passes more arguments to the cooker; a level with baked light needs
`WEB_COOKER_ARGS="-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True"` when the project keeps
static lighting off for the Mac. Useful BuildCookRun arguments: `-map=/Game/Maps/X` (cook only that map),
`-nocompileeditor` (the editor is built and the C++ unchanged), `-skipcook` (only config or code changed).

A Development stage accepts engine arguments from the page's link (`index.html?args=...`) and is for testing only.
A Shipping stage drops them, writes no log, and is the one to publish.

### Run, measure, screenshot

    shared/web/with_lock.sh <GPU lock> shared/web/run.sh <stage>/Wasm <out> boot --headless

`boot` loads the page to `UE_RUN READY` and stays ten seconds. In `<out>/<load>/result.json`, `markers_s.ready`
is the time to READY in seconds from navigation, `bytes.before_ready` the bytes downloaded before it, `tier.ran`
the renderer tier and `counters.webgpu_errors` the WebGPU errors. Other fixtures: `idle` (a minute of frame
times), `perf`, `look`. Pass `--args "<engine arguments>"` for a Development stage. Headless Chrome runs
requestAnimationFrame at about 15 Hz, so frame rates need headed Chrome (`run.sh` without `--headless` opens an
off-screen window).

    shared/web/with_lock.sh <GPU lock> $WEB_VENV_PY shared/web/webshots.py --stage <stage>/Wasm --out <out> \
        --views <views file> --wait 5 --headless

The views file is the project's shots list. The harness writes it into the page's origin private file system
(OPFS), where the engine's `Saved` folder lives, starts the engine with `-PantheonShots=<file>` (`--switch` for
another project), and copies the engine's screenshots to `<out>/shots/`.

    colosseum/tools/polychromy_venv/bin/python shared/web/compare_sheet.py --out sheet.jpg \
        --col "Mac app=<folder>" --col "Web=<out>/shots" --title "..."

Still runs use the game's own view tour: the fixture `views_tour` (and `views_tour_quick` for intermediate rounds)
in each project's `Build/Wasm/fixtures.json`. The game waits at each viewpoint until the view is ready (the visitor
at rest, texture streaming idle, exposure settled, the Colosseum's near crowd placed, at least 100 frames; 7 s at
most), logs `HARNESS SHOT <view>` for the page shot and ends itself with `HARNESS EXIT 0`. That takes about 2 s a
view instead of 8. A still's sharpness varies by about 3 % with the exact frame taken (the anti-aliasing jitter),
with fixed waits as much as with the tour. For the Pantheon's shots list, pass `--args=-PantheonShotsReady`.

The engine writes no frame log on the web (`-UERunFrameLog` does not apply to Wasm), so frame times come from an
init script in the page (scratch tools, not in the repo).

The harness (`run_page.py` in the engine's `Platforms/Wasm/Build/Tools/web`, outside this repository) needs a local fix,
kept in `engine_patches/run_page.py.kill-pipe-holders.patch`: Chrome's crash reporter leaves Chrome's process tree and
keeps Chrome's error output pipe to the Playwright driver open, so the driver never saw Chrome end and every Colosseum run
hung after its end until the watchdog (exit 126). With the fix the harness ends every Chrome process that still holds the
driver's pipes, when it stops a run and before the final close. A run the harness stops is still killed before the game
exits. After installing or updating the engine:

    shared/web/engine_patches/apply.sh --check      is the fix in?
    shared/web/engine_patches/apply.sh              put it in (does nothing when it is)

### Page patches

The engine's page files (`Engine/Platforms/Wasm/Build/Template`: wasm-play.js, sw.js and the rest) stay as Epic ships
them. Our local fixes to them live here, in `page_patches/<file>.<name>.patch` (a unified diff of the engine's file).
`package.sh` applies each one to the engine's file, writes the result into the project's `Build/Wasm/Template/<file>`
for that run and removes it when the run ends. The engine's staging lets a project's `Build/Wasm/Template` replace a
template file of the same name (WasmPlatform.Automation.cs; the package log says "the project's Build/Wasm/Template
overrides the engine template"). If the engine's own file already has a patch's change, the patch is skipped. If a
patch does not apply either way, the package stops: an engine update changed that file, so redo the patch.

- `wasm-play.js.tab-during-cover.patch` (2026-12-21): Tab, the viewpoint key, quit the game when pressed while the
  page cover still showed. The page cancelled Tab's browser default only once the cover had lifted. During the load
  and the ready hold (up to 2.5 s after READY), Tab moved the focus off the canvas. If the browser had refused the
  game's pointer lock, the engine took that focus loss for a lost lock and sent Escape
  (`Wasm.EscapeOnPointerLockLoss`), and both games quit on Escape. The patch also cancels Tab during the loading,
  level and ready-hold covers. It leaves Tab alone on the click-to-start cover and on the error and end cards, where
  Tab moves between the page's own buttons. The engine file as it was before the fix is kept in
  `~/dev/monuments-work/load31/wasm-play.js.engine-orig`.
- `sw.js.late-from-ranges.patch` (2026-12-22): the late containers (pakchunk1 and up) no longer cross the link twice.
  Before READY the engine reads them as byte ranges, which the service worker stores; after READY the page loaded
  each one whole again (on the Pantheon 42 of pakchunk1's 44 MB twice, and the mips the game streams after READY,
  about 15 MB of pakchunk2, twice as well). Now that load is stitched in file order: the stored ranges come from the
  cache, ranges still on their way are waited for, and only the rest is fetched, by range, 4 MiB at a time. The
  stored copy is checked against the list's sha1 as before. The worker's own release of the late containers 20 s
  after the boot download is gone too (at 20 Mbit/s the Pantheon's start takes about 36 s, and those loads took
  link from the start); they now load only at the page's ready release. A worker registered as `sw.js?stitch=0` or
  `sw.js?late=timer` (a test knob; the page sets neither) behaves as the engine's does. Measured on the Pantheon's Shipping stage (load32): wire bytes
  in all 179 -> 125 MB at 50 Mbit/s; before READY at 20 Mbit/s 82 -> 67 MB, READY 40.0 -> 36.1 s.
  The same patch (load33, 2026-12-22) also answers a late container's read before READY from the ranges already read
  or on their way when they cover part of it, and fetches only the stretches no one has: neighbouring packages share
  compressed blocks (the Colosseum packs 256 KB blocks), and each read used to fetch its whole range, so the shared blocks
  crossed the link more than once (the Colosseum's level container: 104 MB of range answers for 81 MB). The answers are
  kept in the worker's memory until the whole file is stored (their Cache Storage writes queue behind the start's fills).
  The stitched load after READY lists each stretch it fetches the same way, so an engine read that falls in one (the
  Colosseum's ruin loads after READY, while its container is being stitched) waits for it instead of fetching it again.
  `sw.js?once=0` turns this part off. Measured on the Colosseum's Shipping stage: READY at 50 Mbit/s 33.1 -> 25.8 s,
  at 20 Mbit/s 73.8 -> 57.8 s; wire bytes in all 188 -> 160 MB at 50 Mbit/s (134 MB of content and a 23.5 MB program).

### GitHub Pages

Both games and a front page (`site/`) are at https://lukmusial.github.io/roma-aeterna/. The site is packed here, uploaded
to a release and published by a workflow started by hand:

    shared/web/pages_site.sh <Colosseum stage>/Wasm <Pantheon stage>/Wasm <output folder>
    gh release create <tag> <output folder>/web-site.tgz --prerelease --title "..." --notes "..."
    gh workflow run pages.yml -f tag=<tag>

Pages takes at most 1 GB; the site is about 500 MB. Test it first as Pages serves it: link `<output folder>/site` as
`<host folder>/roma-aeterna`, start `plain_serve.py <host folder>`, and give webrun.py
`--url http://127.0.0.1:8765/roma-aeterna/colosseum/` in place of `--stage`.

### Page scripts

`page_scripts/<file>.<name>.js` is added to the end of the stage's page file by package.sh:

- `touch`: the controls on phones and tablets (`?touch=1` shows them anywhere)
- `phone-resolution`: both games on Android drawn on the whole canvas, the Colosseum at 75 % of it (`?sharp=0`: half the canvas,
  for a slow phone; `?sharp=1`: the whole canvas on any touch screen)
- `phone-tests`: links for finding a fault on a phone out of reach: `?stats=1` (frames a second, the GPU), `?try=<name>[,<name>]`
  (one thing drawn another way; the names are in the script, the game reads them as `-MonumentsCVars=`)
- `safari-indirect-draws`: without it Safari stops the Colosseum once the crowd is in view

To add them to a stage that is already built, append them to its `wasm-play.js` and `wasm-compat.js` and delete those
files' `.br`.

### Serve by hand

    shared/web/serve.sh <stage>/Wasm 8900

then open `http://127.0.0.1:8900/index.html` in Chrome. The server sends the cross-origin isolation headers and
the Brotli files, as a real host must.

### Plan a deploy (never uploads)

    $UE_PY -I "$WASM_TOOLS/deploy/deploy.py" --stage <Shipping stage>/Wasm --host static --prefix <id> --out <plan folder>

writes `deploy-plan.txt`, `deploy-plan.json` and the host's configuration snippet (nginx, Apache) to the plan
folder. It checks the stage, lists every file with its content type and cache rule, and gives the switch,
rollback and cleanup steps. A person publishes it with their own credentials after reading the plan.

## The Colosseum

The browser version has its own maps under `/Game/Web/Maps`: the shared map with a procedural sky, and copies of the two
state maps with lighter meshes and collision. After any Mac build that changes what the browser shows:

    colosseum/tools/web_build.sh                                          settings, recordings and seats, the web's maps
    colosseum/tools/web_build.sh settings,phys,arch,package colosseum/dist/web/ship Shipping -nodebuginfo

The script's header explains the steps. It needs the walk tests' reach floods in `colosseum/assets/reach`
(`colosseum/tools/walk_tests.sh <out> --keep-reach`).

## The Pantheon

The Pantheon's browser version runs its own level, `/Game/Web/PantheonWeb`, a copy of the Mac level
`/Game/Maps/Pantheon` with baked light. The Mac app, its level and its project settings are not changed; the
web-only settings are in `pantheon/ue/Pantheon/Platforms/Wasm/Config/` (the web level as the default map, static
lighting allowed, world textures capped at 1024 pixels in `WasmDeviceProfiles.ini`).

Make the web level and bake its light (takes the Pantheon content lock; logs in `pantheon/dist/web/logs/`):

    pantheon/tools/web_build.sh Preview

`ue/scripts/web_level.py` does the level: it copies the Mac level, gives the architecture copies of its meshes
with lightmap UVs (`/Game/Web/Meshes`), makes the sun and the sky light static, keeps the oculus spot light and
the fires movable, adds reflection captures, a Lightmass importance volume and a soft shaft under the oculus
(`/Game/Web/M_WebShaft`), and marks the materials of the baked meshes for static lighting. Then Lightmass bakes
it. The quality argument is Lightmass's (`Preview`, `Medium`, `High`, `Production`); `none` skips the bake, and
a second argument picks steps, for example

    PANTHEON_WEB_SHAFT=0.012 pantheon/tools/web_build.sh none usage,shaft,save

re-makes the shaft and re-marks the materials on the baked level without a new bake.

Most of the architecture is textured in world space (the triplanar stone material), so those meshes have an empty
texture UV channel, and lightmap UVs generated from it collapse to a single point; the bake then comes out black.
`web_level.py` unwraps a lightmap channel for those meshes itself with Geometry Script, which is why `web_build.sh`
starts the editor with `-EnablePlugins=GeometryScripting` (for that run only; the `.uproject` does not change).
The editor's lightmap density view (`viewmode lightmapdensity`) shows whether the lightmap UVs are sound: a grid
on every surface, never a flat colour. Two more things to keep in mind when changing the script: an editor
commandlet does not build mesh render data, so the mesh functions that read it (the LOD count, the LOD build
settings, the box UV projection) fail quietly there, and setting a mesh's lightmap channel the usual way clamps
it back to 0 (the script sets it without a change notification). Run
`pantheon/tools/web_build.sh none usage,save` after anything rebuilds the project's master materials: a material
without the static lighting usage is drawn with the engine's default material in the cooked game.

Two things make Lightmass work on this Mac, and `web_build.sh` does both: the editor commandlet needs
`-messaging` (without it Lightmass never hears from the editor and the bake hangs), and `UnrealLightmass`, an
x86_64 program that runs under Rosetta, needs `ROSETTA_ADVERTISE_AVX=1` in its environment (its Embree library
requires AVX2, which Rosetta reports only with that variable; without it Lightmass stops on a failed check).

Package, take the comparison shots and make a sheet:

    pantheon/tools/web_package.sh pantheon/dist/web/dev Development
    pantheon/tools/web_package.sh pantheon/dist/web/ship Shipping -nodebuginfo
    shared/web/with_lock.sh <GPU lock> $WEB_VENV_PY shared/web/webshots.py --stage pantheon/dist/web/dev/Wasm \
        --out <out> --views pantheon/ue/shots/web_compare.txt --wait 5 --headless
    colosseum/tools/polychromy_venv/bin/python shared/web/compare_sheet.py --out pantheon/renders/web/sheet.jpg \
        --col "Mac app=pantheon/renders/web/mac" --col "Web=<out>/shots"

`web_package.sh` gives the cooker static lighting and the web level as its default and startup map, so that
only the web level is cooked: the cooker reads the project's own map settings, not the Wasm platform's, and
would otherwise cook the Mac level and its meshes as well (about 95 MB more).

## Shaders made before they are needed

A browser compiles each shader pipeline the first time something is drawn with it, and until then the game leaves that object
out: things appeared suddenly while walking, on a phone above all. Each game carries a list of the pipelines it uses
(`<game>/ue/<Game>/Build/Wasm/PipelinePrewarm/*.jsonl`, one for each renderer), which it compiles at the start. Record again
after a change to materials or renderer settings: run a Development build with `?args=-WebGPUPipelineRecord` through every
viewpoint in both eras and the fights, on a phone profile and on a desktop (the Pantheon also with `&tier=deferred`), save the
console with its lines uncut, then

    python3 -I "$UE/Engine/Platforms/Wasm/Build/Tools/web/pipeline_list.py" --out <game>/ue/<Game>/Build/Wasm/PipelinePrewarm <console.log>...

The game's log (Development) says how many draws were skipped while a pipeline compiled.

# Ancient Rome in Unreal Engine 5: the Pantheon and the Colosseum

Two reconstructions of Roman buildings as they may have looked when new, built at their measured dimensions in
Blender and Unreal Engine 5.9, each a walk-through app for macOS with films recorded from the engine.

**Walk through both in the browser: https://lukmusial.github.io/roma-aeterna/** (a desktop browser with WebGPU; tested in
Chrome on a Mac).

| Folder | |
|---|---|
| [`pantheon/`](pantheon/README.md) | Hadrian's Pantheon, c. 126 AD: the rotunda with its coloured marbles, painted statues and the dome as the night sky, the portico and the forecourt. Screenshots, keys and how it is built are in its README |
| [`colosseum/`](colosseum/README.md) | The Flavian Amphitheatre on a games day, and the ruin as it stands today, switched with one key. Keys, how it is built and the rebuild order are in its README |
| [`shared/`](shared/README.md) | What the two share: the statue library and its painter, the Unreal material library, the ambientCG textures, the fire flipbooks, and the walk-through's Unreal plugin |

Each project keeps its own Blender scripts (`blender/`), Unreal project and Python level scripts (`ue/`), tools,
research notes (`reference/`) and asset manifests. Large and downloaded files (scans, textures, FBX exports, the
Unreal content, renders) are not in the repository: the scripts and manifests rebuild or fetch them. Their
sources and licences are in `shared/reference/sources.md`, `shared/assets/statues/manifest.md` and each project's
`reference/sources.md`. Several of the statue scans are CC BY-NC-SA, so the projects are for non-commercial use.

Made on an Apple M5 Pro with Unreal Engine 5.9.0, Blender 5.3 and Xcode 27.2.

## Licence

Code (the Blender, Unreal and tool scripts, the C++ sources and the project configuration): [MIT](LICENSE).
Everything else made for the projects (screenshots, READMEs, research notes, shot lists, manifests):
[CC BY-NC-SA 4.0](LICENSE-CONTENT). Third-party assets keep their own licences.

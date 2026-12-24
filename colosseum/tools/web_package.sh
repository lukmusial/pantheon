#!/bin/bash
# Package the Colosseum's browser version (UE 5.9 Wasm) with the web-only cook switches.
#
#   colosseum/tools/web_package.sh <output folder> [Development|Shipping] [more BuildCookRun arguments]
#
# e.g. colosseum/tools/web_package.sh colosseum/dist/web/ship2 Shipping -nodebuginfo
# The cooker reads the editor's (the Mac's) project settings, not Platforms/Wasm/Config, so the switches that must hold
# while the web is cooked are passed to it here; the Mac package never sees them:
# - meshes at the default collision complexity cook no triangle collision (statues, the crowd's figures, the kit; the
#   web runtime has the same value in WasmEngine.ini; the architecture is set to complex-as-simple and keeps its own);
# - content the web never draws is not cooked: the MetaHuman tracking plugin's content (always cooked by a plugin rule)
#   and the hair grooms (strands do not draw on the web; the emperor's and the MetaHuman library's).
# - the state maps are the web's copies with lighter architecture (/Game/Web/Maps, ue/scripts/web_arch.py; AColosseumTime
#   loads them under PLATFORM_WASM): -map names the maps to cook, so the Mac's Past and Ruin and their meshes are not cooked;
# - the shared map is the web's copy too (/Game/Web/Maps/Colosseum: procedural clouds on a sky dome in place of the Mac's
#   volumetric clouds, ue/scripts/clouds_options.py "web"); the web starts there (Platforms/Wasm/Config/WasmEngine.ini),
#   and the cooker is told the same default maps, or it cooks the Mac's shared map and its cloud textures as well.
# The build is chunked (Platforms/Wasm/Config/WasmGame.ini): WasmPakFileRules.ini puts the project's packages in later
# chunks ([ColosseumWebLateLevel] the maps and their content, [ColosseumWebLateMips] the streamed mips), which the page loads
# after the game is ready, reading only what the start needs as ranges before (progressive loading, load33).
# Engine plugins the web content does not use are left out of the browser program: Colosseum.uproject lists them with
# "PlatformDenyList": ["Wasm"] (the Mac editor and app keep them; the list comes from an asset-registry scan of every
# cooked web package, load33, as the Pantheon's). The cooker still mounts their content, so the ones with a Content folder
# are named to it as never-cook folders (a list made here from the .uproject at every run), or it would cook their packages
# against classes the browser program no longer has. A plugin the web content comes to need must come off the list.
# Takes the Colosseum content lock while cooking (queued through shared/tools/fifo_lock.sh); the site is <output folder>/Wasm.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${1:?usage: web_package.sh <output folder> [Development|Shipping] [BuildCookRun arguments]}
CONFIG=${2:-Development}
shift $(( $# >= 2 ? 2 : $# ))
export WEB_LOCK=${COLOSSEUM_LOCK:-$HOME/dev/monuments-work/mono/colosseum.lock}
# a caller that already holds the lock (fifo_lock.sh <lock> web_package.sh ...) would wait on itself forever: skip it then
holder=$(cat "$WEB_LOCK/pid" 2>/dev/null); p=$$
while [ -n "$holder" ] && [ "${p:-1}" -gt 1 ]; do
    if [ "$p" = "$holder" ]; then unset WEB_LOCK; break; fi
    p=$(ps -o ppid= -p "$p" | tr -d ' ')
done
# otherwise queue for the lock first come, first served (RULES.md): run this script again under fifo_lock.sh, which
# holds the lock (with its pid file) for the whole cook; shared/web/package.sh must not take a bare mkdir lock itself
if [ -n "${WEB_LOCK:-}" ] && [ -z "${WEB_PACKAGE_IN_LOCK:-}" ]; then
    L=$WEB_LOCK; unset WEB_LOCK
    WEB_PACKAGE_IN_LOCK=1 exec "$ROOT/shared/tools/fifo_lock.sh" "$L" bash "$0" "$OUT" "$CONFIG" "$@"
fi
unset WEB_LOCK
. "$ROOT/shared/tools/ue_env.sh" || exit 1
# the never-cook list for the plugins left out of the browser program (see above)
NEVERCOOK=$(mktemp -t colosseum_web_nevercook)
trap 'rm -f "$NEVERCOOK"' EXIT
/usr/bin/python3 -I - "$ROOT/colosseum/ue/Colosseum/Colosseum.uproject" "$NEVERCOOK" "$UE_ROOT" <<'PY' || exit 1
import glob, json, os, sys
project, out, ue = sys.argv[1:4]
denied = [p['Name'] for p in json.load(open(project))['Plugins'] if 'Wasm' in p.get('PlatformDenyList', [])]
found = {}
for root in (ue + '/Engine/Plugins', ue + '/Engine/Platforms', os.path.dirname(project) + '/Plugins'):
    for f in glob.glob(root + '/**/*.uplugin', recursive=True):
        found.setdefault(os.path.basename(f)[:-8], os.path.dirname(f))
with open(out, 'w') as f:
    f.write('# plugins denied for Wasm in Colosseum.uproject, with content (colosseum/tools/web_package.sh)\n')
    f.writelines('/%s\n' % n for n in denied if n in found and os.path.isdir(found[n] + '/Content'))
PY
# (-NEVERCOOKDIR, not an -ini:Game override of DirectoriesToNeverCook: an -ini:Game override of the packaging settings
# made the cooker drop the project's MapsToCook, and the stage came out without the maps)
# Textures are encoded with Oodle Texture RDO for the web only (lambda 20; 30 in round 11d softened the ruin wall; the Wasm profile lowers normal maps and
# the sky to 10): the BC blocks are chosen to pack smaller in the containers, which are compressed anyway. The Mac cook
# keeps the project default (no RDO). COLOSSEUM_WEB_RDO=False / COLOSSEUM_WEB_RDO_LAMBDA=<n> change it.
# The engine textures only the desktop renderer loads (the 64-slice blue noise, Substrate's glint tables; the web's mobile
# renderer loads the 8-slice blue noise and no glints, UnrealEngine.cpp LoadBlueNoiseTexture / SceneRendering.cpp) are
# not named to the web cooker, so they are not cooked as startup packages; Platforms/Wasm/Config/WasmEngine.ini names
# the same for the web runtime.
# The 64-slice vector blue noise is loaded by every renderer while r.VolumetricCloud is on, but only Lumen, virtual shadow
# maps, hair strands and volumetric clouds sample it, none of which the web draws (no cloud in the web maps): the web
# names the 8-slice scalar one in its place (2.1 MB less; SceneRendering.cpp LoadVector2BlueNoiseTexture).
# The MetaHuman eye and teeth materials (Lookdev_UHM/Eye, /Teeth: about 5 MB of textures) are not cooked for the web: the
# emperor's and the guards' web copies wear plain web ones (ue/scripts/web_arch.py), and the gladiators' (the shared
# SK_Gladiator, whose eye and teeth slots then cook empty) get the same at run time (GhostGladiator.cpp, PLATFORM_WASM).
# The Past map refers to the grooms, which the 5.9 cooker reports as missing content, an error by default; for the web
# cook it is a warning (CookContentMissingSeverity) and the references are empty in the web build.
export WEB_COOKER_ARGS="-ini:Engine:[/Script/Engine.PhysicsSettings]:DefaultShapeComplexity=CTF_UseSimpleAsComplex \
-NeverCookListFile=$NEVERCOOK \
-NEVERCOOKDIR=/MetaHumanCoreTech+/MetaHumanCharacter/Lookdev_UHM/Eye+/MetaHumanCharacter/Lookdev_UHM/Teeth+/MetaHumanCharacter/Optional/Grooms+/Game/Emperor/Grooms+/Game/Guards/Grooms+/InterchangeAssets/Utilities \
-ini:Editor:[CookSettings]:CookContentMissingSeverity=Warning \
-ini:Engine:[/Script/Engine.TextureEncodingProjectSettings]:bFinalUsesRDO=${COLOSSEUM_WEB_RDO:-True} \
-ini:Engine:[/Script/Engine.TextureEncodingProjectSettings]:FinalRDOLambda=${COLOSSEUM_WEB_RDO_LAMBDA:-20} \
-ini:Engine:[/Script/Engine.Engine]:BlueNoiseScalarTextureName=/Engine/EngineMaterials/FastBlueNoise_scalar_128x128x8.FastBlueNoise_scalar_128x128x8 \
-ini:Engine:[/Script/Engine.Engine]:BlueNoiseVec2TextureName=/Engine/EngineMaterials/FastBlueNoise_scalar_128x128x8.FastBlueNoise_scalar_128x128x8 \
-ini:Engine:[/Script/Engine.Engine]:GlintTextureName= -ini:Engine:[/Script/Engine.Engine]:GlintTexture2Name= \
-ini:Engine:[/Script/EngineSettings.GameMapsSettings]:GameDefaultMap=/Game/Web/Maps/Colosseum.Colosseum \
-ini:Engine:[/Script/EngineSettings.GameMapsSettings]:EditorStartupMap=/Game/Web/Maps/Colosseum.Colosseum \
${COLOSSEUM_WEB_COOKER_ARGS:-}"
"$ROOT/shared/web/package.sh" "$ROOT/colosseum/ue/Colosseum/Colosseum.uproject" "$OUT" "$CONFIG" -nocompileeditor \
    -map=/Game/Web/Maps/Colosseum+/Game/Web/Maps/Past+/Game/Web/Maps/Ruin "$@"

#!/bin/bash
# Package the Pantheon's browser version (the baked web level made by tools/web_build.sh).
#
#   pantheon/tools/web_package.sh <output folder> [Development|Shipping] [more BuildCookRun arguments]
#
# e.g. pantheon/tools/web_package.sh pantheon/dist/web/ship Shipping -nodebuginfo
# The cooker reads the editor's (the Mac's) project settings, not Platforms/Wasm/Config, so the switches that must hold
# while the web is cooked are passed to it here; the Mac package never sees them:
# - static lighting allowed (the Mac project keeps it off) and the web level as the default and startup map, so that
#   only /Game/Web/PantheonWeb is cooked: the cooker would otherwise cook the Mac level and its meshes too;
# - textures are encoded with Oodle Texture RDO (lambda 20, as the Colosseum's web build; 30 softened its stone): the
#   BC blocks are chosen to pack smaller in the containers, which are compressed anyway (Leviathan, WasmGame.ini). The
#   Wasm device profile lowers the amount for normal maps and turns it off for the baked lightmaps. The Mac cook keeps
#   the project default (no RDO). PANTHEON_WEB_RDO=False / PANTHEON_WEB_RDO_LAMBDA=<n> change it;
# - engine textures only the desktop renderer loads (the 64-slice blue noise, Substrate's glint tables) are not named to
#   the web cooker, so they are not cooked as startup packages (Platforms/Wasm/Config/WasmEngine.ini names the same for
#   the web runtime), and the Interchange utilities (an unreferenced LUT) are never cooked.
# Takes the Pantheon content lock while cooking (queued through shared/tools/fifo_lock.sh); the site is <output folder>/Wasm.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${1:?usage: web_package.sh <output folder> [Development|Shipping] [BuildCookRun arguments]}
CONFIG=${2:-Development}
shift $(( $# >= 2 ? 2 : $# ))
MAP=/Game/Web/PantheonWeb.PantheonWeb
SETTINGS="[/Script/EngineSettings.GameMapsSettings]"
export WEB_LOCK=${PANTHEON_LOCK:-/private/tmp/claude-501/s/883446729817/scratchpad/mono/pantheon.lock}
# a caller that already holds the lock (fifo_lock.sh <lock> web_package.sh ...) would wait on itself forever: skip it then
holder=$(cat "$WEB_LOCK/pid" 2>/dev/null); p=$$
while [ -n "$holder" ] && [ "${p:-1}" -gt 1 ]; do
    if [ "$p" = "$holder" ]; then unset WEB_LOCK; break; fi
    p=$(ps -o ppid= -p "$p" | tr -d ' ')
done
# otherwise queue for the lock first come, first served (RULES.md): run this script again under fifo_lock.sh, which
# holds the lock for the whole cook; shared/web/package.sh must not take a bare mkdir lock itself
if [ -n "${WEB_LOCK:-}" ] && [ -z "${WEB_PACKAGE_IN_LOCK:-}" ]; then
    L=$WEB_LOCK; unset WEB_LOCK
    WEB_PACKAGE_IN_LOCK=1 exec "$ROOT/shared/tools/fifo_lock.sh" "$L" bash "$0" "$OUT" "$CONFIG" "$@"
fi
unset WEB_LOCK
export WEB_COOKER_ARGS="-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True \
-ini:Engine:$SETTINGS:GameDefaultMap=$MAP -ini:Engine:$SETTINGS:EditorStartupMap=$MAP \
-NEVERCOOKDIR=/InterchangeAssets/Utilities \
-ini:Engine:[/Script/Engine.TextureEncodingProjectSettings]:bFinalUsesRDO=${PANTHEON_WEB_RDO:-True} \
-ini:Engine:[/Script/Engine.TextureEncodingProjectSettings]:FinalRDOLambda=${PANTHEON_WEB_RDO_LAMBDA:-20} \
-ini:Engine:[/Script/Engine.Engine]:BlueNoiseScalarTextureName=/Engine/EngineMaterials/FastBlueNoise_scalar_128x128x8.FastBlueNoise_scalar_128x128x8 \
-ini:Engine:[/Script/Engine.Engine]:BlueNoiseVec2TextureName=/Engine/EngineMaterials/FastBlueNoise_scalar_128x128x8.FastBlueNoise_scalar_128x128x8 \
-ini:Engine:[/Script/Engine.Engine]:GlintTextureName= -ini:Engine:[/Script/Engine.Engine]:GlintTexture2Name= \
${PANTHEON_WEB_COOKER_ARGS:-}"
exec "$ROOT/shared/web/package.sh" "$ROOT/pantheon/ue/Pantheon/Pantheon.uproject" "$OUT" "$CONFIG" \
    -nocompileeditor -map=/Game/Web/PantheonWeb "$@"

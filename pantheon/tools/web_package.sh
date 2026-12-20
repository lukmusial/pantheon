#!/bin/bash
# Package the Pantheon's browser version (the baked web level made by tools/web_build.sh).
#
#   pantheon/tools/web_package.sh <output folder> [Development|Shipping] [more BuildCookRun arguments]
#
# e.g. pantheon/tools/web_package.sh pantheon/dist/web/ship Shipping -nodebuginfo
# The cooker gets static lighting allowed (the Mac project keeps it off) and the web level as its default and
# startup map, so that only /Game/Web/PantheonWeb is cooked: the cooker reads the project's own map settings,
# not Platforms/Wasm/Config, and would otherwise cook the Mac level and its meshes too. Takes the Pantheon content
# lock while cooking; the site is <output folder>/Wasm.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
OUT=${1:?usage: web_package.sh <output folder> [Development|Shipping] [BuildCookRun arguments]}
CONFIG=${2:-Development}
shift $(( $# >= 2 ? 2 : $# ))
MAP=/Game/Web/PantheonWeb.PantheonWeb
SETTINGS="[/Script/EngineSettings.GameMapsSettings]"
export WEB_LOCK=${PANTHEON_LOCK:-/private/tmp/claude-501/s/883446729817/scratchpad/mono/pantheon.lock}
export WEB_COOKER_ARGS="-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True -ini:Engine:$SETTINGS:GameDefaultMap=$MAP -ini:Engine:$SETTINGS:EditorStartupMap=$MAP"
exec "$ROOT/shared/web/package.sh" "$ROOT/pantheon/ue/Pantheon/Pantheon.uproject" "$OUT" "$CONFIG" \
    -nocompileeditor -map=/Game/Web/PantheonWeb "$@"

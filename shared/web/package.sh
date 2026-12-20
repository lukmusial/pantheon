#!/bin/bash
# Build, cook, stage and package an Unreal project for the web (Wasm), then check the stage.
#
#   shared/web/package.sh <project.uproject> <output folder> [Development|Shipping] [more BuildCookRun arguments]
#
# The staged web site ends up in <output folder>/Wasm (with serve.py and play-<project>.sh beside it);
# the files that must never go public (symbols, UAT manifests) in <output folder>/Wasm-Debug.
# Examples of more arguments: -map=/Game/Maps/Web (cook only that map), -skipcook (config or code change
# only), -nocompileeditor (the editor is already built and the C++ is unchanged).
#
# Environment:
#   WEB_LOCK=<folder>  take this mkdir lock while cooking and staging (the projects' content locks), e.g.
#                      /private/tmp/claude-501/s/883446729817/scratchpad/mono/pantheon.lock
#   WEB_LOG=<file>     the UAT log (default <output folder>/package.log)
#   WEB_TIMEOUT=<s>    give up after this many seconds (default 10800)
#   WEB_COOKER_ARGS    more cooker arguments, e.g. the static lighting switch a baked web level needs:
#                      "-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True"
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/env.sh"

PROJECT=${1:?usage: package.sh <project.uproject> <output folder> [Development|Shipping] [BuildCookRun args]}
OUT=${2:?usage: package.sh <project.uproject> <output folder> [Development|Shipping] [BuildCookRun args]}
# UAT runs from the engine's folder: make the project path absolute
PROJECT=$(cd "$(dirname "$PROJECT")" && pwd)/$(basename "$PROJECT")
CONFIG=${3:-Development}
shift $(( $# >= 3 ? 3 : $# ))
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
LOG=${WEB_LOG:-$OUT/package.log}

if [ -n "${WEB_LOCK:-}" ]; then
    until mkdir "$WEB_LOCK" 2>/dev/null; do sleep 5; done
    trap 'rmdir "$WEB_LOCK" 2>/dev/null' EXIT
fi

echo "package: $PROJECT -> $OUT/Wasm ($CONFIG), log $LOG"
START=$(date +%s)
timeout "${WEB_TIMEOUT:-10800}" "$UAT" BuildCookRun -project="$PROJECT" -platform=Wasm -clientconfig="$CONFIG" \
    -build -cook -stage -pak -iostore -package -archive -archivedirectory="$OUT" \
    -nop4 -unattended -utf8output \
    -AdditionalCookerOptions="-unattended -nopause -nosplash -nullrhi ${WEB_COOKER_ARGS:-}" "$@" > "$LOG" 2>&1
CODE=$?
echo "package: UAT exit $CODE after $(( $(date +%s) - START )) s"
if [ $CODE -ne 0 ] || ! grep -q "BUILD SUCCESSFUL" "$LOG"; then
    grep -E "Error|error:|ERROR" "$LOG" | tail -20
    exit 1
fi
"$UE_PY" -I "$WASM_TOOLS/deploy/check_stage.py" "$OUT/Wasm" 2>&1 | tail -15

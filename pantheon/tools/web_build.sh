#!/bin/bash
# Make the browser version's level and bake its light (see ue/scripts/web_level.py).
#
#   pantheon/tools/web_build.sh [Preview|Medium|High|Production|none] [steps]
#
# "none" skips the bake, e.g. pantheon/tools/web_build.sh none usage,shaft,save re-tunes the baked level.
# 1. web_level.py copies /Game/Maps/Pantheon to /Game/Web/PantheonWeb and sets it up for baked light
#    (steps: PANTHEON_WEB_STEPS, default copy,meshes,paintings,slim,lights,fog,usage,save; "bake" alone skips this step).
# 2. ResavePackages -buildlighting -buildreflectioncaptures bakes it with Lightmass, captures the reflection
#    captures and saves the map and its built data.
# Both editor runs allow static lighting for that run only (the Mac project keeps it off). -messaging is
# needed in a commandlet: without it the editor never answers Lightmass ("Timed out waiting for the
# recipient") and the bake hangs. UnrealLightmass on the Mac is an x86_64 program (it runs under Rosetta) whose
# Embree needs AVX2, which Rosetta only reports with ROSETTA_ADVERTISE_AVX=1; without it Lightmass stops at
# "rtcGetDeviceError(EmbreeDevice) == RTC_ERROR_NONE" and the bake hangs as well. Holds the Pantheon content lock while it runs; logs in pantheon/dist/web/logs.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
UE="${UE_ROOT:-/Users/Shared/Epic Games/UE_5.9}/Engine/Binaries/Mac/UnrealEditor-Cmd"
PROJECT="$ROOT/pantheon/ue/Pantheon/Pantheon.uproject"
QUALITY=${1:-Production}
STEPS=${2:-${PANTHEON_WEB_STEPS:-copy,meshes,paintings,slim,lights,fog,usage,save}}
LOCK=${PANTHEON_LOCK:-/private/tmp/claude-501/s/883446729817/scratchpad/mono/pantheon.lock}
LOGS="$ROOT/pantheon/dist/web/logs"
STATIC="-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True"
mkdir -p "$LOGS"
export ROSETTA_ADVERTISE_AVX=1

# the content lock, first come first served: re-run this script under shared/tools/fifo_lock.sh
if [ -z "${WEB_BUILD_LOCKED:-}" ]; then
    WEB_BUILD_LOCKED=1 exec "$ROOT/shared/tools/fifo_lock.sh" "$LOCK" "$0" "$@"
fi

CONTENT="$ROOT/pantheon/ue/Pantheon/Content/Web"
case ",$STEPS," in
    # a fresh copy: the old web map and its baked data go first (the editor will not copy over a baked map)
    *,copy,*) rm -f "$CONTENT/PantheonWeb.umap" "$CONTENT/PantheonWeb_BuiltData.uasset" ;;
esac
if [ "$STEPS" != "bake" ]; then
    echo "web_build: level ($STEPS), log $LOGS/web_level.log"
    PANTHEON_WEB_STEPS="$STEPS" timeout -k 60 1800 "$UE" "$PROJECT" -run=pythonscript \
        -script="$ROOT/pantheon/ue/scripts/web_level.py" -unattended -nosplash -nop4 -AllowCommandletRendering -EnablePlugins=GeometryScripting "$STATIC" \
        > "$LOGS/web_level.log" 2>&1
    grep "WEBLEVEL" "$LOGS/web_level.log" | sed 's/.*WEBLEVEL/ /'
    grep -q "WEBLEVEL saved" "$LOGS/web_level.log" || { echo "web_build: level step failed"; exit 1; }
fi
[ "$QUALITY" = none ] && exit 0
echo "web_build: bake ($QUALITY), log $LOGS/bake.log"
START=$(date +%s)
timeout -k 60 "${PANTHEON_BAKE_TIMEOUT:-10800}" "$UE" "$PROJECT" -run=ResavePackages -buildlighting -quality="$QUALITY" \
    -buildreflectioncaptures -map=/Game/Web/PantheonWeb -AllowCommandletRendering -messaging -unattended -nosplash -nop4 "$STATIC" \
    > "$LOGS/bake.log" 2>&1
CODE=$?
echo "web_build: bake exit $CODE after $(( $(date +%s) - START )) s"
grep -E "Lighting build|Illumination:|LightingResults|Error:" "$LOGS/bake.log" | tail -15
exit $CODE

#!/bin/bash
# Everything the browser version (UE 5.9 Wasm) takes from the Mac's content, in order, and the package:
#
#   colosseum/tools/web_build.sh [steps] [output folder] [Development|Shipping] [more BuildCookRun arguments]
#
#   colosseum/tools/web_build.sh                                         the steps settings,phys,arch
#   colosseum/tools/web_build.sh settings,phys,arch,package colosseum/dist/web/ship Shipping -nodebuginfo
#
# Run it after any Mac build (ue/build.sh past, ruin, emperor, crowd, ...): the web never sees that build otherwise. Steps:
#   sky       /Game/Web/Maps/Colosseum, the shared map with the web's procedural sky (CLOUDS=web ue/build.sh shared; ue/scripts/
#             clouds_options.py). Only after a change of the shared map or that sky: it is not in the default steps.
#   settings  the web's per-platform texture and LOD settings on the Mac's assets (ue/build.sh web; ue/scripts/web_prep.py)
#   phys      the gladiators' recordings and the crowd's seats in the web's compact form (tools/web_phys.py)
#   arch      /Game/Web/Maps/Past and Ruin with their lighter meshes and collision, the figures' web copies and the still
#             fountain (ue/scripts/web_arch.py, which calls web_fountain.py). Needs the reach floods in assets/reach
#             (tools/walk_tests.sh <out> --keep-reach); unchanged meshes come from its cache (dist/web/arch_cache)
#   package   the cook and the site, <output folder>/Wasm (tools/web_package.sh, which explains its switches)
# The web fountain's glass (M_WebFallsLiquid) reads shader data that only an editor with a renderer compiles; commandlets here run
# with -AllowCommandletRendering for that. Stops at the first step that fails. Holds the Colosseum content lock from start
# to end (COLOSSEUM_LOCK=<folder>); logs in colosseum/dist/web/logs.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
. "$ROOT/shared/tools/ue_env.sh" || exit 1
STEPS=${1:-settings,phys,arch}
LOCK=${COLOSSEUM_LOCK:-$HOME/dev/monuments-work/mono/colosseum.lock}
LOGS="$ROOT/colosseum/dist/web/logs"; mkdir -p "$LOGS"
for s in ${STEPS//,/ }; do
    case $s in sky|settings|phys|arch|package) ;; *) echo "web_build: no step $s (sky, settings, phys, arch, package)"; exit 2 ;; esac
done
has() { case ",$STEPS," in *",$1,"*) return 0 ;; esac; return 1; }
if has package; then OUT=${2:?usage: web_build.sh <steps with package> <output folder> [Development|Shipping] [arguments]}; fi

# the content lock, first come first served: run this script again under shared/tools/fifo_lock.sh
if [ -z "${WEB_BUILD_LOCKED:-}" ]; then
    WEB_BUILD_LOCKED=1 exec "$ROOT/shared/tools/fifo_lock.sh" "$LOCK" bash "$0" "$@"
fi
fail() { echo "WEB BUILD FAILED: $1"; exit 1; }

if has sky; then
    echo "web_build: sky"
    CLOUDS=web COLOSSEUM_SHARED_MAP=/Game/Web/Maps/Colosseum "$ROOT/colosseum/ue/build.sh" shared || fail sky
fi
if has settings; then
    echo "web_build: settings"
    "$ROOT/colosseum/ue/build.sh" web || fail settings
fi
if has phys; then
    echo "web_build: phys"
    python3 "$ROOT/colosseum/tools/web_phys.py" > "$LOGS/web_phys.log" 2>&1 || { tail -5 "$LOGS/web_phys.log"; fail "phys, see $LOGS/web_phys.log"; }
    tail -3 "$LOGS/web_phys.log"
fi
if has arch; then
    echo "web_build: arch, log $LOGS/web_arch.log"
    timeout -k 60 "${COLOSSEUM_WEB_ARCH_TIMEOUT:-14400}" "$UE_CMD" "$ROOT/colosseum/ue/Colosseum/Colosseum.uproject" -run=pythonscript \
        -script="$ROOT/colosseum/ue/scripts/web_arch.py" -EnablePlugins=GeometryScripting -AllowCommandletRendering \
        -unattended -nosplash -nop4 -stdout > "$LOGS/web_arch.log" 2>&1
    grep "\[colosseum\] web_arch: " "$LOGS/web_arch.log" | cut -c1-200 | tail -12
    grep -q "\[colosseum\] web_arch: done" "$LOGS/web_arch.log" || {
        grep -E "LogPython: Error|RuntimeError|Fatal error" "$LOGS/web_arch.log" | cut -c1-240 | tail -5; fail "arch, see $LOGS/web_arch.log"; }
fi
if has package; then
    echo "web_build: package"
    shift 2
    "$ROOT/colosseum/tools/web_package.sh" "$OUT" "$@" || fail package
fi
echo "web_build: done ($STEPS)"

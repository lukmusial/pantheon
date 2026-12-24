#!/bin/bash
# Build the Unreal content: ue/build.sh [target ...]; the log is renders/build.log. Exit 1 and "BUILD FAILED" when any part fails.
#   runtime      what the game spawns: the audience, the arena's gladiators, their materials
#   statues      the statues         emperor   the figures of both boxes (ue/scripts/emperor.py)
#   sound        the recordings      sailors   the velarium's crew
#   past, ruin   the two state maps (with their materials)      shared   sky, sun and post-process (/Game/Maps/Colosseum)
#   invaders     the easter egg
# Nothing named: all of these. Only when named:
#   crowd        the audience's part of "runtime"; CROWD_LOOK=0 ue/build.sh crowd builds the old capsule ghosts instead
#   gladiators   the gladiators' part of "runtime"
#   grooms       the front rows' beards, brows and hair: the MetaHuman library's strands exported, re-rooted onto the
#                figures in Blender (blender/crowd_grooms.py), imported (ue/scripts/crowd_grooms.py)
#   materials    the stone and statue materials alone
#   web          the browser version's per-platform settings (ue/scripts/web_prep.py); COLOSSEUM_WEB=1 sets them after any
#                other target too. Only the Wasm cook reads them. The whole browser order: tools/web_build.sh
# The fountain's moving water: past fails without it (FOUNTAIN_OPTIONAL=1 builds on without). It is made apart from the level, by
# tools/fountain_falls.sh and tools/fountain_near.sh, and reused as it is; the log says "REUSED" and how to make it anew.
# Run it holding the project's lock.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT/../shared/tools/ue_env.sh" || exit 1
mkdir -p "$ROOT/renders"

unreal() {   # unreal <log> <targets>: build_scene.py on them
    COLOSSEUM_BUILD="$2" "$UE_CMD" "$ROOT/ue/Colosseum/Colosseum.uproject" -run=pythonscript \
        -script="$ROOT/ue/scripts/build_scene.py" -unattended -nosplash -AllowCommandletRendering -stdout > "$1" 2>&1
    grep -E "LogPython.*(\[colosseum\]|\[crowd_grooms\]|Error)|PANTHEON.*failed|Traceback|RuntimeError|Failed to compile" "$1" | grep -v LogInit | cut -c1-240
    grep -q "\[colosseum\] done" "$1" || { echo "BUILD FAILED, see ${1#$ROOT/}"; exit 1; }
}

case " $* " in *" grooms "*)
    G="$ROOT/assets/crowd/grooms"
    unreal "$ROOT/renders/build_grooms_lib.log" grooms-lib
    rm -f "$G"/out/Fig*.abc "$G/out/report.txt"
    blender -b --factory-startup --python-exit-code 1 --python "$ROOT/blender/crowd_grooms.py" -- "$G/lib" "$G/out" > "$ROOT/renders/build_grooms_blender.log" 2>&1
    [ $? = 0 ] && [ -s "$G/out/report.txt" ] || { echo "BUILD FAILED, see renders/build_grooms_blender.log"; exit 1; }
    echo "grooms: $(ls "$G/out" | grep -c '^Fig.*\.abc$') figures re-rooted" ;;
esac
unreal "$ROOT/renders/build.log" "$*"

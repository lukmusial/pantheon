#!/bin/bash
# Build the Unreal content: ue/build.sh [runtime] [gladiators] [materials] [statues] [emperor] [sound] [past] [ruin] [shared] [invaders]   (nothing named: all)
# "crowd" alone builds the audience's part of "runtime"; CROWD_LOOK=0 ue/build.sh crowd builds the old capsule ghosts instead.
# "web" (never part of all) sets the browser version's per-platform settings (ue/scripts/web_prep.py); COLOSSEUM_WEB=1 sets
# them after any other target too. Only the Wasm cook reads them.
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
export COLOSSEUM_BUILD="$*"
"/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd" "$ROOT/ue/Colosseum/Colosseum.uproject" -run=pythonscript \
    -script="$ROOT/ue/scripts/build_scene.py" -unattended -nosplash -AllowCommandletRendering -stdout > "$ROOT/renders/build.log" 2>&1
grep -E "LogPython.*(\[colosseum\]|Error)|PANTHEON.*failed|Traceback|RuntimeError|Failed to compile" "$ROOT/renders/build.log" | grep -v LogInit | cut -c1-240
grep -q "\[colosseum\] done" "$ROOT/renders/build.log" || { echo "BUILD FAILED, see renders/build.log"; exit 1; }

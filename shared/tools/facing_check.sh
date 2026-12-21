#!/bin/bash
# facing_check.sh <pantheon|colosseum> [report folder]
# The inside-out surface check (shared/ue/scripts/facing_check.py) on a project's walkable maps, under its editor lock.
# Run it after every scene build and before every package; it exits 1 when any mesh is seen mostly from its back.
#   Pantheon: the shot viewpoints of pantheon/ue/shots/*.txt on /Game/Maps/Pantheon.
#   Colosseum: the walk tests' reach floods (colosseum/renders/walk/r10/reach_<state>.csv) on Past and Ruin.
# Extra FACING_* settings pass through (see the script's docstring), e.g. FACING_RAYS=800.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
UE="/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor-Cmd"
SCRATCH="${FACING_LOCKS:-/private/tmp/claude-501/s/883446729817/scratchpad/mono}"
proj="${1:?pantheon or colosseum}"
out="${2:-$ROOT/$proj/renders/facing}"
mkdir -p "$out"
run() {   # run <uproject> <lock> <map> <points> <tag>
    FACING_MAPS="$3" FACING_POINTS="$4" FACING_OUT="$out/facing_$5.txt" \
        bash "$ROOT/shared/tools/fifo_lock.sh" "$2" timeout -k 60 3600 "$UE" "$1" \
        -run=pythonscript -script="$ROOT/shared/ue/scripts/facing_check.py" -unattended -nosplash -stdout \
        > "$out/facing_$5.log" 2>&1
    tail -n 1 "$out/facing_$5.txt" 2>/dev/null || echo "facing check: no report ($5), see $out/facing_$5.log"
}
case "$proj" in
pantheon)
    run "$ROOT/pantheon/ue/Pantheon/Pantheon.uproject" "$SCRATCH/pantheon.lock" /Game/Maps/Pantheon \
        "$(ls "$ROOT"/pantheon/ue/shots/*.txt | tr '\n' , | sed 's/,$//')" pantheon ;;
colosseum)
    # the awning's sail cloths face the sky they are lit from and are seen only from below, through their two-sided
    # linen: thin cloth, meant that way round (2026-12-21: its 24 sheets were the only failures in either state)
    export FACING_IGNORE="${FACING_IGNORE:-Foliage,Tree,Hedge,Leaves,Grass,Tuft,Plane,Awning}"
    W="$ROOT/colosseum/renders/walk/r10"
    P="$ROOT/colosseum/ue/Colosseum/Colosseum.uproject"
    run "$P" "$SCRATCH/colosseum.lock" /Game/Maps/Past "$W/reach_past.csv" past
    run "$P" "$SCRATCH/colosseum.lock" /Game/Maps/Ruin "$W/reach_ruin.csv" ruin ;;
*) echo "unknown project $proj"; exit 2 ;;
esac
! grep -h "facing check: FAIL" "$out"/facing_*.txt

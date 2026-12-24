#!/bin/bash
# facing_check.sh <pantheon|colosseum> [report folder]
# The inside-out surface check (shared/ue/scripts/facing_check.py) on a project's walkable maps, under its editor lock.
# It exits 0 only when every map of the project has a new report of this run that ends in "facing check: PASS": a mesh
# seen mostly from its back, an editor that failed, or a missing report each make it exit 1.
#   Pantheon: the shot viewpoints of pantheon/ue/shots/*.txt on /Game/Maps/Pantheon.
#   Colosseum: the walk tests' reach floods (colosseum/assets/reach/reach_<state>.csv, or
#   the folder in FACING_REACH; tools/walk_tests.sh --keep-reach writes them) on Past and Ruin.
# Extra FACING_* settings pass through (see the script's docstring), e.g. FACING_RAYS=800.
set -u
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
. "$ROOT/shared/tools/ue_env.sh" || exit 1
SCRATCH="${FACING_LOCKS:-$HOME/dev/monuments-work/mono}"
proj="${1:?pantheon or colosseum}"
out="${2:-$ROOT/$proj/renders/facing}"
mkdir -p "$out"
bad=0
run() {   # run <uproject> <lock> <map> <points> <tag>
    local rep="$out/facing_$5.txt" p
    rm -f "$rep" "$out/facing_$5.log"      # an older report must not pass for this run's
    while IFS= read -r p; do
        [ -s "$p" ] && continue
        echo "facing check: FAIL, no viewpoints for $5: ${p:-the list} is missing or empty"
        [ "$proj" = colosseum ] && echo "  (run colosseum/tools/walk_tests.sh <out> --keep-reach, or name the folder in FACING_REACH)"
        bad=1; return
    done <<< "$(echo "$4" | tr , '\n')"
    FACING_MAPS="$3" FACING_POINTS="$4" FACING_OUT="$rep" \
        bash "$ROOT/shared/tools/fifo_lock.sh" "$2" timeout -k 60 3600 "$UE_CMD" "$1" \
        -run=pythonscript -script="$ROOT/shared/ue/scripts/facing_check.py" -unattended -nosplash -stdout \
        > "$out/facing_$5.log" 2>&1
    if [ ! -s "$rep" ]; then
        echo "facing check: FAIL, no report ($5), see $out/facing_$5.log"; bad=1; return
    fi
    echo "$5: $(tail -n 1 "$rep")"
    tail -n 1 "$rep" | grep -q '^facing check: PASS' || bad=1
}
case "$proj" in
pantheon)
    run "$ROOT/pantheon/ue/Pantheon/Pantheon.uproject" "$SCRATCH/pantheon.lock" /Game/Maps/Pantheon \
        "$(ls "$ROOT"/pantheon/ue/shots/*.txt | tr '\n' , | sed 's/,$//')" pantheon ;;
colosseum)
    # the awning's sail cloths face the sky they are lit from and are seen only from below, through their two-sided
    # linen: thin cloth, meant that way round (2026-12-21: its 24 sheets were the only failures in either state)
    export FACING_IGNORE="${FACING_IGNORE:-Foliage,Tree,Hedge,Leaves,Grass,Tuft,Plane,Awning}"
    W="${FACING_REACH:-$ROOT/colosseum/assets/reach}"
    P="$ROOT/colosseum/ue/Colosseum/Colosseum.uproject"
    run "$P" "$SCRATCH/colosseum.lock" /Game/Maps/Past "$W/reach_past.csv" past
    run "$P" "$SCRATCH/colosseum.lock" /Game/Maps/Ruin "$W/reach_ruin.csv" ruin ;;
*) echo "unknown project $proj"; exit 2 ;;
esac
[ "$bad" = 0 ]

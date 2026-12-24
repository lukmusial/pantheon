#!/bin/bash
# The Colosseum's walk tests (reach, leak, switch, random places; AColosseumWalkTests) on the Mac maps and on the web
# map copies (-ColosseumWebMaps), both at once, in the Colosseum editor (-game, offscreen).
#
#   walk_tests.sh <out folder> [--random N] [--only mac|web] [--old] [--gpu] [--keep-reach] [more engine arguments]
#
#   --random N   random places per state (default 100: a round's final; 50 is enough for intermediate rounds)
#   --only P     run one of the two walks
#   --old        the walk as it ran before 2026-12-21, for comparisons: fixed waits, real-time clock, 1280x720
#   --gpu        also hold the GPU lock (ue.lock) for the run; walks measure no frame times, so they
#                need it only when proving something against a run that held it
#   --keep-reach copy the places reached (reach_<state>.csv, the web's as reach_<state>_web.csv) to colosseum/assets/reach
#                (WALK_REACH=<folder> elsewhere), where web_arch.py and shared/tools/facing_check.sh read them. Only from
#                a walk that ended by itself with both floods done and no leaks. New floods re-make every web copy (web_arch.py's
#                cache is keyed on them), so keep them when the walkable ground has changed, not after every walk.
#
# The fast way (default): -MonumentsFastWaits, so every settling wait ends once the visitor is at rest (the old fixed
# time stays the upper limit), and a fixed clock of 1/90 s a frame with no frame cap in a 160x90 offscreen window, so game time runs as
# fast as the machine draws. The physics is the same as in normal play; only the frame step is fixed.
#
# Lock: the walks hold the Colosseum content lock (mono/colosseum.lock, queued through
# shared/tools/fifo_lock.sh) for their whole run. They write no content, but they load the maps, the state levels
# (also while switching) and the web map copies under /Game/Web as they go, and those are what a content build,
# an import or web_arch.py writes: a walk that loads a map half written tests nothing. One lock for both walks.
#
# Reports: <out>/mac/walk_test.txt and <out>/web/walk_test.txt (compare with cmpwalk.py); <out>/times.txt.
set -uo pipefail
OUT=${1:?usage: walk_tests.sh <out folder> [--random N] [--only mac|web] [--old] [--gpu] [--keep-reach] [engine arguments]}
shift
RANDOM_N=100; ONLY=""; OLD=0; GPU=0; KEEP=0; EXTRA=()
while [ $# -gt 0 ]; do
    case $1 in
        --random) RANDOM_N=$2; shift 2;;
        --only) ONLY=$2; shift 2;;
        --old) OLD=1; shift;;
        --gpu) GPU=1; shift;;
        --keep-reach) KEEP=1; shift;;
        *) EXTRA+=("$1"); shift;;
    esac
done
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
S="${WALK_LOCKS:-$HOME/dev/monuments-work}"  # folder holding ue.lock and mono/colosseum.lock
SELF=$(cd "$(dirname "$0")" && pwd)/$(basename "$0")
FL="$ROOT/shared/tools/fifo_lock.sh"
. "$ROOT/shared/tools/ue_env.sh" || exit 1; P="$ROOT/colosseum/ue/Colosseum/Colosseum.uproject"
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
if [ "$OLD" = 1 ]; then
    MODE=(-ResX=1280 -ResY=720)
else
    MODE=(-ResX=160 -ResY=90 -MonumentsFastWaits -UseFixedTimeStep -FPS=90 "-ExecCmds=t.MaxFPS 0,r.VSync 0,r.ScreenPercentage 50")
fi

one() {   # one <name> [args]: one walk, its wall time to times.txt
    local N=$1; shift; local O=$OUT/$N; mkdir -p "$O"; local T0=$(date +%s)
    rm -f "$O/walk_test.txt" "$O"/reach_*.csv      # an earlier run's report must not stand for this one
    timeout -k 60 2400 "$UE_APP" "$P" /Game/Maps/Colosseum -game -unattended \
        -nosplash -nop4 -NoLoadingScreen -stdout -FullStdOutLogOutput -abslog="$O/ue.log" -RenderOffscreen -windowed -nosound \
        -ColosseumNoArrival -ColosseumWalkTest="$O" -ColosseumWalkTests=reach,leak,switch,random,route -ColosseumWalkRandom=$RANDOM_N \
        "${MODE[@]}" "$@" ${EXTRA[@]+"${EXTRA[@]}"} > "$O/run.log" 2>&1
    local E=$?
    echo "$N exit $E, $(( $(date +%s) - T0 )) s, $(grep -c '^PASS' "$O/walk_test.txt" 2>/dev/null) pass, $(grep -c '^FAIL' "$O/walk_test.txt" 2>/dev/null) fail" | tee -a "$OUT/times.txt"
    [ "$KEEP" = 1 ] && keep_reach "$N" "$E"
}

keep_reach() {   # keep_reach <mac|web> <exit code>: the walk's reach floods to assets/reach, when it passed
    local O=$OUT/$1 D="${WALK_REACH:-$ROOT/colosseum/assets/reach}" W="" s
    [ "$1" = web ] && W=_web
    for s in past ruin; do
        if [ "$2" != 0 ] || [ ! -s "$O/reach_$s.csv" ] || ! grep -q "^reach $s: [1-9]" "$O/walk_test.txt" || ! grep -q "^leak $s: no leaks" "$O/walk_test.txt"; then
            echo "$1: reach floods NOT kept ($s: no finished flood without leaks, exit $2)" | tee -a "$OUT/times.txt"; return 1
        fi
    done
    mkdir -p "$D"
    for s in past ruin; do cp "$O/reach_$s.csv" "$D/reach_$s$W.csv"; done
    echo "$1: reach floods kept in $D" | tee -a "$OUT/times.txt"
}

run() {
    echo "walks start $(date +%H:%M:%S) ($([ "$OLD" = 1 ] && echo old || echo fast) way, $RANDOM_N random places a state)" | tee -a "$OUT/times.txt"
    local T0=$(date +%s)
    [ "$ONLY" != web ] && one mac &
    [ "$ONLY" != mac ] && one web -ColosseumWebMaps &
    wait
    echo "walks done $(date +%H:%M:%S), $(( $(date +%s) - T0 )) s" | tee -a "$OUT/times.txt"
}

if [ "${WALK_TESTS_LOCKED:-0}" != 1 ]; then
    export WALK_TESTS_LOCKED=1
    if [ "$GPU" = 1 ]; then
        exec "$FL" "$S/mono/colosseum.lock" "$FL" "$S/ue.lock" bash "$SELF" "$OUT" --random "$RANDOM_N" ${ONLY:+--only $ONLY} \
            $([ "$OLD" = 1 ] && echo --old) $([ "$KEEP" = 1 ] && echo --keep-reach) ${EXTRA[@]+"${EXTRA[@]}"}
    fi
    exec "$FL" "$S/mono/colosseum.lock" bash "$SELF" "$OUT" --random "$RANDOM_N" ${ONLY:+--only $ONLY} \
        $([ "$OLD" = 1 ] && echo --old) $([ "$KEEP" = 1 ] && echo --keep-reach) ${EXTRA[@]+"${EXTRA[@]}"}
fi
run

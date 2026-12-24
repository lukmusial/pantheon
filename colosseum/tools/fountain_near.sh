#!/bin/bash
# The Meta Sudans's falls near the visitor (the Mac app), /Game/Fountain/Live, which ue/build.sh past only places:
#
#   tools/fountain_near.sh live      the live FLIP fall: NS_FlipFall, M_FlipWater, ET_FlipNear
#   tools/fountain_near.sh record    the recorded fall the wedges show: NS_FlipFall_HQ, then T_FlipFallHQ, SM_FlipFallHQ
#   tools/fountain_near.sh material  only M_FlipWaterVAT, the recorded fall's material (after a change of its look)
#
# "record" is three runs: (1) ue/scripts/fountain_flip.py makes a finer FLIP system (FLIP6_VARIANTS below); (2) the game, offscreen,
# lets it run 8 s and records it from the first wedge: 24 frames of lead-in and a loop of 80 to 105 frames, the best match
# among them (C++: AColosseumDesktopWater -FountainRecord*), into a vertex-animation texture and Saved/fountain_vat.json;
# (3) fountain_flip.py makes the material and the slot mesh (build_replay_mesh) from those. The numbers are those of the
# shipped recording (2026-12-22: 24 + 90 frames, 268,288 slots); the simulation differs a little from run to run.
# Run whole into a test package on 2026-12-24: 24 + 88 frames, 266,240 slots, the same box, the water's area within 1 %.
# The past's map must have its wedges for (2). On a clean checkout, in order:
#   tools/fountain_near.sh live; FOUNTAIN_REPLAY=none ue/build.sh past; tools/fountain_near.sh record; ue/build.sh past
# It writes the project's content and renders: run it holding the project's lock and the GPU lock.
# For a test beside the shipped assets: FLIP6_DIR=/Game/FountainTest (Saved/fountain_vat.json is then put back).
# Work files (frames, logs): renders/fountain/near, or NEAR_OUT.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; STEP=${1:?usage: fountain_near.sh live|record|material}
. "$ROOT/../shared/tools/ue_env.sh" || exit 1
P="$ROOT/ue/Colosseum"; O="${NEAR_OUT:-$ROOT/renders/fountain/near}"; mkdir -p "$O"; O="$(cd "$O" && pwd)"
export FLIP6_DIR="${FLIP6_DIR:-/Game/Fountain/Live}"
NAME=FlipFallHQ; TEX="$P/Content/${FLIP6_DIR#/Game/}/T_$NAME.uasset"
HQ="${NEAR_HQ:-HQ:cells=225,ratemul=3.4,piter=60,rgrid=1.5,sdfmult=2.4}"
die() { echo "FOUNTAIN NEAR FAILED: $1"; exit 1; }
flip() {   # flip <log name>: ue/scripts/fountain_flip.py with the FLIP6_ settings of its caller
    FLIP_LOG_DIR="$O" timeout -k 60 3600 "$UE_CMD" "$P/Colosseum.uproject" -run=pythonscript -script="$ROOT/ue/scripts/fountain_flip.py" \
        -AllowCommandletRendering -unattended -nosplash -nop4 -stdout > "$O/$1.log" 2>&1
    cp "$O/flip_build.txt" "$O/$1.txt" 2>/dev/null
    grep -E "FAIL|variant|system|replay mesh" "$O/$1.txt" | cut -c1-220
    tail -n 1 "$O/$1.txt" | grep -q "^done" || die "$1, see $O/$1.txt and $O/$1.log"
}
record() {
    local note="$P/Saved/fountain_vat.json" stamp="$O/start"
    [ -f "$note" ] && cp -p "$note" "$O/fountain_vat.before.json"
    : > "$stamp"; mkdir -p "$O/film"; rm -f "$O/film"/frame.*.png
    timeout -k 60 1800 "$UE_APP" "$P/Colosseum.uproject" /Game/Maps/Colosseum -game -RenderOffscreen -windowed -ResX=1280 -ResY=720 \
        -unattended -nosplash -nop4 -NoLoadingScreen -nosound -UseFixedTimeStep -FPS=30 \
        -ColosseumFilm="$ROOT/tools/film/fountain_near.txt" -ColosseumFilmOut="$O/film" -ColosseumFilmWarm=8 \
        -FountainRecord="$FLIP6_DIR/SM_$NAME" -FountainRecordSystem="$FLIP6_DIR/NS_FlipFall_HQ.NS_FlipFall_HQ" -FountainRecordWarm=8 \
        -FountainRecordFrames="${NEAR_FRAMES:-210}" -FountainRecordPre=24 -FountainRecordLoopMin="${NEAR_LOOP_MIN:-80}" \
        -FountainRecordLoopMax="${NEAR_LOOP_MAX:-105}" -stdout -FullStdOutLogOutput > "$O/record.log" 2>&1
    grep -a "fountain record" "$O/record.log" | cut -c1-300 | tail -4
    [ "$TEX" -nt "$stamp" ] && [ "$note" -nt "$stamp" ] || die "recording: no new $TEX (does the past's map have its wedges?), see $O/record.log"
}
case "$STEP" in
live) FLIP6_VAT=0 flip live ;;
record)
    FLIP6_MAIN=0 FLIP6_VAT=0 FLIP6_VARIANTS="$HQ" flip hq
    record
    FLIP6_ONLY=vat flip vat
    grep -q "replay mesh .*: True" "$O/vat.txt" || die "replay mesh, see $O/vat.txt"
    if [ "$FLIP6_DIR" != /Game/Fountain/Live ] && [ -f "$O/fountain_vat.before.json" ]; then cp -p "$O/fountain_vat.before.json" "$P/Saved/fountain_vat.json"; fi ;;
material) FLIP6_ONLY=vat FLIP6_VAT_MESH=0 flip material ;;
*) die "live, record or material, not $STEP" ;;
esac
echo "fountain near $STEP done"

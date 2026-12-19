#!/bin/bash
# Re-record the gladiators' physics for the film: tools/record_phys.sh [scratch output folder, default renders/phys_record]
# Runs the film's fight once offscreen with live physics (-ColosseumPhysRecord, one frame a second at 360x640, no
# sound), which writes ue/Colosseum/Content/Data/phys_fig0.bin .. phys_fig7.bin, the recordings the film and its
# renders replay. Needed after any change to the fight (anything that changes the BlowLog), to the targets the
# bodies are driven to, or to the rig (UGladiatorPhysRig; bump its RigVersion): a recording of another fight or rig is
# not replayed, and those men fall back to live physics, which differs from run to run.
# The recordings are tagged with the fight's BlowLog md5 as Content/Data/phys_fight.txt had it; the run's own md5 is
# then written there. If the two differ (the fight changed), the script says so: run it once more to tag them right.
# Takes about a minute and a half. Holds no lock of its own: do not run it beside another Unreal run or a build.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${1:-renders/phys_record}"
DATA="$ROOT/ue/Colosseum/Content/Data"
WAS=$(sed -n 's/^BlowLog md5 //p' "$DATA/phys_fight.txt" 2>/dev/null || true)
FILM_SOUND=0 FILM_RES=360x640 "$ROOT/ue/film.sh" "$OUT" -ColosseumFilmFrom=36 -ColosseumFilmTo=175 -ColosseumFilmStep=30 \
    -ColosseumRunLog -ColosseumPhysRecord -ColosseumPhysRecordFight="${WAS:-unknown}"
LOG="$ROOT/$OUT/run.log"
MD5=$(grep -o "BlowLog t=.*" "$LOG" | md5 -q)
N=$(grep -c "physics recording .* written" "$LOG" || true)
if [ "$N" -ne 8 ]; then
    echo "record_phys: only $N of 8 recordings written; see $LOG" >&2
    exit 1
fi
if grep -q "Assertion failed\|Ensure condition failed" "$LOG"; then
    echo "record_phys: Chaos stopped on an assertion; see $LOG" >&2
    exit 1
fi
printf "BlowLog md5 %s\nrecorded %s\n" "$MD5" "$(date '+%Y-%m-%d %H:%M')" > "$DATA/phys_fight.txt"
grep "physics recording .* written" "$LOG" | sed 's/^.*Colosseum: //'
echo "BlowLog md5 $MD5 (Content/Data/phys_fight.txt)"
if [ "$MD5" != "${WAS:-}" ]; then
    echo "record_phys: the fight is not the one the recordings were tagged with (${WAS:-none}); run tools/record_phys.sh again to tag them"
fi

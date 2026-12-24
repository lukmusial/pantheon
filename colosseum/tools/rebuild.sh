#!/bin/bash
# The architecture alone, from Blender to stills: tools/rebuild.sh <renders folder name> [past] [ruin]
# Exports the geometry (blender/build_colosseum.py), builds the stone materials and the named state maps and takes stills of
# them. It does not make the crowd, figures, statues, sky, fountain water or the browser version: the full order is in
# README.md. Run it holding the project's lock.
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
OUT="$1"; shift; STATES="${*:-past ruin}"; VIEWS="$PWD/tools/views.txt"; [ "$STATES" = past ] && VIEWS="$PWD/tools/views/past.txt"; [ "$STATES" = ruin ] && VIEWS="$PWD/tools/views/ruin.txt"
for s in $STATES; do
    blender -b --factory-startup --python-exit-code 1 --python blender/build_colosseum.py -- --state "$s" --export assets/architecture/fbx 2>&1 | grep -E "exported|Error|error"
    [ "${PIPESTATUS[0]}" = 0 ] || { echo "BLENDER FAILED"; exit 1; }
done
ue/build.sh materials $STATES || exit 1
ue/bench.sh "renders/$OUT" -ColosseumViews="$VIEWS"
grep -E "missing usage flag|Failed to compile" "renders/$OUT/run.log" | cut -c1-200 | sort -u | head
cat "renders/$OUT/bench.csv"

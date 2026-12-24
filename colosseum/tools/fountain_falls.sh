#!/bin/bash
# The Meta Sudans's baked falls, assets/fountain/falls_wedge.abc (106 MB, not in the repository):
#
#   tools/fountain_falls.sh [work folder] [resolution] [out file]
#
# 1. blender/fountain/flip_bake.py: a Mantaflow FLIP simulation of one wedge at resolution 192 (several GB of cache in
#    the work folder, default renders/fountain/bake);
# 2. blender/fountain/abc_export.py: its frames 46 to 135 thinned to 7 % of the triangles;
# 3. the result to assets/fountain/falls_wedge.abc (another out file for tests: then the shipped one is left alone).
# Then import it: FOUNTAIN_FALLS_REBUILD=1 ue/build.sh past (ue/scripts/fountain.py baked_falls). The browser's still falls
# are one frame of the same file (ue/scripts/web_fountain.py). These are the settings of the shipped file (2026-12-20).
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
W="${1:-renders/fountain/bake}"; RES="${2:-192}"; OUT="${3:-assets/fountain/falls_wedge.abc}"
mkdir -p "$W" "$(dirname "$OUT")"; W="$(cd "$W" && pwd)"
B="blender -b --factory-startup --python-exit-code 1 --python"
timeout -k 30 5400 $B blender/fountain/flip_bake.py -- "$W" "$RES" > "$W/bake.log" 2>&1
[ $? = 0 ] && grep -q "^DONE" "$W/bake.log" && [ -s "$W/falls_wedge.abc" ] || { tail -5 "$W/bake.log"; echo "FALLS FAILED: bake, see $W/bake.log"; exit 1; }
timeout -k 30 3000 $B blender/fountain/abc_export.py -- "$W" 0.07 46 135 falls_wedge_d07.abc > "$W/export.log" 2>&1
[ $? = 0 ] && grep -q "^DONE" "$W/export.log" && [ -s "$W/falls_wedge_d07.abc" ] || { tail -5 "$W/export.log"; echo "FALLS FAILED: export, see $W/export.log"; exit 1; }
grep "^POLYS" "$W/export.log"
# a grid too coarse for the thin veil makes no water at all: what comes out is the domain's box, 6 faces
[ "$(awk '/^POLYS/ {print $2; exit}' "$W/export.log")" -gt 1000 ] || { echo "FALLS FAILED: no water in the simulation (resolution $RES too low? 96 works, 40 does not)"; exit 1; }
cp "$W/falls_wedge_d07.abc" "$OUT" && ls -la "$OUT"

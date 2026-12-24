#!/bin/bash
# The audience's figures, atlases and near textures in one go (blender/crowd_mh.py, tools/crowd_atlas_mh.py):
#     tools/crowd_build.sh [jobs, default 6] [variants, e.g. "0 3 11"; default all]
# The base figures (assets/crowd/mh/cast, blender/crowd_mh_cast.py) are made beforehand, once, with MakeHuman's
# Blender add-on. About a minute and a half a figure and state; logs in assets/crowd/full/log. Then: ue/build.sh crowd
# It stops at the first step that fails (assets/crowd/full/state then says "failed") and writes "ready" only when every
# figure and every step came through; ue/build.sh crowd takes nothing but "ready".
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
JOBS="${1:-6}"; OUT=assets/crowd/full; mkdir -p "$OUT/log" "$OUT/fig" "$OUT/near" "$OUT/preview"
# While this runs the near figures and their textures do not belong together: ue/build.sh crowd refuses (a build
# taken in between gave figures with other figures' textures and torn meshes).
echo building > "$OUT/state"
fail() { echo failed > "$OUT/state"; echo "CROWD BUILD FAILED: $1"; exit 1; }
trap 'fail interrupted' INT TERM
ALL=$(blender -b --factory-startup --python blender/crowd_mh.py -- list 2>/dev/null | grep ^VARIANTS | tr ' ' '\n' | grep : | cut -d: -f1)
[ -n "$ALL" ] || fail "blender/crowd_mh.py lists no figures (is blender on the PATH?)"
# a full build starts clean (a figure left over from another build would be taken into the atlas)
[ -z "${2:-}" ] && rm -f "$OUT"/fig/v*.npz "$OUT"/near/Fig* "$OUT"/preview/v*.png "$OUT"/log/v*.log
# a figure counts when Blender ended well, its log ends in the "figure" line and holds no error
one='log="$0/log/v$1_$2.log"; blender -b --factory-startup --python-exit-code 1 --python blender/crowd_mh.py -- $1 $2 preview > "$log" 2>&1; code=$?
grep -E "^figure|^[A-Za-z]*Error" "$log" | tail -1 | cut -c1-200
if [ $code != 0 ] || ! grep -q "^figure" "$log" || grep -qE "^Traceback|^[A-Za-z]*Error" "$log"; then echo "FIGURE FAILED: $1 $2 (exit $code), see $log"; exit 1; fi'
for v in ${2:-$ALL}; do for s in 0 1; do echo "$v $s"; done; done | xargs -P "$JOBS" -L 1 sh -c "$one" "$OUT" \
    || fail "a figure (see FIGURE FAILED above)"
step() {   # step <script> [arguments]: one of the atlas steps, its last lines shown
    local log="$OUT/log/$(basename "$1" .py)${2:-}.log"
    tools/polychromy_venv/bin/python "$@" > "$log" 2>&1 || { tail -5 "$log"; fail "$* (see $log)"; }
    tail -2 "$log"
}
step tools/crowd_atlas_mh.py
# the cards' in-between poses for rising and sitting down (atlas_r_*.png, "rise" in atlas.json)
step tools/crowd_atlas_mh.py --rise
# how they sit: groups, shifts, empty places (ue/Colosseum/Content/Data/crowd_places.bin)
step tools/crowd_places.py
# the near figures' heads at full detail and the skin's fine relief (near/Fig<NN>_H.png, skin_detail.png; the Mac only)
step tools/crowd_heads.py
echo ready > "$OUT/state"

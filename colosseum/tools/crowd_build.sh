#!/bin/bash
# The audience's figures, atlases and near textures in one go (blender/crowd_mh.py, tools/crowd_atlas_mh.py):
#     tools/crowd_build.sh [jobs, default 6] [variants, e.g. "0 3 11"; default all]
# The base figures (assets/crowd/mh/cast, blender/crowd_mh_cast.py) are made beforehand, once, with MakeHuman's
# Blender add-on. About a minute and a half a figure and state; logs in assets/crowd/full/log. Then: ue/build.sh crowd
# (The figures made from the MetaHuman faces, blender/crowd_real.py with tools/crowd_atlas_real.py, are superseded.)
cd "$(dirname "$0")/.." || exit 1
JOBS="${1:-6}"; OUT=assets/crowd/full; mkdir -p "$OUT/log" "$OUT/fig" "$OUT/near" "$OUT/preview"
# While this runs the near figures and their textures do not belong together: ue/build.sh crowd refuses (a build
# taken in between gave figures with other figures' textures and torn meshes).
echo building > "$OUT/state"
ALL=$(blender -b --factory-startup --python blender/crowd_mh.py -- list 2>/dev/null | grep ^VARIANTS | tr ' ' '\n' | grep : | cut -d: -f1)
# a full build starts clean (a figure left over from another build would be taken into the atlas)
[ -z "$2" ] && rm -f "$OUT"/fig/v*.npz "$OUT"/near/Fig* "$OUT"/preview/v*.png "$OUT"/log/v*.log
for v in ${2:-$ALL}; do for s in 0 1; do echo "$v $s"; done; done | xargs -P "$JOBS" -L 1 sh -c \
    'blender -b --factory-startup --python blender/crowd_mh.py -- $0 $1 preview > '"$OUT"'/log/v$0_$1.log 2>&1; grep -E "^figure|^[A-Za-z]*Error" '"$OUT"'/log/v$0_$1.log | tail -1 | cut -c1-200'
tools/polychromy_venv/bin/python tools/crowd_atlas_mh.py | tail -3
# the cards' in-between poses for rising and sitting down (atlas_r_*.png, "rise" in atlas.json)
tools/polychromy_venv/bin/python tools/crowd_atlas_mh.py --rise | tail -3
# how they sit: groups, shifts, empty places (ue/Colosseum/Content/Data/crowd_places.bin)
tools/polychromy_venv/bin/python tools/crowd_places.py | tail -1
# the near figures' heads at full detail and the skin's fine relief (near/Fig<NN>_H.png, skin_detail.png; the Mac only)
tools/polychromy_venv/bin/python tools/crowd_heads.py | tail -1
echo ready > "$OUT/state"

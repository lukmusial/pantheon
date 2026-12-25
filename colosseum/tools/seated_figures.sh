#!/bin/bash
# The two seated figures of the box opposite the emperor's (the editor and the Vestal), made again in one go:
#
#   tools/seated_figures.sh [<folder>] [--hands thighs|folded|near]
#
# Builds both with blender/box_figures.py (hands laid, clothes simulated, idle baked) into a temporary folder, checks
# them with blender/contact_check.py over the idle, and only if both are built and the check passes copies them to
# <folder>, by default assets/emperor/box20, where ue/scripts/emperor.py reads them ("ue/build.sh emperor past" next).
# --hands is the Vestal's pose (box_figures.py HAND_POSES). The logs and the check's report stay in renders/seated.
set -u
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$ROOT/assets/emperor/box20"
POSE=""
while [ $# -gt 0 ]; do
    case "$1" in
        --hands) POSE="$2"; shift 2 ;;
        *) OUT="$1"; shift ;;
    esac
done
LOGS="$ROOT/renders/seated"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$LOGS" "$OUT"
BLENDER="${BLENDER:-blender}"

build() {   # <name> [args]
    local name="$1"; shift
    "$BLENDER" -b --factory-startup --python-exit-code 1 -P "$ROOT/blender/box_figures.py" -- seated "$name" --out "$TMP" "$@" \
        > "$LOGS/$name.log" 2>&1
}
build Editor & editor=$!
if [ -n "$POSE" ]; then build Vestal --hands "$POSE" & else build Vestal & fi
vestal=$!
wait $editor || { echo "FAILED: the editor, see $LOGS/Editor.log"; kill $vestal 2>/dev/null; exit 1; }
wait $vestal || { echo "FAILED: the Vestal, see $LOGS/Vestal.log"; exit 1; }
"$BLENDER" -b --factory-startup --python-exit-code 1 -P "$ROOT/blender/contact_check.py" -- Editor Vestal --dir "$TMP" --frames 7 --strict \
    --json "$LOGS/check.json" > "$LOGS/check.log" 2>&1
checked=$?
cat "$LOGS/check.txt"
[ $checked = 0 ] || { echo "FAILED: the check above; $OUT is as it was"; exit 1; }
cp "$TMP"/*.fbx "$TMP"/*.abc "$OUT/" && echo "the editor and the Vestal are in $OUT"

#!/bin/bash
# MetaHuman presets for the box figures and the crowd's faces, out of the engine's own MetaHumanCharacter plugin:
#
#   tools/metahuman/export.sh presets <scratch folder> [Name ...]   bodies, faces and textures (mh_export.py)
#   tools/metahuman/export.sh hires   <scratch folder> [Name ...]   the 4k textures (hires_export.py, hires_decode.py)
#
# Names: from presets.json (default all; the box figures use Lorenzo, Victor and Vivian). <scratch folder> gets a
# small Unreal project (MHScratch, about the presets only) and out/<name>/ with the files; nothing of the project's
# content is touched. Copy out/presets/<name> to assets/emperor/mh/<name> for blender/box_figures.py. "hires" writes
# decoded textures to out/mh/<name>/hires: copy those to assets/emperor/mh/<name>/hires. It needs the high-resolution
# textures downloaded beforehand by hand, signed in (hires_export.py says how).
# None of it belongs in the repository: MetaHuman content may be used in Unreal projects only, not published as files.
# It renders (texture blits): run it holding the GPU lock.
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; ROOT="$(cd "$HERE/../../.." && pwd)"
STEP=${1:?usage: export.sh presets|hires <scratch folder> [Name ...]}; S=${2:?usage: export.sh presets|hires <scratch folder> [Name ...]}
shift 2
. "$ROOT/shared/tools/ue_env.sh" || exit 1
case "$STEP" in presets) SCRIPT=mh_export; TAG=mh_export ;; hires) SCRIPT=hires_export; TAG=mh_hires ;; *) echo "export.sh: presets or hires, not $STEP"; exit 2 ;; esac
mkdir -p "$S/MHScratch/Content" "$S/MHScratch/Config" "$S/out/$STEP"; S="$(cd "$S" && pwd)"
[ -f "$S/MHScratch/MHScratch.uproject" ] || cat > "$S/MHScratch/MHScratch.uproject" <<'JSON'
{
	"FileVersion": 3,
	"EngineAssociation": "5.9",
	"Category": "",
	"Description": "",
	"Plugins": [
		{"Name": "MetaHumanCharacter", "Enabled": true},
		{"Name": "HairStrands", "Enabled": true},
		{"Name": "PythonScriptPlugin", "Enabled": true},
		{"Name": "EditorScriptingUtilities", "Enabled": true},
		{"Name": "AlembicHairImporter", "Enabled": true}
	]
}
JSON
python3 - "$HERE/presets.json" "$S/out/$STEP" "$S/$STEP.json" "$@" <<'PY' || exit 1
import json, sys
src, out, job, names = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
chars = json.load(open(src))["chars"]
lost = set(names) - {c["name"] for c in chars}
if lost:
    sys.exit("export.sh: not in presets.json: " + ", ".join(sorted(lost)))
json.dump({"out": out, "chars": [c for c in chars if not names or c["name"] in names]}, open(job, "w"), indent=1)
PY
MH_JOB="$S/$STEP.json" timeout -k 60 3600 "$UE_CMD" "$S/MHScratch/MHScratch.uproject" -run=pythonscript -script="$HERE/$SCRIPT.py" \
    -AllowCommandletRendering -unattended -nosplash -nop4 -stdout > "$S/$STEP.log" 2>&1
grep -E "LogPython: (Warning: \[$TAG\]|Error)|Failed to compile" "$S/$STEP.log" | grep -v LogInit | cut -c1-220 | tail -20
grep -q "\[$TAG\] all done" "$S/$STEP.log" || { echo "METAHUMAN EXPORT FAILED, see $S/$STEP.log"; exit 1; }
if [ "$STEP" = hires ]; then
    "$ROOT/colosseum/tools/polychromy_venv/bin/python" "$HERE/hires_decode.py" "$S/out/hires" "$S/out/mh" || exit 1
fi
echo "metahuman $STEP done: $S/out"

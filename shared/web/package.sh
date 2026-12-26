#!/bin/bash
# Build, cook, stage and package an Unreal project for the web (Wasm), then check the stage.
#
#   shared/web/package.sh <project.uproject> <output folder> [Development|Shipping] [more BuildCookRun arguments]
#
# The staged web site ends up in <output folder>/Wasm (with serve.py and play-<project>.sh beside it);
# the files that must never go public (symbols, UAT manifests) in <output folder>/Wasm-Debug.
# Examples of more arguments: -map=/Game/Maps/Web (cook only that map), -skipcook (config or code change
# only), -nocompileeditor (the editor is already built and the C++ is unchanged).
#
# Environment:
#   WEB_LOCK=<folder>  take this mkdir lock while cooking and staging (the projects' content locks), e.g.
#                      $HOME/dev/monuments-work/mono/pantheon.lock
#   WEB_LOG=<file>     the UAT log (default <output folder>/package.log)
#   WEB_TIMEOUT=<s>    give up after this many seconds (default 10800)
#   WEB_COOKER_ARGS    more cooker arguments, e.g. the static lighting switch a baked web level needs:
#                      "-ini:Engine:[/Script/Engine.RendererSettings]:r.AllowStaticLighting=True"
#
# Page patches: every shared/web/page_patches/<file>.<name>.patch is a local fix to one of the engine's page files
# (Engine/Platforms/Wasm/Build/Template/<file>). For the run, the script writes the patched file into the project's
# Build/Wasm/Template/, which the engine's staging lets replace its template file by file, and removes it afterwards;
# the engine install stays untouched. A patch the engine's file already carries is skipped; one that applies neither
# way stops the package (the engine's file changed: redo the patch).
# Page scripts: every shared/web/page_scripts/<file>.<name>.js is added the same way to the end of that page file (the
# touch controls, the workaround for Safari's indirect draws).
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/env.sh"

PROJECT=${1:?usage: package.sh <project.uproject> <output folder> [Development|Shipping] [BuildCookRun args]}
OUT=${2:?usage: package.sh <project.uproject> <output folder> [Development|Shipping] [BuildCookRun args]}
# UAT runs from the engine's folder: make the project path absolute
PROJECT=$(cd "$(dirname "$PROJECT")" && pwd)/$(basename "$PROJECT")
CONFIG=${3:-Development}
shift $(( $# >= 3 ? 3 : $# ))
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
LOG=${WEB_LOG:-$OUT/package.log}

PATCHED=()
cleanup() {
    [ ${#PATCHED[@]} -gt 0 ] && rm -f "${PATCHED[@]}"
    rmdir "$(dirname "$PROJECT")/Build/Wasm/Template" 2>/dev/null
    [ -n "${WEB_LOCK:-}" ] && rmdir "$WEB_LOCK" 2>/dev/null
    return 0
}
trap cleanup EXIT
if [ -n "${WEB_LOCK:-}" ]; then
    until mkdir "$WEB_LOCK" 2>/dev/null; do sleep 5; done
fi

# The page patches (see above)
TEMPLATE="$UE_ROOT/Engine/Platforms/Wasm/Build/Template"
PROJECT_TEMPLATE="$(dirname "$PROJECT")/Build/Wasm/Template"
for PATCH in "$HERE"/page_patches/*.patch; do
    [ -f "$PATCH" ] || continue
    NAME=$(basename "$PATCH")
    FILE=${NAME%.*.patch}
    if [ -e "$PROJECT_TEMPLATE/$FILE" ]; then
        echo "package: $PROJECT_TEMPLATE/$FILE already exists (the project's own template file?): $NAME not applied" >&2
        exit 1
    fi
    if patch -s -f --dry-run -R -o /dev/null "$TEMPLATE/$FILE" < "$PATCH" > /dev/null 2>&1; then
        echo "package: page patch $NAME: the engine's $FILE has it already"
        continue
    fi
    mkdir -p "$PROJECT_TEMPLATE"
    if ! patch -s -f -o "$PROJECT_TEMPLATE/$FILE" "$TEMPLATE/$FILE" < "$PATCH" > /dev/null 2>&1; then
        rm -f "$PROJECT_TEMPLATE/$FILE" "$PROJECT_TEMPLATE/$FILE.rej" "$PROJECT_TEMPLATE/$FILE.orig"
        echo "package: page patch $NAME does not apply to $TEMPLATE/$FILE: redo it" >&2
        exit 1
    fi
    PATCHED+=("$PROJECT_TEMPLATE/$FILE")
    echo "package: page patch $NAME applied"
done
# The page scripts (see above): each is added to the end of its page file, patched or not
for SCRIPT in "$HERE"/page_scripts/*.js; do
    [ -f "$SCRIPT" ] || continue
    NAME=$(basename "$SCRIPT")
    FILE=${NAME%.*.js}
    if [ ! -f "$TEMPLATE/$FILE" ]; then
        echo "package: page script $NAME: the engine has no page file $FILE" >&2
        exit 1
    fi
    case " ${PATCHED[*]-} " in
        *" $PROJECT_TEMPLATE/$FILE "*) ;;
        *)
            if [ -e "$PROJECT_TEMPLATE/$FILE" ]; then
                echo "package: $PROJECT_TEMPLATE/$FILE already exists (the project's own template file?): $NAME not added" >&2
                exit 1
            fi
            mkdir -p "$PROJECT_TEMPLATE"
            cp "$TEMPLATE/$FILE" "$PROJECT_TEMPLATE/$FILE" || exit 1
            PATCHED+=("$PROJECT_TEMPLATE/$FILE") ;;
    esac
    { echo; cat "$SCRIPT"; } >> "$PROJECT_TEMPLATE/$FILE" || exit 1
    echo "package: page script $NAME added"
done

echo "package: $PROJECT -> $OUT/Wasm ($CONFIG), log $LOG"
START=$(date +%s)
timeout "${WEB_TIMEOUT:-10800}" "$UAT" BuildCookRun -project="$PROJECT" -platform=Wasm -clientconfig="$CONFIG" \
    -build -cook -stage -pak -iostore -package -archive -archivedirectory="$OUT" \
    -nop4 -unattended -utf8output \
    -AdditionalCookerOptions="-unattended -nopause -nosplash -nullrhi ${WEB_COOKER_ARGS:-}" "$@" > "$LOG" 2>&1
CODE=$?
echo "package: UAT exit $CODE after $(( $(date +%s) - START )) s"
if [ $CODE -ne 0 ] || ! grep -q "BUILD SUCCESSFUL" "$LOG"; then
    grep -E "Error|error:|ERROR" "$LOG" | tail -20
    exit 1
fi
"$UE_PY" -I "$WASM_TOOLS/deploy/check_stage.py" "$OUT/Wasm" 2>&1 | tail -15

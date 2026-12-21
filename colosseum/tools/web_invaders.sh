#!/bin/bash
# The invader check of the browser version: the invader tour (-ColosseumInvaderTour) on a Development stage, its result
# read from the page's console, not from OPFS.
#
#   colosseum/tools/web_invaders.sh <Development stage>/Wasm <out folder> [--plain]
#
# Why a Development stage and the console: a Shipping stage passes no engine arguments from the page (so the tour never
# starts) and logs nothing; and with webrun --url the harness often stalls after the game quits, before it reads OPFS
# (invtour/report.txt). A Development stage prints every tour line (LogMonuments "invader tour: ...") to the console,
# which the harness saves as <out>/console.log as the run goes, so the result survives a stall. --stop-on ends the run
# two seconds after the summary line, before the game's own quit.
# The content of a Development and a Shipping stage of the same cook is the same; only the program differs.
# --plain: serve the stage with shared/web/plain_serve.py (a plain static host such as GitHub Pages: no headers, gzip
# siblings unused unless shared/web/gzip_stage.py made them) and load it with webrun --url, as the hosted page loads.
# Exit 0 when every check passes; <out>/report.txt holds the tour's lines.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
STAGE=${1:?usage: web_invaders.sh <Development stage>/Wasm <out folder> [--plain]}
OUT=${2:?usage: web_invaders.sh <Development stage>/Wasm <out folder> [--plain]}
MODE=${3:-}
FX=$ROOT/colosseum/ue/Colosseum/Build/Wasm/fixtures.json
mkdir -p "$OUT"
if ls "$STAGE"/*/Binaries/Wasm/*Shipping* >/dev/null 2>&1; then
    echo "web_invaders: $STAGE is a Shipping stage: it passes no arguments to the game, so the tour cannot run" >&2
    exit 2
fi
. "$ROOT/shared/web/env.sh"
if [ "$MODE" = "--plain" ]; then
    PORT=${WEB_INVADERS_PORT:-8793}
    python3 "$ROOT/shared/web/plain_serve.py" "$STAGE" --port "$PORT" --mbit "${WEB_INVADERS_MBIT:-300}" > "$OUT/http.log" 2>&1 &
    SRV=$!; trap 'kill $SRV 2>/dev/null' EXIT; sleep 2
    timeout -k 30 600 "$WEB_VENV_PY" "$WASM_TOOLS/web/webrun.py" run --url "http://127.0.0.1:$PORT/index.html" \
        --fixture invaders --fixtures "$FX" --out "$OUT" --stop-on "invader tour: [0-9]+ of [0-9]+ checks pass" > "$OUT/run.log" 2>&1
else
    timeout -k 30 600 "$WEB_VENV_PY" "$WASM_TOOLS/web/webrun.py" run --stage "$STAGE" \
        --fixture invaders --fixtures "$FX" --out "$OUT" --stop-on "invader tour: [0-9]+ of [0-9]+ checks pass" > "$OUT/run.log" 2>&1
fi
echo "webrun exit $? (a stall after the stop does not matter: the result is read from the console)"
grep -o "invader tour: .*" "$OUT/console.log" 2>/dev/null > "$OUT/report.txt"
grep -c "invader tour: PASS" "$OUT/report.txt" | sed 's/^/passed lines: /'
grep "invader tour: FAIL" "$OUT/report.txt" | head -n 5
SUMMARY=$(grep -E "invader tour: [0-9]+ of [0-9]+ checks pass" "$OUT/report.txt" | tail -n 1)
echo "${SUMMARY:-invader tour: no summary line in $OUT/console.log (did the stage load? see $OUT/run.log)}"
[[ "$SUMMARY" =~ ([0-9]+)\ of\ ([0-9]+) ]] && [ "${BASH_REMATCH[1]}" = "${BASH_REMATCH[2]}" ]

#!/bin/bash
# Load a staged web build in Chrome with the engine's harness (webrun.py, Playwright) and write result.json,
# console.log and screenshots to <out>:
#   shared/web/run.sh <stage>/Wasm <out> [fixture, default boot] [more webrun.py run options]
# Fixtures: boot (to UE_RUN READY, then 10 s), idle (60 s of frame times, needs a Development stage), perf, look.
# Chrome runs headed but off-screen (no focus is taken); add --headless for a run without a window.
# Frame numbers need headed Chrome: a headless page runs requestAnimationFrame at about 15 Hz.
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/env.sh"
STAGE=${1:?usage: run.sh <stage>/Wasm <out> [fixture] [webrun.py options]}
OUT=${2:?usage: run.sh <stage>/Wasm <out> [fixture] [webrun.py options]}
FIXTURE=${3:-boot}
shift $(( $# >= 3 ? 3 : $# ))
mkdir -p "$OUT"
exec "$WEB_VENV_PY" "$WASM_TOOLS/web/webrun.py" run --stage "$STAGE" --fixture "$FIXTURE" --out "$OUT" "$@"

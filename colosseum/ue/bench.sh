#!/bin/bash
# Risk-test benchmark, offscreen: ue/bench.sh <output folder> [extra Unreal arguments]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; OUT="$ROOT/$1"; mkdir -p "$OUT"
. "$ROOT/../shared/tools/ue_env.sh" || exit 1
"$UE_APP" \
    "$ROOT/ue/Colosseum/Colosseum.uproject" /Game/Maps/Colosseum -game -RenderOffscreen -windowed -ResX=1920 -ResY=1080 \
    -unattended -nosplash -nop4 -NoLoadingScreen -nosound -ColosseumBench="$OUT" -stdout -FullStdOutLogOutput "${@:2}" > "$OUT/run.log" 2>&1

#!/bin/bash
# Risk-test benchmark, offscreen: ue/bench.sh <output folder> [extra Unreal arguments]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; OUT="$ROOT/$1"; mkdir -p "$OUT"
"/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" \
    "$ROOT/ue/Colosseum/Colosseum.uproject" /Game/Maps/Colosseum -game -RenderOffscreen -windowed -ResX=1920 -ResY=1080 \
    -unattended -nosplash -nop4 -NoLoadingScreen -nosound -ColosseumBench="$OUT" -stdout -FullStdOutLogOutput "${@:2}" > "$OUT/run.log" 2>&1

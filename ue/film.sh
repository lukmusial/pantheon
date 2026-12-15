#!/bin/bash
# The fly-through film, offscreen: ue/film.sh <output folder> [extra Unreal arguments, e.g. -ColosseumFilmStep=15]
# Saves frame.NNNNN.png (30 fps) and cues.csv into the folder; tools/film_encode.sh turns them into the MP4.
# The gladiators' mist is denser than in the game (0.12, not 0.035), to read in the film's close shots against the
# sunlit podium; arguments given here come first on the command line and so win.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; OUT="$ROOT/$1"; mkdir -p "$OUT"
"/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" \
    "$ROOT/ue/Colosseum/Colosseum.uproject" /Game/Maps/Colosseum -game -RenderOffscreen -windowed -ResX=1920 -ResY=1080 \
    -unattended -nosplash -nop4 -NoLoadingScreen -nosound -UseFixedTimeStep -FPS=30 \
    -ColosseumFilm="$ROOT/tools/film/flythrough.txt" -ColosseumFilmOut="$OUT" -stdout -FullStdOutLogOutput "${@:2}" \
    -ColosseumArenaDensity=0.12 -ColosseumArenaGlow=0.03 > "$OUT/run.log" 2>&1

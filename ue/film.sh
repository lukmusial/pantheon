#!/bin/bash
# The fly-through film, offscreen: ue/film.sh <output folder> [extra Unreal arguments, e.g. -ColosseumFilmStep=15]
# Saves frame.NNNNN.png (30 fps) and cues.csv into the folder; tools/film_encode.sh turns them into the MP4.
# The gladiators' mist is denser than in the game (0.12, not 0.035), to read in the film's close shots against the
# sunlit podium; arguments given here come first on the command line and so win.
# Sound: the engine's spatial mix (AColosseumSound) is rendered offline, one frame of audio per engine tick
# (-DeterministicAudio), and written to mix_ue.wav for the saved span; add -ColosseumSoundStems for the four stems.
# FILM_SOUND=0 ue/film.sh ... renders without sound (-nosound), as before; tools/film_mix.py mixes from cues.csv then.
# Landscape: FILM_RES=1920x1080 FILM_PATH=tools/film/flythrough_landscape.txt ue/film.sh ... (python3
# tools/film_path.py --landscape writes that path); the default is portrait, 1080x1920, tools/film/flythrough.txt.
# Clouds (ue/scripts/clouds.py): traced at full resolution every frame (volumetric render target mode 3, no
# reprojection from the frame before) and with about 2.5 times the app's samples (DistanceToSampleMaxCount 6 km,
# not 15), so they neither shimmer nor smear from frame to frame and two renders of a frame match.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; OUT="$ROOT/$1"; mkdir -p "$OUT"
SOUND=-DeterministicAudio; [ "${FILM_SOUND:-1}" = 0 ] && SOUND=-nosound
RES="${FILM_RES:-1080x1920}"; RX="${RES%x*}"; RY="${RES#*x}"; FILMPATH="$ROOT/${FILM_PATH:-tools/film/flythrough.txt}"
"/Users/Shared/Epic Games/UE_5.9/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor" \
    "$ROOT/ue/Colosseum/Colosseum.uproject" /Game/Maps/Colosseum -game -RenderOffscreen -windowed -ResX="$RX" -ResY="$RY" \
    -unattended -nosplash -nop4 -NoLoadingScreen $SOUND -UseFixedTimeStep -FPS=30 \
    -ColosseumFilm="$FILMPATH" -ColosseumFilmOut="$OUT" -stdout -FullStdOutLogOutput "${@:2}" \
    -ColosseumArenaDensity=0.12 -ColosseumArenaGlow=0.03 \
    -dpcvars=r.VolumetricRenderTarget.Mode=3,r.VolumetricCloud.DistanceToSampleMaxCount=6 > "$OUT/run.log" 2>&1

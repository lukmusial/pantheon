#!/bin/bash
# The film's MP4 from a render folder: tools/film_encode.sh <folder> [mix.wav]
# Frames frame.NNNNN.png at 30 fps (ue/film.sh), from the first one there (a part rendered with -ColosseumFilmFrom
# starts later); with a sound track (mix_ue.wav from the render, or tools/film_mix.py's mix.wav) it is muxed in as AAC.
set -euo pipefail
DIR="$1"; MIX="${2:-}"
OUT="$DIR/colosseum_flythrough.mp4"
FRAMES=("$DIR"/frame.[0-9][0-9][0-9][0-9][0-9].png); FIRST=${FRAMES[0]##*/frame.}; FIRST=$((10#${FIRST%.png}))
if [ -n "$MIX" ]; then
    ffmpeg -y -loglevel error -framerate 30 -start_number "$FIRST" -i "$DIR/frame.%05d.png" -i "$MIX" -map 0:v -map 1:a \
        -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -movflags +faststart -c:a aac -b:a 192k -shortest "$OUT"
else
    ffmpeg -y -loglevel error -framerate 30 -start_number "$FIRST" -i "$DIR/frame.%05d.png" \
        -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -movflags +faststart "$OUT"
fi
echo "$OUT"

#!/bin/bash
# The film's MP4 from a render folder: tools/film_encode.sh <folder> [mix.wav]
# Frames frame.NNNNN.png at 30 fps (ue/film.sh); with a sound track (tools/film_mix.py) it is muxed in as AAC.
set -euo pipefail
DIR="$1"; MIX="${2:-}"
OUT="$DIR/colosseum_flythrough.mp4"
if [ -n "$MIX" ]; then
    ffmpeg -y -loglevel error -framerate 30 -i "$DIR/frame.%05d.png" -i "$MIX" -map 0:v -map 1:a \
        -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -movflags +faststart -c:a aac -b:a 192k -shortest "$OUT"
else
    ffmpeg -y -loglevel error -framerate 30 -i "$DIR/frame.%05d.png" \
        -c:v libx264 -preset slow -crf 17 -pix_fmt yuv420p -movflags +faststart "$OUT"
fi
echo "$OUT"

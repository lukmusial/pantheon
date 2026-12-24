#!/bin/bash
# Local fixes to the engine's browser harness (Engine/Platforms/Wasm/Build/Tools/web), put into the engine install:
#
#   shared/web/engine_patches/apply.sh            apply those that are missing (an engine update takes them away)
#   shared/web/engine_patches/apply.sh --check    only say; exit 1 when one is missing
#
# Unlike the page files (page_patches/, applied for a package run and removed again), the harness has no place in the
# project that would replace it, so its file in the engine is changed; the file as it was is kept beside it as <file>.orig.
# <file>.<name>.patch is a unified diff of <file>. One that applies neither way stops here: redo it.
#   run_page.py.kill-pipe-holders.patch  ends Chrome's crash reporter, which holds the driver's pipe: without it every run
#                                        hangs after its end until the watchdog (exit 126)
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/../../tools/ue_env.sh" || exit 1
DIR=${WEB_HARNESS_DIR:-$UE_ROOT/Engine/Platforms/Wasm/Build/Tools/web}
bad=0
for p in "$HERE"/*.patch; do
    n=$(basename "$p"); f=$DIR/${n%.*.patch}
    if patch -s -f --dry-run -R -o /dev/null "$f" < "$p" > /dev/null 2>&1; then
        [ "${1:-}" = --check ] || echo "engine patch $n: already in"
    elif [ "${1:-}" = --check ]; then
        echo "engine patch $n is missing in $f: run shared/web/engine_patches/apply.sh"; bad=1
    elif patch -s -f --dry-run -o /dev/null "$f" < "$p" > /dev/null 2>&1; then
        cp -p "$f" "$f.orig" && patch -s -f "$f" < "$p" && echo "engine patch $n: applied (before: $f.orig)" || bad=1
    else
        echo "engine patch $n does not apply to $f: redo it" >&2; bad=1
    fi
done
exit $bad

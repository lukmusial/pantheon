#!/bin/bash
# Run a command while holding a mkdir lock (released on exit, also on Ctrl+C or failure):
#   shared/web/with_lock.sh <lock folder> <command> [args...]
# e.g. the GPU lock for browser runs: with_lock.sh /private/tmp/claude-501/s/883446729817/scratchpad/ue.lock shared/web/run.sh ...
LOCK=${1:?usage: with_lock.sh <lock folder> <command> [args...]}
shift
until mkdir "$LOCK" 2>/dev/null; do sleep 5; done
trap 'rmdir "$LOCK" 2>/dev/null' EXIT INT TERM
"$@"

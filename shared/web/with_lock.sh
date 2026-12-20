#!/bin/bash
# Run a command while holding a mkdir lock, first come, first served (released on exit, also on Ctrl+C or failure):
#   shared/web/with_lock.sh <lock folder> <command> [args...]
# e.g. the GPU lock for browser runs: with_lock.sh /private/tmp/claude-501/s/883446729817/scratchpad/ue.lock shared/web/run.sh ...
# The queue and the stale-lock clearing are in shared/tools/fifo_lock.sh.
exec "$(cd "$(dirname "$0")/../tools" && pwd)/fifo_lock.sh" "$@"

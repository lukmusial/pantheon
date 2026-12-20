#!/bin/bash
# First-come, first-served mkdir lock: run a command while holding the lock, in the order the jobs asked for it.
#
#   shared/tools/fifo_lock.sh <lock folder> <command> [args...]
#
# Each waiting job puts a ticket (its arrival time in microseconds and its pid) in <lock folder>.queue/ and takes
# the lock only when its ticket is the oldest one whose job is still alive. The lock itself is still the plain mkdir
# folder, so scripts that take it with `until mkdir <lock folder>` keep working; they just do not queue. The holder
# writes its pid into the lock folder, so a lock left behind by a job that died is cleared after 30 s. The lock and
# the ticket are released on exit, also on Ctrl+C or failure.
LOCK=${1:?usage: fifo_lock.sh <lock folder> <command> [args...]}
shift
QUEUE="$LOCK.queue"
mkdir -p "$QUEUE"
TICKET="$QUEUE/$(perl -MTime::HiRes=time -e 'printf "%d", time * 1e6').$$"
: > "$TICKET"
held=0
cleanup() {
    rm -f "$TICKET"
    if [ "$held" = 1 ]; then rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM

head_ticket() {
    # the oldest ticket whose job is alive; tickets of dead jobs are removed on the way
    for t in $(ls "$QUEUE" 2>/dev/null | sort -n); do
        if kill -0 "${t##*.}" 2>/dev/null; then echo "$t"; return; fi
        rm -f "$QUEUE/$t"
    done
}

dead_since=""
while :; do
    if [ "$(head_ticket)" = "${TICKET##*/}" ] && mkdir "$LOCK" 2>/dev/null; then
        echo $$ > "$LOCK/pid"
        held=1
        break
    fi
    # a lock whose recorded holder has died is cleared after 30 s (a lock without a pid file is left alone)
    holder=$(cat "$LOCK/pid" 2>/dev/null)
    if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then
        now=$(date +%s)
        if [ -z "$dead_since" ]; then dead_since=$now
        elif [ $((now - dead_since)) -ge 30 ]; then rm -f "$LOCK/pid"; rmdir "$LOCK" 2>/dev/null; dead_since=""
        fi
    else
        dead_since=""
    fi
    sleep 3
done
rm -f "$TICKET"
"$@"

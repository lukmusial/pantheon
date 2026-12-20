#!/bin/bash
# Serve a staged web build locally, cross-origin isolated (COOP/COEP headers, byte ranges, .br files), with the
# engine's serve.py:   shared/web/serve.sh <stage>/Wasm [port, default 8900] [more serve.py options, e.g. --net 50mbit]
# Then open http://127.0.0.1:<port>/index.html in Chrome. Ctrl+C stops it.
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/env.sh"
STAGE=${1:?usage: serve.sh <stage>/Wasm [port] [serve.py options]}
PORT=${2:-8900}
shift $(( $# >= 2 ? 2 : $# ))
exec "$UE_PY" "$WASM_TOOLS/web/serve.py" --root "$STAGE" --port "$PORT" "$@"

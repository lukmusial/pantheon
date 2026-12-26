#!/bin/bash
# Put the GitHub Pages site together: the front page (site/), both games' Shipping stages and their credits.
#   shared/web/pages_site.sh <Colosseum stage>/Wasm <Pantheon stage>/Wasm <output folder>
# Writes <output folder>/site and <output folder>/web-site.tgz. The site is not in git: Colosseum's .wasm is over GitHub's
# 100 MB a file. Upload web-site.tgz to a release, then run the workflow .github/workflows/pages.yml with that release's tag:
#   gh release create <tag> <output folder>/web-site.tgz --prerelease --title "..." --notes "..."
#   gh workflow run pages.yml -f tag=<tag>
# GitHub Pages sends no COOP/COEP headers and no Brotli: the stages' service worker adds the headers, gzip_stage.py the
# .gz files it loads instead; the .br files are left out. Test it first with plain_serve.py, under /<repository name>/.
set -euo pipefail
R=$(cd "$(dirname "$0")/../.." && pwd)
COL=${1:?usage: pages_site.sh <Colosseum Wasm> <Pantheon Wasm> <output folder>}; PAN=${2:?}; OUT=${3:?}
mkdir -p "$OUT"; S="$OUT/site"
[ -e "$S" ] && { echo "$S exists: remove it or give another folder"; exit 1; }
mkdir "$S"; cp -R "$R/site/." "$S/"; touch "$S/.nojekyll"
credits() {  # <game folder> <intro> <files...>
    local g=$1; cat "$R/$g/$2"; shift 2
    for f in "$@"; do printf '\n\n==== %s ====\n\n' "$f"; cat "$R/$g/$f"; done
}
for g in colosseum pantheon; do
    [ $g = colosseum ] && SRC=$COL || SRC=$PAN
    cp -cR "$SRC" "$S/$g"
    python3 "$R/shared/web/gzip_stage.py" "$S/$g" | tail -1
    find "$S/$g" -name '*.br' -delete
    # the page's scripts by content (?v=...): Pages lets a browser keep a file for 10 minutes, and a returning visitor
    # had the old script with the new game
    python3 - "$S/$g" <<'PY'
import hashlib, os, re, sys
d = sys.argv[1]; p = os.path.join(d, 'index.html'); t = open(p, encoding='utf-8').read()
def versioned(m):
    f = os.path.join(d, m.group(2))
    return m.group(1) + m.group(2) + '?v=' + hashlib.sha1(open(f, 'rb').read()).hexdigest()[:12] + '"' if os.path.isfile(f) else m.group(0)
t, n = re.subn(r'(<script[^>]*\ssrc=")([\w.-]+\.js)"', versioned, t)
open(p, 'w', encoding='utf-8').write(t); print('page scripts by content:', n)
PY
    rm -f "$S/$g/_headers"
done
credits colosseum docs/app_credits.txt reference/sources.md assets/crowd/mh/LICENSES.md ../shared/reference/sources.md \
    ../shared/assets/statues/manifest.md > "$S/colosseum/CREDITS.txt"
credits pantheon docs/app_credits.txt ../shared/assets/statues/manifest.md assets/paintings/sources.md \
    assets/eagle/photos/SOURCES.md > "$S/pantheon/CREDITS.txt"
if grep -rlaE "$HOME" "$S"; then echo "the files above name this computer's home folder: not packed"; exit 1; fi
COPYFILE_DISABLE=1 tar -czf "$OUT/web-site.tgz" -C "$S" .
du -sh "$S" "$OUT/web-site.tgz"

#!/usr/bin/env python3
"""Make a staged web build download small from a plain static host (GitHub Pages, python3 -m http.server).

UAT writes Brotli siblings (.br) of the stage's files, but only a host that answers with them and
Content-Encoding: br uses them; a plain static host sends the raw files (the Development .wasm: 211 MB). This
writes gzip siblings (.gz) of the files that compress well and puts a small wrapper round fetch() at the top of
the stage's service worker (sw.js): a whole-file GET of a listed file loads the .gz instead and decompresses it
in the browser (DecompressionStream('gzip'); Chrome 159 has no 'brotli' there). Range requests (a resumed load)
still go to the raw file, which stays in the stage. The page needs the service worker for this (it is on by
default; with ?sw=0 the raw files are loaded).

    python3 shared/web/gzip_stage.py <stage folder> [--min-ratio 0.85] [--level 9]

Run it after every stage or package (it is idempotent: the wrapper is replaced, not added twice).
"""

import argparse
import gzip
import json
import os
import re
import shutil
import sys

MARK_BEGIN = "// gzip_stage.py begin"
MARK_END = "// gzip_stage.py end"

WRAPPER = r"""%(begin)s: whole-file loads of these files come as their .gz siblings, decompressed here
const GZ_SIBLINGS = %(table)s;
const gzPlainFetch = self.fetch.bind(self);
self.fetch = (input, init) => {
  try {
    const req = input instanceof Request ? input : null;
    const url = new URL(req ? req.url : String(input), self.registration.scope);
    const method = (init && init.method) || (req && req.method) || 'GET';
    const headers = new Headers((init && init.headers) || (req && req.headers) || {});
    const rel = url.origin === self.location.origin ? decodeURIComponent(url.pathname).slice(new URL(self.registration.scope).pathname.length) : null;
    const size = rel !== null ? GZ_SIBLINGS[rel] : undefined;
    if (size === undefined || method !== 'GET' || headers.has('Range')) return gzPlainFetch(input, init);
    const gzUrl = new URL(url.pathname + '.gz' + url.search, url.origin).href;
    const gzInit = { ...(init || {}) };
    if (req) { gzInit.cache = gzInit.cache || req.cache; gzInit.signal = gzInit.signal || req.signal; gzInit.credentials = gzInit.credentials || req.credentials; }
    return gzPlainFetch(gzUrl, gzInit).then((r) => {
      if (!r.ok || r.status !== 200) return gzPlainFetch(input, init);
      const type = /\.wasm$/.test(rel) ? 'application/wasm' : /\.js$/.test(rel) ? 'text/javascript' : 'application/octet-stream';
      return new Response(r.body.pipeThrough(new DecompressionStream('gzip')),
        { status: 200, statusText: 'OK', headers: { 'Content-Type': type, 'Content-Length': String(size) } });
    });
  } catch (e) {
    return gzPlainFetch(input, init);
  }
};
%(end)s
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage")
    ap.add_argument("--min-ratio", type=float, default=0.85, help="write a .gz only below this size ratio")
    ap.add_argument("--level", type=int, default=9)
    args = ap.parse_args()
    stage = os.path.abspath(args.stage)
    sw = os.path.join(stage, "sw.js")
    listing = os.path.join(stage, "wasm-cache.json")
    if not os.path.isfile(sw) or not os.path.isfile(listing):
        sys.exit("gzip_stage: %s has no sw.js or wasm-cache.json (not a staged web build)" % stage)
    with open(listing) as f:
        entries = json.load(f)
    table, raw_total, wire_total = {}, 0, 0
    for e in entries:
        rel, size = e["url"], int(e.get("size", 0))
        path = os.path.join(stage, rel)
        raw_total += size
        if size < 64 * 1024 or not os.path.isfile(path):
            wire_total += size
            continue
        gz = path + ".gz"
        with open(path, "rb") as src, gzip.open(gz, "wb", compresslevel=args.level) as dst:
            shutil.copyfileobj(src, dst, 1 << 22)
        gz_size = os.path.getsize(gz)
        if gz_size < args.min_ratio * size:
            table[rel] = size
            wire_total += gz_size
            print("gzip_stage: %-70s %7.1f MB -> %6.1f MB" % (rel[-70:], size / 1e6, gz_size / 1e6))
        else:
            os.remove(gz)
            wire_total += size
    with open(sw) as f:
        text = f.read()
    text = re.sub(re.escape(MARK_BEGIN) + r".*?" + re.escape(MARK_END) + r"\n", "", text, flags=re.S)
    text = WRAPPER % {"begin": MARK_BEGIN, "end": MARK_END, "table": json.dumps(table, indent=0)} + text
    with open(sw, "w") as f:
        f.write(text)
    for stale in (sw + ".br",):
        if os.path.exists(stale):
            os.remove(stale)  # the .br of the old sw.js would no longer match it
    print("gzip_stage: %d files with .gz siblings; listed files %.1f MB raw, %.1f MB on a plain host" % (
        len(table), raw_total / 1e6, wire_total / 1e6))


if __name__ == "__main__":
    main()

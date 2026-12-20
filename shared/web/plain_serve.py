#!/usr/bin/env python3
"""A plain static server like GitHub Pages' for load tests: no custom headers, no Content-Encoding, no Range
(whole files, as python3 -m http.server), with an optional link limit shared by all connections.

    python3 shared/web/plain_serve.py <folder> [--port 8765] [--mbit 300] [--rtt-ms 20]
"""

import argparse
import functools
import http.server
import threading
import time


class Link:
    """A token bucket shared by every response: the whole link's bandwidth, as one household line."""

    def __init__(self, mbit):
        self.rate = mbit * 1e6 / 8 if mbit > 0 else 0
        self.lock = threading.Lock()
        self.next_free = time.monotonic()

    def take(self, n):
        if not self.rate:
            return
        with self.lock:
            now = time.monotonic()
            start = max(now, self.next_free)
            self.next_free = start + n / self.rate
            wait = self.next_free - now
        if wait > 0:
            time.sleep(wait)


class Handler(http.server.SimpleHTTPRequestHandler):
    link = None
    rtt = 0.0

    def log_message(self, fmt, *args):
        pass

    def send_head(self):
        if self.rtt:
            time.sleep(self.rtt)
        return super().send_head()

    def copyfile(self, source, outputfile):
        while True:
            buf = source.read(64 * 1024)
            if not buf:
                break
            self.link.take(len(buf))
            outputfile.write(buf)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--mbit", type=float, default=300.0)
    ap.add_argument("--rtt-ms", type=float, default=20.0)
    args = ap.parse_args()
    Handler.link = Link(args.mbit)
    Handler.rtt = args.rtt_ms / 1000.0
    Handler.extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".wasm": "application/wasm",
                              ".js": "text/javascript"}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), functools.partial(Handler, directory=args.folder))
    print("plain_serve: %s on http://127.0.0.1:%d (%.0f Mbit, %.0f ms)" % (args.folder, args.port, args.mbit, args.rtt_ms),
          flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

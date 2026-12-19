"""Download chosen pictures from a commons_search.py list into reference/images (git-ignored), 4 s apart, and log
title and licence in reference/images/list.tsv.   python3 tools/commons_get.py list.txt "part of title" ..."""
import os
import re
import sys
import time
import urllib.request

rows = [l.rstrip("\n").split(" | ") for l in open(sys.argv[1]) if l.startswith("File:")]
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "reference", "images")
with open(os.path.join(out, "list.tsv"), "a") as log:
    for want in sys.argv[2:]:
        r = next((r for r in rows if want in r[0]), None)
        if not r:
            print("not found", want)
            continue
        name = re.sub(r"[^A-Za-z0-9]+", "_", r[0][5:].rsplit(".", 1)[0])[:60].strip("_") + (".png" if r[3].endswith("png") else ".jpg")
        if not os.path.exists(os.path.join(out, name)):
            q = urllib.request.Request(r[3], headers={"User-Agent": "reference-search/1.0"})
            try:
                open(os.path.join(out, name), "wb").write(urllib.request.urlopen(q, timeout=90).read())
            except Exception as e:
                print(name, e)
                continue
            print(name, r[2], r[0], sep="\t", file=log)
            time.sleep(4)
        print(name)

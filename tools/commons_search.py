"""Find reference pictures on Wikimedia Commons, politely: one request every 20 s, stop on "too many requests".

    python3 tools/commons_search.py out.txt "query" "Category:Name" ...
"""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

with open(sys.argv[1], "w") as out:
    for n, what in enumerate(sys.argv[2:]):
        time.sleep(20 if n else 0)
        a = {"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "size|extmetadata|url", "iiurlwidth": 1600,
             "iiextmetadatafilter": "LicenseShortName"}
        if what.startswith("Category:"):
            a.update(generator="categorymembers", gcmtitle=what, gcmtype="file", gcmlimit=50)
        else:
            a.update(generator="search", gsrnamespace=6, gsrsearch=what, gsrlimit=20)
        r = urllib.request.Request("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(a),
                                   headers={"User-Agent": "reference-search/1.0"})
        print("##", what, file=out)
        try:
            pages = json.load(urllib.request.urlopen(r, timeout=60)).get("query", {}).get("pages", {})
        except urllib.error.HTTPError as e:
            print("stopped: HTTP %d, retry after %s" % (e.code, e.headers.get("Retry-After")), file=out)
            break
        for p in pages.values():
            for i in p.get("imageinfo", []):
                print("%s | %dx%d | %s | %s" % (p["title"], i["width"], i["height"], i.get("extmetadata", {}).get("LicenseShortName", {}).get("value"),
                                                i.get("thumburl", "").split("?")[0]), file=out)
        out.flush()

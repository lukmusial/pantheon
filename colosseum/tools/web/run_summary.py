"""What a web harness run of the Colosseum showed, from its console.log and result.json:

    python run_summary.py <run folder> [<run folder> ...]

Prints the boot times and bytes, the renderer tier, the frame numbers (the engine's frame log, and the page's
requestAnimationFrame rate from tools/web/page_fps.js), and the game's own lines: UE_RUN VISITOR (-ColosseumTrace:
place, walking or flying), the visitor's stand after a T switch, the invaders found, the invader tour's verdicts.
"""
import glob
import json
import os
import re
import sys


def load(folder):
    res = glob.glob(os.path.join(folder, "**", "result.json"), recursive=True)
    con = glob.glob(os.path.join(folder, "**", "console.log"), recursive=True)
    return (json.load(open(res[0])) if res else {}), (open(con[0], errors="replace").read().splitlines() if con else [])


def main():
    for folder in sys.argv[1:]:
        r, lines = load(folder)
        print("== %s" % folder)
        if r:
            m = r.get("markers_s", {})
            b = r.get("bytes", {})
            print("pass %s %s | tier %s | ready %s s | map_loaded %s s | bytes before ready %.0f MB, total %.0f MB, %s requests"
                  % (r.get("pass"), r.get("reasons"), (r.get("tier") or {}).get("ran"), m.get("ready"),
                     (m.get("boot") or {}).get("map_loaded"), (b.get("before_ready") or 0) / 1e6, (b.get("total") or 0) / 1e6,
                     b.get("requests")))
            f = r.get("frames_v1") or {}
            if f.get("p50_ms") or f.get("frame_ms"):
                print("frames: %s" % json.dumps({k: f[k] for k in f if not isinstance(f[k], (list, dict))})[:400])
            mem = r.get("memory") or {}
            if mem:
                print("memory: %s" % json.dumps(mem)[:300])
            print("webgpu errors %s, device lost %s" % ((r.get("counters") or {}).get("webgpu_errors"), (r.get("counters") or {}).get("device_lost")))
        fps = []
        for ln in lines:
            if "PAGEFPS" in ln:
                p = ln.split("PAGEFPS", 1)[1].split()
                fps.append((float(p[0]), float(p[1]), float(p[2])))
            elif re.search(r"UE_RUN VISITOR|visitor: stand|invaders: found|invaders: \d+ placed|invader tour: |HARNESS SHOT|INPUT|input step|shot=", ln):
                print("  " + ln.strip()[:220])
        if fps:
            print("page fps (t, fps, worst ms) every 5th: " + " ".join("%.0f:%.0f/%.0f" % x for x in fps[::5]))


if __name__ == "__main__":
    main()

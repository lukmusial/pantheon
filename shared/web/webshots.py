"""Screenshots of a web (Wasm) stage from a list of viewpoints, with the engine's browser harness.

    python webshots.py --stage <stage>/Wasm --out <dir> --views <views file> [--wait 6] [--query tier=deferred]
        [--headless] [--args "<more engine arguments>"] [--project <Name>] [--viewport 1600x900]

The views file is a project's shots list (one line a view: name, then the numbers the project's shots mode reads).
The page gets it before the engine starts: an init script writes it into the page's OPFS, where the engine's
Saved folder lives (OPFS root = /<Project>/Saved/, names in lower case), and the engine is started with
<shots switch>=/<Project>/Saved/Web/<file>. The project's
shots mode (the Pantheon's -PantheonShots=, which flies to each view, waits and writes Saved/Shots/<name>.png)
writes the screenshots into OPFS too, and the harness pulls them at the end into <out>/<load>/opfs/.
They are then copied flat into <out>/shots/. Development stages only (Shipping drops engine arguments).
Run it with the Playwright venv's Python (see env.sh: $WEB_VENV_PY).
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
UE_ROOT = os.environ.get("UE_ROOT") or subprocess.check_output(
    ["bash", "-c", '. "$1/../tools/ue_env.sh"; printf %s "$UE_ROOT"', "-", HERE], text=True)
WEBRUN = os.path.join(UE_ROOT, "Engine/Platforms/Wasm/Build/Tools/web/webrun.py")


def project_of(stage):
    for d in sorted(os.listdir(stage)):
        if os.path.isdir(os.path.join(stage, d, "Binaries", "Wasm")):
            return d
    sys.exit("webshots: no <Project>/Binaries/Wasm in %s; pass --project" % stage)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--views", required=True)
    ap.add_argument("--switch", default="-PantheonShots", help="the engine switch that takes the views file")
    ap.add_argument("--wait-switch", default="-PantheonShotWait", help="the switch for seconds per view ('' for none)")
    ap.add_argument("--wait", type=float, default=0.0, help="seconds per view (0: the views file's own)")
    ap.add_argument("--project", default="")
    ap.add_argument("--args", default="", help="more engine arguments")
    ap.add_argument("--query", action="append", default=[], help="page query, e.g. tier=deferred")
    ap.add_argument("--viewport", default="1600x900")
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--stop-on", default="PantheonShots: done|SHOTS DONE|shots: done",
                    help="end the run at the console line matching this regex (the shots mode's last line; the shared "
                         "Monuments visitor prints 'shots: done')")
    a = ap.parse_args()

    stage = os.path.abspath(a.stage)
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    project = a.project or project_of(stage)
    text = open(a.views, encoding="utf-8").read()
    views = [ln.split()[0] for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
    name = os.path.basename(a.views)

    # the init script: write the views file into OPFS before the page starts. The OPFS root is the engine's
    # /<Project>/Saved/ folder, with names in lower case (logs/<project>.log, web/framelog.csv)
    init = os.path.join(out, "webshots_init.js")
    with open(init, "w", encoding="utf-8") as f:
        f.write("""(async () => {
  try {
    const text = %s;
    let dir = await navigator.storage.getDirectory();
    for (const part of %s) { dir = await dir.getDirectoryHandle(part, {create: true}); }
    const file = await dir.getFileHandle(%s, {create: true});
    const w = await file.createWritable(); await w.write(text); await w.close();
    console.log('WEBSHOTS views written');
  } catch (e) { console.log('WEBSHOTS views not written: ' + e); }
})();
""" % (json.dumps(text), json.dumps(["web"]), json.dumps(name.lower())))
    # the old shots are cleared from Saved/Shots too (the folder the engine writes to)
    clear = os.path.join(out, "webshots_clear.js")
    with open(clear, "w", encoding="utf-8") as f:
        f.write("""(async () => {
  try {
    let dir = await navigator.storage.getDirectory();
    for (const part of %s) { dir = await dir.getDirectoryHandle(part, {create: true}); }
    for await (const [n] of dir.entries()) { await dir.removeEntry(n); }
  } catch (e) { console.log('WEBSHOTS old shots not cleared: ' + e); }
})();
""" % json.dumps(["shots"]))

    engine_args = "-log %s=/%s/Saved/Web/%s" % (a.switch, project, name)
    if a.wait and a.wait_switch:
        engine_args += " %s=%g" % (a.wait_switch, a.wait)
    if a.args:
        engine_args += " " + a.args
    fixtures = os.path.join(out, "webshots_fixtures.json")
    with open(fixtures, "w", encoding="utf-8") as f:
        json.dump({"fixtures": {"webshots": {
            "about": "fly through a views file with the project's shots mode; the engine quits after the last view",
            "args": engine_args, "stop_after_ready": a.timeout - 60, "stop_after": 0, "timeout": a.timeout,
            "page": ["--viewport", a.viewport], "expect": {"ready": True}, "frames": False, "net": "none"}}}, f, indent=1)
    cmd = [sys.executable, WEBRUN, "run", "--stage", stage, "--fixtures", fixtures, "--fixture", "webshots",
           "--out", out, "--init-script", clear, "--init-script", init,
           "--stop-on", a.stop_on]
    for q in a.query:
        cmd += ["--query", q]
    if a.headless:
        cmd.append("--headless")
    print(" ".join(cmd), flush=True)
    code = subprocess.call(cmd)
    dest = os.path.join(out, "shots")
    os.makedirs(dest, exist_ok=True)
    found = []
    for p in glob.glob(os.path.join(out, "**", "opfs", "**", "*.png"), recursive=True):
        shutil.copy2(p, os.path.join(dest, os.path.basename(p)))
        found.append(os.path.splitext(os.path.basename(p))[0])
    missing = [v for v in views if v not in found]
    print("webshots: %d of %d views in %s%s" % (len(views) - len(missing), len(views), dest,
                                               (", missing " + ", ".join(missing)) if missing else ""))
    return code if not missing else (code or 1)


if __name__ == "__main__":
    sys.exit(main())

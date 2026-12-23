"""The quick repack of the written summaries (`python3 -m mapbuilder.build --summaries`) must leave exactly what a whole
build leaves, and refuse when it can't. Works in a throwaway copy of the project; takes about two minutes, less with
spare processors.

    python3 tests/repack.py
"""
import concurrent.futures
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
FILES = ["map/data.json", "map/index.html", "map/checks.json", "map/checks.md", "map/battles.json"]


def copy(to):
    shutil.copytree(ROOT, to, ignore=shutil.ignore_patterns(".git", ".cache", ".claude", "node_modules", "__pycache__"))
    return to


def build(root, *args):
    r = subprocess.run([sys.executable, "-m", "mapbuilder.build", *args], cwd=root, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return r.stdout


def outputs(root):
    fs = [root / f for f in FILES] + sorted((root / "map/summaries").glob("*.json"))
    return {str(f.relative_to(root)): hashlib.sha256(f.read_bytes()).hexdigest() for f in fs}


def edit(root, change):
    f = root / "map/summaries.json"
    x = json.loads(f.read_text(encoding="utf-8"))
    change(x)
    f.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf-8")


def reworded(x):
    """An overview reworded, a summary gone (a warning), and a line for a place the event isn't at (another)."""
    fixed = {e["ti"] for e in json.loads((ROOT / "map/data.json").read_text(encoding="utf-8"))["events"] if e.get("un")}
    a, b, c = [ti for ti in x if ti not in fixed][5:8]  # none that change where an event counts
    x[a]["o"] = "Reworded for the test."
    del x[b]
    x[c].setdefault("t", {})["Nowhere at all"] = {"t": "Not here.", "p": False}


def main():
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        quick, whole = copy(pathlib.Path(tmp) / "quick"), copy(pathlib.Path(tmp) / "whole")
        for r in (quick, whole):
            edit(r, reworded)
        with concurrent.futures.ThreadPoolExecutor() as ex:
            a, b = ex.map(lambda x: build(*x), [(quick, "--summaries"), (whole,)])
        if "repacked" not in a:
            bad.append("a reworded summary made a whole build")
        one, two = outputs(quick), outputs(whole)
        bad += [f"{f} differs from a whole build's" for f in sorted(one.keys() | two.keys()) if one.get(f) != two.get(f)]
        # a summary that takes an event off a place changes the map's data, so that must be a whole build
        data = json.loads((quick / "map/data.json").read_text(encoding="utf-8"))
        off = next(e for e in data["events"] if e.get("un"))["ti"]
        edit(quick, lambda x: x.pop(off))
        if "repacked" in build(quick, "--summaries"):
            bad.append(f"{off}: a change to where an event counts was only repacked")
        elif next(e for e in json.loads((quick / "map/data.json").read_text(encoding="utf-8"))["events"] if e["ti"] == off).get("un"):
            bad.append(f"{off}: the whole build that followed didn't pick up the change")
    print("\n".join(bad) or "the quick repack matches a whole build, and gives way to one when it must")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())

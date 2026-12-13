"""Carry a summary run's results over onto a newer main, so a run never loses what it paid for.

A workflow that writes summaries commits and pushes at the end. If main moved meanwhile (another run, or a
push), a rebase of the generated files can conflict. Instead:

    python3 -m mapbuilder.keep_outputs save DIR      # copy this run's outputs aside
    git fetch origin main && git reset --hard origin/main
    python3 -m mapbuilder.keep_outputs restore DIR   # merge them into main's copies
    python3 -m mapbuilder.build                      # and rebuild

Summary files are dictionaries. Only the entries this run added or changed (compared with main when it started) are
carried over, so an entry main has rewritten since keeps main's version unless this run wrote it too. The spending
record keeps main's runs and adds this run's new ones, with the total adjusted to match.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from .geometry import MAP_DIR

FILES = ["summaries.json", "place_summaries.json", "season_summaries.json", "town_summaries.json", "places.json",
         "fight_summaries.json", "early_battles.json", "review/verify.json", "review/log.json"]
COST = "summaries_cost.json"


def _base(f: str) -> str:
    return "base_" + f.replace("/", "__")


def save(d: Path):
    import subprocess
    d.mkdir(parents=True, exist_ok=True)
    for f in FILES + [COST]:
        if (MAP_DIR / f).exists():
            (d / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(MAP_DIR / f, d / f)
            # what main had when this run started, so only this run's own entries and spending are carried over
            base = subprocess.run(["git", "show", f"HEAD:map/{f}"], capture_output=True, text=True).stdout
            (d / _base(f)).write_text(base or "{}")


def restore(d: Path):
    dump = lambda p, x, indent=0: p.write_text(json.dumps(x, ensure_ascii=False, indent=indent, sort_keys=True) + "\n",
                                               encoding="utf-8")
    for f in FILES:
        if not (d / f).exists():
            continue
        ours = json.loads((d / f).read_text(encoding="utf-8"))
        theirs = json.loads((MAP_DIR / f).read_text(encoding="utf-8")) if (MAP_DIR / f).exists() else {}
        base = json.loads((d / _base(f)).read_text(encoding="utf-8") or "{}") if (d / _base(f)).exists() else {}
        if isinstance(ours, dict) and isinstance(theirs, dict):
            mine = {k: v for k, v in ours.items() if base.get(k) != v}  # what this run added or changed
            theirs.update(mine)
            (MAP_DIR / f).parent.mkdir(parents=True, exist_ok=True)
            dump(MAP_DIR / f, theirs, 1 if f.startswith("review/") else 0)
        else:
            shutil.copy(d / f, MAP_DIR / f)
    if (d / COST).exists():
        ours = json.loads((d / COST).read_text())
        base = json.loads((d / _base(COST)).read_text() or "{}")
        main = json.loads((MAP_DIR / COST).read_text())
        new = ours.get("runs", [])[len(base.get("runs", [])):]
        main["runs"] = main.get("runs", []) + new
        main["dollars"] = round(main["dollars"] + sum(r.get("dollars", 0) for r in new), 4)
        dump(MAP_DIR / COST, main)
        print(f"carried over {len(new)} run(s), ${sum(r.get('dollars', 0) for r in new):.2f}")


if __name__ == "__main__":
    {"save": save, "restore": restore}[sys.argv[1]](Path(sys.argv[2]))

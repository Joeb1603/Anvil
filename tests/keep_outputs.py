"""A summary run that has to retry its push keeps only what it wrote itself (GitHub issue #2).

    python3 tests/keep_outputs.py     # exits non-zero on a failure

It builds a throwaway git repository: main starts with two summaries; a run rewrites one; meanwhile main rewrites the
other. After the run saves its outputs, resets to the newer main and restores, both rewrites must survive, and the
spending record must hold both runs.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mapbuilder import keep_outputs  # noqa: E402


def main():
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        (repo / "map").mkdir(parents=True)
        git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=repo, check=True,
                                        capture_output=True)
        write = lambda f, x: (repo / "map" / f).write_text(json.dumps(x))
        git("init", "-q")
        write("summaries.json", {"A": {"o": "old A"}, "B": {"o": "old B"}})
        write("summaries_cost.json", {"dollars": 1.0, "runs": [{"dollars": 1.0}]})
        git("add", "-A"); git("commit", "-qm", "start")
        start = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
        # main moves on: another run rewrites B
        write("summaries.json", {"A": {"o": "old A"}, "B": {"o": "main's new B"}})
        write("summaries_cost.json", {"dollars": 1.5, "runs": [{"dollars": 1.0}, {"dollars": 0.5}]})
        git("add", "-A"); git("commit", "-qm", "main moves"); git("branch", "-f", "newmain")
        # this run started from the first commit and rewrote A
        git("checkout", "-q", start)
        write("summaries.json", {"A": {"o": "run's new A"}, "B": {"o": "old B"}})
        write("summaries_cost.json", {"dollars": 1.25, "runs": [{"dollars": 1.0}, {"dollars": 0.25}]})
        keep_outputs.MAP_DIR = repo / "map"
        old = os.getcwd()
        os.chdir(repo)
        try:
            keep_outputs.save(Path(tmp) / "keep")
            git("checkout", "-q", "-f", "newmain")
            keep_outputs.restore(Path(tmp) / "keep")
        finally:
            os.chdir(old)
        got = json.loads((repo / "map" / "summaries.json").read_text())
        cost = json.loads((repo / "map" / "summaries_cost.json").read_text())
    problems = []
    if got["A"]["o"] != "run's new A":
        problems.append(f"the run's own rewrite of A was lost: {got['A']}")
    if got["B"]["o"] != "main's new B":
        problems.append(f"main's newer B was overwritten by the run's stale copy: {got['B']}")
    if abs(cost["dollars"] - 1.75) > 1e-9 or len(cost["runs"]) != 3:
        problems.append(f"spending not merged: {cost}")
    print("\n".join(problems) or "ok: the run kept its own entries and main's newer ones")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

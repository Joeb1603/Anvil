"""The checking pass by season (mapbuilder/verify.py --newest): newest first, texts left unchecked included, none checked
twice, and no more than the dollars given. Nothing is sent and nothing is written.

    python3 tests/verify_newest.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mapbuilder import verify as V

TEXT = "A claim. " * 400
RECS = [{"id": "event:" + n, "type": "event", "text": n + TEXT, "page": n} for n in ("old", "undated", "new", "mid", "done")]
V.records = lambda: RECS
V.requests = lambda kinds: {r["id"]: {"user": TEXT, "system": "", "key": 1, "stored": 1} for r in RECS}
V.seasons_of = lambda: {"event:old": 1, "event:mid": 5, "event:new": 9, "event:done": 9}
seen = {r["id"]: {"hash": V.text_hash(r["text"]), "verdict": "unchecked"} for r in RECS}
seen["event:done"].update(verdict="ok", src="from other sources")  # its sources have changed since, but not its text
V.load = lambda path, default: seen

bad = []
got = [j["id"][6:] for j in V.jobs(["event"], newest=True)[0]]
if got != ["new", "mid", "old", "undated"]:
    bad.append(f"order: {got}")
if V.jobs(["event"])[0]:
    bad.append("a plain run (the daily one) picked texts left unchecked")
js = V.jobs(["event"], newest=True)[0]
one = V.estimate(js[:1], True)
kept = V.within(js, one * 2.5, True)
if [j["id"][6:] for j in kept] != ["new", "mid"] or V.estimate(kept, True) > one * 2.5:
    bad.append(f"limit: kept {[j['id'] for j in kept]}")
print("\n".join(bad) or "ok")
sys.exit(bool(bad))

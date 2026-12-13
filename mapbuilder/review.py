"""Records for the accuracy review: every AI-written text on the atlas, what it was written from, and where to check it.

    python3 -m mapbuilder.review sample --seed 28 --per-type 10 --out DIR
        # a reproducible random sample: DIR/sample.json (ids, seed) and DIR/inputs/<n>.txt (the exact text each was
        # written from), for reviewing by hand against the wiki
    python3 -m mapbuilder.review count     # how many records of each type there are
    python3 -m mapbuilder.review log --sample DIR --findings F.json [F2.json ...] --by "manual sample, seed 28"
        # add a review's findings to map/review/log.json
    python3 -m mapbuilder.review stats     # what the log says, by type: reviewed, verified, minor, major

A record is one text a reader sees: an event summary (overview, detail and its lines for each place), a fight account,
a town summary, a place overview, a place's key history, or a season recap. Each comes with the request its
summariser sent (so a review can tell a missing source from a slip in the writing) and the wiki pages it rests on.
The review log (map/review/log.json) records what was found; never check one summary against another.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from pathlib import Path

from scraper.common import DATA, read_json

from .geometry import MAP_DIR

TYPES = ("event", "fight", "town", "place_overview", "place_history", "recap")
LOG = MAP_DIR / "review" / "log.json"


def _load(name):
    p = MAP_DIR / name
    return json.loads(p.read_text()) if p.exists() else {}


def text_hash(text: str) -> str:
    return hashlib.sha1(text.encode()).hexdigest()[:16]


def records() -> list[dict]:
    """Every published AI text, as {id, type, text, page}: page is the wiki page it is mainly about, if any."""
    out = []
    ev = _load("summaries.json")
    for title, x in ev.items():
        lines = []
        for kind, label in (("n", "nation"), ("t", "territory"), ("r", "region")):
            for name, ln in sorted((x.get(kind) or {}).items()):
                lines.append(f"[{label} {name}] {ln.get('t', '')}")
        text = f"Overview: {x.get('o', '')}\nDetail: {x.get('d', '')}\n" + "\n".join(lines)
        out.append({"id": "event:" + title, "type": "event", "text": text, "page": title})
    for fid, x in _load("fight_summaries.json").items():
        text = "\n".join(f"{k}: {x.get(c, '')}" for c, k in (("t", "Title"), ("r", "Result"), ("o", "Overview"), ("w", "Who"),
                                                               ("y", "Why"), ("h", "How"), ("a", "Aftermath")) if x.get(c))
        out.append({"id": "fight:" + fid, "type": "fight", "text": text, "page": None})
    for tid, x in _load("town_summaries.json").items():
        out.append({"id": "town:" + tid, "type": "town", "text": x.get("s", ""), "page": tid.split("/")[0]})
    for pid, x in _load("place_summaries.json").items():
        page = pid.split(":", 1)[1].split("/")[0]
        if x.get("o"):
            out.append({"id": "place_overview:" + pid, "type": "place_overview", "text": x["o"], "page": page})
        if x.get("h"):
            out.append({"id": "place_history:" + pid, "type": "place_history", "text": x["h"], "page": page})
    for season, x in _load("season_summaries.json").items():
        text = f"Headline: {x.get('h', '')}\nPre-Anvil: {x.get('g', '')}\nAt Anvil: {x.get('w', '')}"
        out.append({"id": "recap:" + season, "type": "recap", "text": text, "page": None})
    for r in out:
        r["hash"] = text_hash(r["text"])
    return out


def requests(kinds=("event", "fight", "town", "place", "recap")) -> dict:
    """{record id: {user, system, key, stored}}: the request each record's summariser sends today (its current
    sources and instructions), the key those give, and the key the published record was written under. A record whose
    two keys differ was written from older sources."""
    out = {}

    def put(ids, job, m, key, stored):
        req = m.request(job)
        x = {"user": req["messages"][0]["content"], "system": "\n".join(s["text"] for s in req.get("system") or []),
             "key": key, "stored": stored}
        for i in ids:
            out[i] = x
    if "event" in kinds:
        from . import summarise as m
        done = _load("summaries.json")
        for j in m.jobs():
            put(["event:" + j["title"]], j, m, j["key"], (done.get(j["title"]) or {}).get("key"))
    if "fight" in kinds:
        from . import summarise_fights as m
        done = _load("fight_summaries.json")
        for j in m.jobs():
            put(["fight:" + j["id"]], j, m, j["key"], (done.get(j["id"]) or {}).get("key"))
    if "town" in kinds:
        from . import summarise_towns as m
        done = _load("town_summaries.json")
        for j in m.jobs():
            put(["town:" + j["id"]], j, m, j["key"], (done.get(j["id"]) or {}).get("key"))
    if "place" in kinds:
        from . import summarise_places as m
        done = _load("place_summaries.json")
        for j in m.jobs():
            put(["place_overview:" + j["id"], "place_history:" + j["id"]], j, m, j["okey"], (done.get(j["id"]) or {}).get("okey"))
    if "recap" in kinds:
        from . import summarise_seasons as m
        done = _load("season_summaries.json")
        for j in m.jobs():
            put(["recap:" + j["season"]], j, m, j["key"], (done.get(j["season"]) or {}).get("key"))
    return out


def inputs_of(rec: dict) -> str:
    """The exact user message the record's summariser sends today (its current sources)."""
    kind, key = rec["id"].split(":", 1)
    if kind == "event":
        from . import summarise as m
        job = next((j for j in m.jobs() if j["title"] == key), None)
        return m.request(job)["messages"][0]["content"] if job else ""
    if kind == "fight":
        from . import summarise_fights as m
        job = next((j for j in m.jobs() if j["id"] == key), None)
        return m.request(job)["messages"][0]["content"] if job else ""
    if kind == "town":
        from . import summarise_towns as m
        job = next((j for j in m.jobs() if j["id"] == key), None)
        return m.request(job)["messages"][0]["content"] if job else ""
    if kind in ("place_overview", "place_history"):
        from . import summarise_places as m
        job = next((j for j in m.jobs() if j["id"] == key), None)
        return m.request(job)["messages"][0]["content"] if job else ""
    if kind == "recap":
        from . import summarise_seasons as m
        job = next((j for j in m.jobs() if j["season"] == key), None)
        return m.request(job)["messages"][0]["content"] if job else ""
    return ""


def wiki_pages(rec: dict, pages: dict) -> list[str]:
    """Wiki files (paths under wiki/) a reviewer should start from."""
    out = []
    if rec.get("page") and rec["page"] in pages:
        out.append(pages[rec["page"]]["path"])
    kind, key = rec["id"].split(":", 1)
    by_src = {v.get("source"): t for t, v in pages.items()}
    if kind == "fight":
        season = key.split("|")[1]
        b = _load("battles.json").get(season) or {}
        for u in (b.get("before"), b.get("after")):
            if u and by_src.get(u) in pages:
                out.append(pages[by_src[u]]["path"])
    if kind == "recap":
        data = _load("data.json")
        i = data["seasons"].index(key) if key in data.get("seasons", []) else -1
        for e in data.get("events", []):
            if e["s"] == i and e["ti"] in pages:
                out.append(pages[e["ti"]]["path"])
    return out


def sample(seed: int, per_type: int, exclude: set[str]) -> list[dict]:
    rng = random.Random(seed)
    recs = [r for r in records() if r["id"] not in exclude and r["text"].strip()]
    pick = []
    for t in TYPES:
        pool = sorted((r for r in recs if r["type"] == t), key=lambda r: r["id"])
        pick += rng.sample(pool, min(per_type, len(pool)))
    return pick


# the records issues #16–27 found wrong (#15 is a missing campaign, so has no record)
FLAGGED = ["fight:c|377YE Spring|Skarsind", "place_history:r:Hahnmark/Bruckland", "town:Upwold/Stock March/the Mummers",
           "town:The Barrens/The Bleaks/Last Battle Wayhouse", "place_history:r:Spiral/Cinion", "recap:382YE Winter",
           "recap:383YE Spring", "recap:385YE Winter", "recap:386YE Winter", "recap:388YE Spring",
           "place_history:t:The Barrens", "recap:387YE Winter"]


def add_to_log(sample_dir: Path, finding_files: list[Path], by: str) -> int:
    """Merge reviewers' findings into the log: {id: [review, ...]}, each review {date, commit, hash (of the text
    reviewed), by, status, findings, sources}. A record's latest review applies only while its text still has that hash."""
    import datetime
    import subprocess
    sample = {r["id"]: r for r in json.loads((sample_dir / "sample.json").read_text())["records"]}
    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    n = 0
    for f in finding_files:
        d = json.loads(f.read_text())
        for r in (d["records"] if isinstance(d, dict) else d):
            s = sample.get(r["id"])
            if not s:
                continue
            entry = {"date": datetime.date.today().isoformat(), "commit": commit, "hash": s.get("hash") or text_hash(s["text"]),
                     "by": by, "status": r["status"], "findings": r.get("findings", []),
                     "sources": r.get("sources_checked", [])}
            if r.get("issue"):
                entry["issue"] = r["issue"]
            log.setdefault(r["id"], [])
            log[r["id"]] = [x for x in log[r["id"]] if not (x["by"] == by and x["hash"] == entry["hash"])] + [entry]
            n += 1
    save_log(log)
    return n


def save_log(log: dict):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text(json.dumps(log, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def stats(by: str | None = None) -> dict:
    """{type: {reviewed, verified, minor, major}} over the latest review of each logged record (or only reviews `by`)."""
    import collections
    log = json.loads(LOG.read_text()) if LOG.exists() else {}
    out = collections.defaultdict(collections.Counter)
    for rid, reviews in log.items():
        reviews = [x for x in reviews if by is None or x["by"] == by]
        if not reviews:
            continue
        x = reviews[-1]
        kind = rid.split(":", 1)[0]
        out[kind]["reviewed"] += 1
        sev = {f.get("severity") for f in x["findings"]}
        out[kind]["major" if "major" in sev else "minor" if x["findings"] else "verified"] += 1
    return {k: dict(v) for k, v in sorted(out.items())}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["sample", "count", "flagged", "log", "stats"])
    ap.add_argument("--seed", type=int, default=28)
    ap.add_argument("--per-type", type=int, default=10)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--sample", type=Path, help="log: the sample directory the findings are for")
    ap.add_argument("--findings", type=Path, nargs="*", default=[])
    ap.add_argument("--by", default="")
    a = ap.parse_args(argv)
    if a.cmd == "log":
        print(f"logged {add_to_log(a.sample, a.findings, a.by)} reviews -> {LOG}")
        return 0
    if a.cmd == "stats":
        for k, v in stats(a.by or None).items():
            print(f"{k:15} {v}")
        return 0
    if a.cmd == "count":
        import collections
        print(dict(collections.Counter(r["type"] for r in records())))
        return 0
    pages = read_json(DATA / "pages.json")
    if a.cmd == "flagged":
        byid = {r["id"]: r for r in records()}
        pick = [byid[i] for i in FLAGGED if i in byid]
    else:
        pick = sample(a.seed, a.per_type, set(FLAGGED))
    (a.out / "inputs").mkdir(parents=True, exist_ok=True)
    rows = []
    for n, r in enumerate(pick, 1):
        (a.out / "inputs" / f"{n:03d}.txt").write_text(inputs_of(r), encoding="utf-8")
        rows.append({"n": n, **r, "wiki": wiki_pages(r, pages)})
    (a.out / "sample.json").write_text(json.dumps({"seed": a.seed, "per_type": a.per_type, "cmd": a.cmd, "records": rows},
                                                  ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rows)} records -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The AI checking pass: each published summary read against the material it was written from.

    python3 -m mapbuilder.verify --dry-run                       # what would be checked, and the estimated cost
    python3 -m mapbuilder.verify --types recap,town --batch --wait
    python3 -m mapbuilder.verify --ids map/review/samples/seed28.json --batch --wait   # a fixed list of records
    python3 -m mapbuilder.verify --sample 0.25 --types event --batch --wait          # a seeded share of one type
    python3 -m mapbuilder.verify --scope event:newest:6 --batch --wait   # events, newest season first, up to about $6

For each record (see mapbuilder/review.py: an event summary, fight account, town, place overview or key history, or
season recap) the model gets the text a reader sees and the request its summariser sends today (the record's sources),
and lists every claim that isn't fully supported: overstated, unsupported, contradicted (including by a later item in
the material) or misspelt, with the material's own words. Results go to map/review/verify.json, keyed by record id, as
{hash: of the text checked, src: of the sources, date, verdict: ok / minor / major, problems: [...]}, and into the review
log (map/review/log.json, "by": "AI check"). A plain run (the daily and monthly ones) checks a text once: again only
when it's rewritten, not when only its sources or its summariser's instructions change, which would queue hundreds at
once. Texts no pass has checked can be marked "unchecked" (--mark-unchecked), and plain runs then leave them alone
until they're rewritten; do this after rewriting many at once, or the daily run works through them at full price.
A sampled pass (--sample, with 1 for all, or --ids) still picks both. A pass by season (--newest) picks the texts left
unchecked but never one already checked, so running it again carries on from where the last one stopped.

Records written from older sources (their summariser would now send something different) aren't checked: they're
rewritten first. Every problem it finds is read against the wiki before anything is fixed (a rewrite with better
sources, or a pinned correction in map/summary_corrections.json); never fix one summary from another.
Spending is shared with the summaries (map/summaries_cost.json, capped by summarise.BUDGET).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import random
import sys
import time

from .geometry import MAP_DIR
from .review import LOG, records, requests, save_log, text_hash
from .summarise import BATCH_DISCOUNT, BUDGET, COST, MODEL, PRICE, cost_of, load, save, used

OUT = MAP_DIR / "review" / "verify.json"
PENDING = MAP_DIR / "review" / "verify_batch.json"
EFFORT = os.environ.get("VERIFY_EFFORT", "medium")
VERSION = 1
KINDS = {"event": "event", "fight": "fight", "town": "town", "place_overview": "place", "place_history": "place",
         "recap": "recap"}
WHAT = {"event": "a summary of one wiki page (an overview, a fuller detail, and a line for each nation, territory and region)",
        "fight": "the account of one battle, skirmish or campaign",
        "town": "the entry for one town or landmark",
        "place_overview": "the overview of a nation, territory or region (what it is, not its history)",
        "place_history": "the key history of a nation, territory or region",
        "recap": "the recap of one season (a headline, what happened before the event, and at it)"}

SYSTEM = """You check short texts written for an interactive map of the Empire LARP setting against the material they were written from. Be a strict fact-checker, not an editor: style, length and what was left out for brevity don't matter.

You are given the text a reader sees, and the request it was written from (the material, and the instructions the writer followed). Read every factual claim in the text (names, dates and seasons, places, who did what, who holds what, outcomes, numbers, scope, tense, what is current) and report each one that is not fully supported by the material:
- overstated: claims more than the material says: a whole territory for some regions, all for "much of", certain for possible, done for proposed or offered, fought for not fought, driven out for withdrew;
- unsupported: the material doesn't say it (an invented name, number, detail or link between events);
- contradicted: the material says otherwise, including a later item in it that changes what the text calls current (a place since ceded, rebuilt or lost; a camp since cleared);
- misspelt: a name spelled differently from the material ("the Pipe" for "the Piper");
- misleading_omission: only where leaving something out makes the text wrong (it calls something current that the material says has ended, or a result it leaves out reverses what the text says).
For each, quote the material's own words that show it (or say it is absent), say what the text should say, and rate it: major (a reader would come away with a wrong fact that matters: wrong side, wrong outcome, wrong place or season, something current that isn't) or minor (a slip of scope, certainty or wording that doesn't change the story).
If everything is supported, return no problems. Use only the material given; don't use outside knowledge of the setting."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["claims_checked", "problems"],
          "properties": {"claims_checked": {"type": "integer"},
                         "problems": {"type": "array", "items": {
                             "type": "object", "additionalProperties": False,
                             "required": ["claim", "kind", "severity", "material", "should_say"],
                             "properties": {"claim": {"type": "string"},
                                            "kind": {"type": "string", "enum": ["overstated", "unsupported", "contradicted",
                                                                                "misspelt", "misleading_omission"]},
                                            "severity": {"type": "string", "enum": ["major", "minor"]},
                                            "material": {"type": "string"},
                                            "should_say": {"type": "string"}}}}}}


def src_hash(req: dict) -> str:
    return hashlib.sha1(json.dumps([req["user"], req["system"], VERSION]).encode()).hexdigest()[:16]


def seasons_of() -> dict:
    """The season (its place on the timeline) of each event record."""
    return {"event:" + e["ti"]: e["s"] for e in load(MAP_DIR / "data.json", {}).get("events", [])}


def within(js: list[dict], dollars: float, batch: bool) -> list[dict]:
    """The first of the jobs that together are estimated to cost no more than this."""
    out, total = [], 0.0
    for j in js:
        total += estimate([j], batch)
        if total > dollars:
            break
        out.append(j)
    return out


def jobs(types: list[str], ids: list[str] | None = None, share: float = 0.0, seed: int = 28,
         newest: bool = False) -> tuple[list, dict]:
    """(records to check, how many were skipped and why)."""
    done = load(OUT, {})
    recs = [r for r in records() if r["type"] in types and r["text"].strip()]
    if ids is not None:
        want = set(ids)
        recs = [r for r in recs if r["id"] in want]
    if share:
        recs = sorted(recs, key=lambda r: r["id"])
        random.Random(seed).shuffle(recs)
        recs = recs[: max(1, round(len(recs) * share))]
    reqs = requests({KINDS[t] for t in types})
    out, skipped = [], {"old sources": 0, "no request": 0, "already checked": 0, "left unchecked": 0}
    for r in recs:
        q = reqs.get(r["id"])
        if not q:
            skipped["no request"] += 1
            continue
        if q["key"] != q["stored"] and ids is None:
            skipped["old sources"] += 1  # rewritten first; a fixed list (the sample) is checked as it stands
            continue
        h, s = text_hash(r["text"]), src_hash(q)
        prev = done.get(r["id"]) or {}
        if prev.get("hash") == h:
            if prev.get("verdict") == "unchecked" and ids is None and not share and not newest:
                skipped["left unchecked"] += 1  # see --mark-unchecked
                continue
            if prev.get("verdict") != "unchecked" and (prev.get("src") == s or (ids is None and not share)):
                skipped["already checked"] += 1
                continue
        out.append({"id": r["id"], "type": r["type"], "text": r["text"], "req": q, "hash": h, "src": s})
    if newest:
        when = seasons_of()
        out.sort(key=lambda j: (-when.get(j["id"], -1), j["id"]))  # records with no season last
    return out, skipped


def request(job: dict) -> dict:
    user = (f"The text ({WHAT[job['type']]}):\n<text>\n{job['text']}\n</text>\n\n"
            f"The request it was written from:\n<writer_instructions>\n{job['req']['system']}\n</writer_instructions>\n"
            f"<material>\n{job['req']['user']}\n</material>")
    return {"model": MODEL, "max_tokens": 16000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum((len(j["text"]) + len(j["req"]["user"]) + len(j["req"]["system"])) / 3.6 + 700 for j in js)
    think = {"low": 400, "medium": 1200, "high": 2500}.get(EFFORT, 1200)
    tout = len(js) * (think + 250)
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, log: dict, job: dict, text: str) -> bool:
    try:
        r = json.loads(text)
        problems = [p for p in r["problems"] if isinstance(p, dict)]
    except (ValueError, KeyError, TypeError):
        return False
    sev = {p.get("severity") for p in problems}
    verdict = "major" if "major" in sev else "minor" if problems else "ok"
    today = datetime.date.today().isoformat()
    out[job["id"]] = {"hash": job["hash"], "src": job["src"], "date": today, "verdict": verdict,
                      "claims": r.get("claims_checked"), "problems": problems}
    status = {"ok": "verified", "minor": "minor_only", "major": "correction_needed"}[verdict]
    entry = {"date": today, "commit": "", "hash": job["hash"], "by": "AI check", "status": status,
             "findings": [{"claim": p["claim"], "problem": p["kind"], "severity": p["severity"], "wiki_says": p["material"],
                           "fix": p["should_say"], "cause": "unchecked"} for p in problems], "sources": ["(its request)"]}
    log[job["id"]] = [x for x in log.get(job["id"], []) if not (x["by"] == "AI check" and x["hash"] == job["hash"])] + [entry]
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--types", default="recap,fight,place_history,place_overview,town,event")
    ap.add_argument("--ids", help="a JSON file: a list of record ids, or a sample.json from mapbuilder.review")
    ap.add_argument("--sample", type=float, default=0.0, help="a seeded share of the records, e.g. 0.25")
    ap.add_argument("--seed", type=int, default=28)
    ap.add_argument("--newest", action="store_true", help="newest season first, texts left unchecked included (events)")
    ap.add_argument("--dollars", type=float, default=0.0, help="check only as many as are estimated to cost this much")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--mark-unchecked", action="store_true",
                    help="record every text not checked as it now stands (never, or rewritten since) as deliberately left "
                         "unchecked, so the daily run only checks texts written or rewritten from now on (a sampled pass "
                         "can still pick them)")
    ap.add_argument("--scope", default="", help="for the workflow: 'sample' (the reviewed sample), or types with an "
                    "optional share, e.g. 'recap,fight' or 'event:0.25', or the newest up to a cost: 'event:newest:6'")
    a = ap.parse_args(argv)
    if a.scope == "sample":
        a.ids = str(MAP_DIR / "review" / "samples" / "seed28.json")
    elif a.scope:
        kinds, _, share = a.scope.partition(":")
        a.types = kinds
        if share.startswith("newest"):
            a.newest, a.dollars = True, float(share.partition(":")[2] or 0)
        else:
            a.sample = float(share or 0)

    spent = load(COST, {"dollars": 0.0, "runs": []})
    done = load(OUT, {})
    log = load(LOG, {})
    if a.mark_unchecked:
        n = 0
        for r in records():
            h, prev = text_hash(r["text"]), done.get(r["id"]) or {}
            if r["text"].strip() and prev.get("hash") != h:
                done[r["id"]] = {"hash": h, "verdict": "unchecked", "date": datetime.date.today().isoformat()}
                n += 1  # (an earlier check of its older text stays in the review log)
        save(OUT, done)
        print(f"{n} records marked as left unchecked")
        return 0

    if a.collect or (a.batch and PENDING.exists()):
        return collect(a, spent, done, log)

    ids = None
    if a.ids:
        x = json.loads(open(a.ids).read())
        if isinstance(x, list):
            ids = list(x)
        elif "records" in x:  # a sample.json from mapbuilder.review
            ids = [r["id"] for r in x["records"]]
        else:  # map/review/samples/*.json
            ids = x.get("random", []) + x.get("flagged", [])
    types = [t for t in a.types.split(",") if t in WHAT]
    todo, skipped = jobs(types, ids, a.sample, a.seed, a.newest)
    if a.limit:
        todo = todo[: a.limit]
    if a.dollars:
        todo = within(todo, a.dollars, a.batch)
    est = estimate(todo, a.batch)
    by = {}
    for j in todo:
        by[j["type"]] = by.get(j["type"], 0) + 1
    print(f"{len(todo)} records to check {by} | skipped {skipped} | estimated ${est:.2f} | "
          f"${used(spent):.2f} of the ${BUDGET:.0f} allowance spent")
    if a.dry_run or not todo:
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("No ANTHROPIC_API_KEY: nothing sent.")
        return 0
    if used(spent) + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}.")
        return 1

    import anthropic
    client = anthropic.Anthropic()
    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"v{i}", params=MessageCreateParamsNonStreaming(**request(j))) for i, j in enumerate(todo)]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "jobs": [{"cid": f"v{i}", "id": j["id"], "hash": j["hash"], "src": j["src"]}
                                            for i, j in enumerate(todo)]})
        print(f"submitted batch {b.id} with {len(reqs)} records")
        return collect(a, spent, done, log) if a.wait else 0

    run_cost, ok = 0.0, 0
    for j in todo:
        if used(spent) + run_cost > BUDGET:
            print("Budget reached; stopping.")
            break
        try:
            with client.messages.stream(**request(j)) as s:
                msg = s.get_final_message()
        except anthropic.APIStatusError as exc:
            print(f"failed: {j['id']}: {exc.status_code}")
            continue
        run_cost += cost_of(msg.usage, False)
        text = next((c.text for c in msg.content if c.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, log, j, text):
            ok += 1
            print(f"{done[j['id']]['verdict']:5}  {j['id']}")
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "what": "verify", "checked": ok, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent); save_log(log)
    print(f"checked {ok} records | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


def collect(a, spent, done, log):
    import anthropic
    client = anthropic.Anthropic()
    pend = load(PENDING, None)
    if not pend:
        print("No batch pending.")
        return 0
    while True:
        b = client.messages.batches.retrieve(pend["id"])
        if b.processing_status == "ended" or not a.wait:
            break
        print(f"batch {b.processing_status}: {b.request_counts.processing} processing")
        sys.stdout.flush()
        time.sleep(90)
    if b.processing_status != "ended":
        print(f"Batch {pend['id']} still {b.processing_status}.")
        return 0
    byid = {j["cid"]: j for j in pend["jobs"]}
    recs = {r["id"]: r for r in records()}
    ok = bad = 0
    run_cost = 0.0
    for res in client.messages.batches.results(pend["id"]):
        meta = byid.get(res.custom_id)
        if res.result.type == "succeeded" and meta:
            msg = res.result.message
            run_cost += cost_of(msg.usage, True)
            text = next((c.text for c in msg.content if c.type == "text"), "")
            rec = recs.get(meta["id"]) or {}
            job = {"id": meta["id"], "hash": meta["hash"], "src": meta["src"], "type": rec.get("type")}
            if msg.stop_reason != "refusal" and store(done, log, job, text):
                ok += 1
                continue
        bad += 1
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"batch": pend["id"], "what": "verify", "checked": ok, "failed": bad, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent); save_log(log); PENDING.unlink()
    import collections
    print(f"checked {ok} records, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f} | "
          f"verdicts {dict(collections.Counter(done[j['id']]['verdict'] for j in pend['jobs'] if j['id'] in done))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""A written account of every battle, skirmish and campaign: who fought, why, how it went and what it changed.

    python3 -m mapbuilder.summarise_fights --dry-run          # what would be sent, and the estimated cost
    python3 -m mapbuilder.summarise_fights --limit 10         # ten, direct calls (a sample of each kind)
    python3 -m mapbuilder.summarise_fights --batch --wait     # everything outstanding, as one batch (half price)

The fights and the wiki text each is written from come from mapbuilder/fights.py. A fight is written again whenever
that text changes: when its result is reported, when later pages say what came of it, or when its pages are edited.
Results go to map/fight_summaries.json, keyed by fight id, as
{t: title, o: overview, w: who fought, y: why, h: how it went, a: aftermath, r: result, key}.
The page fetches that file the first time a fight is opened. Spending is shared with the other summaries
(map/summaries_cost.json, capped by summarise.BUDGET).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

from .fights import build
from .geometry import MAP_DIR
from .sources import armies_block, corrections_block
from .summarise import BATCH_DISCOUNT, BUDGET, COST, EFFORT, MODEL, PRICE, cost_of, load, save, used

PROMPT_VERSION = 2
OUT = MAP_DIR / "fight_summaries.json"
PENDING = MAP_DIR / "fight_summaries_batch.json"
# skirmishes are small and many: a lighter effort keeps them cheap
EFFORT_FOR = {"b": EFFORT, "c": EFFORT, "k": os.environ.get("SKIRMISH_EFFORT", "medium")}
RESULTS = ["Imperial victory", "Partial success", "Imperial defeat", "Inconclusive", "Not taken", "Not reported yet",
           "No result recorded", "Under way", "No fighting reported"]
KIND = {"b": "battle", "k": "skirmish", "c": "campaign"}

SYSTEM = """You write the account of one military action for an interactive map of the Empire LARP setting. A reader has clicked it in a list of the season's fighting and wants to know, quickly and accurately: who is fighting, why, how it went (or is going), and what it changed.

There are three kinds:
- a battle: fought in person by Imperial heroes at a summit, through the Sentinel Gate, usually one of several "battle opportunities" the Military Council chooses between;
- a skirmish: a minor conjunction of the Sentinel Gate at a summit, a few dozen heroes on a smaller mission;
- a campaign: the Imperial armies' fighting in one territory between two summits, as the Winds of War report it.

You are given the action's listing (where, against whom, its objective, and any reported outcome) and wiki text in three parts: setup (what was on offer and why; for a campaign, the armies sent and the background), result (what was reported), and later (what pages from the following seasons say about it). Later text may cover wider events; use only what bears on this action.

Write:
- title: a short name of 2 to 7 words. For a battle or skirmish use its own name if the text gives one (a section heading such as "A Vile Het", without "(Battle)"), else a descriptive name. For a campaign, name the fighting (e.g. "The liberation of Dawnguard", "Jotun pressure on Kahraman").
- overview: one or two sentences, at most about 45 words: what this was and, if known, how it ended.
- who: one to three sentences: who fought on each side. The Imperial nations, armies, generals, champions or heroes named; the enemy (nation, army, leader); any allies, mercenaries or third parties. Only those the text names.
- why: one to three sentences: what was at stake and why the fight happened (the objective, the threat, the wider campaign).
- how: two to four sentences on how it went (for a battle or skirmish with no outcome, one sentence). For a battle or skirmish, the reported outcome and anything later pages add about the fighting. For a campaign, how the armies fared, territory won or lost, and casualties if given: its result part is the season's Winds of War report of the fighting itself, so tell how it went from that, and use "Under way" or "Not reported yet" only when the result part is empty. If the result is not reported yet, say so plainly in one sentence and never guess.
- aftermath: one to three sentences on what it changed afterwards: territory, towns or people saved or lost, consequences later pages mention. Empty if nothing is known yet.
- result: one of the listed values. "Not taken" when the Military Council chose another opportunity; "Not reported yet" when the outcome is "not reported yet" (the next season's report isn't out); "No result recorded" when the outcome is "not reported" (the report is out but says nothing of it), or says the result is unknown or wasn't made public, and later text doesn't say how it went; "Under way" for a campaign whose armies are in the field with no report yet; "No fighting reported" for a campaign whose season's Winds of War are out but report no fighting there (the armies held or moved through unopposed, as far as anyone reported).

Rules:
- Use only the text given. Never invent names, numbers, outcomes or consequences. Where the text is thin, write less rather than padding.
- Write for a reader of the setting, never about your sources: no "the text", "the pages", "the sources", "is not given", "is not named" or "the available information". If something is unknown, leave it out (an empty aftermath is fine), or, for a result, say plainly that it has not been reported yet.
- If the heroes did not take this opportunity, say so, and keep how and aftermath short.
- A battle or skirmish is an opportunity on offer until a result shows it was fought: the Military Council may have chosen another. With no outcome, write who and why as what was offered ("Heroes taking this would face…", "The Grendel force guarding…"), never as if the heroes went or fought ("faced", "fought", "drove back"), unless later text says they did. Leave the aftermath empty unless later text tells what came of it.
- Plain, neutral British English, in the setting's own terms. No headings, lists or markdown. Leave out game mechanics and out-of-character notes."""

SCHEMA = {"type": "object", "additionalProperties": False,
          "required": ["title", "overview", "who", "why", "how", "aftermath", "result"],
          "properties": {"title": {"type": "string"}, "overview": {"type": "string"}, "who": {"type": "string"},
                         "why": {"type": "string"}, "how": {"type": "string"}, "aftermath": {"type": "string"},
                         "result": {"type": "string", "enum": RESULTS}}}


# a battle or skirmish with no listed outcome was written as if fought before this rule existed (version 3)
UNREPORTED_VERSION = 3


def result_due(season: str) -> bool:
    """Whether a battle's or skirmish's result is out by now: a later event's battles are listed (some seasons' pages
    don't link the next season's, so the link alone can't say)."""
    order = load(MAP_DIR / "data.json", {}).get("seasons", [])
    events = [order.index(s) for s in load(MAP_DIR / "battles.json", {}) if s in order]
    return season in order and bool(events) and order.index(season) < max(events)


def jobs() -> list[dict]:
    done = load(OUT, {})
    def suffix(f):
        prev = done.get(f["id"]) or {}
        if f["kind"] != "c":
            # a result long out, written as "Not reported yet", is written again once (and keeps the mark after)
            due = f"{f['key']}{PROMPT_VERSION}" + (f"u{UNREPORTED_VERSION}" if not f.get("out") else "")
            if prev.get("key") == due + "d" or (prev.get("r") == "Not reported yet" and result_due(f["season"])):
                return due[len(f"{f['key']}{PROMPT_VERSION}"):] + "d"
            return f"u{UNREPORTED_VERSION}" if not f.get("out") else ""
        # a campaign whose report is out, written as if it weren't, is written again once (and keeps the mark after)
        if prev.get("key") == f"{f['key']}{PROMPT_VERSION}r":
            return "r"
        return "r" if f.get("reported") and prev.get("r") in ("Not reported yet", "Under way") else ""
    out = []
    for f in build():
        f["fixed"] = corrections_block("fight:" + f["id"])
        if f["fixed"]:  # a checked fact for this fight: part of its key, so adding one writes it again
            f["key"] += hashlib.sha1(f["fixed"].encode()).hexdigest()[:6]
        out.append(dict(f, key=f"{f['key']}{PROMPT_VERSION}{suffix(f)}"))
    return out


def request(job: dict) -> dict:
    lst = [f"Kind: {KIND[job['kind']]}", f"Season: {job['season']}", f"Where: {job.get('where') or 'not given'}"]
    if job["kind"] == "c":
        if job.get("regions"):
            lst.append("Regions where the map records fighting: " + ", ".join(job["regions"]))
        lst.append("Reported in that season's Winds of War: " + ("yes" if job.get("reported") else "not yet"))
    else:
        if job.get("what"):
            lst.append(f"Objective: {job['what']}")
        if job.get("foe"):
            lst.append(f"Against: {job['foe']}")
        if job.get("who"):
            lst.append(f"Responsibility of: {job['who']}")
        lst.append("Outcome: " + (job.get("out") or ("not reported" if job.get("after") or result_due(job["season"]) else "not reported yet")))
    user = "\n".join(lst) + "\n\n" + "\n\n".join(
        f"<{k}>\n{job[k] or '(none)'}\n</{k}>" for k in ("setup", "result", "later"))
    user += armies_block(user) + job.get("fixed", "")
    return {"model": MODEL, "max_tokens": 16000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT_FOR[job["kind"]], "format": {"type": "json_schema", "schema": SCHEMA}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum(sum(len(j[k]) for k in ("setup", "result", "later")) / 3.6 + 1100 for j in js)
    think = {"low": 400, "medium": 1200, "high": 2500, "xhigh": 4000, "max": 6000}
    tout = sum(think.get(EFFORT_FOR[j["kind"]], 2500) + 350 for j in js)
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str) -> bool:
    try:
        r = json.loads(text)
        rec = {"t": r["title"].strip().rstrip("."), "o": r["overview"].strip(), "w": r["who"].strip(), "y": r["why"].strip(),
               "h": r["how"].strip(), "a": r["aftermath"].strip(), "r": r["result"] if r["result"] in RESULTS else ""}
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    if not rec["o"]:
        return False
    rec["key"] = job["key"]
    out[job["id"]] = rec
    return True


def sample(todo: list[dict], n: int) -> list[dict]:
    """A few of each kind, latest first, so a small run shows what every kind looks like."""
    by = {k: [j for j in reversed(todo) if j["kind"] == k] for k in "bkc"}
    pick, i = [], 0
    while len(pick) < min(n, len(todo)):
        k = "bkc"[i % 3]; i += 1
        if by[k]:
            pick.append(by[k].pop(0))
    return pick


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", default="", help="kinds to do: any of b (battles), k (skirmishes), c (campaigns)")
    a = ap.parse_args(argv)

    done = load(OUT, {})
    spent = load(COST, {"dollars": 0.0, "runs": []})
    every = jobs()
    live = {j["id"] for j in every}
    for k in [k for k in done if k not in live]:  # a fight that is no longer listed
        del done[k]
    todo = [j for j in every if done.get(j["id"], {}).get("key") != j["key"] and (not a.only or j["kind"] in a.only)]
    if a.limit:
        todo = sample(todo, a.limit)
    est = estimate(todo, a.batch)
    kinds = {k: sum(1 for j in todo if j["kind"] == k) for k in "bkc"}
    print(f"{len(todo)} fights to write ({kinds['b']} battles, {kinds['k']} skirmishes, {kinds['c']} campaigns) | "
          f"estimated ${est:.2f} | ${used(spent):.2f} of the ${BUDGET:.0f} allowance spent")
    if a.dry_run:
        return 0
    if not todo and not a.collect and not (a.batch and PENDING.exists()):
        save(OUT, done)
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("No ANTHROPIC_API_KEY: nothing sent.")
        return 0

    import anthropic
    client = anthropic.Anthropic()

    if a.collect or (a.batch and PENDING.exists()):
        pend = load(PENDING, None)
        if not pend:
            print("No batch pending."); return 0
        while True:
            b = client.messages.batches.retrieve(pend["id"])
            if b.processing_status == "ended" or not a.wait:
                break
            print(f"batch {b.processing_status}: {b.request_counts.processing} processing"); sys.stdout.flush()
            time.sleep(60)
        if b.processing_status != "ended":
            print(f"Batch {pend['id']} still {b.processing_status}."); return 0
        byid = {j["id"]: j for j in every}
        cids = {x["cid"]: x for x in pend["jobs"]}
        ok = bad = 0; run_cost = 0.0
        for res in client.messages.batches.results(pend["id"]):
            meta = cids.get(res.custom_id) or {}
            job = byid.get(meta.get("id", ""))
            if res.result.type == "succeeded":
                msg = res.result.message
                run_cost += cost_of(msg.usage, True)
                text = next((c.text for c in msg.content if c.type == "text"), "")
                # filed under the key it was written from, so a fight that changed meanwhile is written again
                if job and msg.stop_reason != "refusal" and store(done, dict(job, key=meta["key"]), text):
                    ok += 1; continue
            bad += 1
        spent["dollars"] = round(spent["dollars"] + run_cost, 4)
        spent["runs"].append({"batch": pend["id"], "what": "fights", "fights": ok, "failed": bad, "dollars": round(run_cost, 4)})
        save(OUT, done); save(COST, spent); PENDING.unlink()
        print(f"collected {ok} fight summaries, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f}")
        return 0

    if used(spent) + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}."); return 1

    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"f{n}", params=MessageCreateParamsNonStreaming(**request(j))) for n, j in enumerate(todo)]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "jobs": [{"cid": f"f{n}", "id": j["id"], "key": j["key"]} for n, j in enumerate(todo)]})
        print(f"submitted batch {b.id} with {len(reqs)} fights")
        return main(["--collect", "--wait"]) if a.wait else 0

    run_cost, ok = 0.0, 0
    for j in todo:
        if used(spent) + run_cost > BUDGET:
            print("Budget reached; stopping."); break
        try:
            with client.messages.stream(**request(j)) as s:
                msg = s.get_final_message()
        except anthropic.APIStatusError as exc:
            print(f"failed: {j['id']}: {exc.status_code}"); continue
        c = cost_of(msg.usage, False); run_cost += c
        text = next((x.text for x in msg.content if x.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, j, text):
            ok += 1; print(f"ok ${c:.3f}  {j['id']}: {done[j['id']]['t']} ({done[j['id']]['r']})"); sys.stdout.flush()
        if ok and ok % 10 == 0:
            save(OUT, done)
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "what": "fights", "fights": ok, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent)
    print(f"wrote {ok} fights | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""The battles before 384YE, found in the prose: the wiki only lists battle opportunities in tables from 384YE.

    python3 -m mapbuilder.early_battles --dry-run          # what would be sent, and the estimated cost
    python3 -m mapbuilder.early_battles --limit 2          # a couple of seasons, direct calls
    python3 -m mapbuilder.early_battles --batch --wait     # every season outstanding, as one batch (half price)

For each season before 384YE, Claude reads that season's Winds of War (published before the event, offering the
battles and major conjunctions at it) and the next season's (which report how they went), plus any section of the
next season's Winds of Fortune about battles or conjunctions, and lists the battles Imperial heroes fought at the
event itself, and any named large conjunctions (skirmishes), with where, against whom, why, how they went, and the
headings that describe them. Results go to map/early_battles.json, keyed by season, in the shape of
map/battles.json (which mapbuilder/battles.py merges them into, marked "ai"). A season is only read again when one
of its pages changes. Spending is shared with the other summaries (summarise.BUDGET).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time

from .fights import Archive, anchor_of, clean, words
from .geometry import MAP_DIR
from .summarise import BATCH_DISCOUNT, BUDGET, COST, EFFORT, MODEL, PRICE, cost_of, load, save, used

PROMPT_VERSION = 1
OUT = MAP_DIR / "early_battles.json"
PENDING = MAP_DIR / "early_battles_batch.json"
FIRST_TABLES = "384YE Spring"   # from here the wiki's own tables list them (mapbuilder/battles.py)
PAGE_CAP = 30000                # words per page

SYSTEM = """You find the battles of one event (a "summit") of the Empire LARP in the wiki's prose, for an interactive map of the setting.

At each summit, Imperial heroes fight one or more battles in person, usually by travelling through the Sentinel Gate during a "major conjunction" (also called a battle opportunity, or simply the battle of that event). Separately, the Imperial armies fight campaigns between summits; those are NOT battles for this list, unless the heroes took part in person at the summit. Smaller "conjunctions" open for a few dozen heroes: list those as skirmishes only when the pages name them individually.

You are given the season's Winds of War (published before the summit: they set out the battles on offer and why), the next season's Winds of War (which usually report how the summit's battles went and what followed), and any sections of the next season's Winds of Fortune about battles or conjunctions. Each page is given with its sections, each starting with its heading.

List every battle the heroes fought (or were offered) at THIS summit, and the named skirmishes. For each:
- name: the battle's name if the pages give one (e.g. "The Battle of the Iron Plains"), else a short descriptive name of a few words;
- territory: the territory it was fought in, exactly as the pages name it (e.g. "Mournwold", "The Barrens"); empty if unknown;
- location: a more precise place (a region or site) if given, else empty;
- foe: who the heroes fought (e.g. "Jotun", "Druj", "Grendel", "Thule", "the vallorn"); empty if unknown;
- objective: one plain sentence on what the heroes set out to do (or were offered to do);
- outcome: one or two sentences on how it went, from the next season's pages; "Not taken" if the Military Council chose another; empty if the pages do not say;
- described_in: the page titles and exact section headings (copied exactly, without the # marks) where it is set out before the summit;
- outcome_in: the page titles and exact section headings where its result is reported.

Use only what the pages say; never invent a battle or an outcome. If the pages describe no battle at this summit, return empty lists. British English."""

REF = {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["page", "heading"],
                                  "properties": {"page": {"type": "string"}, "heading": {"type": "string"}}}}
ITEM = {"type": "object", "additionalProperties": False,
        "required": ["name", "territory", "location", "foe", "objective", "outcome", "described_in", "outcome_in"],
        "properties": {"name": {"type": "string"}, "territory": {"type": "string"}, "location": {"type": "string"},
                       "foe": {"type": "string"}, "objective": {"type": "string"}, "outcome": {"type": "string"},
                       "described_in": REF, "outcome_in": REF}}
SCHEMA = {"type": "object", "additionalProperties": False, "required": ["battles", "skirmishes"],
          "properties": {"battles": {"type": "array", "items": ITEM}, "skirmishes": {"type": "array", "items": ITEM}}}


def with_headings(ar: Archive, p) -> str:
    """A page as text, keeping its # headings so the model can name them."""
    raw = re.sub(r"\A---\n.*?\n---\n", "", ar.raw(p["path"]), flags=re.S)
    return words(clean(raw), PAGE_CAP)


def jobs(ar: Archive | None = None) -> list[dict]:
    ar = ar or Archive()
    data = json.loads((MAP_DIR / "data.json").read_text(encoding="utf-8"))
    S = data["seasons"]
    stop = S.index(FIRST_TABLES) if FIRST_TABLES in S else len(S)
    by = {}
    for p in ar.pages.values():
        if p["class"] == "in-character" and p.get("event") in S:
            by.setdefault(p["event"], []).append(p)
    out = []
    for i in range(stop):
        s, nxt = S[i], S[i + 1] if i + 1 < len(S) else None
        before = [p for p in by.get(s, []) if p.get("topic") == "winds-of-war"]
        after = [p for p in by.get(nxt, []) if p.get("topic") == "winds-of-war"] if nxt else []
        if not before and not after:
            continue
        parts = [("before", p["title"], with_headings(ar, p)) for p in before]
        parts += [("after", p["title"], with_headings(ar, p)) for p in after]
        for p in by.get(nxt, []) if nxt else []:
            if p.get("topic") != "winds-of-fortune":
                continue
            for lv, hd, _, body in ar.sections(p["path"]):
                if lv >= 2 and re.search(r"battle|conjunction|sentinel gate|skirmish", hd, re.I):
                    parts.append(("fortune", p["title"], words(clean(body), 1500)))
        key = hashlib.sha1(json.dumps([[a, b, len(c), hashlib.sha1(c.encode()).hexdigest()] for a, b, c in parts]
                                      + [PROMPT_VERSION]).encode()).hexdigest()[:16]
        out.append({"season": s, "next": nxt or "", "i": i, "parts": parts, "key": key,
                    "pages": {p["title"]: p["source"] for p in before + after + [q for q in by.get(nxt, []) if nxt]}})
    return out


def request(job: dict) -> dict:
    label = {"before": f"Winds of War for the {job['season']} summit (published before it)",
             "after": f"Winds of War for the next season, {job['next']} (reports on the {job['season']} summit)",
             "fortune": f"Winds of Fortune, {job['next']}: a section about battles or conjunctions"}
    user = f"The summit: {job['season']}\n\n" + "\n\n".join(
        f"<page kind=\"{label[k]}\" title=\"{t}\">\n{txt}\n</page>" for k, t, txt in job["parts"])
    return {"model": MODEL, "max_tokens": 32000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum(sum(len(p[2]) for p in j["parts"]) / 3.6 + 1200 for j in js)
    think = {"low": 600, "medium": 1800, "high": 4000, "xhigh": 6000, "max": 9000}.get(EFFORT, 4000)
    tout = len(js) * (think + 800)
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str) -> bool:
    try:
        r = json.loads(text)
        bs, ks = r["battles"], r["skirmishes"]
    except (ValueError, KeyError, TypeError):
        return False
    pages = job["pages"]

    def url(ref):
        src = pages.get(ref.get("page", ""))
        return src + "#" + anchor_of(ref["heading"]) if src and ref.get("heading") else src or ""

    def conv(x):
        where = ", ".join(v for v in (x.get("location", "").strip(), x.get("territory", "").strip()) if v)
        refs = [url(r) for r in x.get("described_in", [])] + [url(r) for r in x.get("outcome_in", [])]
        refs = [u for i, u in enumerate(refs) if u and u not in refs[:i]]
        y = {"name": x.get("name", "").strip(), "where": where, "what": x.get("objective", "").strip() or x.get("name", ""),
             "foe": x.get("foe", "").strip(), "u": refs[0] if refs else "", "more": refs[1:]}
        if x.get("outcome", "").strip():
            y["out"] = x["outcome"].strip()
        return y
    before = next((pages[t] for k, t, _ in job["parts"] if k == "before" and t in pages), "")
    after = next((pages[t] for k, t, _ in job["parts"] if k == "after" and t in pages), "")
    out[job["season"]] = {"b": [conv(x) for x in bs], "k": [conv(x) for x in ks], "before": before, "after": after,
                          "key": job["key"]}
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    done = load(OUT, {})
    spent = load(COST, {"dollars": 0.0, "runs": []})
    todo = [j for j in jobs() if done.get(j["season"], {}).get("key") != j["key"]]
    if a.limit:
        todo = todo[-a.limit:]
    est = estimate(todo, a.batch)
    print(f"{len(todo)} seasons to read for battles | estimated ${est:.2f} | ${used(spent):.2f} of the ${BUDGET:.0f} allowance spent")
    if a.dry_run:
        return 0
    if not todo and not a.collect and not (a.batch and PENDING.exists()):
        return 0
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("No ANTHROPIC_API_KEY: nothing sent.")
        return 0

    import anthropic
    client = anthropic.Anthropic()
    byseason = {j["season"]: j for j in jobs()}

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
        cids = {j["cid"]: j["season"] for j in pend["jobs"]}
        ok = bad = 0; run_cost = 0.0
        for res in client.messages.batches.results(pend["id"]):
            job = byseason.get(cids.get(res.custom_id, ""))
            if res.result.type == "succeeded":
                msg = res.result.message
                run_cost += cost_of(msg.usage, True)
                text = next((c.text for c in msg.content if c.type == "text"), "")
                if job and msg.stop_reason != "refusal" and store(done, job, text):
                    ok += 1; continue
            bad += 1
        spent["dollars"] = round(spent["dollars"] + run_cost, 4)
        spent["runs"].append({"batch": pend["id"], "what": "early battles", "seasons": ok, "failed": bad, "dollars": round(run_cost, 4)})
        save(OUT, done); save(COST, spent); PENDING.unlink()
        print(f"collected {ok} seasons, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f}")
        return 0

    if used(spent) + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}."); return 1

    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"s{j['i']}", params=MessageCreateParamsNonStreaming(**request(j))) for j in todo]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "jobs": [{"cid": f"s{j['i']}", "season": j["season"]} for j in todo]})
        print(f"submitted batch {b.id} with {len(reqs)} seasons")
        return main(["--collect", "--wait"]) if a.wait else 0

    run_cost, ok = 0.0, 0
    for j in todo:
        if used(spent) + run_cost > BUDGET:
            print("Budget reached; stopping."); break
        try:
            with client.messages.stream(**request(j)) as s:
                msg = s.get_final_message()
        except anthropic.APIStatusError as exc:
            print(f"failed: {j['season']}: {exc.status_code}"); continue
        c = cost_of(msg.usage, False); run_cost += c
        text = next((x.text for x in msg.content if x.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, j, text):
            ok += 1; r = done[j["season"]]
            print(f"ok ${c:.3f}  {j['season']}: {len(r['b'])} battles, {len(r['k'])} skirmishes"); sys.stdout.flush()
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "what": "early battles", "seasons": ok, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent)
    print(f"read {ok} seasons | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""A short summary of each named town and landmark (map/places.json), for its own card.

    python3 -m mapbuilder.summarise_towns --dry-run          # what would be sent, and the estimated cost
    python3 -m mapbuilder.summarise_towns --limit 3          # a few, direct calls
    python3 -m mapbuilder.summarise_towns --batch --wait     # everything outstanding, as one batch (half price)

Each place is summarised from what its territory page says about it: its own section if it has one (Points of
Interest), and the paragraphs that name it. Results go to map/town_summaries.json, keyed
"<territory>/<region>/<name>", as {s: summary, key}; a place is only sent again when those passages change.
Spending is shared with the other summaries (map/summaries_cost.json, capped by summarise.BUDGET).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time

from scraper.common import DATA, read_json

from .extract_places import page_text
from .geometry import MAP_DIR
from .sources import corrections_block
from .regions import page_body
from .summarise import used, BATCH_DISCOUNT, BUDGET, COST, MODEL, PRICE, cost_of, load, save

PROMPT_VERSION = 2
EFFORT = "medium"
OUT = MAP_DIR / "town_summaries.json"
PENDING = MAP_DIR / "town_summaries_batch.json"
LIMIT = 3500  # characters of passages per place
REGION_LIMIT = 2000  # characters of its region's own section, for context
MAX_REPORTS = 6  # later pages that mention it, newest first
MAX_DECISIONS = 8

SYSTEM = """You write the entry for one named place (a city, town, village or landmark) on an interactive map of the Empire LARP setting. You are given its name, kind, region and territory; what the territory's wiki page says about it (the gazetteer, which may describe things as they were some years ago); its region's own section of that page, for context; and, where there are any, the Senate, Synod and Conclave decisions that name it and passages from later reports that mention it, dated, newest first.

Write a summary of two or three sentences, about 40 to 80 words, of plain, neutral British English: what the place is, where it lies, and what it is known for, and, if the decisions or later reports change that (it was destroyed, rebuilt, ceded, abandoned, taken), what has happened to it since, with the season.
- Use only what you are given; never invent names, numbers or events. Copy every name exactly as it is spelled in the material.
- Read the passages carefully for what each thing is: a named feature may be a rock, a river or an institution, not a people.
- Only decisions marked Passed (or judgements Upheld) happened.
- Describe as current only what the latest material still supports.
- Use the setting's own terms. If the passages say little, keep it short. No headings, lists or markdown."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary"],
          "properties": {"summary": {"type": "string"}}}


def passages(text: str, name: str, region: str, longer: list[str]) -> str:
    """The place's own section if it has one, then the paragraphs that name it: its region's first.

    A mention inside a longer place name ("Graven" in "Graven Rock") doesn't count.
    """
    def section(title):
        m = re.search(rf"^#+ {re.escape(title)}\s*\n(.*?)(?=^#+ |\Z)", text, re.M | re.S | re.I)
        return m.group(1).strip() if m else ""
    pat = re.compile(rf"(?<![\w'’-]){re.escape(name)}(?![\w'’-])", re.I)
    def names(para):
        for x in longer:
            para = re.sub(re.escape(x), " ", para, flags=re.I)
        return bool(pat.search(para))
    own, home = section(name), section(region)
    out = [own] if own else []
    paras = [x.strip() for x in re.split(r"\n\s*\n", home)] + [x.strip() for x in re.split(r"\n\s*\n", text)]
    for para in paras:
        if para and not para.startswith("#") and names(para) and not any(para in o for o in out):
            out.append(para)
    joined = "\n\n".join(out)
    return joined if len(joined) <= LIMIT else joined[:LIMIT].rsplit(" ", 1)[0] + " …"


def region_section(text: str, region: str) -> str:
    m = re.search(rf"^#+ {re.escape(region)}\s*\n(.*?)(?=^#{{1,3}} |\Z)", text, re.M | re.S | re.I)
    sec = m.group(1).strip() if m else ""
    return sec if len(sec) <= REGION_LIMIT else sec[:REGION_LIMIT].rsplit(" ", 1)[0] + " …"


def jobs() -> list[dict]:
    from .events import COMMON_WORDS
    from .sources import decisions_naming, mentions
    places = load(MAP_DIR / "places.json", {})
    pages = read_json(DATA / "pages.json")
    ev = load(MAP_DIR / "events.json", {})
    events, order = ev.get("events", []), {s: i for i, s in enumerate(ev.get("seasons", []))}
    seen = {}
    for v in places.values():
        for p in v["places"]:
            seen[p["n"]] = seen.get(p["n"], 0) + 1
    out = []
    for t, v in sorted(places.items()):
        if t not in pages:
            continue
        text = page_text(page_body(pages[t]))
        # the pages placed in this territory, newest first, that a later passage could come from
        later = [e for e in events if t in (e.get("places") or {}) and e["title"] != t]
        later.sort(key=lambda e: -order.get(e["event"], -1))
        for p in v["places"]:
            longer = [q["n"] for q in v["places"] if q["n"] != p["n"] and p["n"].lower() in q["n"].lower()]
            ps = passages(text, p["n"], p["r"], longer)
            if not ps:
                continue
            reports, decisions = [], []
            if seen[p["n"]] == 1 and p["n"] not in COMMON_WORDS and len(p["n"]) > 3:
                titles = [e["title"] for e in later if not re.search(r"(?i)senate sessions|synod judgements|conclave sessions",
                                                                     e["title"])]
                when = {e["title"]: e["event"] for e in later}
                reports = [f"{when[ti]}: {ti}: {para}" for ti, para in mentions(p["n"], titles, 500)[:MAX_REPORTS]]
                decisions = [f"{d['e']}: {d['title']}: {d['head']} ({d['status'] or 'outcome not stated'}): "
                             + re.sub(r"\s+", " ", d["text"])[:500]
                             for d in reversed(decisions_naming(t, town=p["n"]))][:MAX_DECISIONS]
            job = {"id": f"{t}/{p['r']}/{p['n']}", "t": t, "r": p["r"], "n": p["n"], "k": p["k"], "text": ps,
                   "region": region_section(text, p["r"]), "reports": reports, "decisions": decisions}
            job["fixed"] = corrections_block("town:" + job["id"])
            job["key"] = hashlib.sha1(json.dumps([ps, p["k"], p["r"], job["region"], reports, decisions, PROMPT_VERSION]
                                                 + ([job["fixed"]] if job["fixed"] else [])).encode()).hexdigest()[:16]
            out.append(job)
    return out


def request(job: dict) -> dict:
    user = (f"Place: {job['n']} ({job['k']}), in the region of {job['r']}, territory of {job['t']}\n\n"
            f"<passages source=\"{job['t']} (territory page)\">\n{job['text']}\n</passages>\n\n"
            f"<region_section>\n{job['region'] or '(none)'}\n</region_section>\n\n"
            "<decisions newest_first=\"true\">\n" + ("\n".join(job["decisions"]) or "(none name it)") + "\n</decisions>\n\n"
            "<later_reports newest_first=\"true\">\n" + ("\n\n".join(job["reports"]) or "(none mention it)")
            + "\n</later_reports>" + job.get("fixed", ""))
    return {"model": MODEL, "max_tokens": 8000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum((len(j["text"]) + len(j["region"]) + sum(map(len, j["reports"] + j["decisions"]))) / 3.6 + 550 for j in js)
    think = {"low": 300, "medium": 900, "high": 1800}.get(EFFORT, 900)
    tout = len(js) * (think + 110)  # thinking, then the summary
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str) -> bool:
    try:
        s = json.loads(text)["summary"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    if not s:
        return False
    out[job["id"]] = {"s": s, "key": job["key"]}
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
    todo = [j for j in jobs() if done.get(j["id"], {}).get("key") != j["key"]]
    if a.limit:
        todo = todo[:a.limit]
    est = estimate(todo, a.batch)
    print(f"{len(todo)} places to summarise | estimated ${est:.2f} | ${used(spent):.2f} of the ${BUDGET:.0f} allowance spent")
    if a.dry_run:
        return 0
    if not todo and not a.collect and not (a.batch and PENDING.exists()):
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
        byid = {j["cid"]: j for j in pend["jobs"]}
        ok = bad = 0; run_cost = 0.0
        for res in client.messages.batches.results(pend["id"]):
            job = byid.get(res.custom_id)
            if res.result.type == "succeeded":
                msg = res.result.message
                run_cost += cost_of(msg.usage, True)
                text = next((c.text for c in msg.content if c.type == "text"), "")
                if job and msg.stop_reason != "refusal" and store(done, job, text):
                    ok += 1; continue
            bad += 1
        spent["dollars"] = round(spent["dollars"] + run_cost, 4)
        spent["runs"].append({"batch": pend["id"], "towns": ok, "failed": bad, "dollars": round(run_cost, 4)})
        save(OUT, done); save(COST, spent); PENDING.unlink()
        print(f"collected {ok} town summaries, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f}")
        return 0

    if used(spent) + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}."); return 1

    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"p{i}", params=MessageCreateParamsNonStreaming(**request(j))) for i, j in enumerate(todo)]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "jobs": [{"cid": f"p{i}", "id": j["id"], "key": j["key"]} for i, j in enumerate(todo)]})
        print(f"submitted batch {b.id} with {len(reqs)} places")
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
        run_cost += cost_of(msg.usage, False)
        text = next((c.text for c in msg.content if c.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, j, text):
            ok += 1; print(f"ok ${cost_of(msg.usage, False):.3f}  {j['id']}"); sys.stdout.flush()
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "towns": ok, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent)
    print(f"summarised {ok} places | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

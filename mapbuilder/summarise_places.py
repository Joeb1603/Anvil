"""Two short texts for every nation, territory and region on the map:

- Overview: what the place is (land, people, character, notable sites), from its wiki page only.
- Key history: who holds it and has held it, and the few most important events, from the event summaries,
  the control history and the Senate, Synod and Conclave decisions that name it (mapbuilder/sources.py).

Both are the same whatever season the map shows.

    python3 -m mapbuilder.summarise_places --dry-run            # what would be sent, and the estimated cost
    python3 -m mapbuilder.summarise_places --limit 12           # a pilot, direct calls
    python3 -m mapbuilder.summarise_places --batch --wait       # new places, and places whose wiki page changed
    python3 -m mapbuilder.summarise_places --revise --batch --wait
        # the monthly check: places with new events since their history was written get it re-checked; the
        # model keeps it word for word unless something major happened

Results go to map/place_summaries.json, keyed "n:<holder id>", "t:<territory>" or "r:<territory>/<region>",
as {o: overview, h: history, okey: hash of the page text, upto: newest season the history has seen}.
Spending is shared with the event summaries: it is added to map/summaries_cost.json and capped by
summarise.BUDGET.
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

from .geometry import MAP_DIR
from .sources import corrections_block
from .sources import decisions_naming
from .summarise import (BUDGET, used, COST, EFFORT, MODEL, PRICE, BATCH_DISCOUNT, cost_of, load, page_text, save)

PROMPT_VERSION = 3
OUT = MAP_DIR / "place_summaries.json"
PENDING = MAP_DIR / "place_summaries_batch.json"
MAX_PAGE = 14000       # characters of wiki text per page
MAX_LINES = 60         # story lines per place
MAX_DECISIONS = 30     # Senate, Synod and Conclave decisions per place, newest first
DECISION_CHARS = 420   # characters of each

SYSTEM = """You write short, accurate guide entries for places in the Empire LARP setting, for an interactive map.

You are given a nation, territory or region: text from its wiki page(s), and its story in the game so far: dated lines from event summaries (newest first), changes of who held it, and the Senate, Synod and Conclave decisions that name it, in their own words, with their outcomes. The material runs up to the latest season named in it.

Write two separate texts, in plain, neutral British English, like a good guidebook:
- overview: two or three sentences, about 40 to 70 words, saying what the place is. For a nation: its people, land, character and values. For a territory or region: its landscape, people, notable sites and what it is known for. Use the wiki text only. No events, wars or dates here.
- history: two to four sentences, about 50 to 90 words: who holds it now and who has held it, and only the few most important events of its story so far (conquests, changes of hands, great battles, lasting consequences). Leave out minor events. Never try to list everything; pick what matters most. If little has happened, say so briefly.

Rules for both:
- Use only what you are given. Never invent names, numbers or events. If the material says little, write less.
- Copy names exactly as the material spells them.
- Who holds a place, and when it changed, comes from the changes of control and from passed decisions (a region ceded, a territory assigned). Only a decision marked Passed (or a judgement Upheld) happened; a failed, vetoed or withdrawn motion did not.
- Keep the scope exact: a region is not the whole territory, "much of" or "more than half" is not all, and a raid or a camp is not a conquest. Keep the material's own verbs (withdrew, abandoned, were driven out).
- Tense: the wiki page may describe things as they were when it was written. Something reported in one season (a camp, an occupation, a siege) is history once a later line resolves it; describe as current only what the latest material still supports, and date it ("as of 388YE Autumn") when it may have changed.
- Nothing is "the first" or "the last" unless the material says so.
- Stay neutral: no praise or criticism of any nation or player character.
- Use the setting's own terms. No headings, lists or markdown. Do not start with "This page"."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["overview", "history"],
          "properties": {"overview": {"type": "string"}, "history": {"type": "string"}}}

REVISE = """You keep the key-history entries of an interactive map of the Empire LARP setting up to date.

You are given a place's current key history (two to four sentences of neutral British English) and what has happened to it since that was written (dated lines from event summaries, changes of who held it, and Senate, Synod and Conclave decisions naming it, in their own words with their outcomes; only Passed or Upheld ones happened).

Decide whether anything new is major enough to belong in the key history: a change of hands, a conquest or liberation, a great battle, or a lasting consequence. Most new events are not.
- If nothing is, set changed to false and return the history exactly as given.
- If something is, set changed to true and return the history rewritten to include it, still two to four sentences and at most about 90 words, dropping the least important older detail if needed to stay short.
- Keep the scope exact (a region is not the whole territory), keep the material's own verbs, and make sure anything the history calls current still is.
Use only what you are given. Never invent names, numbers or events. No headings, lists or markdown."""

REVISE_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["history", "changed"],
                 "properties": {"history": {"type": "string"}, "changed": {"type": "boolean"}}}


def _trim(text: str, n: int = MAX_PAGE) -> str:
    text = re.split(r"(?m)^## (?:Recent Senate Elections|OOC Notes|Further Reading)\b", text)[0]
    return text[:n]


def _section(text: str, name: str) -> str:
    """A region's own section of its territory page (### Name ... up to the next heading of that level)."""
    m = re.search(r"(?m)^###\s+" + re.escape(name) + r"\s*$", text)
    if not m:
        return ""
    rest = text[m.end():]
    end = re.search(r"(?m)^#{2,3}\s", rest)
    return rest[: end.start() if end else len(rest)].strip()[:6000]


def jobs() -> list[dict]:
    data = json.loads((MAP_DIR / "data.json").read_text())
    pages = read_json(DATA / "pages.json")
    summ = load(MAP_DIR / "summaries.json", {})
    S = data["seasons"]
    idx = {s: i for i, s in enumerate(S)}
    names = {h["id"]: h["name"] for h in data["holders"]}
    season_of = {e["ti"]: e["s"] for e in data["events"]}
    text_of = lambda title: _trim(page_text(pages[title])) if title in pages else ""

    def story(kind: str, key: str) -> list[str]:
        """The place's own lines from the event summaries (not passing mentions), newest first."""
        rows = []
        for ti, x in summ.items():
            line = (x.get(kind) or {}).get(key)
            if line and not line.get("p") and ti in season_of:
                rows.append((season_of[ti], f"{S[season_of[ti]]}: {ti}: {line['t']}"))
        rows.sort(key=lambda r: -r[0])
        return rows[:MAX_LINES]

    def control(pred) -> list[str]:
        out = []
        for c in data["control"]["changes"]:
            if pred(c):
                who = names.get(c["h"], c["h"])
                was = f" (from {names.get(c['ph'], c['ph'])})" if c.get("ph") else ""
                where = c["t"] + (f"/{c['r']}" if c.get("r") else "")
                out.append((c["s"], f"{S[c['s']]}: {where}: {'held by' if c['kind'] == 'status' else 'taken by'} {who}{was}"
                           + (f" - {c['note']}" if c.get("note") else "")))
        return out[-40:]

    def decisions(territory, region=None) -> list:
        """The decisions naming the place, newest first: (season index, line)."""
        rows = []
        for d in decisions_naming(territory, region):
            if d["e"] not in idx:
                continue
            text = re.sub(r"\s+", " ", d["text"])
            text = text if len(text) <= DECISION_CHARS else text[:DECISION_CHARS].rsplit(" ", 1)[0] + " …"
            rows.append((idx[d["e"]], f"{d['e']}: {d['title']}: {d['head']} ({d['status'] or 'outcome not stated'}): {text}"))
        rows.sort(key=lambda r: -r[0])
        return rows[:MAX_DECISIONS]

    out = []
    # nations and other powers that have a page of their own
    for h in data["holders"]:
        name = h["name"]
        if name not in pages:
            continue
        extra = [f"{name} {s}" for s in ("people", "look and feel")]
        text = "\n\n".join(f"<page title=\"{t}\">\n{text_of(t)[:8000 if t != name else MAX_PAGE]}\n</page>"
                           for t in [name, *extra] if t in pages)
        out.append({"id": "n:" + h["id"], "kind": "nation", "name": name, "group": h["group"], "text": text,
                    "story": story("n", name), "control": control(lambda c, i=h["id"]: c["h"] == i or c.get("ph") == i)})
    for t in data["territories"]:
        if t.get("sea"):
            continue
        tp = text_of(t["name"])
        full = _trim(page_text(pages[t["name"]]), 10 ** 7) if t["name"] in pages else ""  # region sections can come late in a long page
        out.append({"id": "t:" + t["name"], "kind": "territory", "name": t["name"], "group": t.get("nation") or "",
                    "text": f"<page title=\"{t['name']}\">\n{tp}\n</page>" if tp else "",
                    "story": story("t", t["name"]), "control": control(lambda c, n=t["name"]: c["t"] == n),
                    "decisions": decisions(t["name"])})
        overview = re.split(r"(?m)^## (?!Overview)", tp)[0][:2500] if tp else ""
        for r in t["regions"]:
            sec = _section(full, r["name"]) if full else ""
            txt = (f"<territory_overview title=\"{t['name']}\">\n{overview}\n</territory_overview>\n"
                   f"<region_section>\n{sec or '(no section of its own on the territory page)'}\n</region_section>")
            out.append({"id": f"r:{t['name']}/{r['name']}", "kind": "region", "name": r["name"], "group": t["name"],
                        "text": txt, "story": story("r", f"{t['name']}/{r['name']}"),
                        "control": control(lambda c, n=t["name"], rn=r["name"]: c["t"] == n and (c.get("r") in (None, "", rn))),
                        "decisions": decisions(t["name"], r["name"])})
    for j in out:
        j["fixed"] = corrections_block("place_overview:" + j["id"], "place_history:" + j["id"])
        j["okey"] = hashlib.sha1(json.dumps([j["text"], PROMPT_VERSION] + ([j["fixed"]] if j["fixed"] else [])).encode()).hexdigest()[:16]
        j.setdefault("decisions", [])
        j["latest"] = S[-1]
        j["top"] = max([r[0] for r in j["story"]] + [c[0] for c in j["control"]] + [d[0] for d in j["decisions"]] + [-1])
    # a place with nothing at all to say is skipped
    return [j for j in out if j["text"] or j["story"]]


def _lines(rows, since=-1):
    return "\n".join(t for k, t in rows if k > since)


def request(job: dict, current: dict | None = None) -> dict:
    """The first writing (overview and history), or with `current`, the monthly re-check of its history."""
    what = {"nation": "Nation or power", "territory": "Territory", "region": "Region"}[job["kind"]]
    ctx = {"nation": f" ({job['group']})", "territory": f" (a territory of {job['group']})" if job["group"] else "",
           "region": f" (a region of {job['group']})"}[job["kind"]]
    if current is None:
        system, schema = SYSTEM, SCHEMA
        user = (f"{what}: {job['name']}{ctx}\n\n{job['text'] or '(no wiki page)'}\n\n"
                "<story newest_first=\"true\">\n" + (_lines(job["story"]) or "(no events recorded)") + "\n</story>\n"
                "<control_changes>\n" + (_lines(job["control"]) or "(none recorded)") + "\n</control_changes>\n"
                "<decisions newest_first=\"true\">\n" + (_lines(job["decisions"]) or "(none name it)") + "\n</decisions>\n"
                f"(The latest season is {job['latest']}.)" + job.get("fixed", ""))
    else:
        system, schema, since = REVISE, REVISE_SCHEMA, current.get("upto", -1)
        user = (f"{what}: {job['name']}{ctx}\n\n<current_history>\n{current['h']}\n</current_history>\n\n"
                "<new_since newest_first=\"true\">\n" + (_lines(job["story"], since) or "(no new events)") + "\n"
                + _lines(job["control"], since) + "\n</new_since>\n"
                "<decisions_since newest_first=\"true\">\n" + (_lines(job["decisions"], since) or "(none)") + "\n</decisions_since>\n"
                f"(The latest season is {job['latest']}.)" + job.get("fixed", ""))
    return {"model": MODEL, "max_tokens": 16000,
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum((len(j["text"]) + sum(len(t) for _, t in j["story"] + j["control"] + j["decisions"])) / 3.6 + 900 for j in js)
    think = {"low": 300, "medium": 900, "high": 1800, "xhigh": 3000, "max": 5000}.get(EFFORT, 1800)
    tout = len(js) * (think + 160)
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str, revise: bool = False) -> bool:
    try:
        r = json.loads(text)
        if revise:
            x = out[job["id"]]
            if r.get("changed") and r["history"].strip():
                x["h"] = r["history"].strip()
            x["upto"] = job["top"]
            return True
        o, h = r["overview"].strip(), r["history"].strip()
    except (ValueError, KeyError, TypeError):
        return False
    if not o:
        return False
    out[job["id"]] = {"o": o, "h": h, "okey": job["okey"], "upto": job["top"]}
    return True


def pilot(todo: list[dict], n: int) -> list[dict]:
    """A spread for a first look: Wintermark, then nations, territories and regions in turn."""
    first = [j for j in todo if j["id"] == "n:Wintermark"]
    by = {k: [j for j in todo if j["kind"] == k and j not in first] for k in ("nation", "territory", "region")}
    pick, i = first, 0
    while len(pick) < n and any(by.values()):
        for k in by:
            if by[k] and len(pick) < n:
                pick.append(by[k].pop((i * 7919) % len(by[k])))
        i += 1
    return pick


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--revise", action="store_true", help="the monthly check of histories against events since they were written")
    a = ap.parse_args(argv)

    done = load(OUT, {})
    spent = load(COST, {"dollars": 0.0, "runs": []})
    allj = jobs()
    if a.revise:  # written places with new events since their history was written
        todo = [j for j in allj if done.get(j["id"], {}).get("h") and j["top"] > done[j["id"]].get("upto", -1)]
    else:  # new places, pilot-style entries, and places whose wiki page changed
        todo = [j for j in allj if "o" not in done.get(j["id"], {}) or done[j["id"]].get("okey") != j["okey"]]
    if a.limit and not a.batch:
        todo = pilot(todo, a.limit)
    elif a.limit:
        todo = todo[: a.limit]
    est = estimate(todo, a.batch)
    print(f"{len(todo)} places to {'re-check' if a.revise else 'summarise'} | estimated ${est:.2f} | ${used(spent):.2f} of the ${BUDGET:.0f} allowance spent")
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
            time.sleep(90)
        if b.processing_status != "ended":
            print(f"Batch {pend['id']} still {b.processing_status}."); return 0
        byid = {j["cid"]: j for j in pend["jobs"]}; revise = pend.get("revise", False)
        ok = bad = 0; run_cost = 0.0
        for res in client.messages.batches.results(pend["id"]):
            job = byid.get(res.custom_id)
            if res.result.type == "succeeded":
                msg = res.result.message
                run_cost += cost_of(msg.usage, True)
                text = next((c.text for c in msg.content if c.type == "text"), "")
                if job and msg.stop_reason != "refusal" and store(done, job, text, revise):
                    ok += 1; continue
            bad += 1
        spent["dollars"] = round(spent["dollars"] + run_cost, 4)
        spent["runs"].append({"batch": pend["id"], "places" + ("_revised" if revise else ""): ok, "failed": bad, "dollars": round(run_cost, 4)})
        save(OUT, done); save(COST, spent); PENDING.unlink()
        print(f"collected {ok} place summaries, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f}")
        return 0

    if used(spent) + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}."); return 1

    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"p{i}", params=MessageCreateParamsNonStreaming(**request(j, done[j["id"]] if a.revise else None)))
                for i, j in enumerate(todo)]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "revise": a.revise,
                       "jobs": [{"cid": f"p{i}", "id": j["id"], "okey": j["okey"], "top": j["top"]} for i, j in enumerate(todo)]})
        print(f"submitted batch {b.id} with {len(reqs)} places")
        return main(["--collect", "--wait"]) if a.wait else 0

    run_cost, ok = 0.0, 0
    for j in todo:
        if used(spent) + run_cost > BUDGET:
            print("Budget reached; stopping."); break
        try:
            with client.messages.stream(**request(j, done[j["id"]] if a.revise else None)) as s:
                msg = s.get_final_message()
        except anthropic.APIStatusError as exc:
            print(f"failed: {j['id']}: {exc.status_code}"); continue
        run_cost += cost_of(msg.usage, False)
        text = next((c.text for c in msg.content if c.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, j, text, a.revise):
            ok += 1
            print(f"ok ${cost_of(msg.usage, False):.3f}  {j['id']}\n  {done[j['id']].get('o', '')}\n  {done[j['id']]['h']}\n"); sys.stdout.flush()
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "places": ok, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent)
    print(f"summarised {ok} places | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

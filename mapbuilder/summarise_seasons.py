"""A short summary of each season's major events, shown at the top of the season overview.

    python3 -m mapbuilder.summarise_seasons --dry-run          # what would be sent, and the estimated cost
    python3 -m mapbuilder.summarise_seasons --limit 3          # a few, direct calls
    python3 -m mapbuilder.summarise_seasons --batch --wait     # everything outstanding, as one batch (half price)

Each season is written from its events' overviews (map/summaries.json) and its changes of control, and only
sent again when those change. Results go to map/season_summaries.json, keyed by season name, as
{h: headline, s: summary, key}. Spending is shared with the other summaries (map/summaries_cost.json, capped
by summarise.BUDGET).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

from .geometry import MAP_DIR
from .summarise import BATCH_DISCOUNT, BUDGET, COST, EFFORT, MODEL, PRICE, cost_of, load, save

PROMPT_VERSION = 1
OUT = MAP_DIR / "season_summaries.json"
PENDING = MAP_DIR / "season_summaries_batch.json"

SYSTEM = """You write the summary of one season for an interactive map of the Empire LARP setting.

You are given the season, a one-line overview of every event recorded that season (Winds of War and Fortune, Senate motions, Synod judgements, Military Council orders and so on), and the season's changes of who held which territory or region.

Write:
- headline: one line of about 8 to 14 words naming the season's most important happening or happenings. No full stop.
- summary: three to five sentences, about 80 to 120 words, of plain, neutral British English on what mattered most that season: wars and changes of territory first, then the most significant decisions of the Senate, Synod or Conclave, and Winds of Fortune that changed things. Pick what matters; never try to list everything.

Use only what you are given. Never invent names, numbers or outcomes; if something was proposed or threatened, say so rather than presenting it as done. Stay neutral. Use the setting's own terms. No headings, lists or markdown."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["headline", "summary"],
          "properties": {"headline": {"type": "string"}, "summary": {"type": "string"}}}


def jobs() -> list[dict]:
    data = json.loads((MAP_DIR / "data.json").read_text())
    summ = load(MAP_DIR / "summaries.json", {})
    S = data["seasons"]
    names = {h["id"]: h["name"] for h in data["holders"]}
    real = data.get("real") or []
    out = []
    for i, season in enumerate(S):
        evs = [e for e in data["events"] if e["s"] == i]
        lines = []
        for e in evs:
            o = (summ.get(e["ti"]) or {}).get("o") or e.get("ex") or ""
            lines.append(f"- [{e['ty']}] {e['ti']}: {o}".strip())
        ch = []
        for c in data["control"]["changes"]:
            if c["s"] != i or c["kind"] == "status":
                continue
            where = c["t"] + (f"/{c['r']}" if c.get("r") else "")
            was = f" from {names.get(c['ph'], c['ph'])}" if c.get("ph") else ""
            ch.append(f"- {where}: taken by {names.get(c['h'], c['h'])}{was}" + (f" ({c['note']})" if c.get("note") else ""))
        re_ = real[i] if i < len(real) and real[i] else None
        job = {"season": season, "i": i, "real": re_["n"] if re_ else "", "events": lines, "changes": ch}
        job["key"] = hashlib.sha1(json.dumps([lines, ch, PROMPT_VERSION]).encode()).hexdigest()[:16]
        if lines or ch:
            out.append(job)
    return out


def request(job: dict) -> dict:
    user = (f"Season: {job['season']}" + (f" (the {job['real']} event)" if job["real"] else "") + "\n\n"
            "<events>\n" + ("\n".join(job["events"]) or "(none recorded)") + "\n</events>\n\n"
            "<changes_of_control>\n" + ("\n".join(job["changes"]) or "(none recorded)") + "\n</changes_of_control>")
    return {"model": MODEL, "max_tokens": 16000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum((sum(map(len, j["events"])) + sum(map(len, j["changes"]))) / 3.6 + 600 for j in js)
    think = {"low": 400, "medium": 1200, "high": 2500, "xhigh": 4000, "max": 6000}.get(EFFORT, 2500)
    tout = len(js) * (think + 250)
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str) -> bool:
    try:
        r = json.loads(text)
        h, s = r["headline"].strip().rstrip("."), r["summary"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    if not s:
        return False
    out[job["season"]] = {"h": h, "s": s, "key": job["key"]}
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
        todo = todo[-a.limit:]  # the most recent first, for a look
    est = estimate(todo, a.batch)
    print(f"{len(todo)} seasons to summarise | estimated ${est:.2f} | spent so far ${spent['dollars']:.2f} of ${BUDGET:.0f}")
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
        spent["runs"].append({"batch": pend["id"], "seasons": ok, "failed": bad, "dollars": round(run_cost, 4)})
        save(OUT, done); save(COST, spent); PENDING.unlink()
        print(f"collected {ok} season summaries, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f}")
        return 0

    if spent["dollars"] + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}."); return 1

    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"s{j['i']}", params=MessageCreateParamsNonStreaming(**request(j))) for j in todo]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "jobs": [{"cid": f"s{j['i']}", "season": j["season"], "key": j["key"]} for j in todo]})
        print(f"submitted batch {b.id} with {len(reqs)} seasons")
        return main(["--collect", "--wait"]) if a.wait else 0

    run_cost, ok = 0.0, 0
    for j in todo:
        if spent["dollars"] + run_cost > BUDGET:
            print("Budget reached; stopping."); break
        try:
            with client.messages.stream(**request(j)) as s:
                msg = s.get_final_message()
        except anthropic.APIStatusError as exc:
            print(f"failed: {j['season']}: {exc.status_code}"); continue
        run_cost += cost_of(msg.usage, False)
        text = next((c.text for c in msg.content if c.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, j, text):
            ok += 1; print(f"ok ${cost_of(msg.usage, False):.3f}  {j['season']}: {done[j['season']]['h']}"); sys.stdout.flush()
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "seasons": ok, "dollars": round(run_cost, 4)})
    save(OUT, done); save(COST, spent)
    print(f"summarised {ok} seasons | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

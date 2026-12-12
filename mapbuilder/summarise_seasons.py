"""A short summary of each season's major events, shown at the top of the season overview.

    python3 -m mapbuilder.summarise_seasons --dry-run          # what would be sent, and the estimated cost
    python3 -m mapbuilder.summarise_seasons --limit 3          # a few, direct calls
    python3 -m mapbuilder.summarise_seasons --batch --wait     # everything outstanding, as one batch (half price)

Each season has a headline and two parts: "Pre-Anvil" (what happened since the last event and the situation going in,
from the Winds of War and Fortune published before the event and its changes of control, and, until that season's
Winds of War are out, where the last event sent the armies) and "At Anvil" (only
what was decided at the event; its results belong to the next season's Pre-Anvil). It is only sent again when
any of those change. Results go to
map/season_summaries.json, keyed by season name, as {h: headline, g: Pre-Anvil, w: At Anvil, key}.
Spending is shared with the other summaries (map/summaries_cost.json, capped by summarise.BUDGET).
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
import time

from .geometry import MAP_DIR
from .sources import corrections_block
from .sources import decision_status, decisions_of
from .summarise import used, BATCH_DISCOUNT, BUDGET, COST, EFFORT, MODEL, PRICE, cost_of, load, save

MAX_MOTION = 320  # characters of each Senate decision given to a recap

PROMPT_VERSION = 4
OUT = MAP_DIR / "season_summaries.json"
PENDING = MAP_DIR / "season_summaries_batch.json"

SYSTEM = """You write the summary of one season for an interactive map of the Empire LARP setting. Each season runs from the end of one event to the end of the next, and its summary has two parts: Pre-Anvil, what happened since the last event and what players needed to know going in; and At Anvil, what was decided at the event itself.

You are given:
- before_the_event: a short description of each page published before the event (Winds of War on the campaigns fought since the last event, Winds of Fortune on how the last event's decisions turned out and on new news, threats and opportunities, and the interlude);
- changes_of_control: who took which territory or region since the last event, and how (conquered, liberated, ceded, assigned...);
- at_the_event: what was decided at the event: the Senate's motions in their own words, each marked Passed or Failed, and a short description of each other page (Synod judgements, Conclave sessions, Military Council orders, elections and so on);
- armies_sent (only while this season's Winds of War are not out yet): where the Military Council sent the armies at the last event, with each army's order. That fighting is under way during this season, but its results are not reported yet.

Write:
- headline: one line of about 8 to 14 words naming the season's most important happening or happenings. No full stop.
- going_in: two to four sentences, about 50 to 90 words: what happened since the last event and the situation as this one began. When armies_sent is given, say briefly where the armies were sent at the last event (the main campaigns, with how many armies) and that their results are not yet reported; never guess how they are going. Campaigns and territory won or lost first, then the most important results of the last event's decisions, then the main threats and the major opportunities on offer (a Sentinel Gate opening, an eternal's offer, a commission, an expedition).
- what_happened: three to five sentences, about 70 to 120 words: the most significant decisions made at the event itself (where the armies were ordered, the Senate's motions, Synod judgements, Conclave declarations, elections), and nothing that happened afterwards: their results belong to the next season. Never guess how anything turned out. If nothing decided at the event is recorded, return an empty string.

Pick what matters; never try to list everything. Use only what you are given. Never invent names, numbers or outcomes; if something was proposed or threatened, say so rather than presenting it as done. Plain, neutral British English, in the setting's own terms. No headings, lists or markdown.

Precision matters more than brevity:
- Keep scope exact. A region is not a territory: if only some regions of a territory changed hands, name them or say "part of" (never "seize Spiral" when two of its regions fell). Keep "much of", "most of" and "parts of" as given, in the headline too.
- Keep the source's verbs: withdrew, abandoned, ceded or handed over are not "drove out", "conquered" or "liberated".
- A territory returning to Imperial control while some regions stay in enemy hands must say so.
- A Senate motion is a decision only if it Passed; mention a failed one only if it matters, and say it failed. A motion's numbers and places are as worded (five named regions are "five regions", not "several territories").
- Say nothing is the first, last or only one of its kind unless the text says so."""

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["headline", "going_in", "what_happened"],
          "properties": {"headline": {"type": "string"}, "going_in": {"type": "string"},
                         "what_happened": {"type": "string"}}}
BEFORE = {"Wind of War", "Wind of Fortune"}  # published before the event, the interlude included


def jobs() -> list[dict]:
    data = json.loads((MAP_DIR / "data.json").read_text())
    summ = load(MAP_DIR / "summaries.json", {})
    S = data["seasons"]
    names = {h["id"]: h["name"] for h in data["holders"]}
    real = data.get("real") or []
    def line(e):
        # each page's fuller description (about 110 words), not its one-line overview: every step of summarising
        # loses precision ("much of Spiral" became "seize Spiral")
        x = summ.get(e["ti"]) or {}
        o = x.get("d") or x.get("o") or e.get("ex") or ""
        return f"- [{e['ty']}] {e['ti']}: {o}".strip()

    def at_lines(e):
        """The Senate's decisions in their own words, each with whether it passed; other pages as one line each."""
        if re.search(r"(?i)senate sessions", e["ti"]) and decisions_of(e["ti"]):
            out = [f"- [Senate sessions] {e['ti']}:"]
            for head, text in decisions_of(e["ti"]):
                motion = re.sub(r"\s+", " ", text)
                motion = motion if len(motion) <= MAX_MOTION else motion[:MAX_MOTION].rsplit(" ", 1)[0] + " …"
                out.append(f"  - {head} ({decision_status(text) or 'outcome not recorded'}): {motion}")
            return out
        return [line(e)]
    by = [[] for _ in S]
    for e in data["events"]:
        by[e["s"]].append(e)
    out = []
    for i, season in enumerate(S):
        before = [line(e) for e in by[i] if e["ty"] in BEFORE]
        at = [x for e in by[i] if e["ty"] not in BEFORE for x in at_lines(e)]
        ch = []
        for c in data["control"]["changes"]:
            if c["s"] != i or c["kind"] == "status" or c.get("yo"):  # a change known only to its year isn't this season's
                continue
            where = c["t"] + (f"/{c['r']}" if c.get("r") else "")
            was = f" from {names.get(c['ph'], c['ph'])}" if c.get("ph") else ""
            ch.append(f"- {where}: taken by {names.get(c['h'], c['h'])}{was}" + (f" ({c['note']})" if c.get("note") else ""))
        re_ = real[i] if i < len(real) and real[i] else None
        sent = []  # where the last event sent the armies, while this season's Winds of War aren't out (data.json "sent")
        war = any(e["ty"] == "Wind of War" for e in by[i])  # only while none of the season's war reports is out
        for t, armies in sorted(((data.get("sent") or {}).get(str(i)) or {}).items() if not war else [], key=lambda x: -len(x[1])):
            sent.append(f"- {t}: {len(armies)} arm{'y' if len(armies) == 1 else 'ies'} (" + ", ".join(f"{x['a']}: {x['x']}" for x in armies) + ")")
        job = {"season": season, "i": i, "first": S[0], "real": re_["n"] if re_ else "", "before": before, "at": at,
               "changes": ch, "due": "", "sent": sent}
        if re_ and re_.get("d") and not at:  # the event is still to come
            a, z = (datetime.date.fromisoformat(x) for x in re_["d"])
            job["due"] = (f"{a.day}–{z.day} {z:%B %Y}" if a.month == z.month else f"{a.day} {a:%B} – {z.day} {z:%B %Y}")
        job["fixed"] = corrections_block("recap:" + S[i])
        job["key"] = hashlib.sha1(json.dumps([before, at, ch, PROMPT_VERSION] + ([job["due"]] if job["due"] else []) + ([sent] if sent else [])
                                             + ([job["fixed"]] if job["fixed"] else [])).encode()).hexdigest()[:16]
        if before or at or ch:
            out.append(job)
    return out


def request(job: dict) -> dict:
    def part(tag, lines, none="(none recorded)"):
        return f"<{tag}>\n" + ("\n".join(lines) or none) + f"\n</{tag}>"
    user = "\n\n".join([
        f"Season: {job['season']}" + (f" (the {job['real']} event)" if job["real"] else "")
        + f" (the archive's seasons run from {job['first']}; this is season {job['i'] + 1} of them)"
        + (f"\n\nThis event is due on {job['due']} and had not been held when these pages were collected. Write "
           "Pre-Anvil as the season so far (more pages usually appear in the weeks before an event), say when the "
           "event is due, and return what_happened empty." if job["due"] else ""),
        part("before_the_event", job["before"]), part("changes_of_control", job["changes"]),
        part("at_the_event", job["at"])] + ([part("armies_sent", job["sent"])] if job.get("sent") else [])) + job.get("fixed", "")
    return {"model": MODEL, "max_tokens": 16000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum(sum(len(x) for k in ("before", "at", "changes", "sent") for x in j.get(k, [])) / 3.6 + 800 for j in js)
    think = {"low": 400, "medium": 1200, "high": 2500, "xhigh": 4000, "max": 6000}.get(EFFORT, 2500)
    tout = len(js) * (think + 350)
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str) -> bool:
    try:
        r = json.loads(text)
        h, g, w = r["headline"].strip().rstrip("."), r["going_in"].strip(), r["what_happened"].strip()
    except (ValueError, KeyError, TypeError, AttributeError):
        return False
    if not (g or w):
        return False
    out[job["season"]] = {"h": h, "g": g, "w": w, "key": job["key"]}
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
    print(f"{len(todo)} seasons to summarise | estimated ${est:.2f} | ${used(spent):.2f} of the ${BUDGET:.0f} allowance spent")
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

    if used(spent) + est > BUDGET:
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
        if used(spent) + run_cost > BUDGET:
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

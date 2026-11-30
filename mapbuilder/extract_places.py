"""The named towns and landmarks in each region, read from the territory pages.

    python3 -m mapbuilder.extract_places --dry-run          # what would be sent, and the estimated cost
    python3 -m mapbuilder.extract_places --limit 2          # a couple of territories, direct calls
    python3 -m mapbuilder.extract_places --batch --wait     # everything outstanding, as one batch (half price)

Each territory page names its settlements and landmarks in its region sections and Points of Interest, but not in
any consistent markup, so Claude reads them. Results go to map/places.json, keyed by territory, as
{key, places: [{n: name, r: region, k: city|town|village|landmark, note}]}. A territory is only read again when
those parts of its page change. Spending is shared with the summaries (map/summaries_cost.json, capped by
summarise.BUDGET).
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
from .regions import page_body, territory_regions
from .summarise import BATCH_DISCOUNT, BUDGET, COST, MODEL, PRICE, cost_of, load, save

PROMPT_VERSION = 1
EFFORT = "low"
OUT = MAP_DIR / "places.json"
PENDING = MAP_DIR / "places_batch.json"
SKIP = re.compile(r"^(Recent History|Recent Senate Elections|Further Reading|OOC Notes?|Senators?|Recent Elections)\b", re.I)
KINDS = ["city", "town", "village", "landmark"]

SYSTEM = """You list the named places in the regions of one territory of the Empire LARP setting, for an interactive map. You are given the parts of the territory's wiki page that describe it, and the names of its regions.

List every named settlement (city, town, village) and every named fixed landmark (a castle, fortress, temple, monastery, mine, monument, bridge, road, river, lake, hill, forest or similar) that the text places in one of the regions. For each give:
- name: exactly as the text writes it;
- region: the region it is in, from the list given;
- kind: city, town, village or landmark;
- note: at most 12 words on what it is, from the text.

Leave out: people, families, groups and orders; titles and offices; buildings or features inside a settlement (a market hall, a statue in a town square); regions and territories themselves; places outside this territory; anything the text does not put in a particular region. Never invent a place or guess its region."""


def schema(regions: list[str]) -> dict:
    return {"type": "object", "additionalProperties": False, "required": ["places"],
            "properties": {"places": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["name", "region", "kind", "note"],
                "properties": {"name": {"type": "string"}, "region": {"type": "string", "enum": regions},
                               "kind": {"type": "string", "enum": KINDS}, "note": {"type": "string"}}}}}}


def page_text(body: str) -> str:
    """The page without its history, elections, OOC notes and further reading, links reduced to their text."""
    parts = re.split(r"^(?=## )", body, flags=re.M)
    keep = [p for p in parts if not SKIP.match(p[3:]) or not p.startswith("## ")]
    text = "".join(keep)
    text = re.sub(r"\*\[Image:[^\]]*\]\([^)]*\)\*", "", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"^\*?Image:.*$", "", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def jobs() -> list[dict]:
    pages = read_json(DATA / "pages.json")
    out = []
    for i, (t, rs) in enumerate(sorted(territory_regions().items())):
        if t not in pages or not rs:
            continue
        names = [r["name"] for r in rs]
        text = page_text(page_body(pages[t]))
        job = {"t": t, "i": i, "regions": names, "text": text}
        job["key"] = hashlib.sha1(json.dumps([text, names, PROMPT_VERSION]).encode()).hexdigest()[:16]
        out.append(job)
    return out


def request(job: dict) -> dict:
    user = (f"Territory: {job['t']}\nRegions: {', '.join(job['regions'])}\n\n<page>\n{job['text']}\n</page>")
    return {"model": MODEL, "max_tokens": 16000,
            "system": [{"type": "text", "text": SYSTEM, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
            "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": schema(job["regions"])}}}


def estimate(js: list[dict], batch: bool) -> float:
    tin = sum(len(j["text"]) / 3.6 + 700 for j in js)
    tout = len(js) * (500 + 900)  # a little thinking, then about 15 places
    return (tin * PRICE["in"] + tout * PRICE["out"]) / 1e6 * (BATCH_DISCOUNT if batch else 1)


def store(out: dict, job: dict, text: str) -> bool:
    try:
        r = json.loads(text)["places"]
    except (ValueError, KeyError, TypeError):
        return False
    seen, places = set(), []
    for p in r:
        n = (p.get("name") or "").strip()
        if not n or p.get("region") not in job["regions"] or p.get("kind") not in KINDS or n.lower() in seen:
            continue
        seen.add(n.lower())
        places.append({"n": n, "r": p["region"], "k": p["kind"], "note": (p.get("note") or "").strip()})
    out[job["t"]] = {"key": job["key"], "places": places}
    return True


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--only", default="", help="one territory, for a look")
    ap.add_argument("--batch", action="store_true")
    ap.add_argument("--collect", action="store_true")
    ap.add_argument("--wait", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    done = load(OUT, {})
    spent = load(COST, {"dollars": 0.0, "runs": []})
    todo = [j for j in jobs() if done.get(j["t"], {}).get("key") != j["key"]]
    if a.only:
        todo = [j for j in todo if j["t"] == a.only]
    if a.limit:
        todo = todo[:a.limit]
    est = estimate(todo, a.batch)
    print(f"{len(todo)} territories to read | estimated ${est:.2f} | spent so far ${spent['dollars']:.2f} of ${BUDGET:.0f}")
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
        spent["runs"].append({"batch": pend["id"], "territories": ok, "failed": bad, "dollars": round(run_cost, 4),
                              "what": "towns"})
        save(OUT, done); save(COST, spent); PENDING.unlink()
        print(f"collected towns for {ok} territories, {bad} failed | this batch ${run_cost:.2f} | total ${spent['dollars']:.2f}")
        return 0

    if spent["dollars"] + est > BUDGET:
        print(f"Refused: the estimate would take spending past ${BUDGET:.0f}."); return 1

    if a.batch:
        from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
        from anthropic.types.messages.batch_create_params import Request
        reqs = [Request(custom_id=f"t{j['i']}", params=MessageCreateParamsNonStreaming(**request(j))) for j in todo]
        b = client.messages.batches.create(requests=reqs)
        save(PENDING, {"id": b.id, "jobs": [{"cid": f"t{j['i']}", "t": j["t"], "regions": j["regions"],
                                              "key": j["key"]} for j in todo]})
        print(f"submitted batch {b.id} with {len(reqs)} territories")
        return main(["--collect", "--wait"]) if a.wait else 0

    run_cost, ok = 0.0, 0
    for j in todo:
        if spent["dollars"] + run_cost > BUDGET:
            print("Budget reached; stopping."); break
        try:
            with client.messages.stream(**request(j)) as s:
                msg = s.get_final_message()
        except anthropic.APIStatusError as exc:
            print(f"failed: {j['t']}: {exc.status_code}"); continue
        run_cost += cost_of(msg.usage, False)
        text = next((c.text for c in msg.content if c.type == "text"), "")
        if msg.stop_reason != "refusal" and store(done, j, text):
            ok += 1; print(f"ok ${cost_of(msg.usage, False):.3f}  {j['t']}: {len(done[j['t']]['places'])} places"); sys.stdout.flush()
    spent["dollars"] = round(spent["dollars"] + run_cost, 4)
    spent["runs"].append({"direct": True, "territories": ok, "dollars": round(run_cost, 4), "what": "towns"})
    save(OUT, done); save(COST, spent)
    print(f"read {ok} territories | this run ${run_cost:.2f} | total ${spent['dollars']:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

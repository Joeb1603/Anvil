"""The battles and skirmishes on offer at each event, and how they turned out, from the wiki's own tables.

Before an event its Winds of War page lists the battle opportunities (territory, objective, location, enemy, day)
under "Battle opportunities" and the skirmishes (minor conjunctions of the Sentinel Gate: time, size, combat,
location, the title responsible, the objective) under "Conjunctions", by day. The next season's Winds of Fortune
page reports how they went under "<Season> Conjunctions": for each battle the Field Marshal and the outcome, or
"Not taken"; for each skirmish its result. These tables start in 384YE; earlier seasons describe their battles in
prose only.

    python3 -m mapbuilder.battles      # writes map/battles.json and prints a summary

map/battles.json: {season: {"b": [battle], "k": [skirmish], "before": url, "after": url}}, where a battle is
{id, where, what, foe, day, u (its Wind of War), out} and a skirmish is {id, day, time, n (people), combat, where, who,
what, u, out}; "out" is missing until the next season reports it. Seasons before 384YE come from
map/early_battles.json (found in the prose by mapbuilder/early_battles.py): those entries carry "ai": 1 and the
season "early": 1. The id ("b|<season>|<anchor>") is what map/fight_summaries.json is keyed by.
"""
from __future__ import annotations

import json
import os
import re
import sys

from scraper.common import DATA, WIKI, read_json

from .geometry import MAP_DIR

OUT = MAP_DIR / "battles.json"
SEASONS = {"Spring": "Spring Equinox", "Summer": "Summer Solstice", "Autumn": "Autumn Equinox", "Winter": "Winter Solstice"}
LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")


def plain(cell: str) -> str:
    cell = LINK.sub(lambda m: m.group(1), cell)
    return re.sub(r"\s+", " ", re.sub(r"\*\*|\*|__", "", cell)).strip()


class Linker:
    """Turns a link in a wiki page into the wiki's own URL."""
    def __init__(self, pages):
        self.by_path = {p["path"]: p["source"] for p in pages.values()}

    def url(self, cell: str, here: str) -> str:
        for _, target in LINK.findall(cell):
            if target.startswith("http"):
                if "File:" in target:
                    continue  # the PDF briefings
                return target
            path, _, anchor = target.partition("#")
            if not path:
                src = self.by_path.get(here)
            else:
                full = os.path.normpath(os.path.join(os.path.dirname(here), path)).replace("\\", "/")
                src = self.by_path.get(full)
            if src:
                return src + ("#" + anchor if anchor else "")
        return ""


def tables(section: str):
    """The markdown tables in a block of text, each as (header names, rows of raw cells)."""
    out, cur = [], []
    for line in section.splitlines() + [""]:
        if line.startswith("|"):
            cur.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif cur:
            out.append(cur); cur = []
    res = []
    for t in out:
        rows = [r for r in t if not all(re.fullmatch(r":?-+:?", c) or not c for c in r)]
        if not rows:
            continue
        head = [plain(c).lower() for c in rows[0]]
        if not any(head):  # an empty header row, with the real names in bold on the next row
            rows = rows[1:]
            head = [plain(c).lower() for c in rows[0]] if rows else []
        res.append((head, rows[1:]))
    return res


def sections(text: str, level: str, pattern: str):
    """(heading, body) for each heading of this level whose text matches pattern."""
    parts = re.split(rf"^({level} .*)$", text, flags=re.M)
    for i in range(1, len(parts) - 1, 2):
        if re.search(pattern, parts[i], re.I):
            yield parts[i], parts[i + 1].split("\n" + level[:-1] + " ")[0] if len(level) > 2 else parts[i + 1]


def col(head, row, *names):
    for n in names:
        for i, h in enumerate(head):
            if h.startswith(n) and i < len(row):
                return row[i]
    return ""


def key(where: str) -> str:
    return re.sub(r"[^a-z]", "", plain(where).lower())


def season_pages(pages):
    wow, wof = {}, {}
    for p in pages.values():
        m = re.fullmatch(r"(\d+YE) (Spring Equinox|Summer Solstice|Autumn Equinox|Winter Solstice) winds of (war|fortune)", p["title"])
        if m:
            s = m.group(1) + " " + m.group(2).split()[0]
            (wow if m.group(3) == "war" else wof)[s] = p
    return wow, wof


def build() -> dict:
    pages = read_json(DATA / "pages.json")
    link = Linker(pages)
    wow, wof = season_pages(pages)
    order = sorted(set(wow) | set(wof), key=lambda s: (int(s[:3]), list(SEASONS).index(s.split()[1])))
    out = {}
    for s in order:
        if s not in wow:
            continue
        p = wow[s]; text = (WIKI / p["path"]).read_text(encoding="utf-8")
        rec = {"b": [], "k": [], "before": p["source"]}
        for _, body in sections(text, "##", r"^## Battle opportunit"):
            for head, rows in tables(body):
                if not any(h.startswith("opportunity") for h in head):
                    continue
                for r in rows:
                    terr, loc = plain(col(head, r, "territory")), plain(col(head, r, "location"))
                    where = loc + (", " + terr if terr and terr not in loc else "")
                    rec["b"].append({"where": where, "what": plain(col(head, r, "opportunity")),
                                     "foe": plain(col(head, r, "opposition")), "day": plain(col(head, r, "day")),
                                     "u": link.url(col(head, r, "learn more", "link"), p["path"])})
        for _, body in sections(text, "##", r"^## Conjunctions"):
            for day, sub in sections(body, "###", r"^### (Friday|Saturday|Sunday)"):
                for head, rows in tables(sub):
                    if "time" not in head:
                        continue
                    for r in rows:
                        where = plain(col(head, r, "location"))
                        if not where:
                            continue  # "No bows or crossbows after this time"
                        ov = col(head, r, "overview")
                        rec["k"].append({"day": day[4:].strip(), "time": plain(col(head, r, "time")),
                                         "n": plain(col(head, r, "people")), "combat": plain(col(head, r, "combat")),
                                         "where": where, "who": plain(col(head, r, "responsibility")),
                                         "what": plain(ov), "u": link.url(ov, p["path"])})
        if rec["b"] or rec["k"]:
            out[s] = rec
    # outcomes, from the next season's Winds of Fortune ("<Season> Conjunctions")
    for i, s in enumerate(order[:-1]):
        nxt = order[i + 1]
        if s not in out or nxt not in wof:
            continue
        p = wof[nxt]; text = (WIKI / p["path"]).read_text(encoding="utf-8")
        name = s.split()[1]
        found = False
        for _, body in sections(text, "##", rf"^## {name} Conjunctions"):
            for head, rows in tables(body):
                outcome = next((h for h in head if h.startswith("outcome") or h.startswith("result")), None)
                if not outcome:
                    continue
                major = any(h.startswith("opportunity") for h in head)
                for r in rows:
                    where, res = col(head, r, "location"), plain(col(head, r, outcome))
                    if not res:
                        continue
                    if major:
                        what = key(col(head, r, "opportunity"))
                        # the row's own link first: two battles can share an objective ("Hold back the vallorn")
                        lu = link.url(col(head, r, "link", "learn more"), p["path"]).lower()
                        hit = next((b for b in out[s]["b"] if lu and b.get("u", "").lower() == lu and not b.get("out")), None) \
                            or next((b for b in out[s]["b"] if key(b["what"]) == what and not b.get("out")
                                     and key(plain(where).split(",")[-1]) in key(b["where"])), None) \
                            or next((b for b in out[s]["b"] if key(b["what"]) == what and not b.get("out")), None) \
                            or next((b for b in out[s]["b"] if key(where) in key(b["where"]) + key(b["where"])[::-1]
                                     or key(b["where"]).startswith(key(plain(where).split(",")[-1]))), None)
                        if hit:
                            hit["out"] = res; found = True
                    else:
                        k = key(where)
                        hit = next((x for x in out[s]["k"] if key(x["where"]) == k and not x.get("out")), None)
                        if hit:
                            hit["out"] = res; found = True
        if found:
            out[s]["after"] = p["source"]
    early(out, order)
    for s, rec in out.items():  # a stable id for each, which the fight summaries are filed under
        seen = set()
        for kind in ("b", "k"):
            for x in rec[kind]:
                # early ones share a section between several battles, so they go by name
                base = f"{kind}|{s}|" + (key(x.get("name") or x["what"]) if x.get("ai") else
                                         x["u"].partition("#")[2] or key(x["what"]) if x.get("u") else key(x["what"]))
                fid, n = base, 2
                while fid in seen:
                    fid, n = f"{base}~{n}", n + 1
                seen.add(fid); x["id"] = fid
    return out


EARLY = MAP_DIR / "early_battles.json"


def early(out: dict, order: list):
    """Before 384YE the wiki has no tables: add the battles and major conjunctions mapbuilder/early_battles.py found
    in the prose (marked "ai"), in season order."""
    if not EARLY.exists():
        return
    found = json.loads(EARLY.read_text(encoding="utf-8"))
    for s, rec in found.items():
        if s in out or not (rec.get("b") or rec.get("k")):
            continue  # a season with the wiki's own tables keeps them
        out[s] = {"b": [dict(x, ai=1) for x in rec.get("b", [])], "k": [dict(x, ai=1) for x in rec.get("k", [])],
                  "before": rec.get("before", ""), "early": 1}
        if rec.get("after"):
            out[s]["after"] = rec["after"]
    rank = {s: i for i, s in enumerate(order)}
    items = sorted(out.items(), key=lambda kv: rank.get(kv[0], 1e9))
    out.clear(); out.update(items)


def main():
    data = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    nb = sum(len(v["b"]) for v in data.values()); nk = sum(len(v["k"]) for v in data.values())
    ob = sum(1 for v in data.values() for b in v["b"] if b.get("out")); ok = sum(1 for v in data.values() for k in v["k"] if k.get("out"))
    print(f"battles: {len(data)} seasons | {nb} battle opportunities ({ob} with an outcome) | {nk} skirmishes ({ok} with a result)")
    return data


if __name__ == "__main__":
    main(); sys.exit(0)

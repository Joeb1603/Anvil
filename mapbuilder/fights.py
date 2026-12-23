"""Every military action the atlas lists, with the wiki text it is written from: the source of the fight summaries.

Three kinds, each with a stable id:
- battles ("b|<season>|<name>"): the battle opportunities at each event, from map/battles.json (the wiki's own tables
  from 384YE; before then the ones mapbuilder/early_battles.py found in the prose);
- skirmishes ("k|<season>|<name>"): the minor conjunctions of the Sentinel Gate, also from map/battles.json;
- campaigns ("c|<season>|<territory>"): the fighting between events in each territory the season overview's
  "Military action" fold lists (armies sent, fighting reported), from data.json.

For each one this gathers, with no AI:
- setup: the section of the Wind of War that offers the battle or skirmish (and the page's opening), or for a
  campaign the sections of the season's Winds of War about that territory (or the page that tells of it instead, see
  map/control_raw/fought_elsewhere.json), and the armies sent there;
- result: the Winds of Fortune outcome, or for a campaign the changes of control it brought;
- later: what pages from the next few seasons say about it (paragraphs that link to its section; for a battle, the
  next Winds of War on its territory; for a campaign, the next season's changes of control there).
The fight's key is a hash of all of that, so its summary is written again whenever new information comes out.

    python3 -m mapbuilder.fights            # counts, and the sizes of the sources
    python3 -m mapbuilder.fights ID         # the sources gathered for one fight
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from urllib.parse import unquote

from scraper.common import DATA, ROOT, read_json

from .geometry import MAP_DIR

LATER = 3            # seasons after a fight whose pages are searched for what became of it
CAP = {"setup": 2600, "result": 1200, "later": 2800}   # words per part, so no one fight costs too much
LINK = re.compile(r"\[([^\]]*)\]\(([^)]*)\)")


def clean(text: str) -> str:
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    text = re.sub(r"\*?\[Image:[^\]]*\]\([^)]*\)\*?", "", text)
    text = LINK.sub(r"\1", text)
    text = re.sub(r"(?m)^Categories:.*$", "", text)
    text = re.sub(r"(?m)^---\s*$", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def words(text: str, cap: int) -> str:
    w = text.split(" ")
    return text if len(w) <= cap else " ".join(w[:cap]) + " […]"


ASIDE = re.compile(r"(?:further )?participation|conjunctions?\b|(?:battle )?opportunit|roleplaying effects?\b", re.I)


def fit(body: str, cap: int) -> str:
    """A report's first `cap` words, and its ending (up to 40% more) if it is longer. The wiki says how the fighting
    turned out last, usually under "Game Information", so keeping only the start lost the result. The parts on taking
    part and on the battles to come aren't the ending."""
    w = body.split(" ")
    if len(w) <= cap:
        return body
    rest = " ".join(w[cap:])
    parts = re.split(r"(?m)^(?=#{3,5} )", rest)
    head = lambda x: (re.match(r"#{3,5} (.*)", x) or [None, ""])[1].strip()
    told = [x for x in parts if not ASIDE.match(head(x)) and not re.match(r"game information", head(x), re.I)]
    info = words("\n".join(x for x in parts if re.match(r"game information", head(x), re.I)).strip(), cap // 4)
    end = "\n".join(told).split(" ")
    room = cap * 2 // 5 - len(info.split(" "))
    end = " ".join(end) if len(end) <= room else "[…] " + " ".join(end[-room:])
    return " ".join(w[:cap]) + " " + end.strip() + ("\n\n" + info if info else "")


def anchor_of(heading: str) -> str:
    """The anchor the archive's links use for a heading: the wiki's own (punctuation as .XX hex, which the archive
    keeps as XX), made into a slug as scraper/render.py does."""
    out = []
    for c in heading.strip():
        if c.isalnum() or c in " -_":
            out.append(c)
        else:
            out.append("".join(f"{b:02x}" for b in c.encode("utf-8")))
    return re.sub(r"\s+", "-", re.sub(r"[^\w\s-]", "", "".join(out).replace("_", " ").lower()).strip())


def loose(a: str) -> str:
    """An anchor reduced to its letters, with the wiki's .XX codes for punctuation dropped, so the archive's anchors,
    its GitHub-style slugs and the headings themselves compare equal."""
    a = re.sub(r"(e2[89][0-9a-f]{3}|c[23][0-9a-f]{2}|\d[0-9a-f])", "", unquote(a).lower())
    return re.sub(r"[^a-z]", "", a)


def loose_heading(h: str) -> str:
    return re.sub(r"[^a-z]", "", h.lower())


class Archive:
    """The archive's pages, by path and by wiki URL, with their sections."""

    def __init__(self):
        self.pages = read_json(DATA / "pages.json")
        self.by_path = {p["path"]: p for p in self.pages.values()}
        self.by_url = {p["source"]: p for p in self.pages.values()}
        self.by_title = {p["title"]: p for p in self.pages.values()}
        self._raw = {}

    def raw(self, path: str) -> str:
        if path not in self._raw:
            f = ROOT / "wiki" / path
            self._raw[path] = f.read_text(encoding="utf-8") if f.exists() else ""
        return self._raw[path]

    def sections(self, path: str):
        """[(level, heading, anchor, text including its subsections)], the page's opening first as level 1."""
        text = re.sub(r"\A---\n.*?\n---\n", "", self.raw(path), flags=re.S)
        heads = [(m.start(), len(m.group(1)), m.group(2).strip()) for m in re.finditer(r"^(#{1,6}) (.+)$", text, re.M)]
        out = []
        first = next((i for i, (_, lv, _) in enumerate(heads) if lv >= 2), None)
        start = heads[0][0] if heads else 0
        out.append((1, "", "", text[start: heads[first][0] if first is not None else len(text)]))
        for i, (pos, lv, hd) in enumerate(heads):
            if lv < 2:
                continue
            end = next((p for p, l2, _ in heads[i + 1:] if l2 <= lv), len(text))
            out.append((lv, hd, anchor_of(hd), text[pos:end]))
        return out

    def section(self, url: str):
        """(page, heading, raw text) of the section a wiki URL with an anchor points to."""
        base, _, frag = url.partition("#")
        p = self.by_url.get(base)
        if not p:
            return None, "", ""
        secs = self.sections(p["path"])
        if not frag:
            return p, "", secs[0][3]
        frag = unquote(frag).lower()
        hit = next((s for s in secs if s[2] == frag), None) or next((s for s in secs if s[1] and loose_heading(s[1]) == loose(frag)), None)
        if not hit and p.get("event"):  # the wiki's table sometimes links the right section on the wrong page
            for q in self.pages.values():
                if q.get("event") == p["event"] and q.get("topic") == p.get("topic") and q is not p:
                    hit = next((s for s in self.sections(q["path"]) if s[1] and loose_heading(s[1]) == loose(frag)), None)
                    if hit:
                        return q, hit[1], hit[3]
        return (p, hit[1], hit[3]) if hit else (p, "", "")

    def opening(self, p) -> str:
        secs = self.sections(p["path"])
        ov = next((s[3] for s in secs if s[1].lower() == "overview"), "")
        return clean(secs[0][3] + "\n\n" + ov)


def season_index(seasons):
    return {s: i for i, s in enumerate(seasons)}


def paragraphs_linking(ar: Archive, target_path: str, anchor: str, pages, skip: str):
    """Paragraphs of these pages that link to target_path#anchor (any anchor when anchor is empty)."""
    out = []
    name = target_path.rsplit("/", 1)[-1]
    for p in pages:
        if p["path"] == skip:
            continue
        raw = re.sub(r"\A---\n.*?\n---\n", "", ar.raw(p["path"]), flags=re.S)
        if name not in raw:
            continue
        for para in re.split(r"\n\s*\n", raw):
            for _, tgt in LINK.findall(para):
                path, _, frag = tgt.partition("#")
                if path.rsplit("/", 1)[-1] == name and (not anchor or loose(frag) == loose(anchor)):
                    if not para.lstrip().startswith(("- [", "* [", "|")):  # a "further reading" list or a table, not news
                        out.append((p, clean(para)))
                    break
    return out


def territory_sections(ar: Archive, pages, terr: str, tpath: str, regions=()):
    """The sections of these pages about a territory, best first. A section scores for the territory or one of its
    regions in its heading, links to the territory, and mentions of the territory and its regions (campaign reports
    often name only the regions: "Lower Saarnath", "Beladrarsh"). ## sections, plus a ### section named after the
    territory (a report's "Game Information" has one per territory)."""
    out = []
    tname = tpath.rsplit("/", 1)[-1] if tpath else None
    names = [terr] + [r for r in regions if len(r) > 3]
    rx = {n: re.compile(r"(?<![\w'’-])" + re.escape(n) + r"(?![\w'’-])") for n in names}
    for p in pages:
        for lv, hd, _, body in ar.sections(p["path"]):
            if re.match(r"(further reading|overview|categories|military considerations|battle opportunit|game information)", hd, re.I) \
                    or re.search(r"conjunctions?\W*$", hd, re.I):
                continue
            if lv != 2 and not (lv == 3 and rx[terr].search(hd)):
                continue
            heading = any(rx[n].search(hd) for n in names)
            links = len(re.findall(r"\]\([^)]*" + re.escape(tname) + r"(#[^)]*)?\)", body)) if tname else 0
            said = len(rx[terr].findall(body)) + sum(len(rx[n].findall(body)) for n in names[1:])
            # a passing mention ("the deep woods of Casinea" in a report on Liathaven) doesn't make a section about it
            if not (heading or links or said >= 2):
                continue
            score = 100 * heading + 10 * links + 3 * len(rx[terr].findall(body)) + sum(len(rx[n].findall(body)) for n in names[1:])
            if score:
                out.append((-score, len(out), p, hd, clean(body)))
    return [x[2:] for x in sorted(out)]


def fought_in(where: str, territories) -> str | None:
    """The territory a battle or skirmish was in, from the wiki's words for the place. It is a part of its own between
    commas ("Northern Proceris, not far from the border with Morrow, Zenith": Zenith), so a neighbour named in passing
    is only taken when no part is a territory. The page reads places the same way (foughtIn in template.html)."""
    parts = [p.strip().lower() for p in where.split(",")]
    return next((t for t in territories if t.lower() in parts), None) \
        or next((t for t in territories if re.search(r"\b" + re.escape(t) + r"\b", where)), None)


def build(data=None) -> list[dict]:
    data = data or json.loads((MAP_DIR / "data.json").read_text(encoding="utf-8"))
    from .battles import build as battle_lists
    battles = battle_lists()  # as map/battles.json, with any early battles found since the last build
    S = data["seasons"]; idx = season_index(S)
    names = {h["id"]: h["name"] for h in data["holders"]}
    ar = Archive()
    terr_path = {}
    for t in data["territories"]:
        p = ar.by_title.get(t["name"])
        if p:
            terr_path[t["name"]] = p["path"]
    ic = [p for p in ar.pages.values() if p["class"] == "in-character" and p.get("event") in idx]
    by_season = {}
    for p in ic:
        by_season.setdefault(idx[p["event"]], []).append(p)
    wars = lambda i: [p for p in by_season.get(i, []) if p.get("topic") == "winds-of-war"]
    later_pages = lambda i: [p for j in range(i, min(i + LATER + 1, len(S))) for p in by_season.get(j, [])]
    out = []

    def finish(f, setup, result, later):
        # a campaign's report is spread over several sections (one per front), so it gets more room
        c = f["kind"] == "c"
        f["setup"] = words("\n\n".join(x for x in setup if x).strip(), CAP["setup"])
        f["result"] = words("\n\n".join(x for x in result if x).strip(), CAP["result"] + (4000 if c else 0))
        f["later"] = words("\n\n".join(x for x in later if x).strip(), CAP["later"])
        f["key"] = hashlib.sha1(json.dumps([f["setup"], f["result"], f["later"], f.get("out", "")]).encode()).hexdigest()[:16]
        out.append(f)

    # battles and skirmishes, at the events
    for season, rec in battles.items():
        if season not in idx:
            continue
        i = idx[season]
        for kind, lst in (("b", rec.get("b", [])), ("k", rec.get("k", []))):
            for x in lst:
                f = {"id": x["id"], "kind": kind, "season": season, "s": i, "where": x.get("where", ""), "what": x.get("what", ""),
                     "foe": x.get("foe", ""), "who": x.get("who", ""), "out": x.get("out", ""), "u": x.get("u", ""),
                     "after": rec.get("after", ""), "early": bool(x.get("ai"))}
                setup, result, later = [], [], []
                urls = [x["u"]] if x.get("u") else []
                urls += [u for u in x.get("more", []) if u not in urls]
                pages_seen = set()
                for u in urls:
                    p, hd, body = ar.section(u)
                    if not p:
                        continue
                    if p["path"] not in pages_seen and kind == "b":
                        pages_seen.add(p["path"])
                        setup.append(f"[From the Wind of War \"{p['title']}\", its opening]\n" + words(ar.opening(p), 500))
                    if body:
                        setup.append(f"[From \"{p['title']}\", the section \"{hd}\"]\n" + clean(body))
                    elif kind == "k" or not x.get("ai"):
                        setup.append(f"[From \"{p['title']}\"]\n" + words(ar.opening(p), 700 if kind == "b" else 300))
                result.append(("Reported outcome (Winds of Fortune, next season): " + x["out"]) if x.get("out")
                              else ("" if not rec.get("after") else "The next season's Winds of Fortune reports no outcome for it."))
                # what later pages say: paragraphs linking to its section
                for u in urls[:1]:
                    p, hd, _ = ar.section(u)
                    if p:
                        anchor = unquote(u.partition("#")[2])
                        for q, para in paragraphs_linking(ar, p["path"], anchor, later_pages(i), p["path"])[:8]:
                            later.append(f"[From \"{q['title']}\" ({q.get('event')})]\n{para}")
                if kind == "b" and i + 1 < len(S):
                    terr = fought_in(x.get("where", ""), terr_path)
                    if terr:
                        for q, hd, body in territory_sections(ar, wars(i + 1), terr, terr_path[terr])[:3]:
                            later.append(f"[From the next season's Wind of War \"{q['title']}\", the section \"{hd}\"]\n" + fit(body, 900))
                finish(f, setup, result, later)

    # campaigns between events: the "Military action" fold, territory by territory
    orders = {}
    from .build import fought_elsewhere
    elsewhere = fought_elsewhere()
    try:
        from .build import army_orders
        regions = {t["name"]: [r["name"] for r in t["regions"]] for t in data["territories"]}
        orders = army_orders(S, set(regions), regions)
    except Exception as exc:  # the orders only add detail
        print("orders unavailable:", exc)
    for i, season in enumerate(S):
        sent = (data.get("sent") or {}).get(str(i)) or {}
        fought = {}
        for t, rs in (data.get("contested") or {}).items():
            for r, v in rs.items():
                if str(i) in v:
                    fought.setdefault(t, {"regions": [], "src": set()})
                    fought[t]["regions"].append(r); fought[t]["src"].update(v[str(i)])
        quiet = (data.get("quiet") or {}).get(str(i)) or []  # armies or lands moved, with no fighting
        for t in sorted(set(sent) | set(fought) | set(quiet)):
            f = {"id": f"c|{season}|{t}", "kind": "c", "season": season, "s": i, "where": t,
                 "regions": sorted((fought.get(t) or {}).get("regions", [])), "reported": t in fought}
            setup, result, later = [], [], []
            armies = orders.get(i, {}).get(t) or sent.get(t) or []
            if armies:
                setup.append("Armies the Military Council sent here at the last event, with their orders:\n"
                             + "\n".join(f"- {a['a']}: {a['x']}" + (f" (in {a['r']})" if a.get("r") else "") for a in armies))
            srcs = sorted((fought.get(t) or {}).get("src", set()))
            pages = [ar.by_title[x] for x in srcs if x in ar.by_title and ar.by_title[x].get("topic") == "winds-of-war"]
            pages += [p for p in wars(i) if p not in pages]
            regs = [r["name"] for tt in data["territories"] if tt["name"] == t for r in tt["regions"]]
            # told only by another page of the season (see build.fought_elsewhere)
            for x in elsewhere:
                if (x["event"], x["territory"]) == (season, t) and x["source"] in ar.by_title:
                    q = ar.by_title[x["source"]]
                    body = next((b for _, hd, _, b in ar.sections(q["path"]) if hd == x["section"]), "")
                    result.append(f"[The report of this season's fighting: \"{q['title']}\", the section \"{x['section']}\"]\n"
                                  + fit(clean(body), 1000))
            # the season's Winds of War are the report of this fighting, so they are its result
            for q, hd, body in territory_sections(ar, pages, t, terr_path.get(t, ""), regs)[:6]:
                result.append(f"[The report of this season's fighting: the Wind of War \"{q['title']}\", the section \"{hd}\"]\n"
                              + fit(body, 1000))
            if t in fought and not result:
                result.append(f"No section of this season's Winds of War is about {t}: the map records fighting there from "
                              + (", ".join(srcs) or "its changes of control") + ", but no report of how it went.")
            if t not in fought:
                setup.append("No Wind of War reporting this fighting has been published yet." if i == len(S) - 1 else
                             f"This season's Winds of War have been published and report no fighting in {t}: the armies "
                             "met no opposition worth reporting there.")
                # background: the last report on this territory, so the reader learns why the armies went
                for j in range(i - 1, max(i - 5, -1), -1):
                    back = territory_sections(ar, wars(j), t, terr_path.get(t, ""), regs)[:2]
                    if back:
                        setup += [f"[Background: the last Wind of War on {t}, \"{q['title']}\" ({S[j]}), the section \"{hd}\"]\n"
                                  + fit(body, 600) for q, hd, body in back]
                        break
            ctl = []
            for c in data["control"]["changes"]:
                if c["t"] == t and c["s"] == i and c.get("kind") != "status" and not c.get("yo"):
                    where = c["t"] + (f"/{c['r']}" if c.get("r") else "")
                    was = f" from {names.get(c['ph'], c['ph'])}" if c.get("ph") else ""
                    ctl.append(f"- {where}: {c.get('kind', 'changed hands')}, now held by {names.get(c['h'], c['h'])}{was}"
                               + (f" ({c['note']})" if c.get("note") else ""))
            if ctl:
                result.insert(0, "Changes of control this season (the map's record):\n" + "\n".join(ctl))
            nxt = [c for c in data["control"]["changes"] if c["t"] == t and c["s"] == i + 1 and c.get("kind") != "status" and not c.get("yo")]
            # the next season's report on this territory: how it turned out, or what the armies found
            for q, hd, body in territory_sections(ar, wars(i + 1), t, terr_path.get(t, ""), regs)[:2]:
                later.append(f"[From the next season's Wind of War \"{q['title']}\", the section \"{hd}\"]\n" + fit(body, 900))
            if nxt:
                later.append("Changes of control the next season:\n" + "\n".join(
                    f"- {c['t']}" + (f"/{c['r']}" if c.get("r") else "") + f": now held by {names.get(c['h'], c['h'])}"
                    + (f" ({c['note']})" if c.get("note") else "") for c in nxt))
            f["u"] = next((q["source"] for q in pages if q.get("event") == season), "")
            finish(f, setup, result, later)
    return out


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    fs = build()
    if argv:
        f = next((x for x in fs if x["id"] == argv[0]), None)
        if not f:
            print("no such fight"); return 1
        for k in ("setup", "result", "later"):
            print(f"===== {k} ({len(f[k].split())} words)\n{f[k]}\n")
        return 0
    from collections import Counter
    c = Counter(f["kind"] for f in fs)
    empty = [f["id"] for f in fs if not f["setup"]]
    w = Counter()
    for f in fs:
        w[f["kind"]] += sum(len(f[k].split()) for k in ("setup", "result", "later"))
    print(f"fights: {c['b']} battles, {c['k']} skirmishes, {c['c']} campaigns | words {dict(w)} | {len(empty)} with no setup text")
    for x in empty[:20]:
        print("  no setup:", x)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Events for the timeline: every dated archive page, tied to the places it links to."""
from __future__ import annotations

import collections
import json
import os
import re

from scraper.classify import event_key
from scraper.common import DATA, read_json

from .geometry import MAP_DIR, territory_polygons
from .regions import page_body, plain, territory_regions

TYPES = [  # (label, wiki categories) in priority order
    ("Wind of War", {"Winds of War"}),
    ("Wind of Fortune", {"Winds of Fortune", "Wind of Fortune", "Wiands of Fortune"}),
    ("Wind of Magic", {"Winds of Magic"}),
    ("Trade Wind", {"Trade Winds"}),
    ("Mandate", {"Mandate"}),
    ("Senate motion", {"Senate Motion", "Failed Senate Motion", "Vetoed Senate Motion"}),
    ("Military Council", {"Military Council"}),
    ("Synod", {"Synod Judgements", "Synod Results", "Synod"}),
    ("Conclave", {"Conclave Sessions", "Conclave"}),
]
LINK = re.compile(r"\]\(([^)\s#]+\.md)(?:#([^)\s]*))?\)")
YEAR = re.compile(r"\b(\d{1,3})\s?(YE|BE)\b")


EVENT_NAMES = {"Spring": "Spring Equinox", "Summer": "Summer Solstice", "Autumn": "Autumn Equinox",
               "Winter": "Winter Solstice"}
# The summit after 383YE Autumn (Autumn Equinox 2019) was postponed by the Covid lockdown and
# held as Winter Solstice 2022. In-game time paused across the gap.
BREAK_BEFORE = "383YE Winter"


def real_event(season: str) -> str:
    """Real-world event name for an in-game season, following the wiki's own event pages.

    Each real year opens with a Winter Solstice, which closes the previous Imperial year
    (the wiki numbers Winter Solstice 2014 as the fifth event and Spring Equinox 2014 as the
    sixth). Before the break a real year Y holds Winter (Y-1637)YE then Spring to Autumn
    (Y-1636)YE; after it the offsets are 1639 and 1638.
    """
    y, s = int(season[:3]), season.split()[1]
    if s == "Winter":
        year = y + 1637 if y <= 382 else (2022 if y == 383 else y + 1639)
    else:
        year = y + 1636 if y <= 383 else y + 1638
    return f"{EVENT_NAMES[s]} {year}"


def event_dates(pages: dict) -> dict:
    """Dates of the coming events from the wiki's Events page: {"388YE Winter": ["2027-04-23", "2027-04-25"]}.

    The page lists only the current or coming year, in a table under "Event Dates in <year>", with rows
    such as "| Winter Solstice 388YE | 23rd April | 25th April | ... |".
    """
    import datetime
    from scraper.common import WIKI
    info = pages.get("Events")
    if not info or not (WIKI / info["path"]).exists():
        return {}
    text = (WIKI / info["path"]).read_text()
    out = {}
    for year, table in re.findall(r"^## Event Dates in (\d{4})\n(.*?)(?=^## |\Z)", text, re.M | re.S):
        for name, yr, a, b in re.findall(r"^\|\s*(Spring Equinox|Summer Solstice|Autumn Equinox|Winter Solstice)\s+(\d+)YE\s*\|"
                                         r"\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|", table, re.M):
            def day(t):
                t = re.sub(r"(\d+)(st|nd|rd|th)", r"\1", t).strip() + " " + year
                for f in ("%d %B %Y", "%d %b %Y"):
                    try:
                        return datetime.datetime.strptime(t, f).date()
                    except ValueError:
                        pass
                return None
            d1, d2 = day(a), day(b)
            if d1 and d2:
                if d2 < d1:  # an event running over the new year
                    d2 = d2.replace(year=d2.year + 1)
                season = {v: k for k, v in EVENT_NAMES.items()}[name]
                out[f"{yr}YE {season}"] = [d1.isoformat(), d2.isoformat()]
    return out


def real_events(seasons: list, pages: dict) -> list:
    dates = event_dates(pages)
    out = []
    for s in seasons:
        name = real_event(s)
        info = pages.get(name)
        out.append({"n": name, "u": info["source"] if info else None})
        if s in dates:
            out[-1]["d"] = dates[s]
    return out


def first_sentence(body: str, limit: int = 220) -> str:
    for para in body.split("\n\n"):
        text = plain(para).strip()
        if (not text or text.startswith(("#", "|", ">", "*[Image", "-", "---")) or len(text) < 40):
            continue
        text = re.sub(r"[*_`]", "", re.sub(r"\s+", " ", text))
        cut = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
        return cut if len(cut) <= limit else cut[: limit - 1].rsplit(" ", 1)[0] + "…"
    return ""


def name_body(name: str) -> str:
    return "".join("['’]" if ch in "'’" else re.escape(ch) for ch in name)


# Other spellings of a region's name in the wiki's pages (the page's SPELT has them too, for its links).
SPELT = {"Graven March": "Gravenmarch", "Glade of Shadows": "The Glen of Shadows"}


def name_rx(name: str):
    """A place name as a whole word, with either kind of apostrophe ("Crow's Ridge" = "Crow’s Ridge"), or another
    spelling of it."""
    names = [name] + [other for other, n in SPELT.items() if n == name]
    return re.compile(r"(?<![\w'’-])(?:" + "|".join(name_body(n) for n in names) + r")(?![\w'’-])")


# Pages that are lists of decisions, one "### heading" per motion, judgement or declaration. Their places come from
# each decision's own text (who proposed, seconded or raised it, and signatures, don't count), so a motion ceding "the
# Bleaks" or "the Last Battle Wayhouse" is tied to that place even though the page only links its senators' seats.
SECTIONED = re.compile(r"(?i)senate sessions|synod judgements|conclave sessions")
SPONSOR = re.compile(r"(?im)^\s*[-*]?\s*\**\s*(?:proposed by|seconded by|raised by|withdrawn by|assembly|signed)\b.*$|^\s*signed\b.*$")
# single-word town names that are also ordinary words or adjectives: never matched on their own
COMMON_WORDS = {"Afar", "Anvil", "Apulian", "Cargo", "Delving", "Descent", "Exile", "Hacynian", "Hawthorn", "Hay", "Holt",
                "Moot", "Rest", "Return", "Ruin", "Sanctuary", "Tabernacle", "Unmade", "Void", "Weaving", "Whispers", "Wreck"}


def decision_sections(body: str) -> list[tuple[str, str]]:
    """[(heading, text)] for each "### " section of a page of decisions, sponsor lines removed."""
    out = []
    for m in re.finditer(r"(?ms)^### +(.+?)\s*\n(.*?)(?=^#{2,3} |\Z)", body):
        out.append((m.group(1).strip(), SPONSOR.sub("", plain(m.group(2)))))
    return out


def decision_rx(name: str):
    """A place name in a decision's text: a leading "The" may be lower case ("cede the Bleaks")."""
    body = name_body(name)
    if name.startswith("The "):
        body = "[Tt]he " + name_body(name[4:])
    return re.compile(r"(?<![\w'’-])" + body + r"(?![\w'’-])")


def decision_index(regions: dict) -> list[tuple[re.Pattern, str, str | None]]:
    """(pattern, territory, region or None) for every territory, region and distinctive town or landmark, longest
    name first, so "Turan Flats" is found before the town of Turan could be."""
    from .geometry import extra_territories
    idx = [(t, t, None) for t in regions if not t.startswith("_")]
    idx += [(r["name"], t, r["name"]) for t, rs in regions.items() for r in rs]
    places = json.loads((MAP_DIR / "places.json").read_text()) if (MAP_DIR / "places.json").exists() else {}
    seen = collections.Counter(p["n"] for v in places.values() for p in v["places"])
    taken = {n for n, _, _ in idx}
    for t, v in places.items():
        for p in v["places"]:
            n = p["n"]
            if seen[n] > 1 or n in taken or n in COMMON_WORDS or t not in regions:
                continue  # used for two places, or already a territory or region name, or an ordinary word
            idx.append((n, t, p["r"] if any(r["name"] == p["r"] for r in regions[t]) else None))
    for t in extra_territories():
        if t not in regions:
            idx.append((t, t, None))
    idx.sort(key=lambda x: -len(x[0]))
    return [(decision_rx(n), t, r) for n, t, r in idx]


def decision_places(text: str, index) -> list[tuple[str, str | None]]:
    """The places a decision's text names, each name counted once (a longer name hides the shorter ones inside it)."""
    found = []
    for rx, t, r in index:
        hit = None
        for m in rx.finditer(text):
            before = text[max(0, m.start() - 24):m.start()]
            if re.search(r"(?i)\bsenators?\s+(?:for\s+|of\s+)?(?:the\s+)?$", before):
                continue  # "Senator for the Barrens" is who, not where
            hit = m
            break
        if hit:
            found.append((t, r))
            text = rx.sub(" ", text)
    return found


def build_events() -> dict:
    pages = read_json(DATA / "pages.json")
    terr = territory_polygons()
    regions = territory_regions()
    path_to_terr = {pages[t]["path"]: t for t in terr if t in pages}
    anchors = {t: {r["anchor"]: r["name"] for r in rs} for t, rs in regions.items()}
    from .geometry import extra_territories
    extras = extra_territories()
    # Names to look for in the text: every territory on the map, and each territory's regions.
    tnames = sorted([t for t in terr if not t.startswith("_")], key=len, reverse=True)
    t_rx = {t: name_rx(t) for t in tnames}
    r_rx = {t: {r["name"]: name_rx(r["name"]) for r in rs} for t, rs in regions.items()}
    for t, extra in extras.items():
        r_rx[t] = {n: re.compile(rx) for n, rx in (extra.get("region_match") or {}).items()}
    # Text that names a territory without being about it: who proposed a motion, who donated to a
    # great work, senators' titles, and people's names ("Otmar van Holberg", "Antonio var Tassato").
    not_about = [
        re.compile(r"(?im)^.*\b(proposed|seconded|provided by|withdrawn by)\b.*$"),
        re.compile(r"(?i)\bsenators?\s+(?:for\s+|of\s+)?(?=[A-Z])"),
        re.compile(r"(?<![\w'’-])(?:(?i:von|van|vun|de|di|da|del|della|du|var)|i)\s+(?=[A-Z])"),
    ]
    surname = re.compile(r"(?<![\w'’-])(?:(?i:von|van|vun|de|di|da|del|della|du|var)|i)\s+$")
    senator = re.compile(r"(?i)\bsenators?\s+(?:for\s+|of\s+)?$")
    # Lists of who holds which title name every territory as a constituency: link-based places only.
    rosters = re.compile(r"(?i)elections|imperial titles|roll of honou?r|senate sessions|judgements|"
                         r"\bsessions\b|\bvotes?\b|ballot")
    dated = {title: info for title, info in pages.items() if info["ns"] != 14 and info["event"]}
    texts = {title: re.sub(r"(?m)^Categories:.*$", "", not_about[0].sub("", plain(page_body(info))))
             for title, info in dated.items()}
    # Region names that usually mean something else ("Terunael" is mostly the ancient Navarr nation, not
    # the region of Brocéliande): across the dated pages, most mentions come without the territory.
    flat = lambda n: n.replace("’", "'")
    every = sorted({flat(r) for rxs in r_rx.values() for r in rxs}, key=len, reverse=True)
    any_region = re.compile(r"(?<![\w'’-])(" + "|".join(name_body(r) for r in every) + r")(?![\w'’-])")
    said = {title: {flat(m.group(1)) for m in any_region.finditer(x)} for title, x in texts.items()}
    ambiguous = set()
    for t, rxs in r_rx.items():
        if t not in t_rx:
            continue
        for region in rxs:
            hits = [title for title, names in said.items() if flat(region) in names]
            if len(hits) >= 8 and sum(1 for title in hits if t_rx[t].search(texts[title])) < 0.6 * len(hits):
                ambiguous.add((t, region))
    print("ambiguous region names:", sorted(ambiguous))
    counts = collections.Counter()
    counts["ambiguous region names"] = len(ambiguous)
    dindex = decision_index(regions)
    events = []
    for title, info in dated.items():
        body = page_body(info)
        here = os.path.dirname(info["path"])
        places: dict[str, set] = {}
        sections: dict[str, set] = {}  # for pages of decisions: territory -> the decisions that name it
        if SECTIONED.search(title):
            for head, sec in decision_sections(body):
                for t, r in decision_places(sec, dindex):
                    places.setdefault(t, set())
                    if r:
                        places[t].add(r)
                    sections.setdefault(t, set()).add(head)
        for target, frag in LINK.findall(body):
            t = path_to_terr.get(os.path.normpath(os.path.join(here, target)))
            if not t:
                continue
            places.setdefault(t, set())
            if frag and frag in anchors.get(t, {}):
                places[t].add(anchors[t][frag])
        for t, extra in extras.items():  # territories with no wiki page are matched by name
            if extra.get("match") and re.search(extra["match"], body):
                places.setdefault(t, set())
        # Places named in the text but not linked. Sponsor lines ("Proposed by Holberg, seconded by Karsk")
        # name who brought a motion, not where it happens, so they don't count.
        text = texts[title]

        def named(rx):
            for m in rx.finditer(text):
                before = text[max(0, m.start() - 20):m.start()]
                if not surname.search(before) and not senator.search(before):
                    return True
            return False

        if not rosters.search(title):
            for t, rx in t_rx.items():
                if t not in places and named(rx):
                    places.setdefault(t, set())
        for t in list(places):
            for region, rx in r_rx.get(t, {}).items():
                if (t, region) in ambiguous:  # only where the same sentence names the territory too
                    if any(rx.search(x) and t_rx[t].search(x) for x in re.split(r"(?<=[.!?])\s+|\n+", text)):
                        places[t].add(region)
                elif named(rx):
                    places[t].add(region)
        if not places:
            counts["dated pages with no place"] += 1
            continue
        cats = set(info["categories"])
        kind = next((label for label, cs in TYPES if cs & cats), "Other")
        events.append({
            "title": title, "event": info["event"], "type": kind, "class": info["class"],
            "places": {t: sorted(rs) for t, rs in sorted(places.items())},
            **({"sections": {t: sorted(hs) for t, hs in sorted(sections.items())}} if sections else {}),
            "roundup": len(places) > 10,
            "excerpt": first_sentence(body),
            "path": "../wiki/" + info["path"], "source": info["source"],
        })
        counts[kind] += 1
    events.sort(key=lambda e: (event_key(e["event"]), e["type"], e["title"]))

    # Older history: sentences in territory pages that mention a year before play began.
    history = []
    for t in terr:
        if t not in pages:
            continue
        body = page_body(pages[t])
        for sec in re.findall(r"^## (?:Overview|Recent History)\n(.*?)(?=^## |\Z)", body, re.M | re.S):
            for sent in re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", plain(sec))):
                years = [(int(y), era) for y, era in YEAR.findall(sent)]
                if not years or len(sent) < 30:
                    continue
                y, era = years[0]
                year = -y if era == "BE" else y
                if year >= 376:
                    continue
                text = re.sub(r"[*_`]", "", sent).strip()
                history.append({"year": year, "territory": t,
                                "text": text if len(text) <= 260 else text[:259].rsplit(" ", 1)[0] + "…",
                                "path": "../wiki/" + pages[t]["path"], "source": pages[t]["source"]})
    history.sort(key=lambda h: (h["year"], h["territory"]))
    seasons = sorted({e["event"] for e in events}, key=event_key)
    return {"events": events, "history": history, "seasons": seasons, "counts": dict(counts),
            "real": real_events(seasons, pages)}


if __name__ == "__main__":
    data = build_events()
    (MAP_DIR / "events.json").write_text(json.dumps(data, ensure_ascii=False))
    print("events:", len(data["events"]), "| seasons:", len(data["seasons"]), data["seasons"][0], "->", data["seasons"][-1])
    print("by type:", data["counts"])
    print("older history entries:", len(data["history"]), "| years", data["history"][0]["year"], "to", data["history"][-1]["year"])
    with_regions = sum(1 for e in data["events"] if any(e["places"].values()))
    print("events naming a region:", with_regions, "| roundups:", sum(e["roundup"] for e in data["events"]))
    per = collections.Counter(t for e in data["events"] for t in e["places"])
    print("territories with events:", len(per), "| busiest:", per.most_common(6), "| quietest:", per.most_common()[-4:])

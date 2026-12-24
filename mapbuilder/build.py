"""Assemble map/data.json and the page (standalone map/index.html plus an artifact copy)."""
from __future__ import annotations

import collections
import itertools
import json
import re
import sys

import cv2
import numpy as np

from scraper.common import DATA, ROOT, read_json

from . import coverage, frontiers, water
from .events import BREAK_BEFORE, SPELT  # SPELT: another spelling the wiki uses for a region
from .geometry import MAP_DIR, extra_territories, map_features, territory_polygons

SEAS = {"Bay of Catazar", "Sea of Snow", "The Semmerlak"}
IMPERIAL = ["Dawn", "Highguard", "Imperial Orcs", "Navarr", "The Brass Coast", "The League", "The Marches",
            "Urizen", "Varushka", "Wintermark"]
BARBARIAN = ["Jotun", "Druj", "Grendel", "Thule"]
BARBARIAN_OTHER = {"Lasambrian orcs", "Barrens orcs", "Great Forest Orcs"}  # barbarian orc bands with no colour of their own


def control_files():
    """Campaign-report readings in map/control_raw/, oldest first. territories.json (territory pages)
    and meta.json are handled separately; later files are named after the season they start at."""
    files = [f for f in (MAP_DIR / "control_raw").glob("*.json") if f.stem not in ("territories", "meta", "not_fighting", "fought_elsewhere")]
    return sorted(files, key=lambda f: (len(f.stem) > 1, f.stem))


# Physical features the wiki's map draws inside a territory, shown on the map from when they appeared.
FEATURES = {
    "The Great Sinkhole": {
        "from": "381YE Summer", "source": "Rocks and gravel", "aka": "Lorenzo's Deep Pockets",
        "note": ("A pit about seven hundred feet deep, with a lake at the bottom, that opened in 381YE where "
                 "Miaren, Temeschwar, Upwold and Hahnmark met. Ancient mine workings and caverns open off its "
                 "walls, and armies cannot march across it between Miaren and Hahnmark. The Imperial title "
                 "Delver of the Depths looks after it."),
        "title": "Delver of the Depths",
    },
}


def side_of(holder):
    if holder in IMPERIAL or holder == "The Empire":
        return "imp"
    if holder in BARBARIAN or holder in BARBARIAN_OTHER:
        return "barb"
    return None
SLOTS = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"]
# sRGB values of the categorical slots (light theme), used only to keep neighbours apart
SLOT_RGB = {"s1": "257de0", "s2": "f47230", "s3": "00b894", "s4": "f2a600", "s5": "ee7fac", "s6": "008a17",
            "s7": "6a4ce2", "s8": "ec4647"}
ALIASES = {
    "the jotun": "Jotun", "jotun": "Jotun", "the druj": "Druj", "druj": "Druj", "the grendel": "Grendel",
    "grendel": "Grendel", "the thule": "Thule", "thule": "Thule", "brass coast": "The Brass Coast",
    "the brass coast": "The Brass Coast", "league": "The League", "the league": "The League",
    "marches": "The Marches", "the marches": "The Marches", "imperial orcs": "Imperial Orcs",
    "the imperial orcs": "Imperial Orcs", "vallorn": "Vallorn", "the vallorn": "Vallorn",
    "beoraidh (neutral city-state)": "Beoraidh", "beoraidh (city-state)": "Beoraidh",
    "nesustak forest rebels": "Sarangrave rebels", "llofir (eternal)": "Llofir",
}
# colours the wiki's own maps use for each power, taken when no neighbour already has them
PREFERRED = {"Navarr": "s6", "The League": "s4", "The Brass Coast": "s2", "Dawn": "s1", "Wintermark": "s3",
             "Varushka": "s8", "Urizen": "s7", "Highguard": "s5", "Druj": "s5", "Jotun": "s8", "Grendel": "s3",
             "Thule": "s7"}
EMPIRE_WORDS = {"the empire", "empire", "imperial", "imperials", "the imperials"}


def canon(name, nation=None):
    """Normalise a holder name; a bare 'the Empire' becomes the territory's own nation."""
    if not name:
        return None
    key = re.sub(r"\s+", " ", str(name)).strip()
    low = key.lower()
    if low in EMPIRE_WORDS:
        return nation if nation in IMPERIAL else "The Empire"
    for n in IMPERIAL + BARBARIAN:
        if low == n.lower():
            return n
    if low in ALIASES:
        return ALIASES[low]
    for n in BARBARIAN:  # "Jotun (Hierro clan)" and the like
        if re.match(rf"(the )?{n.lower()}\b", low):
            return n
    if low == "unknown":
        return "Unknown"
    if re.match(r"(none|nobody|no one|unclaimed|uninhabited|uncontrolled|contested|disputed|neutral)\b", low):
        return "Uncontrolled"
    return key[:1].upper() + key[1:]


def oklab(hexv):
    r, g, b = (int(hexv[i:i + 2], 16) / 255 for i in (0, 2, 4))
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (r, g, b)]
    l = (0.4122214708 * lin[0] + 0.5363325363 * lin[1] + 0.0514459929 * lin[2]) ** (1 / 3)
    m = (0.2119034982 * lin[0] + 0.6806995451 * lin[1] + 0.1073969566 * lin[2]) ** (1 / 3)
    s = (0.0883024619 * lin[0] + 0.2817188376 * lin[1] + 0.6299787005 * lin[2]) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def delta(a, b):
    return 100 * sum((x - y) ** 2 for x, y in zip(oklab(SLOT_RGB[a]), oklab(SLOT_RGB[b]))) ** 0.5


def adjacency(terr):
    """Pairs of territories whose outlines touch."""
    masks = {}
    for name, t in terr.items():
        m = np.zeros((1700, 1750), np.uint8)
        for poly in t["polys"]:
            cv2.fillPoly(m, [np.array(poly, np.int32)], 1)
        masks[name] = cv2.dilate(m, np.ones((7, 7), np.uint8))
    pairs = set()
    for a, b in itertools.combinations(sorted(masks), 2):
        if (masks[a] & masks[b]).any():
            pairs.add((a, b))
    return pairs


def centre_of(polys):
    polys = [[[int(round(x)), int(round(y))] for x, y in poly] for poly in polys]  # whole units for the grid
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    x0, y0 = min(xs), min(ys)
    m = np.zeros((max(ys) - y0 + 3, max(xs) - x0 + 3), np.uint8)
    for poly in polys:
        cv2.fillPoly(m, [np.array([[x - x0 + 1, y - y0 + 1] for x, y in poly], np.int32)], 1)
    dist = cv2.distanceTransform(m, cv2.DIST_L2, 5)  # the point deepest inside the outline
    y, x = np.unravel_index(int(np.argmax(dist)), dist.shape)
    return [float(x + x0 - 1), float(y + y0 - 1)], [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]


def assign_slots(holder_pairs, imperial_used, barbarian_used):
    """Give holders colour slots so that holders who border each other look different."""
    weight = collections.Counter(holder_pairs)
    slot = {}
    order = sorted(imperial_used, key=lambda n: -sum(w for (a, b), w in weight.items() if n in (a, b)))
    for group, pattern_after in ((order, 8), (sorted(barbarian_used), 0)):
        for i, n in enumerate(group):
            best, best_score = None, None
            for s in SLOTS:
                same = [o for o, (os_, _) in slot.items() if os_ == s]
                # never share a colour with a neighbour; prefer unused colours, then distance from neighbours
                clash = any(weight.get(tuple(sorted((n, o))), 0) for o in same)
                near = [delta(s, slot[o][0]) for o in slot if weight.get(tuple(sorted((n, o))), 0) and slot[o][0] != s]
                score = (not clash, PREFERRED.get(n) == s, -len(same), min(near) if near else 99)
                if best_score is None or score > best_score:
                    best, best_score = s, score
            slot[n] = (best, "dots" if (group is order and any(o for o in slot if slot[o][0] == best and o in imperial_used)) else None)
        if group is order:
            for n in order:  # the second Imperial nation on a colour carries dots
                pass
    for n in barbarian_used:
        slot[n] = (slot[n][0], "hatch")
    return slot


RENAMED = {("Madruga", "Siroc Plains"): "Siroc Bayou", ("Madruga", "Great Grasses"): "Quiet Grasses",
           ("Madruga", "Blightheart"): "Quiet Grasses"}
SEASON_RE = re.compile(r"(\d{3})YE (Spring|Summer|Autumn|Winter)")


def load_control(terr, regions, seasons, pages):
    """Merge the reading results in map/control_raw/ into start holders and dated changes.

    Flags on a change: "np" = shown in the history but not painted (a statement about the
    territory as a whole while its regions are split); "as" = a Senate assignment, which
    re-colours only regions already in Imperial hands.
    """
    raw = MAP_DIR / "control_raw"
    idx = {s: i for i, s in enumerate(seasons)}
    nation, imperial, start, changes, history, issues, now = {}, {}, {}, [], [], [], {}
    for name in terr:
        cats = pages.get(name, {}).get("categories", [])
        imp = [n for n in IMPERIAL if n in cats]
        barb = [n for n in BARBARIAN if n in cats]
        nation[name] = imp[0] if imp else (barb[0] if barb else None)
        imperial[name] = "Imperial Territory" in cats
        start[name] = nation[name] or "Unknown"
    for name, extra in extra_territories().items():
        start[name] = extra.get("holder", "Unknown")

    hist_path = MAP_DIR / "nation_history.json"
    nation_hist = {k: v for k, v in json.loads(hist_path.read_text()).items() if not k.startswith("_")} if hist_path.exists() else {}

    def nation_at(name, s):
        """The Imperial nation a territory belonged to at season index s (see map/nation_history.json)."""
        out = nation[name]
        for entry in nation_hist.get(name, []):
            if idx[entry["from"]] <= s:
                out = entry["nation"]
        return out
    ctl_nation_at = nation_at

    def region_of(name, region):
        region = RENAMED.get((name, region), region)
        return region if region in regions.get(name, []) else None

    tfile = raw / "territories.json"
    if tfile.exists():
        for t in json.loads(tfile.read_text()):
            name = t.get("territory")
            if name not in terr:
                issues.append(f"territory reader: unknown territory {name!r}")
                continue
            if t.get("nation") and canon(t["nation"]) not in ("Uncontrolled", "Unknown"):
                nation[name] = canon(t["nation"])
            if isinstance(t.get("imperial"), bool):
                imperial[name] = t["imperial"]
            last = len(seasons) - 1
            first = canon(t.get("holder_376"), nation_at(name, 0))
            if not first:  # the page gives no history: assume today's holder held it throughout
                first = canon(t.get("holder_now"), nation_at(name, last)) or start[name]
            start[name] = first
            now[name] = {"": canon(t.get("holder_now"), nation_at(name, last))}
            for r, hname in (t.get("regions_now") or {}).items():
                if region_of(name, r):
                    now[name][region_of(name, r)] = canon(hname, nation_at(name, last))
            for c in t.get("changes") or []:
                when = str(c.get("when") or "")
                m = SEASON_RE.search(when)
                y = re.search(r"(\d{1,3})\s?YE", when)
                region = region_of(name, c.get("region")) if c.get("region") else None
                if c.get("region") and not region:
                    issues.append(f"territory reader: unknown region {c['region']!r} in {name}")
                    continue
                at = idx.get(m.group(0)) if m and m.group(0) in idx else (
                    idx.get(f"{y.group(1)}YE Spring", 0) if y and int(y.group(1)) >= 376 else 0)
                entry = {"t": name, "r": region, "h": canon(c.get("holder"), nation_at(name, at)),
                         "ph": canon(c.get("previous_holder"), nation_at(name, max(at - 1, 0))),
                         "kind": c.get("kind") or "other", "note": c.get("note") or "",
                         "conf": c.get("confidence") or "medium", "src": name + " (territory page)",
                         "u": pages.get(name, {}).get("source"), "from": "territory page"}
                if not entry["h"]:
                    continue
                if m and m.group(0) in idx:
                    changes.append({**entry, "s": idx[m.group(0)]})
                elif y and int(y.group(1)) < 376:
                    where = f"{region}, {name}" if region else name
                    history.append({"y": int(y.group(1)), "t": name, "u": entry["u"],
                                    "tx": f"{where} passes to {entry['h']}. {entry['note']}".strip()})
                elif y and f"{y.group(1)}YE Spring" in idx:  # year known, season not: listed, not painted
                    changes.append({**entry, "s": idx[f"{y.group(1)}YE Spring"], "np": 1, "yo": 1, "conf": "low",
                                    "note": (entry["note"] + " Season within the year not stated.").strip()})
    for f in control_files():
        era = f.stem
        for c in json.loads(f.read_text()):
            name = c.get("territory")
            if name not in terr or c.get("event") not in idx:
                issues.append(f"era {era}: skipped {name!r} at {c.get('event')!r}")
                continue
            region = None
            if c.get("region"):
                region = region_of(name, c["region"])
                if not region:
                    issues.append(f"era {era}: unknown region {c['region']!r} in {name}")
                    continue
            src = c.get("source") or ""
            at = idx[c["event"]]
            holder = canon(c.get("holder"), nation_at(name, at))
            prev_holder = canon(c.get("previous_holder"), nation_at(name, max(at - 1, 0)))
            if not holder:
                continue
            changes.append({"t": name, "r": region, "h": holder, "ph": prev_holder, "s": idx[c["event"]],
                            "kind": c.get("kind") or "other", "note": c.get("note") or "",
                            "conf": c.get("confidence") or "medium", "src": src,
                            "u": pages.get(src, {}).get("source"), "from": "winds of war",
                            **({"hand": 1} if era == "corrections" else {})})
    for c in changes:
        note = c["note"].lower()
        if c["kind"] == "status" and c["h"] == "Unknown":  # "controller unclear" adds nothing: keep the last known
            c["np"] = 1
        elif c["r"] is None and c["kind"] == "assigned":
            c["as"] = 1
        elif c["r"] is None and (note.startswith("territory control only") or note.startswith("territory-level only")):
            c["np"] = 1
    # the campaign reports are the primary record; drop territory-page entries they already cover
    primary = collections.defaultdict(list)
    for c in changes:
        if c["from"] == "winds of war":
            primary[(c["t"], c["r"], c["h"])].append(c["s"])
    changes = [c for c in changes if c["from"] == "winds of war"
               or not any(abs(c["s"] - s) <= 4 for s in primary.get((c["t"], c["r"], c["h"]), []))]
    changes.sort(key=lambda c: (c["s"], c["r"] is not None, c["from"] == "winds of war", c["kind"] != "status"))
    return {"nation": nation, "nation_at": nation_at, "imperial": imperial, "start": start, "startRegions": {},
            "changes": changes, "history": history, "now": now, "issues": issues,
            "nation_hist": nation_hist}


def start_regions(terr, regions, seasons, ctl):
    """Starting holder per region, taken from its first region-specific report.

    A change states who held the region before it; a plain statement of who holds it says the same
    for the time before it. Used only where no earlier painted change touches that territory, so it
    never contradicts the record.
    """
    idx = {s: i for i, s in enumerate(seasons)}
    raw = []
    for f in control_files():
        raw += [c for c in json.loads(f.read_text()) if c.get("event") in idx]
    # territory pages' dated region records count too ("the last Highborn-held regions fell in 377YE")
    raw += [{"event": seasons[c["s"]], "territory": c["t"], "region": c["r"], "holder": c["h"],
             "previous_holder": c.get("ph"), "kind": c["kind"], "_canon": True}
            for c in ctl["changes"] if c.get("from") == "territory page" and c["r"] and not c.get("np")]
    raw.sort(key=lambda c: idx[c["event"]])
    first_touch = {}  # earliest painted entry that touches a region: its own, or a whole-territory change
    for c in ctl["changes"]:
        if c.get("np"):
            continue
        targets = [c["r"]] if c["r"] else ([] if c["kind"] == "status" else regions.get(c["t"], []))
        for r in targets:
            first_touch[(c["t"], r)] = min(first_touch.get((c["t"], r), 99), c["s"])
    out, seen = {}, set()
    for c in raw:
        t, r = c.get("territory"), c.get("region")
        if not r or t not in terr or (t, r) in seen:
            continue
        r = RENAMED.get((t, r), r)
        if r not in regions.get(t, []):
            continue
        seen.add((t, r))
        before = c.get("holder") if c.get("kind") == "status" else c.get("previous_holder")
        h = (before if c.get("_canon") else canon(before, ctl["nation_at"](t, max(idx[c["event"]] - 1, 0)))) if before else None
        if not h or "unspecified" in h.lower() or h == "Unknown":
            continue
        # a status or change only speaks for the time before it if nothing earlier touched the territory
        if first_touch.get((t, r), 99) < idx[c["event"]]:
            continue
        out.setdefault(t, {})[r] = h  # recorded even when equal to the territory's, so loose statements skip it
    return out


def timeline(state):
    """{territory: {region or "": [[season index, holder], ...]}}: only the seasons where the holder changes."""
    out = {}
    for t, rows in state.items():
        out[t] = {}
        for r, v in rows.items():
            runs = []
            for i, h in enumerate(v):
                h = "unknown" if h == "Unknown" else h
                if not runs or runs[-1][1] != h:
                    runs.append([i, h])
            out[t][r] = runs
    return out


NO_LINK = {"Anvil"}  # named everywhere as the place the events are held, not as a spot to look at


# Towns and a river whose names are also people's: "Gancio di Catazar", "Marcus Endsmeet", "Seren Embercast".
SHARED = {"Gancio", "Kosti", "Emrys", "Holt", "Trivento", "Seren", "Endsmeet", "Stormspire", "Cevia", "Ashill", "Stockland"}
OF_PEOPLE = {"Ashill", "Endsmeet", "Stormspire"}  # and used after "of": Friar Duncan of Ashill


def unnamed(events_src, summaries):
    """Places an event is filed under that its page doesn't name, as its own line there says ("Mentioned in passing:
    Morrow is not named; ...") and the page bears out, or that are only part of a person's or a building's name
    ("appears only in the name of Richard of Holberg"), {title: [[territory], [territory, region], ...]}. The page
    leaves them off the event and its counts; the summariser still gets them. An event always keeps one place."""
    out = {}
    for e in events_src:
        f, x = ROOT / "wiki" / e["path"], summaries.get(e["title"]) or {}
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8").replace("’", "'")
        def off(kind, key, name):
            line = (x.get(kind) or {}).get(key) or {}
            names = [name] + [a for a, r in SPELT.items() if r == name]
            if line.get("p") and NAME_ONLY.search(line.get("t", "")):
                return True
            return bool(line.get("p") and UNNAMED.search(line.get("t", ""))) and not any(
                re.search(r"(?<![\w-])" + re.escape(n.replace("’", "'").removeprefix("The ")) + r"(?![\w-])", text, re.I) for n in names)
        gone = []
        for t, rs in e["places"].items():
            rgone = [r for r in rs if off("r", f"{t}/{r}", r)]
            if len(rgone) == len(rs) and off("t", t, t):
                gone.append([t])
            else:
                gone += [[t, r] for r in rgone]
        if gone and sum(len(g) == 1 for g in gone) < len(e["places"]):
            out[e["title"]] = gone
    return out


UNNAMED = re.compile(r"\bnot (?:directly |actually |itself |specifically )?(?:named|mentioned)\b|isn['’]t named|doesn['’]t name|"
                     r"does not (?:name|mention)|never (?:named|mentioned)", re.I)


NAME_ONLY = re.compile(r"only (?:in|as part of|within|through) (?:the |a |an )?(?:\w+ ){0,2}names?\b|name only appears in the title of \w+ \w+['’]s herald|"
                       r"only (?:in|as) (?:the|a) title of the eternal|not the (?:territory|region) itself", re.I)


def a_person(name, text, start, end):
    """Whether this use of a shared name is someone's, not the place."""
    if name not in SHARED:
        return False
    a, b = text[max(0, start - 30):start], text[end:end + 24]
    if name == "Gancio":  # the river is "the Gancio" or "the Gancio river"; alone, it is the Master of the Mint
        return not re.search(r"\b([Tt]he|[Rr]iver) $", a) or bool(re.match(r" (di|[A-Z])", b))
    if name == "Holt" and re.match(r" of ", b) or name == "Holt" and re.search(r"\bthe $", a):
        return True  # the Holt of the Oak and the Holt of the Mudchurner are other places
    if re.match(r"(['’]s)? (di|von|van|de|i|Vi)\b", b) or re.match(r" [A-Z][a-z]+", b) or re.match(r" ?\|", b) and re.search(r"\| ?$", a):
        return True
    if re.search(r"\b([Dd]i|[Vv]on|van|i) $", a) or name in OF_PEOPLE and re.search(r"[A-Z][\w’']+ of $", a):
        return True
    return bool(re.search(r"(?<!\. )\b(?!(?:River|The|In|At|To|From|New|And|For|Of|With)\b)[A-Z][a-zà-ÿ’']+ $", a))


def town_links(territories, holders, events_src=()):
    """Mark the towns whose name in text should not become a link ("nl": the reason).

    - "place": the name is also a territory, region or nation, whose own link wins;
    - "twice": more than one place has the name;
    - "word": an ordinary word (one word that the wiki's text also writes in lower case, e.g. "exile", "sanctuary");
    - "event": Anvil, named everywhere as where the events are held.
    """
    places = {t["name"] for t in territories} | {r["name"] for t in territories for r in t["regions"]} \
        | {h["id"] for h in holders} | {h["name"] for h in holders}
    count = collections.Counter(p["n"] for t in territories for r in t["regions"] for p in r.get("towns", []))
    singles = {p["n"].lower() for t in territories for r in t["regions"] for p in r.get("towns", []) if " " not in p["n"]}
    lower = collections.Counter()
    if singles:
        for f in (ROOT / "wiki").rglob("*.md"):
            text = f.read_text(encoding="utf-8").split("\n---\n", 1)[-1]  # not the front matter
            text = re.sub(r"\]\([^)]*\)|https?://\S+|#[\w-]+", " ", text)  # nor link addresses and anchors
            for w in re.findall(r"(?<![\w'’/.-])([a-z][a-z'’-]+)(?![\w'’/-])", text):
                if w in singles:
                    lower[w] += 1
    skipped = collections.Counter()
    for t in territories:
        for r in t["regions"]:
            for p in r.get("towns", []):
                why = ("place" if p["n"] in places else "event" if p["n"] in NO_LINK else "twice" if count[p["n"]] > 1
                       else "word" if " " not in p["n"] and lower[p["n"].lower()] >= 5 else "")
                if why:
                    p["nl"] = why; skipped[why] += 1
    # The events whose pages name each linked town ("ev": event indices). Longest names first, so "Graven Rock"
    # is not also counted as "Graven".
    linked = {p["n"]: p for t in territories for r in t["regions"] for p in r.get("towns", []) if not p.get("nl")}
    for n in SHARED & set(linked):
        linked[n]["sh"] = 1  # the page leaves "Gancio di Catazar" alone too
    if linked and events_src:
        # (a region's other spelling is matched first, and then counted for nothing, so "Graven March" isn't Graven)
        rx = re.compile(r"(?<![\w'’-])(" + "|".join(re.escape(x).replace("'", "['’]")
                                                for x in sorted([*linked, *SPELT], key=len, reverse=True)) + r")(?![\w'’-])")
        norm = {x.replace("’", "'"): x for x in linked}
        for i, e in enumerate(events_src):
            f = ROOT / "wiki" / e["path"]
            if not f.exists():
                continue
            text = re.sub(r"\]\([^)]*\)", "]", f.read_text(encoding="utf-8").split("\n---\n", 1)[-1])
            text = text.replace("*", "").replace("[", "").replace("]", "")
            for m, k in collections.Counter(x[1].replace("’", "'") for x in rx.finditer(text)
                                            if not a_person(x[1], text, x.start(), x.end())).items():
                if norm.get(m) not in linked:
                    continue
                linked[norm[m]].setdefault("ev", []).append((bool(e.get("roundup")) or e.get("type") == "Other", -k, i))
        # events about the place first (not round-ups like elections or judgement lists, most mentions first),
        # newest first among equals; the page keeps this order
        for p in linked.values():
            if p.get("ev"):
                p["ev"] = [i for _, _, i in sorted(p["ev"], key=lambda x: (x[0], x[1], -x[2]))]
    n = sum(count.values())
    if n:
        print(f"towns: {n} named places | {n - sum(skipped.values())} linked in text | not linked: {dict(skipped)} | "
              f"{sum(1 for p in linked.values() if p.get('ev'))} named in events")


def apply_changes(terr, regions, seasons, ctl):
    """Holder of every region (and "" for the territory as a whole) at every season."""
    imperial = set(IMPERIAL) | {"The Empire"}
    sr = ctl.get("startRegions") or {}
    state = {t: {r: [sr.get(t, {}).get(r, ctl["start"][t])] * len(seasons) for r in ([""] + regions.get(t, []))} for t in terr}
    for c in ctl["changes"]:
        if c.get("np"):
            continue
        rows = state[c["t"]]
        own = sr.get(c["t"], {})
        for r in ([c["r"]] if c["r"] else list(rows)):
            if r not in rows or (c.get("as") and rows[r][c["s"]] not in imperial):
                continue
            if not c["r"] and c["kind"] == "status" and r in own:  # a loose whole-territory statement
                continue                                         # does not override a region's own record
            for i in range(c["s"], len(seasons)):
                rows[r][i] = c["h"]
    # Continuity: when a region's own reports give the same holder before and after a stretch, and nothing
    # specific to that region says otherwise in between, a vague whole-territory statement in that stretch
    # did not change it.
    own = collections.defaultdict(list)
    for c in ctl["changes"]:
        if c["r"] and not c.get("np"):
            own[(c["t"], c["r"])].append(c)
    for (t, r), recs in own.items():
        recs.sort(key=lambda c: c["s"])
        for a, b in zip(recs, recs[1:]):
            held_before_b = b["h"] if b["kind"] == "status" else b.get("ph")
            if a["h"] and held_before_b == a["h"] and b["s"] > a["s"]:
                for i in range(a["s"], b["s"]):
                    state[t][r][i] = a["h"]
    # Handover: when the Senate gives a territory to a nation (map/nation_history.json), the regions the
    # Empire already holds there become that nation's from that season.
    idx = {x: i for i, x in enumerate(seasons)}
    for t, entries in ctl.get("nation_hist", {}).items():
        for e in entries:
            f = idx[e["from"]]
            if not e["nation"] or f == 0 or t not in state:
                continue
            before = {"The Empire", ctl["nation_at"](t, f - 1)}
            for r, row in state[t].items():
                # up to the region's next own report, which says for itself who holds it
                stop = min([c["s"] for c in own.get((t, r), []) if c["s"] >= f] + [len(seasons)])
                for i in range(f, stop):
                    if row[i] in before:
                        row[i] = e["nation"]
    return state


# The archive's markdown on GitHub. Archive links must be absolute: the published site holds only map/,
# so a relative "../wiki/..." link would resolve against the site's own domain and break.
ARCHIVE_BASE = "https://github.com/Joeb1603/Anvil/blob/main/"


def archive_url(rel_path):
    from urllib.parse import quote
    path = rel_path[3:] if rel_path.startswith("../") else rel_path
    return ARCHIVE_BASE + quote(path)


def build(archive_links=True):
    pages = read_json(DATA / "pages.json")
    manifest = read_json(DATA / "manifest.json")
    terr = territory_polygons()
    # the Sea of Snow is reshaped from the community map's coasts (mapbuilder/coast.py): the Tactical outline is a
    # rough wedge running off the top of the map
    _w = json.loads((MAP_DIR / "world.json").read_text()) if (MAP_DIR / "world.json").exists() else {}
    for _n, _ps in (_w.get("seaterr") or {}).items():
        if _n in terr and _ps:
            terr[_n]["polys"] = _ps
    shapes = json.loads((MAP_DIR / "region_shapes.json").read_text())
    ev = json.loads((MAP_DIR / "events.json").read_text())
    seasons = ev["seasons"]
    regions = {t: list(cs) for t, cs in shapes.items()}
    ctl = load_control(terr, regions, seasons, pages)
    ctl["startRegions"] = start_regions(terr, regions, seasons, ctl)
    ctl["state"] = apply_changes(terr, regions, seasons, ctl)
    ctl["reconciled"] = reconcile(ctl, regions, seasons, pages)
    ctl["changes"] += ctl["reconciled"]

    state = apply_changes(terr, regions, seasons, ctl)
    pairs = adjacency(terr)
    used = collections.Counter(h for t in terr if t not in SEAS for hs in state[t].values() for h in hs)
    holder_pairs = []
    for a, b in pairs:
        if a in SEAS or b in SEAS:
            continue
        for i in range(len(seasons)):
            for ha in {hs[i] for hs in state[a].values()}:
                for hb in {hs[i] for hs in state[b].values()}:
                    if ha != hb:
                        holder_pairs.append(tuple(sorted((ha, hb))))
    for t in terr:  # holders sharing a territory are neighbours too
        for i in range(len(seasons)):
            hs = sorted({v[i] for v in state[t].values()})
            holder_pairs += list(itertools.combinations(hs, 2))
    imp_used = [n for n in IMPERIAL if used[n]]
    barb_used = [n for n in BARBARIAN if used[n]]
    slots = assign_slots(holder_pairs, imp_used, barb_used)
    seen_slot = set()
    holders = []
    for n in imp_used:
        s, _ = slots[n]
        holders.append({"id": n, "name": n, "group": "Imperial nations", "slot": s, "pattern": "dots" if s in seen_slot else None})
        seen_slot.add(s)
    for n in barb_used:
        holders.append({"id": n, "name": n, "group": "Barbarian powers", "slot": slots[n][0], "pattern": "hatch"})
    if used["The Empire"]:
        holders.append({"id": "The Empire", "name": "The Empire (no nation assigned)", "group": "Imperial nations",
                        "slot": "n1", "pattern": "dots"})
    others = [h for h in used if h not in IMPERIAL and h not in BARBARIAN and h not in ("Unknown", "The Empire")]
    for k, n in enumerate(sorted(others, key=lambda h: -used[h])):
        holders.append({"id": n, "name": n, "group": "Barbarian powers" if n in BARBARIAN_OTHER else "Others",
                        "slot": "n1", "pattern": "hatch" if k % 2 == 0 else "dots"})
    holders.append({"id": "unknown", "name": "Unknown", "group": "Others", "slot": "n2", "pattern": None})
    # Keep every holder's colour stable across rebuilds: reuse map/holder_colours.json, add new holders to it.
    lock_path = MAP_DIR / "holder_colours.json"
    lock = json.loads(lock_path.read_text()) if lock_path.exists() else {}
    # colours of their own for the holders that matter on the map, so only minor foreign powers are grey
    # Imperial nations are solid colours; everyone else (barbarians, foreign powers) is hatched. Imperial
    # Orcs and Urizen get colours of their own (s9, s10) rather than sharing one with a dot pattern.
    # every Imperial nation and the four barbarian powers have a colour of their own (variables in template.html,
    # chosen for each nation's character and kept well apart from its neighbours, including for colour-blind eyes)
    special = {"Vallorn": ["vallorn", "hatch"], "Uncontrolled": ["free", None], "The Empire": ["emp", None],
               "Dawn": ["dawn", None], "Highguard": ["highguard", None], "Imperial Orcs": ["orcs", None], "Navarr": ["navarr", None],
               "The Brass Coast": ["brass", None], "The League": ["league", None], "The Marches": ["marches", None],
               "Urizen": ["urizen", None], "Varushka": ["varushka", None], "Wintermark": ["wintermark", None],
               "Jotun": ["jotun", "hatch"], "Thule": ["thule", "hatch"], "Grendel": ["grendel", "hatch"], "Druj": ["druj", "hatch"]}
    for hd in holders:
        if hd["id"] in special:
            lock[hd["id"]] = special[hd["id"]]
        if hd["id"] in lock:
            hd["slot"], hd["pattern"] = lock[hd["id"]]
        if hd["group"] != "Imperial nations" and hd["id"] not in ("Uncontrolled", "unknown"):
            hd["pattern"] = "hatch"
            lock[hd["id"]] = [hd["slot"], "hatch"]
        else:
            lock[hd["id"]] = [hd["slot"], hd["pattern"]]
    lock_path.write_text(json.dumps(lock, indent=1, ensure_ascii=False) + "\n")
    fix = lambda h: "unknown" if h == "Unknown" else h

    # territory colours for the by-territory view: neighbours never share one
    tslot, graph = {}, collections.defaultdict(set)
    for a, b in pairs:
        graph[a].add(b)
        graph[b].add(a)
    for t in sorted(terr, key=lambda n: -len(graph[n])):
        taken = {tslot[n] for n in graph[t] if n in tslot}
        free = [s for s in SLOTS if s not in taken] or SLOTS
        tslot[t] = min(free, key=lambda s: sum(1 for v in tslot.values() if v == s))

    territories = []
    extras = extra_territories()
    sidx0 = {s: i for i, s in enumerate(seasons)}
    for name, t in sorted(terr.items()):
        centre, bbox = centre_of(t["polys"])
        info = pages.get(name, {})
        extra = extras.get(name)
        if extra:  # no wiki page of its own: link to the report that introduces it
            info = {"source": pages.get(extra.get("source"), {}).get("source")}
        territories.append({
            "name": name, "polys": t["polys"], "centre": centre, "bbox": bbox, "sea": name in SEAS,
            "nation": ctl["nation"].get(name), "imperial": ctl["imperial"].get(name, False), "tslot": tslot[name],
            "u": info.get("source"),
            "approx": bool(extra), "note": extra.get("note") if extra else None,
            "log": [{"s": sidx0[x["season"]], "r": x.get("region"), "tx": x["text"], "src": x["source"],
                     "u": pages.get(x["source"], {}).get("source")} for x in (extra or {}).get("log", [])],
            "regions": [{"name": r, "polys": c["polys"], "centre": c["centre"], "placed": c["placed"]}
                        for r, c in shapes.get(name, {}).items()],
        })
    sidx = {s: i for i, s in enumerate(seasons)}
    events = [{"ti": e["title"], "s": sidx[e["event"]], "ty": e["type"], "pl": e["places"], "ex": e["excerpt"],
               "u": e["source"]} for e in ev["events"]]
    sp = MAP_DIR / "summaries.json"
    off = unnamed(ev["events"], json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {})
    for e in events:
        if e["ti"] in off:
            e["un"] = off[e["ti"]]
    history = [{"y": h["year"], "t": h["territory"], "tx": h["text"], "u": h["source"]} for h in ev["history"]] + ctl["history"]
    history.sort(key=lambda h: (h["y"], h["t"]))
    xs = [p[0] for t in terr.values() for poly in t["polys"] for p in poly]
    ys = [p[1] for t in terr.values() for poly in t["polys"] for p in poly]
    view = [min(xs) - 20, min(ys) - 20, max(xs) - min(xs) + 40, max(ys) - min(ys) + 40]
    front, nlabels = frontiers.compute(terr, shapes, state, seasons, SEAS, side_of, view,
                                       lambda h: None if h in ("Unknown", "Uncontrolled") else h)
    orders = army_orders(seasons, set(terr), regions)
    unfought(ctl["changes"])
    data_contested = contested(state, seasons, ev["events"], ctl["changes"], orders, regions)
    data_sent = armies_sent(seasons, ev["events"], orders)
    data_quiet = {}
    for x in not_fighting_list():
        if x.get("listed"):
            data_quiet.setdefault(seasons.index(x["event"]), []).append(x["territory"])
    for i in sorted(data_sent):
        if i < len(seasons) - 1:
            print(f"  armies sent but never reported in {seasons[i]}: {', '.join(sorted(data_sent[i]))}")
    # ---- one clean set of shapes for all the land, in two eras around the Great Sinkhole
    feat_geo = map_features()
    pit_info = feat_geo.get("The Great Sinkhole")
    pit = coverage._poly(pit_info["polys"]) if pit_info else None
    pit_s = sidx[FEATURES["The Great Sinkhole"]["from"]] if pit is not None else 0
    cov = coverage.build(terr, shapes, SEAS, pit)
    for tt in territories:
        if tt["sea"]:
            continue
        keys = [(tt["name"], r["name"]) for r in tt["regions"]] or [(tt["name"], "")]
        tt["polys"] = coverage.rings(coverage.union(cov["after"][k] for k in keys))
        for r in tt["regions"]:
            g = cov["after"][(tt["name"], r["name"])]
            r["polys"] = coverage.rings(g)
            if not g.is_empty and not g.contains(shapely_point(r["centre"])):  # e.g. a centre that fell in the pit
                lp = polylabel_of(g)
                r["centre"] = [round(lp.x, 1), round(lp.y, 1)]
    # one outline round each season's whole hatched area (neighbouring regions merged), drawn dashed on the map
    fight_edge = {}
    for i in range(len(seasons)):
        parts = [cov["after"][(t, r)] for t, rs in data_contested.items() for r, v in rs.items() if i in v and (t, r) in cov["after"]]
        if parts:
            g = coverage.union(parts).buffer(0.6, join_style=2).buffer(-0.6, join_style=2).simplify(0.4)
            fight_edge[i] = coverage.rings(g)
    eras = {"split": pit_s, "cells": {}, "outlines": {}}
    for tt in territories:
        if tt["sea"]:
            continue
        keys = [(tt["name"], r["name"]) for r in tt["regions"]] or [(tt["name"], "")]
        changed = False
        for k in keys:
            b, a = coverage.rings(cov["before"][k]), coverage.rings(cov["after"][k])
            if b != a:
                eras["cells"][f"{k[0]}|{k[1]}"] = b; changed = True
        if changed:
            eras["outlines"][tt["name"]] = coverage.rings(coverage.union(cov["before"][k] for k in keys))
    # ---- each holder's outline, season by season, from the same shapes (exact, so lines meet cleanly)
    cell_keys = list(cov["after"])
    fstates, fseason, fseen = [], [], {}
    seam_report = []
    for tname in sorted({k[0] for k in cell_keys}):  # territory outlines too
        for era in ("after", "before"):
            for length, where in coverage.seams(coverage.union(cov[era][k] for k in cell_keys if k[0] == tname)):
                seam_report.append({"season": era, "holder": tname, "length": length, "where": where})
    for i in range(len(seasons)):
        era = "before" if i < pit_s else "after"
        hs = tuple(state[t][r or ""][i] if (r or "") in state[t] else state[t][""][i] for t, r in cell_keys)
        key = (era, hs)
        if key not in fseen:
            groups = collections.defaultdict(list)
            for (t, r), h in zip(cell_keys, hs):
                if h not in ("Unknown", "unknown"):
                    groups[h].append(cov[era][(t, r)])
            fseen[key] = len(fstates)
            outlines = {h: coverage.union(gs) for h, gs in groups.items()}
            for h, g in outlines.items():  # a slit inside a power's land would draw as a stray line
                for length, where in coverage.seams(g):
                    seam_report.append({"season": seasons[i], "holder": h, "length": length, "where": where})
            fstates.append({"by": {h: coverage.path(g) for h, g in outlines.items()}})
        fseason.append(fseen[key])
    front = {"states": fstates, "season": fseason}
    features = []
    for name, f in map_features().items():
        meta = FEATURES.get(name)
        if not meta:
            continue
        territory_page = pages.get(f["territory"], {}).get("source")
        features.append({"name": name, "aka": meta["aka"], "polys": f["polys"], "s": sidx[meta["from"]], "note": meta["note"],
                         "u": f"{territory_page}#{f['anchor']}" if territory_page else None, "t": f["territory"],
                         "src": meta["source"], "su": pages.get(meta["source"], {}).get("source"),
                         "title": meta["title"], "tu": pages.get(meta["title"], {}).get("source")})
    # Named towns and landmarks in each region (mapbuilder/extract_places.py).
    towns = json.loads((MAP_DIR / "places.json").read_text()) if (MAP_DIR / "places.json").exists() else {}
    for t in territories:
        for r in t["regions"]:
            ts = [{"n": p["n"], "k": p["k"], "note": p["note"]} for p in towns.get(t["name"], {}).get("places", [])
                  if p["r"] == r["name"]]
            if ts:
                r["towns"] = sorted(ts, key=lambda p: (["city", "town", "village", "landmark"].index(p["k"]), p["n"]))
    town_links(territories, holders, ev["events"])
    data = {
        "contested": data_contested, "sent": data_sent, "quiet": data_quiet, "fightEdge": fight_edge, "ordered": {i: sorted(ts) for i, ts in orders.items()}, "features": features, "eras": eras,
        "meta": {"snapshot": manifest["snapshot"]},
        "view": view, "frontiers": front,
        "nlabels": [[[fix(r[0])] + r[1:4] for r in season] for season in nlabels],
        "seasons": seasons, "territories": territories, "holders": holders,
        "control": {"timeline": timeline(state), "start": {t: fix(h) for t, h in ctl["start"].items()}, "startRegions": {t: {r: fix(h) for r, h in rs.items()} for t, rs in ctl["startRegions"].items()},
                    "changes": [{k: (fix(v) if k == "h" else v) for k, v in c.items() if k != "from"} for c in ctl["changes"]]},
        "events": events, "history": history, "real": ev["real"],
        "world": {k: v for k, v in json.loads((MAP_DIR / "world.json").read_text()).items() if k in ("seas", "lands", "names", "box", "borders", "fade", "seabg")}
                 if (MAP_DIR / "world.json").exists() else {},
        "water": water.load(),
        "breaks": [{"i": sidx[BREAK_BEFORE], "label": "Lockdown",
                    "note": (f"The Covid lockdown fell between {seasons[sidx[BREAK_BEFORE] - 1]} "
                             f"({ev['real'][sidx[BREAK_BEFORE] - 1]['n']}) and {BREAK_BEFORE}. "
                             "Its Winds of War were written in March 2020, weeks before lockdown, and the "
                             f"summit finally ran as {ev['real'][sidx[BREAK_BEFORE]]['n']}. "
                             "No events ran in 2020 or 2021 and in-game time paused across the gap.")}],
    }
    ctl["state"] = state
    ctl["seams"] = seam_report
    return data, ctl


def shapely_point(xy):
    from shapely.geometry import Point
    return Point(xy)


def polylabel_of(g):
    from shapely.ops import polylabel
    if g.geom_type == "MultiPolygon":
        g = max(g.geoms, key=lambda x: x.area)
    return polylabel(g, tolerance=0.5)


FIGHT_KINDS = ("conquered", "liberated", "lost")  # changes of control won or lost by fighting


def unfought(changes):
    """A territory page can call a change "liberated" that the season's reports say was given up unfought (the Jotun
    abandoning Mitwold in 388YE). Where a report's change of the same territory to the same holder, a season either
    side, is peaceful, the page's change is marked nf (not fighting): it still paints the map, but isn't fighting."""
    for c in changes:
        if c.get("from") == "territory page" and c.get("kind") in FIGHT_KINDS:
            for o in changes:
                if (o is not c and o.get("from") != "territory page" and o["t"] == c["t"] and o.get("h") == c.get("h")
                        and abs(o["s"] - c["s"]) <= 1 and o.get("kind") not in FIGHT_KINDS + ("status",)
                        and (not o.get("r") or not c.get("r") or o["r"] == c["r"])):
                    c["nf"] = 1
                    break


def war_reports(events):
    """The season's Wind of War reports. From 384YE each season's "<season> winds of war" page is an index (rules,
    tables, battle opportunities) beside the reports themselves, so a territory named only there (a rule about its
    borders, say) has no report of fighting; before then that page is the report."""
    import re
    wars = [e for e in events if e["type"] == "Wind of War"]
    per = {}
    for e in wars:
        per[e["event"]] = per.get(e["event"], 0) + 1
    return [e for e in wars if not (re.search(r"^\d+YE .*winds of war$", e["title"], re.I) and per[e["event"]] > 1)]


def contested(state, seasons, events, changes, orders, regions):
    """{territory: {region: {season index: [sources]}}}: where fighting is reported, region by region.

    A region counts in season i when either
    - it changed hands through fighting that season (a conquered, liberated or lost change; a change recorded for the
      whole territory counts for each of its regions), or
    - a Wind of War that season names it, and the previous event's orders sent fighting armies into its territory
      (defences that held, stalemates and raids count, not just changes). A report naming only the territory counts
      for every region of it. A season's index page of the Winds of War (rules and tables, beside the reports) doesn't
      count.
    Peaceful changes (ceded, assigned, abandoned and so on) aren't fighting, and a region a report merely mentions,
    with no armies there, isn't either.
    """
    idx = {s: i for i, s in enumerate(seasons)}
    out = {}
    unfought_seasons = {(x["event"], x["territory"]) for x in not_fighting_list() if not x.get("regions")}  # land claimed with no one left to fight for it
    unfought_regions = {(x["event"], x["territory"], r) for x in not_fighting_list() for r in x.get("regions", [])}
    add = lambda t, r, i, why: out.setdefault(t, {}).setdefault(r, {}).setdefault(i, []).append(why) if why not in out.get(t, {}).get(r, {}).get(i, []) else None
    for c in changes:
        # a change dated only to its year ("early in 377YE") is history, not fighting in a particular season
        if (c.get("kind") in FIGHT_KINDS and not c.get("nf") and not c.get("yo") and c["t"] in regions
                and (seasons[c["s"]], c["t"]) not in unfought_seasons):
            for r in ([c["r"]] if c.get("r") else regions[c["t"]]):
                if r in regions[c["t"]]:
                    add(c["t"], r, c["s"], c.get("src") or "Changes of control")
    for x in fought_elsewhere():
        for r in x.get("regions") or regions[x["territory"]]:
            add(x["territory"], r, idx[x["event"]], x["source"])
    first_orders = min(orders) if orders else len(seasons)
    armies = known_armies() if first_orders else []
    for e in war_reports(events):
        i = idx[e["event"]]
        for t, rs in e["places"].items():
            if t in regions and t in orders.get(i, {}) and (seasons[i], t) not in unfought_seasons:
                for r in (rs or regions[t]):
                    if r in regions[t]:
                        add(t, r, i, e["title"])
        # Before the archived orders pages begin there's no record of where armies were sent, so a report section about
        # Imperial armies fighting in a territory counts by itself (Hahnmark 386YE Summer: the Tower of the Eagle, with no
        # change of hands); see report_fighting for the test.
        if i < first_orders - 1 and armies:
            for t, r in report_fighting(e, regions, armies):
                if (seasons[i], t) not in unfought_seasons and (seasons[i], t, r) not in unfought_regions:
                    add(t, r, i, e["title"])
    # A report that only mentions the territory in passing ("unlike the swamps of Sarangrave") isn't where the fighting
    # was reported, when another report is.
    for t, rs in out.items():
        for r, by in rs.items():
            for i, src in by.items():
                told = [w for w in src if not in_passing(w, t, r)]
                if told and len(told) < len(src):
                    by[i] = told
    return out


def in_passing(title, t, r):
    """Whether a page names the territory at most twice, never in a heading, and not the region at all."""
    from scraper.common import DATA
    from .regions import page_body
    pages = in_passing.pages = getattr(in_passing, "pages", None) or read_json(DATA / "pages.json")
    seen = in_passing.seen = getattr(in_passing, "seen", {})
    if title not in pages:
        return False
    if (title, t, r) not in seen:
        body = page_body(pages[title])
        n = lambda x, text: len(re.findall(r"(?<![\w'’-])" + re.escape(x) + r"(?![\w'’-])", text))
        heads = "\n".join(re.findall(r"(?m)^#{2,4} .*", body))
        seen[(title, t, r)] = n(t, body) <= 2 and not n(r, body) and not n(t, heads)
    return seen[(title, t, r)]


def fought_elsewhere():
    """Fighting no Wind of War tells of but another page of the season does, checked by hand
    (map/control_raw/fought_elsewhere.json): the Narwhal's Spear against the Cult of the Falconer in Sermersuaq,
    387YE Autumn, is in a Wind of Fortune. `regions`: where, if not the whole territory."""
    return read_json(ROOT / "map/control_raw/fought_elsewhere.json")


def known_armies() -> list:
    """Imperial army names, from the archived Military Council orders pages (each army is a "### " heading)."""
    import re
    names = set()
    for f in (ROOT / "wiki").glob("**/*Military_Council_orders.md"):
        names |= {h.strip() for h in re.findall(r"(?m)^### (.+)$", f.read_text(encoding="utf-8"))}
    return sorted(n for n in names if len(n) > 3)


def report_fighting(e, regions, armies):
    """[(territory, region)] a Wind of War page reports Imperial armies fighting in, section by section."""
    import re
    from scraper.common import DATA, read_json
    from .events import name_rx
    from .regions import page_body
    pages = report_fighting.pages = getattr(report_fighting, "pages", None) or read_json(DATA / "pages.json")
    info = pages.get(e["title"])
    if not info:
        return []
    army_rx = re.compile(r"(?<![\w'’-])(?:the )?(" + "|".join(re.escape(a) for a in armies) + r")(?![\w'’-])")
    fight_rx = re.compile(r"(?i)\b(battle|attack|assault|fight|fought|clash|siege|besieg|invad|slaughter|casualt|killed|"
                          r"offensive|skirmish|raid)")
    out = []
    for sec in re.split(r"(?m)^## ", page_body(info))[1:]:
        head = sec.split("\n", 1)[0]
        if re.match(r"(?i)(game information|participation|further reading|conjunctions|battles?\b|skirmish|overview|"
                    r"interlude)", head):
            continue  # rules, tables, lists and stories, not the report itself
        if not army_rx.search(sec) or len(fight_rx.findall(sec)) < 4:
            continue  # no Imperial army there, or no fighting
        # the territory the section is about: named in its heading, or named (with its regions) most often and at least
        # six times; a passing mention (where an army was raised, a neighbour) doesn't count
        count = {t: len(name_rx(t).findall(sec)) + sum(len(name_rx(r).findall(sec)) for r in regions[t])
                 for t in e["places"] if t in regions}
        top = max(count.values(), default=0)
        for t, n in count.items():
            in_head = name_rx(t).search(head) or any(name_rx(r).search(head) for r in regions[t])
            if in_head or (n == top and n >= 6):
                named = [r for r in regions[t] if name_rx(r).search(sec)]
                out += [(t, r) for r in (named or regions[t])]
    return out


# army actions that aren't fighting (resting, healing, scouting, moving, building): left off "armies sent"
NOT_FIGHTING = ("Billet", "Tend the Fallen", "Lay Low", "Resupply", "Arcane Consolidation", "Recover the Lost", "Read the Signs",
                "Gather Intelligence", "Raise the Glass Labyrinth", "Drum up support", "Hospitality of the Boyars", "Forced March",
                "Take to the Land/Sea", "Traverse the Crossroads")


def army_orders(seasons, names, regions):
    """{season index: {territory: [{"a": army, "x": action, "r": region or None}]}}: where the Military Council sent
    armies to fight at the event before each season (season i's from the orders page of season i-1). From the
    archived orders pages: each army's "Action:" line names what it does and links the territory; some name a region
    in the action itself ("Secure Beladrarsh")."""
    import re
    idx = {x: i for i, x in enumerate(seasons)}
    out = {}
    for f in sorted((ROOT / "wiki").glob("**/*Military_Council_orders.md")):
        text = f.read_text(encoding="utf-8")
        m = re.search(r"^event: (.+)$", text, re.M)
        if not m or m.group(1).strip() not in idx:
            continue
        nxt = idx[m.group(1).strip()] + 1
        if nxt >= len(seasons):
            continue
        army = None
        for line in text.splitlines():
            h = re.match(r"^### (.+)$", line)
            if h:
                army = h.group(1).strip()
            a = re.match(r"^- \*\*Action:\*\*\s*(.+)$", line)
            if a and army:
                act = a.group(1)
                t = next((x for x in re.findall(r"\[([^\]]+)\]\([^)]*\)", act) if x in names), None)
                what = re.sub(r"\s+(in|on|of|into|to|at)\s+\[.*$", "", act).strip()
                if t and not what.startswith(NOT_FIGHTING):
                    reg = next((r for r in regions.get(t, []) if re.search(r"\b" + re.escape(r) + r"\b", what)), None)
                    out.setdefault(nxt, {}).setdefault(t, []).append({"a": army, "x": what, "r": reg})
    return out


def not_fighting_list():
    """Seasons in a territory that the rules in `contested` read as fighting, checked by hand against the reports and
    found not to be (map/control_raw/not_fighting.json). `listed`: from before the archived orders, where armies or
    lands moved without a fight; the season's Military action still lists it, with its account. `regions`: only these
    (a report that names a region without fighting in it), not the whole territory."""
    return read_json(ROOT / "map/control_raw/not_fighting.json")


def armies_sent(seasons, events, orders):
    """The armies sent into each territory that no Wind of War of the season names yet: the map's "armies sent"
    marks, which clear territory by territory as the reports come out. In a past season anything left is a gap, or a
    report that names the territory without any fighting there (`not_fighting_list`)."""
    unfought_seasons = {(x["event"], x["territory"]) for x in not_fighting_list() if not x.get("regions")} - {(x["event"], x["territory"]) for x in fought_elsewhere()}
    named = {}
    for e in war_reports(events):
        named.setdefault(e["event"], set()).update(e["places"])
    for x in fought_elsewhere():
        named.setdefault(x["event"], set()).add(x["territory"])
    out = {}
    for i, ts in orders.items():
        for t, armies in ts.items():
            if t not in named.get(seasons[i], set()) or (seasons[i], t) in unfought_seasons:
                out.setdefault(i, {})[t] = armies
    return out


def reconcile(ctl, regions, seasons, pages):
    """Where a territory page states today's holder and no dated change explains it, record the
    change at the final season, marked as undated.

    A hand-checked correction (control_raw/corrections.json) dated from a decision or report outranks a territory
    page that hasn't caught up with it: the Senate ceded the Bleaks to the Karass in 388YE Autumn, and The Barrens page
    still says Dawn."""
    added = []
    state = ctl["state"]
    last = {}
    for c in ctl["changes"]:
        if c.get("r") and not c.get("np"):
            last[(c["t"], c["r"])] = c
    for t, now in ctl["now"].items():
        for r in [x for x in state[t] if x] or [""]:
            want = now.get(r, now.get(""))
            fixed = last.get((t, r))
            if fixed and fixed.get("hand") and fixed.get("conf") == "high":
                continue
            if want and want != state[t][r][-1]:
                added.append({"t": t, "r": r or None, "h": want, "s": len(seasons) - 1, "kind": "other", "conf": "low",
                              "note": "Holder today according to the territory page. When it changed is not recorded.",
                              "src": t + " (territory page)", "u": pages.get(t, {}).get("source"), "from": "territory page"})
    return added


# what makes the site an app on a Home Screen (not in the artifact copy); mapbuilder/webapp.py fills in the version
HOME_SCREEN = """<meta name="atlas-version" content="">
<link rel="manifest" href="manifest.webmanifest">
<link rel="icon" href="icons/icon-32.png" sizes="32x32" type="image/png">
<link rel="icon" href="icons/icon-192.png" sizes="192x192" type="image/png">
<link rel="apple-touch-icon" href="icons/icon-180.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Empire Atlas">
<meta name="apple-mobile-web-app-status-bar-style" content="default">
<meta name="theme-color" content="#e9eef3" media="(prefers-color-scheme: light)">
<meta name="theme-color" content="#0f151c" media="(prefers-color-scheme: dark)">
"""


def page_of(blob):
    """The whole page: the template with the atlas's data (as JSON text) inside."""
    template = (ROOT / "mapbuilder" / "template.html").read_text(encoding="utf-8")
    inline = "<script>window.__ATLAS__=" + blob.replace("</", "<\\/") + ";</script>"
    return ('<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">\n'
            + HOME_SCREEN + '</head>\n<body>\n'
            + template.replace("<!--DATA-->", inline) + "\n</body>\n</html>\n")


def repack():
    """After only the written summaries changed (`--summaries`, a second or two instead of a whole build): the page's
    summary files and their checks, from the atlas the last build made. False, with nothing written, if that won't do:
    the page isn't this template with that data, its events aren't today's, or a rewritten summary changes which places
    an event counts at (`unnamed`), which is in the data itself. Only for straight after a build: it can't tell whether
    the shapes or the control records changed since."""
    try:
        blob, page = ((MAP_DIR / f).read_text(encoding="utf-8") for f in ("data.json", "index.html"))
        data, src = json.loads(blob), json.loads((MAP_DIR / "events.json").read_text(encoding="utf-8"))["events"]
        summaries = json.loads((MAP_DIR / "summaries.json").read_text(encoding="utf-8"))
        if not (MAP_DIR / "checks.json").exists():
            return False
    except (OSError, ValueError, KeyError):
        return False
    S = data["seasons"]
    if page != page_of(blob) or [(e["ti"], S[e["s"]], e["pl"]) for e in data["events"]] != [(e["title"], e["event"], e["places"]) for e in src]:
        return False
    if json.loads(json.dumps(unnamed(src, summaries))) != {e["ti"]: e["un"] for e in data["events"] if "un" in e}:
        return False
    from . import checks
    write_summaries(data, MAP_DIR / "summaries")
    result = checks.recheck(data)
    checks.write(result)
    print("repacked the summaries |", checks.summary(result))
    return True


def write(data):
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    (MAP_DIR / "data.json").write_text(blob, encoding="utf-8")
    page = page_of(blob)
    (MAP_DIR / "index.html").write_text(page, encoding="utf-8")
    write_summaries(data, MAP_DIR / "summaries")
    from . import battles
    battles.main()  # map/battles.json, fetched by the page
    return len(blob), len(page)


def write_summaries(data, out):
    """Split map/summaries.json (the master, which summarise.py writes and checks.py reads) for the page:
    out/index.json holds every event's overview and which nation, territory and region lines it has (1 when the
    line is only a passing mention), enough to order and filter lists; out/s<season>.json holds that season's
    details and line texts, which the page fetches when it first shows something from that season."""
    src = MAP_DIR / "summaries.json"
    out.mkdir(parents=True, exist_ok=True)
    summ = json.loads(src.read_text(encoding="utf-8")) if src.exists() else {}
    season = {e["ti"]: e["s"] for e in data["events"]}
    index, parts = {}, collections.defaultdict(dict)
    for ti, v in summ.items():
        if ti not in season:
            continue  # a summary for a page that is no longer a placed event
        index[ti] = {"o": v.get("o", "")}
        part = {"d": v["d"]} if v.get("d") else {}
        for k in ("n", "t", "r"):
            lines = v.get(k) or {}
            if lines:
                index[ti][k] = {nm: int(bool(x.get("p"))) for nm, x in lines.items()}
                part[k] = {nm: x.get("t", "") for nm, x in lines.items()}
        parts[season[ti]][ti] = part
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    keep = {"index.json"}
    (out / "index.json").write_text(dump(index), encoding="utf-8")
    for s, part in parts.items():
        (out / f"s{s}.json").write_text(dump(part), encoding="utf-8"); keep.add(f"s{s}.json")
    for f in out.glob("*.json"):  # seasons that no longer have any summaries
        if f.name not in keep:
            f.unlink()


if __name__ == "__main__":
    if "--summaries" in sys.argv and repack():
        sys.exit(0)
    data, ctl = build()
    nb, npg = write(data)
    print(f"data.json {nb / 1e6:.2f} MB | index.html {npg / 1e6:.2f} MB")
    print("territories:", len(data["territories"]), "| regions:", sum(len(t["regions"]) for t in data["territories"]),
          "| events:", len(data["events"]), "| history:", len(data["history"]),
          "| control changes:", len(data["control"]["changes"]))
    print("holders:", [(h["name"], h["slot"], h["pattern"]) for h in data["holders"]])
    if ctl["issues"]:
        print("issues:", len(ctl["issues"]), ctl["issues"][:8])
    from . import checks
    result = checks.run(data, ctl)
    checks.write(result)
    print(checks.summary(result))
    if "--artifact" in sys.argv:
        out = sys.argv[sys.argv.index("--artifact") + 1]
        import pathlib
        pathlib.Path(out).mkdir(parents=True, exist_ok=True)
        d2, _ = build()
        (pathlib.Path(out) / "data.json").write_text(json.dumps(d2, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        write_summaries(d2, pathlib.Path(out) / "summaries")  # the written summaries travel with the page
        if (MAP_DIR / "season_summaries.json").exists():
            (pathlib.Path(out) / "season_summaries.json").write_text((MAP_DIR / "season_summaries.json").read_text(encoding="utf-8"), encoding="utf-8")
        if (MAP_DIR / "battles.json").exists():
            (pathlib.Path(out) / "battles.json").write_text((MAP_DIR / "battles.json").read_text(encoding="utf-8"), encoding="utf-8")
        if (MAP_DIR / "fight_summaries.json").exists():
            (pathlib.Path(out) / "fight_summaries.json").write_text((MAP_DIR / "fight_summaries.json").read_text(encoding="utf-8"), encoding="utf-8")
        if (MAP_DIR / "town_summaries.json").exists():
            (pathlib.Path(out) / "town_summaries.json").write_text((MAP_DIR / "town_summaries.json").read_text(encoding="utf-8"), encoding="utf-8")
        if (MAP_DIR / "place_summaries.json").exists():
            (pathlib.Path(out) / "place_summaries.json").write_text((MAP_DIR / "place_summaries.json").read_text(encoding="utf-8"), encoding="utf-8")
        (pathlib.Path(out) / "empire-atlas.html").write_text(
            (ROOT / "mapbuilder" / "template.html").read_text(encoding="utf-8").replace("<!--DATA-->", ""), encoding="utf-8")
        print("artifact copy written to", out)

"""Primary wiki text for the summaries: what the Senate, Synod and Conclave decided, in their own words.

Summaries written only from other summaries lose precision at each step ("much of Spiral" became "seize Spiral"), and a
place's or town's summary missed decisions that changed it (the Senate ceding the Bleaks and the Last Battle Wayhouse to
the Karass). These helpers hand each summary the decisions themselves.

- decisions_of(title): the "### " decisions of a Senate sessions, Synod judgements or Conclave sessions page, as
  (heading, text) with who proposed, seconded or raised them left out.
- decisions_naming(...): every decision naming a territory, region or town, dated, oldest first, from map/events.json
  ("sections": which decisions name which territory) and the decisions' own text.
- armies_block(text): whose each Imperial army named in a text is, which its page seldom says.
"""
from __future__ import annotations

import collections
import functools
import json
import re

from scraper.common import DATA, read_json

from .geometry import MAP_DIR
from .events import decision_rx, decision_sections, name_rx
from .regions import page_body

MAX_DECISION = 900  # characters of one decision's text


@functools.lru_cache(maxsize=1)
def _pages() -> dict:
    return read_json(DATA / "pages.json")


@functools.lru_cache(maxsize=1)
def _events() -> list:
    p = MAP_DIR / "events.json"
    return json.loads(p.read_text())["events"] if p.exists() else []


@functools.lru_cache(maxsize=None)
def decisions_of(title: str) -> tuple:
    info = _pages().get(title)
    if not info:
        return ()
    out = []
    for head, text in decision_sections(page_body(info)):
        text = re.sub(r"\n{2,}", "\n", text).strip()
        text = re.sub(r"(?i)click \*?expand\*? to see the wording of this treaty\s*", "", text)
        out.append((head, text if len(text) <= MAX_DECISION else text[:MAX_DECISION].rsplit(" ", 1)[0] + " …"))
    return tuple(out)


def decision_status(text: str) -> str:
    """Passed, Failed, Upheld, Rejected, Vetoed or Withdrawn, as the page records it ("" if it doesn't say)."""
    m = re.search(r"(?im)^\s*-?\s*\**\s*(passed|failed|vetoed|withdrawn|not seconded)\b", text)
    if m:
        return m.group(1).capitalize()
    m = re.search(r"(?i)outcome:\**\s*(passed|failed|upheld|rejected|vetoed|withdrawn|not upheld)", text)
    return m.group(1).capitalize() if m else ""


@functools.lru_cache(maxsize=1)
def _towns_by_region() -> dict:
    """{(territory, region): [town names]} from map/places.json, leaving out names that are ordinary words or used twice."""
    from .events import COMMON_WORDS
    places = json.loads((MAP_DIR / "places.json").read_text()) if (MAP_DIR / "places.json").exists() else {}
    seen = collections.Counter(p["n"] for v in places.values() for p in v["places"])
    out = collections.defaultdict(list)
    for t, v in places.items():
        for p in v["places"]:
            if seen[p["n"]] == 1 and p["n"] not in COMMON_WORDS:
                out[(t, p["r"])].append(p["n"])
    return dict(out)


def decisions_naming(territory: str, region: str | None = None, town: str | None = None) -> list[dict]:
    """[{e: season, title, head, text, status}] for every decision naming the place, oldest first.

    For a territory: decisions naming it or any of its places. For a region: those naming the region or a town in it
    (Repair the Sapphire Stair, for Cascatas). For a town: those naming the town itself.
    """
    if town:
        want = decision_rx(town)
    elif region:
        names = [region, *_towns_by_region().get((territory, region), [])]
        want = re.compile("|".join(f"(?:{decision_rx(n).pattern})" for n in sorted(names, key=len, reverse=True)))
    else:
        want = decision_rx(territory)
    out = []
    for e in _events():
        heads = (e.get("sections") or {}).get(territory)
        if not heads:
            continue
        for head, text in decisions_of(e["title"]):
            if head not in heads:
                continue
            if (region or town) and not want.search(head + "\n" + text):
                continue
            out.append({"e": e["event"], "title": e["title"], "head": head, "text": text, "status": decision_status(text)})
    return out


@functools.lru_cache(maxsize=None)
def _paragraphs(title: str) -> tuple:
    info = _pages().get(title)
    if not info:
        return ()
    return tuple(p for p in re.split(r"\n\s*\n", page_body(info)) if p.strip() and not p.lstrip().startswith("#"))


def mentions(name: str, titles: list[str], limit: int = 600) -> list[tuple[str, str]]:
    """[(title, passage)] for each of these pages that names `name`: the paragraph that names it, trimmed."""
    rx = name_rx(name)
    out = []
    for t in titles:
        for para in _paragraphs(t):
            if rx.search(para):
                para = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", para).strip()
                out.append((t, para if len(para) <= limit else para[:limit].rsplit(" ", 1)[0] + " …"))
                break
    return out


@functools.lru_cache(maxsize=1)
def armies() -> dict:
    """{army: the Imperial nation it belongs to}, from the categories of the wiki's army pages."""
    nations = {"Dawn", "Highguard", "Imperial Orcs", "Navarr", "The Brass Coast", "The League", "The Marches", "Urizen",
               "Varushka", "Wintermark"}
    out = {}
    for title, info in _pages().items():
        cats = info.get("categories") or []
        own = [c for c in cats if c in nations]
        if "Imperial Army" in cats and len(own) == 1:
            out[title] = own[0]
    return out


def army_rx(name: str) -> str:
    """A pattern for an army's name as pages write it: either apostrophe, and "Fist of the Mountain" as well as
    "Mountains". One-word names must match whole ("Tom Drake" isn't the Drakes), and the Diamant Drakes are a band of
    gladiators."""
    short = " " in name and name.endswith("s")
    return (r"(?<!Diamant )\b" + re.escape(name[:-1] if short else name).replace("'", "['’]") + ("s?" if short else "") + r"\b")


def armies_block(text: str) -> str:
    """The Imperial armies a page names and the nation each belongs to, for a summary's prompt ("" if it names none).
    A page rarely says whose an army is, and the writer guessed: "the League's Seventh Wave", which is Highguard's.
    Not part of a record's key: adding this to the prompts was no reason to write every record again."""
    named = {a: n for a, n in sorted(armies().items()) if re.search(army_rx(a), text)}
    if not named:
        return ""
    return ("\n\n<armies note=\"From the wiki's army pages. Never give an army to another nation: what it did "
            "belongs in its own nation's line, if that nation is listed.\">\n" + "\n".join(f"- {a}: {n}" for a, n in named.items()) + "\n</armies>")


CORRECTIONS = MAP_DIR / "summary_corrections.json"


@functools.lru_cache(maxsize=1)
def _corrections() -> dict:
    return json.loads(CORRECTIONS.read_text()) if CORRECTIONS.exists() else {}


def corrections(*ids: str) -> list[dict]:
    """Facts a reviewer checked against the wiki for these records (map/summary_corrections.json), as
    [{fact, source}]. Record ids are those of mapbuilder/review.py: "event:<title>", "recap:<season>",
    "place_history:t:<territory>", "town:<territory>/<region>/<name>", "fight:<id>" and so on."""
    return [c for i in ids for c in _corrections().get(i, [])]


def corrections_block(*ids: str) -> str:
    """The corrections as a block for a summary's prompt ("" if there are none). A summariser adds it to the
    request and to the record's key, so a new correction writes the record again and a rewrite keeps it."""
    cs = corrections(*ids)
    if not cs:
        return ""
    return ("\n\n<checked_facts note=\"Checked against the wiki by a reviewer. These are correct: follow them where the "
            "material above is missing, out of date or unclear.\">\n"
            + "\n".join(f"- {c['fact']} (source: {c['source']})" for c in cs) + "\n</checked_facts>")

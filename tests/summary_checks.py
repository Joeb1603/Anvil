"""Free checks that the AI-written texts say what their sources say (no AI, no cost).

    python3 tests/summary_checks.py            # writes map/summary_checks.md and prints the counts
    python3 tests/summary_checks.py --strict   # also exits non-zero if any check finds a problem

Layout tests can't see a summary that reads wrongly, so this catches the kinds of mistake the accuracy review found
(GitHub issues #15-28):
- names: a name in a summary that its sources never use ("the Pipe" for "the Piper"). Every text is compared with the
  request its summariser sends today, so a record written from older sources can show up here until it's rewritten;
- scope: a season recap's headline that takes or loses a whole territory when that season's changes of control cover
  only some of its regions ("Druj seize Spiral" for two regions);
- motions: a passed Senate motion ceding or assigning a place with no matching change in the control history (the
  Bleaks, ceded to the Karass in 388YE Autumn);
- holders: an event's line that says a power held a whole territory when it held less than half of its regions that
  season ("elected Senator for Feroz while the territory was held by Grendel", when the Brass Coast held most of it), or
  a nation's own line that says it held some of a place it held none of;
- armies: a text that gives an Imperial army to a nation other than its own ("the League's Seventh Wave", which is
  Highguard's), from the wiki's army pages;
- corrections: a fact pinned in map/summary_corrections.json (with an "expect" phrase) that its record doesn't say;
- out of date: records whose sources have changed since they were written (listed by type, not as problems: the
  next summary run rewrites them).
A problem in a summary needs it written again, or a pinned correction; both cost money, so ask first.
"""
import collections
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
MAP = ROOT / "map"

# words that are capitalised but aren't names to look for in the sources
COMMON = set("""
A An And As At But By For From If In Into It Its Of On Or So The Their Then There These They This Those To With Within
While When Where Who Whose Which What After Before During Over Under Each Every Both Some Most Much Many Several Few
All Any No Not Only Also Although Though Since Until Despite Because Following Once Later Earlier Meanwhile However
Instead Elsewhere Here Its Her His Him He She We Our You Your I One Two Three Four Five Six Seven Eight Nine Ten
Spring Summer Autumn Winter Equinox Solstice Anvil Pre-Anvil Empire Imperial Empress Emperor Senate Synod Conclave
Military Council Senator Senators General Generals Assembly Assemblies Throne Bourse Winds War Fortune Wind Mentioned
Passing YE Highborn Dawnish Varushkan Varushkans Navarr Marcher Marchers League Leaguer Leaguers Urizen Urizeni Wintermark
Wintermarker Wintermarkers Freeborn Highguard Orc Orcs Imperial Jotun Druj Grendel Thule Brass Coast Marches Dawn
Varushka Steinr Suaq Kallavesa Kallavesi Varushkans Navarri Grendel Barbarian Barbarians Council Civil Service
Way Virtue Virtues Paragon Paragons Exemplar Exemplars Eternal Eternals Realm Realms Herald Heralds Ritual Rituals
Magic Magician Magicians Archmage Archmages Spring Summer Night Day Autumn Winter Grand Master Masters Order Orders
Captain Captains Admiral Admirals Army Armies Navy Fleet Fleets Field Marshal Marshals Battle Battles Skirmish Campaign
North South East West Northern Southern Eastern Western Lord Lady Sir Saint Guard Guards Senate's Imperial's Empire's
""".split())
NAME = re.compile(r"(?<![\w'’-])([^\W\d_][\w'’-]*(?:[- ][^\W\d_][\w'’-]*)*)")  # a run of words (any alphabet)
TAKE = re.compile(r"\b(seize|seizes|seized|take|takes|took|capture|captures|captured|conquer|conquers|conquered|overrun|"
                  r"overruns|overran|liberate|liberates|liberated|reclaim|reclaims|reclaimed|win|wins|won|fall|falls|"
                  r"fell|lose|loses|lost|retake|retakes|retaken|retook|regain|regains|regained|taken)\b", re.I)
PARTIAL = re.compile(r"\b(part|parts|partly|much|most|nearly|almost|some|half|regions?|corner|foothold|edge|border|south|north|east|west|"
                     r"two|three|four|five|six|seven)\b", re.I)
CEDE = re.compile(r"(?i)\b(cede|cedes|ceding|hand over|hands over|give|gives)\b")


def records():
    from mapbuilder.review import records as recs
    return recs()


def current_inputs(kinds):
    """{record id: (request text with its instructions, current key, stored key)}."""
    from mapbuilder.review import requests
    return {i: (r["user"] + "\n" + r["system"], r["key"], r["stored"]) for i, r in requests(kinds).items()}


NUMBERS = set("""Twelve Thirteen Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen Twenty Thirty Forty Fifty Sixty Seventy
Eighty Ninety Hundred Thousand Hundreds Thousands Dozens First Second Third Fourth Fifth Sixth Seventh""".split())


def names_check(recs, inputs):
    """Words of names in a text that its sources never use ("the Pipe" when they say "the Piper"). Only texts written
    from today's sources are checked; a word counts if the sources use it in any case, or (for a longer word) its stem."""
    problems = []
    for r in recs:
        got = inputs.get(r["id"])
        if not got or got[1] != got[2]:
            continue  # no request today, or written from older sources: see "out of date"
        low = got[0].lower().replace("’", "'").replace("_", " ")  # "_" is the wiki's italics
        missing = []
        for sent in re.split(r"(?<=[.!?:;—–])\s+|\n|, ", r["text"].replace("’", "'")):
            for m in NAME.finditer(sent):
                for i, w in enumerate(re.split(r"'s\b ?| |-", m.group(1))):
                    w = w.strip("'")
                    if not w or not w[:1].isupper() or w in COMMON or w in NUMBERS or (m.start() == 0 and i == 0):
                        continue  # not a name, or a sentence's (or clause's) first word
                    lw = w.lower()
                    # also as part of "Sol-Devorador", and one Cinder of the Cinders
                    if re.search(r"(?<![\w'])" + re.escape(lw.removesuffix("s")) + r"(?:s|es)?(?!\w)", low):
                        continue
                    if len(w) >= 7 and re.search(r"(?<![\w'-])" + re.escape(lw[:max(5, len(w) - 3)]), low):
                        continue  # another form of a word the sources use (Holbergers, Sarvosan)
                    if w not in missing:
                        missing.append(w)
        problems += [f"{r['id']}: \"{w}\" isn't in its sources" for w in missing]
    return problems


def holder(data: dict, t: str, r: str, i: int):
    """Who holds region r of territory t at the end of season i."""
    tl = data["control"]["timeline"].get(t, {})
    h = None
    for s, who in tl.get(r) or tl.get("") or []:
        if s <= i:
            h = who
    return h


def scope_check():
    """Recap headlines that take or lose a whole territory when only some of its regions changed hands."""
    data = json.loads((MAP / "data.json").read_text())
    S = data["seasons"]
    regions = {t["name"]: [x["name"] if isinstance(x, dict) else x for x in t["regions"]] for t in data["territories"]}
    by_season = collections.defaultdict(lambda: collections.defaultdict(set))
    for c in data["control"]["changes"]:
        if c.get("np") or c["kind"] == "status":
            continue
        by_season[c["s"]][c["t"]] |= set(regions.get(c["t"], [])) if not c.get("r") else {c["r"]}
    recaps = json.loads((MAP / "season_summaries.json").read_text())
    problems = []
    for season, x in recaps.items():
        h = x.get("h") or ""
        if season not in S:
            continue
        i = S.index(season)
        # judge each clause on its own: in "Druj overrun Zenith as Spiral is assigned to Urizen" nobody takes Spiral
        for clause in re.split(r"\s+(?:as|and|while|after|but)\s+|[;,:]\s*", h):
            if not TAKE.search(clause) or PARTIAL.search(clause):
                continue
            for t, rs in regions.items():
                if not re.search(r"(?<![\w'’-])" + re.escape(t) + r"(?![\w'’-])", clause) or not rs:
                    continue
                moved = by_season[i].get(t, set())
                if not moved or len(moved) >= len(rs):
                    continue
                # fine once whoever took those regions holds most of the territory (the wiki's own rule for whose a
                # territory is: "Feroz falls" when Fontargenta leaves the Empire two of five), or all of it outside
                # the vallorn
                after = [holder(data, t, r, i) for r in rs]
                taker = {holder(data, t, r, i) for r in moved}
                if any(after.count(w) * 2 > len(rs) for w in taker) or len(set(after) - {"Vallorn"}) == 1:
                    continue
                problems.append(f"recap:{season}: headline \"{h}\" takes all of {t}, but that season's changes of "
                                f"control cover {len(moved)} of its {len(rs)} regions ({', '.join(sorted(moved))})")
    return problems


def motions_check():
    """Passed decisions that cede or hand a place to someone, with no change of control for it within a season."""
    from mapbuilder.sources import decisions_naming
    data = json.loads((MAP / "data.json").read_text())
    S = data["seasons"]
    idx = {s: i for i, s in enumerate(S)}
    regions = {t["name"]: [x["name"] if isinstance(x, dict) else x for x in t["regions"]] for t in data["territories"]}
    changes = collections.defaultdict(list)
    for c in data["control"]["changes"]:
        changes[c["t"]].append(c)
    problems = []
    for t, rs in regions.items():
        for d in decisions_naming(t):
            if d["status"] not in ("Passed",) or not CEDE.search(d["head"]) or d["e"] not in idx:
                continue
            # the land itself ceded ("cede the Bleaks to the Karass"), not a building or landmark in it
            named = [r for r in rs if re.search(r"(?i)\b(?:cede|cedes|ceding|hand over|give)\s+(?:all of\s+|the region of\s+)?"
                                                + re.escape(r) + r"(?![\w'’-])", d["head"] + "\n" + d["text"])]
            if not named:
                continue  # a town or landmark in it, not the land itself
            i = idx[d["e"]]
            ok = all(any(abs(c["s"] - i) <= 1 and c.get("r") in (r, None) for c in changes[t]) for r in named)
            if not ok:
                problems.append(f"{d['e']} {d['title']}: \"{d['head']}\" passed, naming {', '.join(named)} ({t}), "
                                "but the control history has no change there that season")
    return problems


HELD = "held|controlled|occupied|ruled"


OWN = (r"\b(?:which|that|because|as|port the \w+) (?:it |they )?(?:then |still |partly )?(?:held|shared)\b|\b(?:it|they) (?:then |partly )?(?:held|shared?)\b"
       r"|\b(?:holding part of|holders of|holdings in|(?<!years-long )(?<!continued )hold on|its territory of|its territory at the time)\b|, a (?:region|territory|port) [\w ]+? (?:held|shared)\b")


def holders_check():
    data = json.loads((MAP / "data.json").read_text())
    summ = json.loads((MAP / "summaries.json").read_text())
    names = {h["id"]: h["name"] for h in data["holders"] if h["group"] in ("Imperial nations", "Barbarian powers")}
    regions = {t["name"]: [x["name"] for x in t["regions"]] for t in data["territories"] if t["regions"]}
    problems = []
    for e in data["events"]:
        x = summ.get(e["ti"])
        if not x:
            continue
        texts = [("overview", x.get("o", "")), ("details", x.get("d", ""))]
        texts += [(f"{k}:{n}", v["t"]) for k in "ntr" for n, v in (x.get(k) or {}).items()]
        passing = {f"n:{n}" for n, v in (x.get("n") or {}).items() if v.get("p")}
        for where, text in texts:
            for sent in re.split(r"(?<=[.!?;])\s+", text):
                own = where in passing and re.search(OWN, sent)  # "part of" is no excuse when it held none
                if (not own and (not re.search(rf"\b({HELD}|hands)\b", sent) or PARTIAL.search(sent))) or re.search(r"\b(had|once|formerly|until|remain)\b", sent):
                    continue
                for t in e["pl"]:
                    if t not in regions or not (t.removeprefix("The ") in sent or where == "t:" + t):
                        continue
                    T = re.escape(t.removeprefix("The "))
                    for h, n in names.items():
                        N = r"(?:the )?" + re.escape(n.removeprefix("The "))
                        said = re.search(rf"{N}-(?:{HELD}) (?:[Tt]he )?{T}\b(?! (?:region|coast|lands?)\b)|\b{T},? (?:(?:was|is|then|which was|territory) )*(?:{HELD}) by {N}\b"
                                         rf"|\b{T},? which {N} (?:then )?(?:{HELD})\b|\b{T},? (?:was|then|is) in {N}(?:['’]s?)? hands", sent)
                        if not said and where == "t:" + t:
                            said = re.search(rf"\bterritory,? (?:(?:was|is|then|which was) )*(?:(?:{HELD}) by {N}\b|in {N}(?:['’]s?)? hands)", sent)
                        held = sum(holder(data, t, r, e["s"]) == h for r in regions[t])
                        # a nation's own line that says it held a place it held none of ("Grendel is not named; its only
                        # link is holding part of Feroz", years after it lost the last of it)
                        if own and where == "n:" + n and not any(holder(data, u, r, e["s"]) == h for u in regions
                                                                 if u.removeprefix("The ") in sent for r in regions[u]):
                            said = re.search(OWN, sent)
                        if said and held * 2 < len(regions[t]):
                            problems.append(f"{data['seasons'][e['s']]} {e['ti']} ({where}): \"{sent}\", but {n} held {held} of "
                                            f"{t}'s {len(regions[t])} regions")
    return problems


PEOPLE = {"Dawn": r"Dawn(?:'s|ish)", "Highguard": r"Highguard's|Highborn", "Imperial Orcs": r"Imperial [Oo]rcs?'?",
          "Navarr": r"Navarr(?:'s|i)?", "The Brass Coast": r"Brass Coast(?:'s)?|Freeborn", "The League": r"League(?:'s)?",
          "The Marches": r"Marcher|Marches'", "Urizen": r"Urizen(?:'s|i)?", "Varushka": r"Varushka(?:'s|n)",
          "Wintermark": r"Wintermark(?:'s)?|Winterfolk"}


def armies_check(recs):
    """An army given to the wrong nation, where the text says so outright: "the League's Seventh Wave", "the Winterfolk
    of the Winter Sun", "the Dawnish army the Granite Pillar", "the Golden Axe, a Dawnish army"."""
    from mapbuilder.sources import armies, army_rx
    own = armies()
    arm = "|".join(f"(?P<a{i}>{army_rx(a)})" for i, a in enumerate(own))
    names = list(own)
    whose = "|".join(f"(?P<n{i}>{p})" for i, p in enumerate(PEOPLE.values()))
    nations = list(PEOPLE)
    before = re.compile(rf"\b(?:{whose})(?: (?:army|armies|legion|of|the|under))* (?:{arm})")
    after = re.compile(rf"(?:{arm})(?:,? (?:is |are |was )?an? | \(an? )(?:{whose}) (?:army|legion|force)\b")
    problems = []
    for r in recs:
        text = r["text"].replace("’", "'")
        for rx in (before, after):
            for m in rx.finditer(text):
                got = {k: int(k[1:]) for k, v in m.groupdict().items() if v}
                army = next(names[i] for k, i in got.items() if k[0] == "a")
                said = next(nations[i] for k, i in got.items() if k[0] == "n")
                if own[army] != said:
                    problems.append(f"{r['id']}: \"{m.group(0)}\", but the {army} belongs to {own[army]}")
    return problems


def corrections_check(recs):
    p = MAP / "summary_corrections.json"
    pinned = json.loads(p.read_text()) if p.exists() else {}
    text = {r["id"]: r["text"] for r in recs}
    problems = []
    for rid, facts in pinned.items():
        for f in facts:
            if rid not in text:
                problems.append(f"{rid}: pinned correction for a record that doesn't exist")
            elif f.get("expect") and f["expect"].lower() not in text[rid].lower():
                problems.append(f"{rid}: doesn't say \"{f['expect']}\" ({f['fact']})")
    return problems


def main(argv):
    strict = "--strict" in argv
    recs = records()
    inputs = current_inputs({"event", "fight", "town", "place", "recap"})
    stale = collections.Counter(r["id"].split(":", 1)[0] for r in recs
                                if r["id"] in inputs and inputs[r["id"]][1] != inputs[r["id"]][2])
    found = {"names": names_check(recs, inputs), "scope": scope_check(), "motions": motions_check(), "holders": holders_check(),
             "armies": armies_check(recs), "corrections": corrections_check(recs)}
    lines = ["# Summary checks", "", "Written by `python3 tests/summary_checks.py` (free; no AI). See its docstring.", "",
             "Out of date (sources changed since written; the next summary run rewrites them): "
             + (", ".join(f"{k} {v}" for k, v in sorted(stale.items())) or "none"), ""]
    for k, ps in found.items():
        lines += [f"## {k} ({len(ps)})", ""] + [f"- {p}" for p in ps] + [""]
    (MAP / "summary_checks.md").write_text("\n".join(lines), encoding="utf-8")
    print(" | ".join(f"{k}: {len(v)}" for k, v in found.items()) + " | out of date: " + (dict(stale) and str(dict(stale)) or "none"))
    return 1 if strict and any(found.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

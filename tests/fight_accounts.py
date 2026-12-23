"""Checks the written fight accounts (map/fight_summaries.json) say what their sources say, without any AI.

    python3 tests/fight_accounts.py        # lists every problem; exits non-zero if there are any

Layout tests can't see an account that reads wrongly, so this catches the mistakes found so far:
- a battle or skirmish with no reported outcome told as if it was fought ("faced", "drove back"): it was one of
  several opportunities, and the Military Council may have picked another;
- "Not reported yet" on a fight whose report came out long ago (it should be "No result recorded", or the result);
- a campaign whose season's Winds of War report its fighting, written as if they didn't;
- the account talking about its sources ("the text", "is not given");
- a fight with no account, or a result outside the list.
A problem here needs that account written again (mapbuilder/summarise_fights.py), which costs money: ask first.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from mapbuilder.fights import build, fit  # noqa: E402
from mapbuilder.summarise_fights import RESULTS  # noqa: E402

MAP = ROOT / "map"
FOUGHT = re.compile(r"\b(faced|fought|defeated|routed|drove (?:back|off|out)|repelled|held off|clashed|slew|stormed|"
                    r"overran|broke through|were beaten|won the|lost the)\b", re.I)
META = re.compile(r"\b(the (?:source )?text|the pages|the sources|is not (?:given|named|stated)|available information)\b", re.I)
# (a fight not taken may tell of the one fought instead)
NO_RESULT = ("Not reported yet", "No result recorded")
NOT_FOUGHT = re.compile(r"\b(?:fought at all|not fought|never fought|was fought|had been fought|would (?:have )?\w+)\b", re.I)


def shortened() -> list[tuple[str, str]]:
    """A long report is shortened: its first words, its last words and its "Game Information" must all survive."""
    body = "first " + "march " * 3000 + "ending\n\n### Game Information : Zenith\n\nThe Empire withdrew.\n\n### Participation : Zenith\n\n" \
           + "roleplay " * 900
    cut = fit(body, 1000)
    bad = [w for w in ("first", "ending", "The Empire withdrew.") if w not in cut]
    return [("shortening a report", f"loses {w!r}") for w in bad] + (
        [("shortening a report", f"leaves {len(cut.split())} words")] if len(cut.split()) > 1450 else [])


def main():
    seasons = json.loads((MAP / "data.json").read_text())["seasons"]
    events = [seasons.index(s) for s in json.loads((MAP / "battles.json").read_text()) if s in seasons]
    last_event, last = max(events), len(seasons) - 1
    accounts = json.loads((MAP / "fight_summaries.json").read_text())
    problems = shortened()
    for f in build():
        i, s = f["id"], seasons.index(f["season"]) if f["season"] in seasons else -1
        a = accounts.get(i)
        if not a:
            problems.append((i, "no account"))
            continue
        if a["r"] and a["r"] not in RESULTS:
            problems.append((i, f"result {a['r']!r} isn't one of the listed values"))
        due = s < last if f["kind"] == "c" else s < last_event
        if a["r"] == "Not reported yet" and due:
            problems.append((i, "says 'Not reported yet', but its report came out long ago"))
        if f["kind"] == "c" and f.get("reported") and a["r"] in ("Not reported yet", "Under way"):
            problems.append((i, f"says {a['r']!r}, but that season's Winds of War report the fighting"))
        if f["kind"] == "c" and f.get("reported") and a["r"] == "No fighting reported":
            problems.append((i, "says no fighting was reported, but the map marks fighting there (if the map is wrong, "
                                "list the season in map/control_raw/not_fighting.json)"))
        # the wiki says how a campaign went under "Game Information", so an account of one can't say it isn't known
        if f["kind"] == "c" and a["r"] in NO_RESULT and re.search(r"(?m)^#+ Game Information.*" + re.escape(f["where"]), f["result"]):
            problems.append((i, f"says {a['r']!r}, but its report has \"Game Information\" on {f['where']}"))
        if f["kind"] != "c" and not f.get("out") and a["r"] in NO_RESULT:
            m = FOUGHT.search(NOT_FOUGHT.sub("", " ".join((a["o"], a["w"], a["h"]))))
            if m:
                problems.append((i, f"no outcome is reported, but it reads as fought ({m.group(0)!r})"))
        m = META.search(" ".join(a[k] for k in "owyha"))
        if m:
            problems.append((i, f"talks about its sources ({m.group(0)!r})"))
    for i, p in problems:
        print(f"{i}: {p}")
    print(f"{len(problems)} problem(s) in {len(accounts)} accounts")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

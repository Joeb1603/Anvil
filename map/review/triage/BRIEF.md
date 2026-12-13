# Checking flagged problems against the wiki

An AI checker read each published summary of the Empire Atlas against the material it was written from, and flagged
claims it thought weren't fully supported. Your job: decide, against the wiki archive itself, whether each flagged
problem is real, and if it is, write the corrected fact the summary should carry.

The repository is at /home/user/Anvil (read only for you: do not edit, commit or push anything there).
- `wiki/` holds the archived Empire wiki as markdown, one file per page (find pages with grep -rl). Each page's front
  matter has its title and source URL. Wiki page URLs are https://www.profounddecisions.co.uk/empire-wiki/<Page_name>.
- Each record in your set has: id, type, the published `text`, the `problems` (claim, kind, severity, material = the
  checker's quote from the material or "absent", should_say), and `input_file`: the exact material the writer was given.
- Record types: event (a summary of one wiki page), fight (a battle/skirmish/campaign account), town, place_overview,
  place_history (a place's key history), recap (a season's recap: `h` headline, `g` general, `w` the Senate/Synod etc).

For each problem:
1. Find the fact in the wiki (start from the checker's quote; grep wiki/ for it; read the surrounding page). Never judge
   from another summary or from memory.
2. Decide:
   - `real`: the text says something the wiki doesn't support, or says it wrongly (wrong side, place, season, outcome,
     scope, certainty, name spelling, something current that has since changed).
   - `false_alarm`: the wiki does support the text (quote it), or the checker misread it.
   - `trivial`: technically right but changes nothing a reader would take away (e.g. "crushed" vs "defeated" when the
     wiki says they were routed). Treat as not worth fixing.
3. For `real` problems, give `fact`: one plain sentence stating what is true, as a reviewer's checked fact the writer
   must follow (e.g. "The Jotun, not the Marchers, invaded Mitwold in 387YE Winter and took Meade."), `source`: the wiki
   page URL that shows it, and `expect`: a short phrase (2-5 words) the corrected text should contain, or "" if no
   phrase is certain. Also give `severity`: major (a reader comes away with a wrong fact that matters) or minor.

Write your results to the output file named in your task as JSON:
{"records": [{"id": ..., "problems": [{"n": <problem n>, "verdict": "real|false_alarm|trivial", "severity": "major|minor",
  "wiki_quote": "<the wiki's own words>", "page": "<wiki file path>", "fact": "...", "source": "<url>", "expect": "..."}]}]}
Keep `fact`, `source`, `expect` empty for false alarms and trivial ones. Write the file as you go (rewrite it after every
few records) so work isn't lost. Finish with a short reply: counts of real/false_alarm/trivial, and any pattern you saw.
